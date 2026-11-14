"""Every tool window (and the hub) lays out cleanly at the 800x600 default.

The layout audit (``tests/support/layout_audit.py``) reports clipped button,
label, check-box, group-box and tab text, overlapping siblings, widgets
squeezed below their minimum size, truncated item-view columns that could
fit, and sideways scrolling of a tool's central scroll area.  Every page of
every tab widget is visited.
"""

from __future__ import annotations

import gc
import json
import sys
from pathlib import Path

import pytest
from PyQt5.QtCore import QEvent, Qt
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tests.support.layout_audit import audit_window

ROOT = Path(__file__).resolve().parents[2]
TOOL_IDS = [tool["id"] for tool in
            json.loads((ROOT / "docs" / "tool-capability-matrix.json").read_text())["tools"]]


@pytest.fixture(scope="module")
def sandbox_home(tmp_path_factory):
    """HOME/XDG point into a throw-away directory for the whole module."""

    home = tmp_path_factory.mktemp("layout-home")
    with pytest.MonkeyPatch.context() as patch:
        for name, sub in (("HOME", "home"), ("XDG_CONFIG_HOME", "config"),
                          ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"),
                          ("APPDATA", "appdata")):
            (home / sub).mkdir()
            patch.setenv(name, str(home / sub))
        for kind in ("information", "warning", "critical", "question"):
            patch.setattr(QMessageBox, kind, staticmethod(lambda *a, **k: QMessageBox.Ok))
        # The maintenance script's database manager writes data/ under the
        # working directory; tools must see it as unavailable here.
        patch.setitem(sys.modules, "standalone_database_manager", None)
        transfer = sys.modules.get("src.tools.network.transfer.network_transfer")
        if transfer is not None:
            patch.setattr(transfer, "DATABASE_AVAILABLE", False)
        yield home


@pytest.fixture(scope="module")
def hub(qapp, sandbox_home):
    from src.tabbed_hub import RFUHub

    hub = RFUHub()
    hub.show()
    yield hub
    for tool_id in list(getattr(hub, "_catalogue_windows", {})):
        _dispose(hub, tool_id)
    hub.close()
    hub.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    gc.collect()


def _dispose(hub, tool_id: str) -> None:
    """Close and delete a tool window now, not at some later garbage collection.

    Leaving dozens of closed windows for the collector makes sip tear down
    wrappers in arbitrary order, which can crash the interpreter.
    """
    window = hub._catalogue_windows.pop(tool_id, None)
    if window is None:
        return
    window.close()
    window.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    del window
    gc.collect()


def _report(defects) -> str:
    return "\n".join(str(defect) for defect in defects)


def test_hub_layout_at_800x600(hub):
    defects = audit_window(hub)
    assert not defects, _report(defects)


def test_capability_matrix_lists_all_tools():
    assert len(TOOL_IDS) == 40


@pytest.mark.parametrize("tool_id", TOOL_IDS)
def test_tool_layout_at_800x600(hub, tool_id):
    from src.gui.tool_catalogue import launch_registered_tool

    assert launch_registered_tool(hub, tool_id) is True, getattr(hub, "_last_tool_unavailable", None)
    window = hub._catalogue_windows[tool_id]
    try:
        defects = audit_window(window)
    finally:
        del window
        _dispose(hub, tool_id)
    assert not defects, _report(defects)


# --------------------------------------------------------------------------- the audit itself
def _shown(widget: QWidget, width: int = 400, height: int = 300) -> QWidget:
    widget.resize(width, height)
    widget.show()
    QApplication.processEvents()
    return widget


def test_audit_accepts_a_well_formed_window(qapp):
    window = QMainWindow()
    body = QWidget()
    layout = QVBoxLayout(body)
    group = QGroupBox("Options")
    inner = QVBoxLayout(group)
    inner.addWidget(QCheckBox("Enable the thing"))
    label = QLabel("A long explanatory sentence that wraps onto several lines when narrow.")
    label.setWordWrap(True)
    inner.addWidget(label)
    layout.addWidget(group)
    row = QHBoxLayout()
    row.addWidget(QPushButton("OK"))
    row.addWidget(QPushButton("Cancel"))
    layout.addLayout(row)
    window.setCentralWidget(body)
    assert audit_window(_shown(window), (400, 300)) == []
    window.close()


def test_audit_reports_clipped_squeezed_and_overlapping_widgets(qapp):
    window = QMainWindow()
    window.setMinimumSize(10, 10)
    body = QWidget()
    layout = QVBoxLayout(body)
    group = QGroupBox("Defaults")
    inner = QVBoxLayout(group)
    for text in ("First option with a long label", "Second option", "Third option"):
        inner.addWidget(QCheckBox(text))
    layout.addWidget(group)
    button = QPushButton("A button with a very long label indeed")
    button.setMinimumWidth(40)  # explicit minimum lets the layout clip the text
    layout.addWidget(button)
    window.setCentralWidget(body)
    window.setMinimumSize(10, 10)
    defects = audit_window(_shown(window, 150, 90), (150, 90))
    kinds = {defect.kind for defect in defects}
    assert {"clipped-text", "squeezed"} <= kinds, defects
    assert any("very long label" in defect.widget for defect in defects)
    window.close()


