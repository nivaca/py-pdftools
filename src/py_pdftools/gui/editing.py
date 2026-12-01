"""El modo Editar PDF (mezclado en MainWindow): cambiar el contenido mismo del documento, no poner anotaciones
encima. Cambiar texto (un clic en un bloque lo abre, con su texto, su tamaño, su color y su fuente), añadir
texto (un recuadro arrastrado), añadir una imagen (un clic donde va), y, con Seleccionar objetos, mover,
cambiar de tamaño, girar, voltear, sustituir o borrar las imágenes y los dibujos; también los enlaces y las
propiedades del documento. Cada cambio es un paso del historial (Deshacer lo devuelve). El texto de un bloque se
cambia en el contenido mismo, con su fuente (core/textedit.py); lo demás que cambia la página está en
pages/contentedit.py."""

from __future__ import annotations

import math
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
     N_("Click a block of text to change its words in place; its menu changes the size, colour and font")),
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
        """The mode Edit PDF: its tools (on the toolbar of the mode, with Select objects and Link), and its menu."""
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
        others = [self.tool_actions[t] for t in ("objects", "link") if t in self.tool_actions]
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

    _inline = None  # (the block being edited in place: its page, block, room, field, cover and frame)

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
        """Edit text: the block of text at (X, Y) of PAGE opened in place, as PDFCraft does: the page drawn without
        it underneath, and a field of its size, colour and family of letters over it, wrapped to the room it may
        take. Text it can't edit so (turned, inside a form) opens in the dialog."""
        import pikepdf

        from ..core import textedit

        if self._inline is not None and not self.finish_inline():
            return False  # (the text open doesn't fit yet: it stays open)
        if self.doc is None or not self.canvas.editable:
            return False
        block = self._block_at(page, x, y)
        if block is None:
            self.status(tr("There is no text there: Add text writes new text"))
            return False
        room = self._room(page, block)
        try:
            with pikepdf.open(self.work or self.path, password=self.password) as pdf:
                para = self._paragraph(pdf, page, block, room)[0]
        except textedit.TextEditError as e:
            self.status(str(e), error=True)
            return False
        except (pikepdf.PdfError, OSError, ValueError):
            para = None
        item = self.canvas.pages.get(page)
        # (en su sitio solo el texto derecho en la página, que la página misma dibuja)
        upright = False
        if para is not None:
            a, b, c, d = para.shown[:4]
            vx, vy = para.u[0] * a + para.u[1] * c, para.u[0] * b + para.u[1] * d
            upright = vx > 0 and abs(vy) < 1e-3 * math.hypot(vx, vy)
        if para is None or item is None or not upright:
            return self.edit_text_dialog(page, block)
        return self._open_inline(page, block, room, para, item)

    def _open_inline(self, page: int, block, room, para, item) -> bool:
        from . import inlinetext

        x0, y0, x1, y1 = block.rect
        right, bottom = room
        image, zoom = self._without_block(page, block, room)
        covering = inlinetext.cover(item, (x0 - 1, y0 - 1), image, zoom) if image is not None else None
        guide = inlinetext.margin_guide(item, x0 - 1, y0 - 1, right + 1, max(bottom, y1) + 1)
        editor = inlinetext.InlineEditor(self, item)
        font = inlinetext.screen_font(block.family, block.bold, block.italic, block.size)
        inlinetext.set_up(editor, para.text, font, block.colour, right - x0, para.lead, para.align)
        # La primera línea base del campo, sobre la del bloque
        from ..core.pageobjects import apply

        first = para.lines[0]
        n = (-para.u[1], para.u[0])
        point = (first.along * para.u[0] + first.across * n[0], first.along * para.u[1] + first.across * n[1])
        baseline = apply(para.shown, *point)[1]
        line = editor.document().firstBlock().layout().lineAt(0)
        ascent = line.y() + line.ascent() if line.isValid() else block.size * 0.8
        editor.setPos(x0, baseline - ascent)
        self._inline = {"page": page, "block": block, "room": room, "text": para.text, "editor": editor,
                        "items": [i for i in (covering, guide, editor) if i is not None]}
        self.canvas.ensureVisible(editor, 40, 40)
        self.canvas.setFocus()
        editor.setFocus()
        self.status(tr("Write in place; Ctrl+Enter, Escape or a click elsewhere keeps it. The dotted frame is the "
                       "room it may take"))
        return True

    def _without_block(self, page: int, block, room):
        """The block's place drawn without its text (the page as it will be under the new one), and the zoom it is
        drawn at; (None, 1) if it can't be drawn."""
        import io

        import pikepdf
        import pymupdf
        from PySide6.QtGui import QImage

        from ..core import pageobjects as po
        from ..core import textedit

        try:
            with pikepdf.open(self.work or self.path, password=self.password) as pdf:
                para, ops = self._paragraph(pdf, page, block, room)
                po.set_contents(pdf, page, textedit.rewrite(ops, pdf.pages[page], para, "").data)
                scratch = pikepdf.new()
                scratch.pages.append(pdf.pages[page])
                data = io.BytesIO()
                scratch.save(data)
            zoom = self.canvas.zoom() * self.canvas.factor(page) * self.canvas.devicePixelRatioF()
            x0, y0, x1, y1 = block.rect
            with pymupdf.open("pdf", data.getvalue()) as doc:
                pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False, annots=False,
                                        clip=pymupdf.Rect(x0 - 1, y0 - 1, x1 + 1, y1 + 1))
            image = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
            return image, zoom
        except (textedit.TextEditError, pikepdf.PdfError, OSError, ValueError, RuntimeError):
            return None, 1.0

    def _drop_inline(self) -> dict | None:
        state, self._inline = self._inline, None
        if state is None:
            return None
        for it in state["items"]:
            try:
                if it.scene() is not None:
                    it.scene().removeItem(it)
            except RuntimeError:  # (the page was laid out again: its items are gone already)
                pass
        return state

    def finish_inline(self, only=None) -> bool:
        """The text written in place, into the page. Whether it is done (else, as it doesn't fit, the field stays
        open). ONLY: only if that is the field open now."""
        state = self._inline
        if state is None or (only is not None and state["editor"] is not only):
            return True
        try:
            text = state["editor"].toPlainText()
        except RuntimeError:
            self._drop_inline()
            return True
        if text == state["text"]:
            self._drop_inline()
            self.status(tr("The text was left as it was"))
            return True
        self._inline = None  # (while it is written: a loss of focus meanwhile changes nothing)
        done = self._rewrite_block(state["page"], state["block"], text, {}, state["room"])
        if not done:
            # No cabe (o no se pudo): el campo sigue abierto con lo escrito
            self._inline = state
            try:
                state["editor"].setFocus()
            except RuntimeError:
                self._drop_inline()
            return False
        self._inline = state
        self._drop_inline()
        return True

    def cancel_inline(self) -> None:
        if self._drop_inline() is not None:
            self.status(tr("The text was left as it was"))

    def inline_look(self) -> None:
        """The dialog of size, colour and font, with what was written in place."""
        state = self._drop_inline()
        if state is not None:
            try:
                text = state["editor"].toPlainText()
            except RuntimeError:
                text = state["text"]
            self.edit_text_dialog(state["page"], state["block"], text)

    def edit_text_dialog(self, page: int, block, text: str | None = None) -> bool:
        """BLOCK of PAGE changed in the dialog: its words (TEXT, if given, as written so far), size, colour, font,
        alignment, bold and italic."""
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

        if not self.transform(edit, page=page, message=tr("Text changed")) or not result:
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

        if not self.edit_document(edit, message=tr("Text changed")):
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

        if not self.edit_document(edit, message=tr("Text added")):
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
            done = self.edit_document(edit, message=tr("Picture added"))
        except contentedit.EditError:
            done = False
        if problem:
            self.status(problem[0], error=True)
            return False
        if done:
            self.status(tr("The picture was added: Select objects moves and resizes it"))
        return done
