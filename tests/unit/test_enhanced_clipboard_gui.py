"""GUI tests for Enhanced Clipboard driving the real QClipboard (offscreen).

QClipboard works for text under QT_QPA_PLATFORM=offscreen and emits
``dataChanged`` synchronously; a fake clipboard object is also injected to
check the window does not depend on QApplication's clipboard.
"""

from __future__ import annotations

import pytest
from PyQt5.QtCore import QMimeData, QObject, Qt, pyqtSignal
from PyQt5.QtGui import QImage
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from src.tools.system.enhanced_clipboard import enhanced_clipboard_gui as gui_module
from src.tools.system.enhanced_clipboard.enhanced_clipboard_gui import EnhancedClipboardGUI

PLACEHOLDER_PHRASES = ("ready for implementation", "implementation ready", "content preview")


@pytest.fixture
def clipboard(qapp):
    cb = QApplication.clipboard()
    cb.clear()
    QTest.qWait(0)
    yield cb
    cb.clear()


@pytest.fixture
def window(clipboard):
    win = EnhancedClipboardGUI()
    yield win
    win.close()
    win.deleteLater()
    QTest.qWait(0)


def _copy(clipboard, text):
    clipboard.setText(text)
    QTest.qWait(0)


def _rows(win):
    return [win.history_list.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(win.history_list.count())]


def test_history_is_fed_by_clipboard_changes(window, clipboard):
    _copy(clipboard, "first")
    _copy(clipboard, "second")
    _copy(clipboard, "second")  # consecutive duplicate
    assert window.history.entries == ["second", "first"]
    assert _rows(window) == ["second", "first"]
    assert "[6 chars]" in window.history_list.item(0).text()


def test_existing_clipboard_is_not_recorded_on_open(clipboard):
    _copy(clipboard, "copied before the tool opened")
    win = EnhancedClipboardGUI()
    try:
        assert win.history.entries == []
    finally:
        win.close()


def test_history_size_limit_from_combo(window, clipboard):
    window.history_size_combo.setCurrentText("10")
    for i in range(15):
        _copy(clipboard, f"entry {i}")
    assert len(window.history.entries) == 10
    assert window.history_list.count() == 10
    assert window.history.entries[0] == "entry 14"


def test_auto_monitor_off_ignores_changes(window, clipboard):
    window.auto_monitor.setChecked(False)
    _copy(clipboard, "secret")
    assert window.history.entries == []


def test_concealed_and_non_text_content_is_not_recorded(window, clipboard):
    mime = QMimeData()
    mime.setText("hunter2")
    mime.setData("x-kde-passwordManagerHint", b"secret")
    clipboard.setMimeData(mime)
    QTest.qWait(0)
    assert window.history.entries == []
    assert "concealed" in window.status_text.toPlainText()

    image = QImage(4, 4, QImage.Format_RGB32)
    clipboard.setImage(image)
    QTest.qWait(0)
    assert window.history.entries == []


def test_restore_from_history_sets_system_clipboard(window, clipboard):
    _copy(clipboard, "alpha")
    _copy(clipboard, "beta")
    item = window.history_list.item(1)
    assert window.restore_from_history(item) is True
    assert clipboard.text() == "alpha"
    assert window.history.entries == ["alpha", "beta"]  # moved to the top, not duplicated

    window.history_list.setCurrentRow(1)
    assert window.restore_selected() is True
    assert clipboard.text() == "beta"


def test_restore_selected_requires_selection(window):
    assert window.restore_selected() is False
    assert window.remove_selected() is False
    assert "Select a history entry" in window.status_text.toPlainText()


def test_remove_selected_and_clear_history(window, clipboard):
    for text in ("a", "b", "c"):
        _copy(clipboard, text)
    window.history_list.setCurrentRow(0)
    assert window.remove_selected() is True
    assert window.history.entries == ["b", "a"]
    window.clear_history()
    assert window.history.entries == [] and window.history_list.count() == 0
    assert clipboard.text() == "c"  # clearing history leaves the clipboard alone


def test_slots_store_and_restore_text(window, clipboard):
    _copy(clipboard, "slot one text")
    assert window.save_to_slot(1) is True
    _copy(clipboard, "something else")
    assert window.restore_from_slot(1) is True
    assert clipboard.text() == "slot one text"
    assert window.slots_list.item(0).text() == "Slot 1: slot one text"
    assert window.slots_list.item(1).text() == "Slot 2: (empty)"
    assert window.restore_from_slot(2) is False
    assert "Slot 2 is empty" in window.status_text.toPlainText()


