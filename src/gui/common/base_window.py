"""Base window class for consistent GUI behavior across the application."""

import logging
from pathlib import Path
from typing import Any

uic: Any = None

try:
    from PyQt5 import uic as _uic
    from PyQt5.QtCore import QSize, Qt
    from PyQt5.QtWidgets import (
        QAction,
        QMainWindow,
        QMenu,
        QMenuBar,
        QProgressBar,
        QStatusBar,
        QWidget,
    )

    uic = _uic

    PYQT5_AVAILABLE = True
except ImportError:
    # Fallback for when PyQt5 is not available
    PYQT5_AVAILABLE = False
    QMainWindow = object  # type: ignore[misc,assignment]
    QWidget = object  # type: ignore[misc,assignment]
    QStatusBar = object  # type: ignore[misc,assignment]
    QProgressBar = object  # type: ignore[misc,assignment]
    QMenu = object  # type: ignore[misc,assignment]
    QAction = object  # type: ignore[misc,assignment]
    QMenuBar = object  # type: ignore[misc,assignment]
    Qt = None  # type: ignore[misc,assignment]
    QSize = None  # type: ignore[misc,assignment]
    uic = None

from src.core.error_handler import error_handler

from .settings import AppearanceSettings
from .styles import get_base_styles

logger = logging.getLogger(__name__)


class BaseWindow(QMainWindow):
    """Base class for all main windows in the application.

    Provides common functionality:
    - UI file loading
    - Window positioning and sizing
    - Progress and status updates
    - Window state management
    """

    def __init__(self, ui_file: Any = None, title: str | None = None):
        """Initialize the window.

        Args:
            ui_file: Path to the .ui file for this window
        """
        super().__init__()
        if isinstance(ui_file, (str, Path)) or ui_file is None:
            self._ui_file = Path(ui_file) if ui_file else None
        else:
            self._ui_file = None
        if title:
            self.setWindowTitle(title)
        self._load_ui()
        self.setup_window_properties()
        self._apply_shared_appearance()
        self._apply_accessibility_defaults()
        self.setup_menus()
        self._connect_signals()

    def _apply_shared_appearance(self) -> None:
        """Apply token-based shared window styling."""

        settings = AppearanceSettings()
        self.setStyleSheet(
            get_base_styles(
                theme=settings.theme,
                font_size=settings.font_size,
            )
        )

    def _apply_accessibility_defaults(self) -> None:
        """Seed baseline accessibility metadata for window surfaces."""

        self._sync_accessibility_name()
        self.setAccessibleDescription(
            "Application window with keyboard-accessible controls"
        )

    def _sync_accessibility_name(self) -> None:
        title = (self.windowTitle() or "").strip()
        self.setAccessibleName(title or "coreinator Window")

    def setWindowTitle(self, title):
        super().setWindowTitle(title)
        self._sync_accessibility_name()

    def _load_ui(self):
        """Load the UI file if provided."""
        if self._ui_file:
            try:
                uic.loadUi(self._ui_file, self)
            except Exception as e:
                logger.debug("UI file %s failed to load", self._ui_file, exc_info=True)
                error_handler.handle_error(
                    e,
                    f"loading UI file {self._ui_file}",
                    f"Failed to load UI file: {e}",
                )

    def setup_window_properties(self):
        """Set up common window properties."""
        # Center the window on screen
        self.center_on_screen()
        # Set window flags for consistent behavior
        window_flags = Qt.WindowFlags()
        window_flags |= Qt.WindowType.Window
        window_flags |= Qt.WindowType.WindowCloseButtonHint
        window_flags |= Qt.WindowType.WindowMinimizeButtonHint
        window_flags |= Qt.WindowType.WindowMaximizeButtonHint
        self.setWindowFlags(window_flags)

    def setup_menus(self):
        """Set up the application menus."""
        # Create menu bar if it doesn't exist
        menu_bar = self.menuBar()
        if menu_bar is None:
            self.setMenuBar(QMenuBar())
            menu_bar = self.menuBar()

        # Find or create View menu
        view_menu = None
        assert menu_bar is not None
        for action in menu_bar.actions():
            if action.text() == "View":
                view_menu = action.menu()
                break

        if not view_menu:
            view_menu = QMenu("View", self)
            menu_bar.addMenu(view_menu)

        # Add appearance settings action
        appearance_action = QAction("Appearance Settings...", self)
        appearance_action.triggered.connect(self.show_appearance_settings)
        appearance_action.setStatusTip("Configure application appearance")
        view_menu.addAction(appearance_action)

    def _connect_signals(self):
        """Connect any common signals. Override in subclasses."""

    def center_on_screen(self):
        """Center the window on the screen."""
        frame_geometry = self.frameGeometry()
        screen = self.screen()
        if screen is None:
            return
        center_point = screen.availableGeometry().center()
        frame_geometry.moveCenter(center_point)
        self.move(frame_geometry.topLeft())

    def set_window_size(self, width: int, height: int):
        """Set the window size.

        Args:
            width: Window width in pixels
            height: Window height in pixels
        """
        self.setFixedSize(QSize(width, height))

    def set_status_message(self, message: str):
        """Set status bar message.

        Args:
            message: Message to display
        """
        if not hasattr(self, "statusBar"):
            self.setStatusBar(QStatusBar())
        status_bar = self.statusBar()
        assert status_bar is not None
        status_bar.showMessage(message)

    def set_progress(self, value: int, maximum: int = 100):
        """Set progress in status bar.

        Args:
            value: Current progress value
            maximum: Maximum progress value
        """
        if not hasattr(self, "_progress_bar"):
            self._progress_bar = QProgressBar()
            status_bar = self.statusBar()
            assert status_bar is not None
            status_bar.addPermanentWidget(self._progress_bar)
        self._progress_bar.setMaximum(maximum)
        self._progress_bar.setValue(value)

    def save_window_state(self):
        """Save window state for restoration.

        Override in subclasses to save additional state.
        """
        self._saved_geometry = self.saveGeometry()
        self._saved_state = self.saveState()

    def restore_window_state(self):
        """Restore saved window state.

        Override in subclasses to restore additional state.
        """
        if hasattr(self, "_saved_geometry"):
            self.restoreGeometry(self._saved_geometry)
        if hasattr(self, "_saved_state"):
            self.restoreState(self._saved_state)

    def enable_ui(self, enabled: bool = True):
        """Enable or disable all UI elements in the window.

        Args:
            enabled: Whether to enable (True) or disable (False) the UI
        """
        for widget in self.findChildren(QWidget):
            widget.setEnabled(enabled)

    def showEvent(self, event):
        """Ensure children have predictable tab-focus behavior."""

        no_focus = getattr(Qt, "NoFocus", None)
        strong_focus = getattr(Qt, "StrongFocus", None)
        for widget in self.findChildren(QWidget):
            if widget.focusPolicy() == no_focus:
                continue
            if strong_focus is not None:
                widget.setFocusPolicy(strong_focus)
        super().showEvent(event)

    def show_appearance_settings(self) -> None:
        """Show the appearance settings dialog."""
        try:
            from PyQt5.QtWidgets import QMessageBox

            QMessageBox.information(
                self,
                "Appearance Settings",
                "Appearance settings will be available in a future update.",
            )
        except Exception as e:
            logger.debug("Appearance settings placeholder failed", exc_info=True)
            error_handler.handle_error(
                e,
                "showing appearance settings",
                "Failed to show appearance settings dialog",
            )
