"""Diagnostics Monitoring System for coreinator.

This module provides comprehensive cross-platform system monitoring
capabilities including disk health, performance tracking, filesystem
integrity, and battery monitoring.
"""

from typing import Any

# Import core components
MonitorBase: Any = None
PlatformDetector: Any = None
DataCollector: Any = None
AlertManager: Any = None
try:
    from .core.alert_manager import AlertManager as alert_manager_cls
    from .core.data_collector import DataCollector as data_collector_cls
    from .core.monitor_base import MonitorBase as monitor_base_cls
    from .core.platform_detector import PlatformDetector as platform_detector_cls

    MonitorBase = monitor_base_cls
    PlatformDetector = platform_detector_cls
    DataCollector = data_collector_cls
    AlertManager = alert_manager_cls
    CORE_AVAILABLE = True
except ImportError:
    CORE_AVAILABLE = False

# Import GUI components
DiskHealthWidget: Any = None
PerformanceWidget: Any = None
BatteryHealthWidget: Any = None
try:
    from .gui.battery_health_widget import BatteryHealthWidget as battery_health_widget_cls
    from .gui.disk_health_widget import DiskHealthWidget as disk_health_widget_cls
    from .gui.performance_widget import PerformanceWidget as performance_widget_cls

    DiskHealthWidget = disk_health_widget_cls
    PerformanceWidget = performance_widget_cls
    BatteryHealthWidget = battery_health_widget_cls
    GUI_WIDGETS_AVAILABLE = True
except ImportError:
    GUI_WIDGETS_AVAILABLE = False

# Import the main comprehensive GUI class
try:
    from . import system_diagnostics_gui as system_diagnostics_gui_module

    system_diagnostics_gui_cls: Any = getattr(
        system_diagnostics_gui_module,
        "SystemDiagnosticsGUI",
        None,
    )
    create_system_diagnostics_gui_cls: Any = getattr(
        system_diagnostics_gui_module,
        "create_system_diagnostics_gui",
        None,
    )
    MAIN_GUI_AVAILABLE = True
except ImportError:
    system_diagnostics_gui_cls = None
    create_system_diagnostics_gui_cls = None
    MAIN_GUI_AVAILABLE = False

SystemDiagnosticsGUI: Any = system_diagnostics_gui_cls
create_system_diagnostics_gui: Any = create_system_diagnostics_gui_cls

__version__ = "1.0.0"
__author__ = "Richard's File Utilities Team"

__all__ = [
    "MonitorBase",
    "PlatformDetector",
    "DataCollector",
    "AlertManager",
    "SystemDiagnosticsGUI",
    "create_system_diagnostics_gui",
    "DiskHealthWidget",
    "PerformanceWidget",
    "BatteryHealthWidget",
    "CORE_AVAILABLE",
    "GUI_WIDGETS_AVAILABLE",
    "MAIN_GUI_AVAILABLE",
]
