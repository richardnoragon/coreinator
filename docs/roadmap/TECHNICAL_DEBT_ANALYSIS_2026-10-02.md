# Technical debt analysis — 2026-10-02

Scope: the whole repository, not only the release-gate boundary. This analysis complements the [milestone debt status](MILESTONE_DEBT_STATUS_2026-09-29.md), which tracks the gate itself. That record shows the gate at 7 of 7 checks; this one looks at the debt that sits outside or underneath the gate.

Back to the [ROADMAP](../../ROADMAP.md).

## Summary

The release gate is green, but it covers only part of the code, and none of the gate is under version control yet. The highest-priority debt is not in the code: it is the uncommitted working tree. After that, the main debt is code that the gate excludes, legacy tests that no longer run, and repository clutter.

| # | Area | Severity | Effort | Roadmap link |
| --- | --- | --- | --- | --- |
| D1 | Release gate and recent repairs are uncommitted | Critical | S | Prerequisite for every item |
| D2 | Three source trees excluded from lint and typing | High | L | Planned item 4 (keep at zero) |
| D3 | CI does not run the release gate; workflows target the wrong branch | High | M | Future: formalized release validation |
| D4 | Legacy test suites outside the gate | High | L | Next priority 3 |
| D5 | Dependency manifest drift and dead dependencies | Medium | M | Planned item 2, Future: replaceable libraries |
| D6 | Risky call sites (`shell=True`, `pickle`) in excluded code | Medium | S | Release blocker class: security |
| D7 | Boundary ratchets | Medium | M | Planned item 1, Next priority 2 |
| D8 | Oversized modules and duplicate service paths | Medium | L | Planned item 2 |
| D9 | Repository hygiene: backups, scratch files, artifacts in Git | Medium | S | — |
| D10 | Documentation sprawl | Low | M | — |
| D11 | Platform currency: PyQt5, Python version targets | Low (now), rising | L | Future |
| D12 | No interactive release acceptance | Medium | S per release | Next priority 1 |

Severity reflects user or project risk. Effort: S = under a day, M = a few days, L = a week or more.

## Measurement baseline

Measured on 2026-10-02 against the working tree, with `.venv` (Python 3.14.4, ruff 0.16.9).

| Metric | Value |
| --- | --- |
| Python files / lines in `src` | 616 / ~232,000 |
| Python files / lines in `tests` | 706 / ~321,000 |
| Python files / lines in `scripts` | 218 / ~54,000 |
| Tracked files | 3,449 (1,545 under `tests`, 500 under `docs`) |
| `ruff check src` / `mypy src` (gate) | 0 / 0 |
| Explicit suppressions in `src` | 55 `# type: ignore`, 76 `# noqa` |
| `except Exception` handlers in `src` | 2,240 |
| Bare `print(` calls in `src` | 439 |
| Modules in `src` that edit `sys.path` | 22 |
| `TODO` / `FIXME` markers in `src` | 5 |
| Uncommitted changes | 1,150 modified or deleted tracked files (+23,237 / −28,808 lines), 86 untracked paths |

## Findings

### D1 — The release gate and recent repairs are uncommitted (Critical)

**Evidence.** `git status` shows 1,150 changed tracked files and 86 untracked paths. The untracked paths include:

- the release gate itself (`coreinator/`, `scripts/release_check.sh`, `pyproject.toml`)
- `tests/regression/` and `tests/acceptance/` (no file in either is tracked)
- core services the app now depends on: `src/core/services.py`, `src/core/clock.py`, `src/core/legacy_imports.py`, `src/core/runtime_env.py`, `src/core/compatibility.py`
- the root documentation set, including `README.md` and this `ROADMAP.md`

The 2026-09 and 2026-10 roadmap items, and every defect fix listed in the milestone record, exist only in one working tree.

**Risk.** A disk failure, an accidental `git checkout .` or `git clean` would lose the whole milestone. Nobody can review, bisect or revert any of it.

**Remediation.**

1. Commit on a feature branch in reviewable slices: gate and tests, core services, per-family repairs, documentation.
2. Merge through a pull request so the change set is recorded.
3. After that, keep the tree close to clean between work sessions.

### D2 — Three source trees are excluded from lint and typing (High)

**Evidence.** `pyproject.toml` (`extend-exclude`) and `setup.cfg` (`[mypy] exclude`) remove these directories from the gate:

