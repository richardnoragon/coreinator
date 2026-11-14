"""Compatibility shim for legacy widget imports."""

from src.tools.network.network_connectivity_complex.tools.wifi_analyzer import WiFiAnalyzer


class WiFiAnalyzerWidget(WiFiAnalyzer):
    """Backward-compatible alias used by older GUI imports."""

    pass


__all__ = ["WiFiAnalyzerWidget"]
