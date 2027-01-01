"""Tests for all Styr entity platforms."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import aiohttp
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.styr.const import (
    CONF_EXPIRING_SOON_DAYS,
    CONF_MEAL_PLAN_DAYS,
    DOMAIN,
    PLATFORMS,
    SSE_EVENT_COOKING_TIMER_FINISHED,
    SSE_EVENT_STATION_SCAN,
    SSE_EVENT_STOCK_BELOW_MIN,
)
from custom_components.styr.image import StyrTodaysRecipeImageEntity
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.components.calendar import DOMAIN as CALENDAR_DOMAIN
from homeassistant.components.todo import (
    ATTR_DESCRIPTION,
    ATTR_ITEM,
    ATTR_RENAME,
    ATTR_STATUS,
    DOMAIN as TODO_DOMAIN,
    TodoServices,
)
from homeassistant.const import (
    ATTR_ENTITY_ID,
    STATE_OFF,
    STATE_ON,
    STATE_UNKNOWN,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .conftest import (
    BASE_URL,
    FOOD_ID_1,
    INSTANCE_ID,
    ITEM_ID_1,
    ITEM_ID_2,
    LIST_PAYLOAD,
    MEAL_ENTRY_ID_1,
    MEAL_PLAN_PAYLOAD,
    RECIPE_ID_1,
    SAMPLE_PNG,
    STOCK_PAYLOAD,
    TODAY_PAYLOAD,
    mock_standard_endpoints,
)


async def _setup(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    entry: MockConfigEntry,
    **overrides: Any,
) -> None:
    entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock, **overrides)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def test_sensors_come_first() -> None:
    """Test sensors know the new values when a binary sensor starts an automation."""
    assert PLATFORMS.index(Platform.SENSOR) < PLATFORMS.index(Platform.BINARY_SENSOR)


async def test_todo_platform_crud_and_bulk_clear(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test two-way todo shopping list create, update, check/uncheck, delete, and bulk clear."""
    await _setup(hass, aioclient_mock, mock_config_entry)

    entity_id = "todo.styr_familie_beispiel_shopping_list"
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == "2"

    # Fetch items via todo.get_items
    resp = await hass.services.async_call(
        TODO_DOMAIN,
        TodoServices.GET_ITEMS,
        {ATTR_ENTITY_ID: entity_id},
        blocking=True,
        return_response=True,
    )
    items = resp[entity_id]["items"]
    assert len(items) == 3
    assert items[0]["summary"] == "Milch"
    assert items[0]["description"] == "2 l · Bio"
    assert items[0]["status"] == "needs_action"
    assert items[2]["summary"] == "Äpfel"
    assert items[2]["status"] == "completed"

    # Add item with quantity in description
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/liste",
        status=201,
        json={"posten": LIST_PAYLOAD["offen"][0], "schon_drauf": False},
    )
    await hass.services.async_call(
        TODO_DOMAIN,
        TodoServices.ADD_ITEM,
        {
            ATTR_ENTITY_ID: entity_id,
            ATTR_ITEM: "Hafermilch",
            ATTR_DESCRIPTION: "2 l · Bio",
        },
        blocking=True,
    )
    post_calls = [
        c for c in aioclient_mock.mock_calls if c[0] == "POST" and str(c[1]).endswith("/api/v1/liste")
    ]
    assert post_calls[-1][2] == {
        "doppelt": True,
        "eingabe": "2 l Hafermilch",
        "notiz": "Bio",
    }

    # Add item with plain note in description
    await hass.services.async_call(
        TODO_DOMAIN,
        TodoServices.ADD_ITEM,
        {
            ATTR_ENTITY_ID: entity_id,
            ATTR_ITEM: "Käse",
            ATTR_DESCRIPTION: "Gerieben",
        },
        blocking=True,
    )
    post_calls = [
        c for c in aioclient_mock.mock_calls if c[0] == "POST" and str(c[1]).endswith("/api/v1/liste")
    ]
    assert post_calls[-1][2] == {
        "doppelt": True,
        "eingabe": "Käse",
        "notiz": "Gerieben",
    }

    # Update item: rename, quantity description, and check off
    aioclient_mock.patch(
        f"{BASE_URL}/api/v1/liste/{ITEM_ID_1}",
        json={"posten": LIST_PAYLOAD["offen"][0]},
    )
    await hass.services.async_call(
        TODO_DOMAIN,
        TodoServices.UPDATE_ITEM,
        {
            ATTR_ENTITY_ID: entity_id,
            ATTR_ITEM: ITEM_ID_1,
            ATTR_RENAME: "Vollmilch",
            ATTR_DESCRIPTION: "3 l",
            ATTR_STATUS: "completed",
        },
        blocking=True,
    )
    patch_calls = [c for c in aioclient_mock.mock_calls if c[0] == "PATCH"]
    assert patch_calls[-1][2] == {
        "name": "Vollmilch",
        "menge_text": "3 l",
        "notiz": None,
        "erledigt": True,
    }

    # Update item: plain note only (no quantity prefix) & separator without quantity prefix
    await hass.services.async_call(
        TODO_DOMAIN,
        TodoServices.UPDATE_ITEM,
        {
            ATTR_ENTITY_ID: entity_id,
            ATTR_ITEM: ITEM_ID_1,
            ATTR_DESCRIPTION: "Bio · Laktosefrei",
        },
        blocking=True,
    )
    patch_calls = [c for c in aioclient_mock.mock_calls if c[0] == "PATCH"]
    assert patch_calls[-1][2] == {
        "menge": None,
        "einheit": None,
        "notiz": "Bio · Laktosefrei",
    }

    # Update item: no-op when nothing changed does not issue a PATCH
    patch_count_before = len(patch_calls)
    await hass.services.async_call(
        TODO_DOMAIN,
        TodoServices.UPDATE_ITEM,
        {
            ATTR_ENTITY_ID: entity_id,
            ATTR_ITEM: ITEM_ID_2,
            ATTR_RENAME: "Brot",
            ATTR_STATUS: "needs_action",
        },
        blocking=True,
    )
    assert len([c for c in aioclient_mock.mock_calls if c[0] == "PATCH"]) == patch_count_before

    # Update item: clear description
    await hass.services.async_call(
        TODO_DOMAIN,
        TodoServices.UPDATE_ITEM,
        {
            ATTR_ENTITY_ID: entity_id,
            ATTR_ITEM: ITEM_ID_1,
            ATTR_DESCRIPTION: "",
        },
        blocking=True,
    )
    patch_calls = [c for c in aioclient_mock.mock_calls if c[0] == "PATCH"]
    assert patch_calls[-1][2] == {"menge": None, "einheit": None, "notiz": None}

    # Delete a single open item (and ignore 404 for already-removed item)
    aioclient_mock.delete(
        f"{BASE_URL}/api/v1/liste/{ITEM_ID_2}",
        status=404,
        json={"fehler": "Nicht da"},
    )
    await hass.services.async_call(
        TODO_DOMAIN,
        TodoServices.REMOVE_ITEM,
        {ATTR_ENTITY_ID: entity_id, ATTR_ITEM: ITEM_ID_2},
        blocking=True,
    )
    assert any(
        c[0] == "DELETE" and str(c[1]).endswith(f"/api/v1/liste/{ITEM_ID_2}")
        for c in aioclient_mock.mock_calls
    )

    # Remove completed items uses bulk POST /api/v1/liste/aufraeumen
    aioclient_mock.post(f"{BASE_URL}/api/v1/liste/aufraeumen", json={"geloescht": 1})
    await hass.services.async_call(
        TODO_DOMAIN,
        TodoServices.REMOVE_COMPLETED_ITEMS,
        {ATTR_ENTITY_ID: entity_id},
        blocking=True,
    )
    assert any(
        c[0] == "POST" and str(c[1]).endswith("/api/v1/liste/aufraeumen")
        for c in aioclient_mock.mock_calls
    )


