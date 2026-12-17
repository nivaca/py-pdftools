"""Word index (pages/wordfinder.py, from pdf-word-finder): its terms and patterns, the text made ready, the search
by labelled pages, the report; the command find-words, and the dialog Edit > Word index."""

from __future__ import annotations

import pymupdf
import pytest

from py_pdftools.pages import wordfinder as wf

# Siete páginas; con etiquetas: i, ii, y 1-5 desde la tercera. La sexta, vacía, como un escaneo sin OCR.
PAGES = [
    "Prefacio sobre el amor y la philología.",
    "Índice general. Sharahzad aparece aquí.",
    "Capítulo uno. El amor de Sharahzad y la vir-\ntus romana. Leña y lengua.",
    "De rerum\nnatura: amor, amoris, amorem. Marcolphus habla.",
    "Página sin nada que buscar.",
    "",
    "Virtus, virtutem, virtutis. ÁMBITO y ambito. Nombre de Dios.",
]


def make_pdf(path, labels=True):
    doc = pymupdf.open()
    for text in PAGES:
        page = doc.new_page()
        for n, line in enumerate(text.split("\n")):
            page.insert_text((72, 72 + 14 * n), line, fontsize=12)
    if labels:
        doc.set_page_labels([{"startpage": 0, "prefix": "", "style": "r", "firstpagenum": 1},
                             {"startpage": 2, "prefix": "", "style": "D", "firstpagenum": 1}])
    doc.save(path)
    return path


@pytest.fixture
def labelled(tmp_path):
    return make_pdf(tmp_path / "labelled.pdf")


@pytest.fixture
def plain(tmp_path):
    return make_pdf(tmp_path / "plain.pdf", labels=False)


def found(term, text, **kw):
    return [m.group(0) for m in wf.build_pattern(term, **kw).finditer(text)]


def test_patterns():
    assert found("amor", "amor, amoris, Amor") == ["amor", "Amor"]  # (whole words, any case)
    assert found("amor", "amor, amoris", substring=True) == ["amor", "amor"]
    assert found("Amor", "amor Amor", case_sensitive=True) == ["Amor"]
    assert found("de rerum natura", "de  rerum\nnatura") == ["de  rerum\nnatura"]  # (a phrase across lines)
    assert found("O'Brien", "Mr O'Brien said") == ["O'Brien"]
    assert found("re:virtu(s|tem)", "virtus virtutem") == ["virtus", "virtutem"]
    assert found("am(oris|or)", "amor amoris", as_regex=True) == ["amor", "amoris"]
    assert found("re:amor", "clamor") == ["amor"] and found("re:amor", "clamor", regex_word=True) == []
    assert found("philología", "philologia", ignore_accents=True) == ["philologia"]
    with pytest.raises(wf.PatternError):
        wf.build_pattern("re:(")
    assert wf.display_term("re:amor|virtus") == "amor|virtus" and wf.display_term("amor") == "amor"


def test_the_text():
    assert wf.strip_accents("philología ÁMBITO") == "philologia AMBITO"
    assert wf.normalise("ﬁn  de la\tpágina\n") == "fin de la página "
    assert wf.normalise("vir-\ntus") == "virtus" and wf.normalise("vir­ \n tus") == "virtus"
    assert wf.normalise("vir-\ntus", dehyphenate=False) == "vir- tus"
    assert wf.normalise("greco-latino") == "greco-latino"
    words = ["leña", "lengua", "Ámbito", "ambar", "zorro", "llave", "luz"]
    assert sorted(words, key=wf.sort_key) == ["ambar", "Ámbito", "lengua", "leña", "llave", "luz", "zorro"]
    assert wf.read_terms(["amor\n", "# a comment\n", "  virtus  # Latin\n", "\n"]) == ["amor", "virtus"]


def test_the_search_by_labelled_pages(labelled, plain):
    pages = wf.pages_of(pymupdf.open(labelled))
    assert pages.has_labels and pages.labels == ["i", "ii", "1", "2", "3", "4", "5"]
    r = wf.search(pages, ["amor", "Sharahzad"], wf.Options())
    assert [h.label for h in r.hits["amor"]] == ["i", "1", "2"]
    assert [h.label for h in r.hits["Sharahzad"]] == ["ii", "1"]
    assert r.empty_pages == 1 and r.total_pages == 7
    assert [h.label for h in wf.search(pages, ["virtus"], wf.Options()).hits["virtus"]] == ["1", "5"]
    assert [h.label for h in wf.search(pages, ["virtus"], wf.Options(dehyphenate=False)).hits["virtus"]] == ["5"]
    r = wf.search(pages, ["re:virtu(s|tem|tis)"], wf.Options(context_width=10))
    last = r.hits["re:virtu(s|tem|tis)"][-1]
    assert (last.logical, last.label, last.count) == (7, "5", 3) and last.snippets[0].startswith("Virtus")
    assert r.total() == 4 and r.pages_with_hits() == 2
    assert wf.search(pages, ["ambito"], wf.Options(ignore_accents=True)).hits["ambito"][0].count == 2
    # Without labels: the pages by their place in the file, and a note that says so
    bare = wf.pages_of(pymupdf.open(plain))
    assert not bare.has_labels and bare.labels == [str(i) for i in range(1, 8)]
    report, notes = wf.build_report(wf.search(bare, ["amor", "nothing"], wf.Options()))
    assert report == "amor 1, 3, 4" and "no page labels" in notes and "Not found: nothing" in notes


