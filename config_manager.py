"""Compatibility shim: root ``config_manager`` must resolve to the canonical owner."""

from __future__ import annotations

import importlib
import sys

_canonical = importlib.import_module("src.config.config_manager")
for attr in ("ConfigManager", "get_config_manager", "DEFAULT_CONFIG_FILENAMES", "LEGACY_CONFIG_FILENAMES", "DEFAULT_VALIDATOR_PROFILES"):
    globals()[attr] = getattr(_canonical, attr)

sys.modules[__name__] = _canonical

__all__ = [
    "ConfigManager",
    "get_config_manager",
    "DEFAULT_CONFIG_FILENAMES",
    "LEGACY_CONFIG_FILENAMES",
    "DEFAULT_VALIDATOR_PROFILES",
]
