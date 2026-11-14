"""Compatibility shim: src.core.config_manager must resolve to the canonical owner."""

from __future__ import annotations

import importlib
import sys

_canonical = importlib.import_module("src.config.config_manager")
from src.config.config_manager import (
    DEFAULT_CONFIG_FILENAMES,
    DEFAULT_CONFIG_STRUCTURE,
    DEFAULT_VALIDATOR_PROFILES,
    LEGACY_CONFIG_FILENAMES,
    MIGRATED_PREFERENCE_KEYS,
    ConfigManager,
    get_config_manager,
)

sys.modules[__name__] = _canonical

__all__ = [
    "DEFAULT_CONFIG_FILENAMES",
    "DEFAULT_CONFIG_STRUCTURE",
    "DEFAULT_VALIDATOR_PROFILES",
    "LEGACY_CONFIG_FILENAMES",
    "MIGRATED_PREFERENCE_KEYS",
    "ConfigManager",
    "get_config_manager",
]
