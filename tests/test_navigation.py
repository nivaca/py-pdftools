"""Navigation (gui/outline.py and the window): the bookmarks panel; and the rest of the navigation
taken from PDFCraft as it is added."""

from __future__ import annotations

import sys

import pymupdf
import pytest
from PySide6.QtCore import QEvent, QPointF
from PySide6.QtWidgets import QApplication, QDockWidget, QLabel

from py_pdftools.gui.window import MainWindow


@pytest.fixture
def book(tmp_path):
    """Six pages; bookmarks: Chapter 1 (page 1) > Section 1.1 (page 2, low on it), Chapter 2 (page 4)."""
    path = tmp_path / "book.pdf"
    doc = pymupdf.open()
    for i in range(6):
        doc.new_page().insert_text((72, 72), f"Page {i + 1}", fontsize=20)
    doc.set_toc([[1, "Chapter 1", 1], [2, "Section 1.1", 2, {"kind": pymupdf.LINK_GOTO, "page": 1,
                                                             "to": pymupdf.Point(72, 500)}],
                 [1, "Chapter 2", 4]])
    doc.save(path)
    return path


@pytest.fixture
def window(book, tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(1100, 800)
    w.show()
    assert w.open_path(book)
    QApplication.processEvents()
    yield w
    w.annotations = w.saved = []
    w.drop_work()
    w.close()


def test_the_bookmarks_panel(window):
    tree = window.outline_tree
    assert tree.topLevelItemCount() == 2
    first, second = tree.topLevelItem(0), tree.topLevelItem(1)
    assert (first.text(0), first.text(1), first.childCount()) == ("Chapter 1", "1", 1)
    section = first.child(0)
    window._outline_go(second)
    assert window.page == 3
    window._outline_go(section)  # (to the place it points at, low on page 2: not the page's top)
    assert window.page == 1
    page = window.canvas.pages[1]
    top_of_view = page.mapFromScene(window.canvas.mapToScene(0, 0)).y()
    assert top_of_view > 300
    window.outline_filter.setText("section")
    assert not first.isHidden() and not section.isHidden() and second.isHidden()
    window.outline_filter.setText("")
    window.show_page(4)
    assert tree.currentItem() is second  # (the bookmark of the page shown, marked)
    assert window.a_outline.text() == "Bookmarks" and window.a_outline.isCheckable()


def test_the_panel_in_every_mode(window):
    """No mode owns the panel: shown in one, it stays shown in another (each keeps its own arrangement)."""
    for mode in ("read", "ocr", "redact", "annotate", "pages"):
        window.set_mode(mode)
        window.a_outline.trigger() if not window.outline_dock.isVisibleTo(window) else None
        assert window.outline_dock.isVisibleTo(window), mode


def titles(window) -> list[tuple[int, str]]:
    return [(e[0], e[1]) for e in window.doc.get_toc()]


def test_editing_bookmarks(window, monkeypatch):
    """Added at the place shown, renamed, moved, indented, styled, pointed elsewhere, deleted; each a change
    of the document, undone like the others."""
    from PySide6.QtWidgets import QColorDialog

    tree = window.outline_tree
    window.show_page(2)
    assert window.add_bookmark("Interlude")
    # (after the bookmark marked for page 3: Chapter 1, its branch closed)
    assert titles(window) == [(1, "Chapter 1"), (2, "Section 1.1"), (1, "Interlude"), (1, "Chapter 2")]
    tree.setCurrentItem(next(item for _, item in window._outline_items() if item.text(0) == "Interlude"))
    assert window.move_bookmark("in")  # (under Chapter 1, after Section 1.1)
    assert (2, "Interlude") in titles(window)
    item = next(i for _, i in window._outline_items() if i.text(0) == "Interlude")
    tree.setCurrentItem(item)
    assert window.move_bookmark("up")
    assert titles(window)[:3] == [(1, "Chapter 1"), (2, "Interlude"), (2, "Section 1.1")]
    tree.setCurrentItem(next(i for _, i in window._outline_items() if i.text(0) == "Interlude"))
    item = tree.currentItem()
    item.setText(0, "Prelude")  # (as typed after F2)
    assert ("Prelude" in [t for _, t in titles(window)])
    tree.setCurrentItem(next(i for _, i in window._outline_items() if i.text(0) == "Prelude"))
    assert window.style_bookmark("bold")
    monkeypatch.setattr(QColorDialog, "getColor", staticmethod(lambda *a, **k: __import__(
        "PySide6.QtGui", fromlist=["QColor"]).QColor("#ff0000")))
    tree.setCurrentItem(next(i for _, i in window._outline_items() if i.text(0) == "Prelude"))
    assert window.style_bookmark("color")
    full = {e[1]: e[3] for e in window.doc.get_toc(simple=False)}
    assert full["Prelude"].get("bold") and full["Prelude"].get("color") == (1.0, 0.0, 0.0)
    window.show_page(5)
    tree.setCurrentItem(next(i for _, i in window._outline_items() if i.text(0) == "Prelude"))
    assert window.point_bookmark_here()
    assert {e[1]: e[2] for e in window.doc.get_toc()}["Prelude"] == 6
    tree.setCurrentItem(next(i for _, i in window._outline_items() if i.text(0) == "Prelude"))
    assert window.delete_bookmark()
    assert "Prelude" not in [t for _, t in titles(window)]
    window.undo()
    assert "Prelude" in [t for _, t in titles(window)]


def test_bookmarks_from_the_headings(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "headed.pdf"
    doc = pymupdf.open()
    for c in (1, 2):
        page = doc.new_page()
        page.insert_text((72, 80), f"Chapter {c}", fontsize=24)
        page.insert_text((72, 130), f"Part {c}.1", fontsize=16)
        for i in range(12):
            page.insert_text((72, 170 + i * 18), "Body text of the chapter, in a smaller type.", fontsize=11)
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    assert w.open_path(path)
    assert w.bookmarks_from_headings()
    assert titles(w) == [(1, "Chapter 1"), (2, "Part 1.1"), (1, "Chapter 2"), (2, "Part 2.1")]
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No))
    assert w.bookmarks_from_headings()  # (added after those there were)
    assert len(titles(w)) == 8
    w.annotations = w.saved = []
    w.drop_work()
    w.close()


@pytest.fixture
def linked(tmp_path):
    """Page 1: a link to page 3 (low on it), a link to a web address, an address in the text, a mail address,
    a link to another PDF and one that starts a program."""
    other = tmp_path / "other.pdf"
    o = pymupdf.open()
    for _ in range(4):
        o.new_page()
    o.save(other)
    path = tmp_path / "linked.pdf"
    doc = pymupdf.open()
    for _ in range(4):
        doc.new_page()
    page = doc[0]
    page.insert_text((72, 300), "See www.example.org or write to someone@example.org.", fontsize=12)
    page.insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(72, 60, 200, 90), "page": 2,
                      "to": pymupdf.Point(0, 400)})
    page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(72, 120, 200, 150), "uri": "https://a.example"})
    page.insert_link({"kind": pymupdf.LINK_GOTOR, "from": pymupdf.Rect(72, 180, 200, 210), "file": "other.pdf",
                      "page": 3, "to": pymupdf.Point(0, 0)})
    page.insert_link({"kind": pymupdf.LINK_LAUNCH, "from": pymupdf.Rect(72, 230, 200, 260), "file": "/bin/true"})
    doc.save(path)
    return path


def press_release(w, page, point, modifiers=None):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    modifiers = modifiers or Qt.KeyboardModifier.NoModifier
    canvas = w.canvas
    pos = QPointF(canvas.mapFromScene(canvas.pages[page].mapToScene(QPointF(*point))))
    for kind, buttons in ((QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton),
                          (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
        event = QMouseEvent(kind, pos, canvas.viewport().mapToGlobal(pos), Qt.MouseButton.LeftButton, buttons,
                            modifiers)
        (canvas.mousePressEvent if kind == QEvent.Type.MouseButtonPress else canvas.mouseReleaseEvent)(event)


def test_following_links(window, linked, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QMessageBox

    assert window.open_path(linked)
    canvas = window.canvas
    kinds = [link["kind"] for _, link in canvas.page_links(0)]
    assert kinds.count(pymupdf.LINK_URI) == 3  # (the link, and the two addresses of the text)
    mail = [link["uri"] for _, link in canvas.page_links(0) if link.get("in_text")]
    assert mail == ["https://www.example.org", "mailto:someone@example.org"]
    window.set_tool("hand")
    press_release(window, 0, (100, 75))
    assert window.page == 2
    top = canvas.pages[2].mapFromScene(canvas.mapToScene(0, 0)).y()
    assert top > 300  # (low on the page, where the link points)
    window.show_page(0)
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(lambda url: opened.append(url.toString()) or True))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No))
    press_release(window, 0, (100, 135))
    assert opened == []  # (asked first: and the answer was no)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    press_release(window, 0, (100, 135))
    assert opened == ["https://a.example"]
    window.set_tool("select")
    press_release(window, 0, (100, 75))  # (with Select, a plain click doesn't follow)
    assert window.page == 0
    press_release(window, 0, (100, 75), Qt.KeyboardModifier.ControlModifier)
    assert window.page == 2
    assert not window.follow_link(0, {"kind": pymupdf.LINK_LAUNCH, "file": "/bin/true"})
    window.show_page(1)
    assert window.follow_link(0, {"kind": pymupdf.LINK_NAMED, "name": "NextPage"}) and window.page == 2
    from py_pdftools.gui.window import _WINDOWS

    before = list(_WINDOWS)
    assert window.follow_link(0, canvas.page_links(0)[2][1])  # (to other.pdf, page 4)
    new = [w for w in _WINDOWS if w not in before]
    assert new and new[0].path.name == "other.pdf" and new[0].page == 3
    for w in new:
        w.close()


def test_the_history_of_jumps(window, book):
    """Bookmarks, the page box and links leave the place they leave in the history; Previous view and Next
    view go through it; a jump forgets what was ahead; another document starts afresh."""
    assert not window.a_back.isEnabled() and not window.a_forward.isEnabled()
    window._outline_go(window.outline_tree.topLevelItem(1))  # (Chapter 2: page 4)
    assert window.page == 3 and window.a_back.isEnabled()
    box = window.a_page_number.boxes()[0]
    box.setText("6")
    box.returnPressed.emit()
    assert window.page == 5
    window.a_back.trigger()
    assert window.page == 3 and window.a_forward.isEnabled()
    window.a_back.trigger()
    assert window.page == 0 and not window.a_back.isEnabled()
    window.a_forward.trigger()
    assert window.page == 3
    window.go_place(1)  # (a new jump: what was ahead is forgotten)
    assert not window.a_forward.isEnabled()
    window.a_back.trigger()
    assert window.page == 3
    window.show_page(2)  # (moving page by page is not a jump)
    window.a_back.trigger()
    assert window.page == 0
    assert window.open_path(book)
    assert not window.a_back.isEnabled() and not window.a_forward.isEnabled()


def test_find_leaves_places_in_the_history(window):
    window.find_dialog("Page 5")
    finder = window.finder
    finder.search()
    finder.step(1)  # (to the first place found)
    QApplication.processEvents()
    assert finder.matches and window.page == 4
    window.a_back.trigger()
    assert window.page == 0
    finder.close()


