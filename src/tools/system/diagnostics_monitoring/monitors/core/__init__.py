"""Compatibility package for legacy monitor core imports."""

from .platform_detector import PlatformDetector, SupportedPlatform, get_platform_detector

__all__ = ["PlatformDetector", "SupportedPlatform", "get_platform_detector"]
