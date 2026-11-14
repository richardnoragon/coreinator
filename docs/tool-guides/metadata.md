# Metadata Tools

These tools view and edit metadata stored in or about files. To open one, go to the hub's **Metadata** area or the tool catalogue.

## Edit Image Metadata (`edit-image-metadata`)

The alias *Image Metadata Editor* also opens this tool.

- **Purpose.** View and edit EXIF and basic image information, one file at a time or in batches.
- **Inputs.** Image files, mainly JPEG and TIFF for EXIF.
- **Outputs.** Updated image files, plus a raw metadata view you can copy.
- **Dependencies.** `Pillow` for reading and `piexif` for writing EXIF. Without them, the features that need them are disabled.
- **Safety notes.** **Writes into your image files.** Work on copies for irreplaceable photos. Batch operations can be cancelled.
- **Common errors.** Save fails when the format does not support EXIF (PNG, for example) or the file is read-only.
- **Entry point.** `src.tools.metadata.image_metadata.gui.ImageMetadataEditorGUI` · Functional

## Office Metadata Editor (`office-metadata-editor`)

- **Purpose.** Read document properties from office documents, one file at a time or a whole folder, export them, and edit the properties of DOCX, XLSX and PPTX files.
- **Inputs.** DOCX, XLSX or PPTX files, or a folder of them (optionally recursive). DOC, XLS and PPT files can be read when the optional `olefile` package is installed. PDF files are accepted but only checked for the PDF signature.
- **Outputs.**
  - Three tables per document: **Built-in** core properties (title, creator, subject, description, keywords, category, created, modified, last modified by, revision), **Document** app properties from `docProps/app.xml` (application, version, company, manager, total editing time, pages, words, characters, lines, paragraphs) and **Custom** properties from `docProps/custom.xml`. For DOC/XLS/PPT with `olefile`, the same tables show the OLE summary properties (title, subject, author, keywords, comments, category, last saved by, revision, created, modified, application, company, manager, pages, words, characters, editing time).
  - **Export Metadata** writes everything to JSON, or to a text report for any other extension.
  - **Edit Metadata** opens a form for the core properties title, subject, author (creator), keywords, description, category and last modified by, plus a table of custom properties (add, change, remove). With one document selected the form shows its current values; with several, only the fields you change are written to each document. Clearing a field removes that property. After saving, the documents are read again and the tables show the values actually stored, and the status line reads *"Updated N of M documents"*.
- **Dependencies.** None for DOCX/XLSX/PPTX: properties are read and written straight from the OOXML package. `olefile` (optional) for reading DOC/XLS/PPT.
- **Safety notes.**
  - Only `docProps/core.xml` and `docProps/custom.xml` are rewritten. Every other part of the package keeps its name, order, timestamp, compression method and content. When a document has no `core.xml` or `custom.xml` yet, the new part is also registered in `[Content_Types].xml` and `_rels/.rels`. The *modified* date is set to the time of the edit.
  - Each document is written to a temporary file next to it, checked (well-formed XML, the new values read back, every other part unchanged) and only then moved over the original, so a failure leaves the original untouched. **Keep a backup copy** (on by default) also saves the original as `<name>.bak` (`.bak1`, `.bak2` … if that exists).
  - A custom property that already has a number, boolean or date type keeps that type; a value that does not fit it is refused.
  - DOC, XLS, PPT and PDF files cannot be edited; they are skipped and listed in the edit form. Password-protected Office files cannot be read or edited.
  - The File menu's import and print actions, and Find, still only show a "will be implemented" message.
- **Common errors.** *"Reading legacy .doc/.xls/.ppt properties needs the optional 'olefile' package (pip install olefile). Editing legacy formats is not supported."* *"None of the selected documents can be edited…"* when only DOC/XLS/PPT/PDF files are selected. *"Not a valid OOXML package (password-protected documents are not supported)"*. *"… holds a i4 value; 'x' is not valid"* for a typed custom property. *"Please select office documents first."*
- **Entry point.** `src.tools.metadata.office_metadata.office_meta_data_editor.OfficeMetaDataEditorGUI` (writer in `office_metadata.ooxml_properties`) · Functional (DOCX/XLSX/PPTX read, edit and export; legacy formats read-only with `olefile`)

## File Touch (`file-touch`)

- **Purpose.** View and set a file's access, modification and (on Windows) creation timestamps. Timestamp settings can be saved as named profiles.
- **Inputs.** A file and the new timestamps, or a saved profile.
- **Outputs.** Updated file timestamps.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.** Changing timestamps affects backup and sync tools that rely on them. **Creation time** is applied on Windows (through `SetFileTime`) when you change it. On Linux and macOS the creation field is read-only, and a note under it explains that the operating system does not let applications change a file's creation time.
- **Common errors.** *"Failed to apply timestamp changes"*: you do not have write permission for the file.
- **Entry point.** `src.tools.metadata.file_touch.file_touch.FileTouchGUI` · Functional
