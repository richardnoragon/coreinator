"""Current settings dialog persistence and cancellation workflows."""
import json
import pytest
from PyQt5.QtWidgets import QDialog, QPushButton
from src.gui.settings_dialog import SettingsDialog

pytestmark = pytest.mark.usefixtures('isolated_app_state')


def test_settings_save_and_reopen(qtbot):
    window = SettingsDialog()
    qtbot.addWidget(window)
    window.recent_spin.setValue(17)
    window.debug_check.setChecked(True)
    window.save_settings()
    assert window.result() == QDialog.Accepted
    saved = json.loads(window.config.config_file.read_text())
    assert saved['general']['max_recent_entries'] == 17
    reopened = SettingsDialog()
    qtbot.addWidget(reopened)
    assert reopened.recent_spin.value() == 17
    assert reopened.debug_check.isChecked()


def test_settings_cancel_preserves_saved_values(qtbot):
    window = SettingsDialog()
    qtbot.addWidget(window)
    before = window.config.get_setting('general', 'max_recent_entries', 10)
    window.recent_spin.setValue(before + 1)
    cancel = next(button for button in window.findChildren(QPushButton)
                  if button.accessibleName() == 'Cancel and close settings')
    cancel.click()
    assert window.result() == QDialog.Rejected
    assert window.config.get_setting('general', 'max_recent_entries', 10) == before
