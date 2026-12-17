"""Pandoc (core/pandoc.py): Markdown made Word, ODT, EPUB, HTML and LaTeX documents; documents made PDFs (with
LuaLaTeX, XeLaTeX or Typst); the text of a PDF with its pictures; and, in the window, the text and the
annotations exported as documents, a PDF made from a document, and the entries turned off without Pandoc."""

from __future__ import annotations

import os
import zipfile
from pathlib import Path

import pymupdf

import pytest

from py_pdftools.core import pandoc
from py_pdftools.pages import export

needs_pandoc = pytest.mark.skipif(not pandoc.available(), reason="pandoc is not installed")
needs_engine = pytest.mark.skipif(not pandoc.available() or pandoc.engine() is None,
                                  reason="no program makes PDFs for pandoc")
TEXT = "# Título\n\nUn párrafo con *cursiva*, $5 y $6, \\ y μῆνιν ἄειδε.\n\n- uno\n- dos\n"


@pytest.fixture
def doc(tmp_path):
    """A PDF with a heading, a paragraph, a picture and a tiny picture (left out of the text)."""
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((72, 80), "Chapter One", fontsize=24)
    p.insert_text((72, 120), "Body text of the paragraph.", fontsize=11)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 200, 100), 0)
    pix.clear_with(120)
    p.insert_image(pymupdf.Rect(72, 300, 272, 400), pixmap=pix)
    tiny = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 8, 8), 0)
    p.insert_image(pymupdf.Rect(300, 300, 308, 308), pixmap=tiny)
    d.set_metadata({"title": "A Book"})
    d.save(tmp_path / "doc.pdf")
    return tmp_path / "doc.pdf"


def test_markdown_with_pictures(doc, tmp_path):
    pictures = tmp_path / "pics"
    pictures.mkdir()
    text = export.markdown(doc, pictures=pictures)
    assert text.startswith("# Chapter One\n\nBody text of the paragraph.")
    names = [p.name for p in pictures.iterdir()]
    assert len(names) == 1 and f"![]({names[0]})" in text  # (the tiny one left out)
    assert "![" not in export.markdown(doc)  # (without a folder, the text alone, as before)


@needs_pandoc
@pytest.mark.parametrize("ext", list(pandoc.OUTPUTS))
def test_from_markdown(tmp_path, ext):
    target = tmp_path / f"out.{ext}"
    pandoc.from_markdown(TEXT, target, title="Prueba")
    data = target.read_bytes()
    if ext in ("docx", "odt", "epub"):
        with zipfile.ZipFile(target) as z:
            inside = "".join(z.read(n).decode("utf-8", "replace") for n in z.namelist()
                             if n.endswith((".xml", ".xhtml")))
        assert "cursiva" in inside and "μῆνιν" in inside and "$5 y $6" in inside
    else:
        text = data.decode("utf-8")
        assert "cursiva" in text and "μῆνιν" in text and "Prueba" in text
    assert not list(tmp_path.glob("*.tmp")) and [p.name for p in tmp_path.iterdir()] == [target.name]


@needs_pandoc
def test_pictures_in_the_documents(doc, tmp_path):
    pictures = tmp_path / "pics"
    pictures.mkdir()
    text = export.markdown(doc, pictures=pictures)
    pandoc.from_markdown(text, tmp_path / "out.html", resources=pictures)
    assert "data:image/" in (tmp_path / "out.html").read_text(encoding="utf-8")  # (inside the page)
    pandoc.from_markdown(text, tmp_path / "out.docx", resources=pictures)
    with zipfile.ZipFile(tmp_path / "out.docx") as z:
        assert any(n.startswith("word/media/") for n in z.namelist())
    # LaTeX cita sus imágenes: van en una carpeta junto al archivo.
    pandoc.from_markdown(text, tmp_path / "out.tex", resources=pictures)
    media = tmp_path / "out_files"
    assert media.is_dir() and any(media.rglob("*.png"))


