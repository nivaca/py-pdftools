"""The pictures with their resolution as placed (core/imageres.py; Tools > Pictures and their resolution;
py-pdftools audit --pictures)."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication

from py_pdftools.core.imageres import pictures


def sample(path=None):
    doc = pymupdf.open()
    page = doc.new_page()
    rgb = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 300, 150), 0)
    page.insert_image(pymupdf.Rect(72, 72, 216, 144), pixmap=rgb)  # (2 × 1 inches: 150 dpi)
    page.insert_image(pymupdf.Rect(72, 300, 144, 336), pixmap=rgb, rotate=90)  # (turned: 600 dpi)
    grey = pymupdf.Pixmap(pymupdf.csGRAY, (0, 0, 600, 600), 0)
    doc.new_page().insert_image(pymupdf.Rect(300, 300, 372, 372), pixmap=grey)  # (1 inch: 600 dpi)
    if path:
        doc.save(path)
    return doc


def test_resolutions_as_placed():
    found = pictures(sample())
    assert [(p.page, p.width, p.height, p.dpi, p.colour) for p in found] == [
        (0, 300, 150, 150.0, "RGB"), (0, 300, 150, 600.0, "RGB"), (1, 600, 600, 600.0, "grey")]


def test_the_command_line(tmp_path, capsys):
    from py_pdftools.cli import main

    sample(tmp_path / "p.pdf")
    assert main(["audit", str(tmp_path / "p.pdf"), "--pictures", "--below", "300"]) == 0
    assert capsys.readouterr().out.strip().split("\n") == ["1\t300×150\t150 dpi\tRGB"]


def test_the_dialog_marks_the_low_ones(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.imageres_dialog import LOW_COLOUR, ImageResolutions

    went = []
    dialog = ImageResolutions(sample(), lambda n, r: went.append(n))
    assert dialog.table.rowCount() == 3 and dialog.low() == []  # (150 dpi is not below the usual 150)
    dialog.below.setValue(700)
    assert len(dialog.low()) == 3 and dialog.table.item(2, 0).foreground().color() == LOW_COLOUR
    dialog.table.cellDoubleClicked.emit(2, 0)
    assert went == [1]
