"""The tool Select text of the pages (mixed into PageCanvas): dragging over text selects it in reading
order, also across pages, from the letter where it starts to the one where it ends (a part of a word, too);
Alt+drag selects a column (the words inside a rectangle); a double click selects a word, a triple click its
line; Shift+click takes the selection to where it is clicked. The
selection stays (shaded) until another click, Escape or another tool; the window copies it (Ctrl+C) and
offers, on a right click, to copy, mark, redact or find it."""

from __future__ import annotations

import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPen
from PySide6.QtWidgets import QApplication, QGraphicsRectItem

from ..annotate.annots import Rect, nearest_word
from ..core.pdfdoc import letters_rect, nearest_edge, word_key

TEXT_SELECT = "selecttext"  # (the name of the tool)
SHADE = QColor(42, 127, 255, 70)  # (the colour over the text selected)
TRANSPARENT = True  # (else the text selected is outlined: see performance.py)


class TextSelectMixin:
    """(Mixed into PageCanvas: it uses its doc, pages, page_words, locate and signals.)"""

    def _init_text_select(self):
        # {'anchor': (page, word), 'head': (page, word)}, in reading order, and maybe 'anchor_at' and 'head_at': the
        # edge between letters of that word where the selection begins or ends (none: the whole word); or
        # {'column': (page, QRectF)}
        self.text_sel: dict | None = None
        self._letters: dict[int, tuple] = {}  # page -> (its words read, the letters of each: pdfdoc.word_letters)
        self._sel_marks: list = []
        self._word_texts: dict[int, list] = {}  # page -> its words as get_text('words') gives them
        self._last_double = (0.0, None)  # (when, where): to tell a triple click

    # ----------------------------------------------------------------- what is selected

    def word_texts(self, number: int) -> list:
        """The words of page NUMBER: (x0, y0, x1, y1, text, block, line, word), in the order of page_words."""
        if number not in self._word_texts:
            self.page_words(number)  # (one reading gives both: see PageCanvas.take_words)
        return self._word_texts.get(number, [])

    def word_letters(self, number: int, index: int) -> list[Rect] | None:
        """The rectangles of the letters of the word INDEX of page NUMBER, as the page is shown, in order; None if
        they can't be told (see pdfdoc.word_letters: the word is then taken whole)."""
        words = self.word_texts(number)
        if self.doc is None or not 0 <= index < len(words):
            return None
        kept = self._letters.get(number)
        if kept is None or kept[0] is not words:  # (read once for the words read: again if they are read again)
            from ..core.pdfdoc import word_letters

            kept = self._letters[number] = (words, word_letters(self.doc[number]))
        w = words[index]
        found = kept[1].get(word_key(*w[:4]))
        if found is None or found[0] != w[4]:
            return None
        import pymupdf

        turn = self.doc[number].rotation_matrix
        return [tuple((pymupdf.Rect(r) * turn).normalize()) for r in found[1]]

    def baseline(self, number: int, index: int) -> float | None:
        """The height of the baseline of the word INDEX of page NUMBER (on a page not turned); None if unknown."""
        words = self.word_texts(number)
        if self.doc is None or self.doc[number].rotation or self.word_letters(number, index) is None:
            return None
        return self._letters[number][1][word_key(*words[index][:4])][2]

    def letter_edge(self, number: int, index: int, point: QPointF) -> int | None:
        """The edge between letters of the word INDEX of page NUMBER nearest to POINT (0: before its first
        letter); None if its letters can't be told."""
        letters = self.word_letters(number, index)
        return None if not letters else nearest_edge(letters, point.x(), point.y())

    def _cut(self, number: int, index: int, start: int | None, end: int | None):
        """The rectangle of the letters START to END of a word (None: from its first, or to its last); None if
        none is taken; False if its letters can't be told (the word is taken whole)."""
        letters = self.word_letters(number, index)
        if not letters:
            return False
        return letters_rect(letters, start or 0, len(letters) if end is None else end)

    def range_ends(self, a: tuple, b: tuple) -> tuple[tuple, tuple] | None:
        """A and B, two ends (page, word, edge or None), in reading order: the first's edge is where the text
        begins in its word, the last's where it ends. None if nothing is between them (the same edge)."""
        def key(end):  # (None: before the edges of its word if it goes first, after them if it goes last)
            return end[0], end[1]

        first, last = (a, b) if key(a) <= key(b) else (b, a)
        if key(first) == key(last) and first[2] is not None and last[2] is not None:
            first, last = (first, last) if first[2] <= last[2] else (last, first)
            if first[2] == last[2]:
                return None
        return first, last

    def range_rects(self, number: int, found: list, first: tuple, last: tuple) -> list[Rect]:
        """The lines (one rectangle each) of the text of page NUMBER from FIRST to LAST (ends in reading order,
        as range_ends gives them; their pages are NUMBER), FOUND its words."""
        from ..annotate.annots import text_rects

        parts = {}
        if first[2]:  # (the first word from one of its letters)
            parts[first[1]] = self._cut(number, first[1], first[2], last[2] if first[1] == last[1] else None)
        if last[2] is not None and last[1] not in parts:
            parts[last[1]] = self._cut(number, last[1], None, last[2])
        return text_rects(found, first[1], last[1], parts={i: r for i, r in parts.items() if r is not False})

    def _sel_ends(self) -> tuple[tuple, tuple] | None:
        """The ends of the text selected (see range_ends); None if there is none or it is a column."""
        sel = self.text_sel
        if not sel or "column" in sel:
            return None
        return self.range_ends((*sel["anchor"], sel.get("anchor_at")), (*sel["head"], sel.get("head_at")))

    def selected_words(self) -> dict[int, list[int]]:
        """{page: the indices of its words selected}, the pages in order."""
        sel = self.text_sel
        if not sel or self.doc is None:
            return {}
        if "column" in sel:
            n, area = sel["column"]
            found = [i for i, (r, *_) in enumerate(self.page_words(n)) if area.intersects(QRectF(*_qrect(r)))]
            return {n: found} if found else {}
        ends = self._sel_ends()
        if ends is None:
            return {}
        (p0, w0, _), (p1, w1, _) = ends
        out = {}
        for n in range(p0, p1 + 1):
            count = len(self.page_words(n))
            first = w0 if n == p0 else 0
            last = w1 if n == p1 else count - 1
            if count and first <= last:
                out[n] = list(range(first, last + 1))
        return out

    def selected_text(self) -> str:
        """The text selected: the words of a line with spaces, the lines and pages on lines of their own."""
        pages = []
        ends = self._sel_ends()
        for n, indices in self.selected_words().items():
            words = self.word_texts(n)
            lines, line, key = [], [], None
            for i in indices:
                w = words[i]
                if key is not None and (w[5], w[6]) != key:
                    lines.append(" ".join(line))
                    line = []
                key = (w[5], w[6])
                part = self._word_part(n, i, w[4], ends)
                if part:  # (a word cut where none of it is taken: left out)
                    line.append(part)
            if line:
                lines.append(" ".join(line))
            pages.append("\n".join(lines))
        return "\n\n".join(p for p in pages if p)

    def _word_part(self, number: int, index: int, text: str, ends) -> str:
        """TEXT, of the word INDEX of page NUMBER, cut where the selection (ENDS) begins or ends in it."""
        if ends is None or self.word_letters(number, index) is None:
            return text
        first, last = ends
        start = first[2] if (first[0], first[1]) == (number, index) and first[2] else 0
        end = last[2] if (last[0], last[1]) == (number, index) and last[2] is not None else len(text)
        return text[start:end]

    def selected_text_unwrapped(self) -> str:
        """The text selected as one paragraph: its lines joined with spaces (Ctrl+Shift+C, as in Okular)."""
        return unwrap(self.selected_text())

    def selection_rects(self) -> dict[int, list[Rect]]:
        """{page: one rectangle for each line of text selected on it}."""
        out = {}
        ends = self._sel_ends()
        for n, indices in self.selected_words().items():
            if ends is not None:  # (in reading order: the words of the first and the last maybe cut)
                first = ends[0] if ends[0][0] == n else (n, indices[0], None)
                last = ends[1] if ends[1][0] == n else (n, indices[-1], None)
                out[n] = self.range_rects(n, self.page_words(n), first, last)
                continue
            from ..core.pdfdoc import words_rects

            out[n] = words_rects(self.page_words(n), indices)
        return out

    # ----------------------------------------------------------------- changing it

    def set_text_selection(self, selection: dict | None):
        self.text_sel = selection if selection and self.doc is not None else None
        self._show_text_selection()
        self.text_selected.emit()

    def clear_text_selection(self):
        if self.text_sel is not None or self._sel_marks:
            self.set_text_selection(None)

    def select_all_text(self, number: int):
        """All the text of page NUMBER."""
        count = len(self.page_words(number))
        self.set_text_selection({"anchor": (number, 0), "head": (number, count - 1)} if count else None)

    def _show_text_selection(self):
        for mark in self._sel_marks:
            if mark.scene() is not None:
                mark.scene().removeItem(mark)
        self._sel_marks = []
        for n, rects in self.selection_rects().items():
            page = self.pages.get(n)
            if page is None:  # (a page not laid out: in the view of one page at a time)
                continue
            for r in rects:
                mark = QGraphicsRectItem(QRectF(*_qrect(r)), page)
                mark.setPen(QPen(Qt.PenStyle.NoPen) if TRANSPARENT else QPen(QColor(42, 127, 255), 0))
                mark.setBrush(QBrush(SHADE) if TRANSPARENT else QBrush())
                mark.setZValue(3)
                self._sel_marks.append(mark)

    # ----------------------------------------------------------------- the mouse

    def _nearest(self, n: int, point: QPointF) -> int | None:
        return nearest_word(self.page_words(n), point.x(), point.y())

    def text_select_press(self, event, page, point) -> bool:
        """A press of the left button with the tool: starts a selection, or extends it (Shift), or (the
        third click) selects a line. True if it was taken."""
        n = page.number
        when, where = self._last_double
        if time.monotonic() - when < QApplication.doubleClickInterval() / 1000 and where == n:
            self._last_double = (0.0, None)
            i = self._nearest(n, point)
            if i is not None:  # (a triple click: the line of the word)
                found = self.page_words(n)
                line = [j for j, w in enumerate(found) if (w[1], w[2]) == (found[i][1], found[i][2])]
                self.set_text_selection({"anchor": (n, line[0]), "head": (n, line[-1])})
            return True
        mods = event.modifiers()
        plain = not mods & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.AltModifier)
        if plain and self.text_sel and any(r[0] <= point.x() <= r[2] and r[1] <= point.y() <= r[3]
                                           for r in self.selection_rects().get(n, [])):
            # Sobre el texto elegido: arrastrarlo lo lleva a otro programa (Evince); un clic lo deja de elegir
            self._drag = {"kind": "drag-text", "page": page, "start": point, "pos": event.position()}
            return True
        i = self._nearest(n, point)
        if not mods & Qt.KeyboardModifier.ShiftModifier:
            self.caret_click(n, i)  # (con el cursor de texto, a esa palabra: caret.py)
        if mods & Qt.KeyboardModifier.ShiftModifier and self.text_sel and "anchor" in self.text_sel and i is not None:
            self.set_text_selection({**self.text_sel, "head": (n, i), "head_at": self.letter_edge(n, i, point)})
            return True
        column = bool(mods & Qt.KeyboardModifier.AltModifier)
        # (desde la letra más cercana de esa palabra, no desde su comienzo)
        at = self.letter_edge(n, i, point) if i is not None else None
        self._drag = {"kind": "select-text", "page": page, "start": point, "column": column, "anchor": i,
                      "anchor_at": at}
        return True

    def text_select_move(self, pos) -> None:
        """While dragging: the selection from where it started to the word under the pointer (on any page),
        or the column of the rectangle (on the page it started)."""
        drag = self._drag
        if drag["column"]:
            page = drag["page"]
            point = page.mapFromScene(self.mapToScene(pos))
            self.set_text_selection({"column": (page.number, QRectF(drag["start"], point).normalized())})
            return
        page, point = self.locate(pos)
        if page is None or drag["anchor"] is None:
            return
        i = self._nearest(page.number, point)
        if i is not None:
            chosen = {"anchor": (drag["page"].number, drag["anchor"]), "head": (page.number, i),
                      "anchor_at": drag.get("anchor_at"), "head_at": self.letter_edge(page.number, i, point)}
            # (del mismo borde al mismo borde: nada elegido todavía)
            self.set_text_selection(chosen if self.range_ends((*chosen["anchor"], chosen["anchor_at"]),
                                                              (*chosen["head"], chosen["head_at"])) else None)

    def text_select_release(self, drag, moved: bool) -> None:
        if not moved:  # (a click: the selection goes)
            self.clear_text_selection()

    def text_select_double(self, page, point) -> None:
        """A double click: the word under the pointer (and a third click soon after: its line)."""
        i = self._nearest(page.number, point)
        self._last_double = (time.monotonic(), page.number)
        if i is not None:
            self.set_text_selection({"anchor": (page.number, i), "head": (page.number, i)})


def _qrect(r: Rect) -> tuple[float, float, float, float]:
    """(x, y, width, height) of R."""
    return r[0], r[1], r[2] - r[0], r[3] - r[1]


def unwrap(text: str) -> str:
    """TEXT without its line breaks: the lines joined with a space, and a word cut at the end of a line by a
    hyphen ("exam-" and "ple") joined again, when the next line goes on in lower case (with a capital, the
    hyphen stays: "Anglo-Saxon")."""
    out = ""
    for line in (ln.strip() for ln in text.splitlines()):
        if not line:
            continue
        # (una palabra cortada con guion al final de la línea se une, sin el guion, si la siguiente sigue en minúscula)
        cut = out.endswith("-") and len(out) > 1 and out[-2].isalpha()
        if cut and line[0].islower():
            out = out[:-1] + line
        elif cut and line[0].isupper():
            out += line
        else:
            out = f"{out} {line}" if out else line
    return out
