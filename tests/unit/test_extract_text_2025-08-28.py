"""
Comprehensive unit tests for extract_text.py
Generated on: 2025-08-28
Target: src/tools/pdf_tools/pdf_content_extraction/extract_text.py
"""

import json
import os
import sys
import tempfile
import threading
import time
from datetime import datetime
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, Mock, call, mock_open, patch

import pytest
from PyQt5 import QtCore, QtWidgets
from PyQt5.QtCore import QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QMessageBox

import importlib
import logging
import types


def _import_legacy_pdf_module(dotted):
    """Import a legacy PDF script module as a package module.

    These scripts do a bare ``from log_config import setup_logger`` (they were
    written to run from their own directory); give them a plain logging shim
    for the duration of the import only.
    """
    shim = types.ModuleType("log_config")
    shim.setup_logger = logging.getLogger
    saved = sys.modules.get("log_config")
    sys.modules["log_config"] = shim
    try:
        return importlib.import_module(dotted)
    finally:
        if saved is None:
            sys.modules.pop("log_config", None)
        else:
            sys.modules["log_config"] = saved


MODULE_PATH = "src.tools.pdf_tools.pdf_content_extraction.extract_text"
extract_text = _import_legacy_pdf_module(MODULE_PATH)
ExtractTextUI = extract_text.ExtractTextUI
extract_text_from_pdf = extract_text.extract_text_from_pdf
main = extract_text.main


@pytest.fixture(autouse=True)
def _sandbox(qapp, tmp_path, monkeypatch):
    """Run in a throw-away cwd (the module writes relative output paths) with a QApplication,
    and never let a real modal QMessageBox block the run."""
    monkeypatch.chdir(tmp_path)
    with patch(MODULE_PATH + ".QMessageBox"):
        yield


def _assert_error_logged(log):
    """Errors are logged at ERROR level, via ``logger.error`` or ``logger.exception``."""
    assert log.error.called or log.exception.called


@pytest.fixture
def mock_logger():
    """Mock the module logger."""
    with patch(MODULE_PATH + ".logger") as mock_log:
        yield mock_log


