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
    """The window learns which step it is in (core/progress.py): the pictures, by their pixels; the clean-up, the
    fonts and the writing, which can't be measured, said as such; the bar never going back."""
    from py_pdftools.core import progress

    heard = []
    monkeypatch.setattr(progress, "EVERY", 0)
    progress.listen(heard.append)
    try:
        reduce.reduce(heavy, tmp_path / "o.pdf", reduce.options_of("medium"))
    finally:
        progress.listen(None)
    names = list(dict.fromkeys(r.name for r in heard))
    assert names == ["Cleaning up", "Pictures", "Black and white pictures", "Fonts", "Page contents",
                     "Writing the file"]
    assert {r.whole() for r in heard if r.name in ("Cleaning up", "Fonts", "Writing the file")} == {-1}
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
    once, for the larger of its two showings (as PDFCraft measures: drawn for the smaller one, at 150 pixels, it
    would be at 75 dpi on the other page)."""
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
    assert {img[0] for img in images} == {images[0][0]} and images[0][2] == 300  # (2 in at 150 dpi)
    mask = images[0][1]
    assert mask and small.xref_get_key(mask, "Width")[1] == "300"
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


# ----------------------------------------------------------------- as PDFCraft does it

def _bits(w, h, draw):
    """A Pillow picture of one bit, white, with DRAW(image) on it."""
    from PIL import Image

    image = Image.new("1", (w, h), 1)
    draw(image)
    return image


def _letters(image):
    """Black bars like lines of text, with clean edges."""
    from PIL import ImageDraw

    d = ImageDraw.Draw(image)
    for y in range(40, image.height - 40, 60):
        d.rectangle((40, y, image.width - 40, y + 24), fill=0)


def _one_bit_pdf(path, image, inches, flate=True, stencil=False):
    """A page showing IMAGE (one bit) INCHES wide, stored with Flate (or with nothing)."""
    import zlib

    doc = pymupdf.open()
    page = doc.new_page()
    xref = doc.get_new_xref()
    kind = "/ImageMask true" if stencil else "/ColorSpace/DeviceGray/BitsPerComponent 1"
    doc.update_object(xref, f"<</Type/XObject/Subtype/Image/Width {image.width}/Height {image.height}{kind}>>")
    data = image.tobytes()
    doc.update_stream(xref, zlib.compress(data) if flate else data, compress=False)
    if flate:
        doc.xref_set_key(xref, "Filter", "/FlateDecode")
    page.insert_image(pymupdf.Rect(72, 72, 72 + inches * 72, 72 + inches * 72 * image.height / image.width), xref=xref)
    doc.save(path)
    return xref


def _same_look(a, b, dpi=72):
    return all(x.get_pixmap(dpi=dpi).samples == y.get_pixmap(dpi=dpi).samples
               for x, y in zip(pymupdf.open(a), pymupdf.open(b)))


@pytest.mark.parametrize("stencil", [False, True])
def test_one_bit_pictures_stored_as_g4_without_loss(tmp_path, stencil):
    """A picture of one bit, or a stencil mask, kept with Flate or with nothing, becomes CCITT G4 (several times
    smaller), and the page looks exactly as before; with the lossless level too."""
    path = tmp_path / "bits.pdf"
    _one_bit_pdf(path, _bits(800, 600, _letters), inches=4, flate=False, stencil=stencil)  # (200 dpi)
    out = tmp_path / "o.pdf"
    before, after = reduce.reduce(path, out, reduce.options_of("lossless"))
    small = pymupdf.open(out)
    xref = small[0].get_images()[0][0]
    assert small.xref_get_key(xref, "Filter")[1] == "/CCITTFaxDecode" and after < before / 3
    assert small.xref_get_key(xref, "Width")[1] == "800"
    assert _same_look(path, out)


def test_black_and_white_above_450_dpi_drawn_at_300_but_not_halftones(tmp_path):
    """Black and white shown above 450 dpi is drawn at 300 (each new pixel the sample that covers more of it);
    a halftone, which that would make solid, is left at its resolution."""
    path = tmp_path / "fine.pdf"
    _one_bit_pdf(path, _bits(2400, 1200, _letters), inches=4)  # (600 dpi)
    out = tmp_path / "o.pdf"
    reduce.reduce(path, out, reduce.options_of("medium"))
    assert widths(out) == [1200]  # (4 in at 300 dpi)

    def checkers(image):
        for y in range(image.height):
            for x in range(y % 2, image.width, 2):
                image.putpixel((x, y), 0)

    path = tmp_path / "halftone.pdf"
    _one_bit_pdf(path, _bits(1200, 400, checkers), inches=2)  # (600 dpi)
    reduce.reduce(path, out, reduce.options_of("medium"))
    assert widths(out) == [1200]
    # (and with the lossless level, nothing is drawn smaller)
    path = tmp_path / "fine.pdf"
    reduce.reduce(path, out, reduce.options_of("lossless"))
    assert widths(out) == [2400]


@pytest.mark.parametrize("mode", ["L", "RGB"])
def test_pictures_of_only_black_and_white_packed_to_one_bit(tmp_path, mode):
    """A grey or colour picture whose pixels are only black and white is stored in one bit, without loss."""
    from PIL import Image

    image = _bits(600, 400, _letters).convert(mode)
    path = tmp_path / "bw.pdf"
    doc = pymupdf.open()
    out = io_bytes = __import__("io").BytesIO()
    image.save(io_bytes, "PNG")
    doc.new_page().insert_image(pymupdf.Rect(72, 72, 360, 264), stream=out.getvalue())  # (4 in: 150 dpi)
    doc.save(path)
    target = tmp_path / "o.pdf"
    before, after = reduce.reduce(path, target, reduce.options_of("high"))
    small = pymupdf.open(target)
    xref = small[0].get_images()[0][0]
    assert small.xref_get_key(xref, "BitsPerComponent")[1] == "1" and after < before
    assert _same_look(path, target)
    assert Image  # (Pillow is there)


def test_tiny_and_cmyk_pictures_left_as_they_are(tmp_path):
    """As in PDFCraft: an icon not drawn smaller is not made a JPEG (it would blur), and a CMYK picture is not
    made RGB (its colours would change)."""
    path = tmp_path / "t.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(pymupdf.Rect(72, 72, 112, 112), pixmap=noisy(40, 40))  # (72 dpi, 1600 pixels)
    cmyk = pymupdf.Pixmap(pymupdf.csCMYK, noisy(600, 600))
    page.insert_image(pymupdf.Rect(72, 200, 144, 272), pixmap=cmyk)  # (600 dpi)
    doc.save(path)
    out = tmp_path / "o.pdf"
    reduce.reduce(path, out, reduce.options_of("small"))
    assert sorted(widths(out)) == [40, 600]
    assert _same_look(path, out)


def test_lossless_grey_with_png_predictors_when_smaller(tmp_path):
    """Pictures made grey without loss are kept with Flate and the PNG predictors when that is smaller (a smooth
    gradient: far smaller), and look the same."""
    path = tmp_path / "g.pdf"
    doc = pymupdf.open()
    w, h = 600, 400
    data = bytes(v for y in range(h) for x in range(w) for v in ((x * 255 // w), (y * 255 // h), 128))
    doc.new_page().insert_image(pymupdf.Rect(72, 72, 360, 264), pixmap=pymupdf.Pixmap(pymupdf.csRGB, w, h, data, 0))
    doc.save(path)
    out = tmp_path / "o.pdf"
    reduce.reduce(path, out, Options(dpi=0, quality=0, gray=True))
    small = pymupdf.open(out)
    xref = small[0].get_images()[0][0]
    assert "/Predictor 15" in small.xref_get_key(xref, "DecodeParms")[1]
    grey = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.Pixmap(pymupdf.csRGB, w, h, data, 0))
    assert pymupdf.Pixmap(small, xref).samples == grey.samples


def test_what_nothing_needs_is_taken_out(tmp_path):
    """Thumbnails, alternate pictures, a picture the page lists but never draws, and ASCII layers over streams go
    (as PDFCraft does); what is drawn stays, and the page looks the same."""
    import base64
    import zlib

    path = tmp_path / "c.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Kept text", fontsize=12)
    page.insert_image(pymupdf.Rect(72, 100, 144, 172), pixmap=noisy(100, 100, 1))
    drawn = page.get_images()[0][0]
    unused = doc.get_new_xref()
    doc.update_object(unused, "<</Type/XObject/Subtype/Image/Width 300/Height 300/ColorSpace/DeviceRGB"
                              "/BitsPerComponent 8>>")
    doc.update_stream(unused, noisy(300, 300, 2).samples)
    resources = int(doc.xref_get_key(page.xref, "Resources")[1].split()[0])  # (an object of its own, as MuPDF does)
    doc.xref_set_key(resources, "XObject/Unused", f"{unused} 0 R")
    thumb = doc.get_new_xref()
    doc.update_object(thumb, "<</Width 300/Height 300/ColorSpace/DeviceRGB/BitsPerComponent 8>>")
    doc.update_stream(thumb, noisy(300, 300, 3).samples)
    doc.xref_set_key(page.xref, "Thumb", f"{thumb} 0 R")
    doc.xref_set_key(drawn, "Alternates", f"[<</Image {thumb} 0 R>>]")
    # (the text of the page, in ASCII85 over Flate)
    content = page.get_contents()[0]
    doc.update_stream(content, base64.a85encode(zlib.compress(doc.xref_stream(content))) + b"~>", compress=False)
    doc.xref_set_key(content, "Filter", "[/ASCII85Decode/FlateDecode]")
    doc.save(path)
    out = tmp_path / "o.pdf"
    before, after = reduce.reduce(path, out, reduce.options_of("lossless"))
    small = pymupdf.open(out)
    assert small[0].get_text().strip() == "Kept text" and after < before / 3
    assert small.xref_get_key(small[0].xref, "Thumb")[0] == "null"
    assert [img[7] for img in small[0].get_images()] != [] and "Unused" not in [img[7] for img in small[0].get_images()]
    assert all(small.xref_get_key(img[0], "Alternates")[0] == "null" for img in small[0].get_images())
    assert small.xref_get_key(small[0].get_contents()[0], "Filter")[1] == "/FlateDecode"
    assert _same_look(path, out)


def test_measuring_decodes_no_picture(heavy, monkeypatch):
    """The resolutions are measured without decoding any picture: get_image_info(xrefs=True) decodes each one to
    know which it is, and a scanned book spent half a minute there, its bar standing still."""
    real = pymupdf.Page.get_image_info

    def checked(page, *args, **kwargs):
        assert not kwargs.get("xrefs") and not kwargs.get("hashes")
        return real(page, *args, **kwargs)

    monkeypatch.setattr(pymupdf.Page, "get_image_info", checked)
    doc = pymupdf.open(heavy)
    assert sorted(round(v) for v in reduce._shown_dpi(doc).values()) == [600, 600]


def test_the_bar_weighs_each_step_by_its_time_in_this_document(tmp_path, monkeypatch):
    """Each step's share of the bar is what it should take with this document: in a scan of one bit, the black
    and white pictures nearly all of it; in a book of grey pictures, the pictures."""
    from py_pdftools.core import progress

    def shares(path, level):
        heard = []
        monkeypatch.setattr(progress, "EVERY", 0)
        progress.listen(heard.append)
        try:
            reduce.reduce(path, tmp_path / "o.pdf", reduce.options_of(level))
        finally:
            progress.listen(None)
        return {r.name: r.end - r.start for r in heard if r.steps}

    path = tmp_path / "bits.pdf"
    _one_bit_pdf(path, _bits(4800, 6800, _letters), inches=8)  # (600 dpi)
    assert shares(path, "medium")["Black and white pictures"] > 0.8
    path = tmp_path / "grey.pdf"
    doc = pymupdf.open()
    for i in range(3):
        doc.new_page().insert_image(pymupdf.Rect(0, 0, 300, 300), pixmap=noisy(1500, 1500, i))
    doc.save(path)
    weights = shares(path, "medium")
    assert weights["Pictures"] > 0.6 and weights["Pictures"] == max(weights.values())
