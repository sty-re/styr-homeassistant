"""Actions (services) for the Styr integration."""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

import probatio as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .api import StyrApiError
from .const import (
    ATTR_ACTION,
    ATTR_ALLOW_DUPLICATE,
    ATTR_AMOUNT,
    ATTR_BEST_BEFORE,
    ATTR_BOOKING_ID,
    ATTR_DATE,
    ATTR_END_DATE,
    ATTR_ENTRY_ID,
    ATTR_FOOD_ID,
    ATTR_FREE_TEXT,
    ATTR_IDEMPOTENCY_KEY,
    ATTR_LOCATION,
    ATTR_NAME,
    ATTR_NOTE,
    ATTR_RECIPE_ID,
    ATTR_RESTOCK_ONLY,
    ATTR_START_DATE,
    ATTR_STOCK_ID,
    ATTR_TEXT,
    ATTR_UNIT,
    DOMAIN,
    SERVICE_ADD_ITEM,
    SERVICE_ADD_MISSING_TO_LIST,
    SERVICE_BOOK_STOCK,
    SERVICE_GET_MEAL_PLAN,
    SERVICE_GET_RECIPES,
    SERVICE_GET_STOCK,
    SERVICE_GET_TODAY,
    SERVICE_PLAN_MEAL,
    SERVICE_UNDO_BOOKING,
    STOCK_ACTIONS,
    STOCK_LOCATIONS,
)
from .coordinator import StyrConfigEntry, StyrCoordinator


def _iso_date(value: Any) -> str:
    """Coerce a date object or YYYY-MM-DD string into an ISO date string."""
    if isinstance(value, date):
        return value.isoformat()
    parsed = cv.date(value)
    return parsed.isoformat()


SCHEMA_ADD_ITEM = vol.Schema(
    {
        vol.Optional(ATTR_ENTRY_ID): cv.string,
        vol.Optional(ATTR_TEXT): cv.string,
        vol.Optional(ATTR_NAME): cv.string,
        vol.Optional(ATTR_AMOUNT): vol.Coerce(float),
        vol.Optional(ATTR_UNIT): cv.string,
        vol.Optional(ATTR_NOTE): cv.string,
        vol.Optional(ATTR_ALLOW_DUPLICATE, default=True): cv.boolean,
    }
)

SCHEMA_BOOK_STOCK = vol.Schema(
    {
        vol.Optional(ATTR_ENTRY_ID): cv.string,
        vol.Required(ATTR_AMOUNT): vol.Coerce(float),
        vol.Optional(ATTR_ACTION): vol.In(STOCK_ACTIONS),
        vol.Optional(ATTR_STOCK_ID): cv.string,
        vol.Optional(ATTR_FOOD_ID): cv.string,
        vol.Optional(ATTR_NAME): cv.string,
        vol.Optional(ATTR_UNIT): cv.string,
        vol.Optional(ATTR_LOCATION): vol.In(STOCK_LOCATIONS),
        vol.Optional(ATTR_BEST_BEFORE): _iso_date,
        vol.Optional(ATTR_IDEMPOTENCY_KEY): cv.string,
    }
)

SCHEMA_UNDO_BOOKING = vol.Schema(
    {
        vol.Optional(ATTR_ENTRY_ID): cv.string,
        vol.Optional(ATTR_BOOKING_ID): cv.string,
    }
)

SCHEMA_PLAN_MEAL = vol.Schema(
    {
        vol.Optional(ATTR_ENTRY_ID): cv.string,
        vol.Required(ATTR_DATE): _iso_date,
        vol.Optional(ATTR_RECIPE_ID): cv.string,
        vol.Optional(ATTR_FREE_TEXT): cv.string,
    }
)

SCHEMA_ADD_MISSING_TO_LIST = vol.Schema(
    {
        vol.Optional(ATTR_ENTRY_ID): cv.string,
        vol.Optional(ATTR_START_DATE): _iso_date,
        vol.Optional(ATTR_END_DATE): _iso_date,
        vol.Optional(ATTR_RECIPE_ID): cv.string,
    }
)

