"""Test an address that leads to another one, over real HTTP.

A client that follows drops the API key on the way, so the other address would reject it.
That must not look like a wrong key.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestServer
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.styr.api import StyrApiClient, StyrRedirectError
from custom_components.styr.const import DOMAIN
from custom_components.styr.repairs import unreachable_issue_id
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_RECONFIGURE,
    SOURCE_USER,
    ConfigEntryState,
)
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .conftest import (
    API_KEY,
    INFO_PAYLOAD,
    INSTANCE_ID,
    LIST_PAYLOAD,
    MEAL_PLAN_PAYLOAD,
    RECIPE_DETAIL_PAYLOAD,
    RECIPE_ID_1,
    RECIPES_PAYLOAD,
    STOCK_PAYLOAD,
    TODAY_PAYLOAD,
)

PAYLOADS: dict[str, Any] = {
    "info": INFO_PAYLOAD,
    "heute": TODAY_PAYLOAD,
    "liste": LIST_PAYLOAD,
    "vorrat": STOCK_PAYLOAD,
    "essensplan": MEAL_PLAN_PAYLOAD,
    "rezepte": RECIPES_PAYLOAD,
    f"rezepte/{RECIPE_ID_1}": RECIPE_DETAIL_PAYLOAD,
}


class FakeServer:
    """Styr, or a proxy in front of it that leads to another address."""

    def __init__(self) -> None:
        """Answer without a redirect at first."""
        self.target: str | None = None
        self.requests: list[str] = []
        self.stream_ends = asyncio.Event()

    @asynccontextmanager
    async def run(self) -> AsyncGenerator[str]:
        """Start the server and return its address."""
        app = web.Application()
        app.router.add_get("/api/v1/{name:.+}", self._answer)
        async with TestServer(app) as server:
            try:
                yield str(server.make_url("")).rstrip("/")
            finally:
                # The server would wait a minute for an open stream
                self.stream_ends.set()

    async def _answer(self, request: web.Request) -> web.StreamResponse:
        name = request.match_info["name"]
        self.requests.append(name)
        if self.target is not None:
            location = f"{self.target}{request.path_qs}"
            return web.Response(status=308, headers={"Location": location})
        if request.headers.get("Authorization") != f"Bearer {API_KEY}":
            return web.json_response({"fehler": "Ungültiger Schlüssel"}, status=401)
        if name != "ereignisse":
            return web.json_response(PAYLOADS[name])
        stream = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await stream.prepare(request)
        await stream.write(b": herzschlag\n\n")
        await self.stream_ends.wait()
        return stream


def make_entry(url: str) -> MockConfigEntry:
    """Create an entry for the address of a server that is running."""
    return MockConfigEntry(
        domain=DOMAIN, unique_id=INSTANCE_ID, data={CONF_URL: url, CONF_API_KEY: API_KEY}
    )


@pytest.mark.usefixtures("socket_enabled")
@pytest.mark.parametrize(
    ("source", "error"),
    [
        (SOURCE_USER, "redirected"),
        (SOURCE_RECONFIGURE, "redirected"),
        # This form has no field for the address
        (SOURCE_REAUTH, "redirected_reauth"),
    ],
)
async def test_forms_name_the_redirect(hass: HomeAssistant, source: str, error: str) -> None:
    """Test nobody creates new keys because of a wrong address."""
    proxy, styr = FakeServer(), FakeServer()
    async with styr.run() as proxy.target, proxy.run() as url:
        user_input = {CONF_URL: url, CONF_API_KEY: API_KEY}
        entry = make_entry(url)
        if source == SOURCE_USER:
            form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": source})
        else:
            entry.add_to_hass(hass)
            if source == SOURCE_REAUTH:
                user_input.pop(CONF_URL)
                form = await entry.start_reauth_flow(hass)
            else:
                form = await entry.start_reconfigure_flow(hass)
        result = await hass.config_entries.flow.async_configure(form["flow_id"], user_input)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}
    assert proxy.requests == ["info"]
    assert not styr.requests


@pytest.mark.usefixtures("socket_enabled")
async def test_running_entry_asks_for_no_key(
    hass: HomeAssistant, issue_registry: ir.IssueRegistry
) -> None:
    """Test a proxy that starts to redirect is an outage, for the event stream as well."""
    proxy, styr = FakeServer(), FakeServer()
    async with styr.run() as target, proxy.run() as url:
        entry = make_entry(url)
        entry.add_to_hass(hass)
        with patch("custom_components.styr.coordinator.SSE_RECONNECT_BASE_DELAY", 0.01):
            assert await hass.config_entries.async_setup(entry.entry_id)
            coordinator = entry.runtime_data
            async with asyncio.timeout(5):
                while not coordinator.sse_connected:  # noqa: ASYNC110
                    await asyncio.sleep(0.01)
                await hass.async_block_till_done()

                proxy.requests.clear()
                proxy.target = target
                proxy.stream_ends.set()
                while proxy.requests.count("ereignisse") < 2:  # noqa: ASYNC110
                    await asyncio.sleep(0.01)
        assert coordinator.sse_connected is False
        for _ in range(3):
            await coordinator.async_refresh()
        assert coordinator.last_update_success is False
        assert entry.state is ConfigEntryState.LOADED
        assert not hass.config_entries.flow.async_progress()
        assert [issue_id for _, issue_id in issue_registry.issues] == [
            unreachable_issue_id(entry.entry_id)
        ]
        assert not styr.requests
        await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.usefixtures("socket_enabled")
async def test_recipe_image_is_not_fetched_elsewhere(hass: HomeAssistant) -> None:
    """Test the photo of a recipe comes from Styr itself or not at all."""
    proxy, styr = FakeServer(), FakeServer()
    async with styr.run() as proxy.target, proxy.run() as url:
        client = StyrApiClient(url, API_KEY, async_get_clientsession(hass))
        with pytest.raises(StyrRedirectError):
            await client.async_get_recipe_image(RECIPE_ID_1)
    assert not styr.requests
