"""El inspector de objetos (core/inspect.py, gui/inspector.py, py-pdftools audit)."""

import pikepdf
import pymupdf
import pytest

from py_pdftools.core import inspect


@pytest.fixture
def sample(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Arma virumque cano", fontsize=14)
    page.insert_image(pymupdf.Rect(72, 200, 172, 300), pixmap=pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 40, 40), 0))
    page.add_text_annot((300, 300), "A note")
    doc.save(tmp_path / "s.pdf")
    return tmp_path / "s.pdf"


def test_statistics_and_objects(sample):
    found = inspect.stats(sample)
    assert found.kinds["page"][0] == 1 and found.kinds["image"][0] == 1 and found.kinds["annot"][0] >= 1
    assert found.kinds["content"][0] >= 1 and found.objects > 5 and found.version.startswith("1.")
    with inspect.open_pdf(sample) as pdf:
        page = pdf.pages[0].obj
        keys = [k for k, _ in inspect.children(page)]
        assert "/MediaBox" in keys and "/Contents" in keys and keys == sorted(keys)
        assert inspect.summary(page).startswith("/Page") and inspect.kind_of(page) == "Dictionary"
        assert inspect.text_of(page).startswith(f"{page.objgen[0]} 0 obj\n<<") and "/Type /Page" in inspect.text_of(page)
        content = page.Contents if isinstance(page.Contents, pikepdf.Stream) else page.Contents[0]
        data, decoded = inspect.stream_data(content)
        assert decoded and "Tj" in inspect.readable(data) or "TJ" in inspect.readable(data)
        assert inspect.readable(bytes(range(256))) is None
        assert inspect.hex_dump(b"AB\x00").startswith("00000000  41 42 00")
        assert inspect.summary(pikepdf.Array([1, 2])) == "[2 items]"


def test_the_dialog(sample, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QFileDialog

    QApplication.instance() or QApplication([])
    from py_pdftools.gui.inspector import InspectorDialog

    d = InspectorDialog(sample)
    try:
        top = d.tree.topLevelItem(0)
        assert top.text(0) == "Trailer" and top.childCount() > 0  # (opened: its keys made)
        root = next(top.child(i) for i in range(top.childCount()) if top.child(i).text(0) == "/Root")
        root.setExpanded(True)
        assert root.childCount() and root.text(1).startswith("/Catalog")
        d.start.setCurrentIndex(1)  # (the pages)
        page = d.tree.topLevelItem(0)
        page.setExpanded(True)
        contents = next(page.child(i) for i in range(page.childCount()) if page.child(i).text(0) == "/Contents")
        d.tree.setCurrentItem(contents if contents.text(2) == "Stream" else contents)
        if contents.text(2) != "Stream":
            contents.setExpanded(True)
            d.tree.setCurrentItem(contents.child(0))
        assert d.save.isEnabled() and "BT" in d.data.toPlainText()
        out = tmp_path / "c.bin"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(out), ""))
        d.save_data()
        assert b"BT" in out.read_bytes()
        d.start.setCurrentIndex(2)  # (all the objects)
        assert d.tree.topLevelItemCount() > 5
        assert d.stats_table.rowCount() >= 4
    finally:
        d.done(0)
        d.deleteLater()


def test_command_line(sample, capsys):
    from py_pdftools.cli import main

    assert main(["audit", str(sample)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("PDF 1.") and "Pages" in out and "Pictures" in out
    assert main(["audit", str(sample), "--object", "1"]) == 0
    assert "1 0 obj" in capsys.readouterr().out
    assert main(["audit", str(sample), "--object", "9999"]) == 1
    assert "there is no object 9999" in capsys.readouterr().err
