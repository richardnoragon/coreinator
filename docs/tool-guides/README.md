# Tool Guides

These are short operational guides for coreinator's tool families. Each guide uses the same sections for every tool: **purpose and when to use it, inputs, outputs, dependencies, safety notes, and common errors**. Each tool also lists its entry point and a maturity rating.

All 40 tools open from the hub, either in the catalogue on the *Tools* tab or on their category tab. The hub launches tools through the manifest in [`docs/tool-capability-matrix.json`](../tool-capability-matrix.json), and that file is the authority for what exists. If a tool's optional library is missing, the hub shows *"This tool is unavailable"* in the status bar with the reason (for example `missing dependency 'fitz'`) and does not crash. See [Dependencies](#dependencies-at-a-glance).

If a tool window fails while it is being built, the hub shows an error screen in its place. **Retry** reopens that tool (any tool in the manifest, looked up by id, display name or alias), and **Go to Hub** returns to the hub.

## Maturity ratings

| Rating | Meaning |
| --- | --- |
| **Functional** | The workflow runs end to end. |
| **Partial** | The main workflow runs, but some buttons or menu actions do nothing or only show a message. The guide lists which. |
| **Placeholder** | The window opens, but the main action is not implemented yet. Some placeholders show success dialogs for work they did not do. **Do not rely on it for real work.** |

## Families

| Family | Guide | Tools |
| --- | --- | --- |
| File Management | [file-management.md](file-management.md) | File Finder, Catalog Files, Organize Files, Advanced Folders, Synchronize, Advanced Catalog Generator |
| File Operations | [file-operations.md](file-operations.md) | Rename Files, Compress/Decompress, Split/Join Files, Enhanced Editor, Secure Delete |
| Analysis | [analysis.md](analysis.md) | Size Analyzer, Duplicate Finder, File Checksum, Empty Folders |
| PDF Tools | [pdf-tools.md](pdf-tools.md) | PDF Utilities, Extract Links, Page Administration |
| Metadata | [metadata.md](metadata.md) | Edit Image Metadata, Office Metadata Editor, File Touch |
| Security | [security.md](security.md) | Security Preferences, Password Generator, Encrypt/Decrypt, Permissions Editor, Security Scanner |
| Privacy | [privacy.md](privacy.md) | Privacy Cleaner, Data Anonymizer |
| System | [system.md](system.md) | Process Monitor, Enhanced Clipboard, System Diagnostics, System Cleanup, Software Maintenance, Storage Monitor, System Information |
| Network | [network.md](network.md) | Network Connectivity, Network Scanner, Network Transfer, Bookmark Manager |
| Preferences | [preferences.md](preferences.md) | Preference Portability |

## Tool inventory

| Tool id | Name | Family | Maturity |
| --- | --- | --- | --- |
| `file-finder` | File Finder | File Management | Functional |
| `catalog-files` | Catalog Files | File Management | Functional |
| `organize-files` | Organize Files | File Management | Functional |
| `advanced-folders` | Advanced Folders | File Management | Functional |
| `synchronize` | Synchronize | File Management | Functional |
| `advanced-catalog` | Advanced Catalog Generator | File Management | Functional |
| `rename-files` | Rename Files | File Operations | Functional |
| `compress-decompress` | Compress/Decompress | File Operations | Functional |
| `split-join-files` | Split/Join Files | File Operations | Functional |
| `enhanced-editor` | Enhanced Editor | File Operations | Functional |
| `secure-delete` | Secure Delete | File Operations | Functional |
| `size-analyzer` | Size Analyzer | Analysis | Functional |
| `duplicate-finder` | Duplicate Finder | Analysis | Functional |
| `file-checksum` | File Checksum | Analysis | Functional |
| `empty-folders` | Empty Folders | Analysis | Functional |
| `pdf-utilities` | PDF Utilities | PDF Tools | Functional (launcher; Split and Extract Tables built in) |
| `pdf-extract-links` | Extract Links | PDF Tools | Functional |
| `pdf-page-administration` | Page Administration | PDF Tools | Functional |
| `edit-image-metadata` | Edit Image Metadata | Metadata | Functional |
| `office-metadata-editor` | Office Metadata Editor | Metadata | Functional (DOCX/XLSX/PPTX read, edit, export; DOC/XLS/PPT read-only with `olefile`) |
| `file-touch` | File Touch | Metadata | Functional |
| `security-preferences` | Security Preferences | Security | Functional |
| `password-generator` | Password Generator | Security | Functional |
| `encrypt-decrypt` | Encrypt/Decrypt | Security | Functional |
| `permissions-editor` | Permissions Editor | Security | Functional |
| `security-scanner` | Security Scanner | Security | Functional (basic checks) |
| `privacy-cleaner` | Privacy Cleaner | Privacy | Functional (scoped; logs/registry/passwords unsupported) |
| `data-anonymizer` | Data Anonymizer | Privacy | Functional |
| `process-monitor` | Process Monitor | System | Functional |
| `enhanced-clipboard` | Enhanced Clipboard | System | Functional (text only; in-memory history) |
| `system-diagnostics` | System Diagnostics | System | Functional (read-only checks; GPU needs nvidia-smi) |
| `system-cleanup` | System Cleanup | System | Functional (temporary files) |
| `software-maintenance` | Software Maintenance | System | Partial (print, log filter) |
| `storage-monitor` | Storage Monitor | System | Functional |
| `system-information` | System Information | System | Functional |
| `network-connectivity` | Network Connectivity | Network | Functional baseline |
| `network-scanner` | Network Scanner | Network | Functional baseline |
| `network-transfer` | Network Transfer | Network | Functional |
| `bookmark-manager` | Bookmark Manager | Network | Functional |
| `preference-portability` | Preference Portability | Preferences | Functional |

## Dependencies at a glance

| Library (pip name) | Needed by | Without it |
| --- | --- | --- |
| `PyQt5` | Everything | The app cannot start. `main.py` prints an install hint. |
| `PyMuPDF` (`fitz`) | Extract Links, Page Administration, PDF Utilities → Split | Extract Links and Page Administration are reported unavailable; Split explains the missing library and stays disabled. PyMuPDF 1.25.x uses `typing.ByteString`, so on Python 3.14 check that `import fitz` works, and upgrade PyMuPDF if it does not. |
| `PyPDF2`, `python-docx`, `chardet` | File Finder content search | Content search skips PDF or DOCX files (plain-text files are still searched), and File Finder shows a "Limited search features" notice. |
| `Pillow`, `piexif` | Edit Image Metadata | The EXIF read/write features are disabled. |
| `py7zr` | Compress/Decompress | The 7z format is unavailable. ZIP and tar formats still work. |
| `psutil` | Process Monitor, System Information | The tool is reported unavailable. |
| `cryptography` | Network Transfer | Falls back to development-only obfuscation. **Do not use it on untrusted networks without `cryptography` installed.** |
| `pyAesCrypt` | Preference Portability (encrypted exports) | Encrypted import and export are disabled. Plain JSON still works. |
| `argon2-cffi` | Login and identity | The login gate is unavailable. |

## Related documentation

- [USER_GUIDE.md](../../USER_GUIDE.md): first steps in the hub
- [Module boundaries](../architecture/MODULE_BOUNDARIES.md): how tools plug into the hub
- [FAQ](../../FAQ.md)
