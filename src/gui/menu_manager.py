"""
Menu Manager for coreinator

This module provides comprehensive menu bar functionality for all GUI windows,
including standardized File, Edit, View, Tools, and Help menus with proper
keyboard shortcuts and platform-specific design guidelines.
"""

import logging
import os
import webbrowser
from collections.abc import Callable

from PyQt5.QtCore import QSettings, Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QAction,
    QActionGroup,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMenuBar,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from src.gui.themes import Colors, ThemeManager, Typography, token
from src.rfu.localization import bind_text, tr


class _MenuCallback:
    """Carry command metadata without mutating a function object."""

    def __init__(self, command_name: str, invoke: Callable):
        self.command_name = command_name
        self.invoke = invoke

    def __call__(self) -> None:
        self.invoke()


class MenuManager:
    """Centralized menu management for all application windows."""

    def __init__(self, parent_window: QMainWindow):
        """Initialize the menu manager for a specific window."""
        self.parent_window = parent_window
        menubar = parent_window.menuBar()
        assert menubar is not None
        self.menubar: QMenuBar = menubar
        self.settings = QSettings("RFU", "Menu_Preferences")

        # Menu references for easy access
        self.file_menu: QMenu
        self.edit_menu: QMenu
        self.view_menu: QMenu
        self.tools_menu: QMenu
        self.help_menu: QMenu

        # Window-specific callbacks
        self.callbacks: dict[str, Callable] = {}

    def create_standard_menubar(self, window_type: str = "utility") -> QMenuBar:
        """
        Create a standard menu bar for the application.

        Args:
            window_type: Type of window ("main", "utility", "dialog")

        Returns:
            Configured QMenuBar instance
        """
        menubar = self.parent_window.menuBar()
        assert menubar is not None
        self.menubar = menubar
        self.menubar.clear()

        # Apply menu bar styling
        self._apply_menubar_styling()

        # Create standard menus
        self._create_file_menu(window_type)

        if window_type in ["main", "utility"]:
            self._create_edit_menu()
            self._create_view_menu()
            self._create_tools_menu()

        self._create_help_menu()

        from src.gui.menu_registry import MenuRegistry
        self.parent_window.menu_registry = MenuRegistry(self.parent_window)

        return self.menubar

    @staticmethod
    def _add_menu(parent: QMenuBar | QMenu, title: str) -> QMenu:
        menu = QMenu(title, parent)
        parent.addMenu(menu)
        return menu

    def _apply_menubar_styling(self):
        """Apply consistent styling to the menu bar."""
        self.menubar.setStyleSheet(
            f"""
            QMenuBar {{
                background-color: {Colors.BACKGROUND};
                color: {Colors.TEXT_PRIMARY};
                border-bottom: 1px solid {Colors.TEXT_DISABLED};
                padding: 2px;
            }}

            QMenuBar::item {{
                background-color: transparent;
                padding: 6px 12px;
                margin: 0px;
                border-radius: 4px;
            }}

            QMenuBar::item:selected {{
                background-color: {Colors.PRIMARY};
                color: {token('text_on_primary')};
            }}

            QMenuBar::item:pressed {{
                background-color: {Colors.BUTTON_PRIMARY_PRESSED};
            }}

            QMenu {{
                background-color: {Colors.BACKGROUND};
                color: {Colors.TEXT_PRIMARY};
                border: 1px solid {Colors.TEXT_DISABLED};
                border-radius: 4px;
                padding: 2px;
                margin: 0px;
            }}

            QMenu::item {{
                background-color: transparent;
                padding: 8px 24px 8px 32px;
                margin: 1px;
                border-radius: 3px;
            }}

            QMenu::item:selected {{
                background-color: {Colors.PRIMARY};
                color: {token('text_on_primary')};
            }}

            QMenu::item:disabled {{
                color: {Colors.TEXT_DISABLED};
            }}

            QMenu::separator {{
                height: 1px;
                background-color: {Colors.TEXT_DISABLED};
                margin: 4px 8px;
            }}

            QMenu::indicator {{
                width: 16px;
                height: 16px;
                left: 8px;
            }}

            QMenu::indicator:checked {{
                image: url(:/icons/check.png);
            }}
        """
        )

    def _create_file_menu(self, window_type: str):
        """Create the File menu with standard actions."""
        self.file_menu = self._add_menu(self.menubar, tr("Menu.FILE"))

        if window_type == "main":
            # New actions for main window
            new_action = self._create_action(
                tr("MenuLabels.NEW_PROJECT"),
                "Ctrl+N",
                "Create a new project",
                callback=self._get_callback("new_project"),
            )
            self.file_menu.addAction(new_action)

            # Recent files submenu
            recent_menu = self._add_menu(self.file_menu, tr("MenuLabels.RECENT_FILES"))
            self._populate_recent_files_menu(recent_menu)

            self.file_menu.addSeparator()

        # Open action (all windows)
        open_action = self._create_action(
            tr("MenuLabels.OPEN"),
            "Ctrl+O",
            "Open a file or project",
            callback=self._get_callback("open_file"),
            action_id="open_file",
        )
        self.file_menu.addAction(open_action)

        # Save actions (for applicable windows)
        if window_type in ["main", "utility"]:
            save_action = self._create_action(
                tr("MenuLabels.SAVE"),
                "Ctrl+S",
                "Save current work",
                callback=self._get_callback("save"),
                action_id="save",
            )
            self.file_menu.addAction(save_action)

            save_as_action = self._create_action(
                tr("MenuLabels.SAVE_AS"),
                "Ctrl+Shift+S",
                "Save with a new name",
                callback=self._get_callback("save_as"),
                action_id="save_as",
            )
            self.file_menu.addAction(save_as_action)

            self.file_menu.addSeparator()

            # Export/Import
            export_action = self._create_action(
                tr("MenuLabels.EXPORT"),
                "Ctrl+E",
                "Export data",
                callback=self._get_callback("export"),
                action_id="export",
            )
            self.file_menu.addAction(export_action)

            import_action = self._create_action(
                tr("MenuLabels.IMPORT"),
                "Ctrl+I",
                "Import data",
                callback=self._get_callback("import"),
                action_id="import",
            )
            self.file_menu.addAction(import_action)

            self.file_menu.addSeparator()

        # Preferences/Settings
        preferences_action = self._create_action(
            tr("MenuLabels.PREFERENCES"),
            "Ctrl+,",
            "Open application preferences",
            callback=self._get_callback("show_preferences"),
            action_id="preferences",
        )
        self.file_menu.addAction(preferences_action)

        self.file_menu.addSeparator()

        # Exit action (standard Ctrl+Q)
        exit_action = self._create_action(
            tr("MenuLabels.EXIT"),
            "Ctrl+Q",
            "Exit the application",
            callback=self._exit_application,
            action_id="exit",
        )
        self.file_menu.addAction(exit_action)

    def _create_edit_menu(self):
        """Create the Edit menu with standard actions."""
        self.edit_menu = self._add_menu(self.menubar, tr("Menu.EDIT"))

        # Standard edit actions
        undo_action = self._create_action(
            tr("MenuLabels.UNDO"),
            "Ctrl+Z",
            "Undo last action",
            callback=self._get_callback("undo"),
        )
        self.edit_menu.addAction(undo_action)

        redo_action = self._create_action(
            tr("MenuLabels.REDO"),
            "Ctrl+Y",
            "Redo last undone action",
            callback=self._get_callback("redo"),
        )
        self.edit_menu.addAction(redo_action)

        self.edit_menu.addSeparator()

        # Clipboard actions
        cut_action = self._create_action(
            tr("MenuLabels.CUT"),
            "Ctrl+X",
            "Cut selection to clipboard",
            callback=self._get_callback("cut"),
        )
        self.edit_menu.addAction(cut_action)

        copy_action = self._create_action(
            tr("MenuLabels.COPY"),
            "Ctrl+C",
            "Copy selection to clipboard",
            callback=self._get_callback("copy"),
        )
        self.edit_menu.addAction(copy_action)

        paste_action = self._create_action(
            tr("MenuLabels.PASTE"),
            "Ctrl+V",
            "Paste from clipboard",
            callback=self._get_callback("paste"),
        )
        self.edit_menu.addAction(paste_action)

        self.edit_menu.addSeparator()

        # Selection actions
        select_all_action = self._create_action(
            tr("MenuLabels.SELECT_ALL"),
            "Ctrl+A",
            "Select all items",
            callback=self._get_callback("select_all"),
        )
        self.edit_menu.addAction(select_all_action)

        # Find actions
        self.edit_menu.addSeparator()

        find_action = self._create_action(
            tr("MenuLabels.FIND"),
            "Ctrl+F",
            "Find text or items",
            callback=self._get_callback("find"),
        )
        self.edit_menu.addAction(find_action)

        replace_action = self._create_action(
            tr("MenuLabels.REPLACE"),
            "Ctrl+Shift+H",
            "Find and replace text",
            callback=self._get_callback("replace"),
        )
        self.edit_menu.addAction(replace_action)

    def _create_view_menu(self):
        """Create the View menu with standard actions."""
        self.view_menu = self._add_menu(self.menubar, tr("Menu.VIEW"))

        # Zoom actions
        zoom_in_action = self._create_action(
            tr("MenuLabels.ZOOM_IN"),
            "Ctrl++",
            "Increase zoom level",
            callback=self._get_callback("zoom_in"),
        )
        self.view_menu.addAction(zoom_in_action)

        zoom_out_action = self._create_action(
            tr("MenuLabels.ZOOM_OUT"),
            "Ctrl+-",
            "Decrease zoom level",
            callback=self._get_callback("zoom_out"),
        )
        self.view_menu.addAction(zoom_out_action)

        zoom_reset_action = self._create_action(
            tr("MenuLabels.RESET_ZOOM"),
            "Ctrl+0",
            "Reset zoom to default",
            callback=self._get_callback("zoom_reset"),
        )
        self.view_menu.addAction(zoom_reset_action)

        self.view_menu.addSeparator()

        # Theme submenu
        theme_menu = self._add_menu(self.view_menu, tr("MenuLabels.THEME"))

        # Theme actions with radio button behavior
        theme_group = QActionGroup(self.parent_window)

        light_theme_action = self._create_action(
            tr("MenuLabels.LIGHT_THEME"),
            "",
            "Switch to light theme",
            callback=lambda: self._set_theme("light"),
            checkable=True,
        )
        theme_group.addAction(light_theme_action)
        theme_menu.addAction(light_theme_action)

        dark_theme_action = self._create_action(
            tr("MenuLabels.DARK_THEME"),
            "",
            "Switch to dark theme",
            callback=lambda: self._set_theme("dark"),
            checkable=True,
        )
        theme_group.addAction(dark_theme_action)
        theme_menu.addAction(dark_theme_action)

        # Set current theme as checked
        current_theme = self.settings.value("theme", "light")
        if current_theme == "light":
            light_theme_action.setChecked(True)
        else:
            dark_theme_action.setChecked(True)

        self.view_menu.addSeparator()

        # Fullscreen toggle
        fullscreen_action = self._create_action(
            tr("MenuLabels.FULLSCREEN"),
            "F11",
            "Toggle fullscreen mode",
            callback=self._toggle_fullscreen,
            checkable=True,
        )
        self.view_menu.addAction(fullscreen_action)

        # Always on top toggle
        always_on_top_action = self._create_action(
            tr("MenuLabels.ALWAYS_ON_TOP"),
            "",
            "Keep window always on top",
            callback=self._toggle_always_on_top,
            checkable=True,
        )
        self.view_menu.addAction(always_on_top_action)

        self.view_menu.addSeparator()

        # UAP: Font picker (T038)
        font_picker_action = self._create_action(
            tr("MenuLabels.FONT"),
            "",
            "Change application font",
            callback=self._show_font_picker,
            action_id="font_picker",
        )
        self.view_menu.addAction(font_picker_action)

        # UAP: Working directory picker (T038)
        dir_picker_action = self._create_action(
            tr("MenuLabels.WORKING_DIRECTORY"),
            "",
            "Change working directory",
            callback=self._show_directory_picker,
            action_id="working_directory_picker",
        )
        self.view_menu.addAction(dir_picker_action)

        self.view_menu.addSeparator()

        # Refresh action
        refresh_action = self._create_action(
            tr("MenuLabels.REFRESH"),
            "F5",
            "Refresh current view",
            callback=self._get_callback("refresh"),
        )
        self.view_menu.addAction(refresh_action)

    def _create_tools_menu(self):
        """Create the Tools menu with standard actions."""
        self.tools_menu = self._add_menu(self.menubar, tr("Menu.TOOLS"))

        # Tool-specific actions (to be customized by individual tools)
        options_action = self._create_action(
            tr("MenuLabels.OPTIONS"),
            "",
            "Configure tool options",
            callback=self._get_callback("show_options"),
        )
        self.tools_menu.addAction(options_action)

        self.tools_menu.addSeparator()

        # Common utility actions
        log_viewer_action = self._create_action(
            tr("MenuLabels.LOG_VIEWER"),
            "",
            "View application logs",
            callback=self._show_log_viewer,
        )
        self.tools_menu.addAction(log_viewer_action)

        performance_action = self._create_action(
            tr("MenuLabels.PERFORMANCE_MONITOR"),
            "",
            "Monitor application performance",
            callback=self._get_callback("show_performance"),
        )
        self.tools_menu.addAction(performance_action)

        self.tools_menu.addSeparator()

        # Reset/Clear actions
        reset_settings_action = self._create_action(
            tr("MenuLabels.RESET_PREFERENCES"),
            "",
            "Reset application settings to defaults",
            callback=self._reset_settings,
        )
        self.tools_menu.addAction(reset_settings_action)

    def _create_help_menu(self):
        """Create the Help menu with standard actions."""
        self.help_menu = self._add_menu(self.menubar, tr("Menu.HELP"))

        # Documentation actions
        user_guide_action = self._create_action(
            tr("MenuLabels.USER_GUIDE"),
            "F1",
            "Open user documentation",
            callback=self._show_user_guide,
        )
        self.help_menu.addAction(user_guide_action)

        keyboard_shortcuts_action = self._create_action(
            tr("MenuLabels.KEYBOARD_SHORTCUTS"),
            "Ctrl+?",
            "View keyboard shortcuts",
            callback=self._show_keyboard_shortcuts,
        )
        self.help_menu.addAction(keyboard_shortcuts_action)

        self.help_menu.addSeparator()

        # Online resources
        website_action = self._create_action(
            tr("MenuLabels.VISIT_WEBSITE"),
            "",
            "Open official website",
            callback=lambda: webbrowser.open("https://github.com/richardnoragon"),
        )
        self.help_menu.addAction(website_action)

        report_bug_action = self._create_action(
            tr("MenuLabels.REPORT_BUG"),
            "",
            "Report a bug or issue",
            callback=lambda: webbrowser.open(
                "https://github.com/richardnoragon/issues"
            ),
        )
        self.help_menu.addAction(report_bug_action)

        self.help_menu.addSeparator()

        # System info and about
        system_info_action = self._create_action(
            tr("MenuLabels.SYSTEM_INFORMATION"),
            "",
            "View system information",
            callback=self._show_system_info,
        )
        self.help_menu.addAction(system_info_action)

        check_updates_action = self._create_action(
            tr("MenuLabels.CHECK_FOR_UPDATES"),
            "",
            "Check for application updates",
            callback=self._check_for_updates,
        )
        self.help_menu.addAction(check_updates_action)

        self.help_menu.addSeparator()

        # About dialog
        about_action = self._create_action(
            tr("MenuLabels.ABOUT"),
            "",
            "About this application",
            callback=self._show_about_dialog,
            action_id="about",
        )
        self.help_menu.addAction(about_action)

    def _create_action(
        self,
        text: str,
        shortcut: str,
        tooltip: str,
        callback: Callable | None = None,
        checkable: bool = False,
        action_id: str | None = None,
    ) -> QAction:
        """Create a standardized menu action."""
        action = QAction(text, self.parent_window)
        bind_text(action, "setText", text)

        if action_id:
            action.setObjectName(action_id)

        if shortcut:
            action.setShortcut(QKeySequence(shortcut))

        if tooltip:
            action.setStatusTip(tooltip)
            action.setToolTip(tooltip)

        if callback:
            if hasattr(callback, "command_name"):
                action.setProperty("toolCommand", callback.command_name)
            action.triggered.connect(callback)

        if checkable:
            action.setCheckable(True)

        return action

    def _get_callback(self, action_name: str) -> Callable:
        """Resolve on activation so callbacks registered after setup work."""
        def invoke():
            dispatcher = getattr(self.parent_window, "command_dispatcher", None)
            if dispatcher is not None:
                return dispatcher.invoke(action_name)
            callback = self.callbacks.get(action_name)
            if callback is not None:
                return callback()
            return self._default_action(action_name)

        return _MenuCallback(action_name, invoke)

    def _default_action(self, action_name: str):
        """Default action handler for unimplemented features."""
        QMessageBox.information(
            self.parent_window,
            "Feature Not Implemented",
            f"The '{action_name}' feature is not yet implemented in this tool.",
        )

    def register_callback(self, action_name: str, callback: Callable):
        """Register a callback for a specific menu action."""
        self.callbacks[action_name] = callback

    def _exit_application(self):
        """Handle application exit with proper cleanup."""
        reply = QMessageBox.question(
            self.parent_window,
            "Exit Application",
            "Are you sure you want to exit?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )

        if reply == QMessageBox.Yes:
            # Save window state
            self._save_window_state()

            # Close the application
            if hasattr(self.parent_window, "close_application"):
                self.parent_window.close_application()
            else:
                self.parent_window.close()

    def _populate_recent_files_menu(self, menu: QMenu):
        """Populate the recent files menu."""
        recent_files = self.settings.value("recent_files", [])

        if isinstance(recent_files, str):
            recent_files = [recent_files]
        elif not isinstance(recent_files, list):
            recent_files = []

        if recent_files:
            for i, file_path in enumerate(
                recent_files[:10]
            ):  # Limit to 10 recent files
                if os.path.exists(file_path):
                    action = QAction(
                        f"&{i+1} {os.path.basename(file_path)}",
                        self.parent_window,
                    )
                    action.setStatusTip(file_path)
                    action.triggered.connect(
                        lambda checked, path=file_path: self._open_recent_file(path)
                    )
                    menu.addAction(action)

            menu.addSeparator()

            clear_action = QAction("&Clear Recent Files", self.parent_window)
            clear_action.triggered.connect(self._clear_recent_files)
            menu.addAction(clear_action)
        else:
            no_recent_action = QAction("No recent files", self.parent_window)
            no_recent_action.setEnabled(False)
            menu.addAction(no_recent_action)

    def _open_recent_file(self, file_path: str):
        """Open a recent file."""
        if hasattr(self.parent_window, "open_file"):
            self.parent_window.open_file(file_path)
        else:
            self._default_action(f"open recent file: {file_path}")

    def _clear_recent_files(self):
        """Clear the recent files list."""
        self.settings.setValue("recent_files", [])

    def _set_theme(self, theme_name: str):
        """Change the application theme."""
        self.settings.setValue("theme", theme_name)

        ThemeManager.set_theme(theme_name)

        # Reapply menu styling
        self._apply_menubar_styling()

    def _toggle_fullscreen(self):
        """Toggle fullscreen mode."""
        if self.parent_window.isFullScreen():
            self.parent_window.showNormal()
        else:
            self.parent_window.showFullScreen()

    def _toggle_always_on_top(self):
        """Toggle always on top mode."""
        enabled = bool(self.parent_window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        self.parent_window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, not enabled)
        self.parent_window.show()

    def _show_font_picker(self):
        """Show the UAP font picker dialog (T038)."""
        try:
            from src.gui.dialogs.font_picker_dialog import FontPickerDialog

            dialog = FontPickerDialog(self.parent_window)
            dialog.exec_()
        except Exception as exc:
            logging.getLogger(__name__).exception("Show font picker failed")
            QMessageBox.warning(self.parent_window, "Font Picker", str(exc))

    def _show_directory_picker(self):
        """Show the UAP directory picker dialog (T038)."""
        try:
            from src.gui.dialogs.directory_picker_dialog import (
                DirectoryPickerDialog,
            )

            current = ""
            if hasattr(self.parent_window, "_uap_browse_root"):
                current = str(self.parent_window._uap_browse_root)
            dialog = DirectoryPickerDialog(
                parent=self.parent_window, current_directory=current
            )
            dialog.exec_()
        except Exception as exc:
            logging.getLogger(__name__).exception("Show directory picker failed")
            QMessageBox.warning(self.parent_window, "Directory Picker", str(exc))

    def _show_log_viewer(self):
        """Show the log viewer dialog."""
        dialog = LogViewerDialog(self.parent_window)
        dialog.exec_()

    def _reset_settings(self):
        """Reset application settings to defaults."""
        reply = QMessageBox.question(
            self.parent_window,
            "Reset Settings",
            "Are you sure you want to reset all settings to defaults?\nThis action cannot be undone.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )

        if reply == QMessageBox.Yes:
            self.settings.clear()
            QMessageBox.information(
                self.parent_window,
                "Settings Reset",
                "Settings have been reset to defaults.\nPlease restart the application for changes to take effect.",
            )

    def _show_user_guide(self):
        """Show the user guide."""
        help_dialog = HelpDialog(self.parent_window)
        help_dialog.exec_()

    def _show_keyboard_shortcuts(self):
        """Show keyboard shortcuts dialog."""
        shortcuts_dialog = KeyboardShortcutsDialog(self.parent_window)
        shortcuts_dialog.exec_()

    def _show_system_info(self):
        """Show system information dialog."""
        info_dialog = SystemInfoDialog(self.parent_window)
        info_dialog.exec_()

    def _check_for_updates(self):
        """Check for application updates."""
        QMessageBox.information(
            self.parent_window,
            "Check for Updates",
            "Update checking functionality will be implemented in a future version.",
        )

    def _show_about_dialog(self):
        """Show the about dialog."""
        about_dialog = AboutDialog(self.parent_window)
        about_dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        about_dialog.show()

    def _save_window_state(self):
        """Save the current window state."""
        self.settings.setValue("window_geometry", self.parent_window.saveGeometry())
        self.settings.setValue("window_state", self.parent_window.saveState())

    def restore_window_state(self):
        """Restore the saved window state."""
        geometry = self.settings.value("window_geometry")
        if geometry:
            self.parent_window.restoreGeometry(geometry)

        state = self.settings.value("window_state")
        if state:
            self.parent_window.restoreState(state)


class LogViewerDialog(QDialog):
    """Dialog for viewing application logs."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Log Viewer")
        self.setModal(True)
        self.resize(600, 400)

        layout = QVBoxLayout(self)

        # Log text area
        self.log_text = QTextEdit()
        self.log_text.setAccessibleName("Log file contents")
        self.log_text.setReadOnly(True)
        self.log_text.setFont(Typography.monospace())

        # Load logs
        self._load_logs()

        # Buttons
        button_layout = QHBoxLayout()

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setAccessibleName("Refresh log view")
        refresh_btn.setMinimumHeight(44)
        refresh_btn.clicked.connect(self._load_logs)
        button_layout.addWidget(refresh_btn)

        button_layout.addStretch()

        close_btn = QPushButton("Close")
        close_btn.setAccessibleName("Close log viewer")
        close_btn.setMinimumHeight(44)
        close_btn.clicked.connect(self.accept)
        button_layout.addWidget(close_btn)

        layout.addLayout(button_layout)

        # Apply theme
        ThemeManager.apply_dialog_theme(self)

    def _load_logs(self):
        """Load and display logs."""
        log_file = "rfu_errors.log"
        if os.path.exists(log_file):
            try:
                with open(log_file, "r", encoding="utf-8") as f:
                    content = f.read()
                self.log_text.setPlainText(content)
                # Scroll to bottom
                self.log_text.moveCursor(self.log_text.textCursor().End)
            except Exception as e:
                logging.getLogger(__name__).exception("Load logs failed")
                self.log_text.setPlainText(f"Error loading log file: {e}")
        else:
            self.log_text.setPlainText("No log file found.")


class HelpDialog(QDialog):
    """Dialog for displaying help information."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("User Guide")
        self.setModal(True)
        self.resize(500, 400)

        layout = QVBoxLayout(self)

        help_text = QTextEdit()
        help_text.setAccessibleName("Help documentation")
        help_text.setReadOnly(True)
        help_text.setHtml(
            """
        <h3>Getting Started</h3>
        <p>Welcome to coreinator! This comprehensive toolkit provides
        various file management, analysis, and security tools.</p>

        <h3>Menu Overview</h3>
        <ul>
        <li><b>File Menu:</b> File operations, preferences, and exit</li>
        <li><b>Edit Menu:</b> Standard editing operations</li>
        <li><b>View Menu:</b> Display options and themes</li>
        <li><b>Tools Menu:</b> Tool-specific options and utilities</li>
        <li><b>Help Menu:</b> Documentation and support</li>
        </ul>

        <h3>Keyboard Shortcuts</h3>
        <ul>
        <li><b>Ctrl+N:</b> New project</li>
        <li><b>Ctrl+O:</b> Open file</li>
        <li><b>Ctrl+S:</b> Save</li>
        <li><b>Ctrl+Q:</b> Exit application</li>
        <li><b>F1:</b> Show this help</li>
        <li><b>F5:</b> Refresh</li>
        <li><b>F11:</b> Toggle fullscreen</li>
        </ul>

        <h3>Support</h3>
        <p>For additional help, visit our website or report issues through the Help menu.</p>
        """
        )
        layout.addWidget(help_text)

        # Close button
        close_btn = QPushButton("Close")
        close_btn.setAccessibleName("Close help dialog")
        close_btn.setMinimumHeight(44)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)

        # Apply theme
        ThemeManager.apply_dialog_theme(self)


class KeyboardShortcutsDialog(QDialog):
    """Dialog for displaying keyboard shortcuts."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Keyboard Shortcuts")
        self.setModal(True)
        self.resize(400, 350)

        layout = QVBoxLayout(self)

        shortcuts_text = QTextEdit()
        shortcuts_text.setAccessibleName("Keyboard shortcuts reference")
        shortcuts_text.setReadOnly(True)
        shortcuts_text.setHtml(
            """
        <h2>Keyboard Shortcuts</h2>

        <h3>File Operations</h3>
        <table border="1" cellpadding="5">
        <tr><td><b>Ctrl+N</b></td><td>New project</td></tr>
        <tr><td><b>Ctrl+O</b></td><td>Open file</td></tr>
        <tr><td><b>Ctrl+S</b></td><td>Save</td></tr>
        <tr><td><b>Ctrl+Shift+S</b></td><td>Save As</td></tr>
        <tr><td><b>Ctrl+P</b></td><td>Print</td></tr>
        <tr><td><b>Ctrl+Q</b></td><td>Exit</td></tr>
        </table>

        <h3>Edit Operations</h3>
        <table border="1" cellpadding="5">
        <tr><td><b>Ctrl+Z</b></td><td>Undo</td></tr>
        <tr><td><b>Ctrl+Y</b></td><td>Redo</td></tr>
        <tr><td><b>Ctrl+X</b></td><td>Cut</td></tr>
        <tr><td><b>Ctrl+C</b></td><td>Copy</td></tr>
        <tr><td><b>Ctrl+V</b></td><td>Paste</td></tr>
        <tr><td><b>Ctrl+A</b></td><td>Select All</td></tr>
        <tr><td><b>Ctrl+F</b></td><td>Find</td></tr>
        <tr><td><b>Ctrl+Shift+H</b></td><td>Replace</td></tr>
        </table>

        <h3>View Operations</h3>
        <table border="1" cellpadding="5">
        <tr><td><b>Ctrl++</b></td><td>Zoom In</td></tr>
        <tr><td><b>Ctrl+-</b></td><td>Zoom Out</td></tr>
        <tr><td><b>Ctrl+0</b></td><td>Reset Zoom</td></tr>
        <tr><td><b>F11</b></td><td>Fullscreen</td></tr>
        <tr><td><b>F5</b></td><td>Refresh</td></tr>
        </table>

        <h3>Help</h3>
        <table border="1" cellpadding="5">
        <tr><td><b>F1</b></td><td>User Guide</td></tr>
        <tr><td><b>Ctrl+?</b></td><td>Keyboard Shortcuts</td></tr>
        </table>
        """
        )
        layout.addWidget(shortcuts_text)

        # Close button
        close_btn = QPushButton("Close")
        close_btn.setAccessibleName("Close keyboard shortcuts dialog")
        close_btn.setMinimumHeight(44)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)

        # Apply theme
        ThemeManager.apply_dialog_theme(self)


class SystemInfoDialog(QDialog):
    """Dialog for displaying system information."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("System Information")
        self.setModal(True)
        self.resize(450, 300)

        layout = QVBoxLayout(self)

        info_text = QTextEdit()
        info_text.setAccessibleName("System information")
        info_text.setReadOnly(True)
        import platform

        import PyQt5.QtCore

        info_html = f"""
        <h2>System Information</h2>

        <h3>Application</h3>
        <table border="1" cellpadding="5">
        <tr><td><b>Name:</b></td><td>coreinator</td></tr>
        <tr><td><b>Version:</b></td><td>2.0.0</td></tr>
        <tr><td><b>Qt Version:</b></td><td>{PyQt5.QtCore.QT_VERSION_STR}</td></tr>
        <tr><td><b>PyQt Version:</b></td><td>{PyQt5.QtCore.PYQT_VERSION_STR}</td></tr>
        </table>

        <h3>System</h3>
        <table border="1" cellpadding="5">
        <tr><td><b>OS:</b></td><td>{platform.system()} {platform.release()}</td></tr>
        <tr><td><b>Architecture:</b></td><td>{platform.architecture()[0]}</td></tr>
        <tr><td><b>Machine:</b></td><td>{platform.machine()}</td></tr>
        <tr><td><b>Python:</b></td><td>{platform.python_version()}</td></tr>
        <tr><td><b>Node:</b></td><td>{platform.node()}</td></tr>
        </table>
        """

        info_text.setHtml(info_html)
        layout.addWidget(info_text)

        # Close button
        close_btn = QPushButton("Close")
        close_btn.setAccessibleName("Close system information dialog")
        close_btn.setMinimumHeight(44)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)

        # Apply theme
        ThemeManager.apply_dialog_theme(self)


