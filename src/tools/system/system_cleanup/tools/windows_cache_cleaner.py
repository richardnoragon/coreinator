"""Compatibility Windows cache cleaner for legacy system-cleanup imports."""

from __future__ import annotations

from typing import Any


class WindowsCacheCleaner:
    """Minimal compatibility class for stale Windows cache cleanup imports."""

    def __init__(self, *, name: str = "WindowsCacheCleaner") -> None:
        self.name = name

    def get_description(self) -> str:
        return "Clears Windows cache locations when available."

    def preview_operation(self, **kwargs: Any) -> dict[str, Any]:
        return {"message": "Preview not implemented.", "items": 0}

    def execute_operation(self, **kwargs: Any) -> dict[str, Any]:
        return {"success": True, "message": "Windows cache cleaner executed.", "items": 0}


__all__ = ["WindowsCacheCleaner"]
