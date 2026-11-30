"""Los botones laterales del ratón (Atrás y Adelante, los de los navegadores) recorren el historial de saltos de la
ventana, como en Sioyek y SumatraPDF: sobre las páginas, los paneles o las miniaturas. Un solo filtro de eventos de
la aplicación los recoge y los da a la ventana de documentos que contiene el widget pulsado."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication

_FILTER = None


class SideButtons(QObject):
    def eventFilter(self, obj, event):
        if event.type() != QEvent.Type.MouseButtonPress:
            return False
        button = event.button()
        if button not in (Qt.MouseButton.BackButton, Qt.MouseButton.ForwardButton):
            return False
        win = window_of(obj)
        if win is None:
            return False
        # (el mismo paso que Alt+Izquierda o Alt+Derecha)
        (win.a_back if button == Qt.MouseButton.BackButton else win.a_forward).trigger()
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


def install() -> None:
    """The filter, once for the whole application."""
    global _FILTER
    app = QApplication.instance()
    if app is None or _FILTER is not None:
        return
    _FILTER = SideButtons(app)
    app.installEventFilter(_FILTER)
