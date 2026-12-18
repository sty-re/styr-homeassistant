"""The Styr integration for Home Assistant."""

from __future__ import annotations

from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import StyrApiClient
from .const import DOMAIN, PLATFORMS
from .coordinator import StyrConfigEntry, StyrCoordinator
from .repairs import clear_entry_issues

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the Styr component."""
    return True


async def async_setup_entry(hass: HomeAssistant, entry: StyrConfigEntry) -> bool:
    """Set up Styr from a config entry."""
    client = StyrApiClient(
        base_url=str(entry.data[CONF_URL]),
        api_key=str(entry.data[CONF_API_KEY]),
        session=async_get_clientsession(hass),
    )
    coordinator = StyrCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    coordinator.async_start_sse()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: StyrConfigEntry) -> bool:
    """Unload a Styr config entry."""
    await entry.runtime_data.async_stop_sse()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: StyrConfigEntry) -> None:
    """Handle removal of a Styr config entry."""
    clear_entry_issues(hass, entry.entry_id)
