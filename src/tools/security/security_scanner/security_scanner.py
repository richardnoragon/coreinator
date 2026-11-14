from src.gui.themes import ThemeManager, token
from src.rfu import font_tokens
from src.rfu.localization import bind_literal as _ui_bind
from src.rfu.localization import localized_widget as _ui_widget

"""
Simple Security Scanner Tool for coreinator

A basic security scanner for common vulnerabilities and system checks.
"""

import logging
import os
import platform
import socket
import subprocess
import sys
from collections.abc import Callable
from typing import Any

try:
    from PyQt5.QtCore import Qt, QThread, pyqtSignal
    from PyQt5.QtWidgets import (
        QApplication,
        QCheckBox,
        QGroupBox,
        QHBoxLayout,
        QLabel,
        QMainWindow,
        QMessageBox,
        QProgressBar,
        QPushButton,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )
except ImportError:
    print("PyQt5 not available. Please install PyQt5.")
    sys.exit(1)

# ---------------------------------------------------------------------------
# CP: Component replacement imports (CP-1 through CP-5)
# ---------------------------------------------------------------------------
logger = logging.getLogger(__name__)

try:
    from src.gui.components.buttons import PrimaryButton as _PrimaryButton
    from src.gui.components.buttons import SecondaryButton as _SecondaryButton
    from src.gui.components.modal import Modal as _Modal
    from src.gui.components.toast import ToastNotification as _ToastNotification

    PrimaryButton: type[QPushButton] = _PrimaryButton
    SecondaryButton: type[QPushButton] = _SecondaryButton
    Modal: type[_Modal] | None = _Modal
    ToastNotification: type[_ToastNotification] | None = _ToastNotification
    _CP_AVAILABLE = True
except ImportError:
    PrimaryButton = QPushButton
    SecondaryButton = QPushButton
    Modal = None
    ToastNotification = None
    _CP_AVAILABLE = False

# ---------------------------------------------------------------------------
# GRD-1a: Guardian registration (graceful no-op when guardian absent)
# ---------------------------------------------------------------------------
try:
    from src.core.guardian import register_gui_component
except ImportError:

    def register_gui_component(
        widget: QWidget,
        component_type: str | None = None,
        recovery_callback: Callable[[], bool] | None = None,
        **kwargs: Any,
    ) -> str:
        return ""


# ---------------------------------------------------------------------------
# TEL: Telemetry helpers (graceful no-op when telemetry absent)
# ---------------------------------------------------------------------------
_telemetry_emit: Callable[..., Any] | None
try:
    from src.gui.telemetry import emit_telemetry as _telemetry_emit_impl

    _telemetry_emit = _telemetry_emit_impl
except ImportError:
    _telemetry_emit = None


def _emit_telemetry(event_type: str, **kw: Any) -> None:
    if _telemetry_emit is not None:
        _telemetry_emit(event_type, **kw)


# ---------------------------------------------------------------------------
# STR: Centralised string constants with fallback (P1-C15 / STR-1)
# ---------------------------------------------------------------------------
try:
    from src.rfu.ui_strings import SecurityScanner as _SSStrings
except ImportError:

    class _SSStrings:  # type: ignore[no-redef]
        TITLE = "Security Scanner"
        WINDOW_TITLE = "Security Scanner — coreinator"
        LOADING = "Loading Security Scanner…"
        ERR_INIT_FAILED = (
            "Could not start Security Scanner. "
            "Please try again or restart the application."
        )
        ERR_SCAN_FAILED = (
            "Security scan failed. "
            "Some scan modules may not be available on this system."
        )



