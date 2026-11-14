"""
Comprehensive Unit Tests for watermark.py
Generated on: 2025-08-24
Target: src/tools/pdf_tools/pdf_enhancements/watermark.py

This test suite provides comprehensive coverage of the watermark.py module including:
- add_watermark function with various parameters and edge cases
- WatermarkUI class initialization and methods
- Error handling and exception scenarios
- Mock data validation and integration testing
"""

import os
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, Mock, call, patch

import pytest

# Import test configuration
# watermark.py is a script-style tool: it imports ``log_config`` from its own directory
WATERMARK_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'src', 'tools', 'pdf_tools', 'pdf_enhancements')
if WATERMARK_DIR not in sys.path:
    sys.path.insert(0, WATERMARK_DIR)

# Import target module with error handling
try:
    from src.tools.pdf_tools.pdf_enhancements.watermark import (WatermarkUI,
                                                            add_watermark,
                                                            main)
    WATERMARK_MODULE_AVAILABLE = True
except ImportError as e:
    WATERMARK_MODULE_AVAILABLE = False
    print(f"Warning: Could not import watermark module: {e}")

# Import PyQt5 with fallback
try:
    from PyQt5 import QtCore, QtTest, QtWidgets
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication, QFileDialog, QMessageBox
    QT_AVAILABLE = True
except ImportError:
    QT_AVAILABLE = False



import fitz  # noqa: E402
from PyQt5 import uic as _real_uic  # noqa: E402

_REAL_LOAD_UI = _real_uic.loadUi


@pytest.fixture(autouse=True)
def no_blocking_dialogs(monkeypatch):
    """QMessageBox statics would block the run; replace them with recorders."""
    from PyQt5.QtWidgets import QMessageBox as _QMessageBox

    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(_QMessageBox, name, Mock(return_value=_QMessageBox.Ok))
    monkeypatch.setattr(_QMessageBox, "question", Mock(return_value=_QMessageBox.No))


def _load_real_ui(ui_file, widget):
    """Load the tool's real .ui file regardless of the working directory."""
    return _REAL_LOAD_UI(os.path.join(WATERMARK_DIR, os.path.basename(ui_file)), widget)


@pytest.fixture
def temp_dir(tmp_path):
    """Temporary directory for test files."""
    return str(tmp_path)


@pytest.fixture
def sample_pdf_content():
    """Sample PDF content for testing."""
    content = (
        b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R "
        b"/MediaBox [0 0 612 792] >>\nendobj\n"
        b"xref\n0 4\n0000000000 65535 f \n0000000010 00000 n \n"
        b"0000000079 00000 n \n0000000173 00000 n \ntrailer\n"
        b"<< /Size 4 /Root 1 0 R >>\nstartxref\n253\n%%EOF"
    )
    return content


@pytest.fixture
def sample_pdf_file(temp_dir, sample_pdf_content):
    """Create a sample PDF file for testing."""
    pdf_path = os.path.join(temp_dir, "sample.pdf")
    with open(pdf_path, "wb") as f:
        f.write(sample_pdf_content)
    return pdf_path


@pytest.fixture
def mock_pdf_document():
    """Mock PyMuPDF document for testing."""
    mock_doc = Mock()
    mock_doc.__len__ = Mock(return_value=3)

    # Create mock pages
    mock_pages = []
    for i in range(3):
        mock_page = Mock()
        mock_page.rect = Mock()
        mock_page.rect.width = 595
        mock_page.rect.height = 842
        mock_page.insert_text = Mock()
        mock_pages.append(mock_page)

    mock_doc.__getitem__ = Mock(side_effect=lambda x: mock_pages[x])
    mock_doc.save = Mock()
    mock_doc.close = Mock()

    return mock_doc


@pytest.fixture
def mock_fitz(mock_pdf_document):
    """Mock the fitz module."""
    with patch("fitz.open", return_value=mock_pdf_document):
        with patch("fitz.get_text_length", return_value=100):
            yield fitz