| Directory | Files | Lines | Ruff findings | mypy errors |
| --- | --- | --- | --- | --- |
| `src/tools/system` | 96 | 44,946 | 2,819 | 248 |
| `src/tools/network/network_connectivity_complex` | 68 | 30,145 | 1,471 | 290 |
| `src/tools/privacy/privacy_tools` | 17 | 3,343 | 196 | 20 |
| **Total** | **181** | **78,434** | **4,486** | **558** |

That is about a third of `src`. The counts use the gate's own ruff rule set, and mypy with `--check-untyped-defs --ignore-missing-imports` (the gate's main settings). The top ruff rules are typing syntax (`UP006`, `UP045`, 1,923 combined, auto-fixable), blind `except` (`BLE001`, 1,046), unused imports (`F401`, 255), naive `datetime.now()` (`DTZ005`, 239) and `subprocess.run` without `check` (`PLW1510`, 164).

These trees include user-facing tools that the milestone repaired (System Cleanup, diagnostics, Privacy Cleaner engines, the advanced network window). The "zero findings" statement in the ROADMAP is true for the gate scope only.

**Remediation.**

1. Apply the safe auto-fixes first (`UP*`, `I001`, `RUF100`); this removes about half the findings.
2. Bring `privacy_tools` into the gate first (smallest, and it deletes user data).
3. Then do `network_connectivity_complex`, then `system`. Remove each exclusion as soon as its tree reaches zero, and use the approach from the [gate closure](MILESTONE_DEBT_STATUS_2026-09-29.md#2026-10-01-gate-closure): narrow handlers or log them, and route timestamps through `src/core/clock.py`.
4. Add a regression test that fails if the exclusion lists grow.

### D3 — CI does not run the release gate (High)

**Evidence.** Four workflows exist in `.github/workflows/`:

- `tests.yml` and `ci-cd.yml` trigger on `main` / `develop`, but the default branch is `master`. They only run on their nightly schedule, and `tests.yml` tests Python 3.8–3.11.
- `integration-tests.yml` targets `master` but not the gate.
- `harmonization.yml` runs on every push but covers only the harmonization contracts.

`setup.cfg` pins mypy to Python 3.12; the development environment is Python 3.14. No workflow runs `python -m coreinator.release_check`.

**Remediation.**

1. Add one workflow that runs the release gate on push and pull request to `master`, on the supported Python version(s).
2. Retire or fix `tests.yml` and `ci-cd.yml`; remove the 3.8–3.10 matrix entries unless those versions are supported.
3. Decide the supported Python range, then align `setup.cfg`, `pyproject.toml`, CI and `README.md`.

### D4 — Legacy test suites outside the gate (High)

**Evidence.**

- The milestone record counts 253 legacy test files with about 1,606 passing tests; many fail at collection or test removed APIs.
- `pytest --collect-only tests/test_*.py` reports 32 collection errors across the 94 root-level test files.
- `tests/contracts/identity` fails collection with `ModuleNotFoundError`.
- `tests/` also holds about 80 one-off `phase*` and `hp0*` scripts, report files (`*.md`, `*.json`) and three different test requirements files (`requirements-test.txt`, `requirements_test.txt`, `integration/requirements-test.txt`) plus seven dated per-tool requirements files in `tests/unit/`.

**Risk.** A suite that partly runs gives false confidence and hides regressions in the code it covers.

**Remediation.** Triage file by file into three buckets: *keep* (passes, tests a live API: move under a gated directory), *repair* (tests live behaviour but is broken), *retire* (tests a removed API or is a one-off script: delete). Move reports and results out of `tests/`. Keep one test requirements file.

### D5 — Dependency manifest drift and dead dependencies (Medium)

**Evidence.** `requirements.txt` has 83 pinned packages and mixes runtime, test, lint, docs and profiling tools.

- **Drift:** it pins Pillow 11.1.0 and pytest-qt 4.4.0. The environment the gate passed in has Pillow 12.3.0 and pytest-qt 4.5.0, plus `pdfplumber`, which is not listed. `ruff`, which the gate requires, is not listed.
- **Overlap:** four PDF libraries (`PyMuPDF`, `PyPDF2`, `PyPDF4`, `pikepdf`). `PyPDF2` and `PyPDF4` are unmaintained; their successor is `pypdf`. `black`, `isort` and `flake8` overlap with `ruff`.
- **Unused:** no module in `src` or `scripts` imports `speckit` ("signal processing") or `control` ("control systems").
- `pip check` passes, so the gate's "Packaging checks" proves consistency of the installed environment, not that the manifest reproduces it.

**Remediation.**

1. Split into runtime, test and dev requirements (or `pyproject.toml` optional dependency groups), and add `ruff` and `pdfplumber` (as optional).
2. Regenerate pins from the environment that passes the gate.
3. Add a gate check that a clean install from the manifest passes `pip check` and the acceptance suite.
4. Plan the PDF library consolidation onto PyMuPDF/pikepdf plus `pypdf`.

### D6 — Risky call sites in excluded code (Medium)

**Evidence.**

- `subprocess.run(..., shell=True)` in `src/tools/system/system_cleanup/core/safety_manager.py:89` and `:114`, `src/tools/system/system_cleanup/core/windows_utils.py:177` and `src/tools/system/software_maintenance/tools/software_deinstaller.py:804`.
- `pickle.loads` on cached database values in `src/tools/file_management/advanced_folders/engine/cache_manager.py:545` and `:778`.

All `shell=True` sites sit in the gate-excluded `src/tools/system` tree (D2), so no lint rule watches them.

**Risk.** Shell injection if any part of the command comes from file names, registry values or user input. Code execution if the cache database is replaced.

**Remediation.** Pass argument lists without a shell. Replace pickle with JSON for cache values, or sign the blobs. Add `S602` / `S301` to the gate once D2 lands.

### D7 — Boundary ratchets (Medium)

Already tracked as ROADMAP Planned item 1. Remaining in `tests/regression/test_import_boundaries.py`:

- three hub → tool launchers outside the capability matrix (Security Scanner, System Information, Advanced Catalog Generator)
- one core → GUI edge (`uap.service` → `gui.themes`)
- the cross-family relocation shims

Related: 22 modules in `src` still modify `sys.path`, which works against the single-identity import rule. Add a ratchet for it.

### D8 — Oversized modules and duplicate service paths (Medium)

**Evidence.**

- 25 modules in `src` exceed 1,240 lines. The largest are `src/tabbed_hub.py` (3,656), `src/tools/pdf_tools/pdf_functional_integration.py` (3,094) and `src/tools/network/transfer/network_transfer.py` (2,466). The repository-root `main.py` is 2,759 lines, while `src/main.py` is 275.
- Configuration managers exist at `config_manager.py`, `src/config_manager.py`, `src/core/config_manager.py`, `src/config/config_manager.py`, `src/rfu/config_manager.py` and `network_connectivity_complex/core/config_manager.py`. Log managers exist at `src/log_manager.py`, `src/core/log_manager.py`, `src/core/logging_manager.py` and `src/rfu/log_manager.py`. Some are documented shims; the network one is a separate implementation.
- Network functionality is split across `src/tools/network/network_connectivity.py`, `connectivity/`, `scanner/`, `network_scanner.py`, `wifi_scanner.py` and `network_connectivity_complex/`.
- 439 `print(` calls in `src` bypass `src.log_manager`.

**Remediation.** Extract the hub's tool-routing and menu code out of `tabbed_hub.py` behind the manifest launcher. Decide which entry point (`main.py` or `src/main.py`) is canonical and make the other a thin shim. Mark every remaining config/log path as either canonical or a shim in `src/core/services.py`. Replace `print` with the logger.

### D9 — Repository hygiene (Medium)

**Evidence.**

- `backups/` is tracked and holds about 57 MB of ZIP archives and manifests, plus `.bak` copies of source files.
- `temp/` (50 files), `results/`, `.tmp/pytest-of-*`, `data/rfu_database.db` (3.3 MB) and generated JSON at the root (`output.json`, `project2_items.json`, `workspace-analysis-*.json`, `open_issues.json`) are tracked.
- The repository root holds about 20 scratch scripts (`analyze_logging*.py`, `check_hex.py`, `temp_parameter_dialogs_original.py`, demo scripts) and logs.
- Three virtual environments (`.venv`, `.venv-1`, `.venv312`) use about 2.1 GB; `.venv312` has no working interpreter.

**Remediation.** Remove backups, temp and generated output from Git and add them to `.gitignore`. Move test databases to fixtures created at test time. Move useful root scripts to `scripts/` and delete the rest. Delete the unused virtual environments. Consider `git filter-repo` later only if repository size becomes a problem; it rewrites history.

### D10 — Documentation sprawl (Low)

**Evidence.** `docs/` holds 502 Markdown files. 36 are dated 2025 "enterprise", "phase" or completion reports, and several describe plans that the 2026 architecture replaced (for example `docs/CODE_QUALITY_TECHNICAL_DEBT_ASSESSMENT_2025.md`, `docs/ENTERPRISE_TRANSFORMATION_ROADMAP_2025.md`). The root holds five `Versioning …` templates with spaces in their names and `FN_Recommended Next Pass Order.md`.

**Risk.** Readers can't tell current guidance from history; old reports contradict the current ROADMAP.

**Remediation.** Move superseded reports to `docs/archive/` with a one-line banner pointing to the current document. Keep `docs/README.md` as the index of current documents only.

### D11 — Platform currency (Low now, rising)

- PyQt5 5.15 is in maintenance mode; Qt 5 is past its open-source end of life. A move to PyQt6/PySide6 is a large, cross-cutting change. The 214 scoped-enum migrations already done reduce the cost.
- Python targets disagree: mypy 3.12, CI 3.8–3.11 and 3.12, development 3.14.

**Remediation.** Decide the supported Python range (D3). Isolate Qt imports behind `src/gui` where practical so a later Qt 6 port is mechanical. Not a current-milestone item.

### D12 — No interactive release acceptance (Medium)

Already ROADMAP Next priority 1. The milestone repaired several workflows that always failed (Split/Join, File Finder, catalog generation, PDF split, Encrypt/Decrypt). None has been exercised in an interactive desktop session. Write a short manual checklist per tool family in `RELEASE_PROCESS.md` and record each run.

## Recommended order

1. **D1** — commit and merge the working tree. Nothing else is safe until this is done.
2. **D3** — run the release gate in CI on `master`.
3. **D12** — one interactive acceptance pass over the repaired workflows.
4. **D6** and the `privacy_tools` part of **D2** — the security-relevant fixes, small and contained.
5. **D9** — repository cleanup, before more history accumulates.
6. **D4** — legacy test triage.
7. **D5** — dependency split and pin refresh.
8. **D2** (remaining trees), **D7**, **D8** — incremental, behind ratchets.
9. **D10**, **D11** — as capacity allows.

## Re-measuring

Re-run these commands to update the baseline:

```bash
git status --porcelain | wc -l
.venv/bin/python -m coreinator.release_check
.venv/bin/ruff check --statistics src/tools/system src/tools/network/network_connectivity_complex src/tools/privacy/privacy_tools --config "line-length = 100"
grep -rn --include=*.py -E 'except Exception' src | wc -l
grep -rn --include=*.py 'shell=True' src
```


## CI bootstrap verification — 2026-10-02

D3 implementation now exists in `.github/workflows/release-gate.yml`. Pushes and
pull requests to `master` run the eight-check command on Linux / Python 3.14,
installing `requirements/release-ci.txt` and retaining the JSON result as an
artifact. The old workflow contents are preserved in `.github/workflow-archive/`;
the active `tests.yml` keeps security audits, targets `master`, and scans both
manifests. No automatic release creation is carried over.

The command now honours the caller's interpreter, allowing an isolated install
to be tested even when the repository has a `.venv`. Its seven unit tests pass.
All four active workflow files parse as YAML; the release trigger and command
structure were checked locally. Hosted Actions execution is still pending.

A fresh Python 3.14 environment installed the complete pinned snapshot
successfully. On this host, `venv` lacks `ensurepip`, so the existing pip was
used with `--python` to bootstrap the isolated environment. The full gate then
reported **6 PASS, 2 FAIL**, reproduced independently with the existing `.venv`:

- Acceptance, candidate validation, architecture, lint, typing and packaging pass.
- Regression: 306 pass, two fail. Six relocation imports violate the empty
  cross-family allowlist, and File Finder clips controls at 800×600.
- Full suite: aborts in `tests/phase4_enterprise_testing/conftest.py` during
  `pytest_sessionfinish`, where `psutil.Process(os.getpid())` raises
  `NoSuchProcess`. This masks the underlying session failure and needs diagnosis.

The earlier D4/D7 closure claims do not match this checkout: legacy test files
and relocation shims are still present. Their repair or retirement remains open;
CI does not suppress these failures. Evidence is in
[the fresh-environment report](../../reports/release/ci-bootstrap-2026-10-02.json).

Remaining D3 work: commit the required working-tree files, verify the hosted
run, and decide the supported cross-platform Python range. The supplemental
integration and harmonization workflows still use Python 3.12. Security scans
were retained but were not executed as part of this local bootstrap check.
