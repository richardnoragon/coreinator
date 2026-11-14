"""Compatibility shim for legacy configuration panel imports."""

from PyQt5.QtWidgets import QWidget


class ConfigurationPanel(QWidget):
    """Placeholder configuration panel kept for legacy GUI imports."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)


__all__ = ["ConfigurationPanel"]
