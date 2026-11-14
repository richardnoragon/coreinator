"""Compatibility shim: src.core.logging_manager must resolve to the canonical owner."""

from __future__ import annotations

import importlib
import sys

_canonical = importlib.import_module("src.log_manager")
from src.log_manager import (
    CustomRotatingFileHandler,
    LogManager,
    get_log_manager,
    get_log_manager_instance,
)

sys.modules[__name__] = _canonical

__all__ = [
    "CustomRotatingFileHandler",
    "LogManager",
    "get_log_manager",
    "get_log_manager_instance",
]
