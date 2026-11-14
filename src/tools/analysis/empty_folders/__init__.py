"""Convenience exports for the Empty Folders analysis tool."""

import logging
from typing import Any

logger = logging.getLogger(__name__)

_import_error: Exception | None = None


class _UnavailableEmptyFoldersGUI:
    """Placeholder that surfaces the original import error when instantiated."""

    def __init__(self, *args, **kwargs):
        raise ImportError("The Empty Folders GUI could not be imported.") from _import_error


EmptyFoldersGUI: type[Any]

try:
    from .empty_folders import EmptyFoldersGUI as _EmptyFoldersGUI

    EmptyFoldersGUI = _EmptyFoldersGUI
except Exception as exc:  # pragma: no cover - defensive guard
    logger.warning("Empty Folders GUI import failed", exc_info=True)
    _import_error = exc
    EmptyFoldersGUI = _UnavailableEmptyFoldersGUI


__all__ = ["EmptyFoldersGUI"]
