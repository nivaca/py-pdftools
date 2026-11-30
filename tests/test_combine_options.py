"""The options of combining, as PDFsam's merge (pages/combine.py): a blank page after a file of odd pages, the file's
name at the foot, every page as wide as the first, and the form fields of each file kept apart."""

from __future__ import annotations

import pymupdf

from py_pdftools.pages import combine


def make(path, pages, width=595, height=842, field=False):
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page(width=width, height=height)
        page.insert_text((72, 100), f"{path.stem} {i + 1}", fontsize=12)
        if field and i == 0:
            w = pymupdf.Widget()
            w.field_name, w.field_type, w.field_value = "name", pymupdf.PDF_WIDGET_TYPE_TEXT, path.stem
            w.rect = pymupdf.Rect(100, 200, 300, 220)
            page.add_widget(w)
    doc.save(path)
    return combine.Part(path)


def test_blank_after_odd_and_footer(tmp_path):
    parts = [make(tmp_path / "a.pdf", 3), make(tmp_path / "b.pdf", 2), make(tmp_path / "c.pdf", 1)]
    out = tmp_path / "out.pdf"
    assert combine.combine(parts, out, blank_after_odd=True, footer=True) == 7  # (3 + a blank, 2, 1: the last none)
    doc = pymupdf.open(out)
    assert doc[3].get_text().strip() == "" and doc[4].get_text().startswith("b 1")
    assert "a.pdf" in doc[0].get_text() and "c.pdf" in doc[6].get_text()


def test_same_width(tmp_path):
    parts = [make(tmp_path / "a.pdf", 1), make(tmp_path / "letter.pdf", 1, 612, 792)]
    out = tmp_path / "out.pdf"
    combine.combine(parts, out, same_width=True)
    doc = pymupdf.open(out)
    assert round(doc[1].rect.width) == 595 and round(doc[1].rect.height) == round(792 * 595 / 612)
    x0, y0, x1, y1 = doc[1].get_text("words")[0][:4]
    assert abs(x0 - 72 * 595 / 612) < 1  # (the content scaled with it)


def test_fields_apart(tmp_path):
    parts = [make(tmp_path / "Ana.pdf", 1, field=True), make(tmp_path / "Ben.pdf", 1, field=True)]
    out = tmp_path / "out.pdf"
    combine.combine(parts, out, fields_apart=True)
    found = {w.field_name: w.field_value for page in pymupdf.open(out) for w in page.widgets()}
    assert found == {"1.name": "Ana", "2.name": "Ben"}


def test_the_dialog(tmp_path):
    """Combine files: To the top and To the bottom, By name (numbers as numbers), the total of pages, and
    the documents open added at once."""
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.combine_dialog import CombineDialog

    QApplication.instance() or QApplication([])
    parts = [make(tmp_path / f"scan_{n}.pdf", n) for n in (10, 2, 1)]
    d = CombineDialog()
    d.add_paths([p.path for p in parts])
    assert "13 pages in all" in d.total.text()
    d.sort_by_name()
    assert [p.stem for p in d.paths()] == ["scan_1", "scan_2", "scan_10"]
    d.tree.topLevelItem(2).setSelected(True)
    d.move_to_end(False)
    assert [p.stem for p in d.paths()] == ["scan_10", "scan_1", "scan_2"]
    d.tree.topLevelItem(0).setText(1, "99")  # (a page it hasn't: said, in red)
    assert d.problem.text() and not d.b_ok.isEnabled() and not d.total.text()
    d.deleteLater()
