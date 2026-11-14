"""Delete browser download history (the list of downloads, not the files)."""

from __future__ import annotations

from typing import Dict, List, Optional

from ..core.data_locations import DataLocations
from .delete_history import (
    CHROMIUM_BROWSERS,
    BrowserDatabaseCleaner,
    Plan,
    Statement,
    delete_all,
)


class DeleteDownloadsTool(BrowserDatabaseCleaner):
    """Remove download-history records; downloaded files are never touched."""

    DATA_KEY = "downloads"
    ITEM_LABEL = "download history entries"

    def __init__(self) -> None:
        super().__init__("Delete Browser Downloads")

    def get_description(self) -> str:
        return (
            "Deletes browser download history records. Downloaded files on disk "
            "are not deleted."
        )

    def _plan(self, browser: str, schema: Dict[str, set]) -> Optional[Plan]:
        if browser in CHROMIUM_BROWSERS and "downloads" in schema:
            return (
                "SELECT COUNT(*) FROM downloads",
                delete_all(
                    schema,
                    "downloads_url_chains",
                    "downloads_slices",
                    "downloads_reroute_info",
                    "downloads",
                ),
            )
        if browser == DataLocations.FIREFOX and "moz_historyvisits" in schema:
            # TRANSITION_DOWNLOAD = 7; download metadata lives in annotations.
            statements: List[Statement] = [
                ("DELETE FROM moz_historyvisits WHERE visit_type = 7", ())
            ]
            if {"moz_annos", "moz_anno_attributes"} <= set(schema):
                statements.insert(
                    0,
                    (
                        "DELETE FROM moz_annos WHERE anno_attribute_id IN "
                        "(SELECT id FROM moz_anno_attributes WHERE name LIKE 'downloads/%')",
                        (),
                    ),
                )
            return "SELECT COUNT(*) FROM moz_historyvisits WHERE visit_type = 7", statements
        return None


__all__ = ["DeleteDownloadsTool"]
