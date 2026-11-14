# Core-inator Planned Execution Plan

This document records the work that is still ahead after the project established its current local release gate and acceptance baseline. The project is no longer in its earliest discovery phase; the remaining work is primarily about architecture hardening and operational discipline.

The current execution order is:

1. Module boundaries and shared-service cleanup
2. Startup and integration regression coverage
3. Compatibility-preserving modernization
4. Tool-level documentation

This order reflects the reality of the current codebase: the release and acceptance baseline already exists, so the highest-value remaining work is making the architecture cleaner, protecting it with regression checks, and only then modernizing and documenting the ecosystem.

## Status (2026-09)

| Section | Status | Evidence |
| --- | --- | --- |
| 1. Module boundaries and shared services | Complete | [MODULE_BOUNDARIES.md](../architecture/MODULE_BOUNDARIES.md) |
| 2. Startup and integration regression coverage | Complete | `tests/regression/` (release-gate check) |
| 3. Release validation for candidate builds | Complete | New gate check, `--report` JSON release record, candidate checks `module_identity_ok` and `shared_services_ok`. CI still calls the same command. |
| 4. Acceptance coverage for key user workflows | Partially complete | The hub launch path and optional-dependency degradation are covered. The acceptance matrix of one representative workflow per tool family is still open (see ROADMAP *Planned*). |

