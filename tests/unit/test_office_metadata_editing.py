"""Tests for editing OOXML document properties and reading legacy OLE files.

All fixtures are minimal OOXML packages built in ``tmp_path`` (no python-docx).
"""

from __future__ import annotations

import os
import stat
import sys
import types
import zipfile
from pathlib import Path

import pytest

from src.tools.metadata.office_metadata import ooxml_properties as op
from src.tools.metadata.office_metadata.ooxml_properties import (
    OfficeMetadataError,
    PropertyUpdate,
    read_ole_properties,
    read_ooxml_properties,
    write_ooxml_properties,
)

CT_TEMPLATE = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/{main}" ContentType="application/vnd.test.main+xml"/>'
    "{extra}</Types>"
)
RELS_TEMPLATE = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
    'relationships/officeDocument" Target="{main}"/>{extra}</Relationships>'
)
CORE_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/'
    'core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" '
    'xmlns:dcterms="http://purl.org/dc/terms/" xmlns:dcmitype="http://purl.org/dc/dcmitype/" '
    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
    "<dc:title>Old title</dc:title><dc:creator>Alice</dc:creator>"
    "<cp:keywords>alpha</cp:keywords>"
    '<dcterms:created xsi:type="dcterms:W3CDTF">2024-01-01T00:00:00Z</dcterms:created>'
    "<cp:revision>3</cp:revision></cp:coreProperties>"
)
CUSTOM_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
    'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
    '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="Client">'
    "<vt:lpwstr>ACME</vt:lpwstr></property>"
    '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="3" name="Count">'
    "<vt:i4>7</vt:i4></property></Properties>"
)
MAIN_PARTS = {
    ".docx": "word/document.xml",
    ".xlsx": "xl/workbook.xml",
    ".pptx": "ppt/presentation.xml",
}


