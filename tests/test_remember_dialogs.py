"""The dialogs remember their last choices and their size (gui/remember.py); Defaults puts back the usual ones;
text fields (pages, paths) are not kept."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication, QDialog


def test_export_remembers(tmp_path):
    from py_pdftools.gui.export_dialog import ExportDialog

    QApplication.instance() or QApplication([])
    d = ExportDialog("pages", 5, 1)
    assert d.dpi.value() == 150
    d.dpi.setValue(300)
    d.gray.setChecked(True)
    d.choice.setText("2-3")
    d.resize(700, 500)
    d.done(QDialog.DialogCode.Accepted)
    again = ExportDialog("pages", 5, 1)
    assert again.dpi.value() == 300 and again.gray.isChecked() and again.choice.text() != "2-3"
    assert again.width() == 700
    reset = next(b for b in again.findChildren(type(again.b_ok)) if b.text() == "Defaults")
    reset.click()
    assert again.dpi.value() == 150 and not again.gray.isChecked()
    # (cancelled: nothing kept)
    again.dpi.setValue(600)
    again.done(QDialog.DialogCode.Rejected)
    assert ExportDialog("pages", 5, 1).dpi.value() == 300
    # (the pictures' dialog has its own memory)
    assert ExportDialog("images", 5, 1).smallest.value() == 32
