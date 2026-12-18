"""Tests for the Styr config, discovery, reauth, reconfigure, and options flows."""

from __future__ import annotations

from unittest.mock import patch

import aiohttp
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.styr.const import (
    CONF_EXPIRING_SOON_DAYS,
    CONF_MEAL_PLAN_DAYS,
    CONF_POLLING_INTERVAL,
    DOMAIN,
)
from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.hassio import HassioServiceInfo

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

    with patch("custom_components.styr.async_setup_entry", return_value=True):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_URL: f"{BASE_URL}/", CONF_API_KEY: API_KEY},
        )

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "Styr (Familie Beispiel)"
    assert result2["data"] == {CONF_URL: BASE_URL, CONF_API_KEY: API_KEY}
    assert result2["result"].unique_id == INSTANCE_ID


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
        ({"api_key": API_KEY}, None, "cannot_connect"),
        ({"host": "local-styr", "port": 3000, "api_key": ""}, None, "invalid_auth"),
        ({"url": "http://local-styr:3000", "api_key": API_KEY}, 403, "insufficient_scope"),
        ({"host": "local-styr", "port": 3000, "api_key": API_KEY}, 401, "invalid_auth"),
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
