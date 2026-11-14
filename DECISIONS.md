# coreinator Decisions

This document records the current project level and the decisions that shape how coreinator is built, organized, and maintained.

## Current Project Level

coreinator is a mature, modular Python and PyQt5 desktop application with a hub-based UI, multiple specialized tool families, established documentation, and a maintained testing workflow. The project is past the prototype stage and is now being managed as a structured desktop platform with compatibility constraints and clear contribution rules.

## Decision Log

### 1. Product Identity

- The public product name is **coreinator**.
- RFU remains in legacy identifiers, storage names, and compatibility paths where changing it would risk breaking existing behavior.
- New user-facing text should prefer coreinator.

### 2. Licensing

- The repository is treated as a proprietary personal project.
- `LICENSE` is the source of truth for usage terms.
- The README should describe the project as proprietary rather than open source.

### 3. Application Entry and Hub Model

- `main.py` is the primary application entry point.
- The application uses a hub-and-spoke layout where the hub coordinates access to the tool families.
- Tool windows should remain focused on one domain and register into the hub rather than duplicating app-wide navigation logic.

### 4. Plugin and Module Organization

- Tool capabilities are organized into modules and categories instead of a single monolithic code path.
- New behavior should land in the owning tool module whenever possible.
- Shared behaviors should move into shared services or adapters rather than being copied across tools.

### 5. Database Relationships

- SQLite-backed persistence is used where the feature needs local state, audit trails, or structured configuration.
- Database access should flow through a dedicated manager or service rather than direct ad hoc calls from UI code.
- Schema changes should preserve existing compatibility identifiers unless a migration is explicitly planned.

### 6. Shared Services

- Configuration, logging, validation, and other cross-cutting concerns should live in shared services.
- Shared services should expose stable interfaces that tool modules can depend on without knowing implementation details.
- UI components should not own cross-cutting business logic when a shared service already exists.

### 7. Adapters and Integration Boundaries

- Adapters are the preferred boundary between the hub, shared services, and tool-specific modules.
- Platform-specific or legacy compatibility behavior should stay behind adapter layers.
- New integrations should translate between domain-specific tool logic and shared application services rather than bypassing them.

### 8. Event Communication

- Event-driven communication is preferred for UI updates, tool coordination, and cross-module signaling.
- Signals and callbacks should be used for user-interface state changes instead of direct tight coupling.
- Cross-module communication should stay explicit and narrow so modules can evolve independently.

### 9. Testing and Quality Gates

- Python changes should be validated with targeted pytest runs when practical.
- GUI-related changes should be verified in the application when possible.
- Documentation-only changes should still be checked for link and path correctness.
- Changes should not be merged if they introduce avoidable regressions or unacknowledged compatibility breaks.

### 10. Branching, Commits, and Pull Requests

- Work should happen on short-lived topic branches.
- Commits should be small, imperative, and focused on a single logical change.
- Pull requests should explain the change, list validation performed, and mention compatibility concerns when relevant.

### 11. Future Extensibility

- New features should be added in a way that preserves the hub architecture and avoids reintroducing a monolith.
- Tool registration, shared services, and adapters should stay extensible so new modules can be added with minimal impact.
- Compatibility with existing RFU paths and stored identifiers should be retained until a deliberate migration plan exists.

### 12. Shared-Service Registry (2026-09)

- Every shared service is declared once in `src/core/services.py`, with its canonical owner module and accessor.
- New code reaches a shared service through its declared accessor or `get_service(name)`, never through a duplicate implementation.
- Services without the `requires_qt` flag must import without PyQt5.

### 13. Manifest-Only Tool Launching (2026-09)

- Hub layouts open registered tools only with `launch_tool("<tool-id>")`, backed by `src/gui/tool_catalogue.launch_registered_tool`.
- A tool whose entry point cannot be imported is reported unavailable, with a reason, and the launcher returns `False`. Missing optional dependencies never raise into the hub.
- The hub never imports a registered tool module directly. A regression test enforces this.

### 14. No Global Side Effects on Import (2026-09)

- Importing a module must not change interpreter-wide state: exception hooks, the working directory, dialogs or threads.
- The global exception hook is installed explicitly by the entry points (`install_exception_hook()`).
- Shared services check `src.core.runtime_env.interactive_dialogs_allowed()` before showing a blocking modal dialog. The shared `Modal` and `ConfirmationModal` components return *Rejected* in headless runs.

### 15. Single Module Identity for Legacy Import Names (2026-09)

- Legacy bare names (`core`, `gui`, `rfu`, `tools`, `database`, `file_validator`, `identity`, `log_manager`, `simple_menu_manager`) are aliased to the canonical `src.*` modules by `src.core.legacy_imports`, so no file is executed twice.
- New code imports `src.*` names. Existing bare imports are tracked by a ratchet.
- `main`, `tabbed_hub`, `config_manager`, `config`, `utilities` and `data` are not aliased, because different root-level modules use those names.

### 16. Compatibility Identifiers Are Contracts (2026-09)

- The RFU-era identifiers in `src/core/compatibility.py` are compatibility contracts. Contract tests fail if one disappears from its declared location.
- Changing one requires a documented migration (see the [modernization checklist](docs/compatibility/MODERNIZATION_CHECKLIST.md)).

### 17. Boundary Debt Is Ratcheted (2026-09)

- Known boundary violations are listed explicitly in the regression tests, and each list may only shrink.
- Fixing a violation includes deleting its allowlist entry.

## Working Principles

- Prefer preserving compatibility over unnecessary renaming.
- Prefer small, modular changes over broad rewrites.
- Prefer explicit boundaries between the hub, services, adapters, and tool modules.
- Prefer documentation updates when user-facing behavior or expectations change.

## Open Questions

- Which legacy RFU identifiers, if any, should eventually be migrated instead of preserved? (The candidates are listed in the [compatibility inventory](docs/compatibility/COMPATIBILITY_INVENTORY.md). None is scheduled yet.)
- Which modules are considered stable enough to expose as long-term platform boundaries? (Provisional answer: the services declared in `src/core/services.py` and the manifest launcher.)
- Should the placeholder tools (Encrypt/Decrypt, Privacy Cleaner, Network Connectivity, Network Scanner) be implemented or removed from the capability matrix?
- When should the current proprietary stance be expanded into a more formal internal policy document?