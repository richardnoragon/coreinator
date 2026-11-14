"""Security self-check, plus re-exports of the shared security preferences.

The preferences themselves (and their readers) live in
:mod:`src.core.security_preferences` so other tool families can read them.
"""

from __future__ import annotations

import importlib
import logging
import os
import stat
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.core.preferences.contracts import PreferenceStorage
from src.core.security_preferences import (
    DEFAULT_SECURE_DELETE_METHOD,
    IDLE_MINUTES_RANGE,
    IDLE_SECTION,
    SECURE_DELETE_METHODS,
    SECURITY_PREFERENCES,
    TEMP_AGE_RANGE,
    app_config,
    apply_secure_delete_defaults,
    default_preferences,
    load_idle_settings,
    load_preferences,
    preference_storage,
    privacy_temp_min_age_hours,
    save_idle_settings,
    save_preferences,
    validate_preferences,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------- self-check

PASS, WARN, FAIL, SKIP = "Pass", "Warning", "Fail", "Skipped"


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: str
    detail: str


def _mode_check(name: str, path: Path | None, *, what: str, private: bool) -> CheckResult:
    if path is None:
        return CheckResult(name, WARN, f"The {what} location is unknown")
    if not path.exists():
        return CheckResult(name, WARN, f"{path} does not exist yet")
    if os.name != "posix":
        return CheckResult(name, SKIP, f"{path}: POSIX permission bits do not apply on this platform")
    mode = stat.S_IMODE(path.stat().st_mode)
    text = f"{path} (mode {mode:04o})"
    if mode & stat.S_IWOTH:
        return CheckResult(name, FAIL, f"{text} is writable by every user")
    if mode & stat.S_IWGRP:
        return CheckResult(name, WARN, f"{text} is writable by its group")
    if private and mode & stat.S_IROTH:
        return CheckResult(name, WARN, f"{text} is readable by every user")
    return CheckResult(name, PASS, f"{text} is not writable by other users")


def check_config_dir(config: Any = None) -> CheckResult:
    try:
        config = config or app_config()
        directory = Path(config.config_dir)
    except Exception as exc:  # report, never raise
        logger.debug("Config location unavailable", exc_info=True)
        return CheckResult("Configuration folder permissions", FAIL, f"Not available: {exc}")
    return _mode_check("Configuration folder permissions", directory, what="configuration folder",
                       private=False)


def check_database_file(db_path: Path | None = None) -> CheckResult:
    if db_path is None:
        try:
            from src.database.database_manager import get_database_manager

            db_path = Path(get_database_manager().db_file)
        except Exception as exc:  # report, never raise
            logger.debug("Database location unavailable", exc_info=True)
            return CheckResult("Database file permissions", FAIL, f"Not available: {exc}")
    return _mode_check("Database file permissions", db_path, what="database", private=True)


def check_cryptography() -> CheckResult:
    name = "Cryptography backend"
    try:
        crypto = importlib.import_module("cryptography")
        fernet_module = importlib.import_module("cryptography.fernet")
    except ImportError as exc:
        return CheckResult(name, FAIL, f"'cryptography' is not installed: {exc}")
    try:
        fernet = fernet_module.Fernet(fernet_module.Fernet.generate_key())
        if fernet.decrypt(fernet.encrypt(b"self-check")) != b"self-check":
            return CheckResult(name, FAIL, "Encrypt/decrypt round trip returned different data")
    except Exception as exc:  # backend failure is the finding
        logger.debug("Fernet round trip failed", exc_info=True)
        return CheckResult(name, FAIL, f"Encrypt/decrypt round trip failed: {exc}")
    version = getattr(crypto, "__version__", "unknown version")
    return CheckResult(name, PASS, f"cryptography {version}: Fernet round trip succeeded")


def check_encryption_config(factory: Callable[[], Any] | None = None) -> CheckResult:
    name = "Encryption settings"
    try:
        if factory is None:
            from src.tools.security.config.encryption_config import EncryptionConfig

            factory = EncryptionConfig
        issues = factory().validate_settings()
    except Exception as exc:  # report, never raise
        logger.debug("Encryption settings could not be loaded", exc_info=True)
        return CheckResult(name, FAIL, f"Could not be loaded: {exc}")
    errors = [i for i in issues if i.get("severity") == "error"]
    if errors:
        keys = ", ".join(i.get("key", "?") for i in errors)
        return CheckResult(name, FAIL, f"{len(errors)} invalid value(s): {keys}")
    if issues:
        keys = ", ".join(i.get("key", "?") for i in issues)
        return CheckResult(name, WARN, f"{len(issues)} note(s): {keys}")
    return CheckResult(name, PASS, "All encryption settings are valid")


def check_secure_delete_defaults(prefs: dict[str, Any]) -> CheckResult:
    name = "Secure Delete defaults"
    notes = []
    status = PASS
    if not prefs["secure_delete_dry_run_default"]:
        status = WARN
        notes.append("dry run is off by default, so Delete runs without a preview")
    if not prefs["secure_delete_verify_default"]:
        status = WARN
        notes.append("verification is off by default")
    method = prefs["secure_delete_default_method"]
    if method == "Single Pass (Quick)":
        notes.append("single-pass default (adequate for modern drives)")
    detail = f"default method {method}"
    if notes:
        detail += "; " + "; ".join(notes)
    return CheckResult(name, status, detail)


def check_idle_lock(idle: dict[str, Any], config: Any = None) -> CheckResult:
    name = "Idle lock"
    if not idle["enable_idle_watchdog"]:
        return CheckResult(name, WARN, "Off: signed-in sessions are not locked when idle")
    try:
        config = config or app_config()
        database = str(config.get_setting(IDLE_SECTION, "database_path", "") or "")
    except Exception:  # report, never raise
        logger.debug("Identity settings unavailable", exc_info=True)
        database = ""
    detail = f"On: sessions lock after {idle['idle_timeout_minutes']} minute(s) idle"
    if not database:
        return CheckResult(
            name, WARN, detail + ", but no identity database is configured, so it has no effect"
        )
    return CheckResult(name, PASS, detail + " (applies from the next hub start)")


def check_preference_store(manager: PreferenceStorage | None = None) -> CheckResult:
    name = "Preference store"
    try:
        stored = preference_storage(manager).get(SECURITY_PREFERENCES.category, "configuration", None)
    except Exception as exc:  # report, never raise
        logger.debug("Preference store unavailable", exc_info=True)
        return CheckResult(name, FAIL, f"Not readable: {exc}; defaults are used")
    if stored is None:
        return CheckResult(name, PASS, "Readable; no security preferences saved yet (defaults apply)")
    try:
        validate_preferences(SECURITY_PREFERENCES.decode(stored))
    except ValueError as exc:
        return CheckResult(name, FAIL, f"Saved security preferences are invalid: {exc}")
    return CheckResult(name, PASS, "Readable; saved security preferences are valid")


def run_self_check(
    *,
    manager: PreferenceStorage | None = None,
    config: Any = None,
    db_path: Path | None = None,
    encryption_factory: Callable[[], Any] | None = None,
) -> list[CheckResult]:
    """Run every check; each one reports its own result and never raises."""
    prefs = load_preferences(manager)
    try:
        idle = load_idle_settings(config)
    except Exception:  # configuration unavailable
        logger.debug("Idle settings unavailable", exc_info=True)
        idle = {"enable_idle_watchdog": False, "idle_timeout_minutes": 10}
    return [
        check_preference_store(manager),
        check_config_dir(config),
        check_database_file(db_path),
        check_cryptography(),
        check_encryption_config(encryption_factory),
        check_secure_delete_defaults(prefs),
        check_idle_lock(idle, config),
    ]


__all__ = [
    "DEFAULT_SECURE_DELETE_METHOD",
    "FAIL",
    "IDLE_MINUTES_RANGE",
    "PASS",
    "SECURE_DELETE_METHODS",
    "SECURITY_PREFERENCES",
    "SKIP",
    "TEMP_AGE_RANGE",
    "WARN",
    "CheckResult",
    "apply_secure_delete_defaults",
    "default_preferences",
    "load_idle_settings",
    "load_preferences",
    "privacy_temp_min_age_hours",
    "run_self_check",
    "save_idle_settings",
    "save_preferences",
    "validate_preferences",
]
