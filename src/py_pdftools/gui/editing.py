"""El modo Editar PDF (mezclado en MainWindow): cambiar el contenido mismo del documento, no poner anotaciones
encima. Cambiar texto (un clic en un bloque lo abre, con su texto, su tamaño, su color y su fuente), añadir
texto (un recuadro arrastrado), añadir una imagen (un clic donde va), y, con Seleccionar objetos, mover,
cambiar de tamaño, girar, voltear, sustituir o borrar las imágenes y los dibujos; también los enlaces y las
propiedades del documento. Cada cambio es un paso del historial (Deshacer lo devuelve). El texto de un bloque se
cambia en el contenido mismo, con su fuente (core/textedit.py); lo demás que cambia la página está en
pages/contentedit.py."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QMenu, QPlainTextEdit, QPushButton,
)

from ..core.interface import N_, ntr, tr
from .modes import Mode

KIND = "editpdf"
# The tools of the mode: name, its title, its icon, what it does (no keys: T and Shift+T are Annotate's text tools)
TOOLS = (
    ("edittext", N_("Edit text"), "pdftools-edit-text",
     N_("Click a block of text to change it: its words, size, colour, font and alignment")),
    ("addtext", N_("Add text"), "pdftools-add-text", N_("Drag a box where new text goes, then write it")),
    ("addpicture", N_("Add a picture"), "pdftools-add-picture", N_("Click where a picture goes, then choose it")),
)
FAMILY_NAMES = {"": N_("Its own font"), "sans-serif": N_("Sans serif"), "serif": N_("Serif"),
                "monospace": N_("Monospaced")}
ALIGN_NAMES = {"left": N_("Left"), "center": N_("Centred"), "right": N_("Right"), "justify": N_("Justified")}


class TextDialog(QDialog):
    """The text of a block (or a new one) and how it looks: its words, size, colour, font, alignment, bold and
    italic."""

    def __init__(self, parent, text: str = "", size: float = 11.0, colour: int = 0, family: str = "",
                 align: str = "left", bold: bool = False, italic: bool = False, new: bool = False):
        super().__init__(parent)
        self.setWindowTitle(tr("Add text") if new else tr("Edit text"))
        self.text = QPlainTextEdit(text)
        self.text.setMinimumSize(460, 180)
        self.size = QDoubleSpinBox(minimum=2, maximum=200, decimals=1, suffix=" pt")
        self.size.setValue(size)
        self.colour = QColor(f"#{colour:06x}")
        self.b_colour = QPushButton()
        self.b_colour.clicked.connect(self._pick)
        self._show_colour()
        self.family = QComboBox()
        for key, name in FAMILY_NAMES.items():
            if key or not new:  # (un texto nuevo no tiene fuente propia)
                self.family.addItem(tr(name), key)
        self.family.setCurrentIndex(max(self.family.findData(family), 0))
        self.family.setToolTip(tr("Its own font is kept where it has every letter written; else a font like it"))
        self.align = QComboBox()
        for key, name in ALIGN_NAMES.items():
            self.align.addItem(tr(name), key)
        self.align.setCurrentIndex(max(self.align.findData(align), 0))
        self.bold = QCheckBox(tr("Bold"))
        self.bold.setChecked(bold)
        self.italic = QCheckBox(tr("Italic"))
        self.italic.setChecked(italic)
        look = QHBoxLayout()
        look.addWidget(self.bold)
        look.addWidget(self.italic)
        look.addStretch(1)
        form = QFormLayout(self)
        form.addRow(self.text)
        if not new:
            hint = QLabel(tr("An empty text takes the block away."))
            hint.setStyleSheet("color: palette(placeholder-text);")
            form.addRow(hint)
        form.addRow(tr("Size:"), self.size)
        form.addRow(tr("Colour:"), self.b_colour)
        form.addRow(tr("Font:"), self.family)
        form.addRow(tr("Alignment:"), self.align)
        form.addRow("", look)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.text.setFocus()

    def _pick(self):
        from . import colors

        chosen = colors.pick(self.colour, self, tr("Colour"))
        if chosen.isValid():
            self.colour = chosen
            self._show_colour()

    def _show_colour(self):
        self.b_colour.setText(self.colour.name())
        self.b_colour.setStyleSheet(f"background: {self.colour.name()}; color: "
                                    f"{'white' if self.colour.lightness() < 128 else 'black'};")

    def values(self) -> dict:
        return {"text": self.text.toPlainText(), "size": self.size.value(), "colour": self.colour.rgb() & 0xFFFFFF,
                "family": self.family.currentData(), "align": self.align.currentData(),
                "bold": self.bold.isChecked(), "italic": self.italic.isChecked()}


class EditPdfMixin:
    """(Mixed into MainWindow: see the module's text.)"""

    def _build_editpdf(self) -> Mode:
        """The mode Edit PDF: its tools (on the toolbar of the mode, with Link; Select objects is in the arrow of
        Mouse tools), and its menu."""
        from .window import icon

        group = self.tool_actions["select"].actionGroup()
        acts = []
        for name, title, icon_name, tip in TOOLS:
            act = QAction(icon(icon_name), tr(title), self, checkable=True)
            act.setToolTip(tr(tip))
            act.setStatusTip(tr(tip))
            act.triggered.connect(lambda _=False, n=name: self.set_tool(n))
            group.addAction(act)
            self.tool_actions[name] = act
            acts.append(act)
        self.canvas.text_clicked.connect(self.edit_text_at)
        self.canvas.text_box_drawn.connect(self.add_text_in)
        self.canvas.picture_spot.connect(self.add_picture_at)
        # (Seleccionar objetos está en la flecha de Herramientas del ratón, en todos los modos: no se repite aquí)
        others = [self.tool_actions[t] for t in ("link",) if t in self.tool_actions]
        m = QMenu(tr("Edit &PDF"), self)
        m.setToolTipsVisible(True)
        for act in acts + others:
            m.addAction(act)
        m.addSeparator()
        if hasattr(self, "a_doc_props"):
            m.addAction(self.a_doc_props)
        self.menuBar().insertMenu(self.m_layers.menuAction(), m)
        self.m_editpdf = m
        bar = self.toolbar_of(KIND, tr("Edit PDF"), acts + others)
        self.hints[KIND] = tr("Click a block of text to change it, drag a box to add text, click where a picture "
                              "goes; Select objects moves, resizes, turns, replaces or deletes the pictures. These "
                              "change the document itself, not annotations over it; Undo takes each back.")
        return Mode(KIND, lambda a: False, bars=[bar], menus=[m.menuAction()], actions=acts,
                    entered=lambda: self.set_tool("edittext"))

    # ----------------------------------------------------------------- text

    def ask_text(self, **look) -> dict | None:
        dialog = TextDialog(self, **look)
        return dialog.values() if dialog.exec() == QDialog.DialogCode.Accepted else None

    def _paragraph(self, pdf, page: int, block, room=None):
        """BLOCK of PAGE as the page's own operators show it (see core/textedit.py), and those operators."""
        import pikepdf

        from ..core import pageobjects as po
        from ..core import textedit

        ops = list(pikepdf.parse_content_stream(pdf.pages[page]))
        return textedit.paragraph(pdf.pages[page], ops, po.shown_matrix(self.doc[page]), block.rect,
                                  block.flowing, block.align, room), ops

    def _room(self, page: int, block) -> tuple[float, float]:
        """How far right and down the text of BLOCK may go: to the margin of the page's text, or the next column;
        a paragraph, its own width (see textedit.text_room)."""
        from ..core import textedit

        single = not block.flowing and "\n" not in block.text
        return textedit.text_room([b.rect for b in self.canvas.text_blocks(page)], block.rect, single)

    def _block_at(self, page: int, x: float, y: float):
        return next((b for b in self.canvas.text_blocks(page)
                     if b.rect[0] - 2 <= x <= b.rect[2] + 2 and b.rect[1] - 2 <= y <= b.rect[3] + 2), None)

    def edit_text_at(self, page: int, x: float, y: float) -> bool:
        """Edit text: the block of text at (X, Y) of PAGE, changed in the dialog, as a step of the history."""
        if self.doc is None or not self.canvas.editable:
            return False
        block = self._block_at(page, x, y)
        if block is None:
            self.status(tr("There is no text there: Add text writes new text"))
            return False
        return self.edit_text_dialog(page, block)

    def edit_text_dialog(self, page: int, block, text: str | None = None) -> bool:
        """BLOCK of PAGE changed in the dialog: its words (TEXT, if given), size, colour, font, alignment, bold and
        italic. They are written again in its own font, size and colour, in its own lines (core/textedit.py, as
        PDFCraft does), never past its room (the margin, the next column, the lowest text of the page); only text
        the page's operators don't show themselves (inside a form) is set anew by MuPDF."""
        import pikepdf

        from ..core import textedit

        room = self._room(page, block)
        try:
            with pikepdf.open(self.work or self.path, password=self.password) as pdf:
                para = self._paragraph(pdf, page, block, room)[0]
        except textedit.TextEditError as e:
            self.status(str(e), error=True)
            return False
        except (pikepdf.PdfError, OSError, ValueError):
            para = None
        if text is None:
            text = para.text if para is not None else block.text
        chosen = self.ask_text(text=text, size=block.size, colour=block.colour, family="",
                               align=para.align if para is not None else block.align, bold=block.bold,
                               italic=block.italic)
        if chosen is None:
            return False
        if para is None:
            return self._edit_text_by_layout(page, block, chosen)
        # Solo lo que se cambió en el diálogo pasa como cambio de aspecto: lo demás queda como estaba
        overrides = {}
        if abs(chosen["size"] - block.size) > 0.05:
            overrides["size"] = chosen["size"]
        if chosen["colour"] != block.colour:
            c = chosen["colour"]
            overrides["colour"] = ((c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255)
        if chosen["family"]:
            overrides["family"] = chosen["family"]
        if chosen["bold"] != block.bold:
            overrides["bold"] = chosen["bold"]
        if chosen["italic"] != block.italic:
            overrides["italic"] = chosen["italic"]
        if chosen["align"] != para.align:
            overrides["align"] = chosen["align"]
        return self._rewrite_block(page, block, chosen["text"], overrides, room)

    def _rewrite_block(self, page: int, block, text: str, overrides: dict, room) -> bool:
        """BLOCK of PAGE with TEXT, in its own font (core/textedit.py), as a step of the history; the status bar
        says how it went."""
        from ..core import textedit

        result = []

        def edit(pdf):
            from ..core import pageobjects as po

            again, ops = self._paragraph(pdf, page, block, room)
            if again is None:
                raise ValueError(tr("The text is no longer there"))
            done = textedit.rewrite(ops, pdf.pages[page], again, text, overrides)
            po.set_contents(pdf, page, done.data)
            result.append(done)

        if not self.transform(edit, page=page, message=tr("Text changed"), content=tr("Changing its text")) \
                or not result:
            return False
        done = result[0]
        if not text.strip():
            self.status(tr("The text was taken away"))
        elif done.substituted:
            self.status(tr("The text was changed; letters its own font lacks were set in a standard font like it"))
        elif done.more_lines:
            self.status(ntr("The text was changed; it is longer by {count} line and may run into what follows",
                            "The text was changed; it is longer by {count} lines and may run into what follows",
                            done.more_lines))
        else:
            self.status(tr("The text was changed"))
        return True

    def _edit_text_by_layout(self, page: int, block, chosen: dict) -> bool:
        """The old way, for text the page's own operators don't show (inside a form): taken out, and set anew by
        MuPDF's layout in its box."""
        from ..pages import contentedit

        kept = []

        def edit(doc):
            kept.append(contentedit.replace_block(
                doc, page, block, chosen["text"], chosen["size"], chosen["colour"], chosen["family"] or None,
                chosen["align"], chosen["bold"], chosen["italic"]))

        if not self.edit_document(edit, message=tr("Text changed"), content=tr("Changing its text")):
            return False
        if not chosen["text"].strip():
            self.status(tr("The text was taken away"))
        elif kept and not kept[0]:
            self.status(tr("The text was changed, in a font like its own (its own lacks some of the letters, or "
                           "isn't in the file)"))
        else:
            self.status(tr("The text was changed"))
        return True

    def add_text_in(self, page: int, rect) -> bool:
        """Add text: new text in RECT of PAGE, part of its content, as a step of the history."""
        from ..pages import contentedit

        if self.doc is None or not self.canvas.editable:
            return False
        chosen = self.ask_text(size=11.0, family="sans-serif", new=True)
        if chosen is None or not chosen["text"].strip():
            return False

        def edit(doc):
            contentedit.add_text(doc, page, rect, chosen["text"], chosen["size"], chosen["colour"],
                                 chosen["family"] or "sans-serif", chosen["align"], chosen["bold"], chosen["italic"])

        if not self.edit_document(edit, message=tr("Text added"), content=tr("Adding text")):
            return False
        self.status(tr("The text was added"))
        return True

    # ----------------------------------------------------------------- pictures

    def ask_picture(self) -> Path | None:
        name, _ = QFileDialog.getOpenFileName(self, tr("The picture to add"), self.last_dir(),
                                              tr("Pictures (*.png *.jpg *.jpeg *.gif *.bmp *.tif *.tiff *.webp)"))
        return Path(name) if name else None

    def add_picture_at(self, page: int, x: float, y: float) -> bool:
        """Add a picture: the one chosen, its top left corner at (X, Y) of PAGE, as a step of the history."""
        from ..pages import contentedit

        if self.doc is None or not self.canvas.editable:
            return False
        path = self.ask_picture()
        if path is None:
            return False
        try:
            data = path.read_bytes()
        except OSError as e:
            self.status(str(e), error=True)
            return False
        problem = []

        def edit(doc):
            try:
                contentedit.add_picture(doc, page, x, y, data)
            except contentedit.EditError as e:
                problem.append(str(e))
                raise

        try:
            done = self.edit_document(edit, message=tr("Picture added"), content=tr("Adding a picture"))
        except contentedit.EditError:
            done = False
        if problem:
            self.status(problem[0], error=True)
            return False
        if done:
            self.status(tr("The picture was added: Select objects moves and resizes it"))
        return done
