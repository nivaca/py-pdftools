"""Filling forms (mixed into MainWindow): the panel Form (View > Form fields, F6) has an editor for each field
of the document (a text, a check box, a choice of radio buttons, a list), in the order of the form, so that
Tab goes from one to the next; what is typed is checked, shown and summed as the form says (numbers, dates,
sums: see forms/formats.py); on the page, a click on a check box or a radio button sets it, and one on
another field takes the panel to it. Each value written is a step of the history (see
working.edit_document); Edit > Undo takes it back. The panel opens by itself with a document that has
fields."""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtGui
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDockWidget, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QListWidget, QMenu, QPlainTextEdit,
    QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ..core.interface import ntr, tr
from ..forms import fields, formats
from ..forms.fields import OFF, Field


class PlainEdit(QPlainTextEdit):
    """A text of several lines, which says when it is left (as QLineEdit does), and lets Tab go on; its misspelt
    words underlined, as in annotations (as GNOME Papers does in the multiline fields of forms)."""

    def __init__(self, done):
        super().__init__()
        self.done = done
        self.setTabChangesFocus(True)
        # (three lines of text high, whatever the size of the text: 64 pixels cut them when it was larger)
        self.setFixedHeight(self.fontMetrics().lineSpacing() * 3 + 2 * self.frameWidth() + 8)
        from .spellcheck import Speller

        self.speller = Speller(self.document())  # (las respuestas largas de un formulario, revisadas)

    def contextMenuEvent(self, event):
        # (las sugerencias para la palabra bajo el puntero, arriba del menú de siempre)
        from .spellcheck import add_suggestions

        menu = self.createStandardContextMenu()
        add_suggestions(menu, self.cursorForPosition(event.pos()), self.done)
        menu.exec(event.globalPos())
        menu.deleteLater()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.done()


