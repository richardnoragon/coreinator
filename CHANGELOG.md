# Changelog

All notable changes to coreinator will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project follows Semantic Versioning for release tracking.

## [Unreleased]

### Fixed and changed (2026-10-02 debt closure)

- **Release gate:**
  - New eighth check, "Full test suite", which runs the whole test tree (about 3,000 tests).
  - `.github/workflows/integration-tests.yml` now runs the same suite.
  - The dead `tests/performance` step was removed from `ci-cd.yml`.
- **Tools registered:** Security Scanner, System Information and the Advanced Catalog Generator are now in the capability matrix, which holds 40 tools.
- **Boundaries:**
  - Core no longer imports the GUI: `UAPService` publishes through `src/core/preferences/uap/events.py`.
  - The cross-family relocation shims are retired (see the compatibility inventory).
- **Hub:** Retry reopens any registered tool by id, display name or alias. Status messages are visible at 800×600.
- **Split/Join:** "Preview (Dry Run)" no longer performs a real split, and "Join Files" is visible.
- **PDF Utilities:** Split works from the GUI (PyMuPDF) and never overwrites files. Programs that fail to start are reported.
- **File Finder:** content search works, and type filters are exclusive.
- **Secure Delete:**
  - It never follows symlinks and refuses hard-linked or special files.
  - It removes the selected folder tree, and Custom Pattern is a real hex pattern.
  - Verification compares hashes.
- **Encrypt/Decrypt:**
  - Salted PBKDF2-HMAC-SHA256 file format; legacy files still decrypt.
  - Failed files show the reason.
- **Real functionality in four tools:**
  - System Diagnostics: checks, health thresholds, sampler and report export.
  - Enhanced Clipboard: history, slots and text tools.
  - Security Preferences: settings that tools actually read, plus a self-check.
  - Office Metadata Editor: OOXML property editing.
- **Software Maintenance:**
  - Analyze, Settings import/save and Log export are real.
  - Update and uninstall commands are approved exactly before they run.
  - Update and Uninstall now receive real package names.
- **Layout:** every tool lays out at 800×600 without clipped or overlapping text. Advanced Folders no longer opens as an empty window.
- **Styling:** about 30 stylesheets that never applied (plain strings containing `{token(...)}`) are fixed, as is the hub's invalid `color: color:` CSS.
- **Bugs found while repairing the legacy suites (about 30):**
  - Size Analyzer export.
  - Regex escapes in the PII and path sanitisers; path-traversal validation.
  - `LogManager.exception()` wrote nothing.
  - PDF highlight, watermark and miner.
  - OOXML namespaces in Office metadata.
  - Metrics-service and network-base thread races or deadlocks.
  - `QTimer().currentTime()` misuse.

### Removed (2026-10-02)

- About 320 legacy test files that could not be repaired: they targeted removed code, had no assertions, tested only mocks or duplicated other files.
- About 1,400 generated reports, ad-hoc scripts and stale configs under `tests/`.
- The test code embedded in `src/`.
- The relocation shims:
  - `src.tools.file_operations.{catalog,file_finder,organize}`
  - `src.tools.privacy.privacy_cleaner.system_cleanup[_gui]`
  - `src.tools.advanced_folders`

### Added

