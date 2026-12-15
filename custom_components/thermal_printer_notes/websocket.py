"""Authenticated WebSocket API for Thermal Printer Notes."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import (
    CONF_HISTORY_LIMIT,
    DOMAIN,
    MAX_HISTORY_LIMIT,
    MAX_MARKDOWN_LENGTH,
    entry_settings,
    preview_profile,
    printer_model,
    source_device_id,
)
from .devices import suggested_print_action
from .storage import (
    UserDraftStore,
    UserHistoryStore,
    UserPreferencesStore,
    ValidationError,
    validate_document,
)

_LOGGER = logging.getLogger(__name__)

WS_LIST_PRINTERS = f"{DOMAIN}/list_printers"
WS_SELECT_PRINTER = f"{DOMAIN}/select_printer"
WS_GET_STATE = f"{DOMAIN}/get_state"
WS_SAVE_DRAFT = f"{DOMAIN}/save_draft"
WS_SAVE_HISTORY = f"{DOMAIN}/save_history"
WS_PRINT = f"{DOMAIN}/print"
WS_HISTORY_GET = f"{DOMAIN}/history/get"
WS_HISTORY_DELETE = f"{DOMAIN}/history/delete"
WS_HISTORY_CLEAR = f"{DOMAIN}/history/clear"
WS_HISTORY_PRINT = f"{DOMAIN}/history/print"

DEVICE_SCHEMA = {vol.Optional("device_id", default=""): str}
DOCUMENT_SCHEMA = {
    **DEVICE_SCHEMA,
    vol.Optional("title", default=""): str,
    vol.Optional("markdown", default=""): str,
    vol.Optional("alignment", default="left"): str,
    vol.Optional("size", default="normal"): str,
}


class ApiError(RuntimeError):
    """Carry a stable error code that the card can translate locally."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _runtime(hass: HomeAssistant, msg: dict[str, Any]) -> dict[str, Any]:
    """Resolve the selected virtual printer device to its runtime."""
    root = hass.data.get(DOMAIN, {})
    entries = root.get("entries", {})
    device_id = str(msg.get("device_id", ""))
    if device_id:
        entry_id = root.get("devices", {}).get(device_id)
        runtime = entries.get(entry_id)
        if runtime is None:
            raise ApiError("printer_unavailable")
        return runtime
    if len(entries) == 1:
        return next(iter(entries.values()))
    if not entries:
        raise ApiError("not_configured")
    raise ApiError("printer_required")


def _user(connection: websocket_api.ActiveConnection) -> tuple[str, str]:
    """Get identity only from the authenticated Home Assistant connection."""
    user = connection.user
    if user is None:
        raise ApiError("user_unavailable")
    return user.id, user.name or "Home Assistant"


def _document_from_message(msg: dict[str, Any]) -> dict[str, str]:
    """Extract and validate document fields from a WebSocket message."""
    return validate_document(
        {
            "title": msg.get("title", ""),
            "markdown": msg.get("markdown", ""),
            "alignment": msg.get("alignment", "left"),
            "size": msg.get("size", "normal"),
        }
    )


def _action_parts(action: object) -> tuple[str, str]:
    """Split a validated domain.service action."""
    domain, service = str(action).split(".", 1)
    return domain, service


def _resolved_print_action(hass: HomeAssistant, entry: ConfigEntry) -> str:
    """Return an available configured or automatically discovered action."""
    configured = str(entry_settings(entry)["print_action"])
    automatic = suggested_print_action(hass, source_device_id(entry))
    mode_actions = []
    for action in (configured, automatic):
        if action and action.endswith("_print_markdown"):
            mode_actions.append(f"{action}_mode")
    for action in dict.fromkeys((*mode_actions, configured, automatic)):
        if not action or action.count(".") != 1:
            continue
        domain, service = _action_parts(action)
        if hass.services.has_service(domain, service):
            if action != configured:
                _LOGGER.warning(
                    "Configured print action %s is unavailable; using %s",
                    configured,
                    action,
                )
            return action
    raise ApiError("print_action_unavailable")


