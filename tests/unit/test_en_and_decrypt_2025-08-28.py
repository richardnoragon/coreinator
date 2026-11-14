#!/usr/bin/env python3
"""Unit tests for the Encrypt/Decrypt tool window (en_and_decrypt.py)."""

from unittest.mock import MagicMock, patch

import pytest

from src.tools.security.encryption import en_and_decrypt
from src.tools.security.encryption.en_and_decrypt import EnAndDecryptGUI

MODULE = "src.tools.security.encryption.en_and_decrypt"


@pytest.fixture
def gui(qapp):
    """A real window; dialogs (Modal) are replaced so nothing blocks."""
    with patch(f"{MODULE}.Modal") as modal:
        window = EnAndDecryptGUI()
        window.modal = modal
        yield window
        window.close()
        window.deleteLater()


def _modal_texts(gui):
    """(title, message) of every Modal the window opened."""
    return [(c.args[0], c.args[1]) for c in gui.modal.call_args_list]


# --- UI initialization ---
def test_ui_initialization(gui):
    assert gui.windowTitle() == "Encrypt / Decrypt — coreinator"
    for name in ("selected_files", "files_list", "password_edit", "status_label",
                 "encrypt_button", "decrypt_button", "clear_button"):
        assert hasattr(gui, name)
    assert gui.selected_files == []


# --- File selection ---
def test_select_encrypt_files(gui):
    with patch(f"{MODULE}.QFileDialog.getOpenFileNames",
               return_value=(["/tmp/test1.txt", "/tmp/test2.txt"], None)):
        gui.select_encrypt_files()
    assert gui.selected_files == ["/tmp/test1.txt", "/tmp/test2.txt"]
    assert gui.operation_mode == "encrypt"
    assert gui.files_list.count() == 2
    assert gui.status_label.text().startswith("Selected 2 file(s) for encryption")


def test_select_decrypt_files(gui):
    with patch(f"{MODULE}.QFileDialog.getOpenFileNames",
               return_value=(["/tmp/test1.enc", "/tmp/test2.enc"], None)):
        gui.select_decrypt_files()
    assert gui.selected_files == ["/tmp/test1.enc", "/tmp/test2.enc"]
    assert gui.operation_mode == "decrypt"
    assert gui.status_label.text().startswith("Selected 2 file(s) for decryption")


def test_select_files_cancelled_keeps_selection(gui):
    gui.selected_files = ["/tmp/keep.txt"]
    with patch(f"{MODULE}.QFileDialog.getOpenFileNames", return_value=([], None)):
        gui.select_encrypt_files()
        gui.select_decrypt_files()
    assert gui.selected_files == ["/tmp/keep.txt"]


# --- Clear / refresh ---
def test_clear_operation(gui):
    gui.selected_files = ["/tmp/test1.txt"]
    gui.password_edit.setText("secret")
    gui.files_list.addItem("dummy")
    gui.status_label.setText("Busy")
    gui.clear_operation()
    assert gui.selected_files == []
    assert gui.password_edit.text() == ""
    assert gui.files_list.count() == 0
    assert gui.status_label.text().startswith("Ready")


def test_refresh_view_calls_clear(gui):
    with patch.object(gui, "clear_operation") as mock_clear:
        gui.refresh_view()
    mock_clear.assert_called_once()


# --- Validation ---
@pytest.mark.parametrize("operation", ["encrypt", "decrypt"])
def test_operation_requires_selection(gui, operation):
    gui.selected_files = []
    getattr(gui, f"{operation}_files")()
    assert _modal_texts(gui) == [("Warning", f"Please select files to {operation} first.")]


@pytest.mark.parametrize("operation", ["encrypt", "decrypt"])
def test_operation_requires_password(gui, operation):
    gui.selected_files = ["/tmp/test1.txt"]
    gui.password_edit.setText("")
    getattr(gui, f"{operation}_files")()
    assert _modal_texts(gui) == [("Warning", f"Please enter a password to {operation} files.")]


# --- Real round trip ---
def test_encrypt_then_decrypt_round_trip(gui, tmp_path):
    plain = tmp_path / "secret.txt"
    plain.write_bytes(b"top secret payload")

    gui.selected_files = [str(plain)]
    gui.password_edit.setText("supersecret")
    gui.encrypt_files()

    encrypted = tmp_path / "secret.txt.encrypted"
    assert encrypted.exists()
    assert b"top secret payload" not in encrypted.read_bytes()
    title, summary = _modal_texts(gui)[-1]
    assert "Successful: 1" in summary and "Failed: 0" in summary

    plain.unlink()
    gui.selected_files = [str(encrypted)]
    gui.password_edit.setText("supersecret")
    gui.decrypt_files()

    assert plain.read_bytes() == b"top secret payload"
    assert "Successful: 1" in _modal_texts(gui)[-1][1]


def test_encrypt_skips_already_encrypted(gui, tmp_path):
    already = tmp_path / "data.encrypted"
    already.write_bytes(b"x")
    gui.selected_files = [str(already)]
    gui.password_edit.setText("pw")
    gui.encrypt_files()
    summary = _modal_texts(gui)[-1][1]
    assert "Failed: 1" in summary
    assert "already encrypted" in summary


def test_decrypt_with_wrong_password_fails(gui, tmp_path):
    plain = tmp_path / "a.txt"
    plain.write_bytes(b"abc")
    gui.selected_files = [str(plain)]
    gui.password_edit.setText("right")
    gui.encrypt_files()

    gui.selected_files = [str(tmp_path / "a.txt.encrypted")]
    gui.password_edit.setText("wrong")
    gui.decrypt_files()
    assert "Failed: 1" in _modal_texts(gui)[-1][1]


def test_dry_run_does_not_touch_files(gui, tmp_path):
    plain = tmp_path / "keep.txt"
    plain.write_bytes(b"data")
    gui.dry_run_checkbox.setChecked(True)
    gui.selected_files = [str(plain)]
    gui.password_edit.setText("pw")
    gui.encrypt_files()
    assert not (tmp_path / "keep.txt.encrypted").exists()
    assert _modal_texts(gui)[-1][0].startswith("Dry Run Preview")


# --- Help and preferences ---
def test_show_help(gui):
    with patch(f"{MODULE}.QMessageBox.exec_") as mock_exec:
        gui.show_help()
    mock_exec.assert_called_once()


def test_show_preferences(gui):
    gui.show_preferences()
    assert _modal_texts(gui)[-1][0] == "Encrypt/Decrypt Preferences"


# --- main() ---
def test_main_runs(monkeypatch):
    app = MagicMock()
    app.exec_.return_value = 0
    window_cls = MagicMock()
    exits = []
    monkeypatch.setattr(en_and_decrypt, "QApplication", MagicMock(return_value=app))
    monkeypatch.setattr(en_and_decrypt, "EnAndDecryptGUI", window_cls)
    monkeypatch.setattr(en_and_decrypt.sys, "exit", exits.append)
    en_and_decrypt.main()
    window_cls.return_value.show.assert_called_once()
    assert exits == [0]