def test_places_in_the_arguments(book):
    from py_pdftools.gui.navigation import split_place

    assert split_place(f"{book}#page=3") == (str(book), {"page": 3})
    assert split_place(f"{book}#nameddest=intro") == (str(book), {"name": "intro"})
    assert split_place(f"{book}#intro") == (str(book), {"name": "intro"})
    assert split_place(str(book)) == (str(book), {})
    assert split_place("missing.pdf#page=3") == ("missing.pdf#page=3", {})


def test_opening_where_it_was_left(window, book, tmp_path):
    other = tmp_path / "other.pdf"
    o = pymupdf.open()
    o.new_page()
    o.save(other)
    assert window.open_path(book, {"page": 3})
    assert window.page == 2
    window.canvas.set_zoom(1.5)
    window.go_place(4, 300)
    assert window.open_path(other)  # (the place of book.pdf, remembered)
    assert window.open_path(book)
    assert window.page == 4 and abs(window.canvas.zoom() - 1.5) < 0.01
    assert window._view_top() > 250
    # Dicho en un aviso, con Ir al principio; el principio, también en el historial (Vista anterior)
    assert window.notice.text.text() == "Opened where you left it (page 5)"
    assert window._back == [(0, 0.0)]
    assert window.history_step(back=True) and window.page == 0
    window.history_step(back=False)
    assert window.page == 4
    go = next(b for b in window.notice.buttons if b.text() == "Go to the start")
    go.click()
    assert window.page == 0


def test_opening_as_the_document_asks(window, tmp_path):
    path = tmp_path / "asks.pdf"
    doc = pymupdf.open()
    for _ in range(5):
        doc.new_page()
    doc.set_toc([[1, "One", 1], [1, "Three", 3]])
    catalog = doc.pdf_catalog()
    doc.xref_set_key(catalog, "PageMode", "/UseOutlines")
    doc.xref_set_key(catalog, "OpenAction", f"[{doc[2].xref} 0 R /FitH 842]")
    doc.save(path)
    window.outline_dock.hide()
    assert window.open_path(path)
    # (the bookmarks it asks for stay hidden: their panel opens only when the user asks)
    assert window.page == 2 and window.canvas.fit == "width" and not window.outline_dock.isVisibleTo(window)


def test_the_bookmarks_start_hidden_and_stay_as_the_user_leaves_them(window, book):
    assert window.open_path(book)
    assert not window.outline_dock.isVisibleTo(window)
    window.a_outline.trigger()
    assert window.outline_dock.isVisibleTo(window)
    first = window.mode
    for _ in range(2):  # (the second time, each mode has an arrangement of its own to give back)
        for key in window.modes:
            window.set_mode(key)
            # (Impose shows no pages: there the panel is away, and back after it)
            assert window.outline_dock.isVisibleTo(window) == (key != "impose"), key
    window.set_mode(first)
    window.a_outline.trigger()
    assert not window.outline_dock.isVisibleTo(window)
    window.set_mode("annotate")
    assert not window.outline_dock.isVisibleTo(window)


def test_the_last_session_opened_again(book, tmp_path, monkeypatch):
    from py_pdftools import gui
    from py_pdftools.core import config
    from py_pdftools.gui.window import _WINDOWS

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    gui.save_session([book])
    monkeypatch.setattr(QApplication.instance(), "exec", lambda: 0)
    before = list(_WINDOWS)
    assert config.get("reopen") is True  # (on, at first)
    # (sin pestañas: aquí cerrar la ventana es cerrar la última, no una pestaña de otra)
    config.set_many({"reopen": False, "tabs": False, "background": False})
    assert gui.main([]) == 0
    new = [w for w in _WINDOWS if w not in before]
    assert new and new[0].path is None  # (the setting is off)
    config.set("reopen", True)
    assert gui.main([]) == 0
    newer = [w for w in _WINDOWS if w not in before and w not in new]
    assert newer and newer[0].path == book
    for w in [w for w in _WINDOWS if w is not newer[0]]:
        w.close()
    gui.save_session([])
    newer[0].close()  # (the last window closed: its document is the session now)
    assert gui.session() == [str(book)]


def test_closing_a_window_of_tabs_keeps_all_its_documents(book, tmp_path):
    """The window of tabs closed with its ✕ (not Quit): all its documents are the session, not only the last tab's."""
    import shutil

    from py_pdftools import gui
    from py_pdftools.gui.tabs import host_for_new_tab
    from py_pdftools.gui.window import _WINDOWS, MainWindow

    QApplication.instance() or QApplication([])
    for w in [w for w in _WINDOWS if w.is_open()]:
        w.close()
    other = tmp_path / "other.pdf"
    shutil.copy(book, other)
    first, second = MainWindow(), MainWindow()
    _WINDOWS.extend([first, second])
    assert first.open_path(book) and second.open_path(other)
    host = host_for_new_tab(first)
    host.add(second)
    host.show()
    QApplication.processEvents()
    assert set(host.windows()) == {first, second}
    gui.save_session([])
    host.close()
    assert sorted(gui.session()) == sorted([str(book), str(other)])


def test_two_pages_side_by_side(window):
    canvas = window.canvas
    window.a_spread.setChecked(True)
    p = canvas.pages
    assert p[0].pos().y() == p[1].pos().y() and p[0].pos().x() < p[1].pos().x() < p[2].pos().x() + 1000
    assert p[2].pos().y() > p[0].pos().y()
    window.show_page(0)
    window.a_next.trigger()
    assert window.page == 2  # (a pair at a time)
    window.a_cover.setChecked(True)  # (the first page alone: then 1 and 2 together)
    p = canvas.pages
    assert p[1].pos().y() == p[2].pos().y() and p[0].pos().y() < p[1].pos().y()
    window.show_page(1)
    window.a_next.trigger()
    assert window.page == 3
    window.a_continuous.setChecked(False)  # (one pair at a time)
    assert sorted(canvas.pages) == [3, 4]
    window.a_continuous.setChecked(True)
    window.a_spread.setChecked(False)
    assert not window.a_cover.isEnabled()
    p = canvas.pages
    assert p[0].pos().y() < p[1].pos().y()


def test_a_document_asking_for_two_pages(window, tmp_path):
    path = tmp_path / "two.pdf"
    doc = pymupdf.open()
    for _ in range(5):
        doc.new_page()
    doc.xref_set_key(doc.pdf_catalog(), "PageLayout", "/TwoPageRight")
    doc.save(path)
    assert window.open_path(path)
    assert window.canvas.spread and window.canvas.cover
    assert window.settings.value("spread", "false") == "false"  # (the document's choice: not kept as the user's)


