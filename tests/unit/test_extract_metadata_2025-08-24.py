"""Current native PDF metadata inspection and date formatting."""
from unittest.mock import patch
import pytest
import fitz
from src.tools.pdf_tools.pdf_content_extraction import extract_metadata as tool
from src.tools.pdf_tools.pdf_content_extraction.extract_metadata import transform_date

class TestTransformDate:
    """Test cases for the transform_date function"""
    
    def test_transform_date_valid_format(self):
        """Test transform_date with valid PDF date format"""
        # Test standard PDF date format
        pdf_date = "D:20230815142530"
        expected = "2023-08-15T14:25:30"
        result = transform_date(pdf_date)
        assert result == expected
    
    def test_transform_date_without_d_prefix(self):
        """Test transform_date with date string without D: prefix"""
        pdf_date = "20230815142530"
        expected = "2023-08-15T14:25:30"
        result = transform_date(pdf_date)
        assert result == expected
    
    def test_transform_date_with_timezone(self):
        """Test transform_date with timezone information"""
        pdf_date = "D:20230815142530+05'00'"
        expected = "2023-08-15T14:25:30"
        result = transform_date(pdf_date)
        assert result == expected
    
    def test_transform_date_edge_cases(self):
        """Test transform_date with edge case dates"""
        # New Year's Day
        pdf_date = "D:20240101000000"
        expected = "2024-01-01T00:00:00"
        result = transform_date(pdf_date)
        assert result == expected
        
        # December 31st
        pdf_date = "D:20231231235959"
        expected = "2023-12-31T23:59:59"
        result = transform_date(pdf_date)
        assert result == expected
    
    def test_transform_date_invalid_format(self):
        """Test transform_date with invalid date format"""
        # Invalid date string should return the original string
        pdf_date = "invalid_date"
        result = transform_date(pdf_date)
        assert result == pdf_date
    
    def test_transform_date_empty_string(self):
        """Test transform_date with empty string"""
        pdf_date = ""
        result = transform_date(pdf_date)
        assert result == pdf_date
    
    def test_transform_date_partial_format(self):
        """Test transform_date with partial date format"""
        pdf_date = "D:2023"
        result = transform_date(pdf_date)
        # Should return the date without the D: prefix due to the way the function works
        assert result == "2023"

def test_real_metadata_inspection_preserves_source(qtbot, tmp_path, monkeypatch):
    source = tmp_path / 'source.pdf'
    with fitz.open() as document:
        document.new_page()
        document.set_metadata({'title': 'Coreinator metadata', 'creationDate': 'D:20261114120000Z'})
        document.save(source)
    original = source.read_bytes()
    monkeypatch.chdir(tmp_path)
    window = tool.MetadataExtractorUI()
    qtbot.addWidget(window)
    monkeypatch.setattr(tool.QFileDialog, 'getOpenFileName', lambda *a: (str(source), ''))
    window.browseButton.click()
    window.extractButton.click()
    text = window.outputText.toPlainText()
    assert 'Coreinator metadata' in text
    assert '2026-11-14T12:00:00' in text
    assert source.read_bytes() == original


def test_missing_metadata_source_is_reported(qtbot, tmp_path):
    window = tool.MetadataExtractorUI()
    qtbot.addWidget(window)
    window.inputFileEdit.setText(str(tmp_path / 'missing.pdf'))
    window.extract_metadata()
    assert not window.outputText.toPlainText()
