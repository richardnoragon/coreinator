"""Keep the integration suite hermetic.

Importing the application touches the configuration file and seeds the SQLite
database singleton.  Point both at a throw-away sandbox before any test module
imports ``src`` (same pattern as ``tests/regression/conftest.py``), and send
tool log directories to the sandbox as well.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_SANDBOX = Path(tempfile.mkdtemp(prefix="coreinator-integration-"))
_CONFIG_DIR = _SANDBOX / "config"
_CONFIG_DIR.mkdir()
_source_config = ROOT / "config" / "rfu_config.json"
if _source_config.exists():
    shutil.copy2(_source_config, _CONFIG_DIR / "rfu_config.json")

os.environ.setdefault("RFU_CONFIG_DIR", str(_CONFIG_DIR))

try:  # Seed the database singleton before any test module imports the app.
    from src.database.database_manager import DatabaseManager

    if DatabaseManager._instance is None:
        DatabaseManager(_SANDBOX / "integration.db")
except Exception:  # pragma: no cover - database layer unavailable
    pass


@pytest.fixture(autouse=True)
def _sandboxed_size_analyzer_logs(tmp_path, monkeypatch):
    """Resolve the Size Analyzer's project-relative resources under tmp_path."""
    from src.tools.analysis.size_analyzer import size_analyzer_config

    original = size_analyzer_config.SizeAnalyzerConfig.get_resource_path

    def get_resource_path(self, resource_name: str) -> str:
        if resource_name == "log_directory":
            return str(tmp_path / "logs" / "size_analyzer")
        return original(self, resource_name)

    monkeypatch.setattr(
        size_analyzer_config.SizeAnalyzerConfig, "get_resource_path", get_resource_path
    )


def pytest_sessionfinish(session, exitstatus):
    try:
        from src.database.database_manager import DatabaseManager

        if DatabaseManager._instance is not None:
            DatabaseManager._instance.close_all_connections()
    except Exception:  # pragma: no cover
        pass
    shutil.rmtree(_SANDBOX, ignore_errors=True)
