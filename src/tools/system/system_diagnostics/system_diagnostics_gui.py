#!/usr/bin/env python3
"""
System Diagnostics GUI for coreinator

Bounded, read-only diagnostics built on ``psutil`` and the standard library
(see :mod:`.checks` for the measurements themselves):

- System information (OS, Python, CPU count, memory, boot time)
- Periodic CPU / memory sampling while the window is open
- Hardware checks: CPU, memory, disk usage plus a capped scratch-file
  throughput test, GPU via ``nvidia-smi`` when installed
- Network checks: interface list, DNS lookup and TCP connect latency to a host
  the user types in (nothing is contacted on its own)
- Health checks with explicit pass / warn / fail thresholds
- Report export as JSON or plain text

Long-running checks run on the shared thread pool through
:class:`src.gui.background_task.BackgroundTask`, with progress and cancel.
"""
from __future__ import annotations

import logging
import sys
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.core.clock import local_now
from src.gui.scroll_layout import make_central_widget_scrollable
from src.rfu import font_tokens
from src.rfu.localization import bind_literal as _ui_bind
from src.rfu.localization import localized_widget as _ui_widget

from . import checks
from .checks import CheckResult

# String constant to avoid duplication (SonarQube S1192)
SYSTEM_DIAGNOSTICS_TEXT = "System Diagnostics"

try:
    from PyQt5.QtCore import QObject, QTimer, pyqtSignal
    from PyQt5.QtWidgets import (
        QApplication,
        QFileDialog,
        QFormLayout,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QLineEdit,
        QMainWindow,
        QMessageBox,
        QPushButton,
        QSpinBox,
        QTableWidget,
        QTableWidgetItem,
        QTabWidget,
        QTextEdit,
        QTreeWidget,
        QTreeWidgetItem,
        QVBoxLayout,
        QWidget,
    )

    from src.gui.background_task import BackgroundTask
    from src.gui.themes import token
except ImportError:
    print("PyQt5 not available. Please install PyQt5.")
    sys.exit(1)

try:
    import psutil
except ImportError:  # pragma: no cover - psutil is a declared dependency
    psutil = None


# ---------------------------------------------------------------------------
# GRD-1a: Guardian registration (graceful no-op when guardian absent)
# ---------------------------------------------------------------------------
try:
    from src.core.guardian import register_gui_component
except ImportError:

    def register_gui_component(*a, **kw):
        pass


# ---------------------------------------------------------------------------
# TEL: Telemetry helpers (graceful no-op when telemetry absent)
# ---------------------------------------------------------------------------
try:
    from src.gui.telemetry import emit_telemetry

    def _emit_telemetry(event_type, **kw):
        emit_telemetry(event_type, **kw)

except ImportError:

    def _emit_telemetry(*a, **kw):
        pass


# ---------------------------------------------------------------------------
# STR: Centralised string constants with fallback (P1-C15 / STR-1)
# ---------------------------------------------------------------------------
try:
    from src.rfu.ui_strings import SystemDiagnostics as _SysDiagStrings
except ImportError:

    class _SysDiagStrings:  # type: ignore[no-redef]
        TITLE = "System Diagnostics"
        WINDOW_TITLE = "System Diagnostics — coreinator"
        LOADING = "Loading System Diagnostics…"
        ERR_INIT_FAILED = (
            "Could not start System Diagnostics. "
            "Please try again or restart the application."
        )
        ERR_SCAN_FAILED = "Could not run diagnostics. Please try again."


# ---------------------------------------------------------------------------
# CP: Component Placement — PrimaryButton / SecondaryButton / Modal
# ---------------------------------------------------------------------------
try:
    from src.gui.components.buttons import PrimaryButton, SecondaryButton

    _CP_AVAILABLE = True
except ImportError:
    PrimaryButton = QPushButton  # type: ignore[misc,assignment]
    SecondaryButton = QPushButton  # type: ignore[misc,assignment]
    _CP_AVAILABLE = False

try:
    from src.gui.components.modal import Modal
except ImportError:
    Modal = None  # type: ignore[assignment,misc]


HISTORY_LIMIT = 120  # samples kept by the performance monitor (2 min at 1 s)
STATUS_TIMEOUT_MS = 15000

Sample = tuple[str, float, float]


