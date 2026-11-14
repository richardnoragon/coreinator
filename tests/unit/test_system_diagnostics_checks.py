"""Unit tests for the bounded, read-only System Diagnostics checks."""

from __future__ import annotations

import json
import socket
import subprocess
import threading
from collections import namedtuple
from threading import Event

import pytest

from src.core.workflows import WorkflowCancelled
from src.tools.system.system_diagnostics import checks
from src.tools.system.system_diagnostics.checks import (
    FAIL,
    INFO,
    PASS,
    UNAVAILABLE,
    WARN,
    CheckResult,
    Thresholds,
)

VALID = {PASS, WARN, FAIL, INFO, UNAVAILABLE}

VMem = namedtuple("VMem", "total available used percent")
Swap = namedtuple("Swap", "total used percent")
Usage = namedtuple("Usage", "total used free percent")
Part = namedtuple("Part", "device mountpoint fstype opts")
Temp = namedtuple("Temp", "label current high critical")


@pytest.fixture
def listener():
    """A TCP listener on 127.0.0.1 that accepts and closes connections."""

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(16)
    server.settimeout(0.2)
    stop = Event()

    def serve():
        while not stop.is_set():
            try:
                conn, _ = server.accept()
            except (TimeoutError, OSError):
                continue
            conn.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    yield server.getsockname()[1]
    stop.set()
    thread.join(timeout=2)
    server.close()


@pytest.fixture
def work(tmp_path):
    """An empty directory (tmp_path also holds the sandboxed HOME)."""

    path = tmp_path / "work"
    path.mkdir()
    return path


def _closed_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


# ---------------------------------------------------------------- system info


def test_system_info_reports_os_python_and_hardware():
    info = checks.system_info()
    assert info["Operating System"]["System"]
    assert info["Python Environment"]["Version"]
    assert int(info["Hardware"]["Logical CPUs"]) >= 1
    assert info["Hardware"]["Total memory"].split()[-1] in {"MB", "GB", "TB"}


def test_format_bytes():
    assert checks.format_bytes(512) == "512 B"
    assert checks.format_bytes(1536) == "1.5 KB"
    assert checks.format_bytes(5 * 1024**3) == "5.0 GB"
    assert checks.format_bytes(None) == "n/a"


# ------------------------------------------------------------------------ CPU


def test_cpu_check_measures_real_values():
    result = checks.cpu_check(0.05)
    assert result.status in {PASS, WARN, FAIL}
    assert result.details["logical_cpus"] >= 1
    assert 0.0 <= result.details["usage_percent"] <= 100.0
    assert len(result.details["per_cpu_percent"]) == result.details["logical_cpus"]
    assert "ready for implementation" not in result.to_text()


def test_cpu_check_applies_thresholds(monkeypatch):
    monkeypatch.setattr(checks.psutil, "cpu_percent", lambda interval, percpu: [90.0, 90.0])
    assert checks.cpu_check(0.05).status == WARN
    monkeypatch.setattr(checks.psutil, "cpu_percent", lambda interval, percpu: [99.0, 97.0])
    assert checks.cpu_check(0.05).status == FAIL
    monkeypatch.setattr(checks.psutil, "cpu_percent", lambda interval, percpu: [10.0, 20.0])
    result = checks.cpu_check(0.05)
    assert result.status == PASS and result.details["usage_percent"] == 15.0


def test_cpu_check_sample_is_bounded(monkeypatch):
    seen = []
    monkeypatch.setattr(
        checks.psutil, "cpu_percent", lambda interval, percpu: seen.append(interval) or [1.0]
    )
    checks.cpu_check(500)
    checks.cpu_check(0)
    assert seen == [2.0, 0.05]


def test_cpu_check_honours_cancel():
    cancel = Event()
    cancel.set()
    with pytest.raises(WorkflowCancelled):
        checks.cpu_check(0.05, cancel=cancel)


# --------------------------------------------------------------------- memory


def test_memory_check_real_and_rated(monkeypatch):
    real = checks.memory_check()
    assert real.status in {PASS, WARN, FAIL} and "usage_percent" in real.details
    monkeypatch.setattr(checks.psutil, "virtual_memory", lambda: VMem(100, 10, 90, 90.0))
    monkeypatch.setattr(checks.psutil, "swap_memory", lambda: Swap(0, 0, 0.0))
    assert checks.memory_check().status == WARN
    monkeypatch.setattr(checks.psutil, "virtual_memory", lambda: VMem(100, 2, 98, 98.0))
    assert checks.memory_check().status == FAIL


