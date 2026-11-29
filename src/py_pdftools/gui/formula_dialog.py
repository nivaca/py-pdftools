"""El diálogo de una fórmula de LaTeX para la herramienta Sello (annotate/formula.py): el texto, con una vista
previa que LaTeX compone al pedirla, y el error de LaTeX si lo hay."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase, QPixmap
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

from ..annotate import formula
from ..core.interface import tr


class FormulaDialog(QDialog):
    def __init__(self, source: str = "", colour: str = "#000000", parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("A formula (LaTeX)"))
        self.resize(560, 380)
        self.colour = colour
        self.text = QPlainTextEdit(source)
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.text.setPlaceholderText(r"\frac{a}{b} = \sum_{n=1}^{\infty} x_n")
        note = QLabel(tr("LaTeX, as in a document: without $, it is set as a displayed formula; with $ or an "
                         "environment (align*…), as written. amsmath and amssymb are loaded."))
        note.setWordWrap(True)
        note.setEnabled(False)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(90)
        self.preview.setWordWrap(True)
        see = QPushButton(tr("Preview"))
        see.clicked.connect(self.show_preview)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.addButton(see, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(self.text, 1)
        lay.addWidget(note)
        lay.addWidget(self.preview)
        lay.addWidget(buttons)

    def source(self) -> str:
        return self.text.toPlainText().strip()

    def show_preview(self) -> bool:
        """The formula set by LaTeX, or what LaTeX says is wrong. Whether it could be set."""
        try:
            png, _ = formula.render(self.source(), self.colour)
        except formula.FormulaError as e:
            self.preview.setPixmap(QPixmap())
            self.preview.setText(str(e))
            return False
        pix = QPixmap()
        pix.loadFromData(png)
        self.preview.setPixmap(pix.scaledToHeight(min(pix.height(), 160), Qt.TransformationMode.SmoothTransformation))
        return True
