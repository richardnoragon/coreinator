"""Compatibility hub connector for security tools."""

from __future__ import annotations

from typing import Any


class HubCommunicationProtocol:
    """Minimal protocol for legacy security tool hub wiring."""

    def register_with_hub(self) -> bool:
        return True

    def report_status_to_hub(self, status: str, details: dict[str, Any] | None = None) -> bool:
        return True

    def report_progress_to_hub(self, percentage: int, message: str) -> bool:
        return True

    def report_error_to_hub(self, error_message: str, details: dict[str, Any] | None = None) -> bool:
        return True

    def request_hub_resources(self, resource: str, payload: dict[str, Any] | None = None) -> bool:
        return True

    def cleanup(self) -> None:
        return None


class HubConnector(HubCommunicationProtocol):
    """Legacy compatibility adapter used by secure-delete logic."""

    def __init__(self, name: str, hub_instance=None):
        self.name = name
        self.hub_instance = hub_instance


__all__ = ["HubCommunicationProtocol", "HubConnector"]