def test_more_zooms(window, tmp_path):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    canvas = window.canvas
    room = canvas.viewport().size()
    window.a_fit_height.trigger()
    page = canvas.pages[window.page]
    assert canvas.fit == "height" and abs(page.rect().height() * canvas.zoom() - (room.height() - 4) +
                                          2 * 12 * canvas.zoom()) < 3
    # (the inked area: a small block of text, far narrower than the page, fills the width)
    path = tmp_path / "ink.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((250, 400), "A short line", fontsize=12)
    doc.save(path)
    assert window.open_path(path)
    window.a_fit_width.trigger()
    width_zoom = canvas.zoom()
    window.a_fit_visible.trigger()
    ink = canvas.ink_rect(0)
    assert canvas.fit == "visible" and ink.width() < 150 and canvas.zoom() > width_zoom * 3
    window.a_actual.trigger()
    assert abs(canvas.zoom() - canvas.logicalDpiX() / 72) < 1e-6 and canvas.fit == ""
    window._choose_zoom("250 %")
    assert abs(canvas.zoom() - 2.5) < 1e-6 and window.zoom_label.currentText() == "250 %"
    window._choose_zoom(window.zoom_label.itemData(1))  # (Fit the width, chosen in the box)
    assert canvas.fit == "width"
    # (the box says the fit, not a percentage, and the menu ticks it; Enter on its name keeps it)
    assert window.zoom_label.currentText() == "Fit width" and window.a_fit_width.isChecked()
    assert not window.a_fit.isChecked() and "%" in window.zoom_label.toolTip()
    window._choose_zoom("Fit width")
    assert canvas.fit == "width"
    window._choose_zoom("250 %")
    assert not window.a_fit_width.isChecked() and window.zoom_label.currentText() == "250 %"
    window._choose_zoom(window.zoom_label.itemData(1))
    # (the tool Zoom to area: a frame dragged on the page fills the view)
    window.set_tool("zoomarea")
    item = canvas.pages[0]
    before = canvas.zoom()
    for kind, point in ((QEvent.Type.MouseButtonPress, QPointF(240, 380)), (QEvent.Type.MouseMove, QPointF(340, 410)),
                        (QEvent.Type.MouseButtonRelease, QPointF(340, 410))):
        pos = QPointF(canvas.mapFromScene(item.mapToScene(point)))
        buttons = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
        event = QMouseEvent(kind, pos, canvas.viewport().mapToGlobal(pos), Qt.MouseButton.LeftButton, buttons,
                            Qt.KeyboardModifier.NoModifier)
        {QEvent.Type.MouseButtonPress: canvas.mousePressEvent, QEvent.Type.MouseMove: canvas.mouseMoveEvent,
         QEvent.Type.MouseButtonRelease: canvas.mouseReleaseEvent}[kind](event)
    assert canvas.zoom() > before * 2
    centre = item.mapFromScene(canvas.mapToScene(canvas.viewport().rect().center()))
    assert abs(centre.x() - 290) < 10 and abs(centre.y() - 395) < 10
    window.set_mode("read")
    assert window.tool_actions["zoomarea"].isEnabled()
    # (la Lupa, Mayús+Z, en todos los modos: mientras el botón está pulsado, un círculo con la página más cerca)
    assert window.tool_actions["magnifier"].isEnabled()
    assert window.tool_actions["magnifier"].shortcut().toString() == "Shift+Z"
    window.set_tool("magnifier")
    pos = QPointF(canvas.mapFromScene(item.mapToScene(QPointF(262, 396))))  # (on "A short line")
    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove):
        event = QMouseEvent(kind, pos, canvas.viewport().mapToGlobal(pos), Qt.MouseButton.LeftButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        (canvas.mousePressEvent if kind == QEvent.Type.MouseButtonPress else canvas.mouseMoveEvent)(event)
    lens = canvas._lens
    assert lens is not None and lens.isVisible() and lens.geometry().center().x() - pos.x() < 2
    from py_pdftools.gui.magnifier import lens_image

    page, point = canvas.locate(pos.toPoint())
    image = lens_image(canvas, page, point)
    assert image is not None and image.width() >= 200
    dark = sum(1 for x in range(0, image.width(), 4) for y in range(0, image.height(), 4)
               if image.pixelColor(x, y).lightness() < 128)
    assert dark > 5  # (the text, drawn again, nearer)
    event = QMouseEvent(QEvent.Type.MouseButtonRelease, pos, canvas.viewport().mapToGlobal(pos),
                        Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    canvas.mouseReleaseEvent(event)
    assert not lens.isVisible()


def test_rotating_the_view(window, book):
    canvas = window.canvas
    item = canvas.pages[0]
    w, h = item.rect().width(), item.rect().height()
    window.a_turn_right.trigger()
    item = canvas.pages[0]
    shown = item.sceneBoundingRect()
    assert canvas.turn == 90 and abs(shown.width() - h) < 1 and abs(shown.height() - w) < 1
    assert canvas.pages[1].sceneBoundingRect().top() > shown.bottom()  # (one under the other, as before)
    # (a point of the page is still found where it shows: the canvas works on the page's own coordinates)
    from PySide6.QtCore import QPointF
    corner = item.mapToScene(QPointF(10, 10))
    page, point = canvas.locate(canvas.mapFromScene(corner))
    assert page.number == 0 and abs(point.x() - 10) < 2 and abs(point.y() - 10) < 2
    assert pymupdf.open(book)[0].rotation == 0  # (the file as it was)
    window.a_turn_left.trigger()
    window.a_turn_left.trigger()
    assert canvas.turn == 270
    assert window.open_path(book)  # (the same document: turned as it was left, see view_state)
    assert canvas.turn == 270
    window.a_turn_right.trigger()
    assert canvas.turn == 0


def test_reading_colours(window, monkeypatch):
    """The pages in view drawn in other colours (white on black...), not the file nor the thumbnails; kept
    for the next time."""
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QColorDialog

    from py_pdftools.gui import reading

    canvas = window.canvas

    def corner() -> QColor:  # (the colour of the page shown, near its corner, as drawn)
        canvas.render_page_now()
        return canvas.pages[window.page].pixmap.pixmap().toImage().pixelColor(3, 3)

    assert corner().lightness() > 240
    window.reading_actions["white"].trigger()
    assert reading.TINT[:2] == (0xFFFFFF, 0x000000) and corner().lightness() < 15
    assert window.reading_actions["white"].isChecked()
    window._thumbs.clear()
    window._draw_thumbnails()
    assert all(img.pixelColor(2, 2).lightness() > 240 for img in window._thumbs.values())  # (as they are)
    colours = iter([QColor("#ffff00"), QColor("#202060")])
    monkeypatch.setattr(QColorDialog, "getColor", staticmethod(lambda *a, **k: next(colours)))
    window.reading_actions["custom"].trigger()
    assert reading.TINT[:2] == (0xFFFF00, 0x202060) and corner().name() == "#202060"
    other = MainWindow()  # (the next time: as they were left)
    assert reading.TINT[:2] == (0xFFFF00, 0x202060) and other.reading_actions["custom"].isChecked()
    other.close()
    window.reading_actions[""].trigger()
    assert reading.TINT is None and corner().lightness() > 240


def test_full_screen_presentation(window, book, monkeypatch):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    from py_pdftools.gui import awake

    asked = []  # (the screen kept awake while it lasts: see gui/awake.py)
    monkeypatch.setattr(awake.sys, "platform", "linux")
    monkeypatch.setattr(awake, "_screensaver", lambda method, *args: asked.append(method) or 7)
    window.show_page(1)
    show = window.present()
    assert show.isFullScreen() and show.page == 1 and show.image is not None
    assert asked == ["Inhibit"]

    def key(k):
        show.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))

    key(Qt.Key.Key_Right)
    key(Qt.Key.Key_Space)
    assert show.page == 3
    key(Qt.Key.Key_Left)
    assert show.page == 2
    key(Qt.Key.Key_End)
    assert show.page == window.count - 1
    key(Qt.Key.Key_Home)
    key(Qt.Key.Key_B)  # (la pantalla en negro, como en Okular; otra tecla la devuelve, sin pasar la página)
    assert show.black
    key(Qt.Key.Key_Right)
    assert not show.black and show.page == 0
    # El zoom (Ctrl++, Ctrl+-, Ctrl+0, Ctrl y la rueda): con zoom, la rueda y un arrastre mueven la página
    def ctrl(k):
        show.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.ControlModifier))

    fitted = show.image.height()  # (a page standing, fitted by its height)
    ctrl(Qt.Key.Key_Plus)
    assert show.zoom > 1 and show.image.height() > fitted * 1.2
    ctrl(Qt.Key.Key_0)
    assert show.zoom == 1 and show.offset.y() == 0
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QMouseEvent, QWheelEvent

    def wheel(dy, mods):
        show.wheelEvent(QWheelEvent(QPointF(100, 100), QPointF(100, 100), QPoint(0, 0), QPoint(0, dy),
                                    Qt.MouseButton.NoButton, mods, Qt.ScrollPhase.NoScrollPhase, False))

    for _ in range(4):
        wheel(120, Qt.KeyboardModifier.ControlModifier)  # (about the pointer)
    assert show.zoom > 2 and show.page == 0
    top = show.offset.y()
    wheel(-240, Qt.KeyboardModifier.NoModifier)  # (zoomed in: the wheel moves the page, doesn't turn it)
    assert show.offset.y() < top and show.page == 0

    def mouse(kind, x, y, buttons):
        event = QMouseEvent(kind, QPointF(x, y), QPointF(x, y), Qt.MouseButton.LeftButton, buttons,
                            Qt.KeyboardModifier.NoModifier)
        {QEvent.Type.MouseButtonPress: show.mousePressEvent, QEvent.Type.MouseMove: show.mouseMoveEvent,
         QEvent.Type.MouseButtonRelease: show.mouseReleaseEvent}[kind](event)

    before = show.offset.y()
    mouse(QEvent.Type.MouseButtonPress, 200, 300, Qt.MouseButton.LeftButton)
    mouse(QEvent.Type.MouseMove, 200, 360, Qt.MouseButton.LeftButton)
    mouse(QEvent.Type.MouseButtonRelease, 200, 360, Qt.MouseButton.NoButton)
    assert show.offset.y() > before and show.page == 0  # (a drag: moved, not turned)
    mouse(QEvent.Type.MouseButtonPress, 200, 360, Qt.MouseButton.LeftButton)
    mouse(QEvent.Type.MouseButtonRelease, 200, 360, Qt.MouseButton.NoButton)
    assert show.page == 1 and show.zoom > 2  # (a click: the next page, still zoomed)
    key(Qt.Key.Key_Escape)
    assert not show.isVisible() and window.page == 1  # (the window, at the page reached)
    assert asked == ["Inhibit", "UnInhibit"]
    assert [k.toString() for k in window.a_present.shortcuts()] == ["F11"]  # (Ctrl+Shift+P: Find a command)


def test_f11_from_the_page_in_view_and_shift_f11_from_the_first(window, book, monkeypatch):
    """Through the actions, as the keys run them (an action passes its 'checked', which once made F11 begin at the
    first page)."""
    from py_pdftools.gui import awake

    monkeypatch.setattr(awake, "_screensaver", lambda method, *args: 7)
    window.show_page(2)
    window.a_present.trigger()
    assert window.presentation.page == 2
    window.presentation.close()
    window.show_page(2)
    window.a_present_start.trigger()
    assert window.presentation.page == 0
    assert [k.toString() for k in window.a_present_start.shortcuts()] == ["Shift+F11"]
    window.presentation.close()


def test_a_presentation_with_timed_pages(window, tmp_path):
    path = tmp_path / "slides.pdf"
    doc = pymupdf.open()
    for _ in range(3):
        page = doc.new_page()
        doc.xref_set_key(page.xref, "Dur", "2")
        doc.xref_set_key(page.xref, "Trans", "<</S/Fade/D 0.3>>")
    doc.save(path)
    assert window.open_path(path)
    show = window.present(0)
    assert show.timed.isActive() and show.timed.interval() == 2000
    show.timed.timeout.emit()  # (the time is up: the next page, fading in)
    assert show.page == 1 and show.previous is not None and show.fader.isActive()
    show.show_page(2)
    assert not show.timed.isActive()  # (the last page stays)
    show.close()


def test_tabs_and_a_split_view(window, book, tmp_path):
    from py_pdftools.gui import open_window
    from py_pdftools.gui.tabs import open_in_tab

    other = tmp_path / "other.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(other)
    window.show()
    second = open_in_tab(other, near=window)
    host = window.host
    assert host is not None and second.host is host and host.windows() == [window, second]
    assert window.is_open() and second.is_open()  # (open, though one tab is behind the other)
    assert host.sides[0].tabText(1) == "other.pdf" and host.windowTitle() == second.windowTitle()
    # The split view: the second document beside the first; again, back.
    second.a_split.trigger()
    assert host.sides[1].isVisibleTo(host) and host.side_of(second) is host.sides[1]
    assert not any(t.tabBarAutoHide() for t in host.sides)  # (split: each side's bar shown, with its menu)
    assert window.isVisible() and second.isVisible()  # (both in view)
    # Each window's shortcuts act only in it (no two actions take the same keys).
    from PySide6.QtCore import Qt
    assert second.a_next.shortcutContext() == Qt.ShortcutContext.WidgetWithChildrenShortcut
    second.a_split.trigger()
    assert not host.sides[1].isVisibleTo(host)
    # With the setting, documents opened go into tabs.
    from py_pdftools.core import config

    config.set("tabs", True)
    try:
        third = open_window(book)
    finally:
        config.set("tabs", False)
    assert third.host is host and len(host.windows()) == 3
    # A tab to a window of its own; one closed takes its tab with it.
    third.a_detach.trigger()
    assert third.host is None and third.isWindow() and third.isVisible() and len(host.windows()) == 2
    assert third.a_next.shortcutContext() == Qt.ShortcutContext.WindowShortcut
    third.close()
    # Okular's keys for tabs: Alt+Shift+N goes to tab N (9, the last); Ctrl+Shift+T reopens the last one closed.
    assert window.tab_actions[0].shortcut().toString() == "Alt+Shift+1"
    window.tab_actions[8].trigger()
    assert host.sides[0].currentWidget() is second
    window.tab_actions[0].trigger()
    assert host.sides[0].currentWidget() is window
    second.show_page(0)
    second.close()
    assert host.windows() == [window] and host.isVisible()
    assert window.a_reopen_tab.shortcut().toString() == "Ctrl+Shift+T"
    window.a_reopen_tab.trigger()
    again = host.windows()[-1]
    assert len(host.windows()) == 2 and again.path == other
    again.close()
    assert host.windows() == [window]
    # One tab left: its bar hidden, unless Settings > General > Show the tabbar says otherwise
    from py_pdftools.gui.tabs import apply_tab_bars

    config.set("lone_tab", False)  # (shown, at first)
    apply_tab_bars()
    assert host.sides[0].tabBarAutoHide() and not host.sides[0].tabBar().isVisible()
    config.set("lone_tab", True)
    apply_tab_bars()
    assert not host.sides[0].tabBarAutoHide() and host.sides[0].tabBar().isVisible()
    config.set("lone_tab", False)
    window.annotations = window.saved = []
    window.close()
    assert not host.isVisible()  # (the last tab closed: its window too)


@pytest.mark.skipif(sys.platform == "win32",
                    reason="Windows doesn't let another program replace a file open in the window")
