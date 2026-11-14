#!/usr/bin/env python3
"""
Enhanced PDF Tools Widget for coreinator Hub

This module provides a comprehensive PDF tools interface that dynamically
discovers and displays tools based on the folder structure, integrating
seamlessly into the main coreinator hub.
"""
import contextlib
import logging
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.core.clock import local_now

# ---------------------------------------------------------------------------
# GRD-1a: Guardian registration
# TEL: Telemetry helpers
# STR: Centralised string constants (P1-C15 / STR-1)
# CP: Shared UI components
# ---------------------------------------------------------------------------
from src.core.guardian import register_gui_component
from src.gui.components.buttons import PrimaryButton, SecondaryButton
from src.gui.components.modal import Modal
from src.gui.components.toast import ToastNotification
from src.gui.telemetry import emit_telemetry
from src.gui.themes import ThemeManager, token
from src.rfu import font_tokens
from src.rfu.localization import bind_literal as _ui_bind
from src.rfu.localization import localized_widget as _ui_widget
from src.rfu.ui_strings import PDFTools as _PDFStrings

# Display names for program modules whose file names are abbreviations.
_PROGRAM_DISPLAY_NAMES = {
    "extract_tables_camelot": "Extract Tables",
    "merg": "Merge",
}
# How long a launched program must survive before it counts as started.
_STARTUP_CHECK_MS = 1500


def _emit_telemetry(event_type: str, **kw: Any) -> None:
    emit_telemetry(event_type, **kw)


class PDFToolsStateManager:
    """Manages state and data sharing between PDF tool components."""

    def __init__(self):
        self.current_file = None
        self.recent_files = []
        self.tool_preferences = {}
        self.operation_history = []
        self.shared_data = {}
        self.active_operations = {}

    def set_current_file(self, file_path: str):
        """Set the current working PDF file."""
        if file_path:
            self.current_file = file_path
            if file_path not in self.recent_files:
                self.recent_files.insert(0, file_path)
                self.recent_files = self.recent_files[:10]
            return True
        return False

    def get_current_file(self) -> str | None:
        """Get the current working PDF file."""
        return self.current_file

    def save_operation_state(self, tool_name: str, operation: str, parameters: dict):
        """Save operation state for history tracking."""
        operation_record = {
            "tool": tool_name,
            "operation": operation,
            "parameters": parameters,
            "timestamp": local_now(),
            "file": self.current_file,
        }
        self.operation_history.append(operation_record)
        self.operation_history = self.operation_history[-50:]

    def share_data_between_tools(self, source_tool: str, target_tool: str, data: dict):
        """Share data between PDF tool components."""
        key = (source_tool, target_tool)
        self.shared_data[key] = dict(data)
        return self.shared_data[key]

    def get_shared_data(self, source_tool: str, target_tool: str):
        """Return shared data for a tool pair."""
        return self.shared_data.get((source_tool, target_tool), {})

    def get_operation_history(self, tool_name: str | None = None):
        """Return recent operations, optionally filtered by tool."""
        if tool_name is None:
            return list(self.operation_history)
        return [entry for entry in self.operation_history if entry.get("tool") == tool_name]


