"""A name that says something (core/filename.py): the title, or the largest heading of the first page, proposed in
place of a file name that says nothing (download (3), 1-s2.0-...-main); a good name is left."""

from __future__ import annotations

import pymupdf
import pytest

from py_pdftools.core import filename as f


@pytest.mark.parametrize("stem, empty", [
    ("download (3)", True), ("1-s2.0-S0010482518-main", True), ("scan_0012", True), ("document", True),
    ("Vergil - Aeneid", False), ("Smith 2020 Medieval Glosses", False), ("μῆνις", False)])
def test_meaningless(stem, empty):
    assert f.meaningless(stem) is empty


def article(title: str = "") -> pymupdf.Document:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 80), "Glosses on Priscian in Twelfth-Century", fontsize=20)
    page.insert_text((72, 104), "Manuscripts", fontsize=20)
    for i in range(10):
        page.insert_text((72, 140 + i * 14), "Body text of the article goes on here.", fontsize=10)
    if title:
        doc.set_metadata({"title": title})
    return doc


def test_the_name_proposed():
    assert f.suggested(article(), "download (3)") == "Glosses on Priscian in Twelfth-Century Manuscripts"
    assert f.suggested(article("Microsoft Word - De glossis.docx"), "download") == "De glossis"
    assert f.suggested(article("A: title / with? bad * chars"), "main") == "A title with bad chars"
    assert f.suggested(article(), "Smith 2020") == "Smith 2020"  # (a name that says something: left)
    assert len(f.safe("word " * 40)) <= f.LONGEST


def test_save_as_proposes_it(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    from PySide6.QtWidgets import QApplication, QFileDialog

    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    article().save(tmp_path / "download (3).pdf")
    w = MainWindow()
    assert w.open_path(tmp_path / "download (3).pdf")
    asked = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (asked.append(a[2]), ("", ""))[1])
    w.save_as_dialog()
    w.ask_new_pdf("Copy", "download (3)-repaired.pdf")
    assert asked[0].endswith("Glosses on Priscian in Twelfth-Century Manuscripts.pdf")
    assert asked[1].endswith("Glosses on Priscian in Twelfth-Century Manuscripts-repaired.pdf")
    w.close()
