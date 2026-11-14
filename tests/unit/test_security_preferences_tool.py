"""Security Preferences: stored settings, their readers, and the real self-check."""

from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.tools.security import security_settings as ss


class MemoryPreferences:
    def __init__(self):
        self.data = {}

    def get(self, category, key, default=None):
        return self.data.get((category, key), default)

    def set(self, category, key, value):
        self.data[(category, key)] = value


class BrokenPreferences:
    def get(self, category, key, default=None):
        raise OSError("database is locked")

    def set(self, category, key, value):
        raise OSError("database is locked")


class FakeConfig:
    def __init__(self, config_dir, **identity):
        self.config_dir = Path(config_dir)
        self.sections = {"identity": dict(identity)}
        self.fail_writes = False

    def get_setting(self, section, key=None, default=None):
        return self.sections.get(section, {}).get(key, default)

    def set_setting(self, section, key, value):
        if self.fail_writes:
            raise PermissionError("config file is read-only")
        self.sections.setdefault(section, {})[key] = value


@pytest.fixture
def memory(monkeypatch):
    """Route every default PreferenceManager() to one in-memory store."""
    store = MemoryPreferences()
    import src.core.preferences.legacy_json as legacy_json
    import src.core.preferences.manager as manager_module

    monkeypatch.setattr(manager_module, "PreferenceManager", lambda: store)
    monkeypatch.setattr(legacy_json, "PreferenceManager", lambda: store)
    return store


@pytest.fixture
def config(tmp_path):
    directory = tmp_path / "config"
    directory.mkdir(mode=0o700)
    return FakeConfig(directory)


# ---------------------------------------------------------------- storage


def test_defaults_and_round_trip():
    store = MemoryPreferences()
    assert ss.load_preferences(store) == {
        "secure_delete_dry_run_default": True,
        "secure_delete_verify_default": True,
        "secure_delete_default_method": "DoD 5220.22-M (3 Pass)",
        "privacy_temp_min_age_hours": 24,
    }
    saved = ss.save_preferences(
        {"secure_delete_dry_run_default": False, "secure_delete_default_method":
         "Gutmann Method (35 Pass)", "privacy_temp_min_age_hours": 72},
        store,
    )
    assert ss.load_preferences(store) == saved
    bundle = store.data[("security-preferences", "configuration")]
    assert bundle["schema_version"] == 1 and bundle["values"]["privacy_temp_min_age_hours"] == 72


@pytest.mark.parametrize(
    "values",
    [
        {"secure_delete_default_method": "Custom Pattern"},
        {"secure_delete_default_method": "Shred"},
        {"privacy_temp_min_age_hours": 0},
        {"privacy_temp_min_age_hours": 24 * 366},
        {"privacy_temp_min_age_hours": "24"},
        {"secure_delete_dry_run_default": 1},
        {"unknown": True},
    ],
)
def test_invalid_values_are_rejected(values):
    store = MemoryPreferences()
    with pytest.raises(ValueError):
        ss.save_preferences(values, store)
    assert store.data == {}


def test_invalid_or_unreadable_store_falls_back_to_defaults():
    store = MemoryPreferences()
    store.set("security-preferences", "configuration",
              {"category": "security-preferences", "schema_version": 1,
               "values": {"privacy_temp_min_age_hours": -5}})
    assert ss.load_preferences(store) == ss.default_preferences()
    assert ss.load_preferences(BrokenPreferences()) == ss.default_preferences()


def test_idle_settings_round_trip_and_validation(config):
    assert ss.load_idle_settings(config) == {"enable_idle_watchdog": False, "idle_timeout_minutes": 10}
    ss.save_idle_settings(True, 15, config)
    assert config.sections["identity"] == {"enable_idle_watchdog": True, "idle_timeout_minutes": 15}
    assert ss.load_idle_settings(config)["idle_timeout_minutes"] == 15
    for bad in (0, 24 * 60 + 1, "5"):
        with pytest.raises(ValueError):
            ss.save_idle_settings(True, bad, config)
    config.sections["identity"]["idle_timeout_minutes"] = "garbage"
    assert ss.load_idle_settings(config)["idle_timeout_minutes"] == 10


def test_idle_settings_are_what_the_hub_reads(config, monkeypatch):
    """The hub's watchdog setup reads exactly the keys this window writes."""
    import src.rfu as rfu
    from src.tabbed_hub import RFUHub

    ss.save_idle_settings(True, 7, config)
    configured = {}
    monkeypatch.setattr(rfu, "configure_idle_timeout_watcher",
                        lambda **kwargs: configured.update(kwargs), raising=False)
    fake_hub = SimpleNamespace(
        config=config, logger=SimpleNamespace(warning=lambda *a, **k: None,
                                              info=lambda *a, **k: None,
                                              debug=lambda *a, **k: None,
                                              exception=lambda *a, **k: None),
        _get_identity_database_path=lambda: "/tmp/identity.db",
    )
    try:
        RFUHub._setup_idle_timeout_watchdog(fake_hub)
    except (AttributeError, TypeError):
        pass  # later steps (QTimer) need a real hub; the watcher was configured first
    assert configured.get("idle_minutes") == 7


