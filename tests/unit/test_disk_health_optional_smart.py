"""Missing SMART fields must not crash monitoring."""
import pytest

from src.tools.system.diagnostics_monitoring.monitors.disk_health.disk_monitor import DiskMonitor


@pytest.mark.parametrize("sectors, health, expected", [
    (None, None, "healthy"), (0, "PASSED", "healthy"),
    (11, "PASSED", "warning"), (101, "PASSED", "critical"),
    (None, "FAILED", "critical"),
])
def test_optional_smart_indicators(sectors, health, expected):
    monitor = DiskMonitor()
    assert monitor._determine_health_status({
        "smart": {"reallocated_sectors": sectors, "overall_health": health},
    }) == expected
