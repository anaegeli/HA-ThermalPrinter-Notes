"""Private per-user storage for Thermal Printer Notes."""

from __future__ import annotations

import asyncio
from copy import deepcopy
from typing import Any
from uuid import uuid4

from homeassistant.core import HomeAssistant
from homeassistant.helpers import storage
from homeassistant.util import dt as dt_util

from .const import (
    ALIGNMENTS,
    HISTORY_STORAGE_KEY,
    MAX_HISTORY_LIMIT,
    MAX_MARKDOWN_LENGTH,
    MAX_TITLE_LENGTH,
    PREFERENCES_STORAGE_KEY,
    SIZES,
    STORAGE_KEY,
    STORAGE_VERSION,
)

EMPTY_DRAFT: dict[str, str] = {
    "title": "",
    "markdown": "",
    "alignment": "left",
    "size": "normal",
    "updated_at": "",
}


class ValidationError(ValueError):
    """Raised when draft or history input is invalid."""


class UserPreferencesStore:
    """Store integration-wide preferences for authenticated users."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store = storage.Store[dict[str, Any]](
            hass, STORAGE_VERSION, PREFERENCES_STORAGE_KEY, private=True
        )
        self._data: dict[str, Any] = {"users": {}}
        self._lock = asyncio.Lock()
        self._loaded = False

    async def async_load(self) -> None:
        """Load preferences exactly once."""
        async with self._lock:
            if self._loaded:
                return
            loaded = await self._store.async_load()
            if isinstance(loaded, dict) and isinstance(loaded.get("users"), dict):
                self._data = loaded
            self._loaded = True

    async def async_get_last_printer(self, user_id: str) -> str:
        """Return the authenticated user's last selected printer device."""
        await self.async_load()
        async with self._lock:
            value = self._data.get("users", {}).get(user_id, {}).get(
                "last_printer_device_id", ""
            )
            return str(value or "")

    async def async_set_last_printer(self, user_id: str, device_id: str) -> None:
        """Persist the authenticated user's last selected printer device."""
        await self.async_load()
        async with self._lock:
            users = self._data.setdefault("users", {})
            user = users.setdefault(user_id, {})
            if user.get("last_printer_device_id") == device_id:
                return
            user["last_printer_device_id"] = device_id
            await self._store.async_save(self._data)


def validate_document(document: dict[str, Any]) -> dict[str, str]:
    """Validate and normalize a user document."""
    title = str(document.get("title", ""))
    markdown = str(document.get("markdown", ""))
    alignment = str(document.get("alignment", "left"))
    size = str(document.get("size", "normal"))

    if len(title) > MAX_TITLE_LENGTH:
        raise ValidationError(f"Title exceeds {MAX_TITLE_LENGTH} characters")
    print_source = f"# {title.strip()}\n{markdown}" if title.strip() else markdown
    if len(print_source.encode("utf-8")) > MAX_MARKDOWN_LENGTH:
        raise ValidationError(
            f"Printable Markdown exceeds {MAX_MARKDOWN_LENGTH} UTF-8 bytes"
        )
    if alignment not in ALIGNMENTS:
        raise ValidationError("Invalid alignment")
    if size not in SIZES:
        raise ValidationError("Invalid size")

    return {
        "title": title,
        "markdown": markdown,
        "alignment": alignment,
        "size": size,
    }


class _UserStore:
    """Load private storage once and serialize access to it."""

    def __init__(
        self, hass: HomeAssistant, storage_key: str, *, serialize_in_event_loop: bool = True
    ) -> None:
        self._store = storage.Store[dict[str, Any]](
            hass, STORAGE_VERSION, storage_key, private=True, atomic_writes=True,
            serialize_in_event_loop=serialize_in_event_loop,
        )
        self._data: dict[str, Any] = {"users": {}}
        self._lock = asyncio.Lock()
        self._loaded = False

    async def async_load(self) -> None:
        """Load storage exactly once."""
        async with self._lock:
            if self._loaded:
                return
            loaded = await self._store.async_load()
            if isinstance(loaded, dict) and isinstance(loaded.get("users"), dict):
                self._data = loaded
            self._loaded = True


class UserDraftStore(_UserStore):
    """Store private drafts in the selected printer's storage."""

    async def async_get_draft(self, user_id: str) -> dict[str, str]:
        """Return a copy of the authenticated user's draft."""
        await self.async_load()
        async with self._lock:
            draft = self._data["users"].get(user_id, {}).get("draft", {})
            return deepcopy({**EMPTY_DRAFT, **draft})

    async def async_save_draft(
        self, user_id: str, document: dict[str, Any]
    ) -> dict[str, str]:
        """Persist a draft for exactly one authenticated user."""
        normalized = validate_document(document)
        normalized["updated_at"] = dt_util.utcnow().isoformat()
        await self.async_load()
        async with self._lock:
            self._data["users"].setdefault(user_id, {})["draft"] = normalized
            await self._store.async_save(self._data)
            return deepcopy(normalized)


