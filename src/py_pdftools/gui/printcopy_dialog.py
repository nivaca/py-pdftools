"""Archivo > Guardar una copia > Para imprimir: qué cambiar en la copia (pages/printcopy.py)."""

from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QHBoxLayout, QVBoxLayout

from ..core.interface import tr
from ..pages.printcopy import Options
from .remember import remember


class PrintCopyDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("A copy for printing"))
        self.boxes = QCheckBox(tr("The page boxes drawn (paper, bleed, trim, art)"))
        self.draft = QCheckBox(tr("A draft: each picture a box with a cross"))
        self.thin = QCheckBox(tr("Thin lines at least:"))
        self.width = QDoubleSpinBox()
        self.width.setRange(0.1, 5)
        self.width.setSingleStep(0.1)
        self.width.setValue(0.5)
        self.width.setSuffix(" pt")
        self.width.setEnabled(False)
        self.thin.toggled.connect(self.width.setEnabled)
        self.black_text = QCheckBox(tr("All the text in black"))
        self.black_text.setToolTip(tr("Grey or coloured text printed dark on a black and white printer"))
        self.black_lines = QCheckBox(tr("All the lines in black"))
        row = QHBoxLayout()
        row.addWidget(self.thin)
        row.addWidget(self.width)
        row.addStretch(1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        for w in (self.boxes, self.draft):
            lay.addWidget(w)
        lay.addLayout(row)
        for w in (self.black_text, self.black_lines):
            lay.addWidget(w)
        lay.addWidget(buttons)
        remember(self, "printcopy", buttons)  # (las elecciones de la última vez: remember.py)

    def options(self) -> Options:
        return Options(self.boxes.isChecked(), self.draft.isChecked(),
                       self.width.value() if self.thin.isChecked() else 0.0, self.black_text.isChecked(),
                       self.black_lines.isChecked())
