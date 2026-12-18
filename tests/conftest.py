"""Shared fixtures and mock payloads for Styr tests."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.styr.const import DOMAIN
from homeassistant.const import CONF_API_KEY, CONF_URL

BASE_URL = "http://styr.local:3000"
API_KEY = "styr_0123456789abcdef0123456789abcdef"
INSTANCE_ID = "11111111-1111-4111-8111-111111111111"
RECIPE_ID_1 = "22222222-2222-4222-8222-222222222222"
RECIPE_ID_2 = "33333333-3333-4333-8333-333333333333"
ITEM_ID_1 = "44444444-4444-4444-8444-444444444444"
ITEM_ID_2 = "55555555-5555-4555-8555-555555555555"
ITEM_ID_3 = "66666666-6666-4666-8666-666666666666"
FOOD_ID_1 = "77777777-7777-4777-8777-777777777777"
FOOD_ID_2 = "88888888-8888-4888-8888-888888888888"
STOCK_ID_1 = "99999999-9999-4999-8999-999999999999"
STOCK_ID_2 = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
MEAL_ENTRY_ID_1 = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
MEAL_ENTRY_ID_2 = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
BOOKING_ID_1 = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"

SAMPLE_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00\x00"
    b"\x02\x00\x01\xe2!\xbc3\x00\x00\x00\x00IEND\xaeB`\x82"
)

INFO_PAYLOAD: dict[str, Any] = {
    "version": "0.1.0",
    "instanz_id": INSTANCE_ID,
    "haushalt_name": "Familie Beispiel",
    "funktionen": {
        "web_push": True,
        "ha_spiegelung": False,
        "metriken": False,
        "open_food_facts": True,
        "oidc": False,
    },
}

TODAY_PAYLOAD: dict[str, Any] = {
    "heute": "2026-12-18",
    "essen_heute": [
        {
            "id": MEAL_ENTRY_ID_1,
            "name": "Spaghetti Bolognese",
            "rezept_id": RECIPE_ID_1,
            "bild_url": f"/api/v1/rezepte/{RECIPE_ID_1}/bild",
        }
    ],
    "fehlt_fuer_heute": [
        {
            "lebensmittel_id": FOOD_ID_1,
            "name": "Parmesan",
            "menge": 100,
            "einheit": "g",
            "vorhanden": 0,
            "zustand": "fehlt",
            "auf_der_liste": False,
        }
    ],
    "liste_offen_anzahl": 2,
    "liste_offen": ["Milch", "Brot"],
    "vorrat_nachschub_anzahl": 1,
    "vorrat_nachschub": ["Milch"],
    "vorrat_eingang_anzahl": 2,
    "ablaufend_anzahl": 1,
    "ablaufend": [
        {
            "vorrat_id": STOCK_ID_1,
            "lebensmittel_id": FOOD_ID_1,
            "name": "Milch",
            "menge": 1,
            "einheit": "l",
            "ort": "kueche",
            "ort_name": "Küche",
            "haltbar_bis": "2026-12-18",
            "tage_bis": 0,
        }
    ],
    "woche": [
        {"datum": "2026-12-19", "essen": ["Linsensuppe"]},
        {"datum": "2026-12-20", "essen": []},
        {"datum": "2026-12-21", "essen": []},
    ],
    "bald_dran": ["Butter"],
    "kochen": [
        {
            "rezept_id": RECIPE_ID_1,
            "titel": "Spaghetti Bolognese",
            "namen": ["Anna"],
            "schritt": 2,
            "schritte": 5,
            "text": "Soße köcheln lassen",
            "timer": [{"id": "t1", "rest_ms": 60000}],
        }
    ],
}

LIST_PAYLOAD: dict[str, Any] = {
    "offen": [
        {
            "id": ITEM_ID_1,
            "lebensmittel_id": FOOD_ID_1,
            "name": "Milch",
            "menge": 2,
            "einheit": "l",
            "menge_text": "2 l",
            "notiz": "Bio",
            "kategorie": "kuehlung",
            "laden": "aldi",
            "erledigt": False,
            "erledigt_am": None,
            "hinzugefuegt_am": "2026-12-18T08:00:00.000Z",
        },
        {
            "id": ITEM_ID_2,
            "lebensmittel_id": FOOD_ID_2,
            "name": "Brot",
            "menge": None,
            "einheit": None,
            "menge_text": None,
            "notiz": None,
            "kategorie": "backwaren",
            "laden": None,
            "erledigt": False,
            "erledigt_am": None,
            "hinzugefuegt_am": "2026-12-18T08:05:00.000Z",
        },
    ],
    "erledigt": [
        {
            "id": ITEM_ID_3,
            "lebensmittel_id": None,
            "name": "Äpfel",
            "menge": 4,
            "einheit": "Stück",
            "menge_text": "4 Stück",
            "notiz": None,
            "kategorie": "obst_gemuese",
            "laden": "edeka",
            "erledigt": True,
            "erledigt_am": "2026-12-18T09:00:00.000Z",
            "hinzugefuegt_am": "2026-12-17T18:00:00.000Z",
        }
    ],
}

STOCK_PAYLOAD: dict[str, Any] = {
    "bestand": [
        {
            "id": STOCK_ID_1,
            "lebensmittel_id": FOOD_ID_1,
            "name": "Milch",
            "kategorie": "kuehlung",
            "menge": 1,
            "einheit": "l",
            "mindestmenge": 2,
            "ort": "kueche",
            "ort_name": "Küche",
            "haltbar_bis": "2026-12-18",
            "tage_bis": 0,
            "zustand": "knapp",
            "braucht_nachschub": True,
            "steht_auf_der_liste": True,
            "notiz": None,
            "geaendert_am": "2026-12-18T07:00:00.000Z",
        },
        {
            "id": STOCK_ID_2,
            "lebensmittel_id": FOOD_ID_2,
            "name": "Joghurt",
            "kategorie": "kuehlung",
            "menge": 2,
            "einheit": "Becher",
            "mindestmenge": 1,
            "ort": "kueche",
            "ort_name": "Küche",
            "haltbar_bis": "2026-12-23",
            "tage_bis": 5,
            "zustand": "gut",
            "braucht_nachschub": False,
            "steht_auf_der_liste": False,
            "notiz": "Natur",
            "geaendert_am": "2026-12-18T07:00:00.000Z",
        },
    ],
    "nachschub_anzahl": 1,
}

MEAL_PLAN_PAYLOAD: dict[str, Any] = {
    "von": "2026-12-18",
    "bis": "2026-12-24",
    "eintraege": [
        {
            "id": MEAL_ENTRY_ID_1,
            "datum": "2026-12-18",
            "position": 0,
            "rezept_id": RECIPE_ID_1,
            "freitext": None,
            "name": "Spaghetti Bolognese",
            "hat_bild": True,
            "bild_url": f"/api/v1/rezepte/{RECIPE_ID_1}/bild",
        },
        {
            "id": MEAL_ENTRY_ID_2,
            "datum": "2026-12-19",
            "position": 0,
            "rezept_id": None,
            "freitext": "Reste essen",
            "name": "Reste essen",
            "hat_bild": False,
            "bild_url": None,
        },
    ],
    "bedarf": [
        {
            "lebensmittel_id": FOOD_ID_1,
            "name": "Parmesan",
            "menge": 100,
            "einheit": "g",
            "vorhanden": 0,
            "zustand": "fehlt",
            "steht_auf_der_liste": False,
            "rezepte": ["Spaghetti Bolognese"],
        }
    ],
    "fehlt_anzahl": 1,
}

RECIPES_PAYLOAD: dict[str, Any] = {
    "rezepte": [
        {
            "id": RECIPE_ID_1,
            "name": "Spaghetti Bolognese",
            "beschreibung": "Klassiker mit Tomaten",
            "portionen": 4,
            "dauer_minuten": 35,
            "quelle": "Omas Kochbuch",
            "hat_bild": True,
            "bild_url": f"/api/v1/rezepte/{RECIPE_ID_1}/bild",
            "zutaten_anzahl": 6,
            "zuletzt_geplant": "2026-12-18",
            "demnaechst_geplant": None,
            "kochbar": "fast",
            "fehlend_anzahl": 1,
            "geaendert_am": "2026-12-15T12:00:00.000Z",
        },
        {
            "id": RECIPE_ID_2,
            "name": "Linsensuppe",
            "beschreibung": "Wärmend im Winter",
            "portionen": 4,
            "dauer_minuten": 40,
            "quelle": None,
            "hat_bild": False,
            "bild_url": None,
            "zutaten_anzahl": 5,
            "zuletzt_geplant": None,
            "demnaechst_geplant": "2026-12-19",
            "kochbar": "alles_da",
            "fehlend_anzahl": 0,
            "geaendert_am": "2026-12-10T12:00:00.000Z",
        },
    ]
}

RECIPE_DETAIL_PAYLOAD: dict[str, Any] = {
    "rezept": {
        "id": RECIPE_ID_1,
        "name": "Spaghetti Bolognese",
        "beschreibung": "Klassiker mit Tomaten",
        "portionen": 4,
        "dauer_minuten": 35,
        "anleitung": "1. Zwiebeln anbraten.\n2. Soße köcheln.",
        "quelle": "Omas Kochbuch",
        "hat_bild": True,
        "bild_url": f"/api/v1/rezepte/{RECIPE_ID_1}/bild",
        "zuletzt_geplant": "2026-12-18",
        "demnaechst_geplant": None,
        "einkaufsstand": "fehlt",
        "angelegt_am": "2026-12-01T10:00:00.000Z",
        "geaendert_am": "2026-12-15T12:00:00.000Z",
        "zutaten": [
            {
                "id": "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee",
                "lebensmittel_id": FOOD_ID_1,
                "name": "Parmesan",
                "menge": 100,
                "einheit": "g",
                "status": "fehlt",
            }
        ],
    }
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable loading custom integrations in all tests."""


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Create a standard Styr MockConfigEntry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Styr (Familie Beispiel)",
        unique_id=INSTANCE_ID,
        data={
            CONF_URL: BASE_URL,
            CONF_API_KEY: API_KEY,
        },
    )


