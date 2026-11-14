"""Compatibility shim for legacy ``src.core.database.database_manager`` imports."""

from src.database.database_manager import *

__all__ = [
    "DatabaseConnectionError",
    "DatabaseError",
    "DatabaseManager",
    "DatabaseQueryError",
    "DatabaseUpdateError",
    "get_database_manager",
]
