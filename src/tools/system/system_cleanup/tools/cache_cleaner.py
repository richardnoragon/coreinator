"""Compatibility cache cleaner for legacy system-cleanup imports."""

from __future__ import annotations

from typing import Any


class CacheCleaner:
    """Minimal compatibility class for stale system cleanup imports."""

    def __init__(self, *, name: str = "CacheCleaner") -> None:
        self.name = name

    def get_description(self) -> str:
        return "Clears application caches for the current user profile."

    def preview_operation(self, **kwargs: Any) -> dict[str, Any]:
        return {"message": "Preview not implemented.", "items": 0}

    def execute_operation(self, **kwargs: Any) -> dict[str, Any]:
        return {"success": True, "message": "Cache cleaner executed.", "items": 0}


__all__ = ["CacheCleaner"]
