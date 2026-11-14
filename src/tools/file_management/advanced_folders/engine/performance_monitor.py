"""Compatibility wrapper for legacy ``engine.performance_monitor`` imports.

``MetricsCollector`` and ``PerformanceReport`` were listed here historically but
never existed in ``core.performance_monitor``; only the real classes are
re-exported.
"""

from ..core.performance_monitor import (
    PerformanceMonitor,
    PerformanceSummary,
)

__all__ = [
    "PerformanceMonitor",
    "PerformanceSummary",
]
