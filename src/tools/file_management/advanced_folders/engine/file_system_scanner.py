"""Compatibility wrapper for legacy ``engine.file_system_scanner`` imports.

``ScannerConfig``, ``ScanResult`` and ``ScanWorker`` were listed here historically
but never existed in ``core.file_system_scanner``; only the real classes are
re-exported.
"""

from ..core.file_system_scanner import (
    BatchFileSystemScanner,
    FileInfo,
    FileSystemScanner,
    ScanStatistics,
)

__all__ = [
    "BatchFileSystemScanner",
    "FileInfo",
    "FileSystemScanner",
    "ScanStatistics",
]
