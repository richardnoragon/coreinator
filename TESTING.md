# coreinator Testing

This document describes the current testing level of coreinator and the validation practices used to keep the project stable as a modular desktop application.

## Current Project Level

coreinator has a working acceptance baseline, a local release gate and, since 2026-09, a dedicated **startup, integration and compatibility regression suite** (`tests/regression/`) that protects the module boundaries. The test strategy has four layers:

- fast checks for day-to-day work
- targeted integration coverage for tool boundaries
- acceptance checks for real user flows
- regression protection for startup and compatibility risks

## Test Strategy

coreinator uses a layered test strategy:

- Fast unit tests for isolated logic and helper functions.
- Integration tests for tool interactions, shared services, and storage boundaries.
- GUI tests for user-facing flows that depend on Qt behavior.
- Regression tests for previously fixed bugs, startup paths, and compatibility-sensitive code.
- Acceptance tests for end-to-end user workflows.
- Release validation checks for candidate builds before broader distribution.

The project already uses pytest-based testing across multiple directories and domains. New tests should stay close to the code they validate and should use markers or folder structure to keep the suite maintainable.

## Acceptance Tests

Acceptance tests validate complete user workflows rather than isolated functions.

Typical acceptance coverage for this project includes:

- Launching the hub and opening a tool category.
- Running a file search, catalog, rename, or organization workflow end to end.
- Opening PDF, privacy, security, or system tools from the hub and completing a representative action.
- Verifying the application still starts cleanly after installation or dependency updates.
- Confirming user-visible text, screenshots, and help/documentation remain aligned with coreinator branding.

Acceptance tests should focus on user outcomes, not implementation details.

**The whole test tree runs in the release gate** (the "Full test suite" check) and in CI. Run it locally with `QT_QPA_PLATFORM=offscreen COREINATOR_HEADLESS=1 python -m pytest tests -q -p no:randomly`. Use Python 3.12 and install `requirements/release-ci.txt` for the full optional-tool coverage. Fresh release reports provide the current counts and status. Every test must be hermetic:
- use `tmp_path`;
- redirect HOME/APPDATA/XDG and `RFU_CONFIG_DIR` (the `tests/unit` and `tests/integration` conftests and the `isolated_app_state` fixture in `tests/conftest.py` do this);
- no real user data and no network beyond 127.0.0.1;
- no modal dialogs left open;
- join worker threads before the test ends.

A full run must leave `config/`, `data/` and the temp directory unchanged. Supported tests are repaired rather than excluded to make a run pass. Obsolete tests for removed APIs and fake-only implementations are preserved with hashes and reasons in `docs/history/obsolete-tests/2026-11-13/inventory.json`. Platform-specific tests use `skipif` with a reason.

`tests/regression/test_layout_800x600.py` renders the hub and every registered tool at 800×600 and fails on clipped or overlapping text, squeezed widgets or truncated columns. The audit helper is `tests/support/layout_audit.py`.

`tests/acceptance/test_family_*.py` holds one end-to-end workflow per tool family. Each one launches the tool from the hub, picks its input, runs the action and checks the real result. They are all sandboxed in `tmp_path`, and the release gate runs the whole `tests/acceptance` directory. Any new tool family needs a workflow here. Destructive tools must be confined to the sandbox, by monkeypatching the temp, home and browser-profile locations, and must never touch real user data.

## Regression Testing

Regression testing is required whenever a change could affect existing behavior, especially in shared modules or startup-sensitive code.

### The regression suite (`tests/regression/`)

Run it with:

```bash
python -m pytest tests/regression -q
```

The suite takes about 5 s and runs as the release-gate check "Startup and integration regression".

| File | What it protects |
| --- | --- |
| `test_startup_import_safety.py` | Cold `import main` under a time budget with no optional or heavy libraries loaded. Degradation without PyQt5. Shared services importable headless. No interpreter-state side effects on import. No module loaded under two names after the hub starts. Hub construction keeps tool modules lazy. Headless dialog suppression. |
| `test_module_discovery.py` | The capability matrix agrees with the source tree and the manifest registry. Lookups work by id, name and alias. Manifests carry no user state. Hub launchers route through the manifest. |
| `test_import_boundaries.py` | Static layer rules (core ↛ tools/hub, tools ↛ hub, shared gui/rfu ↛ tools) and **ratchets** for known debt. |
| `test_optional_dependencies.py` | Missing, disabled and partial dependency states. An unavailable tool returns `False` with a reason, and the hub starts with 14 optional libraries blocked. |
| `test_compatibility_contracts.py` | Preserved RFU identifiers are still present where declared. The QSettings identity is unchanged. Legacy import names share one module identity. Plugin preferences are namespaced. |

**Ratchets.** An allowlist names the existing violations. A *new* violation fails the test. When you fix a listed violation, the test also fails until you delete its allowlist entry, so the list can only shrink.

