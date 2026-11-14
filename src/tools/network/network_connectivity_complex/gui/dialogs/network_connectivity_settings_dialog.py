"""Compatibility shim for legacy dialog imports."""

from PyQt5.QtWidgets import QDialog


class NetworkConnectivitySettingsDialog(QDialog):
    """Placeholder dialog kept for compatibility."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)


__all__ = ["NetworkConnectivitySettingsDialog"]
