# PDF Tools

These tools view, extract from and restructure PDF documents. The hub has a dedicated **PDF Tools** tab, which is the PDF Utilities widget, and the individual tools also appear in the catalogue.

## PDF Utilities (`pdf-utilities`)

The alias *PDF Tools* also opens this tool.

- **Purpose.** A launcher that finds PDF programs by scanning the `src/tools/pdf_tools/` folder structure, groups them into categories and runs them against the currently selected PDF.
- **Inputs.** A PDF file (the working file shared by the PDF tools) and a program to run.
- **Outputs.** Whatever the selected program produces. The widget also keeps a recent-files list and an operation history.
- **Dependencies.** PyQt5. Split needs PyMuPDF. Each other program brings its own dependencies.
- **Safety notes.** Extract Tables and Split run inside the hub (see below). Other programs start as **separate Python processes** (`python <program> <pdf>`). About 1.5 s after starting one, the status line shows *"Launched <name>"* only if it is still running or exited cleanly; otherwise it shows *"<name> could not start: <last error line>"*. Only folders inside the project are scanned. **Clear Cache** resets the shared state.
- **Common errors.** *"No PDF file selected."* *"<name> could not start: …"*: the program crashed on start, usually a missing optional dependency named in the message.
- **Entry point.** `src.tools.pdf_tools.widgets.enhanced_pdf_tools_widget.EnhancedPDFToolsWidget` · Functional (launcher)

## Extract Tables (inside PDF Utilities)

Open **PDF Utilities → Content Extraction → Extract Tables** after selecting a PDF. The standalone Camelot window has been retired.

- **Inputs.** An unencrypted PDF, a new output folder, and an optional page range.
- **Outputs.** One CSV per detected table. The source PDF and existing output folders are preserved. Failed or cancelled exports clean up their staged files.
- **Dependencies.** PyMuPDF for input validation, plus `pdfplumber` or `camelot-py`. Only installed backends appear in the extraction dialog. For the verified fallback, install `pdfplumber` in the project environment.
- **Operation.** Extraction runs in the background using the shared PDF engine. Cancellation is checked between pages/tables; it cannot interrupt a backend while that backend is parsing a page.
- **Common errors.** Choose a folder that does not already exist. If no backend is installed, extraction is disabled with an explanation. A PDF without detected tables reports “No tables found” and creates no output folder.
- **Compatibility.** The old `TableExtractorWindow` name opens PDF Utilities. Legacy `extract_tables()` calls delegate to the same shared workflow.

## Split (inside PDF Utilities)

Open **PDF Utilities → Basic Operations → Split** after selecting a PDF. The Split window opens in-process with that PDF loaded. It can also run standalone: `python src/tools/pdf_tools/pdf_basic_operations/split.py [input.pdf]`.

- **Inputs.** An unencrypted PDF (the page count is shown), an output folder (default: `<name>_split` next to the PDF) and a mode: one file per page, a fixed number of pages per file, or custom ranges such as `1-3,5`.
- **Outputs.** One PDF per page or range, named `<name>_page_<n>.pdf` or `<name>_pages_<a>-<b>.pdf`. The output folder is created if needed. **Existing files are never overwritten**: a clash gets a numbered name such as `<name>_page_1 (2).pdf`. The source PDF is not changed.
- **Dependencies.** PyMuPDF (`fitz`). Without it, the window explains that PyMuPDF is missing and **Split PDF** stays disabled.
- **Common errors.** *"Invalid page range format"* or *"Page range '…' is outside the document"*. *"The PDF is password protected; decrypt it first."*

## Extract Links (`pdf-extract-links`)

- **Purpose.** List every hyperlink in a PDF and export the list.
- **Inputs.** An **unencrypted** PDF.
- **Outputs.** A CSV file. **Save As** writes it atomically, so a failed write never leaves a half-written file.
- **Dependencies.** **PyMuPDF (`fitz`) is required.** Without it, the hub reports the tool as unavailable.
- **Safety notes.** Read-only on the PDF.
- **Common errors.** *"An unencrypted PDF is required."* On Python 3.14, PyMuPDF 1.25.x may fail to import, so upgrade PyMuPDF.
- **Entry point.** `src.tools.pdf_tools.pdf_content_extraction.extract_links.ExtractLinksUI` · Functional

## Page Administration (`pdf-page-administration`)

- **Purpose.** Plan page-level edits with a preview: reorder, rotate, remove, insert pages from another PDF, and extract pages.
- **Inputs.** A PDF, and optionally a second PDF to insert pages from.
- **Outputs.** A new PDF, written with **Save As** or **export**. The original is never modified in place. You can hand an exported PDF to Extract Links.
- **Dependencies.** **PyMuPDF (`fitz`) is required.** Without it, the hub reports the tool as unavailable.
- **Safety notes.** Every edit is an in-memory plan with full **undo/redo**. Nothing is written until you save.
- **Common errors.** The tool is unavailable when PyMuPDF is missing or fails to import.
- **Entry point.** `src.tools.pdf_tools.page_administration.PageAdministrationGUI` · Functional

## HTML to PDF (PDF Tools or PDF Utilities → PDF Conversion)

- **Purpose.** Convert an HTTP/HTTPS page, a local HTML file, or pasted HTML into a PDF, including JavaScript-generated content.
- **Inputs.** Pick URL, HTML file, or HTML text; choose a PDF output filename.
- **Outputs.** An A4 PDF with backgrounds. Conversion runs in a separate process, supports Cancel, and publishes only a complete PDF. Source files are preserved.
- **Dependencies.** Playwright 1.65.1 and its matching Chromium headless runtime. Install project requirements, then run `python scripts/install_html_renderer.py` using the same environment that runs Coreinator. If Linux libraries are missing, use `python scripts/install_html_renderer.py --with-system-deps` (administrator access may be required).
- **Storage.** The downloaded runtime is excluded from Git at `.playwright/`. Set `PLAYWRIGHT_BROWSERS_PATH` to use another location consistently for installation and execution.
- **Common errors.** A missing or broken renderer displays repair guidance. HTTP errors and navigation timeouts stop conversion. Rendering a busy or unavailable page may time out; Cancel stops the separate renderer.
- **Entry point.** Both integrated PDF Tools and PDF Utilities open `src.tools.pdf_tools.pdf_conversion.convert_html_to_pdf.HtmlToPdfConverter`. This replaces the old pdfkit/wkhtmltopdf implementation and mismatched Designer file.

The renderer uses the [Playwright browser runtime](https://playwright.dev/python/docs/browsers) and [Chromium PDF API](https://playwright.dev/python/docs/api/class-page#page-pdf).

## OCR runtime

OCR uses the Tesseract executable on PATH, or the executable specified by `TESSERACT_CMD`, with `pytesseract` from the application requirements. Install Tesseract and its English language data before using OCR. On Debian/Ubuntu, the `tesseract-ocr` package supplies this runtime.

## Standalone PDF readers and Word export

- The PDF text extractor opens a PDF, reads optional page selections, and saves extracted text through Save As.
- The PDF metadata inspector reads document information and formats PDF dates without changing the PDF.
- PDF-to-DOCX uses the selected output path and publishes complete exports atomically. Conversion failures preserve an existing output file and do not exit Coreinator. The `pdf2docx` dependency is included in the application requirements.
