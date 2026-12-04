"""La seguridad para imprenta (core/printcheck.py, tools/printcheck.py): un PDF/X con todo lo que la prensa
mira (tinta plana, perfil ICC, sobreimpresión, imagen CMYK y JPEG, fuente incrustada, cajas de sangrado y de
corte, perfil de salida, XMP, etiquetas) sale entero de lo que no debería tocar su contenido, hecho con una
ventana del programa y guardado por sus caminos reales; cada daño que importa a la prensa se detecta; y un
guardado interrumpido deja el original como estaba."""

from __future__ import annotations

import importlib.util
import io
import shutil
import sys
from pathlib import Path

import pikepdf
import pymupdf
import pytest
from PIL import ImageCms

from py_pdftools.core import printcheck

ROOT = Path(__file__).resolve().parent.parent


def tool():
    """tools/printcheck.py, as a module (once: its dataclasses look for it in sys.modules)."""
    if "printcheck_tool" in sys.modules:
        return sys.modules["printcheck_tool"]
    spec = importlib.util.spec_from_file_location("printcheck_tool", ROOT / "tools" / "printcheck.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["printcheck_tool"] = module
    spec.loader.exec_module(module)
    return module


def make_press_pdf(path, pages=3):
    """A PDF/X-4 of PAGES pages with what a press looks at (see the module); each page a little different."""
    path = Path(path)
    doc = pymupdf.open()
    font = pymupdf.Font("helv")
    rgb = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 32, 32), False)
    for y in range(32):
        for x in range(32):
            rgb.set_pixel(x, y, (x * 8, y * 8, 128))
    jpg = rgb.tobytes("jpg")
    for n in range(pages):
        page = doc.new_page(width=612, height=792)
        page.insert_font(fontname="F1", fontbuffer=font.buffer)
        page.insert_text((60, 300), f"Camera-ready page {n + 1}", fontname="F1", fontsize=24)
        page.insert_image(pymupdf.Rect(60, 150, 160, 250), stream=jpg)
    data = doc.tobytes()
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    with pikepdf.open(io.BytesIO(data)) as pdf:
        profile = pdf.make_stream(icc, N=3)
        spot_fn = pdf.make_indirect(pikepdf.Dictionary(FunctionType=2, Domain=[0, 1], C0=[0, 0, 0, 0],
                                                       C1=[0, 0.91, 0.76, 0], N=1))
        spot = pikepdf.Array([pikepdf.Name.Separation, pikepdf.Name("/PANTONE 185 C"), pikepdf.Name.DeviceCMYK,
                              spot_fn])
        cmyk = bytes([(x * 8) % 256 if c == 0 else (y * 8) % 256 if c == 1 else 40 if c == 2 else 10
                      for y in range(16) for x in range(16) for c in range(4)])
        for n, page in enumerate(pdf.pages):
            res = page.obj.Resources
            res.ColorSpace = pikepdf.Dictionary(CS1=spot, CS2=pikepdf.Array([pikepdf.Name.ICCBased, profile]))
            res.ExtGState = pikepdf.Dictionary(GS1=pikepdf.Dictionary(Type=pikepdf.Name.ExtGState, OP=True,
                                                                      op=True, OPM=1))
            res.XObject.Im2 = pdf.make_stream(cmyk, Type=pikepdf.Name.XObject, Subtype=pikepdf.Name.Image,
                                              Width=16, Height=16, ColorSpace=pikepdf.Name.DeviceCMYK,
                                              BitsPerComponent=8)
            extra = (b"q /GS1 gs /CS1 cs 1 sc 50 600 200 100 re f Q\n"
                     b"q /CS2 cs 0.2 0.4 0.6 sc 300 600 200 100 re f Q\n"
                     b"q 0 0 0 1 k 50 450 500 50 re f Q\n"
                     b"q /GS1 gs 0 0 0 1 k 120 620 60 60 re f Q\n"
                     b"q 0.1 0.2 0.3 0.4 k 1 0 0 0 K 4 w 60 400 m 500 400 l S Q\n"
                     b"q 100 0 0 100 200 150 cm /Im2 Do Q\n"
                     + f"q 0 0 0 1 k {100 + 60 * n} 80 40 40 re f Q\n".encode())
            page.contents_add(pdf.make_stream(extra), prepend=False)
            page.obj.TrimBox = [9, 9, 603, 783]
            page.obj.BleedBox = [0, 0, 612, 792]
        pdf.Root.OutputIntents = pikepdf.Array([pdf.make_indirect(pikepdf.Dictionary(
            Type=pikepdf.Name.OutputIntent, S=pikepdf.Name.GTS_PDFX, OutputConditionIdentifier="FOGRA39",
            RegistryName="http://www.color.org", DestOutputProfile=profile))])
        # Etiquetas: un Document con un P y una Figure por página
        kids = pikepdf.Array()
        tree = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name.StructTreeRoot))
        top = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name.StructElem, S=pikepdf.Name.Document, P=tree))
        for page in pdf.pages:
            for kind in ("/P", "/Figure"):
                kids.append(pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name.StructElem,
                                                                  S=pikepdf.Name(kind), P=top, Pg=page.obj)))
        top.K = kids
        tree.K = pikepdf.Array([top])
        tree.RoleMap = pikepdf.Dictionary(Para=pikepdf.Name.P)
        pdf.Root.StructTreeRoot = tree
        pdf.Root.MarkInfo = pikepdf.Dictionary(Marked=True)
        pdf.Root.Lang = pikepdf.String("en")
        with pdf.open_metadata(set_pikepdf_as_editor=False) as meta:
            meta["pdfx:GTS_PDFXVersion"] = "PDF/X-4"
            meta["dc:title"] = "Press test"
        pdf.docinfo["/GTS_PDFXVersion"] = "PDF/X-4"
        pdf.docinfo["/Trapped"] = pikepdf.Name.False_
        pdf.docinfo["/Title"] = "Press test"
        pdf.save(path)
    return path


