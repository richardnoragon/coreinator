# Modernization Checklist

Use this checklist before changing startup-sensitive, import-sensitive or compatibility-sensitive code. It turns the roadmap rule, "modernize only after boundaries and regression protection are in place", into concrete steps.

## Before you change anything

- [ ] Find the module in the startup-sensitive table in [COMPATIBILITY_INVENTORY.md](COMPATIBILITY_INVENTORY.md#startup-sensitive-and-import-sensitive-modules). If it is listed, treat the change as startup-sensitive.
- [ ] Check whether the change touches a preserved identifier in `src/core/compatibility.py`. If it does, stop and write a migration plan (see "Changing a preserved identifier" below).
- [ ] Check whether the change touches a shared service. Find its canonical owner in `src/core/services.py` and change that module, never a duplicate listed in `legacy_aliases`.
- [ ] Run the baseline: `python -m pytest tests/regression -q`.

## Rules for the change

- [ ] **Keep imports lazy.** Optional or heavy libraries (PDF engines, PIL, psutil, requests, cryptography, numpy or pandas, database managers) are imported inside the function that needs them, never at module level on the startup path.
- [ ] **Keep imports headless-safe.** A shared service that does not draw UI must import without PyQt5. If it needs PyQt5 for an optional feature, guard the import with `try/except ImportError`.
- [ ] **No global side effects on import.** Importing a module must not replace `sys.excepthook`, change the working directory, open windows or dialogs, or start threads. Put these in an explicit function that the entry point calls (see `install_exception_hook()`).
- [ ] **No blocking dialogs in automation.** Check `src.core.runtime_env.interactive_dialogs_allowed()` before calling `exec_()` on a modal dialog from a shared service.
- [ ] **Use canonical import names.** Write `from src.core.x import y`, not `from core.x import y`. The ratchet in `tests/regression/test_import_boundaries.py` rejects new bare imports.
- [ ] **Launch tools through the manifest.** The hub opens registered tools with `launch_tool("<tool-id>")`. Add new tools to `docs/tool-capability-matrix.json`. Never import a tool class into the hub.
- [ ] **Keep tool families separate.** Tool families do not import each other. Move shared behaviour into a shared service instead.
- [ ] **Degrade gracefully.** When a tool's entry point cannot be imported, `launch_registered_tool` returns `False` with a reason. Do not raise into the hub.

## After the change

- [ ] Run `python -m pytest tests/regression -q`. Every check must pass.
- [ ] If you reduced debt, delete the matching allowlist entry. Stale entries fail the ratchet tests, and that is intentional.
- [ ] Run `./scripts/release_check.sh` (or `python -m coreinator.release_check`).
- [ ] Update `CHANGELOG.md`. Update this inventory if a compatibility contract changed.

## Changing a preserved identifier

1. Add a migration path that reads the old value and writes the new one. `DeclaredSettings` in `src/core/preferences/qt_adapter.py` is the reference pattern for QSettings.
2. Change the entry's status to `migration-planned` in `src/core/compatibility.py`, and describe the plan in the inventory document.
3. Ship at least one release that reads both names.
4. Only then change the declared location or value, and update the contract test.