def test_reloading_a_file_changed_on_disk(window, book, monkeypatch):
    import time

    from pathlib import Path

    from py_pdftools.annotate.annots import Annotation

    def change(pages: int):
        doc = pymupdf.open(book)
        for _ in range(pages):
            doc.new_page()
        doc.save(str(book) + ".new")
        doc.close()
        time.sleep(0.01)
        Path(str(book) + ".new").replace(book)  # (as many programs save: a new file in its place)

    window.show_page(3)
    change(1)
    # (the watcher tells the window; then, once the file has settled, it is read again)
    end = time.time() + 5
    while window.count != 7 and time.time() < end:
        QApplication.processEvents()
        time.sleep(0.02)
    assert window.count == 7 and window.page == 3  # (at the same place)
    # Its own saving is no change.
    window.annotations = [*window.annotations, Annotation("rect", 0, (50, 50, 100, 100))]
    assert window.save()
    assert not window.file_changed()
    # With something unsaved, it asks; said no, the change is not asked about again.
    window.annotations = [*window.annotations, Annotation("rect", 0, (150, 50, 200, 100))]
    asked = []
    monkeypatch.setattr(window, "ask_reload", lambda: asked.append(1) or False)
    change(1)
    assert not window.file_changed() and asked == [1] and window.count == 7
    assert not window.file_changed() and asked == [1]
    monkeypatch.setattr(window, "ask_reload", lambda: True)
    change(1)
    assert window.file_changed() and window.count == 9 and not window.is_modified()



@pytest.mark.skipif(sys.platform == "win32",
                    reason="Windows doesn't let another program replace a file open in the window")
def test_a_file_still_being_written(window, book):
    """A PDF caught half written (MuPDF opens it repaired, with no pages) is not shown: the document stays as it
    was, and it is read again once it is whole."""
    import time

    whole = book.read_bytes()
    time.sleep(0.01)
    # (el comienzo de un PDF que se escribe: aún sin páginas; MuPDF lo repara y lo abre vacío)
    book.write_bytes(b"%PDF-1.7\n1 0 obj\n<< /Producer (pdfTeX) >>\nendobj\n")
    assert pymupdf.open(book).page_count == 0
    window.show_page(2)
    assert not window.file_changed()
    assert window.count == 6 and window.page == 2 and window.canvas.doc.page_count == 6
    time.sleep(0.01)
    book.write_bytes(whole)  # (ya entero: cambia otra vez)
    assert window.file_changed() and window.count == 6 and window.page == 2

def test_the_details_of_a_page_on_hover(window, tmp_path, monkeypatch):
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QHelpEvent
    from PySide6.QtWidgets import QToolTip

    path = tmp_path / "sizes.pdf"
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)  # (A4)
    doc.new_page(width=792, height=612).set_rotation(90)  # (Letter, lying, turned in the file)
    doc.save(path)
    assert window.open_path(path)
    text = window.page_details(0)
    assert "Page 1 of 2" in text and "210 × 297 mm" in text and "A4" in text and "portrait" in text
    text = window.page_details(1)
    assert "Letter" in text and "portrait" in text and "Turned 90°" in text  # (as it shows: upright)
    window.show_page(0)
    count = window.a_page_number.createdWidgets()[0].findChild(QLabel, "count")
    assert "A4" in count.toolTip()
    shown = []
    monkeypatch.setattr(QToolTip, "showText", staticmethod(lambda pos, text, *a: shown.append(text)))
    rect = window.pages.visualItemRect(window.pages.item(1))
    event = QHelpEvent(QEvent.Type.ToolTip, rect.center(), window.pages.viewport().mapToGlobal(rect.center()))
    QApplication.sendEvent(window.pages.viewport(), event)
    assert shown and "Page 2 of 2" in shown[0]


