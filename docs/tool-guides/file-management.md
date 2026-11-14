# File Management Tools

These tools find, catalog, organize and synchronize files and folders. To open one, go to the hub's **File Management** tab or the tool catalogue.

## File Finder (`file-finder`)

- **Purpose.** Search a folder tree for files by type, creation or modification date range, and optional text content. Use it when you know roughly *what* you are looking for but not *where* it is.
- **Inputs.**
  - A starting directory (you can also drag and drop one). Subfolders are always searched.
  - File type: **Office Files** (`.doc`, `.docx`, `.xls`, `.xlsx`, `.ppt`, `.pptx`), **Media Files** (`.mp3`, `.mp4`, `.avi`, `.mkv`, `.jpg`, `.png`, `.gif`) or **All Files**. The labels and tooltips list these extensions. Office and Media can be combined; ticking either clears **All Files**, and ticking **All Files** clears both. A specific type always wins over **All Files**, and with nothing ticked every type matches.
  - A date range (default: the last 30 days) applied to the creation date, the modification date, or either. With no date option selected, dates are ignored. "Creation" uses `st_ctime`, which on Linux and macOS is the last metadata change, not the creation date.
  - **Content Search:** optional text. Press Enter or **Search Files**.
- **Outputs.** A sorted list of matching paths, relative to the starting directory, and a status-bar count (*"Found N files containing '…'"* for content searches). Click a result to see its metadata; double-click to open it. Settings are not kept between sessions.
- **Content search.** Case-insensitive. Plain-text files of any extension are searched (UTF-8, UTF-16 with a byte-order mark, otherwise `chardet` detection or Latin-1). `.docx` paragraphs are searched with `python-docx` and `.pdf` text with `PyPDF2`. Files larger than 10 MB, and binary files (a NUL byte in the first 8 KB) without a reader, such as `.doc` or `.xlsx`, are skipped and never match. Unreadable files are skipped silently.
- **Dependencies.** None are required. `python-docx` and `PyPDF2` enable content search inside DOCX and PDF files; `chardet` improves encoding detection. If any are missing, a "Limited search features" notice lists them.
- **Safety notes.** Read-only: nothing is modified. Searches run off the UI thread; a second search cannot start until the first finishes.
- **Common errors.** *"Please select a valid directory"*: pick an existing folder. *"UI file not found"*: the `file_finder.ui` resource is missing, so reinstall the source tree. On Linux, double-click runs the `open` command, so it fails with an open-error message where `open` is not installed.
- **Entry point.** `src.tools.file_management.finder.file_finder.FileFinderWindow` · Functional

## Catalog Files (`catalog-files`)

- **Purpose.** Produce an HTML catalog (an inventory) of a directory. Use it to document the contents of an archive, drive or project folder.
- **Inputs.** A directory. Options: recursive or top level only, whether to include hidden files, and which columns to show.
- **Outputs.** A self-contained HTML report that you can open in your browser from the tool. The catalog settings can be exported to JSON.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.** Read-only on the source folder. The preview is limited to the first 100 files, but the report includes all of them.
- **Common errors.** *"Selected directory does not exist"*: the folder was moved or unmounted after you selected it.
- **Entry point.** `src.tools.file_management.advanced_catalog.catalog_tool.CatalogWindow` · Functional

## Organize Files (`organize-files`)

The alias *File Organizer* also opens this tool.

- **Purpose.** Sort files into subfolders using rules based on type, size, date or name pattern. Use it to tidy download folders or camera dumps.
- **Inputs.** A source directory and a rule set. Default rules are loaded, and you can add, edit or remove rules. Settings can be saved to and loaded from JSON.
- **Outputs.** Moved files. A **Preview (dry run)** lists planned moves without touching anything, and the preview can be exported as text.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.** **Moves files.** Always run the preview first. **Undo** reverses the last organization run, as long as the files have not changed since.
- **Common errors.** *"Could not undo the last organization"*: files were moved or deleted after the run. *"Error reading directory"*: check permissions.
- **Entry point.** `src.tools.file_management.organizer.organize.OrganizeWindow` · Functional

