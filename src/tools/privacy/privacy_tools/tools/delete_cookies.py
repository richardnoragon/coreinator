"""
Delete Cookies Tool

Deletes browser cookies from the supported browsers (Chromium family and
Firefox SQLite stores, Safari's binary cookie file), optionally limited to a
domain or to cookies older than a number of days.

Safety contract:

* Nothing is modified while the browser is running (its cookie database is
  locked and would be rewritten from memory anyway).
* With ``create_backup=True`` every database is snapshotted first; a failed
  backup aborts that database instead of modifying it.
* Deletions run in a single SQLite transaction in place; counts reported are
  the rows SQLite actually deleted, and failures are reported as errors --
  never as "0 deleted, success".
"""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..core.data_locations import DataLocations
from ..core.platform_utils import PlatformUtils
from ..core.privacy_base import PrivacyOperationResult, PrivacyToolBase

# Chromium stores times as microseconds since 1601-01-01 (Windows epoch).
_CHROMIUM_EPOCH_OFFSET_US = 11644473600 * 1_000_000
_CHROMIUM_BROWSERS = (DataLocations.CHROME, DataLocations.EDGE)


class DeleteCookiesTool(PrivacyToolBase):
    """Tool for deleting browser cookies across multiple browsers."""

    def __init__(self) -> None:
        super().__init__("Delete Browser Cookies")
        self.last_backups: List[Path] = []

    def get_description(self) -> str:
        """Get description of this tool."""
        return (
            "Deletes browser cookies from all supported browsers. "
            "Supports selective deletion by domain and age."
        )

    def get_supported_platforms(self) -> List[str]:
        """Get list of supported platforms."""
        return [PlatformUtils.WINDOWS, PlatformUtils.MACOS, PlatformUtils.LINUX]

    def is_supported(self) -> bool:
        """Check if this tool is supported on current platform."""
        return PlatformUtils.get_platform() in self.get_supported_platforms()

    # ------------------------------------------------------------------ query
    def _cookie_files(self, browser: str) -> List[Path]:
        paths = self.browser_detector.get_browser_data_paths(browser).get("cookies", [])
        return [path for path in paths if path.is_file() and not path.is_symlink()]

    @staticmethod
    def _filters(
        browser: str, domain_filter: Optional[str], days_old: Optional[int]
    ) -> Tuple[str, str, List[Any]]:
        """Return (table, WHERE clause, params) for a browser's cookie store."""
        if browser in _CHROMIUM_BROWSERS:
            table, host_col, created_col = "cookies", "host_key", "creation_utc"
            scale, offset = 1_000_000, _CHROMIUM_EPOCH_OFFSET_US
        else:  # Firefox
            table, host_col, created_col = "moz_cookies", "host", "creationTime"
            scale, offset = 1_000_000, 0
        where = "1=1"
        params: List[Any] = []
        if domain_filter:
            where += f" AND {host_col} LIKE ?"
            params.append(f"%{domain_filter}%")
        if days_old is not None:
            cutoff = time.time() - days_old * 86400
            where += f" AND {created_col} < ?"
            params.append(int(cutoff * scale) + offset)
        return table, where, params

    def _count_in_file(
        self,
        browser: str,
        cookie_path: Path,
        domain_filter: Optional[str] = None,
        days_old: Optional[int] = None,
    ) -> Optional[int]:
        """Count matching cookies in one store (None when not countable)."""
        if browser == DataLocations.SAFARI:
            return None  # binary format: individual cookies are not parsed
        table, where, params = self._filters(browser, domain_filter, days_old)
        return self._query_int(cookie_path, f"SELECT COUNT(*) FROM {table} WHERE {where}", params)

    def _count_cookies(
        self,
        browser: str,
        domain_filter: Optional[str] = None,
        days_old: Optional[int] = None,
    ) -> int:
        """Count cookies that would be deleted (unreadable stores count 0)."""
        total = 0
        for cookie_path in self._cookie_files(browser):
            try:
                total += self._count_in_file(browser, cookie_path, domain_filter, days_old) or 0
            except (sqlite3.Error, OSError):  # unreadable store counts as 0 here
                continue
        return total

    # ---------------------------------------------------------------- preview
    def preview_operation(self, **kwargs: Any) -> Dict[str, Any]:
        """Preview what the operation will do (read-only)."""
        browsers = kwargs.get("browsers") or self.browser_detector.detect_installed_browsers()
        domain_filter = kwargs.get("domain_filter")
        days_old = kwargs.get("days_old")

        preview: Dict[str, Any] = {
            "browsers": list(browsers),
            "domain_filter": domain_filter,
            "days_old": days_old,
            "cookie_types": kwargs.get("cookie_types", ["all"]),
            "estimated_cookies": {},
            "cookie_files": {},
            "warnings": [],
            "errors": [],
            "browser_status": {},
        }

        for browser in browsers:
            files = self._cookie_files(browser)
            preview["cookie_files"][browser] = [str(path) for path in files]
            if self.browser_detector.is_browser_running(browser):
                preview["browser_status"][browser] = "running"
                preview["warnings"].append(
                    f"{browser.title()} is currently running. Please close it before proceeding."
                )
                continue
            count = 0
            for cookie_path in files:
                try:
                    value = self._count_in_file(browser, cookie_path, domain_filter, days_old)
                except (sqlite3.Error, OSError) as exc:
                    preview["errors"].append(f"{cookie_path}: {exc}")
                    continue
                if value is None:
                    preview["warnings"].append(
                        f"{browser.title()}: cookie count unavailable for {cookie_path.name}; "
                        "the whole cookie file will be removed."
                    )
                else:
                    count += value
            preview["estimated_cookies"][browser] = count
            preview["browser_status"][browser] = "ready"

        return preview

    # ---------------------------------------------------------------- execute
    def execute_operation(self, **kwargs: Any) -> PrivacyOperationResult:
        """Execute the cookie deletion operation."""
        browsers = kwargs.get("browsers") or self.browser_detector.detect_installed_browsers()
        domain_filter = kwargs.get("domain_filter")
        days_old = kwargs.get("days_old")
        create_backup = bool(kwargs.get("create_backup", False))
        self.last_backups = []

        self._emit_status("Starting cookie deletion operation...")

        if not self._validate_browser_not_running(list(browsers)):
            return PrivacyOperationResult(
                False,
                "One or more browsers are currently running",
                0,
                ["Please close all browsers before proceeding"],
            )

        total_deleted = 0
        errors: List[str] = []
        processed_browsers = 0

        for index, browser in enumerate(browsers):
            if self._check_should_stop():
                break
            self._emit_progress(index, len(browsers), f"Processing {browser.title()} cookies...")
            try:
                deleted = self._delete_browser_cookies(
                    browser, domain_filter, days_old, create_backup=create_backup
                )
            except (sqlite3.Error, OSError, ValueError) as exc:
                message = f"Failed to process {browser}: {exc}"
                errors.append(message)
                self._emit_error(message)
                continue
            total_deleted += deleted
            processed_browsers += 1
            self._emit_status(f"Deleted {deleted} cookies from {browser.title()}")

        self._emit_progress(len(browsers), len(browsers), "Cookie deletion complete")
        message = f"Deleted {total_deleted} cookies from {processed_browsers} browsers"
        return PrivacyOperationResult(not errors, message, total_deleted, errors)

    def _delete_browser_cookies(
        self,
        browser: str,
        domain_filter: Optional[str] = None,
        days_old: Optional[int] = None,
        cookie_types: Optional[List[str]] = None,
        create_backup: bool = False,
    ) -> int:
        """Delete cookies for one browser; raises on any store failure."""
        total_deleted = 0
        for cookie_path in self._cookie_files(browser):
            if browser == DataLocations.SAFARI:
                if domain_filter or days_old is not None:
                    raise ValueError(
                        "Safari cookies can only be removed as a whole file (no filters)"
                    )
                if create_backup:
                    self.last_backups.append(self._copy_backup(cookie_path))
                cookie_path.unlink()
                total_deleted += 1
                continue
            if browser not in _CHROMIUM_BROWSERS and browser != DataLocations.FIREFOX:
                continue
            if create_backup:
                self.last_backups.append(self._backup_database(cookie_path))
            table, where, params = self._filters(browser, domain_filter, days_old)
            total_deleted += self._run_sql_transaction(
                cookie_path, [(f"DELETE FROM {table} WHERE {where}", params)]
            )
        return total_deleted

    def _copy_backup(self, file_path: Path) -> Path:
        backup = self._backup_file(file_path)
        if backup is None:
            raise OSError(f"Could not back up {file_path}; not modified")
        return backup
