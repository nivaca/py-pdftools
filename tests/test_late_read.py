"""Las anotaciones leídas en dos tiempos (gui/lateread.py): las de las páginas donde se abre el documento
primero, las demás a ratos; quien pide las listas antes de tiempo las recibe enteras."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.annotate import annots
from py_pdftools.annotate.annots import Annotation
from py_pdftools.gui import lateread

PAGES = 20


@pytest.fixture
def doc_path(tmp_path):
    """A document with two annotations on each page: a rectangle with a comment, and a note."""
    doc = pymupdf.open()
    for n in range(PAGES):
        page = doc.new_page()
        page.add_rect_annot(pymupdf.Rect(50, 50, 150, 100)).set_info(content=f"box {n}")
        page.add_text_annot((300, 300), f"note {n}")
    path = tmp_path / "many.pdf"
    doc.save(path)
    return path


@pytest.fixture
def window(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    # (sin tiempo para leer nada más que las páginas del principio: el camino de los documentos con miles)
    monkeypatch.setattr(lateread, "FIRST_MS", 0)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(1000, 800)
    w.show()
    yield w
    w.annotations = w.saved = []
    w.drop_work()
    w.close()


def expected(path):
    return annots.read(annots.open_pdf(path, ""))


def by_xref(found):
    return sorted(found, key=lambda a: a.xref)


def test_the_pages_in_view_first_then_the_rest(window, doc_path):
    w = window
    assert w.open_path(doc_path, {"page": 10})
    assert w.annotations_pending()
    # (the opening's message says the pages, not how many annotations, while some are still to be read)
    assert "(20 pages)" in w.statusBar().currentMessage()
    partial = list(w.__dict__["_annotations"])
    # (de la página 7 a la 12: dos antes de la 10, en base 0 la 9, y tres después)
    assert {a.page for a in partial} >= set(range(7, 13))
    assert len(partial) < 2 * PAGES
    # Leídas a ratos, entre los eventos
    for _ in range(1000):
        if not w.annotations_pending():
            break
        QApplication.processEvents()
    assert not w.annotations_pending()
    assert by_xref(w.annotations) == by_xref(expected(doc_path))
    assert w.saved == w.annotations == w.file_annotations
    # The list given before keeps its places: an index of then still points at the same annotation.
    assert w.annotations[:len(partial)] == partial
    # (the message with all of them: at once, or at the next turn of the events if the rest was read when asked)
    for _ in range(5):
        QApplication.processEvents()
    assert f"{2 * PAGES} annotations" in w.statusBar().currentMessage()


def test_asked_early_they_come_whole(window, doc_path):
    w = window
    assert w.open_path(doc_path)
    assert w.annotations_pending()
    # A change before the rest is read: the rest is read first, and the change goes on the whole list.
    w.add(Annotation("rect", 15, (100, 100, 200, 160), "#e53935"))
    assert not w.annotations_pending()
    assert len(w.annotations) == 2 * PAGES + 1
    assert by_xref(w.saved) == by_xref(expected(doc_path))
    assert w.annotations[:-1] == w.saved


def test_another_document_meanwhile(window, doc_path, tmp_path, monkeypatch):
    # (each step reads nothing: on a fast machine one step of STEP_MS read it all, and closed the copy)
    monkeypatch.setattr(lateread, "STEP_MS", 0)
    w = window
    assert w.open_path(doc_path)
    pending = w.__dict__["_reading"]
    assert pending.doc is None  # (the copy is opened only when the reading goes on, after the opening)
    w._read_more_annotations()
    copy = pending.doc
    assert copy is not None and not copy.is_closed
    other = tmp_path / "other.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(other)
    assert w.open_path(other)
    assert not w.annotations_pending() and w.annotations == []
    assert copy.is_closed  # (la copia del anterior, cerrada)


def test_the_file_is_opened_once(window, doc_path, monkeypatch):
    """Opening a document opens its file once (the try of the password is the document then shown); the copy
    the rest is read from waits until then."""
    opened = []
    real = annots.open_pdf
    monkeypatch.setattr(annots, "open_pdf", lambda *a, **k: opened.append(a[0]) or real(*a, **k))
    w = window
    assert w.open_path(doc_path)
    assert opened == [doc_path] and w.annotations_pending()
    for _ in range(1000):
        if not w.annotations_pending():
            break
        QApplication.processEvents()
    assert opened == [doc_path, doc_path]  # (the copy, once the reading went on)
    assert by_xref(w.annotations) == by_xref(expected(doc_path))


def test_a_few_are_read_at_once(window, doc_path, monkeypatch):
    """With time enough (a document with few annotations), everything is read at the opening, as before."""
    monkeypatch.setattr(lateread, "FIRST_MS", 10_000)
    w = window
    assert w.open_path(doc_path)
    assert not w.annotations_pending()
    assert w.annotations == expected(doc_path)  # (in the order of the pages)


def test_not_with_a_file_apart(window, doc_path):
    """The annotations in a file apart (sidecar.py) come from it: the PDF's are read whole, as before."""
    from py_pdftools.annotate import sidecar

    found = expected(doc_path)
    doc = annots.open_pdf(doc_path, "")
    sidecar.write(sidecar.place_for(doc_path), doc, doc_path.name, found[:3], sidecar.base_of(found))
    w = window
    assert w.open_path(doc_path)
    assert not w.annotations_pending()
    assert w.kept_file is not None


def test_not_with_a_copy_to_recover(window, doc_path):
    """A copy kept for recovery is compared with the whole file's annotations: read whole, as before."""
    from py_pdftools.annotate import recovery

    found = expected(doc_path)
    recovery.keep(doc_path, found[:-1])
    w = window
    asked = []
    w.ask_recover = lambda when: asked.append(when) or False
    assert w.open_path(doc_path)
    assert not w.annotations_pending()
    assert asked  # (different from the file: offered)
