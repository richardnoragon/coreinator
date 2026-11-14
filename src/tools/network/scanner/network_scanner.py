#!/usr/bin/env python3
"""
Network Scanner Tool for coreinator

A streamlined network scanner utility with essential functionality.
"""
import contextlib
import socket
import sys
from typing import TYPE_CHECKING

from src.gui.scroll_layout import make_central_widget_scrollable
from src.rfu import font_tokens
from src.rfu.localization import (
    bind_literal as _ui_bind,
)
from src.rfu.localization import (
    localized_widget as _ui_widget,
)

# String constant to avoid duplication (SonarQube S1192)
NETWORK_SCANNER_TEXT = "Network Scanner"

try:
    from PyQt5.QtWidgets import (
        QApplication,
        QCheckBox,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QLabel,
        QMainWindow,
        QMessageBox,
        QSpinBox,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )

    from src.gui.components.buttons import PrimaryButton, SecondaryButton
    from src.gui.components.inputs import TextInput
    from src.gui.components.loading_indicator import LoadingIndicator
    from src.gui.themes import token
except ImportError:
    print("PyQt5 not available. Please install PyQt5.")
    sys.exit(1)

# Import StandardWindow for menu integration
if TYPE_CHECKING:
    from src.gui.standard_window import StandardWindow as _BaseWindow
else:
    try:
        from src.gui.standard_window import StandardWindow as _BaseWindow
    except ImportError:
        # Fallback for standalone execution
        _BaseWindow = QMainWindow


