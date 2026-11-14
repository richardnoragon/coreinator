"""Delete browser history (Chromium ``History`` / Firefox ``places.sqlite``).

Also hosts :class:`BrowserDatabaseCleaner`, the shared engine behind the
history and download-history tools.  The contract matches the cookie tool:
refuse while the browser runs, optional pre-modification backup (a failed
backup aborts that database), one SQLite transaction per database, and
honest counts/errors.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core.data_locations import DataLocations
from ..core.privacy_base import PrivacyOperationResult, PrivacyToolBase

Statement = Tuple[str, Sequence[Any]]
#: (SQL counting the items that will be removed, statements that remove them)
Plan = Tuple[str, List[Statement]]

CHROMIUM_BROWSERS = (DataLocations.CHROME, DataLocations.EDGE)


def table_columns(db_path: Path) -> Dict[str, set]:
    """Map table name -> column names for a SQLite database (read-only)."""
    uri = db_path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=1.0)) as conn:
        tables = [
            str(row[0])
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        ]
        return {
            table: {str(col[1]) for col in conn.execute(f'PRAGMA table_info("{table}")')}
            for table in tables
        }


def delete_all(schema: Dict[str, set], *tables: str) -> List[Statement]:
    """``DELETE FROM t`` for each table that exists in *schema*."""
    return [(f'DELETE FROM "{table}"', ()) for table in tables if table in schema]


class BrowserDatabaseCleaner(PrivacyToolBase):
    """Shared engine: remove one kind of record from browser SQLite stores."""

    DATA_KEY = "history"
    ITEM_LABEL = "history entries"

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.last_backups: List[Path] = []

    def requires_admin(self) -> bool:
        return False

    def is_supported(self) -> bool:
        return True

    # Subclasses return None when the browser/schema is not supported.
    def _plan(self, browser: str, schema: Dict[str, set]) -> Optional[Plan]:
        raise NotImplementedError

    def _database_files(self, browser: str) -> List[Path]:
        paths = self.browser_detector.get_browser_data_paths(browser).get(self.DATA_KEY, [])
        unique: List[Path] = []
        for path in paths:
            if path.is_file() and not path.is_symlink() and path not in unique:
                unique.append(path)
        return unique

    def preview_operation(self, **kwargs: Any) -> Dict[str, Any]:
        """Read-only preview: per-browser item counts and database files."""
        browsers = kwargs.get("browsers") or self.browser_detector.detect_installed_browsers()
        preview: Dict[str, Any] = {
            "browsers": list(browsers),
            "estimated_items": {},
            "database_files": {},
            "browser_status": {},
            "warnings": [],
            "errors": [],
        }
        for browser in browsers:
            files = self._database_files(browser)
            preview["database_files"][browser] = [str(path) for path in files]
            if self.browser_detector.is_browser_running(browser):
                preview["browser_status"][browser] = "running"
                preview["warnings"].append(
                    f"{browser.title()} is currently running. Please close it before proceeding."
                )
                continue
            count = 0
            for db_path in files:
                try:
                    plan = self._plan(browser, table_columns(db_path))
                    if plan is None:
                        preview["warnings"].append(
                            f"{browser.title()}: {self.ITEM_LABEL} in {db_path.name} "
                            "are not supported by this tool."
                        )
                        continue
                    count += self._query_int(db_path, plan[0])
                except (sqlite3.Error, OSError) as exc:
                    preview["errors"].append(f"{db_path}: {exc}")
            preview["estimated_items"][browser] = count
            preview["browser_status"][browser] = "ready"
        return preview

    def execute_operation(self, **kwargs: Any) -> PrivacyOperationResult:
        """Remove the records; report rows counted before the transaction."""
        browsers = kwargs.get("browsers") or self.browser_detector.detect_installed_browsers()
        create_backup = bool(kwargs.get("create_backup", False))
        self.last_backups = []

        if not self._validate_browser_not_running(list(browsers)):
            return PrivacyOperationResult(
                False,
                "One or more browsers are currently running",
                0,
                ["Please close all browsers before proceeding"],
            )

        removed = 0
        errors: List[str] = []
        for browser in browsers:
            if self._check_should_stop():
                break
            for db_path in self._database_files(browser):
                try:
                    plan = self._plan(browser, table_columns(db_path))
                    if plan is None:
                        errors.append(
                            f"{browser.title()}: {self.ITEM_LABEL} are not supported "
                            f"({db_path.name} left unchanged)"
                        )
                        continue
                    count_sql, statements = plan
                    count = self._query_int(db_path, count_sql)
                    if count == 0:
                        continue
                    if create_backup:
                        self.last_backups.append(self._backup_database(db_path))
                    self._run_sql_transaction(db_path, statements)
                    removed += count
                except (sqlite3.Error, OSError) as exc:
                    message = f"Failed to clean {db_path}: {exc}"
                    errors.append(message)
                    self._emit_error(message)
        message = f"Removed {removed} {self.ITEM_LABEL}"
        return PrivacyOperationResult(not errors, message, removed, errors)


class DeleteHistoryTool(BrowserDatabaseCleaner):
    """Delete browsing history from Chromium-family browsers and Firefox.

    Firefox keeps download history inside browsing history, so clearing
    Firefox history also removes its download list.  Bookmarked pages are
    kept (only their visit data is reset).
    """

    DATA_KEY = "history"
    ITEM_LABEL = "history entries"

    def __init__(self) -> None:
        super().__init__("Delete Browser History")

    def get_description(self) -> str:
        return "Deletes browser history entries for supported browsers."

    def _plan(self, browser: str, schema: Dict[str, set]) -> Optional[Plan]:
        if browser in CHROMIUM_BROWSERS and "urls" in schema:
            return (
                "SELECT COUNT(*) FROM urls",
                delete_all(
                    schema,
                    "visits",
                    "visit_source",
                    "keyword_search_terms",
                    "segment_usage",
                    "segments",
                    "context_annotations",
                    "content_annotations",
                    "clusters_and_visits",
                    "cluster_keywords",
                    "cluster_visit_duplicates",
                    "clusters",
                    "visited_links",
                    "urls",
                ),
            )
        if browser == DataLocations.FIREFOX and {"moz_places", "moz_historyvisits"} <= set(schema):
            if "foreign_count" in schema["moz_places"]:
                unreferenced = "foreign_count = 0"
            elif "moz_bookmarks" in schema:
                unreferenced = "id NOT IN (SELECT fk FROM moz_bookmarks WHERE fk IS NOT NULL)"
            else:
                unreferenced = "1=1"
            statements = delete_all(
                schema,
                "moz_historyvisits",
                "moz_inputhistory",
                "moz_places_metadata_search_queries",
                "moz_places_metadata",
            )
            if "moz_annos" in schema:
                statements.append(
                    (
                        "DELETE FROM moz_annos WHERE place_id IN "
                        f"(SELECT id FROM moz_places WHERE {unreferenced})",
                        (),
                    )
                )
            statements.append((f"DELETE FROM moz_places WHERE {unreferenced}", ()))
            reset = [
                col
                for col in ("visit_count", "last_visit_date")
                if col in schema["moz_places"]
            ]
            if reset:
                assignments = ", ".join(
                    f"{col} = {'0' if col == 'visit_count' else 'NULL'}" for col in reset
                )
                statements.append((f"UPDATE moz_places SET {assignments}", ()))
            if "moz_origins" in schema and "origin_id" in schema["moz_places"]:
                statements.append(
                    (
                        "DELETE FROM moz_origins WHERE id NOT IN "
                        "(SELECT origin_id FROM moz_places WHERE origin_id IS NOT NULL)",
                        (),
                    )
                )
            return "SELECT COUNT(*) FROM moz_historyvisits", statements
        return None


__all__ = ["BrowserDatabaseCleaner", "DeleteHistoryTool"]
