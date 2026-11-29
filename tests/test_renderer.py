"""The processes that render the pages (gui/renderer.py): several per lane, and a page that takes too
long, or makes its process die, is skipped (its process replaced) instead of hanging the others."""

from __future__ import annotations

import os
import time

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.gui import renderer as renderer_module
from py_pdftools.gui.renderer import Renderer, Skipped


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def slow_pdf(tmp_path_factory):
    """Page 1, a few words; page 2, a large picture of noise, slow to decode."""
    path = tmp_path_factory.mktemp("slow") / "slow.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Quick", fontsize=14)
    side = 4500
    noise = pymupdf.Pixmap(pymupdf.csRGB, side, side, os.urandom(side * side * 3), False)
    doc.new_page().insert_image(pymupdf.Rect(0, 0, 595, 842), stream=noise.tobytes("jpg", jpg_quality=95))
    doc.save(path)
    return path


def wait(app, done, seconds=90):
    deadline = time.time() + seconds
    while not done() and time.time() < deadline:
        app.processEvents()
        time.sleep(0.01)


@pytest.fixture
def renderer(app, monkeypatch):
    monkeypatch.setattr(renderer_module, "ENABLED", True)
    r = Renderer()
    r.watchdog.setInterval(20)
    yield r
    r.shutdown()


def source(path):
    st = path.stat()
    return str(path), "", (st.st_mtime_ns, st.st_size), False


def test_a_slow_page_is_skipped_and_the_others_drawn(app, renderer, slow_pdf, monkeypatch):
    got = {}
    # (the quick page first, with the usual limit: on a slow machine, as macOS's CI, even it took over 0.15 s)
    renderer.request("view", source(slow_pdf), 0, 1.0, lambda image: got.setdefault("quick", image))
    wait(app, lambda: "quick" in got)
    monkeypatch.setattr(renderer_module, "LIMIT", 0.15)
    renderer.request("view", source(slow_pdf), 1, 1.0, lambda image: got.setdefault("slow", image))
    wait(app, lambda: len(got) == 2)
    assert isinstance(got["slow"], Skipped) and "longer than" in got["slow"].reason
    assert not isinstance(got["quick"], Skipped) and got["quick"].width() == 595
    monkeypatch.setattr(renderer_module, "LIMIT", 20.0)  # (the usual again, for the page after)
    # (asked again, at another size: skipped at once, without being tried)
    again = []
    renderer.request("thumbs", source(slow_pdf), 1, 0.2, again.append)
    assert again and isinstance(again[0], Skipped)
    # (and the lane goes on with a new process)
    more = []
    renderer.request("view", source(slow_pdf), 0, 0.5, more.append)
    wait(app, lambda: more)
    assert not isinstance(more[0], Skipped) and more[0].width() == round(595 * 0.5)


def test_a_page_given_up_for_when_the_executor_doesnt_notice(app, renderer, slow_pdf, monkeypatch):
    """A process stopped by the watchdog whose page never comes back (the executor didn't notice, as on
    macOS): the page is given up for (skipped) all the same, and a late answer is let go."""
    from concurrent.futures import Future

    monkeypatch.setattr(renderer_module, "GRACE", 0.05)
    got = []
    renderer.request("view", source(slow_pdf), 1, 1.0, got.append)
    wait(app, lambda: any(s.busy and s.busy[2:3] == (1,) for s in renderer.lanes["view"].slots))
    slot = next(s for s in renderer.lanes["view"].slots if s.busy and s.busy[2:3] == (1,))
    never = Future()  # (an answer that never comes)
    real, slot.future = slot.future, never
    slot.killed, slot.killed_at = True, time.monotonic()
    wait(app, lambda: got, seconds=20)
    assert len(got) == 1 and isinstance(got[0], Skipped)
    renderer._deliver(("view", slot, ("late",), real))  # (the real answer, late: nothing happens)
    assert len(got) == 1


def test_a_page_that_stops_its_process(app, renderer, slow_pdf):
    """A process that dies while it draws a page (here, killed from outside): the page is skipped,
    the window does not draw it itself, and the other pages are drawn by a new process."""
    got = []
    renderer.request("view", source(slow_pdf), 1, 1.0, got.append)

    def drawing():  # (the process that took the page)
        return next((s for s in renderer.lanes["view"].slots if s.busy and s.busy[2:3] == (1,)), None)

    wait(app, lambda: drawing() is not None)
    for process in list(drawing().pool._processes.values()):
        process.kill()
    wait(app, lambda: got)
    assert isinstance(got[0], Skipped) and "stopped" in got[0].reason
    other = []
    renderer.request("view", source(slow_pdf), 0, 1.0, other.append)
    wait(app, lambda: other)
    assert not isinstance(other[0], Skipped)


