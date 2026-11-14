# Core-inator In-Progress Execution Plan

This document recorded the active work that remained after the local release gate and the acceptance baseline were established. **All four workstreams were completed in the 2026-09 architecture pass.** For each workstream, the goal, deliverables and acceptance criteria below are followed by what was delivered and where the evidence lives. Follow-up work has moved to the *Planned* section of [ROADMAP.md](../../ROADMAP.md).

> The earlier revision of this file listed "Tool-Level Documentation" and "Compatibility Preservation" twice under different numbers. Those duplicates have been merged into sections 3 and 4 below.

## Status summary

| # | Workstream | Status | Primary evidence |
| --- | --- | --- | --- |
| 1 | Module boundaries and shared-service cleanup | Complete | [MODULE_BOUNDARIES.md](../architecture/MODULE_BOUNDARIES.md), `src/core/services.py` |
| 2 | Startup, integration and optional-dependency regression coverage | Complete | `tests/regression/` (release-gate check "Startup and integration regression") |
| 3 | Compatibility-preserving modernization | Complete | [COMPATIBILITY_INVENTORY.md](../compatibility/COMPATIBILITY_INVENTORY.md), `src/core/compatibility.py` |
| 4 | Tool-level documentation | Complete | [docs/tool-guides/](../tool-guides/README.md) |

## 1) Module Boundaries and Shared-Service Cleanup

### Goal

Keep the hub as the central navigation layer while reducing hidden coupling between shared services, adapters and tool modules, as the project grows into a multi-module ecosystem (Book-inator, Music-inator, Paper-inator and future domains).

### Deliverables, with outcomes

| Deliverable | Outcome |
| --- | --- |
| Map of hub responsibilities vs tool responsibilities | The ownership map in [MODULE_BOUNDARIES.md](../architecture/MODULE_BOUNDARIES.md) covers the hub, the tool launch service, domain modules, shared services and the compatibility layer. |
| Explicit, reusable shared services | `src/core/services.py` declares 23 services with their canonical owner, accessor, Qt requirement and startup sensitivity, and resolves them lazily with `get_service()`. The core → GUI telemetry dependency now goes through it. |
| Clear ownership for startup-sensitive and compatibility-sensitive paths | The startup-sensitive module table is in the compatibility inventory. The `startup_sensitive` flag is set on each service declaration. |
| Cleanup pass for imports and initialization order | See the list below. |

The cleanup pass made these changes:

- **Hub routing.** 23 hub `open_*` launchers delegate to the manifest launcher, and the PDF tab resolves `pdf-utilities` through the manifest. The Network Scanner launcher could never load its tool before this change.
- **No import-time side effects.** `src.core.error_handler` no longer replaces `sys.excepthook` on import. Entry points call `install_exception_hook()`.
- **Single module identity.** `src/__init__.py` installs the alias finder for the legacy bare names (`core`, `gui`, `rfu`, `tools`, `database`, `file_validator`, `identity`, `log_manager`, `simple_menu_manager`).
- **Family decoupling.** The Privacy Cleaner package no longer eagerly imports the System Cleanup family.

### Acceptance criteria, with results

