"""
Comprehensive unit tests for extract_text.py
Generated on: 2025-08-30
Test framework: pytest
Coverage: All functions and methods with edge cases
"""

import json
import os
import sys
import tempfile
from datetime import datetime
from io import StringIO
from unittest.mock import MagicMock, Mock, mock_open, patch

import pytest

# Add the source directories to Python path
test_dir = os.path.dirname(__file__)
project_root = os.path.join(test_dir, '..', '..')
src_root = os.path.join(project_root, 'src')
extract_text_dir = os.path.join(src_root, 'utilities', 'pdf_tools', 'pdf_content_extraction')

sys.path.insert(0, project_root)
sys.path.insert(0, src_root)
sys.path.insert(0, extract_text_dir)
sys.path.insert(0, test_dir)  # For our mock log_config

# Import the module under test
from src.tools.pdf_tools.pdf_content_extraction import extract_text
# Mock the log_config module before importing extract_text
from src.tools.pdf_tools.pdf_basic_operations import log_config
class TestExtractTextFromPdf:
    """Test cases for extract_text_from_pdf function"""
    
    @pytest.fixture
    def setup_test_environment(self):
        """Setup test environment with temporary files and mock data"""
        self.test_data = {
            'execution_timestamp': datetime.now().isoformat(),
            'test_results': [],
            'setup_complete': True
        }
        
        # Create temporary directory
        self.temp_dir = tempfile.mkdtemp()
        self.temp_pdf_path = os.path.join(self.temp_dir, 'test.pdf')
        self.temp_output_path = os.path.join(self.temp_dir, 'output.txt')
        
        # Mock PDF content
        self.mock_page_text = "This is sample text from page {}"
        
        yield self.test_data
        
        # Cleanup
        if os.path.exists(self.temp_dir):
            import shutil
            shutil.rmtree(self.temp_dir)
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications')
    def test_extract_text_from_pdf_success(self, mock_msgbox, mock_exists, mock_pdfplumber, setup_test_environment):
        """Test successful text extraction from PDF"""
        # Arrange
        mock_exists.return_value = True
        mock_pdf = MagicMock()
        mock_page = MagicMock()
        mock_page.extract_text.return_value = "Sample page text"
        mock_pdf.pages = [mock_page, mock_page]
        mock_pdfplumber.return_value.__enter__.return_value = mock_pdf
        
        with patch('builtins.open', mock_open()) as mock_file:
            # Act
            result = extract_text.extract_text_from_pdf(
                input_file="test.pdf",
                output_file="output.txt",
                pages=None
            )
            
            # Assert
            assert result is True
            mock_exists.assert_called_once_with("test.pdf")
            mock_pdfplumber.assert_called_once_with("test.pdf")
            mock_file.assert_called_once_with("output.txt", 'w', encoding='utf-8')
            
            # Record test result
            setup_test_environment['test_results'].append({
                'test_name': 'test_extract_text_from_pdf_success',
                'status': 'PASSED',
                'execution_time': datetime.now().isoformat(),
                'assertions_passed': 4
            })
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications')
    def test_extract_text_from_pdf_file_not_found(self, mock_msgbox, mock_exists, setup_test_environment):
        """Test error handling when input file doesn't exist"""
        # Arrange
        mock_exists.return_value = False
        
        # Act
        result = extract_text.extract_text_from_pdf(
            input_file="nonexistent.pdf",
            output_file="output.txt"
        )
        
        # Assert
        assert result is False
        mock_exists.assert_called_once_with("nonexistent.pdf")
        mock_msgbox.critical.assert_called_once()
        
        # Record test result
        setup_test_environment['test_results'].append({
            'test_name': 'test_extract_text_from_pdf_file_not_found',
            'status': 'PASSED',
            'execution_time': datetime.now().isoformat(),
            'assertions_passed': 3
        })
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications')
    def test_extract_text_from_pdf_with_page_range(self, mock_msgbox, mock_exists, mock_pdfplumber, setup_test_environment):
        """Test text extraction with specific page range"""
        # Arrange
        mock_exists.return_value = True
        mock_pdf = MagicMock()
        mock_pages = [MagicMock() for _ in range(5)]
        for i, page in enumerate(mock_pages):
            page.extract_text.return_value = f"Page {i+1} text"
        mock_pdf.pages = mock_pages
        mock_pdfplumber.return_value.__enter__.return_value = mock_pdf
        
        # Act
        result = extract_text.extract_text_from_pdf(
            input_file="test.pdf",
            pages="1,3,5"
        )
        
        # Assert
        assert isinstance(result, str)
        assert "Page 1" in result
        assert "Page 3" in result
        assert "Page 5" in result
        assert "Page 2" not in result
        assert "Page 4" not in result
        
        # Record test result
        setup_test_environment['test_results'].append({
            'test_name': 'test_extract_text_from_pdf_with_page_range',
            'status': 'PASSED',
            'execution_time': datetime.now().isoformat(),
            'assertions_passed': 5
        })
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications')
    def test_extract_text_from_pdf_with_range_notation(self, mock_msgbox, mock_exists, mock_pdfplumber, setup_test_environment):
        """Test text extraction with page range notation (e.g., 1-3)"""
        # Arrange
        mock_exists.return_value = True
        mock_pdf = MagicMock()
        mock_pages = [MagicMock() for _ in range(5)]
        for i, page in enumerate(mock_pages):
            page.extract_text.return_value = f"Page {i+1} text"
        mock_pdf.pages = mock_pages
        mock_pdfplumber.return_value.__enter__.return_value = mock_pdf
        
        # Act
        result = extract_text.extract_text_from_pdf(
            input_file="test.pdf",
            pages="2-4"
        )
        
        # Assert
        assert isinstance(result, str)
        assert "Page 2" in result
        assert "Page 3" in result
        assert "Page 4" in result
        assert "Page 1" not in result
        assert "Page 5" not in result
        
        # Record test result
        setup_test_environment['test_results'].append({
            'test_name': 'test_extract_text_from_pdf_with_range_notation',
            'status': 'PASSED',
            'execution_time': datetime.now().isoformat(),
            'assertions_passed': 5
        })
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications')
    def test_extract_text_from_pdf_invalid_page_range(self, mock_msgbox, mock_exists, setup_test_environment):
        """Test error handling for invalid page range format"""
        # Arrange
        mock_exists.return_value = True
        
        # Act
        result = extract_text.extract_text_from_pdf(
            input_file="test.pdf",
            pages="invalid-range"
        )
        
        # Assert
        assert result is False
        mock_msgbox.critical.assert_called_once()
        
        # Record test result
        setup_test_environment['test_results'].append({
            'test_name': 'test_extract_text_from_pdf_invalid_page_range',
            'status': 'PASSED',
            'execution_time': datetime.now().isoformat(),
            'assertions_passed': 2
        })
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications')
    def test_extract_text_from_pdf_page_out_of_range(self, mock_msgbox, mock_exists, mock_pdfplumber, setup_test_environment):
        """Test handling of page numbers out of range"""
        # Arrange
        mock_exists.return_value = True
        mock_pdf = MagicMock()
        mock_pages = [MagicMock() for _ in range(3)]
        for i, page in enumerate(mock_pages):
            page.extract_text.return_value = f"Page {i+1} text"
        mock_pdf.pages = mock_pages
        mock_pdfplumber.return_value.__enter__.return_value = mock_pdf
        
        # Act
        result = extract_text.extract_text_from_pdf(
            input_file="test.pdf",
            pages="1,5"  # Page 5 doesn't exist
        )
        
        # Assert
        assert isinstance(result, str)
        assert "Page 1" in result
        # Should handle page 5 gracefully
        
        # Record test result
        setup_test_environment['test_results'].append({
            'test_name': 'test_extract_text_from_pdf_page_out_of_range',
            'status': 'PASSED',
            'execution_time': datetime.now().isoformat(),
            'assertions_passed': 2
        })
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications')
    def test_extract_text_from_pdf_no_text_content(self, mock_msgbox, mock_exists, mock_pdfplumber, setup_test_environment):
        """Test handling of PDF pages with no text content"""
        # Arrange
        mock_exists.return_value = True
        mock_pdf = MagicMock()
        mock_page = MagicMock()
        mock_page.extract_text.return_value = None  # No text content
        mock_pdf.pages = [mock_page]
        mock_pdfplumber.return_value.__enter__.return_value = mock_pdf
        
        # Act
        result = extract_text.extract_text_from_pdf(
            input_file="test.pdf"
        )
        
        # Assert
        assert isinstance(result, str)
        # Should handle empty pages gracefully
        
        # Record test result
        setup_test_environment['test_results'].append({
            'test_name': 'test_extract_text_from_pdf_no_text_content',
            'status': 'PASSED',
            'execution_time': datetime.now().isoformat(),
            'assertions_passed': 1
        })
    
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.pdfplumber.open')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text.os.path.exists')
    @patch('src.tools.pdf_tools.pdf_content_extraction.extract_text._notifications')
    def test_extract_text_from_pdf_save_error(self, mock_msgbox, mock_exists, mock_pdfplumber, setup_test_environment):
        """Test error handling when saving to file fails"""
        # Arrange
        mock_exists.return_value = True
        mock_pdf = MagicMock()
        mock_page = MagicMock()
        mock_page.extract_text.return_value = "Sample text"
        mock_pdf.pages = [mock_page]
        mock_pdfplumber.return_value.__enter__.return_value = mock_pdf
        
        with patch('builtins.open', side_effect=IOError("Permission denied")):
            # Act
            result = extract_text.extract_text_from_pdf(
                input_file="test.pdf",
                output_file="readonly_output.txt"
            )
            
            # Assert
            assert result is False
            mock_msgbox.critical.assert_called()
        
        # Record test result
        setup_test_environment['test_results'].append({
            'test_name': 'test_extract_text_from_pdf_save_error',
            'status': 'PASSED',
            'execution_time': datetime.now().isoformat(),
            'assertions_passed': 2
        })




