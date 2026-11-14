"""
Core encryption/decryption logic with progress tracking and hub integration.

This module provides the core encryption and decryption functionality
separated from the GUI, with comprehensive progress tracking, error handling,
and hub integration capabilities.
"""

import base64
import hashlib
import logging
import os
import struct
import tempfile
import time
from collections.abc import Callable
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from PyQt5.QtCore import QObject, pyqtSignal

from src.core.clock import local_now

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Password-based file format (version 1)
#
#   offset  size  field
#   0       8     magic  b"CINATOR\x00"
#   8       1     format version (1)
#   9       1     KDF id (1 = PBKDF2-HMAC-SHA256)
#   10      4     KDF iterations, unsigned big-endian
#   14      16    random salt
#   30      ...   Fernet token (AES-128-CBC + HMAC-SHA256) under the derived key
#
# Fernet tokens are URL-safe base64 and always start with "gAAAAA", so a file
# without the magic header is unambiguously a legacy file whose key was the
# unsalted SHA-256 of the password.  The header is not separately MACed, but
# every header field feeds the key derivation: changing the salt or iteration
# count yields a different key and the Fernet HMAC check fails; an unknown
# version / KDF id or an out-of-range iteration count is rejected outright.
# ---------------------------------------------------------------------------
FORMAT_MAGIC = b"CINATOR\x00"
FORMAT_VERSION = 1
KDF_PBKDF2_SHA256 = 1
PBKDF2_ITERATIONS = 600_000
MIN_PBKDF2_ITERATIONS = 600_000
MAX_PBKDF2_ITERATIONS = 10_000_000
SALT_SIZE = 16
_HEADER = struct.Struct(">8sBBI16s")
HEADER_SIZE = _HEADER.size  # 30 bytes

SCHEME_DESCRIPTION = (
    "Fernet (AES-128-CBC + HMAC-SHA256); key derived from the password with "
    f"PBKDF2-HMAC-SHA256, {PBKDF2_ITERATIONS:,} iterations and a random "
    f"{SALT_SIZE}-byte salt per file"
)


class EncryptedFormatError(ValueError):
    """The encrypted file's header is malformed or unsupported."""


