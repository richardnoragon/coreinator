"""Versioned password format (PBKDF2 + salt) for Encrypt/Decrypt, with legacy fallback."""

import base64
import hashlib
import os
import struct
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet

from src.tools.security.core import encryption_logic as el
from src.tools.security.core.encryption_logic import EncryptionLogic

MODULE = "src.tools.security.encryption.en_and_decrypt"


def _legacy_encrypt(data: bytes, password: str) -> bytes:
    """The pre-v1 derivation: unsalted SHA-256 of the password."""
    key = base64.urlsafe_b64encode(hashlib.sha256(password.encode("utf-8")).digest())
    return Fernet(key).encrypt(data)


@pytest.fixture
def logic():
    return EncryptionLogic()


def _errors(logic):
    seen: list[str] = []
    logic.error_occurred.connect(seen.append)
    return seen


def test_round_trip_new_format_and_header(logic, tmp_path):
    src = tmp_path / "doc.txt"
    src.write_bytes(b"payload \x00\xff" * 50)
    assert logic.encrypt_file_with_password(str(src), "correct horse") is True

    enc = tmp_path / "doc.txt.encrypted"
    blob = enc.read_bytes()
    magic, version, kdf_id, iterations, salt = struct.unpack_from(">8sBBI16s", blob)
    assert magic == el.FORMAT_MAGIC
    assert version == 1 and kdf_id == el.KDF_PBKDF2_SHA256
    assert iterations >= 600_000
    assert len(salt) == 16
    assert b"payload" not in blob

    src.unlink()
    assert logic.decrypt_file_with_password(str(enc), "correct horse") is True
    assert src.read_bytes() == b"payload \x00\xff" * 50


def test_legacy_file_still_decrypts(logic, tmp_path):
    for suffix in (".encrypted", ".enc"):
        enc = tmp_path / f"old{suffix}"
        enc.write_bytes(_legacy_encrypt(b"legacy contents", "pw"))
        out = tmp_path / f"old-out{suffix}.txt"
        assert logic.decrypt_file_with_password(str(enc), "pw", str(out)) is True
        assert out.read_bytes() == b"legacy contents"


def test_wrong_password_fails_without_touching_existing_files(logic, tmp_path):
    src = tmp_path / "secret.txt"
    src.write_bytes(b"original secret")
    assert logic.encrypt_file_with_password(str(src), "right") is True
    enc = tmp_path / "secret.txt.encrypted"
    enc_before = enc.read_bytes()
    src.write_bytes(b"newer plaintext the user edited")
    errors = _errors(logic)

    assert logic.decrypt_file_with_password(str(enc), "wrong") is False
    assert src.read_bytes() == b"newer plaintext the user edited"
    assert enc.read_bytes() == enc_before
    assert any("Invalid key or corrupted file" in e for e in errors)
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".coreinator-")]


def test_wrong_password_on_legacy_file_fails(logic, tmp_path):
    enc = tmp_path / "old.enc"
    enc.write_bytes(_legacy_encrypt(b"x", "pw"))
    assert logic.decrypt_file_with_password(str(enc), "nope") is False
    assert not (tmp_path / "old").exists()


@pytest.mark.parametrize(
    "offset,label",
    [(0, "magic"), (8, "version"), (9, "kdf"), (13, "iterations"), (20, "salt"), (40, "token")],
)
def test_header_or_body_tamper_fails(logic, tmp_path, offset, label):
    src = tmp_path / "t.txt"
    src.write_bytes(b"tamper me")
    assert logic.encrypt_file_with_password(str(src), "pw") is True
    enc = tmp_path / "t.txt.encrypted"
    blob = bytearray(enc.read_bytes())
    blob[offset] ^= 0x01
    enc.write_bytes(bytes(blob))
    out = tmp_path / "out.txt"
    assert logic.decrypt_file_with_password(str(enc), "pw", str(out)) is False, label
    assert not out.exists()


def test_excessive_iteration_count_rejected_before_kdf(tmp_path):
    blob = el.build_header(os.urandom(16), el.MAX_PBKDF2_ITERATIONS + 1) + b"gAAAA"
    with patch.object(el, "derive_pbkdf2_key") as kdf, pytest.raises(el.EncryptedFormatError):
        el.decrypt_with_password(blob, "pw")
    kdf.assert_not_called()


def test_truncated_header_rejected():
    with pytest.raises(el.EncryptedFormatError):
        el.decrypt_with_password(el.FORMAT_MAGIC + b"\x01", "pw")


def test_two_encryptions_of_same_file_differ(logic, tmp_path):
    src = tmp_path / "same.txt"
    src.write_bytes(b"identical input")
    a, b = tmp_path / "a.encrypted", tmp_path / "b.encrypted"
    assert logic.encrypt_file_with_password(str(src), "pw", str(a)) is True
    assert logic.encrypt_file_with_password(str(src), "pw", str(b)) is True
    blob_a, blob_b = a.read_bytes(), b.read_bytes()
    assert blob_a[14:30] != blob_b[14:30]  # salts differ
    assert blob_a != blob_b


def test_empty_password_refused(logic, tmp_path):
    src = tmp_path / "x.txt"
    src.write_bytes(b"x")
    assert logic.encrypt_file_with_password(str(src), "") is False
    assert not (tmp_path / "x.txt.encrypted").exists()


# --- GUI wiring --------------------------------------------------------------
@pytest.fixture
def gui(qapp):
    from src.tools.security.encryption.en_and_decrypt import EnAndDecryptGUI

    with patch(f"{MODULE}.Modal") as modal:
        window = EnAndDecryptGUI()
        window.modal = modal
        yield window
        window.close()
        window.deleteLater()


def test_gui_writes_versioned_format_and_reads_legacy(gui, tmp_path):
    plain = tmp_path / "p.txt"
    plain.write_bytes(b"gui data")
    gui.dry_run_checkbox.setChecked(False)
    gui.selected_files = [str(plain)]
    gui.password_edit.setText("pw")
    gui.encrypt_files()
    assert (tmp_path / "p.txt.encrypted").read_bytes().startswith(el.FORMAT_MAGIC)

    legacy = tmp_path / "l.txt.enc"
    legacy.write_bytes(_legacy_encrypt(b"from the old version", "pw"))
    gui.selected_files = [str(legacy)]
    gui.decrypt_files()
    assert (tmp_path / "l.txt").read_bytes() == b"from the old version"
    assert "Successful: 1" in gui.modal.call_args.args[1]


def test_gui_dry_run_names_scheme(gui, tmp_path):
    plain = tmp_path / "p.txt"
    plain.write_bytes(b"d")
    gui.dry_run_checkbox.setChecked(True)
    gui.selected_files = [str(plain)]
    gui.encrypt_files()
    msg = gui.modal.call_args.args[1]
    assert "PBKDF2-HMAC-SHA256" in msg and "600,000" in msg and "salt" in msg
    gui.decrypt_files()
    assert "legacy" in gui.modal.call_args.args[1]
    assert not (tmp_path / "p.txt.encrypted").exists()
