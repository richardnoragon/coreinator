"""Compatibility wrapper for the legacy Advanced Folders main widget import."""

from ..ui.advanced_folders_widget import AdvancedFoldersGUI, AdvancedFoldersWidget

AdvancedFoldersMainWidget = AdvancedFoldersGUI

__all__ = ["AdvancedFoldersGUI", "AdvancedFoldersMainWidget", "AdvancedFoldersWidget"]
