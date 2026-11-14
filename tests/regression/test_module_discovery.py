"""Module discovery and hub-to-tool launch-path regression checks.

The capability matrix (``docs/tool-capability-matrix.json``) is the built-in
tool authority.  These checks keep the matrix, the manifest registry, the
source tree and the hub's legacy launcher methods in agreement -- the
"inventory and runtime import paths drifting apart" risk in ARCHITECTURE.md.
Everything here is static (no tool code is imported) except where noted.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MATRIX = ROOT / "docs" / "tool-capability-matrix.json"


def _rows():
    return json.loads(MATRIX.read_text(encoding="utf-8"))["tools"]


def _module_file(module_path: str) -> Path:
    base = ROOT.joinpath(*module_path.split("."))
    if base.with_suffix(".py").exists():
        return base.with_suffix(".py")
    return base / "__init__.py"


def _defined_or_imported_names(path: Path) -> set:
    tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
            names.add(node.name)
        elif isinstance(node, ast.ImportFrom):
            names.update(alias.asname or alias.name for alias in node.names)
        elif isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
    return names


def test_matrix_metadata_matches_rows():
    matrix = json.loads(MATRIX.read_text(encoding="utf-8"))
    assert matrix["_meta"]["tool_count"] == len(matrix["tools"])


@pytest.mark.parametrize("row", _rows(), ids=lambda row: row["id"])
def test_every_inventory_entry_point_exists_in_source(row):
    path = _module_file(row["module_path"])
    assert path.exists(), f"{row['id']}: module {row['module_path']} not found"
    assert row["class_name"] in _defined_or_imported_names(path), (
        f"{row['id']}: {row['class_name']} is not defined in {path.relative_to(ROOT)}"
    )


def test_inventory_ids_and_names_are_unique():
    rows = _rows()
    for key in ("id", "display_name"):
        values = [row[key] for row in rows]
        assert len(values) == len(set(values)), f"duplicate {key}"


def test_manifest_registry_exposes_exactly_the_inventory():
    from src.core.tool_manifest import ToolManifestRegistry

    builtin_ids = sorted(entry.tool_id for entry in ToolManifestRegistry.builtins())
    assert builtin_ids == sorted(row["id"] for row in _rows())


@pytest.mark.parametrize("row", _rows(), ids=lambda row: row["id"])
def test_manifest_lookup_resolves_id_display_name_and_aliases(row):
    from src.core.tool_manifest import ToolManifestRegistry

    for key in [row["id"], row["display_name"], *row.get("aliases", [])]:
        entry = ToolManifestRegistry.lookup(key)
        assert entry is not None and entry.tool_id == row["id"], key


def test_manifest_entries_carry_no_user_window_state():
    """Tool manifests declare constraints; user geometry belongs to UAP (I2)."""

    from dataclasses import fields

    from src.core.tool_manifest import ToolManifestEntry

    names = {field.name for field in fields(ToolManifestEntry)}
    assert not names & {"window_x", "window_y", "window_width", "window_height"}


def _hub_launcher_delegations():
    tree = ast.parse((ROOT / "src" / "tabbed_hub.py").read_text(encoding="utf-8"))
    hub = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "RFUHub")
    delegations = {}
    for node in hub.body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("open_"):
            continue
        for call in ast.walk(node):
            if (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr == "launch_tool"
                and call.args
                and isinstance(call.args[0], ast.Constant)
            ):
                delegations[node.name] = call.args[0].value
    return delegations


def test_hub_legacy_launchers_delegate_to_registered_tools():
    from src.core.tool_manifest import ToolManifestRegistry

    delegations = _hub_launcher_delegations()
    assert len(delegations) >= 23
    unknown = {name: tool for name, tool in delegations.items()
               if ToolManifestRegistry.lookup(tool) is None}
    assert unknown == {}


def test_hub_does_not_construct_registered_tools_directly():
    """Registered tools are opened only through the manifest launcher.

    Any import of a registered entry-point module from ``src.tabbed_hub``
    (absolute, relative or legacy bare name) means the hub bypasses
    lifecycle, window reuse, telemetry and graceful degradation.
    """

    from tests.regression.import_graph import build_import_graph

    registered = {row["module_path"] for row in _rows()}
    edges, _ = build_import_graph()
    bypasses = sorted(
        f"line {edge.lineno}: {edge.raw_target}"
        for edge in edges
        if edge.source == "src.tabbed_hub" and edge.target in registered
    )
    assert bypasses == []
