"""Access, data freshness and privacy from Styr to HA."""

from __future__ import annotations

import aiohttp
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.styr.const import DOMAIN, EVENT_STYR, SSE_EVENT_STATION_SCAN
from custom_components.styr.intent import _answer, async_setup_intents
from homeassistant.components.conversation import async_converse
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import intent
from homeassistant.setup import async_setup_component

from .conftest import (
    BASE_URL,
    INFO_PAYLOAD,
    MEAL_PLAN_PAYLOAD,
    TODAY_PAYLOAD,
    mock_standard_endpoints,
)

pytestmark = pytest.mark.usefixtures("disable_sse")
PREFIX = "styr_familie_beispiel_"
COUNTS = {
    "heute": "2026-12-18",
    "liste_offen_anzahl": 4,
    "vorrat_nachschub_anzahl": 3,
    "vorrat_eingang_anzahl": 2,
    "ablaufend_anzahl": 6,
    "zahlen": {
        "abgelaufen": 2,
        "ablauf_heute": 1,
        "essen_heute": 1,
        "fehlt_heute": 3,
        "bald_dran": 2,
        "kochen": 1,
        "timer": 4,
    },
}


async def test_overview_never_reads_or_writes_other_areas(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, mock_config_entry: MockConfigEntry
) -> None:
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock, info={**INFO_PAYLOAD, "freigaben": {}}, today=COUNTS)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert {c[1].path for c in aioclient_mock.mock_calls} == {"/api/v1/info", "/api/v1/heute"}
    shopping = hass.states.get(f"sensor.{PREFIX}shopping_list_items")
    assert shopping.state == "4"
    assert "items" not in shopping.attributes
    assert hass.states.get(f"binary_sensor.{PREFIX}expires_today").state == "on"
    assert hass.states.get(f"todo.{PREFIX}shopping_list").state == STATE_UNAVAILABLE
    assert hass.states.get(f"sensor.{PREFIX}recipes").state == STATE_UNAVAILABLE
    result = await hass.services.async_call(
        DOMAIN, "get_today", {}, blocking=True, return_response=True
    )
    assert result == COUNTS
    assert "Freigabe" in _answer(hass, "de", "today")
    with pytest.raises(HomeAssistantError, match="permission"):
        await hass.services.async_call(DOMAIN, "add_item", {"text": "Milk"}, blocking=True)
    assert not any(c[0] == "POST" for c in aioclient_mock.mock_calls)


async def test_partial_outage_cannot_report_stale_meals(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, mock_config_entry: MockConfigEntry
) -> None:
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    aioclient_mock.clear_requests()
    for path in ("info", "heute", "vorrat"):
        aioclient_mock.get(f"{BASE_URL}/api/v1/{path}", exc=aiohttp.ClientError("offline"))
    await mock_config_entry.runtime_data.async_refresh()
    assert "Spaghetti" not in _answer(hass, "de", "today")
    assert hass.states.get(f"sensor.{PREFIX}shopping_list_items").state == STATE_UNAVAILABLE


async def test_event_details_default_off(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, mock_config_entry: MockConfigEntry
) -> None:
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    events = []
    hass.bus.async_listen(EVENT_STYR, events.append)
    mock_config_entry.runtime_data._dispatch_structured_event(
        SSE_EVENT_STATION_SCAN, {"aktion": "einraeumen", "name": "Milch", "station": "privat"}
    )
    await hass.async_block_till_done()
    assert events[0].data["aktion"] == "einraeumen"
    assert "station" not in events[0].data
    assert "name" not in hass.states.get(f"event.{PREFIX}station_scan").attributes


async def test_long_meal_titles_keep_valid_state(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, mock_config_entry: MockConfigEntry
) -> None:
    mock_config_entry.add_to_hass(hass)
    meal = {**TODAY_PAYLOAD["essen_heute"][0], "name": "a" * 160}
    mock_standard_endpoints(aioclient_mock, today={**TODAY_PAYLOAD, "essen_heute": [meal, meal]})
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(f"sensor.{PREFIX}today_s_meal")
    assert state is not None
    assert len(state.state) == 255
    assert state.state.endswith("…")
    assert len(state.attributes["meals"]) == 2


