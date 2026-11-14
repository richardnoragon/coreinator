"""PDF family acceptance: reorder, rotate and save pages through the hub.

Workflow: launch Page Administration -> open a 3-page sandbox PDF -> move the
last page to the top -> rotate it -> Save As -> the output PDF has the new
page order and rotation, and the source PDF is unchanged.  A second workflow
extracts a single selected page to its own PDF.
"""

from __future__ import annotations

import fitz
import pytest
from PyQt5.QtWidgets import QFileDialog

from src.gui.tool_catalogue import launch_registered_tool
from src.tabbed_hub import RFUHub

TOOL_ID = "pdf-page-administration"
LABELS = ["Alpha page", "Bravo page", "Charlie page"]


def _make_pdf(path):
    with fitz.open() as document:
        for label in LABELS:
            page = document.new_page(width=300, height=400)
            page.insert_text((40, 80), label, fontsize=18)
        document.save(str(path))


def _page_texts(path):
    with fitz.open(str(path)) as document:
        return [page.get_text().strip() for page in document], [page.rotation for page in document]


@pytest.fixture
def page_admin(qapp, monkeypatch):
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
    assert window.page_list.count() == len(LABELS)


def test_reorder_rotate_and_save_pdf(qtbot, page_admin, tmp_path):
    window, dialogs = page_admin
    source = tmp_path / "report.pdf"
    _make_pdf(source)
    original = source.read_bytes()
    _open(qtbot, window, dialogs, source)

    up, _down, rotate_button, _delete, _preview = window.edit_buttons
    window.page_list.setCurrentRow(2)
    assert window.selected() == [2]
    up.click()
    up.click()
    assert window.selected() == [0]
    rotate_button.click()

    output = tmp_path / "reordered.pdf"
    dialogs["save"] = str(output)
    assert window.save_button.isEnabled()
    window.save_button.click()
    _wait_idle(qtbot, window)

    texts, rotations = _page_texts(output)
    assert texts == ["Charlie page", "Alpha page", "Bravo page"]
    assert rotations == [90, 0, 0]
    assert window.exported_path == output.resolve()
    assert source.read_bytes() == original

    # Undo restores the in-memory plan (the tool's undo history).
    window.undo_stack.undo()
    assert [p.rotation for p in window.pages] == [0, 0, 0]


def test_extract_selected_page_to_new_pdf(qtbot, page_admin, tmp_path):
    window, dialogs = page_admin
    source = tmp_path / "report.pdf"
    _make_pdf(source)
    _open(qtbot, window, dialogs, source)

    window.page_list.setCurrentRow(1)
    assert window.extract_button.isEnabled()
    output = tmp_path / "bravo-only.pdf"
    dialogs["save"] = str(output)
    window.extract_button.click()
    _wait_idle(qtbot, window)

    texts, rotations = _page_texts(output)
    assert texts == ["Bravo page"]
    assert rotations == [0]
    assert _page_texts(source)[0] == LABELS
