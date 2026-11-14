"""Secure Delete: symlinks, hard links, special files, folder removal, custom pattern."""

import os
import sys
from unittest.mock import patch

import pytest

from src.core.file_ops.secure_delete_safety import (
    UnsafeTargetError,
    open_for_overwrite,
    parse_hex_pattern,
    plan_deletion,
)
from src.tools.file_operations.secure_delete.secure_delete import (
    DeletionMethod,
    SecureDeleteEngine,
)
from src.tools.file_operations.secure_delete.secure_delete_logic import SecureDeleteLogic

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="POSIX links/FIFOs")


@pytest.fixture
def tree(tmp_path):
    """selected/ with nested folders, plus an outside/ target folder."""
    selected = tmp_path / "selected"
    (selected / "a" / "b").mkdir(parents=True)
    (selected / "top.txt").write_bytes(b"top secret" * 100)
    (selected / "a" / "mid.txt").write_bytes(b"mid secret")
    (selected / "a" / "b" / "deep.txt").write_bytes(b"deep secret")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "victim.txt").write_bytes(b"must survive")
    (outside / "sub").mkdir()
    (outside / "sub" / "keep.txt").write_bytes(b"also must survive")
    return selected, outside


def _engine():
    return SecureDeleteEngine()


# --- symlinks ----------------------------------------------------------------
@posix_only
def test_symlink_to_outside_file_is_unlinked_not_overwritten(tree):
    selected, outside = tree
    os.symlink(outside / "victim.txt", selected / "a" / "link.txt")
    os.symlink(outside / "sub", selected / "dirlink")

    result = _engine().secure_delete_files([str(selected)], DeletionMethod.DOD_5220_22_M)

    assert result.success, result.errors
    assert (outside / "victim.txt").read_bytes() == b"must survive"
    assert (outside / "sub" / "keep.txt").read_bytes() == b"also must survive"
    assert not selected.exists()
    assert result.files_processed == 3
    assert result.symlinks_removed == 2
    assert "targets untouched" in result.message


@posix_only
def test_selected_symlink_itself_only_removes_link(tree):
    _selected, outside = tree
    link = outside.parent / "sel-link"
    os.symlink(outside / "victim.txt", link)
    result = _engine().secure_delete_files([str(link)], DeletionMethod.SINGLE_PASS)
    assert result.success, result.errors
    assert not os.path.lexists(link)
    assert (outside / "victim.txt").read_bytes() == b"must survive"


@posix_only
def test_direct_file_delete_refuses_symlink(tree):
    selected, outside = tree
    link = selected / "l"
    os.symlink(outside / "victim.txt", link)
    engine = _engine()
    res = engine._secure_delete_file(str(link), DeletionMethod.SINGLE_PASS, verify=False)
    assert res.success is False
    assert any("Symbolic link" in e for e in res.errors)
    assert (outside / "victim.txt").read_bytes() == b"must survive"
    with pytest.raises(UnsafeTargetError):
        open_for_overwrite(str(link))


@posix_only
def test_open_for_overwrite_uses_nofollow_against_swaps(tree, monkeypatch):
    """Even if lstat saw a regular file, a symlink swapped in before open() is refused."""
    selected, outside = tree
    path = selected / "top.txt"
    real_lstat = os.lstat
    regular_stat = real_lstat(path)
    path.unlink()
    os.symlink(outside / "victim.txt", path)
    monkeypatch.setattr(os, "lstat", lambda p, *a, **k: regular_stat if str(p) == str(path) else real_lstat(p, *a, **k))
    with pytest.raises(UnsafeTargetError):
        open_for_overwrite(str(path))
    assert (outside / "victim.txt").read_bytes() == b"must survive"


# --- hard links and special files ---------------------------------------------
@posix_only
def test_hard_linked_file_is_skipped_and_other_name_untouched(tree):
    selected, outside = tree
    os.link(outside / "victim.txt", selected / "a" / "hard.txt")

    result = _engine().secure_delete_files([str(selected)], DeletionMethod.DOD_5220_22_M)

    assert result.success is False
    assert (outside / "victim.txt").read_bytes() == b"must survive"
    assert (selected / "a" / "hard.txt").read_bytes() == b"must survive"
    assert any("hard links" in e for e in result.errors)
    assert any("Kept folder" in e for e in result.errors)
    # Everything else went; only the chain holding the skipped file is kept.
    assert not (selected / "top.txt").exists()
    assert not (selected / "a" / "b").exists()
    assert sorted(os.listdir(selected)) == ["a"]
    assert "skipped" in result.message


