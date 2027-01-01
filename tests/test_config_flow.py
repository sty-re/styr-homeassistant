"""Tests for the Styr config, discovery, reauth, reconfigure, and options flows."""

from __future__ import annotations

import asyncio
from pathlib import Path
import re
from typing import Any
from unittest.mock import patch

import aiohttp
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from custom_components.styr.const import (
    CONF_EXPIRING_SOON_DAYS,
    CONF_MEAL_PLAN_DAYS,
    CONF_POLLING_INTERVAL,
    DOMAIN,
    EXAMPLE_URL,
)
from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.service_info.hassio import HassioServiceInfo
from homeassistant.util.json import load_json_object

from .conftest import (
    API_KEY,
    BASE_URL,
    INFO_PAYLOAD,
    INSTANCE_ID,
    mock_standard_endpoints,
)


async def test_user_flow_success(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Test successful manual user config flow."""
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", json=INFO_PAYLOAD)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["description_placeholders"] == {"example_url": EXAMPLE_URL}

    with patch("custom_components.styr.async_setup_entry", return_value=True):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_URL: f"{BASE_URL}/", CONF_API_KEY: API_KEY},
        )

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "Styr (Familie Beispiel)"
    assert result2["data"] == {CONF_URL: BASE_URL, CONF_API_KEY: API_KEY}
    assert result2["result"].unique_id == INSTANCE_ID


@pytest.mark.parametrize(
    "name", ["strings.json", "translations/en.json", "translations/de.json"]
)
def test_texts_contain_no_addresses(name: str) -> None:
    """Hassfest rejects addresses in the texts, they come as placeholders."""
    text = (Path("custom_components/styr") / name).read_text(encoding="utf-8")
    assert not re.findall(r"https?://\w\S*", text)


async def test_user_flow_rejects_pleje(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Pleje also supplies version, instance ID and household name."""
    url = "http://pleje.example.net:3000"
    aioclient_mock.get(
        f"{url}/api/v1/info",
        json={
            "app": "pleje",
            "version": "0.2.0",
            "instanz_id": INSTANCE_ID,
            "haushalt_name": "Musterhaus",
            "funktionen": {"styr": True, "home_assistant": True},
        },
    )
    with patch("custom_components.styr.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={CONF_URL: url, CONF_API_KEY: "pleje_example"},
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize(
    "invalid_info",
    [{"instanz_id": None}, {"instanz_id": " "}, {"funktionen": ["other"]}],
)
async def test_user_flow_rejects_malformed_metadata(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    invalid_info: dict[str, object],
) -> None:
    """Never create an entry with an unusable instance identifier or metadata."""
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", json=INFO_PAYLOAD | invalid_info)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={CONF_URL: BASE_URL, CONF_API_KEY: API_KEY},
    )
    assert result["errors"] == {"base": "cannot_connect"}
    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize(
    "path", ["/einstellungen/kurzbefehle", "/anmelden?weiter=%2Fheute", "/#liste", "/api/v1/"]
)
async def test_user_flow_with_the_address_of_a_page(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, path: str
) -> None:
    """Whoever copies the address from the browser ends up at Styr itself."""
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", json=INFO_PAYLOAD)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with patch("custom_components.styr.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_URL: f"{BASE_URL}{path}", CONF_API_KEY: API_KEY}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_URL] == BASE_URL


