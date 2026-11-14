"""coreinator - Network Tools"""

from typing import Any

# Import simplified network tools directly
NetworkConnectivityGUI: type[Any] | None = None
try:
    from .connectivity import NetworkConnectivityGUI as _NetworkConnectivityGUI

    NetworkConnectivityGUI = _NetworkConnectivityGUI
except ImportError as e:
    print(f"Warning: Could not import NetworkConnectivityGUI: {e}")

NetworkScannerGUI: type[Any] | None = None
try:
    from .scanner.network_scanner import NetworkScannerGUI as _NetworkScannerGUI

    NetworkScannerGUI = _NetworkScannerGUI
except ImportError as e:
    print(f"Warning: Could not import NetworkScannerGUI: {e}")

NetworkTransferGUI: type[Any] | None = None
try:
    from .transfer.network_transfer import NetworkTransferGUI as _NetworkTransferGUI

    NetworkTransferGUI = _NetworkTransferGUI
except ImportError as e:
    print(f"Warning: Could not import NetworkTransferGUI: {e}")

__all__: list[str] = []
if NetworkConnectivityGUI is not None:
    __all__.append("NetworkConnectivityGUI")
if NetworkScannerGUI is not None:
    __all__.append("NetworkScannerGUI")
if NetworkTransferGUI is not None:
    __all__.append("NetworkTransferGUI")
