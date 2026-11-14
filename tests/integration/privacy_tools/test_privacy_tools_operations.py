"""Integration tests for ``src.tools.privacy.privacy_tools``.

Moved from ``src/tools/privacy/privacy_tools/tests/`` and rewritten against the
current safety-first tool API (``_count_in_file`` / ``_delete_browser_cookies``
with transactional deletes and optional backups).  Browser cookie stores and
the trash live in ``tmp_path``; the real home directory is never touched.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

from src.tools.privacy.privacy_tools.core.data_locations import DataLocations
from src.tools.privacy.privacy_tools.core.platform_utils import PlatformUtils
from src.tools.privacy.privacy_tools.tools.delete_cookies import DeleteCookiesTool
from src.tools.privacy.privacy_tools.tools.secure_empty_trash import (
    SecureEmptyTrashTool,
)


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("APPDATA", str(home / "AppData" / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))
    return home


def _make_cookie_db(path: Path, browser: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        if browser == DataLocations.FIREFOX:
            conn.execute(
                "CREATE TABLE moz_cookies (host TEXT, name TEXT, value TEXT,"
                " creationTime INTEGER, expiry INTEGER)"
            )
            rows = [
                ("google.com", "a", "1", 1_600_000_000_000_000, 0),
                ("facebook.com", "b", "2", 1_600_000_000_000_000, 0),
                ("example.com", "c", "3", 1_600_000_000_000_000, 0),
            ]
            conn.executemany("INSERT INTO moz_cookies VALUES (?, ?, ?, ?, ?)", rows)
        else:
            conn.execute(
                "CREATE TABLE cookies (host_key TEXT, name TEXT, value TEXT,"
                " creation_utc INTEGER, expires_utc INTEGER)"
            )
            rows = [
                ("google.com", "a", "1", 13_000_000_000_000_000, 0),
                ("facebook.com", "b", "2", 13_000_000_000_000_000, 0),
                ("example.com", "c", "3", 13_000_000_000_000_000, 0),
            ]
            conn.executemany("INSERT INTO cookies VALUES (?, ?, ?, ?, ?)", rows)
    return path


def _rows(path: Path, table: str) -> int:
    with sqlite3.connect(path) as conn:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


@pytest.fixture
def cookie_tool(qapp, tmp_path, monkeypatch):
    """A DeleteCookiesTool whose cookie stores are test databases in tmp_path."""
    tool = DeleteCookiesTool()
    stores = {
        DataLocations.CHROME: [
            _make_cookie_db(tmp_path / "chrome" / "Cookies", DataLocations.CHROME)
        ],
        DataLocations.FIREFOX: [
            _make_cookie_db(
                tmp_path / "firefox" / "cookies.sqlite", DataLocations.FIREFOX
            )
        ],
    }
    running: set[str] = set()
    monkeypatch.setattr(tool, "_cookie_files", lambda browser: stores.get(browser, []))
    monkeypatch.setattr(
        tool.browser_detector, "is_browser_running", lambda browser: browser in running
    )
    tool.test_stores = stores  # type: ignore[attr-defined]
    tool.test_running = running  # type: ignore[attr-defined]
    return tool


class TestPlatformUtils:
    def test_exactly_one_platform_flag(self):
        platform = PlatformUtils.get_platform()
        assert platform in (PlatformUtils.WINDOWS, PlatformUtils.MACOS, PlatformUtils.LINUX)
        flags = [PlatformUtils.is_windows(), PlatformUtils.is_macos(), PlatformUtils.is_linux()]
        assert flags.count(True) == 1

    def test_home_directory_follows_environment(self, _isolated_home):
        assert PlatformUtils.get_home_directory() == _isolated_home

    def test_secure_delete_file(self, tmp_path):
        target = tmp_path / "secret.bin"
        target.write_bytes(b"test content for secure deletion")
        assert PlatformUtils.secure_delete_file(target, passes=1) is True
        assert not target.exists()

    def test_secure_delete_removes_symlink_without_touching_target(self, tmp_path):
        target = tmp_path / "target.txt"
        target.write_text("keep me")
        link = tmp_path / "link.txt"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            pytest.skip("symlinks not supported on this platform")
        assert PlatformUtils.secure_delete_file(link, passes=1) is True
        assert not link.exists()
        assert target.read_text() == "keep me"


class TestDataLocations:
    def test_supported_browsers(self):
        browsers = DataLocations.get_all_supported_browsers()
        for browser in (DataLocations.CHROME, DataLocations.FIREFOX, DataLocations.EDGE):
            assert browser in browsers

    def test_browser_data_paths_are_path_lists(self):
        for browser in DataLocations.get_all_supported_browsers():
            paths = DataLocations.get_browser_data_paths(browser)
            assert isinstance(paths, dict)
            for value in paths.values():
                assert isinstance(value, list)

    def test_browser_executables(self):
        executables = DataLocations.get_browser_executable_names()
        assert executables
        for names in executables.values():
            assert isinstance(names, list) and names


class TestDeleteCookiesTool:
    def test_tool_properties(self, cookie_tool):
        assert cookie_tool.name == "Delete Browser Cookies"
        assert cookie_tool.get_description()
        assert cookie_tool.is_supported() is True

    @pytest.mark.parametrize("browser", [DataLocations.CHROME, DataLocations.FIREFOX])
    def test_count_with_and_without_domain_filter(self, cookie_tool, browser):
        store = cookie_tool.test_stores[browser][0]
        assert cookie_tool._count_in_file(browser, store) == 3
        assert cookie_tool._count_in_file(browser, store, domain_filter="google") == 1
        assert cookie_tool._count_cookies(browser) == 3

    @pytest.mark.parametrize(
        ("browser", "table"),
        [(DataLocations.CHROME, "cookies"), (DataLocations.FIREFOX, "moz_cookies")],
    )
    def test_delete_all_and_filtered(self, cookie_tool, browser, table):
        store = cookie_tool.test_stores[browser][0]
        assert cookie_tool._delete_browser_cookies(browser, domain_filter="facebook") == 1
        assert _rows(store, table) == 2
        assert cookie_tool._delete_browser_cookies(browser) == 2
        assert _rows(store, table) == 0

    def test_days_old_filter_selects_old_cookies(self, cookie_tool):
        store = cookie_tool.test_stores[DataLocations.FIREFOX][0]
        # Fixture rows were created in 2020: all are older than 30 days,
        # none are older than ~100 years.
        assert cookie_tool._count_in_file(DataLocations.FIREFOX, store, days_old=30) == 3
        assert cookie_tool._count_in_file(DataLocations.FIREFOX, store, days_old=36500) == 0

    def test_preview_is_read_only(self, cookie_tool):
        browsers = [DataLocations.CHROME, DataLocations.FIREFOX]
        preview = cookie_tool.preview_operation(browsers=browsers, domain_filter="example")
        assert preview["estimated_cookies"] == {
            DataLocations.CHROME: 1,
            DataLocations.FIREFOX: 1,
        }
        assert preview["browser_status"] == dict.fromkeys(browsers, "ready")
        assert _rows(cookie_tool.test_stores[DataLocations.CHROME][0], "cookies") == 3

    def test_execute_with_backup(self, cookie_tool):
        browsers = [DataLocations.CHROME, DataLocations.FIREFOX]
        result = cookie_tool.execute_operation(browsers=browsers, create_backup=True)
        assert result.success is True
        assert result.items_processed == 6
        assert len(cookie_tool.last_backups) == 2
        for backup in cookie_tool.last_backups:
            assert backup.exists()
            assert backup.parent.name == "privacy_backup"
        chrome_backup = next(b for b in cookie_tool.last_backups if "Cookies" in b.name)
        assert _rows(chrome_backup, "cookies") == 3
        assert _rows(cookie_tool.test_stores[DataLocations.CHROME][0], "cookies") == 0

    def test_execute_refuses_while_browser_running(self, cookie_tool):
        cookie_tool.test_running.add(DataLocations.CHROME)
        result = cookie_tool.execute_operation(browsers=[DataLocations.CHROME])
        assert result.success is False
        assert _rows(cookie_tool.test_stores[DataLocations.CHROME][0], "cookies") == 3
        preview = cookie_tool.preview_operation(browsers=[DataLocations.CHROME])
        assert preview["browser_status"][DataLocations.CHROME] == "running"
        assert preview["warnings"]

    def test_corrupt_store_is_reported_as_error(self, cookie_tool):
        store = cookie_tool.test_stores[DataLocations.CHROME][0]
        store.write_bytes(b"not a sqlite database")
        result = cookie_tool.execute_operation(browsers=[DataLocations.CHROME])
        assert result.success is False
        assert result.errors


class TestSecureEmptyTrashTool:
    def test_tool_properties(self, qapp):
        tool = SecureEmptyTrashTool()
        assert tool.name == "Secure Empty Trash"
        assert tool.get_description()
        assert tool.is_supported() is True

    @pytest.mark.skipif(not sys.platform.startswith("linux"), reason="XDG trash layout")
    def test_preview_and_empty_xdg_trash(self, qapp, _isolated_home):
        trash = _isolated_home / ".local" / "share" / "Trash"
        (trash / "files" / "folder").mkdir(parents=True)
        (trash / "info").mkdir()
        (trash / "files" / "a.txt").write_text("aaa")
        (trash / "files" / "folder" / "b.txt").write_text("bbbb")
        for name in ("a.txt", "folder"):
            (trash / "info" / f"{name}.trashinfo").write_text("[Trash Info]\n")

        tool = SecureEmptyTrashTool()
        preview = tool.preview_operation(secure_delete=False)
        assert sorted(preview["trash_items"]) == ["a.txt", "folder"]
        assert preview["estimated_size"] == 7
        assert (trash / "files" / "a.txt").exists()  # preview is read-only

        result = tool.execute_operation(secure_delete=False)
        assert result.success is True
        assert result.items_processed == 2
        assert list((trash / "files").iterdir()) == []
        assert list((trash / "info").iterdir()) == []

    @pytest.mark.skipif(not sys.platform.startswith("linux"), reason="XDG trash layout")
    def test_missing_trash_is_already_empty(self, qapp):
        result = SecureEmptyTrashTool().execute_operation(secure_delete=False)
        assert result.success is True
        assert result.items_processed == 0
