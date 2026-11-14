"""
Security Preferences window.

Edits security-related defaults that other tools read, and runs a real
security self-check:

* Secure Delete: dry run on/off, verification on/off and the deletion method
  (which fixes the number of overwrite passes) used when its window opens.
* Privacy Cleaner: the minimum age of temporary files it offers to remove.
* Idle lock: whether signed-in hub sessions lock when idle, and after how many
  minutes (read by the hub when it starts).

Settings are stored through :mod:`src.tools.security.security_settings`.
"""
from __future__ import annotations

import logging
import sys
from typing import Any

from src.gui.scroll_layout import make_central_widget_scrollable
from src.rfu import font_tokens
from src.rfu.localization import bind_literal as _ui_bind
from src.rfu.localization import localized_widget as _ui_widget
from src.tools.security import security_settings as settings

try:
    from PyQt5.QtWidgets import (
        QApplication,
        QCheckBox,
        QComboBox,
        QFormLayout,
        QGroupBox,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QMainWindow,
        QMessageBox,
        QSpinBox,
        QTableWidget,
        QTableWidgetItem,
        QVBoxLayout,
        QWidget,
    )

    from src.gui.components.buttons import PrimaryButton, SecondaryButton
    from src.gui.themes import token
except ImportError:  # pragma: no cover - runtime guard
    print("PyQt5 not available. Please install PyQt5.")
    sys.exit(1)

logger = logging.getLogger(__name__)

HELP_TEXT = (
    "These settings are read by other tools:\n\n"
    "• Secure Delete uses the dry-run, verification and method defaults each time its "
    "window opens. The method sets the number of overwrite passes (1, 3, 7 or 35).\n"
    "• Privacy Cleaner starts with the temporary-file age threshold set here.\n"
    "• The idle lock is read when the hub starts; it needs an identity database to act.\n\n"
    "Run self-check tests the configuration folder and database permissions, the "
    "cryptography backend, the saved encryption settings, the Secure Delete defaults "
    "and the idle lock, and reports each result. Login lockout policy is managed by "
    "the identity services, not here."
)


