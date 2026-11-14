"""
Image Metadata Core Logic Module

This module contains the core business logic for image metadata operations,
separated from GUI components for better maintainability and testability.
Enhanced with comprehensive hub integration capabilities.
"""

import logging
import os
from collections.abc import Callable
from typing import Any, ClassVar

from PyQt5.QtCore import QObject, QThread, pyqtSignal

from src.core.clock import local_now

try:
    from PIL import Image
    from PIL.ExifTags import TAGS as PIL_TAGS

    PIL_AVAILABLE = True
    PIL_IMPORT_ERROR = None
except ImportError as pil_error:
    Image = None  # type: ignore[assignment]
    PIL_TAGS = {}
    PIL_AVAILABLE = False
    PIL_IMPORT_ERROR = pil_error

PIL_DEPENDENCY_MESSAGE = (
    "Pillow (PIL) is required for the Image Metadata Editor. "
    "Install it with 'pip install Pillow' in the coreinator virtual environment."
)

try:
    import piexif
    import piexif.helper

    PIEXIF_AVAILABLE = True
except ImportError:
    print(
        "Warning: piexif module not found. "
        "Advanced EXIF functionality will be limited."
    )
    print("Install piexif using: pip install piexif")
    PIEXIF_AVAILABLE = False

    # Create mock piexif module for fallback
    class MockPiexif:
        TAGS: ClassVar[dict[str, dict[int, Any]]] = {}

        class ExifIFD:
            user_comment = 37510
            # Provide camelCase alias for compatibility with real piexif
            UserComment = user_comment

        @staticmethod
        def load(file_path):
            return {}

        @staticmethod
        def dump(exif_dict):
            return b""

        @staticmethod
        def insert(exif_bytes, file_path):
            # Fallback stub keeps interface parity with piexif
            pass

        class helper:
            class UserComment:
                @staticmethod
                def dump(text):
                    return text.encode("utf-8")

    piexif = MockPiexif()

logger = logging.getLogger(__name__)

# Combine piexif's tags with PIL's for better name resolution
ALL_KNOWN_TAGS: dict[str, dict[int, str]]
if PIEXIF_AVAILABLE:
    ALL_KNOWN_TAGS = {
        ifd: {
            code: piexif.TAGS[ifd][code].get("name", f"UnknownTag_{code}")
            for code in piexif.TAGS[ifd]
        }
        for ifd in piexif.TAGS
    }
else:
    ALL_KNOWN_TAGS = {}

# Add PIL tags if missing (might be duplicates, piexif takes precedence)
for code, name in PIL_TAGS.items():
    found = False
    for ifd_tags in ALL_KNOWN_TAGS.values():
        if code in ifd_tags:
            found = True
            break
    if not found:
        # Add to a default IFD like '0th' if not found anywhere
        if 0xFFFE < code:  # Treat higher codes generally
            if "Exif" not in ALL_KNOWN_TAGS:
                ALL_KNOWN_TAGS["Exif"] = {}
            if code not in ALL_KNOWN_TAGS["Exif"]:
                ALL_KNOWN_TAGS["Exif"][code] = name
        else:
            if "0th" not in ALL_KNOWN_TAGS:
                ALL_KNOWN_TAGS["0th"] = {}
            if code not in ALL_KNOWN_TAGS["0th"]:
                ALL_KNOWN_TAGS["0th"][code] = name


def get_tag_name(ifd_name: str, tag_code: int) -> str:
    """Gets a human-readable tag name."""
    if ifd_name in ALL_KNOWN_TAGS and tag_code in ALL_KNOWN_TAGS[ifd_name]:
        return ALL_KNOWN_TAGS[ifd_name][tag_code]
    # Fallback using PIL tags directly by code
    tag_name = PIL_TAGS.get(tag_code)
    if tag_name is not None:
        return str(tag_name)
    return f"UnknownTag_{tag_code}"


