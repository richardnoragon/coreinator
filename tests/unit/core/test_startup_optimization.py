"""Regression tests for startup-path optimization."""

import importlib
import sys
import types


def test_database_manager_not_loaded_during_module_import(monkeypatch):
    """The database should not initialize at import time."""

    fake_module = types.ModuleType("scripts.maintenance.standalone_database_manager")
    calls = {"count": 0}

    def fake_get_database_manager():
        calls["count"] += 1
        class FakeManager:
            def get_database_info(self):
                return {"database_file": "/tmp/test.db"}
        return FakeManager()

    fake_module.get_database_manager = fake_get_database_manager
    monkeypatch.setitem(sys.modules, "scripts.maintenance.standalone_database_manager", fake_module)
    sys.modules.pop("main", None)

    module = importlib.import_module("main")

    assert calls["count"] == 0, "Database manager should be lazy-loaded, not imported at startup"
    assert hasattr(module, "ensure_database_initialized")
