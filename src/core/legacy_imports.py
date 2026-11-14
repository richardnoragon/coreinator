"""Canonical module identity for legacy top-level import names.

Historically coreinator (then RFU) put ``src/`` on ``sys.path`` so modules
could be imported either as ``src.core.error_handler`` or as the bare legacy
name ``core.error_handler`` (likewise ``rfu.*`` for ``src.rfu.*``).  Python
treats those as two *different* modules and executes the file twice, which
silently creates duplicate singletons: two error handlers, two audit trails,
two localization services, and so on.

:class:`LegacyImportAliasFinder` keeps the legacy names working while making
them resolve to the *same* module object as the canonical ``src.*`` name.
It is installed once, early, by ``src/__init__.py``.

Aliased names are those that the *running application* already
resolves to ``src/<name>`` (``main.py`` puts ``src/`` first on ``sys.path``).
The repository-root ``core/`` package is a pure shim to ``src.core``; the
older repository-root ``gui/`` package was retired on 2026-10-01, so bare
``gui.*`` imports resolve to ``src.gui.*`` only through this alias (that is,
after ``src`` has been imported).  See ``docs/compatibility/COMPATIBILITY_INVENTORY.md``.

This module must stay standard-library-only: it runs during ``import src``.
"""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys
from collections.abc import Sequence
from types import ModuleType

#: legacy top-level name -> canonical package, plus fallback prefixes tried
#: (in order) when ``<canonical>.<sub>`` does not exist.  The ``core``
#: mapping prefers the repository-root ``src.<sub>`` shim where one exists
#: (for example ``core.config_manager`` resolves to ``src.config_manager``),
#: while still falling back to ``src.core.<sub>`` for the consolidated package.
LEGACY_IMPORT_ALIASES: dict[str, tuple[str, tuple[str, ...]]] = {
    "core": ("src", ("src.core",)),
    "rfu": ("src.rfu", ()),
    "gui": ("src.gui", ()),
    # Names that exist only under src/ (no repository-root module competes).
    "database": ("src.database", ()),
    "file_validator": ("src.file_validator", ()),
    "identity": ("src.identity", ()),
    "log_manager": ("src.log_manager", ()),
    "simple_menu_manager": ("src.simple_menu_manager", ()),
    "tools": ("src.tools", ()),
}

#: Top-level names deliberately *not* aliased because a different module of
#: the same name exists at the repository root (entry point, compatibility
#: shim or data directory).  They can still be double-loaded when both
#: ``src/`` and the repository root are on ``sys.path``; use ``src.<name>``.
NOT_ALIASED = ("main", "tabbed_hub", "config_manager", "config", "utilities", "data")


class _AliasLoader(importlib.abc.Loader):
    def __init__(self, canonical_name: str) -> None:
        self.canonical_name = canonical_name

    def create_module(self, spec: importlib.machinery.ModuleSpec) -> ModuleType:
        # Returning the already-imported canonical module means the import
        # system binds the legacy name to the same object; module attributes
        # (__name__, __spec__, __path__) are preserved because they are set.
        return importlib.import_module(self.canonical_name)

    def exec_module(self, module: ModuleType) -> None:  # pragma: no cover - no-op
        return None


class LegacyImportAliasFinder(importlib.abc.MetaPathFinder):
    """Resolve legacy top-level names to their canonical ``src.*`` modules."""

    def __init__(self, aliases: dict[str, tuple[str, tuple[str, ...]]] | None = None) -> None:
        self.aliases = dict(LEGACY_IMPORT_ALIASES if aliases is None else aliases)

    def canonical_name(self, fullname: str) -> str | None:
        """Return the canonical module name for *fullname*, or None."""

        head, _, rest = fullname.partition(".")
        target = self.aliases.get(head)
        if target is None:
            return None
        canonical_pkg, fallbacks = target
        if not rest:
            return "src.core" if head == "core" else canonical_pkg
        for prefix in (canonical_pkg, *fallbacks):
            candidate = f"{prefix}.{rest}"
            if candidate in sys.modules:
                return candidate
            try:
                if importlib.util.find_spec(candidate) is not None:
                    return candidate
            except (ImportError, ValueError, AttributeError):
                continue
        return None

    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None = None,
        target: ModuleType | None = None,
    ) -> importlib.machinery.ModuleSpec | None:
        canonical = self.canonical_name(fullname)
        if canonical is None or canonical == fullname:
            return None
        loaded = sys.modules.get(canonical)
        if loaded is not None and not isinstance(loaded, ModuleType):
            # A test double replaced the canonical module; do not alias it.
            return None
        if loaded is not None:
            is_package = hasattr(loaded, "__path__")
        else:
            try:
                canonical_spec = importlib.util.find_spec(canonical)
            except (ImportError, ValueError):
                return None  # fall back to the normal path-based import
            if canonical_spec is None:
                return None
            is_package = canonical_spec.submodule_search_locations is not None
        return importlib.machinery.ModuleSpec(
            fullname, _AliasLoader(canonical), is_package=is_package
        )


def install_legacy_import_aliases() -> LegacyImportAliasFinder:
    """Install the alias finder once (idempotent) and reconcile duplicates.

    If a legacy name was imported *before* the finder was installed and the
    canonical module is also loaded, the legacy entry is re-pointed at the
    canonical module so later imports share one instance.
    """

    for finder in sys.meta_path:
        if isinstance(finder, LegacyImportAliasFinder):
            return finder
    finder = LegacyImportAliasFinder()
    sys.meta_path.insert(0, finder)
    for name in list(sys.modules):
        canonical = finder.canonical_name(name) if name.partition(".")[0] in finder.aliases else None
        if canonical and canonical != name and canonical in sys.modules:
            sys.modules[name] = sys.modules[canonical]
    return finder


def duplicate_module_identities(aliased_only: bool = True) -> dict[str, str]:
    """Report loaded modules that exist under both a bare and ``src.`` name.

    Every entry is a module file executed twice.  By default only names
    covered by :data:`LEGACY_IMPORT_ALIASES` are checked (those are
    guaranteed single-identity); pass ``aliased_only=False`` to also see
    the :data:`NOT_ALIASED` hazards.
    """

    finder = LegacyImportAliasFinder()
    duplicates: dict[str, str] = {}
    for name, module in list(sys.modules.items()):
        if name.startswith("src.") or module is None:
            continue
        if aliased_only and name.partition(".")[0] not in LEGACY_IMPORT_ALIASES:
            continue
        canonical_name = finder.canonical_name(name) or f"src.{name}"
        canonical = sys.modules.get(canonical_name)
        if canonical is not None and canonical is not module:
            duplicates[name] = canonical_name
    return duplicates


__all__ = [
    "LEGACY_IMPORT_ALIASES",
    "NOT_ALIASED",
    "LegacyImportAliasFinder",
    "duplicate_module_identities",
    "install_legacy_import_aliases",
]
