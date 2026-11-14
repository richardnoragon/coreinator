"""Compatibility system utilities for diagnostics monitoring."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


class SystemUtils:
    """Platform helpers kept for legacy diagnostics imports."""

    @staticmethod
    def is_windows() -> bool:
        return os.name == "nt"

    @staticmethod
    def is_macos() -> bool:
        return os.uname().sysname.lower() == "darwin" if hasattr(os, "uname") else False

    @staticmethod
    def is_linux() -> bool:
        return os.name == "posix" and not SystemUtils.is_macos()

    @staticmethod
    def get_temp_directory() -> str:
        return tempfile.gettempdir()

    @staticmethod
    def get_config_directory() -> str:
        if SystemUtils.is_windows():
            return str(Path.home() / "AppData" / "Roaming" / "RFU" / "DiagnosticsMonitoring")
        if SystemUtils.is_macos():
            return str(Path.home() / "Library" / "Application Support" / "RFU" / "DiagnosticsMonitoring")
        return str(Path.home() / ".config" / "rfu" / "diagnostics_monitoring")
