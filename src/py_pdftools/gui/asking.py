"""Preguntar por la selección (core/ask.py) en la ventana: un submenú del texto seleccionado (Explicarlo,
Traducirlo, Resumirlo, Definir las palabras, Preguntar…) y una ventana con la conversación, donde la respuesta
aparece mientras el modelo la escribe; se puede seguir preguntando, detener, copiar la respuesta o guardarla
como nota junto al texto."""

from __future__ import annotations

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMenu, QPushButton, QTextBrowser,
    QVBoxLayout,
)

from ..core import ask, config, interface
from ..core.interface import tr


def enabled() -> bool:
    return bool(config.get("ask_enabled"))


class Answer(QThread):
    """The answer to MESSAGES, read in a thread of its own; each piece comes by the signal piece."""

    piece = Signal(str)
    failed = Signal(str)

    def __init__(self, address: str, model: str, messages: list[dict], parent=None):
        super().__init__(parent)
        self.address, self.model, self.messages = address, model, messages
        self.stopped = False

    def run(self):
        try:
            for piece in ask.stream(self.address, self.model, self.messages, lambda: self.stopped):
                self.piece.emit(piece)
        except ask.AskError as e:
            self.failed.emit(str(e))


class AskDialog(QDialog):
    """A conversation about TEXT, begun with ACTION (see ask.ACTIONS, or 'ask' with QUESTION)."""

    def __init__(self, window, text: str, action: str, question: str = "", place: tuple | None = None):
        super().__init__(window)
        self.window_ = window
        self.place = place  # (page, rect) of the selection: where a note goes
        self.setWindowTitle(tr("Ask about the selection"))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(620, 560)
        self.address = str(config.get("ask_address") or ask.ADDRESSES["ollama"])
        self.model = str(config.get("ask_model") or "")
        where = tr("on this computer") if ask.is_local(self.address) else tr("NOT on this computer: {address}",
                                                                           address=self.address)
        self.who = QLabel(tr("Model: {model}, {where}", model=self.model or "?", where=where))
        self.who.setWordWrap(True)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        self.follow = QLineEdit()
        self.follow.setPlaceholderText(tr("Ask something more…"))
        self.follow.returnPressed.connect(self.ask_more)
        self.send = QPushButton(tr("Ask"))
        self.send.clicked.connect(self.ask_more)
        self.stop_button = QPushButton(tr("Stop"))
        self.stop_button.clicked.connect(self.stop)
        self.copy = QPushButton(tr("Copy the answer"))
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.last_answer()))
        self.note = QPushButton(tr("Keep it as a note"))
        self.note.setToolTip(tr("The last answer, in a note beside the text selected"))
        self.note.clicked.connect(self.keep_as_note)
        self.note.setEnabled(place is not None and window.canvas.editable)
        row = QHBoxLayout()
        row.addWidget(self.follow, 1)
        row.addWidget(self.send)
        row.addWidget(self.stop_button)
        bottom = QHBoxLayout()
        bottom.addWidget(self.copy)
        bottom.addWidget(self.note)
        bottom.addStretch(1)
        lay = QVBoxLayout(self)
        lay.addWidget(self.who)
        lay.addWidget(self.view, 1)
        lay.addLayout(row)
        lay.addLayout(bottom)
        title = window.doc.metadata.get("title") if window.doc is not None and window.doc.metadata else ""
        title = title or (window.path.name if window.path else "")
        language = ask.language_name(interface._code)
        self.messages = ask.messages_for(action, text, title, language, question)
        shown = question if action == "ask" else tr(next(n for k, n, _ in ask.ACTIONS if k == action))
        self.answers: list[str] = []
        self.worker: Answer | None = None
        self._say(shown, " ".join(text.split())[:400])

    def _say(self, question: str, passage: str = ""):
        """QUESTION shown, and sent with the conversation so far."""
        cursor = self.view.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        quoted = f"<blockquote><i>{passage.replace('<', '&lt;')}</i></blockquote>" if passage else ""
        cursor.insertHtml(f"<p><b>{question.replace('<', '&lt;')}</b></p>{quoted}<p></p>")
        self.answers.append("")
        self.worker = Answer(self.address, self.model, list(self.messages), self)
        self.worker.piece.connect(self._piece)
        self.worker.failed.connect(self._failed)
        self.worker.finished.connect(self._done)
        self._busy(True)
        self.worker.start()

    def _piece(self, text: str):
        self.answers[-1] += text
        cursor = self.view.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(text)
        self.view.setTextCursor(cursor)
        self.view.ensureCursorVisible()

    def _failed(self, message: str):
        cursor = self.view.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertHtml(f"<p style='color:#c62828'>{message.replace('<', '&lt;')}</p>")

    def _done(self):
        # (la respuesta entra en la conversación, para la pregunta siguiente)
        if self.answers and self.answers[-1]:
            self.messages.append({"role": "assistant", "content": self.answers[-1]})
        self.view.textCursor().insertHtml("<p></p>")
        self._busy(False)

    def _busy(self, busy: bool):
        self.send.setEnabled(not busy)
        self.follow.setEnabled(not busy)
        self.stop_button.setEnabled(busy)
        self.copy.setEnabled(not busy and bool(self.last_answer()))

    def last_answer(self) -> str:
        return next((a for a in reversed(self.answers) if a.strip()), "").strip()

    def ask_more(self):
        question = self.follow.text().strip()
        if not question or (self.worker is not None and self.worker.isRunning()):
            return
        self.follow.clear()
        self.messages.append({"role": "user", "content": question})
        self._say(question)

    def stop(self):
        if self.worker is not None:
            self.worker.stopped = True

    def keep_as_note(self) -> bool:
        """The last answer in a note beside the selection (on its page)."""
        answer = self.last_answer()
        if not answer or self.place is None:
            return False
        return self.window_.note_with_text(*self.place, answer)

    def closeEvent(self, event):
        self.stop()
        if self.worker is not None:
            self.worker.wait(3000)
        super().closeEvent(event)