**Hermetic runs.** `tests/regression/conftest.py` points `RFU_CONFIG_DIR` at a temporary copy of the configuration and seeds the database singleton with a temporary file. Subprocess checks run from a temporary working directory, so the suite never writes to your real `config/` or `data/`. The acceptance baseline (`tests/acceptance/conftest.py`) is isolated the same way, so running the release gate leaves the working tree untouched.

**Headless mode.** Setting `COREINATOR_HEADLESS=1`, the `offscreen` or `minimal` Qt platform, `CI`, or running under pytest makes shared services skip blocking modal dialogs (`src/core/runtime_env.py`). In this mode the error handler logs instead of showing a dialog, and the shared `Modal` and `ConfirmationModal` components return *Rejected* immediately, so destructive confirmations are declined. `tests/conftest.py` also installs a reporting `sys.excepthook` for test sessions, because PyQt5 aborts the interpreter when an exception escapes a Qt slot while the default hook is active.

Regression coverage should include:

- Startup and import-path checks for the application entry points.
- Compatibility checks for legacy RFU identifiers, storage names, and settings keys.
- Reproduction tests for previously fixed bugs.
- Headless-safe checks for modules that are expected to import without full GUI startup.
- Performance regressions on startup, import, and heavy tool initialization paths.

When a bug is fixed, add a regression test close to the affected code so the issue does not return silently.

## Disposable Library Testing

Disposable library testing is used for optional, replaceable, or temporary dependencies that should not become hard requirements of the core app.

This project should treat such libraries as disposable when:

- The library is optional and may not be installed in all environments.
- The library is only used behind an adapter or fallback layer.
- The library can be swapped, mocked, or removed without changing the core workflow.

Recommended practices:

- Test optional libraries in isolated virtual environments.
- Use mock or fallback coverage when a dependency is absent.
- Keep disposable integrations behind adapters so the core app remains stable.
- Avoid making a temporary helper library part of the public application contract.

## Configuration Analyzer checks

The analyzer checks nested Django-style JSON/YAML settings, AWS credential and
wildcard-policy declarations, Kubernetes literal environment values, and nginx
`.conf` directive boundaries. It reads configuration data without executing code
or resolving includes. Nginx checks cover block balance and directive terminators,
not the complete nginx module grammar. Secret values are omitted from reports;
environment and Kubernetes secret references are distinguished from literals.

`tests/unit/test_config_framework_checks.py` exercises restrictive settings,
secret references, report redaction and nginx boundaries. The existing analyzer
unit/integration suites cover positive findings and report generation.

## Release Validation

Release validation is the final check before a build is considered ready for broader use.

The local release command is the source of truth. The release-gate GitHub Actions workflow runs the same eight checks on Linux / Python 3.12 for pushes and pull requests to `master`. See [CI release gate](RELEASE_PROCESS.md#ci-release-gate) for the pinned environment and reproduction commands.

Release validation should confirm:

- The application starts successfully from the documented entry point.
- The targeted regression suite passes.
- High-value acceptance workflows still work in the current build.
- GUI smoke checks succeed where the release touches user-facing windows.
- Documentation, changelog, and decision records are consistent with the release state.
- Performance-sensitive paths, such as startup and import, remain within acceptable bounds.
- Linting and type checking are exercised in the local gate, with any remaining debt treated as explicit backlog rather than silently skipped.

CI reports complement the manual desktop acceptance required for a release.

## Practical Test Layout

- Use `tests/regression/` for startup, boundary, optional-dependency and compatibility contracts.
- Use `tests/unit/` for isolated logic.
- Use `tests/integration/` for module and service interaction.
- Use `tests/validation/` for readiness and structural checks.
- Use GUI-specific markers or folders for PyQt-dependent tests.
- Keep heavy or environment-specific checks isolated so they do not slow down the whole suite.

## Working Rules

- Prefer small targeted test runs for local development.
- Add regression coverage when fixing a bug.
- Validate GUI changes manually when automated coverage is not practical.
- Do not let optional integrations become core dependencies without a deliberate architecture decision.
- Keep test names and folder placement clear enough that the suite can be maintained as the project grows.
- Do not construct the hub in a test without isolating the configuration and database (see `tests/regression/conftest.py` or `tests/harmonization/conftest.py`). Hub construction writes config backups and database rows.
- When you fix boundary debt, delete the matching allowlist entry in `tests/regression/test_import_boundaries.py`.

## Related Documentation

- [README](README.md)
- [CONTRIBUTING](CONTRIBUTING.md)
- [tests/README.md](tests/README.md)
- [Module boundaries](docs/architecture/MODULE_BOUNDARIES.md)
- [Modernization checklist](docs/compatibility/MODERNIZATION_CHECKLIST.md)
- [docs/README.md](docs/README.md)
## Latest local validation

On 2026-11-14, the default CPython 3.12.16 environment passed all eight release checks. The final full-suite verification passed 4,241 tests and skipped 37. See [the validation report](reports/release/validation-python312-2026-11-14.json), [the exact environment](reports/release/environment-default-python312-2026-11-14.txt), and [the obsolete-test inventory](docs/history/obsolete-tests/2026-11-13/inventory.json). Older validation reports are historical evidence.
