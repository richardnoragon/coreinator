# coreinator

coreinator is a Python and PyQt5 desktop suite for file management, analysis, PDF workflows, metadata editing, network tools, privacy utilities, and system operations. It provides a single hub for day-to-day file work, with specialized tools organized into focused categories.

## Purpose

This repository contains the coreinator application, its supporting tools, and the documentation needed to install, use, and extend the project. This page is the front page of the repository and the fastest place to understand what the project does.

## Project Overview

coreinator combines a hub-based user interface with modular tools for:

- File discovery, cataloging, renaming, organization, and synchronization
- Archive, split/join, and compression workflows
- PDF viewing, conversion, extraction, and enhancement
- Metadata editing for documents and media files
- Security, privacy, and system maintenance utilities

The application is built to support both individual workflows and larger, repeatable file operations.

## Screenshots

| Overview | File Operations | PDF Tools |
| --- | --- | --- |
| ![coreinator overview](assets/images/screenshots/Screenshot%202025-07-31%20210003.png) | ![coreinator file operations](assets/images/screenshots/Screenshot%202025-07-31%20222034.png) | ![coreinator PDF tools](assets/images/screenshots/Screenshot%202025-08-23%20193249.png) |

The screenshots show the current desktop experience, the file operations area, and the PDF tools hub. Additional screenshots can be added later as new modules stabilize.

## Features

- Unified hub for the major tool families
- File management tools for search, cataloging, organization, and renaming
- File operations for copy, move, sync, delete, compression, and splitting
- PDF toolkit with viewing, extraction, conversion, and enhancement utilities
- Metadata editing for office and media files
- Security and privacy tools for encryption, secure deletion, and cleanup workflows
- Cross-platform Python application design with a modular structure

## Installation

### From source

```bash
git clone https://github.com/richardnoragon/coreinator.git
cd coreinator
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

### Notes

- Use Python 3.12 with the pinned application requirements. The full validation profile is `requirements/release-ci.txt`.
- If you prefer the standalone explorer, launch `python rfu_explorer.py` after installing dependencies.
- See [docs/README.md](docs/README.md) for the broader documentation index.

## Quick Start

1. Install the dependencies from [requirements.txt](requirements.txt).
2. Run `python main.py` to open the coreinator hub.
3. Choose a tool category from the main window.
4. Open a tool, select input files or folders, and run the workflow.
5. Review the result, logs, or generated output in the matching destination folder.

For first-time users, the recommended starting point is file search or catalog generation.

## Architecture Overview

coreinator uses a modular hub-and-spoke architecture:

- `main.py` is the main application entry point.
- The hub presents the tool categories and routes users to the right module.
- Individual tools live in dedicated modules so features can evolve independently.
- Shared configuration and compatibility behavior preserve the project’s existing storage and naming conventions.

This structure keeps the UI centralized while allowing feature teams to extend specific tool areas without rewriting the entire application.

The hub opens tools only through the manifest launcher. Shared services are declared in `src/core/services.py`, and a regression suite enforces these module boundaries. See [Module Boundaries](docs/architecture/MODULE_BOUNDARIES.md), [Hub/Module Contract v1](docs/architecture/HUB_MODULE_CONTRACT_V1.md), and [ARCHITECTURE.md](ARCHITECTURE.md).

## Hub/Module Contract v1

The project now treats the hub/module boundary as a formal contract for future work:

1. The hub owns navigation and route selection.
2. Modules own functionality, internal UI, and local behavior.
3. Shared services own cross-cutting concerns used by more than one module.
4. Settings are global only when at least two modules depend on them.
5. Import must never block startup.
6. Optional dependencies must degrade gracefully with a clear user-visible message.
7. External tools must be reached through adapters and compatibility interfaces.

This keeps Book-inator, Music-inator, Paper-inator, and future domains from inventing inconsistent boundaries. The formal contract is in [docs/architecture/HUB_MODULE_CONTRACT_V1.md](docs/architecture/HUB_MODULE_CONTRACT_V1.md).

## Tool Guides

Each tool family has a short operational guide covering purpose, inputs, outputs, dependencies, safety notes and common errors. Each guide also gives every tool a maturity rating, and a few tools are still placeholders. Start at [docs/tool-guides/README.md](docs/tool-guides/README.md).

## Roadmap

The full roadmap is in [ROADMAP.md](ROADMAP.md). Summary:

### Completed

- Hub-based desktop layout and tool categorization
- File management, operations, analysis, privacy, security, metadata, network, and PDF tool families
- Documentation consolidation and project naming alignment
- Local release gate and acceptance baseline
- Module boundaries and shared-service registry (2026-09)
- Startup, integration and compatibility regression suite (2026-09)
- Compatibility inventory for RFU identifiers (2026-09)
- Tool-level guides for all tool families (2026-09)

### Planned

- Burn down the ratcheted boundary debt (unresolved imports, legacy fallbacks)
- Consolidate duplicate logging and configuration implementations
- Implement or retire placeholder tools (Encrypt/Decrypt, Privacy Cleaner, Network Connectivity, Network Scanner)
- Restore lint and type checks in the release gate

### Future

- NAS and remote storage integration
- Deeper metadata services and indexing
- Additional enterprise reporting and workflow modules
- Broader automation and plugin-style extensibility

## Compatibility Note

coreinator was previously known internally as RFU. For compatibility, some configuration paths, data directories, and internal identifiers continue to use the RFU naming convention. The complete, test-enforced list is in the [Compatibility Inventory](docs/compatibility/COMPATIBILITY_INVENTORY.md).

## License

Copyright (c) 2025–2026 Richard Noragon. Project code is licensed under **GPL-3.0-only**. See [LICENSE](LICENSE) for the complete GNU GPL version 3 text. Third-party components retain their respective licenses and notices.

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow, coding standards, and testing expectations.

## Related Documentation

- [Documentation Index](docs/README.md)
- [Tool Guides](docs/tool-guides/README.md)
- [Module Boundaries](docs/architecture/MODULE_BOUNDARIES.md)
- [Compatibility Inventory](docs/compatibility/COMPATIBILITY_INVENTORY.md)
- [User Guide](docs/user-guides/README.md)
- [User Guide](USER_GUIDE.md)
- [FAQ](FAQ.md)
- [Project Naming Notes](docs/project-name.md)
- [Roadmap](ROADMAP.md)
- [Release Process](RELEASE_PROCESS.md)
- [Security](SECURITY.md)
- [Testing](TESTING.md)
- [Decisions](DECISIONS.md)
- [Changelog](CHANGELOG.md)
