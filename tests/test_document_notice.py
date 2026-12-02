"""A document opened says what it holds that a hidden panel would show (bookmarks, layers, attached files,
signatures), with a button for each, once a session (MainWindow.document_notice)."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication


def test_what_the_document_holds(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "d.pdf"
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page()
    doc.set_toc([[1, "One", 1], [1, "Two", 2]])
    doc.embfile_add("notes.txt", b"hello")
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 700)
    w.show()
    try:
        w.outline_dock.hide()
        w.attach_dock.hide()
        assert w.open_path(path)
        text = w.notice.text.text()
        assert "1 attached file" in text and "2 bookmarks" in text
        buttons = {b.text(): b for b in w.notice.buttons}
        buttons["Bookmarks"].click()
        assert w.outline_dock.isVisible()
        w.notice.hide()
        assert w.open_path(path) and not w.notice.isVisible()  # (once a session)
    finally:
        w.close()


def test_a_file_in_a_temporary_folder(tmp_path, monkeypatch):
    """A file opened from a temporary folder (a mail attachment, /tmp) is warned of, with Save as…"""
    from pathlib import Path

    from py_pdftools.gui.window import MainWindow, in_temporary_folder

    assert in_temporary_folder(tmp_path / "x.pdf")  # (pytest's folders are in the temporary one)
    assert not in_temporary_folder(Path("/home/someone/Documents/x.pdf"))
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "mail.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(path)
        assert "temporary folder" in w.notice.text.text() and "Save as…" in [b.text() for b in w.notice.buttons]
    finally:
        w.close()


def test_a_pdf_a_says_so(tmp_path, monkeypatch):
    """A PDF/A opened says so, with a button to Document properties."""
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "archive.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.set_xml_metadata('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF '
                         'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description rdf:about="" '
                         'xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/" pdfaid:part="2" pdfaid:conformance="B"/>'
                         '</rdf:RDF></x:xmpmeta>')
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    shown = []
    w.document_properties = lambda: shown.append(True)
    w.resize(900, 700)
    w.show()
    try:
        assert w.open_path(path)
        assert "It says it follows PDF/A-2b" in w.notice.text.text()
        {b.text(): b for b in w.notice.buttons}["Properties"].click()
        assert shown == [True]
    finally:
        w.close()
