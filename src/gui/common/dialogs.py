"""Common dialog utilities for the application."""

import logging
from pathlib import Path

from PyQt5.QtWidgets import (
    QFileDialog,
    QInputDialog,
    QMessageBox,
    QWidget,
)

from src.core.runtime_env import interactive_dialogs_allowed

from .settings import AppearanceSettings
from .styles import Theme, get_base_styles

DEFAULT_FILE_FILTER = "All Files (*.*)"


def _resolve_theme() -> Theme:
    settings = AppearanceSettings()
    return settings.theme


def _style_message_box(message_box: QMessageBox, message: str) -> None:
    """Apply shared styling and accessible metadata to QMessageBox."""

    theme = _resolve_theme()
    font_size = AppearanceSettings().font_size
    message_box.setStyleSheet(get_base_styles(theme=theme, font_size=font_size))
    title = message_box.windowTitle() or "Dialog"
    message_box.setAccessibleName(f"{title} dialog")
    message_box.setAccessibleDescription(message)


def show_error_dialog(
    message: str, title: str = "Error", parent: QWidget | None = None
) -> None:
    """Show an error message dialog.

    Args:
        message: Error message to display
        title: Dialog title
        parent: Parent widget
    """
    if not interactive_dialogs_allowed():
        logging.getLogger(__name__).error("%s: %s", title, message)
        return

    dialog = QMessageBox(parent)
    dialog.setIcon(QMessageBox.Critical)
    dialog.setWindowTitle(title)
    dialog.setText(message)
    dialog.setStandardButtons(QMessageBox.Ok)
    _style_message_box(dialog, message)
    dialog.exec_()


def show_info_dialog(
    message: str, title: str = "Information", parent: QWidget | None = None
) -> None:
    """Show an information message dialog.

    Args:
        message: Information message to display
        title: Dialog title
        parent: Parent widget
    """
    if not interactive_dialogs_allowed():
        logging.getLogger(__name__).info("%s: %s", title, message)
        return

    dialog = QMessageBox(parent)
    dialog.setIcon(QMessageBox.Information)
    dialog.setWindowTitle(title)
    dialog.setText(message)
    dialog.setStandardButtons(QMessageBox.Ok)
    _style_message_box(dialog, message)
    dialog.exec_()


def show_warning_dialog(
    message: str, title: str = "Warning", parent: QWidget | None = None
) -> None:
    """Show a warning message dialog.

    Args:
        message: Warning message to display
        title: Dialog title
        parent: Parent widget
    """
    if not interactive_dialogs_allowed():
        logging.getLogger(__name__).warning("%s: %s", title, message)
        return

    dialog = QMessageBox(parent)
    dialog.setIcon(QMessageBox.Warning)
    dialog.setWindowTitle(title)
    dialog.setText(message)
    dialog.setStandardButtons(QMessageBox.Ok)
    _style_message_box(dialog, message)
    dialog.exec_()


def show_question_dialog(
    message: str,
    title: str = "Question",
    parent: QWidget | None = None,
    default_no: bool = True,
) -> bool:
    """Show a yes/no question dialog.

    Args:
        message: Question to display
        title: Dialog title
        parent: Parent widget
        default_no: True to make No the default button

    Returns:
        True if Yes was clicked, False otherwise
    """
    default = QMessageBox.No if default_no else QMessageBox.Yes
    if not interactive_dialogs_allowed():
        logging.getLogger(__name__).warning("%s: %s", title, message)
        return False

    dialog = QMessageBox(parent)
    dialog.setIcon(QMessageBox.Question)
    dialog.setWindowTitle(title)
    dialog.setText(message)
    dialog.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    dialog.setDefaultButton(default)
    _style_message_box(dialog, message)
    reply = dialog.exec_()
    return bool(reply == QMessageBox.Yes)


def get_open_file_name(
    caption: str,
    directory: str | Path = "",
    file_filter: str = DEFAULT_FILE_FILTER,
    parent: QWidget | None = None,
) -> Path | None:
    """Get a file name for opening.

    Args:
        caption: Dialog title
        directory: Starting directory
        file_filter: File type filter
        parent: Parent widget

    Returns:
        Selected file path or None if cancelled
    """
    file_name, _ = QFileDialog.getOpenFileName(
        parent, caption, str(directory), file_filter
    )
    return Path(file_name) if file_name else None


