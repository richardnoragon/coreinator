import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

try:  # pragma: no cover - compatibility shim for pytest-lazy-fixture
    from _pytest.python import CallSpec2
except Exception:  # pragma: no cover - best effort import guard
    CallSpec2 = None
else:
    if not hasattr(CallSpec2, "funcargs"):

        def _get_funcargs(self):
            return getattr(self, "_lazy_fixture_funcargs", {})

        def _set_funcargs(self, value):
            setattr(self, "_lazy_fixture_funcargs", value or {})

        CallSpec2.funcargs = property(_get_funcargs, _set_funcargs)

try:
    from PyQt5.QtWidgets import QApplication  # type: ignore
except ModuleNotFoundError:  # pragma: no cover - fallback for headless envs
    from tests._stubs.pyqt5 import install_pyqt5_stubs

    install_pyqt5_stubs()
    from PyQt5.QtWidgets import QApplication  # type: ignore

# PyQt5 aborts the whole interpreter when an exception escapes a Qt slot while
# sys.excepthook is the interpreter default.  The application installs its
# own hook explicitly at startup (src.core.error_handler.install_exception_hook);
# importing the handler no longer does so.  For test runs, report such
# exceptions instead of aborting the session.
import traceback as _traceback


def _report_unhandled_exception(exc_type, exc_value, exc_tb):
    _traceback.print_exception(exc_type, exc_value, exc_tb)


if sys.excepthook is sys.__excepthook__:
    sys.excepthook = _report_unhandled_exception

# Add the project root to Python path
test_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(test_dir)
sys.path.insert(0, project_root)


@pytest.fixture(scope="session")
def qapp():
    """
    Fixture for PyQt5 QApplication instance.

    Provides a single QApplication instance for the entire test session.
    Required for any PyQt5 GUI testing.

    Yields:
        QApplication: The application instance
    """
    app = QApplication.instance()
    if app is None:
        app = (QApplication.instance() or QApplication([]))
    yield app
    # Note: QApplication cleanup is handled automatically


@pytest.fixture(autouse=True)
def close_test_windows(qapp):
    """Close newly created tool windows even when assertions fail."""
    existing = set(qapp.topLevelWidgets())
    yield
    for widget in qapp.topLevelWidgets():
        if widget not in existing:
            try:
                widget.close()
            except RuntimeError:  # The native widget may already be deleted.
                pass
    qapp.processEvents()


@pytest.fixture
def test_config_dir(tmp_path):
    """
    Fixture providing a temporary configuration directory for tests.

    Args:
        tmp_path: pytest's temporary path fixture

    Returns:
        Path: Path to temporary config directory
    """
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    return config_dir


@pytest.fixture
def mock_rfu_config(test_config_dir, monkeypatch):
    """
    Fixture that mocks the coreinator configuration directory.

    This ensures tests don't modify the actual user configuration.

    Args:
        test_config_dir: Temporary config directory fixture
        monkeypatch: pytest's monkeypatch fixture

    Returns:
        Path: Path to the mocked config directory
    """
    # Mock config directory path in config_manager
    monkeypatch.setenv("RFU_CONFIG_DIR", str(test_config_dir))
    return test_config_dir


# Importing parts of ``src`` (e.g. ``src.gui.themes``) opens the configuration
# and the SQLite database at import time.  For the top-level test modules in
# ``tests/`` (and the few sibling directories without their own conftest) the
# process-wide state is pointed at a throw-away sandbox before such a module is
# imported, mirroring tests/regression/conftest.py and tests/acceptance/conftest.py.
_SANDBOXED_TEST_DIRS = {
    Path(test_dir),
    Path(test_dir) / "phase5_comprehensive",
    Path(test_dir) / "performance",
    Path(test_dir) / "cross_platform",
}
_session_sandbox: Path | None = None


def _ensure_session_sandbox() -> None:
    global _session_sandbox
    if _session_sandbox is not None:
        return
    _session_sandbox = Path(tempfile.mkdtemp(prefix="coreinator-tests-"))
    config_dir = _session_sandbox / "config"
    config_dir.mkdir()
    source_config = Path(project_root) / "config" / "rfu_config.json"
    if source_config.exists():
        shutil.copy2(source_config, config_dir / "rfu_config.json")
    os.environ.setdefault("RFU_CONFIG_DIR", str(config_dir))
    try:
        from src.database.database_manager import DatabaseManager

        if DatabaseManager._instance is None:
            DatabaseManager(_session_sandbox / "tests.db")
    except Exception:  # pragma: no cover - database layer unavailable
        pass


def pytest_collectstart(collector):
    path = getattr(collector, "path", None)
    if isinstance(collector, pytest.Module) and path is not None:
        if Path(test_dir) in Path(path).parents:
            _ensure_session_sandbox()


def pytest_sessionfinish(session, exitstatus):
    if _session_sandbox is None:
        return
    try:
        from src.database.database_manager import DatabaseManager

        if DatabaseManager._instance is not None:
            DatabaseManager._instance.close_all_connections()
    except Exception:  # pragma: no cover
        pass
    shutil.rmtree(_session_sandbox, ignore_errors=True)


@pytest.fixture
def isolated_app_state(tmp_path, monkeypatch):
    """Run a test against throw-away user locations and fresh app singletons.

    Opt-in (``pytest.mark.usefixtures("isolated_app_state")``).  Points HOME,
    the platform config/data variables and ``RFU_CONFIG_DIR`` at ``tmp_path``,
    makes ``tmp_path / "cwd"`` the working directory (the app resolves
    ``config/``, ``data/`` and ``logs/`` relative to it) and swaps the
    configuration and database singletons for fresh instances rooted in
    ``tmp_path``.  Everything is restored when the test ends.

    Returns:
        Path: the sandbox root (``tmp_path``)
    """
    home = tmp_path / "home"
    home.mkdir()
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("APPDATA", str(home / "AppData" / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(home / ".local" / "share"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(home / ".cache"))
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    monkeypatch.setenv("RFU_CONFIG_DIR", str(config_dir))
    workdir = tmp_path / "cwd"
    workdir.mkdir()
    monkeypatch.chdir(workdir)

    from src.config import config_manager as config_module
    from src.core import enhanced_config_manager as enhanced_module
    from src.database import database_manager as database_module

    monkeypatch.setattr(config_module.ConfigManager, "_instance", None)
    monkeypatch.setattr(config_module, "_config_manager", None)
    monkeypatch.setattr(enhanced_module.EnhancedConfigManager, "_instance", None)
    monkeypatch.setattr(database_module.DatabaseManager, "_instance", None)
    database = database_module.DatabaseManager(tmp_path / "data" / "test.db")
    try:
        yield tmp_path
    finally:
        database.close_all_connections()


def pytest_configure(config):
    """Register custom markers for strict-marker runs."""

    for name, description in (
        ("unit", "Unit tests"),
        ("integration", "Integration tests"),
        ("identity", "Identity workflow integration tests"),
        ("contract", "Contract-level API compatibility tests"),
        ("performance", "Performance envelope validation tests"),
        ("cli", "CLI workflow coverage"),
        ("smoke", "Smoke tests"),
        ("slow", "Tests that take a long time to run"),
        ("gui", "Tests that require GUI components"),
        ("pdf", "Tests that work with PDF files"),
        ("validation", "Validation tests"),  # HP-04: Added for auth tests
    ):
        config.addinivalue_line("markers", f"{name}: {description}")
