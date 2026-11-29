"""Una fórmula de LaTeX como sello (annotate/formula.py, el diálogo, la herramienta Sello)."""

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication, QDialog

from py_pdftools.annotate import formula

needs_latex = pytest.mark.skipif(not formula.available(), reason="needs LaTeX (lualatex or pdflatex)")


def test_the_body():
    assert formula.body(r"\frac{a}{b}") == r"$\displaystyle \frac{a}{b}$"
    assert formula.body("$x$ and $y$") == "$x$ and $y$"
    assert formula.body(r"\begin{align*} a &= b \end{align*}").startswith(r"\begin{align*}")
    assert formula._error("! Undefined control sequence.\nl.5 \\fracc\n") == "Undefined control sequence. l.5 \\fracc"
    with pytest.raises(formula.FormulaError):
        formula.render("   ")


@needs_latex
def test_rendered():
    png, (w, h) = formula.render(r"\sum_{n=1}^{\infty} \frac{1}{n^2} = \frac{\pi^2}{6}", "#c62828")
    pix = pymupdf.Pixmap(png)
    assert pix.alpha and 40 < w < 200 and 15 < h < 80
    with pytest.raises(formula.FormulaError, match="Undefined control sequence"):
        formula.render(r"\fracc{1}{2}")


@needs_latex
def test_as_a_stamp(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.formula_dialog import FormulaDialog
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    doc.new_page()
    doc.save(tmp_path / "a.pdf")
    w = MainWindow()
    try:
        assert w.open_path(tmp_path / "a.pdf")
        d = FormulaDialog(r"E = mc^2", "#000000", w)
        assert d.show_preview() and not d.preview.pixmap().isNull()
        monkeypatch.setattr(d, "exec", lambda: QDialog.DialogCode.Accepted)
        assert w.ask_formula(d)
        assert w.prefs.style("stamp").stamp == "formula:E = mc^2"
        a = w.new_annotation("stamp", 0, (200, 200, 200, 200))
        assert a.kind == "stamp" and a.image and a.contents == "E = mc^2" and a.rect[2] - a.rect[0] > 10
        # Un error: el diálogo muestra lo que dice LaTeX
        bad = FormulaDialog(r"\fracc{1}", "#000000", w)
        assert not bad.show_preview() and "Undefined control sequence" in bad.preview.text()
    finally:
        w.maybe_discard = lambda: True
        w.close()
        w.deleteLater()
