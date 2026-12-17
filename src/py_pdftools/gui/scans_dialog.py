"""Páginas > Limpiar las páginas escaneadas… (pages/scans.py): qué hacer y con qué páginas."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel, QRadioButton, QVBoxLayout,
)

from ..core.interface import ntr, tr
from ..pages import scans


class ScansDialog(QDialog):
    """The options of the cleaning; CHOSEN: how many pages are chosen (0: none, only all of them)."""

    def __init__(self, chosen: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Clean scanned pages"))
        self.straighten = QCheckBox(tr("Straighten small tilts (up to 5°)"))
        self.straighten.setChecked(True)
        self.crop = QCheckBox(tr("Crop to the text, leaving a margin of"))
        self.crop.setChecked(True)
        self.margin = QDoubleSpinBox(minimum=0, maximum=50, decimals=1, suffix=" mm")
        self.margin.setValue(scans.Options().margin)
        self.crop.toggled.connect(self.margin.setEnabled)
        self.split = QCheckBox(tr("Split two-page spreads at the gutter"))
        self.split.setToolTip(tr("A page wider than tall becomes two, cut where the spine is; both share its "
                                 "content, so the file hardly grows"))
        self.even = QCheckBox(tr("Make the background even (white paper, no shadow at the spine)"))
        self.even.setToolTip(tr("The light of the paper is found in each part of the page and divided out: a grey "
                                "photocopy, the shadow of the spine or of a hand turn white. The pictures are "
                                "written again (a JPEG stays a JPEG)"))
        self.specks = QCheckBox(tr("Remove specks too"))
        self.even.toggled.connect(self.specks.setEnabled)
        self.specks.setEnabled(False)
        note = QLabel(tr("Straightening, cropping and splitting change no picture: the page is turned, cropped and "
                         "cut as a whole. Each page is measured at 100 dpi."))
        note.setWordWrap(True)
        note.setEnabled(False)
        self.all_pages = QRadioButton(tr("All the pages"))
        self.only_chosen = QRadioButton(ntr("The page chosen", "The {count} pages chosen", chosen))
        self.only_chosen.setEnabled(chosen > 0)
        (self.only_chosen if chosen else self.all_pages).setChecked(True)
        form = QFormLayout()
        form.addRow(self.straighten)
        form.addRow(self.crop, self.margin)
        form.addRow(self.split)
        form.addRow(self.even)
        form.addRow("    ", self.specks)
        form.addRow(tr("Pages:"), self.all_pages)
        form.addRow("", self.only_chosen)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(note)
        lay.addWidget(buttons)
        # (las elecciones de la última vez, menos qué páginas: remember.py)
        from .remember import remember

        remember(self, "clean_scans", buttons, skip=(self.all_pages, self.only_chosen))
        self.margin.setEnabled(self.crop.isChecked())
        self.specks.setEnabled(self.even.isChecked())

    def options(self) -> tuple[scans.Options, bool]:
        """The options, and whether only the pages chosen."""
        return (scans.Options(self.straighten.isChecked(), self.crop.isChecked(), self.margin.value(),
                              self.split.isChecked(), self.even.isChecked(),
                              self.even.isChecked() and self.specks.isChecked()), self.only_chosen.isChecked())
