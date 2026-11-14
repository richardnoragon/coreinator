"""Security family acceptance: encrypt a file, decrypt it back, through the hub.

Workflow: launch Encrypt/Decrypt -> pick a sandbox file -> enter a password ->
encrypt -> pick the ``.encrypted`` file -> decrypt -> the restored file matches
the original byte-for-byte and the ciphertext never contained the plaintext.
"""

from __future__ import annotations

import pytest
from PyQt5.QtWidgets import QFileDialog

from src.gui.tool_catalogue import launch_registered_tool
from src.tabbed_hub import RFUHub

TOOL_ID = "encrypt-decrypt"
PLAINTEXT = b"Quarterly payroll: alice=4200, bob=3900\n" * 8


@pytest.fixture
def encryption_tool(qapp, monkeypatch):
    hub = RFUHub()
    assert launch_registered_tool(hub, TOOL_ID) is True
    window = hub._catalogue_windows[TOOL_ID]
    tool = window.tool_runtime.owner
    picked: list[str] = []
    monkeypatch.setattr(
        QFileDialog, "getOpenFileNames", staticmethod(lambda *a, **k: (list(picked), ""))
    )
    yield tool, picked
    for catalogue_window in list(hub._catalogue_windows.values()):
        catalogue_window.close()
    hub.close()


def _pick(tool, picked, button, path):
    picked[:] = [str(path)]
    button.click()
    assert tool.selected_files == [str(path)]


def test_encrypt_then_decrypt_round_trips_sandbox_file(encryption_tool, tmp_path):
    tool, picked = encryption_tool
    secret = tmp_path / "secret.txt"
    secret.write_bytes(PLAINTEXT)

    _pick(tool, picked, tool.select_files_button, secret)
    assert tool.operation_mode == "encrypt"
    assert tool.files_list.count() == 1
    tool.password_edit.setText("correct horse battery staple")
    tool.encrypt_button.click()

    encrypted = tmp_path / "secret.txt.encrypted"
    assert encrypted.is_file()
    ciphertext = encrypted.read_bytes()
    assert ciphertext != PLAINTEXT
    assert b"payroll" not in ciphertext

    # Simulate the user removing the plaintext after encrypting.
    secret.unlink()
    _pick(tool, picked, tool.select_decrypt_button, encrypted)
    assert tool.operation_mode == "decrypt"
    tool.decrypt_button.click()

    assert secret.read_bytes() == PLAINTEXT
    assert sorted(p.name for p in tmp_path.iterdir()) == ["secret.txt", "secret.txt.encrypted"]


def test_wrong_password_does_not_clobber_existing_plaintext(encryption_tool, tmp_path):
    tool, picked = encryption_tool
    secret = tmp_path / "notes.txt"
    secret.write_bytes(PLAINTEXT)

    _pick(tool, picked, tool.select_files_button, secret)
    tool.password_edit.setText("right-password")
    tool.encrypt_button.click()
    encrypted = tmp_path / "notes.txt.encrypted"
    assert encrypted.is_file()

    _pick(tool, picked, tool.select_decrypt_button, encrypted)
    tool.password_edit.setText("wrong-password")
    tool.decrypt_button.click()

    # A failed decrypt must leave the original file untouched.
    assert secret.read_bytes() == PLAINTEXT
    assert encrypted.read_bytes() != PLAINTEXT
