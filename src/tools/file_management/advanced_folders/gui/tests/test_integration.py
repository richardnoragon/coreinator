"""
Integration Tests for Advanced Folders GUI Components

Tests the interaction between different GUI components and integration
with backend systems. Focuses on data flow, signal communication,
and end-to-end workflows.

Author: RFU Development Team
Version: 1.0.0
"""

import shutil
import sys
import tempfile
from pathlib import Path

import pytest

# Ensure PyQt5 is available for testing
try:
    from PyQt5.QtCore import Qt, QTimer
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QWidget
    PYQT5_AVAILABLE = True
except ImportError:
    PYQT5_AVAILABLE = False
    pytest.skip("PyQt5 not available", allow_module_level=True)

# Import the modules under test
if PYQT5_AVAILABLE:
    try:


        from src.tools.file_management.advanced_folders.gui.constants import Colors, Fonts, Icons, Layout, Styles
        from src.tools.file_management.advanced_folders.gui.directory_browser import DirectoryBrowserWidget
        MODULES_AVAILABLE = True
    except ImportError as e:
        MODULES_AVAILABLE = False
        pytest.skip(f"GUI modules not available: {e}", allow_module_level=True)


@pytest.fixture
def qapp():
    """Create QApplication instance for testing."""
    if not QApplication.instance():
        app = QApplication(sys.argv)
        yield app
        app.quit()
    else:
        yield QApplication.instance()


@pytest.fixture
def temp_test_env():
    """Create a temporary test environment with directories and files."""
    temp_base = Path(tempfile.mkdtemp(prefix="gui_integration_test_"))
    
    # Create test directory structure
    test_dirs = {
        'documents': temp_base / "Documents",
        'projects': temp_base / "Projects",
        'images': temp_base / "Images",
        'empty': temp_base / "Empty"
    }
    
    for name, path in test_dirs.items():
        path.mkdir(parents=True, exist_ok=True)
        
        if name != 'empty':
            # Add some test files
            (path / f"test_file_{name}.txt").write_text(f"Test content for {name}")
            
            # Add subdirectory
            subdir = path / f"sub_{name}"
            subdir.mkdir(exist_ok=True)
            (subdir / "sub_file.txt").write_text("Subdirectory content")
    
    yield {
        'base_path': temp_base,
        'directories': test_dirs
    }
    
    # Cleanup
    try:
        shutil.rmtree(temp_base)
    except Exception:
        pass


    


    


    


    


    


    


    


    


    


    


    


if __name__ == "__main__":
    # Run integration tests
    pytest.main([
        __file__,
        "-v",
        "-m", "integration",
        "--tb=short"
    ])