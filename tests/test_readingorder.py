"""El orden de lectura por columnas (core/readingorder.py), y su efecto en la selección de texto."""

import pymupdf
from PySide6.QtWidgets import QApplication

from py_pdftools.core.readingorder import by_columns, xy_cut


def test_xy_cut():
    boxes = {"title": (50, 40, 550, 60), "foot": (50, 300, 550, 320)}
    for c, x in (("L", 50), ("R", 320)):
        for i in range(3):
            boxes[f"{c}{i}"] = (x, 80 + i * 60, x + 230, 130 + i * 60)
    assert xy_cut(boxes) == ["title", "L0", "L1", "L2", "R0", "R1", "R2", "foot"]
    assert xy_cut({"a": (0, 0, 10, 10)}) == ["a"] and xy_cut({}) == []
    # (touching boxes, no blank band: top to bottom, left to right)
    assert xy_cut({"b": (5, 20, 30, 30), "a": (0, 0, 20, 21)}) == ["a", "b"]


def two_columns(path):
    """A page whose text is written line across both columns, as some programs write it: left line, right line,
    left line... MuPDF then gives one block for each written run."""
    doc = pymupdf.open()
    page = doc.new_page()
    for i in range(6):
        y = 100 + i * 14
        page.insert_text((60, y), f"left{i}", fontsize=11)
        page.insert_text((330, y), f"right{i}", fontsize=11)
    doc.save(path)
    return path


def test_selection_by_columns(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    path = two_columns(tmp_path / "a.pdf")
    words = pymupdf.open(path)[0].get_text("words", sort=False)
    texts = [w[4] for w in by_columns(words)]
    assert texts.index("left5") < texts.index("right0")  # (the left column first, all of it)
    w = MainWindow()
    try:
        assert w.open_path(path)
        assert w.canvas.text_order == "columns"
        w.canvas.select_all_text(0)
        assert w.canvas.selected_text().split()[:6] == [f"left{i}" for i in range(6)]
        w.canvas.set_text_order("file")
        w.canvas.select_all_text(0)
        assert w.canvas.selected_text().split()[:2] == ["left0", "right0"]  # (as the file has them)
    finally:
        w.close()
        w.deleteLater()


def turned(path, upright: pymupdf.Document):
    """The page of UPRIGHT stored on its side and shown upright by /Rotate 90, as a scanner's OCR often leaves
    a page: its lines run down the page in the file, across it on the screen."""
    doc = pymupdf.open()
    page = doc.new_page(width=upright[0].rect.height, height=upright[0].rect.width)
    page.show_pdf_page(page.rect, upright, 0, rotate=90)
    page.set_rotation(90)
    doc.save(path)
    return path


def test_columns_of_a_turned_page(tmp_path, monkeypatch):
    """On a page turned by /Rotate, the columns are those of the page as shown: read in the file's own
    coordinates, its lines would be columns, and a selection would take every other line."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    path = turned(tmp_path / "turned.pdf", pymupdf.open(two_columns(tmp_path / "upright.pdf")))
    page = pymupdf.open(path)[0]
    assert page.rotation == 90
    words = page.get_text("words", sort=False)
    texts = [w[4] for w in by_columns(words, page.rotation_matrix)]
    assert texts == [f"left{i}" for i in range(6)] + [f"right{i}" for i in range(6)]
    assert by_columns(words, page.rotation_matrix)[0] in words  # (the words as the file gives them)
    assert [w[4] for w in by_columns(words)] != texts  # (without the turn: the order this test is about)
    w = MainWindow()
    try:
        assert w.open_path(path)
        w.canvas.select_all_text(0)
        assert w.canvas.selected_text().split() == texts
    finally:
        w.close()
        w.deleteLater()
