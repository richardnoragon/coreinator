#!/usr/bin/env python3
"""
Enhanced Secure Delete Tool for coreinator

A comprehensive secure delete utility with menu integration and military-grade secure deletion.
Implements DoD 5220.22-M, Gutmann Method, and cryptographic overwrite patterns.
"""
import contextlib
import hashlib
import logging
import os
import secrets
import sys
import time
from collections.abc import Callable
from enum import Enum
from typing import ClassVar

from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from src.core.file_ops.secure_delete_safety import (
    DeletionPlan,
    UnsafeTargetError,
    describe_unsafe,
    open_for_overwrite,
    parse_hex_pattern,
    plan_deletion,
)
from src.core.guardian import register_gui_component
from src.core.security_preferences import apply_secure_delete_defaults
from src.gui.components.buttons import (
    DestructiveButton,
    SecondaryButton,
)
from src.gui.components.modal import ConfirmationModal, Modal
from src.gui.scroll_layout import make_central_widget_scrollable
from src.gui.standard_window import StandardWindow as _StandardWindow
from src.gui.telemetry import emit_telemetry
from src.gui.themes import ThemeManager, token
from src.rfu import font_tokens
from src.rfu.localization import bind_literal as _ui_bind
from src.rfu.localization import localized_widget as _ui_widget
from src.rfu.ui_strings import SecureDelete as _SDStrings

# Legacy availability flags (kept for compatibility; dependencies always ship).
STANDARD_WINDOW_AVAILABLE = True
_CP_AVAILABLE = True

logger = logging.getLogger(__name__)


def _emit_telemetry(event_type, **kw):
    """TEL: forward telemetry events to the shared emitter."""
    emit_telemetry(event_type, **kw)


# Deletion method constants to avoid string literal duplication
SINGLE_PASS_METHOD = "Single Pass (Quick)"
DOD_5220_22_M_METHOD = "DoD 5220.22-M (3 Pass)"
RANDOM_PATTERN_METHOD = "Random Pattern (7 Pass)"
GUTMANN_METHOD = "Gutmann Method (35 Pass)"
CUSTOM_PATTERN_METHOD = "Custom Pattern"


class DeletionMethod(Enum):
    """Secure deletion methods available."""

    SINGLE_PASS = SINGLE_PASS_METHOD
    DOD_5220_22_M = DOD_5220_22_M_METHOD
    RANDOM_PATTERN = RANDOM_PATTERN_METHOD
    GUTMANN_METHOD = GUTMANN_METHOD
    CUSTOM_PATTERN = CUSTOM_PATTERN_METHOD


class SecureDeleteResult:
    """Result of a secure deletion operation."""

    def __init__(
        self,
        success: bool = True,
        message: str = "",
        files_processed: int = 0,
        bytes_processed: int = 0,
        errors: list[str] | None = None,
        verification_passed: bool = True,
    ):
        self.success = success
        self.message = message
        self.files_processed = files_processed
        self.bytes_processed = bytes_processed
        self.errors = errors or []
        self.verification_passed = verification_passed
        self.duration = 0.0
        self.skipped: list[str] = []
        self.symlinks_removed = 0
        self.directories_removed = 0