async def test_action_without_an_answer(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test somebody who adds an item is not told about sockets."""
    await _setup(hass, aioclient_mock, mock_config_entry)
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/liste",
        exc=aiohttp.ClientError("Cannot connect to host styr:3000 ssl:default"),
    )
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            TODO_DOMAIN,
            TodoServices.ADD_ITEM,
            {
                ATTR_ENTITY_ID: "todo.styr_familie_beispiel_shopping_list",
                ATTR_ITEM: "Milch",
            },
            blocking=True,
        )
    assert str(err.value) == "Failed to connect to the Styr instance"


async def test_todo_api_error_raises_ha_error(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test todo actions raise HomeAssistantError on API failures."""
    await _setup(hass, aioclient_mock, mock_config_entry)
    entity_id = "todo.styr_familie_beispiel_shopping_list"
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/liste", status=400, json={"fehler": "Zu lang"}
    )
    with pytest.raises(HomeAssistantError, match="returned an error: Zu lang"):
        await hass.services.async_call(
            TODO_DOMAIN,
            TodoServices.ADD_ITEM,
            {ATTR_ENTITY_ID: entity_id, ATTR_ITEM: "Milch"},
            blocking=True,
        )

    aioclient_mock.patch(
        f"{BASE_URL}/api/v1/liste/{ITEM_ID_1}",
        status=500,
        json={"fehler": "Server"},
    )
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            TODO_DOMAIN,
            TodoServices.UPDATE_ITEM,
            {ATTR_ENTITY_ID: entity_id, ATTR_ITEM: ITEM_ID_1, ATTR_RENAME: "Neu"},
            blocking=True,
        )

    aioclient_mock.delete(
        f"{BASE_URL}/api/v1/liste/{ITEM_ID_1}",
        status=500,
        json={"fehler": "Server"},
    )
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            TODO_DOMAIN,
            TodoServices.REMOVE_ITEM,
            {ATTR_ENTITY_ID: entity_id, ATTR_ITEM: ITEM_ID_1},
            blocking=True,
        )


