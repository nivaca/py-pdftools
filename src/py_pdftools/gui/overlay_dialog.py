"""Páginas > Otro PDF encima o debajo: el archivo, si va encima o debajo, cómo se reparten sus páginas (página
por página, la primera en todas, un membrete) y si se ajustan a la página o van a su tamaño (pages/overlay.py)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit,
    QPushButton, QRadioButton, QVBoxLayout,
)

from ..core.interface import tr
from ..pages.overlay import MAPPINGS
from .remember import remember


class OverlayDialog(QDialog):
    def __init__(self, folder: str = "", parent=None, preview: dict | None = None):
        """PREVIEW: {doc, file, password, page}, to show the page in view with the other PDF on it."""
        super().__init__(parent)
        self.preview_of = preview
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
        lay = QVBoxLayout()
        lay.addLayout(form)
        lay.addWidget(buttons)
        self.preview = None
        if preview is None:
            self.setLayout(lay)
        else:
            # La página a la derecha, con el otro PDF ya puesto como se elige
            from .pagepreview import PagePreview

            outer = QHBoxLayout(self)
            outer.addLayout(lay, 1)
            self.preview = PagePreview()
            outer.addWidget(self.preview)
            self._later = QTimer(self, singleShot=True, interval=200)
            self._later.timeout.connect(self._show)
            self.file.textChanged.connect(self._later.start)
            self.over.toggled.connect(self._later.start)
            self.mapping.currentIndexChanged.connect(self._later.start)
            self.fit.toggled.connect(self._later.start)
        self._enable()
        remember(self, "overlay", buttons)  # (las elecciones de la última vez: remember.py)
        if self.preview is not None:
            self._show()

    def _choose(self, *_):
        name, _ = QFileDialog.getOpenFileName(self, tr("The PDF to put over or under"), self.folder,
                                              tr("PDF files (*.pdf)"))
        if name:
            self.file.setText(name)

    def _enable(self, *_):
        self.b_ok.setEnabled(Path(self.file.text().strip()).is_file())

    def preview_picture(self):
        """The page in view as it would be (the other PDF on it, if one is chosen), and a note."""
        import io

        import pikepdf
        import pymupdf

        from ..pages import overlay
        from .pagepreview import page_picture

        info = self.preview_of
        n = info["page"]
        note = tr("Page {number}", number=n + 1)
        other = Path(self.file.text().strip())
        if not other.is_file():
            page = info["doc"][n]
            return page_picture(page), (page.rect.width, page.rect.height), note
        try:
            # (en memoria: la misma operación que Aceptar, solo en esta página, sin guardar nada)
            with pikepdf.open(info["file"], password=info.get("password", "")) as pdf:
                overlay.stick(pdf, other, self.under.isChecked(), self.mapping.currentData(), pages=[n],
                              fit=self.fit.isChecked())
                single = pikepdf.new()
                single.pages.append(pdf.pages[n])
                data = io.BytesIO()
                single.save(data)
            with pymupdf.open(stream=data.getvalue(), filetype="pdf") as doc:
                page = doc[0]
                return page_picture(page), (page.rect.width, page.rect.height), note
        except (overlay.OverlayError, pikepdf.PdfError, OSError, RuntimeError, ValueError) as e:
            page = info["doc"][n]
            return page_picture(page), (page.rect.width, page.rect.height), str(e)

    def _show(self):
        image, size, note = self.preview_picture()
        self.preview.set_page(image, size)
        self.preview.set_note(note)

    def options(self) -> dict:
        return {"other": Path(self.file.text().strip()), "under": self.under.isChecked(),
                "mapping": self.mapping.currentData(), "fit": self.fit.isChecked()}