def get_save_file_name(
    caption: str,
    directory: str | Path = "",
    file_filter: str = DEFAULT_FILE_FILTER,
    parent: QWidget | None = None,
) -> Path | None:
    """Get a file name for saving.

    Args:
        caption: Dialog title
        directory: Starting directory
        file_filter: File type filter
        parent: Parent widget

    Returns:
        Selected file path or None if cancelled
    """
    file_name, _ = QFileDialog.getSaveFileName(
        parent, caption, str(directory), file_filter
    )
    return Path(file_name) if file_name else None


def get_existing_directory(
    parent: QWidget | None = None,
    caption: str = "Select Directory",
    directory: str | Path = "",
    options: QFileDialog.Options = QFileDialog.ShowDirsOnly
    | QFileDialog.DontResolveSymlinks,
) -> Path | None:
    """Get an existing directory path.

    Args:
        parent: Parent widget for the dialog
        caption: Dialog title
        directory: Starting directory
        options: QFile dialog options

    Returns:
        Selected directory path or None if cancelled
    """
    dir_name = QFileDialog.getExistingDirectory(
        parent,
        caption,
        str(directory),
        options,
    )
    return Path(dir_name) if dir_name else None


def get_open_file_names(
    caption: str,
    directory: str | Path = "",
    file_filter: str = DEFAULT_FILE_FILTER,
    parent: QWidget | None = None,
) -> list[Path]:
    """Get multiple file names for opening.

    Args:
        caption: Dialog title
        directory: Starting directory
        file_filter: File type filter
        parent: Parent widget

    Returns:
        List of selected file paths (empty if cancelled)
    """
    file_names, _ = QFileDialog.getOpenFileNames(
        parent, caption, str(directory), file_filter
    )
    return [Path(f) for f in file_names]


def get_text_input(
    prompt: str,
    title: str = "Input",
    default: str = "",
    parent: QWidget | None = None,
) -> tuple[str, bool]:
    """Show a text input dialog.

    Args:
        prompt: Text prompt to display
        title: Dialog title
        default: Default input text
        parent: Parent widget

    Returns:
        Tuple of (entered_text, ok_pressed)
    """
    value, ok = QInputDialog.getText(parent, title, prompt, text=default)
    return value, bool(ok)


def get_item_input(
    prompt: str,
    items: list[str],
    title: str = "Select Item",
    current: int = 0,
    editable: bool = False,
    parent: QWidget | None = None,
) -> tuple[str, bool]:
    """Show an item selection dialog.

    Args:
        prompt: Text prompt to display
        items: List of items to choose from
        title: Dialog title
        current: Index of current item
        editable: Whether text is editable
        parent: Parent widget

    Returns:
        Tuple of (selected_item, ok_pressed)
    """
    value, ok = QInputDialog.getItem(parent, title, prompt, items, current, editable)
    return value, bool(ok)


def get_int_input(
    prompt: str,
    title: str = "Input",
    default: int = 0,
    min_val: int = -2147483647,
    max_val: int = 2147483647,
    step: int = 1,
    parent: QWidget | None = None,
) -> tuple[int, bool]:
    """Show an integer input dialog.

    Args:
        prompt: Text prompt to display
        title: Dialog title
        default: Default value
        min_val: Minimum allowed value
        max_val: Maximum allowed value
        step: Step size for spinbox
        parent: Parent widget

    Returns:
        Tuple of (entered_value, ok_pressed)
    """
    value, ok = QInputDialog.getInt(
        parent, title, prompt, default, min_val, max_val, step
    )
    return value, bool(ok)


def get_double_input(
    prompt: str,
    title: str = "Input",
    default: float = 0.0,
    min_val: float = -2147483647.0,
    max_val: float = 2147483647.0,
    decimals: int = 2,
    parent: QWidget | None = None,
) -> tuple[float, bool]:
    """Show a float input dialog.

    Args:
        prompt: Text prompt to display
        title: Dialog title
        default: Default value
        min_val: Minimum allowed value
        max_val: Maximum allowed value
        decimals: Number of decimal places
        parent: Parent widget

    Returns:
        Tuple of (entered_value, ok_pressed)
    """
    value, ok = QInputDialog.getDouble(
        parent, title, prompt, default, min_val, max_val, decimals
    )
    return value, bool(ok)
