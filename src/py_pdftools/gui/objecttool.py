"""La herramienta Seleccionar objetos, en el lienzo: el objeto bajo el puntero se enmarca; un clic lo elige
(Ctrl o Mayús+clic: añade o quita), un marco arrastrado elige los que quedan dentro; arrastrar los elegidos los
mueve, y las esquinas de uno solo (una imagen, un grupo, un dibujo) lo escalan; Supr los borra, las flechas los
mueven un punto (con Mayús, diez), Escape deja de elegirlos. Lo que se hace con ellos lo hace la ventana
(objects.py), que da también los objetos de cada página (core/pageobjects.py)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QCursor, QPen
from PySide6.QtWidgets import QGraphicsItem, QGraphicsRectItem

from ..core import pageobjects as po

HOVER = QColor(255, 140, 0)
CHOSEN = QColor(30, 120, 230)
HANDLE = 7  # pixels of the screen: the side of a corner's handle
STEP, BIG_STEP = 1.0, 10.0  # points: the arrows, without and with Shift


def _frame(parent, rect: po.Rect, colour: QColor, dashed: bool) -> QGraphicsRectItem:
    item = QGraphicsRectItem(QRectF(QPointF(rect[0], rect[1]), QPointF(rect[2], rect[3])).normalized(), parent)
    pen = QPen(colour, 1.5, Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine)
    pen.setCosmetic(True)
    item.setPen(pen)
    fill = QColor(colour)
    fill.setAlpha(25 if not dashed else 0)
    item.setBrush(QBrush(fill))
    item.setZValue(5)
    return item


def _handle(parent, x: float, y: float) -> QGraphicsRectItem:
    item = QGraphicsRectItem(-HANDLE / 2, -HANDLE / 2, HANDLE, HANDLE, parent)
    item.setPos(x, y)
    item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
    pen = QPen(QColor("white"), 1)
    pen.setCosmetic(True)
    item.setPen(pen)
    item.setBrush(QBrush(CHOSEN))
    item.setZValue(6)
    return item


class ObjectTool:
    """The tool, for CANVAS; the window is reached by the canvas's object_handler (see objects.py)."""

    def __init__(self, canvas):
        self.canvas = canvas
        self.page: int | None = None  # (the page of the objects chosen: one page at a time)
        self.chosen: list[po.PageObject] = []
        self._hover = None
        self._frames: list = []
        self._drag: dict | None = None

    # ----------------------------------------------------------------- what is shown

    @property
    def handler(self):
        return getattr(self.canvas, "object_handler", None)

    def objects(self, page: int) -> list[po.PageObject]:
        return self.handler.objects_for(page) if self.handler is not None else []

    def _page_item(self, number: int):
        return self.canvas.pages.get(number) if number is not None else None

    def forget(self):
        """The pages are laid out anew (another document, or this one changed): their frames went with them."""
        self._frames, self._hover, self._drag = [], None, None
        self.chosen, self.page = [], None

    def clear(self):
        """Nothing chosen, nothing framed (another document, another tool, or the page changed)."""
        self.chosen, self.page = [], None
        self._show()
        self.hover(None, None)

    def choose(self, page: int, objects: list[po.PageObject]):
        self.page = page if objects else None
        self.chosen = list(objects)
        self._show()

    def _show(self):
        for item in self._frames:
            try:
                if item.scene() is not None:
                    item.scene().removeItem(item)
            except RuntimeError:  # (la página ya no está: su marco se fue con ella)
                pass
        self._frames = []
        parent = self._page_item(self.page)
        if parent is None:
            return
        for obj in self.chosen:
            self._frames.append(_frame(parent, obj.rect, CHOSEN, False))
        one = self.single()
        if one is not None and one.scalable:
            x0, y0, x1, y1 = one.rect
            self._frames += [_handle(parent, x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]

    def single(self) -> po.PageObject | None:
        return self.chosen[0] if len(self.chosen) == 1 else None

    def hover(self, page_item, point):
        """The object under the pointer, framed (and the cursor that says what a press will do)."""
        try:
            if self._hover is not None and self._hover.scene() is not None:
                self._hover.scene().removeItem(self._hover)
        except RuntimeError:
            pass
        self._hover = None
        cursor = Qt.CursorShape.ArrowCursor
        if page_item is not None and point is not None:
            obj = po.at(self.objects(page_item.number), point.x(), point.y())
            if self._corner(page_item.number, point) is not None:
                cursor = Qt.CursorShape.SizeFDiagCursor
            elif obj is not None:
                if obj in self.chosen and page_item.number == self.page:
                    cursor = Qt.CursorShape.SizeAllCursor if obj.movable else Qt.CursorShape.ArrowCursor
                else:
                    self._hover = _frame(page_item, obj.rect, HOVER, True)
                    cursor = Qt.CursorShape.PointingHandCursor
        self.canvas.viewport().setCursor(QCursor(cursor))

    def _corner(self, page: int, point) -> int | None:
        """The corner (0-3: upper left, upper right, lower right, lower left) of the one object chosen under POINT."""
        one = self.single()
        if one is None or not one.scalable or page != self.page:
            return None
        x0, y0, x1, y1 = one.rect
        near = HANDLE / max(self.canvas.zoom(), 1e-6)
        for i, (x, y) in enumerate(((x0, y0), (x1, y0), (x1, y1), (x0, y1))):
            if abs(point.x() - x) <= near and abs(point.y() - y) <= near:
                return i
        return None

    # ----------------------------------------------------------------- the mouse

    def press(self, event, page_item, point) -> bool:
        n = page_item.number
        mods = event.modifiers()
        adding = bool(mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier))
        corner = self._corner(n, point)
        if corner is not None:
            self._drag = {"kind": "scale", "page": page_item, "start": point, "corner": corner,
                          "rect": self.single().rect, "item": self._frames[0]}
            return True
        obj = po.at(self.objects(n), point.x(), point.y())
        if obj is not None:
            if n != self.page:
                self.choose(n, [obj])
            elif adding:
                self.choose(n, [o for o in self.chosen if o is not obj] if obj in self.chosen
                            else self.chosen + [obj])
                return True
            elif obj not in self.chosen:
                self.choose(n, [obj])
            if all(o.movable for o in self.chosen):
                self._drag = {"kind": "move", "page": page_item, "start": point,
                              "frames": [f for f in self._frames], "places": [f.pos() for f in self._frames]}
            return True
        if not adding:
            self.clear()
        band = _frame(page_item, (point.x(), point.y(), point.x(), point.y()), CHOSEN, True)
        self._drag = {"kind": "band", "page": page_item, "start": point, "item": band, "adding": adding}
        return True

    def move(self, point):
        drag = self._drag
        if drag is None:
            return
        start = drag["start"]
        if drag["kind"] == "band":
            drag["item"].setRect(QRectF(start, point).normalized())
        elif drag["kind"] == "move":
            delta = point - start
            for frame, place in zip(drag["frames"], drag["places"]):
                frame.setPos(place + delta)
        elif drag["kind"] == "scale":
            drag["item"].setRect(QRectF(*self._scaled_points(drag, point)).normalized())

    def _scaled_points(self, drag, point) -> tuple[QPointF, QPointF]:
        """The new frame of a scaling: the corner opposite the one dragged stays; the proportions are kept."""
        x0, y0, x1, y1 = drag["rect"]
        corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
        fixed = QPointF(*corners[(drag["corner"] + 2) % 4])
        w, h = max(x1 - x0, 1e-6), max(y1 - y0, 1e-6)
        factor = max(abs(point.x() - fixed.x()) / w, abs(point.y() - fixed.y()) / h, 0.02)
        dx = w * factor * (1 if point.x() >= fixed.x() else -1)
        dy = h * factor * (1 if point.y() >= fixed.y() else -1)
        return fixed, QPointF(fixed.x() + dx, fixed.y() + dy)

    def release(self, point, moved: bool):
        drag, self._drag = self._drag, None
        if drag is None:
            return
        n = drag["page"].number
        if drag["kind"] == "band":
            if drag["item"].scene() is not None:
                drag["item"].scene().removeItem(drag["item"])
            r = QRectF(drag["start"], point).normalized()
            if moved:
                found = po.inside(self.objects(n), (r.left(), r.top(), r.right(), r.bottom()))
                keep = self.chosen if drag["adding"] and self.page == n else []
                self.choose(n, keep + [o for o in found if o not in keep])
        elif drag["kind"] == "move":
            delta = point - drag["start"]
            if moved and self.handler is not None:
                self.handler.objects_moved(n, list(self.chosen), delta.x(), delta.y())
            else:
                self._show()
        elif drag["kind"] == "scale" and moved and self.handler is not None:
            a, b = self._scaled_points(drag, point)
            x0, y0, x1, y1 = drag["rect"]
            r = QRectF(a, b).normalized()
            self.handler.object_scaled(n, self.single(), (x0, y0, x1, y1),
                                       (r.left(), r.top(), r.right(), r.bottom()))

    # ----------------------------------------------------------------- the keyboard

    def key(self, event) -> bool:
        key, mods = event.key(), event.modifiers()
        if self.handler is None:
            return False
        if key == Qt.Key.Key_A and mods == Qt.KeyboardModifier.ControlModifier:
            page = self.page if self.page is not None else getattr(self.handler, "page", None)
            if page is not None:
                self.choose(page, self.objects(page))
            return True
        if not self.chosen:
            return False
        if key == Qt.Key.Key_Escape:
            self.clear()
            return True
        if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.handler.objects_deleted(self.page, list(self.chosen))
            return True
        steps = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1),
                 Qt.Key.Key_Down: (0, 1)}
        if key in steps and all(o.movable for o in self.chosen):
            step = BIG_STEP if mods & Qt.KeyboardModifier.ShiftModifier else STEP
            dx, dy = steps[key]
            self.handler.objects_moved(self.page, list(self.chosen), dx * step, dy * step)
            return True
        return False
