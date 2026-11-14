"""The PDF Utilities table action shares one engine and preserves user files."""
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest

from src.core.workflows import WorkflowCancelled
from src.tools.pdf_tools import table_extraction
from src.tools.pdf_tools.engines import extraction_engine as engine


def fake_engine(monkeypatch, execute):
    monkeypatch.setattr(engine, "PDFExtractionEngine", lambda: SimpleNamespace(
        table_extraction=SimpleNamespace(execute=execute),
        file_manager=SimpleNamespace(cleanup_temp_files=lambda: None),
    ))


def test_existing_output_is_preserved(tmp_path):
    target = tmp_path / "existing"
    target.mkdir()
    sentinel = target / "table.csv"
    sentinel.write_text("original")
    with pytest.raises(FileExistsError):
        table_extraction.extract_tables_to_directory("input.pdf", str(target))
    assert sentinel.read_text() == "original"


def test_partial_backend_failure_never_publishes_csv(tmp_path, monkeypatch):
    def execute(source, stage, options, tracker):
        (Path(stage) / "partial.csv").write_text("partial")
        return SimpleNamespace(success=False, error_message="disk full", output_files=[])
    fake_engine(monkeypatch, execute)
    target = tmp_path / "tables"
    with pytest.raises(ValueError, match="disk full"):
        table_extraction.extract_tables_to_directory("input.pdf", str(target))
    assert list(tmp_path.iterdir()) == []


def test_cancelled_backend_does_not_publish_outputs(tmp_path, monkeypatch):
    cancel = Event()
    def execute(source, stage, options, tracker):
        path = Path(stage) / "table.csv"
        path.write_text("data")
        cancel.set()
        return SimpleNamespace(success=True, output_files=[str(path)])
    fake_engine(monkeypatch, execute)
    with pytest.raises(WorkflowCancelled):
        table_extraction.extract_tables_to_directory("input.pdf", str(tmp_path / "tables"), cancel=cancel)
    assert list(tmp_path.iterdir()) == []


def test_legacy_window_redirects_to_main_pdf_widget():
    from src.tools.pdf_tools.pdf_content_extraction.extract_tables_camelot import TableExtractorWindow
    from src.tools.pdf_tools.widgets.enhanced_pdf_tools_widget import EnhancedPDFToolsWidget
    assert TableExtractorWindow is EnhancedPDFToolsWidget


def test_main_pdf_action_does_not_spawn_standalone_process(qapp, monkeypatch):
    from src.tools.pdf_tools.widgets.enhanced_pdf_tools_widget import EnhancedPDFToolsWidget
    widget = EnhancedPDFToolsWidget()
    widget.state_manager.current_file = "input.pdf"
    calls = []
    monkeypatch.setattr(widget, "extract_tables", lambda: calls.append("integrated"))
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: pytest.fail("standalone process launched"))
    widget.launch_program("Extract Tables", "extract_tables_camelot.py", "pdf_content_extraction")
    assert calls == ["integrated"]
    widget.close()


def make_table_pdf(path):
    import fitz
    with fitz.open() as doc:
        page = doc.new_page()
        for x in [72, 172, 272]:
            page.draw_line((x, 72), (x, 172))
        for y in [72, 122, 172]:
            page.draw_line((72, y), (272, y))
        for x, y, text in [(82, 97, "Name"), (182, 97, "Count"), (82, 147, "Alice"), (182, 147, "2")]:
            page.insert_text((x, y), text)
        doc.save(path)


def test_real_pdf_to_csv_without_camelot(tmp_path, monkeypatch):
    pytest.importorskip("pdfplumber")
    import csv
    source = tmp_path / "source.pdf"
    make_table_pdf(source)
    before = source.read_bytes()
    monkeypatch.setattr(engine, "CAMELOT_AVAILABLE", False)
    outputs = table_extraction.extract_tables_to_directory(str(source), str(tmp_path / "tables"))
    assert len(outputs) == 1
    with open(outputs[0], newline="", encoding="utf-8") as stream:
        assert list(csv.reader(stream)) == [["Name", "Count"], ["Alice", "2"]]
    assert source.read_bytes() == before


def test_table_write_failure_is_not_reported_as_success(tmp_path, monkeypatch):
    source = tmp_path / "source.pdf"
    make_table_pdf(source)
    def fail(path):
        raise OSError("disk full")
    monkeypatch.setattr(engine, "CAMELOT_AVAILABLE", True)
    monkeypatch.setattr(engine, "camelot", SimpleNamespace(read_pdf=lambda *a, **kw: [SimpleNamespace(to_csv=fail)]), raising=False)
    result = engine.PDFExtractionEngine().extract_tables(str(source), str(tmp_path))
    assert not result.success
    assert "disk full" in result.error_message


def test_integrated_dialog_tracks_typed_output_and_available_methods(qapp, tmp_path, monkeypatch):
    from src.tools.pdf_tools.dialogs.extraction_parameter_dialogs import PDFTableExtractionDialog
    monkeypatch.setattr(engine, "CAMELOT_AVAILABLE", False)
    monkeypatch.setattr(engine, "PDFPLUMBER_AVAILABLE", True)
    dialog = PDFTableExtractionDialog()
    dialog.input_file = "input.pdf"
    dialog.output_edit.setText(str(tmp_path / "chosen"))
    assert dialog.get_output_location() == str(tmp_path / "chosen")
    assert dialog.get_extraction_options()["method"] == "pdfplumber"
    assert dialog.extract_btn.isEnabled()
    dialog.close()


def test_integrated_dialog_disables_extraction_without_backends(qapp, monkeypatch):
    from src.tools.pdf_tools.dialogs.extraction_parameter_dialogs import PDFTableExtractionDialog
    monkeypatch.setattr(engine, "CAMELOT_AVAILABLE", False)
    monkeypatch.setattr(engine, "PDFPLUMBER_AVAILABLE", False)
    dialog = PDFTableExtractionDialog()
    dialog.input_file = "input.pdf"
    dialog.output_edit.setText("tables")
    assert not dialog.extract_btn.isEnabled()
    dialog.close()


def test_main_pdf_background_action_exports_csv(qapp, tmp_path):
    pytest.importorskip("pdfplumber")
    from PyQt5.QtTest import QTest
    from src.tools.pdf_tools.widgets.enhanced_pdf_tools_widget import EnhancedPDFToolsWidget
    source = tmp_path / "source.pdf"
    make_table_pdf(source)
    widget = EnhancedPDFToolsWidget()
    assert widget.start_table_extraction(str(source), str(tmp_path / "tables"), {"method": "pdfplumber"})
    for _ in range(500):
        if widget._table_task.job is None:
            break
        QTest.qWait(10)
    assert widget._table_task.job is None
    assert "Exported 1 tables" in widget.status_label.text()
    assert len(list((tmp_path / "tables").glob("*.csv"))) == 1
    widget.close()
