import os
import sys

import fitz
from PyQt5 import QtWidgets, uic
from PyQt5.QtWidgets import QFileDialog, QMessageBox

from src.gui.components.loading_indicator import LoadingIndicator
from src.tools.pdf_tools.pdf_basic_operations.log_config import setup_logger

# Set up logger
logger = setup_logger(__name__)


def add_watermark(
    input_file: str,
    watermark_text: str,
    pages: tuple | None = None,
    opacity: float = 0.5,
) -> bool:
    """Add watermark to PDF file"""
    try:
        logger.info("Starting watermark application")
        logger.debug(
            "Parameters - Input: %s, Text: %s, Pages: %s, Opacity: %f",
            input_file,
            watermark_text,
            pages,
            opacity,
        )

        # Per-page failures are skipped below, so a non-text watermark would
        # otherwise "succeed" with an unwatermarked copy.
        if not isinstance(watermark_text, str):
            raise TypeError("Watermark text must be a string")

        # Check if input file exists
        if not os.path.exists(input_file):
            logger.error("Input file not found: %s", input_file)
            raise FileNotFoundError(f"Input file not found: {input_file}")

        # Open the PDF
        pdf = fitz.open(input_file)

        # Get pages to process
        page_list: list[int] = (
            list(pages) if pages else list(range(len(pdf)))
        )

        logger.info("Processing %d pages", len(page_list))

        for page_num in page_list:
            try:
                if page_num >= len(pdf):
                    logger.warning(
                        "Page %d out of range, skipping", page_num + 1
                    )
                    continue

                page = pdf[page_num]

                # Calculate text position (center of page)
                rect = page.rect
                text_width = fitz.get_text_length(
                    watermark_text, fontname="helv"
                )
                x = (rect.width - text_width) / 2
                y = rect.height / 2

                # Add watermark text
                logger.debug("Adding watermark to page %d", page_num + 1)
                page.insert_text(
                    (x, y),
                    watermark_text,
                    fontsize=36,
                    fontname="helv",
                    rotate=45,
                    opacity=opacity,
                )

            except Exception:
                logger.exception(
                    "Error processing page %d", page_num + 1
                )
                continue

        # Save the output file
        output_file = os.path.splitext(input_file)[0] + "_watermarked.pdf"
        logger.info("Saving watermarked PDF to: %s", output_file)
        pdf.save(output_file)
        pdf.close()

        logger.info("Watermark application completed successfully")
        return True

    except Exception as e:
        logger.error("Error applying watermark: %s", str(e))
        raise