SCHEMA_GET_STOCK = vol.Schema(
    {
        vol.Optional(ATTR_ENTRY_ID): cv.string,
        vol.Optional(ATTR_RESTOCK_ONLY, default=False): cv.boolean,
    }
)

SCHEMA_GET_MEAL_PLAN = vol.Schema(
    {
        vol.Optional(ATTR_ENTRY_ID): cv.string,
        vol.Optional(ATTR_START_DATE): _iso_date,
        vol.Optional(ATTR_END_DATE): _iso_date,
    }
)

SCHEMA_GET_RECIPES = vol.Schema(
    {
        vol.Optional(ATTR_ENTRY_ID): cv.string,
        vol.Optional(ATTR_RECIPE_ID): cv.string,
    }
)

SCHEMA_GET_TODAY = vol.Schema(
    {
        vol.Optional(ATTR_ENTRY_ID): cv.string,
    }
)


def _get_coordinator(hass: HomeAssistant, entry_id: str | None) -> StyrCoordinator:
    """Resolve the target Styr coordinator from an optional config entry ID."""
    if entry_id is not None:
        entry: StyrConfigEntry | None = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="entry_not_found",
            )
        if entry.state is not ConfigEntryState.LOADED:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="entry_not_loaded",
            )
        return entry.runtime_data

    loaded: list[StyrConfigEntry] = [
        e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.state is ConfigEntryState.LOADED
    ]
    if not loaded:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="entry_not_loaded",
        )
    if len(loaded) > 1:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="entry_id_required",
        )
    return loaded[0].runtime_data


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register all Styr domain actions."""

    async def _handle_add_item(call: ServiceCall) -> ServiceResponse:
        coordinator = _get_coordinator(hass, call.data.get(ATTR_ENTRY_ID))
        text = call.data.get(ATTR_TEXT)
        name = call.data.get(ATTR_NAME)
        if not text and not name:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="add_item_missing_name",
            )
        try:
            result = await coordinator.client.async_add_shopping_item(
                text=text,
                name=name,
                amount=call.data.get(ATTR_AMOUNT),
                unit=call.data.get(ATTR_UNIT),
                note=call.data.get(ATTR_NOTE),
                allow_duplicate=bool(call.data.get(ATTR_ALLOW_DUPLICATE, True)),
            )
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err
        await coordinator.async_refresh_shopping_list()
        return result.to_dict()

    async def _handle_book_stock(call: ServiceCall) -> ServiceResponse:
        coordinator = _get_coordinator(hass, call.data.get(ATTR_ENTRY_ID))
        amount = float(call.data[ATTR_AMOUNT])
        if amount == 0:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_amount",
            )
        stock_id = call.data.get(ATTR_STOCK_ID)
        food_id = call.data.get(ATTR_FOOD_ID)
        name = call.data.get(ATTR_NAME)
        if not stock_id and not food_id and not name:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="book_stock_missing_target",
            )
        try:
            result = await coordinator.client.async_book_stock(
                amount=amount,
                action=call.data.get(ATTR_ACTION),
                stock_id=stock_id,
                food_id=food_id,
                name=name,
                unit=call.data.get(ATTR_UNIT),
                location=call.data.get(ATTR_LOCATION),
                best_before=call.data.get(ATTR_BEST_BEFORE),
                idempotency_key=call.data.get(ATTR_IDEMPOTENCY_KEY),
            )
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err
        await coordinator.async_refresh_stock()
        return result.to_dict()

    async def _handle_undo_booking(call: ServiceCall) -> ServiceResponse:
        coordinator = _get_coordinator(hass, call.data.get(ATTR_ENTRY_ID))
        try:
            result = await coordinator.client.async_undo_booking(
                booking_id=call.data.get(ATTR_BOOKING_ID)
            )
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err
        await asyncio.gather(
            coordinator.async_refresh_stock(),
            coordinator.async_refresh_shopping_list(),
        )
        return result.to_dict()

    async def _handle_plan_meal(call: ServiceCall) -> ServiceResponse:
        coordinator = _get_coordinator(hass, call.data.get(ATTR_ENTRY_ID))
        recipe_id = call.data.get(ATTR_RECIPE_ID)
        free_text = call.data.get(ATTR_FREE_TEXT)
        if not recipe_id and not free_text:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="plan_meal_missing_target",
            )
        try:
            entry = await coordinator.client.async_plan_meal(
                meal_date=str(call.data[ATTR_DATE]),
                recipe_id=recipe_id,
                free_text=free_text,
            )
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err
        await coordinator.async_refresh_meal_plan()
        return {"eintrag": entry.to_dict()}

    async def _handle_add_missing_to_list(call: ServiceCall) -> ServiceResponse:
        coordinator = _get_coordinator(hass, call.data.get(ATTR_ENTRY_ID))
        try:
            added = await coordinator.client.async_add_missing_to_list(
                start_date=call.data.get(ATTR_START_DATE),
                end_date=call.data.get(ATTR_END_DATE),
                recipe_id=call.data.get(ATTR_RECIPE_ID),
            )
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err
        await asyncio.gather(
            coordinator.async_refresh_shopping_list(),
            coordinator.async_refresh_meal_plan(),
        )
        return {"eingetragen": added}

    async def _handle_get_stock(call: ServiceCall) -> ServiceResponse:
        coordinator = _get_coordinator(hass, call.data.get(ATTR_ENTRY_ID))
        try:
            stock = await coordinator.client.async_get_stock(
                restock_only=bool(call.data.get(ATTR_RESTOCK_ONLY, False))
            )
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err
        return stock.to_dict()

    async def _handle_get_meal_plan(call: ServiceCall) -> ServiceResponse:
        coordinator = _get_coordinator(hass, call.data.get(ATTR_ENTRY_ID))
        try:
            plan = await coordinator.client.async_get_meal_plan(
                start_date=call.data.get(ATTR_START_DATE),
                end_date=call.data.get(ATTR_END_DATE),
            )
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err
        return plan.to_dict()

    async def _handle_get_recipes(call: ServiceCall) -> ServiceResponse:
        coordinator = _get_coordinator(hass, call.data.get(ATTR_ENTRY_ID))
        recipe_id = call.data.get(ATTR_RECIPE_ID)
        try:
            if recipe_id:
                detail = await coordinator.client.async_get_recipe(str(recipe_id))
                return {"rezept": detail.to_dict()}
            recipes = await coordinator.client.async_get_recipes()
            return {"rezepte": [r.to_dict() for r in recipes]}
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err

    async def _handle_get_today(call: ServiceCall) -> ServiceResponse:
        coordinator = _get_coordinator(hass, call.data.get(ATTR_ENTRY_ID))
        try:
            today = await coordinator.client.async_get_today(
                expiring_days=coordinator.expiring_soon_days
            )
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err
        return today.to_dict()

    hass.services.async_register(
        DOMAIN,
        SERVICE_ADD_ITEM,
        _handle_add_item,
        schema=SCHEMA_ADD_ITEM,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_BOOK_STOCK,
        _handle_book_stock,
        schema=SCHEMA_BOOK_STOCK,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_UNDO_BOOKING,
        _handle_undo_booking,
        schema=SCHEMA_UNDO_BOOKING,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_PLAN_MEAL,
        _handle_plan_meal,
        schema=SCHEMA_PLAN_MEAL,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_ADD_MISSING_TO_LIST,
        _handle_add_missing_to_list,
        schema=SCHEMA_ADD_MISSING_TO_LIST,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_STOCK,
        _handle_get_stock,
        schema=SCHEMA_GET_STOCK,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_MEAL_PLAN,
        _handle_get_meal_plan,
        schema=SCHEMA_GET_MEAL_PLAN,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_RECIPES,
        _handle_get_recipes,
        schema=SCHEMA_GET_RECIPES,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_TODAY,
        _handle_get_today,
        schema=SCHEMA_GET_TODAY,
        supports_response=SupportsResponse.ONLY,
    )