class TestExtractTextFromPdf:
    """Test extract_text_from_pdf function."""
    
    @pytest.fixture
    def sample_pdf_path(self):
        """Create a temporary PDF file path."""
        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
            yield f.name
        # Cleanup
        try:
            os.unlink(f.name)
        except FileNotFoundError:
            pass
    
    
    def test_extract_text_file_not_found(self, mock_logger):
        """Test extraction with non-existent file."""
        with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications') as mock_msg:
            result = extract_text_from_pdf("/non/existent/file.pdf")
            
            assert result is False
            _assert_error_logged(mock_logger)
            mock_msg.critical.assert_called()
    
    def test_extract_text_invalid_input_path(self, mock_logger):
        """Test extraction with invalid input path."""
        with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications') as mock_msg:
            result = extract_text_from_pdf("")
            
            assert result is False
            _assert_error_logged(mock_logger)
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    def test_extract_text_success_no_output_file(self, mock_pdf_open, mock_exists, mock_logger):
        """Test successful text extraction without output file."""
        mock_exists.return_value = True
        
        # Mock PDF structure
        mock_page = Mock()
        mock_page.extract_text.return_value = "Sample text from page 1"
        
        mock_pdf = MagicMock()
        mock_pdf.pages = [mock_page]
        mock_pdf.__enter__.return_value = mock_pdf
        mock_pdf.__exit__.return_value = None
        
        mock_pdf_open.return_value = mock_pdf
        
        result = extract_text_from_pdf("test.pdf")
        
        assert isinstance(result, str)
        assert "Sample text from page 1" in result
        assert "=== Page 1 ===" in result
        mock_logger.info.assert_called()
        mock_logger.debug.assert_called()
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    @patch('builtins.open', new_callable=mock_open)
    def test_extract_text_success_with_output_file(self, mock_file_open, mock_pdf_open, mock_exists, mock_logger):
        """Test successful text extraction with output file."""
        mock_exists.return_value = True
        
        # Mock PDF structure
        mock_page = Mock()
        mock_page.extract_text.return_value = "Sample text"
        
        mock_pdf = MagicMock()
        mock_pdf.pages = [mock_page]
        mock_pdf.__enter__.return_value = mock_pdf
        mock_pdf.__exit__.return_value = None
        
        mock_pdf_open.return_value = mock_pdf
        
        result = extract_text_from_pdf("test.pdf", "output.txt")
        
        assert result is True
        mock_file_open.assert_called_once_with("output.txt", 'w', encoding='utf-8')
        mock_logger.info.assert_called()
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    def test_extract_text_multiple_pages(self, mock_pdf_open, mock_exists, mock_logger):
        """Test text extraction from multiple pages."""
        mock_exists.return_value = True
        
        # Mock multiple pages
        mock_page1 = Mock()
        mock_page1.extract_text.return_value = "Page 1 text"
        
        mock_page2 = Mock()
        mock_page2.extract_text.return_value = "Page 2 text"
        
        mock_page3 = Mock()
        mock_page3.extract_text.return_value = "Page 3 text"
        
        mock_pdf = MagicMock()
        mock_pdf.pages = [mock_page1, mock_page2, mock_page3]
        mock_pdf.__enter__.return_value = mock_pdf
        mock_pdf.__exit__.return_value = None
        
        mock_pdf_open.return_value = mock_pdf
        
        result = extract_text_from_pdf("test.pdf")
        
        assert isinstance(result, str)
        assert "Page 1 text" in result
        assert "Page 2 text" in result
        assert "Page 3 text" in result
        assert "=== Page 1 ===" in result
        assert "=== Page 2 ===" in result
        assert "=== Page 3 ===" in result
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    def test_extract_text_specific_pages(self, mock_pdf_open, mock_exists, mock_logger):
        """Test text extraction from specific pages."""
        mock_exists.return_value = True
        
        # Mock multiple pages
        pages = []
        for i in range(5):
            mock_page = Mock()
            mock_page.extract_text.return_value = f"Page {i+1} text"
            pages.append(mock_page)
        
        mock_pdf = MagicMock()
        mock_pdf.pages = pages
        mock_pdf.__enter__.return_value = mock_pdf
        mock_pdf.__exit__.return_value = None
        
        mock_pdf_open.return_value = mock_pdf
        
        # Test extracting pages 2-4
        result = extract_text_from_pdf("test.pdf", pages="2-4")
        
        assert isinstance(result, str)
        assert "Page 2 text" in result
        assert "Page 3 text" in result
        assert "Page 4 text" in result
        assert "Page 1 text" not in result
        assert "Page 5 text" not in result
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    def test_extract_text_specific_pages_comma_separated(self, mock_pdf_open, mock_exists, mock_logger):
        """Test text extraction from comma-separated specific pages."""
        mock_exists.return_value = True
        
        # Mock multiple pages
        pages = []
        for i in range(5):
            mock_page = Mock()
            mock_page.extract_text.return_value = f"Page {i+1} text"
            pages.append(mock_page)
        
        mock_pdf = MagicMock()
        mock_pdf.pages = pages
        mock_pdf.__enter__.return_value = mock_pdf
        mock_pdf.__exit__.return_value = None
        
        mock_pdf_open.return_value = mock_pdf
        
        # Test extracting pages 1, 3, 5
        result = extract_text_from_pdf("test.pdf", pages="1,3,5")
        
        assert isinstance(result, str)
        assert "Page 1 text" in result
        assert "Page 3 text" in result
        assert "Page 5 text" in result
        assert "Page 2 text" not in result
        assert "Page 4 text" not in result
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    def test_extract_text_invalid_page_range(self, mock_exists, mock_logger):
        """Test extraction with invalid page range."""
        mock_exists.return_value = True
        
        with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications') as mock_msg:
            result = extract_text_from_pdf("test.pdf", pages="invalid-range")
            
            assert result is False
            _assert_error_logged(mock_logger)
            mock_msg.critical.assert_called()
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    def test_extract_text_page_out_of_range(self, mock_pdf_open, mock_exists, mock_logger):
        """Test extraction with page numbers out of range."""
        mock_exists.return_value = True
        
        # Mock single page PDF
        mock_page = Mock()
        mock_page.extract_text.return_value = "Page 1 text"
        
        mock_pdf = MagicMock()
        mock_pdf.pages = [mock_page]
        mock_pdf.__enter__.return_value = mock_pdf
        mock_pdf.__exit__.return_value = None
        
        mock_pdf_open.return_value = mock_pdf
        
        result = extract_text_from_pdf("test.pdf", pages="1,5")  # Page 5 doesn't exist
        
        assert isinstance(result, str)
        assert "Page 1 text" in result
        mock_logger.warning.assert_called()
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    def test_extract_text_page_extraction_error(self, mock_pdf_open, mock_exists, mock_logger):
        """Test handling of page extraction errors."""
        mock_exists.return_value = True
        
        # Mock page that raises exception
        mock_page = Mock()
        mock_page.extract_text.side_effect = Exception("Page extraction error")
        
        mock_pdf = MagicMock()
        mock_pdf.pages = [mock_page]
        mock_pdf.__enter__.return_value = mock_pdf
        mock_pdf.__exit__.return_value = None
        
        mock_pdf_open.return_value = mock_pdf
        
        with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications') as mock_msg:
            result = extract_text_from_pdf("test.pdf")
            
            # Should return empty string but not fail completely
            assert isinstance(result, str)
            _assert_error_logged(mock_logger)
            mock_msg.warning.assert_called()
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    def test_extract_text_empty_pages(self, mock_pdf_open, mock_exists, mock_logger):
        """Test extraction from pages with no text."""
        mock_exists.return_value = True
        
        # Mock page with no text
        mock_page1 = Mock()
        mock_page1.extract_text.return_value = None
        
        mock_page2 = Mock()
        mock_page2.extract_text.return_value = ""
        
        mock_page3 = Mock()
        mock_page3.extract_text.return_value = "Some text"
        
        mock_pdf = MagicMock()
        mock_pdf.pages = [mock_page1, mock_page2, mock_page3]
        mock_pdf.__enter__.return_value = mock_pdf
        mock_pdf.__exit__.return_value = None
        
        mock_pdf_open.return_value = mock_pdf
        
        result = extract_text_from_pdf("test.pdf")
        
        assert isinstance(result, str)
        assert "Some text" in result
        assert "=== Page 3 ===" in result
        # Pages 1 and 2 should not have content sections
        assert result.count("===") == 2  # Only opening and closing for page 3
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    def test_extract_text_pdf_open_error(self, mock_pdf_open, mock_exists, mock_logger):
        """Test handling of PDF opening errors."""
        mock_exists.return_value = True
        mock_pdf_open.side_effect = Exception("Cannot open PDF")
        
        with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications') as mock_msg:
            result = extract_text_from_pdf("test.pdf")
            
            assert result is False
            _assert_error_logged(mock_logger)
            mock_msg.critical.assert_called()
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    @patch('builtins.open', new_callable=mock_open)
    def test_extract_text_file_save_error(self, mock_file_open, mock_pdf_open, mock_exists, mock_logger):
        """Test handling of file save errors."""
        mock_exists.return_value = True
        
        # Mock PDF structure
        mock_page = Mock()
        mock_page.extract_text.return_value = "Sample text"
        
        mock_pdf = MagicMock()
        mock_pdf.pages = [mock_page]
        mock_pdf.__enter__.return_value = mock_pdf
        mock_pdf.__exit__.return_value = None
        
        mock_pdf_open.return_value = mock_pdf
        mock_file_open.side_effect = PermissionError("Cannot write file")
        
        with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications') as mock_msg:
            result = extract_text_from_pdf("test.pdf", "output.txt")
            
            assert result is False
            _assert_error_logged(mock_logger)
            mock_msg.critical.assert_called()
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    def test_extract_text_unexpected_error(self, mock_exists, mock_logger):
        """Test handling of unexpected errors."""
        mock_exists.side_effect = Exception("Unexpected error")
        
        with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications') as mock_msg:
            result = extract_text_from_pdf("test.pdf")
            
            assert result is False
            _assert_error_logged(mock_logger)
            mock_msg.critical.assert_called()