def test_scrolling_with_space_the_middle_button_and_the_wheel(window):
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent
    from PySide6.QtWidgets import QGraphicsView

    canvas = window.canvas
    window.set_tool("select")
    # Space held: Hand for a moment.
    canvas.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier))
    assert canvas.mode == "hand" and canvas.dragMode() == QGraphicsView.DragMode.ScrollHandDrag
    canvas.keyReleaseEvent(QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier))
    assert canvas.mode == "select" and canvas.dragMode() == QGraphicsView.DragMode.NoDrag
    # The middle button: the pages run towards the pointer until the next click.
    window._fit("width")
    bar = canvas.verticalScrollBar()
    bar.setValue(0)

    def mouse(kind, x, y, button, buttons):
        pos = QPointF(x, y)
        return QMouseEvent(kind, pos, canvas.viewport().mapToGlobal(pos), button, buttons,
                           Qt.KeyboardModifier.NoModifier)

    canvas.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, 300, 200, Qt.MouseButton.MiddleButton,
                                 Qt.MouseButton.MiddleButton))
    canvas.mouseReleaseEvent(mouse(QEvent.Type.MouseButtonRelease, 300, 200, Qt.MouseButton.MiddleButton,
                                   Qt.MouseButton.NoButton))
    canvas.mouseMoveEvent(mouse(QEvent.Type.MouseMove, 300, 320, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton))
    for _ in range(5):
        canvas._auto_step()
    assert bar.value() > 50
    canvas.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, 300, 320, Qt.MouseButton.LeftButton,
                                 Qt.MouseButton.LeftButton))
    assert canvas._auto_origin is None and not canvas._auto_timer.isActive()
    # One page at a time, two side by side: the wheel past the end goes on a pair.
    window.a_spread.setChecked(True)
    window.a_continuous.setChecked(False)
    window.show_page(0)
    bar.setValue(bar.maximum())
    wheel = QWheelEvent(QPointF(300, 300), QPointF(300, 300), QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    canvas.wheelEvent(wheel)
    assert window.page == 2
    window.a_continuous.setChecked(True)
    window.a_spread.setChecked(False)


def test_a_touchpad_scrolls_as_far_as_the_fingers(window):
    """A touchpad (pixels, not turns of a wheel) scrolls exactly as far as the fingers moved, in even steps, both
    ways: Qt scrolled it by its angle, three times as far and in uneven jumps."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent

    canvas = window.canvas
    bar = canvas.verticalScrollBar()
    bar.setValue(0)
    seen = []
    for _ in range(6):
        canvas.wheelEvent(QWheelEvent(QPointF(200, 200), QPointF(200, 200), QPoint(0, -4), QPoint(0, -12),
                                      Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                      Qt.ScrollPhase.ScrollUpdate, False))
        seen.append(bar.value())
    assert seen == [4, 8, 12, 16, 20, 24]
    canvas.wheelEvent(QWheelEvent(QPointF(200, 200), QPointF(200, 200), QPoint(0, 10), QPoint(0, 30),
                                  Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                  Qt.ScrollPhase.ScrollUpdate, False))
    assert bar.value() == 14


def test_the_speed_of_scrolling_is_a_setting(window):
    """Settings > Scrolling: the speed of the wheel and of the touchpad (per cent of the usual scroll), and how
    long a turn of the wheel glides; the wheel keeps its speed without the animation too."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent

    from py_pdftools.gui import performance, scrolling

    canvas = window.canvas
    bar = canvas.verticalScrollBar()

    def wheel(angle, pixels=QPoint()):
        canvas.wheelEvent(QWheelEvent(QPointF(200, 200), QPointF(200, 200), pixels, QPoint(0, angle),
                                      Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                      Qt.ScrollPhase.ScrollUpdate if not pixels.isNull() else
                                      Qt.ScrollPhase.NoScrollPhase, False))

    usual = dict(performance.settings())
    try:
        performance.apply({**usual, "smooth_wheel": False, "wheel_speed": 100})
        bar.setValue(0)
        wheel(-120)
        one = bar.value()
        performance.apply({**usual, "smooth_wheel": False, "wheel_speed": 200})
        bar.setValue(0)
        wheel(-120)
        assert one > 0 and abs(bar.value() - 2 * one) <= 1
        performance.apply({**usual, "touchpad_speed": 50})
        bar.setValue(0)
        for _ in range(4):
            wheel(-12, QPoint(0, -4))
        assert bar.value() == 8  # (half the fingers' 16 pixels)
        performance.apply({**usual, "glide_ms": 300})
        assert scrolling.SCROLL_MS == 300
    finally:
        performance.apply(usual)


def _turn(canvas, angle=0, pixels=None, phase=None):
    """A wheel event on CANVAS: a notch of ANGLE, or the touchpad's PIXELS (vertical), in PHASE."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent

    if phase is None:
        phase = Qt.ScrollPhase.ScrollUpdate if pixels else Qt.ScrollPhase.NoScrollPhase
    canvas.wheelEvent(QWheelEvent(QPointF(200, 200), QPointF(200, 200), QPoint(0, pixels or 0), QPoint(0, angle),
                                  Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, phase, False))


def test_the_wheel_speeds_up_when_turned_fast(window, monkeypatch):
    """Settings > Scrolling, Speed up when turned fast: quick notches go farther and farther, up to the factor
    chosen; slow ones (or with it off) go as far as ever."""
    from py_pdftools.gui import scrolling

    monkeypatch.setattr(scrolling, "GLIDE", False)
    canvas, bar = window.canvas, window.canvas.verticalScrollBar()
    canvas.set_zoom(3.0)

    def steps(n):
        out = []
        for _ in range(n):
            before = bar.value()
            _turn(canvas, -120)
            out.append(bar.value() - before)
        return out

    bar.setValue(0)
    plain = steps(8)
    assert len(set(plain)) == 1 and plain[0] > 0  # (off: every notch the same)
    monkeypatch.setattr(scrolling, "ACCELERATION", scrolling.ACCELERATIONS["more"])
    canvas._notch_at = 0.0
    bar.setValue(0)
    fast = steps(8)
    assert fast[0] == plain[0]  # (the first notch, as ever)
    assert fast == sorted(fast) and abs(fast[-1] - 4 * plain[0]) <= 1  # (growing, up to four times)
    canvas._notch_at = 0.0  # (a pause: the next notch is slow again)
    assert steps(1) == [plain[0]]


def test_the_wheel_on_wayland_goes_at_its_own_speed(window, monkeypatch):
    """On Wayland a notch of the mouse wheel carries pixels too (the desktop's 15 or so), with no phase: it is
    still the wheel, at the wheel's speed, and not the touchpad. A touchpad's pixels come with a phase, or from
    the system."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent

    from py_pdftools.gui import scrolling

    monkeypatch.setattr(scrolling, "GLIDE", False)
    canvas, bar = window.canvas, window.canvas.verticalScrollBar()
    canvas.set_zoom(3.0)

    def notch(phase=Qt.ScrollPhase.NoScrollPhase, source=Qt.MouseEventSource.MouseEventNotSynthesized):
        return QWheelEvent(QPointF(200, 200), QPointF(200, 200), QPoint(0, -15), QPoint(0, -120),
                           Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, phase, False, source)

    assert not canvas.from_touchpad(notch())
    assert canvas.from_touchpad(notch(Qt.ScrollPhase.ScrollUpdate))
    assert canvas.from_touchpad(notch(source=Qt.MouseEventSource.MouseEventSynthesizedBySystem))
    bar.setValue(0)
    canvas.wheelEvent(notch())
    one = bar.value()
    assert one == bar.singleStep() * QApplication.wheelScrollLines()  # (the wheel's step, not the 15 pixels)
    monkeypatch.setattr(scrolling, "WHEEL_SPEED", 3.0)
    bar.setValue(0)
    canvas.wheelEvent(notch())
    assert abs(bar.value() - 3 * one) <= 1
    monkeypatch.setattr(scrolling, "TOUCHPAD_SPEED", 2.0)  # (the touchpad's own speed: its pixels, twice)
    bar.setValue(0)
    canvas.wheelEvent(notch(Qt.ScrollPhase.ScrollUpdate))
    assert bar.value() == 30


def test_a_wheel_of_high_resolution_speeds_up_by_its_turn(window, monkeypatch):
    """A wheel of high resolution sends a notch in several pieces: they count as one notch for the
    acceleration, so turning it slowly doesn't speed it up."""
    from py_pdftools.gui import scrolling

    monkeypatch.setattr(scrolling, "GLIDE", False)
    monkeypatch.setattr(scrolling, "ACCELERATION", 4.0)
    canvas = window.canvas
    canvas._notch_at = 0.0
    assert canvas._speeding(-30) == 1.0
    for _ in range(3):
        canvas._speeding(-30)  # (the rest of the same notch)
    assert abs(canvas._notches - 0.75) < 1e-9
    assert canvas._speeding(-30) == 1 + 3 * 1 / scrolling.FAST_NOTCHES  # (a whole notch quickly: one step up)


def test_the_touchpad_keeps_going_after_the_fingers(window, monkeypatch):
    """Settings > Scrolling, inertia: when the fingers leave the touchpad after a quick stroke, the pages go on,
    slowing down, until they stop; fingers down again stop them; with it off, they stop with the fingers."""
    import time

    from PySide6.QtCore import QVariantAnimation, Qt

    from py_pdftools.gui import scrolling

    canvas, bar = window.canvas, window.canvas.verticalScrollBar()
    canvas.set_zoom(3.0)

    def stroke():
        bar.setValue(0)
        _turn(canvas, phase=Qt.ScrollPhase.ScrollBegin)
        for _ in range(5):
            _turn(canvas, -24, pixels=-20)
            time.sleep(0.01)
        fingers = bar.value()
        _turn(canvas, phase=Qt.ScrollPhase.ScrollEnd)
        return fingers

    monkeypatch.setattr(scrolling, "INERTIA", False)
    fingers = stroke()
    assert fingers == 100 and not canvas._fling.isActive()
    monkeypatch.setattr(scrolling, "INERTIA", True)
    stroke()
    assert canvas._fling.isActive()
    end = time.monotonic() + 5
    while canvas._fling.isActive() and time.monotonic() < end:
        QApplication.processEvents()
    assert not canvas._fling.isActive() and bar.value() > fingers + 100  # (on, and then it stopped)
    stroke()
    _turn(canvas, phase=Qt.ScrollPhase.ScrollBegin)  # (fingers down again)
    assert not canvas._fling.isActive()
    # (a slow stroke: no glide after it)
    bar.setValue(0)
    _turn(canvas, -24, pixels=-1)
    time.sleep(0.05)
    _turn(canvas, -24, pixels=-1)
    _turn(canvas, phase=Qt.ScrollPhase.ScrollEnd)
    assert not canvas._fling.isActive()
    assert canvas._scroll_anim.state() != QVariantAnimation.State.Running


def test_the_wheel_speed_with_one_page_at_a_time(window, monkeypatch):
    """One page at a time, the wheel inside the page goes at the speed of the settings too, and past its end
    to the next page."""
    from py_pdftools.gui import scrolling

    monkeypatch.setattr(scrolling, "GLIDE", False)
    window.set_continuous(False)
    canvas, bar = window.canvas, window.canvas.verticalScrollBar()
    canvas.set_zoom(3.0)
    bar.setValue(0)
    _turn(canvas, -120)
    one = bar.value()
    monkeypatch.setattr(scrolling, "WHEEL_SPEED", 2.0)
    bar.setValue(0)
    _turn(canvas, -120)
    assert one > 0 and abs(bar.value() - 2 * one) <= 1
    page = window.page
    bar.setValue(bar.maximum())
    _turn(canvas, -120)
    assert window.page == page + 1


def test_the_page_of_scrolling_in_the_settings(window, tmp_path, monkeypatch):
    """Settings > Scrolling holds the wheel, the touchpad and the overlap; OK puts them in effect and keeps them.
    Someone who had turned off the old box for zooming and the wheel keeps the wheel without a glide."""
    from py_pdftools.core import config
    from py_pdftools.gui import performance, scrolling
    from py_pdftools.gui.prefs import SettingsDialog

    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config.toml"))
    config.set("smooth", False)
    assert performance.settings()["smooth_wheel"] is False
    config.set("smooth", True)
    d = SettingsDialog(window.prefs, window)
    names = [d.pages_tabs.tabText(i).replace("&", "") for i in range(d.pages_tabs.count())]
    assert names[names.index("Documents") + 1] == "Scrolling"
    page = d.pages_tabs.widget(names.index("Scrolling"))
    for w in (d.wheel_speed, d.wheel_accel, d.smooth_wheel, d.glide_ms, d.touchpad_speed, d.touchpad_inertia,
              d.overlap):
        assert page.isAncestorOf(w)
    d.wheel_speed.setValue(250)
    d.wheel_accel.setCurrentIndex(d.wheel_accel.findData("some"))
    d.smooth_wheel.setChecked(False)
    assert not d.glide_ms.isEnabled()
    d.touchpad_inertia.setChecked(True)
    d.overlap.setValue(25)
    assert d.apply()
    assert (scrolling.WHEEL_SPEED, scrolling.ACCELERATION, scrolling.GLIDE, scrolling.INERTIA) == (2.5, 2.0, False, True)
    assert scrolling.SMOOTH  # (the zoom still animated)
    assert (config.get("wheel_speed"), config.get("wheel_accel"), config.get("smooth_wheel"),
            config.get("touchpad_inertia"), config.get("overlap")) == (250, "some", False, True, 25)
    # (back as at first: Reset this page)
    assert d.reset_page(names.index("Scrolling"), ask=False)
    assert (d.wheel_speed.value(), d.wheel_accel.currentData(), d.smooth_wheel.isChecked(),
            d.touchpad_inertia.isChecked(), d.overlap.value()) == (100, "off", True, False, 10)
    d.deleteLater()


def test_hiding_the_gaps_between_pages(window):
    canvas = window.canvas
    p = canvas.pages
    assert p[1].sceneBoundingRect().top() - p[0].sceneBoundingRect().bottom() == 12
    window.a_gaps.setChecked(False)
    p = canvas.pages
    assert p[1].sceneBoundingRect().top() == p[0].sceneBoundingRect().bottom()
    assert window.settings.value("gaps") == "false"
    other = MainWindow()  # (the next time, as it was left)
    assert other.canvas.gap == 0 and not other.a_gaps.isChecked()
    other.close()
    window.a_gaps.setChecked(True)
    assert canvas.pages[1].sceneBoundingRect().top() - canvas.pages[0].sceneBoundingRect().bottom() == 12


def test_the_page_navigation_bar(window):
    """The toolbar Page navigation (gui/pagebar.py): First, Previous, the box of the page, Next, Last, at the
    top of the window, after Navigation; the box takes a number, shows the page in view and how many there are; the bar can
    be customized as the others; Impose, which has no pages to move through, hides it."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel, QLineEdit, QToolBar

    bar = window.findChild(QToolBar, "pagenav")
    assert bar is not None and bar.isVisible()
    # (in the row of the toolbars of every mode, between Navigation and Zoom)
    assert window.toolBarArea(bar) == Qt.ToolBarArea.TopToolBarArea
    row = [b.objectName() for b in window.common_bars]
    assert row.index("navigation") + 1 == row.index("pagenav") == row.index("zoom") - 1
    assert window.bar_ids(bar) == ["a_first", "a_prev", "a_page_number", "a_next", "a_last"]
    # (and they are not also on the toolbar Navigation, which keeps the history; the tools are in Mouse tools)
    navigation = window.findChild(QToolBar, "navigation")
    assert window.bar_ids(navigation) == ["a_back", "a_forward"]
    box, count = bar.findChild(QLineEdit, "page"), bar.findChild(QLabel, "count")
    assert box.text() == "1" and count.text() == "of 6"
    window.a_last.trigger()
    QApplication.processEvents()
    assert window.page == 5 and box.text() == "6"
    box.setText("3")
    box.returnPressed.emit()
    QApplication.processEvents()
    assert window.page == 2 and box.text() == "3"
    window.a_first.trigger()
    QApplication.processEvents()
    assert window.page == 0 and box.text() == "1"
    # Editable: the box can go on another toolbar too, with a box of its own that follows the page
    window.apply_toolbar_layout({"bars": {"zoom": ["a_fit", "a_page_number"]}, "custom": []}, keep=False)
    other = window.findChild(QToolBar, "zoom").findChild(QLineEdit, "page")
    assert other is not None and other is not box and other.text() == "1"
    window.a_next.trigger()
    QApplication.processEvents()
    assert other.text() == box.text() == "2"
    window.apply_toolbar_layout({"bars": {}, "custom": []}, keep=False)
    window.set_mode("impose")
    assert not bar.isVisible()
    window.set_mode("read")
    assert bar.isVisible()


def test_ocr_from_the_thumbnails_in_every_mode(window, monkeypatch):
    """The right click on the thumbnails offers to read the pages chosen (OCR) in every mode, not only in OCR,
    whose own action is turned off while another mode is on."""
    from py_pdftools.annotate import ocr

    monkeypatch.setattr(ocr, "available", lambda: True)
    shown = []
    monkeypatch.setattr(window, "show_menu", lambda menu, pos: shown.append(menu))
    for mode in ("read", "annotate", "ocr"):
        window.set_mode(mode)
        rect = window.pages.visualItemRect(window.pages.item(0))
        window.thumbs_menu(rect.center())
        item = next(a for a in shown[-1].actions() if "(OCR)" in a.text())
        assert item.isEnabled(), mode
    monkeypatch.setattr(ocr, "available", lambda: False)
    window.thumbs_menu(window.pages.visualItemRect(window.pages.item(0)).center())
    assert not next(a for a in shown[-1].actions() if "(OCR)" in a.text()).isEnabled()


def test_extracted_pages_open_in_a_new_tab(window, tmp_path, monkeypatch):
    """Extract to a new PDF writes the pages chosen as a new file, and opens it in a tab beside the document."""
    from PySide6.QtWidgets import QFileDialog

    from py_pdftools.gui import paging

    target = tmp_path / "part.pdf"
    monkeypatch.setattr(paging, "ask_arrange", lambda *a, **k: [2, 3])
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(target), "")))
    window.show()
    assert window.arrange_dialog("extract", [2, 3])
    assert pymupdf.open(target).page_count == 2
    host = window.host
    assert host is not None and len(host.windows()) == 2
    new = host.windows()[1]
    assert new.path == target and host.current() is new
    new.close()


def test_the_thumbnails_are_in_the_middle_of_their_panel(window):
    window.show_thumbnails(True)
    window.splitter.setSizes([400, 700]) if hasattr(window, "splitter") else None
    window.thumbs_box.grab()  # (shown: the list gets its width, and lays its cells out again)
    QApplication.processEvents()
    from PySide6.QtWidgets import QListView

    view = window.pages.viewport().width()
    columns = view // (window.thumb.width() + 28)
    assert columns > 1  # (wide: several columns, by rows)
    assert window.pages.flow() == QListView.Flow.LeftToRight and window.pages.isWrapping()
    first, second = (window.pages.visualItemRect(window.pages.item(k)) for k in (0, 1))
    assert first.width() == view // columns and second.left() == first.right() + 1 and second.top() == first.top()
    # Narrow: one column, each cell as wide as the panel, the thumbnail in its middle
    window.pages.setFixedWidth(window.thumb.width() + 60)
    window.thumbs_box.grab()
    QApplication.processEvents()
    view = window.pages.viewport().width()
    cell = window.pages.visualItemRect(window.pages.item(1))
    assert window.pages.flow() == QListView.Flow.TopToBottom
    assert cell.width() == view and abs(cell.center().x() - view / 2) <= 1


def test_f5_is_preview_in_impose_and_the_bookmarks_elsewhere(window):
    window.a_outline.trigger()
    assert window.outline_dock.isVisibleTo(window)
    window.set_mode("impose")
    assert not window.a_outline.isEnabled() and not window.outline_dock.isVisibleTo(window)
    window.set_mode("read")
    assert window.a_outline.isEnabled() and window.outline_dock.isVisibleTo(window)


def test_left_and_right_turn_the_pages(window):
    """In the view of the pages, Left goes to the previous page and Right to the next (a pair, with two side
    by side); zoomed in wider than the view, they scroll sideways; with annotations chosen, they move them."""
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    canvas = window.canvas

    def press(key, modifiers=Qt.KeyboardModifier.NoModifier):
        canvas.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, modifiers))

    window.show()
    window._fit("page")
    window.show_page(1)
    press(Qt.Key.Key_Right)
    assert window.page == 2
    press(Qt.Key.Key_Left)
    press(Qt.Key.Key_Left)
    assert window.page == 0
    press(Qt.Key.Key_Left)  # (the first page: it stays)
    assert window.page == 0
    press(Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)  # (with a modifier: not a page)
    assert window.page == 0
    window.a_spread.setChecked(True)
    window._fit("page")
    window.show_page(0)
    press(Qt.Key.Key_Right)
    assert window.page == 2  # (a pair at a time)
    window.a_spread.setChecked(False)
    canvas.set_zoom(4.0)
    bar = canvas.horizontalScrollBar()
    assert bar.maximum() > 0
    bar.setValue(0)
    page = window.page
    press(Qt.Key.Key_Right)
    assert window.page == page and bar.value() > 0  # (scrolled sideways)


def test_floating_parts_go_with_their_tab(book, tmp_path, monkeypatch):
    """A panel (or a toolbar) dragged out of a window that is a tab is hidden with it: when another tab comes
    to the front, and when the window of tabs is closed (they stayed on the screen, each with its icon in
    the taskbar); it comes back with its tab."""
    from py_pdftools.gui.tabs import open_in_tab

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    other = tmp_path / "other.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(other)
    # Ventanas que solo han sido pestañas: una mostrada antes como ventana propia (la del fixture) y luego
    # metida en una pestaña hacía que la pantalla offscreen de las pruebas se rompiera al terminar Python,
    # después de pasar todas (GitHub, Copr).
    window = open_in_tab(book)
    window.ask_recover = lambda when: False
    window.set_mode("ocr")
    second = open_in_tab(other, near=window)
    host = window.host
    host.show_window(window)
    QApplication.processEvents()
    dock = next(d for d in window.findChildren(QDockWidget) if d.objectName() == "ocr")
    dock.setFloating(True)
    dock.show()
    QApplication.processEvents()
    assert dock.isVisible() and dock in window.floating_parts()
    host.show_window(second)  # (the other tab in front)
    QApplication.processEvents()
    assert not dock.isVisible()
    host.show_window(window)
    QApplication.processEvents()
    assert dock.isVisible() and dock.isFloating()
    window.annotations = window.saved = []
    second.annotations = second.saved = []
    host.close()
    QApplication.processEvents()
    assert not dock.isVisible()
    assert not [w for w in QApplication.topLevelWidgets() if w.isVisible() and w.parent() is window]
    dock.setFloating(False)
    QApplication.processEvents()


def test_several_bookmarks_at_once(window):
    """Several bookmarks chosen at once: in a row (Shift+click), apart (Ctrl+click) or all (Ctrl+A in the tree,
    not the window's Select all); deleted, moved and styled together, and still chosen after a change."""
    from PySide6.QtCore import QItemSelectionModel, Qt
    from PySide6.QtTest import QTest

    tree = window.outline_tree
    window.show()
    for n in (3, 4, 5):
        window.show_page(n)
        assert window.add_bookmark(f"Mark {n}")
    items = dict((i.text(0), i) for _, i in window._outline_items())
    assert tree.selectionMode() == tree.SelectionMode.ExtendedSelection
    # (apart: Ctrl+click on two)
    tree.clearSelection()
    for name in ("Mark 3", "Mark 5"):
        tree.setCurrentItem(items[name], 0, QItemSelectionModel.SelectionFlag.Select)
    assert [i.text(0) for i in window.selected_bookmarks()] == ["Mark 3", "Mark 5"]
    assert window.style_bookmark("bold")
    full = {e[1]: e[3] for e in window.doc.get_toc(simple=False)}
    assert full["Mark 3"].get("bold") and full["Mark 5"].get("bold") and not full["Mark 4"].get("bold")
    assert [i.text(0) for i in window.selected_bookmarks()] == ["Mark 3", "Mark 5"]  # (still chosen)
    # Movidos juntos: suben un lugar cada uno, en su orden
    before = [t for _, t in titles(window)]
    assert window.move_bookmark("up")
    after = [t for _, t in titles(window)]
    assert after.index("Mark 3") == before.index("Mark 3") - 1 and after.index("Mark 5") == before.index("Mark 5") - 1
    assert window.delete_bookmark()
    left = [t for _, t in titles(window)]
    assert "Mark 3" not in left and "Mark 5" not in left and "Mark 4" in left
    # Todos: Ctrl+A en el árbol
    tree.setFocus()
    QTest.keyClick(tree, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    assert len(window.selected_bookmarks()) == len(window._outline_items())
    window.select_all_bookmarks()
    assert len(tree.selectedItems()) == len(window._outline_items())


def test_bookmark_keys_as_in_okular(window, monkeypatch):
    """Ctrl+B añade un marcador del lugar visible; Siguiente y Anterior van por los marcadores en el orden de
    las páginas."""
    assert window.a_add_bookmark.shortcut().toString() == "Ctrl+B"
    window.show_page(0)
    visited = []
    for _ in range(10):  # (con un límite: un error aquí no debe colgar las pruebas)
        if not window.go_bookmark(1):
            break
        visited.append(window.page)
    assert visited[-2:] == [1, 3] and not window.go_bookmark(1)
    assert window.go_bookmark(-1) and window.page == 1
    # En el panel, no en un diálogo: el panel se abre con el nuevo, su título listo para escribir
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLineEdit

    window.show()
    window.show_page(5)
    window.a_add_bookmark.trigger()
    QApplication.processEvents()
    tree = window.outline_tree
    assert window.outline_dock.isVisible() and tree.state() == tree.State.EditingState
    field = tree.findChild(QLineEdit)
    field.setText("Here")
    QTest.keyClick(field, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert (1, "Here") in titles(window) or (2, "Here") in titles(window)
    # Escape: se queda con el título propuesto, el de la página
    window.show_page(2)
    window.a_add_bookmark.trigger()
    QApplication.processEvents()
    QTest.keyClick(tree.findChild(QLineEdit), Qt.Key.Key_Escape)
    QApplication.processEvents()
    QApplication.processEvents()
    assert any(title == "Page 3" for _, title in titles(window))


def test_trimmed_margins(tmp_path, monkeypatch):
    """Ver > Disposición de página > Recortar los márgenes, como en Okular: cada página muestra solo su parte
    con tinta, la misma para todas las de su tamaño; el texto sigue donde estaba, y la opción se recuerda."""
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "margins.pdf"
    doc = pymupdf.open()
    for i in range(4):
        page = doc.new_page()  # (595 x 842)
        page.insert_textbox(pymupdf.Rect(150, 200, 450, 600), f"Page {i + 1} " * 60, fontsize=11)
    doc.new_page()  # (a blank page: it doesn't widen the part shown)
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(1000, 800)
    w.show()
    try:
        assert w.open_path(path)
        canvas = w.canvas
        w.a_fit_width.trigger()
        before = canvas.zoom()
        w.a_trim.trigger()
        assert canvas.trim
        part = canvas.trim_rect(0)
        assert 130 < part.left() < 160 and part.right() < 470 and part.top() > 180 and part.bottom() < 620
        item = canvas.pages[1]
        assert item.rect() == canvas.trim_rect(1) == part and item.full.width() > 590
        assert canvas.zoom() > before * 1.5  # (fit to the width: the text larger)
        # (a point of the page is still where it was on it: a click there finds the same place)
        at = item.mapToScene(QPointF(300, 250))
        found, point = canvas.locate(canvas.mapFromScene(at))
        assert found is item and abs(point.x() - 300) < 2 and abs(point.y() - 250) < 2
        assert w.settings.value("trim") == "true"
        w.a_trim.trigger()
        assert canvas.pages[1].rect().width() > 590
    finally:
        w.drop_work()
        w.close()


def test_a_change_of_the_document_stays_at_the_page(tmp_path, monkeypatch):
    """After a change of the document itself, the page shown is the same: the list of thumbnails, made again,
    no longer takes the window to another page (from the 40th to the 19th, before)."""
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "long.pdf"
    doc = pymupdf.open()
    for i in range(80):
        doc.new_page(width=460, height=700).insert_text((50, 50), f"P{i + 1}")
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(1400, 1000)
    w.show()
    try:
        assert w.open_path(path)
        w.canvas.set_zoom(0.6)
        w.show_page(40)
        QApplication.processEvents()
        assert w.edit_document(lambda d: d.set_page_labels([{"startpage": 0, "prefix": "A-", "style": "D"}]))
        for _ in range(20):
            QApplication.processEvents()
        assert w.page == 40 and w.canvas.page == 40 and 40 in w.canvas.visible_pages(0)
        assert w.pages.currentRow() == 40
    finally:
        w.drop_work()
        w.close()


def test_down_a_screen(window, monkeypatch):
    """Down a screen and Up a screen (Shift+Page Down, Shift+Page Up): the height of the view less the
    overlap of the settings; one page at a time, past the end of a page, the next one; Page Down is still
    the next page."""
    from py_pdftools.core import config
    from py_pdftools.gui import scrolling

    monkeypatch.setattr(scrolling, "GLIDE", False)
    c, bar = window.canvas, window.canvas.verticalScrollBar()
    window.canvas.set_zoom(2.0)
    QApplication.processEvents()
    height = c.viewport().height()
    bar.setValue(0)
    config.set("overlap", 20)
    window.a_screen_down.trigger()
    assert abs(bar.value() - round(height * 0.8)) <= 1
    window.a_screen_up.trigger()
    assert bar.value() == 0
    assert c.scroll_screen(True, overlap=0) and abs(bar.value() - height) <= 1
    assert c.scroll_screen(False, overlap=0) and bar.value() == 0
    assert not c.scroll_screen(False)  # (at the top already)
    assert [s.toString() for s in window.a_screen_down.shortcuts()] == ["Shift+PgDown"]
    assert [s.toString() for s in window.a_next.shortcuts()] == ["PgDown"]
    # Una página a la vez: al final de la primera, la segunda desde arriba
    window.set_continuous(False)
    QApplication.processEvents()
    window.show_page(0)
    bar.setValue(bar.maximum())
    assert c.scroll_screen(True) and window.page == 1 and bar.value() == bar.minimum()
    assert c.scroll_screen(False) and window.page == 0 and bar.value() == bar.maximum()


def test_the_overlap_in_the_settings(window):
    from py_pdftools.core import config
    from py_pdftools.gui.prefs import SettingsDialog

    d = SettingsDialog(window.prefs, window)
    assert d.overlap.value() == 10  # (the default)
    d.overlap.setValue(25)
    d.apply()
    assert config.get("overlap") == 25
    d.deleteLater()


def test_halfway(window):
    """Halfway on and back (Ctrl+J, Ctrl+K), as Zathura's bisect: the page in the middle of what is left,
    between the page shown and the last place jumped from, or the whole document."""
    window.reset_history()
    window.show_page(0)
    assert window.halfway(True) and window.page == 3  # (0..5: halfway)
    assert window.halfway(True) and window.page == 4  # (3..5)
    assert window.halfway(False) and window.page == 3  # (3..4)
    assert window.halfway(True) and window.page == 4
    assert not window.halfway(True)  # (nothing left between 4 and 4)
    # Después de un salto, el intervalo va de aquí al lugar del que se saltó
    window.reset_history()
    window.show_page(0)
    window.go_place(5)
    assert window.halfway(False) and window.page == 2  # (0..5, from 5 back)
    assert window.halfway(True) and window.page == 4  # (2..5)
    window.history_step(True)  # (Previous view: back to where the search began)
    assert window.page == 5
    assert [s.toString() for s in window.a_halfway_on.shortcuts()] == ["Ctrl+J"]
    assert [s.toString() for s in window.a_halfway_back.shortcuts()] == ["Ctrl+K"]


def test_find_in_this_chapter(window):
    """Find > Where: This chapter: the pages of the bookmark of the first level that the page shown is in."""
    from py_pdftools.gui.finder import chapter_of

    toc = [[1, "One", 1], [2, "One, a", 2], [1, "Two", 4], [1, "Two again", 4], [1, "Bad", 99]]
    assert chapter_of(toc, 0, 6) == ("One", 0, 2) and chapter_of(toc, 2, 6) == ("One", 0, 2)
    assert chapter_of(toc, 5, 6) == ("Two again", 3, 5)
    assert chapter_of([[1, "Late", 3]], 0, 6) is None and chapter_of([], 0, 6) is None
    window.show_page(4)
    window.find_dialog("Page")
    finder = window.finder
    finder.scope.setCurrentIndex(finder.scope.findData("chapter"))
    assert finder.scope.currentText() == "This chapter: Chapter 2"
    finder.search()
    assert sorted({m.page for m in finder.matches}) == [3, 4, 5]
    finder.close()
    # Sin marcadores, la opción está apagada
    window.doc.set_toc([])
    window.find_dialog("Page")
    index = finder.scope.findData("chapter")
    assert not finder.scope.model().item(index).isEnabled() and finder.scope.currentData() == "all"
    finder.close()


def test_the_marked_place(window, book):
    """Mark this place (Ctrl+M) and Go to the mark (Ctrl+Alt+M), as Skim's Mark page: one place in each
    document, kept when it is closed; going to it again goes back to where one was."""
    assert not window.go_mark()  # (nothing marked yet)
    window.go_place(2, 100)
    window.a_mark_place.trigger()
    mark = window.marked_place()
    assert mark is not None and mark[0] == 2
    window.show_page(5)
    window.a_go_mark.trigger()
    assert abs(window._place()[1] - window.marked_place()[1]) < 1  # (exactly where it was marked)
    assert window.page == 2
    window.a_go_mark.trigger()  # (again: back where it was)
    assert window.page == 5
    window.a_go_mark.trigger()
    assert window.page == 2
    # La marca se guarda: el documento abierto otra vez la tiene
    window.show_page(0)
    assert window.open_path(book)
    assert window.marked_place() is not None and window.marked_place()[0] == 2
    assert [s.toString() for s in window.a_go_mark.shortcuts()] == ["Ctrl+Alt+M"]


def test_previous_view_comes_back_to_the_same_height(window):
    """Going back to a place shows it as it was, not a gap between the pages higher each time."""
    window.go_place(3, 200)
    before = window._place()
    window.go_place(0)
    window.history_step(True)
    after = window._place()
    assert after[0] == before[0] and abs(after[1] - before[1]) < 1


def test_near_one_another(tmp_path):
    """Find > Near one another, within N words (as calibre's 'near'): the words in any order, the place from
    the first to the last."""
    from py_pdftools.annotate.search import find_text

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "arma virumque cano Troiae qui primus ab oris", fontsize=11)
    page.insert_text((72, 100), "Italiam fato profugus Laviniaque venit litora cano arma", fontsize=11)
    found = find_text(doc, "cano arma", near=3)
    assert [m.text for m in found] == ["arma virumque cano", "cano arma"]
    assert len(find_text(doc, "arma oris", near=3)) == 0 and len(find_text(doc, "arma oris", near=8)) == 1
    # Sin cerca, la frase tal cual; con una palabra, como siempre
    assert [m.text for m in find_text(doc, "cano arma")] == ["cano arma"]
    assert len(find_text(doc, "cano", near=3)) == 2
    two_lines = find_text(doc, "oris italiam", near=2)  # (across a line: a rectangle for each)
    assert len(two_lines) == 1 and len(two_lines[0].rects) == 2


def test_near_in_the_dialog(window):
    window.find_dialog("Page 6")
    finder = window.finder
    assert not finder.near_words.isEnabled()
    finder.near.setChecked(True)
    finder.regex.setChecked(True)
    assert not finder.near.isEnabled() and not finder.near_words.isEnabled()
    finder.regex.setChecked(False)
    finder.query.setText("6 Page")
    finder.search()
    assert [m.page for m in finder.matches] == [5]
    finder.near.setChecked(False)
    finder.close()


def test_each_document_keeps_its_layout(window, book, tmp_path):
    """A document opens with its pages laid out as it was left (continuous, two pages, trimmed, turned),
    as Evince keeps them; another, without its own, as the menu View last left them."""
    other = tmp_path / "other.pdf"
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page()
    doc.save(other)
    window.a_spread.setChecked(True)  # (two pages, kept as the usual layout too)
    window.a_spread.setChecked(False)
    window.set_view_state({"continuous": False, "spread": True, "cover": True, "trim": True, "turn": 90})
    assert window.view_state() == {"continuous": False, "spread": True, "cover": True, "trim": True, "turn": 90,
                                   "across": 2}  # (kept from before 1.29, without "across": two, as then)
    assert window.usual_view_state()["spread"] is False  # (the settings for the others unchanged)
    assert window.open_path(other)  # (book's layout is kept as it leaves)
    assert window.view_state() == {"continuous": True, "spread": False, "cover": False, "trim": False,
                                   "turn": 0, "across": 2}
    assert window.a_continuous.isChecked() and not window.a_spread.isChecked()
    assert window.open_path(book)
    assert window.view_state() == {"continuous": False, "spread": True, "cover": True, "trim": True, "turn": 90,
                                   "across": 2}  # (kept from before 1.29, without "across": two, as then)
    assert window.a_spread.isChecked() and window.a_trim.isChecked() and not window.a_continuous.isChecked()


def test_links_by_their_letters(tmp_path, monkeypatch):
    """Follow a link by its letters (Ctrl+Shift+K), as Zathura: letters over each link in view; typing them
    follows it, Escape takes them away."""
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    from py_pdftools.gui.links import hint_labels

    assert hint_labels(3) == ["a", "s", "d"] and len(set(hint_labels(30))) == 30
    assert all(len(x) == 2 for x in hint_labels(30)) and hint_labels(0) == []
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "links.pdf"
    doc = pymupdf.open()
    for i in range(4):
        doc.new_page()
    first = doc[0]
    for i, target in enumerate((2, 3)):
        first.insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(72, 100 + 40 * i, 200, 120 + 40 * i),
                           "page": target})
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 1000)
    w.show()
    try:
        assert w.open_path(path)
        QApplication.processEvents()
        assert w.follow_by_letters() == 2

        def key(letter, code):
            w.canvas.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, code, Qt.KeyboardModifier.NoModifier, letter))

        key("s", Qt.Key.Key_S)  # (the second link: to page 4)
        assert w.page == 3 and w.canvas._hints is None
        w.show_page(0)
        assert w.follow_by_letters() == 2
        key("", Qt.Key.Key_Escape)
        assert w.canvas._hints is None and w.page == 0
    finally:
        w.annotations = w.saved = []
        w.close()