def test_swap_check(monkeypatch):
    monkeypatch.setattr(checks.psutil, "swap_memory", lambda: Swap(0, 0, 0.0))
    assert checks.swap_check().status == INFO
    monkeypatch.setattr(checks.psutil, "swap_memory", lambda: Swap(100, 60, 60.0))
    assert checks.swap_check().status == WARN
    monkeypatch.setattr(checks.psutil, "swap_memory", lambda: Swap(100, 90, 90.0))
    assert checks.swap_check().status == FAIL


# ----------------------------------------------------------------------- disk


def test_disk_usage_checks_rate_free_space(monkeypatch):
    parts = [
        Part("/dev/a", "/a", "ext4", "rw"),
        Part("/dev/b", "/b", "ext4", "rw"),
        Part("/dev/c", "/c", "ext4", "rw,noatime"),
        Part("/dev/d", "/d", "squashfs", "ro"),
        Part("/dev/a", "/a", "ext4", "rw"),  # duplicate mount is reported once
    ]
    usage = {
        "/a": Usage(100, 50, 50, 50.0),
        "/b": Usage(100, 90, 10, 90.0),
        "/c": Usage(100, 98, 2, 98.0),
        "/d": Usage(100, 100, 0, 100.0),
    }
    monkeypatch.setattr(checks.psutil, "disk_partitions", lambda all=False: parts)
    monkeypatch.setattr(checks.psutil, "disk_usage", lambda m: usage[m])
    results = {r.name: r for r in checks.disk_usage_checks()}
    assert list(results) == ["Disk /a", "Disk /b", "Disk /c", "Disk /d"]
    assert results["Disk /a"].status == PASS
    assert results["Disk /b"].status == WARN
    assert results["Disk /c"].status == FAIL
    assert results["Disk /d"].status == INFO and "Read-only" in results["Disk /d"].summary


def test_disk_usage_unreadable_mount(monkeypatch):
    def boom(mount):
        raise PermissionError("denied")

    monkeypatch.setattr(checks.psutil, "disk_usage", boom)
    [result] = checks.disk_usage_checks(mountpoints=["/nope"])
    assert result.status == UNAVAILABLE and "denied" in result.summary


def test_disk_usage_real_root():
    results = checks.disk_usage_checks(mountpoints=[checks._mount_for(".")])
    assert results and results[0].status in VALID


def test_disk_throughput_writes_only_inside_temp_and_cleans_up(work):
    steps = []
    result = checks.disk_throughput(
        2, directory=work, progress=lambda d, t, m: steps.append((d, t))
    )
    assert result.status == INFO
    assert result.details["size_mb"] == 2
    assert result.details["write_mb_per_s"] > 0 and result.details["read_mb_per_s"] > 0
    assert "OS cache" in result.summary
    assert list(work.iterdir()) == []
    assert steps[-1] == (4, 4)


def test_disk_throughput_size_is_capped(work, monkeypatch):
    monkeypatch.setattr(checks, "MAX_THROUGHPUT_MB", 2)
    result = checks.disk_throughput(10_000, directory=work)
    assert result.details["size_mb"] == 2
    assert checks.disk_throughput(-5, directory=work).details["size_mb"] == 1
    assert list(work.iterdir()) == []


def test_disk_throughput_default_cap_is_at_most_64mb():
    assert checks.MAX_THROUGHPUT_MB <= 64
    assert checks.DEFAULT_THROUGHPUT_MB <= checks.MAX_THROUGHPUT_MB


def test_disk_throughput_cancel_cleans_up(work):
    cancel = Event()

    def progress(done, total, message):
        if done == 1:
            cancel.set()

    with pytest.raises(WorkflowCancelled):
        checks.disk_throughput(3, directory=work, cancel=cancel, progress=progress)
    assert list(work.iterdir()) == []


# ------------------------------------------------------------------------ GPU


def test_gpu_unavailable_without_vendor_tools():
    result = checks.gpu_check(which=lambda name: None)
    assert result.status == UNAVAILABLE
    assert "not detectable without vendor tools" in result.summary


