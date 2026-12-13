"""Herramientas > Aplicar pasos a varios archivos (pages/steps.py y gui/steps_dialog.py): los pasos en su orden sobre
cada archivo, los errores de uno sin detener los demás, los nombres que nunca escriben encima, las series
guardadas, y el diálogo, que trabaja en un hilo."""

from __future__ import annotations

import threading
import time

import pymupdf
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from py_pdftools.pages import steps


def pdf(path, text):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), text, fontsize=14)
    doc.save(path)
    return path


def test_the_steps_in_their_order(tmp_path):
    files = [pdf(tmp_path / "a.pdf", "Alpha"), pdf(tmp_path / "b.pdf", "Beta")]
    (tmp_path / "broken.pdf").write_text("not a PDF")
    files.append(tmp_path / "broken.pdf")
    plan = [steps.Step("headfoot", {"footer": "Page $page"}), steps.Step("watermark", {"text": "DRAFT"}),
            steps.Step("reduce", {"level": "lossless"})]
    seen = []
    out = steps.run(files, plan, tmp_path / "out", "-done", progress=lambda d, t, w: seen.append((d, t, w)))
    assert [o.target.name if o.target else None for o in out] == ["a-done.pdf", "b-done.pdf", None]
    assert out[2].error.startswith("Header and footer: ") and "broken.pdf" in out[2].error
    assert "py-pdftools-steps-" not in out[2].error  # (the temporary file is not named)
    assert pymupdf.open(out[0].target)[0].get_text().split() == ["Alpha", "Page", "1", "DRAFT"]
    assert seen[0] == (0, 9, "a.pdf: Header and footer") and seen[-1] == (9, 9, "")
    assert pymupdf.open(files[0])[0].get_text().split() == ["Alpha"]  # (the original untouched)


def test_never_over_a_file(tmp_path):
    source = pdf(tmp_path / "a.pdf", "A")
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "a-x.pdf").write_text("there")
    assert steps.target_for(source, tmp_path / "out", "-x").name == "a-x (2).pdf"
    assert steps.target_for(source, tmp_path, "").name == "a (2).pdf"  # (not over itself)


def test_what_cannot_run(tmp_path, monkeypatch):
    with pytest.raises(steps.StepsError):
        steps.Step("watermark", {"text": " "}).argv(tmp_path / "a", tmp_path / "b")
    with pytest.raises(steps.StepsError):
        steps.Step("headfoot", {"header": "", "footer": ""}).argv(tmp_path / "a", tmp_path / "b")
    with pytest.raises(steps.StepsError):
        steps.run([tmp_path / "a.pdf"], [], tmp_path, "")
    from py_pdftools.core import ocr

    monkeypatch.setattr(ocr, "available", lambda: False)
    with pytest.raises(steps.StepsError, match="tesseract"):
        steps.run([tmp_path / "a.pdf"], [steps.Step("ocr")], tmp_path, "")


def test_stopping(tmp_path):
    files = [pdf(tmp_path / f"{n}.pdf", str(n)) for n in range(3)]
    stop = threading.Event()
    stop.set()
    assert steps.run(files, [steps.Step("reduce")], tmp_path / "out", "-s", stop=stop) == []


def test_recipes(tmp_path):
    assert steps.recipes() == {}
    plan = [steps.Step("ocr", {"languages": "lat+spa", "rotate": True}), steps.Step("pdfa", {"standard": "a-3b"})]
    steps.keep_recipe("Scans", plan)
    steps.keep_recipe("Other", [steps.Step("reduce")])
    found = steps.recipes()
    assert sorted(found) == ["Other", "Scans"]
    assert [(s.kind, s.settings) for s in found["Scans"]] == [(s.kind, s.settings) for s in plan]
    steps.keep_recipe("Other", None)
    assert sorted(steps.recipes()) == ["Scans"]
    steps.recipes_path().write_text("{not json")
    assert steps.recipes() == {}  # (a file that can't be read: none, and no error)


