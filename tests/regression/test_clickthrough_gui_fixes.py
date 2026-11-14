"""Regressions for the defects found by the rendered GUI click-through.

Each test drives the real widgets (event-level clicks where the defect was
about what a click hits) and asserts the user-visible outcome.
"""

from __future__ import annotations

import os
import sys
import textwrap
from pathlib import Path

import pytest
from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QMessageBox, QPushButton, QWidget

from src.core.tool_manifest import ToolManifestRegistry
from src.gui.tool_catalogue import launch_registered_tool
from src.tabbed_hub import RFUHub


@pytest.fixture
def hub(qapp):
    hub = RFUHub()
    yield hub
    for window in list(getattr(hub, "_catalogue_windows", {}).values()):
        window.close()
    hub.close()


@pytest.fixture
def record_message_boxes(monkeypatch):
    """Answer QMessageBox static dialogs without blocking and record them."""
    seen: list[tuple[str, str, str]] = []

    def _recorder(kind):
        def _show(parent, title, text, *args, **kwargs):
            seen.append((kind, str(title), str(text)))
            return QMessageBox.Ok
        return staticmethod(_show)

    for kind in ("information", "warning", "critical", "question"):
        monkeypatch.setattr(QMessageBox, kind, _recorder(kind))
    return seen


def _tool(hub, tool_id):
    assert launch_registered_tool(hub, tool_id) is True
    window = hub._catalogue_windows[tool_id]
    return window, window.tool_runtime.owner


def _click_visible(top: QWidget, button: QPushButton) -> QWidget | None:
    """Click where *button* is drawn, delivering the event to whatever is on top."""
    centre = button.mapTo(top, button.rect().center())
    target = top.childAt(centre)
    assert target is not None
    QTest.mouseClick(target, Qt.LeftButton, Qt.NoModifier, target.mapFrom(top, centre))
    return target


# --------------------------------------------------------------------------- Split/Join
def test_split_join_preview_click_is_a_dry_run(hub, qtbot, tmp_path, record_message_boxes):
    source = tmp_path / "big.bin"
    source.write_bytes(os.urandom(3 * 1024 * 1024))
    parts = tmp_path / "parts"
    parts.mkdir()

    window, tool = _tool(hub, "split-join-files")
    window.resize(800, 600)
    window.show()
    qtbot.waitExposed(window)
    tool.split_file_edit.setText(str(source))
    tool.split_output_edit.setText(str(parts))
    tool.chunk_size_spin.setValue(1)
    QApplication.processEvents()

    preview, split = tool.preview_split_button, tool.split_button
    preview_rect = preview.geometry().translated(preview.parentWidget().mapTo(window, QPoint()))
    split_rect = split.geometry().translated(split.parentWidget().mapTo(window, QPoint()))
    assert not preview_rect.intersects(split_rect), "Preview and Split must not overlap"

    hit = _click_visible(window, preview)
    assert hit is preview, f"a click on Preview landed on {hit!r}"
    QTest.qWait(200)

    assert list(parts.iterdir()) == [], "the dry run wrote files"
    assert any("DRY RUN" in text for _, _, text in record_message_boxes)
    assert tool.worker_thread is None or not tool.worker_thread.isRunning()


def test_split_join_buttons_have_formatted_stylesheets(hub):
    _, tool = _tool(hub, "split-join-files")
    for widget in tool.findChildren(QWidget):
        assert "{token(" not in widget.styleSheet(), widget
    assert "background-color: #" in tool.join_button.styleSheet()
    assert "background-color: #" in tool.split_button.styleSheet()


def test_no_unformatted_token_stylesheets_in_source():
    import ast

    offenders = []
    for path in Path("src").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        formatted = {id(v) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr) for v in n.values}
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and "{token(" in node.value
                and id(node) not in formatted
            ):
                offenders.append(f"{path}:{node.lineno}")
    assert offenders == []


# --------------------------------------------------------------------------- Hub
def test_relaunch_resolves_every_registered_tool(hub, monkeypatch):
    launched: list[str] = []
    monkeypatch.setattr(hub, "launch_tool", lambda name, *a, **k: launched.append(name) or True)
    entries = ToolManifestRegistry.all()
    assert len(entries) >= 2
    for entry in entries:
        launched.clear()
        hub.relaunch_tool_window(entry.display_name)
        assert launched == [entry.display_name], entry.display_name
        for alias in entry.aliases:
            launched.clear()
            hub.relaunch_tool_window(alias)
            assert launched == [entry.display_name], alias


