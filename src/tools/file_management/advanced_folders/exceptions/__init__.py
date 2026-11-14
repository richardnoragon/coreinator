"""Exception hierarchy init module."""

from .advanced_folders_exceptions import (
    AdvancedFoldersException,
    CacheException,
    ConfigurationException,
    FileSystemException,
    MetadataException,
    PerformanceException,
    PermissionException,
    RepositoryException,
    SearchException,
    ValidationException,
    config_error,
    filesystem_error,
    performance_error,
    repository_error,
    search_error,
    validation_error,
)

__all__ = [
    "AdvancedFoldersException",
    "CacheException",
    "ConfigurationException",
    "FileSystemException",
    "MetadataException",
    "PerformanceException",
    "PermissionException",
    "RepositoryException",
    "SearchException",
    "ValidationException",
    "config_error",
    "filesystem_error",
    "performance_error",
    "repository_error",
    "search_error",
    "validation_error",
]
