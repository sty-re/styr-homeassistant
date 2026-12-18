"""Tests for Styr services, diagnostics, Assist intent/sentences, and brand assets."""

from __future__ import annotations

from pathlib import Path
import struct

from hassil import Intents, recognize
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
import yaml

from custom_components.styr.const import (
    ATTR_ACTION,
    ATTR_AMOUNT,
    ATTR_BOOKING_ID,
    ATTR_DATE,
    ATTR_ENTRY_ID,
    ATTR_FREE_TEXT,
    ATTR_NAME,
    ATTR_RECIPE_ID,
    ATTR_RESTOCK_ONLY,
    ATTR_TEXT,
    DOMAIN,
    INTENT_WHATS_FOR_DINNER,
    SERVICE_ADD_ITEM,
    SERVICE_ADD_MISSING_TO_LIST,
    SERVICE_BOOK_STOCK,
    SERVICE_GET_MEAL_PLAN,
    SERVICE_GET_RECIPES,
    SERVICE_GET_STOCK,
    SERVICE_GET_TODAY,
    SERVICE_PLAN_MEAL,
    SERVICE_UNDO_BOOKING,
)
from custom_components.styr.diagnostics import async_get_config_entry_diagnostics
from custom_components.styr.intent import (
    ASSIST_SENTENCES_DE,
    ASSIST_SENTENCES_EN,
    async_setup_intents,
)
from homeassistant.components.diagnostics import REDACTED
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import intent
from homeassistant.loader import async_get_custom_components

from .conftest import (
    API_KEY,
    BASE_URL,
    BOOKING_ID_1,
    FOOD_ID_1,
    INFO_PAYLOAD,
    ITEM_ID_1,
    LIST_PAYLOAD,
    MEAL_PLAN_PAYLOAD,
    RECIPE_ID_1,
    STOCK_ID_1,
    STOCK_PAYLOAD,
    TODAY_PAYLOAD,
    mock_standard_endpoints,
)


