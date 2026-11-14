"""Lightweight compatibility storage for diagnostics monitoring."""

from __future__ import annotations


class DataStorage:
    """Small in-memory storage helper used by legacy diagnostics imports."""

    def __init__(self) -> None:
        self._items: dict[str, object] = {}

    def get(self, key: str, default: object | None = None) -> object | None:
        return self._items.get(key, default)

    def set(self, key: str, value: object) -> None:
        self._items[key] = value

    def delete(self, key: str) -> None:
        self._items.pop(key, None)

    def clear(self) -> None:
        self._items.clear()
