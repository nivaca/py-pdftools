"""Los textos del documento (metadatos, etiquetas de página, autores, marcadores, campos) se muestran como
texto: ninguna etiqueta ni ayuda emergente los lee como HTML."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel

from py_pdftools.annotate.annots import Annotation, Reply
from py_pdftools.gui.window import MainWindow

EVIL = '<b>Bold</b><img src="/tmp/x.png">'


@pytest.fixture
def evil(tmp_path):
    """A PDF whose strings are all HTML: title, author, page labels, a bookmark, a text field."""
    path = tmp_path / "evil.pdf"
    doc = pymupdf.open()
    for _ in range(2):
        doc.new_page()
    doc.set_metadata({"title": EVIL, "author": EVIL})
    doc.set_page_labels([{"startpage": 0, "prefix": EVIL, "style": "D", "firstpagenum": 1}])
    doc.set_toc([[1, EVIL, 1]])
    field = pymupdf.Widget()
    field.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    field.field_name = "<i>name</i>"
    field.field_label = "<u>Label</u>"
    field.rect = pymupdf.Rect(72, 72, 272, 96)
    doc[0].add_widget(field)
    doc.save(path)
    return path


@pytest.fixture
def window(evil, tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(1100, 800)
    w.show()
    assert w.open_path(evil)
    QApplication.processEvents()
    yield w
    w.annotations = w.saved = []
    w.drop_work()
    w.close()


def test_the_properties_show_metadata_as_text(evil):
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.docprops_dialog import DocumentPropertiesDialog

    dialog = DocumentPropertiesDialog(pymupdf.open(evil), evil)
    shown = [label for label in dialog.findChildren(QLabel) if label.text() == EVIL]
    assert len(shown) >= 2  # (title and author)
    assert all(label.textFormat() == Qt.TextFormat.PlainText for label in shown)
    dialog.deleteLater()


def test_the_page_label_is_escaped(window):
    text = window.page_details(0)
    assert "&lt;b&gt;Bold" in text and "<img" not in text


def test_bookmark_titles_in_tips(window):
    tree = window.outline_tree
    assert tree.topLevelItemCount() == 1
    tip = tree.topLevelItem(0).toolTip(0)
    assert "&lt;img" in tip and "<img" not in tip


def test_the_tip_of_an_annotation():
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.canvas import AnnotItem

    a = Annotation("note", 0, (10, 10, 30, 30), author=EVIL, contents="a & b",
                   replies=(Reply(author="<i>me</i>", contents="<b>yes</b>"),))
    tip = AnnotItem(0, a, False).toolTip()
    assert "&lt;b&gt;Bold&lt;/b&gt;&lt;img" in tip and "<img" not in tip
    assert "&lt;i&gt;me&lt;/i&gt;: &lt;b&gt;yes&lt;/b&gt;" in tip and "a &amp; b" in tip


def test_form_fields_by_their_names(window):
    window.form_refresh()
    window._form_fill()
    editor = window._form_editors["<i>name</i>"]
    assert "&lt;i&gt;name" in editor.toolTip() and "<i>" not in editor.toolTip()
    labels = [label for label in window.findChildren(QLabel) if "<u>Label</u>" in label.text()]
    assert labels and all(label.textFormat() == Qt.TextFormat.PlainText for label in labels)
