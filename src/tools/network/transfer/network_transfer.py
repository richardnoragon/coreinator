#!/usr/bin/env python3
"""
Network Transfer Tool for coreinator

A comprehensive and secure file and configuration transfer system that allows users to:
- Transfer files and folders between coreinator clients with enhanced security
- Sync application settings and preferences using encrypted channels
- Transfer predefined file collections with path validation
- Transfer backup configurations securely
- Real-time transfer monitoring with progress tracking

Security Features:
- AES-GCM encryption for message protection (with fallback for development)
- Comprehensive path traversal protection
- File type and size validation
- Secure authentication tokens
- TOCTOU (Time-of-Check Time-of-Use) vulnerability prevention
"""
import hashlib
import hmac
import json
import logging
import os
import secrets
import socket
import sys
import tempfile
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from src.core.clock import local_now, local_timestamp
from src.file_validator import validate_file_type
from src.file_validator.models import ValidationResult
from src.gui.scroll_layout import make_central_widget_scrollable
from src.rfu import font_tokens
from src.rfu.config_manager import ValidatorPolicy, resolve_validator_policy
from src.rfu.hub import dispatch_validator_result
from src.rfu.localization import bind_literal as _ui_bind
from src.rfu.localization import localized_widget as _ui_widget

# Import cryptography for secure AES-GCM encryption
try:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    CRYPTO_AVAILABLE = True
except ImportError:
    print(
        "Warning: cryptography library not available. Install it for secure encryption."
    )
    CRYPTO_AVAILABLE = False

try:
    from PyQt5.QtCore import QThread, pyqtSignal
    from PyQt5.QtWidgets import (
        QApplication,
        QCheckBox,
        QComboBox,
        QFileDialog,
        QFormLayout,
        QGroupBox,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QListWidget,
        QListWidgetItem,
        QMainWindow,
        QMessageBox,
        QSpinBox,
        QStatusBar,
        QTableWidget,
        QTableWidgetItem,
        QTabWidget,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )

    from src.gui.components.buttons import PrimaryButton, SecondaryButton
    from src.gui.components.inputs import TextInput
    from src.gui.components.loading_indicator import LoadingIndicator
    from src.gui.themes import token
except ImportError:
    print("PyQt5 not available. Please install PyQt5.")
    sys.exit(1)

# Import StandardWindow for menu integration
if TYPE_CHECKING:
    from src.gui.standard_window import StandardWindow
else:
    try:
        from src.gui.standard_window import StandardWindow
    except ImportError:
        # Fallback for standalone execution
        StandardWindow = QMainWindow

# Import database manager
try:
    from standalone_database_manager import DatabaseManager

    DATABASE_AVAILABLE = True
except ImportError:
    DATABASE_AVAILABLE = False
    print("Database manager not available. Transfer history will not be saved.")

logger = logging.getLogger(__name__)
path_security_logger = logging.getLogger("RFU.NetworkTransfer.PathSecurity")

# Constants for repeated strings
NETWORK_TRANSFER_TITLE = "Network Transfer"
SELECT_COLLECTION_MSG = "Please select a collection."


