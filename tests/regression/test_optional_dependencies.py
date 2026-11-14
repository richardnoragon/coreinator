"""Optional-dependency smoke tests: missing, disabled and partial installs.

Optional libraries (PDF engines, imaging, crypto, system probes, network
helpers) must degrade gracefully: startup and the hub keep working, and a
tool that needs a missing library reports itself unavailable instead of
crashing the hub.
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

OPTIONAL_LIBRARIES = (
    "fitz",
    "pymupdf",
    "PyPDF2",
    "pikepdf",
    "PIL",
    "psutil",
    "requests",
    "cryptography",
    "argon2",
    "docx",
    "openpyxl",
    "mutagen",
    "piexif",
    "py7zr",
)


class _Hub:
    """Minimal stand-in for a hub layout (records status messages)."""

    def __init__(self):
        self.messages = []
        self._catalogue_windows = {}

    def _update_status_bar(self, message):
        self.messages.append(message)


def test_describe_tool_import_failure_names_the_missing_dependency(monkeypatch):
    from src.core.tool_lifecycle import describe_tool_import_failure

    fake = "src._regression_fake_tool"
    monkeypatch.setitem(sys.modules, "definitely_missing_optional_lib", None)
    source = "import definitely_missing_optional_lib\nclass FakeTool: pass\n"

    import importlib.abc
    import importlib.util

    class _Loader(importlib.abc.Loader):
        def create_module(self, spec):
            return None

        def exec_module(self, module):
            exec(compile(source, "<fake>", "exec"), module.__dict__)

    class _Finder(importlib.abc.MetaPathFinder):
        def find_spec(self, name, path=None, target=None):
            if name == fake:
                return importlib.util.spec_from_loader(name, _Loader())
            return None

    finder = _Finder()
    sys.meta_path.insert(0, finder)
    try:
        reason = describe_tool_import_failure(fake, "FakeTool")
    finally:
        sys.meta_path.remove(finder)
        sys.modules.pop(fake, None)
    assert "definitely_missing_optional_lib" in reason


def test_describe_tool_import_failure_reports_missing_class_and_module():
    from src.core.tool_lifecycle import describe_tool_import_failure

    assert "has no attribute" in describe_tool_import_failure("src.core.runtime_env", "Nope")
    assert "not found" in describe_tool_import_failure("definitely.missing.module", "X")


def test_resolver_swallows_non_import_errors(monkeypatch):
    from src.core import tool_lifecycle

    def boom(*_args):
        raise RuntimeError("tool module crashed during import")

    monkeypatch.setattr(tool_lifecycle, "_import_direct", boom)
    monkeypatch.setattr(tool_lifecycle, "_import_absolute", boom)
    assert tool_lifecycle.resolve_tool_class("src.anything", "Anything") is None


def test_unavailable_tool_returns_false_and_records_reason(qapp, monkeypatch):
    from src.gui import tool_catalogue

    monkeypatch.setattr(tool_catalogue, "resolve_tool_class", lambda *_: None)
    monkeypatch.setattr(
        tool_catalogue, "describe_tool_import_failure", lambda *_: "missing dependency 'PyPDF2'"
    )
    hub = _Hub()
    assert tool_catalogue.launch_registered_tool(hub, "pdf-page-administration") is False
    assert hub._last_tool_unavailable["tool_id"] == "pdf-page-administration"
    assert "PyPDF2" in hub._last_tool_unavailable["reason"]
    assert hub._catalogue_windows == {}


def test_unknown_tool_is_not_launched(qapp):
    from src.gui.tool_catalogue import launch_registered_tool

    assert launch_registered_tool(_Hub(), "no-such-tool") is False


def test_notify_tool_unavailable_is_non_blocking_when_headless(qapp, monkeypatch):
    from src.gui import tool_catalogue

    monkeypatch.setenv("CORE_INATOR_HEADLESS", "1")
    hub = _Hub()
    hub._last_tool_unavailable = {"tool_id": "pdf-page-administration",
                                  "display_name": "Page Administration",
                                  "reason": "missing dependency 'PyPDF2'"}
    status = tool_catalogue.notify_tool_unavailable(hub, "pdf-page-administration")
    assert "PyPDF2" in status
    assert hub.messages == [status]


def test_hub_launch_tool_degrades_instead_of_raising(qapp, monkeypatch):
    from src.gui import tool_catalogue
    from src.tabbed_hub import RFUHub

    monkeypatch.setenv("CORE_INATOR_HEADLESS", "1")
    monkeypatch.setattr(tool_catalogue, "resolve_tool_class", lambda *_: None)
    hub = RFUHub()
    try:
        assert hub.launch_tool("pdf-page-administration") is False
        assert hub.open_size_analyzer() is False  # legacy launcher, same path
    finally:
        hub.close()


@pytest.mark.parametrize("blocked", [OPTIONAL_LIBRARIES], ids=["all-optional-missing"])
def test_hub_starts_with_optional_libraries_missing(blocked):
    """Partial install: the hub starts and lists tools with every optional lib absent."""

    code = textwrap.dedent(
        f"""
        import json, sys
        for name in {blocked!r}:
            sys.modules[name] = None
        from PyQt5.QtWidgets import QApplication
        app = (QApplication.instance() or QApplication([]))
        import main
        from src.tabbed_hub import RFUHub
        from src.gui.tool_catalogue import launch_registered_tool
        hub = RFUHub()
        tools = hub.get_available_tools()
        results = {{}}
        for tool_id in ("pdf-page-administration", "encrypt-decrypt", "process-monitor"):
            try:
                results[tool_id] = launch_registered_tool(hub, tool_id)
            except Exception as exc:
                results[tool_id] = f"raised {{type(exc).__name__}}: {{exc}}"
        print(json.dumps({{"tool_count": len(tools), "results": results}}))
        for window in list(hub._catalogue_windows.values()):
            window.close()
        hub.close()
        """
    )
    from tests.regression.conftest import SANDBOX_CWD, sandbox_env

    completed = subprocess.run([sys.executable, "-c", code], cwd=str(SANDBOX_CWD),
                               env=sandbox_env(),
                               capture_output=True, text=True, timeout=180)
    assert completed.returncode == 0, completed.stderr[-4000:]
    payload = json.loads([line for line in completed.stdout.splitlines() if line.startswith("{")][-1])
    assert payload["tool_count"] >= 30
    for tool_id, outcome in payload["results"].items():
        assert isinstance(outcome, bool), f"{tool_id}: {outcome}"


def test_encryption_logic_round_trip_accepts_enc_extension(tmp_path):
    from cryptography.fernet import Fernet
    from src.tools.security.core.encryption_logic import EncryptionLogic

    source = tmp_path / "secret.txt"
    source.write_text("top secret", encoding="utf-8")
    key = Fernet.generate_key()
    logic = EncryptionLogic()

    encrypted_path = tmp_path / "secret.enc"
    assert logic.encrypt_file(str(source), key, output_path=str(encrypted_path)) is True
    restored_path = tmp_path / "restored.txt"
    assert logic.decrypt_file(str(encrypted_path), key, output_path=str(restored_path)) is True
    assert restored_path.read_text(encoding="utf-8") == "top secret"


def test_security_preferences_launcher_uses_manifest_route(monkeypatch):
    from src.tabbed_hub import RFUHub

    hub = RFUHub()
    calls = []

    def fake_launch_tool(name, *args, **kwargs):
        calls.append((name, args, kwargs))
        return True

    monkeypatch.setattr(hub, "launch_tool", fake_launch_tool)
    try:
        assert hub.open_security_preferences() is True
        assert calls == [("security-preferences", (), {})]
    finally:
        hub.close()
