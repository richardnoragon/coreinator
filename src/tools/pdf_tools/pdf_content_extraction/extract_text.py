import os
import sys
from functools import partial
from types import SimpleNamespace

import pdfplumber
from PyQt5 import QtWidgets
from PyQt5.QtWidgets import QFileDialog, QMessageBox

from src.core.runtime_env import interactive_dialogs_allowed
from src.gui.components.loading_indicator import LoadingIndicator
from src.tools.pdf_tools.pdf_basic_operations.log_config import setup_logger


def _notify(kind, parent, title, message):
    if interactive_dialogs_allowed():
        getattr(QMessageBox, kind)(parent, title, message)
    else:
        logger.warning('%s: %s', title, message)


_notifications = SimpleNamespace(
    critical=partial(_notify, 'critical'),
    warning=partial(_notify, 'warning'),
    information=partial(_notify, 'information'),
)

# Set up logger
logger = setup_logger(__name__)


def _parse_page_selection(
    pages: str | tuple[int, ...] | list[int] | None,
    total_pages: int,
) -> list[int] | None:
    if pages is None or pages == "":
        return list(range(total_pages))

    if isinstance(pages, (tuple, list)):
        return [int(page) for page in pages]

    try:
        page_list: list[int] = []
        for part in pages.split(","):
            if "-" in part:
                start, end = map(int, part.split("-"))
                page_list.extend(range(start - 1, end))
            else:
                page_list.append(int(part) - 1)
        return page_list
    except ValueError:
        logger.error("Invalid page range format: %s", pages)
        _notifications.critical(None, "Error", "Invalid page range format")
        return None


def _extract_pages_text(pdf, page_list: list[int]) -> str:
    text_parts = []
    for page_index in page_list:
        try:
            if 0 <= page_index < len(pdf.pages):
                page_text = pdf.pages[page_index].extract_text()
                if page_text:
                    text_parts.append(
                        f"\n=== Page {page_index + 1} ===\n{page_text}\n"
                    )
                logger.debug("Extracted text from page %d", page_index + 1)
            else:
                logger.warning("Page %d out of range", page_index + 1)
        except Exception as e:
            logger.exception(
                "Error extracting text from page %d",
                page_index + 1
            )
            _notifications.warning(
                None,
                "Warning",
                f"Error extracting text from page {page_index + 1}: {e!s}",
            )
    return "".join(text_parts)


def _save_text(output_file: str, text: str) -> bool:
    try:
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(text)
        logger.info("Text saved to file: %s", output_file)
        return True
    except Exception as e:
        logger.exception('Error saving text to file')
        _notifications.critical(None, "Error", f"Error saving text to file: {e!s}")
        return False


def extract_text_from_pdf(
    input_file: str, output_file: str | None = None, pages: str | tuple[int, ...] | list[int] | None = None
) -> str | bool:
    """Extract text from a PDF file"""
    try:
        logger.info("Starting text extraction from: %s", input_file)

        if not os.path.exists(input_file):
            logger.error("Input file not found: %s", input_file)
            _notifications.critical(None, "Error", f"Input file not found: {input_file}")
            return False

        try:
            with pdfplumber.open(input_file) as pdf:
                logger.debug(
                    "PDF opened successfully, pages: %d", len(pdf.pages)
                )

                page_list = _parse_page_selection(pages, len(pdf.pages))
                if page_list is None:
                    return False

                logger.debug("Processing pages: %s", page_list)
                text = _extract_pages_text(pdf, page_list)

                if output_file:
                    return _save_text(output_file, text)

                return text

        except Exception as e:
            logger.exception('Error opening PDF')
            _notifications.critical(None, "Error", f"Error opening PDF: {e!s}")
            return False

    except Exception as e:
        logger.exception('Unexpected error during text extraction')
        _notifications.critical(None, "Error", f"Unexpected error during text extraction: {e!s}")
        return False