class SecureDeleteEngine:
    """Core secure deletion engine with military-grade algorithms."""

    # Gutmann Method patterns (35 passes)
    GUTMANN_PATTERNS: ClassVar[list[int | None]] = [
        # Pass 1-4: Random patterns
        None,
        None,
        None,
        None,
        # Pass 5-31: Specific patterns to defeat various encoding schemes
        0x55,
        0xAA,
        0x92,
        0x49,
        0x24,
        0x00,
        0x11,
        0x22,
        0x33,
        0x44,
        0x55,
        0x66,
        0x77,
        0x88,
        0x99,
        0xAA,
        0xBB,
        0xCC,
        0xDD,
        0xEE,
        0xFF,
        0x92,
        0x49,
        0x24,
        0x00,
        0x11,
        0x22,
        # Pass 32-35: Random patterns
        None,
        None,
        None,
        None,
    ]

    def _on_theme_changed(self, variant: str) -> None:
        """Re-apply token-based stylesheets when the active theme variant changes."""
        # stylesheets applied at init; live re-apply pending TH-4c/4d

    def __init__(self, progress_callback: Callable[[int, str], None] | None = None):
        """Initialize the secure delete engine.

        Args:
            progress_callback: Optional callback for progress updates
                              (percentage, message)
        """
        self.progress_callback = progress_callback
        self.cancel_requested = False
        self._last_written_digest: bytes | None = None
        self.logger = logging.getLogger(__name__)

        # Configure logging
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
            )
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)
            self.logger.setLevel(logging.INFO)

    def secure_delete_files(
        self,
        file_paths: list[str],
        method: DeletionMethod,
        verify: bool = True,
        custom_pattern: bytes | None = None,
    ) -> SecureDeleteResult:
        """Securely delete files and folders.

        Symbolic links are removed without touching their targets; special
        files and files with several hard links are skipped (reported in
        ``result.errors``).  Selected folders are removed bottom-up once the
        items inside them have been deleted.

        Args:
            file_paths: Files or directories to delete.
            method: Deletion method to use.
            verify: Re-read each file after the last pass and check that it
                holds exactly what that pass wrote.
            custom_pattern: Byte pattern for ``DeletionMethod.CUSTOM_PATTERN``.

        Returns:
            SecureDeleteResult with operation details.
        """
        start_time = time.time()
        result = SecureDeleteResult()

        try:
            self.logger.info(
                f"Starting secure deletion with method: " f"{method.value}"
            )
            if method == DeletionMethod.CUSTOM_PATTERN and not custom_pattern:
                result.success = False
                result.message = "Custom Pattern needs a hex byte pattern (e.g. DE AD BE EF)"
                result.errors.append(result.message)
                return result

            plan = plan_deletion(list(file_paths))
            result.errors.extend(plan.missing)
            result.errors.extend(plan.skipped)
            result.skipped = list(plan.skipped)
            if plan.is_empty:
                return self._handle_no_files_result(result)

            # Process files
            processed_files, processed_bytes = self._process_file_deletion(
                plan.files, method, verify, result, custom_pattern
            )
            links_removed = self._remove_symlinks(plan.symlinks, result)
            dirs_removed = self._remove_directories(plan.directories, result)
            result.symlinks_removed = links_removed
            result.directories_removed = dirs_removed

            # Finalize results
            return self._finalize_deletion_result(
                result,
                processed_files,
                processed_bytes,
                len(plan.files),
                start_time,
                plan,
            )

        except Exception as e:  # ERR: non-fatal — surfaced via result object
            logger.exception("Secure deletion failed")
            return self._handle_deletion_error(result, e)

    def _expand_file_paths(
        self, file_paths: list[str], result: SecureDeleteResult
    ) -> list[str]:
        """Expand directory paths to the regular files that are safe to wipe."""
        plan = plan_deletion(list(file_paths))
        result.errors.extend(plan.missing)
        result.errors.extend(plan.skipped)
        return plan.files

    def _handle_no_files_result(self, result: SecureDeleteResult) -> SecureDeleteResult:
        """Handle case when no valid files are found."""
        result.success = False
        result.message = "No valid files found to delete"
        return result

    def _process_file_deletion(
        self,
        all_files: list[str],
        method: DeletionMethod,
        verify: bool,
        result: SecureDeleteResult,
        custom_pattern: bytes | None = None,
    ) -> tuple:
        """Process deletion of all files and return counts."""
        total_files = len(all_files)
        total_bytes = 0
        for f in all_files:
            with contextlib.suppress(OSError):
                total_bytes += os.lstat(f).st_size

        self._update_progress(
            0,
            f"Preparing to delete {total_files} files "
            f"({self._format_bytes(total_bytes)})",
        )

        processed_files = 0
        processed_bytes = 0

        for file_path in all_files:
            if self.cancel_requested:
                result.success = False
                result.message = "Operation cancelled by user"
                break

            try:
                self._update_progress(
                    int((processed_files / total_files) * 100) if total_files else 0,
                    f"Deleting: {os.path.basename(file_path)}",
                )

                file_result = self._secure_delete_file(
                    file_path, method, verify, custom_pattern
                )

                if file_result.success:
                    processed_files += 1
                    processed_bytes += file_result.bytes_processed
                result.errors.extend(file_result.errors)
                if not file_result.verification_passed:
                    result.verification_passed = False

            except (
                Exception
            ) as e:  # ERR: non-fatal — file skipped; error added to result.errors
                error_msg = f"Error deleting {file_path}: {e!s}"
                result.errors.append(error_msg)
                self.logger.exception(error_msg)

        return processed_files, processed_bytes

    def _remove_symlinks(self, links: list[str], result: SecureDeleteResult) -> int:
        """Unlink symbolic links themselves; their targets are never opened."""
        removed = 0
        for link in links:
            if self.cancel_requested:
                break
            try:
                if not os.path.islink(link):
                    result.errors.append(
                        f"Skipped {link}: it is no longer a symbolic link"
                    )
                    continue
                os.unlink(link)
                removed += 1
                self.logger.info(f"Removed symbolic link (target untouched): {link}")
            except OSError as e:
                result.errors.append(f"Failed to remove symbolic link {link}: {e!s}")
        return removed

    def _remove_directories(
        self, directories: list[str], result: SecureDeleteResult
    ) -> int:
        """Remove walked folders bottom-up; non-empty folders are kept and reported."""
        removed = 0
        for directory in directories:
            if self.cancel_requested:
                break
            try:
                if os.path.islink(directory) or not os.path.isdir(directory):
                    continue
                os.rmdir(directory)
                removed += 1
                self.logger.info(f"Removed folder: {directory}")
            except OSError as e:
                result.errors.append(
                    f"Kept folder {directory}: {e.strerror or e} "
                    "(it still contains skipped or undeleted items)"
                )
        return removed

    def _finalize_deletion_result(
        self,
        result: SecureDeleteResult,
        processed_files: int,
        processed_bytes: int,
        total_files: int,
        start_time: float,
        plan: DeletionPlan | None = None,
    ) -> SecureDeleteResult:
        """Finalize deletion result with statistics."""
        result.files_processed = processed_files
        result.bytes_processed = processed_bytes
        result.duration = time.time() - start_time

        extras = []
        if result.symlinks_removed:
            extras.append(
                f"{result.symlinks_removed} symbolic link(s) removed, targets untouched"
            )
        if result.directories_removed:
            extras.append(f"{result.directories_removed} folder(s) removed")
        extra_text = f"; {'; '.join(extras)}" if extras else ""

        everything_done = processed_files == total_files and not result.errors
        if result.message == "Operation cancelled by user":
            result.success = False
        elif everything_done:
            result.success = True
            result.message = (
                f"Successfully deleted {processed_files} "
                f"files ({self._format_bytes(processed_bytes)}){extra_text}"
            )
        else:
            result.success = False
            skipped = len(result.skipped)
            result.message = (
                f"Partially completed: {processed_files}/"
                f"{total_files} files deleted"
                + (f"; {skipped} item(s) skipped" if skipped else "")
                + extra_text
            )

        self._update_progress(100, result.message)
        return result

    def _handle_deletion_error(
        self, result: SecureDeleteResult, error: Exception
    ) -> SecureDeleteResult:
        """Handle critical deletion errors."""
        result.success = False
        result.message = f"Critical error during deletion: {error!s}"
        result.errors.append(result.message)
        self.logger.error(result.message)
        return result

    def _secure_delete_file(
        self,
        file_path: str,
        method: DeletionMethod,
        verify: bool,
        custom_pattern: bytes | None = None,
    ) -> SecureDeleteResult:
        """Securely delete a single regular file (never through a symlink)."""
        result = SecureDeleteResult()

        try:
            # Pre-deletion validation
            if not self._validate_file_for_deletion(file_path, result):
                return result

            reason = describe_unsafe(file_path, os.lstat(file_path))
            if reason:
                result.success = False
                result.errors.append(reason)
                return result

            file_size = os.lstat(file_path).st_size
            passes = self._get_deletion_passes(method, custom_pattern)
            self._last_written_digest = None

            # Execute overwrite passes; never remove a file whose overwrite failed
            if not self._execute_overwrite_passes(file_path, passes):
                result.success = False
                result.errors.append(
                    f"Overwrite passes failed for {file_path}; file was NOT deleted"
                )
                return result

            # Verify overwrite if requested
            if verify and not self._verify_overwrite(file_path):
                result.verification_passed = False
                result.errors.append(f"Verification failed for {file_path}")

            # Final deletion
            return self._perform_final_deletion(file_path, file_size, result)

        except UnsafeTargetError as e:
            result.success = False
            result.errors.append(str(e))
        except (
            Exception
        ) as e:  # ERR: non-fatal — file skipped; error added to result.errors
            result.success = False
            result.errors.append(f"Error processing {file_path}: {e!s}")
            self.logger.exception(f'Error processing {file_path}')

        return result

    def _validate_file_for_deletion(
        self, file_path: str, result: SecureDeleteResult
    ) -> bool:
        """Validate file exists and has write permissions."""
        if not os.path.exists(file_path):
            result.errors.append(f"File not found: {file_path}")
            result.success = False
            return False

        if not os.access(file_path, os.W_OK):
            result.errors.append(f"No write permission: {file_path}")
            result.success = False
            return False

        return True

    def _get_deletion_passes(
        self, method: DeletionMethod, custom_pattern: bytes | None = None
    ) -> list:
        """Get the overwrite passes for the method.

        Each pass is ``None`` (cryptographically random data), an ``int``
        (a single repeated byte) or ``bytes`` (a repeated byte sequence).
        """
        if method == DeletionMethod.SINGLE_PASS:
            return [None]  # Single random pass
        elif method == DeletionMethod.DOD_5220_22_M:
            return [0x00, 0xFF, None]  # DoD: zeros, ones, random
        elif method == DeletionMethod.RANDOM_PATTERN:
            return [None] * 7  # 7 random passes
        elif method == DeletionMethod.GUTMANN_METHOD:
            return self.GUTMANN_PATTERNS
        # Custom pattern: one pass of the user's byte sequence, repeated.
        if not custom_pattern:
            raise ValueError("Custom Pattern needs a hex byte pattern")
        return [bytes(custom_pattern)]

    def _execute_overwrite_passes(self, file_path: str, passes: list) -> bool:
        """Execute all overwrite passes for a file."""
        for pass_num, pattern in enumerate(passes, 1):
            if self.cancel_requested:
                return False

            success = self._overwrite_file(file_path, pattern, pass_num, len(passes))
            if not success:
                return False

        return True

    def _perform_final_deletion(
        self, file_path: str, file_size: int, result: SecureDeleteResult
    ) -> SecureDeleteResult:
        """Perform the final file deletion after overwriting."""
        try:
            os.remove(file_path)
            result.success = True
            result.files_processed = 1
            result.bytes_processed = file_size
            self.logger.info(f"Successfully deleted: {file_path}")
        except OSError as e:
            result.errors.append(f"Failed to remove file {file_path}: {e!s}")
            result.success = False

        return result

    @staticmethod
    def _pattern_chunk(pattern: int | bytes | None, offset: int, length: int) -> bytes:
        if pattern is None:
            return secrets.token_bytes(length)
        if isinstance(pattern, int):
            return bytes([pattern]) * length
        start = offset % len(pattern)
        reps = (start + length) // len(pattern) + 1
        return (pattern * reps)[start : start + length]

    def _overwrite_file(
        self,
        file_path: str,
        pattern: int | bytes | None,
        pass_num: int,
        total_passes: int,
    ) -> bool:
        """Overwrite a file in place with the given pattern.

        The file is opened without following symlinks and must be a regular
        file with a single hard link (see ``safety.open_for_overwrite``).
        """
        try:
            fd = open_for_overwrite(file_path)
            digest = hashlib.sha256()
            with os.fdopen(fd, "r+b") as f:
                file_size = os.fstat(f.fileno()).st_size
                bytes_written = 0
                chunk_size = 1024 * 1024  # 1MB chunks

                while bytes_written < file_size:
                    if self.cancel_requested:
                        return False

                    current_chunk = min(chunk_size, file_size - bytes_written)
                    data = self._pattern_chunk(pattern, bytes_written, current_chunk)
                    digest.update(data)

                    f.seek(bytes_written)
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())  # Force write to disk

                    bytes_written += current_chunk

                    # Update progress
                    file_progress = int((bytes_written / file_size) * 100)
                    self._update_progress(
                        file_progress,
                        f"Pass {pass_num}/{total_passes}: "
                        f"{os.path.basename(file_path)} ({file_progress}%)",
                    )

            self._last_written_digest = digest.digest()
            return True

        except UnsafeTargetError as e:
            self.logger.warning(str(e))
            return False
        except (
            Exception
        ):  # ERR: non-fatal — returns False; overwrite pass fails; file skipped
            self.logger.exception(f'Error overwriting {file_path}')
            return False

    def _verify_overwrite(self, file_path: str) -> bool:
        """Check the file now holds exactly what the last overwrite pass wrote."""
        expected = self._last_written_digest
        if expected is None:
            return False
        try:
            fd = open_for_overwrite(file_path)
            digest = hashlib.sha256()
            with os.fdopen(fd, "rb") as f:
                for block in iter(lambda: f.read(1024 * 1024), b""):
                    digest.update(block)
            return digest.digest() == expected

        except (
            Exception
        ):  # ERR: non-fatal — returns False; verification fails; reported in result
            self.logger.exception(f'Error verifying {file_path}')
            return False

    def _get_files_recursive(self, directory: str) -> list[str]:
        """Regular single-link files under *directory* (symlinks not followed)."""
        return plan_deletion([directory]).files

    def _remove_empty_directories(self, directory: str):
        """Remove *directory* and its sub-folders bottom-up where they are empty.

        Symlinked folders are never descended into.
        """
        plan = plan_deletion([directory])
        for root in plan.directories:
            try:
                os.rmdir(root)
                self.logger.info(f"Removed empty directory: {root}")
            except OSError:
                self.logger.debug("Folder not removed: %s", root, exc_info=True)

    def _update_progress(self, percentage: int, message: str):
        """Update progress through callback."""
        if self.progress_callback:
            try:
                self.progress_callback(percentage, message)
            except (
                Exception
            ):  # ERR: non-fatal — logged only; progress callback error ignored
                self.logger.exception('Error in progress callback')

    def _format_bytes(self, bytes_count: int) -> str:
        """Format byte count for display."""
        count = float(bytes_count)
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if count < 1024.0:
                return f"{count:.1f} {unit}"
            count /= 1024.0
        return f"{count:.1f} PB"

    def cancel(self):
        """Cancel the current operation."""
        self.cancel_requested = True
        self.logger.info("Cancellation requested")


