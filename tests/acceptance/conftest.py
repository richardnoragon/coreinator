"""Run the acceptance baseline against a throw-away config directory and database.

Hub construction writes configuration backups and database rows; the release
gate must never modify the developer's real ``config/`` or ``data/``.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_SANDBOX = Path(tempfile.mkdtemp(prefix="coreinator-acceptance-"))
_CONFIG_DIR = _SANDBOX / "config"
_CONFIG_DIR.mkdir()
if (ROOT / "config" / "rfu_config.json").exists():
    shutil.copy2(ROOT / "config" / "rfu_config.json", _CONFIG_DIR / "rfu_config.json")
os.environ.setdefault("RFU_CONFIG_DIR", str(_CONFIG_DIR))

try:
    from src.database.database_manager import DatabaseManager

    DatabaseManager(_SANDBOX / "acceptance.db")
except Exception:  # pragma: no cover - database layer unavailable
    pass


def pytest_sessionfinish(session, exitstatus):
    try:
        from src.database.database_manager import DatabaseManager

        if DatabaseManager._instance is not None:
            DatabaseManager._instance.close_all_connections()
    except Exception:  # pragma: no cover
        pass
    shutil.rmtree(_SANDBOX, ignore_errors=True)
