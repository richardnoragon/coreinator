"""
Comprehensive unit tests for network_base.py
Generated on: 2025-08-29
Test Framework: pytest
Coverage: All functions, methods, edge cases, and error scenarios
"""

import threading
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List
from unittest.mock import MagicMock, Mock, call, patch

import pytest
from PyQt5.QtCore import QObject

from src.tools.network.network_connectivity_complex.core import network_base
from src.tools.network.network_connectivity_complex.core.network_base import (
    NetworkAlertLevel,
    NetworkOperationResult,
    NetworkOperationStatus,
    NetworkToolBase,
)


class MockConfigManager:
    """In-memory stand-in for the network ConfigManager (no files)."""

    def __init__(self):
        self.config = {}
        self.set_calls = []

    def get_setting(self, section, key, default=None):
        return self.config.get(section, {}).get(key, default)

    def set_setting(self, section, key, value):
        self.set_calls.append((section, key, value))
        self.config.setdefault(section, {})[key] = value


@pytest.fixture(autouse=True)
def _in_memory_config(monkeypatch):
    monkeypatch.setattr(network_base, "ConfigManager", MockConfigManager)


class ConcreteNetworkTool(NetworkToolBase):
    """Concrete implementation of NetworkToolBase for testing."""
    
    def __init__(self, tool_name: str = "TestTool"):
        super().__init__(tool_name)
        self.execution_count = 0
        self.should_fail = False
        self.execution_delay = 0
        self.supported_protocols_list = ["TCP", "UDP", "HTTP"]
        self.parameter_validation_result = True
        
    def execute_operation(self, **kwargs) -> NetworkOperationResult:
        """Mock implementation of execute_operation."""
        self.execution_count += 1
        
        if self.execution_delay > 0:
            self._stop_event.wait(self.execution_delay)
            
        if self.should_fail:
            raise Exception("Mock operation failure")
            
        return NetworkOperationResult(
            success=True,
            operation_type="test_operation",
            data={"result": "success", "kwargs": kwargs},
            timestamp=datetime.now()
        )
    
    def get_supported_protocols(self) -> List[str]:
        """Mock implementation of get_supported_protocols."""
        return self.supported_protocols_list
    
    def validate_parameters(self, **kwargs) -> bool:
        """Mock implementation of validate_parameters."""
        return self.parameter_validation_result
    
    def get_health_status(self) -> Dict[str, Any]:
        """Mock implementation of get_health_status."""
        return {
            "status": "healthy",
            "error_count": self._error_count,
            "is_running": self.is_running
        }


class TestNetworkOperationStatus:
    """Test NetworkOperationStatus enum."""
    
    def test_status_values(self):
        """Test that all status values are correctly defined."""
        assert NetworkOperationStatus.IDLE.value == "idle"
        assert NetworkOperationStatus.STARTING.value == "starting"
        assert NetworkOperationStatus.RUNNING.value == "running"
        assert NetworkOperationStatus.STOPPING.value == "stopping"
        assert NetworkOperationStatus.COMPLETED.value == "completed"
        assert NetworkOperationStatus.ERROR.value == "error"
    
    def test_status_enumeration(self):
        """Test that all status types are available."""
        statuses = list(NetworkOperationStatus)
        assert len(statuses) == 6
        assert NetworkOperationStatus.IDLE in statuses
        assert NetworkOperationStatus.STARTING in statuses
        assert NetworkOperationStatus.RUNNING in statuses
        assert NetworkOperationStatus.STOPPING in statuses
        assert NetworkOperationStatus.COMPLETED in statuses
        assert NetworkOperationStatus.ERROR in statuses


class TestNetworkAlertLevel:
    """Test NetworkAlertLevel enum."""
    
    def test_alert_level_values(self):
        """Test that all alert level values are correctly defined."""
        assert NetworkAlertLevel.INFO.value == "info"
        assert NetworkAlertLevel.WARNING.value == "warning"
        assert NetworkAlertLevel.CRITICAL.value == "critical"
    
    def test_alert_level_enumeration(self):
        """Test that all alert levels are available."""
        levels = list(NetworkAlertLevel)
        assert len(levels) == 3
        assert NetworkAlertLevel.INFO in levels
        assert NetworkAlertLevel.WARNING in levels
        assert NetworkAlertLevel.CRITICAL in levels