- `src/core/clock.py`: naive-local timestamp helpers. They keep the established timestamp contract in one documented place, and every former `datetime.now()` / `fromtimestamp()` / `strptime()` call site uses them.
- Per-family end-to-end acceptance workflows (`tests/acceptance/test_family_*.py`), one per tool family, each driven from the hub and sandboxed.
- An Advanced Folders persistence regression test covering every search-parameter type.
- Privacy Cleaner: preview buttons on every tab, browser-database backups, a temp-file age threshold, and lossless JPEG/PNG metadata scrubbing.
- **Shared-service registry** (`src/core/services.py`): 23 declared shared services, each with a canonical owner and accessor, resolved lazily with `get_service()`.
- **Compatibility inventory** (`src/core/compatibility.py`, `docs/compatibility/COMPATIBILITY_INVENTORY.md`) of the preserved RFU identifiers, plus a [modernization checklist](docs/compatibility/MODERNIZATION_CHECKLIST.md).
- **Legacy import aliasing** (`src/core/legacy_imports.py`): legacy bare names resolve to the canonical `src.*` modules, so no module is loaded twice.
- **Headless detection** (`src/core/runtime_env.py`, `CORE_INATOR_HEADLESS`): shared services never block on modal dialogs in automated runs.
- **Startup, integration and compatibility regression suite** (`tests/regression/`, 140 tests), added to the release gate as "Startup and integration regression".
- Release gate: a `--report PATH` option that writes the JSON release record. Checks run offscreen and non-interactively.
- Candidate gate: new `module_identity_ok` and `shared_services_ok` checks.
- `describe_tool_import_failure()` and `ToolUnavailableError` in `src/core/tool_lifecycle.py`.
- `notify_tool_unavailable()`, a shared, non-blocking unavailable-tool message for hub layouts.
- `install_exception_hook()`, `uninstall_exception_hook()` and `exception_hook_installed()` in `src/core/error_handler.py`.
- Tool guides for all 10 tool families and 36 tools (`docs/tool-guides/`), with maturity ratings and a dependency table.
- [Module boundaries](docs/architecture/MODULE_BOUNDARIES.md) documentation: the ownership map, shared services, enforced rules and a new-module checklist.
- A repository front page README focused on coreinator branding, screenshots, features, installation, quick start, architecture, roadmap, license, and contribution guidance.
- A dedicated [CONTRIBUTING.md](CONTRIBUTING.md) file for development workflow, testing expectations, and pull request guidance.
- A milestone-oriented roadmap section in the root README.

### Fixed (2026-10-01 gate closure)

- **Release gate:** all seven checks pass. `ruff check src` dropped from 1,190 findings to 0 and `mypy src` from 1,662 errors to 0, with no gate configuration changes.
- **Encrypt/Decrypt:**
  - Encryption failed on every run.
  - Decrypting with a wrong password truncated the original file.
  - The dry-run text named the wrong algorithm.
- **Split/Join:** splits and joins always failed, and the window crashed intermittently on completion.
- **File Finder:** Search always failed, and the Office/Media type filters matched every file.
- **Catalog generation** crashed every time.
- **PDF split** from the GUI always failed. The PDF viewer, watermark and text-extraction tools never saved their settings. The "create folder" option was ignored.
- **Secure Delete** crashed on start-up. File Touch dialogs used swapped arguments.
- **Advanced Folders:**
  - The database manager was rewritten for the current model (no more `eval()` of stored data).
  - Missing repository and DB methods were added, and the search cache and engine package import again.
  - The search-results table can be constructed again.
  - Search-parameter types are translated to the schema vocabulary, so saving no longer fails.
- **Hub:**
  - Relaunching a tool from the error screen raised `AttributeError` (missing Advanced Catalog, System Cleanup and File Finder launchers).
  - 12 legacy launchers imported non-existent modules; they now route to the matching registered tool.
- **Background threads:**
  - Worker threads were released while still running in Checksum, File Finder, Duplicate Finder, Organizer, Split/Join, Rename and the Network Tools window, which aborted the app.
  - Stopping a network tool operation deadlocked for 10 seconds.
- **Process Monitor:** filtering missed processes outside the first 100.
- **Privacy Cleaner:** temp cleanup no longer deletes arbitrary items in the OS temp directory. The fake browser-cleanup and success messages were removed. Secure wipe honours the selected level.
- **`privacy_tools` engines:**
  - The history and download engines are real now; they used to report success without deleting anything.
  - The cookie filters were never applied.
  - Database edits ignored WAL data.
  - Secure delete followed symlinks.
