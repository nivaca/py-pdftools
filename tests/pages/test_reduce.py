"""A smaller copy (pages/reduce.py, File > Save a copy > Smaller, py-pdftools reduce): pictures drawn again
at a lower resolution only when they are shown above it; the text kept; nothing made bigger; protection
kept; where the bytes go; and the window and the command line."""

from __future__ import annotations

import pymupdf
import pytest

from py_pdftools.pages import reduce
from py_pdftools.pages.reduce import Options


def noisy(w, h, seed=1):
    import random

    rnd = random.Random(seed)
    data = bytes(rnd.randrange(256) for _ in range(w * h * 3))
    return pymupdf.Pixmap(pymupdf.csRGB, w, h, data, 0)


@pytest.fixture
def heavy(tmp_path):
    """Two pages, each with a picture of 1200 × 800 pixels shown 2 inches wide (600 dpi), and text."""
    path = tmp_path / "heavy.pdf"
    doc = pymupdf.open()
    for i in range(2):
        page = doc.new_page()
        page.insert_text((72, 72), f"Words on page {i + 1}", fontsize=12)
        page.insert_image(pymupdf.Rect(72, 100, 216, 196), pixmap=noisy(1200, 800, i))
    doc.save(path)
    return path


def widths(path):
    doc = pymupdf.open(path)
    return [img[2] for page in doc for img in page.get_images()]


def test_levels(heavy, tmp_path):
    sizes = {}
    for key, *_ in reduce.LEVELS:
        out = tmp_path / f"{key}.pdf"
        before, after = reduce.reduce(heavy, out, reduce.options_of(key))
        assert before == heavy.stat().st_size and after == out.stat().st_size
        sizes[key] = after
        assert [p.get_text().strip() for p in pymupdf.open(out)] == ["Words on page 1", "Words on page 2"]
    assert sizes["small"] < sizes["medium"] < sizes["high"] < heavy.stat().st_size
    assert sizes["lossless"] <= heavy.stat().st_size
    assert widths(tmp_path / "medium.pdf") == [300, 300]  # (2 pulgadas a 150 ppp)
    assert widths(tmp_path / "lossless.pdf") == [1200, 1200]



def test_its_steps_are_reported_in_order(heavy, tmp_path, monkeypatch):
    """The window learns which step it is in (core/progress.py): the pictures, by their pixels; the fonts and
    the writing, which can't be measured, said as such; the bar never going back."""
    from py_pdftools.core import progress

    heard = []
    monkeypatch.setattr(progress, "EVERY", 0)
    progress.listen(heard.append)
    try:
        reduce.reduce(heavy, tmp_path / "o.pdf", reduce.options_of("medium"))
    finally:
        progress.listen(None)
    names = list(dict.fromkeys(r.name for r in heard))
    assert names == ["Pictures", "Fonts", "Page contents", "Writing the file"]
    assert {r.whole() for r in heard if r.name in ("Fonts", "Writing the file")} == {-1}
    measured = [r.whole() for r in heard if r.whole() >= 0]
    assert measured == sorted(measured) and measured[-1] < 1
    # (two pictures of the same size: the second begins at half the pixels)
    assert [r.share for r in heard if r.name == "Pictures" and r.total] == [0, 0.5]

def test_page_content_untouched(tmp_path):
    """A fill colour set by 'sc' without a 'cs' before it (the starting colour space, DeviceGray: legal) stays.
    MuPDF's rewrite_images, used before, passed the page through its filter, which dropped it: a white box
    behind a logo came out black. The content stream is now never rewritten."""
    path = tmp_path / "sc.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=300)
    page.insert_image(pymupdf.Rect(150, 150, 250, 250), pixmap=noisy(900, 900))  # (648 dpi: to be reduced)
    xref = page.get_contents()[-1]
    doc.update_stream(xref, b"0.5 g 0 0 300 300 re f q 1 sc 20 20 100 100 re f Q\n" + doc.xref_stream(xref))
    doc.save(path)
    content = pymupdf.open(path)[0].read_contents()
    out = tmp_path / "o.pdf"
    reduce.reduce(path, out, reduce.options_of("medium"))
    small = pymupdf.open(out)
    assert small[0].get_pixmap().pixel(60, 240) == (255, 255, 255)  # (the box, white)
    assert pymupdf.open(path)[0].read_contents() == content
    assert small[0].read_contents() == content and widths(out) == [208]  # (100 points: 1.39 in at 150 dpi)


