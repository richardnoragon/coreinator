"""Unit tests for the Network Connectivity tool window.

Target: ``src.tools.network.connectivity.network_connectivity`` (re-exported by
the legacy ``src.tools.network.network_connectivity`` path).

All socket probes are stubbed: the tests never touch the network, and dialog
statics are patched so no modal box can open.
"""

import socket
import subprocess
import sys
from unittest.mock import Mock, patch

import pytest

import src.tools.network.connectivity.network_connectivity as nc_module
from src.tools.network.network_connectivity import NetworkConnectivityGUI, main

MODULE = "src.tools.network.connectivity.network_connectivity"


@pytest.fixture
def network_gui(qapp, qtbot):
    gui = NetworkConnectivityGUI()
    qtbot.addWidget(gui)
    return gui


@pytest.fixture
def no_network(monkeypatch):
    """Every probed port is closed; record which ports were probed."""

    probed = []

    def fake_probe(self, target, port):
        probed.append((target, port))
        return {"reachable": False, "resolved_ip": "127.0.0.1", "port": port,
                "target": target, "error": "refused"}

    monkeypatch.setattr(NetworkConnectivityGUI, "_probe_connectivity", fake_probe)
    return probed


def test_legacy_path_reexports_live_class():
    import src.tools.network.network_connectivity as legacy

    assert legacy.NetworkConnectivityGUI is nc_module.NetworkConnectivityGUI
    assert legacy.main is nc_module.main


def test_init_creates_tool_widgets(network_gui):
    for name in ("bandwidth_status", "target_input", "start_port", "end_port", "results_text"):
        assert hasattr(network_gui, name), name
    assert hasattr(network_gui, "main_layout")


def test_menu_callbacks_registered_when_menu_manager_present(network_gui):
    network_gui.menu_manager = Mock()
    network_gui._setup_menu_callbacks()
    network_gui.menu_manager.register_callback.assert_any_call(
        "show_preferences", network_gui.show_preferences
    )
    network_gui.menu_manager.register_callback.assert_any_call("refresh", network_gui.refresh_view)


def test_show_preferences(network_gui):
    with patch(f"{MODULE}.QMessageBox.information") as mock_msgbox:
        network_gui.show_preferences()
    mock_msgbox.assert_called_once()
    args = str(mock_msgbox.call_args)
    assert "Network Connectivity Preferences" in args
    assert "Default connection timeout settings" in args


def test_refresh_view(network_gui):
    with patch(f"{MODULE}.QMessageBox.information") as mock_msgbox:
        network_gui.refresh_view()
    text = network_gui.results_text.toPlainText()
    assert "Refreshing Network Status" in text
    assert "Connection status updated" in text
    mock_msgbox.assert_called_once()


def test_start_bandwidth_monitor_reports_probe_result(network_gui, no_network):
    with patch(f"{MODULE}.QMessageBox.information") as mock_msgbox:
        network_gui.start_bandwidth_monitor()
    assert network_gui.bandwidth_status.text() == "Status: Monitoring..."
    assert no_network == [("localhost", 80)]
    assert "no response on port 80 (refused)" in network_gui.results_text.toPlainText()
    assert "Bandwidth Monitor" in str(mock_msgbox.call_args)


def test_start_port_scan_valid_input(network_gui, no_network):
    network_gui.target_input.setText("192.168.1.1")
    network_gui.start_port.setValue(80)
    network_gui.end_port.setValue(83)
    with patch(f"{MODULE}.QMessageBox.information") as mock_msgbox:
        network_gui.start_port_scan()
    assert [port for _, port in no_network] == [80, 81, 82, 83]
    text = network_gui.results_text.toPlainText()
    assert "Target: 192.168.1.1" in text
    assert "Scanned: 4 ports" in text
    assert "Open ports: none" in text
    args = str(mock_msgbox.call_args)
    assert "Port Scanner" in args and "192.168.1.1" in args


def test_start_port_scan_lists_open_ports(network_gui, monkeypatch):
    def fake_probe(self, target, port):
        return {"reachable": port == 22, "port": port, "target": target}

    monkeypatch.setattr(NetworkConnectivityGUI, "_probe_connectivity", fake_probe)
    network_gui.target_input.setText("host.example")
    network_gui.start_port.setValue(20)
    network_gui.end_port.setValue(23)
    with patch(f"{MODULE}.QMessageBox.information"):
        network_gui.start_port_scan()
    assert "Open ports: [22]" in network_gui.results_text.toPlainText()


