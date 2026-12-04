"""The tool Select text (gui/textselect.py): words, lines, drags across pages, columns, Shift+click; and
what the window does with the text selected (copy, mark, redact)."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from py_pdftools.gui.window import MainWindow

LINES = [["alpha beta gamma", "delta epsilon zeta", "eta theta iota"],
         ["kappa lambda mu", "nu xi omicron", "pi rho sigma"]]


@pytest.fixture
def window(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "text.pdf"
    doc = pymupdf.open()
    for lines in LINES:
        page = doc.new_page(width=400, height=300)
        for i, line in enumerate(lines):
            page.insert_text((40, 60 + i * 40), line, fontsize=16)
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(1100, 900)
    w.show()
    assert w.open_path(path)
    w.set_mode("annotate")
    w.canvas.set_zoom(0.9)  # (both pages in view)
    QApplication.processEvents()
    w.set_tool("selecttext")
    yield w
    w.annotations = w.saved = []
    w.drop_work()
    w.close()


def at(w, page: int, word: str) -> QPointF:
    """Where WORD is on PAGE, in the coordinates of the page."""
    # (the whole word: search_for would find 'eta' in 'beta')
    x0, y0, x1, y1, *_ = next(w_ for w_ in w.doc[page].get_text("words") if w_[4] == word)
    return QPointF((x0 + x1) / 2, (y0 + y1) / 2)


def side(w, page: int, word: str, end: bool = False) -> QPointF:
    """The start of WORD on PAGE (or its END), at the height of its middle."""
    x0, y0, x1, y1, *_ = next(w_ for w_ in w.doc[page].get_text("words") if w_[4] == word)
    return QPointF(x1 + 0.5 if end else x0 - 0.5, (y0 + y1) / 2)


def mouse(w, kind, page: int, point: QPointF, modifiers=Qt.KeyboardModifier.NoModifier):
    """A mouse event of KIND on POINT of PAGE, sent to the canvas."""
    canvas = w.canvas
    pos = QPointF(canvas.mapFromScene(canvas.pages[page].mapToScene(point)))
    buttons = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
    event = QMouseEvent(kind, pos, canvas.viewport().mapToGlobal(pos), Qt.MouseButton.LeftButton, buttons, modifiers)
    {QEvent.Type.MouseButtonPress: canvas.mousePressEvent, QEvent.Type.MouseMove: canvas.mouseMoveEvent,
     QEvent.Type.MouseButtonRelease: canvas.mouseReleaseEvent,
     QEvent.Type.MouseButtonDblClick: canvas.mouseDoubleClickEvent}[kind](event)


def drag(w, page0, point0, page1, point1, modifiers=Qt.KeyboardModifier.NoModifier):
    mouse(w, QEvent.Type.MouseButtonPress, page0, point0, modifiers)
    mouse(w, QEvent.Type.MouseMove, page1, point1, modifiers)
    mouse(w, QEvent.Type.MouseButtonRelease, page1, point1, modifiers)


def test_a_word_and_a_line(window):
    canvas = window.canvas
    mouse(window, QEvent.Type.MouseButtonDblClick, 0, at(window, 0, "epsilon"))
    assert canvas.selected_text() == "epsilon"
    mouse(window, QEvent.Type.MouseButtonPress, 0, at(window, 0, "epsilon"))  # (the third click)
    assert canvas.selected_text() == "delta epsilon zeta" and canvas._sel_marks


def test_a_drag_across_pages_copied_and_marked(window):
    canvas = window.canvas
    drag(window, 0, side(window, 0, "theta"), 1, side(window, 1, "lambda", True))
    assert canvas.selected_text() == "theta iota\n\nkappa lambda"
    window.copy_selected()
    assert QApplication.clipboard().text() == "theta iota\n\nkappa lambda"
    assert window.mark_selected_text("highlight")
    marks = [(a.kind, a.page) for a in window.annotations]
    assert marks == [("highlight", 0), ("highlight", 1)] and canvas.text_sel is None


def test_column_shift_click_escape_and_redaction(window):
    canvas = window.canvas
    # (Alt+drag: the words inside the rectangle, from the first word of the page down the first column)
    start, end = at(window, 0, "alpha"), at(window, 0, "eta")
    drag(window, 0, QPointF(start.x() - 5, start.y() - 5), 0, QPointF(end.x() + 5, end.y() + 5),
         Qt.KeyboardModifier.AltModifier)
    assert canvas.selected_text() == "alpha\ndelta\neta"
    mouse(window, QEvent.Type.MouseButtonDblClick, 0, at(window, 0, "beta"))
    mouse(window, QEvent.Type.MouseButtonRelease, 0, at(window, 0, "beta"))
    canvas._last_double = (0.0, None)  # (not a triple click)
    mouse(window, QEvent.Type.MouseButtonPress, 0, side(window, 0, "zeta", True), Qt.KeyboardModifier.ShiftModifier)
    assert canvas.selected_text() == "beta gamma\ndelta epsilon zeta"
    canvas.keyPressEvent(__import__("PySide6.QtGui", fromlist=["QKeyEvent"]).QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
    assert canvas.text_sel is None and not canvas._sel_marks
    window.select_page()  # (Ctrl+A with the tool: the text of the page)
    assert canvas.selected_text() == "\n".join(LINES[0][0:1] + LINES[0][1:])
    assert window.redact_selected_text()
    assert [a.kind for a in window.annotations] == ["redact"] * 3


def test_in_every_mode(window):
    window.set_mode("read")
    act = window.tool_actions["selecttext"]
    assert act.isEnabled()
    # (en el menú de la flecha de Herramientas del ratón, que está en todos los modos)
    assert act in window.a_pointer.menu().actions()
    assert any(window.a_pointer in bar.actions() for bar in window.common_bars if not bar.isHidden())


def test_copied_without_line_breaks(window):
    """Ctrl+Mayús+C, como en Okular: las líneas unidas en un párrafo; una palabra cortada con guion, entera."""
    from py_pdftools.gui.textselect import unwrap

    assert not window.a_copy_unwrapped.isEnabled()
    drag(window, 0, side(window, 0, "beta"), 1, side(window, 1, "lambda", True))
    assert window.a_copy_unwrapped.isEnabled() and window.a_copy_unwrapped.shortcut().toString() == "Ctrl+Shift+C"
    window.a_copy_unwrapped.trigger()
    assert QApplication.clipboard().text() == "beta gamma delta epsilon zeta eta theta iota kappa lambda"
    assert unwrap("an exam-\nple of\n\nit, Anglo-\nSaxon") == "an example of it, Anglo-Saxon"


def test_part_of_a_word(window):
    """A drag from a letter to a letter selects the letters between, in a word or across words; the lines
    marked are cut there too; from an edge to the same edge, nothing."""
    canvas, w = window.canvas, window
    x0, y0, x1, y1, *_ = next(v for v in w.doc[0].get_text("words") if v[4] == "theta")
    letters = canvas.word_letters(0, next(i for i, v in enumerate(canvas.word_texts(0)) if v[4] == "theta"))
    assert len(letters) == 5
    # (de entre «th» y «eta» hasta el final de «iota»)
    between = QPointF((letters[1][2] + letters[2][0]) / 2, (y0 + y1) / 2)
    drag(w, 0, between, 0, side(w, 0, "iota", True))
    assert canvas.selected_text() == "eta iota"
    (rect,) = canvas.selection_rects()[0]
    assert abs(rect[0] - letters[2][0]) < 0.6 and rect[0] > x0 + 1
    # (al revés: de derecha a izquierda, dentro de una palabra)
    eps = canvas.word_letters(0, next(i for i, v in enumerate(canvas.word_texts(0)) if v[4] == "epsilon"))
    y = (y0 + y1) / 2 - 40
    drag(w, 0, QPointF((eps[4][2] + eps[5][0]) / 2, y), 0, QPointF((eps[0][2] + eps[1][0]) / 2, y))
    assert canvas.selected_text() == "psil"
    w.copy_selected()
    assert QApplication.clipboard().text() == "psil"
    # (marked: the strikeout covers those letters only, and the panel reads them)
    window.mark_selected_text("strikeout")
    a = window.annotations[-1]
    assert a.quads[0][0] > eps[0][2] - 0.5 and a.quads[0][2] < eps[5][0] + 0.5
    assert window.marked_text(a) == "psil"
    point = QPointF((eps[2][0] + eps[2][2]) / 2 + 0.2, y)
    drag(w, 0, point, 0, point + QPointF(0.1, 0))
    assert canvas.text_sel is None and canvas.selected_text() == ""


def test_a_column_marked(window):
    """Alt+drag with a markup tool: the words inside the rectangle, line by line, as with Select text."""
    w = window
    w.set_tool("highlight")
    start, end = at(w, 0, "alpha"), at(w, 0, "eta")
    drag(w, 0, QPointF(start.x() - 5, start.y() - 5), 0, QPointF(end.x() + 5, end.y() + 5),
         Qt.KeyboardModifier.AltModifier)
    a = w.annotations[-1]
    assert a.kind == "highlight" and len(a.quads) == 3 and w.marked_text(a) == "alpha delta eta"


def test_an_area_highlighted_with_highlight(window):
    """With Highlight, a drag that starts away from the text draws a box: an area highlight, in the colour of
    Highlight; one that starts on the text marks it."""
    w = window
    w.set_tool("highlight")
    import dataclasses

    w.prefs = w.prefs.with_style("highlight", dataclasses.replace(w.prefs.style("highlight"), color="#00ff00"))
    drag(w, 0, QPointF(250, 150), 0, QPointF(330, 220))
    a = w.annotations[-1]
    assert a.kind == "area" and a.color == "#00ff00" and a.fill == "#00ff00"
    assert abs(a.rect[0] - 250) < 1 and abs(a.rect[3] - 220) < 1
    drag(w, 0, side(w, 0, "alpha"), 0, side(w, 0, "beta", True))
    assert w.annotations[-1].kind == "highlight" and w.marked_text(w.annotations[-1]) == "alpha beta"


def test_other_text_marked_instead(window):
    """A mark over text made to cover other text: from its menu (the next text selected, then the tool of
    before) or from the menu of the text selected; its colour and comment stay; Escape leaves it as it was."""
    import dataclasses

    w = window
    w.set_tool("underline")
    drag(w, 0, side(w, 0, "alpha"), 0, side(w, 0, "beta", True))
    w.replace(0, dataclasses.replace(w.annotations[0], contents="a note", color="#123456"))
    w.pick([0], False)
    w.start_remark()
    assert w.canvas.mode == "selecttext"
    drag(w, 0, side(w, 0, "delta"), 0, side(w, 0, "zeta", True))
    w._remark_now()  # (as the timer would, the mouse let go)
    a = w.annotations[0]
    assert len(w.annotations) == 1 and w.marked_text(a) == "delta epsilon zeta"
    assert (a.contents, a.color, a.kind) == ("a note", "#123456", "underline") and w.canvas.mode == "underline"
    w.undo()
    assert w.marked_text(w.annotations[0]) == "alpha beta"
    # (desde el menú del texto: con la marca seleccionada)
    w.set_tool("selecttext")
    w.pick([0], False)
    drag(w, 0, side(w, 0, "eta"), 0, side(w, 0, "iota", True))
    assert w.remark_with_selected_text() and w.marked_text(w.annotations[0]) == "eta theta iota"
    # (Escape: as it was, and the tool of before)
    w.set_tool("underline")
    w.pick([0], False)
    w.start_remark()
    w.escape_step()
    assert w.canvas.mode == "underline" and not w._remarking


def test_a_replacement_marked_elsewhere(window):
    """The strikeout of a replacement made to cover other text: its insert-text mark goes to the new end."""
    w = window
    w.set_tool("selecttext")
    drag(w, 0, side(w, 0, "alpha"), 0, side(w, 0, "alpha", True))
    page, rects = w._one_page_selected()
    w.replace_text(page, rects, text="omega")
    struck = next(i for i, a in enumerate(w.annotations) if a.kind == "strikeout")
    w.canvas.clear_text_selection()
    drag(w, 0, side(w, 0, "gamma"), 0, side(w, 0, "gamma", True))
    w.pick([struck], False)
    assert w.remark_with_selected_text()
    caret = next(a for a in w.annotations if a.kind == "caret")
    end = next(v for v in w.doc[0].get_text("words") if v[4] == "gamma")[2]
    assert abs((caret.rect[0] + caret.rect[2]) / 2 - end) < 1 and caret.contents == "omega"


def test_the_insert_mark_snaps_to_the_letters(window):
    """A click of Insert text on text puts the mark at the edge between letters nearest to it, on the bottom of
    the line; away from the text, where it was clicked."""
    w = window
    w.prefs = w.prefs.with_style("caret", __import__("dataclasses").replace(w.prefs.style("caret"), show=""))
    w.set_tool("caret")
    i = next(i for i, v in enumerate(w.canvas.word_texts(0)) if v[4] == "epsilon")
    letters = w.canvas.word_letters(0, i)
    bottom = w.canvas.page_words(0)[i][0][3]
    edge = (letters[2][2] + letters[3][0]) / 2
    point = QPointF(edge + 0.8, (letters[2][1] + letters[2][3]) / 2)
    mouse(w, QEvent.Type.MouseButtonPress, 0, point)
    mouse(w, QEvent.Type.MouseButtonRelease, 0, point)
    a = w.annotations[-1]
    assert a.kind == "caret" and abs((a.rect[0] + a.rect[2]) / 2 - edge) < 0.05
    # (its tip, the top of its box, on the baseline of the line: the origin of its letters)
    base = 100  # (the second line of the page, written at y = 60 + 40)
    assert abs(a.rect[1] - base) < 0.05 and a.rect[1] < bottom
    # (and it stays there: neither dragged nor moved with the arrows)
    index = len(w.annotations) - 1
    w.set_tool("select")
    w.pick([index], False)
    tip = QPointF((a.rect[0] + a.rect[2]) / 2, a.rect[1] + 10)
    drag(w, 0, tip, 0, tip + QPointF(30, 20))
    w.nudge(5, 5)
    assert w.annotations[index].rect == a.rect
    w.set_tool("caret")
    mouse(w, QEvent.Type.MouseButtonPress, 0, QPointF(300, 250))
    mouse(w, QEvent.Type.MouseButtonRelease, 0, QPointF(300, 250))
    assert abs((w.annotations[-1].rect[0] + w.annotations[-1].rect[2]) / 2 - 300) < 0.05


def test_the_pointer_of_insert_text(window):
    """With Insert text, the pointer over text is the text cursor; away from it, the cross."""
    w = window
    w.set_tool("caret")
    canvas = w.canvas

    def hover(point):
        pos = QPointF(canvas.mapFromScene(canvas.pages[0].mapToScene(point)))
        canvas.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, pos, canvas.viewport().mapToGlobal(pos),
                                          Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                                          Qt.KeyboardModifier.NoModifier))
        return canvas.viewport().cursor().shape()

    assert hover(at(w, 0, "epsilon")) == Qt.CursorShape.IBeamCursor
    assert hover(QPointF(300, 250)) == Qt.CursorShape.CrossCursor
