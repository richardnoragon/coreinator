# Module Boundaries and Shared Services

This page is the output of roadmap item 1: module-boundary cleanup for the hub, shared services and domain integrations. It records who owns what, which shared services exist and how to reach them, and which rules the regression suite enforces. It answers the decision questions in [MODULE_BOUNDARY_WORKSTREAM.md](../roadmap/MODULE_BOUNDARY_WORKSTREAM.md).

## Layers

```text
main.py / src/main.py            entry points: QApplication, login gate, install_exception_hook()
        │
src/tabbed_hub.py (RFUHub)       HUB: navigation, tabs, status bar, launch routing
        │  launch_tool("<tool-id>")
        ▼
src/gui/tool_catalogue.py        TOOL LAUNCH SERVICE: manifest lookup → import → window → lifecycle
        │  resolve_tool_class(module_path, class_name)
        ▼
src/tools/<family>/...           DOMAIN MODULES: one family per directory, own UI + logic
        │  get_service(...) / declared accessors
        ▼
src/core, src/config, src/database, src/rfu, src/gui (shared)   SHARED SERVICES
```

Dependencies point **downward only**. Shared services never import tools or the hub. Tools never import the hub or the entry point. The hub reaches tools only through the manifest launcher.

## Ownership map

### Hub (`src/tabbed_hub.py`, `main.py` window)

The hub owns:

- window composition, tabs, menus and the status bar
- tool discovery display: the catalogue tree and category tabs built from `ToolManifestRegistry.builtins()`
- routing user intent to `launch_tool("<tool-id>")`
- telling the user when a tool is unavailable (`notify_tool_unavailable`)
- session-level UI such as login, preferences entry points and interface mode

The hub does **not** own:

- constructing tool classes (23 legacy `open_*` methods now delegate to the launcher)
- tool business logic
- tool-specific settings

### Tool launch service (`src/gui/tool_catalogue.py`)

This service owns:

- manifest lookup by id, display name or alias
- import through `resolve_tool_class`
- graceful degradation: it returns `False` and records `hub._last_tool_unavailable` with a reason such as `missing dependency 'PyPDF2'`
- window reuse for already-open tools
- wrapping plain widgets in `UtilityWindow`
- font tokens, localization binding, `ToolRuntime` and command dispatch

### Domain modules (`src/tools/<family>/`)

Each domain module owns:

- its UI and workflows
- input validation, file I/O and domain state
- module-local preferences through a `PreferenceContract` category (plugins get `plugin-<tool-id>`)

A tool is reachable when it appears in `docs/tool-capability-matrix.json`. There are 36 built-in tools in 10 families. See the [tool guides](../tool-guides/README.md).

### Shared services

These are declared in [`src/core/services.py`](../../src/core/services.py) and resolved lazily with `get_service(name)`, or by importing the declared accessor.

| Service | Canonical accessor | Purpose | Flags |
| --- | --- | --- | --- |
| `configuration` | `src.config.config_manager.get_config_manager` | Persisted application settings (`rfu_config.json`) and typed accessors. | startup |
| `logging` | `src.log_manager.get_log_manager` | Application log files, rotation and named loggers (`RFU.*`). | startup |
| `error_handling` | `src.core.error_handler.get_error_handler` | Central error logging, audit records and user-facing error dialogs (headless-safe). | startup |
| `audit_trail` | `src.core.audit_trail.get_audit_trail` | Redacted audit events for file, security and config operations. | — |
| `observability` | `src.core.observability.ObservabilityService` | Structured error, warning and info records with tool context. | — |
| `telemetry` | `src.gui.telemetry.emit_telemetry` | Schema-checked UI telemetry events. Never raises into callers. | — |
| `operations` | `src.core.operations.operation` | Correlated operation timing with one terminal telemetry event. | — |
| `runtime_environment` | `src.core.runtime_env.is_headless` | Headless and automation detection. Gates modal dialogs. | startup |
| `legacy_imports` | `src.core.legacy_imports.install_legacy_import_aliases` | One module identity for legacy bare imports (`core.*`, `gui.*`, `rfu.*`, `tools.*`, ...). | startup |
| `tool_inventory` | `src.core.tool_inventory.load_inventory` | Reads `docs/tool-capability-matrix.json`, the built-in tool authority. | startup |
| `tool_manifest` | `src.core.tool_manifest.ToolManifestRegistry` | Registered tool identities, aliases and window constraints. | startup |
| `tool_lifecycle` | `src.core.tool_lifecycle.ToolRuntimeTracker` | Tool class resolution and runtime bookkeeping with audit events. | startup |
| `tool_launch` | `src.gui.tool_catalogue.launch_registered_tool` | The only supported way for a hub layout to open a tool window. | Qt |
| `tool_plugins` | `src.core.tool_plugins.load_manifest` | User-loaded plugin manifests, kept separate from built-ins. | — |
| `plugin_contracts` | `src.core.plugin_contracts.install_contracts` | Namespaced plugin preferences, telemetry schemas and menu commands. | — |
| `application_state` | `src.core.application_state.build_application_state` | Wires config, logging, audit and lifecycle services for a hub instance. | startup |
| `preferences` | `src.core.preferences.manager.PreferenceManager` | Typed per-user preferences with legacy JSON and QSettings migration. | — |
| `appearance` | `src.core.preferences.uap.service.UAPService` | Unified appearance profile (fonts, geometry) applied to tool windows. | Qt |
| `localization` | `src.rfu.localization.service` | UI string catalogue, runtime locale switching and widget binding. | Qt |
| `font_tokens` | `src.rfu.font_tokens.get` | Named typography tokens applied consistently to widgets. | Qt |
| `database` | `src.database.database_manager.get_database_manager` | SQLite access for sessions, usage history and audit persistence. | — |
| `tool_handoffs` | `src.core.tool_handoffs.handoff` | Passing a document artifact from one tool window to another. | — |
| `workflows` | `src.core.workflows.inspect_files` | Cancellable, progress-reporting file inspection and report export. | — |

