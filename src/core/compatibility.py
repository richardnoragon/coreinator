"""Inventory of legacy (RFU-era) identifiers that coreinator must preserve.

coreinator was previously "Richard's File Utilities" (RFU).  Users already
have settings, databases, logs and scripts that depend on the old names, so
the rebrand is deliberately *display-only*: every identifier listed here is a
compatibility contract, not a naming mistake.

Each entry records where the identifier lives, why it is kept, and its
status.  ``tests/regression/test_compatibility_contracts.py`` verifies that
each preserved identifier is still present at its declared location, so a
rename cannot happen silently -- changing one requires updating this
inventory *and* ``docs/compatibility/COMPATIBILITY_INVENTORY.md`` with a
migration plan.

Standard library only; safe to import anywhere.
"""

from __future__ import annotations

from dataclasses import dataclass

# --- Constants used directly by code ---------------------------------------

#: QSettings organization/application used by the running app (main.py).
#: Changing this orphans every user's stored window/menu/appearance settings.
APP_SETTINGS_IDENTITY = "Richard's File Utilities"
#: Short QSettings organization used by older menu/appearance settings.
LEGACY_QSETTINGS_ORGANIZATION = "RFU"
#: Root logger namespace; log filters and support scripts match on "RFU.".
LOGGER_NAMESPACE = "RFU"
#: Default persisted configuration file (first candidate wins).
CONFIG_FILENAME = "rfu_config.json"
#: Main SQLite database file under data/.
DATABASE_FILENAME = "rfu_database.db"
#: Identity/authentication SQLite database.
IDENTITY_DATABASE_FILENAME = "rfu_identity.sqlite3"
#: Error-handler log file under logs/.
ERROR_LOG_FILENAME = "rfu.log"
#: Environment variable overriding the identity database location.
IDENTITY_DB_ENV_VAR = "RFU_IDENTITY_DB_PATH"
#: Environment variable overriding the acting user id (telemetry, prefs).
USER_ID_ENV_VAR = "RFU_USER_ID"
#: Environment variable relocating the configuration directory.
CONFIG_DIR_ENV_VAR = "RFU_CONFIG_DIR"

PRESERVED = "preserved"
DEPRECATED = "deprecated"  # still works, new code must not use it
MIGRATION_PLANNED = "migration-planned"


@dataclass(frozen=True)
class LegacyIdentifier:
    """One compatibility contract."""

    identifier: str
    kind: str
    locations: tuple[str, ...]
    reason: str
    status: str = PRESERVED


LEGACY_IDENTIFIERS: tuple[LegacyIdentifier, ...] = (
    LegacyIdentifier(
        APP_SETTINGS_IDENTITY, "qsettings-application",
        ("src/core/constants.py",),
        "QApplication name/organization -> QSettings storage path for all users.",
    ),
    LegacyIdentifier(
        LEGACY_QSETTINGS_ORGANIZATION, "qsettings-organization",
        ("src/gui/menu_manager.py", "src/core/preferences/qt_adapter.py"),
        "Menu preferences and legacy per-tool QSettings migrated by DeclaredSettings.",
    ),
    LegacyIdentifier(
        LOGGER_NAMESPACE + ".", "logger-namespace",
        ("src/log_manager.py", "src/core/error_handler.py", "main.py"),
        "Logger names ('RFU.RFUHub', 'RFU.MainWindow', ...) used by log filters.",
    ),
    LegacyIdentifier(
        CONFIG_FILENAME, "config-file",
        ("src/config/config_manager.py", "src/core/enhanced_config_manager.py"),
        "Existing installs keep their settings in config/rfu_config.json.",
    ),
    LegacyIdentifier(
        DATABASE_FILENAME, "database-file",
        ("src/database/database_manager.py",),
        "Usage history, sessions and audit data in data/rfu_database.db.",
    ),
    LegacyIdentifier(
        "rfu_database_backup_", "database-backup-prefix",
        ("src/database/database_manager.py",),
        "Backup rotation globs existing backups by this prefix.",
    ),
    LegacyIdentifier(
        IDENTITY_DATABASE_FILENAME, "database-file",
        ("src/main.py",),
        "Identity/login database discovered by the login gate.",
    ),
    LegacyIdentifier(
        ERROR_LOG_FILENAME, "log-file",
        ("src/core/error_handler.py",),
        "Support instructions and log viewers read logs/rfu.log.",
    ),
    LegacyIdentifier(
        IDENTITY_DB_ENV_VAR, "environment-variable",
        ("src/main.py", "src/tabbed_hub.py", "main.py"),
        "Deployment scripts set this to relocate the identity database.",
    ),
    LegacyIdentifier(
        USER_ID_ENV_VAR, "environment-variable",
        ("src/gui/telemetry.py", "src/core/preferences/manager.py"),
        "Acting-user override for telemetry and preference ownership.",
    ),
    LegacyIdentifier(
        CONFIG_DIR_ENV_VAR, "environment-variable",
        ("src/config/config_manager.py",),
        "Relocates config/ (used by portable installs and hermetic test runs).",
    ),
    LegacyIdentifier(
        "RFU-INTERNAL", "error-code-prefix",
        ("src/core/error_codes.py",),
        "User-visible error codes (RFU-IO, RFU-PERMISSION, ...) in docs and logs.",
    ),
    LegacyIdentifier(
        "rfuFontScale", "qt-dynamic-property",
        ("src/rfu/font_tokens.py",),
        "Widget properties read by font tokens across tool windows.",
    ),
    LegacyIdentifier(
        "rfuLocale_", "qt-dynamic-property-prefix",
        ("src/rfu/localization.py",),
        "Designer (.ui) files bind localized strings through this prefix.",
    ),
    LegacyIdentifier(
        "rfuPinnedTab", "qt-dynamic-property",
        ("main.py",),
        "Pinned hub tabs persisted across sessions.",
    ),
    LegacyIdentifier(
        "class RFUHub", "public-class-name",
        ("src/tabbed_hub.py",),
        "Imported by tests, scripts and the top-level tabbed_hub shim.",
    ),
    LegacyIdentifier(
        'safe_import_package("rfu")', "python-package",
        ("src/__init__.py",),
        "src.rfu (localization, font tokens, hub helpers) is also importable as 'rfu'.",
    ),
    LegacyIdentifier(
        "core", "legacy-import-name",
        ("src/core/legacy_imports.py", "core/__init__.py"),
        "Bare 'core.*' imports alias src.core (single module identity).",
        DEPRECATED,
    ),
    LegacyIdentifier(
        "gui", "legacy-import-name",
        ("src/core/legacy_imports.py",),
        "Bare 'gui.*' imports alias src.gui; the repo-root gui/ package is legacy.",
        DEPRECATED,
    ),
)


def identifiers_by_status(status: str) -> tuple[LegacyIdentifier, ...]:
    return tuple(item for item in LEGACY_IDENTIFIERS if item.status == status)


__all__ = [
    "APP_SETTINGS_IDENTITY",
    "CONFIG_DIR_ENV_VAR",
    "CONFIG_FILENAME",
    "DATABASE_FILENAME",
    "DEPRECATED",
    "ERROR_LOG_FILENAME",
    "IDENTITY_DATABASE_FILENAME",
    "IDENTITY_DB_ENV_VAR",
    "LEGACY_IDENTIFIERS",
    "LEGACY_QSETTINGS_ORGANIZATION",
    "LOGGER_NAMESPACE",
    "MIGRATION_PLANNED",
    "PRESERVED",
    "USER_ID_ENV_VAR",
    "LegacyIdentifier",
    "identifiers_by_status",
]
