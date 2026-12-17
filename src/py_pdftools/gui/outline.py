"""The bookmarks of the document (its outline), in a panel of every mode (View > Bookmarks): a tree that
goes to the place each bookmark points at, filtered as typed (the parents of what matches stay), with the
label of each page, and the bookmark of the page shown marked as one reads.

Ctrl+B adds one at the place shown; View > Go to goes to the next or the previous one.

They are edited there too (its right-click menu, F2, Delete): added at the place shown, renamed, deleted,
moved, indented, made bold, italic or coloured, pointed at the place shown; or made from the headings of
the text (the lines in a larger type than the body); or written as a text file, edited in an editor and read
back (core/bookmarkfile.py). Each change is a change of the document itself (see working.py), undone like the
others."""

from __future__ import annotations

import dataclasses
import json
import os
from collections import Counter

import pymupdf
from PySide6 import QtGui
from PySide6.QtCore import QEvent, QItemSelectionModel, QObject, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QDockWidget, QFileDialog, QHBoxLayout, QHeaderView, QInputDialog, QLineEdit, QMenu,
    QMessageBox, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..core.interface import ntr, tr
from . import colors

PAGE, TOP = Qt.ItemDataRole.UserRole, Qt.ItemDataRole.UserRole + 1  # (the page, 0-based; the y it points at)
DEST = Qt.ItemDataRole.UserRole + 2  # (the rest of the bookmark, as PyMuPDF gives it: its kind, colour, style...)
HEADING_LEVELS = 3  # (the largest sizes of type above the body's become these levels of bookmarks)


