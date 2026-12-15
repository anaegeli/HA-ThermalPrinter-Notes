"""Exercise upgrade/storage behavior with an in-memory Home Assistant adapter.

Runs the integration's real setup, migration and storage code. The adapter is
not a substitute for a live Home Assistant restart/upgrade test.
"""
import asyncio
from copy import deepcopy
from datetime import datetime, timezone
import importlib
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def module(name, **attributes):
    result = ModuleType(name)
    result.__dict__.update(attributes)
    sys.modules[name] = result
    return result


class Store:
    records = {}

    def __class_getitem__(cls, _):
        return cls

    def __init__(self, hass, version, key, private, **options):
        assert version == 1 and private
        self.key = key

    async def async_load(self):
        return deepcopy(self.records.get(self.key))

    async def async_save(self, data):
        await asyncio.sleep(0)
        self.records[self.key] = deepcopy(data)


class HomeAssistantError(Exception):
    def __init__(self, message, *, translation_domain=None, translation_placeholders=None):
        super().__init__(message)
        self.translation_domain = translation_domain
        self.translation_placeholders = translation_placeholders


module("homeassistant")
module("homeassistant.config_entries", ConfigEntry=object)
module("homeassistant.core", HomeAssistant=object, Context=SimpleNamespace)
module("homeassistant.exceptions", HomeAssistantError=HomeAssistantError)
websocket_api = module(
    "homeassistant.components.websocket_api",
    websocket_command=lambda schema: lambda command: command,
    async_response=lambda command: command,
    async_register_command=lambda hass, command: None,
)
module("homeassistant.components", websocket_api=websocket_api)
module("voluptuous", Required=lambda key: key, Optional=lambda key, **kwargs: key)
cv = module("homeassistant.helpers.config_validation", config_entry_only_config_schema=lambda domain: {})
storage = module("homeassistant.helpers.storage", Store=Store)
module("homeassistant.helpers", config_validation=cv, storage=storage)
dt = module("homeassistant.util.dt", utcnow=lambda: datetime.now(timezone.utc),
            now=lambda: datetime.now(timezone.utc))
module("homeassistant.util", dt=dt)

domain = "custom_components.thermal_printer_notes"
module(f"{domain}.devices",
       discover_printer_entities=lambda *args: SimpleNamespace(as_dict=lambda: {}),
       find_source_device_from_action=lambda *args: "esp-A",
       register_printer_device=lambda hass, entry: SimpleNamespace(id=f"printer-{entry.entry_id}"),
       source_device_name=lambda *args: "Office",
       suggested_print_action=lambda *args: "")


async def register_frontend(hass):
    pass


module(f"{domain}.frontend", async_register_frontend=register_frontend)
integration = importlib.import_module(domain)
api = importlib.import_module(f"{domain}.websocket")
UserPreferencesStore = importlib.import_module(f"{domain}.storage").UserPreferencesStore
const = importlib.import_module(f"{domain}.const")


