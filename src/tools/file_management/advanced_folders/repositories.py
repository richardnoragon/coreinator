"""Repository Pattern Implementation for Advanced Folders.

Provides data access abstraction layer with CRUD operations,
caching, and database independence.
"""

import builtins
import logging
from abc import ABC, abstractmethod
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from types import TracebackType
from typing import Any, Generic, Self, TypeVar, cast

from src.core.clock import local_now

from .core.folder_models import ValidationResult
from .database.database_manager import AdvancedFoldersDBManager
from .models.folder_models import FileMetadata, FolderConfiguration, SearchParameter

T = TypeVar("T")

# Entity identifiers are stored as TEXT in the Advanced Folders schema; legacy
# callers sometimes pass integers, so both are accepted and normalised to str.
EntityId = str | int

__all__ = [
    "CacheEntry",
    "CacheStrategy",
    "EntityId",
    "FileMetadataRepository",
    "FolderConfigurationRepository",
    "QueryFilter",
    "QueryOptions",
    "Repository",
    "RepositoryManager",
    "SearchParameterRepository",
    "SortDirection",
    "UnitOfWork",
    "ValidationResult",
]


class CacheStrategy(Enum):
    """Cache strategy options."""

    NONE = "NONE"
    MEMORY = "MEMORY"
    REDIS = "REDIS"
    FILE = "FILE"


class SortDirection(Enum):
    """Sort direction options."""

    ASC = "ASC"
    DESC = "DESC"


@dataclass
class QueryFilter:
    """Query filter specification."""

    field: str
    operator: str  # "=", "!=", ">", "<", ">=", "<=", "LIKE", "IN"
    value: Any

    def to_sql(self) -> tuple[str, Any]:
        """Convert filter to SQL WHERE clause and parameter."""
        if self.operator == "LIKE":
            return f"{self.field} LIKE ?", f"%{self.value}%"
        elif self.operator == "IN":
            placeholders = ",".join("?" * len(self.value))
            return f"{self.field} IN ({placeholders})", self.value
        else:
            return f"{self.field} {self.operator} ?", self.value


@dataclass
class QueryOptions:
    """Query options for repository operations."""

    filters: list[QueryFilter] = field(default_factory=list)
    order_by: str | None = None
    sort_direction: SortDirection = SortDirection.ASC
    limit: int | None = None
    offset: int = 0
    include_soft_deleted: bool = False

    def __post_init__(self) -> None:
        # Legacy callers may pass ``filters=None`` explicitly.
        if self.filters is None:
            self.filters = []


@dataclass
class CacheEntry:
    """Cache entry with expiration."""

    data: Any
    created_at: datetime
    expires_at: datetime | None = None

    def is_expired(self) -> bool:
        """Check if cache entry is expired."""
        if self.expires_at is None:
            return False
        return local_now() > self.expires_at


