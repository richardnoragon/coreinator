"""Exact package-manager commands and the confirmation gate that guards them.

Every command that changes the system (update or uninstall) is built here so
that the text shown in the confirmation dialog is exactly what will run.  The
engines refuse to run a command unless its exact text was approved by the user
(``approved_commands``).  ``apt`` commands use ``sudo -n`` (non-interactive):
sudo fails immediately instead of waiting for a password nobody can type, and
the caller reports that administrator rights are needed.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

# Package names are passed as argv elements (never through a shell); reject
# anything that could be read as an option or contains whitespace/control chars.
_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+:@~/-]*$")

SUDO_PASSWORD_HINT = "a password is required"


def is_safe_package_name(name: str) -> bool:
    return bool(name) and len(name) <= 256 and bool(_SAFE_NAME.fullmatch(name))


def uninstall_argv(name: str, package_manager: str) -> Optional[list[str]]:
    """Return the argv that uninstalls ``name`` with ``package_manager``."""
    if not is_safe_package_name(name):
        return None
    commands = {
        "apt": ["sudo", "-n", "apt-get", "remove", "-y", name],
        "homebrew": ["brew", "uninstall", name],
        "chocolatey": ["choco", "uninstall", name, "-y"],
        "winget": ["winget", "uninstall", name, "--silent"],
    }
    return commands.get(package_manager)


def update_argv(name: str, source: str) -> Optional[list[str]]:
    """Return the argv that upgrades ``name`` from ``source``."""
    if not is_safe_package_name(name):
        return None
    commands = {
        "apt": ["sudo", "-n", "apt-get", "install", "--only-upgrade", "-y", name],
        "homebrew": ["brew", "upgrade", name],
        "chocolatey": ["choco", "upgrade", name, "-y"],
        "winget": [
            "winget", "upgrade", name,
            "--accept-source-agreements", "--accept-package-agreements",
        ],
    }
    return commands.get(source)


def format_argv(argv: Sequence[str]) -> str:
    return shlex.join(list(argv))


def requires_elevation(argv: Sequence[str]) -> bool:
    return bool(argv) and argv[0] == "sudo"


@dataclass
class PlannedAction:
    """One system change, described exactly as it will be executed."""

    software: str
    description: str  # exact command line or "Delete directory: <path>"
    argv: Optional[list[str]] = None
    shell_command: Optional[str] = None
    delete_path: Optional[str] = None
    needs_admin: bool = False
    warnings: list[str] = field(default_factory=list)


def plan_uninstall(software_info: Any) -> Optional[PlannedAction]:
    """Describe what uninstalling ``software_info`` will run, or None if nothing can."""
    name = getattr(software_info, "name", "")
    uninstall_string = getattr(software_info, "uninstall_string", "") or ""
    manager = getattr(software_info, "package_manager", "") or ""
    if uninstall_string:
        command = build_uninstall_string_command(uninstall_string)
        return PlannedAction(
            software=name, description=command, shell_command=command,
            warnings=["Runs the program's own uninstaller through the system shell."],
        )
    if manager and manager != "registry":
        argv = uninstall_argv(name, manager)
        if argv is None:
            return None
        return PlannedAction(
            software=name, description=format_argv(argv), argv=argv,
            needs_admin=requires_elevation(argv),
        )
    location = getattr(software_info, "install_location", "") or ""
    if location and Path(location).exists():
        return PlannedAction(
            software=name, description=f"Delete directory: {location}", delete_path=location,
            warnings=["No uninstaller is registered; the install folder will be deleted."],
        )
    return None


def plan_update(software_name: str, update_info: Any) -> Optional[PlannedAction]:
    source = getattr(update_info, "update_source", "") or ""
    name = getattr(update_info, "software_name", "") or software_name
    argv = update_argv(name, source)
    if argv is None:
        return None
    return PlannedAction(
        software=software_name, description=format_argv(argv), argv=argv,
        needs_admin=requires_elevation(argv),
    )


def build_uninstall_string_command(uninstall_string: str) -> str:
    """Normalise a registered uninstall string into the command line that runs."""
    if uninstall_string.startswith('"'):
        end_quote = uninstall_string.find('"', 1)
        if end_quote != -1:
            command = uninstall_string[1:end_quote]
            args = uninstall_string[end_quote + 1:].strip()
        else:
            command, args = uninstall_string, ""
    else:
        parts = uninstall_string.split(" ", 1)
        command = parts[0]
        args = parts[1] if len(parts) > 1 else ""
    if "/S" not in args and "/SILENT" not in args and "/quiet" not in args:
        args = (args + " /S").strip()
    return f'"{command}" {args}'.strip()


class CommandNotApproved(PermissionError):
    """Raised when a system-changing command was not confirmed by the user."""


def ensure_approved(description: str, approved: Optional[Collection[str]]) -> None:
    if not approved or description not in approved:
        raise CommandNotApproved(
            f"Not run because it was not confirmed: {description}"
        )


def run_argv(
    argv: Sequence[str],
    approved: Optional[Collection[str]],
    *,
    timeout: int = 300,
    runner: Optional[Callable[..., subprocess.CompletedProcess]] = None,
) -> subprocess.CompletedProcess:
    """Run an approved argv without a shell; stdin is closed so nothing can prompt."""
    ensure_approved(format_argv(argv), approved)
    runner = runner or subprocess.run
    return runner(
        list(argv), capture_output=True, text=True, timeout=timeout,
        stdin=subprocess.DEVNULL,
    )


def explain_failure(argv: Sequence[str], result: subprocess.CompletedProcess) -> str:
    stderr = (getattr(result, "stderr", "") or "").strip()
    if requires_elevation(argv) and SUDO_PASSWORD_HINT in stderr.lower():
        manual = format_argv([a for a in argv if a != "-n"])
        return (
            "Administrator rights are needed and sudo asked for a password, which this "
            f"window cannot provide. Run it yourself in a terminal: {manual}"
        )
    tail = stderr.splitlines()[-1] if stderr else f"exit code {result.returncode}"
    return f"{format_argv(argv)} failed: {tail}"


# --------------------------------------------------------------------------- details


def _run_query(
    argv: list[str], runner: Optional[Callable[..., Any]], timeout: int = 15
) -> Optional[str]:
    runner = runner or subprocess.run
    try:
        result = runner(argv, capture_output=True, text=True, timeout=timeout,
                        stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    if getattr(result, "returncode", 1) != 0:
        return None
    return str(getattr(result, "stdout", "") or "")


def _dir_size_mb(path: str, limit_files: int = 200_000) -> Optional[float]:
    total = 0
    count = 0
    try:
        for root, _dirs, files in os.walk(path):
            for name in files:
                count += 1
                if count > limit_files:
                    return None
                try:
                    total += os.lstat(os.path.join(root, name)).st_size
                except OSError:
                    continue
    except OSError:
        return None
    return total / (1024 * 1024)


def gather_package_details(
    software_info: Any,
    *,
    runner: Optional[Callable[..., Any]] = None,
) -> dict[str, Any]:
    """Collect read-only details for one package from its package manager.

    Returns keys ``name, version, source, size_mb, size_note, location,
    publisher, homepage, files, uninstall`` (values may be None when the
    backend cannot provide them).  Only query commands are run.
    """
    name = getattr(software_info, "name", "")
    manager = getattr(software_info, "package_manager", "") or "unknown"
    details: dict[str, Any] = {
        "name": name,
        "version": getattr(software_info, "version", "") or "unknown",
        "source": manager,
        "size_mb": getattr(software_info, "size_mb", None),
        "size_note": None,
        "location": getattr(software_info, "install_location", "") or None,
        "publisher": getattr(software_info, "publisher", "") or None,
        "homepage": None,
        "files": None,
        "uninstall": None,
    }
    if manager == "apt" and is_safe_package_name(name):
        out = _run_query(
            ["dpkg-query", "-W", "-f=${Installed-Size}\t${Maintainer}\t${Homepage}\n", name],
            runner,
        )
        if out:
            parts = out.splitlines()[0].split("\t")
            if parts and parts[0].strip().isdigit():
                details["size_mb"] = int(parts[0]) / 1024  # dpkg reports KiB
                details["size_note"] = "Installed-Size reported by dpkg"
            if len(parts) > 1 and parts[1].strip():
                details["publisher"] = parts[1].strip()
            if len(parts) > 2 and parts[2].strip():
                details["homepage"] = parts[2].strip()
        listing = _run_query(["dpkg-query", "-L", name], runner)
        if listing:
            paths = [line for line in listing.splitlines() if line.strip() and line != "/."]
            details["files"] = len(paths)
            if not details["location"]:
                bins = [p for p in paths if "/bin/" in p]
                details["location"] = bins[0] if bins else (paths[-1] if paths else None)
    elif manager == "homebrew" and is_safe_package_name(name):
        prefix = _run_query(["brew", "--prefix", name], runner)
        if prefix and prefix.strip():
            details["location"] = prefix.strip()
    if details["size_mb"] is None and details["location"] and os.path.isdir(details["location"]):
        size = _dir_size_mb(details["location"])
        if size is not None:
            details["size_mb"] = size
            details["size_note"] = "measured on disk"
    if details["size_mb"] is None:
        details["size_note"] = f"size not available from {manager}"
    plan = plan_uninstall(software_info)
    details["uninstall"] = plan.description if plan else None
    return details


def format_details(details: dict[str, Any]) -> str:
    size = details.get("size_mb")
    size_text = f"{size:.1f} MB" if isinstance(size, (int, float)) else "unknown"
    if details.get("size_note"):
        size_text += f" ({details['size_note']})"
    lines = [
        f"{details.get('name')}",
        f"  Version: {details.get('version')}",
        f"  Source: {details.get('source')}",
        f"  Size: {size_text}",
        f"  Location: {details.get('location') or 'unknown'}",
    ]
    if details.get("publisher"):
        lines.append(f"  Publisher/maintainer: {details['publisher']}")
    if details.get("homepage"):
        lines.append(f"  Homepage: {details['homepage']}")
    if details.get("files") is not None:
        lines.append(f"  Installed files: {details['files']}")
    lines.append(
        "  Uninstall would run: " + (details.get("uninstall") or "no uninstall method available")
    )
    return "\n".join(lines)
