"""Páginas > Recortar las páginas: cómo (cada una a lo impreso, todas a una caja, a unos márgenes, a la zona
enmarcada, o enteras otra vez), con qué margen alrededor de lo impreso y en qué páginas (pages/crop.py)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGridLayout, QLabel, QRadioButton,
    QVBoxLayout, QWidget,
)

from ..core.interface import ntr, tr

HOWS = ("each", "combined", "margins", "area", "reset")


class CropDialog(QDialog):
    def __init__(self, chosen: int = 0, area: bool = False, parent=None):
        """CHOSEN: how many pages are chosen (0: none, so all); AREA: an area was framed, to crop to."""
        super().__init__(parent)
        self.setWindowTitle(tr("Crop the pages"))
        self.how = QButtonGroup(self)
        texts = {"each": tr("Each page to its content"),
                 "combined": tr("All to one box around their content (the text stays in place from page to page)"),
                 "margins": tr("Take off these margins:"),
                 "area": tr("To the area framed, on every page"),
                 "reset": tr("Not cropped: the whole pages again")}
        lay = QVBoxLayout(self)
        self.buttons: dict[str, QRadioButton] = {}
        for i, key in enumerate(HOWS):
            b = QRadioButton(texts[key])
            self.how.addButton(b, i)
            self.buttons[key] = b
            lay.addWidget(b)
            if key == "margins":
                lay.addWidget(self._margins())
        self.buttons["area"].setEnabled(area)
        self.buttons["area" if area else "combined"].setChecked(True)
        form = QFormLayout()
        self.pad = QDoubleSpinBox(minimum=0, maximum=50, decimals=1, suffix=" mm", value=3)
        self.pad.setToolTip(tr("Room left around what is printed"))
        form.addRow(tr("Margin around the content:"), self.pad)
        self.only_chosen = QRadioButton(ntr("The page chosen", "The {count} pages chosen", chosen))
        self.all_pages = QRadioButton(tr("All the pages"))
        group = QButtonGroup(self)
        group.addButton(self.only_chosen)
        group.addButton(self.all_pages)
        (self.only_chosen if chosen else self.all_pages).setChecked(True)
        self.only_chosen.setEnabled(bool(chosen))
        form.addRow(tr("Pages:"), self.all_pages)
        form.addRow("", self.only_chosen)
        lay.addLayout(form)
        note = QLabel(tr("What is cropped away is only hidden: it stays in the file, and its text can be copied."))
        note.setWordWrap(True)
        note.setStyleSheet("color: palette(placeholder-text);")
        lay.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.how.idToggled.connect(self._enable)
        self._enable()

    def _margins(self) -> QWidget:
        box = QWidget()
        grid = QGridLayout(box)
        grid.setContentsMargins(24, 0, 0, 0)
        self.margins = {}
        for i, (key, name) in enumerate((("top", tr("Top:")), ("bottom", tr("Bottom:")), ("left", tr("Left:")),
                                         ("right", tr("Right:")))):
            spin = QDoubleSpinBox(minimum=0, maximum=500, decimals=1, suffix=" mm", value=10)
            self.margins[key] = spin
            grid.addWidget(QLabel(name), i // 2, (i % 2) * 2)
            grid.addWidget(spin, i // 2, (i % 2) * 2 + 1)
        return box

    def _enable(self, *_):
        how = self.chosen_how()
        for spin in self.margins.values():
            spin.setEnabled(how == "margins")
        self.pad.setEnabled(how in ("each", "combined"))

    def chosen_how(self) -> str:
        return HOWS[max(0, self.how.checkedId())]

    def options(self) -> dict:
        return {"how": self.chosen_how(), "pad": self.pad.value(), "chosen": self.only_chosen.isChecked(),
                **{k: s.value() for k, s in self.margins.items()}}