class SecurityScanWorker(QThread):
    """Worker thread for security scanning."""

    progress_updated = pyqtSignal(int)
    status_updated = pyqtSignal(str)
    result_ready = pyqtSignal(str)

    def __init__(self, scan_types):
        super().__init__()
        self.scan_types = scan_types

    def run(self):
        """Run the security scan."""
        results = []
        total_checks = len(self.scan_types)

        for i, scan_type in enumerate(self.scan_types):
            progress = int((i / total_checks) * 100)
            self.progress_updated.emit(progress)

            if scan_type == "system_info":
                self.status_updated.emit("Scanning system information...")
                result = self.scan_system_info()
            elif scan_type == "network_ports":
                self.status_updated.emit("Scanning network ports...")
                result = self.scan_network_ports()
            elif scan_type == "file_permissions":
                self.status_updated.emit("Checking file permissions...")
                result = self.scan_file_permissions()
            elif scan_type == "running_processes":
                self.status_updated.emit("Analyzing running processes...")
                result = self.scan_running_processes()
            else:
                result = f"Unknown scan type: {scan_type}"

            results.append(result)

        self.progress_updated.emit(100)
        self.status_updated.emit("Scan completed")
        self.result_ready.emit("\n\n".join(results))

    def scan_system_info(self):
        """Scan basic system information."""
        try:
            info = []
            info.append("=== SYSTEM INFORMATION ===")
            info.append(f"Operating System: {platform.system()} {platform.release()}")
            info.append(f"Machine Type: {platform.machine()}")
            info.append(f"Python Version: {platform.python_version()}")
            info.append(f"Hostname: {socket.gethostname()}")

            # Check for common security indicators
            if platform.system() == "Windows":
                info.append(
                    "Windows Defender Status: (Check manually in Security Center)"
                )

            return "\n".join(info)
        except (
            Exception
        ) as e:  # ERR: non-fatal — returns error string; included in scan results
            logger.debug("System info scan failed", exc_info=True)
            return f"System info scan error: {e}"

    def scan_network_ports(self):
        """Scan for open network ports."""
        try:
            results = []
            results.append("=== NETWORK PORT SCAN ===")

            # Common ports to check
            common_ports = [
                21,
                22,
                23,
                25,
                53,
                80,
                110,
                143,
                443,
                993,
                995,
                3389,
                5900,
            ]
            open_ports = []

            for port in common_ports:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(1)
                result = sock.connect_ex(("localhost", port))
                sock.close()

                if result == 0:
                    open_ports.append(port)

            if open_ports:
                results.append(f"Open ports found: {', '.join(map(str, open_ports))}")
                results.append("⚠️  Review open ports for security implications")
            else:
                results.append("✅ No common ports found open on localhost")

            return "\n".join(results)
        except (
            Exception
        ) as e:  # ERR: non-fatal — returns error string; included in scan results
            logger.debug("Network scan failed", exc_info=True)
            return f"Network scan error: {e}"

    def scan_file_permissions(self):
        """Check file permissions in common directories."""
        try:
            results = []
            results.append("=== FILE PERMISSIONS CHECK ===")

            # Check common sensitive directories
            sensitive_dirs = []
            if platform.system() == "Windows":
                sensitive_dirs = [
                    os.path.expanduser("~\\Documents"),
                    os.path.expanduser("~\\Downloads"),
                    "C:\\Windows\\System32",
                ]
            else:
                sensitive_dirs = [
                    os.path.expanduser("~/Documents"),
                    os.path.expanduser("~/Downloads"),
                    "/etc",
                    "/var",
                ]

            for directory in sensitive_dirs:
                if os.path.exists(directory):
                    try:
                        # Basic permission check
                        readable = os.access(directory, os.R_OK)
                        writable = os.access(directory, os.W_OK)
                        executable = os.access(directory, os.X_OK)

                        perms = []
                        if readable:
                            perms.append("R")
                        if writable:
                            perms.append("W")
                        if executable:
                            perms.append("X")

                        results.append(f"{directory}: {''.join(perms)}")
                    except (
                        Exception
                    ) as e:  # ERR: non-fatal — logged inline in scan results; directory skipped
                        logger.debug("Permission check failed for %s", directory, exc_info=True)
                        results.append(f"{directory}: Error checking permissions - {e}")

            results.append("✅ File permission scan completed")
            return "\n".join(results)
        except (
            Exception
        ) as e:  # ERR: non-fatal — returns error string; included in scan results
            logger.debug("File permissions scan failed", exc_info=True)
            return f"File permissions scan error: {e}"

    def scan_running_processes(self):
        """Scan running processes for security analysis."""
        try:
            results = []
            results.append("=== RUNNING PROCESSES ANALYSIS ===")

            if platform.system() == "Windows":
                # Use tasklist command
                try:
                    output = subprocess.check_output(
                        ["tasklist"], universal_newlines=True
                    )
                    lines = output.split("\n")[:10]  # First 10 processes
                    results.append("Top running processes:")
                    for line in lines[3:]:  # Skip header
                        if line.strip():
                            results.append(f"  {line.strip()}")
                except (
                    Exception
                ):  # ERR: non-fatal — process list unavailable; fallback message shown
                    logger.debug("Process list unavailable", exc_info=True)
                    results.append("Could not retrieve process list")
            else:
                # Use ps command for Unix-like systems
                try:
                    output = subprocess.check_output(
                        ["ps", "aux"], universal_newlines=True
                    )
                    lines = output.split("\n")[:10]  # First 10 processes
                    results.append("Top running processes:")
                    for line in lines[1:]:  # Skip header
                        if line.strip():
                            results.append(f"  {line.strip()}")
                except (
                    Exception
                ):  # ERR: non-fatal — process list unavailable; fallback message shown
                    logger.debug("Process list unavailable", exc_info=True)
                    results.append("Could not retrieve process list")

            results.append("✅ Process analysis completed")
            return "\n".join(results)
        except (
            Exception
        ) as e:  # ERR: non-fatal — returns error string; included in scan results
            logger.debug("Process scan failed", exc_info=True)
            return f"Process scan error: {e}"


