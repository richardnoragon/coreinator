# coreinator FAQ

This FAQ answers the questions that come up most often for a project at its current level: a mature, modular Python and PyQt5 desktop application with a hub-based interface, many specialized tool families, and compatibility considerations for older RFU naming.

## What is coreinator?

coreinator is a desktop suite for file management, analysis, PDF workflows, metadata editing, security, privacy, and supporting system tasks. It provides a central hub that routes you into focused tools instead of forcing one large monolithic workflow.

## Who is this project for?

coreinator is aimed at users who need repeatable file operations, structured cataloging, workflow support, and utility tools in one place. It is also useful for contributors who want to extend a modular desktop application without rewriting the whole stack.

## What is the current level of the project?

The project is beyond a basic prototype. The repository already has:

- A branded root README
- A separate user guide
- Contributor, testing, security, roadmap, and release-process documentation
- A modular tool-based application structure
- Existing screenshots and workflow documentation

## How do I start using it?

1. Install the Python dependencies.
2. Run `python main.py` from the project root.
3. Choose a tool category in the hub.
4. Open the workflow you need and select your input files or folders.
5. Review the output before moving to the next step.

If you are new to the project, start with [USER_GUIDE.md](USER_GUIDE.md) and [docs/onboarding/01_foundation/GETTING_STARTED.md](docs/onboarding/01_foundation/GETTING_STARTED.md).

## Where should I begin if I want to manage files?

Start with file discovery or cataloging.

- Use File Finder to locate the files you care about.
- Use Catalog Files to create a structured snapshot.
- Use File Rename or Organization only after you have reviewed the input set.

That sequence keeps changes smaller and easier to undo.

## How do imports work?

Imports usually fall into two groups:

- Importing content into a tool workflow, such as selecting files, folders, or a drag-and-drop source.
- Importing structured data, such as an export, settings file, or other tool-specific input.

When in doubt, test with a small sample first and keep a backup of the original source.

## How should I back up my work?

Back up before any operation that changes names, moves files, updates security settings, or imports data into an existing dataset.

Good backup targets include:

- Configuration files
- Local databases or structured application state
- Source files before bulk changes
- Catalogs and exports that you want to preserve

## What if a tool behaves unexpectedly?

Stop the workflow, inspect the preview or output, and confirm the input path, file type, and selected options. If the operation touched real data, restore from the most recent known-good backup before trying again.

## Is coreinator compatible with RFU data or naming?

Yes. coreinator preserves RFU compatibility wherever older configuration paths, storage locations or internal identifiers are still in use. Examples are `config/rfu_config.json`, `data/rfu_database.db`, the `RFU.*` logger names and the QSettings identity "Richard's File Utilities". The complete list is in the [compatibility inventory](docs/compatibility/COMPATIBILITY_INVENTORY.md), and tests fail if any of those names is removed by accident.

## Why does a tool say it is unavailable?

The tool needs an optional library that is not installed in your Python environment, such as PyMuPDF for the PDF page tools or psutil for Process Monitor. The status bar names the missing library. Install it and open the tool again. The rest of the hub keeps working. See the [dependency table](docs/tool-guides/README.md#dependencies-at-a-glance).

## Which tools are not finished yet?

Encrypt/Decrypt, Privacy Cleaner, Network Connectivity and Network Scanner open, but their main actions are placeholders that do not change any data. The [tool guides](docs/tool-guides/README.md) point to the working alternatives.

## Is the project open source?

No. The repository currently uses a proprietary personal-project license. See [LICENSE](LICENSE) for the current terms.

## Where can I find deeper guidance?

- [README](README.md)
- [USER_GUIDE.md](USER_GUIDE.md)
- [CONTRIBUTING.md](CONTRIBUTING.md)
- [TESTING.md](TESTING.md)
- [Tool guides](docs/tool-guides/README.md)
- [SECURITY.md](SECURITY.md)
- [ROADMAP.md](ROADMAP.md)
- [RELEASE_PROCESS.md](RELEASE_PROCESS.md)
- [docs/README.md](docs/README.md)
