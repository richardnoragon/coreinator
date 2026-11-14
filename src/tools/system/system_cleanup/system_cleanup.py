#!/usr/bin/env python3
"""
System Cleanup GUI for coreinator

This module provides a comprehensive system cleanup interface that integrates
with the existing diagnostics framework while providing
cleanup-specific functionality.
"""
from src.rfu.localization import localized_widget as _ui_widget, bind_literal as _ui_bind
from src.gui.scroll_layout import make_central_widget_scrollable

import logging
import sys
from typing import Any

try:
    from PyQt5.QtCore import pyqtSignal
    from PyQt5.QtGui import QFont
    from PyQt5.QtWidgets import (
        QApplication,
        QGroupBox,
        QLabel,
        QMainWindow,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )

    from src.gui.components.buttons import PrimaryButton, SecondaryButton

    from src.gui.themes import token

    PYQT5_AVAILABLE = True
except ImportError:
    PYQT5_AVAILABLE = False
    print("PyQt5 not available. System Cleanup GUI will not be functional.")

Modal: Any = None
ConfirmationModal: Any = None
try:
    from PyQt5.QtWidgets import QDialog

    from src.gui.components.modal import (
        ConfirmationModal as _ConfirmationModal,
        Modal as _Modal,
    )

    Modal = _Modal
    ConfirmationModal = _ConfirmationModal
except ImportError:
    QDialog = None  # type: ignore[misc,assignment]

# Import the comprehensive SystemDiagnosticsGUI as base class
_SystemDiagnosticsGUI: Any
try:
    from src.tools.system.diagnostics_monitoring.system_diagnostics_gui import (  # noqa: E501
        SystemDiagnosticsGUI as _SystemDiagnosticsGUI,
    )

    DIAGNOSTICS_GUI_AVAILABLE = True
except ImportError:
    DIAGNOSTICS_GUI_AVAILABLE = False
    if PYQT5_AVAILABLE:
        _SystemDiagnosticsGUI = QMainWindow
    else:
        _SystemDiagnosticsGUI = object

SystemDiagnosticsGUI: Any = _SystemDiagnosticsGUI

# Import cleanup tools
_TempFilesCleaner: Any = None
_CleanupOperationResult: Any = None
_SafetyManager: Any = None
_WindowsUtils: Any = None
try:
    from src.tools.system.system_cleanup.core.cleanup_base import (
        CleanupOperationResult as _CleanupOperationResult,
    )
    from src.tools.system.system_cleanup.core.safety_manager import (
        SafetyManager as _SafetyManager,
    )
    from src.tools.system.system_cleanup.core.windows_utils import (
        WindowsUtils as _WindowsUtils,
    )
    from src.tools.system.system_cleanup.tools.temp_cleaner import (
        TempFilesCleaner as _TempFilesCleaner,
    )

    CLEANUP_TOOLS_AVAILABLE = True
except ImportError:
    CLEANUP_TOOLS_AVAILABLE = False

TempFilesCleaner: Any = _TempFilesCleaner
CleanupOperationResult: Any = _CleanupOperationResult
SafetyManager: Any = _SafetyManager
WindowsUtils: Any = _WindowsUtils


