"""Páginas > Otro PDF encima o debajo: el archivo, si va encima o debajo, cómo se reparten sus páginas (página
por página, la primera en todas, un membrete) y si se ajustan a la página o van a su tamaño (pages/overlay.py)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit,
    QPushButton, QRadioButton, QVBoxLayout,
)

from ..core.interface import tr
from ..pages.overlay import MAPPINGS
from .remember import remember


class OverlayDialog(QDialog):
    def __init__(self, folder: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Another PDF over or under the pages"))
        self.folder = folder
        self.file = QLineEdit()
        self.file.setPlaceholderText(tr("The PDF whose pages go on these"))
        self.file.textChanged.connect(self._enable)
        browse = QPushButton(tr("Choose…"))
        browse.clicked.connect(self._choose)
        row = QHBoxLayout()
        row.addWidget(self.file, 1)
        row.addWidget(browse)
        self.over = QRadioButton(tr("Over the pages (a stamp, a form filled in)"))
        self.under = QRadioButton(tr("Under the pages (a letterhead, a background)"))
        self.under.setChecked(True)
        self.mapping = QComboBox()
        for key, name in MAPPINGS.items():
            self.mapping.addItem(tr(name), key)
        self.fit = QCheckBox(tr("Scaled to fit each page"))
        self.fit.setToolTip(tr("Unticked, at its own size, from the top left corner of the page"))
        self.fit.setChecked(True)
        form = QFormLayout()
        form.addRow(tr("PDF:"), row)
        form.addRow(tr("Where:"), self.over)
        form.addRow("", self.under)
        form.addRow(tr("Its pages:"), self.mapping)
        form.addRow("", self.fit)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.b_ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(buttons)
        self._enable()
        remember(self, "overlay", buttons)  # (las elecciones de la última vez: remember.py)

    def _choose(self, *_):
        name, _ = QFileDialog.getOpenFileName(self, tr("The PDF to put over or under"), self.folder,
                                              tr("PDF files (*.pdf)"))
        if name:
            self.file.setText(name)

    def _enable(self, *_):
        self.b_ok.setEnabled(Path(self.file.text().strip()).is_file())

    def options(self) -> dict:
        return {"other": Path(self.file.text().strip()), "under": self.under.isChecked(),
                "mapping": self.mapping.currentData(), "fit": self.fit.isChecked()}