def build_package(
    path: Path, *, core: bool = True, custom: bool = True, extra_members: bool = True
) -> Path:
    main = MAIN_PARTS[path.suffix]
    ct_extra = ""
    rel_extra = ""
    if core:
        ct_extra += (
            '<Override PartName="/docProps/core.xml" '
            'ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        )
        rel_extra += (
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/'
            'relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        )
    if custom:
        ct_extra += (
            '<Override PartName="/docProps/custom.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.custom-properties+xml"/>'
        )
        rel_extra += (
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/'
            '2006/relationships/custom-properties" Target="docProps/custom.xml"/>'
        )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", CT_TEMPLATE.format(main=main, extra=ct_extra),
                    compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("_rels/.rels", RELS_TEMPLATE.format(main=main, extra=rel_extra))
        info = zipfile.ZipInfo(main, date_time=(2020, 5, 17, 8, 30, 0))
        zf.writestr(info, "<root>" + "body " * 200 + "</root>", compress_type=zipfile.ZIP_DEFLATED)
        if extra_members:
            zf.writestr("media/image1.bin", bytes(range(256)) * 4)  # stored, binary
        if core:
            zf.writestr("docProps/core.xml", CORE_XML, compress_type=zipfile.ZIP_DEFLATED)
        if custom:
            zf.writestr("docProps/custom.xml", CUSTOM_XML, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("docProps/app.xml", "<Properties><Application>Test</Application></Properties>")
        zf.comment = b"package comment"
    return path


def members(path: Path) -> dict[str, tuple[bytes, int, tuple]]:
    with zipfile.ZipFile(path) as zf:
        return {i.filename: (zf.read(i), i.compress_type, i.date_time) for i in zf.infolist()}


def listing(directory: Path) -> list[str]:
    """Files in ``directory``, ignoring the sandbox HOME created by conftest."""
    return sorted(p.name for p in directory.iterdir() if p.name != "_home")


def order(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as zf:
        return zf.namelist()


@pytest.mark.parametrize("suffix", [".docx", ".xlsx", ".pptx"])
def test_core_edit_round_trip_preserves_other_members(tmp_path, suffix):
    path = build_package(tmp_path / f"doc{suffix}")
    before = members(path)
    before_order = order(path)

    result = write_ooxml_properties(
        path,
        {"core": {"title": "New title", "subject": "Subj", "description": "Desc",
                  "category": "Cat", "lastModifiedBy": "Bob", "keywords": "a, b",
                  "creator": "Carol"}},
    )

    props = read_ooxml_properties(path)["core"]
    assert props == {
        "title": "New title", "subject": "Subj", "creator": "Carol", "keywords": "a, b",
        "description": "Desc", "category": "Cat", "lastModifiedBy": "Bob",
    }
    assert result.properties["core"] == props
    assert result.backup is None
    after = members(path)
    assert order(path) == before_order
    for name, (data, compression, date_time) in before.items():
        if name == "docProps/core.xml":
            assert after[name][1] == compression
            continue
        assert after[name] == (data, compression, date_time), name
    with zipfile.ZipFile(path) as zf:
        assert zf.comment == b"package comment"
        assert zf.testzip() is None
        core = zf.read("docProps/core.xml").decode()
    # Untouched core elements survive and the modified stamp is refreshed.
    assert "<cp:revision>3</cp:revision>" in core
    assert "2024-01-01T00:00:00Z" in core
    assert "dcterms:modified" in core


def test_empty_value_removes_core_property(tmp_path):
    path = build_package(tmp_path / "doc.docx")
    write_ooxml_properties(path, {"title": "", "keywords": "beta"})
    core = read_ooxml_properties(path)["core"]
    assert "title" not in core
    assert core["keywords"] == "beta"
    assert core["creator"] == "Alice"


def test_custom_properties_add_update_remove(tmp_path):
    path = build_package(tmp_path / "doc.xlsx")
    write_ooxml_properties(
        path,
        PropertyUpdate(custom={"Client": "Globex", "Count": "12", "Owner": "Dana"}),
    )
    assert read_ooxml_properties(path)["custom"] == {
        "Client": "Globex", "Count": "12", "Owner": "Dana",
    }
    with zipfile.ZipFile(path) as zf:
        custom = zf.read("docProps/custom.xml").decode()
    assert "<vt:i4>12</vt:i4>" in custom  # the existing type is kept
    assert 'pid="4"' in custom and 'name="Owner"' in custom

    write_ooxml_properties(path, PropertyUpdate(remove_custom=["Client"]))
    assert read_ooxml_properties(path)["custom"] == {"Count": "12", "Owner": "Dana"}


def test_typed_custom_property_rejects_invalid_value(tmp_path):
    path = build_package(tmp_path / "doc.docx")
    original = path.read_bytes()
    with pytest.raises(OfficeMetadataError, match="i4"):
        write_ooxml_properties(path, PropertyUpdate(custom={"Count": "seven"}))
    assert path.read_bytes() == original
    assert listing(tmp_path) == ["doc.docx"]


def test_adding_custom_part_registers_content_type_and_relationship(tmp_path):
    path = build_package(tmp_path / "doc.pptx", custom=False)
    before = members(path)
    write_ooxml_properties(path, PropertyUpdate(custom={"Project": "Apollo"}), touch_modified=False)
    assert read_ooxml_properties(path)["custom"] == {"Project": "Apollo"}
    after = members(path)
    assert list(after)[-1] == "docProps/custom.xml"
    ct = after["[Content_Types].xml"][0].decode()
    rels = after["_rels/.rels"][0].decode()
    assert 'PartName="/docProps/custom.xml"' in ct
    assert "custom-properties" in rels and 'Target="docProps/custom.xml"' in rels
    assert 'Id="rId3"' in rels  # first free id
    # The XML default namespaces are preserved (no ns0: prefixes).
    assert "<Types xmlns=" in ct and "<Relationships xmlns=" in rels
    for name in before:
        if name not in {"[Content_Types].xml", "_rels/.rels"}:
            assert after[name] == before[name], name  # touch_modified=False: core untouched


def test_missing_core_part_is_created_when_core_edited(tmp_path):
    path = build_package(tmp_path / "doc.docx", core=False)
    write_ooxml_properties(path, {"title": "Created"})
    assert read_ooxml_properties(path)["core"] == {"title": "Created"}
    with zipfile.ZipFile(path) as zf:
        assert "core-properties" in zf.read("_rels/.rels").decode()


def test_custom_only_edit_does_not_create_core_part(tmp_path):
    path = build_package(tmp_path / "doc.docx", core=False)
    write_ooxml_properties(path, PropertyUpdate(custom={"Client": "X"}))
    assert "docProps/core.xml" not in order(path)


def test_backup_keeps_original_bytes(tmp_path):
    path = build_package(tmp_path / "doc.docx")
    original = path.read_bytes()
    first = write_ooxml_properties(path, {"title": "One"}, backup=True)
    second = write_ooxml_properties(path, {"title": "Two"}, backup=True)
    assert first.backup == tmp_path / "doc.docx.bak"
    assert first.backup.read_bytes() == original
    assert second.backup == tmp_path / "doc.docx.bak1"
    assert read_ooxml_properties(second.backup)["core"]["title"] == "One"
    assert read_ooxml_properties(path)["core"]["title"] == "Two"


def test_file_mode_is_preserved(tmp_path):
    path = build_package(tmp_path / "doc.docx")
    os.chmod(path, 0o640)
    write_ooxml_properties(path, {"title": "x"})
    assert stat.S_IMODE(path.stat().st_mode) == 0o640


def test_failed_verification_leaves_original_and_no_temp_file(tmp_path, monkeypatch):
    path = build_package(tmp_path / "doc.docx")
    original = path.read_bytes()

    def broken_verify(*_args, **_kwargs):
        raise OfficeMetadataError("Verification failed: simulated")

    monkeypatch.setattr(op, "_verify", broken_verify)
    with pytest.raises(OfficeMetadataError, match="simulated"):
        write_ooxml_properties(path, {"title": "x"}, backup=True)
    assert path.read_bytes() == original
    assert listing(tmp_path) == ["doc.docx"]


def test_replace_failure_cleans_up_temp_file(tmp_path, monkeypatch):
    path = build_package(tmp_path / "doc.docx")
    original = path.read_bytes()

    def failing_replace(_src, _dst):
        raise PermissionError("read-only destination")

    monkeypatch.setattr(op.os, "replace", failing_replace)
    with pytest.raises(PermissionError):
        write_ooxml_properties(path, {"title": "x"})
    assert path.read_bytes() == original
    assert listing(tmp_path) == ["doc.docx"]


@pytest.mark.parametrize(
    ("update", "message"),
    [
        ({"author": "x"}, "not an editable core property"),
        ({"title": "bad\x01char"}, "control characters"),
        ({"core": {}, "custom": {}}, "No property changes"),
        ({"core": {"title": 5}}, "must be text"),
        ({"custom": {"": "x"}}, "Invalid custom property name"),
        ({"custom": {"A": "1"}, "remove_custom": ["A"]}, "both set and removed"),
        ({"core": {}, "bogus": 1}, "Unknown update keys"),
    ],
)
def test_invalid_updates_are_rejected(tmp_path, update, message):
    path = build_package(tmp_path / "doc.docx")
    original = path.read_bytes()
    with pytest.raises(OfficeMetadataError, match=message):
        write_ooxml_properties(path, update)
    assert path.read_bytes() == original


def test_non_zip_and_non_ooxml_inputs(tmp_path):
    not_zip = tmp_path / "fake.docx"
    not_zip.write_bytes(b"\xd0\xcf\x11\xe0 password protected container")
    with pytest.raises(OfficeMetadataError, match="password-protected"):
        write_ooxml_properties(not_zip, {"title": "x"})
    with pytest.raises(OfficeMetadataError, match="password-protected"):
        read_ooxml_properties(not_zip)

    plain_zip = tmp_path / "plain.docx"
    with zipfile.ZipFile(plain_zip, "w") as zf:
        zf.writestr("readme.txt", "hi")
    with pytest.raises(OfficeMetadataError, match="Content_Types"):
        write_ooxml_properties(plain_zip, {"title": "x"})

    with pytest.raises(OfficeMetadataError, match="only DOCX, XLSX and PPTX"):
        write_ooxml_properties(tmp_path / "x.doc", {"title": "x"})


def test_malformed_core_xml_is_reported_and_file_untouched(tmp_path):
    path = tmp_path / "doc.docx"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", CT_TEMPLATE.format(main="word/document.xml", extra=""))
        zf.writestr("_rels/.rels", RELS_TEMPLATE.format(main="word/document.xml", extra=""))
        zf.writestr("docProps/core.xml", "<cp:coreProperties><unclosed>")
    original = path.read_bytes()
    with pytest.raises(OfficeMetadataError, match="not well-formed"):
        write_ooxml_properties(path, {"title": "x"})
    assert path.read_bytes() == original


# ------------------------------------------------------------------------ OLE


def test_ole_read_without_olefile_explains_install(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "olefile", None)
    doc = tmp_path / "legacy.doc"
    doc.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    result = read_ole_properties(doc)
    assert result["error"] == op.OLE_INSTALL_MESSAGE
    assert not op.olefile_available()


def _fake_olefile(meta, *, is_ole=True):
    module = types.ModuleType("olefile")
    closed = []

    class FakeOle:
        def __init__(self, path):
            self.path = path

        def get_metadata(self):
            return meta

        def close(self):
            closed.append(self.path)

    module.isOleFile = lambda path: is_ole
    module.OleFileIO = FakeOle
    module.closed = closed
    return module


def test_ole_read_with_olefile_maps_properties(tmp_path, monkeypatch):
    from datetime import datetime

    meta = types.SimpleNamespace(
        title=b"Quarterly report", subject=None, author=b"J\xe9r\xf4me", keywords=b"q1",
        comments=b"notes\x00", category=None, last_saved_by=b"Ann", revision_number=b"4",
        create_time=datetime(2001, 2, 3, 4, 5, 6), last_saved_time=None,
        creating_application=b"Microsoft Word 8.0", company=b"ACME", manager=None,
        num_pages=12, num_words=3400, num_chars=None, total_edit_time=0,
    )
    fake = _fake_olefile(meta)
    monkeypatch.setitem(sys.modules, "olefile", fake)
    doc = tmp_path / "legacy.doc"
    doc.write_bytes(b"ole")

    result = read_ole_properties(doc)

    assert result["error"] is None
    assert result["built_in_properties"] == {
        "title": "Quarterly report", "creator": "Jérôme", "keywords": "q1",
        "description": "notes", "lastModifiedBy": "Ann", "revision": "4",
        "created": "2001-02-03T04:05:06",
    }
    assert result["document_properties"]["application"] == "Microsoft Word 8.0"
    assert result["document_properties"]["pages"] == "12"
    assert result["document_properties"]["totalTime"] == "0"
    assert fake.closed == [str(doc)]
    assert op.olefile_available()


def test_ole_read_rejects_non_ole_file(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "olefile", _fake_olefile(None, is_ole=False))
    doc = tmp_path / "renamed.xls"
    doc.write_bytes(b"not ole")
    assert "Not an OLE document" in read_ole_properties(doc)["error"]


# ------------------------------------------------------------------ worker / GUI


@pytest.fixture
def editor(qtbot, monkeypatch):
    from PyQt5.QtWidgets import QMessageBox

    from src.tools.metadata.office_metadata import office_meta_data_editor as module

    recorded: dict[str, list] = {"warning": [], "information": []}
    for name in recorded:
        monkeypatch.setattr(
            QMessageBox, name,
            lambda *args, _n=name, **_k: recorded[_n].append(args) or QMessageBox.Ok,
        )
    # Run the worker synchronously so no thread outlives the test.
    monkeypatch.setattr(module.OfficeMetadataWorker, "start", lambda self: self.run())
    window = module.OfficeMetaDataEditorGUI()
    qtbot.addWidget(window)
    window.recorded = recorded
    return window


def test_worker_write_rereads_and_reports(tmp_path, qapp):
    from src.tools.metadata.office_metadata.office_meta_data_editor import OfficeMetadataWorker

    good = build_package(tmp_path / "a.docx")
    legacy = tmp_path / "b.doc"
    legacy.write_bytes(b"x")
    worker = OfficeMetadataWorker(
        [str(good), str(legacy)], "write", {"core": {"title": "T"}, "backup": True}
    )
    processed, errors = [], []
    worker.file_processed.connect(lambda path, meta: processed.append((path, meta)))
    worker.error_occurred.connect(errors.append)
    worker.run()

    assert [p for p, _ in processed] == [str(good)]
    assert processed[0][1]["built_in_properties"]["title"] == "T"
    assert len(worker.write_results) == 1 and worker.write_results[0].backup.exists()
    assert worker.failures == [str(legacy)]
    assert "not supported" in errors[0]


def test_read_metadata_dispatches_legacy_files_to_olefile(tmp_path, qapp, monkeypatch):
    from src.tools.metadata.office_metadata.office_meta_data_editor import OfficeMetadataWorker

    monkeypatch.setitem(sys.modules, "olefile", None)
    doc = tmp_path / "old.ppt"
    doc.write_bytes(b"x")
    meta = OfficeMetadataWorker([str(doc)], "read").read_metadata(str(doc))
    assert meta["file_info"]["filename"] == "old.ppt"
    assert "olefile" in meta["error"]


def test_edit_dialog_reports_only_changed_fields(qtbot):
    from src.tools.metadata.office_metadata.edit_dialog import MetadataEditDialog

    dialog = MetadataEditDialog(
        core={"title": "Old", "creator": "Alice"}, custom={"Client": "ACME", "Gone": "1"}
    )
    qtbot.addWidget(dialog)
    assert dialog.validation_error() == "Nothing was changed."
    dialog.core_edits["title"].setText("New")
    dialog.core_edits["creator"].setText("")
    dialog.custom_table.item(0, 1).setText("Globex")
    dialog.custom_table.selectRow(1)
    dialog._remove_selected()
    dialog._add_row("Added", "v")
    assert dialog.updates() == {
        "core": {"title": "New", "creator": ""},
        "custom": {"Client": "Globex", "Added": "v"},
        "remove_custom": ["Gone"],
    }
    assert dialog.validation_error() is None
    assert dialog.keep_backup() is True

    dialog._add_row("Added", "dup")
    assert "Duplicate" in dialog.validation_error()
    dialog._accept_if_valid()
    assert "Duplicate" in dialog.error_label.text()
    assert dialog.result() == 0  # not accepted


def test_gui_edit_flow_writes_file_and_refreshes(tmp_path, editor, monkeypatch):
    from PyQt5.QtWidgets import QDialog

    path = build_package(tmp_path / "report.docx")
    editor.selected_files = [str(path), str(tmp_path / "old.doc")]
    seen = {}

    real_factory = editor._create_edit_dialog

    def factory(core, custom, count, skipped):
        seen.update(core=core, custom=custom, count=count, skipped=skipped)
        dialog = real_factory(core, custom, count, skipped)
        dialog.core_edits["title"].setText("Edited in GUI")
        dialog.backup_check.setChecked(False)
        monkeypatch.setattr(dialog, "exec_", lambda: QDialog.Accepted)
        return dialog

    monkeypatch.setattr(editor, "_create_edit_dialog", factory)
    editor.edit_metadata()

    assert seen["core"]["title"] == "Old title"
    assert seen["custom"] == {"Client": "ACME", "Count": "7"}
    assert seen["count"] == 1 and seen["skipped"] == ["old.doc"]
    assert read_ooxml_properties(path)["core"]["title"] == "Edited in GUI"
    assert not (tmp_path / "report.docx.bak").exists()
    assert editor.status_label.text() == "Updated 1 of 1 documents"
    assert editor.file_tree.topLevelItemCount() == 1
    assert editor.current_metadata[str(path)]["built_in_properties"]["title"] == "Edited in GUI"
    assert editor.recorded["warning"] == []


def test_gui_edit_cancel_changes_nothing(tmp_path, editor, monkeypatch):
    from PyQt5.QtWidgets import QDialog

    path = build_package(tmp_path / "report.xlsx")
    original = path.read_bytes()
    editor.selected_files = [str(path)]
    real_factory = editor._create_edit_dialog

    def factory(*args):
        dialog = real_factory(*args)
        monkeypatch.setattr(dialog, "exec_", lambda: QDialog.Rejected)
        return dialog

    monkeypatch.setattr(editor, "_create_edit_dialog", factory)
    editor.edit_metadata()
    assert path.read_bytes() == original
    assert editor.worker is None


def test_gui_edit_unreadable_package_warns(tmp_path, editor):
    broken = tmp_path / "broken.pptx"
    broken.write_bytes(b"not a zip")
    editor.selected_files = [str(broken)]
    editor.edit_metadata()
    assert editor.recorded["warning"]
    assert "password-protected" in editor.recorded["warning"][0][2]


def test_gui_edit_without_selection_warns(editor):
    editor.edit_metadata()
    assert "select office documents" in editor.recorded["warning"][0][2]
