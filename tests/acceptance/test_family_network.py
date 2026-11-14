"""Network family acceptance: scan local ports through the hub-launched Network Scanner.

Workflow: launch ``network-scanner`` from the hub -> enter target and port
range -> click *Start Network Scan* -> read the results pane.  Only
``127.0.0.1`` is contacted; the test owns the listening socket.
"""

from __future__ import annotations

import socket

import pytest

from src.gui.tool_catalogue import launch_registered_tool
from src.tabbed_hub import RFUHub

TOOL_ID = "network-scanner"


@pytest.fixture
def scanner(qapp, monkeypatch):
    from src.tools.network.scanner import network_scanner as module

    dialogs: list[str] = []
    # start_scan finishes with a blocking QMessageBox summary; record it instead.
    monkeypatch.setattr(
        module.QMessageBox, "information", lambda *a, **k: dialogs.append(str(a[-1]))
    )
    monkeypatch.setattr(
        module.QMessageBox, "warning", lambda *a, **k: dialogs.append(str(a[-1]))
    )

    hub = RFUHub()
    assert launch_registered_tool(hub, TOOL_ID) is True
    window = hub._catalogue_windows[TOOL_ID]
    tool = window if hasattr(window, "scan_button") else window.findChild(module.NetworkScannerGUI)
    assert tool is not None
    yield tool, dialogs
    for win in list(hub._catalogue_windows.values()):
        win.close()
    hub.close()


@pytest.fixture
def listening_port():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 0))
    server.listen(4)
    yield server.getsockname()[1]
    server.close()


@pytest.fixture
def closed_port():
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()  # released: nothing listens here any more
    return port


def _scan(tool, port):
    tool.target_input.setText("127.0.0.1")
    tool.start_port.setValue(port)
    tool.end_port.setValue(port)
    tool.results_text.clear()
    tool.scan_button.click()
    return tool.results_text.toPlainText()


def test_scanner_reports_open_and_closed_local_ports(scanner, listening_port, closed_port):
    tool, dialogs = scanner

    open_output = _scan(tool, listening_port)
    assert f"Port Range: {listening_port}-{listening_port}" in open_output
    assert f"Open ports: [{listening_port}]" in open_output
    assert "Scanned: 1 ports" in open_output
    assert str(listening_port) in dialogs[-1]

    closed_output = _scan(tool, closed_port)
    assert f"Port Range: {closed_port}-{closed_port}" in closed_output
    assert "Open ports: none" in closed_output
    assert "Scanned: 1 ports" in closed_output
    assert dialogs[-1].endswith("Open ports: none")
