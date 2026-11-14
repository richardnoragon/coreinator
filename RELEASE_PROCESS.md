# coreinator Release Process

This document defines the current release process for coreinator. It is grounded in the repository's versioning policy, migration templates, and release-oriented documentation, and it reflects the current maturity of the project as a modular, compatibility-aware desktop application.

## Current Project Level

coreinator has a working local release gate, a baseline acceptance suite and a startup, integration and compatibility regression suite that protects the module boundaries (2026-09). Since 2026-10-01 the gate also runs zero-finding lint and type checks, and since 2026-10-02 the whole test tree. Import-boundary ratchets are at zero, and the [tool guides](docs/tool-guides/README.md) label each tool's maturity. Releases should be treated as controlled checks rather than event-driven packaging alone.

## Local Release Command

The local release gate is the source of truth. GitHub Actions calls the same command for pushes and pull requests to `master`, and on manual dispatch.

The release command is intentionally designed for the current development stage: a solo or small-team workflow where the goal is to keep validation runnable locally, consistently, and without heavy automation overhead. In other words, this is the project’s current source of truth for release readiness.

### Commands

```bash
python3 -m coreinator.release_check
```

or

```bash
./scripts/release_check.sh
```

To keep a machine-readable release record with the candidate, add `--report`:

```bash
python3 -m coreinator.release_check --report reports/release/candidate.json
```

### What the command validates

