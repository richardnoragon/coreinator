"""Compatibility shim for legacy widget imports."""

from src.tools.network.network_connectivity_complex.tools.port_scanner import PortScanner


class PortScannerWidget(PortScanner):
    """Backward-compatible alias used by older GUI imports."""

    pass


__all__ = ["PortScannerWidget"]