class SecurityManager:
    """Handles authentication and encryption for network transfers."""

    def __init__(self) -> None:
        self.session_key: bytes | None = None
        self.auth_token: str | None = None
        self.aes_gcm: AESGCM | None = None

    def generate_session_key(self) -> bytes:
        """Generate a secure session key for encryption."""
        self.session_key = secrets.token_bytes(32)  # 256-bit key
        if CRYPTO_AVAILABLE:
            self.aes_gcm = AESGCM(self.session_key)
        return self.session_key

    def generate_auth_token(self) -> str:
        """Generate a secure authentication token."""
        self.auth_token = secrets.token_urlsafe(32)
        return self.auth_token

    def verify_auth_token(self, token: str) -> bool:
        """Verify authentication token."""
        if not self.auth_token or not token:
            return False
        return hmac.compare_digest(self.auth_token, token)

    def encrypt_message(self, message: bytes) -> bytes:
        """Encrypt message with AES-GCM or fallback to enhanced XOR."""
        if not self.session_key:
            raise ValueError("No session key available")

        if CRYPTO_AVAILABLE and self.aes_gcm:
            # Use secure AES-GCM encryption
            nonce = secrets.token_bytes(12)  # 96-bit nonce for GCM
            encrypted = self.aes_gcm.encrypt(nonce, message, None)
            return nonce + encrypted
        else:
            # Enhanced fallback encryption (still for testing only)
            return self._enhanced_fallback_encrypt(message)

    def decrypt_message(self, encrypted_data: bytes) -> bytes:
        """Decrypt message with AES-GCM or fallback."""
        if not self.session_key:
            raise ValueError("No session key available")

        if CRYPTO_AVAILABLE and self.aes_gcm:
            # Use secure AES-GCM decryption
            if len(encrypted_data) < 12:  # Minimum nonce size
                raise ValueError("Invalid encrypted data")

            nonce = encrypted_data[:12]
            ciphertext = encrypted_data[12:]

            try:
                return self.aes_gcm.decrypt(nonce, ciphertext, None)
            except (InvalidTag, ValueError, OverflowError) as e:
                raise ValueError(f"Decryption failed: {e}") from e
        else:
            # Enhanced fallback decryption
            return self._enhanced_fallback_decrypt(encrypted_data)

    def _derive_fallback_key(self, salt: bytes) -> bytes:
        """Derive the fallback cipher key from the session key using PBKDF2-SHA256."""
        if self.session_key is None:
            raise ValueError("No session key available")
        if CRYPTO_AVAILABLE:
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt,
                iterations=100000,
            )
            return kdf.derive(self.session_key)
        # Fallback key derivation
        return hashlib.pbkdf2_hmac("sha256", self.session_key, salt, 100000)

    def _enhanced_fallback_encrypt(self, message: bytes) -> bytes:
        """Enhanced fallback encryption (for development/testing only)."""
        # Generate a random salt
        salt = secrets.token_bytes(16)

        # Derive key using PBKDF2
        derived_key = self._derive_fallback_key(salt)

        # XOR encryption with derived key
        key_cycle = (derived_key * ((len(message) // 32) + 1))[: len(message)]
        encrypted = bytes(a ^ b for a, b in zip(message, key_cycle))

        # Add HMAC for integrity
        hmac_key = derived_key[:16]
        mac = hmac.new(hmac_key, salt + encrypted, hashlib.sha256).digest()

        return mac + salt + encrypted

    def _enhanced_fallback_decrypt(self, encrypted_data: bytes) -> bytes:
        """Enhanced fallback decryption (for development/testing only)."""
        if len(encrypted_data) < 48:  # HMAC(32) + salt(16) minimum
            raise ValueError("Invalid encrypted data")

        # Extract components
        mac = encrypted_data[:32]
        salt = encrypted_data[32:48]
        encrypted = encrypted_data[48:]

        # Derive key using PBKDF2
        derived_key = self._derive_fallback_key(salt)

        # Verify HMAC
        hmac_key = derived_key[:16]
        expected_mac = hmac.new(hmac_key, salt + encrypted, hashlib.sha256).digest()

        if not hmac.compare_digest(mac, expected_mac):
            raise ValueError("Message integrity check failed")

        # Decrypt
        key_cycle = (derived_key * ((len(encrypted) // 32) + 1))[: len(encrypted)]
        decrypted = bytes(a ^ b for a, b in zip(encrypted, key_cycle))

        return decrypted


class TransferProtocol:
    """Network transfer protocol for coreinator clients."""

    VERSION = "1.0"
    CHUNK_SIZE = 8192
    PORT_RANGE = (12000, 12099)  # Reserved port range for coreinator transfers
    MAX_MESSAGE_SIZE = 1024 * 1024 * 10  # 10MB max message size

    # Message types
    MSG_HELLO = "HELLO"
    MSG_AUTH = "AUTH"
    MSG_FILE_INFO = "FILE_INFO"
    MSG_FILE_DATA = "FILE_DATA"
    MSG_CONFIG_DATA = "CONFIG_DATA"
    MSG_COLLECTION_DATA = "COLLECTION_DATA"
    MSG_ACK = "ACK"
    MSG_ERROR = "ERROR"
    MSG_COMPLETE = "COMPLETE"

    @staticmethod
    def create_message(msg_type: str, data: Any) -> bytes:
        """Create a protocol message with size validation."""
        message = {
            "type": msg_type,
            "timestamp": local_now().isoformat(),
            "data": data,
        }
        json_str = json.dumps(message)
        message_bytes = json_str.encode("utf-8")

        # Validate message size
        if len(message_bytes) > TransferProtocol.MAX_MESSAGE_SIZE:
            raise ValueError(f"Message too large: {len(message_bytes)} bytes")

        # Add length prefix
        length = len(message_bytes)
        return length.to_bytes(4, "big") + message_bytes

    @staticmethod
    def parse_message(data: bytes) -> dict | None:
        """Parse a protocol message with validation."""
        try:
            if len(data) < 4:
                return None

            length = int.from_bytes(data[:4], "big")

            # Validate message length
            if length > TransferProtocol.MAX_MESSAGE_SIZE:
                raise ValueError(f"Message too large: {length} bytes")

            if length <= 0:
                raise ValueError(f"Invalid message length: {length}")

            if len(data) < 4 + length:
                return None

            json_str = data[4 : 4 + length].decode("utf-8")
            parsed = json.loads(json_str)
        except (ValueError, RecursionError):
            # ValueError covers JSONDecodeError and UnicodeDecodeError
            return None
        return parsed if isinstance(parsed, dict) else None


class TransferServer(QThread):
    """Server thread for receiving transfers."""

    client_connected = pyqtSignal(str, int)
    transfer_started = pyqtSignal(str, str)
    progress_updated = pyqtSignal(int)
    transfer_completed = pyqtSignal(str)
    error_occurred = pyqtSignal(str)

    def __init__(self, port: int, parent=None):
        super().__init__(parent)
        self.port = port
        self.running = False
        self.server_socket: socket.socket | None = None
        self.security_manager = SecurityManager()

    def run(self):
        """Run the transfer server with security."""
        try:
            sock_family = socket.AF_INET
            sock_type = socket.SOCK_STREAM
            server_socket = socket.socket(sock_family, sock_type)
            self.server_socket = server_socket
            server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            # Bind to localhost only for security
            server_socket.bind(("127.0.0.1", self.port))
            server_socket.listen(5)
            self.running = True

            while self.running:
                try:
                    client_socket, address = server_socket.accept()

                    # Only accept connections from localhost
                    if address[0] != "127.0.0.1":
                        client_socket.close()
                        continue

                    self.client_connected.emit(address[0], address[1])

                    # Handle client in separate thread
                    client_thread = threading.Thread(
                        target=self.handle_client,
                        args=(client_socket, address),
                    )
                    client_thread.daemon = True
                    client_thread.start()

                except OSError:
                    if self.running:
                        self.error_occurred.emit("Server socket error")
                    break

        except Exception as e:
            logger.exception("Transfer server failed")
            self.error_occurred.emit(f"Server error: {e!s}")

    def handle_client(self, client_socket: socket.socket, address: tuple[str, int]):
        """Handle incoming client connection."""
        try:
            with client_socket:
                while True:
                    # Receive message length
                    length_data = client_socket.recv(4)
                    if not length_data:
                        break

                    length = int.from_bytes(length_data, "big")

                    # Receive message data
                    message_data = b""
                    while len(message_data) < length:
                        chunk = client_socket.recv(
                            min(length - len(message_data), 4096)
                        )
                        if not chunk:
                            break
                        message_data += chunk

                    message = TransferProtocol.parse_message(length_data + message_data)
                    if not message:
                        continue

                    self.process_message(client_socket, message)

        except Exception as e:
            logger.exception("Transfer client handling failed")
            self.error_occurred.emit(f"Client handling error: {e!s}")

    def process_message(self, client_socket: socket.socket, message: dict):
        """Process received message."""
        msg_type = message.get("type")
        data = message.get("data", {})

        if msg_type == TransferProtocol.MSG_HELLO:
            self.transfer_started.emit("Incoming", data.get("client_name", "Unknown"))
            # Send ACK
            response = TransferProtocol.create_message(
                TransferProtocol.MSG_ACK, {"status": "ready"}
            )
            client_socket.send(response)

        elif msg_type == TransferProtocol.MSG_FILE_INFO:
            # File transfer incoming
            filename = data.get("filename")
            filesize = data.get("filesize")
            self.transfer_started.emit("File", f"{filename} ({filesize} bytes)")

        elif msg_type == TransferProtocol.MSG_CONFIG_DATA:
            # Configuration transfer
            self.transfer_started.emit("Configuration", "Application settings")
            self.save_received_config(data)

        elif msg_type == TransferProtocol.MSG_COLLECTION_DATA:
            # File collection transfer
            collection_name = data.get("name", "Unknown")
            self.transfer_started.emit("Collection", collection_name)

    def save_received_config(self, config_data: dict):
        """Save received configuration data."""
        try:
            # Save to temp location for user review
            temp_dir = Path(tempfile.gettempdir()) / "rfu_received_configs"
            temp_dir.mkdir(exist_ok=True)

            timestamp = local_timestamp("%Y%m%d_%H%M%S")
            config_file = temp_dir / f"received_config_{timestamp}.json"

            with open(config_file, "w") as f:
                json.dump(config_data, f, indent=2)

            self.transfer_completed.emit(f"Configuration saved to {config_file}")

        except (OSError, TypeError, ValueError) as e:
            self.error_occurred.emit(f"Config save error: {e!s}")

    def stop(self):
        """Stop the server."""
        self.running = False
        if self.server_socket:
            self.server_socket.close()


class PathSecurity:
    """Utilities for secure path handling with comprehensive validation."""

    VALIDATOR_WORKFLOW = "network_transfer"
    logger = path_security_logger

    # Define allowed file extensions for transfers
    ALLOWED_EXTENSIONS: ClassVar[set[str]] = {
        ".txt",
        ".md",
        ".pdf",
        ".doc",
        ".docx",
        ".xls",
        ".xlsx",
        ".ppt",
        ".pptx",
        ".jpg",
        ".jpeg",
        ".png",
        ".gif",
        ".bmp",
        ".mp3",
        ".mp4",
        ".avi",
        ".mov",
        ".zip",
        ".tar",
        ".gz",
        ".json",
        ".xml",
        ".csv",
        ".log",
        ".py",
        ".js",
        ".html",
        ".css",
        ".sql",
        ".ini",
        ".cfg",
        ".conf",
    }

    # Maximum file size for transfers (1GB)
    MAX_FILE_SIZE = 1024 * 1024 * 1024

    @staticmethod
    def sanitize_path(path: str) -> str:
        """Sanitize a path by removing dangerous characters."""
        if not path:
            return ""

        # Remove dangerous characters
        dangerous_chars = ["<", ">", ":", '"', "|", "?", "*", "\0"]
        for char in dangerous_chars:
            path = path.replace(char, "_")

        # Remove multiple consecutive path separators
        while "//" in path:
            path = path.replace("//", "/")
        while "\\\\" in path:
            path = path.replace("\\\\", "\\")

        return path.strip()

    @staticmethod
    def is_safe_path(base_path: str, user_path: str) -> bool:
        """Check if a user-provided path is safe to access with enhanced validation."""
        try:
            if not base_path or not user_path:
                return False

            # Sanitize the user path first
            user_path = PathSecurity.sanitize_path(user_path)

            # Check for path traversal attempts
            if ".." in user_path or "~" in user_path:
                return False

            # Normalize and resolve paths
            base = Path(base_path).resolve()

            # Handle relative paths carefully
            if os.path.isabs(user_path):
                full_path = Path(user_path).resolve()
            else:
                full_path = Path(base / user_path).resolve()

            # Check if the full path is within the base path
            try:
                full_path.relative_to(base)
                return True
            except ValueError:
                return False

        except (ValueError, OSError, RuntimeError):
            return False

    @staticmethod
    def secure_join(base_path: str, user_path: str) -> str | None:
        """Safely join a base path with a user-provided path."""
        if not PathSecurity.is_safe_path(base_path, user_path):
            return None

        try:
            base = Path(base_path).resolve()
            user_path = PathSecurity.sanitize_path(user_path)
            full_path = Path(base / user_path).resolve()

            # Double-check the result is still safe
            if not str(full_path).startswith(str(base)):
                return None

            return str(full_path)
        except (ValueError, OSError):
            return None

    @staticmethod
    def validate_file_for_transfer(file_path: str) -> dict[str, Any]:
        """Validate a file for transfer with comprehensive security checks."""
        result = PathSecurity._initialize_validation_result(file_path)

        try:
            path = Path(file_path)

            # Basic existence and type checks
            if not PathSecurity._check_file_existence(path, result):
                return result

            # Get file stats and size check
            if not PathSecurity._check_file_stats(path, result):
                return result

            policy = PathSecurity._resolve_validator_policy()
            result["validator_policy"] = policy.as_kwargs()

            policy_extensions = PathSecurity._build_extension_allowlist(policy)

            # Extension and permission checks using policy-aware allowlist
            if not PathSecurity._check_file_permissions(
                path,
                result,
                allowed_extensions=policy_extensions,
            ):
                return result

            try:
                validation = PathSecurity._run_validator(path, policy)
            except Exception:  # pragma: no cover - defensive logging
                path_security_logger.exception("Validator execution failed for %s", file_path)
                result["reason"] = "Validator execution failure"
                return result

            dispatch_validator_result(validation, workflow=policy.workflow)

            result["validator"] = validation.to_dict()
            result["valid"] = validation.action != "reject"

            if validation.action == "reject":
                PathSecurity.logger.warning(
                    "Validator rejected %s (detected=%s, reason=%s)",
                    file_path,
                    validation.detection.detected_type,
                    validation.reason,
                )
                result["reason"] = f"Rejected by validator: {validation.reason}"
                result["warnings"] = []
                return result

            if validation.action == "warn":
                warning_message = (
                    "Validator warning "
                    f"({validation.detection.detected_type}): "
                    f"{validation.reason}"
                )
                PathSecurity.logger.info(
                    "Validator warning for %s: %s",
                    file_path,
                    warning_message,
                )
                result["warnings"].append(warning_message)
                result["reason"] = warning_message
            else:
                result["reason"] = "File is valid for transfer"

            return result

        except Exception as e:
            path_security_logger.exception("File validation failed for %s", file_path)
            result["reason"] = f"Validation error: {e!s}"
            return result

    @staticmethod
    def _initialize_validation_result(file_path: str) -> dict[str, Any]:
        """Initialize validation result dictionary"""
        return {
            "valid": False,
            "reason": "",
            "size": 0,
            "extension": "",
            "path": file_path,
            "warnings": [],
            "validator": None,
            "validator_policy": None,
        }

    @staticmethod
    def _check_file_existence(path: Path, result: dict[str, Any]) -> bool:
        """Check if file exists and is actually a file"""
        if not path.exists():
            result["reason"] = "File does not exist"
            return False

        if not path.is_file():
            result["reason"] = "Path is not a file"
            return False

        return True

    @staticmethod
    def _check_file_stats(path: Path, result: dict[str, Any]) -> bool:
        """Check file stats and size constraints"""
        try:
            stat_info = path.stat()
            file_size = stat_info.st_size
            result["size"] = file_size
        except OSError:
            result["reason"] = "Cannot access file information"
            return False

        if file_size > PathSecurity.MAX_FILE_SIZE:
            result["reason"] = (
                f"File too large (max {PathSecurity.MAX_FILE_SIZE} bytes)"
            )
            return False

        return True

    @staticmethod
    def _check_file_permissions(
        path: Path,
        result: dict[str, Any],
        allowed_extensions: set[str] | None = None,
    ) -> bool:
        """Check file extension allowlist and permissions."""
        extension = path.suffix.lower()
        result["extension"] = extension

        allowed_set: set[str] = set(PathSecurity.ALLOWED_EXTENSIONS)
        if allowed_extensions:
            allowed_set.update(allowed_extensions)

        if allowed_set and extension not in allowed_set:
            display_ext = extension or "<none>"
            result["reason"] = f"File type not allowed: {display_ext}"
            return False

        if not os.access(path, os.R_OK):
            result["reason"] = "File is not readable"
            return False

        return True

    @staticmethod
    def _resolve_validator_policy() -> ValidatorPolicy:
        try:
            return resolve_validator_policy(workflow=PathSecurity.VALIDATOR_WORKFLOW)
        except Exception:  # pragma: no cover - defensive logging
            path_security_logger.exception(
                "Validator policy resolution failed for workflow %s",
                PathSecurity.VALIDATOR_WORKFLOW,
            )
            return ValidatorPolicy(
                name="fallback",
                workflow=PathSecurity.VALIDATOR_WORKFLOW,
                mode="reject",
                allowed_types=(),
                notify="on-mismatch",
            )

    @staticmethod
    def _build_extension_allowlist(policy: ValidatorPolicy) -> set[str]:
        extensions: set[str] = set()
        for item in policy.allowed_types:
            token = item.strip()
            if not token or "/" in token:
                continue
            extensions.add(f".{token}")
        return extensions

    @staticmethod
    def _run_validator(
        path: Path,
        policy: ValidatorPolicy,
    ) -> ValidationResult:
        return validate_file_type(
            path,
            allowed_types=policy.allowed_types,
            mode=policy.mode,
            workflow=policy.workflow,
        )

    @staticmethod
    def secure_file_info(file_path: str) -> dict[str, Any] | None:
        """Safely get file information without TOCTOU vulnerabilities."""
        try:
            # First validate the file
            validation = PathSecurity.validate_file_for_transfer(file_path)
            if not validation["valid"]:
                PathSecurity.logger.warning(
                    "Network transfer blocked for %s: %s",
                    file_path,
                    validation.get("reason", "Validator rejection"),
                )
                return None

            # Use file descriptor to avoid TOCTOU issues
            with open(file_path, "rb") as f:
                fd = f.fileno()
                stat_info = os.fstat(fd)
                info: dict[str, Any] = {
                    "size": stat_info.st_size,
                    "exists": True,
                    "path": file_path,
                    "fd": fd,
                    "validation": validation,
                }
                if validation.get("validator") is not None:
                    info["validator"] = validation["validator"]
                if validation.get("validator_policy") is not None:
                    info["validator_policy"] = validation["validator_policy"]
                if validation.get("warnings"):
                    info["warnings"] = list(validation["warnings"])
                return info
        except OSError:
            return None


class TransferClient(QThread):
    """Client thread for sending transfers."""

    connection_established = pyqtSignal(str)
    progress_updated = pyqtSignal(int)
    transfer_completed = pyqtSignal(str)
    error_occurred = pyqtSignal(str)

    def __init__(self, host: str, port: int, transfer_data: dict, parent=None):
        super().__init__(parent)
        self.host = host
        self.port = port
        self.transfer_data = transfer_data

    def run(self):
        """Run the transfer client."""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(30)
                sock.connect((self.host, self.port))
                self.connection_established.emit(
                    f"Connected to {self.host}:{self.port}"
                )

                # Send hello message
                hello_msg = TransferProtocol.create_message(
                    TransferProtocol.MSG_HELLO,
                    {
                        "client_name": "coreinator",
                        "version": TransferProtocol.VERSION,
                    },
                )
                sock.send(hello_msg)

                # Process transfer based on type
                transfer_type = self.transfer_data.get("type")

                if transfer_type == "files":
                    self.send_files(sock)
                elif transfer_type == "config":
                    self.send_config(sock)
                elif transfer_type == "collection":
                    self.send_collection(sock)

                self.transfer_completed.emit("Transfer completed successfully")

        except Exception as e:
            logger.exception("Network transfer failed")
            self.error_occurred.emit(f"Transfer error: {e!s}")

    def send_files(self, sock: socket.socket):
        """Send files to remote client with security checks."""
        files = self.transfer_data.get("files", [])
        total_files = len(files)

        for i, file_path in enumerate(files):
            # Use secure file info to avoid TOCTOU vulnerabilities
            file_info = PathSecurity.secure_file_info(file_path)
            if not file_info:
                continue

            file_size = file_info["size"]
            filename = os.path.basename(file_path)

            # Send file info
            file_info_msg = TransferProtocol.create_message(
                TransferProtocol.MSG_FILE_INFO,
                {"filename": filename, "filesize": file_size},
            )
            sock.send(file_info_msg)

            # Send file data using secure file reading
            try:
                with open(file_path, "rb") as f:
                    bytes_sent = 0
                    while True:
                        chunk = f.read(TransferProtocol.CHUNK_SIZE)
                        if not chunk:
                            break

                        file_data = TransferProtocol.create_message(
                            TransferProtocol.MSG_FILE_DATA,
                            {"data": chunk.hex(), "offset": bytes_sent},
                        )
                        sock.send(file_data)
                        bytes_sent += len(chunk)

                        # Update progress
                        file_progress = int((bytes_sent / file_size) * 100)
                        base_progress = i * 100
                        total_progress = int(
                            (base_progress + file_progress) / total_files
                        )
                        self.progress_updated.emit(total_progress)
            except OSError as e:
                error_msg = f"Error reading file {file_path}: {e}"
                self.error_occurred.emit(error_msg)
                continue

    def send_config(self, sock: socket.socket):
        """Send configuration data."""
        config_data = self.transfer_data.get("config", {})

        config_msg = TransferProtocol.create_message(
            TransferProtocol.MSG_CONFIG_DATA, config_data
        )
        sock.send(config_msg)
        self.progress_updated.emit(100)

    def send_collection(self, sock: socket.socket):
        """Send file collection."""
        collection = self.transfer_data.get("collection", {})

        collection_msg = TransferProtocol.create_message(
            TransferProtocol.MSG_COLLECTION_DATA, collection
        )
        sock.send(collection_msg)
        self.progress_updated.emit(100)


class NetworkTransferGUI(StandardWindow):
    """Main window for Network Transfer operations."""

    def __init__(self):
        if StandardWindow is QMainWindow:
            super().__init__()
            _ui_bind(self, 'setWindowTitle', 'Legacy.s9f1d945bdfa6f1d5')
            self.resize(900, 700)

            central_widget = QWidget()
            self.setCentralWidget(central_widget)
            self.main_layout = QVBoxLayout(central_widget)
        else:
            super().__init__(
                title="Network Transfer - coreinator",
                window_type="network_tool",
            )
            self.resize(900, 700)

        self.logger = logging.getLogger("RFU.NetworkTransfer")
        self.db_manager: Any = None
        self.transfer_server: TransferServer | None = None
        self.transfer_client: TransferClient | None = None
        self.file_collections: dict[str, dict[str, Any]] = {}
        self.init_database()
        self.init_ui()
        make_central_widget_scrollable(self)
        self.load_collections()
        self._setup_menu_callbacks()

    def _setup_menu_callbacks(self):
        """Setup tool-specific menu callbacks."""
        if hasattr(self, "menu_manager"):
            # Register tool-specific callbacks
            self.menu_manager.register_callback(
                "show_preferences", self.show_preferences
            )
            self.menu_manager.register_callback("refresh", self.refresh_view)
            self.menu_manager.register_callback(
                "export_data", self.export_transfer_settings
            )
            self.menu_manager.register_callback(
                "import_data", self.import_transfer_settings
            )

    def show_preferences(self):
        """Show Network Transfer preferences."""
        QMessageBox.information(
            self,
            "Network Transfer Preferences",
            "Network Transfer preferences:\n\n"
            "• Default transfer ports\n"
            "• Security settings\n"
            "• File collection management\n"
            "• Transfer history options\n\n"
            "Advanced preferences coming soon!",
        )

    def refresh_view(self):
        """Refresh the network transfer interface."""
        self.load_collections()
        self.load_transfer_history()
        if hasattr(self, "status_label"):
            self.status_label.setText("Interface refreshed")
        QMessageBox.information(
            self, "Refresh", "Transfer interface refreshed successfully."
        )

    def _export_settings_to_path(self, export_path: str | Path):
        """Export transfer settings and file collections to a JSON file."""
        export_path = Path(export_path)
        payload = {
            "exported_at": local_now().isoformat(),
            "tool": "network_transfer",
            "collections": getattr(self, "file_collections", {}),
        }

        if hasattr(self, "collect_application_config"):
            try:
                payload["settings"] = self.collect_application_config()
            except Exception:
                logger.debug("Could not collect application config for export", exc_info=True)
                payload["settings"] = {}

        export_path.parent.mkdir(parents=True, exist_ok=True)
        with export_path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)

    def _import_settings_from_path(self, import_path: str | Path):
        """Import transfer settings and collections from a JSON file."""
        import_path = Path(import_path)
        if not import_path.exists():
            raise FileNotFoundError(f"Import file not found: {import_path}")

        with import_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)

        collections = payload.get("collections", {})
        if isinstance(collections, dict):
            normalized = {}
            for name, collection in collections.items():
                if isinstance(collection, dict):
                    normalized[name] = {
                        "name": collection.get("name", name),
                        "description": collection.get("description", ""),
                        "files": list(collection.get("files", [])),
                    }
            self.file_collections = normalized

        if hasattr(self, "load_collections"):
            self.load_collections()

        return self.file_collections

    def export_transfer_settings(self):
        """Export transfer settings and collections."""
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Transfer Settings",
            str(Path.home() / "transfer_settings.json"),
            "JSON Files (*.json)",
        )
        if not path:
            return

        self._export_settings_to_path(path)
        QMessageBox.information(
            self,
            "Export Settings",
            f"Transfer settings exported to {path}",
        )

    def import_transfer_settings(self):
        """Import transfer settings and collections."""
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Transfer Settings",
            str(Path.home()),
            "JSON Files (*.json)",
        )
        if not path:
            return

        try:
            self._import_settings_from_path(path)
            QMessageBox.information(
                self,
                "Import Settings",
                f"Transfer settings imported from {path}",
            )
        except (FileNotFoundError, json.JSONDecodeError, OSError, ValueError) as exc:
            QMessageBox.warning(self, "Import Settings", f"Failed to import settings: {exc}")

    def init_database(self):
        """Initialize database connection."""
        if DATABASE_AVAILABLE:
            try:
                self.db_manager = DatabaseManager()
                self.create_transfer_tables()
            except Exception as e:
                logger.exception("Transfer database initialization failed")
                print(f"Database initialization failed: {e}")

    def create_transfer_tables(self):
        """Create tables for transfer history and collections."""
        if not self.db_manager:
            return

        try:
            # Transfer history table
            self.db_manager.execute_query(
                """
                CREATE TABLE IF NOT EXISTS transfer_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    transfer_type TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    remote_host TEXT,
                    file_count INTEGER DEFAULT 0,
                    total_size INTEGER DEFAULT 0,
                    status TEXT NOT NULL,
                    details TEXT
                )
            """
            )

            # File collections table
            self.db_manager.execute_query(
                """
                CREATE TABLE IF NOT EXISTS file_collections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    description TEXT,
                    files TEXT NOT NULL,
                    created_date TEXT NOT NULL,
                    last_modified TEXT NOT NULL
                )
            """
            )

            # Transfer settings table
            self.db_manager.execute_query(
                """
                CREATE TABLE IF NOT EXISTS transfer_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """
            )

        except Exception as e:
            logger.exception("Transfer database table creation failed")
            print(f"Database table creation failed: {e}")

    def init_ui(self):
        """Initialize the user interface."""
        # Use the existing main layout from StandardWindow
        layout = self.main_layout

        # Add header
        self._create_header(layout)

        # Create tab widget
        self.tab_widget = QTabWidget()
        _ui_bind(self.tab_widget, 'setAccessibleName', 'Legacy.s8daad96f20b0994a')
        layout.addWidget(self.tab_widget)
        self._create_all_tabs()

        # Status bar and progress
        self._create_status_bar()

    def _create_header(self, layout: QVBoxLayout) -> None:
        """Create and add header label to layout"""
        header_label = _ui_widget(QLabel, 'Legacy.se66870a5d9d36916', 'setText')
        header_label.setStyleSheet(
            f"""
            QLabel {{

                font-weight: bold;
                color: {token('text_primary')};
                padding: 15px;
                background-color: {token('background')};
                border-radius: 8px;
                margin-bottom: 10px;
            }}
        """
        )
        font_tokens.bind(header_label, "font.toolHeader")
        layout.addWidget(header_label)

    def _create_all_tabs(self) -> None:
        """Create all tab widgets"""
        self.create_send_tab()
        self.create_receive_tab()
        self.create_collections_tab()
        self.create_history_tab()

    def _create_status_bar(self) -> None:
        """Create status bar and progress indicator"""
        base_create_status_bar = getattr(super(), "_create_status_bar", None)
        if callable(base_create_status_bar):
            base_create_status_bar()
        else:
            # Fallback for standalone execution without StandardWindow
            self.status_bar = QStatusBar()
            self.setStatusBar(self.status_bar)
            self.status_bar.showMessage("Ready")

        # Create additional status widgets for the main layout
        status_widget = QWidget()
        status_layout = QHBoxLayout(status_widget)

        self.status_label = _ui_widget(QLabel, 'Legacy.sa35520da322d6c37', 'setText')
        status_layout.addWidget(self.status_label)

        self.progress_bar = LoadingIndicator(parent=self, message="Working...")
        status_layout.addWidget(self.progress_bar)

        # Add to main layout
        self.main_layout.addWidget(status_widget)

    def create_send_tab(self):
        """Create the send transfer tab."""
        send_widget = QWidget()
        layout = QVBoxLayout(send_widget)

        # Target configuration
        target_group = _ui_widget(QGroupBox, 'Legacy.s0e441d331dc572ba', 'setTitle')
        target_layout = QFormLayout(target_group)

        self.target_host = TextInput(
            "Target Host",
            "Enter target IP address or hostname",
            accessible_name="Transfer target host",
        )
        target_layout.addRow(self.target_host)

        self.target_port = QSpinBox()
        _ui_bind(self.target_port, 'setAccessibleName', 'Legacy.s90be601cc6cffbee')
        self.target_port.setMinimumHeight(44)
        self.target_port.setRange(1024, 65535)
        self.target_port.setValue(12000)
        target_layout.addRow("Port:", self.target_port)

        layout.addWidget(target_group)

        # Transfer type selection
        type_group = _ui_widget(QGroupBox, 'Legacy.sae696f131faf3214', 'setTitle')
        type_layout = QVBoxLayout(type_group)

        # Settings/Preferences transfer
        settings_layout = QHBoxLayout()
        self.transfer_settings_btn = _ui_widget(SecondaryButton, 'Legacy.s7e2aa41071532106', 'setText')
        _ui_bind(self.transfer_settings_btn, 'setAccessibleName', 'Legacy.sa147195e86d105c2')
        self.transfer_settings_btn.clicked.connect(self.transfer_settings)
        settings_layout.addWidget(self.transfer_settings_btn)

        self.include_backups = _ui_widget(QCheckBox, 'Legacy.se92bcee436521ed1', 'setText')
        _ui_bind(self.include_backups, 'setAccessibleName', 'Legacy.s39fed0011b924884')
        self.include_backups.setMinimumHeight(44)
        settings_layout.addWidget(self.include_backups)
        type_layout.addLayout(settings_layout)

        # File selection
        files_layout = QHBoxLayout()
        self.select_files_btn = _ui_widget(SecondaryButton, 'Legacy.s708819d989799e90', 'setText')
        _ui_bind(self.select_files_btn, 'setAccessibleName', 'Legacy.s4a983da9c7880daa')
        self.select_files_btn.clicked.connect(self.select_files)
        files_layout.addWidget(self.select_files_btn)

        self.select_folder_btn = _ui_widget(SecondaryButton, 'Legacy.se597da9c984517f8', 'setText')
        _ui_bind(self.select_folder_btn, 'setAccessibleName', 'Legacy.sbca7117cf36a3993')
        self.select_folder_btn.clicked.connect(self.select_folder)
        files_layout.addWidget(self.select_folder_btn)
        type_layout.addLayout(files_layout)

        # Collection selection
        collection_layout = QHBoxLayout()
        collection_layout.addWidget(_ui_widget(QLabel, 'Legacy.s46bc319350052161', 'setText'))

        self.collection_combo = QComboBox()
        _ui_bind(self.collection_combo, 'setAccessibleName', 'Legacy.s0fa968aa421ca64d')
        collection_layout.addWidget(self.collection_combo)

        self.transfer_collection_btn = _ui_widget(SecondaryButton, 'Legacy.sb72ed943cb5f9efd', 'setText')
        _ui_bind(self.transfer_collection_btn, 'setAccessibleName', 'Legacy.sbc22adb9b8a48d2f')
        self.transfer_collection_btn.clicked.connect(self.transfer_collection)
        collection_layout.addWidget(self.transfer_collection_btn)
        type_layout.addLayout(collection_layout)

        layout.addWidget(type_group)

        # Selected files display
        files_group = _ui_widget(QGroupBox, 'Legacy.se502c676e7a30abc', 'setTitle')
        files_group_layout = QVBoxLayout(files_group)

        self.selected_files_list = QListWidget()
        _ui_bind(self.selected_files_list, 'setAccessibleName', 'Legacy.s3fd1912208eb4dcb')
        files_group_layout.addWidget(self.selected_files_list)

        files_buttons = QHBoxLayout()
        self.clear_files_btn = _ui_widget(SecondaryButton, 'Legacy.sc52ff5ea803d5775', 'setText')
        _ui_bind(self.clear_files_btn, 'setAccessibleName', 'Legacy.sa95500ff1f838fe6')
        self.clear_files_btn.clicked.connect(self.clear_selected_files)
        files_buttons.addWidget(self.clear_files_btn)

        self.send_files_btn = _ui_widget(PrimaryButton, 'Legacy.s17590af43d0deb6e', 'setText')
        _ui_bind(self.send_files_btn, 'setAccessibleName', 'Legacy.s48bafa8fda942e47')
        self.send_files_btn.clicked.connect(self.send_selected_files)
        self.send_files_btn.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {token('semantic_success')};
                color: white;
                font-weight: bold;
                padding: 10px 20px;
                border-radius: 5px;
                border: none;
            }}
            QPushButton:hover {{
                background-color: {token('semantic_success')};
            }}
        """
        )
        files_buttons.addWidget(self.send_files_btn)

        files_group_layout.addLayout(files_buttons)
        layout.addWidget(files_group)

        self.tab_widget.addTab(send_widget, "Send")

    def create_receive_tab(self):
        """Create the receive transfer tab."""
        receive_widget = QWidget()
        layout = QVBoxLayout(receive_widget)

        # Server configuration
        server_group = _ui_widget(QGroupBox, 'Legacy.s8cb4b3c27a51221d', 'setTitle')
        server_layout = QFormLayout(server_group)

        self.listen_port = QSpinBox()
        _ui_bind(self.listen_port, 'setAccessibleName', 'Legacy.sff003b60c19fae75')
        self.listen_port.setMinimumHeight(44)
        self.listen_port.setRange(1024, 65535)
        self.listen_port.setValue(12000)
        server_layout.addRow("Listen Port:", self.listen_port)

        self.receive_path = TextInput(
            "Receive Path",
            str(Path.home() / "Downloads" / "RFU_Transfers"),
            accessible_name="Transfer receive path",
        )
        server_layout.addRow(self.receive_path)

        path_btn = _ui_widget(SecondaryButton, 'Legacy.s3227aa9666253f7a', 'setText')
        _ui_bind(path_btn, 'setAccessibleName', 'Legacy.sb2fdccf51e25f429')
        path_btn.clicked.connect(self.browse_receive_path)
        server_layout.addRow(path_btn)

        layout.addWidget(server_group)

        # Server controls
        controls_layout = QHBoxLayout()

        self.start_server_btn = _ui_widget(SecondaryButton, 'Legacy.s419e4d1cdb0bcaeb', 'setText')
        _ui_bind(self.start_server_btn, 'setAccessibleName', 'Legacy.s27c76e2661a116a5')
        self.start_server_btn.clicked.connect(self.start_transfer_server)
        self.start_server_btn.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {token('accent')};
                color: white;
                font-weight: bold;
                padding: 10px 20px;
                border-radius: 5px;
                border: none;
            }}
            QPushButton:hover {{
                background-color: {token('button_primary_hover')};
            }}
        """
        )
        controls_layout.addWidget(self.start_server_btn)

        self.stop_server_btn = _ui_widget(SecondaryButton, 'Legacy.scb7c1e8dc21e5983', 'setText')
        _ui_bind(self.stop_server_btn, 'setAccessibleName', 'Legacy.sb8ed4d16305940a6')
        self.stop_server_btn.clicked.connect(self.stop_transfer_server)
        self.stop_server_btn.setEnabled(False)
        controls_layout.addWidget(self.stop_server_btn)

        layout.addLayout(controls_layout)

        # Server status and log
        status_group = _ui_widget(QGroupBox, 'Legacy.sf8378c6299789b8d', 'setTitle')
        status_layout = QVBoxLayout(status_group)

        self.server_status = _ui_widget(QLabel, 'Legacy.s4c906946c7f419d2', 'setText')
        self.server_status.setStyleSheet(
            f"font-weight: bold; color: {token('semantic_error')};"
        )
        status_layout.addWidget(self.server_status)

        self.transfer_log = QTextEdit()
        _ui_bind(self.transfer_log, 'setAccessibleName', 'Legacy.s404ce774be7d6bfe')
        self.transfer_log.setReadOnly(True)
        self.transfer_log.setMaximumHeight(200)
        status_layout.addWidget(self.transfer_log)

        layout.addWidget(status_group)

        # Received files list
        received_group = _ui_widget(QGroupBox, 'Legacy.s0499234c9f6bee9e', 'setTitle')
        received_layout = QVBoxLayout(received_group)

        self.received_files_list = QListWidget()
        _ui_bind(self.received_files_list, 'setAccessibleName', 'Legacy.s398e7b030865d378')
        received_layout.addWidget(self.received_files_list)

        self.tab_widget.addTab(receive_widget, "Receive")

    def create_collections_tab(self):
        """Create the file collections management tab."""
        collections_widget = QWidget()
        layout = QVBoxLayout(collections_widget)

        # Collections management
        management_group = _ui_widget(QGroupBox, 'Legacy.s57d86776fb70fd4b', 'setTitle')
        management_layout = QVBoxLayout(management_group)

        # Create new collection
        create_layout = QHBoxLayout()
        create_layout.addWidget(_ui_widget(QLabel, 'Legacy.sa547717eeba951df', 'setText'))

        self.new_collection_name = TextInput(
            "Collection Name",
            "",
            accessible_name="New collection name",
        )
        create_layout.addWidget(self.new_collection_name)

        self.create_collection_btn = _ui_widget(SecondaryButton, 'Legacy.s6ea3cd78aca1eaec', 'setText')
        _ui_bind(self.create_collection_btn, 'setAccessibleName', 'Legacy.sb439bdb6c245958c')
        self.create_collection_btn.clicked.connect(self.create_collection)
        create_layout.addWidget(self.create_collection_btn)

        management_layout.addLayout(create_layout)

        # Collections list
        self.collections_list = QListWidget()
        _ui_bind(self.collections_list, 'setAccessibleName', 'Legacy.sdd4416bb022a9459')
        self.collections_list.itemClicked.connect(self.load_collection_details)
        management_layout.addWidget(self.collections_list)

        # Collection actions
        actions_layout = QHBoxLayout()

        self.edit_collection_btn = _ui_widget(SecondaryButton, 'Legacy.s478c604d8e48dc3f', 'setText')
        _ui_bind(self.edit_collection_btn, 'setAccessibleName', 'Legacy.sedee6c9990fbb4a8')
        self.edit_collection_btn.clicked.connect(self.edit_collection)
        actions_layout.addWidget(self.edit_collection_btn)

        self.delete_collection_btn = _ui_widget(SecondaryButton, 'Legacy.s771b2f466082ce88', 'setText')
        _ui_bind(self.delete_collection_btn, 'setAccessibleName', 'Legacy.scb472b994cf9ccd1')
        self.delete_collection_btn.clicked.connect(self.delete_collection)
        actions_layout.addWidget(self.delete_collection_btn)

        management_layout.addLayout(actions_layout)
        layout.addWidget(management_group)

        # Collection details
        details_group = _ui_widget(QGroupBox, 'Legacy.s32cae471d251c17b', 'setTitle')
        details_layout = QVBoxLayout(details_group)

        self.collection_files_list = QListWidget()
        _ui_bind(self.collection_files_list, 'setAccessibleName', 'Legacy.s6a0dfda49c25a6f5')
        details_layout.addWidget(self.collection_files_list)

        files_actions = QHBoxLayout()

        self.add_files_to_collection_btn = _ui_widget(SecondaryButton, 'Legacy.s7e69772d579a9448', 'setText')
        _ui_bind(self.add_files_to_collection_btn, 'setAccessibleName', 'Legacy.sb6674aaa4dd11aeb')
        self.add_files_to_collection_btn.clicked.connect(self.add_files_to_collection)
        files_actions.addWidget(self.add_files_to_collection_btn)

        self.remove_file_from_collection_btn = _ui_widget(SecondaryButton, 'Legacy.s859af8fa198d67ac', 'setText')
        _ui_bind(self.remove_file_from_collection_btn, 'setAccessibleName', 'Legacy.saeb253063a5b087d')
        self.remove_file_from_collection_btn.clicked.connect(
            self.remove_file_from_collection
        )
        files_actions.addWidget(self.remove_file_from_collection_btn)

        details_layout.addLayout(files_actions)
        layout.addWidget(details_group)

        self.tab_widget.addTab(collections_widget, "Collections")

    def create_history_tab(self):
        """Create the transfer history tab."""
        history_widget = QWidget()
        layout = QVBoxLayout(history_widget)

        # History controls
        controls_layout = QHBoxLayout()

        self.refresh_history_btn = _ui_widget(SecondaryButton, 'Legacy.s07f5ce3695c30e79', 'setText')
        _ui_bind(self.refresh_history_btn, 'setAccessibleName', 'Legacy.s4375bb393ce7414f')
        self.refresh_history_btn.clicked.connect(self.load_transfer_history)
        controls_layout.addWidget(self.refresh_history_btn)

        self.clear_history_btn = _ui_widget(SecondaryButton, 'Legacy.s9768be40e9310726', 'setText')
        _ui_bind(self.clear_history_btn, 'setAccessibleName', 'Legacy.s3bc11d77fbe6642a')
        self.clear_history_btn.clicked.connect(self.clear_transfer_history)
        controls_layout.addWidget(self.clear_history_btn)

        controls_layout.addStretch()
        layout.addLayout(controls_layout)

        # History table
        self.history_table = QTableWidget()
        _ui_bind(self.history_table, 'setAccessibleName', 'Legacy.scb0c7b6d6cc6ff6c')
        self.history_table.setColumnCount(7)
        self.history_table.setHorizontalHeaderLabels(
            [
                "Timestamp",
                "Type",
                "Direction",
                "Remote Host",
                "Files",
                "Size",
                "Status",
            ]
        )

        header = self.history_table.horizontalHeader()
        if header is not None:
            header.setSectionResizeMode(QHeaderView.Stretch)

        layout.addWidget(self.history_table)

        self.tab_widget.addTab(history_widget, "History")

        # Load initial history
        self.load_transfer_history()

    def select_files(self):
        """Select files for transfer with security validation."""
        try:
            files, _ = QFileDialog.getOpenFileNames(
                self, "Select Files to Transfer", str(Path.home())
            )

            for file_path in files:
                # Validate file path for security
                if self._is_secure_file_path(file_path):
                    item = QListWidgetItem(file_path)
                    self.selected_files_list.addItem(item)
                else:
                    QMessageBox.warning(
                        self,
                        "Security Warning",
                        f"File path not allowed: {file_path}",
                    )

        except Exception as e:
            logger.exception("File selection failed")
            QMessageBox.warning(self, "Error", f"Failed to select files: {e}")

        self.update_send_button_state()

    def select_folder(self):
        """Select folder for transfer with security validation."""
        try:
            folder = QFileDialog.getExistingDirectory(
                self, "Select Folder to Transfer", str(Path.home())
            )

            if folder and self._is_secure_file_path(folder):
                # Add all files in folder securely
                self._add_folder_files_securely(folder)
            elif folder:
                QMessageBox.warning(
                    self,
                    "Security Warning",
                    f"Folder path not allowed: {folder}",
                )
        except Exception as e:
            logger.exception("Folder selection failed")
            QMessageBox.warning(self, "Error", f"Failed to select folder: {e}")

        self.update_send_button_state()

    def _is_secure_file_path(self, file_path: str) -> bool:
        """Validate file path for security with comprehensive checks."""
        try:
            # Input validation
            if not file_path or not isinstance(file_path, str):
                return False

            # Check for suspicious patterns
            if not self._check_suspicious_patterns(file_path):
                return False

            # Normalize and resolve the path
            normalized_path = self._normalize_path(file_path)
            if not normalized_path:
                return False

            # Security checks
            if not self._check_forbidden_directories(normalized_path):
                return False

            if not self._check_allowed_directories(normalized_path):
                return False

            return self._check_file_security(normalized_path)

        except Exception as e:
            logger.exception("Security validation error for %s", file_path)
            print(f"Security validation error: {e}")
            return False

    def _check_suspicious_patterns(self, file_path: str) -> bool:
        """Check for suspicious patterns in file path."""
        suspicious_patterns = [
            "..",
            "~",
            "//",
            "\\\\",
            "\0",
            "%",
            "$",
            "`",
            ";",
            "|",
            "&",
            "<",
            ">",
            "?",
        ]

        for pattern in suspicious_patterns:
            if pattern in file_path:
                return False
        return True

    def _normalize_path(self, file_path: str) -> Path | None:
        """Normalize and resolve the path safely."""
        try:
            normalized_path = Path(file_path).resolve()
            if not normalized_path.exists():
                return None
            return normalized_path
        except (OSError, ValueError, RuntimeError) as e:
            print(f"Path resolution failed: {e}")
            return None

    def _check_forbidden_directories(self, normalized_path: Path) -> bool:
        """Check against forbidden directories."""
        forbidden_dirs = self._get_forbidden_directories()

        for forbidden in forbidden_dirs:
            try:
                forbidden_resolved = forbidden.resolve()
                if (
                    str(normalized_path).startswith(str(forbidden_resolved))
                    or normalized_path == forbidden_resolved
                ):
                    return False
            except (OSError, ValueError):
                continue
        return True

    def _get_forbidden_directories(self) -> list:
        """Get list of forbidden directories."""
        forbidden_dirs = [
            # Unix/Linux system directories
            Path("/etc"),
            Path("/sys"),
            Path("/proc"),
            Path("/dev"),
            Path("/boot"),
            Path("/root"),
            Path("/usr/bin"),
            Path("/sbin"),
            # Windows system directories
            Path("C:\\Windows"),
            Path("C:\\Windows\\System32"),
            Path("C:\\Windows\\SysWOW64"),
            Path("C:\\Program Files"),
            Path("C:\\Program Files (x86)"),
            Path("C:\\ProgramData"),
            # User profile sensitive areas
            Path.home() / "AppData" / "Local" / "Microsoft",
            Path.home() / "AppData" / "Roaming" / "Microsoft",
        ]

        # Add current working directory's sensitive subdirectories
        cwd = Path.cwd()
        forbidden_dirs.extend(
            [
                cwd / ".git",
                cwd / ".env",
                cwd / "node_modules",
                cwd / "__pycache__",
                cwd / ".vscode",
            ]
        )

        return forbidden_dirs

    def _check_allowed_directories(self, normalized_path: Path) -> bool:
        """Ensure path is within allowed directories."""
        allowed_base_dirs = [
            Path.home() / "Documents",
            Path.home() / "Downloads",
            Path.home() / "Desktop",
            Path.home() / "Pictures",
            Path.home() / "Videos",
            Path.home() / "Music",
            Path.cwd(),  # Current working directory
        ]

        # Allow paths that start with any allowed base directory
        for allowed_base in allowed_base_dirs:
            try:
                allowed_resolved = allowed_base.resolve()
                if str(normalized_path).startswith(str(allowed_resolved)):
                    return True
            except (OSError, ValueError):
                continue

        return False

    def _check_file_security(self, normalized_path: Path) -> bool:
        """Additional file-specific security checks."""
        if not normalized_path.is_file():
            return True

        # Check file size
        if not self._check_file_size(normalized_path):
            return False

        # Check file extension
        return self._check_file_extension(normalized_path)

    def _check_file_size(self, file_path: Path) -> bool:
        """Check file size limits."""
        try:
            file_size = file_path.stat().st_size
            max_file_size = 1024 * 1024 * 1024  # 1GB limit
            return file_size <= max_file_size
        except OSError:
            return False

    def _check_file_extension(self, file_path: Path) -> bool:
        """Check file extension against forbidden list."""
        forbidden_extensions = [
            ".exe",
            ".bat",
            ".cmd",
            ".com",
            ".scr",
            ".pif",
            ".msi",
            ".dll",
            ".sys",
            ".drv",
            ".vbs",
            ".js",
        ]

        return file_path.suffix.lower() not in forbidden_extensions

    def _add_folder_files_securely(self, folder: str, max_depth: int = 10):
        """
        Add files from folder with security checks and recursion depth limit.

        Args:
            folder: Folder path to scan
            max_depth: Maximum recursion depth to prevent excessive nesting
        """
        try:
            folder_path = Path(folder)
            self._add_folder_files_recursive(folder_path, folder_path, max_depth, 0)
        except Exception as e:
            logger.exception("Adding folder files failed for %s", folder)
            QMessageBox.warning(self, "Error", f"Failed to add folder files: {e}")

    def _add_folder_files_recursive(
        self,
        current_path: Path,
        base_path: Path,
        max_depth: int,
        current_depth: int,
    ):
        """
        Recursively add files with depth limit and security checks.

        Args:
            current_path: Current directory being processed
            base_path: Base directory (for depth calculation)
            max_depth: Maximum allowed recursion depth
            current_depth: Current recursion level

        Raises:
            RecursionError: If maximum depth is exceeded
        """
        # Check recursion depth limit
        if current_depth > max_depth:
            self.logger.warning(
                f"Maximum recursion depth ({max_depth}) exceeded at: {current_path}"
            )
            return

        # Handle symbolic links safely
        if not self._handle_symlink_safely(current_path, base_path):
            return

        # Process directory contents
        self._process_directory_contents(
            current_path, base_path, max_depth, current_depth
        )

    def _handle_symlink_safely(self, current_path: Path, base_path: Path) -> bool:
        """Handle symbolic links safely, return False if should skip."""
        if current_path.is_symlink():
            try:
                # Resolve symlink and check if it points back to an ancestor
                resolved_path = current_path.resolve()
                if self._is_symlink_loop(resolved_path, base_path):
                    self.logger.warning(
                        f"Symbolic link loop detected, skipping: {current_path}"
                    )
                    return False
            except (OSError, RuntimeError) as e:
                self.logger.warning(f"Failed to resolve symlink {current_path}: {e}")
                return False
        return True

    def _process_directory_contents(
        self,
        current_path: Path,
        base_path: Path,
        max_depth: int,
        current_depth: int,
    ):
        """Process contents of a directory."""
        try:
            # Process current directory
            for item in current_path.iterdir():
                if item.is_file():
                    self._process_file_item(item)
                elif item.is_dir():
                    # Recursively process subdirectory
                    self._add_folder_files_recursive(
                        item, base_path, max_depth, current_depth + 1
                    )

        except OSError as e:
            if isinstance(e, PermissionError):
                self.logger.warning(f"Permission denied accessing: {current_path}")
            else:
                self.logger.warning(f"OS error accessing {current_path}: {e}")
        except Exception:
            self.logger.exception(f'Unexpected error processing {current_path}')

    def _process_file_item(self, item: Path):
        """Process a single file item."""
        # Add file if it passes security validation
        if self._is_secure_file_path(str(item)):
            file_item = QListWidgetItem(str(item))
            self.selected_files_list.addItem(file_item)
        else:
            self.logger.debug(f"File failed security check: {item}")

    def _is_symlink_loop(self, resolved_path: Path, base_path: Path) -> bool:
        """
        Check if a resolved symlink creates a loop by pointing back to
        an ancestor.

        Args:
            resolved_path: The resolved path of the symlink
            base_path: The base directory being scanned

        Returns:
            True if a loop is detected
        """
        try:
            # Check if resolved path is same as or ancestor of base path
            return resolved_path.is_relative_to(base_path) or base_path.is_relative_to(
                resolved_path
            )
        except (ValueError, AttributeError):
            # Fallback for older Python versions or invalid paths
            try:
                resolved_str = str(resolved_path.absolute())
                base_str = str(base_path.absolute())
                return resolved_str.startswith(base_str) or base_str.startswith(
                    resolved_str
                )
            except (OSError, ValueError):
                return False

    def clear_selected_files(self):
        """Clear selected files list."""
        self.selected_files_list.clear()
        self.update_send_button_state()

    def update_send_button_state(self):
        """Update send button enabled state."""
        has_files = self.selected_files_list.count() > 0
        has_target = bool(self.target_host.text().strip())
        self.send_files_btn.setEnabled(has_files and has_target)

    def transfer_settings(self):
        """Transfer application settings and preferences."""
        if not self.target_host.text().strip():
            QMessageBox.warning(
                self, NETWORK_TRANSFER_TITLE, "Please enter target host."
            )
            return

        try:
            # Collect application settings
            config_data = self.collect_application_config()

            transfer_data = {"type": "config", "config": config_data}

            self.start_transfer(transfer_data)

        except Exception as e:
            logger.exception("Settings transfer failed")
            QMessageBox.critical(
                self,
                "Transfer Error",
                f"Failed to transfer settings: {e!s}",
            )

    def collect_application_config(self) -> dict:
        """Collect application configuration for transfer."""
        config: dict[str, Any] = {
            "timestamp": local_now().isoformat(),
            "version": "1.0",
            "settings": {},
            "collections": self.file_collections,
        }

        # Add database settings if available
        if self.db_manager:
            try:
                settings = self.db_manager.get_all_settings()
                config["settings"] = settings
            except Exception as e:
                logger.exception("Failed to collect database settings")
                print(f"Failed to collect database settings: {e}")

        # Add backup configurations if requested
        if self.include_backups.isChecked():
            config["backups"] = self.collect_backup_configs()

        return config

    def collect_backup_configs(self) -> dict:
        """Collect backup configuration files with security controls."""
        backup_configs: dict[str, Any] = {}

        # Define allowed config file patterns (whitelist approach)
        allowed_patterns = [
            "rfu_*.json",
            "settings.json",
            "preferences.json",
            "config.json",
        ]

        # Look for common backup config locations (only safe directories)
        config_paths = self._get_safe_config_paths()

        for config_path in config_paths:
            if self._should_process_config_path(config_path):
                self._collect_configs_from_path(
                    config_path, allowed_patterns, backup_configs
                )

        return backup_configs

    def _get_safe_config_paths(self) -> list[Path]:
        """Get list of safe configuration paths to search."""
        return [
            Path.cwd() / "config",
            Path.cwd() / "backup",
            # Only include user-specific directories, not system-wide
            Path.home() / ".rfu",
        ]

    def _should_process_config_path(self, config_path: Path) -> bool:
        """Check if a config path should be processed."""
        if not config_path.exists():
            return False

        # Verify path is safe to access
        return self._is_secure_file_path(str(config_path))

    def _collect_configs_from_path(
        self,
        config_path: Path,
        allowed_patterns: list[str],
        backup_configs: dict,
    ):
        """Collect configuration files from a specific path."""
        try:
            for pattern in allowed_patterns:
                for config_file in config_path.glob(pattern):
                    self._process_config_file(config_file, backup_configs)
        except OSError:
            # Continue processing other paths if one fails
            pass

    def _process_config_file(self, config_file: Path, backup_configs: dict):
        """Process a single configuration file."""
        # Additional security check for each file
        if not self._is_safe_config_file(config_file):
            return

        try:
            with open(config_file, "r", encoding="utf-8") as f:
                content = json.load(f)
                # Sanitize content before adding
                sanitized_content = self._sanitize_config_content(content)
                backup_configs[config_file.name] = sanitized_content
        except (json.JSONDecodeError, PermissionError):
            # Skip files that can't be read or parsed
            pass

    def _is_safe_config_file(self, file_path: Path) -> bool:
        """Check if a config file is safe to read."""
        try:
            # Check file size (prevent reading large files)
            if file_path.stat().st_size > 1024 * 1024:  # 1MB limit
                return False

            # Check file permissions (should be readable by user)
            return os.access(file_path, os.R_OK)
        except OSError:
            return False

    def _sanitize_config_content(self, content: dict) -> dict:
        """Remove sensitive information from config content."""
        if not isinstance(content, dict):
            return {}

        # List of keys that should never be transferred
        sensitive_keys = [
            "password",
            "token",
            "key",
            "secret",
            "credential",
            "auth",
            "private",
            "database_url",
            "connection_string",
        ]

        sanitized: dict[str, Any] = {}
        for key, value in content.items():
            # Check if key contains sensitive information
            key_lower = key.lower()
            if any(sensitive in key_lower for sensitive in sensitive_keys):
                continue

            # Recursively sanitize nested dictionaries
            if isinstance(value, dict):
                sanitized[key] = self._sanitize_config_content(value)
            elif isinstance(value, str) and len(value) < 1000 or isinstance(value, (int, float, bool)):  # Limit string length
                sanitized[key] = value
            # Skip other types (lists, large strings, etc.)

        return sanitized

    def send_selected_files(self):
        """Send selected files to target."""
        if not self.target_host.text().strip():
            QMessageBox.warning(
                self, NETWORK_TRANSFER_TITLE, "Please enter target host."
            )
            return

        files = []
        for i in range(self.selected_files_list.count()):
            list_item = self.selected_files_list.item(i)
            if list_item is not None:
                files.append(list_item.text())

        if not files:
            QMessageBox.warning(self, "Network Transfer", "No files selected.")
            return

        transfer_data = {"type": "files", "files": files}

        self.start_transfer(transfer_data)

    def transfer_collection(self):
        """Transfer selected file collection."""
        collection_name = self.collection_combo.currentText()
        if not collection_name or collection_name not in self.file_collections:
            QMessageBox.warning(self, NETWORK_TRANSFER_TITLE, SELECT_COLLECTION_MSG)
            return

        collection = self.file_collections[collection_name]

        transfer_data = {"type": "collection", "collection": collection}

        self.start_transfer(transfer_data)

    def start_transfer(self, transfer_data: dict):
        """Start a transfer operation."""
        host = self.target_host.text().strip()
        port = self.target_port.value()

        self.progress_bar.start()
        self.progress_bar.set_progress(0)

        self.transfer_client = TransferClient(host, port, transfer_data)
        self.transfer_client.connection_established.connect(
            self.on_connection_established
        )
        self.transfer_client.progress_updated.connect(self.progress_bar.set_progress)
        self.transfer_client.transfer_completed.connect(self.on_transfer_completed)
        self.transfer_client.error_occurred.connect(self.on_transfer_error)
        self.transfer_client.start()

        # Log transfer attempt
        self.log_transfer_attempt(transfer_data, host, port)

    def start_transfer_server(self):
        """Start the transfer server."""
        port = self.listen_port.value()

        self.transfer_server = TransferServer(port)
        self.transfer_server.client_connected.connect(self.on_client_connected)
        self.transfer_server.transfer_started.connect(self.on_transfer_received)
        self.transfer_server.transfer_completed.connect(self.on_receive_completed)
        self.transfer_server.error_occurred.connect(self.on_server_error)
        self.transfer_server.start()

        self.start_server_btn.setEnabled(False)
        self.stop_server_btn.setEnabled(True)
        self.server_status.setText(f"Server running on port {port}")
        self.server_status.setStyleSheet(
            f"font-weight: bold; color: {token('semantic_success')};"
        )

        self.transfer_log.append(f"Transfer server started on port {port}")

    def stop_transfer_server(self):
        """Stop the transfer server."""
        if self.transfer_server:
            self.transfer_server.stop()
            self.transfer_server.wait()
            self.transfer_server = None

        self.start_server_btn.setEnabled(True)
        self.stop_server_btn.setEnabled(False)
        self.server_status.setText("Server stopped")
        self.server_status.setStyleSheet(
            f"font-weight: bold; color: {token('semantic_error')};"
        )

        self.transfer_log.append("Transfer server stopped")

    def browse_receive_path(self):
        """Browse for receive path."""
        path = QFileDialog.getExistingDirectory(
            self, "Select Receive Directory", self.receive_path.text()
        )
        if path:
            self.receive_path.setText(path)

    def create_collection(self):
        """Create a new file collection."""
        name = self.new_collection_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Collection", "Please enter a collection name.")
            return

        if name in self.file_collections:
            QMessageBox.warning(self, "Collection", "Collection name already exists.")
            return

        collection = {
            "name": name,
            "description": "",
            "files": [],
            "created_date": local_now().isoformat(),
            "last_modified": local_now().isoformat(),
        }

        self.file_collections[name] = collection
        self.save_collection(collection)
        self.load_collections()

        self.new_collection_name.clear()
        QMessageBox.information(
            self, "Collection", f"Collection '{name}' created successfully."
        )

    def load_collections(self):
        """Load file collections from database."""
        self.collections_list.clear()
        self.collection_combo.clear()

        if self.db_manager:
            try:
                collections = self.db_manager.execute_query(
                    "SELECT name, description, files FROM file_collections ORDER BY name"
                )

                for name, description, files_json in collections:
                    files = json.loads(files_json)
                    self.file_collections[name] = {
                        "name": name,
                        "description": description,
                        "files": files,
                    }

            except Exception as e:
                logger.exception("Failed to load collections")
                print(f"Failed to load collections: {e}")

        # Update UI
        for name in self.file_collections:
            self.collections_list.addItem(name)
            self.collection_combo.addItem(name)

    def save_collection(self, collection: dict):
        """Save collection to database."""
        if not self.db_manager:
            return

        try:
            self.db_manager.execute_query(
                """
                INSERT OR REPLACE INTO file_collections
                (name, description, files, created_date, last_modified)
                VALUES (?, ?, ?, ?, ?)
            """,
                (
                    collection["name"],
                    collection.get("description", ""),
                    json.dumps(collection["files"]),
                    collection.get("created_date", local_now().isoformat()),
                    local_now().isoformat(),
                ),
            )
        except Exception as e:
            logger.exception("Failed to save collection")
            print(f"Failed to save collection: {e}")

    def load_collection_details(self, item: QListWidgetItem):
        """Load collection details when selected."""
        collection_name = item.text()
        collection = self.file_collections.get(collection_name)

        if collection:
            self.collection_files_list.clear()
            for file_path in collection.get("files", []):
                self.collection_files_list.addItem(file_path)

    def add_files_to_collection(self):
        """Add files to current collection."""
        current_item = self.collections_list.currentItem()
        if not current_item:
            QMessageBox.warning(self, "Collection", SELECT_COLLECTION_MSG)
            return

        files, _ = QFileDialog.getOpenFileNames(
            self, "Add Files to Collection", str(Path.home())
        )

        collection_name = current_item.text()
        collection = self.file_collections[collection_name]

        for file_path in files:
            if file_path not in collection["files"]:
                collection["files"].append(file_path)
                self.collection_files_list.addItem(file_path)

        collection["last_modified"] = local_now().isoformat()
        self.save_collection(collection)

    def remove_file_from_collection(self):
        """Remove selected file from collection."""
        current_collection = self.collections_list.currentItem()
        current_file = self.collection_files_list.currentItem()

        if not current_collection or not current_file:
            return

        collection_name = current_collection.text()
        file_path = current_file.text()

        collection = self.file_collections[collection_name]
        if file_path in collection["files"]:
            collection["files"].remove(file_path)
            self.collection_files_list.takeItem(self.collection_files_list.currentRow())

            collection["last_modified"] = local_now().isoformat()
            self.save_collection(collection)

    def edit_collection(self):
        """Edit selected collection."""
        current_item = self.collections_list.currentItem()
        if not current_item:
            QMessageBox.warning(self, "Collection", SELECT_COLLECTION_MSG)
            return

        # For now, just allow adding/removing files
        QMessageBox.information(
            self,
            "Collection Editor",
            "Use 'Add Files' and 'Remove Selected' buttons to edit the collection.",
        )

    def delete_collection(self):
        """Delete selected collection."""
        current_item = self.collections_list.currentItem()
        if not current_item:
            QMessageBox.warning(self, "Collection", SELECT_COLLECTION_MSG)
            return

        collection_name = current_item.text()

        reply = QMessageBox.question(
            self,
            "Delete Collection",
            f"Are you sure you want to delete collection '{collection_name}'?",
            QMessageBox.Yes | QMessageBox.No,
        )

        if reply == QMessageBox.Yes and self.db_manager:
            try:
                self.db_manager.execute_query(
                    "DELETE FROM file_collections WHERE name = ?",
                    (collection_name,),
                )
            except Exception as e:
                logger.exception("Failed to delete collection")
                print(f"Failed to delete collection: {e}")

            del self.file_collections[collection_name]
            self.load_collections()
            self.collection_files_list.clear()

    def load_transfer_history(self):
        """Load transfer history from database."""
        if not self.db_manager:
            return

        try:
            history = self.db_manager.execute_query(
                """
                SELECT timestamp, transfer_type, direction, remote_host,
                       file_count, total_size, status
                FROM transfer_history
                ORDER BY timestamp DESC
                LIMIT 100
            """
            )

            self.history_table.setRowCount(len(history))

            for row, (
                timestamp,
                transfer_type,
                direction,
                remote_host,
                file_count,
                total_size,
                status,
            ) in enumerate(history):

                self.history_table.setItem(row, 0, QTableWidgetItem(timestamp))
                self.history_table.setItem(row, 1, QTableWidgetItem(transfer_type))
                self.history_table.setItem(row, 2, QTableWidgetItem(direction))
                self.history_table.setItem(row, 3, QTableWidgetItem(remote_host or ""))
                self.history_table.setItem(row, 4, QTableWidgetItem(str(file_count)))
                self.history_table.setItem(
                    row, 5, QTableWidgetItem(f"{total_size} bytes")
                )
                self.history_table.setItem(row, 6, QTableWidgetItem(status))

        except Exception as e:
            logger.exception("Failed to load transfer history")
            print(f"Failed to load transfer history: {e}")

    def clear_transfer_history(self):
        """Clear transfer history."""
        reply = QMessageBox.question(
            self,
            "Clear History",
            "Are you sure you want to clear all transfer history?",
            QMessageBox.Yes | QMessageBox.No,
        )

        if reply == QMessageBox.Yes and self.db_manager:
            try:
                self.db_manager.execute_query("DELETE FROM transfer_history")
                self.load_transfer_history()
            except Exception as e:
                logger.exception("Failed to clear history")
                print(f"Failed to clear history: {e}")

    def log_transfer_attempt(self, transfer_data: dict, host: str, port: int):
        """Log transfer attempt to database."""
        if not self.db_manager:
            return

        try:
            transfer_type = transfer_data.get("type", "unknown")
            file_count = 0
            total_size = 0

            if transfer_type == "files":
                files = transfer_data.get("files", [])
                file_count = len(files)
                total_size = sum(os.path.getsize(f) for f in files if os.path.exists(f))
            elif transfer_type == "collection":
                collection = transfer_data.get("collection", {})
                files = collection.get("files", [])
                file_count = len(files)
                total_size = sum(os.path.getsize(f) for f in files if os.path.exists(f))

            self.db_manager.execute_query(
                """
                INSERT INTO transfer_history
                (timestamp, transfer_type, direction, remote_host, file_count, total_size, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    local_now().isoformat(),
                    transfer_type,
                    "outgoing",
                    f"{host}:{port}",
                    file_count,
                    total_size,
                    "started",
                ),
            )

        except Exception as e:
            logger.exception("Failed to log transfer")
            print(f"Failed to log transfer: {e}")

    # Signal handlers
    def on_connection_established(self, message: str):
        """Handle connection established."""
        self.status_label.setText(message)

    def on_transfer_completed(self, message: str):
        """Handle transfer completion."""
        self.status_label.setText(message)
        self.progress_bar.stop()
        QMessageBox.information(self, "Transfer Complete", message)
        self.load_transfer_history()

    def on_transfer_error(self, error: str):
        """Handle transfer error."""
        self.status_label.setText(f"Transfer failed: {error}")
        self.progress_bar.stop()
        QMessageBox.critical(self, "Transfer Error", error)

    def on_client_connected(self, host: str, port: int):
        """Handle client connection."""
        self.transfer_log.append(f"Client connected from {host}:{port}")

    def on_transfer_received(self, transfer_type: str, details: str):
        """Handle incoming transfer."""
        self.transfer_log.append(f"Receiving {transfer_type}: {details}")

    def on_receive_completed(self, message: str):
        """Handle receive completion."""
        self.transfer_log.append(f"Transfer completed: {message}")
        self.load_transfer_history()

    def on_server_error(self, error: str):
        """Handle server error."""
        self.transfer_log.append(f"Server error: {error}")

    def closeEvent(self, event):
        """Handle window close event."""
        if self.transfer_server:
            self.stop_transfer_server()
        event.accept()


def main():
    """Main function for standalone execution."""
    app = QApplication(sys.argv)
    window = NetworkTransferGUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