def test_relaunch_keeps_legacy_window_titles(hub, monkeypatch):
    from src.rfu import ui_strings

    launched: list[str] = []
    monkeypatch.setattr(hub, "launch_tool", lambda name, *a, **k: launched.append(name) or True)
    monkeypatch.setattr(hub, "open_privacy_cleaner", lambda: launched.append("open_privacy_cleaner"))
    monkeypatch.setattr(hub, "open_pdf_tools", lambda: launched.append("open_pdf_tools"))
    hub.relaunch_tool_window(ui_strings.AdvancedCatalog.TITLE)
    hub.relaunch_tool_window(ui_strings.Privacy.TITLE)
    hub.relaunch_tool_window(ui_strings.PDFTools.TITLE)
    assert len(launched) == 3, launched


def test_hub_status_bar_visible_and_stylesheets_valid(hub):
    from PyQt5.QtWidgets import QLabel

    hub.show()
    assert hub.status_bar.isVisible()
    for label in hub.findChildren(QLabel):
        assert "color: color:" not in label.styleSheet()


# --------------------------------------------------------------------------- File Finder
@pytest.fixture
def finder_tree(tmp_path):
    (tmp_path / "sub").mkdir()
    files = {
        "notes.txt": b"the needle is here\n",
        "readme.md": b"nothing to see\n",
        "report.docx": b"PK\x03\x04 not really a docx",
        "budget.xlsx": b"PK\x03\x04 spreadsheet",
        "sub/slides.pptx": b"PK\x03\x04 slides",
        "sub/song.mp3": b"ID3\x00\x00needle-in-binary",
        "sub/data.csv": b"a,b\nNeedle,2\n",
    }
    for name, data in files.items():
        (tmp_path / name).write_bytes(data)
    return tmp_path


def _run_finder_worker(directory, **overrides):
    import datetime

    from src.tools.file_management.finder.file_finder import FileSearchWorker

    options = {
        "filetype": "", "from_date": datetime.date(1970, 1, 1),
        "till_date": datetime.date(2100, 1, 1), "created": False, "modified": True,
        "created_modified": False, "office": False, "media": False, "all_files": True,
    }
    options.update(overrides)
    content = options.pop("content_text", "")
    results: list[list[str]] = []
    worker = FileSearchWorker(
        str(directory), options["filetype"], options["from_date"], options["till_date"],
        options["created"], options["modified"], options["created_modified"],
        options["office"], options["media"], options["all_files"],
        lambda *a: True, content_text=content,
    )
    worker.finished.connect(results.append)
    worker.run()
    return results[0]


def test_file_finder_content_search_filters_by_text(finder_tree):
    found = _run_finder_worker(finder_tree, content_text="needle")
    # case-insensitive text match; binary files (mp3) are not searched
    assert found == ["notes.txt", os.path.join("sub", "data.csv")]


def test_file_finder_specific_types_override_all_files(finder_tree):
    office = _run_finder_worker(finder_tree, office=True, all_files=True)
    assert office == ["budget.xlsx", "report.docx", os.path.join("sub", "slides.pptx")]
    everything = _run_finder_worker(finder_tree, all_files=True)
    assert len(everything) == 7


def test_file_finder_content_search_respects_size_limit(tmp_path):
    from src.tools.file_management.finder.file_finder import file_contains_text

    big = tmp_path / "big.log"
    big.write_bytes(b"x" * 2048 + b"needle")
    assert file_contains_text(str(big), "needle")
    assert not file_contains_text(str(big), "needle", max_bytes=1024)