@posix_only
def test_fifo_is_skipped(tmp_path):
    folder = tmp_path / "f"
    folder.mkdir()
    os.mkfifo(folder / "pipe")
    (folder / "x.txt").write_bytes(b"x")
    result = _engine().secure_delete_files([str(folder)], DeletionMethod.SINGLE_PASS)
    assert result.success is False
    assert any("special file" in e for e in result.errors)
    assert (folder / "pipe").exists() and not (folder / "x.txt").exists()


# --- folder removal ------------------------------------------------------------
def test_whole_tree_removed_bottom_up(tree):
    selected, _ = tree
    (selected / "empty" / "nested").mkdir(parents=True)
    result = _engine().secure_delete_files([str(selected)], DeletionMethod.SINGLE_PASS)
    assert result.success, result.errors
    assert not selected.exists()
    assert result.directories_removed == 5  # selected, a, a/b, empty, empty/nested
    assert selected.parent.exists()


def test_plan_lists_children_before_parents(tree):
    selected, _ = tree
    plan = plan_deletion([str(selected)])
    dirs = plan.directories
    assert dirs[-1] == str(selected)
    assert dirs.index(os.path.join(str(selected), "a", "b")) < dirs.index(os.path.join(str(selected), "a"))


def test_failed_overwrite_does_not_delete_file(tree):
    selected, _ = tree
    engine = _engine()
    with patch.object(engine, "_overwrite_file", return_value=False):
        result = engine.secure_delete_files([str(selected / "top.txt")], DeletionMethod.SINGLE_PASS)
    assert result.success is False
    assert (selected / "top.txt").exists()


def test_verification_failure_reported(tree):
    selected, _ = tree
    engine = _engine()
    with patch.object(engine, "_verify_overwrite", return_value=False):
        result = engine.secure_delete_files([str(selected / "top.txt")], DeletionMethod.SINGLE_PASS, verify=True)
    assert result.success is False
    assert result.verification_passed is False


# --- custom pattern ------------------------------------------------------------
@pytest.mark.parametrize(
    "text,expected",
    [("DE AD BE EF", b"\xde\xad\xbe\xef"), ("deadbeef", b"\xde\xad\xbe\xef"),
     ("0xDE,0xAD", b"\xde\xad"), ("0x5", b"\x05"), ("00:ff", b"\x00\xff")],
)
def test_parse_hex_pattern_valid(text, expected):
    assert parse_hex_pattern(text) == expected


@pytest.mark.parametrize("text", ["", "   ", "ABC", "GG", "zz 11", "00" * 65])
def test_parse_hex_pattern_invalid(text):
    with pytest.raises(ValueError):
        parse_hex_pattern(text)


def test_custom_pattern_is_written(tmp_path):
    target = tmp_path / "c.bin"
    target.write_bytes(b"\x00" * 10)
    engine = _engine()
    passes = engine._get_deletion_passes(DeletionMethod.CUSTOM_PATTERN, b"\xab\xcd\xef")
    assert passes == [b"\xab\xcd\xef"]
    assert engine._execute_overwrite_passes(str(target), passes)
    assert target.read_bytes() == b"\xab\xcd\xef" * 3 + b"\xab"
    assert engine._verify_overwrite(str(target)) is True


def test_custom_pattern_pattern_aligned_across_chunks():
    data = SecureDeleteEngine._pattern_chunk(b"\x01\x02\x03", 4, 4)
    assert data == b"\x02\x03\x01\x02"


def test_custom_pattern_end_to_end_and_missing_pattern(tmp_path):
    target = tmp_path / "c.bin"
    target.write_bytes(b"secret")
    missing = _engine().secure_delete_files([str(target)], DeletionMethod.CUSTOM_PATTERN)
    assert missing.success is False and target.exists()
    ok = _engine().secure_delete_files([str(target)], DeletionMethod.CUSTOM_PATTERN, True, b"\x5a")
    assert ok.success, ok.errors
    assert not target.exists()


# --- standalone SecureDeleteLogic ----------------------------------------------
@posix_only
def test_logic_directory_delete_never_follows_symlinks(tree):
    selected, outside = tree
    os.symlink(outside / "victim.txt", selected / "link.txt")
    os.symlink(outside / "sub", selected / "a" / "dirlink")
    assert SecureDeleteLogic().delete_directory(str(selected), passes=1) is True
    assert not selected.exists()
    assert (outside / "victim.txt").read_bytes() == b"must survive"
    assert (outside / "sub" / "keep.txt").read_bytes() == b"also must survive"


