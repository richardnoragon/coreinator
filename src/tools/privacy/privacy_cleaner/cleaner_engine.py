"""Qt-free engines behind the Privacy Cleaner tool.

Everything here is conservative by design:

* **Temp cleanup** only removes *regular files* owned by the current user
  whose modification *and* access times are older than an age threshold,
  never follows symbolic links, never crosses into another filesystem or
  another user's directory, skips files a running process holds open (Linux
  ``/proc``), and removes a directory only when it became empty because of
  this cleanup.  Scanning and deleting are separate steps so callers can
  preview (count + size) and ask for confirmation first; the delete step
  re-checks every file before unlinking it.
* **Secure wipe** honours the selected level, refuses links / special files /
  multiply-linked files, and is documented as unreliable on SSDs and
  copy-on-write filesystems.
* **Metadata scrub** strips JPEG/PNG metadata at the container level -- the
  compressed image data is copied byte-for-byte (no re-encoding) -- verifies
  the result decodes, and replaces the file atomically.
* **Browser cache** removal only touches directory names known to be caches.
"""

from __future__ import annotations

import io
import logging
import os
import secrets
import shutil
import stat
import tempfile
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- temp
DEFAULT_TEMP_MIN_AGE_HOURS = 24


@dataclass(frozen=True)
class TempCandidate:
    """A file the temp scan proposes to delete."""

    path: Path
    size: int
    dev: int
    ino: int


@dataclass
class TempScan:
    """Read-only result of :func:`scan_temp_directory`."""

    root: Path
    min_age_seconds: float
    candidates: list[TempCandidate] = field(default_factory=list)
    skipped_recent: int = 0
    skipped_symlinks: int = 0
    skipped_foreign: int = 0
    skipped_in_use: int = 0
    skipped_other: int = 0

    @property
    def total_bytes(self) -> int:
        return sum(candidate.size for candidate in self.candidates)

    def summary(self) -> str:
        return (
            f"{len(self.candidates)} file(s), {format_size(self.total_bytes)} older than "
            f"{self.min_age_seconds / 3600:g} h in {self.root} "
            f"(kept: {self.skipped_recent} recent, {self.skipped_in_use} in use, "
            f"{self.skipped_foreign} owned by other users, {self.skipped_symlinks} links, "
            f"{self.skipped_other} other)"
        )


@dataclass
class DeleteReport:
    """Outcome of a delete step; only what really happened is listed."""

    deleted: list[Path] = field(default_factory=list)
    bytes_freed: int = 0
    removed_dirs: list[Path] = field(default_factory=list)
    skipped: list[tuple[Path, str]] = field(default_factory=list)
    errors: list[tuple[Path, str]] = field(default_factory=list)


def format_size(size: float) -> str:
    """Human readable byte count."""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{value:.1f} PB"


def _current_uid() -> int | None:
    getuid = getattr(os, "getuid", None)
    return getuid() if callable(getuid) else None


def open_paths() -> set[str]:
    """Paths currently held open (or used as cwd) by processes we can inspect.

    Uses ``/proc`` on Linux; returns an empty set elsewhere (on Windows an
    in-use file cannot be deleted anyway and the delete simply fails).
    """
    proc = Path("/proc")
    result: set[str] = set()
    if not proc.is_dir():
        return result
    try:
        pids = [entry for entry in os.listdir(proc) if entry.isdigit()]
    except OSError:
        return result
    for pid in pids:
        base = proc / pid
        try:
            result.add(os.readlink(base / "cwd"))
        except OSError:
            pass
        try:
            fds = os.listdir(base / "fd")
        except OSError:
            continue
        for fd in fds:
            try:
                target = os.readlink(base / "fd" / fd)
            except OSError:
                continue
            if target.startswith("/"):
                result.add(target)
    return result


def _last_used(st: os.stat_result) -> float:
    return max(st.st_mtime, st.st_atime)


