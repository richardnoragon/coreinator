"""Acceptance: File Management family — File Finder, end to end through the hub.

Workflow: launch File Finder from the hub, pick a sandbox directory with
"Select", tick "Office Files" and a modified-date window, click Search, and
confirm the result list shows exactly the recent office documents (including
one in a sub-folder) — not other types and not an out-of-range office file.
"""

from __future__ import annotations

import os
import time

import pytest
from PyQt5.QtCore import QDate

from src.gui.tool_catalogue import launch_registered_tool
from src.tabbed_hub import RFUHub

TOOL_ID = "file-finder"


@pytest.fixture
def hub(qapp):
    hub = RFUHub()
    yield hub
    for window in list(getattr(hub, "_catalogue_windows", {}).values()):
        window.close()
    hub.close()


def _sandbox(tmp_path):
    root = tmp_path / "search-root"
    (root / "nested").mkdir(parents=True)
    for rel in ("budget.xlsx", "nested/minutes.docx", "notes.txt", "report.csv", "old.pptx"):
        (root / rel).write_text(rel, encoding="utf-8")
    # An office file last modified years ago falls outside the date window.
    old = time.mktime((2015, 6, 1, 12, 0, 0, 0, 0, -1))
    os.utime(root / "old.pptx", (old, old))
    return root


def _results(tool):
    model = tool.model
    return sorted(model.item(row).text() for row in range(model.rowCount()))


def test_pattern_search_lists_matching_sandbox_files(hub, qtbot, tmp_path, monkeypatch):
    root = _sandbox(tmp_path)

    from src.tools.file_management.finder import file_finder

    monkeypatch.setattr(file_finder, "get_existing_directory", lambda *a, **k: str(root))

    assert launch_registered_tool(hub, TOOL_ID) is True
    window = hub._catalogue_windows[TOOL_ID]
    tool = window.tool_runtime.owner
    assert isinstance(tool, file_finder.FileFinderWindow)

    # Pick input: the Select button opens the (patched) directory chooser.
    tool.select_pushButton.click()
    assert tool.directory_lineEdit.text() == str(root)

    # Criteria: office documents modified within a window around today.
    tool.office_checkBox.setChecked(True)
    tool.media_checkBox.setChecked(False)
    tool.all_checkBox.setChecked(False)
    tool.modified_radioButton.setChecked(True)
    tool.from_dateEdit.setDate(QDate.currentDate().addDays(-1))
    tool.till_dateEdit.setDate(QDate.currentDate().addDays(1))

    tool.search_pushButton.click()
    qtbot.waitUntil(lambda: tool._search_thread is None, timeout=10_000)

    assert _results(tool) == sorted(["budget.xlsx", os.path.join("nested", "minutes.docx")])