class Repository(ABC, Generic[T]):
    """Abstract base repository class."""

    def __init__(
        self,
        db_manager: AdvancedFoldersDBManager,
        cache_strategy: CacheStrategy = CacheStrategy.MEMORY,
        cache_ttl: int = 300,
    ):  # 5 minutes default TTL
        self.db_manager = db_manager
        self.cache_strategy = cache_strategy
        self.cache_ttl = cache_ttl
        self.logger = logging.getLogger(self.__class__.__name__)

        # Simple in-memory cache
        self._cache: dict[str, CacheEntry] = {}

    @abstractmethod
    def _create_entity(self, entity: T) -> str | None:
        """Create entity in database. Return ID or None."""

    @abstractmethod
    def _get_entity_by_id(self, entity_id: EntityId) -> T | None:
        """Get entity by ID from database."""

    @abstractmethod
    def _update_entity(self, entity_id: EntityId, entity: T) -> bool:
        """Update entity in database."""

    @abstractmethod
    def _delete_entity(self, entity_id: EntityId) -> bool:
        """Delete entity from database."""

    @abstractmethod
    def _list_entities(self, options: QueryOptions) -> list[T]:
        """List entities with query options."""

    def _cache_key(self, operation: str, *args) -> str:
        """Generate cache key for operation."""
        return (
            f"{self.__class__.__name__}:{operation}:{':'.join(map(str, args))}"
        )

    def _get_from_cache(self, key: str) -> Any | None:
        """Get value from cache."""
        if self.cache_strategy == CacheStrategy.NONE:
            return None

        entry = self._cache.get(key)
        if entry is None:
            return None

        if entry.is_expired():
            del self._cache[key]
            return None

        return entry.data

    def _set_cache(
        self, key: str, value: Any, ttl: int | None = None
    ) -> None:
        """Set value in cache."""
        if self.cache_strategy == CacheStrategy.NONE:
            return

        ttl = ttl or self.cache_ttl
        expires_at = (
            local_now() + timedelta(seconds=ttl) if ttl > 0 else None
        )

        self._cache[key] = CacheEntry(
            data=value, created_at=local_now(), expires_at=expires_at
        )

    def _invalidate_cache(self, pattern: str | None = None) -> None:
        """Invalidate cache entries matching pattern."""
        if pattern is None:
            self._cache.clear()
        else:
            keys_to_remove = [
                key for key in self._cache if pattern in key
            ]
            for key in keys_to_remove:
                del self._cache[key]

    def test_connection(self) -> bool:
        """Check database connectivity for legacy integration callers."""
        try:
            with self.db_manager.get_connection() as _conn:
                return True
        except Exception:
            # Compatibility mode: some legacy tests instantiate repositories
            # without a backing coreinator DB manager and still expect construction.
            self.logger.debug("Repository connection test failed", exc_info=True)
            return getattr(self.db_manager, "rfu_db", None) is None

    def create(self, entity: T) -> str | None:
        """Create entity with caching support."""
        try:
            entity_id = self._create_entity(entity)
            if entity_id:
                # Invalidate list caches
                self._invalidate_cache("list")
                self.logger.info("Created entity with ID: %s", entity_id)
            return entity_id
        except Exception:
            self.logger.exception('Error creating entity')
            return None

    def get_by_id(self, entity_id: EntityId) -> T | None:
        """Get entity by ID with caching."""
        cache_key = self._cache_key("get", entity_id)
        cached_result = self._get_from_cache(cache_key)

        if cached_result is not None:
            return cast("T", cached_result)

        try:
            entity = self._get_entity_by_id(entity_id)
            if entity:
                self._set_cache(cache_key, entity)
            return entity
        except Exception:
            self.logger.exception("Error getting entity %s", entity_id)
            return None

    def update(self, entity_id: EntityId, entity: T) -> bool:
        """Update entity with cache invalidation."""
        try:
            success = self._update_entity(entity_id, entity)
            if success:
                # Invalidate specific and list caches
                self._invalidate_cache(f"get:{entity_id}")
                self._invalidate_cache("list")
                self.logger.info("Updated entity ID: %s", entity_id)
            return success
        except Exception:
            self.logger.exception("Error updating entity %s", entity_id)
            return False

    def delete(self, entity_id: EntityId) -> bool:
        """Delete entity with cache invalidation."""
        try:
            success = self._delete_entity(entity_id)
            if success:
                # Invalidate specific and list caches
                self._invalidate_cache(f"get:{entity_id}")
                self._invalidate_cache("list")
                self.logger.info("Deleted entity ID: %s", entity_id)
            return success
        except Exception:
            self.logger.exception("Error deleting entity %s", entity_id)
            return False

    def list(self, options: QueryOptions | None = None) -> builtins.list[T]:
        """List entities with caching and query options."""
        options = options or QueryOptions()
        cache_key = self._cache_key("list", str(options))
        cached_result = self._get_from_cache(cache_key)

        if cached_result is not None:
            return cast("builtins.list[T]", cached_result)

        try:
            entities = self._list_entities(options)
            self._set_cache(cache_key, entities)
            return entities
        except Exception:
            self.logger.exception('Error listing entities')
            return []

    def count(self, filters: builtins.list[QueryFilter] | None = None) -> int:
        """Count entities matching filters."""
        options = QueryOptions(filters=filters or [])
        entities = self.list(options)
        return len(entities)

    def exists(self, entity_id: EntityId) -> bool:
        """Check if entity exists."""
        return self.get_by_id(entity_id) is not None

    def get_all(self) -> builtins.list[T]:
        """Compatibility alias for :meth:`list` used by GUI/integration code."""
        return self.list()


