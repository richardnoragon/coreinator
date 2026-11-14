"""The local release gate (``coreinator.release_check``).

The subprocess runner is replaced by a recorder so the gate's composition,
aggregation and reporting are checked without running the whole suite
(the real checks run in CI / ``python -m coreinator.release_check``).
"""

import json

import pytest

from coreinator import release_check

EXPECTED_CHECKS = [
    "Acceptance baseline",
    "Candidate build validation",
    "Architecture checks",
    "Startup and integration regression",
    "Full test suite",
    "Linting",
    "Type checking",
    "Packaging checks",
]


@pytest.fixture
def commands(monkeypatch):
    """Record every command; ``failing`` holds substrings that make one fail."""

    recorded = []
    failing = set()

    def fake_run(args, *, cwd=None):
        recorded.append(list(args))
        joined = " ".join(args)
        if any(marker in joined for marker in failing):
            return 1, "", "boom"
        return 0, "ok", ""

    monkeypatch.setattr(release_check, "_run_command", fake_run)
    return recorded, failing


def test_gate_runs_every_required_check(commands):
    recorded, _failing = commands

    result = release_check.run_release_checks()

    assert [check["name"] for check in result["checks"]] == EXPECTED_CHECKS
    assert result["status"] == "PASS"
    assert (result["checks_passed"], result["checks_failed"], result["checks_skipped"]) == (len(EXPECTED_CHECKS), 0, 0)
    joined = [" ".join(command) for command in recorded]
    assert any("pytest tests/acceptance" in command for command in joined)
    assert any("pytest tests/regression" in command for command in joined)
    assert any("ruff check src" in command for command in joined)
    assert any("mypy src" in command for command in joined)
    full_suite = [command for command in joined if "pytest tests -q" in command]
    assert full_suite and "--ignore=tests/regression" in full_suite[0]


def test_failed_check_fails_the_gate(commands):
    _recorded, failing = commands
    failing.add("pytest tests/regression")

    result = release_check.run_release_checks()

    assert result["status"] == "FAIL"
    assert result["checks_failed"] == 1
    failed = [check for check in result["checks"] if check["status"] == "FAIL"]
    assert [check["name"] for check in failed] == ["Startup and integration regression"]
    assert failed[0]["reason"] == "Required release check failed"
    assert failed[0]["stderr"] == "boom"


def test_missing_release_tool_is_a_failure(commands):
    _recorded, failing = commands
    failing.add("find_spec('mypy')")

    result = release_check.run_release_checks()

    type_check = next(check for check in result["checks"] if check["name"] == "Type checking")
    assert type_check["status"] == "FAIL"
    assert "mypy is not installed" in type_check["reason"]
    assert result["status"] == "FAIL"


def test_check_environment_is_headless(monkeypatch):
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    monkeypatch.delenv("CORE_INATOR_HEADLESS", raising=False)

    env = release_check._check_environment()

    assert env["QT_QPA_PLATFORM"] == "offscreen"
    assert env["CORE_INATOR_HEADLESS"] == "1"


def test_gate_uses_callers_interpreter_even_with_project_venv(monkeypatch, tmp_path, commands):
    project_python = tmp_path / ".venv" / "bin" / "python"
    project_python.parent.mkdir(parents=True)
    project_python.touch()
    monkeypatch.setattr(release_check, "ROOT", tmp_path)
    monkeypatch.setattr(release_check.sys, "executable", "/isolated/bin/python")

    release_check.run_release_checks()

    recorded, _ = commands
    assert recorded
    assert all(command[0] == "/isolated/bin/python" for command in recorded)


def test_main_writes_json_report(commands, tmp_path, monkeypatch, capsys):
    report = tmp_path / "reports" / "release.json"
    monkeypatch.setattr("sys.argv", ["release_check", "--json", "--report", str(report)])

    exit_code = release_check.main()

    assert exit_code == 0
    printed = json.loads(capsys.readouterr().out)
    stored = json.loads(report.read_text(encoding="utf-8"))
    assert printed == stored
    assert stored["status"] == "PASS"
    assert len(stored["checks"]) == len(EXPECTED_CHECKS)


def test_main_summary_reports_failures(commands, monkeypatch, capsys):
    _recorded, failing = commands
    failing.add("pip check")
    monkeypatch.setattr("sys.argv", ["release_check"])

    exit_code = release_check.main()

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "Release Status: FAIL" in output
    assert "[FAIL]" in output and "Packaging checks" in output