def scan_temp_directory(
    root: Path | str | None = None,
    min_age_hours: float = DEFAULT_TEMP_MIN_AGE_HOURS,
    *,
    now: float | None = None,
    in_use: set[str] | None = None,
) -> TempScan:
    """List deletable temp files under *root* (default: the OS temp dir)."""
    root_path = Path(os.path.realpath(root if root is not None else tempfile.gettempdir()))
    scan = TempScan(root=root_path, min_age_seconds=max(min_age_hours, 0) * 3600)
    try:
        root_stat = os.stat(root_path)
    except OSError:
        return scan
    if not stat.S_ISDIR(root_stat.st_mode):
        return scan
    cutoff = (time.time() if now is None else now) - scan.min_age_seconds
    uid = _current_uid()
    busy = open_paths() if in_use is None else in_use

    for dirpath, dirnames, filenames in os.walk(root_path, followlinks=False):
        current = Path(dirpath)
        keep_dirs = []
        for name in dirnames:
            try:
                st = os.lstat(current / name)
            except OSError:
                scan.skipped_other += 1
                continue
            if stat.S_ISLNK(st.st_mode):
                scan.skipped_symlinks += 1
            elif st.st_dev != root_stat.st_dev:
                scan.skipped_other += 1
            elif uid is not None and st.st_uid != uid:
                scan.skipped_foreign += 1
            else:
                keep_dirs.append(name)
        dirnames[:] = keep_dirs

        for name in filenames:
            path = current / name
            try:
                st = os.lstat(path)
            except OSError:
                scan.skipped_other += 1
                continue
            if stat.S_ISLNK(st.st_mode):
                scan.skipped_symlinks += 1
            elif not stat.S_ISREG(st.st_mode) or st.st_dev != root_stat.st_dev:
                scan.skipped_other += 1
            elif uid is not None and st.st_uid != uid:
                scan.skipped_foreign += 1
            elif _last_used(st) > cutoff:
                scan.skipped_recent += 1
            elif str(path) in busy:
                scan.skipped_in_use += 1
            else:
                scan.candidates.append(TempCandidate(path, st.st_size, st.st_dev, st.st_ino))
    return scan


def delete_temp_candidates(
    scan: TempScan, *, now: float | None = None, in_use: set[str] | None = None
) -> DeleteReport:
    """Delete the files of a previous scan, re-checking each one first."""
    report = DeleteReport()
    cutoff = (time.time() if now is None else now) - scan.min_age_seconds
    uid = _current_uid()
    busy = open_paths() if in_use is None else in_use
    touched_dirs: set[Path] = set()

    for candidate in scan.candidates:
        path = candidate.path
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            report.skipped.append((path, "already gone"))
            continue
        except OSError as exc:
            report.errors.append((path, str(exc)))
            continue
        if (
            not stat.S_ISREG(st.st_mode)
            or (st.st_dev, st.st_ino) != (candidate.dev, candidate.ino)
            or (uid is not None and st.st_uid != uid)
        ):
            report.skipped.append((path, "changed since preview"))
            continue
        if _last_used(st) > cutoff:
            report.skipped.append((path, "used since preview"))
            continue
        if str(path) in busy:
            report.skipped.append((path, "in use"))
            continue
        try:
            path.unlink()
        except OSError as exc:
            report.errors.append((path, str(exc)))
            continue
        report.deleted.append(path)
        report.bytes_freed += st.st_size
        touched_dirs.add(path.parent)

    _remove_emptied_dirs(scan.root, touched_dirs, busy, report)
    return report


def _remove_emptied_dirs(
    root: Path, touched: Iterable[Path], busy: set[str], report: DeleteReport
) -> None:
    """Remove directories (below *root*) that our deletions left empty."""
    pending = sorted(set(touched), key=lambda p: len(p.parts), reverse=True)
    seen: set[Path] = set()
    while pending:
        directory = pending.pop(0)
        if directory in seen or directory == root or root not in directory.parents:
            continue
        seen.add(directory)
        if str(directory) in busy or directory.is_symlink():
            continue
        try:
            os.rmdir(directory)  # fails unless empty
        except OSError:
            continue
        report.removed_dirs.append(directory)
        pending.append(directory.parent)
        pending.sort(key=lambda p: len(p.parts), reverse=True)


