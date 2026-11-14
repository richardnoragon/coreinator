"""
Metadata Utilities

This package contains utilities for metadata operations including:
- Image metadata editing and analysis
- Office document metadata handling
- File timestamp modification tools
- Metadata extraction and manipulation tools
"""

# Import warnings for optional imports
import logging
import warnings
from types import ModuleType

logger = logging.getLogger(__name__)

__all__: list[str] = []


def _extend_all(module: ModuleType) -> None:
    """Extend __all__ with exports from a module when available."""
    exported = getattr(module, "__all__", None)
    if not exported:
        return

    for name in exported:
        if name not in __all__:
            __all__.append(name)


# Core metadata utilities
try:
    from . import image_metadata as _image_metadata
    from .image_metadata import *

    _extend_all(_image_metadata)
except Exception as e:  # optional sub-package: any import-time failure is tolerated
    logger.debug("Could not import image_metadata", exc_info=True)
    warnings.warn(f"Could not import image_metadata: {e}")

try:
    from . import office_metadata as _office_metadata
    from .office_metadata import *

    _extend_all(_office_metadata)
except Exception as e:  # optional sub-package: any import-time failure is tolerated
    logger.debug("Could not import office_metadata", exc_info=True)
    warnings.warn(f"Could not import office_metadata: {e}")

try:
    from . import file_touch as _file_touch
    from .file_touch import *

    _extend_all(_file_touch)
except Exception as e:  # optional sub-package: any import-time failure is tolerated
    logger.debug("Could not import file_touch", exc_info=True)
    warnings.warn(f"Could not import file_touch: {e}")
