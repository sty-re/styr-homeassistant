"""DataUpdateCoordinator and SSE push manager for Styr."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import contextlib
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ServiceValidationError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    StyrApiClient,
    StyrApiError,
    StyrAuthError,
    StyrConnectionError,
    StyrScopeError,
)
from .const import (
    CONF_EVENT_DETAILS,
    CONF_EXPIRING_SOON_DAYS,
    CONF_MEAL_PLAN_DAYS,
    CONF_POLLING_INTERVAL,
    DEFAULT_EXPIRING_SOON_DAYS,
    DEFAULT_MEAL_PLAN_DAYS,
    DEFAULT_POLLING_INTERVAL,
    DOMAIN,
    EVENT_STYR,
    POLLING_WHEN_SSE_CONNECTED,
    SSE_EVENT_COOKING_TIMER_FINISHED,
    SSE_RECONNECT_BASE_DELAY,
    SSE_RECONNECT_MAX_DELAY,
    SSE_REFRESH_EVENTS,
    SSE_STRUCTURED_EVENTS,
    UNREACHABLE_REPAIR_THRESHOLD,
)
from .models import (
    StyrInfo,
    StyrMealPlan,
    StyrRecipeDetail,
    StyrRecipeSummary,
    StyrShoppingList,
    StyrSseEvent,
    StyrStock,
    StyrToday,
)
from .repairs import (
    create_auth_issue,
    create_unreachable_issue,
    delete_auth_issue,
    delete_unreachable_issue,
)

_LOGGER = logging.getLogger(__name__)

type StyrConfigEntry = ConfigEntry[StyrCoordinator]
type StyrEventCallback = Callable[[str, dict[str, Any]], None]


@dataclass(frozen=True, slots=True)
class StyrData:
    """Aggregated snapshot of a Styr instance."""

    info: StyrInfo
    today: StyrToday
    shopping_list: StyrShoppingList
    stock: StyrStock
    meal_plan: StyrMealPlan
    recipes: list[StyrRecipeSummary]
    today_recipe: StyrRecipeDetail | None = None


class StyrCoordinator(DataUpdateCoordinator[StyrData]):
    """Coordinate Styr data via SSE push with automatic polling fallback."""

    config_entry: StyrConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: StyrConfigEntry,
        client: StyrApiClient,
    ) -> None:
        """Initialize the Styr coordinator."""
        self.client = client
        self._sse_task: asyncio.Task[None] | None = None
        self._sse_connected = False
        self.last_success: datetime | None = None
        self._consecutive_failures = 0
        self._was_unavailable = False
        self._event_listeners: dict[str, list[StyrEventCallback]] = {}

        polling_seconds = int(entry.options.get(CONF_POLLING_INTERVAL, DEFAULT_POLLING_INTERVAL))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(seconds=polling_seconds),
        )

    @property
    def expiring_soon_days(self) -> int:
        """Return configured window in days for the expiring-soon sensor."""
        return int(
            self.config_entry.options.get(CONF_EXPIRING_SOON_DAYS, DEFAULT_EXPIRING_SOON_DAYS)
        )

    @property
    def meal_plan_days(self) -> int:
        """Return configured meal plan horizon in days."""
        return int(self.config_entry.options.get(CONF_MEAL_PLAN_DAYS, DEFAULT_MEAL_PLAN_DAYS))

    @property
    def polling_interval(self) -> int:
        """Return configured fallback polling interval in seconds."""
        return int(self.config_entry.options.get(CONF_POLLING_INTERVAL, DEFAULT_POLLING_INTERVAL))

    @property
    def sse_connected(self) -> bool:
        """Return whether the SSE event stream is currently connected."""
        return self._sse_connected

    @property
    def consecutive_failures(self) -> int:
        """Return number of consecutive failed contact attempts."""
        return self._consecutive_failures

    @property
    def device_name(self) -> str:
        """Return human-readable device name for this Styr instance."""
        if self.data and self.data.info.haushalt_name:
            return f"Styr ({self.data.info.haushalt_name})"
        return "Styr"

    @callback
    def async_add_event_listener(
        self,
        event_type: str,
        listener: StyrEventCallback,
    ) -> CALLBACK_TYPE:
        """Register a listener for a specific structured Styr SSE event."""
        listeners = self._event_listeners.setdefault(event_type, [])
        listeners.append(listener)

        @callback
        def _unsubscribe() -> None:
            if event_type in self._event_listeners:
                with contextlib.suppress(ValueError):
                    self._event_listeners[event_type].remove(listener)

        return _unsubscribe

    def allows(self, *permissions: str) -> bool:
        """Check the latest grants supplied by Styr."""
        return self.data.info.allows(*permissions)

    def require(self, *permissions: str) -> None:
        """Do not submit actions without the household's permission."""
        if not self.allows(*permissions):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="permission")

    def include_event_details(self, event_type: str) -> bool:
        """Both sides have to allow storing private event attributes."""
        area = "kochen" if event_type == SSE_EVENT_COOKING_TIMER_FINISHED else "vorrat"
        return (
            self.config_entry.options.get(CONF_EVENT_DETAILS) is True
            and self.allows(area)
            and self.last_update_success
        )

    def _meal_plan_window(self, day: str) -> tuple[str, str]:
        """Compute start and end date strings (YYYY-MM-DD) for the meal plan window."""
        today = date.fromisoformat(day)
        end = today + timedelta(days=max(self.meal_plan_days - 1, 0))
        return today.isoformat(), end.isoformat()

    async def _async_fetch_today_recipe(self, today: StyrToday) -> StyrRecipeDetail | None:
        """Fetch full details for the first recipe planned for today, if any."""
        for meal in today.essen_heute:
            if meal.rezept_id:
                try:
                    return await self.client.async_get_recipe(meal.rezept_id)
                except StyrApiError as err:
                    _LOGGER.debug("Could not fetch today's recipe %s: %s", meal.rezept_id, err)
                    return None
        return None

    async def _snapshot(self) -> StyrData:
        info = await self.client.async_get_info()
        if info.instanz_id != self.config_entry.unique_id:
            raise StyrConnectionError("Unexpected Styr household")
        today = await self.client.async_get_today(expiring_days=self.expiring_soon_days)
        if (
            info.freigaben is not None
            and not {
                "abgelaufen",
                "ablauf_heute",
                "essen_heute",
                "fehlt_heute",
                "bald_dran",
                "kochen",
                "timer",
            }
            <= today.zahlen.keys()
        ):
            raise StyrConnectionError("Incomplete Styr overview")
        start, end = self._meal_plan_window(today.heute)

        async def meals() -> tuple[StyrMealPlan, list[StyrRecipeSummary], StyrRecipeDetail | None]:
            if not info.allows("essen"):
                return StyrMealPlan(start, end), [], None
            return await asyncio.gather(
                self.client.async_get_meal_plan(start_date=start, end_date=end),
                self.client.async_get_recipes(),
                self._async_fetch_today_recipe(today),
            )

        async def shopping_list() -> StyrShoppingList:
            if info.allows("liste"):
                return await self.client.async_get_shopping_list()
            return StyrShoppingList()

        async def pantry() -> StyrStock:
            if info.allows("vorrat"):
                return await self.client.async_get_stock()
            return StyrStock()

        shopping, stock, (plan, recipes, recipe) = await asyncio.gather(
            shopping_list(),
            pantry(),
            meals(),
        )
        return StyrData(info, today, shopping, stock, plan, recipes, recipe)

    async def _async_update_data(self) -> StyrData:
        """Keep linked counts, meal availability and permissions in one snapshot."""
        try:
            try:
                snapshot = await self._snapshot()
            except StyrScopeError:
                # A permission may have changed between the info and detail requests.
                if self.data_or_none is None:
                    raise
                snapshot = await self._snapshot()
        except StyrScopeError as err:
            create_auth_issue(self.hass, self.config_entry, insufficient_scope=True)
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN,
                translation_key="insufficient_scope",
            ) from err
        except StyrAuthError as err:
            create_auth_issue(self.hass, self.config_entry, insufficient_scope=False)
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN,
                translation_key="invalid_auth",
            ) from err
        except StyrConnectionError as err:
            self._record_connection_failure(err)
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
            ) from err
        except StyrApiError as err:
            raise UpdateFailed(str(err)) from err

        except (ValueError, KeyError, TypeError) as err:
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="cannot_connect") from err
        self._record_connection_success()
        self.last_success = dt_util.utcnow()
        return snapshot

    @callback
    def _record_connection_failure(self, err: Exception) -> None:
        """Track connection errors, log availability transitions, and manage repairs."""
        self._consecutive_failures += 1
        if not self._was_unavailable:
            self._was_unavailable = True
            _LOGGER.warning(
                "Styr instance %s is unavailable: %s",
                self.config_entry.title,
                err,
            )
        if self._consecutive_failures >= UNREACHABLE_REPAIR_THRESHOLD:
            create_unreachable_issue(self.hass, self.config_entry)

    @callback
    def _record_connection_success(self) -> None:
        """Reset failure tracking and clear repair issues after a successful request."""
        if self._was_unavailable:
            _LOGGER.info("Styr instance %s is back online", self.config_entry.title)
            self._was_unavailable = False
        self._consecutive_failures = 0
        delete_auth_issue(self.hass, self.config_entry.entry_id)
        delete_unreachable_issue(self.hass, self.config_entry.entry_id)

    @callback
    def _set_sse_state(self, connected: bool) -> None:
        """Adjust polling interval based on whether SSE push is active."""
        if self._sse_connected == connected:
            return
        self._sse_connected = connected
        self.update_interval = (
            POLLING_WHEN_SSE_CONNECTED if connected else timedelta(seconds=self.polling_interval)
        )
        self._schedule_refresh()
        self.async_update_listeners()

    @callback
    def async_start_sse(self) -> None:
        """Start the background SSE subscription task."""
        if self._sse_task is not None and not self._sse_task.done():
            return
        self._sse_task = self.config_entry.async_create_background_task(
            self.hass,
            self._async_sse_loop(),
            f"{DOMAIN}_sse_{self.config_entry.entry_id}",
        )

    async def async_stop_sse(self) -> None:
        """Stop the background SSE subscription task cleanly."""
        task = self._sse_task
        self._sse_task = None
        self._sse_connected = False
        if task is None:
            return
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    async def _async_sse_loop(self) -> None:
        """Maintain the SSE connection with exponential backoff."""
        delay = SSE_RECONNECT_BASE_DELAY

        def _on_connected() -> None:
            nonlocal delay
            _LOGGER.debug("Connected to Styr SSE stream")
            self._set_sse_state(True)
            delay = SSE_RECONNECT_BASE_DELAY
            self.config_entry.async_create_task(self.hass, self.async_refresh())

        while True:
            try:
                _LOGGER.debug("Connecting to Styr SSE stream at %s", self.client.base_url)
                stream = self.client.async_stream_events(on_connected=_on_connected)
                async for sse_event in stream:
                    await self._async_handle_sse_event(sse_event)
                # Styr also closes the stream when the grants change.
                await self.async_refresh()
                _LOGGER.debug("Styr SSE stream closed by server; reconnecting")
            except asyncio.CancelledError:
                self._sse_connected = False
                raise
            except StyrScopeError as err:
                _LOGGER.warning("Styr SSE rejected due to insufficient key scope: %s", err)
                self._set_sse_state(False)
                create_auth_issue(self.hass, self.config_entry, insufficient_scope=True)
                self.config_entry.async_start_reauth(self.hass)
                return
            except StyrAuthError as err:
                _LOGGER.warning("Styr SSE rejected due to invalid API key: %s", err)
                self._set_sse_state(False)
                create_auth_issue(self.hass, self.config_entry, insufficient_scope=False)
                self.config_entry.async_start_reauth(self.hass)
                return
            except StyrApiError as err:
                _LOGGER.debug("Styr SSE stream interrupted: %s", err)
                self._record_connection_failure(err)
            except Exception as err:
                _LOGGER.debug("Unexpected error in Styr SSE stream: %s", err)
                self._record_connection_failure(err)

            self._set_sse_state(False)
            await asyncio.sleep(delay)
            delay = min(delay * 2.0, SSE_RECONNECT_MAX_DELAY)

    async def _async_handle_sse_event(self, sse_event: StyrSseEvent) -> None:
        """Dispatch the event and refresh the household snapshot."""
        event_type = sse_event.event_type
        _LOGGER.debug("Received Styr SSE event %s", event_type)
        if event_type in SSE_STRUCTURED_EVENTS:
            self._dispatch_structured_event(event_type, sse_event.data)
        if event_type in SSE_REFRESH_EVENTS or event_type == SSE_EVENT_COOKING_TIMER_FINISHED:
            await self.async_request_refresh()

    @callback
    def _dispatch_structured_event(self, event_type: str, data: dict[str, Any]) -> None:
        """Keep names, stations and cooking instructions out of events by default."""
        if not self.include_event_details(event_type):
            data = {
                k: v for k, v in data.items() if k == "aktion" and v in ("einraeumen", "entnehmen")
            }
        self.hass.bus.async_fire(
            EVENT_STYR,
            {
                **data,
                "entry_id": self.config_entry.entry_id,
                "instance_id": self.data.info.instanz_id,
                "event_type": event_type,
            },
        )
        for listener in list(self._event_listeners.get(event_type, ())):
            listener(event_type, data)
