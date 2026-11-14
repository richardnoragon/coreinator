"""Read and rewrite document properties of OOXML packages (DOCX, XLSX, PPTX).

Only ``docProps/core.xml`` and ``docProps/custom.xml`` are rewritten.  Every
other member of the package is copied with the same name, order, timestamp,
compression method and uncompressed bytes.  When a package has no
``core.xml``/``custom.xml`` yet, the new part is registered in
``[Content_Types].xml`` and ``_rels/.rels`` (the only case in which those two
members change).

Writes are atomic: the new package is built in a temporary file next to the
original, verified (well-formed XML, the requested values read back, every
other member unchanged) and only then moved over the original with
``os.replace``.  An optional ``.bak`` copy of the original is kept.

Legacy OLE documents (DOC, XLS, PPT) can be read when the optional
``olefile`` package is installed; they cannot be edited.
"""

from __future__ import annotations

import copy
import importlib
import logging
import os
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.core.clock import local_now

logger = logging.getLogger(__name__)

OOXML_EXTENSIONS = frozenset({".docx", ".xlsx", ".pptx"})
OLE_EXTENSIONS = frozenset({".doc", ".xls", ".ppt"})

NS_CP = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
NS_DC = "http://purl.org/dc/elements/1.1/"
NS_DCTERMS = "http://purl.org/dc/terms/"
NS_DCMITYPE = "http://purl.org/dc/dcmitype/"
NS_XSI = "http://www.w3.org/2001/XMLSchema-instance"
NS_CUSTOM = "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
NS_VT = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"

REL_CORE = (
    "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties"
)
REL_CUSTOM = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties"
)
CT_CORE = "application/vnd.openxmlformats-package.core-properties+xml"
CT_CUSTOM = "application/vnd.openxmlformats-officedocument.custom-properties+xml"
CUSTOM_FMTID = "{D5CDD505-2E9C-101B-9397-08002B2CF9AE}"

CORE_PART = "docProps/core.xml"
CUSTOM_PART = "docProps/custom.xml"
CONTENT_TYPES_PART = "[Content_Types].xml"
ROOT_RELS_PART = "_rels/.rels"

#: Editable core properties: display key -> (namespace, local name).  The order
#: is the order in which new elements are appended to ``core.xml``.
CORE_FIELDS: dict[str, tuple[str, str]] = {
    "title": (NS_DC, "title"),
    "subject": (NS_DC, "subject"),
    "creator": (NS_DC, "creator"),
    "keywords": (NS_CP, "keywords"),
    "description": (NS_DC, "description"),
    "category": (NS_CP, "category"),
    "lastModifiedBy": (NS_CP, "lastModifiedBy"),
}

_MAX_PART_BYTES = 5 * 1024 * 1024
_CUSTOM_NAME_RE = re.compile(r"^[^\x00-\x1f]{1,255}$")
_XML_INVALID_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

for _prefix, _uri in (
    ("cp", NS_CP), ("dc", NS_DC), ("dcterms", NS_DCTERMS), ("dcmitype", NS_DCMITYPE),
    ("xsi", NS_XSI), ("vt", NS_VT),
):
    ET.register_namespace(_prefix, _uri)


class OfficeMetadataError(Exception):
    """A document's properties could not be read or written."""


@dataclass
class PropertyUpdate:
    """Requested changes for one document.

    ``core`` maps keys of :data:`CORE_FIELDS` to a new value; an empty string
    removes the property.  ``custom`` adds or changes custom properties and
    ``remove_custom`` deletes them by name.
    """

    core: dict[str, str] = field(default_factory=dict)
    custom: dict[str, str] = field(default_factory=dict)
    remove_custom: list[str] = field(default_factory=list)

    @classmethod
    def from_mapping(cls, updates: Mapping[str, Any]) -> PropertyUpdate:
        """Accept ``{"core": {...}, "custom": {...}, "remove_custom": [...]}``
        or a flat mapping of core keys (``{"title": "..."}``)."""
        if any(key in updates for key in ("core", "custom", "remove_custom")):
            unknown = set(updates) - {"core", "custom", "remove_custom", "backup"}
            if unknown:
                raise OfficeMetadataError(f"Unknown update keys: {sorted(unknown)}")
            core = dict(updates.get("core") or {})
            custom = dict(updates.get("custom") or {})
            remove = list(updates.get("remove_custom") or [])
        else:
            core = {k: v for k, v in updates.items() if k != "backup"}
            custom, remove = {}, []
        update = cls(core=core, custom=custom, remove_custom=remove)
        update.validate()
        return update

    def validate(self) -> None:
        for key, value in self.core.items():
            if key not in CORE_FIELDS:
                raise OfficeMetadataError(f"'{key}' is not an editable core property")
            _check_text(key, value)
        for name, value in self.custom.items():
            if not isinstance(name, str) or not _CUSTOM_NAME_RE.match(name) or not name.strip():
                raise OfficeMetadataError(f"Invalid custom property name: {name!r}")
            _check_text(name, value)
        overlap = set(self.custom) & set(self.remove_custom)
        if overlap:
            raise OfficeMetadataError(
                f"Custom properties both set and removed: {sorted(overlap)}"
            )

    def is_empty(self) -> bool:
        return not (self.core or self.custom or self.remove_custom)


