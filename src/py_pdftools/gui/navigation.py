"""Moving through the document (mixed into MainWindow): following the links the canvas reports (see
links.py); going to a place of it (a page, a height on it); and the history of those jumps (from links,
bookmarks, the page box and Find), gone through back and forth with Previous view and Next view
(Alt+Left, Alt+Right), as in a web browser."""

from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path

import pymupdf
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QPalette, QPen
from PySide6.QtWidgets import (
    QApplication, QListView, QMessageBox, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QToolTip,
)

from ..core.interface import ntr, tr
# (split_place vive en core/places.py, sin nada pesado: el arranque la usa antes de cargar Qt)
from ..core.places import split_place  # noqa: F401

# named actions a link may have: (where it goes from the page shown)
NAMED_ACTIONS = {"NextPage": 1, "PrevPage": -1, "FirstPage": "first", "LastPage": "last"}
HISTORY = 100  # (places kept to go back to)
PLACES = 300  # (files whose last place is remembered)
MARKS = 300  # (files whose marked place is remembered: see mark_place)
WEB_SCHEMES = ("http", "https", "mailto")  # (addresses opened as the setting ask_links says; others always asked)
# (paper sizes, in millimetres, named in a page's details when it has one of them, within 2 mm)
PAPERS = {"A3": (297, 420), "A4": (210, 297), "A5": (148, 210), "A6": (105, 148), "B4": (250, 353),
          "B5": (176, 250), "Letter": (215.9, 279.4), "Legal": (215.9, 355.6), "Tabloid": (279.4, 431.8)}


def remote_path(name: str) -> bool:
    """Whether NAME is a path on another computer: \\\\host\\share, //host/share (either slash, on any system),
    or a file: address with a host."""
    name = name.strip()
    if name[:5].lower() == "file:":
        url = QUrl(name)
        if url.host().lower() not in ("", "localhost"):
            return True
        name = url.path()
    # Dos barras o más al comienzo, de cualquier clase, son una ruta UNC en Windows.
    return len(name) - len(name.lstrip("/\\")) >= 2


# The fits of the zoom a document can be left at, or opened with (View > Zoom; Settings > Documents)
FITS = ("page", "width", "height", "visible")

class PageTips(QObject):
    """The details of a page (see page_details) as the tip of its thumbnail, worked out when asked for."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.ToolTip and self.window.doc is not None:
            item = self.window.pages.itemAt(event.pos())
            if item is not None:
                n = self.window.pages.row(item)
                QToolTip.showText(event.globalPos(), self.window.page_details(n), self.window.pages.viewport())
                return True
        return False


class SelectAllPages(QObject):
    """Ctrl+A in the thumbnails selects all the pages, and Delete deletes those chosen (after asking): the list
    takes the key before the window's shortcut (which selects, or deletes, annotations) gets it."""

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.Type.ShortcutOverride and (event.matches(QKeySequence.StandardKey.SelectAll)
                                                     or event.key() == Qt.Key.Key_Delete):
            event.accept()  # (así la tecla llega a la lista: «seleccionar todo», o borrar las páginas)
            return True
        if kind == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Delete and not event.modifiers():
            window = self.parent()
            if getattr(window, "count", 0) and getattr(window, "path", None) is not None:
                window.delete_pages(window.selected_pages())
            return True
        return False


