"""Compatibility entry point for table extraction in PDF Utilities.

The standalone Camelot window has been retired. The shared PDF engine keeps
Camelot optional and can use pdfplumber instead.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def extract_tables(input_file: str, output_folder: str | None = None, **kwargs: Any) -> bool:
    """Forward legacy CSV extraction calls to the shared table workflow."""
    from src.tools.pdf_tools.table_extraction import extract_tables_to_directory

    output_folder = output_folder or str(Path(input_file).with_suffix("")) + "_tables"
    options = {"method": "camelot", "camelot_options": kwargs}
    try:
        return bool(extract_tables_to_directory(input_file, output_folder, options))
    except (OSError, ValueError) as exc:
        logger.error("Table extraction failed: %s", exc)
        return False


def __getattr__(name: str) -> Any:
    if name == "TableExtractorWindow":
        from src.tools.pdf_tools.widgets.enhanced_pdf_tools_widget import EnhancedPDFToolsWidget
        return EnhancedPDFToolsWidget
    raise AttributeError(name)


def main() -> int:
    import sys

    from PyQt5.QtWidgets import QApplication

    from src.tools.pdf_tools.widgets.enhanced_pdf_tools_widget import EnhancedPDFToolsWidget

    app = QApplication.instance() or QApplication(sys.argv)
    window = EnhancedPDFToolsWidget()
    if len(sys.argv) > 1:
        window.state_manager.current_file = sys.argv[1]
    window.show()
    return app.exec_()


if __name__ == "__main__":
    # Preserve direct execution of this old script from any working directory.
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
    raise SystemExit(main())