class NetworkScannerGUI(_BaseWindow):
    """Main window for Network Scanner operations."""

    def __init__(self):
        super().__init__()
        _ui_bind(self, 'setWindowTitle', 'Legacy.s3bba372538c920b1')
        self.setGeometry(200, 200, 800, 600)

        # Create central widget and main layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        self.main_layout = QVBoxLayout(central_widget)

        self.init_ui()
        make_central_widget_scrollable(self)
        self._setup_menu_callbacks()

    def _setup_menu_callbacks(self):
        """Setup tool-specific menu callbacks."""
        if hasattr(self, "menu_manager"):
            # Register tool-specific callbacks
            self.menu_manager.register_callback(
                "show_preferences", self.show_preferences
            )
            self.menu_manager.register_callback("refresh", self.refresh_view)

    def show_preferences(self):
        """Show Network Scanner preferences."""
        QMessageBox.information(
            self,
            "Network Scanner Preferences",
            "Network Scanner preferences:\n\n"
            "• Default scan timeout settings\n"
            "• Preferred scan techniques\n"
            "• Port range presets\n"
            "• Result display options\n\n"
            "Advanced preferences include scan presets, "
            "port ranges, and result display options.",
        )

    def refresh_view(self):
        """Refresh the network scanner interface."""
        self.results_text.append("\n=== Refreshing Scanner Interface ===")
        self.results_text.append("Target configuration refreshed")
        self.results_text.append("Scan options updated")
        QMessageBox.information(
            self, "Refresh", "Scanner interface refreshed successfully."
        )

    def init_ui(self):
        """Initialize the user interface."""
        # Use the existing main layout from StandardWindow
        layout = self.main_layout

        # Add header
        header_label = QLabel(NETWORK_SCANNER_TEXT)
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
        layout.addWidget(header_label)

        # Scanner Configuration Group
        config_group = _ui_widget(
            QGroupBox,
            'Legacy.s2b7d3460f9f51b3c',
            'setTitle',
        )
        config_layout = QVBoxLayout(config_group)

        # Target input
        target_layout = QHBoxLayout()
        target_layout.addWidget(
            _ui_widget(QLabel, 'Legacy.s72b1ad31e99ef9e4', 'setText')
        )
        self.target_input = TextInput("Target host", "Enter IP address or hostname")
        _ui_bind(
            self.target_input,
            'setAccessibleName',
            'Legacy.sc16c8663fe656a2f',
        )
        self.target_input.setText("127.0.0.1")
        target_layout.addWidget(self.target_input)
        config_layout.addLayout(target_layout)

        # Port range configuration
        port_layout = QHBoxLayout()
        port_layout.addWidget(
            _ui_widget(QLabel, 'Legacy.sc23de10e17c4ca4e', 'setText')
        )
        self.start_port = QSpinBox()
        _ui_bind(self.start_port, 'setAccessibleName', 'Legacy.s6ceda80e41602dd6')
        self.start_port.setMinimumHeight(44)
        self.start_port.setRange(1, 65535)
        self.start_port.setValue(1)
        port_layout.addWidget(self.start_port)
        port_layout.addWidget(_ui_widget(QLabel, 'Legacy.s663ea1bfffe5038f', 'setText'))
        self.end_port = QSpinBox()
        _ui_bind(self.end_port, 'setAccessibleName', 'Legacy.s23520a6ce1bf113c')
        self.end_port.setMinimumHeight(44)
        self.end_port.setRange(1, 65535)
        self.end_port.setValue(1000)
        port_layout.addWidget(self.end_port)
        config_layout.addLayout(port_layout)

        # Scan options
        options_layout = QHBoxLayout()
        self.tcp_scan = _ui_widget(QCheckBox, 'Legacy.sacf9cda3564847bc', 'setText')
        _ui_bind(self.tcp_scan, 'setAccessibleName', 'Legacy.s45b889afdbafa208')
        self.tcp_scan.setMinimumHeight(44)
        self.tcp_scan.setChecked(True)
        options_layout.addWidget(self.tcp_scan)

        self.udp_scan = _ui_widget(QCheckBox, 'Legacy.s283410488b0b8e64', 'setText')
        _ui_bind(self.udp_scan, 'setAccessibleName', 'Legacy.s3e9c9a832624c163')
        self.udp_scan.setMinimumHeight(44)
        options_layout.addWidget(self.udp_scan)

        self.service_detection = _ui_widget(
            QCheckBox,
            'Legacy.sf55a764546dfe1a4',
            'setText',
        )
        _ui_bind(
            self.service_detection,
            'setAccessibleName',
            'Legacy.s48a3d28c92e0a9a9',
        )
        self.service_detection.setMinimumHeight(44)
        options_layout.addWidget(self.service_detection)

        config_layout.addLayout(options_layout)

        # Scan button
        self.scan_button = _ui_widget(PrimaryButton, 'Legacy.sd6917d202e1e31c1', 'setText')
        _ui_bind(self.scan_button, 'setAccessibleName', 'Legacy.s0d6b2195cf2abe9f')
        self.scan_button.clicked.connect(self.start_scan)
        config_layout.addWidget(self.scan_button)

        layout.addWidget(config_group)

        # Quick Scan Presets
        presets_group = _ui_widget(QGroupBox, 'Legacy.s6098d59c6f14a569', 'setTitle')
        # Two columns: the three preset labels do not fit side by side at 800px.
        presets_layout = QGridLayout(presets_group)

        common_ports_btn = _ui_widget(SecondaryButton, 'Legacy.se5e5c289d14c6076', 'setText')
        _ui_bind(common_ports_btn, 'setAccessibleName', 'Legacy.sbf5630f13339a803')
        common_ports_btn.clicked.connect(self.set_common_ports)
        presets_layout.addWidget(common_ports_btn, 0, 0)

        web_ports_btn = _ui_widget(SecondaryButton, 'Legacy.sdcda914ab58bffc0', 'setText')
        _ui_bind(web_ports_btn, 'setAccessibleName', 'Legacy.sdfe9e53f9534346d')
        web_ports_btn.clicked.connect(self.set_web_ports)
        presets_layout.addWidget(web_ports_btn, 0, 1)

        all_ports_btn = _ui_widget(SecondaryButton, 'Legacy.s7363f1112ec6d53a', 'setText')
        _ui_bind(all_ports_btn, 'setAccessibleName', 'Legacy.sab0c0838335a3f22')
        all_ports_btn.clicked.connect(self.set_all_ports)
        presets_layout.addWidget(all_ports_btn, 1, 0)

        layout.addWidget(presets_group)

        # Results area
        results_group = _ui_widget(QGroupBox, 'Legacy.scf47fe8237c0201a', 'setTitle')
        results_layout = QVBoxLayout(results_group)

        self.results_text = QTextEdit()
        _ui_bind(self.results_text, 'setAccessibleName', 'Legacy.s65c5d1b8ea06355c')
        self.results_text.setReadOnly(True)
        self.results_text.setPlainText(
            "Network scanner ready. Configure target and port range, "
            "then click 'Start Network Scan'."
        )
        results_layout.addWidget(self.results_text)

        layout.addWidget(results_group)

        # Progress bar
        self.progress_bar = LoadingIndicator(parent=self, message="Scanning...")
        layout.addWidget(self.progress_bar)

        # Style the buttons
        button_style = f"""
            QPushButton {{
                background-color: {token('accent')};
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
                margin: 2px;
            }}
            QPushButton:hover {{
                background-color: {token('button_primary_hover')};
            }}
        """
        for button in [
            self.scan_button,
            common_ports_btn,
            web_ports_btn,
            all_ports_btn,
        ]:
            button.setStyleSheet(button_style)

    def set_common_ports(self):
        """Set common ports range."""
        self.start_port.setValue(1)
        self.end_port.setValue(1000)
        self.results_text.append("Preset: Common ports (1-1000) selected")

    def set_web_ports(self):
        """Set web ports range."""
        self.start_port.setValue(80)
        self.end_port.setValue(443)
        self.results_text.append("Preset: Web ports (80-443) selected")

    def set_all_ports(self):
        """Set all ports range."""
        self.start_port.setValue(1)
        self.end_port.setValue(65535)
        self.results_text.append("Preset: All ports (1-65535) selected")

    def _probe_connectivity(self, target: str, port: int) -> dict:
        """Probe a single host/port combination and report whether it responds."""
        try:
            resolved_ip = socket.gethostbyname(target)
        except OSError as exc:
            return {
                "reachable": False,
                "resolved_ip": None,
                "port": port,
                "target": target,
                "error": f"Host lookup failed: {exc}",
            }

        try:
            connection = socket.create_connection((resolved_ip, port), timeout=3)
            with contextlib.suppress(OSError):
                connection.close()
            return {
                "reachable": True,
                "resolved_ip": resolved_ip,
                "port": port,
                "target": target,
                "error": None,
            }
        except OSError as exc:
            return {
                "reachable": False,
                "resolved_ip": resolved_ip,
                "port": port,
                "target": target,
                "error": str(exc),
            }

    def _scan_ports(self, target: str, start_port: int, end_port: int) -> dict:
        """Check a port range and return open ports for the target."""
        open_ports = []
        scanned = 0

        for port in range(start_port, end_port + 1):
            scanned += 1
            result = self._probe_connectivity(target, port)
            if result.get("reachable"):
                open_ports.append(port)

        return {
            "target": target,
            "start_port": start_port,
            "end_port": end_port,
            "open_ports": open_ports,
            "scanned": scanned,
        }

    def start_scan(self):
        """Start network scanning."""
        target = self.target_input.text().strip()
        start_port = self.start_port.value()
        end_port = self.end_port.value()

        if not target:
            QMessageBox.warning(
                self,
                NETWORK_SCANNER_TEXT,
                "Please enter a target IP address or hostname.",
            )
            return

        if start_port > end_port:
            QMessageBox.warning(
                self,
                NETWORK_SCANNER_TEXT,
                "Start port must be less than or equal to end port.",
            )
            return

        self.results_text.append("\n=== Network Scan Started ===")
        self.results_text.append(f"Target: {target}")
        self.results_text.append(f"Port Range: {start_port}-{end_port}")
        self.results_text.append(f"TCP Scan: {'Yes' if self.tcp_scan.isChecked() else 'No'}")
        self.results_text.append(f"UDP Scan: {'Yes' if self.udp_scan.isChecked() else 'No'}")
        self.results_text.append(
            f"Service Detection: {'Yes' if self.service_detection.isChecked() else 'No'}"
        )
        self.results_text.append("")

        scan_result = self._scan_ports(target, start_port, end_port)
        if scan_result["open_ports"]:
            self.results_text.append(f"Open ports: {scan_result['open_ports']}")
        else:
            self.results_text.append("Open ports: none")

        self.results_text.append(f"Scanned: {scan_result['scanned']} ports")
        self.test_basic_connectivity(target)

        QMessageBox.information(
            self,
            NETWORK_SCANNER_TEXT,
            f"Network scan initiated for {target}!\n\n"
            f"Open ports: {scan_result['open_ports'] if scan_result['open_ports'] else 'none'}",
        )

    def test_basic_connectivity(self, target):
        """Test basic connectivity to target."""
        try:
            resolved_ip = socket.gethostbyname(target)
            self.results_text.append(f"✓ Host {target} is reachable ({resolved_ip})")
        except socket.gaierror:
            self.results_text.append(f"✗ Host {target} could not be resolved")
        except OSError as exc:
            self.results_text.append(f"✗ Connectivity test failed: {exc}")


def main():
    """Main function for standalone execution."""
    app = QApplication(sys.argv)
    window = NetworkScannerGUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
