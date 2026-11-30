"""Help > What's new (gui/whatsnew.py): the latest versions of the changelog, in the language of the interface;
the package's copies of the changelogs are those of the project."""

from __future__ import annotations

from pathlib import Path

from py_pdftools.gui import whatsnew

ROOT = Path(__file__).resolve().parent.parent


def test_the_copies_are_the_changelogs():
    """(the changelogs at the root are not installed: the package carries copies, which must not fall behind)"""
    for root, copy in (("CHANGELOG.md", "CHANGELOG_en.md"), ("CHANGELOG_es.md", "CHANGELOG_es.md")):
        assert (whatsnew.FOLDER / copy).read_text(encoding="utf-8") == (ROOT / root).read_text(encoding="utf-8"), \
            f"copy {root} to src/py_pdftools/help/{copy}"


def test_the_latest_versions_in_each_language():
    english, spanish = whatsnew.changelog("en"), whatsnew.changelog("es")
    assert english.startswith("# Changelog") and spanish.startswith("# Registro de cambios")
    assert whatsnew.changelog("fr") == english  # (another language: English)
    shown = whatsnew.latest(english, 3)
    assert shown.startswith("## ") and shown.count("\n## ") == 2 and "All notable" not in shown


def test_the_dialog(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from py_pdftools import __version__

    dialog = whatsnew.WhatsNew()
    assert __version__ in dialog.windowTitle()
    text = dialog.text.toPlainText()
    from py_pdftools import __version__

    # (the version of the program among those shown: a fixed one falls out as new ones come)
    assert __version__ in text and "full list" in text
