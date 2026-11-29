"""Abrir la carpeta que contiene el documento (core/reveal.py, Archivo > Abrir la carpeta que lo contiene)."""

import sys
from pathlib import Path

import pytest

from py_pdftools.core import reveal


def test_commands(tmp_path, monkeypatch):
    path = tmp_path / "a b.pdf"
    path.write_bytes(b"%PDF")
    monkeypatch.setattr(sys, "platform", "win32")
    assert reveal.command(path) == ["explorer", f"/select,{path.resolve()}"]
    monkeypatch.setattr(sys, "platform", "darwin")
    assert reveal.command(path) == ["open", "-R", str(path.resolve())]
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/gdbus")
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/x")
    found = reveal.command(path)
    assert found[:2] == ["gdbus", "call"] and f"['{path.resolve().as_uri()}']" in found
    monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS")
    assert reveal.command(path) is None


def test_the_folder_when_nothing_better(tmp_path, monkeypatch):
    monkeypatch.setattr(reveal, "command", lambda path: None)
    opened = []
    assert reveal.reveal(tmp_path / "a.pdf", lambda f: opened.append(f) or True)
    assert opened == [tmp_path.resolve()]
    monkeypatch.setattr(reveal, "command", lambda path: ["false"])
    opened.clear()
    if sys.platform != "win32":
        reveal.reveal(tmp_path / "a.pdf", lambda f: opened.append(f) or True)
        assert opened == [tmp_path.resolve()]  # (the file manager didn't answer: the folder itself)
