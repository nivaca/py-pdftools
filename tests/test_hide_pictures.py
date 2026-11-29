"""View > Page layout > Hide the pictures: the pages drawn without their pictures (text and drawings only), in the
processes that draw and in the window; the file doesn't change."""

from __future__ import annotations

import pymupdf

from py_pdftools.core import rendering


def sample(path):
    doc = pymupdf.open()
    page = doc.new_page(width=200, height=200)
    black = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 8, 8), 0)
    black.clear_with(0)  # (a new pixmap's pixels are whatever was in memory: black, surely)
    page.insert_image(pymupdf.Rect(0, 0, 200, 100), pixmap=black)
    page.insert_text((20, 150), "Text", fontsize=30)
    doc.save(path)
    return path


def dark(data, stride, y, width):
    return sum(1 for x in range(width) if data[y * stride + x * 3] < 100)


def test_drawn_without_pictures(tmp_path):
    path = sample(tmp_path / "p.pdf")
    st = path.stat()
    stamp = (st.st_mtime_ns, st.st_size)
    w, h, stride, data = rendering.render(str(path), "", stamp, 0, 1.0)
    assert dark(data, stride, 50, w) > 50  # (the black picture, square, in the middle)
    w, h, stride, data = rendering.render(str(path), "", stamp, 0, 1.0, pictures=False)
    assert dark(data, stride, 50, w) == 0 and dark(data, stride, 140, w) > 0  # (the text stays)
    assert pymupdf.open(path)[0].get_images()  # (the file as it was)


def test_the_window(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from py_pdftools.gui.canvas import page_image
    from py_pdftools.gui.window import MainWindow

    path = sample(tmp_path / "p.pdf")
    w = MainWindow()
    try:
        assert w.open_path(path)
        w.a_no_pictures.setChecked(True)
        assert w.canvas.no_pictures and w.settings.value("no_pictures") == "true"
        image = page_image(w.doc[0], 1.0, pictures=False)
        assert image.pixelColor(100, 50).value() > 200  # (white where the picture was)
    finally:
        w.close()
