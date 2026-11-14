"""Rollback support for the database migration system."""

from __future__ import annotations

import logging
import sqlite3
import time
import uuid
from datetime import datetime
from dataclasses import dataclass
from typing import Dict, List, Type

from .migration_base import MigrationBase, RollbackResult


@dataclass(slots=True)
class RollbackPoint:
    """Description of a rollback checkpoint."""

    backup_id: str
    migration_version: str
    created_at: str


class RollbackManager:
    """Manage rollback checkpoints and execute reverse migrations."""

    def __init__(self, database_manager):
        self.db_manager = database_manager
        self.logger = logging.getLogger("RFU.RollbackManager")

    def create_rollback_point(self, migration_version: str) -> RollbackPoint:
        """Create a lightweight rollback checkpoint record."""

        backup_id = f"rollback-{migration_version}-{uuid.uuid4().hex[:8]}"
        created_at = datetime.now().isoformat(timespec="seconds")
        return RollbackPoint(
            backup_id=backup_id,
            migration_version=migration_version,
            created_at=created_at,
        )

    def execute_rollback(self, target_version: str) -> RollbackResult:
        """Roll back applied migrations until the target version is reached."""

        start_time = time.perf_counter()
        rolled_back: List[str] = []

        try:
            available = self._discover_migrations()
            applied_versions = self._get_applied_versions()

            for version in sorted(applied_versions, reverse=True):
                if version <= target_version:
                    continue

                migration_class = available.get(version)
                if migration_class is None:
                    raise RuntimeError(
                        f"Rollback target {version!r} is not available"
                    )

                migration = migration_class()
                with self.db_manager.get_connection() as conn:
                    migration.down(conn)
                    conn.execute(
                        """
                        UPDATE migration_history
                        SET status = 'rolled_back'
                        WHERE version = ?
                        """,
                        (version,),
                    )
                    conn.commit()

                rolled_back.append(version)

            execution_time_ms = int((time.perf_counter() - start_time) * 1000)
            return RollbackResult(
                success=True,
                target_version=target_version,
                migrations_rolled_back=rolled_back,
                execution_time_ms=execution_time_ms,
                backup_restored=False,
            )
        except (RuntimeError, sqlite3.Error, TypeError, ValueError) as error:
            execution_time_ms = int((time.perf_counter() - start_time) * 1000)
            self.logger.error(
                "Rollback failed for %s: %s",
                target_version,
                error,
            )
            return RollbackResult(
                success=False,
                target_version=target_version,
                migrations_rolled_back=rolled_back,
                execution_time_ms=execution_time_ms,
                backup_restored=False,
                error=str(error),
            )

    def _discover_migrations(self) -> Dict[str, Type[MigrationBase]]:
        from .migrations import (
            Migration001InitialSchema,
            Migration002AddEncryptionSupport,
        )

        migrations: Dict[str, Type[MigrationBase]] = {}
        for migration_class in (
            Migration001InitialSchema,
            Migration002AddEncryptionSupport,
        ):
            migrations[migration_class().metadata.version] = migration_class
        return migrations

    def _get_applied_versions(self) -> List[str]:
        rows = self.db_manager.execute_query(
            """
            SELECT version
            FROM migration_history
            WHERE status = 'applied'
            ORDER BY applied_at
            """
        )
        return [row["version"] for row in rows]
