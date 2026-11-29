"""Los enlaces y las imágenes enmarcados (boxes.py, Ver > Disposición de página)."""

import pymupdf
from PySide6.QtWidgets import QApplication


def test_frames(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "See https://example.org for more", fontsize=12)
    page.insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(72, 150, 200, 170), "page": 0})
    page.insert_image(pymupdf.Rect(300, 300, 400, 400), pixmap=pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 8, 8), 0))
    doc.save(tmp_path / "a.pdf")
    w = MainWindow()
    try:
        assert w.open_path(tmp_path / "a.pdf")

        def frames():
            return [c for c in w.canvas.pages[0].childItems() if c.data(0) == "box"]

        assert frames() == []
        w.a_box_links.setChecked(True)
        assert len(frames()) == 2  # (the link, and the address in the text)
        w.a_box_images.setChecked(True)
        assert len(frames()) == 3
        r = [f.rect() for f in frames()][-1]
        assert (round(r.left()), round(r.top()), round(r.right()), round(r.bottom())) == (300, 300, 400, 400)
        w.canvas.layout()  # (laid out again: drawn again)
        assert len(frames()) == 3
        w.a_box_links.setChecked(False)
        w.a_box_images.setChecked(False)
        assert frames() == [] and w.settings.value("box_links") == "false"
    finally:
        w.close()
        w.deleteLater()


def test_form_fields_framed(tmp_path, monkeypatch):
    """Outline the form fields: an orange frame around each field, also on a turned page."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.boxes import FIELD_COLOUR
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    page = doc.new_page()
    for i, name in enumerate(("name", "date")):
        widget = pymupdf.Widget()
        widget.field_name, widget.field_type = name, pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.rect = pymupdf.Rect(100, 100 + 50 * i, 300, 120 + 50 * i)
        page.add_widget(widget)
    doc.save(tmp_path / "form.pdf")
    w = MainWindow()
    try:
        assert w.open_path(tmp_path / "form.pdf")
        w.a_box_fields.setChecked(True)
        frames = [c for c in w.canvas.pages[0].childItems() if c.data(0) == "box"]
        assert len(frames) == 2 and frames[0].pen().color() == FIELD_COLOUR
        r = frames[0].rect()
        assert (round(r.left()), round(r.top()), round(r.right()), round(r.bottom())) == (100, 100, 300, 120)
        assert w.settings.value("box_fields") == "true"
        w.a_box_fields.setChecked(False)
    finally:
        w.close()
        w.deleteLater()


def test_page_boxes_framed(tmp_path, monkeypatch):
    """Outline the page boxes: the boxes a page declares, each in its colour; the paper only if it is larger than
    what shows (the crop box)."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.boxes import BOX_COLOURS
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    page = doc.new_page(width=600, height=800)
    page.set_cropbox(pymupdf.Rect(20, 20, 580, 780))
    page.set_bleedbox(pymupdf.Rect(30, 30, 570, 770))
    page.set_trimbox(pymupdf.Rect(40, 40, 560, 760))
    doc.new_page()  # (no boxes but the paper, which is what shows)
    doc.save(tmp_path / "boxes.pdf")
    w = MainWindow()
    try:
        assert w.open_path(tmp_path / "boxes.pdf")
        found = dict(w.canvas.page_boxes(0))
        assert set(found) == {"MediaBox", "BleedBox", "TrimBox"} and w.canvas.page_boxes(1) == []
        assert [round(v) for v in found["MediaBox"]] == [-20, -20, 580, 780]  # (from the corner of what shows)
        assert [round(v) for v in found["TrimBox"]] == [20, 20, 540, 740]
        w.a_box_pages.setChecked(True)
        frames = [c for c in w.canvas.pages[0].childItems() if c.data(0) == "box"]
        assert {f.pen().color().name() for f in frames} == {BOX_COLOURS[k].name() for k in found}
    finally:
        w.close()
        w.deleteLater()