class SimpleSecurityScannerGUI(QMainWindow):
    """Simple Security Scanner GUI."""

    def __init__(self, hub_instance=None):
        super().__init__()
        self._hub = hub_instance
        try:
            from src.rfu.log_manager import get_log_manager

            self._logger = get_log_manager().get_logger("SimpleSecurityScannerGUI")
        except Exception:  # ERR: non-fatal — logger fallback to module logger
            logger.debug("get_log_manager failed", exc_info=True)
            self._logger = logging.getLogger("SimpleSecurityScannerGUI")
        self.setWindowTitle(_SSStrings.WINDOW_TITLE)
        self.setMinimumSize(800, 700)
        self.resize(900, 800)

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
            QTextEdit {{
                border: 1px solid {token('border')};
                border-radius: 4px;
                padding: 8px;


            }}
        """
        )
        font_tokens.bind(self, "font.body")

        self.scan_worker = None
        self._setup_ui()
        register_gui_component(
            self, tool_id="security_scanner", recovery_callback=self.degraded_fallback
        )
        _emit_telemetry("ui_view_load", tool_id="security_scanner")
        ThemeManager.add_theme_changed_callback(self._on_theme_changed)

    def _on_theme_changed(self, variant: str) -> None:
        """Re-apply token-based stylesheets when the active theme variant changes."""
        # stylesheets applied at init; live re-apply pending TH-4c/4d

    def health_check(self) -> bool:
        """Return True if core UI is functional (GRD-3a)."""
        try:
            return self.centralWidget() is not None
        except RuntimeError:  # underlying Qt object already deleted
            return False

    def degraded_fallback(self) -> bool:
        """Enter degraded / read-only state (GRD-3b).

        Returns ``False``: entering the degraded state is not a recovery.
        """
        try:
            self._logger.warning("SimpleSecurityScannerGUI entering degraded mode")
        except Exception:  # best-effort logging must never raise from a fallback
            logger.debug("degraded-mode log failed", exc_info=True)
        _emit_telemetry(
            "ui_error_event", tool_id="security_scanner", error_type="degraded"
        )
        return False

    def _setup_ui(self):
        """Setup the user interface."""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)

        # Title
        title = _ui_widget(QLabel, 'Legacy.s36002003de401cfe', 'setText')
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font_tokens.bind(title, "font.toolHeader")
        layout.addWidget(title)

        # Scan options
        options_group = _ui_widget(QGroupBox, 'Legacy.saf90322a50f97612', 'setTitle')
        options_layout = QVBoxLayout(options_group)

        self.system_info_check = _ui_widget(QCheckBox, 'Legacy.s8ad54ec1c0dcab4f', 'setText')
        self.system_info_check.setChecked(True)
        _ui_bind(self.system_info_check, 'setAccessibleName', 'Legacy.s6d16f17903056b4f')
        _ui_bind(self.system_info_check, 'setAccessibleDescription', 'Legacy.sc36ca79dabc7d13c')
        self.system_info_check.setMinimumHeight(44)
        options_layout.addWidget(self.system_info_check)

        self.network_ports_check = _ui_widget(QCheckBox, 'Legacy.s8f7f7754b7590b3b', 'setText')
        self.network_ports_check.setChecked(True)
        _ui_bind(self.network_ports_check, 'setAccessibleName', 'Legacy.sd3571841a05731f3')
        _ui_bind(self.network_ports_check, 'setAccessibleDescription', 'Legacy.s6479af1c016a139e')
        self.network_ports_check.setMinimumHeight(44)
        options_layout.addWidget(self.network_ports_check)

        self.file_permissions_check = _ui_widget(QCheckBox, 'Legacy.sd34508eaa65a6f53', 'setText')
        self.file_permissions_check.setChecked(True)
        _ui_bind(self.file_permissions_check, 'setAccessibleName', 'Legacy.s2e251ee42c6b5dc6')
        _ui_bind(self.file_permissions_check, 'setAccessibleDescription', 'Legacy.sebca643d7fe17200')
        self.file_permissions_check.setMinimumHeight(44)
        options_layout.addWidget(self.file_permissions_check)

        self.running_processes_check = _ui_widget(QCheckBox, 'Legacy.s3ab71d100a19b5d1', 'setText')
        self.running_processes_check.setChecked(True)
        _ui_bind(self.running_processes_check, 'setAccessibleName', 'Legacy.sc362d22ad1165cfd')
        _ui_bind(self.running_processes_check, 'setAccessibleDescription', 'Legacy.sba257009e3e8929b')
        self.running_processes_check.setMinimumHeight(44)
        options_layout.addWidget(self.running_processes_check)

        layout.addWidget(options_group)

        # Control buttons
        button_layout = QHBoxLayout()

        self.start_scan_btn = _ui_widget(PrimaryButton, 'Legacy.sa21976ef55856650', 'setText')
        self.start_scan_btn.clicked.connect(self.start_scan)
        button_layout.addWidget(self.start_scan_btn)

        self.clear_btn = _ui_widget(SecondaryButton, 'Legacy.s54b9e229891145d6', 'setText')
        self.clear_btn.clicked.connect(self.clear_results)
        button_layout.addWidget(self.clear_btn)

        layout.addLayout(button_layout)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        # Status label
        self.status_label = _ui_widget(QLabel, 'Legacy.s6b32c3b007101256', 'setText')
        layout.addWidget(self.status_label)

        # Toast notification for completion messages (CP-5)
        self._toast: _ToastNotification | None = (
            ToastNotification(parent=self) if ToastNotification else None
        )

        # Results area
        results_group = _ui_widget(QGroupBox, 'Legacy.scf47fe8237c0201a', 'setTitle')
        results_layout = QVBoxLayout(results_group)

        self.results_text = QTextEdit()
        _ui_bind(self.results_text, 'setAccessibleName', 'Legacy.s610e2ed714d1a52b')
        self.results_text.setPlainText(
            "Click 'Start Security Scan' to begin scanning for security issues..."
        )
        results_layout.addWidget(self.results_text)

        layout.addWidget(results_group)

    def start_scan(self):
        """Start the security scan."""
        # Get selected scan types
        scan_types = []
        if self.system_info_check.isChecked():
            scan_types.append("system_info")
        if self.network_ports_check.isChecked():
            scan_types.append("network_ports")
        if self.file_permissions_check.isChecked():
            scan_types.append("file_permissions")
        if self.running_processes_check.isChecked():
            scan_types.append("running_processes")

        if not scan_types:
            if Modal:
                Modal(
                    "Warning",
                    "Please select at least one scan type!",
                    ["OK"],
                    parent=self,
                ).exec_()
            else:
                QMessageBox.warning(
                    self, "Warning", "Please select at least one scan type!"
                )
            return

        # Disable start button and show progress
        self.start_scan_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.results_text.clear()

        # Start scan worker
        self.scan_worker = SecurityScanWorker(scan_types)
        self.scan_worker.progress_updated.connect(self.update_progress)
        self.scan_worker.status_updated.connect(self.update_status)
        self.scan_worker.result_ready.connect(self.display_results)
        self.scan_worker.finished.connect(self.scan_finished)
        self.scan_worker.start()

    def update_progress(self, value):
        """Update progress bar."""
        self.progress_bar.setValue(value)

    def update_status(self, status):
        """Update status label."""
        self.status_label.setText(status)

    def display_results(self, results):
        """Display scan results."""
        self.results_text.setPlainText(results)

    def scan_finished(self):
        """Handle scan completion."""
        self.start_scan_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.status_label.setText("Scan completed")
        if self._toast:
            self._toast.show_message("Scan completed", "success")

    def clear_results(self):
        """Clear the results area."""
        self.results_text.clear()
        self.status_label.setText("Results cleared")
        if self._toast:
            self._toast.show_message("Results cleared", "info")


def main():
    """Main function to run the security scanner."""
    app = QApplication(sys.argv)
    window = SimpleSecurityScannerGUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
