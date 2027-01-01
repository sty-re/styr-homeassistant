"""Button platform for the Styr integration."""

from __future__ import annotations

from datetime import date, timedelta

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import StyrApiError
from .coordinator import StyrConfigEntry, StyrCoordinator
from .entity import StyrEntity, action_error

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StyrConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Styr button entity."""
    async_add_entities([StyrAddMissingIngredientsButton(entry.runtime_data)])


class StyrAddMissingIngredientsButton(StyrEntity, ButtonEntity):
    """Button to add missing ingredients for the meal plan to the shopping list."""

    permissions = ("liste", "liste_aendern", "essen")
    _attr_translation_key = "add_missing_ingredients"

    def __init__(self, coordinator: StyrCoordinator) -> None:
        """Initialize the button entity."""
        super().__init__(coordinator, "add_missing_ingredients")

    async def async_press(self) -> None:
        """Add missing ingredients for the configured meal plan window."""
        self.coordinator.require(*self.permissions)
        today = date.fromisoformat(self.coordinator.data.today.heute)
        end = today + timedelta(days=max(self.coordinator.meal_plan_days - 1, 0))
        try:
            await self.coordinator.client.async_add_missing_to_list(
                start_date=today.isoformat(),
                end_date=end.isoformat(),
            )
        except StyrApiError as err:
            raise action_error(err) from err

        await self.coordinator.async_refresh()