@needs_pandoc
def test_errors(tmp_path, monkeypatch):
    with pytest.raises(pandoc.PandocError):
        pandoc.from_markdown(TEXT, tmp_path / "out.xyz")
    with pytest.raises(pandoc.PandocError):
        pandoc.to_pdf(tmp_path / "picture.png", tmp_path / "out.pdf")
    (tmp_path / "in.md").write_text(TEXT, encoding="utf-8")
    monkeypatch.setattr(pandoc, "engine", lambda: None)
    with pytest.raises(pandoc.PandocError, match="LuaLaTeX"):
        pandoc.to_pdf(tmp_path / "in.md", tmp_path / "out.pdf")
    monkeypatch.setattr(pandoc, "program", lambda: None)
    with pytest.raises(pandoc.PandocError, match="Pandoc"):
        pandoc.from_markdown(TEXT, tmp_path / "out.docx")
    assert not (tmp_path / "out.pdf").exists() and not (tmp_path / "out.docx").exists()


@needs_engine
def test_to_pdf(tmp_path):
    source = tmp_path / "in.md"
    source.write_text(TEXT, encoding="utf-8")
    maker = pandoc.to_pdf(source, tmp_path / "out.pdf")
    assert maker in pandoc.ENGINES
    with pymupdf.open(tmp_path / "out.pdf") as d:
        text = d[0].get_text()
    assert "Título" in text and "cursiva" in text
    if pandoc.serif_font():  # (a font with Greek: LaTeX's own has none)
        assert "μῆνιν" in text
    # Lo auxiliar de LaTeX queda en la carpeta temporal, no junto al documento.
    assert sorted(p.name for p in tmp_path.iterdir()) == ["in.md", "out.pdf"]


def test_one_run_of_latex_unless_something_refers():
    """LaTeX runs twice only for what a second run fills: references to labels, citations, contents lists."""
    assert not pandoc.needs_second_run("\\section{A}\\label{a}\n\\hyperlink{a}{to A}\n\\href{https://x}{x}")
    for tex in ("see \\ref{a}", "page \\pageref{a}", "\\tableofcontents", "\\cite{k}", "\\citep{k}",
                "\\hyperref[a]{A}", "\\listoffigures", "\\autoref{a}"):
        assert pandoc.needs_second_run(tex), tex
    assert not pandoc.needs_second_run("\\references and \\pagerefs")  # (other commands that begin alike)


@needs_engine
def test_to_pdf_with_a_link_to_a_heading(tmp_path):
    """A document whose text links to its own heading still becomes a PDF, with the link there."""
    source = tmp_path / "in.md"
    source.write_text("# Start {#start}\n\nText.\n\n\\newpage\n\n# Second\n\nBack to [the start](#start).\n",
                      encoding="utf-8")
    pandoc.to_pdf(source, tmp_path / "out.pdf")
    with pymupdf.open(tmp_path / "out.pdf") as d:
        links = [link for page in d for link in page.get_links()]
        assert any(link.get("kind") in (pymupdf.LINK_GOTO, pymupdf.LINK_NAMED) for link in links)
        assert [title for _level, title, _page in d.get_toc()] == ["Start", "Second"]


def test_word97_without_libreoffice(tmp_path, monkeypatch):
    """A .doc needs LibreOffice (native or from Flathub); without it, the error says so."""
    monkeypatch.setattr(pandoc.shutil, "which", lambda name: None)
    assert pandoc.libreoffice() is None
    (tmp_path / "old.doc").write_bytes(b"\xd0\xcf\x11\xe0")
    with pytest.raises(pandoc.PandocError, match="LibreOffice"):
        pandoc.word97_to_docx(tmp_path / "old.doc", tmp_path)
    assert pandoc.input_kind(tmp_path / "old.doc") == "doc"


@needs_engine
def test_word97_made_docx_then_pdf(tmp_path, monkeypatch):
    """A .doc goes through LibreOffice (here a stand-in soffice, which writes the .docx it is asked for) and
    then the usual way, in a folder of the user's cache (the Flatpak doesn't see /tmp), removed after."""
    docx = tmp_path / "made.docx"
    pandoc.from_markdown("# Old document\n\nIts text.\n", docx)
    seen = tmp_path / "args.txt"
    fake = tmp_path / "bin" / "soffice"
    fake.parent.mkdir()
    fake.write_text(f"""#!/bin/sh
echo "$@" > '{seen}'
for a; do last="$a"; done
out=""; prev=""
for a; do [ "$prev" = "--outdir" ] && out="$a"; prev="$a"; done
cp '{docx}' "$out/$(basename "$last" .doc).docx"
""")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake.parent}:{os.environ['PATH']}")
    source = tmp_path / "old.doc"
    source.write_bytes(b"\xd0\xcf\x11\xe0 not really")
    pandoc.to_pdf(source, tmp_path / "old.pdf")
    assert "Old document" in _pdf_text(tmp_path / "old.pdf")[0]
    args = seen.read_text()
    assert "--headless" in args and "--convert-to docx" in args and "-env:UserInstallation=file://" in args
    cache = Path(os.environ["XDG_CACHE_HOME"]) / "py-pdftools"
    assert not list(cache.glob("doc-*"))  # (the folder of the conversion, removed)


