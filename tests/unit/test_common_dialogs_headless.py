"""Shared notifications must not block automated workflows."""
import pytest

from src.gui.common import dialogs


@pytest.mark.parametrize("name", ["show_error_dialog", "show_info_dialog", "show_warning_dialog"])
def test_headless_notification_logs_without_opening_modal(monkeypatch, caplog, name):
    monkeypatch.setattr(dialogs, "interactive_dialogs_allowed", lambda: False)
    monkeypatch.setattr(dialogs, "QMessageBox", lambda *args: pytest.fail("Unexpected modal dialog"))
    caplog.set_level("INFO", logger=dialogs.__name__)
    assert getattr(dialogs, name)("example message", "example title") is None
    assert "example message" in caplog.text


def test_headless_question_never_supplies_approval(monkeypatch):
    monkeypatch.setattr(dialogs, "interactive_dialogs_allowed", lambda: False)
    assert dialogs.show_question_dialog("Proceed?", default_no=False) is False
