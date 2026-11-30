"""Help > User manual opens the manual that goes with the program, in a tab; Shift+F1, at the section of the mode
in use. The copies in the package keep up with those of docs/ (tools/manual_copies.py)."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]


def test_the_copies_keep_up():
    # (las del paquete: las mismas páginas y marcadores que las de docs/, más pequeñas)
    for lang in ("en", "es"):
        full, small = ROOT / "docs" / f"MANUAL_{lang}.pdf", ROOT / "src" / "py_pdftools" / "help" / f"MANUAL_{lang}.pdf"
        with pymupdf.open(full) as a, pymupdf.open(small) as b:
            assert a.page_count == b.page_count and a.get_toc() == b.get_toc(), \
                f"run tools/manual_copies.py ({lang})"
        assert small.stat().st_size < full.stat().st_size


def test_opened_at_the_mode(tmp_path, monkeypatch):
    from py_pdftools.gui import tabs
    from py_pdftools.gui.window import _WINDOWS, MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(tabs, "_ask_close_many", lambda parent, count, quitting: (True, True))
    w = MainWindow()
    try:
        w.set_mode("annotate")
        win = w.open_manual(here=True)
        assert win is not None and win.path.name == "MANUAL_en.pdf"
        with pymupdf.open(win.path) as doc:
            annotating = [e for e in doc.get_toc() if e[0] == 1][5][2]
        assert win.page == annotating - 1
    finally:
        for x in list(_WINDOWS) + [w]:
            if x.host is not None:
                x.host.close()
            x.close()
        QApplication.processEvents()