class ExtractTextUI(QtWidgets.QMainWindow):
    def __init__(self):
        try:
            super().__init__()
            logger.info("Initializing Extract Text UI")

            # Load UI
            body = QtWidgets.QWidget(self)
            layout = QtWidgets.QVBoxLayout(body)
            self.inputFileEdit = QtWidgets.QLineEdit()
            self.inputFileEdit.setReadOnly(True)
            self.browseButton = QtWidgets.QPushButton('Open PDF')
            self.pagesEdit = QtWidgets.QLineEdit()
            self.pagesEdit.setPlaceholderText('Pages, e.g. 1,3 (blank for all)')
            self.extractButton = QtWidgets.QPushButton('Extract text')
            self.outputText = QtWidgets.QPlainTextEdit()
            self.outputText.setReadOnly(True)
            self.saveButton = QtWidgets.QPushButton('Save text as…')
            for widget in (self.inputFileEdit, self.browseButton, self.pagesEdit,
                           self.extractButton, self.outputText, self.saveButton):
                layout.addWidget(widget)
            self.setCentralWidget(body)
            self.setWindowTitle('coreinator — PDF text extractor')
            self.resize(800, 600)
            self.actionExit = QtWidgets.QAction('Exit', self)
            menu_bar = QtWidgets.QMenuBar(self)
            self.setMenuBar(menu_bar)
            file_menu = QtWidgets.QMenu('File', menu_bar)
            menu_bar.addMenu(file_menu)
            file_menu.addAction(self.actionExit)
            logger.debug("UI initialized successfully")

            # Add progress bar
            self.progressBar = LoadingIndicator(parent=self, message="Working...")
            self._status_bar().addPermanentWidget(self.progressBar)
            self.progressBar.hide()

            # Connect signals
            self.browseButton.clicked.connect(self.browse_file)
            self.extractButton.clicked.connect(self.extract_text)
            self.saveButton.clicked.connect(self.save_text)
            self.actionExit.triggered.connect(self._close_window)

            # Initialize state
            self.current_file = None
            self.extractButton.setEnabled(False)
            self.saveButton.setEnabled(False)

            logger.debug("UI signals connected successfully")
            self.show()

        except Exception as e:
            logger.exception('Failed to initialize UI')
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
                self, "Select PDF File", "", "PDF Files (*.pdf)"
            )

            if filename:
                logger.info("Selected input file: %s", filename)
                self.current_file = filename
                self.inputFileEdit.setText(filename)
                self.extractButton.setEnabled(True)
                self.outputText.clear()

        except Exception as e:
            logger.exception('Error browsing file')
            _notifications.critical(
                self, "Error", f"Error browsing file: {e!s}"
            )

    def extract_text(self):
        try:
            if not self.current_file:
                logger.warning("No input file selected")
                _notifications.warning(
                    self, "Warning", "Please select a PDF file first!"
                )
                return

            # Get page range if specified
            pages = None
            if self.pagesEdit.text():
                try:
                    pages = tuple(
                        int(p.strip()) - 1
                        for p in self.pagesEdit.text().split(",")
                    )
                    logger.info("Extracting from specific pages: %s", pages)
                except ValueError:
                    logger.error(
                        "Invalid page numbers format: %s",
                        self.pagesEdit.text(),
                    )
                    _notifications.warning(
                        self,
                        "Error",
                        "Invalid page numbers! Use comma-separated numbers.",
                    )
                    return

            self.progressBar.start()
            self.progressBar.set_progress(0)
            self.outputText.clear()
            self._status_bar().showMessage("Loading document...")
            QtWidgets.QApplication.processEvents()

            try:
                # Initialize document
                self.progressBar.set_progress(20)
                self._status_bar().showMessage("Analyzing document...")
                QtWidgets.QApplication.processEvents()

                # Extract text
                self.progressBar.set_progress(40)
                self._status_bar().showMessage("Extracting text...")
                QtWidgets.QApplication.processEvents()

                result = extract_text_from_pdf(self.current_file, pages=pages)

                if isinstance(result, str):
                    self.progressBar.set_progress(100)
                    logger.info("Text extracted successfully")
                    self.outputText.setPlainText(result)
                    self.saveButton.setEnabled(True)
                    self._status_bar().showMessage(
                        "Text extraction complete", 3000
                    )
                else:
                    logger.warning("Text extraction failed")
                    _notifications.warning(
                        self, "Warning", "Failed to extract text!"
                    )
                    self._status_bar().showMessage(
                        "Text extraction failed", 3000
                    )

            except Exception as e:
                logger.exception('Error during text extraction')
                _notifications.critical(
                    self, "Error", f"Error during text extraction: {e!s}"
                )
                self._status_bar().showMessage("Error during extraction", 3000)

        except Exception as e:
            logger.exception('Error in extract operation')
            _notifications.critical(
                self, "Error", f"Error in extract operation: {e!s}"
            )
            self._status_bar().showMessage("Error occurred", 3000)

        finally:
            self.progressBar.stop()

    def save_text(self):
        try:
            if not self.outputText.toPlainText():
                logger.warning("No text to save")
                _notifications.warning(self, "Warning", "No text to save!")
                return

            filename, _ = QFileDialog.getSaveFileName(
                self, "Save Text File", "", "Text Files (*.txt)"
            )

            if filename:
                self.progressBar.start()
                self.progressBar.set_progress(0)
                self._status_bar().showMessage("Saving text...")
                QtWidgets.QApplication.processEvents()

                try:
                    logger.info("Saving text to: %s", filename)
                    with open(filename, "w", encoding="utf-8") as f:
                        f.write(self.outputText.toPlainText())

                    self.progressBar.set_progress(100)
                    _notifications.information(
                        self,
                        "Success",
                        f"Text saved successfully!\nSaved to: {filename}",
                    )
                    self._status_bar().showMessage("Save complete", 3000)

                except Exception as e:
                    logger.exception('Error saving text')
                    _notifications.critical(
                        self, "Error", f"Error saving text: {e!s}"
                    )
                    self._status_bar().showMessage("Error saving text", 3000)

        except Exception as e:
            logger.exception('Error in save operation')
            _notifications.critical(
                self, "Error", f"Error in save operation: {e!s}"
            )
            self._status_bar().showMessage("Error occurred", 3000)

        finally:
            self.progressBar.stop()


def main():
    try:
        logger.info("Starting Extract Text application")
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        window = ExtractTextUI()
        window.show()
        sys.exit(app.exec_())
    except Exception as e:
        logger.critical(
            "Application failed to start: %s", str(e), exc_info=True
        )
        _notifications.critical(
            None, "Fatal Error", f"Application failed to start: {e!s}"
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
