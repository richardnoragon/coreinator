"""Dialog for editing OOXML core and custom document properties."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from PyQt5.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .ooxml_properties import CORE_FIELDS

CORE_LABELS = {
    "title": "Title",
    "subject": "Subject",
    "creator": "Author (creator)",
    "keywords": "Keywords",
    "description": "Description / comments",
    "category": "Category",
    "lastModifiedBy": "Last modified by",
}


class MetadataEditDialog(QDialog):
    """Collects property changes for one or more DOCX/XLSX/PPTX documents.

    Only fields whose value differs from the starting value are applied, so
    with several documents selected untouched fields keep each document's own
    value.  Clearing a field removes that property.
    """

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        core: Mapping[str, str] | None = None,
        custom: Mapping[str, str] | None = None,
        document_count: int = 1,
        skipped: list[str] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Document Properties")
        self.setAccessibleName("Edit document properties")
        self._initial_core = {key: str((core or {}).get(key, "")) for key in CORE_FIELDS}
        self._initial_custom = {str(k): str(v) for k, v in (custom or {}).items()}

        layout = QVBoxLayout(self)
        scope = (
            "Changes apply to 1 document."
            if document_count == 1
            else f"Changes apply to {document_count} documents. Only fields you change are "
            "written; other fields keep each document's own value."
        )
        intro = QLabel(scope + " Clear a field to remove that property.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        if skipped:
            note = QLabel(
                "Not editable and skipped (only DOCX, XLSX and PPTX can be edited): "
                + ", ".join(skipped[:10])
                + (" …" if len(skipped) > 10 else "")
            )
            note.setWordWrap(True)
            layout.addWidget(note)

        core_group = QGroupBox("Core properties")
        form = QFormLayout(core_group)
        self.core_edits: dict[str, QLineEdit] = {}
        for key in CORE_FIELDS:
            edit = QLineEdit(self._initial_core[key])
            edit.setAccessibleName(CORE_LABELS[key])
            edit.setMinimumHeight(32)
            form.addRow(CORE_LABELS[key] + ":", edit)
            self.core_edits[key] = edit
        layout.addWidget(core_group)

        custom_group = QGroupBox("Custom properties")
        custom_layout = QVBoxLayout(custom_group)
        self.custom_table = QTableWidget(0, 2)
        self.custom_table.setHorizontalHeaderLabels(["Name", "Value"])
        self.custom_table.setAccessibleName("Custom properties")
        for name, value in self._initial_custom.items():
            self._add_row(name, value)
        custom_layout.addWidget(self.custom_table)
        row_buttons = QHBoxLayout()
        self.add_row_button = QPushButton("Add property")
        self.add_row_button.setAccessibleName("Add custom property")
        self.add_row_button.clicked.connect(lambda: self._add_row("", ""))
        self.remove_row_button = QPushButton("Remove selected")
        self.remove_row_button.setAccessibleName("Remove selected custom property")
        self.remove_row_button.clicked.connect(self._remove_selected)
        row_buttons.addWidget(self.add_row_button)
        row_buttons.addWidget(self.remove_row_button)
        row_buttons.addStretch()
        custom_layout.addLayout(row_buttons)
        layout.addWidget(custom_group)

        self.backup_check = QCheckBox("Keep a backup copy of each original (.bak)")
        self.backup_check.setChecked(True)
        self.backup_check.setAccessibleName("Keep a backup copy of each original")
        layout.addWidget(self.backup_check)

        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept_if_valid)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(560, 620)

    def _add_row(self, name: str, value: str) -> None:
        row = self.custom_table.rowCount()
        self.custom_table.insertRow(row)
        self.custom_table.setItem(row, 0, QTableWidgetItem(name))
        self.custom_table.setItem(row, 1, QTableWidgetItem(value))

    def _remove_selected(self) -> None:
        rows = sorted({index.row() for index in self.custom_table.selectedIndexes()}, reverse=True)
        for row in rows:
            self.custom_table.removeRow(row)

    def custom_rows(self) -> list[tuple[str, str]]:
        rows = []
        for row in range(self.custom_table.rowCount()):
            name_item = self.custom_table.item(row, 0)
            value_item = self.custom_table.item(row, 1)
            name = name_item.text().strip() if name_item else ""
            value = value_item.text() if value_item else ""
            if name or value:
                rows.append((name, value))
        return rows

    def validation_error(self) -> str | None:
        names = [name for name, _ in self.custom_rows()]
        if any(not name for name in names):
            return "Every custom property needs a name."
        duplicates = sorted({n for n in names if names.count(n) > 1})
        if duplicates:
            return "Duplicate custom property names: " + ", ".join(duplicates)
        if not any(self.updates().values()):
            return "Nothing was changed."
        return None

    def _accept_if_valid(self) -> None:
        error = self.validation_error()
        if error:
            self.error_label.setText(error)
            return
        self.accept()

    def updates(self) -> dict[str, Any]:
        """Return ``{"core", "custom", "remove_custom"}`` for the changed fields."""
        core = {
            key: edit.text().strip()
            for key, edit in self.core_edits.items()
            if edit.text().strip() != self._initial_core[key]
        }
        rows = dict(self.custom_rows())
        custom = {
            name: value
            for name, value in rows.items()
            if self._initial_custom.get(name) != value
        }
        remove = [name for name in self._initial_custom if name not in rows]
        return {"core": core, "custom": custom, "remove_custom": remove}

    def keep_backup(self) -> bool:
        return self.backup_check.isChecked()


__all__ = ["CORE_LABELS", "MetadataEditDialog"]
