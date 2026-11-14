"""
Simplified OCR Unit Tests with Comprehensive Mocking
test_ocr_simplified_2025-08-24.py
Target: src/tools/pdf_tools/pdf_enhancements/ocr.py
Created: 2025-08-24
Framework: pytest with comprehensive mocking for external dependencies
"""

import os
import shutil
import sys
import tempfile
from datetime import datetime
from unittest.mock import MagicMock, Mock, patch

import numpy as np
import pytest

# The PDF tools are script-style modules: they import ``log_config`` from their
# own directory.
OCR_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "src", "tools", "pdf_tools", "pdf_enhancements")
if OCR_DIR not in sys.path:
    sys.path.insert(0, OCR_DIR)

from src.tools.pdf_tools.pdf_enhancements import ocr


@pytest.fixture(autouse=True)
def fake_ocr_engines(monkeypatch):
    """OpenCV and Tesseract are optional engines: replace them with mocks."""

    cv2 = MagicMock(name="cv2")
    tesseract = MagicMock(name="pytesseract")
    monkeypatch.setitem(sys.modules, "cv2", cv2)
    monkeypatch.setitem(sys.modules, "pytesseract", tesseract)
    monkeypatch.setattr(ocr, "cv2", cv2)
    monkeypatch.setattr(ocr, "pytesseract", tesseract)
    return cv2, tesseract


