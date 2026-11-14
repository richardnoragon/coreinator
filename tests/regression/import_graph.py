"""Static (AST) import graph of ``src/`` used by boundary regression tests.

Nothing is imported: the graph is built from source so boundary checks run
in milliseconds and work without PyQt5 or optional dependencies.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"

LAYER_PREFIXES: Tuple[Tuple[str, str], ...] = (
    ("src.core", "core"),
    ("src.gui", "gui"),
    ("src.tools", "tools"),
    ("src.rfu", "rfu"),
    ("src.tabbed_hub", "hub"),
    ("src.database", "database"),
    ("src.config", "config"),
)
#: Bare legacy names resolve to src.<name> at runtime (src.core.legacy_imports).
LEGACY_TOP_LEVEL = {
    name: target
    for name, (target, _fallbacks) in __import__(
        "src.core.legacy_imports", fromlist=["LEGACY_IMPORT_ALIASES"]
    ).LEGACY_IMPORT_ALIASES.items()
}


@dataclass(frozen=True)
class ImportEdge:
    source: str          # importing module, e.g. "src.core.operations"
    target: str          # imported module (normalised to src.* when legacy)
    raw_target: str      # as written
    lineno: int
    module_level: bool   # directly in the module body (not in def/class)
    guarded: bool        # inside try/except at module level


def module_name(path: Path) -> str:
    parts = list(path.relative_to(ROOT).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def layer_of(module: str) -> str:
    for prefix, layer in LAYER_PREFIXES:
        if module == prefix or module.startswith(prefix + "."):
            return layer
    if module.startswith("PyQt5"):
        return "qt"
    return "other"


def tool_family(module: str) -> str:
    parts = module.split(".")
    return parts[2] if len(parts) > 2 and parts[:2] == ["src", "tools"] else ""


def module_exists(module: str) -> bool:
    """True when *module* maps to a file, package or namespace directory."""

    base = ROOT.joinpath(*module.split("."))
    return base.with_suffix(".py").exists() or base.is_dir()


def _normalise(name: str) -> str:
    """Map legacy bare names the same way src.core.legacy_imports does."""

    head, _, rest = name.partition(".")
    if head not in LEGACY_TOP_LEVEL:
        return name
    canonical = LEGACY_TOP_LEVEL[head] + ("." + rest if rest else "")
    if rest and head == "core" and not module_exists(canonical) and module_exists("src." + rest):
        return "src." + rest
    return canonical


def _is_test_file(path: Path) -> bool:
    return "tests" in path.parts or path.name.startswith("test_") or "__pycache__" in path.parts


def _walk(body, module, is_pkg, edges, module_level, guarded):
    for node in body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names: List[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif node.level == 0 and node.module:
                names = [node.module]
            elif node.level > 0:
                base = module.split(".") if is_pkg else module.split(".")[:-1]
                base = base[: len(base) - (node.level - 1)]
                names = [".".join(base + ([node.module] if node.module else []))]
            for raw in names:
                edges.append(ImportEdge(module, _normalise(raw), raw, node.lineno,
                                        module_level, guarded))
            continue
        if isinstance(node, ast.Try):
            _walk(node.body, module, is_pkg, edges, module_level, True)
            for handler in node.handlers:
                _walk(handler.body, module, is_pkg, edges, module_level, True)
            _walk(node.orelse, module, is_pkg, edges, module_level, guarded)
            _walk(node.finalbody, module, is_pkg, edges, module_level, guarded)
        elif isinstance(node, ast.If):
            _walk(node.body, module, is_pkg, edges, module_level, guarded)
            _walk(node.orelse, module, is_pkg, edges, module_level, guarded)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
                               ast.With, ast.For, ast.While)):
            _walk(getattr(node, "body", []), module, is_pkg, edges, False, guarded)
            _walk(getattr(node, "orelse", []), module, is_pkg, edges, False, guarded)
            for extra in ("handlers", "finalbody"):
                _walk(getattr(node, extra, []), module, is_pkg, edges, False, guarded)
        elif hasattr(node, "body") and isinstance(getattr(node, "body"), list):
            _walk(node.body, module, is_pkg, edges, False, guarded)


@lru_cache(maxsize=1)
def build_import_graph() -> Tuple[Tuple[ImportEdge, ...], Tuple[str, ...]]:
    """Return (edges, unparsable_files) for every non-test module under src/."""

    edges: List[ImportEdge] = []
    unparsable: List[str] = []
    for path in sorted(SRC.rglob("*.py")):
        if _is_test_file(path):
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            unparsable.append(str(path.relative_to(ROOT)))
            continue
        _walk(tree.body, module_name(path), path.name == "__init__.py", edges, True, False)
    return tuple(edges), tuple(unparsable)


def edges_between(source_layer: str, target_layer: str):
    edges, _ = build_import_graph()
    return [edge for edge in edges
            if layer_of(edge.source) == source_layer and layer_of(edge.target) == target_layer]
