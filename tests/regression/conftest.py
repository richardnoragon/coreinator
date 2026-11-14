"""Keep the regression suite hermetic.

Constructing the hub touches the configuration file (with backups) and the
SQLite database.  These tests must never write into the developer's real
``config/`` or ``data/`` directories, so they run against a throw-away
configuration directory and database, and subprocess checks run from a
temporary working directory.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_SANDBOX = Path(tempfile.mkdtemp(prefix="coreinator-regression-"))
_CONFIG_DIR = _SANDBOX / "config"
_CONFIG_DIR.mkdir()
_source_config = ROOT / "config" / "rfu_config.json"
if _source_config.exists():
    shutil.copy2(_source_config, _CONFIG_DIR / "rfu_config.json")

os.environ.setdefault("RFU_CONFIG_DIR", str(_CONFIG_DIR))

try:  # Seed the database singleton before any test constructs the hub.
    from src.database.database_manager import DatabaseManager

    DatabaseManager(_SANDBOX / "regression.db")
except Exception:  # pragma: no cover - database layer unavailable
    pass


def sandbox_env(extra=None):
    """Environment for subprocess checks: repo importable, state in the sandbox."""

    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    env["CORE_INATOR_HEADLESS"] = "1"
    env["RFU_CONFIG_DIR"] = str(_CONFIG_DIR)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT), env.get("PYTHONPATH", "")]))
    env.pop("PYTEST_CURRENT_TEST", None)
    if extra:
        env.update(extra)
    return env


SANDBOX_CWD = _SANDBOX


def pytest_sessionfinish(session, exitstatus):
    try:
        from src.database.database_manager import DatabaseManager

        if DatabaseManager._instance is not None:
            DatabaseManager._instance.close_all_connections()
    except Exception:  # pragma: no cover
        pass
    shutil.rmtree(_SANDBOX, ignore_errors=True)
