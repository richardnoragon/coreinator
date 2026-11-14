#!/usr/bin/env python3
"""
Enhanced Encrypt/Decrypt Tool for coreinator

A comprehensive encrypt/decrypt utility with menu integration and essential functionality.
"""
import contextlib
import logging
import os
import sys
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from src.rfu import font_tokens
from src.rfu.localization import bind_literal as _ui_bind
from src.rfu.localization import localized_widget as _ui_widget

try:
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import (
        QApplication,
        QCheckBox,
        QFileDialog,
        QGroupBox,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QListWidget,
        QMainWindow,
        QMessageBox,
        QProgressBar,
        QPushButton,
        QVBoxLayout,
        QWidget,
    )
except ImportError:
    print("PyQt5 not available. Please install PyQt5.")
    sys.exit(1)

try:
    from src.gui.themes import ThemeManager, token
except ImportError:

    def token(key: str) -> str:
        return ""


logger = logging.getLogger(__name__)

# Import StandardWindow for menu integration
if TYPE_CHECKING:
    from src.gui.standard_window import StandardWindow

    STANDARD_WINDOW_AVAILABLE = True
else:
    try:
        from src.gui.standard_window import StandardWindow

        STANDARD_WINDOW_AVAILABLE = True
    except ImportError:
        # Fallback for standalone execution
        StandardWindow = QMainWindow
        STANDARD_WINDOW_AVAILABLE = False

from src.gui.scroll_layout import make_central_widget_scrollable
from src.tools.security.core.encryption_logic import (
    SCHEME_DESCRIPTION,
    EncryptionLogic,
)

# ---------------------------------------------------------------------------
# GRD-1a: Guardian registration (graceful no-op when guardian absent)
# ---------------------------------------------------------------------------
try:
    from src.core.guardian import register_gui_component
except ImportError:

    def register_gui_component(
        widget: QWidget,
        component_type: str | None = None,
        recovery_callback: Callable[[], bool] | None = None,
        **kwargs: Any,
    ) -> str:
        return ""


# ---------------------------------------------------------------------------
# TEL: Telemetry helpers (graceful no-op when telemetry absent)
# ---------------------------------------------------------------------------
_telemetry_emit: Callable[..., Any] | None
try:
    from src.gui.telemetry import emit_telemetry as _telemetry_emit_impl

    _telemetry_emit = _telemetry_emit_impl
except ImportError:
    _telemetry_emit = None


def _emit_telemetry(event_type: str, **kw: Any) -> None:
    if _telemetry_emit is not None:
        _telemetry_emit(event_type, **kw)


# ---------------------------------------------------------------------------
# STR: Centralised string constants with fallback (P1-C15 / STR-1)
# ---------------------------------------------------------------------------
EADStrings: type[Any]
try:
    from src.rfu.ui_strings import Encryption as _ImportedEADStrings

    EADStrings = _ImportedEADStrings
except ImportError:

    class _DummyEADStrings:
        TITLE = "Encrypt / Decrypt"
        WINDOW_TITLE = "Encrypt / Decrypt — coreinator"
        LOADING = "Loading Encrypt / Decrypt…"
        ERR_INIT_FAILED = (
            "Could not start Encrypt / Decrypt. "
            "Please try again or restart the application."
        )
        ERR_OPERATION_FAILED = (
            "Encryption/decryption operation failed. "
            "Check your password and file permissions."
        )
        ERR_NO_FILES = "No files selected for the operation."

    EADStrings = _DummyEADStrings


# ---------------------------------------------------------------------------
# CP: Shared UI components (graceful fallback when unavailable)
# ---------------------------------------------------------------------------
try:
    from src.gui.components.buttons import PrimaryButton as _PrimaryButton
    from src.gui.components.buttons import SecondaryButton as _SecondaryButton
    from src.gui.components.inputs import TextInput as _TextInputImpl
    from src.gui.components.loading_indicator import (
        LoadingIndicator as _LoadingIndicatorImpl,
    )
    from src.gui.components.modal import Modal as _Modal
    from src.gui.components.toast import ToastNotification as _ToastNotification

    PrimaryButton: type[_PrimaryButton] | None = _PrimaryButton
    SecondaryButton: type[_SecondaryButton] | None = _SecondaryButton
    Modal: type[_Modal] | None = _Modal
    ToastNotification: type[_ToastNotification] | None = _ToastNotification
    _CP_AVAILABLE = True