def test_the_processes_start_before_a_page_is_asked_for(app, renderer, slow_pdf):
    """warm() starts the processes of a lane at once; a page asked for then goes straight to one."""
    renderer.warm("view")
    slots = renderer.lanes["view"].slots
    assert slots and all(s.pool is not None for s in slots)
    wait(app, lambda: all(s.ready for s in slots))
    got = []
    renderer.request("view", source(slow_pdf), 0, 1.0, got.append)
    assert any(s.busy and s.busy[2:3] == (0,) for s in slots)  # (taken at once, no process to start)
    wait(app, lambda: got)
    assert not isinstance(got[0], Skipped)


def test_a_dead_process_is_replaced_at_once(app, renderer, slow_pdf):
    """The process that died with a page is started again at once, not when the next page is asked for."""
    got = []
    renderer.request("view", source(slow_pdf), 1, 1.0, got.append)

    def drawing():
        return next((s for s in renderer.lanes["view"].slots if s.busy and s.busy[2:3] == (1,)), None)

    wait(app, lambda: drawing() is not None)
    slot = drawing()
    for process in list(slot.pool._processes.values()):
        process.kill()
    wait(app, lambda: got)
    assert isinstance(got[0], Skipped)
    assert slot.pool is not None  # (a new one, already starting)
    wait(app, lambda: slot.ready)


@pytest.mark.skipif(not hasattr(os, "getpriority"), reason="(Windows: no nice values)")
def test_thumbnails_are_drawn_at_a_lower_priority(app, renderer):
    """The thumbnails' processes run below the window and the pages in view (see rendering.lower_priority)."""
    renderer.warm("view")
    renderer.warm("thumbs")
    view, thumbs = renderer.lanes["view"].slots[0].pool, renderer.lanes["thumbs"].slots[0].pool
    wait(app, lambda: all(s.ready for ln in renderer.lanes.values() for s in ln.slots))
    mine = os.getpriority(os.PRIO_PROCESS, 0)
    assert view.submit(os.getpriority, os.PRIO_PROCESS, 0).result(timeout=30) == mine
    assert thumbs.submit(os.getpriority, os.PRIO_PROCESS, 0).result(timeout=30) == min(mine + 10, 19)


def test_the_words_come_with_the_page(app, renderer, tmp_path):
    """Asked for, the words of a page are read by the process that draws it, and come with it."""
    path = tmp_path / "words.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Quick brown fox", fontsize=14)
    doc.save(path)
    found, got = [], []
    renderer.words_found.connect(lambda *args: found.append(args))
    renderer.request("view", source(path), 0, 1.0, got.append, words=True)
    wait(app, lambda: got and found)
    path_, stamp, number, words = found[0]
    assert (path_, stamp, number) == (str(path), source(path)[2], 0)
    assert [w[4] for w in words] == ["Quick", "brown", "fox"]
    # (without asking, none: a page drawn again at another zoom doesn't read them again)
    found.clear()
    renderer.request("view", source(path), 0, 0.5, got.append)
    wait(app, lambda: len(got) == 2)
    assert not found


def test_the_words_kept_as_the_page_is_shown(app, tmp_path):
    """take_words gives the boxes of the words as the page is shown, turned or not, as annots.words does."""
    from py_pdftools.annotate.annots import words
    from py_pdftools.gui.canvas import PageCanvas

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Turned words", fontsize=14)
    page.set_rotation(90)
    canvas = PageCanvas()
    canvas.doc = doc
    canvas.take_words(0, doc[0].get_text("words", sort=False))
    assert canvas.page_words(0) == words(doc[0])
    assert [w[4] for w in canvas.word_texts(0)] == ["Turned", "words"]


