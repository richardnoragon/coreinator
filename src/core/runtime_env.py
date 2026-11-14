"""Runtime environment detection shared by startup-sensitive services.

This module is deliberately dependency-free (standard library only) so it can
be imported from any layer -- including headless tools, release checks, and
tests -- without pulling in PyQt5 or optional integrations.

It answers one question for shared services: *may this process block on
interactive UI?*  Modal dialogs (``QMessageBox.exec_()``) opened from a
headless or automated run either hang forever or crash the Qt platform
plugin, so services such as the global error handler consult
:func:`interactive_dialogs_allowed` before showing one.

Environment variables (all optional):

``COREINATOR_HEADLESS`` (legacy fallback: ``CORE_INATOR_HEADLESS``)
    ``1``/``true`` forces headless mode, ``0``/``false`` forces interactive
    mode even when other signals suggest a headless run.
``QT_QPA_PLATFORM``
    The ``offscreen`` and ``minimal`` Qt platforms cannot show dialogs to a
    person, so they imply headless mode.
``PYTEST_CURRENT_TEST``
    Set by pytest while a test runs; automated runs never wait for a person.
``CI``
    Set by most CI providers.
"""

from __future__ import annotations

import os
from collections.abc import Mapping

HEADLESS_ENV_VAR = "COREINATOR_HEADLESS"
LEGACY_HEADLESS_ENV_VAR = "CORE_INATOR_HEADLESS"
_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}
_HEADLESS_QT_PLATFORMS = {"offscreen", "minimal"}


def _flag(value: str | None) -> bool | None:
    if value is None:
        return None
    normalized = value.strip().lower()
    if normalized in _TRUE:
        return True
    if normalized in _FALSE:
        return False
    return None


def is_headless(environ: Mapping[str, str] | None = None) -> bool:
    """Return True when no person can answer an interactive dialog."""

    env = os.environ if environ is None else environ
    explicit = _flag(env.get(HEADLESS_ENV_VAR))
    if explicit is None:
        explicit = _flag(env.get(LEGACY_HEADLESS_ENV_VAR))
    if explicit is not None:
        return explicit
    platform = env.get("QT_QPA_PLATFORM", "").split(":", 1)[0].strip().lower()
    if platform in _HEADLESS_QT_PLATFORMS:
        return True
    if env.get("PYTEST_CURRENT_TEST"):
        return True
    return bool(_flag(env.get("CI")))


def interactive_dialogs_allowed(environ: Mapping[str, str] | None = None) -> bool:
    """Return True when blocking modal dialogs may be shown."""

    return not is_headless(environ)


__all__ = ["HEADLESS_ENV_VAR", "interactive_dialogs_allowed", "is_headless"]
