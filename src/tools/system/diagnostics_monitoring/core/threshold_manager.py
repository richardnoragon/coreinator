"""Compatibility threshold manager for diagnostics monitoring."""

from __future__ import annotations


class ThresholdManager:
    """Minimal threshold registry used by legacy diagnostics imports."""

    def __init__(self) -> None:
        self._thresholds: dict[str, float] = {}

    def set_threshold(self, name: str, value: float) -> None:
        self._thresholds[name] = float(value)

    def get_threshold(self, name: str, default: float | None = None) -> float | None:
        return self._thresholds.get(name, default)

    def has_threshold(self, name: str) -> bool:
        return name in self._thresholds