def format_exif_value(value: Any) -> str:
    """Formats EXIF value for display, handling bytes."""
    if isinstance(value, bytes):
        try:
            # Try decoding common text encodings
            # Strip null terminators and potential whitespace padding
            return value.decode("utf-8").strip("\x00 ")
        except UnicodeDecodeError:
            # Handle specific known byte structures or return hex/repr
            if len(value) > 16:  # Avoid huge hex strings
                return f"{value[:16].hex()}... (bytes)"
            else:
                return f"{value.hex()} (bytes)"
    elif isinstance(value, tuple) and all(isinstance(x, int) for x in value):
        # Often represents rational (num, den), display as fraction or float
        if len(value) == 2 and value[1] != 0:
            # Heuristic: If den is 1 or num/den is simple float, show float
            if value[1] == 1:
                return str(value[0])
            # Show as fraction for typical EXIF rationals (exposure, aperture)
            return f"{value[0]}/{value[1]}"
        else:
            # Other tuples just show as string representation
            return str(value)
    # Handle other types like int, float, str directly
    return str(value)


def parse_exif_value(
    value_str: str, original_type: type, tag_code: int
) -> Any:
    """Attempts to parse string input back to appropriate EXIF type."""
    # Simple heuristic based on original type
    if isinstance(original_type, bytes):
        # Try encoding back to UTF-8, common for text tags stored as bytes
        if tag_code == piexif.ExifIFD.UserComment:
            # Needs encoding preamble - let piexif.helper handle it
            return value_str
        try:
            # Assume UTF-8 is the most likely intended encoding
            return value_str.encode("utf-8")
        except UnicodeEncodeError as exc:  # re-raised as ValueError to calling code
            raise ValueError(
                f"Cannot encode '{value_str}' back to bytes for this tag."
            ) from exc
    elif isinstance(original_type, int):
        try:
            return int(value_str)
        except ValueError:
            raise ValueError(f"Invalid integer value: '{value_str}'")
    elif (
        isinstance(original_type, tuple)
        and len(original_type) == 2
        and all(isinstance(x, int) for x in original_type)
    ):
        # Handle rational (fraction or float input)
        try:
            if "/" in value_str:
                num, den = map(int, value_str.split("/", 1))
                if den == 0:
                    raise ValueError("Denominator cannot be zero")
                return (num, den)
            else:
                # Try converting float to rational
                f_val = float(value_str)
                # Simple conversion for basic floats
                if f_val == int(f_val):
                    return (int(f_val), 1)
                else:
                    raise ValueError(
                        "Use fraction format (e.g., 1/100) for "
                        "non-integer rational values."
                    )
        except ValueError as e:
            raise ValueError(
                f"Invalid rational value format: '{value_str}'. "
                f"Use 'num/den'. Error: {e}"
            )
    elif original_type is str:
        return value_str
    else:
        # Default to string if original type wasn't bytes, int, or tuple
        return value_str


