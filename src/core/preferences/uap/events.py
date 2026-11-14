"""Appearance-change notifications published by :class:`UAPService`.

The core layer must not depend on the GUI layer, so the service does not talk
to ``src.gui.themes.ThemeManager`` directly. Instead it publishes to the plain
callback lists here, and the GUI theme layer subscribes on start-up and turns
the notifications into Qt signals (``ThemeManager.uap_font_changed`` and
``ThemeManager.uap_geometry_changed``).

Standard-library only: importing this module never imports Qt.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

__all__ = [
    "FontListener",
    "GeometryListener",
    "publish_font_changed",
    "publish_geometry_changed",
    "subscribe_font_changed",
    "subscribe_geometry_changed",
    "unsubscribe_font_changed",
    "unsubscribe_geometry_changed",
]

log = logging.getLogger(__name__)

FontListener = Callable[[str, int], None]
GeometryListener = Callable[[int, int, int, int], None]

_font_listeners: list[FontListener] = []
_geometry_listeners: list[GeometryListener] = []


def subscribe_font_changed(listener: FontListener) -> None:
    """Call ``listener(family, size)`` whenever the UAP font changes."""
    if listener not in _font_listeners:
        _font_listeners.append(listener)


def unsubscribe_font_changed(listener: FontListener) -> None:
    if listener in _font_listeners:
        _font_listeners.remove(listener)


def subscribe_geometry_changed(listener: GeometryListener) -> None:
    """Call ``listener(width, height, x, y)`` whenever the UAP geometry changes."""
    if listener not in _geometry_listeners:
        _geometry_listeners.append(listener)


def unsubscribe_geometry_changed(listener: GeometryListener) -> None:
    if listener in _geometry_listeners:
        _geometry_listeners.remove(listener)


def publish_font_changed(family: str, size: int) -> None:
    for listener in _font_listeners.copy():  # listeners may unsubscribe
        try:
            listener(family, size)
        except Exception:  # a broken subscriber must not break preference saving
            log.exception("UAP font-change listener failed")


def publish_geometry_changed(width: int, height: int, x: int, y: int) -> None:
    for listener in _geometry_listeners.copy():  # listeners may unsubscribe
        try:
            listener(width, height, x, y)
        except Exception:  # a broken subscriber must not break preference saving
            log.exception("UAP geometry-change listener failed")
