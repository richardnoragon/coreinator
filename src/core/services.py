"""Explicit registry of coreinator shared services.

The hub, shared services and tool modules meet at a small number of
integration points.  Historically those points were implicit: a tool simply
imported whichever config/log/telemetry module it found first, and several
parallel implementations grew up side by side.  This module is the single,
reviewable declaration of *which module owns each shared service* and *how to
reach it*.

Rules (see ``docs/architecture/MODULE_BOUNDARIES.md``):

* Tools and the hub reach a shared service through its declared accessor
  (``get_service("audit_trail")`` or the accessor named here), never through a
  duplicate implementation.
* Declaring a service here imports nothing.  Resolution is lazy, so this
  module is safe on the startup path and in headless tests.
* ``requires_qt`` services may only be resolved once PyQt5 is importable;
  everything else must resolve without PyQt5.
* ``startup_sensitive`` services are imported on (or near) the ``main.py``
  startup path; changes to them must pass the startup regression suite
  (``tests/regression``).
* ``legacy_aliases`` lists older or duplicate modules that still exist for
  compatibility.  Some forward to the canonical owner; others are divergent
  duplicate implementations awaiting consolidation (tracked in
  ``docs/compatibility/COMPATIBILITY_INVENTORY.md``).  New code must not
  import them.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SharedService:
    """Declaration of one shared service and its canonical owner."""

    name: str
    module: str
    accessor: str
    purpose: str
    layer: str = "core"  # core | gui | rfu | database | config
    requires_qt: bool = False
    startup_sensitive: bool = False
    legacy_aliases: tuple[str, ...] = field(default_factory=tuple)

    @property
    def target(self) -> str:
        return f"{self.module}.{self.accessor}"


_SERVICES: tuple[SharedService, ...] = (
    SharedService(
        "configuration", "src.config.config_manager", "get_config_manager",
        "Persisted application settings (rfu_config.json) and typed accessors.",
        layer="config", startup_sensitive=True,
        legacy_aliases=("src.config_manager", "core.config_manager", "config_manager"),
    ),
    SharedService(
        "logging", "src.log_manager", "get_log_manager",
        "Application log files, rotation and named loggers ('RFU.*').",
        layer="core", startup_sensitive=True,
        legacy_aliases=("src.rfu.log_manager", "src.core.log_manager", "src.core.logging_manager"),
    ),
    SharedService(
        "error_handling", "src.core.error_handler", "get_error_handler",
        "Central error logging, audit + user-facing error dialogs (headless-safe).",
        startup_sensitive=True, legacy_aliases=("core.error_handler",),
    ),
    SharedService(
        "audit_trail", "src.core.audit_trail", "get_audit_trail",
        "Redacted audit events for file, security and config operations.",
    ),
    SharedService(
        "observability", "src.core.observability", "ObservabilityService",
        "Structured error/warning/info records with tool context.",
    ),
    SharedService(
        "telemetry", "src.gui.telemetry", "emit_telemetry",
        "Schema-checked UI telemetry events; never raises into callers.",
        layer="gui",
    ),
    SharedService(
        "operations", "src.core.operations", "operation",
        "Correlated operation timing with one terminal telemetry event.",
    ),
    SharedService(
        "runtime_environment", "src.core.runtime_env", "is_headless",
        "Headless/automation detection; gates modal dialogs.",
        startup_sensitive=True,
    ),
    SharedService(
        "legacy_imports", "src.core.legacy_imports", "install_legacy_import_aliases",
        "Single module identity for legacy bare imports ('core.*', 'gui.*', 'rfu.*', 'tools.*', ...).",
        startup_sensitive=True,
    ),
    SharedService(
        "tool_inventory", "src.core.tool_inventory", "load_inventory",
        "Reads docs/tool-capability-matrix.json, the built-in tool authority.",
        startup_sensitive=True,
    ),
    SharedService(
        "tool_manifest", "src.core.tool_manifest", "ToolManifestRegistry",
        "Registered tool identities, aliases and window constraints.",
        startup_sensitive=True,
    ),
    SharedService(
        "tool_lifecycle", "src.core.tool_lifecycle", "ToolRuntimeTracker",
        "Tool class resolution and runtime bookkeeping with audit events.",
        startup_sensitive=True,
    ),
    SharedService(
        "tool_launch", "src.gui.tool_catalogue", "launch_registered_tool",
        "The only supported way for a hub layout to open a tool window.",
        layer="gui", requires_qt=True,
    ),
    SharedService(
        "tool_plugins", "src.core.tool_plugins", "load_manifest",
        "User-loaded plugin manifests, kept separate from built-ins.",
    ),
    SharedService(
        "plugin_contracts", "src.core.plugin_contracts", "install_contracts",
        "Namespaced plugin preferences, telemetry schemas and menu commands.",
    ),
    SharedService(
        "application_state", "src.core.application_state", "build_application_state",
        "Wires config, logging, audit and lifecycle services for a hub instance.",
        startup_sensitive=True,
    ),
    SharedService(
        "preferences", "src.core.preferences.manager", "PreferenceManager",
        "Typed per-user preferences with legacy JSON/QSettings migration.",
    ),
    SharedService(
        "appearance", "src.core.preferences.uap.service", "UAPService",
        "Unified appearance profile (fonts, geometry) applied to tool windows.",
        requires_qt=True,
    ),
    SharedService(
        "localization", "src.rfu.localization", "service",
        "UI string catalogue, runtime locale switching and widget binding.",
        layer="rfu", requires_qt=True,
    ),
    SharedService(
        "font_tokens", "src.rfu.font_tokens", "get",
        "Named typography tokens applied consistently to widgets.",
        layer="rfu", requires_qt=True,
    ),
    SharedService(
        "database", "src.database.database_manager", "get_database_manager",
        "SQLite access for sessions, usage history and audit persistence.",
        layer="database",
    ),
    SharedService(
        "tool_handoffs", "src.core.tool_handoffs", "handoff",
        "Passing a document artifact from one tool window to another.",
    ),
    SharedService(
        "workflows", "src.core.workflows", "inspect_files",
        "Cancellable, progress-reporting file inspection and report export.",
    ),
)

SHARED_SERVICES: dict[str, SharedService] = {service.name: service for service in _SERVICES}


def get_service_spec(name: str) -> SharedService:
    """Return the declaration for *name* (``KeyError`` if undeclared)."""

    try:
        return SHARED_SERVICES[name]
    except KeyError:
        raise KeyError(f"Undeclared shared service: {name!r}") from None


def get_service(name: str) -> Any:
    """Resolve a declared shared service accessor lazily.

    The attribute is looked up on every call (not cached) so tests that
    monkeypatch the owning module keep working.
    """

    spec = get_service_spec(name)
    module = importlib.import_module(spec.module)
    return getattr(module, spec.accessor)


def iter_services():
    """Return all declarations in declaration order."""

    return list(_SERVICES)


__all__ = [
    "SHARED_SERVICES",
    "SharedService",
    "get_service",
    "get_service_spec",
    "iter_services",
]
