"""
coreinator - Analysis Tools

This package contains file analysis utilities including:
- Size Analyzer: Disk space usage analysis
- Duplicate Finder: Find and manage duplicate files
- Checksum Calculator: File integrity verification
"""

import sys
from pathlib import Path
from typing import Any

# Add current directory to path for relative imports
current_dir = Path(__file__).parent
if str(current_dir) not in sys.path:
    sys.path.insert(0, str(current_dir))

# Import main GUI classes with error handling
try:
    from .size_analyzer import SizeAnalyzerGUI as _SizeAnalyzerGUI

    SizeAnalyzerGUI: type[Any] | None = _SizeAnalyzerGUI
except ImportError as e:
    print(f"Warning: Could not import SizeAnalyzerGUI: {e}")
    SizeAnalyzerGUI = None

DuplicateFinderApp: type[Any] | None = None
try:
    from .duplicate_finder.find_duplicate_files import (
        DuplicateFinderApp as _DuplicateFinderApp,
    )

    DuplicateFinderApp = _DuplicateFinderApp
except ImportError as e:
    print(f"Warning: Could not import DuplicateFinderApp: {e}")

ChecksumGUI: type[Any] | None = None
try:
    from .checksum.check_sum import ChecksumGUI as _ChecksumGUI

    ChecksumGUI = _ChecksumGUI
except ImportError as e:
    print(f"Warning: Could not import ChecksumGUI: {e}")

# Import core logic classes with error handling
SizeAnalyzer: type[Any] | None = None
SizeAnalyzerWorker: type[Any] | None = None
try:
    from .size_analyzer.size_analyzer_logic import (
        SizeAnalyzer as _SizeAnalyzer,
    )
    from .size_analyzer.size_analyzer_logic import (
        SizeAnalyzerWorker as _SizeAnalyzerWorker,
    )

    SizeAnalyzer = _SizeAnalyzer
    SizeAnalyzerWorker = _SizeAnalyzerWorker
except ImportError as e:
    print(f"Warning: Could not import core logic classes: {e}")

# Import configuration classes with error handling
SizeAnalyzerConfig: type[Any] | None = None
try:
    from .size_analyzer.size_analyzer_config import (
        SizeAnalyzerConfig as _SizeAnalyzerConfig,
    )

    SizeAnalyzerConfig = _SizeAnalyzerConfig
except ImportError as e:
    print(f"Warning: Could not import configuration classes: {e}")

# Export all available classes
__all__ = [
    "ChecksumGUI",
    "DuplicateFinderApp",
    "SizeAnalyzer",
    "SizeAnalyzerConfig",
    "SizeAnalyzerGUI",
    "SizeAnalyzerWorker",
]

# Provide module information for debugging


def get_available_classes():
    """Return a dictionary of available classes and their status."""
    return {
        "SizeAnalyzerGUI": SizeAnalyzerGUI is not None,
        "DuplicateFinderApp": DuplicateFinderApp is not None,
        "ChecksumGUI": ChecksumGUI is not None,
        "SizeAnalyzer": SizeAnalyzer is not None,
        "SizeAnalyzerWorker": SizeAnalyzerWorker is not None,
        "SizeAnalyzerConfig": SizeAnalyzerConfig is not None,
    }


def validate_imports():
    """Validate that all expected imports are available."""
    available = get_available_classes()
    missing = [name for name, status in available.items() if not status]

    if missing:
        print(f"Missing imports in analysis package: {missing}")
        return False
    return True
