"""Los enlaces y las imágenes de las páginas, enmarcados (Ver > Disposición de página), como HighlightLinks y
HighlightImages de Okular: un marco azul de trazos alrededor de cada enlace (también de las direcciones escritas en
el texto) y uno verde alrededor de cada imagen; y, como highlightFormFields de SumatraPDF, uno naranja alrededor de
cada campo de formulario, que muchos formularios dibujan como una línea o no dibujan; y, como las cajas de página de
SumatraPDF, las cajas que la página declara (la del papel si difiere de la visible, la de sangrado, la de corte y
la de arte), cada una de un color. Se dibujan solo en las páginas que llegan a la vista, cada una una
vez, como los resaltados de Buscar."""

from __future__ import annotations

import pymupdf
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QGraphicsRectItem

LINK_COLOUR = QColor(30, 110, 230)
IMAGE_COLOUR = QColor(30, 160, 60)
FIELD_COLOUR = QColor(235, 130, 20)
# Las cajas de la página, cada una de un color (las mismas en la copia que las dibuja: pages/drawboxes.py)
BOX_COLOURS = {"MediaBox": QColor(120, 120, 120), "BleedBox": QColor(210, 40, 160), "TrimBox": QColor(20, 170, 190),
               "ArtBox": QColor(150, 130, 20)}


class BoxesMixin:
    """(Mixed into PageCanvas: it uses its doc, pages, page_links and visible_pages.)"""

    def _init_boxes(self):
        self.box_links = False
        self.box_images = False
        self.box_fields = False
        self.box_pages = False
        self._boxes_drawn: set[int] = set()

    def set_boxes(self, links: bool | None = None, images: bool | None = None, fields: bool | None = None,
                  pages: bool | None = None):
        """Which are framed; the frames drawn again on the pages in view."""
        if links is not None:
            self.box_links = links
        if images is not None:
            self.box_images = images
        if fields is not None:
            self.box_fields = fields
        if pages is not None:
            self.box_pages = pages
        for n in list(self._boxes_drawn):
            item = self.pages.get(n)
            if item is not None:
                for child in list(item.childItems()):
                    if child.data(0) == "box":
                        child.scene().removeItem(child)
        self._boxes_drawn = set()
        self.more_boxes()

    def image_boxes(self, number: int) -> list[tuple]:
        """The boxes of the pictures of page NUMBER, as it is shown."""
        if self.doc is None:
            return []
        page = self.doc[number]
        try:
            infos = page.get_image_info()
        except (RuntimeError, ValueError):
            return []
        turn = page.rotation_matrix
        out = []
        for info in infos:
            r = (pymupdf.Rect(info["bbox"]) * turn).normalize()
            if not r.is_empty:
                out.append((r.x0, r.y0, r.x1, r.y1))
        return out

    def field_boxes(self, number: int) -> list[tuple]:
        """The boxes of the form fields of page NUMBER, as it is shown."""
        if self.doc is None or not self.doc.is_form_pdf:
            return []
        page = self.doc[number]
        turn = page.rotation_matrix
        out = []
        try:
            for widget in page.widgets() or []:
                r = (pymupdf.Rect(widget.rect) * turn).normalize()
                if not r.is_empty:
                    out.append((r.x0, r.y0, r.x1, r.y1))
        except (RuntimeError, ValueError):
            return []
        return out

    def page_boxes(self, number: int) -> list[tuple]:
        """The boxes page NUMBER declares, as it is shown: (name, rect); the media box only if it differs from the
        crop box (the page shown is the crop box)."""
        if self.doc is None:
            return []
        page = self.doc[number]
        out = []
        crop = page.cropbox
        for name in BOX_COLOURS:
            if name != "MediaBox" and self.doc.xref_get_key(page.xref, name)[0] == "null":
                continue
            box = {"MediaBox": page.mediabox, "BleedBox": page.bleedbox, "TrimBox": page.trimbox,
                   "ArtBox": page.artbox}[name]
            if name == "MediaBox" and max(abs(a - b) for a, b in zip(box, crop)) < 0.5:
                continue  # (the paper is what shows: nothing to frame)
            # (de las coordenadas de la página, que cuentan desde la caja del papel, a las de lo que se ve)
            r = (pymupdf.Rect(box.x0 - crop.x0, box.y0 - crop.y0, box.x1 - crop.x0, box.y1 - crop.y0)
                 * page.rotation_matrix).normalize()
            out.append((name, (r.x0, r.y0, r.x1, r.y1)))
        return out

    def more_boxes(self):
        """The frames of the pages that came into view (each page once, until the next layout)."""
        if not (self.box_links or self.box_images or self.box_fields or self.box_pages) or self.doc is None \
                or not self.pages:
            return
        for n in self.visible_pages():
            if n in self._boxes_drawn or n not in self.pages:
                continue
            self._boxes_drawn.add(n)
            page = self.pages[n]
            boxes = []
            if self.box_links:
                boxes += [(rect, LINK_COLOUR, Qt.PenStyle.DashLine) for rect, _link in self.page_links(n)]
            if self.box_images:
                boxes += [(rect, IMAGE_COLOUR, Qt.PenStyle.SolidLine) for rect in self.image_boxes(n)]
            if self.box_fields:
                boxes += [(rect, FIELD_COLOUR, Qt.PenStyle.SolidLine) for rect in self.field_boxes(n)]
            if self.box_pages:
                boxes += [(rect, BOX_COLOURS[name], Qt.PenStyle.DotLine) for name, rect in self.page_boxes(n)]
            for (x0, y0, x1, y1), colour, style in boxes:
                item = QGraphicsRectItem(QRectF(x0, y0, x1 - x0, y1 - y0), page)
                pen = QPen(colour, 1.5, style)
                pen.setCosmetic(True)
                item.setPen(pen)
                item.setZValue(2)
                item.setData(0, "box")
                item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
