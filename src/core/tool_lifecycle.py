"""Shared tool lifecycle helpers for hub launch and registration flows."""

from __future__ import annotations

import importlib
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, cast

from .audit_trail import AuditTrailService, get_audit_trail
from .tool_manifest import ToolManifestEntry, ToolManifestRegistry


@dataclass(frozen=True)
class ToolLaunchRequest:
    """Resolved request for launching a tool."""

    tool_name: str
    module_name: str
    class_name: str
    manifest: ToolManifestEntry | None = None


@dataclass
class ToolRuntimeRecord:
    """Lifecycle snapshot for a registered tool instance."""

    tool_name: str
    tool_instance: Any
    status: str = "registered"
    last_activity: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    progress: int = 0
    current_operation: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "tool_class_name": type(self.tool_instance).__name__,
            "status": self.status,
            "last_activity": self.last_activity.isoformat(),
            "progress": self.progress,
            "current_operation": self.current_operation,
        }


def resolve_tool_launch_request(
    tool_name: str,
    module_name: str | None = None,
    class_name: str | None = None,
) -> ToolLaunchRequest | None:
    """Resolve a launch request using explicit args or the manifest registry."""

    manifest = ToolManifestRegistry.lookup(tool_name)
    if manifest:
        return ToolLaunchRequest(
            tool_name=tool_name,
            module_name=manifest.module_path,
            class_name=manifest.class_name,
            manifest=manifest,
        )

    if module_name and class_name:
        return ToolLaunchRequest(
            tool_name=tool_name,
            module_name=module_name,
            class_name=class_name,
        )

    return None


def resolve_tool_class(
    module_name: str,
    class_name: str,
) -> type[Any] | None:
    """Import a tool class using the standard coreinator import path strategy."""

    import_strategies = [
        lambda: _import_direct(module_name, class_name),
        lambda: _import_direct(
            module_name if module_name.startswith("src.") else f"src.{module_name}",
            class_name,
        ),
        lambda: _import_absolute(module_name, class_name),
    ]

    for strategy in import_strategies:
        try:
            tool_class = strategy()
            if tool_class:
                return tool_class
        except Exception as exc:
            logging.getLogger(__name__).debug(
                "Failed to import tool class '%s' via '%s': %s",
                class_name,
                module_name,
                exc,
                exc_info=True,
            )
            continue

    return None


class ToolUnavailableError(ImportError):
    """A registered tool's entry point cannot be imported in this environment.

    Raised inside the launch operation so telemetry records a failed launch;
    the hub-facing launch helper converts it into a ``False`` return value so
    a missing optional dependency degrades gracefully instead of crashing.
    """

    def __init__(self, tool_id: str, reason: str) -> None:
        super().__init__(f"Tool '{tool_id}' is unavailable: {reason}")
        self.tool_id = tool_id
        self.reason = reason


def describe_tool_import_failure(module_name: str, class_name: str) -> str:
    """Explain why :func:`resolve_tool_class` could not load a tool.

    The resolver deliberately swallows import errors (optional integrations
    must not break discovery); this helper recovers a human-readable reason
    for logs and user-facing status messages, e.g. the missing dependency.
    """

    candidates = [module_name]
    if not module_name.startswith("src."):
        candidates.append(f"src.{module_name}")
    last_error = "module not found"
    for candidate in candidates:
        try:
            module = importlib.import_module(candidate)
        except ModuleNotFoundError as exc:
            missing = getattr(exc, "name", None)
            if missing and not candidate.startswith(missing):
                return f"missing dependency '{missing}'"
            last_error = f"module '{candidate}' not found"
        except Exception as exc:  # any import-time failure is a diagnosable reason
            logging.getLogger(__name__).debug(
                "Import of %s failed", candidate, exc_info=True
            )
            return f"{type(exc).__name__} while importing '{candidate}': {exc}"
        else:
            if not hasattr(module, class_name):
                return f"'{candidate}' has no attribute '{class_name}'"
            return "entry point imported successfully"
    return last_error


def _import_direct(module_name: str, class_name: str) -> type[Any] | None:
    try:
        module = __import__(module_name, fromlist=[class_name])
        if hasattr(module, class_name):
            return cast(type[Any], getattr(module, class_name))
        return None
    except (ImportError, AttributeError):
        return None


