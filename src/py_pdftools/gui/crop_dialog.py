"""Páginas > Recortar las páginas: cómo (cada una a lo impreso, todas a una caja, a unos márgenes, a la zona
enmarcada, o enteras otra vez), con qué margen alrededor de lo impreso y en qué páginas (pages/crop.py)."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel,
    QRadioButton, QVBoxLayout, QWidget,
)

from ..core.interface import ntr, tr
from .remember import remember

HOWS = ("each", "combined", "margins", "area", "reset")
MEASURED = 60  # pages: more than these, the preview of one box for all measures only the page shown


class CropDialog(QDialog):
    def __init__(self, chosen: int = 0, area: bool = False, parent=None, preview: dict | None = None):
        """CHOSEN: how many pages are chosen (0: none, so all); AREA: an area was framed, to crop to. PREVIEW:
        {doc, page, pages, area}, to show the page in view cropped as the choices say (none without it)."""
        super().__init__(parent)
        self.preview_of = preview
        self._ink: dict = {}  # (lo impreso de cada página, hallado una vez: el margen se añade luego)
        self.setWindowTitle(tr("Crop the pages"))
        self.how = QButtonGroup(self)
        texts = {"each": tr("Each page to its content"),
                 "combined": tr("All to one box around their content (the text stays in place from page to page)"),
                 "margins": tr("Take off these margins:"),
                 "area": tr("To the area framed, on every page"),
                 "reset": tr("Not cropped: the whole pages again")}
        lay = QVBoxLayout()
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
        # Quitar lo de fuera, como «mutool trim»: no tiene vuelta atrás una vez guardado
        self.remove = QCheckBox(tr("Remove what is outside, for good"))
        self.remove.setToolTip(tr("Without it, what is cropped away is only hidden: it stays in the file, and its "
                                  "text can be copied. With it, it is taken out of the pages (Undo brings it back "
                                  "until the document is saved)"))
        lay.addWidget(self.remove)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: palette(placeholder-text);")
        lay.addWidget(self.note)
        self.remove.toggled.connect(self._enable)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.preview = None
        if preview is None:
            self.setLayout(lay)
        else:
            # La página a la derecha, recortada como se elige; arrastrar un borde de la caja pasa a «estos márgenes»
            from .pagepreview import PagePreview, page_picture

            outer = QHBoxLayout(self)
            outer.addLayout(lay, 1)
            self.preview = PagePreview()
            page = preview["doc"][preview["page"]]
            self.preview.set_page(page_picture(page), (page.rect.width, page.rect.height))
            self.preview.editable = True
            self.preview.box_dragged.connect(self._dragged)
            outer.addWidget(self.preview)
            self._later = QTimer(self, singleShot=True, interval=120)  # (los cambios seguidos, una vez)
            self._later.timeout.connect(self._show_box)
            for spin in (self.pad, *self.margins.values()):
                spin.valueChanged.connect(self._later.start)
            self.how.idToggled.connect(self._later.start)
            self.only_chosen.toggled.connect(self._later.start)
        self.how.idToggled.connect(self._enable)
        self._enable()
        # (las elecciones de la última vez, salvo qué páginas: eso depende de la elección de ahora)
        remember(self, "crop", buttons, skip=(self.only_chosen, self.all_pages))
        if self.preview is not None:
            self._show_box()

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
        self.remove.setEnabled(how != "reset")
        removing = self.remove.isChecked() and how != "reset"
        self.note.setText(tr("What lies outside is taken out of the pages: nothing of it stays in the file.")
                          if removing else
                          tr("What is cropped away is only hidden: it stays in the file, and its text can be "
                             "copied."))

    # ----------------------------------------------------------------- the preview

    def _pages(self) -> list[int]:
        info = self.preview_of
        return info["pages"] if self.only_chosen.isChecked() and info["pages"] else list(range(len(info["doc"])))

    def _ink_of(self, n: int):
        from ..pages import crop

        if n not in self._ink:
            self._ink[n] = crop.ink_box(self.preview_of["doc"][n])
        return self._ink[n]

    def preview_box(self) -> tuple[tuple | None, str]:
        """The box of the page shown, as the choices say (None: not cropped), and a note on the preview."""
        from ..pages import crop

        info = self.preview_of
        doc, n, how = info["doc"], info["page"], self.chosen_how()
        page, pad = doc[n], self.pad.value() * crop.MM
        note = tr("Page {number}", number=n + 1)
        if how == "each":
            ink = self._ink_of(n)
            return (crop.grown(ink, pad, page) if ink else None), note
        if how == "combined":
            pages = self._pages()
            size = (round(page.rect.width), round(page.rect.height))
            if len(pages) > MEASURED:
                pages = [n]  # (medir cientos de páginas tarda: Aceptar las mide todas)
                note = tr("Page {number}: its own content only (OK measures all the pages)", number=n + 1)
            inks = [self._ink_of(k) for k in pages
                    if (round(doc[k].rect.width), round(doc[k].rect.height)) == size]
            inks = [b for b in inks if b]
            if not inks:
                return None, note
            box = (min(b[0] for b in inks), min(b[1] for b in inks), max(b[2] for b in inks),
                   max(b[3] for b in inks))
            return crop.grown(box, pad, page), note
        if how == "margins":
            m = {k: s.value() * crop.MM for k, s in self.margins.items()}
            return crop.margin_boxes(doc, [n], m["top"], m["bottom"], m["left"], m["right"])[n], note
        if how == "area" and info.get("area") is not None:
            a = info["area"]
            return (max(0, a[0]), max(0, a[1]), min(page.rect.width, a[2]), min(page.rect.height, a[3])), note
        return None, note

    def _show_box(self):
        box, note = self.preview_box()
        self.preview.set_box(box)
        self.preview.set_note(note)

    def _dragged(self, box: tuple):
        """An edge of the box dragged: the margins it leaves, in «Take off these margins»."""
        from ..pages import crop

        page = self.preview_of["doc"][self.preview_of["page"]].rect
        self.buttons["margins"].setChecked(True)
        values = {"left": box[0], "top": box[1], "right": page.width - box[2], "bottom": page.height - box[3]}
        for key, value in values.items():
            spin = self.margins[key]
            spin.blockSignals(True)  # (la caja ya está donde se dejó: no se vuelve a calcular)
            spin.setValue(round(value / crop.MM, 1))
            spin.blockSignals(False)

    def chosen_how(self) -> str:
        return HOWS[max(0, self.how.checkedId())]

    def options(self) -> dict:
        return {"how": self.chosen_how(), "pad": self.pad.value(), "chosen": self.only_chosen.isChecked(),
                "remove": self.remove.isChecked() and self.chosen_how() != "reset",
                **{k: s.value() for k, s in self.margins.items()}}