@pytest.fixture
def mock_logger():
    """Mock logger for testing."""
    logger_mock = Mock()
    logger_mock.info = Mock()
    logger_mock.debug = Mock()
    logger_mock.warning = Mock()
    logger_mock.error = Mock()
    logger_mock.critical = Mock()
    return logger_mock


@pytest.fixture
def mock_config():
    """Mock configuration dictionary."""
    return {
        "opacity": 0.5,
        "watermark_text": "Test Watermark",
        "last_directory": "",
    }


@pytest.fixture
def mock_ui_file(temp_dir):
    """Create a mock UI file for testing."""
    ui_content = """<?xml version="1.0" encoding="UTF-8"?>
<ui version="4.0">
 <class>MainWindow</class>
 <widget class="QMainWindow" name="MainWindow">
  <widget class="QWidget" name="centralwidget">
   <widget class="QPushButton" name="browseButton"/>
   <widget class="QPushButton" name="watermarkButton"/>
   <widget class="QLineEdit" name="inputFileEdit"/>
   <widget class="QLineEdit" name="watermarkEdit"/>
   <widget class="QSpinBox" name="opacitySpinBox"/>
   <widget class="QLineEdit" name="pagesEdit"/>
  </widget>
  <widget class="QMenuBar" name="menuBar">
   <widget class="QMenu" name="menuFile">
    <addaction name="actionExit"/>
   </widget>
  </widget>
  <widget class="QStatusBar" name="statusBar"/>
  <action name="actionExit"/>
 </widget>
</ui>"""

    ui_path = os.path.join(temp_dir, "watermark.ui")
    with open(ui_path, "w") as f:
        f.write(ui_content)
    return ui_path