async def test_user_flow_no_household_name(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Test title falls back to 'Styr' when haushalt_name is null."""
    info = {**INFO_PAYLOAD, "haushalt_name": None}
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", json=info)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with patch("custom_components.styr.async_setup_entry", return_value=True):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_URL: BASE_URL, CONF_API_KEY: API_KEY},
        )
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "Styr"


@pytest.mark.parametrize(
    ("url", "status", "exc", "expected_field", "expected_error"),
    [
        ("http://[::1", None, None, CONF_URL, "invalid_url"),
        ("http://:3000", None, None, CONF_URL, "invalid_url"),
        ("http://styr.local:65536", None, None, CONF_URL, "invalid_url"),
        ("http://user@styr.local", None, None, CONF_URL, "invalid_url"),
        ("http://styr local", None, None, CONF_URL, "invalid_url"),
        (BASE_URL, 301, None, "base", "redirected"),
        (BASE_URL, 404, None, "base", "cannot_connect"),
        ("ftp://invalid", None, None, CONF_URL, "invalid_url"),
        (BASE_URL, 401, None, "base", "invalid_auth"),
        (BASE_URL, 403, None, "base", "insufficient_scope"),
        (BASE_URL, None, aiohttp.ClientError("fail"), "base", "cannot_connect"),
        (BASE_URL, None, RuntimeError("boom"), "base", "unknown"),
    ],
)
async def test_user_flow_errors_and_recovery(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    url: str,
    status: int | None,
    exc: Exception | None,
    expected_field: str,
    expected_error: str,
) -> None:
    """Test error handling and recovery in user config flow."""
    if exc is not None:
        aioclient_mock.get(f"{BASE_URL}/api/v1/info", exc=exc)
    elif status is not None:
        aioclient_mock.get(
            f"{BASE_URL}/api/v1/info", status=status, json={"fehler": "err"}
        )

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_URL: url, CONF_API_KEY: API_KEY},
    )
    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"] == {expected_field: expected_error}

    suggestions = {
        key.schema: key.description["suggested_value"]
        for key in result2["data_schema"].schema
        if key.description
    }
    assert suggestions == ({} if expected_error == "invalid_url" else {CONF_URL: url})

    # Recover on retry
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", json=INFO_PAYLOAD)
    with patch("custom_components.styr.async_setup_entry", return_value=True):
        result3 = await hass.config_entries.flow.async_configure(
            result2["flow_id"],
            {CONF_URL: BASE_URL, CONF_API_KEY: API_KEY},
        )
    assert result3["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_already_configured(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test duplicate instance_id aborts as already_configured."""
    mock_config_entry.add_to_hass(hass)
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", json=INFO_PAYLOAD)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_URL: BASE_URL, CONF_API_KEY: API_KEY},
    )
    assert result2["type"] is FlowResultType.ABORT
    assert result2["reason"] == "already_configured"


async def test_hassio_discovery_flow_success(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Test Supervisor discovery from Styr HA app requires only clicking Submit."""
    aioclient_mock.get("http://local-styr:3000/api/v1/info", json=INFO_PAYLOAD)

    discovery = HassioServiceInfo(
        config={"host": "local-styr", "port": 3000, "api_key": API_KEY},
        name="Styr",
        slug="local_styr",
        uuid="abc123",
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_HASSIO},
        data=discovery,
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "hassio_confirm"

    with patch("custom_components.styr.async_setup_entry", return_value=True):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"], {}
        )
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["data"] == {
        CONF_URL: "http://local-styr:3000",
        CONF_API_KEY: API_KEY,
    }


async def test_hassio_discovery_updates_existing_entry(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test Supervisor discovery updates host/port/key on an existing instance."""
    mock_config_entry.add_to_hass(hass)
    new_key = "styr_ffffffffffffffffffffffffffffffff"
    aioclient_mock.get("https://styr-app:3443/api/v1/info", json=INFO_PAYLOAD)

    discovery = HassioServiceInfo(
        config={"host": "styr-app", "port": 3443, "ssl": True, "api_key": new_key},
        name="Styr",
        slug="local_styr",
        uuid="abc123",
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_HASSIO},
        data=discovery,
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_config_entry.data[CONF_URL] == "https://styr-app:3443"
    assert mock_config_entry.data[CONF_API_KEY] == new_key


@pytest.mark.parametrize(
    ("config_payload", "status", "expected_reason"),
    [
        ({"url": "http://local-styr:3000", "api_key": None}, None, "invalid_auth"),
        ({"url": "http://:3000", "api_key": API_KEY}, None, "cannot_connect"),
        ({"api_key": API_KEY}, None, "cannot_connect"),
        ({"host": "local-styr", "port": 3000, "api_key": ""}, None, "invalid_auth"),
        ({"url": "http://local-styr:3000", "api_key": API_KEY}, 403, "insufficient_scope"),
        ({"host": "local-styr", "port": 3000, "api_key": API_KEY}, 401, "invalid_auth"),
        ({"host": "local-styr", "port": 3000, "api_key": API_KEY}, 302, "redirected"),
    ],
)
async def test_hassio_discovery_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_payload: dict[str, object],
    status: int | None,
    expected_reason: str,
) -> None:
    """Test Supervisor discovery abort reasons on bad payloads or API errors."""
    if status is not None:
        aioclient_mock.get(
            "http://local-styr:3000/api/v1/info",
            status=status,
            json={"fehler": "nope"},
        )
    discovery = HassioServiceInfo(
        config=config_payload,  # type: ignore[arg-type]
        name="Styr",
        slug="local_styr",
        uuid="abc123",
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_HASSIO},
        data=discovery,
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == expected_reason


