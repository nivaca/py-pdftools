"""Las fotografías escaneadas juntas, cada una aparte y enderezada (pages/photosplit.py, como Stirling-PDF)."""

from __future__ import annotations

import math

import pymupdf
import pytest

from py_pdftools.pages import photosplit as P


@pytest.fixture
def scan(tmp_path):
    d = pymupdf.open()
    p = d.new_page(width=600, height=800)
    p.draw_rect(pymupdf.Rect(0, 0, 600, 800), color=None, fill=(0.96, 0.96, 0.95))  # (the glass)
    p.draw_rect(pymupdf.Rect(40, 40, 260, 200), color=None, fill=(0.3, 0.4, 0.6))
    p.draw_rect(pymupdf.Rect(330, 60, 560, 230), color=None, fill=(0.6, 0.3, 0.2))
    c, s = math.cos(math.radians(12)), math.sin(math.radians(12))  # (one turned 12 degrees)
    pts = [(300 + x * c - y * s, 520 + x * s + y * c) for x, y in ((-100, -70), (100, -70), (100, 70), (-100, 70))]
    p.draw_polyline(pts + [pts[0]], color=None, fill=(0.2, 0.5, 0.3), closePath=True)
    d.new_page(width=600, height=800)  # (nothing on it)
    d.save(tmp_path / "scan.pdf")
    return tmp_path / "scan.pdf"


def test_each_photograph_found_and_straightened(scan):
    page = pymupdf.open(scan)[0]
    photos = P.split_page(page, dpi=150)
    assert len(photos) == 3
    expected = [(220, 160), (230, 170), (200, 140)]  # (points)
    for pix, (w, h) in zip(photos, expected):
        assert abs(pix.width - w * 150 / 72) < 0.1 * w * 150 / 72 and abs(pix.height - h * 150 / 72) < 0.12 * h * 150 / 72
    turned = photos[2]
    row = {turned.pixel(x, turned.height // 2) for x in (3, turned.width // 2, turned.width - 4)}
    assert len(row) == 1  # (straightened: its own colour from edge to edge, no glass at the ends)


def test_nothing_found(scan):
    with pytest.raises(P.SplitError):
        P.split_to_pdf(pymupdf.open(scan)[1])


def test_from_the_window(scan, tmp_path, monkeypatch):
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.window import _WINDOWS, MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(scan)
        out = tmp_path / "photos.pdf"
        w.ask_new_pdf = lambda title, name: out
        opened = []
        monkeypatch.setattr(w, "open_made", lambda target, *a: opened.append(target))
        assert w.split_photos()
        assert opened == [out] and pymupdf.open(out).page_count == 3
        w.show_page(1)
        assert not w.split_photos()  # (a page with none: said, nothing made)
    finally:
        for x in list(_WINDOWS):
            x.close()