@posix_only
def test_logic_skips_hard_link_and_keeps_folder(tree):
    selected, outside = tree
    os.link(outside / "victim.txt", selected / "hard.txt")
    logic = SecureDeleteLogic()
    assert logic.delete_file(str(selected / "hard.txt"), passes=1) is False
    assert logic.delete_directory(str(selected), passes=1) is False
    assert (outside / "victim.txt").read_bytes() == b"must survive"
    assert (selected / "hard.txt").exists()


@posix_only
def test_security_core_logic_unlinks_symlink_only(tree, qapp):
    from src.tools.security.core.secure_delete_logic import SecureDeleteLogic as CoreLogic

    selected, outside = tree
    link = selected / "l"
    os.symlink(outside / "victim.txt", link)
    logic = CoreLogic()
    logic.shred_file(str(link), passes=1)
    assert not os.path.lexists(link)
    assert (outside / "victim.txt").read_bytes() == b"must survive"


# --- GUI ------------------------------------------------------------------------
@pytest.fixture
def sd_window(qapp):
    from src.tools.file_operations.secure_delete.secure_delete import SecureDeleteGUI

    window = SecureDeleteGUI()
    yield window
    window.close()
    window.deleteLater()


def test_gui_custom_pattern_field_tracks_method(sd_window):
    from src.tools.file_operations.secure_delete.secure_delete import CUSTOM_PATTERN_METHOD

    assert sd_window.dry_run_checkbox.isChecked()
    assert not sd_window.custom_pattern_edit.isEnabled()
    sd_window.method_combo.setCurrentText(CUSTOM_PATTERN_METHOD)
    assert sd_window.custom_pattern_edit.isEnabled()


def test_gui_invalid_custom_pattern_blocks_execution(sd_window, tmp_path, monkeypatch):
    from PyQt5.QtWidgets import QMessageBox

    from src.tools.file_operations.secure_delete.secure_delete import CUSTOM_PATTERN_METHOD

    target = tmp_path / "keep.txt"
    target.write_text("keep")
    sd_window.selected_files = [str(target)]
    sd_window.method_combo.setCurrentText(CUSTOM_PATTERN_METHOD)
    sd_window.custom_pattern_edit.setText("XYZ")
    sd_window.dry_run_checkbox.setChecked(False)
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warnings.append(a[2]))
    calls = []
    monkeypatch.setattr(sd_window, "_perform_secure_deletion", lambda *a: calls.append(a))
    sd_window.secure_delete()
    sd_window._execute_secure_delete()
    assert not calls
    assert warnings and all("Invalid custom pattern" in w for w in warnings)
    assert target.read_text() == "keep"


@posix_only
def test_gui_dry_run_preview_describes_plan(sd_window, tree, monkeypatch):
    from PyQt5.QtWidgets import QMessageBox

    from src.tools.file_operations.secure_delete.secure_delete import CUSTOM_PATTERN_METHOD

    selected, outside = tree
    os.symlink(outside / "victim.txt", selected / "link")
    os.link(outside / "victim.txt", selected / "hard")
    sd_window.selected_files = [str(selected)]
    sd_window.method_combo.setCurrentText(CUSTOM_PATTERN_METHOD)
    sd_window.custom_pattern_edit.setText("de ad")
    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: shown.append(a[2]))
    assert sd_window._confirm_secure_delete() is False
    text = shown[-1]
    assert "No files will be changed" in text
    assert "(DE AD)" in text
    assert "Files to overwrite and delete: 3" in text
    assert "Symbolic links to remove (targets untouched): 1" in text
    assert "hard links" in text
    assert (selected / "top.txt").exists()


def test_gui_passes_pattern_to_engine(sd_window, tmp_path, monkeypatch):
    from src.tools.file_operations.secure_delete.secure_delete import CUSTOM_PATTERN_METHOD

    sd_window.method_combo.setCurrentText(CUSTOM_PATTERN_METHOD)
    sd_window.custom_pattern_edit.setText("0xAB")
    calls = []
    monkeypatch.setattr(sd_window, "_perform_secure_deletion", lambda *a: calls.append(a))
    sd_window._execute_secure_delete()
    assert calls == [(DeletionMethod.CUSTOM_PATTERN, True, b"\xab")]