def test_gpu_parses_nvidia_smi():
    calls = []

    def run(args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(
            args,
            0,
            "NVIDIA RTX 4000, 8192, 1024, 12, 45, 550.54\n"
            "Tesla T4, 15360, 0, 0, 38, 550.54\n",
            "",
        )

    result = checks.gpu_check(which=lambda name: "/usr/bin/nvidia-smi", run=run)
    assert result.status == INFO
    assert "2 NVIDIA GPU(s)" in result.summary
    assert result.details["gpu0"]["memory_total_mib"] == "8192"
    assert result.details["gpu1"]["name"] == "Tesla T4"
    assert calls[0][1]["timeout"] <= 10 and calls[0][1]["check"] is False


def test_gpu_nvidia_smi_failure_is_reported_honestly():
    def failing(args, **kwargs):
        return subprocess.CompletedProcess(args, 9, "", "NVIDIA-SMI has failed\n")

    result = checks.gpu_check(which=lambda name: "nvidia-smi", run=failing)
    assert result.status == UNAVAILABLE and "code 9" in result.summary

    def raising(args, **kwargs):
        raise subprocess.TimeoutExpired(args, 10)

    assert checks.gpu_check(which=lambda n: "nvidia-smi", run=raising).status == UNAVAILABLE
    empty = checks.gpu_check(
        which=lambda n: "nvidia-smi",
        run=lambda args, **k: subprocess.CompletedProcess(args, 0, "\n", ""),
    )
    assert empty.status == UNAVAILABLE


def test_parse_nvidia_smi_skips_malformed_lines():
    assert checks.parse_nvidia_smi("garbage\n, , , , , \n") == []


# -------------------------------------------------------------------- network


def test_network_interfaces_lists_loopback():
    result = checks.network_interfaces()
    assert result.status == INFO
    assert result.details
    addresses = [a for d in result.details.values() for a in d["addresses"]]
    assert any("127.0.0.1" in a or "::1" in a for a in addresses)


def test_dns_lookup_localhost_and_failures():
    ok = checks.dns_lookup("localhost")
    assert ok.status == PASS and ok.details["addresses"]
    assert checks.dns_lookup("").status == FAIL
    assert checks.dns_lookup("bad host").status == FAIL

    def resolver(*args):
        raise socket.gaierror(-2, "Name or service not known")

    failed = checks.dns_lookup("nowhere.invalid", resolver=resolver)
    assert failed.status == FAIL and "Could not resolve" in failed.summary


def test_tcp_latency_against_local_listener(listener):
    progress = []
    result = checks.tcp_latency(
        "127.0.0.1", listener, attempts=3, timeout=1, progress=lambda *a: progress.append(a)
    )
    assert result.status == PASS
    assert result.details["succeeded"] == 3
    assert result.details["min_ms"] <= result.details["avg_ms"] <= result.details["max_ms"]
    assert len(progress) == 3


def test_tcp_latency_refused_port_fails():
    result = checks.tcp_latency("127.0.0.1", _closed_port(), attempts=2, timeout=0.5)
    assert result.status == FAIL and result.details["succeeded"] == 0


def test_tcp_latency_partial_success_warns():
    outcomes = iter([OSError("timed out"), None])

    class _Sock:
        def close(self):
            pass

    def connect(addr, timeout):
        outcome = next(outcomes)
        if outcome is not None:
            raise outcome
        return _Sock()

    result = checks.tcp_latency("127.0.0.1", 9, attempts=2, connect=connect)
    assert result.status == WARN and result.details["errors"] == ["timed out"]


def test_tcp_latency_validates_and_bounds_input():
    assert checks.tcp_latency("127.0.0.1", 0).status == FAIL
    assert checks.tcp_latency("127.0.0.1", 70000).status == FAIL
    assert checks.tcp_latency("", 80).status == FAIL
    attempts = []

    def connect(addr, timeout):
        attempts.append(timeout)
        raise OSError("refused")

    checks.tcp_latency("127.0.0.1", 80, attempts=1000, timeout=99, connect=connect)
    assert len(attempts) == checks.MAX_LATENCY_ATTEMPTS and set(attempts) == {10.0}


def test_tcp_latency_cancel():
    cancel = Event()
    cancel.set()
    with pytest.raises(WorkflowCancelled):
        checks.tcp_latency("127.0.0.1", 80, cancel=cancel)


# --------------------------------------------------------------------- health


def test_load_and_temperature_checks(monkeypatch):
    monkeypatch.setattr(checks.psutil, "cpu_count", lambda logical=True: 2)
    monkeypatch.setattr(checks.psutil, "getloadavg", lambda: (1.0, 1.0, 1.0))
    assert checks.load_check().status == PASS
    monkeypatch.setattr(checks.psutil, "getloadavg", lambda: (4.0, 1.0, 1.0))
    assert checks.load_check().status == WARN
    monkeypatch.setattr(checks.psutil, "getloadavg", lambda: (8.0, 1.0, 1.0))
    assert checks.load_check().status == FAIL

    monkeypatch.setattr(
        checks.psutil,
        "sensors_temperatures",
        lambda: {"coretemp": [Temp("Core 0", 50.0, None, None), Temp("", 85.0, None, None)]},
        raising=False,
    )
    temp = checks.temperature_check()
    assert temp.status == WARN and "85.0" in temp.summary
    monkeypatch.setattr(checks.psutil, "sensors_temperatures", lambda: {}, raising=False)
    assert checks.temperature_check().status == UNAVAILABLE


def test_quick_health_checks_are_real_and_rated():
    progress = []
    results = checks.run_health_checks(True, progress=lambda *a: progress.append(a))
    names = [r.name for r in results]
    assert names[:3] == ["CPU usage", "Memory usage", "Swap usage"]
    assert any(n.startswith("Free space on") for n in names)
    assert all(r.status in VALID and r.category == "health" for r in results)
    assert progress[-1][0] == progress[-1][1]


def test_full_health_checks_add_load_and_temperatures(monkeypatch):
    monkeypatch.setattr(checks.psutil, "cpu_percent", lambda interval, percpu: [1.0])
    names = [r.name for r in checks.run_health_checks(False)]
    assert "Load average" in names and "Temperatures" in names


def test_health_thresholds_are_explicit():
    strict = Thresholds(cpu_warn=0, cpu_fail=0, memory_warn=0, memory_fail=0)
    results = {r.name: r for r in checks.run_health_checks(True, strict)}
    assert results["CPU usage"].status == FAIL
    assert results["Memory usage"].status == FAIL
    assert any("CPU usage: warn >= 85%" in line for line in Thresholds().describe())


def test_health_checks_cancel():
    cancel = Event()
    cancel.set()
    with pytest.raises(WorkflowCancelled):
        checks.run_health_checks(True, cancel=cancel)


def test_overall_status_and_summary():
    ok = CheckResult("health", "a", PASS, "")
    warn = CheckResult("health", "b", WARN, "")
    fail = CheckResult("health", "c", FAIL, "")
    assert checks.overall_status([ok]) == PASS
    assert checks.overall_status([ok, warn]) == WARN
    assert checks.overall_status([ok, warn, fail]) == FAIL
    assert checks.summarize([ok, warn, fail]) == "Overall: FAIL (1 pass, 1 warn, 1 fail)"


# -------------------------------------------------------------------- reports


def test_write_report_json_and_text(work):
    result = CheckResult("hardware", "CPU", PASS, "fine", {"usage_percent": 3.5})
    report = checks.build_report({"Hardware": [result]})
    json_path = checks.write_report(work / "r.json", report)
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["tool"] == "system-diagnostics"
    assert data["results"]["Hardware"][0]["details"]["usage_percent"] == 3.5
    assert data["thresholds"]["cpu_warn"] == 85.0

    text = checks.write_report(work / "r.txt", report).read_text(encoding="utf-8")
    assert "[PASS] CPU: fine" in text and "== Thresholds ==" in text
    assert sorted(p.name for p in work.iterdir()) == ["r.json", "r.txt"]


def test_report_text_without_results(tmp_path):
    text = checks.report_to_text(checks.build_report({}))
    assert "No checks have been run" in text


def test_write_report_failure_leaves_no_temp_file(work, monkeypatch):
    def broken_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(checks.os, "replace", broken_replace)
    with pytest.raises(OSError):
        checks.write_report(work / "r.json", checks.build_report({}))
    assert list(work.iterdir()) == []
