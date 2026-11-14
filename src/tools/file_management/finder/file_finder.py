import contextlib
import datetime
import logging
import os
import pathlib
import subprocess
import sys
from pathlib import Path
from typing import Any

from src.gui import menu_surfaces
from src.rfu.localization import bind_literal as _ui_bind
from src.rfu.localization import localized_widget as _ui_widget

chardet: Any
docx: Any
PyPDF2: Any

try:
    import chardet
except ImportError:  # pragma: no cover - graceful runtime fallback
    chardet = None

try:
    import docx
except ImportError:  # pragma: no cover - graceful runtime fallback
    docx = None

try:
    import PyPDF2
except ImportError:  # pragma: no cover - graceful runtime fallback
    PyPDF2 = None
from PyQt5 import uic
from PyQt5.QtCore import QDate, QModelIndex, QObject, QThread, pyqtSignal
from PyQt5.QtGui import (
    QDragEnterEvent,
    QDropEvent,
    QStandardItem,
    QStandardItemModel,
)
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QHeaderView,
    QMenu,
)

from src.core.clock import local_date_fromtimestamp, local_fromtimestamp
from src.core.guardian import register_gui_component
from src.gui.telemetry import emit_telemetry
from src.rfu.ui_strings import FileFinder as _FileFinderStrings

from ....gui.common.base_window import BaseWindow
from ....gui.common.dialogs import get_existing_directory, show_error_dialog
from ....gui.common.widgets import ProgressWidget
from ....log_manager import get_log_manager

logger = logging.getLogger(__name__)

# CP: component replacement flag kept for compatibility (components always ship).
_CP_AVAILABLE = True


def _emit_telemetry(event_type, **kw):
    """TEL: forward telemetry events to the shared emitter."""
    emit_telemetry(event_type, **kw)


# File-type filters.  "All Files" only applies when no specific type is ticked.
OFFICE_EXTENSIONS = ("doc", "docx", "xls", "xlsx", "ppt", "pptx")
MEDIA_EXTENSIONS = ("mp3", "mp4", "avi", "mkv", "jpg", "png", "gif")

# Content search bounds: files larger than this are skipped, and files that
# look binary (NUL byte in the first block) are only searched when a document
# reader exists for them (.docx, .pdf).
CONTENT_SEARCH_MAX_BYTES = 10 * 1024 * 1024
_BINARY_SNIFF_BYTES = 8192


def _decode_text(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="ignore")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    if chardet is not None:
        detected = chardet.detect(raw[:65536]).get("encoding")
        if detected:
            try:
                return raw.decode(detected, errors="ignore")
            except LookupError:
                pass
    return raw.decode("latin-1", errors="ignore")


def file_contains_text(
    file_path: str, search_text: str, max_bytes: int = CONTENT_SEARCH_MAX_BYTES
) -> bool:
    """Return True when *file_path*'s text content contains *search_text*.

    Case-insensitive.  Plain-text files of any extension are searched; .docx
    and .pdf are searched through their optional readers; other binary files
    and files above *max_bytes* are skipped (False).  Never raises.
    """
    needle = search_text.casefold()
    if not needle:
        return True
    try:
        if os.path.getsize(file_path) > max_bytes:
            return False
        suffix = pathlib.Path(file_path).suffix.lower()
        if suffix == ".docx":
            if docx is None:
                return False
            document = docx.Document(file_path)
            text = "\n".join(p.text for p in document.paragraphs)
            return needle in text.casefold()
        if suffix == ".pdf":
            if PyPDF2 is None:
                return False
            with open(file_path, "rb") as fh:
                reader = PyPDF2.PdfReader(fh)
                text = "\n".join((page.extract_text() or "") for page in reader.pages)
            return needle in text.casefold()
        with open(file_path, "rb") as fh:
            raw = fh.read(max_bytes + 1)
        head = raw[:_BINARY_SNIFF_BYTES]
        if b"\x00" in head and not head.startswith((b"\xff\xfe", b"\xfe\xff")):
            return False  # binary file without a text reader
        return needle in _decode_text(raw).casefold()
    except Exception:  # ERR: non-fatal — unreadable file is simply not a match
        logger.debug("Content search skipped %s", file_path, exc_info=True)
        return False


