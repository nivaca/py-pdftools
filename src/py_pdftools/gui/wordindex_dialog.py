"""Herramientas > Índice de palabras (del pdf-word-finder del autor; la búsqueda está en pages/wordfinder.py): los
términos, uno por renglón (o leídos de una lista), se buscan en el documento abierto, tal como está en la ventana,
con sus etiquetas. El informe dice en qué páginas aparece cada uno, en renglones listos para un índice, o en
detalle, con fragmentos de contexto; se copia o se guarda como texto o como CSV. Las opciones del informe lo
redibujan al momento, y las de la búsqueda buscan de nuevo solas (sobre el texto ya leído); la lectura de las
páginas tiene su barra y se puede detener. Un doble clic en una página del informe va a ella."""

from __future__ import annotations

import dataclasses
import re
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication, QKeySequence, QShortcut, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QSplitter, QVBoxLayout, QWidget,
)

from ..core.interface import ntr, tr
from ..pages import wordfinder as wf
from .remember import remember

# Cada cuánto, como mucho, se redibuja la barra mientras se leen las páginas (segundos)
_TICK = 0.05


def terms_help() -> str:
    """How to write the terms (F1 in the dialog)."""
    # Un párrafo por texto: así se traducen uno a uno
    return "\n\n".join((
        tr("One term on each line: a word, or a phrase, which is found even when it is split across two lines. "
           "A # begins a comment, left out up to the end of the line."),
        tr("A term that begins with re: is a regular expression, as re:virtu(s|tem|tis); with “{all}”, all of "
           "them are, without re:.", all=tr("Every term is a regular expression")),
        tr("Only whole words are found, unless “{whole}” is unticked: “amor” is not found in “amoris”. Capitals "
           "and small letters are the same, unless “{case}” is ticked; accents count, unless “{accents}” is.",
           whole=tr("Whole words only"), case=tr("Match case"), accents=tr("Ignore accents")),
        tr("The options of the report (alphabetical order, the page in the file, detailed, context) change it at "
           "once; those of the search search again by themselves."),
    ))


class WordIndexDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setWindowTitle(tr("Word index"))
        self.result: wf.Result | None = None
        self._options: wf.Options | None = None  # (las de la búsqueda que dio self.result, para resaltar)
        self._pages: wf.Pages | None = None  # (el texto de las páginas, leído una vez por diálogo)
        self._reading = False
        self._cancel = False

        self.terms = QPlainTextEdit()
        self.terms.setPlaceholderText(tr("One word, phrase or pattern on each line (re: before a regular "
                                         "expression; # begins a comment)"))
        load = QPushButton(tr("Read a list…"))
        load.setToolTip(tr("Read the terms from a text file ({key})", key=_key("Ctrl+L")))
        load.clicked.connect(self.load_list)
        left = QWidget()
        lay = QVBoxLayout(left)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel(tr("Terms:")))
        lay.addWidget(self.terms, 1)
        lay.addWidget(load)

        def box(text, tip=""):
            check = QCheckBox(text)
            check.setToolTip(tip)
            return check

        self.whole = box(tr("Whole words only"), tr("Unticked, the terms are found inside words too"))
        self.whole.setChecked(True)
        self.case = box(tr("Match case"))
        self.accents = box(tr("Ignore accents"))
        self.dehyphen = box(tr("Join the words split at the end of a line"))
        self.dehyphen.setChecked(True)
        self.regex = box(tr("Every term is a regular expression"), tr("Or put re: before each one that is"))
        self.regex_word = box(tr("Regular expressions, too, as whole words"))
        self.logical = box(tr("Also the page in the file, where it differs from the label"))
        self.alpha = box(tr("In alphabetical order"))
        self.detailed = box(tr("Detailed: how many times, and on which pages"))
        self.context = box(tr("With context:"))
        self.context_width = QSpinBox()
        self.context_width.setRange(10, 400)
        self.context_width.setValue(60)
        self.context_width.setSuffix(" " + tr("characters"))
        self.context.toggled.connect(lambda on: self.detailed.setChecked(True) if on else None)
        options = QGridLayout()
        for i, check in enumerate((self.whole, self.case, self.accents, self.dehyphen, self.regex, self.regex_word,
                                   self.logical, self.alpha, self.detailed)):
            options.addWidget(check, i % 5, i // 5)
        ctx = QHBoxLayout()
        ctx.addWidget(self.context)
        ctx.addWidget(self.context_width)
        ctx.addStretch(1)
        options.addLayout(ctx, 4, 1)

        # La numeración del documento, dicha al abrir: con ella se sabe qué etiquetas dará el índice
        self.numbering = QLabel()
        self.numbering.setWordWrap(True)
        self.notes = QLabel()
        self.notes.setWordWrap(True)
        self.notes.setStyleSheet("color: palette(placeholder-text);")
        self.notes.hide()
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        self.report.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.report.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.report.mouseDoubleClickEvent = self._go_to_line
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        right = QWidget()
        rlay = QVBoxLayout(right)
        rlay.setContentsMargins(0, 0, 0, 0)
        rlay.addWidget(self.numbering)
        rlay.addWidget(QLabel(tr("Where they are:")))
        rlay.addWidget(self.notes)
        rlay.addWidget(self.report, 1)
        rlay.addWidget(self.summary)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([260, 540])

        self.b_find = QPushButton(tr("Find"))
        self.b_find.setDefault(True)
        self.b_find.setToolTip(tr("Search the document ({key} or {other})", key=_key("Ctrl+Return"),
                                  other=_key("F5")))
        self.b_find.clicked.connect(self.find)
        # Mientras se leen las páginas: cuántas van, y con qué detenerlo (también Esc)
        self.progress = QProgressBar()
        self.progress.setFormat(tr("Reading page %v of %m"))
        self.b_cancel = QPushButton(tr("Cancel"))
        self.b_cancel.setToolTip(tr("Stop reading the pages (Esc)"))
        self.b_cancel.clicked.connect(self.cancel)
        for w in (self.progress, self.b_cancel):
            w.hide()
        self.b_copy = QPushButton(tr("Copy"))
        self.b_copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.report.toPlainText()))
        self.b_txt = QPushButton(tr("Save as text…"))
        self.b_txt.setToolTip(tr("The list, in alphabetical order ({key})", key=_key("Ctrl+S")))
        self.b_txt.clicked.connect(self.save_txt)
        self.b_csv = QPushButton(tr("Save as CSV…"))
        self.b_csv.setToolTip(tr("A row for each term and page, with how many times and the context ({key})",
                                 key=_key("Ctrl+Shift+S")))
        self.b_csv.clicked.connect(self.save_csv)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.reject)
        for b in (self.b_copy, self.b_txt, self.b_csv):
            b.setEnabled(False)
        buttons = QHBoxLayout()
        buttons.addWidget(self.b_find)
        buttons.addWidget(self.progress, 1)
        buttons.addWidget(self.b_cancel)
        buttons.addStretch(1)
        for b in (self.b_copy, self.b_txt, self.b_csv, close):
            buttons.addWidget(b)

        lay = QVBoxLayout(self)
        lay.addWidget(split, 1)
        lay.addLayout(options)
        lay.addLayout(buttons)
        self.resize(860, 600)

        # Keys: they belong to this dialog alone, which has its own window
        for keys, slot in ((("Ctrl+Return", "Ctrl+Enter", "F5"), self.find), (("Ctrl+L",), self.load_list),
                           ((QKeySequence.StandardKey.Save,), self.save_txt), (("Ctrl+Shift+S",), self.save_csv),
                           ((QKeySequence.StandardKey.HelpContents,), self.show_help)):
            for key in keys:
                QShortcut(QKeySequence(key), self, slot)

        # Las opciones de la última vez (también si se cierra con Cerrar)
        remember(self, "word_index", always=True)
        # The options of the report redraw it; those of the search search again, a moment after the last change
        for check in (self.logical, self.alpha, self.detailed, self.context):
            check.toggled.connect(self.render)
        self._again = QTimer(self)
        self._again.setSingleShot(True)
        self._again.setInterval(250)
        self._again.timeout.connect(self._search_again)
        for check in (self.whole, self.case, self.accents, self.dehyphen, self.regex, self.regex_word):
            check.toggled.connect(self._again.start)
        self.context_width.valueChanged.connect(self._again.start)
        self._show_numbering()

    def _show_numbering(self):
        w = self.window
        labels, has = wf.labels_of(w.doc, w.page_labels() if w.ranges else [])
        count = w.doc.page_count
        if has:
            self.numbering.setText(ntr("{count} page, numbered {runs}.", "{count} pages, numbered {runs}.", count,
                                       runs=wf.describe_labels(labels)))
        else:
            self.numbering.setText(ntr("{count} page, without page labels: given by its place in the file.",
                                       "{count} pages, without page labels: given by their place in the file.",
                                       count))

    # ----------------------------------------------------------------- the search

    def options(self) -> wf.Options:
        # (los fragmentos se hacen siempre: mostrarlos o no es cosa del informe)
        return wf.Options(regex=self.regex.isChecked(), regex_word=self.regex_word.isChecked(),
                          substring=not self.whole.isChecked(), case_sensitive=self.case.isChecked(),
                          ignore_accents=self.accents.isChecked(), dehyphenate=self.dehyphen.isChecked(),
                          context_width=self.context_width.value())

    def pages(self) -> wf.Pages | None:
        """The text and the labels of the document as the window has it (its labels, as Foliate shows them);
        None if the reading was stopped."""
        if self._pages is None:
            w = self.window
            self._reading, self._cancel = True, False
            self.progress.setRange(0, w.doc.page_count)
            self.progress.setValue(0)
            for b in (self.progress, self.b_cancel):
                b.show()
            self.b_find.setEnabled(False)
            last = [0.0]

            def step(done, total):
                # Dibujar y atender los clics, pero no en cada página: costaría más que leerlas
                now = time.monotonic()
                if now - last[0] >= _TICK:
                    last[0] = now
                    self.progress.setValue(done)
                    QApplication.processEvents()
                return not self._cancel

            try:
                # (las etiquetas de la ventana, con lo que aún no se ha guardado; sin intervalos, no las hay)
                self._pages = wf.pages_of(w.doc, w.page_labels() if w.ranges else [], step)
            except wf.Cancelled:
                self._note(tr("The reading of the pages was stopped."))
            finally:
                self._reading = False
                for b in (self.progress, self.b_cancel):
                    b.hide()
                self.b_find.setEnabled(True)
        return self._pages

    def cancel(self):
        self._cancel = True

    def _note(self, text: str):
        # Sin nada que decir, la franja no ocupa sitio
        self.notes.setText(text)
        self.notes.setVisible(bool(text))

    def keyPressEvent(self, event):
        # Esc stops the reading, and closes the dialog only when nothing is being read
        if event.key() == Qt.Key.Key_Escape and self._reading:
            self.cancel()
            event.accept()
            return
        super().keyPressEvent(event)

    def reject(self):
        self.cancel()
        super().reject()

    def _search_again(self):
        # Only once there is a result: before that, Find decides when
        if self.result is not None and not self._reading:
            self.find(quiet=True)

    def find(self, quiet: bool = False) -> bool:
        """Search the terms; QUIET (a search again after an option changed) says a bad pattern above the report,
        instead of in a message."""
        if self._reading:
            return False
        terms = wf.read_terms(self.terms.toPlainText().splitlines())
        if not terms:
            self._note(tr("Write the terms to find, one on each line."))
            return False
        pages = self.pages()
        if pages is None:
            return False
        options = self.options()
        try:
            self.result = wf.search(pages, terms, options)
        except wf.PatternError as exc:
            if quiet:
                self._note(str(exc))
            else:
                QMessageBox.warning(self, tr("Word index"), str(exc))
            return False
        self._options = options
        self.render()
        return True

    def _detailed(self) -> bool:
        return self.detailed.isChecked() or self.context.isChecked()

    def render(self):
        """The last result, drawn with the options of the report as they are now (no new search)."""
        if self.result is None:
            return
        lines = wf.report_lines(self.result, show_logical=self.logical.isChecked(), detailed=self._detailed(),
                                alphabetical=self.alpha.isChecked(), context=self.context.isChecked())
        self._note("\n".join(wf.report_notes(self.result, detailed=self._detailed())))
        self._write(lines)
        found = sum(1 for t in self.result.terms if self.result.hits.get(t))
        self.summary.setText(ntr("{count} term found", "{count} terms found", found) + ", " + ntr(
            "{count} time", "{count} times", self.result.total()) + ", " + ntr(
            "on {count} page", "on {count} pages", self.result.pages_with_hits()) + ".")
        for b in (self.b_copy, self.b_txt, self.b_csv):
            b.setEnabled(bool(lines))

    def _write(self, lines: list[wf.Line]):
        """The lines in the report box: the terms in bold, each place highlighted in the fragments of context."""
        self.report.clear()
        doc = self.report.document()
        cursor = QTextCursor(doc)
        pal = self.report.palette()
        plain = QTextCharFormat()
        muted = QTextCharFormat()
        muted.setForeground(pal.placeholderText())
        bold = QTextCharFormat()
        bold.setFontWeight(QFont.Weight.Bold)
        # (los colores de la selección del tema: se leen en oscuro y en claro)
        place = QTextCharFormat()
        place.setBackground(pal.highlight())
        place.setForeground(pal.highlightedText())
        patterns = self._patterns()
        marks = []
        for i, line in enumerate(lines):
            if i:
                cursor.insertBlock()
            start = cursor.position()
            cursor.insertText(line.text, muted if line.kind in ("missing", "legend") else plain)
            if line.head:
                marks.append((start, line.head, bold))
            if line.kind == "snippet" and line.term in patterns:
                marks += [(start + m.start(), m.end() - m.start(), place)
                          for m in patterns[line.term].finditer(line.text)]
        if not lines:
            cursor.insertText(tr("None of the terms is in the document."), muted)
        # Los formatos, después del texto: insertar no los mueve de sitio
        for at, length, fmt in marks:
            cursor.setPosition(at)
            cursor.setPosition(at + length, QTextCursor.MoveMode.KeepAnchor)
            cursor.mergeCharFormat(fmt)
        self.report.moveCursor(QTextCursor.MoveOperation.Start)

    def _patterns(self) -> dict:
        """The patterns of the last search, to find the places in the fragments (as made ready as the text)."""
        o = self._options
        if o is None or self.result is None:
            return {}
        return {t: wf.build_pattern(t, as_regex=o.regex, substring=o.substring, case_sensitive=o.case_sensitive,
                                    ignore_accents=o.ignore_accents, regex_word=o.regex_word)
                for t in self.result.terms}

    def show_help(self):
        QMessageBox.information(self, tr("How to write the terms"), terms_help())

    def _go_to_line(self, event):
        """A double click on a page of the detailed report (or a page of the list) goes to it."""
        QPlainTextEdit.mouseDoubleClickEvent(self.report, event)
        if self.result is None:
            return
        cursor = self.report.cursorForPosition(event.position().toPoint())
        line = cursor.block().text()
        m = re.match(r"\s{4}(\S+)", line)  # (una página del informe detallado, con su sangría)
        word = cursor.selectedText().strip(",") if m is None else m.group(1)
        labels = self.pages().labels
        if word in labels:
            self.window.show_page(labels.index(word))

    # ----------------------------------------------------------------- the list, and saving

    def load_list(self):
        name, _ = QFileDialog.getOpenFileName(self, tr("A list of terms"), self.window.last_dir(),
                                              tr("Text files (*.txt);;All files (*)"))
        if not name:
            return
        try:
            text = Path(name).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            QMessageBox.warning(self, tr("Word index"), tr("{path} could not be read: {error}", path=name,
                                                            error=exc))
            return
        self.terms.setPlainText(text)

    def _save(self, title, filter_text, suffix, write):
        if self.result is None:
            return
        stem = self.window.path.stem if self.window.path is not None else "index"
        start = str(Path(self.window.last_dir()) / f"{stem}-{tr('index')}{suffix}")
        name, _ = QFileDialog.getSaveFileName(self, title, start, filter_text)
        if not name:
            return
        try:
            write(name)
        except OSError as exc:
            QMessageBox.warning(self, tr("Word index"), tr("{path} could not be written: {error}", path=name,
                                                            error=exc))
            return
        self.window.status_made(name, tr("Saved {path}", path=name))

    def save_txt(self):
        self._save(tr("Save the list as text"), tr("Text files (*.txt)"), ".txt",
                   lambda name: wf.write_txt(name, self.result, self.logical.isChecked()))

    def save_csv(self):
        self._save(tr("Save as CSV"), tr("CSV files (*.csv)"), ".csv", lambda name: wf.write_csv(name, self._shown()))

    def _shown(self) -> wf.Result:
        """The result, with its fragments of context only if the report shows them (as before, in the CSV)."""
        if self.context.isChecked():
            return self.result
        hits = {t: [h._replace(snippets=[]) for h in hs] for t, hs in self.result.hits.items()}
        return dataclasses.replace(self.result, hits=hits)


def _key(text: str) -> str:
    """A key as the system writes it (Ctrl+Return, in the language in use)."""
    return QKeySequence(text).toString(QKeySequence.SequenceFormat.NativeText)

