"""Binary sensor platform for the Styr integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import StyrConfigEntry, StyrCoordinator, StyrData
from .entity import StyrEntity
from .models import StyrStockItem

PARALLEL_UPDATES = 0


def _items_due_today_or_expired(data: StyrData) -> list[StyrStockItem]:
    """Return in-stock items expiring today (tage_bis == 0) or already expired (< 0)."""
    return [
        item
        for item in data.stock.bestand
        if item.menge > 0 and item.tage_bis is not None and item.tage_bis <= 0
    ]


@dataclass(frozen=True, kw_only=True)
class StyrBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Describe a Styr binary sensor entity."""

    is_on_fn: Callable[[StyrCoordinator, StyrData], bool]
    attrs_fn: Callable[[StyrCoordinator, StyrData], dict[str, Any]] | None = None


BINARY_SENSOR_DESCRIPTIONS: tuple[StyrBinarySensorEntityDescription, ...] = (
    StyrBinarySensorEntityDescription(
        key="expires_today",
        translation_key="expires_today",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda _c, data: len(_items_due_today_or_expired(data)) > 0,
        attrs_fn=lambda _c, data: {
            "expiring_today": [
                item.name
                for item in _items_due_today_or_expired(data)
                if item.tage_bis == 0
            ],
            "expired": [
                item.name
                for item in _items_due_today_or_expired(data)
                if item.tage_bis is not None and item.tage_bis < 0
            ],
            "count": len(_items_due_today_or_expired(data)),
        },
    ),
    StyrBinarySensorEntityDescription(
        key="sse_connected",
        translation_key="sse_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        is_on_fn=lambda coordinator, _d: coordinator.sse_connected,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StyrConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Styr binary sensor entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        StyrBinarySensorEntity(coordinator, description)
        for description in BINARY_SENSOR_DESCRIPTIONS
    )


class StyrBinarySensorEntity(StyrEntity, BinarySensorEntity):
    """Binary sensor entity for Styr."""

    entity_description: StyrBinarySensorEntityDescription

    def __init__(
        self,
        coordinator: StyrCoordinator,
        description: StyrBinarySensorEntityDescription,
    ) -> None:
        """Initialize the Styr binary sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        """Return whether the binary sensor is active."""
        return self.entity_description.is_on_fn(self.coordinator, self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra state attributes."""
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator, self.coordinator.data)
