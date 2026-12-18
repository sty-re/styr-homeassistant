"""Button platform for the Styr integration."""

from __future__ import annotations

import asyncio
from datetime import timedelta

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import StyrApiError
from .const import DOMAIN
from .coordinator import StyrConfigEntry, StyrCoordinator
from .entity import StyrEntity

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

    _attr_translation_key = "add_missing_ingredients"

    def __init__(self, coordinator: StyrCoordinator) -> None:
        """Initialize the button entity."""
        super().__init__(coordinator, "add_missing_ingredients")

    async def async_press(self) -> None:
        """Add missing ingredients for the configured meal plan window."""
        today = dt_util.now().date()
        end = today + timedelta(days=max(self.coordinator.meal_plan_days - 1, 0))
        try:
            await self.coordinator.client.async_add_missing_to_list(
                start_date=today.isoformat(),
                end_date=end.isoformat(),
            )
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err

        await asyncio.gather(
            self.coordinator.async_refresh_shopping_list(),
            self.coordinator.async_refresh_meal_plan(),
        )
