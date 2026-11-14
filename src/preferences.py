"""Compatibility preferences dialog for the hub.

This module preserves the historic ``src.preferences`` import path used by the
hub while delegating the actual storage and sharing logic to the canonical
``src.core.preferences`` package.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

try:
    from PyQt5.QtWidgets import (
        QDialog,
        QDialogButtonBox,
        QLabel,
        QPlainTextEdit,
        QVBoxLayout,
    )
except ImportError:  # pragma: no cover - imported only from Qt-capable paths
    if not TYPE_CHECKING:
        QDialog = object
        QDialogButtonBox = object
        QLabel = object
        QPlainTextEdit = object
        QVBoxLayout = object


class PreferencesViewDialog(QDialog):
    """Minimal compatibility dialog for session preferences.

    The hub uses this as a stable entry point while the richer preferences UI
    continues to evolve.
    """

    def __init__(self, *, database_path: str | Path, session, parent=None):
        super().__init__(parent)
        self._database_path = Path(database_path)
        self._session = session
        self.setWindowTitle("Preferences")
        self.setModal(True)
        self.resize(640, 320)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        title = QLabel("Preferences")
        title.setStyleSheet("font-weight: 600; font-size: 16px;")
        layout.addWidget(title)

        summary = QPlainTextEdit()
        summary.setReadOnly(True)
        summary.setPlainText(self._build_summary())
        layout.addWidget(summary)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _build_summary(self) -> str:
        username = self._session_value("username")
        if not username:
            username = self._session_value("user")
        if not username and hasattr(self._session, "get"):
            username = self._session.get("username")
            if not username:
                username = self._session.get("user")
        if not username:
            username = "unknown"

        return (
            "Preferences view is available as a compatibility surface.\n\n"
            f"User: {username}\n"
            f"Identity database: {self._database_path}\n\n"
            "The shared preference storage and export logic live in the "
            "canonical src.core.preferences package."
        )

    def _session_value(self, key: str):
        if isinstance(self._session, dict):
            return self._session.get(key)
        return getattr(self._session, key, None)