def test_soft_masks_and_shared_pictures(tmp_path):
    """A picture with a soft mask keeps it (made as small as the picture); one shown on two pages is reduced
    once, at the sharpest of the two."""
    path = tmp_path / "m.pdf"
    doc = pymupdf.open()
    pic = noisy(800, 800)
    alpha = pymupdf.Pixmap(pymupdf.csGRAY, 800, 800, bytes([255 if (i // 800) < 400 else 0
                                                              for i in range(800 * 800)]), 0)
    masked = pymupdf.Pixmap(pic, alpha)
    first = doc.new_page()
    first.insert_image(pymupdf.Rect(72, 72, 216, 216), pixmap=masked)  # (2 in: 400 dpi)
    xref = first.get_images()[0][0]
    doc.new_page().insert_image(pymupdf.Rect(72, 72, 144, 144), xref=xref)  # (1 in: 800 dpi)
    doc.save(path)
    before = [p.get_pixmap(dpi=50) for p in pymupdf.open(path)]
    out = tmp_path / "o.pdf"
    reduce.reduce(path, out, reduce.options_of("medium"))
    small = pymupdf.open(out)
    images = [img for p in small for img in p.get_images(full=True)]
    assert {img[0] for img in images} == {images[0][0]} and images[0][2] == 150  # (1 in at 150 dpi)
    mask = images[0][1]
    assert mask and small.xref_get_key(mask, "Width")[1] == "150"
    for page, old in zip(small, before):
        new = page.get_pixmap(dpi=50)
        # (the masked half transparent, as before: the page shows white there)
        assert new.pixel(new.width // 2 - 5, new.height // 2 + 15)[:3] == old.pixel(old.width // 2 - 5,
                                                                                     old.height // 2 + 15)[:3]


def test_pictures_already_small_are_left(tmp_path):
    path = tmp_path / "s.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_image(pymupdf.Rect(72, 72, 360, 264), pixmap=noisy(400, 266))  # (100 dpi)
    doc.save(path)
    reduce.reduce(path, tmp_path / "o.pdf", reduce.options_of("medium"))
    assert widths(tmp_path / "o.pdf") == [400]


def test_never_bigger_and_in_place(tmp_path, heavy):
    plain = tmp_path / "plain.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "x")
    doc.save(plain, garbage=4, deflate=True, use_objstms=1)
    before, after = reduce.reduce(plain, tmp_path / "o.pdf", Options(0, 0, False, False))
    assert after <= before and (tmp_path / "o.pdf").stat().st_size <= before
    size = heavy.stat().st_size
    reduce.reduce(heavy, heavy, reduce.options_of("small"))
    assert heavy.stat().st_size < size


def test_grey_and_protected(heavy, tmp_path):
    from py_pdftools.core import protection

    locked = tmp_path / "locked.pdf"
    protection.protect(heavy, locked, open_password="pw")
    out = tmp_path / "o.pdf"
    reduce.reduce(locked, out, Options(150, 75, True), "pw")
    assert pymupdf.open(out).needs_pass
    doc = pymupdf.open(out)
    doc.authenticate("pw")
    assert doc[0].get_images()[0][5] in ("DeviceGray", "ICCBased") and pymupdf.Pixmap(
        doc, doc[0].get_images()[0][0]).n == 1
    with pytest.raises(reduce.ReduceError):
        reduce.reduce(locked, out, Options())


def test_where_the_bytes_go(heavy):
    found = reduce.where(heavy)
    assert set(found) == {k for k, _ in reduce.KINDS}
    assert sum(found.values()) == heavy.stat().st_size
    assert found["images"] > 0.9 * heavy.stat().st_size


def test_command_line(heavy, tmp_path):
    from py_pdftools.cli import main

    out = tmp_path / "c.pdf"
    assert main(["reduce", str(heavy), "-o", str(out), "--dpi", "100"]) == 0
    assert widths(out) == [200, 200]
    assert main(["reduce", str(tmp_path / "missing.pdf"), "-o", str(out)]) == 1


def test_in_the_window(heavy, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.reduce_dialog import ReduceDialog
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(heavy)
        d = ReduceDialog(reduce.where(heavy))
        d.buttons["small"].setChecked(True)
        d.gray.setChecked(True)
        assert d.options() == Options(96, 60, True, True)
        out = tmp_path / "o.pdf"
        w.ask_reduce = lambda found: Options(150, 75)
        w.ask_new_pdf = lambda title, name: out
        assert w.save_smaller_dialog()
        assert out.stat().st_size < heavy.stat().st_size and "% less" in w.statusBar().currentMessage()
    finally:
        w.close()


def scanned_text(path, light=None):
    """A page that is a grey JPEG of text at 300 dpi, as photocopied; LIGHT: a darker band across the bottom
    half (uneven light), where the paper is darker than the ink at the top."""
    import io

    from PIL import Image

    src = pymupdf.open()
    page = src.new_page()
    for i in range(20):
        page.insert_text((60, 80 + i * 34), f"The quick brown fox jumps over the lazy dog {i}", fontsize=14)
    pix = page.get_pixmap(dpi=300, colorspace=pymupdf.csGRAY)
    image = Image.frombytes("L", (pix.width, pix.height), pix.samples).point(lambda v: round(v * 0.8 + 40))
    if light:
        dark = image.crop((0, image.height // 2, image.width, image.height)).point(lambda v: round(v * 0.45))
        image.paste(dark, (0, image.height // 2))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85)
    doc = pymupdf.open()
    doc.new_page().insert_image(doc[0].rect, stream=out.getvalue())
    doc.save(path)
    return path


def words_read(path):
    """The share of dark pixels of the first page, drawn small: text is a few per cent, a blot much more."""
    pix = pymupdf.open(path)[0].get_pixmap(dpi=50, colorspace=pymupdf.csGRAY)
    return sum(1 for v in pix.samples if v < 128) / len(pix.samples)


def test_text_scans_in_black_and_white(tmp_path):
    from PIL import Image

    path = scanned_text(tmp_path / "scan.pdf")
    out = tmp_path / "bw.pdf"
    before, after = reduce.reduce(path, out, reduce.options_of("bitonal"))
    assert after < before / 5  # (far smaller)
    doc = pymupdf.open(out)
    xref = doc[0].get_images()[0][0]
    assert doc.xref_get_key(xref, "BitsPerComponent")[1] == "1"
    assert doc.xref_get_key(xref, "Filter")[1] == "/CCITTFaxDecode"
    # Blanco donde había papel, negro donde había tinta: lo mismo que el original, sin el gris
    original = pymupdf.open(path)[0].get_pixmap(dpi=72, colorspace=pymupdf.csGRAY)
    made = doc[0].get_pixmap(dpi=72, colorspace=pymupdf.csGRAY)
    assert sum(made.samples) / len(made.samples) > sum(original.samples) / len(original.samples)
    assert 0.002 < words_read(out) < 0.1
    # (a photograph is left as it is; so is everything with the levels that keep the pictures)
    photo = Image.frombytes("L", (300, 300), noisy(300, 300).samples[::3])
    assert reduce.photograph(photo) and not reduce.photograph(Image.new("L", (100, 100), 255))
    assert not reduce.photograph(Image.open(__import__("io").BytesIO(pymupdf.open(path)[0].get_pixmap(
        colorspace=pymupdf.csGRAY).tobytes("png"))))


def test_uneven_light(tmp_path):
    """With a darker half, one grey for all makes that half a black blot; the grey of each part doesn't."""
    path = scanned_text(tmp_path / "scan.pdf", light=True)
    reduce.reduce(path, tmp_path / "otsu.pdf", reduce.options_of("bitonal"))
    reduce.reduce(path, tmp_path / "even.pdf", reduce.options_of("bitonal-uneven"))
    assert words_read(tmp_path / "otsu.pdf") > 0.3  # (a blot)
    assert 0.002 < words_read(tmp_path / "even.pdf") < 0.1
    assert pymupdf.open(tmp_path / "even.pdf")[0].search_for("fox") == []  # (still a picture: no text made)
