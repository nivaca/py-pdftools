"""Tabs and a split view: several documents in one window. A TabHost holds windows (MainWindow, each with its
document, its menus, its panels and its undo) as tabs, on one side or on two side by side (the split view),
so that two documents can be read beside each other. A tab is moved to the other side, or to a window of its
own, from its menu (a right click on it) or from View; File > Open in a new tab (Ctrl+T) adds one, and with
Settings > General > "Open documents in tabs" every document opened goes into a tab.

A window in a tab works as a window of its own; only its shortcuts are bound to it (they act where the focus
is, so that two windows side by side don't take each other's keys)."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QCheckBox, QMainWindow, QMenu, QMessageBox, QSplitter, QTabWidget, QWidget

from ..core import config
from ..core.interface import ntr, tr

_HOSTS: list[TabHost] = []
# Las pestañas cerradas, la última al final: (su archivo, su página), para volver a abrirlas (Ctrl+Mayús+T).
_CLOSED: list[tuple] = []
CLOSED_KEPT = 20


def _ask_close_many(parent, count: int, quitting: bool) -> tuple[bool, bool]:
    """The question of may_close_many: (close them, warn again next time)."""
    box = QMessageBox(QMessageBox.Icon.Question, "py-pdftools",
                      (ntr("{count} document is open. Quit py-pdftools and close it?",
                           "{count} documents are open. Quit py-pdftools and close them all?", count)
                       if quitting else
                       ntr("{count} document is open in this window. Close it?",
                           "{count} documents are open in this window. Close them all?", count)),
                      QMessageBox.StandardButton.Cancel, parent)
    yes = box.addButton(tr("Quit") if quitting else tr("Close all"), QMessageBox.ButtonRole.AcceptRole)
    box.setDefaultButton(yes)
    again = QCheckBox(tr("Warn me again next time"))
    again.setChecked(True)
    box.setCheckBox(again)
    box.exec()
    return box.clickedButton() is yes, again.isChecked()


# Al salir del programa, o al cerrar una ventana de pestañas, con más de un documento abierto, se pregunta antes
# (Settings > General > "Warn before closing several documents at once").
def may_close_many(parent, wins, quitting: bool = False) -> bool:
    """Whether WINS (the windows about to close, all at once) may close: with more than one document among them,
    and the setting warn_many on, the user is asked first (and may turn the warning off there)."""
    count = sum(1 for w in wins if w.path is not None)
    try:
        warn = bool(config.get("warn_many"))
    except config.ConfigError:
        warn = True
    if count < 2 or not warn:
        return True
    ok, again = _ask_close_many(parent, count, quitting)
    if ok and not again:
        try:
            config.set("warn_many", False)
        except (OSError, config.ConfigError):
            pass  # (the warning comes again next time: nothing worse)
    return ok


class TabHost(QMainWindow):
    """A window of tabs, on one side or two (see the module's text)."""

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.closing = False
        self.session_saved = False  # (while it closes, it saved its tabs as the session: see closeEvent)
        # Los dos lados de la vista dividida, desplazados juntos (véase scroll_together)
        self.together = False
        self.offset = 0  # (the pages between the two sides when they were joined)
        self._following = False
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.sides: list[QTabWidget] = [self._side(), self._side()]
        self.sides[1].hide()  # (until a tab is put there: the split view)
        self.setCentralWidget(self.splitter)
        self.resize(1360, 900)
        _HOSTS.append(self)

    def _side(self) -> QTabWidget:
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        tabs.setTabsClosable(True)
        tabs.setMovable(True)
        tabs.tabCloseRequested.connect(lambda i, t=tabs: t.widget(i).close())
        tabs.currentChanged.connect(lambda _i: self._title())
        # (the tab put in front takes the focus: its shortcuts act only inside it)
        tabs.currentChanged.connect(lambda _i, t=tabs: t.currentWidget() is not None and focus_inside(t.currentWidget()))
        tabs.tabBar().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        tabs.tabBar().customContextMenuRequested.connect(lambda pos, t=tabs: self._menu(t, pos))
        tabs.tabBar().setElideMode(Qt.TextElideMode.ElideRight)  # (long names shortened at the end)
        # (pages dragged over a tab bring it to the front, to drop them in its thumbnails)
        tabs.tabBar().setChangeCurrentOnDrag(True)
        tabs.tabBar().setAcceptDrops(True)
        tabs.tabBar().installEventFilter(self)  # (middle click closes the tab)
        self.splitter.addWidget(tabs)
        return tabs

    def eventFilter(self, obj, event):
        # Un clic con el botón del medio sobre una pestaña la cierra, como en los navegadores
        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.MiddleButton:
            tabs = next((t for t in self.sides if t.tabBar() is obj), None)
            index = obj.tabAt(event.position().toPoint()) if tabs is not None else -1
            if index >= 0:
                tabs.widget(index).close()
                return True
        return super().eventFilter(obj, event)

    def close_others(self, keep, right_only: bool = False) -> int:
        """Close the tabs but KEEP (with RIGHT_ONLY, only those to its right on its side); how many closed.
        Each asks for its changes not saved; one that stays stops nothing."""
        tabs = self.side_of(keep)
        if right_only:
            others = [tabs.widget(i) for i in range(tabs.indexOf(keep) + 1, tabs.count())]
        else:
            others = [w for w in self.windows() if w is not keep]
        return sum(1 for w in others if w.close())

    # ----------------------------------------------------------------- the windows in it

    def windows(self) -> list:
        return [t.widget(i) for t in self.sides for i in range(t.count())]

    def side_of(self, win) -> QTabWidget | None:
        return next((t for t in self.sides if t.indexOf(win) >= 0), None)

    def current(self):
        """The window of the tab in use (that with the focus, or the one in front on the left)."""
        for win in self.windows():
            if win.isAncestorOf(self.focusWidget()) if self.focusWidget() is not None else False:
                return win
        return self.sides[0].currentWidget() or self.sides[1].currentWidget()

    def add(self, win, side: int = 0, front: bool = True):
        """WIN as a tab, on SIDE (0, the left; 1, the right)."""
        win.host = self
        win.setWindowFlags(Qt.WindowType.Widget)
        win.menuBar().setNativeMenuBar(False)
        keep_shortcuts_inside(win)
        tabs = self.sides[side]
        index = tabs.addTab(win, self._tab_text(win))
        tabs.setTabToolTip(index, self._tab_tip(win))
        win.windowTitleChanged.connect(lambda _t, w=win: self._retitle(w))
        # (cada pestaña, al desplazarse, arrastra la del otro lado si van juntas)
        win.canvas.verticalScrollBar().valueChanged.connect(lambda _v, w=win: self._follow(w))
        tabs.show()
        win.show()
        self.tab_bars()
        if front:
            self.show_window(win)

    def show_window(self, win):
        tabs = self.side_of(win)
        if tabs is not None:
            tabs.setCurrentWidget(win)
        self.show()
        self.raise_()
        self.activateWindow()
        focus_inside(win)
        self._title()

    def take(self, win):
        """WIN out of its tab (it stays as it is, hidden)."""
        tabs = self.side_of(win)
        if tabs is not None:
            tabs.removeTab(tabs.indexOf(win))
        win.host = None
        for act in win.findChildren(QAction):
            if act.shortcutContext() == Qt.ShortcutContext.WidgetWithChildrenShortcut:
                act.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
                win.removeAction(act)
        win.setParent(None)
        win.setWindowFlags(Qt.WindowType.Window)
        self._tidy()

    def window_closed(self, win):
        """WIN closed itself (its Close, or the tab's ×): its tab goes; the window too, with the last."""
        if win.path is not None:
            _CLOSED.append((win.path, win.page))
            del _CLOSED[:-CLOSED_KEPT]
        tabs = self.side_of(win)
        if tabs is not None:
            tabs.removeTab(tabs.indexOf(win))
        win.host = None
        # (out of this window, hidden, as a window closed by itself stays: it must not go when this one is deleted)
        win.setParent(None)
        win.setWindowFlags(Qt.WindowType.Window)
        win.hide()
        self._tidy()

    def _tidy(self):
        # (a side left without tabs is hidden: the split view ends; with none at all, the window goes)
        if not self.sides[0].count() and self.sides[1].count():
            while self.sides[1].count():
                w = self.sides[1].widget(0)
                text = self.sides[1].tabText(0)
                self.sides[1].removeTab(0)
                self.sides[0].addTab(w, text)
        self.sides[1].setVisible(bool(self.sides[1].count()))
        self.tab_bars()
        if not self.windows() and not self.closing:
            self.close()
        else:
            self._title()

    def tab_bars(self):
        """The tabbars hidden while there is only one tab, unless Settings > General > Show the tabbar
        with only one document says otherwise; with the view split, always shown (each side's tab has its
        menu there, to bring it back)."""
        from ..core import config

        try:
            lone = bool(config.get("lone_tab"))
        except config.ConfigError:
            lone = False
        split = bool(self.sides[1].count())
        for tabs in self.sides:
            tabs.setTabBarAutoHide(not (lone or split))
        if not split and self.together:
            self.scroll_together(False)  # (one side only: nothing to follow)
        self._show_together()

    # ----------------------------------------------------------------- the two sides scrolled together

    def pair(self):
        """The documents in view on each side of the split view (left, right); None without it."""
        left, right = self.sides[0].currentWidget(), self.sides[1].currentWidget()
        return (left, right) if left is not None and right is not None and self.sides[1].isVisible() else None

    def scroll_together(self, on: bool) -> bool:
        """The two sides of the split view scrolled together (ON), page by page, keeping the pages between them
        as they are now (a translation beside its original); or each alone again. Whether it changed."""
        pair = self.pair()
        if on and (pair is None or any(w.doc is None for w in pair)):
            self._show_together()
            return False
        self.together = on
        if on:
            self.offset = pair[1].page - pair[0].page
        self._show_together()
        return True

    def _show_together(self):
        # (la casilla de cada pestaña, igual a la de la ventana, y activa solo con la vista dividida)
        split = self.pair() is not None
        for win in self.windows():
            act = win.__dict__.get("a_scroll_together")
            if act is None:
                continue
            act.blockSignals(True)
            act.setChecked(self.together)
            act.setEnabled(split)
            act.blockSignals(False)

    def _follow(self, win):
        """WIN was scrolled: followed once the event is over (its page is set after the scroll bar moves)."""
        if not self.together or self._following:
            return
        self._leader = win
        if self.__dict__.get("_follow_timer") is None:
            from PySide6.QtCore import QTimer

            self._follow_timer = QTimer(self, singleShot=True, interval=0)
            self._follow_timer.timeout.connect(self._follow_leader)
        self._follow_timer.start()

    def _follow_leader(self):
        try:
            self._follow_now(self._leader)
        except RuntimeError:  # (its tab was closed meanwhile)
            pass

    def _follow_now(self, win):
        """The document on the other side of WIN goes to the same place, the offset kept (the page given by the
        offset, at the same share of its height)."""
        if not self.together:
            return
        pair = self.pair()
        if pair is None or win not in pair:
            return
        other = pair[1] if win is pair[0] else pair[0]
        if win.doc is None or other.doc is None:
            return
        page = win.page + (self.offset if win is pair[0] else -self.offset)
        if not 0 <= page < other.count:
            return  # (past the end of the other: it waits there)
        # La misma parte de la página, en proporción: las páginas de los dos pueden ser de tamaños distintos
        mine, theirs = win.canvas.pages.get(win.page), other.canvas.pages.get(page)
        if mine is None or theirs is None:
            return
        share = win._resume_top() / max(mine.rect().height(), 1)
        top = share * theirs.rect().height()
        if other.page == page and abs(other._resume_top() - top) < 1:
            return  # (already there)
        self._following = True
        try:
            other.go_place(page, top, remember=False)
        finally:
            self._following = False

    # ----------------------------------------------------------------- moving tabs

    def move_to_other_side(self, win) -> bool:
        """WIN to the other side (the split view begins or ends); not the only tab."""
        tabs = self.side_of(win)
        if tabs is None or len(self.windows()) < 2:
            return False
        other = self.sides[1] if tabs is self.sides[0] else self.sides[0]
        text = tabs.tabText(tabs.indexOf(win))
        tabs.removeTab(tabs.indexOf(win))
        other.addTab(win, text)
        other.show()
        win.show()
        other.setCurrentWidget(win)
        self._tidy()
        if not self.sides[1].count():
            self.sides[1].hide()
        else:
            self.splitter.setSizes([1, 1])
        return True

    def detach(self, win):
        """WIN to a window of its own."""
        geometry = self.geometry()
        self.take(win)
        win.setGeometry(geometry.translated(40, 40))
        win.show()
        win.raise_()
        win.activateWindow()

    def switch_to(self, n: int) -> bool:
        """The tab N (from 1, left side first, then the right); 9 is always the last, as in Okular."""
        wins = self.windows()
        if not wins:
            return False
        win = wins[-1] if n == 9 else (wins[n - 1] if n <= len(wins) else None)
        if win is None:
            return False
        self.show_window(win)
        return True

    def step(self, win, by: int) -> bool:
        """The tab after WIN's (BY 1) or before it (-1), in the order of switch_to, going round."""
        wins = self.windows()
        if len(wins) < 2 or win not in wins:
            return False
        self.show_window(wins[(wins.index(win) + by) % len(wins)])
        return True

    def _menu(self, tabs: QTabWidget, pos):
        index = tabs.tabBar().tabAt(pos)
        if index < 0:
            return
        self.tab_menu(tabs, tabs.widget(index)).exec(tabs.tabBar().mapToGlobal(pos))

    def tab_menu(self, tabs: QTabWidget, win) -> QMenu:
        """The menu of WIN's tab (its right click)."""
        menu = QMenu(self)
        other = menu.addAction(tr("Move to other split view"), lambda: self.move_to_other_side(win))
        other.setEnabled(len(self.windows()) > 1)
        menu.addAction(tr("Move to a window of its own"), lambda: self.detach(win))
        menu.addAction(win.a_second_view)
        win.a_second_view.setEnabled(win.doc is not None)
        menu.addAction(win.a_scroll_together)
        menu.addSeparator()
        # (la carpeta del documento, con él elegido: core/reveal.py)
        menu.addAction(tr("Open the folder it is in"), win.reveal_document).setEnabled(win.path is not None)
        # El mismo Renombrar de Archivo > Este archivo (sin atajo de teclado)
        menu.addAction(tr("Rename…"), lambda: win.rename_file()).setEnabled(win.path is not None)
        menu.addAction(tr("Close"), win.close)
        many = len(self.windows()) > 1
        menu.addAction(tr("Close the other tabs"), lambda: self.close_others(win)).setEnabled(many)
        menu.addAction(tr("Close the tabs to the right"), lambda: self.close_others(win, right_only=True)) \
            .setEnabled(tabs.indexOf(win) < tabs.count() - 1)
        return menu

    # ----------------------------------------------------------------- titles

    @staticmethod
    def _tab_text(win) -> str:
        if win.path is None:
            return tr("No document")
        # Un asterisco tras el nombre: el documento tiene cambios sin guardar
        return win.path.name + (" *" if win.isWindowModified() else "")

    @staticmethod
    def _tab_tip(win) -> str:
        if win.path is None:
            return ""
        return str(win.path) + ("\n" + tr("Changes not saved") if win.isWindowModified() else "")

    def _retitle(self, win):
        tabs = self.side_of(win)
        if tabs is not None:
            i = tabs.indexOf(win)
            tabs.setTabText(i, self._tab_text(win))
            tabs.setTabToolTip(i, self._tab_tip(win))
        self._title()

    def _title(self):
        win = self.current()
        if win is not None:
            # (el título lleva el [*] de Qt: el asterisco sale si esta ventana se marca como cambiada)
            self.setWindowTitle(win.windowTitle())
            self.setWindowModified(win.isWindowModified())

    def closeEvent(self, event):
        from . import _QUITTING

        # (Quit asked already, for all the windows)
        if not _QUITTING and not may_close_many(self, self.windows()):
            event.ignore()
            return
        # Si no queda otra ventana abierta, los documentos de todas sus pestañas son la sesión que se abrirá otra vez
        # (cada pestaña, al cerrarse, guardaba solo el suyo: la última dejaba uno). Quit ya la guardó.
        if not _QUITTING:
            from . import save_session
            from .window import _WINDOWS

            mine = self.windows()
            if not any(w.is_open() for w in _WINDOWS if w not in mine):
                save_session([w.path for w in mine if w.path is not None and w.twin_of is None])
                self.session_saved = True
        # Cada pestaña se cierra como una ventana (y pregunta por lo que no se guardó); si una se queda, todo se queda.
        self.closing = True
        try:
            for win in list(self.windows()):
                if not win.close():
                    event.ignore()
                    return
        finally:
            self.closing = False
            self.session_saved = False  # (a tab that stayed: the window stays, and the next close saves again)
        if self in _HOSTS:
            _HOSTS.remove(self)
        super().closeEvent(event)


def host_for_new_tab(near=None) -> TabHost:
    """The window of tabs a new tab goes to: NEAR's (wrapped in one, if it is a window by itself), else the last
    shown, else a new one."""
    if near is not None:
        if near.host is not None:
            return near.host
        host = TabHost()
        host.setGeometry(near.geometry())
        near_shown = near.isVisible()
        host.add(near)
        if near_shown:
            host.show()
        return host
    for host in reversed(_HOSTS):
        if host.isVisible():
            return host
    return TabHost()


def open_in_tab(path=None, near=None):
    """A new tab (with the document at PATH, a path or 'book.pdf#page=3'), beside NEAR's or in the last window
    of tabs; an empty tab there takes it instead."""
    from pathlib import Path

    from .navigation import split_place
    from .window import _WINDOWS, MainWindow

    host = host_for_new_tab(near)
    win = next((w for w in host.windows() if w.path is None), None) if path is not None else None
    if win is None:
        # La ventana preparada en segundo plano, si la hay (véase gui.take_spare): hacer una nueva costaba unos
        # 100 ms de cada documento abierto desde fuera
        from . import take_spare

        win = take_spare() or MainWindow()
        _WINDOWS.append(win)
        host.add(win)
    if path is not None:
        file, place = split_place(str(path))
        win.open_path(Path(file), place)
    host.show_window(win)
    return win


def reopen_closed(near=None):
    """The last tab closed, again in a tab (near NEAR), at the page it was left at; None if there is none."""
    while _CLOSED:
        path, page = _CLOSED.pop()
        if path.exists():
            return open_in_tab(f"{path}#page={page + 1}", near=near)
    return None


def apply_tab_bars():
    """The setting of the tabbars, in every window of tabs (when it changes)."""
    for host in list(_HOSTS):
        host.tab_bars()


def focus_inside(win):
    """The focus given to WIN's page (or to WIN itself, empty: its page is hidden then), never left on the window
    of tabs, where the shortcuts of the tab (Ctrl+Q among them) don't reach."""
    if win.canvas.isVisibleTo(win):
        # (shown, or to be shown with the tab: Qt gives it the focus then)
        win.canvas.setFocus()
        return
    # Sin documento la vista está oculta: el foco va a la pantalla de inicio (su lista), como en una ventana sola
    start = win.__dict__.get("start")
    if start is not None and start.isVisibleTo(win):
        target = next((w for w in start.findChildren(QWidget)
                       if w.focusPolicy() & Qt.FocusPolicy.TabFocus and w.isVisibleTo(win)), None)
        if target is not None:
            target.setFocus()
            return
    # (nothing there takes it: the window of the tab itself, so that its shortcuts still act)
    win.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    win.setFocus()


def keep_shortcuts_inside(win, part=None):
    """The shortcuts of WIN (of PART of it, if given: one made after it became a tab) act only where the focus
    is: see the module's text."""
    for act in (part or win).findChildren(QAction):
        if act.shortcuts():
            act.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            win.addAction(act)
