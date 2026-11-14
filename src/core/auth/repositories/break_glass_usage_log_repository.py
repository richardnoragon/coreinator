"""Compatibility repository for break-glass usage history."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any


@dataclass(slots=True)
class BreakGlassUsageLogEntry:
    session_id: str
    username: str
    justification: str
    started_at: datetime | None
    ended_at: datetime | None
    is_active: bool
    action_count: int


class BreakGlassUsageLogRepository:
    """Expose break-glass usage rows from the auth database."""

    def __init__(self, *, db_connection: sqlite3.Connection) -> None:
        self._conn = db_connection

    def get_recent_sessions(
        self,
        *,
        hours: int = 168,
        limit: int = 50,
    ) -> list[BreakGlassUsageLogEntry]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=max(1, hours))
        rows = self._conn.execute(
            """
            SELECT *
            FROM break_glass_usage_log
            WHERE login_timestamp >= ?
            ORDER BY login_timestamp DESC
            LIMIT ?
            """,
            (cutoff.isoformat(timespec="seconds"), max(1, limit)),
        ).fetchall()

        return [self._entry_from_row(row) for row in rows or []]

    def _entry_from_row(self, row: sqlite3.Row) -> BreakGlassUsageLogEntry:
        started_at = self._parse_iso(self._row_value(row, "login_timestamp"))
        ended_at = self._parse_iso(self._row_value(row, "logout_timestamp"))
        action_count = self._count_actions(
            self._row_value(row, "actions_performed")
        )
        return BreakGlassUsageLogEntry(
            session_id=str(row["session_id"]),
            username=row["account_username"],
            justification=row["justification"],
            started_at=started_at,
            ended_at=ended_at,
            is_active=ended_at is None,
            action_count=action_count,
        )

    @staticmethod
    def _parse_iso(value: str | None) -> datetime | None:
        if not value:
            return None
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None

    @staticmethod
    def _count_actions(value: str | None) -> int:
        if not value:
            return 0
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return 0
        return len(parsed) if isinstance(parsed, list) else 0

    @staticmethod
    def _row_value(row: sqlite3.Row, key: str) -> Any:
        try:
            return row[key]
        except IndexError:
            return None