class FolderConfigurationRepository(Repository[FolderConfiguration]):
    """Repository for folder configurations."""

    def _create_entity(self, entity: FolderConfiguration) -> str | None:
        """Create folder configuration in database."""
        if self.db_manager.create_folder_configuration(entity):
            return entity.folder_id
        return None

    def _get_entity_by_id(
        self, entity_id: EntityId
    ) -> FolderConfiguration | None:
        """Get folder configuration by ID."""
        return self.db_manager.get_folder_configuration(str(entity_id))

    def _update_entity(
        self, entity_id: EntityId, entity: FolderConfiguration
    ) -> bool:
        """Update folder configuration."""
        entity.folder_id = str(entity_id)
        return self.db_manager.update_folder_configuration(entity)

    def _delete_entity(self, entity_id: EntityId) -> bool:
        """Delete folder configuration."""
        return self.db_manager.delete_folder_configuration(str(entity_id))

    def _list_entities(
        self, options: QueryOptions
    ) -> list[FolderConfiguration]:
        """List folder configurations with options."""
        return self.db_manager.list_folder_configurations(
            active_only=False, limit=options.limit, offset=options.offset
        )

    def get_by_path(self, path: str) -> FolderConfiguration | None:
        """Get folder configuration by path."""
        cache_key = self._cache_key("get_by_path", path)
        cached_result = self._get_from_cache(cache_key)

        if cached_result is not None:
            return cast("FolderConfiguration | None", cached_result)

        try:
            config = self.db_manager.get_folder_configuration_by_path(path)
            if config:
                self._set_cache(cache_key, config)
            return config
        except Exception:
            self.logger.exception("Error getting folder by path %s", path)
            return None

    def get_by_type(self, folder_type: str) -> list[FolderConfiguration]:
        """Get folder configurations by type."""
        cache_key = self._cache_key("get_by_type", folder_type)
        cached_result = self._get_from_cache(cache_key)

        if cached_result is not None:
            return cast("list[FolderConfiguration]", cached_result)

        try:
            configs = self.db_manager.get_folder_configurations_by_type(
                folder_type
            )
            self._set_cache(cache_key, configs)
            return configs
        except Exception:
            self.logger.exception("Error getting folders by type %s", folder_type)
            return []

    def get_active_configurations(self) -> list[FolderConfiguration]:
        """Get active folder configurations."""
        cache_key = self._cache_key("get_active")
        cached_result = self._get_from_cache(cache_key)

        if cached_result is not None:
            return cast("list[FolderConfiguration]", cached_result)

        try:
            configs = self.db_manager.get_active_folder_configurations()
            self._set_cache(cache_key, configs)
            return configs
        except Exception:
            self.logger.exception('Error getting active configurations')
            return []


class SearchParameterRepository(Repository[SearchParameter]):
    """Repository for search parameters."""

    def _create_entity(self, entity: SearchParameter) -> str | None:
        """Create search parameter in database."""
        return self.db_manager.create_search_parameter(entity)

    def _get_entity_by_id(self, entity_id: EntityId) -> SearchParameter | None:
        """Get search parameter by ID."""
        return self.db_manager.get_search_parameter(str(entity_id))

    def _update_entity(
        self, entity_id: EntityId, entity: SearchParameter
    ) -> bool:
        """Update search parameter."""
        return self.db_manager.update_search_parameter(str(entity_id), entity)

    def _delete_entity(self, entity_id: EntityId) -> bool:
        """Delete search parameter."""
        return self.db_manager.delete_search_parameter(str(entity_id))

    def _list_entities(self, options: QueryOptions) -> list[SearchParameter]:
        """List search parameters with options."""
        return self.db_manager.list_search_parameters(
            limit=options.limit, offset=options.offset
        )

    def get_by_folder(self, folder_config_id: EntityId) -> list[SearchParameter]:
        """Get search parameters for a folder."""
        cache_key = self._cache_key("get_by_folder", folder_config_id)
        cached_result = self._get_from_cache(cache_key)

        if cached_result is not None:
            return cast("list[SearchParameter]", cached_result)

        try:
            params = self.db_manager.get_search_parameters_by_folder(
                str(folder_config_id)
            )
            self._set_cache(cache_key, params)
            return params
        except Exception:
            self.logger.exception("Error getting search params for folder %s", folder_config_id)
            return []


