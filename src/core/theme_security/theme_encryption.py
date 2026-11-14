"""
import datetime
import time

Advanced theme encryption system using Fernet for secure protection.

This module provides cryptographically secure theme data encryption using:
- Fernet for authenticated encryption with integrity protection
- PBKDF2-HMAC-SHA256 key derivation with 100,000 iterations and random salt
- OS keyring integration for secure key management
- Base64 encoding for safe storage and transmission

Security Features:
- Authenticated Fernet encryption for confidentiality and authenticity
- PBKDF2 key stretching to prevent brute-force attacks
- Random nonce generation for each encryption operation
- Comprehensive error handling and validation
"""

import base64
import datetime
import hashlib
import hmac
import json
import logging
import os
from typing import Any

try:
    import keyring
except ImportError:
    keyring = None
from cryptography.fernet import Fernet
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


class ThemeDataFormatError(ValueError):
    """Raised when decrypted theme data does not have the expected shape."""


class SecureKeyManager:
    """Manages encryption keys with OS keyring integration."""

    def __init__(self):
        self.logger = logging.getLogger("RFU.SecureKeyManager")
        self.service_name = "RFU_Hub_Theme_Security"
        self.key_iterations = 100000  # PBKDF2 iterations

    def get_theme_key(self, user_id: str = "default") -> bytes:
        """
        Get or create encryption key for theme data.

        Args:
            user_id: User identifier for key isolation

        Returns:
            32-byte encryption key
        """
        try:
            if keyring is None:
                return self._get_file_based_key(user_id)
            # Try to get existing key from keyring
            key_name = f"theme_key_{user_id}"
            stored_key = keyring.get_password(self.service_name, key_name)

            if stored_key:
                return base64.b64decode(stored_key.encode())

            # Generate new key if none exists
            return self._generate_and_store_key(user_id)

        except Exception:
            self.logger.exception('Failed to get theme key')
            # Fallback to file-based key storage
            return self._get_file_based_key(user_id)

    def _generate_and_store_key(self, user_id: str) -> bytes:
        """Generate and securely store a new encryption key."""
        try:
            if keyring is None:
                raise RuntimeError("Keyring is unavailable")
            # Generate random salt
            salt = os.urandom(32)

            # Create key derivation function
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt,
                iterations=self.key_iterations,
                backend=default_backend(),
            )

            # Generate key from user-specific password
            password = (
                f"RFU_Theme_Key_{user_id}_{os.urandom(16).hex()}".encode()
            )
            key = kdf.derive(password)

            # Store in keyring
            key_name = f"theme_key_{user_id}"
            encoded_key = base64.b64encode(key).decode()
            keyring.set_password(self.service_name, key_name, encoded_key)

            # Store salt separately
            salt_name = f"theme_salt_{user_id}"
            encoded_salt = base64.b64encode(salt).decode()
            keyring.set_password(self.service_name, salt_name, encoded_salt)

            self.logger.info(f"Generated new theme key for user: {user_id}")
            return key

        except Exception as e:
            self.logger.error(f"Failed to generate theme key: {e}")
            raise

    def _get_file_based_key(self, user_id: str) -> bytes:
        """Fallback file-based key storage."""
        key_dir = os.path.join("data", "keys")
        os.makedirs(key_dir, exist_ok=True)

        key_file = os.path.join(key_dir, f"theme_key_{user_id}.key")

        if os.path.exists(key_file):
            with open(key_file, "rb") as f:
                return f.read()

        # Generate new key
        key = Fernet.generate_key()
        with open(key_file, "wb") as f:
            f.write(key)

        # Set restrictive permissions
        os.chmod(key_file, 0o600)

        return key

    def rotate_key(self, user_id: str) -> bool:
        """
        Rotate encryption key for a user.

        Args:
            user_id: User identifier

        Returns:
            True if key rotation was successful
        """
        try:
            if keyring is None:
                return False
            # Archive the current key before replacing it. If archiving fails,
            # leave the active key intact so existing data remains recoverable.
            key_name = f"theme_key_{user_id}"
            old_key = keyring.get_password(self.service_name, key_name)
            if old_key:
                stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%f")
                keyring.set_password(self.service_name, f"{key_name}_archived_{stamp}", old_key)
            self._generate_and_store_key(user_id)

            self.logger.info(f"Rotated theme key for user: {user_id}")
            return True

        except Exception:
            self.logger.exception('Failed to rotate theme key')
            return False


