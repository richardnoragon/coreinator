"""Compatibility notification service for legacy admin notification imports."""

from __future__ import annotations

from typing import Any


class AdminNotificationService:
    """Minimal notification service used by auth session flows."""

    def notify_break_glass_session_ended(
        self,
        *,
        username: str,
        session_id: str,
        duration_minutes: int,
        action_count: int,
    ) -> None:
        return None

    def notify_rotation_required(
        self,
        *,
        username: str,
        reason: str,
        urgency: str = "high",
    ) -> None:
        return None

    def notify_admin_action(
        self,
        *,
        username: str,
        action: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        return None

    def notify_break_glass_usage(
        self,
        *,
        username: str,
        justification: str,
        session_id: str,
        source_ip: str | None = None,
    ) -> None:
        self.notify_admin_action(
            username=username,
            action="break_glass_usage",
            details={
                "justification": justification,
                "session_id": session_id,
                "source_ip": source_ip,
            },
        )


__all__ = ["AdminNotificationService"]
