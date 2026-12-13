"""Cuánto lleva un trabajo largo (core/progress.py), cómo llega a la ventana (gui/redact/background.py), y qué
quita Cancelar: lo escrito a medias, nunca un original."""

from __future__ import annotations

import re
import time
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.core import progress
from py_pdftools.gui.redact import background
from progress_work import counting  # (a module of its own: the new process imports it by its name)


@pytest.fixture(autouse=True)
def app(monkeypatch, pages_here):
    # (after conftest's pages_here, which turns the processes off: named, so that it always comes first)
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(background, "ENABLED", True)
    yield
    progress.listen(None)


def test_reports_reach_whoever_listens_not_too_often():
    heard = []
    progress.report(1, 3)  # (nobody listens: nothing happens)
    progress.listen(heard.append)
    progress.report(1, 3, "a.pdf")
    progress.report(2, 3, "b.pdf")  # (too soon after the first: left out)
    progress.report(3, 3, "c.pdf")  # (the last one always goes)
    assert [(r.done, r.total, r.what) for r in heard] == [(1, 3, "a.pdf"), (3, 3, "c.pdf")]
    assert heard[0].whole() == pytest.approx(1 / 3) and heard[-1].whole() == 1
    assert background.counted("Combining…", 3, 40, "b.pdf") == "Combining…\n3 of 40\nb.pdf"
    # (a download says its own count, in KB: shown once, not twice)
    assert background.counted("Downloading…", 120, 800, "120 of 800 KB") == "Downloading…\n120 of 800 KB"


def test_steps_with_their_weights_make_one_bar_for_the_whole_work(monkeypatch):
    heard = []
    progress.listen(heard.append)
    monkeypatch.setattr(progress, "EVERY", 0)
    progress.plan(("Pictures", 6), ("Fonts", 1), ("Writing the file", 3))
    progress.step()
    progress.report(5, 10, "picture 6")
    assert heard[-1].step == 1 and heard[-1].steps == 3 and heard[-1].name == "Pictures"
    assert heard[-1].whole() == pytest.approx(0.3)  # (half of the first step, six tenths of the whole)
    # (a step that can't be measured: -1, the window shows it going on, not how far)
    progress.step(measured=False)
    assert heard[-1].name == "Fonts" and heard[-1].whole() == -1
    progress.step()
    progress.report(1, 2)
    assert heard[-1].whole() == pytest.approx(0.7 + 0.15)
    # (the bar by an amount, the pixels, and the text by the count: a picture of many pixels weighs more)
    progress.report(1, 4, "picture 2", amount=(900, 1000))
    assert heard[-1].done == 1 and heard[-1].share == pytest.approx(0.9)
    # Listening again forgets the steps of the work before
    progress.listen(heard.append)
    progress.report(1, 4)
    assert heard[-1].steps == 0 and heard[-1].whole() == 0.25


def test_the_dialog_says_the_step_how_far_and_the_time():
    news = progress.Report(3, 40, "picture 4", 0.25, 1, 4, "Pictures", 0.0, 0.6)
    assert background.described("Making the copy smaller…", news, 0.5) == \
        "Making the copy smaller…\nStep 1 of 4: Pictures\n3 of 40\npicture 4"
    # (after SHOW_TIME, the time so far; and the time left of the step, once it can be guessed)
    left = background.guess_left(news, 10.0)
    assert left == pytest.approx(30.0)
    assert background.described("Making…", news, 75, left).splitlines()[-1] == \
        "1:15 so far · about 30 s left in this step"
    last = news._replace(step=4, name="Writing the file", total=0, what="", share=-1.0)
    assert background.guess_left(last, 10.0) is None  # (a step that can't be measured: no guess)
    assert background.described("Making…", last, 3725).splitlines()[1:] == [
        "Step 4 of 4: Writing the file", "(how long this step takes can't be measured)", "1:02:05 so far"]
    assert background.guess_left(news._replace(share=0.01), 10.0) is None  # (too little done to guess)
    assert background.left_text(3) == "about 5 s" and background.left_text(61) == "about 2 min"
    assert background.left_text(3599.5) == "about 1 h" and background.left_text(7300) == "about 2 h 2 min"


def test_a_work_in_its_process_reports_to_the_dialog(monkeypatch):
    seen = []
    real = background._wait

    def watching(parent, text, done, receive, stop, news=lambda: None):
        def news_seen():
            got = news()
            if got is not None:
                seen.append(got)
            return got
        return real(parent, text, done, receive, stop, news_seen)

    monkeypatch.setattr(background, "_wait", watching)
    assert background.run(None, "Counting…", counting, 4) == 4
    assert seen and seen[-1][:3] == (4, 4, "part 4") and all(r.total == 4 for r in seen)


def test_cancel_removes_what_the_work_left_and_never_an_original(tmp_path, monkeypatch):
    def cancelling(parent, text, done, receive, stop, news=lambda: None):
        while not done():
            time.sleep(0.01)
        return False, background.Cancelled()

    monkeypatch.setattr(background, "_wait", cancelling)
    new = tmp_path / "new.pdf"
    other = tmp_path / "tmpkept.pdf"
    other.write_bytes(b"there before")

    def writing(target: Path):
        (target.parent / "tmpw1x2.pdf").write_bytes(b"half")  # (its temporary file)
        target.write_bytes(b"half")
        return True

    with pytest.raises(background.Cancelled):
        background.run(None, "Writing…", writing, new, cancel=True, thread=True, made=new)
    assert not new.exists() and not (tmp_path / "tmpw1x2.pdf").exists() and other.exists()
    original = tmp_path / "book.pdf"
    original.write_bytes(b"the original")

    def over(target: Path):
        (target.parent / "tmpw3x4.pdf").write_bytes(b"half")
        return True

    with pytest.raises(background.Cancelled):
        background.run(None, "Writing…", over, original, cancel=True, thread=True, made=original)
    assert original.read_bytes() == b"the original" and not (tmp_path / "tmpw3x4.pdf").exists()


def test_work_in_the_window_shows_the_same_dialog_and_stops_when_asked(monkeypatch):
    """Shown, for work done in the window (OCR, a download): it listens to core/progress.py while it is open,
    says the steps, the count and the time like the work in the background, and going() says whether to go on."""
    monkeypatch.setattr(progress, "EVERY", 0)
    with background.Shown(None, "Reading the scanned pages…", "Stop", after=0) as shown:
        progress.plan(("Reading the pages", 3), ("Writing the file", 1))
        progress.step()
        assert shown.going(1, 4) and shown.going(2, 4)
        assert shown.dialog.labelText() == "Reading the scanned pages…\nStep 1 of 2: Reading the pages\n2 of 4"
        assert shown.dialog.maximum() == background.BAR
        assert shown.dialog.value() == round(background.BAR * 0.75 * 2 / 4)
        # (the time, once it has taken a while, with what is left of the step)
        shown.began -= 10
        shown.step_began -= 10
        shown.guessed = 0
        shown.going()
        # (half the step in 10 s: about 10 s more, rounded up to five)
        assert re.search(r"\n0:10 so far · about 1[05] s left in this step$", shown.dialog.labelText())
        # A step that can't be measured: the bar goes to and fro
        progress.step(measured=False)
        assert shown.dialog.maximum() == 0 and "Step 2 of 2: Writing the file" in shown.dialog.labelText()
        # Stop: the work is told not to go on
        shown.dialog.canceled.emit()  # (as the button does)
        assert shown.cancelled and not shown.going(3, 4)
    # (closed, nobody listens any more)
    assert progress.listener() is None
