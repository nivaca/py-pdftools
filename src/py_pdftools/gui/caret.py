"""La navegación con un cursor de texto (Ver > Ir a > Navegación con cursor, Mayús+F7), como la de Evince y el modo
visual de Zathura: un cursor que parpadea delante de una palabra del texto de las páginas y que se mueve con el
teclado; con Mayús (o tras pulsar v), lo recorrido queda seleccionado, y Ctrl+C (o y) lo copia.

Las teclas: ← → una palabra; ↑ ↓ una línea (a la palabra más cercana); Inicio y Fin, el principio y el final de
la línea; Ctrl+↑ Ctrl+↓, el párrafo anterior o el siguiente; Ctrl+RePág Ctrl+AvPág, la página; Ctrl+Inicio
Ctrl+Fin, el principio y el final del documento. Las páginas sin texto se saltan. Un clic con Seleccionar texto
pone el cursor en la palabra. Las palabras son las de page_words (la selección es de palabras enteras)."""

from __future__ import annotations

from PySide6.QtCore import QLineF, Qt, QTimer
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QApplication, QGraphicsLineItem

BLINK = 530  # milliseconds


class CaretMixin:
    """(Mixed into PageCanvas: it uses its doc, pages, page_words, go_to and the text selection.)"""

    def _init_caret(self):
        self.caret: tuple[int, int] | None = None  # (page, word)
        self.caret_anchor: tuple[int, int] | None = None  # (where the selection began; with v, kept)
        self.caret_visual = False  # (v: the moves select, without Shift)
        self._caret_item = None
        self._caret_timer = QTimer(self, interval=BLINK)
        self._caret_timer.timeout.connect(self._blink)

    # ----------------------------------------------------------------- on and off

    def set_caret(self, on: bool) -> bool:
        """The caret shown (on the first word in view) or taken away. Whether there is text to put it on."""
        self.caret_visual, self.caret_anchor = False, None
        if not on or self.doc is None:
            self.caret = None
            self._draw_caret()
            return False
        start = self._first_line_in_view()
        if start is None:
            self.caret = None
            self._draw_caret()
            return False
        n, line = start
        self.caret = (n, self._lines(n)[line][0])
        self._draw_caret()
        return True

    def _lines(self, n: int) -> list[list[int]]:
        """The lines of page N, each the indices of its words, in reading order."""
        lines, key = [], None
        for i, (_r, block, line) in enumerate(self.page_words(n)):
            if (block, line) != key:
                lines.append([])
                key = (block, line)
            lines[-1].append(i)
        return lines

    def _line_of(self, n: int, i: int) -> int:
        return next((k for k, line in enumerate(self._lines(n)) if i in line), 0)

    def _page_with_text(self, n: int, step: int) -> int | None:
        count = self.doc.page_count if self.doc is not None else 0
        m = n + step
        while 0 <= m < count:
            if self.page_words(m):
                return m
            m += step
        return None

    # ----------------------------------------------------------------- the moves

    def _word(self, step: int) -> tuple[int, int] | None:
        n, i = self.caret
        if 0 <= i + step < len(self.page_words(n)):
            return n, i + step
        m = self._page_with_text(n, step)
        if m is None:
            return None
        return (m, 0) if step > 0 else (m, len(self.page_words(m)) - 1)

    def _line(self, step: int) -> tuple[int, int] | None:
        """To the line above or below, the word nearest the caret's left edge."""
        n, i = self.caret
        x = self.page_words(n)[i][0][0]
        lines = self._lines(n)
        k = self._line_of(n, i) + step
        if not 0 <= k < len(lines):
            m = self._page_with_text(n, step)
            if m is None:
                return None
            n, lines = m, self._lines(m)
            k = 0 if step > 0 else len(lines) - 1
        words = self.page_words(n)
        best = min(lines[k], key=lambda j: abs(words[j][0][0] - x))
        return n, best

    def _line_end(self, end: bool) -> tuple[int, int]:
        n, i = self.caret
        line = self._lines(n)[self._line_of(n, i)]
        return n, line[-1] if end else line[0]

    def _paragraph(self, step: int) -> tuple[int, int] | None:
        """The first word of the paragraph (the block of text) before or after the caret's."""
        n, i = self.caret
        words = self.page_words(n)
        block = words[i][1]
        j = i
        if step > 0:
            while j < len(words) and words[j][1] == block:
                j += 1
            if j < len(words):
                return n, j
            m = self._page_with_text(n, 1)
            return (m, 0) if m is not None else None
        while j > 0 and words[j - 1][1] == block:
            j -= 1
        if j < i:
            return n, j  # (first back to the start of this paragraph)
        if j > 0:
            prev = words[j - 1][1]
            while j > 0 and words[j - 1][1] == prev:
                j -= 1
            return n, j
        m = self._page_with_text(n, -1)
        if m is None:
            return None
        words = self.page_words(m)
        k = len(words) - 1
        while k > 0 and words[k - 1][1] == words[-1][1]:
            k -= 1
        return m, k

    def _page(self, step: int) -> tuple[int, int] | None:
        m = self._page_with_text(self.caret[0], step)
        return (m, 0) if m is not None else None

    def _ends(self, end: bool) -> tuple[int, int] | None:
        count = self.doc.page_count
        m = self._page_with_text(count if end else -1, -1 if end else 1)
        if m is None:
            return None
        return (m, len(self.page_words(m)) - 1) if end else (m, 0)

    def caret_to(self, place: tuple[int, int] | None, extend: bool = False):
        """The caret to PLACE; EXTEND (Shift, or v): the text from where the selection began selected."""
        if place is None or self.caret is None:
            return
        if extend or self.caret_visual:
            self.caret_anchor = self.caret_anchor or self.caret
            self.caret = place
            self.set_text_selection({"anchor": self.caret_anchor, "head": place})
        else:
            self.caret, self.caret_anchor = place, None
            self.clear_text_selection()
        self._draw_caret(follow=True)

    def caret_key(self, event) -> bool:
        """A key while the caret is shown: a move, v (select from here), y (copy). Whether it was taken."""
        if self.caret is None or self.doc is None:
            return False
        n, i = self.caret
        if not (0 <= n < self.doc.page_count and 0 <= i < len(self.page_words(n))):
            # (el documento cambió: el cursor vuelve a la primera palabra a la vista)
            if not self.set_caret(True):
                return False
        key, mods = event.key(), event.modifiers()
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        moves = {
            (Qt.Key.Key_Right, False): lambda: self._word(1), (Qt.Key.Key_Left, False): lambda: self._word(-1),
            (Qt.Key.Key_Down, False): lambda: self._line(1), (Qt.Key.Key_Up, False): lambda: self._line(-1),
            (Qt.Key.Key_Home, False): lambda: self._line_end(False), (Qt.Key.Key_End, False): lambda: self._line_end(True),
            (Qt.Key.Key_Down, True): lambda: self._paragraph(1), (Qt.Key.Key_Up, True): lambda: self._paragraph(-1),
            (Qt.Key.Key_Right, True): lambda: self._word(1), (Qt.Key.Key_Left, True): lambda: self._word(-1),
            (Qt.Key.Key_PageDown, True): lambda: self._page(1), (Qt.Key.Key_PageUp, True): lambda: self._page(-1),
            (Qt.Key.Key_Home, True): lambda: self._ends(False), (Qt.Key.Key_End, True): lambda: self._ends(True),
        }
        # (las teclas de vim del modo visual de Zathura: h j k l, w b, 0 $)
        vim = {Qt.Key.Key_L: lambda: self._word(1), Qt.Key.Key_W: lambda: self._word(1),
               Qt.Key.Key_H: lambda: self._word(-1), Qt.Key.Key_B: lambda: self._word(-1),
               Qt.Key.Key_J: lambda: self._line(1), Qt.Key.Key_K: lambda: self._line(-1),
               Qt.Key.Key_0: lambda: self._line_end(False), Qt.Key.Key_Dollar: lambda: self._line_end(True)}
        found = moves.get((key, ctrl))
        if found is None and not ctrl and mods in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier):
            found = vim.get(key)
            if key == Qt.Key.Key_Dollar:
                shift = False
        if found is not None:
            self.caret_to(found(), extend=shift)
            return True
        if key == Qt.Key.Key_V and not ctrl:
            # v: empieza (o deja) una selección en la palabra del cursor
            self.caret_visual = not self.caret_visual
            if self.caret_visual:
                self.caret_anchor = self.caret
                self.set_text_selection({"anchor": self.caret, "head": self.caret})
            return True
        if key == Qt.Key.Key_Y and not ctrl and self.text_sel:
            QApplication.clipboard().setText(self.selected_text())
            self.caret_visual, self.caret_anchor = False, None
            self.clear_text_selection()
            return True
        if key == Qt.Key.Key_Escape and (self.caret_visual or self.text_sel):
            self.caret_visual, self.caret_anchor = False, None
            self.clear_text_selection()
            return True
        return False

    # ----------------------------------------------------------------- the drawing

    def _draw_caret(self, follow: bool = False):
        if self._caret_item is not None:
            try:
                if self._caret_item.scene() is not None:
                    self._caret_item.scene().removeItem(self._caret_item)
            except RuntimeError:  # (la página se volvió a poner: la línea se fue con ella)
                pass
        self._caret_item = None
        if self.caret is None:
            self._caret_timer.stop()
            return
        n, i = self.caret
        words = self.page_words(n)
        if not 0 <= i < len(words):
            return
        (x0, y0, x1, y1), *_ = words[i]
        if follow:
            self.go_to(n, (x0, y0, x1, y1))
        page = self.pages.get(n)
        if page is None:
            return
        item = QGraphicsLineItem(QLineF(x0 - 0.8, y0, x0 - 0.8, y1), page)
        pen = QPen(QColor(220, 40, 40), 2)
        pen.setCosmetic(True)
        item.setPen(pen)
        item.setZValue(7)
        self._caret_item = item
        self._caret_timer.start()

    def _blink(self):
        try:
            if self._caret_item is not None:
                self._caret_item.setVisible(not self._caret_item.isVisible())
        except RuntimeError:
            self._caret_item = None
            self._draw_caret()

    def caret_click(self, n: int, i: int | None):
        """A click with Select text: the caret to that word."""
        if self.caret is not None and i is not None:
            self.caret, self.caret_anchor, self.caret_visual = (n, i), None, False
            self._draw_caret()
