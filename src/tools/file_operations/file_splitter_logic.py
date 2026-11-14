"""Compatibility wrapper for the file splitter logic module.

This keeps the historical import contract
``src.tools.file_operations.file_splitter_logic`` working while the package
implementation lives under ``src/tools/file_operations/file_splitter/``.
"""

# Re-export the package's canonical module contents for compatibility imports.
from .file_splitter.file_splitter_logic import *
from .file_splitter.file_splitter_logic import (
    CHUNK_RW_SIZE,
    METADATA_FILENAME,
    PART_EXTENSION,
    FileSplitterError,
    FileSplitterIOError,
    FileSplitterLogic,
    FileSplitterSecurityError,
    FileSplitterValidationError,
    FileSplitterWorkerThread,
    _create_secure_temp_dir,
    _is_safe_path,
    _validate_and_sanitize_path,
)

__all__ = [
    "CHUNK_RW_SIZE",
    "METADATA_FILENAME",
    "PART_EXTENSION",
    "FileSplitterError",
    "FileSplitterIOError",
    "FileSplitterLogic",
    "FileSplitterSecurityError",
    "FileSplitterValidationError",
    "FileSplitterWorkerThread",
    "_create_secure_temp_dir",
    "_is_safe_path",
    "_validate_and_sanitize_path",
]
