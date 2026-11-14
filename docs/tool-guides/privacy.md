# Privacy Tools

These tools cover data cleanup and anonymization. To open one, go to the hub's **Privacy** tab or the tool catalogue.

## Privacy Cleaner (`privacy-cleaner`)

- **Purpose.** Remove browser traces, old temporary files and image metadata, and overwrite files before deleting them.
- **Current state.** Functional for the options listed below. Options that have no safe engine are shown disabled and marked "not supported here". The tool never reports a cleanup that did not happen.
- **Inputs.**
  - *Browser Cleanup:* cookies, browsing history, download history (the list only, downloaded files stay) and cache, for Chrome, Edge and Firefox profiles (Safari cookies only, removed as a whole file). "Back up each browser database before changing it" is on by default.
  - *System Cleanup:* old temporary files in the OS temp directory, with an age threshold in hours (default 24), and **Empty Trash / Recycle Bin** for your home trash.
  - *Metadata Scrubber:* selected JPEG and PNG files.
  - *Secure Wipe:* selected files and a level: **Single Pass** (1 random pass), **Triple Pass** (3 random passes) or **DoD 5220.22-M** (zeros, ones, random).
- **Outputs.**
  - Changes are made in place. The results panel lists per-browser and per-category counts, the bytes freed, the backup paths and every error.
  - A run with failures ends with "completed with errors", never "completed".
  - Browser database backups are written to a `privacy_backup` folder next to each database. They still contain the old data, so delete them once you are satisfied.
- **Safety notes.**
  - **Preview and confirmation.** Every tab has a **Preview** that changes nothing. Every destructive action shows what it will remove and asks for confirmation first. In headless or automated runs the confirmation is declined automatically, so nothing is deleted.
  - **Browsers.**
    - Cleanup is refused while any detected browser is running, and checked again just before execution.
    - Each database is changed in one SQLite transaction. A locked database is reported as an error and left unchanged.
    - Firefox keeps downloads inside its history, so clearing Firefox history also clears its download list. Bookmarked pages are kept.
    - Only folders named like known caches (`Cache`, `Code Cache`, `cache2`) are emptied.
  - **Saved passwords are never deleted** by this tool. That option is disabled; use the browser's own password manager.
  - **Temporary files.**
    - Only *regular files you own* whose modification and access times are older than the threshold are deleted.
    - Symbolic links are never followed or deleted, other users' and other filesystems' folders are skipped, and on Linux files still open in a running process are kept.
    - A folder is removed only when this cleanup emptied it.
    - Each file is checked again right before it is deleted.
  - **Trash.** Only `~/.local/share/Trash` (Linux), `~/.Trash` (macOS) or the Windows Recycle Bin API is used. Links inside the trash are removed without being followed.
  - **Metadata.**
    - JPEG: EXIF, XMP, IPTC, comments and trailing data are removed, and the ICC colour profile is kept. A non-default EXIF orientation is kept as a minimal orientation-only tag so the picture doesn't display rotated.
    - PNG: `tEXt`, `zTXt`, `iTXt`, `eXIf` and `tIME` chunks are removed.
    - The compressed image data is copied byte-for-byte with no re-encoding. The result is checked before an atomic replace.
    - Other file types are reported as **unsupported** and left unchanged.
  - **Secure wipe.**
    - Symbolic links, special files and files with several hard links are refused.
    - Overwriting is not reliable on SSDs, flash media or copy-on-write filesystems (APFS, Btrfs, ZFS). Use full-disk encryption there.
- **Not supported here.** Log-file cleanup, Windows registry cleanup, saved passwords, and metadata in documents, audio and video. To view Office document metadata, use **Office Metadata Editor** ([metadata.md](metadata.md)); it reads properties but cannot remove them yet.
- **Common errors.**
  - "Refused: … is running": close the browser and run again.
  - "database is locked": another program has the profile open.
  - "file has other hard links": wipe refused on purpose.
- **Dependencies.** Pillow (optional): it adds the JPEG orientation preservation and a decode check after scrubbing. Without it, scrubbing still works.
- **Entry point.** `src.tools.privacy.privacy_cleaner.privacy_cleaner.PrivacyCleanerGUI`. The Qt-free engines are in `privacy_cleaner/cleaner_engine.py` and `privacy_tools/`. · Functional (scoped)

## Data Anonymizer (`data-anonymizer`)

- **Purpose.** Redact or pseudonymize fields in CSV or JSON datasets before you share them.
- **Inputs.** A CSV (UTF-8, unique non-empty headers) or JSON file, and a transformation for each field (keep, redact or pseudonymize).
- **Outputs.** A **new** file written with **Save As**. The source is never modified. Writes are atomic.
- **Dependencies.** None, standard library only.
- **Safety notes.**
  - Pseudonyms come from a random per-session key. The same value maps to the same pseudonym *within one loaded document*, but **not across sessions**, and the key is never saved.
  - Review the preview before saving. Free-text fields can contain personal data that field-level rules miss.
- **Common errors.** The load fails when a CSV has duplicate or empty column headers, or the JSON is not a list or object of records.
- **Entry point.** `src.tools.privacy.anonymizer.data_anonymizer.DataAnonymizerGUI` · Functional
