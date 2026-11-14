"""Path-safety rules shared by the Secure Delete engines.

Overwriting data in place is only safe when the path names exactly one
regular file.  These helpers enforce that:

* symbolic links are never followed - the link itself is unlinked and its
  target (which may live outside the selected folder) is never opened;
* special files (FIFOs, sockets, device nodes) are skipped;
* regular files with more than one hard link are skipped, because
  overwriting them would destroy the data reachable through the other names;
* folders are walked without following symlinked sub-folders, and removed
  bottom-up with ``os.rmdir`` so only folders that ended up empty go away.
"""

from __future__ import annotations

import errno
import os
import re
import stat
from dataclasses import dataclass, field

# O_NOFOLLOW makes open() fail on a symlink, closing the race between the
# lstat() check and the open().  It does not exist on Windows; there the
# lstat() check plus the post-open fstat() comparison still apply.
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_BINARY = getattr(os, "O_BINARY", 0)

MAX_CUSTOM_PATTERN_BYTES = 64


class UnsafeTargetError(OSError):
    """The path is not a single-link regular file and must not be overwritten."""


def describe_unsafe(path: str, st: os.stat_result) -> str | None:
    """Return a reason why *path* must not be overwritten, or None if it is safe."""
    mode = st.st_mode
    if stat.S_ISLNK(mode):
        return f"Symbolic link (target not touched): {path}"
    if not stat.S_ISREG(mode):
        return f"Skipped special file (not a regular file): {path}"
    if st.st_nlink > 1:
        return (
            f"Skipped {path}: it has {st.st_nlink} hard links; overwriting it "
            "would also destroy the data under its other names"
        )
    return None


def open_for_overwrite(path: str) -> int:
    """Open *path* read/write without following symlinks.

    Returns an OS file descriptor.  Raises :class:`UnsafeTargetError` when the
    path is (or became) a symlink, a special file or a multiply-linked file.
    """
    before = os.lstat(path)
    reason = describe_unsafe(path, before)
    if reason:
        raise UnsafeTargetError(reason)
    try:
        fd = os.open(path, os.O_RDWR | _O_NOFOLLOW | _O_BINARY)
    except OSError as exc:
        # ELOOP on POSIX when the path was swapped for a symlink.
        if exc.errno == errno.ELOOP or os.path.islink(path):
            raise UnsafeTargetError(
                f"Symbolic link (target not touched): {path}"
            ) from exc
        raise
    try:
        after = os.fstat(fd)
        reason = describe_unsafe(path, after)
        if reason is None and (after.st_dev, after.st_ino) != (
            before.st_dev,
            before.st_ino,
        ):
            reason = f"Skipped {path}: the file changed while it was being opened"
        if reason:
            raise UnsafeTargetError(reason)
    except BaseException:
        os.close(fd)
        raise
    return fd


@dataclass
class DeletionPlan:
    """What a secure delete of the selected paths would do."""

    files: list[str] = field(default_factory=list)  # overwrite then remove
    symlinks: list[str] = field(default_factory=list)  # unlink only
    directories: list[str] = field(default_factory=list)  # rmdir, children first
    skipped: list[str] = field(default_factory=list)  # human-readable reasons
    missing: list[str] = field(default_factory=list)  # human-readable reasons

    @property
    def is_empty(self) -> bool:
        return not (self.files or self.symlinks or self.directories)


def _classify_into(plan: DeletionPlan, path: str, st: os.stat_result) -> None:
    mode = st.st_mode
    if stat.S_ISLNK(mode):
        plan.symlinks.append(path)
        return
    reason = describe_unsafe(path, st)
    if reason:
        plan.skipped.append(reason)
    else:
        plan.files.append(path)


def plan_deletion(paths: list[str]) -> DeletionPlan:
    """Expand the user's selection into a :class:`DeletionPlan`.

    Never follows symlinks.  Directories are listed so that every folder
    comes before its parent (safe order for ``os.rmdir``).
    """
    plan = DeletionPlan()
    seen: set[str] = set()

    def _add_once(bucket: list[str], item: str) -> None:
        key = os.path.abspath(item)
        if key not in seen:
            seen.add(key)
            bucket.append(item)

    for raw in paths:
        path = os.fspath(raw)
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            plan.missing.append(f"Path not found: {path}")
            continue
        except OSError as exc:
            plan.skipped.append(f"Cannot inspect {path}: {exc.strerror or exc}")
            continue

        if not stat.S_ISDIR(st.st_mode):
            if os.path.abspath(path) not in seen:
                seen.add(os.path.abspath(path))
                _classify_into(plan, path, st)
            continue

        walked_dirs: list[str] = []

        def _on_error(err: OSError) -> None:
            plan.skipped.append(
                f"Cannot read folder {err.filename}: {err.strerror or err}"
            )

        for root, dirnames, filenames in os.walk(
            path, topdown=True, onerror=_on_error, followlinks=False
        ):
            walked_dirs.append(root)
            descend: list[str] = []
            for name in dirnames:
                full = os.path.join(root, name)
                try:
                    child = os.lstat(full)
                except OSError as exc:
                    plan.skipped.append(f"Cannot inspect {full}: {exc.strerror or exc}")
                    continue
                if stat.S_ISLNK(child.st_mode):
                    _add_once(plan.symlinks, full)
                else:
                    descend.append(name)
            dirnames[:] = descend
            for name in filenames:
                full = os.path.join(root, name)
                if os.path.abspath(full) in seen:
                    continue
                try:
                    child = os.lstat(full)
                except OSError as exc:
                    plan.skipped.append(f"Cannot inspect {full}: {exc.strerror or exc}")
                    continue
                seen.add(os.path.abspath(full))
                _classify_into(plan, full, child)

        # Reversed pre-order: every folder precedes its parent.
        for directory in reversed(walked_dirs):
            _add_once(plan.directories, directory)

    return plan


_HEX_SEPARATORS = re.compile(r"[\s,;:]+")


def parse_hex_pattern(text: str) -> bytes:
    """Parse a user-entered overwrite pattern such as ``"DE AD BE EF"``.

    Accepts hex byte pairs separated by spaces, commas, colons or nothing
    (``deadbeef``), each optionally prefixed with ``0x``.  Raises ValueError
    with a user-facing message on invalid input.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Enter at least one hex byte, e.g. 'DE AD BE EF'.")
    tokens = [t for t in _HEX_SEPARATORS.split(cleaned) if t]
    hex_digits = ""
    for tok in tokens:
        if tok[:2].lower() == "0x":
            tok = tok[2:]
            if len(tok) == 1:
                tok = "0" + tok
        if not tok or len(tok) % 2:
            raise ValueError(
                f"'{tok or text}' is not a whole number of hex bytes "
                "(use two hex digits per byte, e.g. '0F')."
            )
        hex_digits += tok
    try:
        pattern = bytes.fromhex(hex_digits)
    except ValueError:
        raise ValueError(
            "The pattern may only contain hex digits 0-9 and A-F."
        ) from None
    if len(pattern) > MAX_CUSTOM_PATTERN_BYTES:
        raise ValueError(
            f"The pattern is limited to {MAX_CUSTOM_PATTERN_BYTES} bytes."
        )
    return pattern