# --------------------------------------------------------------------------- wipe
WIPE_SINGLE = "single"
WIPE_TRIPLE = "triple"
WIPE_DOD = "dod"

#: level -> (label, pass patterns); ``None`` means a pass of random bytes.
WIPE_LEVELS: dict[str, tuple[str, tuple[bytes | None, ...]]] = {
    WIPE_SINGLE: ("Single Pass", (None,)),
    WIPE_TRIPLE: ("Triple Pass", (None, None, None)),
    WIPE_DOD: ("DoD 5220.22-M", (b"\x00", b"\xff", None)),
}

WIPE_STORAGE_NOTE = (
    "Overwriting is not reliable on SSDs, flash media or copy-on-write "
    "filesystems (APFS, Btrfs, ZFS); use full-disk encryption there."
)

_CHUNK = 1024 * 1024


@dataclass
class WipeResult:
    path: Path
    ok: bool
    passes: int
    message: str


def overwrite_pass(handle: BinaryIO, size: int, pattern: bytes | None) -> None:
    """Overwrite *size* bytes from the start of *handle* with one pattern."""
    handle.seek(0)
    remaining = size
    fixed = pattern * _CHUNK if pattern is not None else b""
    while remaining > 0:
        count = min(_CHUNK, remaining)
        handle.write(secrets.token_bytes(count) if pattern is None else fixed[:count])
        remaining -= count
    handle.flush()
    os.fsync(handle.fileno())


def secure_wipe_file(path: Path | str, level: str = WIPE_SINGLE) -> WipeResult:
    """Overwrite a regular file according to *level*, then delete it."""
    target = Path(path)
    if level not in WIPE_LEVELS:
        return WipeResult(target, False, 0, f"unknown wipe level {level!r}")
    patterns = WIPE_LEVELS[level][1]
    try:
        st = os.lstat(target)
    except OSError as exc:
        return WipeResult(target, False, 0, str(exc))
    if stat.S_ISLNK(st.st_mode):
        return WipeResult(target, False, 0, "symbolic link: not followed, not wiped")
    if not stat.S_ISREG(st.st_mode):
        return WipeResult(target, False, 0, "not a regular file")
    if st.st_nlink > 1:
        return WipeResult(
            target, False, 0, "file has other hard links; overwriting would destroy them too"
        )

    passes = 0
    flags = os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(target, flags)
        with os.fdopen(fd, "wb") as handle:
            for pattern in patterns:
                overwrite_pass(handle, st.st_size, pattern)
                passes += 1
            handle.truncate(0)
            handle.flush()
            os.fsync(handle.fileno())
        # Obscure the name before unlinking it.
        renamed = target.with_name(f".wipe-{secrets.token_hex(8)}")
        os.replace(target, renamed)
        renamed.unlink()
    except OSError as exc:
        return WipeResult(target, False, passes, str(exc))
    return WipeResult(target, True, passes, f"{passes} pass(es) written, file removed")


# --------------------------------------------------------------------- metadata
JPEG_SOI = b"\xff\xd8"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_METADATA_CHUNKS = {b"tEXt", b"zTXt", b"iTXt", b"eXIf", b"tIME"}
_ORIENTATION_TAG = 0x0112


@dataclass
class ScrubResult:
    path: Path
    status: str  # "updated" | "unchanged" | "unsupported" | "skipped" | "error"
    message: str


def _jpeg_orientation(data: bytes) -> int | None:
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(data)) as image:
            value = image.getexif().get(_ORIENTATION_TAG)
    except (OSError, ValueError):
        return None
    return int(value) if isinstance(value, int) and value != 1 else None


def _orientation_app1(orientation: int) -> bytes:
    from PIL import Image

    exif = Image.Exif()
    exif[_ORIENTATION_TAG] = orientation
    payload = exif.tobytes()  # starts with b"Exif\0\0"
    return b"\xff\xe1" + (len(payload) + 2).to_bytes(2, "big") + payload


