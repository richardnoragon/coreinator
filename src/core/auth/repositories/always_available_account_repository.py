"""Compatibility repository for always-available account status."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any


@dataclass(slots=True)
class AlwaysAvailableAccountStatus:
    username: str
    cooldown_duration_minutes: int
    auto_unblock_enabled: bool
    last_cooldown_started_at: datetime | None
    cooldown_count: int

    def is_in_cooldown(self, when: datetime) -> bool:
        if self.last_cooldown_started_at is None:
            return False
        started = self.last_cooldown_started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        moment = when
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        cooldown_end = started + timedelta(
            minutes=self.cooldown_duration_minutes
        )
        return moment < cooldown_end


class AlwaysAvailableAccountRepository:
    """Return always-available account status using the auth user table."""

    COOLDOWN_MINUTES = 15

    def __init__(self, *, db_connection: sqlite3.Connection) -> None:
        self._conn = db_connection

    def get_all(self) -> list[AlwaysAvailableAccountStatus]:
        rows = self._conn.execute(
            """
            SELECT username, blocked_at, login_attempts
            FROM user_accounts
            WHERE is_always_available = 1
            ORDER BY username
            """
        ).fetchall()
        accounts: list[AlwaysAvailableAccountStatus] = []
        for row in rows or []:
            blocked_at = self._row_value(row, "blocked_at")
            last_cooldown_started_at = None
            if blocked_at:
                try:
                    last_cooldown_started_at = datetime.fromisoformat(
                        blocked_at
                    )
                except ValueError:
                    last_cooldown_started_at = None
            accounts.append(
                AlwaysAvailableAccountStatus(
                    username=row["username"],
                    cooldown_duration_minutes=self.COOLDOWN_MINUTES,
                    auto_unblock_enabled=True,
                    last_cooldown_started_at=last_cooldown_started_at,
                    cooldown_count=int(row["login_attempts"] or 0),
                )
            )
        return accounts

    @staticmethod
    def _row_value(row: sqlite3.Row, key: str) -> Any:
        try:
            return row[key]
        except IndexError:
            return None
