"""GUI tests for System Diagnostics: real checks, background work, export."""

from __future__ import annotations

import json
import socket
import tempfile
import threading
import time
from pathlib import Path
from threading import Event

import pytest
from PyQt5.QtCore import QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QFileDialog, QMessageBox

from src.core.workflows import WorkflowCancelled
from src.tools.system.system_diagnostics import checks
from src.tools.system.system_diagnostics import system_diagnostics_gui as gui_module
from src.tools.system.system_diagnostics.checks import CheckResult

PLACEHOLDER_PHRASES = ("ready for implementation", "appears to be functioning normally")


def _wait_idle(window, timeout=5.0):
    deadline = time.monotonic() + timeout
    while window.is_busy() and time.monotonic() < deadline:
        QTest.qWait(10)
    assert not window.is_busy(), "background diagnostic did not finish"


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    scratch = tmp_path / "tmp"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    monkeypatch.setenv("CORE_INATOR_HEADLESS", "1")
    win = gui_module.SystemDiagnosticsGUI()
    yield win
    if win.is_busy():
        win.cancel_running()
        _wait_idle(win)
    win.performance_timer.stop()
    win.close()
    win.deleteLater()
    QTest.qWait(0)


def _all_text(win):
    return "\n".join(
        w.toPlainText()
        for w in (win.hardware_results, win.network_results, win.health_results,
                  win.performance_text)
    )


def test_system_info_tree_has_real_hardware_values(window):
    groups = {
        window.system_info_tree.topLevelItem(i).text(0): window.system_info_tree.topLevelItem(i)
        for i in range(window.system_info_tree.topLevelItemCount())
    }
    assert {"Operating System", "Python Environment", "Hardware"} <= set(groups)
    hardware = groups["Hardware"]
    labels = {hardware.child(i).text(0): hardware.child(i).text(1)
              for i in range(hardware.childCount())}
    assert int(labels["Logical CPUs"]) >= 1


def test_cpu_test_runs_off_the_ui_thread_and_ui_stays_responsive(window, monkeypatch):
    release = Event()
    worker_threads = []

    def slow_cpu(sample, thresholds, cancel):
        worker_threads.append(threading.current_thread())
        release.wait(2)
        return CheckResult("hardware", "CPU", "pass", "4 logical CPUs, 1.0% busy", {})

    monkeypatch.setattr(checks, "cpu_check", slow_cpu)
    ticks = []
    timer = QTimer(window)
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start(5)
    assert window.test_cpu() is True
    QTest.qWait(80)
    assert ticks, "event loop was blocked"
    assert window.is_busy()
    assert not window.full_scan_btn.isEnabled()
    assert window.test_memory() is True  # instant checks still work
    assert window.test_gpu() is False  # but a second background job is refused
    assert "still running" in window.statusBar().currentMessage()
    release.set()
    _wait_idle(window)
    timer.stop()
    assert worker_threads and worker_threads[0] is not threading.main_thread()
    assert window.full_scan_btn.isEnabled()
    assert "[PASS] CPU: 4 logical CPUs" in window.hardware_results.toPlainText()


def test_cancel_stops_a_running_check(window, monkeypatch):
    started = Event()

    def blocking(quick, thresholds, cancel, progress):
        started.set()
        if cancel.wait(3):
            raise WorkflowCancelled()
        return []

    monkeypatch.setattr(checks, "run_health_checks", blocking)
    before = window.health_results.toPlainText()
    assert window.run_full_health_check()
    assert started.wait(2)
    window.cancel_running()
    _wait_idle(window)
    assert "cancel" in window.statusBar().currentMessage().lower()
    assert window.health_results.toPlainText() == before


def test_quick_check_runs_real_health_checks(window):
    assert window.run_quick_check()
    _wait_idle(window)
    text = window.health_results.toPlainText()
    assert "CPU usage" in text and "Memory usage" in text and "Free space on" in text
    assert "Overall:" in text
    assert window.tab_widget.currentIndex() == 4
    assert "Quick Health Check" in window.statusBar().currentMessage()
    assert set(window.results["Health"]) >= {"CPU usage", "Memory usage", "Swap usage"}