class TestAddWatermarkFunction:
    """Test cases for the add_watermark function."""

    @pytest.mark.unit
    @pytest.mark.watermark
    def test_add_watermark_basic_functionality(self, mock_fitz, sample_pdf_file, 
                                             mock_logger):
        """Test basic watermark functionality with valid inputs."""
        if not WATERMARK_MODULE_AVAILABLE:
            pytest.skip("Watermark module not available")
            
        with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger', 
                   mock_logger):
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.fitz', 
                       mock_fitz):
                result = add_watermark(
                    input_file=sample_pdf_file,
                    watermark_text="Test Watermark",
                    pages=None,
                    opacity=0.5
                )
                
                assert result is True
                mock_logger.info.assert_called()
                mock_logger.debug.assert_called()

    @pytest.mark.unit
    @pytest.mark.watermark
    def test_add_watermark_with_specific_pages(self, mock_fitz, sample_pdf_file,
                                             mock_logger):
        """Test watermark with specific page selection."""
        if not WATERMARK_MODULE_AVAILABLE:
            pytest.skip("Watermark module not available")
            
        with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger', 
                   mock_logger):
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.fitz', 
                       mock_fitz):
                result = add_watermark(
                    input_file=sample_pdf_file,
                    watermark_text="Page Specific",
                    pages=(0, 2),  # First and third pages
                    opacity=0.3
                )
                
                assert result is True
                mock_logger.info.assert_called()

    @pytest.mark.unit
    @pytest.mark.watermark
    def test_add_watermark_file_not_found(self, mock_fitz, mock_logger):
        """Test behavior when input file doesn't exist."""
        if not WATERMARK_MODULE_AVAILABLE:
            pytest.skip("Watermark module not available")
            
        with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger', 
                   mock_logger):
            with pytest.raises(FileNotFoundError):
                add_watermark(
                    input_file="/nonexistent/file.pdf",
                    watermark_text="Test",
                    opacity=0.5
                )
                
            mock_logger.error.assert_called()

    @pytest.mark.unit
    @pytest.mark.watermark
    def test_add_watermark_invalid_pages(self, mock_fitz, sample_pdf_file,
                                       mock_logger):
        """Test watermark with page numbers out of range."""
        if not WATERMARK_MODULE_AVAILABLE:
            pytest.skip("Watermark module not available")
            
        with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger', 
                   mock_logger):
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.fitz', 
                       mock_fitz):
                result = add_watermark(
                    input_file=sample_pdf_file,
                    watermark_text="Test",
                    pages=(10, 20),  # Pages out of range
                    opacity=0.5
                )
                
                assert result is True
                mock_logger.warning.assert_called()

    @pytest.mark.unit
    @pytest.mark.watermark
    def test_add_watermark_opacity_edge_cases(self, mock_fitz, sample_pdf_file,
                                            mock_logger):
        """Test watermark with various opacity values."""
        if not WATERMARK_MODULE_AVAILABLE:
            pytest.skip("Watermark module not available")
            
        test_opacities = [0.0, 0.1, 0.5, 0.9, 1.0]
        
        for opacity in test_opacities:
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger', 
                       mock_logger):
                with patch('src.tools.pdf_tools.pdf_enhancements.watermark.fitz', 
                           mock_fitz):
                    result = add_watermark(
                        input_file=sample_pdf_file,
                        watermark_text=f"Opacity {opacity}",
                        opacity=opacity
                    )
                    
                    assert result is True

    @pytest.mark.unit
    @pytest.mark.watermark
    def test_add_watermark_empty_text(self, mock_fitz, sample_pdf_file,
                                    mock_logger):
        """Test watermark with empty text."""
        if not WATERMARK_MODULE_AVAILABLE:
            pytest.skip("Watermark module not available")
            
        with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger', 
                   mock_logger):
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.fitz', 
                       mock_fitz):
                result = add_watermark(
                    input_file=sample_pdf_file,
                    watermark_text="",
                    opacity=0.5
                )
                
                assert result is True

    @pytest.mark.unit
    @pytest.mark.watermark
    def test_add_watermark_special_characters(self, mock_fitz, sample_pdf_file,
                                            mock_logger):
        """Test watermark with special characters and unicode."""
        if not WATERMARK_MODULE_AVAILABLE:
            pytest.skip("Watermark module not available")
            
        special_texts = [
            "Test © 2024",
            "Watermark™",
            "中文水印",
            "Тест 🎉",
            "Special@#$%^&*()"
        ]
        
        for text in special_texts:
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger', 
                       mock_logger):
                with patch('src.tools.pdf_tools.pdf_enhancements.watermark.fitz', 
                           mock_fitz):
                    result = add_watermark(
                        input_file=sample_pdf_file,
                        watermark_text=text,
                        opacity=0.5
                    )
                    
                    assert result is True

    @pytest.mark.unit
    @pytest.mark.watermark
    def test_add_watermark_pdf_processing_error(self, sample_pdf_file, 
                                               mock_logger):
        """Test handling of PDF processing errors."""
        if not WATERMARK_MODULE_AVAILABLE:
            pytest.skip("Watermark module not available")
            
        mock_fitz_error = Mock()
        mock_fitz_error.open.side_effect = Exception("PDF processing error")
        
        with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger', 
                   mock_logger):
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.fitz', 
                       mock_fitz_error):
                with pytest.raises(Exception):
                    add_watermark(
                        input_file=sample_pdf_file,
                        watermark_text="Test",
                        opacity=0.5
                    )
                    
                mock_logger.error.assert_called()


