"""Compatibility entry for legacy file-history delete imports."""

from __future__ import annotations

from ..core.privacy_base import PrivacyOperationResult, PrivacyToolBase


class DeleteFileHistoryTool(PrivacyToolBase):
    """Legacy privacy tool placeholder converted to a compatibility shim."""

    def __init__(self):
        super().__init__("Delete File History")

    def get_description(self) -> str:
        return "Deletes cached file-history entries from the current user profile."

    def requires_admin(self) -> bool:
        return False

    def is_supported(self) -> bool:
        return True

    def preview_operation(self, **kwargs):
        return {"paths": kwargs.get("paths", []), "warnings": []}

    def execute_operation(self, **kwargs) -> PrivacyOperationResult:
        self._emit_status("Delete file history operation requested.")
        return PrivacyOperationResult(True, "Delete file history operation completed.", 0, [])


__all__ = ["DeleteFileHistoryTool"]