def _check_text(name: str, value: object) -> None:
    if not isinstance(value, str):
        raise OfficeMetadataError(f"Value of '{name}' must be text")
    if _XML_INVALID_CHARS.search(value):
        raise OfficeMetadataError(f"Value of '{name}' contains control characters")


# --------------------------------------------------------------------------- read


def _read_part(archive: zipfile.ZipFile, name: str) -> bytes | None:
    try:
        info = archive.getinfo(name)
    except KeyError:
        return None
    if info.file_size > _MAX_PART_BYTES:
        raise OfficeMetadataError(f"{name} is too large ({info.file_size} bytes)")
    return archive.read(info)


def _parse(data: bytes, part: str) -> ET.Element:
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise OfficeMetadataError(f"{part} is not well-formed XML: {exc}") from exc


def _core_values(root: ET.Element) -> dict[str, str]:
    values: dict[str, str] = {}
    for key, (ns, local) in CORE_FIELDS.items():
        element = root.find(f"{{{ns}}}{local}")
        if element is not None and element.text:
            values[key] = element.text
    return values


def _custom_values(root: ET.Element) -> dict[str, str]:
    values: dict[str, str] = {}
    for prop in root.findall(f"{{{NS_CUSTOM}}}property"):
        name = prop.get("name")
        child = next(iter(prop), None)
        if name and child is not None:
            values[name] = child.text or ""
    return values


def read_ooxml_properties(path: str | os.PathLike[str]) -> dict[str, dict[str, str]]:
    """Return ``{"core": {...}, "custom": {...}}`` for the editable properties."""
    try:
        with zipfile.ZipFile(path) as archive:
            core = _read_part(archive, CORE_PART)
            custom = _read_part(archive, CUSTOM_PART)
    except zipfile.BadZipFile as exc:
        raise OfficeMetadataError(
            "Not a valid OOXML package (password-protected documents are not supported)"
        ) from exc
    return {
        "core": _core_values(_parse(core, CORE_PART)) if core is not None else {},
        "custom": _custom_values(_parse(custom, CUSTOM_PART)) if custom is not None else {},
    }


# -------------------------------------------------------------------------- write


def _new_core_root() -> ET.Element:
    return ET.Element(f"{{{NS_CP}}}coreProperties")


def _apply_core(root: ET.Element, core: Mapping[str, str], touch_modified: bool) -> None:
    for key, value in core.items():
        ns, local = CORE_FIELDS[key]
        element = root.find(f"{{{ns}}}{local}")
        if value == "":
            if element is not None:
                root.remove(element)
            continue
        if element is None:
            element = ET.SubElement(root, f"{{{ns}}}{local}")
        element.text = value
    if touch_modified:
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        modified = root.find(f"{{{NS_DCTERMS}}}modified")
        if modified is None:
            modified = ET.SubElement(root, f"{{{NS_DCTERMS}}}modified")
        modified.set(f"{{{NS_XSI}}}type", "dcterms:W3CDTF")
        modified.text = stamp


def _check_typed_value(vtype: str, name: str, value: str) -> None:
    try:
        if vtype in {"i1", "i2", "i4", "i8", "int", "ui1", "ui2", "ui4", "ui8", "uint"}:
            int(value)
        elif vtype in {"r4", "r8", "decimal"}:
            float(value)
        elif vtype == "bool":
            if value.lower() not in {"true", "false", "1", "0"}:
                raise ValueError(value)
        elif vtype == "filetime":
            datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise OfficeMetadataError(
            f"Custom property '{name}' holds a {vtype} value; {value!r} is not valid"
        ) from exc


