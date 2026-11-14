"""Compatibility imports for the active Advanced Folders configuration dialog.

Persistence belongs to the calling widget and its configuration manager.
"""
from PyQt5.QtWidgets import QDialog

from src.tools.file_management.advanced_folders.ui.advanced_folders_widget import (
    FolderConfigurationDialog,
)

__all__ = [
    "FolderConfigurationDialog", "create_folder_configuration",
    "edit_folder_configuration", "view_folder_configuration",
]


def create_folder_configuration(parent=None):
    dialog = FolderConfigurationDialog(parent)
    if dialog.exec_() == QDialog.Accepted:
        return dialog.get_configuration()
    return None


def edit_folder_configuration(configuration, parent=None):
    dialog = FolderConfigurationDialog(parent, configuration)
    if dialog.exec_() == QDialog.Accepted:
        return dialog.get_configuration()
    return None


def view_folder_configuration(configuration, parent=None):
    dialog = FolderConfigurationDialog(parent, configuration, read_only=True)
    dialog.exec_()