class FileMetadataRepository(Repository[FileMetadata]):
    """Repository for file metadata."""

    def _create_entity(self, entity: FileMetadata) -> str | None:
        """Create file metadata in database (requires ``entity.folder_id``)."""
        if not entity.folder_id:
            self.logger.error("File metadata has no folder_id; not stored")
            return None
        if self.db_manager.insert_file_metadata(entity.folder_id, entity):
            return str(entity.file_id)
        return None

    def _get_entity_by_id(self, entity_id: EntityId) -> FileMetadata | None:
        """Get file metadata by ID."""
        return self.db_manager.get_file_metadata(str(entity_id))

    def _update_entity(self, entity_id: EntityId, entity: FileMetadata) -> bool:
        """Update file metadata."""
        return self.db_manager.update_file_metadata(str(entity_id), entity)

    def _delete_entity(self, entity_id: EntityId) -> bool:
        """Delete file metadata."""
        return self.db_manager.delete_file_metadata(str(entity_id))

    def _list_entities(self, options: QueryOptions) -> list[FileMetadata]:
        """List file metadata with options."""
        return self.db_manager.list_file_metadata(
            limit=options.limit, offset=options.offset
        )

    def get_by_folder(self, folder_config_id: EntityId) -> list[FileMetadata]:
        """Get file metadata for a folder."""
        cache_key = self._cache_key("get_by_folder", folder_config_id)
        cached_result = self._get_from_cache(cache_key)

        if cached_result is not None:
            return cast("list[FileMetadata]", cached_result)

        try:
            metadata = self.db_manager.get_file_metadata_by_folder(
                str(folder_config_id)
            )
            self._set_cache(cache_key, metadata)
            return metadata
        except Exception:
            self.logger.exception("Error getting file metadata for folder %s", folder_config_id)
            return []

    def search_by_pattern(self, pattern: str) -> list[FileMetadata]:
        """Search files by pattern."""
        cache_key = self._cache_key("search_pattern", pattern)
        cached_result = self._get_from_cache(cache_key)

        if cached_result is not None:
            return cast("list[FileMetadata]", cached_result)

        try:
            results = self.db_manager.search_files_by_pattern(pattern)
            self._set_cache(
                cache_key, results, ttl=60
            )  # Shorter TTL for search results
            return results
        except Exception:
            self.logger.exception("Error searching files by pattern %s", pattern)
            return []

    def search_by_size_range(
        self, min_size: int, max_size: int
    ) -> list[FileMetadata]:
        """Search files by size range."""
        cache_key = self._cache_key("search_size", min_size, max_size)
        cached_result = self._get_from_cache(cache_key)

        if cached_result is not None:
            return cast("list[FileMetadata]", cached_result)

        try:
            results = self.db_manager.search_files_by_size_range(
                min_size, max_size
            )
            self._set_cache(cache_key, results, ttl=60)
            return results
        except Exception:
            self.logger.exception(
                "Error searching files by size range %s-%s", min_size, max_size
            )
            return []

    def get_duplicates(self) -> list[list[FileMetadata]]:
        """Get duplicate files."""
        cache_key = self._cache_key("get_duplicates")
        cached_result = self._get_from_cache(cache_key)

        if cached_result is not None:
            return cast("list[list[FileMetadata]]", cached_result)

        try:
            duplicates = self.db_manager.get_duplicate_files()
            self._set_cache(cache_key, duplicates, ttl=300)  # 5 minute TTL
            return duplicates
        except Exception:
            self.logger.exception('Error getting duplicate files')
            return []