class SystemCleanupGUI(SystemDiagnosticsGUI):
    """System Cleanup GUI that extends SystemDiagnosticsGUI with cleanup
    functionality.

    This class provides a specialized interface for system cleanup operations,
    including temporary file removal, cache clearing, and other system
    optimization tasks.
    """

    # Cleanup-specific signals
    cleanup_started = pyqtSignal(str) if PYQT5_AVAILABLE else None
    cleanup_completed = pyqtSignal(str, object) if PYQT5_AVAILABLE else None

    def __init__(self, hub_instance=None, parent=None):
        """Initialize the System Cleanup GUI.

        Args:
            hub_instance: Optional hub instance for integration
            parent: Parent widget
        """
        if not PYQT5_AVAILABLE:
            raise ImportError("PyQt5 is required for the System Cleanup GUI")

        # Initialize the base class - SystemDiagnosticsGUI handles QMainWindow properly  # noqa: E501
        super().__init__(hub_instance, parent)

        # Setup logging
        self.logger = logging.getLogger("RFU.SystemCleanup")

        # Cleanup-specific components
        self.cleanup_tools = {}
        self.safety_manager = None

        # Initialize cleanup tools
        self.init_cleanup_tools()

        # Customize the interface for cleanup
        self.customize_for_cleanup()
        make_central_widget_scrollable(self)

    def init_cleanup_tools(self):
        """Initialize available cleanup tools."""
        try:
            if CLEANUP_TOOLS_AVAILABLE:
                # Initialize safety manager
                if SafetyManager is not None:
                    self.safety_manager = SafetyManager()

                # Initialize cleanup tools
                if TempFilesCleaner is not None:
                    self.cleanup_tools["temp_files"] = TempFilesCleaner()

                self.logger.info(f"Initialized {len(self.cleanup_tools)} cleanup tools")
            else:
                self.logger.warning("Cleanup tools not available")

        except Exception as e:
            self.logger.error(f"Error initializing cleanup tools: {e}")

    def customize_for_cleanup(self):
        """Customize the interface for cleanup operations."""
        try:
            # Update window title
            _ui_bind(self, 'setWindowTitle', 'Legacy.sdd6c5b5c5c1e05e3')

            # If we have the comprehensive GUI, customize it
            if hasattr(self, "tab_widget") and self.tab_widget:
                self.add_cleanup_tab()

        except Exception as e:
            self.logger.error(f"Error customizing cleanup interface: {e}")

    def add_cleanup_tab(self):
        """Add a cleanup tab to the existing interface."""
        try:
            cleanup_widget = QWidget()
            layout = QVBoxLayout(cleanup_widget)

            # Header
            header_label = _ui_widget(QLabel, 'Legacy.se92d14ef27a3bbe0', 'setText')
            from src.rfu import font_tokens
            font_tokens.bind(header_label, "font.toolHeader")
            layout.addWidget(header_label)

            # Quick cleanup section
            quick_group = _ui_widget(QGroupBox, 'Legacy.s270063748263af39', 'setTitle')
            quick_layout = QVBoxLayout(quick_group)

            # Temporary files cleanup
            if "temp_files" in self.cleanup_tools:
                temp_button = _ui_widget(PrimaryButton, 'Legacy.s5a6234a76dfd6394', 'setText')
                _ui_bind(temp_button, 'setAccessibleName', 'Legacy.s5a6234a76dfd6394')
                temp_button.clicked.connect(self.run_temp_cleanup)
                quick_layout.addWidget(temp_button)

            # Placeholder for other tools
            placeholder_label = _ui_widget(QLabel, 'Legacy.s3bdbe35c2e739de6', 'setText')
            placeholder_label.setStyleSheet(
                f"color: {token('text_muted')}; font-style: italic; margin: 10px;"  # noqa: E501
            )
            quick_layout.addWidget(placeholder_label)

            layout.addWidget(quick_group)

            # Results area
            results_group = _ui_widget(QGroupBox, 'Legacy.se7de6de11d526250', 'setTitle')
            results_layout = QVBoxLayout(results_group)

            self.results_text = QTextEdit()
            self.results_text.setReadOnly(True)
            self.results_text.setMaximumHeight(200)
            self.results_text.setPlainText("No cleanup operations performed yet.")
            _ui_bind(self.results_text, 'setAccessibleName', 'Legacy.s5452678eaa131365')
            results_layout.addWidget(self.results_text)

            layout.addWidget(results_group)
            layout.addStretch()

            # Add the cleanup tab
            self.tab_widget.addTab(cleanup_widget, "System Cleanup")

        except Exception as e:
            self.logger.error(f"Error adding cleanup tab: {e}")

    def run_temp_cleanup(self):
        """Run temporary files cleanup."""
        try:
            if "temp_files" not in self.cleanup_tools:
                Modal(
                    "Tool Not Available",
                    "Temporary files cleanup tool is not available.",
                    ["OK"],
                    self,
                ).exec_()
                return

            # Confirm operation
            if (
                ConfirmationModal(
                    "Confirm Cleanup",
                    "Are you sure you want to clean temporary files?\n\n"
                    "This operation will delete temporary files from system directories.",  # noqa: E501
                    confirm_text="Yes",
                    cancel_text="Cancel",
                    parent=self,
                ).exec_()
                != QDialog.Accepted
            ):
                return

            # Update results
            self.results_text.setPlainText("Starting temporary files cleanup...")

            # Get the temp cleaner tool
            temp_tool = self.cleanup_tools["temp_files"]

            # Run cleanup with default parameters
            params = {
                "max_age_days": 0,  # Delete all temp files
                "min_size_bytes": 0,  # All sizes
                "include_system_temp": True,
                "create_backup": False,  # No backup for temp files
                "secure_delete": False,  # Fast deletion
            }

            # Execute the cleanup
            result = temp_tool.execute_operation(**params)

            # Display results
            if result.success:
                results_text = "Temporary files cleanup completed successfully!\n\n"
                results_text += f"Files deleted: {result.items_processed}\n"
                results_text += (
                    f"Space freed: {self._format_size(result.space_freed)}\n"
                )
                results_text += f"Message: {result.message}"

                if result.errors:
                    results_text += "\n\nWarnings/Errors:\n"
                    for error in result.errors:
                        results_text += f"• {error}\n"
            else:
                results_text = f"Temporary files cleanup failed:\n{result.message}\n\n"
                if result.errors:
                    results_text += "Errors:\n"
                    for error in result.errors:
                        results_text += f"• {error}\n"

            self.results_text.setPlainText(results_text)

            # Show completion message
            Modal(
                "Cleanup Complete",
                f"Temporary files cleanup completed.\n\n"
                f"Files deleted: {result.items_processed}\n"
                f"Space freed: {self._format_size(result.space_freed)}",
                ["OK"],
                self,
            ).exec_()

        except Exception as e:
            self.logger.error(f"Error running temp cleanup: {e}")
            Modal(
                "Cleanup Error",
                f"An error occurred during cleanup:\n{str(e)}",
                ["OK"],
                self,
            ).exec_()

    def _format_size(self, size_bytes: int) -> str:
        """Format size in bytes to human-readable format."""
        size_value = float(size_bytes)
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if size_value < 1024.0:
                return f"{size_value:.1f} {unit}"
            size_value /= 1024.0
        return f"{size_value:.1f} PB"


def main():
    """Main function for standalone execution."""
    try:
        if not PYQT5_AVAILABLE:
            print("PyQt5 is required to run the System Cleanup GUI.")
            print("Please install PyQt5: pip install PyQt5")
            return

        app = QApplication(sys.argv)

        # Create and show the GUI
        window = SystemCleanupGUI()
        window.show()
        sys.exit(app.exec_())

    except Exception as e:
        print(f"Error running System Cleanup GUI: {e}")


if __name__ == "__main__":
    main()
