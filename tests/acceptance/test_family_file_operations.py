"""Acceptance: File Operations family — Split/Join Files, end to end through the hub.

Workflow: launch Split/Join Files from the hub, browse to a ~2.5 MB sandbox
file, split it into 1 MB parts into a sandbox output folder, then browse to
the first part and join the parts back, and confirm the joined file is
byte-identical to the original.
"""

from __future__ import annotations

import hashlib
import os

import pytest

from src.gui.tool_catalogue import launch_registered_tool
from src.tabbed_hub import RFUHub

TOOL_ID = "split-join-files"


@pytest.fixture
def hub(qapp):
    hub = RFUHub()
    yield hub
    for window in list(getattr(hub, "_catalogue_windows", {}).values()):
        window.close()
    hub.close()


class _MessageBoxRecorder:
    """Stand-in for the blocking QMessageBox static helpers."""

    def __init__(self):
        self.calls = []

    def information(self, _parent, title, text, *args, **kwargs):
        self.calls.append(("information", title, text))

    def warning(self, _parent, title, text, *args, **kwargs):
        self.calls.append(("warning", title, text))


def test_split_then_join_round_trips_bytes(hub, qtbot, tmp_path, monkeypatch):
    source = tmp_path / "archive.dat"
    payload = hashlib.sha256(b"seed").digest() * (2_621_440 // 32)  # 2.5 MiB
    source.write_bytes(payload)
    parts_dir = tmp_path / "parts"
    parts_dir.mkdir()
    joined = tmp_path / "joined" / "archive.dat"
    joined.parent.mkdir()

    from src.tools.file_operations.file_splitter import gui

    boxes = _MessageBoxRecorder()
    monkeypatch.setattr(gui, "QMessageBox", boxes)
    picks = iter([(str(source), ""), (str(parts_dir / "archive.dat.part001"), "")])
    monkeypatch.setattr(gui.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: next(picks)))
    monkeypatch.setattr(gui.QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(parts_dir)))
    monkeypatch.setattr(gui.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(joined), "")))

    assert launch_registered_tool(hub, TOOL_ID) is True
    window = hub._catalogue_windows[TOOL_ID]
    tool = window.tool_runtime.owner
    assert isinstance(tool, gui.FileSplitJoinGUI)

    # --- Split ---------------------------------------------------------------
    tool.browse_split_button.click()
    tool.browse_split_output_button.click()
    assert tool.split_file_edit.text() == str(source)
    assert tool.split_output_edit.text() == str(parts_dir)
    tool.chunk_size_spin.setValue(1)  # 1 MB parts
    tool.split_button.click()
    qtbot.waitUntil(lambda: tool.worker_thread is None, timeout=15_000)

    assert boxes.calls[-1][0] == "information", boxes.calls
    parts = sorted(p for p in os.listdir(parts_dir) if ".part" in p)
    assert parts == ["archive.dat.part001", "archive.dat.part002", "archive.dat.part003"]
    assert [os.path.getsize(parts_dir / p) for p in parts] == [1_048_576, 1_048_576, 524_288]

    # --- Join ----------------------------------------------------------------
    tool.browse_join_button.click()
    tool.browse_join_output_button.click()
    assert tool.join_file_edit.text() == str(parts_dir / "archive.dat.part001")
    assert tool.join_output_edit.text() == str(joined)
    tool.join_button.click()
    qtbot.waitUntil(lambda: tool.worker_thread is None, timeout=15_000)

    assert boxes.calls[-1][0] == "information", boxes.calls
    assert joined.read_bytes() == payload
    assert source.read_bytes() == payload  # input left untouched
