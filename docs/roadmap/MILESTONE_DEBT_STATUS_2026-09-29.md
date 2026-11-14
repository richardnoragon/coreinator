# Milestone debt status — 2026-09-29 (updated 2026-10-02)

Scope: the current ROADMAP milestone and local release gate, confirmed by the maintainer. **The milestone remains open.** This record supersedes older statements that the gate passes with quality tools skipped.

## Validation

| Check | Baseline | 2026-10-01 (morning) | 2026-10-01 gate closure |
| --- | --- | --- | --- |
| Acceptance | PASS | PASS | PASS |
| Candidate validation | FAIL | PASS | PASS |
| Architecture | PASS | PASS | PASS |
| Startup and integration | FAIL | PASS | PASS |
| Ruff | 6,385 findings | 1,190 findings | **0** |
| mypy | 2,911 errors / 243 files | 1,662 errors / 194 files | **0** |
| Dependency consistency | PASS | PASS | PASS |

**Status after the 2026-10-02 debt closure: 8 of 8 checks pass.** The eighth is the new "Full test suite" check. See [2026-10-02 debt closure](#2026-10-02-debt-closure).

Full command: `.venv/bin/python -m coreinator.release_check --report reports/release/milestone-system-repairs-2026-09-29.json`.

[Machine-readable report](../../reports/release/milestone-system-repairs-2026-09-29.json).

The final maintained run (harmonization, unit/core, acceptance, regression, and candidate validation) passed **356 tests with one skip**. The PDF table suite includes a real PDF-to-CSV export through the main widget's background task, plus backend absence, cancellation, existing-output preservation, and failed-write cases. Focused mypy checks pass for the new extraction workflow and the repaired auth, preference, migration, guardian, interface-validation, PII, and theme-validation modules. Full-source typing still fails as shown above.

The preceding dialog consolidation pass ended at 1,458 lint findings and 2,086 type errors. This workflow pass removed **200 lint findings and 266 type errors**. The gate remains at five of seven passing checks; no exclusions or thresholds were changed.

## Repairs

- Corrected the top-level `core` alias and made duplicate detection honor explicit legacy mappings.
- Removed two stale hub-to-tool allowances; added a top-level package identity assertion.
- Restored `SecurityScanWorker` and verified result/progress signals.
- Required Ruff and mypy to be available in the interpreter actually running the gate.
- Applied 2,999 safe typing-syntax and string-format fixes; remaining findings include imports made unused by those changes.
- Restored missing runtime imports for size analysis, password generation, catalog/folder views, theme encryption, and PDF conversion.
- Made shared-service compatibility exports explicit and consolidated repeated UI string classes while retaining their attributes.
- Updated inventory assertions for the restored Password Generator (37 tools).
- Corrected ZIP/TAR type narrowing, rejected missing extracted streams, and annotated path-sanitizer containers.
- Prevented guardian callbacks from emitting Qt signals after their QObject is deleted.
- Made maintained release-gate tests visible to Git instead of hiding them behind the temporary-test ignore rule.

## Consolidation and second cleanup pass

- Retired the standalone Camelot window and its mismatched `.ui` file, as requested. The old class name redirects to PDF Utilities; the old extraction function delegates to the shared engine.
- Integrated **PDF Utilities → Content Extraction → Extract Tables** as a background action using the existing table extraction engine. Camelot is optional; pdfplumber provides a verified fallback. Only installed backends are offered.
- Table exports require a new destination folder, stage the CSV files before publication, clean up partial outputs after failure, honor cancellation, and leave the source PDF intact. Backend write errors now fail the operation rather than silently reporting success.
- Fixed stale progress-tracker imports in the canonical extraction engine and made fallback metadata report the backend actually used.
- Typed auth repository connections, preference storage contracts, migration results, theme reports, PII lists, and tool-interface generators. Kept the no-Qt guardian fallback working while correcting its static base type.
- Replaced 214 old Qt enum references with runtime-verified equivalent scoped names.
- Removed unused typing and unconditional standard-library/Qt imports, obsolete lint directives, redundant syntax, and import-order debt.
- Added traceback diagnostics to 547 existing exception logs and removed duplicate exception text; kept their recovery behavior and log severity.
- Installed optional `pdfplumber` 0.11.10 in the project environment for real extraction tests. Its dependencies include Pillow 12.3.0, replacing the environment's Pillow 12.0.0. `pip check` passes. No Camelot dependency was added.

## Advanced Folders and security continuation

- Retired the older Advanced Folders dialog and removed `gui/config_tabs.py`, following the maintainer's decision. The old dialog module forwards imports and helper functions to the active widget dialog; it no longer contains a separate UI or persistence implementation.
- The active dialog validates before closing, copies configurations before editing, preserves undisplayed search settings and exact existing date/size bounds, supports optional date filters, clears extension aliases consistently, and provides a read-only view.
- Replaced tests specific to the retired dialog/placeholder tabs with 12 regression tests for the active dialog. Retained directory-browser tests now import correctly rather than skipping on broken relative imports.
- Repaired directory-browser Qt imports, nonexistent styling constants, owned timers/models, root navigation, status updates, and shared text-input focus forwarding. The retained component/accessibility suite passes 22 tests and the performance suite passes six; the latter closes its mocked native picker and processes Qt destruction before measuring memory.
- Corrected Fernet key encoding while preserving existing raw/encoded keys, optional-keyring fallback, JSON-object validation, and archival of the original key before rotation. Five regression tests pass with a fake keyring. Archived-key selection and ciphertext migration after rotation are not implemented by this change.
- Corrected theme-security result records and SQL parameter types, the Tkinter `config` attribute collision, and backup-table population. Focused mypy checks pass for 11 repaired dialog, directory-browser, lifecycle, and security modules. The older phase-two verifier still needs repair.
- Added the missing hub status adapter and shared lifecycle status updates. Installing `pytest-qt` exposed the diagnostics teardown exception; the repaired maintained suite and acceptance gate now pass with that exception detection enabled.
- Made 52 remaining implicit optional annotations explicit without changing their defaults. No gate exclusions or thresholds changed.
- Installed `pytest-qt` 4.5.0 in the working environment to execute retained GUI tests. `pip check` passes; the repository's existing requirements pin remains unchanged.

## Workflow repairs and real network results

- Repaired menu creation, theme switching against the current API, and directory-picker argument binding. Menu callbacks retain their command metadata through an explicit callable object.
- Typed import-validation records and made missing classes or failed constructors fail the overall validation result.
- Removed broken internal GUI fallbacks from Organizer, Synchronization, Office Metadata, and the advanced Network Tools window. Fixed worker/widget initialization and guardian recovery contracts. Seven repaired modules pass focused mypy and Ruff checks.
- Fixed mirror-sync cancellation so it cannot continue deleting extra target files after cancellation. File-list inputs accept actual collections, directory-picker paths are normalized, and displayed timestamps carry the local timezone.
- Replaced fabricated bandwidth readings with measurements from the existing interface-counter backend. Replaced fabricated Wi-Fi networks with a platform adapter backed by Linux NetworkManager (`nmcli`). Missing commands, unsupported platforms, malformed output, command failures, and timeouts report an error instead of invented results. Signal strength is displayed as a percentage, not as fabricated dBm.
- Removed fabricated discovery hostnames and latency values. Discovery measures TCP port-22 response time and processes at most 20 hosts without first allocating the entire subnet. TCP SYN/UDP choices are removed from the GUI's TCP-only scan path; unsupported banner/stealth options are disabled. Cancelled operations no longer fall through to success.
- The older Wi-Fi analysis discovery stub now explicitly raises an unsupported-operation error rather than returning an empty successful scan. The advanced window uses the new adapter directly.
- Added 27 regression cases covering menus, import validation, GUI construction, cancellation, real measurement mapping, Wi-Fi parsing, malformed data, timeout/failure states, and unsupported-platform behavior. Tests use controlled backend responses; no live Wi-Fi scan or external network probe was performed. Windows/macOS Wi-Fi adapters remain unavailable.
- Removed 145 unused symbols from grouped imports while retaining each module import and optional-dependency check. Corrected 26 executable/shebang mismatches. Added traceback diagnostics to caught workflow failures without changing gate rules.

## Filesystem scanner and cleanup continuation

- Repaired scanner dispatch: path records store string file types, which were incorrectly compared with enum objects. Real directories now recurse and regular files populate results.
- Validate scan-path input before scanning; return failures without attempting a backend Qt dialog. Scan timestamps are timezone-aware and elapsed duration uses a monotonic clock.
- Resolve relative symlinks against their containing directory, record dangling links, retain traversal depth, and track visited directories to terminate cycles. Final statistics come from merged worker results.
- Removed the cleanup window's dummy Qt classes and duplicate bundled-component fallbacks. Repaired header layout traversal, worker/thread optional types, and byte-size formatting.
- Removed fixed diagnostic health scores and successful messages from four unimplemented diagnostic actions. These now explicitly report unavailable functionality.
- Seven regression cases cover invalid inputs, real scan results, symlink cycles, parallel totals, and cleanup-window construction/unavailable actions. Focused mypy passes for the scanner and cleanup window; this pass removes 117 full-source type errors. Lint remains unchanged at 1,258 findings.

## Remaining work

1. Resolve 1,190 lint findings and 1,662 type errors without expanding exclusions or weakening the gate. Large type clusters remain in advanced-folders repositories, enhanced editor, PDF widgets, diagnostics GUI, and the legacy hub.
2. Continue reviewing unlogged broad exception handling, unused imports, naive timestamp creation, and legacy verification scripts. These remain visible in the report.
3. Finish the roadmap's remaining registered-launcher migration, shared-service boundary cleanup, compatibility-package retirement, and per-family end-to-end workflows. Compatibility relocation shims require deliberate preservation or migration, not blind deletion.
4. Audit remaining placeholder behavior and exercise changed GUI workflows interactively. Automated offscreen tests do not complete manual release acceptance.

No issue-tracker tickets were closed and no release was tagged or published. Existing working-tree changes were retained. This is a partial debt reduction, not a release approval.


## 2026-10-01 continuation

- Reduced lint findings by 68 and type errors by 41 from the prior maintained baseline. Gate exclusions and thresholds are unchanged. Applied Ruff's safe import, syntax, and collection simplifications; preserved compatibility exports and optional imports.
- Four PDF engines (analysis, conversion, enhancement, operation) now pass focused mypy checks. Added explicit optional settings, callback and result-container types, and corrected Pillow image typing.
- Pillow image-to-PDF conversion now fails when no source images are available, even when the destination already exists. Source files and converted images close on success and failure. Four regression cases cover real RGB/RGBA conversion, existing-output preservation, and failed-save cleanup.
- Repaired the font picker's QFontDatabase import and added a construction/preview regression test. Tightened Qt parent/layout/button handling, menu mnemonic validation, and exception-hook ownership detection.
- Typed the folder repository's connection pool and transaction context, removing its five local type errors. Other advanced-folder repository API mismatches remain open. Corrected the optional size-parser return annotation.
- Full release evidence: [debt-reduction-2026-10-01.json](../../reports/release/debt-reduction-2026-10-01.json). Five of seven checks pass; lint and typing remain blockers.
- Final validation: 217 regression tests, nine acceptance tests (one skipped), one candidate test, and six architecture tests pass. The broader harmonization/core suite passes 134 tests. Its initial run timed out launching PDF Extract Links; the complete rerun passed in 20 seconds. Dependency consistency passes. No interactive desktop acceptance was performed.

## 2026-10-01 gate closure

The local release gate now passes **all seven checks**. Lint (`ruff check src`) and typing (`mypy src`) report zero findings. No gate rule, exclusion, threshold or per-file ignore was changed: every finding was fixed in code.

Release evidence: [debt-reduction-2026-10-01-gate-closure.json](../../reports/release/debt-reduction-2026-10-01-gate-closure.json).

### Approach

- **Blind exception handlers** (518 BLE001, 65 S110, 18 E722) were narrowed to the concrete exception types where the cause is knowable. Where a catch-all is the intended error boundary (GUI slots, worker threads, per-item batch loops, optional-feature probes, best-effort telemetry), the handler is kept but now logs the traceback (`logger.exception` / `exc_info=True`) instead of failing silently.
- **Naive timestamps** (about 280 DTZ findings) now go through `src/core/clock.py`. Core-inator persists and compares *naive local* timestamps, and mixing them with aware values raises `TypeError`. The helpers therefore keep that exact behaviour, but they derive it from an aware clock reading in one documented place. A future migration to aware timestamps only needs to change that module and the persisted-data readers.
- **Suppressions:** explicit `# type: ignore` / `# noqa` comments in `src` went from 176 to about 130. Every remaining code-specific suppression carries a reason.
- **Dead code:** three unreferenced scratch modules in `advanced_folders/gui/` and the repository-root `gui/` package were removed.

### Real defects fixed (selection)

- **Advanced Folders persistence and search:**
  - The database manager was written against a removed `FolderConfiguration` model and ran `eval()` on database content.
  - About 20 repository methods called DB functions that did not exist.
  - The search cache and the engine package could not be imported.
  - The search-results table could not be constructed.
  - The integration layer crashed on every locked operation.
  - The schema's `parameter_type` / `scan_status` vocabulary differed from the in-memory enums, so saving a search parameter with the default type was rejected. The values are now translated at the persistence boundary. The schema and existing databases are unchanged, and a new regression test covers every type.
- **Hub:**
  - `relaunch_tool_window` referenced `open_advanced_catalog`, which did not exist; its body sat as dead code after a `return`. It also referenced missing `open_system_cleanup` / `open_file_finder` launchers.
  - 12 legacy launchers imported non-existent `src/utilities/*` modules. They now route to the registered tool with the same capability, or report "coming soon".
- **Workflows that always failed:**
  - Split/Join (wrong worker API)
  - File Finder search (missing widget attribute) and its type filters
  - catalog generation (CSS braces in `str.format`)
  - PDF split from the GUI (missing `progress_callback`)
  - Encrypt/Decrypt (calls on the loading indicator that does not exist)
  - Secure Delete start-up
  - PDF viewer, watermark and text-extraction settings, which were never saved
- **Data safety:**
  - Decrypting with a wrong password truncated the user's original file. The fix decrypts in memory and writes only on success.
  - Privacy Cleaner's temp cleanup recursively deleted anything in the OS temp directory whose name contained "tmp", "temp", "cache" or "log". It was replaced by an age-based, owner-only, symlink-safe cleanup with preview and confirmation.
- **Stability:**
  - Worker `QThread`s were released while still running in Checksum, File Finder, Duplicate Finder, Organizer, Split/Join, Rename and the Network Tools window. Qt aborts the process when that happens.
  - The network tool base joined its worker thread while holding the lock that the worker needs, so every stop hung for the 10-second join timeout.
- **Honesty:**
  - The Bookmark Manager counted failed adds as successes.
  - The `privacy_tools` history/download engines reported success without deleting anything.
  - Several stylesheets were plain strings containing literal `{token(...)}` text, so they were never applied.
  - Two diagnostics monitors were silently disabled by a missing class name.

### Acceptance coverage

`tests/acceptance/test_family_*.py` adds one real end-to-end workflow per tool family, driven from the hub and sandboxed in `tmp_path`:

- **File management:** File Finder
- **File operations:** Split/Join (byte-identical round trip)
- **Analysis:** File Checksum (SHA-256 equals `hashlib`)
- **Metadata:** File Touch
- **Security:** Encrypt/Decrypt round trip, plus the wrong-password safety check
- **PDF:** Page Administration (reorder, rotate, extract)
- **Privacy:** Data Anonymizer and Privacy Cleaner
- **Network:** Network Scanner against a local socket
- **System:** Process Monitor
- **Preferences:** Preference Portability export/import round trip

The original acceptance file no longer skips (it referenced a non-existent `encryption` tool id) and no longer asserts tautologies.

### Validation

- Release gate: 7/7 PASS.
- Regression, acceptance and the new persistence tests all pass. For the exact numbers, see the release report.
- **Legacy suites outside the gate.** These are the 253 test files under `tests/unit`, `tests/integration`, `tests/harmonization`, `tests/contracts`, `tests/security`, `tests/file_validator` and `tests/file_explorer`. Each file was run in isolation and compared per test against the pre-pass tree.
  - 1,601 tests passed before and about 1,606 pass after.
  - No test that passed before fails now.
  - One file that used to hang now completes: the network tool base, because of the deadlock fix.
  - Many of these legacy tests already failed at collection or target removed APIs, so they need a separate repair-or-retire pass.
  - One legacy test was updated because it asserted the unsafe `/tmp/.Trash-1000` trash fallback, which was removed.
- No interactive desktop acceptance was performed.

### Remaining work

1. Interactive desktop acceptance of the repaired workflows.
2. Boundary ratchets:
   - three hub → tool launchers for tools outside the capability matrix
   - one core → GUI edge
   - the cross-family relocation shims
3. Repair or retire the legacy test suites outside the gate.

## 2026-10-02 debt closure

Release evidence: [debt-closure-2026-10-02.json](../../reports/release/debt-closure-2026-10-02.json). All **8 of 8** checks pass:
- acceptance (39 tests)
- candidate validation
- architecture
- regression (about 310 tests, including the 800×600 layout audit)
- full test suite (about 2,650 more tests)
- ruff: 0 findings
- mypy: 0 errors
- packaging

### Boundary ratchets: all at zero

| Ratchet | 2026-10-01 | 2026-10-02 |
| --- | --- | --- |
| Hub → unregistered tool imports | 3 | 0 (`security-scanner`, `system-information` and `advanced-catalog` registered; matrix now holds 40 tools) |
| Core → GUI imports | 1 | 0 (`src/core/preferences/uap/events.py`; `ThemeManager` subscribes) |
| Cross-family relocation shims | 6 | 0 (shims retired; callers use canonical modules — see the compatibility inventory) |
| Non-existent `src` imports | 0 | 0 |
| Bare legacy imports | 0 | 0 |

### Legacy test suites

Before: 389 legacy test files. Of these, 110 passed, 105 failed at collection, 53 collected nothing, 101 had failures and 20 crashed or timed out. There were also 4 embedded test folders in `src/` and about 1,400 generated reports, ad-hoc scripts and stale configuration files under `tests/`.

After: every test file was repaired or retired.
- **Repaired:** about 77 files.
- **Retired:** about 320 files. They targeted removed modules (for example `file_utilities_2`, `src.file_explorer`, `rfu.hub`), had no assertions, tested only mocks defined in the test file, depended on uninstalled optional packages, or duplicated kept coverage.
- **Removed clutter:** the reports, scripts and stale per-directory configs.
- **Embedded `src` tests:** moved into `tests/integration/` or retired.

The remaining 130 test files hold about 3,000 tests, which pass from the repository root (`pytest`) and from `tests/`. They are hermetic: config, data and database files are byte-identical before and after a full run, and no temp files leak. `tests/pytest.ini` is now a real `[pytest]` section. The collection-ignore hook in `tests/conftest.py` that hid dated legacy files is gone. `.gitignore` no longer hides `tests/**/test_*.py`.

Repairing the tests surfaced about 30 real `src/` bugs, now fixed. Among them:
- Size Analyzer export
- PII and path sanitisers: invalid regex escapes
- a path-traversal check that ran after sanitising
- `LogManager.exception()` wrote nothing
- secure-delete directory removal
- the PDF highlight tool used removed PyMuPDF APIs
- the PDF watermark tool referenced widgets that don't exist
- OOXML namespace parsing in Office metadata
- a metrics-service shutdown deadlock
- network-base start/status races
- Software Maintenance `QTimer().currentTime()` calls

### Click-through and layout

A rendered click-through ran every repaired workflow through the hub under Xvfb, with real Qt mouse and keyboard events, and screenshots were reviewed. It found 16 defects, all fixed. The worst was Split/Join: the "Preview (Dry Run)" button sat under the "Split File" button and performed a real split. The final run recorded 91 steps OK and 0 defects.

A layout audit (`tests/support/layout_audit.py`, regression test `tests/regression/test_layout_800x600.py`) then checked the hub and all 40 tools at 800×600 for:
- clipped or overlapping text
- squeezed widgets
- truncated columns
- horizontal scrolling

Defects in 25 tools were fixed. The shared root causes were an explicit minimum size on the shared buttons and `min-width` in the button style sheets. The audit also found that Advanced Folders rendered an empty window, because it called `setLayout()` on a `QMainWindow`.

### Safety, security and placeholder work

- **Secure Delete:**
  - never follows symlinks, and refuses hard-linked or special files;
  - removes folders bottom-up and keeps a folder that still holds a skipped file;
  - real hex-pattern overwrite, and verification by hash.
- **Encrypt/Decrypt:**
  - a new versioned file format with a salted PBKDF2-HMAC-SHA256 key (600,000 iterations);
  - legacy files still decrypt;
  - writes are atomic.
- **System Information:** export goes through a save dialog, and closing the window stops its worker thread.
- **System Diagnostics:** real bounded checks, health thresholds, a background worker with cancel, a performance sampler and report export.
- **Enhanced Clipboard:** real in-memory history, slots and clipboard text tools; concealed password-manager content is never recorded.
- **Security Preferences:**
  - real settings that Secure Delete, Privacy Cleaner and the idle lock actually read;
  - a real self-check.
- **Office Metadata Editor:** edits core and custom properties in OOXML files atomically, leaving every other zip member unchanged.
- **Software Maintenance:**
  - Analyze, Settings import/save and Log export are real;
  - every update or uninstall command is shown for approval before it runs, and `sudo -n` is used, so it never prompts.

### Remaining

1. About 110 "coming soon" / "will be implemented" messages in hub menus, menu actions and secondary dialogs. Each is honest about being unavailable, but needs a build-or-remove decision.
2. Interactive acceptance on a real desktop, including Windows and macOS. The click-through ran under Xvfb on Linux.
3. `requirements.txt` lists optional packages that are not in the tested environment (pandas, PyYAML, pikepdf, PyPDF2, pyAesCrypt, olefile, pdfkit and others). Tests that needed them were retired, so the features using them are untested.
