#!/usr/bin/env python3
"""
Office Metadata Editor Tool for coreinator

A comprehensive office document metadata viewing and editing utility.
"""
import json
import logging
import os
import sys
from datetime import datetime
from typing import TYPE_CHECKING, Any

from src.core.clock import local_fromtimestamp, local_now
from src.gui.scroll_layout import make_central_widget_scrollable
from src.rfu import font_tokens
from src.rfu.localization import bind_literal as _ui_bind
from src.rfu.localization import localized_widget as _ui_widget
from src.tools.metadata.office_metadata.edit_dialog import MetadataEditDialog
from src.tools.metadata.office_metadata.ooxml_properties import (
    OLE_EXTENSIONS,
    OOXML_EXTENSIONS,
    OfficeMetadataError,
    PropertyUpdate,
    WriteResult,
    read_ole_properties,
    read_ooxml_properties,
    write_ooxml_properties,
)

try:
    from PyQt5.QtCore import Qt, QThread, pyqtSignal
    from PyQt5.QtWidgets import (
        QAbstractScrollArea,
        QApplication,
        QCheckBox,
        QDialog,
        QFileDialog,
        QGridLayout,
        QGroupBox,
        QLabel,
        QMessageBox,
        QSplitter,
        QTableWidget,
        QTableWidgetItem,
        QTabWidget,
        QTreeWidget,
        QTreeWidgetItem,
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

logger = logging.getLogger(__name__)

# Import StandardWindow for menu integration
if TYPE_CHECKING:
    from src.gui.standard_window import StandardWindow
else:
    try:
        from src.gui.standard_window import StandardWindow
    except ImportError:
        # Fallback for standalone execution
        from PyQt5.QtWidgets import QMainWindow, QStatusBar

        class StandardWindow(QMainWindow):
            def __init__(self, title="", window_type="utility"):
                super().__init__()
                self.setWindowTitle(title)
                self.central_widget = QWidget()
                self.setCentralWidget(self.central_widget)
                self.main_layout = QVBoxLayout(self.central_widget)
                self.setStatusBar(QStatusBar())

            def show_status_message(self, message, timeout=3000):
                status_bar = self.statusBar()
                if status_bar:
                    status_bar.showMessage(message, timeout)

            def show_error_dialog(self, title, message):
                QMessageBox.critical(self, title, message)

            def show_info_dialog(self, title, message):
                QMessageBox.information(self, title, message)

            def show_warning_dialog(self, title, message):
                QMessageBox.warning(self, title, message)

            def create_header(self, text):
                """Create a standard header label."""
                header = QLabel(text)
                header.setStyleSheet(
                    """
                    QLabel {

                        font-weight: bold;
                        padding: 10px;
                        margin-bottom: 10px;
                    }
                """
                )
                font_tokens.bind(header, "font.toolHeader")
                return header

            def get_file_path(self, title="Select File", file_filter="All Files (*)"):
                return QFileDialog.getOpenFileName(self, title, "", file_filter)[0]

            def get_save_file_path(
                self, title="Save File", file_filter="All Files (*)"
            ):
                return QFileDialog.getSaveFileName(self, title, "", file_filter)[0]

            def get_directory_path(self, title="Select Directory"):
                return QFileDialog.getExistingDirectory(self, title)


class OfficeMetadataWorker(QThread):
    """Worker thread for office metadata operations."""

    progress_updated = pyqtSignal(int)
    file_processed = pyqtSignal(str, dict)  # file_path, metadata
    finished = pyqtSignal()
    error_occurred = pyqtSignal(str)

    def __init__(self, files, operation, metadata_updates=None):
        super().__init__()
        self.files = files
        self.operation = operation
        self.metadata_updates = metadata_updates or {}
        self.is_cancelled = False
        self.write_results: list[WriteResult] = []
        self.failures: list[str] = []

    def run(self):
        """Execute metadata operation."""
        try:
            total_files = len(self.files)

            for i, file_path in enumerate(self.files):
                if self.is_cancelled:
                    break

                try:
                    if self.operation == "read":
                        metadata = self.read_metadata(file_path)
                        self.file_processed.emit(file_path, metadata)
                    elif self.operation == "write":
                        self.write_metadata(file_path, self.metadata_updates)
                        metadata = self.read_metadata(file_path)
                        self.file_processed.emit(file_path, metadata)

                except OfficeMetadataError as e:  # expected, user-facing failure
                    logger.warning("Could not process %s: %s", file_path, e)
                    self.failures.append(file_path)
                    self.error_occurred.emit(f"{os.path.basename(file_path)}: {e!s}")
                except Exception as e:  # per-file boundary: report and continue
                    logger.exception("Error processing %s", file_path)
                    self.failures.append(file_path)
                    error_msg = f"Error processing {file_path}: {e!s}"
                    self.error_occurred.emit(error_msg)

                progress = int((i + 1) / total_files * 100)
                self.progress_updated.emit(progress)

            self.finished.emit()

        except Exception as e:  # worker-thread boundary
            logger.exception("Office metadata worker failed")
            self.error_occurred.emit(f"Worker error: {e!s}")

    def read_metadata(self, file_path) -> dict[str, Any]:
        """Read metadata from office document."""
        metadata: dict[str, Any] = {
            "file_info": {},
            "document_properties": {},
            "custom_properties": {},
            "built_in_properties": {},
            "error": None,
        }

        try:
            # Basic file information
            stat_info = os.stat(file_path)
            metadata["file_info"] = {
                "filename": os.path.basename(file_path),
                "filepath": file_path,
                "size": stat_info.st_size,
                "modified": local_fromtimestamp(stat_info.st_mtime).isoformat(),
                "created": local_fromtimestamp(stat_info.st_ctime).isoformat(),
                "extension": os.path.splitext(file_path)[1].lower(),
            }

            # Try to extract office document metadata
            file_ext = os.path.splitext(file_path)[1].lower()

            if file_ext in [".docx", ".xlsx", ".pptx"]:
                metadata.update(self.read_ooxml_metadata(file_path))
            elif file_ext in [".doc", ".xls", ".ppt"]:
                metadata.update(self.read_ole_metadata(file_path))
            elif file_ext == ".pdf":
                metadata.update(self.read_pdf_metadata(file_path))
            else:
                metadata["error"] = f"Unsupported file format: {file_ext}"

        except Exception as e:  # surfaced via metadata["error"]
            logger.debug("File access error for %s", file_path, exc_info=True)
            metadata["error"] = f"File access error: {e!s}"

        return metadata

    def read_ooxml_metadata(self, file_path) -> dict[str, Any]:
        """Read metadata from OOXML documents (docx, xlsx, pptx)."""
        metadata: dict[str, Any] = {
            "document_properties": {},
            "custom_properties": {},
            "built_in_properties": {},
        }

        try:
            import xml.etree.ElementTree as ET
            import zipfile

            with zipfile.ZipFile(file_path, "r") as zip_file:
                # Read core properties
                try:
                    core_xml = zip_file.read("docProps/core.xml")
                    root = ET.fromstring(core_xml)

                    # Define namespaces
                    namespaces = {
                        "cp": "http://schemas.openxmlformats.org/package/2006/metadata/core-properties",
                        "dc": "http://purl.org/dc/elements/1.1/",
                        "dcterms": "http://purl.org/dc/terms/",
                        "dcmitype": "http://purl.org/dc/dcmitype/",
                        "xsi": "http://www.w3.org/2001/XMLSchema-instance",
                    }

                    # Extract core properties
                    properties = {
                        "title": root.find(".//dc:title", namespaces),
                        "creator": root.find(".//dc:creator", namespaces),
                        "subject": root.find(".//dc:subject", namespaces),
                        "description": root.find(".//dc:description", namespaces),
                        "keywords": root.find(".//cp:keywords", namespaces),
                        "category": root.find(".//cp:category", namespaces),
                        "created": root.find(".//dcterms:created", namespaces),
                        "modified": root.find(".//dcterms:modified", namespaces),
                        "lastModifiedBy": root.find(".//cp:lastModifiedBy", namespaces),
                        "revision": root.find(".//cp:revision", namespaces),
                    }

                    for key, element in properties.items():
                        if element is not None and element.text:
                            metadata["built_in_properties"][key] = element.text

                except Exception as e:  # surfaced via metadata["error"]
                    logger.debug("Core properties error", exc_info=True)
                    metadata["error"] = f"Core properties error: {e!s}"

                # Read app properties
                try:
                    app_xml = zip_file.read("docProps/app.xml")
                    root = ET.fromstring(app_xml)

                    app_ns = {
                        "app": "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
                    }

                    app_properties = {
                        "application": root.find(".//app:Application", app_ns),
                        "appVersion": root.find(".//app:AppVersion", app_ns),
                        "company": root.find(".//app:Company", app_ns),
                        "manager": root.find(".//app:Manager", app_ns),
                        "totalTime": root.find(".//app:TotalTime", app_ns),
                        "pages": root.find(".//app:Pages", app_ns),
                        "words": root.find(".//app:Words", app_ns),
                        "characters": root.find(".//app:Characters", app_ns),
                        "lines": root.find(".//app:Lines", app_ns),
                        "paragraphs": root.find(".//app:Paragraphs", app_ns),
                    }

                    for key, element in app_properties.items():
                        if element is not None and element.text:
                            metadata["document_properties"][key] = element.text

                except Exception:
                    # App properties file might not exist
                    logger.debug("No readable app properties", exc_info=True)

                # Read custom properties
                try:
                    custom_xml = zip_file.read("docProps/custom.xml")
                    root = ET.fromstring(custom_xml)

                    custom_ns = {
                        "custom": "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
                    }

                    for prop in root.findall(".//custom:property", custom_ns):
                        name = prop.get("name")
                        value_elem = prop.find(".//*")
                        if name and value_elem is not None:
                            metadata["custom_properties"][name] = value_elem.text or ""

                except Exception:
                    # Custom properties file might not exist
                    logger.debug("No readable custom properties", exc_info=True)

        except Exception as e:  # surfaced via metadata["error"]
            logger.debug("OOXML parsing error", exc_info=True)
            metadata["error"] = f"OOXML parsing error: {e!s}"

        return metadata

    def read_ole_metadata(self, file_path) -> dict[str, Any]:
        """Read summary properties of legacy OLE documents (doc, xls, ppt).

        Uses the optional ``olefile`` package; without it the result carries an
        honest "install olefile" error instead of properties.
        """
        return read_ole_properties(file_path)

    def read_pdf_metadata(self, file_path) -> dict[str, Any]:
        """Read metadata from PDF documents."""
        metadata: dict[str, Any] = {
            "document_properties": {},
            "custom_properties": {},
            "built_in_properties": {},
        }

        try:
            # Basic PDF metadata extraction without external libraries
            with open(file_path, "rb") as f:
                content = f.read(1024)  # Read first 1KB
                if b"%PDF" in content:
                    metadata["document_properties"]["format"] = "PDF"
                    metadata["document_properties"][
                        "note"
                    ] = "PDF metadata extraction requires PyPDF2 or similar library"
                else:
                    metadata["error"] = "Not a valid PDF file"

        except OSError as e:
            metadata["error"] = f"PDF reading error: {e!s}"

        return metadata

    def write_metadata(self, file_path, updates) -> WriteResult:
        """Write core/custom properties into a DOCX, XLSX or PPTX package.

        ``updates`` is ``{"core": {...}, "custom": {...}, "remove_custom": [...],
        "backup": bool}`` or a flat mapping of core keys.  The package is
        rewritten atomically and verified; legacy OLE and PDF files raise
        :class:`OfficeMetadataError` because editing them is not supported.
        """
        ext = os.path.splitext(file_path)[1].lower()
        if ext in OLE_EXTENSIONS:
            raise OfficeMetadataError(
                "Editing legacy .doc/.xls/.ppt files is not supported; "
                "save the document as DOCX/XLSX/PPTX first"
            )
        backup = bool(updates.get("backup", False))
        result = write_ooxml_properties(
            file_path, PropertyUpdate.from_mapping(updates), backup=backup
        )
        self.write_results.append(result)
        return result

    def cancel(self):
        """Cancel the operation."""
        self.is_cancelled = True


class OfficeMetaDataEditorGUI(StandardWindow):
    """Office Metadata Editor GUI."""

    def __init__(self):
        super().__init__()
        _ui_bind(self, 'setWindowTitle', 'Legacy.s518d5962c76ad2cb')
        self.worker = None
        self.selected_files = []
        self.current_metadata = {}
        self.init_ui()
        make_central_widget_scrollable(self)
        self._setup_menu_callbacks()

    def _setup_menu_callbacks(self):
        """Setup tool-specific menu callbacks."""
        if hasattr(self, "menu_manager"):
            # File menu callbacks
            self.menu_manager.register_callback(
                "new_metadata_session", self.new_metadata_session
            )
            self.menu_manager.register_callback(
                "save_file", self.save_metadata_settings
            )
            self.menu_manager.register_callback(
                "open_file", self.load_metadata_settings
            )
            self.menu_manager.register_callback("export_data", self.export_metadata)
            self.menu_manager.register_callback(
                "import_data", self.import_metadata_settings
            )
            self.menu_manager.register_callback(
                "print_document", self.print_metadata_report
            )

            # Edit menu callbacks
            self.menu_manager.register_callback("cut", self.cut_text)
            self.menu_manager.register_callback("copy", self.copy_text)
            self.menu_manager.register_callback("paste", self.paste_text)
            self.menu_manager.register_callback("select_all", self.select_all_text)
            self.menu_manager.register_callback("find", self.find_metadata)

            # View menu callbacks
            self.menu_manager.register_callback("zoom_in", self.zoom_in)
            self.menu_manager.register_callback("zoom_out", self.zoom_out)
            self.menu_manager.register_callback("zoom_reset", self.zoom_reset)

            # Tools menu callbacks
            self.menu_manager.register_callback(
                "show_options", self.show_metadata_options
            )
            self.menu_manager.register_callback(
                "batch_processing", self.show_batch_processing
            )
            self.menu_manager.register_callback(
                "document_analysis", self.analyze_documents
            )

            # Help menu callbacks
            self.menu_manager.register_callback("help_metadata", self.show_help)

    def init_ui(self):
        """Initialize the user interface."""
        self.setGeometry(100, 100, 1200, 800)

        # Use the main layout from StandardWindow
        layout = self.main_layout

        # Create header using StandardWindow method
        header_label = self.create_header("Office Document Metadata Editor")
        layout.addWidget(header_label)

        # Create main splitter
        # Side by side when the window is wide enough, stacked otherwise
        # (see _fit_splitter): both panels do not fit next to each other at
        # the 800px default width.
        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        main_splitter.setChildrenCollapsible(False)
        self.main_splitter = main_splitter
        layout.addWidget(main_splitter)

        # Left panel - File selection and controls
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)

        # File selection group
        selection_group = _ui_widget(QGroupBox, 'Legacy.saba0e17c23aebae4', 'setTitle')
        selection_layout = QGridLayout(selection_group)

        # File input
        selection_layout.addWidget(_ui_widget(QLabel, 'Legacy.se1a1abcfc47a58d9', 'setText'), 0, 0)
        self.files_edit = TextInput("Files", "Select office documents...")
        _ui_bind(self.files_edit, 'setAccessibleName', 'Legacy.sd39cbe35afb2e13b')
        self.files_edit.setReadOnly(True)
        selection_layout.addWidget(self.files_edit, 0, 1, 1, 3)

        # Browse buttons
        self.browse_files_button = _ui_widget(SecondaryButton, 'Legacy.sb8d0ac733055d758', 'setText')
        _ui_bind(self.browse_files_button, 'setAccessibleName', 'Legacy.sd880c3fe088be05a')
        self.browse_files_button.clicked.connect(self.browse_files)
        selection_layout.addWidget(self.browse_files_button, 1, 0, 1, 2)

        self.browse_folder_button = _ui_widget(SecondaryButton, 'Legacy.s28bbf5e4e8dc04d6', 'setText')
        _ui_bind(self.browse_folder_button, 'setAccessibleName', 'Legacy.s6556155f1285944b')
        self.browse_folder_button.clicked.connect(self.browse_folder)
        selection_layout.addWidget(self.browse_folder_button, 1, 2, 1, 2)

        # Options
        self.recursive_check = _ui_widget(QCheckBox, 'Legacy.s7fe3b250ab4b4940', 'setText')
        self.recursive_check.setChecked(False)
        _ui_bind(self.recursive_check, 'setAccessibleName', 'Legacy.s7fe3b250ab4b4940')
        self.recursive_check.setMinimumHeight(44)
        selection_layout.addWidget(self.recursive_check, 2, 0, 1, 4)

        # Supported formats info
        formats_label = _ui_widget(QLabel, 'Legacy.s0c0d2aaef2c0b55b', 'setText')
        formats_label.setStyleSheet(
            f"color: {token('text_secondary')}; "
        )
        font_tokens.bind(formats_label, "font.body")
        formats_label.setWordWrap(True)
        selection_layout.addWidget(formats_label, 3, 0, 1, 4)

        # Action buttons
        self.read_button = _ui_widget(PrimaryButton, 'Legacy.s59fb7cfbd558de24', 'setText')
        _ui_bind(self.read_button, 'setAccessibleName', 'Legacy.sc739b15d4f665cf3')
        self.read_button.clicked.connect(self.read_metadata)
        self.read_button.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {token('accent')};
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {token('button_primary_hover')};
            }}
        """
        )
        selection_layout.addWidget(self.read_button, 4, 0, 1, 2)

        self.edit_button = _ui_widget(SecondaryButton, 'Legacy.s7977534510c6f887', 'setText')
        _ui_bind(self.edit_button, 'setAccessibleName', 'Legacy.sa4ce10f7b6152582')
        self.edit_button.clicked.connect(self.edit_metadata)
        self.edit_button.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {token('semantic_warning')};
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {token('semantic_warning')};
            }}
        """
        )
        self.edit_button.setEnabled(False)
        selection_layout.addWidget(self.edit_button, 4, 2, 1, 2)

        left_layout.addWidget(selection_group)

        # Progress section
        progress_group = _ui_widget(QGroupBox, 'Legacy.s4664827f8e890192', 'setTitle')
        progress_layout = QVBoxLayout(progress_group)

        self.progress_bar = LoadingIndicator(parent=self, cancellable=False, message="Working...")
        progress_layout.addWidget(self.progress_bar)

        self.status_label = _ui_widget(QLabel, 'Legacy.s74325a97bd0cd095', 'setText')
        self.status_label.setWordWrap(True)
        progress_layout.addWidget(self.status_label)

        left_layout.addWidget(progress_group)

        # Quick actions group
        actions_group = _ui_widget(QGroupBox, 'Legacy.s2cc2b6f7f200e65c', 'setTitle')
        actions_layout = QVBoxLayout(actions_group)

        self.export_button = _ui_widget(SecondaryButton, 'Legacy.s7990616d86618452', 'setText')
        _ui_bind(self.export_button, 'setAccessibleName', 'Legacy.s87b997c9c29a0662')
        self.export_button.clicked.connect(self.export_metadata)
        self.export_button.setEnabled(False)
        actions_layout.addWidget(self.export_button)

        self.clear_button = _ui_widget(SecondaryButton, 'Legacy.s6b46cb7814332a7a', 'setText')
        _ui_bind(self.clear_button, 'setAccessibleName', 'Legacy.s9d613b6c8ecdca7d')
        self.clear_button.clicked.connect(self.clear_results)
        actions_layout.addWidget(self.clear_button)

        left_layout.addWidget(actions_group)

        main_splitter.addWidget(left_panel)

        # Right panel - Metadata display
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)

        # Metadata tabs
        self.metadata_tabs = QTabWidget()
        _ui_bind(self.metadata_tabs, 'setAccessibleName', 'Legacy.s841b0a5c37417183')

        # File list tab
        self.file_list_tab = QWidget()
        file_list_layout = QVBoxLayout(self.file_list_tab)

        file_list_layout.addWidget(_ui_widget(QLabel, 'Legacy.s9aa6a8548e908a67', 'setText'))
        self.file_tree = QTreeWidget()
        _ui_bind(self.file_tree, 'setAccessibleName', 'Legacy.s845c16c21af9aaf7')
        self.file_tree.setHeaderLabels(["Filename", "Type", "Size", "Modified"])
        self.file_tree.itemClicked.connect(self.show_file_metadata)
        file_list_layout.addWidget(self.file_tree)

        self.metadata_tabs.addTab(self.file_list_tab, "Documents")

        # Built-in properties tab
        self.builtin_tab = QWidget()
        builtin_layout = QVBoxLayout(self.builtin_tab)

        builtin_layout.addWidget(_ui_widget(QLabel, 'Legacy.sb05d3bbb47a769f1', 'setText'))
        self.builtin_table = QTableWidget()
        _ui_bind(self.builtin_table, 'setAccessibleName', 'Legacy.se5864ab887b8c0c1')
        self.builtin_table.setColumnCount(2)
        self.builtin_table.setHorizontalHeaderLabels(["Property", "Value"])
        builtin_layout.addWidget(self.builtin_table)

        self.metadata_tabs.addTab(self.builtin_tab, "Built-in")

        # Document properties tab
        self.document_tab = QWidget()
        document_layout = QVBoxLayout(self.document_tab)

        document_layout.addWidget(_ui_widget(QLabel, 'Legacy.sb69928796aad235c', 'setText'))
        self.document_table = QTableWidget()
        _ui_bind(self.document_table, 'setAccessibleName', 'Legacy.s77d9e8a9ebb2551c')
        self.document_table.setColumnCount(2)
        self.document_table.setHorizontalHeaderLabels(["Property", "Value"])
        document_layout.addWidget(self.document_table)

        self.metadata_tabs.addTab(self.document_tab, "Document")

        # Custom properties tab
        self.custom_tab = QWidget()
        custom_layout = QVBoxLayout(self.custom_tab)

        custom_layout.addWidget(_ui_widget(QLabel, 'Legacy.sf29870b740a4b5b5', 'setText'))
        self.custom_table = QTableWidget()
        _ui_bind(self.custom_table, 'setAccessibleName', 'Legacy.sa0921105b152bc0f')
        self.custom_table.setColumnCount(2)
        self.custom_table.setHorizontalHeaderLabels(["Property", "Value"])
        custom_layout.addWidget(self.custom_table)

        self.metadata_tabs.addTab(self.custom_tab, "Custom")

        right_layout.addWidget(self.metadata_tabs)
        main_splitter.addWidget(right_panel)

        # Set splitter proportions
        main_splitter.setSizes([400, 800])
        self._fit_splitter()

    def _fit_splitter(self):
        """Stack the panels vertically when they do not fit side by side."""
        splitter = getattr(self, "main_splitter", None)
        if splitter is None:
            return
        central = self.centralWidget()
        viewport = central.viewport() if isinstance(central, QAbstractScrollArea) else None
        if viewport is not None:
            available = viewport.width()
        else:
            available = central.width() if central is not None else self.width()
        margins = self.main_layout.contentsMargins()
        available -= margins.left() + margins.right()
        count = splitter.count()
        needed = sum(self._panel_width(splitter.widget(i)) for i in range(count))
        needed += splitter.handleWidth() * max(count - 1, 0)
        orientation = Qt.Orientation.Horizontal if available >= needed else Qt.Orientation.Vertical
        if splitter.orientation() != orientation:
            splitter.setOrientation(orientation)

    @staticmethod
    def _panel_width(panel):
        """Width a panel needs with its controls and every tab label visible."""
        width = panel.minimumSizeHint().width()
        for tabs in panel.findChildren(QTabWidget):
            # A tab widget's minimum lets tabs scroll out of view; count the
            # whole tab bar plus the panel's and the tab frame's margins.
            margins = panel.layout().contentsMargins() if panel.layout() else None
            extra = (margins.left() + margins.right()) if margins else 0
            width = max(width, tabs.tabBar().sizeHint().width() + extra + 4)
        return width

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_splitter()

    def browse_files(self):
        """Browse for office document files."""
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Office Documents",
            "",
            "Office Files (*.docx *.xlsx *.pptx *.doc *.xls *.ppt *.pdf);;"
            "All Files (*.*)",
        )
        if files:
            self.selected_files = files
            self.files_edit.setText(f"{len(files)} document(s) selected")
            self.edit_button.setEnabled(True)

    def browse_folder(self):
        """Browse for folder containing office documents."""
        folder = QFileDialog.getExistingDirectory(
            self, "Select Folder with Office Documents"
        )
        if folder:
            office_extensions = {
                ".docx",
                ".xlsx",
                ".pptx",
                ".doc",
                ".xls",
                ".ppt",
                ".pdf",
            }
            files = []

            if self.recursive_check.isChecked():
                for root, dirs, filenames in os.walk(folder):
                    for filename in filenames:
                        if any(
                            filename.lower().endswith(ext) for ext in office_extensions
                        ):
                            files.append(os.path.join(root, filename))
            else:
                for filename in os.listdir(folder):
                    file_path = os.path.join(folder, filename)
                    if os.path.isfile(file_path) and any(
                        filename.lower().endswith(ext) for ext in office_extensions
                    ):
                        files.append(file_path)

            self.selected_files = files
            self.files_edit.setText(f"Folder: {folder} ({len(files)} documents)")
            self.edit_button.setEnabled(True)

    def read_metadata(self):
        """Read metadata from selected documents."""
        if not self.selected_files:
            QMessageBox.warning(
                self, "Warning", "Please select office documents first."
            )
            return

        self.start_operation("read")

    def edit_metadata(self):
        """Edit core and custom properties of the selected DOCX/XLSX/PPTX files."""
        if not self.selected_files:
            QMessageBox.warning(self, "Warning", "Please select office documents first.")
            return
        editable = [
            f for f in self.selected_files
            if os.path.splitext(f)[1].lower() in OOXML_EXTENSIONS
        ]
        skipped = [
            os.path.basename(f) for f in self.selected_files if f not in editable
        ]
        if not editable:
            QMessageBox.information(
                self,
                "Edit Metadata",
                "None of the selected documents can be edited. Only DOCX, XLSX and "
                "PPTX files are supported; legacy .doc/.xls/.ppt and PDF files are "
                "read-only.",
            )
            return
        core: dict[str, str] = {}
        custom: dict[str, str] = {}
        if len(editable) == 1:
            try:
                current = read_ooxml_properties(editable[0])
            except (OfficeMetadataError, OSError) as exc:
                QMessageBox.warning(
                    self, "Edit Metadata", f"Cannot edit {os.path.basename(editable[0])}: {exc}"
                )
                return
            core, custom = current["core"], current["custom"]
        dialog = self._create_edit_dialog(core, custom, len(editable), skipped)
        if dialog.exec_() != QDialog.Accepted:
            return
        updates: dict[str, Any] = dialog.updates()
        updates["backup"] = dialog.keep_backup()
        self.start_operation("write", updates, files=editable)

    def _create_edit_dialog(self, core, custom, count, skipped) -> MetadataEditDialog:
        return MetadataEditDialog(
            self, core=core, custom=custom, document_count=count, skipped=skipped
        )

    def start_operation(self, operation, updates=None, files=None):
        """Start metadata operation."""
        # Clear previous results
        self.clear_results()
        self._current_operation = operation

        # Setup UI for operation
        self.read_button.setEnabled(False)
        self.edit_button.setEnabled(False)
        self.progress_bar.show()
        self.progress_bar.set_progress(0)

        if operation == "read":
            self.status_label.setText("Reading document metadata...")
        else:
            self.status_label.setText("Updating document metadata...")

        # Start worker thread
        target_files = self.selected_files if files is None else files
        self.worker = OfficeMetadataWorker(target_files, operation, updates)
        self.worker.progress_updated.connect(self.update_progress)
        self.worker.file_processed.connect(self.add_result)
        self.worker.finished.connect(self.operation_finished)
        self.worker.error_occurred.connect(self.show_error)
        self.worker.start()

    def update_progress(self, value):
        """Update progress bar."""
        self.progress_bar.set_progress(value)

    def add_result(self, file_path, metadata):
        """Add metadata result to the display."""
        filename = os.path.basename(file_path)

        # Add to file tree
        item = QTreeWidgetItem()
        item.setText(0, filename)

        # Determine file type
        ext = os.path.splitext(file_path)[1].lower()
        type_map = {
            ".docx": "Word Document",
            ".doc": "Word Document (Legacy)",
            ".xlsx": "Excel Spreadsheet",
            ".xls": "Excel Spreadsheet (Legacy)",
            ".pptx": "PowerPoint Presentation",
            ".ppt": "PowerPoint (Legacy)",
            ".pdf": "PDF Document",
        }
        item.setText(1, type_map.get(ext, "Unknown"))

        # File size
        if metadata.get("file_info"):
            size = metadata["file_info"].get("size", 0)
            if size < 1024:
                size_str = f"{size} B"
            elif size < 1024 * 1024:
                size_str = f"{size / 1024:.1f} KB"
            else:
                size_str = f"{size / (1024 * 1024):.1f} MB"
            item.setText(2, size_str)

            # Modified date
            modified = metadata["file_info"].get("modified", "")
            if modified:
                try:
                    dt = datetime.fromisoformat(modified.replace("Z", "+00:00"))
                    item.setText(3, dt.strftime("%Y-%m-%d %H:%M"))
                except (ValueError, TypeError, AttributeError):
                    item.setText(3, "Unknown")

        item.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {"path": file_path, "metadata": metadata},
        )
        self.file_tree.addTopLevelItem(item)

        # Store metadata
        self.current_metadata[file_path] = metadata

    def operation_finished(self):
        """Handle operation completion."""
        self.read_button.setEnabled(True)
        self.edit_button.setEnabled(True)
        self.progress_bar.setVisible(False)

        count = self.file_tree.topLevelItemCount()
        worker = self.worker
        if getattr(self, "_current_operation", "read") == "write" and worker is not None:
            written = list(getattr(worker, "write_results", []) or [])
            total = len(getattr(worker, "files", []) or [])
            text = f"Updated {len(written)} of {total} documents"
            backups = [r.backup for r in written if getattr(r, "backup", None)]
            if backups:
                text += f" ({len(backups)} backup copies kept as .bak)"
            self.status_label.setText(text)
        else:
            self.status_label.setText(f"Completed - {count} documents processed")

        # Enable action buttons
        self.export_button.setEnabled(True)

        if self.worker:
            self.worker.deleteLater()
            self.worker = None

    def show_error(self, error_message):
        """Show error message."""
        QMessageBox.warning(self, "Error", error_message)

    def show_file_metadata(self, item):
        """Show detailed metadata for selected file."""
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if data and "metadata" in data:
            metadata = data["metadata"]

            # Update built-in properties table
            self.builtin_table.setRowCount(0)
            if "built_in_properties" in metadata:
                for key, value in metadata["built_in_properties"].items():
                    row = self.builtin_table.rowCount()
                    self.builtin_table.insertRow(row)
                    self.builtin_table.setItem(row, 0, QTableWidgetItem(key))
                    self.builtin_table.setItem(row, 1, QTableWidgetItem(str(value)))

            # Update document properties table
            self.document_table.setRowCount(0)
            if "document_properties" in metadata:
                for key, value in metadata["document_properties"].items():
                    row = self.document_table.rowCount()
                    self.document_table.insertRow(row)
                    self.document_table.setItem(row, 0, QTableWidgetItem(key))
                    self.document_table.setItem(row, 1, QTableWidgetItem(str(value)))

            # Update custom properties table
            self.custom_table.setRowCount(0)
            if "custom_properties" in metadata:
                for key, value in metadata["custom_properties"].items():
                    row = self.custom_table.rowCount()
                    self.custom_table.insertRow(row)
                    self.custom_table.setItem(row, 0, QTableWidgetItem(key))
                    self.custom_table.setItem(row, 1, QTableWidgetItem(str(value)))

            # Resize table columns
            for table in [
                self.builtin_table,
                self.document_table,
                self.custom_table,
            ]:
                table.resizeColumnsToContents()

    def export_metadata(self):
        """Export metadata to file."""
        if not self.current_metadata:
            QMessageBox.warning(self, "Warning", "No metadata to export.")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Office Metadata",
            "office_metadata.json",
            "JSON Files (*.json);;Text Files (*.txt);;All Files (*.*)",
        )

        if file_path:
            try:
                with open(file_path, "w") as f:
                    if file_path.endswith(".json"):
                        json.dump(self.current_metadata, f, indent=2, default=str)
                    else:
                        f.write("Office Document Metadata Export\n")
                        f.write("=" * 50 + "\n\n")

                        for (
                            file_path,
                            metadata,
                        ) in self.current_metadata.items():
                            f.write(f"Document: {file_path}\n")
                            f.write("-" * 30 + "\n")
                            f.write(json.dumps(metadata, indent=2, default=str))
                            f.write("\n\n")

                QMessageBox.information(
                    self, "Success", "Metadata exported successfully."
                )

            except Exception as e:  # GUI slot boundary
                logger.exception("Failed to export metadata")
                QMessageBox.warning(self, "Error", f"Failed to export metadata: {e}")

    def clear_results(self):
        """Clear all results."""
        self.file_tree.clear()
        self.builtin_table.setRowCount(0)
        self.document_table.setRowCount(0)
        self.custom_table.setRowCount(0)
        self.current_metadata.clear()
        self.status_label.setText("Ready to process office documents")

        # Disable action buttons
        self.export_button.setEnabled(False)

    def new_metadata_session(self):
        """Start a new metadata editing session."""
        self.clear_results()
        self.selected_files = []
        self.files_edit.clear()
        self.show_status_message("New metadata session started")

    def save_metadata_settings(self):
        """Save current metadata settings to file."""
        settings = {
            "selected_files": self.selected_files,
            "recursive_search": self.recursive_check.isChecked(),
            "timestamp": local_now().isoformat(),
        }

        file_path = self.get_save_file_path(
            "Save Metadata Settings", "JSON Files (*.json);;All Files (*)"
        )

        if file_path:
            try:
                with open(file_path, "w") as f:
                    json.dump(settings, f, indent=2)
                self.show_info_dialog(
                    "Settings Saved", f"Metadata settings saved to {file_path}"
                )
            except Exception as e:  # GUI slot boundary
                logger.exception("Failed to save metadata settings")
                self.show_error_dialog(
                    "Save Error", f"Failed to save settings: {e!s}"
                )

    def load_metadata_settings(self):
        """Load metadata settings from file."""
        file_path = self.get_file_path(
            "Load Metadata Settings", "JSON Files (*.json);;All Files (*)"
        )

        if file_path:
            try:
                with open(file_path, "r") as f:
                    settings = json.load(f)

                self.selected_files = settings.get("selected_files", [])
                self.recursive_check.setChecked(settings.get("recursive_search", False))

                if self.selected_files:
                    self.files_edit.setText(
                        f"{len(self.selected_files)} document(s) loaded"
                    )
                    self.edit_button.setEnabled(True)

                self.show_info_dialog(
                    "Settings Loaded",
                    f"Metadata settings loaded from {file_path}",
                )
            except Exception as e:  # GUI slot boundary
                logger.exception("Failed to load metadata settings")
                self.show_error_dialog(
                    "Load Error", f"Failed to load settings: {e!s}"
                )

    def import_metadata_settings(self):
        """Import metadata from external source."""
        self.show_info_dialog(
            "Import Metadata",
            "Metadata import functionality will be implemented.",
        )

    def print_metadata_report(self):
        """Print metadata analysis report."""
        self.show_info_dialog(
            "Print Report",
            "Metadata report printing functionality will be implemented.",
        )

    def cut_text(self):
        """Cut text from focused widget."""
        focused = QApplication.focusWidget()
        if focused and hasattr(focused, "cut"):
            focused.cut()

    def copy_text(self):
        """Copy text from focused widget."""
        focused = QApplication.focusWidget()
        if focused and hasattr(focused, "copy"):
            focused.copy()

    def paste_text(self):
        """Paste text to focused widget."""
        focused = QApplication.focusWidget()
        if focused and hasattr(focused, "paste"):
            focused.paste()

    def select_all_text(self):
        """Select all text in focused widget."""
        focused = QApplication.focusWidget()
        if focused and hasattr(focused, "selectAll"):
            focused.selectAll()

    def find_metadata(self):
        """Find text in metadata."""
        self.show_info_dialog(
            "Find in Metadata", "Find functionality will be implemented."
        )

    def zoom_in(self):
        """Increase interface zoom level."""
        self.show_status_message("Zoom in functionality not applicable")

    def zoom_out(self):
        """Decrease interface zoom level."""
        self.show_status_message("Zoom out functionality not applicable")

    def zoom_reset(self):
        """Reset interface zoom level."""
        self.show_status_message("Zoom reset functionality not applicable")

    def show_metadata_options(self):
        """Show metadata-specific options dialog."""
        self.show_info_dialog(
            "Metadata Options",
            "Metadata processing options:\n\n"
            "• Supported file formats\n"
            "• Extraction depth settings\n"
            "• Custom property handling\n"
            "• Export format preferences\n\n"
            "Advanced options coming soon!",
        )

    def show_batch_processing(self):
        """Show batch processing dialog."""
        self.show_info_dialog(
            "Batch Processing",
            "Batch metadata processing functionality will be implemented.",
        )

    def analyze_documents(self):
        """Analyze document structure and metadata."""
        if not self.selected_files:
            self.show_warning_dialog(
                "No Documents Selected", "Please select documents to analyze."
            )
            return

        self.show_info_dialog(
            "Document Analysis",
            f"Analyzing {len(self.selected_files)} document(s)...\n\n"
            "Analysis includes:\n"
            "• File format validation\n"
            "• Metadata completeness\n"
            "• Property consistency\n"
            "• Security attributes",
        )

    def show_help(self):
        """Show help dialog for Office Metadata Editor."""
        help_text = """
        <h2>Office Metadata Editor - Help</h2>

        <h3>Overview:</h3>
        <p>The Office Metadata Editor reads document properties and edits the
        core and custom properties of DOCX, XLSX and PPTX files.</p>

        <h3>Supported Formats:</h3>
        <ul>
        <li><b>DOCX, XLSX, PPTX:</b> read and edit (title, subject, author,
        keywords, description, category, last modified by, custom properties).
        Files are rewritten atomically; a .bak copy is kept if you ask for one.</li>
        <li><b>DOC, XLS, PPT:</b> read only, and only when the optional
        <i>olefile</i> package is installed. Editing is not supported.</li>
        <li><b>PDF:</b> format check only</li>
        </ul>

        <h3>Features:</h3>
        <ul>
        <li><b>Batch Processing:</b> Analyze multiple documents at once</li>
        <li><b>Export Options:</b> Save metadata to JSON or text files</li>
        <li><b>Property Types:</b> Built-in, document, and custom properties</li>
        <li><b>Search:</b> Recursive folder scanning</li>
        </ul>

        <h3>Usage:</h3>
        <ol>
        <li>Select documents or folders using Browse buttons</li>
        <li>Click "Read Metadata" to analyze documents</li>
        <li>View results in the tabbed interface</li>
        <li>Click "Edit Metadata" to change properties of DOCX/XLSX/PPTX files</li>
        <li>Export results using the Export button</li>
        </ol>

        <h3>Keyboard Shortcuts:</h3>
        <ul>
        <li><b>Ctrl+O:</b> Open documents</li>
        <li><b>Ctrl+S:</b> Save settings</li>
        <li><b>Ctrl+E:</b> Export metadata</li>
        <li><b>F5:</b> Refresh view</li>
        <li><b>F1:</b> Show this help</li>
        </ul>
        """

        QMessageBox.information(self, "Office Metadata Editor Help", help_text)

    def closeEvent(self, event):
        """Handle window close event."""
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait()
        super().closeEvent(event)


def main():
    """Main function for standalone execution."""
    app = QApplication(sys.argv)
    window = OfficeMetaDataEditorGUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
