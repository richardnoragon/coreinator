# Module Boundary Workstream

This workstream is the first and highest-priority architecture task for the project as it expands from a single hub application into a broader ecosystem of modules.

> **Status: complete (2026-09).** The outcomes are in [MODULE_BOUNDARIES.md](../architecture/MODULE_BOUNDARIES.md). It has the ownership map, the shared-service registry, answers to every decision question below, the enforced rules and the new-module checklist. All six work-order steps were carried out, and the release gate passed afterwards.

## Goal

Define clear responsibility boundaries between:

- the hub
- each domain module
- shared services
- compatibility layers

Without this, each new module will accumulate hidden dependencies and duplicated ownership.

## Why this comes first

The cost of unclear ownership grows with every new module. If the hub, Book-inator, Music-inator, Paper-inator, and future modules all decide their responsibilities differently, the result is duplicated state, inconsistent settings, and fragile launch behavior.

## Ownership model

### Hub responsibilities
The hub owns:

- application startup and initial navigation
- tool discovery and display in the main interface
- top-level navigation and routing between tools
- shared status messaging and global actions
- global compatibility warnings or safe fallback behavior

The hub should not own the implementation details of a specific tool module.

### Module responsibilities
A domain module owns:

- its own domain-specific UI
- local input/output logic
- module-specific workflows and validation
- module-specific state that is not used broadly across the application
- direct interactions with the files, data, or services relevant to that module

A module should not become a second hub with hidden global logic.

### Shared service responsibilities
Shared services own:

- configuration and persisted settings
- manifest and inventory registration
- lifecycle tracking and runtime bookkeeping
- logging and audit patterns
- common utility behavior used by multiple modules
- optional dependency handling and adapter logic

Shared services must be explicit, discoverable, and narrow in scope.

### Compatibility responsibilities
The compatibility layer owns:

- legacy RFU naming and path assumptions
- migration warnings and compatibility flags
- fallback adapters for older storage conventions
- explicit translation between old and new config contracts

Compatibility logic should be deliberate and documented rather than scattered across modules.

## Decision questions for the next phase

The next boundary pass should answer these questions explicitly:

- What belongs to the hub and what belongs to each domain module?
- Which settings are global and which are module-local?
- Which services are shared and which stay private to a module?
- Which user state belongs to the app, and which belongs to a specific tool?
- What data or preferences should be persisted centrally versus locally?
- Which APIs should future modules use to interact with shared services?
- Where do optional dependency fallbacks live?
- Which compatibility paths are still required and which ones are safe to deprecate?

## Success criteria

The work is complete when the following are true:

- the hub is clearly the orchestrator, not a hidden implementation layer
- each module has a clear contract with the rest of the application
- shared services are intentionally centralized instead of duplicated
- compatibility assumptions are documented and preserved when needed
- startup and launch behavior are predictable as new modules are added

## Work order

1. Inventory the current module and service responsibilities.
2. Draw the ownership boundary for the hub, each module, and shared services.
3. Define the contract each module must follow when interacting with the hub.
4. Identify global settings and state that should move into shared services.
5. Tag compatibility-sensitive paths and decide whether they stay, migrate, or deprecate.
6. Re-run the startup and integration checks after the boundary decisions are implemented.

## Related documentation

- [ROADMAP.md](../../ROADMAP.md)
- [ARCHITECTURE.md](../../ARCHITECTURE.md)
- [docs/roadmap/IN_PROGRESS_EXECUTION_PLAN.md](IN_PROGRESS_EXECUTION_PLAN.md)
- [docs/roadmap/PLANNED_EXECUTION_PLAN.md](PLANNED_EXECUTION_PLAN.md)
- [docs/architecture/MODULE_BOUNDARIES.md](../architecture/MODULE_BOUNDARIES.md)
