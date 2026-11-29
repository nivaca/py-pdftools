"""La revisión de accesibilidad (core/accessibility.py, su diálogo, py-pdftools accessibility)."""

import pikepdf
import pymupdf
import pytest

from py_pdftools.core import accessibility as a11y


def plain(path):
    doc = pymupdf.open()
    for i in range(2):
        doc.new_page().insert_text((72, 100), f"Arma virumque cano, page {i + 1}", fontsize=14)
    doc[0].insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(72, 90, 200, 105), "uri": "https://a.b"})
    doc.save(path)
    return path


def tagged(path):
    """A PDF with a structure: H1, then H3 (a level skipped), a figure without alternative text, a table
    without header cells, an empty list; and its language and title shown."""
    plain(path)
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        def el(kind, kids=(), **keys):
            d = pikepdf.Dictionary(S=pikepdf.Name(kind), K=pikepdf.Array(list(kids)))
            for k, v in keys.items():
                d[f"/{k}"] = v
            return pdf.make_indirect(d)

        table = el("/Table", [el("/TR", [el("/TD")])])
        root = el("/Document", [el("/H1"), el("/H3"), el("/Figure"), el("/Figure", Alt=pikepdf.String("A map")),
                                table, el("/L")])
        pdf.Root.StructTreeRoot = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name.StructTreeRoot,
                                                                       K=root))
        pdf.Root.MarkInfo = pikepdf.Dictionary(Marked=True)
        pdf.Root.Lang = pikepdf.String("la")
        pdf.save(path)
    return path


def states(results):
    return {r.rule: r.state for r in results}


def test_a_plain_pdf(tmp_path):
    found = states(a11y.check(plain(tmp_path / "p.pdf")))
    assert found["tagged"] == a11y.FAIL and found["language"] == a11y.FAIL and found["display-title"] == a11y.FAIL
    assert found["text"] == a11y.PASS and found["unicode"] == a11y.PASS
    assert found["headings"] == a11y.NONE and found["links"] == a11y.MANUAL and found["tab-order"] == a11y.FAIL


def test_a_tagged_pdf(tmp_path):
    results = a11y.check(tagged(tmp_path / "t.pdf"))
    found = states(results)
    assert found["tagged"] == a11y.PASS and found["language"] == a11y.PASS
    assert found["headings"] == a11y.FAIL and "H1→H3" in next(r for r in results if r.rule == "headings").detail
    assert found["figures"] == a11y.FAIL and "1 of 2" in next(r for r in results if r.rule == "figures").detail
    assert found["tables"] == a11y.FAIL and found["lists"] == a11y.FAIL
    page = tmp_path / "report.html"
    page.write_text(a11y.report_html(results, "t.pdf"), encoding="utf-8")
    assert "Accessibility of t.pdf" in page.read_text() and "Failed" in page.read_text()


def test_scanned_pages(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_image(pymupdf.Rect(0, 0, 200, 200), pixmap=pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 20, 20), 0))
    doc.save(tmp_path / "s.pdf")
    assert states(a11y.check(tmp_path / "s.pdf"))["text"] == a11y.FAIL


def test_quick_fixes_in_the_window(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.accessibility_dialog import AccessibilityDialog
    from py_pdftools.gui.window import MainWindow

    w = MainWindow()
    try:
        assert w.open_path(plain(tmp_path / "p.pdf"))
        d = AccessibilityDialog(w)
        assert states(d.results)["language"] == a11y.FAIL
        assert d.apply_fix("language", "es-CO") and d.apply_fix("display-title") and d.apply_fix("tab-order")
        found = states(d.results)
        assert found["language"] == found["display-title"] == found["tab-order"] == a11y.PASS
        w.undo()  # (each fix, a step of the history)
        d.refresh()
        assert states(d.results)["tab-order"] == a11y.FAIL
        assert d.save_report(tmp_path / "r.html").read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
        d.deleteLater()
    finally:
        w.maybe_discard = lambda: True  # (the fixes not saved: no question)
        w.drop_work()
        w.close()
        w.deleteLater()


def test_command_line(tmp_path, capsys):
    from py_pdftools.cli import main

    assert main(["accessibility", str(plain(tmp_path / "p.pdf")), "--html", str(tmp_path / "r.html")]) == 1
    out = capsys.readouterr().out
    assert "✗ The language of the document is set" in out and (tmp_path / "r.html").is_file()
