# Compatibility Inventory

coreinator was previously *Richard's File Utilities* (RFU). The rebrand is **display-only**: user-visible text says coreinator, but every identifier that existing installs, settings, databases, scripts or support procedures depend on keeps its RFU-era value.

This page is the human-readable half of the inventory. The machine-readable half is [`src/core/compatibility.py`](../../src/core/compatibility.py), and [`tests/regression/test_compatibility_contracts.py`](../../tests/regression/test_compatibility_contracts.py) fails if any identifier below disappears from its declared location or is missing from this page. Renaming one is therefore always a deliberate, documented migration, never an accident.

## Status meanings

| Status | Meaning |
| --- | --- |
| preserved | Must keep its current value. Changing it breaks existing installs. |
| deprecated | Still works, but new code must not use it. It will be removed once nothing depends on it. |
| migration-planned | A documented migration exists. Follow the plan in the row's notes. |

## Preserved identifiers

| Identifier | Kind | Where it lives | Status | Why it is kept |
| --- | --- | --- | --- | --- |
| `Richard's File Utilities` | QSettings application and organization | `src/core/constants.py` (`APP_SETTINGS_NAME`, `APP_ORGANIZATION`) | preserved | QSettings derives its storage path from these names. Changing them would orphan every user's stored window, menu and appearance settings. The window title uses `APP_NAME = "coreinator"` instead. |
| `RFU` | QSettings organization | `src/gui/menu_manager.py`, `src/core/preferences/qt_adapter.py` | preserved | Menu preferences, plus the legacy per-tool QSettings that `DeclaredSettings` migrates on first read. |
| `RFU.` | Logger namespace | `src/log_manager.py`, `src/core/error_handler.py`, `main.py` | preserved | Logger names such as `RFU.RFUHub` and `RFU.MainWindow`. Log filters and support scripts match on this prefix. |
| `rfu_config.json` | Config file | `src/config/config_manager.py`, `src/core/enhanced_config_manager.py` | preserved | Existing installs keep their settings in `config/rfu_config.json`. It is the first default candidate. |
| `rfu_database.db` | Database file | `src/database/database_manager.py` | preserved | Usage history, sessions and audit data (`data/rfu_database.db`). |
| `rfu_database_backup_` | Backup file prefix | `src/database/database_manager.py` | preserved | Backup rotation finds existing backups with this glob. |
| `rfu_identity.sqlite3` | Database file | `src/main.py` | preserved | The identity and login database that the login gate discovers. |
| `rfu.log` | Log file | `src/core/error_handler.py` | preserved | `logs/rfu.log`. Support instructions and the log viewer read it. |
| `RFU_IDENTITY_DB_PATH` | Environment variable | `src/main.py`, `src/tabbed_hub.py`, `main.py` | preserved | Deployment scripts use it to relocate the identity database. |
| `RFU_USER_ID` | Environment variable | `src/gui/telemetry.py`, `src/core/preferences/manager.py` | preserved | Overrides the acting user for telemetry and preference ownership. |
| `RFU_CONFIG_DIR` | Environment variable | `src/config/config_manager.py` | preserved | Relocates `config/`. Portable installs and the hermetic regression suite use it. |
| `RFU-INTERNAL` | Error-code prefix | `src/core/error_codes.py` | preserved | User-visible codes (`RFU-IO`, `RFU-PERMISSION`, `RFU-UNAVAILABLE`, ...) appear in docs, logs and support tickets. |
| `rfuFontScale` | Qt dynamic property | `src/rfu/font_tokens.py` | preserved | Font tokens read this per-window property. `rfuFontFamily` follows the same rule. |
| `rfuLocale_` | Qt dynamic property prefix | `src/rfu/localization.py` | preserved | Designer `.ui` files bind localized strings through this prefix. |
| `rfuPinnedTab` | Qt dynamic property | `main.py` | preserved | Pinned hub tabs. `rfuPinnedOrder` follows the same rule. |
| `class RFUHub` | Public class name | `src/tabbed_hub.py` | preserved | Imported by tests, scripts and the top-level `tabbed_hub.py` shim. |
| `safe_import_package("rfu")` | Python package alias | `src/__init__.py` | preserved | `src.rfu` (localization, font tokens, hub helpers) can also be imported as `rfu`. |

## Deprecated legacy import names

| Identifier | Kind | Where it lives | Status | Notes |
| --- | --- | --- | --- | --- |
| `core` | Legacy import name | `src/core/legacy_imports.py`, `core/__init__.py` | deprecated | Bare `core.*` imports resolve to the **same module objects** as `src.core.*`. If `core.X` does not exist, the name falls back to `src.X`, matching the repository-root `core/` shim (for example `core.config_manager` resolves to `src.config_manager`). |
| `gui` | Legacy import name | `src/core/legacy_imports.py` | deprecated | Bare `gui.*` imports resolve to `src.gui.*` once `src` is imported. The older repository-root `gui/` package was retired on 2026-10-01; nothing in the app, `scripts/` or the gate used it. |
| `rfu` | Legacy import name | `src/core/legacy_imports.py` | deprecated | Bare `rfu.*` resolves to `src.rfu.*`. The alias itself is recorded above as a preserved package alias. |
| `tools`, `database`, `file_validator`, `identity`, `log_manager`, `simple_menu_manager` | Legacy import names | `src/core/legacy_imports.py` | deprecated | These names exist only under `src/`, so aliasing them is behaviour-neutral for the app and removes the double-loading. |

