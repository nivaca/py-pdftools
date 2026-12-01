"""Recortar las páginas en el archivo (pages/crop.py, Páginas > Recortar las páginas): a lo impreso, cada una o
todas a una caja, a márgenes, a una zona enmarcada, y enteras otra vez; también en páginas giradas."""

from __future__ import annotations

import pikepdf
import pymupdf
import pytest

from py_pdftools.pages import crop as C


@pytest.fixture
def doc(tmp_path):
    d = pymupdf.open()
    for i, (x, y) in enumerate(((100, 200), (150, 300), (100, 200))):
        p = d.new_page()
        p.draw_rect((x, y, x + 200, y + 200), fill=(0, 0, 0))
        if i == 2:
            p.set_rotation(90)
    d.new_page()  # (blank)
    d.save(tmp_path / "c.pdf")
    return tmp_path / "c.pdf"


def cropped(src, out, boxes, reset=False):
    d = pymupdf.open(src)
    pdf_boxes = {n: C.pdf_box(d[n], b) if b else None for n, b in boxes.items()}
    with pikepdf.open(src) as pdf:
        changed = C.set_crops(pdf, pdf_boxes, reset)
        pdf.save(out)
    return changed, pymupdf.open(out)


def test_each_to_its_content(doc, tmp_path):
    d = pymupdf.open(doc)
    boxes = C.content_boxes(d, list(range(4)), margin=0)
    assert boxes[3] is None  # (the blank page stays as it is)
    changed, out = cropped(doc, tmp_path / "e.pdf", boxes)
    assert changed == 3
    for n in range(3):
        # (the box drawn has a border of a point, and the ink is found every two points)
        assert abs(out[n].rect.width - 200) < 6 and abs(out[n].rect.height - 200) < 6, n
        assert C.ink_box(out[n]) is not None
    assert out[3].rect == d[3].rect


def test_one_box_for_all(doc, tmp_path):
    d = pymupdf.open(doc)
    boxes = C.content_boxes(d, [0, 1], margin=10, combined=True)
    assert boxes[0] == boxes[1]
    assert abs(boxes[0][0] - 90) < 3 and abs(boxes[0][3] - 510) < 3  # (from 100,200 to 350,500, and 10 more)


def test_margins_area_and_reset(doc, tmp_path):
    d = pymupdf.open(doc)
    boxes = C.margin_boxes(d, [0], 10 * C.MM, 20 * C.MM, 0, 0)
    _, out = cropped(doc, tmp_path / "m.pdf", boxes)
    assert abs(out[0].rect.height - (842 - 30 * C.MM)) < 1 and abs(out[0].rect.width - 595) < 1
    assert C.margin_boxes(d, [0], 500, 500, 0, 0) == {0: None}  # (nothing would be left)
    changed, again = cropped(tmp_path / "m.pdf", tmp_path / "r.pdf", {0: None}, reset=True)
    assert changed == 1 and again[0].rect == d[0].rect


