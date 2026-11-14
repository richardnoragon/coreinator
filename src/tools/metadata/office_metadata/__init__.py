"""Office metadata package exports for coreinator.

The original file was accidentally saved in UTF-16, which introduced NUL bytes
and prevented Python from importing the package. Rewriting it in UTF-8 fixes
the import error raised by the tool launcher.
"""

from .office_meta_data_editor import (
    OfficeMetaDataEditorGUI,
    OfficeMetadataWorker,
)
from .office_metadata_gui import OfficeMetadataGUI, OfficeMetadataLogic

__all__ = [
    "OfficeMetaDataEditorGUI",
    "OfficeMetadataGUI",
    "OfficeMetadataLogic",
    "OfficeMetadataWorker",
]