The names `main`, `tabbed_hub`, `config_manager`, `config`, `utilities` and `data` are **not** aliased (`NOT_ALIASED`), because a *different* module of the same name exists at the repository root: the entry point, a compatibility shim or a data directory. Always import these through `src.<name>`.

### Why aliasing was needed

`main.py` and `src/__init__.py` put `src/` on `sys.path`, so a module could be imported both as `src.core.error_handler` and as `core.error_handler`. Python treats those as two different modules and runs the file twice. In a real hub session, that produced duplicate copies of `core.error_handler`, `core.audit_trail`, `core.observability`, `gui.themes`, `gui.common.*` and `rfu.config_manager`. The result was two error-handler singletons, two audit trails and two theme managers.

`src.core.legacy_imports.LegacyImportAliasFinder` is installed once by `src/__init__.py`. It binds each legacy name to the canonical module object, and the startup regression test asserts that no module is loaded under two names after the hub starts.

### Migration plan for bare imports

1. **Done:** added the alias finder, which gives one identity per module and keeps legacy names working.
2. **Done:** converted every *unguarded* bare import inside `src/` (70 import lines in 54 files) to the canonical `src.*` form.
3. **Done:** removed the bare-name `try/except` fallback chains. `tests/regression/test_import_boundaries.py::BARE_LEGACY_IMPORT_MODULES` is empty, and new modules cannot add bare imports.
4. **Done:** the remaining fallback branches were removed module by module.
5. **Done (2026-10-01):** retired the repository-root `gui/` package. The `scripts/integration` helpers already targeted `src.gui`.

## Startup-sensitive and import-sensitive modules

The regression suite protects these modules, so run `python -m pytest tests/regression -q` after changing any of them.

| Module | Why it is sensitive |
| --- | --- |
| `main.py` | Entry point. Its import must stay under 5 s, must not import optional or heavy libraries, and must degrade without PyQt5. |
| `src/__init__.py` | Installs the legacy import aliases and puts `src/` on `sys.path`. |
| `src/core/__init__.py`, `src/__init__.py` lazy exports | Lazy attribute exports. Note that `src.core.error_handler` is both a submodule and a lazily exported *instance*, so use `importlib.import_module("src.core.error_handler")` when you need the module. |
| `src/core/error_handler.py` | Must not change interpreter state on import. Entry points call `install_exception_hook()` explicitly. |
| `src/core/runtime_env.py` | Decides whether modal dialogs may block. |
| `src/core/tool_inventory.py`, `tool_manifest.py`, `tool_lifecycle.py` | Tool discovery, which runs on hub start. |
| `src/config/config_manager.py`, `src/log_manager.py` | Loaded during startup. |
| `src/tabbed_hub.py` | Hub construction must not import any `src.tools.*` module or any PDF or imaging library. |

## Known compatibility gaps and debt

Each of these is tracked by a ratchet test, so the lists can only shrink.

- **Duplicate shared-service implementations.** Logging had three implementations (`src/log_manager.py`, `src/core/log_manager.py`, `src/core/logging_manager.py`) and configuration had two (`src/config/config_manager.py` and the root `config_manager.py`). The canonical owners are declared in `src/core/services.py`; the legacy files now forward to those canonical modules instead of continuing to duplicate behavior.
- **Imports of modules that do not exist.** There are 47. Most are guarded and fail silently, which makes the feature behind them unavailable. They are listed in `KNOWN_UNRESOLVED_IMPORTS`. Notable ones:
  - Hub **Preferences** (`src.preferences.PreferencesViewDialog`) does not exist, so the menu item always shows a warning.
  - `src.core.migrations` imports a missing `rollback_manager`, so the package cannot be imported.
  - The privacy-tools and diagnostics-monitoring subpackages reference several unwritten modules.
- **Fixed in this pass:**
  - `src/tools/network/gui.py` used the wrong relative-import depth. The Network Tools window always fell back to a bare `QWidget` with no port scanner, bandwidth monitor, Wi-Fi analyzer or LAN transfer.
  - Two metadata tools imported a non-existent `src.core.telemetry`.
  - The hub's Network Scanner launcher used a relative import that escaped the `src` package.

## Related documentation

- [Module boundaries](../architecture/MODULE_BOUNDARIES.md)
- [Modernization checklist](MODERNIZATION_CHECKLIST.md)
- [Project naming notes](../project-name.md)
- [DECISIONS.md](../../DECISIONS.md)

## Retired relocation shims (2026-10-02)

These import paths were not preserved identifiers and are no longer available. Use the canonical module instead.

| Retired path | Canonical module |
| --- | --- |
| `src.tools.file_operations.catalog` (`CatalogGUI`) | `src.tools.file_management.advanced_catalog.catalog_tool` (`CatalogWindow`) |
| `src.tools.file_operations.file_finder` (`FileFinderGUI`) | `src.tools.file_management.finder` (`FileFinderWindow`) |
| `src.tools.file_operations.organize` | `src.tools.file_management.organizer` (`OrganizeWindow`, `OrganizeGUI`) |
| `src.tools.privacy.privacy_cleaner.system_cleanup`, `…system_cleanup_gui`, `privacy_cleaner.SystemCleanupGUI` / `AdvancedSystemCleanupGUI` | `src.tools.system.system_cleanup.system_cleanup`, `src.tools.system.system_cleanup.system_cleanup_gui` |
| `src.tools.advanced_folders.*` | `src.tools.file_management.advanced_folders.*` |
