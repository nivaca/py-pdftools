"""Las cuatro esquinas de la página en una foto, puestas a mano: la foto, con un marco de cuatro puntos que se
arrastran (al principio, donde se hallaron solas: pages/perspective.py), como «Set Corners» en PDF4QT."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QGraphicsEllipseItem, QGraphicsItem, QGraphicsPixmapItem,
    QGraphicsPolygonItem, QGraphicsScene, QGraphicsView, QLabel, QPushButton, QVBoxLayout,
)

from ..core.interface import tr
from ..pages import perspective

HANDLE = 9  # pixels of the screen: the radius of each corner's handle


class Handle(QGraphicsEllipseItem):
    """A corner that can be dragged; it tells the dialog when it moves."""

    def __init__(self, dialog, x: float, y: float):
        super().__init__(-HANDLE, -HANDLE, 2 * HANDLE, 2 * HANDLE)
        self.dialog = dialog
        self.setPos(x, y)
        self.setBrush(QBrush(QColor(255, 140, 0, 160)))
        self.setPen(QPen(QColor(255, 255, 255), 2))
        # (del mismo tamaño en la pantalla, se acerque o no la foto)
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable |
                      QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations |
                      QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.setZValue(2)

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.dialog.moved()
        return super().itemChange(change, value)


class CornersDialog(QDialog):
    """The corners of the page in the photo at PATH (CORNERS if given; else found, or the photo's own)."""

    def __init__(self, path: Path, corners=None, parent=None):
        super().__init__(parent)
        from PIL import Image

        self.setWindowTitle(tr("The corners of the page: {name}", name=path.name))
        self.resize(900, 760)
        image = Image.open(path)
        self.size = image.size
        found = corners or perspective.find_corners(image)
        w, h = self.size
        self.found = found is not None
        start = found or ((w * 0.05, h * 0.05), (w * 0.95, h * 0.05), (w * 0.95, h * 0.95), (w * 0.05, h * 0.95))
        self.scene = QGraphicsScene(self)
        self.scene.addItem(QGraphicsPixmapItem(QPixmap(str(path))))
        self.frame = QGraphicsPolygonItem()
        pen = QPen(QColor(255, 140, 0), 2)
        pen.setCosmetic(True)
        self.frame.setPen(pen)
        self.frame.setBrush(QBrush(QColor(255, 140, 0, 40)))
        self.frame.setZValue(1)
        self.scene.addItem(self.frame)
        self.handles = [Handle(self, x, y) for x, y in start]
        for handle in self.handles:
            self.scene.addItem(handle)
        self.view = QGraphicsView(self.scene)
        self.view.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.note = QLabel(tr("Drag the four corners to those of the page; the photo is then flattened to a "
                              "rectangle.") if self.found else
                           tr("No page was found in the photo: drag the four corners to those of the page."))
        self.note.setWordWrap(True)
        self.again = QPushButton(tr("Find them again"))
        self.again.clicked.connect(lambda: self.place(perspective.find_corners(Image.open(path))))
        self.following = QCheckBox(tr("Use these corners for the next pictures too"))
        self.following.setToolTip(tr("For a series taken from the same place, as on a stand: the pictures after "
                                     "this one that have no corners of their own"))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.addButton(self.again, QDialogButtonBox.ButtonRole.ResetRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        lay = QVBoxLayout(self)
        lay.addWidget(self.note)
        lay.addWidget(self.view, 1)
        lay.addWidget(self.following)
        lay.addWidget(buttons)
        self.moved()

    def showEvent(self, event):
        super().showEvent(event)
        self.view.fitInView(self.scene.itemsBoundingRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.view.fitInView(self.scene.itemsBoundingRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def place(self, corners):
        if corners is None:
            return
        for handle, (x, y) in zip(self.handles, corners):
            handle.setPos(x, y)

    def moved(self):
        """A corner moved: the frame drawn again; OK only if the corners make a page."""
        if not hasattr(self, "frame") or len(getattr(self, "handles", [])) < 4:
            return
        self.frame.setPolygon(QPolygonF([QPointF(h.pos()) for h in self.handles]))
        if hasattr(self, "ok"):
            self.ok.setEnabled(perspective.convex(self.corners()))

    def corners(self) -> perspective.Corners:
        """The corners as they are now (upper left, upper right, lower right, lower left), inside the photo."""
        w, h = self.size
        return tuple((min(max(p.pos().x(), 0), w), min(max(p.pos().y(), 0), h)) for p in self.handles)
