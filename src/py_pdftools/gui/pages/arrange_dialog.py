"""Arranging pages in the window: the list of pages that takes drags (to move pages, or with Ctrl
to copy them, and PDFs dropped on it to insert their pages), the dialog of each operation, and the
question of what the page labels do when pages move."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QMessageBox, QPushButton, QSpinBox, QVBoxLayout,
)

from ...pages import arrange
from ...core.interface import N_, ntr, tr
from ...pages.labels import LabelError
from ...pages.stamps import compact_pages


class PageList(QListWidget):
    """The pages of the document; dragging chosen pages moves them (with Ctrl, copies them), and
    dropping PDFs on it inserts their pages there."""

    moved = Signal(list, int, bool)  # (pages, before which page, copied)
    files_dropped = Signal(list, int)  # (paths, before which page)
    # (the list of another document whose chosen pages were dropped here, before which page: they are copied)
    pages_dragged_in = Signal(object, int)

    def __init__(self):
        super().__init__()
        # Qt's own move is replaced in dropEvent: the list only reports what was dropped and where, and the window
        # changes the document and fills the list again.
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        # (la marca de Qt rodea una miniatura; la propia, una raya entre dos, dice mejor dónde caen)
        self.setDropIndicatorShown(False)
        self.marker: int | None = None  # (before which page what is dragged would go, while a drag is over it)
        self.owner = None  # (la ventana del documento, para que otra lista le pida sus páginas)

    def event(self, event):
        # Qt's lists take Ctrl+C (and Ctrl+V) for themselves, copying the text of an item: here they are left to
        # the window's Copy and Paste, which copy and paste the pages chosen
        if event.type() == QEvent.Type.ShortcutOverride and (
                event.matches(QKeySequence.StandardKey.Copy) or event.matches(QKeySequence.StandardKey.Paste)):
            event.ignore()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        # (Copiar puede estar apagado, sin anotaciones elegidas: la lista copia y pega sus páginas ella misma)
        owner = self.owner
        if owner is not None and event.matches(QKeySequence.StandardKey.Copy):
            owner.copy_pages()
            return
        if owner is not None and event.matches(QKeySequence.StandardKey.Paste) and owner.pages_on_clipboard():
            owner.paste_pages()
            return
        super().keyPressEvent(event)

    def before_of(self, pos) -> int:
        """The page (1-based) before which something dropped at POS goes (count + 1: at the end)."""
        # Entre miniaturas no hay ningún elemento bajo el cursor; en modo icono se busca el más cercano para
        # que soltar en el hueco no mande las páginas al final.
        item = self.itemAt(pos)
        if item is None and self.viewMode() == QListView.ViewMode.IconMode:
            item = self._nearest(pos)
        if item is None:
            return self.count() + 1
        row = self.row(item)
        rect = self.visualItemRect(item)
        # Pages side by side: the halves are left and right; one below the other: top and bottom.
        if self._side_by_side():
            after = pos.x() > rect.center().x()
        else:
            after = pos.y() > rect.center().y()
        return row + 2 if after else row + 1

    def _side_by_side(self) -> bool:
        """Whether the pages follow each other across (a grid of several columns), not down."""
        return self.viewMode() == QListView.ViewMode.IconMode and self.flow() == QListView.Flow.LeftToRight

    def _nearest(self, pos):
        """In icon mode: the thumbnail beside POS, when POS is in the room between thumbnails (or
        to the right of the last of a row)."""
        grid = self.gridSize()
        if not self.count() or grid.isEmpty():
            return None
        # Se mide el hueco entre celdas con la primera miniatura, suponiendo que todas tienen el mismo tamaño.
        cell = self.visualItemRect(self.item(0))
        gap_x = max(grid.width() - cell.width(), 1)
        gap_y = max(grid.height() - cell.height(), 1)
        # Se prueba a izquierda y derecha, arriba y en diagonal; los dos últimos desplazamientos (una celda entera)
        # cubren el espacio a la derecha de la última miniatura de una fila.
        for dx, dy in ((-gap_x, 0), (gap_x, 0), (0, -gap_y), (-gap_x, -gap_y), (gap_x, -gap_y),
                       (-grid.width(), 0), (-grid.width(), -gap_y)):
            item = self.itemAt(pos + QPoint(dx, dy))
            if item is not None:
                return item
        return None

    def _ours(self, event) -> bool:
        """Whether what is dragged is files, or pages of this list (whose drags never carry files)."""
        # Drags from other applications (text, images) are refused, so that the cursor shows they cannot be dropped.
        mime = event.mimeData()
        # (pages of another document's list come too: they are copied here, see dropEvent)
        return mime.hasUrls() or (isinstance(event.source(), PageList)
                                  and any(mime.hasFormat(f) for f in self.mimeTypes()))

    def dragEnterEvent(self, event):
        if self._ours(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._ours(event):
            event.acceptProposedAction()
            super().dragMoveEvent(event)
            self._mark(self.before_of(event.position().toPoint()))
        else:
            event.ignore()
            self._mark(None)

    def dragLeaveEvent(self, event):
        super().dragLeaveEvent(event)
        self._mark(None)

    def _mark(self, before: int | None):
        if before != self.marker:
            self.marker = before
            self.viewport().update()

    def marker_line(self) -> tuple[QPoint, QPoint] | None:
        """The ends of the line drawn where what is dragged would go (None if nothing is dragged over)."""
        if self.marker is None or not self.count():
            return None
        last = self.marker > self.count()
        rect = self.visualItemRect(self.item(self.count() - 1 if last else self.marker - 1))
        if self._side_by_side():
            x = rect.right() + 1 if last else rect.left()
            return QPoint(x, rect.top() + 4), QPoint(x, rect.bottom() - 4)
        y = rect.bottom() + 1 if last else rect.top()
        return QPoint(rect.left() + 6, y), QPoint(rect.right() - 6, y)

    def paintEvent(self, event):
        super().paintEvent(event)
        line = self.marker_line()
        if line is None:
            return
        # Una raya gruesa del color de la selección, entre las dos páginas donde caerá lo arrastrado
        painter = QPainter(self.viewport())
        painter.setPen(QPen(self.palette().color(QPalette.ColorRole.Highlight), 3, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        painter.drawLine(*line)
        painter.end()

    def dropEvent(self, event):
        self._mark(None)
        before = self.before_of(event.position().toPoint())
        source = event.source()
        if isinstance(source, PageList) and source is not self:
            # Páginas de otro documento (otra pestaña, el otro lado): se copian aquí, nunca se quitan de allá
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            if source.owner is not self.owner:
                QTimer.singleShot(0, self, lambda: self.pages_dragged_in.emit(source, before))
            return
        # Solo se aceptan archivos .pdf; los demás se descartan sin aviso.
        if event.mimeData().hasUrls():
            paths = [Path(u.toLocalFile()) for u in event.mimeData().urls()
                     if u.toLocalFile().lower().endswith(".pdf")]
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            if paths:
                # Emitted after the drop ends, so that the window can open dialogs without the drag
                # still running.
                QTimer.singleShot(0, self, lambda: self.files_dropped.emit(paths, before))
            return
        pages = sorted(self.row(i) + 1 for i in self.selectedItems())
        copied = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        event.setDropAction(Qt.DropAction.IgnoreAction)  # (the window does it, and fills the list again)
        event.accept()
        if pages:  # (once the drag is over: the window may ask what the labels do)
            QTimer.singleShot(0, self, lambda: self.moved.emit(pages, before, copied))


def ask_labels(parent) -> tuple[str, bool] | None:
    """(what the labels do, whether to do so from now on) as the user chooses (None if cancelled)."""
    # Un QMessageBox con dos botones propios en lugar de Sí/No: cada uno lleva el texto de su opción.
    box = QMessageBox(QMessageBox.Icon.Question, tr("The page labels"),
                      tr("The pages change places. What should their labels do?"), parent=parent)
    follow = box.addButton(tr(arrange.LABEL_CHOICES[arrange.FOLLOW]), QMessageBox.ButtonRole.AcceptRole)
    position = box.addButton(tr(arrange.LABEL_CHOICES[arrange.POSITION]), QMessageBox.ButtonRole.AcceptRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(follow)
    remember = QCheckBox(tr("Do so from now on (Pages ▸ The labels, to change it)"))
    box.setCheckBox(remember)
    box.exec()
    # Closing the box with Escape or the title bar leaves clickedButton on Cancel (or None): both mean cancelled.
    chosen = box.clickedButton()
    if chosen is follow:
        return arrange.FOLLOW, remember.isChecked()
    if chosen is position:
        return arrange.POSITION, remember.isChecked()
    return None


# what the dialog can do: code -> its title
MODES = {
    "rotate": N_("Rotate pages"),
    "delete": N_("Delete pages"),
    "move": N_("Move pages"),
    "duplicate": N_("Duplicate pages"),
    "reverse": N_("Reverse the order of pages"),
    "order": N_("New order of the pages"),
    "blank": N_("Insert blank pages"),
    "insert": N_("Insert pages from a PDF"),
    "replace": N_("Replace pages by those of a PDF"),
    "extract": N_("Extract pages to a new PDF"),
    "split": N_("Split into several PDFs"),
}


class ArrangeDialog(QDialog):
    """One operation on the pages (MODE: see MODES) of a document of COUNT pages, starting from the
    pages chosen (PAGES) and the page shown (PAGE)."""

    def __init__(self, parent, mode: str, count: int, pages: list[int] | None = None, page: int = 1,
                 folder: Path | None = None):
        super().__init__(parent)
        self.mode, self.count, self.folder = mode, count, folder or Path.home()
        self.setWindowTitle(tr(MODES[mode]))
        form = QFormLayout()
        # Las páginas elegidas se escriben de forma compacta (1-3,7) como valor inicial del campo.
        compact = compact_pages(pages) if pages else ""

        self.pages = QLineEdit(compact)
        self.pages.setPlaceholderText(tr("e.g. 9-20,31; all; even; 1-50,odd"))
        self.pages.setToolTip(tr("The pages of the file, from 1; LAST counts from the end"))
        if mode in ("rotate", "delete", "move", "duplicate", "reverse", "replace", "extract"):
            form.addRow(tr("Pages:"), self.pages)
        # Reverse on all pages is the common case, so the field starts with "all" when no pages were chosen.
        if mode == "reverse" and not compact:
            self.pages.setText("all")
        self.angle = QComboBox()
        for angle, text in ((90, N_("90° clockwise")), (270, N_("90° counterclockwise")), (180, N_("180°"))):
            self.angle.addItem(tr(text), angle)
        if mode == "rotate":
            form.addRow(tr("Turn:"), self.angle)
        # For a new order, the field starts with the current order, which the user then edits.
        self.order = QLineEdit(f"1-{count}")
        self.order.setToolTip(tr("Pages may be repeated or left out; 10-1 goes backwards"))
        if mode == "order":
            form.addRow(tr("The pages in this order:"), self.order)
        self.source = QLineEdit()
        self.source.setPlaceholderText(tr("a PDF file"))
        browse = QPushButton(tr("Choose…"))
        browse.clicked.connect(self.choose_source)
        source_row = QHBoxLayout()
        source_row.addWidget(self.source, 1)
        source_row.addWidget(browse)
        self.source_pages = QLineEdit()
        self.source_pages.setPlaceholderText(tr("all"))
        # "replace" toma tantas páginas del PDF de origen como las que reemplaza, a partir de esta.
        self.source_first = QSpinBox()
        self.source_first.setRange(1, 999999)
        self.source_password = QLineEdit()
        self.source_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.source_password.setPlaceholderText(tr("if it has one"))
        if mode in ("insert", "replace"):
            form.addRow(tr("From the PDF:"), source_row)
            if mode == "insert":
                form.addRow(tr("Its pages:"), self.source_pages)
            else:
                form.addRow(tr("From its page:"), self.source_first)
            form.addRow(tr("Its password:"), self.source_password)
        self.where = QSpinBox()
        self.where.setRange(1, count + 1)
        # La posición inicial es la página mostrada, limitada al intervalo válido (count + 1 es el final).
        self.where.setValue(min(max(page, 1), count + 1))
        self.where.setToolTip(tr("{count} + 1: at the end", count=count))
        self.blanks = QSpinBox()
        self.blanks.setRange(1, 10000)
        self.blanks.setToolTip(tr("As big as the page before them (at the start, as the first page)"))
        if mode == "blank":
            form.addRow(tr("Blank pages:"), self.blanks)
        if mode in ("move", "duplicate", "insert", "blank"):
            form.addRow(tr("Before page:") if mode != "duplicate" else tr("Before page (0: right after them):"),
                        self.where)
            # En Duplicar, 0 significa "justo después de las páginas duplicadas"; por eso el mínimo baja a 0.
            if mode == "duplicate":
                self.where.setRange(0, count + 1)
                self.where.setValue(0)
        # "0" is shown as "no", so that the split can be given by the starting pages instead.
        self.every = QSpinBox()
        self.every.setRange(0, max(count, 1))
        self.every.setSpecialValueText(tr("no"))
        self.at = QLineEdit()
        self.at.setPlaceholderText(tr("e.g. 9,91 (each part starts there)"))
        self.target_folder = QLineEdit(str(self.folder))
        self.every.setToolTip(tr("1: a file for each page, named after its label"))
        self.at_level = QSpinBox()
        self.at_level.setRange(0, 9)
        self.at_level.setSpecialValueText(tr("no"))
        self.at_level.setToolTip(tr("Each part starts at a bookmark of this level (1: the chapters), and is named "
                                    "after it"))
        self.most = QDoubleSpinBox()
        self.most.setRange(0, 10000)
        self.most.setDecimals(1)
        self.most.setSuffix(" MB")
        self.most.setSpecialValueText(tr("no"))
        self.most.setToolTip(tr("No part bigger than this (to send by mail, to upload): each is measured as it is "
                                "written"))
        self.pattern = QLineEdit()
        self.pattern.setPlaceholderText(tr("e.g. {name}-ch{n}-p{label} (empty: as usual)"))
        self.pattern.setToolTip(tr("The names of the parts: {name} the document's, {n} the part's number, {first} "
                                   "and {last} its pages, {label} its first page's label, {bookmark} its "
                                   "bookmark, {date} today"))
        if mode == "split":
            self._split_rows(form)
        self.labels = QComboBox()
        for code, text in arrange.LABEL_CHOICES.items():
            self.labels.addItem(tr(text), code)
        # Labels are offered only for the operations that move, add or remove pages; rotation and replacement keep them.
        if mode in ("delete", "move", "duplicate", "reverse", "order", "insert", "blank"):
            form.addRow(tr("Labels:"), self.labels)
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        self.problem.setStyleSheet("color: #c0392b;")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.try_accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.problem)
        lay.addWidget(buttons)
        self.result_value = None
        if mode == "split":
            # Con páginas elegidas (después de la primera): partir antes de ellas, ya marcado
            cuts = sorted(p for p in (pages or []) if p > 1)
            if cuts:
                self.at.setText(", ".join(str(p) for p in cuts))
                next(b for b in self.how.buttons() if b.property("how") == "at").setChecked(True)
            self._split_changed()  # (the fields of the way chosen, and the names they would give)

    # ----------------------------------------------------------------- the split (as PDFsam's split panel)

    def _split_rows(self, form: QFormLayout):
        """One radio button for each way of splitting, each with its field (the others off); the folder with
        Choose…; the names with an Insert menu of their fields; and a line with the names the parts will get."""
        from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QMenu, QPushButton, QRadioButton, QToolButton

        self.how = QButtonGroup(self)
        self.every.setMinimum(1)
        self.at_level.setMinimum(1)
        self.at_level.setValue(1)
        self.most.setMinimum(0.1)
        self.most.setValue(10)
        # (aquí cada manera tiene su botón: sin “no”, que Qt muestra en el mínimo, y el mínimo es ya 1)
        for field in (self.every, self.at_level, self.most):
            field.setSpecialValueText("")
        self.split_fields = {"every": self.every, "at": self.at, "bookmarks": self.at_level, "size": self.most}
        for key, text in (("every", tr("Every so many pages:")), ("at", tr("Starting at pages:")),
                          ("bookmarks", tr("At the bookmarks of level:")), ("size", tr("At most, each:"))):
            radio = QRadioButton(text)
            radio.setProperty("how", key)
            self.how.addButton(radio)
            form.addRow(radio, self.split_fields[key])
        self.how.buttonToggled.connect(lambda *_: self._split_changed())
        self.how.buttons()[0].setChecked(True)
        # Cuántos marcadores hay del nivel elegido (sin ninguno, la opción apagada), como en PDFCraft
        doc = getattr(self.parent(), "doc", None)
        try:
            self._levels = [entry[0] for entry in doc.get_toc()] if doc is not None else []
        except (RuntimeError, ValueError):
            self._levels = []
        self.at_level.valueChanged.connect(self._count_bookmarks)
        self._count_bookmarks()
        if not self._levels:
            radio = next(b for b in self.how.buttons() if b.property("how") == "bookmarks")
            radio.setEnabled(False)
            radio.setToolTip(tr("The document has no bookmarks"))
        # La carpeta, con Elegir…
        choose = QPushButton(tr("Choose…"))
        choose.clicked.connect(self._choose_folder)
        row = QHBoxLayout()
        row.addWidget(self.target_folder, 1)
        row.addWidget(choose)
        form.addRow(tr("In the folder:"), row)
        # Los nombres, con un menú que inserta sus campos donde está el cursor
        insert = QToolButton()
        insert.setText(tr("Insert"))
        insert.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        fields = QMenu(insert)
        for field, what in (("{name}", tr("the document's name")), ("{n}", tr("the part's number")),
                            ("{first}", tr("its first page")), ("{last}", tr("its last page")),
                            ("{label}", tr("its first page's label")), ("{bookmark}", tr("its bookmark")),
                            ("{date}", tr("today's date"))):
            fields.addAction(f"{field}  {what}", lambda f=field: self.pattern.insert(f))
        insert.setMenu(fields)
        row = QHBoxLayout()
        row.addWidget(self.pattern, 1)
        row.addWidget(insert)
        form.addRow(tr("Names:"), row)
        self.names_shown = QLabel()
        self.names_shown.setWordWrap(True)
        self.names_shown.setStyleSheet("color: palette(placeholder-text);")
        form.addRow("", self.names_shown)
        for w in (self.every, self.at_level, self.most):
            w.valueChanged.connect(lambda *_: self._split_changed())
        for w in (self.at, self.pattern):
            w.textChanged.connect(lambda *_: self._split_changed())

    def _count_bookmarks(self, *_):
        level = self.at_level.value()
        n = sum(1 for lvl in self._levels if lvl == level)
        self.at_level.setSuffix(" " + ntr("({count} bookmark)", "({count} bookmarks)", n) if level else "")

    def _choose_folder(self):
        name = QFileDialog.getExistingDirectory(self, tr("In the folder"), self.target_folder.text() or str(self.folder))
        if name:
            self.target_folder.setText(name)

    def _split_changed(self):
        """Only the field of the way chosen on; the names the parts would get, said (not by size: those are
        measured as they are written)."""
        if not hasattr(self, "result_value"):  # (the dialog not built yet: at its end)
            return
        chosen = self.how.checkedButton().property("how") if self.how.checkedButton() else ""
        for key, field in self.split_fields.items():
            field.setEnabled(key == chosen)
        window = self.parent()
        source = getattr(window, "file", None)
        if chosen == "size" or source is None:
            self.names_shown.setText(tr("The parts are measured as they are written: their names, then."))
            return
        try:
            spec, _folder = self.value()
            from ...pages import split

            parts = split.plan(spec, source, getattr(window, "password", ""))
            stem = window.path.stem if getattr(window, "path", None) else "document"
            labels = window.page_labels() if hasattr(window, "page_labels") else None
            names = split.file_names(stem, parts, spec.get("pattern", ""), labels)
        except (LabelError, OSError, RuntimeError, ValueError) as e:
            self.names_shown.setText(str(e))
            return
        shown = ", ".join(names[:2]) + (f" … {names[-1]}" if len(names) > 2 else "")
        self.names_shown.setText(ntr("{count} file: {names}", "{count} files: {names}", len(names), names=shown))

    def choose_source(self):
        name, _ = QFileDialog.getOpenFileName(self, tr("A PDF"), str(self.folder), tr("PDF files (*.pdf)"))
        if name:
            self.source.setText(name)

    def value(self):
        """What the dialog asks for: an arrange.Operation; for extract, the pages; for split, (how: see
        split.plan, folder). Raises LabelError if something is wrong."""
        # Todas las operaciones reciben la misma elección de etiquetas (kw), aunque solo la usen las que mueven páginas.
        n, kw = self.count, {"labels": self.labels.currentData()}

        def pages():
            # An empty field means all the pages.
            return tuple(arrange.parse_page_list(self.pages.text() or "all", n))

        mode = self.mode
        if mode == "rotate":
            return arrange.Rotate(pages(), self.angle.currentData(), **kw)
        if mode == "delete":
            return arrange.Delete(pages(), **kw)
        if mode == "move":
            return arrange.Move(pages(), self.where.value(), **kw)
        if mode == "duplicate":
            return arrange.Duplicate(pages(), self.where.value(), **kw)
        if mode == "reverse":
            # For Reverse, an empty tuple means the whole document.
            return arrange.Reverse(() if self.pages.text().strip().lower() in ("", "all") else pages(), **kw)
        if mode == "order":
            return arrange.Order(tuple(arrange.parse_order(self.order.text(), n)), **kw)
        if mode == "blank":
            return arrange.InsertBlank(self.where.value(), self.blanks.value(), **kw)
        if mode in ("insert", "replace"):
            source = self.source.text().strip()
            if not source:
                raise LabelError(tr("choose the PDF the pages come from"))
            password = self.source_password.text()
            # Se abre el PDF de origen ya aquí, para validar las páginas pedidas contra su número real de páginas
            # y para que una contraseña errónea se muestre en el diálogo.
            count = arrange.source_count(source, password)
            if mode == "insert":
                chosen = tuple(arrange.parse_page_list(self.source_pages.text(), count)) \
                    if self.source_pages.text().strip() else ()
                return arrange.Insert(source, chosen, self.where.value(), password, **kw)
            return arrange.Replace(pages(), source, self.source_first.value(), password, **kw)
        if mode == "extract":
            return list(pages())
        if mode == "split":
            # Si se dan las dos cosas, "cada N páginas" tiene prioridad sobre las páginas de inicio
            # (ver arrange.split_parts).
            at = arrange.parse_page_list(self.at.text(), n) if self.at.text().strip() else None
            folder = Path(self.target_folder.text().strip() or ".")
            named = {"pattern": self.pattern.text().strip()} if self.pattern.text().strip() else {}
            # (la manera elegida con su botón: cada N páginas, las páginas de inicio, los marcadores, el tamaño)
            chosen = self.how.checkedButton().property("how") if self.how.checkedButton() else ""
            if chosen == "every":
                return {"every": self.every.value()} | named, folder
            if chosen == "at":
                if not at:
                    raise LabelError(tr("say at which pages each part starts (e.g. 9, 91)"))
                return {"at": at} | named, folder
            if chosen == "bookmarks":
                return {"bookmarks": self.at_level.value()} | named, folder
            if chosen == "size":
                return {"size": int(self.most.value() * 1_000_000)} | named, folder
            raise LabelError(tr("say how to split: every so many pages, at which pages, at the bookmarks, or "
                                "by size"))
        raise LabelError(mode)

    def try_accept(self):
        # Los errores se muestran en rojo dentro del diálogo, que sigue abierto para corregirlos.
        try:
            value = self.value()
            if isinstance(value, arrange.Operation) and value.moves_pages():
                value.items(self.count)  # (checked before the dialog closes)
        except LabelError as e:
            self.problem.setText(str(e))
            return
        self.result_value = value
        self.accept()


def ask_arrange(parent, mode: str, count: int, pages: list[int] | None = None, page: int = 1,
                folder: Path | None = None):
    """What the dialog of MODE gives (see ArrangeDialog.value), or None if cancelled."""
    dlg = ArrangeDialog(parent, mode, count, pages, page, folder)
    # The value is computed and kept by try_accept, so the caller does not have to parse the fields again.
    return dlg.result_value if dlg.exec() == QDialog.DialogCode.Accepted else None
