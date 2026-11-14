"""System Information export: save dialog, cancel, real path and real errors."""

import os
from unittest.mock import MagicMock

import pytest

from src.tools.system import simple_system_info as ssi


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()  # deliberately no Desktop folder
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setattr(ssi.SimpleSystemInfoGUI, "_load_system_info", lambda self: None)
    monkeypatch.setattr(ssi.SimpleSystemInfoGUI, "_last_export_dir", None)
    monkeypatch.setattr(ssi, "Modal", MagicMock())
    monkeypatch.setattr(ssi, "ToastNotification", MagicMock())
    win = ssi.SimpleSystemInfoGUI()
    win.system_text.setPlainText("OS: TestOS")
    yield win, home
    win.timer.stop()
    win.close()
    win.deleteLater()


def _dialog(monkeypatch, result):
    calls = []

    def fake(parent, caption, directory, filters):
        calls.append(directory)
        return result, "Text Files (*.txt)"

    monkeypatch.setattr(ssi.QFileDialog, "getSaveFileName", staticmethod(fake))
    return calls


def test_export_defaults_to_home_without_desktop(window, monkeypatch):
    win, home = window
    target = home / "report.txt"
    calls = _dialog(monkeypatch, str(target))

    assert win._export_info() == str(target)
    assert os.path.dirname(calls[0]) == str(home)
    assert os.path.basename(calls[0]).startswith("system_info_")
    text = target.read_text(encoding="utf-8")
    assert "SYSTEM INFORMATION REPORT" in text and "OS: TestOS" in text
    assert not (home / "Desktop").exists()
    ssi.ToastNotification.return_value.show_message.assert_called_once_with(
        f"Exported to {target}", "success"
    )
    assert str(target) in win.status_bar.currentMessage()


def test_export_remembers_last_directory_and_adds_extension(window, tmp_path, monkeypatch):
    win, _home = window
    out_dir = tmp_path / "exports"
    out_dir.mkdir()
    _dialog(monkeypatch, str(out_dir / "first"))
    assert win._export_info() == str(out_dir / "first.txt")
    assert (out_dir / "first.txt").exists()

    calls = _dialog(monkeypatch, str(out_dir / "second.txt"))
    win._export_info()
    assert os.path.dirname(calls[0]) == str(out_dir)


def test_export_cancel_writes_nothing(window, monkeypatch):
    win, home = window
    _dialog(monkeypatch, "")
    assert win._export_info() is None
    assert [p for p in home.iterdir()] == []
    assert win.status_bar.currentMessage() == "Export cancelled"
    ssi.ToastNotification.assert_not_called()
    ssi.Modal.assert_not_called()


def test_export_reports_real_error(window, tmp_path, monkeypatch):
    win, _home = window
    bad = tmp_path / "missing-dir" / "report.txt"
    _dialog(monkeypatch, str(bad))
    assert win._export_info() is None
    title, message = ssi.Modal.call_args.args[:2]
    assert str(bad) in message
    assert "No such file or directory" in message
    ssi.ToastNotification.assert_not_called()
    assert win.status_bar.currentMessage().startswith("Export failed")