except ImportError:
    PrimaryButton = SecondaryButton = None
    Modal = None
    ToastNotification = None
    _CP_AVAILABLE = False

if TYPE_CHECKING:
    from src.gui.components.inputs import TextInput
    from src.gui.components.loading_indicator import LoadingIndicator
elif _CP_AVAILABLE:
    TextInput = _TextInputImpl
    LoadingIndicator = _LoadingIndicatorImpl
else:

    class _DummyTextInput(QWidget):
        def __init__(self, label: str = "", placeholder: str = ""):
            super().__init__()
            layout = QVBoxLayout(self)
            self._label = QLabel(label)
            self._edit = QLineEdit()
            self._edit.setPlaceholderText(placeholder or label)
            layout.addWidget(self._label)
            layout.addWidget(self._edit)

        def text(self):
            return self._edit.text()

        def clear(self):
            self._edit.clear()

        def setText(self, value):
            self._edit.setText(value)

        def setEchoMode(self, mode):
            self._edit.setEchoMode(mode)

        def setReadOnly(self, value):
            self._edit.setReadOnly(value)

        def setAccessibleName(self, value):
            super().setAccessibleName(value)
            self._edit.setAccessibleName(value)

        def setAccessibleDescription(self, value):
            super().setAccessibleDescription(value)
            self._edit.setAccessibleDescription(value)

    class _DummyLoadingIndicator(QProgressBar):
        def __init__(self, parent=None, message: str = ""):
            super().__init__(parent)
            self.setRange(0, 100)
            self.setFormat("%p%")
            if message:
                self.setToolTip(message)

        def start(self):
            self.setVisible(True)

        def stop(self):
            self.setVisible(False)

        def set_progress(self, value: int, maximum: int = 100):
            self.setRange(0, maximum)
            self.setValue(value)

    TextInput = _DummyTextInput
    LoadingIndicator = _DummyLoadingIndicator


def _describe_failure(message: str) -> str:
    """Turn an EncryptionLogic error message into a short user-facing reason."""
    lowered = message.lower()
    if "invalid key or corrupted" in lowered or "invalidtoken" in lowered:
        return "wrong password, or the file is corrupted"
    if "unsupported" in lowered or "header is truncated" in lowered or "out of range" in lowered:
        return "unsupported or damaged encrypted-file header"
    if "permission" in lowered:
        return "permission denied"
    if "not found" in lowered:
        return "file not found"
    if "not encrypted" in lowered:
        return "not an encrypted file"
    if not message:
        return "unknown error (see Help > Logs)"
    return message.rsplit(": ", 1)[-1]


