"""Project-level candidate-build validation for coreinator.

This module encodes the current release gate in a deterministic, code-driven way.
It intentionally checks the startup path, manifest integrity, and optional
library handling without requiring a full interactive GUI session.
"""

from __future__ import annotations

import importlib
import json
from typing import Any


def _import_main_entrypoint() -> tuple[bool, Any]:
    """Verify the application entry point imports cleanly."""
    try:
        module = importlib.import_module("main")
        return True, {
            "module": module.__name__,
            "has_initialize_database_system": hasattr(module, "initialize_database_system"),
            "has_is_enhanced_pdf_tools_available": hasattr(
                module, "is_enhanced_pdf_tools_available"
            ),
        }
    except Exception as exc:  # pragma: no cover - error path, validated in release logs
        return False, {"error": str(exc)}


def _check_manifest_integrity() -> tuple[bool, Any]:
    """Ensure the manifest registry is seeded and exposes canonical tool entries."""
    try:
        from src.core.tool_manifest import ToolManifestRegistry

        entries = ToolManifestRegistry.builtins()
        if not entries:
            return False, {"error": "No built-in tool manifests registered"}

        ids = {entry.tool_id for entry in entries}
        required = {"file-finder", "pdf-page-administration", "data-anonymizer"}
        missing = sorted(required - ids)

        return (len(missing) == 0, {
            "total_builtins": len(entries),
            "required_missing": missing,
            "sample_ids": sorted(id_ for id_ in ids)[:10],
        })
    except Exception as exc:  # pragma: no cover - error path
        return False, {"error": str(exc)}


def _check_optional_dependency_policy() -> tuple[bool, Any]:
    """Verify the project gracefully degrades when optional modules are unavailable."""
    try:
        from src.core.tool_lifecycle import resolve_tool_class

        missing = resolve_tool_class("definitely.missing.module", "MissingToolClass")
        if missing is not None:
            return False, {"error": "resolve_tool_class returned a class for a missing module"}

        return True, {
            "missing_module_behavior": "returns_none",
            "resolve_tool_class_available": callable(resolve_tool_class),
        }
    except Exception as exc:  # pragma: no cover - error path
        return False, {"error": str(exc)}


def _check_module_identity() -> tuple[bool, Any]:
    """Legacy bare imports must not load a second copy of a src module."""
    try:
        importlib.import_module("main")
        importlib.import_module("core.error_handler")
        importlib.import_module("rfu.localization")
        from src.core.legacy_imports import duplicate_module_identities

        duplicates = duplicate_module_identities()
        return (not duplicates, {"duplicates": duplicates})
    except Exception as exc:  # pragma: no cover - error path
        return False, {"error": str(exc)}


def _check_shared_services() -> tuple[bool, Any]:
    """Every declared Qt-free shared service accessor must resolve."""
    try:
        from src.core.services import get_service, iter_services

        failures = {}
        for spec in iter_services():
            if spec.requires_qt:
                continue
            try:
                get_service(spec.name)
            except Exception as exc:  # pragma: no cover - reported below
                failures[spec.name] = str(exc)
        return (not failures, {"declared": len(iter_services()), "failures": failures})
    except Exception as exc:  # pragma: no cover - error path
        return False, {"error": str(exc)}


def run_candidate_checks() -> dict[str, Any]:
    """Run the release candidate checks and return a machine-readable result."""
    startup_ok, startup_details = _import_main_entrypoint()
    manifest_ok, manifest_details = _check_manifest_integrity()
    optional_dependency_policy_ok, optional_details = _check_optional_dependency_policy()
    module_identity_ok, identity_details = _check_module_identity()
    shared_services_ok, services_details = _check_shared_services()

    result = {
        "startup_ok": startup_ok,
        "tool_manifest_ok": manifest_ok,
        "optional_dependency_policy_ok": optional_dependency_policy_ok,
        "startup": startup_details,
        "tool_manifest": manifest_details,
        "optional_dependency_policy": optional_details,
        "module_identity_ok": module_identity_ok,
        "module_identity": identity_details,
        "shared_services_ok": shared_services_ok,
        "shared_services": services_details,
    }

    result["summary"] = {
        "pass": all([
            startup_ok,
            manifest_ok,
            optional_dependency_policy_ok,
            module_identity_ok,
            shared_services_ok,
        ]),
        "checks": {
            "startup_ok": startup_ok,
            "tool_manifest_ok": manifest_ok,
            "optional_dependency_policy_ok": optional_dependency_policy_ok,
            "module_identity_ok": module_identity_ok,
            "shared_services_ok": shared_services_ok,
        },
    }

    return result


def main() -> int:
    result = run_candidate_checks()
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["summary"]["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
