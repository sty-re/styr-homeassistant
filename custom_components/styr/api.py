"""Async HTTP and SSE client for the Styr API v1."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
import json
import logging
from typing import Any

import aiohttp

from .const import API_TIMEOUT_SECONDS, SSE_HEARTBEAT_TIMEOUT
from .models import (
    StyrAddItemResult,
    StyrBookingResult,
    StyrImageResult,
    StyrInfo,
    StyrMealPlan,
    StyrMealPlanEntry,
    StyrRecipeDetail,
    StyrRecipeSummary,
    StyrShoppingItem,
    StyrShoppingList,
    StyrSseEvent,
    StyrStock,
    StyrToday,
    StyrUndoBookingResult,
)

_LOGGER = logging.getLogger(__name__)


class UnsetType:
    """Sentinel distinguishing omitted parameters from explicit None."""


UNSET = UnsetType()


class StyrApiError(Exception):
    """Base exception for Styr API errors."""

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class StyrConnectionError(StyrApiError):
    """Raised when Styr cannot be reached or returns an unexpected server error."""


class StyrRedirectError(StyrConnectionError):
    """Raised when the address leads to another one.

    Nothing follows it there: aiohttp drops the API key on the way, and the answer
    would be that the key is wrong.
    """


class StyrAuthError(StyrApiError):
    """Raised on HTTP 401 when the API key is missing, invalid, or revoked."""


class StyrScopeError(StyrAuthError):
    """Raised on HTTP 403 when the API key lacks the required 'haushalt' scope."""


class StyrBadRequestError(StyrApiError):
    """Raised on HTTP 400 when input validation fails."""


class StyrNotFoundError(StyrApiError):
    """Raised on HTTP 404 when a resource does not exist."""


class StyrConflictError(StyrApiError):
    """Raised on HTTP 409 (e.g. stock empty, already present, or already undone)."""

    def __init__(
        self,
        message: str,
        *,
        status: int = 409,
        result: str | None = None,
    ) -> None:
        super().__init__(message, status=status)
        self.result = result


class StyrApiClient:
    """Async client for Styr API v1 using an injected aiohttp ClientSession."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        session: aiohttp.ClientSession,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._session = session

    @property
    def base_url(self) -> str:
        """Return the normalized base URL."""
        return self._base_url

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Accept": "application/json",
        }
        if extra:
            headers.update(extra)
        return headers

    def _url(self, path: str) -> str:
        return f"{self._base_url}{path}"

    async def _extract_error(self, response: aiohttp.ClientResponse) -> tuple[str, dict[str, Any]]:
        try:
            payload = await response.json(content_type=None)
            if isinstance(payload, dict):
                fehler = payload.get("fehler")
                if isinstance(fehler, str) and fehler:
                    return fehler, payload
                return f"HTTP {response.status}", payload
        except (ValueError, aiohttp.ContentTypeError):
            pass
        return f"HTTP {response.status}", {}

    async def _raise_for_status(self, response: aiohttp.ClientResponse) -> None:
        if 200 <= response.status < 300:
            return
        if 300 <= response.status < 400:
            raise StyrRedirectError(f"HTTP {response.status}", status=response.status)
        message, payload = await self._extract_error(response)
        if response.status == 401:
            raise StyrAuthError(message, status=401)
        if response.status == 403:
            raise StyrScopeError(message, status=403)
        if response.status == 400:
            raise StyrBadRequestError(message, status=400)
        if response.status == 404:
            raise StyrNotFoundError(message, status=404)
        if response.status == 409:
            ergebnis = payload.get("ergebnis")
            raise StyrConflictError(
                message,
                status=409,
                result=str(ergebnis) if isinstance(ergebnis, str) else None,
            )
        raise StyrConnectionError(message, status=response.status)

    async def _request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        timeout = aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS)
        try:
            async with self._session.request(
                method,
                self._url(path),
                headers=self._headers(),
                params=params,
                json=json_body,
                timeout=timeout,
                allow_redirects=False,
            ) as response:
                await self._raise_for_status(response)
                data = await response.json(content_type=None)
        except StyrApiError:
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise StyrConnectionError(f"Error communicating with Styr: {err}") from err
        except ValueError as err:
            raise StyrConnectionError(f"Invalid JSON from Styr: {err}") from err

        if not isinstance(data, dict):
            raise StyrConnectionError("Unexpected non-object JSON payload from Styr")
        return data

    async def async_get_info(self) -> StyrInfo:
        """Fetch instance metadata via GET /api/v1/info."""
        data = await self._request_json("GET", "/api/v1/info")
        try:
            return StyrInfo.from_dict(data)
        except (KeyError, TypeError, ValueError) as err:
            raise StyrConnectionError(f"Malformed /api/v1/info payload: {err}") from err

    async def async_get_today(self, *, expiring_days: int | None = None) -> StyrToday:
        """Fetch daily overview via GET /api/v1/heute."""
        params = {"tage": str(expiring_days)} if expiring_days is not None else None
        data = await self._request_json("GET", "/api/v1/heute", params=params)
        try:
            return StyrToday.from_dict(data)
        except (KeyError, TypeError, ValueError) as err:
            raise StyrConnectionError(f"Malformed /api/v1/heute payload: {err}") from err

    async def async_get_shopping_list(self, store: str | None = None) -> StyrShoppingList:
        """Fetch shopping list via GET /api/v1/liste."""
        params = {"laden": store} if store else None
        data = await self._request_json("GET", "/api/v1/liste", params=params)
        return StyrShoppingList.from_dict(data)

    async def async_add_shopping_item(
        self,
        *,
        text: str | None = None,
        name: str | None = None,
        amount: float | None = None,
        unit: str | None = None,
        note: str | None = None,
        allow_duplicate: bool = True,
    ) -> StyrAddItemResult:
        """Add an item to the shopping list via POST /api/v1/liste."""
        payload: dict[str, Any] = {"doppelt": allow_duplicate}
        if text is not None:
            payload["eingabe"] = text
        elif name is not None:
            payload["name"] = name
            if amount is not None:
                payload["menge"] = amount
            if unit is not None:
                payload["einheit"] = unit
        if note is not None:
            payload["notiz"] = note
        data = await self._request_json("POST", "/api/v1/liste", json_body=payload)
        return StyrAddItemResult.from_dict(data)

    async def async_update_shopping_item(
        self,
        item_id: str,
        *,
        name: str | UnsetType = UNSET,
        amount: float | UnsetType | None = UNSET,
        unit: str | UnsetType | None = UNSET,
        amount_text: str | UnsetType = UNSET,
        note: str | UnsetType | None = UNSET,
        completed: bool | UnsetType = UNSET,
    ) -> StyrShoppingItem:
        """Update a shopping list item via PATCH /api/v1/liste/{id}."""
        payload: dict[str, Any] = {}
        if not isinstance(name, UnsetType):
            payload["name"] = name
        if not isinstance(amount, UnsetType):
            payload["menge"] = amount
        if not isinstance(unit, UnsetType):
            payload["einheit"] = unit
        if not isinstance(amount_text, UnsetType):
            payload["menge_text"] = amount_text
        if not isinstance(note, UnsetType):
            payload["notiz"] = note
        if not isinstance(completed, UnsetType):
            payload["erledigt"] = completed
        data = await self._request_json("PATCH", f"/api/v1/liste/{item_id}", json_body=payload)
        return StyrShoppingItem.from_dict(data["posten"])

    async def async_toggle_shopping_item(
        self,
        item_id: str,
        completed: bool | None = None,
    ) -> StyrShoppingItem:
        """Check or uncheck a shopping item via POST /api/v1/liste/{id}/umschalten."""
        payload: dict[str, Any] | None = (
            {"erledigt": completed} if completed is not None else None
        )
        data = await self._request_json(
            "POST", f"/api/v1/liste/{item_id}/umschalten", json_body=payload
        )
        return StyrShoppingItem.from_dict(data["posten"])

    async def async_delete_shopping_item(self, item_id: str) -> str:
        """Delete a shopping list item via DELETE /api/v1/liste/{id}."""
        data = await self._request_json("DELETE", f"/api/v1/liste/{item_id}")
        return str(data["id"])

    async def async_clear_completed_items(self) -> int:
        """Delete all completed shopping items via POST /api/v1/liste/aufraeumen."""
        data = await self._request_json("POST", "/api/v1/liste/aufraeumen")
        return int(data["geloescht"])

    async def async_get_stock(self, *, restock_only: bool = False) -> StyrStock:
        """Fetch pantry stock via GET /api/v1/vorrat."""
        params = {"nachschub": "1"} if restock_only else None
        data = await self._request_json("GET", "/api/v1/vorrat", params=params)
        return StyrStock.from_dict(data)

    async def async_book_stock(
        self,
        *,
        amount: float,
        action: str | None = None,
        stock_id: str | None = None,
        food_id: str | None = None,
        name: str | None = None,
        unit: str | None = None,
        location: str | None = None,
        best_before: str | None = None,
        idempotency_key: str | None = None,
    ) -> StyrBookingResult:
        """Book stock in or out via POST /api/v1/vorrat/buchen."""
        payload: dict[str, Any] = {"menge": amount}
        if action is not None:
            payload["aktion"] = action
        if stock_id is not None:
            payload["vorrat_id"] = stock_id
        if food_id is not None:
            payload["lebensmittel_id"] = food_id
        if name is not None:
            payload["name"] = name
        if unit is not None:
            payload["einheit"] = unit
        if location is not None:
            payload["ort"] = location
        if best_before is not None:
            payload["haltbar_bis"] = best_before
        if idempotency_key is not None:
            payload["schluessel"] = idempotency_key
        data = await self._request_json("POST", "/api/v1/vorrat/buchen", json_body=payload)
        return StyrBookingResult.from_dict(data)

    async def async_undo_booking(self, booking_id: str | None = None) -> StyrUndoBookingResult:
        """Undo a stock booking via POST /api/v1/vorrat/rueckgaengig."""
        payload = {"buchung_id": booking_id} if booking_id is not None else None
        data = await self._request_json("POST", "/api/v1/vorrat/rueckgaengig", json_body=payload)
        return StyrUndoBookingResult.from_dict(data)

    async def async_get_meal_plan(
        self,
        *,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> StyrMealPlan:
        """Fetch meal plan via GET /api/v1/essensplan."""
        params: dict[str, str] = {}
        if start_date is not None:
            params["von"] = start_date
        if end_date is not None:
            params["bis"] = end_date
        data = await self._request_json(
            "GET", "/api/v1/essensplan", params=params or None
        )
        return StyrMealPlan.from_dict(data)

    async def async_plan_meal(
        self,
        *,
        meal_date: str,
        recipe_id: str | None = None,
        free_text: str | None = None,
    ) -> StyrMealPlanEntry:
        """Plan a meal via POST /api/v1/essensplan."""
        payload: dict[str, Any] = {"datum": meal_date}
        if recipe_id is not None:
            payload["rezept_id"] = recipe_id
        if free_text is not None:
            payload["freitext"] = free_text
        data = await self._request_json("POST", "/api/v1/essensplan", json_body=payload)
        return StyrMealPlanEntry.from_dict(data["eintrag"])

    async def async_update_meal_plan_entry(
        self,
        entry_id: str,
        *,
        meal_date: str | UnsetType = UNSET,
        recipe_id: str | UnsetType | None = UNSET,
        free_text: str | UnsetType | None = UNSET,
    ) -> StyrMealPlanEntry:
        """Move or edit a planned meal via PATCH /api/v1/essensplan/{id}."""
        payload: dict[str, Any] = {}
        if not isinstance(meal_date, UnsetType):
            payload["datum"] = meal_date
        if not isinstance(recipe_id, UnsetType):
            payload["rezept_id"] = recipe_id
        if not isinstance(free_text, UnsetType):
            payload["freitext"] = free_text
        data = await self._request_json(
            "PATCH", f"/api/v1/essensplan/{entry_id}", json_body=payload
        )
        return StyrMealPlanEntry.from_dict(data["eintrag"])

    async def async_delete_meal_plan_entry(self, entry_id: str) -> str:
        """Remove a planned meal via DELETE /api/v1/essensplan/{id}."""
        data = await self._request_json("DELETE", f"/api/v1/essensplan/{entry_id}")
        return str(data["id"])

    async def async_add_missing_to_list(
        self,
        *,
        start_date: str | None = None,
        end_date: str | None = None,
        recipe_id: str | None = None,
    ) -> int:
        """Add missing ingredients to the shopping list via POST /api/v1/essensplan/auf-die-liste."""
        payload: dict[str, Any] = {}
        if recipe_id is not None:
            payload["rezept_id"] = recipe_id
        else:
            if start_date is not None:
                payload["von"] = start_date
            if end_date is not None:
                payload["bis"] = end_date
        data = await self._request_json(
            "POST",
            "/api/v1/essensplan/auf-die-liste",
            json_body=payload or None,
        )
        return int(data["eingetragen"])

    async def async_get_recipes(self) -> list[StyrRecipeSummary]:
        """Fetch all recipes via GET /api/v1/rezepte."""
        data = await self._request_json("GET", "/api/v1/rezepte")
        return [StyrRecipeSummary.from_dict(r) for r in data.get("rezepte") or []]

    async def async_get_recipe(self, recipe_id: str) -> StyrRecipeDetail:
        """Fetch full recipe details via GET /api/v1/rezepte/{id}."""
        data = await self._request_json("GET", f"/api/v1/rezepte/{recipe_id}")
        return StyrRecipeDetail.from_dict(data["rezept"])

    async def async_get_recipe_image(
        self,
        recipe_id: str,
        *,
        etag: str | None = None,
    ) -> StyrImageResult | None:
        """Fetch recipe photo bytes via GET /api/v1/rezepte/{id}/bild."""
        extra: dict[str, str] = {"Accept": "image/*"}
        if etag:
            extra["If-None-Match"] = etag
        timeout = aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS)
        try:
            async with self._session.get(
                self._url(f"/api/v1/rezepte/{recipe_id}/bild"),
                headers=self._headers(extra),
                timeout=timeout,
                allow_redirects=False,
            ) as response:
                if response.status == 304:
                    return StyrImageResult(
                        data=None,
                        content_type=None,
                        etag=response.headers.get("ETag") or etag,
                        not_modified=True,
                    )
                if response.status == 404:
                    return None
                await self._raise_for_status(response)
                content = await response.read()
                return StyrImageResult(
                    data=content,
                    content_type=response.headers.get("Content-Type"),
                    etag=response.headers.get("ETag"),
                    not_modified=False,
                )
        except StyrApiError:
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise StyrConnectionError(f"Error fetching recipe image: {err}") from err

    async def async_stream_events(
        self,
        *,
        on_connected: Callable[[], None] | None = None,
    ) -> AsyncIterator[StyrSseEvent]:
        """Subscribe to GET /api/v1/ereignisse and yield parsed SSE events."""
        timeout = aiohttp.ClientTimeout(
            total=None,
            sock_connect=API_TIMEOUT_SECONDS,
            sock_read=SSE_HEARTBEAT_TIMEOUT,
        )
        headers = self._headers({"Accept": "text/event-stream", "Cache-Control": "no-cache"})
        try:
            async with self._session.get(
                self._url("/api/v1/ereignisse"),
                headers=headers,
                timeout=timeout,
                allow_redirects=False,
            ) as response:
                await self._raise_for_status(response)
                if on_connected is not None:
                    on_connected()
                event_name: str | None = None
                data_lines: list[str] = []

                async for raw_line in response.content:
                    line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
                    if not line:
                        if event_name is not None or data_lines:
                            raw_data = "\n".join(data_lines)
                            parsed: dict[str, Any] = {}
                            if raw_data:
                                try:
                                    loaded = json.loads(raw_data)
                                    if isinstance(loaded, dict):
                                        parsed = loaded
                                except ValueError:
                                    _LOGGER.debug(
                                        "Ignoring non-JSON SSE payload for %s: %s",
                                        event_name,
                                        raw_data,
                                    )
                            yield StyrSseEvent(
                                event_type=event_name or "message",
                                data=parsed,
                            )
                            event_name = None
                            data_lines = []
                        continue

                    if line.startswith(":"):
                        continue

                    field_name, _, field_value = line.partition(":")
                    if field_value.startswith(" "):
                        field_value = field_value[1:]

                    if field_name == "event":
                        event_name = field_value
                    elif field_name == "data":
                        data_lines.append(field_value)
        except StyrApiError:
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise StyrConnectionError(f"SSE connection lost: {err}") from err
