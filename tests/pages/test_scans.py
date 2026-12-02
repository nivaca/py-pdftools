"""Las páginas escaneadas limpias (pages/scans.py): enderezadas, recortadas al texto, los pliegos partidos por el
lomo, el fondo igualado; en la ventana y desde la línea de comandos."""

import io

import pikepdf
import pymupdf
import pytest
from PIL import Image, ImageDraw, ImageFilter

from py_pdftools.core.ocr import tilt
from py_pdftools.pages import scans

LINE = "Arma virumque cano Troiae qui primus ab oris"


def spread(path, angle=3.0, two=True):
    """A photocopied spread (or one page): grey paper, a shadow at the spine, dark scanner borders, tilted."""
    width = 842 if two else 421
    src = pymupdf.open()
    page = src.new_page(width=width, height=595)
    for half in ((0, 421) if two else (0,)):
        for i in range(22):
            page.insert_text((half + 70, 80 + i * 20), LINE, fontsize=11)
    pix = page.get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples).point(lambda v: int(v * 0.75 + 30))
    w, h = img.size
    if two:
        shadow = Image.new("L", (w, h), 0)
        ImageDraw.Draw(shadow).rectangle((w // 2 - 25, 0, w // 2 + 25, h), fill=110)
        img = Image.composite(Image.new("L", (w, h), 40), img, shadow.filter(ImageFilter.GaussianBlur(20)))
    img = img.rotate(angle, fillcolor=20, resample=Image.Resampling.BICUBIC)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, w, 25), fill=15)
    d.rectangle((0, h - 20, w, h), fill=15)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85)
    doc = pymupdf.open()
    p = doc.new_page(width=width, height=595)
    p.insert_image(p.rect, stream=out.getvalue())
    doc.save(path)
    return path


def drawn(page, dpi=100):
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)


def test_a_spread_cleaned(tmp_path):
    path = spread(tmp_path / "s.pdf")
    doc = pymupdf.open(path)
    p = scans.plan(doc[0], scans.Options(split=True))
    assert abs(p.angle + 3) <= 0.5 and len(p.boxes) == 2
    (l0, t0, r0, b0), (l1, t1, r1, b1) = p.boxes
    # (each half: its text and a margin; not the borders, not the spine)
    assert 55 < l0 < 70 and 290 < r0 < 330 and 55 < t0 < 75 and 495 < b0 < 525
    assert 475 < l1 < 492 and 700 < r1 < 750 and r0 < 421 < l1
    with pikepdf.open(path) as pdf:
        assert scans.apply(pdf, doc, [p]) == 1
        pdf.save(tmp_path / "c.pdf")
    clean = pymupdf.open(tmp_path / "c.pdf")
    assert len(clean) == 2 and clean[0].rect.height > clean[0].rect.width
    assert abs(tilt(drawn(clean[0]))) <= 0.5  # (straight now)
    assert (tmp_path / "c.pdf").stat().st_size < path.stat().st_size * 1.1  # (no picture written again)
    assert scans.describe([p]) == "1 straightened, 1 cropped, 1 split"


def test_the_background_made_even(tmp_path):
    path = spread(tmp_path / "s.pdf", angle=0)
    doc = pymupdf.open(path)
    before = drawn(doc[0], 40)
    assert scans.clean_images(doc, [0], specks=True) == (1, 0)
    after = drawn(doc[0], 40)
    w, h = after.size
    # (the spine: dark before, white now; and the paper whiter)
    spine = (w // 2, h // 2)
    assert after.getpixel(spine) > max(200, before.getpixel(spine) + 40)
    assert after.getpixel((w // 4, h // 12)) > before.getpixel((w // 4, h // 12))
    xref = doc[0].get_images()[0][0]
    assert "DCT" in doc.xref_get_key(xref, "Filter")[1]  # (a JPEG still)


def test_a_single_page_is_not_split(tmp_path):
    doc = pymupdf.open(spread(tmp_path / "one.pdf", angle=0, two=False))
    assert len(scans.plan(doc[0], scans.Options(split=True)).boxes) == 1


def test_command_line(tmp_path, capsys):
    from py_pdftools.cli import main

    path = spread(tmp_path / "s.pdf")
    out = tmp_path / "o.pdf"
    assert main(["clean-scans", str(path), "-o", str(out), "--split", "--even"]) == 0
    assert len(pymupdf.open(out)) == 2 and "1 split" in capsys.readouterr().out


def test_in_the_window(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.scans_dialog import ScansDialog
    from py_pdftools.gui.window import MainWindow

    d = ScansDialog(0)
    d.split.setChecked(True)
    d.even.setChecked(True)
    options, only = d.options()
    assert options.split and options.even and options.straighten and not only
    d.deleteLater()
    w = MainWindow()
    try:
        assert w.open_path(spread(tmp_path / "s.pdf"))
        assert w.clean_scans_dialog((options, False))
        assert w.count == 2
        w.undo()  # (the background)
        w.undo()  # (the cleaning)
        assert w.count == 1
    finally:
        w.maybe_discard = lambda: True
        w.drop_work()
        w.close()
        w.deleteLater()