def derive_legacy_key(password: str) -> bytes:
    """Legacy (pre-v1) key: unsalted SHA-256 of the password, base64-encoded.

    Only used to *decrypt* files written before the versioned format existed.
    """
    digest = hashlib.sha256(password.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def derive_pbkdf2_key(password: str, salt: bytes, iterations: int) -> bytes:
    """Fernet key from PBKDF2-HMAC-SHA256(password, salt, iterations)."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=32, salt=salt, iterations=iterations
    )
    return base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))


def build_header(salt: bytes, iterations: int = PBKDF2_ITERATIONS) -> bytes:
    """Serialise a version-1 header."""
    return _HEADER.pack(
        FORMAT_MAGIC, FORMAT_VERSION, KDF_PBKDF2_SHA256, iterations, salt
    )


def has_versioned_header(blob: bytes) -> bool:
    """True when *blob* starts with the versioned-format magic."""
    return blob[: len(FORMAT_MAGIC)] == FORMAT_MAGIC


def encrypt_with_password(data: bytes, password: str) -> bytes:
    """Encrypt *data* into the version-1 password format."""
    salt = os.urandom(SALT_SIZE)
    key = derive_pbkdf2_key(password, salt, PBKDF2_ITERATIONS)
    return build_header(salt, PBKDF2_ITERATIONS) + Fernet(key).encrypt(data)


def decrypt_with_password(blob: bytes, password: str) -> bytes:
    """Decrypt a version-1 or legacy password-encrypted blob.

    Raises:
        EncryptedFormatError: unsupported/malformed header.
        ValueError: wrong password or corrupted/tampered data.
    """
    if has_versioned_header(blob):
        if len(blob) < HEADER_SIZE:
            raise EncryptedFormatError("Encrypted file header is truncated")
        _magic, version, kdf_id, iterations, salt = _HEADER.unpack_from(blob)
        if version != FORMAT_VERSION:
            raise EncryptedFormatError(
                f"Unsupported encrypted file version {version}"
            )
        if kdf_id != KDF_PBKDF2_SHA256:
            raise EncryptedFormatError(f"Unsupported key derivation id {kdf_id}")
        if not MIN_PBKDF2_ITERATIONS <= iterations <= MAX_PBKDF2_ITERATIONS:
            raise EncryptedFormatError(
                f"Key derivation iteration count {iterations} is out of range"
            )
        key = derive_pbkdf2_key(password, salt, iterations)
        token = blob[HEADER_SIZE:]
    else:
        key = derive_legacy_key(password)
        token = blob
    try:
        return Fernet(key).decrypt(token)
    except InvalidToken:
        raise ValueError("Invalid key or corrupted file") from None


def _atomic_write(output_path: str, data: bytes) -> None:
    """Write *data* to a temp file next to *output_path*, then rename over it.

    An existing file at *output_path* is only replaced once the new content is
    fully on disk, so a failure never leaves a truncated output behind.
    """
    directory = os.path.dirname(os.path.abspath(output_path)) or "."
    fd, tmp_path = tempfile.mkstemp(
        prefix=".coreinator-", suffix=".tmp", dir=directory
    )
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, output_path)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            logger.debug("Could not remove temp file %s", tmp_path, exc_info=True)
        raise


class EncryptionLogic(QObject):
    """
    Core encryption/decryption logic with progress tracking and hub integration.

    This class handles all cryptographic operations, progress tracking, and
    communication with the hub system for resource coordination.
    """

    # Progress tracking signals
    progress_updated = pyqtSignal(int, int, str)  # current, total, message
    file_progress = pyqtSignal(int, int)  # processed_bytes, total
    operation_complete = pyqtSignal(str)  # completion_message
    error_occurred = pyqtSignal(str)  # error_message
    milestone_reached = pyqtSignal(str, dict)  # milestone_name, details

    # Hub integration signals
    hub_progress_update = pyqtSignal(int, str)  # percentage, message
    hub_status_change = pyqtSignal(str, dict)  # status, details
    hub_error_report = pyqtSignal(str, dict)  # error_message, details

    # Operation control signals
    operation_started = pyqtSignal(str, dict)  # operation_type, params
    operation_cancelled = pyqtSignal(str)  # cancellation_reason

    # Constants
    ENCRYPTED_EXTENSION = ".encrypted"
    LEGACY_ENCRYPTED_EXTENSION = ".enc"
    KEY_EXTENSION = ".key"
    CHUNK_SIZE = 8192  # 8KB chunks for progress tracking

    @classmethod
    def is_encrypted_path(cls, file_path: str) -> bool:
        """Return True when a file is already in an encrypted format."""
        return isinstance(file_path, str) and file_path.lower().endswith(
            (cls.ENCRYPTED_EXTENSION, cls.LEGACY_ENCRYPTED_EXTENSION)
        )

    @classmethod
    def strip_encrypted_suffix(cls, file_path: str) -> str:
        """Remove the encrypted extension from a file path."""
        if not isinstance(file_path, str):
            return file_path
        lowered = file_path.lower()
        for suffix in (cls.ENCRYPTED_EXTENSION, cls.LEGACY_ENCRYPTED_EXTENSION):
            if lowered.endswith(suffix):
                return file_path[: -len(suffix)]
        return file_path

    def __init__(
        self, hub_instance=None, config_instance=None, logger_instance=None
    ):
        """
        Initialize EncryptionLogic with optional dependencies.

        Args:
            hub_instance: Optional hub instance for integration
            config_instance: Optional configuration instance
            logger_instance: Optional logger instance
        """
        super().__init__()

        self.hub_instance = hub_instance
        self.config_instance = config_instance
        self.logger_instance = logger_instance

        # Operation state
        self._is_running = False
        self._should_stop = False
        self._current_operation = None
        self._operation_start_time = None

        # Statistics
        self._operations_completed = 0
        self._total_bytes_processed = 0
        self._error_count = 0
        self._uptime_start = time.time()

        # Progress tracking
        self._progress_callback = None
        self._last_progress_update = 0.0
        self._progress_update_interval = 0.1  # Update every 100ms

    def generate_key(self) -> bytes:
        """
        Generate a new Fernet encryption key.

        Returns:
            bytes: 32-byte Fernet key

        Raises:
            Exception: If key generation fails
        """
        try:
            key = Fernet.generate_key()

            if self.logger_instance:
                self._log_security_event(
                    "key_generation",
                    {"timestamp": local_now().isoformat()},
                )

            return key

        except Exception as e:
            error_msg = f"Failed to generate encryption key: {e!s}"
            self.error_occurred.emit(error_msg)
            if self.hub_instance:
                self.hub_error_report.emit(
                    error_msg, {"operation": "key_generation"}
                )
            raise

    def validate_key(self, key: bytes) -> bool:
        """
        Validate Fernet key format and structure.

        Args:
            key: Key bytes to validate

        Returns:
            bool: True if key is valid, False otherwise
        """
        try:
            if not isinstance(key, bytes):
                return False

            if len(key) != 44:  # Fernet keys are 44 bytes when base64 encoded
                return False

            # Try to create a Fernet instance to validate the key
            Fernet(key)
            return True

        except (ValueError, TypeError):  # malformed base64 / wrong key length
            return False

    def _log_security_event(self, event: str, details: dict[str, Any]) -> None:
        """Forward a security event to the injected logger.

        ``logger_instance`` may be an audit logger exposing
        ``log_security_event`` or a plain :class:`logging.Logger` (as passed by
        the Encrypt/Decrypt GUI); the latter receives an INFO record instead of
        raising ``AttributeError``.
        """
        log_event = getattr(self.logger_instance, "log_security_event", None)
        if callable(log_event):
            log_event(event, details)
        elif isinstance(self.logger_instance, logging.Logger):
            self.logger_instance.info("Security event %s: %s", event, details)

    def save_key(self, key: bytes, file_path: str) -> bool:
        """
        Save encryption key to file with proper permissions.

        Args:
            key: Key bytes to save
            file_path: Target file path

        Returns:
            bool: True if save successful, False otherwise

        Raises:
            PermissionError: If file cannot be written
            OSError: If file system error occurs
        """
        try:
            if not self.validate_key(key):
                raise ValueError("Invalid key format")

            # Ensure directory exists
            os.makedirs(os.path.dirname(file_path), exist_ok=True)

            with open(file_path, "wb") as key_file:
                key_file.write(key)

            # Set restrictive permissions (owner read/write only)
            try:
                os.chmod(file_path, 0o600)
            except OSError:
                pass  # Ignore permission errors on Windows

            if self.logger_instance:
                self._log_security_event(
                    "key_saved",
                    {
                        "file_path": file_path,
                        "timestamp": local_now().isoformat(),
                    },
                )

            return True

        except Exception as e:
            error_msg = f"Failed to save key: {e!s}"
            self.error_occurred.emit(error_msg)
            if self.hub_instance:
                self.hub_error_report.emit(
                    error_msg,
                    {"operation": "key_save", "file_path": file_path},
                )
            raise

    def load_key(self, file_path: str) -> bytes:
        """
        Load encryption key from file with validation.

        Args:
            file_path: Path to key file

        Returns:
            bytes: Loaded key bytes

        Raises:
            FileNotFoundError: If key file doesn't exist
            ValueError: If key format is invalid
            PermissionError: If file cannot be read
        """
        try:
            if not os.path.exists(file_path):
                raise FileNotFoundError(f"Key file not found: {file_path}")

            with open(file_path, "rb") as key_file:
                key = key_file.read()

            if not self.validate_key(key):
                raise ValueError("Invalid key format in file")

            if self.logger_instance:
                self._log_security_event(
                    "key_loaded",
                    {
                        "file_path": file_path,
                        "timestamp": local_now().isoformat(),
                    },
                )

            return key

        except Exception as e:
            error_msg = f"Failed to load key: {e!s}"
            self.error_occurred.emit(error_msg)
            if self.hub_instance:
                self.hub_error_report.emit(
                    error_msg,
                    {"operation": "key_load", "file_path": file_path},
                )
            raise

    def encrypt_file(
        self, file_path: str, key: bytes, output_path: str | None = None
    ) -> bool:
        """
        Encrypt a single file with progress tracking.

        Args:
            file_path: Path to file to encrypt
            key: Encryption key
            output_path: Optional output path (defaults to file_path +
                        '.encrypted')

        Returns:
            bool: True if encryption successful, False otherwise

        Raises:
            FileNotFoundError: If input file doesn't exist
            PermissionError: If file access denied
            Exception: If encryption fails
        """
        if not self.validate_key(key):
            return self._report_failure(
                "encrypt_file", file_path, ValueError("Invalid encryption key")
            )
        return self._encrypt_impl(file_path, output_path, Fernet(key).encrypt)

    def encrypt_file_with_password(
        self, file_path: str, password: str, output_path: str | None = None
    ) -> bool:
        """Encrypt a file into the versioned format (PBKDF2 + random salt).

        See the module docstring for the layout.  Returns False (and emits
        ``error_occurred``) on failure; the output is written atomically.
        """
        if not password:
            return self._report_failure(
                "encrypt_file", file_path, ValueError("Password must not be empty")
            )
        return self._encrypt_impl(
            file_path,
            output_path,
            lambda data: encrypt_with_password(data, password),
        )

    def decrypt_file_with_password(
        self, file_path: str, password: str, output_path: str | None = None
    ) -> bool:
        """Decrypt a password-encrypted file, auto-detecting its format.

        Files with the versioned header use the KDF parameters stored in it;
        files without a header are treated as legacy (unsalted SHA-256 key).
        Nothing is written unless authentication and decryption succeed.
        """
        return self._decrypt_impl(
            file_path,
            output_path,
            lambda blob: decrypt_with_password(blob, password),
        )

    def _report_failure(self, operation: str, file_path: str, exc: Exception) -> bool:
        verb = "Encryption" if operation.startswith("encrypt") else "Decryption"
        error_msg = f"{verb} failed for {file_path}: {exc!s}"
        self.error_occurred.emit(error_msg)
        if self.hub_instance:
            self.hub_error_report.emit(
                error_msg, {"operation": operation, "file_path": file_path}
            )
        self._error_count += 1
        return False

    def _encrypt_impl(
        self,
        file_path: str,
        output_path: str | None,
        transform: Callable[[bytes], bytes],
    ) -> bool:
        try:
            if not os.path.exists(file_path):
                raise FileNotFoundError(f"File not found: {file_path}")

            if output_path is None:
                output_path = file_path + self.ENCRYPTED_EXTENSION

            # Check if already encrypted
            if self.is_encrypted_path(file_path):
                self.error_occurred.emit("File is already encrypted")
                return False

            file_size = os.path.getsize(file_path)

            # Start operation
            self._start_operation(
                "encrypt_file",
                {
                    "file_path": file_path,
                    "output_path": output_path,
                    "file_size": file_size,
                },
            )

            # Emit milestone
            self.milestone_reached.emit(
                "encryption_started",
                {"file_path": file_path, "file_size": file_size},
            )

            if self._should_stop:
                self.operation_cancelled.emit("User requested cancellation")
                return False

            with open(file_path, "rb") as infile:
                data = infile.read()
            # Fernet encrypts the whole payload in memory; the output is only
            # written (atomically) once encryption has succeeded.
            encrypted_data = transform(data)
            _atomic_write(output_path, encrypted_data)
            processed_bytes = len(data)
            self._update_progress(
                processed_bytes, file_size, f"Encrypting {os.path.basename(file_path)}"
            )

            # Complete operation
            self._complete_operation(
                "encrypt_file",
                {
                    "file_path": file_path,
                    "output_path": output_path,
                    "bytes_processed": processed_bytes,
                },
            )

            self.milestone_reached.emit(
                "encryption_completed",
                {
                    "file_path": file_path,
                    "output_path": output_path,
                    "bytes_processed": processed_bytes,
                },
            )

            return True

        except Exception as e:  # crypto/IO boundary: surfaced via error_occurred
            logger.warning("Encryption failed for %s", file_path, exc_info=True)
            error_msg = f"Encryption failed for {file_path}: {e!s}"
            self.error_occurred.emit(error_msg)
            if self.hub_instance:
                self.hub_error_report.emit(
                    error_msg,
                    {"operation": "encrypt_file", "file_path": file_path},
                )
            self._error_count += 1
            return False

    def decrypt_file(
        self, file_path: str, key: bytes, output_path: str | None = None
    ) -> bool:
        """
        Decrypt a single file with progress tracking.

        Args:
            file_path: Path to encrypted file
            key: Decryption key
            output_path: Optional output path (defaults to removing .encrypted)

        Returns:
            bool: True if decryption successful, False otherwise

        Raises:
            FileNotFoundError: If input file doesn't exist
            ValueError: If file is not encrypted or corrupted
            InvalidToken: If key is incorrect
            PermissionError: If file access denied
        """
        if not self.validate_key(key):
            return self._report_failure(
                "decrypt_file", file_path, ValueError("Invalid decryption key")
            )
        fernet = Fernet(key)

        def _decrypt(blob: bytes) -> bytes:
            try:
                return fernet.decrypt(blob)
            except InvalidToken:
                raise ValueError("Invalid key or corrupted file") from None

        return self._decrypt_impl(file_path, output_path, _decrypt)

    def _decrypt_impl(
        self,
        file_path: str,
        output_path: str | None,
        transform: Callable[[bytes], bytes],
    ) -> bool:
        try:
            if not os.path.exists(file_path):
                raise FileNotFoundError(f"File not found: {file_path}")

            if not self.is_encrypted_path(file_path):
                self.error_occurred.emit("File is not encrypted")
                return False

            if output_path is None:
                output_path = self.strip_encrypted_suffix(file_path)

            file_size = os.path.getsize(file_path)

            # Start operation
            self._start_operation(
                "decrypt_file",
                {
                    "file_path": file_path,
                    "output_path": output_path,
                    "file_size": file_size,
                },
            )

            # Emit milestone
            self.milestone_reached.emit(
                "decryption_started",
                {"file_path": file_path, "file_size": file_size},
            )

            with open(file_path, "rb") as infile:
                encrypted_data = infile.read()

            if self._should_stop:
                self.operation_cancelled.emit("User requested cancellation")
                return False

            # Update progress
            self._update_progress(
                file_size // 2,
                file_size,
                f"Decrypting {os.path.basename(file_path)}",
            )

            # Authenticate and decrypt before touching the output path so a
            # wrong password or corrupted file never truncates an existing
            # plaintext copy; the write itself is atomic (temp file + rename).
            decrypted_data = transform(encrypted_data)
            _atomic_write(output_path, decrypted_data)

            # Update progress
            self._update_progress(file_size, file_size, "Decryption complete")

            # Complete operation
            self._complete_operation(
                "decrypt_file",
                {
                    "file_path": file_path,
                    "output_path": output_path,
                    "bytes_processed": file_size,
                },
            )

            self.milestone_reached.emit(
                "decryption_completed",
                {
                    "file_path": file_path,
                    "output_path": output_path,
                    "bytes_processed": file_size,
                },
            )

            return True

        except Exception as e:  # crypto/IO boundary: surfaced via error_occurred
            logger.warning("Decryption failed for %s", file_path, exc_info=True)
            error_msg = f"Decryption failed for {file_path}: {e!s}"
            self.error_occurred.emit(error_msg)
            if self.hub_instance:
                self.hub_error_report.emit(
                    error_msg,
                    {"operation": "decrypt_file", "file_path": file_path},
                )
            self._error_count += 1
            return False

    def encrypt_directory(
        self, directory_path: str, key: bytes, recursive: bool = True
    ) -> dict[str, Any]:
        """
        Encrypt all files in a directory with detailed results.

        Args:
            directory_path: Path to directory
            key: Encryption key
            recursive: Whether to process subdirectories

        Returns:
            Dict containing operation results
        """
        results: dict[str, Any] = {
            "total_files": 0,
            "successful": 0,
            "failed": 0,
            "errors": [],
            "duration": 0,
            "total_bytes": 0,
        }

        try:
            start_time = time.time()

            # Collect files to process
            files_to_process = []
            for root, dirs, files in os.walk(directory_path):
                if not recursive and root != directory_path:
                    continue

                for filename in files:
                    if not self.is_encrypted_path(filename):
                        file_path = os.path.join(root, filename)
                        files_to_process.append(file_path)

            results["total_files"] = len(files_to_process)

            # Start batch operation
            self._start_operation(
                "encrypt_directory",
                {
                    "directory_path": directory_path,
                    "total_files": results["total_files"],
                    "recursive": recursive,
                },
            )

            # Process each file
            for i, file_path in enumerate(files_to_process):
                if self._should_stop:
                    self.operation_cancelled.emit(
                        "User requested cancellation"
                    )
                    break

                try:
                    file_size = os.path.getsize(file_path)
                    results["total_bytes"] += file_size

                    # Update overall progress
                    self._update_progress(
                        i,
                        len(files_to_process),
                        f"Encrypting file {i+1} of {len(files_to_process)}",
                    )

                    if self.encrypt_file(file_path, key):
                        results["successful"] += 1
                    else:
                        results["failed"] += 1
                        results["errors"].append(
                            f"Failed to encrypt {file_path}"
                        )

                except Exception as e:  # per-file boundary: record and continue
                    logger.debug("Error processing %s", file_path, exc_info=True)
                    results["failed"] += 1
                    error_msg = f"Error processing {file_path}: {e!s}"
                    results["errors"].append(error_msg)

            results["duration"] = time.time() - start_time

            # Complete operation
            self._complete_operation("encrypt_directory", results)

            return results

        except Exception as e:  # batch boundary: surfaced via error_occurred
            logger.warning("Directory encryption failed", exc_info=True)
            error_msg = f"Directory encryption failed: {e!s}"
            self.error_occurred.emit(error_msg)
            results["errors"].append(error_msg)
            return results

    def decrypt_directory(
        self, directory_path: str, key: bytes, recursive: bool = True
    ) -> dict[str, Any]:
        """
        Decrypt all .encrypted files in directory with detailed results.

        Args:
            directory_path: Path to directory
            key: Decryption key
            recursive: Whether to process subdirectories

        Returns:
            Dict containing operation results
        """
        results: dict[str, Any] = {
            "total_files": 0,
            "successful": 0,
            "failed": 0,
            "errors": [],
            "duration": 0,
            "total_bytes": 0,
        }

        try:
            start_time = time.time()

            # Collect encrypted files to process
            files_to_process = []
            for root, dirs, files in os.walk(directory_path):
                if not recursive and root != directory_path:
                    continue

                for filename in files:
                    if filename.endswith(self.ENCRYPTED_EXTENSION):
                        file_path = os.path.join(root, filename)
                        files_to_process.append(file_path)

            results["total_files"] = len(files_to_process)

            # Start batch operation
            self._start_operation(
                "decrypt_directory",
                {
                    "directory_path": directory_path,
                    "total_files": results["total_files"],
                    "recursive": recursive,
                },
            )

            # Process each file
            for i, file_path in enumerate(files_to_process):
                if self._should_stop:
                    self.operation_cancelled.emit(
                        "User requested cancellation"
                    )
                    break

                try:
                    file_size = os.path.getsize(file_path)
                    results["total_bytes"] += file_size

                    # Update overall progress
                    self._update_progress(
                        i,
                        len(files_to_process),
                        f"Decrypting file {i+1} of {len(files_to_process)}",
                    )

                    if self.decrypt_file(file_path, key):
                        results["successful"] += 1
                    else:
                        results["failed"] += 1
                        results["errors"].append(
                            f"Failed to decrypt {file_path}"
                        )

                except Exception as e:  # per-file boundary: record and continue
                    logger.debug("Error processing %s", file_path, exc_info=True)
                    results["failed"] += 1
                    error_msg = f"Error processing {file_path}: {e!s}"
                    results["errors"].append(error_msg)

            results["duration"] = time.time() - start_time

            # Complete operation
            self._complete_operation("decrypt_directory", results)

            return results

        except Exception as e:  # batch boundary: surfaced via error_occurred
            logger.warning("Directory decryption failed", exc_info=True)
            error_msg = f"Directory decryption failed: {e!s}"
            self.error_occurred.emit(error_msg)
            results["errors"].append(error_msg)
            return results

    def stop(self):
        """
        Stop current operation gracefully.

        Sets internal cancellation flag and allows current chunk to complete
        before stopping. Safe to call multiple times.
        """
        self._should_stop = True
        if self._current_operation:
            self.operation_cancelled.emit(
                f"Stopping {self._current_operation}"
            )

    def is_running(self) -> bool:
        """
        Check if an operation is currently running.

        Returns:
            bool: True if operation in progress, False otherwise
        """
        return self._is_running

    def get_statistics(self) -> dict[str, Any]:
        """
        Get comprehensive operation statistics.

        Returns:
            Dict containing operation statistics
        """
        uptime = time.time() - self._uptime_start

        return {
            "operations_completed": self._operations_completed,
            "total_bytes_processed": self._total_bytes_processed,
            "average_speed": (
                self._total_bytes_processed / uptime if uptime > 0 else 0
            ),
            "error_count": self._error_count,
            "uptime": uptime,
            "current_operation": self._current_operation,
            "is_running": self._is_running,
        }

    def get_performance_metrics(self) -> dict[str, Any]:
        """
        Get detailed performance metrics.

        Returns:
            Dict containing performance metrics
        """
        import psutil

        try:
            process = psutil.Process()
            memory_info = process.memory_info()

            return {
                "memory_usage": memory_info.rss,
                "cpu_percent": process.cpu_percent(),
                "operations_completed": self._operations_completed,
                "total_bytes_processed": self._total_bytes_processed,
                "error_count": self._error_count,
            }
        except ImportError:
            return {
                "memory_usage": 0,
                "cpu_percent": 0,
                "operations_completed": self._operations_completed,
                "total_bytes_processed": self._total_bytes_processed,
                "error_count": self._error_count,
            }

    def _start_operation(
        self, operation_type: str, parameters: dict[str, Any]
    ):
        """Start a new operation with tracking."""
        self._is_running = True
        self._should_stop = False
        self._current_operation = operation_type
        self._operation_start_time = time.time()

        self.operation_started.emit(operation_type, parameters)

        if self.hub_instance:
            self.hub_status_change.emit(
                "operation_started",
                {"operation_type": operation_type, "parameters": parameters},
            )

    def _complete_operation(
        self, operation_type: str, results: dict[str, Any]
    ):
        """Complete an operation with tracking."""
        self._is_running = False
        self._current_operation = None
        self._operations_completed += 1

        if "bytes_processed" in results:
            self._total_bytes_processed += results["bytes_processed"]

        duration = (
            time.time() - self._operation_start_time
            if self._operation_start_time
            else 0
        )

        completion_msg = (
            f"{operation_type} completed in {duration:.2f} seconds"
        )
        self.operation_complete.emit(completion_msg)

        if self.hub_instance:
            self.hub_status_change.emit(
                "operation_completed",
                {
                    "operation_type": operation_type,
                    "results": results,
                    "duration": duration,
                },
            )

    def _update_progress(self, current: int, total: int, message: str):
        """Update progress with throttling."""
        current_time = time.time()

        # Throttle progress updates
        if (
            current_time - self._last_progress_update
            < self._progress_update_interval
        ):
            return

        self._last_progress_update = current_time

        # Emit progress signals
        self.progress_updated.emit(current, total, message)
        self.file_progress.emit(current, total)

        # Calculate percentage for hub
        percentage = int((current / total) * 100) if total > 0 else 0
        self.hub_progress_update.emit(percentage, message)
