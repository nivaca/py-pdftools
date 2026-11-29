"""A copy for printing (pages/printcopy.py; py-pdftools for-print; File > Save a copy > For printing): page boxes
drawn, a draft without pictures, thin lines thickened, text (and lines) in black, the other colours kept."""

from __future__ import annotations

import pymupdf
import pytest

from py_pdftools.pages import printcopy as pc


def sample(path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Grey text", fontsize=20, color=(0.6, 0.6, 0.6))
    page.draw_rect(pymupdf.Rect(72, 200, 300, 260), color=(0, 0, 1), fill=(1, 0.8, 0.8), width=0.1)
    page.insert_text((72, 300), "Red text", fontsize=20, color=(1, 0, 0))
    page.draw_rect(pymupdf.Rect(72, 320, 300, 380), color=(0, 0.6, 0), width=2)
    page.insert_image(pymupdf.Rect(350, 100, 500, 200), pixmap=pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 40, 40), 0))
    page.set_trimbox(pymupdf.Rect(20, 20, 575, 822))
    doc.save(path)
    return path


def test_everything_at_once(tmp_path):
    from py_pdftools.cli import main

    out = tmp_path / "out.pdf"
    assert main(["for-print", str(sample(tmp_path / "in.pdf")), "-o", str(out), "--boxes", "--draft",
                 "--thin-lines", "0.5", "--black-text"]) == 0
    page = pymupdf.open(out)[0]
    assert {t["color"] for t in page.get_texttrace()} == {(0.0, 0.0, 0.0)}
    drawn = page.get_drawings()
    assert drawn[0]["color"] == (0.0, 0.0, 1.0) and drawn[0]["width"] == 0.5  # (its colour kept, thicker)
    assert drawn[1]["color"] == pytest.approx((0, 0.6, 0), abs=0.01) and drawn[1]["width"] == 2
    assert not page.get_images() or all(i[2] <= 1 for i in page.get_images(full=True))  # (the picture emptied)
    assert any(d["rect"] == pymupdf.Rect(20, 20, 575, 822) for d in drawn)  # (the trim box)


def test_black_lines_and_nothing_chosen(tmp_path):
    source = sample(tmp_path / "in.pdf")
    pc.make(source, tmp_path / "l.pdf", pc.Options(black_lines=True))
    colours = [d["color"] for d in pymupdf.open(tmp_path / "l.pdf")[0].get_drawings()]
    assert all(c == (0.0, 0.0, 0.0) for c in colours if c is not None)
    with pytest.raises(pc.PrintCopyError):
        pc.make(source, tmp_path / "x.pdf", pc.Options())
