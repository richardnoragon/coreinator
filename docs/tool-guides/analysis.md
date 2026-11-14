# Analysis Tools

These tools inspect disk usage, duplicates, integrity and clutter. To open one, go to the hub's **Analysis** tab or the tool catalogue.

## Size Analyzer (`size-analyzer`)

- **Purpose.** Find what is using space on a drive or folder, with an optional file-name range filter (for example A–D).
- **Inputs.** A drive or folder, and an optional name range.
- **Outputs.** A size breakdown. The **Execute Action** button exports it to a JSON file you choose; the results stay in the window, so you can export them again.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.** Read-only. Only one analysis runs at a time, and **Stop Analysis** cancels it.
- **Common errors.** *"An analysis is already running"*: wait for it to finish or use **Stop Analysis**. *"Invalid name filter"*: the start of the name range comes after the end. *"Run an analysis before exporting results."* *"Could not export analysis results"*: no write permission at the chosen location.
- **Entry point.** `src.tools.analysis.size_analyzer.size_analyzer.SizeAnalyzerGUI` · Functional

## Duplicate Finder (`duplicate-finder`)

- **Purpose.** Find files with identical content by hashing every file in a folder tree.
- **Inputs.** A directory.
- **Outputs.** A list of original and duplicate pairs.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.** Read-only: this tool only reports duplicates and never deletes them. It hashes with MD5, which is fine for finding accidental duplicates but not for security decisions. Large trees take time, and the scan runs in the background.
- **Common errors.** *"Duplicate scan could not be completed"*: part of the folder is unreadable.
- **Entry point.** `src.tools.analysis.duplicate_finder.find_duplicate_files.DuplicateFinderApp` · Functional

## File Checksum (`file-checksum`)

The alias *Checksum Calculator* also opens this tool.

- **Purpose.** Compute a file checksum to verify a download or copy.
- **Inputs.** One file and an algorithm: MD5, SHA1 or SHA256 (default SHA256). The button label follows the choice, for example **Calculate SHA256 Checksum**.
- **Outputs.** The digest, added to the results list as `<ALGORITHM>: <hex digest>` (for example `SHA256: 9f86…`). Each calculation adds a line.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.** Read-only, and hashing runs in the background. Prefer SHA256 when comparing against a published value; MD5 and SHA1 are kept for legacy checksums only.
- **Common errors.** *"Checksum calculation failed"*: the file is locked or unreadable.
- **Entry point.** `src.tools.analysis.checksum.check_sum.ChecksumGUI` · Functional

## Empty Folders (`empty-folders`)

The alias *Empty Folders Finder* also opens this tool.

- **Purpose.** Find empty directories and optionally remove them.
- **Inputs.** A directory. Then select the folders to remove, or use Select All.
- **Outputs.** A list of empty folders, and the deleted folders if you remove them.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.** Deletion uses `os.rmdir`, which **only removes folders that are still empty** and never removes files. Deleted folders do not go to the Trash.
- **Common errors.** *"Could not delete the selected folder"*: a permission problem, or something was written into the folder after the scan.
- **Entry point.** `src.tools.analysis.empty_folders.empty_folders.EmptyFoldersGUI` · Functional
