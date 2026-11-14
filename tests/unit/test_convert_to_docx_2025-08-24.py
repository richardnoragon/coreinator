"""Real PDF-to-DOCX backend and current native window workflows."""
from pathlib import Path
import fitz
from docx import Document
from src.tools.pdf_tools.pdf_conversion import convert_to_docx as tool


def test_real_pdf_to_selected_docx_preserves_source(tmp_path):
    source = tmp_path / 'source.pdf'
    destination = tmp_path / 'selected.docx'
    with fitz.open() as document:
        document.new_page().insert_text((72, 72), 'First page text')
        document.new_page().insert_text((72, 72), 'Second page text')
        document.save(source)
    original = source.read_bytes()
    assert tool.convert_pdf2docx(str(source), str(destination), pages=(0,)) is True
    text = '\n'.join(paragraph.text for paragraph in Document(destination).paragraphs)
    assert 'First page text' in text
    assert 'Second page text' not in text
    assert source.read_bytes() == original
    assert not source.with_suffix('.docx').exists()


def test_missing_source_does_not_exit_or_replace_output(tmp_path):
    output = tmp_path / 'keep.docx'
    output.write_bytes(b'original')
    assert tool.convert_pdf2docx(str(tmp_path / 'missing.pdf'), str(output)) is False
    assert output.read_bytes() == b'original'


def test_backend_failure_preserves_existing_output(tmp_path, monkeypatch):
    source = tmp_path / 'source.pdf'
    source.write_bytes(b'input')
    output = tmp_path / 'keep.docx'
    output.write_bytes(b'original')
    before = {p.name for p in tmp_path.iterdir()}
    def fail(**arguments):
        Path(arguments['docx_file']).write_bytes(b'partial')
        raise RuntimeError('conversion failed')
    monkeypatch.setattr(tool, 'parse', fail)
    assert tool.convert_pdf2docx(str(source), str(output)) is False
    assert output.read_bytes() == b'original'
    assert {p.name for p in tmp_path.iterdir()} == before


def test_converter_window_loads(qtbot, qapp):
    original_font = qapp.font()
    try:
        window = tool.ConvertWindow()
        qtbot.addWidget(window)
        assert window.status_label.text()
    finally:
        qapp.setFont(original_font)


def test_missing_backend_is_reported_without_exit(tmp_path, monkeypatch):
    source = tmp_path / 'source.pdf'
    source.write_bytes(b'input')
    monkeypatch.setattr(tool, 'parse', None)
    assert tool.convert_pdf2docx(str(source), str(tmp_path / 'output.docx')) is False
