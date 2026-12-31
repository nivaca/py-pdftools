"""The main window: the pages of a PDF (thumbnails on the left; the pages, one
under the other, in the middle) with their annotations, and the panel of the
annotations on the right: the list of them (searched and filtered) and the
one selected, with its comment, tags, replies and review status."""

from __future__ import annotations

import dataclasses
import json
import time
import uuid
from collections import Counter
from pathlib import Path

import pymupdf
from PySide6.QtCore import QByteArray, QEvent, QItemSelection, QItemSelectionModel, QObject, QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QImage, QKeySequence, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDialog, QDockWidget, QFileDialog, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
    QSlider, QSplitter, QStackedWidget, QToolBar, QToolButton, QVBoxLayout, QWidget,
)

from .. import __version__

from ..core import config, conform, interface

from ..annotate import annots, exchange, recovery, search, settings
from ..annotate.annots import (
    ANNOTATING, FILLED, KINDS, MARKUP, NAMES, STAMPS, STATES, TEXTUAL, AnnotateError, Annotation, PasswordError, Rect, Reply,
    date_text,
)
from ..core.interface import N_, ntr, tr
from . import colors, commandkeys
from .canvas import GAP, PageCanvas, page_image
from .colors import color_name, colors_menu, swatch, swatches
from .files import FilesMixin, ask_save
from .hint import HintOverlay
from . import reading
from .textselect import TEXT_SELECT
from .editing import EditPdfMixin
from .lateread import LateReadMixin
from .ocring import OcrMixin
from .navigation import NavigationMixin, SelectAllPages
from .forming import FormMixin
from . import appearance
from .linking import LinkEditMixin
from .signing import SignMixin
from .toolbars import ToolbarsMixin
from .watching import WatchMixin
from .attachments import AttachmentsMixin
from .layers import LayersMixin
from .pictures import PicturesMixin
from .snapshots import SnapshotsMixin
from .syncing import SyncingMixin
from .asking import AskingMixin
from .objects import ObjectsMixin
from .history import HistoryMixin
from .outline import OutlineMixin
from .thisfile import ThisFileMixin
from .results import ResultsMixin
from .imposing import ImposeMixin
from .paging import PagesMixin
from .redacting import RedactMixin
from .working import DocState, WorkingMixin
from .storing import StorageMixin
from .pressing import PressMixin
from .finder import FindDialog
from .listing import AnnotationModel, Panel
from .paint import paint
from .prefs import SettingsDialog
from .props import PropertiesDialog
from .renderer import renderer
from .modes import TIPS, TITLES, Mode
from .stamps import text_stamp
from .state import State

RECENT_KEPT = 30  # (documents kept in the list, whatever File ▸ Open recent shows: see recent_count)


def recent_count() -> int:
    """How many documents File ▸ Open recent shows (Settings > Documents)."""
    try:
        return max(0, min(int(appearance.value("recent")), RECENT_KEPT))
    except (TypeError, ValueError):
        return 10
AUTHOR = '<a href="https://nicolasvaughan.org">Nicolas Vaughan</a>'
THUMB_SIZES = (60, 300, 112)  # the height of the thumbnails: smallest, largest, usual
# thumbnails kept at most (those farthest from the ones in view are forgotten, and made again if the list
# comes back to them): about 40 MB, whatever the length of the document
MAX_THUMBS = 400
ALL_THUMBS = False  # (the memory profile 'all': every thumbnail is made, not only those near view)
DISK_THUMBS = False  # (the thumbnails kept on disk too: Settings > Performance, see core/thumbcache.py)
DISK_SLICE = 0.012  # seconds of looking for thumbnails on disk at each turn of the event loop
# the tools: (name, freedesktop icon, tooltip), in groups; besides select, hand and eraser, they are the
# kinds of annotations they make (annots.KINDS)
TOOLS = [
    [("select", "edit-select", N_("Select, move and resize annotations; drag around them to select several")),
     ("objects", "pdftools-objects", N_("Select objects of the page itself (text blocks, pictures, drawings): move "
                                        "them, resize them, delete them, change their colour; right-click for more")),
     ("selecttext", "edit-select-text", N_("Select text: drag over it (Alt+drag: a column; across pages too), "
                                           "double-click a word, triple-click a line, Shift+click to extend; "
                                           "Ctrl+C copies it, right-click for more")),
     ("hand", "transform-browse", N_("Dragging moves the pages in the window")),
     ("zoomarea", "zoom-select", N_("Zoom to area: drag a frame on a page to zoom to it; a click zooms in there")),
     ("magnifier", "pdftools-magnifier", N_("Magnifier: hold the mouse button down on a page to see that part of it "
                                            "three times nearer")),
     ("snapshot", "pdftools-snapshot", N_("Picture of an area: drag a frame on a page to copy it as a picture, save "
                                          "it, or copy its text")),
     ("eraser", "draw-eraser", N_("Drag over annotations to erase them (over a drawing, only what is touched)"))],
    [("highlight", "draw-highlight", N_("Drag over text to highlight it")),
     ("area", "highlight-area", N_("Drag on the page to highlight a region (a picture, a table, a scanned page)")),
     ("underline", "format-text-underline", N_("Drag over text to underline it")),
     ("strikeout", "format-text-strikethrough", N_("Drag over text to strike it out")),
     ("squiggly", "format-text-underline-squiggle", N_("Drag over text to underline it with a wavy line")),
     ("caret", "insert-text", N_("Click where text should be inserted, and write it")),
     ("replace", "replace-text", N_("Drag over text to replace it: it is struck out, and the new text written at "
                                    "its end"))],
    [("note", "note", N_("Click on the page to add a note")),
     ("freetext", "draw-text", N_("Drag a box on the page (or click) to write a text in it")),
     ("callout", "draw-callout", N_("Press on the place to point at, and drag to where its text goes")),
     ("typewriter", "typewriter", N_("Click on the page and write there, as with a typewriter: no box, no "
                                     "border")),
     ("signature", "signature", N_("Click where your signature goes (drawn once by hand, or a picture of it: "
                                   "right-click the tool to change it)")),
     ("attachment", "mail-attachment", N_("Click where a file is to be attached, and choose it")),
     ("mark", "check-mark", N_("Click to put a check mark, a cross, a dot or a dash, as on a form (right-click "
                               "the tool to choose it)")),
     ("stamp", "stamp", N_("Click on the page to put a stamp (right-click the tool to choose it)"))],
    [("rect", "draw-rectangle", N_("Drag on the page to draw a rectangle")),
     ("ellipse", "draw-ellipse", N_("Drag on the page to draw an ellipse")),
     ("polygon", "draw-polygon", N_("Click each corner; double-click, or press Enter, to end")),
     ("cloud", "draw-cloud", N_("Drag on the page to draw a cloud")),
     ("line", "draw-line", N_("Drag on the page to draw a line")),
     ("arrow", "draw-arrow", N_("Drag on the page to draw an arrow")),
     ("polyline", "draw-polyline", N_("Click each point; double-click, or press Enter, to end"))],
    [("ink", "draw-freehand", N_("Draw on the page by hand (with a tablet's pen, pressing harder draws wider)")),
     ("marker", "draw-marker", N_("Highlight by hand, where there is no text to drag over"))],
]
ZOOMS = (25, 50, 75, 100, 125, 150, 200, 300, 400, 800, 1600, 3200, 6400, 10000)  # (the percentages offered in the box of the zoom)
DEFAULT_MODE = "read"  # (the mode of the window the first time; then, the one it was left in)
READ_ON_OPEN = True  # (a document opened goes to the mode Read, unless Settings says the mode in use; tests: off)
# the toolbar of each group of TOOLS (object name, title)
TOOL_BARS = [("selection", N_("Selection")), ("markup", N_("Text markup")), ("notes", N_("Notes and text")),
             ("shapes", N_("Shapes")), ("drawing", N_("Drawing"))]
# The tools that can be the default one (Settings > Documents > Default tool)
DEFAULT_TOOLS = ("select", "selecttext", "hand")
TOOL_NAMES = {"select": N_("Select"), "selecttext": N_("Select text"), "hand": N_("Hand"),
              "zoomarea": N_("Zoom to area"), "magnifier": N_("Magnifier"), "snapshot": N_("Picture of an area"),
              "objects": N_("Select objects"), "link": N_("Link"), "eraser": N_("Eraser"), "replace": N_("Replace text"),
              "typewriter": N_("Typewriter"), "mark": N_("Check mark"), "signature": N_("Signature"),
              "attachment": N_("Attach file")}  # (the tool; the annotation it makes is an "Attached file")
# the marks of the Check mark tool, drawn in a square of side 1: strokes (a drawing), or None (a dot: a disc)
MARKS = {"check": (N_("Check mark ✓"), (((0.1, 0.55), (0.4, 0.85), (0.9, 0.15)),)),
         "cross": (N_("Cross ✕"), (((0.15, 0.15), (0.85, 0.85)), ((0.85, 0.15), (0.15, 0.85)))),
         "dot": (N_("Dot ●"), None),
         "dash": (N_("Dash ─"), (((0.1, 0.5), (0.9, 0.5)),))}
SORTS = {"page": N_("By page"), "changed": N_("Last changed first"), "kind": N_("By kind"),
         "author": N_("By author"), "status": N_("By status")}
# Portapapeles propio, del módulo: lo comparten todas las ventanas del proceso; al del sistema solo va
# el texto (ver copy_selected).
_CLIPBOARD: list[Annotation] = []  # (annotations copied, for all the windows)

_WINDOWS: list = []  # (windows built again in another language must stay referenced)


def _keys(standard, *named: str) -> list:
    """The keys of the platform for STANDARD, and NAMED ones too, each once. Some platforms have none for a
    standard key (Windows, or Linux without a desktop, for Quit): the named ones are there anyway."""
    keys = list(QKeySequence.keyBindings(standard))
    for text in named:
        key = QKeySequence(text)
        if key not in keys:
            keys.append(key)
    return keys


def install_qt_translations():
    """Qt's own texts (file dialogs, standard buttons) in the language in use."""
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator

    app = QApplication.instance()
    # Se quitan los traductores instalados antes: esta función vuelve a llamarse en cada cambio de idioma.
    for old in getattr(app, "_py_pdftools_translators", []):
        app.removeTranslator(old)
    app._py_pdftools_translators = []
    code = interface.code()
    QLocale.setDefault(QLocale(code))
    # El inglés no necesita catálogo: los textos de Qt ya están en inglés.
    if code == "en":
        return
    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    # qtbase_XX holds the texts of the dialogs; qt_XX, an older catalogue that loads the others, is the
    # fallback. The first one found is enough.
    for name in ("qtbase", "qt"):
        t = QTranslator(app)
        if t.load(f"{name}_{code}", folder):
            app.installTranslator(t)
            app._py_pdftools_translators.append(t)
            break


ACTIONS = Path(__file__).resolve().parent.parent / "icons" / "actions"


PAGE_ZOOM = "pagezoom"  # (the object name of the toolbar Page and zoom: see MainWindow.page_zoom_bar)

def icon(name: str) -> QIcon:
    """The icon NAME (a freedesktop name: document-open...) of the icon theme in use, so that it looks like the
    rest of the desktop; or else (or if the setting icons asks for them) the program's own."""
    # Se elige al dibujarse, según el tema de iconos de ese momento y el ajuste icons; el SVG propio, con los
    # colores de la interfaz de entonces (sus trazos oscuros, claros sobre un fondo oscuro): véase own_icons.py.
    from .own_icons import named_icon

    own = ACTIONS / f"{name}.svg"
    return named_icon(name, own) if own.is_file() else QIcon.fromTheme(name)


# los iconos de los modos (icons/actions; 'pages' es Foliar), con nombres que ningún tema tiene
MODE_ICONS = {"read": "pdftools-mode-read", "ocr": "pdftools-mode-ocr", "annotate": "pdftools-mode-annotate",
              "redact": "pdftools-mode-redact", "pages": "pdftools-mode-foliate", "impose": "pdftools-mode-impose",
              "editpdf": "pdftools-mode-edit"}


def fit_on_screen(window: QWidget) -> None:
    """WINDOW (its place and size restored from another session) made to fit a screen there is now: no larger
    than its screen, and with its top (the title bar, by which it is moved) on a screen; else centred on the
    screen nearest, or the main one. Qt's restoreGeometry does this for a screen that is gone, but not always
    for one whose size or arrangement changed (as Calibre found: see its gui2/geometry.py)."""
    from PySide6.QtCore import QRect

    screens = QApplication.screens()
    if not screens or window.isMaximized() or window.isFullScreen():
        return
    frame = window.geometry()
    top = QRect(frame.left(), frame.top(), frame.width(), 30)  # (the strip where the title bar is)
    screen = QApplication.screenAt(frame.center()) or window.screen() or QApplication.primaryScreen()
    room = screen.availableGeometry()
    width, height = min(frame.width(), room.width()), min(frame.height(), room.height())
    on_a_screen = any(s.availableGeometry().intersected(top).width() >= min(100, top.width()) for s in screens)
    if (width, height) == (frame.width(), frame.height()) and on_a_screen:
        return
    window.resize(width, height)
    if not on_a_screen or not room.contains(QRect(frame.topLeft(), window.size())):
        window.move(room.left() + (room.width() - width) // 2, room.top() + (room.height() - height) // 2)


def tool_name(tool: str) -> str:
    # annots.OTHER is not a tool: it names the annotations the program only shows (links, form fields...).
    if tool == annots.OTHER:
        return tr("Other kinds (read only)")
    return tr(TOOL_NAMES[tool]) if tool in TOOL_NAMES else tr(NAMES[tool])



# The tools that Escape leaves for Select (see leave_tool): those that make annotations, and Link and Eraser.
LEFT_WITH_ESCAPE = set(ANNOTATING) | {"typewriter", "mark", "signature", "replace", "link", "eraser"}

class EscapeToDocument(QObject):
    """(An event filter on the fields of the panel Annotations.) Escape takes the keyboard back to the pages,
    keeping what was typed: the comment and the tags are kept, a reply typed is added."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win

    def eventFilter(self, obj, event):
        # The field claims Escape first: else, in an active window, the window's shortcut Deselect all (Escape)
        # takes it, and the tags or the reply typed would be lost.
        if event.type() == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_Escape:
            event.accept()
            return True
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            # Se guarda aquí mismo, sin esperar a que el campo pierda el foco (en una ventana inactiva no llega).
            p = self.win.listing
            if obj is p.comment:
                self.win.keep_comment()
            elif obj is p.tags:
                self.win.keep_tags()
            elif obj is p.reply_edit and obj.text().strip():
                self.win.add_reply()
            self.win.canvas.setFocus(Qt.FocusReason.OtherFocusReason)
            return True
        return False


PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff")  # (dropped on a page: stamps)


def _picture(path) -> bool:
    return Path(path).suffix.lower() in PICTURES


def ask_dropped(parent, pdfs: list, number: int) -> str | None:
    """What to do with PDFS dropped on a document open, on its page NUMBER (0-based): 'tab' (open them in tabs),
    'insert' (their pages after that page), 'combine' (with this document, in Combine files); None if cancelled."""
    names = ", ".join(Path(p).name for p in pdfs[:3]) + ("…" if len(pdfs) > 3 else "")
    box = QMessageBox(QMessageBox.Icon.Question, tr("PDF dropped"),
                      ntr("What should be done with {names}?", "What should be done with these {count} files "
                          "({names})?", len(pdfs), names=names), parent=parent)
    tab = box.addButton(tr("Open in a tab"), QMessageBox.ButtonRole.AcceptRole)
    insert = box.addButton(tr("Insert after page {number}", number=number + 1), QMessageBox.ButtonRole.AcceptRole)
    combine = box.addButton(tr("Combine with this document…"), QMessageBox.ButtonRole.AcceptRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(tab)
    box.exec()
    return {tab: "tab", insert: "insert", combine: "combine"}.get(box.clickedButton())


def downloads_folder() -> Path:
    """Where a PDF of the web is saved (File > Open online PDF): the desktop's Downloads folder (XDG on Linux),
    else ~/Downloads."""
    from PySide6.QtCore import QStandardPaths

    found = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
    return Path(found) if found else Path.home() / "Downloads"


def in_temporary_folder(path: Path) -> bool:
    """Whether PATH is in a folder that the system may empty: the temporary folder (/tmp, /var/tmp, that of Windows
    and macOS), or that of an attachment opened from a PDF (inside the temporary folder too)."""
    import tempfile

    try:
        here = path.resolve()
    except OSError:
        return False
    folders = {Path(tempfile.gettempdir()), Path("/tmp"), Path("/var/tmp")}
    for folder in folders:
        try:
            if here.is_relative_to(folder.resolve()):
                return True
        except OSError:
            continue
    return False


# The page of Settings seen last, in this session (the dialog opens at it again)
_SETTINGS_TAB = 0


# Commands that act on the document shown: greyed while there is none (window._document_actions). Without
# one they did nothing, without a word, or said something untrue ("The view is turned 270°"). The settings
# of the view (layout, gaps, panels...) are not here: they are kept for the next document.
NEEDS_DOCUMENT = """
    a_accessibility a_actual a_add_bookmark a_caret a_check_file a_check_signatures a_clean_scans
    a_clear_page a_comment a_crop a_embed_fonts a_export_images a_export_pages a_export_tables a_export_text
    a_export_text_txt a_find_all a_find_next a_find_previous a_fit_height a_fit_visible a_flat_form
    a_go_mark a_goto_page a_group a_halfway_back a_halfway_on a_inspect a_linearize a_link_hints
    a_links_from_text a_links_remove a_lock_form a_mark_place a_next_bookmark a_prev_bookmark a_outlines
    a_overlay a_pages_copy a_pages_move a_present a_present_start a_print_copy a_protect a_rasterize
    a_reading_copy a_read_columns a_recolor a_reflow a_revert a_screen_down a_screen_up a_select_all
    a_select_kind a_select_none a_sign a_smaller a_split_doc a_split_photos a_turn_left a_turn_right a_upright a_turned_right a_upside_down a_turned_left a_usual_layout a_layout_default
    a_ungroup a_unlock_form a_unsign a_version a_visual_compare a_redact_apply a_redact_covered
    a_redact_find a_redact_hidden a_redact_meta a_redact_pages a_redact_props a_redact_sanitize
""".split()

class MainWindow(LateReadMixin, EditPdfMixin, ImposeMixin, PagesMixin, RedactMixin, OcrMixin, OutlineMixin, ThisFileMixin, ResultsMixin, AttachmentsMixin,
                 LayersMixin, PicturesMixin, SnapshotsMixin, SyncingMixin, AskingMixin, ObjectsMixin,
                 HistoryMixin, NavigationMixin, WatchMixin, PressMixin, StorageMixin, WorkingMixin, FilesMixin, LinkEditMixin, FormMixin, SignMixin,
                 ToolbarsMixin, QMainWindow):
    _asked = False  # (Close document asked about the changes already, before its empty window came: see there)

    def __init__(self, state: dict | None = None):
        """STATE (from export_state) carries the document over when the window is
        built again, for instance in another language."""
        super().__init__()
        self.setAcceptDrops(True)
        self.settings = State("window")  # (en config.toml, tabla [window]: ver state.py)
        self.path: Path | None = None
        self.host = None  # (the window of tabs this one is a tab of: see tabs.py)
        # Segundas vistas del mismo documento (twins.py): la primera que siguen, o las que la siguen
        self.twin_of = None
        self.twins: list = []
        self._init_watch()  # (the file, changed by another program: see watching.py)
        self.password = ""
        self.doc: pymupdf.Document | None = None  # (its pages without the annotations of the list: those are drawn)
        self.count = 0
        self.page = 0  # (0-based) the page in view
        self.annotations: list[Annotation] = []
        self.layers: dict[str, bool] = {}  # the layers of the annotations: {name: whether they are shown}
        self.saved_layers: dict[str, bool] = {}  # (as the document has them)
        self.layer = ""  # the layer of the annotations made (see layers_menu)
        self.mark = "check"  # the mark of the Check mark tool (see MARKS)
        self.saved: list[Annotation] = []  # the annotations as they are in the file
        # Las pilas guardan listas de anotaciones; un cambio del documento mismo (modos Páginas e Imponer) entra
        # como un DocState (ver working.py). undo y redo distinguen los dos casos.
        self.undo_stack: list[list[Annotation]] = []
        self.redo_stack: list[list[Annotation]] = []
        self.selected: list[int] = []  # indices in self.annotations
        self.prefs = settings.load()
        colors.set_palette(self.prefs.palette)
        # (pdf2iso, for PDF/A and PDF/X: looked for when the menu Save as first opens, see _standards_menu;
        # finding Ghostscript runs it, which would slow every start)
        self._have_conform: bool | None = None
        self._thumbs: dict[int, QImage] = {}  # page -> its picture, without the annotations
        # (the thumbnails of the state of the document before a change, by the fingerprints of their pages)
        self._carried_thumbs: dict[bytes, QImage] = {}
        self._thumb_shown: dict[int, tuple] = {}  # page -> the annotations its thumbnail shows
        self._thumb_asked: set[int] = set()  # pages whose thumbnail is being made in the other processes
        self._by_page: list[list[Annotation]] = []
        self._marked: dict[tuple, str] = {}  # (page, quads) -> the text marked there
        self._words: dict[int, list] = {}  # page -> its words (see annots.page_text)
        self._rows: list[int] = []  # row of the list -> index of its annotation (those the filters let through)
        self._quiet_table = False  # (the list's selection is being set by the program)
        # Un valor de una versión anterior, o editado a mano, puede no ser un número: entonces, la altura usual.
        try:
            height = int(self.settings.value("thumb_height", THUMB_SIZES[2]))
        except (TypeError, ValueError):
            height = THUMB_SIZES[2]
        height = min(max(height, THUMB_SIZES[0]), THUMB_SIZES[1])
        self.thumb = QSize(round(height * 0.75), height)
        self.finder: FindDialog | None = None
        self.mode = ""
        # El orden importa: los modos se arman con las barras y menús ya creados, y _restore necesita todas las
        # barras (con su objectName) antes de que set_mode oculte las de los otros modos.
        self._build()
        self._build_outline()
        self._build_results()
        self._build_attachments()
        self._build_layers()
        self._init_snapshots()
        self._init_syncing()
        from ..core import config as _config

        self.canvas.text_order = str(_config.get("text_order") or "columns")  # (core/readingorder.py)
        self._init_objects()
        self.show_start()
        self._build_history()
        self._build_form()
        self._build_menus()
        if self.doc is None and not self.start.task_buttons:  # (the start screen's tasks, now that there are actions)
            self.start._make_tasks()
        self._build_modes()
        from . import sidebuttons

        sidebuttons.install(self)  # (los botones Atrás y Adelante del ratón: el historial de saltos)
        commandkeys.apply(self)  # (las teclas de las órdenes cambiadas en Configuración > Atajos)
        self._init_toolbars()  # (antes de _restore: las barras añadidas por el usuario también se colocan)
        self._restore()
        self.set_mode(str(self.settings.value("mode", DEFAULT_MODE)))
        # Recovery copies of the annotations every few minutes (Settings); the document itself is never written.
        self.autosave_timer = QTimer(self)
        self.autosave_timer.timeout.connect(self.keep_recovery)
        self._start_autosave()
        self.refresh()
        # Ventana construida de nuevo (cambio de idioma): hereda el documento, las anotaciones y el historial.
        if state:
            self.adopt_state(state)

    # ----------------------------------------------------------------- construction

    def _build(self):
        from .pages.arrange_dialog import PageList

        # Las miniaturas toman arrastres: las páginas se mueven (con Ctrl, se copian) y los PDF soltados se insertan
        self.pages = PageList()
        self.pages.setAccessibleName(tr("Page thumbnails"))
        from .navigation import PageTips

        self.pages.viewport().installEventFilter(PageTips(self))
        from .navigation import CenterThumbnails

        # Al cambiar el ancho del panel, las celdas se ensanchan con él: las miniaturas quedan en el centro.
        self._center_thumbs = CenterThumbnails(self)
        self.pages.setItemDelegate(self._center_thumbs)
        self.pages.viewport().installEventFilter(self._center_thumbs)
        self._select_all_pages = SelectAllPages(self)
        self.pages.installEventFilter(self._select_all_pages)  # (each page's details, as its tip)
        self.pages.setViewMode(QListView.ViewMode.IconMode)
        self.pages.setFlow(QListView.Flow.TopToBottom)
        self.pages.setWrapping(False)
        self.pages.setMovement(QListView.Movement.Static)
        # (Static apaga el arrastre: se enciende otra vez; Qt no mueve nada por su cuenta, lo hace move_pages)
        self.pages.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.pages.setUniformItemSizes(True)
        self.pages.setToolTip(tr("The pages, with their labels when they are not their numbers; the number after ● "
                                 "is how many annotations a page has. Ctrl+click or Shift+click chooses several, "
                                 "Ctrl+A all; drag them to move them (with Ctrl, to copy them), or drop PDFs "
                                 "between them; right-click for what can be done with them"))
        # Varias a la vez: Ctrl y Mayúsculas eligen páginas sin moverse a ellas; un clic solo va a la página.
        self.pages.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.pages.moved.connect(self.move_pages)
        self.pages.files_dropped.connect(self.files_dropped)
        self.pages.pages_dragged_in.connect(self.pages_dragged_in)  # (de otro documento: se copian)
        self.pages.owner = self
        # La fila -1 llega cuando se vacía la lista (se abre otro documento): no hay nada que mostrar.
        self.pages.currentRowChanged.connect(self._thumb_row_changed)
        self.pages.itemSelectionChanged.connect(self._thumbs_selection_changed)
        self.pages.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.pages.customContextMenuRequested.connect(self.thumbs_menu)
        # Intervalo 0: una miniatura por vuelta del bucle de eventos, para que la ventana siga respondiendo.
        self.thumb_timer = QTimer(self, interval=0)
        self.thumb_timer.timeout.connect(self._draw_thumbnails)
        # Solo se hacen las miniaturas cerca de las que se ven: al recorrer la lista se piden las nuevas.
        self.pages.verticalScrollBar().valueChanged.connect(lambda _: self.thumb_timer.start(0))
        self.thumb_slider = QSlider(Qt.Orientation.Horizontal)
        self.thumb_slider.setRange(*THUMB_SIZES[:2])
        self.thumb_slider.setValue(self.thumb.height())
        self.thumb_slider.setToolTip(tr("The size of the thumbnails"))
        self.thumb_slider.valueChanged.connect(self.set_thumb_size)
        from .ctrlwheel import CtrlWheel

        self._thumb_wheel = CtrlWheel(self.pages, self.thumb_slider, 16)  # (Ctrl y la rueda: el tamaño)
        self.thumbs_box = left = QWidget()
        lay = QVBoxLayout(left)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.pages, 1)
        lay.addWidget(self.thumb_slider)
        self._size_thumbnails()

        self.canvas = PageCanvas()
        from .touch import Touch

        self._touch = Touch(self)  # (el dedo: desplaza con inercia, un golpe de lado pasa la página; touch.py)
        self.canvas.setAccessibleName(tr("Pages"))
        self.canvas.pen_pressure, self.canvas.pen_curve, self.canvas.pen_button = (
            self.prefs.pen_pressure, self.prefs.pen_curve, self.prefs.pen_button)
        self.canvas.continuous = self.settings.value("continuous", "true") != "false"
        self.canvas.spread = self.settings.value("spread", "false") == "true"
        try:  # (how many side by side: 2, or more as an overview)
            self.canvas.across = max(2, min(int(self.settings.value("across", 2)), 6))
        except (TypeError, ValueError):
            self.canvas.across = 2
        self.canvas.cover = self.settings.value("cover", "false") == "true"
        self.canvas.gap = GAP if self.settings.value("gaps", "true") != "false" else 0
        self.canvas.trim = self.settings.value("trim", "false") == "true"
        self.canvas.factory = self.new_annotation
        # Mientras una página se renderiza, el lienzo muestra en su lugar la miniatura que ya esté hecha.
        self.canvas.placeholder_for = lambda n: self._thumbs.get(n)
        self.canvas.drawn.connect(self.add_drawn)
        # A pen stroke whose pressure changed comes as several drawings: one change of the list, so one step
        # of the undo history.
        self.canvas.drawn_many.connect(
            lambda new: self.change(self.annotations + new,
                                    list(range(len(self.annotations), len(self.annotations) + len(new)))))
        # Las señales del lienzo traen índices de self.annotations; la lista se cambia aquí, nunca en el lienzo,
        # para que todo pase por change() y entre en el historial.
        self.canvas.edited.connect(self.replace)
        self.canvas.erased.connect(self.erase)
        self.canvas.nudged.connect(self.nudge)
        self.canvas.picked.connect(self.pick)
        self.canvas.text_chosen.connect(self.add_markup)
        self.canvas.text_menu.connect(self.text_menu)
        self.canvas.link_clicked.connect(self.follow_link)
        self.canvas.text_selected.connect(self._text_selection_changed)
        self.canvas.double_clicked.connect(self.double_clicked)
        self.canvas.menu_asked.connect(self.annotation_menu)
        self.canvas.area_framed.connect(self.area_menu)  # (la herramienta Imagen de una zona: pictures.py)
        self.canvas.area_dragged.connect(self.drag_area_out)  # (y su imagen, arrastrada a otro programa)
        self.canvas.label_of = self.label_of  # (for the corner of the picture of where a link goes)
        self.canvas.bar_resized.connect(self._bar_resized)  # (the lines of the reading bar, kept)
        # El marco de la parte a la vista, sobre las miniaturas (navigation.part_in_view)
        self.canvas.verticalScrollBar().valueChanged.connect(self._view_moved)
        self.canvas.horizontalScrollBar().valueChanged.connect(self._view_moved)
        self.canvas.zoom_changed.connect(self._view_moved)
        self.canvas.page_changed.connect(self._page_shown)
        self.canvas.text_done.connect(self.text_done)
        self.canvas.escaped.connect(self.leave_tool)
        self.canvas.palette_key.connect(self.mark_with_palette)  # (1-9 over a selection: that colour)
        self.canvas.zoom_changed.connect(lambda _z: self.canvas.update_cursor())  # (the pen's dot, at the zoom)
        self.canvas.zoom_changed.connect(self._show_zoom)
        # La casilla del zoom: un porcentaje escrito, o uno de la lista, o un ajuste (página, ancho, alto...).
        self.zoom_label = QComboBox()
        self.zoom_label.setEditable(True)
        self.zoom_label.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.zoom_label.setMinimumContentsLength(10)  # (room for "Fit width", the name of a fit)
        self.zoom_label.setToolTip(tr("The zoom: type a percentage and press Enter, or choose"))
        for text, data in ((tr("Fit page"), "page"), (tr("Fit width"), "width"),
                           (tr("Fit height"), "height"), (tr("Fit visible content"), "visible"),
                           (tr("Actual size"), "actual"), *[(f"{p} %", p / 100) for p in ZOOMS]):
            self.zoom_label.addItem(text, data)
        self.zoom_label.activated.connect(lambda i: self._choose_zoom(self.zoom_label.itemData(i)))
        self.zoom_label.lineEdit().returnPressed.connect(lambda: self._choose_zoom(self.zoom_label.currentText()))
        # (the page box and the zoom go on a toolbar of their own, which can be moved: see page_zoom_bar)
        center = QWidget()
        lay = QVBoxLayout(center)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(self.canvas, 1)
        # (sin documento, en lugar de las páginas: los recientes, con su primera página; startscreen.py)
        from .startscreen import StartScreen

        self.start = StartScreen(self)
        self.start.opened.connect(self.open_recent)
        self.start.forget.connect(lambda path: self._set_recent([p for p in self.recent_files() if p != path]))
        self.start.hide()
        lay.addWidget(self.start, 1)
        # El consejo de cada modo flota un rato sobre las páginas al elegirlo (y con F1): ya no ocupa una franja
        # fija debajo de ellas.
        self.hint = HintOverlay(self.canvas)
        self.hints = {"annotate": tr(  # (each mode's; see set_mode)
            "Choose a tool in the toolbar: drag over text to mark it, drag on the page to draw, or "
            "click to add a note. Drag an annotation to move it or resize it; double-click it for its "
            "properties (a text box, or a note: to write its text), right-click it for more. "
            "Right-click a tool to set it up.")}

        # The model reads the current list through a lambda: self.annotations is replaced, not mutated, on each
        # change.
        self.model = AnnotationModel(lambda: self.annotations, self.marked_text)
        self.listing = Panel(self.model)
        p = self.listing
        # (the widgets of the panel, by the names the rest of the window uses)
        self.search, self.f_kind, self.f_author, self.f_color = p.search, p.f_kind, p.f_author, p.f_color
        self.f_status, self.f_tag, self.f_category, self.sort = p.f_status, p.f_tag, p.f_category, p.sort
        self.table, self.comment, self.color_button = p.table, p.comment, p.color_button
        self.b_props, self.b_delete = p.b_props, p.b_delete
        # (the list is searched when the typing stops for a moment, not at each key)
        self.search_timer = QTimer(self, singleShot=True, interval=250)
        self.search_timer.timeout.connect(self._filter_changed)
        self.search.textChanged.connect(lambda _: self.search_timer.start())
        # Los filtros desplegables se aplican al elegir, sin la espera de la búsqueda.
        for box in (self.f_kind, self.f_author, self.f_color, self.f_status, self.f_tag, self.f_category):
            box.activated.connect(lambda _: self._filter_changed())
        for key, name in SORTS.items():
            self.sort.addItem(tr(name), key)
        self.sort.activated.connect(lambda _: self._fill_table())
        self.table.selectionModel().selectionChanged.connect(lambda *_: self._table_selected())
        self.table.doubleClicked.connect(lambda _: self.properties_dialog())
        self.color_button.menu().aboutToShow.connect(self._color_menu)
        self.comment.finished.connect(self.keep_comment)
        p.tags.editingFinished.connect(self.keep_tags)
        # Escape in the comment, the tags or a reply: back to the document, keeping what was typed.
        self._escape_filter = EscapeToDocument(self)
        for field in (p.comment, p.tags, p.reply_edit):
            field.installEventFilter(self._escape_filter)
        p.reply_button.clicked.connect(lambda: self.add_reply())
        p.reply_edit.returnPressed.connect(lambda: self.add_reply())
        p.replies.itemDoubleClicked.connect(lambda item: self.edit_reply(p.replies.row(item)))
        p.replies.deleted.connect(lambda: self.delete_reply(p.replies.currentRow()))
        p.status.activated.connect(lambda _: self.set_status(p.status.currentData()))
        self.b_props.clicked.connect(self.properties_dialog)
        self.b_delete.clicked.connect(self.delete_selected)

        # (a handle that can always be found: the panel closed by dragging it is opened again from it; splitter.py)
        from .splitter import GripSplitter

        self.splitter = GripSplitter()
        self.splitter.addWidget(left)
        self.splitter.addWidget(center)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([150, 800])
        self.central = QStackedWidget()  # (the pages; or, in the mode Impose, its workspace)
        self.central.addWidget(self.splitter)
        self.setCentralWidget(self.central)
        # the list of the annotations, with their authors, and the one selected: a panel on the right that
        # can be hidden (View, or its close button), moved to the left, or taken out of the window
        self.panel = QDockWidget(tr("Annotations"), self)
        self.panel.setObjectName("annotations")
        self.panel.setWidget(self.listing)
        self.panel.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea)
        self.listing.setMinimumWidth(300)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.panel)
        self.resizeDocks([self.panel], [500], Qt.Orientation.Horizontal)

    def _action(self, menu: QMenu | None, text: str, triggered, shortcut=None, tip: str = "") -> QAction:
        act = QAction(text, self, triggered=triggered)
        if shortcut is not None:
            act.setShortcuts(shortcut if isinstance(shortcut, list) else [QKeySequence(shortcut)])
        if tip:
            act.setToolTip(tip)
            act.setStatusTip(tip)
        if menu is not None:
            menu.addAction(act)
        return act

    def _build_menus(self):
        m = self.m_file = self.menuBar().addMenu(tr("&File"))
        m.setToolTipsVisible(True)
        self.a_open = self._action(m, tr("Open…"), self.open_dialog, QKeySequence.StandardKey.Open)
        # (un PDF de la web: se baja a la carpeta de descargas y se abre; core/fetch.py)
        self.a_open_url = self._action(m, tr("Open online PDF…"), lambda: self.open_url_dialog(),
                                       tip=tr("Download a PDF from its web address into the Downloads folder, "
                                              "and open it"))
        self.m_recent = m.addMenu(tr("Open recent"))
        # Se llena al abrirse, no antes: comprobar cada archivo podría esperar a un disco de red ausente.
        self.m_recent.aboutToShow.connect(self._fill_recent_menu)
        self.a_images = self._action(m, tr("New PDF from images…"), lambda: self.images_dialog(),
                                     tip=tr("A PDF of photographs or scans, a page for each, and then, if wished, "
                                            "their text read (OCR)"))
        self.a_from_document = self._action(
            None, tr("New PDF from a document…"), lambda: self.from_document_dialog(),
            tip=tr("A PDF made by Pandoc from a document in Markdown, Word, ODT, HTML, EPUB, LaTeX and others: "
                   "laid out anew, not as the original looked"))
        self.a_steps = self._action(m, tr("Run steps on several files…"), lambda: self.steps_dialog(),
                                    tip=tr("OCR, a header or footer, a watermark, a smaller size, PDF/A: those "
                                           "chosen, in their order, on each file of a list; kept as recipes"))
        self.a_combine = self._action(m, tr("Combine files…"), lambda: self.combine_dialog(),
                                      tip=tr("Make one PDF of several, or of some of their pages, one file after "
                                             "another"))
        self.a_split_doc = self._action(m, tr("Split the document…"), lambda: self.split_dialog(),
                                        tip=tr("Several PDFs from this one: every so many pages, before the pages "
                                               "chosen, at its bookmarks, or by size"))
        self.a_save = self._action(m, tr("Save"), self.save, QKeySequence.StandardKey.Save,
                                   tr("Write the annotations in the document (its signatures stay valid for what "
                                      "they signed)"))
        self.a_save_as = self._action(m, tr("Save as…"), self.save_as_dialog, QKeySequence.StandardKey.SaveAs,
                                      tr("Write a copy of the document with the annotations, and go on with it"))
        # Dónde guarda las anotaciones el documento abierto: un interruptor, en Archivo > Este archivo y en una barra de Anotar
        # (antes, una casilla de Configuración que se aplicaba al aceptar; véase storing.py)
        self.a_apart = self._action(m, tr("Annotations in a separate file"), self.toggle_apart,
                                    tip=tr("On, the annotations of this document are saved beside it, in a file of "
                                           "their own, and the PDF is not changed; off, in the PDF itself. "
                                           "Switching saves them at once"))
        self.a_apart.setCheckable(True)
        self.a_apart.setIcon(icon("pdftools-notes-apart"))
        sub = self.m_save_copy = m.addMenu(tr("Save a copy"))
        sub.setToolTipsVisible(True)
        self.a_flat = self._action(sub, tr("With annotations flattened…"), self.save_flattened_dialog,
                                   tip=tr("The annotations become part of the pages: they are seen and printed "
                                          "everywhere, but can no longer be edited or removed"))
        self.a_flat_form = self._action(sub, tr("With form fields flattened…"), lambda: self.save_flat_form_dialog(),
                                        tip=tr("What the fields of the form show becomes part of the pages: it "
                                               "can no longer be changed"))
        # Los campos de solo lectura (después de rellenarlos), o editables otra vez; sin las firmas digitales
        self.a_lock_form = self._action(sub, tr("With form fields locked…"), lambda: self.save_form_copy("lock"),
                                        tip=tr("The fields made read-only, their values kept: still a form, "
                                               "but no longer changed"))
        self.a_unlock_form = self._action(sub, tr("With form fields unlocked…"),
                                          lambda: self.save_form_copy("unlock"),
                                          tip=tr("The fields made read-only editable again"))
        self.a_unsign = self._action(sub, tr("Without its digital signatures…"),
                                     lambda: self.save_form_copy("unsign"),
                                     tip=tr("The signature fields emptied, to change the document and sign it "
                                            "again (a signed document changed shows as altered)"))
        self.a_print_copy = self._action(sub, tr("For printing…"), lambda: self.save_print_copy(),
                                         tip=tr("A copy for printing: its page boxes drawn, a draft without "
                                                "pictures, thin lines thicker, the text in black"))
        self.a_version = self._action(sub, tr("As another PDF version…"), lambda: self.save_version_dialog(),
                                      tip=tr("The same document, saying it is another version of PDF (1.3 to "
                                             "2.0), for programs that ask for one"))
        self.a_reading_copy = self._action(sub, tr("In reading colours…"), lambda: self.save_reading_copy_dialog(),
                                           tip=tr("A copy whose text and paper are in the colours chosen (white "
                                                  "on black, yellow on black...), in the file itself: for "
                                                  "readers without them"))
        self.a_reflow = self._action(sub, tr("For a small screen…"), lambda: self.save_reflowed_dialog(),
                                     tip=tr("The text set again to the width of a phone or an e-reader, with larger "
                                            "letters, one column, no margins"))
        self.a_embed_fonts = self._action(sub, tr("With every font embedded…"),
                                          lambda: self.save_embedded_fonts_dialog(),
                                          tip=tr("The fonts the document only names (Document properties lists "
                                                 "them) embedded by Ghostscript, as publishers and repositories ask"))
        self.a_recolor = self._action(sub, tr("In grey or CMYK…"), lambda: self.save_recolored_dialog(),
                                      tip=tr("Every colour of the pages, of their pictures and of the "
                                             "annotations made grey (to print in black and white), CMYK or "
                                             "RGB"))
        self.a_linearize = self._action(sub, tr("Linearized (fast web view)…"),
                                        lambda: self.save_linearized_dialog(),
                                        tip=tr("The same document written with its first page first, so that a "
                                               "browser shows it before the whole file has been downloaded"))
        self.a_embedded = self._action(sub, tr("With the annotations in the PDF…"), self.save_embedded_dialog,
                                       tip=tr("For a document whose annotations are in a separate file: a copy "
                                              "with them written in the PDF, to give to others"))
        self.a_bare = self._action(sub, tr("Without annotations…"), self.save_without_dialog,
                                   tip=tr("The document as it is without any annotation (links and form fields "
                                          "stay)"))
        self.a_smaller = self._action(sub, tr("Reduced file size…"), lambda: self.save_smaller_dialog(),
                                      tip=tr("A copy that takes less space: its pictures at a lower resolution, "
                                             "its fonts reduced, what nothing uses taken out"))
        self.a_rasterize = self._action(sub, tr("With pages as pictures…"), lambda: self.save_rasterized_dialog(),
                                        tip=tr("Some or all pages become pictures of themselves: they look the "
                                               "same, but their text is gone (it can't be found, copied or "
                                               "extracted)"))
        self.a_outlines = self._action(sub, tr("With text as outlines…"), lambda: self.save_outlined_dialog(),
                                       tip=tr("Every letter made a drawn path: it looks the same and needs no "
                                              "fonts (for a print shop), but the text can no longer be found, "
                                              "copied or extracted"))
        # (en el menú OCR, con lo demás del OCR, no también en Guardar una copia)
        self.a_ocr = self._action(None, tr("Searchable (OCR)…"), self.save_searchable_dialog,
                                  tip=tr("The text of the scanned pages is read (with Tesseract) and written under "
                                         "their images, invisible: it can be found, copied and marked"))
        sub.addSeparator()
        self.standard_actions: dict[str, QAction] = {}
        # Una entrada por norma (PDF/A, PDF/X); _enable las desactiva si falta la orden externa (ver conform).
        for value, name in conform.STANDARDS:
            act = self._action(sub, tr(name) + "…", lambda _=False, v=value: self.save_standard_dialog(v))
            self.standard_actions[value] = act
        sub.aboutToShow.connect(self._standards_menu)
        self.a_protect = self._action(m, tr("Protect with passwords…"), self.protection_dialog,
                                      tip=tr("A password to open the document, and one for what may be done with "
                                             "it (printing, copying, changing it); or its protection removed"))
        self._build_sign_menu(m)
        self.a_print = self._action(m, tr("Print…"), self.print_dialog, QKeySequence.StandardKey.Print,
                                    tr("Print the pages with their annotations"))
        self.a_reveal = self._action(m, tr("Open the folder it is in"), lambda: self.reveal_document(),
                                     tip=tr("The folder of the document in the file manager, with the document "
                                            "chosen there"))
        # Este archivo, en su carpeta: el siguiente y el anterior, otro nombre, la papelera (thisfile.py)
        self.a_next_file = self._action(None, tr("Next PDF in the folder"), lambda: self.open_neighbour(1),
                                        tip=tr("The PDF after this one in its folder, by name, in its place"))
        self.a_prev_file = self._action(None, tr("Previous PDF in the folder"), lambda: self.open_neighbour(-1),
                                        tip=tr("The PDF before this one in its folder, by name, in its place"))
        # (F2, como en los gestores de archivos; en el panel de marcadores, F2 cambia el nombre del marcador)
        self.a_rename_file = self._action(None, tr("Rename…"), lambda: self.rename_file(), "F2",
                                          tip=tr("Another name for the file, which stays open (its annotations "
                                                 "apart go with it)"))
        self.a_trash_file = self._action(None, tr("Move to the trash…"), lambda: self.trash_file(),
                                         tip=tr("The file to the trash of the system, and the next PDF of its "
                                                "folder opened"))
        self.a_doc_props = self._action(m, tr("Document properties…"), self.document_properties,
                                        tip=tr("What the document is: its title, author and dates, its PDF version, "
                                               "pages and size, its security, and the fonts it uses"))
        self.a_doc_props.setIcon(icon("document-properties"))
        # (en Editar: véase menus.py)
        self.a_word_index = self._action(None, tr("Word index…"), self.word_index,
                                         tip=tr("On which pages each word, phrase or pattern of a list appears, by "
                                                "the labels of the pages: lines ready for an index"))
        # (un icono propio, con un nombre que ningún tema tiene: va en la barra Herramientas)
        self.a_word_index.setIcon(icon("pdftools-word-index"))
        m.addSeparator()
        self.a_export_pages = self._action(None, tr("Pages as images…"), lambda: self.export_pages_dialog(),
                                           tip=tr("The pages drawn as PNG, JPEG or TIFF pictures, at a resolution"))
        self.a_export_images = self._action(None, tr("All images…"),
                                            lambda: self.export_images_dialog(),
                                            tip=tr("The pictures the pages show, each in a file, as they are "
                                                   "stored"))
        self.a_export_tables = self._action(None, tr("Tables (Markdown or CSV)…"), lambda: self.export_tables_dialog(),
                                            tip=tr("Every table found on the pages, with its rows and columns: in "
                                                   "one Markdown file, or each in a CSV file for a spreadsheet"))
        self.a_export_text = self._action(None, tr("Text (Markdown)…"), lambda: self.export_text_dialog("md"),
                                          tip=tr("The text of the pages as Markdown (headings and lists "
                                                 "guessed), HTML or plain text"))
        self.a_export_text_txt = self._action(None, tr("Text (plain, UTF-8)…"),
                                              lambda: self.export_text_dialog("txt"),
                                              tip=tr("The text of the pages as plain text in UTF-8, the pages "
                                                     "apart by a form feed"))
        self.a_export_document = self._action(
            None, tr("Text as a document (Word, ODT, EPUB…)…"), lambda: self.export_document_dialog(),
            tip=tr("The text of the pages, with its headings, lists and pictures, as a Word, ODT, EPUB, HTML or "
                   "LaTeX document, made by Pandoc"))
        sub = self.m_export_annots = m.addMenu(tr("Export the annotations"))
        sub.setToolTipsVisible(True)
        self.a_export_md = self._action(sub, tr("As a report (Markdown)…"), lambda: self.export_dialog("md"))
        self.a_export_report_txt = self._action(sub, tr("As a report (plain text, UTF-8)…"),
                                                lambda: self.export_dialog("txt"))
        self.a_export_csv = self._action(sub, tr("As a table (CSV)…"), lambda: self.export_dialog("csv"))
        self.a_export_apparatus = self._action(
            sub, tr("The critical apparatus (Markdown)…"), lambda: self.export_dialog("apparatus"),
            tip=tr("The entries of textual criticism, in the order of the text"))
        self.a_export_report_doc = self._action(
            sub, tr("As a report (Word, ODT, LaTeX…)…"), lambda: self.export_dialog("report-doc"),
            tip=tr("The report, as a Word, ODT, EPUB, HTML or LaTeX document, made by Pandoc"))
        self.a_export_apparatus_doc = self._action(
            sub, tr("The critical apparatus (Word, ODT, LaTeX…)…"), lambda: self.export_dialog("apparatus-doc"),
            tip=tr("The entries of textual criticism, in the order of the text, as a Word, ODT, EPUB, HTML or "
                   "LaTeX document, made by Pandoc"))
        self.a_export_json = self._action(sub, tr("As data, to import them again (JSON)…"),
                                          lambda: self.export_dialog("json"))
        self.a_export_xfdf = self._action(sub, tr("For other PDF programs (XFDF)…"), lambda: self.export_dialog("xfdf"),
                                          tip=tr("XFDF, the format in which PDF programs exchange annotations (tags and "
                                                 "categories are py-pdftools's own, and are left out)"))
        self.a_export_skim = self._action(sub, tr("For Skim (.skim)…"), lambda: self.export_dialog("skim"),
                                          tip=tr("Notes for Skim, the PDF reader of the Mac, in a .skim file with "
                                                 "the name of the PDF: Skim, opening the PDF, offers to read them. "
                                                 "Replies, tags and categories, and the kinds Skim lacks, are left "
                                                 "out"))
        self.a_summary = self._action(sub, tr("Comment summary (PDF)…"), lambda: self.export_dialog("pdf"),
                                      tip=tr("Each page with annotations, beside a numbered list of them, with the "
                                             "text they mark, their comments and their replies"))
        sub = self.m_import_annots = m.addMenu(tr("Import annotations"))
        sub.setToolTipsVisible(True)
        self.a_import_json = self._action(sub, tr("From a file of annotations (JSON)…"),
                                          lambda: self.import_dialog("json"))
        self.a_import_xfdf = self._action(sub, tr("From another PDF program (XFDF)…"),
                                          lambda: self.import_dialog("xfdf"))
        self.a_import_skim = self._action(sub, tr("From Skim's notes (.skim)…"), lambda: self.import_dialog("skim"),
                                          tip=tr("The notes that Skim, the PDF reader of the Mac, keeps in a .skim "
                                                 "file beside the PDF"))
        self.a_import_pdf = self._action(sub, tr("From another copy of the PDF…"), lambda: self.import_dialog("pdf"),
                                         tip=tr("Bring in the annotations of another copy of this document, such as "
                                                "one annotated by someone else; those already here are left out"))
        self.a_compare = self._action(m, tr("Compare with another version…"), self.compare_dialog,
                                      tip=tr("Mark here what differs from another version of this text (another "
                                             "edition, a draft): its words, in reading order"))
        self.a_word_count = self._action(None, tr("Count the words…"), lambda: self.word_count(),
                                         tip=tr("The words and characters of the selection, of the page shown and "
                                                "of the whole document"))
        self.a_looked_up = self._action(None, tr("Words looked up…"), lambda: self.looked_up_dialog(),
                                        tip=tr("The words looked up on the web, each with its sentence: to review "
                                               "them, or export them as flash cards"))
        self.a_image_res = self._action(None, tr("Pictures and their resolution…"), lambda: self.image_resolutions(),
                                        tip=tr("Each picture of the document with its resolution as it is placed: "
                                               "those that would print blurred, marked"))
        self.a_check_file = self._action(None, tr("Check the file…"), lambda: self.check_file_dialog(),
                                         tip=tr("Whether the file of the document is damaged (its structure, as "
                                                "qpdf checks it), and a repaired copy if it is"))
        self.a_inspect = self._action(None, tr("Inspect the file…"), lambda: self.inspect_dialog(),
                                      tip=tr("What the PDF is made of: its objects as a tree, with their keys and "
                                             "the data of their streams, and how many of each kind"))
        self.a_accessibility = self._action(None, tr("Check the accessibility…"), lambda: self.accessibility_dialog(),
                                            tip=tr("Whether the document can be read with a screen reader: its "
                                                   "tags, language, title, alternative text, headings…; quick "
                                                   "fixes and a report"))
        self.a_visual_compare = self._action(m, tr("Compare visually…"), self.visual_compare_dialog,
                                             tip=tr("This document and another PDF page by page, side by side or "
                                                    "one over the other, with what looks different marked"))
        m.addSeparator()
        self.a_revert = self._action(m, tr("Revert"), lambda: self.revert_document(), "F5",
                                     tip=tr("The document as it was last saved: its file opened again, and what was "
                                            "changed since then dropped (after asking)"))
        self.a_close = self._action(m, tr("Close document"), self.close_document,
                                    _keys(QKeySequence.StandardKey.Close, "Ctrl+W"),
                                    tip=tr("This document (its tab) only; the program stays open, with an empty "
                                           "window after the last one"))
        self.a_open_tab = self._action(
            None, tr("Open in a new tab…"), self.open_tab_dialog, "Ctrl+T",
            tip=tr("Another document in a tab of this window (Settings: open every document so)"))
        m.insertAction(self.m_recent.menuAction(), self.a_open_tab)
        # Okular: Ctrl+Mayús+T reabre la última pestaña cerrada; Alt+Mayús+1…9 van a una pestaña (9, la última).
        self.a_reopen_tab = self._action(
            None, tr("Reopen closed tab"), self.reopen_tab, "Ctrl+Shift+T",
            tip=tr("The last tab closed, again, at the page where it was left"))
        m.insertAction(self.m_recent.menuAction(), self.a_reopen_tab)
        # Pestaña siguiente y anterior, por su nombre (Ctrl+Tab y Ctrl+Mayús+Tab, como en los navegadores)
        self.a_next_tab = self._action(None, tr("Next tab"), lambda: self._tab_step(1), "Ctrl+Tab")
        self.a_prev_tab = self._action(None, tr("Previous tab"), lambda: self._tab_step(-1), "Ctrl+Shift+Tab")
        self.a_close_other_tabs = self._action(None, tr("Close the other tabs"),
                                               lambda: self.host is not None and self.host.close_others(self))
        self.a_tab_other_side = self._action(None, tr("Move to other split view"),
                                             lambda: self.host is not None and self.host.move_to_other_side(self),
                                             tip=tr("This tab to the other side of the window: the split view "
                                                    "begins, or ends"))
        self.tab_actions = []
        for n in range(1, 10):
            act = QAction(tr("Tab {n}", n=n) if n < 9 else tr("Last tab"), self,
                          shortcut=QKeySequence(f"Alt+Shift+{n}"))
            act.triggered.connect(lambda _=False, k=n: self.host is not None and self.host.switch_to(k))
            # (sin menú: las pestañas las toman con keep_shortcuts_inside, como las demás teclas)
            self.addAction(act)
            self.tab_actions.append(act)
        # Quit closes the windows; the program in the background goes on, unless the settings say otherwise.
        # (Alt+F4 also ends it all, not only this window; Ctrl+Q stays)
        self.a_quit = self._action(m, tr("Quit"), self.quit_program,
                                   _keys(QKeySequence.StandardKey.Quit, "Ctrl+Q", "Alt+F4"))

        m = self.menuBar().addMenu(tr("&Edit"))
        self.a_undo = self._action(m, tr("Undo"), self.undo, QKeySequence.StandardKey.Undo)
        self.a_redo = self._action(m, tr("Redo"), self.redo, QKeySequence.StandardKey.Redo)
        m.addSeparator()
        self.a_copy = self._action(m, tr("Copy"), self.copy_selected)
        self.a_copy_unwrapped = self._action(m, tr("Copy text without line breaks"),
                                             lambda: self.copy_selected_text(unwrapped=True), "Ctrl+Shift+C",
                                             tr("The text selected, its lines joined into one paragraph"))
        self.a_copy_unwrapped.setEnabled(False)
        self.a_paste = self._action(m, tr("Paste"), self.paste)
        # (una imagen copiada en otro programa también se pega: Pegar se habilita al copiarla; un método, no una
        # lambda, que retiene la ventana)
        QApplication.clipboard().dataChanged.connect(self._clipboard_changed)
        self.a_duplicate = self._action(m, tr("Duplicate"), self.duplicate)
        self.m_edit = m
        m.addSeparator()
        self.a_group = self._action(m, tr("Group"), self.group_selected,
                                    tip=tr("Make the selected annotations one group: selected, moved and deleted "
                                           "together"))
        self.a_ungroup = self._action(m, tr("Ungroup"), self.ungroup_selected)
        m.addSeparator()
        self.a_props = self._action(m, tr("Properties…"), self.properties_dialog)
        self.a_comment = self._action(m, tr("Edit comment…"), self.comment_action,
                                      tip=tr("Write the comment of the annotation selected; with none, add a note"))
        self.a_lock = self._action(m, tr("Lock"), self.toggle_lock)
        # Al dibujar, los puntos se ajustan a las esquinas y centros cercanos (snapping.py); Alt los deja libres
        self.a_snap = self._action(m, tr("Snap while drawing"), self.set_snap,
                                   tip=tr("Points drawn go to the corners, the middles of the edges and the centres "
                                          "of the page, of the annotations and of the pictures near them (hold Alt "
                                          "to draw freely)"))
        self.a_snap.setCheckable(True)
        self.a_snap.setChecked(self.settings.value("snap", True, type=bool))
        self.canvas.snap = self.a_snap.isChecked()
        # Backspace as well as Delete: some keyboards (laptops, Macs) have no separate Delete key.
        self.a_delete = self._action(m, tr("Delete"), self.delete_selected,
                                     [QKeySequence(QKeySequence.StandardKey.Delete), QKeySequence("Backspace")])
        m.addSeparator()
        self.a_select_all = self._action(m, tr("Select all on this page"), self.select_page,
                                         QKeySequence.StandardKey.SelectAll)

        self.a_select_kind = self._action(m, tr("Select same kind on this page"), self.select_kind)
        # Escape: one step back each time (as in PDFCraft): the selection first, then the tool (see escape_step).
        self.a_select_none = self._action(m, tr("Deselect all"), self.escape_step, "Escape")
        # Editar > Páginas: lo que hace el menú de las miniaturas, en cualquier modo (se llena al abrirse)
        self.m_page_ops = m.addMenu(tr("Pages"))
        self.m_page_ops.setToolTipsVisible(True)
        self.m_page_ops.aboutToShow.connect(self._fill_page_ops)
        self.m_align = m.addMenu(tr("Align"))
        # Un par vacío marca un separador del menú.
        for key, name in (("left", N_("Align left")), ("hcenter", N_("Centre horizontally")),
                          ("right", N_("Align right")), ("top", N_("Align top")), ("vcenter", N_("Centre vertically")),
                          ("bottom", N_("Align bottom")), ("", ""), ("across", N_("Distribute horizontally")),
                          ("down", N_("Distribute vertically")), ("size", N_("Make same size"))):
            if key:
                self._action(self.m_align, tr(name), lambda _=False, k=key: self.align(k))
            else:
                self.m_align.addSeparator()
        m.addSeparator()
        self.a_clear_page = self._action(m, tr("Delete all on this page"), self.delete_page)
        self.a_clear_all = self._action(m, tr("Delete all annotations"), self.delete_all)
        # Sus textos, y qué acciones están habilitadas, se fijan cada vez que se abre (ver _edit_menu); al
        # cerrarse vuelven a estar habilitadas, para que sus teclas sigan sirviendo después.
        m.aboutToShow.connect(self._edit_menu)
        m.aboutToHide.connect(self._edit_menu_closed)

        # El menú Buscar, en todos los modos: todas las búsquedas, juntas (se llena en menus.regroup)
        self.m_find = self.menuBar().addMenu(tr("F&ind"))
        self.m_find.setToolTipsVisible(True)

        # (el menú del modo Anotar: sus herramientas; el menú Herramientas, de todos los modos, va antes de Configuración)
        m = self.menuBar().addMenu(tr("&Annotate"))
        self.m_tools = m
        m.setToolTipsVisible(True)
        # Grupo exclusivo: marcar una herramienta desmarca la anterior, en el menú y en las barras.
        group = QActionGroup(self)
        self.tool_actions: dict[str, QAction] = {}
        # Un submenú por grupo de herramientas, los mismos y con los mismos nombres que sus barras: el menú era
        # una columna de más de treinta herramientas
        self.m_tool_groups: dict[str, QMenu] = {}
        for (name, title), tools in zip(TOOL_BARS, TOOLS, strict=True):
            sub = m.addMenu(icon(tools[0][1]), tr(title))
            sub.setToolTipsVisible(True)
            self.m_tool_groups[name] = sub
            for tool, icon_name, tip in tools:
                act = self._action(sub, tool_name(tool), lambda _=False, t=tool: self.set_tool(t), tip=tr(tip))
                act.setCheckable(True)
                act.setIcon(icon(icon_name))
                act.setProperty("base_icon", icon_name)
                group.addAction(act)
                self.tool_actions[tool] = act
        self.tool_actions["select"].setChecked(True)
        # (la herramienta Enlace, con las notas, como en su barra)
        self._build_link_tool(self.m_edit, self.m_tool_groups["notes"])
        m.addSeparator()
        self._action(m, tr("Tool properties…"), lambda: self.tool_dialog(self.canvas.mode))
        self.a_flatten = self._action(m, tr("Flatten annotations…"), lambda: self.flatten_dialog(),
                                      tip=tr("Make annotations part of the pages (all, those selected or those of "
                                             "some kinds), with their comments written beside them if wished"))
        m.addSeparator()
        # La búsqueda avanzada, con todas sus opciones: Ctrl+Mayús+F (Ctrl+F es de Buscar mientras se escribe)
        self.a_find = self._action(m, tr("Find and highlight…"), lambda: self.find_in_mode(), "Ctrl+Shift+F",
                                   tr("Find a word, a phrase or a pattern on the pages, and highlight (or underline, "
                                      "strike out…) the places found"))
        from .findbar import FindBar, keys

        # Buscar mientras se escribe: un panel que baja sobre la esquina de las páginas (gui/findbar.py); Ctrl+F
        # y “/”, como en Okular (la tecla es de la casilla o del editor cuando escriben en ellos)
        self.find_bar = FindBar(self)
        self.a_find_bar = self._action(m, tr("Find as you type"), lambda: self.find_bar.open_bar(), keys(),
                                       tr("A small panel that comes down over the top of the pages, finds as you "
                                          "type and highlights every place found"))
        self.a_find_bar.setIcon(icon("pdftools-find-as-you-type"))
        # F3 and Shift+F3 go on through the places of the panel, as in KDE's programs.
        self.a_find_next = self._action(m, tr("Find next"), lambda: self.find_again(1), "F3",
                                        tr("The next place of the text of Find as you type"))
        self.a_find_previous = self._action(m, tr("Find previous"), lambda: self.find_again(-1), "Shift+F3",
                                            tr("The previous place of the text of Find as you type"))
        m.addAction(self.a_find_all)

        self.m_layers = self.menuBar().addMenu(tr("&Layers"))
        self.m_layers.setToolTipsVisible(True)
        self.m_layers.aboutToShow.connect(self.layers_menu)
        m = self.m_view = self.menuBar().addMenu(tr("&View"))
        m.setToolTipsVisible(True)
        # Tema e iconos: los mismos que en Configuración > Apariencia, para cambiarlos al instante; sus casillas
        # se rehacen cada vez que se abren (otra ventana, o la Configuración, pudo cambiarlos)
        self.m_theme = m.addMenu(tr("Theme"))
        self.m_theme.setObjectName("theme")
        self.m_theme.aboutToShow.connect(self._fill_theme_menu)
        self.m_icons = m.addMenu(tr("Icons"))
        self.m_icons.setObjectName("icons")
        self.m_icons.aboutToShow.connect(self._fill_icons_menu)
        self.a_show = QAction(tr("Show annotations"), self, checkable=True, checked=True)
        self.a_show.setShortcut(QKeySequence("Ctrl+Shift+A"))
        self.a_show.setToolTip(tr("Hide them to see the document as it is without them"))
        # Hiding the annotations leaves the list as it is: only the pages are drawn again.
        self.a_show.toggled.connect(lambda _: self.refresh(table=False))
        m.addAction(self.a_show)
        self.a_only_listed = QAction(tr("Only annotations in the list"), self, checkable=True)
        self.a_only_listed.setToolTip(tr("On the page, only the annotations that the search and filters of the list "
                                         "let through"))
        self.a_only_listed.toggled.connect(lambda _: self.refresh(table=False))
        m.addAction(self.a_only_listed)
        # La acción que muestra u oculta el panel la da el propio QDockWidget; así sigue también a su botón de cerrar.
        self.a_panel = self.panel.toggleViewAction()
        self.a_panel.setText(tr("Annotations panel"))
        self.a_panel.setShortcut(QKeySequence("F4"))
        self.a_panel.setToolTip(tr("The list of the annotations, with their authors, on the right of the window"))
        m.addAction(self.a_panel)
        m.addAction(self.a_outline)
        m.addAction(self.a_form)
        self.a_thumbs = QAction(tr("Page thumbnails"), self, checkable=True, checked=True)
        self.a_thumbs.setShortcut(QKeySequence("F7"))  # (F7, como el panel lateral de Okular)
        self.a_thumbs.setToolTip(tr("The pages, small, on the left of the window"))
        self.a_thumbs.toggled.connect(self.show_thumbnails)
        m.addAction(self.a_thumbs)
        self.a_continuous = QAction(tr("Continuous scrolling"), self, checkable=True,
                                    checked=self.canvas.continuous)
        self.a_continuous.setToolTip(tr("The pages one under the other; otherwise, one page at a time"))
        self.a_continuous.toggled.connect(self.set_continuous)
        m.addAction(self.a_continuous)
        # Its opposite, by name: ticked exactly when Continuous scrolling isn't. The group is "optional" so that
        # Continuous scrolling can still be unticked by itself (by hand, or by code), as before.
        self.a_page_by_page = QAction(tr("Page by page"), self, checkable=True, checked=not self.canvas.continuous)
        self.a_page_by_page.setToolTip(tr("One page, or one row of pages, at a time: the next comes when the page "
                                          "is turned"))
        self.a_page_by_page.toggled.connect(self._page_by_page_toggled)
        m.addAction(self.a_page_by_page)
        scrolling = QActionGroup(self)
        scrolling.setExclusionPolicy(QActionGroup.ExclusionPolicy.ExclusiveOptional)
        scrolling.addAction(self.a_continuous)
        scrolling.addAction(self.a_page_by_page)
        # Una página por fila: el contrario de las vistas lado a lado de abajo, y en su mismo grupo, así que el menú
        # siempre muestra cuál está en uso.
        self.a_single = QAction(tr("Single-page view"), self, checkable=True, checked=not self.canvas.spread)
        self.a_single.setShortcut(QKeySequence("Ctrl+Shift+1"))
        self.a_single.setToolTip(tr("One page in each row, none beside it"))
        self.a_single.toggled.connect(self._single_toggled)
        m.addAction(self.a_single)
        self.a_spread = QAction(tr("Two-page view"), self, checkable=True, checked=self.canvas.spread)
        self.a_spread.setShortcut(QKeySequence("Ctrl+Shift+2"))
        self.a_spread.setToolTip(tr("The pages in pairs, as an open book; next and previous move a pair at a time"))
        m.addAction(self.a_spread)
        # Más páginas lado a lado, como las columnas de Okular: una vista de conjunto. Una sola de estas a la vez,
        # o ninguna (una página por fila)
        self.spread_actions = {2: self.a_spread}
        for k, name in ((3, tr("Three pages side by side")), (4, tr("Four pages side by side")),
                        (6, tr("Six pages side by side"))):
            act = QAction(name, self, checkable=True)
            act.setShortcut(QKeySequence(f"Ctrl+Shift+{k}"))
            act.setToolTip(tr("An overview: {count} pages in each row", count=k))
            self.spread_actions[k] = act
            setattr(self, f"a_spread{k}", act)  # (a_spread3, a_spread4, a_spread6: for menus.py)
            m.addAction(act)
        group = QActionGroup(self)
        group.setExclusionPolicy(QActionGroup.ExclusionPolicy.ExclusiveOptional)
        for k, act in self.spread_actions.items():
            group.addAction(act)
            act.setChecked(self.canvas.spread and self.canvas.across == k)
            act.toggled.connect(lambda on, k=k: self._spread_toggled(k, on))
        group.addAction(self.a_single)
        self.a_cover = QAction(tr("Show cover page"), self, checkable=True, checked=self.canvas.cover)
        self.a_cover.setToolTip(tr("With two pages side by side: the first page by itself, so that the even pages "
                                   "are on the left"))
        # (las páginas siguen lado a lado como estaban: dos, o más)
        self.a_cover.toggled.connect(lambda on: self.set_spread(self.canvas.spread, on))
        self.a_cover.setEnabled(self.canvas.spread)
        m.addAction(self.a_cover)
        # (de derecha a izquierda, como un libro en hebreo o en árabe; se recuerda, como las demás de esta lista)
        self.a_rtl = QAction(tr("Right to left"), self, checkable=True,
                             checked=self.settings.value("rtl", "false") == "true")
        self.a_rtl.setToolTip(tr("With pages side by side: the first on the right, as a book in Hebrew or Arabic; "
                                 "the arrow keys turn the pages the other way"))
        self.a_rtl.toggled.connect(self.set_rtl)
        self.canvas.rtl = self.a_rtl.isChecked()
        # (with one page a row it changes nothing: greyed out, as Show cover page, and its tick kept)
        self.a_rtl.setEnabled(self.canvas.spread)
        m.addAction(self.a_rtl)
        self._show_layout()
        # (las páginas de otro tamaño, al ancho de las demás: los escaneos de páginas desiguales no saltan)
        self.a_one_width = QAction(tr("Pages at one width"), self, checkable=True,
                                   checked=self.settings.value("one_width", "false") == "true")
        self.a_one_width.setToolTip(tr("A page wider or narrower than most is shown at their width, so that a scan "
                                       "of uneven pages doesn't jump as it scrolls"))
        self.a_one_width.toggled.connect(self.set_one_width)
        self.canvas.one_width = self.a_one_width.isChecked()
        m.addAction(self.a_one_width)
        # (sin las imágenes: más rápido en un escaneo grande, o para leer un texto sobre un fondo cargado)
        self.a_no_pictures = QAction(tr("Hide the pictures"), self, checkable=True,
                                     checked=self.settings.value("no_pictures", "false") == "true")
        self.a_no_pictures.setToolTip(tr("The pages drawn without their pictures: text and drawings only (faster "
                                         "through large scans); the file doesn't change"))
        self.a_no_pictures.toggled.connect(self.set_no_pictures)
        self.canvas.no_pictures = self.a_no_pictures.isChecked()
        m.addAction(self.a_no_pictures)
        self.a_gaps = QAction(tr("Show gaps between pages"), self, checkable=True, checked=bool(self.canvas.gap))
        self.a_gaps.setToolTip(tr("Unticked, the pages follow one another without a gap, as one long sheet"))
        self.a_gaps.toggled.connect(self.set_gaps)
        m.addAction(self.a_gaps)
        # El foco de panel en panel con el teclado (miniaturas, páginas, cada panel visible): véase access.py.
        from .access import focus_panel

        self.a_next_panel = self._action(m, tr("Next panel"), lambda: focus_panel(self, 1), "Ctrl+F6",
                                         tip=tr("The keyboard to the next part of the window: the thumbnails, the "
                                                "pages, each panel shown"))
        self.a_prev_panel = self._action(m, tr("Previous panel"), lambda: focus_panel(self, -1), "Ctrl+Shift+F6",
                                         tip=tr("The keyboard to the previous part of the window"))
        # Recortar los márgenes, como Ver > Recortar la vista de Okular; se recuerda para la próxima vez.
        self.a_trim = QAction(tr("Trim margins"), self, checkable=True, checked=self.canvas.trim)
        self.a_trim.setToolTip(tr("Only the part of each page that has ink: the white margins left out, so that "
                                  "the text is larger in the same room"))
        self.a_trim.toggled.connect(self.set_trim)
        m.addAction(self.a_trim)
        # Los enlaces y las imágenes, enmarcados, como en Okular (boxes.py); se recuerda
        self.a_box_links = QAction(tr("Outline the links"), self, checkable=True)
        self.a_box_links.setToolTip(tr("A blue frame around each link of the pages, and each address written in "
                                       "their text"))
        self.a_box_images = QAction(tr("Outline the pictures"), self, checkable=True)
        self.a_box_images.setToolTip(tr("A green frame around each picture of the pages"))
        self.a_box_fields = QAction(tr("Outline the form fields"), self, checkable=True)
        self.a_box_fields.setToolTip(tr("An orange frame around each field of a form, to see where to write"))
        self.a_box_pages = QAction(tr("Outline the page boxes"), self, checkable=True)
        self.a_box_pages.setToolTip(tr("The boxes each page declares, dotted: the paper if it is larger than what shows "
                                       "(grey), the bleed (magenta), the trim (cyan), the art (olive)"))
        for act, key in ((self.a_box_links, "box_links"), (self.a_box_images, "box_images"),
                         (self.a_box_fields, "box_fields"), (self.a_box_pages, "box_pages")):
            act.setChecked(self.settings.value(key, "false") == "true")
            act.toggled.connect(lambda on, k=key: self.set_boxes(k, on))
            m.addAction(act)
        self.canvas.set_boxes(self.a_box_links.isChecked(), self.a_box_images.isChecked(),
                              self.a_box_fields.isChecked(), self.a_box_pages.isChecked())
        self.a_split = self._action(m, tr("Split the view"), self.split_tab, "Ctrl+\\",
                                    tip=tr("This tab beside the others, on the other side of the window, to read two "
                                           "documents side by side; again, to bring it back"))
        self.a_detach = self._action(m, tr("Move tab to new window"), self.detach_tab)
        # Las dos mitades de la vista dividida, desplazadas juntas (tabs.TabHost.scroll_together)
        self.a_scroll_together = QAction(tr("Scroll the two sides together"), self, checkable=True, enabled=False)
        self.a_scroll_together.setToolTip(tr("In the split view, the other side follows this one page by page, "
                                             "the pages between them kept as they are now: a translation beside "
                                             "its original"))
        self.a_scroll_together.toggled.connect(self.scroll_together)
        self.addAction(self.a_scroll_together)  # (in File > Tabs: see menus.py)
        # El mismo documento otra vez, al otro lado (twins.py)
        self.a_second_view = QAction(tr("Open a second view"), self)
        self.a_second_view.setToolTip(tr("This document again, on the other side of the split view: the notes "
                                         "at the end beside the text; what is annotated in either is the same"))
        self.a_second_view.triggered.connect(self.second_view)
        self.addAction(self.a_second_view)
        self.a_sorter = self._action(m, tr("Page sorter…"), self.page_sorter, "Ctrl+Alt+G",
                                     tip=tr("Every page in a grid of large thumbnails, to put them in order by dragging "
                                            "them, turn, duplicate or delete them; OK makes it all as one step"))
        # (lambda: the action passes its 'checked', False, which present took for page 0: it began at the first)
        self.a_present = self._action(m, tr("Present from this page"), lambda: self.present(),
                                      "F11",
                                      tip=tr("The pages one at a time, full screen, from the page in view: arrows or "
                                             "a click turn them, Escape ends it"))
        # A pantalla completa para leer y anotar, no para presentar (como F11 de SumatraPDF frente a F5): sin menús,
        # barras ni barra de estado, las páginas como siempre; Alt muestra los menús, Escape o Ctrl+F11 lo dejan
        self.a_reading_full = self._action(m, tr("Full screen for reading"), lambda: self.reading_full_screen(),
                                           "Ctrl+F11", tip=tr("The pages alone, full screen, with every tool: Alt "
                                                              "shows the menus; Escape or Ctrl+F11 leaves"))
        self.a_reading_full.setCheckable(True)
        self.a_present_start = self._action(m, tr("Present from the first page"), lambda: self.present(0),
                                            "Shift+F11",
                                            tip=tr("Full screen, as a presentation, from the first page"))
        # Colores de lectura: solo cambia la vista de las páginas, no el archivo ni las miniaturas.
        # El motor que dibuja este documento: otro que el de Configuración, solo para él (se llena al abrirse:
        # buscar los motores cuesta)
        self.m_engine = m.addMenu(tr("Drawing engine"))
        self.m_engine.setToolTipsVisible(True)
        self.m_engine.aboutToShow.connect(self._engine_menu)
        colours = self.m_reading = m.addMenu(tr("Reading colours"))
        colours.setToolTipsVisible(True)
        group = QActionGroup(self)
        self.reading_actions: dict[str, QAction] = {}
        for name, title, _, _ in [*reading.SCHEMES, ("custom", N_("Colours of my own…"), None, None)]:
            act = colours.addAction(tr(title), lambda n=name: self.set_reading(n, ask=n == "custom"))
            act.setCheckable(True)
            act.setToolTip(tr("Only the pages in view change, not the file"))
            group.addAction(act)
            self.reading_actions[name] = act
        colours.addSeparator()
        # (las imágenes en sus colores, con cualquier esquema: como Zathura y Sioyek)
        self.a_spare_pictures = QAction(tr("Leave the pictures in their colours"), self, checkable=True)
        self.a_spare_pictures.setToolTip(tr("Photographs, plates and facsimiles as they are, in any reading "
                                            "colours"))
        self.a_spare_pictures.setChecked(self.settings.value("reading_spare", "false") == "true")
        reading.SPARE = self.a_spare_pictures.isChecked()
        self.a_spare_pictures.toggled.connect(self.set_spare_pictures)
        colours.addAction(self.a_spare_pictures)
        # Brillo, contraste y gamma de la vista, para escaneos pálidos (levels_dialog.py)
        self.a_levels = colours.addAction(tr("Brightness and contrast…"), self.levels_dialog)
        self.a_levels.setToolTip(tr("Lighter, darker, or the faded letters of a scan darker: only the view"))
        try:
            kept = tuple(float(v) for v in str(self.settings.value("levels", "")).split(",")) \
                if self.settings.value("levels", "") else reading.NORMAL_LEVELS
            if len(kept) == 3:
                reading.LEVELS = (int(kept[0]), int(kept[1]), float(kept[2]))
        except ValueError:
            pass
        # Marcado mientras los niveles no son los normales, y a su lado la vuelta a ellos sin abrir el diálogo
        self.a_levels.setCheckable(True)
        self.a_levels_normal = colours.addAction(tr("Normal brightness and contrast"),
                                                 lambda: self.set_levels(reading.NORMAL_LEVELS))
        self.a_levels_normal.setToolTip(tr("The pages as they are, without the brightness, contrast and gamma "
                                           "chosen"))
        self._show_levels()
        # La barra de lectura, como la de Skim: las flechas la mueven por las líneas (readingbar.py)
        self.a_reading_bar = QAction(tr("Reading bar"), self, checkable=True)
        self.a_reading_bar.setShortcut(QKeySequence("Ctrl+Shift+B"))
        self.a_reading_bar.setToolTip(tr("A band over the line being read: Down and Up move it, Shift+Down and "
                                         "Shift+Up cover one line more or less"))
        self.a_reading_bar.toggled.connect(self.set_reading_bar)
        m.addAction(self.a_reading_bar)
        self.a_bar_dim = QAction(tr("Reading bar: dim the rest of the page"), self, checkable=True)
        self.a_bar_dim.setChecked(self.settings.value("bar_dim", "false") == "true")
        self.a_bar_dim.toggled.connect(self.set_bar_dim)
        m.addAction(self.a_bar_dim)
        m.addSeparator()
        self.a_next_annot = self._action(m, tr("Next annotation"), lambda: self.go_annotation(1))
        self.a_prev_annot = self._action(m, tr("Previous annotation"), lambda: self.go_annotation(-1))
        m.addSeparator()
        # (with two pages side by side, a pair at a time)
        self.a_prev = self._action(m, tr("Previous page"), lambda: self.turn_page(-1),
                                   [QKeySequence("PgUp")])
        self.a_next = self._action(m, tr("Next page"), lambda: self.turn_page(1),
                                   [QKeySequence("PgDown")])
        # (Page Down sigue siendo la página siguiente; estas bajan o suben lo que se ve, menos un trozo)
        self.a_screen_down = self._action(m, tr("Down a screen"),
                                          lambda: self.column_step(1) if self._read_columns
                                          else self.canvas.scroll_screen(True),
                                          "Shift+PgDown",
                                          tip=tr("Down the height of the window, keeping in sight the last "
                                                 "lines (how many: Settings > Documents)"))
        self.a_screen_up = self._action(m, tr("Up a screen"),
                                        lambda: self.column_step(-1) if self._read_columns
                                        else self.canvas.scroll_screen(False),
                                        "Shift+PgUp")
        self.a_first = self._action(m, tr("First page"), lambda: self.show_page(0), "Ctrl+Home")
        self.a_last = self._action(m, tr("Last page"), lambda: self.show_page(self.count - 1), "Ctrl+End")
        # La historia de los saltos (enlaces, marcadores, la casilla de la página, Buscar), como en un navegador.
        self.a_back = self._action(m, tr("Previous view"), lambda: self.history_step(True),
                                   [QKeySequence("Alt+Left"), QKeySequence(QKeySequence.StandardKey.Back)],
                                   tip=tr("Back to the place before the last jump (a link, a bookmark, a page "
                                          "typed, a search)"))
        self.a_forward = self._action(m, tr("Next view"), lambda: self.history_step(False),
                                      [QKeySequence("Alt+Right"), QKeySequence(QKeySequence.StandardKey.Forward)],
                                      tip=tr("Forward again, to the place left with Previous view"))
        # (como el bisect de Zathura: partir en dos lo que queda, para dar con una página)
        self.a_halfway_on = self._action(m, tr("Halfway on"), lambda: self.halfway(True), "Ctrl+J",
                                         tip=tr("To the page halfway between this one and the last place "
                                                "jumped from (or the end); again, halfway through what is left"))
        self.a_halfway_back = self._action(m, tr("Halfway back"), lambda: self.halfway(False), "Ctrl+K",
                                           tip=tr("To the page halfway between this one and the last place "
                                                  "jumped from (or the start); again, halfway through what is "
                                                  "left"))
        # Los enlaces desde el teclado, como en Zathura: unas letras sobre cada uno (links.py)
        self.a_caret = self._action(m, tr("Caret navigation"), lambda: None,
                                    tip=tr("A caret in the text of the pages, moved with the keyboard; Shift (or v) "
                                           "selects as it moves, Ctrl+C (or y) copies"))
        self.a_caret.setCheckable(True)
        self.a_caret.setShortcut(QKeySequence("Shift+F7"))
        self.a_caret.toggled.connect(self.set_caret)
        self.a_link_hints = self._action(m, tr("Follow a link by its letters"), self.follow_by_letters,
                                         "Ctrl+Shift+K",
                                         tip=tr("Letters over each link in view: type those of one to follow it "
                                                "(Escape: none)"))
        # Una marca por documento, como Marcar página de Skim: ir a ella, y otra vez, volver
        self.a_mark_place = self._action(m, tr("Mark this place"), self.mark_place, "Ctrl+M",
                                         tip=tr("One place of each document, kept when it is closed, to come back "
                                                "to it with Go to the mark"))
        self.a_go_mark = self._action(m, tr("Go to the mark"), self.go_mark, "Ctrl+Alt+M",
                                      tip=tr("To the place marked in this document; again, back to where you were"))
        self.a_back.setIcon(icon("go-previous-view"))
        self.a_forward.setIcon(icon("go-next-view"))
        self.a_first.setIcon(icon("go-first"))
        self.a_last.setIcon(icon("go-last"))
        from .pagebar import PageNumberAction

        # (la casilla de la página como acción, para la barra Navegación de páginas y cualquier otra)
        self.a_page_number = PageNumberAction(self)
        self._update_history()
        m.addSeparator()
        self.a_goto_page = self._action(None, tr("Go to page…"), lambda: self.focus_page_box(), "Ctrl+Alt+P",
                                        tip=tr("Type a page, a label, +5 or -5, 40 %, or a word of a bookmark"))
        self.a_fit = self._action(m, tr("Fit page"), lambda: self._fit("page"), "Ctrl+0")
        self.a_fit_width = self._action(m, tr("Fit width"), lambda: self._fit("width"), "Ctrl+9")
        self.a_fit_height = self._action(m, tr("Fit height"), lambda: self._fit("height"), "Ctrl+8")
        # Leer por columnas: cada columna tan ancha como la ventana; Av Pág baja por ella y pasa a la siguiente
        self.a_read_columns = self._action(m, tr("Read by columns"), self.set_read_columns, "Ctrl+Alt+C",
                                           tip=tr("Each column of the page as wide as the window: Page Down goes "
                                                  "down it, then to the top of the next, then to the next page"))
        self.a_read_columns.setCheckable(True)
        self.a_fit_visible = self._action(m, tr("Fit visible content"), lambda: self._fit("visible"), "Ctrl+7",
                                          tip=tr("The part of the page that has ink (its margins left out), as wide "
                                                 "as the window"))
        self.a_actual = self._action(m, tr("Actual size"), self.canvas.actual_size, "Ctrl+Shift+0",
                                     tip=tr("The page at its printed size on this screen"))
        # Los ajustes, marcados mientras valen (como en Okular): al cambiar el tamaño de la ventana se ajustan otra vez
        self.fit_actions = {"page": self.a_fit, "width": self.a_fit_width, "height": self.a_fit_height,
                            "visible": self.a_fit_visible}
        # One group (with Actual size, a zoom too): drawn as radio marks, since only one holds; none, at any
        # other zoom
        fits = QActionGroup(self)
        fits.setExclusionPolicy(QActionGroup.ExclusionPolicy.ExclusiveOptional)
        for act in (*self.fit_actions.values(), self.a_actual):
            act.setCheckable(True)
            fits.addAction(act)
        m.addSeparator()
        # Girar la vista, no el archivo: el documento se abre otra vez girado como se dejó (view_state).
        self.a_turn_right = self._action(m, tr("Rotate view clockwise"), lambda: self.turn_view(90), "Ctrl+]",
                                         tip=tr("Every page is shown turned; the file stays as it is (to turn pages "
                                                "for good: Foliate, Rotate)"))
        self.a_turn_left = self._action(m, tr("Rotate view counterclockwise"), lambda: self.turn_view(-90),
                                        "Ctrl+[")
        # La disposición de siempre, y esta como la de siempre: dichas por su nombre
        self.a_usual_layout = self._action(m, tr("Usual layout"), self.usual_layout,
                                           tip=tr("This document laid out as new ones open (its own layout is "
                                                  "forgotten)"))
        self.a_layout_default = self._action(m, tr("Use this layout for new documents"), self.layout_for_new,
                                             tip=tr("The layout of this document (pages side by side or not, the "
                                                    "cover, the margins trimmed) for the documents opened from now "
                                                    "on"))
        # El giro en uso, con nombre y marcado: uno siempre (Upright cuando no hay giro)
        turns = QActionGroup(self)
        self.turn_actions = {}
        for degrees, name in ((0, tr("Upright")), (90, tr("Turned right")), (180, tr("Upside down")),
                              (270, tr("Turned left"))):
            act = self._action(m, name, lambda _on=False, d=degrees: self.set_view_turn(d))
            act.setCheckable(True)
            turns.addAction(act)
            self.turn_actions[degrees] = act
        self.a_upright, self.a_turned_right, self.a_upside_down, self.a_turned_left = self.turn_actions.values()
        self.a_upright.setChecked(True)
        # (de un valor redondo de la lista de la casilla al siguiente: 87 % pasa a 100 %, no a 109 %)
        self.a_zoom_in = self._action(m, tr("Zoom in"), lambda: self.zoom_step(1),
                                      [QKeySequence(QKeySequence.StandardKey.ZoomIn), QKeySequence("Ctrl+=")])
        self.a_zoom_out = self._action(m, tr("Zoom out"), lambda: self.zoom_step(-1),
                                       QKeySequence.StandardKey.ZoomOut)

        # Tools: what works on the document as a whole, or on several, in every mode (filled in menus.regroup)
        self.m_utils = self.menuBar().addMenu(tr("&Tools"))
        self.m_utils.setToolTipsVisible(True)
        m = self.menuBar().addMenu(tr("&Settings"))
        self.a_settings = self._action(m, tr("Settings…"), self.settings_dialog, [QKeySequence("Ctrl+,")])
        self.a_reset_defaults = self._action(m, tr("Reset to defaults…"), self.reset_all_settings,
                                             tip=tr("Every setting of the dialog Settings as it was at first (the "
                                                    "language, the recent files and the places of the documents "
                                                    "stay)"))
        # (los atajos de teclado: la pestaña Atajos del diálogo de Configuración, abierta ahí)
        self.a_keybindings = self._action(m, tr("Keybindings…"), lambda: self.settings_dialog(tab=tr("Shortcuts")),
                                          tip=tr("Change the keys of any command"))
        self.a_customize_bars = self._action(None, tr("Customize the toolbars…"), lambda: self.customize_toolbars(),
                                             tip=tr("Choose the buttons of each toolbar and their order, or add "
                                                    "toolbars of your own"))
        # Barras: cómo se ven todas (el texto, el tamaño de los iconos), bloquearlas y personalizarlas; el menú se
        # hace al abrirse, con lo que está elegido entonces.
        self.m_toolbars = m.addMenu(tr("Toolbars"))
        # (las barras de este modo, marcadas las que se ven, y luego su aspecto)
        self.m_toolbars.aboutToShow.connect(self._toolbars_menu)
        lang = self.m_language = m.addMenu(tr("Language"))
        group = QActionGroup(self)
        for code, name in interface.names().items():
            act = QAction(name, self, checkable=True)
            act.setChecked(code == interface.code())
            act.triggered.connect(lambda _=False, c=code: self.change_language(c))
            group.addAction(act)
            lang.addAction(act)
        m = self.menuBar().addMenu(tr("&Help"))
        self.a_tips = self._action(m, tr("Tips for this mode"), self.show_tips, "F1",
                                   tip=tr("What can be done in this mode, and how, shown over the pages"))
        # El manual, que va con el programa (help/MANUAL_*.pdf), en una pestaña: entero, o en la sección del modo
        self.a_manual = self._action(m, tr("User manual"), lambda: self.open_manual(),
                                     tip=tr("The manual of py-pdftools, in a tab"))
        self.a_manual_here = self._action(m, tr("User manual of this mode"), lambda: self.open_manual(here=True),
                                          "Shift+F1", tip=tr("The manual, at the section of the mode in use"))
        # La paleta de órdenes: Ctrl+Shift+P, como en VS Code; también Ctrl+Alt+I, la tecla de la barra de órdenes
        # de los programas de KDE
        self.a_palette = self._action(m, tr("Find a command…"), self.command_palette,
                                      [QKeySequence("Ctrl+Shift+P"), QKeySequence("Ctrl+Alt+I")],
                                      tip=tr("Any command of the menus, found by its name, and run"))
        # (solo aquí: el diálogo de Configuración ya no lo repite)
        self.a_check = self._action(m, tr("System check…"), self.check_configuration,
                                    tip=tr("Whether py-pdftools has what it needs (Python, its libraries, "
                                           "tesseract, Ghostscript), and whether its settings are right"))
        self.a_messages = self._action(m, tr("Recent messages…"), self.recent_messages,
                                       tip=tr("The last messages of the status bar, with their time (a click on "
                                              "the status bar shows them too)"))
        self.a_whatsnew = self._action(m, tr("What's new…"), self.whats_new,
                                       tip=tr("The changes of the latest versions of py-pdftools"))
        self.a_updates = self._action(m, tr("Check for updates…"), self.check_for_updates,
                                      tip=tr("Ask GitHub for the latest version of py-pdftools (only now, never "
                                             "by itself), and say how to install it"))
        m.addSeparator()
        self._action(m, tr("About py-pdftools"), self.about)

        for act, name in ((self.a_open, "document-open"), (self.a_save, "document-save"),
                          (self.a_save_as, "document-save-as"), (self.a_undo, "edit-undo"),
                          (self.a_redo, "edit-redo"), (self.a_delete, "edit-delete"), (self.a_prev, "go-previous"),
                          (self.a_next, "go-next"), (self.a_fit, "zoom-fit-best"),
                          (self.a_fit_width, "zoom-fit-width"), (self.a_zoom_out, "zoom-out"),
                          (self.a_zoom_in, "zoom-in"), (self.a_copy, "edit-copy"), (self.a_paste, "edit-paste"),
                          (self.a_find, "edit-find"), (self.a_print, "document-print")):
            act.setIcon(icon(name))
        self.a_sorter.setIcon(icon("pdftools-page-sorter"))
        # Las barras de todos los modos, una por cada clase de trabajo y en este orden, en una fila (cada modo
        # pone las suyas en la de abajo): el archivo; editar; lo que hace el ratón; moverse (atrás y adelante,
        # y las páginas); el zoom; buscar; y las herramientas que trabajan sobre el documento entero, como en
        # el menú Herramientas. (Imprimir está en el menú Archivo, Ctrl+P, no en la barra.)
        self.common_bars = [
            self.toolbar_of("file", tr("File"), [self.a_open, self.a_save]),
            self.toolbar_of("edit", tr("Edit"), [self.a_undo, self.a_redo, self.a_delete]),
            # (the arrow, with its menu of what it selects, and Hand: in every mode, Read too)
            self.toolbar_of("mousetools", tr("Mouse tools"), [self._pointer_action(),
                                                              self.tool_actions["hand"],
                                                              self.tool_actions["zoomarea"],
                                                              self.tool_actions["magnifier"],
                                                              self.tool_actions["snapshot"]]),
            self.toolbar_of("navigation", tr("Navigation"), [self.a_back, self.a_forward]),
            self.page_bar(),
            self.toolbar_of("zoom", tr("Zoom"), [self.a_fit, self.a_fit_width, self.a_zoom_out, self.a_zoom_in]),
            self.page_zoom_bar(),
            self.toolbar_of("find", tr("Find"), [self.a_find, self.a_find_bar]),
            self.toolbar_of("tools", tr("Tools"), [self.a_sorter, self.a_word_index]),
        ]
        self.addToolBarBreak()
        # those of the mode Annotate: a toolbar for each group of tools (Hand and Select text are in Navigation)
        self.tool_bars = []
        for (name, title), group_ in zip(TOOL_BARS, TOOLS, strict=True):
            # (Seleccionar y Seleccionar objetos van en la flecha de Herramientas del ratón: una sola flecha)
            tools = [tool for tool, _, _ in group_ if tool not in ("hand", "selecttext", "zoomarea", "magnifier",
                                                                   "snapshot", "select", "objects")]
            bar = self.toolbar_of(name, tr(title), [self.tool_actions[tool] for tool in tools])
            self._tool_button_menus(bar)
            self.tool_bars.append(bar)
            if name == "notes":  # (la herramienta Enlace, que no hace anotaciones, va con las notas)
                bar.addAction(self.tool_actions["link"])
        # La barra de estilo: los colores de la paleta y unos grosores, a un clic (como las de Skim y Xournal++)
        self.tool_bars.append(self.toolbar_of("style", tr("Colour and width"), self._style_actions()))
        # (where the annotations are saved: in the PDF or apart, the toggle of File)
        self.tool_bars.append(self.toolbar_of("annotsaving", tr("Saving the annotations"), [self.a_apart]))
        self.apply_shortcuts()

        from .menus import regroup

        regroup(self)  # (Archivo, Editar y Ver, en grupos: véase menus.py)
        # Los últimos mensajes de la barra de estado, con su hora: duran 8 segundos, y a veces se leen tarde
        from collections import deque

        self.messages = deque(maxlen=30)
        self.statusBar().messageChanged.connect(self._keep_message)
        self._bar_click = _ClickFilter(self.recent_messages, self.statusBar())
        self.statusBar().installEventFilter(self._bar_click)
        # Lo que oculta parte del documento, dicho en la barra de estado (véase _show_states)
        for act in (self.a_no_pictures, self.a_show, self.a_only_listed):
            act.toggled.connect(lambda _on: self._show_states())
        self.panel.visibilityChanged.connect(lambda _on: self._show_states())
        self._show_states()
        # View > Panels ends with the panels of the mode on
        panels = next(o for o in self.a_thumbs.associatedObjects() if isinstance(o, QMenu) and o is not self.m_view)
        panels.aboutToShow.connect(lambda m=panels: self._panels_menu(m))
        # File > Tabs lists the open documents when it opens
        tabs_menu = next(o for o in self.a_open_tab.associatedObjects() if isinstance(o, QMenu) and o is not self.m_file)
        tabs_menu.setToolTipsVisible(True)
        tabs_menu.aboutToShow.connect(lambda m=tabs_menu: self._tabs_menu(m))
        # Previous view, Next view and Go to the mark name their page while their menu is open
        for menu in {o for act in (self.a_back, self.a_forward, self.a_go_mark)
                     for o in act.associatedObjects() if isinstance(o, QMenu)}:
            menu.aboutToShow.connect(self._place_texts)
            menu.aboutToHide.connect(lambda: self._place_texts(False))

    def _tab_step(self, by: int) -> bool:
        return self.host is not None and self.host.step(self, by)

    def _tabs_menu(self, menu):
        """File > Tabs, as it opens: the open documents at its end (the one shown ticked, those with changes
        not saved marked *), and the commands that need other tabs enabled only with them."""
        for act in self.__dict__.get("_tab_list", []):
            menu.removeAction(act)
            act.deleteLater()
        self._tab_list = []
        wins = self.host.windows() if self.host is not None else [self]
        many = len(wins) > 1
        for act in (self.a_next_tab, self.a_prev_tab, self.a_close_other_tabs, self.a_tab_other_side):
            act.setEnabled(many)
        self._tab_list.append(menu.addSeparator())
        for n, win in enumerate(wins, 1):
            name = (win.path.name if win.path is not None else tr("No document")).replace("&", "&&")
            act = menu.addAction(name + (" *" if win.isWindowModified() else ""))
            act.setCheckable(True)
            act.setChecked(win is self)
            if win.path is not None:
                act.setToolTip(str(win.path))
            act.triggered.connect(lambda _=False, w=win: self.host.show_window(w) if self.host is not None else None)
            self._tab_list.append(act)

    def _place_texts(self, open_: bool = True):
        """Previous view (page 12), Next view (page 30), Go to the mark (page 140): where each goes, while the
        menu is open (OPEN_); closed, their plain names again (for the command palette and the toolbars)."""
        back, forward = self.__dict__.get("_back") or [], self.__dict__.get("_forward") or []
        mark = self.marked_place() if open_ else None
        for act, name, place in ((self.a_back, tr("Previous view"), back[-1] if back and open_ else None),
                                 (self.a_forward, tr("Next view"), forward[-1] if forward and open_ else None),
                                 (self.a_go_mark, tr("Go to the mark"), mark)):
            if place is not None and self.doc is not None and place[0] < self.count:
                act.setText(tr("{command} (page {page})", command=name, page=self.label_of(place[0])))
            else:
                act.setText(name)

    POINTERS = ("select", "objects", "selecttext")  # (what the arrow selects: annotations, objects, text)

    def _pointer_action(self) -> QAction:
        """The arrow of Mouse tools: one button for the three ways of selecting (annotations, objects of the
        page, text), chosen in its menu; it shows the one in use, and a click takes up the last one chosen. The
        keys stay those of each tool (V, Shift+V, X)."""
        if getattr(self, "a_pointer", None) is not None:
            return self.a_pointer
        act = QAction(self.tool_actions["select"].icon(), tool_name("select"), self)
        act.setCheckable(True)
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        for tool in self.POINTERS:
            menu.addAction(self.tool_actions[tool])
            self.tool_actions[tool].toggled.connect(self._pointer_follow)
        act.setMenu(menu)
        act.triggered.connect(self._pointer_clicked)
        self.a_pointer = act
        self._pointer_tool = "select"
        self._pointer_follow()
        return act

    def _pointer_clicked(self, *_):
        self.set_tool(self._pointer_tool)
        self._pointer_follow()

    def _pointer_follow(self, *_):
        """The arrow as the tool in use: its icon and name if it is one of the three, checked or not."""
        act = getattr(self, "a_pointer", None)
        if act is None:
            return
        on = next((t for t in self.POINTERS if self.tool_actions[t].isChecked()), None)
        if on is not None:
            self._pointer_tool = on
        chosen = self.tool_actions[self._pointer_tool]
        act.setIcon(chosen.icon())
        act.setText(chosen.text())
        act.setToolTip(chosen.toolTip())
        act.setChecked(on is not None)

    def _tool_button_menus(self, bar: QToolBar):
        """The buttons of the tools on BAR, each with its menu (a right click: colour, stamp, properties...)."""
        # Clic derecho sobre el botón de una herramienta: su menú de color, sello y propiedades (ver tool_menu).
        own = {tool for group_ in TOOLS for tool, _, _ in group_} - {"hand", "selecttext", "zoomarea", "magnifier", "snapshot"}
        for tool, act in self.tool_actions.items():
            button = bar.widgetForAction(act)
            if button is None or tool not in own:
                continue
            button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            button.customContextMenuRequested.connect(
                lambda pos, t=tool, b=button: self.tool_menu(t, b.mapToGlobal(pos)))

    def set_boxes(self, key: str, on: bool):
        """View > Page layout > Outline the links / the pictures / the form fields (boxes.py), kept for the next
        time."""
        self.settings.setValue(key, "true" if on else "false")
        self.canvas.set_boxes(**{key.split("_")[1]: on})

    def revert_document(self, ask: bool = True) -> bool:
        """File > Revert (F5): the document opened again from its file, as it was last saved; with changes not
        saved, after asking (ASK), since they are lost (Undo can't bring them back)."""
        if self.path is None:
            return False
        self.canvas.commit_text()
        self.keep_comment()
        if self.is_modified() and ask and QMessageBox.question(
                self, tr("Revert"),
                tr("Drop every change made to {file} since it was last saved, and open it again as it is on disk?",
                   file=self.path.name) + "\n\n" + tr("This can't be undone."),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
            return False
        page = self.page
        self.annotations, self.layers = list(self.saved), dict(self.saved_layers)
        self.drop_work()  # (los cambios sin guardar se van: no hay nada que preguntar en open_path)
        done = self.open_path(self.path, {"page": page + 1})
        if done:
            self.status(tr("{file} as it was last saved", file=self.path.name))
        return done

    def reveal_document(self) -> bool:
        """File > Open the folder it is in: the document chosen in the file manager (core/reveal.py)."""
        if self.path is None:
            return False
        return self.reveal_file(self.path)

    @staticmethod
    def reveal_file(path) -> bool:
        """PATH shown chosen in the file manager (or its folder opened, where that can't be done)."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        from ..core.reveal import reveal

        return reveal(Path(path), lambda folder: QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))))

    def status_made(self, path, text: str, error: bool = False) -> None:
        """TEXT, of a file (or a folder) just written at PATH: in the status bar, and in a notice with Open in a tab
        (a PDF not open already) and Show in the folder, as PDFsam does when a task ends. With ERROR (written, but
        not as wished), both say it as an error, and the notice stays until closed."""
        self.status(text, error)
        path = Path(path)
        actions = []
        from .tabs import open_in_tab

        is_open = any(w.path is not None and w.path.resolve() == path.resolve() for w in _WINDOWS + [self]
                      if getattr(w, "path", None) is not None) if path.exists() else True
        if path.suffix.lower() == ".pdf" and path.is_file() and not is_open:
            actions.append((tr("Open in a tab"), lambda: open_in_tab(path, near=self)))
        if path.exists():
            actions.append((tr("Show in the folder"), lambda: self.reveal_file(path)))
        self.notify(text, actions, error)

    # El orden de la sección de cada modo entre las del manual (las mismas en los dos idiomas)
    MANUAL_SECTIONS = {"read": 4, "annotate": 5, "redact": 7, "ocr": 8, "pages": 9, "impose": 11}

    @staticmethod
    def manual_path() -> Path | None:
        """The manual of the language of the interface (or the English one): the copy that goes with the program,
        or that of docs/ when running from the source."""
        from ..core import interface

        here = Path(__file__).resolve().parent.parent
        lang = "es" if interface.code().startswith("es") else "en"
        for folder in (here / "help", here.parent.parent / "docs"):
            for code in (lang, "en"):
                path = folder / f"MANUAL_{code}.pdf"
                if path.is_file():
                    return path
        return None

    def open_manual(self, here: bool = False):
        """Help > User manual: the manual in a tab (HERE: at the section of the mode in use). Its window."""
        from .tabs import open_in_tab

        path = self.manual_path()
        if path is None:
            self.status(tr("The manual is not installed with this copy of py-pdftools"), error=True)
            return None
        place = ""
        if here and self.mode in self.MANUAL_SECTIONS:
            try:
                import pymupdf

                with pymupdf.open(path) as doc:
                    tops = [e for e in doc.get_toc() if e[0] == 1]
                n = self.MANUAL_SECTIONS[self.mode]
                if n < len(tops):
                    place = f"#page={tops[n][2]}"
            except (RuntimeError, ValueError):
                place = ""
        return open_in_tab(f"{path}{place}", near=self)

    def reading_full_screen(self, on: bool | None = None) -> bool:
        """View > Full screen for reading (ON: on or off; None: the other way): the menus, the toolbars and the
        status bar hidden, the window (or its window of tabs) full screen; what was shown comes back. Whether on."""
        top = self.window()
        state = self.__dict__.get("_reading_full")
        on = state is None if on is None else on
        if on and state is None:
            bars = [b for b in self.toolbars() if b.isVisible()]
            self._reading_full = {"bars": bars, "status": self.statusBar().isVisible(),
                                  "menu": self.menuBar().isVisible(), "full": top.isFullScreen()}
            for b in bars:
                b.hide()
            self.statusBar().hide()
            self.menuBar().hide()
            top.showFullScreen()
            from PySide6.QtWidgets import QApplication

            QApplication.instance().installEventFilter(self._reading_keys())
            self.status(tr("Full screen for reading: Alt shows the menus; Escape or Ctrl+F11 leaves"))
        elif not on and state is not None:
            for b in state["bars"]:
                b.show()
            self.statusBar().setVisible(state["status"])
            self.menuBar().setVisible(state["menu"])
            if not state["full"]:
                top.showNormal()
            from PySide6.QtWidgets import QApplication

            QApplication.instance().removeEventFilter(self._reading_keys())
            self._reading_full = None
        self.a_reading_full.setChecked(self.__dict__.get("_reading_full") is not None)
        return self.a_reading_full.isChecked()

    def _reading_keys(self):
        """The keys of the full screen for reading: Alt alone shows or hides the menus; Escape, with nothing
        chosen nor being written, leaves."""
        found = self.__dict__.get("_reading_filter")
        if found is not None:
            return found
        from PySide6.QtCore import QObject

        window = self

        class Keys(QObject):
            alone = False

            def eventFilter(self, obj, event):
                kind = event.type()
                if kind == QEvent.Type.KeyPress:
                    self.alone = event.key() == Qt.Key.Key_Alt
                    if event.key() == Qt.Key.Key_Escape and not window.selected and not window.canvas.text_sel \
                            and window.canvas._editor is None and window.isActiveWindow():
                        window.reading_full_screen(False)
                        return True
                elif kind == QEvent.Type.KeyRelease and event.key() == Qt.Key.Key_Alt and self.alone:
                    self.alone = False
                    if window.isActiveWindow():
                        window.menuBar().setVisible(not window.menuBar().isVisible())
                return False

        self._reading_filter = Keys(self)
        return self._reading_filter

    def check_for_updates(self):
        """Help > Check for a new version (see updating.py)."""
        from .updating import check_for_updates

        return check_for_updates(self)

    def check_configuration(self):
        """Help > Check the configuration (see health_dialog.py), with the shortcuts of this window."""
        from .health_dialog import HealthDialog

        HealthDialog(self, self).exec()

    def steps_dialog(self):
        """Tools > Run steps on several files (see steps_dialog.py)."""
        from .steps_dialog import StepsDialog

        StepsDialog(self).exec()

    def word_index(self):
        """Edit > Word index: the pages of each term of a list (see wordindex_dialog.py)."""
        if self.doc is None:
            return
        from .wordindex_dialog import WordIndexDialog

        WordIndexDialog(self).exec()

    def document_properties(self):
        """File > PDF properties: what the document is, and its fonts (see docprops_dialog.py)."""
        if self.doc is None:
            return
        from .docprops_dialog import DocumentPropertiesDialog

        DocumentPropertiesDialog(self.doc, self.path, self, engine=self.canvas.backend).exec()

    def page_zoom_bar(self) -> QToolBar:
        """The toolbar Zoom box: the box of the zoom, once fixed above the pages; as a toolbar, it can be moved
        anywhere or hidden. Its widget is always this one, so it is not one of those changed in Customize the
        toolbars. (The box of the page is in Page navigation only: it was here too, which showed it twice.)"""
        # (el nombre de objeto sigue siendo "pagezoom", para que la barra conserve su lugar guardado)
        bar = self.toolbar_of(PAGE_ZOOM, tr("Zoom box"), [])
        bar.addWidget(self.zoom_label)
        return bar

    def page_bar(self) -> QToolBar:
        """The toolbar Page navigation (see pagebar.py), in the row of the toolbars of every mode, after
        Navigation. (It was at the bottom of the window until 1.8.12: a place kept from then stays.)"""
        from .pagebar import NAME

        return self.toolbar_of(NAME, tr("Page navigation"), [self.a_first, self.a_prev, self.a_page_number,
                                                              self.a_next, self.a_last])

    def toolbar_of(self, name: str, title: str, actions: list) -> QToolBar:
        """A new toolbar NAME (its object name, which keeps its place between sessions), with ACTIONS."""
        bar = QToolBar(title, self)
        bar.setObjectName(name)
        bar.setIconSize(QSize(22, 22))
        for act in actions:
            bar.addAction(act)
        self.addToolBar(bar)
        return bar

    def toolbars(self) -> list[QToolBar]:
        """The toolbars of the window (not those of the workspace of Impose, inside it)."""
        # findChildren searches the whole tree: the workspace of Impose has toolbars of its own, left out here by
        # their parent.
        return [bar for bar in self.findChildren(QToolBar) if bar.parent() is self]

    def _bars_of_mode(self) -> list:
        """The toolbars of the mode on, and of all (not those of the other modes, nor the bar of the modes)."""
        mode = self.modes.get(self.mode) if hasattr(self, "modes") else None
        # Fuera, las barras de los otros modos: mostrarlas dejaría a la vista herramientas desactivadas
        others = {id(b) for m in getattr(self, "modes", {}).values() if m is not mode for b in m.bars + m.docks}
        return [bar for bar in self.toolbars() if id(bar) not in others and bar is not getattr(self, "modes_bar", None)]

    def _toolbars_menu(self):
        """Settings > Toolbars, as it opens: the toolbars of this mode (ticked: shown), then their looks."""
        m = self.m_toolbars
        m.clear()
        for bar in self._bars_of_mode():
            m.addAction(bar.toggleViewAction())
        m.addSeparator()
        self.looks_menu(m)

    def _panels_menu(self, menu):
        """View > Panels, as it opens: at its end, the panels of the mode on (Page labels in Foliate...), under
        the mode's name; before, only through a right click on a toolbar."""
        from .modes import TITLES

        for act in self.__dict__.get("_mode_panels", []):
            menu.removeAction(act)
        self._mode_panels = []
        mode = self.modes.get(self.mode) if hasattr(self, "modes") else None
        if mode is None or not mode.docks:
            return
        self._mode_panels.append(menu.addSection(tr(TITLES.get(mode.key, mode.key))))
        for dock in mode.docks:
            act = dock.toggleViewAction()
            menu.addAction(act)
            self._mode_panels.append(act)

    def createPopupMenu(self) -> QMenu:
        """The menu of the toolbars and panels (a right click on them): only those of the mode on, and of all."""
        menu = QMenu(self)
        mode = self.modes.get(self.mode) if hasattr(self, "modes") else None
        for bar in self._bars_of_mode():
            menu.addAction(bar.toggleViewAction())
        if mode is not None and mode.docks:
            menu.addSeparator()
            for dock in mode.docks:
                menu.addAction(dock.toggleViewAction())
        if hasattr(self, "a_customize_bars"):
            # La posición del texto y el tamaño de los iconos, de todas las barras (como en Configuración >
            # Barras de herramientas); cada una por separado, en el diálogo de personalizarlas.
            menu.addSeparator()
            self.looks_menu(menu)
        return menu

    def tool_colours(self) -> None:
        """Each tool's button with a stripe of the colour it will use (as Okular's colour buttons), and the canvas
        told the colour and width of the pens, for their pointer."""
        for tool, act in self.tool_actions.items():
            name = act.property("base_icon")
            if not name:
                continue
            color = self.prefs.style(tool).color if tool in settings.STYLES else ""
            pinned = tool in settings.STYLES and tool in ANNOTATING and self.prefs.style(tool).sticky
            act.setIcon(colors.striped(icon(name), color, pinned) if color or pinned else icon(name))
        self.canvas.pen_looks = {t: (self.prefs.style(t).color, self.prefs.style(t).width,
                                     self.prefs.style(t).opacity) for t in ("ink", "marker") if t in settings.STYLES}
        self.canvas.update_cursor()

    def apply_shortcuts(self):
        """The keys of the settings, given to the actions."""
        # Only these actions have keys the user can change in Settings; the others keep Qt's standard shortcuts.
        actions = dict(self.tool_actions)
        actions.update({"comment": self.a_comment, "next": self.a_next_annot, "previous": self.a_prev_annot,
                        "copy": self.a_copy, "paste": self.a_paste, "duplicate": self.a_duplicate,
                        "properties": self.a_props, "group": self.a_group, "ungroup": self.a_ungroup})
        for name, act in actions.items():
            act.setShortcut(QKeySequence(self.prefs.shortcut(name)))
        commandkeys.apply(self)  # (and those of every other command)
        self.tool_colours()
        self._toolbar_tips()

    # ----------------------------------------------------------------- the modes

    def _build_modes(self):
        """The modes (see modes/), and the bar that chooses one (Ctrl+1, Ctrl+2 ...)."""
        # Anotar es dueño de todo salvo las cajas de censura, que pertenecen al modo Censurar.
        annotate = Mode("annotate", lambda a: a.kind != "redact", bars=list(self.tool_bars), docks=[self.panel],
                        menus=[self.m_tools.menuAction(), self.m_layers.menuAction()],
                        # Seleccionar y Mano valen en todos los modos; las otras herramientas, solo en Anotar.
                        # (Seleccionar objetos y Enlace cambian el documento mismo: valen también en Editar PDF)
                        actions=[act for tool, act in self.tool_actions.items()
                                 if tool not in ("select", "hand", "selecttext", "zoomarea", "magnifier", "snapshot",
                                                 "objects", "link")])
        # Leer: solo las páginas y sus miniaturas; nada es suyo, y el ratón mueve las páginas (la mano).
        read = Mode("read", lambda a: False, without=("edit",), entered=lambda: self.set_tool(self.default_tool()))
        self.hints["read"] = tr("Scroll through the pages, or drag them with the mouse; Ctrl and the mouse wheel "
                                "zoom. Choose another mode, above, to annotate, redact, foliate or impose the "
                                "document.")
        redact, pages, impose = self._build_redact(), self._build_pages(), self._build_impose()
        ocr_mode = self._build_ocr()
        edit_mode = self._build_editpdf()  # (the last: Ctrl+E, after those there were)
        # (in this order on the bar, and for Ctrl+1 ... Ctrl+6; 'pages' is the mode Foliate; OCR comes before
        # the modes that mark text, since it gives scanned pages their text)
        self.modes: dict[str, Mode] = {"read": read, "ocr": ocr_mode, "redact": redact, "annotate": annotate,
                                       "pages": pages, "impose": impose, "editpdf": edit_mode}
        bar = QToolBar(tr("Modes"))
        self.modes_bar = bar
        bar.setObjectName("modes")
        # Icono y nombre: los modos se reconocen por su nombre, y el icono los distingue de un vistazo.
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        bar.setIconSize(QSize(20, 20))
        group = QActionGroup(self)
        self.mode_actions: dict[str, QAction] = {}
        # Ctrl+1 a Ctrl+6 siguen el orden del diccionario: leer, OCR, censurar, anotar, foliar, imponer; editar PDF, Ctrl+E.
        for n, key in enumerate(self.modes, 1):
            act = QAction(icon(MODE_ICONS[key]), tr(TITLES[key]), self, checkable=True)
            act.setToolTip(tr(TIPS[key]))
            # (en la barra, la pista del botón dice el nombre del modo, su tecla y esto: ver _toolbar_tips)
            act.setStatusTip(tr(TIPS[key]))
            # (Editar PDF, el séptimo, con Ctrl+E: Ctrl+7 es Ajustar al contenido visible desde antes)
            act.setShortcut(QKeySequence("Ctrl+E" if key == "editpdf" else f"Ctrl+{n}"))
            act.triggered.connect(lambda _=False, k=key: self.set_mode(k))
            group.addAction(act)
            bar.addAction(act)
            self.mode_actions[key] = act
        # La barra de los modos va primero en la fila de arriba, antes de la de Archivo.
        self.insertToolBar(self.common_bars[0], bar)

    def unmarked(self) -> list[Annotation]:
        """The annotations without the redaction boxes: for copies that make the annotations part of the
        pages, or print them (a box flattened there would hide what is under it, which would still be in
        the file: only a redacted copy, made in the mode Redact, takes it out)."""
        return [a for a in self.annotations if a.kind != "redact"]

    def _mode_enable(self):
        """The actions of the modes that are not on, disabled (their tools, and their shortcuts)."""
        for other in self.modes.values():
            if other.key != self.mode:
                for act in other.actions:
                    act.setEnabled(False)

    _text_index = None

    def text_index(self):
        """The index of the text of the document shown (annotate/textindex.py), one for every search: Find as
        you type, Find all and Find and highlight read each page once between them. A new one when the
        document is another (opening a file, or a change of its pages, which loads a new copy)."""
        from ..annotate.textindex import TextIndex

        if self.doc is None:
            return None
        if self._text_index is None or self._text_index.doc is not self.doc:
            self._text_index = TextIndex(self.doc)
        return self._text_index

    def read_ahead(self):
        """Read the pages of the document shown into its index (text_index), a few milliseconds at a time while
        the program is idle, so that the first search doesn't wait for them; it stops when every page is read."""
        timer = getattr(self, "_reader", None)
        if timer is None:
            timer = self._reader = QTimer(self)
            timer.setInterval(0)
            timer.timeout.connect(self._read_some)
        timer.start()

    def _read_some(self):
        import time

        index = self.text_index()
        if index is None or not index.read_some_for(time.perf_counter() + 0.008):
            self._reader.stop()

    def find_again(self, by: int):
        """The next place (BY 1) or the previous one (BY -1) of the text of Find as you type; with no text
        yet, or the panel closed, the panel comes down (with its last text, searched again)."""
        bar = self.find_bar
        if bar.isVisible() and not bar.closing and bar.text().strip():
            bar.step(by)
        else:
            bar.open_bar()

    def find_in_mode(self):
        """Find: and highlight (Annotate), or redact (Redact)."""
        if self.mode == "redact":
            self.redact_find_dialog()
        else:
            self.find_dialog()

    def owns(self, a: Annotation) -> bool:
        """Whether A is an annotation of the mode on (one the mouse, the list and the Edit menu work on)."""
        mode = self.modes.get(self.mode)
        return mode is None or mode.owns(a)

    def set_mode(self, key: str):
        """Turn on the mode KEY (see modes/): its toolbars, panels and menus are shown, those of the others hidden."""
        if key not in self.modes:
            key = DEFAULT_MODE
        if key == self.mode:
            return
        old = self.modes.get(self.mode)
        # El texto que se esté escribiendo en el lienzo, o un polígono a medias, se cierra antes de salir del modo.
        if old is not None:
            self.canvas.commit_text()
            self.canvas.cancel_polygon()
            # The arrangement of the window it leaves is kept, to come back with it (see arrangement).
            self.keep_arrangement()
            old.left()
        self.mode = key
        mode = self.modes[key]
        # Las barras comunes solo se tocan si cambia lo que el modo excluye (Imponer no usa buscar, navegar ni zoom).
        if old is None or old.without != mode.without:
            for bar in self.common_bars:
                bar.setVisible(bar.objectName() not in mode.without)
        for other in self.modes.values():
            on = other is mode
            for bar in other.bars:
                bar.setVisible(on)
            for act in other.menus:
                act.setVisible(on)
            for act in other.actions:
                act.setEnabled(on)
            for dock in other.docks:
                dock.setVisible(on)
        # La disposición propia del modo, si ya tiene una: dónde están sus barras y paneles, cuáles se ven.
        self.arrange(key)
        if key == "annotate":
            # El panel de las anotaciones se abre solo si la configuración lo pide (Configuración > Aspecto),
            # diga lo que diga la disposición guardada; View > Panels > Annotations panel (F4) lo muestra igual.
            self.panel.setVisible(bool(appearance.value("annot_panel")))
        self.mode_actions[key].setChecked(True)
        # (the loop above enabled the actions of the mode: without a document, those that need one are greyed)
        if self.doc is None:
            self._document_actions(False)
        if appearance.value("hints"):  # (Settings > Appearance; F1 shows it all the same)
            self.hint.show_text(self.hints.get(key, ""))
        self._mode_enable()
        # El lienzo solo deja seleccionar o mover las anotaciones del modo; las demás se ven, pero no se tocan.
        self.canvas.touchable = mode.owns
        # A selection kept across modes must not include annotations the new mode doesn't own.
        self.selected = [i for i in self.selected if mode.owns(self.annotations[i])]
        # (la herramienta que el modo elige no dice su consejo: lo dice el modo)
        self._quiet_tool_hint = True
        try:
            # Se vuelve a la herramienta de siempre: la anterior podía ser de otro modo, cuyas acciones quedan
            # desactivadas; el modo puede luego elegir la suya (Censurar, Páginas)
            self.set_tool(self.default_tool())
            mode.entered()
        finally:
            self._quiet_tool_hint = False
        self.settings.setValue("mode", key)
        self.refresh()
        from .access import name_widgets

        name_widgets(self)  # (los paneles del modo, hechos al entrar en él, también con nombre)

    def command_palette(self):
        """Help > Find a command (see palette.py)."""
        from .palette import open_palette

        return open_palette(self)

    def show_tips(self):
        """Help > Tips for this mode (F1): the hint of the mode on, over the pages, again."""
        self.hint.show_text(self.hints.get(self.mode, ""))

    def close_document(self) -> bool:
        """File > Close document (Ctrl+W): this document only, the program staying open. Its tab (or its window)
        goes if there are others; the last one leaves an empty window (or tab) in its place."""
        from . import open_window

        if any(w is not self and w.is_open() for w in _WINDOWS):
            return self.close()
        if self.path is None:  # (ya vacía, y es la única: no hay nada que cerrar)
            self.status(tr("No document is open"))
            return False
        # Primero la pregunta por los cambios: la ventana (o pestaña) vacía que viene después pasaba al frente,
        # y el documento parecía cerrado antes de que se preguntara por él
        self.canvas.commit_text()
        self.keep_comment()
        if not self.maybe_discard():
            return False
        self._asked = True  # (closeEvent doesn't ask again: Discard leaves it modified)
        # La ventana vacía se abre antes de cerrar esta: con ninguna abierta, el programa terminaría.
        if self.host is not None:
            from .tabs import open_in_tab

            fresh = open_in_tab(None, near=self)
        else:
            fresh = open_window(None)
            if fresh.host is None:
                fresh.setGeometry(self.geometry())
        if self.close():
            if fresh.host is not None:
                fresh.host.show_window(fresh)
            return True
        # (it didn't close after all: the empty one goes)
        self._asked = False
        fresh.close()
        return False

    def _choice_menu(self, menu: QMenu, choices: list, now: str):
        """MENU emptied and filled with CHOICES ((key, name), or None for a separator), one of them ticked (NOW);
        see _choice_made."""
        menu.clear()
        group = QActionGroup(menu)
        for item in choices:
            if item is None:
                menu.addSeparator()
                continue
            key, name = item
            act = menu.addAction(name)
            act.setCheckable(True)
            act.setChecked(key == now)
            act.setData(key)
            group.addAction(act)
        # (the group of the last time goes, with its actions, which clear() deleted)
        groups = self.__dict__.setdefault("_choice_groups", {})
        if menu.objectName() in groups:
            groups[menu.objectName()].deleteLater()
        groups[menu.objectName()] = group
        group.triggered.connect(self._choice_made)

    def _choice_made(self, act: QAction):
        if act.parent() is self.m_theme:
            self.set_theme(act.data())
        elif act.parent() is self.m_icons:
            self.set_icons(act.data())

    def _fill_theme_menu(self):
        from . import appearance

        self._choice_menu(self.m_theme, [(k, tr(appearance.THEME_NAMES[k])) for k in appearance.THEMES],
                          appearance.value("theme"))

    def _fill_icons_menu(self):
        from . import appearance

        installed = appearance.installed_icon_themes()
        now = appearance.value("icons")
        if now not in appearance.ICON_CHOICES and now not in dict(installed):  # (a theme no longer installed)
            now = "system"
        choices = [(k, tr(name)) for k, name in appearance.ICON_CHOICES.items()]
        self._choice_menu(self.m_icons, choices + ([None] + installed if installed else []), now)

    def set_theme(self, key: str):
        """View > Theme: the colours of every window, at once, and kept (as in Settings > Appearance)."""
        from ..core import config
        from . import appearance

        try:
            config.set("theme", key)
        except OSError as e:
            self.status(tr("Could not keep the setting: {error}", error=e), error=True)
            return
        appearance.apply_theme()

    def set_icons(self, key: str):
        """View > Icons: the icon theme of every window, at once, and kept (as in Settings > Appearance)."""
        from ..core import config
        from . import appearance

        try:
            config.set("icons", key)
        except OSError as e:
            self.status(tr("Could not keep the setting: {error}", error=e), error=True)
            return
        appearance.apply_icons()

    def quit_program(self) -> bool:
        """File > Quit: every window closed; the program in the background goes on, in the tray, unless Settings >
        General says Quit ends it too (the tray's own Quit always ends it)."""
        from ..core import config
        from . import quit_all

        try:
            ends_all = bool(config.get("quit_ends_all"))
        except config.ConfigError:
            ends_all = False
        return quit_all(windows_only=not ends_all)

    def keep_arrangement(self):
        """Keep the arrangement of the window in the mode on (its toolbars and panels, where they are and which
        are shown; the thumbnails, and the width of the pages beside them), to give it back when the mode is
        chosen again, in this session or another (see arrange)."""
        if not self.mode:
            return
        self.settings.setValue(f"arrangement/{self.mode}/state", self.saveState())
        self.settings.setValue(f"arrangement/{self.mode}/splitter", self.splitter.saveState())
        self.settings.setValue(f"arrangement/{self.mode}/thumbnails", self.a_thumbs.isChecked())

    def arrange(self, key: str):
        """The arrangement of the window kept for the mode KEY, if it has one: then, whatever it says, only
        the toolbars, panels and menus of that mode are shown (and of every mode, but those it has no use for)."""
        state = self.settings.value(f"arrangement/{key}/state")
        if isinstance(state, QByteArray):
            # The bookmarks stay as the user left them: their panel isn't part of a mode's arrangement
            bookmarks = self.outline_dock.isVisibleTo(self)
            self.restoreState(state)
            self.schedule_pack()  # (an arrangement kept before may have the empty spaces of a drag)
            self.outline_dock.setVisible(bookmarks)
            mode = self.modes[key]
            for other in self.modes.values():
                if other is not mode:
                    for item in other.bars + other.docks:
                        item.setVisible(False)
            for bar in self.common_bars:
                if bar.objectName() in mode.without:
                    bar.setVisible(False)
            self.modes_bar.setVisible(True)
        split = self.settings.value(f"arrangement/{key}/splitter")
        if isinstance(split, QByteArray):
            self.splitter.restoreState(split)
        thumbs = self.settings.value(f"arrangement/{key}/thumbnails")
        if thumbs is not None:
            on = thumbs in (True, "true")
            self.a_thumbs.setChecked(on)
            self.show_thumbnails(on)

    # ----------------------------------------------------------------- the window's state (kept by Qt between sessions)

    def _restore_reading(self):
        """The reading colours of the last time."""
        name = str(self.settings.value("reading", ""))
        custom = str(self.settings.value("reading_custom", ""))
        try:
            pair = tuple(int(v) for v in custom.split(",")) if custom else None
        except ValueError:
            pair = None
        reading.TINT = reading.tint_of(name, pair)
        self._check_reading()

    def _restore(self):
        self._restore_reading()
        geo = self.settings.value("geometry")
        if isinstance(geo, QByteArray):
            self.restoreGeometry(geo)
            fit_on_screen(self)  # (kept on another monitor, or larger than this one: brought back)
        else:
            self.resize(1360, 900)
        split = self.settings.value("splitter2")
        if isinstance(split, QByteArray):
            self.splitter.restoreState(split)
        self.a_thumbs.setChecked(self.settings.value("thumbnails", True, type=bool))
        self.show_thumbnails(self.a_thumbs.isChecked())
        mark = self.settings.value("mark", "check")
        self.mark = mark if mark in MARKS else "check"
        # restoreState goes last: it needs every toolbar and dock of every mode to exist, with its object name.
        # (las disposiciones guardadas con otro orden de las barras se ponen antes en el de ahora: toolbars.py)
        self.update_toolbar_order()
        bars = self.settings.value("toolbars")
        if isinstance(bars, QByteArray):
            self.restoreState(bars)
        # Los marcadores empiezan ocultos en cada sesión; F5 los abre
        self.outline_dock.hide()

    def save_settings(self):
        if self.host is None:  # (a tab's size is its window's)
            self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("splitter2", self.splitter.saveState())
        self.settings.setValue("thumbnails", self.a_thumbs.isChecked())
        self.settings.setValue("toolbars", self.saveState())
        self.keep_arrangement()  # (that of the mode on, to come back with it)
        self.settings.sync()

    _floating_hidden: list = []  # (the toolbars and panels out of the window, hidden with it: see hideEvent)

    def floating_parts(self) -> list:
        """The toolbars and panels of this window dragged out of it (each a window of its own)."""
        return [w for w in (*self.findChildren(QToolBar), *self.findChildren(QDockWidget))
                if w.parent() is self and w.isFloating()]

    def hideEvent(self, event):
        super().hideEvent(event)
        # Como ventana propia, Qt oculta con ella sus barras y paneles sueltos; como pestaña (o al cerrarse su
        # ventana de pestañas) no: quedaban a la vista, con su icono en la barra de tareas, sin la ventana.
        if self.isWindow() or event.spontaneous():
            return
        self._floating_hidden = [w for w in self.floating_parts() if w.isVisible()]
        for part in self._floating_hidden:
            part.hide()

    def showEvent(self, event):
        super().showEvent(event)
        from . import sidebuttons

        sidebuttons.watch(self)  # (the filter of the side buttons, on the QWindow it is shown in: its own or the tabs')
        hidden, self._floating_hidden = self._floating_hidden, []
        for part in hidden:
            if part.isFloating():  # (back, as they were: unless they were docked meanwhile)
                part.show()

    def closeEvent(self, event):
        self.canvas.commit_text()
        self.keep_comment()
        if not self._asked and not self.maybe_discard():
            event.ignore()
            return
        twin = self.twin_of is not None
        if twin:  # (a second view: the first goes on, with its recovery copy and its place)
            if self in self.twin_of.twins:
                self.twin_of.twins.remove(self)
        else:
            from .twins import close_twins

            close_twins(self)
        # El usuario ya aceptó cerrar (guardó o descartó): la copia de recuperación sobra.
        if self.path is not None and not twin:
            recovery.discard(self.path)
        if self.finder is not None:
            self.finder.close()
        if not twin:
            self.remember_file_place()  # (where it was left, to open it there again)
        self.close_snapshots()  # (kept: they come back with the document)
        from . import _QUITTING, save_session

        # The last window closed (not by Quit, which saved them all; nor as a tab of a window of tabs that is closing,
        # which saved all its tabs): its document is the session to reopen.
        closing_host = self.host is not None and getattr(self.host, "session_saved", False)
        if not _QUITTING and not closing_host and not twin \
                and not any(w is not self and w.is_open() for w in _WINDOWS):
            save_session([self.path])
        # Removes the temporary folder of the working copies; unsaved changes of the document itself go with it.
        self.drop_work()
        if self._workspace is not None:  # (made only if the mode Impose was entered)
            self._workspace.close_down()
        self.save_settings()
        super().closeEvent(event)
        if self.host is not None:  # (its tab goes: see tabs.py)
            self.host.window_closed(self)

    def is_open(self) -> bool:
        """Shown, by itself or as a tab (a tab behind another is not visible, but open)."""
        if self.host is not None:
            return self.host.isVisible() and self in self.host.windows()
        return self.isVisible()

    def reopen_tab(self):
        from .tabs import reopen_closed

        if reopen_closed(near=self) is None:
            self.status(tr("No tab was closed"))

    def open_tab_dialog(self):
        # (todo lo que abre, varios a la vez, cada uno en su pestaña)
        names, _ = QFileDialog.getOpenFileNames(self, tr("Open PDF"), self.last_dir(), self._open_filters())
        if names:
            self.open_paths([Path(n) for n in names], all_in_tabs=True)

    def split_tab(self):
        """This tab to the other side of its window (the split view), or back."""
        if self.host is None or not self.host.move_to_other_side(self):
            self.status(tr("Open another document in a tab first (File > Open in a new tab)"), error=True)

    def second_view(self):
        """File > Tabs > Open a second view: see twins.py."""
        from .twins import open_twin

        if self.doc is None:
            return None
        if self.host is None:
            # (una ventana sin pestañas: la segunda vista necesita una ventana de pestañas)
            self.status(tr("A second view opens in a window of tabs (Settings > General > Open documents in "
                           "tabs of one window)"), error=True)
            return None
        return open_twin(self)

    def scroll_together(self, on: bool):
        if self.host is None or not self.host.scroll_together(on):
            if on:
                self.status(tr("Split the view first (View > Split the view), with a document on each side"),
                            error=True)
            return
        self.status(tr("The two sides scroll together") if on else tr("Each side scrolls alone"))

    def detach_tab(self):
        if self.host is not None:
            self.host.detach(self)

    def export_state(self) -> dict:
        """What a new window needs to carry on with the same document."""
        self.canvas.commit_text()
        self.keep_comment()
        # La copia de trabajo y su carpeta pasan a la ventana nueva (los DocState del historial están en ella);
        # la vieja la suelta, para no borrarla al irse.
        state = {"path": self.path, "password": self.password, "annotations": self.annotations,
                 "saved": self.saved, "undo": self.undo_stack, "redo": self.redo_stack, "page": self.page,
                 "tool": self.canvas.mode, "work": self.work, "work_dir": self._work_dir, "works": self._works,
                 "storage": self.storage, "kept_file": self.kept_file, "kept_raws": self.kept_raws}
        self.work, self._work_dir = None, None
        return state

    def adopt_state(self, state: dict):
        self.set_tool(state["tool"])
        if state["path"] is None or self._load(state["path"], state["password"]) is None:
            self.refresh()
            return
        if state.get("work") is not None:  # (shown from the working copy, as the old window showed it)
            self._work_dir, self._works = state["work_dir"], state["works"]
            if self._load_work(state["work"], state["page"]) is None:
                self.drop_work()
        # The annotations of the old window replace those just read: they include the changes not yet saved.
        self.annotations, self.saved = list(state["annotations"]), list(state["saved"])
        self.storage, self.kept_file = state.get("storage", "pdf"), state.get("kept_file")
        self.kept_raws = dict(state.get("kept_raws") or {})
        self.undo_stack, self.redo_stack = list(state["undo"]), list(state["redo"])
        self.refresh()
        self.show_page(state["page"])

    def last_dir(self) -> str:
        """Where the file dialogs start: the last folder used, or the document's (Settings > Documents)."""
        if appearance.value("dialogs") == "document" and self.path is not None:
            return str(self.path.parent)
        return self.settings.value("last_dir", str(Path.home()))

    # ----------------------------------------------------------------- language

    def change_language(self, code: str):
        """Use CODE for the interface, keep it in the configuration file, and
        build the window again in that language."""
        if code == interface.code():
            return
        if not interface.use(code):
            self.warn(tr("Language"), tr("The language of the interface could not be changed: {error}",
                                         error=interface.error()))
            interface.use(config.get("interface"))
            return
        try:
            config.set("interface", code)
        except OSError as e:
            self.status(tr("Could not keep the setting: {error}", error=e), error=True)
        install_qt_translations()
        self.save_settings()
        host = self.host
        if host is not None:  # (the new window takes this one's tab; the window of tabs stays meanwhile)
            host.closing = True
            host.take(self)
            host.closing = False
        new = MainWindow(self.export_state())
        if host is not None:
            host.add(new)
        else:
            new.restoreGeometry(self.saveGeometry())
            new.show()
        _WINDOWS.append(new)
        self.annotations = self.saved = []  # (nothing to ask about: the new window has it)
        self.path = None  # (nor a recovery copy to remove: it is the new window's)
        # hide() and deleteLater(), not close(): closeEvent would ask about unsaved changes and remove the
        # working copies.
        self.hide()
        self.deleteLater()
        if self in _WINDOWS:
            _WINDOWS.remove(self)

    # ----------------------------------------------------------------- documents

    def open_url_dialog(self):
        """File > Open online PDF: the address asked for (the clipboard's, if it holds one), then open_url."""
        from PySide6.QtWidgets import QApplication, QInputDialog

        from ..core.fetch import is_url

        clipboard = QApplication.clipboard()
        held = clipboard.text().strip() if clipboard is not None else ""
        url, ok = QInputDialog.getText(self, tr("Open online PDF"), tr("Web address of the PDF:"),
                                       text=held if is_url(held) else "")
        if ok and url.strip():
            self.open_url(url.strip())

    def open_url(self, url: str, pdf_only: bool = False) -> bool:
        """Download the PDF at URL (http or https) into the Downloads folder and open it here. Whether it opened.
        PDF_ONLY: nothing but a PDF (an address from the command line or from Firefox)."""
        from ..core import fetch
        from .redact import background

        if not fetch.is_url(url):
            QMessageBox.warning(self, tr("Open online PDF"), tr("That is not a web address: {url}", url=url))
            return False
        folder = downloads_folder()
        # Ya bajado antes: abrir esa copia, o bajarlo otra vez (en línea pudo cambiar)
        copy = fetch.already(url, str(folder))
        if pdf_only and copy is not None and copy.suffix.lower() != ".pdf":
            copy = None  # (a document downloaded before, from the menu: not from here)
        if copy is not None:
            choice = self._ask_downloaded(copy)
            if choice is None:
                return False
            if choice == "open":
                if config.get("scan_downloads") and not self._virus_checked(copy):
                    return False
                return self.open_path(copy)
        try:
            # (en un proceso aparte, con Cancelar: lo bajado a medias, un tmp….pdf, se quita)
            path = background.run(self, tr("Downloading the PDF…"), fetch.download, url, str(folder), pdf_only,
                                  cancel=True, made=str(folder / "download.pdf"))
        except background.Cancelled:
            return False
        except fetch.FetchError as e:
            QMessageBox.warning(self, tr("Open online PDF"), str(e))
            return False
        if config.get("scan_downloads") and not self._virus_checked(Path(path)):
            return False
        self.status(tr("Saved in {folder}", folder=str(folder)))
        return self.open_path(Path(path))

    def _ask_downloaded(self, copy: Path) -> str | None:
        """'open' (the copy downloaded before), 'again' (download it again), or None (cancelled)."""
        box = QMessageBox(QMessageBox.Icon.Question, tr("Open online PDF"),
                          tr("This PDF was downloaded before: {path}\n\nOpen that copy, or download it again "
                             "(the one online may have changed)?", path=str(copy)),
                          QMessageBox.StandardButton.Cancel, self)
        opened = box.addButton(tr("Open the copy"), QMessageBox.ButtonRole.AcceptRole)
        again = box.addButton(tr("Download again"), QMessageBox.ButtonRole.ActionRole)
        box.setDefaultButton(opened)
        box.exec()
        clicked = box.clickedButton()
        return "open" if clicked == opened else "again" if clicked == again else None

    def _virus_checked(self, path: Path) -> bool:
        """PATH scanned with ClamAV (Settings > Documents): whether it may be opened. Infected, it is deleted;
        not scanned (no ClamAV, or an error), it is kept but not opened."""
        from ..core import virus
        from .redact import background

        try:
            found = background.run(self, tr("Scanning with ClamAV…"), virus.scan, str(path), cancel=True)
        except background.Cancelled:
            QMessageBox.information(self, tr("Open online PDF"), tr("The scan was stopped: the file was not "
                                                                   "opened. It is in {path}", path=str(path)))
            return False
        except virus.ScanError as e:
            QMessageBox.warning(self, tr("Open online PDF"),
                                tr("The file could not be scanned, so it was not opened. It is in {path}\n\n{error}",
                                   path=str(path), error=e))
            return False
        if found is not None:
            path.unlink(missing_ok=True)
            QMessageBox.critical(self, tr("Open online PDF"),
                                 tr("ClamAV found {threat} in the file: it was deleted, not opened.",
                                    threat=found))
            return False
        return True

    def open_dialog(self):
        # (varios a la vez: el primero aquí, los demás en pestañas)
        names, _ = QFileDialog.getOpenFileNames(self, tr("Open PDF"), self.last_dir(), self._open_filters())
        if names:
            self.open_paths([Path(n) for n in names])

    def _open_filters(self) -> str:
        """The kinds of files the Open dialogs offer: everything it opens first."""
        from ..core import formats

        # (los PDF, y los libros y documentos que se abren hechos PDF: core/formats.py)
        everything = formats.patterns(formats.ASSOCIATED) + " *.txt"
        return ";;".join((tr("Everything it opens ({patterns})", patterns=everything),
                          tr("PDF files (*.pdf)"),
                          tr("E-books and other documents ({patterns})", patterns=formats.patterns(formats.EBOOKS)),
                          tr("Documents made a PDF by Pandoc ({patterns})",
                             patterns=formats.patterns(formats.DOCUMENTS) + " *.txt")))

    def ask_ebook_target(self, source: Path) -> Path | None:
        """Where to keep the PDF made of SOURCE (beside it, at first); None if cancelled."""
        name = source.with_suffix(".pdf")
        if name.exists():
            name = source.with_name(f"{source.stem} ({source.suffix.lstrip('.').upper()}).pdf")
        chosen, _ = QFileDialog.getSaveFileName(self, tr("The PDF made of {name}", name=source.name), str(name),
                                                tr("PDF files (*.pdf)"))
        if not chosen:
            return None
        target = Path(chosen)
        return target if target.suffix.lower() == ".pdf" else target.with_suffix(".pdf")

    def open_converted(self, source: Path, place: dict | None = None) -> bool:
        """An e-book (EPUB, MOBI, CBZ...) made a PDF, kept where the user says, and opened."""
        from ..core import ebooks
        from .redact import background

        target = self.ask_ebook_target(source)
        if target is None:
            return False
        try:
            count = background.run(self, tr("Making a PDF of {name}…", name=source.name), ebooks.to_pdf, source,
                                   target, cancel=True, made=target)
        except ebooks.EbookError as e:
            self.status(str(e), error=True)
            return False
        except background.Cancelled:  # (Cancelar: lo escrito a medias ya se quitó)
            self.status(tr("Stopped: nothing was saved"))
            return False
        # (en una pestaña nueva si aquí hay un documento: el abierto no se cierra)
        win = self.open_made(target, place)
        if win is None:
            return False
        win.status(tr("{name} made a PDF: {path}", name=source.name, path=target) + " ("
                   + ntr("{count} page", "{count} pages", count) + ")")
        return True

    def open_path(self, path: Path, place: dict | None = None, password: str = "") -> bool:
        """Open the document at PATH (shown at PLACE, if given: see navigation.open_at_start), with PASSWORD if
        it is protected (else it is asked for)."""
        self.canvas.commit_text()
        self.keep_comment()
        before = self.path  # (another document, or this one again: Revert, a change from outside, a new name)
        self.reset_history()  # (the places of another document)
        if not path.is_file():
            self.status(tr("{path} not found", path=path), error=True)
            return False
        from ..core import formats

        found = formats.kind(path)
        if found == "ebook":  # (un libro electrónico: primero se hace un PDF de él)
            return self.open_converted(path, place)
        if found == "document":  # (un documento de Word, Markdown...: Pandoc hace el PDF; files.py)
            return self.from_document_dialog(path) is not None
        if not self.maybe_discard():
            return False
        if self.twin_of is not None:  # (a second view becomes a document of its own)
            if self in self.twin_of.twins:
                self.twin_of.twins.remove(self)
            self.twin_of = None
            self.drop_work()
        elif self.twins and path != self.path:  # (another document here: its second views go)
            from .twins import close_twins

            close_twins(self)
        if self.path is not None:
            recovery.discard(self.path)
        # Se pide la contraseña hasta que el archivo abra o el usuario cancele; lo que abrió pasa a _load, que no
        # lo abre otra vez (abrirlo dos veces costaba unos 8 ms de cada apertura).
        from ..core import keyring_store

        tried = bool(password)
        looked = False  # (whether the keyring was asked: once, and only for a protected file)
        remembered = False  # (whether the password being tried came from the keyring)
        self._keep_password = False
        while True:
            try:
                probe = annots.open_pdf(path, password)
                # (MuPDF repara al abrir, sin decirlo, un archivo dañado: se avisa abajo)
                self._damaged = bool(probe.is_repaired)
                break
            except PasswordError:
                if remembered:  # (la guardada ya no lo abre: se olvida, y se pregunta)
                    keyring_store.forget(path)
                    remembered = False
                elif not looked and not tried:
                    looked = True
                    kept = keyring_store.recall(path)
                    if kept:
                        password, remembered = kept, True
                        continue
                password = self.ask_password(path, again=tried)
                tried = True
                if password is None:
                    self.status(tr("{path} is protected by a password", path=path), error=True)
                    return False
            except AnnotateError as e:
                self.status(str(e), error=True)
                return False
        # Un PDF que otro programa aún escribe (LaTeX, una descarga) se abre reparado y sin páginas: se deja el
        # documento de antes; cuando el archivo esté entero cambiará otra vez, y se volverá a abrir.
        if probe.page_count == 0:
            probe.close()
            self.status(tr("{path} has no pages: perhaps it is still being written", path=path), error=True)
            return False
        # (la contraseña que abrió, guardada en el depósito de claves si se pidió en la página)
        if self._keep_password and password and not remembered:
            if keyring_store.keep(path, password):
                self.status(tr("The password of {name} is kept in the system's keyring", name=path.name))
        # El motor que dibuja las páginas (Configuración > Rendimiento), o el que se elija ahora: cancelar la
        # pregunta deja el documento de antes como estaba.
        backend = self.ask_backend(path)
        if backend is None:
            probe.close()
            return False
        # From here on the old document is gone: its working copies are removed (the history is cleared below).
        self.canvas.backend = backend
        self.remember_file_place()  # (where it was left, to open it there again)
        self.canvas.turn = 0  # (a view turned is of the document left)
        self.canvas.place_mark = None  # (its mark too)
        self._show_turn()
        self.drop_work()
        # Con miles de anotaciones, las de las páginas lejanas se leen después (véase lateread.py); no si las
        # anotaciones vienen de un archivo aparte, o si hay una copia de recuperación que comparar con ellas
        from ..annotate import sidecar

        late = sidecar.find(path) is None and recovery.find(path) is None
        found = self._load(path, password, late=late, start=self._start_page(path, place) if late else 0,
                           opened=probe)
        if found is None:
            return False
        # Las del archivo aparte, si el documento lo tiene, en lugar de las del PDF (véase storing.py).
        found = self._read_apart(path, found)
        # (un archivo para imprenta: sus anotaciones aparte, y preguntas antes de cambiar sus páginas: pressing.py)
        self.check_press(path)
        self.settings.setValue("last_dir", str(path.parent))
        self.add_recent(path)
        self.annotations, self.saved = list(found), list(found)
        used = {a.layer for a in found}  # (the layers of the annotations; not those of the pages' contents)
        self.layers = self.apart_layers({name: on for name, on in annots.layers(self.doc).items() if name in used})
        self.saved_layers = dict(self.layers)
        self.layer = ""
        self.undo_stack, self.redo_stack, self.selected = [], [], []
        self.search.clear()
        self.refresh()
        self.open_at_start(place)
        self.restore_snapshots()  # (the snapshots this document had: snapshots.py)
        self._signed = self.signature_count()
        self.say_opened()
        self.document_notice(path, self._signed)
        # Un documento abierto empieza en el modo Leer (salvo que Configuración diga “el modo en uso”); el mismo,
        # abierto de nuevo, se queda en el modo en que estaba
        from ..core import config

        again = before is not None and Path(before).resolve() == Path(path).resolve()
        if READ_ON_OPEN and not again and config.get("open_mode") != "last" and self.mode != "read":
            self.set_mode("read")
        # Una copia de recuperación igual a lo que tiene el archivo no se ofrece: se guardó después.
        kept = recovery.find(path)
        if kept is not None and kept[1] != found:
            when, annotations = kept
            if self.ask_recover(when.replace("T", " ")[:16]):
                # The recovered annotations come in as one change, so Undo goes back to those of the file; those on
                # pages the document no longer has are dropped.
                self.change([a for a in annotations if 0 <= a.page < self.count], [])
                self.status(tr("The annotations not saved before were brought back"))
            else:
                recovery.discard(path)
        self.read_later()  # (las anotaciones que falten, a ratos desde ahora: lateread.py)
        return True

    def say_opened(self):
        """Say in the status bar what was opened: its pages, its annotations (once they are all read), whether it
        is signed, damaged, or has its annotations in a file apart."""
        signed, damaged = self.__dict__.get("_signed", 0), bool(self.__dict__.get("_damaged"))
        # (mientras se leen las de las páginas lejanas, sin contarlas: el mensaje se repite al acabar)
        count = "" if self.annotations_pending() else \
            ", " + ntr("{count} annotation", "{count} annotations", len(self.annotations))
        self.status(tr("Opened {path}", path=self.path) + " (" + ntr("{count} page", "{count} pages", self.count)
                    + count + ")"
                    + (" — " + ntr("signed once: File > Digital signatures > Validate signatures",
                                   "signed {count} times: File > Digital signatures > Validate signatures", signed)
                       if signed else "")
                    + (" — " + self._kept_note if self._kept_note else "")
                    + (" — " + tr("the file is damaged (MuPDF repaired it to open it): Tools > Check the file")
                       if damaged else ""), error=damaged)

    def _start_page(self, path: Path, place: dict | None) -> int:
        """The page the document at PATH will likely open at (see open_at_start): that of PLACE, or where it was
        left; 0 if unknown. Its annotations are read first (see lateread.py)."""
        from .appearance import value

        if place:
            return max(0, int(place["page"]) - 1) if isinstance(place.get("page"), int) else 0
        last = self._places().get(self._file_key(path)) if value("places") else None
        try:
            return max(0, int(last[0])) if isinstance(last, list) and len(last) in (4, 5) else 0
        except (TypeError, ValueError):
            return 0

    def ask_recover(self, when: str) -> bool:
        return QMessageBox.question(
            self, tr("Annotations not saved"),
            tr("This document has annotations that were not saved, kept at {when} (the program stopped before they "
               "were saved). Bring them back?", when=when)) == QMessageBox.StandardButton.Yes

    def ask_password(self, path: Path, again: bool = False) -> str | None:
        """The password of PATH, asked in a page over the document area (AGAIN: the one tried was wrong); None if
        cancelled. Whether to keep it in the system's keyring goes in self._keep_password."""
        from ..core import keyring_store
        from .passwordpage import PasswordPage

        page = PasswordPage(self, path, again, keyring_store.available())
        answer = page.ask()
        if answer is None:
            return None
        password, self._keep_password = answer
        return password

    def _load(self, path: Path, password: str, page: int = 0,
              known: list[Annotation] | None = None, carry: bool = False,
              late: bool = False, start: int = 0, opened=None) -> list[Annotation] | None:
        """Open PATH: its pages are shown without the annotations that can be
        edited, which are returned (None if it can't be opened). KNOWN: those annotations, if
        they are known already (just written): they are not read again. CARRY: PATH is another state of the
        document shown (a change, undo, saving): the pictures of the pages it didn't change are kept. LATE: the
        annotations far from page START may be read later (see lateread.py; open_path then calls read_later).
        OPENED: PATH already opened (by open_path, to try the password), taken over and closed if it fails."""
        doc = opened
        try:
            if doc is None:
                doc = annots.open_pdf(path, password)
            # Las anotaciones editables se quitan del documento en memoria: la ventana las dibuja por su cuenta, encima.
            found = self.read_first(doc, path, password, start, late) if known is None else list(known)
            annots.remove_editable(doc)
        except (AnnotateError, RuntimeError, ValueError) as e:
            self.drop_late_read(pending=True)
            if doc is not None:  # (abierto, pero no se pudo leer: no se queda abierto)
                doc.close()
            self.status(str(e), error=True)
            return None
        # The old document is closed only once the new one has opened: on an error, the window keeps showing it.
        self._close_doc(carry=carry)
        self.doc, self.path, self.password, self.count = doc, path, password, doc.page_count
        self.file_annotations = list(found)  # (as the file has them: see working.py)
        self.page = min(page, self.count - 1)
        # Las cachés (miniaturas, texto marcado, palabras) eran de las páginas del archivo anterior.
        self._thumbs, self._thumb_shown, self._marked, self._words = {}, {}, {}, {}
        self._page_letters = {}
        self._thumb_asked = set()
        self._disk_tried: set[int] = set()  # (pages whose thumbnail was looked for on disk: see _draw_thumbnails)
        self.redact_texts = {}
        self._by_page = [[] for _ in range(self.count)]
        # Bare only if there are annotations to take out: else the renderers can use the file as it is. (Links and
        # the other kinds only listed stay in the file: a book with links only needs no bare copy.)
        self.canvas.source = self._source(path, password, any(a.kind != annots.OTHER for a in found))
        # (las capas cambiadas en el panel Capas, si el documento sigue teniendo las mismas)
        self.layers_on_load(carry)
        if self.layer_overrides and self.canvas.source is not None:
            self.canvas.source = (*self.canvas.source, self.layer_overrides)
        # Los procesos que dibujan abren ya el documento, mientras aquí se termina de abrir: la primera página
        # no espera a que lo abran ellos (unos 15 ms, más con un documento grande)
        if self.canvas.source is not None:
            from .renderer import renderer

            renderer().prepare("view", self.canvas.source, self.page, not self.canvas.no_pictures)
        # (the pages, not the start screen, before they are laid out: a fitted zoom needs the size of the view)
        self.show_start()
        self.canvas.set_document(doc, self.page)
        if carry:
            self._keep_view()
        self._fill_pages()
        # El índice espera a que se pidan las páginas a la vista: llenarlo tarda (unos 20 ms con 300 marcadores)
        self.outline_later()
        self.results_clear()
        self.find_bar.document_changed()
        self.attachments_refresh()
        self.form_refresh()
        self.watch_file()
        return found

    def _keep_view(self):
        """(Another state of the document shown, just loaded: see _load.) The view goes back exactly where it was,
        if the pages are laid out as before (same number, same zoom, same extent); then the show_page that the
        caller does next, to the same page, leaves it there (it went to the top of the page at every save)."""
        before, self._view_before = getattr(self, "_view_before", None), None
        if before is None:
            return
        h, v, h_max, v_max, zoom, page, count = before
        c = self.canvas
        if (count, page) != (self.count, self.page) or abs(c.zoom() - zoom) > 1e-6 \
                or (c.horizontalScrollBar().maximum(), c.verticalScrollBar().maximum()) != (h_max, v_max):
            return
        c.horizontalScrollBar().setValue(h)
        c.verticalScrollBar().setValue(v)
        self._view_kept = True
        # (only for the show_page of this same change: cleared once it is done, if nobody called it)
        QTimer.singleShot(0, self, lambda: setattr(self, "_view_kept", False))

    def ask_backend(self, path: Path) -> str | None:
        """The engine that draws the pages of the document at PATH (see core/backends.py): that of the settings, or,
        if they say so and there is more than one here, the one chosen in a question (None: cancelled)."""
        from ..core import backends

        try:
            wanted, ask = config.get("backend"), bool(config.get("ask_backend"))
        except config.ConfigError:
            wanted, ask = backends.MUPDF, False
        if wanted == backends.MUPDF and not ask:
            return wanted  # (the usual: no need to look for the other engines, which cost 16 ms of each opening)
        here = backends.available()
        wanted = wanted if wanted in here else backends.MUPDF
        if not ask or len(here) < 2:
            return wanted
        from .backend_dialog import BackendDialog

        dialog = BackendDialog(path.name, here, wanted, self)
        return dialog.choice() if dialog.exec() == QDialog.DialogCode.Accepted else None

    def _engine_menu(self):
        """View > Drawing engine: the engines, that of this document ticked; those missing here greyed, with
        why."""
        from ..core import backends

        m = self.m_engine
        m.clear()
        group = QActionGroup(m)
        here = backends.available()
        for key in backends.BACKENDS:
            act = m.addAction(tr(backends.NAMES[key]))
            act.setCheckable(True)
            act.setChecked(key == self.canvas.backend)
            act.setEnabled(key in here and self.doc is not None)
            act.setToolTip(tr(backends.DESCRIPTIONS[key]) if key in here else backends.why_not(key))
            act.setData(key)
            group.addAction(act)
            act.triggered.connect(lambda _=False, k=key: self.engine_for_document(k))

    def engine_for_document(self, backend: str):
        """This document drawn with BACKEND, until it is closed (Settings keep the engine of the others)."""
        from ..core import backends

        self.set_backend(backend)
        self.status(tr("This document drawn with {engine} (the others, as in Settings)",
                       engine=tr(backends.NAMES[backend])))

    def set_backend(self, backend: str):
        """Draw the pages with the engine BACKEND from now on (the settings changed): drawn anew, thumbnails too."""
        if backend == self.canvas.backend:
            return
        self.canvas.backend = backend
        self.canvas.clear_cache()
        self._thumbs, self._thumb_shown, self._thumb_asked, self._carried_thumbs = {}, {}, set(), {}
        self._disk_tried = set()
        self.canvas.render_timer.start()
        self.thumb_timer.start()

    @staticmethod
    def _source(path: Path, password: str, bare: bool):
        """What the other processes render the pages from (see renderer.py): the file itself
        (BARE: they take out the annotations the window draws, in their own copy)."""
        try:
            st = path.stat()
        except OSError:
            return None
        # El tercer elemento (fecha y tamaño) es la marca con que working.py sabe si otro programa cambió el archivo.
        return str(path.resolve()), password, (st.st_mtime_ns, st.st_size), bare

    def _close_doc(self, carry: bool = False):
        """Close the document shown (its pages are no longer shown). CARRY: another state of it comes next,
        which may show again the pictures of the pages that stay as they are (see PageCanvas.carry_over)."""
        if carry and self.doc is not None:
            # Dónde está la vista, exactamente (no solo la página): el estado siguiente vuelve a ella si sus páginas
            # quedan como estaban (guardar, un cambio de etiquetas, deshacer: véase _keep_view)
            c = self.canvas
            self._view_before = (c.horizontalScrollBar().value(), c.verticalScrollBar().value(),
                                 c.horizontalScrollBar().maximum(), c.verticalScrollBar().maximum(),
                                 c.zoom(), self.page, self.count)
            # (only the thumbnails near those in view: fingerprinting hundreds of pages would slow every change)
            near = set(self._thumb_rows())
            carried = self.canvas.carry_over({n: image for n, image in self._thumbs.items() if n in near})
            # Los de antes se quedan también (dos cambios seguidos, antes de que lleguen las miniaturas), hasta
            # MAX_THUMBS, los más viejos fuera primero.
            merged = {**{k: v for k, v in self._carried_thumbs.items() if k not in carried}, **carried}
            self._carried_thumbs = dict(list(merged.items())[-MAX_THUMBS:])
        elif not carry:
            self.canvas.forget_carried()
            self._carried_thumbs = {}
            # (otro documento: las instantáneas de este se guardan y se cierran)
            if self.__dict__.get("snapshots"):
                self.close_snapshots()
        self.thumb_timer.stop()
        self.drop_late_read()  # (what was left to read of it; not what _load has just read of the next one)
        self.canvas.set_document(None)
        if self.doc is not None:
            self.doc.close()
            self.doc = None
        if not carry:
            self.show_start()  # (no document now: the recent ones)

    def _ask_target(self, title: str, suffix: str, ext: str = "pdf") -> Path | None:
        from ..core.filename import suggested

        # Un nombre que no dice nada (download (3)): el título del documento; ese ya no choca con el original, y no
        # necesita el sufijo
        stem = suggested(self.doc, self.path.stem) if self.doc is not None else self.path.stem
        default = Path(self.last_dir()) / (f"{stem}.{ext}" if stem != self.path.stem else f"{stem}{suffix}.{ext}")
        filters = {"pdf": tr("PDF files (*.pdf)"), "json": tr("Annotations (*.json)"),
                   "md": tr("Markdown (*.md)"), "txt": tr("Plain text (*.txt)"), "csv": tr("Tables (*.csv)"), "xfdf": tr("XFDF files (*.xfdf)"),
                   "skim": tr("Notes of Skim (*.skim)")}
        name, _ = QFileDialog.getSaveFileName(self, title, str(default), filters[ext])
        if not name:
            return None
        target = Path(name)
        # El diálogo puede devolver un nombre sin extensión: se le añade, sin duplicarla.
        return target if target.suffix.lower() == f".{ext}" else target.with_suffix(f".{ext}")

    def save(self) -> bool:
        if self.twin_of is not None:  # (a second view saves the first)
            return self.twin_of.save()
        if self.path is None:
            return False
        return self.save_to(self.path)

    def save_as_dialog(self) -> bool:
        if self.path is None:
            return False
        target = self._ask_target(tr("Save as"), "-annotated")
        return self.save_to(target) if target is not None else False

    def save_to(self, target: Path) -> bool:
        """Write the document with the annotations as TARGET (which may be the
        document itself), and go on with TARGET. What was done can still be undone."""
        if self.apart():  # (beside TARGET, in a file of their own: see storing.py)
            return self.save_apart(target)
        self.canvas.commit_text()
        self.keep_comment()
        # source es la copia de trabajo, si la hay: lo guardado incluye los cambios del documento mismo.
        source, page = self.file, self.page
        replacing = target.resolve() == self.path.resolve()
        # (what the file has is what was read when it was shown, unless it changed since: then it is read again)
        known = self.known_in_file()
        if replacing:  # (the file is about to change under the open document)
            self._close_doc(carry=True)
        kept: set[int] = set()
        try:
            result: list[Annotation] = []
            # (those taken out of the PDF before, kept apart, go back exactly as they were: see storing.py)
            written = annots.write(source, self.annotations, target, self.password, kept=kept, result=result,
                                   original=known, shown=self.layers, prepare=self.restorer())
        except AnnotateError as e:
            # The document was closed above: show it again from SOURCE before reporting the error.
            if replacing:
                self._load_work(source, page)
                self.refresh()
            self.status(str(e), error=True)
            return False
        recovery.discard(self.path)
        # (with a working copy, or with a change of the document itself still to redo after undoing back to
        # the file: those steps are of other files, and are dropped, as drop_work does)
        working = self.work is not None or any(isinstance(s, DocState) for s in self.undo_stack + self.redo_stack)
        # Las anotaciones escritas vienen en result: el archivo recién guardado no se vuelve a leer.
        found = self._load(target, self.password, page, known=result, carry=True)
        if found is None:
            return False
        if working:  # (it is in the file now; and the history's steps are of files that are gone)
            self.drop_work()
            kept = set()
        if not replacing:
            kept = set()  # (another file: its xrefs are its own)
        # (the history keeps the xrefs of the annotations still there; the others are new to it)
        replies = {r.xref for a in found if a.xref in kept for r in a.replies}
        self.undo_stack = [self._remapped(s, kept, replies) for s in self.undo_stack]
        self.redo_stack = [self._remapped(s, kept, replies) for s in self.redo_stack]
        self.annotations, self.saved = list(found), list(found)
        self.saved_layers = dict(self.layers)
        self.selected = []
        self.settings.setValue("last_dir", str(target.parent))
        self.add_recent(target)
        self.refresh()
        self.show_page(page)
        self.status(tr("Saved {path}", path=target) + " — "
                    + ntr("{count} annotation written", "{count} annotations written", written))
        return True

    @staticmethod
    def _remapped(snapshot: list[Annotation], kept: set[int], replies: set[int]) -> list[Annotation]:
        """SNAPSHOT (of the history) with the xrefs no longer in the file taken out (those annotations are new)."""
        # xref 0 marca una anotación nueva: el próximo guardado la escribe como objeto nuevo en lugar de actualizar
        # uno que ya no está.
        out = []
        for a in snapshot:
            if a.xref in kept:
                thread = tuple(r if r.xref in replies else dataclasses.replace(r, xref=0) for r in a.replies)
                out.append(dataclasses.replace(a, replies=thread))
            else:
                out.append(dataclasses.replace(a, xref=0, replies=tuple(dataclasses.replace(r, xref=0)
                                                                        for r in a.replies)))
        return out

    # ----------------------------------------------------------------- recovery copies

    def _start_autosave(self):
        minutes = self.prefs.autosave
        # 0 minutos en los ajustes desactiva las copias de recuperación.
        if minutes:
            self.autosave_timer.start(minutes * 60_000)
        else:
            self.autosave_timer.stop()

    def keep_recovery(self):
        """Keep a recovery copy of the annotations, if they have changed since the document was saved."""
        if self.path is None or not self.is_modified() or self.work is not None:
            return  # (with changes of the document itself, the annotations are those of its working copy)
        try:
            recovery.keep(self.path, self.annotations)
        except OSError as e:
            self.status(tr("The recovery copy could not be kept: {error}", error=e), error=True)

    # ----------------------------------------------------------------- the toolbar

    def _toolbar_tips(self):
        """The tooltip of each button of the toolbars: its name, its shortcut and what it does (see
        button_tip)."""
        if not hasattr(self, "_button_tips"):
            from .toolbars import ButtonTips

            self._button_tips = ButtonTips(self)
        if not hasattr(self, "_button_drag"):
            from .toolbars import ButtonDrag

            self._button_drag = ButtonDrag(self)  # (Mayús y arrastrar: los botones se mueven entre barras)
        for bar in self.editable_bars():
            bar.setAcceptDrops(True)
            bar.removeEventFilter(self._button_drag)
            bar.installEventFilter(self._button_drag)
            for button in bar.findChildren(QToolButton):
                if button.defaultAction() is not None:
                    button.removeEventFilter(self._button_drag)
                    button.installEventFilter(self._button_drag)
        for bar in self.toolbars():
            for button in bar.findChildren(QToolButton):
                if button.defaultAction() is not None:
                    # (made when it is shown: Qt gives the button the action's tooltip again each time the
                    # action changes, as when its tool is chosen, and the name and the key were lost)
                    button.removeEventFilter(self._button_tips)
                    button.installEventFilter(self._button_tips)


    def tool_menu(self, tool: str, where):
        """The menu of a tool (right-click on its button): its colour, its stamp, its properties."""
        menu = QMenu(self)
        menu.addSection(tool_name(tool))
        if tool in ANNOTATING:
            style = self.prefs.style(tool)
            for value, name in swatches():
                act = menu.addAction(swatch(value), name, lambda v=value: self.set_tool_color(tool, v))
                act.setCheckable(True)
                act.setChecked(value == style.color)
            menu.addAction(tr("Other colour…"), lambda: self.choose_tool_color(tool))
            if tool == "stamp":
                menu.addSeparator()
                stamps = menu.addMenu(tr("Stamp"))
                for key, name in STAMPS.items():
                    act = stamps.addAction(tr(name), lambda k=key: self.set_stamp(k))
                    act.setCheckable(True)
                    act.setChecked(style.stamp == key)
                # Un sello propio se guarda como 'text:' seguido de su texto; los estándar, por su clave en STAMPS.
                custom = style.stamp[5:] if style.stamp.startswith("text:") else ""
                act = menu.addAction(tr("A stamp of my own ({text})…", text=custom) if custom
                                     else tr("A stamp of my own…"), self.ask_stamp)
                act.setCheckable(True)
                act.setChecked(bool(custom))
                # (una fórmula de LaTeX como sello: annotate/formula.py)
                act = menu.addAction(tr("A formula (LaTeX)…"), self.ask_formula)
                act.setCheckable(True)
                act.setChecked(style.stamp.startswith("formula:"))
                self._my_stamps_menu(menu, style.stamp)
            menu.addSeparator()
            # (la misma casilla que en Propiedades de la herramienta, aquí a mano; un alfiler en el botón)
            keep = menu.addAction(tr("Keep it chosen"))
            keep.setCheckable(True)
            keep.setChecked(style.sticky)
            keep.toggled.connect(lambda on: self.set_tool_sticky(tool, on))
            keep.setToolTip(tr("After an annotation, this tool stays chosen (otherwise, Select comes back)"))
            menu.setToolTipsVisible(True)
            menu.addAction(tr("Tool properties…"), lambda: self.tool_dialog(tool))
        if tool == "signature":
            menu.addAction(tr("My signatures (draw them, or use pictures)…"), self.draw_signature)
            self._signatures_menu(menu)
        if tool == "mark":
            for key, (name, _) in MARKS.items():
                act = menu.addAction(tr(name), lambda k=key: self.set_mark(k))
                act.setCheckable(True)
                act.setChecked(self.mark == key)
        # Opening the menu of a tool also chooses it, so that what is picked there applies at once.
        self.set_tool(tool)
        self.show_menu(menu, where)

    def set_tool_sticky(self, tool: str, on: bool):
        """Keep TOOL chosen after an annotation (ON), or go back to Select: the menu of its button."""
        self.set_prefs(self.prefs.with_style(tool, dataclasses.replace(self.prefs.style(tool), sticky=on)))
        self.status(tr("{tool} stays chosen after an annotation", tool=tool_name(tool)) if on
                    else tr("{tool} gives way to Select after an annotation", tool=tool_name(tool)))

    def set_tool_color(self, tool: str, color: str):
        self.set_prefs(self.prefs.with_style(tool, dataclasses.replace(self.prefs.style(tool), color=color)))
        self.status(tr("New annotations ({kind}) will be {color}", kind=tool_name(tool).lower(),
                       color=color_name(color)))

    def choose_tool_color(self, tool: str):
        chosen = colors.pick(QColor(self.prefs.style(tool).color), self, tr("Colour"))
        if chosen.isValid():
            self.set_tool_color(tool, chosen.name())

    def set_stamp(self, stamp: str):
        self.set_prefs(self.prefs.with_style("stamp", dataclasses.replace(self.prefs.style("stamp"), stamp=stamp)))
        self.set_tool("stamp")

    def _my_stamps_menu(self, menu, current: str):
        """In MENU (the Stamp tool's): the stamps of one's own, made of pictures or PDFs, to choose, add or remove
        (see annotate/mystamps.py); the one chosen is kept as 'image:' and its name."""
        from ..annotate import mystamps

        mine = mystamps.names()
        sub = menu.addMenu(tr("My stamps"))
        for name in mine:
            act = sub.addAction(name, lambda n=name: self.set_stamp("image:" + n))
            act.setCheckable(True)
            act.setChecked(current == "image:" + name)
        if mine:
            sub.addSeparator()
        sub.addAction(tr("Add a stamp from a picture or a PDF…"), self.add_my_stamp)
        if mine:
            remove = sub.addMenu(tr("Remove"))
            for name in mine:
                remove.addAction(name, lambda n=name: self.remove_my_stamp(n))

    def add_my_stamp(self) -> bool:
        """A stamp of one's own, made of a picture or of a page of a PDF chosen; then the tool puts it."""
        from ..annotate import mystamps

        name, _ = QFileDialog.getOpenFileName(self, tr("A picture or a PDF for the stamp"), self.last_dir(),
                                              tr("Pictures and PDFs (*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.pdf)"))
        if not name:
            return False
        page = 1
        if name.lower().endswith(".pdf"):
            try:
                count = pymupdf.open(name).page_count
            except (RuntimeError, ValueError):
                count = 1
            if count > 1:
                page, ok = QInputDialog.getInt(self, tr("A stamp of a PDF"), tr("Which page is the stamp:"), 1, 1,
                                               count)
                if not ok:
                    return False
        title, ok = QInputDialog.getText(self, tr("A stamp of my own"), tr("Its name:"), QLineEdit.EchoMode.Normal,
                                         Path(name).stem)
        if not ok or not title.strip():
            return False
        try:
            made = mystamps.add(Path(name), title, page)
        except mystamps.StampError as e:
            self.status(str(e), error=True)
            return False
        self.set_stamp("image:" + made)
        self.status(tr("The stamp {name} is ready: click on a page to put it", name=made))
        return True

    def remove_my_stamp(self, name: str):
        from ..annotate import mystamps

        mystamps.remove(name)
        if self.prefs.style("stamp").stamp == "image:" + name:
            self.set_stamp("Approved")  # (el que estaba elegido ya no existe)
        self.status(tr("The stamp {name} was removed", name=name))

    def ask_formula(self, dialog=None) -> bool:
        """The Stamp tool with a formula of LaTeX, written in a dialog (formula_dialog.py): then a click puts it."""
        from ..annotate import formula
        from .formula_dialog import FormulaDialog

        if not formula.available() and dialog is None:
            self.warn(tr("A formula (LaTeX)"), tr("A formula needs LaTeX (lualatex or pdflatex): TeX Live is not "
                                                 "installed"))
            return False
        style = self.prefs.style("stamp")
        current = style.stamp[8:] if style.stamp.startswith("formula:") else ""
        dialog = dialog or FormulaDialog(current, style.color, self)
        while True:
            if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.source():
                return False
            # (compuesta ya, para que el clic la ponga sin esperar; con un error, el diálogo vuelve con él)
            try:
                self.__dict__.setdefault("_formulas", {})[(dialog.source(), style.color)] = formula.render(
                    dialog.source(), style.color)
                break
            except formula.FormulaError:
                dialog.show_preview()
        self.set_stamp("formula:" + dialog.source())
        self.status(tr("Click on a page to put the formula; drag to give it a width"))
        return True

    def ask_stamp(self):
        current = self.prefs.style("stamp").stamp
        text, ok = QInputDialog.getText(self, tr("A stamp of my own"), tr("What the stamp says:"),
                                        QLineEdit.EchoMode.Normal, current[5:] if current.startswith("text:") else "")
        # Espacios normalizados y a lo sumo 60 caracteres: un texto largo no cabría en el sello.
        text = " ".join(text.split())[:60]
        if ok and text:
            self.set_stamp("text:" + text)

    def tool_dialog(self, tool: str):
        """The properties of TOOL: how the annotations it makes look, and how it behaves."""
        if tool not in ANNOTATING:
            return
        style = self.prefs.style(tool)
        # The dialog needs an annotation to show: a sample one, new, on the first page.
        dialog = PropertiesDialog([self.new_annotation(tool, 0, (0, 0, 10, 10))], self, tool=style)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.set_prefs(self.prefs.with_style(tool, dialog.style()))

    # ----------------------------------------------------------------- recent files

    def recent_files(self) -> list[Path]:
        try:
            # La lista se guarda como JSON (ver state.py); si está dañada, se empieza de cero.
            names = json.loads(self.settings.value("recent", "[]"))
        except (TypeError, ValueError):
            names = []
        return [Path(n) for n in names if isinstance(n, str)][:recent_count()]

    def _set_recent(self, paths: list[Path]):
        self.settings.setValue("recent", json.dumps([str(p) for p in paths[:max(recent_count(), RECENT_KEPT)]]))
        self._recent_menu()

    def add_recent(self, path: Path):
        path = path.resolve()
        self._set_recent([path] + [p for p in self.recent_files() if p != path])

    def open_recent(self, path: Path) -> bool:
        """File > Open recent: PATH in this window if it has no document, else in a new tab beside it; a
        document already open is only brought to the front, in its tab or its window."""
        for w in _WINDOWS:
            if w.is_open() and w.path is not None and w.path.resolve() == path.resolve():
                if w.host is not None:
                    w.host.show_window(w)
                    w.host.activateWindow()
                else:
                    w.raise_()
                    w.activateWindow()
                return True
        if self.path is None:
            return self.open_path(path)
        from .tabs import open_in_tab

        # (antes reemplazaba el documento de esta ventana)
        win = open_in_tab(path, near=self)
        if win.path is None:  # (it couldn't be opened: the empty tab goes, and this one comes back)
            win.close()
            return False
        return True

    def show_start(self):
        """The start screen in place of the pages when there is no document: with the recent documents, if the
        settings want them (start_screen), else only the tasks and how to open one."""
        wanted = self.doc is None
        if wanted:
            self.start.refresh()
        self.start.setVisible(wanted)
        self.canvas.setVisible(not wanted)
        # Sin documento no hay páginas que mostrar: las miniaturas se ocultan (el ajuste de F7 no cambia). Se
        # ocultan después, si sigue sin haberlo: un documento que reemplaza a otro deja la ventana un instante
        # sin ninguno, y ocultarlas y mostrarlas de nuevo cambiaba dos veces el ancho de la vista (un ajuste
        # rehecho a destiempo, en Windows)
        if wanted:
            QTimer.singleShot(0, self, self._thumbs_for_start)
        elif "a_thumbs" in self.__dict__:
            self.thumbs_box.setVisible(self.a_thumbs.isChecked())
        # (sin la pantalla de inicio, la ventana nueva llega aquí antes de tener sus menús, y con ellos a_thumbs:
        # el panel se queda como está, y show_thumbnails lo pone luego como diga F7)
        # En una pestaña, el foco se queda dentro de ella (no en la ventana de pestañas, adonde no llegan sus teclas)
        if self.host is not None:
            side = self.host.side_of(self)
            if side is not None and side.currentWidget() is self:
                from .tabs import focus_inside

                focus_inside(self)

    def clear_recent(self):
        self._set_recent([])

    def _recent_menu(self):
        """The list changed: the start screen, if shown, at once; File > Open recent when it opens."""
        if self.__dict__.get("start") is not None and self.start.isVisible():
            self.start.refresh()  # (the list changed: the start screen too)

    def _fill_recent_menu(self):
        """File > Open recent: the pinned first, a repeated name with its folder, a missing file greyed."""
        from collections import Counter

        from .startscreen import pinned_paths

        m = self.m_recent
        m.clear()
        paths = self.recent_files()
        # Los fijados arriba, como en la pantalla de inicio
        pinned = pinned_paths(self.settings)
        paths = [p for p in paths if str(p) in pinned] + [p for p in paths if str(p) not in pinned]
        names = Counter(p.name for p in paths)
        missing = []
        for i, path in enumerate(paths, 1):
            # Teclas de acceso &1 a &9, y 1&0 para la décima.
            key = f"&{i}" if i < 10 else "1&0"
            name = path.name
            # (un nombre repetido, con su carpeta: dos notes.pdf se distinguen)
            if names[name] > 1:
                name += f" [{_short_folder(path.parent)}]"
            pin = "📌 " if str(path) in pinned else ""
            act = m.addAction(f"{key} {pin}" + name.replace("&", "&&"), lambda p=path: self.open_recent(p))
            act.setToolTip(str(path))
            act.setStatusTip(str(path))
            if not path.exists():  # (gone or moved: greyed, and said)
                act.setEnabled(False)
                act.setToolTip(tr("Not found: {path}", path=path))
                missing.append(path)
        if paths:
            m.addSeparator()
        m.addAction(tr("Remove the missing ones"),
                    lambda: self._set_recent([p for p in self.recent_files() if p.exists()])).setEnabled(bool(missing))
        m.addAction(tr("Clear the list"), self.clear_recent).setEnabled(bool(paths))
        m.setToolTipsVisible(True)

    # ----------------------------------------------------------------- changing the annotations

    def change(self, annotations: list[Annotation], selected: list[int] | None = None):
        """Make ANNOTATIONS the annotations (so that it can be undone), selecting SELECTED."""
        if self.twin_of is not None:  # (a second view: the change is the first's, which shows it back here)
            self.twin_of.change(annotations, selected)
            self.selected = [i for i in (selected or []) if i < len(self.annotations)]
            self.refresh(pages=False)
            return
        if annotations == self.annotations:
            return
        # (those of other kinds, a link, an attached file..., are shown as they are in the document: whatever
        # was done to them is undone, and copies of them are left out)
        others = {a.xref: a for a in self.annotations if a.kind == annots.OTHER}
        if others or any(a.kind == annots.OTHER for a in annotations):
            annotations = [others.get(a.xref, a) if a.kind == annots.OTHER else a for a in annotations
                           if a.kind != annots.OTHER or a.xref in others]
            if annotations == self.annotations:
                return
        # El historial guarda la lista anterior tal cual: las listas se reemplazan, nunca se modifican, así que
        # cada instantánea sigue valiendo.
        self.undo_stack.append(self.annotations)
        self.redo_stack.clear()
        self.annotations = annotations
        # Indices past the end may come from callers that counted on the list before the filter above.
        self.selected = [i for i in (selected or []) if i < len(annotations)]
        self.refresh()

    def new_annotation(self, kind: str, page: int, rect: Rect, paths: tuple = (), quads: tuple = ()) -> Annotation:
        """An annotation with the style of new ones of its KIND (Settings, or Properties); a
        stamp, of its usual size where RECT has none."""
        # Las cajas de censura las hace el modo Censurar (ver redacting.py).
        if kind == "redact":
            return self.new_box(page, rect)
        if kind == "typewriter":  # (a text box with no border nor fill, written at once)
            a = self.new_annotation("freetext", page, rect)
            return dataclasses.replace(a, width=0, fill="", intent=annots.TYPEWRITER)
        if kind == "mark":
            return self._mark(page, rect)
        if kind == "signature":
            return self._signature(page, rect)
        style = self.prefs.style(kind)
        # En una página mucho mayor que el papel (un escaneo a 72 puntos por píxel), el texto y los trazos crecen
        # en proporción: 12 puntos ahí no se leerían (véase annots.page_scale)
        f = self.canvas.page_scale(page)
        a = Annotation(kind, page, rect, style.color, fill=style.fill if kind in FILLED else "",
                       opacity=style.opacity, width=round(style.width * f, 2), author=self.prefs.author_name(),
                       font_size=round(style.font_size * f, 1), font=style.font, align=style.align, icon=style.icon,
                       ends=(style.start, style.end), dashed=style.dashed, quads=quads, paths=paths,
                       layer=self.layer)
        if kind == "stamp":
            a = self._stamp(a, style)
        return a

    SIGNATURE_WIDTH = 120.0  # points (the usual width, if My signature doesn't say another)

    def _signature(self, page: int, rect: Rect) -> Annotation:
        """The signature chosen in My signatures (see gui/signature.py), its top left corner at RECT's: as wide as
        RECT, if it was dragged, or of its width; a drawing, or its picture as an image stamp (or an empty
        drawing, if there is none yet)."""
        from . import signature

        x0, y0 = rect[0], rect[1]
        kept = signature.chosen(self.settings)
        f = self.canvas.page_scale(page)  # (en una página mucho mayor que el papel, en proporción)
        s = rect[2] - rect[0] if rect[2] - rect[0] > 5 else signature.width(self.settings, kept,
                                                                             self.SIGNATURE_WIDTH) * f
        if kept is not None and kept.kind == "picture":
            # Una imagen de la firma: un sello de imagen, de ese ancho y con sus proporciones
            found = signature.picture_of(kept)
            if found is not None:
                data, ratio = found
                box = (round(x0, 2), round(y0, 2), round(x0 + s, 2), round(y0 + s * ratio, 2))
                return Annotation("stamp", page, box, "#000000", image=data, contents=tr("Signature"),
                                  author=self.prefs.author_name(), layer=self.layer)
        style = self.prefs.style("ink")
        # The signature is kept in a unit square: it is scaled to its width and placed at the click.
        strokes = kept.strokes if kept is not None and kept.kind == "drawn" else []
        paths = tuple(tuple((round(x0 + u * s, 2), round(y0 + v * s, 2)) for u, v in stroke) for stroke in strokes)
        # Un ancho mínimo, para que la firma no salga demasiado fina con el estilo de la herramienta a mano alzada.
        width = max(style.width, 1.2) * f
        return Annotation("ink", page, annots.frame("ink", paths, width) if paths else rect, style.color, width=width,
                          paths=paths, author=self.prefs.author_name(), contents=tr("Signature"), layer=self.layer)

    def _signatures_menu(self, menu):
        """The signatures kept, in the menu of the Signature tool: the one checked is the one it puts."""
        from . import signature

        kept = [e for e in signature.kept(self.settings) if signature.usable(e)]
        if len(kept) < 2:
            return
        current = signature.chosen(self.settings)
        menu.addSeparator()
        for e in kept:
            act = menu.addAction(signature.icon(e), e.name, lambda k=e.id: self.choose_signature(k))
            act.setCheckable(True)
            act.setChecked(current is not None and e.id == current.id)

    def choose_signature(self, kid: str):
        from . import signature

        signature.choose(self.settings, kid)
        kept = signature.chosen(self.settings)
        if kept is not None:
            self.status(tr("The Signature tool puts {name}", name=kept.name))

    def draw_signature(self) -> bool:
        """My signatures: drawn, or from pictures (Signature tool, right-click; or the first time it is used)."""
        from . import signature

        current = signature.chosen(self.settings)
        dialog = signature.SignatureDialog(self, signature.kept(self.settings), current.id if current else "",
                                           signature.usual_width(self.settings, self.SIGNATURE_WIDTH))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        try:
            signature.save(self.settings, dialog.kept_entries(), dialog.chosen_id())
        except OSError as e:
            self.status(tr("Could not keep the setting: {error}", error=e), error=True)
            return False
        if signature.chosen(self.settings) is None:
            return False
        self.status(tr("Signature kept: click with the Signature tool where it goes"))
        return True

    def ask_attachment(self) -> Path | None:
        name, _ = QFileDialog.getOpenFileName(self, tr("Attach a file"), self.last_dir())
        return Path(name) if name else None

    def save_attachment(self, a: Annotation, target: Path | None = None) -> Path | None:
        """Save the file attached in A (as TARGET, or where the user says)."""
        if target is None:
            name, _ = QFileDialog.getSaveFileName(self, tr("Save the attached file"),
                                                  str(Path(self.last_dir()) / (a.filename or "file")))
            if not name:
                return None
            target = Path(name)
        try:
            target.write_bytes(a.data)
        except OSError as e:
            self.status(tr("{path} cannot be written: {error}", path=target, error=e), error=True)
            return None
        self.status_made(target, tr("Saved {path}", path=target))
        return target

    def open_attachment(self, a: Annotation):
        """Open the file attached in A with the program the desktop opens such files with (a copy of it,
        in a folder of its own)."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        from .attachments import opened_folder

        refused = self.refused_to_run(a.filename or "file")
        if refused is not None:
            if refused:  # (the user asked to save it: where they say)
                self.save_attachment(a)
            return
        # (in a folder of the program's own, deleted some days later: see attachments.forget_opened)
        path = self.save_attachment(a, opened_folder() / Path(a.filename or "file").name)
        if path is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def refused_to_run(self, name: str, can_save: bool = True) -> bool | None:
        """None if the file NAME can be opened; if it would run instead (a program, a script, an installer: see
        core/runnable.py), it isn't, the user is told why, and the answer is whether they asked to save it
        (offered if CAN_SAVE: an attached file, not one a link points to)."""
        from ..core.runnable import could_run

        return self.ask_save_runnable(Path(name).name, can_save) if could_run(name) else None

    def ask_save_runnable(self, name: str, can_save: bool = True) -> bool:
        """The warning that NAME is not opened, since it would run; whether the user asks to save it."""
        box = QMessageBox(QMessageBox.Icon.Warning, tr("Not opened"),
                          tr("{name} is a program, or a file that starts one (a script, an installer…): "
                             "py-pdftools doesn't open it, since it could do anything on this computer.",
                             name=name), parent=self)
        # (el nombre viene del documento: texto plano, nunca HTML)
        box.setTextFormat(Qt.TextFormat.PlainText)
        save = None
        if can_save:
            box.setInformativeText(tr("If you trust it, save it and open it yourself."))
            save = box.addButton(tr("Save as…"), QMessageBox.ButtonRole.AcceptRole)
            box.addButton(QMessageBox.StandardButton.Cancel)
            box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        return save is not None and box.clickedButton() is save

    def _mark(self, page: int, rect: Rect) -> Annotation:
        """The mark chosen for the Check mark tool (see MARKS) in RECT: a drawing, or a disc for a dot,
        in the colour and width of the freehand tool's style."""
        style = self.prefs.style("ink")
        x0, y0, x1, y1 = rect
        _, strokes = MARKS.get(self.mark, MARKS["check"])
        # Un punto es una elipse rellena, de la mitad del tamaño del recuadro y centrada en él.
        if strokes is None:
            r = (x0 + (x1 - x0) * 0.25, y0 + (y1 - y0) * 0.25, x1 - (x1 - x0) * 0.25, y1 - (y1 - y0) * 0.25)
            return Annotation("ellipse", page, r, style.color, fill=style.color, width=0, author=self.prefs.author_name(),
                              layer=self.layer)
        paths = tuple(tuple((round(x0 + u * (x1 - x0), 2), round(y0 + v * (y1 - y0), 2)) for u, v in stroke)
                      for stroke in strokes)
        width = max(style.width, 1.5) * self.canvas.page_scale(page)
        return Annotation("ink", page, annots.frame("ink", paths, width), style.color, width=width, paths=paths,
                          author=self.prefs.author_name(), layer=self.layer)

    def set_mark(self, mark: str):
        self.mark = mark
        self.settings.setValue("mark", mark)
        self.set_tool("mark")

    def _stamp(self, a: Annotation, style: settings.Style) -> Annotation:
        mine = None
        if style.stamp.startswith("image:"):  # (un sello propio: una imagen de annotate/mystamps)
            from ..annotate import mystamps

            try:
                mine = mystamps.image(style.stamp[6:])
            except mystamps.StampError as e:
                self.status(str(e), error=True)  # (perdido: uno estándar en su lugar)
        if mine is not None:
            image, (w, h) = mine
            a = dataclasses.replace(a, stamp="", image=image, contents=style.stamp[6:])
        elif style.stamp.startswith("formula:"):
            # Una fórmula de LaTeX (annotate/formula.py): su texto queda en la anotación
            from ..annotate import formula

            source = style.stamp[8:]
            cache = self.__dict__.setdefault("_formulas", {})  # (compiled once for each source and colour)
            try:
                if (source, style.color) not in cache:
                    cache[(source, style.color)] = formula.render(source, style.color)
                image, (w, h) = cache[(source, style.color)]
            except formula.FormulaError as e:
                # (raro: la fórmula se probó al elegirla; queda su texto, como un sello de texto)
                self.status(str(e), error=True)
                image, (w, h) = text_stamp(source[:60], style.color, "", False)
            a = dataclasses.replace(a, stamp="", image=image, contents=source)
        elif style.stamp.startswith("text:"):
            text = style.stamp[5:]
            image, (w, h) = text_stamp(text, style.color, self.prefs.author_name() if style.stamp_date else "",
                                       style.stamp_date)
            a = dataclasses.replace(a, stamp="", image=image, contents=text)
        else:
            name = style.stamp if style.stamp in STAMPS else "Approved"
            image, (w, h) = annots.standard_stamp(name)
            a = dataclasses.replace(a, stamp=name, image=image, contents=tr(STAMPS[name]))
        x0, y0, x1, _ = a.rect
        if x1 - x0 > 5:  # (dragged: as wide as that, with its proportions)
            h, w = h * (x1 - x0) / w, x1 - x0
        else:  # (clicked: centred there; on a page much larger than paper, larger in proportion)
            f = self.canvas.page_scale(a.page)
            w, h = w * f, h * f
            x0, y0 = x0 - w / 2, y0 - h / 2
        # El sello no puede salirse de la página: se empuja hacia dentro.
        if self.doc is not None and 0 <= a.page < self.count:
            r = self.doc[a.page].rect
            x0, y0 = max(min(x0, r.width - w), 0), max(min(y0, r.height - h), 0)
        return dataclasses.replace(a, rect=(round(x0, 2), round(y0, 2), round(x0 + w, 2), round(y0 + h, 2)))

    def add(self, annotation: Annotation):
        self.change(self.annotations + [annotation], [len(self.annotations)])
        self._after_making(annotation.kind)

    def default_tool(self) -> str:
        """The tool chosen on entering a mode and after Escape (Settings > Documents > Default tool): Select,
        Select text or Hand; Select if that one can't be used here. In Read, where nothing is selected, Select
        gives the Hand."""
        tool = appearance.value("default_tool")
        act = self.tool_actions.get(tool) if tool in DEFAULT_TOOLS else None
        tool = tool if act is not None and act.isEnabled() else "select"
        # (en Leer no hay anotaciones que tocar: Seleccionar sería no hacer nada)
        return "hand" if tool == "select" and getattr(self, "mode", None) == "read" else tool

    def leave_tool(self):
        """Back to the default tool from a tool that makes annotations (Escape: see escape_step and TextEditor)."""
        if self.canvas.mode in LEFT_WITH_ESCAPE:
            self.set_tool(self.default_tool())

    def escape_step(self):
        """Escape (Edit > Deselect all): the selection cleared; with nothing selected, the tool that makes
        annotations left for Select."""
        waiting = getattr(self, "_remarking", None)
        if waiting:  # (la marca que esperaba su texto nuevo queda como estaba, y vuelve la herramienta de antes)
            self._remarking = None
            if waiting[1] in self.tool_actions and waiting[1] != "selecttext":
                self.set_tool(waiting[1])
            return
        if self.selected:
            self.pick([], False)
        else:
            self.leave_tool()

    def _after_making(self, kind: str):
        """What the tool does once it has made an annotation: open something, and go back to Select."""
        style = self.prefs.style(kind)
        # style.show: "properties" opens the dialog; "comment" (or "text", for kinds with no text of their own)
        # goes to the comment box.
        if style.show == "properties":
            self.properties_dialog()
        elif style.show == "comment" or (style.show == "text" and kind not in TEXTUAL + ("note", "caret")):
            self.comment.setFocus()
        # Una herramienta fija (sticky) sigue elegida; si no, se vuelve a Seleccionar tras cada anotación.
        if not style.sticky and self.canvas.mode == kind:
            self.set_tool("select")

    def add_drawn(self, annotation: Annotation):
        """An annotation drawn on a page; a text box, a callout, a note or a caret has its text written
        first, on the page (if its tool says so: see text_done); an attached file, its file chosen."""
        # With no signature kept yet, the tool makes an empty drawing: the signature is drawn first, then placed.
        if annotation.kind == "ink" and annotation.contents == tr("Signature") and not annotation.paths:
            if not self.draw_signature():  # (none yet: drawn first)
                return
            annotation = self._signature(annotation.page, annotation.rect)
        if annotation.kind == "attachment":
            path = self.ask_attachment()
            if path is None:
                return
            try:
                data = path.read_bytes()
            except OSError as e:
                self.status(tr("{path} cannot be read: {error}", path=path, error=e), error=True)
                return
            annotation = dataclasses.replace(annotation, data=data, filename=path.name, icon="Paperclip",
                                             contents=annotation.contents or path.name)
        # Con show == "text", el texto se escribe sobre la página y la anotación entra después, en text_done.
        if annotation.kind in TEXTUAL + ("note", "caret") and self.prefs.style(annotation.kind).show == "text":
            self.canvas.edit_text(annotation, -1)
            return
        self.add(annotation)

    def text_done(self, index: int, annotation: Annotation):
        """The text of ANNOTATION, written on the page: a new one (INDEX -1), or the one at INDEX."""
        if index < 0:
            # _replacing is the strikeout of a replacement in progress (see replace_text): used once, then cleared.
            struck, self._replacing = getattr(self, "_replacing", None), None
            if struck is not None and annotation.group == struck.group:  # (a replacement: the mark and its strikeout)
                # La marca y su tachado entran juntos, en un solo paso del historial; sin texto, no entra ninguno.
                if annotation.contents.strip():
                    n = len(self.annotations)
                    self.change(self.annotations + [annotation, struck], [n, n + 1])
                return
            if annotation.contents.strip():
                self.add(annotation)
            return
        if 0 <= index < len(self.annotations):
            old = self.annotations[index]
            if (annotation.contents, annotation.rich) != (old.contents, old.rich):  # (its text, or its formatting)
                self.replace(index, dataclasses.replace(old, contents=annotation.contents, rich=annotation.rich))

    def add_markup(self, page: int, rects: list[Rect], kind: str | None = None, color: str | None = None):
        """A highlight (or the kind of markup of the tool) over the lines of text RECTS of PAGE (in COLOR, if
        given)."""
        if self.canvas.mode == "redact":  # (boxes over them)
            self.add_redact_text(page, rects)
            return
        # No kind given: the tool's own, or a highlight when the tool chosen is not a markup tool.
        kind = kind or (self.canvas.mode if self.canvas.mode in MARKUP + ("replace",) else "highlight")
        if kind == "replace":
            self.replace_text(page, rects)
            return
        made = self.new_annotation(kind, page, annots.union(rects), quads=tuple(rects))
        self.add(dataclasses.replace(made, color=color) if color else made)

    def replace_text(self, page: int, rects: list[Rect], text: str | None = None):
        """Propose a replacement for the text under RECTS of PAGE: it is struck out, and an insert-text
        mark at its end holds TEXT (or what is written there), the two one group, as PDF programs
        write it (the mark answers nothing: the strikeout is in its group, /IT /StrikeOutTextEdit, and
        the mark has /IT /Replace)."""
        group = uuid.uuid4().hex[:12]
        struck = dataclasses.replace(self.new_annotation("strikeout", page, annots.union(rects), quads=tuple(rects)),
                                     intent="StrikeOutTextEdit", group=group)
        caret = dataclasses.replace(self.new_annotation("caret", page, self._caret_after(page, rects)),
                                    intent="Replace", group=group, contents=text or "")
        self._replacing = struck
        if text is None:
            self.canvas.edit_text(caret, -1)
        else:
            self.text_done(-1, caret)

    def double_clicked(self, index: int, page: int, point: tuple):
        """An annotation: its text, written on the page (a text box, a note...), or its properties.
        A word, with a markup tool: that word marked."""
        if self.mode == "redact":
            self.redact_double_clicked(index, page, point)
            return
        if index >= 0:
            a = self.annotations[index]
            if a.kind in TEXTUAL + ("note", "caret") and not a.locked:
                self.canvas.edit_text(a, index)
            else:
                self.properties_dialog()
            return
        # With a markup tool, a double click marks the word under the pointer (with 2 points of slack around it).
        if self.canvas.mode not in MARKUP or self.doc is None:
            return
        found = annots.words(self.doc[page])
        i = annots.nearest_word(found, *point)
        if i is not None:
            x0, y0, x1, y1 = found[i][0]
            if x0 - 2 <= point[0] <= x1 + 2 and y0 - 2 <= point[1] <= y1 + 2:
                self.add_markup(page, annots.text_rects(found, i, i))

    def mark_with_palette(self, n: int) -> bool:
        """1-9 with text selected: a highlight in the colour N of the palette."""
        palette = self.prefs.palette
        if not 1 <= n <= len(palette) or not self.canvas.text_sel:
            return False
        return self.mark_selected_text("highlight", palette[n - 1][0])

    def set_tool(self, tool: str):
        # Una herramienta de marcar con texto elegido lo marca enseguida, y la herramienta sigue siendo la de antes
        # (como en Skim)
        if tool in MARKUP and self.canvas.text_sel and self.canvas.editable and self.canvas.mode != tool:
            before = self.canvas.mode
            done = self.mark_selected_text(tool)
            if before in self.tool_actions:
                self.tool_actions[before].setChecked(True)
            if done:
                return
        # Cambiar de herramienta cierra el texto que se esté escribiendo en el lienzo, y olvida la marca que
        # esperaba su texto nuevo (start_remark)
        self._remarking = None
        self.canvas.commit_text()
        self.canvas.set_mode(tool)
        self.tool_actions[tool].setChecked(True)
        self._show_panel()
        if tool in ("polygon", "polyline"):
            self.status(tr("Click each point; double-click, press Enter or click the first point to end; Escape "
                           "gives it up"))
        self._tool_hint(tool)

    # Lo que hace cada herramienta con el ratón y las teclas que no se ven (como los mensajes de Okular)
    TOOL_HINTS = {
        "zoomarea": N_("Drag a frame around what to see closer; a click zooms in there."),
        "snapshot": N_("Drag a frame around the part of the page to copy as a picture."),
        "magnifier": N_("Hold the button down on a page: a lens shows that part closer."),
        "selecttext": N_("Drag over the text to select it; Alt and a drag take a column; a double click takes a "
                         "word, a triple click a line."),
        "hand": N_("Drag the pages to move them; with any tool, Space held gives the Hand for a moment."),
        "highlight": N_("Drag over the text to highlight it, from letter to letter; Alt and a drag take a column; "
                        "a drag away from the text highlights a box."),
        "note": N_("Click where the note goes; drag a box to set the size of its window."),
        "redact": N_("Drag over text to mark it for redaction; elsewhere, or with Ctrl, a box is drawn."),
        "rect": N_("Drag to draw; Shift makes it square, Ctrl draws it from its centre."),
        "ellipse": N_("Drag to draw; Shift makes it round, Ctrl draws it from its centre."),
        "line": N_("Drag to draw; Shift keeps it at steps of 15°."),
        "arrow": N_("Drag to draw; Shift keeps it at steps of 15°."),
        "eraser": N_("Drag over annotations to erase them; on a drawing, only what it touches."),
        "edittext": N_("Click a block of text to change it; the block under the pointer is framed."),
        "addtext": N_("Drag a box where the new text goes."),
        "addpicture": N_("Click where the picture's top left corner goes."),
    }
    TOOL_HINT_TIMES = 3  # (each tool's hint, only its first times)

    def _tool_hint(self, tool: str) -> None:
        """The hint of TOOL over the pages, its first few times, if the hints are on (Settings > Appearance)."""
        text = self.TOOL_HINTS.get(tool)
        if not text or not appearance.value("hints") or getattr(self, "_quiet_tool_hint", False):
            return
        try:
            shown = json.loads(str(self.settings.value("tool_hints", "{}")))
        except ValueError:
            shown = {}
        if shown.get(tool, 0) >= self.TOOL_HINT_TIMES:
            return
        shown[tool] = shown.get(tool, 0) + 1
        self.settings.setValue("tool_hints", json.dumps(shown))
        self.hint.show_text(tr(text))

    def replace(self, index: int, annotation: Annotation):
        """ANNOTATION in the place of the one at INDEX (moved, resized...)."""
        if annotation.kind == "redact":  # (moved on another of its pages: it stays a box of its own page)
            annotation = dataclasses.replace(annotation, page=self.annotations[index].page)
        annotations = list(self.annotations)
        annotations[index] = annotation
        # If the annotation was part of the selection, the whole selection is kept; else it alone is selected.
        self.change(annotations, self.selected if index in self.selected else [index])

    def erase(self, changes: dict):
        """What the eraser did: {index: the annotation as it is left, or None if it is gone}."""
        annotations = []
        for i, a in enumerate(self.annotations):
            if i not in changes:
                annotations.append(a)
            elif changes[i] is not None:
                annotations.append(changes[i])
        self.change(annotations, [])

    def _movable(self) -> list[int]:
        # Las marcas sobre texto (y las de inserción) no se mueven: van atadas a las letras que marcan.
        return [i for i in self.selected if self.annotations[i].kind not in annots.ON_TEXT
                and not self.annotations[i].locked]

    def nudge(self, dx: float, dy: float):
        """The selected annotations moved by (DX, DY) points, kept on their pages."""
        chosen = self._movable()
        if not chosen or self.doc is None:
            return
        annotations = list(self.annotations)
        for i in chosen:
            a = annotations[i]
            page = self.doc[a.page].rect
            x0, y0, x1, y1 = a.rect
            # El desplazamiento se acota para que cada anotación quede dentro de su página.
            mx = max(-x0, min(dx, page.width - x1))
            my = max(-y0, min(dy, page.height - y1))
            annotations[i] = annots.moved(a, mx, my)
        self.change(annotations, self.selected)

    def align(self, how: str):
        """Line up the selected annotations (that can be moved): see the Align menu."""
        chosen = self._movable()
        if len(chosen) < 2 or (how in ("across", "down") and len(chosen) < 3):
            self.status(tr("Select at least two annotations that can be moved (three, to spread them)"), error=True)
            return
        rects = {i: self.annotations[i].rect for i in chosen}
        annotations = list(self.annotations)
        if how in ("across", "down"):
            # Repartir: los extremos quedan donde están y el espacio libre se divide por igual entre los huecos.
            axis = 0 if how == "across" else 1
            order = sorted(chosen, key=lambda i: rects[i][axis])
            first, last = rects[order[0]], rects[order[-1]]
            sizes = sum(rects[i][axis + 2] - rects[i][axis] for i in order)
            gap = (last[axis + 2] - first[axis] - sizes) / (len(order) - 1)
            at = first[axis]
            for i in order:
                r = rects[i]
                shift = at - r[axis]
                annotations[i] = annots.moved(annotations[i], shift if axis == 0 else 0, shift if axis == 1 else 0)
                at += r[axis + 2] - r[axis] + gap
        else:
            # The reference is the first annotation selected, if it can be moved.
            ref = rects[self.selected[0]] if self.selected[0] in rects else rects[chosen[0]]
            for i in chosen:
                x0, y0, x1, y1 = rects[i]
                w, h = x1 - x0, y1 - y0
                if how == "size":
                    if self.annotations[i].kind in annots.RESIZABLE:
                        annotations[i] = annots.fitted(annotations[i], (x0, y0, x0 + ref[2] - ref[0],
                                                                         y0 + ref[3] - ref[1]))
                    continue
                dx = {"left": ref[0] - x0, "right": ref[2] - x1,
                      "hcenter": (ref[0] + ref[2]) / 2 - (x0 + w / 2)}.get(how, 0)
                dy = {"top": ref[1] - y0, "bottom": ref[3] - y1,
                      "vcenter": (ref[1] + ref[3]) / 2 - (y0 + h / 2)}.get(how, 0)
                annotations[i] = annots.moved(annotations[i], dx, dy)
        self.change(annotations, self.selected)

    WIDTHS = (1.0, 2.0, 4.0)  # points: the widths of the style bar

    def _style_actions(self) -> list[QAction]:
        """The actions of the style bar: a swatch for each colour of the palette, and the widths."""
        from .colors import color_name, swatch

        out = []
        for n, (color, _meaning) in enumerate(self.prefs.palette, 1):
            act = QAction(swatch(color), color_name(color), self)
            act.setToolTip(tr("Colour: {name} (of the annotations chosen, or of the tool)", name=color_name(color)))
            act.triggered.connect(lambda _=False, c=color: self.apply_style("color", c))
            out.append(act)
        for width in self.WIDTHS:
            # (una raya del grosor, dibujada)
            pix = QPixmap(22, 22)
            pix.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pix)
            painter.setPen(QPen(self.palette().color(self.palette().ColorRole.WindowText), width * 1.5))
            painter.drawLine(3, 11, 19, 11)
            painter.end()
            act = QAction(QIcon(pix), tr("{width} pt", width=f"{width:g}"), self)
            act.setToolTip(tr("Width: {width} pt (of the annotations chosen, or of the tool)", width=f"{width:g}"))
            act.triggered.connect(lambda _=False, w=width: self.apply_style("width", w))
            out.append(act)
        self.style_actions = out
        return out

    def apply_style(self, field: str, value) -> bool:
        """The style bar: FIELD ('color', 'width') of the annotations chosen, if there are; else of the tool in use
        (its next annotations). Whether something changed."""
        if self.selected:
            self._change_selected(**{field: value})
            return True
        tool = self.canvas.mode
        if tool not in settings.STYLES:
            self.status(tr("Choose a tool, or annotations, first"), error=True)
            return False
        style = self.prefs.style(tool)
        self.set_prefs(self.prefs.with_style(tool, dataclasses.replace(style, **{field: value})))
        self.status(tr("New annotations ({kind}) will be so", kind=tool_name(tool).lower()))
        return True

    def _change_selected(self, **changes):
        annotations = list(self.annotations)
        for i in self.selected:
            # El relleno solo se aplica a los tipos que lo admiten (FILLED); en los demás queda como estaba.
            fields = {k: v for k, v in changes.items() if k != "fill" or annotations[i].kind in FILLED}
            annotations[i] = dataclasses.replace(annotations[i], **fields)
        self.change(annotations, self.selected)

    def document_notice(self, path: Path, signed: int) -> bool:
        """What the document holds that a hidden panel would show (attached files, bookmarks, layers, digital
        signatures), said in a notice with a button for each, as Okular's bars when a document opens: once a
        session for each file. Whether there was anything to say."""
        seen = self.__dict__.setdefault("_noticed", set())
        key = str(Path(path).resolve())
        if key in seen or self.doc is None:
            return False
        seen.add(key)
        parts, actions = [], []
        # Un archivo en una carpeta temporal (un adjunto de correo, lo que el navegador deja en /tmp, un adjunto
        # abierto de otro PDF) puede borrarse, y lo hecho con él: Guardar como… lo pone a salvo (como SumatraPDF)
        warning = ""
        if in_temporary_folder(Path(path)):
            warning = tr("This file is in a temporary folder, which may be emptied: save it elsewhere to keep it "
                         "and what you do with it.")
            actions.append((tr("Save as…"), lambda: self.save_as_dialog()))
        attached = len(self.attached_files())
        if attached and not self.attach_dock.isVisible():
            parts.append(ntr("{count} attached file", "{count} attached files", attached))
            actions.append((tr("Attached files"), lambda: self.attach_dock.show()))
        try:
            marks = len(self.doc.get_toc())
        except (RuntimeError, ValueError):
            marks = 0
        if marks and not self.outline_dock.isVisible():
            parts.append(ntr("{count} bookmark", "{count} bookmarks", marks))
            actions.append((tr("Bookmarks"), lambda: self.outline_dock.show()))
        layers = len(self._layer_configs())
        if layers and not self.layers_dock.isVisible():
            parts.append(ntr("{count} layer", "{count} layers", layers))
            actions.append((tr("Layers"), lambda: self.layers_dock.show()))
        if signed:
            parts.append(ntr("{count} digital signature", "{count} digital signatures", signed))
            actions.append((tr("Validate…"), lambda: self.signatures_dialog()))
        # Un PDF/A o PDF/X lo dice: guardar cambios en él (también anotaciones) puede hacer que deje de cumplirlo
        from ..core.docinfo import standards

        claimed = standards(self.doc)
        standard = ""
        if self.press:  # (a file for print: what the window does with it, and a way out)
            standard = self.press_text()
            actions.append((tr("Treat it as an ordinary file"), self.press_off))
        elif claimed:
            standard = tr("It says it follows {standards}: changes saved in it, annotations included, may make it "
                          "no longer conform.", standards=", ".join(claimed))
            actions.append((tr("Properties"), lambda: self.document_properties()))
        if not parts and not warning and not standard:
            return False
        text = tr("This document has {things}.", things=", ".join(parts)) if parts else ""
        self.notify(" ".join(t for t in (warning, standard, text) if t), actions)
        return True

    def notify(self, text: str, actions=(), error: bool = False) -> None:
        """A notice with buttons over the pages (gui/notice.py): ACTIONS are (label, callback)."""
        from .notice import Notice

        if self.__dict__.get("notice") is None:
            self.notice = Notice(self.canvas)
        self.notice.show_notice(text, actions, error)

    def undo_action(self):
        """(Undo, callback) for a notice: it takes back the step just done, and only that one (if something was
        done since, it says so instead)."""
        depth = len(self.undo_stack)

        def undo():
            if len(self.undo_stack) == depth:
                self.undo()
            else:
                self.status(tr("Something else was done since: use Edit > Undo"), error=True)

        return tr("Undo"), undo

    def deleted(self, count: int) -> None:
        """COUNT annotations just deleted, said, with Undo (instead of nothing, or of asking first)."""
        self.notify(ntr("{count} annotation deleted", "{count} annotations deleted", count), [self.undo_action()])

    def _remove(self, keep) -> None:
        """Remove the annotations of the mode for which KEEP(annotation) is false (locked ones are always
        kept, and so are those of the other modes)."""
        annotations = [a for a in self.annotations if keep(a) or a.locked or not self.owns(a)]
        if len(annotations) != len(self.annotations):
            gone = len(self.annotations) - len(annotations)
            self.change(annotations, [])
            self.deleted(gone)

    def delete_selected(self):
        chosen = {i for i in self.selected if not self.annotations[i].locked}
        locked = len(self.selected) - len(chosen)
        if chosen:
            self.change([a for i, a in enumerate(self.annotations) if i not in chosen], [])
            self.deleted(len(chosen))
        if locked:
            self.status(ntr("{count} annotation is locked, and was kept", "{count} annotations are locked, and "
                            "were kept", locked), error=not chosen)

    def toggle_lock(self):
        if self.selected:
            self._change_selected(locked=not all(self.annotations[i].locked for i in self.selected))

    def delete_page(self):
        self._remove(lambda a: a.page != self.page)

    def delete_all(self):
        mine = sum(map(self.owns, self.annotations))
        if mine and QMessageBox.question(
                self, tr("Delete all annotations"),
                ntr("Delete the {count} annotation of the document?", "Delete the {count} annotations of the "
                    "document?", mine)) == QMessageBox.StandardButton.Yes:
            self._remove(lambda a: False)

    def copy_selected(self):
        # En las miniaturas, Copiar copia las páginas elegidas (para pegarlas en otro documento)
        if self.pages.hasFocus() and self.doc is not None:
            self.copy_pages()
            return
        # (with the tool Select text, the text selected, to the clipboard)
        if self.canvas.mode == TEXT_SELECT and self.canvas.text_sel:
            self.copy_selected_text()
            return
        if not self.selected:
            return
        self.keep_comment()
        # Annotations of other kinds are not copied: the program can show them, not make them.
        _CLIPBOARD[:] = [self.annotations[i] for i in sorted(self.selected) if self.annotations[i].kind != annots.OTHER]
        # Al portapapeles del sistema va el texto marcado o el comentario, para pegarlo en otro programa.
        texts = [self.marked_text(a) or a.contents for a in _CLIPBOARD]
        QApplication.clipboard().setText("\n".join(t for t in texts if t))
        self.status(ntr("{count} annotation copied", "{count} annotations copied", len(_CLIPBOARD)))

    def _clipboard_changed(self):
        try:
            self.a_paste.setEnabled(self.doc is not None and (bool(_CLIPBOARD) or self._clipboard_picture() is not None
                                                              or self.pages_on_clipboard() is not None))
        except RuntimeError:  # (the window is going)
            pass

    def _clipboard_picture(self):
        """The picture on the clipboard, put there by another program (a screenshot, a figure): None if there is
        none, or if what was copied last were annotations of this program."""
        board = QApplication.clipboard()
        data = board.mimeData() if board is not None else None
        # (sin portapapeles, como en un sistema sin escritorio, mimeData() no da nada)
        if data is None or board.ownsClipboard() or not data.hasImage():
            return None
        image = board.image()
        return None if image.isNull() else image

    def paste_picture(self, image=None, number: int | None = None, at: tuple | None = None) -> bool:
        """A picture of the clipboard (IMAGE, else the clipboard's) as a stamp in the middle of the page in view,
        as SumatraPDF does (or on page NUMBER, centred AT a point of it: a picture dropped there): at most half the
        page wide, its proportions kept; moved and resized as any stamp."""
        from PySide6.QtCore import QBuffer, QIODevice

        image = image if image is not None else self._clipboard_picture()
        if image is None or image.isNull() or self.doc is None:
            return False
        number = self.page if number is None else number
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, "PNG")
        page = self.doc[number].rect
        # (a 96 ppp, el tamaño con que se veía en la pantalla, si cabe en media página)
        w, h = image.width() * 0.75, image.height() * 0.75
        f = min(1.0, page.width / 2 / w, page.height / 2 / h)
        w, h = w * f, h * f
        cx, cy = (page.width / 2, page.height / 2) if at is None else at
        # (centrada en el punto, sin salirse de la página)
        x0 = min(max(cx - w / 2, 0.0), page.width - w)
        y0 = min(max(cy - h / 2, 0.0), page.height - h)
        rect = (round(x0, 2), round(y0, 2), round(x0 + w, 2), round(y0 + h, 2))
        a = self.new_annotation("stamp", number, rect)
        # (el rectángulo otra vez: el sello de la herramienta lo hizo a la medida del suyo)
        a = dataclasses.replace(a, stamp="", image=bytes(buffer.data()), contents=tr("Pasted picture"), rect=rect)
        self.add(a)
        return True

    def paste(self, offset: float | None = None):
        """The annotations copied, on the page in view: a little apart from where they were if
        that is this page (marks over text, in the same place); or a picture another program copied, as a stamp;
        in the thumbnails, the pages copied, after those chosen."""
        if self.pages.hasFocus() and self.pages_on_clipboard() is not None:
            self.paste_pages()
            return
        if self._clipboard_picture() is not None and self.doc is not None:
            self.paste_picture()
            return
        if not _CLIPBOARD or self.doc is None:
            return
        page = self.doc[self.page].rect
        new, renamed = [], {}
        for a in _CLIPBOARD:
            # On the same page, copies go 10 points apart so as not to hide the originals; marks on text stay put.
            shift = (10.0 if a.page == self.page else 0.0) if offset is None else offset
            if a.kind in annots.ON_TEXT:
                shift = 0.0
            # (copies of a group make a group of their own)
            group = renamed.setdefault(a.group, uuid.uuid4().hex[:12]) if a.group else ""
            # Una copia es una anotación nueva: sin xref, fechas, respuestas ni bloqueo.
            b = dataclasses.replace(a, page=self.page, xref=0, created="", modified="", locked=False,
                                    replies=(), group=group)
            x0, y0, x1, y1 = b.rect
            dx = max(-x0, min(shift, page.width - x1))
            dy = max(-y0, min(shift, page.height - y1))
            new.append(annots.moved(b, dx, dy) if dx or dy else b)
        self.change(self.annotations + new, list(range(len(self.annotations), len(self.annotations) + len(new))))

    def duplicate(self):
        if self.selected:
            self.copy_selected()
            self.paste()

    def comment_action(self):
        """The comment of the annotation selected, to write; with none, the note tool."""
        if len(self.selected) == 1:
            self.comment.setFocus()
        else:
            self.set_tool("note")

    def properties_dialog(self):
        if self.mode == "redact":
            self.redact_properties_dialog()
            return
        self.canvas.commit_text()
        self.keep_comment()
        if not self.selected:
            return
        chosen = [self.annotations[i] for i in self.selected]
        dialog = PropertiesDialog(chosen, self, categories=self.prefs.category_list())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        annotations = list(self.annotations)
        for i in self.selected:
            annotations[i] = dialog.apply(annotations[i])
        self.change(annotations, self.selected)
        # 'Use as default' makes sense only when the annotations edited are all of one kind.
        if dialog.as_default.isChecked() and len({a.kind for a in chosen}) == 1:
            self.use_style(annotations[self.selected[0]])

    def use_style(self, a: Annotation):
        """Make new annotations of A's kind look like A."""
        old = self.prefs.style(a.kind)
        style = dataclasses.replace(old, color=a.color, fill=a.fill, opacity=a.opacity, width=a.width,
                                    font_size=a.font_size, font=a.font, align=a.align, icon=a.icon,
                                    start=a.ends[0], end=a.ends[1], dashed=a.dashed)
        self.set_prefs(self.prefs.with_style(a.kind, style))
        self.status(tr("New annotations of this kind will look like this one"))

    def set_color(self, color: str):
        """The colour of the selected annotations; with none selected, that of new
        annotations of the tool chosen."""
        if self.selected:
            self._change_selected(color=color)
        elif self.canvas.mode in ANNOTATING:
            self.set_tool_color(self.canvas.mode, color)

    def choose_color(self):
        if self.selected:
            current = self.annotations[self.selected[0]].color
        elif self.canvas.mode in ANNOTATING:
            current = self.prefs.style(self.canvas.mode).color
        else:
            return
        chosen = colors.pick(QColor(current), self, tr("Colour"))
        if chosen.isValid():
            self.set_color(chosen.name())

    def _color_menu(self):
        menu = self.color_button.menu()
        menu.clear()
        for value, name in swatches():
            menu.addAction(swatch(value), name, lambda v=value: self.set_color(v))
        menu.addSeparator()
        menu.addAction(tr("Other colour…"), self.choose_color)

    def _one(self) -> int | None:
        """The index of the annotation selected, if only one is."""
        if len(self.selected) == 1 and self.selected[0] < len(self.annotations):
            return self.selected[0]
        return None

    def keep_comment(self):
        """The comment typed in the panel, given to the annotation selected."""
        i = self._one()
        # El cuadro del comentario está desactivado si no hay exactamente una seleccionada: nada que guardar.
        if i is None or not self.comment.isEnabled():
            return
        # Only the newlines at the ends are trimmed; spaces the user typed are kept.
        text = self.comment.toPlainText().strip("\n")
        if text != self.annotations[i].contents:
            self.replace(i, dataclasses.replace(self.annotations[i], contents=text))

    def keep_tags(self):
        """The tags typed in the panel, given to the annotation selected."""
        i = self._one()
        if i is None:
            return
        # Etiquetas separadas por comas, con los espacios internos normalizados; las vacías se descartan.
        tags = tuple(t for t in (" ".join(x.split()) for x in self.listing.tags.text().split(",")) if t)
        if tags != self.annotations[i].tags:
            self.replace(i, dataclasses.replace(self.annotations[i], tags=tags))

    # ----------------------------------------------------------------- replies and status

    def add_reply(self, text: str | None = None, state: str = ""):
        """A reply (TEXT, or what is written in the panel) to the annotation selected, by the author
        of the settings; with STATE, a review status given to it."""
        i = self._one()
        if i is None:
            return
        text = self.listing.reply_edit.text().strip() if text is None else text
        if not text and not state:
            return
        a = self.annotations[i]
        reply = Reply(author=self.prefs.author_name(), contents=text, state=state, created=annots.now())
        self.listing.reply_edit.clear()
        self.replace(i, dataclasses.replace(a, replies=a.replies + (reply,)))

    def set_status(self, state: str | None):
        """Give the annotation selected the review status STATE (a reply that says it)."""
        if not state:
            return
        # A review status is a reply that carries it, as PDF review states are written.
        self.add_reply(tr("Status: {status}", status=tr(STATES[state])), state=state)

    def edit_reply(self, row: int):
        i = self._one()
        if i is None or not 0 <= row < len(self.annotations[i].replies):
            return
        a = self.annotations[i]
        old = a.replies[row]
        text, ok = QInputDialog.getMultiLineText(self, tr("Reply"), tr("The reply:"), old.contents)
        if ok and text.strip() != old.contents:
            thread = list(a.replies)
            thread[row] = dataclasses.replace(old, contents=text.strip(), modified=annots.now())
            self.replace(i, dataclasses.replace(a, replies=tuple(thread)))

    def delete_reply(self, row: int):
        i = self._one()
        if i is None or not 0 <= row < len(self.annotations[i].replies):
            return
        a = self.annotations[i]
        self.replace(i, dataclasses.replace(a, replies=a.replies[:row] + a.replies[row + 1:]))

    # ----------------------------------------------------------------- preferences and the view

    def set_prefs(self, prefs: settings.Settings):
        """Use PREFS, and keep them in the configuration file."""
        self.prefs = prefs
        try:
            settings.save(prefs)
        except (OSError, ValueError) as e:
            self.status(tr("Could not keep the setting: {error}", error=e), error=True)
        colors.set_palette(prefs.palette)
        self.canvas.pen_pressure, self.canvas.pen_curve, self.canvas.pen_button = (
            prefs.pen_pressure, prefs.pen_curve, prefs.pen_button)
        # La ruta de pdf2iso puede haber cambiado en los ajustes: se comprueba de nuevo.
        self._have_conform = conform.available(prefs.pdfconform)
        self.apply_shortcuts()
        self._enable()
        self._start_autosave()
        self._show_panel()

    def keep_looked_up(self, text: str) -> None:
        """TEXT, looked up on the web, kept with its sentence, its document and its page (core/lookups.py)."""
        from ..core import lookups

        chosen = self.canvas.selected_words()
        sentence, page = "", 0
        if chosen:
            n = min(chosen)
            words = self.canvas.word_texts(n)
            blocks = {words[i][5] for i in chosen[n]}
            # (el párrafo de la selección, sus palabras en orden; de él, la oración que la contiene)
            paragraph = " ".join(w[4] for w in words if w[5] in blocks)
            sentence, page = lookups.sentence_around(paragraph, " ".join(text.split()[:1])), n + 1
        try:
            lookups.add(text, sentence, str(self.path) if self.path else "", page)
        except OSError:
            pass  # (no se pudo guardar: la búsqueda sigue)

    def looked_up_dialog(self) -> bool:
        """Tools > Words looked up: the words looked up on the web, to review, delete or export."""
        from .lookups_dialog import LookedUp

        def go(path, page):
            if self.path is None or path.resolve() != self.path.resolve():
                if not path.exists() or not self.open_path(path):
                    return
            self.canvas.go_to(min(page, self.doc.page_count) - 1)

        LookedUp(go, self).exec()
        return True

    def word_count(self) -> bool:
        """Tools > Count the words: those of the selection (if there is one), of the page shown and of the
        document (see wordcount.py)."""
        from .wordcount import WordCount, document_text

        if self.doc is None:
            return False
        rows = []
        if self.canvas.text_sel:
            rows.append((tr("The selection"), self.canvas.selected_text()))
        rows.append((tr("Page {page}", page=self.page + 1), document_text(self.doc, [self.page])))
        rows.append((tr("The document ({count} pages)", count=self.count), document_text(self.doc)))
        WordCount(rows, self).exec()
        return True

    def image_resolutions(self) -> bool:
        """Tools > Pictures and their resolution (see imageres_dialog.py); a double click goes to the picture."""
        from .imageres_dialog import ImageResolutions

        if self.doc is None:
            return False
        turn = lambda n, r: self.canvas.go_to(n, tuple((pymupdf.Rect(r) * self.doc[n].rotation_matrix).normalize()))  # noqa: E731
        ImageResolutions(self.doc, turn, self).exec()
        return True

    def whats_new(self):
        """Help > What's new: the changes of the latest versions (see whatsnew.py)."""
        from .whatsnew import WhatsNew

        WhatsNew(self).exec()

    def settings_dialog(self, tab: str = "", find: str = ""):
        """Settings; TAB: the name of the page to open it at (as its tab says it, translated); FIND: a setting to
        find there (the others dimmed)."""
        global _SETTINGS_TAB
        dialog = SettingsDialog(self.prefs, self)
        tabs = dialog.pages_tabs
        # Sin una página pedida, la última que se vio en esta sesión (en cualquier ventana; no se guarda)
        if not tab and 0 <= _SETTINGS_TAB < tabs.count():
            tabs.setCurrentIndex(_SETTINGS_TAB)
        for i in range(tabs.count()):
            if tab and tabs.tabText(i).replace("&", "") == tab:
                tabs.setCurrentIndex(i)
        if find:
            dialog.find.setText(find)
        # (con Aceptar y con Aplicar: los ajustes, en efecto en esta ventana)
        dialog.on_apply = self._settings_applied
        done = dialog.exec() == QDialog.DialogCode.Accepted
        _SETTINGS_TAB = tabs.currentIndex()
        if (done or dialog.applied) and dialog.language_changed:
            # (after the dialog: the windows are built again)
            QTimer.singleShot(0, self, lambda code=dialog.language.currentData(): self.change_language(code))

    def open_setting(self, *_):
        """A setting chosen in the command palette: Settings at its page, with it found."""
        act = self.sender()
        tab, name = act.data() if act is not None and isinstance(act.data(), (tuple, list)) else ("", "")
        # (después de cerrarse la paleta: el diálogo no queda debajo)
        QTimer.singleShot(0, self, lambda: self.settings_dialog(tab, name))

    def set_snap(self, on: bool):
        """Edit > Arrange > Snap while drawing: on or off, and kept."""
        self.canvas.snap = bool(on)
        self.settings.setValue("snap", bool(on))

    def ask_reset_all(self) -> bool:
        return QMessageBox.warning(
            self, tr("Reset to defaults"),
            tr("Every setting of py-pdftools goes back to how it was at first: the appearance, the documents, the "
               "annotations and the pen, the colours, the shortcuts, the categories, the performance, and the "
               "styles of the tools. The language, the recent files and the places of the documents stay. This "
               "can't be undone. Reset everything?"),
            QMessageBox.StandardButton.Reset | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Reset

    def reset_all_settings(self) -> bool:
        """Settings > Reset to defaults: every setting as it was at first, after a warning, in effect at once."""
        if not self.ask_reset_all():
            return False
        dialog = SettingsDialog(self.prefs, self)
        dialog.on_apply = self._settings_applied
        dialog.reset_all()
        done = dialog.put_in_effect()
        dialog.deleteLater()
        if done:
            self.status(tr("Every setting is as it was at first"))
        return done

    def _settings_applied(self, dialog):
        """The settings of DIALOG in effect here (OK or Apply)."""
        self.set_prefs(dialog.settings())
        if dialog.performance_changed:
            # (drawn anew: with the antialiasing chosen, and caches of the new size)
            self.canvas.clear_cache()
            self._thumbs, self._thumb_shown, self._thumb_asked, self._carried_thumbs = {}, {}, set(), {}
            self._disk_tried = set()
            self.canvas.render_timer.start()
            self.thumb_timer.start()
        self.refresh()

    def set_reading(self, name: str, ask: bool = False) -> bool:
        """The reading colours NAME (see reading.py; 'custom': asked for, if ASK, else those kept); kept for the
        next time, and the pages drawn again in them."""
        custom = self.settings.value("reading_custom", "")
        try:
            custom = tuple(int(v) for v in str(custom).split(",")) if custom else None
        except ValueError:
            custom = None
        if name == "custom" and ask:
            before = custom or (0xFFFFFF, 0x000000)
            text = colors.pick(QColor(f"#{before[0]:06x}"), self, tr("The colour of the text"))
            if not text.isValid():
                self._check_reading()
                return False
            page = colors.pick(QColor(f"#{before[1]:06x}"), self, tr("The colour of the page"))
            if not page.isValid():
                self._check_reading()
                return False
            custom = (text.rgb() & 0xFFFFFF, page.rgb() & 0xFFFFFF)
            self.settings.setValue("reading_custom", f"{custom[0]},{custom[1]}")
        reading.TINT = reading.tint_of(name, custom)
        if name == "custom" and reading.TINT is None:
            name = ""
        self.settings.setValue("reading", name)
        self._check_reading()
        self._show_states()
        if self.doc is not None:
            page = self.page
            self.canvas.clear_cache()
            self.canvas.layout()  # (the pages not yet drawn show the page colour)
            self.canvas.set_annotations(self.canvas_items(self.shown()), self.selected)
            self.show_page(page)
        return True

    def levels_dialog(self) -> bool:
        """View > Reading colours > Brightness and contrast: the sliders, in effect as they move."""
        from .levels_dialog import LevelsDialog

        accepted = LevelsDialog(self.set_levels, self).exec() == QDialog.DialogCode.Accepted
        self._show_levels()  # (a click on the entry ticked or unticked it: as the levels say again)
        return accepted

    def _show_levels(self):
        """Brightness and contrast ticked while the levels aren't the normal ones; Normal brightness, enabled
        only then."""
        changed = tuple(reading.LEVELS) != tuple(reading.NORMAL_LEVELS)
        self.a_levels.setChecked(changed)
        self.a_levels_normal.setEnabled(changed)
        self._show_states()

    def set_levels(self, levels: tuple):
        """The brightness, contrast and gamma of the view (see reading.LEVELS): kept, and every window's pages
        drawn again with them."""
        levels = (int(levels[0]), int(levels[1]), float(levels[2]))
        if levels == tuple(reading.LEVELS):
            return
        reading.LEVELS = levels
        self.settings.setValue("levels", ",".join(str(v) for v in levels))
        self._show_levels()
        for win in _WINDOWS:
            if "a_levels_normal" in win.__dict__:  # (every window: the levels are those of all)
                win._show_levels()
            if win.doc is not None:
                win.redraw_pages()

    def set_spare_pictures(self, on: bool):
        """The pictures left in their own colours (ON), or tinted with the pages; kept, and the pages drawn
        again."""
        self.settings.setValue("reading_spare", "true" if on else "false")
        reading.SPARE = on
        self.set_reading(str(self.settings.value("reading", "")))

    def redraw_pages(self):
        """The pages drawn again (the reading colours or the sharpness of the text changed)."""
        if self.doc is None:
            return
        page = self.page
        self.canvas.clear_cache()
        self._thumbs, self._thumb_shown, self._thumb_asked, self._carried_thumbs = {}, {}, set(), {}
        self._disk_tried = set()
        self.canvas.layout()
        self.canvas.set_annotations(self.canvas_items(self.shown()), self.selected)
        self.show_page(page)
        self.thumb_timer.start()

    def _check_reading(self):
        name = str(self.settings.value("reading", ""))
        for key, act in self.reading_actions.items():
            act.setChecked(key == name)

    def present(self, page: int | None = None):
        """Full screen, as a presentation, from PAGE (else the page shown): see presentation.py."""
        from .presentation import Presentation

        if self.doc is None:
            return None
        # (en pares solo con dos lado a lado: una vista de conjunto se presenta página a página)
        self.presentation = Presentation(self, self.page if page is None else page,
                                         self.canvas.spread and self.canvas.per_row == 2)
        # Al salir, la ventana muestra la página a la que se llegó.
        self.presentation.ended.connect(lambda n: self.show_page(n))
        self.presentation.start()
        return self.presentation

    def set_trim(self, on: bool, keep: bool = True):
        """The margins of the pages trimmed or not: kept for the next time (KEEP; not for a document that
        had its own: see view_state)."""
        if keep:
            self.settings.setValue("trim", "true" if on else "false")
        self.canvas.set_trim(on)

    def set_gaps(self, on: bool):
        """The gaps between the pages shown or hidden: kept for the next time."""
        self.settings.setValue("gaps", "true" if on else "false")
        page = self.page
        self.canvas.set_gaps(on)
        self.canvas.set_annotations(self.canvas_items(self.shown()), self.selected)
        self.show_page(page)

    def usual_layout(self):
        """View > Page layout > Usual layout: the pages laid out as a new document opens (upright too)."""
        self.set_view_state(self.usual_view_state())
        self.set_view_turn(0)
        self.status(tr("The usual layout: as new documents open"))

    def layout_for_new(self):
        """View > Page layout > Use this layout for new documents: the layout shown, kept as that of new ones
        (not its turn, which belongs to a document)."""
        state = self.view_state()
        s = self.settings
        s.setValue("continuous", "true" if state["continuous"] else "false")
        s.setValue("spread", "true" if state["spread"] else "false")
        s.setValue("cover", "true" if state["cover"] else "false")
        s.setValue("across", state["across"])
        s.setValue("trim", "true" if state["trim"] else "false")
        self.status(tr("New documents will open with this layout"))

    def set_view_turn(self, degrees: int):
        """View > Page layout > Upright, Turned right...: the view turned DEGREES in all (not more)."""
        if degrees % 360 != self.canvas.turn % 360:
            self.turn_view(degrees - self.canvas.turn)
        self._show_turn()

    def _show_turn(self):
        """The entry of the turn in use, ticked (Upright, Turned right, Upside down, Turned left)."""
        act = self.__dict__.get("turn_actions", {}).get(self.canvas.turn % 360)
        if act is not None and not act.isChecked():
            act.setChecked(True)  # (in its group: the one ticked before is unticked)
        self._show_states()

    def turn_view(self, degrees: int):
        """Turn the view DEGREES more (the file stays as it is); the page shown stays in view."""
        page = self.page
        self.canvas.set_turn(self.canvas.turn + degrees)
        self._show_turn()
        self.canvas.set_annotations(self.canvas_items(self.shown()), self.selected)
        self.show_page(page)
        self.status(tr("The view is turned {degrees}°", degrees=self.canvas.turn) if self.canvas.turn
                    else tr("The view is upright again"))

    def _spread_toggled(self, k: int, on: bool):
        """One of the views of pages side by side ticked (K of them) or unticked (with none left: one a row)."""
        if on:
            self.set_spread(True, across=k)
        elif not any(a.isChecked() for a in self.spread_actions.values()):
            self.set_spread(False)

    def _view_states(self) -> list:
        """The view settings on now that hide part of the document, and outlive the moment they were chosen:
        (word for the status bar, tooltip, what turns it off)."""
        states = []
        if self.__dict__.get("a_no_pictures") is not None and self.a_no_pictures.isChecked():
            states.append((tr("No pictures"), tr("The pictures are hidden: a click shows them again"),
                           lambda: self.a_no_pictures.setChecked(False)))
        if self.__dict__.get("a_show") is not None and not self.a_show.isChecked():
            states.append((tr("Annotations hidden"), tr("The annotations are hidden: a click shows them again"),
                           lambda: self.a_show.setChecked(True)))
        # (with the panel closed, its filters can't be seen)
        if self.__dict__.get("a_only_listed") is not None and self.a_only_listed.isChecked() \
                and not self.panel.isVisible():
            states.append((tr("Only those listed"), tr("Only the annotations the list lets through are on the "
                                                       "pages: a click shows them all"),
                           lambda: self.a_only_listed.setChecked(False)))
        if reading.TINT is not None:
            states.append((tr("Reading colours"), tr("The pages in reading colours: a click puts their own back"),
                           lambda: self.set_reading("")))
        if tuple(reading.LEVELS) != tuple(reading.NORMAL_LEVELS):
            states.append((tr("Brightness changed"), tr("Brightness and contrast are not the normal ones: a click "
                                                        "puts them back"),
                           lambda: self.set_levels(reading.NORMAL_LEVELS)))
        if self.canvas.turn % 360:
            states.append((tr("Turned {degrees}°", degrees=self.canvas.turn % 360),
                           tr("The view is turned: a click puts it upright"), lambda: self.set_view_turn(0)))
        return states

    def _show_states(self):
        """The words of _view_states in the status bar, beside the layout, each a button that turns its state
        off; none, nothing there."""
        box = self.__dict__.get("states_box")
        if box is None:
            if "layout_button" not in self.__dict__:
                return  # (the status bar isn't ready yet: _show_layout calls this again)
            from PySide6.QtWidgets import QHBoxLayout, QToolButton, QWidget

            box = self.states_box = QWidget()
            QHBoxLayout(box).setContentsMargins(0, 0, 0, 0)
            self.statusBar().insertPermanentWidget(0, box)
            self._state_buttons = []
        from PySide6.QtWidgets import QToolButton

        for b in self._state_buttons:
            b.deleteLater()
        self._state_buttons = []
        for word, tip, off in self._view_states():
            b = QToolButton()
            b.setAutoRaise(True)
            b.setText(word)
            b.setToolTip(tip)
            b.setAccessibleName(word)
            b.clicked.connect(lambda _=False, f=off: (f(), self._show_states()))
            box.layout().addWidget(b)
            self._state_buttons.append(b)
        box.setVisible(bool(self._state_buttons))

    def _show_layout(self):
        """The page layout in use, on a button at the right of the status bar (made the first time): how many
        pages in a row, the cover apart, right to left, page by page. A click opens the entries of
        View > Page layout that make it."""
        button = self.__dict__.get("layout_button")
        if button is None:
            from PySide6.QtWidgets import QMenu, QToolButton

            button = self.layout_button = QToolButton()
            button.setAutoRaise(True)
            button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            button.setAccessibleName(tr("Page layout"))
            button.setToolTip(tr("The page layout: click to change it (View > Page layout)"))
            # (las mismas acciones que el menú Ver: lo que se elige aquí queda tildado allí, y al revés)
            menu = QMenu(button)
            menu.setToolTipsVisible(True)
            menu.addActions([self.a_continuous, self.a_page_by_page])
            menu.addSeparator()
            menu.addActions([self.a_single, *(self.spread_actions[k] for k in sorted(self.spread_actions))])
            menu.addSeparator()
            menu.addActions([self.a_cover, self.a_rtl])
            button.setMenu(menu)
            self.statusBar().addPermanentWidget(button)
        c = self.canvas
        parts = [tr("{count} pages side by side", count=c.across) if c.spread else tr("One page a row")]
        if c.spread and c.cover:
            parts.append(tr("cover apart"))
        if c.spread and c.rtl:
            parts.append(tr("right to left"))
        if not c.continuous:
            parts.append(tr("page by page"))
        button.setText(" · ".join(parts))

    def _page_by_page_toggled(self, on: bool):
        """View > Page layout > Page by page: the opposite of Continuous scrolling. Unticked by hand while
        Continuous scrolling isn't ticked, it stays ticked (one of the two is always in use)."""
        if on:
            # (el grupo ya destildó Desplazamiento continuo, y con eso pasó a página por página)
            if self.canvas.continuous:
                self.set_continuous(False)
        elif not self.a_continuous.isChecked():
            self.a_page_by_page.blockSignals(True)
            self.a_page_by_page.setChecked(True)
            self.a_page_by_page.blockSignals(False)

    def _single_toggled(self, on: bool):
        """View > Page layout > Single-page view: one page a row. Unticked by hand while no other view is ticked,
        it stays ticked (one of the layouts is always in use)."""
        if on:
            # (la vista lado a lado que el grupo destildó ya la quitó, casi siempre)
            if self.canvas.spread:
                self.set_spread(False)
        elif not any(a.isChecked() for a in self.spread_actions.values()):
            self.a_single.blockSignals(True)
            self.a_single.setChecked(True)
            self.a_single.blockSignals(False)

    def set_no_pictures(self, hide: bool):
        """View > Page layout > Hide the pictures (kept for the next time)."""
        self.settings.setValue("no_pictures", "true" if hide else "false")
        self.canvas.set_pictures(hide)

    def set_one_width(self, on: bool):
        """View > Page layout > Pages at one width (kept for the next time)."""
        self.settings.setValue("one_width", "true" if on else "false")
        self.canvas.set_one_width(on)

    def set_rtl(self, on: bool):
        """View > Page layout > Right to left (kept for the next time)."""
        self.settings.setValue("rtl", "true" if on else "false")
        self.canvas.set_rtl(on)
        self._show_layout()

    def set_spread(self, on: bool, cover: bool | None = None, keep: bool = True, across: int | None = None):
        """Pages side by side (ON: ACROSS of them, two at first), the first alone if COVER: kept for the next
        time (KEEP; not when a document asks for it, on opening)."""
        cover = self.a_cover.isChecked() if cover is None else cover
        across = self.canvas.across if across is None else max(2, min(int(across), 6))
        if keep:
            self.settings.setValue("spread", "true" if on else "false")
            self.settings.setValue("cover", "true" if cover else "false")
            self.settings.setValue("across", across)
        for k, act in self.spread_actions.items():
            act.blockSignals(True)
            act.setChecked(on and k == across)
            act.blockSignals(False)
        # (Single-page view ticked exactly when no other is)
        self.a_single.blockSignals(True)
        self.a_single.setChecked(not on)
        self.a_single.blockSignals(False)
        self.a_cover.blockSignals(True)
        self.a_cover.setChecked(cover)
        self.a_cover.blockSignals(False)
        self.a_cover.setEnabled(on)
        self.a_rtl.setEnabled(on)
        page = self.page
        self.canvas.set_spread(on, cover, across)
        self.canvas.set_annotations(self.canvas_items(self.shown()), self.selected)
        self.show_page(page)
        self._show_layout()

    def set_continuous(self, on: bool, keep: bool = True):
        """View > Page layout > Continuous scrolling (ON) or Page by page: both entries kept in step, and the
        layout's button in the status bar."""
        for act, ticked in ((self.a_continuous, on), (self.a_page_by_page, not on)):
            act.blockSignals(True)
            act.setChecked(ticked)
            act.blockSignals(False)
        if keep:
            self.settings.setValue("continuous", "true" if on else "false")
        # The page in view is kept across the switch: set_continuous lays the pages out anew.
        page = self.page
        self.canvas.set_continuous(on)
        self.canvas.set_annotations(self.canvas_items(self.shown()), self.selected)
        self.canvas.apply_fit()
        self.show_page(page)
        self._show_layout()

    def set_thumb_size(self, height: int):
        self.thumb = QSize(round(height * 0.75), height)
        self.settings.setValue("thumb_height", height)
        self._size_thumbnails()
        # Las miniaturas hechas tienen el tamaño anterior: se descartan y se dibujan otra vez.
        self._thumbs, self._thumb_shown, self._thumb_asked, self._carried_thumbs = {}, {}, set(), {}
        self._disk_tried = set()
        if self.doc is not None:
            self._fill_pages()
            self._label_pages()

    def _size_thumbnails(self):
        self.pages.setIconSize(self.thumb)
        # Columnas: tantas como quepan en el panel (una si es estrecho); las celdas se reparten su ancho, cada
        # miniatura en medio de la suya
        cell = self.thumb.width() + 28
        room = self.pages.viewport().width()
        columns = max(1, room // cell)
        width = max(cell, room // columns)
        size = QSize(width, self.thumb.height() + 30)
        self.thumb_cell = size  # (in one column, each cell takes its own height: see CenterThumbnails)
        flow = QListView.Flow.LeftToRight if columns > 1 else QListView.Flow.TopToBottom
        if self.pages.flow() != flow:
            self.pages.setFlow(flow)
            self.pages.setWrapping(columns > 1)  # (por filas, de izquierda a derecha)
        # En filas, una rejilla igual para todas; en una columna, sin rejilla: cada celda a la altura de su dibujo
        grid = size if columns > 1 else QSize()
        self.pages.setUniformItemSizes(columns > 1)
        if self.pages.gridSize() != grid:
            self.pages.setGridSize(grid)
        self.pages.doItemsLayout()
        self.pages.setMinimumWidth(min(self.thumb.width() + 50, 140))

    # ----------------------------------------------------------------- the menu of an annotation

    def _colors_menu(self, menu: QMenu, title: str, current: str | None, choose) -> QMenu:
        """A menu of the colours of the palette (CURRENT ticked), each given to CHOOSE."""
        return colors_menu(menu, title, current, choose, swatches(), self.choose_color)

    def _categories_menu(self, menu: QMenu, chosen: list[Annotation]):
        """The categories (ticked those all CHOSEN are in), each put in or taken out of them."""
        sub = menu.addMenu(tr("Categories"))
        names = self.prefs.category_list()
        # También las categorías que tienen las anotaciones y no están en los ajustes (traídas de otro archivo).
        for a in chosen:
            names += [c for c in a.categories if c not in names]
        for name in names:
            act = sub.addAction(name, lambda n=name: self.toggle_category(n))
            act.setCheckable(True)
            act.setChecked(all(name in a.categories for a in chosen))

    def toggle_category(self, name: str):
        """Put the selected annotations in category NAME, or take them out if they all are in it."""
        # If all of them have it already, it is taken out of all; else it is put in those that lack it.
        have = all(name in self.annotations[i].categories for i in self.selected)
        annotations = list(self.annotations)
        for i in self.selected:
            cats = [c for c in annotations[i].categories if c != name] + ([] if have else [name])
            annotations[i] = dataclasses.replace(annotations[i], categories=tuple(cats))
        self.change(annotations, self.selected)

    def annotation_menu(self, index: int, where, page: int = -1, point=None):
        """The right-click menu: of the annotations selected (INDEX: the one clicked),
        or of the page (INDEX -1)."""
        if self.mode == "redact":
            self.box_menu(index, where, page, point)
            return
        self.canvas.commit_text()
        self.keep_comment()
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        if index >= 0 and self.selected:
            chosen = [self.annotations[i] for i in self.selected]
            if len(chosen) == 1:
                menu.addSection(chosen[0].name())
            else:
                menu.addSection(ntr("{count} annotation", "{count} annotations", len(chosen)))
            colors_ = {a.color for a in chosen}
            self._colors_menu(menu, tr("Colour"), colors_.pop() if len(colors_) == 1 else None,
                              lambda v: self._change_selected(color=v))
            # Cambiar el tipo solo tiene sentido entre marcas sobre texto: comparten la forma (quads).
            if all(a.kind in MARKUP for a in chosen):
                change = menu.addMenu(tr("Change to"))
                for kind in MARKUP:
                    act = change.addAction(tool_name(kind), lambda k=kind: self._change_selected(kind=k))
                    act.setEnabled(any(a.kind != kind for a in chosen))
            if self._remark_target() is not None:
                act = menu.addAction(tr("Mark other text instead…"), self.start_remark)
                act.setToolTip(tr("Select the text it is to mark: its colour, comment and replies stay"))
                act.setEnabled(self.canvas.editable)
            if len(chosen) == 1 and chosen[0].kind in MARKUP:
                text = self.marked_text(chosen[0])
                if text:
                    menu.addAction(tr("Copy the text marked"), lambda: QApplication.clipboard().setText(text))
                    act = menu.addAction(tr("Copy it as a quotation"), lambda: QApplication.clipboard().setText(
                        exchange.quotation(self.doc, chosen[0], self.path.name if self.path else "")))
                    act.setToolTip(tr("The text marked, in quotation marks, with the document and its page"))
            if len(chosen) == 1 and chosen[0].kind == "attachment" and chosen[0].data:
                menu.addAction(tr("Open the attached file"), lambda: self.open_attachment(chosen[0]))
                menu.addAction(tr("Save the attached file…"), lambda: self.save_attachment(chosen[0]))
            if len(chosen) == 1 and chosen[0].kind in TEXTUAL + ("note", "caret") and not chosen[0].locked:
                menu.addAction(tr("Write its text…"), lambda: self.canvas.edit_text(chosen[0], self.selected[0]))
            status = menu.addMenu(tr("Status"))
            for key, name in STATES.items():
                status.addAction(tr(name), lambda k=key: self._status_for_selected(k))
            self._categories_menu(menu, chosen)
            critical = menu.addMenu(tr("Textual criticism"))
            for key, name in annots.CRITICAL.items():
                act = critical.addAction(tr(name), lambda k=key: self._critical_for_selected(k))
                act.setCheckable(True)
                act.setChecked(all(a.critical and a.critical.type == key for a in chosen))
            critical.addSeparator()
            critical.addAction(tr("None"), lambda: self._critical_for_selected(""))
            # Agrupar si no son ya todas un mismo grupo; si lo son, Desagrupar.
            if len(chosen) > 1 or any(a.group for a in chosen):
                menu.addAction(self.a_group if not all(a.group == chosen[0].group != "" for a in chosen)
                               else self.a_ungroup)
            menu.addSeparator()
            menu.addAction(self.a_copy)
            menu.addAction(self.a_duplicate)
            if len({a.kind for a in chosen}) == 1:
                menu.addAction(tr("Use its style for new annotations"), lambda: self.use_style(chosen[0]))
            if len(self._movable()) > 1:
                menu.addMenu(self.m_align)
            menu.addSeparator()
            menu.addAction(tr("Flatten…"), lambda: self.flatten_dialog()).setToolTip(
                tr("Make the annotations selected part of the page (or others: the dialog asks)"))
            menu.addAction(tr("Properties…"), self.properties_dialog)
            all_locked = all(a.locked for a in chosen)
            menu.addAction(tr("Unlock") if all_locked else tr("Lock"), self.toggle_lock)
            act = menu.addAction(icon("edit-delete"), ntr("Delete the annotation", "Delete the {count} annotations",
                                                          len(chosen)), self.delete_selected)
            act.setEnabled(not all_locked)
        else:
            # Clic derecho en un hueco de la página: añadir una nota ahí, pegar o buscar la palabra señalada.
            if point is not None and self.doc is not None and 0 <= page < self.count:
                size = self.doc[page].rect
                # The note is kept inside the page, near its right and bottom edges.
                x = min(point.x(), size.width - annots.NOTE_SIZE)
                y = min(point.y(), size.height - annots.NOTE_SIZE)
                rect = (round(x, 2), round(y, 2), round(x + annots.NOTE_SIZE, 2), round(y + annots.NOTE_SIZE, 2))
                menu.addAction(icon("note"), tr("Add a note here…"),
                               lambda: self.add_drawn(self.new_annotation("note", page, rect)))
                # Los comentarios propios (Configuración > Anotaciones), como en SumatraPDF: uno, y la nota está
                comments = menu.addMenu(icon("note"), tr("Add a comment here"))
                from .prefs import snippets

                for text in snippets():
                    shown = text if len(text) <= 60 else text[:57] + "…"
                    comments.addAction(shown.replace("&", "&&"), lambda t=text: self.add_comment(page, rect, t))
                if not snippets():
                    comments.addAction(tr("Write your comments in Settings > Annotations…"),
                                       lambda: self.settings_dialog(tab=tr("Annotations")))
                if _CLIPBOARD:
                    menu.addAction(self.a_paste)
                word = self.canvas.word_at(page, point)
                if word:
                    menu.addAction(icon("edit-find"), tr("Find “{word}” and highlight it…", word=word),
                                   lambda: self.find_dialog(word))
                # (la imagen bajo el puntero, copiada o guardada; la dirección del enlace: pictures.py)
                self.add_picture_actions(menu, page, point)
                if self.can_sync():  # (SyncTeX: the line of the LaTeX source that made this place)
                    menu.addAction(tr("Go to the source (SyncTeX)"), lambda: self.go_to_source(page, point))
                menu.addSeparator()
            for tool in ("select", "highlight", "note", "freetext", "rect", "ink", "eraser"):
                menu.addAction(self.tool_actions[tool])
            # TODO: aquí se usa self.page (la página a la vista) y no PAGE, la del clic; en la vista continua pueden
            # no coincidir (select_page y a_clear_page también trabajan sobre self.page).
            here = [i for i, a in enumerate(self.annotations) if a.page == self.page]
            if here:
                menu.addSeparator()
                menu.addAction(ntr("Select the annotation of this page", "Select the {count} annotations of this "
                                   "page", len(here)), self.select_page)
                menu.addAction(self.a_clear_page)
        # (Group, Ungroup and Delete all come from the menu Edit: their state as now, and enabled again after)
        self._edit_menu()
        try:
            self.show_menu(menu, where)
        finally:
            self._edit_menu_closed()

    def add_comment(self, page: int, rect, text: str) -> None:
        """A note with TEXT (one of the user's own comments) at RECT of PAGE, as if it had been written there."""
        # (añadida sin más: add_drawn abriría el editor del texto, que aquí ya está escrito)
        self.add(dataclasses.replace(self.new_annotation("note", page, rect), contents=text))

    def _status_for_selected(self, state: str):
        """Give each selected annotation the review status STATE."""
        name = tr(STATES[state])
        annotations = list(self.annotations)
        for i in self.selected:
            a = annotations[i]
            reply = Reply(self.prefs.author_name(), tr("Status: {status}", status=name), state, annots.now())
            annotations[i] = dataclasses.replace(a, replies=a.replies + (reply,))
        self.change(annotations, self.selected)

    def show_menu(self, menu: QMenu, where):
        # A method of its own so that the tests can replace it: exec() would block them.
        menu.exec(where)

    def _edit_menu(self):
        """The Edit menu, as things are when it opens."""
        n = len(self.selected)
        self.a_delete.setText(ntr("Delete the selected annotation", "Delete the {count} selected annotations", n)
                              if n else tr("Delete"))
        here = self.doc is not None and any(a.page == self.page for a in self.annotations)
        # (with Select text, Ctrl+A takes the text of the page: annotations or not)
        self.a_select_all.setEnabled(here or (self.doc is not None and self.canvas.mode == TEXT_SELECT))
        # Lo que tomará, en el nombre: el texto con Seleccionar texto, si no las anotaciones
        self.a_select_all.setText(tr("Select all the text of this page") if self.canvas.mode == TEXT_SELECT
                                  else tr("Select all the annotations of this page"))
        self.a_select_kind.setEnabled(bool(self.selected))
        self.a_clear_page.setEnabled(here)
        self.a_lock.setText(tr("Unlock") if self.selected and all(self.annotations[i].locked for i in self.selected)
                            else tr("Lock"))
        self.m_align.setEnabled(len(self._movable()) > 1)
        # Group needs at least two annotations that are not all in one group already.
        self.a_group.setEnabled(n > 1 and len({self.annotations[i].group or i for i in self.selected}) > 1)
        self.a_ungroup.setEnabled(any(self.annotations[i].group for i in self.selected))
        self._undo_texts()

    def _edit_menu_closed(self):
        """The Edit menu (or the right-click menu, which shares Group, Ungroup and Delete all on this page)
        closed: the actions it greyed enabled again. Greyed for good, their keys did nothing afterwards (Ctrl+A
        on another page, Ctrl+G once two annotations were selected), and the command palette thought them
        unusable; each one does nothing when it has nothing to do."""
        for act in (self.a_select_all, self.a_select_kind, self.a_clear_page, self.a_group, self.a_ungroup):
            act.setEnabled(True)
        self.m_align.setEnabled(True)
        self.a_select_all.setText(tr("Select all on this page"))  # (the general name, for the command palette)
        self._document_actions(self.doc is not None)  # (without a document, grey again)

    def _undo_texts(self):
        # (qué deshace y qué rehace, en el menú y su ayuda emergente, como en Xournal++; también en los botones)
        undo, redo = self.step_text(True), self.step_text(False)
        self.a_undo.setText(tr("Undo: {what}", what=undo) if undo else tr("Undo"))
        self.a_undo.setToolTip(tr("Undo: {what}", what=undo) + f" ({len(self.undo_stack)})" if undo else tr("Undo"))
        self.a_redo.setText(tr("Redo: {what}", what=redo) if redo else tr("Redo"))
        self.a_redo.setToolTip(tr("Redo: {what}", what=redo) if redo else tr("Redo"))

    def step_text(self, back: bool) -> str:
        """What Undo (BACK) or Redo would take back or make again, in a few words ('' if nothing)."""
        from .history import describe

        stack = self.undo_stack if back else self.redo_stack
        if not stack:
            return ""
        top = stack[-1]
        if isinstance(top, DocState):  # (un cambio del documento: el mensaje que su estado guarda)
            return top.what or tr("A change of the document")
        # (el cambio que deshacer anula iba de la lista guardada a la de ahora; el que rehacer repite, al revés)
        return describe(top, self.annotations) if back else describe(self.annotations, top)

    def _show_step(self, before: list, what: str, back: bool):
        """After Undo (BACK) or Redo: what it was, said, and the annotations it brought back or changed, shown."""
        self.status(tr("Undone: {what}", what=what) if back else tr("Redone: {what}", what=what))
        if not isinstance(before, list):
            return
        olds = {id(a) for a in before}
        touched = [a for a in self.annotations if id(a) not in olds]
        if touched:
            first = min(touched, key=lambda a: (a.page, a.rect[1]))
            self.canvas.flash(first.page, first.rect)  # (traída a la vista, y señalada un momento)

    def undo(self):
        if self.twin_of is not None:  # (the history is the first's)
            self.canvas.commit_text()
            return self.twin_of.undo()
        self.canvas.commit_text()
        self.keep_comment()
        what, before = self.step_text(True), self.annotations
        if what:
            # (al final, dicho y mostrado: _show_step)
            QTimer.singleShot(0, self, lambda: self._show_step(before, what, True))
        if self.undo_stack and isinstance(self.undo_stack[-1], DocState):  # (a change of the document itself)
            state = self.undo_stack.pop()
            # Antes de volver atrás, el estado actual (archivo, anotaciones y página) se guarda para poder rehacer;
            # lleva consigo qué fue el cambio, para el panel Historial.
            self.redo_stack.append(dataclasses.replace(self._state(), what=state.what))
            self.restore(state)
        elif self.undo_stack:
            # A plain change of the annotations: the lists are swapped between the two stacks.
            self.redo_stack.append(self.annotations)
            self.annotations = self.undo_stack.pop()
            self.selected = []
            self.refresh()

    # TODO: unlike undo, redo doesn't commit the text being written on the canvas, nor keep the comment typed
    # in the panel, before it changes the state: they may be lost.
    def redo(self):
        if self.twin_of is not None:
            return self.twin_of.redo()
        what, before = self.step_text(False), self.annotations
        if what:
            QTimer.singleShot(0, self, lambda: self._show_step(before, what, False))
        if self.redo_stack and isinstance(self.redo_stack[-1], DocState):
            state = self.redo_stack.pop()
            self.undo_stack.append(dataclasses.replace(self._state(), what=state.what))
            self.restore(state)
        elif self.redo_stack:
            self.undo_stack.append(self.annotations)
            self.annotations = self.redo_stack.pop()
            self.selected = []
            self.refresh()

    # ----------------------------------------------------------------- find and highlight

    def find_dialog(self, text: str = ""):
        if self.doc is None:
            return
        if self.finder is None:
            self.finder = FindDialog(self)
            # El diálogo se crea una vez y se reutiliza: show_match hace destellar un resultado en el lienzo, y mark
            # marca los elegidos.
            self.finder.show_match.connect(lambda m: (self.remember_place(), self.canvas.flash(m.page, annots.union(m.rects))))
            self.finder.mark.connect(self.mark_matches)
        self.finder.start(text)

    def mark_matches(self, matches: list, kind: str):
        """A mark of KIND over each place of MATCHES (not twice over the same place)."""
        # Places already marked with this kind are skipped, so that running the same search twice adds nothing.
        have = {(a.page, a.quads) for a in self.annotations if a.kind == kind}
        new = []
        for m in matches:
            if (m.page, m.rects) not in have:
                have.add((m.page, m.rects))
                new.append(self.new_annotation(kind, m.page, annots.union(m.rects), quads=m.rects))
        if not new:
            self.status(tr("Those places are marked already"))
            return
        self.change(self.annotations + new, list(range(len(self.annotations), len(self.annotations) + len(new))))
        self.status(ntr("{count} place marked", "{count} places marked", len(new)))

    # ----------------------------------------------------------------- selection and the list

    def pick(self, indices: list[int], add: bool):
        self.keep_comment()
        # Solo se pueden elegir las anotaciones del modo activo.
        indices = [i for i in indices if self.owns(self.annotations[i])]
        # With ADD, each index is toggled in or out of the selection.
        if add:
            chosen = list(self.selected)
            for i in indices:
                if i in chosen:
                    chosen.remove(i)
                else:
                    chosen.append(i)
        else:
            chosen = list(indices)
        # Un miembro de un grupo arrastra a los demás; al quitarlo de la selección, sale el grupo entero.
        chosen = self._with_groups(chosen, indices if add else None)
        if chosen != self.selected:
            self.selected = chosen
            # Only the selection changed: the list and the page labels need not be built again.
            self.refresh(pages=False, table=False)
            self._select_rows()

    # ----------------------------------------------------------------- layers

    def layers_menu(self):
        """The Layers menu, as things are when it opens: each layer, to show or hide; the layer of the
        annotations made; moving the selected ones to a layer; a new layer."""
        m = self.m_layers
        m.clear()
        names = sorted(self.layers, key=str.lower)
        for name in names:
            act = m.addAction(name, lambda _=False, n=name: self.show_layer(n, not self.layers[n]))
            act.setCheckable(True)
            act.setChecked(self.layers[name])
            act.setToolTip(tr("Show or hide the annotations of this layer (saved in the document)"))
        if not names:
            m.addAction(tr("(no layers yet)")).setEnabled(False)
        m.addSeparator()
        made = m.addMenu(tr("Make new annotations in"))
        # El nombre vacío es “sin capa”.
        for name in ["", *names]:
            act = made.addAction(name or tr("No layer"), lambda _=False, n=name: setattr(self, "layer", n))
            act.setCheckable(True)
            act.setChecked(self.layer == name)
        move = m.addMenu(tr("Move the selected annotations to"))
        move.setEnabled(bool(self.selected) and self.doc is not None)
        for name in ["", *names]:
            move.addAction(name or tr("No layer"), lambda _=False, n=name: self.move_to_layer(n))
        m.addSeparator()
        m.addAction(tr("New layer…"), self.new_layer).setEnabled(self.doc is not None)

    def show_layer(self, name: str, on: bool):
        self.layers[name] = on
        # Las anotaciones ocultas no pueden seguir seleccionadas.
        if not on:
            self.selected = [i for i in self.selected if self.annotations[i].layer != name]
        self.refresh()
        self._update_title()

    def move_to_layer(self, name: str):
        chosen = set(self.selected)
        # Una capa nueva entra visible; si se mueve a una capa oculta, lo movido sale de la selección.
        if name:
            self.layers.setdefault(name, True)
        self.change([dataclasses.replace(a, layer=name) if i in chosen else a for i, a in enumerate(self.annotations)],
                    sorted(i for i in chosen if self.layers.get(name, True)))

    def new_layer(self, name: str | None = None) -> str:
        """A new layer (NAME, or asked), made the layer of new annotations, and of those selected."""
        if name is None:
            name, ok = QInputDialog.getText(self, tr("New layer"), tr("Name of the layer:"))
            if not ok:
                return ""
        name = " ".join(name.split())
        if not name:
            return ""
        self.layers.setdefault(name, True)
        self.layer = name
        if self.selected:
            self.move_to_layer(name)
        return name

    def _critical_for_selected(self, kind: str):
        """Give the annotations selected an entry of textual criticism of KIND (keeping what else
        their entries had); '': none."""
        def entry(a: Annotation):
            if not kind:
                return None
            # Changing the type keeps the rest of the entry (lemma, reading, witness...).
            return dataclasses.replace(a.critical, type=kind) if a.critical else annots.Critical(kind)

        chosen = set(self.selected)
        self.change([dataclasses.replace(a, critical=entry(a)) if i in chosen else a
                     for i, a in enumerate(self.annotations)], sorted(chosen))

    def _with_groups(self, chosen: list[int], toggled: list[int] | None = None) -> list[int]:
        """CHOSEN, with the others of their groups (those of TOGGLED that were taken out, without theirs)."""
        # Grupos de las anotaciones quitadas de la selección: sus compañeras también salen.
        dropped = {self.annotations[i].group for i in toggled or [] if i not in chosen and i < len(self.annotations)}
        groups = {self.annotations[i].group for i in chosen if i < len(self.annotations)} - {""} - dropped
        out = [i for i in chosen if i < len(self.annotations) and self.annotations[i].group not in dropped - {""}]
        return out + [i for i, a in enumerate(self.annotations) if a.group in groups and i not in out]

    def group_selected(self):
        """The annotations selected (and the others of their groups), made one group."""
        if len(self.selected) < 2:
            return
        name = uuid.uuid4().hex[:12]
        chosen = set(self.selected)
        self.change([dataclasses.replace(a, group=name) if i in chosen else a for i, a in enumerate(self.annotations)],
                    sorted(chosen))
        self.status(ntr("{count} annotation grouped", "{count} annotations grouped", len(chosen)))

    def ungroup_selected(self):
        groups = {self.annotations[i].group for i in self.selected} - {""}
        if not groups:
            return
        self.change([dataclasses.replace(a, group="") if a.group in groups else a for a in self.annotations],
                    list(self.selected))

    def select_page(self):
        if self.canvas.mode == TEXT_SELECT:  # (Ctrl+A with the tool Select text: the text of the page)
            self.canvas.select_all_text(self.page)
            return
        self.pick([i for i, a in enumerate(self.annotations) if a.page == self.page], False)

    # ----------------------------------------------------------------- the text selected (tool Select text)

    def set_caret(self, on: bool) -> bool:
        """Caret navigation (caret.py): on the first word in view, with the tool Select text."""
        if on:
            self.set_tool("selecttext")
        shown = self.canvas.set_caret(on)
        if on and not shown:
            self.a_caret.blockSignals(True)
            self.a_caret.setChecked(False)
            self.a_caret.blockSignals(False)
            self.status(tr("There is no text here for a caret (OCR can give a scanned page its text)"), error=True)
            return False
        if on:
            self.canvas.setFocus()
            self.status(tr("Arrows move the caret by word and line; Shift (or v) selects; Ctrl+C (or y) copies; "
                           "Shift+F7 ends it"))
        return shown

    def set_reading_bar(self, on: bool):
        """The reading bar shown or taken away, with the lines and the dimming it had (see readingbar.py)."""
        try:
            lines = int(self.settings.value("bar_lines", 1))
        except (TypeError, ValueError):
            lines = 1
        self.canvas.set_reading_bar(on, lines, self.a_bar_dim.isChecked())
        if on:
            self.canvas.setFocus()
            self.status(tr("Down and Up move the reading bar; Shift+Down and Shift+Up, one line more or less"))

    def set_bar_dim(self, on: bool):
        self.settings.setValue("bar_dim", "true" if on else "false")
        self.canvas.bar_dim = on
        self.canvas.draw_bar()

    def _bar_resized(self, lines: int):
        self.settings.setValue("bar_lines", lines)

    def label_of(self, n: int) -> str:
        """The label of page N (0-based), or its number if it has none."""
        labels = self.page_labels()
        return labels[n] if n < len(labels) and labels[n] else str(n + 1)

    def follow_by_letters(self) -> int:
        """The letters over the links in view (see PageCanvas.show_hints); how many there are."""
        count = self.canvas.show_hints() if self.doc is not None else 0
        if self.doc is not None:
            self.status(tr("Type the letters of a link to follow it (Escape: none)") if count
                        else tr("There is no link in view"), error=not count)
        return count

    def _text_selection_changed(self):
        if getattr(self, "_remarking", None) and self.canvas.text_sel:
            # Una marca espera su texto nuevo: se le da cuando se suelte el ratón
            if "_remark_timer" not in self.__dict__:
                self._remark_timer = QTimer(self, singleShot=True, interval=250)
                self._remark_timer.timeout.connect(self._remark_now)
            self._remark_timer.start()
            return
        self.a_copy.setEnabled(bool(self.canvas.text_sel) or bool(self.selected))
        self.a_copy_unwrapped.setEnabled(bool(self.canvas.text_sel))
        bar = self.__dict__.get("selection_bar")
        if bar is None and self.canvas.text_sel:
            from .selectionbar import SelectionBar

            # (la barra junto al texto seleccionado, hecha la primera vez que hace falta: selectionbar.py)
            bar = self.selection_bar = SelectionBar(self)
            self.canvas.verticalScrollBar().valueChanged.connect(bar.scrolled)
            self.canvas.horizontalScrollBar().valueChanged.connect(bar.scrolled)
            self.canvas.zoom_changed.connect(bar.scrolled)
        if bar is not None:
            bar.changed()

    def copy_selected_text(self, unwrapped: bool = False) -> str:
        text = self.canvas.selected_text_unwrapped() if unwrapped else self.canvas.selected_text()
        if text:
            QApplication.clipboard().setText(text)
            self.status(ntr("{count} character copied", "{count} characters copied", len(text)))
        return text

    def text_menu(self, where):
        """The menu of the text selected: copy it, mark it (highlight, underline, strike out, squiggle),
        mark it for redaction, find it, or look it up on the web (see lookup.py)."""
        menu = QMenu(self)
        menu.addAction(icon("edit-copy"), tr("Copy"), self.copy_selected_text)
        menu.addAction(self.a_copy_unwrapped)
        menu.addSeparator()
        for kind, name in (("highlight", "draw-highlight"), ("underline", "format-text-underline"),
                           ("strikeout", "format-text-strikethrough"), ("squiggly", "format-text-underline-squiggle")):
            menu.addAction(icon(name), tool_name(kind), lambda k=kind: self.mark_selected_text(k))
        # (una nota sobre el texto, reemplazarlo o insertar tras él: solo dentro de una página)
        one_page = len(self.canvas.selection_rects()) == 1 and self.canvas.editable
        for act, tool, text, method in (
                ("note", "note", tr("Highlight it with a note…"), self.note_on_selected_text),
                ("replace", "replace", tr("Replace it…"), self.replace_selected_text),
                ("caret", "caret", tr("Insert text after it…"), self.insert_after_selected_text)):
            action = menu.addAction(self.tool_actions[tool].icon(), text, method)
            action.setEnabled(one_page)
        # (con una sola marca sobre texto seleccionada: que marque este texto en lugar del suyo)
        if self._remark_target() is not None:
            action = menu.addAction(tr("Mark it with the annotation selected, instead of its text"),
                                    self.remark_with_selected_text)
            action.setEnabled(one_page)
        menu.addAction(tr("Mark for redaction"), self.redact_selected_text)
        menu.addSeparator()
        text = self.canvas.selected_text()
        short = text if len(text) <= 30 else text[:29] + "…"
        menu.addAction(icon("edit-find"), tr("Find “{text}”", text=" ".join(short.split())),
                       lambda: self.find_dialog(" ".join(text.split())))
        from . import lookup

        # (los sitios de la web donde buscarlo: Configuración > Documentos; la palabra se guarda con su oración)
        lookup.add_menu(menu, text, self, kept=lambda: self.keep_looked_up(text))
        from . import asking

        # (preguntar a un modelo de lenguaje, si se activó: asking.py)
        asking.add_menu(menu, self, text)
        self.show_menu(menu, where)

    def mark_selected_text(self, kind: str, color: str | None = None) -> bool:
        """The text selected, marked (KIND: highlight...), one mark for each page it is on; in COLOR, if given
        (else the tool's)."""
        if not self.canvas.editable:
            return False
        for page, rects in self.canvas.selection_rects().items():
            self.add_markup(page, rects, kind, color)
        self.canvas.clear_text_selection()
        return True

    def _one_page_selected(self) -> tuple[int, list[Rect]] | None:
        """The page and the lines of the text selected, if it is all on one page (and can be marked)."""
        chosen = self.canvas.selection_rects()
        if not self.canvas.editable or len(chosen) != 1:
            if len(chosen) > 1:
                self.status(tr("The text selected goes over more than one page: select it on one page"),
                            error=True)
            return None
        return next(iter(chosen.items()))

    def note_on_selected_text(self) -> bool:
        """The text selected, highlighted, and its comment to write at once (in the panel of annotations)."""
        chosen = self._one_page_selected()
        if chosen is None:
            return False
        page, rects = chosen
        self.canvas.clear_text_selection()
        self.add(self.new_annotation("highlight", page, annots.union(rects), quads=tuple(rects)))
        # (el panel, si estaba oculto, se muestra: allí se escribe el comentario)
        if not self.panel.isVisible():
            self.panel.show()
        self.comment.setFocus()
        return True

    def replace_selected_text(self) -> bool:
        """The text selected, struck out, and the text that replaces it written at its end (see replace_text)."""
        chosen = self._one_page_selected()
        if chosen is None:
            return False
        page, rects = chosen
        self.canvas.clear_text_selection()
        self.replace_text(page, rects)
        return True

    def insert_after_selected_text(self) -> bool:
        """An insert-text mark at the end of the text selected, its text to write."""
        chosen = self._one_page_selected()
        if chosen is None:
            return False
        page, rects = chosen
        self.canvas.clear_text_selection()
        self.add_drawn(self.new_annotation("caret", page, self._caret_after(page, rects)))
        return True

    def _caret_after(self, page: int, rects: list[Rect]) -> Rect:
        """The rectangle of an insert-text mark at the end of the lines RECTS of PAGE: its tip on the baseline,
        after the last letter (see canvas._caret_spot); where that can't be told, centred on the bottom edge."""
        from PySide6.QtCore import QPointF

        x0, y0, x1, y1 = rects[-1]
        w, h = annots.CARET_SIZE
        spot = self.canvas._caret_spot(page, QPointF(x1 - 0.2, (y0 + y1) / 2))
        if spot is not None:
            x, top = spot
            return round(x - w / 2, 2), round(top, 2), round(x + w / 2, 2), round(top + h, 2)
        return x1 - w / 2, y1 - h / 2, x1 + w / 2, y1 + h / 2

    def remark(self, index: int, page: int, rects: list[Rect]) -> bool:
        """The mark over text at INDEX, made to cover the lines RECTS of PAGE instead (its own page), its colour,
        comment, replies and the rest kept; the insert-text mark of a replacement goes to the new end."""
        a = self.annotations[index]
        if a.kind not in MARKUP or a.locked or not rects:
            return False
        if page != a.page:
            self.status(tr("The text selected is on another page: select it on page {page}",
                           page=self.label_of(a.page)), error=True)
            return False
        annotations = list(self.annotations)
        annotations[index] = dataclasses.replace(a, rect=annots.union(rects), quads=tuple(rects))
        if a.group and a.intent == "StrikeOutTextEdit":
            # (la marca de inserción del mismo grupo, otra vez al final de la última línea)
            for j, b in enumerate(annotations):
                if j != index and b.group == a.group and b.kind == "caret" and not b.locked:
                    annotations[j] = dataclasses.replace(b, rect=self._caret_after(page, rects))
        self.change(annotations, [index])
        return True

    def _remark_target(self) -> int | None:
        """The mark over text selected alone (not locked), whose text can be changed for the text selected; with
        the rest of its group, if it has one (the strikeout of a replacement is selected with its mark)."""
        marks = [i for i in self.selected if i < len(self.annotations) and self.annotations[i].kind in MARKUP]
        if len(marks) != 1 or self.annotations[marks[0]].locked:
            return None
        a = self.annotations[marks[0]]
        if any(i != marks[0] and (not a.group or self.annotations[i].group != a.group) for i in self.selected):
            return None
        return marks[0]

    def remark_with_selected_text(self) -> bool:
        """The text selected, marked by the mark selected instead of what it marked."""
        i = self._remark_target()
        chosen = self._one_page_selected()
        if i is None or chosen is None:
            return False
        self._remarking = None
        page, rects = chosen
        if not self.remark(i, page, rects):
            return False
        self.canvas.clear_text_selection()
        return True

    def start_remark(self):
        """From the menu of a mark over text: the next text selected (with Select text) is what it marks; then
        back to the tool of before."""
        i = self._remark_target()
        if i is None:
            return
        before = self.canvas.mode
        self.set_tool("selecttext")  # (it forgets a mark waiting: so the mark is kept after it)
        self._remarking = (self.annotations[i], before)
        self.status(tr("Select the text it is to mark; Escape leaves it as it is"))

    def _remark_now(self):
        """The text selected while a mark waits for its new text (see start_remark): once the mouse is let go."""
        waiting = getattr(self, "_remarking", None)
        if not waiting or not self.canvas.text_sel:
            return
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            self._remark_timer.start()  # (todavía se arrastra)
            return
        mark, before = waiting
        # (la misma anotación, si sigue ahí; si se borró o cambió entretanto, nada)
        index = next((i for i, a in enumerate(self.annotations) if a is mark), None)
        self._remarking = None
        chosen = self._one_page_selected()
        if index is None or chosen is None or not self.remark(index, *chosen):
            return
        self.canvas.clear_text_selection()
        if before in self.tool_actions and before != "selecttext":
            self.set_tool(before)

    def redact_selected_text(self) -> bool:
        """Boxes of redaction over the text selected."""
        if not self.canvas.editable:
            return False
        for page, rects in self.canvas.selection_rects().items():
            self.add_redact_text(page, rects)
        self.canvas.clear_text_selection()
        return True

    def select_kind(self):
        kinds = {self.annotations[i].kind for i in self.selected}
        self.pick([i for i, a in enumerate(self.annotations) if a.page == self.page and a.kind in kinds], False)

    def _table_selected(self):
        # La selección la está poniendo el programa (ver _select_rows): no hay que reaccionar.
        if self._quiet_table:
            return
        # The rows of the list map to indices of self.annotations through _rows (sorted and filtered).
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        chosen = [self._rows[r] for r in rows if r < len(self._rows)]
        if chosen == self.selected:
            return
        self.keep_comment()
        self.selected = chosen
        self.refresh(pages=False, table=False)
        # Una sola elegida en la lista: el lienzo va a ella y la hace destellar.
        if len(chosen) == 1:
            a = self.annotations[chosen[0]]
            self.canvas.flash(a.page, a.rect)

    def go_annotation(self, step: int):
        """The next (STEP 1) or previous (-1) annotation of the list, as it is sorted and filtered."""
        if not self._rows:
            return
        current = self._rows.index(self.selected[0]) if self.selected and self.selected[0] in self._rows else None
        if current is None:  # (from the page in view)
            # Without a selection, start from the page in view: forward, the first at or after it; back, the one
            # before.
            after = [r for r, i in enumerate(self._rows) if self.annotations[i].page >= self.page]
            row = (after[0] if after else 0) if step > 0 else (max(after[0] - 1, 0) if after else len(self._rows) - 1)
        else:
            # Pasada la última, se vuelve a la primera (y al revés): se dice
            row = (current + step) % len(self._rows)
            if not 0 <= current + step < len(self._rows) and len(self._rows) > 1:
                self.status(tr("From the first annotation again") if step > 0
                            else tr("From the last annotation again"))
        i = self._rows[row]
        self.keep_comment()
        self.selected = [i]
        self.refresh(pages=False, table=False)
        self._select_rows()
        self.canvas.flash(self.annotations[i].page, self.annotations[i].rect)

    def _filter_changed(self):
        self._fill_table()
        self._enable()
        # With 'Only those the list shows', the pages depend on the filters too.
        if self.a_only_listed.isChecked():
            self.refresh(table=False)

    def _passes(self, a: Annotation) -> bool:
        """Whether A is let through by the search and filters of the list (and its layer is shown)."""
        # Las de otros modos y las de capas ocultas nunca aparecen en la lista.
        if not self.owns(a) or a.layer and not self.layers.get(a.layer, True):
            return False
        kind, author, color = self.f_kind.currentData(), self.f_author.currentData(), self.f_color.currentData()
        status, tag, category = self.f_status.currentData(), self.f_tag.currentData(), self.f_category.currentData()
        if kind and a.kind != kind or author is not None and a.author != author or color and a.color != color:
            return False
        # Status filter: '-' means no status yet; any other value, that status.
        if status == "-" and a.status() or status and status != "-" and a.status() != status:
            return False
        if tag and tag not in a.tags or category and category not in a.categories:
            return False
        # TODO: el texto de cada anotación se arma y se normaliza otra vez en cada búsqueda y cada refresco; con
        # miles de anotaciones convendría guardarlo por anotación.
        words = search.fold(self.search.text().lower())[0].split()  # (accents not minded)
        if words:
            c = a.critical
            # Se busca en todo lo que el usuario ve de una anotación: comentario, autor, texto marcado, etiquetas,
            # aparato crítico, categorías y respuestas.
            text = " ".join((a.contents, a.author, a.name(), a.layer, self.marked_text(a), " ".join(a.tags),
                             " ".join((c.name(), c.lemma, c.reading, c.witness, c.location, c.source, c.rationale))
                             if c else "",
                             " ".join(a.categories), " ".join(f"{r.author} {r.contents}" for r in a.replies))).lower()
            text = search.fold(text)[0]
            return all(w in text for w in words)
        return True

    def _fill_filters(self):
        """The choices of the filters: the kinds, authors (with how many annotations each has),
        colours, statuses, tags and categories there are."""
        by_author = Counter(a.author for a in self.annotations)
        statuses = {a.status() for a in self.annotations if a.status()}
        for box, everything, values in (
                (self.f_kind, tr("All kinds"), sorted({a.kind for a in self.annotations},
                                                      key=lambda k: (KINDS + (annots.OTHER,)).index(k))),
                (self.f_author, tr("All authors"), sorted(by_author)),
                (self.f_color, tr("All colours"), sorted({a.color for a in self.annotations})),
                (self.f_status, tr("Any status"), ["-"] + [s for s in STATES if s in statuses]),
                (self.f_tag, tr("All tags"), sorted({t for a in self.annotations for t in a.tags}, key=str.lower)),
                (self.f_category, tr("All categories"), sorted({c for a in self.annotations for c in a.categories},
                                                               key=str.lower))):
            # The choice in each box is kept across the refill if it still exists; signals are blocked meanwhile.
            current = box.currentData()
            box.blockSignals(True)
            box.clear()
            # El filtro de autor usa None para “todos”, porque "" es un autor válido (anotaciones sin autor).
            box.addItem(everything, None if box is self.f_author else "")
            for value in values:
                if box is self.f_kind:
                    box.addItem(tool_name(value), value)
                elif box is self.f_author:
                    box.addItem(f"{value or tr('(no author)')} ({by_author[value]})", value)
                elif box is self.f_color:
                    box.addItem(swatch(value), color_name(value), value)
                elif box is self.f_status:
                    box.addItem(tr("No status yet") if value == "-" else tr(STATES[value]), value)
                else:
                    box.addItem(value, value)
            index = box.findData(current) if current is not None else 0
            box.setCurrentIndex(max(index, 0))
            box.blockSignals(False)

    # ----------------------------------------------------------------- showing

    def refresh(self, pages: bool = True, table: bool = True):
        """Show the annotations again, after a change."""
        if self.twins:  # (its second views show the same: twins.py)
            from .twins import follow

            for twin in list(self.twins):
                follow(twin, self)
        self.history_refresh()  # (cada cambio, deshacer y rehacer pasan por aquí; solo si el panel se ve)
        self._undo_texts()
        if table:
            self._fill_filters()
            self._fill_table()
        if pages:
            self._label_pages()
        # With the annotations hidden (View menu), the canvas doesn't let them be edited.
        self.canvas.editable = self.a_show.isChecked()
        self.canvas.set_annotations(self.canvas_items(self.shown()), self.selected)
        # Los paneles de Páginas y Censurar se rellenan cuando cambia la lista; con table=False, el de Censurar
        # solo actualiza la selección.
        if self.mode == "pages" and table:
            self.fill_pages_panel()
        if self.mode == "redact":
            if table:
                self.fill_redact_panel()
            else:
                self._select_redact_rows()
                self._show_redact_panel()
        self._show_panel()
        self._enable()
        self._update_title()
        if table:  # (los adjuntos de las páginas son anotaciones: la lista cambia con ellas)
            self.attachments_refresh()

    def shown(self) -> list[int]:
        """The annotations to show on the pages: all, none, or those the list lets through."""
        if not self.a_show.isChecked():
            return []
        if self.a_only_listed.isChecked():
            # _rows holds the annotations the list shows, in its order: sorted again for drawing.
            return sorted(self._rows)
        return [i for i, a in enumerate(self.annotations) if self.layers.get(a.layer, True)]

    def turn_page(self, step: int):
        """Next page (STEP 1) or Previous page (-1); with Settings > Documents > Keep the place on the page, at
        the same height and side of the new page as of the one left (as SumatraPDF's rememberViewOffsetOnPageTurn)."""
        if self._read_columns:  # (by columns: down the column, then the next, then the next page)
            self.column_step(step)
            return
        target = self.canvas.neighbour(self.page, step)
        old = self.canvas.pages.get(self.page)
        if not appearance.value("keep_offset") or old is None or self.doc is None:
            self.show_page(target)
            return
        # (lo que se ve, respecto de la esquina de la página dejada)
        view = self.canvas.mapToScene(self.canvas.viewport().rect().topLeft())
        offset = view - old.sceneBoundingRect().topLeft()
        self.show_page(target)
        new = self.canvas.pages.get(self.page)
        if new is None:
            return
        spot = new.sceneBoundingRect().topLeft() + offset
        # (la misma esquina de la vista sobre la nueva página)
        self.canvas.horizontalScrollBar().setValue(self.canvas.horizontalScrollBar().value()
                                                   + round((spot.x() - self.canvas.mapToScene(0, 0).x())
                                                           * self.canvas.zoom()))
        self.canvas.verticalScrollBar().setValue(self.canvas.verticalScrollBar().value()
                                                 + round((spot.y() - self.canvas.mapToScene(0, 0).y())
                                                         * self.canvas.zoom()))

    def show_page(self, page: int):
        """Bring PAGE into view."""
        if self.doc is None:
            return
        # Se acota al rango: quien llama pasa page ± 1, o números guardados sin comprobar.
        page = max(0, min(page, self.count - 1))
        # Justo después de volver a cargar el documento en el mismo sitio (véase _keep_view), la vista se queda.
        if getattr(self, "_view_kept", False) and page == self.page:
            self._view_kept = False
        else:
            self.canvas.go_to(page)
        self._page_shown(page)

    def _thumb_row_changed(self, row: int):
        """A thumbnail made the current one: go to its page, unless it was chosen with Ctrl or Shift (then it
        joins the pages chosen, and the page shown stays)."""
        held = QApplication.keyboardModifiers() & (Qt.KeyboardModifier.ControlModifier
                                                   | Qt.KeyboardModifier.ShiftModifier)
        if row >= 0 and not held:
            self.show_page(row)

    def _thumbs_selection_changed(self):
        """The pages chosen in the thumbnails are those of Foliate's list too (see selected_pages)."""
        if getattr(self, "_syncing_selection", False):
            return
        self._syncing_selection = True
        try:
            rows = {i.row() for i in self.pages.selectedIndexes()}
            pl = self.page_list
            pl.blockSignals(True)
            for n in range(pl.count()):
                pl.item(n).setSelected(n in rows)
            pl.blockSignals(False)
            self._update_page_actions()
            self.ocr_refresh()
            # (cuáles están elegidas, si son varias: “Páginas 1-3, 7 elegidas, de 120”, como PDF Arranger)
            if len(rows) > 1:
                from ..core.docinfo import page_ranges

                self.status(tr("Pages {pages} chosen, of {count}", pages=page_ranges([r + 1 for r in sorted(rows)]),
                               count=self.count))
        finally:
            self._syncing_selection = False

    def thumbs_menu(self, pos):
        """The menu of the pages chosen in the thumbnails (in any mode): a page right-clicked outside them
        becomes the one chosen."""
        item = self.pages.itemAt(pos)
        if item is None or self.doc is None:
            return
        if not item.isSelected():
            self.pages.blockSignals(True)
            self.pages.clearSelection()
            item.setSelected(True)
            self.pages.blockSignals(False)
            self._thumbs_selection_changed()
        menu = self.page_menu()
        if menu is not None:
            self.show_menu(menu, self.pages.viewport().mapToGlobal(pos))

    def page_menu(self, keys: bool = True) -> QMenu | None:
        """What can be done with the pages chosen (in the thumbnails; else the page shown): the menu of the
        thumbnails, and of Edit > Pages. KEYS: with the keys shown (not in Edit, where Ctrl+A is Select all)."""
        menu = self.build_pages_menu()
        if menu is None:
            return None
        pages = self.selected_pages()
        menu.addSeparator()
        # Copiar y pegar páginas entre documentos (también Ctrl+C y Ctrl+V en las miniaturas)
        menu.addAction(ntr("Copy the page", "Copy the {count} pages", len(pages)), lambda: self.copy_pages(pages))
        paste = menu.addAction(tr("Paste the pages copied after these"), self.paste_pages)
        paste.setEnabled(self.pages_on_clipboard() is not None)
        # Partir el documento antes de estas páginas (cada una empieza un archivo), como en PDFCraft
        cuts = [p for p in pages if p > 1]
        split = menu.addAction(tr("Split the document before these pages…") if len(pages) > 1
                               else tr("Split the document before this page…"), lambda: self.split_dialog(pages))
        split.setEnabled(bool(cuts))
        menu.addAction(self.a_sorter)  # (las páginas en grande, para ordenarlas de una vez)
        every = menu.addAction(tr("Select all the pages"), self.select_all_pages)
        if keys:
            every.setShortcut(QKeySequence.StandardKey.SelectAll)  # (que se vea: la tecla la toma la lista)
        every.setEnabled(len(pages) < self.count)
        # Elegir por lo que tienen (core/pagepick.py): luego se borran con Supr, se extraen...
        pick = menu.addMenu(tr("Choose the pages"))
        for kind, text in (("blank", tr("Blank")), ("pictures", tr("With pictures")), ("no_text", tr("Without text")),
                           ("landscape", tr("Landscape")), ("word", tr("Containing a word…"))):
            pick.addAction(text, lambda k=kind: self.choose_pages(k))
        # Por su número, como en PDF Arranger: impares, pares, las demás, o una lista escrita
        pick.addSeparator()
        pick.addAction(tr("Odd pages"), lambda: self.choose_by_number("odd"))
        pick.addAction(tr("Even pages"), lambda: self.choose_by_number("even"))
        pick.addAction(tr("The others (the choice inverted)"), lambda: self.choose_by_number("invert"))
        pick.addAction(tr("By number…"), lambda: self.choose_by_number())
        a = menu.addAction(tr("Recognise the text of these pages (OCR)…") if len(pages) > 1
                           else tr("Recognise the text of this page (OCR)…"),
                           lambda: self.recognise_dialog(chosen=True))
        # (en cualquier modo: no se mira la acción del modo OCR, que se desactiva mientras otro modo está activo)
        from ..annotate import ocr

        a.setEnabled(self.path is not None and ocr.available())
        return menu

    def _fill_page_ops(self):
        """Edit > Pages, filled as it opens: the thumbnails' menu, for the pages chosen (or the page shown)."""
        m = self.m_page_ops
        m.clear()
        source = self.page_menu(keys=False)
        self._page_ops_source = source  # (its actions belong to it: kept alive while they are shown here)
        if source is None:
            m.addAction(tr("No document")).setEnabled(False)
            return
        for act in source.actions():
            m.addAction(act)

    def choose_pages(self, kind: str, word: str | None = None) -> list[int]:
        """The pages of KIND chosen in the thumbnails (see core/pagepick.py); for 'word', WORD (else asked for)."""
        from ..core import pagepick

        if self.doc is None:
            return []
        if kind == "word" and word is None:
            word, ok = QInputDialog.getText(self, tr("Choose the pages"), tr("The pages that contain:"))
            if not ok or not word.strip():
                return []
        found = pagepick.pick(self.doc, kind, word or "")
        self._choose_rows(found)
        self.status(ntr("{count} page chosen", "{count} pages chosen", len(found)))
        return found

    def choose_by_number(self, spec: str | None = None) -> list[int]:
        """Pages chosen in the thumbnails by number: 'odd', 'even', 'invert' (those not chosen now), or a list such
        as '1-10, 15, last' where '!' leaves pages out ('1-20, !5-7'); asked for if SPEC is None."""
        from ..core.pagesel import PageError, parse_pages

        if self.doc is None:
            return []
        if spec is None:
            spec, ok = QInputDialog.getText(self, tr("Choose the pages"), tr(
                "The pages to choose (1-10, 15, last; ! leaves some out: 1-20, !5-7; odd, even):"))
            if not ok or not spec.strip():
                return []
        if spec == "invert":
            now = {i.row() for i in self.pages.selectedIndexes()}
            found = [n for n in range(self.count) if n not in now]
        else:
            parts = [p.strip() for p in spec.split(",") if p.strip()]
            keep = ", ".join(p for p in parts if not p.startswith("!"))
            drop = ", ".join(p[1:] for p in parts if p.startswith("!"))
            try:
                chosen = set(parse_pages(keep, self.count)) if keep else set(range(self.count))
                chosen -= set(parse_pages(drop, self.count)) if drop else set()
            except PageError as e:
                self.status(str(e), error=True)
                return []
            found = sorted(chosen)
        self._choose_rows(found)  # (the status bar says which: _thumbs_selection_changed)
        if len(found) < 2:
            self.status(ntr("{count} page chosen", "{count} pages chosen", len(found)))
        return found

    def _choose_rows(self, rows: list[int]):
        """Pages ROWS (0-based) chosen in the thumbnails, the first in view, the focus there (Delete deletes them)."""
        self.pages.blockSignals(True)
        self.pages.clearSelection()
        for n in rows:
            item = self.pages.item(n)
            if item is not None:
                item.setSelected(True)
        self.pages.blockSignals(False)
        self._thumbs_selection_changed()
        if rows and self.pages.item(rows[0]) is not None:
            self.pages.scrollToItem(self.pages.item(rows[0]))
            self.pages.setFocus()  # (así Supr las borra enseguida)

    def select_all_pages(self):
        """Every page chosen in the thumbnails (and in Foliate's list, which follows them)."""
        self.pages.selectAll()

    def focus_page_box(self) -> bool:
        """View > Go to > Go to page: the keyboard in the box of the page (of a toolbar shown); without one, a
        small dialog asks for the page. Whether a page was asked for."""
        if self.doc is None:
            return False
        box = next((b for b in self.a_page_number.boxes() if b.isVisible()), None)
        if box is not None:
            box.setFocus(Qt.FocusReason.ShortcutFocusReason)
            return True
        text, ok = QInputDialog.getText(self, tr("Go to page"),
                                        tr("A page, a label, +5 or -5, 40 %, or a word of a bookmark:"))
        if ok and text.strip():
            self.go_to_typed(text)
        return ok

    def go_to_typed(self, typed: str) -> bool:
        """Go to the page TYPED names: the page shown, if it is its label; else a page with that label (any
        case; Enter again goes to the next one with it); else '(3)', the third page; else a page number."""
        text = typed.strip()
        if self.doc is None or not text:
            return False
        found = self.page_labels()
        if self.page < len(found) and (found[self.page] or str(self.page + 1)) == text:
            return True
        same = [n for n, label in enumerate(found) if label and label.casefold() == text.casefold()]
        if same:
            after = [n for n in same if n > self.page]
            self.go_place((after or same)[0])
            return True
        digits = text[1:-1] if text.startswith("(") and text.endswith(")") else text
        if digits.isdigit() and 1 <= int(digits) <= self.count:
            self.go_place(int(digits) - 1)
            return True
        # +5 y -5: tantas páginas desde la que se ve; 40 %: esa parte del documento (como en KOReader)
        compact = text.replace(" ", "")
        if compact[:1] in "+-" and compact[1:].isdigit():
            self.go_place(max(0, min(self.count - 1, self.page + int(compact))))
            return True
        if compact.endswith("%") and compact[:-1].replace(".", "", 1).isdigit():
            share = min(100.0, float(compact[:-1]))
            self.go_place(min(self.count - 1, int(self.count * share / 100)))
            return True
        # Una palabra que no es una página: el primer marcador cuyo título la contiene (como en Evince)
        try:
            toc = self.doc.get_toc()
        except (RuntimeError, ValueError):
            toc = []
        hit = next((e for e in toc if e[1].strip().casefold() == text.casefold()), None) or \
            next((e for e in toc if text.casefold() in e[1].casefold()), None)
        if hit is not None and hit[2] >= 1:
            self.go_place(hit[2] - 1)
            return True
        self.status(tr("No page is labelled {label}, and no bookmark has it", label=text), error=True)
        self._page_shown(self.page)
        return False

    def _where(self, page: int) -> str:
        """Where PAGE is, in a few words: its chapter, its number of how many, how far into the document."""
        if self.doc is None or not self.count:
            return ""
        from .finder import chapter_of

        toc = self.__dict__.get("_where_toc")
        if toc is None or self.__dict__.get("_where_doc") is not self.doc:
            try:
                toc = self.doc.get_toc()
            except (RuntimeError, ValueError):
                toc = []
            self._where_toc, self._where_doc = toc, self.doc
        found = chapter_of(toc, page, self.count)
        text = tr("page {page} of {count} ({percent} %)", page=page + 1, count=self.count,
                  percent=round(100 * (page + 1) / self.count))
        return f"{found[0]} · {text}" if found else text

    def _page_shown(self, page: int):
        """PAGE is the one in view now (turned to, or scrolled to)."""
        self.page = page
        # Dónde se está, siempre a la vista en la barra de estado (como Sioyek y SumatraPDF)
        if self.__dict__.get("where_label") is None:
            from PySide6.QtWidgets import QLabel

            self.where_label = QLabel()
            self.where_label.setAccessibleName(tr("Where you are"))
            self.statusBar().addPermanentWidget(self.where_label)
        self.where_label.setText(self._where(page))
        found = self.page_labels() if self.doc is not None else []
        label = found[page] if page < len(found) else ""
        # La casilla muestra la etiqueta (o el número, sin etiqueta); junto a ella, cuántas páginas hay, con los
        # detalles de la página (tamaño, orientación) como consejo.
        self.a_page_number.show_page(label or str(page + 1), self.count,
                                     self.page_details(page) if self.doc is not None else "")
        self.pages.blockSignals(True)
        if len(self.pages.selectedIndexes()) > 1:
            # (several pages chosen: they stay chosen, and only the current one follows the page shown)
            self.pages.selectionModel().setCurrentIndex(self.pages.model().index(page, 0),
                                                        QItemSelectionModel.SelectionFlag.NoUpdate)
        else:
            self.pages.setCurrentRow(page)
        self.pages.blockSignals(False)
        self._show_panel()
        self.ocr_refresh()
        self._outline_mark(page)
        # (solo lo que depende de la página: _enable entera, 126 acciones, corría a cada página al desplazarse)
        has = self.doc is not None
        self.a_prev.setEnabled(has and self.page > 0)
        self.a_next.setEnabled(has and self.page < self.count - 1)
        # _page_shown may run while the window is being built, before the modes (and the mode Pages) exist.
        if hasattr(self, "modes"):
            self.pages_page_shown()

    def zoom_step(self, by: int):
        """Zoom in (BY 1) or out (-1): to the next value of the zoom box's list (ZOOMS), past the zoom now; beyond
        its ends, by a quarter. Ctrl and the wheel still zoom by any amount."""
        now = self.canvas.zoom() * 100
        if by > 0:
            bigger = [z for z in ZOOMS if z > now * 1.01]
            target = bigger[0] if bigger else now * 1.25
        else:
            smaller = [z for z in ZOOMS if z < now / 1.01]
            target = smaller[-1] if smaller else now / 1.25
        self.canvas.zoom_by(target / now)

    def _show_zoom(self, z: float):
        """The zoom in its box (not while it is being typed): the name of the fit while one holds, as Okular's
        (the window resized, the page is fitted again), else the percentage; the fit ticked in the menu."""
        fit = getattr(self.canvas, "fit", "")
        names = {"page": tr("Fit page"), "width": tr("Fit width"), "height": tr("Fit height"),
                 "visible": tr("Fit visible content")}
        if not self.zoom_label.lineEdit().hasFocus():
            self.zoom_label.setEditText(names.get(fit) or f"{z * 100:.0f} %")
        # (el porcentaje, también con un ajuste: en la ayuda emergente)
        self.zoom_label.setToolTip(tr("The zoom: type a percentage and press Enter, or choose") + f" ({z * 100:.0f} %)")
        for key, act in getattr(self, "fit_actions", {}).items():
            act.setChecked(key == fit)
        # (Actual size, ticked while the zoom is its, without a fit)
        if "a_actual" in self.__dict__:
            self.a_actual.setChecked(not fit and abs(z - self.canvas.logicalDpiX() / 72) < 0.001)

    def _choose_zoom(self, value):
        """A fit ('page', 'width'...), 'actual', a factor, or a percentage typed ('150', '150 %')."""
        if value in ("page", "width", "height", "visible"):
            self._fit(value)
        elif value == "actual":
            self.canvas.actual_size()
        elif isinstance(value, float):
            self.canvas.set_zoom(value)
        elif str(value).strip() in (names := {tr("Fit page"): "page", tr("Fit width"): "width",
                                               tr("Fit height"): "height", tr("Fit visible content"): "visible"}):
            self._fit(names[str(value).strip()])  # (the box shows the fit's name: Enter keeps it)
        else:
            text = str(value).replace("%", "").replace(",", ".").strip()
            try:
                self.canvas.set_zoom(float(text) / 100)
            except ValueError:
                self.status(tr("{text} is not a zoom: type a percentage, such as 150", text=value), error=True)
        self.zoom_label.lineEdit().clearFocus()
        self.canvas.setFocus()
        self._show_zoom(self.canvas.zoom())

    def _fit(self, how: str):
        if self._read_columns:  # (otro ajuste: se deja de leer por columnas)
            self._read_columns, self._column = False, None
            self.a_read_columns.blockSignals(True)
            self.a_read_columns.setChecked(False)
            self.a_read_columns.blockSignals(False)
        self.canvas.fit = how
        self.canvas.apply_fit()

    def _fill_pages(self):
        # Sin señales mientras se rehace la lista: su fila actual cambia al vaciarla y llenarla, y la ventana lo
        # tomaría por un clic en una miniatura, yendo a otra página (tras un cambio del documento, de la página 40
        # a la 19). Al final, la fila actual es la página mostrada, como la deja show_page.
        self.pages.blockSignals(True)
        try:
            self.pages.clear()
            # Iconos transparentes del tamaño final, para que la lista no cambie de alto cuando lleguen las miniaturas.
            blank = QPixmap(self.thumb)
            blank.fill(QColor(0, 0, 0, 0))
            self._blank_icon = QIcon(blank)  # (also for a thumbnail forgotten: see _forget_far_thumbnails)
            for n in range(self.count):
                item = QListWidgetItem(self._blank_icon, str(n + 1))
                item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
                self.pages.addItem(item)
            if 0 <= self.page < self.count:
                self.pages.setCurrentRow(self.page)
        finally:
            self.pages.blockSignals(False)
        self.thumb_timer.start()

    def refresh_captions(self):
        """The captions of the thumbnails as the labels are now (see _label_pages)."""
        self._label_pages()

    def _thumb_scale(self, page) -> float:
        """The scale PAGE is drawn at for its thumbnail: the size of the thumbnails, in pixels of the screen (twice
        as many at a scale of 2: drawn at the logical size, Qt doubled them, blurred)."""
        ratio = max(1.0, self.pages.devicePixelRatioF())
        return ratio * min(self.thumb.width() / page.rect.width, self.thumb.height() / page.rect.height)

    def _thumbs_for_start(self):
        """The thumbnails hidden, if the start screen is still shown (see show_start)."""
        try:
            if not self.start.isHidden():
                self.thumbs_box.setVisible(False)
        except RuntimeError:  # (the window was closed meanwhile)
            pass

    def show_thumbnails(self, on: bool):
        """Show or hide the thumbnails of the pages (View menu)."""
        # (not over the start screen: there are no pages then)
        start = self.__dict__.get("start")
        self.thumbs_box.setVisible(on and (start is None or start.isHidden()))
        if on:  # (the panel, closed by dragging its border: F7 opens it again)
            self.splitter.unfold()
        if self.a_thumbs.isChecked() != on:
            self.a_thumbs.setChecked(on)
        if on and self.doc is not None:
            self.thumb_timer.start()

    def _thumb_rows(self) -> list[int]:
        """The pages whose thumbnails are wanted now: those in view, then a screenful below and above."""
        if not self.count:
            return []
        top = max(self.pages.indexAt(QPoint(10, 10)).row(), 0)
        bottom = self.pages.indexAt(QPoint(10, self.pages.viewport().height() - 10)).row()
        if bottom < top:  # (the list is taller than its rows, or not laid out yet)
            bottom = min(self.count - 1, top + 20)
        if ALL_THUMBS:  # (those in view first, then all the others, nearest first)
            rest = sorted(set(range(self.count)) - set(range(top, bottom + 1)), key=lambda n: abs(n - top))
            return [*range(top, bottom + 1), *rest]
        span = bottom - top + 1
        return [*range(top, bottom + 1), *range(bottom + 1, min(self.count, bottom + 1 + span)),
                *range(top - 1, max(-1, top - 1 - span), -1)]

    def _forget_far_thumbnails(self, rows: list[int]):
        """Keep at most MAX_THUMBS thumbnails: those farthest from ROWS (the ones wanted) are forgotten."""
        if len(self._thumbs) <= MAX_THUMBS:
            return
        middle, wanted = rows[0] if rows else 0, set(rows)
        far = sorted((n for n in self._thumbs if n not in wanted), key=lambda n: -abs(n - middle))
        for n in far[:len(self._thumbs) - MAX_THUMBS]:
            del self._thumbs[n]
            self._thumb_shown.pop(n, None)
            if n < self.pages.count():
                self.pages.item(n).setIcon(self._blank_icon)

    def _draw_thumbnails(self):
        """Make the thumbnails near those in view (see _thumb_rows), the visible ones first: in the other
        processes, all at once, once the pages in view are drawn; or here, one at each turn of the event
        loop, so that the window answers between them."""
        if self.doc is None or self.thumbs_box.isHidden():  # (hidden: drawn when they are shown again)
            self.thumb_timer.stop()
            return
        remote = renderer()
        remote = remote if self.canvas.source is not None and remote.available() else None
        # Primero las páginas: mientras se piden y se dibujan las que se ven, las miniaturas esperan.
        if self.canvas.render_timer.isActive():
            self.thumb_timer.stop()
            self.canvas.after_asking(self.thumb_timer.start)
            return
        if (remote is not None and remote.busy("view")) or self.canvas._here:
            self.thumb_timer.start(50)
            return
        rows = self._thumb_rows()
        self._forget_far_thumbnails(rows)
        missing = [n for n in rows if n not in self._thumbs]
        if self._carried_thumbs:  # (those of pages a change didn't touch, from before it: see _close_doc)
            for n in list(missing):
                image = self._carried_thumbs.get(self.canvas.page_print(n))
                if image is not None:
                    self._thumbs[n] = image
                    self._thumb(n)
                    missing.remove(n)
        if DISK_THUMBS:  # (those kept on disk, from another time: a few at each turn, the window answers meanwhile)
            end = time.monotonic() + DISK_SLICE
            for n in list(missing):
                if n in self._disk_tried:
                    continue
                if time.monotonic() > end:
                    self.thumb_timer.start(0)
                    return
                self._disk_tried.add(n)
                image = self._disk_thumb(n)
                if image is not None:
                    self._thumbs[n] = image
                    self._thumb(n)
                    missing.remove(n)
        if remote is not None:
            wanted = set(rows)
            # Las que ya no se ven dejan la cola; las que se están haciendo llegan igual.
            remote.drop("thumbs", keep=lambda path, number: number in wanted)
            self._thumb_asked &= wanted
            source = self.canvas.source
            for n in missing:
                if n in self._thumb_asked:
                    continue
                self._thumb_asked.add(n)
                page = self.doc[n]
                scale = self._thumb_scale(page)
                remote.request("thumbs", source, n, round(scale, 4),
                               lambda image, n=n, scale=scale: self._thumb_arrived(source, n, scale, image),
                               backend=self.canvas.backend, prints=not self.canvas._has_print(n))
            # (each one that arrives starts the timer again, for those still missing)
            self.thumb_timer.stop()
            return
        if not missing:
            self.thumb_timer.stop()
            return
        n = missing[0]
        page = self.doc[n]
        scale = self._thumb_scale(page)
        self.thumb_timer.setInterval(0)
        self._thumbs[n] = page_image(page, scale, backend=self.canvas.backend)
        self._keep_thumb(n)
        self._thumb(n)

    def _disk_drawing(self) -> tuple:
        """What a thumbnail on disk must have been made with to be used: the size of the thumbnails, the
        antialiasing, and the engine that drew it."""
        from . import performance

        # (MuPDF's, as they were before there were other engines: those already on disk still serve)
        backend = self.canvas.backend
        drawing = performance.ANTIALIAS if backend == "mupdf" else (performance.ANTIALIAS, backend)
        if self.layer_overrides:  # (con capas cambiadas en el panel, sus miniaturas son otras)
            drawing = (drawing, self.layer_overrides)
        ratio = max(1.0, self.pages.devicePixelRatioF())
        return (round(self.thumb.width() * ratio), round(self.thumb.height() * ratio)), drawing

    def _disk_thumb(self, n: int) -> QImage | None:
        """The thumbnail of page N kept on disk (see core/thumbcache.py), if there is one."""
        from ..core import thumbcache

        fingerprint = self.canvas.page_print(n)
        if fingerprint is None:
            return None
        size, drawing = self._disk_drawing()
        found = thumbcache.load(fingerprint, size, drawing)
        if found is None:
            return None
        width, height, rgb = found
        return QImage(rgb, width, height, width * 3, QImage.Format.Format_RGB888).copy()

    def _keep_thumb(self, n: int):
        """Keep the thumbnail of page N on disk too, if the settings say so."""
        image = self._thumbs.get(n)
        if not DISK_THUMBS or image is None or image.format() != QImage.Format.Format_RGB888:
            return
        from ..core import thumbcache

        fingerprint = self.canvas.page_print(n)
        if fingerprint is None:
            return
        width, height, line = image.width(), image.height(), image.bytesPerLine()
        data = bytes(image.constBits())[:line * height]
        # (las filas de una QImage pueden traer relleno al final: se quita)
        rgb = data if line == width * 3 else b"".join(data[r * line:r * line + width * 3] for r in range(height))
        size, drawing = self._disk_drawing()
        thumbcache.save(fingerprint, size, drawing, width, height, rgb)

    def _thumb_arrived(self, source, n: int, scale: float, image):
        from .renderer import Skipped, skipped_image

        self._thumb_asked.discard(n)
        if self.doc is None or source != self.canvas.source:
            return  # (of a document no longer open)
        skipped = isinstance(image, Skipped)
        if skipped:  # (a page skipped: grey, without words, at the thumbnail's size)
            r = self.doc[n].rect
            image = skipped_image(round(r.width * scale), round(r.height * scale), image, words=False)
        # Si el otro proceso no pudo, la miniatura se hace aquí.
        self._thumbs[n] = image if image is not None else page_image(self.doc[n], scale, backend=self.canvas.backend)
        if not skipped:  # (a grey stand-in is never kept on disk)
            self._keep_thumb(n)
        self._thumb(n)
        self.thumb_timer.start()

    def _thumb(self, n: int):
        """The thumbnail of page N, with its annotations (drawn again only if they changed)."""
        image = self._thumbs.get(n)
        if image is None or n >= self.pages.count():
            return
        self.canvas.want_print(n)  # (so that a change finds it worked out: see _close_doc)
        shown = tuple(self._by_page[n]) if n < len(self._by_page) else ()
        # The annotations shown on it are those of last time: no need to paint it again.
        if self._thumb_shown.get(n) == shown:
            return
        self._thumb_shown[n] = shown
        # (del tamaño del dibujo, sin relleno: la celda se ajusta a él, y el hueco entre miniaturas es siempre igual)
        pixmap = QPixmap(image.size())
        pixmap.fill(QColor(0, 0, 0, 0))
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x, y = 0, 0
        p.drawImage(x, y, image)
        p.save()
        p.translate(x, y)
        # The annotations are in PDF points: scaled to the size of the picture.
        scale = image.width() / self.doc[n].rect.width
        p.scale(scale, scale)
        for a in shown:
            paint(p, a, thumbnail=True)
        p.restore()
        p.setPen(QPen(QColor(128, 128, 128)))
        p.drawRect(x, y, image.width() - 1, image.height() - 1)
        p.end()
        # Painted in its own pixels; shown at the logical size of a thumbnail (the ratio taken from the picture,
        # which may come from before the window went to another screen)
        rect = self.doc[n].rect
        logical = min(self.thumb.width() / rect.width, self.thumb.height() / rect.height) * rect.width
        pixmap.setDevicePixelRatio(max(1.0, round(image.width() / max(logical, 1), 1)))
        self.pages.item(n).setIcon(QIcon(pixmap))

    def _label_pages(self):
        if self.doc is None:
            return
        self._by_page = [[] for _ in range(self.count)]
        shown = set(self.shown())
        # Solo las anotaciones visibles y del modo cuentan para el número junto a la miniatura.
        for i, a in enumerate(self.annotations):
            if 0 <= a.page < self.count and i in shown and self.owns(a):
                self._by_page[a.page].append(a)
        # En todos los modos, cada página con su etiqueta, o con su número si no la tiene (nunca las dos cosas);
        # y cuántas anotaciones tiene.
        try:
            shown_labels = self.page_labels()
        except Exception:  # (unas etiquetas que no se pueden leer no impiden mostrar las páginas)
            shown_labels = []
        for n in range(min(self.count, self.pages.count())):
            item = self.pages.item(n)
            count = len(self._by_page[n])
            label = shown_labels[n] if n < len(shown_labels) else ""
            text = label or str(n + 1)
            if count:
                text += f"  ● {count}"
            # setText solo si cambia: cada llamada vuelve a pintar el elemento.
            if item.text() != text:
                item.setText(text)
            self._thumb(n)

    def marked_text(self, a: Annotation) -> str:
        """The text under a highlight (or another markup), kept once found."""
        if a.kind not in MARKUP:
            return ""
        key = (a.page, a.quads)
        if key not in self._marked and self.doc is not None and 0 <= a.page < self.count:
            if a.page not in self._words:  # (the words of a page, read once)
                self._words[a.page] = annots.page_text(self.doc[a.page])
            letters = self.__dict__.setdefault("_page_letters", {})

            def page_letters():  # (las letras, solo si una marca corta una palabra; también una vez)
                if a.page not in letters:
                    letters[a.page] = annots.page_letters(self.doc[a.page])
                return letters[a.page]

            self._marked[key] = annots.text_in(self._words[a.page], a.quads, page_letters)
        return self._marked.get(key, "")

    def _fill_table(self):
        sort = self.sort.currentData()
        # Las claves de orden; casi todas desempatan por la página.
        keys = {
            "page": lambda i: (self.annotations[i].page, self.annotations[i].rect[1], self.annotations[i].rect[0]),
            "changed": lambda i: (self._age(self.annotations[i]), self.annotations[i].page),
            "kind": lambda i: ((KINDS + (annots.OTHER,)).index(self.annotations[i].kind), self.annotations[i].page),
            "author": lambda i: (self.annotations[i].author.lower(), self.annotations[i].page),
            "status": lambda i: (list(STATES).index(self.annotations[i].status()) if self.annotations[i].status()
                                 else -1, self.annotations[i].page),
        }
        order = sorted((i for i, a in enumerate(self.annotations) if self._passes(a)), key=keys.get(sort, keys["page"]))
        self._rows = order
        # Resetting the model clears its selection, which must not reach _table_selected.
        self._quiet_table = True
        self.model.set_rows(order)
        self._quiet_table = False
        self.listing.listed.setText(tr("{shown} of {count}", shown=len(order), count=len(self.annotations))
                                    if len(order) != len(self.annotations) else
                                    ntr("{count} annotation", "{count} annotations", len(order)))
        if not hasattr(self, "annots_empty"):
            from .emptyhint import EmptyHint

            # (un documento sin anotaciones: cómo hacer la primera, en lugar de una tabla vacía)
            self.annots_empty = EmptyHint(self.listing.table, "", lambda: self.doc is not None and not self.annotations)
        # (las teclas de ahora: pueden cambiarse en Configuración > Atajos)
        keys = {k: self.prefs.shortcut(k) or "—" for k in ("highlight", "note", "rect")}
        self.annots_empty.label.setText(tr(
            "No annotations yet. Choose a tool of Annotate ({highlight} highlights, {note} puts a note, {rect} draws "
            "a rectangle) and use it on the page; they are listed here.", **keys))
        self.annots_empty.check()
        self._select_rows()

    @staticmethod
    def _age(a: Annotation) -> float:
        """For sorting the last changed first (those never saved, before all)."""
        when = annots.date_value(a.modified or a.created)
        # Las nunca guardadas (sin fecha) van primero: -inf.
        return -when.timestamp() if when else float("-inf")

    def _select_rows(self):
        """Select in the list the rows of the annotations selected, all at once."""
        chosen = set(self.selected)
        model = self.model
        last = model.columnCount() - 1
        selection = QItemSelection()
        start = None
        rows = []
        # Un None al final cierra la última racha de filas seleccionadas.
        for row, i in enumerate(self._rows + [None]):
            if i is not None and i in chosen:
                rows.append(row)
                if start is None:
                    start = row
            elif start is not None:  # (a run of selected rows ends: one range for all of it)
                selection.select(model.index(start, 0), model.index(row - 1, last))
                start = None
        self._quiet_table = True
        self.table.selectionModel().select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self._quiet_table = False
        # Con una sola fila elegida, la lista se desplaza hasta ella.
        if len(rows) == 1:
            self.table.scrollTo(model.index(rows[0], 0))

    def _show_panel(self):
        """The colour, comment, tags, replies and status of the annotation selected (or the colour of new
        ones of the tool)."""
        chosen = [self.annotations[i] for i in self.selected if i < len(self.annotations)]
        p = self.listing
        if chosen:
            if len(chosen) == 1:
                title = tr("{kind}, on page {page}", kind=chosen[0].name(), page=chosen[0].page + 1)
                if chosen[0].author:
                    title += " — " + chosen[0].author
                p.title.setText("<b>" + title + "</b>")
            else:
                p.title.setText("<b>" + ntr("{count} annotation selected", "{count} annotations selected",
                                            len(chosen)) + "</b>")
            colors_ = {a.color for a in chosen}
        # No selection: the panel shows the colour of the tool, and the colour button sets it for new annotations.
        elif self.canvas.mode in ANNOTATING:
            p.title.setText("<b>" + tr("New annotations: {kind}", kind=tool_name(self.canvas.mode).lower()) + "</b>")
            colors_ = {self.prefs.style(self.canvas.mode).color}
        else:
            p.title.setText("<b>" + tr("No annotation selected") + "</b>")
            colors_ = set()
        color = colors_.pop() if len(colors_) == 1 else None
        self.color_button.setIcon(swatch(color) if color else QIcon())
        self.color_button.setText(color_name(color) if color else (tr("(several)") if chosen else "—"))
        self.color_button.setEnabled(self.doc is not None and (bool(chosen) or self.canvas.mode in ANNOTATING))
        one = chosen[0] if len(chosen) == 1 else None
        # Señales bloqueadas: rellenar el comentario no debe contar como un cambio del usuario.
        self.comment.blockSignals(True)
        self.comment.setEnabled(one is not None)
        text = one.contents if one is not None else ""
        if self.comment.toPlainText() != text:
            self.comment.setPlainText(text)
        self.comment.setPlaceholderText(tr("A comment on this annotation") if one is not None
                                        else tr("Select an annotation to see its comment here"))
        self.comment.blockSignals(False)
        p.comment_label.setText(tr("Text:") if one is not None and one.kind in TEXTUAL + ("note", "caret")
                                else tr("Comment:"))
        tags = ", ".join(one.tags) if one is not None else ""
        # The tags field is not overwritten while the user is typing in it.
        if p.tags.text() != tags and not p.tags.hasFocus():
            p.tags.setText(tags)
        # Las respuestas se rehacen siempre; son pocas por anotación.
        p.replies.clear()
        if one is not None:
            for r in one.replies:
                head = f"{r.author or tr('(no author)')}"
                when = date_text(r.modified or r.created)
                if when:
                    head += f", {when}"
                if r.state:
                    head += f" [{tr(STATES[r.state])}]"
                p.replies.addItem(f"{head}: {r.contents}" if r.contents else head)
        p.replies_label.setText(tr("Replies:") if one is None or not one.status()
                                else tr("Replies (status: {status}):", status=tr(STATES[one.status()])))
        # The status box works as a menu of actions: it always goes back to 'Set the status…'.
        p.status.blockSignals(True)
        p.status.clear()
        p.status.addItem(tr("Set the status…"), "")
        for key, name in STATES.items():
            p.status.addItem(tr(name), key)
        p.status.setCurrentIndex(0)
        p.status.blockSignals(False)
        for w in (p.tags, p.replies, p.reply_edit, p.reply_button, p.status):
            w.setEnabled(one is not None)

    def _standards_menu(self):
        """(The menu Save as opens.) Whether PDF/A and PDF/X can be made, looked for the first time now."""
        if self._have_conform is None:
            self._have_conform = conform.available(self.prefs.pdfconform)
        self._enable_standards()

    def _enable_standards(self):
        for act in self.standard_actions.values():
            act.setEnabled(self.doc is not None and bool(self._have_conform))
            act.setToolTip("" if self._have_conform else tr("Needs {command}: install it, or say where it is in "
                                                            "Settings", command=conform.COMMAND))

    def _enable(self):
        has = self.doc is not None
        for w in (self.a_save_as, self.a_first, self.a_last, self.a_fit, self.a_fit_width, self.a_zoom_in,
                  self.a_zoom_out, self.a_page_number, self.a_flat, self.a_bare, self.a_import_json, self.a_import_pdf,
                  self.a_import_xfdf, self.a_import_skim, self.a_print, self.a_doc_props, self.a_reveal, self.a_next_file, self.a_prev_file, self.a_rename_file, self.a_trash_file, self.a_word_index, self.a_word_count, self.a_looked_up, self.a_image_res, self.a_sorter, self.a_find, self.a_find_bar, self.a_compare,
                  *self.tool_actions.values()):
            w.setEnabled(has)
        if not has:
            self.a_page_number.show_page("", 0)
        # ocr.available() se calcula una sola vez (functools.cache): si se instala Tesseract con la ventana
        # abierta, no se nota hasta reiniciar.
        from ..annotate import ocr

        self.a_ocr.setEnabled(has and ocr.available())
        self.a_recognise.setEnabled(has and ocr.available())
        self.a_ocr.setToolTip(self.a_ocr.toolTip() if ocr.available() else tr("Needs Tesseract: install it"))
        if self._have_conform is not None:
            self._enable_standards()
        for w in (self.a_export_md, self.a_export_report_txt, self.a_export_csv, self.a_export_apparatus, self.a_export_json, self.a_export_xfdf, self.a_export_skim, self.a_summary,
                  self.a_export_report_doc, self.a_export_apparatus_doc,
                  self.a_next_annot, self.a_prev_annot):
            w.setEnabled(has and bool(self._rows))
        # Las de Pandoc, solo si está (pandoc.available() se mira una vez: instalado con la ventana abierta, se nota
        # al reiniciar).
        from ..core import pandoc

        needs = "" if pandoc.available() else tr("Needs {command}: install it", command=pandoc.COMMAND)
        for w in (self.a_from_document, self.a_export_document, self.a_export_report_doc,
                  self.a_export_apparatus_doc):
            if needs:
                w.setEnabled(False)
                w.setToolTip(needs)
                w.setStatusTip(needs)
            elif w is self.a_export_document:
                w.setEnabled(has)
            elif w is self.a_from_document:
                w.setEnabled(True)
        # Save is enabled only with something to save; Save as, with any document.
        self.a_save.setEnabled(has and self.is_modified())
        self._show_storage()
        self.a_clear_all.setEnabled(bool(self.annotations))
        self.a_flatten.setEnabled(any(a.kind not in (annots.OTHER, "redact") for a in self.annotations))
        self.a_paste.setEnabled(has and (bool(_CLIPBOARD) or self._clipboard_picture() is not None))
        self.a_prev.setEnabled(has and self.page > 0)
        self.a_next.setEnabled(has and self.page < self.count - 1)
        self.a_undo.setEnabled(bool(self.undo_stack))
        self.a_redo.setEnabled(bool(self.redo_stack))
        for w in (self.a_delete, self.b_delete, self.a_props, self.b_props, self.a_copy, self.a_duplicate,
                  self.a_lock):
            w.setEnabled(bool(self.selected))
        self._document_actions(has)
        # Al final, las acciones de los modos inactivos vuelven a desactivarse: el bucle de arriba las habilitó.
        if hasattr(self, "modes"):
            self._mode_enable()

    def _document_actions(self, has: bool):
        """The commands of NEEDS_DOCUMENT greyed without a document (HAS false); with one, those greyed so
        enabled again, and only those: the others keep what other conditions gave them."""
        greyed = self.__dict__.setdefault("_greyed_without_doc", set())
        for name in NEEDS_DOCUMENT:
            act = getattr(self, name, None)
            if act is None:
                continue
            if not has:
                if act.isEnabled():
                    act.setEnabled(False)
                    greyed.add(name)
            elif name in greyed:
                act.setEnabled(True)
                greyed.discard(name)

    # ----------------------------------------------------------------- unsaved changes

    def is_modified(self) -> bool:
        if self.twin_of is not None:  # (what it shows is the first's: closing it loses nothing)
            return False
        # A working copy means changes to the document itself (Pages, Impose) not yet saved.
        return self.annotations != self.saved or self.layers != self.saved_layers or self.work is not None

    def _doc_title(self) -> str:
        """The document's own title, if it asks viewers to show it instead of the file's name (DisplayDocTitle,
        set in Pages > Initial view); else ''."""
        if self.doc is None:
            return ""
        try:
            prefs = self.doc.xref_get_key(self.doc.pdf_catalog(), "ViewerPreferences/DisplayDocTitle")
            title = (self.doc.metadata or {}).get("title", "").strip()
        except (RuntimeError, ValueError):
            return ""
        return title if prefs[1] == "true" and title else ""

    def _update_title(self):
        # [*] es el marcador de Qt: muestra un asterisco cuando setWindowModified(True). El título del documento
        # en lugar del nombre del archivo, si el documento lo pide (como Evince y Zathura)
        shown = self._doc_title() or (self.path.name if self.path else "")
        name = f"{shown}[*] — py-pdftools" if self.path else "py-pdftools"
        self.setWindowTitle(name)
        self.setWindowModified(self.is_modified())
        # (setWindowModified no avisa a nadie: la pestaña y la ventana de pestañas se ponen al día aquí)
        if getattr(self, "host", None) is not None:
            self.host._retitle(self)

    def ask_unsaved(self) -> QMessageBox.StandardButton:
        return ask_save(self, tr("Unsaved annotations"),
                        tr("The annotations have changed since the document was last saved. Save them before "
                           "going on?"))

    def maybe_discard(self) -> bool:
        """True if it is all right to go on (nothing unsaved, saved now, or discarded)."""
        if not self.is_modified():
            return True
        answer = self.ask_unsaved()
        # If saving fails, the caller stops: the window stays open, or the other document is not opened.
        if answer == QMessageBox.StandardButton.Save:
            return self.save()
        if answer == QMessageBox.StandardButton.Discard:
            # Descartar también borra la copia de recuperación: no se ofrecerá la próxima vez.
            if self.path is not None:
                recovery.discard(self.path)
            return True
        return False

    # ----------------------------------------------------------------- drag and drop

    @staticmethod
    def _openable(name: str) -> bool:
        from ..core import formats

        return formats.openable(name)

    def dragEnterEvent(self, event):
        names = [u.toLocalFile() for u in event.mimeData().urls()]
        # (las imágenes, solo con un documento abierto: van como sellos en la página)
        if any(self._openable(n) for n in names) or (self.doc is not None and any(_picture(n) for n in names)):
            event.acceptProposedAction()
        elif self._web_links(event):  # (un enlace a un PDF, arrastrado desde el navegador)
            event.acceptProposedAction()

    @staticmethod
    def _web_links(event) -> list[str]:
        """The addresses of the web (http, https) among what is dragged."""
        from ..core.fetch import is_url

        return [u.toString() for u in event.mimeData().urls() if not u.isLocalFile() and is_url(u.toString())]

    def _page_at_drop(self, event) -> tuple[int, tuple | None]:
        """The page under the pointer of a drop (else the page in view), and the point on it (None if none)."""
        port = self.canvas.viewport()
        pos = port.mapFrom(self, event.position().toPoint())
        if port.rect().contains(pos):
            item, point = self.canvas.locate(pos)
            if item is not None:
                return item.number, (point.x(), point.y())
        return self.page, None

    def dropEvent(self, event):
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        # Enlaces de la web, sin archivos: cada uno se baja y se abre (el primero aquí, si no hay documento)
        links = [] if paths else self._web_links(event)
        if links:
            event.acceptProposedAction()
            from . import open_window

            for k, url in enumerate(links):
                if k == 0 and self.doc is None:
                    self.open_url(url)
                else:
                    open_window(url)
            return
        pictures = [p for p in paths if _picture(p)]
        pdfs = [p for p in paths if p.suffix.lower() == ".pdf"]
        others = [p for p in paths if self._openable(p) and p not in pdfs]
        # Imágenes sobre una página: sellos allí, donde se soltaron (una tras otra, un poco corridas)
        if self.doc is not None and pictures and not pdfs and not others:
            from PySide6.QtGui import QImage

            number, at = self._page_at_drop(event)
            event.acceptProposedAction()
            for k, path in enumerate(pictures):
                spot = None if at is None else (at[0] + 12 * k, at[1] + 12 * k)
                self.paste_picture(QImage(str(path)), number, spot)
            return
        # PDF con un documento abierto: se pregunta qué hacer (antes se abría en su lugar)
        if self.path is not None and pdfs and not others:
            number, _at = self._page_at_drop(event)
            event.acceptProposedAction()
            # (después del diálogo: el arrastre del gestor de archivos no debe quedar esperando)
            QTimer.singleShot(0, self, lambda: self.dropped_pdfs(pdfs, number))
            return
        # El primero se abre aquí, como siempre; los demás, cada uno en una pestaña propia junto a él
        self.open_paths([p for p in paths if self._openable(p)])

    def dropped_pdfs(self, pdfs: list[Path], number: int) -> bool:
        """PDFS dropped on this document, page NUMBER under the pointer: opened in tabs, their pages inserted after
        that page, or combined with this document, as the user chooses."""
        choice = ask_dropped(self, pdfs, number)
        if choice == "tab":
            return self.open_paths(pdfs, all_in_tabs=True) > 0
        if choice == "insert":
            return self.files_dropped(pdfs, number + 2)
        if choice == "combine":
            return self.combine_dialog(pdfs) is not None
        return False

    def open_paths(self, paths: list, all_in_tabs: bool = False) -> int:
        """PATHS opened: the first here (in a tab of its own too, with ALL_IN_TABS), the others each in a tab beside
        it, as Okular and SumatraPDF open several files dropped or chosen. How many opened."""
        from .tabs import open_in_tab

        done = 0
        here = self
        for i, path in enumerate(paths):
            if i == 0 and not all_in_tabs:
                done += bool(self.open_path(path))
                continue
            win = open_in_tab(path, near=here)
            if win is not None and win.path is None:
                win.close()  # (no se pudo abrir: no queda una pestaña en blanco; el error ya se dijo)
            elif win is not None:
                done += 1
                here = win  # (en orden, cada uno tras el anterior)
        return done

    # ----------------------------------------------------------------- messages

    def warn(self, title: str, text: str):
        """A warning the user must see (a modal message box)."""
        QMessageBox.warning(self, title, text)

    def status(self, text: str, error: bool = False):
        # Los errores quedan en la barra de estado hasta el próximo mensaje; los demás, 8 segundos.
        self.statusBar().setStyleSheet("color: #c0392b;" if error else "")
        self.statusBar().showMessage(text, 0 if error else 8000)

    def about(self):
        about_box(self)

    def _keep_message(self, text: str):
        # (a message cleared is no message; the same one twice in a row, once)
        if text and not (self.messages and self.messages[-1][1] == text):
            import time

            self.messages.append((time.strftime("%H:%M:%S"), text))

    def recent_messages(self) -> QDialog:
        """Help > Recent messages: the last 30 of the status bar, the newest first, with their time; they can
        be copied."""
        from PySide6.QtWidgets import QDialogButtonBox, QPlainTextEdit, QVBoxLayout

        d = QDialog(self)
        d.setWindowTitle(tr("Recent messages"))
        text = QPlainTextEdit(readOnly=True)
        text.setPlainText("\n".join(f"{when}  {said}" for when, said in reversed(self.messages))
                          or tr("No messages yet."))
        text.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(d.reject)
        layout = QVBoxLayout(d)
        layout.addWidget(text)
        layout.addWidget(buttons)
        # (a size from the font, not in pixels: the same on a screen at twice the scale)
        em = d.fontMetrics().horizontalAdvance("M")
        d.resize(46 * em, 22 * d.fontMetrics().height())
        d.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        d.show()
        return d


class _ClickFilter(QObject):
    """A click on the status bar itself (not on its buttons): what it calls."""

    def __init__(self, call, parent):
        super().__init__(parent)
        self.call = call

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            self.call()
            return True
        return False


def _short_folder(folder: Path) -> str:
    """FOLDER as it is shown after a repeated name in Open recent: from ~ if it is inside the home folder."""
    try:
        return "~/" + str(folder.relative_to(Path.home()))
    except ValueError:
        return str(folder)


def about_box(parent=None):
    """Help > About, and About in the tray's menu (there without a window: PARENT None)."""
    QMessageBox.about(parent, tr("About py-pdftools"),
                      tr("<b>py-pdftools {version}</b><p>Edits PDF documents: annotates them, redacts them, "
                         "changes their page labels, headers, footers, watermarks and the order of their "
                         "pages, and imposes them for printing.</p><p>It brings together py-annotate, "
                         "py-redact, py-foliation and py-imposition.</p><p>By {author}.</p><p>Licensed under "
                         "the GNU General Public License, version 3 or later.</p>",
                         version=__version__, author=AUTHOR))
