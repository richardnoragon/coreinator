"""The consolidated dialog preserves configuration data and validates edits.

Replaces tests of the retired GUI dialog and its placeholder tab classes.
"""
from datetime import date, datetime, time

import pytest
from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import QDialog, QDialogButtonBox

from src.tools.file_management.advanced_folders.core.folder_configuration import (
    FolderConfiguration,
    SearchParameters,
    SearchScope,
)
from src.tools.file_management.advanced_folders.ui.advanced_folders_widget import (
    FolderConfigurationDialog,
)


@pytest.fixture
def configuration(tmp_path):
    return FolderConfiguration(name="Documents", directory_paths=[str(tmp_path)])


@pytest.fixture
def dialog(qapp, configuration):
    widget = FolderConfigurationDialog(config=configuration)
    yield widget
    widget.close()
    widget.deleteLater()


def test_legacy_import_uses_active_dialog():
    from src.tools.file_management.advanced_folders.gui.configuration_dialog import (
        FolderConfigurationDialog as legacy,
    )
    assert legacy is FolderConfigurationDialog


def test_dialog_has_functional_tabs(dialog):
    assert dialog.tab_widget.count() == 4
    assert dialog.name_edit.text() == "Documents"
    assert dialog.directories_list.count() == 1
    assert dialog.filename_pattern_edit is not None
    assert dialog.include_ext_edit is not None


def test_edit_does_not_mutate_original(dialog, configuration):
    before = configuration.to_dict()
    dialog.name_edit.setText("Changed")
    result = dialog.get_configuration()
    assert result.name == "Changed"
    assert result.folder_id == configuration.folder_id
    assert result is not configuration
    assert configuration.to_dict() == before
    dialog.reject()
    assert configuration.to_dict() == before


def test_undisplayed_fields_and_exact_bounds_survive(qapp, configuration):
    params = SearchParameters(
        search_scope=SearchScope.ALL_ATTRIBUTES,
        include_mime_types={"application/pdf"},
        date_from=datetime.fromisoformat("2024-01-02T10:30:00"),
        date_to=datetime.fromisoformat("2024-02-03T12:45:00"),
        date_criteria="created", size_min=1025, size_max=2049,
    )
    configuration.search_parameters = params
    widget = FolderConfigurationDialog(config=configuration)
    result = widget.get_configuration().search_parameters
    for field in ("search_scope", "include_mime_types", "date_from", "date_to", "date_criteria", "size_min", "size_max"):
        assert getattr(result, field) == getattr(params, field)
    widget.close()


def test_unbounded_dates_remain_unbounded(dialog):
    result = dialog.get_configuration().search_parameters
    assert result.date_from is None
    assert result.date_to is None
    assert result.size_min == 0
    assert result.size_max is None


def test_enabled_dates_are_serializable_datetimes(dialog):
    dialog.date_from_enabled.setChecked(True)
    dialog.date_to_enabled.setChecked(True)
    dialog.date_from_edit.setDate(QDate(2025, 1, 1))
    dialog.date_to_edit.setDate(QDate(2025, 1, 2))
    result = dialog.get_configuration()
    assert result.search_parameters.date_from == datetime.fromisoformat("2025-01-01T00:00:00")
    assert result.search_parameters.date_to == datetime.combine(date(2025, 1, 2), time.max)
    assert FolderConfiguration.from_dict(result.to_dict()).search_parameters.date_to == result.search_parameters.date_to


def test_clearing_extensions_clears_legacy_aliases(qapp, configuration):
    configuration.search_parameters = SearchParameters(include_extensions={"pdf"}, exclude_extensions={"tmp"})
    widget = FolderConfigurationDialog(config=configuration)
    widget.include_ext_edit.setText("")
    widget.exclude_ext_edit.setText("")
    result = widget.get_configuration()
    assert result.search_parameters.include_extensions == set()
    assert result.search_parameters.exclude_extensions == set()
    assert result.search_parameters.file_extensions == []
    assert FolderConfiguration.from_dict(result.to_dict()).search_parameters.include_extensions == set()
    widget.close()


def test_invalid_name_keeps_dialog_open(dialog):
    dialog.name_edit.setText("")
    dialog.accept()
    assert dialog.result() != QDialog.Accepted
    assert "name" in dialog.validation_label.text().lower()


def test_invalid_date_range_keeps_dialog_open(dialog):
    dialog.date_from_enabled.setChecked(True)
    dialog.date_to_enabled.setChecked(True)
    dialog.date_from_edit.setDate(QDate(2025, 2, 1))
    dialog.date_to_edit.setDate(QDate(2025, 1, 1))
    dialog.accept()
    assert dialog.result() != QDialog.Accepted
    assert "Start date" in dialog.validation_label.text()


def test_invalid_size_range_keeps_dialog_open(dialog):
    dialog.size_min_spin.setValue(2048)
    dialog.size_max_spin.setValue(1)
    dialog.accept()
    assert dialog.result() != QDialog.Accepted
    assert "Minimum size" in dialog.validation_label.text()


def test_valid_configuration_accepted(dialog):
    dialog.accept()
    assert dialog.result() == QDialog.Accepted


def test_read_only_dialog(qapp, configuration):
    widget = FolderConfigurationDialog(config=configuration, read_only=True)
    assert not widget.tab_widget.isEnabled()
    assert widget.button_box.standardButtons() == QDialogButtonBox.Close
    widget.accept()
    assert widget.result() != QDialog.Accepted
    widget.close()
