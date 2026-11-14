"""Network connectivity tools: configuration, logging and tool wiring.

Exercises the canonical ``src.tools.network.network_connectivity_complex``
package (the root ``network_connectivity`` name is only an alias for it).
No network traffic is generated.
"""

import pytest

from src.tools.network.network_connectivity_complex.config import (
    get_default_config,
    get_network_config_manager,
    validate_config,
)
from src.tools.network.network_connectivity_complex.core import (
    get_network_logging_manager,
)
from src.tools.network.network_connectivity_complex.core.platform_network import (
    PlatformNetworkDetector,
)
from src.tools.network.network_connectivity_complex.tools import (
    LANFileTransfer,
    PortScanner,
    WiFiAnalyzer,
)

# Tool settings are written through the shared ConfigManager.
pytestmark = pytest.mark.usefixtures("isolated_app_state")


def test_default_configuration_is_valid():
    default_config = get_default_config()

    assert "network_connectivity" in default_config
    assert validate_config(default_config) == []


def test_tool_configuration_round_trip():
    manager = get_network_config_manager()

    config = manager.get_tool_config("bandwidth_monitor")
    assert config["monitoring_interval"] > 0

    assert manager.set_tool_config("bandwidth_monitor", "test_key", "test_value") is True
    assert manager.get_tool_config("bandwidth_monitor")["test_key"] == "test_value"


def test_tool_logger_is_namespaced():
    logging_manager = get_network_logging_manager()

    logger = logging_manager.get_tool_logger("BandwidthMonitor")

    assert logger.name.endswith("BandwidthMonitor")
    assert logger.name.startswith("NetworkConnectivity")
    logging_manager.log_network_operation(
        "BandwidthMonitor", "test_operation", details={"test": "value"}
    )
    logging_manager.log_network_alert("BandwidthMonitor", "test_alert", "Test alert message")


def test_platform_detector_reports_support():
    assert PlatformNetworkDetector().is_supported() is True


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"operation_type": "scan_target", "target": "127.0.0.1"}, True),
        ({"operation_type": "get_statistics"}, True),
        ({"operation_type": "scan_target", "target": ""}, False),
        ({"operation_type": "scan_target", "target": "127.0.0.1", "scan_type": "bogus"}, False),
        ({"operation_type": "scan_ports", "target": "127.0.0.1"}, False),
        ({}, False),
    ],
)
def test_port_scanner_parameter_validation(kwargs, expected):
    assert PortScanner().validate_parameters(**kwargs) is expected


def test_wifi_analyzer_health_status_before_monitoring():
    health = WiFiAnalyzer().get_health_status()

    assert health["is_monitoring"] is False
    assert health["access_points_found"] == 0
    assert isinstance(health["wireless_interfaces"], list)


def test_lan_file_transfer_health_status_before_start():
    health = LANFileTransfer().get_health_status()

    assert health["service_running"] is False
    assert health["active_transfers"] == 0
    assert health["discovered_devices"] == 0