def test_real_ui_extract_and_save(qtbot, tmp_path, monkeypatch):
    import fitz
    source = tmp_path / 'input.pdf'
    with fitz.open() as pdf:
        pdf.new_page().insert_text((72, 72), 'Coreinator PDF text')
        pdf.save(source)
    monkeypatch.chdir(tmp_path)
    window = extract_text.ExtractTextUI()
    qtbot.addWidget(window)
    monkeypatch.setattr(extract_text.QFileDialog, 'getOpenFileName', lambda *a: (str(source), ''))
    window.browseButton.click()
    assert window.inputFileEdit.text() == str(source)
    window.extractButton.click()
    assert 'Coreinator PDF text' in window.outputText.toPlainText()
    destination = tmp_path / 'result.txt'
    monkeypatch.setattr(extract_text.QFileDialog, 'getSaveFileName', lambda *a: (str(destination), ''))
    window.saveButton.click()
    assert 'Coreinator PDF text' in destination.read_text()


def test_real_ui_invalid_pages_and_empty_selection(qtbot):
    window = extract_text.ExtractTextUI()
    qtbot.addWidget(window)
    window.extract_text()
    assert not window.saveButton.isEnabled()
    window.current_file = 'unused.pdf'
    window.pagesEdit.setText('invalid')
    window.extract_text()
    assert not window.outputText.toPlainText()
