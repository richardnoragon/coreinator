# File Operations Tools

These tools transform or remove files: renaming, archives, splitting, editing and secure deletion. To open one, go to the hub's **File Operations** tab or the tool catalogue.

## Rename Files (`rename-files`)

The alias *Batch Rename* also opens this tool.

- **Purpose.** Rename many files at once with a prefix, suffix, find/replace or numbering.
- **Inputs.** A directory, the files you select from it, a rename mode and its options. Settings can be saved to and loaded from JSON.
- **Outputs.** Renamed files. **Preview** shows old and new names, and the preview can be exported as text.
- **Dependencies.** None beyond PyQt5. Renames go through the shared `src.core.rename_operations` service.
- **Safety notes.** The whole rename plan is validated before a confirmation dialog appears, so collisions and invalid names are caught up front. **Undo** restores the previous names.
- **Common errors.** *"No files selected for renaming"*: add files to the right-hand list first.
- **Entry point.** `src.tools.file_operations.rename.rename.RenameWindow` · Functional

## Compress/Decompress (`compress-decompress`)

The alias *Compression Tools* also opens this tool.

- **Purpose.** Create or extract archives in ZIP, 7z, tar.gz and tar.bz2 format.
- **Inputs.** A folder to compress and an output archive path, or an archive and a destination folder.
- **Outputs.** An archive file or extracted files. A list of processed archives can be exported.
- **Dependencies.** 7z needs `py7zr`. The other formats use only the standard library.
- **Safety notes.** Extraction is guarded against path traversal by `src.core.archive_operations`. Existing files at the destination may be overwritten, so extract into an empty folder.
- **Common errors.** A 7z option that is missing or fails means `py7zr` is not installed.
- **Entry point.** `src.tools.file_operations.compression.compress_decompress.CompressDecompressApp` · Functional

## Split/Join Files (`split-join-files`)

The alias *File Splitter* also opens this tool.

- **Purpose.** Split a large file into numbered parts (`.part001`, `.part002`, ...) and join them back together. Use it for size-limited media or uploads.
- **Inputs.** For a split: a file, a chunk size and an output folder. For a join: the first part file and an output file.
- **Outputs.** Part files, or the rejoined file.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.** **Preview Split (Dry Run)** and **Split File** are separate buttons side by side. The preview shows the file size, the number of parts and the size of the last part in a dialog and the log, and writes nothing. All parts must be present before you join.
- **Common errors.** *"Please select a valid input file."* A join fails when a part is missing or has been renamed.
- **Entry point.** `src.tools.file_operations.file_splitter.gui.FileSplitJoinGUI` · Functional

## Enhanced Editor (`enhanced-editor`)

- **Purpose.** A tabbed text and code editor with syntax highlighting, regex find/replace, encoding detection, text transformations and a file-search side panel.
- **Inputs.** Text files that you open or create.
- **Outputs.** Saved files. Editor preferences are stored through the shared `DeclaredSettings` adapter.
- **Dependencies.** `chardet` improves encoding detection. Without it, UTF-8 is assumed.
- **Safety notes.** Standard editor behaviour: unsaved tabs are marked, and closing one asks for confirmation.
- **Common errors.** Garbled characters mean the wrong encoding was detected, so reopen the file and choose the encoding explicitly.
- **Entry point.** `src.tools.file_operations.enhanced_editor.enhanced_editor.EnhancedEditor` · Functional

## Secure Delete (`secure-delete`)

- **Purpose.** Overwrite files before deleting them so they are hard to recover. The methods are Single Pass (1 random pass), DoD 5220.22-M (zeros, ones, random), Random Pattern (7 random passes), Gutmann (35 passes) and Custom Pattern (one pass of a byte sequence you type as hex, such as `DE AD BE EF`, `deadbeef` or `0xDE,0xAD`; 1–64 bytes, repeated across the file). The pattern field is enabled only when Custom Pattern is selected, and an invalid pattern stops the run before anything is changed.
- **Inputs.** Files or a folder, and a method. **Dry Run** is on by default.
- **Outputs.** The dry-run preview and the confirmation dialog both list how many files will be overwritten, how many symbolic links will be removed, how many folders will be removed and every item that will be skipped. Each file is overwritten, optionally verified, and removed; a file whose overwrite fails is **not** deleted. For a selected folder, the folder itself and all its subfolders are then removed bottom-up. Only folders that are empty by then are removed, so a folder that still holds a skipped item is kept and reported. The result reports files, bytes, links and folders processed. **Verify** re-reads each file after the last pass and checks that it holds exactly what that pass wrote.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.**
  - **Irreversible.** There is no undo and no Trash. Dry Run is on by default, and a real run needs confirmation.
  - **Symbolic links are never followed.** A link, whether you selected it or it is inside a selected folder and points to a file or a folder, is removed. The file or folder it points to is never opened or changed. Files are opened with `O_NOFOLLOW` where the OS supports it, so a link swapped in during the run is refused too.
  - **Files with more than one hard link are skipped.** Overwriting one would destroy the data under its other names. Special files (pipes, sockets, devices) are also skipped. Each skipped item is named in the result, and the run ends as *"Partially completed"*.
  - Free-space wiping is not offered. On SSDs and copy-on-write filesystems (APFS, Btrfs, ZFS), overwriting cannot guarantee that the old data blocks are gone. Use full-disk encryption for strong guarantees.
- **Common errors.** *"No write permission: …"*: the file is read-only; it is skipped. *"Skipped …: it has N hard links …"*, *"Skipped special file …"* and *"Kept folder …"* explain partial runs. *"Invalid custom pattern: …"* means the pattern is not valid hex. *"No valid files found to delete"* means the selection no longer exists.
- **Entry point.** `src.tools.file_operations.secure_delete.secure_delete.SecureDeleteGUI` · Functional
