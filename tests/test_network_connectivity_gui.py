import socket
import tempfile
from unittest.mock import Mock

from src.tools.network.connectivity.network_connectivity import NetworkConnectivityGUI


def test_probe_connectivity_reports_success(monkeypatch):
    gui = NetworkConnectivityGUI.__new__(NetworkConnectivityGUI)

    def fake_gethostbyname(host):
        assert host == "localhost"
        return "127.0.0.1"

    class DummySocket:
        def close(self):
            pass

    monkeypatch.setattr(socket, "gethostbyname", fake_gethostbyname)
    monkeypatch.setattr(socket, "create_connection", lambda *args, **kwargs: DummySocket())

    result = gui._probe_connectivity("localhost", 80)

    assert result["reachable"] is True
    assert result["resolved_ip"] == "127.0.0.1"
    assert result["port"] == 80


def test_scan_ports_reports_open_ports(monkeypatch):
    gui = NetworkConnectivityGUI.__new__(NetworkConnectivityGUI)

    def fake_create_connection(addr, timeout=None):
        if addr[1] == 80:
            return Mock()
        raise OSError("connection refused")

    monkeypatch.setattr(socket, "create_connection", fake_create_connection)

    result = gui._scan_ports("example.com", 80, 81)

    assert result["open_ports"] == [80]
    assert result["scanned"] == 2


def test_network_scanner_scan_ports_reports_open_ports(monkeypatch):
    from src.tools.network.scanner.network_scanner import NetworkScannerGUI

    gui = NetworkScannerGUI.__new__(NetworkScannerGUI)

    def fake_create_connection(addr, timeout=None):
        if addr[1] in (80, 443):
            return Mock()
        raise OSError("connection refused")

    monkeypatch.setattr(socket, "gethostbyname", lambda host: "127.0.0.1")
    monkeypatch.setattr(socket, "create_connection", fake_create_connection)

    result = gui._scan_ports("localhost", 80, 443)

    assert result["open_ports"] == [80, 443]
    assert result["scanned"] == 364


def test_network_transfer_export_serializes_collections(tmp_path):
    from src.tools.network.transfer.network_transfer import NetworkTransferGUI

    gui = NetworkTransferGUI.__new__(NetworkTransferGUI)
    gui.file_collections = {
        "demo": {"name": "demo", "files": ["/tmp/a.txt", "/tmp/b.txt"]}
    }

    export_path = tmp_path / "transfer.json"
    gui._export_settings_to_path(export_path)

    payload = export_path.read_text(encoding="utf-8")
    assert '"demo"' in payload
    assert '/tmp/a.txt' in payload


def test_privacy_cleaner_previews_temp_files(tmp_path, monkeypatch, qtbot):
    import os
    import time
    from src.tools.privacy.privacy_cleaner.privacy_cleaner import PrivacyCleanerGUI

    gui = PrivacyCleanerGUI()
    qtbot.addWidget(gui)
    gui.clear_temp.setChecked(True)
    gui.empty_recycle.setChecked(False)
    gui.temp_age_hours.setValue(1)
    monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(tmp_path))
    target = tmp_path / 'cleanup_test.txt'
    target.write_text('keep until confirmed')
    old = time.time() - 7200
    os.utime(target, (old, old))
    plan = gui.preview_system_data()
    assert any(candidate.path == target for candidate in plan['temp_scan'].candidates)
    assert target.read_text() == 'keep until confirmed'
