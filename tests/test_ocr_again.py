"""OCR again (core/ocr.py read_before, to_read, write_words; py-pdftools ocr --again; the panel's Read again): a scan
whose only text is invisible (an earlier OCR, often poor) can be read again, its old text taken out first; a
page with visible text never is."""

from __future__ import annotations

import shutil

import pymupdf
import pytest

from py_pdftools.core import ocr
from py_pdftools.core.ocr import PageResult, Word


def picture_of(text: str) -> bytes:
    """A page of TEXT as a picture, the way a scanner gives it."""
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=120)
    page.insert_text((30, 70), text, fontsize=30)
    return page.get_pixmap(dpi=300).tobytes("png")


def scans(tmp_path):
    """Three pages: a scan with a poor earlier OCR, a scan without text, a page of real text with a picture."""
    doc = pymupdf.open()
    for text in ("Arma virumque", "Troiae qui"):
        page = doc.new_page(width=400, height=120)
        page.insert_image(page.rect, stream=picture_of(text))
    doc[0].insert_text((30, 70), "Anna vimmqve", fontsize=30, render_mode=3)  # (a poor earlier OCR)
    page = doc.new_page(width=400, height=120)
    page.insert_image(pymupdf.Rect(300, 10, 390, 50), stream=picture_of("x"))
    page.insert_text((30, 70), "Real text", fontsize=20)
    path = tmp_path / "scans.pdf"
    doc.save(path)
    return path


def test_which_pages_are_read(tmp_path):
    doc = pymupdf.open(scans(tmp_path))
    assert [ocr.read_before(p) for p in doc] == [True, False, False]
    assert [ocr.to_read(p) for p in doc] == [False, True, False]
    assert [ocr.to_read(p, again=True) for p in doc] == [True, True, False]  # (visible text: never)


def test_the_old_text_goes_before_the_new_is_written(tmp_path):
    doc = pymupdf.open(scans(tmp_path))
    words = (Word("Arma", (30, 45, 110, 75), 95, (1, 1, 0)), Word("virumque", (120, 45, 270, 75), 95, (1, 1, 1)))
    ocr.write_words(doc[0], PageResult(0, 0, words))
    assert doc[0].get_text().split() == ["Arma", "virumque"]  # (not "Anna vimmqve" too)
    assert ocr.read_before(doc[0])  # (and could be read again once more)


@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract is not installed")
def test_the_command_line_reads_them_again(tmp_path, capsys):
    from py_pdftools.cli import main

    source = scans(tmp_path)
    plain, again = tmp_path / "plain.pdf", tmp_path / "again.pdf"
    assert main(["ocr", str(source), "-l", "eng", "-o", str(plain)]) == 0
    assert main(["ocr", str(source), "-l", "eng", "--again", "-o", str(again)]) == 0
    assert "Anna" in pymupdf.open(plain)[0].get_text()  # (without --again: as it was)
    first = pymupdf.open(again)[0].get_text()
    assert "Anna" not in first and "Arma" in first
    assert pymupdf.open(again)[2].get_text().split() == ["Real", "text"]  # (visible text: untouched)


def test_the_panel_offers_them(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from py_pdftools.gui.ocr_dialog import OcrOptions

    options = OcrOptions("eng")
    options.set_pages(3, [1], [], 0, read_before=[0])
    options.all.setChecked(True)
    assert options.page_list() == [1] and "(1)" in options.all.text()
    options.again.setChecked(True)
    assert options.page_list() == [0, 1] and "(2)" in options.all.text()
    options.set_pages(3, [1], [], 0, read_before=[])
    assert not options.again.isEnabled()


def test_forced_a_page_with_visible_text_becomes_a_picture_and_is_read(tmp_path):
    """FORCE: a page with visible text is made a picture of itself first (its annotations stay), then its text
    written invisible; without FORCE it is never read."""
    doc = pymupdf.open(scans(tmp_path))
    page = doc[2]
    page.add_text_annot((50, 50), "A note")
    assert not ocr.to_read(page, again=True) and ocr.to_read(page, force=True)
    words = (Word("Real", (30, 50, 80, 75), 95, (1, 1, 0)), Word("text", (85, 50, 130, 75), 95, (1, 1, 1)))
    ocr.write_words(page, PageResult(2, 0, words), force=True)
    page = doc[2]
    assert page.get_text().split() == ["Real", "text"] and not ocr.visible_text(page)  # (only the OCR's now)
    assert page.get_images() and [a.info["content"] for a in page.annots()] == ["A note"]


@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract is not installed")
def test_the_command_line_forced(tmp_path):
    from py_pdftools.cli import main

    out = tmp_path / "forced.pdf"
    assert main(["ocr", str(scans(tmp_path)), "-l", "eng", "--force", "-o", str(out)]) == 0
    third = pymupdf.open(out)[2]
    assert "Real" in third.get_text() and not ocr.visible_text(third)


def test_the_quality_of_each_page():
    """The share of the words of a page read with confidence; the pages below POOR are read poorly."""
    good = PageResult(0, 0, tuple(Word("a", (0, 0, 1, 1), 95, (1, 1, i)) for i in range(10)))
    bad = PageResult(1, 0, tuple(Word("a", (0, 0, 1, 1), 95 if i < 6 else 20, (1, 1, i)) for i in range(10)))
    empty = PageResult(2, 0, ())
    assert good.quality() == 1.0 and abs(bad.quality() - 0.6) < 1e-9 and empty.quality() == 1.0
    assert ocr.poor_pages([good, bad, empty]) == [1]
