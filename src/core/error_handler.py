"""Unified error handling utilities for coreinator."""

import logging
import sys
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any, Optional

_QObject: Any
_pyqtSignal: Any
_QApplication: Any
_QMessageBox: Any

try:
    from PyQt5.QtCore import QObject as _QObject
    from PyQt5.QtCore import pyqtSignal as _pyqtSignal
    from PyQt5.QtWidgets import QApplication as _QApplication
    from PyQt5.QtWidgets import QMessageBox as _QMessageBox
except ImportError:  # pragma: no cover - graceful fallback for headless startup
    class _QObjectFallback:
        pass

    class _FallbackSignal:
        def __call__(self, *args, **kwargs):
            return None

        def emit(self, *args, **kwargs):
            return None

    def _pyqtSignalFallback(*args, **kwargs):
        return _FallbackSignal()

    class _QApplicationFallback:
        @staticmethod
        def instance():
            return None

    class _QMessageBoxFallback:
        Critical = 0
        Warning = 1
        Information = 2

        def __init__(self, *args, **kwargs):
            pass

        def setIcon(self, *args, **kwargs):
            pass

        def setWindowTitle(self, *args, **kwargs):
            pass

        def setText(self, *args, **kwargs):
            pass

        def setDetailedText(self, *args, **kwargs):
            pass

        def exec_(self):
            return 0

    _QObject = _QObjectFallback
    _pyqtSignal = _pyqtSignalFallback
    _QApplication = _QApplicationFallback
    _QMessageBox = _QMessageBoxFallback

from .audit_trail import get_audit_trail
from .clock import local_timestamp
from .observability import ObservabilityService
from .runtime_env import interactive_dialogs_allowed

logger = logging.getLogger(__name__)


class ErrorHandler(_QObject):
    """Centralized error handling with GUI-friendly fallbacks."""

    error_occurred = _pyqtSignal(str, str)  # title, message

    def __init__(self) -> None:
        super().__init__()
        if getattr(self, "_initialized", False):
            return
        self._initialized = True
        self._configure()

    def _configure(self) -> None:
        self.log_dir = Path("logs")
        self.log_dir.mkdir(exist_ok=True)
        self.log_file = self.log_dir / "rfu.log"

        self.logger = logging.getLogger("RFU.ErrorHandler")
        self.audit_trail = get_audit_trail()
        self.observability = ObservabilityService(
            logger=self.logger,
            audit_trail=self.audit_trail,
        )
        if not self.logger.handlers:
            self.logger.setLevel(logging.INFO)

            file_handler = logging.FileHandler(self.log_file, encoding="utf-8")
            stream_handler = logging.StreamHandler(sys.stdout)
            formatter = logging.Formatter(
                "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
            )

            file_handler.setFormatter(formatter)
            stream_handler.setFormatter(formatter)

            self.logger.addHandler(file_handler)
            self.logger.addHandler(stream_handler)

    # ------------------------------------------------------------------
    # Logging helpers
    # ------------------------------------------------------------------
    def log_error(self, message: str, exception: Exception | None = None) -> None:
        if exception:
            self.observability.record_error(
                component="unknown",
                operation="log_error",
                message=str(message),
                exception=exception,
            )
            self.logger.error("%s: %s", message, exception)
        else:
            self.observability.record_error(
                component="unknown",
                operation="log_error",
                message=str(message),
            )
            self.logger.error(message)

    def log_warning(self, message: str) -> None:
        self.observability.record_warning(
            component="unknown",
            operation="log_warning",
            message=message,
        )
        self.logger.warning(message)

    def log_info(self, message: str) -> None:
        self.observability.record_info(
            component="unknown",
            operation="log_info",
            message=message,
        )
        self.logger.info(message)

    # ------------------------------------------------------------------
    # Dialog helpers
    # ------------------------------------------------------------------
    def _exec_dialog(self, dialog: _QMessageBox) -> None:
        # Headless/automated runs cannot answer a modal dialog: exec_() would
        # block forever (or crash the offscreen Qt platform plugin).  The error
        # has already been logged and recorded by the caller.
        if not interactive_dialogs_allowed():
            self.logger.info("Suppressed modal dialog in headless mode")
            return
        try:
            dialog.exec_()
        except Exception:  # pragma: no cover - GUI safety net
            self.logger.exception("Dialog display failed")

    def _dialogs_unavailable(self) -> bool:
        """True when no QApplication exists, so no QWidget may be created.

        Constructing a QMessageBox without a QApplication aborts the process
        (e.g. a background monitor reporting an error from a CLI/headless run).
        """
        if _QApplication.instance() is None:
            self.logger.info("Suppressed dialog: no QApplication instance")
            return True
        return False

    def show_error_dialog(
        self, title: str, message: str, details: str | None = None
    ) -> None:
        if self._dialogs_unavailable():
            self.error_occurred.emit(title, message)
            return
        dialog = _QMessageBox()
        dialog.setIcon(_QMessageBox.Critical)
        dialog.setWindowTitle(title)
        dialog.setText(message)
        if details:
            dialog.setDetailedText(details)
        self._exec_dialog(dialog)
        self.error_occurred.emit(title, message)

    def show_warning_dialog(self, title: str, message: str) -> None:
        if self._dialogs_unavailable():
            return
        dialog = _QMessageBox()
        dialog.setIcon(_QMessageBox.Warning)
        dialog.setWindowTitle(title)
        dialog.setText(message)
        self._exec_dialog(dialog)

    def show_info_dialog(self, title: str, message: str) -> None:
        if self._dialogs_unavailable():
            return
        dialog = _QMessageBox()
        dialog.setIcon(_QMessageBox.Information)
        dialog.setWindowTitle(title)
        dialog.setText(message)
        self._exec_dialog(dialog)

    # ------------------------------------------------------------------
    # Exception handling
    # ------------------------------------------------------------------
    def handle_exception(self, exc_type, exc_value, exc_traceback) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return

        error_msg = "".join(
            traceback.format_exception(exc_type, exc_value, exc_traceback)
        )
        self.logger.error("Uncaught exception: %s", error_msg)
        self.observability.record_error(
            component="unknown",
            operation="uncaught_exception",
            message=str(exc_value),
            exception=exc_value,
            metadata={
                "exception_type": getattr(exc_type, "__name__", str(exc_type)),
                "traceback": error_msg,
            },
        )
        self.audit_trail.log_security_operation(
            "uncaught_exception",
            status="error",
            metadata={
                "exception_type": getattr(exc_type, "__name__", str(exc_type)),
                "message": str(exc_value),
            },
        )

        if _QApplication.instance() is not None:
            self.show_error_dialog("Unexpected Error", str(exc_value))

    def handle_error(
        self,
        error: Exception,
        operation: str,
        user_message: str | None = None,
        context: dict[str, Any] | None = None,
        show_dialog: bool = True,
    ) -> bool:
        timestamp = local_timestamp("%Y-%m-%d %H:%M:%S")
        context_line = f"Context: {context}\n" if context else ""
        formatted = traceback.format_exc()
        if formatted.strip() == "NoneType: None":
            formatted = ""
        traceback_line = formatted if formatted else ""

        details = (
            f"Timestamp: {timestamp}\n"
            f"Operation: {operation}\n"
            f"Error: {error}\n"
            f"{context_line}Traceback:\n{traceback_line}"
        )
        self.logger.error(details)
        self.observability.record_error(
            component=(context or {}).get("component", "unknown"),
            operation=operation,
            message=str(error),
            exception=error,
            metadata={
                "error_type": type(error).__name__,
                "context": context or {},
            },
        )
        self.audit_trail.log_security_operation(
            "operation_error",
            status="error",
            resource=operation,
            metadata={
                "error_type": type(error).__name__,
                "error_message": str(error),
                "context": context or {},
            },
        )

        if show_dialog:
            default_msg = (
                f"An error occurred while {operation}.\n"
                "The error has been logged for review."
            )
            message = user_message or default_msg
            self.show_error_dialog("Operation Failed", message, details)

        return False