| Check | Command | Covers |
| --- | --- | --- |
| Acceptance baseline | `pytest tests/acceptance -p no:randomly` | The hub starts, registered tools launch, optional tools degrade gracefully, and one end-to-end workflow per tool family (launch, pick input, run, confirm result) completes in a sandbox |
| Full test suite | `pytest tests -p no:randomly --ignore=tests/acceptance --ignore=tests/regression` | Every other test in the tree (unit, integration, security, harmonization), about 2,650 tests, hermetic |
| Candidate build validation | `pytest tests/validation/test_release_candidate_gate.py` | The entry point imports, the manifest is intact, the optional-dependency policy holds, module identity is single, and the declared shared services resolve |
| Architecture checks | `pytest tests/unit/core/test_tool_lifecycle.py` | Tool lifecycle and manifest lookup |
| Startup and integration regression | `pytest tests/regression` | See [TESTING.md](TESTING.md#the-regression-suite-testsregression) |
| Linting | `ruff check src` | Required; fails when `ruff` is missing; scoped to the canonical source tree while legacy validation scripts remain out of scope for the active release gate |
| Type checking | `mypy src` | Required; fails when `mypy` is missing; the project now uses explicit package bases and legacy validation folders are excluded from the active source gate |
| Packaging checks | `pip check` | Dependency consistency |

The checks run non-interactively: `QT_QPA_PLATFORM` defaults to `offscreen` and `COREINATOR_HEADLESS` to `1`, so no windows or modal dialogs appear during the gate.

## CI release gate

`.github/workflows/release-gate.yml` runs all eight checks on Ubuntu 24.04
with CPython 3.12. It installs `requirements/release-ci.txt`, the full Python 3.12 validation profile, and uploads `reports/release/ci.json` even when
a check fails. Failed checks fail the job; lint and typing cannot be skipped.

The module command uses the interpreter that launches it. The shell wrapper
selects the repository `.venv` when present. To reproduce CI in a fresh environment:

```bash
python3.12 -m venv /tmp/coreinator-release
/tmp/coreinator-release/bin/python -m pip install -r requirements/release-ci.txt
/tmp/coreinator-release/bin/python scripts/install_html_renderer.py
/tmp/coreinator-release/bin/python -m coreinator.release_check --report /tmp/release.json
```

Linux needs Qt runtime libraries (`libegl1`, `libgl1`, `libxkbcommon0`). The CI
snapshot includes test and quality tools and selected optional integrations;
it does not replace the broader `requirements.txt` or establish support for
every optional dependency. Refresh it only with a fresh-install gate run.
Python 3.12 integration and harmonization jobs remain supplemental coverage;
the supported cross-platform Python range is still to be decided.

The original `tests.yml` and `ci-cd.yml` are preserved outside the executable
workflow directory in `.github/workflow-archive/`. Their obsolete test matrices
and automatic release creation no longer run. The active `tests.yml` retains
daily security audits and now targets `master`, scanning both dependency manifests.
Security audit findings remain separate from the eight-check release gate. Hosted execution must be verified after
these changes and their required source files are committed and pushed.

Run the local gate before creating a release candidate, resolve failing checks,
and retain the JSON report. Manual desktop acceptance remains required.

## Versioning Basis

The repository follows Semantic Versioning as the default release model:

- `MAJOR` for breaking changes.
- `MINOR` for backward-compatible new features.
- `PATCH` for backward-compatible bug fixes.
- Pre-release labels such as `-alpha`, `-beta`, and `-rc` for staged release candidates.

Release artifacts should also respect the repository's versioning guidance:

- Every release must have a changelog entry.
- Release tags should be immutable and traceable.
- Database and schema changes should be tracked with ordered migrations and rollback paths.
- Compatibility identifiers such as RFU paths, logger names, and stored configuration keys should be preserved unless a deliberate migration is planned.

## Release Stages

### 1. Feature Freeze

Feature freeze marks the point where the release scope is locked.

- No new features enter the release branch after freeze unless explicitly approved as a release-blocking fix.
- Only bug fixes, regression fixes, documentation updates, and release-critical improvements are allowed.
- Freeze should happen after the release scope is stable enough to validate against the current acceptance and regression plan.

### 2. Release Candidate Creation

After feature freeze, create a release candidate from the release branch.

- Use an `-rc` pre-release tag or equivalent release-candidate label.
- Capture the exact version, commit, and changelog entry for the candidate build.
- Ensure the candidate is built from the same code line that will be approved unless a blocking issue forces a re-cut.

### 3. Trial Periods

Each release candidate enters a trial period.

- Trial periods are used for validation, smoke testing, and stakeholder review.
- The candidate should be exercised against the highest-value user workflows, especially the hub, file management tools, PDF workflows, and compatibility-sensitive paths.
- Issues found during the trial period should be triaged quickly and either fixed in the candidate branch or deferred to the next release if they are non-blocking.

### 4. Release Approval

A release may be approved when the candidate meets the documented validation bar.

Approval should confirm:

- The changelog is complete and accurate.
- The candidate version follows the versioning policy.
- The acceptance and regression suite is green for the release scope.
- Manual GUI checks pass for the user-facing flows touched by the release.
- Any compatibility risks are documented and accepted.
- Required approvals have been recorded by the release steward or maintainer.

### 5. Publish and Tag

After approval:

- Promote the release candidate to the final release tag.
- Publish artifacts, release notes, and any release documentation that belongs with the version.
- Ensure the tag and accompanying release notes are immutable once published.

### 6. Post-Release Review

After the release is live:

- Record any issues found during the rollout.
- Capture regression gaps or support incidents as follow-up work.
- Update the roadmap and decisions documents if the release changed architecture, compatibility, or future sequencing.

## Regression Requirements

Regression testing is mandatory for any release.

At minimum, the release process should confirm:

- Startup and import-path regressions are absent (`tests/regression` passes).
- Core hub navigation still works.
- Representative workflows for file management, PDF tools, privacy, security, and system tools still function.
- Legacy RFU compatibility remains intact where the project still depends on it.
- Optional or disposable libraries continue to fail gracefully when absent.
- Database-backed features continue to read and write data without schema breakage.

Regression evidence should be traceable to the release candidate and kept with the release record.

## Release Checklist

- [ ] Feature freeze announced and scope locked.
- [ ] RC version created using the versioning policy.
- [ ] Changelog updated for the candidate.
- [ ] Trial period started and validation owners assigned.
- [ ] Acceptance checks completed for critical user flows.
- [ ] Regression checks completed for startup, compatibility, and storage paths (`python -m pytest tests/regression -q`).
- [ ] Release-gate report saved with the candidate (`--report`).
- [ ] Manual GUI smoke tests completed where needed.
- [ ] Release approval recorded.
- [ ] Final tag published.
- [ ] Post-release review scheduled or completed.

## Trial Period Guidance

Trial periods should be long enough to catch real usage issues but short enough to keep the release moving.

- Use the trial period to exercise the RC in a realistic environment.
- Prioritize the features most exposed to user workflows and the release scope.
- Collect defects, compatibility issues, and performance regressions before approval.
- Do not extend the trial period indefinitely; unresolved blockers should be resolved or moved to the next release line.

## Release Approval Criteria

A release should not be approved unless:

- The release is based on an approved RC.
- The change scope matches the freeze decision.
- Required regression and acceptance checks have passed.
- Remaining risks are understood, documented, and acceptable.
- The version, changelog, and release notes are internally consistent.

## Related Documentation

- [README](README.md)
- [ROADMAP](ROADMAP.md)
- [DECISIONS](DECISIONS.md)
- [TESTING](TESTING.md)
- [SECURITY](SECURITY.md)
- [CONTRIBUTING](CONTRIBUTING.md)
- [Versioning Standard Policy](Versioning%20%20Standard%20%20Policy.md)
- [Versioning Migration Plan Template](Versioning%20Migration%20Plan%20Template.md)
- [Versioning Enforcement Checklist](Versioning%20%20Enforcement%20Checklist.md)