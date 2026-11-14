"""GUI components for coreinator."""

from typing import Any

error_handler: Any = None

try:
    from ..core.error_handler import error_handler
except ImportError:  # pragma: no cover - optional GUI runtime not installed
    error_handler = None