@pytest.mark.parametrize(
    ("question", "lang", "expected"),
    [
        ("Was steht auf der Einkaufsliste?", "de", "Milch und Brot"),
        ("Was müssen wir nachkaufen?", "de", "Milch"),
        ("Was läuft bald ab?", "de", "Milch"),
        ("Was ist schon abgelaufen?", "de", "keine Einträge"),
        ("Was essen wir morgen?", "de", "Linsensuppe"),
        ("Was fehlt für das Essen heute?", "de", "Parmesan"),
        ("Was können wir jetzt kochen?", "de", "Linsensuppe"),
        ("Wie viele Kochtimer laufen?", "de", "Ein Kochtimer"),
        ("What is on my shopping list?", "en", "Milch and Brot"),
        ("What do we need to restock?", "en", "Milch"),
        ("What expires soon?", "en", "Milch"),
        ("What has expired?", "en", "no items"),
        ("What is for dinner tomorrow?", "en", "Linsensuppe"),
        ("What is missing for dinner today?", "en", "Parmesan"),
        ("What can we cook now?", "en", "Linsensuppe"),
        ("How many cooking timers are running?", "en", "One cooking timer"),
    ],
)
async def test_conversation(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    question: str,
    lang: str,
    expected: str,
) -> None:
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    response = await async_converse(hass, question, None, Context(), language=lang)
    assert expected in response.response.speech["plain"]["speech"]
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)


async def test_read_only_then_revoke(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, mock_config_entry: MockConfigEntry
) -> None:
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(
        aioclient_mock,
        info={**INFO_PAYLOAD, "freigaben": {"liste": True, "essen": True}},
        today={**TODAY_PAYLOAD, **COUNTS},
    )
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    todo = f"todo.{PREFIX}shopping_list"
    calendar = f"calendar.{PREFIX}meal_plan"
    for entity in (todo, calendar):
        assert hass.states.get(entity).attributes["supported_features"] == 0
    assert "Milch" in str(hass.states.get(f"sensor.{PREFIX}shopping_list_items").attributes)
    aioclient_mock.clear_requests()
    mock_standard_endpoints(
        aioclient_mock,
        info={
            **INFO_PAYLOAD,
            "freigaben": {
                "liste": True,
                "liste_aendern": True,
                "essen": True,
                "essen_aendern": True,
            },
        },
        today={**TODAY_PAYLOAD, **COUNTS},
    )
    await mock_config_entry.runtime_data.async_refresh()
    for entity in (todo, calendar):
        assert hass.states.get(entity).attributes["supported_features"] != 0
    aioclient_mock.clear_requests()
    mock_standard_endpoints(aioclient_mock, info={**INFO_PAYLOAD, "freigaben": {}}, today=COUNTS)
    await mock_config_entry.runtime_data.async_refresh()
    assert hass.states.get(todo).state == STATE_UNAVAILABLE
    assert "Milch" not in str(hass.states.get(f"sensor.{PREFIX}shopping_list_items").attributes)
    assert hass.states.get(calendar).state == STATE_UNAVAILABLE
    assert hass.states.get(f"sensor.{PREFIX}today_s_meal").state == STATE_UNAVAILABLE
    assert hass.states.get(f"sensor.{PREFIX}active_cooking_timers").state == "4"