def test_the_canvas_shows_a_skipped_page(app, slow_pdf, tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.ask_recover = lambda when: False
    assert w.open_path(slow_pdf)
    key = (id(w.canvas.doc), 0, 0.5)
    w.canvas.pages[0].wanted = key
    w.canvas._arrived(key, Skipped("a test"))
    shown = w.canvas.pages[0].pixmap.pixmap().toImage()
    assert shown.width() == round(595 * 0.5) and shown.pixelColor(2, 2).lightness() < 240  # (grey, not white)
    w.annotations = w.saved = []
    w.close()


def test_thumbnails_only_near_those_in_view(app, tmp_path, monkeypatch):
    """With many pages, only the thumbnails near those in view are made; scrolling the list makes the
    others, and those far away are forgotten beyond MAX_THUMBS."""
    from py_pdftools.gui import window as window_module
    from py_pdftools.gui.window import MainWindow

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(window_module, "MAX_THUMBS", 12)  # (fewer than are wanted at each place of the list)
    path = tmp_path / "long.pdf"
    doc = pymupdf.open()
    for i in range(300):
        doc.new_page().insert_text((72, 72), f"Page {i + 1}", fontsize=14)
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(1000, 700)
    w.show()
    assert w.open_path(path)

    def settle():  # (until no thumbnail is left to make: they wait, 50 ms at a time, for the pages)
        wait(app, lambda: not w.thumb_timer.isActive() and not w.canvas._here, seconds=20)

    settle()
    made = set(w._thumbs)
    # (how many depends on the height of the list, and on whether it is laid out yet: far fewer than all)
    assert 0 in made and 3 < len(made) < 100 and 299 not in made
    bar = w.pages.verticalScrollBar()
    bar.setValue(bar.maximum())
    settle()
    assert 299 in w._thumbs and 0 not in w._thumbs and len(w._thumbs) < 100
    w.annotations = w.saved = []
    w.close()


def test_deep_zoom_in_tiles(app, tmp_path, monkeypatch):
    """At a zoom where a page would be longer than TILE_ABOVE pixels, it is drawn whole at most
    BACKDROP_SIDE pixels long, and the part in view in tiles at the full scale; back at a low zoom, no
    tiles are left."""
    from PySide6.QtCore import QRectF

    from py_pdftools.gui import canvas as canvas_module
    from py_pdftools.gui.window import MainWindow

    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "one.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Deep", fontsize=14)
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(1000, 700)
    w.show()
    assert w.open_path(path)
    canvas = w.canvas

    def settle():
        canvas.render_timer.start(0)
        wait(app, lambda: not canvas.render_timer.isActive() and not canvas._here and not canvas._tiles_asked,
             seconds=20)

    canvas.set_zoom(8)
    settle()
    item = canvas.pages[0]
    assert item.scale_shown <= canvas_module.BACKDROP_SIDE / 842 + 0.01
    full = canvas._full_scale()
    assert item.tiles and all(key[0] == full for key in item.tiles)
    assert all(t.pixmap().width() <= canvas_module.TILE for t in item.tiles.values())
    covered = QRectF()
    for t in item.tiles.values():
        covered = covered.united(t.mapRectToParent(QRectF(t.pixmap().rect())))
    view = item.mapFromScene(canvas.mapToScene(canvas.viewport().rect()).boundingRect()).boundingRect() & item.rect()
    assert covered.adjusted(-0.5, -0.5, 0.5, 0.5).contains(view)
    # (as deep as 10000 %: still the part in view only, a few tiles; beyond, the zoom stops there)
    w._choose_zoom("10000 %")
    assert canvas.zoom() == 100 and w.zoom_label.currentText() == "10000 %"
    settle()
    assert item.tiles and all(key[0] == canvas._full_scale() for key in item.tiles)
    assert len(item.tiles) <= canvas_module.MAX_TILES
    canvas.set_zoom(500)
    assert canvas.zoom() == 100
    canvas.set_zoom(1)
    settle()
    assert not item.tiles and item.scale_shown == canvas._full_scale()
    w.annotations = w.saved = []
    w.close()


def test_tiles_waiting_here_are_asked_again(app, tmp_path, monkeypatch):
    """Tiles waiting to be drawn in the window, when the pages in view are worked out again (a scroll, a
    zoom), are asked for again: they must not stay as asked forever, leaving the page blurred."""
    from py_pdftools.gui.window import MainWindow

    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "one.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Deep", fontsize=14)
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(1000, 700)
    w.show()
    assert w.open_path(path)
    canvas = w.canvas
    canvas.set_zoom(8)
    canvas._render_visible()  # (the tiles wait in the window's queue)
    assert any(tile is not None for _, _, tile in canvas._here)
    canvas._render_visible()  # (worked out again before they were drawn)
    wait(app, lambda: not canvas._here and not canvas._tiles_asked and not canvas.render_timer.isActive(),
         seconds=20)
    assert canvas.pages[0].tiles and not canvas._tiles_asked
    w.annotations = w.saved = []
    w.close()
