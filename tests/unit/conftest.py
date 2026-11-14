"""Shared fixtures for ``tests/unit``.

The unit suite must be hermetic: tests may only write below ``tmp_path`` (or
temporary directories they create and clean up) and must never touch the
developer's real home directory, ``config/``, ``data/`` or ``logs/``.

* The configuration directory, the database singleton and the log manager
  singleton are redirected into a throw-away session sandbox (same pattern as
  ``tests/regression/conftest.py``).
* Every test gets its own ``HOME``/``APPDATA``/``XDG_*`` below ``tmp_path``.
* The working directory is restored after every test, so a test that calls
  ``os.chdir`` cannot leak relative-path writes into later tests.
"""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_SANDBOX = Path(tempfile.mkdtemp(prefix="coreinator-unit-"))
_CONFIG_DIR = _SANDBOX / "config"
_CONFIG_DIR.mkdir()
if (ROOT / "config" / "rfu_config.json").exists():
    shutil.copy2(ROOT / "config" / "rfu_config.json", _CONFIG_DIR / "rfu_config.json")
os.environ.setdefault("RFU_CONFIG_DIR", str(_CONFIG_DIR))

# The shared ErrorHandler attaches a FileHandler for ``logs/rfu.log`` (relative to
# the working directory) unless its logger already has handlers: give it one in
# the sandbox first.
(_SANDBOX / "logs").mkdir()
_error_handler_logger = logging.getLogger("RFU.ErrorHandler")
if not _error_handler_logger.handlers:
    _error_handler_logger.setLevel(logging.INFO)
    _error_handler_logger.addHandler(
        logging.FileHandler(_SANDBOX / "logs" / "error_handler.log", encoding="utf-8")
    )

try:  # One QApplication for the whole run: a test that created (and dropped) its
    # own instance would destroy every QObject singleton with it.
    from PyQt5.QtWidgets import QApplication as _QApplication

    _QAPP = _QApplication.instance() or _QApplication([])
except Exception:  # pragma: no cover - PyQt5 unavailable
    _QAPP = None

try:  # Seed the singletons before any test constructs them with default paths.
    from src.database.database_manager import DatabaseManager

    DatabaseManager(_SANDBOX / "unit.db")
except Exception:  # pragma: no cover - database layer unavailable
    pass

try:
    import src.log_manager as _log_manager_module

    _sandbox_log_manager = _log_manager_module.LogManager(_SANDBOX / "logs" / "rfu.log")
    _log_manager_module.LogManager._instance = _sandbox_log_manager
    _log_manager_module._log_manager = _sandbox_log_manager
except Exception:  # pragma: no cover - logging layer unavailable
    pass


try:  # The network tools' ConfigManager defaults to a file inside ``src/``.
    from src.tools.network.network_connectivity_complex.core import (
        config_manager as _network_config_manager,
    )

    _original_network_config_init = _network_config_manager.ConfigManager.__init__

    def _sandboxed_network_config_init(self, config_path=None):
        if config_path is None:
            (_SANDBOX / "network").mkdir(exist_ok=True)
            config_path = _SANDBOX / "network" / "network_connectivity.json"
        _original_network_config_init(self, config_path)

    _network_config_manager.ConfigManager.__init__ = _sandboxed_network_config_init
except Exception:  # pragma: no cover - network package unavailable
    pass


@pytest.fixture(autouse=True)
def _hermetic_user_dirs(tmp_path, monkeypatch):
    """Point user-location environment variables at a per-test sandbox."""

    home = tmp_path / "_home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("APPDATA", str(home / "AppData" / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(home / ".local" / "share"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(home / ".cache"))
    monkeypatch.setenv("XDG_STATE_HOME", str(home / ".local" / "state"))
    # monkeypatch restores the original working directory at teardown.
    monkeypatch.chdir(os.getcwd())
    yield


@pytest.fixture
def temp_directory(tmp_path):
    """A scratch directory (kept for legacy tests; prefer ``tmp_path``)."""

    path = tmp_path / "scratch"
    path.mkdir()
    return path


@pytest.fixture
def test_logger():
    """A debug-level logger for tests that verify logging calls."""

    logger = logging.getLogger("tests.unit")
    logger.setLevel(logging.DEBUG)
    return logger


@pytest.fixture
def error_recovery_instance():
    """A fresh ``PrivacyToolsErrorRecovery`` instance."""

    from src.tools.privacy.error_recovery import PrivacyToolsErrorRecovery

    return PrivacyToolsErrorRecovery()


def pytest_sessionfinish(session, exitstatus):
    try:
        from src.database.database_manager import DatabaseManager

        if DatabaseManager._instance is not None:
            DatabaseManager._instance.close_all_connections()
    except Exception:  # pragma: no cover
        pass
    try:
        import src.log_manager as log_manager_module

        manager = log_manager_module._log_manager
        if manager is not None:
            for handler in list(manager.root_logger.handlers):
                handler.close()
    except Exception:  # pragma: no cover
        pass
    shutil.rmtree(_SANDBOX, ignore_errors=True)