def test_the_dialog(tmp_path, monkeypatch):
    from py_pdftools.gui.steps_dialog import StepsDialog
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.ask_recover = lambda when: False
    assert w.open_path(pdf(tmp_path / "doc.pdf", "Doc"))
    d = StepsDialog(w)
    try:
        assert [d.files.item(r).text() for r in range(d.files.count())] == ["doc.pdf"]  # (the document open)
        d.add_paths([pdf(tmp_path / "two.pdf", "Two"), tmp_path / "notes.txt"])  # (only PDFs)
        assert d.files.count() == 2
        assert not d.start() and "step" in d.report.toPlainText()  # (no step chosen)
        # Watermark, then Reduced file size, ticked; Reduced first (dragged above)
        for r in range(d.steps.count()):
            if d.steps.item(r).data(Qt.ItemDataRole.UserRole).kind in ("watermark", "reduce"):
                d.steps.item(r).setCheckState(Qt.CheckState.Checked)
        reduce_row = next(r for r in range(d.steps.count())
                          if d.steps.item(r).data(Qt.ItemDataRole.UserRole).kind == "reduce")
        d.steps.insertItem(0, d.steps.takeItem(reduce_row))
        assert [s.kind for s in d.chosen_steps()] == ["reduce", "watermark"]
        d.steps.setCurrentRow(next(r for r in range(d.steps.count())
                                   if d.steps.item(r).data(Qt.ItemDataRole.UserRole).kind == "watermark"))
        d.fields["watermark"]["text"].setText("COPY")
        d.fields["watermark"]["text"].textEdited.emit("COPY")
        d.folder.setText(str(tmp_path / "done"))
        assert d.start()
        end = time.time() + 60
        while d.thread.is_alive() and time.time() < end:
            QApplication.processEvents()
            time.sleep(0.02)
        QApplication.processEvents()
        assert "2 files written" in d.report.toPlainText() and d.b_run.isEnabled()
        made = tmp_path / "done" / "doc-processed.pdf"
        assert "COPY" in pymupdf.open(made)[0].get_text()
        # Kept as a recipe, and read back
        monkeypatch.setattr("PySide6.QtWidgets.QInputDialog.getText", lambda *a, **k: ("Mine", True))
        assert d.keep_recipe()
        d.load_steps([])
        d.load_recipe("Mine")
        assert [s.kind for s in d.chosen_steps()] == ["reduce", "watermark"]
        assert d.chosen_steps()[1].value("text") == "COPY"
    finally:
        d.reject()
        w.drop_work()
        w.close()


def test_pages_as_pictures(tmp_path):
    """Pages as pictures, a step (py-pdftools rasterize): the pages chosen become pictures, with no text; an OCR
    after it gives them a text again."""
    source = pdf(tmp_path / "a.pdf", "Alpha")
    doc = pymupdf.open(source)
    doc.new_page().insert_text((72, 72), "Second", fontname="helv")
    doc.saveIncr()
    step = steps.Step("rasterize", {"pages": "1", "dpi": 100, "gray": True})
    assert step.argv(source, tmp_path / "o.pdf")[-3:] == ["--pages", "1", "--gray"]
    out = steps.run([source], [step], tmp_path / "out", "-pictures")
    assert out[0].error == "", out[0].error
    made = pymupdf.open(out[0].target)
    assert made[0].get_text().strip() == "" and made[0].get_images() and made[1].get_text().split() == ["Second"]
    assert list(steps.KINDS)[0] == "rasterize"  # (first, before an OCR)
    import pytest

    with pytest.raises(steps.StepsError):
        steps.Step("rasterize", {"format": "gif"}).argv(source, tmp_path / "x.pdf")


def _sample(path):
    import pymupdf

    d = pymupdf.open()
    p = d.new_page(width=300, height=300)
    p.insert_text((100, 150), "Some text in the middle", fontname="helv")
    d.save(path)
    return path


@pytest.mark.parametrize("kind,settings", [
    ("crop", {"margin": 2}), ("colours", {"colours": "grey"}), ("reading", {"scheme": "yellow"}),
    ("outlines", {}), ("sanitize", {}), ("linearize", {}),
    ("details", {"title": "Paper of $name", "author": "Someone"}),
])
def test_the_steps_of_the_library(tmp_path, kind, settings):
    """Each step that is a function of the library, not a command, run as the others are."""
    import pymupdf

    from py_pdftools.pages import steps as S

    src = _sample(tmp_path / "s.pdf")
    out = S.run([src], [S.Step(kind, settings)], tmp_path / "out", "-done")
    assert out[0].target is not None and out[0].target.is_file(), out[0].error
    doc = pymupdf.open(out[0].target)
    if kind == "crop":
        assert doc[0].rect.width < 200  # (cropped to the line of text)
    if kind == "details":
        assert doc.metadata["title"] == "Paper of s" and doc.metadata["author"] == "Someone"
    if kind == "outlines":
        assert doc[0].get_text().strip() == ""  # (no text left: drawn paths)


