"""Advanced Folders "week 6" GUI components: preview pane, shortcuts,
accessibility and the backend/search/UI bridge chain."""

from unittest.mock import Mock, patch

import pytest
from PyQt5.QtWidgets import QWidget

from src.tools.file_management.advanced_folders.gui.accessibility_manager import (
    AccessibilityManager,
)
from src.tools.file_management.advanced_folders.gui.keyboard_shortcuts import (
    KeyboardShortcutsManager,
)
from src.tools.file_management.advanced_folders.gui.preview_pane import (
    PreviewPaneWidget,
)

pytestmark = pytest.mark.usefixtures("isolated_app_state")

_BACKEND = "src.tools.file_management.advanced_folders.integration.backend_integration"


@pytest.fixture
def parent_widget(qtbot):
    widget = QWidget()
    qtbot.addWidget(widget)
    return widget


def test_preview_pane_loads_text_file(qtbot, tmp_path):
    test_file = tmp_path / "test.txt"
    test_file.write_text("Preview me")
    widget = PreviewPaneWidget()
    qtbot.addWidget(widget)
    try:
        assert widget.objectName() == "PreviewPaneWidget"
        with qtbot.waitSignal(widget.previewLoaded, timeout=5000) as blocker:
            widget.load_file_preview(str(test_file))

        loaded_path, content = blocker.args
        assert loaded_path == str(test_file)
        assert widget.current_file_path == str(test_file)
        assert content["preview_type"] == "text"
        assert widget.status_label.text() == "Preview loaded"
    finally:
        widget.close()  # stops the loader thread


def test_keyboard_shortcuts_registration(parent_widget):
    manager = KeyboardShortcutsManager(parent_widget)
    try:
        assert manager.shortcuts, "default shortcuts are registered"
        callback = Mock()

        assert manager.register_shortcut("test_shortcut", "Test Shortcut", "Ctrl+Alt+T", callback)
        assert "test_shortcut" in manager.shortcuts
        # Duplicate ids and malformed key sequences are refused.
        assert not manager.register_shortcut("test_shortcut", "Again", "Ctrl+Alt+Y", callback)
        assert manager.unregister_shortcut("test_shortcut")
        assert "test_shortcut" not in manager.shortcuts
        assert not manager.unregister_shortcut("test_shortcut")
    finally:
        manager.shutdown()


def test_accessibility_component_registration(qapp, parent_widget, qtbot):
    manager = AccessibilityManager(qapp, parent_widget)
    try:
        assert manager.accessibility_enabled is True
        test_widget = QWidget()
        qtbot.addWidget(test_widget)

        assert manager.register_component(
            test_widget,
            accessibility_name="Test Widget",
            accessibility_description="Test widget for accessibility",
        )
        assert test_widget in manager.registered_components
        assert test_widget.accessibleName() == "Test Widget"
    finally:
        manager.shutdown()


def test_accessibility_announcements_are_queued(qapp, parent_widget):
    manager = AccessibilityManager(qapp, parent_widget)
    try:
        manager.announce("Test announcement", "polite")
        assert [a.message for a in manager.announcement_queue] == ["Test announcement"]
        assert manager.announcement_queue[0].priority == "polite"
    finally:
        manager.shutdown()


def test_backend_search_and_bridge_chain():
    from src.tools.file_management.advanced_folders.integration.realtime_search import (
        RealtimeSearchManager,
    )
    from src.tools.file_management.advanced_folders.integration.ui_data_bridge import (
        UIDataBridge,
    )

    with patch(f"{_BACKEND}.AdvancedFoldersDBManager") as db_cls, patch(
        f"{_BACKEND}.RepositoryManager"
    ) as repo_cls:
        from src.tools.file_management.advanced_folders.integration.backend_integration import (
            BackendIntegrationManager,
        )

        backend = BackendIntegrationManager()
        search = RealtimeSearchManager(backend)
        bridge = UIDataBridge(backend, search)
        try:
            assert backend.db_manager is db_cls.return_value
            repo_cls.assert_called_once_with(db_cls.return_value)
            assert backend.active_operations == {}
        finally:
            bridge.shutdown()
            search.shutdown()
            backend.shutdown()
