#!/usr/bin/env python3
"""
Enhanced Clipboard GUI for coreinator

A text clipboard manager:

- History fed by the system clipboard's ``dataChanged`` signal (text only,
  bounded, most recent first, duplicates moved to the top)
- Five named slots that store and restore text to the system clipboard
- Text tools that read from and write back to the clipboard
- Analysis of the current clipboard and of the history

Privacy: history and slots are kept **in memory only** and are discarded when
the window closes.  Content that a password manager marks as concealed
(e.g. ``x-kde-passwordManagerHint``) is not recorded.
"""
from __future__ import annotations

import logging
import sys

from src.rfu import font_tokens
from src.gui.scroll_layout import make_central_widget_scrollable
from src.rfu.localization import bind_literal as _ui_bind
from src.rfu.localization import localized_widget as _ui_widget

from .history import (
    DEFAULT_HISTORY_SIZE,
    SLOT_COUNT,
    TRANSFORMS,
    ClipboardHistory,
    analyze_text,
    is_sensitive,
    preview,
    text_stats,
)

try:
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import (
        QApplication,
        QCheckBox,
        QComboBox,
        QGroupBox,
        QHBoxLayout,
        QLabel,
        QListWidget,
        QListWidgetItem,
        QMainWindow,
        QMessageBox,
        QTabWidget,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )

    from src.gui.components.buttons import PrimaryButton, SecondaryButton
    from src.gui.themes import token
except ImportError:
    print("PyQt5 not available. Please install PyQt5.")
    sys.exit(1)

logger = logging.getLogger(__name__)

PRIVACY_NOTE = (
    "History and slots are kept in memory only and are cleared when this window "
    "closes. They may contain passwords or other secrets you copied."
)
MAX_STATUS_LINES = 200