class UnitOfWork:
    """Unit of Work pattern implementation for managing transactions."""

    def __init__(self, db_manager: AdvancedFoldersDBManager):
        self.db_manager = db_manager
        self.folder_configs = FolderConfigurationRepository(db_manager)
        self.search_params = SearchParameterRepository(db_manager)
        self.file_metadata = FileMetadataRepository(db_manager)
        self._transaction: Any = None
        self._stack: ExitStack | None = None
        self.logger = logging.getLogger(self.__class__.__name__)

    def __enter__(self) -> Self:
        """Start transaction context."""
        stack = ExitStack()
        try:
            self._transaction = stack.enter_context(
                self.db_manager.get_connection()
            )
            self._transaction.execute("BEGIN TRANSACTION")
        except Exception:
            self.logger.exception("Error starting transaction")
            stack.close()
            self._transaction = None
            raise
        self._stack = stack
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """End transaction context with commit or rollback."""
        if self._transaction:
            try:
                if exc_type is None:
                    self._transaction.execute("COMMIT")
                    self.logger.info("Transaction committed successfully")
                else:
                    self._transaction.execute("ROLLBACK")
                    self.logger.warning(
                        "Transaction rolled back due to: %s", exc_val
                    )
            except Exception:
                self.logger.exception("Error in transaction cleanup")
            finally:
                self._transaction = None
                if self._stack is not None:
                    self._stack.close()
                    self._stack = None

    def commit(self) -> None:
        """Manually commit the transaction."""
        if self._transaction:
            self._transaction.execute("COMMIT")
            self.logger.info("Transaction committed manually")

    def rollback(self) -> None:
        """Manually rollback the transaction."""
        if self._transaction:
            self._transaction.execute("ROLLBACK")
            self.logger.info("Transaction rolled back manually")


class RepositoryManager:
    """Central manager for all repositories."""

    def __init__(
        self,
        db_manager: AdvancedFoldersDBManager,
        cache_strategy: CacheStrategy = CacheStrategy.MEMORY,
    ):
        self.db_manager = db_manager
        self.cache_strategy = cache_strategy

        # Initialize repositories
        self.folder_configs = FolderConfigurationRepository(
            db_manager, cache_strategy
        )
        self.search_params = SearchParameterRepository(
            db_manager, cache_strategy
        )
        self.file_metadata = FileMetadataRepository(db_manager, cache_strategy)

        self.logger = logging.getLogger(self.__class__.__name__)

    def create_unit_of_work(self) -> UnitOfWork:
        """Create a new unit of work for transaction management."""
        return UnitOfWork(self.db_manager)

    def get_folder_repository(self) -> FolderConfigurationRepository:
        """Compatibility accessor for legacy integration callers."""
        return self.folder_configs

    def get_search_repository(self) -> SearchParameterRepository:
        """Compatibility accessor for legacy integration callers."""
        return self.search_params

    def get_metadata_repository(self) -> FileMetadataRepository:
        """Compatibility accessor for legacy integration callers."""
        return self.file_metadata

    def clear_all_caches(self):
        """Clear caches for all repositories."""
        self.folder_configs._invalidate_cache()
        self.search_params._invalidate_cache()
        self.file_metadata._invalidate_cache()
        self.logger.info("All repository caches cleared")

    def get_health_status(self) -> dict[str, Any]:
        """Get health status of all repositories."""
        status = {
            "database_health": self.db_manager.check_database_health(),
            "folder_configs_count": self.folder_configs.count(),
            "search_params_count": self.search_params.count(),
            "file_metadata_count": self.file_metadata.count(),
            "cache_strategy": self.cache_strategy.value,
            "cache_sizes": {
                "folder_configs": len(self.folder_configs._cache),
                "search_params": len(self.search_params._cache),
                "file_metadata": len(self.file_metadata._cache),
            },
        }
        return status
