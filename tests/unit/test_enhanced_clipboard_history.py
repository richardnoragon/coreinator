"""Unit tests for the Enhanced Clipboard in-memory history and text helpers."""

from __future__ import annotations

import pytest

from src.tools.system.enhanced_clipboard import history as h
from src.tools.system.enhanced_clipboard.history import ClipboardHistory


def test_add_is_most_recent_first_and_skips_consecutive_duplicates():
    hist = ClipboardHistory(10)
    assert hist.add("one") is True
    assert hist.add("two") is True
    assert hist.add("two") is False
    assert hist.entries == ["two", "one"]


def test_add_moves_older_duplicate_to_front():
    hist = ClipboardHistory(10)
    for text in ("a", "b", "c"):
        hist.add(text)
    assert hist.add("a") is True
    assert hist.entries == ["a", "c", "b"]
    assert hist.copy_counts["a"] == 2


def test_history_is_bounded_and_resizable():
    hist = ClipboardHistory(3)
    for i in range(10):
        hist.add(f"item {i}")
    assert hist.entries == ["item 9", "item 8", "item 7"]
    hist.set_max_size(2)
    assert hist.entries == ["item 9", "item 8"]
    assert "item 7" not in hist.copy_counts
    hist.set_max_size(10_000)
    assert hist.max_size == h.MAX_HISTORY_SIZE
    assert ClipboardHistory(0).max_size == 1


def test_blank_and_oversized_text_is_ignored():
    hist = ClipboardHistory()
    assert hist.add("") is False
    assert hist.add("   \n\t") is False
    assert hist.add("x" * (h.MAX_ENTRY_CHARS + 1)) is False
    assert hist.entries == []


def test_remove_clear_and_slots():
    hist = ClipboardHistory()
    hist.add("a")
    hist.add("b")
    assert hist.remove(0) == "b"
    hist.store_slot(1, "slot text")
    hist.clear()
    assert hist.entries == [] and hist.slot(1) == "slot text"
    hist.clear_all()
    assert hist.slot(1) is None
    with pytest.raises(ValueError):
        hist.store_slot(h.SLOT_COUNT + 1, "x")


def test_stats_report_real_numbers():
    hist = ClipboardHistory()
    assert hist.stats() == ["History is empty."]
    for text in ("https://example.org/x", "hello world", "https://example.org/x", "42"):
        hist.add(text)
    lines = "\n".join(hist.stats())
    assert "Entries: 3" in lines
    assert "URL 1" in lines and "number 1" in lines and "text 1" in lines
    assert "2x  https://example.org/x" in lines


@pytest.mark.parametrize(
    "text, kind",
    [
        ("https://example.org/a?b=1", "URL"),
        ("someone@example.org", "email address"),
        ("/usr/local/bin", "file path"),
        ("C:\\Users\\me\\file.txt", "file path"),
        ("-12.5", "number"),
        ("line one\nline two", "multi-line text"),
        ("ghp_abcdefghijklmnopqrstuvwx1234", "token-like string"),
        ("just words", "text"),
        ("   ", "whitespace"),
    ],
)
def test_classify(text, kind):
    assert h.classify(text) == kind


def test_analyze_text_and_stats():
    lines = h.analyze_text("Mail me@example.org or see https://example.org\nthanks é")
    joined = "\n".join(lines)
    assert "Kind: multi-line text" in joined
    assert "Lines: 2" in joined
    assert "URLs found: 1" in joined and "Email addresses found: 1" in joined
    assert "Non-ASCII characters: 1" in joined
    assert h.text_stats("") == {"characters": 0, "words": 0, "lines": 0}
    assert "memory only" in "\n".join(h.analyze_text("fake_clipboard_token_for_testing_1234567890"))


def test_sensitive_formats_and_preview():
    assert h.is_sensitive(["text/plain", "x-kde-passwordManagerHint"])
    assert h.is_sensitive(["org.nspasteboard.ConcealedType"])
    assert not h.is_sensitive(["text/plain", "text/html"])
    assert h.preview("a\n  b") == "a b"
    assert h.preview("x" * 100, 10) == "x" * 9 + "…"
    assert h.preview(" ") == "(whitespace only)"


def test_transforms():
    assert h.TRANSFORMS["upper"][0]("ab") == "AB"
    assert h.remove_spaces("a b c") == "abc"
    assert h.remove_empty_lines("a\n\n  \nb") == "a\nb"
    assert h.sort_lines("b\na\nc") == "a\nb\nc"