def strip_jpeg_metadata(data: bytes) -> tuple[bytes, list[str]]:
    """Drop EXIF/XMP/IPTC/comment segments and trailing data; keep ICC/JFIF.

    The entropy-coded image data is copied verbatim, so pixels are
    unchanged.  A non-default EXIF orientation is re-added as a minimal EXIF
    block (orientation only) so the picture is not displayed rotated.
    """
    if not data.startswith(JPEG_SOI):
        raise ValueError("not a JPEG file")
    removed: list[str] = []
    header = bytearray(JPEG_SOI)
    index = 2
    insert_at = 2
    body = b""
    while index < len(data):
        if data[index] != 0xFF:
            raise ValueError("corrupt JPEG marker stream")
        start = index
        while index < len(data) and data[index] == 0xFF:
            index += 1
        if index >= len(data):
            raise ValueError("truncated JPEG")
        marker = data[index]
        index += 1
        if marker == 0xD9:  # EOI before any scan
            body = data[start:index]
            break
        if marker == 0xDA:  # SOS: copy image data verbatim up to EOI
            eoi = data.find(b"\xff\xd9", index)
            if eoi < 0:
                raise ValueError("JPEG has no end-of-image marker")
            body = data[start : eoi + 2]
            if eoi + 2 < len(data):
                removed.append(f"{len(data) - eoi - 2} bytes of trailing data")
            break
        if 0xD0 <= marker <= 0xD7 or marker == 0x01:
            header += data[start:index]
            continue
        if index + 2 > len(data):
            raise ValueError("truncated JPEG segment")
        length = int.from_bytes(data[index : index + 2], "big")
        end = index + length
        if length < 2 or end > len(data):
            raise ValueError("corrupt JPEG segment length")
        payload = data[index + 2 : end]
        segment = data[start:end]
        index = end
        if marker == 0xE1:
            removed.append("XMP" if payload.startswith(b"http://ns.adobe.com/xap") else "EXIF")
        elif marker == 0xED:
            removed.append("IPTC/Photoshop")
        elif marker == 0xFE:
            removed.append("comment")
        elif marker == 0xE2 and not payload.startswith(b"ICC_PROFILE\x00"):
            removed.append("APP2 extension")
        elif 0xE3 <= marker <= 0xEC or marker == 0xEF:
            removed.append(f"APP{marker - 0xE0}")
        else:
            header += segment
            if marker == 0xE0:
                insert_at = len(header)
    else:
        raise ValueError("JPEG has no image data")

    if not removed:
        return data, removed
    orientation = _jpeg_orientation(data) if "EXIF" in removed else None
    if orientation is not None:
        header[insert_at:insert_at] = _orientation_app1(orientation)
        removed.append(f"(orientation {orientation} preserved)")
    return bytes(header) + body, removed


def strip_png_metadata(data: bytes) -> tuple[bytes, list[str]]:
    """Drop PNG text/EXIF/time chunks; every other chunk is copied verbatim."""
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("not a PNG file")
    out = bytearray(PNG_SIGNATURE)
    removed: list[str] = []
    index = len(PNG_SIGNATURE)
    while index + 12 <= len(data):
        length = int.from_bytes(data[index : index + 4], "big")
        chunk_type = data[index + 4 : index + 8]
        end = index + 12 + length
        if end > len(data):
            raise ValueError("truncated PNG chunk")
        if chunk_type in _PNG_METADATA_CHUNKS:
            removed.append(chunk_type.decode("ascii"))
        else:
            out += data[index:end]
        index = end
        if chunk_type == b"IEND":
            if index < len(data):
                removed.append(f"{len(data) - index} bytes of trailing data")
            return (bytes(out), removed) if removed else (data, removed)
    raise ValueError("PNG has no IEND chunk")


