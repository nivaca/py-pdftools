"""El inspector de objetos (Herramientas > Inspeccionar el archivo…), como el de PDF4QT: el PDF como un árbol que
empieza en su trailer (o en sus páginas, o en la lista de todos sus objetos), cada objeto con su texto y, si es un
flujo, sus datos (como texto o en hexadecimal), que pueden guardarse; y una pestaña con las estadísticas: cuántos
objetos de cada clase y cuántos bytes. Lee el archivo como está en el disco; no cambia nada."""

from __future__ import annotations

from pathlib import Path

import pikepdf
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
    QPlainTextEdit, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..core import inspect
from ..core.interface import tr
from ..pages.reduce import size_text

ROLE = Qt.ItemDataRole.UserRole


class InspectorDialog(QDialog):
    """The objects of the PDF at PATH, as a tree, and its statistics."""

    def __init__(self, path: Path, password: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Inspect {name}", name=path.name))
        self.resize(1000, 680)
        self.pdf = inspect.open_pdf(path, password)
        self.path = path
        # Por dónde empezar el árbol: el trailer (todo cuelga de él), las páginas, o todos los objetos
        self.start = QComboBox()
        for key, name in (("trailer", tr("The trailer")), ("pages", tr("The pages")),
                          ("objects", tr("All the objects, by number"))):
            self.start.addItem(name, key)
        self.start.currentIndexChanged.connect(self.fill)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Key"), tr("Value"), tr("Kind"), tr("Object")])
        self.tree.setUniformRowHeights(True)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.tree.setColumnWidth(0, 200)
        self.tree.setColumnWidth(1, 260)
        self.tree.itemExpanded.connect(self._expand)
        self.tree.currentItemChanged.connect(lambda item, _: self._show(item))
        mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        self.details = QPlainTextEdit(readOnly=True)
        self.details.setFont(mono)
        self.details.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.data = QPlainTextEdit(readOnly=True)
        self.data.setFont(mono)
        self.data.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.data_label = QLabel()
        self.save = QPushButton(tr("Save the data…"))
        self.save.setToolTip(tr("The data of the stream, decoded if it can be (a picture's, as stored)"))
        self.save.clicked.connect(self.save_data)
        self.save.setEnabled(False)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(QLabel(tr("The object:")))
        rl.addWidget(self.details, 1)
        row = QHBoxLayout()
        row.addWidget(self.data_label, 1)
        row.addWidget(self.save)
        rl.addLayout(row)
        rl.addWidget(self.data, 2)
        split = QSplitter()
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        top.addWidget(QLabel(tr("Start at:")))
        top.addWidget(self.start, 1)
        ll.addLayout(top)
        ll.addWidget(self.tree, 1)
        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([560, 440])
        self.tabs = QTabWidget()
        self.tabs.addTab(split, tr("Objects"))
        self.tabs.addTab(self._statistics(password), tr("Statistics"))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(self.tabs, 1)
        lay.addWidget(buttons)
        self.fill()

    # ----------------------------------------------------------------- the tree

    def _item(self, parent, key: str, obj) -> QTreeWidgetItem:
        number = f"{obj.objgen[0]} {obj.objgen[1]} R" if getattr(obj, "is_indirect", False) else ""
        item = QTreeWidgetItem([key, inspect.summary(obj), inspect.kind_of(obj), number])
        item.setData(0, ROLE, obj)
        if inspect.has_children(obj):
            # (los hijos se hacen al abrirlo: el árbol de un PDF puede ser enorme, y tiene ciclos: /Parent)
            item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
        if parent is None:
            self.tree.addTopLevelItem(item)
        else:
            parent.addChild(item)
        return item

    def fill(self):
        """The tree again, from where the box says."""
        self.tree.clear()
        start = self.start.currentData()
        if start == "pages":
            for n, page in enumerate(self.pdf.pages):
                self._item(None, tr("Page {page}", page=n + 1), page.obj)
        elif start == "objects":
            for obj in self.pdf.objects:
                if isinstance(obj, (pikepdf.Dictionary, pikepdf.Stream, pikepdf.Array)) and obj.is_indirect:
                    self._item(None, f"{obj.objgen[0]} {obj.objgen[1]}", obj)
        else:
            top = self._item(None, tr("Trailer"), self.pdf.trailer)
            top.setExpanded(True)
        if self.tree.topLevelItemCount():
            self.tree.setCurrentItem(self.tree.topLevelItem(0))

    def _expand(self, item: QTreeWidgetItem):
        if item.childCount():
            return
        for key, value in inspect.children(item.data(0, ROLE)):
            self._item(item, key, value)

    def _show(self, item: QTreeWidgetItem | None):
        obj = item.data(0, ROLE) if item is not None else None
        self.details.setPlainText(inspect.text_of(obj) if item is not None else "")
        self.save.setEnabled(isinstance(obj, pikepdf.Stream))
        if not isinstance(obj, pikepdf.Stream):
            self.data_label.setText("")
            self.data.setPlainText("")
            return
        data, decoded = inspect.stream_data(obj)
        text = inspect.readable(data)
        how = tr("decoded") if decoded else tr("as stored")
        self.data_label.setText(tr("The data of the stream ({how}): {size}", how=how, size=size_text(len(data))))
        self.data.setPlainText(text if text is not None else inspect.hex_dump(data))

    def save_data(self):
        obj = self.tree.currentItem().data(0, ROLE) if self.tree.currentItem() is not None else None
        if not isinstance(obj, pikepdf.Stream):
            return
        name = f"{self.path.stem}-{obj.objgen[0]}.bin" if obj.is_indirect else f"{self.path.stem}-stream.bin"
        target, _ = QFileDialog.getSaveFileName(self, tr("Save the data"), str(self.path.parent / name))
        if not target:
            return
        try:
            Path(target).write_bytes(inspect.stream_data(obj)[0])
        except OSError as e:
            QMessageBox.warning(self, tr("Save the data"), str(e))

    # ----------------------------------------------------------------- statistics

    def _statistics(self, password: str) -> QWidget:
        found = inspect.stats(self.path, password)
        page = QWidget()
        lay = QVBoxLayout(page)
        info = QLabel(tr("PDF {version}, {size}, {count} objects{locked}", version=found.version,
                         size=size_text(found.size), count=found.objects,
                         locked=", " + tr("encrypted") if found.encrypted else ""))
        lay.addWidget(info)
        table = QTableWidget(0, 3)
        table.setHorizontalHeaderLabels([tr("Kind"), tr("Objects"), tr("Bytes of their streams")])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        streams = sum(b for _, b in found.kinds.values()) or 1
        for key, name in inspect.KINDS:
            count, size = found.kinds[key]
            if not count:
                continue
            row = table.rowCount()
            table.insertRow(row)
            table.setItem(row, 0, QTableWidgetItem(tr(name)))
            for col, value in ((1, str(count)), (2, f"{size_text(size)} ({100 * size / streams:.0f} %)")):
                cell = QTableWidgetItem(value)
                cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                table.setItem(row, col, cell)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        table.resizeColumnsToContents()
        lay.addWidget(table, 1)
        self.stats_table = table
        return page

    def done(self, result):
        self.pdf.close()
        super().done(result)


