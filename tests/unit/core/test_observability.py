"""Tests for the consolidated observability contract."""

import logging

from src.core.error_handler import ErrorHandler
from src.core.observability import ObservabilityService


class _DummyAuditTrail:
    def __init__(self):
        self.events = []

    def log_event(self, **kwargs):
        self.events.append(kwargs)
        return kwargs


def test_observability_records_tool_context():
    service = ObservabilityService(logger=logging.getLogger("RFU.TestObservability"), audit_trail=_DummyAuditTrail())

    event = service.log_tool_event(
        "file_finder",
        status="error",
        operation="launch",
        details="Unable to resolve tool class",
        metadata={"module": "src.tools.file_management.finder.file_finder"},
    )

    assert event["type"] == "tool_event"
    assert event["tool_name"] == "file_finder"
    assert event["status"] == "error"
    assert event["metadata"]["module"] == "src.tools.file_management.finder.file_finder"


def test_error_handler_delegates_to_observability(monkeypatch):
    handler = ErrorHandler()
    service = _DummyAuditTrail()
    handler.observability = ObservabilityService(logger=logging.getLogger("RFU.TestHandler"), audit_trail=service)

    captured = {}

    def fake_record_error(**kwargs):
        captured.update(kwargs)
        return {"status": "error", "type": "error"}

    monkeypatch.setattr(handler.observability, "record_error", fake_record_error)

    try:
        raise RuntimeError("boom")
    except RuntimeError as exc:
        handler.handle_exception(type(exc), exc, None)

    assert captured.get("component") == "unknown"
    assert captured.get("operation") == "uncaught_exception"
