"""
src.tools.network.transfer package
"""

from typing import Any

NetworkTransferGUI: type[Any] | None = None
try:
    from .network_transfer import NetworkTransferGUI as _NetworkTransferGUI

    NetworkTransferGUI = _NetworkTransferGUI
except ImportError as exc:  # pragma: no cover - optional import path
    print(f"Warning: Could not import NetworkTransferGUI: {exc}")

__all__: list[str] = []
if NetworkTransferGUI is not None:
    __all__.append("NetworkTransferGUI")