@pytest.fixture
def press(tmp_path):
    return make_press_pdf(tmp_path / "press.pdf")


@pytest.fixture
def window(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = tool().make_window()
    yield w
    w.annotations = w.saved = []
    w.drop_work()
    w.close()


def test_the_file_is_what_it_should_be(press):
    with pymupdf.open(press) as doc:
        from py_pdftools.core import pressfile

        assert pressfile.signs(doc) == ["pdfx", "spot", "bleed"]
    assert printcheck.compare(press, press) == []
    if printcheck.qpdf_check(press) is not None:
        assert printcheck.qpdf_check(press) == 0


@pytest.mark.parametrize("apart", [False, True], ids=["ordinary", "apart"])
def test_every_safe_action_leaves_it_whole(window, press, tmp_path, apart):
    """Each action of tools/printcheck.py, with the annotations in the PDF and apart: nothing reported."""
    t = tool()
    found = {}
    for action in t.actions():
        if action.apart != apart and action.expect == "pages":
            continue
        work = tmp_path / action.name.replace(" ", "-").replace(",", "") / "press.pdf"
        work.parent.mkdir()
        shutil.copy2(press, work)
        problems = t.check(window, action, press, work, dpi=50, max_pages=10, separations=None)
        if problems:
            found[action.name] = problems
    assert found == {}


def test_turned_pages_are_reported(window, press, tmp_path):
    """What an action changes is seen: the page turned (left out above), and only that one."""
    from py_pdftools.pages import arrange

    work = tmp_path / "turned" / "press.pdf"
    work.parent.mkdir()
    shutil.copy2(press, work)
    assert window.open_path(work)
    window.press_off()
    assert window.arrange_pages(arrange.Rotate(pages=(2,), angle=90), ask=False) and window.save()
    found = printcheck.compare(press, work, dpi=50, separations=False)
    assert [(d.page, d.aspect) for d in found] == [(2, "rotate")]


def damaged(press: Path, tmp_path: Path, change, name: str) -> Path:
    """A copy of PRESS that CHANGE(pdf) damaged, saved by pikepdf."""
    target = tmp_path / f"{name}.pdf"
    with pikepdf.open(press) as pdf:
        change(pdf)
        pdf.save(target)
    return target


def _page(pdf, n=0):
    return pdf.pages[n].obj


def _recompress_jpeg(pdf):
    image = _page(pdf).Resources.XObject
    for key in image.keys():
        if image[key].get("/Filter") == pikepdf.Name.DCTDecode:
            pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 32, 32), False)
            pix.clear_with(200)
            image[key].write(pix.tobytes("jpg", jpg_quality=40), filter=pikepdf.Name.DCTDecode)


def _spot_to_cmyk(pdf):
    _page(pdf).Resources.ColorSpace.CS1 = pikepdf.Name.DeviceCMYK


def _no_overprint(pdf):
    gs = _page(pdf).Resources.ExtGState.GS1
    gs.OP = gs.op = False


def _no_trim(pdf):
    del _page(pdf)["/TrimBox"]