class EnAndDecryptGUI(StandardWindow):
    """Main window for Encrypt/Decrypt operations."""

    def __init__(self, hub_instance=None):
        self._hub = hub_instance
        if STANDARD_WINDOW_AVAILABLE:
            super().__init__(
                title=EADStrings.WINDOW_TITLE,
                window_type="utility",
            )
        else:
            super().__init__()
            self.setWindowTitle(EADStrings.WINDOW_TITLE)
            self.setGeometry(100, 100, 800, 600)

        try:
            from src.rfu.log_manager import get_log_manager

            self._logger = get_log_manager().get_logger("EnAndDecryptGUI")
        except Exception:  # ERR: non-fatal — logger fallback to module logger
            logger.debug("get_log_manager failed", exc_info=True)
            self._logger = logging.getLogger("EnAndDecryptGUI")

        self.selected_files = []
        self.operation_mode = "encrypt"
        self.encryption_logic = EncryptionLogic(hub_instance=self, logger_instance=self._logger)
        self.init_ui()
        make_central_widget_scrollable(self)
        if STANDARD_WINDOW_AVAILABLE:
            self._setup_menu_callbacks()
        register_gui_component(
            self, tool_id="encryption", recovery_callback=self.degraded_fallback
        )
        _emit_telemetry("ui_view_load", tool_id="encryption")
        ThemeManager.add_theme_changed_callback(self._on_theme_changed)

    def _on_theme_changed(self, variant: str) -> None:
        """Re-apply token-based stylesheets when the active theme variant changes."""
        # stylesheets applied at init; live re-apply pending TH-4c/4d

    def health_check(self) -> bool:
        """Return True if core UI is functional (GRD-3a)."""
        try:
            return hasattr(self, "files_list") and self.files_list is not None
        except RuntimeError:  # underlying Qt object already deleted
            return False

    def degraded_fallback(self) -> bool:
        """Enter degraded / read-only state (GRD-3b).

        Returns ``False``: entering the degraded state is not a recovery.
        """
        try:
            self._logger.warning("EnAndDecryptGUI entering degraded mode")
        except Exception:  # best-effort logging must never raise from a fallback
            logger.debug("degraded-mode log failed", exc_info=True)
        _emit_telemetry("ui_error_event", tool_id="encryption", error_type="degraded")
        return False

    def _setup_menu_callbacks(self):
        """Setup tool-specific menu callbacks."""
        if hasattr(self, "menu_manager"):
            # Register tool-specific callbacks
            self.menu_manager.register_callback("new_operation", self.clear_operation)
            self.menu_manager.register_callback("help_encrypt_decrypt", self.show_help)

    def show_help(self):
        """Show comprehensive help for Encrypt/Decrypt tool."""
        help_text = """
        <h2>Encrypt/Decrypt Tool - Comprehensive Guide</h2>

        <h3>🔒 Overview</h3>
        <p>The Encrypt/Decrypt tool provides secure file encryption and decryption capabilities
        for protecting sensitive data using industry-standard encryption algorithms.</p>

        <h3>🚀 Key Features</h3>
        <ul>
            <li><b>File Encryption</b>: Encrypt individual files with the shared core engine</li>
            <li><b>Batch Processing</b>: Encrypt or decrypt multiple files in one run</li>
            <li><b>Fernet-Based Protection</b>: Uses the shared Fernet engine behind the GUI</li>
            <li><b>Compatibility</b>: Supports both <code>.encrypted</code> and legacy <code>.enc</code> files</li>
            <li><b>Password Security</b>: Each file gets its own random 16-byte salt; the key is
            derived with PBKDF2-HMAC-SHA256 (600,000 iterations)</li>
        </ul>

        <h3>🔐 Encryption Process</h3>
        <ol>
            <li><b>File Selection</b>: Choose files to encrypt using the file browser</li>
            <li><b>Password Setup</b>: Enter a strong password for encryption</li>
            <li><b>Key Derivation</b>: A random salt is generated and the key is derived with
            PBKDF2-HMAC-SHA256 (600,000 iterations)</li>
            <li><b>Encryption</b>: Files are encrypted with Fernet (AES-128-CBC + HMAC-SHA256);
            a small header stores the format version, salt and iteration count</li>
            <li><b>Output</b>: Encrypted files are saved with the <code>.encrypted</code> extension</li>
        </ol>

        <h3>🔓 Decryption Process</h3>
        <ol>
            <li><b>Encrypted File Selection</b>: Choose .encrypted (or legacy .enc) files to decrypt</li>
            <li><b>Password Entry</b>: Enter the original encryption password</li>
            <li><b>Format Detection</b>: Files with the versioned header use the salt and KDF settings
            stored in it; older files without a header (unsalted SHA-256 key) still decrypt</li>
            <li><b>Decryption</b>: Files are decrypted and restored next to the source file; nothing is
            written unless the password and integrity check succeed</li>
            <li><b>Validation</b>: Fernet authentication checks protect against tampering</li>
        </ol>

        <h3>🛡️ Security Features</h3>
        <ul>
            <li><b>Fernet Encryption</b>: Uses the shared Fernet implementation for authenticated encryption</li>
            <li><b>Legacy Support</b>: Recognizes both modern and older encrypted file suffixes</li>
            <li><b>Password Handling</b>: Salted PBKDF2 key derivation; encrypting the same file twice
            gives different output</li>
            <li><b>Dry Run Preview</b>: You can review the selected files before running a real operation</li>
            <li><b>Status Feedback</b>: Progress and outcome messages update during the run</li>
        </ul>

        <h3>💡 Best Practices</h3>
        <ul>
            <li><b>Strong Passwords</b>: Use passwords with 12+ characters, mixed case, numbers, symbols</li>
            <li><b>Password Management</b>: Use a password manager for unique, strong passwords</li>
            <li><b>Backup Strategy</b>: Keep backups of important files before encrypting them</li>
            <li><b>Key Storage</b>: Store encryption passwords securely and separately from the files</li>
            <li><b>File Verification</b>: Test decryption before deleting original files</li>
            <li><b>Regular Updates</b>: Keep encryption software updated for security patches</li>
        </ul>

        <h3>⚠️ Security Warnings</h3>
        <ul>
            <li><b>Password Loss</b>: Lost passwords mean permanently inaccessible files</li>
            <li><b>Weak Passwords</b>: Simple passwords can be cracked by attackers</li>
            <li><b>File Corruption</b>: Damaged encrypted files cannot be recovered</li>
            <li><b>Side Channels</b>: Avoid encryption on compromised systems</li>
        </ul>

        <h3>🔧 Advanced Options</h3>
        <ul>
            <li><b>Batch Mode</b>: Process multiple files with same password</li>
            <li><b>Compatibility</b>: Handle both current and legacy encrypted suffixes</li>
            <li><b>Dry Run</b>: Preview the files that would be processed</li>
        </ul>

        <h3>📊 Supported Formats</h3>
        <ul>
            <li><b>All File Types</b>: Encrypts any file format</li>
            <li><b>Archive Support</b>: Works with ZIP, RAR, 7Z files</li>
            <li><b>Document Types</b>: Office documents, PDFs, images</li>
            <li><b>Media Files</b>: Audio, video, and image files</li>
        </ul>

        <h3>🆘 Troubleshooting</h3>
        <ul>
            <li><b>Decryption Fails</b>: Verify password, check file integrity</li>
            <li><b>Slow Performance</b>: Large files may take time to process</li>
            <li><b>Memory Issues</b>: Close other applications for large file operations</li>
            <li><b>Permission Errors</b>: Ensure write access to output directory</li>
        </ul>

        <p><b>Note:</b> Files encrypted by this version cannot be opened by older coreinator
        releases (they only understand the legacy header-less format). The whole file is processed
        in memory.</p>
        """

        msg_box = QMessageBox()
        _ui_bind(msg_box, 'setWindowTitle', 'Legacy.s3d069e5c18e3f63b')
        msg_box.setTextFormat(Qt.TextFormat.RichText)
        msg_box.setText(help_text)
        msg_box.setStandardButtons(QMessageBox.Ok)
        msg_box.setStyleSheet("QMessageBox { messagebox-text-interaction-flags: 5; }")
        msg_box.exec_()

    def show_preferences(self):
        """Show Encrypt/Decrypt preferences."""
        _msg = (
            "Encrypt/Decrypt preferences:\n\n"
            "• Dry-run preview before real operations\n"
            "• File selection and batch processing\n"
            "• Password handling for Fernet-based encryption\n"
            "• Output suffix compatibility for .encrypted and legacy .enc files\n\n"
            "The current GUI exposes the shared engine, file selection, and run controls; advanced policy settings remain owned by the broader security configuration."
        )
        if Modal:
            Modal("Encrypt/Decrypt Preferences", _msg, ["OK"], self).exec_()
        else:
            QMessageBox.information(self, "Encrypt/Decrypt Preferences", _msg)

    def refresh_view(self):
        """Refresh the current operation."""
        self.clear_operation()

    def clear_operation(self):
        """Clear current encryption/decryption operation."""
        if hasattr(self, "password_edit"):
            self.password_edit.clear()
        if hasattr(self, "files_list"):
            self.files_list.clear()
        if hasattr(self, "status_label"):
            self.status_label.setText("Ready - Select files to encrypt or decrypt")
        self.selected_files = []

    def _show_message(self, title: str, message: str, level: str = "info") -> None:
        if Modal:
            Modal(title, message, ["OK"], self).exec_()
        else:
            if level == "warning":
                QMessageBox.warning(self, title, message)
            else:
                QMessageBox.information(self, title, message)

    def _run_file_operation(self, operation: str) -> None:
        """Run encrypt or decrypt against the selected files."""
        if not hasattr(self, "selected_files") or not self.selected_files:
            self._show_message(
                "Warning",
                f"Please select files to {operation} first.",
                level="warning",
            )
            return

        password = self.password_edit.text()
        if not password:
            self._show_message(
                "Warning",
                f"Please enter a password to {operation} files.",
                level="warning",
            )
            return

        total_files = len(self.selected_files)
        successful_files = []
        failed_files = []
        failure_reasons: dict[str, str] = {}
        logic_errors: list[str] = []
        error_signal = getattr(self.encryption_logic, "error_occurred", None)

        def _record_error(message: str) -> None:
            logic_errors.append(str(message))

        if error_signal is not None:
            error_signal.connect(_record_error)

        self.progress_bar.start()
        self.progress_bar.set_progress(0, total_files)

        for index, file_path in enumerate(self.selected_files, start=1):
            logic_errors.clear()
            try:
                if operation == "encrypt":
                    if self.encryption_logic.is_encrypted_path(file_path):
                        failed_files.append(file_path)
                        failure_reasons[file_path] = "already encrypted"
                        continue
                    ok = self.encryption_logic.encrypt_file_with_password(
                        file_path, password
                    )
                else:
                    if not self.encryption_logic.is_encrypted_path(file_path):
                        failed_files.append(file_path)
                        failure_reasons[file_path] = "not an encrypted file"
                        continue
                    ok = self.encryption_logic.decrypt_file_with_password(
                        file_path, password
                    )
            except Exception as exc:  # per-file boundary: record failure and continue
                logger.exception("%s failed for %s", operation, file_path)
                logic_errors.append(str(exc))
                ok = False

            if ok:
                successful_files.append(file_path)
            else:
                failed_files.append(file_path)
                failure_reasons[file_path] = _describe_failure(
                    logic_errors[-1] if logic_errors else ""
                )

            self.progress_bar.set_progress(index, total_files)
            self.status_label.setText(
                f"{operation.title()}ing {index} of {total_files} file(s)..."
            )

        self.progress_bar.stop()
        if error_signal is not None:
            with contextlib.suppress(TypeError, RuntimeError):
                error_signal.disconnect(_record_error)

        summary_lines = [
            f"{operation.title()} complete.",
            f"Successful: {len(successful_files)}",
            f"Failed: {len(failed_files)}",
        ]
        if successful_files:
            summary_lines.append("")
            summary_lines.append("Processed files:")
            summary_lines.extend(
                f"• {os.path.basename(path)}" for path in successful_files
            )
        if failed_files:
            summary_lines.append("")
            summary_lines.append("Failed files:")
            summary_lines.extend(
                f"• {os.path.basename(path)} — {failure_reasons.get(path, 'unknown error')}"
                for path in failed_files
            )

        summary = "\n".join(summary_lines)
        if failed_files:
            self._show_message("Encrypt/Decrypt", summary, level="warning")
        else:
            self._show_message("Encrypt/Decrypt", summary)

        self.status_label.setText("Ready - Select files to encrypt or decrypt")

    def init_ui(self):
        """Initialize the user interface."""
        # Use the existing main layout from StandardWindow or create new layout
        if STANDARD_WINDOW_AVAILABLE and hasattr(self, "main_layout"):
            layout = self.main_layout
        else:
            # Create central widget and layout for fallback mode
            central_widget = QWidget()
            self.setCentralWidget(central_widget)
            layout = QVBoxLayout(central_widget)

        # Add header
        header_label = _ui_widget(QLabel, 'Legacy.se725636d3fbe3fba', 'setText')
        header_label.setStyleSheet(
            f"""
            QLabel {{

                font-weight: bold;
                color: {token('text_primary')};
                padding: 10px;
                background-color: {token('background')};
                border-radius: 5px;
                margin-bottom: 10px;
            }}
        """
        )
        font_tokens.bind(header_label, "font.toolHeader")
        layout.addWidget(header_label)

        # Add file selection group
        file_group = _ui_widget(QGroupBox, 'Legacy.s1eef7fd26962e3d2', 'setTitle')
        file_layout = QVBoxLayout(file_group)

        # File selection buttons
        button_layout = QHBoxLayout()

        _SB = SecondaryButton if SecondaryButton else QPushButton
        self.select_files_button = _SB("Select Files to Encrypt")
        self.select_files_button.clicked.connect(self.select_encrypt_files)
        button_layout.addWidget(self.select_files_button)

        self.select_decrypt_button = _SB("Select Files to Decrypt")
        self.select_decrypt_button.clicked.connect(self.select_decrypt_files)
        button_layout.addWidget(self.select_decrypt_button)

        file_layout.addLayout(button_layout)

        # Selected files list
        self.files_list = QListWidget()
        _ui_bind(self.files_list, 'setAccessibleName', 'Legacy.s6151f9a4a84d2409')
        # The list (not the label) takes any extra height when maximised.
        self.files_list.setMinimumHeight(80)
        file_layout.addWidget(_ui_widget(QLabel, 'Legacy.sa5b10b7bd507a96e', 'setText'))
        file_layout.addWidget(self.files_list, 1)

        layout.addWidget(file_group, 1)

        # Add security options
        security_group = _ui_widget(QGroupBox, 'Legacy.sb760c7368014335a', 'setTitle')
        security_layout = QVBoxLayout(security_group)

        self.password_edit = TextInput("Password", "Enter password...")
        _ui_bind(self.password_edit, 'setAccessibleName', 'Legacy.sb9857fcc25106b3f')
        _ui_bind(self.password_edit, 'setAccessibleDescription', 'Legacy.s1b46f1c067ddd671')
        self.password_edit.setEchoMode(2)
        security_layout.addWidget(self.password_edit)

        # Dry run option — must appear before action buttons (spec §5.2)
        self.dry_run_checkbox = _ui_widget(QCheckBox, 'Legacy.s2ede5ff276584694', 'setText')
        _ui_bind(self.dry_run_checkbox, 'setAccessibleName', 'Legacy.s9a07d10ecb8bf47a')
        _ui_bind(self.dry_run_checkbox, 'setAccessibleDescription', 'Legacy.sff4479cc198e040a')
        self.dry_run_checkbox.setMinimumHeight(44)
        _ui_bind(self.dry_run_checkbox, 'setToolTip', 'Legacy.sa740d5bbb8e52e3d')
        security_layout.addWidget(self.dry_run_checkbox)

        layout.addWidget(security_group)

        # Add progress section
        progress_group = _ui_widget(QGroupBox, 'Legacy.s4664827f8e890192', 'setTitle')
        progress_layout = QVBoxLayout(progress_group)

        self.progress_bar = LoadingIndicator(parent=self, message="Processing...")
        progress_layout.addWidget(self.progress_bar)

        self.status_label = _ui_widget(QLabel, 'Legacy.sb4527ac743fdb1d4', 'setText')
        self.status_label.setStyleSheet(f"padding: 10px; color: {token('text_muted')};")
        progress_layout.addWidget(self.status_label)

        layout.addWidget(progress_group)

        # Add action buttons
        action_layout = QHBoxLayout()

        _PB = PrimaryButton if PrimaryButton else QPushButton
        self.encrypt_button = _PB("🔒 Encrypt Selected Files")
        self.encrypt_button.clicked.connect(self.encrypt_files)
        action_layout.addWidget(self.encrypt_button)

        _SB2 = SecondaryButton if SecondaryButton else QPushButton
        self.decrypt_button = _SB2("🔓 Decrypt Selected Files")
        self.decrypt_button.clicked.connect(self.decrypt_files)
        action_layout.addWidget(self.decrypt_button)

        self.clear_button = _SB2("Clear All")
        self.clear_button.clicked.connect(self.clear_operation)
        action_layout.addWidget(self.clear_button)

        layout.addLayout(action_layout)

    def select_encrypt_files(self):
        """Select files for encryption."""
        files, _ = QFileDialog.getOpenFileNames(
            self, "Select Files to Encrypt", "", "All Files (*.*)"
        )
        if files:
            self.files_list.clear()
            for file_path in files:
                self.files_list.addItem(f"🔒 {os.path.basename(file_path)}")
            self.selected_files = files
            self.operation_mode = "encrypt"
            self.status_label.setText(f"Selected {len(files)} file(s) for encryption")

    def select_decrypt_files(self):
        """Select files for decryption."""
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Files to Decrypt",
            "",
            "Encrypted Files (*.encrypted *.enc);;All Files (*.*)",
        )
        if files:
            self.files_list.clear()
            for file_path in files:
                self.files_list.addItem(f"🔓 {os.path.basename(file_path)}")
            self.selected_files = files
            self.operation_mode = "decrypt"
            self.status_label.setText(f"Selected {len(files)} file(s) for decryption")

    def encrypt_files(self):
        """Encrypt selected files."""
        if hasattr(self, "dry_run_checkbox") and self.dry_run_checkbox.isChecked():
            if not hasattr(self, "selected_files") or not self.selected_files:
                self._show_message(
                    "Warning",
                    "Please select files to encrypt first.",
                    level="warning",
                )
                return
            items_text = "\n".join(
                f"  \u2022 {os.path.basename(f)}" for f in self.selected_files
            )
            _dry_msg = (
                f"DRY RUN \u2014 No files will be encrypted.\n\n"
                f"The following {len(self.selected_files)} file(s) WOULD be encrypted:\n"
                f"{items_text}\n\n"
                f"Scheme: {SCHEME_DESCRIPTION}."
            )
            if Modal:
                Modal("Dry Run Preview \u2014 Encrypt", _dry_msg, ["OK"], self).exec_()
            else:
                QMessageBox.information(
                    self, "Dry Run Preview \u2014 Encrypt", _dry_msg
                )
        else:
            self._run_file_operation("encrypt")

    def decrypt_files(self):
        """Decrypt selected files."""
        if hasattr(self, "dry_run_checkbox") and self.dry_run_checkbox.isChecked():
            if not hasattr(self, "selected_files") or not self.selected_files:
                self._show_message(
                    "Warning",
                    "Please select files to decrypt first.",
                    level="warning",
                )
                return
            items_text = "\n".join(
                f"  \u2022 {os.path.basename(f)}" for f in self.selected_files
            )
            _dry_msg = (
                f"DRY RUN \u2014 No files will be decrypted.\n\n"
                f"The following {len(self.selected_files)} file(s) WOULD be decrypted:\n"
                f"{items_text}\n\n"
                f"The format is detected per file (versioned PBKDF2 header, or legacy "
                f"unsalted SHA-256 key). The HMAC integrity check must pass before "
                f"any output is written."
            )
            if Modal:
                Modal("Dry Run Preview \u2014 Decrypt", _dry_msg, ["OK"], self).exec_()
            else:
                QMessageBox.information(
                    self, "Dry Run Preview \u2014 Decrypt", _dry_msg
                )
        else:
            self._run_file_operation("decrypt")


def main():
    """Main function for standalone execution."""
    app = QApplication(sys.argv)
    window = EnAndDecryptGUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
