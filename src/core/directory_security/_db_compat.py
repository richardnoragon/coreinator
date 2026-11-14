"""Database access helpers shared by the directory-security modules.

The directory-security components were written against a cursor-style API
(``fetch_one``/``fetch_all`` returning positional rows and ``execute_query``
returning a cursor).  The application's :class:`DatabaseManager` instead
exposes ``execute_query`` (returning a list of dict rows, read-only) and
``execute_update`` (committing writes).  These helpers accept either shape so
the security components work against the real manager as well as the
cursor-style test doubles.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

Row = Sequence[Any]


def _as_row(row: Any) -> Row:
    if isinstance(row, dict):
        return tuple(row.values())
    return tuple(row)


def fetch_one(db: Any, query: str, params: tuple[Any, ...] = ()) -> Row | None:
    """Return the first result row as a positional sequence, or ``None``."""
    fetch = getattr(db, "fetch_one", None)
    if callable(fetch):
        row = fetch(query, params)
        return None if row is None else _as_row(row)
    rows = db.execute_query(query, params)
    if not rows:
        return None
    return _as_row(rows[0])


def fetch_all(db: Any, query: str, params: tuple[Any, ...] = ()) -> list[Row]:
    """Return all result rows as positional sequences."""
    fetch = getattr(db, "fetch_all", None)
    rows = fetch(query, params) if callable(fetch) else db.execute_query(query, params)
    return [_as_row(row) for row in rows or ()]


def execute_write(db: Any, query: str, params: tuple[Any, ...] = ()) -> int:
    """Run a mutating statement (committed when supported); return rows affected."""
    update = getattr(db, "execute_update", None)
    if callable(update):
        return int(update(query, params) or 0)
    result = db.execute_query(query, params)
    rowcount = getattr(result, "rowcount", 0)
    return rowcount if isinstance(rowcount, int) and rowcount > 0 else 0
