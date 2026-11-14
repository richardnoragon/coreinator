"""Privacy family acceptance: anonymize PII in a sandbox dataset through the hub.

Workflow: launch Data Anonymizer -> open a sandbox CSV (or JSON) -> pick a rule
per column (redact / pseudonym / keep) -> Preview -> Save As -> the exported
file has no original PII, pseudonyms are consistent per value, kept columns
are untouched, and the source file is unchanged.
"""

from __future__ import annotations

import csv
import json

import pytest
from PyQt5.QtWidgets import QFileDialog

from src.gui.tool_catalogue import launch_registered_tool
from src.tabbed_hub import RFUHub

TOOL_ID = "data-anonymizer"
ROWS = [
    {"name": "Alice Smith", "email": "alice@example.com", "city": "Lyon"},
    {"name": "Bob Jones", "email": "bob@example.com", "city": "Oslo"},
    {"name": "Alice Smith", "email": "alice.s@example.com", "city": "Lima"},
]
PII = {"Alice Smith", "Bob Jones", "alice@example.com", "bob@example.com", "alice.s@example.com"}


@pytest.fixture
def anonymizer(qapp, monkeypatch):
    hub = RFUHub()
    assert launch_registered_tool(hub, TOOL_ID) is True
    window = hub._catalogue_windows[TOOL_ID]
    dialogs = {"open": "", "save": ""}
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (dialogs["open"], ""))
    )
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (dialogs["save"], ""))
    )
    yield window, dialogs
    for catalogue_window in list(hub._catalogue_windows.values()):
        catalogue_window.close()
    hub.close()


def _wait_idle(qtbot, window):
    qtbot.waitUntil(lambda: window._job is None, timeout=10000)


def _open(qtbot, window, dialogs, source):
    dialogs["open"] = str(source)
    window.choose_file()  # the "Open" button's slot
    _wait_idle(qtbot, window)
    fields = [window.fields.item(row, 0).text() for row in range(window.fields.rowCount())]
    assert fields == ["name", "email", "city"]


def _set_rule(window, field, mode):
    for row in range(window.fields.rowCount()):
        if window.fields.item(row, 0).text() == field:
            combo = window._rule_combo(row)
            combo.setCurrentIndex(combo.findData(mode))
            return
    raise AssertionError(field)


def _preview_and_save(qtbot, window, dialogs, output):
    assert not window.save_button.isEnabled()
    window.preview_button.click()
    _wait_idle(qtbot, window)
    assert window.preview.toPlainText()
    assert window.save_button.isEnabled()
    dialogs["save"] = str(output)
    window.save_button.click()
    _wait_idle(qtbot, window)
    assert output.is_file()


def test_anonymize_csv_redacts_and_pseudonymizes(qtbot, anonymizer, tmp_path):
    window, dialogs = anonymizer
    source = tmp_path / "customers.csv"
    with source.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["name", "email", "city"])
        writer.writeheader()
        writer.writerows(ROWS)
    original = source.read_bytes()
    _open(qtbot, window, dialogs, source)

    _set_rule(window, "name", "pseudonym")
    _set_rule(window, "email", "redact")
    assert window.preview.toPlainText() == ""

    output = tmp_path / "customers-anon.csv"
    _preview_and_save(qtbot, window, dialogs, output)
    preview = window.preview.toPlainText()
    assert not any(value in preview for value in PII)

    exported = output.read_text(encoding="utf-8")
    assert not any(value in exported for value in PII)
    with output.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["city"] for row in rows] == ["Lyon", "Oslo", "Lima"]
    assert {row["email"] for row in rows} == {"[REDACTED]"}
    names = [row["name"] for row in rows]
    assert all(name.startswith("person_") for name in names)
    assert names[0] == names[2] != names[1]
    assert source.read_bytes() == original


def test_anonymize_json_array(qtbot, anonymizer, tmp_path):
    window, dialogs = anonymizer
    source = tmp_path / "customers.json"
    source.write_text(json.dumps(ROWS), encoding="utf-8")
    _open(qtbot, window, dialogs, source)

    _set_rule(window, "name", "redact")
    _set_rule(window, "email", "pseudonym")
    output = tmp_path / "customers-anon.json"
    _preview_and_save(qtbot, window, dialogs, output)

    records = json.loads(output.read_text(encoding="utf-8"))
    assert len(records) == len(ROWS)
    assert {r["name"] for r in records} == {"[REDACTED]"}
    assert all(r["email"].startswith("person_") for r in records)
    assert len({r["email"] for r in records}) == 3
    assert [r["city"] for r in records] == ["Lyon", "Oslo", "Lima"]
    assert json.loads(source.read_text(encoding="utf-8")) == ROWS