class TestNetworkOperationResult:
    """Test NetworkOperationResult dataclass."""
    
    def test_basic_initialization(self):
        """Test basic initialization of NetworkOperationResult."""
        result = NetworkOperationResult(
            success=True,
            operation_type="test_op",
            data={"key": "value"}
        )
        
        assert result.success is True
        assert result.operation_type == "test_op"
        assert result.data == {"key": "value"}
        assert result.error_message is None
        assert isinstance(result.timestamp, datetime)
        assert result.duration_ms is None
    
    def test_initialization_with_all_fields(self):
        """Test initialization with all fields provided."""
        timestamp = datetime.now()
        result = NetworkOperationResult(
            success=False,
            operation_type="failed_op",
            data={"error": "details"},
            error_message="Operation failed",
            timestamp=timestamp,
            duration_ms=1500.5
        )
        
        assert result.success is False
        assert result.operation_type == "failed_op"
        assert result.data == {"error": "details"}
        assert result.error_message == "Operation failed"
        assert result.timestamp == timestamp
        assert result.duration_ms == 1500.5
    
    def test_timestamp_auto_generation(self):
        """Test that timestamp is automatically generated when not provided."""
        before = datetime.now()
        result = NetworkOperationResult(
            success=True,
            operation_type="test",
            data={}
        )
        after = datetime.now()
        
        assert before <= result.timestamp <= after
    
    def test_timestamp_preservation(self):
        """Test that provided timestamp is preserved."""
        custom_timestamp = datetime(2025, 1, 1, 12, 0, 0)
        result = NetworkOperationResult(
            success=True,
            operation_type="test",
            data={},
            timestamp=custom_timestamp
        )
        
        assert result.timestamp == custom_timestamp