class TestOcrFunctions:
    """Test suite for OCR module functions with comprehensive mocking"""
    
    def setup_method(self):
        """Set up test fixtures"""
        rng = np.random.default_rng(1234)
        self.sample_image = rng.integers(0, 255, (100, 100, 3), dtype=np.uint8)
        self.sample_grayscale = rng.integers(0, 255, (100, 100), dtype=np.uint8)
        
    def test_pix2np_valid_input(self):
        """Test pix2np function with valid input"""
        # Create mock pixmap
        mock_pix = Mock()
        mock_pix.samples = b'\x00\x01\x02' * 300  # 100 pixels of RGB data
        mock_pix.h = 10
        mock_pix.w = 10
        mock_pix.n = 3
        
        with patch('numpy.frombuffer') as mock_frombuffer, \
             patch('numpy.ascontiguousarray') as mock_ascontiguous:
            
            mock_frombuffer.return_value = np.zeros((10, 10, 3), dtype=np.uint8)
            mock_ascontiguous.return_value = np.zeros((10, 10, 3), dtype=np.uint8)
            
            result = ocr.pix2np(mock_pix)
            
            assert result is not None
            mock_frombuffer.assert_called_once()
    
    def test_pix2np_grayscale_conversion(self):
        """Test pix2np function with grayscale conversion"""
        mock_pix = Mock()
        mock_pix.samples = b'\x80' * 100  # Grayscale data
        mock_pix.h = 10
        mock_pix.w = 10
        mock_pix.n = 1
        
        with patch('numpy.frombuffer') as mock_frombuffer, \
             patch('cv2.cvtColor') as mock_cvt, \
             patch('numpy.ascontiguousarray') as mock_ascontiguous:
            
            mock_frombuffer.return_value = np.zeros((10, 10, 1), dtype=np.uint8)
            mock_cvt.return_value = np.zeros((10, 10, 3), dtype=np.uint8)
            mock_ascontiguous.return_value = np.zeros((10, 10, 3), dtype=np.uint8)
            
            result = ocr.pix2np(mock_pix)
            
            assert result is not None
            mock_cvt.assert_called_once()
    
    def test_pix2np_exception_handling(self):
        """Test pix2np exception handling"""
        mock_pix = Mock()
        mock_pix.samples = Mock(side_effect=Exception("Test exception"))
        
        result = ocr.pix2np(mock_pix)
        assert result is None
    
    def test_image_preprocessing_functions(self):
        """Test all image preprocessing functions"""
        test_img = self.sample_image
        
        with patch('cv2.cvtColor') as mock_cvt, \
             patch('cv2.medianBlur') as mock_blur, \
             patch('cv2.threshold') as mock_thresh, \
             patch('cv2.dilate') as mock_dilate, \
             patch('cv2.erode') as mock_erode, \
             patch('cv2.morphologyEx') as mock_morph, \
             patch('cv2.Canny') as mock_canny:
            
            # Set up return values
            mock_cvt.return_value = self.sample_grayscale
            mock_blur.return_value = self.sample_grayscale
            mock_thresh.return_value = (127, self.sample_grayscale)
            mock_dilate.return_value = self.sample_grayscale
            mock_erode.return_value = self.sample_grayscale
            mock_morph.return_value = self.sample_grayscale
            mock_canny.return_value = self.sample_grayscale
            
            # Test each function
            assert ocr.grayscale(test_img) is not None
            assert ocr.remove_noise(self.sample_grayscale) is not None
            assert ocr.threshold(self.sample_grayscale) is not None
            assert ocr.dilate(self.sample_grayscale) is not None
            assert ocr.erode(self.sample_grayscale) is not None
            assert ocr.opening(self.sample_grayscale) is not None
            assert ocr.canny(self.sample_grayscale) is not None
    
    def test_deskew_function(self):
        """Test deskew function"""
        test_img = self.sample_grayscale
        
        with patch('cv2.minAreaRect') as mock_rect, \
             patch('cv2.getRotationMatrix2D') as mock_rotation, \
             patch('cv2.warpAffine') as mock_warp:
            
            mock_rect.return_value = ((50, 50), (40, 20), -15)
            mock_rotation.return_value = np.eye(2, 3)
            mock_warp.return_value = test_img
            
            result = ocr.deskew(test_img)
            
            assert result is not None
            mock_rect.assert_called_once()
            mock_rotation.assert_called_once()
            mock_warp.assert_called_once()
    
    def test_convert_img2bin(self):
        """Test binary image conversion"""
        test_img = self.sample_image
        
        with patch.object(ocr, 'grayscale') as mock_gray, \
             patch('cv2.bitwise_not') as mock_not, \
             patch.object(ocr, 'threshold') as mock_thresh:
            
            mock_gray.return_value = self.sample_grayscale
            mock_not.return_value = self.sample_grayscale
            mock_thresh.return_value = self.sample_grayscale
            
            result = ocr.convert_img2bin(test_img)
            
            assert result is not None
            mock_gray.assert_called_once()
            mock_not.assert_called_once()
            mock_thresh.assert_called_once()
    
    def test_display_img(self):
        """Test image display function"""
        test_img = self.sample_image
        
        with patch('cv2.namedWindow') as mock_window, \
             patch('cv2.setWindowTitle') as mock_title, \
             patch('cv2.resizeWindow') as mock_resize, \
             patch('cv2.imshow') as mock_show, \
             patch('cv2.waitKey') as mock_wait, \
             patch('cv2.destroyAllWindows') as mock_destroy:
            
            mock_wait.return_value = ord('q')
            
            ocr.display_img("Test", test_img)
            
            mock_window.assert_called_once()
            mock_title.assert_called_once()
            mock_resize.assert_called_once()
            mock_show.assert_called_once()
            mock_wait.assert_called_once()
            mock_destroy.assert_called_once()
    
    def test_display_img_exception(self):
        """Test display_img exception handling"""
        test_img = self.sample_image
        
        with patch('cv2.namedWindow', side_effect=Exception("Test exception")):
            # Should handle exception gracefully
            ocr.display_img("Test", test_img)
    
    def test_generate_ss_text(self):
        """Test text generation from OCR details"""
        ss_details = {
            'text': ['Hello', '', 'World', 'Test', '', 'OCR', '']
        }
        
        result = ocr.generate_ss_text(ss_details)
        
        assert isinstance(result, list)
        expected = [['Hello'], ['World', 'Test'], ['OCR']]
        assert result == expected
    
    def test_generate_ss_text_empty(self):
        """Test text generation with empty input"""
        ss_details = {'text': ['', '', '']}
        result = ocr.generate_ss_text(ss_details)
        assert result == []
    
    def test_search_for_text(self):
        """Test text search functionality"""
        ss_details = {
            'text': ['Hello', 'World', 'Test', 'OCR']
        }
        
        # Test case-insensitive search
        results = list(ocr.search_for_text(ss_details, 'hello'))
        assert len(results) == 1
        assert results[0] == 'Hello'
        
        # Test no matches
        results = list(ocr.search_for_text(ss_details, 'NotFound'))
        assert len(results) == 0
    
    def test_calculate_ss_confidence_exception(self):
        """Test confidence calculation exception handling"""
        # Invalid data that will cause exception
        ss_details = {
            'page_num': [1, 1],
            'conf': ['invalid', 'data']
        }
        
        result = ocr.calculate_ss_confidence(ss_details)
        assert result == 0
    
    def test_save_page_content(self, monkeypatch):
        """Lines are joined and appended as page/line rows (pandas 2 API)."""
        fake_pd = MagicMock(name="pandas")
        monkeypatch.setattr(ocr, "pd", fake_pd)
        existing = object()
        page_data = [['Hello', 'World'], ['Test', 'OCR']]

        result = ocr.save_page_content(existing, 1, page_data)

        fake_pd.DataFrame.assert_called_once_with([
            {"page": 1, "line_id": 1, "line": "Hello World"},
            {"page": 1, "line_id": 2, "line": "Test OCR"},
        ])
        fake_pd.concat.assert_called_once_with([existing, fake_pd.DataFrame.return_value], ignore_index=True)
        assert result is fake_pd.concat.return_value

    def test_save_page_content_empty(self, monkeypatch):
        """No page data leaves the content untouched."""
        fake_pd = MagicMock(name="pandas")
        monkeypatch.setattr(ocr, "pd", fake_pd)
        existing = object()
        assert ocr.save_page_content(existing, 1, None) is existing
        assert ocr.save_page_content(existing, 1, []) is existing
        fake_pd.concat.assert_not_called()

    def test_save_file_content(self, tmp_path):
        """The CSV is written next to the source file."""
        pdf_content = Mock()
        source = tmp_path / "doc.pdf"

        result = ocr.save_file_content(pdf_content, str(source))

        expected_path = str(tmp_path / "doc.csv")
        assert result == expected_path
        pdf_content.to_csv.assert_called_once_with(expected_path, sep=",", index=False)

    def test_image_to_byte_array(self):
        """Test image to byte array conversion"""
        from PIL import Image

        # Create test image
        img_array = np.random.default_rng(7).integers(0, 255, (50, 50, 3), dtype=np.uint8)
        test_image = Image.fromarray(img_array)
        test_image.format = 'JPEG'
        
        result = ocr.image_to_byte_array(test_image)
        
        assert result is not None
        assert isinstance(result, bytes)
        assert len(result) > 0
    
    def test_image_to_byte_array_no_format(self):
        """Test image to byte array with no format"""
        from PIL import Image
        
        img_array = np.random.default_rng(7).integers(0, 255, (50, 50, 3), dtype=np.uint8)
        test_image = Image.fromarray(img_array)
        test_image.format = None
        
        result = ocr.image_to_byte_array(test_image)
        
        assert result is not None
        assert isinstance(result, bytes)
    
    def test_image_to_byte_array_exception(self):
        """Test image to byte array exception handling"""
        mock_image = Mock()
        mock_image.save.side_effect = Exception("Test error")
        
        result = ocr.image_to_byte_array(mock_image)
        assert result is None
    
    def test_path_validation(self):
        """Test path validation functions"""
        # Test with temporary file
        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            temp_path = temp_file.name
        
        try:
            result = ocr.is_valid_path(temp_path)
            assert result == temp_path
        finally:
            os.unlink(temp_path)
        
        # Test with temporary directory
        temp_dir = tempfile.mkdtemp()
        try:
            result = ocr.is_valid_path(temp_dir)
            assert result == temp_dir
        finally:
            os.rmdir(temp_dir)
        
        # Test with invalid path
        with pytest.raises(ValueError):
            ocr.is_valid_path("nonexistent_path")
        
        # Test with empty/None path
        with pytest.raises(ValueError):
            ocr.is_valid_path("")
        
        with pytest.raises(ValueError):
            ocr.is_valid_path(None)
    
    @patch('pytesseract.image_to_data')
    def test_ocr_img_basic(self, mock_tesseract):
        """Test basic OCR image processing"""
        mock_details = {
            'text': ['Hello', 'World'],
            'conf': [95.5, 87.2],
            'left': [10, 50],
            'top': [10, 10],
            'width': [30, 35],
            'height': [20, 20]
        }
        mock_tesseract.return_value = mock_details
        
        with patch.object(ocr, 'convert_img2bin') as mock_convert, \
             patch.object(ocr, 'calculate_ss_confidence') as mock_conf, \
             patch.object(ocr, 'generate_ss_text') as mock_gen, \
             patch('cv2.imwrite') as mock_imwrite:
            
            mock_convert.return_value = self.sample_image
            mock_conf.return_value = 91.35
            mock_gen.return_value = [['Hello', 'World']]
            
            result = ocr.ocr_img(
                img=self.sample_image,
                input_file=None,
                search_str=None,
                highlight_readable_text=False,
                action='Highlight',
                show_comparison=False,
                generate_output=True
            )
            
            highlighted_img, readable_items, matches, confidence, output_data = result
            
            assert highlighted_img is not None
            assert readable_items == 2  # Two words with conf > 30
            assert matches == 0  # No search string
            assert confidence == 91.35
            assert output_data == [['Hello', 'World']]
    
    @patch('pytesseract.image_to_data')
    def test_ocr_img_with_search(self, mock_tesseract):
        """Test OCR with search functionality"""
        mock_details = {
            'text': ['Hello', 'World', 'Test'],
            'conf': [95.5, 87.2, 92.1],
            'left': [10, 50, 90],
            'top': [10, 10, 10],
            'width': [30, 35, 25],
            'height': [20, 20, 20]
        }
        mock_tesseract.return_value = mock_details
        
        with patch.object(ocr, 'convert_img2bin') as mock_convert, \
             patch.object(ocr, 'calculate_ss_confidence') as mock_conf, \
             patch('cv2.rectangle') as mock_rect, \
             patch('cv2.imwrite') as mock_imwrite, \
             patch('re.findall') as mock_findall:
            
            mock_convert.return_value = self.sample_image
            mock_conf.return_value = 91.6
            mock_rect.return_value = self.sample_image
            mock_findall.side_effect = [['Hello'], [], []]  # Only first matches
            
            result = ocr.ocr_img(
                img=self.sample_image,
                input_file=None,
                search_str="Hello",
                highlight_readable_text=False,
                action='Highlight',
                show_comparison=False,
                generate_output=False
            )
            
            highlighted_img, readable_items, matches, confidence, output_data = result
            
            assert highlighted_img is not None
            assert readable_items == 3
            assert matches == 1  # One match found
            assert confidence == 91.6
            assert output_data is None  # generate_output=False
    
    def test_ocr_img_exception_handling(self):
        """Test OCR image exception handling"""
        with patch.object(ocr, 'convert_img2bin', side_effect=ValueError("Test error")):
            result = ocr.ocr_img(
                img=self.sample_image,
                input_file=None,
                search_str=None,
                highlight_readable_text=False,
                action='Highlight',
                show_comparison=False,
                generate_output=False
            )
            
            highlighted_img, readable_items, matches, confidence, output_data = result
            
            assert highlighted_img is None
            assert readable_items == 0
            assert matches == 0
            assert confidence == 0
            assert output_data is None
