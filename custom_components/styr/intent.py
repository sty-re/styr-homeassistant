"""Assist intent handler and built-in sentences for Styr."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Any

import probatio as vol

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import intent

from .const import DOMAIN, INTENT_WHATS_FOR_DINNER
from .coordinator import StyrConfigEntry

ASSIST_SENTENCES_DE: tuple[str, ...] = (
    "was (gibt es|gibts|gibt's) heute [abend|mittags] zu essen",
    "was (essen|kochen) wir heute [abend|mittags]",
    "was steht heute auf dem essensplan",
    "was ist heute [zum essen] geplant",
    "welches gericht gibt es heute",
)

ASSIST_SENTENCES_EN: tuple[str, ...] = (
    "what('s| is) for (dinner|lunch) today",
    "what are we (eating|having|cooking) [for dinner] today",
    "what('s| is) on the meal plan today",
    "what meal is planned [for] today",
)

ALL_ASSIST_SENTENCES: list[str] = [*ASSIST_SENTENCES_DE, *ASSIST_SENTENCES_EN]


def _format_list(items: list[str], *, german: bool) -> str:
    """Format a natural-language list of names."""
    if len(items) == 1:
        return items[0]
    conjunction = " und " if german else " and "
    return f"{', '.join(items[:-1])}{conjunction}{items[-1]}"


QUESTIONS = {
    "list": ("was steht auf (der|meiner) einkaufsliste", "what is on (the|my) shopping list"),
    "restock": ("was müssen wir nachkaufen", "what do we need to restock"),
    "expiry": ("was läuft (bald|demnächst) ab", "what expires soon"),
    "expired": ("was ist [schon] abgelaufen", "what has expired"),
    "tomorrow": ("was (essen|kochen) wir morgen", "what is for dinner tomorrow"),
    "missing": ("was fehlt [uns] für das essen heute", "what is missing for dinner today"),
    "cookable": ("was können wir [jetzt] kochen", "what can we cook [now]"),
    "timers": ("wie viele kochtimer laufen [gerade]", "how many cooking timers are running"),
}


def _answer(hass: HomeAssistant, language: str, topic: str, household: str | None = None) -> str:
    """Answer for one unambiguous household using its last successful snapshot."""
    de = language.lower().startswith("de")
    entries: list[StyrConfigEntry] = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        return "Styr ist derzeit nicht verbunden." if de else "Styr is currently not connected."
    if household:
        name = household.strip().casefold()
        entries = [
            e
            for e in entries
            if name
            in {e.title.casefold(), (e.runtime_data.data.info.haushalt_name or "").casefold()}
        ]
    if len(entries) != 1:
        return (
            "Nenne einen eindeutigen Haushalt, etwa im Ferienhaus."
            if de
            else "Name one household, for example at Holiday Home."
        )
    c = entries[0].runtime_data
    if not c.last_update_success:
        return "Styr hat gerade keine aktuellen Daten." if de else "Styr has no current data."
    today = c.data.today
    denied = (
        "Dafür fehlt die Freigabe für Essensplan und Rezepte in Styr."
        if de
        else "Allow access to the meal plan and recipes in Styr first."
    )

    def short(names: list[str]) -> str:
        shown = names[:5]
        if len(names) > 5:
            shown.append(f"{len(names) - 5} weitere" if de else f"{len(names) - 5} more")
        return _format_list(shown, german=de)

    if topic == "timers":
        n = today.count("timer")
        if de:
            return "Ein Kochtimer läuft." if n == 1 else f"Es laufen {n} Kochtimer."
        return "One cooking timer is running." if n == 1 else f"{n} cooking timers are running."
    if topic in ("today", "tomorrow", "cookable") and not c.allows("essen"):
        return denied
    if topic == "today":
        if not today.essen_heute:
            return (
                "Für heute ist in Styr kein Essen geplant."
                if de
                else "There is no meal planned for today in Styr."
            )
        meals = short([meal.name for meal in today.essen_heute])
        speech = f"Heute gibt es {meals}." if de else f"Today's meal is {meals}."
        if today.fehlt_fuer_heute:
            missing = short([item.name for item in today.fehlt_fuer_heute])
            if de:
                verb = "fehlt" if len(today.fehlt_fuer_heute) == 1 else "fehlen"
                speech += f" Es {verb} noch {missing}."
            else:
                speech += f" We still need {missing}."
        return speech
    if topic == "tomorrow":
        if not today.woche:
            return "Die Vorschau fehlt." if de else "The preview is unavailable."
        tomorrow = today.woche[0].essen
        if not tomorrow:
            return (
                "Für morgen ist kein Essen geplant."
                if de
                else "There is no meal planned for tomorrow."
            )
        return (
            f"Morgen gibt es {short(tomorrow)}."
            if de
            else f"Tomorrow we are having {short(tomorrow)}."
        )
    if topic == "cookable":
        names = [r.name for r in c.data.recipes if r.kochbar == "alles_da"]
        if not names:
            return (
                "Styr findet gerade kein Rezept, für das sicher alles da ist."
                if de
                else "Styr could not confirm all ingredients for any recipe."
            )
        return f"Du kannst {short(names)} kochen." if de else f"You can cook {short(names)}."
    if topic == "list":
        count = today.liste_offen_anzahl
        if c.allows("liste"):
            names = [item.name for item in c.data.shopping_list.offen]
            count = len(names)
            if names:
                return (
                    f"Auf der Einkaufsliste steht {short(names)}."
                    if de and count == 1
                    else (
                        f"Auf der Einkaufsliste stehen {short(names)}."
                        if de
                        else f"Your shopping list includes {short(names)}."
                    )
                )
        if count == 1:
            return (
                "Auf der Einkaufsliste steht ein Eintrag."
                if de
                else "There is one item on your shopping list."
            )
        if de:
            return (
                f"Auf der Einkaufsliste stehen {count} Einträge."
                if count
                else "Die Einkaufsliste ist leer."
            )
        return (
            f"There are {count} items on your shopping list."
            if count
            else "Your shopping list is empty."
        )
    if topic == "restock":
        count = today.vorrat_nachschub_anzahl
        names = today.vorrat_nachschub if c.allows("vorrat") else []
        if not count:
            return (
                "Wir müssen gerade nichts nachkaufen."
                if de
                else "Nothing needs restocking right now."
            )
        items = (
            short(names)
            if names
            else (
                ("einen Artikel" if de else "one item")
                if count == 1
                else (f"{count} Artikel" if de else f"{count} items")
            )
        )
        return f"Wir müssen {items} nachkaufen." if de else f"We need to restock {items}."
    if topic == "missing":
        count = today.count("fehlt_heute")
        names = [i.name for i in today.fehlt_fuer_heute] if c.allows("essen") else []
        if not count:
            return (
                "Styr meldet für heute keine fehlenden Zutaten."
                if de
                else "Styr reports no missing ingredients for today."
            )
        if de:
            items = short(names) if names else ("eine Zutat" if count == 1 else f"{count} Zutaten")
            verb = "fehlt" if count == 1 else "fehlen"
            return f"Für heute {verb} noch {items}."
        items = (
            short(names) if names else ("one ingredient" if count == 1 else f"{count} ingredients")
        )
        return f"We still need {items} for today."
    past = topic == "expired"
    count = (
        today.count("abgelaufen") if past else today.ablaufend_anzahl - today.count("abgelaufen")
    )
    names = (
        [i.name for i in today.ablaufend if (i.tage_bis < 0) == past] if c.allows("vorrat") else []
    )
    if not count:
        if past:
            return (
                "Es gibt keine Einträge mit überschrittenem Datum."
                if de
                else "There are no items past their date."
            )
        return "Im Vorrat läuft gerade nichts ab." if de else "Nothing expires soon."
    if de:
        items = short(names) if names else ("Ein Artikel" if count == 1 else f"{count} Artikel")
        if past:
            return (
                f"Bei {short(names)} ist das Datum überschritten."
                if names
                else (
                    "Bei einem Artikel ist das Datum überschritten."
                    if count == 1
                    else f"Bei {count} Artikeln ist das Datum überschritten."
                )
            )
        verb = "läuft" if count == 1 else "laufen"
        return f"{items} {verb} bald ab."
    items = short(names) if names else ("One item" if count == 1 else f"{count} items")
    if past:
        return f"{items} has expired." if count == 1 else f"{items} have expired."
    return f"{items} expires soon." if count == 1 else f"{items} expire soon."


async def async_setup_intents(hass: HomeAssistant) -> None:
    """Register Styr Assist intent handlers."""
    intent.async_register(hass, StyrWhatsForDinnerIntentHandler())
    intent.async_register(hass, StyrStatusIntentHandler())


class StyrWhatsForDinnerIntentHandler(intent.IntentHandler):
    """Handle today's meal and optional household name."""

    intent_type = INTENT_WHATS_FOR_DINNER
    description = "Answer what is planned for dinner"

    @property
    def slot_schema(self) -> dict[vol.Marker, object]:
        return {vol.Optional("household"): intent.non_empty_string}

    async def async_handle(self, intent_obj: intent.Intent) -> intent.IntentResponse:
        slots = self.async_validate_slots(intent_obj.slots)
        household = slots["household"]["value"] if "household" in slots else None
        topic = slots["topic"]["value"] if "topic" in slots else "today"
        response = intent_obj.create_response()
        response.async_set_speech(_answer(intent_obj.hass, intent_obj.language, topic, household))
        response.response_type = intent.IntentResponseType.QUERY_ANSWER
        return response


