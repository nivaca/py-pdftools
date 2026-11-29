"""Archivo > Revertir (F5): el documento como se guardó la última vez, tras preguntar si hay cambios sin guardar;
los marcadores pasaron a F12; en Imponer, F5 es su Vista previa."""

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication, QMessageBox


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    for i in range(3):
        doc.new_page().insert_text((72, 100), f"Page {i + 1}", fontsize=12)
    doc.save(tmp_path / "a.pdf")
    w = MainWindow()
    assert w.open_path(tmp_path / "a.pdf")
    yield w
    w.maybe_discard = lambda: True
    w.drop_work()
    w.close()
    w.deleteLater()


def test_revert(window, monkeypatch):
    w = window
    assert w.a_revert.shortcut().toString() == "F5" and w.a_outline.shortcut().toString() == "F12"
    w.go_place(1)
    w.add(w.new_annotation("note", 1, (100, 100, 120, 120)))
    assert w.is_modified()
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: asked.append(a) or QMessageBox.StandardButton.Cancel)
    assert not w.revert_document() and w.is_modified() and len(asked) == 1  # (cancelled: nothing lost)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    assert w.revert_document()
    assert not w.is_modified() and w.annotations == [] and w.page == 1  # (at the same page)
    # A change of the pages too (a working copy), dropped
    w.transform(lambda pdf: pdf.pages.remove(pdf.pages[0]))
    assert w.count == 2 and w.is_modified()
    assert w.revert_document(ask=False) and w.count == 3 and w.work is None
    # Sin cambios, sin pregunta: el archivo, otra vez
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: pytest.fail("asked with nothing to lose"))
    assert w.revert_document()


def test_impose_keeps_f5(window):
    w = window
    w.set_mode("impose")
    assert not w.a_revert.isEnabled()
    w.set_mode("annotate")
    assert w.a_revert.isEnabled()
