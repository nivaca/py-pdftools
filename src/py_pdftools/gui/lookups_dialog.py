"""Herramientas > Palabras buscadas: las palabras que se buscaron en la web, con su oración, el documento y la
página, en una tabla (core/lookups.py). Se pueden borrar, exportar como CSV o como tarjetas para Anki, y un doble
clic abre el documento en esa página."""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtGui
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from ..core import lookups
from ..core.interface import ntr, tr


class LookedUp(QDialog):
    """The words looked up; GO(document, page) is called on a double click."""

    def __init__(self, go=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Words looked up"))
        self.go = go
        self.items = list(reversed(lookups.entries()))  # (the newest first)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr("Word"), tr("Sentence"), tr("Document"), tr("Date")])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.cellDoubleClicked.connect(self._go)
        self.summary = QLabel()
        # Botones: borrar los elegidos, exportar
        remove = QPushButton(tr("Delete"))
        remove.clicked.connect(self.remove_chosen)
        csv_button = QPushButton(tr("Export as CSV…"))
        csv_button.clicked.connect(lambda: self.export("csv"))
        cards = QPushButton(tr("Export as flash cards…"))
        cards.setToolTip(tr("A text file Anki imports: the word in front, its sentence behind"))
        cards.clicked.connect(lambda: self.export("cards"))
        row = QHBoxLayout()
        for b in (remove, csv_button, cards):
            row.addWidget(b)
        row.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(self.table)
        lay.addWidget(self.summary)
        lay.addLayout(row)
        lay.addWidget(buttons)
        self.resize(760, 480)
        self._fill()

    def _fill(self):
        self.table.setRowCount(len(self.items))
        for r, e in enumerate(self.items):
            where = Path(e.get("document", "")).name
            if where and e.get("page"):
                where += f", p. {e['page']}"
            for c, value in enumerate((e.get("word", ""), e.get("sentence", ""), where, e.get("date", ""))):
                item = QTableWidgetItem(value)
                item.setToolTip(QtGui.Qt.convertFromPlainText(value) if value else "")  # (text of a document)
                self.table.setItem(r, c, item)
        self.table.resizeColumnsToContents()
        self.table.setColumnWidth(1, min(self.table.columnWidth(1), 380))
        self.summary.setText(ntr("{count} word looked up", "{count} words looked up", len(self.items))
                             if self.items else tr("No word has been looked up yet."))

    def _go(self, row: int, _col: int = 0):
        e = self.items[row]
        if self.go is not None and e.get("document"):
            self.go(Path(e["document"]), int(e.get("page") or 1))

    def remove_chosen(self) -> int:
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            del self.items[r]
        if rows:
            lookups.save(list(reversed(self.items)))
            self._fill()
        return len(rows)

    def export(self, how: str, target: str | None = None) -> bool:
        """The words as CSV (HOW 'csv') or as flash cards ('cards'), written to TARGET (else asked)."""
        if target is None:
            target, _ = QFileDialog.getSaveFileName(
                self, tr("Export"), "looked-up.csv" if how == "csv" else "looked-up.txt",
                tr("CSV files (*.csv)") if how == "csv" else tr("Text files (*.txt)"))
            if not target:
                return False
        oldest_first = list(reversed(self.items))
        text = lookups.to_csv(oldest_first) if how == "csv" else lookups.to_cards(oldest_first)
        Path(target).write_text(text, encoding="utf-8")
        return True