class UserHistoryStore(_UserStore):
    """Store one private history per authenticated user across all printers."""

    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__(hass, HISTORY_STORAGE_KEY, serialize_in_event_loop=False)

    async def async_import_legacy(
        self, hass: HomeAssistant, entry_ids: list[str]
    ) -> None:
        """Merge the old histories once, leaving the printer stores intact."""
        await self.async_load()
        async with self._lock:
            if self._data.get("legacy_imported"):
                return

            histories: dict[str, dict[str, dict[str, Any]]] = {}
            legacy_keys = [STORAGE_KEY, *(f"{STORAGE_KEY}.{entry_id}" for entry_id in entry_ids)]
            for key in legacy_keys:
                source = storage.Store[dict[str, Any]](
                    hass, STORAGE_VERSION, key, private=True
                )
                data = await source.async_load()
                if not isinstance(data, dict):
                    continue
                for user_id, user in data.get("users", {}).items():
                    for item in user.get("history", []):
                        histories.setdefault(user_id, {}).setdefault(item["id"], item)

            migrated = {
                "legacy_imported": True,
                "users": {
                    user_id: sorted(
                        items.values(),
                        key=lambda item: item.get("created_at", ""),
                        reverse=True,
                    )[:MAX_HISTORY_LIMIT]
                    for user_id, items in histories.items()
                },
            }
            await self._store.async_save(migrated)
            self._data = migrated

    async def _async_save_history(
        self, user_id: str, history: list[dict[str, Any]]
    ) -> None:
        """Commit a replacement list while holding the storage lock."""
        data = {**self._data, "users": {**self._data["users"], user_id: history}}
        await self._store.async_save(data)
        self._data = data

    async def async_add_history(
        self,
        user_id: str,
        document: dict[str, Any],
        status: str = "pending",
    ) -> dict[str, Any]:
        """Add a private history snapshot for a save or print operation."""
        normalized = validate_document(document)
        entry: dict[str, Any] = {
            "id": uuid4().hex,
            "created_at": dt_util.utcnow().isoformat(),
            "status": status,
            "error": "",
            **normalized,
        }
        await self.async_load()
        async with self._lock:
            history = self._data["users"].get(user_id, [])
            await self._async_save_history(
                user_id, [entry, *history[: MAX_HISTORY_LIMIT - 1]]
            )
            return deepcopy(entry)

    async def async_update_history_status(
        self, user_id: str, history_id: str, status: str, error: str = ""
    ) -> None:
        """Update the result of one of the user's own print submissions."""
        await self.async_load()
        async with self._lock:
            history = self._data["users"].get(user_id, []).copy()
            for index, item in enumerate(history):
                if item.get("id") == history_id:
                    history[index] = {**item, "status": status, "error": str(error)[:500]}
                    await self._async_save_history(user_id, history)
                    return

    async def async_list_history(self, user_id: str) -> list[dict[str, Any]]:
        """List summaries for the authenticated user only."""
        await self.async_load()
        async with self._lock:
            result: list[dict[str, Any]] = []
            for item in self._data["users"].get(user_id, []):
                markdown = str(item.get("markdown", ""))
                result.append(
                    {
                        "id": item.get("id", ""),
                        "created_at": item.get("created_at", ""),
                        "status": item.get("status", ""),
                        "error": item.get("error", ""),
                        "title": item.get("title", ""),
                        "alignment": item.get("alignment", "left"),
                        "size": item.get("size", "normal"),
                        "preview": markdown.replace("\n", " ")[:120],
                        "length": len(markdown),
                    }
                )
            return result

    async def async_get_history(
        self, user_id: str, history_id: str
    ) -> dict[str, Any] | None:
        """Return one full history entry belonging to the user."""
        await self.async_load()
        async with self._lock:
            for item in self._data["users"].get(user_id, []):
                if item.get("id") == history_id:
                    return deepcopy(item)
            return None

    async def async_delete_history(self, user_id: str, history_id: str) -> bool:
        """Delete one history entry belonging to the user."""
        await self.async_load()
        async with self._lock:
            history = self._data["users"].get(user_id, []).copy()
            for index, item in enumerate(history):
                if item.get("id") == history_id:
                    del history[index]
                    await self._async_save_history(user_id, history)
                    return True
            return False

    async def async_clear_history(self, user_id: str) -> None:
        """Clear only the authenticated user's history."""
        await self.async_load()
        async with self._lock:
            await self._async_save_history(user_id, [])
