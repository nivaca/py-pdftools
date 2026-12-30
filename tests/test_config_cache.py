"""La configuración escrita queda como ya leída (core/config.py): lo que da read() después de write() es lo
mismo que daría leer el archivo de nuevo, sin leerlo."""

from __future__ import annotations

import tomllib
from pathlib import Path

from py_pdftools.core import config


def test_what_was_written_is_what_reading_gives(tmp_path, monkeypatch):
    monkeypatch.setenv(config.ENV, str(tmp_path))
    data = {
        "parameters": {"interface": "es", "gpu": True, "zoom": 1.25, "count": 7, "empty": [],
                       "pair": (1, 2), "nested": [[1, "a"], (True, 0.5)], "path": Path("/tmp/a b.pdf"),
                       "none": None, "odd": 'quote " and \\ and \t tab\x01', "mixed": [{"a": 1}]},
        "window": {"places": {"/home/x/libro ñ.pdf": [3, 0.0, 1.5, 2, 0], "plain key": [1]},
                   "geometry": "@ByteArray:AAAA", "toolbars": "x"},
        "empty table": {},
        "not a table": 5,  # (only tables are written)
    }
    config.write(data)
    cached = config.read()
    # (leído del archivo, sin la caché: lo mismo, y en el mismo orden)
    from_file = tomllib.loads(config.config_path().read_text(encoding="utf-8"))
    assert cached == from_file
    assert list(cached) == list(from_file) and list(cached["window"]) == list(from_file["window"])
    assert list(cached["parameters"]) == list(from_file["parameters"])
    # Not read again: the file is not parsed while it stays as written
    monkeypatch.setattr(config.tomllib, "loads", lambda text: (_ for _ in ()).throw(AssertionError("parsed")))
    assert config.get("interface") == "es"
    config.set("zoom", 2.0)
    assert config.get("zoom") == 2.0


def test_a_change_from_outside_is_read(tmp_path, monkeypatch):
    """Another program (or the command line) writing the file after: its text is read, not what was kept."""
    monkeypatch.setenv(config.ENV, str(tmp_path))
    config.set("interface", "es")
    config.config_path().write_text('[parameters]\ninterface = "en"\ntabs = false\n', encoding="utf-8")
    assert config.get("interface") == "en" and config.get("tabs") is False


def test_the_copy_given_is_its_own(tmp_path, monkeypatch):
    """What write keeps is not the caller's dictionary: changing that after does not change the settings."""
    monkeypatch.setenv(config.ENV, str(tmp_path))
    data = {"parameters": {"interface": "es"}, "window": {"places": {"a": [1, 2]}}}
    config.write(data)
    data["parameters"]["interface"] = "fr"
    data["window"]["places"]["a"].append(3)
    assert config.read() == {"parameters": {"interface": "es"}, "window": {"places": {"a": [1, 2]}}}
