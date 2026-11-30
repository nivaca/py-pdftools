"""Los programas de fuera se buscan también donde los pone el intérprete de órdenes (core/searchpath.py): el PATH
de una sesión de escritorio no tiene lo que añaden config.fish o .bashrc, como TeX Live en /opt/texlive."""

from __future__ import annotations

import os
import sys

import pytest

from py_pdftools.core import searchpath


@pytest.mark.skipif(sys.platform == "win32", reason="a shell script")
def test_the_shells_path_is_added_and_kept(tmp_path, monkeypatch):
    texbin = tmp_path / "texlive" / "bin"
    texbin.mkdir(parents=True)
    (texbin / "pdflatex").write_text("#!/bin/sh\n")
    (texbin / "pdflatex").chmod(0o755)
    shell = tmp_path / "myshell"
    # (un intérprete que saluda antes de dar su PATH: el saludo queda fuera de las marcas)
    shell.write_text(f'#!/bin/sh\necho "Welcome"\nprintf "\\n@@PATH@@/usr/bin:{texbin}@@PATH@@\\n"\n')
    shell.chmod(0o755)
    monkeypatch.setenv("SHELL", str(shell))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setattr(searchpath, "_shells", lambda: [str(shell)])
    monkeypatch.setattr(searchpath, "KNOWN", ())
    assert searchpath.ask(str(shell)) == ["/usr/bin", str(texbin)]
    assert searchpath.widen(background=False) == [str(texbin)]
    assert os.environ["PATH"] == f"/usr/bin:/bin:{texbin}"  # (added at the end: what was there comes first)
    assert str(texbin) in searchpath.saved()
    # La vez siguiente, lo guardado se añade al empezar, antes de preguntar
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setattr(searchpath, "refresh", lambda: [])
    assert searchpath.widen(background=False) == [str(texbin)]


def test_a_shell_that_says_nothing(tmp_path):
    assert searchpath.ask(str(tmp_path / "missing")) == []
    assert searchpath.add([str(tmp_path / "not-there")]) == []
