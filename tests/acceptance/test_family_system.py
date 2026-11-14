"""System family acceptance: find the current process in the hub-launched Process Monitor.

Workflow: launch ``process-monitor`` from the hub -> type a process name in
the filter -> click *Refresh* -> wait for the worker -> read the table.
The tool is read-only; nothing on the system is modified.
"""

from __future__ import annotations

import os

import psutil
import pytest

from src.gui.tool_catalogue import launch_registered_tool
from src.tabbed_hub import RFUHub

TOOL_ID = "process-monitor"


@pytest.fixture
def monitor(qapp):
    from src.tools.system.process_monitor.process_monitor import ProcessMonitorGUI

    hub = RFUHub()
    assert launch_registered_tool(hub, TOOL_ID) is True
    window = hub._catalogue_windows[TOOL_ID]
    tool = window if isinstance(window, ProcessMonitorGUI) else window.findChild(ProcessMonitorGUI)
    assert tool is not None
    yield tool
    for win in list(hub._catalogue_windows.values()):
        win.close()
    hub.close()


def _table_pids(tool):
    table = tool.process_table
    return {
        table.item(row, 0).text(): table.item(row, 1).text()
        for row in range(table.rowCount())
    }


def test_process_monitor_lists_current_test_process(monitor, qtbot):
    tool = monitor
    pid = os.getpid()
    name = psutil.Process(pid).name()

    tool.refresh_btn.click()
    qtbot.waitUntil(lambda: tool.worker is None and tool.process_table.rowCount() > 0, timeout=20000)

    assert tool.status_bar.currentMessage() == "Process list updated"

    # A user narrows the list to their own process by name.
    tool.filter_input.setText(name)
    rows = _table_pids(tool)
    assert rows.get(str(pid)) == name
    assert all(name.lower() in row_name.lower() for row_name in rows.values())
    assert "(filtered)" in tool.status_bar.currentMessage()


def test_process_filter_searches_beyond_the_default_row_cap(monitor):
    """Filtering must find a process even when it is outside the default top-N view."""
    from src.tools.system.process_monitor.process_monitor import MAX_UNFILTERED_ROWS

    tool = monitor
    busy = [
        {"pid": 10_000 + i, "name": f"busy-{i}", "cpu_percent": 50.0 - i * 0.1,
         "memory_percent": 1.0, "status": "running", "create_time": "00:00:00"}
        for i in range(MAX_UNFILTERED_ROWS + 20)
    ]
    target = {"pid": 4242, "name": "needle-proc", "cpu_percent": 0.0,
              "memory_percent": 0.1, "status": "sleeping", "create_time": "00:00:00"}
    tool._update_process_table(busy + [target])  # what the worker emits

    assert tool.process_table.rowCount() == MAX_UNFILTERED_ROWS
    assert "4242" not in _table_pids(tool)

    tool.filter_input.setText("needle")
    assert _table_pids(tool) == {"4242": "needle-proc"}
