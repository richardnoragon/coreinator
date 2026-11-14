# coreinator Architecture

This document captures the current architecture level of coreinator as a modular desktop application and explains the boundaries that matter for future work.

## Current project level

coreinator is a mature Python and PyQt5 desktop suite with a central hub and multiple tool families. The project has moved beyond prototype work and now needs operational clarity around module ownership, shared services, compatibility, and release gates.

The architecture is intentionally modular rather than monolithic. The hub owns navigation and orchestration, tool modules own their domain logic, and shared services handle cross-cutting concerns only when they are genuinely reused.

## Current architecture priority

The four stabilization workstreams are complete as of 2026-09:

1. Module boundaries and shared services: see [docs/architecture/MODULE_BOUNDARIES.md](docs/architecture/MODULE_BOUNDARIES.md).
2. Startup and integration regression coverage: see `tests/regression/`.
3. Compatibility-preserving modernization: see [docs/compatibility/COMPATIBILITY_INVENTORY.md](docs/compatibility/COMPATIBILITY_INVENTORY.md).
4. Tool-level documentation: see [docs/tool-guides/README.md](docs/tool-guides/README.md).

The boundaries are now **enforced**. The regression suite fails on new cross-layer imports, on the hub constructing registered tools, on duplicate module identities and on silent renames of compatibility identifiers. Existing debt is listed in ratchets that can only shrink. The next priority is to burn that debt down (see ROADMAP.md, *Planned*).

## Hub/Module Contract v1

The operating principle for the project is intentionally simple:

- The hub owns navigation and routing.
- Modules own workflow logic and local state.
- Shared services own cross-cutting behavior used by more than one module.

This contract is formalized in [docs/architecture/HUB_MODULE_CONTRACT_V1.md](docs/architecture/HUB_MODULE_CONTRACT_V1.md).

### Ownership matrix

| Area | Hub | Module | Shared service |
| --- | --- | --- | --- |
| Routing and launch | ✅ | ❌ | ❌ |
| Domain workflows | ❌ | ✅ | ❌ |
| Global appearance and config | ✅ | ❌ | ✅ |
| Module-local settings | ❌ | ✅ | Optional support |
| Startup lifecycle | ✅ | ❌ | ✅ |
| Dependency checks | ✅ via launch service | ✅ per module | ✅ shared adapter |
| Compatibility boundaries | ✅ policy | ❌ | ✅ adapter layer |

### Required rules

1. The hub must not directly instantiate a registered tool.
2. Module-local state stays in the module and its preference contract.
3. A setting is global only if more than one module depends on it.
4. Optional dependencies must degrade gracefully instead of breaking startup.
5. Compatibility shims stay at the edge and do not spread across the app.

These are the rules future modules like Book-inator, Music-inator, and Paper-inator are expected to follow.

## High-level structure

```text
main.py
├── application bootstrap and version metadata
├── lazy startup patterns for optional services
└── hub launch and tool dispatch

src/
├── __init__.py                      # installs legacy import aliases (single module identity)
├── tabbed_hub.py                     # primary hub/window container
├── core/                            # application services, config, registry, lifecycle
│   ├── services.py                  #   explicit shared-service registry
│   ├── compatibility.py             #   preserved RFU identifiers (contract-tested)
│   ├── legacy_imports.py            #   core./gui./rfu./tools. → src.* aliasing
│   └── runtime_env.py               #   headless/automation detection
├── gui/                             # shared UI primitives and hub-level UI services
├── rfu/                             # compatibility and localization helpers
├── tools/                           # domain-specific tool implementations
└── utilities/                       # legacy or compatibility-oriented helpers

scripts/
├── maintenance/                     # database, install, environment checks
├── verification/                    # release and quality validators
└── development/                     # demos and maintenance utilities
```

## Core architectural pattern

### 1. Hub-first orchestration

The central hub owns:
- tool catalog exposure
- user navigation
- window lifecycle and reopen behavior
- global status updates and compatibility-safe fallback logic

The hub is responsible for routing user intent into the right tool. It should not absorb tool-specific logic that belongs to a domain module.

### 2. Tool modules own domain behavior

Tool modules are organized by functional domain, including:
- file management
- file operations
- analysis
- PDF tools
- privacy and security
- network
- system tools
- metadata and content utilities

Each tool exposes a GUI surface and the lifecycle is managed by the manifest + launch system rather than by workload-specific branching in the hub.

### 3. Shared services stay explicit

