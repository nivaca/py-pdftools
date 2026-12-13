"""Los trabajos largos dicen en qué paso van y cuánto llevan (core/progress.py): la censura, su comprobación, quitar
la información oculta, cambiar los colores, buscar texto solo cubierto; y lo que se calcula que tardará escribir un
archivo."""

from __future__ import annotations

import pymupdf
import pytest

from py_pdftools.core import progress


@pytest.fixture
def heard(monkeypatch):
    """The reports of the work, all of them (none left out for coming too soon)."""
    got = []
    monkeypatch.setattr(progress, "EVERY", 0)
    progress.listen(got.append)
    yield got
    progress.listen(None)


@pytest.fixture
def book(tmp_path):
    """Four pages of text, the second with a picture."""
    path = tmp_path / "book.pdf"
    doc = pymupdf.open()
    for i in range(4):
        page = doc.new_page()
        page.insert_text((72, 120), f"Secret words on page {i + 1}", fontsize=12)
        if i == 1:
            page.insert_image(pymupdf.Rect(72, 200, 272, 400), pixmap=pymupdf.Pixmap(pymupdf.csRGB, 400, 400,
                                                                                    bytes(400 * 400 * 3), 0))
    doc.save(path)
    return path


def steps_of(heard):
    return list(dict.fromkeys(r.name for r in heard if r.steps))


def counted(heard, name=""):
    return [(r.done, r.total) for r in heard if r.total and (not name or r.name == name)]


def never_back(heard):
    measured = [r.whole() for r in heard if r.whole() >= 0]
    return measured == sorted(measured)


@pytest.mark.parametrize("clean", [False, True])
def test_redaction_counts_its_pages_then_writes(book, tmp_path, heard, clean):
    from py_pdftools.redact import redact

    boxes = [redact.Box(page=n, rect=(60, 100, 400, 130)) for n in (0, 2, 3)]
    redact.write_redacted(book, boxes, tmp_path / "r.pdf", clean=clean)
    assert steps_of(heard) == ["Redacting the pages", *(["Cleaning up"] if clean else []), "Writing the file"]
    assert counted(heard, "Redacting the pages") == [(0, 3), (1, 3), (2, 3)]
    assert never_back(heard)
    heard.clear()
    # (the check after it, page by page)
    assert redact.check_redacted(book, tmp_path / "r.pdf", boxes) == []
    assert counted(heard) == [(0, 3), (1, 3), (2, 3)]


def test_removing_hidden_information_names_its_two_steps(book, tmp_path, heard):
    from py_pdftools.redact import redact

    redact.sanitize(book, tmp_path / "s.pdf", kinds={"metadata"})
    assert steps_of(heard) == ["Removing hidden information", "Writing the file"]
    assert {r.whole() for r in heard} == {-1}  # (neither can be measured: said so)


def test_colours_changed_page_by_page(book, tmp_path, heard):
    from py_pdftools.pages import recolor

    recolor.recolor(book, tmp_path / "g.pdf", 1)
    assert steps_of(heard) == ["Pages", "Writing the file"]
    assert counted(heard, "Pages") == [(n, 4) for n in range(4)]
    assert never_back(heard)
    # (the page with the picture weighs more: its pixels are converted)
    doc = pymupdf.open(book)
    assert recolor._pages_time(doc) > progress.LEAST + doc.page_count * recolor.PAGE


def test_covered_text_looked_for_page_by_page(book, heard):
    from py_pdftools.redact import covered

    covered.find(book, pages=[1, 3])
    assert [(r.done, r.total, r.what) for r in heard] == [(0, 2, "page 2"), (1, 2, "page 4")]


def test_writing_goes_by_objects_and_what_is_to_compress(tmp_path):
    """The time of writing a file: more objects, more time; streams without compression, more again, unless
    they were compressed before (RAW False); garbage=4 is the slower."""
    small, large = pymupdf.open(), pymupdf.open()
    small.new_page()
    for _ in range(50):
        large.new_page().insert_text((72, 72), "x")
    assert progress.writing(large) > progress.writing(small) > progress.LEAST
    xref = large.get_new_xref()
    large.update_object(xref, "<<>>")
    large.update_stream(xref, bytes(5_000_000), compress=False)
    assert progress.writing(large) > progress.writing(large, raw=False)
    assert progress.writing(large, thorough=True) != progress.writing(large, thorough=False)
