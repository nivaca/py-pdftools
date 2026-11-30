"""Un aviso sobre una lista vacía (como las páginas de estado de GNOME Papers): en gris, centrado en la vista, dice
qué va allí y cómo llenarla, y desaparece en cuanto la lista tiene algo. Lo usan los paneles Marcadores y
Anotaciones, que antes se veían en blanco."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QAbstractItemView, QLabel


class EmptyHint(QObject):
    """TEXT over VIEW's viewport while EMPTY() is true (check() is called when the list may have changed)."""

    def __init__(self, view: QAbstractItemView, text: str, empty):
        super().__init__(view)
        self.view, self.empty = view, empty
        self.label = QLabel(text, view.viewport())
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setStyleSheet("color: palette(placeholder-text); padding: 12px;")
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)  # (los clics llegan a la lista)
        view.viewport().installEventFilter(self)
        self.check()

    def check(self):
        """Shown or hidden, as the list is empty or not."""
        try:
            show = bool(self.empty())
        except RuntimeError:  # (la ventana se está cerrando)
            return
        if show:
            self._place()
        self.label.setVisible(show)

    def _place(self):
        # (todo el ancho de la vista, a media altura)
        port = self.view.viewport()
        self.label.setFixedWidth(max(80, port.width() - 8))
        self.label.adjustSize()
        self.label.move(4, max(0, (port.height() - self.label.height()) // 3))

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize and self.label.isVisible():
            self._place()
        return False
