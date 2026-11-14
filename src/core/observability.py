"""Shared observability contract for errors, tool events, and operational telemetry."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

_module_logger = logging.getLogger(__name__)


@dataclass
class ObservabilityRecord:
    """Structured observability payload."""

    record_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    type: str = "event"
    component: str = "unknown"
    operation: str = "unknown"
    status: str = "info"
    message: str = ""
    tool_name: str | None = None
    file_path: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    occurred_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "type": self.type,
            "component": self.component,
            "operation": self.operation,
            "status": self.status,
            "message": self.message,
            "tool_name": self.tool_name,
            "file_path": self.file_path,
            "metadata": self.metadata,
            "occurred_at": self.occurred_at,
        }


class ObservabilityService:
    """Consolidated event emitter for GUI, service, and background diagnostics."""

    def __init__(self, logger: logging.Logger | None = None, audit_trail: Any | None = None):
        self.logger = logger or logging.getLogger("RFU.Observability")
        self.audit_trail = audit_trail

    def _emit(self, record: ObservabilityRecord) -> dict[str, Any]:
        payload = record.to_dict()
        try:
            self.logger.log(self._level_for_status(record.status), "%s", payload)
        except Exception:  # telemetry must never break the caller
            _module_logger.debug("Observability log emit failed", exc_info=True)
        if self.audit_trail is not None and hasattr(self.audit_trail, "log_event"):
            try:
                self.audit_trail.log_event(
                    event_type=record.type,
                    operation=record.operation,
                    status=record.status,
                    component=record.component,
                    resource=record.file_path,
                    tool_name=record.tool_name,
                    metadata=record.metadata,
                )
            except Exception:  # telemetry must never break the caller
                _module_logger.debug("Observability audit emit failed", exc_info=True)
        return payload

    @staticmethod
    def _level_for_status(status: str) -> int:
        status_key = (status or "info").lower()
        if status_key in {"error", "failed", "failure", "denied"}:
            return logging.ERROR
        if status_key in {"warning", "warn", "partial"}:
            return logging.WARNING
        return logging.INFO

    def record_error(
        self,
        *,
        component: str,
        operation: str,
        message: str,
        exception: Exception | None = None,
        metadata: Mapping[str, Any] | None = None,
        tool_name: str | None = None,
        file_path: str | None = None,
    ) -> dict[str, Any]:
        payload = dict(metadata or {})
        if exception is not None:
            payload.setdefault("exception_type", type(exception).__name__)
            payload.setdefault("exception_message", str(exception))
        record = ObservabilityRecord(
            type="error",
            component=component,
            operation=operation,
            status="error",
            message=message,
            tool_name=tool_name,
            file_path=file_path,
            metadata=payload,
        )
        return self._emit(record)

    def record_warning(
        self,
        *,
        component: str,
        operation: str,
        message: str,
        metadata: Mapping[str, Any] | None = None,
        tool_name: str | None = None,
        file_path: str | None = None,
    ) -> dict[str, Any]:
        record = ObservabilityRecord(
            type="warning",
            component=component,
            operation=operation,
            status="warning",
            message=message,
            tool_name=tool_name,
            file_path=file_path,
            metadata=dict(metadata or {}),
        )
        return self._emit(record)

    def record_info(
        self,
        *,
        component: str,
        operation: str,
        message: str,
        metadata: Mapping[str, Any] | None = None,
        tool_name: str | None = None,
        file_path: str | None = None,
    ) -> dict[str, Any]:
        record = ObservabilityRecord(
            type="info",
            component=component,
            operation=operation,
            status="info",
            message=message,
            tool_name=tool_name,
            file_path=file_path,
            metadata=dict(metadata or {}),
        )
        return self._emit(record)

    def log_tool_event(
        self,
        tool_name: str,
        *,
        status: str,
        operation: str,
        details: str,
        metadata: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        record = ObservabilityRecord(
            type="tool_event",
            component="tool",
            operation=operation,
            status=status,
            message=details,
            tool_name=tool_name,
            metadata=dict(metadata or {}),
        )
        return self._emit(record)