def test_file_finder_gui_content_search_and_exclusive_boxes(hub, qtbot, finder_tree):
    _, tool = _tool(hub, "file-finder")
    tool.directory = str(finder_tree)
    assert tool.all_checkBox.isChecked()
    tool.office_checkBox.setChecked(True)
    assert not tool.all_checkBox.isChecked(), "ticking Office must clear All Files"
    assert ".docx" in tool.office_checkBox.text() and ".xlsx" in tool.office_checkBox.text()
    tool.all_checkBox.setChecked(True)
    assert not tool.office_checkBox.isChecked()

    tool.content_search_lineEdit.setText("needle")
    tool.search_pushButton.click()
    qtbot.waitUntil(lambda: tool._search_thread is None, timeout=10_000)
    rows = sorted(tool.model.item(i).text() for i in range(tool.model.rowCount()))
    assert rows == ["notes.txt", os.path.join("sub", "data.csv")]


# --------------------------------------------------------------------------- PDF Utilities
def _make_pdf(path: Path, pages: int) -> None:
    import fitz

    doc = fitz.open()
    for number in range(1, pages + 1):
        doc.new_page().insert_text((72, 72), f"Page {number}")
    doc.save(str(path))
    doc.close()


def _pdf_widget(qapp):
    from src.tools.pdf_tools.widgets.enhanced_pdf_tools_widget import EnhancedPDFToolsWidget

    return EnhancedPDFToolsWidget()


def test_pdf_basic_operations_lists_real_programs(qapp):
    widget = _pdf_widget(qapp)
    folder = Path("src/tools/pdf_tools/pdf_basic_operations")
    names = [p["name"] for p in widget.discover_programs_in_folder(folder)]
    assert "Log Config" not in names
    assert "Merge" in names and "Merg" not in names
    assert "Split" in names


def test_pdf_split_from_pdf_utilities_gui(qapp, qtbot, tmp_path, record_message_boxes):
    import fitz

    source = tmp_path / "report.pdf"
    _make_pdf(source, 5)
    widget = _pdf_widget(qapp)
    widget.state_manager.current_file = str(source)
    split_py = Path("src/tools/pdf_tools/pdf_basic_operations/split.py").resolve()

    widget.launch_program("Split", str(split_py), "Basic Operations")
    assert len(widget._program_windows) == 1
    split_window = widget._program_windows[0]
    assert split_window.inputFileEdit.text() == str(source)
    out_dir = Path(split_window.outputDirEdit.text())
    assert out_dir == tmp_path / "report_split"
    assert split_window.splitButton.isEnabled()

    split_window.fixedPagesRadio.setChecked(True)
    split_window.pagesSpinBox.setValue(2)
    QTest.mouseClick(split_window.splitButton, Qt.LeftButton)

    outputs = {p.name: p for p in out_dir.iterdir()}
    assert sorted(outputs) == sorted(
        ["report_pages_1-2.pdf", "report_pages_3-4.pdf", "report_page_5.pdf"]
    )
    with fitz.open(str(outputs["report_pages_1-2.pdf"])) as first:
        assert first.page_count == 2
    with fitz.open(str(outputs["report_page_5.pdf"])) as last:
        assert last.page_count == 1
    assert any("3 file(s)" in text for _, _, text in record_message_boxes)
    split_window.close()


def test_pdf_split_custom_ranges_and_bad_input(tmp_path):
    from src.tools.pdf_tools.pdf_basic_operations.split import SplitError, split_pdf_file

    source = tmp_path / "doc.pdf"
    _make_pdf(source, 4)
    written = split_pdf_file(str(source), str(tmp_path / "out"), page_ranges="1-2, 4")
    assert [Path(p).name for p in written] == ["doc_pages_1-2.pdf", "doc_page_4.pdf"]
    with pytest.raises(SplitError, match="outside the document"):
        split_pdf_file(str(source), str(tmp_path / "out"), page_ranges="3-9")
    with pytest.raises(SplitError, match="not found"):
        split_pdf_file(str(tmp_path / "missing.pdf"), str(tmp_path / "out"))


def test_pdf_program_start_failure_is_reported(qapp, qtbot, tmp_path):
    source = tmp_path / "x.pdf"
    _make_pdf(source, 1)
    broken = tmp_path / "broken_program.py"
    broken.write_text(textwrap.dedent("""
        import definitely_not_an_installed_module  # noqa: F401
        if __name__ == "__main__":
            pass
    """))
    widget = _pdf_widget(qapp)
    widget.state_manager.current_file = str(source)
    widget.launch_program("Broken", str(broken), "Basic Operations")
    qtbot.waitUntil(lambda: "could not start" in widget.status_label.text(), timeout=10_000)
    assert "ModuleNotFoundError" in widget.status_label.text()
    assert "Launched" not in widget.status_label.text()


