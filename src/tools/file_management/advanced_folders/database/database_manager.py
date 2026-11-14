"""
Advanced Folders Database Integration Manager.

This module integrates Advanced Folders with the existing coreinator database
system, extending the DatabaseManager with Advanced Folders-specific
functionality while maintaining compatibility.
"""

import ast
import json
import logging
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from src.core.clock import local_now

from ..database.advanced_folders_schema import AdvancedFoldersSchema
from ..models.folder_models import (
    FileMetadata,
    FolderConfiguration,
    ParameterOperator,
    ParameterType,
    SearchParameter,
)

logger = logging.getLogger("RFU.AdvancedFolders.DatabaseManager")


# The ``search_parameters`` / ``folder_configurations`` CHECK constraints use a
# storage vocabulary that differs from the in-memory enums. Translate at this
# persistence boundary so the schema (and any existing databases) stay as-is.
_PARAMETER_TYPE_TO_DB: dict[str, str] = {
    "name": "file_pattern",
    "content": "content_search",
    "extension": "file_type",
    "path": "directory",
    "size": "size_range",
    "date_modified": "date_range",
}
_PARAMETER_TYPE_FROM_DB: dict[str, str] = {v: k for k, v in _PARAMETER_TYPE_TO_DB.items()}
# 'exclusion' has no in-memory equivalent; it is read back as a name pattern.
_PARAMETER_TYPE_FROM_DB["exclusion"] = "name"
_SCAN_STATUS_TO_DB: dict[str, str] = {"running": "scanning", "failed": "error"}


def _parameter_type_to_db(value: ParameterType) -> str:
    return _PARAMETER_TYPE_TO_DB.get(value.value, value.value)


def _parameter_type_from_db(value: str) -> ParameterType:
    return ParameterType(_PARAMETER_TYPE_FROM_DB.get(value, value))


def _scan_status_to_db(value: str) -> str:
    return _SCAN_STATUS_TO_DB.get(value, value)


