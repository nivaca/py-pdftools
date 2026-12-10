"""SyncTeX (core/synctex.py, gui/syncing.py): de la página a la fuente y de la fuente a la página."""

import shutil
import subprocess
from pathlib import Path

import pymupdf
import pytest

from py_pdftools.core import synctex

TEX = r"""\documentclass{article}
\begin{document}
First paragraph line one.

Second paragraph, on line five.

\newpage
Page two text on line eight.
\end{document}
"""
needs_tex = pytest.mark.skipif(not (synctex.program() and shutil.which("pdflatex")),
                               reason="needs TeX Live (pdflatex and synctex)")


@pytest.fixture
def compiled(tmp_path):
    (tmp_path / "doc.tex").write_text(TEX)
    subprocess.run(["pdflatex", "-synctex=1", "-interaction=batchmode", "doc.tex"], cwd=tmp_path,
                   capture_output=True, timeout=120)
    return tmp_path / "doc.pdf"


def test_places_and_editors(tmp_path):
    from py_pdftools.gui.navigation import split_place

    assert synctex.parse_place("src:12:doc.tex") == (12, 0, "doc.tex")
    assert synctex.parse_place("src:12:3:doc.tex") == (12, 3, "doc.tex")
    assert synctex.parse_place("src:12 /a/b c.tex") == (12, 0, "/a/b c.tex")  # (as Okular)
    assert synctex.parse_place("page=3") is None
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF")
    assert split_place(f"{pdf}#src:8:0:{tmp_path}/a.tex") == (str(pdf), {"src": (8, 0, f"{tmp_path}/a.tex")})
    source = synctex.Source(Path("/a b/c.tex"), 4)
    path = str(source.file)  # (as the system writes it: with backslashes on Windows)
    assert synctex.editor_command("kate", source) == ["kate", "--line", "4", path]
    assert synctex.editor_command("myedit -n {line} '{file}'", source) == ["myedit", "-n", "4", path]
    with pytest.raises(synctex.SyncTexError):
        synctex.editor_command("", source)
    assert synctex.sync_file(pdf) is None and not synctex.available(pdf)


@needs_tex
def test_both_ways(compiled):
    assert synctex.available(compiled)
    words = pymupdf.open(compiled)[1].search_for("Page two")[0]
    (spot,) = synctex.to_pdf(compiled, compiled.with_suffix(".tex"), 8)
    assert spot.page == 1 and spot.rect[1] < words.y1 and spot.rect[3] > words.y0  # (the line of those words)
    source = synctex.to_source(compiled, 1, words.x0 + 5, (words.y0 + words.y1) / 2)
    assert source.file == compiled.with_suffix(".tex") and source.line == 8


@needs_tex
def test_in_the_window(compiled, tmp_path, monkeypatch):
    from PySide6.QtCore import QPointF
    from PySide6.QtWidgets import QApplication

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    w = MainWindow()
    try:
        assert w.open_path(compiled, {"src": (8, 0, str(compiled.with_suffix(".tex")))})
        assert w.page == 1  # (the page that line made)
        opened = []
        monkeypatch.setattr(synctex, "open_editor", lambda editor, source: opened.append(source))
        words = w.doc[0].search_for("Second paragraph")[0]
        assert w.go_to_source(0, QPointF(words.x0 + 5, (words.y0 + words.y1) / 2))
        assert opened and opened[0].line == 5
    finally:
        w.drop_work()
        w.close()
        w.deleteLater()


def test_only_a_local_source_goes_to_the_editor(tmp_path, monkeypatch):
    # Lo que diga el .synctex.gz: solo un archivo que exista en esta máquina llega al editor.
    (tmp_path / "doc.tex").write_text("x")
    (tmp_path / "sub").mkdir()
    pdf = tmp_path / "doc.pdf"
    said = {}
    monkeypatch.setattr(synctex, "_run", lambda args, cwd: {"Input": [said["input"]], "Line": ["3"]})
    said["input"] = "./doc.tex"
    assert synctex.to_source(pdf, 0, 1, 1) == synctex.Source(tmp_path / "doc.tex", 3, -1)
    said["input"] = str(tmp_path / "doc.tex")
    assert synctex.to_source(pdf, 0, 1, 1).file == tmp_path / "doc.tex"
    for name in ("/ssh:host:/home/x/doc.tex", "/ssh:host:" + str(tmp_path / "doc.tex"), "//host/share/doc.tex",
                 "\\\\host\\share\\doc.tex", "missing.tex", "sub"):
        said["input"] = name
        with pytest.raises(synctex.SyncTexError, match="not there"):
            synctex.to_source(pdf, 0, 1, 1)
