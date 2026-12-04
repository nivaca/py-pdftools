"""Una barra pequeña junto al texto seleccionado, como la de Xournal++: Resaltar, Subrayar, Tachar, Subrayado
ondulado, Nota, Reemplazar, Insertar y Copiar a un clic, sin abrir el menú. Aparece al soltar el ratón (no mientras se arrastra), bajo la última línea elegida, y
se va cuando la selección se quita, cuando las páginas se desplazan o si se apaga en Configuración > General.
Con un documento que no se puede cambiar, solo queda Copiar."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QToolButton

from ..core import config
from ..core.interface import tr

WAIT_MS = 250  # (after the last change of the selection, with no button held, the bar shows)
MARKS = ("highlight", "underline", "strikeout", "squiggly")  # (the marks the bar offers, in this order)
# (y lo que se hace con el texto en una sola página: el nombre del botón, la herramienta de su icono, el método)
ONE_PAGE = (("note", "note", "note_on_selected_text"), ("replace", "replace", "replace_selected_text"),
            ("insert", "caret", "insert_after_selected_text"))


def enabled() -> bool:
    """Whether the bar shows (Settings > General)."""
    return bool(config.get("selection_bar"))


class SelectionBar(QFrame):
    """The bar, over the view of the pages of WINDOW."""

    def __init__(self, window):
        super().__init__(window.canvas.viewport())
        self.window = window
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setAutoFillBackground(True)
        self.setObjectName("selectionbar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(1)
        self.buttons: dict[str, QToolButton] = {}
        for kind in MARKS:
            b = self._button(window.tool_actions[kind].icon(), window.tool_actions[kind].text().split("\t")[0])
            b.setProperty("mark", kind)
            b.clicked.connect(self._mark)
            self.buttons[kind] = b
        tips = {"note": tr("Highlight it with a note"), "replace": tr("Replace it"),
                "insert": tr("Insert text after it")}
        for name, tool, method in ONE_PAGE:
            b = self._button(window.tool_actions[tool].icon(), tips[name])
            b.setProperty("method", method)
            b.clicked.connect(self._one_page)  # (a method, not a lambda: see the crash at exit of Qt)
            self.buttons[name] = b
        copy = self._button(window.a_copy.icon(), tr("Copy"))
        copy.clicked.connect(self._copy)
        self.buttons["copy"] = copy
        for b in self.buttons.values():
            lay.addWidget(b)
        # Los colores de la paleta (como los botones de resaltado de calibre): un clic resalta con ese color;
        # 1 a 9 hacen lo mismo con el teclado
        from .colors import color_name, swatch

        lay.addSpacing(4)
        self.swatches: list[QToolButton] = []
        for n, (color, _meaning) in enumerate(window.prefs.palette, 1):
            # (su nombre y su sentido, como en los menús de color: «Amarillo — Importante»)
            b = self._button(swatch(color), tr("Highlight in this colour: {name} ({key})", name=color_name(color),
                                                key=n))
            b.setProperty("number", n)
            b.clicked.connect(self._palette)
            lay.addWidget(b)
            self.swatches.append(b)
        self.hide()
        self.timer = QTimer(self, singleShot=True, interval=WAIT_MS)
        self.timer.timeout.connect(self.place)

    def _button(self, icon, tip: str) -> QToolButton:
        b = QToolButton(self)
        b.setIcon(icon)
        b.setToolTip(tip)
        b.setAccessibleName(tip)
        b.setAutoRaise(True)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # (el teclado sigue en las páginas)
        return b

    def _mark(self, *_):
        kind = self.sender().property("mark")
        self.hide()
        self.window.mark_selected_text(kind)

    def _one_page(self, *_):
        method = self.sender().property("method")
        self.hide()
        getattr(self.window, method)()

    def _palette(self, *_):
        n = self.sender().property("number")
        self.hide()
        self.window.mark_with_palette(n)

    def _copy(self, *_):
        self.window.copy_selected_text()

    def changed(self):
        """The selection changed: the bar waits for the mouse to be let go, or goes."""
        canvas = self.window.canvas
        if not canvas.text_sel or not enabled():
            self.timer.stop()
            self.hide()
            return
        self.hide()
        self.timer.start()

    def place(self):
        """Shown under the last line selected, inside the view (above it, if there is no room below)."""
        canvas = self.window.canvas
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            self.timer.start()  # (todavía se arrastra: se espera)
            return
        rects = canvas.selection_rects()
        if not rects or not enabled():
            self.hide()
            return
        page = max(rects)
        item = canvas.pages.get(page)
        if item is None:
            self.hide()
            return
        x0, y0, x1, y1 = rects[page][-1]
        editable = bool(canvas.editable)
        for kind in MARKS:
            self.buttons[kind].setVisible(editable)
        # (los de una sola página, solo si el texto está en una)
        for name, _tool, _method in ONE_PAGE:
            self.buttons[name].setVisible(editable and len(rects) == 1)
        self.adjustSize()
        view = canvas.viewport().rect()
        below = canvas.mapFromScene(item.mapToScene(QPointF(x1, y1)))
        above = canvas.mapFromScene(item.mapToScene(QPointF(x1, y0)))
        x = min(max(below.x() - self.width(), 2), view.width() - self.width() - 2)
        y = below.y() + 6
        if y + self.height() > view.height() - 2:
            y = above.y() - self.height() - 6
        self.move(QPoint(int(x), int(max(2, y))))
        self.show()
        self.raise_()

    def scrolled(self, *_):
        # (al desplazarse, la barra quedaría lejos del texto: se va, y vuelve con la próxima selección)
        self.timer.stop()
        self.hide()
