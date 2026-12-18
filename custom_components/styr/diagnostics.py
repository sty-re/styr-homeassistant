"""Diagnostics support for the Styr integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant

from .coordinator import StyrConfigEntry

TO_REDACT: frozenset[str] = frozenset(
    {
        CONF_API_KEY,
        "api_key",
        "haushalt_name",
        "namen",
        "notiz",
        "freitext",
        "quelle",
    }
)


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: StyrConfigEntry,
) -> dict[str, Any]:
    """Return redacted diagnostics for a Styr config entry."""
    coordinator = entry.runtime_data
    data = coordinator.data

    summary: dict[str, Any] = {}
    instance: dict[str, Any] = {}
    if data is not None:
        instance = {
            "version": data.info.version,
            "instanz_id": data.info.instanz_id,
            "haushalt_name": data.info.haushalt_name,
            "funktionen": {
                "web_push": data.info.funktionen.web_push,
                "ha_spiegelung": data.info.funktionen.ha_spiegelung,
                "metriken": data.info.funktionen.metriken,
                "open_food_facts": data.info.funktionen.open_food_facts,
                "oidc": data.info.funktionen.oidc,
            },
        }
        summary = {
            "shopping_list_open_count": len(data.shopping_list.offen),
            "shopping_list_completed_count": len(data.shopping_list.erledigt),
            "stock_item_count": len(data.stock.bestand),
            "stock_restock_count": data.stock.nachschub_anzahl,
            "expiring_within_7d_count": len(data.today.ablaufend),
            "today_meals_count": len(data.today.essen_heute),
            "meal_plan_entries_count": len(data.meal_plan.eintraege),
            "meal_plan_missing_count": data.meal_plan.fehlt_anzahl,
            "recipe_count": len(data.recipes),
            "active_cooking_sessions": len(data.today.kochen),
        }

    raw: dict[str, Any] = {
        "entry": {
            "entry_id": entry.entry_id,
            "source": entry.source,
            "data": dict(entry.data),
            "options": dict(entry.options),
        },
        "instance": instance,
        "coordinator": {
            "sse_connected": coordinator.sse_connected,
            "consecutive_failures": coordinator.consecutive_failures,
            "last_update_success": coordinator.last_update_success,
            "update_interval_seconds": (
                coordinator.update_interval.total_seconds()
                if coordinator.update_interval is not None
                else None
            ),
        },
        "summary": summary,
    }
    return async_redact_data(raw, TO_REDACT)
