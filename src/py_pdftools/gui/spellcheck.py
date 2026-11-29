"""El subrayado de las palabras mal escritas en los editores de las anotaciones (el comentario del panel, el texto
escrito sobre la página), y el menú con las sugerencias: véase core/spelling.py."""

from __future__ import annotations

import weakref

from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat, QTextCursor

from ..core import config, spelling
from ..core.interface import tr

_ALL: weakref.WeakSet = weakref.WeakSet()  # (every highlighter: the settings change them all)


def checker():
    """The dictionary of the settings, or None (spell check off, or no enchant, or no dictionary)."""
    if not config.get("spell_check") or not spelling.available():
        return None
    return spelling.dictionary(spelling.best_language(str(config.get("spell_language") or "")))


class Speller(QSyntaxHighlighter):
    """Underlines, with a wavy red line, the words of a text document the dictionary doesn't know."""

    _UNSET = object()

    def __init__(self, document):
        super().__init__(document)
        # (el diccionario, al haber texto que revisar: cargarlo al hacer la ventana costaba 18 ms del arranque)
        self.checker = self._UNSET
        self.look = QTextCharFormat()
        self.look.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
        self.look.setUnderlineColor(QColor("#d32f2f"))
        _ALL.add(self)

    def highlightBlock(self, text: str):
        if not text.strip():
            return
        if self.checker is self._UNSET:
            self.checker = checker()
        for start, length in spelling.misspelt(text, self.checker):
            self.setFormat(start, length, self.look)

    def refresh(self):
        self.checker = checker()
        self.rehighlight()


def refresh_all():
    """After the settings changed (or a word was added): every editor checked again."""
    spelling.forget()
    for speller in list(_ALL):
        try:
            speller.refresh()
        except RuntimeError:  # (its document is gone)
            pass


def word_at(cursor: QTextCursor) -> QTextCursor:
    """CURSOR with the word under it selected (letters and inner apostrophes)."""
    block = cursor.block()
    text, at = block.text(), cursor.positionInBlock()
    for m in spelling.WORD.finditer(text):
        if m.start() <= at <= m.end():
            word = QTextCursor(block)
            word.setPosition(block.position() + m.start())
            word.setPosition(block.position() + m.end(), QTextCursor.MoveMode.KeepAnchor)
            return word
    return QTextCursor()


def add_suggestions(menu, cursor: QTextCursor, done=None) -> bool:
    """At the top of MENU, the suggestions for the misspelt word under CURSOR and Add to the dictionary; DONE is
    called after a word is replaced. Whether there was a misspelt word."""
    check = checker()
    word = word_at(cursor)
    text = word.selectedText()
    if check is None or not text or not spelling.misspelt(text, check):
        return False
    first = menu.actions()[0] if menu.actions() else None
    found = spelling.suggestions(text.replace("’", "'"), check)

    def replace(new: str):
        word.insertText(new)  # (one step of the editor's undo)
        if done is not None:
            done()

    def add():
        spelling.add_word(text.replace("’", "'"), check)
        refresh_all()

    for s in found:
        action = menu.addAction(s, lambda s=s: replace(s))
        font = action.font()
        font.setBold(True)
        action.setFont(font)
        menu.insertAction(first, action)
    if not found:
        none = menu.addAction(tr("No suggestions"))
        none.setEnabled(False)
        menu.insertAction(first, none)
    menu.insertAction(first, menu.addAction(tr("Add “{word}” to the dictionary", word=text), add))
    if first is not None:
        menu.insertSeparator(first)
    return True

