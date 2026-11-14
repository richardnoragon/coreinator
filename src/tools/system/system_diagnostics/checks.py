"""Bounded, read-only diagnostic checks used by the System Diagnostics tool.

Every function here is safe to call from a worker thread: none of them touch
Qt.  Each returns plain data (``CheckResult`` / dicts) so the GUI, the report
exporter and the tests can share one implementation.

Scope and safety rules:

* Everything is read-only except :func:`disk_throughput`, which writes a
  single scratch file (at most :data:`MAX_THROUGHPUT_MB` MiB) inside a fresh
  temporary directory and always removes it.
* Network checks only contact the host the caller passes in (DNS lookup and
  TCP connect).  Nothing here contacts the internet on its own.
* GPU details come from ``nvidia-smi`` when it is installed; otherwise the
  result says plainly that the GPU cannot be inspected.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from threading import Event
from typing import Any

from src.core.clock import local_fromtimestamp, local_now
from src.core.workflows import WorkflowCancelled

try:
    import psutil
except ImportError:  # pragma: no cover - psutil is a declared dependency
    psutil = None

PASS = "pass"
WARN = "warn"
FAIL = "fail"
INFO = "info"
UNAVAILABLE = "unavailable"

MAX_THROUGHPUT_MB = 64
DEFAULT_THROUGHPUT_MB = 16
MAX_LATENCY_ATTEMPTS = 10

Progress = Callable[[int, int, str], None]


def _no_progress(_done: int, _total: int, _message: str) -> None:
    return None


@dataclass
class CheckResult:
    """One measured check: a status, a human summary and the raw values."""

    category: str
    name: str
    status: str
    summary: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_text(self) -> str:
        lines = [f"[{self.status.upper()}] {self.name}: {self.summary}"]
        for key, value in self.details.items():
            lines.append(f"    {key}: {_format_value(value)}")
        return "\n".join(lines)


@dataclass(frozen=True)
class Thresholds:
    """Explicit thresholds used by the health checks (percentages)."""

    cpu_warn: float = 85.0
    cpu_fail: float = 95.0
    memory_warn: float = 85.0
    memory_fail: float = 95.0
    swap_warn: float = 50.0
    swap_fail: float = 80.0
    disk_free_warn: float = 15.0  # warn when free space falls below this %
    disk_free_fail: float = 5.0
    load_per_core_warn: float = 1.5
    load_per_core_fail: float = 3.0
    temperature_warn: float = 80.0  # degrees Celsius
    temperature_fail: float = 95.0

    def describe(self) -> list[str]:
        return [
            f"CPU usage: warn >= {self.cpu_warn:g}%, fail >= {self.cpu_fail:g}%",
            f"Memory usage: warn >= {self.memory_warn:g}%, fail >= {self.memory_fail:g}%",
            f"Swap usage: warn >= {self.swap_warn:g}%, fail >= {self.swap_fail:g}%",
            f"Disk free space: warn < {self.disk_free_warn:g}%, fail < {self.disk_free_fail:g}%",
            (
                "Load average per core: "
                f"warn >= {self.load_per_core_warn:g}, fail >= {self.load_per_core_fail:g}"
            ),
            f"Temperature: warn >= {self.temperature_warn:g} C, fail >= {self.temperature_fail:g} C",
        ]


DEFAULT_THRESHOLDS = Thresholds()


def format_bytes(value: float | None) -> str:
    if value is None:
        return "n/a"
    size = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(size) < 1024 or unit == "TB":
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"  # pragma: no cover - loop always returns


def _format_value(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.2f}"
    if isinstance(value, (list, tuple)):
        return ", ".join(_format_value(v) for v in value) or "(none)"
    if isinstance(value, dict):
        return "; ".join(f"{k}={_format_value(v)}" for k, v in value.items()) or "(none)"
    return str(value)


def _rate(value: float, warn: float, fail: float, *, higher_is_worse: bool = True) -> str:
    if higher_is_worse:
        if value >= fail:
            return FAIL
        return WARN if value >= warn else PASS
    if value < fail:
        return FAIL
    return WARN if value < warn else PASS


def _check_cancel(cancel: Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise WorkflowCancelled()


def _require_psutil(category: str, name: str) -> CheckResult | None:
    if psutil is None:
        return CheckResult(category, name, UNAVAILABLE, "psutil is not installed")
    return None


# ---------------------------------------------------------------------------
# System information
# ---------------------------------------------------------------------------


def system_info() -> dict[str, dict[str, str]]:
    """Static facts about the OS, Python and (if psutil is present) the host."""

    info: dict[str, dict[str, str]] = {
        "Operating System": {
            "System": platform.system(),
            "Release": platform.release(),
            "Version": platform.version(),
            "Machine": platform.machine(),
            "Processor": platform.processor() or "(not reported)",
        },
        "Python Environment": {
            "Version": platform.python_version(),
            "Implementation": platform.python_implementation(),
            "Executable": sys.executable,
        },
    }
    if psutil is not None:
        hardware = {
            "Logical CPUs": str(psutil.cpu_count(logical=True) or "unknown"),
            "Physical cores": str(psutil.cpu_count(logical=False) or "unknown"),
            "Total memory": format_bytes(psutil.virtual_memory().total),
        }
        try:
            boot = local_fromtimestamp(psutil.boot_time())
            hardware["Boot time"] = boot.strftime("%Y-%m-%d %H:%M:%S")
        except (OSError, RuntimeError):
            hardware["Boot time"] = "(not available)"
        info["Hardware"] = hardware
    return info


# ---------------------------------------------------------------------------
# Hardware checks
# ---------------------------------------------------------------------------


def cpu_check(
    sample_seconds: float = 0.5,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    cancel: Event | None = None,
) -> CheckResult:
    """CPU count, frequency, a short sampled utilisation and load average."""

    missing = _require_psutil("hardware", "CPU")
    if missing:
        return missing
    _check_cancel(cancel)
    sample_seconds = max(0.05, min(float(sample_seconds), 2.0))
    details: dict[str, Any] = {
        "logical_cpus": psutil.cpu_count(logical=True),
        "physical_cores": psutil.cpu_count(logical=False),
    }
    try:
        freq = psutil.cpu_freq()
    except (OSError, NotImplementedError, RuntimeError):
        freq = None
    if freq is not None:
        details["frequency_mhz"] = {
            "current": round(freq.current, 1),
            "min": round(freq.min, 1),
            "max": round(freq.max, 1),
        }
    else:
        details["frequency_mhz"] = "not reported by this platform"
    per_cpu = psutil.cpu_percent(interval=sample_seconds, percpu=True)
    _check_cancel(cancel)
    usage = sum(per_cpu) / len(per_cpu) if per_cpu else 0.0
    details["usage_percent"] = round(usage, 1)
    details["per_cpu_percent"] = [round(v, 1) for v in per_cpu]
    details["sample_seconds"] = sample_seconds
    load = load_average()
    details["load_average"] = (
        [round(v, 2) for v in load] if load is not None else "not available on this platform"
    )
    status = _rate(usage, thresholds.cpu_warn, thresholds.cpu_fail)
    return CheckResult(
        "hardware",
        "CPU",
        status,
        f"{details['logical_cpus']} logical CPUs, {usage:.1f}% busy over {sample_seconds:g}s",
        details,
    )


def load_average() -> tuple[float, float, float] | None:
    if psutil is None or not hasattr(psutil, "getloadavg"):
        return None
    try:
        values = psutil.getloadavg()
    except (OSError, AttributeError):
        return None
    return (float(values[0]), float(values[1]), float(values[2]))


def memory_check(thresholds: Thresholds = DEFAULT_THRESHOLDS) -> CheckResult:
    missing = _require_psutil("hardware", "Memory")
    if missing:
        return missing
    vm = psutil.virtual_memory()
    sw = psutil.swap_memory()
    details = {
        "total": format_bytes(vm.total),
        "available": format_bytes(vm.available),
        "used": format_bytes(vm.used),
        "usage_percent": round(float(vm.percent), 1),
        "swap_total": format_bytes(sw.total),
        "swap_used": format_bytes(sw.used),
        "swap_percent": round(float(sw.percent), 1),
    }
    status = _rate(float(vm.percent), thresholds.memory_warn, thresholds.memory_fail)
    return CheckResult(
        "hardware",
        "Memory",
        status,
        f"{vm.percent:.1f}% of {format_bytes(vm.total)} in use, "
        f"{format_bytes(vm.available)} available",
        details,
    )


def _partitions(all_partitions: bool = False) -> list[Any]:
    try:
        parts = psutil.disk_partitions(all=all_partitions)
    except OSError:
        return []
    seen: set[str] = set()
    unique = []
    for part in parts:
        if part.mountpoint in seen:
            continue
        seen.add(part.mountpoint)
        unique.append(part)
    return unique


READ_ONLY_FSTYPES = frozenset({"squashfs", "iso9660", "udf", "cramfs", "erofs"})


def _is_read_only(part: Any) -> bool:
    opts = {o.strip() for o in str(getattr(part, "opts", "")).split(",")}
    return "ro" in opts or str(getattr(part, "fstype", "")).lower() in READ_ONLY_FSTYPES


def disk_usage_checks(
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    mountpoints: Iterable[str] | None = None,
    cancel: Event | None = None,
) -> list[CheckResult]:
    """Usage and free-space rating for each mounted partition."""

    missing = _require_psutil("hardware", "Disk usage")
    if missing:
        return [missing]
    targets = list(mountpoints) if mountpoints is not None else [
        p.mountpoint for p in _partitions()
    ]
    if not targets:
        targets = [os.path.abspath(os.sep)]
    parts = {p.mountpoint: p for p in _partitions()}
    results = []
    for mount in targets:
        _check_cancel(cancel)
        part = parts.get(mount)
        fstype = part.fstype if part is not None else "unknown"
        try:
            usage = psutil.disk_usage(mount)
        except (OSError, PermissionError) as exc:
            results.append(
                CheckResult("hardware", f"Disk {mount}", UNAVAILABLE, f"Could not read usage: {exc}")
            )
            continue
        free_pct = 100.0 - float(usage.percent)
        if part is not None and _is_read_only(part):
            results.append(
                CheckResult(
                    "hardware",
                    f"Disk {mount}",
                    INFO,
                    f"Read-only {fstype} filesystem ({format_bytes(usage.total)}); "
                    "free space is not rated",
                    {"filesystem": fstype, "total": format_bytes(usage.total)},
                )
            )
            continue
        status = _rate(
            free_pct, thresholds.disk_free_warn, thresholds.disk_free_fail, higher_is_worse=False
        )
        results.append(
            CheckResult(
                "hardware",
                f"Disk {mount}",
                status,
                f"{format_bytes(usage.free)} free of {format_bytes(usage.total)} "
                f"({free_pct:.1f}% free)",
                {
                    "filesystem": fstype,
                    "total": format_bytes(usage.total),
                    "used": format_bytes(usage.used),
                    "free": format_bytes(usage.free),
                    "free_percent": round(free_pct, 1),
                },
            )
        )
    return results


def disk_throughput(
    size_mb: int = DEFAULT_THROUGHPUT_MB,
    directory: str | os.PathLike[str] | None = None,
    cancel: Event | None = None,
    progress: Progress = _no_progress,
    chunk_mb: int = 1,
) -> CheckResult:
    """Timed sequential write + read of a scratch file in a fresh temp dir.

    The size is capped at :data:`MAX_THROUGHPUT_MB`.  The scratch directory is
    always removed, including on cancellation or error.  Read speed may be
    served from the OS page cache, which the summary says.
    """

    size_mb = max(1, min(int(size_mb), MAX_THROUGHPUT_MB))
    chunk = max(1, min(int(chunk_mb), size_mb)) * 1024 * 1024
    total = size_mb * 1024 * 1024
    steps = (total // chunk) * 2
    block = os.urandom(chunk)
    with tempfile.TemporaryDirectory(prefix="coreinator-diskcheck-", dir=directory) as tmp:
        path = Path(tmp) / "throughput.bin"
        done = 0
        start = time.perf_counter()
        with open(path, "wb") as handle:
            written = 0
            while written < total:
                _check_cancel(cancel)
                handle.write(block)
                written += chunk
                done += 1
                progress(done, steps, "Writing test file")
            handle.flush()
            os.fsync(handle.fileno())
        write_seconds = max(time.perf_counter() - start, 1e-9)
        start = time.perf_counter()
        read = 0
        with open(path, "rb") as handle:
            while True:
                _check_cancel(cancel)
                data = handle.read(chunk)
                if not data:
                    break
                read += len(data)
                done += 1
                progress(min(done, steps), steps, "Reading test file")
        read_seconds = max(time.perf_counter() - start, 1e-9)
        location = str(Path(tmp).parent)
    if read != total:
        return CheckResult(
            "hardware", "Disk throughput", FAIL, f"Read back {read} of {total} bytes", {}
        )
    write_mbps = size_mb / write_seconds
    read_mbps = size_mb / read_seconds
    return CheckResult(
        "hardware",
        "Disk throughput",
        INFO,
        f"write {write_mbps:.1f} MB/s, read {read_mbps:.1f} MB/s "
        f"({size_mb} MB in {location}; read may be served from the OS cache)",
        {
            "size_mb": size_mb,
            "location": location,
            "write_mb_per_s": round(write_mbps, 1),
            "read_mb_per_s": round(read_mbps, 1),
            "write_seconds": round(write_seconds, 4),
            "read_seconds": round(read_seconds, 4),
        },
    )


Runner = Callable[..., "subprocess.CompletedProcess[str]"]

_NVIDIA_FIELDS = (
    "name",
    "memory.total",
    "memory.used",
    "utilization.gpu",
    "temperature.gpu",
    "driver_version",
)


def gpu_check(
    which: Callable[[str], str | None] = shutil.which,
    run: Runner = subprocess.run,
) -> CheckResult:
    """Report NVIDIA GPUs via ``nvidia-smi`` if present; otherwise say unavailable."""

    exe = which("nvidia-smi")
    if not exe:
        return CheckResult(
            "hardware",
            "GPU",
            UNAVAILABLE,
            "GPU details are not detectable without vendor tools "
            "(nvidia-smi was not found on PATH).",
        )
    try:
        proc = run(
            [exe, f"--query-gpu={','.join(_NVIDIA_FIELDS)}", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return CheckResult("hardware", "GPU", UNAVAILABLE, f"nvidia-smi could not run: {exc}")
    if proc.returncode != 0:
        message = (proc.stderr or proc.stdout or "").strip().splitlines()
        return CheckResult(
            "hardware",
            "GPU",
            UNAVAILABLE,
            f"nvidia-smi exited with code {proc.returncode}"
            + (f": {message[0]}" if message else ""),
        )
    gpus = parse_nvidia_smi(proc.stdout)
    if not gpus:
        return CheckResult("hardware", "GPU", UNAVAILABLE, "nvidia-smi reported no GPUs")
    names = ", ".join(g["name"] for g in gpus)
    return CheckResult(
        "hardware",
        "GPU",
        INFO,
        f"{len(gpus)} NVIDIA GPU(s): {names}",
        {f"gpu{i}": gpu for i, gpu in enumerate(gpus)},
    )


def parse_nvidia_smi(output: str) -> list[dict[str, str]]:
    gpus = []
    for line in output.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) != len(_NVIDIA_FIELDS) or not parts[0]:
            continue
        gpu = dict(zip(_NVIDIA_FIELDS, parts))
        gpus.append(
            {
                "name": gpu["name"],
                "memory_total_mib": gpu["memory.total"],
                "memory_used_mib": gpu["memory.used"],
                "utilization_percent": gpu["utilization.gpu"],
                "temperature_c": gpu["temperature.gpu"],
                "driver_version": gpu["driver_version"],
            }
        )
    return gpus


# ---------------------------------------------------------------------------
# Network checks (only ever contact the host the caller supplies)
# ---------------------------------------------------------------------------


def network_interfaces() -> CheckResult:
    missing = _require_psutil("network", "Interfaces")
    if missing:
        return missing
    try:
        addrs = psutil.net_if_addrs()
        stats = psutil.net_if_stats()
    except OSError as exc:
        return CheckResult("network", "Interfaces", UNAVAILABLE, f"Could not list interfaces: {exc}")
    families = {socket.AF_INET: "IPv4", socket.AF_INET6: "IPv6"}
    link = getattr(psutil, "AF_LINK", None)
    details: dict[str, Any] = {}
    up = 0
    for name in sorted(addrs):
        stat = stats.get(name)
        is_up = bool(stat and stat.isup)
        up += int(is_up)
        entries = []
        for addr in addrs[name]:
            if addr.family in families:
                entries.append(f"{families[addr.family]} {addr.address}")
            elif link is not None and addr.family == link:
                entries.append(f"MAC {addr.address}")
        details[name] = {
            "state": "up" if is_up else "down",
            "speed_mbps": stat.speed if stat else 0,
            "addresses": entries,
        }
    return CheckResult(
        "network", "Interfaces", INFO, f"{len(addrs)} interface(s), {up} up", details
    )


def _validate_host(host: str) -> str:
    host = (host or "").strip()
    if not host or any(c.isspace() for c in host) or len(host) > 253:
        raise ValueError("Enter a host name or IP address")
    return host


def dns_lookup(
    host: str,
    resolver: Callable[..., list[Any]] = socket.getaddrinfo,
) -> CheckResult:
    """Resolve *host* with the system resolver and time it."""

    try:
        host = _validate_host(host)
    except ValueError as exc:
        return CheckResult("network", "DNS", FAIL, str(exc))
    start = time.perf_counter()
    try:
        infos = resolver(host, None, 0, socket.SOCK_STREAM)
    except (socket.gaierror, OSError, UnicodeError) as exc:
        elapsed = (time.perf_counter() - start) * 1000
        return CheckResult(
            "network",
            f"DNS {host}",
            FAIL,
            f"Could not resolve {host}: {exc}",
            {"elapsed_ms": round(elapsed, 2)},
        )
    elapsed = (time.perf_counter() - start) * 1000
    addresses = sorted({str(info[4][0]) for info in infos})
    return CheckResult(
        "network",
        f"DNS {host}",
        PASS,
        f"{host} resolved to {len(addresses)} address(es) in {elapsed:.1f} ms",
        {"addresses": addresses, "elapsed_ms": round(elapsed, 2)},
    )


def tcp_latency(
    host: str,
    port: int,
    attempts: int = 3,
    timeout: float = 2.0,
    cancel: Event | None = None,
    progress: Progress = _no_progress,
    connect: Callable[..., socket.socket] = socket.create_connection,
) -> CheckResult:
    """Time TCP connections to *host*:*port* (no data is sent)."""

    try:
        host = _validate_host(host)
        port = int(port)
        if not 1 <= port <= 65535:
            raise ValueError("Port must be between 1 and 65535")
    except ValueError as exc:
        return CheckResult("network", "TCP connect", FAIL, str(exc))
    attempts = max(1, min(int(attempts), MAX_LATENCY_ATTEMPTS))
    timeout = max(0.1, min(float(timeout), 10.0))
    samples: list[float] = []
    errors: list[str] = []
    for index in range(attempts):
        _check_cancel(cancel)
        start = time.perf_counter()
        try:
            sock = connect((host, port), timeout=timeout)
        except OSError as exc:
            errors.append(str(exc) or exc.__class__.__name__)
        else:
            samples.append((time.perf_counter() - start) * 1000)
            sock.close()
        progress(index + 1, attempts, f"Connecting to {host}:{port}")
    name = f"TCP {host}:{port}"
    details: dict[str, Any] = {
        "attempts": attempts,
        "succeeded": len(samples),
        "timeout_s": timeout,
    }
    if samples:
        details.update(
            min_ms=round(min(samples), 2),
            avg_ms=round(sum(samples) / len(samples), 2),
            max_ms=round(max(samples), 2),
        )
    if errors:
        details["errors"] = sorted(set(errors))
    if not samples:
        return CheckResult(
            "network", name, FAIL, f"Could not connect to {host}:{port} ({errors[0]})", details
        )
    status = PASS if not errors else WARN
    return CheckResult(
        "network",
        name,
        status,
        f"{len(samples)}/{attempts} connections, average {details['avg_ms']:.2f} ms",
        details,
    )


# ---------------------------------------------------------------------------
# Health checks
# ---------------------------------------------------------------------------


def _health_from(result: CheckResult, name: str) -> CheckResult:
    return CheckResult("health", name, result.status, result.summary, result.details)


def swap_check(thresholds: Thresholds = DEFAULT_THRESHOLDS) -> CheckResult:
    missing = _require_psutil("health", "Swap usage")
    if missing:
        return missing
    sw = psutil.swap_memory()
    if not sw.total:
        return CheckResult("health", "Swap usage", INFO, "No swap configured", {"swap_total": 0})
    status = _rate(float(sw.percent), thresholds.swap_warn, thresholds.swap_fail)
    return CheckResult(
        "health",
        "Swap usage",
        status,
        f"{sw.percent:.1f}% of {format_bytes(sw.total)} swap in use",
        {"swap_percent": round(float(sw.percent), 1), "swap_total": format_bytes(sw.total)},
    )


def load_check(thresholds: Thresholds = DEFAULT_THRESHOLDS) -> CheckResult:
    load = load_average()
    cpus = (psutil.cpu_count(logical=True) if psutil is not None else None) or 1
    if load is None:
        return CheckResult("health", "Load average", UNAVAILABLE, "Not available on this platform")
    per_core = load[0] / cpus
    status = _rate(per_core, thresholds.load_per_core_warn, thresholds.load_per_core_fail)
    return CheckResult(
        "health",
        "Load average",
        status,
        f"1-minute load {load[0]:.2f} over {cpus} CPUs ({per_core:.2f} per CPU)",
        {"load_1_5_15": [round(v, 2) for v in load], "per_cpu_1min": round(per_core, 2)},
    )


def temperature_check(thresholds: Thresholds = DEFAULT_THRESHOLDS) -> CheckResult:
    reader = getattr(psutil, "sensors_temperatures", None) if psutil is not None else None
    if reader is None:
        return CheckResult(
            "health", "Temperatures", UNAVAILABLE, "Temperature sensors are not exposed here"
        )
    try:
        sensors = reader() or {}
    except (OSError, RuntimeError):
        sensors = {}
    readings = {
        f"{chip}/{entry.label or index}": float(entry.current)
        for chip, entries in sensors.items()
        for index, entry in enumerate(entries)
        if entry.current is not None
    }
    if not readings:
        return CheckResult(
            "health", "Temperatures", UNAVAILABLE, "No temperature sensors were reported"
        )
    hottest_name, hottest = max(readings.items(), key=lambda kv: kv[1])
    status = _rate(hottest, thresholds.temperature_warn, thresholds.temperature_fail)
    return CheckResult(
        "health",
        "Temperatures",
        status,
        f"Hottest sensor {hottest_name} at {hottest:.1f} C",
        {k: round(v, 1) for k, v in readings.items()},
    )


def _system_mountpoints() -> list[str]:
    candidates = [os.path.abspath(os.sep), tempfile.gettempdir(), str(Path.home())]
    seen: list[str] = []
    for path in candidates:
        try:
            if not os.path.exists(path):
                continue
        except OSError:
            continue
        mount = _mount_for(path)
        if mount not in seen:
            seen.append(mount)
    return seen


def _mount_for(path: str) -> str:
    current = os.path.abspath(path)
    while not os.path.ismount(current):
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return current


def run_health_checks(
    quick: bool = True,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    cancel: Event | None = None,
    progress: Progress = _no_progress,
) -> list[CheckResult]:
    """Run the health checks and return one rated result per check.

    *quick* samples the CPU briefly and checks the system/home/temp volumes;
    the full variant samples longer, checks every partition and adds load
    average and temperature sensors.
    """

    steps: list[tuple[str, Callable[[], list[CheckResult]]]] = [
        (
            "CPU usage",
            lambda: [
                _health_from(
                    cpu_check(0.3 if quick else 1.0, thresholds, cancel), "CPU usage"
                )
            ],
        ),
        ("Memory usage", lambda: [_health_from(memory_check(thresholds), "Memory usage")]),
        ("Swap usage", lambda: [swap_check(thresholds)]),
        (
            "Disk free space",
            lambda: [
                _health_from(r, r.name.replace("Disk", "Free space on", 1))
                for r in disk_usage_checks(
                    thresholds, _system_mountpoints() if quick else None, cancel
                )
            ],
        ),
    ]
    if not quick:
        steps.append(("Load average", lambda: [load_check(thresholds)]))
        steps.append(("Temperatures", lambda: [temperature_check(thresholds)]))
    results: list[CheckResult] = []
    for index, (label, step) in enumerate(steps):
        _check_cancel(cancel)
        progress(index, len(steps), f"Checking {label.lower()}")
        results.extend(step())
    progress(len(steps), len(steps), "Health check complete")
    return results


def overall_status(results: Sequence[CheckResult]) -> str:
    statuses = {r.status for r in results}
    if FAIL in statuses:
        return FAIL
    if WARN in statuses:
        return WARN
    return PASS


def summarize(results: Sequence[CheckResult]) -> str:
    counts = {s: sum(1 for r in results if r.status == s) for s in (PASS, WARN, FAIL)}
    return (
        f"Overall: {overall_status(results).upper()} "
        f"({counts[PASS]} pass, {counts[WARN]} warn, {counts[FAIL]} fail)"
    )


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------


def build_report(
    sections: dict[str, list[CheckResult]],
    info: dict[str, dict[str, str]] | None = None,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> dict[str, Any]:
    return {
        "tool": "system-diagnostics",
        "generated": local_now().strftime("%Y-%m-%d %H:%M:%S"),
        "system_info": info if info is not None else system_info(),
        "thresholds": asdict(thresholds),
        "results": {name: [r.to_dict() for r in items] for name, items in sections.items()},
    }


def report_to_text(report: dict[str, Any]) -> str:
    lines = ["coreinator System Diagnostics Report", f"Generated: {report['generated']}", ""]
    for group, values in report["system_info"].items():
        lines.append(f"== {group} ==")
        lines.extend(f"  {k}: {v}" for k, v in values.items())
        lines.append("")
    lines.append("== Thresholds ==")
    lines.extend(f"  {line}" for line in Thresholds(**report["thresholds"]).describe())
    lines.append("")
    if not report["results"]:
        lines.append("No checks have been run in this session.")
    for section, items in report["results"].items():
        lines.append(f"== {section} ==")
        for item in items:
            lines.append(CheckResult(**item).to_text())
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_report(path: str | os.PathLike[str], report: dict[str, Any]) -> Path:
    """Write *report* as JSON (``.json``) or plain text (anything else), atomically."""

    target = Path(path)
    if target.suffix.lower() == ".json":
        payload = json.dumps(report, indent=2, default=str)
    else:
        payload = report_to_text(report)
    fd, tmp_name = tempfile.mkstemp(prefix=".diag-report-", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(tmp_name, target)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return target


__all__ = [
    "DEFAULT_THRESHOLDS",
    "FAIL",
    "INFO",
    "MAX_THROUGHPUT_MB",
    "PASS",
    "UNAVAILABLE",
    "WARN",
    "CheckResult",
    "Thresholds",
    "build_report",
    "cpu_check",
    "disk_throughput",
    "disk_usage_checks",
    "dns_lookup",
    "gpu_check",
    "load_check",
    "memory_check",
    "network_interfaces",
    "overall_status",
    "parse_nvidia_smi",
    "report_to_text",
    "run_health_checks",
    "summarize",
    "swap_check",
    "system_info",
    "tcp_latency",
    "temperature_check",
    "write_report",
]
