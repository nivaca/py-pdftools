"""Herramientas > Contar las palabras (como el CountWords de SumatraPDF): las palabras y los caracteres de lo
seleccionado, de la página a la vista y del documento entero, en un cuadro pequeño. Los resúmenes, los artículos y
los trabajos de los estudiantes tienen un límite de palabras; antes había que copiar el texto a otro programa."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QGridLayout, QLabel, QVBoxLayout

from ..core.interface import tr


def counts(text: str) -> tuple[int, int, int]:
    """The words of TEXT (what lies between spaces), its characters, and those that are not spaces."""
    return len(text.split()), len(text), sum(1 for c in text if not c.isspace())


def document_text(doc, pages=None) -> str:
    """The text of PAGES (all if None) of DOC, a page after another."""
    return "\n".join(doc[n].get_text("text") for n in (range(doc.page_count) if pages is None else pages))


class WordCount(QDialog):
    """The counts of ROWS, (name, text), in a table: words, characters, characters without spaces."""

    def __init__(self, rows: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Count the words"))
        grid = QGridLayout()
        for col, head in enumerate((tr("Words"), tr("Characters"), tr("Without spaces")), 1):
            grid.addWidget(QLabel(f"<b>{head}</b>"), 0, col)
        self.values: dict[str, tuple[int, int, int]] = {}
        for row, (name, text) in enumerate(rows, 1):
            self.values[name] = found = counts(text)
            grid.addWidget(QLabel(name), row, 0)
            for col, value in enumerate(found, 1):
                label = QLabel(f"{value:,}".replace(",", " "))  # (miles con un espacio, en cualquier idioma)
                label.setTextInteractionFlags(label.textInteractionFlags() | label.textInteractionFlags().TextSelectableByMouse)
                grid.addWidget(label, row, col)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(grid)
        lay.addWidget(buttons)
