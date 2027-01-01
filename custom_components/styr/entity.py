"""Base entity class for the Styr integration."""

from __future__ import annotations

from urllib.parse import urlparse

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import StyrApiError, StyrConnectionError, StyrScopeError
from .const import DOMAIN, MANUFACTURER
from .coordinator import StyrCoordinator
from .helpers import is_loopback, normalize_url
from .models import StyrInfo


def configuration_url(info: StyrInfo, base_url: str) -> str:
    """Return the address that opens Styr in a browser."""
    # Without its public address, Styr names localhost
    if (link := normalize_url(info.link or "")) and not is_loopback(link):
        return link
    # An app is reached by its name in the network of the Supervisor, which browsers
    # do not know. Its page in Home Assistant works for them.
    slug = (info.ha_pfad or "").removeprefix("/app/")
    if slug and slug.replace("_", "-") == urlparse(base_url).hostname:
        return f"homeassistant://app/{slug}"
    return base_url


def action_error(err: StyrApiError) -> HomeAssistantError:
    """Return what to say when Styr has not done what somebody asked for."""
    if isinstance(err, StyrScopeError):
        return HomeAssistantError(translation_domain=DOMAIN, translation_key="permission")
    if isinstance(err, StyrConnectionError) and err.status is None:
        # The reason is of no use to them, it is about sockets
        return HomeAssistantError(translation_domain=DOMAIN, translation_key="cannot_connect")
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key="api_error",
        translation_placeholders={"error": err.message},
    )


class StyrEntity(CoordinatorEntity[StyrCoordinator]):
    """Base entity representing a feature of a Styr household instance."""

    _attr_has_entity_name = True
    permissions: tuple[str, ...] = ()

    @property
    def available(self) -> bool:
        """Unavailable areas are not empty areas."""
        return super().available and self.coordinator.allows(*self.permissions)

    def __init__(self, coordinator: StyrCoordinator, key: str) -> None:
        """Initialize the Styr entity."""
        super().__init__(coordinator)
        info = coordinator.data.info
        instance_id = info.instanz_id
        self._attr_unique_id = f"{instance_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, instance_id)},
            name=coordinator.device_name,
            manufacturer=MANUFACTURER,
            model="Styr",
            sw_version=info.version,
            configuration_url=configuration_url(info, coordinator.client.base_url),
            entry_type=DeviceEntryType.SERVICE,
        )