def _pdf_text(path):
    with pymupdf.open(path) as d:
        return "".join(page.get_text() for page in d), sum(len(page.get_images()) for page in d)


def _picture(path):
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 20), 0)
    pix.clear_with(90)
    pix.save(path)


@needs_engine
def test_to_pdf_reads_no_other_files(tmp_path):
    secret = tmp_path / "private" / "secret.txt"
    secret.parent.mkdir()
    secret.write_text("SECRET-LINE-42\n", encoding="utf-8")
    folder = tmp_path / "doc"
    folder.mkdir()
    _picture(folder / "pic.png")
    _picture(secret.parent / "away.png")
    # Código de TeX en crudo, en fórmulas y en bloques, Lua, e imágenes fuera de la carpeta.
    source = folder / "evil.md"
    source.write_text(f"# Title\n\n\\input{{{secret}}}\n\n"
                      f'\\directlua{{tex.print(io.open("{secret}"):read("a"))}}\n\n'
                      f"Math $\\input{{{secret}}}$ and $\\begin{{input}}{{{secret}}}\\end{{input}}$ "
                      f"and $x^2 + \\alpha$\n\n"
                      f"```{{=latex}}\n\\input{{{secret}}}\n```\n\n"
                      f"![beside](pic.png) ![far]({secret.parent / 'away.png'}) ![up](../private/away.png)\n",
                      encoding="utf-8")
    pandoc.to_pdf(source, tmp_path / "out.pdf")
    text, images = _pdf_text(tmp_path / "out.pdf")
    assert "SECRET-LINE-42" not in text and "Title" in text
    assert images == 1  # (the picture beside the document, not the others)
    # Lo mismo con Org y RST, que incluyen archivos por sí mismos.
    (folder / "o.org").write_text(f'* T\n#+INCLUDE: "{secret}"\n', encoding="utf-8")
    (folder / "r.rst").write_text(f"T\n=\n\n.. include:: {secret}\n\n.. raw:: latex\n\n   \\input{{{secret}}}\n",
                                  encoding="utf-8")
    for name in ("o.org", "r.rst"):
        pandoc.to_pdf(folder / name, tmp_path / f"{name}.pdf")
        assert "SECRET-LINE-42" not in _pdf_text(tmp_path / f"{name}.pdf")[0]
    # Un .tex que solo incluye el archivo: queda vacío, y no hay PDF (ni uno de cero bytes).
    (folder / "t.tex").write_text(f"\\documentclass{{article}}\\begin{{document}}\n\\input{{{secret}}}\n"
                                  f"\\end{{document}}\n", encoding="utf-8")
    with pytest.raises(pandoc.PandocError):
        pandoc.to_pdf(folder / "t.tex", tmp_path / "t.pdf")
    assert not (tmp_path / "t.pdf").exists()


@needs_engine
def test_to_pdf_fetches_nothing(tmp_path):
    import http.server
    import threading

    asked = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            body = b"<p>FRAME-CONTENT</p>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}"
        source = tmp_path / "page.html"
        source.write_text(f'<html><body><p>Hello</p><iframe src="{url}/frame.html"></iframe>'
                          f'<img src="{url}/beacon.png"></body></html>', encoding="utf-8")
        pandoc.to_pdf(source, tmp_path / "out.pdf")
        (tmp_path / "web.md").write_text(f"Hi ![x]({url}/pic.png)\n", encoding="utf-8")
        pandoc.to_pdf(tmp_path / "web.md", tmp_path / "web.pdf")
    finally:
        server.shutdown()
        server.server_close()
    assert asked == []
    assert "FRAME-CONTENT" not in _pdf_text(tmp_path / "out.pdf")[0]


