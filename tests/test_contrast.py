"""El color del texto sobre el de una nota (core/contrast.py), por la fórmula de las WCAG."""

from py_pdftools.core import contrast


def test_the_formula():
    assert round(contrast.ratio("#000000", "#ffffff"), 1) == 21.0 and contrast.ratio("#777", "#777") == 1.0
    assert round(contrast.luminance("#ffffff"), 3) == 1.0 and contrast.luminance("#000") == 0.0
    # (the usual examples: grey #767676 on white is just 4.5:1)
    assert 4.5 <= contrast.ratio("#767676", "#ffffff") < 4.6


def test_the_text_chosen():
    for light in ("#ffeb3b", "#fffde7", "#a5d6a7", "#ffffff", "#ff9800"):
        assert contrast.text_on(light) == "#000000"
    for dark in ("#1e3a8a", "#000000", "#8e24aa", "#b71c1c"):
        assert contrast.text_on(dark) == "#ffffff"


def test_the_field_of_a_note(tmp_path, monkeypatch):
    import dataclasses

    import pymupdf
    from PySide6.QtWidgets import QApplication

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    doc.new_page()
    doc.save(tmp_path / "a.pdf")
    w = MainWindow()
    try:
        assert w.open_path(tmp_path / "a.pdf")
        for colour, text in (("#1e3a8a", "#ffffff"), ("#ffeb3b", "#000000")):
            note = dataclasses.replace(w.new_annotation("note", 0, (100, 100, 120, 120)), color=colour)
            w.canvas.edit_text(note, -1)
            editor = w.canvas._editor
            assert editor["item"].defaultTextColor().name() == text
            assert editor["frame"].brush().color().name() == colour  # (on the note's own colour)
            w.canvas.cancel_text()
    finally:
        w.maybe_discard = lambda: True
        w.close()
        w.deleteLater()