## Advanced Folders (`advanced-folders`)

- **Purpose.** Save *virtual folders*: named sets of directories with search filters (size, date, depth, colour scheme) that you can re-run at any time. Use it for recurring searches across several locations.
- **Inputs.** A folder configuration (directories, search parameters, auto-refresh interval).
- **Outputs.** A search results panel, with export to CSV. Configurations are stored in `config/advanced_folders.json`.
- **Dependencies.** None beyond PyQt5. Usage tracking uses the shared database when available.
- **Safety notes.** Read-only on the searched folders. *Delete* removes only the saved configuration, never files.
- **Common errors.** *"Validation Error"*: a configuration needs a name and at least one existing directory.
- **Entry point.** `src.tools.file_management.advanced_folders.ui.advanced_folders_widget.AdvancedFoldersGUI` · Functional

## Synchronize (`synchronize`)

The alias *Synchronization & Backup* also opens this tool.

- **Purpose.** Keep two directories in step. It has three modes:
  - **Mirror:** the target becomes identical to the source.
  - **Update:** only newer files are copied to the target.
  - **Two-way:** changes flow in both directions.
- **Inputs.** A source directory, a target directory and a mode. **Compare** shows the differences first.
- **Outputs.** Copied or updated files and a summary. **Dry Run (Preview Only)** reports what would change.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.** **Mirror mode deletes files from the target that are not in the source.** A confirmation dialog summarizes the operation, so read it. Use a dry run first when you use Mirror against a backup drive.
- **Common errors.** *"Could not compare the directories"*: one side is unavailable, such as a network share that is offline.
- **Entry point.** `src.tools.file_management.synchronization_backup.sync.SyncWindow` · Functional

## Advanced Catalog Generator (`advanced-catalog`)

The aliases *Advanced Catalog* and *Advanced File Catalog* also open this tool.

- **Purpose.** Build a sorted, colour-coded file catalog of a folder and export it. Use it when you want grouping by type, size, date or name rather than a plain listing (for that, use **Catalog Files**).
- **Inputs.**
  - A directory. **Include Subdirectories** is on by default and is read when the scan starts, so change it before choosing the folder. The scan starts as soon as a folder is chosen.
  - Sort: Alphabetical, File Size, File Type, Creation, Modification or Access Date, ascending or descending.
  - Colour scheme: Default, High Contrast, Colorblind Friendly or Monochrome. **Accessibility Mode** adds pattern icons to the legend and exports.
  - Export format: HTML (with CSS), CSV (with metadata) or JSON (structured).
- **Outputs.** A preview of the first 100 entries (all entries are exported), a colour legend, statistics (file count, total size, per-type counts, largest and smallest file) and the exported file at the path you choose. HTML exports are a single file with inline CSS and script.
- **File types.** Documents include `.pdf`, `.doc`, `.docx`, `.txt`, `.rtf`, `.odt`, `.pages`, `.md`, `.xls`, `.xlsx`, `.ods`, `.ppt`, `.pptx`, `.odp`, `.key` and `.numbers`. Other groups are image, video, audio, archive, executable, code, data and other.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.** Read-only on the source folder. **Open after export** is off by default; when ticked, the exported file opens in your default browser or application. An export replaces an existing file at the chosen path once you confirm the save dialog.
- **Current state.** The **Save** and **Load** settings menu actions are not implemented and do nothing.
- **Common errors.** *"No files to export. Please scan a directory first."* *"Failed to scan directory"*. If a folder cannot be read during the scan, the scan stops early without a message and the catalog lists only the files found before it.
- **Entry point.** `src.tools.file_management.advanced_catalog.advanced_catalog_window.AdvancedCatalogWindow` · Functional
