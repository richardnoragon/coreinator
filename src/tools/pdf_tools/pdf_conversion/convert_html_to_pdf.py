"""Convert web pages, HTML files, or HTML text to PDF with Chromium."""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

# PDF Utilities also launches this file as a standalone program.
ROOT = Path(__file__).resolve().parents[4]
if __package__ in {None, ""}:
    sys.path.insert(0, str(ROOT))

from PyQt5.QtCore import QProcess, QProcessEnvironment, QTimer
from PyQt5.QtWidgets import (
    QApplication,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.gui.components.buttons import PrimaryButton, SecondaryButton
from src.gui.safe_standard_window import SafeStandardWindow
from src.gui.scroll_layout import make_central_widget_scrollable

logger = logging.getLogger(__name__)


class HtmlToPdfConverter(SafeStandardWindow):
    """Keep the GUI responsive while a separate process renders the document."""

    def __init__(self, parent=None):
        super().__init__("HTML to PDF — coreinator", parent=parent)
        self._busy = False
        self._cancel_requested = False
        self._closing = False
        self._timed_out = False
        self._process = QProcess(self)
        self._process.finished.connect(self._finished)
        self._process.errorOccurred.connect(self._process_error)
        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.timeout.connect(self._render_timeout)
        self.tabs = QTabWidget()
        self.tabs.setAccessibleName("HTML source type")
        self.urlInput = QLineEdit()
        self.urlInput.setAccessibleName("Web page URL")
        self.urlInput.setPlaceholderText("https://example.com")
        url_tab = QWidget()
        url_form = QFormLayout(url_tab)
        url_form.addRow("Web page URL", self.urlInput)
        self.tabs.addTab(url_tab, "URL")
        self.fileInput = QLineEdit()
        self.fileInput.setAccessibleName("HTML file")
        self.browseButton = SecondaryButton("Browse…")
        self.browseButton.clicked.connect(self.browse_file)
        file_tab = QWidget()
        file_form = QFormLayout(file_tab)
        file_row = QHBoxLayout()
        file_row.addWidget(self.fileInput, 1)
        file_row.addWidget(self.browseButton)
        file_form.addRow("HTML file", file_row)
        self.tabs.addTab(file_tab, "HTML file")
        html_tab = QWidget()
        html_layout = QVBoxLayout(html_tab)
        self.htmlInput = QPlainTextEdit()
        self.htmlInput.setAccessibleName("HTML text")
        self.htmlInput.setPlaceholderText("<h1>Your document</h1>")
        html_layout.addWidget(self.htmlInput)
        self.tabs.addTab(html_tab, "HTML text")
        self.main_layout.addWidget(self.tabs, 1)
        actions = QHBoxLayout()
        actions.addStretch()
        self.convertButton = PrimaryButton("Convert to PDF")
        self.convertButton.clicked.connect(self.convert_current)
        self.cancelButton = SecondaryButton("Cancel")
        self.cancelButton.setEnabled(False)
        self.cancelButton.clicked.connect(self.cancel_conversion)
        actions.addWidget(self.cancelButton)
        actions.addWidget(self.convertButton)
        self.main_layout.addLayout(actions)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("PDF conversion progress")
        self.progress.setRange(0, 0)
        self.progress.hide()
        self.main_layout.addWidget(self.progress)
        self.statusLabel = QLabel("Ready")
        self.statusLabel.setWordWrap(True)
        self.statusLabel.setAccessibleName("Conversion status")
        self.main_layout.addWidget(self.statusLabel)
        make_central_widget_scrollable(self)

    def browse_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open HTML file", "", "HTML files (*.html *.htm);;All files (*)")
        if path:
            self.fileInput.setText(path)

    def save_pdf_dialog(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save PDF", "", "PDF files (*.pdf)")
        if path and Path(path).suffix.lower() != ".pdf":
            path += ".pdf"
        return path

    def convert_current(self):
        (self.convert_from_url, self.convert_from_file, self.convert_from_html)[self.tabs.currentIndex()]()

    def convert_from_url(self):
        self._start("url", self.urlInput.text().strip())

    def convert_from_file(self):
        self._start("file", self.fileInput.text().strip())

    def convert_from_html(self):
        self._start("html", self.htmlInput.toPlainText())

    def _start(self, kind: str, source: str):
        if self._busy:
            return
        if not source.strip():
            self.show_error("Provide a URL, an HTML file, or HTML text first.")
            return
        output = self.save_pdf_dialog()
        if not output:
            return
        self._cancel_requested = False
        self._timed_out = False
        self._set_busy(True)
        self.statusLabel.setText("Rendering PDF…")
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert("PYTHONPATH", str(ROOT) + os.pathsep + environment.value("PYTHONPATH"))
        environment.insert("PLAYWRIGHT_BROWSERS_PATH", environment.value("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".playwright")))
        self._process.setProcessEnvironment(environment)
        self._process.setWorkingDirectory(str(ROOT))
        self._process.start(sys.executable, ["-m", "src.tools.pdf_tools.pdf_conversion._support.html_renderer"])
        self._process.write(json.dumps({"kind": kind, "source": source, "destination": output}).encode())
        self._process.closeWriteChannel()
        self._timeout.start(70_000)

    def _set_busy(self, busy: bool):
        self._busy = busy
        self.tabs.setEnabled(not busy)
        self.convertButton.setEnabled(not busy)
        self.cancelButton.setEnabled(busy)
        self.progress.setVisible(busy)

    def _finished(self, code: int, _status: Any):
        self._timeout.stop()
        self._set_busy(False)
        if self._timed_out:
            self.show_error("Rendering timed out. Try a simpler page or check its network connection.")
        elif self._cancel_requested:
            self.statusLabel.setText("Conversion cancelled")
        else:
            try:
                result = json.loads(bytes(self._process.readAllStandardOutput()).decode())
                if code == 0 and result.get("success"):
                    self.show_success(f"Saved {result['output']}")
                else:
                    self.show_error(result.get("error", "The renderer could not create a PDF."))
            except (ValueError, KeyError):
                logger.error("HTML renderer failed: %s", bytes(self._process.readAllStandardError()).decode(errors="replace"))
                self.show_error("The renderer could not start. See the HTML-to-PDF tool guide to repair it.")
        if self._closing:
            self.close()

    def _process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self._timeout.stop()
            self._set_busy(False)
            self.show_error("The renderer could not start. See the HTML-to-PDF tool guide to repair it.")
            if self._closing:
                self.close()

    def cancel_conversion(self):
        if self._busy:
            self._cancel_requested = True
            self.statusLabel.setText("Cancelling conversion…")
            self._process.terminate()
            QTimer.singleShot(1500, self._kill_if_running)

    def _kill_if_running(self):
        if self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.kill()

    def _render_timeout(self):
        self._timed_out = True
        self._process.kill()

    def show_error(self, message: str):
        logger.error("HTML to PDF: %s", message)
        self.statusLabel.setText(message)

    def show_success(self, message: str):
        self.statusLabel.setText(message)

    def closeEvent(self, event):
        if self._busy:
            self._closing = True
            event.ignore()
            self.cancel_conversion()
        else:
            event.accept()


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("coreinator")
    window = HtmlToPdfConverter()
    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