class OutlineMixin:
    """(Mixed into MainWindow: it uses its attributes.)"""

    def _build_outline(self):
        """The panel of the bookmarks: a dock of its own, not of a mode (each mode keeps whether it shows)."""
        self._outline_keys = _SelectAllHere(self)
        self.outline_filter = QLineEdit()
        self.outline_filter.setPlaceholderText(tr("Find a bookmark…"))
        self.outline_filter.setClearButtonEnabled(True)
        self.outline_filter.textChanged.connect(self._filter_outline)
        self._outline_widget = tree = QTreeWidget()
        tree.setAccessibleName(tr("Bookmarks"))
        tree.setColumnCount(2)
        tree.setHeaderLabels([tr("Bookmark"), tr("Page")])
        tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        tree.header().setStretchLastSection(False)
        # Un clic (o Intro) lleva al sitio del marcador; recorrer el árbol con las flechas no mueve la vista.
        tree.itemClicked.connect(self._outline_go)
        tree.itemActivated.connect(self._outline_go)
        # Con el puntero sobre un marcador, la imagen de adonde va, como en Skim (linkpreview.py)
        tree.setMouseTracking(True)
        tree.itemEntered.connect(self._outline_hover)
        # Editarlos: el menú del botón derecho, F2 para el título, Supr para borrar.
        tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        tree.customContextMenuRequested.connect(self._outline_menu)
        tree.itemChanged.connect(self._outline_renamed)
        # Varios a la vez: Mayús+clic, los de en medio; Ctrl+clic, uno más o uno menos; Ctrl+A, todos
        tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        tree.installEventFilter(self._outline_keys)
        # (un marcador nuevo se escribe al cerrar su título, también con Escape: véase add_bookmark)
        tree.itemDelegate().closeEditor.connect(self._outline_editor_closed)
        from .emptyhint import EmptyHint

        # (sin marcadores: cómo hacerlos, en lugar de un árbol en blanco)
        self.outline_empty = EmptyHint(tree, tr("No bookmarks. Ctrl+B adds one at the page shown; the right click "
                                                "makes them from the headings, or reads them from a text file."),
                                       lambda: self.doc is not None and tree.topLevelItemCount() == 0
                                       and not self.outline_filter.text())
        # (F2 lo toma el árbol en _SelectAllHere: un atajo aquí y el de la ventana, Renombrar el archivo, se
        # anulaban uno al otro con la ventana activa)
        QShortcut(QKeySequence("Delete"), tree, self.delete_bookmark, context=Qt.ShortcutContext.WidgetShortcut)
        buttons = QHBoxLayout()
        for text, tip, slot in ((tr("Expand all"), tr("Show every bookmark"), tree.expandAll),
                                (tr("Top level"), tr("Only the bookmarks of the first level"), self._outline_top),
                                (tr("Collapse"), tr("Close every branch"), tree.collapseAll)):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            buttons.addWidget(b)
        buttons.addStretch(1)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(self.outline_filter)
        lay.addWidget(tree, 1)
        lay.addLayout(buttons)
        self.outline_dock = dock = QDockWidget(tr("Bookmarks"), self)
        dock.setObjectName("bookmarks")
        dock.setWidget(inner)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
        dock.hide()
        self.a_outline = dock.toggleViewAction()
        self.a_outline.setText(tr("Bookmarks"))
        self.a_outline.setShortcut(QKeySequence("F12"))  # (F5 is Revert)
        self.a_outline.setToolTip(tr("The bookmarks of the document (its outline), to go to its parts"))
        # Añadir uno (Ctrl+B, como en Okular) e ir al siguiente o al anterior, desde el menú Ver > Ir a.
        self.a_add_bookmark = QAction(tr("Add a bookmark here"), self, shortcut=QKeySequence("Ctrl+B"))
        self.a_add_bookmark.setToolTip(tr("A bookmark of the place shown, in the panel Bookmarks"))
        self.a_add_bookmark.triggered.connect(lambda: self.add_bookmark())
        self.a_next_bookmark = QAction(tr("Next bookmark"), self)
        self.a_next_bookmark.setToolTip(tr("The place of the first bookmark after the place shown"))
        self.a_next_bookmark.triggered.connect(lambda: self.go_bookmark(1))
        # (como Anotación siguiente y anterior, Alt+Abajo y Alt+Arriba, con Mayús)
        self.a_next_bookmark.setShortcut(QKeySequence("Alt+Shift+Down"))
        self.a_prev_bookmark = QAction(tr("Previous bookmark"), self)
        self.a_prev_bookmark.setToolTip(tr("The place of the last bookmark before the place shown"))
        self.a_prev_bookmark.triggered.connect(lambda: self.go_bookmark(-1))
        self.a_prev_bookmark.setShortcut(QKeySequence("Alt+Shift+Up"))

    @property
    def outline_tree(self) -> QTreeWidget:
        """The tree of bookmarks, filled first if its filling waits (see outline_later): whoever reads it finds
        it as the document has it."""
        if self.__dict__.get("_outline_pending"):
            self.outline_refresh()
        return self._outline_widget

    def outline_later(self):
        """Fill the tree once the pages in view of a document just opened are asked for (see
        PageCanvas.after_asking): filling it takes some 20 ms with 300 bookmarks, which the first page needn't
        wait. Read before that, it is filled then (see outline_tree)."""
        self._outline_pending = True
        self.canvas.after_asking(self._outline_due)

    def _outline_due(self):
        if self.__dict__.get("_outline_pending"):
            self.outline_refresh()

    def outline_refresh(self):
        """The tree, as the document's outline is now."""
        self._outline_pending = False  # (antes de leer el árbol: ya no espera)
        tree = self._outline_widget
        tree.blockSignals(True)
        try:
            self._outline_fill()
        finally:
            tree.blockSignals(False)
        if not getattr(self, "_outline_wanted", None):  # (the top level only, if no branch is to be open)
            self._outline_top()
        self._filter_outline(self.outline_filter.text())
        self._outline_mark(self.page)

    def _outline_open_paths(self) -> set[str]:
        """The branches of the tree open now, each as the titles from the top to it."""
        found = set()

        def walk(item, path):
            path = path + [item.text(0)]
            if item.isExpanded():
                found.add("\x1f".join(path))
            for i in range(item.childCount()):
                walk(item.child(i), path)

        for i in range(self.outline_tree.topLevelItemCount()):
            walk(self.outline_tree.topLevelItem(i), [])
        return found

    def _stored_open(self) -> dict:
        try:
            value = json.loads(str(self.settings.value("outline_open", "{}")))
        except (ValueError, TypeError):
            return {}
        return value if isinstance(value, dict) else {}

    def remember_outline(self):
        """The branches left open in the bookmarks of this document, kept for the next time it is opened (as its
        place is: see remember_file_place), the last PLACES documents."""
        from .navigation import PLACES

        if self.path is None or self.doc is None:
            return
        stored = self._stored_open()
        key = self._file_key(self.path)
        stored.pop(key, None)
        opened = sorted(self._outline_open_paths()) if self.outline_tree.topLevelItemCount() else \
            sorted(getattr(self, "_outline_wanted", set()))
        if opened:
            stored[key] = opened
        while len(stored) > PLACES:
            stored.pop(next(iter(stored)))
        self.settings.setValue("outline_open", json.dumps(stored))

    def _outline_fill(self):
        self._where_toc = None  # (the chapters of the status bar, read again: gui/window._where)
        self._outline_fill_tree()
        if hasattr(self, "outline_empty"):
            self.outline_empty.check()  # (vacío: cómo hacer marcadores)

    def _outline_fill_tree(self):
        tree = self.outline_tree
        # Las ramas abiertas: las de ahora, si es el mismo documento (un cambio lo rehace); las guardadas, si es
        # otro (como las dejó la última vez, como Papers)
        # (mientras se carga una copia de trabajo, path es esa copia, en _work_dir: el mismo documento)
        work = getattr(self, "_work_dir", None)
        loading_work = work is not None and self.path is not None and str(self.path).startswith(work.name)
        if loading_work or getattr(self, "_outline_of", None) == self.path:
            if tree.topLevelItemCount():  # (vacío entre dos estados del documento: se queda lo de antes)
                self._outline_wanted = self._outline_open_paths()
        elif self.path is not None:
            self._outline_wanted = set(self._stored_open().get(self._file_key(self.path), []))
        else:
            self._outline_wanted = set()
        if not loading_work:
            self._outline_of = self.path
        tree.clear()
        if self.doc is None:
            return
        try:
            toc = self.doc.get_toc(simple=False)
        except (RuntimeError, ValueError):
            toc = []
        found = self.page_labels() if hasattr(self, "page_labels") else []
        parents: list[QTreeWidgetItem] = []
        for entry in toc:
            level, title, page = entry[0], entry[1], entry[2]
            dest = entry[3] if len(entry) > 3 and isinstance(entry[3], dict) else {}
            n = page - 1
            label = found[n] if 0 <= n < len(found) and found[n] else (str(page) if page > 0 else "")
            item = QTreeWidgetItem([title.strip() or tr("(no title)"), label])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
            item.setData(0, PAGE, n)
            to = dest.get("to")
            item.setData(0, TOP, float(to.y) if to is not None and n >= 0 else None)
            item.setData(0, DEST, {k: v for k, v in dest.items() if k not in ("xref", "to", "page")})
            item.setToolTip(0, QtGui.Qt.convertFromPlainText(title))  # (a title of the document: never HTML)
            font = item.font(0)
            font.setBold(bool(dest.get("bold")))
            font.setItalic(bool(dest.get("italic")))
            item.setFont(0, font)
            if dest.get("color"):
                item.setForeground(0, QColor.fromRgbF(*dest["color"][:3]))
            # (a bookmark of level L hangs from the last one of level L-1)
            parents = parents[:max(level - 1, 0)]
            if parents:
                parents[-1].addChild(item)
            else:
                tree.addTopLevelItem(item)
            parents.append(item)
        # (abiertas al final, cuando cada rama ya tiene sus hijos)
        if self._outline_wanted:
            def walk(item, path):
                path = path + [item.text(0)]
                if "\x1f".join(path) in self._outline_wanted:
                    item.setExpanded(True)
                for i in range(item.childCount()):
                    walk(item.child(i), path)

            for i in range(tree.topLevelItemCount()):
                walk(tree.topLevelItem(i), [])

    def _outline_top(self):
        self.outline_tree.collapseAll()
        for i in range(self.outline_tree.topLevelItemCount()):
            self.outline_tree.topLevelItem(i).setExpanded(False)

    def _outline_go(self, item: QTreeWidgetItem, _column: int = 0):
        n = item.data(0, PAGE)
        if n is None or not 0 <= n < self.count:
            return
        self.go_place(n, item.data(0, TOP))

    def go_bookmark(self, by: int) -> bool:
        """Go to the place of the next bookmark (BY 1) or the previous one (BY -1), in the order of the pages,
        from the place shown; False if there is none."""
        if self.doc is None:
            return False
        places = sorted({(n, float(item.data(0, TOP) or 0.0)) for _, item in self._outline_items()
                         if (n := item.data(0, PAGE)) is not None and 0 <= n < self.count})
        # (a point or two of margin: after a jump the view is at the bookmark's place, give or take a little)
        here = (self.page, self._view_top())
        # Al final del documento la vista no siempre llega al lugar del marcador: si no se ha movido desde el
        # último salto, se cuenta desde ese marcador, no desde donde quedó la vista.
        last = getattr(self, "_bookmark_jump", None)
        if last is not None and last[1][0] == here[0] and abs(last[1][1] - here[1]) < 1:
            here = last[0]
        if by > 0:
            ahead = [p for p in places if p > (here[0], here[1] + 2)]
            target = ahead[0] if ahead else None
        else:
            behind = [p for p in places if p < (here[0], here[1] - 2)]
            target = behind[-1] if behind else None
        if target is None:
            self.statusBar().showMessage(tr("No more bookmarks"), 3000)
            return False
        self.go_place(target[0], target[1])
        self._bookmark_jump = (target, (self.page, self._view_top()))
        return True

    def _filter_outline(self, text: str):
        """Only the bookmarks whose title has TEXT (any case), with their parents; all, without TEXT."""
        text = text.strip().casefold()

        def walk(item: QTreeWidgetItem) -> bool:
            shown = False
            for i in range(item.childCount()):
                shown = walk(item.child(i)) or shown
            mine = not text or text in item.text(0).casefold()
            item.setHidden(not (mine or shown))
            if text and shown:
                item.setExpanded(True)
            return mine or shown

        for i in range(self.outline_tree.topLevelItemCount()):
            walk(self.outline_tree.topLevelItem(i))

    def _outline_mark(self, page: int):
        """Mark the bookmark of PAGE (the last one at or before it, the deepest shown), without moving to it."""
        if self.__dict__.get("_outline_pending"):
            return  # (el árbol aún espera: al llenarse marca la página de entonces)
        best = None

        def walk(item: QTreeWidgetItem):
            nonlocal best
            n = item.data(0, PAGE)
            if n is not None and 0 <= n <= page and (best is None or n >= best.data(0, PAGE)):
                best = item
            if item.isExpanded():
                for i in range(item.childCount()):
                    walk(item.child(i))

        for i in range(self.outline_tree.topLevelItemCount()):
            walk(self.outline_tree.topLevelItem(i))
        tree = self.outline_tree
        tree.blockSignals(True)
        tree.setCurrentItem(best) if best is not None else tree.clearSelection()
        tree.blockSignals(False)

    # ----------------------------------------------------------------- editing them

    def _outline_items(self) -> list[tuple[int, QTreeWidgetItem]]:
        """Every bookmark, in order: (its level, from 1; its item)."""
        out = []

        def walk(item, level):
            out.append((level, item))
            for i in range(item.childCount()):
                walk(item.child(i), level + 1)

        for i in range(self.outline_tree.topLevelItemCount()):
            walk(self.outline_tree.topLevelItem(i), 1)
        return out

    def _outline_toc(self) -> list:
        """The tree as PyMuPDF's set_toc takes it."""
        toc = []
        for level, item in self._outline_items():
            n, top = item.data(0, PAGE), item.data(0, TOP)
            dest = dict(item.data(0, DEST) or {})
            if n is not None and n >= 0:
                dest["kind"] = pymupdf.LINK_GOTO
                dest["page"] = n
                if top is not None:
                    dest["to"] = pymupdf.Point(0, top)
            toc.append([level, item.text(0), (n + 1) if n is not None else -1, dest])
        return toc

    def write_outline(self, toc: list | None = None, message: str = "") -> bool:
        """Give the document the outline TOC (else the tree as it is), as a change of it (undone like the others);
        the bookmark chosen stays chosen."""
        toc = self._outline_toc() if toc is None else toc
        chosen = self.outline_tree.currentItem()
        place = [i for i, (_, item) in enumerate(self._outline_items()) if item is chosen]
        # (los elegidos siguen elegidos: así un cambio puede repetirse sobre ellos)
        picked = [i for i, (_, item) in enumerate(self._outline_items()) if item.isSelected()]
        # Los niveles no pueden saltar: un marcador no puede estar dos niveles por debajo del anterior.
        for i, entry in enumerate(toc):
            entry[0] = max(1, min(entry[0], (toc[i - 1][0] + 1) if i else 1))
        done = self.edit_document(lambda doc: doc.set_toc(toc), message=message or tr("Bookmarks changed"))
        if done and place:
            items = self._outline_items()
            if place[0] < len(items):
                item = items[place[0]][1]
                for parent in _parents(item):
                    parent.setExpanded(True)
                self.outline_tree.setCurrentItem(item)
        if done and len(picked) > 1:
            items = self._outline_items()
            for i in picked:
                if i < len(items):
                    items[i][1].setSelected(True)
        return done

    def selected_bookmarks(self) -> list[QTreeWidgetItem]:
        """The bookmarks chosen, in the order of the tree (the one under the cursor, if none is)."""
        found = [item for _, item in self._outline_items() if item.isSelected()]
        current = self.outline_tree.currentItem()
        return found or ([current] if current is not None else [])

    def select_all_bookmarks(self):
        self.outline_tree.expandAll()  # (los de las ramas cerradas también)
        self.outline_tree.selectAll()

    def _outline_menu(self, pos):
        tree = self.outline_tree
        item = tree.itemAt(pos)
        # (un clic derecho fuera de los elegidos elige solo ese; sobre ellos, los deja)
        if item is not None and not item.isSelected():
            tree.setCurrentItem(item)
        elif item is not None:
            tree.setCurrentItem(item, 0, QItemSelectionModel.SelectionFlag.NoUpdate)
        menu = QMenu(self)
        has = item is not None
        many = len(self.selected_bookmarks()) > 1
        menu.addAction(tr("Add a bookmark here"), self.add_bookmark).setEnabled(self.doc is not None)
        menu.addSeparator()
        menu.addAction(tr("Rename"), self.rename_bookmark).setEnabled(has and not many)
        menu.addAction(tr("Point it here"), self.point_bookmark_here).setEnabled(has and not many)
        count = len(self.selected_bookmarks())
        menu.addAction(ntr("Delete", "Delete the {count} bookmarks", count), self.delete_bookmark).setEnabled(has)
        menu.addSeparator()
        for text, how in ((tr("Move up"), "up"), (tr("Move down"), "down"), (tr("Indent"), "in"),
                          (tr("Outdent"), "out")):
            menu.addAction(text, lambda h=how: self.move_bookmark(h)).setEnabled(has)
        style = menu.addMenu(tr("Style"))
        style.setEnabled(has)
        for text, key in ((tr("Bold"), "bold"), (tr("Italic"), "italic")):
            a = style.addAction(text, lambda k=key: self.style_bookmark(k))
            a.setCheckable(True)
            a.setChecked(bool(has and (item.data(0, DEST) or {}).get(key)))
        style.addAction(tr("Colour…"), lambda: self.style_bookmark("color"))
        style.addAction(tr("No colour"), lambda: self.style_bookmark("nocolor"))
        menu.addSeparator()
        every = menu.addAction(tr("Select all bookmarks"), self.select_all_bookmarks)
        every.setShortcut(QKeySequence.StandardKey.SelectAll)  # (que se vea: la tecla la toma el árbol)
        every.setEnabled(tree.topLevelItemCount() > 0)
        menu.addAction(tr("Select none"), tree.clearSelection).setEnabled(bool(tree.selectedItems()))
        menu.addSeparator()
        menu.addAction(tr("Bookmarks from the headings…"), self.bookmarks_from_headings).setEnabled(self.doc is not None)
        menu.addSeparator()
        # (a text file, to write a long outline in an editor: see core/bookmarkfile.py)
        menu.addAction(tr("Save the bookmarks as text…"), self.save_bookmarks_text).setEnabled(
            self.doc is not None and tree.topLevelItemCount() > 0)
        menu.addAction(tr("Bookmarks from a text file…"), self.bookmarks_from_text).setEnabled(self.doc is not None)
        # (una página de índice al principio, con enlaces: see pages/contents.py)
        menu.addAction(tr("Make a contents page from them…"), self.contents_page).setEnabled(
            self.doc is not None and tree.topLevelItemCount() > 0)
        self.show_menu(menu, tree.viewport().mapToGlobal(pos))

    def _outline_hover(self, item, _column: int = 0):
        from PySide6.QtGui import QCursor

        import pymupdf

        page, top = item.data(0, PAGE), item.data(0, TOP)
        preview = self.canvas.preview()
        if not isinstance(page, int) or page < 0:
            preview.leave()
            return
        # (un enlace hecho a la medida del marcador: su página y su altura)
        link = {"kind": pymupdf.LINK_GOTO, "page": page, "to": pymupdf.Point(0, float(top or 0))}
        preview.over(-1, (id(item), page), link, QCursor.pos())
        preview.watch(self.outline_tree.viewport())

    def _view_top(self) -> float:
        """The height (in points, on the page shown) at the top of the view."""
        page = self.canvas.pages.get(self.page)
        if page is None:
            return 0.0
        return max(0.0, page.mapFromScene(self.canvas.mapToScene(0, 0)).y())

    _new_bookmark = None  # (the bookmark added whose title is being written in the panel)

    def add_bookmark(self, title: str | None = None) -> bool:
        """A bookmark of the place shown, after the one chosen (at its level), or at the end. Without TITLE, the
        panel Bookmarks opens with the new one, its title ready to be written there (Enter keeps it; Escape keeps
        the one proposed, the page's); it is written into the document when its title is closed."""
        if self.doc is None:
            return False
        self._finish_new_bookmark()  # (otro a medio escribir, antes)
        # (la etiqueta de la página mostrada, si tiene una; si no, su número)
        labels = self.page_labels() if hasattr(self, "page_labels") else []
        shown = (labels[self.page] if 0 <= self.page < len(labels) else "") or str(self.page + 1)
        proposed = tr("Page {page}", page=shown)
        item = QTreeWidgetItem([(title or proposed).strip(), shown])
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
        item.setData(0, PAGE, self.page)
        item.setData(0, TOP, self._view_top())
        item.setData(0, DEST, {})
        if title is None:
            self.outline_filter.clear()  # (que el nuevo no quede oculto por lo buscado)
        chosen = self.outline_tree.currentItem()
        self.outline_tree.blockSignals(True)
        try:
            if chosen is not None and chosen.parent() is not None:
                parent = chosen.parent()
                parent.insertChild(parent.indexOfChild(chosen) + 1, item)
            elif chosen is not None:
                self.outline_tree.insertTopLevelItem(self.outline_tree.indexOfTopLevelItem(chosen) + 1, item)
            else:
                self.outline_tree.addTopLevelItem(item)
            self.outline_tree.setCurrentItem(item)
        finally:
            self.outline_tree.blockSignals(False)
        if title is not None:
            return self.write_outline(message=tr("Bookmark added"))
        # En el panel: el marcador nuevo, con su título listo para escribir
        self.outline_dock.show()
        self.outline_dock.raise_()
        self.outline_empty.check()
        self.outline_tree.scrollToItem(item)
        self._new_bookmark = (item, proposed)
        self.outline_tree.setFocus()
        self.outline_tree.editItem(item, 0)
        self.status(tr("Write the title of the bookmark; Enter keeps it"))
        return True

    def _outline_editor_closed(self, *_):
        # Escape, o Intro sin cambiar el título: el marcador nuevo se escribe igual (después, fuera de la señal)
        if self._new_bookmark is not None:
            QTimer.singleShot(0, self, self._finish_new_bookmark)

    def _finish_new_bookmark(self) -> bool:
        """The bookmark added in the panel, written into the document with the title it has (the one proposed,
        if it was left empty)."""
        pending, self._new_bookmark = self._new_bookmark, None
        if pending is None:
            return False
        item, proposed = pending
        try:
            if not item.text(0).strip():
                self.outline_tree.blockSignals(True)
                try:
                    item.setText(0, proposed)
                finally:
                    self.outline_tree.blockSignals(False)
        except RuntimeError:  # (the panel was filled again meanwhile: the item is gone)
            return False
        return self.write_outline(message=tr("Bookmark added"))

    def _set_item(self, item: QTreeWidgetItem, values: dict):
        """Change the data of ITEM without the tree taking it for a rename (see _outline_renamed)."""
        self.outline_tree.blockSignals(True)
        try:
            for role, value in values.items():
                item.setData(0, role, value)
        finally:
            self.outline_tree.blockSignals(False)

    def rename_bookmark(self):
        item = self.outline_tree.currentItem()
        if item is not None:
            self.outline_tree.editItem(item, 0)

    def _outline_renamed(self, item: QTreeWidgetItem, column: int):
        if self._new_bookmark is not None and item is self._new_bookmark[0]:
            self._finish_new_bookmark()  # (el título del nuevo: se escribe como marcador añadido)
            return
        if column == 0 and item.text(0).strip():
            self.write_outline(message=tr("Bookmark renamed"))

    def delete_bookmark(self) -> bool:
        """The bookmarks chosen, and those under them."""
        chosen = self.selected_bookmarks()
        if not chosen:
            return False
        ids = {id(i) for i in chosen}
        # (uno bajo otro elegido se va con él)
        tops = [i for i in chosen if not any(id(p) in ids for p in _parents(i))]
        for item in tops:
            (item.parent() or self.outline_tree.invisibleRootItem()).removeChild(item)
        return self.write_outline(message=ntr("Bookmark deleted", "{count} bookmarks deleted", len(tops)))

    def point_bookmark_here(self) -> bool:
        """The bookmark chosen leads to the place shown now."""
        item = self.outline_tree.currentItem()
        if item is None:
            return False
        dest = dict(item.data(0, DEST) or {})
        for key in ("uri", "file", "nameddest"):  # (now a place in this document, not elsewhere)
            dest.pop(key, None)
        self._set_item(item, {PAGE: self.page, TOP: self._view_top(), DEST: dest})
        return self.write_outline(message=tr("Bookmark moved to page {page}", page=self.page + 1))

    def move_bookmark(self, how: str) -> bool:
        """The bookmarks chosen up or down among their siblings; in (under the one before) or out (after the
        parent). Those whose move would pass another chosen one stay, so that they keep their order."""
        chosen = self.selected_bookmarks()
        if not chosen:
            return False
        ids = {id(i) for i in chosen}
        chosen = [i for i in chosen if not any(id(p) in ids for p in _parents(i))]
        current = self.outline_tree.currentItem()
        moved = False
        for item in (reversed(chosen) if how == "down" else chosen):
            moved = self._move_one(item, how, ids) or moved
        if not moved:
            return False
        if current is not None:
            self.outline_tree.setCurrentItem(current, 0, QItemSelectionModel.SelectionFlag.NoUpdate)
        for item in chosen:
            item.setSelected(True)
        return self.write_outline(message=ntr("Bookmark moved", "{count} bookmarks moved", len(chosen)))

    def _move_one(self, item: QTreeWidgetItem, how: str, chosen: set[int]) -> bool:
        root = self.outline_tree.invisibleRootItem()
        parent = item.parent() or root
        i = parent.indexOfChild(item)
        if how == "up" and i > 0 and id(parent.child(i - 1)) not in chosen:
            parent.insertChild(i - 1, parent.takeChild(i))
        elif how == "down" and i < parent.childCount() - 1 and id(parent.child(i + 1)) not in chosen:
            parent.insertChild(i + 1, parent.takeChild(i))
        elif how == "in" and i > 0:
            before = parent.child(i - 1)
            before.addChild(parent.takeChild(i))
            before.setExpanded(True)
        elif how == "out" and parent is not root:
            grand = parent.parent() or root
            grand.insertChild(grand.indexOfChild(parent) + 1, parent.takeChild(i))
        else:
            return False
        return True

    def style_bookmark(self, key: str) -> bool:
        """The bookmarks chosen bold or italic (switched as the first of them is), in a colour (asked), or
        without one."""
        items = self.selected_bookmarks()
        if not items:
            return False
        first = dict(items[0].data(0, DEST) or {})
        colour = None
        if key == "color":
            start = QColor.fromRgbF(*first["color"][:3]) if first.get("color") else QColor("black")
            colour = colors.pick(start, self, tr("Colour"))
            if not colour.isValid():
                return False
        for item in items:
            dest = dict(item.data(0, DEST) or {})
            if key in ("bold", "italic"):
                dest[key] = not first.get(key)
            elif key == "color":
                dest["color"] = (colour.redF(), colour.greenF(), colour.blueF())
            else:
                dest.pop("color", None)
            self._set_item(item, {DEST: dest})
        return self.write_outline(message=ntr("Bookmark changed", "{count} bookmarks changed", len(items)))

    def headings(self) -> list[tuple[int, str, int, float]]:
        """The headings of the text: lines in a larger type than the body's (the most common size), the
        HEADING_LEVELS largest sizes as levels 1, 2 ...: (level, text, page, y), in reading order."""
        lines, sizes = [], Counter()
        for page in self.doc:
            for block in page.get_text("dict").get("blocks", []):
                for line in block.get("lines", []):
                    text = " ".join(s["text"] for s in line["spans"]).split()
                    if not text:
                        continue
                    size = round(max(s["size"] for s in line["spans"]), 1)
                    sizes[size] += len(text)
                    lines.append((size, " ".join(text), page.number, line["bbox"][1]))
        if not sizes:
            return []
        body = sizes.most_common(1)[0][0]
        levels = sorted((s for s in sizes if s > body * 1.15), reverse=True)[:HEADING_LEVELS]
        return [(levels.index(size) + 1, text[:200], n, y) for size, text, n, y in lines if size in levels]

    def bookmarks_from_headings(self) -> bool:
        """Bookmarks from the headings of the text (see headings), instead of those there are, or after them."""
        found = self.headings() if self.doc is not None else []
        if not found:
            self.status(tr("No heading was found: no line is in a larger type than the body"), error=True)
            return False
        toc = [[level, text, n + 1, {"kind": pymupdf.LINK_GOTO, "page": n, "to": pymupdf.Point(0, y)}]
               for level, text, n, y in found]
        if self.outline_tree.topLevelItemCount():
            answer = QMessageBox.question(
                self, tr("Bookmarks from the headings"),
                tr("Replace the bookmarks the document has with these {count}? (No: add them after them)",
                   count=len(toc)),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel)
            if answer == QMessageBox.StandardButton.Cancel:
                return False
            if answer == QMessageBox.StandardButton.No:
                toc = self._outline_toc() + toc
        return self.write_outline(toc, message=tr("Bookmarks made from {count} headings", count=len(found)))


    def _bookmarks_text_path(self) -> str:
        path = getattr(self, "path", None)
        return str(path.with_suffix(".bookmarks.txt")) if path is not None else "bookmarks.txt"

    def save_bookmarks_text(self, target: str | None = None) -> bool:
        """The bookmarks written as a text file (TARGET, else asked for), one per line (see core/bookmarkfile.py)."""
        from ..core import bookmarkfile

        if self.doc is None:
            return False
        if target is None:
            target, _ = QFileDialog.getSaveFileName(self, tr("Save the bookmarks as text"),
                                                    self._bookmarks_text_path(), tr("Text (*.txt)"))
            if not target:
                return False
        name = self.path.name if getattr(self, "path", None) is not None else ""
        try:
            with open(target, "w", encoding="utf-8") as f:
                f.write(bookmarkfile.dump(self.doc.get_toc(simple=False), self.page_labels(), name))
        except OSError as e:
            self.status(tr("Could not write {path}: {error}", path=target, error=e), error=True)
            return False
        self.status(tr("Wrote {path}", path=target))
        return True

    def bookmarks_from_text(self, source: str | None = None) -> bool:
        """The bookmarks a text file writes (SOURCE, else asked for), in place of those there are; those that keep
        their title and page keep their place and style. A wrong line is said, and nothing changes."""
        from ..core import bookmarkfile

        if self.doc is None:
            return False
        if source is None:
            source, _ = QFileDialog.getOpenFileName(self, tr("Bookmarks from a text file"),
                                                    self._bookmarks_text_path(), tr("Text (*.txt);;All files (*)"))
            if not source:
                return False
        try:
            with open(source, encoding="utf-8-sig") as f:
                text = f.read()
            toc = bookmarkfile.parse(text, self.page_labels(), self.doc.page_count, self.doc.get_toc(simple=False))
        except (OSError, UnicodeDecodeError, bookmarkfile.BookmarkError) as e:
            QMessageBox.warning(self, tr("Bookmarks from a text file"), str(e))
            return False
        return self.write_outline(toc, message=tr("Bookmarks read from {name} ({count})",
                                                  name=os.path.basename(source), count=len(toc)))


    def contents_page(self, title: str | None = None) -> bool:
        """A page of contents made of the bookmarks, put first, each line a link to its place, with a bookmark
        to it (see pages/contents.py); TITLE, else asked for. One change of the document."""
        import tempfile

        from ..pages import arrange, contents, labels, view

        toc = self.doc.get_toc(simple=False) if self.doc is not None else []
        if not toc:
            self.status(tr("The document has no bookmarks"), error=True)
            return False
        if title is None:
            title, ok = QInputDialog.getText(self, tr("Make a contents page"), tr("Its title:"), text=tr("Contents"))
            if not ok or not title.strip():
                return False
        state = self.pages_state()
        ranges = list(state.ranges)
        rect = self.doc[0].rect
        data, lines, count = contents.make(toc, self.page_labels() if ranges else None, self.count,
                                           (rect.width, rect.height), title.strip())
        handle, source = tempfile.mkstemp(suffix=".pdf")
        try:
            with os.fdopen(handle, "wb") as f:
                f.write(data)
            opening = state.opening

            def apply(pdf):
                after = contents.insert(pdf, source, lines, count, ranges, title.strip())
                if ranges:
                    labels.write_labels(pdf, after)
                # (la página de apertura, si la hay, sigue siendo la misma, ahora más adelante)
                if opening.page is not None:
                    view.write_view(pdf, dataclasses.replace(opening, page=opening.page + count))

            return self.transform(apply, page=0, message=ntr("A contents page made of the bookmarks",
                                                             "{count} contents pages made of the bookmarks", count))
        finally:
            # (guardado ya el documento: la fuente se cierra, y en Windows puede borrarse)
            arrange.forget_source(source)
            try:
                os.remove(source)
            except OSError:
                pass


class _SelectAllHere(QObject):
    """Ctrl+A in the tree of bookmarks selects them all (the window's Select all is for annotations); F2 renames
    the bookmark (the window's F2 renames the file)."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.ShortcutOverride and event.matches(QKeySequence.StandardKey.SelectAll):
            event.accept()
            return True
        plain_f2 = event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress) \
            and event.key() == Qt.Key.Key_F2 and not event.modifiers()
        if plain_f2 and event.type() == QEvent.Type.ShortcutOverride:
            event.accept()  # (the tree's, before the window's shortcut)
            return True
        if plain_f2:
            self.parent().rename_bookmark()
            return True
        # (todos, también los de las ramas cerradas, que la selección de Qt deja fuera)
        if event.type() == QEvent.Type.KeyPress and event.matches(QKeySequence.StandardKey.SelectAll):
            self.parent().select_all_bookmarks()
            return True
        return False


def _parents(item: QTreeWidgetItem) -> list[QTreeWidgetItem]:
    out = []
    while item.parent() is not None:
        item = item.parent()
        out.append(item)
    return out

