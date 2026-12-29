"""Unit tests for the async Styr API client and SSE parser."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import aiohttp
import pytest
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.styr.api import (
    StyrApiClient,
    StyrAuthError,
    StyrBadRequestError,
    StyrConflictError,
    StyrConnectionError,
    StyrNotFoundError,
    StyrRedirectError,
    StyrScopeError,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .conftest import (
    API_KEY,
    BASE_URL,
    BOOKING_ID_1,
    FOOD_ID_1,
    INFO_PAYLOAD,
    ITEM_ID_1,
    LIST_PAYLOAD,
    MEAL_ENTRY_ID_1,
    MEAL_PLAN_PAYLOAD,
    RECIPE_DETAIL_PAYLOAD,
    RECIPE_ID_1,
    RECIPES_PAYLOAD,
    SAMPLE_PNG,
    STOCK_ID_1,
    STOCK_PAYLOAD,
    TODAY_PAYLOAD,
)


def _client(hass: HomeAssistant) -> StyrApiClient:
    return StyrApiClient(f"{BASE_URL}/", API_KEY, async_get_clientsession(hass))


async def test_info_and_today(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Test GET /api/v1/info and GET /api/v1/heute."""
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", json=INFO_PAYLOAD)
    aioclient_mock.get(f"{BASE_URL}/api/v1/heute", json=TODAY_PAYLOAD)
    aioclient_mock.get(f"{BASE_URL}/api/v1/heute?tage=5", json=TODAY_PAYLOAD)

    client = _client(hass)
    assert client.base_url == BASE_URL

    info = await client.async_get_info()
    assert info.version == "0.1.0"
    assert info.haushalt_name == "Familie Beispiel"
    assert info.funktionen.open_food_facts is True

    today = await client.async_get_today()
    assert today.heute == "2026-12-18"
    assert today.essen_heute[0].name == "Spaghetti Bolognese"
    assert today.kochen[0].rezept_id == RECIPE_ID_1
    assert today.to_dict()["heute"] == "2026-12-18"

    today_window = await client.async_get_today(expiring_days=5)
    assert today_window.ablaufend[0].ort_name == "Küche"