@pytest.fixture(scope="module")
def qapp():
    """Create QApplication instance for testing."""
    app = QApplication.instance()
    if app is None:
        app = (QApplication.instance() or QApplication([]))
    yield app
    # Don't quit the app as it might be used by other tests


class TestEdgeCases:
    """Test edge cases and error conditions."""
    
    def test_extract_text_unicode_content(self):
        """Test extraction with Unicode content."""
        with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists', return_value=True):
            with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open') as mock_pdf_open:
                # Mock page with Unicode content
                mock_page = Mock()
                mock_page.extract_text.return_value = "文字 テスト Тест 🚀"
                
                mock_pdf = MagicMock()
                mock_pdf.pages = [mock_page]
                mock_pdf.__enter__.return_value = mock_pdf
                mock_pdf.__exit__.return_value = None
                
                mock_pdf_open.return_value = mock_pdf
                
                result = extract_text_from_pdf("test.pdf")
                
                assert isinstance(result, str)
                assert "文字 テスト Тест 🚀" in result
    
    def test_extract_text_very_large_page_range(self):
        """Test extraction with very large page range."""
        with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists', return_value=True):
            with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open') as mock_pdf_open:
                # Mock PDF with only 2 pages
                pages = [Mock(), Mock()]
                for i, page in enumerate(pages):
                    page.extract_text.return_value = f"Page {i+1}"
                
                mock_pdf = MagicMock()
                mock_pdf.pages = pages
                mock_pdf.__enter__.return_value = mock_pdf
                mock_pdf.__exit__.return_value = None
                
                mock_pdf_open.return_value = mock_pdf
                
                # Request pages 1-100
                result = extract_text_from_pdf("test.pdf", pages="1-100")
                
                assert isinstance(result, str)
                assert "Page 1" in result
                assert "Page 2" in result
    
    def test_extract_text_negative_page_numbers(self):
        """Test extraction with negative page numbers."""
        with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists', return_value=True):
            with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications') as mock_msg:
                result = extract_text_from_pdf("test.pdf", pages="-1,0,1")
                
                assert result is False
                mock_msg.critical.assert_called()
    
    def test_extract_text_empty_page_range(self):
        """Test extraction with empty page range."""
        with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists', return_value=True):
            with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open') as mock_pdf_open:
                mock_page = Mock()
                mock_page.extract_text.return_value = "Sample text"
                
                mock_pdf = MagicMock()
                mock_pdf.pages = [mock_page]
                mock_pdf.__enter__.return_value = mock_pdf
                mock_pdf.__exit__.return_value = None
                
                mock_pdf_open.return_value = mock_pdf
                
                # Empty pages string should extract all pages
                result = extract_text_from_pdf("test.pdf", pages="")
                
                assert isinstance(result, str)
                assert "Sample text" in result
    
    def test_concurrent_extractions(self, tmp_path):
        """Concurrent real files must keep each document's text separate."""
        from concurrent.futures import ThreadPoolExecutor
        import fitz

        sources = []
        for identifier in range(3):
            path = tmp_path / f'input{identifier}.pdf'
            with fitz.open() as document:
                document.new_page().insert_text((72, 72), f'Content from file {identifier}')
                document.save(path)
            sources.append(str(path))
        with ThreadPoolExecutor(max_workers=3) as executor:
            results = list(executor.map(extract_text_from_pdf, sources))
        for identifier, result in enumerate(results):
            assert f'Content from file {identifier}' in result

    def test_memory_stress_large_text(self):
        """Test extraction with very large text content."""
        with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists', return_value=True):
            with patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open') as mock_pdf_open:
                # Mock page with large content (1MB of text)
                large_content = "A" * (1024 * 1024)
                mock_page = Mock()
                mock_page.extract_text.return_value = large_content
                
                mock_pdf = MagicMock()
                mock_pdf.pages = [mock_page]
                mock_pdf.__enter__.return_value = mock_pdf
                mock_pdf.__exit__.return_value = None
                
                mock_pdf_open.return_value = mock_pdf
                
                result = extract_text_from_pdf("large_test.pdf")
                
                assert isinstance(result, str)
                assert len(result) > 1024 * 1024  # Should include headers and content


