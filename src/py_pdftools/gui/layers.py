"""El panel Capas: las capas del contenido de las páginas (el contenido opcional de un PDF: las capas de un
plano, una traducción aparte, una marca de agua), con una casilla cada una para mostrarlas u ocultarlas en la
vista. Solo cambia lo que se ve, como en PDF4QT: el archivo no se toca, y al cerrar el documento todo vuelve a
como lo tiene él. Los procesos que dibujan las páginas reciben las capas cambiadas (core/rendering.py,
apply_layers); las de las anotaciones siguen en el panel de las anotaciones."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QDockWidget, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from ..core.interface import tr

NUMBER = Qt.ItemDataRole.UserRole  # (the number of the layer in the document's list)


class LayersMixin:
    """(Mixed into MainWindow: it uses its attributes.)"""

    def _build_layers(self):
        """The panel of the layers: a dock of its own, hidden until it is asked for."""
        self.layer_overrides: tuple = ()  # ((number, shown), ...): those changed in the panel
        self._layer_names: tuple = ()  # (the names of the layers they were changed for)
        self.layers_tree = tree = QTreeWidget()
        tree.setHeaderHidden(True)
        tree.setRootIsDecorated(False)
        tree.setAccessibleName(tr("Layers"))
        tree.itemChanged.connect(self._layer_ticked)
        self.layers_note = QLabel()
        self.layers_note.setWordWrap(True)
        self.layers_note.setStyleSheet("color: palette(placeholder-text);")
        self.layers_reset = QPushButton(tr("As the document has them"))
        self.layers_reset.setToolTip(tr("Every layer shown or hidden as the file says"))
        self.layers_reset.clicked.connect(self.reset_layers)
        inner = QWidget()
        inner.setMinimumWidth(220)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(self.layers_note)
        lay.addWidget(tree, 1)
        lay.addWidget(self.layers_reset)
        self.layers_dock = dock = QDockWidget(tr("Layers"), self)
        dock.setObjectName("layers")
        dock.setWidget(inner)
        dock.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
        dock.hide()
        dock.visibilityChanged.connect(self._layers_shown)
        self.a_layers = dock.toggleViewAction()
        self.a_layers.setText(tr("Layers"))
        # (Shift+F12, beside the Bookmarks' F12: every panel of View > Panels has an F key)
        self.a_layers.setShortcut(QKeySequence("Shift+F12"))
        self.a_layers.setToolTip(tr("The layers of the pages' contents, to show or hide them in the view (the file "
                                    "stays as it is)"))

    def _layers_shown(self, shown: bool):
        if shown:
            self.layers_refresh()

    def _layer_configs(self) -> list[dict]:
        if self.doc is None:
            return []
        try:
            return list(self.doc.layer_ui_configs() or [])
        except (RuntimeError, ValueError):
            return []

    def layers_refresh(self):
        """The list, as the document shows its layers now (only while the panel is shown)."""
        if not self.layers_dock.isVisible():
            return
        tree = self.layers_tree
        tree.blockSignals(True)
        tree.clear()
        configs = self._layer_configs()
        for c in configs:
            item = QTreeWidgetItem([c.get("text") or tr("(no name)")])
            # (sangrado por su profundidad: las capas dentro de otras, más adentro)
            item.setData(0, NUMBER, c["number"])
            if c.get("type") == "label":
                font = item.font(0)
                font.setBold(True)
                item.setFont(0, font)
            else:
                flags = item.flags() | Qt.ItemFlag.ItemIsUserCheckable
                if c.get("locked"):
                    flags &= ~Qt.ItemFlag.ItemIsEnabled  # (una capa bloqueada no se cambia)
                item.setFlags(flags)
                item.setCheckState(0, Qt.CheckState.Checked if c.get("on") else Qt.CheckState.Unchecked)
            item.setText(0, "    " * int(c.get("depth") or 0) + item.text(0))
            tree.addTopLevelItem(item)
        tree.blockSignals(False)
        self.layers_note.setText(tr("The document has no layers") if not configs else
                                 tr("Only the view changes; the file stays as it is"))
        self.layers_reset.setEnabled(bool(self.layer_overrides))

    def _layer_ticked(self, item: QTreeWidgetItem, _column: int = 0):
        self.show_page_layer(item.data(0, NUMBER), item.checkState(0) == Qt.CheckState.Checked)

    def show_page_layer(self, number: int, shown: bool) -> bool:
        """The layer NUMBER (of the document's list) shown or hidden in the view, the file untouched."""
        if self.doc is None:
            return False
        overrides = dict(self.layer_overrides)
        overrides[number] = shown
        self._set_layers(tuple(sorted(overrides.items())))
        return True

    def reset_layers(self):
        """Every layer as the file has it."""
        self._set_layers(())

    def _set_layers(self, overrides: tuple):
        from ..core.rendering import apply_layers

        apply_layers(self.doc, overrides)
        # Solo lo que de verdad difiere de como viene el archivo cuenta (si no, los dibujos guardados sirven)
        base = getattr(self.doc, "_pdftools_layers", {})
        self.layer_overrides = tuple((n, on) for n, on in overrides if base.get(n) != on)
        self._layer_names = tuple(c.get("text", "") for c in self._layer_configs())
        if self.canvas.source is not None:
            self.canvas.source = (*self.canvas.source[:4], self.layer_overrides)
        self.redraw_pages()
        self.layers_refresh()

    def layers_on_load(self, carry: bool):
        """A document just loaded (CARRY: another state of the one shown): its layers as they were changed, if it
        has the same ones; else as its file has them."""
        names = tuple(c.get("text", "") for c in self._layer_configs())
        if not carry or names != self._layer_names:
            self.layer_overrides = ()
        self._layer_names = names
        if self.layer_overrides:
            from ..core.rendering import apply_layers

            apply_layers(self.doc, self.layer_overrides)
        self.layers_refresh()
