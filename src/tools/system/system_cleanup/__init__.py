"""
System Cleanup Module for coreinator

This module provides comprehensive Windows system optimization and cleanup
capabilities, including registry cleaning, temporary file removal, cache
clearing, and system performance optimization.

Features:
- Registry Cleaner
- Delete Windows Log Data
- Clear Program Cache
- Delete Temp Files
- Delete Old Restore Points
- Delete Memory Access Logs
- Delete Program Downloads
- Clear Windows Cache
- Clear Windows History
- Delete Backup Files
- Remove Start Menu Shortcuts
- Remove "Last Used" Shortcuts
"""

__version__ = "1.0.0"
__author__ = "Richard's File Utilities"

from typing import Any

from .core.cleanup_base import CleanupToolBase
from .core.safety_manager import SafetyManager
from .core.windows_utils import WindowsUtils

try:
    from . import system_cleanup as system_cleanup_module

    system_cleanup_gui_cls: Any = getattr(system_cleanup_module, "SystemCleanupGUI", None)
    SYSTEM_CLEANUP_GUI_AVAILABLE = True
except ImportError as exc:  # pragma: no cover - availability diagnostic
    system_cleanup_gui_cls = None
    SYSTEM_CLEANUP_GUI_AVAILABLE = False
    print(f"Warning: Could not import SystemCleanupGUI: {exc}")

SystemCleanupGUI: Any = system_cleanup_gui_cls

__all__ = [
    "CleanupToolBase",
    "WindowsUtils",
    "SafetyManager",
    "SystemCleanupGUI",
]