async def test_shopping_list_endpoints(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Test all /api/v1/liste endpoints."""
    aioclient_mock.get(f"{BASE_URL}/api/v1/liste", json=LIST_PAYLOAD)
    aioclient_mock.get(f"{BASE_URL}/api/v1/liste?laden=aldi", json=LIST_PAYLOAD)
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/liste",
        status=201,
        json={"posten": LIST_PAYLOAD["offen"][0], "schon_drauf": False},
    )
    aioclient_mock.patch(
        f"{BASE_URL}/api/v1/liste/{ITEM_ID_1}",
        json={"posten": LIST_PAYLOAD["offen"][0]},
    )
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/liste/{ITEM_ID_1}/umschalten",
        json={"posten": LIST_PAYLOAD["erledigt"][0]},
    )
    aioclient_mock.delete(
        f"{BASE_URL}/api/v1/liste/{ITEM_ID_1}",
        json={"geloescht": True, "id": ITEM_ID_1},
    )
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/liste/aufraeumen",
        json={"geloescht": 3},
    )

    client = _client(hass)
    lst = await client.async_get_shopping_list()
    assert len(lst.offen) == 2
    assert len(lst.erledigt) == 1

    lst_aldi = await client.async_get_shopping_list(store="aldi")
    assert len(lst_aldi.offen) == 2

    added_text = await client.async_add_shopping_item(
        text="2 l Milch", note="Bio", allow_duplicate=False
    )
    assert added_text.schon_drauf is False
    assert added_text.to_dict()["posten"]["id"] == ITEM_ID_1

    added_struct = await client.async_add_shopping_item(
        name="Milch", amount=2.0, unit="l"
    )
    assert added_struct.posten.name == "Milch"

    updated = await client.async_update_shopping_item(
        ITEM_ID_1,
        name="Hafermilch",
        amount=1.0,
        unit="l",
        amount_text="1 l",
        note=None,
        completed=False,
    )
    assert updated.id == ITEM_ID_1

    toggled = await client.async_toggle_shopping_item(ITEM_ID_1, completed=True)
    assert toggled.erledigt is True

    deleted_id = await client.async_delete_shopping_item(ITEM_ID_1)
    assert deleted_id == ITEM_ID_1

    cleared = await client.async_clear_completed_items()
    assert cleared == 3


async def test_stock_meal_plan_and_recipes_endpoints(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Test /api/v1/vorrat, /api/v1/essensplan, and /api/v1/rezepte endpoints."""
    aioclient_mock.get(f"{BASE_URL}/api/v1/vorrat", json=STOCK_PAYLOAD)
    aioclient_mock.get(f"{BASE_URL}/api/v1/vorrat?nachschub=1", json=STOCK_PAYLOAD)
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
    aioclient_mock.get(
        f"{BASE_URL}/api/v1/essensplan?von=2026-12-18&bis=2026-12-24",
        json=MEAL_PLAN_PAYLOAD,
    )
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/essensplan",
        status=201,
        json={"eintrag": MEAL_PLAN_PAYLOAD["eintraege"][0]},
    )
    aioclient_mock.patch(
        f"{BASE_URL}/api/v1/essensplan/{MEAL_ENTRY_ID_1}",
        json={"eintrag": {**MEAL_PLAN_PAYLOAD["eintraege"][0], "datum": "2026-12-20"}},
    )
    aioclient_mock.delete(
        f"{BASE_URL}/api/v1/essensplan/{MEAL_ENTRY_ID_1}",
        json={"geloescht": True, "id": MEAL_ENTRY_ID_1},
    )
    aioclient_mock.post(
        f"{BASE_URL}/api/v1/essensplan/auf-die-liste",
        json={"eingetragen": 4},
    )
    aioclient_mock.get(f"{BASE_URL}/api/v1/rezepte", json=RECIPES_PAYLOAD)
    aioclient_mock.get(
        f"{BASE_URL}/api/v1/rezepte/{RECIPE_ID_1}", json=RECIPE_DETAIL_PAYLOAD
    )

    client = _client(hass)
    stock = await client.async_get_stock(restock_only=True)
    assert stock.nachschub_anzahl == 1
    assert stock.to_dict()["nachschub_anzahl"] == 1

    booked = await client.async_book_stock(
        amount=1,
        action="entnehmen",
        stock_id=STOCK_ID_1,
        food_id=FOOD_ID_1,
        name="Milch",
        unit="l",
        location="kueche",
        best_before="2026-12-25",
        idempotency_key="k1",
    )
    assert booked.buchung_id == BOOKING_ID_1
    assert booked.to_dict()["nachher"] == 1.0

    undone = await client.async_undo_booking(BOOKING_ID_1)
    assert undone.zurueckgenommen is True
    assert undone.to_dict()["buchung_id"] == BOOKING_ID_1

    plan = await client.async_get_meal_plan(
        start_date="2026-12-18", end_date="2026-12-24"
    )
    assert plan.fehlt_anzahl == 1
    assert plan.to_dict()["von"] == "2026-12-18"

    planned = await client.async_plan_meal(
        meal_date="2026-12-18", recipe_id=RECIPE_ID_1, free_text="Ignored"
    )
    assert planned.id == MEAL_ENTRY_ID_1

    moved = await client.async_update_meal_plan_entry(
        MEAL_ENTRY_ID_1,
        meal_date="2026-12-20",
        recipe_id=RECIPE_ID_1,
        free_text=None,
    )
    assert moved.datum == "2026-12-20"

    deleted = await client.async_delete_meal_plan_entry(MEAL_ENTRY_ID_1)
    assert deleted == MEAL_ENTRY_ID_1

    added_range = await client.async_add_missing_to_list(
        start_date="2026-12-18", end_date="2026-12-24"
    )
    assert added_range == 4

    added_recipe = await client.async_add_missing_to_list(recipe_id=RECIPE_ID_1)
    assert added_recipe == 4

    recipes = await client.async_get_recipes()
    assert len(recipes) == 2
    assert recipes[0].to_dict()["id"] == RECIPE_ID_1

    detail = await client.async_get_recipe(RECIPE_ID_1)
    assert detail.anleitung is not None
    assert detail.to_dict()["zutaten"][0]["name"] == "Parmesan"


