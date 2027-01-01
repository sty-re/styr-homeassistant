"""Constants for the Styr integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "styr"
MANUFACTURER: Final = "Styr"

# Shown in the form, because translations must not contain addresses
EXAMPLE_URL: Final = "http://styr.local:3000"

# Sensors first: Home Assistant writes the states in this order. An automation that
# starts with a binary sensor then finds the matching list, not the one from before.
PLATFORMS: Final[list[Platform]] = [
    Platform.SENSOR,
    Platform.TODO,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CALENDAR,
    Platform.EVENT,
    Platform.IMAGE,
]

# Option keys and defaults
CONF_EXPIRING_SOON_DAYS: Final = "expiring_soon_days"
CONF_MEAL_PLAN_DAYS: Final = "meal_plan_days"
CONF_EVENT_DETAILS: Final = "event_details"
CONF_POLLING_INTERVAL: Final = "polling_interval"

DEFAULT_EXPIRING_SOON_DAYS: Final = 3
DEFAULT_MEAL_PLAN_DAYS: Final = 7
DEFAULT_POLLING_INTERVAL: Final = 300

MIN_EXPIRING_SOON_DAYS: Final = 1
MAX_EXPIRING_SOON_DAYS: Final = 30
MIN_MEAL_PLAN_DAYS: Final = 1
MAX_MEAL_PLAN_DAYS: Final = 30
MIN_POLLING_INTERVAL: Final = 30
MAX_POLLING_INTERVAL: Final = 3600

# Polling & SSE backoff settings
SSE_HEARTBEAT_TIMEOUT: Final = 60.0
SSE_RECONNECT_BASE_DELAY: Final = 2.0
SSE_RECONNECT_MAX_DELAY: Final = 60.0
POLLING_WHEN_SSE_CONNECTED: Final = timedelta(minutes=5)
API_TIMEOUT_SECONDS: Final = 15.0
MAX_MEAL_PLAN_QUERY_DAYS: Final = 90
UNREACHABLE_REPAIR_THRESHOLD: Final = 3

# Home Assistant bus event name
EVENT_STYR: Final = "styr_event"

# Styr SSE event types
SSE_EVENT_LIST: Final = "liste"
SSE_EVENT_STOCK: Final = "vorrat"
SSE_EVENT_MEAL_PLAN: Final = "essensplan"
SSE_EVENT_RECIPES: Final = "rezepte"
SSE_EVENT_COOKING: Final = "kochen"
SSE_EVENT_STOCK_BELOW_MIN: Final = "bestand_unter_minimum"
SSE_EVENT_COOKING_TIMER_FINISHED: Final = "kochtimer_abgelaufen"
SSE_EVENT_STATION_SCAN: Final = "station_scan"

SSE_REFRESH_EVENTS: Final[frozenset[str]] = frozenset(
    {
        SSE_EVENT_LIST,
        SSE_EVENT_STOCK,
        SSE_EVENT_MEAL_PLAN,
        SSE_EVENT_RECIPES,
        SSE_EVENT_COOKING,
    }
)

SSE_STRUCTURED_EVENTS: Final[frozenset[str]] = frozenset(
    {
        SSE_EVENT_STOCK_BELOW_MIN,
        SSE_EVENT_COOKING_TIMER_FINISHED,
        SSE_EVENT_STATION_SCAN,
    }
)

# Service / action names
SERVICE_ADD_ITEM: Final = "add_item"
SERVICE_BOOK_STOCK: Final = "book_stock"
SERVICE_UNDO_BOOKING: Final = "undo_booking"
SERVICE_PLAN_MEAL: Final = "plan_meal"
SERVICE_ADD_MISSING_TO_LIST: Final = "add_missing_to_list"
SERVICE_GET_STOCK: Final = "get_stock"
SERVICE_GET_MEAL_PLAN: Final = "get_meal_plan"
SERVICE_GET_RECIPES: Final = "get_recipes"
SERVICE_GET_TODAY: Final = "get_today"

# Service field names
ATTR_ENTRY_ID: Final = "entry_id"
ATTR_TEXT: Final = "text"
ATTR_NAME: Final = "name"
ATTR_AMOUNT: Final = "amount"
ATTR_UNIT: Final = "unit"
ATTR_NOTE: Final = "note"
ATTR_ALLOW_DUPLICATE: Final = "allow_duplicate"
ATTR_ACTION: Final = "action"
ATTR_STOCK_ID: Final = "stock_id"
ATTR_FOOD_ID: Final = "food_id"
ATTR_LOCATION: Final = "location"
ATTR_BEST_BEFORE: Final = "best_before"
ATTR_IDEMPOTENCY_KEY: Final = "idempotency_key"
ATTR_BOOKING_ID: Final = "booking_id"
ATTR_DATE: Final = "date"
ATTR_RECIPE_ID: Final = "recipe_id"
ATTR_FREE_TEXT: Final = "free_text"
ATTR_START_DATE: Final = "start_date"
ATTR_END_DATE: Final = "end_date"
ATTR_RESTOCK_ONLY: Final = "restock_only"

# Assist intent
INTENT_WHATS_FOR_DINNER: Final = "StyrWhatsForDinner"

# Repair issue prefixes
REPAIR_AUTH_FAILED_PREFIX: Final = "auth_failed_"
REPAIR_UNREACHABLE_PREFIX: Final = "unreachable_"

# Stock actions & locations (mapped to Styr API values)
STOCK_ACTIONS: Final[tuple[str, ...]] = ("einraeumen", "entnehmen")
STOCK_LOCATIONS: Final[tuple[str, ...]] = ("hwr", "kueche", "tiefkuehler", "sonstiges")
STORES: Final[tuple[str, ...]] = ("edeka", "aldi")