def selected_extensions(office: bool, media: bool, all_files: bool) -> list[str] | None:
    """Extensions to match, or ``None`` for "any type".

    Specific type boxes win over "All Files", so ticking Office narrows the
    search even if "All Files" is still ticked.
    """
    extensions: list[str] = []
    if office:
        extensions.extend(OFFICE_EXTENSIONS)
    if media:
        extensions.extend(MEDIA_EXTENSIONS)
    if extensions:
        return extensions
    return None


# ---------------------------------------------------------------------------
# PERF-1d: Background worker for file search (QThread pattern)
# ---------------------------------------------------------------------------
class FileSearchWorker(QObject):
    """Runs os.walk-based file search off the UI thread."""

    finished = pyqtSignal(list)  # list of relative file paths
    error = pyqtSignal(str)

    def __init__(
        self,
        directory,
        filetype,
        from_date,
        till_date,
        created,
        modified,
        created_modified,
        office,
        media,
        all_files,
        in_date_range_fn,
        content_text="",
    ):
        super().__init__()
        self._content_text = content_text or ""
        self._directory = directory
        self._filetype = filetype
        self._from_date = from_date
        self._till_date = till_date
        self._created = created
        self._modified = modified
        self._created_modified = created_modified
        self._office = office
        self._media = media
        self._all_files = all_files
        self._in_date_range_fn = in_date_range_fn

    def run(self):
        import os

        try:
            extensions = selected_extensions(self._office, self._media, self._all_files)
            files = []
            for root, dirs, filenames in os.walk(self._directory):
                for filename in filenames:
                    file_path = os.path.join(root, filename)
                    relative_path = os.path.relpath(file_path, self._directory)
                    # No type criteria at all means "any type".
                    if extensions is not None or self._filetype:
                        file_ext = (
                            filename.split(".")[-1].lower() if "." in filename else ""
                        )
                        name_match = bool(self._filetype) and (
                            self._filetype in filename.lower()
                        )
                        if file_ext not in (extensions or ()) and not name_match:
                            continue
                    if not self._in_date_range_fn(
                        file_path,
                        self._from_date,
                        self._till_date,
                        self._created,
                        self._modified,
                        self._created_modified,
                    ):
                        continue
                    if self._content_text and not file_contains_text(
                        file_path, self._content_text
                    ):
                        continue
                    files.append(relative_path)
            self.finished.emit(sorted(files))
        except Exception as exc:  # ERR: non-fatal — surfaced via error signal
            logger.exception("File search worker failed")
            self.error.emit(str(exc))


