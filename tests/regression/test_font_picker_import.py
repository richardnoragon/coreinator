"""The font dialog must import and populate using QtGui's font database."""


def test_font_picker_constructs_and_updates_preview(qtbot):
    from src.gui.dialogs.font_picker_dialog import FontPickerDialog

    dialog = FontPickerDialog()
    qtbot.addWidget(dialog)
    assert dialog.font_list.count() > 0
    dialog.font_list.setCurrentRow(0)
    dialog.size_spinner.setValue(16)
    assert dialog.preview_label.font().pointSize() == 16