def _public_print_error(err: Exception) -> str:
    """Return a useful bounded error for the authenticated card user."""
    message = None
    if isinstance(err, HomeAssistantError) and err.translation_domain == "esphome":
        message = (err.translation_placeholders or {}).get("error")
    detail = " ".join((message or str(err)).split())[:400]
    return detail or "print_failed"


def _adapt_service_data(
    hass: HomeAssistant,
    domain: str,
    service: str,
    service_data: dict[str, Any],
) -> dict[str, Any]:
    """Adapt fields to the ESPHome action schema currently registered in HA."""
    registered = hass.services.async_services().get(domain, {}).get(service)
    schema = getattr(getattr(registered, "schema", None), "schema", None)
    if not isinstance(schema, dict):
        return service_data
    allowed = {
        str(getattr(marker, "schema", marker))
        for marker in schema
        if isinstance(getattr(marker, "schema", marker), str)
    }
    if not allowed:
        return service_data

    adapted = dict(service_data)
    if "markdown_content" not in allowed:
        for alias in ("text", "markdown"):
            if alias in allowed:
                adapted[alias] = adapted["markdown_content"]
                break
    dropped = sorted(set(adapted) - allowed)
    if dropped:
        _LOGGER.debug(
            "Omitting unsupported fields for %s.%s: %s",
            domain,
            service,
            ", ".join(dropped),
        )
    return {key: value for key, value in adapted.items() if key in allowed}


def _print_markdown(document: dict[str, Any]) -> str:
    """Build the printer Markdown while keeping the title optional."""
    title = str(document.get("title", "")).strip()
    markdown = str(document.get("markdown", ""))
    return f"# {title}\n{markdown}" if title else markdown


async def _submit_print(
    hass: HomeAssistant,
    entry: ConfigEntry,
    store: UserHistoryStore,
    user_id: str,
    user_name: str,
    document: dict[str, Any],
) -> dict[str, Any]:
    """Save history first, then submit one print to the configured action."""
    settings = entry_settings(entry)
    history = await store.async_add_history(user_id, document)
    service_data = {
        "markdown_content": _print_markdown(document),
        "print_user": user_name,
        "print_timestamp": dt_util.now().strftime("%d.%m.%Y %H:%M"),
        "alignment": document["alignment"],
        "size": document["size"],
        "copies": settings["copies"],
        "feed_lines": settings["feed_lines"],
        "reverse_print": settings["reverse_print"],
        "cut": settings["cut"],
        "cut_mode": settings["cut_mode"],
    }
    try:
        domain, service = _action_parts(_resolved_print_action(hass, entry))
        compatible_service_data = _adapt_service_data(
            hass, domain, service, service_data
        )
        await hass.services.async_call(
            domain,
            service,
            compatible_service_data,
            blocking=True,
            context=Context(user_id=user_id),
        )
    except Exception as err:
        await store.async_update_history_status(
            user_id, history["id"], "failed", _public_print_error(err)
        )
        raise
    await store.async_update_history_status(user_id, history["id"], "submitted")
    history["status"] = "submitted"
    return history


def _send_validation_error(
    connection: websocket_api.ActiveConnection, msg_id: int, err: Exception
) -> None:
    """Return a stable validation error without internal details."""
    connection.send_error(msg_id, "invalid_document", "invalid_document")


def _send_api_error(
    connection: websocket_api.ActiveConnection, msg_id: int, err: ApiError
) -> None:
    """Return a machine-readable error for translation by the card."""
    connection.send_error(msg_id, err.code, err.code)


def _printer_payload(runtime: dict[str, Any]) -> dict[str, Any]:
    """Return card-safe metadata for a configured printer."""
    entry: ConfigEntry = runtime["entry"]
    return {
        "device_id": runtime["device_id"],
        "name": entry.title,
        "model": printer_model(entry),
        **runtime["entities"].as_dict(),
    }