class TestWatermarkUI:
    """Test cases for the WatermarkUI class."""

    @pytest.mark.gui
    @pytest.mark.watermark
    def test_watermark_ui_initialization_success(self, qapp, mock_config, 
                                                mock_ui_file, temp_dir):
        """Test successful WatermarkUI initialization."""
        if not WATERMARK_MODULE_AVAILABLE or not QT_AVAILABLE:
            pytest.skip("Watermark module or PyQt5 not available")
            
        # Change to temp directory where UI file exists
        original_cwd = os.getcwd()
        os.chdir(temp_dir)
        
        try:
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.uic.loadUi', side_effect=_load_real_ui):
                with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger') as mock_logger:
                    ui = WatermarkUI(config=mock_config)
                    
                    assert ui is not None
                    assert ui.config == mock_config
                    mock_logger.info.assert_called()
        finally:
            os.chdir(original_cwd)

    @pytest.mark.gui
    @pytest.mark.watermark
    def test_watermark_ui_initialization_failure(self, qapp, mock_config):
        """Test WatermarkUI initialization failure."""
        if not WATERMARK_MODULE_AVAILABLE or not QT_AVAILABLE:
            pytest.skip("Watermark module or PyQt5 not available")
            
        with patch('src.tools.pdf_tools.pdf_enhancements.watermark.uic.loadUi', 
                   side_effect=Exception("UI load failed")):
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger') as mock_logger:
                with pytest.raises(Exception):
                    WatermarkUI(config=mock_config)
                    
                mock_logger.error.assert_called()

    @pytest.mark.gui
    @pytest.mark.watermark
    def test_load_settings(self, qapp, mock_config, mock_ui_file, temp_dir):
        """Test loading settings from config."""
        if not WATERMARK_MODULE_AVAILABLE or not QT_AVAILABLE:
            pytest.skip("Watermark module or PyQt5 not available")
            
        original_cwd = os.getcwd()
        os.chdir(temp_dir)
        
        try:
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.uic.loadUi', side_effect=_load_real_ui):
                with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger'):
                    ui = WatermarkUI(config=mock_config)
                    
                    # Mock UI elements
                    ui.opacitySpinBox = Mock()
                    ui.watermarkTextEdit = Mock()
                    
                    ui.load_settings()
                    
                    ui.opacitySpinBox.setValue.assert_called_with(0.5)
                    ui.watermarkTextEdit.setText.assert_called_with('Test Watermark')
        finally:
            os.chdir(original_cwd)

    @pytest.mark.gui
    @pytest.mark.watermark
    def test_save_settings(self, qapp, mock_config, mock_ui_file, temp_dir):
        """Test saving settings to config."""
        if not WATERMARK_MODULE_AVAILABLE or not QT_AVAILABLE:
            pytest.skip("Watermark module or PyQt5 not available")
            
        original_cwd = os.getcwd()
        os.chdir(temp_dir)
        
        try:
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.uic.loadUi', side_effect=_load_real_ui):
                with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger'):
                    with patch('src.config.config_manager.ConfigManager') as mock_config_manager:
                        ui = WatermarkUI(config=mock_config)
                        
                        # Mock UI elements
                        ui.opacitySpinBox = Mock()
                        ui.opacitySpinBox.value.return_value = 0.7
                        ui.watermarkTextEdit = Mock()
                        ui.watermarkTextEdit.text.return_value = "New Watermark"
                        ui.last_directory = "/new/path"
                        
                        ui.save_settings()
                        
                        mock_config_manager.assert_called()
        finally:
            os.chdir(original_cwd)

    @pytest.mark.gui
    @pytest.mark.watermark
    def test_browse_file(self, qapp, mock_config, mock_ui_file, temp_dir):
        """Test file browsing functionality."""
        if not WATERMARK_MODULE_AVAILABLE or not QT_AVAILABLE:
            pytest.skip("Watermark module or PyQt5 not available")
            
        original_cwd = os.getcwd()
        os.chdir(temp_dir)
        
        try:
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.uic.loadUi', side_effect=_load_real_ui):
                with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger'):
                    with patch('src.tools.pdf_tools.pdf_enhancements.watermark.QFileDialog.getOpenFileName', 
                               return_value=("/test/file.pdf", "PDF Files (*.pdf)")):
                        ui = WatermarkUI(config=mock_config)
                        
                        # Mock UI elements
                        ui.inputFileEdit = Mock()
                        ui.last_directory = "/test"
                        
                        ui.browse_file()
                        
                        ui.inputFileEdit.setText.assert_called_with("/test/file.pdf")
        finally:
            os.chdir(original_cwd)

    @pytest.mark.gui
    @pytest.mark.watermark
    def test_browse_file_cancelled(self, qapp, mock_config, mock_ui_file, temp_dir):
        """Test file browsing when cancelled."""
        if not WATERMARK_MODULE_AVAILABLE or not QT_AVAILABLE:
            pytest.skip("Watermark module or PyQt5 not available")
            
        original_cwd = os.getcwd()
        os.chdir(temp_dir)
        
        try:
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.uic.loadUi', side_effect=_load_real_ui):
                with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger'):
                    with patch('src.tools.pdf_tools.pdf_enhancements.watermark.QFileDialog.getOpenFileName', 
                               return_value=("", "")):
                        ui = WatermarkUI(config=mock_config)
                        
                        # Mock UI elements
                        ui.inputFileEdit = Mock()
                        
                        ui.browse_file()
                        
                        ui.inputFileEdit.setText.assert_not_called()
        finally:
            os.chdir(original_cwd)

    @pytest.mark.gui
    @pytest.mark.watermark
    def test_apply_watermark_success(self, qapp, mock_config, mock_ui_file, 
                                   temp_dir, sample_pdf_file):
        """Test successful watermark application."""
        if not WATERMARK_MODULE_AVAILABLE or not QT_AVAILABLE:
            pytest.skip("Watermark module or PyQt5 not available")
            
        original_cwd = os.getcwd()
        os.chdir(temp_dir)
        
        try:
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.uic.loadUi', side_effect=_load_real_ui):
                with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger'):
                    with patch('src.tools.pdf_tools.pdf_enhancements.watermark.add_watermark', 
                               return_value=True) as mock_add:
                        with patch('src.tools.pdf_tools.pdf_enhancements.watermark.QMessageBox'):
                            ui = WatermarkUI(config=mock_config)
                            
                            # Mock UI elements
                            ui.inputFileEdit = Mock()
                            ui.inputFileEdit.text.return_value = sample_pdf_file
                            ui.watermarkTextEdit = Mock()
                            ui.watermarkTextEdit.text.return_value = "Test Watermark"
                            ui.opacitySpinBox = Mock()
                            ui.opacitySpinBox.value.return_value = 0.5
                            ui.pagesEdit = Mock()
                            ui.pagesEdit.text.return_value = ""
                            ui.progressBar = Mock()
                            ui.statusBar = Mock()
                            ui.statusBar.return_value.showMessage = Mock()
                            
                            ui.apply_watermark()
                            
                            mock_add.assert_called_once()
        finally:
            os.chdir(original_cwd)

    @pytest.mark.gui
    @pytest.mark.watermark
    def test_apply_watermark_no_file(self, qapp, mock_config, mock_ui_file, temp_dir):
        """Test watermark application with no file selected."""
        if not WATERMARK_MODULE_AVAILABLE or not QT_AVAILABLE:
            pytest.skip("Watermark module or PyQt5 not available")
            
        original_cwd = os.getcwd()
        os.chdir(temp_dir)
        
        try:
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.uic.loadUi', side_effect=_load_real_ui):
                with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger'):
                    with patch('src.tools.pdf_tools.pdf_enhancements.watermark.QMessageBox') as mock_msgbox:
                        ui = WatermarkUI(config=mock_config)
                        
                        # Mock UI elements
                        ui.inputFileEdit = Mock()
                        ui.inputFileEdit.text.return_value = ""
                        ui.watermarkTextEdit = Mock()
                        ui.watermarkTextEdit.text.return_value = "Test"
                        ui.progressBar = Mock()
                        
                        ui.apply_watermark()
                        
                        mock_msgbox.warning.assert_called()
        finally:
            os.chdir(original_cwd)

    @pytest.mark.gui
    @pytest.mark.watermark
    def test_apply_watermark_no_text(self, qapp, mock_config, mock_ui_file, 
                                   temp_dir, sample_pdf_file):
        """Test watermark application with no watermark text."""
        if not WATERMARK_MODULE_AVAILABLE or not QT_AVAILABLE:
            pytest.skip("Watermark module or PyQt5 not available")
            
        original_cwd = os.getcwd()
        os.chdir(temp_dir)
        
        try:
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.uic.loadUi', side_effect=_load_real_ui):
                with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger'):
                    with patch('src.tools.pdf_tools.pdf_enhancements.watermark.QMessageBox') as mock_msgbox:
                        ui = WatermarkUI(config=mock_config)
                        
                        # Mock UI elements
                        ui.inputFileEdit = Mock()
                        ui.inputFileEdit.text.return_value = sample_pdf_file
                        ui.watermarkTextEdit = Mock()
                        ui.watermarkTextEdit.text.return_value = ""
                        ui.progressBar = Mock()
                        
                        ui.apply_watermark()
                        
                        mock_msgbox.warning.assert_called()
        finally:
            os.chdir(original_cwd)

    @pytest.mark.gui
    @pytest.mark.watermark
    def test_apply_watermark_with_pages(self, qapp, mock_config, mock_ui_file, 
                                      temp_dir, sample_pdf_file):
        """Test watermark application with specific pages."""
        if not WATERMARK_MODULE_AVAILABLE or not QT_AVAILABLE:
            pytest.skip("Watermark module or PyQt5 not available")
            
        original_cwd = os.getcwd()
        os.chdir(temp_dir)
        
        try:
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.uic.loadUi', side_effect=_load_real_ui):
                with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger'):
                    with patch('src.tools.pdf_tools.pdf_enhancements.watermark.add_watermark', 
                               return_value=True) as mock_add:
                        with patch('src.tools.pdf_tools.pdf_enhancements.watermark.QMessageBox'):
                            ui = WatermarkUI(config=mock_config)
                            
                            # Mock UI elements
                            ui.inputFileEdit = Mock()
                            ui.inputFileEdit.text.return_value = sample_pdf_file
                            ui.watermarkTextEdit = Mock()
                            ui.watermarkTextEdit.text.return_value = "Test"
                            ui.opacitySpinBox = Mock()
                            ui.opacitySpinBox.value.return_value = 0.5
                            ui.pagesEdit = Mock()
                            ui.pagesEdit.text.return_value = "1,3,5"
                            ui.progressBar = Mock()
                            ui.statusBar = Mock()
                            ui.statusBar.return_value.showMessage = Mock()
                            
                            ui.apply_watermark()
                            
                            mock_add.assert_called_once()
                            args, kwargs = mock_add.call_args
                            assert kwargs['pages'] == (0, 2, 4)  # 1-indexed to 0-indexed
        finally:
            os.chdir(original_cwd)

    @pytest.mark.gui
    @pytest.mark.watermark
    def test_apply_watermark_invalid_pages(self, qapp, mock_config, mock_ui_file, 
                                         temp_dir, sample_pdf_file):
        """Test watermark application with invalid page format."""
        if not WATERMARK_MODULE_AVAILABLE or not QT_AVAILABLE:
            pytest.skip("Watermark module or PyQt5 not available")
            
        original_cwd = os.getcwd()
        os.chdir(temp_dir)
        
        try:
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.uic.loadUi', side_effect=_load_real_ui):
                with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger'):
                    with patch('src.tools.pdf_tools.pdf_enhancements.watermark.QMessageBox') as mock_msgbox:
                        ui = WatermarkUI(config=mock_config)
                        
                        # Mock UI elements
                        ui.inputFileEdit = Mock()
                        ui.inputFileEdit.text.return_value = sample_pdf_file
                        ui.watermarkTextEdit = Mock()
                        ui.watermarkTextEdit.text.return_value = "Test"
                        ui.pagesEdit = Mock()
                        ui.pagesEdit.text.return_value = "invalid,pages"
                        ui.progressBar = Mock()
                        
                        ui.apply_watermark()
                        
                        mock_msgbox.warning.assert_called()
        finally:
            os.chdir(original_cwd)


