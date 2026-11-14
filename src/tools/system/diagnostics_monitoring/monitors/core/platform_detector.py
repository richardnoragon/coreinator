"""Compatibility alias for legacy monitor platform detection imports."""

from ...core.platform_detector import (
    PlatformDetector,
    SupportedPlatform,
    get_platform_detector,
)

__all__ = ["PlatformDetector", "SupportedPlatform", "get_platform_detector"]