class CenterThumbnails(QStyledItemDelegate):
    """The column of thumbnails in the middle of their panel: each cell of the list is as wide as the panel
    (see MainWindow._size_thumbnails), and, as the delegate of the list, it makes every item as large as its
    cell, so the list draws each thumbnail in the middle of it. As a filter of the list's viewport, it sizes
    the cells again when the panel changes width."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def _single(self) -> bool:
        return self.window.pages.flow() == QListView.Flow.TopToBottom

    def picture_size(self, row: int) -> QSize:
        """How large the picture of page ROW is drawn: its own proportions, within the size of the thumbnails."""
        box = self.window.pages.iconSize()
        try:
            r = self.window.canvas.page_rect(row)  # (leído una vez por documento)
        except (IndexError, RuntimeError, ValueError, AttributeError):
            return box
        if r.width() <= 0 or r.height() <= 0:
            return box
        scale = min(box.width() / r.width(), box.height() / r.height())
        return QSize(max(1, round(r.width() * scale)), max(1, round(r.height() * scale)))

    def sizeHint(self, option, index) -> QSize:
        cell = self.window.pages.gridSize()
        if not self._single():
            return cell
        # En una columna, cada celda tan alta como su dibujo y su etiqueta: el hueco entre dos miniaturas es
        # siempre el mismo, también con páginas apaisadas o estrechas
        cell = self.window.thumb_cell
        room = cell.height() - self.window.pages.iconSize().height()
        return QSize(cell.width(), self.picture_size(index.row()).height() + room)

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.decorationSize = self.picture_size(index.row())  # (the picture fills its room exactly)

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        # Sobre la miniatura de una página vista solo en parte, un marco con la parte que se ve, como en Okular
        part = self.window.part_in_view(index.row())
        if part is None:
            return
        icon_rect = self._icon_rect(option, index)
        if icon_rect is None:
            return
        x0, y0, x1, y1 = part
        frame = QRectF(icon_rect.x() + x0 * icon_rect.width(), icon_rect.y() + y0 * icon_rect.height(),
                       (x1 - x0) * icon_rect.width(), (y1 - y0) * icon_rect.height())
        painter.save()
        pen = QPen(option.palette.color(QPalette.ColorRole.Highlight), 2)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(frame.adjusted(1, 1, -1, -1))
        painter.restore()

    def _icon_rect(self, option, index) -> QRectF | None:
        """Where the picture of the thumbnail is drawn in its cell (the icon, centred in its room)."""
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        if opt.icon.isNull():
            return None
        widget = opt.widget
        style = widget.style() if widget is not None else QApplication.style()
        room = style.subElementRect(QStyle.SubElement.SE_ItemViewItemDecoration, opt, widget)
        size = opt.icon.actualSize(opt.decorationSize)
        return QRectF(room.x() + (room.width() - size.width()) / 2, room.y() + (room.height() - size.height()) / 2,
                      size.width(), size.height())

    # ----------------------------------------------------------------- dragging the frame (Okular)

    _dragging = None  # (while the frame is dragged: (page, press point, centre of the part at the press, picture))

    def frame_at(self, pos) -> tuple[int, QRectF, QRectF] | None:
        """The frame of the part in view under POS (viewport coordinates): (page, frame, the picture of the
        thumbnail); None if POS is on no frame."""
        view = self.window.pages
        index = view.indexAt(pos)
        if not index.isValid():
            return None
        part = self.window.part_in_view(index.row())
        if part is None:
            return None
        option = QStyleOptionViewItem()
        view.initViewItemOption(option)
        option.rect = view.visualRect(index)
        picture = self._icon_rect(option, index)
        if picture is None:
            return None
        x0, y0, x1, y1 = part
        frame = QRectF(picture.x() + x0 * picture.width(), picture.y() + y0 * picture.height(),
                       (x1 - x0) * picture.width(), (y1 - y0) * picture.height())
        return (index.row(), frame, picture) if frame.contains(QPointF(pos)) else None

    def _move_view(self, page: int, cx: float, cy: float):
        """The part in view centred on (CX, CY), shares of PAGE."""
        canvas = self.window.canvas
        item = canvas.pages.get(page)
        if item is None:
            return
        whole = item.rect()
        cx, cy = min(max(cx, 0.0), 1.0), min(max(cy, 0.0), 1.0)
        canvas.centerOn(item.mapToScene(QPointF(whole.left() + cx * whole.width(), whole.top() + cy * whole.height())))

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.Type.Resize and event.size().width() != event.oldSize().width():
            self.window._size_thumbnails()
            return False
        # Arrastrar el marco de la parte a la vista mueve la vista por la página, como en Okular; fuera del
        # marco, arrastrar sigue moviendo las páginas
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            found = self.frame_at(event.position().toPoint())
            if found is not None:
                page, frame, picture = found
                centre = ((frame.center().x() - picture.x()) / picture.width(),
                          (frame.center().y() - picture.y()) / picture.height())
                self._dragging = (page, event.position(), centre, picture)
                obj.setCursor(Qt.CursorShape.ClosedHandCursor)
                return True
        elif kind == QEvent.Type.MouseMove:
            if self._dragging is not None:
                page, start, centre, picture = self._dragging
                moved = event.position() - start
                self._move_view(page, centre[0] + moved.x() / picture.width(),
                                centre[1] + moved.y() / picture.height())
                return True
            # (sobre un marco, la mano abierta: dice que se puede arrastrar)
            over = self.frame_at(event.position().toPoint()) is not None
            obj.setCursor(Qt.CursorShape.OpenHandCursor if over else Qt.CursorShape.ArrowCursor)
        elif kind == QEvent.Type.MouseButtonRelease and self._dragging is not None:
            self._dragging = None
            obj.setCursor(Qt.CursorShape.OpenHandCursor)
            return True
        return False


def _across(value) -> int:
    """How many pages side by side, from a setting (2 if it isn't a number from 2 to 6)."""
    try:
        return max(2, min(int(value), 6))
    except (TypeError, ValueError):
        return 2


class NavigationMixin:
    """(Mixed into MainWindow: it uses its attributes.)"""

    def go_place(self, page: int, y: float | None = None, remember: bool = True):
        """Show PAGE (0-based), with the height Y of it (in points, from its top) at the top of the view; the place
        left is remembered (REMEMBER), to come back to it with Previous view."""
        if self.doc is None or not 0 <= page < self.count:
            return
        if remember:
            self.remember_place()
        self.show_page(page)
        if y is not None:
            self.canvas.scroll_to(page, y)

    def page_details(self, n: int) -> str:
        """What there is to know of page N at a glance: its label, its size (and paper), how it is turned,
        its annotations."""
        page = self.doc[n]
        r = page.rect  # (as it shows, with its rotation)
        w, h = r.width * 25.4 / 72, r.height * 25.4 / 72
        labels = self.page_labels()
        label = labels[n] if n < len(labels) else ""
        head = tr("Page {page} of {count}", page=n + 1, count=self.count)
        # (la etiqueta viene del documento, y esto es HTML: se escapa)
        lines = [f"<b>{html.escape(label)}</b> — {head}" if label and label != str(n + 1) else f"<b>{head}</b>"]
        paper = next((name for name, (a, b) in PAPERS.items()
                      if abs(min(w, h) - a) < 2 and abs(max(w, h) - b) < 2), "")
        size = tr("{width} × {height} mm ({inches_w} × {inches_h} in)", width=f"{w:.0f}", height=f"{h:.0f}",
                  inches_w=f"{r.width / 72:.2f}", inches_h=f"{r.height / 72:.2f}")
        shape = tr("landscape") if w > h + 0.5 else tr("portrait") if h > w + 0.5 else tr("square")
        lines.append(f"{size}, {paper + ', ' if paper else ''}{shape}")
        if page.rotation:
            lines.append(tr("Turned {degrees}° in the file", degrees=page.rotation))
        count = len(self._by_page[n]) if n < len(self._by_page) else 0
        if count:
            lines.append(ntr("{count} annotation", "{count} annotations", count))
        return "<br>".join(lines)

    # ----------------------------------------------------------------- the history of the places

    def _resume_top(self) -> float:
        """The height (in points, on the page shown) that go_place takes to show the view as it is now:
        scroll_to leaves the gap between the pages above the height it is given, so it is that of the top of
        the view, plus the gap (else every going back would land a gap higher)."""
        from PySide6.QtCore import QPointF

        page = self.canvas.pages.get(self.page)
        if page is None:
            return 0.0
        top = self.canvas.mapToScene(0, 0) + QPointF(0, self.canvas.gap)
        return max(0.0, page.mapFromScene(top).y())

    def _place(self) -> tuple[int, float] | None:
        return (self.page, round(self._resume_top(), 1)) if self.doc is not None else None

    def remember_place(self):
        """Keep the place shown, to come back to it (Previous view); what was ahead is forgotten."""
        place = self._place()
        if place is None:
            return
        back = self.__dict__.setdefault("_back", [])
        if not back or back[-1] != place:
            back.append(place)
            del back[:-HISTORY]
        self.__dict__.setdefault("_forward", []).clear()
        self._update_history()

    def history_step(self, back: bool = True) -> bool:
        """Go to the place before (BACK) or after the one shown, in the history of the jumps."""
        source = self.__dict__.setdefault("_back" if back else "_forward", [])
        other = self.__dict__.setdefault("_forward" if back else "_back", [])
        if not source or self.doc is None:
            return False
        here = self._place()
        if here is not None:
            other.append(here)
        page, y = source.pop()
        self.go_place(min(page, self.count - 1), y, remember=False)
        self._update_history()
        return True

    def reset_history(self):
        self._back, self._forward = [], []
        self._update_history()

    # ----------------------------------------------------------------- the part of a page in view

    def part_in_view(self, n: int) -> tuple[float, float, float, float] | None:
        """The part of page N in view, as shares of the page (x0, y0, x1, y1 from 0 to 1); None if it is not in
        view, or wholly (for the frame over its thumbnail: see CenterThumbnails.paint)."""
        canvas = getattr(self, "canvas", None)
        item = canvas.pages.get(n) if canvas is not None and self.doc is not None else None
        if item is None:
            return None
        seen = item.mapRectFromScene(canvas.mapToScene(canvas.viewport().rect()).boundingRect()) & item.rect()
        whole = item.rect()
        if seen.isEmpty() or whole.width() <= 0 or whole.height() <= 0:
            return None
        part = ((seen.left() - whole.left()) / whole.width(), (seen.top() - whole.top()) / whole.height(),
                (seen.right() - whole.left()) / whole.width(), (seen.bottom() - whole.top()) / whole.height())
        # (toda la página a la vista: el marco no diría nada)
        if part[0] <= 0.01 and part[1] <= 0.01 and part[2] >= 0.99 and part[3] >= 0.99:
            return None
        return part

    def _view_moved(self, *_):
        # (la vista se movió: los marcos de las miniaturas se dibujan otra vez)
        self.pages.viewport().update()

    # ----------------------------------------------------------------- reading by columns (KOReader, SumatraPDF)

    COLUMN_MARGIN = 8  # points left around a column in view
    _read_columns = False
    _column = None  # (page, index of the part in view) while reading by columns

    def column_regions(self, n: int) -> list:
        """The parts of page N read one after the other (core/readingorder.page_regions), kept for the document;
        the whole page, if it has no text."""
        from ..core.readingorder import page_regions

        cache = self.__dict__.setdefault("_regions", {})
        key = (id(self.doc), n)
        if key not in cache:
            try:
                found = page_regions(self.doc[n].get_text("words"), self.doc[n].rotation_matrix)
            except (RuntimeError, ValueError):
                found = []
            r = self.doc[n].rect
            cache[key] = found or [(0.0, 0.0, r.width, r.height)]
        return cache[key]

    def set_read_columns(self, on: bool):
        """View > Zoom > Read by columns: each column (or part across the page) as wide as the window, Page Down
        and Page Up going down it, then to the next; off, the zoom of before."""
        self._read_columns = bool(on) and self.doc is not None
        if self._read_columns:
            self._column_fit = self.canvas.fit or "width"
            self.show_column(self.page, 0)
        else:
            self._column = None
            if getattr(self, "_column_fit", None):
                self._fit(self._column_fit)

    def show_column(self, n: int, i: int, at_end: bool = False):
        """Part I of page N as wide as the window, from its top (or its foot, AT_END)."""
        from PySide6.QtCore import QPointF

        canvas = self.canvas
        parts = self.column_regions(n)
        i = max(0, min(i, len(parts) - 1))
        x0, y0, x1, y1 = parts[i]
        m = self.COLUMN_MARGIN
        if n != self.page:
            self.show_page(n)
        port = canvas.viewport()
        zoom = port.width() / ((x1 - x0 + 2 * m) * canvas.factor(n))
        canvas.set_zoom(zoom)
        item = canvas.pages.get(n)
        if item is None:
            return
        visible = port.height() / (canvas.zoom() * canvas.factor(n))  # (points of the page in sight)
        top = (y1 + m - visible) if at_end and y1 - y0 + 2 * m > visible else y0 - m
        spot = canvas.mapFromScene(item.mapToScene(QPointF(x0 - m, top)))
        canvas.horizontalScrollBar().setValue(canvas.horizontalScrollBar().value() + spot.x())
        canvas.verticalScrollBar().setValue(canvas.verticalScrollBar().value() + spot.y())
        self._column = (n, i)

    def column_step(self, step: int) -> bool:
        """Down (STEP 1) or up (-1) the column in view a screen, or to the next (previous) part, or page."""
        from PySide6.QtCore import QPoint

        canvas = self.canvas
        if self._column is None or self._column[0] not in canvas.pages:
            self.show_column(self.page, 0)
            return True
        n, i = self._column
        parts = self.column_regions(n)
        x0, y0, x1, y1 = parts[min(i, len(parts) - 1)]
        item = canvas.pages[n]
        port = canvas.viewport()
        top = item.mapFromScene(canvas.mapToScene(QPoint(0, 0))).y()
        bottom = item.mapFromScene(canvas.mapToScene(QPoint(0, port.height()))).y()
        bar = canvas.verticalScrollBar()
        if step > 0:
            if bottom < y1 - 2:  # (more of this column below: a screen down, a little kept in sight)
                bar.setValue(bar.value() + round(port.height() * 0.9))
                return True
            if i + 1 < len(parts):
                self.show_column(n, i + 1)
            elif n + 1 < self.count:
                self.show_column(n + 1, 0)
            else:
                return False
            return True
        if top > y0 + 2:
            bar.setValue(bar.value() - round(port.height() * 0.9))
            return True
        if i > 0:
            self.show_column(n, i - 1, at_end=True)
        elif n > 0:
            self.show_column(n - 1, len(self.column_regions(n - 1)) - 1, at_end=True)
        else:
            return False
        return True

    # ----------------------------------------------------------------- a marked place (Skim's Mark page)

    def _marks(self) -> dict:
        try:
            marks = json.loads(str(self.settings.value("marks", "{}")))
        except (ValueError, TypeError):
            return {}
        return marks if isinstance(marks, dict) else {}

    def marked_place(self) -> tuple[int, float] | None:
        """The place marked in this document (its page and the height at the top of the view), if any."""
        if self.doc is None:
            return None
        # (un documento sin archivo guarda su marca solo mientras está abierto)
        mark = self._marks().get(self._file_key(self.path)) if self.path is not None \
            else self.__dict__.get("_unsaved_mark")
        if isinstance(mark, list) and len(mark) == 2 and 0 <= int(mark[0]) < self.count:
            return int(mark[0]), float(mark[1])
        return None

    def mark_place(self) -> bool:
        """Mark the place shown (one in each document, kept between sessions), to come back to it."""
        place = self._place()
        if place is None:
            return False
        if self.path is None:
            self._unsaved_mark = list(place)
        else:
            marks = self._marks()
            key = self._file_key(self.path)
            marks.pop(key, None)
            marks[key] = list(place)
            # Se olvidan las marcas más viejas (el diccionario guarda el orden en que se pusieron)
            while len(marks) > MARKS:
                marks.pop(next(iter(marks)))
            self.settings.setValue("marks", json.dumps(marks))
        self._mark_left = None
        self.canvas.set_place_mark(place)
        labels = self.page_labels()
        label = labels[place[0]] if place[0] < len(labels) and labels[place[0]] else str(place[0] + 1)
        self.status(tr("Place marked, on page {page}: Go to the mark comes back to it", page=label))
        return True

    def go_mark(self) -> bool:
        """To the place marked; there already, back to where Go to the mark was used, so that it goes back and
        forth between the two."""
        mark = self.marked_place()
        if mark is None:
            self.status(tr("No place is marked in this document (View > Go to > Mark this place)"), error=True)
            return False
        here = self._place()
        left = self.__dict__.get("_mark_left")
        # (en la marca, o cerca: el redondeo de la vista mueve la altura algún punto)
        at_mark = here is not None and here[0] == mark[0] and abs(here[1] - mark[1]) < 2
        if at_mark and left is not None:
            self.go_place(left[0], left[1])
            self._mark_left = None
            return True
        if at_mark:
            return False
        self._mark_left = here
        self.go_place(mark[0], mark[1])
        return True

    # ----------------------------------------------------------------- halfway, as a search (Zathura's bisect)

    def halfway(self, later: bool = True) -> bool:
        """Halfway on (LATER) or halfway back: to the page in the middle of those still possible, as when one
        looks for a page by halving: the first time, between the page shown and the last place jumped from (the
        whole document, if there is none); then, each time, the half that was asked for. Moving otherwise
        starts it again. Whether it moved."""
        if self.doc is None or self.count < 2:
            return False
        here = self.page
        span = self.__dict__.get("_halves")
        # (un intervalo vale mientras la página mostrada sea la última a la que llevó)
        fresh = span is None or span[2] != here
        if fresh:
            low, high = 0, self.count - 1
            back = self.__dict__.get("_back") or []
            # El último lugar del que se saltó cierra el intervalo por su lado
            other = back[-1][0] if back else None
            if other is not None and other > here:
                high = other
            elif other is not None and other < here:
                low = other
        else:
            low, high = span[0], span[1]
        # El lado pedido: después de la página mostrada, o antes
        if later:
            low = here
        else:
            high = here
        if high <= low:
            return False
        goal = (low + high + 1) // 2 if later else (low + high) // 2
        # (solo el primer paso entra en la historia: Vista anterior vuelve a donde empezó la búsqueda)
        self.go_place(goal, remember=fresh)
        self._halves = (low, high, goal)
        return True

    def _update_history(self):
        if hasattr(self, "a_back"):
            self.a_back.setEnabled(bool(self.__dict__.get("_back")))
            self.a_forward.setEnabled(bool(self.__dict__.get("_forward")))

    # ----------------------------------------------------------------- the place a document opens at

    @staticmethod
    def _file_key(path: Path) -> str:
        return hashlib.sha1(str(path.resolve()).encode()).hexdigest()[:20]

    def _places(self) -> dict:
        try:
            places = json.loads(str(self.settings.value("places", "{}")))
        except (ValueError, TypeError):
            return {}
        return places if isinstance(places, dict) else {}

    def remember_file_place(self):
        """Keep the place shown of the document (its page, the height at the top of the view, the zoom, and how
        its pages are laid out: see view_state), to open it so the next time (the last PLACES files); not if
        Settings > Documents says not to."""
        from .appearance import value

        if self.doc is None or self.path is None or not value("places"):
            return
        places = self._places()
        key = self._file_key(self.path)
        places.pop(key, None)
        places[key] = [self.page, round(self._resume_top(), 1), round(self.canvas.zoom(), 4), self.canvas.fit,
                       self.view_state()]
        while len(places) > PLACES:
            places.pop(next(iter(places)))
        self.settings.setValue("places", json.dumps(places))
        if hasattr(self, "remember_outline"):  # (and the branches left open in its bookmarks: outline.py)
            self.remember_outline()

    def open_at_start(self, place: dict | None = None):
        """Where a document just opened is shown: PLACE, if given (a page, or a named place: see split_place);
        else where it was left the last time; else where it asks to be opened (its page and zoom, and the panel
        it wants: its bookmarks or its thumbnails)."""
        if place:
            self.go_to_place(place)
            return
        self._open_where_left()

    def go_to_place(self, place: dict):
        """PLACE of the document shown: a page, a named place, or a line of its LaTeX source (SyncTeX)."""
        if place:
            if "src" in place:
                self.go_to_source_line(*place["src"])
            elif "page" in place:
                self.go_place(max(0, min(place["page"] - 1, self.count - 1)), remember=False)
            elif "name" in place:
                self._follow_named({"name": place["name"]})
                self.reset_history()

    def _open_where_left(self):
        from .appearance import value

        self.canvas.set_place_mark(self.marked_place())  # (its mark, on the scroll bar)
        last = self._places().get(self._file_key(self.path)) if self.path is not None and value("places") \
            else None
        # (con el lugar, la disposición de sus páginas, si se guardó: desde la versión 1.26)
        self.set_view_state(last[4] if isinstance(last, list) and len(last) == 5 and isinstance(last[4], dict)
                            else self.usual_view_state())
        if isinstance(last, list) and len(last) in (4, 5):
            page, top, zoom, fit = last[:4]
            # (los cuatro ajustes, no solo página y ancho: alto y contenido visible se perdían)
            if fit in FITS:
                self._fit(fit)
            elif isinstance(zoom, (int, float)) and zoom > 0:
                self.canvas.set_zoom(zoom)
            page = max(0, min(int(page), self.count - 1))
            self.go_place(page, top, remember=False)
            if page > 0:
                # El principio, en el historial (Vista anterior vuelve a él) y en un aviso que lo ofrece
                back = self.__dict__.setdefault("_back", [])
                if not back:
                    back.append((0, 0.0))
                    self._update_history()
                if hasattr(self, "notify"):
                    self.notify(tr("Opened where you left it (page {page})", page=page + 1),
                                [(tr("Go to the start"), lambda: self.go_place(0, 0.0))])
            return
        self._open_as_asked()
        # (Settings > Documents: a zoom of its own, instead of the document's)
        how = value("opening")
        if how in FITS:
            self._fit(how)
        elif how == "actual":
            self.canvas.set_zoom(1.0)

    # ----------------------------------------------------------------- how the pages of a document are laid out

    def view_state(self) -> dict:
        """How the pages are laid out now, to show the document so again (with its place: see
        remember_file_place): one under another, two side by side and the cover, the margins trimmed, the view
        turned."""
        c = self.canvas
        return {"continuous": bool(c.continuous), "spread": bool(c.spread), "cover": bool(c.cover),
                "trim": bool(c.trim), "turn": int(c.turn) % 360, "across": int(c.across)}

    def usual_view_state(self) -> dict:
        """The layout of a document without its own: as the menu View last left it."""
        s = self.settings
        return {"continuous": s.value("continuous", "true") != "false",
                "spread": s.value("spread", "false") == "true", "cover": s.value("cover", "false") == "true",
                "trim": s.value("trim", "false") == "true", "turn": 0, "across": _across(s.value("across", 2))}

    def set_view_state(self, state: dict) -> None:
        """The pages laid out as STATE says (see view_state), the menu View with them; the settings for the
        next document are not changed."""
        c = self.canvas
        want = self.usual_view_state() | {k: v for k, v in state.items() if k in ("continuous", "spread", "cover",
                                                                              "trim", "turn", "across")}
        # Cada casilla del menú, puesta sin avisar: las funciones de abajo hacen el cambio, sin guardarlo
        for act, ticked in ((self.a_continuous, want["continuous"]), (self.a_page_by_page, not want["continuous"]),
                            (self.a_trim, want["trim"])):
            act.blockSignals(True)
            act.setChecked(bool(ticked))
            act.blockSignals(False)
        if bool(want["continuous"]) != c.continuous:
            self.set_continuous(bool(want["continuous"]), keep=False)
        across = _across(want.get("across", 2))
        if (bool(want["spread"]), bool(want["cover"]), across) != (c.spread, c.cover, c.across):
            self.set_spread(bool(want["spread"]), bool(want["cover"]), keep=False, across=across)
        if bool(want["trim"]) != c.trim:
            self.set_trim(bool(want["trim"]), keep=False)
        turn = int(want.get("turn") or 0) % 360
        if turn in (90, 180, 270) and turn != c.turn % 360:
            c.set_turn(turn)
            c.set_annotations(self.canvas_items(self.shown()), self.selected)
            self._show_turn()

    def _open_as_asked(self):
        """The document's own view on opening: its page, its zoom, and the thumbnails if it asks for them (not
        the bookmarks: their panel opens only when the user asks for it)."""
        try:
            kind, mode = self.doc.xref_get_key(self.doc.pdf_catalog(), "PageMode")
        except (RuntimeError, ValueError):
            kind, mode = "null", ""
        # (/UseOutlines no abre los marcadores: su panel se abre solo cuando el usuario lo pide, con F12)
        if kind == "name" and mode == "/UseThumbs":
            self.a_thumbs.setChecked(True)
        elif kind == "name" and mode == "/FullScreen" and self.ask_full_screen():
            QTimer.singleShot(0, self, self.present)  # (once the window shows the document)
        try:
            opening = self.pages_state().opening
        except Exception:  # (a document whose catalog can't be read as pikepdf reads it: shown at its start)
            self.show_page(0)
            return
        # A layout of two pages (TwoPageLeft, TwoColumnRight...): side by side; ...Right puts the first page alone.
        if opening.layout.startswith("Two"):
            self.set_spread(True, opening.layout.endswith("Right"), keep=False)
        zoom = opening.zoom or ""
        if zoom in ("Fit", "FitB"):
            self._fit("page")
        elif zoom in ("FitH", "FitBH"):
            self._fit("width")
        elif zoom.replace(".", "", 1).isdigit():
            self.canvas.set_zoom(float(zoom) / 100)
        page = (opening.page or 1) - 1
        self.go_place(max(0, min(page, self.count - 1)), remember=False)

    def ask_full_screen(self) -> bool:
        return QMessageBox.question(self, tr("Full screen"), tr("This document asks to be shown full screen, as a "
                                                                "presentation. Show it so?")) \
            == QMessageBox.StandardButton.Yes

    def follow_link(self, page: int, link: dict) -> bool:
        """Follow LINK (clicked on PAGE): to a place of the document, to another PDF, or (asked first) to a
        web or mail address. Links that start a program are not followed."""
        kind = link.get("kind")
        if kind == pymupdf.LINK_GOTO:
            to = link.get("to")
            self.go_place(link.get("page", 0), to.y if to is not None else None)
            return True
        if kind == pymupdf.LINK_NAMED:
            return self._follow_named(link)
        if kind == pymupdf.LINK_URI:
            return self.open_address(link.get("uri", ""))
        if kind == pymupdf.LINK_GOTOR:
            return self._follow_other_file(link)
        if kind == pymupdf.LINK_LAUNCH:
            self.status(tr("A link that starts a program is not followed"), error=True)
        return False

    def _follow_named(self, link: dict) -> bool:
        name = link.get("nameddest") or link.get("name") or ""
        step = NAMED_ACTIONS.get(name)
        if step is not None:  # (Next page, First page...)
            target = {"first": 0, "last": self.count - 1}.get(step, self.page + (step if isinstance(step, int) else 0))
            self.go_place(max(0, min(target, self.count - 1)))
            return True
        try:
            dest = self.doc.resolve_names().get(name)
        except (RuntimeError, ValueError, AttributeError):
            dest = None
        if not dest or dest.get("page", -1) < 0:
            self.status(tr("The place {name} is not in the document", name=name), error=True)
            return False
        to = dest.get("to")
        self.go_place(dest["page"], to[1] if isinstance(to, (tuple, list)) and len(to) > 1 else None)
        return True

    def _follow_other_file(self, link: dict) -> bool:
        """A link to another PDF: opened in a window of its own, at the page it says."""
        name = link.get("file", "")
        # Un PDF de otra máquina (\\host\share, //host/...) no se busca: en Windows, solo mirarlo ya
        # conectaría con ella. Se rechaza antes de tocar el disco.
        if name and remote_path(name):
            self.status(tr("A link to a file on another computer is not followed: {file}", file=name), error=True)
            return False
        base = self.path.parent if self.path is not None else Path.cwd()
        path = (base / name).resolve() if name else None
        if path is None or not path.is_file():
            self.status(tr("{file} is not there", file=name or "?"), error=True)
            return False
        # (el otro PDF, en una pestaña nueva: este queda abierto)
        win = self.open_made(path)
        if win is None:
            return False
        page = link.get("page", -1)
        if page is not None and page >= 0:
            win.go_place(page)
        return True

    def open_address(self, uri: str) -> bool:
        """A web or mail address, opened by the desktop's program for it, once the user says so. Any other
        kind of address (a file, a program's own) is always asked, with a warning; a file of another
        computer is not opened."""
        from ..core.runnable import runs_by_mode
        from .appearance import value

        if not uri:
            return False
        url = QUrl(uri)
        scheme = url.scheme().lower()
        if scheme == "file":
            # A file of another computer (file://host/share, or a UNC path): refused, as in other-file links.
            if remote_path(uri):
                self.status(tr("A link to a file on another computer is not followed: {file}", file=uri), error=True)
                return False
            # Una dirección file: que lleva a un programa (o un guion) lo pondría en marcha: no se abre
            local = (url.path() if url.host() else url.toLocalFile()) or uri
            if self.refused_to_run(local, can_save=False) is not None:
                return False
            # (un archivo sin extensión con permiso de ejecución también correría)
            if runs_by_mode(local):
                self.ask_save_runnable(Path(local).name, False)
                return False
        if scheme in WEB_SCHEMES:
            if value("ask_links"):  # (Settings > Documents)
                answer = QMessageBox.question(self, tr("Open the address"),
                                              tr("Open this address, outside py-pdftools?") + "\n\n" + uri)
                if answer != QMessageBox.StandardButton.Yes:
                    return False
        else:
            # Otras direcciones las abre el programa que el sistema tenga para ellas: siempre se pregunta.
            box = QMessageBox(QMessageBox.Icon.Warning, tr("Open the address"),
                              tr("This is not a web or mail address: it would be opened by the program of this "
                                 "computer that handles it, which could do anything. Open it only if you trust "
                                 "the document.") + "\n\n" + uri,
                              QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
            box.setTextFormat(Qt.TextFormat.PlainText)  # (the address is the document's: never HTML)
            box.setDefaultButton(QMessageBox.StandardButton.No)
            if box.exec() != QMessageBox.StandardButton.Yes:
                return False
        return QDesktopServices.openUrl(url)
