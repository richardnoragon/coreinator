"""Render real PDFs through the installed Chromium backend and PyQt interface."""
from __future__ import annotations

import contextlib
import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import fitz
import pytest

from src.tools.pdf_tools.pdf_conversion._support.html_renderer import render_pdf
from src.tools.pdf_tools.pdf_conversion.convert_html_to_pdf import HtmlToPdfConverter

HTML = """<!doctype html><title>Coreinator render</title><h1>Coreinator document</h1>
<script>document.body.append('JavaScript rendered successfully');</script>"""


@pytest.fixture
def local_page():
    requested = threading.Event()
    release = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/slow":
                requested.set()
                release.wait(10)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            with contextlib.suppress(OSError):
                self.wfile.write(HTML.encode())

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", requested
    finally:
        release.set()
        server.shutdown()
        server.server_close()
        thread.join(2)


def pdf_text(path):
    with fitz.open(path) as pdf:
        assert len(pdf) >= 1
        return "".join(page.get_text() for page in pdf)


@pytest.mark.parametrize("kind", ["html", "file", "url"])
def test_real_html_and_javascript_conversion(kind, tmp_path, local_page):
    url, _ = local_page
    source_file = tmp_path / "source.html"
    source_file.write_text(HTML)
    source = {"html": HTML, "file": str(source_file), "url": url}[kind]
    output = tmp_path / f"{kind}.pdf"
    render_pdf(kind, source, str(output))
    assert "JavaScript rendered successfully" in pdf_text(output)
    assert source_file.read_text() == HTML


def test_missing_renderer_preserves_existing_output(tmp_path, monkeypatch):
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path / "missing-browser"))
    output = tmp_path / "existing.pdf"
    output.write_bytes(b"original content")
    before = set(tmp_path.iterdir())
    with pytest.raises(RuntimeError, match="Chromium could not start"):
        render_pdf("html", HTML, str(output))
    assert output.read_bytes() == b"original content"
    assert set(tmp_path.iterdir()) == before


def test_renderer_cli(tmp_path):
    output = tmp_path / "cli.pdf"
    request = {"kind": "html", "source": HTML, "destination": str(output)}
    result = subprocess.run(
        [sys.executable, "-m", "src.tools.pdf_tools.pdf_conversion._support.html_renderer"],
        input=json.dumps(request), text=True, capture_output=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["success"]
    assert "JavaScript rendered successfully" in pdf_text(output)


def test_gui_renders_pdf_without_blocking(qtbot, tmp_path, monkeypatch):
    window = HtmlToPdfConverter()
    qtbot.addWidget(window)
    output = tmp_path / "gui.pdf"
    window.htmlInput.setPlainText(HTML)
    monkeypatch.setattr(window, "save_pdf_dialog", lambda: str(output))
    window.convert_from_html()
    assert window.cancelButton.isEnabled()
    qtbot.waitUntil(lambda: not window._busy, timeout=20_000)
    assert "JavaScript rendered successfully" in pdf_text(output)
    assert "Saved" in window.statusLabel.text()


def test_gui_cancel_stops_rendering(qtbot, tmp_path, monkeypatch, local_page):
    url, requested = local_page
    window = HtmlToPdfConverter()
    qtbot.addWidget(window)
    output = tmp_path / "cancelled.pdf"
    window.urlInput.setText(url + "/slow")
    monkeypatch.setattr(window, "save_pdf_dialog", lambda: str(output))
    window.convert_from_url()
    qtbot.waitUntil(requested.is_set, timeout=10_000)
    window.cancel_conversion()
    qtbot.waitUntil(lambda: not window._busy, timeout=5000)
    assert not output.exists()
    assert "cancelled" in window.statusLabel.text().lower()


def test_gui_reports_missing_renderer(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path / "missing-browser"))
    window = HtmlToPdfConverter()
    qtbot.addWidget(window)
    output = tmp_path / "missing.pdf"
    window.htmlInput.setPlainText(HTML)
    monkeypatch.setattr(window, "save_pdf_dialog", lambda: str(output))
    window.convert_from_html()
    qtbot.waitUntil(lambda: not window._busy, timeout=10_000)
    assert "Chromium could not start" in window.statusLabel.text()
    assert not output.exists()


def test_integrated_pdf_tools_opens_shared_converter(qtbot):
    from PyQt5.QtWidgets import QWidget
    from src.tools.pdf_tools.pdf_functional_integration import PDFFunctionalIntegration

    parent = QWidget()
    qtbot.addWidget(parent)
    integration = PDFFunctionalIntegration(parent)
    integration.convert_html_to_pdf_functional()
    window = integration._html_converter
    qtbot.addWidget(window)
    assert isinstance(window, HtmlToPdfConverter)
    assert window.isVisible()
    integration.convert_html_to_pdf_functional()
    assert integration._html_converter is window