def add_menu(menu: QMenu, window, text: str) -> QMenu | None:
    """The submenu Ask about it in MENU (the menu of the text selected), if the settings allow it."""
    if not enabled() or not text.strip():
        return None
    sub = menu.addMenu(tr("Ask about it"))
    for key, name, _ in ask.ACTIONS:
        sub.addAction(tr(name), lambda k=key: window.ask_about_selection(text, k))
    sub.addSeparator()
    sub.addAction(tr("Ask a question…"), lambda: window.ask_about_selection(text, "ask"))
    return sub


class AskingMixin:
    """(Mixed into MainWindow.)"""

    def ask_about_selection(self, text: str, action: str, question: str | None = None) -> AskDialog | None:
        """A conversation about TEXT (the selection), begun with ACTION; with 'ask', the question is asked first."""
        if action == "ask" and question is None:
            question, ok = QInputDialog.getText(self, tr("Ask about the selection"), tr("Your question:"))
            if not ok or not question.strip():
                return None
        found = self.canvas.selection_rects()
        place = None
        if found:
            page = min(found)
            place = (page, tuple(found[page][0]))
        dialog = AskDialog(self, text, action, question or "", place)
        dialog.show()
        return dialog

    def note_with_text(self, page: int, rect: tuple, text: str) -> bool:
        """A note with TEXT beside RECT (the selection) on PAGE."""
        import dataclasses

        from ..annotate import annots

        if self.doc is None or not 0 <= page < self.count:
            return False
        size = self.doc[page].rect
        x = min(rect[2] + 4, size.width - annots.NOTE_SIZE)
        y = min(max(rect[1], 0), size.height - annots.NOTE_SIZE)
        frame = (round(x, 2), round(y, 2), round(x + annots.NOTE_SIZE, 2), round(y + annots.NOTE_SIZE, 2))
        note = dataclasses.replace(self.new_annotation("note", page, frame), contents=text)
        self.add(note)  # (con su texto ya: no se abre el editor)
        return True