def test_the_thumbnails_frame_the_part_in_view(window):
    """As Okular: over the thumbnail of a page partly in view, a frame with that part."""
    c = window.canvas
    c.set_zoom(3.0)
    QApplication.processEvents()
    window.go_place(1, 200)
    QApplication.processEvents()
    part = window.part_in_view(1)
    assert part is not None and 0 < part[1] < 0.5 and part[3] - part[1] < 0.5
    assert window.part_in_view(5) is None  # (not in view)
    c.set_zoom(0.3)  # (whole pages in view: no frame)
    c.verticalScrollBar().setValue(0)
    QApplication.processEvents()
    assert window.part_in_view(0) is None
    window.pages.viewport().repaint()  # (the delegate paints without fault)


def test_reading_colours_that_keep_hues_and_pictures(tmp_path):
    """Dark, keeping the colours (as Okular's Invert lightness): white becomes black, yellow stays yellow;
    Leave the pictures in their colours (as Zathura): a picture is not tinted."""
    from py_pdftools.core import rendering

    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect((0, 0, 100, 100), fill=(1, 1, 0))  # (yellow)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 10, 10), 0)
    pix.set_rect(pix.irect, (255, 255, 255))
    page.insert_image((200, 200, 300, 300), pixmap=pix)  # (a white picture)
    doc.save(tmp_path / "h.pdf")
    path = str(tmp_path / "h.pdf")

    def px(drawn, x, y):
        w, h, stride, data = drawn[:4]
        return tuple(data[y * stride + x * 3: y * stride + x * 3 + 3])

    drawn = rendering.render(path, "", (1, 1), 0, 1.0, tint=(rendering.HUES, 0, 0))
    assert max(px(drawn, 500, 700)) < 5  # (white paper: black)
    r, g, b = px(drawn, 50, 50)
    assert r > 150 and g > 150 and b < 60  # (still yellow)
    assert max(px(drawn, 250, 250)) < 5  # (the white picture, turned too)
    drawn = rendering.render(path, "", (1, 1), 0, 1.0, tint=(rendering.HUES, 0, 1))
    assert min(px(drawn, 250, 250)) > 250  # (spared: as it is)
    drawn = rendering.render(path, "", (1, 1), 0, 1.0, tint=(0xFFFFFF, 0x000000, 1))
    assert min(px(drawn, 250, 250)) > 250 and max(px(drawn, 500, 700)) < 5


