"""Real-network adapters are tested with recorded output, without network access."""
import subprocess
from types import SimpleNamespace

import pytest

from src.tools.network import gui, wifi_scanner


@pytest.fixture
def worker(qapp, monkeypatch):
    monkeypatch.setattr(gui, "BandwidthMonitor", lambda: SimpleNamespace())
    obj = gui.NetworkWorkerThread("wifi_scan", {})
    yield obj
    obj.deleteLater()


def test_nmcli_parses_escaped_names_and_real_signal(monkeypatch):
    calls = []
    def run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0, stderr="", stdout=r"Cafe\:West:AA\:BB\:CC\:DD\:EE\:FF:72:WPA2" + "\n")
    monkeypatch.setattr(wifi_scanner.subprocess, "run", run)
    networks = wifi_scanner.NmcliWifiScanner("/usr/bin/nmcli").scan()
    assert networks == [wifi_scanner.WifiNetwork("Cafe:West", "AA:BB:CC:DD:EE:FF", 72, "WPA2")]
    assert calls[0][0][-2:] == ["--rescan", "yes"]
    assert calls[0][1]["timeout"] == 20
    assert not calls[0][1].get("shell", False)


@pytest.mark.parametrize("output", ["bad row", "Name:BSSID:not-a-number:WPA2", "Name:BSSID:101:WPA2"])
def test_malformed_nmcli_output_is_an_error(monkeypatch, output):
    monkeypatch.setattr(wifi_scanner.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stderr="", stdout=output))
    with pytest.raises(wifi_scanner.WifiScanError):
        wifi_scanner.NmcliWifiScanner("nmcli").scan()


def test_scan_failure_does_not_become_an_empty_success(monkeypatch):
    monkeypatch.setattr(wifi_scanner.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=10, stderr="NetworkManager is not running", stdout=""))
    with pytest.raises(wifi_scanner.WifiScanError, match="not running"):
        wifi_scanner.NmcliWifiScanner("nmcli").scan()


def test_scan_timeout_is_reported(monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("nmcli", 20)
    monkeypatch.setattr(wifi_scanner.subprocess, "run", timeout)
    with pytest.raises(wifi_scanner.WifiScanError, match="timed out"):
        wifi_scanner.NmcliWifiScanner("nmcli").scan()


@pytest.mark.parametrize("system", ["Windows", "Darwin"])
def test_unsupported_platform_is_explicit(monkeypatch, system):
    monkeypatch.setattr(wifi_scanner.platform, "system", lambda: system)
    scanner = wifi_scanner.get_wifi_scanner()
    assert scanner.unavailable_reason
    with pytest.raises(wifi_scanner.WifiScanError):
        scanner.scan()


def test_wifi_worker_emits_only_adapter_results(worker, monkeypatch):
    data = [wifi_scanner.WifiNetwork("Recorded AP", "aa", 63, "WPA2"), wifi_scanner.WifiNetwork("", "bb", None, "Open")]
    monkeypatch.setattr(gui, "get_wifi_scanner", lambda: SimpleNamespace(scan=lambda: data))
    results = []
    completed = []
    worker.scan_result.connect(results.append)
    worker.operation_completed.connect(lambda ok, message: completed.append((ok, message)))
    worker._run_wifi_scan()
    assert [r["ssid"] for r in results] == ["Recorded AP"]
    assert results[0]["signal_percent"] == 63
    assert completed == [(True, "Found 1 networks")]


def test_wifi_failure_emits_no_fabricated_results(worker, monkeypatch):
    monkeypatch.setattr(gui, "get_wifi_scanner", lambda: wifi_scanner.UnavailableWifiScanner("unavailable"))
    results = []
    completed = []
    worker.scan_result.connect(results.append)
    worker.operation_completed.connect(lambda ok, message: completed.append(ok))
    worker._run_wifi_scan()
    assert results == []
    assert completed == [False]


def test_bandwidth_uses_backend_measurements(worker, monkeypatch):
    from src.tools.network.network_connectivity_complex.tools import bandwidth_monitor
    measurement = SimpleNamespace(download_speed_mbps=8.0, upload_speed_mbps=4.0, total_bytes_recv=12345, total_bytes_sent=6789)
    class Calculator:
        def __init__(self, *args):
            self.calls = 0
        def calculate_speed(self):
            self.calls += 1
            return measurement if self.calls > 1 else None
    monkeypatch.setattr(bandwidth_monitor, "SpeedCalculator", Calculator)
    worker.bandwidth_monitor = SimpleNamespace(platform_detector=SimpleNamespace(get_active_interfaces=lambda: [SimpleNamespace(name="eth0")]))
    worker.parameters = {"duration": 1, "interval": 1}
    monkeypatch.setattr(worker, "msleep", lambda ms: None)
    results = []
    worker.bandwidth_data.connect(results.append)
    worker._run_bandwidth_monitor()
    assert len(results) == 1
    assert results[0]["download_speed"] == 1_000_000
    assert results[0]["upload_speed"] == 500_000
    assert results[0]["total_download"] == 12345


def test_unsupported_scan_mode_is_rejected(worker):
    with pytest.raises(ValueError, match="Only TCP connect"):
        worker._scan_port("unused.invalid", 80, "udp")


def test_host_discovery_reports_measured_latency_without_inventing_names(worker, monkeypatch):
    worker.parameters = {"network": "192.0.2.0/30"}
    monkeypatch.setattr(worker, "_ping_host", lambda host: True)
    times = iter([1.0, 1.125, 2.0, 2.25])
    monkeypatch.setattr(gui, "time", SimpleNamespace(monotonic=lambda: next(times)))
    results = []
    worker.scan_result.connect(results.append)
    worker._run_network_discovery()
    assert [r["response_time"] for r in results] == [125.0, 250.0]
    assert all(r["hostname"] == "" for r in results)


def test_cancelled_scan_does_not_report_success(worker):
    worker.is_cancelled = True
    worker.parameters = {"ports": [80], "target": "unused.invalid"}
    completed = []
    worker.operation_completed.connect(lambda ok, message: completed.append(ok))
    worker._run_port_scan()
    assert completed == [False]


def test_legacy_wifi_backend_does_not_claim_an_empty_success():
    from src.tools.network.network_connectivity_complex.tools.wifi_analyzer import NetworkDiscovery
    with pytest.raises(NotImplementedError, match="platform scanner"):
        NetworkDiscovery(None, None).scan_networks("wlan0")