**Flags:** *startup* means the service is on the `main.py` startup path, so changes to it must pass `tests/regression`. *Qt* means the service needs PyQt5. Every service without the Qt flag must import and resolve with PyQt5 absent, and a regression test enforces this.

`legacy_aliases` on each declaration lists older or duplicate modules (for example `src/core/log_manager.py` and the root `config_manager.py`). New code must not import them. Consolidating them is tracked in the [compatibility inventory](../compatibility/COMPATIBILITY_INVENTORY.md#known-compatibility-gaps-and-debt).

### Compatibility layer

The compatibility layer consists of `src/core/compatibility.py` (the preserved RFU identifiers), `src/core/legacy_imports.py` (single module identity), the root `core/` shim and the top-level `tabbed_hub.py` shim. See [COMPATIBILITY_INVENTORY.md](../compatibility/COMPATIBILITY_INVENTORY.md).

## Answers to the boundary decision questions

| Question | Decision |
| --- | --- |
| What belongs to the hub, and what to each module? | See the ownership map. The hub routes and composes. Modules implement. |
| Which settings are global, and which are module-local? | Global settings live in `configuration` (`rfu_config.json`) and `appearance` (UAP profile). Module-local settings live in a `PreferenceContract` category owned by the tool, or `plugin-<id>` for plugins. Tool manifests carry constraints only, never user state (test-enforced). |
| Which services are shared, and which stay private? | The ones declared in `src/core/services.py` are shared. Anything else under `src/tools/<family>` is private to that family. |
| Which user state belongs to the app, and which to a tool? | App state: session, login, pinned tabs, usage history (database). Tool state: the tool's own preference category and window. |
| What is persisted centrally, and what locally? | Central: `config/`, `data/rfu_database.db`, QSettings under the preserved identity. Local: tool exports and reports written where the user chooses. |
| Which APIs should future modules use? | The declared accessors above, and nothing else. `get_service(name)` works when you need late binding. |
| Where do optional-dependency fallbacks live? | Inside the tool module (a guarded import). A missing entry-point dependency is reported by the launch service (`describe_tool_import_failure`). The hub never special-cases a library. |
| Which compatibility paths are required, and which can be deprecated? | Required: every *preserved* row in the inventory. Deprecated: bare legacy imports (`core`, `gui`, `rfu`, `tools`, ...). The root `gui/` package and the cross-family relocation shims were retired. |

## Enforced rules

The regression suite lives in `tests/regression/` and runs as the release-gate check named "Startup and integration regression". A **ratchet** means the current debt is listed explicitly and the list can only shrink. Every ratchet reached zero on 2026-10-02, so those rules are now effectively hard rules; the empty allowlists stay in place so a new violation fails with a clear message.

| Rule | Test | Kind |
| --- | --- | --- |
| Shared core never imports tools, the hub or `main` | `test_import_boundaries::test_core_never_imports_tools_hub_or_entry_point` | hard |
| Tools never import the hub or `main` | `test_tools_never_import_the_hub_or_entry_point` | hard |
| Shared `src.gui` and `src.rfu` never import tool modules | `test_shared_gui_and_rfu_layers_never_import_tool_modules` | hard |
| The hub never constructs a *registered* tool directly | `test_module_discovery::test_hub_does_not_construct_registered_tools_directly` | hard |
| Legacy hub `open_*` launchers delegate to registered tool ids | `test_hub_legacy_launchers_delegate_to_registered_tools` | hard |
| Every inventory entry point exists in source, and the manifest equals the inventory | `test_module_discovery` | hard |
| Core imports PyQt5 unguarded only in Qt adapters | `test_core_does_not_import_pyqt5_unguarded_outside_qt_adapters` | allowlist (2 Qt adapters, by design) |
| Core → GUI imports | `test_core_to_gui_dependencies_are_ratcheted` | hard (0 since 2026-10-02) |
| The hub imports unregistered legacy tools directly | `test_hub_only_imports_unregistered_tools_directly` | hard (0 since 2026-10-02) |
| Cross-family tool imports (relocation shims) | `test_cross_family_tool_imports_are_ratcheted` | hard (0 since 2026-10-02) |
| Imports of non-existent `src` modules | `test_unresolved_internal_imports_are_ratcheted` | hard (0) |
| Bare legacy imports | `test_bare_legacy_imports_are_ratcheted` | hard (0) |
| No module is loaded under two names after hub start | `test_startup_import_safety` | hard |

## Changes made in this cleanup pass

- **Launch path.** 23 hub `open_*` methods now delegate to `launch_tool("<tool-id>")`, which removed about 460 lines of duplicated construction code from the hub. One of them, `open_network_scan`, used a relative import that escaped the `src` package, so it could never load its tool. The embedded PDF tab resolves `pdf-utilities` through the manifest.
- **Graceful degradation.** `launch_registered_tool` returns `False` with a reason when a tool's entry point cannot be imported, instead of raising. Both hub layouts share `notify_tool_unavailable`.
- **Explicit shared services.** `src/core/services.py` declares the shared services. The core → GUI telemetry dependency in `operations` and `plugin_contracts` now goes through it.
- **No global side effects on import.** `src.core.error_handler` no longer replaces `sys.excepthook` when imported. The entry points call `install_exception_hook()`. Modal error dialogs are suppressed in headless or automated runs (`src/core/runtime_env.py`), and the shared `Modal` and `ConfirmationModal` components auto-reject there.
- **Single module identity.** The legacy names `core`, `gui`, `rfu`, `tools`, `database`, `file_validator`, `identity`, `log_manager` and `simple_menu_manager` resolve to the canonical `src.*` modules, which removes duplicate singletons. 70 unguarded bare imports were rewritten to `src.*`.
- **Family decoupling.** The Privacy Cleaner package no longer eagerly imports the System Cleanup tool.
- **Robustness.** `CommandDispatcher.refresh` ignores focus changes after its window is destroyed. Before this fix, a Qt slot raised `RuntimeError`, which aborts the process under PyQt5.

## Checklist for a new module or tool

1. Add a row to `docs/tool-capability-matrix.json` (id, display name, module path, class, category, aliases) and bump `_meta.tool_count`.
2. Put the code under `src/tools/<family>/`. Do not import other families. Move shared behaviour into a service declared in `src/core/services.py`.
3. Import optional libraries inside the functions that use them, or in guarded blocks, so the entry-point class stays importable. Missing libraries are then reported as "unavailable" instead of crashing.
4. Use the declared accessors for config, logging, audit, telemetry and preferences.
5. Do not add hub code. The catalogue picks the tool up from the matrix.
6. Add a tool guide section in `docs/tool-guides/`.
7. Run `python -m pytest tests/regression -q` and the release gate.

## Related documentation

- [ARCHITECTURE.md](../../ARCHITECTURE.md)
- [Compatibility inventory](../compatibility/COMPATIBILITY_INVENTORY.md)
- [Modernization checklist](../compatibility/MODERNIZATION_CHECKLIST.md)
- [TESTING.md](../../TESTING.md)

## Changes made in the 2026-10-02 debt closure

- **Registered launchers only.** Security Scanner (`security-scanner`), System Information (`system-information`) and the Advanced Catalog Generator (`advanced-catalog`) are registered in the capability matrix (40 tools). Their hub `open_*` methods delegate to `launch_tool`, so the hub no longer imports any tool module directly.
- **Core no longer depends on the GUI.** `UAPService` publishes appearance changes through `src/core/preferences/uap/events.py` (standard library only). `ThemeManager.instance()` subscribes and re-emits them as the `uap_font_changed` / `uap_geometry_changed` Qt signals.
- **Relocation shims retired.** `src.tools.file_operations.{catalog,file_finder,organize}`, `src.tools.privacy.privacy_cleaner.system_cleanup[_gui]` and the `src.tools.advanced_folders` namespace are gone. The namespace redirected its `__path__` into `file_management/advanced_folders`, so the same files could load under two module names. Callers use the canonical modules: `src.tools.file_management.{advanced_catalog.catalog_tool,finder,organizer}`, `src.tools.system.system_cleanup.*` and `src.tools.file_management.advanced_folders.*`.
- **Hub relaunch.** `relaunch_tool_window` resolves any registered tool by id, display name or alias through `ToolManifestRegistry.lookup`.
