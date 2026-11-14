"""Use the shared background-task lifecycle for PDF Utilities table exports."""
from src.core.error_codes import resolve_error
from src.gui.background_task import BackgroundTask
from src.tools.pdf_tools.table_extraction import extract_tables_to_directory


class TableExtractionTask(BackgroundTask):
    def __init__(self, window):
        super().__init__(window, "pdf-utilities", window.main_layout, [window.programs_container])

    def extract(self, input_file, output_dir, options=None):
        if self.job is not None:
            return False
        self.window.status_label.setText("Extracting tables…")
        return self.start("extract-tables", lambda: extract_tables_to_directory(
            input_file, output_dir, options, self.cancel), self.completed)

    def completed(self, files):
        self.window.status_label.setText(
            f"Exported {len(files)} tables to CSV." if files else "No tables found in the selected pages."
        )
        self.window.tool_operation_completed.emit("Extract Tables", "extract", True)

    def failed(self, code):
        from src.rfu.localization import tr
        message = tr("DocumentTool.CANCELLED") if code == "DocumentTool.CANCELLED" else resolve_error(code).message
        self.window.status_label.setText(message)
        self.window.tool_operation_completed.emit("Extract Tables", "extract", False)