class ThemeDataEncryption:
    """
    Provides Fernet encryption for theme data with integrity validation.
    """

    def __init__(self):
        self.key_manager = SecureKeyManager()
        self.logger = logging.getLogger("RFU.ThemeDataEncryption")

    def encrypt_theme_data(
        self, theme_data: dict[str, Any], user_id: str = "default"
    ) -> tuple[bytes, str]:
        """
        Encrypt theme data with user-specific key.

        Args:
            theme_data: Theme configuration dictionary
            user_id: User identifier for key isolation

        Returns:
            Tuple of (encrypted_data, integrity_hash)

        Raises:
            Exception: If encryption fails
        """
        try:
            # Serialize theme data to JSON
            json_data = json.dumps(
                theme_data, sort_keys=True, separators=(",", ":")
            )
            data_bytes = json_data.encode("utf-8")

            # Get encryption key
            key = self.key_manager.get_theme_key(user_id)
            cipher_suite = Fernet(base64.urlsafe_b64encode(key) if len(key) == 32 else key)

            # Encrypt the data
            encrypted_data = cipher_suite.encrypt(data_bytes)

            # Generate integrity hash
            integrity_hash = self._generate_integrity_hash(data_bytes, user_id)

            self.logger.debug(f"Encrypted theme data for user: {user_id}")
            return encrypted_data, integrity_hash

        except Exception as e:
            self.logger.error(f"Theme encryption failed: {e}")
            raise

    def decrypt_theme_data(
        self,
        encrypted_data: bytes,
        expected_hash: str,
        user_id: str = "default",
    ) -> dict[str, Any]:
        """
        Decrypt theme data with integrity verification.

        Args:
            encrypted_data: Encrypted theme data
            expected_hash: Expected integrity hash
            user_id: User identifier for key isolation

        Returns:
            Decrypted theme configuration dictionary

        Raises:
            Exception: If decryption or integrity check fails
        """
        try:
            # Get decryption key
            key = self.key_manager.get_theme_key(user_id)
            cipher_suite = Fernet(base64.urlsafe_b64encode(key) if len(key) == 32 else key)

            # Decrypt the data
            decrypted_bytes = cipher_suite.decrypt(encrypted_data)

            # Verify integrity
            actual_hash = self._generate_integrity_hash(
                decrypted_bytes, user_id
            )
            if not hmac.compare_digest(expected_hash, actual_hash):
                raise ValueError("Theme data integrity check failed")

            # Parse JSON data
            json_data = decrypted_bytes.decode("utf-8")
            theme_data = json.loads(json_data)
            if not isinstance(theme_data, dict):
                raise ThemeDataFormatError("Theme data must be a JSON object")

            self.logger.debug(f"Decrypted theme data for user: {user_id}")
            return theme_data

        except Exception as e:
            self.logger.error(f"Theme decryption failed: {e}")
            raise

    def validate_integrity(
        self, data: bytes, expected_hash: str, user_id: str = "default"
    ) -> bool:
        """
        Validate data integrity using HMAC-SHA256.

        Args:
            data: Raw data to validate
            expected_hash: Expected integrity hash
            user_id: User identifier for key context

        Returns:
            True if integrity check passes
        """
        try:
            actual_hash = self._generate_integrity_hash(data, user_id)
            return hmac.compare_digest(expected_hash, actual_hash)
        except Exception:
            self.logger.exception('Integrity validation failed')
            return False

    def _generate_integrity_hash(self, data: bytes, user_id: str) -> str:
        """
        Generate HMAC-SHA256 integrity hash.

        Args:
            data: Data to hash
            user_id: User identifier for key context

        Returns:
            Hex-encoded HMAC-SHA256 hash
        """
        try:
            # Use theme key as HMAC key
            key = self.key_manager.get_theme_key(user_id)

            # Generate HMAC
            mac = hmac.new(key, data, hashlib.sha256)
            return mac.hexdigest()

        except Exception as e:
            self.logger.error(f"Hash generation failed: {e}")
            raise

    def get_encryption_info(self, user_id: str = "default") -> dict[str, Any]:
        """
        Get encryption information for a user.

        Args:
            user_id: User identifier

        Returns:
            Dictionary with encryption status and details
        """
        try:
            # Check if key exists
            key_exists = False
            try:
                key = self.key_manager.get_theme_key(user_id)
                key_exists = key is not None and len(key) == 32
            except Exception:
                self.logger.debug("Theme key lookup failed", exc_info=True)
                key_exists = False

            return {
                "user_id": user_id,
                "encryption_enabled": key_exists,
                "encryption_algorithm": "Fernet",
                "integrity_algorithm": "HMAC-SHA256",
                "key_derivation": "PBKDF2-SHA256",
                "key_iterations": self.key_manager.key_iterations,
            }

        except Exception as e:
            self.logger.exception('Failed to get encryption info')
            return {
                "user_id": user_id,
                "encryption_enabled": False,
                "error": str(e),
            }
