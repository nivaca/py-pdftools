"""La herramienta Seleccionar objetos en la ventana: los objetos de cada página (core/pageobjects.py), lo que se
hace con ellos (cada cambio, un paso del historial) y su menú contextual. El lienzo la usa por medio de
objecttool.py, que le pide los objetos y le pasa lo que el usuario hizo con el ratón y el teclado."""

from __future__ import annotations

from pathlib import Path

import pikepdf
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QInputDialog,
    QLabel, QMenu, QVBoxLayout,
)

from ..core import pageobjects as po
from ..core.interface import N_, ntr, tr
from . import colors

MM = 72 / 25.4
SPOT = 1.5  # points: how near a box must be to the one expected to be chosen again after a change


def union(objects: list[po.PageObject]) -> po.Rect:
    return (min(o.rect[0] for o in objects), min(o.rect[1] for o in objects),
            max(o.rect[2] for o in objects), max(o.rect[3] for o in objects))


class ObjectsMixin:
    """(Mixed into MainWindow: it uses its document, its canvas, transform and the other mixins.)"""

    def _init_objects(self):
        self.canvas.object_handler = self
        self._objects: dict[int, list[po.PageObject]] = {}
        self._objects_of = None  # (the document those objects are of)

    # ----------------------------------------------------------------- the objects of a page

    def objects_for(self, page: int) -> list[po.PageObject]:
        """The objects of PAGE, as the document is now (kept until it changes)."""
        if self.doc is None or self.path is None or not 0 <= page < self.count:
            return []
        if self._objects_of is not self.doc:
            self._objects, self._objects_of = {}, self.doc
        if page not in self._objects:
            try:
                with pikepdf.open(self.work or self.path, password=self.password) as pdf:
                    self._objects[page] = po.page_objects(pdf, page, self.doc[page])[1]
            except (po.ObjectError, pikepdf.PdfError, OSError) as e:
                self.status(str(e), error=True)
                self._objects[page] = []
        return self._objects[page]

    def _edit_objects(self, page: int, objects: list[po.PageObject], change, message: str,
              expected: list[po.Rect] | None = None) -> bool:
        """CHANGE(editor, object) for each of OBJECTS of PAGE, as one step of the history; then the objects at
        the boxes EXPECTED (where they went) are chosen again."""
        if not objects or not self.canvas.editable:
            return False
        problem = []

        def edit(pdf):
            ops = list(pikepdf.parse_content_stream(pdf.pages[page]))
            editor = po.Editor(ops)
            try:
                for obj in objects:
                    change(editor, obj, ops)
            except po.ObjectError as e:
                problem.append(str(e))
                raise
            po.set_contents(pdf, page, editor.write())

        try:
            done = self.transform(edit, page=page, message=message,
                                  content=tr("Moving, resizing, deleting or recolouring its objects"))
        except po.ObjectError:
            done = False
        if problem:
            self.status(problem[0], error=True)
            return False
        tool = self.canvas.objects_tool
        if done and expected:
            found = self.objects_for(page)
            again = [o for o in found if any(all(abs(a - b) <= SPOT for a, b in zip(o.rect, r)) for r in expected)]
            tool.choose(page, again)
        elif done:
            tool.clear()
        return done

    # ----------------------------------------------------------------- what objecttool.py asks

    def _placed(self, page: int, objects: list[po.PageObject], user: po.Matrix, rects: list[po.Rect],
                message: str) -> bool:
        """OBJECTS changed by USER (in the PDF's user space), to end at RECTS. One that would leave the clips it
        shares with other things (a column, the margins), and so be hidden, is drawn again at the front, free of
        them (as PDFCraft keeps a clip with what it belongs to)."""
        freed = {id(o) for o, r in zip(objects, rects) if po.outside(o, r)}

        def change(ed, o, ops):
            if id(o) in freed:
                ed.to_front(o, True, user)
            else:
                ed.transform(o, user)

        done = self._edit_objects(page, objects, change, message, rects)
        if done and freed:
            # (se avisa: el objeto cambió también de lugar en el orden del dibujo)
            self.status(tr("Brought to the front: where it went, the clipping of the page would have hidden it"))
        return done

    def objects_moved(self, page: int, objects: list[po.PageObject], dx: float, dy: float) -> bool:
        """OBJECTS moved DX, DY points (as the page is shown)."""
        user = po.user_change(self.doc[page], po.translation(dx, dy))
        expected = [(o.rect[0] + dx, o.rect[1] + dy, o.rect[2] + dx, o.rect[3] + dy) for o in objects]
        return self._placed(page, objects, user, expected,
                            ntr("{count} object moved", "{count} objects moved", len(objects)))

    def object_scaled(self, page: int, obj: po.PageObject, old: po.Rect, new: po.Rect) -> bool:
        """OBJ made to fill NEW instead of OLD (as the page is shown)."""
        sx = (new[2] - new[0]) / max(old[2] - old[0], 1e-6)
        sy = (new[3] - new[1]) / max(old[3] - old[1], 1e-6)
        shown = (sx, 0.0, 0.0, sy, new[0] - sx * old[0], new[1] - sy * old[1])
        user = po.user_change(self.doc[page], shown)
        return self._placed(page, [obj], user, [new], tr("Object resized"))

    TURNS = {"right": N_("Turn right"), "left": N_("Turn left"), "across": N_("Flip across"),
             "upside": N_("Flip upside down")}

    def object_turned(self, page: int, obj: po.PageObject, how: str) -> bool:
        """OBJ turned a quarter right or left about its centre, or flipped (HOW: see TURNS)."""
        x0, y0, x1, y1 = obj.rect
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        # (as the page is shown, y down: x' = a x + c y + e, y' = b x + d y + f)
        shown = {"right": (0.0, 1.0, -1.0, 0.0, cx + cy, cy - cx), "left": (0.0, -1.0, 1.0, 0.0, cx - cy, cy + cx),
                 "across": (-1.0, 0.0, 0.0, 1.0, 2 * cx, 0.0), "upside": (1.0, 0.0, 0.0, -1.0, 0.0, 2 * cy)}[how]
        half_w, half_h = (x1 - x0) / 2, (y1 - y0) / 2
        if how in ("right", "left"):  # (a quarter turn: its width and height change places)
            half_w, half_h = half_h, half_w
        expected = [(cx - half_w, cy - half_h, cx + half_w, cy + half_h)]
        user = po.user_change(self.doc[page], shown)
        return self._placed(page, [obj], user, expected, tr(self.TURNS[how]))

    def objects_deleted(self, page: int, objects: list[po.PageObject]) -> bool:
        return self._edit_objects(page, objects, lambda ed, o, ops: ed.delete(o),
                          ntr("{count} object deleted", "{count} objects deleted", len(objects)))

    # ----------------------------------------------------------------- the menu

    def object_menu(self, page: int, objects: list[po.PageObject], where, point) -> QMenu:
        """The menu of the objects chosen (or, with none, of the page)."""
        menu = QMenu(self)
        editable = self.canvas.editable
        all_here = self.objects_for(page)
        if objects:
            rect = union(objects)
            texts = "\n".join(o.text.strip() for o in objects if o.kind == "text" and o.text.strip())
            one = objects[0] if len(objects) == 1 else None
            if one is not None and one.kind == "image" and one.xref:
                menu.addAction(tr("Copy the picture"), lambda: self.copy_picture(one.xref))
            if texts:
                menu.addAction(tr("Copy the text"), lambda: QApplication.clipboard().setText(texts))
            menu.addAction(tr("Copy as a picture"), lambda: self.copy_area(page, rect))
            menu.addAction(tr("Save as a picture…"), lambda: self.save_area(page, rect))
            if one is not None and one.kind == "image" and one.xref:
                menu.addAction(tr("Save the picture as it is kept…"), lambda: self.save_picture(one.xref))
                act = menu.addAction(tr("Replace the picture…"), lambda: self.replace_picture(page, one))
                act.setEnabled(editable)
            # (girar o voltear: cualquier objeto que se mueva, también el texto y los dibujos)
            if one is not None and one.movable:
                turn = menu.addMenu(tr("Turn or flip"))
                for how, name in self.TURNS.items():
                    turn.addAction(tr(name), lambda h=how: self.object_turned(page, one, h)).setEnabled(editable)
            menu.addSeparator()
            delete = menu.addAction(tr("Delete"), lambda: self.objects_deleted(page, objects))
            delete.setShortcut("Del")
            delete.setEnabled(editable)
            moving = all(o.movable for o in objects)
            for name, slot, ok in ((tr("Move by…"), lambda: self.move_objects_dialog(page, objects), moving),
                                   (tr("Resize…"), lambda: self.scale_object_dialog(page, one),
                                    one is not None and one.scalable)):
                act = menu.addAction(name, slot)
                act.setEnabled(ok and editable)
            paths = [o for o in objects if o.kind == "path"]
            if paths:
                for name, slot in ((tr("Fill colour…"), lambda: self.colour_objects(page, paths, "fill")),
                                   (tr("Line colour…"), lambda: self.colour_objects(page, paths, "stroke")),
                                   (tr("Line width…"), lambda: self.width_objects(page, paths))):
                    menu.addAction(name, slot).setEnabled(editable and all(not p.clip for p in paths))
            text_objs = [o for o in objects if o.kind == "text"]
            if text_objs:
                menu.addAction(tr("Text colour…"), lambda: self.colour_text(page, text_objs)).setEnabled(editable)
            stackable = [o for o in objects if o.movable]
            if stackable:
                menu.addAction(tr("Bring to front"), lambda: self.restack(page, stackable, True)).setEnabled(editable)
                menu.addAction(tr("Send to back"), lambda: self.restack(page, stackable, False)).setEnabled(editable)
            menu.addSeparator()
            boxes = [o.rect for o in objects]
            menu.addAction(tr("Mark for redaction"), lambda: self.add_redact_text(page, boxes)).setEnabled(editable)
            menu.addAction(tr("Keep it in sight (snapshot)"), lambda: self.take_snapshot(page, rect))
            if one is not None and one.kind in ("image", "inline"):
                menu.addAction(tr("Read it again (OCR)…"), lambda: self.read_area_again(page, rect))
            menu.addAction(tr("Crop the pages to this area…"), lambda: self.crop_dialog(rect, page))
            menu.addSeparator()
        tool = self.canvas.objects_tool
        menu.addAction(tr("Select all on this page"), lambda: tool.choose(page, all_here)).setEnabled(bool(all_here))
        if objects:
            kinds = {o.kind for o in objects}
            same = [o for o in all_here if o.kind in kinds]
            menu.addAction(tr("Select all of this kind on the page"), lambda: tool.choose(page, same))
            menu.addAction(tr("Select none"), tool.clear)
            menu.addSeparator()
            act = menu.addAction(tr("Properties…"), lambda: self.object_properties(objects[0]))
            act.setEnabled(len(objects) == 1)
        self.show_menu(menu, where)
        return menu

    # ----------------------------------------------------------------- the actions of the menu

    def move_objects_dialog(self, page: int, objects: list[po.PageObject], by: tuple | None = None) -> bool:
        """The objects moved by a distance written in millimetres (right and down)."""
        if by is None:
            dialog = QDialog(self)
            dialog.setWindowTitle(tr("Move by"))
            form = QFormLayout(dialog)
            boxes = []
            for label in (tr("To the right:"), tr("Down:")):
                box = QDoubleSpinBox(minimum=-2000, maximum=2000, decimals=1, suffix=" mm")
                form.addRow(label, box)
                boxes.append(box)
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            form.addRow(buttons)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return False
            by = (boxes[0].value(), boxes[1].value())
        return self.objects_moved(page, objects, by[0] * MM, by[1] * MM)

    def scale_object_dialog(self, page: int, obj: po.PageObject, percent: float | None = None) -> bool:
        """OBJ scaled by a percentage, around its upper left corner."""
        if obj is None:
            return False
        if percent is None:
            percent, ok = QInputDialog.getDouble(self, tr("Resize"), tr("Size, in per cent:"), 100, 1, 2000, 1)
            if not ok:
                return False
        x0, y0, x1, y1 = obj.rect
        f = percent / 100
        return self.object_scaled(page, obj, obj.rect, (x0, y0, x0 + (x1 - x0) * f, y0 + (y1 - y0) * f))

    def _ask_colour(self, title: str) -> tuple | None:
        chosen = colors.pick(QColor("black"), self, title)
        return (chosen.redF(), chosen.greenF(), chosen.blueF()) if chosen.isValid() else None

    def colour_objects(self, page: int, objects: list[po.PageObject], which: str,
                       colour: tuple | None = None) -> bool:
        """The fill or line (WHICH) colour of the drawings OBJECTS."""
        colour = colour or self._ask_colour(tr("Fill colour") if which == "fill" else tr("Line colour"))
        if colour is None:
            return False
        keys = {which: colour}
        return self._edit_objects(page, objects, lambda ed, o, ops: ed.colour(o, **keys), tr("Colour changed"),
                          [o.rect for o in objects])

    def width_objects(self, page: int, objects: list[po.PageObject], width: float | None = None) -> bool:
        if width is None:
            width, ok = QInputDialog.getDouble(self, tr("Line width"), tr("Width, in points:"), 1, 0, 100, 2)
            if not ok:
                return False
        return self._edit_objects(page, objects, lambda ed, o, ops: ed.colour(o, width=width), tr("Line width changed"),
                          [o.rect for o in objects])

    def colour_text(self, page: int, objects: list[po.PageObject], colour: tuple | None = None) -> bool:
        colour = colour or self._ask_colour(tr("Text colour"))
        if colour is None:
            return False

        def change(ed, o, ops):
            ed.text_colour(o, colour, po.fill_colours(ops).get(o.end, []))

        return self._edit_objects(page, objects, change, tr("Colour changed"), [o.rect for o in objects])

    def restack(self, page: int, objects: list[po.PageObject], front: bool) -> bool:
        return self._edit_objects(page, objects, lambda ed, o, ops: ed.to_front(o, front),
                          tr("Brought to the front") if front else tr("Sent to the back"), [o.rect for o in objects])

    def replace_picture(self, page: int, obj: po.PageObject, path: Path | None = None) -> bool:
        """The picture OBJ replaced by another, at its place and size (every place it is shown)."""
        if path is None:
            name, _ = QFileDialog.getOpenFileName(self, tr("Replace the picture"), self.last_dir(),
                                                  tr("Pictures (*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.gif *.webp)"))
            if not name:
                return False
            path = Path(name)

        def edit(doc):
            doc[page].replace_image(obj.xref, filename=str(path))

        done = self.edit_document(edit, message=tr("Picture replaced"), content=tr("Replacing a picture"))
        if done:
            self.canvas.objects_tool.clear()
        return done

    def object_properties(self, obj: po.PageObject) -> QDialog:
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Properties of the object"))
        lay = QVBoxLayout(dialog)
        form = QFormLayout()
        for name, value in po.describe(obj):
            label = QLabel(value)
            # El valor sale del PDF (un texto, el nombre de una fuente): como texto.
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow(name + ":", label)
        lay.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        lay.addWidget(buttons)
        dialog.open()
        return dialog