@websocket_api.websocket_command({vol.Required("type"): WS_LIST_PRINTERS})
@websocket_api.async_response
async def websocket_list_printers(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """List selectable integration-owned printer devices."""
    root = hass.data.get(DOMAIN, {})
    runtimes = root.get("entries", {}).values()
    printers = sorted(
        (_printer_payload(item) for item in runtimes),
        key=lambda item: item["name"].casefold(),
    )
    try:
        user_id, _ = _user(connection)
    except ApiError as err:
        _send_api_error(connection, msg["id"], err)
        return
    preferences: UserPreferencesStore | None = root.get("preferences")
    last_used = (
        await preferences.async_get_last_printer(user_id) if preferences else ""
    )
    available = {item["device_id"] for item in printers}
    connection.send_result(
        msg["id"],
        {
            "printers": printers,
            "last_used_device_id": last_used if last_used in available else "",
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): WS_SELECT_PRINTER, vol.Required("device_id"): str}
)
@websocket_api.async_response
async def websocket_select_printer(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Remember a valid printer separately for each authenticated user."""
    try:
        runtime = _runtime(hass, msg)
        user_id, _ = _user(connection)
        preferences: UserPreferencesStore = hass.data[DOMAIN]["preferences"]
        await preferences.async_set_last_printer(user_id, runtime["device_id"])
    except (ApiError, KeyError) as err:
        _send_api_error(
            connection,
            msg["id"],
            err if isinstance(err, ApiError) else ApiError("not_configured"),
        )
        return
    connection.send_result(msg["id"], {"device_id": runtime["device_id"]})


@websocket_api.websocket_command(
    {vol.Required("type"): WS_GET_STATE, **DEVICE_SCHEMA}
)
@websocket_api.async_response
async def websocket_get_state(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the user's draft for the selected printer and shared history."""
    try:
        runtime = _runtime(hass, msg)
        entry: ConfigEntry = runtime["entry"]
        drafts: UserDraftStore = runtime["drafts"]
        user_id, user_name = _user(connection)
    except ApiError as err:
        _send_api_error(connection, msg["id"], err)
        return
    history: UserHistoryStore = hass.data[DOMAIN]["history"]
    connection.send_result(
        msg["id"],
        {
            "user_name": user_name,
            "printer": _printer_payload(runtime),
            "draft": await drafts.async_get_draft(user_id),
            "history": await history.async_list_history(user_id),
            "settings": {**entry_settings(entry), CONF_HISTORY_LIMIT: MAX_HISTORY_LIMIT},
            "max_markdown_bytes": MAX_MARKDOWN_LENGTH,
            "preview_profile": preview_profile(entry),
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): WS_SAVE_DRAFT, **DOCUMENT_SCHEMA}
)
@websocket_api.async_response
async def websocket_save_draft(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Save a private per-printer draft."""
    try:
        store: UserDraftStore = _runtime(hass, msg)["drafts"]
        user_id, _ = _user(connection)
        saved = await store.async_save_draft(user_id, _document_from_message(msg))
    except ValidationError as err:
        _send_validation_error(connection, msg["id"], err)
        return
    except ApiError as err:
        _send_api_error(connection, msg["id"], err)
        return
    connection.send_result(msg["id"], {"draft": saved})


@websocket_api.websocket_command(
    {vol.Required("type"): WS_SAVE_HISTORY, **DOCUMENT_SCHEMA}
)
@websocket_api.async_response
async def websocket_save_history(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Save a private history snapshot without printing."""
    try:
        drafts: UserDraftStore = _runtime(hass, msg)["drafts"]
        store: UserHistoryStore = hass.data[DOMAIN]["history"]
        user_id, _ = _user(connection)
        document = _document_from_message(msg)
        saved = await drafts.async_save_draft(user_id, document)
        history = await store.async_add_history(user_id, document, status="saved")
    except ValidationError as err:
        _send_validation_error(connection, msg["id"], err)
        return
    except ApiError as err:
        _send_api_error(connection, msg["id"], err)
        return
    connection.send_result(msg["id"], {"draft": saved, "history": history})


@websocket_api.websocket_command({vol.Required("type"): WS_PRINT, **DOCUMENT_SCHEMA})
@websocket_api.async_response
async def websocket_print(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Save draft/history before submitting the print action."""
    try:
        runtime = _runtime(hass, msg)
        entry: ConfigEntry = runtime["entry"]
        drafts: UserDraftStore = runtime["drafts"]
        store: UserHistoryStore = hass.data[DOMAIN]["history"]
        user_id, user_name = _user(connection)
        document = _document_from_message(msg)
        await drafts.async_save_draft(user_id, document)
        history = await _submit_print(
            hass, entry, store, user_id, user_name, document
        )
    except ValidationError as err:
        _send_validation_error(connection, msg["id"], err)
        return
    except ApiError as err:
        _send_api_error(connection, msg["id"], err)
        return
    except Exception as err:
        _LOGGER.exception("Thermal printer action failed")
        connection.send_error(
            msg["id"],
            "print_failed",
            _public_print_error(err),
        )
        return
    connection.send_result(msg["id"], {"history": history})


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_HISTORY_GET,
        **DEVICE_SCHEMA,
        vol.Required("history_id"): str,
    }
)
@websocket_api.async_response
async def websocket_history_get(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return one own history item."""
    try:
        user_id, _ = _user(connection)
    except ApiError as err:
        _send_api_error(connection, msg["id"], err)
        return
    store: UserHistoryStore = hass.data[DOMAIN]["history"]
    item = await store.async_get_history(user_id, msg["history_id"])
    if item is None:
        connection.send_error(msg["id"], "not_found", "not_found")
        return
    connection.send_result(msg["id"], {"history": item})


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_HISTORY_DELETE,
        **DEVICE_SCHEMA,
        vol.Required("history_id"): str,
    }
)
@websocket_api.async_response
async def websocket_history_delete(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Delete one own history item."""
    try:
        user_id, _ = _user(connection)
    except ApiError as err:
        _send_api_error(connection, msg["id"], err)
        return
    store: UserHistoryStore = hass.data[DOMAIN]["history"]
    if not await store.async_delete_history(user_id, msg["history_id"]):
        connection.send_error(msg["id"], "not_found", "not_found")
        return
    connection.send_result(msg["id"], {"deleted": True})


@websocket_api.websocket_command(
    {vol.Required("type"): WS_HISTORY_CLEAR, **DEVICE_SCHEMA}
)
@websocket_api.async_response
async def websocket_history_clear(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Clear the current user's history across all printers."""
    try:
        user_id, _ = _user(connection)
    except ApiError as err:
        _send_api_error(connection, msg["id"], err)
        return
    store: UserHistoryStore = hass.data[DOMAIN]["history"]
    await store.async_clear_history(user_id)
    connection.send_result(msg["id"], {"cleared": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_HISTORY_PRINT,
        **DEVICE_SCHEMA,
        vol.Required("history_id"): str,
    }
)
@websocket_api.async_response
async def websocket_history_print(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Reprint one own item and create a fresh history snapshot first."""
    try:
        entry: ConfigEntry = _runtime(hass, msg)["entry"]
        store: UserHistoryStore = hass.data[DOMAIN]["history"]
        user_id, user_name = _user(connection)
        previous = await store.async_get_history(user_id, msg["history_id"])
        if previous is None:
            connection.send_error(msg["id"], "not_found", "not_found")
            return
        history = await _submit_print(
            hass, entry, store, user_id, user_name, validate_document(previous)
        )
    except ApiError as err:
        _send_api_error(connection, msg["id"], err)
        return
    except Exception as err:
        _LOGGER.exception("Thermal printer history action failed")
        connection.send_error(
            msg["id"],
            "print_failed",
            _public_print_error(err),
        )
        return
    connection.send_result(msg["id"], {"history": history})


def async_register_websocket_commands(hass: HomeAssistant) -> None:
    """Register the authenticated frontend API once."""
    websocket_api.async_register_command(hass, websocket_list_printers)
    websocket_api.async_register_command(hass, websocket_select_printer)
    websocket_api.async_register_command(hass, websocket_get_state)
    websocket_api.async_register_command(hass, websocket_save_draft)
    websocket_api.async_register_command(hass, websocket_save_history)
    websocket_api.async_register_command(hass, websocket_print)
    websocket_api.async_register_command(hass, websocket_history_get)
    websocket_api.async_register_command(hass, websocket_history_delete)
    websocket_api.async_register_command(hass, websocket_history_clear)
    websocket_api.async_register_command(hass, websocket_history_print)
