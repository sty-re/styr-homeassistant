"""Sensor platform for the Styr integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .coordinator import StyrConfigEntry, StyrCoordinator, StyrData
from .entity import StyrEntity
from .models import StyrStockItem

PARALLEL_UPDATES = 0


def _expiring_items(coordinator: StyrCoordinator) -> list[StyrStockItem]:
    """Return in-stock items expiring within the configured window (including expired)."""
    window = coordinator.expiring_soon_days
    items = [
        item
        for item in coordinator.data.stock.bestand
        if item.menge > 0 and item.tage_bis is not None and item.tage_bis <= window
    ]
    items.sort(key=lambda item: (item.tage_bis if item.tage_bis is not None else 9999, item.name))
    return items


@dataclass(frozen=True, kw_only=True)
class StyrSensorEntityDescription(SensorEntityDescription):
    """Describe a Styr sensor entity."""

    value_fn: Callable[[StyrCoordinator, StyrData], StateType]
    attrs_fn: Callable[[StyrCoordinator, StyrData], dict[str, Any]] | None = None


SENSOR_DESCRIPTIONS: tuple[StyrSensorEntityDescription, ...] = (
    StyrSensorEntityDescription(
        key="shopping_list_items",
        translation_key="shopping_list_items",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda _c, data: len(data.shopping_list.offen),
        attrs_fn=lambda _c, data: {
            "items": [item.name for item in data.shopping_list.offen],
            "completed_count": len(data.shopping_list.erledigt),
        },
    ),
    StyrSensorEntityDescription(
        key="stock_restock_needed",
        translation_key="stock_restock_needed",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda _c, data: data.stock.nachschub_anzahl,
        attrs_fn=lambda _c, data: {
            "items": [
                item.name
                for item in data.stock.bestand
                if item.braucht_nachschub
            ],
        },
    ),
    StyrSensorEntityDescription(
        key="expiring_soon",
        translation_key="expiring_soon",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda coordinator, _d: len(_expiring_items(coordinator)),
        attrs_fn=lambda coordinator, _d: {
            "window_days": coordinator.expiring_soon_days,
            "items": [
                {
                    "stock_id": item.id,
                    "food_id": item.lebensmittel_id,
                    "name": item.name,
                    "amount": item.menge,
                    "unit": item.einheit,
                    "location": item.ort_name,
                    "best_before": item.haltbar_bis,
                    "days_until": item.tage_bis,
                }
                for item in _expiring_items(coordinator)
            ],
        },
    ),
    StyrSensorEntityDescription(
        key="todays_meal",
        translation_key="todays_meal",
        value_fn=lambda _c, data: (
            ", ".join(meal.name for meal in data.today.essen_heute)
            if data.today.essen_heute
            else None
        ),
        attrs_fn=lambda _c, data: {
            "date": data.today.heute,
            "meals": [meal.to_dict() for meal in data.today.essen_heute],
            "missing_ingredients": [
                item.to_dict() for item in data.today.fehlt_fuer_heute
            ],
            "recipe": data.today_recipe.to_dict() if data.today_recipe is not None else None,
        },
    ),
    StyrSensorEntityDescription(
        key="recipes_count",
        translation_key="recipes_count",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda _c, data: len(data.recipes),
        attrs_fn=lambda _c, data: {
            "cookable_now": sum(1 for r in data.recipes if r.kochbar == "alles_da"),
            "almost_cookable": sum(1 for r in data.recipes if r.kochbar == "fast"),
        },
    ),
    StyrSensorEntityDescription(
        key="meal_plan_missing_ingredients",
        translation_key="meal_plan_missing_ingredients",
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=lambda _c, data: data.meal_plan.fehlt_anzahl,
        attrs_fn=lambda _c, data: {
            "from": data.meal_plan.von,
            "to": data.meal_plan.bis,
            "items": [
                need.name
                for need in data.meal_plan.bedarf
                if need.zustand in ("fehlt", "knapp") and not need.steht_auf_der_liste
            ],
        },
    ),
    StyrSensorEntityDescription(
        key="stock_incoming",
        translation_key="stock_incoming",
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=lambda _c, data: data.today.vorrat_eingang_anzahl,
    ),
    StyrSensorEntityDescription(
        key="active_cooking_sessions",
        translation_key="active_cooking_sessions",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda _c, data: len(data.today.kochen),
        attrs_fn=lambda _c, data: {
            "sessions": [session.to_dict() for session in data.today.kochen],
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StyrConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Styr sensor entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        StyrSensorEntity(coordinator, description)
        for description in SENSOR_DESCRIPTIONS
    )


class StyrSensorEntity(StyrEntity, SensorEntity):
    """Sensor entity representing a Styr metric or state."""

    entity_description: StyrSensorEntityDescription

    def __init__(
        self,
        coordinator: StyrCoordinator,
        description: StyrSensorEntityDescription,
    ) -> None:
        """Initialize the Styr sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> StateType:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator, self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return additional structured attributes."""
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator, self.coordinator.data)