def _apply_custom(root: ET.Element, custom: Mapping[str, str], remove: Iterable[str]) -> None:
    props = {p.get("name"): p for p in root.findall(f"{{{NS_CUSTOM}}}property")}
    for name in remove:
        prop = props.pop(name, None)
        if prop is not None:
            root.remove(prop)
    pids = [int(p.get("pid", "1")) for p in props.values() if (p.get("pid") or "").isdigit()]
    next_pid = max([1, *pids]) + 1
    for name, value in custom.items():
        prop = props.get(name)
        if prop is not None:
            child = next(iter(prop), None)
            if child is not None and child.tag.startswith(f"{{{NS_VT}}}"):
                vtype = child.tag.split("}", 1)[1]
                if vtype not in {"lpwstr", "lpstr", "bstr"}:
                    _check_typed_value(vtype, name, value)
                child.text = value
                continue
            for existing in list(prop):
                prop.remove(existing)
        else:
            prop = ET.SubElement(
                root,
                f"{{{NS_CUSTOM}}}property",
                {"fmtid": CUSTOM_FMTID, "pid": str(next_pid), "name": name},
            )
            next_pid += 1
        ET.SubElement(prop, f"{{{NS_VT}}}lpwstr").text = value


def _serialize(root: ET.Element, part: str, default_namespace: str | None = None) -> bytes:
    """Serialize ``root``; elements in ``default_namespace`` are written unprefixed.

    ElementTree's own ``default_namespace`` option rejects un-namespaced
    attributes (which OPC parts use), so the namespace is moved to an explicit
    ``xmlns`` attribute on a copy of the tree instead.
    """
    if default_namespace is not None:
        root = copy.deepcopy(root)
        prefix = f"{{{default_namespace}}}"
        for element in root.iter():
            if isinstance(element.tag, str) and element.tag.startswith(prefix):
                element.tag = element.tag[len(prefix):]
        root.set("xmlns", default_namespace)
    data: bytes = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
    _parse(data, part)  # validate the result is well-formed before it is used
    return data


def _register_part(
    content_types: bytes, rels: bytes, part: str, content_type: str, rel_type: str
) -> tuple[bytes, bytes]:
    ct_root = _parse(content_types, CONTENT_TYPES_PART)
    target = "/" + part
    if not any(o.get("PartName") == target for o in ct_root.findall(f"{{{NS_CT}}}Override")):
        ET.SubElement(
            ct_root, f"{{{NS_CT}}}Override", {"PartName": target, "ContentType": content_type}
        )
    rel_root = _parse(rels, ROOT_RELS_PART)
    rel_elems = rel_root.findall(f"{{{NS_REL}}}Relationship")
    if not any(r.get("Type") == rel_type for r in rel_elems):
        ids = {r.get("Id") for r in rel_elems}
        n = 1
        while f"rId{n}" in ids:
            n += 1
        ET.SubElement(
            rel_root, f"{{{NS_REL}}}Relationship", {"Id": f"rId{n}", "Type": rel_type, "Target": part}
        )
    return (
        _serialize(ct_root, CONTENT_TYPES_PART, NS_CT),
        _serialize(rel_root, ROOT_RELS_PART, NS_REL),
    )


def _backup_path(path: Path) -> Path:
    candidate = path.with_name(path.name + ".bak")
    counter = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.name}.bak{counter}")
        counter += 1
    return candidate


@dataclass
class WriteResult:
    path: Path
    backup: Path | None
    properties: dict[str, dict[str, str]]


