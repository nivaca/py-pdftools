"""Cuánto lleva un trabajo largo (core/progress.py), cómo llega a la ventana (gui/redact/background.py), y qué
quita Cancelar: lo escrito a medias, nunca un original."""

from __future__ import annotations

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
    progress.listen(lambda *r: heard.append(r))
    progress.report(1, 3, "a.pdf")
    progress.report(2, 3, "b.pdf")  # (too soon after the first: left out)
    progress.report(3, 3, "c.pdf")  # (the last one always goes)
    assert heard == [(1, 3, "a.pdf"), (3, 3, "c.pdf")]
    assert background.counted("Combining…", 3, 40, "b.pdf") == "Combining…\n3 of 40\nb.pdf"
    # (a download says its own count, in KB: shown once, not twice)
    assert background.counted("Downloading…", 120, 800, "120 of 800 KB") == "Downloading…\n120 of 800 KB"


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
    assert seen and seen[-1] == (4, 4, "part 4") and all(t == 4 for _, t, _w in seen)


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