# --------------------------------------------------------------------------- small tools
def test_checksum_button_names_selected_algorithm(hub):
    _, tool = _tool(hub, "file-checksum")
    assert tool.calc_button.text() == f"Calculate {tool.algorithm_combo.currentText()} Checksum"
    tool.algorithm_combo.setCurrentText("MD5")
    assert tool.calc_button.text() == "Calculate MD5 Checksum"


def test_wrong_password_decrypt_reports_reason(hub, tmp_path, monkeypatch):
    _, tool = _tool(hub, "encrypt-decrypt")
    messages: list[str] = []
    monkeypatch.setattr(tool, "_show_message", lambda title, text, level="info": messages.append(text))

    secret = tmp_path / "secret.txt"
    secret.write_text("top secret")
    tool.selected_files = [str(secret)]
    tool.password_edit.setText("right-password")
    tool._run_file_operation("encrypt")
    encrypted = [p for p in tmp_path.iterdir() if p.name.endswith(".encrypted")]
    assert encrypted

    tool.selected_files = [str(encrypted[0])]
    tool.password_edit.setText("wrong-password")
    tool._run_file_operation("decrypt")
    assert "wrong password" in messages[-1]


def test_file_touch_creation_time_is_read_only_where_unsupported(hub):
    from src.tools.metadata.file_touch import file_touch

    _, tool = _tool(hub, "file-touch")
    if file_touch.creation_time_settable():
        pytest.skip("creation time can be applied on this platform")
    assert tool.creationTimeEdit.isReadOnly()
    assert "read-only" in tool.creationTimeEdit.toolTip()
    assert tool.creationTimeNote.isVisibleTo(tool) or tool.creationTimeNote.text()


def test_privacy_cleaner_results_follow_new_output(hub):
    _, tool = _tool(hub, "privacy-cleaner")
    for number in range(60):
        tool._log(f"line {number}")
    bar = tool.results_text.verticalScrollBar()
    assert bar.maximum() > 0
    assert bar.value() == bar.maximum()


def test_advanced_catalog_label_and_export_default(hub):
    _, tool = _tool(hub, "advanced-catalog")
    assert tool.accessibility_cb.text().count("&&") == 1  # renders as a literal '&'
    assert not tool.open_after_export_cb.isChecked()


@pytest.mark.parametrize(
    "tool_id",
    ["advanced-catalog", "encrypt-decrypt", "secure-delete", "catalog-files", "split-join-files"],
)
def test_tool_layouts_never_squeezed_at_800x600(hub, qtbot, tool_id):
    from PyQt5.QtWidgets import QScrollArea

    window, _ = _tool(hub, tool_id)
    window.resize(800, 600)
    window.show()
    qtbot.waitExposed(window)
    QApplication.processEvents()
    areas = [a for a in window.findChildren(QScrollArea) if a.widget() is not None]
    content = max(areas, key=lambda a: a.widget().minimumSizeHint().height()).widget()
    # Every control keeps at least its minimum size: the content is never
    # smaller than its layout's minimum (it scrolls instead).
    assert content.height() >= content.minimumSizeHint().height()
    assert content.width() >= content.minimumSizeHint().width()


def test_scroll_helper_is_idempotent(qapp):
    from PyQt5.QtWidgets import QLabel, QMainWindow

    from src.gui.scroll_layout import make_central_widget_scrollable

    window = QMainWindow()
    label = QLabel("x")
    window.setCentralWidget(label)
    first = make_central_widget_scrollable(window)
    assert first is not None and first.widget() is label
    assert make_central_widget_scrollable(window) is first
    window.close()


if sys.platform == "win32":  # pragma: no cover - exercised on Windows CI only
    def test_file_touch_sets_creation_time_on_windows(tmp_path):
        from src.tools.metadata.file_touch.file_touch import set_creation_time

        target = tmp_path / "f.txt"
        target.write_text("x")
        set_creation_time(str(target), 1_000_000_000)
        assert int(os.stat(target).st_ctime) == 1_000_000_000