class AboutDialog(QDialog):
    """Dialog for displaying about information (T040)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("About")
        self.setModal(True)
        self.resize(420, 320)

        layout = QVBoxLayout(self)

        import sys as _sys

        import PyQt5.QtCore as _qtcore

        try:
            from src.core.constants import APP_VERSION
        except ImportError:
            APP_VERSION = "unknown"

        tool_name = "coreinator"
        if parent is not None and hasattr(parent, "windowTitle"):
            t = parent.windowTitle()
            if t:
                tool_name = t

        about_html = f"""
        <h2>{tool_name}</h2>
        <table cellpadding="4">
        <tr><td><b>Version:</b></td><td>{APP_VERSION}</td></tr>
        <tr><td><b>License:</b></td><td>GPL-3.0-only</td></tr>
        <tr><td><b>Python:</b></td><td>{_sys.version}</td></tr>
        <tr><td><b>Qt:</b></td><td>{_qtcore.QT_VERSION_STR}</td></tr>
        <tr><td><b>PyQt5:</b></td><td>{_qtcore.PYQT_VERSION_STR}</td></tr>
        </table>
        """

        about_text = QLabel()
        about_text.setWordWrap(True)
        about_text.setAlignment(Qt.Alignment(Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignTop)
        about_text.setText(about_html)
        layout.addWidget(about_text)

        close_btn = QPushButton("Close")
        close_btn.setAccessibleName("Close about dialog")
        close_btn.setMinimumHeight(44)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)

        ThemeManager.apply_dialog_theme(self)
