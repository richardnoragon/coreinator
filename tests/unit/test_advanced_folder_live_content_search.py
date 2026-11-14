"""Content searches cover fresh files and invalidate optional cached text."""
import pytest

from src.tools.file_management.advanced_folders.core.folder_configuration import (
    FolderConfiguration, SearchParameters,
)
from src.tools.file_management.advanced_folders.core.search_engine import SearchEngine


@pytest.mark.parametrize("use_index", [False, True])
def test_search_observes_new_and_changed_files(tmp_path, use_index):
    first = tmp_path / "first.txt"
    first.write_text("Alpha Beta")
    config = FolderConfiguration(
        directory_paths=[str(tmp_path)],
        search_parameters=SearchParameters(content_search="Alpha Beta", index_content=use_index),
    )
    engine = SearchEngine(enable_caching=True)
    assert [str(result.file_path) for result in engine.search(config)] == [str(first)]
    first.write_text("Other text")
    second = tmp_path / "second.txt"
    second.write_text("Alpha Beta")
    assert [str(result.file_path) for result in engine.search(config)] == [str(second)]


@pytest.mark.parametrize("use_index", [False, True])
def test_case_sensitive_phrase_search(tmp_path, use_index):
    (tmp_path / "text.txt").write_text("Alpha Beta")
    params = SearchParameters(content_search="alpha beta", case_sensitive=True, index_content=use_index)
    config = FolderConfiguration(directory_paths=[str(tmp_path)], search_parameters=params)
    engine = SearchEngine()
    assert engine.search(config) == []
    params.case_sensitive = False
    assert len(engine.search(config)) == 1
