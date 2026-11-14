"""Tests for the project-level quality gate runner."""

import subprocess
import sys
from pathlib import Path

from scripts.quality.run_quality_gates import build_pytest_command


def test_build_pytest_command_includes_coverage_gate():
    command = build_pytest_command(["tests/unit/core"], 82)

    assert command[:5] == [sys.executable, "-m", "pytest", "-p", "pytest_cov"]
    assert "tests/unit/core" in command
    assert "--cov=src" in command
    assert "--cov-report=xml" in command
    assert "--cov-fail-under=82" in command


def test_quality_gate_runner_is_invocable():
    result = subprocess.run(
        [sys.executable, "scripts/quality/run_quality_gates.py", "--help"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parents[2],
        env={**__import__("os").environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
    )
    assert result.returncode == 0
    assert "--coverage-threshold" in result.stdout
