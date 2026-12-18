"""Base entity class for the Styr integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import StyrCoordinator


class StyrEntity(CoordinatorEntity[StyrCoordinator]):
    """Base entity representing a feature of a Styr household instance."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: StyrCoordinator, key: str) -> None:
        """Initialize the Styr entity."""
        super().__init__(coordinator)
        instance_id = coordinator.data.info.instanz_id
        self._attr_unique_id = f"{instance_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, instance_id)},
            name=coordinator.device_name,
            manufacturer=MANUFACTURER,
            model="Styr",
            sw_version=coordinator.data.info.version,
            configuration_url=coordinator.client.base_url,
            entry_type=DeviceEntryType.SERVICE,
        )
