"""Legacy folder-model compatibility definitions.

Several integration components import model classes from
``advanced_folders.core.folder_models``. The canonical model modules changed,
so this file provides a stable compatibility layer.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from src.core.clock import local_now

from ..validation.validator_framework import ValidationResult


@dataclass
class SearchFilter:
    """Simple search-filter container for legacy imports."""

    field: str = ""
    operator: str = "="
    value: Any = None


class ParameterType(str, Enum):
    """Legacy parameter type enum for DB serialization/deserialization."""

    NAME = "name"
    CONTENT = "content"
    EXTENSION = "extension"
    PATH = "path"
    SIZE = "size"
    DATE_MODIFIED = "date_modified"


class ParameterOperator(str, Enum):
    """Legacy operator enum for query persistence compatibility."""

    EQUALS = "equals"
    CONTAINS = "contains"
    STARTS_WITH = "starts_with"
    ENDS_WITH = "ends_with"
    GREATER_THAN = "greater_than"
    LESS_THAN = "less_than"


@dataclass
class SearchParameter:
    """Generic search parameter model used by legacy integration code."""

    query: str = ""
    filters: dict[str, Any] = field(default_factory=dict)
    sort_by: str | None = None
    sort_order: str = "asc"
    limit: int | None = None
    offset: int = 0
    parameter_type: ParameterType = ParameterType.NAME
    parameter_operator: ParameterOperator = ParameterOperator.CONTAINS
    # Persistence fields used by ``AdvancedFoldersDBManager``.
    parameter_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    folder_id: str | None = None
    parameter_key: str = ""
    parameter_value: str = ""
    is_enabled: bool = True
    priority_order: int = 0
    created_at: datetime = field(default_factory=local_now)
    updated_at: datetime = field(default_factory=local_now)

    def __post_init__(self) -> None:
        # Legacy callers may pass ``None`` explicitly; normalise to defaults.
        if self.parameter_type is None:
            self.parameter_type = ParameterType.NAME
        if self.parameter_operator is None:
            self.parameter_operator = ParameterOperator.CONTAINS


class ScanStatus(str, Enum):
    """Legacy scan status enum used by database integration code."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class FileMetadata:
    """Flexible file metadata model used by legacy and modern call sites."""

    file_id: int | str | None = None
    file_path: str = ""
    file_name: str = ""
    file_extension: str = ""
    directory_path: str = ""
    file_size: int = 0
    created_date: Any | None = None
    modified_date: Any | None = None
    accessed_date: Any | None = None
    file_hash: str | None = None
    mime_type: str | None = None
    file_permissions: str | None = None
    is_hidden: bool = False
    is_system: bool = False
    content_summary: str | None = None
    metadata_extracted_at: datetime | None = None
    scan_session_id: str | None = None
    folder_id: str | None = None


class ConfigurationManager:
    """Minimal in-memory configuration manager compatibility class."""

    def __init__(self):
        self._settings: dict[str, Any] = {}

    def get(self, key: str, default: Any = None) -> Any:
        return self._settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._settings[key] = value

    def as_dict(self) -> dict[str, Any]:
        return dict(self._settings)


__all__ = [
    "ConfigurationManager",
    "FileMetadata",
    "ParameterOperator",
    "ParameterType",
    "ScanStatus",
    "SearchFilter",
    "SearchParameter",
    "ValidationResult",
]