def _default_sampler() -> tuple[float, float]:
    """Return (cpu %, memory %) without blocking (cpu % is since last call)."""

    if psutil is None:
        raise RuntimeError("psutil is not installed")
    return float(psutil.cpu_percent(interval=None)), float(psutil.virtual_memory().percent)


class _ProgressRelay(QObject):
    """Carries progress from worker threads to the GUI thread (queued)."""

    progress = pyqtSignal(int, int, str)


class SystemDiagnosticsGUI(QMainWindow):
    """Main window for System Diagnostics operations."""

    def __init__(self, hub_instance=None):
        super().__init__()
        self._hub = hub_instance
        try:
            from src.rfu.log_manager import get_log_manager

            self._logger = get_log_manager().get_logger("SystemDiagnosticsGUI")
        except Exception:
            logging.getLogger("SystemDiagnosticsGUI").debug(
                "Log manager unavailable", exc_info=True
            )
            self._logger = logging.getLogger("SystemDiagnosticsGUI")
        self.setWindowTitle(_SysDiagStrings.WINDOW_TITLE)
        self.setGeometry(200, 200, 1000, 760)

        self.thresholds = checks.DEFAULT_THRESHOLDS
        self.sampler: Callable[[], tuple[float, float]] = _default_sampler
        self.performance_history: deque[Sample] = deque(maxlen=HISTORY_LIMIT)
        # Latest result per check, grouped by section, for the exported report.
        self.results: dict[str, dict[str, CheckResult]] = {}
        self._buttons: list[QPushButton] = []
        self._relay = _ProgressRelay(self)

        # Create central widget and main layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        self.main_layout = QVBoxLayout(central_widget)

        self.performance_timer = QTimer(self)
        self.performance_timer.setInterval(1000)
        self.performance_timer.timeout.connect(self._on_timer)

        self.init_ui()
        self.task = BackgroundTask(self, "system_diagnostics", self.main_layout, self._buttons)
        self._relay.progress.connect(self._on_progress)
        self._setup_menu_callbacks()
        register_gui_component(
            self, tool_id="system_diagnostics", recovery_callback=self.degraded_fallback
        )
        _emit_telemetry("ui_view_load", tool_id="system_diagnostics")
        make_central_widget_scrollable(self)

    # ------------------------------------------------------------------
    # Guardian / hub hooks
    # ------------------------------------------------------------------

    def health_check(self) -> bool:
        """Return True if core UI is functional (GRD-3a)."""
        return getattr(self, "main_layout", None) is not None

    def degraded_fallback(self) -> None:
        """Enter degraded / read-only state (GRD-3b)."""
        self.stop_performance_monitoring()
        self._logger.warning("SystemDiagnosticsGUI entering degraded mode")
        _emit_telemetry(
            "ui_error_event", tool_id="system_diagnostics", error_type="degraded"
        )

    def _setup_menu_callbacks(self):
        """Setup tool-specific menu callbacks."""
        # Basic implementation without full menu manager

    def show_preferences(self):
        """Show the (read-only) health thresholds used by this tool."""
        _msg = "Health check thresholds:\n\n" + "\n".join(
            f"• {line}" for line in self.thresholds.describe()
        )
        if Modal:
            Modal("System Diagnostics Thresholds", _msg, ["OK"], self).exec_()
        else:
            QMessageBox.information(self, "System Diagnostics Thresholds", _msg)

    def refresh_view(self):
        """Refresh the system information tree."""
        self.gather_system_info()
        self._status("System information refreshed.")

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _button(self, factory, key_or_text: str, slot, *, literal: bool = False):
        if literal:
            button = factory(key_or_text)
            button.setAccessibleName(key_or_text)
        else:
            button = _ui_widget(factory, key_or_text, "setText")
        button.clicked.connect(slot)
        self._buttons.append(button)
        return button

    def init_ui(self):
        """Initialize the user interface."""
        header_label = _ui_widget(QLabel, 'Legacy.sdefa71bb7589d1cf', 'setText')
        header_label.setStyleSheet(
            f"""
            QLabel {{

                font-weight: bold;
                color: {token('text_primary')};
                padding: 10px;
                background-color: {token('background')};
                border-radius: 5px;
                margin-bottom: 10px;
            }}
        """
        )
        font_tokens.bind(header_label, "font.toolHeader")
        self.main_layout.addWidget(header_label)

        self.tab_widget = QTabWidget()
        _ui_bind(self.tab_widget, 'setAccessibleName', 'Legacy.s62b1100c4e39910d')
        self.main_layout.addWidget(self.tab_widget)

        self.tab_widget.addTab(self.create_system_info_tab(), "System Information")
        self.tab_widget.addTab(self.create_performance_tab(), "Performance")
        self.tab_widget.addTab(self.create_hardware_tab(), "Hardware")
        self.tab_widget.addTab(self.create_network_tab(), "Network")
        self.tab_widget.addTab(self.create_health_tab(), "Health Check")

        actions_group = _ui_widget(QGroupBox, 'Legacy.sa121bc954ba36902', 'setTitle')
        actions_layout = QHBoxLayout(actions_group)
        self.full_scan_btn = self._button(
            PrimaryButton, 'Legacy.s4203890dd48a7393', self.run_full_scan
        )
        actions_layout.addWidget(self.full_scan_btn)
        self.quick_check_btn = self._button(
            SecondaryButton, 'Legacy.s58a9c270bda007ef', self.run_quick_check
        )
        actions_layout.addWidget(self.quick_check_btn)
        self.export_btn = self._button(
            SecondaryButton, 'Legacy.s5d55cdba1c779dac', self.export_report
        )
        actions_layout.addWidget(self.export_btn)
        self.main_layout.addWidget(actions_group)

    def create_system_info_tab(self):
        """Create system information tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        info_group = _ui_widget(QGroupBox, 'Legacy.s8ad54ec1c0dcab4f', 'setTitle')
        info_layout = QVBoxLayout(info_group)

        self.system_info_tree = QTreeWidget()
        _ui_bind(self.system_info_tree, 'setAccessibleName', 'Legacy.sfece5d52b0d794e4')
        self.system_info_tree.setHeaderLabels(["Property", "Value"])
        # Property names must be readable: size that column to its contents.
        tree_header = self.system_info_tree.header()
        if tree_header is not None:
            tree_header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        info_layout.addWidget(self.system_info_tree)

        refresh_info_btn = self._button(
            PrimaryButton, 'Legacy.s79178298a6fe31a1', self.gather_system_info
        )
        info_layout.addWidget(refresh_info_btn)

        layout.addWidget(info_group)
        self.gather_system_info()
        return tab

    def create_performance_tab(self):
        """Create the periodic CPU / memory sampler tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        controls_group = _ui_widget(QGroupBox, 'Legacy.s5a1f381561e71df2', 'setTitle')
        controls_layout = QHBoxLayout(controls_group)

        # The sampler is cheap and runs on the GUI thread, so these buttons are
        # deliberately not disabled while a background check runs.
        self.start_monitor_btn = _ui_widget(PrimaryButton, 'Legacy.sa2f859806eb26f9b', 'setText')
        self.start_monitor_btn.clicked.connect(self.start_performance_monitoring)
        controls_layout.addWidget(self.start_monitor_btn)

        self.stop_monitor_btn = _ui_widget(SecondaryButton, 'Legacy.sb9311d8e1555d334', 'setText')
        self.stop_monitor_btn.clicked.connect(self.stop_performance_monitoring)
        self.stop_monitor_btn.setEnabled(False)
        controls_layout.addWidget(self.stop_monitor_btn)

        reset_stats_btn = _ui_widget(SecondaryButton, 'Legacy.sfd77d9a2d916d712', 'setText')
        reset_stats_btn.clicked.connect(self.reset_performance_stats)
        controls_layout.addWidget(reset_stats_btn)

        controls_layout.addStretch()
        layout.addWidget(controls_group)

        performance_group = _ui_widget(QGroupBox, 'Legacy.s0162f734c765ac92', 'setTitle')
        performance_layout = QVBoxLayout(performance_group)

        self.performance_text = QTextEdit()
        _ui_bind(self.performance_text, 'setAccessibleName', 'Legacy.s7b40b884f7030af9')
        self.performance_text.setReadOnly(True)
        self.performance_text.setMaximumHeight(110)
        self.performance_text.setPlainText(
            "Click 'Start Monitoring' to sample CPU and memory use once per second "
            f"while this window is open (the last {HISTORY_LIMIT} samples are kept)."
        )
        performance_layout.addWidget(self.performance_text)

        self.performance_table = QTableWidget(0, 3)
        self.performance_table.setHorizontalHeaderLabels(["Time", "CPU %", "Memory %"])
        self.performance_table.setAccessibleName("Performance sample history")
        self.performance_table.setEditTriggers(QTableWidget.NoEditTriggers)
        header = self.performance_table.horizontalHeader()
        if header is not None:
            header.setSectionResizeMode(QHeaderView.Stretch)
        performance_layout.addWidget(self.performance_table)

        layout.addWidget(performance_group)
        return tab

    def create_hardware_tab(self):
        """Create hardware diagnostics tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        tests_group = _ui_widget(QGroupBox, 'Legacy.sa7821d5987aaa9ca', 'setTitle')
        tests_layout = QVBoxLayout(tests_group)

        # 2x2 grid: four test buttons do not fit one row at 800px.
        button_layout = QGridLayout()
        button_layout.addWidget(
            self._button(PrimaryButton, 'Legacy.s334d84ebf7155e84', self.test_cpu), 0, 0
        )
        button_layout.addWidget(
            self._button(SecondaryButton, 'Legacy.s69c3f95073a2c5a9', self.test_memory), 0, 1
        )
        button_layout.addWidget(
            self._button(SecondaryButton, 'Legacy.s573761478835f1c1', self.test_disk), 1, 0
        )
        button_layout.addWidget(
            self._button(SecondaryButton, 'Legacy.se5ad4cc5d4defdeb', self.test_gpu), 1, 1
        )
        tests_layout.addLayout(button_layout)

        size_row = QHBoxLayout()
        size_label = QLabel("Disk throughput test size (MB):")
        size_row.addWidget(size_label)
        self.disk_test_size = QSpinBox()
        self.disk_test_size.setRange(1, checks.MAX_THROUGHPUT_MB)
        self.disk_test_size.setValue(checks.DEFAULT_THROUGHPUT_MB)
        self.disk_test_size.setAccessibleName("Disk throughput test size in megabytes")
        size_label.setBuddy(self.disk_test_size)
        size_row.addWidget(self.disk_test_size)
        size_row.addStretch()
        tests_layout.addLayout(size_row)
        size_note = QLabel("Written to a temporary folder and deleted afterwards.")
        size_note.setWordWrap(True)
        tests_layout.addWidget(size_note)

        self.hardware_results = QTextEdit()
        _ui_bind(self.hardware_results, 'setAccessibleName', 'Legacy.s9b931088b3a58cb2')
        self.hardware_results.setReadOnly(True)
        self.hardware_results.setPlainText(
            "Hardware diagnostic results will appear here.\n"
            "Select a test to run hardware diagnostics."
        )
        tests_layout.addWidget(self.hardware_results)

        layout.addWidget(tests_group)
        return tab

    def create_network_tab(self):
        """Create network diagnostics tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        network_group = _ui_widget(QGroupBox, 'Legacy.s165530ea78f2eccf', 'setTitle')
        network_layout = QVBoxLayout(network_group)

        form = QFormLayout()
        self.network_host = QLineEdit("localhost")
        self.network_host.setAccessibleName("Host to test")
        form.addRow("Host:", self.network_host)
        self.network_port = QSpinBox()
        self.network_port.setRange(1, 65535)
        self.network_port.setValue(443)
        self.network_port.setAccessibleName("TCP port to test")
        form.addRow("TCP port:", self.network_port)
        network_layout.addLayout(form)
        network_note = QLabel(
            "Only the host you enter is contacted: a DNS lookup, and TCP connections "
            "that are opened and closed without sending data."
        )
        network_note.setWordWrap(True)
        network_layout.addWidget(network_note)

        button_layout = QHBoxLayout()
        button_layout.addWidget(
            self._button(
                PrimaryButton, "Network Interfaces", self.show_network_interfaces, literal=True
            )
        )
        button_layout.addWidget(
            self._button(SecondaryButton, 'Legacy.sc98cd1b0370a5f66', self.test_dns)
        )
        button_layout.addWidget(
            self._button(SecondaryButton, 'Legacy.s9d684a1b45034276', self.test_latency)
        )
        network_layout.addLayout(button_layout)

        self.network_results = QTextEdit()
        _ui_bind(self.network_results, 'setAccessibleName', 'Legacy.s1afc844f99a06606')
        self.network_results.setReadOnly(True)
        self.network_results.setPlainText(
            "Network diagnostic results will appear here.\n"
            "Select a test to run network diagnostics."
        )
        network_layout.addWidget(self.network_results)

        layout.addWidget(network_group)
        return tab

    def create_health_tab(self):
        """Create system health check tab."""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        health_group = _ui_widget(QGroupBox, 'Legacy.s969244d51bf6161a', 'setTitle')
        health_layout = QVBoxLayout(health_group)

        button_layout = QHBoxLayout()
        button_layout.addWidget(
            self._button(PrimaryButton, 'Legacy.s162c0163e83534ec', self.run_full_health_check)
        )
        button_layout.addWidget(
            self._button(SecondaryButton, 'Legacy.s58a9c270bda007ef', self.run_quick_health_check)
        )
        health_layout.addLayout(button_layout)

        self.health_results = QTextEdit()
        _ui_bind(self.health_results, 'setAccessibleName', 'Legacy.s3a6770c3697a8d25')
        self.health_results.setReadOnly(True)
        self.health_results.setPlainText(
            "Health checks rate measured values against these thresholds:\n"
            + "\n".join(f"  • {line}" for line in self.thresholds.describe())
        )
        health_layout.addWidget(self.health_results)

        layout.addWidget(health_group)
        return tab

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _status(self, message: str) -> None:
        bar = self.statusBar()
        if bar is not None:
            bar.showMessage(message, STATUS_TIMEOUT_MS)

    def _on_progress(self, done: int, total: int, message: str) -> None:
        self.task.loading.set_progress(done, max(total, 1))
        self.task.loading.set_message(message)

    def _progress(self, done: int, total: int, message: str) -> None:
        """Thread-safe progress callback for worker functions."""
        self._relay.progress.emit(done, total, message)

    def _record(self, section: str, results: list[CheckResult]) -> None:
        bucket = self.results.setdefault(section, {})
        for result in results:
            bucket[result.name] = result

    def _show_results(
        self, widget: QTextEdit, title: str, section: str, results: list[CheckResult]
    ) -> None:
        self._record(section, results)
        stamp = local_now().strftime("%H:%M:%S")
        widget.append(f"\n=== {title} ({stamp}) ===")
        for result in results:
            widget.append(result.to_text())
        if len(results) == 1:
            self._status(f"{title}: {results[0].summary}")
        else:
            self._status(f"{title}: {checks.summarize(results)}")

    def _run_background(self, name: str, work, completed) -> bool:
        started = self.task.start(name, work, completed)
        if started:
            self.task.loading.set_message(f"Running {name}…")
            self._status(f"Running {name}…")
        else:
            self._status("Another diagnostic is still running. Wait or cancel it first.")
        return bool(started)

    def is_busy(self) -> bool:
        return self.task.job is not None

    def cancel_running(self) -> None:
        self.task.request_cancel()

    # ------------------------------------------------------------------
    # System information
    # ------------------------------------------------------------------

    def gather_system_info(self):
        """Gather and display system information."""
        self.system_info_tree.clear()
        for group, values in checks.system_info().items():
            item = QTreeWidgetItem([group, ""])
            for key, value in values.items():
                item.addChild(QTreeWidgetItem([key, value]))
            self.system_info_tree.addTopLevelItem(item)
        self.system_info_tree.expandAll()

    # ------------------------------------------------------------------
    # Performance sampler
    # ------------------------------------------------------------------

    def start_performance_monitoring(self):
        """Start sampling CPU and memory once per interval."""
        if self.performance_timer.isActive():
            return
        try:
            self.sampler()  # prime psutil's CPU counter; first value is meaningless
        except Exception:
            self._logger.exception("Performance sampler failed to start")
            self.performance_text.setPlainText("Performance sampling is unavailable here.")
            return
        self.performance_timer.start()
        self.start_monitor_btn.setEnabled(False)
        self.stop_monitor_btn.setEnabled(True)
        self._status("Performance monitoring started.")
        self._update_performance_summary()

    def stop_performance_monitoring(self):
        """Stop sampling (history is kept until reset)."""
        was_active = self.performance_timer.isActive()
        self.performance_timer.stop()
        self.start_monitor_btn.setEnabled(True)
        self.stop_monitor_btn.setEnabled(False)
        if was_active:
            self._status("Performance monitoring stopped.")
            self._update_performance_summary()

    def reset_performance_stats(self):
        """Clear the sample history."""
        self.performance_history.clear()
        self.performance_table.setRowCount(0)
        self._update_performance_summary()
        self._status("Performance statistics reset.")

    def _on_timer(self) -> None:
        self.sample_performance()

    def sample_performance(self) -> Sample | None:
        """Take one sample and show it (called by the timer)."""
        try:
            cpu, memory = self.sampler()
        except Exception:
            self._logger.exception("Performance sample failed")
            self.stop_performance_monitoring()
            self.performance_text.append("Sampling stopped: could not read CPU/memory use.")
            return None
        sample: Sample = (local_now().strftime("%H:%M:%S"), cpu, memory)
        self.performance_history.append(sample)
        self.performance_table.insertRow(0)
        for column, value in enumerate((sample[0], f"{cpu:.1f}", f"{memory:.1f}")):
            self.performance_table.setItem(0, column, QTableWidgetItem(value))
        while self.performance_table.rowCount() > HISTORY_LIMIT:
            self.performance_table.removeRow(self.performance_table.rowCount() - 1)
        self._update_performance_summary()
        return sample

    def performance_stats(self) -> dict[str, dict[str, float]]:
        stats: dict[str, dict[str, float]] = {}
        if not self.performance_history:
            return stats
        for label in ("cpu", "memory"):
            values = [s[1] if label == "cpu" else s[2] for s in self.performance_history]
            stats[label] = {
                "current": values[-1],
                "min": min(values),
                "avg": sum(values) / len(values),
                "max": max(values),
            }
        return stats

    def _update_performance_summary(self) -> None:
        state = "running" if self.performance_timer.isActive() else "stopped"
        stats = self.performance_stats()
        lines = [f"Monitoring {state}. Samples kept: {len(self.performance_history)}"]
        for label in ("cpu", "memory"):
            if label in stats:
                s = stats[label]
                lines.append(
                    f"{label.upper() if label == 'cpu' else 'Memory'}: now {s['current']:.1f}% "
                    f"(min {s['min']:.1f}%, avg {s['avg']:.1f}%, max {s['max']:.1f}%)"
                )
        self.performance_text.setPlainText("\n".join(lines))

    # ------------------------------------------------------------------
    # Hardware checks
    # ------------------------------------------------------------------

    def test_cpu(self):
        """Sample CPU utilisation (0.5 s) in the background."""
        cancel = self.task.cancel

        def work():
            return [checks.cpu_check(0.5, self.thresholds, cancel)]

        return self._run_background(
            "CPU test",
            work,
            lambda r: self._show_results(self.hardware_results, "CPU Test", "Hardware", r),
        )

    def test_memory(self):
        """Report memory and swap use (instant)."""
        results = [checks.memory_check(self.thresholds)]
        self._show_results(self.hardware_results, "Memory Test", "Hardware", results)
        self._status(results[0].summary)
        return True

    def test_disk(self):
        """Disk usage per partition plus a capped scratch-file throughput test."""
        cancel = self.task.cancel
        size = int(self.disk_test_size.value())

        def work():
            results = checks.disk_usage_checks(self.thresholds, cancel=cancel)
            results.append(
                checks.disk_throughput(size, cancel=cancel, progress=self._progress)
            )
            return results

        return self._run_background(
            "disk test",
            work,
            lambda r: self._show_results(self.hardware_results, "Disk Test", "Hardware", r),
        )

    def test_gpu(self):
        """Query nvidia-smi when present; otherwise report unavailable."""
        return self._run_background(
            "GPU test",
            lambda: [checks.gpu_check()],
            lambda r: self._show_results(self.hardware_results, "GPU Test", "Hardware", r),
        )

    # ------------------------------------------------------------------
    # Network checks
    # ------------------------------------------------------------------

    def show_network_interfaces(self):
        results = [checks.network_interfaces()]
        self._show_results(self.network_results, "Network Interfaces", "Network", results)
        self._status(results[0].summary)
        return True

    def test_dns(self):
        """Resolve the host typed in the Host field."""
        host = self.network_host.text().strip()
        if not host:
            self._status("Enter a host name to look up.")
            return False
        return self._run_background(
            "DNS test",
            lambda: [checks.dns_lookup(host)],
            lambda r: self._show_results(self.network_results, "DNS Test", "Network", r),
        )

    def test_latency(self):
        """Time TCP connects to Host:Port (5 attempts, 2 s timeout each)."""
        host = self.network_host.text().strip()
        if not host:
            self._status("Enter a host to connect to.")
            return False
        port = int(self.network_port.value())
        cancel = self.task.cancel
        return self._run_background(
            "latency test",
            lambda: [
                checks.tcp_latency(
                    host, port, attempts=5, timeout=2.0, cancel=cancel, progress=self._progress
                )
            ],
            lambda r: self._show_results(self.network_results, "Latency Test", "Network", r),
        )

    # ------------------------------------------------------------------
    # Health checks
    # ------------------------------------------------------------------

    def _health(self, quick: bool, title: str):
        cancel = self.task.cancel

        def completed(results):
            self._show_results(self.health_results, title, "Health", results)
            summary = checks.summarize(results)
            self.health_results.append(summary)
            self._status(f"{title}: {summary}")

        return self._run_background(
            title.lower(),
            lambda: checks.run_health_checks(quick, self.thresholds, cancel, self._progress),
            completed,
        )

    def run_full_health_check(self):
        """CPU (1 s sample), memory, swap, every partition, load, temperatures."""
        return self._health(False, "Full Health Check")

    def run_quick_health_check(self):
        """CPU (0.3 s sample), memory, swap and the system/home/temp volumes."""
        return self._health(True, "Quick Health Check")

    def run_quick_check(self):
        """Quick Check action: runs the real quick health checks."""
        self.tab_widget.setCurrentIndex(4)
        return self.run_quick_health_check()

    def run_full_scan(self):
        """Everything except the disk write test: hardware, interfaces, full health."""
        cancel = self.task.cancel
        thresholds = self.thresholds

        def work():
            hardware: list[CheckResult] = [checks.cpu_check(0.5, thresholds, cancel)]
            self._progress(1, 5, "Checking memory")
            hardware.append(checks.memory_check(thresholds))
            self._progress(2, 5, "Checking disks")
            hardware.extend(checks.disk_usage_checks(thresholds, cancel=cancel))
            self._progress(3, 5, "Checking GPU")
            hardware.append(checks.gpu_check())
            network = [checks.network_interfaces()]
            self._progress(4, 5, "Running health checks")
            health = checks.run_health_checks(False, thresholds, cancel)
            self._progress(5, 5, "Done")
            return hardware, network, health

        def completed(value):
            hardware, network, health = value
            self.gather_system_info()
            self._show_results(self.hardware_results, "Full System Scan", "Hardware", hardware)
            self._show_results(self.network_results, "Full System Scan", "Network", network)
            self._show_results(self.health_results, "Full System Scan", "Health", health)
            summary = checks.summarize(health)
            self.health_results.append(summary)
            self._status(f"Full system scan complete. {summary}")

        return self._run_background("full system scan", work, completed)

    # ------------------------------------------------------------------
    # Report export
    # ------------------------------------------------------------------

    def build_report(self) -> dict[str, Any]:
        sections = {name: list(items.values()) for name, items in self.results.items()}
        report = checks.build_report(sections, thresholds=self.thresholds)
        if self.performance_history:
            report["performance"] = {
                "samples": [
                    {"time": t, "cpu_percent": c, "memory_percent": m}
                    for t, c, m in self.performance_history
                ],
                "stats": self.performance_stats(),
            }
        return report

    def export_report(self):
        """Save the results gathered in this session as JSON or text."""
        default = str(
            Path.home() / f"system-diagnostics-{local_now().strftime('%Y%m%d-%H%M%S')}.json"
        )
        path, selected = QFileDialog.getSaveFileName(
            self,
            "Export Diagnostic Report",
            default,
            "JSON report (*.json);;Text report (*.txt)",
        )
        if not path:
            self._status("Export cancelled.")
            return None
        target = Path(path)
        if target.suffix.lower() not in (".json", ".txt"):
            target = target.with_name(
                target.name + (".txt" if selected and "*.txt" in selected else ".json")
            )
        try:
            written = checks.write_report(target, self.build_report())
        except OSError as exc:
            self._logger.warning("Report export failed: %s", exc, exc_info=True)
            self._status(f"Could not save the report: {exc}")
            from src.core.runtime_env import interactive_dialogs_allowed

            if interactive_dialogs_allowed():
                QMessageBox.warning(self, "Export Report", f"Could not save the report:\n{exc}")
            return None
        if not self.results:
            self._status(f"Report saved to {written} (system information only; no checks run yet).")
        else:
            self._status(f"Report saved to {written}")
        return written

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def closeEvent(self, event):
        self.performance_timer.stop()
        super().closeEvent(event)


def main():
    """Main function for standalone execution."""
    app = QApplication(sys.argv)
    window = SystemDiagnosticsGUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