async def test_reauth_flow(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test reauth flow handles errors, wrong instance, and successful key update."""
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    # Bad key shows error
    aioclient_mock.clear_requests()
    aioclient_mock.get(
        f"{BASE_URL}/api/v1/info", status=401, json={"fehler": "abgewiesen"}
    )
    result_err = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "styr_bad"}
    )
    assert result_err["type"] is FlowResultType.FORM
    assert result_err["errors"] == {"base": "invalid_auth"}

    # Wrong instance aborts
    aioclient_mock.clear_requests()
    aioclient_mock.get(
        f"{BASE_URL}/api/v1/info",
        json={**INFO_PAYLOAD, "instanz_id": "99999999-0000-4000-8000-000000000000"},
    )
    result_wrong = await hass.config_entries.flow.async_configure(
        result_err["flow_id"], {CONF_API_KEY: "styr_other"}
    )
    assert result_wrong["type"] is FlowResultType.ABORT
    assert result_wrong["reason"] == "wrong_instance"

    # Start fresh reauth and succeed
    aioclient_mock.clear_requests()
    mock_standard_endpoints(aioclient_mock)
    new_key = "styr_newkey0123456789abcdef0123456"
    result_ok_init = await mock_config_entry.start_reauth_flow(hass)
    result_ok = await hass.config_entries.flow.async_configure(
        result_ok_init["flow_id"], {CONF_API_KEY: new_key}
    )
    await hass.async_block_till_done()
    assert result_ok["type"] is FlowResultType.ABORT
    assert result_ok["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_API_KEY] == new_key


async def test_reconfigure_flow(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test reconfigure flow updates URL/API key and validates instance_id."""
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    result = await mock_config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    # Invalid URL
    result_bad_url = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_URL: "not-a-url", CONF_API_KEY: API_KEY},
    )
    assert result_bad_url["errors"] == {CONF_URL: "invalid_url"}
    assert all(
        not key.description
        for key in result_bad_url["data_schema"].schema
        if key.schema == CONF_API_KEY
    )

    # Connection error
    new_url = "http://styr-new.local:3000"
    aioclient_mock.get(f"{new_url}/api/v1/info", exc=aiohttp.ClientError("down"))
    result_conn = await hass.config_entries.flow.async_configure(
        result_bad_url["flow_id"],
        {CONF_URL: new_url, CONF_API_KEY: API_KEY},
    )
    assert result_conn["errors"] == {"base": "cannot_connect"}

    # Success
    aioclient_mock.clear_requests()
    mock_standard_endpoints(aioclient_mock, base_url=new_url)
    result_ok = await hass.config_entries.flow.async_configure(
        result_conn["flow_id"],
        {CONF_URL: f"{new_url}/", CONF_API_KEY: API_KEY},
    )
    await hass.async_block_till_done()
    assert result_ok["type"] is FlowResultType.ABORT
    assert result_ok["reason"] == "reconfigure_successful"
    assert mock_config_entry.data[CONF_URL] == new_url


