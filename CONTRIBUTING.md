# Contributing to coreinator

Thank you for helping improve coreinator.

coreinator is a mature, modular desktop application with a hub-based UI, many specialized tool families, and an established documentation and testing footprint. Contributions should improve the project without breaking compatibility or widening the scope of a change unnecessarily.

## Before You Start

- Read the [README](README.md) for the current project overview and setup instructions.
- Review the [documentation index](docs/README.md) for architecture and user-guide context.
- Keep the coreinator display name in user-facing text, and preserve RFU identifiers where they already exist for compatibility.
- Make sure the change belongs in this repository and not in a more specific tool-level document or module guide.

## Coding Standards

- Follow the style already used in the touched area instead of reformatting unrelated files.
- Prefer small, single-purpose functions and focused modules over large, multi-responsibility changes.
- Preserve compatibility with existing paths, identifiers, configuration keys, and tool names unless the change explicitly requires a migration. The preserved identifiers are listed in the [compatibility inventory](docs/compatibility/COMPATIBILITY_INVENTORY.md).
- Import through canonical `src.*` names (`from src.core.error_handler import ...`), not bare legacy names (`from core.error_handler import ...`).
- Reach shared services through the accessors declared in `src/core/services.py`. Do not add another logging or configuration implementation.
- Open tools from hub code with `launch_tool("<tool-id>")`. Never import a tool class into the hub. New tools are registered in `docs/tool-capability-matrix.json` (see the [new-module checklist](docs/architecture/MODULE_BOUNDARIES.md#checklist-for-a-new-module-or-tool)).
- Keep user-facing copy consistent with coreinator branding.
- Update documentation when behavior, setup, or visible UI text changes. Tool behaviour changes also update the matching guide in `docs/tool-guides/`.
- Avoid unrelated refactors in a feature fix, documentation change, or bug fix.

## Branch Strategy

- Create one topic branch per change.
- Branch from the current main development line before starting work.
- Keep branches short-lived and scoped to a single feature, fix, or documentation update.
- Rebase or merge from the current base branch before opening a pull request if the branch has drifted.
- Do not mix unrelated work in the same branch unless the changes are tightly coupled.

## Commit Conventions

- Use short, imperative commit messages.
- Keep each commit focused on one logical change.
- Include the area or feature name when that helps review, for example: `docs: expand contributor guide` or `ui: update hub copy`.
- Avoid noisy cleanup commits that are not required for the change.
- Reference an issue number in the body when the change is tied to one.

## Testing Requirements

- Run the relevant automated tests before opening a pull request.
- Always run `python -m pytest tests/regression -q` (about 5 s). It enforces startup safety, module boundaries and compatibility contracts. If you fixed boundary debt, delete the matching allowlist entry, because the ratchet tests require it.
- Prefer targeted test runs for the code you changed.
- Use the project test suite where appropriate, including pytest-based checks for Python changes.
- Verify GUI-related changes manually in the application when practical.
- For documentation-only changes, at minimum run a diff check and confirm links and filenames are correct.
- Do not open a pull request with failing tests unless the failure is unrelated, documented, and explicitly called out.

## Pull Request Requirements

- Explain what changed and why.
- Keep the pull request narrowly scoped to the branch purpose.
- Include screenshots for visible UI changes when they help review.
- Summarize the testing you ran and the result.
- Mention any compatibility concerns, migration notes, or follow-up work.
- Call out any files that intentionally preserve RFU naming for compatibility.

## Suggested Workflow

1. Review the README and the nearest relevant docs.
2. Create a topic branch.
3. Make the smallest change that solves the problem.
4. Run the relevant tests or checks.
5. Open a pull request with a concise summary and validation notes.

If you are unsure whether a change belongs here or in a more specific document, start with the README and linked project documentation.