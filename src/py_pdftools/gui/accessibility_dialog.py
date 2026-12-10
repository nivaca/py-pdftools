"""Herramientas > Revisar la accesibilidad… (core/accessibility.py): las reglas por grupos, de colores según se
cumplan o no, con un botón para las que tienen arreglo rápido (cada arreglo, un paso del historial), y el informe
guardado en HTML."""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtGui
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QHeaderView, QInputDialog, QLabel, QMessageBox, QPushButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from ..core import accessibility as a11y
from ..core.interface import tr


def usual_language() -> str:
    """The language to offer for a document: that of the system (es-CO), as a PDF writes it."""
    from PySide6.QtCore import QLocale

    return QLocale.system().name().replace("_", "-") or "en-US"


class AccessibilityDialog(QDialog):
    """The check of WINDOW's document; the quick fixes change it (and the check is made again)."""

    def __init__(self, window):
        super().__init__(window)
        self.window_ = window
        self.setWindowTitle(tr("Accessibility of {name}", name=window.path.name))
        self.resize(820, 600)
        self.summary = QLabel()
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Rule"), tr("Result"), tr("Detail"), ""])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.setColumnWidth(1, 130)
        self.tree.setColumnWidth(2, 260)
        self.tree.setWordWrap(True)
        note = QLabel(tr("A check by rules: it finds what can be measured. Reading the document with a screen "
                         "reader is still the real test."))
        note.setWordWrap(True)
        note.setEnabled(False)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        save = buttons.addButton(tr("Save the report…"), QDialogButtonBox.ButtonRole.ActionRole)
        save.clicked.connect(self.save_report)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(self.summary)
        lay.addWidget(self.tree, 1)
        lay.addWidget(note)
        lay.addWidget(buttons)
        self.results: list[a11y.Result] = []
        self.refresh()

    def refresh(self) -> bool:
        """The check made again, on the document as it is now (its working copy, if it was changed)."""
        w = self.window_
        try:
            self.results = a11y.check(w.work or w.path, w.password)
        except a11y.AccessibilityError as e:
            QMessageBox.warning(self, tr("Accessibility"), str(e))
            return False
        self.tree.clear()
        for key, group in a11y.GROUPS:
            mine = [r for r in self.results if r.group == key]
            if not mine:
                continue
            head = QTreeWidgetItem([tr(group)])
            font = head.font(0)
            font.setBold(True)
            head.setFont(0, font)
            head.setFirstColumnSpanned(True)
            self.tree.addTopLevelItem(head)
            for r in mine:
                item = QTreeWidgetItem(["    " + tr(r.title), tr(a11y.STATES[r.state]), r.detail])
                item.setForeground(1, QBrush(QColor(a11y.COLOURS[r.state])))
                # (el detalle puede citar el documento: como texto)
                item.setToolTip(2, QtGui.Qt.convertFromPlainText(r.detail) if r.detail else "")
                item.setData(0, Qt.ItemDataRole.UserRole, r.rule)
                self.tree.addTopLevelItem(item)
                if r.fix:
                    button = QPushButton(tr(a11y.FIXES[r.fix]))
                    button.clicked.connect(lambda _=False, k=r.fix: self.apply_fix(k))
                    self.tree.setItemWidget(item, 3, button)
        found = a11y.counts(self.results)
        self.summary.setText(tr("Passed: {passed} · Failed: {failed} · Check by hand: {manual}",
                                passed=found[a11y.PASS], failed=found[a11y.FAIL], manual=found[a11y.MANUAL]))
        return True

    def apply_fix(self, key: str, language: str | None = None) -> bool:
        """The quick fix KEY on the document (a step of its history); then the check again."""
        if key == "language" and language is None:
            language, ok = QInputDialog.getText(self, tr("The language of the document"),
                                                tr("Its language, as a code (es-CO, en-US, la, grc…):"),
                                                text=usual_language())
            if not ok or not language.strip():
                return False
        done = self.window_.transform(lambda pdf: a11y.fix(pdf, key, language or ""),
                                      message=tr(a11y.FIXES[key]).rstrip("…"))
        if done:
            self.refresh()
        return done

    def save_report(self, target: Path | None = None) -> Path | None:
        name = self.window_.path.name
        if target is None:
            chosen, _ = QFileDialog.getSaveFileName(self, tr("Save the report"),
                                                    str(self.window_.path.with_name(
                                                        f"{self.window_.path.stem}-accessibility.html")),
                                                    tr("Web pages (*.html)"))
            if not chosen:
                return None
            target = Path(chosen)
        try:
            target.write_text(a11y.report_html(self.results, name), encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, tr("Save the report"), str(e))
            return None
        return target
