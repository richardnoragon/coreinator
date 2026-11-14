"""
Simple System Information Tool for coreinator

A comprehensive system information viewer with hardware and software details.
"""
from src.rfu.localization import localized_widget as _ui_widget, bind_literal as _ui_bind

from src.rfu import font_tokens
import logging
import os
import platform
import sys
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Callable, Optional

import psutil

from src.core.clock import local_now

try:
    from PyQt5.QtCore import Qt, QThread, QTimer, pyqtSignal
    from PyQt5.QtGui import QFont
    from PyQt5.QtWidgets import (
        QApplication,
        QFileDialog,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QLabel,
        QMainWindow,
        QMessageBox,
        QProgressBar,
        QPushButton,
        QStatusBar,
        QTabWidget,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )

    from src.gui.themes import ThemeManager, Typography, token
except ImportError:
    print("PyQt5 not available. Please install PyQt5.")
    sys.exit(1)


class SystemInfoWorker(QThread):
    """Worker thread for collecting system information."""

    info_ready = pyqtSignal(dict)

    def run(self):
        """Collect comprehensive system information."""
        info: dict[str, Any] = {}

        try:
            # Basic system information
            info["system"] = {
                "OS": platform.system(),
                "OS Version": platform.version(),
                "OS Release": platform.release(),
                "Architecture": platform.architecture()[0],
                "Machine": platform.machine(),
                "Processor": platform.processor(),
                "Hostname": platform.node(),
                "Python Version": platform.python_version(),
                "Boot Time": datetime.fromtimestamp(psutil.boot_time()).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                "Uptime": str(
                    timedelta(
                        seconds=int(
                            (
                                datetime.now()
                                - datetime.fromtimestamp(psutil.boot_time())
                            ).total_seconds()
                        )
                    )
                ),
            }

            # CPU information
            cpu_freq = psutil.cpu_freq()
            info["cpu"] = {
                "Physical Cores": psutil.cpu_count(logical=False),
                "Logical Cores": psutil.cpu_count(logical=True),
                "Max Frequency": (f"{cpu_freq.max:.2f} MHz" if cpu_freq else "N/A"),
                "Current Frequency": (
                    f"{cpu_freq.current:.2f} MHz" if cpu_freq else "N/A"
                ),
                "CPU Usage": f"{psutil.cpu_percent(interval=1):.1f}%",
            }

            # Memory information
            memory = psutil.virtual_memory()
            swap = psutil.swap_memory()
            info["memory"] = {
                "Total RAM": f"{memory.total / (1024**3):.2f} GB",
                "Available RAM": f"{memory.available / (1024**3):.2f} GB",
                "Used RAM": f"{memory.used / (1024**3):.2f} GB",
                "RAM Usage": f"{memory.percent:.1f}%",
                "Total Swap": f"{swap.total / (1024**3):.2f} GB",
                "Used Swap": f"{swap.used / (1024**3):.2f} GB",
                "Swap Usage": f"{swap.percent:.1f}%",
            }

            # Disk information
            disk_info = {}
            disk_partitions = psutil.disk_partitions()
            for partition in disk_partitions:
                try:
                    usage = psutil.disk_usage(partition.mountpoint)
                    disk_info[f"{partition.device}"] = {
                        "Mountpoint": partition.mountpoint,
                        "File System": partition.fstype,
                        "Total": f"{usage.total / (1024**3):.2f} GB",
                        "Used": f"{usage.used / (1024**3):.2f} GB",
                        "Free": f"{usage.free / (1024**3):.2f} GB",
                        "Usage": f"{(usage.used / usage.total) * 100:.1f}%",
                    }
                except PermissionError:
                    disk_info[f"{partition.device}"] = {"Error": "Permission denied"}
            info["disks"] = disk_info

            # Network information
            network_info = {}
            network_interfaces = psutil.net_if_addrs()
            for interface, addresses in network_interfaces.items():
                addr_info = []
                for addr in addresses:
                    if addr.family == 2:  # IPv4
                        addr_info.append(f"IPv4: {addr.address}")
                    elif addr.family == 23:  # IPv6 on Windows
                        addr_info.append(f"IPv6: {addr.address}")
                    elif addr.family == 17:  # MAC address
                        addr_info.append(f"MAC: {addr.address}")
                network_info[interface] = addr_info
            info["network"] = network_info

            # Process information
            processes = []
            for proc in psutil.process_iter(
                ["pid", "name", "cpu_percent", "memory_percent"]
            ):
                try:
                    proc_info = proc.info
                    if proc_info["cpu_percent"] > 0 or proc_info["memory_percent"] > 0:
                        processes.append(proc_info)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass

            # Sort by CPU usage and get top 10
            processes.sort(key=lambda x: x["cpu_percent"], reverse=True)
            info["processes"] = processes[:10]

        except (
            Exception
        ) as e:  # ERR: non-fatal — surfaced via info_ready signal error key
            info["error"] = str(e)

        self.info_ready.emit(info)