def _import_absolute(module_name: str, class_name: str) -> type[Any] | None:
    try:
        module = importlib.import_module(module_name)
        if hasattr(module, class_name):
            return cast(type[Any], getattr(module, class_name))
        return None
    except (ImportError, AttributeError):
        return None


class ToolRuntimeTracker:
    """Instance-scoped lifecycle tracker for registered tool windows."""

    def __init__(
        self,
        logger: logging.Logger | None = None,
        audit_trail: AuditTrailService | None = None,
    ) -> None:
        self._logger = logger or logging.getLogger(__name__)
        self._audit_trail = audit_trail or get_audit_trail()
        self._records: dict[str, ToolRuntimeRecord] = {}

    def register(
        self,
        tool_name: str,
        tool_instance: Any,
        *,
        actor: str | None = None,
        session_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ToolRuntimeRecord:
        record = self._records.get(tool_name)
        if record is None:
            record = ToolRuntimeRecord(tool_name=tool_name, tool_instance=tool_instance)
            self._records[tool_name] = record
        else:
            record.tool_instance = tool_instance
            record.status = "registered"
            record.last_activity = datetime.now(timezone.utc)

        self._emit_audit_event(
            tool_name,
            operation="tool_registered",
            status="success",
            actor=actor,
            session_id=session_id,
            metadata={
                "class_name": type(tool_instance).__name__,
                **(metadata or {}),
            },
        )
        return record

    def unregister(
        self,
        tool_name: str,
        *,
        actor: str | None = None,
        session_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ToolRuntimeRecord | None:
        removed = self._records.pop(tool_name, None)
        if removed is not None:
            self._emit_audit_event(
                tool_name,
                operation="tool_unregistered",
                status="success",
                actor=actor,
                session_id=session_id,
                metadata=metadata,
            )
        return removed

    def update_progress(
        self,
        tool_name: str,
        percentage: int,
        message: str = "",
        *,
        actor: str | None = None,
        session_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ToolRuntimeRecord | None:
        record = self._records.get(tool_name)
        if record is None:
            return None

        record.progress = percentage
        record.current_operation = message
        record.last_activity = datetime.now(timezone.utc)
        record.status = "complete" if percentage >= 100 else "in_progress"
        self._emit_audit_event(
            tool_name,
            operation="tool_progress_updated",
            status=record.status,
            actor=actor,
            session_id=session_id,
            metadata={
                "progress": percentage,
                "current_operation": message,
                **(metadata or {}),
            },
        )
        return record

    def update_status(
        self,
        tool_name: str,
        status: str,
        *,
        actor: str | None = None,
        session_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ToolRuntimeRecord | None:
        """Record a tool state change without changing operation progress."""
        record = self._records.get(tool_name)
        if record is None:
            return None
        record.status = status
        record.last_activity = datetime.now(timezone.utc)
        self._emit_audit_event(
            tool_name, operation="tool_status_updated", status=status,
            actor=actor, session_id=session_id, metadata=metadata,
        )
        return record

    def snapshot(self, tool_name: str) -> dict[str, Any] | None:
        record = self._records.get(tool_name)
        if record is None:
            return None
        return record.as_dict()

    def clear(self) -> None:
        self._records.clear()

    def _emit_audit_event(
        self,
        tool_name: str,
        *,
        operation: str,
        status: str,
        actor: str | None = None,
        session_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        manifest = ToolManifestRegistry.lookup(tool_name)
        category = manifest.category if manifest else "unknown"
        normalized_status = "success" if status in {"registered", "in_progress", "complete"} else status

        payload = {
            "category": category,
            "tool_id": manifest.tool_id if manifest else None,
        }
        if metadata:
            payload.update(metadata)

        if category in {"file_management", "file_operations", "metadata", "pdf"}:
            self._audit_trail.log_file_operation(
                operation,
                status=normalized_status,
                actor=actor,
                session_id=session_id,
                tool_name=tool_name,
                metadata=payload,
            )
            return

        if category in {"security", "privacy"}:
            self._audit_trail.log_security_operation(
                operation,
                status=normalized_status,
                actor=actor,
                session_id=session_id,
                tool_name=tool_name,
                metadata=payload,
            )
            return

        self._audit_trail.log_event(
            event_type="tool_operation",
            operation=operation,
            status=normalized_status,
            component=category,
            actor=actor,
            session_id=session_id,
            tool_name=tool_name,
            metadata=payload,
        )
