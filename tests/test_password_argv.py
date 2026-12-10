"""La contraseña de un PDF protegido nunca va en la línea de comandos de otro programa (pdf2iso, Ghostscript,
k2pdfopt, qpdf): cualquier usuario la vería con ps. Cada camino se prueba con un PDF protegido, anotando los
argumentos de cada proceso, y el resultado ha de ser el de siempre."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pikepdf
import pymupdf
import pytest

from py_pdftools.core import conform, plaincopy, printcheck

SECRET = "s3cret-Pass word"
needs_gs = pytest.mark.skipif(shutil.which("gs") is None, reason="Ghostscript is not installed")


@pytest.fixture
def locked(tmp_path):
    """A protected PDF of two pages, its fonts only named (for embedfonts)."""
    d = pymupdf.open()
    for i in range(2):
        d.new_page().insert_text((72, 100), f"Page {i + 1}", fontname="helv", fontsize=14)
    d.set_toc([[1, "One", 1], [1, "Two", 2]])
    path = tmp_path / "locked.pdf"
    d.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=SECRET, owner_pw=SECRET)
    return path


@pytest.fixture
def argvs(monkeypatch):
    """Every command run by subprocess.run or Popen, recorded (and still run)."""
    seen: list[list[str]] = []
    real_init = subprocess.Popen.__init__

    def init(self, args, *a, **k):
        seen.append([str(x) for x in (args if isinstance(args, (list, tuple)) else [args])])
        real_init(self, args, *a, **k)

    monkeypatch.setattr(subprocess.Popen, "__init__", init)
    return seen


def no_secret(seen):
    # (ni entera ni a trozos: ningún argumento la lleva)
    assert seen, "no program was run"
    assert not any(SECRET in arg for cmd in seen for arg in cmd)


def test_the_plain_copy_is_private_and_goes(locked):
    with plaincopy.plain(locked, SECRET) as copy:
        assert copy != locked
        if sys.platform != "win32":
            assert stat.S_IMODE(os.stat(copy).st_mode) == 0o600
            assert stat.S_IMODE(os.stat(copy.parent).st_mode) == 0o700
        with pikepdf.open(copy) as pdf:
            assert not pdf.is_encrypted and len(pdf.pages) == 2
    assert not copy.exists() and not copy.parent.exists()
    # Sin contraseña, el original mismo
    with plaincopy.plain(locked, "") as same:
        assert same == locked
    with pytest.raises(pikepdf.PasswordError), plaincopy.plain(locked, "wrong"):
        pass


def test_the_copy_goes_after_an_error(locked):
    with pytest.raises(RuntimeError), plaincopy.plain(locked, SECRET) as copy:
        raise RuntimeError
    assert not copy.parent.exists()


@pytest.mark.skipif(bool(conform.ghostscript()), reason="Ghostscript is not installed")
def test_conform(locked, tmp_path, argvs):
    out = tmp_path / "out.pdf"
    conform.convert(locked, out, "a-2b", SECRET)
    no_secret(argvs)
    with pikepdf.open(out) as pdf:
        assert len(pdf.pages) == 2 and not pdf.is_encrypted
        assert "pdfaid" in str(pdf.open_metadata())


@needs_gs
def test_embedfonts(locked, tmp_path, argvs):
    from py_pdftools.pages import embedfonts

    out = tmp_path / "out.pdf"
    done, still = embedfonts.embed(locked, out, SECRET)
    no_secret(argvs)
    assert done == ["Helvetica"] and still == []
    # (la copia, protegida por la misma contraseña, como antes)
    with pymupdf.open(out) as o:
        assert o.needs_pass and o.authenticate(SECRET)
        assert embedfonts.missing(o) == [] and o.page_count == 2 and "Page 2" in o[1].get_text()


def test_reflow_k2pdfopt(locked, tmp_path, monkeypatch, argvs):
    """k2pdfopt (a stand-in here, which copies its input) reads a plain copy, not -pw PASSWORD."""
    from py_pdftools.core import programs
    from py_pdftools.pages import reflow

    fake = tmp_path / "k2pdfopt"
    fake.write_text("#!/bin/sh\n# the last two: TARGET SOURCE\nwhile [ $# -gt 2 ]; do shift; done\n"
                    "cp \"$2\" \"$1\"\n")
    fake.chmod(0o755)
    monkeypatch.setattr(programs, "find", lambda name: str(fake))
    out = tmp_path / "out.pdf"
    assert reflow._k2pdfopt(locked, out, 400, 600, SECRET) == 2
    no_secret(argvs)
    assert "-pw" not in argvs[0]
    with pikepdf.open(out) as pdf:
        assert len(pdf.pages) == 2


@needs_gs
def test_printcheck_separations(locked, tmp_path, argvs):
    out = printcheck.compare_separations(locked, locked, [(1, 1), (2, 2)], password=SECRET)
    no_secret(argvs)
    assert out == []


@pytest.mark.skipif(shutil.which("qpdf") is None, reason="qpdf is not installed")
def test_printcheck_qpdf(locked, argvs):
    assert printcheck.qpdf_check(locked, SECRET) == 0
    no_secret(argvs)
    # (with a wrong one, qpdf still refuses it)
    assert printcheck.qpdf_check(locked, "wrong") == 2
