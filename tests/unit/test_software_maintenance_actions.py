"""Software Maintenance: confirmed commands, analysis, settings and log export.

No package-manager command is ever executed: ``subprocess.run`` is replaced
for every test, and tests that exercise the run path install a recorder.
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from src.tools.system.software_maintenance import settings as sm_settings
from src.tools.system.software_maintenance.core import package_commands as pc
from src.tools.system.software_maintenance.core.software_detector import SoftwareInfo
from src.tools.system.software_maintenance.core.update_sources import (
    AptSource,
    UpdateInfo,
)

SRC = Path(__file__).resolve().parents[2] / "src" / "tools" / "system" / "software_maintenance"


class Recorder:
    """Stand-in for subprocess.run that records calls and returns canned results."""

    def __init__(self, returncode=0, stdout="", stderr="", outputs=None):
        self.calls = []
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr
        self.outputs = outputs or {}

    def __call__(self, args, **kwargs):
        self.calls.append((args, kwargs))
        key = tuple(args[:2]) if isinstance(args, list) else args
        stdout = self.outputs.get(key, self.stdout)
        return subprocess.CompletedProcess(args, self.returncode, stdout, self.stderr)


@pytest.fixture(autouse=True)
def forbid_subprocess(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError(f"unexpected subprocess call: {args}")

    monkeypatch.setattr(subprocess, "run", forbidden)


@pytest.fixture
def recorder(monkeypatch):
    rec = Recorder()
    monkeypatch.setattr(subprocess, "run", rec)
    return rec


class MemoryPreferences:
    """In-memory replacement for PreferenceManager (get/set by category/key)."""

    def __init__(self):
        self.data = {}

    def get(self, category, key, default=None):
        return self.data.get((category, key), default)

    def set(self, category, key, value):
        self.data[(category, key)] = value


@pytest.fixture
def prefs(monkeypatch):
    memory = MemoryPreferences()
    import src.core.preferences.legacy_json as legacy_json

    monkeypatch.setattr(legacy_json, "PreferenceManager", lambda: memory)
    return memory


@pytest.fixture
def engines(monkeypatch, tmp_path, prefs):
    """Real engine classes with their scanners/backups replaced by mocks."""
    from src.tools.system.software_maintenance.core import maintenance_base
    from src.tools.system.software_maintenance.core import update_sources
    from src.tools.system.software_maintenance.tools import (
        software_deinstaller,
        software_updater,
    )

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        maintenance_base.MaintenanceToolBase, "_setup_logging",
        lambda self, level: logging.getLogger("tests.software_maintenance"),
    )
    monkeypatch.setattr(maintenance_base.MaintenanceToolBase, "_create_directories", lambda self: None)
    for module in (software_deinstaller, software_updater):
        monkeypatch.setattr(module, "SoftwareDetector", Mock)
        monkeypatch.setattr(module, "SecurityManager", Mock)
    monkeypatch.setattr(software_deinstaller, "PlatformSupport", Mock)
    monkeypatch.setattr(update_sources.UpdateSourceManager, "_initialize_sources", lambda self: None)
    return software_deinstaller.SoftwareDeinstaller, software_updater.SoftwareUpdater


def log_messages(tool):
    messages = []
    tool.log_message.connect(lambda level, message: messages.append((level, message)))
    return messages


# ----------------------------------------------------------- command builders


def test_command_builders_are_explicit_and_non_interactive():
    assert pc.uninstall_argv("vim", "apt") == ["sudo", "-n", "apt-get", "remove", "-y", "vim"]
    assert pc.update_argv("vim", "apt") == [
        "sudo", "-n", "apt-get", "install", "--only-upgrade", "-y", "vim",
    ]
    assert pc.uninstall_argv("git", "homebrew") == ["brew", "uninstall", "git"]
    assert pc.update_argv("git", "chocolatey") == ["choco", "upgrade", "git", "-y"]
    assert pc.uninstall_argv("vim", "unknown") is None
    for bad in ("-y", "--purge", "a b", "x;rm -rf /", "", "name\n"):
        assert pc.uninstall_argv(bad, "apt") is None
        assert pc.update_argv(bad, "apt") is None
    assert pc.requires_elevation(pc.uninstall_argv("vim", "apt"))


def test_no_unconfirmed_sudo_commands_remain_in_source():
    text = "\n".join(p.read_text(encoding="utf-8") for p in SRC.rglob("*.py"))
    assert '["sudo", "apt"' not in text
    assert '"sudo", "apt", "update"' not in text


def test_run_argv_refuses_unconfirmed_commands(recorder):
    argv = pc.uninstall_argv("vim", "apt")
    with pytest.raises(pc.CommandNotApproved):
        pc.run_argv(argv, set())
    with pytest.raises(pc.CommandNotApproved):
        pc.run_argv(argv, {"sudo apt-get remove vim"})  # similar is not exact
    assert recorder.calls == []
    pc.run_argv(argv, {pc.format_argv(argv)})
    (args, kwargs), = recorder.calls
    assert args == argv
    assert kwargs["stdin"] is subprocess.DEVNULL
    assert "shell" not in kwargs


def test_explain_failure_points_to_terminal_when_sudo_needs_password():
    argv = pc.uninstall_argv("vim", "apt")
    result = subprocess.CompletedProcess(argv, 1, "", "sudo: a password is required\n")
    message = pc.explain_failure(argv, result)
    assert "Run it yourself in a terminal: sudo apt-get remove -y vim" in message
    other = subprocess.CompletedProcess(argv, 100, "", "E: Unable to locate package vim\n")
    assert pc.explain_failure(argv, other).endswith("E: Unable to locate package vim")


def test_plan_uninstall_variants(tmp_path):
    apt = pc.plan_uninstall(SoftwareInfo(name="vim", version="9", package_manager="apt"))
    assert apt.description == "sudo -n apt-get remove -y vim" and apt.needs_admin
    registered = pc.plan_uninstall(
        SoftwareInfo(name="App", version="1", uninstall_string='"C:\\App\\unins.exe" /x')
    )
    assert registered.shell_command == '"C:\\App\\unins.exe" /x /S'
    folder = tmp_path / "app"
    folder.mkdir()
    manual = pc.plan_uninstall(
        SoftwareInfo(name="App", version="1", package_manager="registry",
                     install_location=str(folder))
    )
    assert manual.description == f"Delete directory: {folder}"
    assert pc.plan_uninstall(SoftwareInfo(name="App", version="1", package_manager="registry")) is None
    assert pc.plan_update("vim", UpdateInfo("vim", "1", "2", "apt")).argv[0] == "sudo"
    assert pc.plan_update("vim", UpdateInfo("vim", "1", "2", "pip")) is None


# --------------------------------------------------------------- analysis


def test_gather_package_details_for_apt(recorder):
    recorder.outputs = {
        ("dpkg-query", "-W"): "1536\tDebian Vim Maintainers <x@y>\thttps://www.vim.org/\n",
        ("dpkg-query", "-L"): "/.\n/usr\n/usr/bin\n/usr/bin/vim.basic\n/usr/share/doc/vim\n",
    }
    details = pc.gather_package_details(SoftwareInfo(name="vim", version="2:9.1", package_manager="apt"))
    assert details["size_mb"] == pytest.approx(1.5)
    assert details["size_note"] == "Installed-Size reported by dpkg"
    assert details["publisher"].startswith("Debian Vim")
    assert details["homepage"] == "https://www.vim.org/"
    assert details["files"] == 4
    assert details["location"] == "/usr/bin/vim.basic"
    assert details["uninstall"] == "sudo -n apt-get remove -y vim"
    assert all(args[0] == "dpkg-query" for args, _ in recorder.calls)  # read-only queries
    text = pc.format_details(details)
    assert "Version: 2:9.1" in text and "Size: 1.5 MB" in text
    assert "Uninstall would run: sudo -n apt-get remove -y vim" in text


def test_gather_package_details_measures_brew_prefix(recorder, tmp_path):
    prefix = tmp_path / "Cellar" / "git"
    prefix.mkdir(parents=True)
    (prefix / "bin").mkdir()
    (prefix / "bin" / "git").write_bytes(b"x" * 1024 * 1024)
    recorder.stdout = str(prefix) + "\n"
    details = pc.gather_package_details(SoftwareInfo(name="git", version="2.45", package_manager="homebrew"))
    assert details["location"] == str(prefix)
    assert details["size_mb"] == pytest.approx(1.0)
    assert details["size_note"] == "measured on disk"


def test_gather_package_details_when_backend_is_missing(monkeypatch):
    def missing(*_a, **_k):
        raise FileNotFoundError("dpkg-query")

    monkeypatch.setattr(subprocess, "run", missing)
    details = pc.gather_package_details(SoftwareInfo(name="vim", version="9", package_manager="apt"))
    assert details["size_mb"] is None
    assert details["size_note"] == "size not available from apt"
    assert "Size: unknown (size not available from apt)" in pc.format_details(details)


# ---------------------------------------------------------- engine gating


def test_deinstaller_runs_only_the_confirmed_command(engines, recorder):
    deinstaller_cls, _ = engines
    tool = deinstaller_cls()
    tool.backup_before_removal = False
    tool.create_restore_points = False
    tool.detected_software = {"vim_9": SoftwareInfo(name="vim", version="9", package_manager="apt")}

    assert tool.uninstall_software("vim_9") is False  # nothing approved
    assert recorder.calls == []
    tool.security_manager.create_system_restore_point.assert_not_called()

    tool.approved_commands = {"sudo -n apt-get remove -y vim"}
    assert tool.uninstall_software("vim_9") is True
    (args, kwargs), = recorder.calls
    assert args == ["sudo", "-n", "apt-get", "remove", "-y", "vim"]
    assert kwargs["stdin"] is subprocess.DEVNULL
    assert "vim_9" not in tool.detected_software


def test_deinstaller_reports_sudo_password_requirement(engines, monkeypatch):
    deinstaller_cls, _ = engines
    rec = Recorder(returncode=1, stderr="sudo: a password is required")
    monkeypatch.setattr(subprocess, "run", rec)
    tool = deinstaller_cls()
    tool.backup_before_removal = False
    tool.create_restore_points = False
    messages = log_messages(tool)
    tool.detected_software = {"vim_9": SoftwareInfo(name="vim", version="9", package_manager="apt")}
    tool.approved_commands = {"sudo -n apt-get remove -y vim"}
    assert tool.uninstall_software("vim_9") is False
    assert any("sudo apt-get remove -y vim" in m for _, m in messages)


def test_deinstaller_manual_removal_needs_confirmation(engines, tmp_path):
    deinstaller_cls, _ = engines
    folder = tmp_path / "Programs" / "App"
    folder.mkdir(parents=True)
    (folder / "app.bin").write_bytes(b"1")
    tool = deinstaller_cls()
    tool.backup_before_removal = False
    tool.create_restore_points = False
    info = SoftwareInfo(name="App", version="1", package_manager="registry",
                        install_location=str(folder))
    tool.detected_software = {"App_1": info}
    assert tool.uninstall_software("App_1") is False
    assert folder.exists()
    tool.approved_commands = {f"Delete directory: {folder}"}
    assert tool.uninstall_software("App_1") is True
    assert not folder.exists()


def test_deinstaller_registered_uninstaller_runs_only_when_confirmed(engines, monkeypatch):
    deinstaller_cls, _ = engines
    from src.tools.system.software_maintenance.tools import software_deinstaller

    rec = Recorder()
    monkeypatch.setattr(software_deinstaller.subprocess, "run", rec)
    tool = deinstaller_cls()
    assert tool._run_uninstall_command('"C:\\App\\u.exe"') is False
    assert rec.calls == []
    tool.approved_commands = {'"C:\\App\\u.exe" /S'}
    assert tool._run_uninstall_command('"C:\\App\\u.exe"') is True
    (command, kwargs), = rec.calls
    assert command == '"C:\\App\\u.exe" /S' and kwargs["shell"] is True


def test_updater_runs_only_the_confirmed_command(engines, recorder):
    _, updater_cls = engines
    tool = updater_cls()
    tool.backup_before_update = False
    tool.create_restore_points = False
    tool.update_manager.sources = {"apt": AptSource()}
    tool.available_updates = {"vim": UpdateInfo("vim", "9.0", "9.1", "apt")}

    assert tool.update_software("vim") is False
    assert recorder.calls == []

    tool.approved_commands = {"sudo -n apt-get install --only-upgrade -y vim"}
    assert tool.update_multiple_software(["vim"]) == {"vim": True}
    (args, kwargs), = recorder.calls
    assert args == ["sudo", "-n", "apt-get", "install", "--only-upgrade", "-y", "vim"]
    assert kwargs["stdin"] is subprocess.DEVNULL


def test_apt_update_check_never_uses_sudo(recorder):
    recorder.stdout = (
        "Listing...\n"
        "vim/stable 2:9.1 amd64 [upgradable from: 2:9.0]\n"
    )
    updates = AptSource().check_updates([])
    assert [u.software_name for u in updates] == ["vim"]
    assert updates[0].current_version == "2:9.0"
    assert all(args[0] != "sudo" for args, _ in recorder.calls)


# ------------------------------------------------------------------ settings


def test_settings_document_validation(tmp_path):
    path = tmp_path / "s.json"
    sm_settings.write_settings_file(path, {"auto_cleanup_leftovers": True})
    assert sm_settings.read_settings_file(path) == {"auto_cleanup_leftovers": True}
    document = json.loads(path.read_text())
    assert document["format"] == sm_settings.SETTINGS_FORMAT and document["version"] == 1

    bad_documents = [
        ({"format": "other", "version": 1, "settings": {}}, "not a Software Maintenance"),
        ({"format": sm_settings.SETTINGS_FORMAT, "version": 9, "settings": {}}, "version"),
        ({"format": sm_settings.SETTINGS_FORMAT, "version": 1, "settings": {"x": 1}}, "Unknown"),
        ({"format": sm_settings.SETTINGS_FORMAT, "version": 1,
          "settings": {"auto_cleanup_leftovers": "yes"}}, "must be bool"),
        ({"format": sm_settings.SETTINGS_FORMAT, "version": 1, "settings": {}, "x": 1}, "Unexpected"),
        ([1, 2], "settings object"),
    ]
    for document, message in bad_documents:
        path.write_text(json.dumps(document))
        with pytest.raises(sm_settings.SettingsError, match=message):
            sm_settings.read_settings_file(path)
    path.write_text("{not json")
    with pytest.raises(sm_settings.SettingsError, match="not valid JSON"):
        sm_settings.read_settings_file(path)
    path.write_text(" " * (70 * 1024))
    with pytest.raises(sm_settings.SettingsError, match="too large"):
        sm_settings.read_settings_file(path)


def test_saved_settings_are_honoured_by_the_engines(engines, prefs):
    deinstaller_cls, updater_cls = engines
    sm_settings.save_settings(
        {"create_restore_points": False, "backup_before_removal": False,
         "auto_cleanup_leftovers": True}
    )
    deinstaller = deinstaller_cls()
    updater = updater_cls()
    assert deinstaller.create_restore_points is False
    assert deinstaller.backup_before_removal is False
    assert deinstaller.auto_cleanup_leftovers is True
    assert updater.create_restore_points is False
    assert sm_settings.load_settings() == {
        "create_restore_points": False, "backup_before_removal": False,
        "auto_cleanup_leftovers": True,
    }


# ------------------------------------------------------------------- GUI


@pytest.fixture
def dialogs(monkeypatch):
    from PyQt5.QtWidgets import QFileDialog, QMessageBox

    calls = {"information": [], "warning": [], "question": [], "save": [], "open": []}
    answers = {"question": QMessageBox.No, "save": "", "open": ""}

    def recorder_for(name):
        def record(*args, **kwargs):
            calls[name].append(args)
            return answers.get(name, QMessageBox.Ok)
        return record

    for name in ("information", "warning", "critical", "question"):
        calls.setdefault(name, [])
        monkeypatch.setattr(QMessageBox, name, recorder_for(name))
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName",
        lambda *a, **k: (calls["save"].append(a), (answers["save"], ""))[1],
    )
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName",
        lambda *a, **k: (calls["open"].append(a), (answers["open"], ""))[1],
    )
    return calls, answers


@pytest.fixture
def hub(qapp, prefs, dialogs, monkeypatch):
    from src.tools.system.software_maintenance.gui import maintenance_hub as module

    window = module.SoftwareMaintenanceHub()
    window.status_timer.stop()
    yield window
    window.worker_thread = None
    window.close()
    window.deleteLater()


@pytest.fixture
def fake_worker(monkeypatch):
    from src.tools.system.software_maintenance.gui import maintenance_hub as module

    created = []

    def factory(operation, *args, **kwargs):
        worker = Mock()
        worker.operation, worker.args = operation, args
        worker.detected_software = worker.available_updates = None
        worker.approved_commands = worker.tool_settings = None
        worker.isRunning.return_value = False
        created.append(worker)
        return worker

    monkeypatch.setattr(module, "WorkerThread", factory)
    return created


def _select_all_removal(hub):
    for i in range(hub.removal_list.count()):
        hub.removal_list.item(i).setSelected(True)


def test_unused_settings_are_disabled(hub):
    for widget in (hub.auto_check_cb, hub.check_interval_spin, hub.auto_security_cb,
                   hub.deep_scan_cb, hub.backup_retention_spin, hub.max_backup_size_spin):
        assert not widget.isEnabled()
        assert "Not used yet" in widget.toolTip()
    assert hub.create_restore_points_cb.isEnabled()


def test_analyze_selected_shows_package_details(hub, recorder, dialogs):
    recorder.outputs = {("dpkg-query", "-W"): "2048\tMaint\t\n", ("dpkg-query", "-L"): "/usr/bin/x\n"}
    hub.detected_software = {"x_1": SoftwareInfo(name="x", version="1", package_manager="apt")}
    hub.update_removal_list()
    assert hub.removal_list.item(0).data(256) == "x_1"
    _select_all_removal(hub)
    hub.analyze_selected_software()
    text = hub.analysis_details.toPlainText()
    assert "Version: 1" in text and "Size: 2.0 MB" in text and "Source: apt" in text
    assert "Uninstall would run: sudo -n apt-get remove -y x" in text
    assert hub.space_label.text() == "Selected: 1 package(s), 2.0 MB"


def test_analyze_without_selection_warns(hub, dialogs):
    calls, _ = dialogs
    hub.analyze_selected_software()
    assert "Select software" in calls["warning"][0][2]


def test_uninstall_confirmation_lists_exact_commands(hub, dialogs, fake_worker):
    from PyQt5.QtWidgets import QMessageBox

    calls, answers = dialogs
    hub.detected_software = {
        "vim_9": SoftwareInfo(name="vim", version="9", package_manager="apt"),
        "odd_1": SoftwareInfo(name="odd", version="1", package_manager="registry"),
    }
    hub.update_removal_list()
    _select_all_removal(hub)

    hub.uninstall_selected_software()  # answer: No
    question = calls["question"][0][2]
    assert "sudo -n apt-get remove -y vim" in question
    assert "Skipped (no safe command available): odd_1" in question
    assert "sudo will not ask for a password" in question
    assert fake_worker == []

    answers["question"] = QMessageBox.Yes
    hub.uninstall_selected_software()
    worker, = fake_worker
    assert worker.operation == "uninstall_software" and worker.args == (["vim_9"],)
    assert worker.approved_commands == {"sudo -n apt-get remove -y vim"}
    assert set(worker.detected_software) == {"vim_9"}
    assert worker.tool_settings == hub.collect_settings()
    worker.start.assert_called_once()


def test_uninstall_with_no_safe_method_does_not_start(hub, dialogs, fake_worker):
    calls, _ = dialogs
    hub.detected_software = {"odd_1": SoftwareInfo(name="odd", version="1", package_manager="registry")}
    hub.update_removal_list()
    _select_all_removal(hub)
    hub.uninstall_selected_software()
    assert "has a safe uninstall method" in calls["warning"][0][2]
    assert calls["question"] == [] and fake_worker == []


def test_update_requires_known_update_and_confirmation(hub, dialogs, fake_worker):
    from PyQt5.QtWidgets import QMessageBox

    calls, answers = dialogs
    hub.selected_software = {"vim"}
    hub.update_selected_software()
    assert "Run Check Updates first" in calls["warning"][0][2]

    hub.available_updates = {"vim": UpdateInfo("vim", "9.0", "9.1", "apt")}
    answers["question"] = QMessageBox.Yes
    hub.update_selected_software()
    assert "sudo -n apt-get install --only-upgrade -y vim" in calls["question"][0][2]
    worker, = fake_worker
    assert worker.approved_commands == {"sudo -n apt-get install --only-upgrade -y vim"}
    assert set(worker.available_updates) == {"vim"}


def test_worker_thread_seeds_tool_and_uses_batch_methods(qapp, monkeypatch):
    from src.tools.system.software_maintenance.gui import maintenance_hub as module

    tool = Mock()
    tool.uninstall_multiple_software.return_value = {"vim_9": True}
    monkeypatch.setattr(module, "SoftwareDeinstaller", lambda: tool)
    worker = module.WorkerThread("uninstall_software", ["vim_9"])
    worker.detected_software = {"vim_9": "info"}
    worker.approved_commands = {"cmd"}
    worker.tool_settings = {"auto_cleanup_leftovers": True}
    results = []
    worker.operation_completed.connect(lambda ok, msg: results.append(ok))
    worker.run()
    tool.uninstall_multiple_software.assert_called_once_with(["vim_9"])
    assert tool.detected_software == {"vim_9": "info"}
    assert tool.approved_commands == {"cmd"}
    assert tool.auto_cleanup_leftovers is True
    assert results[-1] is True

    tool.uninstall_multiple_software.return_value = {"vim_9": False}
    worker.run()
    assert results[-1] is False


def test_export_logs(hub, dialogs, tmp_path):
    calls, answers = dialogs
    hub.export_logs()
    assert "no log entries" in calls["information"][0][2]
    assert calls["save"] == []

    hub.add_log_message("INFO", "scan finished")
    answers["save"] = ""
    hub.export_logs()  # cancelled
    target = tmp_path / "log.txt"
    assert not target.exists()

    answers["save"] = str(target)
    hub.export_logs()
    assert "INFO: scan finished" in target.read_text(encoding="utf-8")

    answers["save"] = str(tmp_path)  # a directory cannot be written
    hub.export_logs()
    assert "Could not write" in calls["warning"][-1][2]


def test_settings_save_export_import_round_trip(hub, dialogs, prefs, tmp_path):
    calls, answers = dialogs
    hub.auto_cleanup_cb.setChecked(True)
    hub.backup_before_removal_cb.setChecked(False)
    assert hub.save_settings() is True
    assert sm_settings.load_settings()["auto_cleanup_leftovers"] is True
    assert "next update or uninstall" in calls["information"][-1][2]

    export_path = tmp_path / "settings.json"
    answers["save"] = str(export_path)
    assert hub.export_settings() is True
    assert json.loads(export_path.read_text())["settings"]["backup_before_removal"] is False

    hub.auto_cleanup_cb.setChecked(False)
    hub.backup_before_removal_cb.setChecked(True)
    answers["open"] = str(export_path)
    assert hub.import_software_list() is None  # menu entry delegates to import_settings
    assert hub.auto_cleanup_cb.isChecked() and not hub.backup_before_removal_cb.isChecked()
    assert sm_settings.load_settings()["backup_before_removal"] is False


def test_invalid_settings_import_changes_nothing(hub, dialogs, prefs, tmp_path):
    calls, answers = dialogs
    before = hub.collect_settings()
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"format": sm_settings.SETTINGS_FORMAT, "version": 1,
                               "settings": {"auto_cleanup_leftovers": 1}}))
    answers["open"] = str(bad)
    assert hub.import_settings() is False
    assert "Nothing was imported" in calls["warning"][-1][2]
    assert hub.collect_settings() == before
    assert prefs.data.get(("software-deinstaller", "configuration")) is None or (
        sm_settings.load_settings() == before
    )


def test_hub_loads_saved_settings_on_open(qapp, prefs, dialogs):
    from src.tools.system.software_maintenance.gui import maintenance_hub as module

    sm_settings.save_settings({"create_restore_points": False, "backup_before_removal": True,
                               "auto_cleanup_leftovers": True})
    window = module.SoftwareMaintenanceHub()
    window.status_timer.stop()
    try:
        assert not window.create_restore_points_cb.isChecked()
        assert window.auto_cleanup_cb.isChecked()
    finally:
        window.close()
        window.deleteLater()