# ----------------------------------------------------------------------
# Convenience helpers mirroring legacy interface
# ----------------------------------------------------------------------
_error_handler: Optional["ErrorHandler"] = None


def get_error_handler() -> ErrorHandler:
    global _error_handler
    if _error_handler is None:
        _error_handler = ErrorHandler()
    return _error_handler


def safe_execute(func: Callable[..., Any], *args, **kwargs) -> Any:
    try:
        return func(*args, **kwargs)
    except Exception as exc:  # pragma: no cover - defensive wrapper
        logger.debug("safe_execute caught an error", exc_info=True)
        get_error_handler().log_error(f"Error executing {func.__name__}", exc)
        get_error_handler().audit_trail.log_security_operation(
            "safe_execute_failed",
            status="error",
            resource=func.__name__,
            metadata={"error": str(exc)},
        )
        return None


def handle_gui_error(func: Callable[..., Any]) -> Callable[..., Any]:
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as exc:  # pragma: no cover - GUI wrapper
            logger.exception("Unhandled error in GUI handler %s", func.__name__)
            get_error_handler().audit_trail.log_security_operation(
                "gui_handler_failed",
                status="error",
                resource=func.__name__,
                metadata={"error": str(exc)},
            )
            get_error_handler().show_error_dialog(
                "GUI Error",
                f"An error occurred in {func.__name__}: {exc}",
                traceback.format_exc(),
            )
            return None

    return wrapper


def install_exception_hook(handler: ErrorHandler | None = None) -> ErrorHandler:
    """Route uncaught exceptions to the shared error handler.

    Installing the global hook is an application-startup decision, so it is
    made explicitly by the entry points (``main.py``, ``src/main.py``) rather
    than as a side effect of importing this module.  Importing a shared
    service must never rewire interpreter-wide state for tests, tools, or
    scripts that merely need logging helpers.
    """

    handler = handler or get_error_handler()
    sys.excepthook = handler.handle_exception
    return handler


def uninstall_exception_hook() -> None:
    """Restore the interpreter's default exception hook."""

    sys.excepthook = sys.__excepthook__


def exception_hook_installed() -> bool:
    """Return True when the shared handler currently owns ``sys.excepthook``."""

    hook = sys.excepthook
    return isinstance(getattr(hook, "__self__", None), ErrorHandler) and getattr(hook, "__name__", "") == "handle_exception"


error_handler = get_error_handler()
