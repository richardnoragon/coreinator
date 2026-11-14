"""Software Maintenance settings that the update/uninstall engines honour.

Values are persisted in the engines' own preference stores (the
``software-updater`` and ``software-deinstaller`` categories of the canonical
preference database), so a saved value is what ``SoftwareUpdater`` and
``SoftwareDeinstaller`` load the next time they are created.  Settings files
for export/import are small, versioned JSON documents validated strictly.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

SETTINGS_FORMAT = "coreinator.software-maintenance.settings"
SETTINGS_VERSION = 1

#: setting -> (type, default, description)
SETTINGS_SCHEMA: Dict[str, tuple] = {
    "create_restore_points": (
        bool, True,
        "Create a system restore point before updating or uninstalling (Windows only)",
    ),
    "backup_before_removal": (
        bool, True,
        "Copy the install folder / registry key to a backup before uninstalling",
    ),
    "auto_cleanup_leftovers": (
        bool, False,
        "Delete leftover files judged safe to remove after a successful uninstall",
    ),
}

UPDATER_CATEGORY = "software-updater"
DEINSTALLER_CATEGORY = "software-deinstaller"
UPDATER_KEYS = ("create_restore_points",)
DEINSTALLER_KEYS = ("create_restore_points", "backup_before_removal", "auto_cleanup_leftovers")


class SettingsError(ValueError):
    """A settings document is invalid."""


def default_settings() -> Dict[str, Any]:
    return {key: spec[1] for key, spec in SETTINGS_SCHEMA.items()}


def validate_settings(values: Any) -> Dict[str, Any]:
    if not isinstance(values, dict):
        raise SettingsError("'settings' must be an object")
    unknown = sorted(set(values) - set(SETTINGS_SCHEMA))
    if unknown:
        raise SettingsError(f"Unknown settings: {', '.join(unknown)}")
    result: Dict[str, Any] = {}
    for key, value in values.items():
        expected = SETTINGS_SCHEMA[key][0]
        if type(value) is not expected:
            raise SettingsError(f"'{key}' must be {expected.__name__}")
        result[key] = value
    return result


def settings_document(values: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "format": SETTINGS_FORMAT,
        "version": SETTINGS_VERSION,
        "settings": validate_settings(dict(values)),
    }


def parse_settings_document(document: Any) -> Dict[str, Any]:
    if not isinstance(document, dict):
        raise SettingsError("The file does not contain a settings object")
    if document.get("format") != SETTINGS_FORMAT:
        raise SettingsError("This is not a Software Maintenance settings file")
    if document.get("version") != SETTINGS_VERSION:
        raise SettingsError(f"Unsupported settings version: {document.get('version')!r}")
    extra = sorted(set(document) - {"format", "version", "settings"})
    if extra:
        raise SettingsError(f"Unexpected fields: {', '.join(extra)}")
    return validate_settings(document.get("settings"))


def write_settings_file(path: str | Path, values: Dict[str, Any]) -> None:
    text = json.dumps(settings_document(values), indent=2, sort_keys=True) + "\n"
    Path(path).write_text(text, encoding="utf-8")


def read_settings_file(path: str | Path, max_bytes: int = 64 * 1024) -> Dict[str, Any]:
    file_path = Path(path)
    if file_path.stat().st_size > max_bytes:
        raise SettingsError("The settings file is too large")
    try:
        document = json.loads(file_path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SettingsError(f"The file is not valid JSON: {exc}") from exc
    return parse_settings_document(document)


def _stores(manager: Optional[Any] = None):
    from src.core.preferences.legacy_json import LegacyJSONPreferences

    from .tools.software_deinstaller import SoftwareDeinstaller
    from .tools.software_updater import SoftwareUpdater

    updater = LegacyJSONPreferences(
        UPDATER_CATEGORY, SoftwareUpdater._PREFERENCE_DEFAULTS, manager=manager
    )
    deinstaller = LegacyJSONPreferences(
        DEINSTALLER_CATEGORY, SoftwareDeinstaller._PREFERENCE_DEFAULTS, manager=manager
    )
    return updater, deinstaller


def load_settings(manager: Optional[Any] = None) -> Dict[str, Any]:
    """Read the engine-honoured settings from the preference stores."""
    updater, deinstaller = _stores(manager)
    updater_values = updater.load(Path("software_maintenance/config/updater_config.json"))
    deinstaller_values = deinstaller.load(
        Path("software_maintenance/config/deinstaller_config.json")
    )
    values = default_settings()
    for key in DEINSTALLER_KEYS:
        values[key] = deinstaller_values[key]
    values["create_restore_points"] = bool(
        deinstaller_values["create_restore_points"] and updater_values["create_restore_points"]
    )
    return values


def save_settings(values: Dict[str, Any], manager: Optional[Any] = None) -> Dict[str, Any]:
    """Persist ``values`` into the engines' stores; returns what was saved."""
    clean = validate_settings(dict(values))
    updater, deinstaller = _stores(manager)
    updater_values = updater.load(Path("software_maintenance/config/updater_config.json"))
    deinstaller_values = deinstaller.load(
        Path("software_maintenance/config/deinstaller_config.json")
    )
    for key in UPDATER_KEYS:
        if key in clean:
            updater_values[key] = clean[key]
    for key in DEINSTALLER_KEYS:
        if key in clean:
            deinstaller_values[key] = clean[key]
    updater.save(updater_values)
    deinstaller.save(deinstaller_values)
    return clean
