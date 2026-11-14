"""Table-to-CSV extraction through the shared PDF engine.

A new output directory is published only after every table is exported.
"""
from __future__ import annotations

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from typing import Any

from src.core.workflows import WorkflowCancelled


class _CancellationTracker:
    def __init__(self, cancel: Event) -> None:
        self.cancel = cancel

    def is_cancelled(self) -> bool:
        return self.cancel.is_set()

    def update_progress(self, step: int, message: str = "") -> None:
        pass


def extract_tables_to_directory(
    input_file: str,
    output_dir: str,
    options: dict[str, Any] | None = None,
    cancel: Event | None = None,
) -> list[str]:
    """Export all tables to a new folder, preserving existing outputs."""
    from src.tools.pdf_tools.engines.extraction_engine import PDFExtractionEngine

    cancel = cancel if cancel is not None else Event()
    destination = Path(output_dir).absolute()
    if cancel.is_set():
        raise WorkflowCancelled()
    if destination.exists():
        raise FileExistsError("Choose a new output folder; existing folders are preserved.")
    if not destination.parent.is_dir():
        raise FileNotFoundError("The output folder's parent directory does not exist.")
    engine = PDFExtractionEngine()
    try:
        with TemporaryDirectory(prefix=".pdf-tables-", dir=destination.parent) as temporary:
            result = engine.table_extraction.execute(
                input_file, temporary, options, _CancellationTracker(cancel)
            )
            if cancel.is_set():
                raise WorkflowCancelled()
            if not result.success:
                raise ValueError(result.error_message or "Table extraction failed.")
            if not result.output_files:
                return []
            # Reserve the destination before moving files; never replace an
            # existing directory, including one created during extraction.
            destination.mkdir()
            published: list[Path] = []
            try:
                for output in result.output_files:
                    target = destination / Path(output).name
                    if cancel.is_set():
                        raise WorkflowCancelled()
                    os.rename(output, target)
                    published.append(target)
            except BaseException:
                for target in published:
                    target.unlink()
                destination.rmdir()
                raise
            return [str(path) for path in published]
    finally:
        engine.file_manager.cleanup_temp_files()
