"""Integration tests for the Advanced Folders ``DirectoryBrowserWidget``.

Moved from ``src/tools/file_management/advanced_folders/gui/tests/`` (component,
accessibility and lifecycle checks) and made hermetic: all directories live in
``tmp_path`` and the browse dialog is never shown.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PyQt5 import sip
from PyQt5.QtCore import QCoreApplication, QEvent, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QFileDialog, QLineEdit

from src.tools.file_management.advanced_folders.gui.constants import (
    Colors,
    Fonts,
    Layout,
    Styles,
)
from src.tools.file_management.advanced_folders.gui import directory_browser
from src.tools.file_management.advanced_folders.gui.directory_browser import (
    DirectoryBrowserWidget,
)


@pytest.fixture
def directories(tmp_path: Path) -> list[Path]:
    dirs = []
    for i in range(3):
        d = tmp_path / f"dir_{i}"
        (d / "subdir1").mkdir(parents=True)
        (d / "subdir2").mkdir()
        (d / "subdir1" / "file1.txt").write_text("test content")
        (d / "file2.txt").write_text("test content")
        dirs.append(d)
    return dirs


class _FakeFileDialog:
    """Stand-in for QFileDialog: never modal, never touches QtProject.conf."""

    Directory = QFileDialog.Directory
    ShowDirsOnly = QFileDialog.ShowDirsOnly
    Accepted = QFileDialog.Accepted
    Rejected = QFileDialog.Rejected
    result = QFileDialog.Rejected
    selected: list[str] = []
    opened_at: list[str] = []

    def __init__(self, parent=None):
        pass

    def setFileMode(self, mode):
        pass

    def setOption(self, option, on=True):
        pass

    def setWindowTitle(self, title):
        pass

    def setDirectory(self, directory):
        type(self).opened_at.append(directory)

    def exec_(self):
        return type(self).result

    def selectedFiles(self):
        return list(type(self).selected)


@pytest.fixture
def fake_dialog(monkeypatch):
    monkeypatch.setattr(directory_browser, "QFileDialog", _FakeFileDialog)
    monkeypatch.setattr(_FakeFileDialog, "result", QFileDialog.Rejected)
    monkeypatch.setattr(_FakeFileDialog, "selected", [])
    monkeypatch.setattr(_FakeFileDialog, "opened_at", [])
    return _FakeFileDialog


@pytest.fixture
def widget(qapp, fake_dialog):
    w = DirectoryBrowserWidget()
    yield w
    w.close()
    w.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _same(a: str | Path, b: str | Path) -> bool:
    return Path(a).resolve() == Path(b).resolve()


class TestDirectoryBrowserWidget:
    def test_initial_state(self, widget):
        for attr in (
            "directory_tree",
            "selected_list",
            "path_edit",
            "add_button",
            "remove_button",
            "browse_button",
        ):
            assert getattr(widget, attr) is not None
        assert widget.get_directory_count() == 0
        assert widget.get_directories() == []
        assert not widget.add_button.isEnabled()

    def test_set_directories_normalises_and_skips_invalid(self, widget, directories, tmp_path):
        widget.set_directories(
            [str(directories[0]), str(directories[1]), str(tmp_path / "missing")]
        )
        selected = widget.get_directories()
        assert len(selected) == 2
        for expected in directories[:2]:
            assert any(_same(expected, s) for s in selected)
        assert widget.selected_list.count() == 2

    def test_add_and_remove_directory(self, widget, directories, tmp_path):
        target = str(directories[0])
        assert widget.add_directory(target) is True
        assert widget.get_directory_count() == 1
        # Duplicates, missing paths and files are rejected.
        assert widget.add_directory(target) is False
        assert widget.add_directory(str(tmp_path / "nonexistent")) is False
        assert widget.add_directory(str(directories[0] / "file2.txt")) is False
        assert widget.get_directory_count() == 1

        assert widget.remove_directory(target) is True
        assert widget.get_directory_count() == 0
        assert widget.remove_directory(target) is False

    def test_path_validation_toggles_add_button(self, widget, directories, tmp_path):
        widget.path_edit.setText(str(directories[0]))
        widget._validate_current_path()
        assert widget.add_button.isEnabled()

        widget.path_edit.setText(str(tmp_path / "nonexistent"))
        widget._validate_current_path()
        assert not widget.add_button.isEnabled()

        widget.path_edit.setText("")
        widget._validate_current_path()
        assert not widget.add_button.isEnabled()

    def test_add_current_directory_from_path_field(self, widget, directories):
        changes: list[list[str]] = []
        widget.directories_changed.connect(changes.append)
        widget.path_edit.setText(str(directories[1]))
        widget._add_current_directory()
        assert widget.get_directory_count() == 1
        assert _same(widget.get_directories()[0], directories[1])
        assert widget.path_edit.text() == ""
        assert len(changes) == 1

    def test_directory_limit(self, widget, directories):
        widget.set_max_directories(2)
        assert widget.add_directory(str(directories[0])) is True
        assert widget.add_directory(str(directories[1])) is True
        assert widget.add_directory(str(directories[2])) is False
        assert widget.get_directory_count() == 2

    def test_max_directories_is_clamped(self, widget):
        widget.set_max_directories(0)
        assert widget.max_directories == 1
        widget.set_max_directories(10_000)
        assert widget.max_directories == 1000

    def test_validate_directories(self, widget, directories):
        widget.add_directory(str(directories[0]))
        assert widget.validate_directories() == []

        widget.clear_directories()
        errors = widget.validate_directories()
        assert errors and any("must be selected" in e for e in errors)

    def test_validate_reports_directory_removed_after_selection(self, widget, directories):
        widget.add_directory(str(directories[2]))
        for child in sorted(directories[2].rglob("*"), reverse=True):
            child.unlink() if child.is_file() else child.rmdir()
        directories[2].rmdir()
        errors = widget.validate_directories()
        assert len(errors) == 1
        assert "does not exist" in errors[0]

    def test_read_only_mode(self, widget):
        widget.set_read_only(True)
        assert widget.path_edit.findChild(QLineEdit).isReadOnly()
        assert not widget.add_button.isEnabled()
        assert not widget.browse_button.isEnabled()
        assert not widget.remove_button.isEnabled()

        widget.set_read_only(False)
        assert widget.browse_button.isEnabled()

    def test_signals(self, widget, directories):
        changes: list[list[str]] = []
        widget.directories_changed.connect(changes.append)

        target = str(directories[0])
        widget.add_directory(target)
        assert len(changes) == 1 and len(changes[0]) == 1
        widget.remove_directory(target)
        assert len(changes) == 2 and changes[-1] == []

    def test_many_directories(self, widget, tmp_path):
        widget.set_max_directories(50)
        for i in range(30):
            d = tmp_path / "many" / f"d{i:02d}"
            d.mkdir(parents=True)
            assert widget.add_directory(str(d)) is True
        assert widget.get_directory_count() == 30
        assert widget.selected_list.count() == 30

    def test_browse_rejected_leaves_state_unchanged(self, widget, fake_dialog):
        widget.browse_button.click()
        QApplication.processEvents()
        assert len(fake_dialog.opened_at) == 1
        assert widget.path_edit.text() == ""
        assert widget.get_directory_count() == 0

    def test_browse_accepted_fills_path_and_validates(self, widget, fake_dialog, directories):
        fake_dialog.result = QFileDialog.Accepted
        fake_dialog.selected = [str(directories[1])]
        widget.path_edit.setText(str(directories[0]))
        widget.browse_button.click()
        QApplication.processEvents()
        # Dialog starts in the directory currently typed in the path field.
        assert fake_dialog.opened_at == [str(directories[0])]
        assert widget.path_edit.text() == str(directories[1])
        assert widget.add_button.isEnabled()


class TestAccessibility:
    def test_accessible_names(self, widget):
        assert widget.accessibleName()
        assert widget.accessibleDescription()
        for child in (
            widget.path_edit,
            widget.selected_list,
            widget.directory_tree,
            widget.add_button,
            widget.remove_button,
            widget.browse_button,
        ):
            assert child.accessibleName() != ""

    def test_keyboard_focus_and_navigation(self, widget, directories):
        widget.show()
        widget.activateWindow()
        QApplication.processEvents()

        widget.add_directory(str(directories[0]))
        widget.selected_list.setFocus()
        QTest.keyClick(widget.selected_list, Qt.Key.Key_Down)
        QApplication.processEvents()
        widget.directory_tree.setFocus()
        QTest.keyClick(widget.directory_tree, Qt.Key.Key_Down)
        QApplication.processEvents()
        assert widget.get_directory_count() == 1

    def test_widget_minimum_sizes(self, widget):
        widget.show()
        button_size = widget.add_button.sizeHint()
        assert button_size.width() >= 32
        assert button_size.height() >= 32
        assert widget.path_edit.sizeHint().height() >= 24


class TestUIConstants:
    def test_colors_are_distinct_hex_values(self):
        for value in (Colors.PRIMARY_BLUE, Colors.BACKGROUND_MAIN, Colors.TEXT_PRIMARY):
            assert value.startswith("#") and len(value) == 7
        assert Colors.PRIMARY_BLUE != Colors.BACKGROUND_MAIN
        assert Colors.TEXT_PRIMARY != Colors.BACKGROUND_MAIN

    def test_fonts(self, qapp):
        assert Fonts.SIZE_NORMAL >= 12
        assert Fonts.SIZE_LARGE > Fonts.SIZE_NORMAL
        assert Fonts.get_font().pointSize() >= 12
        title = Fonts.get_font(Fonts.SIZE_TITLE, Fonts.WEIGHT_BOLD)
        assert title.pointSize() == Fonts.SIZE_TITLE

    def test_layout_and_styles(self):
        assert isinstance(Layout.CONTENT_MARGIN, int) and Layout.CONTENT_MARGIN > 0
        assert isinstance(Layout.SPACING_LARGE, int)
        assert "QPushButton" in Styles.BUTTON_PRIMARY_STYLE
        assert Styles.DIALOG_STYLE.strip()


def test_widget_lifecycle_deletes_cleanly(qapp, fake_dialog):
    for _ in range(10):
        w = DirectoryBrowserWidget()
        w.show()
        QApplication.processEvents()
        w.close()
        w.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert sip.isdeleted(w)
