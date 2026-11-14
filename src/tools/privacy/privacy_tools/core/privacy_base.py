"""
Base class for all privacy tools.

This module provides the foundation for all privacy cleaning tools,
including common functionality, error handling, and progress tracking.
"""

import os
import sqlite3
from abc import ABC, abstractmethod
from pathlib import Path
from contextlib import closing
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union
from PyQt5.QtCore import QObject, pyqtSignal, QThread

from .platform_utils import PlatformUtils
from .browser_detector import BrowserDetector


class PrivacyOperationResult:
    """Result of a privacy operation."""

    def __init__(
        self,
        success: bool,
        message: str,
        items_processed: int = 0,
        errors: Optional[List[str]] = None,
    ):
        self.success = success
        self.message = message
        self.items_processed = items_processed
        self.errors = errors or []

    def __str__(self):
        return (
            f"PrivacyOperationResult(success={self.success}, "
            f"message='{self.message}', items={self.items_processed})"
        )


class PrivacyToolBase(QObject):
    """Base class for all privacy tools."""

    # Signals for GUI communication
    progress_updated = pyqtSignal(int, int, str)  # current, total, message
    operation_complete = pyqtSignal(object)  # PrivacyOperationResult
    error_occurred = pyqtSignal(str)  # error message
    status_changed = pyqtSignal(str)  # status message

    def __init__(self, name: str):
        super().__init__()
        self.name = name
        self.browser_detector = BrowserDetector()
        self._is_running = False
        self._should_stop = False

    def get_description(self) -> str:
        """Get a description of what this tool does."""
        return "Privacy tool"

    def get_supported_platforms(self) -> List[str]:
        """Get list of supported platforms."""
        return ["windows", "linux", "darwin"]

    def is_supported(self) -> bool:
        """Check if this tool is supported on the current platform."""
        return True

    def preview_operation(self, **kwargs) -> Dict[str, Any]:
        """Preview what the operation will do without executing it."""
        return {"preview": "No preview available"}

    def execute_operation(self, **kwargs) -> PrivacyOperationResult:
        """Execute the privacy operation."""
        return PrivacyOperationResult(True, "Operation completed", 0)

    def is_running(self) -> bool:
        """Check if the tool is currently running."""
        return self._is_running

    def stop_operation(self) -> None:
        """Request to stop the current operation."""
        self._should_stop = True
        self.status_changed.emit("Stopping operation...")

    def _check_should_stop(self) -> bool:
        """Check if operation should be stopped."""
        return self._should_stop

    def _emit_progress(self, current: int, total: int, message: str) -> None:
        """Emit progress update signal."""
        self.progress_updated.emit(current, total, message)

    def _emit_status(self, message: str) -> None:
        """Emit status change signal."""
        self.status_changed.emit(message)

    def _emit_error(self, message: str) -> None:
        """Emit error signal."""
        self.error_occurred.emit(message)

    def _emit_complete(self, result: PrivacyOperationResult) -> None:
        """Emit operation complete signal."""
        self.operation_complete.emit(result)

    def _safe_delete_file(self, file_path: Path, secure: bool = False) -> bool:
        """Safely delete a file with optional secure deletion."""
        try:
            if file_path.is_symlink():
                file_path.unlink()  # remove the link, never its target
                return True
            if not file_path.exists():
                return True

            if secure:
                return PlatformUtils.secure_delete_file(file_path)
            else:
                file_path.unlink()
                return True

        except Exception as e:
            self._emit_error(f"Failed to delete {file_path}: {str(e)}")
            return False

    def _safe_delete_directory(
        self, dir_path: Path, secure: bool = False
    ) -> bool:
        """Safely delete a directory and its contents.

        Never follows symbolic links: a link inside the tree is removed
        itself, and a *dir_path* that is a link is unlinked, not descended.
        """
        try:
            if dir_path.is_symlink():
                dir_path.unlink()
                return True
            if not dir_path.exists():
                return True

            for root, dirs, files in os.walk(dir_path, topdown=False, followlinks=False):
                root_path = Path(root)
                for name in files:
                    if self._check_should_stop():
                        return False
                    if not self._safe_delete_file(root_path / name, secure):
                        return False
                for name in dirs:
                    child = root_path / name
                    if child.is_symlink():
                        child.unlink()
                    else:
                        child.rmdir()
            dir_path.rmdir()
            return True

        except OSError as e:
            self._emit_error(
                f"Failed to delete directory {dir_path}: {str(e)}"
            )
            return False

    def _backup_file(
        self, file_path: Path, backup_dir: Optional[Path] = None
    ) -> Optional[Path]:
        """Create a backup of a file before deletion."""
        try:
            if not file_path.exists():
                return None

            if backup_dir is None:
                backup_dir = file_path.parent / "privacy_backup"

            backup_dir.mkdir(parents=True, exist_ok=True)
            backup_path = backup_dir / f"{file_path.name}.backup"

            # Handle duplicate backup names
            counter = 1
            while backup_path.exists():
                backup_path = backup_dir / f"{file_path.name}.backup.{counter}"
                counter += 1

            import shutil

            shutil.copy2(file_path, backup_path)
            return backup_path

        except Exception as e:
            self._emit_error(f"Failed to backup {file_path}: {str(e)}")
            return None

    def _backup_database(self, db_path: Path) -> Path:
        """Snapshot a SQLite database next to it before it is modified.

        Uses SQLite's online-backup API so pending ``-wal`` content is
        included.  The backup lands in ``<db dir>/privacy_backup/`` and its
        path is returned; any failure raises so callers can refuse to modify
        a database they could not back up.
        """
        backup_dir = db_path.parent / "privacy_backup"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / f"{db_path.name}.backup"
        counter = 1
        while backup_path.exists():
            backup_path = backup_dir / f"{db_path.name}.backup.{counter}"
            counter += 1
        with closing(sqlite3.connect(str(db_path), timeout=1.0)) as source:
            with closing(sqlite3.connect(str(backup_path))) as target:
                source.backup(target)
        return backup_path

    def _execute_sql_on_database(
        self,
        db_path: Path,
        sql_commands: Sequence[Union[str, Tuple[str, Sequence[Any]]]],
    ) -> bool:
        """Run SQL statements on a SQLite database in one transaction.

        Each command is either a SQL string or a ``(sql, params)`` pair.
        The database is modified in place (SQLite handles its own journal /
        WAL files); on any error the transaction is rolled back, the error
        is emitted and False is returned.
        """
        if not db_path.exists():
            # Nothing to clean (the browser profile has no such database).
            return True
        try:
            self._run_sql_transaction(db_path, sql_commands)
            return True
        except (sqlite3.Error, OSError) as e:
            self._emit_error(f"Database operation failed on {db_path}: {str(e)}")
            return False

    @staticmethod
    def _run_sql_transaction(
        db_path: Path,
        sql_commands: Sequence[Union[str, Tuple[str, Sequence[Any]]]],
    ) -> int:
        """Execute statements atomically; return the total rows changed.

        Raises ``sqlite3.Error`` (for example "database is locked" while the
        browser still holds the file) after rolling back.
        """
        if not db_path.is_file():
            raise FileNotFoundError(str(db_path))
        changed = 0
        with closing(sqlite3.connect(str(db_path), timeout=1.0)) as conn:
            conn.isolation_level = None
            conn.execute("BEGIN IMMEDIATE")
            try:
                for command in sql_commands:
                    if isinstance(command, tuple):
                        sql, params = command
                        cursor = conn.execute(sql, tuple(params))
                    else:
                        cursor = conn.execute(command)
                    changed += max(cursor.rowcount, 0)
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        return changed

    @staticmethod
    def _query_int(db_path: Path, sql: str, params: Sequence[Any] = ()) -> int:
        """Run a read-only scalar query (raises on SQLite errors)."""
        uri = db_path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=1.0)) as conn:
            row = conn.execute(sql, tuple(params)).fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    @staticmethod
    def _existing_tables(db_path: Path) -> set:
        """Names of the tables present in a SQLite database."""
        uri = db_path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=1.0)) as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        return {str(row[0]) for row in rows}

    def _get_database_row_count(self, db_path: Path, table: str) -> int:
        """Get the number of rows in a database table."""
        try:
            if not db_path.exists():
                return 0
            if table not in self._existing_tables(db_path):
                return 0
            return self._query_int(db_path, f'SELECT COUNT(*) FROM "{table}"')
        except (sqlite3.Error, OSError):
            return 0

    def _validate_browser_not_running(self, browsers: List[str]) -> bool:
        """Validate that specified browsers are not running."""
        running_browsers = []

        for browser in browsers:
            if self.browser_detector.is_browser_running(browser):
                running_browsers.append(browser)

        if running_browsers:
            browser_list = ", ".join(running_browsers)
            self._emit_error(
                f"Please close the following browsers before proceeding: "
                f"{browser_list}"
            )
            return False

        return True

    def run_in_thread(self, operation_func: Callable, **kwargs) -> QThread:
        """Run an operation in a separate thread."""
        thread = QThread()

        def worker():
            self._is_running = True
            self._should_stop = False
            try:
                result = operation_func(**kwargs)
                self._emit_complete(result)
            except Exception as e:
                error_result = PrivacyOperationResult(
                    False, f"Operation failed: {str(e)}", 0, [str(e)]
                )
                self._emit_complete(error_result)
            finally:
                self._is_running = False
                thread.quit()

        thread.started.connect(worker)
        thread.start()
        return thread
