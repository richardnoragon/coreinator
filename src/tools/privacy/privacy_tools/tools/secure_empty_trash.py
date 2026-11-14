"""
Secure Empty Trash Tool

Empties the current user's trash / recycle bin, optionally overwriting files
before removal.

Safety contract:

* Only the user's own trash is touched (``~/.Trash`` on macOS, the XDG home
  trash ``~/.local/share/Trash`` on Linux, the shell API on Windows).
* Symbolic links inside the trash are removed as links -- never followed, so
  a link to a file elsewhere can never cause that file to be deleted or
  overwritten.
* On Linux a ``.trashinfo`` record is removed only after its item was
  actually deleted, so a failed delete stays restorable.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..core.platform_utils import PlatformUtils
from ..core.privacy_base import PrivacyOperationResult, PrivacyToolBase


def _tree_size(path: Path) -> int:
    """Size of a trash item without following symbolic links."""
    try:
        if path.is_symlink() or not path.is_dir():
            return path.lstat().st_size
        total = 0
        for root, _dirs, files in os.walk(path, followlinks=False):
            for name in files:
                try:
                    total += (Path(root) / name).lstat().st_size
                except OSError:
                    continue
        return total
    except OSError:
        return 0


class SecureEmptyTrashTool(PrivacyToolBase):
    """Tool for (securely) emptying the user's trash/recycle bin."""

    def __init__(self) -> None:
        super().__init__("Secure Empty Trash")

    def get_description(self) -> str:
        """Get description of this tool."""
        return (
            "Empties the system trash/recycle bin, optionally overwriting "
            "deleted files to hinder recovery."
        )

    def get_supported_platforms(self) -> List[str]:
        """Get list of supported platforms."""
        return [PlatformUtils.WINDOWS, PlatformUtils.MACOS, PlatformUtils.LINUX]

    def is_supported(self) -> bool:
        """Check if this tool is supported on current platform."""
        return PlatformUtils.get_platform() in self.get_supported_platforms()

    # ------------------------------------------------------------------ items
    def _trash_items(self) -> Tuple[Optional[Path], List[Path]]:
        """Return (trash dir, items to delete) for macOS/Linux."""
        trash_dir = PlatformUtils.get_trash_directory()
        if trash_dir is None or not trash_dir.is_dir() or trash_dir.is_symlink():
            return None, []
        content_dir = trash_dir / "files" if PlatformUtils.is_linux() else trash_dir
        if not content_dir.is_dir() or content_dir.is_symlink():
            return trash_dir, []
        return trash_dir, sorted(content_dir.iterdir())

    def preview_operation(self, **kwargs: Any) -> Dict[str, Any]:
        """Preview what the operation will do (read-only)."""
        secure_delete = bool(kwargs.get("secure_delete", False))
        preview: Dict[str, Any] = {
            "platform": PlatformUtils.get_platform(),
            "secure_delete": secure_delete,
            "trash_items": [],
            "estimated_size": 0,
            "warnings": [],
            "notes": [],
        }
        try:
            if PlatformUtils.is_windows():
                preview["trash_items"] = ["Windows Recycle Bin (contents vary by user)"]
                preview["notes"].append("Windows recycle bin will be emptied using system API")
            else:
                trash_dir, items = self._trash_items()
                preview["trash_dir"] = str(trash_dir) if trash_dir else None
                preview["trash_items"] = [item.name for item in items]
                preview["estimated_size"] = sum(_tree_size(item) for item in items)
            if secure_delete:
                preview["warnings"].append(
                    "Secure deletion will overwrite files multiple times. "
                    "This operation cannot be undone."
                )
        except OSError as e:
            preview["warnings"].append(f"Error scanning trash: {str(e)}")
        return preview

    def execute_operation(self, **kwargs: Any) -> PrivacyOperationResult:
        """Execute the trash emptying operation."""
        secure_delete = bool(kwargs.get("secure_delete", False))
        create_backup = bool(kwargs.get("create_backup", False))
        self._emit_status("Starting trash emptying operation...")
        if PlatformUtils.is_windows():
            return self._empty_windows_trash(secure_delete)
        if PlatformUtils.is_macos() or PlatformUtils.is_linux():
            return self._empty_item_trash(secure_delete, create_backup)
        return PrivacyOperationResult(
            False,
            f"Platform {PlatformUtils.get_platform()} not supported",
            0,
            ["Unsupported platform"],
        )

    def _empty_windows_trash(self, secure_delete: bool) -> PrivacyOperationResult:
        """Empty Windows recycle bin through the shell API."""
        self._emit_progress(0, 1, "Accessing Windows Recycle Bin...")
        if secure_delete:
            return PrivacyOperationResult(
                False,
                "Secure overwrite of the Windows Recycle Bin is not supported",
                0,
                ["Use a normal empty instead"],
            )
        if PlatformUtils.empty_trash():
            self._emit_progress(1, 1, "Recycle bin emptied successfully")
            return PrivacyOperationResult(True, "Windows Recycle Bin emptied successfully", 1)
        return PrivacyOperationResult(
            False, "Failed to empty Windows Recycle Bin", 0, ["Windows API call failed"]
        )

    def _delete_item(self, item: Path, secure_delete: bool) -> bool:
        if item.is_symlink() or not item.is_dir():
            return self._safe_delete_file(item, secure_delete)
        if secure_delete:
            return self._safe_delete_directory(item, True)
        shutil.rmtree(item)  # rmtree never follows symlinks inside the tree
        return True

    def _empty_item_trash(
        self, secure_delete: bool, create_backup: bool
    ) -> PrivacyOperationResult:
        """Empty a macOS/Linux trash directory item by item."""
        trash_dir, items = self._trash_items()
        if trash_dir is None:
            return PrivacyOperationResult(True, "Trash is already empty", 0)

        info_dir = trash_dir / "info" if PlatformUtils.is_linux() else None
        processed = 0
        errors: List[str] = []
        for index, item in enumerate(items):
            if self._check_should_stop():
                break
            self._emit_progress(index, len(items), f"Processing: {item.name}")
            try:
                if create_backup:
                    self._backup_file(item)
                if not self._delete_item(item, secure_delete):
                    errors.append(f"Failed to delete: {item.name}")
                    continue
            except OSError as e:
                errors.append(f"Error deleting {item.name}: {str(e)}")
                continue
            processed += 1
            if info_dir is not None:
                info_file = info_dir / f"{item.name}.trashinfo"
                try:
                    info_file.unlink(missing_ok=True)
                except OSError as e:
                    errors.append(f"Error deleting info file for {item.name}: {str(e)}")

        self._emit_progress(len(items), len(items), "Trash emptied")
        return PrivacyOperationResult(
            not errors, f"Processed {processed} items from trash", processed, errors
        )
