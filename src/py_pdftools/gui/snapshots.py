"""Las instantáneas, como las de Skim: una ventana pequeña que muestra una zona de una página (un poema, el pasaje
original, una nota, un mapa) mientras se lee otra parte del documento. Se toman con la herramienta Imagen de una
zona; cada una se dibuja a la medida de su ventana, se queda sobre la ventana principal, y un doble clic lleva a
su lugar. Se guardan con el documento (en la configuración, por la ruta del archivo) y vuelven al abrirlo."""

from __future__ import annotations

import json

import pymupdf
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..core.interface import tr

KEPT = 200  # (documents whose snapshots are remembered)
MAX_SIZE = 520  # pixels: the longer side of a new snapshot's window


class Snapshot(QWidget):
    """A window with AREA (x0 y0 x1 y1, as the page is shown) of page PAGE of WINDOW's document, drawn to fit."""

    def __init__(self, window, page: int, area: tuple, geometry: QRect | None = None):
        super().__init__(window, Qt.WindowType.Tool)
        self.window_ = window
        self.page, self.area = page, tuple(area)
        label = window.label_of(page) if hasattr(window, "label_of") else str(page + 1)
        self.setWindowTitle(tr("Snapshot, page {page}", page=label))
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.picture.setToolTip(tr("Double-click to go to this place in the document"))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.picture)
        if geometry is not None and geometry.isValid():
            self.setGeometry(geometry)
        else:
            w, h = area[2] - area[0], area[3] - area[1]
            scale = MAX_SIZE / max(w, h, 1)
            self.resize(max(160, round(w * scale)), max(100, round(h * scale)))
        self.draw()

    def draw(self):
        """The area drawn again, at the size of the window (with the document as it is now)."""
        from .canvas import page_image

        doc = self.window_.doc
        if doc is None or not 0 <= self.page < doc.page_count:
            self.picture.setText(tr("The page is no longer there"))
            return
        area = pymupdf.Rect(self.area) & doc[self.page].rect
        if area.is_empty:
            return
        ratio = self.devicePixelRatioF() or 1
        scale = min(self.width() / area.width, self.height() / area.height) * ratio
        image = page_image(doc[self.page], scale, clip=(area.x0, area.y0, area.x1, area.y1),
                           backend=getattr(self.window_.canvas, "backend", "mupdf"))
        pix = QPixmap.fromImage(image)
        pix.setDevicePixelRatio(ratio)
        self.picture.setPixmap(pix)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.draw()

    def mouseDoubleClickEvent(self, event):
        # (al lugar de la instantánea, en la ventana principal)
        self.window_.go_place(self.page, self.area[1])
        self.window_.raise_()
        self.window_.activateWindow()

    def closeEvent(self, event):
        super().closeEvent(event)
        if self in self.window_.snapshots:
            self.window_.snapshots.remove(self)
            self.window_.keep_snapshots()

    def as_saved(self) -> list:
        g = self.geometry()
        return [self.page, [round(v, 2) for v in self.area], [g.x(), g.y(), g.width(), g.height()]]


class SnapshotsMixin:
    """(Mixed into MainWindow: it uses its document, its settings and its file key.)"""

    def _init_snapshots(self):
        self.snapshots: list[Snapshot] = []

    def take_snapshot(self, page: int, area: tuple) -> Snapshot | None:
        """A snapshot of AREA of PAGE, shown, and kept with the document."""
        if self.doc is None:
            return None
        shot = Snapshot(self, page, area)
        self.snapshots.append(shot)
        shot.show()
        self.keep_snapshots()
        return shot

    def _all_snapshots(self) -> dict:
        try:
            found = json.loads(str(self.settings.value("snapshots", "{}")))
        except (ValueError, TypeError):
            return {}
        return found if isinstance(found, dict) else {}

    def keep_snapshots(self):
        """The snapshots of this document kept, to come back when it opens again (none: forgotten)."""
        if self.path is None:
            return
        found = self._all_snapshots()
        key = self._file_key(self.path)
        found.pop(key, None)
        if self.snapshots:
            found[key] = [s.as_saved() for s in self.snapshots]
        while len(found) > KEPT:
            found.pop(next(iter(found)))
        self.settings.setValue("snapshots", json.dumps(found))

    def close_snapshots(self, forget: bool = False):
        """The snapshots' windows closed (another document comes, or this one goes); FORGET: not kept either."""
        if not forget:
            self.keep_snapshots()
        shots, self.snapshots = self.snapshots, []
        for shot in shots:
            shot.close()
            shot.deleteLater()
        if forget:
            self.keep_snapshots()

    def restore_snapshots(self):
        """The snapshots this document had, shown again."""
        if self.path is None or self.doc is None:
            return
        for page, area, geometry in self._all_snapshots().get(self._file_key(self.path), []):
            if not 0 <= int(page) < self.count:
                continue
            shot = Snapshot(self, int(page), tuple(area), QRect(*geometry) if len(geometry) == 4 else None)
            self.snapshots.append(shot)
            shot.show()

    def redraw_snapshots(self):
        for shot in self.snapshots:
            shot.draw()
