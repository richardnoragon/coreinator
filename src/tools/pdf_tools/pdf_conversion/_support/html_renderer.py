"""Isolated Chromium renderer for HTML-to-PDF requests."""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from src.core.document_export import atomic_export

ROOT = Path(__file__).resolve().parents[5]


def render_pdf(kind: str, source: str, destination: str, *, timeout_ms: int = 45_000) -> Path:
    """Render a URL, HTML file, or HTML string; publish only a complete PDF."""
    if kind not in {"url", "file", "html"}:
        raise ValueError("Choose a URL, HTML file, or HTML text.")
    if not source.strip():
        raise ValueError("Provide HTML content or a source location.")
    output = Path(destination).expanduser().resolve()
    if output.suffix.lower() != ".pdf":
        raise ValueError("Choose an output filename ending in .pdf.")
    if not output.parent.is_dir():
        raise ValueError("Choose an existing output folder.")
    sources: list[Path] = []
    if kind == "url":
        address = urlsplit(source)
        if address.scheme not in {"http", "https"} or not address.hostname:
            raise ValueError("Enter an HTTP or HTTPS URL.")
    elif kind == "file":
        input_file = Path(source).expanduser().resolve()
        if not input_file.is_file():
            raise ValueError("Choose an existing HTML file.")
        if input_file == output:
            raise ValueError("Choose a separate output file.")
        sources.append(input_file)
        source = input_file.as_uri()

    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".playwright"))
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("The HTML renderer is unavailable. Install the HTML-to-PDF dependencies listed in the tool guide.") from exc

    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=True)
        except Exception as exc:
            raise RuntimeError("Chromium could not start. Install or repair the HTML renderer using the tool guide.") from exc
        try:
            page = browser.new_page()
            page.set_default_timeout(timeout_ms)
            if kind == "html":
                page.set_content(source, wait_until="networkidle", timeout=timeout_ms)
            else:
                response = page.goto(source, wait_until="networkidle", timeout=timeout_ms)
                if response is not None and response.status >= 400:
                    raise RuntimeError(f"The source page returned HTTP {response.status}.")
            page.evaluate("document.fonts.ready")
            pdf = page.pdf(format="A4", print_background=True)
        finally:
            browser.close()
    atomic_export(output, sources, lambda temporary: temporary.write_bytes(pdf))
    return output


def main() -> int:
    try:
        request: dict[str, Any] = json.load(sys.stdin)
        output = render_pdf(request["kind"], request["source"], request["destination"])
        print(json.dumps({"success": True, "output": str(output)}))
        return 0
    except Exception as exc:
        logging.getLogger(__name__).exception("HTML rendering failed")
        print(json.dumps({"success": False, "error": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