def test_audit_reports_truncated_columns_with_spare_room(qapp):
    window = QMainWindow()
    tree = QTreeWidget()
    tree.setHeaderLabels(["Property", "Value"])
    tree.addTopLevelItem(QTreeWidgetItem(["A rather long property name", "x"]))
    tree.header().resizeSection(0, 40)
    window.setCentralWidget(tree)
    defects = audit_window(_shown(window, 600, 300), (600, 300))
    assert any(defect.kind == "truncated-column" for defect in defects), defects
    window.close()


def test_audit_accepts_deliberately_elided_label(qapp):
    window = QMainWindow()
    label = QLabel("C:/a/very/long/path/that/was/elided…")
    label.setToolTip("C:/a/very/long/path/that/was/elided/on/purpose.txt")
    window.setCentralWidget(label)
    window.setMinimumSize(10, 10)
    assert audit_window(_shown(window, 120, 60), (120, 60)) == []
    window.close()


# --------------------------------------------------------------------------- shared fixes
def test_spec_buttons_never_shrink_below_their_text(qapp):
    from src.gui.components.buttons import PrimaryButton, SecondaryButton

    for cls in (PrimaryButton, SecondaryButton):
        short, long = cls("OK"), cls("Copy Selected to Clipboard")
        assert short.minimumSizeHint().width() >= 120
        assert short.minimumSizeHint().height() >= 44
        assert long.minimumSizeHint().width() > long.fontMetrics().horizontalAdvance(long.text())
        assert long.minimumWidth() < long.minimumSizeHint().width()  # no explicit cap


def test_theme_button_styles_have_no_min_width():
    from src.gui.themes import Styles

    assert "min-width" not in Styles.get_primary_button_style()
    assert "min-width" not in Styles.get_secondary_button_style()


def test_office_editor_stacks_panels_only_when_narrow(hub):
    from src.gui.tool_catalogue import launch_registered_tool

    assert launch_registered_tool(hub, "office-metadata-editor")
    window = hub._catalogue_windows["office-metadata-editor"]
    try:
        window.resize(800, 600)
        QApplication.processEvents()
        assert window.main_splitter.orientation() == Qt.Vertical
        window.resize(1600, 900)
        QApplication.processEvents()
        assert window.main_splitter.orientation() == Qt.Horizontal
    finally:
        del window
        _dispose(hub, "office-metadata-editor")


def test_system_cleanup_short_tab_labels_keep_full_name_as_tooltip(hub):
    from src.gui.tool_catalogue import launch_registered_tool

    assert launch_registered_tool(hub, "system-cleanup")
    window = hub._catalogue_windows["system-cleanup"]
    try:
        tabs = window.tab_widget
        labels = {tabs.tabText(i): tabs.tabToolTip(i) for i in range(tabs.count())}
        assert labels.get("Disks") == "Disk Health"
        assert labels.get("Battery") == "Battery Health"
        assert labels.get("Info") == "System Info"
        assert "System Cleanup" in labels
    finally:
        del window, tabs
        _dispose(hub, "system-cleanup")


def test_system_information_close_joins_running_worker(hub):
    """Closing System Information while it collects must not leave the thread running."""
    from src.gui.tool_catalogue import launch_registered_tool

    assert launch_registered_tool(hub, "system-information")
    window = hub._catalogue_windows["system-information"]
    worker = window.tool_runtime.owner.worker
    window.close()
    assert worker is None or not worker.isRunning()
    del window, worker
    _dispose(hub, "system-information")


def test_audit_reports_clipped_status_message_and_empty_window(qapp):
    window = QMainWindow()
    window.setCentralWidget(QWidget())
    window.statusBar().showMessage("A status message that is far too long to fit " * 3)
    defects = audit_window(_shown(window, 300, 200), (300, 200))
    kinds = {defect.kind for defect in defects}
    assert {"clipped-text", "empty-window"} <= kinds, defects
    window.close()


def test_advanced_folders_window_shows_its_controls(hub):
    """The window used to call setLayout() on a QMainWindow and stayed empty."""
    from src.gui.tool_catalogue import launch_registered_tool

    assert launch_registered_tool(hub, "advanced-folders")
    window = hub._catalogue_windows["advanced-folders"]
    try:
        window.resize(800, 600)
        QApplication.processEvents()
        tool = window.tool_runtime.owner
        assert tool.new_folder_btn.isVisible()
        assert tool.folder_list.isVisible()
        assert tool.results_table.isVisible()
    finally:
        del window, tool
        _dispose(hub, "advanced-folders")