class StyrStatusIntentHandler(StyrWhatsForDinnerIntentHandler):
    """Handle shopping, food, meals and timers."""

    intent_type = "StyrStatus"
    description = "Check shopping, stock, meal planning or timers in Styr"

    @property
    def slot_schema(self) -> dict[vol.Marker, object]:
        return {**super().slot_schema, vol.Required("topic"): vol.In(QUESTIONS)}


@callback
def async_register_assist_sentences(hass: HomeAssistant) -> CALLBACK_TYPE | None:
    """Teach both languages to the built-in conversation agent."""
    if "conversation" not in hass.config.components:
        return None
    from homeassistant.components.conversation import get_agent_manager  # noqa: PLC0415

    def handler(topic: str) -> Callable[[Any, Any], Coroutine[Any, Any, str]]:
        async def answer(user_input: Any, result: Any) -> str:
            household = result.entities.get("household")
            return _answer(
                hass, user_input.language, topic, str(household.value) if household else None
            )

        return answer

    manager = get_agent_manager(hass)
    unregister = [
        manager.register_trigger(
            [sentence + " [im {household}|at {household}]" for sentence in sentences],
            handler(topic),
        )
        for topic, sentences in {"today": ALL_ASSIST_SENTENCES, **QUESTIONS}.items()
    ]

    @callback
    def unsubscribe() -> None:
        for remove in unregister:
            remove()

    return unsubscribe
