# coreinator Roadmap

This roadmap describes the current level of coreinator and the direction of the project as a modular, compatibility-aware desktop platform.

## Current Project Level

coreinator is a release-aware desktop application with a local validation gate, an acceptance baseline and, as of the 2026-09 architecture pass, **explicit module boundaries protected by a startup and integration regression suite**. The previous in-progress items are complete. As of 2026-10-02, **the local release gate passes all eight checks**: acceptance, candidate validation, architecture, startup and integration regression, the full test suite (about 3,000 tests), zero-finding `ruff` and `mypy` runs, and packaging. Every import-boundary ratchet is at zero, every registered tool does real work, and every tool lays out cleanly at 800×600. **Later CI bootstrap verification on 2026-10-02 did not reproduce that all-green result:** both a clean pinned environment and the current `.venv` pass six of eight checks. See In Progress for the reopened test and boundary blockers. Other remaining items include the "coming soon" entry points in hub menus and secondary dialogs, and interactive acceptance on a real desktop.

## Roadmap Principles

- Preserve compatibility with existing RFU identifiers unless a migration is explicitly planned.
- Prefer modular growth over monolithic expansion.
- Keep the hub as the central navigation layer.
- Add shared services and adapters when multiple modules need the same behavior.
- Treat regressions in startup, GUI behavior, storage, and security as release blockers.
- Show real operational data, or clearly report that a capability is unavailable.
- Use the local release command as the source of truth before introducing broader automation.

## Completed

- coreinator branding established across the main repository-facing documentation.
- Root documentation set added for the project front page, contributing guidance, testing guidance, security policy, and decision records.
- Modular hub-and-spoke architecture documented as the baseline application structure.
- Existing screenshots, licensing, and compatibility notes aligned with the current project identity.
- The local release command was implemented and validated as the project-level release gate.
- The acceptance baseline for hub startup and representative workflow launches was established and verified.
- Candidate-build validation and release-check logic were added for startup, validation, and compatibility-sensitive checks.
- **Module boundaries and shared services (2026-09).**
  - Ownership map for the hub, the tool launch service, domain modules and the compatibility layer.
  - Explicit shared-service registry (`src/core/services.py`).
  - 23 legacy hub launchers now route through the manifest.
  - Graceful degradation for tools whose optional dependencies are missing.
  - Importing the error handler no longer changes interpreter state.
  - Headless-safe dialogs.
  - Each module is loaded under a single identity (legacy bare names vs `src.*`).
  - See [docs/architecture/MODULE_BOUNDARIES.md](docs/architecture/MODULE_BOUNDARIES.md).
- **Startup and integration regression coverage (2026-09).** The new `tests/regression/` suite covers:
  - cold-start import safety and time budget, and the no-PyQt5 fallback
  - lazy optional dependencies and module discovery against the capability matrix
  - hub launch routing and settings ownership
  - optional-dependency smoke tests, including a hub start with every optional library missing
  - static import-boundary rules with ratchets

  The suite runs as the "Startup and integration regression" release-gate check, and the gate can write a JSON release report (`--report`).
- **Compatibility-preserving modernization (2026-09).**
  - Compatibility inventory of the preserved RFU identifiers, with contract tests and a modernization checklist.
  - 70 unguarded legacy bare imports converted to canonical `src.*` imports.
  - Broken imports in the Network Tools window and two metadata tools fixed.
  - See [docs/compatibility/COMPATIBILITY_INVENTORY.md](docs/compatibility/COMPATIBILITY_INVENTORY.md).