# ---------------------------------------------------------------- readers


def test_secure_delete_window_uses_saved_defaults(qapp, memory):
    from src.tools.file_operations.secure_delete.secure_delete import SecureDeleteGUI

    window = SecureDeleteGUI()
    try:
        assert window.dry_run_checkbox.isChecked()
        assert window.verify_deletion.isChecked()
        assert window.method_combo.currentText() == "DoD 5220.22-M (3 Pass)"
    finally:
        window.close()
        window.deleteLater()

    ss.save_preferences({"secure_delete_dry_run_default": False,
                         "secure_delete_verify_default": False,
                         "secure_delete_default_method": "Gutmann Method (35 Pass)"})
    window = SecureDeleteGUI()
    try:
        assert not window.dry_run_checkbox.isChecked()
        assert not window.verify_deletion.isChecked()
        assert window.method_combo.currentText() == "Gutmann Method (35 Pass)"
    finally:
        window.close()
        window.deleteLater()


def test_method_names_match_secure_delete_combo(qapp, memory):
    from src.tools.file_operations.secure_delete.secure_delete import SecureDeleteGUI

    window = SecureDeleteGUI()
    try:
        offered = {window.method_combo.itemText(i) for i in range(window.method_combo.count())}
    finally:
        window.close()
        window.deleteLater()
    assert set(ss.SECURE_DELETE_METHODS) <= offered


def test_privacy_cleaner_uses_saved_temp_age(qapp, memory, tmp_path, monkeypatch):
    from src.tools.privacy.privacy_cleaner import cleaner_engine
    from src.tools.privacy.privacy_cleaner.privacy_cleaner import PrivacyCleanerGUI
    from src.tools.privacy.privacy_tools.core.platform_utils import PlatformUtils

    temp = tmp_path / "os-temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(temp))
    monkeypatch.setattr(PlatformUtils, "is_process_running", classmethod(lambda cls, name: False))
    ss.save_preferences({"privacy_temp_min_age_hours": 72})

    seen = {}
    real_scan = cleaner_engine.scan_temp_directory

    def spy(*args, **kwargs):
        seen.update(kwargs)
        return real_scan(*args, **kwargs)

    monkeypatch.setattr(cleaner_engine, "scan_temp_directory", spy)
    window = PrivacyCleanerGUI()
    try:
        assert window.temp_age_hours.value() == 72
        window.clear_temp.setChecked(True)
        window._build_system_plan()
        assert seen["min_age_hours"] == 72
    finally:
        window.close()
        window.deleteLater()


# -------------------------------------------------------------- self-check


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
def test_permission_checks(tmp_path):
    directory = tmp_path / "cfg"
    directory.mkdir()
    os.chmod(directory, 0o700)
    assert ss.check_config_dir(FakeConfig(directory)).status == ss.PASS
    os.chmod(directory, 0o777)
    result = ss.check_config_dir(FakeConfig(directory))
    assert result.status == ss.FAIL and "writable by every user" in result.detail
    os.chmod(directory, 0o775)
    assert ss.check_config_dir(FakeConfig(directory)).status == ss.WARN

    db = tmp_path / "app.db"
    db.write_bytes(b"")
    os.chmod(db, 0o600)
    assert ss.check_database_file(db).status == ss.PASS
    os.chmod(db, 0o644)
    result = ss.check_database_file(db)
    assert result.status == ss.WARN and "readable by every user" in result.detail
    os.chmod(db, 0o666)
    assert ss.check_database_file(db).status == ss.FAIL
    assert ss.check_database_file(tmp_path / "missing.db").status == ss.WARN
    os.chmod(directory, stat.S_IRWXU)


def test_cryptography_check(monkeypatch):
    result = ss.check_cryptography()
    assert result.status == ss.PASS and "round trip succeeded" in result.detail

    real_import = ss.importlib.import_module

    def no_crypto(name, *args):
        if name.startswith("cryptography"):
            raise ImportError("No module named 'cryptography'")
        return real_import(name, *args)

    monkeypatch.setattr(ss.importlib, "import_module", no_crypto)
    result = ss.check_cryptography()
    assert result.status == ss.FAIL and "not installed" in result.detail


def test_encryption_config_check_reports_issues():
    ok = SimpleNamespace(validate_settings=lambda: [])
    assert ss.check_encryption_config(lambda: ok).status == ss.PASS
    bad = SimpleNamespace(validate_settings=lambda: [
        {"key": "performance_settings.buffer_size", "severity": "error"}])
    result = ss.check_encryption_config(lambda: bad)
    assert result.status == ss.FAIL and "buffer_size" in result.detail
    notes = SimpleNamespace(validate_settings=lambda: [{"key": "ui_settings", "severity": "info"}])
    assert ss.check_encryption_config(lambda: notes).status == ss.WARN

    def explode():
        raise ValueError("corrupt bundle")

    result = ss.check_encryption_config(explode)
    assert result.status == ss.FAIL and "corrupt bundle" in result.detail