@pytest.fixture
def disable_sse() -> Generator[None]:
    """Prevent background SSE task from starting during non-SSE tests."""
    with patch("custom_components.styr.coordinator.StyrCoordinator.async_start_sse"):
        yield


def mock_standard_endpoints(
    aioclient_mock: AiohttpClientMocker,
    *,
    base_url: str = BASE_URL,
    info: dict[str, Any] = INFO_PAYLOAD,
    today: dict[str, Any] = TODAY_PAYLOAD,
    shopping_list: dict[str, Any] = LIST_PAYLOAD,
    stock: dict[str, Any] = STOCK_PAYLOAD,
    meal_plan: dict[str, Any] = MEAL_PLAN_PAYLOAD,
    recipes: dict[str, Any] = RECIPES_PAYLOAD,
    recipe_detail: dict[str, Any] = RECIPE_DETAIL_PAYLOAD,
) -> None:
    """Register standard Styr GET endpoints on aioclient_mock."""
    aioclient_mock.get(f"{base_url}/api/v1/info", json=info)
    aioclient_mock.get(f"{base_url}/api/v1/heute", json=today)
    aioclient_mock.get(f"{base_url}/api/v1/liste", json=shopping_list)
    aioclient_mock.get(f"{base_url}/api/v1/vorrat", json=stock)
    aioclient_mock.get(f"{base_url}/api/v1/essensplan", json=meal_plan)
    aioclient_mock.get(f"{base_url}/api/v1/rezepte", json=recipes)
    aioclient_mock.get(
        f"{base_url}/api/v1/rezepte/{RECIPE_ID_1}",
        json=recipe_detail,
    )
    aioclient_mock.get(
        f"{base_url}/api/v1/rezepte/{RECIPE_ID_1}/bild",
        content=SAMPLE_PNG,
        headers={"Content-Type": "image/png", "ETag": '"img-1"'},
    )
