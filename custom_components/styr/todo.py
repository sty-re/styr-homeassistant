"""Todo platform for the Styr shopping list."""

from __future__ import annotations

import re

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import UNSET, StyrApiError, StyrNotFoundError, UnsetType
from .const import DOMAIN
from .coordinator import StyrConfigEntry, StyrCoordinator
from .entity import StyrEntity
from .models import StyrShoppingItem

PARALLEL_UPDATES = 1

_QUANTITY_PREFIX_RE = re.compile(
    r"^(?:\d[\d.,/]*|\d*[½¼¾⅓⅔⅛]|ein(?:e|en|s)?|zwei|drei|vier|f[uü]nf|"
    r"sechs|sieben|acht|neun|zehn|elf|zw[oö]lf|dutzend)(?:\b|[a-zA-ZäöüÄÖÜ])",
    re.IGNORECASE,
)

_DESC_SEP = " · "


def _format_description(item: StyrShoppingItem) -> str | None:
    """Format quantity text and note into the HA todo item description."""
    parts: list[str] = []
    if item.menge_text:
        parts.append(item.menge_text)
    if item.notiz:
        parts.append(item.notiz)
    return _DESC_SEP.join(parts) if parts else None


def _split_description(description: str) -> tuple[str | None, str | None]:
    """Split a description string into (amount_text, note)."""
    cleaned = description.strip()
    if not cleaned:
        return None, None
    if _DESC_SEP in cleaned:
        left, right = cleaned.split(_DESC_SEP, 1)
        left_s = left.strip()
        right_s = right.strip()
        if left_s and _QUANTITY_PREFIX_RE.match(left_s):
            return left_s, right_s or None
        return None, cleaned
    if _QUANTITY_PREFIX_RE.match(cleaned) and len(cleaned) <= 40:
        return cleaned, None
    return None, cleaned


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StyrConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Styr shopping list todo entity."""
    async_add_entities([StyrShoppingListEntity(entry.runtime_data)])


class StyrShoppingListEntity(StyrEntity, TodoListEntity):
    """Two-way Home Assistant to-do list backed by Styr's shopping list."""

    _attr_translation_key = "shopping_list"
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
        | TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM
    )

    def __init__(self, coordinator: StyrCoordinator) -> None:
        """Initialize the shopping list entity."""
        super().__init__(coordinator, "shopping_list")

    def _find_item(self, uid: str) -> StyrShoppingItem | None:
        """Find a Styr shopping item by its UUID."""
        shopping_list = self.coordinator.data.shopping_list
        for item in (*shopping_list.offen, *shopping_list.erledigt):
            if item.id == uid:
                return item
        return None

    @property
    def todo_items(self) -> list[TodoItem]:
        """Return open and completed shopping list items."""
        shopping_list = self.coordinator.data.shopping_list
        items: list[TodoItem] = [
            TodoItem(
                uid=posten.id,
                summary=posten.name,
                status=TodoItemStatus.NEEDS_ACTION,
                description=_format_description(posten),
            )
            for posten in shopping_list.offen
        ]
        items.extend(
            TodoItem(
                uid=posten.id,
                summary=posten.name,
                status=TodoItemStatus.COMPLETED,
                description=_format_description(posten),
            )
            for posten in shopping_list.erledigt
        )
        return items

    async def async_create_todo_item(self, item: TodoItem) -> None:
        """Add a new item to the Styr shopping list."""
        summary = (item.summary or "").strip()
        if not summary:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="invalid_input",
            )

        amount_text: str | None = None
        note: str | None = None
        if item.description:
            amount_text, note = _split_description(item.description)

        eingabe = f"{amount_text} {summary}" if amount_text else summary
        try:
            result = await self.coordinator.client.async_add_shopping_item(
                text=eingabe,
                note=note,
                allow_duplicate=True,
            )
            if item.status == TodoItemStatus.COMPLETED:
                await self.coordinator.client.async_toggle_shopping_item(
                    result.posten.id, completed=True
                )
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err

        await self.coordinator.async_refresh_shopping_list()

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Rename, edit quantity/note, or check/uncheck a shopping list item."""
        if not item.uid:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="item_not_found",
            )

        existing = self._find_item(item.uid)
        name_arg: str | UnsetType = UNSET
        amount_arg: float | None | UnsetType = UNSET
        unit_arg: str | None | UnsetType = UNSET
        amount_text_arg: str | UnsetType = UNSET
        note_arg: str | None | UnsetType = UNSET
        completed_arg: bool | UnsetType = UNSET

        if item.summary is not None:
            new_summary = item.summary.strip()
            if new_summary and (existing is None or new_summary != existing.name):
                name_arg = new_summary

        if item.status is not None:
            target_completed = item.status == TodoItemStatus.COMPLETED
            if existing is None or target_completed != existing.erledigt:
                completed_arg = target_completed

        existing_desc = _format_description(existing) if existing is not None else None
        if item.description != existing_desc:
            if not item.description or not item.description.strip():
                amount_arg = None
                unit_arg = None
                note_arg = None
            else:
                parsed_amount_text, parsed_note = _split_description(item.description)
                if parsed_amount_text is not None:
                    amount_text_arg = parsed_amount_text
                    note_arg = parsed_note
                else:
                    amount_arg = None
                    unit_arg = None
                    note_arg = parsed_note

        if (
            isinstance(name_arg, UnsetType)
            and isinstance(amount_arg, UnsetType)
            and isinstance(unit_arg, UnsetType)
            and isinstance(amount_text_arg, UnsetType)
            and isinstance(note_arg, UnsetType)
            and isinstance(completed_arg, UnsetType)
        ):
            return

        try:
            await self.coordinator.client.async_update_shopping_item(
                item.uid,
                name=name_arg,
                amount=amount_arg,
                unit=unit_arg,
                amount_text=amount_text_arg,
                note=note_arg,
                completed=completed_arg,
            )
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err

        await self.coordinator.async_refresh_shopping_list()

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Delete one or more items, using Styr's bulk clear when deleting all completed."""
        if not uids:
            return

        completed_ids = {
            posten.id for posten in self.coordinator.data.shopping_list.erledigt
        }
        try:
            if completed_ids and set(uids) == completed_ids:
                await self.coordinator.client.async_clear_completed_items()
            else:
                for uid in uids:
                    try:
                        await self.coordinator.client.async_delete_shopping_item(uid)
                    except StyrNotFoundError:
                        continue
        except StyrApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": err.message},
            ) from err

        await self.coordinator.async_refresh_shopping_list()
