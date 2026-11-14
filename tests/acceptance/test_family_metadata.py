"""Acceptance: Metadata family — File Touch, end to end through the hub.

Workflow: launch File Touch from the hub, pick a sandbox file with Browse,
edit the access/modification timestamps in the editors, click Apply, and
confirm ``os.stat`` reports the new times (and the editors re-read them).
"""

from __future__ import annotations

import os

import pytest
from PyQt5.QtCore import QDateTime

from src.gui.tool_catalogue import launch_registered_tool
from src.tabbed_hub import RFUHub

TOOL_ID = "file-touch"
# 2021-03-04 05:06:07 UTC and 2020-01-02 03:04:05 UTC (whole seconds).
NEW_MTIME = 1614834367
NEW_ATIME = 1577934245


@pytest.fixture
def hub(qapp):
    hub = RFUHub()
    yield hub
    for window in list(getattr(hub, "_catalogue_windows", {}).values()):
        window.close()
    hub.close()


def test_apply_sets_sandbox_file_timestamps(hub, tmp_path, monkeypatch):
    target = tmp_path / "touch-me.txt"
    target.write_text("timestamps\n", encoding="utf-8")
    original_mtime = int(os.stat(target).st_mtime)

    from src.tools.metadata.file_touch import file_touch

    monkeypatch.setattr(file_touch, "get_open_file_name", lambda *a, **k: str(target))

    assert launch_registered_tool(hub, TOOL_ID) is True
    window = hub._catalogue_windows[TOOL_ID]
    tool = window.tool_runtime.owner
    assert isinstance(tool, file_touch.FileTouchWindow)

    # Pick input: Browse fills the path and auto-loads the current timestamps.
    tool.browseButton.click()
    assert tool.filePathEdit.text() == str(target)
    assert tool.applyButton.isEnabled()
    assert tool.modificationTimeEdit.dateTime().toSecsSinceEpoch() == original_mtime

    # Edit the timestamps and apply them.
    tool.modificationTimeEdit.setDateTime(QDateTime.fromSecsSinceEpoch(NEW_MTIME))
    tool.accessTimeEdit.setDateTime(QDateTime.fromSecsSinceEpoch(NEW_ATIME))
    tool.applyButton.click()

    stat = os.stat(target)
    assert int(stat.st_mtime) == NEW_MTIME
    assert int(stat.st_atime) == NEW_ATIME
    assert target.read_text(encoding="utf-8") == "timestamps\n"
    # The editors are refreshed from disk after applying.
    assert tool.modificationTimeEdit.dateTime().toSecsSinceEpoch() == NEW_MTIME