- **Bookmark Manager** counted failed adds as successes.
- **Port-scan reports** with vulnerabilities failed to export.
- **LAN transfer:** several crashes.
- **Stylesheets:** several were never applied, because they were plain strings containing `{token(...)}`.
- **Diagnostics:** the disk-health monitors were silently disabled.

### Removed

- The repository-root `gui/` package. Bare `gui.*` imports keep resolving to `src.gui.*` through the legacy alias.
- Three unreferenced scratch modules in `advanced_folders/gui/` (`constants_fixed.py`, `final_validation.py`, `implementation_summary.py`).

### Changed

- Repaired filesystem scan traversal, relative symlinks, cycle detection, merged statistics, input validation, and headless error handling. Removed cleanup-window dummy imports and fabricated diagnostics success/health scores. Added seven regression cases; the local gate remains open on lint and typing.

- Replaced advanced Network Tools' fabricated bandwidth, Wi-Fi, and discovery results with real counters, Linux NetworkManager scans, measured latency, and explicit unavailable states. Restricted its port-scan controls to supported TCP behavior.
- Repaired menu theme/directory actions, import validation, Organizer and Office Metadata initialization, and mirror-sync cancellation before deletion. Added 27 workflow/network regressions; seven repaired modules pass focused typing and lint checks.

- Consolidated Advanced Folders on its active configuration dialog, preserving legacy imports and fixing validation, edit isolation, filter serialization, and read-only viewing. Removed the older dialog implementation and placeholder tabs.
- Repaired directory-browser initialization and keyboard focus; restored execution of its retained GUI tests.
- Fixed theme encryption key encoding and rotation archival, optional-keyring loading, backup-table population, and security configuration/result types.
- Added hub lifecycle status updates to prevent diagnostics teardown exceptions detected by Qt test coverage.

- Retired the standalone Camelot table-extractor UI. PDF Utilities now runs table-to-CSV extraction through the shared engine and background-task lifecycle, with optional Camelot/pdfplumber backends and preserved legacy entry points.
- Table export preserves existing output folders, cleans up failed or cancelled exports, and reports backend write failures accurately.
- Continued release-debt cleanup across Qt enum usage, shared-service types, unused imports, and exception diagnostics. The maintained suites pass 349 tests with one skip; lint and full-source typing remain release blockers.

- 23 legacy hub `open_*` launchers now delegate to the manifest launcher instead of constructing tools directly, removing about 460 lines from `src/tabbed_hub.py`. The embedded PDF tab resolves `pdf-utilities` through the manifest.
- `launch_registered_tool` returns `False` and records the reason when a tool's entry point cannot be imported. Before this change it raised `ImportError`.
- `src.core.error_handler` no longer installs `sys.excepthook` on import. `main.py`, `src/main.py` and `src/tabbed_hub.py` install it explicitly.
- `src.core.operations` and `src.core.plugin_contracts` reach UI telemetry through the service registry.
- The shared `Modal` and `ConfirmationModal` components return *Rejected* immediately in headless or automated runs instead of blocking, so destructive confirmations are declined.
- The acceptance baseline and the regression suite now use a temporary config directory and database, so the release gate no longer writes config backups or database rows into the working tree.
- `tests/conftest.py` installs a reporting exception hook for test sessions, so an exception in a Qt slot no longer aborts the whole run.
- The Privacy Cleaner package resolves its System Cleanup compatibility re-exports lazily.
- 70 unguarded bare legacy imports under `src/` were rewritten to canonical `src.*` imports.
- Documentation updated: ROADMAP, the in-progress and planned execution plans, ARCHITECTURE, TESTING, RELEASE_PROCESS, DECISIONS (entries 12–17), README, USER_GUIDE and the docs index.

- Promoted coreinator as the primary repository name and added a brief RFU compatibility note.
- Reused existing repository screenshots in the main README to document the current application state.

### Fixed