def _fast_cpu_sampling(monkeypatch):
    """Keep real psutil checks but skip the 0.5-1 s CPU sampling window."""

    real = checks.psutil.cpu_percent
    monkeypatch.setattr(
        checks.psutil, "cpu_percent", lambda interval=None, percpu=False: real(None, percpu)
    )


def test_full_health_check_reports_load_and_temperature(window, monkeypatch):
    _fast_cpu_sampling(monkeypatch)
    window.run_full_health_check()
    _wait_idle(window)
    text = window.health_results.toPlainText()
    assert "Load average" in text and "Temperatures" in text


def test_hardware_tests_report_measurements(window, monkeypatch):
    monkeypatch.setattr(
        checks, "gpu_check",
        lambda: CheckResult("hardware", "GPU", "unavailable",
                            "GPU details are not detectable without vendor tools"),
    )
    window.disk_test_size.setValue(2)
    window.test_disk()
    _wait_idle(window)
    window.test_gpu()
    _wait_idle(window)
    window.test_memory()
    text = window.hardware_results.toPlainText()
    assert "Disk throughput" in text and "write" in text and "MB/s" in text
    assert "not detectable without vendor tools" in text
    assert "[PASS] Memory" in text or "[WARN] Memory" in text or "[FAIL] Memory" in text
    assert list(Path(tempfile.gettempdir()).iterdir()) == []  # scratch file removed
    assert window.disk_test_size.maximum() <= 64


def test_full_scan_fills_every_tab(window, monkeypatch):
    _fast_cpu_sampling(monkeypatch)
    monkeypatch.setattr(
        checks, "gpu_check", lambda: CheckResult("hardware", "GPU", "unavailable", "none")
    )
    window.run_full_scan()
    _wait_idle(window)
    assert "Full System Scan" in window.hardware_results.toPlainText()
    assert "Interfaces" in window.network_results.toPlainText()
    assert "Overall:" in window.health_results.toPlainText()
    assert "Full system scan complete" in window.statusBar().currentMessage()
    assert {"Hardware", "Network", "Health"} <= set(window.results)


def test_network_tests_only_use_the_entered_host(window):
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(8)
    try:
        window.network_host.setText("127.0.0.1")
        window.network_port.setValue(server.getsockname()[1])
        window.show_network_interfaces()
        assert window.test_dns()
        _wait_idle(window)
        assert window.test_latency()
        _wait_idle(window)
    finally:
        server.close()
    text = window.network_results.toPlainText()
    assert "Interfaces" in text
    assert "[PASS] DNS 127.0.0.1" in text
    assert "TCP 127.0.0.1:" in text and "5/5 connections" in text


def test_network_tests_require_a_host(window):
    window.network_host.setText("  ")
    assert window.test_dns() is False
    assert window.test_latency() is False
    assert "Enter a host" in window.statusBar().currentMessage()


def test_no_placeholder_text_remains(window, monkeypatch):
    monkeypatch.setattr(checks, "cpu_check",
                        lambda *a, **k: CheckResult("hardware", "CPU", "pass", "ok"))
    monkeypatch.setattr(checks, "gpu_check",
                        lambda: CheckResult("hardware", "GPU", "unavailable", "no"))
    for action in (window.test_cpu, window.test_gpu, window.run_quick_health_check):
        action()
        _wait_idle(window)
    window.test_memory()
    window.show_network_interfaces()
    text = _all_text(window).lower()
    for phrase in PLACEHOLDER_PHRASES:
        assert phrase not in text
    source = open(gui_module.__file__, encoding="utf-8").read().lower()
    for phrase in PLACEHOLDER_PHRASES:
        assert phrase not in source