# Test configuration and fixtures for pytest
@pytest.fixture(scope="session")
def test_session_info():
    """Provide test session information."""
    return {
        "start_time": datetime.now(),
        "test_file": "test_extract_text_2025-08-28.py",
        "target_module": "src.tools.pdf_tools.pdf_content_extraction.extract_text.py"
    }


# Pytest configuration
def pytest_configure(config):
    """Configure pytest with custom markers."""
    config.addinivalue_line(
        "markers", "integration: mark test as integration test"
    )
    config.addinivalue_line(
        "markers", "slow: mark test as slow running"
    )
    config.addinivalue_line(
        "markers", "gui: mark test as GUI test requiring display"
    )


def pytest_collection_modifyitems(config, items):
    """Modify test collection to add markers based on test names."""
    for item in items:
        # Mark integration tests
        if "integration" in item.name.lower():
            item.add_marker(pytest.mark.integration)
        
        # Mark slow tests
        if any(keyword in item.name.lower() for keyword in ["concurrent", "thread", "stress", "large"]):
            item.add_marker(pytest.mark.slow)
        
        # Mark GUI tests
        if any(keyword in item.name.lower() for keyword in ["ui", "gui", "widget", "dialog"]):
            item.add_marker(pytest.mark.gui)


if __name__ == "__main__":
    # Run tests when script is executed directly
    pytest.main([__file__, "-v", "--tb=short"])