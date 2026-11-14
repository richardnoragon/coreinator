"""Compatibility shim for legacy alert panel imports."""

from PyQt5.QtWidgets import QWidget


class AlertPanel(QWidget):
    """Placeholder alert panel kept for legacy GUI imports."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)


__all__ = ["AlertPanel"]
