"""The mouse's side buttons go Back and Forward in the history of jumps, over the pages or a panel
(gui/sidebuttons.py): a filter on the QWindow of each window of the program, not of the whole application, which
also notes when the mouse or the keyboard was last used."""

from __future__ import annotations

import os
import subprocess
import sys

import pymupdf
import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QApplication

from py_pdftools.gui import sidebuttons


def press(widget, button):
    """BUTTON pressed over WIDGET, as the system gives it: to the QWindow of its window, which Qt then gives
    to the widget under it."""
    top = widget.window()
    pos = QPointF(widget.mapTo(top, QPoint(10, 10)))
    QApplication.sendEvent(top.windowHandle(), QMouseEvent(QEvent.Type.MouseButtonPress, pos, top.mapToGlobal(pos),
                                                           button, button, Qt.KeyboardModifier.NoModifier))
    # (and let go: a press with no release leaves Qt thinking a button is held, for the tests that follow)
    QApplication.sendEvent(top.windowHandle(), QMouseEvent(QEvent.Type.MouseButtonRelease, pos, top.mapToGlobal(pos),
                                                           button, Qt.MouseButton.NoButton,
                                                           Qt.KeyboardModifier.NoModifier))


@pytest.fixture
def window(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "d.pdf"
    doc = pymupdf.open()
    for _ in range(5):
        doc.new_page()
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 700)
    w.show()
    assert w.open_path(path)
    yield w
    w.close()


def steps_of(w, monkeypatch):
    steps = []
    monkeypatch.setattr(w, "history_step", lambda back: steps.append(back))
    w.a_back.triggered.disconnect()
    w.a_back.triggered.connect(lambda: w.history_step(True))
    w.a_forward.triggered.disconnect()
    w.a_forward.triggered.connect(lambda: w.history_step(False))
    w.a_back.setEnabled(True)  # (a history to go through: without one they are off, and do nothing)
    w.a_forward.setEnabled(True)
    return steps


def test_side_buttons(window, monkeypatch):
    w = window
    steps = steps_of(w, monkeypatch)
    assert w.windowHandle().property(sidebuttons.MARK)  # (shown: its QWindow has the filter)
    press(w.canvas.viewport(), Qt.MouseButton.BackButton)
    press(w.pages.viewport(), Qt.MouseButton.ForwardButton)  # (over the thumbnails too)
    press(w.canvas.viewport(), Qt.MouseButton.MiddleButton)  # (another button: not a step)
    assert steps == [True, False]


def test_in_a_window_of_tabs(window, monkeypatch):
    """In a window of tabs, the step is that of the tab under the mouse."""
    from py_pdftools.gui.tabs import TabHost

    w = window
    host = TabHost()
    try:
        host.add(w)
        host.show_window(w)
        QApplication.processEvents()
        steps = steps_of(w, monkeypatch)
        assert host.windowHandle().property(sidebuttons.MARK)
        press(w.canvas.viewport(), Qt.MouseButton.BackButton)
        assert steps == [True]
    finally:
        for tab in host.windows():
            tab.annotations = tab.saved = []
        host.close()


def test_not_a_filter_of_the_application(window):
    """The filter is not the application's (it saw every event of every object): a window that is none of the
    program's documents (a dialog of no window) has none."""
    from PySide6.QtWidgets import QDialog

    dialog = QDialog()
    dialog.show()
    QApplication.processEvents()
    assert not sidebuttons.watch(dialog) and not dialog.windowHandle().property(sidebuttons.MARK)
    dialog.close()


def test_when_the_mouse_was_last_used(window, monkeypatch):
    """Input in a window counts as work (the window kept ready waits for it to stop); the mouse passing by does
    not."""
    from py_pdftools import gui

    w = window
    monkeypatch.setattr(sidebuttons, "_last_input", 0.0)
    assert sidebuttons.idle_for() > 1000
    handle, pos = w.windowHandle(), QPointF(50, 50)
    QApplication.sendEvent(handle, QMouseEvent(QEvent.Type.MouseMove, pos, w.mapToGlobal(pos), Qt.MouseButton.NoButton,
                                               Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    assert sidebuttons.idle_for() > 1000
    QApplication.sendEvent(handle, QWheelEvent(pos, w.mapToGlobal(pos), QPoint(), QPoint(0, -120),
                                               Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                               Qt.ScrollPhase.NoScrollPhase, False))
    assert sidebuttons.idle_for() < 1
    # (la ventana de reserva espera: se vuelve a mirar un momento después)
    made, later = [], []
    monkeypatch.setattr(gui, "prepare_spare", lambda: made.append(1))
    monkeypatch.setattr("PySide6.QtCore.QTimer.singleShot", lambda ms, f: later.append(ms))
    gui._spare_when_idle()
    assert made == [] and later == [gui.SPARE_RETRY_MS]
    monkeypatch.setattr(sidebuttons, "_last_input", 0.0)
    gui._spare_when_idle()
    assert made == [1]


def test_the_application_tells_the_pen():
    """The program's application (gui/application.py) tells the pen's coming near itself, with no filter of
    events."""
    code = """
import sys
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication
from py_pdftools.gui.application import Application
from py_pdftools.gui import touch
app = Application(sys.argv[:1])
said = []
class Fake:
    def set_pen_near(self, near):
        said.append(near)
fake = Fake()
touch._Proximity.watch(fake)
assert touch._Proximity._one.touches  # (watched)
QApplication.sendEvent(app, QEvent(QEvent.Type.TabletEnterProximity))
QApplication.sendEvent(app, QEvent(QEvent.Type.TabletLeaveProximity))
print(said)
"""
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                          env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert done.stdout.strip() == "[True, False]", done.stderr
