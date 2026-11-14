"""Exercise keyring-backed encryption without accessing the user's keyring."""
import base64
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet

from src.core.theme_security import theme_encryption as encryption


@pytest.fixture
def keyring(monkeypatch):
    values = {}
    backend = SimpleNamespace(
        get_password=lambda service, name: values.get((service, name)),
        set_password=lambda service, name, value: values.__setitem__((service, name), value),
    )
    monkeypatch.setattr(encryption, "keyring", backend)
    return values


def test_keyring_theme_round_trip(keyring):
    service = encryption.ThemeDataEncryption()
    data = {"theme_name": "night", "colors": {"background": "#000000"}}
    ciphertext, integrity = service.encrypt_theme_data(data, "test-user")
    assert service.decrypt_theme_data(ciphertext, integrity, "test-user") == data
    fresh_service = encryption.ThemeDataEncryption()
    assert fresh_service.decrypt_theme_data(ciphertext, integrity, "test-user") == data


def test_existing_encoded_fallback_key_stays_compatible(monkeypatch):
    service = encryption.ThemeDataEncryption()
    key = Fernet.generate_key()
    monkeypatch.setattr(service.key_manager, "get_theme_key", lambda user: key)
    ciphertext, integrity = service.encrypt_theme_data({"theme_name": "test"})
    assert service.decrypt_theme_data(ciphertext, integrity) == {"theme_name": "test"}


def test_rotation_archives_original_key_before_replacement(keyring):
    manager = encryption.SecureKeyManager()
    old_key = manager.get_theme_key("test-user")
    assert manager.rotate_key("test-user")
    archived = [value for (service, name), value in keyring.items() if "_archived_" in name]
    assert [base64.b64decode(value) for value in archived] == [old_key]
    assert manager.get_theme_key("test-user") != old_key


def test_failed_archive_preserves_active_key(keyring, monkeypatch):
    manager = encryption.SecureKeyManager()
    old_key = manager.get_theme_key("test-user")
    def fail(service, name, value):
        raise RuntimeError("keyring unavailable")
    monkeypatch.setattr(encryption.keyring, "set_password", fail)
    assert manager.rotate_key("test-user") is False
    assert manager.get_theme_key("test-user") == old_key


def test_decryption_rejects_nonobject_json(monkeypatch):
    service = encryption.ThemeDataEncryption()
    key = Fernet.generate_key()
    monkeypatch.setattr(service.key_manager, "get_theme_key", lambda user: key)
    data = b"[]"
    ciphertext = Fernet(key).encrypt(data)
    integrity = service._generate_integrity_hash(data, "default")
    with pytest.raises(ValueError, match="JSON object"):
        service.decrypt_theme_data(ciphertext, integrity)
