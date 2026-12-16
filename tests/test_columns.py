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


def test_single_page_view(window):
    """Ver > Disposición de página > Vista de una página (Ctrl+Shift+1): una página por fila, y siempre una vista
    tildada en el menú."""
    c = window.canvas
    a = window.a_single
    assert a.shortcut().toString() == "Ctrl+Shift+1" and a.isChecked() and not c.spread
    window.spread_actions[4].trigger()
    assert c.spread and not a.isChecked()
    a.trigger()
    assert not c.spread and a.isChecked()
    assert not any(x.isChecked() for x in window.spread_actions.values())
    assert c.rows()[:2] == [[0], [1]]
    # Destildada a mano sin otra vista: sigue tildada
    a.trigger()
    assert a.isChecked() and not c.spread
    # La vista de dos páginas destildada otra vez: vuelve a ella
    window.a_spread.trigger()
    assert c.spread and c.across == 2 and not a.isChecked()
    window.a_spread.trigger()
    assert not c.spread and a.isChecked()
    # Y en el menú, justo antes de la vista de dos páginas
    menus = [m for m in a.associatedObjects() if hasattr(m, "actions") and window.a_spread in m.actions()]
    assert menus
    acts = menus[0].actions()
    assert acts.index(window.a_spread) == acts.index(a) + 1


def test_page_by_page(window):
    """Ver > Disposición de página > Página a página: el contrario de Desplazamiento continuo, con nombre; una de
    las dos siempre tildada, la quite quien la quite."""
    c = window.canvas
    a, cont = window.a_page_by_page, window.a_continuous
    assert c.continuous and cont.isChecked() and not a.isChecked()
    a.trigger()
    assert not c.continuous and a.isChecked() and not cont.isChecked()
    # Destildada a mano, sola: sigue tildada
    a.trigger()
    assert a.isChecked() and not c.continuous
    cont.trigger()
    assert c.continuous and not a.isChecked()
    # Como lo hacían el código y las pruebas: Desplazamiento continuo destildado directamente
    cont.setChecked(False)
    assert not c.continuous and a.isChecked()
    cont.setChecked(True)
    assert c.continuous and not a.isChecked()
    # La disposición propia de un documento, al abrirlo
    window.set_view_state({"continuous": False})
    assert not c.continuous and a.isChecked() and not cont.isChecked()
    # En el menú, justo después de Desplazamiento continuo
    menus = [m for m in a.associatedObjects() if hasattr(m, "actions") and cont in m.actions()]
    assert menus
    acts = menus[0].actions()
    assert acts.index(a) == acts.index(cont) + 1


def test_right_to_left_only_side_by_side(window):
    """De derecha a izquierda no cambia nada con una página por fila: gris, como Mostrar la portada aparte, y
    su marca se conserva."""
    rtl = window.a_rtl
    assert not window.canvas.spread and not rtl.isEnabled()
    window.a_spread.trigger()
    assert rtl.isEnabled()
    rtl.setChecked(True)
    window.a_single.trigger()
    assert not rtl.isEnabled() and rtl.isChecked()
    window.spread_actions[3].trigger()
    assert rtl.isEnabled() and window.canvas.rtl
    rtl.setChecked(False)


def test_layout_button(window):
    """La disposición en uso, en un botón de la barra de estado que abre las entradas que la cambian."""
    b = window.layout_button
    assert b.parent() is not None and b in window.statusBar().findChildren(type(b))
    assert b.text() == "One page a row"
    window.spread_actions[4].trigger()
    assert b.text() == "4 pages side by side"
    window.a_cover.setChecked(True)
    window.a_rtl.setChecked(True)
    window.a_page_by_page.trigger()
    assert b.text() == "4 pages side by side · cover apart · right to left · page by page"
    window.a_rtl.setChecked(False)
    window.a_cover.setChecked(False)
    window.a_continuous.trigger()
    window.a_single.trigger()
    assert b.text() == "One page a row"
    # Las mismas acciones que Ver > Disposición de página
    acts = b.menu().actions()
    for act in (window.a_continuous, window.a_page_by_page, window.a_single, window.a_spread, window.a_cover,
                window.a_rtl):
        assert act in acts
    # Una disposición puesta sin el menú (la de un documento) también se ve
    window.set_view_state({"continuous": False, "spread": True, "across": 2})
    assert b.text() == "2 pages side by side · page by page"