class SecureDeleteGUI(_StandardWindow):
    """Main window for Secure Delete operations."""

    def __init__(self, hub_instance=None):
        self._hub = hub_instance
        if STANDARD_WINDOW_AVAILABLE:
            super().__init__(
                title=_SDStrings.WINDOW_TITLE,
                window_type="utility",
            )
        else:
            super().__init__()
            self.setWindowTitle(_SDStrings.WINDOW_TITLE)
            self.setGeometry(100, 100, 800, 600)

        try:
            from src.rfu.log_manager import get_log_manager

            self._logger = get_log_manager().get_logger("SecureDeleteGUI")
        except Exception:  # ERR: non-fatal — logger fallback to module logger
            logger.debug("Log manager unavailable; using std logging", exc_info=True)
            self._logger = logging.getLogger("SecureDeleteGUI")

        self.selected_files = []
        self.init_ui()
        make_central_widget_scrollable(self)
        if STANDARD_WINDOW_AVAILABLE:
            self._setup_menu_callbacks()
        register_gui_component(
            self, tool_id="secure_delete", recovery_callback=self._degraded_recovery
        )
        _emit_telemetry("ui_view_load", tool_id="secure_delete")
        ThemeManager.add_theme_changed_callback(self._on_theme_changed)

    def _on_theme_changed(self, variant: str) -> None:
        """Re-apply token-based stylesheets when the active theme variant changes."""
        # stylesheets applied at init; live re-apply deferred (TH-4c/4d)

    def health_check(self) -> bool:
        """Return True if core UI is functional (GRD-3a)."""
        try:
            return hasattr(self, "files_list") and self.files_list is not None
        except (AttributeError, RuntimeError):
            return False

    def degraded_fallback(self) -> None:
        """Enter degraded / read-only state (GRD-3b)."""
        with contextlib.suppress(AttributeError):
            self._logger.warning("SecureDeleteGUI entering degraded mode")
        _emit_telemetry(
            "ui_error_event", tool_id="secure_delete", error_type="degraded"
        )

    def _degraded_recovery(self) -> bool:
        """Guardian recovery hook: enter degraded mode, report not recovered."""
        self.degraded_fallback()
        return False

    def _setup_menu_callbacks(self):
        """Setup tool-specific menu callbacks."""
        if hasattr(self, "menu_manager"):
            # Register tool-specific callbacks
            self.menu_manager.register_callback("new_deletion", self.clear_selection)
            self.menu_manager.register_callback("help_secure_delete", self.show_help)

    def show_help(self):
        """Show comprehensive help for Secure Delete tool."""
        help_text = """
        <h2>Secure Delete Tool - Comprehensive Guide</h2>

        <h3>🗑️ Overview</h3>
        <p>The Secure Delete tool provides military-grade file deletion capabilities that
        prevent data recovery by overwriting files multiple times with random data patterns.</p>

        <h3>🚀 Key Features</h3>
        <ul>
            <li><b>Multiple Pass Deletion</b>: 1-35 overwrite passes for maximum security</li>
            <li><b>DoD Standards</b>: DoD 5220.22-M compliant deletion patterns</li>
            <li><b>Random Overwriting</b>: Cryptographically secure random data patterns</li>
            <li><b>Directory Deletion</b>: Wipes every file in the folder, then removes the
            folder and its sub-folders bottom-up</li>
            <li><b>Verification</b>: Optionally re-reads each file after the last pass and checks it
            holds exactly what that pass wrote</li>
        </ul>

        <h3>🔒 Deletion Methods</h3>
        <ul>
            <li><b>Single Pass</b>: Quick deletion with one random overwrite</li>
            <li><b>DoD 5220.22-M</b>: 3-pass DoD standard (0x00, 0xFF, random)</li>
            <li><b>Gutmann Method</b>: 35-pass algorithm for ultimate security</li>
            <li><b>Random Pattern</b>: Multiple passes with cryptographic random data</li>
            <li><b>Custom Pattern</b>: One pass of a byte sequence you enter as hex
            (e.g. <code>DE AD BE EF</code>, up to 64 bytes), repeated across the file</li>
        </ul>

        <h3>🔗 Links and special files</h3>
        <ul>
            <li><b>Symbolic links</b> are never followed: the link itself is removed and the file or
            folder it points to is left untouched.</li>
            <li><b>Files with several hard links</b> are skipped (overwriting them would destroy the
            data under their other names); the folder holding them is kept.</li>
            <li><b>Special files</b> (pipes, sockets, devices) are skipped.</li>
            <li>Each skipped item is listed in the result.</li>
        </ul>

        <h3>⚠️ Important Warnings</h3>
        <ul>
            <li><b>Permanent Deletion</b>: Securely deleted files CANNOT be recovered</li>
            <li><b>SSD Limitations</b>: Modern SSDs may have built-in wear leveling</li>
            <li><b>File System Features</b>: Copy-on-write file systems need special handling</li>
            <li><b>Backup Considerations</b>: Files may exist in backups elsewhere</li>
            <li><b>System Files</b>: Never delete critical system files</li>
        </ul>

        <p><b>Note:</b> Free-space wiping is not provided. On SSDs and copy-on-write or journaling
        file systems an in-place overwrite cannot guarantee that every old copy of the data is gone;
        use full-disk encryption for those.</p>
        """

        Modal("Secure Delete Tool - Help", help_text, ["OK"], parent=self).exec_()

    def show_preferences(self):
        """Show Secure Delete preferences."""
        _msg = (
            "Secure Delete preferences:\n\n"
            "• Default deletion method settings\n"
            "• Overwrite pass count preferences\n"
            "• Verification options\n"
            "• Performance optimization settings\n"
            "• Logging and audit preferences\n\n"
            "Advanced preferences coming soon!"
        )
        Modal("Secure Delete Preferences", _msg, ["OK"], parent=self).exec_()

    def refresh_view(self):
        """Refresh the current view."""
        self.clear_selection()

    def clear_selection(self):
        """Clear current file selection."""
        if hasattr(self, "files_list"):
            self.files_list.clear()
        if hasattr(self, "status_label"):
            self.status_label.setText(
                "Ready - Select files or directories to securely delete"
            )
        self.selected_files = []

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
        header_label = _ui_widget(QLabel, 'Legacy.s4e58f5daf4a42190', 'setText')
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
        file_group = _ui_widget(QGroupBox, 'Legacy.s9eeccf894b023062', 'setTitle')
        file_layout = QVBoxLayout(file_group)

        # Selection buttons
        button_layout = QHBoxLayout()

        _SB = SecondaryButton
        self.select_files_button = _SB("Select Files")
        self.select_files_button.clicked.connect(self.select_files)
        button_layout.addWidget(self.select_files_button)

        _SB2 = SecondaryButton
        self.select_folder_button = _SB2("Select Folder")
        self.select_folder_button.clicked.connect(self.select_folder)
        button_layout.addWidget(self.select_folder_button)

        file_layout.addLayout(button_layout)

        # Selected files list
        self.files_list = QListWidget()
        _ui_bind(self.files_list, 'setAccessibleName', 'Legacy.sa24e25f381e65223')
        # The list (not the label) takes any extra height when maximised.
        self.files_list.setMinimumHeight(80)
        file_layout.addWidget(_ui_widget(QLabel, 'Legacy.sfde0eecd8fde1c09', 'setText'))
        file_layout.addWidget(self.files_list, 1)

        layout.addWidget(file_group, 1)

        # Add security options
        security_group = _ui_widget(QGroupBox, 'Legacy.s01175bc59247161e', 'setTitle')
        security_layout = QVBoxLayout(security_group)

        # Deletion method selection
        method_layout = QHBoxLayout()
        method_layout.addWidget(_ui_widget(QLabel, 'Legacy.s9e943b1e112b5ede', 'setText'))
        self.method_combo = QComboBox()
        _ui_bind(self.method_combo, 'setAccessibleName', 'Legacy.s44a391e425b19bd2')
        _ui_bind(self.method_combo, 'setAccessibleDescription', 'Legacy.sd0b8004e3076304c')
        self.method_combo.addItems(
            [
                SINGLE_PASS_METHOD,
                DOD_5220_22_M_METHOD,
                RANDOM_PATTERN_METHOD,
                GUTMANN_METHOD,
                CUSTOM_PATTERN_METHOD,
            ]
        )
        self.method_combo.setCurrentIndex(1)  # Default to DoD standard
        method_layout.addWidget(self.method_combo)
        security_layout.addLayout(method_layout)

        # Custom pattern entry (only used by "Custom Pattern")
        pattern_layout = QHBoxLayout()
        self.custom_pattern_label = QLabel("Custom pattern (hex bytes):")
        pattern_layout.addWidget(self.custom_pattern_label)
        self.custom_pattern_edit = QLineEdit()
        self.custom_pattern_edit.setPlaceholderText("e.g. DE AD BE EF")
        self.custom_pattern_edit.setAccessibleName("Custom overwrite pattern")
        self.custom_pattern_edit.setAccessibleDescription(
            "Hex bytes written repeatedly over each file when Custom Pattern is selected"
        )
        self.custom_pattern_label.setBuddy(self.custom_pattern_edit)
        pattern_layout.addWidget(self.custom_pattern_edit)
        security_layout.addLayout(pattern_layout)
        self.method_combo.currentTextChanged.connect(self._update_custom_pattern_state)
        self._update_custom_pattern_state(self.method_combo.currentText())

        # Verification option
        self.verify_deletion = _ui_widget(QCheckBox, 'Legacy.sb6057c3313ed0b85', 'setText')
        self.verify_deletion.setChecked(True)
        _ui_bind(self.verify_deletion, 'setAccessibleName', 'Legacy.s76bbbabd177be827')
        _ui_bind(self.verify_deletion, 'setAccessibleDescription', 'Legacy.sd60bbff34567bd59')
        self.verify_deletion.setMinimumHeight(44)
        security_layout.addWidget(self.verify_deletion)

        # Dry run option
        self.dry_run_checkbox = _ui_widget(QCheckBox, 'Legacy.s0af8f8b5c77641f7', 'setText')
        _ui_bind(self.dry_run_checkbox, 'setAccessibleName', 'Legacy.s9a07d10ecb8bf47a')
        _ui_bind(self.dry_run_checkbox, 'setAccessibleDescription', 'Legacy.s6693b0a7b60ff4ed')
        self.dry_run_checkbox.setChecked(True)
        self.dry_run_checkbox.setMinimumHeight(44)
        _ui_bind(self.dry_run_checkbox, 'setToolTip', 'Legacy.sdabf450a88437ff5')
        security_layout.addWidget(self.dry_run_checkbox)
        # Initial dry-run / verify / method come from Security Preferences.
        apply_secure_delete_defaults(self)

        layout.addWidget(security_group)

        # Add progress section
        progress_group = _ui_widget(QGroupBox, 'Legacy.s4664827f8e890192', 'setTitle')
        progress_layout = QVBoxLayout(progress_group)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        progress_layout.addWidget(self.progress_bar)

        self.status_label = _ui_widget(QLabel, 'Legacy.sb935f5ff589dd043', 'setText')
        self.status_label.setStyleSheet(f"padding: 10px; color: {token('text_muted')};")
        progress_layout.addWidget(self.status_label)

        layout.addWidget(progress_group)

        # Add action buttons
        action_layout = QHBoxLayout()

        self.delete_button = DestructiveButton("🗑️ Secure Delete")
        self.delete_button.set_confirmation_callback(self._confirm_secure_delete)
        self.delete_button.action_confirmed.connect(self._execute_secure_delete)
        action_layout.addWidget(self.delete_button)

        _SB3 = SecondaryButton
        self.clear_button = _SB3("Clear Selection")
        self.clear_button.clicked.connect(self.clear_selection)
        action_layout.addWidget(self.clear_button)

        layout.addLayout(action_layout)

    def select_files(self):
        """Select files for secure deletion."""
        files, _ = QFileDialog.getOpenFileNames(
            self, "Select Files for Secure Deletion", "", "All Files (*.*)"
        )
        if files:
            self.files_list.clear()
            for file_path in files:
                self.files_list.addItem(f"📄 {os.path.basename(file_path)}")
            self.selected_files = files
            self.status_label.setText(
                f"Selected {len(files)} file(s) for secure deletion"
            )

    def select_folder(self):
        """Select folder for secure deletion."""
        folder = QFileDialog.getExistingDirectory(
            self, "Select Folder for Secure Deletion"
        )
        if folder:
            self.files_list.clear()
            self.files_list.addItem(f"📁 {os.path.basename(folder)}")
            self.selected_files = [folder]
            self.status_label.setText("Selected folder for secure deletion")

    def _selected_deletion_method(self):
        return {
            SINGLE_PASS_METHOD: DeletionMethod.SINGLE_PASS,
            DOD_5220_22_M_METHOD: DeletionMethod.DOD_5220_22_M,
            RANDOM_PATTERN_METHOD: DeletionMethod.RANDOM_PATTERN,
            GUTMANN_METHOD: DeletionMethod.GUTMANN_METHOD,
            CUSTOM_PATTERN_METHOD: DeletionMethod.CUSTOM_PATTERN,
        }.get(self.method_combo.currentText(), DeletionMethod.DOD_5220_22_M)

    def _update_custom_pattern_state(self, method_text: str) -> None:
        enabled = method_text == CUSTOM_PATTERN_METHOD
        self.custom_pattern_edit.setEnabled(enabled)
        self.custom_pattern_label.setEnabled(enabled)

    def _custom_pattern(self) -> bytes | None:
        """Parsed custom pattern; raises ValueError with a user-facing message."""
        if self._selected_deletion_method() != DeletionMethod.CUSTOM_PATTERN:
            return None
        return parse_hex_pattern(self.custom_pattern_edit.text())

    @staticmethod
    def _plan_summary(plan: DeletionPlan) -> str:
        lines = [
            f"Files to overwrite and delete: {len(plan.files)}",
            f"Symbolic links to remove (targets untouched): {len(plan.symlinks)}",
            f"Folders to remove once empty: {len(plan.directories)}",
        ]
        problems = plan.missing + plan.skipped
        if problems:
            lines.append(f"Skipped / not found: {len(problems)}")
            lines.extend(f"  • {msg}" for msg in problems[:20])
            if len(problems) > 20:
                lines.append(f"  … and {len(problems) - 20} more")
        return "\n".join(lines)

    def _confirm_secure_delete(self):
        if not self.selected_files:
            QMessageBox.warning(self, "Secure Delete", "Select files before continuing.")
            return False
        try:
            pattern = self._custom_pattern()
        except ValueError as exc:
            QMessageBox.warning(self, "Secure Delete", f"Invalid custom pattern: {exc}")
            return False
        method_text = self.method_combo.currentText()
        if pattern is not None:
            method_text += f" ({pattern.hex(' ').upper()})"
        plan = plan_deletion(list(self.selected_files))
        summary = (f"Selected items: {len(self.selected_files)}\n"
                   f"Method: {method_text}\n"
                   + "\n".join(str(path) for path in self.selected_files[:100])
                   + "\n\n" + self._plan_summary(plan))
        if self.dry_run_checkbox.isChecked():
            QMessageBox.information(self, "Dry Run Preview", "No files will be changed.\n" + summary)
            return False
        from PyQt5.QtWidgets import QDialog
        return ConfirmationModal("Confirm Secure Delete", summary + "\nThis permanently deletes data and cannot be undone.",
                                 confirm_text="Delete Permanently", parent=self).exec_() == QDialog.Accepted

    def _execute_secure_delete(self):
        try:
            pattern = self._custom_pattern()
        except ValueError as exc:
            QMessageBox.warning(self, "Secure Delete", f"Invalid custom pattern: {exc}")
            return
        self._perform_secure_deletion(
            self._selected_deletion_method(), self.verify_deletion.isChecked(), pattern
        )

    def secure_delete(self):
        if self._confirm_secure_delete():
            self._execute_secure_delete()

    def _perform_secure_deletion(
        self, method: DeletionMethod, verify: bool, custom_pattern: bytes | None = None
    ):
        from PyQt5.QtCore import QObject, pyqtSignal

        from src.gui.background_task import BackgroundTask
        if not hasattr(self, '_deletion_task'):
            class Progress(QObject):
                changed = pyqtSignal(int, str)
            self._deletion_progress_signals = Progress(self)
            self._deletion_progress_signals.changed.connect(self._deletion_progress)
            central = self.centralWidget()
            layout = getattr(self, 'main_layout', None) or (
                central.layout() if central is not None else None
            )
            self._deletion_task = BackgroundTask(self, 'secure-delete', layout,
                [self.delete_button, self.select_files_button, self.select_folder_button,
                 self.clear_button, self.method_combo, self.verify_deletion, self.dry_run_checkbox,
                 self.custom_pattern_edit])
        engine = SecureDeleteEngine(self._deletion_progress_signals.changed.emit)
        self._deletion_task.cancel_callback = engine.cancel
        files = list(self.selected_files)
        self.progress_bar.setVisible(True)
        self._deletion_task.start(
            'delete',
            lambda: engine.secure_delete_files(files, method, verify, custom_pattern),
            self._handle_deletion_result,
        )

    def _deletion_progress(self, percentage, message):
        self.progress_bar.setValue(percentage)
        self.status_label.setText(message)

    def _handle_deletion_result(self, result: SecureDeleteResult):
        """Handle the completion of secure deletion operation."""
        # Re-enable UI
        self.delete_button.setEnabled(True)
        self.select_files_button.setEnabled(True)
        self.select_folder_button.setEnabled(True)
        self.progress_bar.setVisible(False)

        if result.success:
            _success_msg = (
                f"Secure deletion completed successfully!\n\n"
                f"{result.message}\n"
                f"Files processed: {result.files_processed}\n"
                f"Data overwritten: {self._format_bytes(result.bytes_processed)}\n"
                f"Duration: {result.duration:.1f} seconds\n"
                f"Verification: {'Passed' if result.verification_passed else 'Failed'}\n\n"
                f"All selected items have been securely deleted."
            )
            Modal(
                "✅ Secure Delete Complete",
                _success_msg,
                ["OK"],
                parent=self,
            ).exec_()

            # Clear selection after successful deletion
            self.clear_selection()

        else:
            # Error message
            error_details = "\n".join(result.errors[:5])  # Show first 5 errors
            if len(result.errors) > 5:
                error_details += f"\n... and {len(result.errors) - 5} more errors"

            _err_msg = (
                f"Secure deletion encountered errors:\n\n"
                f"{result.message}\n\n"
                f"Files processed: {result.files_processed}\n"
                f"Errors encountered:\n{error_details}\n\n"
                f"Some files may not have been deleted."
            )
            Modal("❌ Secure Delete Failed", _err_msg, ["OK"], parent=self).exec_()

    def _format_bytes(self, bytes_count: int) -> str:
        """Format byte count for display."""
        count = float(bytes_count)
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if count < 1024.0:
                return f"{count:.1f} {unit}"
            count /= 1024.0
        return f"{count:.1f} PB"


def main():
    """Main function for standalone execution."""
    app = QApplication(sys.argv)
    window = SecureDeleteGUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
