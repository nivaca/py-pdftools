"""Archivo > Nuevo > PDF nuevo desde un escáner… (core/scanner.py): el escáner, su origen, modo y resolución; las
páginas escaneadas una tras otra (o todas las del alimentador), con su imagen pequeña, que pueden quitarse o
cambiarse de orden; y lo que se hace después con el PDF (limpiar las páginas, leer su texto)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout,
)

from ..core import scanner
from ..core.interface import ntr, tr


class Scanning(QThread):
    """A scan, in a thread (it takes from seconds to minutes); done gets the files, or failed a message."""

    done = Signal(list)
    failed = Signal(str)

    def __init__(self, parent, **args):
        super().__init__(parent)
        self.args, self.proc = args, None

    def run(self):
        try:
            self.done.emit(scanner.scan(started=self._started, **self.args))
        except scanner.ScanError as e:
            self.failed.emit(str(e))

    def _started(self, proc):
        self.proc = proc

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()


class ScanDialog(QDialog):
    def __init__(self, parent=None, ocr: bool = True):
        super().__init__(parent)
        self.setWindowTitle(tr("New PDF from a scanner"))
        self.resize(720, 560)
        self._folder = tempfile.TemporaryDirectory(prefix="py-pdftools-scan-")
        self.folder = Path(self._folder.name)
        self.worker: Scanning | None = None
        self.device = QComboBox()
        self.device.currentIndexChanged.connect(self._device_chosen)
        find = QPushButton(tr("Look for scanners"))
        find.clicked.connect(self.find_devices)
        self.source, self.mode, self.resolution = QComboBox(), QComboBox(), QComboBox()
        self.source.currentIndexChanged.connect(self._source_chosen)
        self.batch = QCheckBox(tr("All the pages in the feeder at once"))
        self.pages = QListWidget()
        self.pages.setViewMode(QListWidget.ViewMode.IconMode)
        self.pages.setIconSize(QSize(110, 140))
        self.pages.setMovement(QListWidget.Movement.Snap)
        self.pages.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.pages.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.scan_button = QPushButton(tr("Scan"))
        self.scan_button.setDefault(True)
        self.scan_button.clicked.connect(self.scan)
        self.stop_button = QPushButton(tr("Stop"))
        self.stop_button.clicked.connect(lambda: self.worker.stop() if self.worker is not None else None)
        self.stop_button.setEnabled(False)
        remove = QPushButton(tr("Remove"))
        remove.clicked.connect(self.remove_chosen)
        self.state = QLabel()
        self.clean = QCheckBox(tr("Then clean the pages (straighten, crop to the text)"))
        self.ocr = QCheckBox(tr("Then read its text (OCR), so that it can be found and copied"))
        self.ocr.setChecked(ocr)
        self.ocr.setVisible(ocr)
        form = QFormLayout()
        row = QHBoxLayout()
        row.addWidget(self.device, 1)
        row.addWidget(find)
        form.addRow(tr("Scanner:"), row)
        form.addRow(tr("Source:"), self.source)
        form.addRow("", self.batch)
        form.addRow(tr("Mode:"), self.mode)
        form.addRow(tr("Resolution:"), self.resolution)
        buttons_row = QHBoxLayout()
        buttons_row.addWidget(self.scan_button)
        buttons_row.addWidget(self.stop_button)
        buttons_row.addWidget(remove)
        buttons_row.addStretch(1)
        buttons_row.addWidget(self.state)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.make = self.buttons.addButton(tr("Make the PDF…"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.make.setEnabled(False)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addLayout(buttons_row)
        lay.addWidget(self.pages, 1)
        lay.addWidget(self.clean)
        lay.addWidget(self.ocr)
        lay.addWidget(self.buttons)

    # ----------------------------------------------------------------- the scanner

    def find_devices(self) -> list:
        self.device.clear()
        try:
            found = scanner.devices()
        except scanner.ScanError as e:
            self.state.setText(str(e))
            return []
        for d in found:
            self.device.addItem(d.description, d.name)
        if not found:
            self.state.setText(tr("No scanner was found (is it on, and connected?)"))
        self.scan_button.setEnabled(bool(found))
        return found

    def _device_chosen(self):
        name = self.device.currentData()
        for box in (self.source, self.mode, self.resolution):
            box.clear()
        if not name:
            return
        try:
            offered = scanner.choices(name)
        except scanner.ScanError as e:
            self.state.setText(str(e))
            return
        for box, values, current in ((self.source, offered.sources, offered.source),
                                     (self.mode, offered.modes, offered.mode)):
            for v in values:
                box.addItem(v, v)
            box.setCurrentIndex(max(0, box.findData(current)))
            box.setEnabled(bool(values))
        for r in offered.resolutions or [300]:
            self.resolution.addItem(tr("{dpi} dpi", dpi=r), r)
        self.resolution.setCurrentIndex(max(0, self.resolution.findData(offered.resolution)))
        self._source_chosen()

    def _source_chosen(self):
        fed = scanner.feeder(self.source.currentData() or "")
        self.batch.setEnabled(fed)
        self.batch.setChecked(fed)

    # ----------------------------------------------------------------- scanning

    def scan(self):
        if not self.device.currentData() or (self.worker is not None and self.worker.isRunning()):
            return
        self.worker = Scanning(self, device=self.device.currentData(), folder=self.folder,
                               resolution=int(self.resolution.currentData() or 300),
                               mode=self.mode.currentData() or "", source=self.source.currentData() or "",
                               batch=self.batch.isChecked() and self.batch.isEnabled())
        self.worker.done.connect(self.add_pages)
        self.worker.failed.connect(lambda message: self.state.setText(message))
        self.worker.finished.connect(lambda: self._busy(False))
        self._busy(True)
        self.state.setText(tr("Scanning…"))
        self.worker.start()

    def _busy(self, busy: bool):
        self.scan_button.setEnabled(not busy)
        self.stop_button.setEnabled(busy)
        self.make.setEnabled(not busy and self.pages.count() > 0)

    def add_pages(self, paths: list):
        for path in paths:
            pix = QPixmap(str(path))
            item = QListWidgetItem(QIcon(pix.scaled(110, 140, Qt.AspectRatioMode.KeepAspectRatio,
                                                    Qt.TransformationMode.SmoothTransformation)), "")
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.pages.addItem(item)
        self._number()
        self.state.setText(ntr("{count} page scanned", "{count} pages scanned", self.pages.count()))
        self.make.setEnabled(self.pages.count() > 0)

    def _number(self):
        for i in range(self.pages.count()):
            self.pages.item(i).setText(str(i + 1))

    def remove_chosen(self):
        for item in self.pages.selectedItems():
            self.pages.takeItem(self.pages.row(item))
        self._number()
        self.make.setEnabled(self.pages.count() > 0)

    def paths(self) -> list[Path]:
        """The pages, in the order of the list."""
        return [Path(self.pages.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(self.pages.count())]

    def done(self, result):
        if self.worker is not None and self.worker.isRunning():
            if result != QDialog.DialogCode.Accepted and QMessageBox.question(
                    self, tr("New PDF from a scanner"), tr("Stop the scan?")) != QMessageBox.StandardButton.Yes:
                return
            self.worker.stop()
            self.worker.wait(5000)
        super().done(result)

    def cleanup(self):
        """The scanned files taken away (once the PDF is made, or nothing was)."""
        self._folder.cleanup()