def test_the_report(labelled, tmp_path):
    r = wf.search(wf.pages_of(pymupdf.open(labelled)), ["Sharahzad", "amor"], wf.Options())
    report, _ = wf.build_report(r, alphabetical=True)
    assert report == "amor i, 1, 2\nSharahzad ii, 1"
    report, _ = wf.build_report(r, show_logical=True)
    assert report.splitlines()[0] == "Sharahzad ii [seq. 2], 1 [seq. 3]"
    report, _ = wf.build_report(r, detailed=True)
    assert report.startswith("“Sharahzad”: 2 times on 2 pages")
    # The alphabetical order holds in the detailed report too
    report, _ = wf.build_report(r, detailed=True, alphabetical=True)
    assert report.startswith("“amor”: 3 times on 3 pages") and report.index("“Sharahzad”") > 0
    assert wf.write_txt(tmp_path / "i.txt", r) == 2
    assert (tmp_path / "i.txt").read_text().splitlines()[0] == "amor i, 1, 2"
    wf.write_csv(tmp_path / "i.csv", r)
    rows = (tmp_path / "i.csv").read_text().splitlines()
    assert rows[0] == ",".join(wf.CSV_HEADER) and rows[1] == "amor,1,i,1,"


def test_the_command_line(labelled, tmp_path, capsys):
    from py_pdftools.cli import main

    terms = tmp_path / "terms.txt"
    terms.write_text("Sharahzad\n# a comment\nre:virtu(s|tem|tis)\n", encoding="utf-8")
    assert main(["find-words", str(labelled), "amor", "--words-file", str(terms), "--sort",
                 "--txt", str(tmp_path / "out.txt"), "--csv", str(tmp_path / "out.csv")]) == 0
    out = capsys.readouterr()
    assert out.out.splitlines() == ["amor i, 1, 2", "Sharahzad ii, 1", "virtu(s|tem|tis) 1, 5"]
    assert "CSV written" in out.err and (tmp_path / "out.csv").exists()
    assert main(["find-words", str(labelled), "re:("]) == 1
    assert main(["find-words", str(tmp_path / "missing.pdf"), "x"]) == 1


def test_the_dialog(labelled, tmp_path):
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.window import MainWindow
    from py_pdftools.gui.wordindex_dialog import WordIndexDialog

    QApplication.instance() or QApplication([])
    w = MainWindow()
    w.ask_recover = lambda when: False
    assert not w.a_word_index.isEnabled()
    assert w.open_path(labelled) and w.a_word_index.isEnabled()
    d = WordIndexDialog(w)
    assert not d.find()  # (no terms)
    d.terms.setPlainText("Sharahzad\namor\n")
    d.alpha.setChecked(True)
    assert d.find()
    assert d.report.toPlainText() == "amor i, 1, 2\nSharahzad ii, 1"
    assert "2 terms found" in d.summary.text() and d.b_csv.isEnabled()  # (the summary, below the result)
    d.context.setChecked(True)  # (the context makes the report detailed, at once: no new search)
    assert d.detailed.isChecked() and "“Sharahzad”: 2 times" in d.report.toPlainText()
    assert "Capítulo uno" in d.report.toPlainText() and "2 terms found" in d.summary.text()
    d.close()
    w.drop_work()
    w.close()


def _dialog(path):
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.window import MainWindow
    from py_pdftools.gui.wordindex_dialog import WordIndexDialog

    QApplication.instance() or QApplication([])
    w = MainWindow()
    w.ask_recover = lambda when: False
    assert w.open_path(path)
    return w, WordIndexDialog(w)