def _verify_image(original: bytes, cleaned: bytes) -> None:
    try:
        from PIL import Image
    except ImportError:
        return  # structure was validated while stripping
    with Image.open(io.BytesIO(original)) as before, Image.open(io.BytesIO(cleaned)) as after:
        after.load()
        if after.size != before.size:
            raise ValueError("cleaned image has different dimensions")


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Replace *path* with *data* via a same-directory temp file + os.replace."""
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        shutil.copymode(path, tmp)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


_STRIPPERS: dict[str, Callable[[bytes], tuple[bytes, list[str]]]] = {
    "JPEG": strip_jpeg_metadata,
    "PNG": strip_png_metadata,
}


def detect_image_format(head: bytes) -> str | None:
    if head.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if head.startswith(PNG_SIGNATURE):
        return "PNG"
    return None


def scrub_image_metadata(path: Path | str) -> ScrubResult:
    """Strip metadata from a JPEG/PNG in place (lossless, atomic)."""
    target = Path(path)
    if target.is_symlink():
        return ScrubResult(target, "skipped", "symbolic link: not followed")
    if not target.is_file():
        return ScrubResult(target, "error", "not a regular file")
    try:
        data = target.read_bytes()
    except OSError as exc:
        return ScrubResult(target, "error", str(exc))
    kind = detect_image_format(data[:16])
    if kind is None:
        return ScrubResult(target, "unsupported", "only JPEG and PNG images are supported")
    try:
        cleaned, removed = _STRIPPERS[kind](data)
        if not removed:
            return ScrubResult(target, "unchanged", f"{kind}: no metadata found")
        _verify_image(data, cleaned)
        atomic_write_bytes(target, cleaned)
    except (OSError, ValueError) as exc:
        logger.debug("Metadata scrub failed for %s", target, exc_info=True)
        return ScrubResult(target, "error", f"{exc} (file left unchanged)")
    return ScrubResult(target, "updated", f"{kind}: removed {', '.join(removed)}")


# ------------------------------------------------------------------ browser cache
#: Final path components that identify a browser cache directory.
KNOWN_CACHE_DIR_NAMES = frozenset({"Cache", "cache2", "Code Cache", "com.apple.Safari"})


def is_known_cache_dir(path: Path) -> bool:
    return path.name in KNOWN_CACHE_DIR_NAMES and path.is_dir() and not path.is_symlink()


def measure_tree(path: Path) -> tuple[int, int]:
    """(file count, bytes) below *path* without following links."""
    files = 0
    size = 0
    for root, _dirs, names in os.walk(path, followlinks=False):
        for name in names:
            try:
                size += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                continue
            files += 1
    return files, size


def clear_directory_contents(path: Path) -> DeleteReport:
    """Delete everything inside *path* (kept itself); links are not followed."""
    report = DeleteReport()
    if not is_known_cache_dir(path):
        report.errors.append((path, "not a known cache directory; refused"))
        return report
    for root, dirs, names in os.walk(path, topdown=False, followlinks=False):
        current = Path(root)
        for name in names:
            entry = current / name
            try:
                size = os.lstat(entry).st_size
                entry.unlink()
            except OSError as exc:
                report.errors.append((entry, str(exc)))
                continue
            report.deleted.append(entry)
            report.bytes_freed += size
        for name in dirs:
            entry = current / name
            try:
                if entry.is_symlink():
                    entry.unlink()
                else:
                    os.rmdir(entry)
            except OSError as exc:
                report.errors.append((entry, str(exc)))
                continue
            report.removed_dirs.append(entry)
    return report


__all__ = [
    "DEFAULT_TEMP_MIN_AGE_HOURS",
    "KNOWN_CACHE_DIR_NAMES",
    "WIPE_DOD",
    "WIPE_LEVELS",
    "WIPE_SINGLE",
    "WIPE_STORAGE_NOTE",
    "WIPE_TRIPLE",
    "DeleteReport",
    "ScrubResult",
    "TempCandidate",
    "TempScan",
    "WipeResult",
    "atomic_write_bytes",
    "clear_directory_contents",
    "delete_temp_candidates",
    "detect_image_format",
    "format_size",
    "is_known_cache_dir",
    "measure_tree",
    "open_paths",
    "overwrite_pass",
    "scan_temp_directory",
    "scrub_image_metadata",
    "secure_wipe_file",
    "strip_jpeg_metadata",
    "strip_png_metadata",
]
