"""Local release gate for coreinator.

This is intentionally lightweight and developer-friendly: it runs the same checks
that matter before a release candidate without forcing full CI setup while the
project is still evolving.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent


def _check_environment() -> dict[str, str]:
    """Environment for check subprocesses: deterministic and non-interactive.

    Tool windows render offscreen (unless the caller chose a platform) and
    shared services never open blocking modal dialogs during the gate.
    """

    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    env.setdefault("COREINATOR_HEADLESS", env.get("CORE_INATOR_HEADLESS", "1"))
    env.setdefault("CORE_INATOR_HEADLESS", env["COREINATOR_HEADLESS"])
    return env


def _run_command(args: list[str], *, cwd: Path | None = None) -> tuple[int, str, str]:
    completed = subprocess.run(
        args,
        cwd=str(cwd or ROOT),
        capture_output=True,
        text=True,
        env=_check_environment(),
    )
    return completed.returncode, completed.stdout.strip(), completed.stderr.strip()


def _check_tool_available(module_name: str, python_executable: str) -> bool:
    code = f"import importlib.util; import sys; sys.exit(0 if importlib.util.find_spec({module_name!r}) else 1)"
    return _run_command([python_executable, "-c", code])[0] == 0


def _execute_check(name: str, command: list[str], *, required: bool = True) -> dict[str, Any]:
    if not command:
        return {"name": name, "status": "SKIP", "reason": "no command defined"}

    result = {"name": name, "status": "PASS", "command": command}
    if name == "Linting" and not _check_tool_available("ruff", command[0]):
        return {"name": name, "status": "FAIL", "reason": "Required release tool ruff is not installed"}
    if name == "Type checking" and not _check_tool_available("mypy", command[0]):
        return {"name": name, "status": "FAIL", "reason": "Required release tool mypy is not installed"}

    returncode, stdout, stderr = _run_command(command)
    result["returncode"] = returncode
    result["stdout"] = stdout
    result["stderr"] = stderr
    if returncode != 0:
        result["status"] = "FAIL"
        if required:
            result["reason"] = "Required release check failed"
    return result


def _default_python_executable() -> str:
    # Honour the interpreter chosen by the caller, including clean CI environments.
    # The shell wrapper selects the project .venv for local convenience.
    return sys.executable


def run_release_checks() -> dict[str, Any]:
    python_executable = _default_python_executable()
    checks = [
        _execute_check(
            "Acceptance baseline",
            [python_executable, "-m", "pytest", "tests/acceptance", "-q", "-p", "no:randomly"],
        ),
        _execute_check(
            "Candidate build validation",
            [python_executable, "-m", "pytest", "tests/validation/test_release_candidate_gate.py", "-q"],
        ),
        _execute_check(
            "Architecture checks",
            [python_executable, "-m", "pytest", "tests/unit/core/test_tool_lifecycle.py", "-q"],
        ),
        _execute_check(
            "Startup and integration regression",
            [python_executable, "-m", "pytest", "tests/regression", "-q", "-p", "no:randomly"],
        ),
        _execute_check(
            "Full test suite",
            [
                python_executable, "-m", "pytest", "tests", "-q", "-p", "no:randomly",
                "--ignore=tests/acceptance", "--ignore=tests/regression",
            ],
        ),
        _execute_check(
            "Linting",
            [python_executable, "-m", "ruff", "check", "src"],
        ),
        _execute_check(
            "Type checking",
            [python_executable, "-m", "mypy", "src"],
        ),
        _execute_check(
            "Packaging checks",
            [python_executable, "-m", "pip", "check"],
        ),
    ]

    passed = sum(1 for check in checks if check["status"] == "PASS")
    failed = sum(1 for check in checks if check["status"] == "FAIL")
    skipped = sum(1 for check in checks if check["status"] == "SKIP")
    overall = "PASS" if failed == 0 else "FAIL"

    return {
        "status": overall,
        "checks_passed": passed,
        "checks_failed": failed,
        "checks_skipped": skipped,
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the coreinator local release checks.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output instead of human summary")
    parser.add_argument(
        "--report",
        metavar="PATH",
        help="Also write the full machine-readable result (JSON) to PATH",
    )
    args = parser.parse_args()

    result = run_release_checks()
    if args.report:
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["status"] == "PASS" else 1

    print(f"Release Status: {result['status']}")
    print(f"{result['checks_passed']} checks passed")
    print(f"{result['checks_failed']} checks failed")
    if result["checks_skipped"]:
        print(f"{result['checks_skipped']} checks skipped")
    print()

    for check in result["checks"]:
        status = check.get("status", "UNKNOWN")
        padding = " " * (18 - min(len(status), 18))
        print(f"[{status}]{padding} {check['name']}")
        if status == "FAIL":
            reason = check.get("reason", "Check failed")
            print(f"  -> {reason}")
        elif status == "SKIP":
            print(f"  -> {check.get('reason', 'Skipped because it was unavailable')}")

    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
