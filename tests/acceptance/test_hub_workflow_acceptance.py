import pytest

from src.core.tool_lifecycle import resolve_tool_class
from src.gui.tool_catalogue import launch_registered_tool
from src.tabbed_hub import RFUHub


@pytest.fixture
def acceptance_hub(qapp):
    hub = RFUHub()
    yield hub
    for window in list(getattr(hub, "_catalogue_windows", {}).values()):
        window.close()
    hub.close()


def test_hub_starts_and_file_finder_launches(acceptance_hub):
    tools = acceptance_hub.get_available_tools()
    assert len(tools) >= 1
    assert "File Finder" in tools

    launched = launch_registered_tool(acceptance_hub, "file-finder")
    assert launched is True

    window = acceptance_hub._catalogue_windows["file-finder"]
    assert window.isVisible()
    assert hasattr(window, "health_check")
    assert window.health_check() is True


def test_registered_hub_entry_points_dispatch_via_manifest(monkeypatch, acceptance_hub):
    calls = []

    monkeypatch.setattr(acceptance_hub, "launch_tool", lambda tool_id: calls.append(tool_id) or True)

    assert acceptance_hub.open_network_security() is True
    assert acceptance_hub.open_privacy_cleaner() is True
    assert calls == ["network-connectivity", "privacy-cleaner"]


def _builtin_manifest(tool_id):
    from src.core.tool_manifest import ToolManifestRegistry

    return next(
        (entry for entry in ToolManifestRegistry.builtins() if entry.tool_id == tool_id),
        None,
    )


@pytest.mark.parametrize(
    "tool_id",
    [
        "file-finder",
        "encrypt-decrypt",
        "network-transfer",
        "system-cleanup",
        "security-scanner",
        "system-information",
        "advanced-catalog",
    ],
)
def test_hub_launches_representative_tool_workflows(acceptance_hub, tool_id):
    assert _builtin_manifest(tool_id) is not None, f"{tool_id} must be a registered built-in tool"

    assert launch_registered_tool(acceptance_hub, tool_id) is True
    window = acceptance_hub._catalogue_windows[tool_id]
    assert window.isVisible()


@pytest.mark.parametrize(
    "tool_id",
    [
        "pdf-page-administration",
        "data-anonymizer",
        "network-transfer",
        "software-maintenance",
    ],
)
def test_optional_tool_launches_gracefully_when_dependencies_are_missing(
    acceptance_hub, tool_id
):
    manifest = _builtin_manifest(tool_id)
    assert manifest is not None, f"{tool_id} must be a registered built-in tool"

    # A tool whose optional dependencies are missing must report "not launched"
    # instead of raising; an importable tool must launch.
    expected = resolve_tool_class(manifest.module_path, manifest.class_name) is not None
    assert launch_registered_tool(acceptance_hub, tool_id) is expected


@pytest.mark.parametrize(
    ("launcher", "tool_id"),
    [
        ("open_security_scan", "security-scanner"),
        ("open_system_info", "system-information"),
        ("open_advanced_catalog", "advanced-catalog"),
    ],
)
def test_legacy_hub_entry_points_open_registered_tools(acceptance_hub, launcher, tool_id):
    assert getattr(acceptance_hub, launcher)() is True
    assert acceptance_hub._catalogue_windows[tool_id].isVisible()
