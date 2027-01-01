"""Event platform for Styr real-time household events."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.event import EventEntity, EventEntityDescription, EventExtraStoredData
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    SSE_EVENT_COOKING_TIMER_FINISHED,
    SSE_EVENT_STATION_SCAN,
    SSE_EVENT_STOCK_BELOW_MIN,
)
from .coordinator import StyrConfigEntry, StyrCoordinator
from .entity import StyrEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class StyrEventEntityDescription(EventEntityDescription):
    """Describe a Styr event entity."""

    sse_event_type: str
    default_event_type: str | None = None
    event_type_field: str | None = None


EVENT_DESCRIPTIONS: tuple[StyrEventEntityDescription, ...] = (
    StyrEventEntityDescription(
        key="station_scan",
        translation_key="station_scan",
        event_types=["einraeumen", "entnehmen"],
        sse_event_type=SSE_EVENT_STATION_SCAN,
        event_type_field="aktion",
    ),
    StyrEventEntityDescription(
        key="cooking_timer_finished",
        translation_key="cooking_timer_finished",
        event_types=["finished"],
        sse_event_type=SSE_EVENT_COOKING_TIMER_FINISHED,
        default_event_type="finished",
    ),
    StyrEventEntityDescription(
        key="stock_below_minimum",
        translation_key="stock_below_minimum",
        event_types=["below_minimum"],
        sse_event_type=SSE_EVENT_STOCK_BELOW_MIN,
        default_event_type="below_minimum",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StyrConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Styr event entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        StyrEventEntity(coordinator, description) for description in EVENT_DESCRIPTIONS
    )


class StyrEventEntity(StyrEntity, EventEntity):
    """Event entity triggered by Styr SSE events."""

    entity_description: StyrEventEntityDescription

    def __init__(
        self,
        coordinator: StyrCoordinator,
        description: StyrEventEntityDescription,
    ) -> None:
        """Initialize the Styr event entity."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    _details: dict[str, Any] | None = None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Do not restore private text from earlier grants."""
        if self.coordinator.include_event_details(self.entity_description.sse_event_type):
            return self._details
        return None

    async def async_get_last_event_data(self) -> EventExtraStoredData | None:
        """Only restore the event type after a restart."""
        data = await super().async_get_last_event_data()
        if data:
            data.last_event_attributes = None
        return data

    @callback
    def _handle_coordinator_update(self) -> None:
        if not self.coordinator.include_event_details(self.entity_description.sse_event_type):
            self._details = None
        super()._handle_coordinator_update()

    async def async_added_to_hass(self) -> None:
        """Subscribe to coordinator SSE event notifications."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.coordinator.async_add_event_listener(
                self.entity_description.sse_event_type,
                self._async_handle_event,
            )
        )

    @callback
    def _async_handle_event(
        self,
        _sse_event_type: str,
        payload: dict[str, Any],
    ) -> None:
        """Record an incoming SSE event on the entity."""
        if self.entity_description.event_type_field:
            raw_type = payload.get(self.entity_description.event_type_field)
            event_type = (
                str(raw_type)
                if isinstance(raw_type, str)
                and raw_type in (self.entity_description.event_types or ())
                else (self.entity_description.event_types or ["unknown"])[0]
            )
        else:
            event_type = self.entity_description.default_event_type or "triggered"

        self._details = (
            dict(payload) if self.coordinator.include_event_details(_sse_event_type) else None
        )
        self._trigger_event(event_type)
        self.async_write_ha_state()
