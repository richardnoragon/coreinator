"""Advanced Folders toolbar and menu managers."""

import pytest
from PyQt5.QtWidgets import QMainWindow

from src.tools.file_management.advanced_folders.gui.menu_manager import (
    AdvancedFoldersMenuManager,
)
from src.tools.file_management.advanced_folders.gui.toolbar_manager import (
    AdvancedFoldersToolbar,
)

# Toolbar/menu configuration persists through the preference store.
pytestmark = pytest.mark.usefixtures("isolated_app_state")


@pytest.fixture
def toolbar_manager(qapp):
    manager = AdvancedFoldersToolbar()
    yield manager
    manager.cleanup()


@pytest.fixture
def menu_manager(qapp):
    manager = AdvancedFoldersMenuManager()
    yield manager
    manager.cleanup()


@pytest.fixture
def main_window(qtbot):
    window = QMainWindow()
    qtbot.addWidget(window)
    return window


def test_toolbar_manager_actions_and_context(toolbar_manager):
    assert toolbar_manager.toolbar_sections
    for action_id in ("new_folder", "quick_search", "preferences"):
        assert action_id in toolbar_manager.action_registry

    toolbar_manager.enable_action("new_folder", False)
    assert toolbar_manager.action_registry["new_folder"].enabled is False
    toolbar_manager.enable_action("new_folder", True)
    assert toolbar_manager.action_registry["new_folder"].enabled is True

    toolbar_manager.set_context("search_results")
    assert toolbar_manager.current_context == "search_results"


def test_menu_manager_items(menu_manager):
    for menu_id in ("file", "edit", "view", "search", "tools", "help"):
        assert menu_id in menu_manager.menu_definitions

    menu_manager.enable_menu_item("new_folder", False)
    assert menu_manager.menu_items["new_folder"].enabled is False
    menu_manager.enable_menu_item("new_folder", True)
    assert menu_manager.menu_items["new_folder"].enabled is True

    menu_manager.set_menu_item_checked("view_details", False)
    assert menu_manager.menu_items["view_details"].checked is False
    menu_manager.set_menu_item_checked("view_details", True)
    assert menu_manager.menu_items["view_details"].checked is True


def test_toolbar_creation(main_window):
    manager = AdvancedFoldersToolbar(main_window)
    try:
        toolbar = manager.create_main_toolbar(main_window)
        assert toolbar.objectName() == "AdvancedFoldersMainToolbar"
        assert toolbar.actions()

        quick_access = manager.create_quick_access_bar(main_window)
        assert quick_access.objectName() == "QuickAccessBar"
    finally:
        manager.cleanup()


def test_menu_bar_creation(main_window):
    manager = AdvancedFoldersMenuManager(main_window)
    try:
        menu_bar = manager.create_menu_bar(main_window)
        assert menu_bar.objectName() == "AdvancedFoldersMenuBar"
        titles = [action.text().replace("&", "") for action in menu_bar.actions()]
        assert "File" in titles and "Help" in titles
    finally:
        manager.cleanup()


def test_action_signals_are_forwarded(toolbar_manager, menu_manager, qtbot):
    with qtbot.waitSignal(toolbar_manager.actionTriggered) as toolbar_signal:
        toolbar_manager.actionTriggered.emit("test_action", "test_data")
    with qtbot.waitSignal(menu_manager.menuItemTriggered) as menu_signal:
        menu_manager.menuItemTriggered.emit("test_item", "test_data")

    assert toolbar_signal.args == ["test_action", "test_data"]
    assert menu_signal.args == ["test_item", "test_data"]


def test_toolbar_visibility_persists(toolbar_manager):
    toolbar_manager.set_action_visible("new_folder", False)
    toolbar_manager.save_toolbar_config()

    reloaded = AdvancedFoldersToolbar()
    try:
        assert reloaded.action_registry["new_folder"].visible is True  # defaults first
        reloaded.load_toolbar_config()
        assert reloaded.action_registry["new_folder"].visible is False
        assert reloaded.action_registry["quick_search"].visible is True
    finally:
        reloaded.cleanup()


def test_menu_state_persists(menu_manager):
    menu_manager.enable_menu_item("save_config", False)
    menu_manager.save_menu_config()

    reloaded = AdvancedFoldersMenuManager()
    try:
        reloaded.load_menu_config()
        assert reloaded.menu_items["save_config"].enabled is False
        assert reloaded.menu_items["new_folder"].enabled is True
    finally:
        reloaded.cleanup()
