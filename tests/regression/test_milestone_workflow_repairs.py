"""Exercise repaired menu, optional-tool, and file-operation contracts."""
from importlib import import_module
from types import SimpleNamespace

import pytest
from PyQt5.QtCore import QCoreApplication, QEvent, QSettings
from PyQt5.QtWidgets import QMainWindow

from src.gui.menu_manager import MenuManager
from src.tools.analysis.import_validator import ImportValidator
from src.tools.file_management.synchronization_backup.sync import SyncWorker


@pytest.fixture
def menu(qapp, tmp_path):
    window = QMainWindow()
    manager = MenuManager(window)
    manager.settings = QSettings(str(tmp_path / "menus.ini"), QSettings.IniFormat)
    manager.create_standard_menubar()
    yield manager
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_menu_theme_uses_current_theme_api(menu, monkeypatch, theme):
    calls = []
    monkeypatch.setattr("src.gui.menu_manager.ThemeManager.set_theme", calls.append)
    menu._set_theme(theme)
    assert calls == [theme]
    assert menu.settings.value("theme") == theme


def test_menu_directory_picker_receives_parent_and_path(menu, monkeypatch, tmp_path):
    calls = []
    class Picker:
        def __init__(self, current_directory="", parent=None):
            calls.append((current_directory, parent))
        def exec_(self):
            return 0
    monkeypatch.setattr("src.gui.dialogs.directory_picker_dialog.DirectoryPickerDialog", Picker)
    menu.parent_window._uap_browse_root = tmp_path
    menu._show_directory_picker()
    assert calls == [(str(tmp_path), menu.parent_window)]


def test_import_validation_rejects_missing_class(monkeypatch):
    monkeypatch.setattr("src.tools.analysis.import_validator.importlib.import_module", lambda name: SimpleNamespace())
    result = ImportValidator().validate_size_analyzer_imports()
    assert not result["success"]
    assert len(result["errors"]) == len(result["module_status"])
    assert all(isinstance(status["file_exists"], bool) for status in result["module_status"].values())


def test_import_validation_reports_constructor_failure(monkeypatch):
    class Broken:
        def __init__(self):
            raise RuntimeError("initialization failed")
    monkeypatch.setattr("src.tools.analysis.import_validator.importlib.import_module", lambda name: SimpleNamespace(TestClass=Broken))
    result = ImportValidator()._validate_module_import("missing.module", "TestClass")
    assert result["importable"]
    assert not result["instantiable"]
    assert "initialization failed" in result["error"]


def test_unrelated_network_operations_do_not_construct_bandwidth_backend(qapp, monkeypatch):
    from src.tools.network import gui
    def unavailable():
        raise AssertionError("Unrelated backend must not be constructed")
    monkeypatch.setattr(gui, "BandwidthMonitor", unavailable)
    worker = gui.NetworkWorkerThread("port_scan", {})
    assert worker.bandwidth_monitor is None
    worker.deleteLater()


def test_cancelled_mirror_preserves_extra_target_files(qapp, tmp_path):
    source = tmp_path / "source"
    target = tmp_path / "target"
    source.mkdir()
    target.mkdir()
    existing = target / "keep.txt"
    existing.write_text("keep")
    worker = SyncWorker([], [existing.name], str(source), str(target), {"sync_mode": "mirror"})
    worker.stop()
    worker.mirror_sync()
    assert existing.read_text() == "keep"
    worker.deleteLater()


def test_mirror_dry_run_previews_without_modifying_files(qapp, tmp_path):
    source = tmp_path / "source"
    target = tmp_path / "target"
    source.mkdir()
    target.mkdir()
    (source / "new.txt").write_text("new")
    (target / "old.txt").write_text("old")
    worker = SyncWorker(["new.txt"], ["old.txt"], str(source), str(target), {"dry_run": True})
    events = []
    worker.preview.connect(lambda action, src, dst: events.append(action))
    worker.mirror_sync()
    assert events == ["COPY", "DELETE"]
    assert not (target / "new.txt").exists()
    assert (target / "old.txt").read_text() == "old"
    worker.deleteLater()


@pytest.mark.parametrize(("module", "name"), [
    ("src.tools.network.gui", "NetworkToolsWindow"),
    ("src.tools.file_management.organizer.organize", "OrganizeWindow"),
    ("src.tools.file_management.synchronization_backup.sync", "SyncWindow"),
    ("src.tools.metadata.office_metadata.office_metadata_gui", "OfficeMetadataGUI"),
])
def test_repaired_tools_construct_and_close(qapp, module, name):
    cls = getattr(import_module(module), name)
    window = cls(hub_instance=SimpleNamespace())
    assert window.centralWidget() is not None
    assert window.health_check()
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
