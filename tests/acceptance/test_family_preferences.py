"""Preferences family acceptance: export and re-import preferences through the hub.

Workflow: launch ``preference-portability`` from the hub -> fill the Export
tab (user, destination) -> click *Export Preferences* -> pick the exported
file on the Import tab with a new target user -> click *Import Preferences*
-> confirm the imported values match.

Safety: the preference store is the acceptance-session sandbox database
(``tests/acceptance/conftest.py``); the test refuses to run against any other
database, uses throw-away user ids, and points HOME/APPDATA/XDG dirs at
``tmp_path`` so no real user preferences are read or overwritten.
"""

from __future__ import annotations

import json
import tempfile
import uuid
from pathlib import Path

import pytest

from src.gui.tool_catalogue import launch_registered_tool
from src.tabbed_hub import RFUHub

TOOL_ID = "preference-portability"

SEED = {
    ("appearance", "theme"): "dark",
    ("appearance", "font_scale"): 1.25,
    ("behaviour", "confirm_delete"): True,
    ("behaviour", "recent_limit"): 12,
    ("behaviour", "pinned_tools"): ["file-finder", "network-scanner"],
}


@pytest.fixture
def sandbox_store(tmp_path, monkeypatch):
    for var in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(var, str(tmp_path / "home"))
    from src.core.preferences.store import PreferencesStore
    from src.database.database_manager import get_database_manager

    db = get_database_manager()
    db_file = Path(db.db_file).resolve()
    sandbox_root = Path(tempfile.gettempdir()).resolve()
    if sandbox_root not in db_file.parents:
        pytest.fail(f"refusing to touch a non-sandbox preferences database: {db_file}")
    store = PreferencesStore(db)
    users: list[str] = []
    yield store, users
    for user in users:
        for (category, key) in SEED:
            store.delete(user, category, key)


@pytest.fixture
def portability(qapp, monkeypatch):
    from src.tools.preferences import portability_launcher as module

    # Never let a modal (error path) block the run.
    class _NoModal:
        def __init__(self, *args, **kwargs):
            raise AssertionError(f"unexpected modal: {args[:2]}")

    monkeypatch.setattr(module, "Modal", _NoModal)
    hub = RFUHub()
    assert launch_registered_tool(hub, TOOL_ID) is True
    window = hub._catalogue_windows[TOOL_ID]
    tool = window if isinstance(window, module.PreferencePortabilityGUI) else window.findChild(
        module.PreferencePortabilityGUI
    )
    assert tool is not None
    yield tool
    for win in list(hub._catalogue_windows.values()):
        win.close()
    hub.close()


def test_preferences_export_import_round_trip(portability, sandbox_store, tmp_path):
    tool = portability
    store, users = sandbox_store
    source_user = f"acceptance-src-{uuid.uuid4().hex[:8]}"
    target_user = f"acceptance-dst-{uuid.uuid4().hex[:8]}"
    users.extend([source_user, target_user])
    for (category, key), value in SEED.items():
        store.set(source_user, category, key, value)

    export_dir = tmp_path / "exports"
    tool.tabs.setCurrentIndex(0)
    tool.export_user_edit.setText(source_user)
    tool.export_dest_edit.setText(str(export_dir))
    tool.export_button.click()

    exported = sorted(export_dir.glob("preferences_*.json"))
    assert len(exported) == 1
    payload = json.loads(exported[0].read_text(encoding="utf-8"))
    assert payload["user_id"] == source_user
    assert payload["entry_count"] == len(SEED)
    assert {(e["category"], e["key"]): e["value"] for e in payload["entries"]} == SEED
    assert str(exported[0]) in tool.statusBar().currentMessage()

    tool.tabs.setCurrentIndex(1)
    tool.import_source_edit.setText(str(exported[0]))
    tool.import_target_user_edit.setText(target_user)
    tool.import_button.click()

    assert tool.statusBar().currentMessage() == f"Import applied {len(SEED)} entries"
    for (category, key), value in SEED.items():
        assert store.get(target_user, category, key) == value
    # The source user's preferences are untouched by the import.
    for (category, key), value in SEED.items():
        assert store.get(source_user, category, key) == value

    # Re-importing without "overwrite" must not clobber existing values.
    store.set(target_user, "appearance", "theme", "light")
    tool.import_button.click()
    assert tool.statusBar().currentMessage() == "Import applied 0 entries"
    assert store.get(target_user, "appearance", "theme") == "light"