def test_the_dialog_redraws_and_searches_again(labelled):
    """The options of the report redraw it without searching; those of the search search again by themselves,
    on the text read once; the terms are in bold and the places highlighted in the context."""
    from PySide6.QtGui import QFont, QTextFormat
    from PySide6.QtTest import QTest

    w, d = _dialog(labelled)
    assert d.numbering.text() == "7 pages, numbered i–ii, 1–5."
    d.terms.setPlainText("amor\nSharahzad\nausente\n")
    assert d.find() and d.report.toPlainText() == "amor i, 1, 2\nSharahzad ii, 1"
    assert "Not found: ausente" in d.notes.text()
    pages, searched = d._pages, []
    real = d.find
    d.find = lambda quiet=False: searched.append(quiet) or real(quiet)
    # A report option: drawn again at once, with no search
    d.alpha.setChecked(True)
    d.terms.setPlainText("Sharahzad\namor\nausente\n")  # (the terms changed: not searched until Find)
    assert d.find()
    searched.clear()
    d.alpha.setChecked(True)
    assert d.report.toPlainText() == "amor i, 1, 2\nSharahzad ii, 1" and not searched
    d.detailed.setChecked(True)
    assert d.report.toPlainText().startswith("“amor”: 3 times on 3 pages") and not searched
    assert "“ausente”: not found" in d.report.toPlainText() and "Not found" not in d.notes.text()
    # A search option: a search, a moment later, on the same text
    d.whole.setChecked(False)
    QTest.qWait(400)
    assert searched == [True] and d._pages is pages
    assert "“amor”: 5 times on 3 pages" in d.report.toPlainText()  # (amoris, amorem: amor inside them)
    # The term in bold; with context, its places highlighted
    doc = d.report.document()
    first = doc.firstBlock()
    assert first.begin().fragment().charFormat().fontWeight() == QFont.Weight.Bold
    d.context.setChecked(True)
    snippet = next(b for b in _blocks(doc) if b.text().startswith("        ") and "amor" in b.text())
    marked = [f.fragment().text() for f in _fragments(snippet)
              if f.fragment().charFormat().hasProperty(QTextFormat.Property.BackgroundBrush)]
    assert marked and all(m.lower() == "amor" for m in marked)
    # A bad pattern, after an option changed, is said above the report
    d.terms.setPlainText("re:(\n")
    d.case.setChecked(True)
    QTest.qWait(400)
    assert "(" in d.notes.text()
    d.close()
    w.drop_work()
    w.close()


def _blocks(doc):
    b = doc.firstBlock()
    while b.isValid():
        yield b
        b = b.next()


def _fragments(block):
    it = block.begin()
    while not it.atEnd():
        yield it
        it += 1


def test_the_dialog_keys_reading_and_remembering(labelled, plain, tmp_path, monkeypatch):
    """Ctrl+Return searches, even from the box of the terms; the reading of the pages shows its progress and can
    be stopped; the options are kept for the next time, even closed with Close."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from py_pdftools.pages import wordfinder as wf

    w, d = _dialog(labelled)
    d.show()
    QTest.qWaitForWindowExposed(d)
    d.activateWindow()
    QTest.qWaitForWindowActive(d)
    d.terms.setFocus()
    d.terms.setPlainText("amor")
    QTest.keyClick(d.terms, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert d.report.toPlainText() == "amor i, 1, 2" and d.terms.toPlainText() == "amor"
    # Stopped while reading: no result, the reading is told, and a later Find reads again
    d._pages = None
    real = wf.pages_of

    def stopped(doc, labels=None, progress=None):
        d.cancel()
        return real(doc, labels, progress)

    monkeypatch.setattr(wf, "pages_of", stopped)
    assert not d.find() and d._pages is None and "stopped" in d.notes.text()
    assert d.progress.isHidden() and d.b_find.isEnabled()
    monkeypatch.setattr(wf, "pages_of", real)
    assert d.find()
    # The options, kept on closing
    d.accents.setChecked(True)
    d.context_width.setValue(33)
    d.reject()
    w.drop_work()
    w.close()
    w, d = _dialog(plain)
    assert d.accents.isChecked() and d.context_width.value() == 33
    assert d.numbering.text() == "7 pages, without page labels: given by their place in the file."
    d.close()
    w.drop_work()
    w.close()


def test_the_numbering_in_runs():
    assert wf.describe_labels(["i", "ii", "iii", "1", "2", "3"]) == "i–iii, 1–3"
    assert wf.describe_labels(["1", "2", "A-1", "A-2", "Pl. IV", "Pl. V", "x"]) == "1–2, A-1–A-2, Pl. IV–Pl. V, x"
    assert wf.describe_labels([str(n) for n in range(1, 20, 2)]) == "1, 3, 5, 7, 9, 11, and 4 more runs"
    assert wf.describe_labels([]) == ""


def test_the_button_on_the_toolbar_tools():
    """Word index is also on the toolbar Tools, beside Page sorter, with its own icon (a name no theme has, so
    it is always that); not on Find, which has the searches."""
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    w = MainWindow()
    w.ask_recover = lambda when: False
    bar = next(b for b in w.toolbars() if b.objectName() == "tools")
    find = next(b for b in w.toolbars() if b.objectName() == "find")
    assert w.a_word_index in bar.actions() and not w.a_word_index.icon().isNull()
    assert w.a_word_index not in find.actions()
    assert "a_word_index" in w._tb_defaults["tools"]  # (and Customize the toolbars can put it back there)
    w.close()