async def test_assist_distinguishes_households(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, mock_config_entry: MockConfigEntry
) -> None:
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    await async_setup_intents(hass)
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    other = MockConfigEntry(
        domain=DOMAIN,
        title="Ferienhaus",
        unique_id="other",
        data={"url": "http://other.test", "api_key": "test"},
    )
    other.add_to_hass(hass)
    mock_standard_endpoints(
        aioclient_mock,
        base_url="http://other.test",
        info={
            **INFO_PAYLOAD,
            "instanz_id": "other",
            "haushalt_name": "Ferienhaus",
            "freigaben": {},
        },
        today=COUNTS,
    )
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert "eindeutigen" in _answer(hass, "de", "today")
    result = await async_converse(
        hass, "Was steht auf der Einkaufsliste im Ferienhaus?", None, Context(), language="de"
    )
    assert "4 Einträge" in result.response.speech["plain"]["speech"]
    answer = await intent.async_handle(
        hass,
        DOMAIN,
        "StyrStatus",
        {"topic": {"value": "timers"}, "household": {"value": "Ferienhaus"}},
        language="en",
    )
    assert "4 cooking timers" in answer.speech["plain"]["speech"]


@pytest.mark.parametrize("bad", [{"timer": 1}, {**COUNTS["zahlen"], "timer": -1}])
async def test_incomplete_overview_cannot_signal_all_clear(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    bad: dict[str, int],
) -> None:
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(
        aioclient_mock, info={**INFO_PAYLOAD, "freigaben": {}}, today={**COUNTS, "zahlen": bad}
    )
    assert not await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert not hass.states.async_all("sensor")


async def test_partial_amount_on_list_remains_missing(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, mock_config_entry: MockConfigEntry
) -> None:
    mock_config_entry.add_to_hass(hass)
    ingredient = {**MEAL_PLAN_PAYLOAD["bedarf"][0], "steht_auf_der_liste": True, "fehlt_noch": True}
    mock_standard_endpoints(aioclient_mock, meal_plan={**MEAL_PLAN_PAYLOAD, "bedarf": [ingredient]})
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    state = hass.states.get(f"sensor.{PREFIX}missing_meal_plan_ingredients")
    assert state.attributes["items"] == [ingredient["name"]]


async def test_service_omits_people_from_cooking(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, mock_config_entry: MockConfigEntry
) -> None:
    mock_config_entry.add_to_hass(hass)
    mock_standard_endpoints(aioclient_mock)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    result = await hass.services.async_call(
        DOMAIN, "get_today", {}, blocking=True, return_response=True
    )
    assert result["kochen"][0]["titel"]
    assert "namen" not in result["kochen"][0]


@pytest.mark.parametrize(
    ("n", "expected_de", "expected_en"),
    [
        (
            0,
            ("leer", "nichts nachkaufen", "keine fehlenden Zutaten", "nichts ab", "keine Einträge"),
            ("empty", "Nothing needs", "no missing", "Nothing expires", "no items"),
        ),
        (
            1,
            ("ein Eintrag", "einen Artikel", "eine Zutat", "Ein Artikel", "einem Artikel"),
            ("one item", "one item", "one ingredient", "One item", "One item"),
        ),
        (
            2,
            ("2 Einträge", "2 Artikel", "2 Zutaten", "2 Artikel", "2 Artikeln"),
            ("2 items", "2 items", "2 ingredients", "2 items", "2 items"),
        ),
    ],
)
async def test_assist_answers_with_counts_only(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    n: int,
    expected_de: tuple[str, ...],
    expected_en: tuple[str, ...],
) -> None:
    """Differentiate the forecast from expired items, without requiring names."""
    mock_config_entry.add_to_hass(hass)
    today = {
        **COUNTS,
        "liste_offen_anzahl": n,
        "vorrat_nachschub_anzahl": n,
        "ablaufend_anzahl": 2 * n,
        "zahlen": {**COUNTS["zahlen"], "abgelaufen": n, "ablauf_heute": n, "fehlt_heute": n},
    }
    mock_standard_endpoints(aioclient_mock, info={**INFO_PAYLOAD, "freigaben": {}}, today=today)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    for topic, de, en in zip(
        ("list", "restock", "missing", "expiry", "expired"), expected_de, expected_en, strict=True
    ):
        assert de in _answer(hass, "de", topic)
        assert en in _answer(hass, "en", topic)