The next planned work is listed in [ROADMAP.md](../../ROADMAP.md#planned).

## 1) Stabilize Module Boundaries and Shared Services

This is the first and highest-priority architectural step because the application is moving from a single hub with a few tools into a broader ecosystem with multiple modules and shared responsibilities. If ownership is unclear now, every future module will inherit the same ambiguity.

### Goal

Keep the application architecture coherent as the project grows by enforcing clearer boundaries between the hub, shared services, and tool-specific modules.

### Scope

This work focuses on the architecture-level concerns already called out in the roadmap and the project decisions documents:

- shared services and adapters
- startup-sensitive import paths
- optional dependency handling
- legacy compatibility surfaces
- reducing cross-module coupling where it is currently too loose

### Deliverables

- An architecture map for the hub, shared services, and tool layers
- A list of service boundaries that should remain stable
- A registry of startup-sensitive or compatibility-sensitive modules
- A checklist for new modules to follow when integrating with the hub

### Acceptance Criteria

- The hub remains the central navigation layer without absorbing too much tool logic
- Shared services are explicit and documented rather than hidden in arbitrary modules
- Optional dependencies are isolated behind adapter or lazy-loading patterns
- Known compatibility assumptions are either preserved or explicitly migrated with a documented strategy

### Suggested Work Order

1. Identify which modules currently touch the hub and shared services most frequently.
2. Map startup-sensitive and configuration-sensitive paths.
3. Define the boundary rules for new shared services, adapters, and tool modules.
4. Update the docs and project decisions when a boundary changes intentionally.
5. Review the module map before any broader feature expansion.

### Key Inputs

- [DECISIONS.md](../../DECISIONS.md)
- [README.md](../../README.md)
- [ARCHITECTURE.md](../../ARCHITECTURE.md)

---

## 2) Protect Startup and Integration Boundaries with Regression Coverage

This is the second priority because architectural clarity is only useful if it is protected by tests. The project’s ecosystem risk is highest at module discovery, launch behavior, settings ownership, optional dependency handling, and shared import paths.

### Goal

Ensure startup and integration behavior remains stable as the hub and new modules grow.

### Scope

This work focuses on the integration points most likely to break when the ecosystem expands:

- Hub startup and module discovery
- Module launch and routing paths
- Shared settings and state ownership
- Optional dependency handling
- Import and export boundaries across modules

### Deliverables

- Regression tests for hub startup and module inventory behavior
- Launch and routing checks for major tool families
- Settings and state boundary tests for shared services
- Optional dependency smoke tests covering missing and partial install states

### Acceptance Criteria

- The app still starts cleanly in the expected environment
- Module launch paths remain stable as the architecture grows
- Optional dependency failures degrade gracefully
- Shared service boundaries are protected against accidental cross-module coupling

### Suggested Work Order

1. Identify the highest-risk startup and integration paths
2. Add small regressions around hub startup and module launch
3. Protect shared settings and optional integration points with targeted tests
4. Re-run the local release gate after each change

### Key Risk Areas

- Module discovery drift or missing catalog entries
- Launch failures caused by hub-to-module wiring changes
- Broken settings ownership or stale data paths
- Optional dependency import errors during startup

---

## 3) Improve Release Validation for Candidate Builds

### Goal

Turn release validation into a repeatable, project-level gate rather than a manual patchwork of checks.

### Scope

This work is now focused on hardening the local release gate and keeping it aligned with the actual project state. The command is already in place, and the next step is to keep it trustworthy as code and architecture boundaries change.

### Deliverables

- A maintainable local release command as the source of truth
- A small set of startup, regression, and workflow checks for candidate builds
- A release report format for pass/fail status and remaining risk
- A documented path for adding CI later as a thin wrapper around the same command

### Acceptance Criteria

- Candidate builds can be validated using a defined command set or workflow
- Startup and compatibility checks are included in release validation
- Targeted user-facing workflow checks are included for the release scope
- Validation output is obvious enough that maintainers can approve or reject the build with confidence

### Suggested Work Order

1. Keep the current local release command as the primary validation layer.
2. Add only the targeted release checks needed to protect current architecture work.
3. Capture the result as a consistent release report instead of ad hoc outcomes.
4. Add CI only after the local command is mature and stable.

### Key Risk Areas

- Startup breakage caused by import ordering or optional dependency drift
- Regression in hub navigation or tool launch flows
- Compatibility regressions around RFU naming or settings persistence
- User-visible workflows failing because of untested integration boundaries

---

## 4) Expand Acceptance Coverage for Key User Workflows

### Goal

Ensure the most user-visible workflows are covered by tests that reflect real usage rather than isolated internals.

### Scope

The baseline is already in place; the next work is to expand coverage beyond the first launch and integration checks.

### Deliverables

- A small matrix of top user journeys with expected outcomes
- Representative acceptance tests for each major tool family
- Test coverage for the hub-to-tool launch path and common workflow completion
- A short list of workflows that must pass before release

### Acceptance Criteria

- At least one representative flow exists for each major tool family
- Acceptance tests cover the hub, not just isolated widgets or helper functions
- Failures are easy to map back to a user-visible workflow rather than a low-level code detail
- The acceptance test set is lightweight enough to run on a regular basis without being a blocker to normal development

### Suggested Work Order

1. List the most visible workflows by tool category.
2. Prioritize the hub entry points and the highest-frequency file operations.
3. Add acceptance checks for launch, path selection, action execution, and result confirmation.
4. Keep the checks realistic and deterministic so they remain useful.
5. Revisit the list whenever a major tool family changes significantly.

### Key Inputs

- [TESTING.md](../../TESTING.md)
- [RELEASE_PROCESS.md](../../RELEASE_PROCESS.md)
- [README.md](../../README.md)

---

## Recommended Priority Sequence

1. Module boundary cleanup for the hub, shared settings, and shared services.
2. Startup and integration regression coverage for the multi-module ecosystem.
3. Compatibility-preserving modernization, guided by the protected architecture.
4. Tool-level documentation and migration notes once the boundaries and behavior are stable.

This sequencing keeps the work grounded in the architecture that is already stabilizing, protects it with the right tests, and only then broadens the acceptance and documentation surface area.

## Related Documentation

- [ROADMAP.md](../../ROADMAP.md)
- [TESTING.md](../../TESTING.md)
- [RELEASE_PROCESS.md](../../RELEASE_PROCESS.md)
- [DECISIONS.md](../../DECISIONS.md)
- [IN_PROGRESS_EXECUTION_PLAN.md](IN_PROGRESS_EXECUTION_PLAN.md)
