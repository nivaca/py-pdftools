"""La ortografía en los editores de las anotaciones (core/spelling.py, gui/spellcheck.py), con un diccionario
de prueba, y con enchant si está instalado."""

import pytest
from PySide6.QtWidgets import QApplication, QMenu

from py_pdftools.core import spelling


class Fake:
    """A dictionary that knows a few words."""

    def __init__(self):
        self.words = {"the", "quick", "brown", "fox", "don't"}

    def check(self, word):
        return word.lower() in self.words

    def suggest(self, word):
        return ["quick"] if word.startswith("q") else []

    def add(self, word):
        self.words.add(word.lower())


@pytest.fixture
def fake(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    d = Fake()
    from py_pdftools.gui import spellcheck

    monkeypatch.setattr(spellcheck, "checker", lambda: d)
    return d


def test_misspelt_words():
    d = Fake()
    text = "The qiuck brown fox, don\u2019t NASA x 2024 jumpd"
    found = [text[s:s + n] for s, n in spelling.misspelt(text, d)]
    assert found == ["qiuck", "jumpd"]  # (not the acronym, nor one letter, nor numbers)
    assert spelling.misspelt("anything", None) == []
    assert spelling.suggestions("qiuck", d) == ["quick"]


def test_underlined_and_corrected(fake):
    from PySide6.QtGui import QTextCursor

    from py_pdftools.gui.listing import CommentEdit
    from py_pdftools.gui.spellcheck import add_suggestions

    edit = CommentEdit()
    edit.setPlainText("The qiuck fox")
    block = edit.document().firstBlock()
    under = [f for f in block.layout().formats() if f.format.underlineStyle() ==
             f.format.underlineStyle().SpellCheckUnderline]
    assert [(f.start, f.length) for f in under] == [(4, 5)]
    cursor = QTextCursor(edit.document())
    cursor.setPosition(6)  # (inside qiuck)
    menu = QMenu()
    menu.addAction("Copy")
    done = []
    assert add_suggestions(menu, cursor, lambda: done.append(1))
    names = [a.text() for a in menu.actions()]
    assert names[0] == "quick" and "Copy" in names
    menu.actions()[0].trigger()
    assert edit.toPlainText() == "The quick fox" and done == [1]
    edit.document().undo()  # (one step back)
    assert edit.toPlainText() == "The qiuck fox"
    # Añadida al diccionario, ya no se subraya
    cursor.setPosition(6)
    menu = QMenu()
    add_suggestions(menu, cursor)
    next(a for a in menu.actions() if "dictionary" in a.text()).trigger()
    assert fake.check("qiuck")
    cursor.setPosition(1)
    assert not add_suggestions(QMenu(), cursor)  # (a good word: nothing offered)
    edit.deleteLater()


@pytest.mark.skipif(not spelling.available() or "en_US" not in spelling.languages(),
                    reason="needs enchant, with an English dictionary")
def test_with_enchant(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    spelling.forget()
    d = spelling.dictionary("en_US")
    assert [n for _, n in spelling.misspelt("The quikc brown fox", d)] == [5]
    assert "quick" in spelling.suggestions("quikc", d)
    spelling.add_word("Vergilius", d)
    assert d.check("Vergilius") and "Vergilius" in spelling.words_path().read_text(encoding="utf-8")
    spelling.forget()
    assert spelling.best_language("en_US") == "en_US"


def test_in_the_long_fields_of_forms(fake):
    """The text fields of several lines of a form (gui/forming.py PlainEdit) are checked too."""
    from py_pdftools.gui.forming import PlainEdit

    done = []
    edit = PlainEdit(lambda: done.append(True))
    edit.setPlainText("The brown fxo")
    block = edit.document().firstBlock()
    under = [f for f in block.layout().formats() if f.format.underlineStyle() ==
             f.format.underlineStyle().SpellCheckUnderline]
    assert [(f.start, f.length) for f in under] == [(10, 3)]