def test_a_step_that_fails_says_why(tmp_path):
    from py_pdftools.pages import steps as S

    src = _sample(tmp_path / "s.pdf")
    out = S.run([src], [S.Step("colours", {"colours": "purple"})], tmp_path / "out", "-x")
    assert out[0].target is None and "purple" in out[0].error


def test_a_watched_folder(tmp_path):
    """A PDF that has stopped growing goes through the steps; the original then goes to done/, or to errors/
    with the reason."""
    from py_pdftools.pages import steps as S

    folder, out = tmp_path / "in", tmp_path / "out"
    folder.mkdir()
    _sample(folder / "a.pdf")
    (folder / "b.pdf").write_bytes(b"not a pdf at all")
    plan = [S.Step("details", {"title": "Seen"})]
    sizes: dict = {}
    assert S.watch_pass(folder, plan, out, "-w", sizes) == []  # (first look: their sizes noted)
    taken = S.watch_pass(folder, plan, out, "-w", sizes)
    assert sorted(o.source.name for o in taken) == ["a.pdf", "b.pdf"]
    assert (out / "a-w.pdf").is_file() and (folder / "done" / "a.pdf").is_file()
    assert (folder / "errors" / "b.pdf").is_file() and (folder / "errors" / "b.pdf.log").read_text().strip()
    assert S.watch_pass(folder, plan, out, "-w", sizes) == []  # (nothing new)


def test_watching_from_the_dialog(tmp_path, monkeypatch):
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.steps_dialog import StepsDialog
    from py_pdftools.gui.window import MainWindow
    from py_pdftools.pages import steps as S

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    w = MainWindow()
    try:
        d = StepsDialog(w)
        assert set(S.DIRECT) <= set(d.editors)  # (each kind has its settings)
        folder = tmp_path / "in"
        folder.mkdir()
        monkeypatch.setattr(d, "ask_watched", lambda: folder)
        d.b_watch.setChecked(True)  # (no step ticked: refused)
        assert not d.b_watch.isChecked() and d.watched is None
        d.load_steps([S.Step("details", {"title": "Seen"})])
        d.b_watch.setChecked(True)
        assert d.watched == folder and d.watch_timer.isActive()
        d.b_watch.setChecked(False)
        assert d.watched is None and not d.watch_timer.isActive()
        d.reject()
    finally:
        w.close()


def test_the_bar_moves_within_each_step_of_each_file(tmp_path, monkeypatch):
    """A step done with the library (changing the colours, outlines...) reports how far it is: the bar of the
    dialog moves within the slot of that step of that file, and says the step inside it."""
    from py_pdftools.core import progress
    from py_pdftools.gui import steps_dialog
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(progress, "EVERY", 0)

    def run(files, plan, folder, suffix, progress=None, stop=None):
        # (two steps of one file; the first says its own steps, as recolor does)
        progress(0, 2, "a.pdf: Colours")
        core.plan(("Pages", 1), ("Writing the file", 1))
        core.step()
        core.report(1, 2)
        core.step(measured=False)  # (not measured: the bar stays)
        progress(1, 2, "a.pdf: Outlines")
        progress(2, 2, "")
        return []

    core = progress
    monkeypatch.setattr(steps_dialog.steps, "run", run)
    w = MainWindow()
    w.ask_recover = lambda when: False
    d = steps_dialog.StepsDialog(w)
    try:
        got = []
        d.signals.progress.connect(lambda *a: got.append(a))
        d.add_paths([pdf(tmp_path / "a.pdf", "A")])
        d.steps.item(0).setCheckState(Qt.CheckState.Checked)
        d.folder.setText(str(tmp_path / "done"))
        assert d.start()
        d.thread.join(10)
        QApplication.processEvents()
        S = steps_dialog.SLOT
        assert got == [(0, 2 * S, "a.pdf: Colours"), (0, 2 * S, "a.pdf: Colours · Pages"),
                       (S // 4, 2 * S, "a.pdf: Colours · Pages"), (S, 2 * S, "a.pdf: Outlines"), (2 * S, 2 * S, "")]
        assert progress.listener() is None  # (nobody listens in this thread: the work's own stopped)
    finally:
        d.close()
        w.close()
