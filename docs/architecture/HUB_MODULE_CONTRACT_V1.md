# Hub/Module Contract v1

This document defines the project’s architectural contract for future growth. It is the governing boundary for the hub, module implementations, shared services, compatibility shims, and startup-sensitive import behavior.

## Contract goals

1. Keep the hub as the navigation layer.
2. Keep module behavior in module-owned code.
3. Keep cross-cutting behavior in shared services.
4. Preserve compatibility without allowing it to spread across the codebase.
5. Make startup safe for the desktop application and for automated runs.
6. Allow optional dependencies to fail gracefully.

## Core rules

### Rule 1: The hub routes; modules execute

The hub may discover, enumerate, and launch tools, but it must not contain the business logic of each tool family. A module is responsible for:

- local validation
- user interaction within its own window
- state transitions and workflow execution
- module-local preferences and lifecycle behavior

The hub may only know the module id, the tool metadata, and whether the tool is available.

### Rule 2: Shared services are explicit and centralized

Anything reused by more than one module must live in a shared service declared in `src/core/services.py`.

Examples include:

- configuration and preference persistence
- logging and telemetry
- application state and lifecycle tracking
- compatibility and import aliasing
- optional dependency checks

If it is not listed there, it should not be treated as a global shared service by default.

### Rule 3: Settings follow ownership

Settings ownership is defined by dependency count and scope:

- Hub settings: session state, menu state, global appearance, and routing state
- Module-specific settings: tool-local preferences and workflow state
- Global shared settings: only when at least two modules or service layers need the same value

Module-local settings must stay module-local. The hub must never implicitly own tool state.

### Rule 4: Startup must be safe

The startup path must remain import-safe and must not require every optional library to be installed.

Startup-safe behavior includes:

- lazy imports for optional dependencies
- guarded fallback flows when a library is missing
- no global state mutation on import
- headless-safe dialog behavior
- explicit error reporting rather than crash-on-import behavior

### Rule 5: Missing dependencies are unavailable, not fatal

When a tool dependency is missing, the tool should appear as unavailable and should explain why it cannot run. The failed import must not abort the application startup or the main hub.

This is a required behavior for future modules such as Book-inator, Music-inator, and Paper-inator.

### Rule 6: Compatibility belongs at the boundary

RFU-era compatibility remains valid only when it is preserved intentionally. Compatibility code belongs at a boundary layer such as:

- `src/core/compatibility.py`
- `src/core/legacy_imports.py`
- explicit adapter modules and shims

It must not spread across modern modules as ad hoc imports.

## Owner matrix

| Concern | Owner |
| --- | --- |
| Hub window, tabs, menu state, routing | Hub |
| Tool business logic | Module |
| Tool UI and workflow execution | Module |
| Global config, logging, and lifecycle | Shared service |
| Module-local preferences | Module |
| Optional dependency placement and fallback logic | Module or shared adapter |
| Compatibility shims | Shared compatibility boundary |
| Startup-sensitive imports | Shared service or entry-point gate |
| User-visible availability state | Hub + launch service |

## Future module checklist

Before merging a new module, confirm all of the following:

1. It lives under `src/tools/<family>/` or a clearly scoped equivalent.
2. It is discoverable through the manifest inventory and not by hardcoded hub imports.
3. It does not import the hub or `main.py` directly.
4. It uses shared services instead of duplicating logging, config, or telemetry.
5. It handles missing optional libraries with a guarded import or fallback path.
6. It owns its own module-local settings and preferences.
7. It exposes a launch contract that the hub can invoke without knowing internal details.
8. It preserves compatibility boundaries and does not add new bare-legacy imports.

## Launch protocol

The hub-to-module contract should follow this pattern:

```text
hub -> launch_tool("tool-id")
launch service -> manifest lookup
launch service -> import target class
launch service -> instantiate module window
launch service -> report availability or failure
module -> own workflow execution
```

The hub must not directly instantiate a registered module. The launch service is the only supported path.

## Shared settings ownership

Shared settings are only valid when they have true cross-module value. The default is:

- module-local state stays local
- global state is explicit and centralized
- settings do not drift across domain modules by accident

This avoids duplication and prevents the hub from becoming the owner of unrelated tool preferences.

## Dependency policy

Every module must declare whether its dependencies are:

- required at startup
- required only when the tool is launched
- optional and degraded gracefully

If a dependency is optional, the module should fail with a structured unavailable state rather than raising at import time.

## Health and status API

Future modules should expose a minimal status contract:

- available or unavailable
- missing dependency name, if relevant
- last known error summary
- capability name or tool id

This lets the hub present a consistent “tool unavailable” message without internal module-specific knowledge.

## Version compatibility policy

Future modules must not invent a new compatibility pattern. They should use the same model already in place for:

- RFU compatibility shims
- startup-safe imports
- manifest-driven launch
- shared service resolution

If a module needs a new integration boundary, the project should add a documented adapter or service rather than branching the hub logic.

## Compliance

This contract is enforced through the project’s architecture checks and regression suite, especially the startup and import-boundary tests. It remains a living document: if a boundary changes intentionally, the change must be reflected here and in the corresponding docs.

## Related documents

- [MODULE_BOUNDARIES.md](MODULE_BOUNDARIES.md)
- [../compatibility/COMPATIBILITY_INVENTORY.md](../compatibility/COMPATIBILITY_INVENTORY.md)
- [../../ARCHITECTURE.md](../../ARCHITECTURE.md)
- [../../ROADMAP.md](../../ROADMAP.md)