class SecurityPreferencesGUI(QMainWindow):
    """Security defaults editor with a real self-check."""

    def __init__(self, *, manager: Any = None, config: Any = None) -> None:
        super().__init__()
        self._manager = manager
        self._config = config
        _ui_bind(self, 'setWindowTitle', 'Legacy.se060c6c6c7f0e784')
        self.setGeometry(120, 120, 820, 720)
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        header = _ui_widget(QLabel, 'Legacy.s647b47387f78391d', 'setText')
        header.setStyleSheet(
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
        font_tokens.bind(header, "font.toolHeader")
        layout.addWidget(header)

        intro = QLabel(
            "Defaults used by Secure Delete, Privacy Cleaner and the hub's idle lock. "
            "Changes apply the next time those tools open (the idle lock: the next hub start)."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        layout.addWidget(self._build_secure_delete_group())
        layout.addWidget(self._build_privacy_group())
        layout.addWidget(self._build_idle_group())

        buttons = QHBoxLayout()
        self.save_button = PrimaryButton("Save")
        self.save_button.setAccessibleName("Save security preferences")
        self.save_button.clicked.connect(self._save_clicked)
        buttons.addWidget(self.save_button)
        self.reset_button = SecondaryButton("Restore Defaults")
        self.reset_button.setAccessibleName("Restore default security preferences")
        self.reset_button.clicked.connect(self.restore_defaults)
        buttons.addWidget(self.reset_button)
        test_btn = _ui_widget(PrimaryButton, 'Legacy.sb1d5c733d944cf75', 'setText')
        _ui_bind(test_btn, 'setAccessibleName', 'Legacy.sa72053bbb58d1412')
        test_btn.clicked.connect(self._run_self_check)
        self.self_check_button = test_btn
        buttons.addWidget(test_btn)
        help_btn = _ui_widget(SecondaryButton, 'Legacy.s221c1dad35dc247f', 'setText')
        _ui_bind(help_btn, 'setAccessibleName', 'Legacy.sb4a26106054defc8')
        help_btn.clicked.connect(self._show_help)
        buttons.addWidget(help_btn)
        buttons.addStretch()
        layout.addLayout(buttons)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setAccessibleName("Security preferences status")
        layout.addWidget(self.status_label)

        self.results_table = QTableWidget(0, 3)
        self.results_table.setHorizontalHeaderLabels(["Check", "Result", "Details"])
        self.results_table.setAccessibleName("Security self-check results")
        vertical_header = self.results_table.verticalHeader()
        if vertical_header is not None:
            vertical_header.setVisible(False)
        horizontal_header = self.results_table.horizontalHeader()
        if horizontal_header is not None:
            horizontal_header.setSectionResizeMode(2, QHeaderView.Stretch)
        layout.addWidget(self.results_table, 1)

        self.load()
        make_central_widget_scrollable(self)

    # ------------------------------------------------------------------ UI
    def _build_secure_delete_group(self) -> QGroupBox:
        group = QGroupBox("Secure Delete defaults")
        form = QFormLayout(group)
        self.dry_run_check = QCheckBox("Start with Dry Run (preview only) switched on")
        self.dry_run_check.setAccessibleName("Secure Delete dry run by default")
        form.addRow(self.dry_run_check)
        self.verify_check = QCheckBox("Verify overwrites by default")
        self.verify_check.setAccessibleName("Secure Delete verification by default")
        form.addRow(self.verify_check)
        self.method_combo = QComboBox()
        self.method_combo.addItems(list(settings.SECURE_DELETE_METHODS))
        self.method_combo.setAccessibleName("Default secure delete method and pass count")
        form.addRow("Default method (passes):", self.method_combo)
        return group

    def _build_privacy_group(self) -> QGroupBox:
        group = QGroupBox("Privacy Cleaner")
        form = QFormLayout(group)
        self.temp_age_spin = QSpinBox()
        self.temp_age_spin.setRange(*settings.TEMP_AGE_RANGE)
        self.temp_age_spin.setSuffix(" h")
        self.temp_age_spin.setAccessibleName("Minimum age of temporary files in hours")
        form.addRow("Only offer temporary files unused for at least:", self.temp_age_spin)
        return group

    def _build_idle_group(self) -> QGroupBox:
        group = QGroupBox("Idle lock (signed-in hub sessions)")
        form = QFormLayout(group)
        self.idle_check = QCheckBox("Lock the session after a period of inactivity")
        self.idle_check.setAccessibleName("Enable idle lock")
        form.addRow(self.idle_check)
        self.idle_spin = QSpinBox()
        self.idle_spin.setRange(*settings.IDLE_MINUTES_RANGE)
        self.idle_spin.setSuffix(" min")
        self.idle_spin.setAccessibleName("Idle timeout in minutes")
        form.addRow("Lock after:", self.idle_spin)
        self.idle_check.toggled.connect(self.idle_spin.setEnabled)
        return group

    # --------------------------------------------------------------- values
    def values(self) -> dict[str, Any]:
        return {
            "secure_delete_dry_run_default": self.dry_run_check.isChecked(),
            "secure_delete_verify_default": self.verify_check.isChecked(),
            "secure_delete_default_method": self.method_combo.currentText(),
            "privacy_temp_min_age_hours": self.temp_age_spin.value(),
        }

    def _show_values(self, prefs: dict[str, Any], idle: dict[str, Any]) -> None:
        self.dry_run_check.setChecked(prefs["secure_delete_dry_run_default"])
        self.verify_check.setChecked(prefs["secure_delete_verify_default"])
        index = self.method_combo.findText(prefs["secure_delete_default_method"])
        self.method_combo.setCurrentIndex(max(index, 0))
        self.temp_age_spin.setValue(prefs["privacy_temp_min_age_hours"])
        self.idle_check.setChecked(idle["enable_idle_watchdog"])
        self.idle_spin.setValue(idle["idle_timeout_minutes"])
        self.idle_spin.setEnabled(idle["enable_idle_watchdog"])

    def load(self) -> None:
        prefs = settings.load_preferences(self._manager)
        try:
            idle = settings.load_idle_settings(self._config)
        except Exception:  # configuration unavailable: show defaults, say so
            logger.warning("Idle lock settings could not be read", exc_info=True)
            idle = {"enable_idle_watchdog": False, "idle_timeout_minutes": 10}
            self.status_label.setText("Idle lock settings could not be read; defaults shown.")
        self._show_values(prefs, idle)

    def save(self) -> bool:
        try:
            settings.save_preferences(self.values(), self._manager)
            settings.save_idle_settings(
                self.idle_check.isChecked(), self.idle_spin.value(), self._config
            )
        except Exception as exc:  # report the real failure, never claim success
            logger.exception("Saving security preferences failed")
            self.status_label.setText(f"Not saved: {exc}")
            QMessageBox.warning(self, "Security Preferences", f"Settings were not saved:\n{exc}")
            return False
        self.status_label.setText(
            "Saved. Secure Delete and Privacy Cleaner use these values the next time they "
            "open; the idle lock applies from the next hub start."
        )
        return True

    def _save_clicked(self) -> None:
        self.save()

    def restore_defaults(self) -> None:
        self._show_values(
            settings.default_preferences(),
            {"enable_idle_watchdog": False, "idle_timeout_minutes": 10},
        )
        self.status_label.setText("Defaults restored in the window. Click Save to keep them.")

    # ----------------------------------------------------------- self-check
    def _run_self_check(self) -> list[settings.CheckResult]:
        results = settings.run_self_check(manager=self._manager, config=self._config)
        self.results_table.setRowCount(0)
        for result in results:
            row = self.results_table.rowCount()
            self.results_table.insertRow(row)
            for column, text in enumerate((result.name, result.status, result.detail)):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                self.results_table.setItem(row, column, item)
        self.results_table.resizeColumnToContents(0)
        self.results_table.resizeColumnToContents(1)
        counts = {status: sum(r.status == status for r in results)
                  for status in (settings.PASS, settings.WARN, settings.FAIL, settings.SKIP)}
        summary = (
            f"Self-check: {counts[settings.PASS]} passed, {counts[settings.WARN]} warning(s), "
            f"{counts[settings.FAIL]} failed"
        )
        if counts[settings.SKIP]:
            summary += f", {counts[settings.SKIP]} skipped"
        self.status_label.setText(summary + ".")
        return results

    def _show_help(self) -> None:
        QMessageBox.information(self, "Security Preferences Help", HELP_TEXT)


def main():  # pragma: no cover - manual run helper
    app = QApplication(sys.argv)
    w = SecurityPreferencesGUI()
    w.show()
    sys.exit(app.exec_())


if __name__ == "__main__":  # pragma: no cover
    main()
