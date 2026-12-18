"""Assist intent handler and built-in sentences for Styr."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.helpers import intent

from .const import DOMAIN, INTENT_WHATS_FOR_DINNER
from .coordinator import StyrConfigEntry

_LOGGER = logging.getLogger(__name__)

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


def _build_todays_meal_speech(hass: HomeAssistant, language: str) -> str:
    """Build a localized spoken answer describing today's planned meals."""
    german = language.lower().startswith("de")

    loaded_entries: list[StyrConfigEntry] = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED and entry.runtime_data.data is not None
    ]
    if not loaded_entries:
        return (
            "Styr ist derzeit nicht verbunden."
            if german
            else "Styr is currently not connected."
        )

    meals: list[str] = []
    missing: list[str] = []
    for entry in loaded_entries:
        today = entry.runtime_data.data.today
        meals.extend(meal.name for meal in today.essen_heute)
        missing.extend(item.name for item in today.fehlt_fuer_heute)

    if not meals:
        return (
            "Für heute ist in Styr kein Essen geplant."
            if german
            else "There is no meal planned for today in Styr."
        )

    meal_text = _format_list(meals, german=german)
    if german:
        speech = f"Heute gibt es {meal_text}."
        if missing:
            missing_text = _format_list(missing, german=True)
            speech += f" Es fehlen noch {missing_text}."
        return speech

    speech = f"Today's meal is {meal_text}."
    if missing:
        missing_text = _format_list(missing, german=False)
        speech += f" Missing ingredients: {missing_text}."
    return speech


async def async_setup_intents(hass: HomeAssistant) -> None:
    """Register Styr Assist intent handlers."""
    intent.async_register(hass, StyrWhatsForDinnerIntentHandler())


class StyrWhatsForDinnerIntentHandler(intent.IntentHandler):
    """Handle 'What's for dinner today?' Assist intent."""

    intent_type = INTENT_WHATS_FOR_DINNER
    description = "Answers what meal is planned for today in Styr"

    async def async_handle(self, intent_obj: intent.Intent) -> intent.IntentResponse:
        """Return today's planned meal and missing ingredients."""
        response = intent_obj.create_response()
        speech = _build_todays_meal_speech(intent_obj.hass, intent_obj.language)
        response.async_set_speech(speech)
        return response


def async_register_assist_sentences(hass: HomeAssistant) -> CALLBACK_TYPE | None:
    """Register German and English sentence triggers with Home Assistant's conversation agent."""
    try:
        from homeassistant.components.conversation.agent_manager import (  # noqa: PLC0415
            get_agent_manager,
        )
    except ImportError:
        _LOGGER.debug("Conversation component not available; skipping Assist triggers")
        return None

    async def _handle_trigger(
        conversation_input: Any,
        _recognize_result: Any,
    ) -> str:
        language = getattr(conversation_input, "language", None) or hass.config.language or "en"
        return _build_todays_meal_speech(hass, str(language))

    manager = get_agent_manager(hass)
    return manager.register_trigger(ALL_ASSIST_SENTENCES, _handle_trigger)
