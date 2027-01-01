"""Image platform for today's Styr recipe photo."""

from __future__ import annotations

import logging

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import StyrApiError, StyrAuthError
from .coordinator import StyrConfigEntry, StyrCoordinator
from .entity import StyrEntity

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StyrConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Styr today's recipe image entity."""
    async_add_entities([StyrTodaysRecipeImageEntity(hass, entry.runtime_data)])


class StyrTodaysRecipeImageEntity(StyrEntity, ImageEntity):
    """Image entity displaying the photo of today's planned recipe."""

    permissions = ("essen",)
    _attr_translation_key = "todays_recipe_image"

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: StyrCoordinator,
    ) -> None:
        """Initialize the recipe image entity."""
        StyrEntity.__init__(self, coordinator, "todays_recipe_image")
        ImageEntity.__init__(self, hass)
        self._current_recipe_id: str | None = None
        self._current_recipe_modified: str | None = None
        self._recipe_image_bytes: bytes | None = None
        self._recipe_image_etag: str | None = None
        self._sync_recipe_marker()

    def _today_recipe_with_photo(self) -> tuple[str | None, str | None]:
        """Return (recipe_id, modified_marker) for today's first meal that has a photo."""
        if not self.available:
            return None, None
        data = self.coordinator.data
        for meal in data.today.essen_heute:
            if meal.rezept_id and meal.bild_url:
                modified = (
                    data.today_recipe.geaendert_am
                    if data.today_recipe and data.today_recipe.id == meal.rezept_id
                    else meal.bild_url
                )
                return meal.rezept_id, modified
        return None, None

    @callback
    def _sync_recipe_marker(self) -> None:
        """Track changes to today's recipe photo and bump image_last_updated."""
        recipe_id, modified = self._today_recipe_with_photo()
        if (
            recipe_id != self._current_recipe_id
            or modified != self._current_recipe_modified
        ):
            self._current_recipe_id = recipe_id
            self._current_recipe_modified = modified
            self._recipe_image_bytes = None
            self._recipe_image_etag = None
            self._attr_image_last_updated = (
                dt_util.utcnow() if recipe_id is not None else None
            )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        self._sync_recipe_marker()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        """Return bytes of today's recipe photo, using ETag caching."""
        recipe_id = self._current_recipe_id
        if recipe_id is None:
            return None

        try:
            result = await self.coordinator.client.async_get_recipe_image(
                recipe_id, etag=self._recipe_image_etag
            )
        except StyrAuthError:
            self._recipe_image_bytes = self._recipe_image_etag = None
            return None
        except StyrApiError as err:
            _LOGGER.debug("Failed to fetch recipe photo for %s: %s", recipe_id, err)
            return self._recipe_image_bytes

        if result is None:
            self._recipe_image_bytes = None
            self._recipe_image_etag = None
            return None

        if result.not_modified and self._recipe_image_bytes is not None:
            return self._recipe_image_bytes

        if recipe_id != self._current_recipe_id or not self.available:
            return None
        self._recipe_image_bytes = result.data
        self._recipe_image_etag = result.etag
        if result.content_type:
            self._attr_content_type = result.content_type.split(";", 1)[0].strip()
        return self._recipe_image_bytes