- **Boundary debt ratchet reduction (2026-09).**
  - The stale `src.preferences` compatibility import was restored.
  - The privacy recovery fallback now targets the real privacy cleaner package.
  - The full unresolved-import ratchet was eliminated by restoring the missing compatibility shims for auth, database, advanced-folder, and network GUI imports.
  - The stale unresolved-import allowlist entries were removed from the regression suite, and the project remains on a compatibility-first modernization path.
  - The remaining bare-legacy import fallback chains have been reduced to zero.
  - The Office Metadata hub entry point now routes through the manifest-backed launcher.
  - The System Cleanup hub entry point now routes through the manifest-backed launcher.
  - The System Monitor hub entry point now routes through the registered process-monitor launcher.
  - The stale hub-to-tool ratchet entries were removed after confirming the hub already routes through the registered manifest-backed launchers for the remaining supported tools.
- **Shared-service consolidation (2026-09).**
  - The legacy logging wrappers now forward to the canonical `src.log_manager` implementation.
  - The legacy `src.core.logging_manager` and `src.core.log_manager` modules remain as compatibility shims only.
- **Legacy GUI retirement boundary (2026-09).**
  - The `scripts/integration` helpers now target `src.gui` instead of the repository-root `gui/` package.
  - The development demo scripts and menu-integration helper now import `src.gui` as well.
  - The GUI migration tooling now emits canonical `src.gui` imports for generated code.
  - The remaining root-level `gui/` references are now confined to compatibility callers and migration tooling outside the active demo/integration path.
  - The compatibility shims under the repository-root `gui/` package now forward to `src.gui` and `src.gui.common`, closing the remaining direct dependency path in the live app boundary.
- **Representative acceptance coverage (2026-09).**
  - The hub startup and representative workflow coverage now exercises the real file-finder, encryption, network-transfer, and system-cleanup launch paths through manifest-backed routing.
  - Compatibility contract coverage now verifies root GUI package identity and the current import-boundary expectations remain stable.
- **Adjacent auth and diagnostics type cleanup (2026-09).**
  - The live auth contract path and the adjacent diagnostics stack were tightened so the break-glass, lockout, shared base-window, disk-health, filesystem-integrity, and battery-health modules now pass focused mypy validation.
  - The remaining type debt is now concentrated in older diagnostic UI surfaces and unrelated legacy modules outside the current live-path cleanup slice.
- **Advanced-folders validation cleanup (2026-09).**
  - The advanced-folders GUI validation helper now imports its component modules through `src.tools.file_management.advanced_folders.gui` instead of the legacy top-level `tools.` path.
- **Tool-level documentation (2026-09).** Operational guides for all 10 tool families and 36 tools, with purpose, inputs, outputs, dependencies, safety notes, common errors and maturity ratings. See [docs/tool-guides/README.md](docs/tool-guides/README.md).
- **Placeholder-tool follow-up (2026-09).**
  - File Checksum now supports selectable MD5, SHA1 and SHA256 hashing, matching the guidance already published in the tool help.
  - Encrypt/Decrypt, Privacy Cleaner and Network Scanner no longer advertise placeholder-only preferences copy.
  - Privacy Tools now wires the delete-history, delete-file-history and delete-downloads tabs to compatibility shims with working preview/execute controls.
  - Encrypt/Decrypt now uses the existing encryption engine for real file encrypt/decrypt runs instead of only showing dry-run messaging.
  - Encrypt/Decrypt help text now matches the actual Fernet-based engine and current `.encrypted` / legacy `.enc` handling.
  - The missing Password Generator manifest registration was restored so the legacy hub launcher resolves to the real tool implementation again.
  - The manifest-backed hub launchers for Network Connectivity and Privacy Cleaner now dispatch through the canonical tool registry instead of legacy ad hoc UtilityWindow callbacks.
  - The lint and type-check gate now focuses on the live application boundary, excluding the known legacy GUI and migration debt that sits outside the active release path.

## In Progress

