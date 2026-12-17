"""La pantalla de inicio, como la de Evince: una ventana sin documento muestra los documentos recientes, cada uno
con el dibujo de su primera página, su título y su autor; un clic lo abre. Los dibujos se hacen de uno en uno,
después de mostrarse la pantalla, para que una lista larga no la retrase; un archivo que ya no está no aparece."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from PySide6 import QtGui
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QPushButton, QVBoxLayout, QWidget,
)

from ..core.interface import N_, tr

PICTURE = 160  # pixels: the longer side of each first page
# Lo que se puede hacer sin documento, como en la pantalla de inicio de PDFCraft: (acción de la ventana, nombre corto)
TASKS = (("a_open", N_("Open")), ("a_combine", N_("Combine files")), ("a_images", N_("PDF from pictures")),
         ("a_from_document", N_("From a document")), ("a_steps", N_("Run steps")))
_SEEN: dict[tuple[str, float], tuple[QImage | None, str, str]] = {}  # ((path, mtime): picture, title, author)
_COUNTS: dict[tuple[str, float], int] = {}  # ((path, mtime): how many pages)


def _ratio() -> float:
    """Pixels of the screen to each logical pixel (2 at a scale of 2): the covers are drawn with that many, or
    Qt doubles them, blurred."""
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance()
    return max(1.0, app.devicePixelRatio()) if app is not None else 1.0


def first_page(path: Path) -> tuple[QImage | None, str, str]:
    """The first page of PATH drawn small, its title and its author (from its metadata; the title, the file's name
    if it has none). No picture if it is locked by a password or can't be read."""
    key = (str(path), path.stat().st_mtime)
    if key in _SEEN:
        return _SEEN[key]
    title, author, image = path.stem, "", None
    try:
        with pymupdf.open(path) as doc:
            if not doc.needs_pass:
                meta = doc.metadata or {}
                title = (meta.get("title") or "").strip() or path.stem
                author = (meta.get("author") or "").strip()
                _COUNTS[key] = doc.page_count
                if doc.page_count:
                    page = doc[0]
                    scale = PICTURE * _ratio() / max(page.rect.width, page.rect.height, 1)
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False, annots=True)
                    image = QImage(pix.samples, pix.width, pix.height, pix.stride,
                                   QImage.Format.Format_RGB888).copy()
    except Exception:  # (dañado, o no es un PDF: solo el nombre)
        pass
    _SEEN[key] = (image, title, author)
    return _SEEN[key]


def page_count(path: Path) -> int:
    """How many pages PATH has (0 if unknown), as first_page read it."""
    try:
        return _COUNTS.get((str(path), path.stat().st_mtime), 0)
    except OSError:
        return 0


def framed(image: QImage | None, read: float | None = None) -> QIcon:
    """IMAGE on a square of PICTURE pixels, with a thin frame (a grey page if there is none); READ (0 to 1), how
    far it was read, as a thin bar along its foot (as KOReader's covers)."""
    ratio = _ratio()
    # (en píxeles de la pantalla, y dibujado en píxeles lógicos: las medidas de abajo no cambian)
    canvas = QPixmap(round((PICTURE + 8) * ratio), round((PICTURE + 8) * ratio))
    canvas.setDevicePixelRatio(ratio)
    canvas.fill(Qt.GlobalColor.transparent)
    side = PICTURE + 8  # (the logical side of the canvas)
    p = QPainter(canvas)
    if image is None:
        w, h = round(PICTURE * 0.72), PICTURE
        x, y = (side - w) // 2, (side - h) // 2
        p.fillRect(x, y, w, h, QColor("#d8d8d8"))
    else:
        # (a picture drawn at the screen's ratio: shown at its logical size, with all its pixels)
        image = QImage(image)
        image.setDevicePixelRatio(max(1.0, round(max(image.width(), image.height()) / PICTURE, 1)))
        w, h = round(image.width() / image.devicePixelRatio()), round(image.height() / image.devicePixelRatio())
        x, y = (side - w) // 2, (side - h) // 2
        p.drawImage(x, y, image)
    p.setPen(QColor(0, 0, 0, 90))
    p.drawRect(x, y, w - 1, h - 1)
    if read is not None:
        # (la barra de lo leído, sobre el pie de la página)
        p.fillRect(x, y + h - 5, w, 5, QColor(0, 0, 0, 60))
        p.fillRect(x, y + h - 5, round(w * max(0.0, min(1.0, read))), 5, QColor("#1e88e5"))
    p.end()
    return QIcon(canvas)


