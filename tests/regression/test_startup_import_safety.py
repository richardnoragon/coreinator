"""Startup regression checks for the ``main.py`` entry path.

These run the interpreter in a fresh subprocess so the result reflects a real
cold start, not whatever earlier tests already imported.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

#: Optional or heavy modules that must stay lazy: importing the entry point
#: may not load them.  (Tools load them on demand.)
LAZY_ON_STARTUP = (
    "fitz",
    "pymupdf",
    "PyPDF2",
    "pikepdf",
    "PIL",
    "psutil",
    "requests",
    "cryptography",
    "argon2",
    "numpy",
    "pandas",
    "sqlite3",
    "src.tabbed_hub",
    "src.tools",
    "src.database.database_manager",
    "scripts.maintenance.standalone_database_manager",
    "src.gui.tool_catalogue",
)

#: Generous cold-import budget for ``import main`` (seconds).  The measured
#: value is ~0.1 s; the budget only catches order-of-magnitude regressions
#: such as an eager database or PDF initialisation.
IMPORT_BUDGET_SECONDS = 5.0

_BLOCK_QT = textwrap.dedent(
    """
    import sys
    class _BlockQt:
        def find_spec(self, name, path=None, target=None):
            if name == "PyQt5" or name.startswith("PyQt5."):
                raise ImportError("PyQt5 blocked for headless regression test")
            return None
    sys.meta_path.insert(0, _BlockQt())
    """
)


def _run(code: str, *, env_extra=None, timeout=120):
    from tests.regression.conftest import SANDBOX_CWD, sandbox_env

    env = sandbox_env(env_extra)
    completed = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(SANDBOX_CWD),
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )
    return completed


def _json_tail(completed):
    assert completed.returncode == 0, completed.stderr[-4000:]
    lines = [line for line in completed.stdout.splitlines() if line.startswith("{")]
    assert lines, completed.stdout[-2000:]
    return json.loads(lines[-1])


def test_main_import_is_lazy_and_fast():
    code = textwrap.dedent(
        f"""
        import json, sys, time
        start = time.perf_counter()
        import main
        elapsed = time.perf_counter() - start
        lazy = {LAZY_ON_STARTUP!r}
        loaded = [name for name in lazy if name in sys.modules]
        print(json.dumps({{"elapsed": elapsed, "loaded": loaded,
                          "has_window": hasattr(main, "RFUMainWindow"),
                          "db_attempted": main._DATABASE_INITIALIZATION_ATTEMPTED}}))
        """
    )
    result = _json_tail(_run(code))
    assert result["loaded"] == [], f"Imported eagerly at startup: {result['loaded']}"
    assert result["has_window"] is True
    assert result["db_attempted"] is False
    assert result["elapsed"] < IMPORT_BUDGET_SECONDS


def test_main_import_degrades_without_pyqt5():
    code = _BLOCK_QT + textwrap.dedent(
        """
        import json
        import main
        print(json.dumps({"has_window": hasattr(main, "RFUMainWindow"),
                          "has_db_helper": hasattr(main, "ensure_database_initialized")}))
        """
    )
    completed = _run(code)
    result = _json_tail(completed)
    assert result == {"has_window": False, "has_db_helper": True}
    assert "import deferred because PyQt5 is unavailable" in completed.stdout


HEADLESS_SAFE_MODULES = (
    "src.core.runtime_env",
    "src.core.services",
    "src.core.legacy_imports",
    "src.core.compatibility",
    "src.core.constants",
    "src.core.tool_inventory",
    "src.core.tool_manifest",
    "src.core.tool_lifecycle",
    "src.core.audit_trail",
    "src.core.observability",
    "src.core.operations",
    "src.core.error_codes",
    "src.core.error_handler",
    "src.core.application_state",
    "src.core.workflows",
    "src.core.tool_plugins",
    "src.core.plugin_contracts",
    "src.core.tool_handoffs",
    "src.core.preferences.manager",
    "src.config.config_manager",
    "src.log_manager",
    "src.database.database_manager",
    "src.gui.telemetry",
)


def test_shared_services_import_without_pyqt5():
    code = _BLOCK_QT + textwrap.dedent(
        f"""
        import importlib, json
        failures = {{}}
        for name in {HEADLESS_SAFE_MODULES!r}:
            try:
                importlib.import_module(name)
            except Exception as exc:
                failures[name] = f"{{type(exc).__name__}}: {{exc}}"
        print(json.dumps(failures))
        """
    )
    failures = _json_tail(_run(code))
    assert failures == {}, failures


def test_declared_qt_free_services_resolve_without_pyqt5():
    code = _BLOCK_QT + textwrap.dedent(
        """
        import json
        from src.core.services import get_service, iter_services
        failures = {}
        for spec in iter_services():
            if spec.requires_qt:
                continue
            try:
                get_service(spec.name)
            except Exception as exc:
                failures[spec.name] = f"{type(exc).__name__}: {exc}"
        print(json.dumps(failures))
        """
    )
    assert _json_tail(_run(code)) == {}


def test_importing_shared_services_does_not_rewire_interpreter_state():
    code = textwrap.dedent(
        """
        import json, sys
        before = sys.excepthook
        import main
        import src.gui
        import src.core.error_handler as handler
        print(json.dumps({"unchanged": sys.excepthook is before,
                          "installed": handler.exception_hook_installed()}))
        """
    )
    assert _json_tail(_run(code)) == {"unchanged": True, "installed": False}


def test_install_exception_hook_is_explicit_and_reversible():
    # ``src.core.error_handler`` is also a lazily exported *instance* on the
    # ``src.core`` package, so import the module explicitly.
    import importlib

    module = importlib.import_module("src.core.error_handler")

    original = sys.excepthook
    try:
        handler = module.install_exception_hook()
        assert sys.excepthook == handler.handle_exception
        assert module.exception_hook_installed() is True
        module.uninstall_exception_hook()
        assert sys.excepthook is sys.__excepthook__
    finally:
        sys.excepthook = original


def test_no_module_is_loaded_under_two_names_after_hub_startup():
    code = textwrap.dedent(
        """
        import json
        from PyQt5.QtWidgets import QApplication
        app = (QApplication.instance() or QApplication([]))
        import main
        import src.tabbed_hub
        import src.gui.settings_dialog
        import src.gui.common.standard_window
        from src.tabbed_hub import RFUHub
        hub = RFUHub()
        from src.core.legacy_imports import duplicate_module_identities
        print(json.dumps(duplicate_module_identities()))
        hub.close()
        """
    )
    assert _json_tail(_run(code, timeout=180)) == {}


@pytest.mark.parametrize(
    "environ, expected",
    [
        ({}, False),
        ({"QT_QPA_PLATFORM": "offscreen"}, True),
        ({"QT_QPA_PLATFORM": "minimal:foo"}, True),
        ({"QT_QPA_PLATFORM": "xcb"}, False),
        ({"PYTEST_CURRENT_TEST": "x"}, True),
        ({"CI": "true"}, True),
        ({"CORE_INATOR_HEADLESS": "1"}, True),
        ({"COREINATOR_HEADLESS": "1"}, True),
        ({"COREINATOR_HEADLESS": "0", "CORE_INATOR_HEADLESS": "1"}, False),
        ({"COREINATOR_HEADLESS": "1", "CORE_INATOR_HEADLESS": "0"}, True),
        ({"CORE_INATOR_HEADLESS": "0", "QT_QPA_PLATFORM": "offscreen"}, False),
    ],
)
def test_headless_detection(environ, expected):
    from src.core.runtime_env import interactive_dialogs_allowed, is_headless

    assert is_headless(environ) is expected
    assert interactive_dialogs_allowed(environ) is (not expected)


def test_error_dialogs_never_block_headless_runs(monkeypatch, qapp):
    # ``src.core.error_handler`` is also a lazily exported *instance* on the
    # ``src.core`` package, so import the module explicitly.
    import importlib

    module = importlib.import_module("src.core.error_handler")

    handler = module.ErrorHandler()

    class ExplodingDialog:
        def exec_(self):  # pragma: no cover - failure path
            raise AssertionError("modal dialog executed in headless mode")

    monkeypatch.setenv("CORE_INATOR_HEADLESS", "1")
    handler._exec_dialog(ExplodingDialog())
    handler.handle_exception(RuntimeError, RuntimeError("boom"), None)


def test_hub_construction_keeps_tool_modules_and_pdf_stack_lazy():
    code = textwrap.dedent(
        """
        import json, sys
        from PyQt5.QtWidgets import QApplication
        app = (QApplication.instance() or QApplication([]))
        import main
        from src.tabbed_hub import RFUHub
        hub = RFUHub()
        heavy = ("fitz", "pymupdf", "PyPDF2", "pikepdf", "PIL", "psutil", "requests",
                 "numpy", "pandas", "docx", "openpyxl")
        print(json.dumps({
            "tool_modules": sorted(m for m in sys.modules if m.startswith("src.tools")),
            "heavy": [m for m in heavy if m in sys.modules],
        }))
        hub.close()
        """
    )
    result = _json_tail(_run(code, timeout=180))
    assert result == {"tool_modules": [], "heavy": []}


def test_shared_modal_auto_rejects_when_headless(qapp, monkeypatch):
    """Tool code calling Modal(...).exec_() must not hang automated runs."""

    from PyQt5.QtWidgets import QDialog

    from src.gui.components.modal import ConfirmationModal, Modal

    monkeypatch.setenv("CORE_INATOR_HEADLESS", "1")
    assert Modal("Title", "Body", ["OK"]).exec_() == QDialog.Rejected
    assert Modal("Title", "Body", ["OK"]).exec() == QDialog.Rejected
    confirmation = ConfirmationModal("Delete", "Delete everything?")
    assert confirmation.exec_() == QDialog.Rejected  # destructive action declined