def test_in_the_window(doc, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(doc)
        assert w.a_crop in w.m_pages.actions()
        w.ask_crop = lambda chosen, area, preview=None: {"how": "each", "pad": 0, "chosen": False, "top": 0, "bottom": 0,
                                           "left": 0, "right": 0}
        assert w.crop_dialog()
        assert abs(w.doc[0].rect.width - 200) < 6 and abs(w.doc[2].rect.height - 200) < 6
        w.undo()
        assert w.doc[0].rect.width == 595
        w.ask_crop = lambda chosen, area, preview=None: {"how": "area", "pad": 0, "chosen": False, "top": 0, "bottom": 0,
                                           "left": 0, "right": 0}
        assert w.crop_dialog((50, 60, 350, 460), 0)
        assert (round(w.doc[0].rect.width), round(w.doc[0].rect.height)) == (300, 400)
    finally:
        w.annotations = w.saved = []
        w.drop_work()  # (the pages changed and not saved: no question when it closes)
        w.close()


def test_the_dialog():
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.crop_dialog import CropDialog

    QApplication.instance() or QApplication([])
    d = CropDialog(0, False)
    assert d.chosen_how() == "combined" and not d.buttons["area"].isEnabled() and not d.only_chosen.isEnabled()
    d.buttons["margins"].setChecked(True)
    assert d.margins["top"].isEnabled() and not d.pad.isEnabled()
    assert d.options()["how"] == "margins" and d.options()["chosen"] is False
    d.deleteLater()
    d = CropDialog(3, True)
    assert d.chosen_how() == "area" and d.only_chosen.isChecked()
    d.deleteLater()


def test_removing_what_is_outside(tmp_path):
    """As mutool trim: what lies outside the box is taken out of the content, not only hidden."""
    d = pymupdf.open()
    for rotation in (0, 90):
        p = d.new_page()
        p.insert_text((100, 100), "KEEPME", fontsize=14)
        p.insert_text((100, 700), "SECRET", fontsize=14)
        p.set_rotation(rotation)
    d.save(tmp_path / "s.pdf")
    d = pymupdf.open(tmp_path / "s.pdf")
    boxes = {0: (50, 50, 400, 300), 1: (0, 0, d[1].rect.width / 2, d[1].rect.height)}
    # (the second page is turned: its words run down the left half as it is shown)
    assert C.remove_outside(d, boxes) == 2
    d.save(tmp_path / "t.pdf", garbage=3)
    out = pymupdf.open(tmp_path / "t.pdf")
    assert "KEEPME" in out[0].get_text() and "SECRET" not in out[0].get_text()
    assert abs(out[0].rect.width - 350) < 1 and abs(out[0].rect.height - 250) < 1
    # Sin el texto en el archivo: ni con la caja quitada vuelve
    out[0].set_cropbox(out[0].mediabox)
    assert "SECRET" not in out[0].get_text()
    assert abs(out[1].rect.width - 421) < 1  # (half of the turned page, 842 wide as it is shown)
    assert b"SECRET" not in (tmp_path / "t.pdf").read_bytes()


def test_removing_in_the_window(doc, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(doc)
        w.ask_crop = lambda chosen, area, preview=None: {"how": "margins", "pad": 0, "chosen": False, "remove": True,
                                           "top": 0, "bottom": 0, "left": 100, "right": 0}
        assert w.crop_dialog()
        assert abs(w.doc[0].rect.width - (595 - 100 * C.MM)) < 1
        w.undo()
        assert w.doc[0].rect.width == 595
    finally:
        w.annotations = w.saved = []
        w.drop_work()
        w.close()


def test_the_preview_of_the_crop(tmp_path, monkeypatch):
    """The page in view, cropped as the choices say: to its content, to the margins written, to one box for
    all (only this page measured when there are many); an edge of the box dragged writes the margins."""
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui import crop_dialog
    from py_pdftools.gui.crop_dialog import CropDialog

    QApplication.instance() or QApplication([])
    doc = pymupdf.open()
    for k in range(3):
        doc.new_page(width=400, height=600).insert_text((100 + 20 * k, 200), "INK", fontsize=30)
    d = CropDialog(0, False, None, {"doc": doc, "page": 1, "pages": [], "area": None})
    d.buttons["each"].setChecked(True)
    d.pad.setValue(0)
    box, note = d.preview_box()
    ink = C.ink_box(doc[1])
    assert box == pytest.approx(ink) and note == "Page 2"
    d.buttons["combined"].setChecked(True)
    box, _ = d.preview_box()
    assert box[0] == pytest.approx(C.ink_box(doc[0])[0]) and box[2] == pytest.approx(C.ink_box(doc[2])[2])
    d.buttons["margins"].setChecked(True)
    for key in ("top", "bottom", "left", "right"):
        d.margins[key].setValue(10)
    box, _ = d.preview_box()
    assert box == pytest.approx((10 * C.MM, 10 * C.MM, 400 - 10 * C.MM, 600 - 10 * C.MM))
    d.buttons["each"].setChecked(True)
    d.preview.box_dragged.emit((50.0, 60.0, 300.0, 500.0))  # (a box's edges dragged in the preview)
    assert d.chosen_how() == "margins"
    assert [d.margins[k].value() for k in ("left", "top", "right", "bottom")] == \
        [round(50 / C.MM, 1), round(60 / C.MM, 1), round(100 / C.MM, 1), round(100 / C.MM, 1)]
    monkeypatch.setattr(crop_dialog, "MEASURED", 2)  # (many pages: the one in view only)
    d.buttons["combined"].setChecked(True)
    box, note = d.preview_box()
    assert box == pytest.approx(C.grown(C.ink_box(doc[1]), d.pad.value() * C.MM, doc[1])) and "only" in note
    d.deleteLater()