def test_encryption_config_check_with_real_class(memory):
    assert ss.check_encryption_config().status == ss.PASS


def test_secure_delete_and_idle_checks(config):
    defaults = ss.default_preferences()
    assert ss.check_secure_delete_defaults(defaults).status == ss.PASS
    risky = dict(defaults, secure_delete_dry_run_default=False)
    result = ss.check_secure_delete_defaults(risky)
    assert result.status == ss.WARN and "without a preview" in result.detail

    off = ss.check_idle_lock({"enable_idle_watchdog": False, "idle_timeout_minutes": 10}, config)
    assert off.status == ss.WARN and off.detail.startswith("Off")
    on = {"enable_idle_watchdog": True, "idle_timeout_minutes": 5}
    assert "no identity database" in ss.check_idle_lock(on, config).detail
    config.sections["identity"]["database_path"] = "/data/identity.db"
    assert ss.check_idle_lock(on, config).status == ss.PASS


def test_preference_store_check():
    store = MemoryPreferences()
    assert ss.check_preference_store(store).status == ss.PASS
    ss.save_preferences({}, store)
    assert "valid" in ss.check_preference_store(store).detail
    store.set("security-preferences", "configuration", {"bogus": True})
    assert ss.check_preference_store(store).status == ss.FAIL
    assert ss.check_preference_store(BrokenPreferences()).status == ss.FAIL


def test_run_self_check_never_raises_and_covers_everything(config, tmp_path):
    db = tmp_path / "x.db"
    db.write_bytes(b"")
    os.chmod(db, 0o600)
    results = ss.run_self_check(
        manager=BrokenPreferences(), config=config, db_path=db,
        encryption_factory=lambda: SimpleNamespace(validate_settings=lambda: []),
    )
    names = [r.name for r in results]
    assert names == [
        "Preference store", "Configuration folder permissions", "Database file permissions",
        "Cryptography backend", "Encryption settings", "Secure Delete defaults", "Idle lock",
    ]
    assert results[0].status == ss.FAIL  # broken store is reported, not hidden


# -------------------------------------------------------------------- window


@pytest.fixture
def window(qtbot, config, monkeypatch, memory):
    from PyQt5.QtWidgets import QMessageBox

    from src.tools.security.security_preferences import SecurityPreferencesGUI

    shown = []
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name,
                            lambda *a, _n=name, **k: shown.append((_n, a)) or QMessageBox.Ok)
    store = MemoryPreferences()
    gui = SecurityPreferencesGUI(manager=store, config=config)
    qtbot.addWidget(gui)
    gui.store, gui.shown = store, shown
    return gui


def test_window_shows_and_saves_settings(window, config):
    assert window.dry_run_check.isChecked()
    assert window.temp_age_spin.value() == 24
    assert not window.idle_spin.isEnabled()

    window.dry_run_check.setChecked(False)
    window.method_combo.setCurrentText("Random Pattern (7 Pass)")
    window.temp_age_spin.setValue(48)
    window.idle_check.setChecked(True)
    window.idle_spin.setValue(20)
    assert window.save() is True
    assert "Saved" in window.status_label.text()
    assert ss.load_preferences(window.store) == {
        "secure_delete_dry_run_default": False,
        "secure_delete_verify_default": True,
        "secure_delete_default_method": "Random Pattern (7 Pass)",
        "privacy_temp_min_age_hours": 48,
    }
    assert config.sections["identity"] == {"enable_idle_watchdog": True, "idle_timeout_minutes": 20}


def test_window_reports_failed_save(window, config):
    config.fail_writes = True
    assert window.save() is False
    assert window.status_label.text().startswith("Not saved")
    assert window.shown[-1][0] == "warning"


def test_restore_defaults_only_changes_the_form(window):
    window.dry_run_check.setChecked(False)
    window.temp_age_spin.setValue(99)
    window.restore_defaults()
    assert window.dry_run_check.isChecked() and window.temp_age_spin.value() == 24
    assert window.store.data == {}
    assert "Click Save" in window.status_label.text()


def test_self_check_fills_results_table(window):
    results = window._run_self_check()
    table = window.results_table
    assert table.rowCount() == len(results) == 7
    statuses = [table.item(row, 1).text() for row in range(table.rowCount())]
    assert statuses == [r.status for r in results]
    assert table.item(3, 0).text() == "Cryptography backend"
    assert table.item(3, 1).text() == ss.PASS
    passed = statuses.count(ss.PASS)
    assert window.status_label.text().startswith(f"Self-check: {passed} passed")
    assert window.shown == []  # results are shown in the window, no fixed dialog


def test_help_describes_real_behaviour(window):
    window._show_help()
    kind, args = window.shown[-1]
    assert kind == "information" and "Secure Delete uses" in args[2]


def test_core_defaults_match_the_tools_they_configure():
    from src.core import security_preferences as core
    from src.tools.privacy.privacy_cleaner import cleaner_engine

    assert core.default_preferences()["privacy_temp_min_age_hours"] == (
        cleaner_engine.DEFAULT_TEMP_MIN_AGE_HOURS
    )
    assert ss.load_preferences is core.load_preferences  # one implementation
