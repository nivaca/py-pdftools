"""Guardar un PDF entero (un archivo temporal que luego ocupa su lugar) no cambia sus permisos: uno 0600 sigue
siendo 0600, uno 0644 sigue siendo 0644, y uno nuevo recibe los de cualquier archivo nuevo (0666 menos la
umask), no los 0600 de mkstemp."""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

import pymupdf
import pytest

from py_pdftools.core import replacing

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such permissions")


def mode(path) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


def new_mode() -> int:
    # (la umask, puesta y devuelta en el acto: la prueba es de un solo hilo)
    mask = os.umask(0o022)
    os.umask(mask)
    return 0o666 & ~mask


def make_pdf(path: Path, permissions: int | None = None) -> Path:
    d = pymupdf.open()
    for i in range(2):
        d.new_page().insert_text((72, 100), f"Secret on page {i + 1}", fontsize=14)
    d.save(path)
    if permissions is not None:
        path.chmod(permissions)
    return path


def test_umask_read_without_changing_it():
    before = os.umask(0o027)
    try:
        assert replacing.umask() == 0o027
        assert os.umask(0o027) == 0o027  # (unchanged)
    finally:
        os.umask(before)


@pytest.mark.parametrize("permissions", [0o600, 0o644, 0o640])
def test_replace_keeps_the_target_mode(tmp_path, permissions):
    target = tmp_path / "doc.pdf"
    target.write_text("old")
    target.chmod(permissions)
    tmp = tmp_path / "tmp"
    tmp.write_text("new")
    tmp.chmod(0o600)
    replacing.replace(tmp, target)
    assert target.read_text() == "new" and mode(target) == permissions


def test_replace_a_new_file_gets_the_usual_mode(tmp_path):
    tmp = tmp_path / "tmp"
    tmp.write_text("new")
    tmp.chmod(0o600)
    replacing.replace(tmp, tmp_path / "new.pdf")
    assert mode(tmp_path / "new.pdf") == new_mode()


def test_a_renaming_keeps_its_own_mode(tmp_path):
    old = tmp_path / "old.pdf"
    old.write_text("x")
    old.chmod(0o600)
    replacing.replace(old, tmp_path / "renamed.pdf", keep=False)
    assert mode(tmp_path / "renamed.pdf") == 0o600


@pytest.mark.parametrize("permissions", [0o600, 0o644])
def test_save_doc(tmp_path, permissions):
    from py_pdftools.annotate import annots

    path = make_pdf(tmp_path / "doc.pdf", permissions)
    doc = pymupdf.open(path)
    doc[0].add_text_annot((100, 100), "a note")
    annots.save_doc(doc, path)
    assert mode(path) == permissions
    with pymupdf.open(path) as d:
        assert len(list(d[0].annots())) == 1


def test_save_doc_as_a_new_file(tmp_path):
    from py_pdftools.annotate import annots

    doc = pymupdf.open(make_pdf(tmp_path / "doc.pdf", 0o600))
    annots.save_doc(doc, tmp_path / "copy.pdf")
    assert mode(tmp_path / "copy.pdf") == new_mode()


@pytest.mark.parametrize("permissions", [0o600, 0o644])
def test_a_redaction_applied_in_place(tmp_path, permissions):
    from py_pdftools.redact import redact

    path = make_pdf(tmp_path / "doc.pdf", permissions)
    box = redact.Box(page=0, rect=(60, 80, 300, 110))
    assert redact.write_redacted(path, [box], path) == 1
    assert mode(path) == permissions
    with pymupdf.open(path) as d:
        assert "Secret" not in d[0].get_text() and "Secret" in d[1].get_text()


@pytest.mark.parametrize("permissions", [0o600, 0o644])
def test_other_whole_savings(tmp_path, permissions):
    """The hidden information taken out, the bookmarks removed, a reduced copy, a rasterized one, labels
    written: each in place keeps the file's mode."""
    from py_pdftools.pages import files, rasterize, reduce
    from py_pdftools.redact import redact

    path = make_pdf(tmp_path / "doc.pdf", permissions)
    redact.sanitize(path, path)
    assert mode(path) == permissions
    with pymupdf.open(path) as d:
        d.set_toc([[1, "One", 1]])
        d.saveIncr()
    redact.remove_bookmarks(path)
    assert mode(path) == permissions
    files.write_copy(path, [], path)
    assert mode(path) == permissions
    rasterize.rasterize(path, path, rasterize.Options(dpi=200))
    assert mode(path) == permissions
    before = path.stat().st_size
    reduce.reduce(path, path, reduce.Options(dpi=72, quality=50))
    assert path.stat().st_size < before and mode(path) == permissions
