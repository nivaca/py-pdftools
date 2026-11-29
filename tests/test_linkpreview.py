"""La imagen de adonde va un enlace (gui/linkpreview.py): sale tras un momento sobre un enlace del documento,
con el ancho de lo impreso y la etiqueta de la página; no para una dirección web; se va al salir; se apaga en
la configuración."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication

from py_pdftools.core import config
from py_pdftools.gui.linkpreview import target_of


@pytest.fixture
def window(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "notes.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "See the note.", fontsize=12)
    doc.new_page().insert_text((100, 500), "1. The note itself, far down the page.", fontsize=12)
    page = doc[0]
    page.insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(72, 88, 150, 104), "page": 1,
                      "to": pymupdf.Point(100, 490)})
    page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(72, 200, 150, 220), "uri": "https://x.org"})
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 800)
    w.show()
    assert w.open_path(path)
    QApplication.processEvents()
    yield w
    w.annotations = w.saved = []
    w.close()


def test_the_target(window):
    links = window.canvas.page_links(0)
    inside = next(link for _r, link in links if link.get("kind") == pymupdf.LINK_GOTO)
    web = next(link for _r, link in links if link.get("kind") == pymupdf.LINK_URI)
    page, y = target_of(window.doc, inside)
    assert page == 1 and abs(y - 490) < 20
    assert target_of(window.doc, web) is None


def test_the_picture(window):
    c = window.canvas
    preview = c.preview()
    rect, link = next((r, link) for r, link in c.page_links(0) if link.get("kind") == pymupdf.LINK_GOTO)
    assert preview.over(0, rect, link, QPoint(100, 100))
    assert preview.timer.isActive() and not preview.isVisible()
    preview.timer.stop()
    preview._show_pending()  # (as if the pointer had stayed WAIT_MS)
    assert preview.isVisible() and preview.shown_for == (0, tuple(rect))
    pix = preview.pixmap()
    assert abs(pix.width() / (pix.devicePixelRatio() or 1) - 460) <= 2  # (MuPDF counts the pixels outwards)
    preview.leave()
    assert not preview.isVisible()
    # Una dirección web: el texto de siempre, sin imagen
    web_rect, web = next((r, link) for r, link in c.page_links(0) if link.get("kind") == pymupdf.LINK_URI)
    assert not preview.over(0, web_rect, web, QPoint(100, 100))
    config.set("link_preview", False)
    assert not preview.over(0, rect, link, QPoint(100, 100))


def test_on_the_bookmarks(window):
    window.doc.set_toc([[1, "The note", 2, {"kind": pymupdf.LINK_GOTO, "page": 1, "to": pymupdf.Point(100, 490)}]])
    window.outline_refresh()
    item = window.outline_tree.topLevelItem(0)
    window._outline_hover(item)
    preview = window.canvas.preview()
    assert preview.timer.isActive()
    preview.timer.stop()
    preview._show_pending()
    assert preview.isVisible()
    preview.leave()
