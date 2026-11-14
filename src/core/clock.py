"""Wall-clock helpers that make the project's timestamp contract explicit.

coreinator has always stored and compared *naive local* timestamps: audit
records, configuration backups, report headers, lockout windows and cache
expiry all use ``datetime.now()`` / ``datetime.fromtimestamp()`` values with no
``tzinfo``. Mixing those values with timezone-aware ones raises ``TypeError``
at comparison time, so the contract cannot be changed one call site at a time.

These helpers keep the established naive-local behaviour, but derive it from an
aware clock reading so that every legacy call site is routed through a single,
documented place. A future migration to aware timestamps only has to change
this module (plus the persisted-data readers).

Use :func:`aware_now` for new code that does not interact with the legacy
naive values (for example display-only strings that include an offset).
"""

from __future__ import annotations

import time
from datetime import date, datetime, timezone, tzinfo

__all__ = [
    "aware_now",
    "local_date_fromtimestamp",
    "local_fromtimestamp",
    "local_now",
    "local_strptime",
    "local_timestamp",
    "local_today",
    "monotonic",
    "utc_now_naive",
]


def aware_now(tz: tzinfo | None = None) -> datetime:
    """Return the current time as an aware datetime (local zone by default)."""

    if tz is not None:
        return datetime.now(tz)
    return datetime.now(timezone.utc).astimezone()


def local_now() -> datetime:
    """Return the current naive local wall-clock time (legacy contract).

    Equivalent to ``datetime.now()``.
    """

    return aware_now().replace(tzinfo=None)


def local_today() -> date:
    """Return today's local date. Equivalent to ``date.today()``."""

    return local_now().date()


def local_fromtimestamp(timestamp: float) -> datetime:
    """Convert a POSIX timestamp to naive local time (legacy contract).

    Equivalent to ``datetime.fromtimestamp(timestamp)``.
    """

    return datetime.fromtimestamp(timestamp, tz=timezone.utc).astimezone().replace(tzinfo=None)


def local_date_fromtimestamp(timestamp: float) -> date:
    """Convert a POSIX timestamp to a local date. Equivalent to ``date.fromtimestamp``."""

    return local_fromtimestamp(timestamp).date()


def local_strptime(text: str, fmt: str) -> datetime:
    """Parse ``text`` as a naive local time. Equivalent to ``datetime.strptime``."""

    parsed = datetime.strptime(text, fmt)  # noqa: DTZ007 - naive local by contract (module doc)
    return parsed.replace(tzinfo=None)


def local_timestamp(fmt: str = "%Y%m%d_%H%M%S") -> str:
    """Return the current local time formatted with ``fmt`` (filenames, labels)."""

    return aware_now().strftime(fmt)


def utc_now_naive() -> datetime:
    """Return the current naive UTC time. Equivalent to ``datetime.utcnow()``."""

    return datetime.now(timezone.utc).replace(tzinfo=None)


def monotonic() -> float:
    """Return a monotonic clock reading for measuring elapsed time."""

    return time.monotonic()
