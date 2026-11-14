"""Dispose editor windows whose internal models were replaced by test doubles."""
from unittest.mock import patch

import pytest
from PyQt5.QtCore import QCoreApplication, QEvent

from src.tools.file_operations.enhanced_editor.enhanced_editor import EnhancedEditor


@pytest.fixture(autouse=True)
def editor_test_cleanup(qapp):
    yield
    for window in qapp.topLevelWidgets():
        if isinstance(window, EnhancedEditor):
            with patch.object(window, "_get_unsaved_documents", return_value=[]), patch.object(window, "save_settings"):
                window.close()
            window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
