"""Compatibility contracts for RFU-era identifiers and settings ownership.

Every identifier in ``src.core.compatibility.LEGACY_IDENTIFIERS`` must still
be present where the inventory says it lives.  Renaming one therefore fails
here until the inventory and docs/compatibility/COMPATIBILITY_INVENTORY.md
record a deliberate migration.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from src.core import compatibility
from src.core.compatibility import LEGACY_IDENTIFIERS

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "item", LEGACY_IDENTIFIERS, ids=lambda item: f"{item.kind}:{item.identifier}"
)
def test_legacy_identifier_is_still_present(item):
    assert item.status in {compatibility.PRESERVED, compatibility.DEPRECATED,
                           compatibility.MIGRATION_PLANNED}
    for location in item.locations:
        path = ROOT / location
        assert path.exists(), f"{location} (declared for {item.identifier!r}) is missing"
        assert item.identifier in path.read_text(encoding="utf-8", errors="replace"), (
            f"{item.identifier!r} no longer appears in {location}; update the "
            "compatibility inventory with a migration plan before renaming it"
        )


def test_inventory_document_lists_every_identifier():
    doc = (ROOT / "docs" / "compatibility" / "COMPATIBILITY_INVENTORY.md").read_text(encoding="utf-8")
    missing = [item.identifier for item in LEGACY_IDENTIFIERS if item.identifier not in doc]
    assert missing == []


def test_qsettings_identity_is_unchanged_by_rebrand():
    from src.core import constants

    assert constants.APP_SETTINGS_NAME == compatibility.APP_SETTINGS_IDENTITY
    assert constants.APP_ORGANIZATION == compatibility.APP_SETTINGS_IDENTITY
    assert constants.APP_NAME == "coreinator"  # display name only


def test_default_storage_names_are_preserved():
    import importlib

    config_manager = importlib.import_module("src.config.config_manager")
    error_handler = importlib.import_module("src.core.error_handler")

    assert config_manager.DEFAULT_CONFIG_FILENAMES[0] == compatibility.CONFIG_FILENAME
    assert error_handler.get_error_handler().log_file.name == compatibility.ERROR_LOG_FILENAME


def test_legacy_import_names_share_module_identity():
    import core.constants
    import core.error_handler
    import rfu.localization
    import src.core.constants
    import src.core.error_handler
    import src.rfu.localization

    assert core is src.core
    assert core.constants is src.core.constants
    assert core.error_handler is src.core.error_handler
    assert rfu.localization is src.rfu.localization


def test_legacy_core_fallback_resolves_like_the_root_shim():
    import core.config_manager
    import src.config_manager

    assert core.config_manager is src.config_manager


def test_root_gui_package_resolves_to_the_canonical_module():
    import gui
    import gui.themes
    import src.gui
    import src.gui.themes

    assert gui is src.gui
    assert gui.themes is src.gui.themes


def test_duplicate_legacy_service_modules_forward_to_canonical_owners():
    import config_manager
    import src.config.config_manager as config_canonical
    import src.core.config_manager as core_config_manager
    import src.core.log_manager as core_log_manager
    import src.core.logging_manager as core_logging_manager
    import src.log_manager as canonical_log_manager

    assert config_manager is config_canonical
    assert core_config_manager is config_canonical
    assert core_log_manager is canonical_log_manager
    assert core_logging_manager is canonical_log_manager


def test_alias_finder_is_installed_once():
    from src.core.legacy_imports import LegacyImportAliasFinder, install_legacy_import_aliases

    install_legacy_import_aliases()
    install_legacy_import_aliases()
    assert sum(isinstance(f, LegacyImportAliasFinder) for f in sys.meta_path) == 1


def test_plugin_preferences_are_namespaced_by_tool():
    from src.core.plugin_contracts import preference_contract

    contract = preference_contract("example-tool", {"fields": {}})
    assert contract.category == "plugin-example-tool"
