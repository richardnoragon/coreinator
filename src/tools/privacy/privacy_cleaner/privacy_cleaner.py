#!/usr/bin/env python3
"""
Privacy Cleaner GUI for coreinator

What it does (and only that):

- **Browser data**: cookies, browsing history, download history (the list,
  not the files) via the Privacy Tools engines, and known browser cache
  directories.  Refuses while a browser runs, previews, asks for
  confirmation and can back up each database first.  Saved passwords are
  never touched.
- **System**: old temporary files of the current user (age threshold,
  no symlink following, in-use files kept) and emptying the user's trash.
  Log-file and registry cleanup are not supported here.
- **Metadata scrubber**: lossless JPEG/PNG metadata removal, atomic writes.
- **Secure wipe**: Single (1 random pass), Triple (3 random passes) or
  DoD 5220.22-M (zeros, ones, random) overwrite before deletion.

Every destructive action previews what it will do and asks for confirmation
through :meth:`PrivacyCleanerGUI._confirm`; in headless runs that
confirmation is declined without blocking (tests monkeypatch it).
"""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.core.runtime_env import interactive_dialogs_allowed
from src.core.security_preferences import privacy_temp_min_age_hours
from src.rfu import font_tokens
from src.rfu.localization import bind_literal as _ui_bind
from src.rfu.localization import localized_widget as _ui_widget
from src.tools.privacy.privacy_cleaner import cleaner_engine as engine
from src.tools.privacy.privacy_tools.core.browser_detector import BrowserDetector
from src.tools.privacy.privacy_tools.core.platform_utils import PlatformUtils
from src.tools.privacy.privacy_tools.core.privacy_base import (
    PrivacyOperationResult,
    PrivacyToolBase,
)
from src.tools.privacy.privacy_tools.tools.delete_cookies import DeleteCookiesTool
from src.tools.privacy.privacy_tools.tools.delete_downloads import DeleteDownloadsTool
from src.tools.privacy.privacy_tools.tools.delete_history import DeleteHistoryTool
from src.tools.privacy.privacy_tools.tools.secure_empty_trash import SecureEmptyTrashTool

# String constant to avoid duplication (SonarQube S1192)
PRIVACY_CLEANER_TEXT = "Privacy Cleaner"
SECURE_WIPE_LABEL = "Secure Wipe"
BROWSER_CLEANUP_TITLE = "Browser Cleanup"
SYSTEM_CLEANUP_TITLE = "System Cleanup"
NOT_SUPPORTED_SUFFIX = " — not supported here"

try:
    from PyQt5.QtWidgets import (
        QApplication,
        QCheckBox,
        QFileDialog,
        QFrame,
        QGroupBox,
        QHBoxLayout,
        QLabel,
        QMainWindow,
        QMessageBox,
        QRadioButton,
        QScrollArea,
        QSpinBox,
        QTabWidget,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )

    from src.gui.components.buttons import PrimaryButton, SecondaryButton
    from src.gui.components.loading_indicator import LoadingIndicator
    from src.gui.themes import token
except ImportError:
    print("PyQt5 not available. Please install PyQt5.")
    sys.exit(1)


logger = logging.getLogger(__name__)

#: Browser data categories handled by a database engine: key -> (label, engine class)
BROWSER_DB_CATEGORIES: dict[str, tuple[str, Callable[[], PrivacyToolBase]]] = {
    "downloads": ("Download history", DeleteDownloadsTool),
    "history": ("Browsing history", DeleteHistoryTool),
    "cookies": ("Cookies", DeleteCookiesTool),
}

PASSWORDS_NOT_SUPPORTED = (
    "Saved passwords are never deleted by this tool: they are encrypted, tied to "
    "your browser account/keychain and cannot be restored. Use the browser's own "
    "password manager to remove them."
)


def _checkbox(text: str, accessible: str | None = None, *, checked: bool = False) -> QCheckBox:
    box = QCheckBox(text)
    box.setAccessibleName(accessible or text)
    box.setMinimumHeight(44)
    box.setChecked(checked)
    return box


