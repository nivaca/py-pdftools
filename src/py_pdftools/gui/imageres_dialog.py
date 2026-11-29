"""Herramientas > Imágenes y su resolución: las imágenes del documento en una tabla (página, píxeles, puntos por
pulgada tal como están puestas, color), las que quedan por debajo de un valor en rojo; un doble clic lleva a la
página (core/imageres.py)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFormLayout, QLabel, QSpinBox, QTableWidget, QTableWidgetItem,
    QVBoxLayout,
)

from ..core import imageres
from ..core.interface import ntr, tr

LOW_COLOUR = QColor(200, 40, 40)


class ImageResolutions(QDialog):
    """The pictures of DOC; GO(page, rect) is called on a double click."""

    def __init__(self, doc, go, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Pictures and their resolution"))
        self.go = go
        self.found = imageres.pictures(doc)
        self.below = QSpinBox()
        self.below.setRange(1, 2400)
        self.below.setValue(imageres.LOW)
        self.below.setSuffix(" dpi")
        self.below.setToolTip(tr("Pictures placed at less than this are marked: 300 is the usual for print"))
        self.below.valueChanged.connect(self._mark)
        self.table = QTableWidget(len(self.found), 4)
        self.table.setHorizontalHeaderLabels([tr("Page"), tr("Pixels"), tr("Resolution"), tr("Colour")])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        for row, p in enumerate(self.found):
            for col, value in enumerate((str(p.page + 1), f"{p.width} × {p.height}", f"{p.dpi:.0f} dpi",
                                         tr(p.colour) if p.colour == "grey" else p.colour)):
                item = QTableWidgetItem(value)
                if col != 3:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, col, item)
        self.table.resizeColumnsToContents()
        self.table.cellDoubleClicked.connect(lambda row, _col: self.go(self.found[row].page, self.found[row].rect))
        self.summary = QLabel()
        form = QFormLayout()
        form.addRow(tr("Mark those below:"), self.below)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.table)
        lay.addWidget(self.summary)
        lay.addWidget(buttons)
        self.resize(520, 480)
        self._mark()

    def low(self) -> list[imageres.Picture]:
        return [p for p in self.found if p.dpi < self.below.value()]

    def _mark(self):
        """Those below the value in red (and the count said)."""
        for row, p in enumerate(self.found):
            brush = QBrush(LOW_COLOUR) if p.dpi < self.below.value() else QBrush()
            for col in range(4):
                self.table.item(row, col).setForeground(brush)
        low = len(self.low())
        self.summary.setText(ntr("{count} picture", "{count} pictures", len(self.found)) + "; "
                             + ntr("{count} below the resolution chosen", "{count} below the resolution chosen", low)
                             if self.found else tr("The document has no pictures."))