- Corrected legacy core module identity, restored the security scanner worker and missing tool imports, preserved UI string constants across duplicate declarations, and made archive/guardian teardown paths safer.
- Release quality-tool availability is now checked in the selected interpreter and missing required tools fail the gate. See the [2026-09-29 debt status](docs/roadmap/MILESTONE_DEBT_STATUS_2026-09-29.md) for remaining blockers and validation.

- The acceptance baseline failed in environments without optional PDF libraries: `pdf-page-administration` raised instead of degrading.
- Importing any GUI module replaced the global exception hook. In tests and headless runs, this opened modal "Unexpected Error" dialogs that hung or crashed (a segfault in `offscreen`) the combined test run.
- Legacy bare imports loaded modules twice. For example, `core.error_handler` and `src.core.error_handler` gave two error-handler, audit-trail and theme-manager singletons in one session.
- `CommandDispatcher.refresh` raised `RuntimeError` from a Qt slot after its tool window was destroyed, which aborts the process under PyQt5.
- The Network Tools window used wrong relative-import depths, so it always fell back to a bare `QWidget` and never loaded the port scanner, bandwidth monitor, Wi-Fi analyzer or LAN transfer engines.
- The hub's Network Scanner launcher used a relative import that escaped the `src` package and could never open the tool.
- File Touch and Image Metadata telemetry imported a non-existent `src.core.telemetry` module.

- Clarified the repository landing-page purpose by replacing the minimal root README with project overview content.
- The legacy Password Generator hub launcher now resolves through the manifest-backed registry again after restoring its capability-matrix entry and canonical module registration.
- The manifest-backed hub launchers for Network Connectivity and Privacy Cleaner now dispatch through the registry instead of legacy ad hoc UtilityWindow callbacks, keeping the active boundary aligned with the canonical tool inventory.
- The `core.config_manager` compatibility alias now resolves to the repository-root `src.config_manager` shim, while `src.core.config_manager` remains a forwarding shim to the canonical `src.config.config_manager` owner, preserving both legacy and canonical lookup paths without duplicate instances.
- The Network Connectivity probe path now uses the resolved IP address for live socket checks, fixing the port-scan failure in the active placeholder-tool implementation.
- The local release gate now runs the installed `ruff` and `mypy` checks in the project environment; the checks are active, and the remaining legacy type debt is explicitly tracked rather than silently skipped.
- The shared tool manifest and lifecycle boundary in `src/core/tool_manifest.py` and `src/core/tool_lifecycle.py` now passes the targeted Ruff check while the broader legacy GUI debt remains the main blocker for a fully clean gate.
- The legacy hub in `src/tabbed_hub.py` now imports `QtWidgets` explicitly and uses a shared error-reporting helper for repeated tool-open failures, reducing one small slice of the active GUI backlog.
- The remaining `src/tabbed_hub.py` tail cleanup removed a duplicated log-management block, restored the `sys` import used by the entrypoint, and marked the intentional fail-soft GUI fallbacks so the file now passes Ruff.
- The secure-delete and advanced-catalog GUI wrappers now use private `StandardWindow` aliases, stable no-op guardian/telemetry fallbacks, and explicit `Modal is not None` checks to keep the compatibility cleanup moving through the smaller GUI slices.
- The next smallest GUI typing slice is now cleared: `src/gui/common/widgets.py` passes focused `mypy` after tightening dialog helper contracts and layout null-guards, with follow-on compatibility and typing fixes landed in `src/gui/common/dialogs.py`, `src/gui/common/base_window.py`, `src/core/error_handler.py`, `src/gui/themes.py`, `src/rfu/font_tokens.py`, `src/config/config_manager.py`, and `src/core/preferences/uap/service.py`.
- The PDF extraction engine typing lane is now clean: `src/tools/pdf_tools/engines/extraction_engine.py` passes direct `mypy` after fixing implicit-Optional signatures, progress-callback wiring, and mixed-type/collection annotations in validation and extraction helpers.