"""Tests for integration setup, unload, coordinator, SSE push, and repairs."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import patch

import aiohttp
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.styr.api import StyrAuthError, StyrConnectionError, StyrScopeError
from custom_components.styr.const import (
    DOMAIN,
    EVENT_STYR,
    POLLING_WHEN_SSE_CONNECTED,
    SSE_EVENT_COOKING,
    SSE_EVENT_COOKING_TIMER_FINISHED,
    SSE_EVENT_LIST,
    SSE_EVENT_MEAL_PLAN,
    SSE_EVENT_RECIPES,
    SSE_EVENT_STATION_SCAN,
    SSE_EVENT_STOCK,
    SSE_EVENT_STOCK_BELOW_MIN,
)
from custom_components.styr.models import StyrSseEvent
from custom_components.styr.repairs import auth_issue_id, unreachable_issue_id
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import device_registry as dr, issue_registry as ir

from .conftest import (
    API_KEY,
    BASE_URL,
    FOOD_ID_1,
    INFO_PAYLOAD,
    INSTANCE_ID,
    LIST_PAYLOAD,
    RECIPE_ID_1,
    mock_standard_endpoints,
)


async def test_setup_device_and_unload(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test entry setup creates device, populates runtime_data, and unloads cleanly."""
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)

    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert mock_config_entry.runtime_data is not None

    dev_reg = dr.async_get(hass)
    device = dev_reg.async_get_device_by_identifier(
        (DOMAIN, INSTANCE_ID), mock_config_entry.entry_id
    )
    assert device is not None
    assert device.sw_version == "0.1.0"
    assert device.configuration_url == BASE_URL
    assert device.name == "Styr (Familie Beispiel)"

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize(
    ("url", "info", "expected"),
    [
        (
            "http://caed59fb-styr:3000",
            {"link": "https://styr.example.net/", "ha_pfad": "/app/caed59fb_styr"},
            "https://styr.example.net",
        ),
        (
            "http://caed59fb-styr:3000",
            {"link": None, "ha_pfad": "/app/caed59fb_styr"},
            "homeassistant://app/caed59fb_styr",
        ),
        # An older server sends neither
        ("http://caed59fb-styr:3000", {}, "http://caed59fb-styr:3000"),
        # The app of another Home Assistant has no page in this one
        (BASE_URL, {"link": None, "ha_pfad": "/app/caed59fb_styr"}, BASE_URL),
        (BASE_URL, {"link": "kaputt", "ha_pfad": "kaputt"}, BASE_URL),
        (BASE_URL, {"link": 7, "ha_pfad": 7}, BASE_URL),
        # Without its public address, Styr names itself like this
        (BASE_URL, {"link": "http://localhost:3000"}, BASE_URL),
        (BASE_URL, {"link": "http://127.0.0.1:3000"}, BASE_URL),
        (BASE_URL, {"link": "http://[::1]:3000"}, BASE_URL),
        ("http://localhost:3000", {"link": "http://localhost:3000"}, "http://localhost:3000"),
    ],
)
async def test_configuration_url(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    disable_sse: None,
    url: str,
    info: dict[str, Any],
    expected: str,
) -> None:
    """Test the device opens Styr at an address a browser can reach."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=INSTANCE_ID, data={CONF_URL: url, CONF_API_KEY: API_KEY}
    )
    entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock, base_url=url, info={**INFO_PAYLOAD, **info})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert device.configuration_url == expected


async def test_setup_auth_and_scope_failures_create_repairs(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test 401/403 during setup raises ConfigEntryAuthFailed and creates repair issue."""
    mock_config_entry.add_to_hass(hass)
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", status=403, json={"fehler": "scope"})

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    issue_reg = ir.async_get(hass)
    issue = issue_reg.async_get_issue(DOMAIN, auth_issue_id(mock_config_entry.entry_id))
    assert issue is not None
    assert issue.translation_key == "auth_failed_scope"

    # Removing entry cleans up repair issues
    await hass.config_entries.async_remove(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert (
        issue_reg.async_get_issue(DOMAIN, auth_issue_id(mock_config_entry.entry_id))
        is None
    )


async def test_setup_401_creates_auth_repair(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test 401 during setup creates auth_failed repair issue."""
    mock_config_entry.add_to_hass(hass)
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", status=401, json={"fehler": "nope"})

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    issue_reg = ir.async_get(hass)
    issue = issue_reg.async_get_issue(DOMAIN, auth_issue_id(mock_config_entry.entry_id))
    assert issue is not None
    assert issue.translation_key == "auth_failed"


async def test_unreachable_repair_threshold_and_recovery(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test 3 consecutive connection failures create unreachable repair, cleared on recovery."""
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    coordinator = mock_config_entry.runtime_data
    issue_reg = ir.async_get(hass)

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", exc=aiohttp.ClientError("offline"))
    for _ in range(3):
        await coordinator.async_refresh()

    assert (
        issue_reg.async_get_issue(
            DOMAIN, unreachable_issue_id(mock_config_entry.entry_id)
        )
        is not None
    )

    # Recovery clears repair issue
    aioclient_mock.clear_requests()
    mock_standard_endpoints(aioclient_mock)
    await coordinator.async_refresh()
    assert (
        issue_reg.async_get_issue(
            DOMAIN, unreachable_issue_id(mock_config_entry.entry_id)
        )
        is None
    )


async def test_sse_push_refreshes_and_fires_events(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test live SSE stream updates entities immediately and fires styr_event on HA bus."""
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)

    received_bus_events: list[Event[Any]] = []
    hass.bus.async_listen(EVENT_STYR, received_bus_events.append)

    sse_done = asyncio.Event()
    sse_events = [
        StyrSseEvent(SSE_EVENT_LIST, {}),
        StyrSseEvent(SSE_EVENT_STOCK, {}),
        StyrSseEvent(SSE_EVENT_MEAL_PLAN, {}),
        StyrSseEvent(SSE_EVENT_RECIPES, {}),
        StyrSseEvent(SSE_EVENT_COOKING, {}),
        StyrSseEvent(
            SSE_EVENT_STATION_SCAN,
            {
                "station": "Küche",
                "lebensmittel_id": FOOD_ID_1,
                "name": "Milch",
                "aktion": "entnehmen",
                "menge": 1,
                "einheit": "l",
            },
        ),
        StyrSseEvent(
            SSE_EVENT_COOKING_TIMER_FINISHED,
            {
                "rezept_id": RECIPE_ID_1,
                "rezept_titel": "Spaghetti Bolognese",
                "timer_id": "t1",
                "schritt": 2,
                "text": "Soße fertig",
            },
        ),
        StyrSseEvent(
            SSE_EVENT_STOCK_BELOW_MIN,
            {
                "lebensmittel_id": FOOD_ID_1,
                "name": "Milch",
                "menge": 1,
                "mindestmenge": 2,
                "einheit": "l",
            },
        ),
    ]

    async def _fake_stream(
        self: Any, *, on_connected: Any = None
    ) -> AsyncIterator[StyrSseEvent]:
        if on_connected:
            on_connected()
        for ev in sse_events:
            yield ev
        sse_done.set()
        await asyncio.sleep(60)

    with patch(
        "custom_components.styr.api.StyrApiClient.async_stream_events",
        new=_fake_stream,
    ):
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await asyncio.wait_for(sse_done.wait(), timeout=5.0)
        await hass.async_block_till_done()

        coordinator = mock_config_entry.runtime_data
        assert coordinator.sse_connected is True
        assert coordinator.update_interval == POLLING_WHEN_SSE_CONNECTED
        assert len(received_bus_events) == 3
        scan = hass.states.get("event.styr_familie_beispiel_station_scan")
        assert scan is not None
        assert scan.attributes["event_type"] == "entnehmen"
        event_types = {ev.data["event_type"] for ev in received_bus_events}
        assert event_types == {
            SSE_EVENT_STATION_SCAN,
            SSE_EVENT_COOKING_TIMER_FINISHED,
            SSE_EVENT_STOCK_BELOW_MIN,
        }
        assert all(ev.data["instance_id"] == INSTANCE_ID for ev in received_bus_events)

        await hass.config_entries.async_unload(mock_config_entry.entry_id)
        await hass.async_block_till_done()


async def test_sse_reconnect_backoff_and_auth_error(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test SSE reconnects after disconnect and stops with reauth on 401/403."""
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)

    attempt = 0
    finished = asyncio.Event()

    async def _flaky_stream(
        self: Any, *, on_connected: Any = None
    ) -> AsyncIterator[StyrSseEvent]:
        nonlocal attempt
        attempt += 1
        if attempt == 1:
            raise StyrConnectionError("dropped")
        if attempt == 2:
            if on_connected:
                on_connected()
            yield StyrSseEvent(SSE_EVENT_LIST, {})
            return
        finished.set()
        raise StyrAuthError("revoked", status=401)

    with (
        patch(
            "custom_components.styr.api.StyrApiClient.async_stream_events",
            new=_flaky_stream,
        ),
        patch("custom_components.styr.coordinator.SSE_RECONNECT_BASE_DELAY", 0.01),
    ):
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await asyncio.wait_for(finished.wait(), timeout=5.0)
        await hass.async_block_till_done()

        issue_reg = ir.async_get(hass)
        assert (
            issue_reg.async_get_issue(
                DOMAIN, auth_issue_id(mock_config_entry.entry_id)
            )
            is not None
        )
        await hass.config_entries.async_unload(mock_config_entry.entry_id)


async def test_sse_scope_error_creates_scope_repair(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test 403 scope error in SSE triggers scope repair and reauth."""
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    done = asyncio.Event()

    async def _scope_stream(
        self: Any, *, on_connected: Any = None
    ) -> AsyncIterator[StyrSseEvent]:
        done.set()
        raise StyrScopeError("scope", status=403)
        yield  # pragma: no cover

    with patch(
        "custom_components.styr.api.StyrApiClient.async_stream_events",
        new=_scope_stream,
    ):
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await asyncio.wait_for(done.wait(), timeout=5.0)
        await hass.async_block_till_done()

        issue_reg = ir.async_get(hass)
        issue = issue_reg.async_get_issue(
            DOMAIN, auth_issue_id(mock_config_entry.entry_id)
        )
        assert issue is not None
        assert issue.translation_key == "auth_failed_scope"
        await hass.config_entries.async_unload(mock_config_entry.entry_id)


async def test_partial_refresh_updates_shopping_list(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test partial refresh updates only the targeted slice and tolerates API errors."""
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    coordinator = mock_config_entry.runtime_data
    aioclient_mock.clear_requests()
    mock_standard_endpoints(
        aioclient_mock,
        shopping_list={"offen": LIST_PAYLOAD["offen"][:1], "erledigt": []},
    )
    await coordinator.async_refresh_shopping_list()
    assert len(coordinator.data.shopping_list.offen) == 1

    # Partial refresh errors are caught without crashing
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE_URL}/api/v1/vorrat", exc=aiohttp.ClientError("err"))
    aioclient_mock.get(f"{BASE_URL}/api/v1/heute", exc=aiohttp.ClientError("err"))
    await coordinator.async_refresh_stock()
    assert coordinator.data is not None