class TestMainFunction:
    """Test cases for the main function."""

    @pytest.mark.integration
    @pytest.mark.watermark
    def test_main_function(self, qapp):
        """Test main function execution."""
        if not WATERMARK_MODULE_AVAILABLE or not QT_AVAILABLE:
            pytest.skip("Watermark module or PyQt5 not available")
            
        with patch('src.tools.pdf_tools.pdf_enhancements.watermark.QtWidgets.QApplication') as mock_app:
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.WatermarkUI') as mock_ui:
                with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger'):
                    with patch('sys.exit') as mock_exit:
                        mock_app_instance = Mock()
                        mock_app.return_value = mock_app_instance
                        mock_app_instance.exec_.return_value = 0
                        
                        main()
                        
                        mock_app.assert_called_once()
                        mock_ui.assert_called_once()
                        mock_exit.assert_called_once_with(0)


class TestErrorHandlingAndEdgeCases:
    """Test cases for error handling and edge cases."""

    @pytest.mark.unit
    @pytest.mark.watermark
    def test_watermark_with_large_text(self, mock_fitz, sample_pdf_file, mock_logger):
        """Test watermark with very large text."""
        if not WATERMARK_MODULE_AVAILABLE:
            pytest.skip("Watermark module not available")
            
        large_text = "A" * 1000  # Very long watermark text
        
        with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger', mock_logger):
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.fitz', mock_fitz):
                result = add_watermark(
                    input_file=sample_pdf_file,
                    watermark_text=large_text,
                    opacity=0.5
                )
                
                assert result is True

    @pytest.mark.unit
    @pytest.mark.watermark
    def test_watermark_extreme_opacity_values(self, mock_fitz, sample_pdf_file, mock_logger):
        """Test watermark with extreme opacity values."""
        if not WATERMARK_MODULE_AVAILABLE:
            pytest.skip("Watermark module not available")
            
        extreme_values = [-1.0, 2.0, 100.0, -0.5]
        
        for opacity in extreme_values:
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger', mock_logger):
                with patch('src.tools.pdf_tools.pdf_enhancements.watermark.fitz', mock_fitz):
                    result = add_watermark(
                        input_file=sample_pdf_file,
                        watermark_text="Test",
                        opacity=opacity
                    )
                    
                    assert result is True

    @pytest.mark.unit
    @pytest.mark.watermark
    def test_watermark_with_none_parameters(self, mock_fitz, sample_pdf_file, mock_logger):
        """Test watermark function with None parameters."""
        if not WATERMARK_MODULE_AVAILABLE:
            pytest.skip("Watermark module not available")
            
        with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger', mock_logger):
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.fitz', mock_fitz):
                # Test with None watermark text
                with pytest.raises(Exception):
                    add_watermark(
                        input_file=sample_pdf_file,
                        watermark_text=None,
                        opacity=0.5
                    )