async def test_options_flow(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test options flow saves expiring soon window, meal plan days, and polling interval."""
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    result2 = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_EXPIRING_SOON_DAYS: 7,
            CONF_MEAL_PLAN_DAYS: 14,
            CONF_POLLING_INTERVAL: 120,
        },
    )
    await hass.async_block_till_done()

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert mock_config_entry.options == {
        CONF_EXPIRING_SOON_DAYS: 7,
        CONF_MEAL_PLAN_DAYS: 14,
        CONF_POLLING_INTERVAL: 120,
    }


async def test_hassio_recovers_failed_setup(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """A replacement app key should also recover entries that failed on startup."""
    mock_config_entry.add_to_hass(hass)
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", status=401)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is config_entries.ConfigEntryState.SETUP_ERROR
    assert hass.config_entries.flow.async_progress_by_handler(DOMAIN)

    aioclient_mock.clear_requests()
    mock_standard_endpoints(aioclient_mock)
    discovery = HassioServiceInfo(
        config={"url": BASE_URL, "api_key": "styr_replacement"},
        name="Styr",
        slug="local_styr",
        uuid="abc123",
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_HASSIO}, data=discovery
    )
    await hass.async_block_till_done()
    assert result["reason"] == "already_configured"
    assert mock_config_entry.data[CONF_API_KEY] == "styr_replacement"
    assert mock_config_entry.state is config_entries.ConfigEntryState.LOADED
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)


async def test_hassio_new_key_while_the_entry_loads(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A new key counts even if the entry is being set up with the old one."""
    mock_config_entry.add_to_hass(hass)
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", json=INFO_PAYLOAD)
    keys: list[str] = []
    asked, answered = asyncio.Event(), asyncio.Event()

    async def _setup(_hass: HomeAssistant, entry: MockConfigEntry) -> bool:
        keys.append(entry.data[CONF_API_KEY])
        asked.set()
        if len(keys) == 1:
            await answered.wait()
        return True

    discovery = HassioServiceInfo(
        config={"url": BASE_URL, "api_key": "styr_replacement"},
        name="Styr",
        slug="local_styr",
        uuid="abc123",
    )
    with (
        patch("custom_components.styr.async_setup_entry", _setup),
        patch("custom_components.styr.async_unload_entry", return_value=True),
    ):
        setup = hass.async_create_task(
            hass.config_entries.async_setup(mock_config_entry.entry_id)
        )
        await asked.wait()
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_HASSIO}, data=discovery
        )
        assert result["reason"] == "already_configured"
        answered.set()
        await setup
        await hass.async_block_till_done()
    assert keys == [API_KEY, "styr_replacement"]
    assert mock_config_entry.state is config_entries.ConfigEntryState.LOADED


APP_URL = "http://local-styr:3000"
OTHER_INSTANCE = {**INFO_PAYLOAD, "instanz_id": "99999999-0000-4000-8000-000000000000"}


async def _discover(
    hass: HomeAssistant, api_key: str = API_KEY, slug: str = "local_styr"
) -> dict[str, Any]:
    """Pass on what the Supervisor knows about a Styr app."""
    host = slug.replace("_", "-")
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_HASSIO},
        data=HassioServiceInfo(
            config={"host": host, "port": 3000, "api_key": api_key},
            name="Styr",
            slug=slug,
            uuid="abc123",
        ),
    )
    return dict(result)


@pytest.mark.parametrize("info", [OTHER_INSTANCE, INFO_PAYLOAD])
async def test_new_discovery_replaces_the_card_of_the_app(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, info: dict[str, Any]
) -> None:
    """The old key goes with its card, after a reinstallation and with a new key."""
    second_app = {**INFO_PAYLOAD, "instanz_id": "77777777-0000-4000-8000-000000000000"}
    aioclient_mock.get(f"{APP_URL}/api/v1/info", json=INFO_PAYLOAD)
    aioclient_mock.get("http://other-styr:3000/api/v1/info", json=second_app)
    await _discover(hass)
    other = await _discover(hass, slug="other_styr")

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{APP_URL}/api/v1/info", json=info)
    new = await _discover(hass, "styr_new")
    assert new["step_id"] == "hassio_confirm"
    waiting = {flow["flow_id"] for flow in hass.config_entries.flow.async_progress()}
    assert waiting == {other["flow_id"], new["flow_id"]}
    with patch("custom_components.styr.async_setup_entry", return_value=True):
        created = await hass.config_entries.flow.async_configure(new["flow_id"], {})
    assert created["type"] is FlowResultType.CREATE_ENTRY
    assert created["result"].unique_id == info["instanz_id"]
    assert created["data"] == {CONF_URL: APP_URL, CONF_API_KEY: "styr_new"}


