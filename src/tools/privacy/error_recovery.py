"""
Privacy Tools Error Recovery System

Provides comprehensive error handling and recovery mechanisms for privacy tools.
"""

import logging
import sys
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PyQt5.QtWidgets import QApplication, QMessageBox

from src.gui.themes import token

_module_logger = logging.getLogger(__name__)


class PrivacyToolsErrorRecovery:
    """Error recovery system for privacy tools."""

    def __init__(self):
        self.logger = self._setup_logging()
        self.recovery_strategies: dict[str, Callable[[Any, str], Any]] = {
            "ImportError": self._handle_import_error,
            "ModuleNotFoundError": self._handle_module_not_found,
            "AttributeError": self._handle_attribute_error,
            "TypeError": self._handle_type_error,
            "RuntimeError": self._handle_runtime_error,
        }

    def _setup_logging(self) -> logging.Logger:
        """Setup logging for error recovery."""
        logger = logging.getLogger("privacy_tools_recovery")
        logger.setLevel(logging.INFO)

        # Add a file handler once; creating one per instance and discarding
        # it leaked an open file handle on every PrivacyToolsErrorRecovery().
        if not logger.handlers:
            log_file = Path("privacy_tools_errors.log")
            file_handler = logging.FileHandler(log_file)
            file_handler.setLevel(logging.INFO)
            file_handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
                )
            )
            logger.addHandler(file_handler)

        return logger

    def handle_error(self, error: Exception, context: str = "") -> Any | None:
        """Handle errors with appropriate recovery strategies."""
        error_type = type(error).__name__

        self.logger.error(f"Error in {context}: {error_type} - {error!s}")
        self.logger.error(f"Traceback: {traceback.format_exc()}")

        # Try specific recovery strategy
        if error_type in self.recovery_strategies:
            return self.recovery_strategies[error_type](error, context)
        else:
            return self._handle_generic_error(error, context)

    def _handle_import_error(self, error: ImportError, context: str) -> Any | None:
        """Handle import errors with fallback mechanisms."""
        error_msg = str(error)

        if "privacy_tools" in error_msg:
            self.logger.info("Attempting privacy tools fallback")
            return self._try_privacy_tools_fallback()

        elif "gui.themes" in error_msg:
            self.logger.info("Creating minimal theme fallback")
            return self._create_minimal_theme()

        elif "StandardWindow" in error_msg:
            self.logger.info("Creating basic window fallback")
            return self._create_basic_window()

        else:
            return self._show_import_error_dialog(error, context)

    def _handle_module_not_found(
        self, error: ModuleNotFoundError, context: str
    ) -> Any | None:
        """Handle module not found errors."""
        module_name = str(error).split("'")[1] if "'" in str(error) else "unknown"

        self.logger.info(f"Module not found: {module_name}")

        # Suggest installation commands
        suggestions = {
            "PyQt5": "pip install PyQt5",
            "pathlib": "Built-in module - check Python version",
            "typing": "Built-in module - check Python version",
        }

        suggestion = suggestions.get(module_name, f"pip install {module_name}")

        self._show_module_error_dialog(module_name, suggestion)
        return None

    def _handle_attribute_error(
        self, error: AttributeError, context: str
    ) -> Any | None:
        """Handle attribute errors."""
        if "metaclass" in str(error).lower():
            self.logger.info("Metaclass conflict detected - using fallback")
            return self._handle_metaclass_conflict()

        return self._show_attribute_error_dialog(error, context)

    def _handle_type_error(self, error: TypeError, context: str) -> Any | None:
        """Handle type errors, especially metaclass conflicts."""
        if "metaclass conflict" in str(error):
            self.logger.info("Metaclass conflict detected")
            return self._handle_metaclass_conflict()

        return self._show_type_error_dialog(error, context)

    def _handle_runtime_error(self, error: RuntimeError, context: str) -> Any | None:
        """Handle runtime errors."""
        return self._show_runtime_error_dialog(error, context)

    def _handle_generic_error(self, error: Exception, context: str) -> Any | None:
        """Handle generic errors."""
        return self._show_generic_error_dialog(error, context)

    def _try_privacy_tools_fallback(self) -> Any | None:
        """Try to load privacy tools with fallback mechanism."""
        try:
            from .privacy_cleaner import PrivacyCleanerGUI

            self.logger.info("Successfully loaded privacy cleaner fallback")
            return PrivacyCleanerGUI
        except ImportError:
            self.logger.error("All privacy tools fallbacks failed")
            return None

    def _create_minimal_theme(self) -> dict[str, Any]:
        """Create minimal theme fallback."""
        return {
            "primary_color": token("accent"),
            "background_color": token("surface"),
            "text_color": token("text_primary"),
            "font_family": "Arial",
            "font_size": 10,
        }

    def _create_basic_window(self) -> type | None:
        """Create basic window fallback."""
        try:
            from PyQt5.QtWidgets import QMainWindow

            class BasicWindow(QMainWindow):
                def __init__(self, title="Privacy Tool"):
                    super().__init__()
                    self.setWindowTitle(title)
                    self.setMinimumSize(400, 300)

            return BasicWindow
        except ImportError:
            return None

    def _handle_metaclass_conflict(self) -> str | None:
        """Handle metaclass conflicts."""
        return "metaclass_conflict_resolved"

    def _show_import_error_dialog(self, error: ImportError, context: str):
        """Show import error dialog."""
        try:
            _app = QApplication.instance() or QApplication(sys.argv)  # keep alive for dialog
            QMessageBox.critical(
                None,
                "Import Error",
                f"Failed to import required module in {context}:\n\n"
                f"{error!s}\n\n"
                f"Please check your installation and dependencies.",
            )
        except Exception:  # dialog is best-effort; fall back to console
            _module_logger.debug("Error dialog failed", exc_info=True)
            print(f"Import Error in {context}: {error}")

    def _show_module_error_dialog(self, module_name: str, suggestion: str):
        """Show module not found error dialog."""
        try:
            _app = QApplication.instance() or QApplication(sys.argv)  # keep alive for dialog
            QMessageBox.critical(
                None,
                "Module Not Found",
                f"Required module '{module_name}' not found.\n\n"
                f"To install: {suggestion}\n\n"
                f"Please install the missing module and try again.",
            )
        except Exception:  # dialog is best-effort; fall back to console
            _module_logger.debug("Error dialog failed", exc_info=True)
            print(f"Module Not Found: {module_name}")
            print(f"Install with: {suggestion}")

    def _show_attribute_error_dialog(self, error: AttributeError, context: str):
        """Show attribute error dialog."""
        try:
            _app = QApplication.instance() or QApplication(sys.argv)  # keep alive for dialog
            QMessageBox.warning(
                None,
                "Attribute Error",
                f"Attribute error in {context}:\n\n"
                f"{error!s}\n\n"
                f"This may indicate a version compatibility issue.",
            )
        except Exception:  # dialog is best-effort; fall back to console
            _module_logger.debug("Error dialog failed", exc_info=True)
            print(f"Attribute Error in {context}: {error}")

    def _show_type_error_dialog(self, error: TypeError, context: str):
        """Show type error dialog."""
        try:
            _app = QApplication.instance() or QApplication(sys.argv)  # keep alive for dialog
            QMessageBox.critical(
                None,
                "Type Error",
                f"Type error in {context}:\n\n"
                f"{error!s}\n\n"
                f"This may indicate a metaclass conflict or type mismatch.",
            )
        except Exception:  # dialog is best-effort; fall back to console
            _module_logger.debug("Error dialog failed", exc_info=True)
            print(f"Type Error in {context}: {error}")

    def _show_runtime_error_dialog(self, error: RuntimeError, context: str):
        """Show runtime error dialog."""
        try:
            _app = QApplication.instance() or QApplication(sys.argv)  # keep alive for dialog
            QMessageBox.warning(
                None,
                "Runtime Error",
                f"Runtime error in {context}:\n\n"
                f"{error!s}\n\n"
                f"Please check the application state and try again.",
            )
        except Exception:  # dialog is best-effort; fall back to console
            _module_logger.debug("Error dialog failed", exc_info=True)
            print(f"Runtime Error in {context}: {error}")

    def _show_generic_error_dialog(self, error: Exception, context: str):
        """Show generic error dialog."""
        try:
            _app = QApplication.instance() or QApplication(sys.argv)  # keep alive for dialog
            QMessageBox.critical(
                None,
                "Unexpected Error",
                f"An unexpected error occurred in {context}:\n\n"
                f"{type(error).__name__}: {error!s}\n\n"
                f"Please report this issue with the error details.",
            )
        except Exception:  # dialog is best-effort; fall back to console
            _module_logger.debug("Error dialog failed", exc_info=True)
            print(f"Unexpected Error in {context}: {type(error).__name__}: {error}")


def safe_import(module_name: str, fallback: Any | None = None) -> Any | None:
    """Safely import a module with error recovery."""
    recovery = PrivacyToolsErrorRecovery()

    try:
        return __import__(module_name)
    except Exception as e:  # recovery boundary: handle_error logs the details
        _module_logger.debug("safe_import failed for %s", module_name, exc_info=True)
        result = recovery.handle_error(e, f"importing {module_name}")
        return result if result is not None else fallback


def safe_execute(func: Callable, *args, **kwargs) -> Any | None:
    """Safely execute a function with error recovery."""
    recovery = PrivacyToolsErrorRecovery()

    try:
        return func(*args, **kwargs)
    except Exception as e:  # recovery boundary: handle_error logs the details
        _module_logger.debug("safe_execute failed", exc_info=True)
        # Not every callable has __name__ (functools.partial, callable objects).
        name = getattr(func, "__name__", repr(func))
        return recovery.handle_error(e, f"executing {name}")


# Global error recovery instance
error_recovery = PrivacyToolsErrorRecovery()