# ---------------------------------------------------------------------------
# GRD-1a: Guardian registration (graceful no-op when guardian absent)
# ---------------------------------------------------------------------------
if TYPE_CHECKING:
    from src.core.guardian import register_gui_component
else:
    try:
        from src.core.guardian import register_gui_component
    except ImportError:

        def register_gui_component(*a, **kw):
            pass  # noqa: E731


# ---------------------------------------------------------------------------
# TEL: Telemetry helpers (graceful no-op when telemetry absent)
# ---------------------------------------------------------------------------
_telemetry_emit: Optional[Callable[..., Any]] = None
try:
    from src.gui.telemetry import emit_telemetry

    _telemetry_emit = emit_telemetry
except ImportError:
    pass


def _emit_telemetry(event_type: str, **kw: Any) -> None:
    if _telemetry_emit is not None:
        _telemetry_emit(event_type, **kw)


# ---------------------------------------------------------------------------
# STR: Centralised string constants with fallback (P1-C15 / STR-1)
# ---------------------------------------------------------------------------
try:
    from src.rfu.ui_strings import SystemInfo as _SysInfoStrings
except ImportError:

    class _SysInfoStrings:  # type: ignore[no-redef]
        TITLE = "System Information"
        WINDOW_TITLE = "System Information — coreinator"
        LOADING = "Loading System Information…"
        MODAL_ERROR_TITLE = "System Information"
        ERR_INIT_FAILED = (
            "Could not start System Information. "
            "Please try again or restart the application."
        )
        ERR_GATHER_FAILED = "Could not gather system information. Please try again."
        ERR_EXPORT_FAILED = "Could not export system information. Check that you have write permission to the destination."


# ---------------------------------------------------------------------------
# ERR: Modal import (graceful no-op when modal absent)
# ---------------------------------------------------------------------------
if TYPE_CHECKING:
    from src.gui.components.buttons import PrimaryButton, SecondaryButton
    from src.gui.components.loading_indicator import LoadingIndicator
    from src.gui.components.modal import Modal
    from src.gui.components.toast import ToastNotification

    _CP_AVAILABLE = True
else:
    try:
        from src.gui.components.buttons import PrimaryButton, SecondaryButton
        from src.gui.components.loading_indicator import LoadingIndicator
        from src.gui.components.modal import Modal
        from src.gui.components.toast import ToastNotification

        _CP_AVAILABLE = True
    except ImportError:
        Modal = None
        PrimaryButton = QPushButton
        SecondaryButton = QPushButton
        LoadingIndicator = None
        ToastNotification = None
        _CP_AVAILABLE = False