def write_ooxml_properties(
    path: str | os.PathLike[str],
    update: PropertyUpdate | Mapping[str, Any],
    *,
    backup: bool = False,
    touch_modified: bool = True,
) -> WriteResult:
    """Apply ``update`` to the package at ``path`` atomically and verify it.

    Raises :class:`OfficeMetadataError` (nothing is changed) when the file is
    not an editable OOXML package, a value is invalid or verification fails.
    """
    target = Path(path)
    if target.suffix.lower() not in OOXML_EXTENSIONS:
        raise OfficeMetadataError(
            f"Editing {target.suffix or 'this file type'} is not supported; "
            "only DOCX, XLSX and PPTX documents can be edited"
        )
    if not isinstance(update, PropertyUpdate):
        update = PropertyUpdate.from_mapping(update)
    update.validate()
    if update.is_empty():
        raise OfficeMetadataError("No property changes were requested")

    try:
        with zipfile.ZipFile(target) as source:
            infos = source.infolist()
            names = [i.filename for i in infos]
            if CONTENT_TYPES_PART not in names:
                raise OfficeMetadataError("Not an OOXML package: [Content_Types].xml is missing")
            if len(set(names)) != len(names):
                raise OfficeMetadataError("The package contains duplicate member names")
            replacements: dict[str, bytes] = {}
            added: dict[str, bytes] = {}

            core_bytes = _read_part(source, CORE_PART)
            if update.core or (touch_modified and core_bytes is not None):
                core_root = (
                    _parse(core_bytes, CORE_PART) if core_bytes is not None else _new_core_root()
                )
                if core_root.tag != f"{{{NS_CP}}}coreProperties":
                    raise OfficeMetadataError("docProps/core.xml has an unexpected root element")
                _apply_core(core_root, update.core, touch_modified)
                (replacements if core_bytes is not None else added)[CORE_PART] = _serialize(
                    core_root, CORE_PART
                )

            if update.custom or update.remove_custom:
                custom_bytes = _read_part(source, CUSTOM_PART)
                if custom_bytes is None and not update.custom:
                    custom_root = None
                else:
                    custom_root = (
                        _parse(custom_bytes, CUSTOM_PART)
                        if custom_bytes is not None
                        else ET.Element(f"{{{NS_CUSTOM}}}Properties")
                    )
                if custom_root is not None:
                    if custom_root.tag != f"{{{NS_CUSTOM}}}Properties":
                        raise OfficeMetadataError(
                            "docProps/custom.xml has an unexpected root element"
                        )
                    _apply_custom(custom_root, update.custom, update.remove_custom)
                    data = _serialize(custom_root, CUSTOM_PART, NS_CUSTOM)
                    (replacements if custom_bytes is not None else added)[CUSTOM_PART] = data

            if added:
                content_types = _read_part(source, CONTENT_TYPES_PART) or b""
                rels = _read_part(source, ROOT_RELS_PART)
                if rels is None:
                    raise OfficeMetadataError("Not an OOXML package: _rels/.rels is missing")
                for part in added:
                    ctype, rtype = (CT_CORE, REL_CORE) if part == CORE_PART else (
                        CT_CUSTOM, REL_CUSTOM
                    )
                    content_types, rels = _register_part(content_types, rels, part, ctype, rtype)
                replacements[CONTENT_TYPES_PART] = content_types
                replacements[ROOT_RELS_PART] = rels

            fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
            os.close(fd)
            tmp_path = Path(tmp_name)
            try:
                with zipfile.ZipFile(tmp_path, "w") as out:
                    out.comment = source.comment
                    for info in infos:
                        replaced = replacements.get(info.filename)
                        member = source.read(info) if replaced is None else replaced
                        out.writestr(_clone_info(info), member)
                    for part, data in added.items():
                        new_info = zipfile.ZipInfo(part, date_time=_now_tuple())
                        new_info.compress_type = zipfile.ZIP_DEFLATED
                        out.writestr(new_info, data)
                _verify(source, tmp_path, update, set(replacements) | set(added))
                shutil.copymode(target, tmp_path)
            except BaseException:
                tmp_path.unlink(missing_ok=True)
                raise
    except zipfile.BadZipFile as exc:
        raise OfficeMetadataError(
            "Not a valid OOXML package (password-protected documents are not supported)"
        ) from exc

    backup_path: Path | None = None
    try:
        if backup:
            backup_path = _backup_path(target)
            shutil.copy2(target, backup_path)
        os.replace(tmp_path, target)
    except OSError:
        tmp_path.unlink(missing_ok=True)
        raise
    return WriteResult(path=target, backup=backup_path, properties=read_ooxml_properties(target))


def _clone_info(info: zipfile.ZipInfo) -> zipfile.ZipInfo:
    clone = zipfile.ZipInfo(info.filename, date_time=info.date_time)
    clone.compress_type = info.compress_type
    clone.comment = info.comment
    clone.create_system = info.create_system
    clone.external_attr = info.external_attr
    clone.internal_attr = info.internal_attr
    return clone