def _no_intent(pdf):
    del pdf.Root["/OutputIntents"]


def _no_tags(pdf):
    del pdf.Root["/StructTreeRoot"]


def _no_xmp(pdf):
    del pdf.Root["/Metadata"]


def _a_dot(pdf):
    pikepdf.Page(_page(pdf)).contents_add(pdf.make_stream(b"q 0 0 0 1 k 300 300 3 3 re f Q"), prepend=False)


def _font_unembedded(pdf):
    for name, font in _page(pdf).Resources.Font.items():
        descriptor = font.get("/FontDescriptor") or font.DescendantFonts[0].FontDescriptor
        for key in ("/FontFile", "/FontFile2", "/FontFile3"):
            if key in descriptor:
                del descriptor[key]


@pytest.mark.parametrize("change, expected", [
    (_recompress_jpeg, "resources/XObject"),
    (_spot_to_cmyk, "resources/ColorSpace"),
    (_no_overprint, "resources/ExtGState"),
    (_no_trim, "box/TrimBox"),
    (_no_intent, "output intents"),
    (_no_tags, "tags"),
    (_no_xmp, "metadata"),
    (_a_dot, "content"),
    (_font_unembedded, "resources/Font"),
], ids=lambda v: v.__name__.strip("_") if callable(v) else v)
def test_damage_is_caught(press, tmp_path, change, expected):
    after = damaged(press, tmp_path, change, change.__name__.strip("_"))
    aspects = {d.aspect for d in printcheck.compare(press, after, dpi=50, separations=False)}
    assert expected in aspects


def test_recompression_is_not_damage(press, tmp_path):
    """Other compression of the same data (what pikepdf and MuPDF do when they write a file) isn't reported."""
    target = tmp_path / "recompressed.pdf"
    with pikepdf.open(press) as pdf:
        pdf.save(target, compress_streams=True, recompress_flate=True,
                 object_stream_mode=pikepdf.ObjectStreamMode.generate)
    assert not printcheck.identical(press, target)
    assert printcheck.compare(press, target, dpi=50, separations=False) == []


@pytest.mark.skipif(not printcheck.separations_available(), reason="no Ghostscript")
def test_the_plates_show_what_the_screen_does_not(press, tmp_path):
    """Overprint lost: the black square no longer leaves the spot colour under it on its plate; and a spot colour
    made CMYK loses its plate."""
    after = damaged(press, tmp_path, _no_overprint, "no-overprint")
    plates = {d.aspect for d in printcheck.compare_separations(press, after, [(1, 1)], dpi=36)}
    assert "plate/PANTONE 185 C" in plates
    after = damaged(press, tmp_path, _spot_to_cmyk, "cmyk")
    found = printcheck.compare_separations(press, after, [(1, 1)], dpi=36)
    assert any(d.aspect == "plate/PANTONE 185 C" for d in found)


def test_bytes(press, tmp_path):
    copy = tmp_path / "copy.pdf"
    shutil.copy2(press, copy)
    assert printcheck.identical(press, copy) and printcheck.kept_as_prefix(press, copy)
    with open(copy, "ab") as f:
        f.write(b"\n% more\n")
    assert not printcheck.identical(press, copy) and printcheck.kept_as_prefix(press, copy)
    assert printcheck.digest(press) != printcheck.digest(copy)


def test_an_interrupted_save_leaves_the_original(window, press, tmp_path, monkeypatch):
    """A save that fails at the end (the disk full, the program killed while the new file is put in place):
    the original stays as it was, and no file of the save is left beside it."""
    from py_pdftools.annotate import annots
    from py_pdftools.pages import arrange

    work = tmp_path / "doc" / "press.pdf"
    work.parent.mkdir()
    shutil.copy2(press, work)
    assert window.open_path(work)
    window.press_off()
    assert window.arrange_pages(arrange.Rotate(pages=(1,), angle=90), ask=False)

    def broken(source, target):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(annots, "replace", broken)
    assert not window.save()
    assert printcheck.identical(press, work)
    assert sorted(p.name for p in work.parent.iterdir()) == ["press.pdf"]
    # Y el documento sigue abierto, con el cambio, para guardarlo en otra parte
    monkeypatch.undo()
    assert window.doc is not None and window.save()


