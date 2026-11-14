"""Compatibility shim for GUI platform-network imports."""

from src.tools.network.network_connectivity_complex.core.platform_network import *  # noqa: F401,F403

__all__ = [
    "NetworkInterface",
    "NetworkStats",
    "NetworkConnectionState",
    "PlatformNetworkDetector",
]
