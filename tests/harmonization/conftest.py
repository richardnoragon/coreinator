"""Keep import-time preference and telemetry setup away from the real database."""

import os
import shutil
import tempfile
import sys
from pathlib import Path
import pytest

_ROOT = Path(__file__).resolve().parents[2]
_directory = tempfile.TemporaryDirectory(prefix="rfu-harmonization-")
# Importing the app loads (and re-saves, with a backup) the configuration file;
# point it at a sandbox copy -- also inherited by smoke-test subprocesses.
_config_dir = Path(_directory.name) / "config"
_config_dir.mkdir()
if (_ROOT / "config" / "rfu_config.json").exists():
    shutil.copy2(_ROOT / "config" / "rfu_config.json", _config_dir / "rfu_config.json")
os.environ.setdefault("RFU_CONFIG_DIR", str(_config_dir))

from src.database.database_manager import DatabaseManager  # noqa: E402

if DatabaseManager._instance is None:
    DatabaseManager(Path(_directory.name) / "test.db")


@pytest.fixture(autouse=True)
def fail_on_qt_exception(monkeypatch):
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, value, trace: errors.append(value))
    yield
    assert not errors, f"Unhandled Qt callback exceptions: {errors}"


def pytest_sessionfinish(session, exitstatus):
    # Release SQLite handles before TemporaryDirectory cleanup on Windows.
    from PyQt5.QtCore import QThreadPool
    pool = QThreadPool.globalInstance()
    if pool is not None:
        pool.waitForDone(5000)
    if DatabaseManager._instance is not None:
        DatabaseManager._instance.close_all_connections()