def _now_tuple() -> tuple[int, int, int, int, int, int]:
    now = local_now()
    return (max(now.year, 1980), now.month, now.day, now.hour, now.minute, now.second)


def _verify(
    source: zipfile.ZipFile, written: Path, update: PropertyUpdate, changed: set[str]
) -> None:
    with zipfile.ZipFile(written) as check:
        bad = check.testzip()
        if bad is not None:
            raise OfficeMetadataError(f"Verification failed: member {bad} is corrupt")
        original = [i.filename for i in source.infolist()]
        new_names = [i.filename for i in check.infolist()]
        if new_names[: len(original)] != original:
            raise OfficeMetadataError("Verification failed: member order changed")
        for info in source.infolist():
            if info.filename in changed:
                continue
            if check.read(info.filename) != source.read(info):
                raise OfficeMetadataError(f"Verification failed: {info.filename} changed")
    values = read_ooxml_properties(written)
    for key, value in update.core.items():
        if values["core"].get(key, "") != value:
            raise OfficeMetadataError(f"Verification failed: {key} was not written")
    for name, value in update.custom.items():
        if values["custom"].get(name) != value:
            raise OfficeMetadataError(f"Verification failed: custom property {name} was not written")
    for name in update.remove_custom:
        if name in values["custom"]:
            raise OfficeMetadataError(f"Verification failed: custom property {name} still present")


# ---------------------------------------------------------------------------- OLE

OLE_INSTALL_MESSAGE = (
    "Reading legacy .doc/.xls/.ppt properties needs the optional 'olefile' package "
    "(pip install olefile). Editing legacy formats is not supported."
)

_OLE_BUILT_IN = {
    "title": "title",
    "subject": "subject",
    "author": "creator",
    "keywords": "keywords",
    "comments": "description",
    "category": "category",
    "last_saved_by": "lastModifiedBy",
    "revision_number": "revision",
    "create_time": "created",
    "last_saved_time": "modified",
}
_OLE_DOCUMENT = {
    "creating_application": "application",
    "company": "company",
    "manager": "manager",
    "num_pages": "pages",
    "num_words": "words",
    "num_chars": "characters",
    "total_edit_time": "totalTime",
}


def olefile_available() -> bool:
    try:
        importlib.import_module("olefile")
    except ImportError:
        return False
    return True


def _ole_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bytes):
        try:
            value = value.decode("utf-8")
        except UnicodeDecodeError:
            value = value.decode("cp1252", errors="replace")
    if isinstance(value, datetime):
        return value.isoformat()
    text = str(value).rstrip("\x00").strip()
    return text or None


def read_ole_properties(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Read summary properties of a legacy OLE document with ``olefile``.

    Returns ``{"built_in_properties", "document_properties", "custom_properties",
    "error"}``; ``error`` explains when olefile is missing or the file is not OLE.
    """
    result: dict[str, Any] = {
        "built_in_properties": {},
        "document_properties": {"format": "OLE (legacy Office)"},
        "custom_properties": {},
        "error": None,
    }
    try:
        olefile = importlib.import_module("olefile")
    except ImportError:
        result["error"] = OLE_INSTALL_MESSAGE
        return result
    try:
        if not olefile.isOleFile(str(path)):
            result["error"] = "Not an OLE document (the file may be damaged or misnamed)"
            return result
        ole = olefile.OleFileIO(str(path))
        try:
            meta = ole.get_metadata()
        finally:
            ole.close()
    except (OSError, ValueError) as exc:
        logger.debug("olefile could not read %s", path, exc_info=True)
        result["error"] = f"Could not read OLE properties: {exc}"
        return result
    for attr, key in _OLE_BUILT_IN.items():
        text = _ole_text(getattr(meta, attr, None))
        if text is not None:
            result["built_in_properties"][key] = text
    for attr, key in _OLE_DOCUMENT.items():
        text = _ole_text(getattr(meta, attr, None))
        if text is not None:
            result["document_properties"][key] = text
    return result


__all__ = [
    "CORE_FIELDS",
    "OLE_EXTENSIONS",
    "OLE_INSTALL_MESSAGE",
    "OOXML_EXTENSIONS",
    "OfficeMetadataError",
    "PropertyUpdate",
    "WriteResult",
    "olefile_available",
    "read_ole_properties",
    "read_ooxml_properties",
    "write_ooxml_properties",
]