def test_performance_sampler_keeps_bounded_history(window, monkeypatch):
    values = iter([(0.0, 0.0)] + [(float(i), 50.0 + i) for i in range(200)])
    window.sampler = lambda: next(values)
    window.start_performance_monitoring()
    assert window.performance_timer.isActive()
    assert not window.start_monitor_btn.isEnabled() and window.stop_monitor_btn.isEnabled()
    for _ in range(gui_module.HISTORY_LIMIT + 5):
        window.sample_performance()
    assert len(window.performance_history) == gui_module.HISTORY_LIMIT
    assert window.performance_table.rowCount() == gui_module.HISTORY_LIMIT
    assert window.performance_table.item(0, 1).text() == f"{gui_module.HISTORY_LIMIT + 4:.1f}"
    stats = window.performance_stats()
    assert stats["cpu"]["max"] == gui_module.HISTORY_LIMIT + 4
    assert "CPU: now" in window.performance_text.toPlainText()
    window.stop_performance_monitoring()
    assert not window.performance_timer.isActive()
    assert "Monitoring stopped" in window.performance_text.toPlainText()
    window.reset_performance_stats()
    assert window.performance_table.rowCount() == 0 and not window.performance_history


def test_performance_timer_samples_real_values(window):
    window.performance_timer.setInterval(10)
    window.start_performance_monitoring()
    deadline = time.monotonic() + 2
    while len(window.performance_history) < 3 and time.monotonic() < deadline:
        QTest.qWait(10)
    window.stop_performance_monitoring()
    assert len(window.performance_history) >= 3
    _, cpu, memory = window.performance_history[-1]
    assert 0.0 <= cpu <= 100.0 and 0.0 < memory <= 100.0


def test_sampler_failure_stops_monitoring(window):
    calls = []

    def sampler():
        calls.append(1)
        if len(calls) > 1:
            raise RuntimeError("boom")
        return 0.0, 0.0

    window.sampler = sampler
    window.start_performance_monitoring()
    assert window.sample_performance() is None
    assert not window.performance_timer.isActive()
    assert "Sampling stopped" in window.performance_text.toPlainText()


def test_export_report_json(window, tmp_path, monkeypatch):
    target = tmp_path / "report.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(target), "JSON report (*.json)")))
    window.test_memory()
    window.sampler = lambda: (12.0, 34.0)
    window.sample_performance()
    assert window.export_report() == target
    data = json.loads(target.read_text(encoding="utf-8"))
    assert data["results"]["Hardware"][0]["name"] == "Memory"
    assert data["performance"]["samples"][0]["cpu_percent"] == 12.0
    assert "Report saved" in window.statusBar().currentMessage()


def test_export_report_text_and_suffix_from_filter(window, tmp_path, monkeypatch):
    target = tmp_path / "report"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(target), "Text report (*.txt)")))
    written = window.export_report()
    assert written == tmp_path / "report.txt"
    text = written.read_text(encoding="utf-8")
    assert "No checks have been run" in text
    assert "no checks run yet" in window.statusBar().currentMessage()


def test_export_report_cancel_and_failure(window, tmp_path, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    assert window.export_report() is None
    assert "cancelled" in window.statusBar().currentMessage()

    bad = tmp_path / "missing" / "r.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(bad), "")))
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a: warnings.append(a)))
    assert window.export_report() is None
    assert "Could not save" in window.statusBar().currentMessage()
    assert warnings == []  # headless: no modal dialog
    assert not bad.exists()


def test_preferences_show_thresholds(window, monkeypatch):
    shown = []

    class FakeModal:
        def __init__(self, title, message, buttons, parent):
            shown.append(message)

        def exec_(self):
            return 0

    monkeypatch.setattr(gui_module, "Modal", FakeModal)
    window.show_preferences()
    assert "CPU usage: warn >= 85%" in shown[0]
    window.refresh_view()
    assert "refreshed" in window.statusBar().currentMessage()


def test_close_stops_sampler(window):
    window.sampler = lambda: (1.0, 1.0)
    window.start_performance_monitoring()
    window.close()
    assert not window.performance_timer.isActive()