Every shared service is declared in `src/core/services.py` with its canonical owner module and accessor, and whether it needs Qt or sits on the startup path. `get_service(name)` resolves one lazily. The full table is in [MODULE_BOUNDARIES.md](docs/architecture/MODULE_BOUNDARIES.md#shared-services).

Shared services include:
- configuration management
- logging and telemetry
- tool manifest and inventory registration
- preference and session state
- audit and lifecycle tracking

These are intentionally centralized so they can be updated consistently when behaviors change. They are not supposed to become hidden dependencies of every tool.

## Current module boundaries

### Hub and navigation boundary

The hub is responsible for:
- main window composition
- tool discovery and launch
- shared menu and status behavior
- global compatibility overlays

It should not contain long-lived business logic for each tool family.

### Registry and lifecycle boundary

The registry and lifecycle layer sits between UI discovery and actual tool construction:
- `src/core/tool_manifest.py` defines canonical built-in tool metadata
- `src/core/tool_inventory.py` governs inventory authority
- `src/core/tool_lifecycle.py` resolves requests and imports tool classes
- `src/gui/tool_catalogue.py` launches and reuses windows. When a tool's entry point cannot be imported (for example, an optional dependency is missing), it returns `False` with a reason instead of raising, and `notify_tool_unavailable` tells the user without blocking headless runs.

The hub's legacy `open_*` methods delegate to `launch_tool("<tool-id>")`. The hub imports no registered tool module directly, and a regression test enforces this.

This boundary reduces direct wiring mistakes and keeps launch requirements explicit.

### Startup-sensitive and compatibility boundary

The startup path is intentionally lazy. The codebase avoids eager initialization of optional services in `main.py` and centralizes compatibility-safe startup checks. This matters because modules such as database services, PDF helpers, and networking integrations can fail independently without taking down the entire application.

Three startup rules are now enforced by `tests/regression/test_startup_import_safety.py`:

- `import main` loads no optional or heavy library, and neither does constructing the hub.
- Importing a shared service never changes interpreter-wide state. The global exception hook is installed explicitly by the entry points (`install_exception_hook()`).
- Shared services never block on a modal dialog in headless or automated runs (`src/core/runtime_env.py`).

## Shared services in practice

The app currently relies on a small set of shared service categories:

- configuration + persistence
- application state orchestration
- lifecycle tracking for tool windows
- preference and appearance support
- compatibility wrappers for RFU-era naming and storage assumptions
- optional dependency handling and graceful degradation

These services should be treated as stable integration points and should not be duplicated inside each tool family.

## Compatibility and RFU boundaries

coreinator continues to carry compatibility obligations from its RFU heritage. The project should preserve:
- legacy paths when they remain in use
- compatibility identifiers that are still referenced by config or scripts
- migration documentation when a naming or storage change is deliberate

This is a compatibility boundary, not a rewrite target. The project should modernize carefully and only remove legacy behavior when the migration path is documented and validated.

## Current risks and cleanup targets

Each of the original architecture risks now has a guard:

| Risk | Guard |
| --- | --- |
| Tool inventories and runtime import paths drifting apart | `tests/regression/test_module_discovery.py` |
| Optional dependencies treated as always installed | Graceful launch degradation, plus `tests/regression/test_optional_dependencies.py` |
| Hub behaviour absorbing tool-level logic | Manifest-only launching, plus boundary tests |
| Compatibility wrappers becoming implicit | `src/core/compatibility.py`, plus contract tests |
| Release gates too manual to repeat | `python -m coreinator.release_check --report` |

The remaining cleanup targets are the ratcheted debt lists in `tests/regression/test_import_boundaries.py` and the duplicate logging and configuration implementations.

## Boundary rules for future work

When adding or reshaping modules, follow these rules:

- Keep tool-specific logic in tool modules, not in the hub.
- Keep shared services limited to support functions reused by multiple domains.
- Keep optional integrations behind lazy adapters or explicit fallbacks.
- Treat startup-sensitive imports as a compatibility boundary, not a convenience feature.
- Preserve RFU compatibility unless clear migration planning is in progress.
- Prefer directory and manifest ownership over ad hoc imports.
- Import through canonical `src.*` names, never bare legacy names.
- Declare new shared services in `src/core/services.py`.
- Follow the [modernization checklist](docs/compatibility/MODERNIZATION_CHECKLIST.md) for startup-sensitive changes.

## Release-readiness implication

The current architecture is stable enough for disciplined release work. The project should now focus on:
- tighter module boundaries
- stronger startup and compatibility checks
- consistent candidate validation before release

This keeps the application platform coherent while allowing new workflows to be added safely.