async def run():
    legacy = {"users": {
        "alice": {"draft": {"title": "Old title", "markdown": "Private A", "alignment": "left", "size": "double_width"},
                  "history": [{"id": "old-id", "title": "Receipt", "markdown": "Old receipt", "alignment": "right", "size": "double_width", "status": "submitted"}]},
        "bob": {"draft": {"markdown": "Private B"}, "history": []},
    }}
    Store.records["thermal_printer_notes"] = deepcopy(legacy)
    entry = SimpleNamespace(entry_id="legacy-entry", version=1,
                            data={"print_action": "esphome.office_print_markdown"},
                            options={"history_limit": 1})
    modern = SimpleNamespace(entry_id="existing-v05", version=2, title="Workshop",
                             data={"source_device_id": "esp-B",
                                   "print_action": "esphome.workshop_print_markdown"}, options={})
    modern_data = deepcopy(legacy)
    alice_history = modern_data["users"]["alice"]["history"]
    alice_history.insert(0, {**alice_history[0], "id": "new-id", "created_at": "2026-10-01T10:00:00+00:00"})
    Store.records["thermal_printer_notes.existing-v05"] = modern_data

    def update_entry(target, **changes):
        for name, value in changes.items():
            setattr(target, name, value)

    printed = []

    async def print_service(domain, service, data, *, blocking, context):
        assert blocking
        printed.append((domain, service, data, context.user_id))

    hass = SimpleNamespace(
        data={},
        config_entries=SimpleNamespace(async_update_entry=update_entry,
                                       async_entries=lambda domain: [entry, modern]),
        services=SimpleNamespace(has_service=lambda domain, service: not service.endswith("_mode"),
                                 async_services=dict, async_call=print_service),
    )
    assert await integration.async_setup(hass, {})
    history = hass.data[const.DOMAIN]["history"]
    assert [item["id"] for item in await history.async_list_history("alice")] == ["new-id", "old-id"]
    assert await history.async_get_history("bob", "old-id") is None
    assert Store.records["thermal_printer_notes"] == legacy, "upgrade must not rewrite existing private data"
    preferences = UserPreferencesStore(hass)
    await preferences.async_load()
    await preferences.async_set_last_printer("alice", "printer-A")
    await preferences.async_set_last_printer("bob", "printer-B")
    assert await preferences.async_get_last_printer("alice") == "printer-A"
    assert await preferences.async_get_last_printer("bob") == "printer-B"
    reloaded_preferences = UserPreferencesStore(hass)
    assert await reloaded_preferences.async_get_last_printer("alice") == "printer-A"
    assert await integration.async_migrate_entry(hass, entry)
    assert entry.version == 2 and entry.data["legacy_storage"]
    assert entry.unique_id == "esp-A"
    await integration.async_setup_entry(hass, entry)
    assert const.printer_model(entry) == "EP-261C"
    assert const.preview_profile(entry)["dots"] == 384
    assert const.entry_settings(entry)["cut_mode"] == "full"
    runtime = hass.data["thermal_printer_notes"]["entries"][entry.entry_id]
    assert (await runtime["drafts"].async_get_draft("alice"))["size"] == "double_width"
    assert (await history.async_get_history("alice", "old-id"))["markdown"] == "Old receipt"
    await integration.async_unload_entry(hass, entry)
    await integration.async_setup_entry(hass, entry)
    store = hass.data["thermal_printer_notes"]["entries"][entry.entry_id]["drafts"]
    assert (await store.async_get_draft("alice"))["markdown"] == "Private A"

    assert await integration.async_migrate_entry(hass, modern)
    await integration.async_setup_entry(hass, modern)
    modern_store = hass.data["thermal_printer_notes"]["entries"][modern.entry_id]["drafts"]
    modern.options["printer_model"] = "EP-382C"
    modern.options["cut"] = False
    assert const.entry_settings(modern)["printer_model"] == "EP-382C"
    assert const.preview_profile(modern)["dots"] == 576
    assert const.preview_profile(modern)["normal_columns"] == 48
    assert const.preview_profile(modern)["small_columns"] == 64
    assert const.entry_settings(modern)["cut_mode"] == "off"
    modern.options["cut_mode"] = "partial"
    assert const.entry_settings(modern)["cut_mode"] == "partial"
    assert const.preview_profile(entry)["dots"] == 384
    modern.options.clear()
    modern.data["printer_model"] = "EP-382C"
    assert const.printer_model(modern) == "EP-382C", "model falls back to entry data"
    modern.options["printer_model"] = "EP-261C"
    assert const.printer_model(modern) == "EP-261C", "options override original setup"
    await modern_store.async_save_draft("alice", {"markdown": "Updated B"})
    assert (await store.async_get_draft("alice"))["markdown"] == "Private A"
    assert (await modern_store.async_get_draft("bob"))["markdown"] == "Private B"

    async def request(command, user, entry=None, **payload):
        results = []
        connection = SimpleNamespace(
            user=SimpleNamespace(id=user, name=user),
            send_result=lambda msg_id, result: results.append(result),
            send_error=lambda msg_id, code, detail: results.append({"error": code}),
        )
        message = {"id": 1, **payload}
        if entry is not None:
            message["device_id"] = f"printer-{entry.entry_id}"
        await command(hass, connection, message)
        return results.pop()

    saved, _ = await asyncio.gather(
        request(api.websocket_save_history, "alice", entry, markdown="Saved at A"),
        request(api.websocket_save_history, "bob", modern, markdown="Private B"),
    )
    saved_id = saved["history"]["id"]
    assert (await request(api.websocket_history_get, "alice", history_id=saved_id))["history"]["markdown"] == "Saved at A"
    assert await request(api.websocket_history_get, "bob", entry, history_id=saved_id) == {"error": "not_found"}
    assert await request(api.websocket_history_delete, "bob", modern, history_id=saved_id) == {"error": "not_found"}
    assert await request(api.websocket_history_print, "bob", modern, history_id=saved_id) == {"error": "not_found"}
    reprinted = await request(api.websocket_history_print, "alice", modern, history_id=saved_id)
    assert reprinted["history"]["status"] == "submitted"
    assert reprinted["history"]["id"] != saved_id
    domain_name, service, data, user_id = printed.pop()
    assert (domain_name, service, user_id) == ("esphome", "workshop_print_markdown", "alice")
    assert data["markdown_content"] == "Saved at A"

    states = [await request(api.websocket_get_state, "alice", printer) for printer in (entry, modern)]
    assert states[0]["history"] == states[1]["history"]
    assert [state["settings"]["history_limit"] for state in states] == [200, 200]
    assert [state["draft"]["markdown"] for state in states] == ["Saved at A", "Updated B"]
    submitted = await request(api.websocket_print, "alice", entry, markdown="Printed at A")
    assert submitted["history"]["status"] == "submitted"
    assert printed.pop()[1] == "office_print_markdown"
    assert (await request(api.websocket_get_state, "alice", modern))["history"][0]["id"] == submitted["history"]["id"]

    with patch.object(hass.services, "has_service", return_value=False):
        unavailable = await request(api.websocket_print, "alice", entry, markdown="Unavailable")
    assert unavailable == {"error": "print_action_unavailable"}
    unavailable_item = (await history.async_list_history("alice"))[0]
    assert unavailable_item["status"] == "failed"
    assert unavailable_item["error"] == "print_action_unavailable"

    rejected = AsyncMock(side_effect=HomeAssistantError(
        "action_call_failed",
        translation_domain="esphome",
        translation_placeholders={"error": "Druckwarteschlange voll"},
    ))
    with patch.object(hass.services, "async_call", rejected), patch.object(api._LOGGER, "exception"):
        rejected_print = await request(api.websocket_history_print, "alice", modern, history_id=saved_id)
    assert rejected_print == {"error": "print_failed"}
    rejected_item = (await history.async_list_history("alice"))[0]
    assert rejected_item["status"] == "failed"
    assert rejected_item["error"] == "Druckwarteschlange voll"

    assert await request(api.websocket_history_delete, "alice", modern, history_id=saved_id) == {"deleted": True}
    assert await request(api.websocket_history_clear, "alice", entry) == {"cleared": True}
    assert await integration.async_setup(hass, {})
    assert (await request(api.websocket_get_state, "alice", modern))["history"] == []
    assert len((await request(api.websocket_get_state, "bob", entry))["history"]) == 1

    history = hass.data[const.DOMAIN]["history"]
    for index in range(201):
        await history.async_add_history("alice", {"title": str(index)})
    recent = (await request(api.websocket_get_state, "alice", entry))["history"]
    assert [item["title"] for item in recent] == [str(index) for index in range(200, 0, -1)]
    print("Legacy drafts, shared history migration, user isolation, reprint and retention checks passed")


if __name__ == "__main__":
    asyncio.run(run())
