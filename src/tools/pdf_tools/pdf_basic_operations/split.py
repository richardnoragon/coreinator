"""Split a PDF into several smaller PDFs.

The splitting backend is PyMuPDF (``fitz``), which is a declared dependency of
coreinator; the previous pikepdf backend was never installed, so the program
died on start.  The window can be opened in-process from PDF Utilities
(``SplitUI(initial_file=...)``) or run standalone::

    python split.py [input.pdf]
"""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

if __package__ in (None, ""):  # executed as a script: make ``src`` importable
    _PROJECT_ROOT = Path(__file__).resolve().parents[4]
    if str(_PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(_PROJECT_ROOT))

from PyQt5 import QtWidgets, uic
from PyQt5.QtWidgets import QFileDialog, QMessageBox

try:  # PyMuPDF is optional at import time so the window can explain its absence
    import fitz
except ImportError:  # pragma: no cover - depends on the environment
    fitz = None

logger = logging.getLogger(__name__)

UI_FILE = Path(__file__).with_name("split.ui")


class SplitError(Exception):
    """Raised when a split cannot be performed; the message is user-facing."""


def parse_page_ranges(ranges: str | Iterable[str], total_pages: int) -> list[tuple[int, int]]:
    """Parse ``"1-3, 5, 7-9"`` (or a list of such items) into 1-based ranges.

    Raises ``SplitError`` with a readable message for malformed or
    out-of-range items.
    """
    items = ranges.split(",") if isinstance(ranges, str) else list(ranges)
    result: list[tuple[int, int]] = []
    for raw in items:
        item = raw.strip()
        if not item:
            continue
        try:
            if "-" in item:
                start_text, end_text = item.split("-", 1)
                start, end = int(start_text), int(end_text)
            else:
                start = end = int(item)
        except ValueError:
            raise SplitError(f"Invalid page range format: '{item}' (use e.g. 1-3,5)") from None
        if not 1 <= start <= end <= total_pages:
            raise SplitError(
                f"Page range '{item}' is outside the document (1-{total_pages})"
            )
        result.append((start, end))
    if not result:
        raise SplitError("Please enter at least one page range (e.g. 1-3,5)")
    return result


def _unique_path(path: str) -> str:
    """Return *path*, or a numbered variant if it already exists (never overwrite)."""
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    counter = 2
    while os.path.exists(f"{base} ({counter}){ext}"):
        counter += 1
    return f"{base} ({counter}){ext}"


def split_pdf_file(
    input_file: str,
    output_dir: str,
    pages_per_file: int | None = None,
    page_ranges: str | Iterable[str] | None = None,
    progress_callback: Callable[[int], None] | None = None,
) -> list[str]:
    """Split *input_file* into PDFs in *output_dir* and return the written paths.

    * ``page_ranges`` - one output per range (``"1-3,5"``);
    * ``pages_per_file`` - consecutive chunks of that many pages;
    * neither - one output per page.

    ``progress_callback`` receives the completion percentage (0-100).
    Raises ``SplitError`` with a user-facing message on failure.
    """
    if fitz is None:
        raise SplitError("PDF splitting needs PyMuPDF (the 'pymupdf' package), which is not installed.")
    if not input_file or not os.path.isfile(input_file):
        raise SplitError(f"Input file not found: {input_file}")
    if pages_per_file is not None and pages_per_file <= 0:
        raise SplitError("Pages per file must be a positive number")
    try:
        source = fitz.open(input_file)
    except Exception as exc:
        raise SplitError(f"Could not open PDF: {exc}") from exc

    with source:
        if source.needs_pass:
            raise SplitError("The PDF is password protected; decrypt it first.")
        total_pages = source.page_count
        if total_pages == 0:
            raise SplitError("The PDF has no pages")

        if page_ranges:
            groups = parse_page_ranges(page_ranges, total_pages)
        elif pages_per_file:
            groups = [
                (start, min(start + pages_per_file - 1, total_pages))
                for start in range(1, total_pages + 1, pages_per_file)
            ]
        else:
            groups = [(page, page) for page in range(1, total_pages + 1)]

        os.makedirs(output_dir, exist_ok=True)
        stem = Path(input_file).stem
        written: list[str] = []
        for index, (start, end) in enumerate(groups, 1):
            suffix = f"page_{start}" if start == end else f"pages_{start}-{end}"
            target = _unique_path(os.path.join(output_dir, f"{stem}_{suffix}.pdf"))
            part = fitz.open()
            try:
                part.insert_pdf(source, from_page=start - 1, to_page=end - 1)
                part.save(target)
            finally:
                part.close()
            written.append(target)
            logger.debug("Wrote %s (pages %d-%d)", target, start, end)
            if progress_callback is not None:
                progress_callback(int(index * 100 / len(groups)))

    logger.info("Split %s into %d file(s) in %s", input_file, len(written), output_dir)
    return written


def split_pdf(
    input_file: str,
    output_dir: str,
    pages_per_file: int | None = None,
    page_ranges: list | None = None,
    progress_callback: Callable[[int], None] | None = None,
) -> bool:
    """Backward-compatible wrapper: split and report errors in a message box."""
    try:
        split_pdf_file(input_file, output_dir, pages_per_file, page_ranges, progress_callback)
    except SplitError as exc:
        logger.warning("PDF split failed: %s", exc)
        QMessageBox.critical(None, "Error", str(exc))
        return False
    except Exception as exc:
        logger.exception("Unexpected error during split operation")
        QMessageBox.critical(None, "Error", f"Unexpected error during split operation: {exc!s}")
        return False
    return True


def default_output_dir(input_file: str) -> str:
    """Folder next to the input, named after it (``report.pdf`` -> ``report_split``)."""
    path = Path(input_file)
    return str(path.with_name(f"{path.stem}_split"))