class EnhancedClipboardGUI(QMainWindow):
    """Main window for Enhanced Clipboard operations."""

    def __init__(self, clipboard=None, parent=None):
        super().__init__(parent)
        _ui_bind(self, 'setWindowTitle', 'Legacy.s40a4e9b6bba23365')
        self.setGeometry(200, 200, 900, 700)

        self.clipboard = clipboard if clipboard is not None else QApplication.clipboard()
        self.history = ClipboardHistory(DEFAULT_HISTORY_SIZE)
        # Backwards-compatible aliases onto the in-memory store.
        self.clipboard_history = self.history.entries
        self.clipboard_slots = self.history.slots
        self._ignore_next_change = False

        # Create central widget and main layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        self.main_layout = QVBoxLayout(central_widget)

        self.init_ui()
        make_central_widget_scrollable(self)
        self._setup_menu_callbacks()
        self._setup_clipboard_monitoring()

    def _setup_menu_callbacks(self):
        """Setup tool-specific menu callbacks."""
        # Basic implementation without full menu manager

    def _setup_clipboard_monitoring(self):
        """Listen for clipboard changes (no polling)."""
        self._monitoring = False
        if self.clipboard is None:
            self.log("System clipboard is not available; history will stay empty.")
            return
        self.clipboard.dataChanged.connect(self.check_clipboard)
        self._monitoring = True

    def show_preferences(self):
        """Show Enhanced Clipboard preferences."""
        QMessageBox.information(
            self,
            "Enhanced Clipboard Preferences",
            "History size and monitoring are set on the Clipboard History tab.\n\n"
            + PRIVACY_NOTE,
        )

    def refresh_view(self):
        """Refresh the clipboard interface."""
        self.update_clipboard_display()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def init_ui(self):
        """Initialize the user interface."""
        header_label = _ui_widget(QLabel, 'Legacy.s180412f16433e3e7', 'setText')
        header_label.setStyleSheet(
            f"""
            QLabel {{

                font-weight: bold;
                color: {token('text_primary')};
                padding: 10px;
                background-color: {token('background')};
                border-radius: 5px;
                margin-bottom: 10px;
            }}
        """
        )
        font_tokens.bind(header_label, "font.toolHeader")
        self.main_layout.addWidget(header_label)

        self.tab_widget = QTabWidget()
        _ui_bind(self.tab_widget, 'setAccessibleName', 'Legacy.s9cdc6a0015fce0d9')
        self.main_layout.addWidget(self.tab_widget)

        self.tab_widget.addTab(self.create_history_tab(), "Clipboard History")
        self.tab_widget.addTab(self.create_slots_tab(), "Clipboard Slots")
        self.tab_widget.addTab(self.create_tools_tab(), "Text Tools")
        self.tab_widget.addTab(self.create_analysis_tab(), "Data Analysis")

        status_group = _ui_widget(QGroupBox, 'Legacy.sab396c3e088bf495', 'setTitle')
        status_layout = QVBoxLayout(status_group)

        self.status_text = QTextEdit()
        _ui_bind(self.status_text, 'setAccessibleName', 'Legacy.sce1cc304e5947214')
        self.status_text.setReadOnly(True)
        self.status_text.setMaximumHeight(100)
        document = self.status_text.document()
        if document is not None:
            document.setMaximumBlockCount(MAX_STATUS_LINES)
        self.status_text.setPlainText(
            "Recording text copied to the clipboard while this window is open.\n"
            + PRIVACY_NOTE
        )
        status_layout.addWidget(self.status_text)

        self.main_layout.addWidget(status_group)

    def create_history_tab(self):
        """Create clipboard history tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        controls_group = _ui_widget(QGroupBox, 'Legacy.s227943f2632a9961', 'setTitle')
        # Two rows: settings, then actions - one row does not fit at 800px.
        controls_rows = QVBoxLayout(controls_group)
        controls_layout = QHBoxLayout()
        actions_layout = QHBoxLayout()
        controls_rows.addLayout(controls_layout)
        controls_rows.addLayout(actions_layout)

        controls_layout.addWidget(_ui_widget(QLabel, 'Legacy.sca7a579109025f6f', 'setText'))
        self.history_size_combo = QComboBox()
        _ui_bind(self.history_size_combo, 'setAccessibleName', 'Legacy.sd9eea3b230ebdd35')
        self.history_size_combo.addItems(["10", "25", "50", "100", "200"])
        self.history_size_combo.setCurrentText(str(DEFAULT_HISTORY_SIZE))
        self.history_size_combo.currentTextChanged.connect(self.set_history_size)
        controls_layout.addWidget(self.history_size_combo)

        self.auto_monitor = _ui_widget(QCheckBox, 'Legacy.s92a82fd61ac4de51', 'setText')
        _ui_bind(self.auto_monitor, 'setAccessibleName', 'Legacy.sbb46f0c65070fa88')
        self.auto_monitor.setMinimumHeight(44)
        self.auto_monitor.setChecked(True)
        controls_layout.addWidget(self.auto_monitor)
        controls_layout.addStretch()

        self.restore_btn = SecondaryButton("Copy Selected to Clipboard")
        self.restore_btn.setAccessibleName("Copy selected history entry to clipboard")
        self.restore_btn.clicked.connect(self.restore_selected)
        actions_layout.addWidget(self.restore_btn)

        self.remove_btn = SecondaryButton("Remove Selected")
        self.remove_btn.setAccessibleName("Remove selected history entry")
        self.remove_btn.clicked.connect(self.remove_selected)
        actions_layout.addWidget(self.remove_btn)

        clear_btn = _ui_widget(SecondaryButton, 'Legacy.s9768be40e9310726', 'setText')
        _ui_bind(clear_btn, 'setAccessibleName', 'Legacy.s9b9f9957ea0cfb31')
        clear_btn.clicked.connect(self.clear_history)
        actions_layout.addWidget(clear_btn)
        self.clear_btn = clear_btn

        actions_layout.addStretch()
        layout.addWidget(controls_group)

        history_group = _ui_widget(QGroupBox, 'Legacy.s7f62794169a71496', 'setTitle')
        history_layout = QVBoxLayout(history_group)
        history_hint = QLabel("Double-click an entry to copy it back to the clipboard.")
        history_hint.setWordWrap(True)
        history_layout.addWidget(history_hint)

        self.history_list = QListWidget()
        _ui_bind(self.history_list, 'setAccessibleName', 'Legacy.s44573977093bfcf2')
        self.history_list.itemDoubleClicked.connect(self.restore_from_history)
        history_layout.addWidget(self.history_list)

        layout.addWidget(history_group)
        return tab

    def create_slots_tab(self):
        """Create clipboard slots tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        controls_group = _ui_widget(QGroupBox, 'Legacy.s2d16469b4155a640', 'setTitle')
        controls_layout = QVBoxLayout(controls_group)
        slots_hint = QLabel(
            "Save stores the current clipboard text; Restore puts it back on the clipboard."
        )
        slots_hint.setWordWrap(True)
        controls_layout.addWidget(slots_hint)

        slot_buttons_layout = QHBoxLayout()
        for i in range(1, SLOT_COUNT + 1):
            slot_btn = SecondaryButton(f"Save {i}")
            slot_btn.setAccessibleName(f"Save clipboard to slot {i}")
            slot_btn.clicked.connect(lambda checked, slot=i: self.save_to_slot(slot))
            slot_buttons_layout.addWidget(slot_btn)
        controls_layout.addLayout(slot_buttons_layout)

        restore_buttons_layout = QHBoxLayout()
        for i in range(1, SLOT_COUNT + 1):
            restore_btn = SecondaryButton(f"Restore {i}")
            restore_btn.setAccessibleName(f"Restore slot {i} to clipboard")
            restore_btn.clicked.connect(
                lambda checked, slot=i: self.restore_from_slot(slot)
            )
            restore_buttons_layout.addWidget(restore_btn)
        controls_layout.addLayout(restore_buttons_layout)
        layout.addWidget(controls_group)

        slots_display_group = _ui_widget(QGroupBox, 'Legacy.sb6008823960b5142', 'setTitle')
        slots_display_layout = QVBoxLayout(slots_display_group)

        self.slots_list = QListWidget()
        _ui_bind(self.slots_list, 'setAccessibleName', 'Legacy.sdd8586d6b867cc4b')
        slots_display_layout.addWidget(self.slots_list)

        layout.addWidget(slots_display_group)
        layout.addStretch()

        self.update_slots_display()
        return tab

    def create_tools_tab(self):
        """Create text tools tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        tools_group = _ui_widget(QGroupBox, 'Legacy.sc5bc62918f0e31c2', 'setTitle')
        tools_layout = QVBoxLayout(tools_group)

        io_layout = QHBoxLayout()
        load_btn = PrimaryButton("Load from Clipboard")
        load_btn.setAccessibleName("Load clipboard text into the editor")
        load_btn.clicked.connect(self.load_from_clipboard)
        io_layout.addWidget(load_btn)
        copy_btn = SecondaryButton("Copy to Clipboard")
        copy_btn.setAccessibleName("Copy editor text to the clipboard")
        copy_btn.clicked.connect(self.copy_text_to_clipboard)
        io_layout.addWidget(copy_btn)
        self.write_back = QCheckBox("Write results to clipboard")
        self.write_back.setAccessibleName("Write tool results back to the clipboard")
        self.write_back.setChecked(True)
        io_layout.addWidget(self.write_back)
        io_layout.addStretch()
        tools_layout.addLayout(io_layout)

        self.text_input = QTextEdit()
        _ui_bind(self.text_input, 'setAccessibleName', 'Legacy.see5e959843ee6361')
        _ui_bind(self.text_input, 'setPlaceholderText', 'Legacy.s06b075e38bcf03b6')
        self.text_input.setAcceptRichText(False)
        tools_layout.addWidget(self.text_input)

        button_layout = QHBoxLayout()
        for key, a11y, slot in (
            ('Legacy.s9755f224ef93f473', 'Legacy.s4057847e3b65b959', self.convert_uppercase),
            ('Legacy.s46ede93b09bfe7da', 'Legacy.sfbb7deb2d599740d', self.convert_lowercase),
            ('Legacy.sc897dd8675beb83d', 'Legacy.s71409a921d974f85', self.convert_title_case),
            ('Legacy.s57ed52fec0022785', 'Legacy.sfa28a17072b6a002', self.remove_spaces),
        ):
            btn = _ui_widget(SecondaryButton, key, 'setText')
            _ui_bind(btn, 'setAccessibleName', a11y)
            btn.clicked.connect(slot)
            button_layout.addWidget(btn)
        tools_layout.addLayout(button_layout)

        button_layout2 = QHBoxLayout()
        for key, a11y, slot in (
            ('Legacy.s8c2b6be7d5648df7', 'Legacy.s0d00fb39d8bf7b1d', self.remove_empty_lines),
            ('Legacy.s23d721936c061094', 'Legacy.sb59eb4fd5f2085ed', self.sort_lines),
            ('Legacy.sdfe17006f6a23250', 'Legacy.se962b9311dbf0b9f', self.show_word_count),
        ):
            btn = _ui_widget(SecondaryButton, key, 'setText')
            _ui_bind(btn, 'setAccessibleName', a11y)
            btn.clicked.connect(slot)
            button_layout2.addWidget(btn)
        tools_layout.addLayout(button_layout2)

        self.stats_label = QLabel("")
        self.stats_label.setAccessibleName("Text statistics")
        tools_layout.addWidget(self.stats_label)

        layout.addWidget(tools_group)
        layout.addStretch()
        return tab

    def create_analysis_tab(self):
        """Create data analysis tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        analysis_group = _ui_widget(QGroupBox, 'Legacy.s8d91f51bb54b0fd9', 'setTitle')
        analysis_layout = QVBoxLayout(analysis_group)

        button_layout = QHBoxLayout()

        analyze_btn = _ui_widget(PrimaryButton, 'Legacy.s39eaab89f06e023d', 'setText')
        _ui_bind(analyze_btn, 'setAccessibleName', 'Legacy.s7827e82e768e8f93')
        analyze_btn.clicked.connect(self.analyze_clipboard)
        button_layout.addWidget(analyze_btn)

        history_stats_btn = _ui_widget(SecondaryButton, 'Legacy.s5615ca3812cc0f62', 'setText')
        _ui_bind(history_stats_btn, 'setAccessibleName', 'Legacy.s86c66dc9a801b687')
        history_stats_btn.clicked.connect(self.show_history_stats)
        button_layout.addWidget(history_stats_btn)

        data_types_btn = _ui_widget(SecondaryButton, 'Legacy.s496ce08a18ab7451', 'setText')
        _ui_bind(data_types_btn, 'setAccessibleName', 'Legacy.s8dccf0057e817846')
        data_types_btn.clicked.connect(self.show_data_types)
        button_layout.addWidget(data_types_btn)

        analysis_layout.addLayout(button_layout)

        self.analysis_results = QTextEdit()
        _ui_bind(self.analysis_results, 'setAccessibleName', 'Legacy.sb36dbb13041fa18a')
        self.analysis_results.setReadOnly(True)
        self.analysis_results.setPlainText(
            "Clipboard analysis results will appear here.\n"
            "Click 'Analyze Current Clipboard' to start."
        )
        analysis_layout.addWidget(self.analysis_results)

        layout.addWidget(analysis_group)
        return tab

    # ------------------------------------------------------------------
    # Clipboard access
    # ------------------------------------------------------------------

    def log(self, message: str) -> None:
        self.status_text.append(message)

    def _clipboard_formats(self) -> list[str]:
        if self.clipboard is None:
            return []
        mime = self.clipboard.mimeData()
        return list(mime.formats()) if mime is not None else []

    def clipboard_text(self) -> str:
        if self.clipboard is None:
            return ""
        return str(self.clipboard.text() or "")

    def set_clipboard_text(self, text: str, *, record: bool = True) -> bool:
        """Put *text* on the system clipboard."""
        if self.clipboard is None:
            self.log("System clipboard is not available.")
            return False
        # Suppress our own synchronous dataChanged and record explicitly, so the
        # history is right even where the signal arrives late or not at all.
        self._ignore_next_change = True
        try:
            self.clipboard.setText(text)
        finally:
            self._ignore_next_change = False
        if record and self.auto_monitor.isChecked():
            self._record(text)
        return True

    def _record(self, text: str) -> None:
        if self.history.add(text):
            self.update_history_display()

    def check_clipboard(self):
        """Handle a clipboard change: record new text in the history."""
        if self._ignore_next_change or not self.auto_monitor.isChecked():
            return
        if is_sensitive(self._clipboard_formats()):
            self.log("Clipboard content marked as concealed by its source; not recorded.")
            return
        text = self.clipboard_text()
        if not text:
            return
        self._record(text)

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------

    def set_history_size(self, value) -> None:
        try:
            size = int(value)
        except (TypeError, ValueError):
            return
        self.history.set_max_size(size)
        self.update_history_display()

    def update_history_display(self) -> None:
        self.history_list.clear()
        for text in self.history.entries:
            item = QListWidgetItem(f"{preview(text)}  [{len(text)} chars]")
            item.setData(Qt.ItemDataRole.UserRole, text)
            item.setToolTip(text[:500])
            self.history_list.addItem(item)

    def clear_history(self):
        """Clear clipboard history (the system clipboard is left alone)."""
        self.history.clear()
        self.update_history_display()
        self.log("Clipboard history cleared.")

    def _item_text(self, item) -> str | None:
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return str(value) if value is not None else None

    def restore_from_history(self, item):
        """Copy a history entry back to the system clipboard."""
        text = self._item_text(item)
        if text is None:
            return False
        if self.set_clipboard_text(text):
            self.log(f"Copied to clipboard from history: {preview(text, 50)}")
            return True
        return False

    def restore_selected(self):
        item = self.history_list.currentItem()
        if item is None:
            self.log("Select a history entry first.")
            return False
        return self.restore_from_history(item)

    def remove_selected(self):
        row = self.history_list.currentRow()
        if row < 0:
            self.log("Select a history entry first.")
            return False
        self.history.remove(row)
        self.update_history_display()
        self.log("History entry removed.")
        return True

    # ------------------------------------------------------------------
    # Slots
    # ------------------------------------------------------------------

    def save_to_slot(self, slot_number):
        """Save the current clipboard text to a slot."""
        text = self.clipboard_text()
        if not text:
            self.log(f"The clipboard has no text; slot {slot_number} was not changed.")
            return False
        self.history.store_slot(slot_number, text)
        self.update_slots_display()
        self.log(f"Saved clipboard text to slot {slot_number}: {preview(text, 50)}")
        return True

    def restore_from_slot(self, slot_number):
        """Copy a slot's text to the system clipboard."""
        text = self.history.slot(slot_number)
        if text is None:
            self.log(f"Slot {slot_number} is empty.")
            return False
        if self.set_clipboard_text(text):
            self.log(f"Restored slot {slot_number} to the clipboard.")
            return True
        return False

    def update_slots_display(self):
        """Update the slots display list."""
        self.slots_list.clear()
        for i in range(1, SLOT_COUNT + 1):
            text = self.history.slot(i)
            label = f"Slot {i}: {preview(text, 70)}" if text else f"Slot {i}: (empty)"
            self.slots_list.addItem(QListWidgetItem(label))

    def update_clipboard_display(self):
        """Update all clipboard displays."""
        self.update_history_display()
        self.update_slots_display()

    # ------------------------------------------------------------------
    # Text tools
    # ------------------------------------------------------------------

    def load_from_clipboard(self):
        text = self.clipboard_text()
        if not text:
            self.log("The clipboard has no text to load.")
            return False
        self.text_input.setPlainText(text)
        self.log("Loaded clipboard text into the editor.")
        return True

    def copy_text_to_clipboard(self):
        text = self.text_input.toPlainText()
        if not text:
            self.log("The editor is empty; nothing copied.")
            return False
        if self.set_clipboard_text(text):
            self.log("Editor text copied to the clipboard.")
            return True
        return False

    def _source_text(self) -> str:
        """Editor text, or the clipboard text when the editor is empty."""
        text = self.text_input.toPlainText()
        if not text:
            text = self.clipboard_text()
            if text:
                self.log("Editor was empty; using the clipboard text.")
        return text

    def apply_transform(self, name: str) -> str | None:
        func, message = TRANSFORMS[name]
        text = self._source_text()
        if not text:
            self.log("No text to change: type in the editor or copy some text first.")
            return None
        result = func(text)
        self.text_input.setPlainText(result)
        if self.write_back.isChecked() and self.set_clipboard_text(result):
            message += " and copied to the clipboard"
        self.log(message)
        return result

    def convert_uppercase(self):
        """Convert text to uppercase."""
        return self.apply_transform("upper")

    def convert_lowercase(self):
        """Convert text to lowercase."""
        return self.apply_transform("lower")

    def convert_title_case(self):
        """Convert text to title case."""
        return self.apply_transform("title")

    def remove_spaces(self):
        """Remove all spaces from text."""
        return self.apply_transform("remove_spaces")

    def remove_empty_lines(self):
        """Remove empty lines from text."""
        return self.apply_transform("remove_empty_lines")

    def sort_lines(self):
        """Sort lines alphabetically."""
        return self.apply_transform("sort_lines")

    def show_word_count(self):
        """Show character/word/line counts for the editor (or clipboard) text."""
        stats = text_stats(self._source_text())
        message = (
            f"Characters: {stats['characters']}   Words: {stats['words']}   "
            f"Lines: {stats['lines']}"
        )
        self.stats_label.setText(message)
        self.log(message)
        return stats

    # ------------------------------------------------------------------
    # Analysis
    # ------------------------------------------------------------------

    def analyze_clipboard(self):
        """Analyze current clipboard content."""
        lines = ["=== Clipboard Analysis ==="]
        formats = self._clipboard_formats()
        text = self.clipboard_text()
        if is_sensitive(formats):
            lines.append("The clipboard source marked this content as concealed.")
        if text:
            lines.extend(analyze_text(text))
        elif formats:
            lines.append("The clipboard holds no text. Formats present:")
            lines.extend(f"  {fmt}" for fmt in formats)
        else:
            lines.append("The clipboard is empty.")
        self.analysis_results.setPlainText("\n".join(lines))
        return lines

    def show_history_stats(self):
        """Show clipboard history statistics."""
        lines = ["=== History Statistics ===", *self.history.stats()]
        self.analysis_results.setPlainText("\n".join(lines))
        return lines

    def show_data_types(self):
        """List the formats currently on the clipboard with their sizes."""
        lines = ["=== Data Types Report ==="]
        mime = self.clipboard.mimeData() if self.clipboard is not None else None
        formats = list(mime.formats()) if mime is not None else []
        if not formats:
            lines.append("The clipboard is empty.")
        else:
            for fmt in formats[:50]:
                size = mime.data(fmt).size() if mime is not None else 0
                lines.append(f"{fmt}: {size} bytes")
            if mime is not None:
                lines.append("")
                lines.append(f"Has text: {'yes' if mime.hasText() else 'no'}")
                lines.append(f"Has HTML: {'yes' if mime.hasHtml() else 'no'}")
                lines.append(f"Has image: {'yes' if mime.hasImage() else 'no'}")
                lines.append(f"Has URLs/files: {'yes' if mime.hasUrls() else 'no'}")
        lines.append("")
        lines.append("Only text is recorded in the history.")
        self.analysis_results.setPlainText("\n".join(lines))
        return lines

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def closeEvent(self, event):
        """Stop listening and forget everything recorded in this session."""
        if self._monitoring and self.clipboard is not None:
            try:
                self.clipboard.dataChanged.disconnect(self.check_clipboard)
            except TypeError:
                logger.debug("Clipboard signal already disconnected", exc_info=True)
            self._monitoring = False
        self.history.clear_all()
        self.update_clipboard_display()
        super().closeEvent(event)


def main():
    """Main function for standalone execution."""
    app = QApplication(sys.argv)
    window = EnhancedClipboardGUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
