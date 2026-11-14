"""Acceptance: Analysis family — File Checksum, end to end through the hub.

Workflow: launch File Checksum from the hub, pick a sandbox file through the
"Select File" button, choose SHA256, click Calculate, and confirm the digest
shown in the results list equals ``hashlib.sha256`` of the file.
"""

from __future__ import annotations

import hashlib

import pytest

from src.gui.tool_catalogue import launch_registered_tool
from src.tabbed_hub import RFUHub

TOOL_ID = "file-checksum"


@pytest.fixture
def hub(qapp):
    hub = RFUHub()
    yield hub
    for window in list(getattr(hub, "_catalogue_windows", {}).values()):
        window.close()
    hub.close()


def test_checksum_of_sandbox_file_matches_hashlib(hub, qtbot, tmp_path, monkeypatch):
    payload = b"coreinator acceptance\n" * 4096 + bytes(range(256))
    target = tmp_path / "sample.bin"
    target.write_bytes(payload)

    from src.tools.analysis.checksum import check_sum

    monkeypatch.setattr(
        check_sum.QFileDialog,
        "getOpenFileName",
        staticmethod(lambda *a, **k: (str(target), "All Files (*.*)")),
    )

    assert launch_registered_tool(hub, TOOL_ID) is True
    window = hub._catalogue_windows[TOOL_ID]
    tool = window.tool_runtime.owner
    assert isinstance(tool, check_sum.ChecksumGUI)

    from src.gui.components.buttons import PrimaryButton, SecondaryButton

    (select_button,) = tool.findChildren(SecondaryButton)
    (calculate_button,) = tool.findChildren(PrimaryButton)

    # Pick input exactly like the user: click "Select File".
    select_button.click()
    assert tool.selected_file == str(target)
    assert "sample.bin" in tool.file_label.text()

    tool.algorithm_combo.setCurrentText("SHA256")
    calculate_button.click()

    qtbot.waitUntil(lambda: tool.results_list.count() == 1, timeout=10_000)
    qtbot.waitUntil(lambda: tool._thread is None, timeout=10_000)

    expected = hashlib.sha256(payload).hexdigest()
    assert tool.results_list.item(0).text() == f"SHA256: {expected}"
