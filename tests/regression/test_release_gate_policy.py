"""Required quality tools must be checked in the execution environment."""

import pytest
from coreinator import release_check


@pytest.mark.parametrize(("name", "module"), [("Linting", "ruff"), ("Type checking", "mypy")])
def test_missing_quality_tool_fails_gate(monkeypatch, name, module):
    calls = []
    def unavailable(tool, executable):
        calls.append((tool, executable))
        return False
    monkeypatch.setattr(release_check, "_check_tool_available", unavailable)
    result = release_check._execute_check(name, ["/project/python", "-m", module, "src"])
    assert result["status"] == "FAIL"
    assert calls == [(module, "/project/python")]


def test_tool_probe_uses_selected_interpreter(monkeypatch):
    calls = []
    def run(command):
        calls.append(command)
        return (0, "", "")
    monkeypatch.setattr(release_check, "_run_command", run)
    assert release_check._check_tool_available("ruff", "/project/python")
    assert calls[0][0] == "/project/python"
