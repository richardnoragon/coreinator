"""In-memory clipboard history, slots and text analysis (no Qt).

Nothing here is ever written to disk: clipboard history routinely contains
passwords, tokens and other secrets, so it lives only as long as the window.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

DEFAULT_HISTORY_SIZE = 50
MAX_HISTORY_SIZE = 200
MAX_ENTRY_CHARS = 1_000_000  # ignore clipboard text larger than ~1 MB
SLOT_COUNT = 5

# Formats set by password managers / apps asking clipboard tools not to record.
SENSITIVE_FORMATS = (
    "x-kde-passwordManagerHint",
    "application/x-nspasteboard-concealed-type",
    "org.nspasteboard.ConcealedType",
    "ExcludeClipboardContentFromMonitorProcessing",
    "Clipboard Viewer Ignore",
)

_URL_RE = re.compile(r"\b(?:https?|ftp)://[^\s<>\"']+", re.IGNORECASE)
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
_WIN_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]|^\\\\[^\\]+\\")
_POSIX_PATH_RE = re.compile(r"^(?:~|/)[^\s]*$")
_NUMBER_RE = re.compile(r"^[+-]?(?:\d+(?:[.,]\d+)*)(?:[eE][+-]?\d+)?$")
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_\-+/=.]{24,}$")


def is_sensitive(formats: list[str]) -> bool:
    """True when the clipboard owner flagged the content as not-for-history."""

    lowered = {f.lower() for f in formats}
    return any(marker.lower() in lowered for marker in SENSITIVE_FORMATS)


def preview(text: str, limit: int = 80) -> str:
    """One-line preview for list widgets."""

    flat = " ".join(text.split())
    if len(flat) > limit:
        flat = flat[: limit - 1] + "…"
    return flat or "(whitespace only)"


def classify(text: str) -> str:
    """Best-effort content kind of a text entry."""

    stripped = text.strip()
    if not stripped:
        return "whitespace"
    if "\n" in stripped:
        return "multi-line text"
    if _URL_RE.fullmatch(stripped):
        return "URL"
    if _EMAIL_RE.fullmatch(stripped):
        return "email address"
    if _WIN_PATH_RE.match(stripped) or _POSIX_PATH_RE.match(stripped):
        return "file path"
    if _NUMBER_RE.match(stripped):
        return "number"
    if _TOKEN_RE.match(stripped) and any(c.isdigit() for c in stripped):
        return "token-like string"
    return "text"


def text_stats(text: str) -> dict[str, int]:
    return {
        "characters": len(text),
        "words": len(text.split()),
        "lines": len(text.splitlines()) if text else 0,
    }


def analyze_text(text: str) -> list[str]:
    """Human-readable analysis lines for a text value."""

    stats = text_stats(text)
    lines = [
        f"Kind: {classify(text)}",
        f"Characters: {stats['characters']}",
        f"Words: {stats['words']}",
        f"Lines: {stats['lines']}",
        f"Non-ASCII characters: {sum(1 for c in text if ord(c) > 127)}",
        f"UTF-8 size: {len(text.encode('utf-8', errors='replace'))} bytes",
    ]
    urls = _URL_RE.findall(text)
    emails = _EMAIL_RE.findall(text)
    if urls:
        lines.append(f"URLs found: {len(urls)}")
    if emails:
        lines.append(f"Email addresses found: {len(emails)}")
    if classify(text) == "token-like string":
        lines.append(
            "Note: this looks like a key, token or password. It is kept in memory only."
        )
    return lines


@dataclass
class ClipboardHistory:
    """Most-recent-first text history with move-to-front de-duplication."""

    max_size: int = DEFAULT_HISTORY_SIZE
    entries: list[str] = field(default_factory=list)
    copy_counts: Counter[str] = field(default_factory=Counter)
    slots: dict[int, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.max_size = self._clamp(self.max_size)

    @staticmethod
    def _clamp(size: int) -> int:
        return max(1, min(int(size), MAX_HISTORY_SIZE))

    def add(self, text: str) -> bool:
        """Record *text*; return True if the visible history changed."""

        if not text or not text.strip() or len(text) > MAX_ENTRY_CHARS:
            return False
        if self.entries and self.entries[0] == text:
            return False
        self.copy_counts[text] += 1
        if text in self.entries:
            self.entries.remove(text)
        self.entries.insert(0, text)
        self._trim()
        return True

    def set_max_size(self, size: int) -> None:
        self.max_size = self._clamp(size)
        self._trim()

    def _trim(self) -> None:
        for dropped in self.entries[self.max_size :]:
            self.copy_counts.pop(dropped, None)
        del self.entries[self.max_size :]

    def remove(self, index: int) -> str:
        text = self.entries.pop(index)
        self.copy_counts.pop(text, None)
        return text

    def clear(self) -> None:
        self.entries.clear()
        self.copy_counts.clear()

    def clear_all(self) -> None:
        self.clear()
        self.slots.clear()

    def store_slot(self, slot: int, text: str) -> None:
        if not 1 <= slot <= SLOT_COUNT:
            raise ValueError(f"Slot must be between 1 and {SLOT_COUNT}")
        self.slots[slot] = text

    def slot(self, slot: int) -> str | None:
        return self.slots.get(slot)

    def stats(self) -> list[str]:
        if not self.entries:
            return ["History is empty."]
        lengths = [len(e) for e in self.entries]
        kinds = Counter(classify(e) for e in self.entries)
        lines = [
            f"Entries: {len(self.entries)} (limit {self.max_size})",
            f"Total characters: {sum(lengths)}",
            f"Average length: {sum(lengths) / len(lengths):.1f} characters",
            f"Longest entry: {max(lengths)} characters",
            "Kinds: " + ", ".join(f"{k} {v}" for k, v in kinds.most_common()),
        ]
        repeated = [(t, n) for t, n in self.copy_counts.most_common(5) if n > 1]
        if repeated:
            lines.append("Copied more than once:")
            lines.extend(f"  {n}x  {preview(t, 60)}" for t, n in repeated)
        return lines


TextTransform = Callable[[str], str]


def remove_spaces(text: str) -> str:
    return text.replace(" ", "")


def remove_empty_lines(text: str) -> str:
    return "\n".join(line for line in text.split("\n") if line.strip())


def sort_lines(text: str) -> str:
    return "\n".join(sorted(text.split("\n")))


TRANSFORMS: dict[str, tuple[TextTransform, str]] = {
    "upper": (str.upper, "Text converted to UPPERCASE"),
    "lower": (str.lower, "Text converted to lowercase"),
    "title": (str.title, "Text converted to Title Case"),
    "remove_spaces": (remove_spaces, "Spaces removed from text"),
    "remove_empty_lines": (remove_empty_lines, "Empty lines removed"),
    "sort_lines": (sort_lines, "Lines sorted alphabetically"),
}
