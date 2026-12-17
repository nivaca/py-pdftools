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


def test_flatten_and_clean_scans_remember(tmp_path):
    """Flatten annotations keeps whether the comments are written, Clean scanned pages its options; which
    annotations, which pages and where are not kept (they depend on the moment)."""
    from py_pdftools.annotate.annots import Annotation
    from py_pdftools.gui.flatten_dialog import FlattenDialog
    from py_pdftools.gui.scans_dialog import ScansDialog

    QApplication.instance() or QApplication([])
    notes = [Annotation(kind="note", page=0, rect=(10, 10, 30, 30))]
    d = FlattenDialog(notes, [0], [0], copy=True)
    assert d.comments.isChecked() and d.copy.isChecked()
    d.comments.setChecked(False)
    d.done(QDialog.DialogCode.Accepted)
    again = FlattenDialog(notes, [0], [], copy=False)
    assert not again.comments.isChecked() and again.here.isChecked() and again.all.isChecked()
    s = ScansDialog(3)
    s.crop.setChecked(False)
    s.even.setChecked(True)
    s.specks.setChecked(True)
    s.all_pages.setChecked(True)
    s.done(QDialog.DialogCode.Accepted)
    again = ScansDialog(2)
    assert not again.crop.isChecked() and not again.margin.isEnabled()
    assert again.even.isChecked() and again.specks.isChecked() and again.specks.isEnabled()
    assert again.only_chosen.isChecked()  # (the pages chosen now, as at first)


def test_the_colours_of_the_last_copy(monkeypatch, tmp_path):
    """In grey or CMYK offers first the colours chosen the last time."""
    from PySide6.QtWidgets import QInputDialog

    from py_pdftools.gui.window import MainWindow
    from py_pdftools.pages.recolor import SPACES

    QApplication.instance() or QApplication([])
    w = MainWindow()
    offered = []

    def ask(parent, title, label, names, current, editable):
        offered.append(current)
        return names[list(SPACES).index(4)], True

    monkeypatch.setattr(QInputDialog, "getItem", ask)
    assert w.ask_colours() == 4 and offered == [0]
    assert w.ask_colours() == 4 and offered[-1] == list(SPACES).index(4)
    w.close()
