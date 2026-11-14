"""Advanced Folders persistence: in-memory enums vs. the schema's CHECK vocabulary.

The ``search_parameters.parameter_type`` and ``folder_configurations.scan_status``
columns use a storage vocabulary that differs from ``ParameterType`` /
``ScanStatus``. The DB manager translates at the persistence boundary; before
that, every insert with a default parameter type was rejected by SQLite.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from src.tools.file_management.advanced_folders.core.folder_models import (
    ParameterType,
    SearchParameter,
)
from src.tools.file_management.advanced_folders.database.database_manager import (
    AdvancedFoldersDBManager,
)
from src.tools.file_management.advanced_folders.models.folder_models import (
    FolderConfiguration,
)


class _FileDatabase:
    def __init__(self, path: Path) -> None:
        self.path = path

    @contextmanager
    def get_connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()


@pytest.fixture
def manager_and_folder(tmp_path: Path) -> tuple[AdvancedFoldersDBManager, str, Path]:
    db_path = tmp_path / "advanced_folders.db"
    manager = AdvancedFoldersDBManager(_FileDatabase(db_path))
    config = FolderConfiguration(name="Documents")
    config.metadata["scan_status"] = "running"
    assert manager.create_folder_configuration(config)
    return manager, config.folder_id, db_path


@pytest.mark.parametrize("parameter_type", list(ParameterType))
def test_every_parameter_type_round_trips(manager_and_folder, parameter_type):
    manager, folder_id, _ = manager_and_folder
    param = SearchParameter(
        folder_id=folder_id,
        parameter_type=parameter_type,
        parameter_key="key",
        parameter_value="value",
    )

    parameter_id = manager.create_search_parameter(param)

    assert parameter_id is not None
    restored = manager.get_search_parameter(parameter_id)
    assert restored is not None
    assert restored.parameter_type is parameter_type


def test_stored_values_satisfy_schema_vocabulary(manager_and_folder):
    manager, folder_id, db_path = manager_and_folder
    manager.create_search_parameter(SearchParameter(folder_id=folder_id))

    with sqlite3.connect(db_path) as conn:
        (stored_type,) = conn.execute("SELECT parameter_type FROM search_parameters").fetchone()
        (scan_status,) = conn.execute("SELECT scan_status FROM folder_configurations").fetchone()

    assert stored_type == "file_pattern"
    assert scan_status == "scanning"
