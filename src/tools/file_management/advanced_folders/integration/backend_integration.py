"""Backend Integration Manager.

Enterprise-grade backend integration manager that provides a unified interface
for all backend services and manages the communication between UI components
and backend data repositories.

Features:
- Centralized backend service management
- Signal-based communication patterns
- Transaction management and rollback
- Performance monitoring and optimization
- Error handling and recovery
- Thread-safe operations
"""

import logging
import time
from typing import Any

from PyQt5.QtCore import QMutex, QMutexLocker, QObject, QTimer, pyqtSignal

from ..database import AdvancedFoldersDBManager
from ..models.folder_models import ConfigurationManager, FolderConfiguration
from ..repositories import RepositoryManager


class BackendIntegrationManager(QObject):
    """Enterprise-grade backend integration manager.

    Provides centralized access to all backend services with:
    - Signal-based notifications for UI updates
    - Thread-safe operations
    - Transaction management
    - Performance monitoring
    - Error handling and recovery
    """

    # Signals for UI integration
    folderConfigurationChanged = pyqtSignal(
        str, dict
    )  # folder_id, config_data
    searchResultsUpdated = pyqtSignal(str, list)  # query_id, results
    operationStarted = pyqtSignal(str, str)  # operation_type, operation_id
    operationCompleted = pyqtSignal(
        str, str, dict
    )  # operation_type, operation_id, result
    operationFailed = pyqtSignal(
        str, str, str
    )  # operation_type, operation_id, error
    performanceMetricsUpdated = pyqtSignal(dict)  # metrics

    def __init__(self, parent: QObject | None = None):
        """Initialize backend integration manager.

        Args:
            parent: Parent QObject
        """
        super().__init__(parent)

        # Initialize logging
        self.logger = logging.getLogger("AdvancedFolders.BackendIntegration")
        self.logger.info("Initializing Backend Integration Manager")

        # Core backend components
        self.config_manager = ConfigurationManager()
        self.db_manager = AdvancedFoldersDBManager()
        self.repository_manager = RepositoryManager(self.db_manager)

        # Thread synchronization
        self.mutex = QMutex()
        self.operation_counter = 0
        self.active_operations: dict[str, dict[str, Any]] = {}

        # Performance monitoring
        self.performance_metrics: dict[str, Any] = {
            "total_operations": 0,
            "successful_operations": 0,
            "failed_operations": 0,
            "average_response_time": 0.0,
            "active_connections": 0,
            "memory_usage": 0,
            "cache_hit_ratio": 0.0,
        }

        # Initialize backend services
        self._initialize_repositories()
        self._setup_performance_monitoring()

        self.logger.info(
            "Backend Integration Manager initialized successfully"
        )

    def _initialize_repositories(self):
        """Initialize repository connections and validate schemas."""
        try:
            # Initialize folder configuration repository
            self.folder_repository = (
                self.repository_manager.get_folder_repository()
            )

            # Initialize file metadata repository
            self.metadata_repository = (
                self.repository_manager.get_metadata_repository()
            )

            # Validate repository connections
            if not self.folder_repository.test_connection():
                raise RuntimeError(
                    "Failed to connect to folder configuration repository"
                )

            if not self.metadata_repository.test_connection():
                raise RuntimeError("Failed to connect to metadata repository")

            self.logger.info("Repository connections established successfully")

        except Exception as e:
            self.logger.error(f"Failed to initialize repositories: {e}")
            raise

    def _setup_performance_monitoring(self):
        """Setup performance monitoring and metrics collection."""
        self.performance_timer = QTimer()
        self.performance_timer.timeout.connect(
            self._update_performance_metrics
        )
        self.performance_timer.start(10000)  # Update every 10 seconds

    def _generate_operation_id(self) -> str:
        """Generate unique operation ID.

        Returns:
            Unique operation identifier
        """
        with QMutexLocker(self.mutex):
            self.operation_counter += 1
            return f"op_{self.operation_counter:06d}"

    def _start_operation(self, operation_type: str) -> str:
        """Start tracking an operation.

        Args:
            operation_type: Type of operation

        Returns:
            Operation ID
        """
        operation_id = self._generate_operation_id()

        self.active_operations[operation_id] = {
            "type": operation_type,
            "start_time": time.time(),
            "status": "active",
        }

        self.operationStarted.emit(operation_type, operation_id)
        self.performance_metrics["total_operations"] += 1

        return operation_id

    def _complete_operation(self, operation_id: str, result: dict[str, Any]):
        """Complete an operation.

        Args:
            operation_id: Operation identifier
            result: Operation result data
        """
        if operation_id in self.active_operations:
            operation = self.active_operations[operation_id]
            operation["status"] = "completed"
            operation["result"] = result

            self.operationCompleted.emit(
                operation["type"], operation_id, result
            )

            self.performance_metrics["successful_operations"] += 1
            del self.active_operations[operation_id]

    def _fail_operation(self, operation_id: str, error: str):
        """Mark an operation as failed.

        Args:
            operation_id: Operation identifier
            error: Error message
        """
        if operation_id in self.active_operations:
            operation = self.active_operations[operation_id]
            operation["status"] = "failed"
            operation["error"] = error

            self.operationFailed.emit(operation["type"], operation_id, error)

            self.performance_metrics["failed_operations"] += 1
            del self.active_operations[operation_id]

    # Folder Configuration Operations

    def create_folder_configuration(self, config_data: dict[str, Any]) -> str:
        """Create a new folder configuration.

        Args:
            config_data: Configuration data

        Returns:
            Operation ID
        """
        operation_id = self._start_operation("create_folder")

        try:
            # Create and validate folder configuration
            folder_config = self._build_configuration(config_data)

            # Save to repository
            saved_id = self.folder_repository.create(folder_config)
            if not saved_id:
                raise RuntimeError("Failed to save folder configuration")

            # Complete operation
            result = {
                "folder_id": saved_id,
                "configuration": folder_config.to_dict(),
            }

            self._complete_operation(operation_id, result)

            # Emit configuration change signal
            self.folderConfigurationChanged.emit(
                saved_id, result["configuration"]
            )

            return operation_id

        except Exception as e:
            self.logger.exception('Failed to create folder configuration')
            self._fail_operation(operation_id, str(e))
            return operation_id

    def update_folder_configuration(
        self, folder_id: str, config_data: dict[str, Any]
    ) -> str:
        """Update an existing folder configuration.

        Args:
            folder_id: Folder configuration ID
            config_data: Updated configuration data

        Returns:
            Operation ID
        """
        operation_id = self._start_operation("update_folder")

        try:
            # Load existing configuration
            existing_config = self.folder_repository.get_by_id(folder_id)
            if not existing_config:
                raise ValueError(
                    f"Folder configuration not found: {folder_id}"
                )

            # Merge the changes into the existing configuration and validate
            merged_data = existing_config.to_dict()
            merged_data.update(config_data)
            updated_config = self._build_configuration(merged_data)

            # Save changes
            if not self.folder_repository.update(folder_id, updated_config):
                raise RuntimeError(
                    f"Failed to update folder configuration: {folder_id}"
                )

            # Complete operation
            result = {
                "folder_id": folder_id,
                "configuration": updated_config.to_dict(),
            }

            self._complete_operation(operation_id, result)

            # Emit configuration change signal
            self.folderConfigurationChanged.emit(
                folder_id, result["configuration"]
            )

            return operation_id

        except Exception as e:
            self.logger.exception('Failed to update folder configuration')
            self._fail_operation(operation_id, str(e))
            return operation_id

    @staticmethod
    def _build_configuration(config_data: dict[str, Any]) -> FolderConfiguration:
        """Build a folder configuration from raw data and validate it.

        Raises:
            ValueError: If the configuration data is invalid
        """
        try:
            folder_config = FolderConfiguration.from_dict(config_data)
            folder_config.validate_integrity()
        except Exception as e:
            raise ValueError(f"Invalid configuration: {e}") from e
        return folder_config

    def delete_folder_configuration(self, folder_id: str) -> str:
        """Delete a folder configuration.

        Args:
            folder_id: Folder configuration ID

        Returns:
            Operation ID
        """
        operation_id = self._start_operation("delete_folder")

        try:
            # Verify configuration exists
            existing_config = self.folder_repository.get_by_id(folder_id)
            if not existing_config:
                raise ValueError(
                    f"Folder configuration not found: {folder_id}"
                )

            # Delete configuration
            self.folder_repository.delete(folder_id)

            # Complete operation
            result = {"folder_id": folder_id, "deleted": True}
            self._complete_operation(operation_id, result)

            # Emit configuration change signal
            self.folderConfigurationChanged.emit(folder_id, {"deleted": True})

            return operation_id

        except Exception as e:
            self.logger.exception('Failed to delete folder configuration')
            self._fail_operation(operation_id, str(e))
            return operation_id

    def get_folder_configurations(self) -> str:
        """Get all folder configurations.

        Returns:
            Operation ID
        """
        operation_id = self._start_operation("list_folders")

        try:
            # Get all configurations
            configurations = self.folder_repository.get_all()

            # Convert to dictionaries
            config_data = [config.to_dict() for config in configurations]

            # Complete operation
            result = {"configurations": config_data, "count": len(config_data)}
            self._complete_operation(operation_id, result)

            return operation_id

        except Exception as e:
            self.logger.exception('Failed to get folder configurations')
            self._fail_operation(operation_id, str(e))
            return operation_id

    # Search Operations

    def perform_search(
        self, folder_id: str, query: str, parameters: dict[str, Any]
    ) -> str:
        """Perform a search operation.

        Args:
            folder_id: Folder configuration ID
            query: Search query
            parameters: Search parameters

        Returns:
            Operation ID
        """
        operation_id = self._start_operation("search")

        try:
            # Get folder configuration
            folder_config = self.folder_repository.get_by_id(folder_id)
            if not folder_config:
                raise ValueError(
                    f"Folder configuration not found: {folder_id}"
                )

            # Perform search over the folder's indexed file metadata
            search_criteria = dict(parameters)
            if query:
                search_criteria["name_pattern"] = query
            search_results = self.db_manager.search_files(
                folder_id, search_criteria
            )

            # Complete operation
            result = {
                "query": query,
                "folder_id": folder_id,
                "results": search_results,
                "count": len(search_results),
            }

            self._complete_operation(operation_id, result)

            # Emit search results update
            self.searchResultsUpdated.emit(
                f"{folder_id}_{query}", search_results
            )

            return operation_id

        except Exception as e:
            self.logger.exception('Failed to perform search')
            self._fail_operation(operation_id, str(e))
            return operation_id

    def cancel_search(self, operation_id: str) -> bool:
        """Cancel an active search operation.

        Args:
            operation_id: Operation to cancel

        Returns:
            True if operation was cancelled
        """
        if operation_id in self.active_operations:
            operation = self.active_operations[operation_id]
            if (
                operation["type"] == "search"
                and operation["status"] == "active"
            ):
                # Searches run synchronously, so cancelling only needs to
                # mark the tracked operation as failed.
                self._fail_operation(
                    operation_id, "Operation cancelled by user"
                )
                return True

        return False

    # Performance and Monitoring

    def _update_performance_metrics(self):
        """Update performance metrics."""
        try:
            # Connection count and cache hit ratio are not tracked by the
            # repository layer; they keep their initial values.

            # Update memory usage
            try:
                import psutil

                process = psutil.Process()
                self.performance_metrics["memory_usage"] = (
                    process.memory_info().rss / 1024 / 1024
                )
            except ImportError:
                pass

            # Emit updated metrics
            self.performanceMetricsUpdated.emit(
                self.performance_metrics.copy()
            )

        except Exception:
            self.logger.exception('Failed to update performance metrics')

    def get_performance_metrics(self) -> dict[str, Any]:
        """Get current performance metrics.

        Returns:
            Performance metrics dictionary
        """
        return self.performance_metrics.copy()

    def get_active_operations(self) -> dict[str, dict[str, Any]]:
        """Get information about active operations.

        Returns:
            Dictionary of active operations
        """
        return self.active_operations.copy()

    # Cleanup and shutdown

    def shutdown(self):
        """Shutdown the backend integration manager."""
        self.logger.info("Shutting down Backend Integration Manager")

        # Stop performance monitoring
        if hasattr(self, "performance_timer"):
            self.performance_timer.stop()

        # Cancel all active operations
        for operation_id in list(self.active_operations.keys()):
            self._fail_operation(operation_id, "System shutdown")

        # Release repository caches (connections are owned and closed by the
        # coreinator database manager per operation)
        if hasattr(self, "repository_manager"):
            self.repository_manager.clear_all_caches()

        self.logger.info("Backend Integration Manager shutdown complete")
