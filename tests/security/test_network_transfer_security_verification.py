"""Security checks for the Network Transfer tool's crypto and path handling.

Exercises ``SecurityManager`` (session keys, AES-GCM / fallback encryption,
tamper detection, auth tokens) and ``PathSecurity`` (traversal and base-path
containment) from ``src.tools.network.transfer.network_transfer``.
"""

from __future__ import annotations

import pytest

from src.tools.network.transfer import network_transfer as nt
from src.tools.network.transfer.network_transfer import PathSecurity, SecurityManager


@pytest.fixture
def manager() -> SecurityManager:
    mgr = SecurityManager()
    mgr.generate_session_key()
    return mgr


def test_session_key_is_256_bit(manager: SecurityManager) -> None:
    assert manager.session_key is not None
    assert len(manager.session_key) == 32
    if nt.CRYPTO_AVAILABLE:
        assert manager.aes_gcm is not None


def test_encrypt_requires_session_key() -> None:
    with pytest.raises(ValueError, match="No session key"):
        SecurityManager().encrypt_message(b"data")


def test_round_trip_and_ciphertext_differs(manager: SecurityManager) -> None:
    message = b"Network Transfer Security Verification Test Message"
    encrypted = manager.encrypt_message(message)
    assert encrypted != message
    assert message not in encrypted
    # Random nonce/salt: encrypting twice yields different ciphertexts.
    assert manager.encrypt_message(message) != encrypted
    assert manager.decrypt_message(encrypted) == message


def test_tampered_ciphertext_rejected(manager: SecurityManager) -> None:
    encrypted = bytearray(manager.encrypt_message(b"integrity protected payload"))
    encrypted[-1] ^= 1
    with pytest.raises(ValueError):
        manager.decrypt_message(bytes(encrypted))


def test_fallback_cipher_round_trip_and_integrity(manager: SecurityManager) -> None:
    message = b"fallback path payload" * 3
    encrypted = manager._enhanced_fallback_encrypt(message)
    assert manager._enhanced_fallback_decrypt(encrypted) == message
    tampered = bytearray(encrypted)
    tampered[-1] ^= 1
    with pytest.raises(ValueError, match="integrity check failed"):
        manager._enhanced_fallback_decrypt(bytes(tampered))
    with pytest.raises(ValueError, match="Invalid encrypted data"):
        manager._enhanced_fallback_decrypt(b"short")


def test_auth_token_verification() -> None:
    mgr = SecurityManager()
    assert mgr.verify_auth_token("anything") is False
    token = mgr.generate_auth_token()
    assert mgr.verify_auth_token(token) is True
    assert mgr.verify_auth_token(token + "x") is False
    assert mgr.verify_auth_token("") is False


@pytest.mark.parametrize(
    "user_path",
    ["docs/report.txt", "file.pdf", "nested/deeper/file.zip"],
)
def test_paths_inside_base_are_safe(tmp_path, user_path: str) -> None:
    assert PathSecurity.is_safe_path(str(tmp_path), user_path) is True
    joined = PathSecurity.secure_join(str(tmp_path), user_path)
    assert joined is not None
    assert joined.startswith(str(tmp_path.resolve()))


@pytest.mark.parametrize(
    "user_path",
    [
        "../../../etc/passwd",
        "sub/../../escape.txt",
        "~/.ssh/id_rsa",
        "/etc/shadow",
        "",
    ],
)
def test_dangerous_paths_are_blocked(tmp_path, user_path: str) -> None:
    assert PathSecurity.is_safe_path(str(tmp_path), user_path) is False
    assert PathSecurity.secure_join(str(tmp_path), user_path) is None


def test_absolute_path_inside_base_is_safe(tmp_path) -> None:
    inside = tmp_path / "inside.txt"
    assert PathSecurity.is_safe_path(str(tmp_path), str(inside)) is True


def test_sanitize_path_strips_dangerous_characters() -> None:
    cleaned = PathSecurity.sanitize_path('a<b>c|d?e*f"g\0h')
    for ch in '<>|?*"\0':
        assert ch not in cleaned
    assert PathSecurity.sanitize_path("") == ""