- **The hub orchestrates rather than absorbing tool logic.** Enforced by `test_hub_does_not_construct_registered_tools_directly` and `test_hub_legacy_launchers_delegate_to_registered_tools`.
- **Shared services are explicit, documented and reused intentionally.** Every non-Qt service is verified to resolve without PyQt5.
- **Startup-sensitive paths stay import-safe and deterministic.** Cold `import main` takes about 0.1 s and loads no optional libraries. Importing services no longer changes global state.
- **Compatibility assumptions are visible.** They are recorded in the inventory and covered by contract tests.
- **The release gate was re-run after the cleanup.** Result: PASS. See [Validation record](#validation-record).

## 2) Regression Coverage for Startup, Integration Boundaries and Optional Dependencies

### Goal

Prevent startup and integration regressions from returning after future changes.

### Deliverables, with outcomes

| Deliverable | Outcome |
| --- | --- |
| Startup regression test for the entry path | `tests/regression/test_startup_import_safety.py` covers: cold import time budget, lazy optional libraries, no-PyQt5 degradation, no side effects on interpreter state, no duplicate module identities after the hub starts, hub construction keeping tool modules lazy, and headless dialog suppression. |
| Integration tests around hub-to-tool boundaries | `tests/regression/test_module_discovery.py` checks that the matrix matches the source, the manifest matches the inventory, lookups resolve by id, name and alias, and hub launchers route through the manifest. `test_import_boundaries.py` enforces the static layer rules. |
| Optional-dependency smoke tests (missing, disabled, partial) | `tests/regression/test_optional_dependencies.py` covers: unavailable tool → `False` plus a reason, the missing-dependency diagnosis, the non-blocking notification, and a hub start with 14 optional libraries blocked. |
| Validation checklist for startup-sensitive changes | [MODERNIZATION_CHECKLIST.md](../compatibility/MODERNIZATION_CHECKLIST.md) |

### Acceptance criteria, with results

- **Startup stays import-safe headless.** Verified in subprocesses both with and without PyQt5.
- **Changes to shared services and hub wiring trigger targeted checks.** The new release-gate check is "Startup and integration regression".
- **Optional-dependency failures degrade gracefully.** Before this pass, `launch_registered_tool` raised `ImportError`, which failed the acceptance baseline in an environment without PyPDF2 or PyMuPDF. It now returns `False` with a reason.
- **The quality gate validates the common regression set.** The suite is hermetic: it uses a temporary config directory and database.

## 3) Compatibility-Preserving Modernization

### Goal

Modernize shared-service behaviour and startup paths without breaking legacy RFU compatibility.

### Deliverables, with outcomes

| Deliverable | Outcome |
| --- | --- |
| Inventory of legacy identifiers, storage paths and config names | 19 identifiers in `src/core/compatibility.py`, mirrored in [COMPATIBILITY_INVENTORY.md](../compatibility/COMPATIBILITY_INVENTORY.md) and pinned by `test_compatibility_contracts.py`. |
| List of startup- and import-sensitive modules | The table in the inventory. |
| Modernization checklist | [MODERNIZATION_CHECKLIST.md](../compatibility/MODERNIZATION_CHECKLIST.md) |
| Guardrails for lazy, headless-safe optional dependencies | `src/core/runtime_env.py` and the regression tests. |
| Record of what changed, what was preserved and what was deferred | See below. |

What was **changed**:

- 70 unguarded bare legacy imports were converted to `src.*`.
- The Network Tools window's relative imports were fixed. It previously always fell back to an empty `QWidget` without its engines.
- `file_touch` and `image_metadata` telemetry now uses the shared service. They previously imported a non-existent module.
- `CommandDispatcher` survives the destruction of its window.

What was **preserved**: every identifier in the inventory, including the QSettings identity `Richard's File Utilities`.

What was **deferred**, tracked as ratchets:

- 47 imports of non-existent modules
- 15 bare-import fallback chains
- consolidation of the duplicate logging and configuration implementations

### Acceptance criteria, with results

- **Compatibility-sensitive behaviour is explicit and tracked.** Contract tests fail on a silent rename.
- **Optional integrations stay lazy and never force GUI import at startup.** Tested.
- **Refactors followed the architecture plan.** Only low-risk, test-protected edits were made.
- **A migration path exists for legacy naming.** It is in the inventory's migration plan for bare imports and the "Changing a preserved identifier" procedure.

## 4) Tool-Level Documentation

### Goal

Make each major module understandable to a new user or maintainer without reading the source tree.

### Deliverables, with outcomes

| Deliverable | Outcome |
| --- | --- |
| Inventory of tool families and entry points | The inventory table in [docs/tool-guides/README.md](../tool-guides/README.md) (36 tools, 10 families, with maturity). |
| One guide per family | Ten guides: file management, file operations, analysis, PDF, metadata, security, privacy, system, network and preferences. |
| Standard sections | Purpose and when to use it, inputs, outputs, dependencies, safety notes, common errors, and entry point. |
| Cross-links from the root documentation and the user guide | README, USER_GUIDE, docs/README and ARCHITECTURE link to the guides. |

### Acceptance criteria, with results

- **Each family has a discoverable document.** Done.
- **The guides are short but actionable.** Each guide flags destructive operations, and placeholder tools are labelled explicitly.
- **The root documents point to the guides.** Done.

## Validation record

These results come from the environment that mirrors the project `.venv` (CPython 3.14, PyQt5 5.15.11, PyMuPDF 1.25.4, pytest 9.1):

| Check | Result |
| --- | --- |
| `python -m coreinator.release_check` | PASS: 5 passed, 2 skipped (ruff and mypy are not installed) |
| `tests/regression` | 140 passed |
| Maintained suites: harmonization, unit/core, acceptance, validation gate and release-check command, together with regression | All passed in one process. Before this pass, the combined run crashed on the import-time exception hook. |

## Related Documentation

- [ROADMAP.md](../../ROADMAP.md)
- [PLANNED_EXECUTION_PLAN.md](PLANNED_EXECUTION_PLAN.md)
- [MODULE_BOUNDARY_WORKSTREAM.md](MODULE_BOUNDARY_WORKSTREAM.md)
- [TESTING.md](../../TESTING.md)
- [DECISIONS.md](../../DECISIONS.md)
- [SECURITY.md](../../SECURITY.md)
- [RELEASE_PROCESS.md](../../RELEASE_PROCESS.md)
