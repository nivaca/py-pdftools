"""tools/release.py y el Flatpak: no sale en las versiones, salvo que se pida con --flatpak."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parent.parent / "tools" / "release.py"


class Planned(Exception):
    """Stops the release right after it chose its files."""


def files_of(monkeypatch, *argv) -> list[str]:
    spec = importlib.util.spec_from_file_location("release_tool_flatpak", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    chosen = []

    def check(self):
        chosen.extend(self.files)
        raise Planned

    # (sin rpmspec ni herramientas: solo la elección de los archivos)
    monkeypatch.setattr(module, "rpm", lambda: "build/rpm/x.noarch.rpm")
    monkeypatch.setattr(module.Release, "check", check)
    with pytest.raises(Planned):
        module.main(["--dry-run", "--no-firefox", *argv])
    return chosen


def test_no_flatpak_unless_asked(monkeypatch):
    assert not [f for f in files_of(monkeypatch) if f.endswith(".flatpak")]
    assert [f for f in files_of(monkeypatch, "--flatpak") if f.endswith(".flatpak")]