async def test_calendar_platform_events_create_and_delete(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test calendar meal plan listing (incl. >90d chunking), creation, and deletion."""
    await _setup(hass, aioclient_mock, mock_config_entry)

    entity_id = "calendar.styr_familie_beispiel_meal_plan"
    state = hass.states.get(entity_id)
    assert state is not None

    # Fetch events across > 90 days to exercise chunking
    tz = dt_util.get_default_time_zone()
    aioclient_mock.clear_requests()
    aioclient_mock.get(
        f"{BASE_URL}/api/v1/essensplan?von=2026-12-01&bis=2027-02-28",
        json=MEAL_PLAN_PAYLOAD,
    )
    aioclient_mock.get(
        f"{BASE_URL}/api/v1/essensplan?von=2027-03-01&bis=2027-03-10",
        json={**MEAL_PLAN_PAYLOAD, "eintraege": []},
    )
    cal_entity = hass.data[CALENDAR_DOMAIN].get_entity(entity_id)
    assert cal_entity is not None
    events = await cal_entity.async_get_events(
        hass,
        datetime(2026, 12, 1, 0, 0, tzinfo=tz),
        datetime(2027, 3, 11, 0, 0, tzinfo=tz),
    )
    assert len(events) == 2
    assert events[0].summary == "Spaghetti Bolognese"
    assert events[0].start == date(2026, 12, 18)
    assert events[0].end == date(2026, 12, 19)
    assert events[0].description == "Klassiker mit Tomaten"

    # Non-midnight end datetime & inverted range
    assert (
        await cal_entity.async_get_events(
            hass,
            datetime(2026, 12, 10, 0, 0, tzinfo=tz),
            datetime(2026, 12, 5, 12, 0, tzinfo=tz),
        )
        == []
    )

    # Restore standard mocks for subsequent refresh calls
    mock_standard_endpoints(aioclient_mock)

    # Create event matching a known recipe links recipe_id
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/essensplan",
        status=201,
        json={"eintrag": MEAL_PLAN_PAYLOAD["eintraege"][0]},
    )
    await hass.services.async_call(
        CALENDAR_DOMAIN,
        "create_event",
        {
            ATTR_ENTITY_ID: entity_id,
            "summary": "spaghetti bolognese",
            "start_date": "2026-12-20",
            "end_date": "2026-12-21",
        },
        blocking=True,
    )
    post_calls = [
        c for c in aioclient_mock.mock_calls if c[0] == "POST" and str(c[1]).endswith("/api/v1/essensplan")
    ]
    assert post_calls[-1][2] == {"datum": "2026-12-20", "rezept_id": RECIPE_ID_1}

    # Create event with unknown summary uses freitext
    await hass.services.async_call(
        CALENDAR_DOMAIN,
        "create_event",
        {
            ATTR_ENTITY_ID: entity_id,
            "summary": "Pizza bestellen",
            "start_date": "2026-12-21",
            "end_date": "2026-12-22",
        },
        blocking=True,
    )
    post_calls = [
        c for c in aioclient_mock.mock_calls if c[0] == "POST" and str(c[1]).endswith("/api/v1/essensplan")
    ]
    assert post_calls[-1][2] == {"datum": "2026-12-21", "freitext": "Pizza bestellen"}

    # Create event with datetime dtstart & invalid empty summary
    await cal_entity.async_create_event(
        summary="Suppe",
        dtstart=datetime(2026, 12, 22, 18, 0, tzinfo=UTC),
    )
    with pytest.raises(HomeAssistantError):
        await cal_entity.async_create_event(summary="", dtstart=date(2026, 12, 22))

    # Update event (move date and switch to known recipe or free text)
    aioclient_mock.patch(
        f"{BASE_URL}/api/v1/essensplan/{MEAL_ENTRY_ID_1}",
        json={"eintrag": {**MEAL_PLAN_PAYLOAD["eintraege"][0], "datum": "2026-12-23"}},
    )
    await cal_entity.async_update_event(
        MEAL_ENTRY_ID_1,
        {"dtstart": date(2026, 12, 23), "summary": "spaghetti bolognese"},
    )
    patch_calls = [
        c
        for c in aioclient_mock.mock_calls
        if c[0] == "PATCH" and str(c[1]).endswith(f"/api/v1/essensplan/{MEAL_ENTRY_ID_1}")
    ]
    assert patch_calls[-1][2] == {"datum": "2026-12-23", "rezept_id": RECIPE_ID_1}

    await cal_entity.async_update_event(
        MEAL_ENTRY_ID_1,
        {"dtstart": datetime(2026, 12, 24, 18, 0, tzinfo=UTC), "summary": "Reste"},
    )
    patch_calls = [
        c
        for c in aioclient_mock.mock_calls
        if c[0] == "PATCH" and str(c[1]).endswith(f"/api/v1/essensplan/{MEAL_ENTRY_ID_1}")
    ]
    assert patch_calls[-1][2] == {"datum": "2026-12-24", "freitext": "Reste"}

    # No-op update and empty summary validation
    patch_count = len(patch_calls)
    await cal_entity.async_update_event(MEAL_ENTRY_ID_1, {})
    assert (
        len(
            [
                c
                for c in aioclient_mock.mock_calls
                if c[0] == "PATCH"
                and str(c[1]).endswith(f"/api/v1/essensplan/{MEAL_ENTRY_ID_1}")
            ]
        )
        == patch_count
    )
    with pytest.raises(HomeAssistantError):
        await cal_entity.async_update_event(MEAL_ENTRY_ID_1, {"summary": "   "})

    # Delete event
    aioclient_mock.delete(
        f"{BASE_URL}/api/v1/essensplan/{MEAL_ENTRY_ID_1}",
        json={"geloescht": True, "id": MEAL_ENTRY_ID_1},
    )
    await cal_entity.async_delete_event(MEAL_ENTRY_ID_1)
    assert any(
        c[0] == "DELETE" and str(c[1]).endswith(f"/api/v1/essensplan/{MEAL_ENTRY_ID_1}")
        for c in aioclient_mock.mock_calls
    )

    # Calendar API error handling
    aioclient_mock.clear_requests()
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/essensplan", status=500, json={"fehler": "boom"}
    )
    aioclient_mock.patch(
        f"{BASE_URL}/api/v1/essensplan/{MEAL_ENTRY_ID_1}",
        status=500,
        json={"fehler": "boom"},
    )
    aioclient_mock.delete(
        f"{BASE_URL}/api/v1/essensplan/{MEAL_ENTRY_ID_1}",
        status=500,
        json={"fehler": "boom"},
    )
    aioclient_mock.get(
        f"{BASE_URL}/api/v1/essensplan?von=2026-12-01&bis=2026-12-02",
        status=500,
        json={"fehler": "boom"},
    )
    with pytest.raises(HomeAssistantError):
        await cal_entity.async_create_event(summary="Test", dtstart=date(2026, 12, 22))
    with pytest.raises(HomeAssistantError):
        await cal_entity.async_update_event(
            MEAL_ENTRY_ID_1, {"dtstart": date(2026, 12, 23)}
        )
    with pytest.raises(HomeAssistantError):
        await cal_entity.async_delete_event(MEAL_ENTRY_ID_1)
    with pytest.raises(HomeAssistantError):
        await cal_entity.async_get_events(
            hass,
            datetime(2026, 12, 1, 0, 0, tzinfo=tz),
            datetime(2026, 12, 2, 12, 0, tzinfo=tz),
        )


async def test_sensors_and_binary_sensors_and_options(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    disable_sse: None,
) -> None:
    """Test enabled and disabled-by-default sensors, binary sensors, and option window."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Styr (Familie Beispiel)",
        unique_id=INSTANCE_ID,
        data={"url": BASE_URL, "api_key": "styr_0123456789abcdef0123456789abcdef"},
        options={CONF_EXPIRING_SOON_DAYS: 6, CONF_MEAL_PLAN_DAYS: 5},
    )
    today_6d = {
        **TODAY_PAYLOAD,
        "ablaufend_anzahl": 2,
        "ablaufend": [
            TODAY_PAYLOAD["ablaufend"][0],
            {
                "vorrat_id": STOCK_PAYLOAD["bestand"][1]["id"],
                "lebensmittel_id": STOCK_PAYLOAD["bestand"][1]["lebensmittel_id"],
                "name": "Joghurt",
                "menge": 2,
                "einheit": "Becher",
                "ort": "kueche",
                "ort_name": "Küche",
                "haltbar_bis": "2026-12-23",
                "tage_bis": 5,
            },
        ],
    }
    await _setup(hass, aioclient_mock, entry, today=today_6d)

    assert any(
        c[0] == "GET" and str(c[1]).endswith("/api/v1/heute?tage=6")
        for c in aioclient_mock.mock_calls
    )
    assert hass.states.get("sensor.styr_familie_beispiel_shopping_list_items").state == "2"
    assert hass.states.get("sensor.styr_familie_beispiel_restock_needed").state == "1"
    # With expiring_soon_days=6, /api/v1/heute?tage=6 returns both Milch (0d) and Joghurt (5d)
    expiring = hass.states.get("sensor.styr_familie_beispiel_expiring_soon")
    assert expiring is not None
    assert expiring.state == "2"
    assert expiring.attributes["window_days"] == 6

    meal = hass.states.get("sensor.styr_familie_beispiel_today_s_meal")
    assert meal is not None
    assert meal.state == "Spaghetti Bolognese"
    assert meal.attributes["recipe"]["id"] == RECIPE_ID_1
    assert meal.attributes["recipe"]["portionen"] == 4

    recipes = hass.states.get("sensor.styr_familie_beispiel_recipes")
    assert recipes is not None
    assert recipes.state == "2"
    assert recipes.attributes["cookable_now"] == 1

    # Binary sensor expires_today is ON because Milch has tage_bis=0
    expires_today = hass.states.get("binary_sensor.styr_familie_beispiel_expires_today")
    assert expires_today is not None
    assert expires_today.state == STATE_ON
    assert expires_today.attributes["expiring_today"] == ["Milch"]

    # The overview and live connection are included on new installations.
    ent_reg = er.async_get(hass)
    for unique_suffix in (
        "meal_plan_missing_ingredients",
        "stock_incoming",
        "active_cooking_sessions",
        "sse_connected",
    ):
        domain_prefix = "binary_sensor" if unique_suffix == "sse_connected" else "sensor"
        ent_id = ent_reg.async_get_entity_id(
            domain_prefix, DOMAIN, f"{INSTANCE_ID}_{unique_suffix}"
        )
        assert ent_id is not None
        reg_entry = ent_reg.async_get(ent_id)
        assert reg_entry is not None
        assert reg_entry.disabled_by is None

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert (
        hass.states.get(
            "sensor.styr_familie_beispiel_missing_meal_plan_ingredients"
        ).state
        == "1"
    )
    assert hass.states.get("sensor.styr_familie_beispiel_unpacked_purchases").state == "2"
    assert (
        hass.states.get("sensor.styr_familie_beispiel_active_cooking_sessions").state
        == "1"
    )
    # A quiet household may have no list or meal events for hours.
    live_entity = "binary_sensor.styr_familie_beispiel_live_connection"
    assert hass.states.get(live_entity).state == STATE_OFF
    entry.runtime_data._set_sse_state(True)
    assert hass.states.get(live_entity).state == STATE_ON
    entry.runtime_data._set_sse_state(False)
    assert hass.states.get(live_entity).state == STATE_OFF