async def test_all_services_and_responses(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test all 9 Styr actions including response data."""
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    # add_item
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/liste",
        status=201,
        json={"posten": LIST_PAYLOAD["offen"][0], "schon_drauf": False},
    )
    add_res = await hass.services.async_call(
        DOMAIN,
        SERVICE_ADD_ITEM,
        {ATTR_TEXT: "2 l Milch von ALDI"},
        blocking=True,
        return_response=True,
    )
    assert add_res["posten"]["id"] == ITEM_ID_1

    # book_stock
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/vorrat/buchen",
        json={
            "ergebnis": "gebucht",
            "buchung_id": BOOKING_ID_1,
            "vorrat_id": STOCK_ID_1,
            "lebensmittel_id": FOOD_ID_1,
            "menge_gebucht": -1,
            "vorher": 2,
            "nachher": 1,
            "einheit": "l",
            "doppelt": False,
        },
    )
    book_res = await hass.services.async_call(
        DOMAIN,
        SERVICE_BOOK_STOCK,
        {ATTR_NAME: "Milch", ATTR_ACTION: "entnehmen", ATTR_AMOUNT: 1},
        blocking=True,
        return_response=True,
    )
    assert book_res["buchung_id"] == BOOKING_ID_1

    # undo_booking
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/vorrat/rueckgaengig",
        json={
            "zurueckgenommen": True,
            "buchung_id": BOOKING_ID_1,
            "vorrat_id": STOCK_ID_1,
            "lebensmittel_id": FOOD_ID_1,
            "menge": -1,
            "einheit": "l",
        },
    )
    undo_res = await hass.services.async_call(
        DOMAIN,
        SERVICE_UNDO_BOOKING,
        {ATTR_BOOKING_ID: BOOKING_ID_1},
        blocking=True,
        return_response=True,
    )
    assert undo_res["zurueckgenommen"] is True

    # plan_meal
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/essensplan",
        status=201,
        json={"eintrag": MEAL_PLAN_PAYLOAD["eintraege"][1]},
    )
    plan_res = await hass.services.async_call(
        DOMAIN,
        SERVICE_PLAN_MEAL,
        {ATTR_DATE: "2026-12-19", ATTR_FREE_TEXT: "Reste essen"},
        blocking=True,
        return_response=True,
    )
    assert plan_res["eintrag"]["name"] == "Reste essen"

    # add_missing_to_list
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/essensplan/auf-die-liste",
        json={"eingetragen": 3},
    )
    missing_res = await hass.services.async_call(
        DOMAIN,
        SERVICE_ADD_MISSING_TO_LIST,
        {ATTR_RECIPE_ID: RECIPE_ID_1},
        blocking=True,
        return_response=True,
    )
    assert missing_res == {"eingetragen": 3}

    # get_stock
    aioclient_mock.get(f"{BASE_URL}/api/v1/vorrat?nachschub=1", json=STOCK_PAYLOAD)
    stock_res = await hass.services.async_call(
        DOMAIN,
        SERVICE_GET_STOCK,
        {ATTR_RESTOCK_ONLY: True},
        blocking=True,
        return_response=True,
    )
    assert stock_res["nachschub_anzahl"] == 1

    # get_meal_plan
    meal_plan_res = await hass.services.async_call(
        DOMAIN,
        SERVICE_GET_MEAL_PLAN,
        {ATTR_ENTRY_ID: mock_config_entry.entry_id},
        blocking=True,
        return_response=True,
    )
    assert meal_plan_res["fehlt_anzahl"] == 1

    # get_recipes (list + detail)
    recipes_res = await hass.services.async_call(
        DOMAIN,
        SERVICE_GET_RECIPES,
        {},
        blocking=True,
        return_response=True,
    )
    assert len(recipes_res["rezepte"]) == 2

    recipe_detail_res = await hass.services.async_call(
        DOMAIN,
        SERVICE_GET_RECIPES,
        {ATTR_RECIPE_ID: RECIPE_ID_1},
        blocking=True,
        return_response=True,
    )
    assert recipe_detail_res["rezept"]["id"] == RECIPE_ID_1

    # get_today
    today_res = await hass.services.async_call(
        DOMAIN,
        SERVICE_GET_TODAY,
        {},
        blocking=True,
        return_response=True,
    )
    assert today_res["heute"] == "2026-12-18"


async def test_service_validation_and_multi_entry_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test service validation errors and entry resolution edge cases."""
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, SERVICE_ADD_ITEM, {}, blocking=True)

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, SERVICE_BOOK_STOCK, {ATTR_AMOUNT: 0, ATTR_NAME: "Milch"}, blocking=True
        )

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, SERVICE_BOOK_STOCK, {ATTR_AMOUNT: 1}, blocking=True
        )

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, SERVICE_PLAN_MEAL, {ATTR_DATE: "2026-12-20"}, blocking=True
        )

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_GET_TODAY,
            {ATTR_ENTRY_ID: "nonexistent"},
            blocking=True,
            return_response=True,
        )

    # API error raises HomeAssistantError across services
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE_URL}/api/v1/heute", status=500, json={"fehler": "kaputt"})
    aioclient_mock.get(f"{BASE_URL}/api/v1/vorrat", status=500, json={"fehler": "kaputt"})
    aioclient_mock.get(f"{BASE_URL}/api/v1/essensplan", status=500, json={"fehler": "kaputt"})
    aioclient_mock.get(f"{BASE_URL}/api/v1/rezepte", status=500, json={"fehler": "kaputt"})
    aioclient_mock.post(f"{BASE_URL}/api/v1/liste", status=500, json={"fehler": "kaputt"})
    aioclient_mock.post(f"{BASE_URL}/api/v1/vorrat/buchen", status=500, json={"fehler": "kaputt"})
    aioclient_mock.post(f"{BASE_URL}/api/v1/vorrat/rueckgaengig", status=500, json={"fehler": "kaputt"})
    aioclient_mock.post(f"{BASE_URL}/api/v1/essensplan", status=500, json={"fehler": "kaputt"})
    aioclient_mock.post(f"{BASE_URL}/api/v1/essensplan/auf-die-liste", status=500, json={"fehler": "kaputt"})

    for svc, payload, ret in (
        (SERVICE_GET_TODAY, {}, True),
        (SERVICE_GET_STOCK, {}, True),
        (SERVICE_GET_MEAL_PLAN, {}, True),
        (SERVICE_GET_RECIPES, {}, True),
        (SERVICE_ADD_ITEM, {ATTR_TEXT: "Milch"}, False),
        (SERVICE_BOOK_STOCK, {ATTR_NAME: "Milch", ATTR_AMOUNT: 1}, False),
        (SERVICE_UNDO_BOOKING, {}, False),
        (SERVICE_PLAN_MEAL, {ATTR_DATE: "2026-12-20", ATTR_FREE_TEXT: "Test"}, False),
        (SERVICE_ADD_MISSING_TO_LIST, {}, False),
    ):
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                DOMAIN, svc, payload, blocking=True, return_response=ret
            )

    # Two loaded entries require entry_id
    second_url = "http://styr2.local:3000"
    second_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Styr 2",
        unique_id="00000000-0000-4000-8000-000000000002",
        data={CONF_URL: second_url, CONF_API_KEY: API_KEY},
    )
    second_entry.add_to_hass(hass)
    mock_standard_endpoints(
        aioclient_mock,
        base_url=second_url,
        info={**INFO_PAYLOAD, "instanz_id": "00000000-0000-4000-8000-000000000002"},
    )
    await hass.config_entries.async_setup(second_entry.entry_id)
    await hass.async_block_till_done()

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, SERVICE_GET_TODAY, {}, blocking=True, return_response=True
        )


