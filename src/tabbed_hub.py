"""
coreinator Hub - Unified Main Application Interface

This module provides the main hub interface that serves as the central
entry point for all file utility tools. This is a consolidated version
that combines the best features from the previous hub implementations.

Features:
- Professional tab-based interface with organized tool categories
- Comprehensive menu system with keyboard shortcuts
- Graceful fallback when dependencies are missing
- Tool registration and status management
- Professional styling and responsive layout
- Error handling and logging integration

Consolidated from:
- simple_hub.py (primary foundation - most functional)
- hub.py (hub integration features)
- rfuhub.py (core functionality and fallback mechanisms)
"""

import importlib
import logging
import os
import sys
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING, Any

logger = logging.getLogger(__name__)

# Core PyQt5 imports with graceful fallback
try:
    from PyQt5 import QtCore, QtWidgets
    from PyQt5.QtCore import QObject, Qt, pyqtSignal, pyqtSlot
    from PyQt5.QtGui import QFont, QIcon
    from PyQt5.QtWidgets import (
        QApplication,
        QGridLayout,
        QHBoxLayout,
        QLabel,
        QMainWindow,
        QMessageBox,
        QPushButton,
        QSizePolicy,
        QStatusBar,
        QTabWidget,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )

    PYQT5_AVAILABLE = True
except ImportError:
    PYQT5_AVAILABLE = False
    if not TYPE_CHECKING:
        # Headless fallbacks; type checkers always see the real PyQt5 names.
        QtCore = None
        QtWidgets = None
        QMainWindow = object
        QWidget = object
        QObject = object
        pyqtSignal = None

# Core application imports with fallback for direct execution
try:
    from src.config.config_manager import get_config_manager
    from src.log_manager import get_log_manager

    from .core.application_state import build_application_state
    from .core.error_handler import error_handler
    from .core.tool_lifecycle import ToolRuntimeTracker
except ImportError:
    # Create minimal fallbacks (hidden from type checkers, which see the real APIs)
    if not TYPE_CHECKING:
        def get_log_manager():
            import logging

            return logging.getLogger(__name__)

        def get_config_manager():
            class MockConfig:
                def get(self, _key, default=None):
                    return default

            return MockConfig()

        def build_application_state(
            _logger_name: str,
            *,
            include_config: bool = True,
            include_preferences: bool = True,
            database_available: bool = False,
        ):
            del include_preferences  # no preference service in the fallback state
            class _FallbackApplicationState:
                def __init__(self):
                    self.logger = get_log_manager()
                    self.config_manager = get_config_manager() if include_config else None
                    self.preference_manager = None
                    self.audit_trail = None
                    self.database_available = database_available

            return _FallbackApplicationState()

        class ToolRuntimeTracker:
            def __init__(self, *_args, **_kwargs):
                self._records = {}

            def register(self, *_args, **_kwargs):
                return None

            def unregister(self, *_args, **_kwargs):
                return None

            def update_progress(self, *_args, **_kwargs):
                return None

            def snapshot(self, *_args, **_kwargs):
                return None

            def clear(self):
                self._records.clear()

        def error_handler(func):
            return func


# Import constants for string literals with fallback
try:
    from src.core.constants import (
        ANALYSIS_TOOLS,
        PDF_TOOLS,
        PRIVACY_TOOLS,
        SECTION_MARGIN_STYLE,
        SEGOE_UI_FONT,
        SETTINGS_TOOLS,
        SUBTITLE_STYLE_COLOR,
        TITLE_STYLE_COLOR,
        UTILITIES_TOOLS,
    )
except ImportError:
    # Define fallback constants
    PDF_TOOLS = "PDF Tools"
    SEGOE_UI_FONT = "Segoe UI"
    TITLE_STYLE_COLOR = "color: #2c3e50; margin-bottom: 5px;"
    SUBTITLE_STYLE_COLOR = "color: #34495e; margin-bottom: 15px;"
    SECTION_MARGIN_STYLE = "margin: 10px;"
    PRIVACY_TOOLS = "Privacy Tools"
    NETWORK_TOOLS_TITLE = "Network Tools"
    SYSTEM_CLEANUP_TITLE = "System Cleanup"
    ANALYSIS_TOOLS = "Analysis Tools"
    UTILITIES_TOOLS = "Utilities Tools"
    SETTINGS_TOOLS = "Settings Tools"

# Compatibility fallback for legacy constant names used by older hub code.
NETWORK_TOOLS_TITLE = globals().get("NETWORK_TOOLS_TITLE", "Network Tools")
SYSTEM_CLEANUP_TITLE = globals().get("SYSTEM_CLEANUP_TITLE", "System Cleanup")
FILE_OPERATIONS_TITLE = "File Operations"

# CSS Color Constants for Professional Styling
PRIMARY_BLUE = "#3498db"
DARK_BLUE = "#2980b9"
DARKER_BLUE = "#1f618d"
LIGHT_BLUE = "#5dade2"
LIGHT_GRAY = "#ecf0f1"
MEDIUM_GRAY = "#bdc3c7"
DARK_GRAY = "#95a5a6"
DARKER_GRAY = "#7f8c8d"
TEXT_DARK = "#2c3e50"
WHITE = "#ffffff"
SUCCESS_GREEN = "#27ae60"
WARNING_ORANGE = "#f39c12"
ERROR_RED = "#e74c3c"

# CSS Style Constants
TITLE_HEADER_STYLE = f"color: {TEXT_DARK}; margin: 10px 0px;"

# Theme token helper with graceful fallback
try:
    from src.gui.themes import ThemeManager, Typography, token
except ImportError:
    def token(_key: str) -> str:  # type: ignore[misc]
        return ""

    class Typography:  # type: ignore[no-redef]
        @staticmethod
        def monospace():
            from PyQt5.QtGui import QFont

            return QFont("Consolas", 9)


# P1-C16: HubErrorScreen — lazy import to avoid circular deps at module load
try:
    from src.gui.components.hub_error_screen import (
        HubErrorScreen as _HubErrorScreen,
    )

    _HUB_ERROR_SCREEN_AVAILABLE = True
except ImportError:
    _HUB_ERROR_SCREEN_AVAILABLE = False
    if not TYPE_CHECKING:
        _HubErrorScreen = None

# HUB-1b: ui_strings import for tool label resolution
try:
    from src.rfu import ui_strings as _ui_strings

    _UI_STRINGS_AVAILABLE = True
except ImportError:
    _UI_STRINGS_AVAILABLE = False
    _ui_strings = None  # type: ignore[assignment]


class UtilityWindow(QMainWindow):  # QMainWindow is ``object`` without PyQt5
    """Wrapper class to ensure utilities maintain the main window's menu bar."""

    def __init__(self, parent_hub, utility_widget, title="Utility"):
        if not PYQT5_AVAILABLE:
            return

        super().__init__(parent_hub)
        self.parent_hub = parent_hub
        self.utility_widget = utility_widget
        from src.core.tool_manifest import ToolManifestRegistry
        manifest = ToolManifestRegistry.lookup(title)
        self.tool_id = manifest.tool_id if manifest else title
        self.setWindowTitle(f"coreinator - {title}")
        self.resize(900, 700)
        self.move(150, 150)
        self.setAccessibleName(f"{title} tool window")
        self.setAccessibleDescription(
            "Utility window with keyboard-accessible controls and status updates"
        )
        # Ensure maximize button is enabled
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowMaximizeButtonHint)

        # Use shared utility-window theme defaults when available.
        try:
            ThemeManager.apply_utility_window_theme(self)
        except Exception:
            logger.debug("Utility window theme could not be applied", exc_info=True)

        # Use the same menu bar as the parent hub
        if hasattr(parent_hub, "menuBar") and parent_hub.menuBar():
            self._clone_menu_bar(parent_hub.menuBar())

        # Set the utility as central widget (P1-C16: show HubErrorScreen on failure)
        try:
            self.setCentralWidget(utility_widget)
            # Scroll instead of squeezing the utility below its minimum size.
            from src.gui.scroll_layout import make_central_widget_scrollable

            make_central_widget_scrollable(self)
        except Exception as _init_err:

            _err_code = type(_init_err).__name__
            if _HUB_ERROR_SCREEN_AVAILABLE:
                _err_screen = _HubErrorScreen(title, _err_code, self)
                _err_screen.retry_requested.connect(
                    lambda: (
                        self.parent_hub.relaunch_tool_window(title)
                        if hasattr(self.parent_hub, "relaunch_tool_window")
                        else None
                    )
                )
                _err_screen.go_home_requested.connect(
                    lambda: (
                        self.parent_hub.show()
                        if hasattr(self.parent_hub, "show")
                        else None
                    )
                )
                self.setCentralWidget(_err_screen)
            else:
                raise

        # Create status bar
        status_bar = self.statusBar()
        if status_bar is not None:
            status_bar.showMessage(f"{title} ready")

            # Connect utility status signals if available
            if hasattr(utility_widget, "status_changed"):
                utility_widget.status_changed.connect(status_bar.showMessage)

    def _clone_menu_bar(self, source_menu_bar):
        """Clone menu bar from source to maintain consistency."""
        try:
            # Use the same menu manager pattern
            if hasattr(self.parent_hub, "menu_manager"):
                from src.simple_menu_manager import SimpleMenuManager

                self.menu_manager = SimpleMenuManager(self)
                self.menu_manager.create_menubar()
                self._register_delegated_callbacks()
        except Exception:
            logger.warning("Could not clone menu bar", exc_info=True)

    def _register_delegated_callbacks(self):
        """Register menu callbacks that delegate to parent hub."""
        if not hasattr(self, "menu_manager") or not hasattr(
            self.parent_hub, "menu_manager"
        ):
            return

        # Editing a tool must never dispatch an operation against the hub's data.
        parent_callbacks = getattr(self.parent_hub.menu_manager, "callbacks", {})
        for callback_name, callback_func in parent_callbacks.items():
            if callback_name in {"preferences", "show_preferences", "options", "show_options",
                                 "performance", "show_performance", "about", "user_guide",
                                 "shortcuts", "log_viewer"}:
                self.menu_manager.register_callback(callback_name, callback_func)
        for action, method in {
            "undo": "undo", "redo": "redo", "cut": "cut", "copy": "copy",
            "paste": "paste", "select_all": "select_all", "find_action": "find",
            "replace_action": "replace", "save_file": "save_file",
            "export_data": "export_data", "import_data": "import_data",
            "refresh": "refresh_view",
        }.items():
            callback = getattr(self.utility_widget, method, None)
            if callable(callback):
                self.menu_manager.register_callback(action, callback)

    def closeEvent(self, event):
        """Handle close event to clean up properly."""
        # Hide instead of closing to preserve the utility
        self.hide()
        if PYQT5_AVAILABLE:
            event.ignore()


if PYQT5_AVAILABLE:

    class _HubValidatorNotifier:
        """Adapter that forwards validator results to the coreinator hub UI."""

        def __init__(self, hub: "RFUHub") -> None:
            self._hub = hub
            self._logger = hub.logger

        def push(
            self,
            *,
            level: str,
            message: str,
            workflow: str,
            details: dict[str, object],
        ) -> None:
            display_message = f"[{workflow}] {message}"
            if level == "critical":
                self._logger.error(
                    "Validator rejection: %s | details=%s",
                    display_message,
                    details,
                )
            elif level == "warning":
                self._logger.warning(
                    "Validator warning: %s | details=%s",
                    display_message,
                    details,
                )
            else:
                self._logger.info("Validator info: %s", display_message)

            self._hub._enqueue_validator_notification(level, display_message, details)