class TestNetworkToolBase:
    """Test NetworkToolBase abstract class."""
    
    @pytest.fixture
    def network_tool(self):
        """Create a concrete NetworkToolBase instance for testing."""
        return ConcreteNetworkTool("TestTool")
    
    def test_initialization(self, network_tool):
        """Test NetworkToolBase initialization."""
        assert network_tool.tool_name == "TestTool"
        assert network_tool.status == NetworkOperationStatus.IDLE
        assert network_tool._is_running is False
        assert network_tool._should_stop is False
        assert network_tool._current_operation is None
        assert network_tool._operation_start_time is None
        assert network_tool._current_data == {}
        assert network_tool._historical_data == []
        assert network_tool._max_history_size == 1000
        assert network_tool._error_count == 0
        assert network_tool._max_errors == 10
        assert network_tool._last_error_time is None
    
    def test_ensure_network_config(self):
        """Test _ensure_network_config method."""
        tool = ConcreteNetworkTool()

        # Missing section -> defaults are written through set_setting
        assert len(tool.config_manager.set_calls) == 1
        section, key, values = tool.config_manager.set_calls[0]
        assert tool.config_manager.config["network_connectivity"]["general"] is values
        assert (section, key) == ("network_connectivity", "general")
        assert values["default_timeout"] == 5000

    def test_ensure_network_config_existing_section(self, monkeypatch):
        """An existing network_connectivity section is left untouched."""

        class ExistingConfig(MockConfigManager):
            def __init__(self):
                super().__init__()
                self.config = {"network_connectivity": {"general": {}}}

        monkeypatch.setattr(network_base, "ConfigManager", ExistingConfig)
        tool = ConcreteNetworkTool()
        assert tool.config_manager.set_calls == []
    
    def test_start_operation_success(self, network_tool):
        """Test successful operation start."""
        network_tool.execution_delay = 5  # interruptible: stop_operation ends it early
        result = network_tool.start_operation("test_operation", param1="value1")
        
        assert result is True
        assert network_tool.status == NetworkOperationStatus.RUNNING
        assert network_tool._is_running is True
        assert network_tool._current_operation == "test_operation"
        assert network_tool._operation_start_time is not None
        
        assert network_tool.stop_operation() is True
        assert network_tool.status == NetworkOperationStatus.IDLE
    
    def test_start_operation_already_running(self, network_tool):
        """Test starting operation when already running."""
        # Start first operation
        network_tool.start_operation("test_operation1")
        
        # Try to start second operation
        result = network_tool.start_operation("test_operation2")
        
        assert result is False
        assert network_tool._current_operation == "test_operation1"
        
        network_tool.stop_operation()
    
    def test_start_operation_invalid_parameters(self, network_tool):
        """Test starting operation with invalid parameters."""
        network_tool.parameter_validation_result = False
        
        result = network_tool.start_operation("test_operation", invalid_param="value")
        
        assert result is False
        assert network_tool.status == NetworkOperationStatus.ERROR
        assert network_tool._is_running is False
    
    def test_stop_operation_success(self, network_tool):
        """Test successful operation stop."""
        network_tool.execution_delay = 5  # interruptible: stop_operation ends it early
        network_tool.start_operation("test_operation")
        assert network_tool.status == NetworkOperationStatus.RUNNING
        
        # Stop operation
        result = network_tool.stop_operation()
        
        assert result is True
        assert network_tool.status == NetworkOperationStatus.IDLE
        assert network_tool._is_running is False
        assert network_tool._current_operation is None
    
    def test_stop_operation_not_running(self, network_tool):
        """Test stopping operation when not running."""
        result = network_tool.stop_operation()
        
        assert result is True  # Should return True even if not running
        assert network_tool.status == NetworkOperationStatus.IDLE
    
    def test_operation_wrapper_success(self, network_tool):
        """Test successful operation execution through wrapper."""
        # Start operation and wait for completion
        network_tool.start_operation("test_operation", param="value")
        
        # Wait for operation to complete
        timeout = time.time() + 2
        while network_tool._is_running and time.time() < timeout:
            time.sleep(0.01)
        
        assert network_tool.status == NetworkOperationStatus.COMPLETED
        assert network_tool.execution_count == 1
    
    def test_operation_wrapper_error(self, network_tool):
        """Test operation execution with error through wrapper."""
        network_tool.should_fail = True
        
        # Start operation and wait for completion
        network_tool.start_operation("test_operation")
        
        # Wait for operation to complete
        timeout = time.time() + 2
        while network_tool._is_running and time.time() < timeout:
            time.sleep(0.01)
        
        assert network_tool.status == NetworkOperationStatus.ERROR
        assert network_tool._error_count > 0
    
    def test_handle_operation_error(self, network_tool):
        """Test error handling during operation."""
        error = Exception("Test error")
        operation_type = "test_operation"
        
        network_tool._handle_operation_error(error, operation_type)
        
        assert network_tool._error_count == 1
        assert network_tool._last_error_time is not None
        assert network_tool.status == NetworkOperationStatus.ERROR
    
    def test_get_tool_config(self, network_tool):
        """Test getting tool configuration."""
        result = network_tool.get_tool_config("test_key", "default_value")
        
        # Should return the default value since mock returns None
        assert result == "default_value"
    
    def test_set_tool_config(self, network_tool):
        """Test setting tool configuration."""
        # Should execute without error
        network_tool.set_tool_config("new_key", "new_value")
    
    def test_add_data_callback(self, network_tool):
        """Test adding data callback."""
        callback = Mock()
        
        network_tool.add_data_callback(callback)
        
        assert callback in network_tool._data_callbacks
    
    def test_add_alert_callback(self, network_tool):
        """Test adding alert callback."""
        callback = Mock()
        
        network_tool.add_alert_callback(callback)
        
        assert callback in network_tool._alert_callbacks
    
    def test_notify_data_callbacks(self, network_tool):
        """Test notifying data callbacks."""
        callback1 = Mock()
        callback2 = Mock()
        test_data = {"test": "data"}
        
        network_tool.add_data_callback(callback1)
        network_tool.add_data_callback(callback2)
        
        network_tool._notify_data_callbacks(test_data)
        
        callback1.assert_called_once_with(test_data)
        callback2.assert_called_once_with(test_data)
    
    def test_notify_data_callbacks_with_error(self, network_tool):
        """Test data callback notification with callback error."""
        good_callback = Mock()
        bad_callback = Mock(side_effect=Exception("Callback error"))
        test_data = {"test": "data"}
        
        network_tool.add_data_callback(good_callback)
        network_tool.add_data_callback(bad_callback)
        
        # Should not raise exception despite bad callback
        network_tool._notify_data_callbacks(test_data)
        
        good_callback.assert_called_once_with(test_data)
        bad_callback.assert_called_once_with(test_data)
    
    def test_notify_alert_callbacks(self, network_tool):
        """Test notifying alert callbacks."""
        callback = Mock()
        network_tool.add_alert_callback(callback)
        
        with patch.object(network_tool, 'alert_triggered') as mock_signal:
            network_tool._notify_alert_callbacks(
                "test_alert", NetworkAlertLevel.WARNING, "Test message"
            )
        
        callback.assert_called_once_with(
            "test_alert", NetworkAlertLevel.WARNING, "Test message"
        )
        mock_signal.emit.assert_called_once_with("warning", "test_alert", "Test message")
    
    def test_get_current_data(self, network_tool):
        """Test getting current data."""
        test_data = {"current": "data"}
        network_tool._current_data = test_data
        
        result = network_tool.get_current_data()
        
        assert result == test_data
        assert result is not test_data  # Should be a copy
    
    def test_get_historical_data_all(self, network_tool):
        """Test getting all historical data."""
        test_data = [
            {"timestamp": "2025-08-29T10:00:00", "value": 1},
            {"timestamp": "2025-08-29T11:00:00", "value": 2}
        ]
        network_tool._historical_data = test_data
        
        result = network_tool.get_historical_data()
        
        assert result == test_data
        assert result is not test_data  # Should be a copy
    
    def test_get_historical_data_filtered(self, network_tool):
        """Test getting filtered historical data."""
        test_data = [
            {"timestamp": "2025-08-29T10:00:00", "value": 1},
            {"timestamp": "2025-08-29T11:00:00", "value": 2},
            {"timestamp": "2025-08-29T12:00:00", "value": 3}
        ]
        network_tool._historical_data = test_data
        
        start_time = datetime(2025, 8, 29, 10, 30)
        end_time = datetime(2025, 8, 29, 11, 30)
        
        result = network_tool.get_historical_data(start_time, end_time)
        
        assert len(result) == 1
        assert result[0]["value"] == 2
    
    def test_store_data(self, network_tool):
        """Test storing data."""
        test_data = {"value": 123}
        callback = Mock()
        network_tool.add_data_callback(callback)
        
        with patch.object(network_tool, 'data_updated') as mock_signal:
            network_tool._store_data(test_data)
        
        # Check current data
        current = network_tool.get_current_data()
        assert current["value"] == 123
        assert current["tool_name"] == "TestTool"
        assert "timestamp" in current
        
        # Check historical data
        historical = network_tool.get_historical_data()
        assert len(historical) == 1
        assert historical[0]["value"] == 123
        
        # Check callbacks
        callback.assert_called_once()
        mock_signal.emit.assert_called_once()
    
    def test_store_data_with_timestamp(self, network_tool):
        """Test storing data with existing timestamp."""
        custom_timestamp = "2025-08-29T15:30:00"
        test_data = {"value": 123, "timestamp": custom_timestamp}
        
        network_tool._store_data(test_data)
        
        current = network_tool.get_current_data()
        assert current["timestamp"] == custom_timestamp
    
    def test_store_data_history_limit(self, network_tool):
        """Test historical data size limiting."""
        network_tool._max_history_size = 3
        
        # Store more data than the limit
        for i in range(5):
            network_tool._store_data({"value": i})
        
        historical = network_tool.get_historical_data()
        assert len(historical) == 3
        # Should keep the most recent data
        assert historical[0]["value"] == 2
        assert historical[1]["value"] == 3
        assert historical[2]["value"] == 4
    
    def test_is_running_property(self, network_tool):
        """Test is_running property."""
        assert network_tool.is_running is False
        
        network_tool._is_running = True
        assert network_tool.is_running is True
    
    def test_is_healthy_property_normal(self, network_tool):
        """Test is_healthy property under normal conditions."""
        assert network_tool.is_healthy is True
    
    def test_is_healthy_property_error_status(self, network_tool):
        """Test is_healthy property with error status."""
        network_tool.status = NetworkOperationStatus.ERROR
        assert network_tool.is_healthy is False
    
    def test_is_healthy_property_recent_errors(self, network_tool):
        """Test is_healthy property with recent errors."""
        network_tool._error_count = 5
        network_tool._last_error_time = datetime.now() - timedelta(seconds=60)
        
        assert network_tool.is_healthy is False
    
    def test_is_healthy_property_old_errors(self, network_tool):
        """Test is_healthy property with old errors."""
        network_tool._error_count = 5
        network_tool._last_error_time = datetime.now() - timedelta(minutes=10)
        
        assert network_tool.is_healthy is True
    
    def test_get_status_info(self, network_tool):
        """Test getting status information."""
        network_tool._current_operation = "test_op"
        network_tool._error_count = 2
        network_tool._last_error_time = datetime(2025, 8, 29, 12, 0, 0)
        network_tool._historical_data = [{"data": "test"}]
        
        status_info = network_tool.get_status_info()
        
        expected_keys = [
            'tool_name', 'status', 'is_running', 'is_healthy',
            'current_operation', 'error_count', 'last_error_time',
            'data_points', 'supported_protocols'
        ]
        
        for key in expected_keys:
            assert key in status_info
        
        assert status_info['tool_name'] == "TestTool"
        assert status_info['status'] == NetworkOperationStatus.IDLE.value
        assert status_info['is_running'] is False
        assert status_info['current_operation'] == "test_op"
        assert status_info['error_count'] == 2
        assert status_info['last_error_time'] == "2025-08-29T12:00:00"
        assert status_info['data_points'] == 1
        assert status_info['supported_protocols'] == ["TCP", "UDP", "HTTP"]
    
    def test_get_status_info_no_last_error(self, network_tool):
        """Test getting status info with no last error time."""
        status_info = network_tool.get_status_info()
        assert status_info['last_error_time'] is None
    
    def test_abstract_methods_implemented(self, network_tool):
        """Test that abstract methods are properly implemented."""
        # These should not raise NotImplementedError
        result = network_tool.execute_operation(test_param="value")
        assert isinstance(result, NetworkOperationResult)
        
        protocols = network_tool.get_supported_protocols()
        assert isinstance(protocols, list)
        
        is_valid = network_tool.validate_parameters(test_param="value")
        assert isinstance(is_valid, bool)
        
        health = network_tool.get_health_status()
        assert isinstance(health, dict)
    
    def test_threading_safety(self, network_tool):
        """Test basic threading safety of the tool."""
        results = []
        
        def worker():
            try:
                network_tool._store_data({"thread_test": threading.current_thread().name})
                results.append("success")
            except Exception as e:
                results.append(f"error: {e}")
        
        threads = []
        for i in range(5):
            thread = threading.Thread(target=worker, name=f"TestThread{i}")
            threads.append(thread)
            thread.start()
        
        for thread in threads:
            thread.join()
        
        # All threads should succeed
        assert all(result == "success" for result in results)
        
        # Should have stored data from all threads
        historical = network_tool.get_historical_data()
        assert len(historical) == 5
    
    def test_signal_inheritance(self, network_tool):
        """Test that PyQt signals are properly inherited."""
        # NetworkToolBase should inherit from QObject and have signals
        assert hasattr(network_tool, 'progress_updated')
        assert hasattr(network_tool, 'operation_complete')
        assert hasattr(network_tool, 'error_occurred')
        assert hasattr(network_tool, 'status_changed')
        assert hasattr(network_tool, 'data_updated')
        assert hasattr(network_tool, 'alert_triggered')
    
    def test_long_running_operation(self, network_tool):
        """Test long-running operation with stop."""
        network_tool.execution_delay = 0.5  # 500ms delay
        
        # Start operation
        start_time = time.time()
        network_tool.start_operation("long_operation")
        
        # Let it run briefly then stop
        time.sleep(0.1)
        stop_result = network_tool.stop_operation()
        end_time = time.time()
        
        assert stop_result is True
        assert end_time - start_time < 0.5  # Should stop before completion
        assert network_tool.status == NetworkOperationStatus.IDLE
    
    def test_multiple_errors_tracking(self, network_tool):
        """Test tracking of multiple errors."""
        initial_count = network_tool._error_count
        
        # Simulate multiple errors
        for i in range(3):
            error = Exception(f"Error {i}")
            network_tool._handle_operation_error(error, "test_operation")
        
        assert network_tool._error_count == initial_count + 3
        assert network_tool._last_error_time is not None
        assert network_tool.status == NetworkOperationStatus.ERROR