def test_page_operations_keep_the_xmp_as_it_was(window, tmp_path):
    """XMP written by another program (its own layout, its padding) is left byte for byte by a page operation:
    pikepdf wrote it again, in its own way, by default (fix_metadata_version), on every save."""
    from py_pdftools.pages import arrange

    (tmp_path / "x").mkdir()
    path = make_press_pdf(tmp_path / "x" / "press.pdf")
    xmp = ('<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
           '<x:xmpmeta xmlns:x="adobe:ns:meta/">\n <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">\n'
           '  <rdf:Description rdf:about=""\n        xmlns:pdfx="http://ns.adobe.com/pdfx/1.3/">\n'
           '   <pdfx:GTS_PDFXVersion>PDF/X-4</pdfx:GTS_PDFXVersion>\n  </rdf:Description>\n </rdf:RDF>\n</x:xmpmeta>\n'
           + " " * 2000 + '\n<?xpacket end="w"?>').encode()
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        pdf.Root.Metadata = pdf.make_stream(xmp, Type=pikepdf.Name.Metadata, Subtype=pikepdf.Name.XML)
        pdf.save(path, fix_metadata_version=False)
    before = tmp_path / "before.pdf"
    shutil.copy2(path, before)
    assert window.open_path(path)
    window.press_off()
    assert window.arrange_pages(arrange.Rotate(pages=(1,), angle=90), ask=False) and window.save()
    with pikepdf.open(path) as pdf:
        assert pdf.Root.Metadata.read_bytes() == xmp
    assert [d.aspect for d in printcheck.compare(before, path, dpi=50, separations=False)] == ["rotate"]


@pytest.mark.skipif(not shutil.which("qpdf"), reason="no qpdf")
def test_an_encrypted_file_with_an_empty_stream_stays_sound(window, tmp_path):
    """An encrypted file (AES) with an empty stream, saved whole: MuPDF wrote the stream with the length of its
    encrypted data and no data, and qpdf had to repair the file; a blank page, inserted, has one."""
    from py_pdftools.annotate import annots
    from py_pdftools.pages import arrange

    path = tmp_path / "e" / "locked.pdf"
    path.parent.mkdir()
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Locked for changes")
    doc.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_128, owner_pw="owner", user_pw="",
             permissions=pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_ANNOTATE)
    # Directo: el flujo vacío lo pone pikepdf, y MuPDF guarda el archivo entero
    with pikepdf.open(path) as pdf:
        empty = pdf.make_indirect(pikepdf.Stream(pdf, b""))
        contents = pdf.pages[0].obj.Contents
        pdf.pages[0].obj.Contents = pikepdf.Array(
            (list(contents) if isinstance(contents, pikepdf.Array) else [contents]) + [empty])
        pdf.save(tmp_path / "e" / "empty.pdf", encryption=True)
    assert printcheck.qpdf_check(tmp_path / "e" / "empty.pdf") == 0
    annots.write(tmp_path / "e" / "empty.pdf", [], tmp_path / "e" / "saved.pdf")
    assert printcheck.qpdf_check(tmp_path / "e" / "saved.pdf") == 0
    # Y por la ventana: una página en blanco al final, guardado
    assert window.open_path(path)
    assert window.arrange_pages(arrange.InsertBlank(before=2), ask=False) and window.save()
    assert printcheck.qpdf_check(path) == 0 and printcheck.page_count(path) == 2
    with pymupdf.open(path) as doc:
        assert doc.metadata["encryption"]  # (still encrypted)


def test_an_info_mupdf_cannot_read_is_kept(window, tmp_path):
    """An Info dictionary with a name that has a space in it (as a publisher's tool wrote it): saved whole by
    MuPDF (a bookmark added), it was left out, and with it GTS_PDFXVersion; now it is mended, every value kept."""
    path = tmp_path / "i" / "book.pdf"
    path.parent.mkdir()
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "A book")
    doc.save(path)
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        pdf.docinfo["/Title"] = "A book"
        pdf.docinfo["/GTS_PDFXVersion"] = "PDF/X-3:2002"
        pdf.docinfo["/Producer"] = pikepdf.String(b"iText\xae 5.5.8")
        pdf.docinfo["/Zzzzzzzzzzzzz"] = "2.0.3"
        pdf.save(path, object_stream_mode=pikepdf.ObjectStreamMode.disable, compress_streams=False)
    data = path.read_bytes()
    assert data.count(b"/Zzzzzzzzzzzzz") == 1
    path.write_bytes(data.replace(b"/Zzzzzzzzzzzzz", b"/Spr-emb versi"))  # (same length: the xref holds)
    with pymupdf.open(path) as doc:
        assert not doc.metadata["title"]  # (MuPDF can't read it)
    assert window.open_path(path)
    window.add_bookmark("Here")
    assert window.save()
    with pikepdf.open(path) as pdf:
        info = pdf.docinfo
        assert str(info["/Title"]) == "A book" and str(info["/GTS_PDFXVersion"]) == "PDF/X-3:2002"
        assert bytes(info["/Producer"]) == b"iText\xae 5.5.8"