class SimpleSystemInfoGUI(QMainWindow):
    """Simple System Information GUI."""

    def __init__(self, hub_instance=None):
        super().__init__()
        self._hub = hub_instance
        try:
            from src.rfu.log_manager import get_log_manager

            self._logger = get_log_manager().get_logger("SimpleSystemInfoGUI")
        except Exception:
            self._logger = logging.getLogger("SimpleSystemInfoGUI")
        self.setWindowTitle(_SysInfoStrings.WINDOW_TITLE)
        self.setMinimumSize(900, 700)
        self.resize(1000, 800)

        # Apply basic styling
        self.setStyleSheet(
            f"""
            QMainWindow {{
                background-color: {token('surface')};

            }}
            QGroupBox {{
                font-weight: bold;
                border: 2px solid {token('border')};
                border-radius: 5px;
                margin-top: 1ex;
                padding-top: 10px;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }}
            QPushButton {{
                background-color: {token('accent')};
                color: white;
                border: none;
                padding: 8px 16px;

                border-radius: 4px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {token('button_primary_hover')};
            }}
            QPushButton:pressed {{
                background-color: {token('button_primary_pressed')};
            }}
            QTextEdit {{
                border: 1px solid {token('border')};
                border-radius: 4px;
                padding: 8px;


                background-color: white;
            }}
            QTabWidget::pane {{
                border: 1px solid {token('border')};
                border-radius: 4px;
            }}
            QTabBar::tab {{
                background-color: {token('background')};
                padding: 8px 16px;
                margin-right: 2px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
            }}
            QTabBar::tab:selected {{
                background-color: {token('accent')};
                color: white;
            }}
        """
        )
        font_tokens.bind(self, "font.body")

        self.worker = None
        self._setup_ui()
        self._load_system_info()

        # Setup auto-refresh timer
        self.timer = QTimer()
        self.timer.timeout.connect(self._load_system_info)
        register_gui_component(
            self, tool_id="system_info", recovery_callback=self._guardian_recovery
        )
        _emit_telemetry("ui_view_load", tool_id="system_info")
        ThemeManager.add_theme_changed_callback(self._on_theme_changed)

    def _on_theme_changed(self, variant: str) -> None:
        """Re-apply token-based stylesheets when the active theme variant changes."""
        pass  # stylesheets applied at init; live re-apply pending TH-4c/4d

    def closeEvent(self, event):
        """Stop refreshing and let a running collection finish before closing.

        The worker samples CPU usage for about a second; destroying the window
        (and with it the unparented QThread) while it still runs aborts the
        process, so it is disconnected and joined here.
        """
        self.timer.stop()
        worker = self.worker
        if worker is not None and worker.isRunning():
            for signal in (worker.info_ready, worker.finished):
                try:
                    signal.disconnect()
                except TypeError:  # nothing connected any more
                    pass
            worker.wait(5000)
        super().closeEvent(event)

    def health_check(self) -> bool:
        """Return True if core UI is functional (GRD-3a)."""
        try:
            return self.centralWidget() is not None
        except Exception:
            return False

    def _guardian_recovery(self) -> bool:
        """Guardian recovery hook: enter degraded mode (does not report recovery)."""
        self.degraded_fallback()
        return False

    def degraded_fallback(self) -> None:
        """Enter degraded / read-only state (GRD-3b)."""
        try:
            self._logger.warning("SimpleSystemInfoGUI entering degraded mode")
        except Exception:
            pass
        _emit_telemetry("ui_error_event", tool_id="system_info", error_type="degraded")

    def _setup_ui(self):
        """Setup the user interface."""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)

        # Title
        title = _ui_widget(QLabel, 'Legacy.sa01f4b59597042ba', 'setText')
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font_tokens.bind(title, "font.toolHeader")
        layout.addWidget(title)

        # Control buttons
        button_layout = QHBoxLayout()

        self.refresh_btn = _ui_widget(PrimaryButton, 'Legacy.sd58ef9350316750e', 'setText')
        self.refresh_btn.clicked.connect(self._load_system_info)
        button_layout.addWidget(self.refresh_btn)

        self.auto_refresh_btn = _ui_widget(SecondaryButton, 'Legacy.s73c70f8ca1fa1625', 'setText')
        self.auto_refresh_btn.clicked.connect(self._toggle_auto_refresh)
        self.auto_refresh_btn.setCheckable(True)
        button_layout.addWidget(self.auto_refresh_btn)

        self.export_btn = _ui_widget(SecondaryButton, 'Legacy.s1bf0097d6da71a86', 'setText')
        self.export_btn.clicked.connect(self._export_info)
        button_layout.addWidget(self.export_btn)

        button_layout.addStretch()
        layout.addLayout(button_layout)

        # Tab widget for different information categories
        self.tab_widget = QTabWidget()
        _ui_bind(self.tab_widget, 'setAccessibleName', 'Legacy.s61372eed567e609f')
        layout.addWidget(self.tab_widget)

        # System tab
        self.system_text = QTextEdit()
        _ui_bind(self.system_text, 'setAccessibleName', 'Legacy.sb120922cdf69ede3')
        self.system_text.setReadOnly(True)
        self.tab_widget.addTab(self.system_text, "System")

        # Hardware tab
        self.hardware_text = QTextEdit()
        _ui_bind(self.hardware_text, 'setAccessibleName', 'Legacy.s7d55b02e38e5a033')
        self.hardware_text.setReadOnly(True)
        self.tab_widget.addTab(self.hardware_text, "Hardware")

        # Storage tab
        self.storage_text = QTextEdit()
        _ui_bind(self.storage_text, 'setAccessibleName', 'Legacy.s009fbf9dfd1cb1c7')
        self.storage_text.setReadOnly(True)
        self.tab_widget.addTab(self.storage_text, "Storage")

        # Network tab
        self.network_text = QTextEdit()
        _ui_bind(self.network_text, 'setAccessibleName', 'Legacy.s35cd8271a59e0b52')
        self.network_text.setReadOnly(True)
        self.tab_widget.addTab(self.network_text, "Network")

        # Processes tab
        self.processes_text = QTextEdit()
        _ui_bind(self.processes_text, 'setAccessibleName', 'Legacy.s93e0ba7f55d76615')
        self.processes_text.setReadOnly(True)
        self.tab_widget.addTab(self.processes_text, "Top Processes")

        # Status bar
        status_bar = self.statusBar()
        if status_bar is None:
            status_bar = QStatusBar(self)
            self.setStatusBar(status_bar)
        self.status_bar: QStatusBar = status_bar
        self.status_bar.showMessage("Ready")

        # Loading indicator for background info collection (CP-6)
        self._loading: Optional[LoadingIndicator]
        if _CP_AVAILABLE:
            self._loading = LoadingIndicator(
                parent=self, message="Loading system information…"
            )
            layout.addWidget(self._loading)
        else:
            self._loading = None

    def _load_system_info(self):
        """Load system information in background thread."""
        if self.worker and self.worker.isRunning():
            return

        self.refresh_btn.setEnabled(False)
        self.status_bar.showMessage("Loading system information...")
        if self._loading:
            self._loading.start()

        self.worker = SystemInfoWorker()
        self.worker.info_ready.connect(self._display_info)
        self.worker.finished.connect(self._load_finished)
        self.worker.start()

    def _display_info(self, info):
        """Display collected system information."""
        if "error" in info:
            if self._loading:
                self._loading.stop()
            if _CP_AVAILABLE:
                Modal(
                    "Error",
                    f"Failed to collect system info: {info['error']}",
                    ["OK"],
                    parent=self,
                ).exec_()
            else:
                QMessageBox.warning(
                    self,
                    "Error",
                    f"Failed to collect system info: {info['error']}",
                )
            return

        # System information
        if "system" in info:
            system_text = "=== SYSTEM INFORMATION ===\n\n"
            for key, value in info["system"].items():
                system_text += f"{key:20}: {value}\n"
            self.system_text.setPlainText(system_text)

        # Hardware information
        if "cpu" in info and "memory" in info:
            hardware_text = "=== CPU INFORMATION ===\n\n"
            for key, value in info["cpu"].items():
                hardware_text += f"{key:20}: {value}\n"

            hardware_text += "\n\n=== MEMORY INFORMATION ===\n\n"
            for key, value in info["memory"].items():
                hardware_text += f"{key:20}: {value}\n"
            self.hardware_text.setPlainText(hardware_text)

        # Storage information
        if "disks" in info:
            storage_text = "=== DISK INFORMATION ===\n\n"
            for disk, details in info["disks"].items():
                storage_text += f"Drive: {disk}\n"
                for key, value in details.items():
                    storage_text += f"  {key:15}: {value}\n"
                storage_text += "\n"
            self.storage_text.setPlainText(storage_text)

        # Network information
        if "network" in info:
            network_text = "=== NETWORK INTERFACES ===\n\n"
            for interface, addresses in info["network"].items():
                network_text += f"Interface: {interface}\n"
                for addr in addresses:
                    network_text += f"  {addr}\n"
                network_text += "\n"
            self.network_text.setPlainText(network_text)

        # Process information
        if "processes" in info:
            processes_text = "=== TOP PROCESSES (CPU Usage) ===\n\n"
            processes_text += f"{'PID':<8} {'Name':<25} {'CPU%':<8} {'Memory%':<8}\n"
            processes_text += "-" * 55 + "\n"
            for proc in info["processes"]:
                processes_text += f"{proc['pid']:<8} {proc['name'][:24]:<25} {proc['cpu_percent']:<8.1f} {proc['memory_percent']:<8.1f}\n"
            self.processes_text.setPlainText(processes_text)

    def _load_finished(self):
        """Handle load completion."""
        self.refresh_btn.setEnabled(True)
        self.status_bar.showMessage("System information updated")
        if self._loading:
            self._loading.stop()

    def _toggle_auto_refresh(self):
        """Toggle auto-refresh timer."""
        if self.auto_refresh_btn.isChecked():
            self.timer.start(5000)  # 5 seconds
            self.auto_refresh_btn.setText("⏹️ Stop Auto Refresh")
            self.status_bar.showMessage("Auto-refresh enabled (5 seconds)")
        else:
            self.timer.stop()
            self.auto_refresh_btn.setText("⏱️ Auto Refresh (5s)")
            self.status_bar.showMessage("Auto-refresh disabled")

    # Directory of the last successful export (per session); the first export
    # in a session starts in the user's home folder.
    _last_export_dir: str | None = None

    def _default_export_path(self) -> str:
        filename = f"system_info_{local_now().strftime('%Y%m%d_%H%M%S')}.txt"
        directory = self._last_export_dir
        if not directory or not os.path.isdir(directory):
            directory = os.path.expanduser("~")
        return os.path.join(directory, filename)

    def _build_report(self) -> str:
        parts = [
            "SYSTEM INFORMATION REPORT\n",
            "=" * 50 + "\n",
            f"Generated: {local_now().strftime('%Y-%m-%d %H:%M:%S')}\n\n",
        ]
        tabs = [
            ("SYSTEM", self.system_text.toPlainText()),
            ("HARDWARE", self.hardware_text.toPlainText()),
            ("STORAGE", self.storage_text.toPlainText()),
            ("NETWORK", self.network_text.toPlainText()),
            ("PROCESSES", self.processes_text.toPlainText()),
        ]
        for tab_name, content in tabs:
            parts.append(f"\n{tab_name} INFORMATION\n")
            parts.append("-" * 30 + "\n")
            parts.append(content)
            parts.append("\n\n")
        return "".join(parts)

    def _export_info(self) -> str | None:
        """Export system information to a text file the user chooses.

        Returns the path written, or None when cancelled or failed.
        """
        filepath, _ = QFileDialog.getSaveFileName(
            self,
            "Export System Information",
            self._default_export_path(),
            "Text Files (*.txt);;All Files (*)",
        )
        if not filepath:
            self.status_bar.showMessage("Export cancelled")
            return None
        if not os.path.splitext(filepath)[1]:
            filepath += ".txt"

        try:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(self._build_report())
        except OSError as e:
            self._logger.exception(
                "Failed to export system information to %s", filepath
            )
            reason = e.strerror or str(e)
            message = f"Could not export system information to:\n{filepath}\n\n{reason}"
            self.status_bar.showMessage(f"Export failed: {reason}")
            if _CP_AVAILABLE:
                Modal(
                    _SysInfoStrings.MODAL_ERROR_TITLE, message, ["OK"], self
                ).exec_()
            else:
                QMessageBox.warning(self, "Export Failed", message)
            return None

        type(self)._last_export_dir = os.path.dirname(os.path.abspath(filepath))
        self.status_bar.showMessage(f"Exported to {filepath}")
        if _CP_AVAILABLE:
            ToastNotification(parent=self).show_message(
                f"Exported to {filepath}", "success"
            )
        else:
            QMessageBox.information(
                self,
                "Export Successful",
                f"System information exported to:\n{filepath}",
            )
        return filepath


def main():
    """Main function to run the system information tool."""
    app = QApplication(sys.argv)
    window = SimpleSystemInfoGUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
