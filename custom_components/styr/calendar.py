"""Calendar platform for the Styr meal plan."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.calendar import (
    CalendarEntity,
    CalendarEntityFeature,
    CalendarEvent,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import UNSET, StyrApiError, UnsetType
from .const import DOMAIN, MAX_MEAL_PLAN_QUERY_DAYS
from .coordinator import StyrConfigEntry, StyrCoordinator
from .entity import StyrEntity
from .models import StyrMealPlanEntry

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StyrConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Styr meal plan calendar entity."""
    async_add_entities([StyrMealPlanCalendarEntity(entry.runtime_data)])


class StyrMealPlanCalendarEntity(StyrEntity, CalendarEntity):
    """Calendar entity representing the Styr meal plan."""

    _attr_translation_key = "meal_plan"
    _attr_supported_features = (
        CalendarEntityFeature.CREATE_EVENT
        | CalendarEntityFeature.UPDATE_EVENT
        | CalendarEntityFeature.DELETE_EVENT
    )

    def __init__(self, coordinator: StyrCoordinator) -> None:
        """Initialize the meal plan calendar entity."""
        super().__init__(coordinator, "meal_plan")

    def _recipe_description(self, recipe_id: str | None) -> str | None:
        """Look up optional recipe description from cached recipes."""
        if not recipe_id:
            return None
        for recipe in self.coordinator.data.recipes:
            if recipe.id == recipe_id:
                return recipe.beschreibung
        return None

    def _to_calendar_event(self, entry: StyrMealPlanEntry) -> CalendarEvent:
        """Convert a Styr meal plan entry to a Home Assistant all-day CalendarEvent."""
        start_day = date.fromisoformat(entry.datum)
        return CalendarEvent(
            uid=entry.id,
            summary=entry.name,
            start=start_day,
            end=start_day + timedelta(days=1),
            description=self._recipe_description(entry.rezept_id),
        )

    @property
    def event(self) -> CalendarEvent | None:
        """Return today's or the next upcoming planned meal."""
        today_iso = dt_util.now().date().isoformat()
        for entry in self.coordinator.data.meal_plan.eintraege:
            if entry.datum >= today_iso:
                return self._to_calendar_event(entry)
        return None

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return all planned meals in a given datetime range, chunking <= 90 days."""
        local_start = dt_util.as_local(start_date).date()
        local_end_dt = dt_util.as_local(end_date)
        # Exclusive end: if end_date is exactly midnight, the last inclusive day is previous day
        if (
            local_end_dt.hour == 0
            and local_end_dt.minute == 0
            and local_end_dt.second == 0
            and local_end_dt.microsecond == 0
            and local_end_dt.date() > local_start
        ):
            inclusive_end = local_end_dt.date() - timedelta(days=1)
        else:
            inclusive_end = local_end_dt.date()

        if inclusive_end < local_start:
            return []

        events: list[CalendarEvent] = []
        cursor = local_start
        while cursor <= inclusive_end:
            chunk_end = min(
                cursor + timedelta(days=MAX_MEAL_PLAN_QUERY_DAYS - 1),
                inclusive_end,
            )
            try:
                plan = await self.coordinator.client.async_get_meal_plan(
                    start_date=cursor.isoformat(),
                    end_date=chunk_end.isoformat(),
                )
            except StyrApiError as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="api_error",
                    translation_placeholders={"error": err.message},
                ) from err
            events.extend(self._to_calendar_event(entry) for entry in plan.eintraege)
            cursor = chunk_end + timedelta(days=1)

        return events

    async def async_create_event(self, **kwargs: Any) -> None:
        """Create a planned meal from a Home Assistant calendar event."""
        summary = str(kwargs.get("summary", "")).strip()
        dtstart = kwargs.get("dtstart")
        if not summary or dtstart is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="invalid_input",
            )

        if isinstance(dtstart, datetime):
            meal_date = dt_util.as_local(dtstart).date().isoformat()
        elif isinstance(dtstart, date):
            meal_date = dtstart.isoformat()
        else:
            meal_date = str(dtstart)[:10]

        # Match existing recipe by exact case-insensitive name so Styr links it cleanly
        matched_recipe_id: str | None = None
        summary_lower = summary.casefold()
        for recipe in self.coordinator.data.recipes:
            if recipe.name.casefold() == summary_lower:
                matched_recipe_id = recipe.id
                break

        try:
            if matched_recipe_id is not None:
                await self.coordinator.client.async_plan_meal(
                    meal_date=meal_date,
                    recipe_id=matched_recipe_id,
                )
            else:
                await self.coordinator.client.async_plan_meal(
                    meal_date=meal_date,
                    free_text=summary,
                )
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err

        await self.coordinator.async_refresh_meal_plan()

    async def async_update_event(
        self,
        uid: str,
        event: dict[str, Any],
        recurrence_id: str | None = None,
        recurrence_range: str | None = None,
    ) -> None:
        """Move or edit a planned meal in Styr."""
        meal_date: str | UnsetType = UNSET
        dtstart = event.get("dtstart")
        if dtstart is not None:
            if isinstance(dtstart, datetime):
                meal_date = dt_util.as_local(dtstart).date().isoformat()
            elif isinstance(dtstart, date):
                meal_date = dtstart.isoformat()
            else:
                meal_date = str(dtstart)[:10]

        recipe_id: str | UnsetType | None = UNSET
        free_text: str | UnsetType | None = UNSET
        if "summary" in event and event["summary"] is not None:
            summary = str(event["summary"]).strip()
            if not summary:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="invalid_input",
                )
            summary_lower = summary.casefold()
            matched_recipe_id: str | None = None
            for recipe in self.coordinator.data.recipes:
                if recipe.name.casefold() == summary_lower:
                    matched_recipe_id = recipe.id
                    break
            if matched_recipe_id is not None:
                recipe_id = matched_recipe_id
            else:
                free_text = summary

        if (
            isinstance(meal_date, UnsetType)
            and isinstance(recipe_id, UnsetType)
            and isinstance(free_text, UnsetType)
        ):
            return

        try:
            await self.coordinator.client.async_update_meal_plan_entry(
                uid,
                meal_date=meal_date,
                recipe_id=recipe_id,
                free_text=free_text,
            )
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err

        await self.coordinator.async_refresh_meal_plan()

    async def async_delete_event(
        self,
        uid: str,
        recurrence_id: str | None = None,
        recurrence_range: str | None = None,
    ) -> None:
        """Remove a planned meal from Styr."""
        try:
            await self.coordinator.client.async_delete_meal_plan_entry(uid)
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err

        await self.coordinator.async_refresh_meal_plan()