class StartScreen(QWidget):
    """The recent documents of WINDOW, as pictures: opened is emitted with the path clicked."""

    opened = Signal(Path)
    forget = Signal(Path)

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window_ = window
        self.title = QLabel(tr("Recent documents"))
        font = self.title.font()
        font.setPointSizeF(font.pointSizeF() * 1.3)
        self.title.setFont(font)
        # (la primera vez: también dónde está el manual y cómo hallar cualquier orden)
        self.empty = QLabel()
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.grid = QListWidget()
        self.grid.setAccessibleName(tr("Recent documents"))
        self.grid.setViewMode(QListWidget.ViewMode.IconMode)
        self.grid.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.grid.setMovement(QListWidget.Movement.Static)
        self.grid.setIconSize(QSize(PICTURE + 8, PICTURE + 8))
        self.grid.setGridSize(QSize(PICTURE + 60, PICTURE + 80))
        self.grid.setWordWrap(True)
        self.grid.setTextElideMode(Qt.TextElideMode.ElideNone)  # (the title and the author, in two lines)
        self.grid.setSpacing(8)
        self.grid.setFrameShape(QListWidget.Shape.NoFrame)
        # (un clic abre, como un enlace; Intro también)
        self.grid.itemClicked.connect(self._open)
        self.grid.itemActivated.connect(self._open)
        self.grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self._menu)
        # (vaciar la lista, como Archivo ▸ Abrir reciente ▸ Vaciar la lista: en todas las ventanas)
        self.clear = QPushButton(tr("Clear the list"))
        self.clear.setToolTip(tr("Forget the recent documents (the files stay where they are)"))
        self.clear.clicked.connect(self._clear)
        head = QHBoxLayout()
        head.addWidget(self.title)
        head.addStretch(1)
        head.addWidget(self.clear)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 12)
        # (las tareas, en una fila arriba; se hacen al primer refresh, cuando las acciones de la ventana existen)
        self.tasks = QHBoxLayout()
        self.task_buttons: dict[str, QPushButton] = {}
        lay.addLayout(self.tasks)
        lay.addLayout(head)
        lay.addWidget(self.grid, 1)
        lay.addWidget(self.empty, 1)
        self._waiting: list[QListWidgetItem] = []
        self.timer = QTimer(self, singleShot=True, interval=0)
        self.timer.timeout.connect(self._draw_next)

    def _make_tasks(self):
        """The buttons of the tasks, each running its command of the menus (and greyed when it can't be used)."""
        # (la ventana nueva muestra esta pantalla antes de tener sus menús: los botones, cuando existan sus acciones)
        if getattr(self.window_, TASKS[0][0], None) is None:
            return
        for name, text in TASKS:
            act = getattr(self.window_, name, None)
            if act is None or name in self.task_buttons:
                continue
            b = QPushButton(act.icon(), tr(text))
            b.setToolTip(act.toolTip() or act.text().replace("&", ""))
            b.clicked.connect(act.trigger)
            b.setEnabled(act.isEnabled())
            act.changed.connect(self._tasks_changed)  # (un método: véase qt-lambda)
            self.task_buttons[name] = b
            self.tasks.addWidget(b)
        self.tasks.addStretch(1)

    def _tasks_changed(self):
        for name, b in self.task_buttons.items():
            act = getattr(self.window_, name, None)
            if act is not None:
                b.setEnabled(act.isEnabled())

    def refresh(self, recent: bool | None = None):
        """The list again, from the recent files (those still there); the pictures come one by one. RECENT:
        whether to list them (by default, as the setting start_screen says); without them, only the tasks and
        how to open a document, and nothing is read nor drawn."""
        if not self.task_buttons:
            self._make_tasks()
        self.grid.clear()
        self._waiting = []
        if recent is None:
            from ..core import config

            recent = bool(config.get("start_screen"))
        # (la primera vez: también dónde está el manual y cómo hallar cualquier orden)
        from PySide6.QtGui import QKeySequence

        from .toolbars import with_key

        # (las teclas como son ahora: un perfil de teclas, o Configuración > Atajos, puede haberlas cambiado)
        palette = getattr(self.window_, "a_palette", None)
        keys = palette.shortcut().toString(QKeySequence.SequenceFormat.NativeText) if palette is not None else ""
        help_line = (tr("New here? Help ▸ User manual explains it all; {key} finds any command by its name.", key=keys)
                     if keys else tr("New here? Help ▸ User manual explains it all; Help ▸ Find a command… finds "
                                     "any command by its name."))
        open_line = tr("Open a document with {command}, or drop it here.",
                       command=with_key(tr("File ▸ Open"), getattr(self.window_, "a_open", None)))
        if not recent:  # Sin los recientes (el ajuste): ni la lista ni sus dibujos, que retrasaban el arranque
            self.empty.setText(open_line + "\n\n" + help_line)
            for widget in (self.grid, self.title, self.clear):
                widget.setVisible(False)
            self.empty.setVisible(True)
            return
        self.empty.setText(tr("No recent documents. Open one with {command}, or drop it here.",
                              command=with_key(tr("File ▸ Open"), getattr(self.window_, "a_open", None))) + "\n\n"
                           + help_line)
        # Los fijados primero (en el orden de los recientes), como en la página de inicio de SumatraPDF
        pinned = self.pinned()
        recent = [p for p in self.window_.recent_files() if p.is_file()]
        recent = [p for p in recent if str(p) in pinned] + [p for p in recent if str(p) not in pinned]
        for path in recent:
            item = QListWidgetItem(framed(None), path.stem)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(str(path))
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
            self.grid.addItem(item)
            self._waiting.append(item)
        has = self.grid.count() > 0
        self.grid.setVisible(has)
        self.title.setVisible(has)
        self.clear.setVisible(has)
        self.empty.setVisible(not has)
        self.timer.start()

    def confirm_clear(self) -> bool:
        """Whether to forget the recent documents (asked first: the list can't be had back)."""
        from PySide6.QtWidgets import QMessageBox

        return QMessageBox.question(self, tr("Clear the list"),
                                    tr("Forget all the recent documents? The files stay where they are.")) \
            == QMessageBox.StandardButton.Yes

    def _clear(self):
        from .window import _WINDOWS

        # Se pregunta antes: la lista no se puede recuperar
        if not self.confirm_clear():
            return
        # (la suya primero, y las demás ventanas, que comparten la lista)
        for win in [self.window_, *[w for w in list(_WINDOWS) if w is not self.window_]]:
            win.clear_recent()
        self.refresh()

    def _draw_next(self):
        while self._waiting:
            item = self._waiting.pop(0)
            try:
                path = Path(item.data(Qt.ItemDataRole.UserRole))
            except RuntimeError:  # (the list was made again)
                continue
            try:
                image, title, author = first_page(path)
            except OSError:
                continue
            # Cuánto se leyó: la página guardada de su lugar, de cuántas
            count = page_count(path)
            place = self.window_._places().get(self.window_._file_key(path))
            at = place[0] + 1 if isinstance(place, list) and place and isinstance(place[0], int) else 0
            read = at / count if at and count else None
            item.setIcon(framed(image, read))
            # (un título o un autor muy largo, acortado: la celda tiene sitio para unas tres líneas)
            short = title if len(title) <= 48 else title[:46].rstrip() + "…"
            who = author if len(author) <= 30 else author[:28].rstrip() + "…"
            mark = "📌 " if str(path) in self.pinned() else ""
            lines = [mark + short] + ([who] if who else [])
            if read is not None:
                lines.append(tr("page {page} of {count}", page=at, count=count))
            item.setText("\n".join(lines))
            # Título y autor salen del documento: la ayuda se da como texto, no como HTML.
            tip = f"{title}\n{author}\n{path}" if author else f"{title}\n{path}"
            item.setToolTip(QtGui.Qt.convertFromPlainText(tip))
            break
        if self._waiting:
            self.timer.start()

    def _open(self, item: QListWidgetItem):
        self.opened.emit(Path(item.data(Qt.ItemDataRole.UserRole)))

    def _in_tab(self, path: Path):
        from .tabs import open_in_tab

        open_in_tab(path, near=self.window_)

    def _menu(self, pos):
        item = self.grid.itemAt(pos)
        if item is None:
            return
        menu = QMenu(self)
        menu.addAction(tr("Open"), lambda: self._open(item))
        path = Path(item.data(Qt.ItemDataRole.UserRole))
        # (en una pestaña nueva, y su carpeta en el gestor de archivos)
        menu.addAction(tr("Open in a new tab"), lambda: self._in_tab(path))
        menu.addAction(tr("Open the folder it is in"), lambda: self.window_.reveal_file(path))
        menu.addAction(tr("Remove from the list"), lambda: self.forget.emit(path))
        if str(path) in self.pinned():
            menu.addAction(tr("Unpin"), lambda: self.pin(path, False))
        else:
            menu.addAction(tr("Pin to the top"), lambda: self.pin(path, True))
        menu.exec(self.grid.viewport().mapToGlobal(pos))
        menu.deleteLater()

    # ----------------------------------------------------------------- pinned documents

    def pinned(self) -> list[str]:
        """The paths pinned to the top of the list."""
        return pinned_paths(self.window_.settings)

    def pin(self, path: Path, on: bool) -> None:
        """PATH pinned to the top of the list (ON), or no longer."""
        import json

        kept = [p for p in self.pinned() if p != str(path)] + ([str(path)] if on else [])
        self.window_.settings.setValue("pinned_recent", json.dumps(kept))
        self.refresh()
        self.window_._fill_recent_menu()  # (File > Open recent too)


def pinned_paths(settings) -> list[str]:
    """The paths pinned to the top of the recent documents (on the start screen and in File > Open recent)."""
    import json

    try:
        found = json.loads(str(settings.value("pinned_recent", "[]")))
    except ValueError:
        return []
    return [p for p in found if isinstance(p, str)] if isinstance(found, list) else []
