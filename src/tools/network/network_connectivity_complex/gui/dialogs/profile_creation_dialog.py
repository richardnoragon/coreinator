"""Compatibility shim for legacy profile-creation dialog imports."""

from PyQt5.QtWidgets import QDialog


class ProfileCreationDialog(QDialog):
    """Placeholder dialog kept for compatibility."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)


__all__ = ["ProfileCreationDialog"]