def _scrollable(page: QWidget, *pinned: QWidget) -> QWidget:
    """Wrap a tab page in a frameless, resizable scroll area.

    *pinned* widgets (the tab's action buttons) are moved into a row below the
    scroll area so they stay visible however far the options scroll.
    """
    container = QWidget()
    column = QVBoxLayout(container)
    column.setContentsMargins(0, 0, 0, 0)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setWidget(page)
    column.addWidget(area, 1)
    if pinned:
        row = QHBoxLayout()
        row.setContentsMargins(9, 0, 9, 6)
        for widget in pinned:
            row.addWidget(widget)
        column.addLayout(row)
    return container


def _unsupported(box: QCheckBox, reason: str) -> None:
    """Show an option that exists elsewhere but is honestly unavailable here."""
    box.setChecked(False)
    box.setEnabled(False)
    box.setToolTip(reason)


class PrivacyCleanerGUI(QMainWindow):
    """Main window for Privacy Cleaner operations."""

    def __init__(self):
        super().__init__()
        _ui_bind(self, 'setWindowTitle', 'Legacy.s1de9c2bac30947e4')
        self.setGeometry(200, 200, 900, 700)
        self.selected_scrub_files: list[str] = []
        self.selected_wipe_files: list[str] = []
        self.last_browser_backups: list[Path] = []

        # Create central widget and main layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        self.main_layout = QVBoxLayout(central_widget)

        self.init_ui()
        self._setup_menu_callbacks()

    # ------------------------------------------------------------ dialogs/log
    def _setup_menu_callbacks(self):
        """Setup tool-specific menu callbacks."""
        # Basic implementation without full menu manager

    results_text: QTextEdit

    def _log(self, text: str) -> None:
        self.results_text.append(text)
        # Keep the newest output in view (the welcome text is at the top).
        bar = self.results_text.verticalScrollBar()
        if bar is not None:
            bar.setValue(bar.maximum())
        logger.info("%s", text)

    def _notify(self, title: str, text: str, *, warning: bool = False) -> None:
        """Show a message box in interactive sessions; log only when headless."""
        if not interactive_dialogs_allowed():
            logger.info("Headless mode: %s — %s", title, text)
            return
        if warning:
            QMessageBox.warning(self, title, text)
        else:
            QMessageBox.information(self, title, text)

    def _confirm(self, title: str, text: str) -> bool:
        """Ask before a destructive action. Headless runs decline at once."""
        if not interactive_dialogs_allowed():
            self._log(f"{title}: confirmation required — declined automatically (headless mode).")
            return False
        reply = QMessageBox.question(
            self, title, text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        return bool(reply == QMessageBox.Yes)

    def show_preferences(self):
        """Explain the settings this tool actually has."""
        self._notify(
            "Privacy Cleaner Preferences",
            "Settings live on each tab:\n\n"
            "• Browser: data categories and 'back up databases first'\n"
            "• System: temp-file age threshold\n"
            "• Secure wipe: overwrite level\n\n"
            "There are no schedules or background cleanups.",
        )

    def refresh_view(self):
        """Refresh the privacy cleaner interface (no destructive action)."""
        self._log("\n=== Refreshing Interface ===")
        self._log("Ready. Use Preview on a tab to see what would be cleaned.")

    # --------------------------------------------------------------------- UI
    def init_ui(self):
        """Initialize the user interface."""
        header_label = _ui_widget(QLabel, 'Legacy.s1acf7b323e8cb4c3', 'setText')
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

        tab_widget = QTabWidget()
        _ui_bind(tab_widget, 'setAccessibleName', 'Legacy.s4dd00468800a9c8e')
        self.main_layout.addWidget(tab_widget)
        # Each tab scrolls on its own, so the results pane below always keeps
        # enough height to show new output at the default window size.
        # The action buttons stay pinned below each tab's scroll area.
        browser_tab = self.create_browser_cleanup_tab()
        tab_widget.addTab(
            _scrollable(browser_tab, self.preview_browser_button, self.cleanup_browser_button),
            BROWSER_CLEANUP_TITLE,
        )
        system_tab = self.create_system_cleanup_tab()
        tab_widget.addTab(
            _scrollable(system_tab, self.preview_system_button, self.cleanup_system_button),
            SYSTEM_CLEANUP_TITLE,
        )
        metadata_tab = self.create_metadata_scrubber_tab()
        tab_widget.addTab(_scrollable(metadata_tab, self.scrub_button), "Metadata Scrubber")
        wipe_tab = self.create_secure_wipe_tab()
        tab_widget.addTab(_scrollable(wipe_tab, self.wipe_button), SECURE_WIPE_LABEL)

        results_group = _ui_widget(QGroupBox, 'Legacy.sf2b830dd643579f6', 'setTitle')
        results_layout = QVBoxLayout(results_group)
        self.results_text = QTextEdit()
        _ui_bind(self.results_text, 'setAccessibleName', 'Legacy.s1d1a13623b885f7f')
        self.results_text.setReadOnly(True)
        self.results_text.setPlainText(
            "Privacy Cleaner ready. Every cleanup shows a preview and asks for "
            "confirmation before anything is deleted.\n\n"
            "Available:\n"
            "• Browser cookies, history, download history and cache "
            "(browsers must be closed; saved passwords are never touched)\n"
            "• Old temporary files of your user account, and emptying your trash\n"
            "• Lossless metadata removal from JPEG and PNG images\n"
            "• Secure overwrite-then-delete of selected files\n\n"
            "Not supported here: log-file cleanup, registry cleanup, metadata of "
            "documents/audio/video."
        )
        self.results_text.setMinimumHeight(140)
        results_layout.addWidget(self.results_text)
        self.main_layout.addWidget(results_group)

        self.progress_bar = LoadingIndicator(parent=self, message="Working...")
        self.main_layout.addWidget(self.progress_bar)

    def _button_row(self, layout: QVBoxLayout, preview_slot, run_button) -> SecondaryButton:
        row = QHBoxLayout()
        preview_btn = SecondaryButton("Preview")
        preview_btn.setAccessibleName("Preview without deleting")
        preview_btn.clicked.connect(preview_slot)
        row.addWidget(preview_btn)
        row.addWidget(run_button)
        layout.addLayout(row)
        return preview_btn

    def create_browser_cleanup_tab(self):
        """Create browser cleanup tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        browser_group = _ui_widget(QGroupBox, 'Legacy.s70d1bc4d139f4339', 'setTitle')
        browser_layout = QVBoxLayout(browser_group)

        self.clear_cookies = _checkbox("Cookies", "Clear browser cookies", checked=True)
        self.clear_cache = _checkbox("Cache (known cache folders only)", "Clear browser cache",
                                     checked=True)
        self.clear_history = _checkbox("Browsing history", "Clear browsing history")
        self.clear_downloads = _checkbox(
            "Download history (the list only; downloaded files are kept)",
            "Clear download history",
        )
        self.clear_passwords = _checkbox("Saved passwords" + NOT_SUPPORTED_SUFFIX,
                                         "Saved passwords are not cleared")
        _unsupported(self.clear_passwords, PASSWORDS_NOT_SUPPORTED)
        for box in (self.clear_cookies, self.clear_cache, self.clear_history,
                    self.clear_downloads, self.clear_passwords):
            browser_layout.addWidget(box)
        passwords_note = QLabel(PASSWORDS_NOT_SUPPORTED)
        passwords_note.setWordWrap(True)
        browser_layout.addWidget(passwords_note)

        self.backup_browser_data = _checkbox(
            "Back up each browser database before changing it", checked=True
        )
        browser_layout.addWidget(self.backup_browser_data)
        close_note = QLabel(
            "Close the browsers first — cleanup is refused while a browser is running. "
            "Firefox keeps downloads inside its history, so clearing Firefox history "
            "also clears its download list."
        )
        close_note.setWordWrap(True)
        browser_layout.addWidget(close_note)

        self.cleanup_browser_button = _ui_widget(PrimaryButton, 'Legacy.sac71b5d71fa8ff2c', 'setText')
        _ui_bind(self.cleanup_browser_button, 'setAccessibleName', 'Legacy.s7f1b22556b38c6e8')
        self.cleanup_browser_button.clicked.connect(self.cleanup_browser_data)
        self.preview_browser_button = self._button_row(
            browser_layout, self.preview_browser_data, self.cleanup_browser_button
        )

        layout.addWidget(browser_group)
        layout.addStretch()
        return tab

    def create_system_cleanup_tab(self):
        """Create system cleanup tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        system_group = _ui_widget(QGroupBox, 'Legacy.sbce63106e7328355', 'setTitle')
        system_layout = QVBoxLayout(system_group)

        self.clear_temp = _checkbox(
            "Old temporary files (your files only, not in use, links not followed)",
            "Clear old temporary files",
            checked=True,
        )
        system_layout.addWidget(self.clear_temp)
        age_row = QHBoxLayout()
        age_row.addWidget(QLabel("Only files unused for at least (hours):"))
        self.temp_age_hours = QSpinBox()
        self.temp_age_hours.setRange(1, 24 * 365)
        # The starting threshold comes from Security Preferences.
        self.temp_age_hours.setValue(privacy_temp_min_age_hours())
        self.temp_age_hours.setAccessibleName("Temporary file age threshold in hours")
        age_row.addWidget(self.temp_age_hours)
        system_layout.addLayout(age_row)

        self.clear_logs = _checkbox("Log files" + NOT_SUPPORTED_SUFFIX, "Log files not supported")
        _unsupported(self.clear_logs, "No safe log-cleanup engine exists for this tool.")
        system_layout.addWidget(self.clear_logs)

        self.empty_recycle = _checkbox("Empty Trash / Recycle Bin", "Empty trash")
        if not SecureEmptyTrashTool().is_supported():
            _unsupported(self.empty_recycle, "Trash emptying is not supported on this platform.")
        system_layout.addWidget(self.empty_recycle)

        self.clean_registry = _checkbox("Windows registry" + NOT_SUPPORTED_SUFFIX,
                                        "Registry cleanup not supported")
        _unsupported(self.clean_registry, "Registry cleanup is not supported by this tool.")
        system_layout.addWidget(self.clean_registry)

        self.cleanup_system_button = _ui_widget(PrimaryButton, 'Legacy.sd1b66a2d7370f1eb', 'setText')
        _ui_bind(self.cleanup_system_button, 'setAccessibleName', 'Legacy.sde962aaa26e97e41')
        self.cleanup_system_button.clicked.connect(self.cleanup_system_data)
        self.preview_system_button = self._button_row(
            system_layout, self.preview_system_data, self.cleanup_system_button
        )

        layout.addWidget(system_group)
        layout.addStretch()
        return tab

    def create_metadata_scrubber_tab(self):
        """Create metadata scrubber tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        metadata_group = _ui_widget(QGroupBox, 'Legacy.sb49873262480189d', 'setTitle')
        metadata_layout = QVBoxLayout(metadata_group)

        self.scrub_images = _checkbox(
            "Images: JPEG and PNG (lossless)",
            "Remove metadata from JPEG and PNG images",
            checked=True,
        )
        images_detail = (
            "EXIF/XMP/IPTC, comments and text chunks are removed; the colour "
            "profile is kept."
        )
        self.scrub_images.setToolTip(images_detail)
        metadata_layout.addWidget(self.scrub_images)
        images_note = QLabel(images_detail)
        images_note.setWordWrap(True)
        metadata_layout.addWidget(images_note)
        self.scrub_documents = _checkbox("Documents" + NOT_SUPPORTED_SUFFIX)
        self.scrub_audio = _checkbox("Audio files" + NOT_SUPPORTED_SUFFIX)
        self.scrub_video = _checkbox("Video files" + NOT_SUPPORTED_SUFFIX)
        for box in (self.scrub_documents, self.scrub_audio, self.scrub_video):
            _unsupported(box, "Not implemented; such files are reported as unsupported.")
            metadata_layout.addWidget(box)

        select_files_btn = _ui_widget(SecondaryButton, 'Legacy.s653a7665648472f6', 'setText')
        _ui_bind(select_files_btn, 'setAccessibleName', 'Legacy.s8f5fcee3ac72deea')
        select_files_btn.clicked.connect(self.select_files_for_scrubbing)
        metadata_layout.addWidget(select_files_btn)

        self.scrub_button = _ui_widget(PrimaryButton, 'Legacy.s22f42212eb2d98c6', 'setText')
        _ui_bind(self.scrub_button, 'setAccessibleName', 'Legacy.scaa5664c3e6cb8e3')
        self.scrub_button.clicked.connect(self.scrub_metadata)
        metadata_layout.addWidget(self.scrub_button)

        layout.addWidget(metadata_group)
        layout.addStretch()
        return tab

    def create_secure_wipe_tab(self):
        """Create secure wipe tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        wipe_group = _ui_widget(QGroupBox, 'Legacy.sf4b0f7baf2ff76e4', 'setTitle')
        wipe_layout = QVBoxLayout(wipe_group)

        warning_label = _ui_widget(QLabel, 'Legacy.s19f307c6ea1a98df', 'setText')
        warning_label.setStyleSheet("color: red; font-weight: bold;")
        wipe_layout.addWidget(warning_label)
        storage_note = QLabel(engine.WIPE_STORAGE_NOTE)
        storage_note.setWordWrap(True)
        wipe_layout.addWidget(storage_note)

        self.wipe_single = QRadioButton("Single Pass (1 random pass)")
        self.wipe_triple = QRadioButton("Triple Pass (3 random passes)")
        self.wipe_dod = QRadioButton("DoD 5220.22-M (zeros, ones, random)")
        for button in (self.wipe_single, self.wipe_triple, self.wipe_dod):
            button.setAccessibleName(button.text())
            button.setMinimumHeight(44)
            wipe_layout.addWidget(button)
        self.wipe_single.setChecked(True)

        select_wipe_files_btn = _ui_widget(SecondaryButton, 'Legacy.sb4f5903520fb8060', 'setText')
        _ui_bind(select_wipe_files_btn, 'setAccessibleName', 'Legacy.s37034da27091af90')
        select_wipe_files_btn.clicked.connect(self.select_files_for_wiping)
        wipe_layout.addWidget(select_wipe_files_btn)

        self.wipe_button = PrimaryButton(SECURE_WIPE_LABEL)
        _ui_bind(self.wipe_button, 'setAccessibleName', 'Legacy.sdd64c2c6f015ce72')
        self.wipe_button.clicked.connect(self.secure_wipe)
        wipe_layout.addWidget(self.wipe_button)

        layout.addWidget(wipe_group)
        layout.addStretch()
        return tab

    # --------------------------------------------------------------- browsers
    def _selected_browser_categories(self) -> list[str]:
        selected = []
        if self.clear_downloads.isChecked():
            selected.append("downloads")
        if self.clear_history.isChecked():
            selected.append("history")
        if self.clear_cookies.isChecked():
            selected.append("cookies")
        if self.clear_cache.isChecked():
            selected.append("cache")
        return selected

    @staticmethod
    def _make_browser_detector() -> BrowserDetector:
        return BrowserDetector()

    def _build_browser_plan(self) -> dict[str, Any] | None:
        """Read-only preview of the selected browser cleanup (None: nothing chosen)."""
        categories = self._selected_browser_categories()
        if not categories:
            return None
        detector = self._make_browser_detector()
        browsers = detector.detect_installed_browsers()
        plan: dict[str, Any] = {
            "categories": categories,
            "browsers": browsers,
            "running": [b for b in browsers if detector.is_browser_running(b)],
            "previews": {},
            "cache_dirs": {},
            "lines": [],
            "total": 0,
        }
        lines: list[str] = plan["lines"]
        if not browsers:
            lines.append("No supported browser profile was found.")
            return plan
        lines.append("Browsers found: " + ", ".join(b.title() for b in browsers))
        if plan["running"]:
            return plan
        for key in categories:
            if key == "cache":
                cache_dirs: dict[str, list[Path]] = {}
                for browser in browsers:
                    dirs = [
                        path
                        for path in detector.get_browser_data_paths(browser).get("cache", [])
                        if engine.is_known_cache_dir(path)
                    ]
                    if dirs:
                        cache_dirs[browser] = dirs
                    for path in dirs:
                        files, size = engine.measure_tree(path)
                        plan["total"] += files
                        lines.append(f"Cache — {browser.title()}: {files} file(s), "
                                     f"{engine.format_size(size)} in {path}")
                if not cache_dirs:
                    lines.append("Cache: no known cache folder found.")
                plan["cache_dirs"] = cache_dirs
                continue
            label, tool_class = BROWSER_DB_CATEGORIES[key]
            tool = tool_class()
            preview = tool.preview_operation(browsers=browsers)
            plan["previews"][key] = preview
            counts = preview.get("estimated_items") or preview.get("estimated_cookies") or {}
            for browser in browsers:
                count = int(counts.get(browser, 0))
                plan["total"] += count
                lines.append(f"{label} — {browser.title()}: {count} item(s)")
            for warning in preview.get("warnings", []):
                lines.append(f"  note: {warning}")
                if "count unavailable" in warning:
                    plan["total"] += 1
            for error in preview.get("errors", []):
                lines.append(f"  could not read: {error}")
        return plan

    def preview_browser_data(self) -> dict[str, Any] | None:
        """Show what browser cleanup would remove, without changing anything."""
        self._log("\n=== Browser Cleanup Preview ===")
        plan = self._build_browser_plan()
        if plan is None:
            self._log("No cleanup options selected.")
            return None
        for line in plan["lines"]:
            self._log(line)
        if plan["running"]:
            self._log("Refused: close these browsers first: "
                      + ", ".join(b.title() for b in plan["running"]))
        return plan

    def cleanup_browser_data(self):
        """Preview, confirm and then clean the selected browser data."""
        self._log("\n=== Browser Data Cleanup ===")
        plan = self._build_browser_plan()
        if plan is None:
            self._log("No cleanup options selected.")
            return
        for line in plan["lines"]:
            self._log(line)
        if plan["running"]:
            running = ", ".join(b.title() for b in plan["running"])
            self._log(f"Refused: {running} is running. Nothing was changed.")
            self._notify(BROWSER_CLEANUP_TITLE,
                         f"Please close {running} first. Nothing was changed.", warning=True)
            return
        if plan["total"] == 0:
            self._log("Nothing to clean. Nothing was changed.")
            return
        backup = self.backup_browser_data.isChecked()
        question = "\n".join(plan["lines"]) + (
            "\n\nDelete the items above?"
            + ("\nEach database is backed up first (privacy_backup folder next to it)."
               if backup else "\nNo backup will be made.")
        )
        if not self._confirm("Confirm Browser Cleanup", question):
            self._log("Browser cleanup cancelled. Nothing was changed.")
            return
        self._execute_browser_plan(plan, backup)

    def _execute_browser_plan(self, plan: dict[str, Any], backup: bool) -> None:
        browsers = plan["browsers"]
        detector = self._make_browser_detector()
        running = [b for b in browsers if detector.is_browser_running(b)]
        if running:
            names = ", ".join(b.title() for b in running)
            self._log(f"Refused: {names} started after the preview. Nothing was changed.")
            self._notify(BROWSER_CLEANUP_TITLE, f"Please close {names} first.", warning=True)
            return
        failures: list[str] = []
        summary: list[str] = []
        self.last_browser_backups = []
        for key in plan["categories"]:
            if key == "cache":
                freed = 0
                removed = 0
                for dirs in plan["cache_dirs"].values():
                    for path in dirs:
                        report = engine.clear_directory_contents(path)
                        removed += len(report.deleted)
                        freed += report.bytes_freed
                        failures.extend(f"Cache: {p}: {why}" for p, why in report.errors)
                summary.append(f"Cache: removed {removed} file(s), {engine.format_size(freed)}")
                continue
            label, tool_class = BROWSER_DB_CATEGORIES[key]
            tool = tool_class()
            result: PrivacyOperationResult = tool.execute_operation(
                browsers=browsers, create_backup=backup
            )
            self.last_browser_backups.extend(getattr(tool, "last_backups", []))
            summary.append(f"{label}: {result.message}")
            failures.extend(f"{label}: {error}" for error in result.errors)
        for line in summary:
            self._log(line)
        for path in self.last_browser_backups:
            self._log(f"Backup: {path}")
        for failure in failures:
            self._log(f"Error: {failure}")
        status = "completed with errors" if failures else "completed"
        self._log(f"Browser cleanup {status}.")
        self._notify(BROWSER_CLEANUP_TITLE, f"Browser cleanup {status}.\n\n" + "\n".join(summary),
                     warning=bool(failures))

    # ----------------------------------------------------------------- system
    def _make_trash_tool(self) -> SecureEmptyTrashTool:
        return SecureEmptyTrashTool()

    def _build_system_plan(self) -> dict[str, Any] | None:
        options = []
        if self.clear_temp.isChecked():
            options.append("temp")
        if self.empty_recycle.isEnabled() and self.empty_recycle.isChecked():
            options.append("trash")
        if not options:
            return None
        plan: dict[str, Any] = {"options": options, "lines": [], "total": 0}
        if "temp" in options:
            scan = engine.scan_temp_directory(min_age_hours=self.temp_age_hours.value())
            plan["temp_scan"] = scan
            plan["total"] += len(scan.candidates)
            plan["lines"].append("Temporary files: " + scan.summary())
        if "trash" in options:
            preview = self._make_trash_tool().preview_operation(secure_delete=False)
            plan["trash_preview"] = preview
            items = preview.get("trash_items", [])
            if PlatformUtils.is_windows():
                plan["total"] += 1
                plan["lines"].append("Recycle Bin: will be emptied through Windows "
                                     "(item count not available).")
            else:
                plan["total"] += len(items)
                plan["lines"].append(
                    f"Trash: {len(items)} item(s), "
                    f"{engine.format_size(preview.get('estimated_size', 0))}"
                )
        return plan

    def preview_system_data(self) -> dict[str, Any] | None:
        """Show what system cleanup would remove, without changing anything."""
        self._log("\n=== System Cleanup Preview ===")
        plan = self._build_system_plan()
        if plan is None:
            self._log("No cleanup options selected.")
            return None
        for line in plan["lines"]:
            self._log(line)
        return plan

    def cleanup_system_data(self):
        """Preview, confirm and then clean the selected system data."""
        self._log("\n=== System Data Cleanup ===")
        plan = self._build_system_plan()
        if plan is None:
            self._log("No cleanup options selected.")
            return
        for line in plan["lines"]:
            self._log(line)
        if plan["total"] == 0:
            self._log("Nothing to clean. Nothing was changed.")
            return
        question = "\n".join(plan["lines"]) + "\n\nDelete these items? This cannot be undone."
        if not self._confirm("Confirm System Cleanup", question):
            self._log("System cleanup cancelled. Nothing was changed.")
            return

        summary: list[str] = []
        errors: list[str] = []
        if "temp_scan" in plan:
            report = engine.delete_temp_candidates(plan["temp_scan"])
            summary.append(
                f"Temporary files: deleted {len(report.deleted)} file(s), freed "
                f"{engine.format_size(report.bytes_freed)}, removed "
                f"{len(report.removed_dirs)} emptied folder(s), kept {len(report.skipped)} "
                "that changed since the preview"
            )
            errors.extend(f"{path}: {why}" for path, why in report.errors)
        if "trash_preview" in plan:
            result = self._make_trash_tool().execute_operation(secure_delete=False)
            summary.append(f"Trash: {result.message}")
            errors.extend(result.errors)
        for line in summary:
            self._log(line)
        for error in errors:
            self._log(f"Error: {error}")
        status = "completed with errors" if errors else "completed"
        self._log(f"System cleanup {status}.")
        self._notify(SYSTEM_CLEANUP_TITLE, f"System cleanup {status}.\n\n" + "\n".join(summary),
                     warning=bool(errors))

    # --------------------------------------------------------------- metadata
    def _select_files(self, title: str) -> list[str]:
        """Prompt the user to select files and return them as a list."""
        selected, _ = QFileDialog.getOpenFileNames(
            self,
            title,
            os.path.expanduser("~"),
            "All files (*)",
        )
        return sorted({str(path) for path in selected})

    def _scrub_exif_metadata(self, file_path: str) -> dict:
        """Strip metadata from one file; returns file/status/message."""
        result = engine.scrub_image_metadata(file_path)
        return {"file": file_path, "status": result.status, "message": result.message}

    def select_files_for_scrubbing(self):
        """Select files for metadata scrubbing."""
        self._log("\n=== File Selection for Metadata Scrubbing ===")
        self.selected_scrub_files = self._select_files("Select images to scrub metadata")
        if not self.selected_scrub_files:
            self._log("No files selected for metadata scrubbing.")
            return
        self._log(f"Selected {len(self.selected_scrub_files)} file(s) for metadata scrubbing.")
        for path in self.selected_scrub_files[:10]:
            self._log(f"• {path}")

    def scrub_metadata(self):
        """Scrub metadata from selected files (after confirmation)."""
        self._log("\n=== Metadata Scrubbing ===")
        targets = list(self.selected_scrub_files or [])
        if not targets:
            self._log("No files selected. Choose files before scrubbing metadata.")
            return
        if not self.scrub_images.isChecked():
            self._log("No supported file type is enabled. Nothing was changed.")
            return
        if not self._confirm(
            "Confirm Metadata Scrubbing",
            f"Remove metadata from {len(targets)} file(s) in place?\n\n"
            "JPEG/PNG image data is kept byte-for-byte; other file types are skipped.",
        ):
            self._log("Metadata scrubbing cancelled. Nothing was changed.")
            return

        tally: dict[str, int] = {}
        for file_path in targets:
            status = self._scrub_exif_metadata(file_path)
            tally[status["status"]] = tally.get(status["status"], 0) + 1
            self._log(f"{status['status']}: {file_path} - {status['message']}")
        summary = ", ".join(f"{count} {name}" for name, count in sorted(tally.items()))
        self._log(f"Metadata scrubbing finished: {summary}.")
        self._notify("Metadata Scrubbing", f"Metadata scrubbing finished.\n\n{summary}",
                     warning=bool(tally.get("error")))

    # ------------------------------------------------------------------- wipe
    def _secure_wipe_file(self, file_path: str, level: str = engine.WIPE_SINGLE) -> bool:
        """Overwrite and delete a file with the given wipe level."""
        result = engine.secure_wipe_file(file_path, level)
        if not result.ok:
            self._log(f"Unable to wipe: {file_path} - {result.message}")
        return result.ok

    def selected_wipe_level(self) -> str:
        if self.wipe_dod.isChecked():
            return engine.WIPE_DOD
        if self.wipe_triple.isChecked():
            return engine.WIPE_TRIPLE
        return engine.WIPE_SINGLE

    def select_files_for_wiping(self):
        """Select files for secure wiping."""
        self._log("\n=== File Selection for Secure Wiping ===")
        self.selected_wipe_files = self._select_files("Select files to securely wipe")
        if not self.selected_wipe_files:
            self._log("No files selected for secure wiping.")
            return
        self._log("WARNING: Selected files will be permanently destroyed!")
        for path in self.selected_wipe_files[:10]:
            self._log(f"• {path}")

    def secure_wipe(self):
        """Perform secure wiping of selected files (after confirmation)."""
        self._log("\n=== Secure Data Wiping ===")
        targets = list(self.selected_wipe_files or [])
        if not targets:
            self._log("No files selected. Choose files before secure wiping.")
            return
        level = self.selected_wipe_level()
        label, patterns = engine.WIPE_LEVELS[level]
        self._log(f"Wipe Level: {label} ({len(patterns)} pass(es))")
        self._log(engine.WIPE_STORAGE_NOTE)

        if not self._confirm(
            "Confirm Secure Wipe",
            f"Permanently destroy {len(targets)} file(s) using {label}?\n"
            "This action CANNOT be undone.\n\n" + engine.WIPE_STORAGE_NOTE,
        ):
            self._log("Secure wipe cancelled by user. Nothing was changed.")
            return

        deleted = 0
        remaining = []
        for file_path in targets:
            if self._secure_wipe_file(file_path, level):
                self._log(f"Wiped and deleted: {file_path}")
                deleted += 1
            else:
                remaining.append(file_path)
        self.selected_wipe_files = remaining
        failed = len(targets) - deleted
        self._log(f"Secure wipe ({label}): removed {deleted} file(s), {failed} failed.")
        self._notify(SECURE_WIPE_LABEL,
                     f"Secure wipe with {label} finished.\n\nRemoved {deleted} file(s); "
                     f"{failed} failed.", warning=bool(failed))


def main():
    """Main function for standalone execution."""
    app = QApplication(sys.argv)
    window = PrivacyCleanerGUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
