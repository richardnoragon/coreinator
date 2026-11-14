"""Advanced Folders: persistence of folder configurations.

Covers the JSON round trip of the configuration data model
(``FolderConfiguration`` with its ``SearchParameters`` and
``FolderStatistics``) and the file-backed ``FolderConfigurationManager``.
"""

import json
from datetime import datetime

import pytest

from src.tools.file_management.advanced_folders.core.folder_configuration import (
    FolderConfiguration,
    FolderConfigurationManager,
    FolderStatistics,
    SearchParameters,
)

# FolderConfigurationManager falls back to the shared ConfigManager and to a
# cwd-relative config/ file; keep both inside tmp_path.
pytestmark = pytest.mark.usefixtures("isolated_app_state")


def _json_round_trip(data):
    return json.loads(json.dumps(data, default=str))


@pytest.fixture
def config_file(tmp_path):
    return tmp_path / "advanced_folders.json"


@pytest.fixture
def manager(config_file):
    return FolderConfigurationManager(config_file=config_file)


def test_configuration_round_trips_through_json():
    config = FolderConfiguration(
        name="Complete Test",
        directory_paths=["/data/one", "/data/two"],
        description="Complete configuration test",
    )
    config.search_parameters = SearchParameters(
        filename_pattern="*.py",
        content_search="import",
        case_sensitive=True,
        include_extensions={".py", ".txt"},
        size_min=100,
        size_max=1048576,
    )
    config.statistics = FolderStatistics(
        total_files=250,
        total_size=5000000,
        scan_duration=12.5,
        file_type_breakdown={".py": 150, ".txt": 100},
    )

    restored = FolderConfiguration.from_dict(_json_round_trip(config.to_dict()))

    assert restored.folder_id == config.folder_id
    assert restored.name == "Complete Test"
    assert restored.description == "Complete configuration test"
    assert restored.directory_paths == ["/data/one", "/data/two"]
    params = restored.search_parameters
    assert params.filename_pattern == "*.py"
    assert params.content_search == "import"
    assert params.case_sensitive is True
    assert params.include_extensions == {".py", ".txt"}
    assert (params.size_min, params.size_max) == (100, 1048576)
    stats = restored.statistics
    assert (stats.total_files, stats.total_size) == (250, 5000000)
    assert stats.file_type_breakdown == {".py": 150, ".txt": 100}
    assert stats.scan_duration == pytest.approx(12.5)


def test_search_parameters_round_trip_dates():
    params = SearchParameters(
        filename_pattern="report*",
        date_from=datetime(2023, 1, 1, 8, 30),
        date_to=datetime(2024, 12, 31, 18, 0),
        exclude_extensions={".tmp"},
    )

    restored = SearchParameters.from_dict(_json_round_trip(params.to_dict()))

    assert restored.filename_pattern == "report*"
    assert restored.date_from == datetime(2023, 1, 1, 8, 30)
    assert restored.date_to == datetime(2024, 12, 31, 18, 0)
    assert restored.exclude_extensions == {".tmp"}


def test_statistics_round_trip():
    scanned = datetime(2025, 6, 1, 12, 0, 0)
    stats = FolderStatistics(
        total_files=1000,
        total_size=50000000,
        last_scan_time=scanned,
        scan_duration=45.67,
        file_type_breakdown={".txt": 500, ".pdf": 300, ".jpg": 200},
    )

    restored = FolderStatistics.from_dict(_json_round_trip(stats.to_dict()))

    assert restored.total_files == 1000
    assert restored.total_size == 50000000
    assert restored.last_scan_time == scanned
    assert restored.scan_duration == pytest.approx(45.67)
    assert restored.file_type_breakdown == {".txt": 500, ".pdf": 300, ".jpg": 200}


def test_manager_create_get_update_list_delete(manager):
    config = manager.create_folder(
        name="API Test Folder",
        description="Testing the manager API",
        directory_paths=["/api/test"],
    )

    assert manager.get_folder(config.folder_id).name == "API Test Folder"
    assert manager.get_folder_by_name("API Test Folder").folder_id == config.folder_id

    assert manager.update_folder(
        config.folder_id,
        {"name": "Updated API Test Folder", "description": "Updated description"},
    )
    updated = manager.get_folder(config.folder_id)
    assert updated.name == "Updated API Test Folder"
    assert updated.description == "Updated description"
    assert not manager.update_folder("missing-id", {"name": "x"})

    assert [f.folder_id for f in manager.list_folders()] == [config.folder_id]

    assert manager.delete_folder(config.folder_id)
    assert manager.list_folders() == []
    assert not manager.delete_folder(config.folder_id)


def test_saved_folders_are_loaded_by_a_new_manager(manager, config_file):
    first = manager.create_folder(
        name="Workflow Test 1",
        description="First test configuration",
        directory_paths=["/test/1"],
    )
    second = manager.create_folder(
        name="Workflow Test 2",
        description="Second test configuration",
        directory_paths=["/test/2", "/test/3"],
    )
    assert manager.save_configurations()
    assert config_file.exists()

    reloaded = FolderConfigurationManager(config_file=config_file)

    by_id = {folder.folder_id: folder for folder in reloaded.list_folders()}
    assert set(by_id) == {first.folder_id, second.folder_id}
    assert by_id[second.folder_id].directory_paths == ["/test/2", "/test/3"]
    assert by_id[first.folder_id].description == "First test configuration"


def test_search_parameters_and_statistics_persist(manager, config_file):
    config = manager.create_folder(
        name="Search Test",
        description="Testing search parameters",
        directory_paths=["/search/test"],
    )
    config.search_parameters.filename_pattern = "*.py"
    config.search_parameters.content_search = "def test_"
    config.search_parameters.include_extensions = {".py", ".txt"}
    config.search_parameters.size_max = 100000
    config.statistics.total_files = 500
    config.statistics.file_type_breakdown = {".py": 300, ".txt": 200}
    assert manager.update_folder(
        config.folder_id,
        {"search_parameters": config.search_parameters, "statistics": config.statistics},
    )

    loaded = FolderConfigurationManager(config_file=config_file).get_folder(config.folder_id)

    assert loaded is not None
    assert loaded.search_parameters.filename_pattern == "*.py"
    assert loaded.search_parameters.content_search == "def test_"
    assert loaded.search_parameters.include_extensions == {".py", ".txt"}
    assert loaded.search_parameters.size_max == 100000
    assert loaded.statistics.total_files == 500
    assert loaded.statistics.file_type_breakdown == {".py": 300, ".txt": 200}


def test_legacy_single_configuration_api(manager, config_file):
    configs = [
        FolderConfiguration(name=f"Legacy {i}", directory_paths=[f"/legacy/{i}"])
        for i in range(3)
    ]
    for config in configs:
        assert manager.save_configuration(config)

    loaded = manager.load_configurations()
    assert {c.name for c in loaded} == {"Legacy 0", "Legacy 1", "Legacy 2"}

    configs[0].description = "Updated description"
    assert manager.update_configuration(configs[0])
    assert manager.delete_configuration(configs[1].folder_id)
    assert not manager.delete_configuration(configs[1].folder_id)

    reloaded = {c.folder_id: c for c in FolderConfigurationManager(config_file=config_file).load_configurations()}
    assert set(reloaded) == {configs[0].folder_id, configs[2].folder_id}
    assert reloaded[configs[0].folder_id].description == "Updated description"


def test_corrupt_configuration_file_loads_nothing(config_file):
    config_file.write_text("{not json", encoding="utf-8")

    manager = FolderConfigurationManager(config_file=config_file)

    assert manager.list_folders() == []
