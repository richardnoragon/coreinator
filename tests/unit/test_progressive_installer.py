"""Planning logic of the progressive installer (scripts/progressive_installer.py).

Only parsing, classification and batch planning are exercised; nothing is
installed and no virtual environment is created.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


@pytest.fixture
def installer(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    monkeypatch.setattr("tempfile.gettempdir", lambda: str(tmp_path))
    for name in ("progressive_installer", "venv_manager", "dependency_resolver"):
        sys.modules.pop(name, None)
    from dependency_resolver import DependencyResolver
    from progressive_installer import ProgressiveInstaller
    from venv_manager import VirtualEnvironmentManager

    # The resolver normally looks every package up on PyPI; stay offline.
    monkeypatch.setattr(
        DependencyResolver,
        "_get_package_info",
        lambda self, name: SimpleNamespace(
            is_available=True, available_versions=["1.0"], requirements=[]
        ),
    )
    logger = logging.getLogger("test.progressive_installer")
    venv_manager = VirtualEnvironmentManager(tmp_path, logger)
    return ProgressiveInstaller(venv_manager, DependencyResolver(logger), logger)


def _write_requirements(path: Path) -> Path:
    path.write_text(
        "# comment\n"
        "PyQt5==5.15.11            # GUI\n"
        "requests==2.32.3\n"
        "numpy==2.2.4\n"
        "pywin32==308; sys_platform==\"win32\"\n"
        "\n",
        encoding="utf-8",
    )
    return path


def test_requirements_are_parsed_into_packages(installer, tmp_path):
    assert installer._parse_requirements(_write_requirements(tmp_path / "requirements.txt"))

    names = {name.lower() for name in installer.packages}
    assert {"pyqt5", "requests", "numpy"} <= names
    assert installer.stats["total_packages"] == len(installer.packages)


def test_missing_requirements_file_is_reported(installer, tmp_path):
    assert installer._parse_requirements(tmp_path / "missing.txt") is False


def test_installation_plan_batches_every_package_once(installer, tmp_path):
    assert installer._parse_requirements(_write_requirements(tmp_path / "requirements.txt"))
    assert installer._create_installation_plan()

    batched = [pkg.name for batch in installer.batches for pkg in batch.packages]
    assert sorted(batched) == sorted(pkg.name for pkg in installer.packages.values())
    assert all(len(batch.packages) <= installer.batch_size for batch in installer.batches)


def test_project_requirements_file_parses(installer):
    requirements = SCRIPTS.parent / "requirements.txt"
    assert installer._parse_requirements(requirements)
    assert len(installer.packages) > 20


def test_plan_keeps_packages_the_resolver_cannot_order(installer, tmp_path, monkeypatch):
    assert installer._parse_requirements(_write_requirements(tmp_path / "requirements.txt"))
    monkeypatch.setattr(
        installer.dependency_resolver, "validate_installation_order", lambda requirements: []
    )

    assert installer._create_installation_plan()

    batched = {pkg.name for batch in installer.batches for pkg in batch.packages}
    assert batched == set(installer.packages)
