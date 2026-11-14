"""Compatibility widget exports for the privacy tools GUI."""

from __future__ import annotations

from PyQt5.QtWidgets import QLabel, QVBoxLayout, QWidget


class PrivacyToolWidget(QWidget):
    """Minimal widget container used by legacy privacy tool imports."""

    def __init__(self, title: str = "Privacy Tool", parent=None):
        super().__init__(parent)
        self.title = title
        layout = QVBoxLayout(self)
        label = QLabel(title)
        layout.addWidget(label)
        layout.setContentsMargins(8, 8, 8, 8)


__all__ = ["PrivacyToolWidget"]
