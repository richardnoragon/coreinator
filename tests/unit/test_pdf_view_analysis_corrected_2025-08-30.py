"""Unit tests for the PDF viewer (``pdf_view_analysis/view.py``).

The viewer is a script-style tool: it imports ``log_config`` from the PDF tool
directories and loads ``view.ui`` relative to the working directory, so the
tests put those directories on ``sys.path`` and construct the window from the
module directory.  Real PDFs are generated with PyMuPDF under ``tmp_path``;
dialogs are patched so nothing modal opens.
"""

import os
import sys
from pathlib import Path
from unittest.mock import patch

import fitz
import pytest
from PyQt5.QtGui import QCloseEvent

ROOT = Path(__file__).resolve().parents[2]
VIEW_DIR = ROOT / "src" / "tools" / "pdf_tools" / "pdf_view_analysis"
LOG_CONFIG_DIR = ROOT / "src" / "tools" / "pdf_tools" / "pdf_enhancements"
for _path in (str(VIEW_DIR), str(LOG_CONFIG_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from src.tools.pdf_tools.pdf_view_analysis import view  # noqa: E402  (script-style module, imported via its directory)


def make_pdf(path: Path, pages: int) -> Path:
    doc = fitz.open()
    for number in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Page {number + 1}")
    doc.save(str(path))
    doc.close()
    return path


@pytest.fixture
def dialogs():
    with patch.object(view, "QMessageBox") as message_box, patch.object(view, "QFileDialog") as file_dialog:
        yield message_box, file_dialog


@pytest.fixture
def viewer(qapp, dialogs, monkeypatch):
    monkeypatch.chdir(VIEW_DIR)  # uic.loadUi("src.tools.pdf_tools.pdf_view_analysis.view.ui") is relative to the cwd
    window = view.PDFViewer()
    monkeypatch.chdir(ROOT)
    yield window
    window.close()
    window.deleteLater()


def open_pdf(viewer, file_dialog, path):
    file_dialog.getOpenFileName.return_value = (str(path), "PDF Files (*.pdf)")
    viewer.open_file()


def test_initial_state(viewer, dialogs):
    message_box, _ = dialogs
    assert viewer.doc is None
    assert viewer.current_page == 0
    assert viewer.total_pages == 0
    assert viewer.previousButton.isEnabled() is False
    assert viewer.nextButton.isEnabled() is False
    assert viewer.zoom_factor == 1.0
    assert viewer.default_page == 1
    remembered = viewer.config.get_setting("general", "last_opened_dir", "")
    assert viewer.last_directory == (remembered or os.path.expanduser("~"))
    message_box.critical.assert_not_called()


def test_open_file_loads_first_page_and_remembers_directory(viewer, dialogs, tmp_path):
    _, file_dialog = dialogs
    pdf = make_pdf(tmp_path / "three.pdf", 3)

    open_pdf(viewer, file_dialog, pdf)

    assert viewer.total_pages == 3
    assert viewer.current_page == 0
    assert viewer.pageLabel.text() == "Page 1 of 3"
    assert viewer.previousButton.isEnabled() and viewer.nextButton.isEnabled()
    assert viewer.pdfView.scene() is not None
    assert len(viewer.pdfView.scene().items()) == 1
    assert viewer.last_directory == str(tmp_path)
    assert viewer.config.get_setting("general", "last_opened_dir", "") == str(tmp_path)


def test_navigation_updates_page_and_buttons(viewer, dialogs, tmp_path):
    _, file_dialog = dialogs
    open_pdf(viewer, file_dialog, make_pdf(tmp_path / "three.pdf", 3))

    viewer.next_page()
    viewer.next_page()
    assert viewer.pageLabel.text() == "Page 3 of 3"
    assert viewer.nextButton.isEnabled() is False

    viewer.next_page()  # already on the last page
    assert viewer.current_page == 2

    viewer.previous_page()
    viewer.previous_page()
    assert viewer.pageLabel.text() == "Page 1 of 3"
    assert viewer.previousButton.isEnabled() is False
    assert viewer.nextButton.isEnabled() is True


def test_opening_second_file_closes_previous_document(viewer, dialogs, tmp_path):
    _, file_dialog = dialogs
    open_pdf(viewer, file_dialog, make_pdf(tmp_path / "one.pdf", 1))
    first = viewer.doc

    open_pdf(viewer, file_dialog, make_pdf(tmp_path / "two.pdf", 2))

    assert first.is_closed
    assert viewer.total_pages == 2


def test_corrupted_pdf_reports_error(viewer, dialogs, tmp_path):
    message_box, file_dialog = dialogs
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.4 this is not really a pdf")

    open_pdf(viewer, file_dialog, broken)

    message_box.critical.assert_called_once()
    assert "Invalid or corrupted PDF file" in message_box.critical.call_args[0][2]
    assert viewer.total_pages == 0


def test_cancelled_dialog_changes_nothing(viewer, dialogs):
    _, file_dialog = dialogs
    file_dialog.getOpenFileName.return_value = ("", "")
    before = viewer.last_directory

    viewer.open_file()

    assert viewer.doc is None
    assert viewer.last_directory == before


def test_close_event_closes_document(viewer, dialogs, tmp_path):
    _, file_dialog = dialogs
    open_pdf(viewer, file_dialog, make_pdf(tmp_path / "one.pdf", 1))
    doc = viewer.doc
    event = QCloseEvent()

    viewer.closeEvent(event)

    assert event.isAccepted()
    assert doc.is_closed


def test_load_settings_falls_back_on_config_error(viewer, dialogs):
    message_box, _ = dialogs
    with patch.object(viewer.config, "get_section", side_effect=KeyError("viewer")):
        viewer.load_settings()

    message_box.warning.assert_called_once()
    assert viewer.zoom_factor == 1.0
    assert viewer.default_page == 1
