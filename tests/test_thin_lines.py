"""Settings > Performance > Show thin lines at least one pixel wide: MuPDF's least width of a line, in the window and
in the processes that draw the pages (it travels with the antialiasing)."""

from __future__ import annotations

import pymupdf

from py_pdftools.core import rendering


def test_a_hairline_shows(tmp_path):
    path = tmp_path / "lines.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=200, height=100)
    page.draw_line((10, 50), (190, 50), color=(0, 0, 0), width=0.02)  # (a hairline, far thinner than a pixel)
    doc.save(path)
    st = path.stat()
    stamp = (st.st_mtime_ns, st.st_size)

    def darkest(levels):
        w, h, stride, data = rendering.render(str(path), "", stamp, 0, 0.5, antialias=levels)
        return min(data[(25 * stride) + x * 3] for x in range(10, 90))

    thin = darkest((8, 8, 0.0))
    shown = darkest((8, 8, 1.0))
    rendering.render(str(path), "", stamp, 0, 0.5, antialias=(8, 8, 0.0))  # (and back, for the next)
    assert shown < thin - 60  # (the line, a pixel wide, is much darker)


def test_the_setting(monkeypatch):
    from py_pdftools.core import config
    from py_pdftools.gui import performance

    monkeypatch.setattr(config, "get", lambda key: {"thin_lines": True}.get(key))
    try:
        values = performance.apply()
        assert values["thin_lines"] and performance.ANTIALIAS[2] == performance.THIN_LINE
    finally:
        monkeypatch.undo()
        performance.apply()  # (as the settings say again: the tests after this one see their usual drawing)
