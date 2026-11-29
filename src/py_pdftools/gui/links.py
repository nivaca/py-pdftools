"""The links of the pages (mixed into PageCanvas): those the document has, and the web and mail addresses
written in its text, found under the pointer. A click follows them with the tools Hand and Select text, a
Ctrl+click with Select; over one, the pointer is a hand and a tip says where it goes. The window follows
them (see MainWindow.follow_link). From the keyboard, as in Zathura and Sioyek, Follow a link by its letters
puts a few letters over each link in view; typing them follows it (Escape: none)."""

from __future__ import annotations

import itertools
import math
import re

import pymupdf
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPen
from PySide6.QtWidgets import QGraphicsItem, QGraphicsRectItem, QGraphicsSimpleTextItem

from ..core.interface import tr

# (a web address, or a mail address, in the text: as a word, with the punctuation around it left out)
ADDRESS = re.compile(r"(?:https?://|www\.)[^\s<>\"]+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.IGNORECASE)
FOLLOWED_BY = ("hand", "selecttext")  # (the tools that follow a link on a plain click; Select, on Ctrl+click)
HINT_LETTERS = "asdfghjklqwertyuiopzxcvbnm"  # (those of the hints, the middle row of the keyboard first)


def hint_labels(count: int, letters: str = HINT_LETTERS) -> list[str]:
    """COUNT labels, all of the same length (so that none is the start of another), as short as can be."""
    if count <= 0:
        return []
    size = max(1, math.ceil(math.log(count, len(letters)))) if count > 1 else 1
    return ["".join(p) for p in itertools.islice(itertools.product(letters, repeat=size), count)]


class LinksMixin:
    """(Mixed into PageCanvas: it uses its doc, page_words and word_texts.)"""

    def _init_links(self):
        self._links: dict[int, list] = {}  # page -> [(its rectangle as the page is shown, the link)]
        self._link_press = None  # (where a press on a link was, to follow it on the release)
        self._hints: dict | None = None  # (the letters over the links in view, while they are shown)

    def page_links(self, number: int) -> list:
        if number in self._links or self.doc is None:
            return self._links.get(number, [])
        page = self.doc[number]
        found = []
        for link in page.get_links():
            if link.get("kind") == pymupdf.LINK_NONE:
                continue
            r = pymupdf.Rect(link["from"]).normalize()  # (PyMuPDF lo da ya como la página se muestra)
            found.append(((r.x0, r.y0, r.x1, r.y1), link))
        # Las direcciones escritas en el texto, como enlaces: la palabra entera, sin la puntuación de alrededor.
        boxes, texts = self.page_words(number), self.word_texts(number)
        for (rect, *_), word in zip(boxes, texts, strict=False):
            m = ADDRESS.search(word[4])
            if not m:
                continue
            address = m.group(0).rstrip(".,;:)]}»”'")
            if "@" in address and not address.lower().startswith(("http", "www")):
                uri = "mailto:" + address
            else:
                uri = address if address.lower().startswith("http") else "https://" + address
            found.append((rect, {"kind": pymupdf.LINK_URI, "uri": uri, "in_text": True}))
        self._links[number] = found
        return found

    # ----------------------------------------------------------------- links by their letters, from the keyboard

    def links_in_view(self) -> list[tuple[int, tuple, dict]]:
        """(page, rectangle as shown, link) of each link at least partly in view, in reading order."""
        if self.doc is None:
            return []
        view = self.mapToScene(self.viewport().rect()).boundingRect()
        found = []
        for n, item in sorted(self.pages.items()):
            if not item.sceneBoundingRect().intersects(view):
                continue
            for rect, link in self.page_links(n):
                shown = item.mapRectToScene(QRectF(rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1]))
                if shown.intersects(view):
                    found.append((n, rect, link))
        # (de arriba abajo y de izquierda a derecha, página por página)
        found.sort(key=lambda f: (f[0], round(f[1][1]), f[1][0]))
        return found

    def show_hints(self) -> int:
        """Letters over each link in view (see hint_key); how many links there are."""
        self.hide_hints()
        found = self.links_in_view()
        if not found:
            return 0
        labels = {}
        items = []
        font = QFont()
        font.setBold(True)
        for label, (n, rect, link) in zip(hint_labels(len(found)), found, strict=True):
            page = self.pages[n]
            # Una etiqueta amarilla en la esquina del enlace, del mismo tamaño en la pantalla con cualquier zoom
            box = QGraphicsRectItem(page)
            box.setPos(QPointF(rect[0], rect[1]))
            box.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
            box.setBrush(QBrush(QColor(255, 220, 60)))
            box.setPen(QPen(QColor(120, 90, 0)))
            box.setZValue(20)
            text = QGraphicsSimpleTextItem(label.upper(), box)
            text.setFont(font)
            text.setBrush(QBrush(QColor(20, 20, 20)))
            r = text.boundingRect()
            box.setRect(QRectF(-2, -1, r.width() + 4, r.height() + 2))
            labels[label] = (n, link)
            items.append((label, box))
        self._hints = {"labels": labels, "items": items, "typed": ""}
        self.setFocus(Qt.FocusReason.ShortcutFocusReason)
        return len(found)

    def hide_hints(self) -> None:
        if self._hints is None:
            return
        for _label, box in self._hints["items"]:
            if box.scene() is not None:
                box.scene().removeItem(box)
        self._hints = None

    def hint_key(self, event) -> bool:
        """A key while the letters show: a letter narrows them, and the last one follows its link; Backspace
        takes the last letter back; Escape, or a letter of none, takes them away. Whether it was the hints'."""
        hints = self._hints
        if hints is None:
            return False
        key, text = event.key(), event.text().lower()
        if key == Qt.Key.Key_Escape:
            self.hide_hints()
            return True
        if key == Qt.Key.Key_Backspace:
            hints["typed"] = hints["typed"][:-1]
        elif text and text in HINT_LETTERS:
            hints["typed"] += text
        else:
            self.hide_hints()  # (otra tecla: las letras se van, y la tecla hace lo suyo)
            return False
        typed = hints["typed"]
        if typed in hints["labels"]:
            page, link = hints["labels"][typed]
            self.hide_hints()
            self.link_clicked.emit(page, link)
            return True
        left = [box for label, box in hints["items"] if label.startswith(typed)]
        if not left:
            self.hide_hints()
            return True
        for label, box in hints["items"]:
            box.setVisible(label.startswith(typed))
        return True

    def link_at(self, number: int, point: QPointF) -> dict | None:
        """The link at POINT of page NUMBER (the document's before the addresses of the text)."""
        found = self.link_box_at(number, point)
        return found[1] if found is not None else None

    def link_box_at(self, number: int, point: QPointF) -> tuple[tuple, dict] | None:
        """(its rectangle, the link) at POINT of page NUMBER."""
        for rect, link in self.page_links(number):
            x0, y0, x1, y1 = rect
            if x0 <= point.x() <= x1 and y0 <= point.y() <= y1:
                return rect, link
        return None

    def link_target(self, link: dict) -> str:
        """Where LINK goes, said for a tip."""
        kind = link.get("kind")
        if kind == pymupdf.LINK_GOTO:
            return tr("Go to page {page}", page=link.get("page", 0) + 1)
        if kind == pymupdf.LINK_URI:
            return link.get("uri", "")
        if kind == pymupdf.LINK_GOTOR:
            return tr("Open {file}", file=link.get("file", "")) + (
                f" ({tr('page {page}', page=link['page'] + 1)})" if link.get("page", -1) >= 0 else "")
        if kind == pymupdf.LINK_NAMED:
            return link.get("nameddest") or link.get("name") or tr("A place in the document")
        if kind == pymupdf.LINK_LAUNCH:
            return tr("Starts a program (not followed)")
        return ""
