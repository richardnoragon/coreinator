"""Security preferences shared by Security Preferences, Secure Delete and Privacy Cleaner.

Settings are stored as one versioned bundle (category ``security-preferences``)
in the canonical user-scoped preference store, through
:class:`~src.core.preferences.contracts.PreferenceContract`.  The idle-lock
settings already live in the application configuration (``identity`` section)
and are read by the hub at start-up, so they stay there.

Readers:

* Secure Delete reads the dry-run, verify and deletion-method defaults when
  its window opens (:func:`apply_secure_delete_defaults`).
* Privacy Cleaner reads the temporary-file age threshold when its window opens
  (:func:`privacy_temp_min_age_hours`).
* The hub reads ``identity.enable_idle_watchdog`` / ``idle_timeout_minutes``
  when it starts.
"""

from __future__ import annotations

import logging
from typing import Any

from src.core.preferences.contracts import (
    PreferenceContract,
    PreferenceField,
    PreferenceStorage,
)

logger = logging.getLogger(__name__)

#: Deletion methods Secure Delete can start with (its combo box texts).  The
#: method fixes the number of overwrite passes (1, 3, 7 or 35).  "Custom
#: Pattern" is not offered as a default because it needs a pattern each time.
SECURE_DELETE_METHODS = (
    "Single Pass (Quick)",
    "DoD 5220.22-M (3 Pass)",
    "Random Pattern (7 Pass)",
    "Gutmann Method (35 Pass)",
)
DEFAULT_SECURE_DELETE_METHOD = "DoD 5220.22-M (3 Pass)"
TEMP_AGE_RANGE = (1, 24 * 365)
IDLE_MINUTES_RANGE = (1, 24 * 60)

SECURITY_PREFERENCES = PreferenceContract(
    "security-preferences",
    1,
    {
        "secure_delete_dry_run_default": PreferenceField(bool, True),
        "secure_delete_verify_default": PreferenceField(bool, True),
        "secure_delete_default_method": PreferenceField(str, DEFAULT_SECURE_DELETE_METHOD),
        "privacy_temp_min_age_hours": PreferenceField(int, 24),
    },
)

IDLE_SECTION = "identity"
IDLE_KEYS = ("enable_idle_watchdog", "idle_timeout_minutes")


def default_preferences() -> dict[str, Any]:
    return SECURITY_PREFERENCES.validate({})


def validate_preferences(values: object) -> dict[str, Any]:
    """Type-check (via the contract) and range-check a full preference dict."""
    result = SECURITY_PREFERENCES.validate(values)
    if result["secure_delete_default_method"] not in SECURE_DELETE_METHODS:
        raise ValueError("Unknown secure delete method")
    low, high = TEMP_AGE_RANGE
    if not low <= result["privacy_temp_min_age_hours"] <= high:
        raise ValueError(f"Temporary file age must be between {low} and {high} hours")
    return result


def preference_storage(manager: PreferenceStorage | None) -> PreferenceStorage:
    if manager is not None:
        return manager
    from src.core.preferences.manager import PreferenceManager

    return PreferenceManager()


def load_preferences(manager: PreferenceStorage | None = None) -> dict[str, Any]:
    """Return the saved preferences, or the defaults if none/invalid/unreadable."""
    try:
        return validate_preferences(SECURITY_PREFERENCES.load(preference_storage(manager)))
    except ValueError:
        logger.warning("Stored security preferences are invalid; using defaults", exc_info=True)
    except Exception:  # preference database unavailable: callers still work
        logger.warning("Security preferences could not be read; using defaults", exc_info=True)
    return default_preferences()


def save_preferences(values: object, manager: PreferenceStorage | None = None) -> dict[str, Any]:
    clean = validate_preferences(values)
    SECURITY_PREFERENCES.save(preference_storage(manager), clean)
    return clean


# ----------------------------------------------------------------- idle lock


def load_idle_settings(config: Any = None) -> dict[str, Any]:
    config = config or app_config()
    enabled = bool(config.get_setting(IDLE_SECTION, "enable_idle_watchdog", False))
    try:
        minutes = int(config.get_setting(IDLE_SECTION, "idle_timeout_minutes", 10))
    except (TypeError, ValueError):
        minutes = 10
    low, high = IDLE_MINUTES_RANGE
    return {"enable_idle_watchdog": enabled, "idle_timeout_minutes": min(max(minutes, low), high)}


def save_idle_settings(enabled: bool, minutes: int, config: Any = None) -> None:
    low, high = IDLE_MINUTES_RANGE
    if type(minutes) is not int or not low <= minutes <= high:
        raise ValueError(f"Idle timeout must be between {low} and {high} minutes")
    config = config or app_config()
    config.set_setting(IDLE_SECTION, "enable_idle_watchdog", bool(enabled))
    config.set_setting(IDLE_SECTION, "idle_timeout_minutes", minutes)


def app_config() -> Any:
    from src.config.config_manager import get_config_manager

    return get_config_manager()


# ------------------------------------------------------------------ readers


def apply_secure_delete_defaults(window: Any, manager: PreferenceStorage | None = None) -> None:
    """Set Secure Delete's initial dry-run/verify/method from preferences."""
    prefs = load_preferences(manager)
    if hasattr(window, "dry_run_checkbox"):
        window.dry_run_checkbox.setChecked(prefs["secure_delete_dry_run_default"])
    if hasattr(window, "verify_deletion"):
        window.verify_deletion.setChecked(prefs["secure_delete_verify_default"])
    combo = getattr(window, "method_combo", None)
    if combo is not None:
        index = combo.findText(prefs["secure_delete_default_method"])
        if index >= 0:
            combo.setCurrentIndex(index)


def privacy_temp_min_age_hours(manager: PreferenceStorage | None = None) -> int:
    return int(load_preferences(manager)["privacy_temp_min_age_hours"])


__all__ = [
    "DEFAULT_SECURE_DELETE_METHOD",
    "IDLE_MINUTES_RANGE",
    "SECURE_DELETE_METHODS",
    "SECURITY_PREFERENCES",
    "TEMP_AGE_RANGE",
    "apply_secure_delete_defaults",
    "default_preferences",
    "load_idle_settings",
    "load_preferences",
    "privacy_temp_min_age_hours",
    "save_idle_settings",
    "save_preferences",
    "validate_preferences",
]
