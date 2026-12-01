"""Otro PDF encima o debajo de las páginas (pages/overlay.py, Páginas > Otro PDF encima o debajo): cómo se
reparten sus páginas, a escala o a su tamaño, y como un paso del historial de la ventana."""

from __future__ import annotations

import pikepdf
import pymupdf
import pytest

from py_pdftools.pages import overlay as V


@pytest.fixture
def files(tmp_path):
    doc = pymupdf.open()
    for i in range(3):
        doc.new_page().insert_text((72, 300), f"Body {i + 1}", fontsize=14)
    doc.save(tmp_path / "body.pdf")
    head = pymupdf.open()
    for name in ("FIRST HEAD", "OTHER HEAD"):
        p = head.new_page(width=297, height=420)  # (A6: smaller than the pages)
        p.insert_text((20, 40), name, fontsize=16)
    head.save(tmp_path / "head.pdf")
    return tmp_path / "body.pdf", tmp_path / "head.pdf"


def texts(path):
    return [" ".join(p.get_text().split()) for p in pymupdf.open(path)]


def test_mappings():
    assert [V.source_for("each", n, 2) for n in range(3)] == [0, 1, None]
    assert [V.source_for("first", n, 2) for n in range(3)] == [0, 0, 0]
    assert [V.source_for("letterhead", n, 2) for n in range(3)] == [0, 1, 1]
    assert [V.source_for("letterhead", n, 1) for n in range(3)] == [0, 0, 0]
    assert [V.source_for("repeat", n, 2) for n in range(3)] == [0, 1, 0]


def test_a_letterhead(files, tmp_path):
    body, head = files
    with pikepdf.open(body) as pdf:
        assert V.stick(pdf, head, under=True, mapping="letterhead") == 3
        pdf.save(tmp_path / "out.pdf")
    found = texts(tmp_path / "out.pdf")
    assert "FIRST HEAD" in found[0] and "OTHER HEAD" in found[1] and "OTHER HEAD" in found[2]
    assert all(f"Body {i + 1}" in found[i] for i in range(3))
    # Debajo: el membrete se dibuja antes que el texto de la página
    assert found[0].index("FIRST HEAD") < found[0].index("Body 1")


def test_own_size_and_errors(files, tmp_path):
    body, head = files
    with pikepdf.open(body) as pdf:
        V.stick(pdf, head, mapping="first", fit=False)
        pdf.save(tmp_path / "own.pdf")
    words = pymupdf.open(tmp_path / "own.pdf")[0].get_text("words")
    head_word = next(w for w in words if w[4] == "FIRST")
    assert abs(head_word[0] - 20) < 2 and head_word[3] < 60  # (at its size, from the top left)
    with pikepdf.open(body) as pdf, pytest.raises(V.OverlayError):
        V.stick(pdf, tmp_path / "none.pdf")
    with pikepdf.open(body) as pdf, pytest.raises(V.OverlayError):
        V.stick(pdf, head, mapping="nonsense")


def test_in_the_window(files, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    body, head = files
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(body)
        w.ask_overlay = lambda: {"other": head, "under": False, "mapping": "each", "fit": True}
        assert w.a_overlay in w.m_pages.actions()
        assert w.overlay_dialog()
        assert "FIRST HEAD" in w.doc[0].get_text() and "OTHER HEAD" in w.doc[1].get_text()
        assert "HEAD" not in w.doc[2].get_text()
        w.undo()
        assert "HEAD" not in w.doc[0].get_text()
    finally:
        w.annotations = w.saved = []
        w.close()


def test_the_dialog(files):
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.overlay_dialog import OverlayDialog

    QApplication.instance() or QApplication([])
    d = OverlayDialog()
    assert not d.b_ok.isEnabled()  # (no file yet)
    d.file.setText(str(files[1]))
    assert d.b_ok.isEnabled()
    d.over.setChecked(True)
    d.mapping.setCurrentIndex(d.mapping.findData("letterhead"))
    assert d.options() == {"other": files[1], "under": False, "mapping": "letterhead", "fit": True}
    d.deleteLater()


def test_the_preview_of_the_overlay(files, tmp_path, monkeypatch):
    """The page in view with the other PDF on it, as Accept would make it, before anything is changed."""
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.overlay_dialog import OverlayDialog

    QApplication.instance() or QApplication([])
    doc = pymupdf.open(files[0])
    d = OverlayDialog("", None, {"doc": doc, "file": files[0], "password": "", "page": 0})
    plain, size, note = d.preview_picture()
    assert note == "Page 1" and size == (doc[0].rect.width, doc[0].rect.height)
    d.file.setText(str(files[1]))
    d.over.setChecked(True)
    stuck, _size, note = d.preview_picture()
    assert note == "Page 1" and stuck != plain  # (the other PDF drawn on it)
    assert pymupdf.open(files[0])[0].get_text() == doc[0].get_text()  # (nothing changed in the file)
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    d.file.setText(str(bad))
    _img, _size, note = d.preview_picture()
    assert "bad.pdf" in note
    d.deleteLater()