def test_start_port_scan_empty_target(network_gui, no_network):
    network_gui.target_input.setText("   ")
    with patch(f"{MODULE}.QMessageBox.warning") as mock_msgbox:
        network_gui.start_port_scan()
    assert "Please enter a target IP address" in str(mock_msgbox.call_args)
    assert no_network == []


def test_start_port_scan_invalid_port_range(network_gui, no_network):
    network_gui.target_input.setText("192.168.1.1")
    network_gui.end_port.setValue(80)
    network_gui.start_port.setValue(443)
    with patch(f"{MODULE}.QMessageBox.warning") as mock_msgbox:
        network_gui.start_port_scan()
    assert "Start port must be less than or equal to end port" in str(mock_msgbox.call_args)
    assert no_network == []


@pytest.mark.parametrize(
    "target,start_port,end_port,expected_valid",
    [
        ("192.168.1.1", 80, 82, True),
        ("localhost", 1, 3, True),
        ("google.com", 22, 22, True),
        ("", 80, 443, False),
        ("192.168.1.1", 443, 80, False),
    ],
)
def test_port_scan_input_validation(network_gui, no_network, target, start_port, end_port, expected_valid):
    network_gui.target_input.setText(target)
    network_gui.end_port.setValue(max(start_port, end_port))
    network_gui.start_port.setValue(start_port)
    network_gui.end_port.setValue(end_port)
    with patch(f"{MODULE}.QMessageBox.warning") as mock_warning, patch(
        f"{MODULE}.QMessageBox.information"
    ) as mock_info:
        network_gui.start_port_scan()
    if expected_valid:
        mock_info.assert_called_once()
        mock_warning.assert_not_called()
    else:
        mock_warning.assert_called_once()
        mock_info.assert_not_called()


def test_analyze_wifi_reports_ssid(network_gui):
    completed = subprocess.CompletedProcess(["iwgetid", "-r"], 0, stdout="HomeNet\n", stderr="")
    with patch("subprocess.run", return_value=completed) as mock_run, patch(
        f"{MODULE}.QMessageBox.information"
    ) as mock_msgbox:
        network_gui.analyze_wifi()
    mock_run.assert_called_once()
    assert "Current WiFi SSID: HomeNet" in network_gui.results_text.toPlainText()
    assert "WiFi Analyzer" in str(mock_msgbox.call_args)


def test_analyze_wifi_without_tooling(network_gui):
    with patch("subprocess.run", side_effect=OSError("iwgetid missing")), patch(
        f"{MODULE}.QMessageBox.information"
    ):
        network_gui.analyze_wifi()
    assert "WiFi scan metadata unavailable" in network_gui.results_text.toPlainText()


def test_probe_connectivity_lookup_failure():
    gui = Mock(spec=NetworkConnectivityGUI)
    with patch(f"{MODULE}.socket.gethostbyname", side_effect=socket.gaierror("no such host")):
        result = NetworkConnectivityGUI._probe_connectivity(gui, "nowhere.invalid", 80)
    assert result["reachable"] is False
    assert result["resolved_ip"] is None
    assert result["error"].startswith("Host lookup failed")


def test_probe_connectivity_success_and_refusal():
    gui = Mock(spec=NetworkConnectivityGUI)
    connection = Mock()
    with patch(f"{MODULE}.socket.gethostbyname", return_value="10.0.0.5"), patch(
        f"{MODULE}.socket.create_connection", return_value=connection
    ) as mock_connect:
        ok = NetworkConnectivityGUI._probe_connectivity(gui, "host", 443)
    mock_connect.assert_called_once_with(("10.0.0.5", 443), timeout=3)
    connection.close.assert_called_once()
    assert ok == {"reachable": True, "resolved_ip": "10.0.0.5", "port": 443,
                  "target": "host", "error": None}

    with patch(f"{MODULE}.socket.gethostbyname", return_value="10.0.0.5"), patch(
        f"{MODULE}.socket.create_connection", side_effect=ConnectionRefusedError("refused")
    ):
        refused = NetworkConnectivityGUI._probe_connectivity(gui, "host", 444)
    assert refused["reachable"] is False
    assert refused["resolved_ip"] == "10.0.0.5"
    assert "refused" in refused["error"]


def test_main_function(monkeypatch):
    app = Mock()
    app.exec_.return_value = 0
    window = Mock()
    monkeypatch.setattr(nc_module, "QApplication", Mock(return_value=app))
    monkeypatch.setattr(nc_module, "NetworkConnectivityGUI", Mock(return_value=window))
    assert main() == 0
    nc_module.QApplication.assert_called_once_with(sys.argv)
    window.show.assert_called_once()
    app.exec_.assert_called_once()
