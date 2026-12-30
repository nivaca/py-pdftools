"""Los botones laterales del ratón (Atrás y Adelante, los de los navegadores) recorren el historial de saltos de la
ventana, como en Sioyek y SumatraPDF: sobre las páginas, los paneles o las miniaturas.

Un filtro en cada ventana de primer nivel del programa (la de documentos, la de pestañas, un panel suelto) los
recoge en su QWindow, antes de que Qt los reparta entre los widgets, y los da a la ventana de documentos que hay
bajo el ratón. Antes era un filtro de toda la aplicación: veía cada evento de cada objeto (unos 10.000 mientras
se construye una ventana, cada pintado, cada temporizador), y cada uno pasaba por Python. El mismo filtro anota
cuándo se usó por última vez el ratón o el teclado (véase idle_for): la ventana de reserva se hace cuando no se
está trabajando (gui/__init__.py)."""

from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication

MARK = "py_pdftools_watched"  # (a property of the QWindows that have the filter already)
# (lo que cuenta como trabajar: el movimiento del ratón solo con un botón pulsado, al arrastrar)
_INPUT = frozenset((QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick,
                    QEvent.Type.Wheel, QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.TouchBegin,
                    QEvent.Type.TouchUpdate, QEvent.Type.TabletPress, QEvent.Type.TabletMove))
_SIDE = (Qt.MouseButton.BackButton, Qt.MouseButton.ForwardButton)
_last_input = 0.0  # (time.monotonic of the last input in a window of the program; 0: none yet)
_installed = False


class WindowInput(QObject):
    """The filter of one QWindow, whose widget is TOP."""

    def __init__(self, top, handle):
        super().__init__(handle)  # (gone with the QWindow)
        self.top = top

    def eventFilter(self, obj, event):
        global _last_input
        kind = event.type()
        if kind == QEvent.Type.MouseMove:
            if event.buttons() != Qt.MouseButton.NoButton:  # (a drag, not the mouse passing by)
                _last_input = time.monotonic()
            return False
        if kind not in _INPUT:
            return False
        _last_input = time.monotonic()
        if kind != QEvent.Type.MouseButtonPress or event.button() not in _SIDE:
            return False
        # El widget bajo el ratón, y la ventana de documentos que lo contiene (en una de pestañas, la de la pestaña)
        try:
            under = self.top.childAt(event.position().toPoint()) or self.top
        except RuntimeError:  # (its widget is gone)
            return False
        win = window_of(under)
        if win is None:
            return False
        # (el mismo paso que Alt+Izquierda o Alt+Derecha)
        (win.a_back if event.button() == Qt.MouseButton.BackButton else win.a_forward).trigger()
        return True


def window_of(obj):
    """The window of documents (MainWindow) that holds OBJ, or None (a dialog, another program's widget)."""
    from .window import MainWindow

    widget = obj if hasattr(obj, "parentWidget") else None
    while widget is not None:
        if isinstance(widget, MainWindow):
            return widget
        widget = widget.parentWidget()
    return None


def watch(widget) -> bool:
    """Put the filter on the QWindow of WIDGET's top-level window, if it holds windows of documents and hasn't one
    yet (once it is shown: before, it has no QWindow). Whether it has it now."""
    if widget is None:
        return False
    try:
        top = widget.window()
        handle = top.windowHandle()
    except RuntimeError:  # (deleted)
        return False
    if handle is None:
        return False
    if handle.property(MARK):
        return True
    from .tabs import TabHost

    # (solo las del programa: un diálogo no tiene historial que recorrer)
    if not isinstance(top, TabHost) and window_of(top) is None:
        return False
    handle.installEventFilter(WindowInput(top, handle))
    handle.setProperty(MARK, True)
    return True


def _focus_changed(_old, new):
    # Un panel que se suelta es una ventana propia: recibe el filtro cuando toma el foco
    if new is not None:
        watch(new)


def install(window=None) -> None:
    """The filter for WINDOW's top-level window (see watch), and, once for the program, for those that get the
    focus later (a panel let loose)."""
    global _installed
    app = QApplication.instance()
    if app is None:
        return
    if not _installed:
        _installed = True
        app.focusChanged.connect(_focus_changed)
    watch(window)


def idle_for() -> float:
    """Seconds since the mouse or the keyboard was last used in a window of the program (a large number if never)."""
    return time.monotonic() - _last_input if _last_input else 1e9
