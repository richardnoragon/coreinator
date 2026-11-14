import os
import sys
from functools import partial
from types import SimpleNamespace

import pikepdf
from PyQt5 import QtWidgets
from PyQt5.QtWidgets import QApplication, QFileDialog, QMainWindow, QMessageBox

from src.core.clock import local_strptime
from src.core.runtime_env import interactive_dialogs_allowed
from src.tools.pdf_tools.pdf_basic_operations.log_config import setup_logger

# Set up logger
logger = setup_logger(__name__)


def _notify(kind, parent, title, message):
    if interactive_dialogs_allowed():
        getattr(QMessageBox, kind)(parent, title, message)
    else:
        logger.warning('%s: %s', title, message)


_notifications = SimpleNamespace(critical=partial(_notify, 'critical'),
                                 warning=partial(_notify, 'warning'),
                                 information=partial(_notify, 'information'))


def transform_date(date_str: str) -> str:
    """Transform PDF date format to readable format"""
    try:
        # Remove 'D:' prefix and timezone if present
        date_str = date_str.replace("D:", "")
        # Extract components
        # Create datetime object (naive local time, see src.core.clock)
        dt = local_strptime(date_str[0:14], "%Y%m%d%H%M%S")
        logger.debug("Transformed date %s to %s", date_str, dt.isoformat())
        return dt.isoformat()
    except Exception:
        logger.exception('Error transforming date %s', date_str)
        return date_str


class MetadataExtractorUI(QMainWindow):
    def __init__(self):
        try:
            super().__init__()
            body = QtWidgets.QWidget(self)
            layout = QtWidgets.QVBoxLayout(body)
            self.inputFileEdit = QtWidgets.QLineEdit()
            self.inputFileEdit.setReadOnly(True)
            self.browseButton = QtWidgets.QPushButton('Open PDF')
            self.extractButton = QtWidgets.QPushButton('Read metadata')
            self.outputText = QtWidgets.QTextEdit()
            self.outputText.setReadOnly(True)
            for widget in (self.inputFileEdit, self.browseButton, self.extractButton, self.outputText):
                layout.addWidget(widget)
            self.setCentralWidget(body)
            self.setWindowTitle('coreinator — PDF metadata inspector')
            self.resize(800, 600)
            self.actionExit = QtWidgets.QAction('Exit', self)
            menu_bar = QtWidgets.QMenuBar(self)
            self.setMenuBar(menu_bar)
            file_menu = QtWidgets.QMenu('File', menu_bar)
            menu_bar.addMenu(file_menu)
            file_menu.addAction(self.actionExit)

            # Connect signals
            self.browseButton.clicked.connect(self.browse_file)
            self.extractButton.clicked.connect(self.extract_metadata)
            self.actionExit.triggered.connect(self._close_window)

            # Initially disable extract button
            self.extractButton.setEnabled(False)

            logger.info("Metadata extractor initialized")
            self.show()
        except Exception as e:
            logger.exception('Failed to initialize metadata extractor')
            _notifications.critical(
                self, "Error", f"Failed to initialize UI: {e!s}"
            )
            self.close()


    def _close_window(self) -> None:
        self.close()

    def _status_bar(self) -> QtWidgets.QStatusBar:
        """Return the window's status bar, creating it if needed."""
        bar = self.statusBar()
        if bar is None:
            bar = QtWidgets.QStatusBar(self)
            self.setStatusBar(bar)
        return bar
    def browse_file(self):
        try:
            filename, _ = QFileDialog.getOpenFileName(
                self, "Select PDF file", "", "PDF Files (*.pdf)"
            )
            if filename:
                logger.info("Selected input file: %s", filename)
                self.inputFileEdit.setText(filename)
                self.extractButton.setEnabled(True)
                self.outputText.clear()
        except Exception as e:
            logger.exception('Error browsing for file')
            _notifications.critical(
                self, "Error", f"Error browsing file: {e!s}"
            )

    def extract_metadata(self):
        try:
            input_file = self.inputFileEdit.text()
            if not input_file:
                logger.warning("No input file selected")
                _notifications.warning(
                    self, "Warning", "Please select a PDF file first"
                )
                return

            if not os.path.exists(input_file):
                logger.error("File not found: %s", input_file)
                _notifications.critical(
                    self, "Error", f"File not found: {input_file}"
                )
                return

            self._status_bar().showMessage("Extracting metadata...")
            QtWidgets.QApplication.processEvents()

            try:
                logger.info("Opening PDF file: %s", input_file)
                with pikepdf.Pdf.open(input_file) as pdf:
                    # Get document info dictionary
                    docinfo = pdf.docinfo
                    if docinfo:
                        # Convert metadata to readable format
                        metadata = []
                        logger.info("Found metadata in PDF file")
                        for key, raw_value in docinfo.items():
                            # Remove the leading '/' from key
                            key = str(key).lstrip("/")
                            value = str(raw_value)

                            # Handle different types of values
                            # Transform date strings
                            if (
                                isinstance(value, str)
                                and "Date" in key
                                and value.startswith("D:")
                            ):
                                value = transform_date(value)

                            metadata.append(f"{key}: {value}")
                            logger.debug("Metadata: %s = %s", key, value)

                        self.outputText.setText("\n".join(metadata))
                        msg = "Metadata extraction complete"
                        logger.info(msg)
                        self._status_bar().showMessage(msg, 3000)
                    else:
                        msg = "No metadata found in the PDF"
                        logger.info(msg)
                        _notifications.information(self, "Info", msg)
                        self._status_bar().showMessage(msg, 3000)

            except pikepdf.PdfError as e:
                msg = f"Invalid or corrupted PDF file: {e!s}"
                logger.error(msg)
                _notifications.critical(self, "Error", msg)
                self._status_bar().showMessage(
                    "Metadata extraction failed", 3000
                )

        except Exception as e:
            msg = f"Error extracting metadata: {e!s}"
            logger.exception(msg)
            _notifications.critical(self, "Error", msg)
            self._status_bar().showMessage("Error extracting metadata", 3000)


def main():
    try:
        app = QApplication.instance() or QApplication(sys.argv)
        _window = MetadataExtractorUI()  # keep a reference so the window is not garbage-collected
        logger.info("Application started")
        sys.exit(app.exec_())
    except Exception as e:
        logger.critical("Application failed to start: %s", str(e), exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