class WatermarkUI(QtWidgets.QMainWindow):
    def __init__(self, config=None):
        try:
            super().__init__()
            uic.loadUi("watermark.ui", self)

            self.config = config or {}

            # Add progress bar
            self.progressBar = LoadingIndicator(parent=self, message="Working...")
            self._status_bar().addPermanentWidget(self.progressBar)
            self.progressBar.hide()

            # Connect signals
            self.browseButton.clicked.connect(self.browse_file)
            self.watermarkButton.clicked.connect(self.apply_watermark)
            self.actionExit.triggered.connect(self.close)
            self.opacitySpinBox.valueChanged.connect(self.save_settings)
            self.watermarkTextEdit.textChanged.connect(self.save_settings)

            # Load saved settings
            self.load_settings()

            logger.info("Watermark tool initialized")
            self.show()
        except Exception as e:
            logger.error("Failed to initialize watermark tool: %s", str(e))
            raise


    def _status_bar(self) -> QtWidgets.QStatusBar:
        """Return the window's status bar, creating it if needed."""
        bar = self.statusBar()
        if bar is None:
            bar = QtWidgets.QStatusBar(self)
            self.setStatusBar(bar)
        return bar
    def load_settings(self):
        """Load saved settings from config"""
        try:
            # Set opacity
            self.opacitySpinBox.setValue(
                float(self.config.get("opacity", 0.5))
            )

            # Set watermark text
            saved_text = self.config.get("watermark_text", "")
            self.watermarkTextEdit.setText(saved_text)

            # Load last directory
            self.last_directory = self.config.get("last_directory", "")

        except Exception:
            logger.exception('Error loading settings')

    def save_settings(self):
        """Save current settings to config"""
        try:
            from src.config.config_manager import ConfigManager

            config_manager = ConfigManager()

            settings = {
                "opacity": self.opacitySpinBox.value(),
                "watermark_text": self.watermarkTextEdit.text(),
                "last_directory": (
                    self.last_directory
                    if hasattr(self, "last_directory")
                    else ""
                ),
            }

            config_manager.set_section("watermark", settings)
            logger.debug("Settings saved successfully")

        except Exception:
            logger.exception('Error saving settings')

    def browse_file(self):
        try:
            filename, _ = QFileDialog.getOpenFileName(
                self,
                "Select PDF File",
                self.last_directory,  # Use last directory
                "PDF Files (*.pdf)",
            )
            if filename:
                logger.info("Selected input file: %s", filename)
                self.last_directory = os.path.dirname(filename)
                self.inputFileEdit.setText(filename)
                self.save_settings()  # Save the new last directory
        except Exception as e:
            logger.exception('Error browsing for file')
            QMessageBox.critical(
                self, "Error", f"Error selecting file: {e!s}"
            )

    def apply_watermark(self):
        try:
            input_file = self.inputFileEdit.text()
            watermark_text = self.watermarkTextEdit.text()
            opacity = self.opacitySpinBox.value()

            if not input_file:
                logger.warning("No input file selected")
                QMessageBox.warning(
                    self, "Error", "Please select a PDF file first!"
                )
                return

            if not watermark_text:
                logger.warning("No watermark text provided")
                QMessageBox.warning(
                    self, "Error", "Please enter watermark text!"
                )
                return

            # Get page range if specified
            pages = None
            # watermark.ui has no page-range field; a UI that adds one as
            # ``pagesEdit`` gets page selection, otherwise all pages are used.
            pages_edit = getattr(self, "pagesEdit", None)
            pages_text = pages_edit.text() if pages_edit is not None else ""
            if pages_text:
                try:
                    pages = tuple(
                        int(p.strip()) - 1
                        for p in pages_text.split(",")
                    )
                    logger.info("Watermarking specific pages: %s", pages)
                except ValueError:
                    logger.error(
                        "Invalid page numbers format: %s",
                        pages_text,
                    )
                    QMessageBox.warning(
                        self,
                        "Error",
                        "Invalid page numbers! Use comma-separated numbers.",
                    )
                    return

            self.progressBar.start()
            self.progressBar.set_progress(0)
            self._status_bar().showMessage("Loading document...")
            QtWidgets.QApplication.processEvents()

            try:
                # Document loading
                self.progressBar.set_progress(10)
                QtWidgets.QApplication.processEvents()

                # Create watermark
                self.progressBar.set_progress(20)
                self._status_bar().showMessage("Creating watermark...")
                QtWidgets.QApplication.processEvents()

                # Process pages
                self.progressBar.set_progress(30)
                self._status_bar().showMessage("Applying watermark...")
                QtWidgets.QApplication.processEvents()

                logger.info("Starting watermark process")
                success = add_watermark(
                    input_file=input_file,
                    watermark_text=watermark_text,
                    pages=pages,
                    opacity=opacity,
                )

                if success:
                    self.progressBar.set_progress(100)
                    logger.info("Watermark applied successfully")
                    QMessageBox.information(
                        self, "Success", "Watermark applied successfully!"
                    )
                    self._status_bar().showMessage("Watermark complete", 3000)
                else:
                    logger.warning("Failed to apply watermark")
                    QMessageBox.warning(
                        self, "Warning", "Failed to apply watermark"
                    )
                    self._status_bar().showMessage("Watermark failed", 3000)

            except Exception as e:
                logger.exception('Error during watermarking')
                QMessageBox.critical(
                    self, "Error", f"Error applying watermark: {e!s}"
                )
                self._status_bar().showMessage("Error during watermark", 3000)

        except Exception as e:
            logger.exception('Error in watermark operation')
            QMessageBox.critical(
                self, "Error", f"Error in watermark operation: {e!s}"
            )
            self._status_bar().showMessage("Error occurred", 3000)

        finally:
            self.progressBar.stop()


def main():
    try:
        app = QtWidgets.QApplication(sys.argv)
        _window = WatermarkUI()  # keep a reference so the window is not garbage-collected
        logger.info("Application started")
        sys.exit(app.exec_())
    except Exception as e:
        logger.critical("Application failed to start: %s", str(e), exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
