"""Sensor platform for the Styr integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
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

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class StyrSensorEntityDescription(SensorEntityDescription):
    """Describe a Styr sensor entity."""

    value_fn: Callable[[StyrCoordinator, StyrData], StateType | datetime]
    permission: str | None = None
    details: str | None = None
    attrs_fn: Callable[[StyrCoordinator, StyrData], dict[str, Any]] | None = None


def _meal(_c: StyrCoordinator, data: StyrData) -> str | None:
    names = ", ".join(m.name for m in data.today.essen_heute)
    return (names[:254] + "…" if len(names) > 255 else names) or None


SENSOR_DESCRIPTIONS: tuple[StyrSensorEntityDescription, ...] = (
    StyrSensorEntityDescription(
        key="expired_items",
        translation_key="expired_items",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c, data: data.today.count("abgelaufen"),
    ),
    StyrSensorEntityDescription(
        key="due_today",
        translation_key="due_today",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c, data: data.today.count("ablauf_heute"),
    ),
    StyrSensorEntityDescription(
        key="shopping_list_completed",
        translation_key="shopping_list_completed",
        state_class=SensorStateClass.MEASUREMENT,
        permission="liste",
        value_fn=lambda c, data: len(data.shopping_list.erledigt),
    ),
    StyrSensorEntityDescription(
        key="shopping_suggestions",
        translation_key="shopping_suggestions",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c, data: data.today.count("bald_dran"),
    ),
    StyrSensorEntityDescription(
        key="today_missing",
        translation_key="today_missing",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c, data: data.today.count("fehlt_heute"),
    ),
    StyrSensorEntityDescription(
        key="today_meals",
        translation_key="today_meals",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c, data: data.today.count("essen_heute"),
    ),
    StyrSensorEntityDescription(
        key="planned_days",
        translation_key="planned_days",
        state_class=SensorStateClass.MEASUREMENT,
        permission="essen",
        value_fn=lambda c, data: len({m.datum for m in data.meal_plan.eintraege}),
    ),
    StyrSensorEntityDescription(
        key="cookable",
        translation_key="cookable",
        state_class=SensorStateClass.MEASUREMENT,
        permission="essen",
        value_fn=lambda c, data: sum(r.kochbar == "alles_da" for r in data.recipes),
    ),
    StyrSensorEntityDescription(
        key="almost_cookable",
        translation_key="almost_cookable",
        state_class=SensorStateClass.MEASUREMENT,
        permission="essen",
        value_fn=lambda c, data: sum(r.kochbar == "fast" for r in data.recipes),
    ),
    StyrSensorEntityDescription(
        key="active_timers",
        translation_key="active_timers",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c, data: data.today.count("timer"),
    ),
    StyrSensorEntityDescription(
        key="stock_items",
        translation_key="stock_items",
        state_class=SensorStateClass.MEASUREMENT,
        permission="vorrat",
        value_fn=lambda c, data: sum(item.menge > 0 for item in data.stock.bestand),
    ),
    StyrSensorEntityDescription(
        key="last_update",
        translation_key="last_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c, data: c.last_success,
    ),
    StyrSensorEntityDescription(
        key="shopping_list_items",
        translation_key="shopping_list_items",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda _c, data: (
            len(data.shopping_list.offen)
            if data.info.allows("liste")
            else data.today.liste_offen_anzahl
        ),
        details="liste",
        attrs_fn=lambda _c, data: {
            "items": [item.name for item in data.shopping_list.offen],
            "completed_count": len(data.shopping_list.erledigt),
        },
    ),
    StyrSensorEntityDescription(
        key="stock_restock_needed",
        translation_key="stock_restock_needed",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda _c, data: (
            data.stock.nachschub_anzahl
            if data.info.allows("vorrat")
            else data.today.vorrat_nachschub_anzahl
        ),
        details="vorrat",
        attrs_fn=lambda _c, data: {
            "items": [item.name for item in data.stock.bestand if item.braucht_nachschub],
        },
    ),
    StyrSensorEntityDescription(
        key="expiring_soon",
        translation_key="expiring_soon",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda _c, data: data.today.ablaufend_anzahl,
        attrs_fn=lambda coordinator, data: {
            "window_days": coordinator.expiring_soon_days,
            "items": [
                {
                    "stock_id": item.vorrat_id,
                    "food_id": item.lebensmittel_id,
                    "name": item.name,
                    "amount": item.menge,
                    "unit": item.einheit,
                    "location": item.ort_name or item.ort,
                    "best_before": item.haltbar_bis,
                    "days_until": item.tage_bis,
                }
                for item in data.today.ablaufend
            ],
        },
    ),
    StyrSensorEntityDescription(
        key="todays_meal",
        translation_key="todays_meal",
        permission="essen",
        value_fn=_meal,
        attrs_fn=lambda _c, data: {
            "date": data.today.heute,
            "meals": [meal.to_dict() for meal in data.today.essen_heute],
            "missing_ingredients": [item.to_dict() for item in data.today.fehlt_fuer_heute],
            "recipe": data.today_recipe.to_dict() if data.today_recipe is not None else None,
        },
    ),
    StyrSensorEntityDescription(
        key="recipes_count",
        permission="essen",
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
        permission="essen",
        translation_key="meal_plan_missing_ingredients",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda _c, data: data.meal_plan.fehlt_anzahl,
        attrs_fn=lambda _c, data: {
            "from": data.meal_plan.von,
            "to": data.meal_plan.bis,
            "items": [
                need.name
                for need in data.meal_plan.bedarf
                if (
                    need.fehlt_noch
                    if need.fehlt_noch is not None
                    else need.zustand in ("fehlt", "knapp") and need.steht_auf_der_liste is False
                )
            ],
        },
    ),
    StyrSensorEntityDescription(
        key="stock_incoming",
        translation_key="stock_incoming",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda _c, data: data.today.vorrat_eingang_anzahl,
    ),
    StyrSensorEntityDescription(
        key="active_cooking_sessions",
        translation_key="active_cooking_sessions",
        state_class=SensorStateClass.MEASUREMENT,
        details="kochen",
        value_fn=lambda _c, data: data.today.count("kochen"),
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
        StyrSensorEntity(coordinator, description) for description in SENSOR_DESCRIPTIONS
    )


class StyrSensorEntity(StyrEntity, SensorEntity):
    """Sensor entity representing a Styr metric or state."""

    entity_description: StyrSensorEntityDescription
    _unrecorded_attributes = frozenset(
        {"items", "meals", "missing_ingredients", "recipe", "sessions"}
    )

    def __init__(
        self,
        coordinator: StyrCoordinator,
        description: StyrSensorEntityDescription,
    ) -> None:
        """Initialize the Styr sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description
        if description.permission:
            self.permissions = (description.permission,)

    @property
    def available(self) -> bool:
        """The last known update time stays readable offline."""
        if self.entity_description.key == "last_update":
            return True
        return super().available

    @property
    def native_value(self) -> StateType | datetime:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator, self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return additional structured attributes."""
        if self.entity_description.attrs_fn is None:
            return None
        if (area := self.entity_description.details) and not self.coordinator.allows(area):
            return None
        attrs = self.entity_description.attrs_fn(self.coordinator, self.coordinator.data)
        if attrs is not None and (
            (
                self.entity_description.key == "expiring_soon"
                and not self.coordinator.allows("vorrat")
            )
            or (
                self.entity_description.key == "meal_plan_missing_ingredients"
                and not self.coordinator.allows("liste")
            )
        ):
            attrs.pop("items", None)
        return attrs