class SplitUI(QtWidgets.QMainWindow):
    """Window for :func:`split_pdf_file` built from ``split.ui``."""

    def __init__(self, initial_file: str | None = None, parent=None, show: bool = True):
        super().__init__(parent)
        uic.loadUi(str(UI_FILE), self)
        self.current_file: str | None = None
        self.current_output_dir: str | None = None
        self.last_outputs: list[str] = []

        # split.ui has no output-folder row; add it under the input row.
        self.outputDirEdit = QtWidgets.QLineEdit(self)
        self.outputDirEdit.setObjectName("outputDirEdit")
        self.outputDirEdit.setPlaceholderText("Output folder...")
        self.outputDirEdit.setAccessibleName("Output folder")
        self.outputDirEdit.textChanged.connect(self._output_dir_edited)
        self.browseOutputButton = QtWidgets.QPushButton("Output Folder...", self)
        self.browseOutputButton.setObjectName("browseOutputButton")
        output_row = QtWidgets.QHBoxLayout()
        output_row.addWidget(self.outputDirEdit)
        output_row.addWidget(self.browseOutputButton)
        self.leftLayout.insertLayout(1, output_row)

        self.browseButton.clicked.connect(self.browse_file)
        self.browseOutputButton.clicked.connect(self.browse_output_dir)
        self.splitButton.clicked.connect(self.split_pdf)
        self.actionExit.triggered.connect(self.close)
        self.customRangeRadio.toggled.connect(self.rangeEdit.setEnabled)
        self.fixedPagesRadio.toggled.connect(self.pagesSpinBox.setEnabled)
        self.splitButton.setEnabled(False)

        if fitz is None:
            self._report("PDF splitting needs PyMuPDF (the 'pymupdf' package), which is not installed.")
        if initial_file:
            self.set_input_file(initial_file)
        if show:
            self.show()

    # -- state -----------------------------------------------------------------
    def _status_bar(self) -> QtWidgets.QStatusBar:
        bar = self.statusBar()
        if bar is None:
            bar = QtWidgets.QStatusBar(self)
            self.setStatusBar(bar)
        return bar

    def _report(self, message: str) -> None:
        self.outputText.append(message)
        self._status_bar().showMessage(message, 5000)

    def set_input_file(self, path: str) -> None:
        self.current_file = path
        self.inputFileEdit.setText(path)
        if not self.outputDirEdit.text().strip():
            self.outputDirEdit.setText(default_output_dir(path))
        if fitz is not None and os.path.isfile(path):
            try:
                with fitz.open(path) as doc:
                    pages = doc.page_count
                self.pageLabel.setText(f"{pages} page(s)")
                self.pagesSpinBox.setMaximum(max(1, pages))
            except (RuntimeError, ValueError, OSError) as exc:  # shown; split refuses too
                self._report(f"Could not open PDF: {exc}")
        self.update_split_button()

    def _output_dir_edited(self, text: str) -> None:
        self.current_output_dir = text.strip() or None
        self.update_split_button()

    def update_split_button(self) -> None:
        """Enable split only when an input file and output folder are set."""
        self.splitButton.setEnabled(
            bool(fitz is not None and self.current_file and self.current_output_dir)
        )

    # -- slots -----------------------------------------------------------------
    def browse_file(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(self, "Select PDF File", "", "PDF Files (*.pdf)")
        if filename:
            self.set_input_file(filename)

    def browse_output_dir(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "Select Output Directory")
        if directory:
            self.outputDirEdit.setText(directory)

    def split_options(self) -> tuple[int | None, str | None]:
        """Return ``(pages_per_file, page_ranges)`` from the option radios."""
        if self.customRangeRadio.isChecked():
            return None, self.rangeEdit.text().strip()
        if self.fixedPagesRadio.isChecked():
            return int(self.pagesSpinBox.value()), None
        return None, None

    def split_pdf(self) -> None:
        if not self.current_file or not self.current_output_dir:
            QMessageBox.warning(self, "Split PDF", "Please select both an input file and an output folder.")
            return
        pages_per_file, page_ranges = self.split_options()
        if self.customRangeRadio.isChecked() and not page_ranges:
            QMessageBox.warning(self, "Split PDF", "Please enter page ranges (e.g. 1-3,5).")
            return
        self.splitButton.setEnabled(False)
        self._status_bar().showMessage("Splitting PDF...")
        try:
            outputs = split_pdf_file(
                self.current_file,
                self.current_output_dir,
                pages_per_file=pages_per_file,
                page_ranges=page_ranges,
                progress_callback=self._progress,
            )
        except SplitError as exc:
            self._report(f"Split failed: {exc}")
            QMessageBox.warning(self, "Split PDF", f"Split failed:\n{exc}")
            return
        except Exception as exc:
            logger.exception("Unexpected error during split operation")
            self._report(f"Split failed: {exc}")
            QMessageBox.critical(self, "Split PDF", f"Unexpected error during split:\n{exc}")
            return
        finally:
            self.update_split_button()
        self.last_outputs = outputs
        names = "\n".join(f"  {os.path.basename(p)}" for p in outputs)
        self._report(f"Created {len(outputs)} file(s) in {self.current_output_dir}:\n{names}")
        QMessageBox.information(
            self,
            "Split PDF",
            f"PDF split into {len(outputs)} file(s).\nOutput folder: {self.current_output_dir}",
        )

    def _progress(self, percent: int) -> None:
        self._status_bar().showMessage(f"Splitting PDF... {percent}%")
        QtWidgets.QApplication.processEvents()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    app = QtWidgets.QApplication(sys.argv)
    initial = sys.argv[1] if len(sys.argv) > 1 else None
    _window = SplitUI(initial_file=initial)  # keep a reference
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
