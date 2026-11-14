"""
Database models and data classes for coreinator.

This module defines data models for all database tables to ensure
type safety and consistent data handling.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class AppSetting:
    """Model for application settings."""

    id: int | None = None
    section: str = ""
    key: str = ""
    value: str = ""
    value_type: str = "string"
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for database storage."""
        return {
            "section": self.section,
            "key": self.key,
            "value": self.value,
            "value_type": self.value_type,
            "created_at": (
                self.created_at.isoformat() if self.created_at else None
            ),
            "updated_at": (
                self.updated_at.isoformat() if self.updated_at else None
            ),
        }


@dataclass
class FileHistory:
    """Model for file history tracking."""

    id: int | None = None
    file_path: str = ""
    file_name: str = ""
    file_size: int | None = None
    file_type: str | None = None
    directory_path: str = ""
    access_count: int = 1
    last_accessed: datetime | None = None
    first_accessed: datetime | None = None
    tool_name: str | None = None
    operation_type: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for database storage."""
        return {
            "file_path": self.file_path,
            "file_name": self.file_name,
            "file_size": self.file_size,
            "file_type": self.file_type,
            "directory_path": self.directory_path,
            "access_count": self.access_count,
            "last_accessed": (
                self.last_accessed.isoformat() if self.last_accessed else None
            ),
            "first_accessed": (
                self.first_accessed.isoformat()
                if self.first_accessed
                else None
            ),
            "tool_name": self.tool_name,
            "operation_type": self.operation_type,
            "metadata": json.dumps(self.metadata) if self.metadata else None,
        }


@dataclass
class DirectoryHistory:
    """Model for directory history tracking."""

    id: int | None = None
    directory_path: str = ""
    access_count: int = 1
    last_accessed: datetime | None = None
    first_accessed: datetime | None = None
    is_favorite: bool = False
    tool_name: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for database storage."""
        return {
            "directory_path": self.directory_path,
            "access_count": self.access_count,
            "last_accessed": (
                self.last_accessed.isoformat() if self.last_accessed else None
            ),
            "first_accessed": (
                self.first_accessed.isoformat()
                if self.first_accessed
                else None
            ),
            "is_favorite": self.is_favorite,
            "tool_name": self.tool_name,
            "metadata": json.dumps(self.metadata) if self.metadata else None,
        }


@dataclass
class AppLog:
    """Model for application logging."""

    id: int | None = None
    timestamp: datetime | None = None
    level: str = ""
    logger_name: str = ""
    message: str = ""
    module: str | None = None
    function: str | None = None
    line_number: int | None = None
    tool_name: str | None = None
    session_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for database storage."""
        return {
            "timestamp": (
                self.timestamp.isoformat() if self.timestamp else None
            ),
            "level": self.level,
            "logger_name": self.logger_name,
            "message": self.message,
            "module": self.module,
            "function": self.function,
            "line_number": self.line_number,
            "tool_name": self.tool_name,
            "session_id": self.session_id,
            "metadata": json.dumps(self.metadata) if self.metadata else None,
        }


@dataclass
class ToolUsage:
    """Model for tool usage statistics."""

    id: int | None = None
    tool_name: str = ""
    operation_type: str | None = None
    usage_count: int = 1
    last_used: datetime | None = None
    first_used: datetime | None = None
    success_count: int = 0
    error_count: int = 0
    total_execution_time_ms: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for database storage."""
        return {
            "tool_name": self.tool_name,
            "operation_type": self.operation_type,
            "usage_count": self.usage_count,
            "last_used": (
                self.last_used.isoformat() if self.last_used else None
            ),
            "first_used": (
                self.first_used.isoformat() if self.first_used else None
            ),
            "success_count": self.success_count,
            "error_count": self.error_count,
            "total_execution_time_ms": self.total_execution_time_ms,
            "metadata": json.dumps(self.metadata) if self.metadata else None,
        }


@dataclass
class UserPreference:
    """Model for user preferences."""

    id: int | None = None
    user_id: str = "default"
    preference_category: str = ""
    preference_key: str = ""
    preference_value: str = ""
    value_type: str = "string"
    is_encrypted: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for database storage."""
        return {
            "user_id": self.user_id,
            "preference_category": self.preference_category,
            "preference_key": self.preference_key,
            "preference_value": self.preference_value,
            "value_type": self.value_type,
            "is_encrypted": self.is_encrypted,
            "created_at": (
                self.created_at.isoformat() if self.created_at else None
            ),
            "updated_at": (
                self.updated_at.isoformat() if self.updated_at else None
            ),
        }
