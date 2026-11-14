"""Advanced Folders Search Engine Package.

Enterprise-grade search engine implementation with multi-threading,
caching, and performance optimization capabilities.
"""

from .cache_manager import CacheConfig, CacheMetrics, MultiTierCacheManager
from .file_system_scanner import FileSystemScanner
from .multi_threaded_search_engine import (
    MultiThreadedSearchEngine,
    SearchEngineConfig,
    SearchEngineMetrics,
    SearchResult,
    SearchTask,
    SearchWorker,
)
from .performance_monitor import PerformanceMonitor

# Legacy name: the search cache manager is the multi-tier cache manager.
SearchCacheManager = MultiTierCacheManager

__all__ = [
    "CacheConfig",
    "CacheMetrics",
    "FileSystemScanner",
    "MultiThreadedSearchEngine",
    "MultiTierCacheManager",
    "PerformanceMonitor",
    "SearchCacheManager",
    "SearchEngineConfig",
    "SearchEngineMetrics",
    "SearchResult",
    "SearchTask",
    "SearchWorker",
]
