"""Import-boundary regression checks (static, no tool code is imported).

These encode the module-boundary rules in docs/architecture/MODULE_BOUNDARIES.md.
Rules without an allowlist are hard rules.  Rules with an allowlist are
*ratchets*: existing debt is listed explicitly and may only shrink -- a new
violation fails the test, and fixing a listed one requires deleting its
allowlist entry (the test reports stale entries too).
"""

from __future__ import annotations

from tests.regression.import_graph import (
    LEGACY_TOP_LEVEL,
    build_import_graph,
    edges_between,
    layer_of,
    module_exists,
    tool_family,
)

#: Imports of src.* modules that do not exist (dead or half-migrated code).
#: Most are guarded and fail silently at runtime; see the compatibility
#: inventory.  Shrink this list by fixing or deleting the import.
KNOWN_UNRESOLVED_IMPORTS = set()

#: Modules that still use bare legacy names (core., gui., rfu., tools., ...),
#: all inside try/except fallback chains.  They work through
#: src.core.legacy_imports;
#: new modules must import src.* directly.
BARE_LEGACY_IMPORT_MODULES = set()

#: Core modules that are Qt adapters by design and import PyQt5 unguarded.
QT_BOUND_CORE_MODULES = {
    "src.core.preferences.qt_adapter",
    "src.core.tool_interface_validator",
}

#: Core -> GUI edges (core must not depend on the GUI layer).
KNOWN_CORE_TO_GUI: set[tuple[str, str]] = set()

#: Hub -> tool imports for tools that are *not* in the capability matrix
#: (legacy launchers and hub tabs).  Registered tools must go through the
#: manifest launcher -- enforced in test_module_discovery.
KNOWN_HUB_TO_TOOL_MODULES: set[str] = set()

#: Cross-family tool imports.  All current entries are relocation shims that
#: keep an old import path alive; new cross-family reuse belongs in a shared
#: service instead.
KNOWN_CROSS_FAMILY_TOOL_IMPORTS: set[tuple[str, str]] = set()


def _pairs(edges):
    return {(edge.source, edge.target) for edge in edges}


def _ratchet(actual: set, allowed: set, what: str):
    new = sorted(actual - allowed)
    stale = sorted(allowed - actual)
    assert not new, f"New {what} (fix it or justify it in the allowlist): {new}"
    assert not stale, f"Allowlisted {what} no longer exist -- delete these entries: {stale}"


def test_all_of_src_parses():
    _, unparsable = build_import_graph()
    assert unparsable == ()


def test_core_never_imports_tools_hub_or_entry_point():
    edges, _ = build_import_graph()
    offending = [
        (edge.source, edge.target, edge.lineno)
        for edge in edges
        if layer_of(edge.source) == "core"
        and (layer_of(edge.target) in {"tools", "hub"} or edge.target == "main")
    ]
    assert offending == []


def test_tools_never_import_the_hub_or_entry_point():
    edges, _ = build_import_graph()
    offending = [
        (edge.source, edge.target, edge.lineno)
        for edge in edges
        if layer_of(edge.source) == "tools"
        and (layer_of(edge.target) == "hub" or edge.target in {"main", "src.main"})
    ]
    assert offending == []


def test_shared_gui_and_rfu_layers_never_import_tool_modules():
    offending = _pairs(edges_between("gui", "tools")) | _pairs(edges_between("rfu", "tools"))
    assert offending == set()


def test_core_does_not_import_pyqt5_unguarded_outside_qt_adapters():
    offenders = {
        edge.source
        for edge in edges_between("core", "qt")
        if edge.module_level and not edge.guarded
    }
    _ratchet(offenders, QT_BOUND_CORE_MODULES, "unguarded PyQt5 imports in core")


def test_core_to_gui_dependencies_are_ratcheted():
    _ratchet(_pairs(edges_between("core", "gui")), KNOWN_CORE_TO_GUI, "core -> gui imports")


def test_hub_only_imports_unregistered_tools_directly():
    actual = {edge.target for edge in edges_between("hub", "tools")}
    _ratchet(actual, KNOWN_HUB_TO_TOOL_MODULES, "hub -> tool imports")


def test_cross_family_tool_imports_are_ratcheted():
    actual = {
        (edge.source, edge.target)
        for edge in edges_between("tools", "tools")
        if tool_family(edge.source) != tool_family(edge.target)
    }
    _ratchet(actual, KNOWN_CROSS_FAMILY_TOOL_IMPORTS, "cross-family tool imports")


def test_unresolved_internal_imports_are_ratcheted():
    edges, _ = build_import_graph()
    actual = {
        (edge.source, edge.target)
        for edge in edges
        if edge.target.startswith("src.") and not module_exists(edge.target)
    }
    _ratchet(actual, KNOWN_UNRESOLVED_IMPORTS, "imports of non-existent src modules")


def test_bare_legacy_imports_are_ratcheted():
    edges, _ = build_import_graph()
    actual = {edge.source for edge in edges if edge.raw_target.split(".")[0] in LEGACY_TOP_LEVEL}
    _ratchet(actual, BARE_LEGACY_IMPORT_MODULES, "modules using bare legacy imports")
