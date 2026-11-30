"""A picture copied in another program pasted as a stamp (Ctrl+V on a page): in the middle of the page, at most half
its width, its proportions kept; the annotations the program copied itself are still pasted as before."""

from __future__ import annotations

import pymupdf
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication


def test_paste_picture(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    doc.new_page(width=600, height=800)
    doc.save(tmp_path / "a.pdf")
    w = MainWindow()
    try:
        assert w.open_path(tmp_path / "a.pdf")
        image = QImage(1600, 800, QImage.Format.Format_RGB32)
        image.fill(QColor("red"))
        board = QApplication.clipboard()
        board.setImage(image)
        # (copied by another program: the clipboard isn't ours)
        monkeypatch.setattr(type(board), "ownsClipboard", lambda self: False)
        assert w._clipboard_picture() is not None
        w.paste()
        stamp = w.annotations[-1]
        x0, y0, x1, y1 = stamp.rect
        assert stamp.kind == "stamp" and stamp.image.startswith(b"\x89PNG")
        assert abs((x1 - x0) - 300) < 1 and abs((y1 - y0) - 150) < 1  # (half the page wide, 2:1 as the picture)
        assert abs((x0 + x1) / 2 - 300) < 1 and abs((y0 + y1) / 2 - 400) < 1  # (in the middle)
        w.undo()
        assert not w.annotations
    finally:
        w.maybe_discard = lambda: True
        w.close()


def test_no_clipboard_at_all(monkeypatch):
    """Without a clipboard (a build system without a desktop, as Copr's), mimeData() gives None."""
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])

    class Board:
        def mimeData(self):
            return None

        def ownsClipboard(self):
            return False

    w = MainWindow()
    try:
        monkeypatch.setattr(QApplication, "clipboard", staticmethod(lambda: Board()))
        assert w._clipboard_picture() is None
    finally:
        monkeypatch.undo()
        w.close()
