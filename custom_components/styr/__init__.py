"""The Styr integration for Home Assistant."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType
from homeassistant.util.hass_dict import HassKey

from .api import StyrApiClient
from .const import DOMAIN, PLATFORMS
from .coordinator import StyrConfigEntry, StyrCoordinator
from .intent import async_register_assist_sentences
from .repairs import clear_entry_issues
from .services import async_setup_services

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

_KEY_ASSIST_UNSUB: HassKey[CALLBACK_TYPE] = HassKey(f"{DOMAIN}_assist_unsub")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the Styr component and register domain actions."""
    async_setup_services(hass)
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

    if _KEY_ASSIST_UNSUB not in hass.data:
        unsub = async_register_assist_sentences(hass)
        if unsub is not None:
            hass.data[_KEY_ASSIST_UNSUB] = unsub

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # The key works, so nobody has to enter another one after an earlier attempt failed
    for flow in list(entry.async_get_active_flows(hass, {SOURCE_REAUTH})):
        hass.config_entries.flow.async_abort(flow["flow_id"])
    coordinator.async_start_sse()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: StyrConfigEntry) -> bool:
    """Unload a Styr config entry."""
    await entry.runtime_data.async_stop_sse()
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    remaining_loaded = [
        other
        for other in hass.config_entries.async_entries(DOMAIN)
        if other.entry_id != entry.entry_id and other.state is ConfigEntryState.LOADED
    ]
    if unload_ok and not remaining_loaded and _KEY_ASSIST_UNSUB in hass.data:
        unsub = hass.data.pop(_KEY_ASSIST_UNSUB)
        unsub()

    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: StyrConfigEntry) -> None:
    """Handle removal of a Styr config entry."""
    clear_entry_issues(hass, entry.entry_id)
