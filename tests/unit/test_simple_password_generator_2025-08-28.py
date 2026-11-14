"""Unit tests for the simple password generator window.

Target: ``src.tools.security.password_generator.password_generator``.

The window is built for real (offscreen Qt); dialogs/toasts are patched so
nothing modal opens and the clipboard is the offscreen platform clipboard.
"""

import string
from unittest.mock import patch

import pytest
from PyQt5.QtWidgets import QApplication

import src.tools.security.password_generator.password_generator as pg
from src.tools.security.password_generator.password_generator import (
    SimplePasswordGeneratorGUI,
)

SYMBOLS = "!@#$%^&*()_+-=[]{}|;:,.<>?"
AMBIGUOUS = "0Ol1I"


@pytest.fixture
def window(qapp, qtbot):
    gui = SimplePasswordGeneratorGUI()
    qtbot.addWidget(gui)
    return gui


def set_options(gui, upper=False, lower=False, numbers=False, symbols=False, exclude=False):
    gui.include_uppercase.setChecked(upper)
    gui.include_lowercase.setChecked(lower)
    gui.include_numbers.setChecked(numbers)
    gui.include_symbols.setChecked(symbols)
    gui.exclude_ambiguous.setChecked(exclude)


def test_initial_state_generates_a_password(window):
    assert window.length_spin.value() == 16
    assert window.count_spin.value() == 5
    assert len(window.password_display.text()) == 16
    assert window.health_check() is True


@pytest.mark.parametrize(
    "options,expected",
    [
        (dict(upper=True), string.ascii_uppercase),
        (dict(lower=True), string.ascii_lowercase),
        (dict(numbers=True), string.digits),
        (dict(symbols=True), SYMBOLS),
        (dict(upper=True, lower=True, numbers=True, symbols=True),
         string.ascii_uppercase + string.ascii_lowercase + string.digits + SYMBOLS),
    ],
)
def test_character_set_follows_options(window, options, expected):
    set_options(window, **options)
    assert window.get_character_set() == expected


def test_exclude_ambiguous_removes_lookalikes(window):
    set_options(window, upper=True, lower=True, numbers=True, exclude=True)
    chars = window.get_character_set()
    assert not set(AMBIGUOUS) & set(chars)
    assert "A" in chars and "a" in chars and "2" in chars


def test_no_character_types_selected(window):
    set_options(window)
    assert window.get_character_set() == ""


def test_generate_password_respects_length_and_alphabet(window):
    set_options(window, numbers=True)
    window.length_spin.setValue(32)
    window.generate_password()
    password = window.password_display.text()
    assert len(password) == 32
    assert set(password) <= set(string.digits)


def test_generate_password_uses_secrets(window):
    set_options(window, lower=True)
    window.length_spin.setValue(4)
    with patch.object(pg.secrets, "choice", side_effect=["a", "b", "c", "d"]) as choice:
        window.generate_password()
    assert window.password_display.text() == "abcd"
    assert choice.call_count == 4


def test_generate_password_without_options_warns(window):
    set_options(window)
    window.password_display.setText("unchanged")
    with patch.object(pg, "Modal") as modal:
        window.generate_password()
    modal.assert_called_once()
    assert "at least one character type" in modal.call_args[0][1]
    assert window.password_display.text() == "unchanged"


def test_generate_multiple_passwords(window):
    set_options(window, upper=True, numbers=True)
    window.length_spin.setValue(10)
    window.count_spin.setValue(7)
    window.generate_multiple_passwords()
    passwords = window.multiple_display.toPlainText().split("\n")
    assert len(passwords) == 7
    allowed = set(string.ascii_uppercase + string.digits)
    assert all(len(p) == 10 and set(p) <= allowed for p in passwords)


def test_generate_multiple_without_options_warns(window):
    set_options(window)
    with patch.object(pg, "Modal") as modal:
        window.generate_multiple_passwords()
    modal.assert_called_once()
    assert window.multiple_display.toPlainText() == ""


def test_copy_password_to_clipboard(window):
    window.password_display.setText("S3cret!")
    with patch.object(pg, "ToastNotification") as toast:
        window.copy_password()
    assert QApplication.clipboard().text() == "S3cret!"
    toast.return_value.show_message.assert_called_once_with(
        "Password copied to clipboard!", "success"
    )


def test_copy_without_password_warns(window):
    window.password_display.setText("")
    with patch.object(pg, "ToastNotification") as toast:
        window.copy_password()
    toast.return_value.show_message.assert_called_once_with("No password to copy!", "warning")
