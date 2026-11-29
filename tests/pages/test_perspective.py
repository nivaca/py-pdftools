"""Las fotos de páginas enderezadas (pages/perspective.py, combine.from_images, el diálogo de las esquinas)."""

import pymupdf
import pytest
from PIL import Image, ImageDraw

from py_pdftools.pages import combine, perspective

TRUE = ((380, 60), (860, 110), (920, 860), (300, 820))  # (where the page is in the photo)


def page_picture() -> Image.Image:
    """A page, straight: lines of ink across it."""
    page = Image.new("RGB", (700, 900), (236, 233, 226))
    d = ImageDraw.Draw(page)
    for i in range(14):
        d.rectangle((60, 80 + i * 55, 640, 86 + i * 55), fill=(25, 25, 25))
    return page


def _coefficients(target, source):
    """The 8 numbers of Pillow's perspective transform: from points of the result to points of the source."""
    import numpy

    rows = []
    for (x, y), (u, v) in zip(target, source):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
    return numpy.linalg.solve(numpy.array(rows, float), numpy.array(source, float).reshape(8)).tolist()


@pytest.fixture
def photo(tmp_path):
    """The page photographed at a slant on a dark table (its corners at TRUE)."""
    pytest.importorskip("numpy")
    page = page_picture()
    w, h = page.size
    coeffs = _coefficients(TRUE, ((0, 0), (w, 0), (w, h), (0, h)))
    photo = page.transform((1200, 900), Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BICUBIC,
                           fillcolor=(55, 45, 38))
    path = tmp_path / "photo.jpg"
    photo.save(path, quality=92)
    return path


def straight_lines(image: Image.Image) -> bool:
    """Whether the dark lines of IMAGE run level: the first dark row in three columns at the same height."""
    gray = image.convert("L")
    tops = []
    for x in (gray.width // 5, gray.width // 2, gray.width * 4 // 5):
        tops.append(next(y for y in range(gray.height) if gray.getpixel((x, y)) < 100))
    return max(tops) - min(tops) <= gray.height * 0.015


def test_corners_found_and_flattened(photo):
    found = perspective.find_corners(Image.open(photo))
    assert found is not None
    for (x, y), (tx, ty) in zip(found, TRUE):
        assert abs(x - tx) < 12 and abs(y - ty) < 12
    import io

    flat = Image.open(io.BytesIO(perspective.straightened(photo)))
    assert straight_lines(flat)
    assert flat.height > flat.width  # (a page standing, as it was)
    # Una foto sin página (toda igual) no se toca
    assert perspective.find_corners(Image.new("RGB", (300, 200), (200, 200, 200))) is None
    assert not perspective.convex(((0, 0), (10, 10), (10, 0), (0, 10)))  # (crossed)


def test_in_a_new_pdf(photo, tmp_path):
    out = tmp_path / "o.pdf"
    assert combine.from_images([photo], out, straighten=True) == 1
    page = pymupdf.open(out)[0]
    assert page.rect.height > page.rect.width  # (the page only, not the landscape photo)
    combine.from_images([photo], tmp_path / "plain.pdf")
    assert pymupdf.open(tmp_path / "plain.pdf")[0].rect.width > pymupdf.open(tmp_path / "plain.pdf")[0].rect.height
    # Con esquinas dadas a mano: un recorte (aquí, la mitad izquierda de la foto)
    combine.from_images([photo], tmp_path / "hand.pdf", corners={str(photo): ((0, 0), (600, 0), (600, 900), (0, 900))})
    hand = pymupdf.open(tmp_path / "hand.pdf")[0].rect
    assert abs(hand.width / hand.height - 600 / 900) < 0.02


def test_the_dialog(photo, monkeypatch):
    from PySide6.QtWidgets import QApplication, QDialog

    QApplication.instance() or QApplication([])
    from py_pdftools.gui.combine_dialog import ImagesDialog
    from py_pdftools.gui.corners_dialog import CornersDialog

    d = CornersDialog(photo)
    assert d.found and d.ok.isEnabled()
    for (x, y), (tx, ty) in zip(d.corners(), TRUE):
        assert abs(x - tx) < 12 and abs(y - ty) < 12
    d.handles[0].setPos(1100, 880)  # (crossed: no page)
    assert not d.ok.isEnabled()
    d.place(TRUE)
    assert d.ok.isEnabled()
    images = ImagesDialog(ocr=False)
    images.add_paths([photo, photo.with_name("other.jpg")])
    images.tree.setCurrentItem(images.tree.topLevelItem(0))
    d.following.setChecked(True)
    monkeypatch.setattr(d, "exec", lambda: QDialog.DialogCode.Accepted)
    assert images.set_corners(d)
    assert set(images.options()["corners"]) >= {str(photo)}
    assert "(corners set)" in images.tree.topLevelItem(0).text(0)
    d.deleteLater()
    images.deleteLater()