async def test_recipe_image_endpoint(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Test GET /api/v1/rezepte/{id}/bild with 200, 304, 404, and network errors."""
    url = f"{BASE_URL}/api/v1/rezepte/{RECIPE_ID_1}/bild"
    client = _client(hass)

    aioclient_mock.get(
        url,
        content=SAMPLE_PNG,
        headers={"Content-Type": "image/png", "ETag": '"img-1"'},
    )
    res = await client.async_get_recipe_image(RECIPE_ID_1)
    assert res is not None
    assert res.data == SAMPLE_PNG
    assert res.etag == '"img-1"'
    assert res.not_modified is False

    aioclient_mock.clear_requests()
    aioclient_mock.get(url, status=304, headers={"ETag": '"img-1"'})
    res304 = await client.async_get_recipe_image(RECIPE_ID_1, etag='"img-1"')
    assert res304 is not None
    assert res304.not_modified is True

    aioclient_mock.clear_requests()
    aioclient_mock.get(url, status=404, json={"fehler": "Kein Bild."})
    assert await client.async_get_recipe_image(RECIPE_ID_1) is None

    aioclient_mock.clear_requests()
    aioclient_mock.get(url, exc=aiohttp.ClientError("boom"))
    with pytest.raises(StyrConnectionError):
        await client.async_get_recipe_image(RECIPE_ID_1)


@pytest.mark.parametrize(
    ("status", "body", "exc_cls"),
    [
        (400, {"fehler": "Ungültig"}, StyrBadRequestError),
        (401, {"fehler": "Ungültiger Schlüssel"}, StyrAuthError),
        (403, {"fehler": "Bereich fehlt"}, StyrScopeError),
        (404, {"fehler": "Nicht gefunden"}, StyrNotFoundError),
        (409, {"ergebnis": "leer", "fehler": "Nichts da"}, StyrConflictError),
        (300, {"fehler": "Woanders"}, StyrRedirectError),
        (399, {"fehler": "Woanders"}, StyrRedirectError),
        (500, {"fehler": "Serverfehler"}, StyrConnectionError),
    ],
)
async def test_error_mapping(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    status: int,
    body: dict[str, Any],
    exc_cls: type[Exception],
) -> None:
    """Test HTTP error responses map to typed exceptions."""
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", status=status, json=body)
    client = _client(hass)
    with pytest.raises(exc_cls) as err:
        await client.async_get_info()
    if exc_cls is StyrConflictError:
        assert isinstance(err.value, StyrConflictError)
        assert err.value.result == "leer"


async def test_connection_and_malformed_json_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Test network errors, non-JSON errors, and malformed JSON payloads."""
    client = _client(hass)

    aioclient_mock.get(f"{BASE_URL}/api/v1/info", exc=aiohttp.ClientError("offline"))
    with pytest.raises(StyrConnectionError):
        await client.async_get_info()

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", status=502, text="Bad Gateway")
    with pytest.raises(StyrConnectionError):
        await client.async_get_info()

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", text="not-json")
    with pytest.raises(StyrConnectionError):
        await client.async_get_info()

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", json=["not", "an", "object"])
    with pytest.raises(StyrConnectionError):
        await client.async_get_info()

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE_URL}/api/v1/info", json={"version": "0.1.0"})
    with pytest.raises(StyrConnectionError):
        await client.async_get_info()

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE_URL}/api/v1/heute", json={"heute": "2026-12-18"})
    with pytest.raises(StyrConnectionError):
        await client.async_get_today()


async def test_sse_stream_parsing(hass: HomeAssistant) -> None:
    """Test SSE parser handles comments, retry, valid events, malformed JSON, and errors."""
    raw_lines = [
        b"retry: 3000\n",
        b": verbunden\n",
        b"\n",
        b"event: liste\n",
        b"data: {}\n",
        b"\n",
        b"event: station_scan\n",
        b'data: {"station":"Kueche","lebensmittel_id":"1","name":"Milch","aktion":"entnehmen","menge":1,"einheit":"l"}\n',
        b"\n",
        b"event: broken\n",
        b"data: not-json\n",
        b"\n",
        b": herzschlag\n",
        b"\n",
    ]

    class _FakeContent:
        def __aiter__(self) -> AsyncIterator[bytes]:
            async def _gen() -> AsyncIterator[bytes]:
                for line in raw_lines:
                    yield line

            return _gen()

    class _FakeResponse:
        status = 200
        content = _FakeContent()

        async def __aenter__(self) -> _FakeResponse:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

    class _FakeSession:
        def get(self, *_args: Any, **_kwargs: Any) -> _FakeResponse:
            return _FakeResponse()

    connected_called = False

    def _on_connected() -> None:
        nonlocal connected_called
        connected_called = True

    client = StyrApiClient(BASE_URL, API_KEY, _FakeSession())  # type: ignore[arg-type]
    events = [
        ev async for ev in client.async_stream_events(on_connected=_on_connected)
    ]

    assert connected_called is True
    assert len(events) == 3
    assert events[0].event_type == "liste"
    assert events[0].data == {}
    assert events[1].event_type == "station_scan"
    assert events[1].data["name"] == "Milch"
    assert events[2].event_type == "broken"
    assert events[2].data == {}


async def test_sse_stream_connection_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Test SSE stream raises StyrConnectionError on network drop."""
    aioclient_mock.get(
        f"{BASE_URL}/api/v1/ereignisse", exc=aiohttp.ClientError("reset")
    )
    client = _client(hass)
    with pytest.raises(StyrConnectionError):
        async for _ in client.async_stream_events():
            pass
