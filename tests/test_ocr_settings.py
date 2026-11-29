"""Configuración > OCR (gui/prefs.py, core/ocr.py): los idiomas y cómo se leen las páginas, guardados y usados
por el panel del modo OCR y por la lectura; la revisión del sistema, solo en Ayuda."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.core import config, ocr


@pytest.fixture
def window(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    yield w
    w.close()


def test_the_page(window):
    from py_pdftools.gui.prefs import SettingsDialog

    d = SettingsDialog(window.prefs, window)
    titles = [d.pages_tabs.tabText(i) for i in range(d.pages_tabs.count())]
    assert "OCR" in titles
    ocr_page = d.pages_tabs.widget(titles.index("OCR"))
    assert ocr_page.isAncestorOf(d.ocr_language) and ocr_page.isAncestorOf(d.ocr_psm)
    assert not d.pages_tabs.widget(0).isAncestorOf(d.ocr_language)  # (no longer in General)
    assert (d.ocr_dpi.currentData(), d.ocr_psm.currentData(), d.ocr_workers.value()) == (300, 3, 0)
    d.ocr_dpi.setCurrentIndex(d.ocr_dpi.findData(400))
    d.ocr_psm.setCurrentIndex(d.ocr_psm.findData(4))
    d.ocr_doubtful.setValue(45)
    d.ocr_rotate.setChecked(True)
    d.apply()
    assert (config.get("ocr_dpi"), config.get("ocr_psm"), config.get("ocr_doubtful"), config.get("ocr_rotate")) \
        == (400, 4, 45, True)
    assert ocr.setting("ocr_dpi", 300) == 400
    # El panel del modo OCR empieza como dice la configuración
    from py_pdftools.gui.ocr_dialog import OcrOptions

    options = OcrOptions("eng")
    assert options.doubtful.value() == 45
    options.deleteLater()
    # Restablecer la página OCR la devuelve a lo de siempre
    d.reset_page(titles.index("OCR"), ask=False)
    assert (d.ocr_dpi.currentData(), d.ocr_psm.currentData(), d.ocr_doubtful.value()) == (300, 3, 60)
    d.deleteLater()


def test_run_takes_the_settings(monkeypatch, tmp_path):
    """ocr.run reads at the resolution and with the layout of the settings (a value written by hand outside
    what tesseract takes falls back to the usual one)."""
    import pymupdf

    seen = []

    def fake(path, password, number, language, tessdata, rotate, dpi, doubtful, psm):
        seen.append((dpi, psm))
        return ocr.PageResult(number, 0, ())

    class Pool:  # (in this process: the fake can't be sent to another)
        def __init__(self, *a, **k): pass
        def submit(self, fn, *args):
            from concurrent.futures import Future

            f = Future()
            f.set_result(fake(*args))
            return f
        def shutdown(self, *a, **k): pass

    monkeypatch.setattr(ocr, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(ocr, "available", lambda: True)
    # (sin tesseract ni sus idiomas, como en Windows en GitHub: la lectura misma es la falsa de arriba)
    monkeypatch.setattr(ocr, "parse_languages", lambda spec: spec.split("+"))
    monkeypatch.setattr(ocr, "tessdata_for", lambda names, folder, osd=False: folder)
    doc = pymupdf.open()
    doc.new_page()
    doc.save(tmp_path / "s.pdf")
    config.set_many({"ocr_dpi": 600, "ocr_psm": 11})
    ocr.run(tmp_path / "s.pdf", "", [0], "eng")
    config.set_many({"ocr_dpi": 5, "ocr_psm": 99})
    ocr.run(tmp_path / "s.pdf", "", [0], "eng")
    assert seen == [(600, 11), (300, 3)]


def test_system_check_only_in_help(window):
    from PySide6.QtWidgets import QDialogButtonBox

    from py_pdftools.gui.prefs import SettingsDialog

    d = SettingsDialog(window.prefs, window)
    texts = [b.text() for b in d.findChild(QDialogButtonBox).buttons()]
    assert "System check…" not in texts
    assert window.a_check.text() == "System check…"
    d.deleteLater()