async def test_diagnostics_redacts_secrets_and_personal_data(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test diagnostics redacts API key and household name while keeping stats."""
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    diag = await async_get_config_entry_diagnostics(hass, mock_config_entry)
    assert diag["entry"]["data"][CONF_API_KEY] == REDACTED
    assert diag["instance"]["haushalt_name"] == REDACTED
    assert diag["instance"]["version"] == "0.1.0"
    assert diag["summary"]["shopping_list_open_count"] == 2
    assert diag["summary"]["recipe_count"] == 2
    assert API_KEY not in str(diag)
    assert "Familie Beispiel" not in str(diag)


async def test_assist_intent_german_and_english(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    disable_sse: None,
) -> None:
    """Test StyrWhatsForDinner intent in German and English across all states."""
    await async_setup_intents(hass)

    # Before any entry is loaded
    resp_unloaded = await intent.async_handle(
        hass, DOMAIN, INTENT_WHATS_FOR_DINNER, {}, language="de"
    )
    assert "nicht verbunden" in resp_unloaded.speech["plain"]["speech"]

    resp_unloaded_en = await intent.async_handle(
        hass, DOMAIN, INTENT_WHATS_FOR_DINNER, {}, language="en"
    )
    assert "not connected" in resp_unloaded_en.speech["plain"]["speech"]

    # With a planned meal and missing ingredient
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    resp_de = await intent.async_handle(
        hass, DOMAIN, INTENT_WHATS_FOR_DINNER, {}, language="de"
    )
    speech_de = resp_de.speech["plain"]["speech"]
    assert "Spaghetti Bolognese" in speech_de
    assert "Parmesan" in speech_de

    resp_en = await intent.async_handle(
        hass, DOMAIN, INTENT_WHATS_FOR_DINNER, {}, language="en"
    )
    speech_en = resp_en.speech["plain"]["speech"]
    assert "Spaghetti Bolognese" in speech_en
    assert "Parmesan" in speech_en

    # With multiple meals planned
    aioclient_mock.clear_requests()
    mock_standard_endpoints(
        aioclient_mock,
        today={
            **TODAY_PAYLOAD,
            "essen_heute": [
                TODAY_PAYLOAD["essen_heute"][0],
                {
                    "id": "12345678-1234-4123-8123-123456789012",
                    "name": "Salat",
                    "rezept_id": None,
                    "bild_url": None,
                },
            ],
            "fehlt_fuer_heute": [],
        },
    )
    await mock_config_entry.runtime_data.async_refresh()
    resp_multi_de = await intent.async_handle(
        hass, DOMAIN, INTENT_WHATS_FOR_DINNER, {}, language="de"
    )
    assert "Spaghetti Bolognese und Salat" in resp_multi_de.speech["plain"]["speech"]
    resp_multi_en = await intent.async_handle(
        hass, DOMAIN, INTENT_WHATS_FOR_DINNER, {}, language="en"
    )
    assert "Spaghetti Bolognese and Salat" in resp_multi_en.speech["plain"]["speech"]

    # With no meal planned
    aioclient_mock.clear_requests()
    mock_standard_endpoints(
        aioclient_mock,
        today={**TODAY_PAYLOAD, "essen_heute": [], "fehlt_fuer_heute": []},
    )
    await mock_config_entry.runtime_data.async_refresh()
    resp_empty_de = await intent.async_handle(
        hass, DOMAIN, INTENT_WHATS_FOR_DINNER, {}, language="de"
    )
    assert "kein Essen geplant" in resp_empty_de.speech["plain"]["speech"]

    resp_empty_en = await intent.async_handle(
        hass, DOMAIN, INTENT_WHATS_FOR_DINNER, {}, language="en"
    )
    assert "no meal planned" in resp_empty_en.speech["plain"]["speech"]


def test_assist_sentences_parse_and_recognize() -> None:
    """Verify German and English HassIL sentences parse and match natural phrases."""
    base = Path("custom_components/styr/sentences")
    de_yaml = yaml.safe_load((base / "de/styr.yaml").read_text(encoding="utf-8"))
    en_yaml = yaml.safe_load((base / "en/styr.yaml").read_text(encoding="utf-8"))

    de_intents = Intents.from_dict(de_yaml)
    en_intents = Intents.from_dict(en_yaml)

    for phrase in (
        "Was gibt es heute zu essen?",
        "Was gibt's heute abend zu essen?",
        "Was kochen wir heute?",
        "Was steht heute auf dem Essensplan?",
        "Welches Gericht gibt es heute?",
    ):
        result = recognize(phrase, de_intents)
        assert result is not None, f"DE phrase failed to match: {phrase}"
        assert result.intent.name == INTENT_WHATS_FOR_DINNER

    for phrase in (
        "What's for dinner today?",
        "What is for dinner today?",
        "What's for lunch today?",
        "What are we cooking today?",
        "What's on the meal plan today?",
    ):
        result = recognize(phrase, en_intents)
        assert result is not None, f"EN phrase failed to match: {phrase}"
        assert result.intent.name == INTENT_WHATS_FOR_DINNER

    # Also verify inline trigger sentence definitions match HassIL
    trigger_intents = Intents.from_dict(
        {
            "language": "en",
            "intents": {
                INTENT_WHATS_FOR_DINNER: {
                    "data": [{"sentences": [*ASSIST_SENTENCES_DE, *ASSIST_SENTENCES_EN]}]
                }
            },
        }
    )
    assert recognize("Was gibt es heute zu essen?", trigger_intents) is not None
    assert recognize("What's for dinner today?", trigger_intents) is not None


async def test_brand_assets_and_loader_detection(hass: HomeAssistant) -> None:
    """Verify HA 2026 local brand assets exist with valid PNG dimensions."""
    custom = await async_get_custom_components(hass)
    assert DOMAIN in custom
    assert custom[DOMAIN].has_branding is True

    brand_dir = Path("custom_components/styr/brand")
    icon_bytes = (brand_dir / "icon.png").read_bytes()
    icon2x_bytes = (brand_dir / "icon@2x.png").read_bytes()
    assert struct.unpack(">II", icon_bytes[16:24]) == (256, 256)
    assert struct.unpack(">II", icon2x_bytes[16:24]) == (512, 512)
