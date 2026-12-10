"""Lo elegido, arrastrado fuera de la ventana (Evince): el texto seleccionado, y la imagen de una zona enmarcada con
Imagen de una zona, cuyo marco se queda en la página tras su menú."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QDrag, QMouseEvent
from PySide6.QtWidgets import QApplication


@pytest.fixture
def window(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "cache"))
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "Drag me out of here, please.", fontsize=14)
    doc.save(tmp_path / "d.pdf")
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 800)
    w.show()
    assert w.open_path(tmp_path / "d.pdf")
    QApplication.processEvents()
    yield w
    w.drop_work()
    w.close()


def mouse(canvas, kind, page_point, button=Qt.MouseButton.LeftButton):
    pos = QPointF(canvas.mapFromScene(canvas.pages[0].mapToScene(page_point)))
    buttons = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else button
    event = QMouseEvent(kind, pos, pos, button, buttons, Qt.KeyboardModifier.NoModifier)
    {QEvent.Type.MouseButtonPress: canvas.mousePressEvent, QEvent.Type.MouseMove: canvas.mouseMoveEvent,
     QEvent.Type.MouseButtonRelease: canvas.mouseReleaseEvent}[kind](event)


def test_the_text_selected_is_dragged_out(window, monkeypatch):
    from py_pdftools.gui.textselect import TEXT_SELECT

    canvas = window.canvas
    canvas.set_mode(TEXT_SELECT)
    canvas.select_all_text(0)
    assert "Drag me out" in canvas.selected_text()
    out = []
    monkeypatch.setattr(canvas, "drag_text_out", lambda: out.append(canvas.selected_text()))
    r = canvas.selection_rects()[0][0]
    inside = QPointF((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
    mouse(canvas, QEvent.Type.MouseButtonPress, inside)
    mouse(canvas, QEvent.Type.MouseMove, inside + QPointF(30, 30))
    assert out and "Drag me out" in out[0] and canvas.text_sel  # (dragged: still selected)
    mouse(canvas, QEvent.Type.MouseButtonRelease, inside + QPointF(30, 30))
    mouse(canvas, QEvent.Type.MouseButtonPress, inside)
    mouse(canvas, QEvent.Type.MouseButtonRelease, inside)
    assert not canvas.text_sel and len(out) == 1  # (a click on it, without dragging: unselected)


def test_the_picture_of_an_area_is_dragged_out(window, monkeypatch, tmp_path):
    canvas = window.canvas
    canvas.set_mode("snapshot")
    menus, dragged = [], []
    monkeypatch.setattr(window, "area_menu", lambda page, rect, where: menus.append(rect))
    canvas.area_framed.disconnect()
    canvas.area_framed.connect(lambda page, rect, where: window.area_menu(page, rect, where))
    monkeypatch.setattr(window, "drag_area_out", lambda page, rect: dragged.append((page, rect)))
    canvas.area_dragged.disconnect()
    canvas.area_dragged.connect(lambda page, rect: window.drag_area_out(page, rect))
    a, b = QPointF(60, 70), QPointF(300, 130)
    mouse(canvas, QEvent.Type.MouseButtonPress, a)
    mouse(canvas, QEvent.Type.MouseMove, b)
    mouse(canvas, QEvent.Type.MouseButtonRelease, b)
    assert len(menus) == 1 and canvas._kept_area is not None  # (its menu, and the frame kept)
    middle = QPointF(150, 100)
    mouse(canvas, QEvent.Type.MouseButtonPress, middle)
    mouse(canvas, QEvent.Type.MouseMove, middle + QPointF(40, 40))
    mouse(canvas, QEvent.Type.MouseButtonRelease, middle + QPointF(40, 40))
    assert dragged and dragged[0][0] == 0 and dragged[0][1] == pytest.approx(menus[0], abs=0.5)
    mouse(canvas, QEvent.Type.MouseButtonPress, middle)
    mouse(canvas, QEvent.Type.MouseButtonRelease, middle)
    assert len(menus) == 2  # (a click inside: its menu again)
    mouse(canvas, QEvent.Type.MouseButtonPress, QPointF(400, 500))  # (elsewhere: the frame goes, a new one starts)
    assert canvas._kept_area is None
    mouse(canvas, QEvent.Type.MouseButtonRelease, QPointF(400, 500))
    canvas.set_mode("select")
    assert canvas._kept_area is None


def test_what_the_drag_of_an_area_carries(window, monkeypatch):
    carried = {}

    def run(self, *a):
        data = self.mimeData()
        carried["image"] = data.hasImage()
        carried["files"] = [u.toLocalFile() for u in data.urls()]
        return Qt.DropAction.CopyAction

    monkeypatch.setattr(QDrag, "exec", run)
    assert window.drag_area_out(0, (60, 70, 300, 130))
    from pathlib import Path

    assert carried["image"] and len(carried["files"]) == 1 and Path(carried["files"][0]).suffix == ".png"
    assert Path(carried["files"][0]).is_file() and Path(carried["files"][0]).name == "d-1.png"


@pytest.mark.skipif(not hasattr(__import__("os"), "getuid"), reason="owners of Unix")
def test_the_picture_dragged_goes_in_a_private_folder(window, tmp_path, monkeypatch):
    """The PNG of an area dragged out is written in a folder only of the user's (0700); one that others can
    write in is not used."""
    import os
    import stat
    import tempfile
    from pathlib import Path

    carried = []
    monkeypatch.setattr(QDrag, "exec", lambda self, *a: (carried.append(self.mimeData().urls()[0].toLocalFile()),
                                                         Qt.DropAction.CopyAction)[1])
    assert window.drag_area_out(0, (60, 70, 300, 130))
    folder = Path(carried[-1]).parent
    assert folder == tmp_path / "cache" / "py-pdftools" / "dragged"
    assert stat.S_IMODE(os.lstat(folder).st_mode) == 0o700 and os.lstat(folder).st_uid == os.getuid()
    # (abierta a todos, como si otro la hubiera hecho: ni esa ni la de la carpeta temporal compartida)
    folder.chmod(0o777)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()
    (tmp_path / "tmp" / f"py-pdftools-{os.getuid()}").mkdir(mode=0o777)
    os.chmod(tmp_path / "tmp" / f"py-pdftools-{os.getuid()}", 0o777)
    assert window.drag_area_out(0, (60, 70, 300, 130))
    other = Path(carried[-1]).parent
    assert other != folder and other.parent == tmp_path / "tmp" and stat.S_IMODE(os.lstat(other).st_mode) == 0o700
