from datetime import datetime, timedelta
from unittest.mock import Mock, patch
import logging
import pytest
from src.tools.network.network_connectivity_complex.core.performance_analyzer import PerformanceAnalyzer, PerformanceMeasurement, PerformanceMetric

@pytest.fixture
def empty_analyzer():
    """Create a fresh PerformanceAnalyzer instance."""
    return PerformanceAnalyzer()

@pytest.fixture
def sample_measurement():
    """Create a sample PerformanceMeasurement."""
    return PerformanceMeasurement(
        metric=PerformanceMetric.LATENCY,
        value=50.0,
        unit="ms",
        timestamp=datetime.now(),
        interface_name="eth0",
        target="8.8.8.8",
        additional_data={"protocol": "icmp"},
    )

@pytest.fixture
def performance_measurement_factory():
    """Factory for creating PerformanceMeasurement instances."""

    def create_measurement(
        metric=PerformanceMetric.LATENCY,
        value=50.0,
        unit="ms",
        timestamp=None,
        interface_name="eth0",
        target="8.8.8.8",
        additional_data=None,
    ):
        return PerformanceMeasurement(
            metric=metric,
            value=value,
            unit=unit,
            timestamp=timestamp or datetime.now(),
            interface_name=interface_name,
            target=target,
            additional_data=additional_data,
        )

    return create_measurement

@pytest.fixture
def sample_measurements_set(performance_measurement_factory):
    """Create a set of realistic measurements for testing."""
    base_time = datetime.now()
    measurements = []

    # Latency measurements
    for i in range(10):
        measurements.append(
            performance_measurement_factory(
                metric=PerformanceMetric.LATENCY,
                value=20.0 + i * 5,  # 20, 25, 30, ..., 65 ms
                timestamp=base_time + timedelta(seconds=i * 30),
                interface_name="eth0",
            )
        )

    # Throughput measurements
    for i in range(10):
        measurements.append(
            performance_measurement_factory(
                metric=PerformanceMetric.THROUGHPUT,
                value=80.0 + i * 10,  # 80, 90, 100, ..., 170 Mbps
                unit="Mbps",
                timestamp=base_time + timedelta(seconds=i * 30),
                interface_name="eth0",
            )
        )

    # Packet loss measurements
    for i in range(10):
        measurements.append(
            performance_measurement_factory(
                metric=PerformanceMetric.PACKET_LOSS,
                value=0.1 + i * 0.2,  # 0.1, 0.3, 0.5, ..., 1.9 %
                unit="%",
                timestamp=base_time + timedelta(seconds=i * 30),
                interface_name="eth0",
            )
        )

    return measurements

@pytest.fixture
def populated_analyzer(empty_analyzer, sample_measurements_set):
    """Create an analyzer populated with sample data."""
    for measurement in sample_measurements_set:
        empty_analyzer.add_measurement(measurement)
    return empty_analyzer

@pytest.fixture
def mock_datetime():
    """Mock datetime for consistent testing."""
    fixed_time = datetime(2025, 8, 29, 12, 0, 0)
    target_module = (
        "src.tools.network.network_connectivity_complex."
        "core.performance_analyzer.datetime"
    )
    with patch(target_module) as mock_dt:
        mock_dt.now.return_value = fixed_time
        mock_dt.side_effect = lambda *args, **kw: datetime(*args, **kw)
        yield mock_dt

@pytest.fixture
def captured_logs():
    """Capture log messages during testing."""
    with patch("logging.getLogger") as mock_get_logger:
        mock_logger = Mock()
        mock_get_logger.return_value = mock_logger
        yield mock_logger

@pytest.fixture
def test_logger():
    """Create a test logger for verification."""
    logger = logging.getLogger("test_performance_analyzer")
    logger.setLevel(logging.DEBUG)

    # Add a handler if none exists
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    return logger

@pytest.fixture
def multi_interface_measurements(performance_measurement_factory):
    """Create measurements for multiple interfaces."""
    base_time = datetime.now()
    measurements = []

    interfaces = ["eth0", "wlan0", "default"]

    for interface in interfaces:
        for i in range(5):
            # Latency measurements
            measurements.append(
                performance_measurement_factory(
                    metric=PerformanceMetric.LATENCY,
                    value=30.0 + i * 10,
                    timestamp=base_time + timedelta(seconds=i * 60),
                    interface_name=interface,
                )
            )

            # Throughput measurements
            measurements.append(
                performance_measurement_factory(
                    metric=PerformanceMetric.THROUGHPUT,
                    value=50.0 + i * 20,
                    unit="Mbps",
                    timestamp=base_time + timedelta(seconds=i * 60),
                    interface_name=interface,
                )
            )

    return measurements

@pytest.fixture
def edge_case_measurements(performance_measurement_factory):
    """Create edge case measurements for testing."""
    base_time = datetime.now()
    measurements = []

    # Extreme values
    measurements.extend(
        [
            # Very high latency
            performance_measurement_factory(
                metric=PerformanceMetric.LATENCY,
                value=1000.0,
                timestamp=base_time,
            ),
            # Zero throughput
            performance_measurement_factory(
                metric=PerformanceMetric.THROUGHPUT,
                value=0.0,
                unit="Mbps",
                timestamp=base_time,
            ),
            # 100% packet loss
            performance_measurement_factory(
                metric=PerformanceMetric.PACKET_LOSS,
                value=100.0,
                unit="%",
                timestamp=base_time,
            ),
            # Very high jitter
            performance_measurement_factory(
                metric=PerformanceMetric.JITTER,
                value=500.0,
                unit="ms",
                timestamp=base_time,
            ),
            # 100% bandwidth utilization
            performance_measurement_factory(
                metric=PerformanceMetric.BANDWIDTH_UTILIZATION,
                value=100.0,
                unit="%",
                timestamp=base_time,
            ),
        ]
    )

    return measurements

@pytest.fixture
def time_series_measurements(performance_measurement_factory):
    """Create time series measurements for trend analysis."""
    base_time = datetime.now() - timedelta(hours=2)
    measurements = []

    # Create increasing trend for latency
    for i in range(20):
        measurements.append(
            performance_measurement_factory(
                metric=PerformanceMetric.LATENCY,
                value=20.0 + i * 2.0,  # Increasing from 20 to 58
                timestamp=base_time + timedelta(minutes=i * 5),
                interface_name="eth0",
            )
        )

    # Create decreasing trend for throughput
    for i in range(20):
        measurements.append(
            performance_measurement_factory(
                metric=PerformanceMetric.THROUGHPUT,
                value=100.0 - i * 2.0,  # Decreasing from 100 to 62
                unit="Mbps",
                timestamp=base_time + timedelta(minutes=i * 5),
                interface_name="eth0",
            )
        )

    return measurements

