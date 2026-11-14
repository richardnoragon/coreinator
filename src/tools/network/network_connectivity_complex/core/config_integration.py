"""Compatibility shim for legacy network config integration imports."""

from __future__ import annotations

from typing import Any, Dict, Optional

from .config_service import ConfigurationProfile, ConfigurationValidator


class NetworkConfigIntegration:
    """Minimal compatibility adapter for legacy imports."""

    def __init__(self, *args, **kwargs):
        self.config_service = None

    def get_profile_manager(self):
        return None

    def get_default_config(self):
        return {}

    def validate_config(self, config: Dict[str, Any]) -> Optional[list]:
        return None


__all__ = [
    "NetworkConfigIntegration",
    "ConfigurationProfile",
    "ConfigurationValidator",
]