class FormMixin:
    """(Mixed into MainWindow: it uses its document, its canvas and edit_document.)"""

    def _build_form(self):
        self.form_fields: list[Field] = []
        self._form_order: list[str] = []  # (el orden de cálculo del formulario)
        self._form_editors: dict[str, QWidget] = {}
        self._form_shown_for = None  # (el documento para el que el panel se abrió solo, una vez)
        self.form_head = QLabel()
        self.form_head.setWordWrap(True)
        self.form_layout = QFormLayout()
        self.form_layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.addLayout(self.form_layout)
        column.addStretch(1)  # (las filas arriba, sin estirarse)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(holder)
        self.form_scroll = scroll
        self.b_form_reset = QPushButton(tr("Reset the form"))
        self.b_form_reset.setToolTip(tr("Every field back to its first value (or empty)"))
        self.b_form_reset.clicked.connect(lambda: self.reset_form())
        self.b_form_export = QPushButton(tr("Export…"))
        self.b_form_export.setToolTip(tr("The values of the fields, as JSON, CSV, XFDF or FDF"))
        self.b_form_export.clicked.connect(lambda: self.export_form_dialog())
        self.b_form_import = QPushButton(tr("Import…"))
        self.b_form_import.setToolTip(tr("Fill the form with the values of a file (JSON, CSV, XFDF, FDF)"))
        self.b_form_import.clicked.connect(lambda: self.import_form_dialog())
        self.b_form_many = QPushButton(tr("Fill from a table…"))
        self.b_form_many.setToolTip(tr("This form filled once for each row of a table (CSV or JSON): a PDF each, "
                                       "for certificates or letters to a list of people"))
        self.b_form_many.clicked.connect(lambda: self.fill_many_dialog())
        # Campos nuevos, dibujados sobre la página (pages/formfields.py): el tipo, luego un recuadro
        from ..pages.formfields import KINDS

        self.b_form_add = QPushButton(tr("Add a field"))
        self.b_form_add.setToolTip(tr("A new field of the form: choose its kind, then drag where it goes"))
        add_menu = QMenu(self.b_form_add)
        for kind, (title, _type, _stem) in KINDS.items():
            add_menu.addAction(tr(title), lambda k=kind: self.start_new_field(k))
        self.b_form_add.setMenu(add_menu)
        self._field_pending = None  # ((kind, the tool before) while a field's box is to be drawn)
        self.canvas.field_drawn.connect(self._field_drawn)
        self.form_buttons = QHBoxLayout()
        self.form_buttons.addWidget(self.b_form_add)
        self.form_buttons.addWidget(self.b_form_reset)
        self.form_buttons.addWidget(self.b_form_export)
        self.form_buttons.addWidget(self.b_form_import)
        self.form_buttons.addWidget(self.b_form_many)
        self.form_buttons.addStretch(1)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(self.form_head)
        lay.addWidget(scroll, 1)
        lay.addLayout(self.form_buttons)
        self.form_dock = dock = QDockWidget(tr("Form fields"), self)
        dock.setObjectName("form")
        dock.setWidget(inner)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
        dock.hide()
        self.a_form = dock.toggleViewAction()
        self.a_form.setText(tr("Form fields"))
        self.a_form.setShortcut(QKeySequence("F6"))
        self.a_form.setToolTip(tr("The fields of the document's form, to fill them in"))
        self.canvas.field_at = self.field_at
        self.canvas.field_clicked.connect(self.field_clicked)

    # ----------------------------------------------------------------- the panel

    # ----------------------------------------------------------------- new fields

    def start_new_field(self, kind: str) -> bool:
        """Form fields > Add a field: KIND chosen, its box to drag on the page (Escape: cancel)."""
        if self.doc is None:
            return False
        self._field_pending = (kind, self.canvas.mode)
        self.canvas.set_mode("fieldarea")
        self.status(tr("Drag where the field goes (Escape: cancel)"))
        return True

    def ask_field(self, kind: str) -> tuple[str, list[str], str] | None:
        """(name, choices, tip) of a new field of KIND; None if cancelled."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLineEdit, QPlainTextEdit

        from ..pages import formfields

        dialog = QDialog(self)
        dialog.setWindowTitle(tr(formfields.KINDS[kind][0]))
        name = QLineEdit(formfields.new_name(self.doc, kind))
        tip = QLineEdit()
        tip.setPlaceholderText(tr("Shown under the pointer (optional)"))
        form = QFormLayout(dialog)
        form.addRow(tr("Name:"), name)
        choices = None
        if kind in ("list", "combo"):
            choices = QPlainTextEdit()
            choices.setPlaceholderText(tr("One choice on each line"))
            form.addRow(tr("Choices:"), choices)
        elif kind == "radio":
            choices = QLineEdit(tr("Yes"))
            choices.setToolTip(tr("The value of this button; the buttons of a group share the name"))
            form.addRow(tr("Value:"), choices)
        form.addRow(tr("Tip:"), tip)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        text = choices.toPlainText() if isinstance(choices, QPlainTextEdit) else \
            (choices.text() if choices is not None else "")
        return name.text().strip(), text.splitlines(), tip.text().strip()

    def _field_drawn(self, page: int, rect):
        if self._field_pending is None:
            return
        kind, tool = self._field_pending
        self._field_pending = None
        self.set_tool(tool if tool in self.tool_actions else "select")
        if page < 0:
            self.status(tr("No field added"))
            return
        self.add_form_field(page, rect, kind)

    def add_form_field(self, page: int, rect, kind: str) -> bool:
        """A new field of KIND in RECT of PAGE, as a step of the history (its name and choices asked)."""
        from ..pages import formfields

        asked = self.ask_field(kind)
        if asked is None:
            return False
        name, choices, tip = asked
        made = []

        def edit(doc):
            made.append(formfields.add_field(doc, page, rect, kind, name, choices, tip))

        try:
            done = self.edit_document(edit, message=tr("A new field"))
        except formfields.FieldError as e:
            self.status(str(e), error=True)
            return False
        if done and made:
            self.form_refresh()
            self.status(tr("The field {name} was added", name=made[0]))
        return bool(done)

    def form_refresh(self):
        """The fields of the document as it is now: the editors made again if the fields are others, else only
        their values (the one being filled keeps the focus)."""
        found = fields.read(self.doc) if self.doc is not None else []
        self._form_order = formats.calculation_order(self.doc) if found else []
        same = [(f.name, f.kind, f.options) for f in found] == \
            [(f.name, f.kind, f.options) for f in self.form_fields] and bool(self._form_editors)
        self.form_fields = found
        if same:
            for f in found:
                self._form_set_editor(f)
        else:
            self._form_fill()
        filled = [f for f in found if f.kind in fields.FILLED]
        self.form_head.setText(ntr("{count} field", "{count} fields", len(filled)) if filled
                               else tr("This document has no form."))
        for b in (self.b_form_reset, self.b_form_export, self.b_form_import):
            b.setEnabled(bool(filled))
        if hasattr(self, "a_flat_form"):
            self.a_flat_form.setEnabled(bool(filled))
        if filled and self.path is not None and self._form_shown_for != self.path:
            self._form_shown_for = self.path
            self.form_dock.show()

    def _form_fill(self):
        while self.form_layout.rowCount():
            self.form_layout.removeRow(0)
        self._form_editors = {}
        for f in self.form_fields:
            if f.kind not in fields.FILLED:
                continue
            editor = self._form_editor(f)
            editor.setEnabled(not f.read_only)
            # (the names come from the form: plain text, both in the tip and in the label)
            editor.setToolTip(QtGui.Qt.convertFromPlainText(f"{f.title} ({f.name})" if f.label else f.name))
            self._form_editors[f.name] = editor
            label = QLabel(f.title + (" *" if f.required else ""))
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            label.setBuddy(editor)
            self.form_layout.addRow(label, editor)
            self._form_set_editor(f)

    def _form_editor(self, f: Field) -> QWidget:
        name = f.name
        if f.kind == "text" and f.multiline:
            editor = PlainEdit(lambda: self.set_field(name, editor.toPlainText()))
        elif f.kind == "text":
            editor = QLineEdit()
            if f.max_len:
                editor.setMaxLength(f.max_len)
            if f.flags & fields.PASSWORD:
                editor.setEchoMode(QLineEdit.EchoMode.Password)
            editor.editingFinished.connect(lambda: self.set_field(name, editor.text()))
        elif f.kind == "check":
            editor = QCheckBox()
            on = f.states[0] if f.states else "Yes"
            editor.toggled.connect(lambda checked: self.set_field(name, on if checked else OFF))
        elif f.kind == "radio":
            editor = QComboBox()
            editor.addItem(tr("(none)"), OFF)
            for state in f.states:
                editor.addItem(state, state)
            editor.activated.connect(lambda _i: self.set_field(name, editor.currentData()))
        elif f.kind == "list":
            editor = QListWidget()
            editor.addItems(list(f.options))
            # (de dos a cinco filas, a la altura de su texto)
            row = editor.fontMetrics().lineSpacing() + 6
            editor.setFixedHeight(row * min(5, max(2, len(f.options))) + 4)
            editor.currentTextChanged.connect(lambda text: self.set_field(name, text))
        else:  # combo
            editor = QComboBox()
            editor.setEditable(bool(f.flags & fields.EDITABLE_COMBO))
            editor.addItems(list(f.options))
            editor.activated.connect(lambda _i: self.set_field(name, editor.currentText()))
        return editor

    def _form_set_editor(self, f: Field):
        """The editor of F showing its value (without saying so: nothing is written)."""
        editor = self._form_editors.get(f.name)
        if editor is None:
            return
        editor.blockSignals(True)
        try:
            if isinstance(editor, QCheckBox):
                editor.setChecked(f.value != OFF)
            elif isinstance(editor, PlainEdit):
                if editor.toPlainText() != f.value:
                    editor.setPlainText(f.value)
            elif isinstance(editor, QLineEdit):
                if editor.text() != f.value:
                    editor.setText(f.value)
            elif isinstance(editor, QListWidget):
                items = editor.findItems(f.value, Qt.MatchFlag.MatchExactly)
                editor.setCurrentItem(items[0] if items else None)
            elif isinstance(editor, QComboBox):
                index = editor.findData(f.value) if f.kind == "radio" else editor.findText(f.value)
                if index >= 0:
                    editor.setCurrentIndex(index)
                elif editor.isEditable():
                    editor.setEditText(f.value)
        finally:
            editor.blockSignals(False)

    def field(self, name: str) -> Field | None:
        return next((f for f in self.form_fields if f.name == name), None)

    # ----------------------------------------------------------------- writing

    def form_values(self, name: str, value: str) -> tuple[dict[str, str], dict[str, str]] | None:
        """What writing VALUE into the field NAME writes: ({field: value}, {field: text shown}); None if it
        can't be written (the value refused by the field's checks: the reason is said). See forms/formats.py:
        the value as the field keeps it, the fields calculated from it, and how each is shown."""
        f = self.field(name)
        try:
            value = formats.check(f, value) if f is not None and f.kind == "text" else value
        except formats.Refused as e:
            self.status(str(e), error=True)
            return None
        return self._formatted({name: value})

    def _formatted(self, values: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
        """VALUES with the calculations they bring, and the text each of them shows."""
        current = {f.name: f.value for f in self.form_fields} | values
        values = values | formats.calculate(self.form_fields, current, self._form_order)
        shown = {}
        for n, v in values.items():
            f = self.field(n)
            if f is not None and f.kind == "text":
                text = formats.shown(f, v)
                if text != v:
                    shown[n] = text
        return values, shown

    def set_field(self, name: str, value: str) -> bool:
        """VALUE written into the field NAME, as a step of the history (nothing, if it has it already)."""
        f = self.field(name)
        if f is None or f.read_only or f.value == value:
            return False
        chosen = self.form_values(name, value)
        if chosen is None:
            self._form_set_editor(f)  # (valor rechazado: el editor vuelve a mostrar el del campo)
            return False
        values, shown = chosen
        done = self.edit_document(lambda doc: fields.fill(doc, values, shown),
                                  message=tr("{field} filled in", field=f.title))
        if done:
            self.form_refresh()
        return done

    def fill_fields(self, values: dict[str, str], message: str) -> bool:
        """Several VALUES written at once, as one step of the history."""
        values = {n: v for n, v in values.items() if (f := self.field(n)) is not None and f.value != v}
        if not values:
            return False
        values, shown = self._formatted(values)
        done = self.edit_document(lambda doc: fields.fill(doc, values, shown), message=message)
        if done:
            self.form_refresh()
        return done

    def reset_form(self) -> bool:
        return self.fill_fields(fields.reset_values(self.form_fields), tr("The form was reset"))

    # ----------------------------------------------------------------- on the page

    def field_at(self, page: int, x: float, y: float) -> tuple[str, str] | None:
        """(name, state of the button) of the field at (X, Y) of PAGE, as the page is shown; None if none."""
        for f in self.form_fields:
            if f.kind not in fields.FILLED:
                continue
            for w in f.widgets:
                x0, y0, x1, y1 = w.rect
                if w.page == page and x0 <= x <= x1 and y0 <= y <= y1:
                    return f.name, w.state
        return None

    def field_clicked(self, name: str, state: str):
        """A click on the field NAME on the page (on its button STATE): a check box or a radio button is set;
        another field is shown in the panel, ready to be filled."""
        f = self.field(name)
        if f is None or f.read_only:
            return
        if f.kind == "check":
            self.set_field(name, OFF if f.value != OFF else (state or "Yes"))
            return
        if f.kind == "radio":
            self.set_field(name, state)
            return
        self.form_dock.show()
        editor = self._form_editors.get(name)
        if editor is not None:
            self.form_scroll.ensureWidgetVisible(editor)
            editor.setFocus(Qt.FocusReason.MouseFocusReason)
            if isinstance(editor, QLineEdit):
                editor.selectAll()

    # ----------------------------------------------------------------- the data of the form

    def ask_form_file(self, saving: bool) -> Path | None:
        """A file of form data to write (SAVING) or read; None if cancelled."""
        from PySide6.QtWidgets import QFileDialog

        kinds = tr("Form data (*.json *.csv *.xfdf *.fdf)")
        start = str(Path(self.last_dir()) / f"{self.path.stem}.json") if saving else self.last_dir()
        if saving:
            name, _ = QFileDialog.getSaveFileName(self, tr("Export the form"), start, kinds)
        else:
            name, _ = QFileDialog.getOpenFileName(self, tr("Import the form"), start, kinds)
        return Path(name) if name else None

    def export_form_dialog(self) -> bool:
        from ..forms import data

        if not self.form_fields:
            return False
        target = self.ask_form_file(True)
        if target is None:
            return False
        fmt = target.suffix.lower().lstrip(".")
        if fmt not in data.FORMATS:
            fmt, target = "json", target.with_suffix(".json")
        values = {f.name: f.value for f in self.form_fields if f.kind in fields.FILLED}
        buttons = {f.name for f in self.form_fields if f.kind in ("check", "radio")}
        try:
            target.write_text(data.dumps(values, fmt, self.path.name, buttons), encoding="utf-8")
        except OSError as e:
            self.status(str(e), error=True)
            return False
        self.status_made(target, tr("Saved {path}", path=target))
        return True

    def import_form_dialog(self, source: Path | None = None) -> bool:
        """The form filled with the values of a file (those of fields it hasn't are left out; those a field
        refuses are said), as one step of the history."""
        from ..forms import data

        source = source or self.ask_form_file(False)
        if source is None:
            return False
        try:
            values = data.load(source)
        except data.DataError as e:
            self.status(str(e), error=True)
            return False
        kept, refused = {}, []
        for name, value in values.items():
            f = self.field(name)
            if f is None or f.kind not in fields.FILLED or f.read_only:
                continue
            try:
                kept[name] = formats.check(f, value) if f.kind == "text" else value
            except formats.Refused:
                refused.append(f.title)
        done = self.fill_fields(kept, ntr("{count} field filled from {file}", "{count} fields filled from {file}",
                                          len(kept), file=source.name))
        if refused:
            self.status(tr("Not filled, as their values don't fit them: {fields}", fields=", ".join(refused)),
                        error=True)
        elif not done:
            self.status(tr("{file} has no values for this form", file=source.name))
        return done

    def fill_many_dialog(self, table: Path | None = None, folder: Path | None = None, name: str | None = None) -> bool:
        """Fill from a table: the form (as it is now) filled once for each row of TABLE, a PDF each in FOLDER,
        named after the column NAME (asked for, with the columns of the table)."""
        from ..forms import data

        if self.path is None:
            return False
        if table is None:
            chosen, _ = QFileDialog.getOpenFileName(self, tr("Fill from a table"), self.last_dir(),
                                                    tr("Tables of values (*.csv *.json)"))
            if not chosen:
                return False
            table = Path(chosen)
        try:
            rows = data.load_rows(table)
        except data.DataError as e:
            self.status(str(e), error=True)
            return False
        if name is None:
            columns = [tr("(numbered)")] + list(rows[0])
            picked, ok = QInputDialog.getItem(self, tr("Fill from a table"),
                                              tr("{count} rows. Name each PDF after:", count=len(rows)), columns, 0,
                                              False)
            if not ok:
                return False
            name = "" if picked == columns[0] else picked
        if folder is None:
            chosen = QFileDialog.getExistingDirectory(self, tr("The folder of the filled forms"), self.last_dir())
            if not chosen:
                return False
            folder = Path(chosen)
        try:
            made = data.fill_many(self.file, rows, folder, name, password=self.password)
        except (data.DataError, OSError) as e:
            self.status(str(e), error=True)
            return False
        self.status(tr("Wrote {count} filled forms", count=len(made)) + f" ({folder})")
        return True

    def save_form_copy(self, how: str) -> bool:
        """File > Save a copy > With the form fields locked (HOW "lock") or unlocked ("unlock"), or Without its
        digital signatures ("unsign"): a copy of the document as it is (its working copy), changed so."""
        from ..forms import data

        if self.path is None:
            return False
        title, suffix = {"lock": (tr("Save a copy with the form fields locked"), "locked"),
                         "unlock": (tr("Save a copy with the form fields unlocked"), "unlocked"),
                         "unsign": (tr("Save a copy without its digital signatures"), "unsigned")}[how]
        target = self.ask_new_pdf(title, f"{self.path.stem}-{suffix}.pdf")
        if target is None or self._same_file(target):
            return False
        try:
            if how == "unsign":
                count = data.unsign_file(self.file, target, self.password)
                said = ntr("Saved {path}, without its {count} signature", "Saved {path}, without its {count} "
                           "signatures", count, path=target)
            else:
                count = data.lock_file(self.file, target, how == "lock", password=self.password)
                said = (ntr("Saved {path}, {count} field locked", "Saved {path}, {count} fields locked", count,
                            path=target) if how == "lock" else
                        ntr("Saved {path}, {count} field unlocked", "Saved {path}, {count} fields unlocked", count,
                            path=target))
        except data.DataError as e:
            self.status(str(e), error=True)
            return False
        self.status(said)
        return True

    def save_print_copy(self, options=None) -> bool:
        """File > Save a copy > For printing (pages/printcopy.py): OPTIONS, else asked for."""
        from ..pages import printcopy
        from .printcopy_dialog import PrintCopyDialog

        if self.path is None:
            return False
        if options is None:
            dialog = PrintCopyDialog(self)
            if dialog.exec() != dialog.DialogCode.Accepted:
                return False
            options = dialog.options()
        target = self.ask_new_pdf(tr("Save a copy for printing"), f"{self.path.stem}-print.pdf")
        if target is None or self._same_file(target):
            return False
        try:
            printcopy.make(self.file, target, options, self.password)
        except printcopy.PrintCopyError as e:
            self.status(str(e), error=True)
            return False
        self.status_made(target, tr("Saved {path}", path=target))
        return True

    def save_flat_form_dialog(self) -> bool:
        """File > Save a copy > With the form flattened: the fields become part of the pages."""
        from ..forms import data

        if self.path is None:
            return False
        target = self.ask_new_pdf(tr("Save a copy with the form flattened"), f"{self.path.stem}-flattened.pdf")
        if target is None or self._same_file(target):
            return False
        try:
            # De la copia de trabajo, si la hay: con los campos rellenados aunque no se hayan guardado.
            data.flatten_file(self.file, target, self.password)
        except data.DataError as e:
            self.status(str(e), error=True)
            return False
        self.status_made(target, tr("Saved {path}, with the form flattened", path=target))
        return True