class RFUHub(QMainWindow):  # QMainWindow is ``object`` without PyQt5
    """
    coreinator Hub - Unified Main Application Interface

    This class combines the best features from all previous hub implementations:
    - Professional GUI from simple_hub.py
    - Hub integration features from hub.py
    - Core functionality and fallbacks from rfuhub.py
    """

    # Hub integration signals (from hub.py)
    if PYQT5_AVAILABLE:
        tool_registered = pyqtSignal(str, object)
        tool_unregistered = pyqtSignal(str)
        tool_progress_updated = pyqtSignal(str, int, str)
        tool_status_changed = pyqtSignal(str, str)
        hub_event_broadcast = pyqtSignal(str, str, dict)

    def __init__(self):
        """Initialize the unified coreinator Hub."""
        if PYQT5_AVAILABLE:
            super().__init__()

        # Initialize core components
        self.application_state = build_application_state(
            "RFUHub",
            include_config=True,
            include_preferences=True,
        )
        self.logger = self.application_state.logger
        self.config = self.application_state.config_manager
        self.preference_manager = self.application_state.preference_manager
        self.tool_lifecycle = ToolRuntimeTracker(
            self.logger,
            audit_trail=self.application_state.audit_trail,
        )

        self.logger.info("coreinator Hub initializing...")

        self.hub_preferences_adapter = None
        self._init_hub_preferences_adapter()
        self.preference_badge_label = None
        self._preference_badge: dict[str, Any] | None = None
        self._session_context: dict[str, Any] | None = None
        self._last_username = ""
        self._login_prompt_shown = not PYQT5_AVAILABLE

        # Hub state management (from hub.py and rfuhub.py)
        self.registered_tools = {}
        self.tool_status = {}
        self.message_queue = []
        self.resource_manager = {
            "cpu": {"available": True, "allocated_to": None},
            "memory": {"available": True, "allocated_to": None},
            "disk": {"available": True, "allocated_to": None},
        }

        self._validator_notification_queue: deque[tuple[str, str, dict[str, object]]] = deque()
        self._validator_notification_lock = Lock()
        self._validator_notifier = None
        self._idle_watchdog_timer = None

        # Multi-Pane Explorer support (Phase 3.5 Integration)
        self.multi_pane_explorer = None
        self.current_hub_mode = None  # Will be set in _setup_gui

        # T062/T063: Readonly mode and break-glass session indicators
        self._readonly_banner = None
        self._break_glass_banner = None
        self._is_readonly_mode = False
        self._is_break_glass_session = False

        # Check for PyQt5 availability (from rfuhub.py)
        if not PYQT5_AVAILABLE:
            self.logger.warning(
                "PyQt5 not available - GUI functionality will be limited"
            )
            return

        # Initialize GUI components (from simple_hub.py)
        self._setup_gui()
        self._setup_hub_integration()
        self._setup_validator_notifications()
        self._setup_idle_timeout_watchdog()

        self.logger.info("coreinator Hub initialized successfully")
        ThemeManager.add_theme_changed_callback(self._on_theme_changed)

    def _on_theme_changed(self, variant: str) -> None:
        """Re-apply token-based stylesheets when the active theme variant changes."""
        # stylesheets applied at init; live re-apply pending TH-4c/4d

    def _init_hub_preferences_adapter(self) -> None:
        """Prepare the hub preference adapter with graceful fallback."""

        try:
            from src.rfu.preferences_adapter import HubPreferencesAdapter

            adapter = HubPreferencesAdapter()
            if adapter.is_available():
                self.logger.debug(
                    "Hub preferences adapter active via PreferenceManager"
                )
            else:
                self.logger.debug(
                    "Hub preferences adapter falling back to legacy service"
                )
            self.hub_preferences_adapter = adapter
        except Exception as exc:
            self.logger.warning(
                "Unable to initialize hub preferences adapter: %s", exc, exc_info=True
            )
            self.hub_preferences_adapter = None

    def _setup_gui(self):
        """Setup the GUI interface (adapted from simple_hub.py)."""
        if not PYQT5_AVAILABLE:
            return

        # Initialize menu system
        from src.simple_menu_manager import SimpleMenuManager

        self.menu_manager = SimpleMenuManager(self)
        self.menu_manager.create_menubar()
        self._setup_menu_callbacks()
        self.logger.info("Menu system initialized")

        # Set up the window with proper maximize support
        self.setWindowTitle("coreinator - Main Hub")
        self.resize(800, 600)
        self.move(100, 100)
        self.setWindowIcon(self._get_application_icon())
        # Ensure window can be maximized properly
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowMaximizeButtonHint)

        # Create central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Create main layout
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        # Header with title and interface toggle button
        self.header_widget = QWidget()
        header_layout = QHBoxLayout(self.header_widget)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(10)

        # Title with professional styling
        title_label = QLabel("coreinator")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_font = QFont()
        title_font.setPointSize(18)
        title_font.setBold(True)
        title_label.setFont(title_font)
        title_label.setStyleSheet(
            f"""
            QLabel {{
                color: {PRIMARY_BLUE};
                margin: 15px 0px;
                padding: 10px;
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 {WHITE}, stop:1 {LIGHT_GRAY});
                border-radius: 8px;
                border: 1px solid {MEDIUM_GRAY};
            }}
        """
        )
        header_layout.addWidget(title_label, 1)
        header_layout.addStretch(1)

        # Add interface toggle button and preference badge display
        self._create_interface_toggle_button(header_layout)
        self._create_preference_badge_display(header_layout)

        main_layout.addWidget(self.header_widget)

        # T062: Add readonly mode banner (hidden by default)
        self._create_readonly_banner(main_layout)

        # T063: Add break-glass session banner (hidden by default)
        self._create_break_glass_banner(main_layout)

        # Create stacked widget to hold both interfaces
        from PyQt5.QtWidgets import QStackedWidget

        self.interface_stack = QStackedWidget()
        main_layout.addWidget(self.interface_stack)

        # Create tab widget with professional styling
        self.tab_widget = QTabWidget()
        self.tab_widget.setAccessibleName("Main application tabs")
        self.tab_widget.setMinimumHeight(44)
        self.tab_widget.setStyleSheet(
            f"""
            QTabWidget::pane {{
                border: 1px solid {MEDIUM_GRAY};
                background-color: {WHITE};
                border-radius: 4px;
            }}
            QTabBar::tab {{
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 {LIGHT_GRAY}, stop:1 {MEDIUM_GRAY});
                border: 1px solid {DARK_GRAY};
                padding: 8px 16px;
                margin-right: 2px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
            }}
            QTabBar::tab:selected {{
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 {WHITE}, stop:1 {LIGHT_GRAY});
                border-bottom-color: {WHITE};
                border-top: 3px solid {PRIMARY_BLUE};
            }}
            QTabBar::tab:hover {{
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 {LIGHT_BLUE}, stop:1 {PRIMARY_BLUE});
                color: white;
            }}
            QPushButton {{
                min-height: 30px;
                padding: 6px 14px;
                font-family: '{SEGOE_UI_FONT}';
            }}
        """
        )
        main_layout.addWidget(self.tab_widget)

        # Create all tabs (from simple_hub.py)
        from src.gui.tool_catalogue import ToolCatalogue
        from src.rfu.localization import tr
        self.tool_catalogue = ToolCatalogue(self)
        self.tab_widget.addTab(self.tool_catalogue, tr("ToolCatalogue.TITLE"))
        self.create_logs_tab()
        self._create_appearance_tab()  # T036 — FR-025

        # Add tabbed interface to stacked widget
        self.interface_stack.addWidget(self.tab_widget)

        # Create Multi-Pane Explorer interface
        self._create_multi_pane_interface()

        # Load and set initial interface mode
        self._load_and_set_interface_mode()

        # Status bar with professional styling
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.setStyleSheet(
            f"""
            QStatusBar {{
                background-color: {LIGHT_GRAY};
                border-top: 1px solid {MEDIUM_GRAY};
                padding: 5px;
            }}
        """
        )
        self.status_bar.showMessage("coreinator Hub initialized successfully")

        # Apply startup mode that focuses solely on the tab interface
        self._apply_startup_focus_mode()

    def _setup_hub_integration(self):
        """Setup hub integration components (from hub.py)."""
        if not PYQT5_AVAILABLE:
            return

        # Connect internal signals
        if hasattr(self, "tool_registered"):
            self.tool_registered.connect(self._on_tool_registered)
            self.tool_unregistered.connect(self._on_tool_unregistered)
            self.tool_progress_updated.connect(self._on_tool_progress_updated)
            self.tool_status_changed.connect(self._on_tool_status_changed)
            self.hub_event_broadcast.connect(self._on_hub_event_broadcast)

    def _setup_validator_notifications(self) -> None:
        """Register centralized validator notifications with the GUI hub."""
        if not PYQT5_AVAILABLE:
            return

        try:
            from src.rfu.hub import register_validator_notifier
        except ImportError as exc:
            self.logger.debug("Validator notifier registration skipped: %s", exc)
            return

        self._validator_notifier = _HubValidatorNotifier(self)
        register_validator_notifier(self._validator_notifier)

    def _teardown_validator_notifications(self) -> None:
        """Unregister the validator notifier when the hub closes."""
        try:
            from src.rfu.hub import unregister_validator_notifier
        except ImportError:
            return

        if self._validator_notifier is not None:
            unregister_validator_notifier(self._validator_notifier)
            self._validator_notifier = None

    def _setup_idle_timeout_watchdog(self) -> None:
        """Configure periodic idle-timeout enforcement for the hub."""

        config_manager = getattr(self, "config", None)
        get_setting = getattr(config_manager, "get_setting", None)
        if get_setting is None:
            return

        enabled = bool(get_setting("identity", "enable_idle_watchdog", False))
        if not enabled:
            return

        database_path = self._get_identity_database_path()
        if not database_path:
            self.logger.warning(
                "Idle timeout watchdog enabled but identity database is missing"
            )
            return

        idle_minutes = int(get_setting("identity", "idle_timeout_minutes", 10))
        interval_seconds = int(get_setting("identity", "watchdog_interval_seconds", 60))

        try:
            from src.rfu import configure_idle_timeout_watcher

            configure_idle_timeout_watcher(
                database_path=database_path,
                idle_minutes=idle_minutes,
            )
        except Exception as exc:
            self.logger.warning(
                "Idle timeout watcher unavailable: %s",
                exc,
                exc_info=True,
            )
            return

        if not PYQT5_AVAILABLE:
            return

        interval_ms = max(5, interval_seconds) * 1000
        self._idle_watchdog_timer = QtCore.QTimer(self)
        self._idle_watchdog_timer.setInterval(interval_ms)
        self._idle_watchdog_timer.timeout.connect(self._execute_idle_watchdog_tick)
        self._idle_watchdog_timer.start()
        self.logger.info(
            "Idle timeout watcher polling every %s seconds (idle=%s minutes)",
            max(5, interval_seconds),
            idle_minutes,
        )

    def _stop_idle_watchdog_timer(self) -> None:
        if self._idle_watchdog_timer is None:
            return
        try:
            self._idle_watchdog_timer.stop()
            self._idle_watchdog_timer.deleteLater()
        finally:
            self._idle_watchdog_timer = None

    def _get_identity_database_path(self) -> Path | None:
        """Return the configured identity database path, if available."""

        config_manager = getattr(self, "config", None)
        get_setting = getattr(config_manager, "get_setting", None)
        raw_value: str | None = None
        if callable(get_setting):
            raw_value = (get_setting("identity", "database_path", "") or "").strip()

        candidates: list[Path] = []
        if raw_value:
            candidates.append(Path(raw_value).expanduser())

        env_path = os.getenv("RFU_IDENTITY_DB_PATH")
        if env_path:
            candidates.append(Path(env_path).expanduser())

        project_root = Path(__file__).resolve().parents[1]
        candidates.append(project_root / "data" / "rfu_identity.sqlite3")

        cwd_candidate = Path.cwd() / "data" / "rfu_identity.sqlite3"
        candidates.append(cwd_candidate)

        normalized_candidates: list[Path] = []
        seen: set[str] = set()
        for candidate in candidates:
            key = str(candidate)
            if key in seen:
                continue
            seen.add(key)
            normalized_candidates.append(candidate)

        for candidate in normalized_candidates:
            if candidate.exists():
                if raw_value and candidate != Path(raw_value).expanduser():
                    self.logger.debug(
                        "Using fallback identity database at %s",
                        candidate,
                    )
                return candidate

        if raw_value:
            self.logger.warning(
                "Configured identity database not found at %s",
                Path(raw_value).expanduser(),
            )
        else:
            self.logger.warning(
                "Identity database not found in default locations: %s",
                ", ".join(str(path) for path in normalized_candidates),
            )
        return None

    def _execute_idle_watchdog_tick(self) -> None:
        try:
            from src.rfu import run_idle_timeout_watcher

            summary = run_idle_timeout_watcher(raise_on_missing_config=False)
        except Exception as exc:
            self.logger.debug("Idle timeout watcher run skipped: %s", exc, exc_info=True)
            self._stop_idle_watchdog_timer()
            return

        if not summary:
            return

        revoked = int(summary.get("revoked_sessions", 0) or 0)
        if revoked <= 0:
            return

        self.logger.warning(
            "Idle timeout watcher revoked %s session(s); closing hub",
            revoked,
        )
        if PYQT5_AVAILABLE and hasattr(self, "hub_event_broadcast"):
            self.hub_event_broadcast.emit(
                "idle_watchdog",
                "idle-timeout",
                summary,
            )
        self._update_status_bar("Session expired due to inactivity")
        self.close()

    def _enqueue_validator_notification(
        self,
        level: str,
        message: str,
        details: dict[str, object],
    ) -> None:
        with self._validator_notification_lock:
            self._validator_notification_queue.append((level, message, details))

        if PYQT5_AVAILABLE:
            QtCore.QMetaObject.invokeMethod(
                self,
                "_process_validator_notifications",
                QtCore.Qt.ConnectionType.QueuedConnection,
            )

    @pyqtSlot()
    def _process_validator_notifications(self) -> None:
        pending: list[tuple[str, str, dict[str, object]]] = []
        with self._validator_notification_lock:
            while self._validator_notification_queue:
                pending.append(self._validator_notification_queue.popleft())

        for level, message, details in pending:
            self._update_status_bar(message)
            if not PYQT5_AVAILABLE:
                continue

            if level == "critical":
                self._show_validator_message_box(
                    QMessageBox.Critical,
                    "File Validation Rejected",
                    message,
                    details,
                )
            elif level == "warning":
                self._show_validator_message_box(
                    QMessageBox.Warning,
                    "File Validation Warning",
                    message,
                    details,
                )

    def _show_validator_message_box(
        self,
        icon: int,
        title: str,
        message: str,
        details: dict[str, object],
    ) -> None:
        if not PYQT5_AVAILABLE or not self.isVisible():
            return

        lines = [message, ""]
        reason = details.get("reason")
        if reason:
            lines.append(f"Reason: {reason}")

        detected = details.get("detected_type")
        confidence = details.get("confidence")
        if detected:
            confidence_str = confidence or "unknown"
            lines.append(f"Detected type: {detected} (confidence {confidence_str})")

        allowed = details.get("allowed_types")
        if allowed:
            lines.append("Allowed types: " + self._format_allowed_types(allowed))

        text = "\n".join(lines).strip()

        if icon == QMessageBox.Critical:
            QMessageBox.critical(self, title, text)
        elif icon == QMessageBox.Warning:
            QMessageBox.warning(self, title, text)
        else:
            QMessageBox.information(self, title, text)

    def _format_allowed_types(self, allowed: object) -> str:
        if isinstance(allowed, (list, tuple, set)):
            sequence = [str(item) for item in allowed]
        else:
            return str(allowed)

        if len(sequence) > 8:
            preview = ", ".join(sequence[:8])
            return f"{preview}, …"

        return ", ".join(sequence)

    def _load_login_prompt_callable(self):
        """Best-effort import of the login dialog callable."""

        module_candidates = (
            "src.rfu.login_dialog",
            "rfu.login_dialog",
        )
        last_error = None
        for module_name in module_candidates:
            try:
                module = importlib.import_module(module_name)
                prompt = getattr(module, "prompt_for_login", None)
                if callable(prompt):
                    return prompt
            except Exception as exc:  # pragma: no cover - import guard
                last_error = exc
                self.logger.debug(
                    "Login dialog import failed via %s: %s",
                    module_name,
                    exc,
                    exc_info=True,
                )

        raise ImportError(
            "Unable to import the login dialog from any known module path"
        ) from last_error

    def _prompt_for_login(self) -> bool:
        """Display the hub login dialog and hydrate the session context."""

        if not PYQT5_AVAILABLE:
            return True

        self.logger.debug(
            "Login prompt requested (last_user=%s, prior_session=%s)",
            self._last_username or "",
            bool(self._session_context),
        )
        self._session_context = None

        database_path = self._get_identity_database_path()
        if database_path is None:
            self.logger.warning(
                "Identity database not configured; continuing without login prompt"
            )
            self._update_preference_badge(
                None,
                fallback_text="Identity database unavailable",
            )
            return True

        try:
            stats = database_path.stat()
            resolved_details = f"size={stats.st_size} bytes"
        except OSError as exc:
            resolved_details = f"stat_error={exc}"
        self.logger.info(
            "Identity database resolved: %s (%s)",
            database_path,
            resolved_details,
        )

        try:
            prompt_for_login = self._load_login_prompt_callable()
        except ImportError as exc:
            self.logger.error("Login dialog unavailable: %s", exc)
            self._update_preference_badge(
                None,
                fallback_text="Login dialog unavailable",
            )
            QMessageBox.critical(
                self,
                "Authentication Unavailable",
                "Unable to load the login dialog component.\n\n"
                "Review the installation and try again.",
            )
            return False

        self.logger.debug(
            "Login dialog callable ready: %s.%s",
            getattr(prompt_for_login, "__module__", "<unknown>"),
            getattr(prompt_for_login, "__name__", "<callable>"),
        )

        start_time = time.perf_counter()
        try:
            result = prompt_for_login(
                database_path=database_path,
                parent=self,
                initial_username=self._last_username,
            )
        except Exception as exc:  # pragma: no cover - GUI path
            self.logger.exception("Login dialog crashed")
            QMessageBox.critical(
                self,
                "Authentication Error",
                f"The sign-in dialog encountered an unexpected error.\n\n{exc}",
            )
            return False
        finally:
            elapsed = time.perf_counter() - start_time
            self.logger.debug("Login dialog duration %.2fs", elapsed)

        if not result:
            self.logger.warning("Login dialog dismissed without authentication")
            return False

        self._session_context = result
        username = str(result.get("username") or "unknown")
        self._last_username = username
        role = result.get("role") or result.get("session", {}).get("role")
        workspace_ready = bool(result.get("workspace_ready"))
        badge = result.get("preference_badge")
        self._update_preference_badge(badge)

        # T062/T063: Update session mode banners based on role/session type
        self._update_session_mode_banners()

        status_parts = [f"Signed in as {username}"]
        if role:
            status_parts.append(f"({role})")
        if not workspace_ready:
            status_parts.append("- preferences fallback applied")
        self._update_status_bar(" ".join(status_parts))
        self.logger.info(
            "Authenticated GUI session for user %s (role=%s, workspace_ready=%s)",
            username,
            role or "unknown",
            workspace_ready,
        )
        session_id = self._resolve_audit_session_id()
        self.application_state.audit_trail.set_context(
            actor=username,
            session_id=session_id,
        )
        return True

    def _resolve_audit_actor(self) -> str | None:
        """Resolve actor from authenticated session context."""

        context = self._session_context or {}
        actor = context.get("username")
        if actor:
            return str(actor)

        session = context.get("session")
        if isinstance(session, dict):
            nested_actor = session.get("username")
            if nested_actor:
                return str(nested_actor)

        session_username = getattr(session, "username", None)
        if session_username:
            return str(session_username)

        if self._last_username:
            return self._last_username

        return None

    def _resolve_audit_session_id(self) -> str | None:
        """Resolve session id from authenticated session context."""

        context = self._session_context or {}
        session_id = context.get("session_id")
        if session_id:
            return str(session_id)

        session = context.get("session")
        if isinstance(session, dict):
            nested_session_id = session.get("session_id")
            if nested_session_id:
                return str(nested_session_id)

        attr_session_id = getattr(session, "session_id", None)
        if attr_session_id:
            return str(attr_session_id)

        return None

    def _build_audit_runtime_metadata(self) -> dict[str, Any]:
        """Build lightweight metadata derived from the active session."""

        context = self._session_context or {}
        role = context.get("role")
        session_type = context.get("session_type")
        session = context.get("session")

        if not role and isinstance(session, dict):
            role = session.get("role")
        if not session_type and isinstance(session, dict):
            session_type = session.get("session_type")

        if not role and hasattr(session, "role"):
            role = getattr(session, "role", None)
        if not session_type and hasattr(session, "session_type"):
            session_type = getattr(session, "session_type", None)

        metadata: dict[str, Any] = {
            "role": str(role) if role else "unknown",
            "session_type": str(session_type) if session_type else "standard",
            "readonly_mode": self._is_readonly_mode,
            "break_glass_session": self._is_break_glass_session,
        }

        return metadata

    def _create_interface_toggle_button(self, header_layout):
        """Create and configure the interface toggle button.

        NOTE: The src.file_explorer module has been removed.
        Interface toggle functionality is currently disabled.
        """
        # file_explorer module removed - interface toggle disabled
        self.interface_toggle = None
        self.logger.info("Interface toggle disabled - file_explorer module removed")

    def _create_preference_badge_display(self, header_layout) -> None:
        """Add a compact badge showing the authenticated preference state."""

        if not PYQT5_AVAILABLE:
            return

        badge = QLabel("Not signed in")
        badge.setObjectName("preferenceBadge")
        badge.setAlignment(
            Qt.Alignment(Qt.AlignmentFlag.AlignVCenter) | Qt.AlignmentFlag.AlignRight
        )
        badge.setMinimumWidth(200)
        badge.setStyleSheet(
            f"""
            QLabel#preferenceBadge {{
                padding: 6px 12px;
                border-radius: 12px;
                background-color: {token("color_bg_subtle")};
                color: {token("primary")};
                font-weight: bold;
            }}
            """
        )
        header_layout.addWidget(badge)
        self.preference_badge_label = badge
        self._update_preference_badge(None)

    def _update_preference_badge(
        self,
        badge: dict[str, Any] | None,
        *,
        fallback_text: str | None = None,
    ) -> None:
        self._preference_badge = badge
        if not PYQT5_AVAILABLE:
            return

        label = getattr(self, "preference_badge_label", None)
        if label is None:
            return

        if not badge:
            label.setText(fallback_text or "Not signed in")
            label.setToolTip("Sign in to personalize the workspace")
            return

        text = badge.get("text") or badge.get("label")
        label.setText(str(text or fallback_text or "Signed in"))

        tooltip_lines = []
        user = badge.get("user")
        if user:
            tooltip_lines.append(f"User: {user}")
        pref_id = badge.get("preferences_id")
        if pref_id:
            tooltip_lines.append(f"Preferences: {pref_id}")
        layout_hint = badge.get("layout")
        if layout_hint:
            tooltip_lines.append(f"Layout: {layout_hint}")
        favorites = badge.get("favorite_tools")
        if isinstance(favorites, list) and favorites:
            preview = ", ".join(str(item) for item in favorites[:3])
            tooltip_lines.append(f"Favorites: {preview}")
        label.setToolTip("\n".join(tooltip_lines) or "Authenticated session")

    def _create_readonly_banner(self, main_layout) -> None:
        """Create the readonly mode warning banner (T062).

        Hidden by default, shown when user logs in with readonly role.
        """
        if not PYQT5_AVAILABLE:
            return

        banner = QLabel(
            "🔒 READONLY MODE - Write operations are disabled for this account"
        )
        banner.setObjectName("readonlyBanner")
        banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        banner.setStyleSheet(
            f"""
            QLabel#readonlyBanner {{
                padding: 8px 16px;
                background-color: {WARNING_ORANGE};
                color: white;
                font-weight: bold;
                border-radius: 4px;
                margin: 4px 0px;
            }}
            """
        )
        banner.setVisible(False)
        main_layout.addWidget(banner)
        self._readonly_banner = banner

    def _create_break_glass_banner(self, main_layout) -> None:
        """Create the break-glass session warning banner (T063).

        Hidden by default, shown when user logs in with break-glass account.
        Displays warning and "Actions logged" reminder.
        """
        if not PYQT5_AVAILABLE:
            return

        banner = QLabel(
            "🚨 BREAK-GLASS SESSION - Emergency access active | "
            "All actions are logged and audited"
        )
        banner.setObjectName("breakGlassBanner")
        banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        banner.setStyleSheet(
            f"""
            QLabel#breakGlassBanner {{
                padding: 8px 16px;
                background-color: {ERROR_RED};
                color: white;
                font-weight: bold;
                border-radius: 4px;
                margin: 4px 0px;
            }}
            """
        )
        banner.setVisible(False)
        main_layout.addWidget(banner)
        self._break_glass_banner = banner

    def _update_session_mode_banners(self) -> None:
        """Update banner visibility based on session context (T062/T063)."""
        if not PYQT5_AVAILABLE:
            return

        context = self._session_context
        if not context:
            self._hide_all_session_banners()
            return

        # Extract role and session type
        role = context.get("role") or ""
        if not role and isinstance(context.get("session"), dict):
            role = context["session"].get("role", "")
        role = str(role).lower()

        session_type = context.get("session_type") or ""
        if not session_type and isinstance(context.get("session"), dict):
            session_type = context["session"].get("session_type", "")
        session_type = str(session_type).lower()

        # T062: Show readonly banner for readonly role
        self._is_readonly_mode = role == "readonly"
        if self._readonly_banner:
            self._readonly_banner.setVisible(self._is_readonly_mode)

        # T063: Show break-glass banner for break_glass session type
        self._is_break_glass_session = session_type == "break_glass"
        if self._break_glass_banner:
            self._break_glass_banner.setVisible(self._is_break_glass_session)

        # Apply readonly mode restrictions if applicable
        if self._is_readonly_mode:
            self._apply_readonly_restrictions()

    def _hide_all_session_banners(self) -> None:
        """Hide all session mode banners."""
        if self._readonly_banner:
            self._readonly_banner.setVisible(False)
        if self._break_glass_banner:
            self._break_glass_banner.setVisible(False)
        self._is_readonly_mode = False
        self._is_break_glass_session = False

    def _apply_readonly_restrictions(self) -> None:
        """Apply UI restrictions for readonly mode (T062).

        Disables write operation buttons across all tabs.
        """
        self.logger.info("Applying readonly mode restrictions")
        # Note: Individual tool tabs should check is_readonly_mode
        # and disable their write operation buttons accordingly

    def is_readonly_mode(self) -> bool:
        """Return True if session is in readonly mode (T062)."""
        return self._is_readonly_mode

    def is_break_glass_session(self) -> bool:
        """Return True if session is a break-glass session (T063)."""
        return self._is_break_glass_session

    def show_permission_toast(self, action: str = "operation") -> None:
        """Show permission denied toast/notification (T062).

        Called when readonly user attempts a write operation.
        """
        if not PYQT5_AVAILABLE:
            return

        self._update_status_bar(
            f"Permission denied: {action} not allowed in readonly mode"
        )
        QMessageBox.warning(
            self,
            "Readonly Mode",
            f"You do not have permission to perform this {action}.\n\n"
            "Your account is in readonly mode. Contact an administrator "
            "if you need write access.",
        )

    def confirm_break_glass_logout(self) -> bool:
        """Show confirmation dialog before logging out of break-glass (T063).

        Returns:
            True if user confirms logout, False to cancel.
        """
        if not PYQT5_AVAILABLE:
            return True

        if not self._is_break_glass_session:
            return True

        result = QMessageBox.question(
            self,
            "End Break-Glass Session",
            "You are about to end your break-glass emergency session.\n\n"
            "This will:\n"
            "• Log your session end time\n"
            "• Trigger credential rotation (recommended)\n"
            "• Record all actions performed during this session\n\n"
            "Do you want to proceed?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return bool(result == QMessageBox.Yes)

    def _create_multi_pane_interface(self):
        """Create the Multi-Pane Explorer interface.

        NOTE: The src.file_explorer module has been removed.
        Using a placeholder widget instead.
        """
        # file_explorer module removed - using placeholder
        self.multi_pane_explorer = None
        placeholder = QWidget()
        placeholder_layout = QVBoxLayout(placeholder)
        placeholder_label = QLabel(
            "Multi-Pane Explorer has been removed.\n"
            "Please use the Tabbed Interface instead."
        )
        placeholder_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        placeholder_layout.addWidget(placeholder_label)
        self.interface_stack.addWidget(placeholder)
        self.logger.info("Multi-Pane Explorer disabled - file_explorer module removed")

    def _load_and_set_interface_mode(self):
        """Load saved interface mode and set initial view.

        NOTE: The src.file_explorer module has been removed.
        Defaulting to tabbed interface mode.
        """
        # file_explorer module removed - default to tabbed mode
        self.current_hub_mode = "tabbed"
        self.interface_stack.setCurrentIndex(0)
        self.logger.info(
            "Interface mode defaulted to tabbed - file_explorer module removed"
        )

    def _apply_startup_focus_mode(self):
        """Hide non-tab UI so the tabbed interface is the startup focus."""
        if not PYQT5_AVAILABLE:
            return

        menu_bar = self.menuBar()
        if menu_bar:
            menu_bar.setVisible(False)

        # The status bar stays visible: hub feedback such as "tool unavailable"
        # or "Cannot reopen ..." is reported there and must be seen.
        if hasattr(self, "status_bar"):
            self.status_bar.setVisible(True)

        if hasattr(self, "header_widget"):
            self.header_widget.setVisible(False)

        if hasattr(self, "interface_toggle") and self.interface_toggle:
            self.interface_toggle.setVisible(False)
            self.interface_toggle.setEnabled(False)

        if hasattr(self, "interface_stack"):
            self.interface_stack.setCurrentIndex(0)

        if hasattr(self, "tab_widget"):
            self.tab_widget.setFocus()
            self.tab_widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        # file_explorer module removed - use simple string mode
        self.current_hub_mode = "tabbed"

    def _on_interface_mode_changed(self, new_mode):
        """Handle interface mode change from toggle button.

        NOTE: The src.file_explorer module has been removed.
        Interface mode switching is currently disabled.
        """
        # file_explorer module removed - mode switching disabled
        self.logger.info("Interface mode switching disabled - file_explorer module removed")
        # Always stay on tabbed interface
        self.interface_stack.setCurrentIndex(0)
        self.current_hub_mode = "tabbed"

    def _get_application_icon(self):
        """Get application icon with fallback."""
        try:
            icon_path = os.path.join(os.path.dirname(__file__), "icons", "app_icon.png")
            if os.path.exists(icon_path):
                return QIcon(icon_path)
        except Exception as exc:
            self.logger.debug("Icon load failed: %s", exc, exc_info=True)
        return QIcon()  # Return empty icon as fallback

    def show(self):
        """Show the hub interface with graceful fallback."""
        if not PYQT5_AVAILABLE:
            self.logger.error(
                "Cannot show GUI - PyQt5 is not installed. "
                "Please install PyQt5 to use the graphical interface."
            )
            self._show_command_line_interface()
            return

        if not self._login_prompt_shown:
            if not self._prompt_for_login():
                self.logger.warning("Authentication cancelled; shutting down hub")
                app = QApplication.instance()
                if app is not None:
                    app.quit()
                return
            self._login_prompt_shown = True

        try:
            super().show()
            self.logger.info("GUI Hub displayed successfully")
        except Exception:
            self.logger.exception("Failed to show GUI hub")
            self._show_command_line_interface()

    def _show_command_line_interface(self):
        """Show command line interface when GUI is not available (from rfuhub.py)."""
        print("\n" + "=" * 60)
        print("coreinator - COMMAND LINE MODE")
        print("=" * 60)
        print("PyQt5 is not installed. GUI mode is not available.")
        print("\nTo install PyQt5, run:")
        print("  pip install PyQt5")
        print("\nAvailable tools (command line mode):")
        print("- Configuration management")
        print("- Logging system")
        print("- Error handling")
        print("\nFor full functionality, please install PyQt5.")
        print("=" * 60)

    # Menu callback implementations (from simple_hub.py)
    def _setup_menu_callbacks(self):
        """Setup menu callbacks for the coreinator Hub."""
        if not self.menu_manager:
            return

        # File menu callbacks
        self.menu_manager.register_callback("new_project", self.new_project)
        self.menu_manager.register_callback("open_file", self.open_file)
        self.menu_manager.register_callback("save_file", self.save_file)
        self.menu_manager.register_callback("save_as_file", self.save_as_file)
        self.menu_manager.register_callback("export_data", self.export_data)
        self.menu_manager.register_callback("import_data", self.import_data)
        self.menu_manager.register_callback("print_document", self.print_document)
        self.menu_manager.register_callback("show_preferences", self.show_preferences)

        # Edit menu callbacks
        self.menu_manager.register_callback("undo", self.undo)
        self.menu_manager.register_callback("redo", self.redo)
        self.menu_manager.register_callback("cut", self.cut)
        self.menu_manager.register_callback("copy", self.copy)
        self.menu_manager.register_callback("paste", self.paste)
        self.menu_manager.register_callback("select_all", self.select_all)
        self.menu_manager.register_callback("find", self.find)
        self.menu_manager.register_callback("replace", self.replace)

        # View menu callbacks
        self.menu_manager.register_callback("zoom_in", self.zoom_in)
        self.menu_manager.register_callback("zoom_out", self.zoom_out)
        self.menu_manager.register_callback("zoom_reset", self.zoom_reset)
        self.menu_manager.register_callback("refresh", self.refresh)

        # Tools menu callbacks
        self.menu_manager.register_callback("show_options", self.show_options)
        self.menu_manager.register_callback("show_performance", self.show_performance)

        self.logger.info("Menu callbacks registered")

    def _create_styled_tool_button(self, text, tooltip, callback, primary=True):
        """Create a styled tool button with organized layout (from simple_hub.py)."""
        if not PYQT5_AVAILABLE:
            return None

        button = QPushButton(text)
        button.setAccessibleName(text)
        button.setMinimumHeight(44)
        button.setToolTip(tooltip)
        button.clicked.connect(callback)
        button.setMinimumSize(180, 70)
        button.setMaximumSize(200, 80)
        button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        if primary:
            button.setStyleSheet(
                f"""
                QPushButton {{
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 {PRIMARY_BLUE}, stop:1 {DARK_BLUE});
                    color: white;
                    border: none;
                    border-radius: 8px;
                    font-size: 11px;
                    font-weight: bold;
                    padding: 8px;
                    text-align: center;
                }}
                QPushButton:hover {{
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 {LIGHT_BLUE}, stop:1 {PRIMARY_BLUE});
                }}
                QPushButton:pressed {{
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 {DARK_BLUE}, stop:1 {DARKER_BLUE});
                }}
            """
            )
        else:
            button.setStyleSheet(
                f"""
                QPushButton {{
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 {LIGHT_GRAY}, stop:1 {MEDIUM_GRAY});
                    color: {TEXT_DARK};
                    border: 1px solid {DARK_GRAY};
                    border-radius: 8px;
                    font-size: 11px;
                    font-weight: bold;
                    padding: 8px;
                    text-align: center;
                }}
                QPushButton:hover {{
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 {WHITE}, stop:1 {LIGHT_GRAY});
                    border: 1px solid {DARKER_GRAY};
                }}
                QPushButton:pressed {{
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 {MEDIUM_GRAY}, stop:1 {DARK_GRAY});
                }}
            """
            )

        return button

    # =========================================================================
    # Tab Creation Methods (from simple_hub.py)
    # =========================================================================

    def create_analysis_tab(self):
        """Create the Analysis tab with organized grid layout."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)

        # Title
        title = QLabel(ANALYSIS_TOOLS)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = QFont()
        font.setPointSize(14)
        font.setBold(True)
        title.setFont(font)
        title.setStyleSheet(SECTION_MARGIN_STYLE)
        layout.addWidget(title)

        # Description
        desc = QLabel(
            "Tools for analyzing file properties, finding duplicates, "
            "and checking data integrity"
        )
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setStyleSheet(
            f"color: {DARKER_GRAY}; margin-bottom: 15px; font-size: 10px;"
        )
        layout.addWidget(desc)

        # Create organized grid layout
        grid_widget = QWidget()
        grid_layout = QGridLayout(grid_widget)
        grid_layout.setSpacing(12)
        grid_layout.setContentsMargins(20, 10, 20, 10)

        # Analysis tools in organized grid (3 columns)
        tools = [
            (
                "📊 Size Analyzer",
                "Analyze disk usage and file sizes",
                self.open_size_analyzer,
            ),
            (
                "🔍 Duplicate Finder",
                "Find and manage duplicate files",
                self.open_duplicate_finder,
            ),
            (
                "📁 Empty Folders",
                "Find and clean empty directories",
                self.open_empty_folders,
            ),
            (
                "✅ Checksum Verification",
                "Verify file integrity with checksums",
                self.open_checksum,
            ),
            (
                "📋 File Catalog",
                "Generate comprehensive file catalogs",
                self.open_file_catalog,
            ),
        ]

        row, col = 0, 0
        max_cols = 3

        for title_text, tooltip, callback in tools:
            btn = self._create_styled_tool_button(title_text, tooltip, callback)
            grid_layout.addWidget(btn, row, col)

            col += 1
            if col >= max_cols:
                col = 0
                row += 1

        layout.addWidget(grid_widget)
        layout.addStretch()
        self.tab_widget.addTab(tab, "Analysis")

    def create_file_operations_tab(self):
        """Create the File Operations tab (GRD-1/TEL-1/STR-1/HUB-2)."""
        self.logger.info("File Operations tab initializing")  # TEL-1
        try:
            self._create_file_operations_tab_content()
        except Exception:
            self.logger.exception("File Operations tab init failed")  # GRD-1
            self._degraded_fallback_file_ops()

    def _create_file_operations_tab_content(self):
        """Build the full File Operations tab UI."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)

        # Title  # STR-1
        _header = (
            _ui_strings.FileOperations.HEADER
            if _UI_STRINGS_AVAILABLE
            else FILE_OPERATIONS_TITLE
        )
        _desc_text = (
            _ui_strings.FileOperations.DESC
            if _UI_STRINGS_AVAILABLE
            else "Tools for file manipulation, splitting, copying, and synchronization"
        )
        title = QLabel(_header)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = QFont()
        font.setPointSize(14)
        font.setBold(True)
        title.setFont(font)
        title.setStyleSheet(TITLE_HEADER_STYLE)
        layout.addWidget(title)

        # Description
        desc = QLabel(_desc_text)
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setStyleSheet(
            f"color: {DARKER_GRAY}; margin-bottom: 15px; font-size: 10px;"
        )
        layout.addWidget(desc)

        # Create organized grid layout
        grid_widget = QWidget()
        grid_layout = QGridLayout(grid_widget)
        grid_layout.setSpacing(12)
        grid_layout.setContentsMargins(20, 10, 20, 10)

        # File operations tools
        tools = [
            (
                "📂 File Splitter",
                "Split large files into smaller chunks",
                self.open_file_splitter,
            ),
            (
                "📋 Copy/Move/Sync",
                "Advanced file operations",
                self.open_cmsd_logic,
            ),
            (
                "🔄 Sync & Backup",
                "Synchronization and backup tools",
                self.open_sync_backup,
            ),
            (
                "📁 Advanced Folders",
                "Manage advanced folder configurations and search",
                self.open_advanced_folders,
            ),
            ("⏰ File Touch", "Modify file timestamps", self.open_file_touch),
            (
                "📁 Organize Files",
                "Organize files by rules",
                self.open_organize_files,
            ),
            (
                "🗂️ Batch Rename",
                "Rename multiple files",
                self.open_batch_rename,
            ),
        ]

        row, col = 0, 0
        max_cols = 3

        for title_text, tooltip, callback in tools:
            btn = self._create_styled_tool_button(title_text, tooltip, callback)
            grid_layout.addWidget(btn, row, col)

            col += 1
            if col >= max_cols:
                col = 0
                row += 1

        layout.addWidget(grid_widget)
        layout.addStretch()
        _tab_title = (
            _ui_strings.FileOperations.TITLE
            if _UI_STRINGS_AVAILABLE
            else FILE_OPERATIONS_TITLE
        )
        self.tab_widget.addTab(tab, _tab_title)

    def create_metadata_tab(self):
        """Create the Metadata tab with organized grid layout."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)

        # Title
        title = QLabel("Metadata Tools")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = QFont()
        font.setPointSize(14)
        font.setBold(True)
        title.setFont(font)
        title.setStyleSheet(TITLE_HEADER_STYLE)
        layout.addWidget(title)

        # Description
        desc = QLabel(
            "Tools for viewing and editing file metadata, "
            "EXIF data, and document properties"
        )
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setStyleSheet(
            f"color: {DARKER_GRAY}; margin-bottom: 15px; font-size: 10px;"
        )
        layout.addWidget(desc)

        # Create organized grid layout
        grid_widget = QWidget()
        grid_layout = QGridLayout(grid_widget)
        grid_layout.setSpacing(12)
        grid_layout.setContentsMargins(20, 10, 20, 10)

        # Metadata tools
        tools = [
            (
                "🖼️ Image Metadata",
                "Edit image metadata and properties",
                self.open_image_metadata,
            ),
            (
                "📄 Office Documents",
                "Edit office document metadata",
                self.open_office_metadata,
            ),
            (
                "📷 EXIF Data Viewer",
                "View and edit EXIF camera data",
                self.open_exif_viewer,
            ),
            (
                "🔍 Metadata Analyzer",
                "Analyze file metadata patterns",
                self.open_metadata_analyzer,
            ),
            (
                "🏷️ Tag Editor",
                "Edit file tags and labels",
                self.open_tag_editor,
            ),
            (
                "📊 Property Inspector",
                "Inspect detailed file properties",
                self.open_property_inspector,
            ),
        ]

        row, col = 0, 0
        max_cols = 3

        for title_text, tooltip, callback in tools:
            btn = self._create_styled_tool_button(title_text, tooltip, callback)
            grid_layout.addWidget(btn, row, col)

            col += 1
            if col >= max_cols:
                col = 0
                row += 1

        layout.addWidget(grid_widget)
        layout.addStretch()
        self.tab_widget.addTab(tab, "Metadata")

    def create_network_tab(self):
        """Create the Network tab with organized grid layout."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)

        # Title
        title = QLabel(NETWORK_TOOLS_TITLE)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = QFont()
        font.setPointSize(14)
        font.setBold(True)
        title.setFont(font)
        title.setStyleSheet(TITLE_HEADER_STYLE)
        layout.addWidget(title)

        # Description
        desc = QLabel(
            "Network connectivity, scanning, file transfer, and remote access tools"
        )
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setStyleSheet(
            f"color: {DARKER_GRAY}; margin-bottom: 15px; font-size: 10px;"
        )
        layout.addWidget(desc)

        # Create organized grid layout
        grid_widget = QWidget()
        grid_layout = QGridLayout(grid_widget)
        grid_layout.setSpacing(12)
        grid_layout.setContentsMargins(20, 10, 20, 10)

        # Network tools
        tools = [
            (
                "🌐 Network Scanner",
                "Scan and discover network devices",
                self.open_network_scan,
            ),
            (
                "🔌 Connectivity Test",
                "Test network connectivity and speed",
                self.open_connectivity_test,
            ),
            (
                "📡 Network Transfer",
                "Transfer files over network",
                self.open_network_transfer,
            ),
            (
                "🔗 Bookmark Manager",
                "Manage network bookmarks and links",
                self.open_bookmark_manager,
            ),
            (
                "📊 Bandwidth Monitor",
                "Monitor network bandwidth usage",
                self.open_bandwidth_test,
            ),
            (
                "🛡️ Network Security",
                "Network security analysis tools",
                self.open_network_security,
            ),
        ]

        row, col = 0, 0
        max_cols = 3

        for title_text, tooltip, callback in tools:
            btn = self._create_styled_tool_button(title_text, tooltip, callback)
            grid_layout.addWidget(btn, row, col)

            col += 1
            if col >= max_cols:
                col = 0
                row += 1

        layout.addWidget(grid_widget)
        layout.addStretch()
        self.tab_widget.addTab(tab, "Network")

    def create_pdf_tools_tab(self):
        """Create the PDF Tools tab with folder-based dynamic structure."""
        try:
            # The embedded PDF widget is the registered "pdf-utilities" entry
            # point; resolve it through the manifest rather than importing a
            # tool module directly from the hub.
            from src.core.tool_lifecycle import (
                describe_tool_import_failure,
                resolve_tool_class,
            )
            from src.core.tool_manifest import ToolManifestRegistry

            entry = ToolManifestRegistry.lookup("pdf-utilities")
            widget_cls = (
                resolve_tool_class(entry.module_path, entry.class_name) if entry else None
            )
            if widget_cls is None:
                raise ImportError(
                    describe_tool_import_failure(entry.module_path, entry.class_name)
                    if entry
                    else "pdf-utilities is not registered"
                )

            pdf_tools_widget = widget_cls(self)
            self.tab_widget.addTab(pdf_tools_widget, PDF_TOOLS)
            self.logger.info(f"{PDF_TOOLS} tab created with enhanced widget")

        except Exception:
            self.logger.exception("Failed to create enhanced PDF Tools tab")
            self._create_simple_pdf_tools_tab()

    def _create_simple_pdf_tools_tab(self):
        """Create a simple PDF Tools tab as fallback."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)

        # Professional header
        title = QLabel(PDF_TOOLS)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(QFont(SEGOE_UI_FONT, 16, QFont.Bold))
        title.setStyleSheet(TITLE_STYLE_COLOR)
        layout.addWidget(title)

        # Description
        desc = QLabel("PDF processing, conversion, security, and analysis tools")
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setFont(QFont(SEGOE_UI_FONT, 10))
        desc.setStyleSheet(SUBTITLE_STYLE_COLOR)
        layout.addWidget(desc)

        # Create grid widget for tools
        grid_widget = QWidget()
        grid_layout = QGridLayout(grid_widget)
        grid_layout.setSpacing(12)
        grid_layout.setContentsMargins(0, 0, 0, 0)

        # PDF tools
        tools = [
            ("📄 PDF Merger", "Combine multiple PDFs into one", self.open_pdf_merger),
            ("✂️ PDF Splitter", "Split PDF into separate pages", self.open_pdf_splitter),
            (
                "🔄 PDF Converter",
                "Convert PDFs to other formats",
                self.open_pdf_converter,
            ),
            ("🔒 PDF Security", "Add passwords and encryption", self.open_pdf_security),
            (
                "🔍 PDF Analysis",
                "Analyze PDF structure and content",
                self.open_pdf_analysis,
            ),
            ("🖼️ PDF Optimizer", "Optimize and compress PDFs", self.open_pdf_optimizer),
        ]

        for i, (title_text, desc_text, callback) in enumerate(tools):
            row = i // 3
            col = i % 3

            tool_btn = self._create_styled_tool_button(title_text, desc_text, callback)
            grid_layout.addWidget(tool_btn, row, col)

        layout.addWidget(grid_widget)
        layout.addStretch()
        self.tab_widget.addTab(tab, PDF_TOOLS)
        self.logger.info(f"Simple {PDF_TOOLS} tab created as fallback")

    def create_privacy_tab(self):
        """Create the Privacy tab with organized grid layout."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)

        # Professional header
        title = QLabel(PRIVACY_TOOLS)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(QFont(SEGOE_UI_FONT, 16, QFont.Bold))
        title.setStyleSheet(TITLE_STYLE_COLOR)
        layout.addWidget(title)

        # Description
        desc = QLabel("Privacy protection, data cleanup, and secure browsing tools")
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setFont(QFont(SEGOE_UI_FONT, 10))
        desc.setStyleSheet(SUBTITLE_STYLE_COLOR)
        layout.addWidget(desc)

        # Create grid widget for tools
        grid_widget = QWidget()
        grid_layout = QGridLayout(grid_widget)
        grid_layout.setSpacing(12)
        grid_layout.setContentsMargins(0, 0, 0, 0)

        # Privacy tools
        tools = [
            ("🧹 Privacy Cleaner", "Clean privacy traces", self.open_privacy_cleaner),
            ("🗂️ Temp File Cleanup", "Remove temporary files", self.open_temp_cleanup),
            ("🌐 Browser Cleanup", "Clear browsing history", self.open_browser_cleanup),
            (
                "⚙️ Privacy Settings",
                "Configure privacy settings",
                self.open_privacy_settings,
            ),
            ("🔍 Data Scanner", "Scan for sensitive data", self.open_data_scanner),
            (
                "🛡️ Privacy Shield",
                "Advanced privacy protection",
                self.open_privacy_shield,
            ),
        ]

        for i, (title_text, desc_text, callback) in enumerate(tools):
            row = i // 3
            col = i % 3

            tool_btn = self._create_styled_tool_button(title_text, desc_text, callback)
            grid_layout.addWidget(tool_btn, row, col)

        layout.addWidget(grid_widget)
        layout.addStretch()
        self.tab_widget.addTab(tab, "Privacy")

    def create_security_tab(self):
        """Create the Security tab with organized grid layout."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)

        # Professional header
        title = QLabel("Security Tools")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(QFont(SEGOE_UI_FONT, 16, QFont.Bold))
        title.setStyleSheet(TITLE_STYLE_COLOR)
        layout.addWidget(title)

        # Description
        desc = QLabel("File encryption, secure deletion, and security analysis tools")
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setFont(QFont(SEGOE_UI_FONT, 10))
        desc.setStyleSheet(SUBTITLE_STYLE_COLOR)
        layout.addWidget(desc)

        # Create grid widget for tools
        grid_widget = QWidget()
        grid_layout = QGridLayout(grid_widget)
        grid_layout.setSpacing(12)
        grid_layout.setContentsMargins(0, 0, 0, 0)

        # Security tools
        tools = [
            (
                "🔒 File Encryption",
                "Encrypt files and folders",
                self.open_encrypt_decrypt,
            ),
            ("🗑️ Secure Delete", "Permanently delete files", self.open_secure_delete),
            (
                "🔑 Password Generator",
                "Generate strong passwords",
                self.open_password_generator,
            ),
            ("🔍 Security Scan", "Scan for vulnerabilities", self.open_security_scan),
            (
                "🛡️ Security Monitor",
                "Monitor system security",
                self.open_security_monitor,
            ),
            (
                "⚙️ Security Settings",
                "Configure security preferences",
                self.open_security_settings,
            ),
        ]

        for i, (title_text, desc_text, callback) in enumerate(tools):
            row = i // 3
            col = i % 3

            tool_btn = self._create_styled_tool_button(title_text, desc_text, callback)
            grid_layout.addWidget(tool_btn, row, col)

        layout.addWidget(grid_widget)
        layout.addStretch()
        self.tab_widget.addTab(tab, "Security")

    def create_system_tab(self):
        """Create the System tab with organized grid layout."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)

        # Professional header
        title = QLabel("System Tools")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(QFont(SEGOE_UI_FONT, 16, QFont.Bold))
        title.setStyleSheet(TITLE_STYLE_COLOR)
        layout.addWidget(title)

        # Description
        desc = QLabel("System monitoring, analysis, and maintenance tools")
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setFont(QFont(SEGOE_UI_FONT, 10))
        desc.setStyleSheet(SUBTITLE_STYLE_COLOR)
        layout.addWidget(desc)

        # Create grid widget for tools
        grid_widget = QWidget()
        grid_layout = QGridLayout(grid_widget)
        grid_layout.setSpacing(12)
        grid_layout.setContentsMargins(0, 0, 0, 0)

        # System tools
        tools = [
            ("💻 System Information", "View system specs", self.open_system_info),
            ("💿 Disk Usage Analyzer", "Analyze disk space", self.open_disk_analyzer),
            ("⚡ Process Monitor", "Monitor processes", self.open_process_monitor),
            (
                "🧹 "
                + (
                    _ui_strings.SystemCleanup.TITLE
                    if _UI_STRINGS_AVAILABLE
                    else SYSTEM_CLEANUP_TITLE
                ),
                "Clean system cache",
                self.open_system_cleanup,
            ),
            (
                "📊 Performance Monitor",
                "Monitor performance",
                self.open_performance_monitor,
            ),
            ("⚙️ System Settings", "Configure system", self.open_system_settings),
        ]

        for i, (title_text, desc_text, callback) in enumerate(tools):
            row = i // 3
            col = i % 3

            tool_btn = self._create_styled_tool_button(title_text, desc_text, callback)
            grid_layout.addWidget(tool_btn, row, col)

        layout.addWidget(grid_widget)
        layout.addStretch()
        self.tab_widget.addTab(tab, "System")

    def create_logs_tab(self):
        """Create the logs tab with enhanced display (GRD-1/TEL-1/STR-1/HUB-2)."""
        self.logger.info("Logs tab initializing")  # TEL-1
        try:
            self._create_logs_tab_content()
        except Exception:
            self.logger.exception("Logs tab init failed")  # GRD-1
            self._degraded_fallback_logs()

    def _create_logs_tab_content(self):
        """Build the full Logs tab UI."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)

        # Professional header  # STR-1
        _header = (
            _ui_strings.Logs.HEADER if _UI_STRINGS_AVAILABLE else "Application Logs"
        )
        _desc_text = (
            _ui_strings.Logs.DESC
            if _UI_STRINGS_AVAILABLE
            else "Real-time application logs and system monitoring"
        )
        title = QLabel(_header)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(QFont(SEGOE_UI_FONT, 16, QFont.Bold))
        title.setStyleSheet(TITLE_STYLE_COLOR)
        layout.addWidget(title)

        # Description
        desc = QLabel(_desc_text)
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setFont(QFont(SEGOE_UI_FONT, 10))
        desc.setStyleSheet(SUBTITLE_STYLE_COLOR)
        layout.addWidget(desc)

        # Enhanced log viewer
        self.log_viewer = QTextEdit()
        self.log_viewer.setAccessibleName("Application log viewer")
        self.log_viewer.setReadOnly(True)
        self.log_viewer.setStyleSheet(
            f"""
            QTextEdit {{
                background-color: {token("dialog_background")};
                border: 2px solid {token("color_bg_tint")};
                border-radius: 8px;
                padding: 10px;
                font-family: 'Consolas', 'Monaco', monospace;
                font-size: 11px;
                color: {token("primary")};
            }}
            QTextEdit:focus {{
                border-color: {token("accent")};
            }}
        """
        )
        # The viewer takes all spare height; its minimum must leave room for
        # the header and the button row at the hub's 800x600 default size.
        self.log_viewer.setMinimumHeight(200)
        layout.addWidget(self.log_viewer, 1)

        # Load recent logs
        self.load_recent_logs()

        # Control buttons
        from PyQt5.QtWidgets import QHBoxLayout

        controls_layout = QHBoxLayout()
        controls_layout.setSpacing(10)

        refresh_btn = QPushButton(
            _ui_strings.Logs.BTN_REFRESH if _UI_STRINGS_AVAILABLE else "🔄 Refresh Logs"
        )
        refresh_btn.setAccessibleName("Refresh logs")
        refresh_btn.setMinimumHeight(44)
        refresh_btn.clicked.connect(self.load_recent_logs)
        refresh_btn.setStyleSheet(
            f"""
            QPushButton {{
                background: {SUCCESS_GREEN};
                border: none;
                color: white;
                padding: 8px 16px;
                border-radius: 6px;
                font-weight: bold;
                min-width: 120px;
            }}
            QPushButton:hover {{ background: {token("semantic_success_hover")}; }}
        """
        )
        controls_layout.addWidget(refresh_btn)

        clear_btn = QPushButton(
            _ui_strings.Logs.BTN_CLEAR if _UI_STRINGS_AVAILABLE else "🗑️ Clear Display"
        )
        clear_btn.setAccessibleName("Clear log display")
        clear_btn.setMinimumHeight(44)
        clear_btn.clicked.connect(self.clear_log_display)
        clear_btn.setStyleSheet(
            f"""
            QPushButton {{
                background: {WARNING_ORANGE};
                border: none;
                color: white;
                padding: 8px 16px;
                border-radius: 6px;
                font-weight: bold;
                min-width: 120px;
            }}
            QPushButton:hover {{ background: {token("semantic_warning_hover")}; }}
        """
        )
        controls_layout.addWidget(clear_btn)

        export_btn = QPushButton(
            _ui_strings.Logs.BTN_EXPORT if _UI_STRINGS_AVAILABLE else "💾 Export Logs"
        )
        export_btn.setAccessibleName("Export logs")
        export_btn.setMinimumHeight(44)
        export_btn.clicked.connect(self.export_logs)
        export_btn.setStyleSheet(
            f"""
            QPushButton {{
                background: {PRIMARY_BLUE};
                border: none;
                color: white;
                padding: 8px 16px;
                border-radius: 6px;
                font-weight: bold;
                min-width: 120px;
            }}
            QPushButton:hover {{ background: {token("accent_light")}; }}
        """
        )
        controls_layout.addWidget(export_btn)

        controls_layout.addStretch()
        layout.addLayout(controls_layout)

        _tab_title = _ui_strings.Logs.TITLE if _UI_STRINGS_AVAILABLE else "Logs"
        self.tab_widget.addTab(tab, _tab_title)

    def load_recent_logs(self):
        """Load and display recent log entries."""
        try:
            log_file = os.path.join("logs", "rfu.log")
            if os.path.exists(log_file):
                with open(log_file, "r", encoding="utf-8") as f:
                    lines = f.readlines()
                    recent_lines = lines[-50:] if len(lines) > 50 else lines
                    self.log_viewer.setPlainText("".join(recent_lines))
            else:
                self.log_viewer.setPlainText("No log file found yet.")
        except Exception:  # ERR: non-fatal — surfaced via log_viewer widget
            self.logger.exception("Error loading logs")
            self.log_viewer.setPlainText(
                _ui_strings.Logs.ERR_LOAD_FAILED
                if _UI_STRINGS_AVAILABLE
                else "Could not load log file."
            )

    def clear_log_display(self):
        """Clear the log display (not the log file)."""
        self.log_viewer.clear()
        self.log_viewer.setPlainText(
            "Log display cleared. Click 'Refresh Logs' to reload."
        )
        self._update_status_bar("Log display cleared")
        self.logger.info("Log display cleared by user")

    def export_logs(self):
        """Export current logs to file."""
        try:
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            export_filename = f"exported_logs_{timestamp}.txt"

            log_content = self.log_viewer.toPlainText()
            if log_content:
                with open(export_filename, "w", encoding="utf-8") as f:
                    f.write("# coreinator Application Logs Export\n")
                    timestamp_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
                    f.write(f"# Exported on: {timestamp_str}\n")
                    f.write("# " + "=" * 38 + "\n\n")
                    f.write(log_content)

                self._update_status_bar(f"Logs exported to {export_filename}")
                self.logger.info(f"Logs exported to {export_filename}")
            else:
                self._update_status_bar("No logs to export")
                self.logger.info("Export logs requested but no content available")

        except Exception:  # ERR: non-fatal — surfaced via status bar
            self._update_status_bar(
                _ui_strings.Logs.ERR_EXPORT_FAILED
                if _UI_STRINGS_AVAILABLE
                else "Could not export logs."
            )
            self.logger.exception("Error exporting logs")

    # =========================================================================
    # Tool Opening Methods - Stubs for missing methods
    # =========================================================================

    def _health_check_logs(self) -> bool:
        """Return True if the Logs tab can be safely initialized."""
        return self.logger is not None

    def _degraded_fallback_logs(self) -> None:
        """Show a minimal fallback Logs tab when initialization fails."""
        try:
            tab = QWidget()
            layout = QVBoxLayout(tab)
            _msg = (
                _ui_strings.Logs.ERR_LOAD_FAILED
                if _UI_STRINGS_AVAILABLE
                else "Could not load log file."
            )
            lbl = QLabel(_msg)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(lbl)
            _title = _ui_strings.Logs.TITLE if _UI_STRINGS_AVAILABLE else "Logs"
            self.tab_widget.addTab(tab, _title)
        except Exception:
            self.logger.debug("Degraded fallback tab could not be shown", exc_info=True)

    def _health_check_file_ops(self) -> bool:
        """Return True if the File Operations tab can be safely initialized."""
        return True

    def _degraded_fallback_file_ops(self) -> None:
        """Show a minimal fallback File Operations tab when initialization fails."""
        try:
            tab = QWidget()
            layout = QVBoxLayout(tab)
            _msg = (
                _ui_strings.FileOperations.ERR_INIT_FAILED
                if _UI_STRINGS_AVAILABLE
                else "Could not open the File Operations tools. Please try again."
            )
            lbl = QLabel(_msg)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(lbl)
            _title = (
                _ui_strings.FileOperations.TITLE
                if _UI_STRINGS_AVAILABLE
                else FILE_OPERATIONS_TITLE
            )
            self.tab_widget.addTab(tab, _title)
        except Exception:
            self.logger.debug("Degraded fallback tab could not be shown", exc_info=True)

    def open_size_analyzer(self):
        """Open Size Analyzer via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("size-analyzer")

    def open_empty_folders(self):
        """Open Empty Folders via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("empty-folders")

    def open_checksum(self):
        """Open File Checksum via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("file-checksum")

    def open_cmsd_logic(self):
        """Open Copy/Move/Sync/Delete tool."""
        self._update_status_bar("Copy/Move/Sync/Delete - Opening...")
        self.logger.info("CMSD Logic requested")

    def open_sync_backup(self):
        """Open Synchronize via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("synchronize")

    def open_advanced_folders(self):
        """Open Advanced Folders via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("advanced-folders")

    def open_organize_files(self):
        """Open Organize Files via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("organize-files")

    def open_batch_rename(self):
        """Open Rename Files via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("rename-files")

    def open_exif_viewer(self):
        """Open EXIF data viewer."""
        self._update_status_bar("EXIF Viewer - Opening...")
        self.logger.info("EXIF Viewer requested")

    def open_metadata_analyzer(self):
        """Open metadata analyzer."""
        self._update_status_bar("Metadata Analyzer - Opening...")
        self.logger.info("Metadata Analyzer requested")

    def open_tag_editor(self):
        """Open tag editor."""
        self._update_status_bar("Tag Editor - Opening...")
        self.logger.info("Tag Editor requested")

    def open_property_inspector(self):
        """Open property inspector."""
        self._update_status_bar("Property Inspector - Opening...")
        self.logger.info("Property Inspector requested")

    def open_connectivity_test(self):
        """Open the Network Connectivity tool via the manifest-backed launcher."""
        return self.launch_tool("network-connectivity")

    def open_bookmark_manager(self):
        """Open bookmark manager."""
        self._update_status_bar("Bookmark Manager - Feature coming soon...")
        self.logger.info("Bookmark Manager requested")

    def open_network_security(self):
        """Open the manifest-backed Network Connectivity tool family."""
        return self.launch_tool("network-connectivity")

    def open_pdf_merger(self):
        """Open PDF merger."""
        self._update_status_bar("PDF Merger - Feature coming soon...")
        self.logger.info("PDF Merger requested")

    def open_pdf_splitter(self):
        """Open PDF splitter."""
        self._update_status_bar("PDF Splitter - Feature coming soon...")
        self.logger.info("PDF Splitter requested")

    def open_pdf_converter(self):
        """Open PDF converter."""
        self._update_status_bar("PDF Converter - Feature coming soon...")
        self.logger.info("PDF Converter requested")

    def open_pdf_security(self):
        """Open PDF security."""
        self._update_status_bar("PDF Security - Feature coming soon...")
        self.logger.info("PDF Security requested")

    def open_pdf_analysis(self):
        """Open PDF analysis."""
        self._update_status_bar("PDF Analysis - Feature coming soon...")
        self.logger.info("PDF Analysis requested")

    def open_pdf_optimizer(self):
        """Open PDF optimizer."""
        self._update_status_bar("PDF Optimizer - Feature coming soon...")
        self.logger.info("PDF Optimizer requested")

    def open_privacy_cleaner(self):
        """Open the manifest-backed Privacy Cleaner tool."""
        return self.launch_tool("privacy-cleaner")

    def open_temp_cleanup(self):
        """Open temporary file cleanup."""
        self._update_status_bar("Temp File Cleanup - Opening...")
        self.logger.info("Temp File Cleanup requested")

    def open_browser_cleanup(self):
        """Open browser history cleaner."""
        self._update_status_bar("Browser Cleanup - Opening...")
        self.logger.info("Browser Cleanup requested")

    def open_privacy_settings(self):
        """Open privacy settings."""
        self._update_status_bar("Privacy Settings - Feature coming soon...")
        self.logger.info("Privacy Settings requested")

    def open_data_scanner(self):
        """Open data scanner."""
        self._update_status_bar("Data Scanner - Opening...")
        self.logger.info("Data Scanner requested")

    def open_privacy_shield(self):
        """Open privacy shield."""
        self._update_status_bar("Privacy Shield - Feature coming soon...")
        self.logger.info("Privacy Shield requested")

    def open_security_scan(self):
        """Open Security Scanner via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("security-scanner")

    def open_security_monitor(self):
        """Open security monitor."""
        self._update_status_bar("Security Monitor - Feature coming soon...")
        self.logger.info("Security Monitor requested")

    def open_security_settings(self):
        """Open security settings."""
        self._update_status_bar("Security Settings - Feature coming soon...")
        self.logger.info("Security Settings requested")

    def open_system_info(self):
        """Open System Information via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("system-information")

    def open_disk_analyzer(self):
        """Open disk usage analyzer."""
        self._update_status_bar("Disk Usage Analyzer - Feature coming soon...")
        self.logger.info("Disk Usage Analyzer requested")

    def open_process_monitor(self):
        """Open system monitor via the registered process-monitor launcher."""
        return self.launch_tool("process-monitor")

    def open_system_cleanup(self):
        """Open System Cleanup via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("system-cleanup")

    def open_file_finder(self):
        """Open File Finder via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("file-finder")

    def open_performance_monitor(self):
        """Open performance monitoring (part of System Diagnostics)."""
        return self.launch_tool("system-diagnostics")

    def open_system_settings(self):
        """Open system settings."""
        self._update_status_bar("System Settings - Feature coming soon...")
        self.logger.info("System Settings requested")

    def open_advanced_catalog(self):
        """Open the Advanced Catalog Generator via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("advanced-catalog")

    def open_system_diagnostics(self):
        """Open System Diagnostics via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("system-diagnostics")

    def open_software_maintenance(self):
        """Open Software Maintenance via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("software-maintenance")

    def open_preference_portability(self):
        """Open Preference Portability via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("preference-portability")

    # Hub Integration Methods (from hub.py)
    def relaunch_tool_window(self, title: str) -> None:
        """Re-launch a named tool window (HUB-5c: called by HubErrorScreen retry button).

        *title* is resolved through the tool manifest first (tool id, display
        name or alias), so every registered tool can be relaunched.  Legacy
        window titles from ``ui_strings`` that are not manifest names are still
        honoured through the table below.
        """
        from src.core.tool_manifest import ToolManifestRegistry

        entry = ToolManifestRegistry.lookup(title)
        if entry is not None:
            self.launch_tool(entry.display_name)
            return

        _launchers = {
            (
                _ui_strings.SystemCleanup.TITLE
                if _UI_STRINGS_AVAILABLE
                    else SYSTEM_CLEANUP_TITLE
            ): self.open_system_cleanup,
            (
                _ui_strings.SynchronizationBackup.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Synchronization & Backup"
            ): self.open_sync_backup,
            (
                _ui_strings.AdvancedFolders.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Advanced Folders"
            ): self.open_advanced_folders,
            # ---- Tier 2 tools ------------------------------------------------
            (
                _ui_strings.Checksum.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Checksum Calculator"
            ): self.open_checksum,
            (
                _ui_strings.DuplicateFinder.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Duplicate Finder"
            ): self.open_duplicate_finder,
            (
                _ui_strings.SizeAnalyzer.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Size Analyzer"
            ): self.open_size_analyzer,
            (
                _ui_strings.EmptyFolders.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Empty Folders Finder"
            ): self.open_empty_folders,
            (
                _ui_strings.FileFinder.TITLE if _UI_STRINGS_AVAILABLE else "File Finder"
            ): self.open_file_finder,
            (
                _ui_strings.Organizer.TITLE
                if _UI_STRINGS_AVAILABLE
                else "File Organizer"
            ): self.open_organize_files,
            (
                _ui_strings.AdvancedCatalog.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Advanced Catalog Generator"
            ): self.open_advanced_catalog,
            (
                _ui_strings.SystemDiagnostics.TITLE
                if _UI_STRINGS_AVAILABLE
                else "System Diagnostics"
            ): self.open_system_diagnostics,
            (
                _ui_strings.ProcessMonitor.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Process Monitor"
            ): self.open_process_monitor,
            (
                _ui_strings.SystemInfo.TITLE
                if _UI_STRINGS_AVAILABLE
                else "System Information"
            ): self.open_system_info,
            (
                _ui_strings.SoftwareMaintenance.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Software Maintenance"
            ): self.open_software_maintenance,
            (
                _ui_strings.NetworkTools.TITLE
                if _UI_STRINGS_AVAILABLE
                else NETWORK_TOOLS_TITLE
            ): self.open_network_security,
            (
                _ui_strings.PreferencePortability.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Preference Portability"
            ): self.open_preference_portability,
            # ---- Tier 3 tools ------------------------------------------------
            (
                _ui_strings.ImageMetadata.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Image Metadata Editor"
            ): self.open_image_metadata,
            (
                _ui_strings.OfficeMetadata.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Office Metadata Tools"
            ): self.open_office_metadata,
            (
                _ui_strings.FileTouch.TITLE if _UI_STRINGS_AVAILABLE else "File Touch"
            ): self.open_file_touch,
            # ---- Tier 4 tools ------------------------------------------------
            (
                _ui_strings.SecureDelete.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Secure Delete"
            ): self.open_secure_delete,
            (
                _ui_strings.Encryption.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Encrypt / Decrypt"
            ): self.open_encrypt_decrypt,
            (
                _ui_strings.SecurityScanner.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Security Scanner"
            ): self.open_security_scan,
            (
                _ui_strings.PasswordGenerator.TITLE
                if _UI_STRINGS_AVAILABLE
                else "Password Generator"
            ): self.open_password_generator,
            (
                _ui_strings.PDFTools.TITLE if _UI_STRINGS_AVAILABLE else PDF_TOOLS
            ): self.open_pdf_tools,
            (
                _ui_strings.Privacy.TITLE if _UI_STRINGS_AVAILABLE else PRIVACY_TOOLS
            ): self.open_privacy_cleaner,
        }
        fn = _launchers.get(title)
        if fn is not None:
            fn()
        else:
            self.logger.warning(
                f"relaunch_tool_window: no launcher registered for '{title}'"
            )
            self._update_status_bar(f"Cannot reopen '{title}': unknown tool")

    def register_tool(self, tool_name: str, tool_instance) -> bool:
        """Register a tool with the hub."""
        try:
            self.registered_tools[tool_name] = tool_instance
            record = self.tool_lifecycle.register(
                tool_name,
                tool_instance,
                actor=self._resolve_audit_actor(),
                session_id=self._resolve_audit_session_id(),
                metadata=self._build_audit_runtime_metadata(),
            )
            self.tool_status[tool_name] = record.as_dict()

            if PYQT5_AVAILABLE and hasattr(self, "tool_registered"):
                self.tool_registered.emit(tool_name, tool_instance)

            self._update_status_bar(f"Tool registered: {tool_name}")
            self.logger.info(f"Tool registered: {tool_name}")
            return True

        except Exception as e:
            self._update_status_bar(f"Failed to register tool {tool_name}: {e!s}")
            self.logger.exception("Failed to register tool %s", tool_name)
            return False

    def unregister_tool(self, tool_name: str) -> bool:
        """Unregister a tool from the hub."""
        try:
            if tool_name in self.registered_tools:
                del self.registered_tools[tool_name]
                self.tool_lifecycle.unregister(
                    tool_name,
                    actor=self._resolve_audit_actor(),
                    session_id=self._resolve_audit_session_id(),
                    metadata=self._build_audit_runtime_metadata(),
                )
                if tool_name in self.tool_status:
                    del self.tool_status[tool_name]

                self._release_tool_resources(tool_name)

                if PYQT5_AVAILABLE and hasattr(self, "tool_unregistered"):
                    self.tool_unregistered.emit(tool_name)

                self._update_status_bar(f"Tool unregistered: {tool_name}")
                self.logger.info(f"Tool unregistered: {tool_name}")
                return True
            return False

        except Exception as e:
            self._update_status_bar(f"Failed to unregister tool {tool_name}: {e!s}")
            self.logger.exception("Failed to unregister tool %s", tool_name)
            return False

    def update_tool_progress(self, tool_name: str, percentage: int, message: str = ""):
        """Update tool progress in hub."""
        if tool_name in self.tool_status:
            record = self.tool_lifecycle.update_progress(
                tool_name,
                percentage,
                message,
                actor=self._resolve_audit_actor(),
                session_id=self._resolve_audit_session_id(),
                metadata=self._build_audit_runtime_metadata(),
            )
            if record is not None:
                self.tool_status[tool_name] = record.as_dict()

            if PYQT5_AVAILABLE and hasattr(self, "tool_progress_updated"):
                self.tool_progress_updated.emit(tool_name, percentage, message)

            if percentage < 100:
                self._update_status_bar(f"{tool_name}: {message} ({percentage}%)")
            else:
                self._update_status_bar(f"{tool_name}: Completed")

    def update_tool_status(self, tool_name: str, status: str):
        """Update the shared lifecycle record and notify hub subscribers."""
        record = self.tool_lifecycle.update_status(
            tool_name, status,
            actor=self._resolve_audit_actor(),
            session_id=self._resolve_audit_session_id(),
            metadata=self._build_audit_runtime_metadata(),
        )
        if record is None:
            return
        self.tool_status[tool_name] = record.as_dict()
        if PYQT5_AVAILABLE:
            self.tool_status_changed.emit(tool_name, status)
        self._update_status_bar(f"{tool_name}: {status}")

    def _release_tool_resources(self, tool_name: str):
        """Release all resources allocated to a tool."""
        for resource_info in self.resource_manager.values():
            if resource_info.get("allocated_to") == tool_name:
                resource_info["available"] = True
                resource_info["allocated_to"] = None
                resource_info.pop("allocated_at", None)

    def _update_status_bar(self, message: str):
        """Update the status bar with a message."""
        if PYQT5_AVAILABLE and hasattr(self, "status_bar"):
            self.status_bar.showMessage(message, 5000)

    # Signal Handlers (from hub.py)
    def _on_tool_registered(self, tool_name: str, tool_instance):
        """Handle tool registration event."""
        return

    def _on_tool_unregistered(self, tool_name: str):
        """Handle tool unregistration event."""
        return

    def _on_tool_progress_updated(self, tool_name: str, percentage: int, message: str):
        """Handle tool progress update event."""
        return

    def _on_tool_status_changed(self, tool_name: str, status: str):
        """Handle tool status change event."""
        return

    def _on_hub_event_broadcast(self, sender: str, event_type: str, data: dict[str, Any]):
        """Handle hub event broadcast."""
        return

    # Menu Callback Implementations
    def new_project(self):
        """Create a new project."""
        self._update_status_bar("New Project - Feature coming soon...")
        self.logger.info("New Project requested")

    def open_file(self):
        """Open a file."""
        self._update_status_bar("Open File - Feature coming soon...")
        self.logger.info("Open File requested")

    def save_file(self):
        """Save current work."""
        self._update_status_bar("Save File - Feature coming soon...")
        self.logger.info("Save File requested")

    def save_as_file(self):
        """Save with new name."""
        self._update_status_bar("Save As - Feature coming soon...")
        self.logger.info("Save As requested")

    def export_data(self):
        """Export data."""
        self._update_status_bar("Export Data - Feature coming soon...")
        self.logger.info("Export Data requested")

    def import_data(self):
        """Import data."""
        self._update_status_bar("Import Data - Feature coming soon...")
        self.logger.info("Import Data requested")

    def launch_tool(self, tool_name: str, *args, **kwargs):
        """Launch the matrix entry point and retain its window for reopening."""
        from src.gui.tool_catalogue import launch_registered_tool, notify_tool_unavailable
        try:
            launched = launch_registered_tool(self, tool_name)
        except Exception:
            self.logger.exception("Tool launch failed: %s", tool_name)
            launched = False
        if not launched:
            notify_tool_unavailable(self, tool_name)
        return launched

    def get_available_tools(self):
        """Return exactly the governed built-in inventory."""
        from src.core.tool_manifest import ToolManifestRegistry
        return sorted(entry.display_name for entry in ToolManifestRegistry.builtins())

    def print_document(self):
        """Print current document."""
        self._update_status_bar("Print Document - Feature coming soon...")
        self.logger.info("Print Document requested")

    def show_preferences(self):
        """Display the sharing preferences dialog for the current session."""

        if not PYQT5_AVAILABLE:
            self.logger.info("Preferences view unavailable without PyQt5")
            return

        if not self._session_context:
            self._update_status_bar("Sign in to manage preferences")
            QMessageBox.information(
                self,
                "Preferences",
                "You must sign in before editing preferences.",
            )
            return

        database_path = self._get_identity_database_path()
        if not database_path:
            message = "Identity database is not configured; cannot open preferences."
            self._update_status_bar(message)
            QMessageBox.warning(self, "Preferences", message)
            return

        try:
            from src.preferences import PreferencesViewDialog

            dialog = PreferencesViewDialog(
                database_path=database_path,
                session=self._session_context,
                parent=self,
            )
        except Exception as exc:
            self.logger.warning("Unable to open preferences dialog: %s", exc, exc_info=True)
            QMessageBox.warning(
                self,
                "Preferences",
                f"Preferences dialog unavailable: {exc}",
            )
            return

        self.logger.info("Opening preferences dialog for %s", self._last_username)
        dialog.exec_()
        self._update_status_bar("Preferences dialog closed")

    def show_performance(self, *_, **__):
        """Stub handler for the Performance menu item."""

        self.logger.info("Performance view requested (stub)")
        if not PYQT5_AVAILABLE:
            self._update_status_bar("Performance view unavailable without PyQt5")
            return

        try:
            from PyQt5.QtWidgets import QMessageBox

            QMessageBox.information(
                self,
                "Performance",
                "Performance view is not yet implemented.",
            )
        except Exception as exc:
            self.logger.debug(
                "Unable to show performance stub dialog: %s", exc, exc_info=True
            )

    def undo(self):
        """Undo last action."""
        self._update_status_bar("Undo - Feature coming soon...")
        self.logger.info("Undo requested")

    def redo(self):
        """Redo last action."""
        self._update_status_bar("Redo - Feature coming soon...")
        self.logger.info("Redo requested")

    def cut(self):
        """Cut to clipboard."""
        self._update_status_bar("Cut - Feature coming soon...")
        self.logger.info("Cut requested")

    def copy(self):
        """Copy to clipboard."""
        self._update_status_bar("Copy - Feature coming soon...")
        self.logger.info("Copy requested")

    def paste(self):
        """Paste from clipboard."""
        self._update_status_bar("Paste - Feature coming soon...")
        self.logger.info("Paste requested")

    def select_all(self):
        """Select all items."""
        self._update_status_bar("Select All - Feature coming soon...")
        self.logger.info("Select All requested")

    def find(self):  # type: ignore[override]  # legacy menu callback shadows static QWidget.find
        """Find text or items."""
        self._update_status_bar("Find - Feature coming soon...")
        self.logger.info("Find requested")

    def replace(self):
        """Find and replace."""
        self._update_status_bar("Replace - Feature coming soon...")
        self.logger.info("Replace requested")

    def zoom_in(self):
        """Increase zoom level."""
        self._update_status_bar("Zoom In - Feature coming soon...")
        self.logger.info("Zoom In requested")

    def zoom_out(self):
        """Decrease zoom level."""
        self._update_status_bar("Zoom Out - Feature coming soon...")
        self.logger.info("Zoom Out requested")

    def zoom_reset(self):
        """Reset zoom to default."""
        self._update_status_bar("Zoom Reset - Feature coming soon...")
        self.logger.info("Zoom Reset requested")

    def refresh(self):
        """Refresh current view."""
        if hasattr(self, "load_recent_logs"):
            self.load_recent_logs()
        self._update_status_bar("View refreshed")
        self.logger.info("Refresh requested")

    def show_options(self):
        """Show tool options."""
        self._update_status_bar("Options - Feature coming soon...")
        self.logger.info("Options requested")

    def show_documentation(self):
        """Show documentation."""
        self._update_status_bar("Documentation - Feature coming soon...")
        self.logger.info("Documentation requested")

    def show_shortcuts(self):
        """Show keyboard shortcuts."""
        self._update_status_bar("Shortcuts - Feature coming soon...")
        self.logger.info("Shortcuts requested")

    def show_about(self):
        """Show about dialog."""
        self._update_status_bar("coreinator Hub - File Processing and Utility Tools")
        self.logger.info("About dialog requested")

    # Tab Creation Methods
    def _create_main_tab(self, tab_widget):
        """Create the main control tab."""
        main_tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(main_tab)

        # Welcome section
        welcome_label = QtWidgets.QLabel("<h2>Welcome to coreinator Hub</h2>")
        welcome_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(welcome_label)

        # Description
        desc_label = QtWidgets.QLabel(
            "<p>coreinator Hub is your comprehensive file processing and utility toolkit. "
            "Use the tabs above to access various tools and utilities.</p>"
        )
        desc_label.setWordWrap(True)
        desc_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(desc_label)

        # Quick action buttons
        quick_actions_group = QtWidgets.QGroupBox("Quick Actions")
        quick_layout = QtWidgets.QGridLayout(quick_actions_group)

        # File operations
        file_catalog_btn = QtWidgets.QPushButton("📁 File Catalog")
        file_catalog_btn.setMinimumHeight(40)
        file_catalog_btn.clicked.connect(self.open_file_catalog)
        quick_layout.addWidget(file_catalog_btn, 0, 0)

        # Network tools
        network_btn = QtWidgets.QPushButton("🌐 Network Tools")
        network_btn.setMinimumHeight(40)
        network_btn.clicked.connect(self.open_network_tools)
        quick_layout.addWidget(network_btn, 0, 1)

        # Security tools
        security_btn = QtWidgets.QPushButton("🔒 Security Tools")
        security_btn.setMinimumHeight(40)
        security_btn.clicked.connect(self.open_security_tools)
        quick_layout.addWidget(security_btn, 1, 0)

        # System tools
        system_btn = QtWidgets.QPushButton("⚙️ System Tools")
        system_btn.setMinimumHeight(40)
        system_btn.clicked.connect(self.open_system_tools)
        quick_layout.addWidget(system_btn, 1, 1)

        layout.addWidget(quick_actions_group)
        layout.addStretch()

        return main_tab

    def _create_file_operations_tab(self, tab_widget):
        """Create the file operations tab."""
        file_tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(file_tab)

        # File operations group
        file_ops_group = QtWidgets.QGroupBox(FILE_OPERATIONS_TITLE)
        file_ops_layout = QtWidgets.QGridLayout(file_ops_group)

        # File touch tool
        touch_btn = QtWidgets.QPushButton("📝 File Touch")
        touch_btn.setToolTip("Create or update file timestamps")
        touch_btn.clicked.connect(self.open_file_touch)
        file_ops_layout.addWidget(touch_btn, 0, 0)

        # File splitter
        splitter_btn = QtWidgets.QPushButton("✂️ File Splitter")
        splitter_btn.setToolTip("Split large files into smaller chunks")
        splitter_btn.clicked.connect(self.open_file_splitter)
        file_ops_layout.addWidget(splitter_btn, 0, 1)

        # Secure delete
        secure_delete_btn = QtWidgets.QPushButton("🗑️ Secure Delete")
        secure_delete_btn.setToolTip("Securely delete files")
        secure_delete_btn.clicked.connect(self.open_secure_delete)
        file_ops_layout.addWidget(secure_delete_btn, 0, 2)

        # Compression tools
        compress_btn = QtWidgets.QPushButton("📦 Compression")
        compress_btn.setToolTip("Compress and decompress files")
        compress_btn.clicked.connect(self.open_compression_tools)
        file_ops_layout.addWidget(compress_btn, 1, 0)

        # File catalog
        catalog_btn = QtWidgets.QPushButton("📋 File Catalog")
        catalog_btn.setToolTip("Generate detailed file catalogs")
        catalog_btn.clicked.connect(self.open_file_catalog)
        file_ops_layout.addWidget(catalog_btn, 1, 1)

        # Duplicate finder
        duplicate_btn = QtWidgets.QPushButton("🔍 Duplicate Finder")
        duplicate_btn.setToolTip("Find and manage duplicate files")
        duplicate_btn.clicked.connect(self.open_duplicate_finder)
        file_ops_layout.addWidget(duplicate_btn, 1, 2)

        layout.addWidget(file_ops_group)

        # Metadata tools group
        metadata_group = QtWidgets.QGroupBox("Metadata Tools")
        metadata_layout = QtWidgets.QGridLayout(metadata_group)

        # Image metadata
        image_meta_btn = QtWidgets.QPushButton("🖼️ Image Metadata")
        image_meta_btn.setToolTip("Edit image metadata and EXIF data")
        image_meta_btn.clicked.connect(self.open_image_metadata)
        metadata_layout.addWidget(image_meta_btn, 0, 0)

        # Office metadata
        office_meta_btn = QtWidgets.QPushButton("📄 Office Metadata")
        office_meta_btn.setToolTip("Edit office document metadata")
        office_meta_btn.clicked.connect(self.open_office_metadata)
        metadata_layout.addWidget(office_meta_btn, 0, 1)

        # PDF tools
        pdf_btn = QtWidgets.QPushButton("📑 PDF Tools")
        pdf_btn.setToolTip("PDF processing and metadata tools")
        pdf_btn.clicked.connect(self.open_pdf_tools)
        metadata_layout.addWidget(pdf_btn, 0, 2)

        layout.addWidget(metadata_group)
        layout.addStretch()

    def _create_network_tools_tab(self, tab_widget):
        """Create the network tools tab."""
        network_tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(network_tab)

        # Network operations group
        network_group = QtWidgets.QGroupBox("Network Operations")
        network_layout = QtWidgets.QGridLayout(network_group)

        # Network transfer
        transfer_btn = QtWidgets.QPushButton("🚀 Network Transfer")
        transfer_btn.setToolTip("Transfer files over network")
        transfer_btn.clicked.connect(self.open_network_transfer)
        network_layout.addWidget(transfer_btn, 0, 0)

        # Network scan
        scan_btn = QtWidgets.QPushButton("🔍 Network Scan")
        scan_btn.setToolTip("Scan network for devices and services")
        scan_btn.clicked.connect(self.open_network_scan)
        network_layout.addWidget(scan_btn, 0, 1)

        # Port scanner
        port_btn = QtWidgets.QPushButton("🔌 Port Scanner")
        port_btn.setToolTip("Scan for open ports on network hosts")
        port_btn.clicked.connect(self.open_port_scanner)
        network_layout.addWidget(port_btn, 0, 2)

        # Network monitor
        monitor_btn = QtWidgets.QPushButton("📊 Network Monitor")
        monitor_btn.setToolTip("Monitor network traffic and connections")
        monitor_btn.clicked.connect(self.open_network_monitor)
        network_layout.addWidget(monitor_btn, 1, 0)

        # Bandwidth test
        bandwidth_btn = QtWidgets.QPushButton("📈 Bandwidth Test")
        bandwidth_btn.setToolTip("Test network bandwidth and latency")
        bandwidth_btn.clicked.connect(self.open_bandwidth_test)
        network_layout.addWidget(bandwidth_btn, 1, 1)

        # Wake on LAN
        wol_btn = QtWidgets.QPushButton("⚡ Wake on LAN")
        wol_btn.setToolTip("Wake up network devices remotely")
        wol_btn.clicked.connect(self.open_wake_on_lan)
        network_layout.addWidget(wol_btn, 1, 2)

        layout.addWidget(network_group)
        layout.addStretch()

        return network_tab

    def _create_security_tools_tab(self, tab_widget):
        """Create the security tools tab."""
        security_tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(security_tab)

        # Encryption group
        encryption_group = QtWidgets.QGroupBox("Encryption & Security")
        encryption_layout = QtWidgets.QGridLayout(encryption_group)

        # Encrypt/Decrypt
        encrypt_btn = QtWidgets.QPushButton("🔐 Encrypt/Decrypt")
        encrypt_btn.setToolTip("Encrypt and decrypt files")
        encrypt_btn.clicked.connect(self.open_encrypt_decrypt)
        encryption_layout.addWidget(encrypt_btn, 0, 0)

        # Hash calculator
        hash_btn = QtWidgets.QPushButton("🔢 Hash Calculator")
        hash_btn.setToolTip("Calculate file hashes and checksums")
        hash_btn.clicked.connect(self.open_hash_calculator)
        encryption_layout.addWidget(hash_btn, 0, 1)

        # Password generator
        password_btn = QtWidgets.QPushButton("🎲 Password Generator")
        password_btn.setToolTip("Generate secure passwords")
        password_btn.clicked.connect(self.open_password_generator)
        encryption_layout.addWidget(password_btn, 0, 2)

        # Security preferences
        security_prefs_btn = QtWidgets.QPushButton("⚙️ Security Preferences")
        security_prefs_btn.setToolTip("Configure security settings")
        security_prefs_btn.clicked.connect(self.open_security_preferences)
        encryption_layout.addWidget(security_prefs_btn, 1, 0)

        # Key manager
        key_mgr_btn = QtWidgets.QPushButton("🔑 Key Manager")
        key_mgr_btn.setToolTip("Manage encryption keys")
        key_mgr_btn.clicked.connect(self.open_key_manager)
        encryption_layout.addWidget(key_mgr_btn, 1, 1)

        # Secure notes
        notes_btn = QtWidgets.QPushButton("📝 Secure Notes")
        notes_btn.setToolTip("Create and manage encrypted notes")
        notes_btn.clicked.connect(self.open_secure_notes)
        encryption_layout.addWidget(notes_btn, 1, 2)

        layout.addWidget(encryption_group)
        layout.addStretch()

        return security_tab

    def _create_system_tools_tab(self, tab_widget):
        """Create the system tools tab."""
        system_tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(system_tab)

        # System utilities group
        system_group = QtWidgets.QGroupBox("System Utilities")
        system_layout = QtWidgets.QGridLayout(system_group)

        # Clipboard manager
        clipboard_btn = QtWidgets.QPushButton("📋 Clipboard Manager")
        clipboard_btn.setToolTip("Enhanced clipboard management")
        clipboard_btn.clicked.connect(self.open_clipboard_manager)
        system_layout.addWidget(clipboard_btn, 0, 0)

        # System monitor
        monitor_btn = QtWidgets.QPushButton("📊 System Monitor")
        monitor_btn.setToolTip("Monitor system performance")
        monitor_btn.clicked.connect(self.open_system_monitor)
        system_layout.addWidget(monitor_btn, 0, 1)

        # Registry tools
        registry_btn = QtWidgets.QPushButton("🗂️ Registry Tools")
        registry_btn.setToolTip("Windows registry utilities")
        registry_btn.clicked.connect(self.open_registry_tools)
        system_layout.addWidget(registry_btn, 0, 2)

        # Disk tools
        disk_btn = QtWidgets.QPushButton("💾 Disk Tools")
        disk_btn.setToolTip("Disk analysis and cleanup tools")
        disk_btn.clicked.connect(self.open_disk_tools)
        system_layout.addWidget(disk_btn, 1, 0)

        # Process manager
        process_btn = QtWidgets.QPushButton("⚙️ Process Manager")
        process_btn.setToolTip("Advanced process management")
        process_btn.clicked.connect(self.open_process_manager)
        system_layout.addWidget(process_btn, 1, 1)

        # Service manager
        service_btn = QtWidgets.QPushButton("🔧 Service Manager")
        service_btn.setToolTip("Manage Windows services")
        service_btn.clicked.connect(self.open_service_manager)
        system_layout.addWidget(service_btn, 1, 2)

        layout.addWidget(system_group)
        layout.addStretch()

    def _create_logs_tab(self, tab_widget):
        """Create the logs and status tab."""
        logs_tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(logs_tab)

        # Controls
        controls_group = QtWidgets.QGroupBox("Log Controls")
        controls_layout = QtWidgets.QHBoxLayout(controls_group)

        refresh_btn = QtWidgets.QPushButton("🔄 Refresh Logs")
        refresh_btn.clicked.connect(self.load_recent_logs)
        controls_layout.addWidget(refresh_btn)

        clear_btn = QtWidgets.QPushButton("🗑️ Clear Logs")
        clear_btn.clicked.connect(self.clear_log_display)
        controls_layout.addWidget(clear_btn)

        save_btn = QtWidgets.QPushButton("💾 Save Logs")
        save_btn.clicked.connect(self.export_logs)
        controls_layout.addWidget(save_btn)

        controls_layout.addStretch()
        layout.addWidget(controls_group)

        # Log display
        self.log_display = QtWidgets.QTextEdit()
        self.log_display.setReadOnly(True)
        self.log_display.setFont(Typography.monospace())
        layout.addWidget(self.log_display)

        return logs_tab

    # Tool Opening Methods
    def open_file_catalog(self):
        """Open Catalog Files via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("catalog-files")

    def open_file_touch(self):
        """Open File Touch via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("file-touch")

    def open_file_splitter(self):
        """Open Split/Join Files via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("split-join-files")

    def open_secure_delete(self):
        """Open Secure Delete via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("secure-delete")

    def open_compression_tools(self):
        """Open Compress/Decompress via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("compress-decompress")

    def open_duplicate_finder(self):
        """Open Duplicate Finder via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("duplicate-finder")

    def open_image_metadata(self):
        """Open Edit Image Metadata via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("edit-image-metadata")

    def open_office_metadata(self):
        """Open office metadata editor via the manifest-backed launcher."""
        return self.launch_tool("office-metadata-editor")

    def open_pdf_tools(self):
        """Open PDF Utilities via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("pdf-utilities")

    def open_network_transfer(self):
        """Open Network Transfer via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("network-transfer")

    def open_network_scan(self):
        """Open Network Scanner via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("network-scanner")

    def open_network_tools(self):
        """Open general network tools."""
        self.tab_widget.setCurrentIndex(2)  # Switch to network tools tab
        self._update_status_bar("Switched to Network Tools tab")
        self.logger.info("Switched to Network Tools tab")

    def open_security_tools(self):
        """Open general security tools."""
        self.tab_widget.setCurrentIndex(3)  # Switch to security tools tab
        self._update_status_bar("Switched to Security Tools tab")
        self.logger.info("Switched to Security Tools tab")

    def open_system_tools(self):
        """Open general system tools."""
        self.tab_widget.setCurrentIndex(4)  # Switch to system tools tab
        self._update_status_bar("Switched to System Tools tab")

    def _report_tool_open_error(self, tool_name: str, exc: Exception) -> None:
        """Surface a tool-open failure in the status bar (callers log the traceback)."""
        self._update_status_bar(f"Error opening {tool_name}: {exc!s}")

    # Additional tool opening methods for completeness
    def open_port_scanner(self):
        """Port scanning is provided by Network Scanner (legacy hub entry point)."""
        return self.launch_tool("network-scanner")

    def open_network_monitor(self):
        """Network monitoring is provided by Network Connectivity (legacy hub entry point)."""
        return self.launch_tool("network-connectivity")

    def open_bandwidth_test(self):
        """Bandwidth monitoring is provided by Network Connectivity (legacy hub entry point)."""
        return self.launch_tool("network-connectivity")

    def open_wake_on_lan(self):
        """Open Wake-on-LAN (not implemented yet)."""
        self._update_status_bar("Wake-on-LAN - Feature coming soon...")
        self.logger.info("Wake-on-LAN requested")

    def open_encrypt_decrypt(self):
        """Open Encrypt/Decrypt via the manifest launcher (legacy hub entry point)."""
        return self.launch_tool("encrypt-decrypt")

    def open_hash_calculator(self):
        """Hash calculation is provided by File Checksum (legacy hub entry point)."""
        return self.launch_tool("file-checksum")

    def open_password_generator(self):
        """Open password generator via the manifest-backed launcher."""
        return self.launch_tool("password-generator")

    def open_security_preferences(self):
        """Open security preferences via the manifest-backed launcher."""
        return self.launch_tool("security-preferences")

    def open_key_manager(self):
        """Open Key Manager (not implemented yet)."""
        self._update_status_bar("Key Manager - Feature coming soon...")
        self.logger.info("Key Manager requested")

    def open_secure_notes(self):
        """Open Secure Notes (not implemented yet)."""
        self._update_status_bar("Secure Notes - Feature coming soon...")
        self.logger.info("Secure Notes requested")

    def open_clipboard_manager(self):
        """Clipboard management is provided by Enhanced Clipboard (legacy hub entry point)."""
        return self.launch_tool("enhanced-clipboard")

    def open_system_monitor(self):
        """Open system monitor via the registered process-monitor launcher."""
        return self.launch_tool("process-monitor")

    def open_registry_tools(self):
        """Open Registry Tools (not implemented yet)."""
        self._update_status_bar("Registry Tools - Feature coming soon...")
        self.logger.info("Registry Tools requested")

    def open_disk_tools(self):
        """Disk health tools are provided by System Diagnostics (legacy hub entry point)."""
        return self.launch_tool("system-diagnostics")

    def open_process_manager(self):
        """Process management is provided by Process Monitor (legacy hub entry point)."""
        return self.launch_tool("process-monitor")

    def open_service_manager(self):
        """Open Service Manager (not implemented yet)."""
        self._update_status_bar("Service Manager - Feature coming soon...")
        self.logger.info("Service Manager requested")

    def closeEvent(self, event):
        """Ensure validator notifier is released before closing."""
        self._stop_idle_watchdog_timer()
        self._teardown_validator_notifications()
        if PYQT5_AVAILABLE:
            super().closeEvent(event)
        elif event is not None:
            try:
                event.accept()
            except Exception:
                logger.debug("Fallback close event could not be accepted", exc_info=True)

    # T036 — Appearance tab (FR-025)
    def _create_appearance_tab(self) -> None:
        """Create the UAP Appearance tab in the hub (FR-025)."""
        from PyQt5.QtWidgets import QLabel, QVBoxLayout, QWidget

        try:
            from PyQt5.QtWidgets import QFrame, QScrollArea

            from src.gui.widgets.uap_appearance_widget import (
                UAPAppearanceWidget,
            )

            # Scroll instead of squeezing the groups together at 800x600.
            tab = QScrollArea()
            tab.setWidgetResizable(True)
            tab.setFrameShape(QFrame.NoFrame)
            tab.setWidget(UAPAppearanceWidget())
            self.tab_widget.addTab(tab, "Appearance")
        except Exception:
            self.logger.exception("Failed to create Appearance tab")
            tab = QWidget()
            layout = QVBoxLayout(tab)
            layout.addWidget(QLabel("Appearance settings unavailable."))
            self.tab_widget.addTab(tab, "Appearance")


def main():
    """Main function to run the coreinator Hub."""

    # Create QApplication if it doesn't exist
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication(sys.argv)

    from src.core.error_handler import install_exception_hook

    install_exception_hook()

    # Create and show the hub
    hub = RFUHub()
    hub.show()

    # Start the event loop if this is the main application
    if __name__ == "__main__":
        sys.exit(app.exec_())


if __name__ == "__main__":
    main()