def test_save_slot_without_text_does_not_change_slot(window, clipboard):
    clipboard.clear()
    assert window.save_to_slot(3) is False
    assert window.history.slot(3) is None


def test_text_tools_write_back_to_clipboard(window, clipboard):
    window.text_input.setPlainText("hello world")
    assert window.convert_uppercase() == "HELLO WORLD"
    assert clipboard.text() == "HELLO WORLD"
    assert window.history.entries[0] == "HELLO WORLD"
    assert window.convert_title_case() == "Hello World"
    assert window.remove_spaces() == "HelloWorld"
    assert clipboard.text() == "HelloWorld"


def test_text_tools_use_clipboard_when_editor_empty(window, clipboard):
    _copy(clipboard, "b\n\na\n")
    assert window.sort_lines() == "\n\na\nb"
    assert window.remove_empty_lines() == "a\nb"
    assert clipboard.text() == "a\nb"
    window.text_input.clear()
    clipboard.clear()
    assert window.convert_lowercase() is None
    assert "No text to change" in window.status_text.toPlainText()


def test_write_back_can_be_disabled(window, clipboard):
    _copy(clipboard, "original")
    window.write_back.setChecked(False)
    window.text_input.setPlainText("edit me")
    window.convert_uppercase()
    assert window.text_input.toPlainText() == "EDIT ME"
    assert clipboard.text() == "original"


def test_load_and_copy_buttons(window, clipboard):
    assert window.copy_text_to_clipboard() is False
    assert window.load_from_clipboard() is False
    _copy(clipboard, "from clipboard")
    assert window.load_from_clipboard() is True
    assert window.text_input.toPlainText() == "from clipboard"
    window.text_input.setPlainText("to clipboard")
    assert window.copy_text_to_clipboard() is True
    assert clipboard.text() == "to clipboard"


def test_word_count_is_shown_without_modal(window):
    window.text_input.setPlainText("one two\nthree")
    stats = window.show_word_count()
    assert stats == {"characters": 13, "words": 3, "lines": 2}
    assert "Words: 3" in window.stats_label.text()


def test_analysis_reports_real_content(window, clipboard):
    _copy(clipboard, "https://example.org")
    lines = "\n".join(window.analyze_clipboard())
    assert "Kind: URL" in lines
    window.history.add("https://example.org")
    assert "Entries: 1" in "\n".join(window.show_history_stats())
    report = "\n".join(window.show_data_types())
    assert "text/plain" in report and "Has text: yes" in report
    clipboard.clear()
    assert "The clipboard is empty." in "\n".join(window.analyze_clipboard())
    assert "The clipboard is empty." in "\n".join(window.show_data_types())
    clipboard.setImage(QImage(2, 2, QImage.Format_RGB32))
    assert "holds no text" in "\n".join(window.analyze_clipboard())


def test_close_forgets_history_and_stops_listening(window, clipboard):
    _copy(clipboard, "remember me")
    window.save_to_slot(1)
    window.close()
    assert window.history.entries == [] and window.history.slot(1) is None
    _copy(clipboard, "after close")
    assert window.history.entries == []


def test_privacy_note_and_no_placeholders(window):
    status = window.status_text.toPlainText()
    assert "memory only" in status and "secrets" in status
    source = open(gui_module.__file__, encoding="utf-8").read().lower()
    for phrase in PLACEHOLDER_PHRASES:
        assert phrase not in source
    assert "QTimer" not in open(gui_module.__file__, encoding="utf-8").read()


class FakeClipboard(QObject):
    dataChanged = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._mime = QMimeData()

    def text(self):
        return self._mime.text()

    def setText(self, text):
        self._mime = QMimeData()
        self._mime.setText(text)
        self.dataChanged.emit()

    def mimeData(self):
        return self._mime


def test_injected_clipboard_object(qapp):
    fake = FakeClipboard()
    win = EnhancedClipboardGUI(clipboard=fake)
    try:
        fake.setText("injected")
        assert win.history.entries == ["injected"]
        win.text_input.setPlainText("x y")
        win.remove_spaces()
        assert fake.text() == "xy"
        assert win.history.entries == ["xy", "injected"]
    finally:
        win.close()