class EnhancedPDFToolsWidget(QWidget):
    """
    Enhanced PDF Tools widget with folder-based tool discovery
    """

    # Signals for communication with parent
    tool_operation_started = pyqtSignal(str, str)  # tool_name, operation
    tool_operation_completed = pyqtSignal(
        str, str, bool
    )  # tool_name, operation, success
    file_selected = pyqtSignal(str)  # file_path

    def __init__(self, parent=None, hub_instance=None):
        super().__init__(parent)
        self._hub = hub_instance
        self.parent_window = parent
        self._table_task = None
        self._program_windows: list[QWidget] = []

        # Initialize managers
        self.state_manager = PDFToolsStateManager()
        self.logger = logging.getLogger("PDFTools")
        self._logger = self.logger  # HUB-1: canonical alias

        # UI components (main_layout, status_label, progress_bar, ...) are
        # created by init_ui() below.

        self.init_ui()
        self.setup_connections()
        register_gui_component(
            self, tool_id="pdf_tools", recovery_callback=self.degraded_fallback
        )
        _emit_telemetry("ui_view_load", tool_id="pdf_tools")
        ThemeManager.add_theme_changed_callback(self._on_theme_changed)

    def _on_theme_changed(self, variant: str) -> None:
        """Re-apply token-based stylesheets when the active theme variant changes."""
        # stylesheets applied at init; live re-apply pending TH-4c/4d

    def health_check(self) -> bool:
        """Return True if core UI is functional (GRD-3a)."""
        try:
            return self.main_layout is not None
        except (AttributeError, RuntimeError):
            return False

    def degraded_fallback(self) -> bool:
        """Enter degraded / read-only state (GRD-3b).

        Returns ``False`` because entering the degraded state does not recover
        the component (ComponentGuardian recovery-callback contract).
        """
        with contextlib.suppress(AttributeError):
            self._logger.warning("EnhancedPDFToolsWidget entering degraded mode")
        _emit_telemetry("ui_error_event", tool_id="pdf_tools", error_type="degraded")
        return False

    def init_ui(self):
        """Initialize the PDF tools interface"""
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(10, 10, 10, 10)
        self.main_layout.setSpacing(10)

        # Create header section
        self.create_header_section()

        # Create main interface
        self.create_main_interface()

        # Create status section
        self.create_status_section()

        # Apply styling
        self.apply_enhanced_styling()

    def create_header_section(self):
        """Create the header section with file selection and controls"""
        header_frame = QFrame()
        header_frame.setFrameStyle(QFrame.StyledPanel)
        header_frame.setStyleSheet(
            f"""
            QFrame {{
                background-color: {token('dialog_background')};
                border: 1px solid {token('border_light')};
                border-radius: 8px;
                padding: 10px;
            }}
        """
        )

        header_layout = QHBoxLayout(header_frame)

        # Current file display
        file_group = _ui_widget(QGroupBox, 'Legacy.sa945443e70bd24a1', 'setTitle')
        file_layout = QHBoxLayout(file_group)

        self.current_file_label = _ui_widget(QLabel, 'Legacy.s26bfbd5c83f90db3', 'setText')
        self.current_file_label.setStyleSheet(
            f"font-weight: bold; color: {token('text_secondary')};"
        )
        file_layout.addWidget(self.current_file_label)

        # File selection button
        _PB = PrimaryButton
        select_file_btn = _PB("Select PDF File")
        select_file_btn.clicked.connect(self.select_pdf_file)
        file_layout.addWidget(select_file_btn)

        header_layout.addWidget(file_group)

        # Quick actions
        actions_group = _ui_widget(QGroupBox, 'Legacy.s2cc2b6f7f200e65c', 'setTitle')
        actions_layout = QHBoxLayout(actions_group)

        # Recent files button
        _SB = SecondaryButton
        recent_btn = _SB("Recent Files")
        recent_btn.clicked.connect(self.show_recent_files)
        actions_layout.addWidget(recent_btn)

        clear_cache_btn = _SB("Clear Cache")
        clear_cache_btn.clicked.connect(self.clear_cache)
        actions_layout.addWidget(clear_cache_btn)

        header_layout.addWidget(actions_group)

        self.main_layout.addWidget(header_frame)

    def create_main_interface(self):
        """Create the main interface with PDF tools based on folder structure"""
        # Create main container widget
        main_container = QWidget()
        container_layout = QVBoxLayout(main_container)
        container_layout.setContentsMargins(10, 10, 10, 10)
        container_layout.setSpacing(15)

        # Create title
        title_label = _ui_widget(QLabel, 'Legacy.sbac111366bbf94a7', 'setText')
        title_label.setStyleSheet(
            f"""
            font: bold 16pt "Segoe UI";
            color: {token('text_primary')};
            margin: 10px 0;
        """
        )
        container_layout.addWidget(title_label)
        self.categories_title = title_label

        # Create scroll area for categories
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameStyle(QFrame.NoFrame)
        scroll_widget = QWidget()
        self.categories_layout = QGridLayout(scroll_widget)
        self.categories_layout.setSpacing(15)

        # Discover and create category buttons from folder structure
        self.discover_and_create_categories()

        scroll_area.setWidget(scroll_widget)
        container_layout.addWidget(scroll_area)
        self.categories_scroll = scroll_area

        # Create programs display area (initially hidden)
        self.programs_container = QWidget()
        self.programs_container.setVisible(False)
        programs_layout = QVBoxLayout(self.programs_container)

        # Back button
        back_layout = QHBoxLayout()
        _SB2 = SecondaryButton
        self.back_button = _SB2("← Back to Categories")
        self.back_button.clicked.connect(self.show_categories)
        back_layout.addWidget(self.back_button)
        back_layout.addStretch()
        programs_layout.addLayout(back_layout)

        # Category title label
        self.category_title_label = QLabel()
        self.category_title_label.setStyleSheet(
            f"""
            font: bold 14pt "Segoe UI";
            color: {token('text_primary')};
            margin: 10px 0;
        """
        )
        programs_layout.addWidget(self.category_title_label)

        # Programs scroll area
        self.programs_scroll = QScrollArea()
        self.programs_scroll.setWidgetResizable(True)
        self.programs_scroll.setFrameStyle(QFrame.NoFrame)
        self.programs_widget = QWidget()
        self.programs_layout = QGridLayout(self.programs_widget)
        self.programs_layout.setSpacing(15)
        self.programs_scroll.setWidget(self.programs_widget)
        programs_layout.addWidget(self.programs_scroll)

        container_layout.addWidget(self.programs_container)

        self.main_layout.addWidget(main_container)

    def discover_and_create_categories(self):
        """Discover PDF tool categories from folder structure and create buttons"""
        # Define the PDF tools base path - fix path calculation
        # Current file is in: src/tools/pdf_tools/widgets/enhanced_pdf_tools_widget.py
        # We want to get to: src/tools/pdf_tools/
        base_path = Path(__file__).parent.parent

        # Category mapping with colors and descriptions
        category_config = {
            "pdf_basic_operations": {
                "display_name": "Basic Operations",
                "description": "Merge, split, and sign PDFs",
                "color": token("semantic_success"),
            },
            "pdf_content_extraction": {
                "display_name": "Content Extraction",
                "description": "Extract text, images, tables, and metadata",
                "color": token("button_primary"),
            },
            "pdf_security": {
                "display_name": "Security",
                "description": "Encrypt, decrypt, and manage security",
                "color": token("semantic_error"),
            },
            "pdf_enhancements": {
                "display_name": "Enhancements",
                "description": "Watermarks, OCR, and highlighting",
                "color": token("semantic_warning"),
            },
            "pdf_conversion": {
                "display_name": "Conversion",
                "description": "Convert PDFs to/from other formats",
                "color": token("color_purple"),
            },
            "pdf_view_analysis": {
                "display_name": "View & Analysis",
                "description": "View and analyze PDF contents",
                "color": token("color_blue_grey"),
            },
        }

        # Create category buttons
        row, col = 0, 0
        for folder_name, config in category_config.items():
            folder_path = base_path / folder_name

            if folder_path.exists() and folder_path.is_dir():
                # Create category button
                category_button = self.create_category_button(
                    config["display_name"],
                    config["description"],
                    config["color"],
                    folder_name,
                    folder_path,
                )

                self.categories_layout.addWidget(category_button, row, col)

                # Move to next position
                col += 1
                if col >= 2:  # 2 columns
                    col = 0
                    row += 1

        # Add stretch to push buttons to top
        self.categories_layout.setRowStretch(row + 1, 1)

    @staticmethod
    def _card_frame(hover_color: str, min_height: int) -> QFrame:
        """A card frame whose height follows its content.

        The style is scoped to the card by object name: a bare ``QFrame``
        selector also matched the description QLabel (a QFrame), giving it a
        border and margin, and a fixed maximum height clipped wrapped
        descriptions at larger fonts.
        """
        frame = QFrame()
        frame.setFrameStyle(QFrame.StyledPanel)
        frame.setObjectName("pdfToolCard")
        frame.setStyleSheet(
            f"""
            QFrame#pdfToolCard {{
                background-color: {token('window_background')};
                border: 2px solid {token('border_light')};
                border-radius: 12px;
                margin: 5px;
            }}
            QFrame#pdfToolCard:hover {{
                border-color: {hover_color};
                background-color: {token('dialog_background')};
            }}
        """
        )
        frame.setMinimumHeight(min_height)
        frame.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        return frame

    def create_category_button(
        self,
        name: str,
        description: str,
        color: str,
        folder_name: str,
        folder_path: Path,
    ):
        """Create a category button that shows programs when clicked"""
        frame = self._card_frame(color, 140)

        layout = QVBoxLayout(frame)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(8)

        # Category button
        button = QPushButton(name)
        button.setAccessibleName(name)
        button.setMinimumHeight(44)
        button.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {color};
                color: white;
                font: bold 14pt "Segoe UI";
                border: none;
                padding: 12px;
                border-radius: 8px;
                min-height: 50px;
            }}
            QPushButton:hover {{
                background-color: {self._darken_color(color)};
            }}
            QPushButton:pressed {{
                background-color: {self._darken_color(color, 0.2)};
            }}
        """
        )
        button.clicked.connect(
            lambda: self.show_category_programs(name, folder_name, folder_path)
        )
        layout.addWidget(button)

        # Description
        desc_label = QLabel(description)
        desc_label.setWordWrap(True)
        desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc_label.setStyleSheet(
            f"""

            color: {token('text_muted')};
            font-weight: normal;
        """
        )
        font_tokens.bind(desc_label, "font.body")
        layout.addWidget(desc_label)

        return frame

    def show_category_programs(
        self, category_name: str, folder_name: str, folder_path: Path
    ):
        """Show programs available in the selected category"""
        # Clear existing programs
        self.clear_programs_layout()

        # Set category title
        self.category_title_label.setText(f"{category_name} - Available Programs")

        # Discover programs in the folder
        programs = self.discover_programs_in_folder(folder_path)

        if not programs:
            # Show message if no programs found
            no_programs_label = _ui_widget(QLabel, 'Legacy.s0df49f6b2ebc9d69', 'setText')
            no_programs_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            no_programs_label.setStyleSheet(
                f"""

                color: {token('text_muted')};
                margin: 50px;
            """
            )
            font_tokens.bind(no_programs_label, "font.body")
            self.programs_layout.addWidget(no_programs_label, 0, 0, 1, 2)
        else:
            # Create program buttons
            row, col = 0, 0
            for program_info in programs:
                program_button = self.create_program_button(
                    program_info["name"],
                    program_info["description"],
                    program_info["file_path"],
                    category_name,
                )

                self.programs_layout.addWidget(program_button, row, col)

                # Move to next position
                col += 1
                if col >= 2:  # 2 columns
                    col = 0
                    row += 1

        # Show programs container and hide categories
        self.programs_container.setVisible(True)
        # Hide categories (find the parent of categories_layout)
        self._set_categories_visible(False)

    def _set_categories_visible(self, visible: bool) -> None:
        """Show/hide the whole categories scroll area (not just its viewport),
        so the program grid gets the freed space."""
        for widget in (
            getattr(self, "categories_scroll", None),
            getattr(self, "categories_title", None),
        ):
            if widget is not None:
                widget.setVisible(visible)

    def discover_programs_in_folder(self, folder_path: Path) -> list[dict[str, str]]:
        """Discover Python programs in a folder and extract information"""
        programs = []

        # Look for runnable .py programs (excluding __init__.py, backup files
        # and helper modules such as log_config.py that have no entry point)
        for py_file in folder_path.glob("*.py"):
            if py_file.name not in ["__init__.py"] and self._is_runnable_program(py_file):
                # Skip error files and backup files
                if (
                    "error" in py_file.name.lower()
                    or "backup" in py_file.name.lower()
                    or py_file.name.endswith("_error.txt")
                ):
                    continue

                program_name = py_file.stem
                # Clean up program name for display
                display_name = _PROGRAM_DISPLAY_NAMES.get(
                    program_name, program_name.replace("_", " ").title()
                )

                # Try to extract description from file
                description = self.extract_program_description(py_file)

                programs.append(
                    {
                        "name": display_name,
                        "description": description,
                        "file_path": str(py_file),
                        "module_name": program_name,
                    }
                )

        return sorted(programs, key=lambda x: x["name"])

    @staticmethod
    def _is_runnable_program(py_file: Path) -> bool:
        """True when *py_file* is a program (has a ``__main__`` entry point)."""
        try:
            content = py_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
        return "if __name__ == \"__main__\"" in content or "if __name__ == '__main__'" in content

    def extract_program_description(self, file_path: Path) -> str:
        """Extract description from a Python file"""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()

            # Look for module docstring
            import ast

            try:
                tree = ast.parse(content)
                if (
                    tree.body
                    and isinstance(tree.body[0], ast.Expr)
                    and isinstance(tree.body[0].value, ast.Constant)
                    and isinstance(tree.body[0].value.value, str)
                ):
                    docstring = tree.body[0].value.value.strip()
                    # Return first line of docstring
                    return docstring.split("\n")[0][:100]
            except (SyntaxError, ValueError):
                self.logger.debug(
                    "Could not parse docstring of %s", file_path, exc_info=True
                )

            # Fallback: look for comments at the top
            lines = content.split("\n")
            for line in lines[:10]:  # Check first 10 lines
                line = line.strip()
                if line.startswith("#") and len(line) > 5:
                    return line[1:].strip()[:100]

        except (OSError, UnicodeError):
            # ERR: non-fatal — description fallback returns default; non-critical
            self.logger.debug(
                "Could not read description from %s", file_path, exc_info=True
            )
        return ""

    def create_program_button(
        self, name: str, description: str, file_path: str, category: str
    ):
        """Create a button for an individual program"""
        frame = self._card_frame(token('button_primary'), 120)

        layout = QVBoxLayout(frame)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(8)

        # Program button
        button = QPushButton(name)
        button.setAccessibleName(name)
        button.setMinimumHeight(44)
        button.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {token('button_primary')};
                color: white;
                font: bold 12pt "Segoe UI";
                border: none;
                padding: 10px;
                border-radius: 6px;
                min-height: 40px;
            }}
            QPushButton:hover {{
                background-color: {token('button_primary')};
            }}
            QPushButton:pressed {{
                background-color: {token('color_navy_dark')};
            }}
        """
        )
        button.clicked.connect(lambda: self.launch_program(name, file_path, category))
        layout.addWidget(button)

        # Description
        desc_label = QLabel(description)
        desc_label.setWordWrap(True)
        desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc_label.setStyleSheet(
            f"""

            color: {token('text_muted')};
            font-weight: normal;
        """
        )
        font_tokens.bind(desc_label, "font.body")
        layout.addWidget(desc_label)

        return frame

    def clear_programs_layout(self):
        """Clear all widgets from the programs layout"""
        while self.programs_layout.count():
            child = self.programs_layout.takeAt(0)
            widget = child.widget() if child is not None else None
            if widget is not None:
                widget.deleteLater()

    def show_categories(self):
        """Show the categories view and hide programs view"""
        self.programs_container.setVisible(False)
        # Show categories container
        self._set_categories_visible(True)

    def extract_tables(self):
        """Choose table options within the main PDF workflow."""
        from src.tools.pdf_tools.dialogs.extraction_parameter_dialogs import (
            PDFTableExtractionDialog,
        )

        if self._table_task is not None and self._table_task.job is not None:
            return
        dialog = PDFTableExtractionDialog(self)
        dialog.input_file = self.state_manager.current_file or ""
        dialog.input_edit.setText(dialog.input_file)
        dialog.auto_generate_output()
        if dialog.exec_() == dialog.Accepted:
            self.start_table_extraction(dialog.get_input_file(), dialog.get_output_location(),
                                        dialog.get_extraction_options())

    def start_table_extraction(self, input_file, output_dir, options=None):
        from src.tools.pdf_tools.table_extraction_task import TableExtractionTask

        if self._table_task is None:
            self._table_task = TableExtractionTask(self)
        return self._table_task.extract(input_file, output_dir, options)

    def launch_program(self, name: str, file_path: str, category: str):
        """Launch the selected PDF program"""
        if (
            not self.state_manager.current_file
        ):  # ERR: non-fatal — surfaced via status_label; no PDF loaded
            self.status_label.setText(_PDFStrings.ERR_NO_FILE)
            return

        if Path(file_path).name == "extract_tables_camelot.py":
            self.extract_tables()
            return

        if Path(file_path).name == "split.py":
            self.open_split_window(self.state_manager.current_file)
            return

        try:
            # Update status
            self.status_label.setText(f"Launching {name}...")

            # Try to execute the program
            import subprocess
            import sys

            # Run the program with the current PDF file as argument; make the
            # project importable and keep stderr so a start-up crash (e.g. a
            # missing optional dependency) is reported instead of "Launched".
            cmd = [sys.executable, file_path, self.state_manager.current_file]
            env = dict(os.environ)
            project_root = str(Path(__file__).resolve().parents[4])
            env["PYTHONPATH"] = os.pathsep.join(
                p for p in (project_root, env.get("PYTHONPATH", "")) if p
            )
            fd, stderr_log = tempfile.mkstemp(prefix="coreinator-pdf-", suffix=".log")
            with os.fdopen(fd, "wb") as stderr_file:
                process = subprocess.Popen(
                    cmd,
                    cwd=os.path.dirname(file_path),
                    env=env,
                    stderr=stderr_file,
                )

            self.status_label.setText(f"Starting {name}...")
            QTimer.singleShot(
                _STARTUP_CHECK_MS,
                lambda: self._check_program_started(name, process, stderr_log),
            )

            # Log the operation
            self.state_manager.save_operation_state(
                category,
                f"launch_{name}",
                {
                    "program_path": file_path,
                    "pdf_file": self.state_manager.current_file,
                },
            )

        except Exception:  # ERR: non-fatal — surfaced via status_label
            self._logger.exception(f"Error launching program '{name}'")
            self.status_label.setText(
                f"Could not launch {name}. See Help > Logs for details."
            )

    def _check_program_started(self, name: str, process: Any, stderr_log: str) -> None:
        """Report whether a launched program survived its start-up."""
        returncode = process.poll()
        if returncode is None or returncode == 0:
            self.status_label.setText(f"Launched {name}")
            return
        reason = ""
        try:
            with open(stderr_log, encoding="utf-8", errors="replace") as fh:
                lines = fh.read().strip().splitlines()
            reason = lines[-1] if lines else ""
        except OSError:
            pass
        finally:
            with contextlib.suppress(OSError):
                os.remove(stderr_log)
        message = f"{name} could not start" + (f": {reason}" if reason else f" (exit code {returncode})")
        self._logger.warning("%s", message)
        self.status_label.setText(message)

    def open_split_window(self, pdf_path: str | None) -> QWidget | None:
        """Open the PDF Split window in-process with *pdf_path* preloaded."""
        try:
            from src.tools.pdf_tools.pdf_basic_operations.split import SplitUI
        except Exception as exc:  # ERR: non-fatal — surfaced via status_label
            self._logger.exception("Could not load the PDF Split program")
            self.status_label.setText(f"Split is unavailable: {exc}")
            return None
        window = SplitUI(initial_file=pdf_path, show=False)
        window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._program_windows.append(window)
        window.destroyed.connect(
            lambda *_: self._program_windows.remove(window)
            if window in self._program_windows else None
        )
        window.show()
        self.status_label.setText("Opened Split")
        return window

    def _darken_color(self, hex_color: str, factor: float = 0.1) -> str:
        """Darken a hex color by a given factor"""
        # Remove # if present
        hex_color = hex_color.lstrip("#")

        # Convert to RGB
        r = int(hex_color[0:2], 16)
        g = int(hex_color[2:4], 16)
        b = int(hex_color[4:6], 16)

        # Darken
        r = max(0, int(r * (1 - factor)))
        g = max(0, int(g * (1 - factor)))
        b = max(0, int(b * (1 - factor)))

        # Convert back to hex
        return f"#{r:02x}{g:02x}{b:02x}"

    def create_status_section(self):
        """Create the status section with progress and information"""
        status_frame = QFrame()
        status_frame.setFrameStyle(QFrame.StyledPanel)
        status_frame.setStyleSheet(
            f"""
            QFrame {{
                background-color: {token('dialog_background')};
                border: 1px solid {token('border_light')};
                border-radius: 8px;
                padding: 10px;
            }}
        """
        )

        status_layout = QHBoxLayout(status_frame)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setStyleSheet(
            f"""
            QProgressBar {{
                border: 1px solid {token('border_light')};
                border-radius: 4px;
                text-align: center;
                background-color: {token('dialog_background')};
                height: 20px;
            }}
            QProgressBar::chunk {{
                background-color: {token('button_primary')};
                border-radius: 3px;
            }}
        """
        )
        status_layout.addWidget(self.progress_bar)

        # Status label
        self.status_label = _ui_widget(QLabel, 'Legacy.s5fa7aac5375c5815', 'setText')
        self.status_label.setStyleSheet(
            f"font-weight: bold; color: {token('text_secondary')};"
        )
        status_layout.addWidget(self.status_label)

        self.main_layout.addWidget(status_frame)

    def apply_enhanced_styling(self):
        """Apply enhanced styling consistent with coreinator hub"""
        self.setStyleSheet(
            f"""
            QWidget {{
                background-color: {token('window_background')};

            }}
            QGroupBox {{
                font-weight: bold;
                border: 2px solid {token('border_light')};
                border-radius: 8px;
                margin-top: 10px;
                padding-top: 10px;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }}
        """
        )
        font_tokens.bind(self, "font.body")

    def setup_connections(self):
        """Setup signal connections and event handlers"""
        # Setup performance monitoring timer (if needed)

    def select_pdf_file(self):
        """Open file dialog to select a PDF file"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select PDF File", "", "PDF Files (*.pdf);;All Files (*)"
        )

        if file_path:
            if self.state_manager.set_current_file(file_path):
                self.current_file_label.setText(os.path.basename(file_path))
                self.current_file_label.setToolTip(file_path)
                self.file_selected.emit(file_path)
                self.status_label.setText(
                    f"File selected: {os.path.basename(file_path)}"
                )
            else:
                Modal(
                    "Invalid File", "Please select a valid PDF file.", ["OK"], self
                ).exec_()

    def show_recent_files(self):
        """Show recent files menu"""
        if not self.state_manager.recent_files:
            Modal(
                "Recent Files", "No recent files available.", ["OK"], self
            ).exec_()
            return

        # Create a simple dialog with recent files
        from PyQt5.QtWidgets import QDialog, QDialogButtonBox, QListWidget

        dialog = QDialog(self)
        _ui_bind(dialog, 'setWindowTitle', 'Legacy.s46a0a51c6c005e8a')
        dialog.setModal(True)
        dialog.resize(400, 300)

        layout = QVBoxLayout(dialog)

        file_list = QListWidget()
        _ui_bind(file_list, 'setAccessibleName', 'Legacy.sb29724f35ef1bc57')
        for file_path in self.state_manager.recent_files:
            if os.path.exists(file_path):
                file_list.addItem(f"{os.path.basename(file_path)} - {file_path}")

        layout.addWidget(file_list)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        current_item = file_list.currentItem()
        if dialog.exec_() == QDialog.Accepted and current_item is not None:
            selected_text = current_item.text()
            file_path = selected_text.split(" - ", 1)[1]
            if self.state_manager.set_current_file(file_path):
                self.current_file_label.setText(os.path.basename(file_path))
                self.current_file_label.setToolTip(file_path)
                self.file_selected.emit(file_path)

    def clear_cache(self):
        """Clear operation cache and temporary data"""
        self.state_manager.shared_data.clear()
        self.status_label.setText("Cache cleared")
        ToastNotification(self).show_message(
            "Operation cache and temporary data have been cleared.", "success"
        )


if __name__ == "__main__":
    """Test the enhanced PDF tools widget"""
    import sys

    from PyQt5.QtWidgets import QApplication, QMainWindow

    app = QApplication(sys.argv)

    # Create test window
    window = QMainWindow()
    _ui_bind(window, 'setWindowTitle', 'Legacy.s4aef30658a21c96e')
    window.setGeometry(200, 200, 1000, 800)

    # Create and set the PDF tools widget
    pdf_widget = EnhancedPDFToolsWidget()
    window.setCentralWidget(pdf_widget)

    window.show()
    sys.exit(app.exec_())