class FileFinderWindow(BaseWindow):
    """A GUI application for finding and viewing files based on various criteria.

    This class provides a graphical interface for:
    - Searching files by type (office documents, media files, or all)
    - Filtering files by creation/modification dates
    - Displaying file metadata
    - Content searching within supported file types
    - Viewing and managing search results
    - Opening files with their default applications

    Inherits from BaseWindow to maintain consistent GUI behavior.
    """

    def __init__(self, hub_instance=None, config_manager=None) -> None:
        """Initialize the file finder GUI."""
        self._hub = hub_instance
        self.config_manager = config_manager
        self.logger = get_log_manager().get_logger("FileFinderWindow")
        self._logger = self.logger  # harmonization alias
        self._signals_ready = False
        self._signals_connected = False
        self._search_thread: QThread | None = None
        self._search_worker: FileSearchWorker | None = None
        super().__init__()
        self.logger.info("Initializing File Finder")

        self._init_models()
        self._setup_ui()
        self._validate_ui_components()
        self._setup_icons()
        self._signals_ready = True
        self._connect_signals()
        self._set_initial_state()
        self._notify_missing_optional_dependencies()
        register_gui_component(
            self, tool_id="file_finder", recovery_callback=self._degraded_recovery
        )
        _emit_telemetry("ui_view_load", tool_id="file_finder")

    def health_check(self) -> bool:
        """Return True if core UI is functional (GRD-3a)."""
        try:
            return (
                hasattr(self, "search_pushButton")
                and self.search_pushButton is not None
            )
        except (AttributeError, RuntimeError):
            return False

    def degraded_fallback(self) -> None:
        """Enter degraded / read-only state (GRD-3b)."""
        with contextlib.suppress(AttributeError):
            self._logger.warning("FileFinderWindow entering degraded mode")
        _emit_telemetry("ui_error_event", tool_id="file_finder", error_type="degraded")

    def _degraded_recovery(self) -> bool:
        """Guardian recovery hook: enter degraded mode, report not recovered."""
        self.degraded_fallback()
        return False

    def _init_models(self) -> None:
        """Initialize data models and internal state."""
        # Add directory and filetype attributes
        self.directory = ""
        self.filetype = ""

    def _setup_ui(self) -> None:
        """Initialize and load the UI file."""
        try:
            ui_file = Path(__file__).parent / "file_finder.ui"
            if not ui_file.exists():
                raise FileNotFoundError(f"UI file not found: {ui_file}")
            uic.loadUi(str(ui_file), self)
            from src.gui.scroll_layout import make_central_widget_scrollable

            make_central_widget_scrollable(self)
        except Exception:  # ERR: fatal — UI setup failed; tool cannot render
            self.logger.exception('Failed to initialize UI for FileFinderWindow')
            raise

    def _validate_ui_components(self) -> None:
        """Ensure required widgets exist and provide minimal fallbacks."""
        required_names = [
            "select_pushButton",
            "search_pushButton",
            "listView",
            "meta_info_tableView",
            "directory_lineEdit",
        ]
        missing: list[str] = []
        for name in required_names:
            if getattr(self, name, None) is None:
                widget = self.findChild(QObject, name)
                if widget is None:
                    missing.append(name)
                else:
                    setattr(self, name, widget)

        if missing:
            message = "File Finder UI is missing required widgets: " + ", ".join(
                missing
            )
            self.logger.error(message)
            show_error_dialog(message, "Initialization Error", self)
            raise AttributeError(message)

        if getattr(self, "statusbar", None) is None:
            # Ensure status bar exists when designer bindings fail.
            status_bar = self.statusBar()
            if status_bar is not None:
                status_bar.setObjectName("statusbar")
                self.statusbar = status_bar

        # Ensure hub integrations can always locate the exit action.
        try:
            self._ensure_exit_action()
        except Exception:  # ERR: fatal — menu action setup failed; tool cannot render
            self.logger.exception('Failed to prepare menu actions')
            raise

    def _setup_icons(self) -> None:
        """Setup icons and UI styling."""
        # Icons are handled by the UI file

    def _connect_signals(self) -> None:
        """Connect UI signals to their respective slots."""
        if not getattr(self, "_signals_ready", False):
            return

        if getattr(self, "_signals_connected", False):
            return

        exit_action = self._ensure_exit_action()
        exit_action.triggered.connect(self._on_exit_triggered)

        select_button = getattr(self, "select_pushButton", None)
        if select_button is not None:
            select_button.clicked.connect(self.select_directory)
        else:
            self.logger.warning(
                "Missing 'select_pushButton'; directory selection disabled"
            )

        search_button = getattr(self, "search_pushButton", None)
        if search_button is not None:
            search_button.clicked.connect(self.search)
        else:
            self.logger.warning("Missing 'search_pushButton'; search action disabled")

        # "All Files" and the specific type boxes are alternatives: ticking a
        # specific type clears "All Files" and vice versa.
        for box_name in ("office_checkBox", "media_checkBox", "all_checkBox"):
            box = getattr(self, box_name, None)
            if box is not None:
                box.toggled.connect(
                    lambda checked, name=box_name: self._on_type_box_toggled(name, checked)
                )
        content_edit = getattr(self, "content_search_lineEdit", None)
        if content_edit is not None:
            content_edit.returnPressed.connect(self.search)

        list_view = getattr(self, "listView", None)
        if list_view is not None:
            list_view.doubleClicked.connect(self.open_file)
            list_view.clicked.connect(self.show_metadata)
        else:
            self.logger.warning("Missing 'listView'; result interactions disabled")

        self._signals_connected = True

    def _on_type_box_toggled(self, name: str, checked: bool) -> None:
        """Keep "All Files" exclusive with the specific type filters."""
        if not checked:
            return
        others = (
            ("office_checkBox", "media_checkBox")
            if name == "all_checkBox"
            else ("all_checkBox",)
        )
        for other in others:
            box = getattr(self, other, None)
            if box is not None and box.isChecked():
                box.setChecked(False)

    def _on_exit_triggered(self) -> None:
        """Handle exit action activation."""
        self.logger.info("File Finder exit action invoked")
        self.close()

    def _ensure_exit_action(self) -> QAction:
        """Return a valid exit action, creating a fallback if necessary."""
        exit_action: QAction | None = getattr(self, "actionexit", None)
        if exit_action is None:
            exit_action = self.findChild(QAction, "actionexit")
            if exit_action is not None:
                self.actionexit = exit_action

        if exit_action is None:
            file_menu = self._resolve_file_menu()
            exit_action = _ui_widget(QAction, 'Legacy.sd17d84a604994b72', 'setText', self)
            exit_action.setObjectName("actionexit")
            exit_action.setShortcut("Ctrl+Q")
            _ui_bind(exit_action, 'setStatusTip', 'Legacy.sce59c0e9d6ab93b5')
            file_menu.addAction(exit_action)
            self.actionexit = exit_action
            self.logger.warning(
                "Missing 'actionexit' action in UI; created fallback action"
            )

        # Provide common attribute aliases for integration checks.
        if not hasattr(self, "actionExit"):
            self.actionExit = exit_action
        if not hasattr(self, "action_exit"):
            self.action_exit = exit_action

        return exit_action

    def _resolve_file_menu(self) -> QMenu:
        """Locate or create the File menu to host the exit action."""
        menu = getattr(self, "menuFile", None)
        if menu is None:
            menu_bar = self.menuBar()
            for action in menu_bar.actions() if menu_bar is not None else []:
                if action.text().replace("&", "").strip().lower() == "file":
                    menu = action.menu()
                    break

        if menu is None:
            menu = menu_surfaces.add_menu(self.menuBar(), 'File')
            menu.setObjectName("menuFile")
            self.logger.info("Created fallback File menu for File Finder")

        self.menuFile = menu
        return menu

    def _set_initial_state(self) -> None:
        """Set the initial state of UI elements."""
        # create a model for the listview
        self.model = QStandardItemModel()
        # set the model for the listview
        self.listView.setModel(self.model)

        # create a model for the metadata table
        self.meta_model = QStandardItemModel()
        self.meta_model.setHorizontalHeaderLabels(["Property", "Value"])
        self.meta_info_tableView.setModel(self.meta_model)
        self.meta_info_tableView.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch
        )

        # Set today as default for till_dateEdit
        today = QDate.currentDate()
        self.till_dateEdit.setDate(today)

        # Set 30 days ago as default for from_dateEdit
        thirty_days_ago = today.addDays(-30)
        self.from_dateEdit.setDate(thirty_days_ago)

        # Enable drag and drop
        self.setAcceptDrops(True)
        self.directory_lineEdit.setAcceptDrops(True)

        # Add progress widget
        self.progress_widget = ProgressWidget(self)
        self.statusbar.addPermanentWidget(self.progress_widget)
        self.progress_widget.hide()

        # show the GUI
        self.show()

    def _notify_missing_optional_dependencies(self) -> None:
        """Warn users when optional packages are unavailable."""
        missing: list[str] = []
        if chardet is None:
            missing.append("chardet")
        if docx is None:
            missing.append("python-docx")
        if PyPDF2 is None:
            missing.append("PyPDF2")

        if missing:
            message = (
                "Limited search features: missing optional packages "
                f"{', '.join(missing)}"
            )
            self.logger.warning(message)
            # The full package list does not fit the status bar at the default
            # window width: show a short notice, the details as its tooltip.
            short = f"Limited search features: {len(missing)} optional package(s) missing"
            # ERR: non-fatal — statusbar may not exist in some tests; message skipped
            with contextlib.suppress(AttributeError, RuntimeError):
                self.statusbar.setToolTip(message)
                self.statusbar.showMessage(short, 8000)

    def select_directory(self) -> None:
        """Open directory selection dialog and update window state.

        Opens a dialog for directory selection and if a directory is chosen:
        - Sets the current working directory
        - Updates the window title to show selected directory
        - Sets the directory path in the line edit field
        """
        # Open a dialog to select a directory
        dir_path = get_existing_directory(
            self, "Select Directory", directory=self.directory
        )
        # Display the selected directory in window title and line edit
        if dir_path:
            self.directory = str(dir_path)
            self.setWindowTitle(f"File Finder - {self.directory}")
            self.directory_lineEdit.setText(self.directory)

    # Method to open a file when double-clicked in the listview
    def open_file(self, index: QModelIndex) -> None:
        """Open a file when double-clicked in the listview.

        Args:
            index: The index of the selected file in the list view
        """
        file_path = self.model.data(index)
        if file_path:
            full_path = os.path.join(self.directory, file_path)
            try:
                if sys.platform == "win32":  # Windows
                    os.startfile(full_path)
                else:  # macOS and Linux
                    subprocess.run(["open", full_path], check=False)
            except Exception:  # ERR: non-fatal — surfaced via statusbar
                self.logger.exception(f"Error opening file '{full_path}'")
                self.statusbar.showMessage(_FileFinderStrings.ERR_OPEN_FAILED, 5000)

    # Method to show metadata when a file is selected
    def show_metadata(self, index: QModelIndex) -> None:
        """Display metadata for the selected file.

        Args:
            index: The index of the selected file in the list view
        """
        file_path = self.model.data(index)
        if not file_path:
            return

        full_path = os.path.join(self.directory, file_path)
        file_name = os.path.basename(full_path)

        try:
            # Clear existing metadata
            self.meta_model.removeRows(0, self.meta_model.rowCount())

            # Get file info
            file_info = pathlib.Path(full_path)

            # Add basic file properties
            self.add_meta_row("Name", file_name)
            self.add_meta_row("Path", full_path)
            self.add_meta_row("Size", f"{file_info.stat().st_size:,} bytes")

            # Format dates
            created_time = local_fromtimestamp(
                file_info.stat().st_ctime
            ).strftime("%Y-%m-%d %H:%M:%S")
            modified_time = local_fromtimestamp(
                file_info.stat().st_mtime
            ).strftime("%Y-%m-%d %H:%M:%S")

            self.add_meta_row("Created", created_time)
            self.add_meta_row("Modified", modified_time)

            self.statusbar.showMessage(f"Metadata loaded for {file_name}", 3000)
        except Exception as e:
            self.statusbar.showMessage(f"Error loading metadata: {e!s}", 5000)
            self.logger.exception('Error loading metadata')

    def add_meta_row(self, property_name: str, value: Any) -> None:
        """Helper method to add a row to the metadata table.

        Args:
            property_name: The name of the property to display
            value: The value of the property
        """
        row = self.meta_model.rowCount()
        self.meta_model.setItem(row, 0, QStandardItem(property_name))
        self.meta_model.setItem(row, 1, QStandardItem(str(value)))

    def search(self) -> None:
        """Perform file search based on current criteria (off UI thread, PERF-1d)."""
        if self._search_thread is not None and self._search_thread.isRunning():
            return  # already searching

        # clear the model
        self.model.clear()
        self.meta_model.removeRows(0, self.meta_model.rowCount())

        directory = self.directory
        # The window has no file-type text field; the pattern comes from
        # ``self.filetype`` (set from the current search controls).
        filetype = self.filetype.strip().lower()
        from_date = self.from_dateEdit.date().toPyDate()
        till_date = self.till_dateEdit.date().toPyDate()
        office = self.office_checkBox.isChecked()
        media = self.media_checkBox.isChecked()
        all_files = self.all_checkBox.isChecked()
        created = self.created_radioButton.isChecked()
        modified = self.modified_radioButton.isChecked()
        created_modified = self.created_modified_radioButton.isChecked()
        content_edit = getattr(self, "content_search_lineEdit", None)
        content_text = content_edit.text().strip() if content_edit is not None else ""

        if not directory or not os.path.exists(directory):
            show_error_dialog("Please select a valid directory", "Error", self)
            return

        # PERF-3a: show progress before starting worker
        self.progress_widget.show()

        self._search_worker = FileSearchWorker(
            directory,
            filetype,
            from_date,
            till_date,
            created,
            modified,
            created_modified,
            office,
            media,
            all_files,
            self.in_date_range,
            content_text=content_text,
        )
        self._search_thread = QThread()
        self._search_worker.moveToThread(self._search_thread)
        self._search_thread.started.connect(self._search_worker.run)
        self._search_worker.finished.connect(self._on_search_done)
        self._search_worker.error.connect(self._on_search_error)
        # PERF-4a/4b: hide progress on both completion and error
        self._search_worker.finished.connect(self._stop_search_progress)
        self._search_worker.error.connect(self._stop_search_progress)
        self._search_thread.start()

    def _stop_search_progress(self):
        """Stop progress indicator and clean up search thread."""
        self.progress_widget.hide()
        if self._search_thread:
            self._search_thread.quit()
            # Join before dropping the last reference: destroying a running
            # QThread aborts the whole process.
            self._search_thread.wait()
            self._search_thread = None
        self._search_worker = None

    def _on_search_done(self, files: list) -> None:
        """Display search results after background scan completes."""
        for file_path in files:
            self.model.appendRow(QStandardItem(file_path))
        content_edit = getattr(self, "content_search_lineEdit", None)
        content_text = content_edit.text().strip() if content_edit is not None else ""
        if content_text:
            self.statusbar.showMessage(
                f"Found {len(files)} files containing '{content_text}'", 5000
            )
        else:
            self.statusbar.showMessage(f"Found {len(files)} files", 3000)
        self.logger.info(f"Found {len(files)} files")

    def _on_search_error(self, message: str) -> None:  # ERR: non-fatal
        self.logger.error(f"File search error: {message}")
        show_error_dialog(_FileFinderStrings.ERR_SEARCH_FAILED, "Search Error", self)

    def search_file_content(self, file_path: str, search_text: str) -> bool:
        """Search for text within file content.

        Args:
            file_path: Path to the file to search
            search_text: Text to search for

        Returns:
            True if text is found, False otherwise
        """
        return file_contains_text(str(file_path), search_text)

    def search_text_file(self, file_path: str, search_text: str) -> bool:
        """Search for text in a text file.

        Args:
            file_path: Path to the text file
            search_text: Text to search for

        Returns:
            True if text is found, False otherwise
        """
        try:
            with open(file_path, "rb") as f:
                raw_data = f.read()

            encoding = "utf-8"
            if chardet is not None:
                result = chardet.detect(raw_data)
                if result.get("encoding"):
                    encoding = str(result["encoding"])
            else:
                self.logger.debug(
                    "chardet not available; defaulting to utf-8 for %s",
                    file_path,
                )

            text = raw_data.decode(encoding, errors="ignore")
            return search_text.lower() in text.lower()
        except (OSError, LookupError, ValueError):  # ERR: non-fatal — text file content unreadable
            return False

    def search_word_document(self, file_path: str, search_text: str) -> bool:
        """Search for text in a Word document.

        Args:
            file_path: Path to the Word document
            search_text: Text to search for

        Returns:
            True if text is found, False otherwise
        """
        if docx is None:
            self.logger.warning(
                "python-docx not installed; skipping DOCX content search"
            )
            return False

        try:
            document = docx.Document(file_path)
            text_content = " ".join([p.text for p in document.paragraphs])
            return search_text.lower() in text_content.lower()
        except Exception:  # ERR: non-fatal — returns False; Word document unreadable
            self.logger.debug("Word document unreadable: %s", file_path, exc_info=True)
            return False

    def search_pdf_document(self, file_path: str, search_text: str) -> bool:
        """Search for text in a PDF document.

        Args:
            file_path: Path to the PDF document
            search_text: Text to search for

        Returns:
            True if text is found, False otherwise
        """
        if PyPDF2 is None:
            self.logger.warning("PyPDF2 not installed; skipping PDF content search")
            return False

        try:
            with open(file_path, "rb") as file:
                reader = PyPDF2.PdfReader(file)
                text_content = ""
                for page in reader.pages:
                    text_content += page.extract_text()
                return search_text.lower() in text_content.lower()
        except Exception:  # ERR: non-fatal — returns False; PDF content unreadable
            self.logger.debug("PDF document unreadable: %s", file_path, exc_info=True)
            return False

    def get_files(
        self,
        directory: str,
        filetype: str,
        from_date: datetime.date,
        till_date: datetime.date,
        created: bool,
        modified: bool,
        created_modified: bool,
        office: bool,
        media: bool,
        all_files: bool,
    ) -> list[str]:
        """Find files matching the specified criteria.

        Args:
            directory: Base directory to search
            filetype: File extension or name pattern to match
            from_date: Start date for file filtering
            till_date: End date for file filtering
            created: Consider file creation date
            modified: Consider file modification date
            created_modified: Consider both creation and modification dates
            office: Include office document types
            media: Include media file types
            all_files: Include all file types

        Returns:
            List of file paths relative to the base directory
        """
        files = []

        # Determine file extensions to include (specific types win over "All")
        extensions = selected_extensions(office, media, all_files)

        # Walk through directory
        for root, dirs, filenames in os.walk(directory):
            for filename in filenames:
                file_path = os.path.join(root, filename)
                relative_path = os.path.relpath(file_path, directory)

                # Check file type
                if extensions is not None or filetype:
                    file_ext = (
                        filename.split(".")[-1].lower() if "." in filename else ""
                    )
                    name_match = bool(filetype) and filetype in filename.lower()
                    if file_ext not in (extensions or ()) and not name_match:
                        continue

                # Check date range
                if not self.in_date_range(
                    file_path,
                    from_date,
                    till_date,
                    created,
                    modified,
                    created_modified,
                ):
                    continue

                files.append(relative_path)

        return sorted(files)

    def in_date_range(
        self,
        file_path: str,
        from_date: datetime.date,
        till_date: datetime.date,
        created: bool,
        modified: bool,
        created_modified: bool,
    ) -> bool:
        """Check if file falls within specified date range.

        Args:
            file_path: Path to the file
            from_date: Start date for filtering
            till_date: End date for filtering
            created: Check creation date
            modified: Check modification date
            created_modified: Check both dates

        Returns:
            True if file is within date range, False otherwise
        """
        try:
            file_stat = os.stat(file_path)

            if created:
                file_date = local_date_fromtimestamp(file_stat.st_ctime)
            elif modified:
                file_date = local_date_fromtimestamp(file_stat.st_mtime)
            elif created_modified:
                create_date = local_date_fromtimestamp(file_stat.st_ctime)
                modify_date = local_date_fromtimestamp(file_stat.st_mtime)
                return (
                    from_date <= create_date <= till_date
                    or from_date <= modify_date <= till_date
                )
            else:
                return True

            return from_date <= file_date <= till_date
        except (OSError, ValueError, OverflowError):  # ERR: non-fatal — file stat unavailable; excluded
            return False

    def dragEnterEvent(self, event: QDragEnterEvent | None) -> None:
        """Handle drag enter events for directory dropping.

        Args:
            event: The drag enter event to handle
        """
        if event is None:
            return
        mime_data = event.mimeData()
        if mime_data is not None and mime_data.hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent | None) -> None:
        """Handle directory drop events.

        Args:
            event: The drop event to handle
        """
        mime_data = event.mimeData() if event is not None else None
        if mime_data is None:
            return
        urls = mime_data.urls()
        if urls and urls[0].isLocalFile():
            path = urls[0].toLocalFile()
            if os.path.isdir(path):
                self.directory = path
                self.directory_lineEdit.setText(path)
                self.setWindowTitle(f"File Finder - {path}")

    def save_settings(self) -> None:
        """Save current settings for future sessions."""

    def show(self) -> None:
        """Show the file finder window."""
        super().show()

    def close(self) -> bool:
        """Close the file finder window."""
        return super().close()



def main() -> int:
    """Application entry point for launching the File Finder GUI."""
    app = QApplication(sys.argv)
    window = FileFinderWindow()
    window.show()
    return app.exec_()


if __name__ == "__main__":
    try:
        print("Starting File Finder...")
        exit_code = main()
        sys.exit(exit_code)
    except Exception as e:
        print(f"Error: {e!s}")
        logger.exception("File Finder terminated with an error")
        sys.exit(1)
