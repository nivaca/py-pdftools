"""Más páginas lado a lado (Ver > Disposición de página: tres, cuatro, seis), como las columnas de Okular."""

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    for _ in range(10):
        doc.new_page()
    doc.save(tmp_path / "a.pdf")
    w = MainWindow()
    assert w.open_path(tmp_path / "a.pdf")
    yield w
    w.close()
    w.deleteLater()


def test_rows(window):
    c = window.canvas
    window.spread_actions[4].trigger()
    assert c.spread and c.across == 4 and window.spread_actions[4].isChecked()
    assert not window.a_spread.isChecked()
    assert c.rows() == [[0, 1, 2, 3], [4, 5, 6, 7], [8, 9]]
    assert [c.row_of(n) for n in (0, 5, 9)] == [[0, 1, 2, 3], [4, 5, 6, 7], [8, 9]]
    assert c._row_count() == 3 and c.neighbour(5, 1) == 8
    # Las páginas de una fila, de izquierda a derecha, sin tocarse; la fila centrada
    xs = [c.pages[n].sceneBoundingRect().left() for n in (0, 1, 2, 3)]
    assert xs == sorted(xs) and abs(c.pages[0].sceneBoundingRect().left() + c.pages[3].sceneBoundingRect().right()) < 1
    window.a_cover.setChecked(True)
    assert c.rows()[:2] == [[0], [1, 2, 3, 4]] and c._row_count() == 4 and c.row_of(9) == [9]
    window.spread_actions[3].trigger()
    assert c.across == 3 and c.rows()[:3] == [[0], [1, 2, 3], [4, 5, 6]]
    window.spread_actions[3].trigger()  # (again: one page a row)
    assert not c.spread and c.rows()[:2] == [[0], [1]]
    assert window.settings.value("spread") == "false"


def test_kept_with_the_document_and_presenting(window, monkeypatch):
    c = window.canvas
    window.spread_actions[6].trigger()
    assert window.view_state()["across"] == 6
    window.a_spread.trigger()
    assert c.across == 2 and c.rows()[0] == [0, 1]
    window.set_view_state({"spread": True, "across": 6})
    assert c.across == 6 and window.spread_actions[6].isChecked()
    from py_pdftools.gui import awake

    monkeypatch.setattr(awake, "_screensaver", lambda method, *args: 7)
    show = window.present(0)
    assert not show.pairs  # (an overview is presented page by page)
    show.close()