class AdvancedFoldersDBManager:
    """
    Database manager for Advanced Folders functionality.

    Extends the existing coreinator database with Advanced Folders tables
    and provides CRUD operations for folder configurations and metadata.
    """

    def __init__(self, rfu_database_manager: Any = None) -> None:
        """
        Initialize the Advanced Folders database manager.

        Args:
            rfu_database_manager: Existing coreinator DatabaseManager instance
        """
        self.rfu_db = rfu_database_manager
        self.logger = logging.getLogger("RFU.AdvancedFolders.DB")
        self.session_id = str(uuid.uuid4())

        # Initialize schema if database manager is available
        if self.rfu_db:
            self._initialize_advanced_folders_schema()
        else:
            self.logger.warning("No coreinator database manager provided")

    def _initialize_advanced_folders_schema(self) -> None:
        """Initialize Advanced Folders schema in the coreinator database."""
        try:
            with self.rfu_db.get_connection() as conn:
                # Create Advanced Folders tables
                AdvancedFoldersSchema.create_advanced_folders_schema(conn)

                # Create indexes for performance
                AdvancedFoldersSchema.create_advanced_folders_indexes(conn)

                # Create triggers for automation
                AdvancedFoldersSchema.create_advanced_folders_triggers(conn)

                conn.commit()

            self.logger.info(
                "Advanced Folders schema initialized successfully"
            )

        except Exception:
            self.logger.exception(
                "Failed to initialize Advanced Folders schema"
            )
            raise

    @contextmanager
    def get_connection(self) -> Iterator[sqlite3.Connection]:
        """Get database connection from coreinator database manager."""
        if self.rfu_db:
            with self.rfu_db.get_connection() as conn:
                yield conn
        else:
            raise RuntimeError("No database manager available")

    # ------------------------------------------------------------------
    # Serialization helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_metadata_json(raw: str | None) -> dict[str, Any]:
        """Parse a ``metadata_json`` column (JSON, or legacy ``str(dict)``)."""
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except ValueError:
            try:
                data = ast.literal_eval(raw)
            except (ValueError, SyntaxError):
                logger.warning("Unparseable metadata_json value ignored")
                return {}
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _parse_datetime(value: str | None) -> datetime | None:
        """Parse an ISO timestamp column value."""
        if not value:
            return None
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None

    @staticmethod
    def _isoformat(value: Any) -> str | None:
        """Serialize a datetime-like value to ISO format (or ``None``)."""
        if value is None:
            return None
        if isinstance(value, datetime):
            return value.isoformat()
        return str(value)

    @staticmethod
    def _folder_row_values(config: FolderConfiguration) -> dict[str, Any]:
        """Map a FolderConfiguration onto ``folder_configurations`` columns."""
        return {
            "folder_id": config.folder_id,
            "folder_name": config.name,
            "description": config.description,
            "is_active": config.is_active,
            "created_at": config.created_at.isoformat(),
            "updated_at": config.modified_at.isoformat(),
            "created_by": str(config.metadata.get("created_by", "system")),
            "last_scan_at": (
                config.last_scan_time.isoformat()
                if config.last_scan_time
                else None
            ),
            "scan_status": _scan_status_to_db(
                str(config.metadata.get("scan_status", "pending"))
            ),
            "total_files": config.last_scan_count,
            "total_size_bytes": config.total_size_bytes,
            "configuration_version": config.version,
            # Persist the full configuration so it round-trips losslessly.
            "metadata_json": json.dumps(config.to_dict(), default=str),
        }

    def _row_to_folder_configuration(
        self, row: sqlite3.Row | tuple[Any, ...]
    ) -> FolderConfiguration:
        """Build a FolderConfiguration from a ``folder_configurations`` row."""
        data = self._parse_metadata_json(row[12])
        if data.get("name") and (data.get("folder_id") or data.get("id")):
            config = FolderConfiguration.from_dict(data)
        else:
            config = FolderConfiguration(
                name=row[1],
                description=row[2] or "",
                folder_id=row[0],
                created_date=self._parse_datetime(row[4]),
            )
            config.metadata = data
            config.last_scan_time = self._parse_datetime(row[7])
            config.last_scan_count = row[9] or 0
            config.total_size_bytes = row[10] or 0
            config.version = row[11] or 1
        config.is_active = bool(row[3])
        return config

    def _row_to_search_parameter(
        self, row: sqlite3.Row | tuple[Any, ...]
    ) -> SearchParameter:
        """Build a SearchParameter from a ``search_parameters`` row."""
        return SearchParameter(
            parameter_id=row[0],
            folder_id=row[1],
            parameter_type=_parameter_type_from_db(row[2]),
            parameter_key=row[3],
            parameter_value=row[4],
            parameter_operator=ParameterOperator(row[5]),
            is_enabled=bool(row[6]),
            priority_order=row[7] or 0,
            created_at=self._parse_datetime(row[8]) or local_now(),
            updated_at=self._parse_datetime(row[9]) or local_now(),
        )

    def _row_to_file_metadata(
        self, row: sqlite3.Row | tuple[Any, ...]
    ) -> FileMetadata:
        """Build FileMetadata from a ``file_metadata_index`` row."""
        return FileMetadata(
            file_id=row[0],
            file_path=row[1],
            file_name=row[2],
            file_extension=row[3] or "",
            directory_path=row[4],
            file_size=row[5] or 0,
            created_date=self._parse_datetime(row[6]),
            modified_date=self._parse_datetime(row[7]),
            accessed_date=self._parse_datetime(row[8]),
            file_hash=row[9],
            mime_type=row[10],
            file_permissions=row[11],
            is_hidden=bool(row[12]),
            is_system=bool(row[13]),
            content_summary=row[14],
            metadata_extracted_at=self._parse_datetime(row[15]),
            scan_session_id=row[16],
            folder_id=row[17],
        )

    # ------------------------------------------------------------------
    # Folder configurations
    # ------------------------------------------------------------------

    _FOLDER_COLUMNS = (
        "folder_id, folder_name, description, is_active, created_at, "
        "updated_at, created_by, last_scan_at, scan_status, total_files, "
        "total_size_bytes, configuration_version, metadata_json"
    )

    def create_folder_configuration(self, config: FolderConfiguration) -> bool:
        """
        Create a new folder configuration in the database.

        Args:
            config: FolderConfiguration instance to create

        Returns:
            bool: True if creation was successful
        """
        try:
            values = self._folder_row_values(config)
            with self.get_connection() as conn:
                conn.execute(
                    """
                    INSERT INTO folder_configurations (
                        folder_id, folder_name, description, is_active,
                        created_at, updated_at, created_by, last_scan_at,
                        scan_status, total_files, total_size_bytes,
                        configuration_version, metadata_json
                    ) VALUES (
                        :folder_id, :folder_name, :description, :is_active,
                        :created_at, :updated_at, :created_by, :last_scan_at,
                        :scan_status, :total_files, :total_size_bytes,
                        :configuration_version, :metadata_json
                    )
                """,
                    values,
                )
                conn.commit()

            self.logger.info("Created folder configuration: %s", config.name)
            return True

        except Exception:
            self.logger.exception("Failed to create folder configuration")
            return False

    def _insert_search_parameter(
        self, conn: sqlite3.Connection, folder_id: str, param: SearchParameter
    ) -> None:
        """Insert a search parameter into the database."""
        conn.execute(
            """
            INSERT INTO search_parameters (
                parameter_id, folder_id, parameter_type, parameter_key,
                parameter_value, parameter_operator, is_enabled,
                priority_order, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                param.parameter_id,
                folder_id,
                _parameter_type_to_db(param.parameter_type),
                param.parameter_key,
                param.parameter_value,
                param.parameter_operator.value,
                param.is_enabled,
                param.priority_order,
                param.created_at.isoformat(),
                param.updated_at.isoformat(),
            ),
        )

    def get_folder_configuration(
        self, folder_id: str
    ) -> FolderConfiguration | None:
        """
        Get a folder configuration by ID.

        Args:
            folder_id: ID of the configuration to retrieve

        Returns:
            FolderConfiguration instance or None if not found
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(
                    f"SELECT {self._FOLDER_COLUMNS} FROM folder_configurations"
                    " WHERE folder_id = ?",
                    (folder_id,),
                )
                row = cursor.fetchone()
                if not row:
                    return None
                return self._row_to_folder_configuration(row)

        except Exception:
            self.logger.exception("Failed to get folder configuration")
            return None

    def _get_search_parameters(
        self, conn: sqlite3.Connection, folder_id: str
    ) -> list[SearchParameter]:
        """Get search parameters for a folder configuration."""
        cursor = conn.execute(
            f"SELECT {self._PARAMETER_COLUMNS} FROM search_parameters"
            " WHERE folder_id = ? ORDER BY priority_order, created_at",
            (folder_id,),
        )
        return [self._row_to_search_parameter(row) for row in cursor.fetchall()]

    def update_folder_configuration(self, config: FolderConfiguration) -> bool:
        """
        Update an existing folder configuration.

        Args:
            config: Updated FolderConfiguration instance

        Returns:
            bool: True if update was successful
        """
        try:
            config.modified_at = datetime.now(config.created_at.tzinfo)
            values = self._folder_row_values(config)
            with self.get_connection() as conn:
                cursor = conn.execute(
                    """
                    UPDATE folder_configurations
                    SET folder_name = :folder_name,
                        description = :description,
                        is_active = :is_active,
                        updated_at = :updated_at,
                        last_scan_at = :last_scan_at,
                        scan_status = :scan_status,
                        total_files = :total_files,
                        total_size_bytes = :total_size_bytes,
                        configuration_version = :configuration_version,
                        metadata_json = :metadata_json
                    WHERE folder_id = :folder_id
                """,
                    values,
                )
                conn.commit()

            if cursor.rowcount == 0:
                return False
            self.logger.info("Updated folder configuration: %s", config.name)
            return True

        except Exception:
            self.logger.exception("Failed to update folder configuration")
            return False

    def delete_folder_configuration(self, folder_id: str) -> bool:
        """
        Delete a folder configuration.

        Args:
            folder_id: ID of configuration to delete

        Returns:
            bool: True if deletion was successful
        """
        try:
            with self.get_connection() as conn:
                # Delete configuration (cascades to search parameters)
                cursor = conn.execute(
                    """
                    DELETE FROM folder_configurations WHERE folder_id = ?
                """,
                    (folder_id,),
                )

                conn.commit()

                if cursor.rowcount > 0:
                    self.logger.info(
                        "Deleted folder configuration: %s", folder_id
                    )
                    return True

        except Exception:
            self.logger.exception("Failed to delete folder configuration")

        return False

    def list_folder_configurations(
        self,
        active_only: bool = True,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[FolderConfiguration]:
        """
        List folder configurations.

        Args:
            active_only: If True, only return active configurations
            limit: Optional maximum number of configurations to return
            offset: Number of configurations to skip

        Returns:
            List of FolderConfiguration instances
        """
        try:
            with self.get_connection() as conn:
                query = (
                    f"SELECT {self._FOLDER_COLUMNS} FROM folder_configurations"
                )
                if active_only:
                    query += " WHERE is_active = 1"
                query += " ORDER BY folder_name LIMIT ? OFFSET ?"

                cursor = conn.execute(
                    query, (-1 if limit is None else limit, offset)
                )
                return [
                    self._row_to_folder_configuration(row)
                    for row in cursor.fetchall()
                ]

        except Exception:
            self.logger.exception("Failed to list folder configurations")
            return []

    def get_active_folder_configurations(self) -> list[FolderConfiguration]:
        """Return all active folder configurations."""
        return self.list_folder_configurations(active_only=True)

    def get_folder_configuration_by_path(
        self, path: str
    ) -> FolderConfiguration | None:
        """Return the first configuration whose path matches ``path``."""
        for config in self.list_folder_configurations(active_only=False):
            if config.path == path:
                return config
        return None

    def get_folder_configurations_by_type(
        self, folder_type: str
    ) -> list[FolderConfiguration]:
        """Return configurations whose folder type value matches."""
        return [
            config
            for config in self.list_folder_configurations(active_only=False)
            if config.folder_type.value == folder_type
        ]

    # ------------------------------------------------------------------
    # Search parameters
    # ------------------------------------------------------------------

    _PARAMETER_COLUMNS = (
        "parameter_id, folder_id, parameter_type, parameter_key, "
        "parameter_value, parameter_operator, is_enabled, priority_order, "
        "created_at, updated_at"
    )

    def create_search_parameter(self, param: SearchParameter) -> str | None:
        """Persist a search parameter; returns its ID or ``None``."""
        if not param.folder_id:
            self.logger.error("Search parameter has no folder_id")
            return None
        try:
            with self.get_connection() as conn:
                self._insert_search_parameter(conn, param.folder_id, param)
                conn.commit()
            return param.parameter_id
        except Exception:
            self.logger.exception("Failed to create search parameter")
            return None

    def get_search_parameter(self, parameter_id: str) -> SearchParameter | None:
        """Return a search parameter by ID."""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(
                    f"SELECT {self._PARAMETER_COLUMNS} FROM search_parameters"
                    " WHERE parameter_id = ?",
                    (parameter_id,),
                )
                row = cursor.fetchone()
                return self._row_to_search_parameter(row) if row else None
        except Exception:
            self.logger.exception("Failed to get search parameter")
            return None

    def update_search_parameter(
        self, parameter_id: str, param: SearchParameter
    ) -> bool:
        """Update an existing search parameter."""
        try:
            param.updated_at = local_now()
            with self.get_connection() as conn:
                cursor = conn.execute(
                    """
                    UPDATE search_parameters
                    SET parameter_type = ?, parameter_key = ?,
                        parameter_value = ?, parameter_operator = ?,
                        is_enabled = ?, priority_order = ?, updated_at = ?
                    WHERE parameter_id = ?
                """,
                    (
                        _parameter_type_to_db(param.parameter_type),
                        param.parameter_key,
                        param.parameter_value,
                        param.parameter_operator.value,
                        param.is_enabled,
                        param.priority_order,
                        param.updated_at.isoformat(),
                        parameter_id,
                    ),
                )
                conn.commit()
            return cursor.rowcount > 0
        except Exception:
            self.logger.exception("Failed to update search parameter")
            return False

    def delete_search_parameter(self, parameter_id: str) -> bool:
        """Delete a search parameter by ID."""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(
                    "DELETE FROM search_parameters WHERE parameter_id = ?",
                    (parameter_id,),
                )
                conn.commit()
            return cursor.rowcount > 0
        except Exception:
            self.logger.exception("Failed to delete search parameter")
            return False

    def list_search_parameters(
        self, limit: int | None = None, offset: int = 0
    ) -> list[SearchParameter]:
        """List search parameters."""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(
                    f"SELECT {self._PARAMETER_COLUMNS} FROM search_parameters"
                    " ORDER BY folder_id, priority_order LIMIT ? OFFSET ?",
                    (-1 if limit is None else limit, offset),
                )
                return [
                    self._row_to_search_parameter(row)
                    for row in cursor.fetchall()
                ]
        except Exception:
            self.logger.exception("Failed to list search parameters")
            return []

    def get_search_parameters_by_folder(
        self, folder_id: str
    ) -> list[SearchParameter]:
        """Return the search parameters belonging to a folder."""
        try:
            with self.get_connection() as conn:
                return self._get_search_parameters(conn, folder_id)
        except Exception:
            self.logger.exception("Failed to get search parameters")
            return []

    # ------------------------------------------------------------------
    # File metadata
    # ------------------------------------------------------------------

    _FILE_COLUMNS = (
        "file_id, file_path, file_name, file_extension, directory_path, "
        "file_size, created_date, modified_date, accessed_date, file_hash, "
        "mime_type, file_permissions, is_hidden, is_system, content_summary, "
        "metadata_extracted_at, scan_session_id, folder_id"
    )

    def _file_row_values(
        self, folder_id: str, metadata: FileMetadata
    ) -> tuple[Any, ...]:
        """Map FileMetadata onto ``file_metadata_index`` insert values."""
        if metadata.file_id is None:
            metadata.file_id = str(uuid.uuid4())
        if metadata.metadata_extracted_at is None:
            metadata.metadata_extracted_at = local_now()
        return (
            str(metadata.file_id),
            folder_id,
            metadata.file_path,
            metadata.file_name,
            metadata.file_extension,
            metadata.directory_path,
            metadata.file_size,
            self._isoformat(metadata.created_date),
            self._isoformat(metadata.modified_date),
            self._isoformat(metadata.accessed_date),
            metadata.file_hash,
            metadata.mime_type,
            metadata.file_permissions,
            metadata.is_hidden,
            metadata.is_system,
            metadata.content_summary,
            metadata.metadata_extracted_at.isoformat(),
            metadata.scan_session_id,
        )

    def insert_file_metadata(
        self, folder_id: str, metadata: FileMetadata
    ) -> bool:
        """
        Insert file metadata into the index.

        Args:
            folder_id: ID of the folder configuration
            metadata: FileMetadata instance

        Returns:
            bool: True if insertion was successful
        """
        try:
            values = self._file_row_values(folder_id, metadata)
            with self.get_connection() as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO file_metadata_index (
                        file_id, folder_id, file_path, file_name,
                        file_extension, directory_path, file_size,
                        created_date, modified_date, accessed_date,
                        file_hash, mime_type, file_permissions,
                        is_hidden, is_system, content_summary,
                        metadata_extracted_at, scan_session_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    values,
                )

                conn.commit()
            metadata.folder_id = folder_id
            return True

        except Exception:
            self.logger.exception("Failed to insert file metadata")
            return False

    def _query_file_metadata(
        self, where: str = "", params: tuple[Any, ...] = (), suffix: str = ""
    ) -> list[FileMetadata]:
        """Run a SELECT over ``file_metadata_index`` and map the rows."""
        query = f"SELECT {self._FILE_COLUMNS} FROM file_metadata_index"
        if where:
            query += f" WHERE {where}"
        if suffix:
            query += f" {suffix}"
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(query, params)
                return [
                    self._row_to_file_metadata(row)
                    for row in cursor.fetchall()
                ]
        except Exception:
            self.logger.exception("Failed to query file metadata")
            return []

    def get_file_metadata(self, file_id: str) -> FileMetadata | None:
        """Return file metadata by file ID."""
        results = self._query_file_metadata("file_id = ?", (str(file_id),))
        return results[0] if results else None

    def update_file_metadata(self, file_id: str, metadata: FileMetadata) -> bool:
        """Replace the stored metadata for ``file_id``."""
        existing = self.get_file_metadata(file_id)
        folder_id = metadata.folder_id or (existing.folder_id if existing else None)
        if existing is None or folder_id is None:
            return False
        metadata.file_id = str(file_id)
        return self.insert_file_metadata(folder_id, metadata)

    def delete_file_metadata(self, file_id: str) -> bool:
        """Delete file metadata by file ID."""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(
                    "DELETE FROM file_metadata_index WHERE file_id = ?",
                    (str(file_id),),
                )
                conn.commit()
            return cursor.rowcount > 0
        except Exception:
            self.logger.exception("Failed to delete file metadata")
            return False

    def list_file_metadata(
        self, limit: int | None = None, offset: int = 0
    ) -> list[FileMetadata]:
        """List indexed file metadata."""
        return self._query_file_metadata(
            suffix="ORDER BY file_path LIMIT ? OFFSET ?",
            params=(-1 if limit is None else limit, offset),
        )

    def get_file_metadata_by_folder(self, folder_id: str) -> list[FileMetadata]:
        """Return all indexed files for a folder configuration."""
        return self._query_file_metadata(
            "folder_id = ?", (str(folder_id),), "ORDER BY file_path"
        )

    def search_files_by_pattern(self, pattern: str) -> list[FileMetadata]:
        """Return files whose name contains ``pattern``."""
        return self._query_file_metadata(
            "file_name LIKE ?", (f"%{pattern}%",), "ORDER BY file_name"
        )

    def search_files_by_size_range(
        self, min_size: int, max_size: int
    ) -> list[FileMetadata]:
        """Return files whose size lies in ``[min_size, max_size]``."""
        return self._query_file_metadata(
            "file_size BETWEEN ? AND ?",
            (min_size, max_size),
            "ORDER BY file_size DESC",
        )

    def get_duplicate_files(self) -> list[list[FileMetadata]]:
        """Group indexed files sharing the same (non-null) content hash."""
        files = self._query_file_metadata(
            "file_hash IS NOT NULL AND file_hash IN ("
            "SELECT file_hash FROM file_metadata_index "
            "WHERE file_hash IS NOT NULL "
            "GROUP BY file_hash HAVING COUNT(*) > 1)",
            suffix="ORDER BY file_hash, file_path",
        )
        groups: dict[str, list[FileMetadata]] = {}
        for item in files:
            groups.setdefault(item.file_hash or "", []).append(item)
        return list(groups.values())

    def search_files(
        self, folder_id: str, search_criteria: dict[str, Any] | None = None
    ) -> list[FileMetadata]:
        """
        Search for files in a folder configuration.

        Args:
            folder_id: ID of the folder configuration
            search_criteria: Optional search criteria

        Returns:
            List of FileMetadata instances
        """
        where = "folder_id = ?"
        params: list[Any] = [folder_id]

        # Add search criteria if provided
        if search_criteria:
            if "file_extension" in search_criteria:
                where += " AND file_extension = ?"
                params.append(search_criteria["file_extension"])

            if "min_size" in search_criteria:
                where += " AND file_size >= ?"
                params.append(search_criteria["min_size"])

            if "max_size" in search_criteria:
                where += " AND file_size <= ?"
                params.append(search_criteria["max_size"])

            if "name_pattern" in search_criteria:
                where += " AND file_name LIKE ?"
                params.append(f"%{search_criteria['name_pattern']}%")

        return self._query_file_metadata(
            where, tuple(params), "ORDER BY modified_date DESC"
        )

    # ------------------------------------------------------------------
    # Health / metrics
    # ------------------------------------------------------------------

    def check_database_health(self) -> dict[str, Any]:
        """Return a small health report for the Advanced Folders tables."""
        health: dict[str, Any] = {
            "available": self.rfu_db is not None,
            "healthy": False,
            "tables": {},
        }
        if self.rfu_db is None:
            return health
        try:
            with self.get_connection() as conn:
                for table in (
                    "folder_configurations",
                    "search_parameters",
                    "file_metadata_index",
                ):
                    row = conn.execute(
                        f"SELECT COUNT(*) FROM {table}"
                    ).fetchone()
                    health["tables"][table] = row[0] if row else 0
            health["healthy"] = True
        except Exception as exc:
            self.logger.exception("Database health check failed")
            health["error"] = str(exc)
        return health

    def get_performance_metrics(
        self, folder_id: str | None = None, operation_type: str | None = None
    ) -> list[dict[str, Any]]:
        """
        Get performance metrics.

        Args:
            folder_id: Optional folder ID to filter by
            operation_type: Optional operation type to filter by

        Returns:
            List of performance metric dictionaries
        """
        try:
            with self.get_connection() as conn:
                query = """
                    SELECT metric_id, folder_id, operation_type,
                           execution_time_ms, files_processed,
                           bytes_processed, memory_usage_mb,
                           cpu_usage_percent, disk_io_operations,
                           operation_status, error_message,
                           recorded_at, session_id, metadata_json
                    FROM performance_metrics
                    WHERE 1=1
                """
                params: list[Any] = []

                if folder_id:
                    query += " AND folder_id = ?"
                    params.append(folder_id)

                if operation_type:
                    query += " AND operation_type = ?"
                    params.append(operation_type)

                query += " ORDER BY recorded_at DESC LIMIT 100"

                cursor = conn.execute(query, params)

                metrics = []
                for row in cursor.fetchall():
                    metric = {
                        "metric_id": row[0],
                        "folder_id": row[1],
                        "operation_type": row[2],
                        "execution_time_ms": row[3],
                        "files_processed": row[4],
                        "bytes_processed": row[5],
                        "memory_usage_mb": row[6],
                        "cpu_usage_percent": row[7],
                        "disk_io_operations": row[8],
                        "operation_status": row[9],
                        "error_message": row[10],
                        "recorded_at": self._parse_datetime(row[11]),
                        "session_id": row[12],
                        "metadata": self._parse_metadata_json(row[13]),
                    }
                    metrics.append(metric)

                return metrics

        except Exception:
            self.logger.exception('Failed to get performance metrics')
            return []

    def record_performance_metric(
        self,
        folder_id: str,
        operation_type: str,
        execution_time_ms: int,
        **kwargs,
    ) -> bool:
        """
        Record a performance metric.

        Args:
            folder_id: ID of folder configuration
            operation_type: Type of operation
            execution_time_ms: Execution time in milliseconds
            **kwargs: Additional metric data

        Returns:
            bool: True if recording was successful
        """
        try:
            with self.get_connection() as conn:
                metric_id = str(uuid.uuid4())

                conn.execute(
                    """
                    INSERT INTO performance_metrics (
                        metric_id, folder_id, operation_type,
                        execution_time_ms, files_processed,
                        bytes_processed, memory_usage_mb,
                        cpu_usage_percent, disk_io_operations,
                        operation_status, error_message,
                        recorded_at, session_id, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        metric_id,
                        folder_id,
                        operation_type,
                        execution_time_ms,
                        kwargs.get("files_processed", 0),
                        kwargs.get("bytes_processed", 0),
                        kwargs.get("memory_usage_mb", 0),
                        kwargs.get("cpu_usage_percent", 0.0),
                        kwargs.get("disk_io_operations", 0),
                        kwargs.get("operation_status", "completed"),
                        kwargs.get("error_message"),
                        local_now().isoformat(),
                        self.session_id,
                        json.dumps(kwargs.get("metadata", {}), default=str),
                    ),
                )

                conn.commit()
                return True

        except Exception:
            self.logger.exception('Failed to record performance metric')
            return False
