"""El texto enriquecido de los cuadros de texto (gui/richtext.py): lo que nombra no se carga."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPixmap, QTextDocument
from PySide6.QtWidgets import QApplication, QGraphicsTextItem

from py_pdftools.annotate.annots import Annotation
from py_pdftools.gui import richtext


@pytest.fixture
def picture(tmp_path):
    """A real PNG on the disk, and rich text that points to it in every way Qt could load it."""
    QApplication.instance() or QApplication([])
    path = tmp_path / "x.png"
    image = QImage(8, 8, QImage.Format.Format_RGB32)
    image.fill(QColor("red"))
    image.save(str(path))
    rich = (f'<p>a<img src="{path}" width="8" height="8"/>b</p>'
            f'<p><img src="file://{path}"/></p>'
            f'<table background="{path}"><tr><td>c</td></tr></table>')
    return path, Annotation("FreeText", 0, (0, 0, 100, 100), rich=rich, contents="ab")


def _loaded(doc: QTextDocument, path) -> bool:
    """Whether DOC holds the picture at PATH, by either of its names."""
    kind = QTextDocument.ResourceType.ImageResource
    for url in (QUrl(str(path)), QUrl.fromLocalFile(str(path))):
        value = doc.resource(kind, url)
        # (Qt keeps what it read as a QPixmap or a QImage)
        if isinstance(value, (QImage, QPixmap)) and not value.isNull():
            return True
    return False


def test_qt_would_load_the_picture(picture):
    # (lo que se evita: un QTextDocument corriente lee el archivo del disco)
    path, a = picture
    doc = QTextDocument()
    doc.setHtml(a.rich)
    assert _loaded(doc, path)


def _drawn(doc: QTextDocument) -> QImage:
    """DOC drawn on a white image, as the page would show it."""
    doc.setTextWidth(200)
    out = QImage(200, 200, QImage.Format.Format_RGB32)
    out.fill(QColor("white"))
    painter = QPainter(out)
    doc.drawContents(painter)
    painter.end()
    return out


def _red(image: QImage) -> bool:
    """Whether the red picture shows anywhere in IMAGE."""
    return any(image.pixelColor(x, y) == QColor("red") for x in range(0, 200, 2) for y in range(0, 200, 2))


def test_qt_would_draw_the_picture(picture):
    path, a = picture
    doc = QTextDocument()
    doc.setHtml(a.rich)
    assert _red(_drawn(doc))


def test_the_painted_text_loads_no_picture(picture):
    path, a = picture
    doc = richtext.Inert()
    richtext.prepare(doc, a, QFont())
    # Ni se dibuja ni queda guardada; el texto sigue ahí.
    assert not _red(_drawn(doc))
    assert not _loaded(doc, path)
    assert "ab" in doc.toPlainText()


def test_the_editors_document_loads_no_picture(picture):
    # El editor de la página usa el documento propio de un QGraphicsTextItem, que no es Inert.
    path, a = picture
    editor = QGraphicsTextItem()
    editor.setTextWidth(200)
    doc = editor.document()
    richtext.prepare(doc, a, QFont(), margin=None)
    # (resource() of this document would load the file itself: only what is drawn is checked)
    assert not _red(_drawn(doc))
    assert "ab" in doc.toPlainText()


def test_odd_html_and_stylesheets(picture, tmp_path):
    path, a = picture
    sheet = tmp_path / "s.css"
    sheet.write_text("p { color: red; }")
    # An image Qt reads but the pattern may miss, and a stylesheet of the disk.
    rich = f'<html><head><link rel="stylesheet" type="text/css" href="{sheet}"/></head><body><p>ab</p>' \
           f'<p><IMG\nSRC="{path}"></p></body></html>'
    a = Annotation("FreeText", 0, (0, 0, 100, 100), rich=rich, contents="ab")
    editor = QGraphicsTextItem()
    for doc in (richtext.Inert(), editor.document()):
        richtext.prepare(doc, a, QFont())
        assert not _red(_drawn(doc))
        assert "ab" in doc.toPlainText()


def test_ordinary_rich_text_is_kept(picture):
    a = Annotation("FreeText", 0, (0, 0, 100, 100), color="#000000",
                   rich='<p>a<span style="font-weight:bold">b</span></p>', contents="ab")
    doc = richtext.Inert()
    richtext.prepare(doc, a, QFont())
    assert richtext.rich_of(doc, a) == '<p>a<span style="font-weight:bold">b</span></p>'


def test_the_cache_of_painting_uses_an_inert_document(picture):
    from py_pdftools.gui import paint

    path, a = picture
    out = QImage(200, 200, QImage.Format.Format_ARGB32)
    painter = QPainter(out)
    doc = paint._rich_document(painter, a, 100)
    painter.end()
    assert isinstance(doc, richtext.Inert)
    assert not _loaded(doc, path)