def _reachable(pdf) -> set:
    """The objects of the form of PDF: its fields and, under them, their kids."""
    out, stack = set(), list(pdf.Root.AcroForm.Fields)
    while stack:
        f = stack.pop()
        if f.objgen not in out:
            out.add(f.objgen)
            stack.extend(f.get("/Kids", []))
    return out


def test_a_duplicated_form_field_stays_in_the_form(window, tmp_path):
    """A page with fields, duplicated: qpdf found the copies "not reachable from /AcroForm" before. A widget of
    a field becomes one more widget of it (PyMuPDF makes them so); a field that is its own widget (a signature
    field, as a preflight program leaves it) becomes a field of its own, with a name of its own and no value."""
    from py_pdftools.pages import arrange

    path = tmp_path / "f" / "form.pdf"
    path.parent.mkdir()
    doc = pymupdf.open()
    page = doc.new_page()
    w = pymupdf.Widget()
    w.field_type, w.field_name, w.rect, w.field_value = (pymupdf.PDF_WIDGET_TYPE_TEXT, "Name",
                                                         pymupdf.Rect(72, 72, 300, 100), "Ana")
    page.add_widget(w)
    doc.save(path)
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        signed = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name.Annot, Subtype=pikepdf.Name.Widget,
                                                      FT=pikepdf.Name.Sig, T="Preflight", Rect=[-10, -10, -10, -10],
                                                      V=pikepdf.Dictionary(Type=pikepdf.Name.Sig), P=pdf.pages[0].obj))
        pdf.pages[0].obj.Annots.append(signed)
        pdf.Root.AcroForm.Fields.append(signed)
        pdf.save(path)
    assert window.open_path(path)
    assert window.arrange_pages(arrange.Duplicate(pages=(1,)), ask=False) and window.save()
    with pikepdf.open(path) as pdf:
        fields = {str(f.T): f for f in pdf.Root.AcroForm.Fields}
        assert {"Name", "Preflight", "Preflight 2"} <= set(fields) and len(pdf.pages) == 2
        # (PyMuPDF 1.28.6 makes Name a field with a kid widget: the copy, its second kid; 1.28.2, as Fedora 45
        # has it, a field that is its own widget: the copy, a field "Name 2", with its text)
        if "Name 2" in fields:
            assert sorted(fields) == ["Name", "Name 2", "Preflight", "Preflight 2"]
            assert str(fields["Name 2"].V) == "Ana"
        else:
            assert sorted(fields) == ["Name", "Preflight", "Preflight 2"] and len(fields["Name"].Kids) == 2
        assert "/V" not in fields["Preflight 2"]
        reachable = _reachable(pdf)
        assert all(a.objgen in reachable for p in pdf.pages for a in p.obj.Annots)
    if shutil.which("qpdf"):
        assert printcheck.qpdf_check(path) == 0


def test_a_long_book_keeps_a_balanced_page_tree(tmp_path):
    """Pages moved in a long book: qpdf left the page tree flat, and Ghostscript can't draw a page past the
    1021st kid of a node; the tree is balanced again, the pages in their order."""
    from py_pdftools.pages import arrange

    path = tmp_path / "long.pdf"
    doc = pymupdf.open()
    for n in range(1100):
        doc.new_page(width=200, height=200).insert_text((20, 50), str(n + 1))
    doc.save(path)
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        arrange.Reverse().apply(pdf)
        assert len(pdf.Root.Pages.Kids) <= arrange.FANOUT and len(pdf.pages) == 1100
        pdf.save(path)
    with pymupdf.open(path) as doc:
        assert doc.page_count == 1100
        assert [doc[k].get_text().strip() for k in (0, 63, 64, 1049, 1099)] == ["1100", "1037", "1036", "51", "1"]
    if printcheck.separations_available():
        import subprocess

        done = subprocess.run([shutil.which("gs"), "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=nullpage",
                               "-dFirstPage=1050", "-dLastPage=1050", str(path)], capture_output=True)
        assert done.returncode == 0
    # (un documento corto conserva su árbol tal como está)
    short = tmp_path / "short.pdf"
    doc = pymupdf.open()
    for _ in range(10):
        doc.new_page()
    doc.save(short)
    with pikepdf.open(short) as pdf:
        assert not arrange.balance(pdf)