async def test_todays_meal_none_and_expires_today_off(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test today's meal unknown when empty and expires_today off when nothing expires."""
    empty_today = {**TODAY_PAYLOAD, "essen_heute": [], "ablaufend": [], "ablaufend_anzahl": 0}
    safe_stock = {
        "bestand": [STOCK_PAYLOAD["bestand"][1]],
        "nachschub_anzahl": 0,
    }
    await _setup(
        hass,
        aioclient_mock,
        mock_config_entry,
        today=empty_today,
        stock=safe_stock,
    )

    assert hass.states.get("sensor.styr_familie_beispiel_today_s_meal").state == STATE_UNKNOWN
    assert (
        hass.states.get("binary_sensor.styr_familie_beispiel_expires_today").state
        == STATE_OFF
    )


async def test_image_platform_caching_and_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test today's recipe photo fetches bytes, uses ETag 304 cache, and handles missing photos."""
    await _setup(hass, aioclient_mock, mock_config_entry)

    entity_id = "image.styr_familie_beispiel_today_s_recipe_photo"
    entity = hass.data["image"].get_entity(entity_id)
    assert isinstance(entity, StyrTodaysRecipeImageEntity)

    img_bytes = await entity.async_image()
    assert img_bytes == SAMPLE_PNG
    assert entity.content_type == "image/png"

    # Second fetch returns 304 -> serves cached bytes
    aioclient_mock.clear_requests()
    aioclient_mock.get(
        f"{BASE_URL}/api/v1/rezepte/{RECIPE_ID_1}/bild",
        status=304,
        headers={"ETag": '"img-1"'},
    )
    assert await entity.async_image() == SAMPLE_PNG

    # API error returns cached image
    aioclient_mock.clear_requests()
    aioclient_mock.get(
        f"{BASE_URL}/api/v1/rezepte/{RECIPE_ID_1}/bild",
        exc=aiohttp.ClientError("timeout"),
    )
    assert await entity.async_image() == SAMPLE_PNG

    # 404 returns None
    aioclient_mock.clear_requests()
    aioclient_mock.get(
        f"{BASE_URL}/api/v1/rezepte/{RECIPE_ID_1}/bild",
        status=404,
        json={"fehler": "Kein Bild"},
    )
    assert await entity.async_image() is None

    # Coordinator update removing today's meal clears photo
    aioclient_mock.clear_requests()
    mock_standard_endpoints(
        aioclient_mock,
        today={**TODAY_PAYLOAD, "essen_heute": []},
    )
    await mock_config_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert await entity.async_image() is None


async def test_event_entities(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Details are available when explicitly enabled."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_config_entry, options={"event_details": True})
    mock_standard_endpoints(aioclient_mock)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    coordinator = mock_config_entry.runtime_data

    coordinator._dispatch_structured_event(
        SSE_EVENT_STATION_SCAN,
        {
            "station": "Küche",
            "lebensmittel_id": FOOD_ID_1,
            "name": "Milch",
            "aktion": "einraeumen",
            "menge": 2,
            "einheit": "l",
        },
    )
    scan_state = hass.states.get("event.styr_familie_beispiel_station_scan")
    assert scan_state is not None
    assert scan_state.attributes["event_type"] == "einraeumen"
    assert scan_state.attributes["name"] == "Milch"

    coordinator._dispatch_structured_event(
        SSE_EVENT_COOKING_TIMER_FINISHED,
        {
            "rezept_id": RECIPE_ID_1,
            "rezept_titel": "Spaghetti Bolognese",
            "timer_id": "t1",
            "schritt": 2,
            "text": "Fertig",
        },
    )
    timer_state = hass.states.get("event.styr_familie_beispiel_cooking_timer_finished")
    assert timer_state is not None
    assert timer_state.attributes["event_type"] == "finished"
    assert timer_state.attributes["rezept_titel"] == "Spaghetti Bolognese"

    coordinator._dispatch_structured_event(
        SSE_EVENT_STOCK_BELOW_MIN,
        {
            "lebensmittel_id": FOOD_ID_1,
            "name": "Milch",
            "menge": 1,
            "mindestmenge": 2,
            "einheit": "l",
        },
    )
    low_state = hass.states.get("event.styr_familie_beispiel_stock_below_minimum")
    assert low_state is not None
    assert low_state.attributes["event_type"] == "below_minimum"
    assert low_state.attributes["mindestmenge"] == 2


async def test_button_add_missing_ingredients(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test pressing the button posts missing ingredients for the meal plan window."""
    await _setup(hass, aioclient_mock, mock_config_entry)

    entity_id = "button.styr_familie_beispiel_add_missing_meal_plan_ingredients"
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/essensplan/auf-die-liste",
        json={"eingetragen": 2},
    )
    await hass.services.async_call(
        BUTTON_DOMAIN,
        SERVICE_PRESS,
        {ATTR_ENTITY_ID: entity_id},
        blocking=True,
    )
    post_calls = [
        c
        for c in aioclient_mock.mock_calls
        if c[0] == "POST" and str(c[1]).endswith("/api/v1/essensplan/auf-die-liste")
    ]
    assert len(post_calls) == 1
    body = post_calls[0][2]
    assert "von" in body
    assert "bis" in body
    assert (
        date.fromisoformat(body["bis"]) - date.fromisoformat(body["von"])
        == timedelta(days=6)
    )

    # Error handling
    aioclient_mock.clear_requests()
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/essensplan/auf-die-liste",
        status=500,
        json={"fehler": "Kaputt"},
    )
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            BUTTON_DOMAIN,
            SERVICE_PRESS,
            {ATTR_ENTITY_ID: entity_id},
            blocking=True,
        )