def test_zoom_at_its_highest_does_nothing(window, monkeypatch):
    """At the highest zoom, another step in asks nothing of the animation (which gave None, an error)."""
    from py_pdftools.gui import scrolling

    canvas = window.canvas
    monkeypatch.setattr(scrolling, "SMOOTH", True)
    canvas.set_zoom(scrolling.MAX_ZOOM)
    canvas.zoom_smoothly(1.25)
    assert canvas.zoom() == scrolling.MAX_ZOOM and not canvas._animating(canvas._zoom_anim)
    canvas._zoom_anim.valueChanged.emit(None)  # (and a None from Qt is let go)
    assert canvas.zoom() == scrolling.MAX_ZOOM


def test_a_step_of_zoom_is_spread_over_its_frames(window):
    """A step of the zoom at 60 frames a second: no frame takes more than about a tenth of it (with 160 ms and
    OutCubic the first took nearly a third, and the zoom looked like a jump), and it ends without a jerk."""
    from py_pdftools.gui import scrolling

    anim = window.canvas._zoom_anim
    curve, frames = anim.easingCurve(), max(1, anim.duration() // 16)
    shares = [curve.valueForProgress((k + 1) / frames) - curve.valueForProgress(k / frames) for k in range(frames)]
    assert anim.duration() == scrolling.ZOOM_MS and frames >= 12
    assert max(shares) < 0.13 and shares == sorted(shares, reverse=True) and shares[-1] < 0.02


def test_the_frame_on_a_thumbnail_is_dragged(window):
    """Zoomed in, the frame of the part in view on the page's thumbnail can be dragged: the view goes with it
    (Okular); a press beside the frame doesn't move the view."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    w = window
    w.show_thumbnails(True)
    w.canvas.set_zoom(4.0)
    w.show_page(0)
    QApplication.processEvents()
    part = w.part_in_view(0)
    assert part is not None
    view = w.pages.viewport()
    filt = w._center_thumbs
    found = None
    rect = w.pages.visualRect(w.pages.model().index(0, 0))
    for y in range(rect.top(), rect.bottom(), 3):  # (a point inside the frame, wherever it is drawn)
        for x in range(rect.left(), rect.right(), 3):
            if filt.frame_at(QPointF(x, y).toPoint()) is not None:
                found = QPointF(x, y)
                break
        if found:
            break
    assert found is not None

    def mouse(kind, pos, button=Qt.MouseButton.LeftButton):
        buttons = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else button
        return filt.eventFilter(view, QMouseEvent(kind, pos, pos, button, buttons, Qt.KeyboardModifier.NoModifier))

    assert mouse(QEvent.Type.MouseButtonPress, found)
    assert mouse(QEvent.Type.MouseMove, found + QPointF(0, 15))
    assert mouse(QEvent.Type.MouseButtonRelease, found + QPointF(0, 15))
    after = w.part_in_view(0)
    assert after is not None and after[1] > part[1]  # (moved down the page)
    assert not mouse(QEvent.Type.MouseButtonPress, QPointF(rect.left() + 1, rect.bottom() - 1))  # (not on it)


def test_a_window_closed_before_what_waits_for_the_pages(book, tmp_path, monkeypatch):
    """The bookmarks and the thumbnails wait until the pages in view are asked for (PageCanvas.after_asking),
    then come at a turn of the event loop of their own: a window closed and deleted in between must not have
    them called on its timers, already gone (it raised, and the error dialog kept the tests waiting)."""
    import gc

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, value, tb: errors.append(value))
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(1100, 800)
    w.show()
    assert w.open_path(book)
    canvas = w.canvas
    assert canvas.render_timer.isActive() and canvas._after_asking  # (the outline waits)
    canvas.after_asking(w.thumb_timer.start)  # (as the thumbnails do, when their panel shows)
    canvas.render_timer.stop()
    canvas._render_visible()  # (they are handed to the event loop)
    w.annotations = w.saved = []
    w.drop_work()
    w.close()
    w.deleteLater()  # (gone before the timers of the event loop come, as a window closed goes)
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    del w, canvas
    gc.collect()
    for _ in range(3):
        QApplication.processEvents()
    assert errors == []


def test_every_fit_kept_and_offered(window, book, tmp_path):
    """A document left at Fit height or Fit visible content opens again at it, as at Fit page and Fit width
    (they came back as a bare percentage); Settings > Documents > Default zoom offers all four."""
    from py_pdftools.core import config
    from py_pdftools.gui.prefs import SettingsDialog

    other = tmp_path / "other.pdf"
    o = pymupdf.open()
    o.new_page()
    o.save(other)
    for fit in ("height", "visible"):
        assert window.open_path(book)
        window._fit(fit)
        assert window.open_path(other)
        assert window.open_path(book)
        assert window.canvas.fit == fit, fit
    dialog = SettingsDialog(window.prefs, window)
    offered = [dialog.opening.itemData(i) for i in range(dialog.opening.count())]
    assert {"page", "width", "height", "visible"} <= set(offered)
    dialog.reject()
    # A first opening with the default zoom at the height of the page
    config.set("opening", "height")
    fresh = tmp_path / "fresh.pdf"
    f = pymupdf.open()
    f.new_page()
    f.save(fresh)
    assert window.open_path(fresh) and window.canvas.fit == "height"


def test_the_turn_of_the_view_by_name(window, book):
    """View > Page layout: Upright, Turned right, Upside down, Turned left, one always ticked; the keys that
    turn 90° more tick the next one, and a document opened again turned shows its turn ticked."""
    assert window.a_upright.isChecked()
    window.a_upside_down.trigger()
    assert window.canvas.turn == 180 and window.a_upside_down.isChecked() and not window.a_upright.isChecked()
    window.a_turn_right.trigger()  # (90° more)
    assert window.canvas.turn == 270 and window.a_turned_left.isChecked()
    # (ticking the one ticked leaves it ticked: one always is)
    window.a_turned_left.trigger()
    assert window.a_turned_left.isChecked() and window.canvas.turn == 270
    window.a_upright.trigger()
    assert window.canvas.turn == 0 and window.a_upright.isChecked()
    window.a_turned_right.trigger()
    assert window.open_path(book)  # (opened again: turned as it was left)
    QApplication.processEvents()
    assert window.canvas.turn == 90 and window.a_turned_right.isChecked()


def test_the_fits_and_actual_size_exclude_one_another(window):
    """The fits and Actual size in one group (radio marks): one ticked while it holds, none at another zoom."""
    group = window.a_fit.actionGroup()
    assert group is not None and window.a_actual.actionGroup() is group
    window.a_fit_width.trigger()
    QApplication.processEvents()
    assert window.a_fit_width.isChecked() and not window.a_actual.isChecked()
    window.a_fit_width.trigger()  # (chosen again: still ticked, since it still holds)
    QApplication.processEvents()
    assert window.a_fit_width.isChecked()
    window.a_actual.trigger()
    QApplication.processEvents()
    assert window.a_actual.isChecked() and not any(a.isChecked() for a in window.fit_actions.values())
    window.a_zoom_in.trigger()
    from PySide6.QtTest import QTest

    QTest.qWait(600)  # (the zoom is animated)
    assert not any(a.isChecked() for a in group.actions())


def test_zoom_in_and_out_land_on_round_values(window):
    """Zoom in and Zoom out go to the next value of the zoom box's list: 87 % to 100 %, then 125 %."""
    from PySide6.QtTest import QTest

    def lands_on(percent: int) -> bool:
        # La animación dura un poco; con la máquina cargada, más de lo previsto: se espera a que llegue.
        for _ in range(200):
            if round(window.canvas.zoom() * 100) == percent:
                return True
            QTest.qWait(50)
        return False

    window.canvas.set_zoom(0.87)
    QApplication.processEvents()
    window.a_zoom_in.trigger()
    assert lands_on(100)
    window.a_zoom_in.trigger()
    assert lands_on(125)
    window.a_zoom_out.trigger()
    assert lands_on(100)  # (each step from where the last one ended)
    window.a_zoom_out.trigger()
    assert lands_on(75)


def test_the_mark_and_the_last_jump_are_shown(window):
    """Go to the mark and Previous view name their page while their menu is open, and the place marked is
    drawn on the scroll bar."""
    window.show_page(4)
    QApplication.processEvents()
    window.a_mark_place.trigger()
    assert window.canvas.place_mark is not None and window.canvas.place_mark[0] == 4
    assert window.canvas.scroll_marks.mark_fraction() is not None
    window.go_place(1)  # (a jump: Previous view comes back to page 5)
    QApplication.processEvents()
    window._place_texts()
    assert window.a_go_mark.text() == "Go to the mark (page 5)"
    assert window.a_back.text() == "Previous view (page 5)"
    window._place_texts(False)
    assert window.a_go_mark.text() == "Go to the mark" and window.a_back.text() == "Previous view"


def test_the_status_bar_says_what_is_hidden(window, monkeypatch):
    """View settings that hide part of the document are said in the status bar, each a word that turns it off
    with a click; with none on, nothing is there."""
    from py_pdftools.gui import reading

    monkeypatch.setattr(reading, "LEVELS", reading.NORMAL_LEVELS)
    monkeypatch.setattr(reading, "TINT", None)
    window.a_no_pictures.setChecked(False)
    window._show_states()
    assert window.states_box.isHidden()
    window.a_no_pictures.setChecked(True)
    window.a_show.setChecked(False)
    window.a_turned_right.trigger()
    words = [b.text() for b in window._state_buttons]
    assert words == ["No pictures", "Annotations hidden", "Turned 90°"] and not window.states_box.isHidden()
    window._state_buttons[2].click()  # (upright again)
    assert window.canvas.turn == 0 and window.a_upright.isChecked()
    window._state_buttons[0].click()
    assert not window.a_no_pictures.isChecked()
    assert [b.text() for b in window._state_buttons] == ["Annotations hidden"]
    window._state_buttons[0].click()
    assert window.a_show.isChecked() and window.states_box.isHidden()


def test_the_usual_layout_by_name(window):
    """View > Page layout: Use this layout for new documents keeps the one shown for them; Usual layout lays
    this document out as new ones open, upright."""
    window.set_spread(True, across=3)
    window.layout_for_new()
    assert window.usual_view_state()["spread"] and window.usual_view_state()["across"] == 3
    window.set_spread(False, keep=False)
    window.a_turned_left.trigger()
    window.a_usual_layout.trigger()
    assert window.canvas.spread and window.canvas.across == 3 and window.canvas.turn == 0
    assert window.a_upright.isChecked()


def test_the_recent_messages(window):
    """The status bar's messages are kept (30 at most, a repeated one once), and Help > Recent messages, or a
    click on the status bar, shows them, the newest first."""
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog, QPlainTextEdit

    window.messages.clear()
    for i in range(35):
        window.status(f"message {i}")
    window.status("message 34")
    assert len(window.messages) == 30 and window.messages[-1][1] == "message 34"
    d = window.recent_messages()
    lines = d.findChild(QPlainTextEdit).toPlainText().splitlines()
    assert lines[0].endswith("message 34") and lines[-1].endswith("message 5")
    d.close()
    window.show()
    QTest.mouseClick(window.statusBar(), Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    shown = [w for w in window.findChildren(QDialog) if w.windowTitle() == "Recent messages" and w.isVisible()]
    assert shown
    shown[0].close()