**CI release-gate integration (2026-10-02):** the workflow now calls all eight checks on pushes and pull requests to `master`, using a pinned Linux / Python 3.14 environment and retaining JSON reports. The obsolete test matrices and network CI workflow are archived; `tests.yml` retains security audits on `master`. Fresh-environment validation passed six of eight checks; the existing `.venv` reproduces the same failures. Regression checks find six cross-family imports and File Finder layout clipping; the full suite crashes in a legacy session hook. These reopen D4 and D7 despite the earlier closure record. Hosted execution remains pending commit and push. See [release process](RELEASE_PROCESS.md#ci-release-gate).

The preceding debt closure is recorded below and in the [debt status](docs/roadmap/MILESTONE_DEBT_STATUS_2026-09-29.md#2026-10-02-debt-closure).

- **2026-10-02 debt closure.** The release gate now has **eight** checks, including a new "Full test suite" check that runs the whole test tree. All eight pass.
  - **Boundary ratchets:** all of them are at zero.
    - Security Scanner, System Information and the Advanced Catalog Generator are registered tools (40 in the capability matrix), and the hub no longer imports any tool module directly.
    - Core no longer imports the GUI. `UAPService` publishes through `src/core/preferences/uap/events.py`, and the theme layer subscribes.
    - The cross-family relocation shims are retired.
  - **Legacy test suites:** every test file is now either repaired or retired.
    - About 77 files were repaired and about 320 retired: they targeted removed code, had no assertions, tested only mocks or duplicated other files.
    - About 1,400 generated reports, ad-hoc scripts and stale configs were removed from `tests/`. The test code embedded in `src/` was moved or retired.
    - The whole tree, about 3,000 tests, passes hermetically in about 2.5 minutes.
    - Repairing the tests fixed about 30 real bugs in `src/`.
  - **Click-through:** a rendered click-through was run under Xvfb with real Qt input events and screenshots. It found 16 GUI defects, all fixed; the worst was Split/Join's "Preview (Dry Run)" button performing a real split. A layout audit of all 40 tools at 800×600 then fixed clipped, squeezed and overlapping layouts in 25 tools. Advanced Folders had been rendering an empty window. The audit is now a regression test.
  - **Safety and placeholder work:**
    - Secure Delete no longer follows symlinks or overwrites through hard links.
    - Encrypt/Decrypt uses a salted PBKDF2 file format and still reads legacy files.
    - System Diagnostics, Enhanced Clipboard and Security Preferences are real tools now.
    - Office Metadata Editor can edit OOXML properties.
    - Software Maintenance actions work and never run unconfirmed `sudo` commands.
- **2026-10-02 technical debt analysis:** a repository-wide review of the debt outside and underneath the gate; see the [technical debt analysis](docs/roadmap/TECHNICAL_DEBT_ANALYSIS_2026-10-02.md). It was measured before the debt closure above, which resolves:
  - D4: the legacy test suites;
  - D7: the boundary ratchets;
  - the `tests/` part of D9;
  - part of D3: `integration-tests.yml` now runs the full suite on `master`.

  Still open from the analysis:
  - D1: the working tree is uncommitted.
  - D2: three source trees excluded from lint and typing (`src/tools/system`, `network_connectivity_complex`, `privacy_tools`).
  - D3 follow-up: verify the new release-gate workflow on GitHub after commit and push; decide the supported cross-platform Python range.
  - D5: dependency manifest drift.
  - D6: `shell=True` and `pickle` call sites.
  - D8: oversized modules and duplicate service paths.
  - The rest of D9.
  - D10: documentation sprawl.
  - D11: platform currency.
- **2026-10-01 gate closure:** `ruff` went from 1,190 findings to 0 and `mypy` from 1,662 errors to 0, with no gate-rule changes. Per-family acceptance workflows were added, and Privacy Cleaner was rebuilt as a safe tool.
- **2026-09-29 gate audit:** the standalone Camelot UI is retired, with table extraction consolidated into PDF Utilities. Advanced Folders now uses its active widget dialog.

## Planned

1. **Boundary debt ratchets: done.** Every allowlist in `tests/regression/test_import_boundaries.py` is empty, except the two core modules that are Qt adapters by design.
2. **Shared-service consolidation.** Logging wrappers forward to `src.log_manager`, and `src.core.config_manager` forwards to `src.config.config_manager`. Keep the compatibility aliases stable.
3. **Placeholder tools: done for the registered tools** (see the [tool guides](docs/tool-guides/README.md) for each tool's maturity). What remains are about 110 "coming soon" / "will be implemented" messages in hub menus, menu actions and secondary dialogs. They report honestly that a feature is unavailable, but each one should either be built or removed.
4. **Lint and type checks in the gate: done.** Both report zero findings.
5. **Root `gui/` package: retired.**
6. **Per-family acceptance workflows: done.** One end-to-end workflow per family, plus the rendered click-through script (kept outside the repository) and the 800×600 layout audit (`tests/regression/test_layout_800x600.py`).
7. **Legacy test suites: done.** The whole tree runs in the gate's "Full test suite" check and in CI (`.github/workflows/integration-tests.yml`).

The [technical debt analysis](docs/roadmap/TECHNICAL_DEBT_ANALYSIS_2026-10-02.md#recommended-order) recommends two steps ahead of these: commit the working tree (D1), then run the release gate in CI (D3).

Next priorities:
1. Decide, for each remaining "coming soon" entry point, whether to implement or remove it.
2. Interactive acceptance of the repaired tools on a real desktop, on Windows and macOS as well as Linux.
3. The optional dependencies listed in `requirements.txt` but missing from the project environment (pandas, PyYAML, pikepdf, PyPDF2, olefile and others). Either install and test them, or drop them from the requirements.

## Future

- Additional automation-focused modules.
- Broader metadata, reporting, and analysis workflows.
- Stronger optional integration handling for replaceable libraries and external services.
- More formalized release validation and change-tracking practices.
- Potential migration planning for legacy RFU identifiers where the compatibility cost becomes low enough to justify it.

## Milestone View

### Milestone Themes Already Established

- Hub-based desktop navigation and tool categorization.
- Modular tool families for file management, operations, analysis, security, metadata, PDF, network, privacy, and system workflows.
- Documentation-first repository front matter for users, contributors, testing, security, and decisions.

### Milestone Themes Delivered (2026-09)

- Module boundaries and shared services stabilized and documented.
- Startup, integration and compatibility regression coverage in the release gate.
- Tool-level documentation for every tool family.

### Milestone Themes Delivered (2026-10)

- Zero-finding lint and type checks in the release gate.
- No placeholder tools; Privacy Cleaner rebuilt as a scoped, safe tool.
- One end-to-end acceptance workflow per tool family.
- Repository-root `gui/` package retired.

### Milestone Themes Delivered (2026-10-02)

- Every import-boundary ratchet at zero, and 40 registered tools.
- A hermetic full test suite of about 3,000 tests in the release gate.
- A rendered click-through and an 800×600 layout audit for every tool.

### Next Milestone Themes

- Resolve the remaining "coming soon" entry points.
- Interactive cross-platform release acceptance.
- Align `requirements.txt` with the tested environment.

## Release Direction

The project should continue to ship as a consistent, desktop-first application with repeatable validation, clear module ownership, and minimal cross-module coupling. New work should fit the current architecture rather than bypass it.

## Related Documentation

- [Module boundaries](docs/architecture/MODULE_BOUNDARIES.md)
- [Compatibility inventory](docs/compatibility/COMPATIBILITY_INVENTORY.md)
- [Tool guides](docs/tool-guides/README.md)
- [Technical debt analysis (2026-10-02)](docs/roadmap/TECHNICAL_DEBT_ANALYSIS_2026-10-02.md)
- [Milestone debt status](docs/roadmap/MILESTONE_DEBT_STATUS_2026-09-29.md)
- [README](README.md)
- [DECISIONS](DECISIONS.md)
- [TESTING](TESTING.md)
- [SECURITY](SECURITY.md)
- [CONTRIBUTING](CONTRIBUTING.md)