class ImageMetadataLogic(QObject):
    """
    Enhanced core logic for image metadata operations.

    Features:
    - Progress tracking with hub integration
    - Batch processing capabilities
    - Enhanced error handling and reporting
    - Resource management coordination
    - Thread-safe operations
    """

    # Progress tracking signals following file_utilities_2 patterns
    progress_updated = pyqtSignal(int, int)  # current, total
    progress_percentage = pyqtSignal(int)  # percentage (0-100)
    progress_message = pyqtSignal(str)  # detailed status message
    milestone_reached = pyqtSignal(str, int)  # milestone desc, percentage
    time_estimate = pyqtSignal(str)  # estimated time remaining

    # Operation completion signals
    metadata_loaded = pyqtSignal(dict)  # loaded metadata
    metadata_saved = pyqtSignal(bool, str)  # success, message
    batch_completed = pyqtSignal(dict)  # batch results

    # Error and status signals
    error_occurred = pyqtSignal(str)  # error messages
    warning_occurred = pyqtSignal(str)  # warning messages
    operation_cancelled = pyqtSignal()  # cancellation notification
    finished = pyqtSignal()  # operation completion

    def __init__(self, hub_connector=None):
        """Initialize with optional hub integration."""
        super().__init__()

        if not PIL_AVAILABLE:
            missing_detail = ""
            if PIL_IMPORT_ERROR:
                missing_detail = f"Original error: {PIL_IMPORT_ERROR}"

            raise RuntimeError(f"{PIL_DEPENDENCY_MESSAGE}\n{missing_detail}".strip())

        self._hub_connector = hub_connector
        self._is_running = False
        self._should_cancel = False
        self._current_operation = None
        self._filepath = None
        self.original_exif_dict = None

        # Performance metrics
        self._performance_metrics = {
            "files_processed": 0,
            "bytes_processed": 0,
            "start_time": None,
            "end_time": None,
            "processing_rate": 0,
        }

    def load_image_metadata(
        self,
        file_path: str,
        include_thumbnails: bool = False,
        progress_callback: Callable | None = None,
    ) -> dict[str, Any]:
        """
        Load image metadata with comprehensive progress tracking.

        Args:
            file_path: Path to image file
            include_thumbnails: Whether to include thumbnail data
            progress_callback: Optional progress callback

        Returns:
            Dictionary containing processed metadata

        Raises:
            FileNotFoundError: If image file doesn't exist
            ValueError: If file format is unsupported
            PermissionError: If file cannot be accessed
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Image file not found: {file_path}")

        self._is_running = True
        self._should_cancel = False
        self._filepath = file_path

        # Report to hub if connected
        if self._hub_connector:
            self._hub_connector.report_status_to_hub(
                "loading_metadata",
                {
                    "file_path": file_path,
                    "start_time": local_now().isoformat(),
                },
            )

        try:
            self.progress_message.emit("Validating image file...")
            self.milestone_reached.emit("File Validation", 10)

            # Validate image file
            self._validate_image_file(file_path)

            self.progress_message.emit("Loading EXIF data...")
            self.milestone_reached.emit("EXIF Loading", 30)

            # Load EXIF data using piexif
            self.original_exif_dict = piexif.load(file_path)

            if not self.original_exif_dict or not any(self.original_exif_dict.values()):
                # Check if dict is empty or all IFDs are empty
                self.metadata_loaded.emit({})
                self.finished.emit()
                return {}

            self.progress_message.emit("Processing metadata...")
            self.milestone_reached.emit("Metadata Processing", 60)

            # Process metadata for display
            processed_metadata = self._process_metadata_for_display(
                self.original_exif_dict, include_thumbnails
            )

            self.progress_message.emit("Finalizing results...")
            self.milestone_reached.emit("Finalization", 90)

            # Add file information
            processed_metadata["file_info"] = self._get_file_info(file_path)

            self.progress_percentage.emit(100)
            self.milestone_reached.emit("Loading Complete", 100)

            # Report completion to hub
            if self._hub_connector:
                self._hub_connector.report_status_to_hub(
                    "metadata_loaded",
                    {
                        "file_path": file_path,
                        "metadata_count": len(processed_metadata),
                        "completion_time": local_now().isoformat(),
                    },
                )

            self.metadata_loaded.emit(processed_metadata)
            return processed_metadata

        except (
            Exception
        ) as e:  # ERR: non-fatal — surfaced via error_occurred signal; exception also re-raised
            error_msg = f"Error loading metadata: {e!s}"
            self.error_occurred.emit(error_msg)

            # Report error to hub
            if self._hub_connector:
                self._hub_connector.report_error_to_hub(
                    error_msg,
                    {"file_path": file_path, "error_type": type(e).__name__},
                )

            raise
        finally:
            self._is_running = False
            self.finished.emit()

    def save_image_metadata(
        self, file_path: str, modified_data: dict[str, Any]
    ) -> bool:
        """
        Save metadata modifications to image file.

        Args:
            file_path: Path to image file
            modified_data: Metadata updates to apply

        Returns:
            True if save successful, False otherwise
        """
        try:
            if not self.original_exif_dict:
                if os.path.exists(file_path):
                    print(
                        "Original file had no EXIF data. " "Attempting to add new EXIF."
                    )
                    self.original_exif_dict = {}
                else:
                    raise RuntimeError(
                        "Original file path not set or file missing. " "Cannot save."
                    )

            if not os.path.exists(file_path):
                raise FileNotFoundError(
                    f"File not found (was it moved/deleted?): {file_path}"
                )

            # Create a new exif dictionary based on modifications
            new_exif_dict: dict[str, Any] = {}

            # Populate the new dictionary with parsed values from GUI data
            for ifd_name, tags in modified_data.items():
                if ifd_name == "thumbnail" or ifd_name == "file_info":
                    continue

                if ifd_name not in new_exif_dict:
                    new_exif_dict[ifd_name] = {}

                for tag_code, tag_info in tags.items():
                    original_value = tag_info.get("original_value", None)
                    original_type = tag_info.get("original_type", str)
                    current_value_str = tag_info["value"]

                    # Get original value's display string for comparison
                    original_display_val = (
                        format_exif_value(original_value)
                        if original_value is not None
                        else None
                    )

                    # Check if value was actually modified or is new
                    if (
                        current_value_str == original_display_val
                        and original_value is not None
                    ):
                        # Value unchanged, use original raw value
                        new_exif_dict[ifd_name][tag_code] = original_value
                    else:
                        # Value changed or is new, try to parse it back
                        try:
                            # Use original_type to guide parsing
                            parsed_value = parse_exif_value(
                                current_value_str, original_type(), tag_code
                            )

                            # Handle helper cases (like UserComment)
                            # after the parsed value is available
                            if tag_code == piexif.ExifIFD.UserComment and isinstance(
                                parsed_value, str
                            ):
                                new_exif_dict[ifd_name][tag_code] = (
                                    piexif.helper.UserComment.dump(parsed_value)
                                )
                            else:
                                new_exif_dict[ifd_name][tag_code] = parsed_value
                        except ValueError as e:
                            tag_name_for_error = get_tag_name(ifd_name, tag_code)
                            raise ValueError(
                                
                                    "Error parsing value for tag "
                                    f"'{tag_name_for_error}' "
                                    f"({ifd_name}/{tag_code}): {e}"
                                
                            )

            # Preserve original thumbnail if it exists
            if (
                self.original_exif_dict.get("thumbnail")
            ):
                new_exif_dict["thumbnail"] = self.original_exif_dict["thumbnail"]
            else:
                new_exif_dict["thumbnail"] = None

            # Remove empty IFDs before dumping
            ifds_to_remove = [
                ifd
                for ifd, tags in new_exif_dict.items()
                if not tags and ifd != "thumbnail"
            ]
            for ifd in ifds_to_remove:
                del new_exif_dict[ifd]

            exif_bytes = b""
            if (
                any(ifd != "thumbnail" and tags for ifd, tags in new_exif_dict.items())
                or new_exif_dict.get("thumbnail") is not None
            ):
                try:
                    exif_bytes = piexif.dump(new_exif_dict)
                except (
                    Exception
                ) as dump_e:  # ERR: non-fatal — exception re-raised as ValueError; propagates to outer handler
                    raise ValueError(
                        f"Error converting data to EXIF format: {dump_e}"
                    ) from dump_e

            # Insert the bytes back into the image file
            try:
                piexif.insert(exif_bytes, file_path)
                filename = os.path.basename(file_path)

                if not exif_bytes:
                    self.metadata_saved.emit(
                        True,
                        f"All EXIF data removed from {filename}.",
                    )
                else:
                    self.metadata_saved.emit(
                        True,
                        f"EXIF data successfully saved to {filename}.",
                    )
                return True
            except (
                Exception
            ) as insert_e:  # ERR: non-fatal — exception re-raised as IOError; propagates to outer handler
                raise OSError(
                    f"Error writing EXIF data to file: {insert_e}"
                ) from insert_e

        except (
            Exception
        ) as e:  # ERR: non-fatal — surfaced via error_occurred and metadata_saved signals
            logger.exception("Error saving image metadata")
            error_msg = f"Error saving metadata: {e!s}"
            self.error_occurred.emit(error_msg)
            self.metadata_saved.emit(False, error_msg)
            return False
        finally:
            self.finished.emit()

    def _validate_image_file(self, file_path: str):
        """Validate that the file is a supported image format."""
        try:
            img = Image.open(file_path)
            img.verify()
            fmt = img.format
            img.close()
            if fmt not in ("JPEG", "TIFF"):
                raise ValueError(
                    f"Unsupported format: {fmt}. Only JPEG/TIFF supported by "
                    "piexif."
                )
        except (
            Exception
        ) as pil_e:  # ERR: non-fatal — exception re-raised as ValueError to calling code
            raise ValueError(f"Cannot open or verify image file: {pil_e}") from pil_e

    def _process_metadata_for_display(
        self, exif_dict: dict[str, Any], include_thumbnails: bool = False
    ) -> dict[str, Any]:
        """Process the EXIF dictionary for display."""
        processed_data: dict[str, dict[Any, dict[str, Any]]] = {}

        for ifd_name, ifd_tags in exif_dict.items():
            # Skip thumbnail binary data unless requested
            if ifd_name == "thumbnail" and not include_thumbnails:
                continue
            if not ifd_tags:
                continue

            processed_data[ifd_name] = {}
            for tag_code, value in ifd_tags.items():
                tag_name = get_tag_name(ifd_name, tag_code)
                display_value = format_exif_value(value)
                processed_data[ifd_name][tag_code] = {
                    "name": tag_name,
                    "value": display_value,
                    "original_value": value,
                    "original_type": type(value),
                }

        return processed_data

    def _get_file_info(self, file_path: str) -> dict[str, Any]:
        """Get basic file information."""
        stat_info = os.stat(file_path)
        return {
            "file_name": os.path.basename(file_path),
            "file_size": stat_info.st_size,
            "modified_time": stat_info.st_mtime,
            "file_path": file_path,
        }

    def cancel_operation(self):
        """Cancel the current operation."""
        self._should_cancel = True
        self.progress_message.emit("Cancelling operation...")

        # Report cancellation to hub if connected
        if self._hub_connector:
            self._hub_connector.report_status_to_hub(
                "cancelled",
                {
                    "reason": "user_requested",
                    "cancelled_at": local_now().isoformat(),
                },
            )

        self.operation_cancelled.emit()

    def is_running(self) -> bool:
        """Check if an operation is currently running."""
        return self._is_running

    def set_hub_connector(self, hub_connector):
        """Set the hub connector for this logic instance."""
        self._hub_connector = hub_connector


class ImageMetadataWorker(QThread):
    """Background worker for image metadata operations."""

    # Signals for communicating with the main thread
    metadata_processed = pyqtSignal(dict)
    metadata_error = pyqtSignal(str)
    progress_update = pyqtSignal(int)
    status_update = pyqtSignal(str)

    def __init__(
        self,
        logic: ImageMetadataLogic,
        file_path: str,
        operation: str = "load",
        **kwargs,
    ):
        """
        Initialize the worker thread.

        Args:
            logic: ImageMetadataLogic instance to use
            file_path: File path to process
            operation: Operation type ('load', 'save')
            **kwargs: Additional arguments for the operation
        """
        super().__init__()
        self.logic = logic
        self.file_path = file_path
        self.operation = operation
        self.kwargs = kwargs

        # Connect logic signals to worker signals
        self.logic.progress_percentage.connect(self.progress_update.emit)
        self.logic.progress_message.connect(self.status_update.emit)
        self.logic.metadata_loaded.connect(self.metadata_processed.emit)
        self.logic.error_occurred.connect(self.metadata_error.emit)

    def run(self):
        """Run the metadata operation in the worker thread."""
        try:
            if self.operation == "load":
                self.logic.load_image_metadata(self.file_path, **self.kwargs)
            elif self.operation == "save":
                modified_data = self.kwargs.get("modified_data", {})
                self.logic.save_image_metadata(self.file_path, modified_data)
        except Exception as e:  # ERR: non-fatal — surfaced via metadata_error signal
            logger.exception("Image metadata worker failed")
            self.metadata_error.emit(str(e))

    def cancel(self):
        """Cancel the operation."""
        self.logic.cancel_operation()
        self.quit()
        self.wait()
