"""Privacy family acceptance: Privacy Cleaner, launched through the hub.

Every test is sandboxed: the OS temp directory, the home directory (browser
profiles, trash) and every selected file live under ``tmp_path``.  Process
detection is stubbed so a real running browser on the machine can neither
block nor be affected by the tests.  Confirmations are monkeypatched; the
headless default (decline) is asserted to change nothing.
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

import pytest
from PyQt5.QtWidgets import QFileDialog

from src.gui.tool_catalogue import launch_registered_tool
from src.tabbed_hub import RFUHub
from src.tools.privacy.privacy_cleaner import cleaner_engine
from src.tools.privacy.privacy_tools.core.platform_utils import PlatformUtils

TOOL_ID = "privacy-cleaner"
DAY = 24 * 3600


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    home = tmp_path / "home"
    temp = tmp_path / "os-temp"
    outside = tmp_path / "outside"
    for directory in (home, temp, outside):
        directory.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(temp))
    monkeypatch.setattr(
        PlatformUtils, "is_process_running", classmethod(lambda cls, name: False)
    )
    return {"home": home, "temp": temp, "outside": outside}


@pytest.fixture
def cleaner(qapp, sandbox, monkeypatch):
    hub = RFUHub()
    assert launch_registered_tool(hub, TOOL_ID) is True
    window = hub._catalogue_windows[TOOL_ID]
    tool = window.tool_runtime.owner
    picked: list[str] = []
    monkeypatch.setattr(
        QFileDialog, "getOpenFileNames", staticmethod(lambda *a, **k: (list(picked), ""))
    )
    yield tool, picked
    for catalogue_window in list(hub._catalogue_windows.values()):
        catalogue_window.close()
    hub.close()


def _approve(monkeypatch, tool) -> list[str]:
    asked: list[str] = []

    def confirm(title, text):
        asked.append(text)
        return True

    monkeypatch.setattr(tool, "_confirm", confirm)
    return asked


def _age(path: Path, seconds: float) -> None:
    stamp = time.time() - seconds
    os.utime(path, (stamp, stamp), follow_symlinks=False)


# ----------------------------------------------------------------- temp files
def test_temp_cleanup_previews_then_removes_only_old_own_files(cleaner, sandbox, monkeypatch):
    tool, _picked = cleaner
    temp, outside = sandbox["temp"], sandbox["outside"]
    old = temp / "old-session.tmp"
    old.write_bytes(b"x" * 100)
    new = temp / "running-app.tmp"
    new.write_bytes(b"live")
    nested_dir = temp / "build-cache"
    nested_dir.mkdir()
    nested_old = nested_dir / "old.log"
    nested_old.write_bytes(b"y" * 50)
    busy_dir = temp / "active"
    busy_dir.mkdir()
    (busy_dir / "fresh.dat").write_text("fresh")
    precious = outside / "precious.txt"
    precious.write_text("keep me")
    outside_dir = outside / "dir"
    outside_dir.mkdir()
    (outside_dir / "inner.tmp").write_text("keep me too")
    file_link = temp / "link-to-precious.tmp"
    file_link.symlink_to(precious)
    dir_link = temp / "link-to-dir"
    dir_link.symlink_to(outside_dir, target_is_directory=True)
    for path in (old, nested_old, precious, outside_dir / "inner.tmp", file_link, dir_link):
        _age(path, 3 * DAY)

    tool.clear_temp.setChecked(True)
    tool.empty_recycle.setChecked(False)
    tool.temp_age_hours.setValue(24)
    assert not tool.clear_logs.isEnabled() and not tool.clean_registry.isEnabled()

    plan = tool.preview_system_data()
    scan = plan["temp_scan"]
    assert sorted(c.path.name for c in scan.candidates) == ["old-session.tmp", "old.log"]
    assert scan.total_bytes == 150
    assert scan.skipped_symlinks == 2

    # Headless default: the confirmation is declined and nothing changes.
    tool.cleanup_system_data()
    assert old.exists() and nested_old.exists()
    assert "declined automatically" in tool.results_text.toPlainText()

    asked = _approve(monkeypatch, tool)
    tool.cleanup_system_data()
    assert len(asked) == 1 and "2 file(s)" in asked[0]
    assert not old.exists()
    assert not nested_old.exists() and not nested_dir.exists()  # emptied by us
    assert new.read_bytes() == b"live"
    assert (busy_dir / "fresh.dat").exists()
    assert file_link.is_symlink() and dir_link.is_symlink()
    assert precious.read_text() == "keep me"
    assert (outside_dir / "inner.tmp").read_text() == "keep me too"
    assert "deleted 2 file(s)" in tool.results_text.toPlainText()


def test_empty_trash_uses_home_trash_only(cleaner, sandbox, monkeypatch):
    tool, _picked = cleaner
    trash = sandbox["home"] / ".local" / "share" / "Trash"
    (trash / "files").mkdir(parents=True)
    (trash / "info").mkdir()
    (trash / "files" / "old.txt").write_text("trash")
    (trash / "info" / "old.txt.trashinfo").write_text("[Trash Info]\n")
    precious = sandbox["outside"] / "precious.txt"
    precious.write_text("keep")
    (trash / "files" / "link").symlink_to(precious)
    (trash / "info" / "link.trashinfo").write_text("[Trash Info]\n")

    tool.clear_temp.setChecked(False)
    tool.empty_recycle.setChecked(True)
    plan = tool.preview_system_data()
    assert "Trash: 2 item(s)" in "\n".join(plan["lines"])

    _approve(monkeypatch, tool)
    tool.cleanup_system_data()
    assert list((trash / "files").iterdir()) == []
    assert list((trash / "info").iterdir()) == []
    assert precious.read_text() == "keep"


# ---------------------------------------------------------------- secure wipe
@pytest.mark.parametrize(
    ("radio", "expected"),
    [
        ("wipe_single", [None]),
        ("wipe_triple", [None, None, None]),
        ("wipe_dod", [b"\x00", b"\xff", None]),
    ],
)
def test_secure_wipe_honours_level(cleaner, tmp_path, monkeypatch, radio, expected):
    tool, picked = cleaner
    victim = tmp_path / "secret.bin"
    payload = b"TOP-SECRET" * 300
    victim.write_bytes(payload)

    passes: list[bytes | None] = []
    contents: list[bytes] = []
    original = cleaner_engine.overwrite_pass

    def spy(handle, size, pattern):
        original(handle, size, pattern)
        passes.append(pattern)
        contents.append(victim.read_bytes())

    monkeypatch.setattr(cleaner_engine, "overwrite_pass", spy)
    getattr(tool, radio).setChecked(True)
    picked[:] = [str(victim)]
    tool.select_files_for_wiping()
    assert tool.selected_wipe_files == [str(victim)]

    tool.secure_wipe()  # headless: declined
    assert victim.read_bytes() == payload and passes == []

    _approve(monkeypatch, tool)
    tool.secure_wipe()
    assert passes == expected
    assert not victim.exists()
    assert list(tmp_path.glob(".wipe-*")) == []
    for pattern, data in zip(passes, contents, strict=True):
        assert len(data) == len(payload)
        assert b"TOP-SECRET" not in data
        if pattern is not None:
            assert data == pattern * len(payload)
    assert "not reliable on SSDs" in tool.results_text.toPlainText()


def test_secure_wipe_refuses_symlink(cleaner, tmp_path, monkeypatch):
    tool, picked = cleaner
    target = tmp_path / "target.txt"
    target.write_text("must survive")
    link = tmp_path / "link.txt"
    link.symlink_to(target)
    picked[:] = [str(link)]
    tool.select_files_for_wiping()
    _approve(monkeypatch, tool)
    tool.secure_wipe()
    assert target.read_text() == "must survive" and link.is_symlink()
    assert "symbolic link" in tool.results_text.toPlainText()


# ------------------------------------------------------------- metadata scrub
def test_metadata_scrub_is_lossless_and_honest(cleaner, tmp_path, monkeypatch):
    Image = pytest.importorskip("PIL.Image")
    from PIL.PngImagePlugin import PngInfo

    tool, picked = cleaner
    source = Image.new("RGB", (64, 48))
    for x in range(64):
        for y in range(48):
            source.putpixel((x, y), (x * 4, y * 5, (x + y) % 256))
    exif = Image.Exif()
    exif[0x010F] = "SpyCam Inc"  # Make
    exif[0x0131] = "Secret Software 1.0"  # Software
    exif[0x0112] = 6  # Orientation
    icc = b""
    try:
        from PIL import ImageCms

        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    except (ImportError, OSError):
        pass
    jpeg = tmp_path / "photo.jpg"
    source.save(jpeg, "JPEG", quality=90, exif=exif.tobytes(), icc_profile=icc or None,
                comment=b"taken at home")
    with Image.open(jpeg) as before:
        before_pixels = before.tobytes()
        before_quant = before.quantization
    png = tmp_path / "shot.png"
    info = PngInfo()
    info.add_text("Author", "Alice Example")
    source.save(png, "PNG", pnginfo=info)
    text_file = tmp_path / "notes.txt"
    text_file.write_text("Author: Alice")

    picked[:] = [str(jpeg), str(png), str(text_file)]
    tool.select_files_for_scrubbing()
    assert not tool.scrub_documents.isEnabled()
    _approve(monkeypatch, tool)
    tool.scrub_metadata()

    raw = jpeg.read_bytes()
    assert b"SpyCam" not in raw and b"Secret Software" not in raw and b"taken at home" not in raw
    with Image.open(jpeg) as after:
        assert after.size == (64, 48)
        assert after.tobytes() == before_pixels  # image data copied verbatim
        assert after.quantization == before_quant
        assert dict(after.getexif()) == {0x0112: 6}  # only orientation survives
        if icc:
            assert after.info.get("icc_profile") == icc
    with Image.open(png) as after_png:
        assert after_png.text == {}
        assert after_png.tobytes() == source.tobytes()
    assert b"Alice" not in png.read_bytes()
    assert text_file.read_text() == "Author: Alice"
    log = tool.results_text.toPlainText()
    assert f"unsupported: {text_file}" in log
    assert "2 updated" in log and "1 unsupported" in log
    assert list(tmp_path.glob(".*.tmp")) == []


# ------------------------------------------------------------- browser data
def _sqlite(path: Path, script: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(script)
        conn.commit()


def _count(path: Path, sql: str) -> int:
    with closing(sqlite3.connect(path)) as conn:
        return int(conn.execute(sql).fetchone()[0])


def _make_profiles(home: Path, outside: Path) -> dict[str, Path]:
    ff = home / ".mozilla" / "firefox" / "abcd.default-release"
    _sqlite(ff / "cookies.sqlite", """
        CREATE TABLE moz_cookies (id INTEGER PRIMARY KEY, host TEXT, name TEXT,
                                  value TEXT, creationTime INTEGER);
        INSERT INTO moz_cookies (host, name, value, creationTime) VALUES
          ('.example.com', 'sid', '1', 1), ('.tracker.net', 'id', '2', 2),
          ('.news.org', 'pref', '3', 3);
    """)
    _sqlite(ff / "places.sqlite", """
        CREATE TABLE moz_places (id INTEGER PRIMARY KEY, url TEXT, foreign_count INTEGER,
                                 visit_count INTEGER, last_visit_date INTEGER);
        CREATE TABLE moz_historyvisits (id INTEGER PRIMARY KEY, place_id INTEGER,
                                        visit_date INTEGER, visit_type INTEGER);
        CREATE TABLE moz_bookmarks (id INTEGER PRIMARY KEY, fk INTEGER, title TEXT);
        INSERT INTO moz_places VALUES (1, 'https://bank.example/', 1, 4, 100),
                                      (2, 'https://visited.example/', 0, 2, 200),
                                      (3, 'https://files.example/a.zip', 0, 1, 300);
        INSERT INTO moz_historyvisits (place_id, visit_date, visit_type) VALUES
          (1, 100, 1), (2, 200, 1), (2, 201, 1), (3, 300, 7);
        INSERT INTO moz_bookmarks (fk, title) VALUES (1, 'My bank');
    """)
    chrome = home / ".config" / "google-chrome" / "Default"
    _sqlite(chrome / "Network" / "Cookies", """
        CREATE TABLE cookies (host_key TEXT, name TEXT, value TEXT, creation_utc INTEGER);
        INSERT INTO cookies VALUES ('.example.com', 'a', '1', 1), ('.ads.net', 'b', '2', 2);
    """)
    _sqlite(chrome / "History", """
        CREATE TABLE urls (id INTEGER PRIMARY KEY, url TEXT);
        CREATE TABLE visits (id INTEGER PRIMARY KEY, url INTEGER);
        CREATE TABLE downloads (id INTEGER PRIMARY KEY, target_path TEXT);
        CREATE TABLE downloads_url_chains (id INTEGER, chain_index INTEGER, url TEXT);
        INSERT INTO urls (url) VALUES ('https://a.example/'), ('https://b.example/');
        INSERT INTO visits (url) VALUES (1), (2), (2);
        INSERT INTO downloads (target_path) VALUES ('/home/me/Downloads/a.zip');
        INSERT INTO downloads_url_chains VALUES (1, 0, 'https://files.example/a.zip');
    """)
    login = chrome / "Login Data"
    login.write_bytes(b"encrypted-passwords")
    cache = home / ".cache" / "google-chrome" / "Default" / "Cache" / "Cache_Data"
    cache.mkdir(parents=True)
    (cache / "f_000001").write_bytes(b"z" * 2048)
    (cache / "index").write_bytes(b"i" * 10)
    precious = outside / "linked-from-cache.txt"
    precious.write_text("not a cache file")
    (cache / "link").symlink_to(precious)
    return {"ff": ff, "chrome": chrome, "cache": cache.parent, "login": login,
            "precious": precious}


def test_browser_cleanup_previews_refuses_running_and_cleans(cleaner, sandbox, monkeypatch):
    tool, _picked = cleaner
    paths = _make_profiles(sandbox["home"], sandbox["outside"])
    ff, chrome = paths["ff"], paths["chrome"]
    for box in (tool.clear_cookies, tool.clear_cache, tool.clear_history, tool.clear_downloads,
                tool.backup_browser_data):
        box.setChecked(True)
    assert not tool.clear_passwords.isEnabled() and not tool.clear_passwords.isChecked()

    # A running browser blocks everything.
    monkeypatch.setattr(
        PlatformUtils, "is_process_running", classmethod(lambda cls, name: name == "firefox")
    )
    asked = _approve(monkeypatch, tool)
    tool.cleanup_browser_data()
    assert asked == []
    assert _count(ff / "cookies.sqlite", "SELECT COUNT(*) FROM moz_cookies") == 3
    assert "Refused: Firefox is running" in tool.results_text.toPlainText()

    monkeypatch.setattr(
        PlatformUtils, "is_process_running", classmethod(lambda cls, name: False)
    )
    plan = tool.preview_browser_data()
    preview = "\n".join(plan["lines"])
    assert "Cookies — Firefox: 3 item(s)" in preview
    assert "Cookies — Chrome: 2 item(s)" in preview
    assert "Browsing history — Chrome: 2 item(s)" in preview
    assert "Browsing history — Firefox: 4 item(s)" in preview
    assert "Download history — Chrome: 1 item(s)" in preview
    assert "Download history — Firefox: 1 item(s)" in preview
    assert "Cache — Chrome: 3 file(s)" in preview  # 2 files + 1 link
    assert _count(chrome / "Network" / "Cookies", "SELECT COUNT(*) FROM cookies") == 2

    tool.cleanup_browser_data()
    assert len(asked) == 1 and "Cookies — Firefox: 3 item(s)" in asked[0]

    assert _count(ff / "cookies.sqlite", "SELECT COUNT(*) FROM moz_cookies") == 0
    assert _count(chrome / "Network" / "Cookies", "SELECT COUNT(*) FROM cookies") == 0
    assert _count(chrome / "History", "SELECT COUNT(*) FROM urls") == 0
    assert _count(chrome / "History", "SELECT COUNT(*) FROM visits") == 0
    assert _count(chrome / "History", "SELECT COUNT(*) FROM downloads") == 0
    places = ff / "places.sqlite"
    assert _count(places, "SELECT COUNT(*) FROM moz_historyvisits") == 0
    assert _count(places, "SELECT COUNT(*) FROM moz_places") == 1  # bookmarked page kept
    assert _count(places, "SELECT visit_count FROM moz_places WHERE id = 1") == 0
    assert _count(places, "SELECT COUNT(*) FROM moz_bookmarks") == 1

    # Backups hold the original data.
    backup = ff / "privacy_backup" / "cookies.sqlite.backup"
    assert _count(backup, "SELECT COUNT(*) FROM moz_cookies") == 3
    assert backup in tool.last_browser_backups

    # Cache emptied without following the link; passwords untouched.
    assert paths["cache"].is_dir() and list(paths["cache"].iterdir()) == []
    assert paths["precious"].read_text() == "not a cache file"
    assert paths["login"].read_bytes() == b"encrypted-passwords"
    log = tool.results_text.toPlainText()
    assert "Cookies: Deleted 5 cookies from 2 browsers" in log
    assert "Browser cleanup completed." in log


def test_browser_cleanup_reports_locked_database_honestly(cleaner, sandbox, monkeypatch):
    tool, _picked = cleaner
    paths = _make_profiles(sandbox["home"], sandbox["outside"])
    for box in (tool.clear_cache, tool.clear_history, tool.clear_downloads):
        box.setChecked(False)
    tool.clear_cookies.setChecked(True)
    tool.backup_browser_data.setChecked(False)
    _approve(monkeypatch, tool)

    cookie_db = paths["ff"] / "cookies.sqlite"
    with closing(sqlite3.connect(cookie_db)) as holder:
        holder.execute("BEGIN EXCLUSIVE")
        tool.cleanup_browser_data()
        holder.execute("ROLLBACK")

    assert _count(cookie_db, "SELECT COUNT(*) FROM moz_cookies") == 3
    log = tool.results_text.toPlainText()
    assert "completed with errors" in log
    assert "locked" in log