async def test_useless_discovery_keeps_the_card(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A card that works does not go for one that does not."""
    aioclient_mock.get(f"{APP_URL}/api/v1/info", json=INFO_PAYLOAD)
    card = await _discover(hass)
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{APP_URL}/api/v1/info", status=401, json={"fehler": "x"})
    assert (await _discover(hass, "styr_bad"))["reason"] == "invalid_auth"
    [waiting] = hass.config_entries.flow.async_progress()
    assert waiting["flow_id"] == card["flow_id"]


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ({"status": 401, "json": {"fehler": "x"}}, "invalid_auth"),
        ({"exc": RuntimeError("boom")}, "unknown"),
        ({"json": OTHER_INSTANCE}, "instance_changed"),
    ],
)
async def test_card_is_checked_again(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, answer: dict[str, Any], reason: str
) -> None:
    """A card that no longer fits the app sets up nothing."""
    aioclient_mock.get(f"{APP_URL}/api/v1/info", json=INFO_PAYLOAD)
    card = await _discover(hass)
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{APP_URL}/api/v1/info", **answer)
    with patch("custom_components.styr.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(card["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_card_waits_for_an_app_that_does_not_answer(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Confirming during a restart of the app keeps the card.

    The Supervisor announces the app only once, so the card would not come back.
    """
    aioclient_mock.get(f"{APP_URL}/api/v1/info", json=INFO_PAYLOAD)
    card = await _discover(hass)
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{APP_URL}/api/v1/info", exc=aiohttp.ClientError("starting"))
    result = await hass.config_entries.flow.async_configure(card["flow_id"], {})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "hassio_confirm"
    assert result["errors"] == {"base": "app_cannot_connect"}
    assert not hass.config_entries.async_entries(DOMAIN)

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{APP_URL}/api/v1/info", json=INFO_PAYLOAD)
    with patch("custom_components.styr.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(card["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_URL] == APP_URL


async def test_hassio_new_key_while_the_old_one_is_rejected(
    hass: HomeAssistant,
    issue_registry: ir.IssueRegistry,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Nobody is asked for a key once the entry works with the new one."""
    mock_config_entry.add_to_hass(hass)
    asked, answered = asyncio.Event(), asyncio.Event()

    async def _reject(method: str, url: Any, _data: Any) -> AiohttpClientMockResponse:
        asked.set()
        await answered.wait()
        return AiohttpClientMockResponse(method, url, status=401, json={"fehler": "nein"})

    aioclient_mock.get(re.compile(f"{BASE_URL}/.*"), side_effect=_reject)
    mock_standard_endpoints(aioclient_mock, base_url=APP_URL)
    setup = hass.async_create_task(hass.config_entries.async_setup(mock_config_entry.entry_id))
    await asked.wait()
    assert (await _discover(hass, "styr_new"))["reason"] == "already_configured"
    answered.set()
    await setup
    await hass.async_block_till_done()
    assert mock_config_entry.state is config_entries.ConfigEntryState.LOADED
    assert not hass.config_entries.flow.async_progress()
    assert not issue_registry.issues


async def test_waiting_discovery_does_not_block_the_user(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Styr can be added by hand while its discovery is still waiting."""
    aioclient_mock.get(f"{APP_URL}/api/v1/info", json=INFO_PAYLOAD)
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", json=INFO_PAYLOAD)
    aioclient_mock.get("http://other-styr:3000/api/v1/info", json=INFO_PAYLOAD)
    await _discover(hass)
    # The same Styr does not get a second card, even if another app names it
    assert (await _discover(hass, slug="other_styr"))["reason"] == "already_in_progress"

    with patch("custom_components.styr.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={CONF_URL: BASE_URL, CONF_API_KEY: API_KEY},
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert not hass.config_entries.flow.async_progress()


@pytest.mark.parametrize("source", ["reauth", "reconfigure"])
async def test_waiting_discovery_does_not_hide_another_instance(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    source: str,
) -> None:
    """After a reinstallation the old entry says so, with or without the new card."""
    mock_config_entry.add_to_hass(hass)
    aioclient_mock.get(f"{APP_URL}/api/v1/info", json=OTHER_INSTANCE)
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", json=OTHER_INSTANCE)
    card = await _discover(hass)
    assert card["step_id"] == "hassio_confirm"
    if source == "reauth":
        form = await mock_config_entry.start_reauth_flow(hass)
        user_input = {CONF_API_KEY: "styr_new"}
    else:
        form = await mock_config_entry.start_reconfigure_flow(hass)
        user_input = {CONF_URL: BASE_URL, CONF_API_KEY: "styr_new"}
    result = await hass.config_entries.flow.async_configure(form["flow_id"], user_input)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_instance"


def _flow_texts(name: str) -> dict[str, dict[str, str]]:
    """Return the errors and abort reasons of the setup in one language."""
    texts: Any = load_json_object(Path("custom_components/styr") / name)
    return {kind: texts["config"][kind] for kind in ("error", "abort")}


def test_every_flow_error_is_translated() -> None:
    """No dialog ends with a bare key instead of a sentence."""
    english, german = _flow_texts("translations/en.json"), _flow_texts("translations/de.json")
    assert _flow_texts("strings.json") == english
    server = {"cannot_connect", "insufficient_scope", "invalid_auth", "redirected", "unknown"}
    for texts in (english, german):
        assert texts["error"].keys() == server | {
            "pair_denied",
            "pair_expired",
            "pair_invalid",
            "pair_pending",
            "pair_rate_limit",
            "pair_unsupported",
            "app_cannot_connect",
            "invalid_url",
            "redirected_reauth",
        }
        assert texts["abort"].keys() == server | {
            "already_configured",
            "instance_changed",
            "reauth_successful",
            "reconfigure_successful",
            "wrong_instance",
        }
    # Whoever signs in again after a reinstallation is not led in circles
    assert "delete this entry" in english["abort"]["wrong_instance"]
    assert "lösche diesen Eintrag" in german["abort"]["wrong_instance"]


@pytest.mark.parametrize("app_first", [False, True])
async def test_empty_household_remove_and_reinstall(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    disable_sse: None,
    app_first: bool,
) -> None:
    """Set up an empty household, remove it and reconnect by the other route."""
    for app in (app_first, not app_first):
        url = "http://local-styr:3000" if app else BASE_URL
        aioclient_mock.clear_requests()
        mock_standard_endpoints(
            aioclient_mock,
            base_url=url,
            info={**INFO_PAYLOAD, "haushalt_name": None},
            today={
                "heute": "2026-12-29",
                "liste_offen_anzahl": 0,
                "vorrat_nachschub_anzahl": 0,
                "vorrat_eingang_anzahl": 0,
                "ablaufend_anzahl": 0,
            },
            shopping_list={"offen": [], "erledigt": []},
            stock={"bestand": [], "nachschub_anzahl": 0},
            meal_plan={"von": "2026-12-29", "bis": "2027-01-04", "eintraege": []},
            recipes={"rezepte": []},
        )
        if app:
            flow = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": config_entries.SOURCE_HASSIO},
                data=HassioServiceInfo(
                    config={"host": "local-styr", "port": 3000, "api_key": API_KEY},
                    name="Styr",
                    slug="local_styr",
                    uuid="abc123",
                ),
            )
            assert flow["step_id"] == "hassio_confirm"
            result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
        else:
            flow = await hass.config_entries.flow.async_init(
                DOMAIN, context={"source": config_entries.SOURCE_USER}
            )
            result = await hass.config_entries.flow.async_configure(
                flow["flow_id"], {CONF_URL: url, CONF_API_KEY: API_KEY}
            )
        await hass.async_block_till_done()
        assert result["type"] is FlowResultType.CREATE_ENTRY
        entry = result["result"]
        assert entry.state is config_entries.ConfigEntryState.LOADED
        assert entry.unique_id == INSTANCE_ID
        assert [state.state for state in hass.states.async_all("todo")] == ["0"]
        await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()
        assert not hass.config_entries.async_entries(DOMAIN)
        assert not hass.states.async_all("todo")
