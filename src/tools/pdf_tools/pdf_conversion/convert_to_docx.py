# Import Libraries
import os
import sys
from pathlib import Path
from typing import Any

from PyQt5 import QtWidgets
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QFileDialog,
    QMainWindow,
    QMessageBox,
)

from src.core.document_export import atomic_export
from src.gui import menu_surfaces
from src.gui.components.buttons import SecondaryButton
from src.rfu import font_tokens
from src.rfu.localization import bind_literal as _ui_bind
from src.rfu.localization import localized_widget as _ui_widget
from src.tools.pdf_tools.pdf_basic_operations.log_config import setup_logger

# Set up logger
logger = setup_logger(__name__)

parse: Any
try:
    from pdf2docx import parse as _parse
    parse = _parse
except ImportError:
    parse = None


def convert_pdf2docx(input_file: str, output_file: str, pages: tuple | None = None) -> bool:
    """Export to the selected DOCX path without replacing an incomplete result."""
    try:
        source = Path(input_file)
        if not source.is_file():
            raise FileNotFoundError(f"Input file '{input_file}' not found")
        if parse is None:
            raise RuntimeError('Install the pdf2docx dependency to enable this conversion.')
        page_list = None if pages is None else [int(page) for page in pages]
        if page_list is not None and any(page < 0 for page in page_list):
            raise ValueError('Page indices must be nonnegative.')
        atomic_export(output_file, [source], lambda temporary: parse(
            pdf_file=str(source), docx_file=str(temporary), pages=page_list
        ))
        logger.info('Converted PDF to DOCX: %s -> %s', input_file, output_file)
        return True
    except Exception:
        logger.exception('Error converting PDF to DOCX')
        return False


# create folder for converted files
def create_folder(folder_name: str):
    """Creates folder if it does not exist"""
    try:
        if not os.path.exists(folder_name):
            logger.info("Creating folder: %s", folder_name)
            os.makedirs(folder_name)
            return True
        return True
    except Exception:
        logger.exception('Error creating folder %s', folder_name)
        return False


# move converted files to folder
def move_files(input_file: str, output_file: str, folder_name: str):
    """Moves converted files to folder"""
    try:
        if not os.path.exists(folder_name):
            logger.warning("Destination folder does not exist: %s", folder_name)
            return False

        import shutil

        logger.info("Moving files to %s", folder_name)
        shutil.move(input_file, os.path.join(folder_name, os.path.basename(input_file)))
        shutil.move(
            output_file,
            os.path.join(folder_name, os.path.basename(output_file)),
        )
        logger.info("Files moved successfully")
        return True
    except Exception:
        logger.exception('Error moving files')
        return False


class ConvertWindow(QMainWindow):
    def __init__(self):
        try:
            super().__init__()
            self.initUI()
            logger.info("PDF to DOCX converter initialized")
        except Exception as e:
            logger.error("Failed to initialize PDF to DOCX converter: %s", str(e))
            raise

    def initUI(self):
        try:
            _ui_bind(self, 'setWindowTitle', 'Legacy.s0da0b23bb334b093')
            self.setGeometry(100, 100, 600, 400)

            # Set font for the entire application
            app_font = (
                font_tokens.get("font.body")
            )  # noqa: TH-3  application-wide font set once at startup; not per-widget theme

            QApplication.setFont(app_font)

            # Create menu bar
            menubar = self.menuBar()
            file_menu = menu_surfaces.add_menu(menubar, 'File')

            # Create actions
            open_action = _ui_widget(QAction, 'Legacy.s5b1034791ef9c5d9', 'setText', self)
            open_action.triggered.connect(self.select_pdf)

            exit_action = _ui_widget(QAction, 'Legacy.sd17d84a604994b72', 'setText', self)
            exit_action.triggered.connect(self.close)

            # Add actions to menu
            file_menu.addAction(open_action)
            file_menu.addSeparator()
            file_menu.addAction(exit_action)

            # Create central widget
            central_widget = QtWidgets.QWidget()
            self.setCentralWidget(central_widget)

            # Create layout
            layout = QtWidgets.QVBoxLayout(central_widget)

            # Add widgets
            self.status_label = _ui_widget(QtWidgets.QLabel, 'Legacy.s89899aa20a00619d', 'setText')
            layout.addWidget(self.status_label)

            select_button = _ui_widget(SecondaryButton, 'Legacy.s73e9910c56aa8c2e', 'setText')
            select_button.clicked.connect(self.select_pdf)
            layout.addWidget(select_button)

            self.progress_label = QtWidgets.QLabel("")
            layout.addWidget(self.progress_label)

            logger.debug("UI initialized successfully")

        except Exception as e:
            logger.error("Error initializing UI: %s", str(e))
            raise

    def select_pdf(self):
        try:
            input_file, _ = QFileDialog.getOpenFileName(
                self, "Select PDF File", "", "PDF Files (*.pdf)"
            )
            if input_file:
                logger.info("Selected input file: %s", input_file)
                output_file = input_file.rsplit(".", 1)[0] + ".docx"
                try:
                    self.status_label.setText(
                        f"Converting: {os.path.basename(input_file)}"
                    )
                    QApplication.processEvents()

                    result = convert_pdf2docx(input_file, output_file)

                    if not result:
                        self.status_label.setText("Conversion failed; see log for details.")
                        return
                    if result:
                        logger.info("Conversion successful: %s", output_file)
                        QMessageBox.information(
                            self,
                            "Success",
                            f"File converted successfully!\nSaved as: {os.path.basename(output_file)}",
                        )
                    self.status_label.setText("Select a PDF file to convert")

                except Exception as e:
                    logger.exception('Error converting file')
                    QMessageBox.critical(
                        self, "Error", f"Error converting file: {e!s}"
                    )
                    self.status_label.setText("Error occurred during conversion")

        except Exception as e:
            logger.exception('Error in file selection')
            QMessageBox.critical(self, "Error", f"Error selecting file: {e!s}")


if __name__ == "__main__":
    try:
        app = QApplication(sys.argv)
        window = ConvertWindow()
        window.show()
        logger.info("Application started")
        sys.exit(app.exec_())
    except Exception as e:
        logger.critical("Application failed to start: %s", str(e), exc_info=True)
        sys.exit(1)