class TestEdgeCasesAndErrorScenarios:
    """Test edge cases and error scenarios."""
    
    @pytest.fixture
    def network_tool(self):
        """Create a network tool for edge case testing."""
        return ConcreteNetworkTool("EdgeCaseTool")
    
    def test_empty_data_storage(self, network_tool):
        """Test storing empty data."""
        network_tool._store_data({})
        
        current = network_tool.get_current_data()
        assert current["tool_name"] == "EdgeCaseTool"
        assert "timestamp" in current
    
    def test_none_data_handling(self, network_tool):
        """Test handling of None values in data."""
        test_data = {"value": None, "empty": "", "zero": 0}
        network_tool._store_data(test_data)
        
        current = network_tool.get_current_data()
        assert current["value"] is None
        assert current["empty"] == ""
        assert current["zero"] == 0
    
    def test_invalid_timestamp_filter(self, network_tool):
        """Test historical data filtering with invalid timestamps."""
        # Store data with invalid timestamp format
        network_tool._historical_data = [
            {"timestamp": "invalid-timestamp", "value": 1},
            {"timestamp": "2025-08-29T10:00:00", "value": 2}
        ]
        
        start_time = datetime(2025, 8, 29, 9, 0)
        result = network_tool.get_historical_data(start_time=start_time)
        
        # Malformed entries are skipped instead of breaking the query
        assert result == [{"timestamp": "2025-08-29T10:00:00", "value": 2}]
    
    def test_rapid_start_stop_operations(self, network_tool):
        """Test rapid start/stop operations."""
        for i in range(10):
            network_tool.start_operation(f"operation_{i}")
            network_tool.stop_operation()
        
        # Should end in idle state
        assert network_tool.status == NetworkOperationStatus.IDLE
        assert not network_tool.is_running
    
    def test_exception_in_execute_operation(self, network_tool):
        """Test exception handling in execute_operation."""
        network_tool.should_fail = True
        
        # Start operation that will fail
        network_tool.start_operation("failing_operation")
        
        # Wait for failure
        timeout = time.time() + 2
        while network_tool._is_running and time.time() < timeout:
            time.sleep(0.01)
        
        assert network_tool.status == NetworkOperationStatus.ERROR
        assert network_tool._error_count > 0


@pytest.fixture(scope="session")
def test_setup_teardown():
    """Setup and teardown for the entire test session."""
    print(f"\n=== Test Session Started at {datetime.now().isoformat()} ===")
    
    # Setup
    test_data = {
        "session_start": datetime.now().isoformat(),
        "test_framework": "pytest",
        "target_module": "network_base.py",
        "test_coverage": "comprehensive"
    }
    
    yield test_data
    
    # Teardown
    print(f"\n=== Test Session Completed at {datetime.now().isoformat()} ===")


def test_module_import():
    """Test that the module can be imported successfully."""
    # Basic smoke test - classes should be available
    assert NetworkOperationStatus is not None
    assert NetworkAlertLevel is not None
    assert NetworkOperationResult is not None
    assert NetworkToolBase is not None