@pytest.mark.slow
class TestPerformanceAndStress:
    """Performance and stress testing."""

    @pytest.mark.unit
    @pytest.mark.watermark
    def test_watermark_performance_multiple_pages(self, mock_fitz, sample_pdf_file, mock_logger):
        """Test watermark performance with many pages."""
        if not WATERMARK_MODULE_AVAILABLE:
            pytest.skip("Watermark module not available")
            
        # Mock a large PDF document
        large_mock_doc = Mock()
        large_mock_doc.__len__ = Mock(return_value=100)  # 100 pages
        
        large_mock_pages = []
        for i in range(100):
            mock_page = Mock()
            mock_page.rect = Mock()
            mock_page.rect.width = 595
            mock_page.rect.height = 842
            mock_page.insert_text = Mock()
            large_mock_pages.append(mock_page)
        
        large_mock_doc.__getitem__ = Mock(side_effect=lambda x: large_mock_pages[x])
        large_mock_doc.save = Mock()
        large_mock_doc.close = Mock()
        
        with patch('src.tools.pdf_tools.pdf_enhancements.watermark.logger', mock_logger):
            with patch('src.tools.pdf_tools.pdf_enhancements.watermark.fitz.open', 
                       return_value=large_mock_doc):
                start_time = time.time()
                
                result = add_watermark(
                    input_file=sample_pdf_file,
                    watermark_text="Performance Test",
                    opacity=0.5
                )
                
                end_time = time.time()
                execution_time = end_time - start_time
                
                assert result is True
                assert execution_time < 5.0  # Should complete within 5 seconds





if __name__ == "__main__":
    # Generate execution summary
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"Test execution started at: {timestamp}")
    print(f"Target module: watermark.py")
    print(f"Test file: test_watermark_2025-08-24.py")
    
    # Run tests with pytest
    pytest.main([__file__, "-v", "--tb=short"])
