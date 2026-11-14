# coreinator User Guide

coreinator is a mature, modular Python and PyQt5 desktop application for file management, analysis, PDF workflows, metadata editing, network tools, privacy utilities, and system operations. This guide focuses on the everyday tasks most users need first: installation, importing, managing content, common workflows, and backup/restore.

## Installation

### From Source

1. Clone the repository.
2. Create and activate a Python virtual environment.
3. Install the dependencies.
4. Launch the application.

```bash
git clone <repository-url>
cd 1_2
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

### Notes

- Use a Python environment that matches the versions supported by the project requirements.
- The main desktop entry point is `python main.py`.
- If you use a packaged release, follow the release-specific instructions that accompany the artifact.

## Importing

coreinator supports importing in two broad senses:

### 1. Importing Content Into Workflows

Bring existing files and folders into the appropriate tool workflow.

- Select a source directory or individual files from the file picker.
- Use drag-and-drop where the tool supports it.
- Import file lists, catalogs, or exports into downstream workflows when a tool provides that capability.
- Keep imports scoped to the smallest useful set of content so validation stays fast and reversible.

### 2. Importing Existing Data or Exports

Some tools can import structured data such as CSV, JSON, bookmarks, settings, or previously exported outputs.

- Verify the source format before importing.
- Confirm whether the tool expects raw content, an export bundle, or a configuration file.
- Test imports with a small sample before processing a large dataset.
- Keep a backup of the original data before importing changes into it.

## Managing Content

coreinator is designed to help you discover, organize, transform, and protect content without losing track of what changed.

### Common Content Tasks

- Find files with File Finder.
- Group and document directories with Catalog Files.
- Rename files in batches with consistent naming rules.
- Organize mixed files into structured folders.
- Analyze size, duplicates, checksums, and empty folders.
- Work with PDFs, metadata, privacy cleanup, and security tools when needed.

### Good Practices

- Start with a search or catalog before making large changes.
- Use previews when the tool offers them.
- Run on a small sample first when changing names, paths, or metadata.
- Keep project-specific operations in separate folders so results are easy to review or roll back.

## Common Workflows

### Workflow 1: Find and Organize Files

1. Open the hub and go to File Management.
2. Launch File Finder and search for the target files.
3. Review the result set.
4. Send the files to a catalog, rename, or organization workflow.
5. Verify the output before moving to the next step.

### Workflow 2: Catalog a Project or Archive

1. Choose Catalog Files from the hub.
2. Select the source directory.
3. Choose the catalog format and metadata fields.
4. Generate the catalog.
5. Review the output for completeness.

### Workflow 3: Batch Rename Safely

1. Open File Rename.
2. Build a pattern with a clear preview.
3. Test the pattern on a small sample.
4. Apply the rename to the full set.
5. Confirm the resulting names and undo if needed.

### Workflow 4: PDF or Metadata Tasks

1. Open the relevant tool family from the hub.
2. Select the input files.
3. Review the available options.
4. Run the operation.
5. Check the output or exported result.

## Backup / Restore

Backup and restore should be part of any workflow that touches configuration, bulk file changes, database-backed data, or security-sensitive settings.

### What to Back Up

- Configuration files and preferences.
- Local databases or structured application state.
- Source files before bulk rename or move operations.
- Catalogs, exports, and workflow outputs that matter to you.

### When to Back Up

- Before updating the application.
- Before running bulk rename, organize, delete, or cleanup actions.
- Before changing security, encryption, or backup settings.
- Before importing data into an existing dataset.

### Restore Guidance

- Restore from the most recent known-good backup first.
- Validate the restored data before resuming regular work.
- If a workflow provides its own undo or rollback, use that before trying manual recovery.
- Keep backups separate from the working directory when possible.

### Practical Restore Habit

- Make one backup before the change.
- Make a second backup after a successful major milestone.
- Keep a short note about what changed so restoration is easier later.

## Tool Guides

For details on a specific tool, see the [tool guides](docs/tool-guides/README.md). There is one guide per family, and each covers the tool's purpose, inputs, outputs, dependencies, safety notes and common errors. The guides also rate each tool's maturity. Encrypt/Decrypt, Privacy Cleaner, Network Connectivity and Network Scanner are **placeholders** that do not yet change any data, so do not rely on them.

## Troubleshooting

- If a tool shows *"This tool is unavailable"* in the status bar, an optional library it needs is missing. The message names the library (for example `missing dependency 'fitz'`), so install it and reopen the tool. The rest of the application keeps working. See the [dependency table](docs/tool-guides/README.md#dependencies-at-a-glance).
- If the app does not launch, confirm the Python environment and dependencies.
- If a tool does not show the expected content, verify the input path or file type.
- If a bulk operation behaves unexpectedly, stop, inspect the preview, and restore from backup if necessary.
- If you need deeper help, use the linked workflow docs in `docs/`.

## Related Documentation

- [README](README.md)
- [Tool Guides](docs/tool-guides/README.md)
- [Getting Started](docs/onboarding/01_foundation/GETTING_STARTED.md)
- [Hub Overview](docs/onboarding/01_foundation/HUB_OVERVIEW.md)
- [Quick Wins](docs/onboarding/01_foundation/QUICK_WINS.md)
- [File Management Workflows](docs/onboarding/02_core_workflows/FILE_MANAGEMENT.md)
- [Security Basics](docs/onboarding/02_core_workflows/SECURITY_BASICS.md)
- [Workflow Patterns](docs/onboarding/02_core_workflows/WORKFLOW_PATTERNS.md)