@needs_engine
def test_to_pdf_with_pictures(tmp_path):
    folder = tmp_path / "doc"
    (folder / "figs").mkdir(parents=True)
    _picture(folder / "figs" / "pic one.png")
    (folder / "in.md").write_text("# Pictures\n\n![A picture](figs/pic%20one.png)\n", encoding="utf-8")
    pandoc.to_pdf(folder / "in.md", tmp_path / "md.pdf")
    assert _pdf_text(tmp_path / "md.pdf")[1] == 1
    # Un .docx con la imagen dentro: Pandoc la saca en la carpeta temporal.
    pandoc.from_markdown("# Pictures\n\n![A picture](figs/pic%20one.png)\n", tmp_path / "in.docx",
                         resources=folder)
    pandoc.to_pdf(tmp_path / "in.docx", tmp_path / "docx.pdf")
    text, images = _pdf_text(tmp_path / "docx.pdf")
    assert images == 1 and "Pictures" in text


def test_safe_math():
    assert pandoc._safe_math(r"x^2 + \alpha \bullet \triangleleft \begin{pmatrix} 1 \end{pmatrix}")
    for bad in (r"\input{/etc/hostname}", r"\begin{input}{/x}\end{input}", r"^^5cinput{/x}",
                r"\directlua{}", r"\csname input\endcsname", r"\ExplSyntaxOn", r"\let\x", r"\begin x",
                r"\includegraphics{/x.png}", r"\pdffiledump{x}", r"\UseName{input}"):
        assert not pandoc._safe_math(bad), bad


def test_place_keeps_permissions(tmp_path):
    made = tmp_path / "made.pdf"
    made.write_bytes(b"%PDF-1.7 new")
    target = tmp_path / "out.pdf"
    target.write_bytes(b"old")
    target.chmod(0o640)
    pandoc._place(made, target)
    assert target.read_bytes() == b"%PDF-1.7 new" and (target.stat().st_mode & 0o777) == 0o640
    # Uno nuevo, con los permisos de costumbre (no los 0600 de mkstemp).
    fresh = tmp_path / "fresh.pdf"
    pandoc._place(made, fresh)
    assert (fresh.stat().st_mode & 0o777) == 0o666 & ~pandoc._umask()


@pytest.fixture
def win(doc, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.ask_recover = lambda when: False
    assert w.open_path(doc)
    yield w
    w.annotations = w.saved = []
    w.close()


@needs_pandoc
def test_in_the_window(win, tmp_path):
    from py_pdftools.annotate.annots import Annotation, Critical

    assert win.a_export_document.isEnabled() and win.a_from_document.isEnabled()
    win.ask_document_target = lambda title, name: tmp_path / f"{name}.odt"
    assert win.export_document_dialog() == tmp_path / "doc.odt"
    with zipfile.ZipFile(tmp_path / "doc.odt") as z:
        assert "Chapter One" in z.read("content.xml").decode() and any(n.startswith("media/") or
                                                                        n.startswith("Pictures/")
                                                                        for n in z.namelist())
    win.change([Annotation("rect", 0, (72, 60, 200, 90), contents="look here"),
                Annotation("highlight", 0, (72, 108, 220, 124), quads=((72, 108, 220, 124),),
                           critical=Critical("variant", lemma="Body", reading="Corpus"))])
    win.ask_document_target = lambda title, name: tmp_path / f"{name}.docx"
    assert win.export_dialog("report-doc") and win.export_dialog("apparatus-doc")
    with zipfile.ZipFile(tmp_path / "doc-annotations.docx") as z:
        assert "look here" in z.read("word/document.xml").decode()
    with zipfile.ZipFile(tmp_path / "doc-apparatus.docx") as z:
        assert "Corpus" in z.read("word/document.xml").decode()
    assert "1 annotation exported" in win.statusBar().currentMessage()


@needs_engine
def test_pdf_from_a_document(win, tmp_path):
    source = tmp_path / "notes.md"
    source.write_text(TEXT, encoding="utf-8")
    out = tmp_path / "notes.pdf"
    win.ask_document_source = lambda: source
    offered = []
    win.ask_new_pdf = lambda title, name: (offered.append(name), out)[1]
    made = win.from_document_dialog()
    assert offered == [str(out)]  # (offered beside the original, with its name)
    assert made is not None and made.path == out and out.is_file()
    if made is not win:
        made.close()


def test_without_pandoc(win, monkeypatch):
    monkeypatch.setattr(pandoc, "program", lambda: None)
    win._enable()
    for act in (win.a_export_document, win.a_from_document, win.a_export_report_doc, win.a_export_apparatus_doc):
        assert not act.isEnabled() and "Pandoc" in act.toolTip()
