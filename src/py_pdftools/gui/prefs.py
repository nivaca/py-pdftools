"""The Settings dialog: General (the author of new annotations, the recovery copies, running in the background
and starting with the session, tabs), Appearance (the colours and size of the interface, its language, the
hints, the toolbars), Documents (how they open, their places, links, the recent ones, the file dialogs),
Scrolling (the mouse wheel, the touchpad, Down a screen), Annotations (where they are kept, the pen), OCR (its languages and how the pages are read), the colours offered
in the menus with what each means, the keyboard shortcuts, the categories, and Performance. Each page can be
reset to its defaults (Reset this page)."""

from __future__ import annotations

import dataclasses
import os
import shutil

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QKeySequenceEdit,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core import config

from ..annotate import settings
from ..annotate.annots import NAMES
from ..core.interface import N_, tr
from .props import ColorButton

# the actions with a shortcut that aren't tools
ACTION_NAMES = {"select": N_("Select"), "selecttext": N_("Select text"), "hand": N_("Hand"), "zoomarea": N_("Zoom to area"), "magnifier": N_("Magnifier"), "snapshot": N_("Picture of an area"), "objects": N_("Select objects"), "link": N_("Link"), "eraser": N_("Eraser"),
                "comment": N_("Edit comment…"), "next": N_("Next annotation"),
                "previous": N_("Previous annotation"), "copy": N_("Copy"), "paste": N_("Paste"),
                "duplicate": N_("Duplicate"), "properties": N_("Properties"),
                "group": N_("Group"), "ungroup": N_("Ungroup"), "replace": N_("Replace text"),
                "typewriter": N_("Typewriter"), "mark": N_("Check mark"), "signature": N_("Signature")}


def _portable(edit) -> str:
    """The key of EDIT as it is saved: the same text on every system and language."""
    return edit.keySequence().toString(QKeySequence.SequenceFormat.PortableText)


def action_name(action: str) -> str:
    # Las acciones que no son herramientas tienen nombre aquí; las herramientas usan el de su anotación.
    return tr(ACTION_NAMES[action]) if action in ACTION_NAMES else tr(NAMES[action])


def setting_items(page: QWidget) -> list[tuple[list[QWidget], str]]:
    """The settings of PAGE: (its widgets, the text they are found by). A row of a form is one (its label and its
    field, with the field's own text and tip); a box, a button or a text outside forms, one each."""
    from PySide6.QtWidgets import QAbstractButton, QGroupBox

    items, covered = [], set()

    def text_of(w) -> str:
        own = w.title() if isinstance(w, QGroupBox) else w.text() if hasattr(w, "text") and callable(w.text) else ""
        return " ".join(t for t in (own if isinstance(own, str) else "", w.toolTip()) if t)

    for form in page.findChildren(QFormLayout):
        for row in range(form.rowCount()):
            parts = []
            for role in (QFormLayout.ItemRole.LabelRole, QFormLayout.ItemRole.FieldRole,
                         QFormLayout.ItemRole.SpanningRole):
                it = form.itemAt(row, role)
                if it is None:
                    continue
                if it.widget() is not None:
                    parts.append(it.widget())
                elif it.layout() is not None:  # (a row of several widgets)
                    lay = it.layout()
                    parts += [lay.itemAt(k).widget() for k in range(lay.count()) if lay.itemAt(k).widget()]
            if parts:
                # (el texto de la fila: el de sus widgets y el de los que llevan dentro, como las casillas)
                inner = [c for w in parts for c in w.findChildren(QAbstractButton)]
                items.append((parts, " ".join(text_of(w) for w in parts + inner)))
                covered.update(id(w) for w in parts)
                covered.update(id(c) for w in parts for c in w.findChildren(QWidget))
    for w in page.findChildren(QWidget):
        if id(w) in covered or not isinstance(w, (QAbstractButton, QLabel, QGroupBox)):
            continue
        text = text_of(w)
        if text.strip():
            items.append(([w], text))
    return items


def _scrolled(page: QWidget) -> QScrollArea:
    """PAGE (a tab of forms) in a scroll area: in a dialog too small for it, it scrolls, instead of its rows
    being squeezed until the texts under a field (wrapped labels) are covered by the next one."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidget(page)
    # Solo se desplaza de arriba abajo: el diálogo no se estrecha más que lo que piden sus casillas
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setMinimumWidth(page.minimumSizeHint().width() + area.verticalScrollBar().sizeHint().width())
    return area



def snippets() -> list[str]:
    """The user's own comments (Settings > Annotations), put as notes from the page's right click."""
    value = config.get("snippets")
    return [str(v) for v in value if str(v).strip()] if isinstance(value, list) else []

class SettingsDialog(QDialog):
    def __init__(self, prefs: settings.Settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Settings"))
        self.prefs = prefs
        # Diez pestañas (véase el texto del módulo). Nada se guarda hasta pulsar Aceptar.
        tabs = QTabWidget()
        self.pages_tabs = tabs  # (self.tabs is the box of the tabs of documents, of the page General)

        general = QWidget()
        form = QFormLayout(general)
        self.author = QLineEdit(prefs.author)
        # Vacío, las anotaciones llevan el nombre de la cuenta: se muestra como texto de ayuda
        from ..annotate.settings import account_name

        self.author.setPlaceholderText(account_name() or tr("Your name"))
        self.author.setToolTip(tr("Written in each new annotation, as its author; empty, the name of the "
                                  "account is written"))
        form.addRow(tr("Author:"), self.author)
        self.autosave = QSpinBox()
        # 0 minutes shows as 'Never' (the special value text) and turns the recovery copies off.
        self.autosave.setRange(0, 120)
        self.autosave.setSuffix(" " + tr("min"))
        self.autosave.setSpecialValueText(tr("Never"))
        self.autosave.setValue(prefs.autosave)
        self.autosave.setToolTip(tr("A copy of the annotations not yet saved is kept this often, and offered "
                                    "if the program stops before they are saved"))
        form.addRow(tr("Recovery copy every:"), self.autosave)
        from . import instance

        self.background = QCheckBox(tr("Keep running in the background, to open documents faster"))
        self.background.setChecked(instance.enabled())
        self.background.setToolTip(tr("When the last window is closed, py-pdftools goes on running (with an "
                                      "icon in the tray, where there is one), and opens the next document at "
                                      "once. The tray's Quit ends it."))
        form.addRow("", self.background)
        # Qué hace Archivo > Salir con el programa en segundo plano: cerrar las ventanas, o terminarlo todo
        self.quit_all = QCheckBox(tr("File > Quit also ends the program in the background (and its tray icon)"))
        try:
            self.quit_all.setChecked(bool(config.get("quit_ends_all")))
        except config.ConfigError:
            pass
        from .toolbars import with_key

        # (la tecla de Salir, como es ahora en la ventana)
        self.quit_all.setToolTip(tr("Unchecked, {command} closes the windows only, and py-pdftools goes on waiting "
                                    "in the tray; the tray's Quit ends it",
                                    command=with_key(tr("File > Quit"), getattr(parent, "a_quit", None))))
        self.quit_all.setEnabled(self.background.isChecked())
        self.background.toggled.connect(self.quit_all.setEnabled)
        form.addRow("", self.quit_all)
        # Cuántos documentos recientes muestra el menú de la bandeja (0: ninguno)
        self.tray_recent = QSpinBox(minimum=0, maximum=30)
        try:
            self.tray_recent.setValue(int(config.get("tray_recent")))
        except (TypeError, ValueError, config.ConfigError):
            self.tray_recent.setValue(5)
        self.tray_recent.setSpecialValueText(tr("none"))
        self.tray_recent.setToolTip(tr("The documents opened last, in the menu of the tray icon, to open them "
                                       "again from there"))
        self.tray_recent.setEnabled(self.background.isChecked())
        self.background.toggled.connect(self.tray_recent.setEnabled)
        form.addRow(tr("Recent documents in the tray menu:"), self.tray_recent)
        from . import autostart

        self.login = QCheckBox(tr("Start at login, in the system tray: the first document opens at once too"))
        self.login.setChecked(autostart.enabled())
        self.login.setToolTip(tr("py-pdftools starts when you log in, without a window, and waits in the "
                                 "background (so this needs the setting above, which is turned on with it)"))
        # (empezar con la sesión es empezar en segundo plano: una casilla arrastra a la otra)
        self.login.toggled.connect(lambda on: self.background.setChecked(True) if on else None)
        self.background.toggled.connect(lambda on: self.login.setChecked(False) if not on else None)
        form.addRow("", self.login)
        self.reopen = QCheckBox(tr("Reopen the files that were open when py-pdftools last closed"))
        try:
            self.reopen.setChecked(bool(config.get("reopen")))
        except config.ConfigError:
            pass
        form.addRow("", self.reopen)
        # Tras una actualización, un aviso con Novedades (una vez)
        self.whats_new = QCheckBox(tr("After an update, say what's new"))
        self.whats_new.setToolTip(tr("At the first start of a new version, a notice with a button What's new"))
        try:
            self.whats_new.setChecked(bool(config.get("whats_new_notice")))
        except config.ConfigError:
            pass
        form.addRow("", self.whats_new)
        self.tabs = QCheckBox(tr("Open documents in tabs of one window"))
        self.tabs.setToolTip(tr("Each document opened goes into a tab of the window, not into a window of its own"))
        try:
            self.tabs.setChecked(bool(config.get("tabs")))
        except config.ConfigError:
            pass
        form.addRow("", self.tabs)
        self.lone_tab = QCheckBox(tr("Show the tabbar with only one document open"))
        try:
            self.lone_tab.setChecked(bool(config.get("lone_tab")))
        except config.ConfigError:
            pass
        form.addRow("", self.lone_tab)
        self.warn_many = QCheckBox(tr("Warn before closing several documents at once"))
        self.warn_many.setToolTip(tr("When py-pdftools is quit, or a window of tabs is closed, with more than "
                                     "one document open"))
        try:
            self.warn_many.setChecked(bool(config.get("warn_many")))
        except config.ConfigError:
            self.warn_many.setChecked(True)
        form.addRow("", self.warn_many)
        # El modo en que se abre un documento: Leer, o el que esté en uso
        self.open_mode = QComboBox()
        self.open_mode.addItem(tr("Read"), "read")
        self.open_mode.addItem(tr("The mode in use"), "last")
        try:
            self.open_mode.setCurrentIndex(max(0, self.open_mode.findData(config.get("open_mode") or "read")))
        except config.ConfigError:
            pass
        self.open_mode.setToolTip(tr("The mode a document opens in; the same document opened again (Revert, a "
                                     "change from another program) stays in the mode it was in"))
        form.addRow(tr("Open documents in:"), self.open_mode)
        self.selection_bar = QCheckBox(tr("Show a small toolbar beside the text selected"))
        self.selection_bar.setToolTip(tr("Mark it, comment on it, replace it or copy it with one click"))
        try:
            self.selection_bar.setChecked(bool(config.get("selection_bar")))
        except config.ConfigError:
            self.selection_bar.setChecked(True)
        form.addRow("", self.selection_bar)
        self.reload = QCheckBox(tr("Reload documents when their files change on disk"))
        self.reload.setToolTip(tr("At once if nothing is unsaved here; else py-pdftools asks first"))
        try:
            self.reload.setChecked(bool(config.get("reload")))
        except config.ConfigError:
            self.reload.setChecked(True)
        form.addRow("", self.reload)
        self.reset = QCheckBox(tr("Put the tools back as they were at first"))
        self.reset.setToolTip(tr("The colours, lines, fonts and opacity of the annotations each tool makes, and "
                                 "how it behaves"))
        form.addRow("", self.reset)
        where = QLabel(tr("The settings are kept in {path}", path=config.config_path()))
        where.setWordWrap(True)
        where.setStyleSheet("color: palette(placeholder-text);")
        form.addRow(where)
        tabs.addTab(_scrolled(general), tr("General"))
        tabs.addTab(_scrolled(self._appearance_tab(parent)), tr("Appearance"))
        tabs.addTab(_scrolled(self._documents_tab()), tr("Documents"))
        tabs.addTab(_scrolled(self._scrolling_tab()), tr("Scrolling"))
        tabs.addTab(_scrolled(self._annotations_tab(parent)), tr("Annotations"))
        tabs.addTab(_scrolled(self._ocr_tab(prefs)), tr("OCR"))

        colours = QWidget()
        form = QFormLayout(colours)
        intro = QLabel(tr("The colours offered in the menus, and what each one means to you (shown with its name)"))
        intro.setWordWrap(True)
        form.addRow(intro)
        self.palette_rows = []
        # Un significado None es el de fábrica: se muestra traducido solo si el color sigue siendo el
        # de fábrica; si el usuario lo cambió, el campo queda vacío.
        for i, (color, meaning) in enumerate(prefs.palette):
            button = ColorButton(color, bare=True)  # (the colour itself: its meaning is in the field beside it)
            edit = QLineEdit(meaning if meaning is not None else (
                tr(settings.PALETTE[i][2]) if color == settings.PALETTE[i][0] and settings.PALETTE[i][2] else ""))
            edit.setPlaceholderText(tr("What it means"))
            self.palette_rows.append((button, edit))
            form.addRow(button, edit)
        usual = QPushButton(tr("The usual colours"))
        usual.clicked.connect(self._usual_colours)
        form.addRow("", usual)
        tabs.addTab(colours, tr("Colours"))
        self._colours_page = colours

        keys = QWidget()
        lay = QVBoxLayout(keys)
        # Las órdenes de los menús de la ventana (gui/commandkeys.py), tras las herramientas; sin ventana, solo estas
        from . import commandkeys

        self.window_ = parent if parent is not None and hasattr(parent, "tool_actions") else None
        commands = commandkeys.commands(self.window_) if self.window_ is not None else []
        # Un juego de teclas de otro lector (Okular, Skim...): llena la tabla, que luego puede cambiarse tecla a tecla
        from . import keyprofiles

        self.key_profile = QComboBox()
        for code, (name, _keys) in keyprofiles.PROFILES.items():
            self.key_profile.addItem(tr(name), code)
        self.key_profile.setCurrentIndex(max(0, self.key_profile.findData(config.get("key_profile") or "usual")))
        self.key_profile.setToolTip(tr("The keys of another PDF reader, for the commands that do the same here; "
                                       "the others keep theirs. Any key can then be changed in the table."))
        self.key_profile.activated.connect(self._profile_chosen)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Keys like those of:")))
        row.addWidget(self.key_profile, 1)
        lay.addLayout(row)
        self.find_key = QLineEdit()
        self.find_key.setPlaceholderText(tr("Find a command or a key"))
        self.find_key.setClearButtonEnabled(True)
        self.find_key.textChanged.connect(self._filter_keys)
        lay.addWidget(self.find_key)
        # Una fila por acción: la columna de la izquierda no se edita; la de la derecha es un editor de teclas.
        self.keys = QTableWidget(len(settings.SHORTCUTS) + len(commands), 2)
        self.keys.setHorizontalHeaderLabels([tr("Action"), tr("Shortcut")])
        self.keys.verticalHeader().setVisible(False)
        self.keys.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.key_edits: dict[str, QKeySequenceEdit] = {}
        for row, action in enumerate(settings.SHORTCUTS):
            item = QTableWidgetItem(action_name(action))
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.keys.setItem(row, 0, item)
            edit = QKeySequenceEdit(QKeySequence(prefs.shortcut(action)))
            edit.setClearButtonEnabled(True)
            self.key_edits[action] = edit
            self.keys.setCellWidget(row, 1, edit)
            edit.keySequenceChanged.connect(self._mark_conflicts)
        # Las demás órdenes: su ruta en los menús, y la tecla que tienen ahora
        self.command_edits: dict[str, QKeySequenceEdit] = {}
        self.command_usual: dict[str, str] = {}
        for row, (name, title, act) in enumerate(commands, len(settings.SHORTCUTS)):
            item = QTableWidgetItem(title)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.keys.setItem(row, 0, item)
            current = act.shortcuts()
            edit = QKeySequenceEdit(current[0] if current else QKeySequence())
            edit.setClearButtonEnabled(True)
            edit.keySequenceChanged.connect(self._mark_conflicts)
            self.command_edits[name] = edit
            self.command_usual[name] = commandkeys.usual(act)
            self.keys.setCellWidget(row, 1, edit)
        lay.addWidget(self.keys)
        usual = QPushButton(tr("The usual keys"))
        usual.clicked.connect(self._usual_keys)
        lay.addWidget(usual, 0, Qt.AlignmentFlag.AlignRight)
        tabs.addTab(keys, tr("Shortcuts"))

        cats = QWidget()
        lay = QVBoxLayout(cats)
        intro = QLabel(tr("The categories annotations can be put in (in their properties): one on each line"))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.categories = QPlainTextEdit("\n".join(prefs.category_list()))
        lay.addWidget(self.categories, 1)
        usual = QPushButton(tr("The usual categories"))
        # A fresh Settings() gives the usual categories, translated.
        usual.clicked.connect(lambda: self.categories.setPlainText(
            "\n".join(settings.Settings().category_list())))
        lay.addWidget(usual, 0, Qt.AlignmentFlag.AlignRight)
        tabs.addTab(cats, tr("Categories"))

        # Rendimiento: la memoria que puede usar la ventana, la transparencia de las selecciones, el suavizado.
        from . import performance

        current = performance.settings()
        perf = QWidget()
        form = QFormLayout(perf)
        self.memory = QComboBox()
        for name, title, tip in performance.PROFILES:
            self.memory.addItem(tr(title), name)
            self.memory.setItemData(self.memory.count() - 1, tr(tip), Qt.ItemDataRole.ToolTipRole)
        self.memory.setCurrentIndex(max(self.memory.findData(current["memory"]), 0))
        self.memory.setToolTip(tr("The more memory the window may use, the faster it goes: more pages kept "
                                  "drawn, drawn further ahead. The number of processes that draw them changes "
                                  "the next time py-pdftools starts."))
        form.addRow(tr("Memory:"), self.memory)
        self.transparency = QCheckBox(tr("Transparency effects"))
        self.transparency.setChecked(current["transparency"])
        self.transparency.setToolTip(tr("Selections drawn with transparency; without, as outlines, which is "
                                        "faster on a slow computer"))
        self.text_antialias = QCheckBox(tr("Smooth the text (antialiasing)"))
        self.text_antialias.setChecked(current["text_antialias"])
        self.graphics_antialias = QCheckBox(tr("Smooth the graphics (antialiasing)"))
        self.graphics_antialias.setChecked(current["graphics_antialias"])
        self.thin_lines = QCheckBox(tr("Show thin lines at least one pixel wide"))
        self.thin_lines.setChecked(current.get("thin_lines", False))
        self.thin_lines.setToolTip(tr("The hairlines of tables, drawings and maps don't vanish when zoomed out; "
                                      "the file doesn't change"))
        self.smooth = QCheckBox(tr("Animate zooming"))
        self.smooth.setChecked(current.get("smooth", True))
        self.smooth.setToolTip(tr("The zoom grows or shrinks in a few steps instead of jumping; smoother still "
                                  "with the graphics card. How the wheel scrolls is set in Scrolling."))
        self.gpu = QCheckBox(tr("Draw the pages with the graphics card (OpenGL)"))
        self.gpu.setChecked(bool(config.get("gpu")))
        self.gpu.setToolTip(tr("Smoother scrolling and zooming: the pictures of the pages are moved and scaled "
                               "by the graphics card. It changes the next time py-pdftools starts. If the pages "
                               "then show black or flicker, turn it off again."))
        self.thumb_cache = QCheckBox(tr("Keep the thumbnails on disk"))
        self.thumb_cache.setChecked(current.get("thumb_cache", False))
        self.thumb_cache.setToolTip(tr("A scanned document opened again shows its thumbnails at once, instead of "
                                       "drawing them again. They are kept in the cache folder, at most 200 MB, and "
                                       "all removed when redactions are applied or this is turned off: they "
                                       "would still show what the redaction covers."))
        for box in (self.transparency, self.text_antialias, self.graphics_antialias, self.thin_lines, self.smooth, self.gpu,
                    self.thumb_cache):
            form.addRow("", box)
        # El motor que dibuja las páginas (core/backends.py): los que faltan aquí, desactivados, con lo que piden.
        from PySide6.QtGui import QStandardItemModel

        from ..core import backends

        self.backend = QComboBox()
        for key in backends.BACKENDS:
            self.backend.addItem(tr(backends.NAMES[key]), key)
            why = backends.why_not(key)
            index = self.backend.count() - 1
            self.backend.setItemData(index, why or tr(backends.DESCRIPTIONS[key]), Qt.ItemDataRole.ToolTipRole)
            if why:
                model = self.backend.model()
                if isinstance(model, QStandardItemModel):
                    model.item(index).setEnabled(False)
        wanted = config.get("backend")
        self.backend.setCurrentIndex(max(self.backend.findData(wanted if not backends.why_not(wanted)
                                                               else backends.MUPDF), 0))
        self.backend.setToolTip(tr("The engine that draws the pages on the screen, in the thumbnails and the "
                                   "presentation. Only how they look changes: annotating, finding, saving and "
                                   "printing are the same with all of them."))
        form.addRow(tr("Draw the pages with:"), self.backend)
        self.ask_backend = QCheckBox(tr("Ask which engine when opening a document"))
        self.ask_backend.setChecked(bool(config.get("ask_backend")))
        self.ask_backend.setToolTip(tr("When more than one can draw here; the one chosen above comes first"))
        form.addRow("", self.ask_backend)
        tabs.addTab(_scrolled(perf), tr("Performance"))
        tabs.addTab(_scrolled(self._programs_tab()), tr("Programs"))

        # Aceptar, Aplicar y Cancelar, como en KDE Plasma: Aplicar deja la ventana abierta, y solo se puede pulsar
        # cuando algo cambió desde la última vez
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Apply
                                   | QDialogButtonBox.StandardButton.Cancel)
        self.apply_button = buttons.button(QDialogButtonBox.StandardButton.Apply)
        self.apply_button.setToolTip(tr("Put the changes in effect now, and keep the window open (a new language "
                                        "comes when it is closed)"))
        self.apply_button.setEnabled(False)
        self.apply_button.clicked.connect(self.apply)
        self.applied = False  # (whether Apply was pressed: the window then takes the settings even on Cancel)
        self.on_apply = None  # (what the window does with the settings applied: see MainWindow.settings_dialog)
        self.language_changed = self.performance_changed = False
        # (la revisión del sistema está en Ayuda > Revisión del sistema, no aquí)
        # Volver a lo de fábrica, solo en la página que se ve (pregunta antes; en efecto con Aceptar o Aplicar)
        self.reset_page_button = buttons.addButton(tr("Reset this page…"), QDialogButtonBox.ButtonRole.ResetRole)
        self.reset_page_button.setToolTip(tr("The settings of the page shown as they were at first (they take "
                                             "effect with OK or Apply)"))
        self.reset_page_button.clicked.connect(self._reset_shown_page)
        # La ayuda: una página web con cada ajuste explicado, abierta en la sección de la página visible
        self.help_button = buttons.addButton(QDialogButtonBox.StandardButton.Help)
        self.help_button.setToolTip(tr("What each setting of this page does, in a page of the web browser"))
        self.help_button.clicked.connect(self.show_help)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        # Buscar un ajuste: lo que no coincide se atenúa, y se va a la página del primero que coincide
        self.find = QLineEdit()
        self.find.setPlaceholderText(tr("Find a setting…"))
        self.find.setAccessibleName(tr("Find a setting"))
        self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(self.find_setting)
        self._dimmed: list = []  # (the widgets dimmed by the search, to light again)
        # (lo que no está como al principio, en negrita; con esta casilla, solo eso a la vista)
        self.only_changed = QCheckBox(tr("Show only what I changed"))
        self.only_changed.setToolTip(tr("The settings that are as they were at first, dimmed (those changed are "
                                        "in bold)"))
        self.only_changed.toggled.connect(lambda _on: self.find_setting(self.find.text()))
        top = QHBoxLayout()
        top.addWidget(self.find, 1)
        top.addWidget(self.only_changed)
        outer = QVBoxLayout(self)
        outer.addLayout(top)
        outer.addWidget(tabs)
        outer.addWidget(buttons)
        self.resize(560, 620)
        self._watch(buttons)

    # ----------------------------------------------------------------- back to the defaults

    def _defaults_dialog(self) -> "SettingsDialog":
        """A dialog like this one, unseen, with every setting as it is at first: made with an empty folder of
        configuration and the usual settings of the tools. Its widgets give the values to copy."""
        found = self.__dict__.get("_defaults")
        if found is not None:
            return found
        import os
        import tempfile

        before = os.environ.get(config.ENV)
        empty = tempfile.mkdtemp(prefix="py-pdftools-defaults-")
        os.environ[config.ENV] = empty
        try:
            found = SettingsDialog(settings.Settings(), None)
        finally:
            if before is None:
                os.environ.pop(config.ENV, None)
            else:
                os.environ[config.ENV] = before
            import shutil

            shutil.rmtree(empty, ignore_errors=True)
        found.setParent(self, found.windowFlags())  # (se va con este diálogo)
        self._defaults = found
        return found

    def _kept_when_reset(self) -> set:
        """The widgets that a reset leaves alone: the language (going back to English would surprise) and the
        user's own words of OCR (a list they made)."""
        return {self.language, self.ocr_words}  # (and the user's own words, a list of theirs)

    def reset_page(self, index: int, ask: bool = True) -> bool:
        """The settings of page INDEX as they were at first (after asking, if ASK); in effect with OK or Apply.
        Whether they were reset."""
        name = self.pages_tabs.tabText(index).replace("&", "")
        if ask and QMessageBox.question(
                self, tr("Reset this page"),
                tr("Put every setting of the page {page} back as it was at first? They take effect with OK or "
                   "Apply.", page=name)) != QMessageBox.StandardButton.Yes:
            return False
        from PySide6.QtWidgets import QDoubleSpinBox

        kept = self._kept_when_reset()
        for kind, a, b in self._pairs(index):
            if a in kept:
                continue
            if kind is QCheckBox:
                a.setChecked(b.isChecked())
            elif kind is QComboBox:
                found = a.findData(b.currentData()) if b.currentData() is not None else -1
                a.setCurrentIndex(found if found >= 0 else b.currentIndex())
                if a.isEditable():
                    a.setEditText(b.currentText())
            elif kind in (QSpinBox, QDoubleSpinBox):
                a.setValue(b.value())
            elif kind is QLineEdit:
                a.setText(b.text())
            elif kind is QPlainTextEdit:
                a.setPlainText(b.toPlainText())
            else:
                a.setKeySequence(b.keySequence())
        # Lo que no son casillas ni listas: los colores de la paleta, las teclas, y el estilo de las herramientas
        page = self.pages_tabs.widget(index)
        if page is self._colours_page:
            self._usual_colours()
        if page.isAncestorOf(self.keys):
            for name, key in self.command_usual.items():
                self.command_edits[name].setKeySequence(QKeySequence(key))
        if page.isAncestorOf(self.reset) or page is self.reset:
            self.reset.setChecked(True)  # (the tools as they were at first, too)
        if page.isAncestorOf(self.login):
            self.login.setChecked(False)  # (starting at login is off at first)
        self.apply_button.setEnabled(True)
        return True

    def _pairs(self, index: int):
        """(kind, widget here, the same widget as it is at first) for each setting of page INDEX: widget by
        widget, in the same order in both dialogs (the same code makes them)."""
        from PySide6.QtWidgets import QDoubleSpinBox, QKeySequenceEdit

        usual = self._defaults_dialog()
        here, there = self.pages_tabs.widget(index), usual.pages_tabs.widget(index)
        commands = set(self.command_edits.values()) | {self.find_key}
        for kind in (QCheckBox, QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QPlainTextEdit, QKeySequenceEdit):
            # (las filas de las órdenes y su buscador no los tiene el diálogo de siempre: aparte)
            mine = [w for w in here.findChildren(kind) if w not in commands and not commands.intersection(
                {w.parent()})]
            theirs = [w for w in there.findChildren(kind) if w is not getattr(usual, "find_key", None)
                      and w.parent() is not getattr(usual, "find_key", None)]
            if len(mine) != len(theirs):
                continue
            for a, b in zip(mine, theirs):
                if kind is QLineEdit and isinstance(a.parent(), (QComboBox, QSpinBox)):
                    continue  # (the box inside a list or a number: the list or the number counts)
                yield kind, a, b

    @staticmethod
    def _value(kind, w):
        """What a setting's widget holds, to compare with the defaults."""
        from PySide6.QtWidgets import QDoubleSpinBox

        if kind is QCheckBox:
            return w.isChecked()
        if kind is QComboBox:
            return w.currentData() if w.currentData() is not None else w.currentText()
        if kind in (QSpinBox, QDoubleSpinBox):
            return w.value()
        if kind is QLineEdit:
            return w.text()
        if kind is QPlainTextEdit:
            return w.toPlainText()
        return w.keySequence().toString()

    def changed_settings(self) -> set:
        """The widgets whose setting is not as it is at first (the language and the user's own lists left out)."""
        kept = self._kept_when_reset()
        return {a for i in range(self.pages_tabs.count()) for kind, a, b in self._pairs(i)
                if a not in kept and self._value(kind, a) != self._value(kind, b)}

    def mark_changed(self) -> int:
        """The settings not as at first, their labels in bold (with Show only what I changed, the others dimmed).
        How many."""
        changed = self.changed_settings()
        for w in self.__dict__.get("_bolded", []):
            try:
                f = w.font()
                f.setBold(False)
                w.setFont(f)
            except RuntimeError:
                pass
        self._bolded = []
        for w in changed:
            # (la etiqueta de su fila, si tiene; una casilla, su propio texto)
            layout = w.parentWidget().layout() if w.parentWidget() is not None else None
            label = layout.labelForField(w) if isinstance(layout, QFormLayout) else None
            target = label if label is not None else (w if isinstance(w, QCheckBox) else None)
            if target is not None:
                f = target.font()
                f.setBold(True)
                target.setFont(f)
                self._bolded.append(target)
        if self.only_changed.isChecked():
            self.find_setting(self.find.text())
        return len(changed)

    def reset_all(self) -> None:
        """Every page as it was at first (without asking: Settings > Reset to defaults asks once)."""
        for index in range(self.pages_tabs.count()):
            self.reset_page(index, ask=False)

    # ----------------------------------------------------------------- finding a setting

    def find_setting(self, text: str) -> int:
        """Dim the settings that don't have every word of TEXT (accents and capitals left aside), grey the pages
        with none, and show the first that has them. How many have them."""
        from PySide6.QtWidgets import QGraphicsOpacityEffect

        from .palette import _plain

        for w in self._dimmed:
            try:
                w.setGraphicsEffect(None)
            except RuntimeError:  # (gone)
                pass
        self._dimmed = []
        tabs = self.pages_tabs
        words = _plain(text).split()
        # Con Mostrar solo lo que cambié, cuentan solo los ajustes que no están como al principio
        only = self.changed_settings() if self.__dict__.get("only_changed") is not None \
            and self.only_changed.isChecked() else None
        bar = tabs.tabBar()
        first = None
        total = 0
        for i in range(tabs.count()):
            page = tabs.widget(i)
            inner = page.widget() if isinstance(page, QScrollArea) else page
            found = 0
            for widgets, said in setting_items(inner) if words or only is not None else []:
                if all(w in _plain(said) for w in words) and (only is None or only.intersection(widgets)):
                    found += 1
                    if first is None:
                        first = (i, page, widgets[0])
                    continue
                for w in widgets:
                    effect = QGraphicsOpacityEffect(w)
                    effect.setOpacity(0.3)
                    w.setGraphicsEffect(effect)
                    self._dimmed.append(w)
            total += found
            # (una página sin ninguno, en gris; sin búsqueda, como siempre)
            bar.setTabTextColor(i, self.palette().color(self.palette().ColorGroup.Disabled,
                                                        self.palette().ColorRole.WindowText)
                                if (words or only is not None) and not found else QColor())
        if first is not None:
            i, page, widget = first
            current = tabs.widget(tabs.currentIndex())
            current_inner = current.widget() if isinstance(current, QScrollArea) else current
            # (se queda en la página de ahora si tiene alguno; si no, a la del primero)
            if not any(all(w in _plain(s) for w in words) for _ws, s in setting_items(current_inner)):
                tabs.setCurrentIndex(i)
                if isinstance(page, QScrollArea):
                    page.ensureWidgetVisible(widget)
        return total

    def _reset_shown_page(self, *_):
        self.reset_page(self.pages_tabs.currentIndex())

    # (the sections of the help, in the order of the pages: help/settings_LANG.html)
    HELP_SECTIONS = ("general", "appearance", "documents", "scrolling", "annotations", "ocr", "colours", "shortcuts",
                     "categories", "performance", "programs")

    def help_url(self, index: int | None = None):
        """The help of the settings (in the language of the interface, else English), at the section of page
        INDEX (the one shown, if None)."""
        from pathlib import Path

        from PySide6.QtCore import QUrl

        from ..core import interface

        folder = Path(__file__).resolve().parent.parent / "help"
        page = folder / f"settings_{interface.code()}.html"
        if not page.is_file():
            page = folder / "settings_en.html"
        index = self.pages_tabs.currentIndex() if index is None else index
        url = QUrl.fromLocalFile(str(page))
        if 0 <= index < len(self.HELP_SECTIONS):
            url.setFragment(self.HELP_SECTIONS[index])
        return url

    def show_help(self, *_) -> bool:
        """The help of the page shown, in the browser."""
        from PySide6.QtGui import QDesktopServices

        return QDesktopServices.openUrl(self.help_url())

    def showEvent(self, event):
        super().showEvent(event)
        # Lo cambiado en negrita, una vez a la vista (el diálogo con los valores de siempre se hace entonces)
        if self.__dict__.get("_bolded") is None:
            self._bolded = []
            from PySide6.QtCore import QTimer

            QTimer.singleShot(0, self, self.mark_changed)  # (with the dialog as context)

    def _watch(self, buttons: QDialogButtonBox):
        """Any change in any page turns Apply on (the buttons of the row at the bottom are not changes)."""
        from PySide6.QtWidgets import QAbstractButton, QKeySequenceEdit

        own = set(buttons.buttons())
        from PySide6.QtCore import QTimer

        # (y las negritas de lo cambiado, al poco: véase mark_changed)
        self._mark_timer = QTimer(self, singleShot=True, interval=300)
        self._mark_timer.timeout.connect(self.mark_changed)

        def changed(*_):
            self.apply_button.setEnabled(True)
            if self.__dict__.get("_bolded") is not None:  # (once shown: see showEvent)
                self._mark_timer.start()

        for w in self.findChildren(QCheckBox):
            if w is not self.only_changed:  # (a way of looking, not a setting)
                w.toggled.connect(changed)
        for w in self.findChildren(QComboBox):
            w.currentIndexChanged.connect(changed)
            if w.isEditable():
                w.editTextChanged.connect(changed)
        for w in self.findChildren(QLineEdit):
            w.textEdited.connect(changed)
        for w in self.findChildren(QSpinBox):
            w.valueChanged.connect(changed)
        for w in self.findChildren(QPlainTextEdit):
            w.textChanged.connect(changed)
        for w in self.findChildren(QKeySequenceEdit):
            w.keySequenceChanged.connect(changed)
        for w in self.findChildren(QTableWidget):
            w.itemChanged.connect(changed)
        for w in self.findChildren(QAbstractButton):
            if w not in own and not isinstance(w, QCheckBox) \
                    and w is not self.__dict__.get("reset_page_button") \
                    and w is not self.__dict__.get("help_button"):
                w.clicked.connect(changed)  # (los colores, Como era al principio...)

    def apply(self) -> bool:
        """Apply: the changes in effect, the window left open."""
        if not self.put_in_effect():
            return False
        self.applied = True
        self.apply_button.setEnabled(False)
        return True

    # ----------------------------------------------------------------- Appearance and Documents

    def _appearance_tab(self, window) -> QWidget:
        """The colours and the size of the interface, its language, the hints of the modes, and how the toolbars
        look (see appearance.py, toolbars.py)."""
        from ..core import interface
        from . import appearance
        from .toolbars import SIZES, STYLES

        page = QWidget()
        form = QFormLayout(page)
        self.theme = QComboBox()
        for key in appearance.THEMES:
            self.theme.addItem(tr(appearance.THEME_NAMES[key]), key)
        self.theme.setCurrentIndex(max(0, self.theme.findData(appearance.value("theme"))))
        form.addRow(tr("Theme:"), self.theme)
        # (the icon themes installed, after the desktop's and the program's own; a theme no longer there: the desktop's)
        self.icons = QComboBox()
        for key, name in appearance.ICON_CHOICES.items():
            self.icons.addItem(tr(name), key)
        installed = appearance.installed_icon_themes()
        if installed:
            self.icons.insertSeparator(self.icons.count())
        for key, name in installed:
            self.icons.addItem(name, key)
        self.icons.setCurrentIndex(max(0, self.icons.findData(appearance.value("icons"))))
        self.icons.setToolTip(tr("The icons of the buttons and menus: the desktop's icon theme, the program's own "
                                 "everywhere, or another icon theme installed"))
        form.addRow(tr("Icons:"), self.icons)
        self.scale = QComboBox()
        for percent in appearance.SCALES:
            self.scale.addItem(f"{percent} %", percent)
        self.scale.setCurrentIndex(max(0, self.scale.findData(int(appearance.value("scale") or 100))))
        self.scale.setToolTip(tr("The size of the letters of the menus, panels and dialogs"))
        form.addRow(tr("Interface size:"), self.scale)
        self.sharpness = QComboBox()
        for key, name in (("drawn", N_("As drawn")), ("sharper", N_("Sharper")), ("sharpest", N_("Sharpest"))):
            self.sharpness.addItem(tr(name), key)
        self.sharpness.setCurrentIndex(max(0, self.sharpness.findData(appearance.value("sharpness"))))
        self.sharpness.setToolTip(tr("The edges of letters and lines are drawn soft (they are not snapped to the "
                                     "pixels of the screen, as the desktop's own fonts are); sharper darkens them "
                                     "and makes them steeper, and pictures a little too"))
        form.addRow(tr("Text on the pages:"), self.sharpness)
        self.language = QComboBox()
        for code, name in interface.names().items():
            self.language.addItem(name, code)
        self.language.setCurrentIndex(max(0, self.language.findData(interface.code())))
        form.addRow(tr("Language:"), self.language)
        self.hints = QCheckBox(tr("Show a hint of what can be done when a mode is chosen"))
        self.hints.setChecked(bool(appearance.value("hints")))
        from .toolbars import with_key

        # (las teclas de las órdenes que se nombran, como son ahora en la ventana, si la hay)
        win = window
        self.hints.setToolTip(tr("Over the pages, for a few seconds; {command} shows it always",
                                 command=with_key(tr("Help > Tips for this mode"), getattr(win, "a_tips", None))))
        form.addRow("", self.hints)
        self.annot_panel = QCheckBox(tr("Show the Annotations panel when the mode Annotate is chosen"))
        self.annot_panel.setChecked(bool(appearance.value("annot_panel")))
        self.annot_panel.setToolTip(tr("Off, the panel stays hidden until {command} shows it",
                                       command=with_key(tr("View > Panels > Annotations panel"),
                                                        getattr(win, "a_panel", None))))
        form.addRow("", self.annot_panel)
        self.tooltips = QCheckBox(tr("Show tooltips: what a button, menu or field does, when the mouse rests on it"))
        self.tooltips.setChecked(bool(appearance.value("tooltips")))
        form.addRow("", self.tooltips)
        looks = window.looks() if window is not None and hasattr(window, "looks") else {}
        self.bar_style = QComboBox()
        for key, name, _ in STYLES:
            self.bar_style.addItem(tr(name), key)
        self.bar_style.setCurrentIndex(max(0, self.bar_style.findData(looks.get("style", "icons"))))
        self.bar_size = QComboBox()
        for px, name in SIZES:
            self.bar_size.addItem(tr(name), px)
        self.bar_size.setCurrentIndex(max(0, self.bar_size.findData(looks.get("size", 22))))
        self.bar_lock = QCheckBox(tr("Lock the toolbars"))
        self.bar_lock.setChecked(bool(looks.get("locked")))
        self._bars_before = (self.bar_style.currentData(), self.bar_size.currentData(), self.bar_lock.isChecked())
        form.addRow(tr("Toolbar button style:"), self.bar_style)
        form.addRow(tr("Toolbar icon size:"), self.bar_size)
        form.addRow("", self.bar_lock)
        return page

    def _ocr_tab(self, prefs) -> QWidget:
        """Everything of OCR: the languages (and the button that downloads others), and how the pages are read
        (core/ocr.py): turned first, the doubtful words checked and below what confidence, at what resolution,
        how tesseract cuts the page, how many pages at once."""
        from ..core import ocr as engine

        page = QWidget()
        form = QFormLayout(page)
        # Imported here, not at the top: finding the Tesseract languages runs a program, only worth it
        # when the dialog opens.
        from ..annotate import ocr

        self.ocr_language = QLineEdit(prefs.ocr_language)
        found = ocr.languages()
        self.ocr_language.setToolTip(tr("The languages of the text of scanned pages, as Tesseract names them; "
                                        "several with +: lat+eng") + "\n"
                                     + (tr("Installed: {languages}", languages=", ".join(found)) if found
                                        else tr("Tesseract is not installed: there is no OCR")))
        form.addRow(tr("OCR languages:"), self.ocr_language)
        # Qué hay instalado (y qué modelos mejores se han descargado), y el botón para descargar otros.
        self.ocr_found = QLabel()
        self.ocr_found.setWordWrap(True)
        self.ocr_found.setStyleSheet("color: palette(placeholder-text);")
        manage = QPushButton(tr("OCR languages…"))
        manage.setToolTip(tr("The languages tesseract can read here; download, update or remove its more "
                             "accurate models (and osd, to turn pages)"))
        manage.clicked.connect(self._manage_languages)
        form.addRow("", self.ocr_found)
        form.addRow("", manage)
        self._show_ocr()
        self.ocr_rotate = QCheckBox(tr("Turn the pages lying sideways or upside down"))
        self.ocr_rotate.setChecked(bool(config.get("ocr_rotate")))
        self.ocr_rotate.setToolTip(tr("Before reading them; it needs tesseract's orientation model (osd), which "
                                      "OCR languages… downloads"))
        form.addRow("", self.ocr_rotate)
        self.ocr_skip_blank = QCheckBox(tr("Skip blank pages"))
        self.ocr_skip_blank.setChecked(bool(config.get("ocr_skip_blank")))
        self.ocr_skip_blank.setToolTip(tr("A page with hardly any ink is not read: it goes faster, and tesseract "
                                          "doesn't take a stain for letters"))
        form.addRow("", self.ocr_skip_blank)
        # Limpiar la página antes de leerla (sobre todo escaneos torcidos o sucios); el escaneo no cambia
        self.ocr_deskew = QCheckBox(tr("Straighten small tilts (up to 5°)"))
        self.ocr_despeckle = QCheckBox(tr("Remove specks"))
        self.ocr_binarize = QCheckBox(tr("Make it black and white"))
        for box, key, tip in ((self.ocr_deskew, "ocr_deskew", tr("A page scanned a little askew is turned upright to "
                                                                     "be read; the words go back to where they are")),
                              (self.ocr_despeckle, "ocr_despeckle", tr("Dust and dots of the scan, which tesseract can "
                                                                       "take for letters or accents")),
                              (self.ocr_binarize, "ocr_binarize", tr("A grey or yellowed scan, faint letters: ink "
                                                                     "and paper parted at the best grey"))):
            box.setChecked(bool(config.get(key)))
            box.setToolTip(tip)
        form.addRow(tr("Before reading a page:"), self.ocr_deskew)
        form.addRow("", self.ocr_despeckle)
        form.addRow("", self.ocr_binarize)
        self.ocr_review = QCheckBox(tr("Check the doubtful words before the text is written"))
        self.ocr_review.setChecked(bool(config.get("ocr_review")))
        form.addRow("", self.ocr_review)
        self.ocr_doubtful = QSpinBox(minimum=1, maximum=100, suffix=" %")
        self.ocr_doubtful.setValue(engine.setting("ocr_doubtful", int(engine.DOUBTFUL)))
        self.ocr_doubtful.setToolTip(tr("A word read with less confidence than this is doubtful"))
        form.addRow(tr("Doubtful below:"), self.ocr_doubtful)
        # (más resolución: más lento, mejor con letra pequeña o escaneos pobres)
        self.ocr_dpi = QComboBox()
        for dpi in engine.DPIS:
            self.ocr_dpi.addItem(tr("{dpi} dots per inch", dpi=dpi), dpi)
        self.ocr_dpi.setCurrentIndex(max(0, self.ocr_dpi.findData(engine.setting("ocr_dpi", engine.DPI))))
        self.ocr_dpi.setToolTip(tr("The resolution the pages are read at: higher reads small or faint letters "
                                   "better, and takes longer"))
        form.addRow(tr("Read the pages at:"), self.ocr_dpi)
        self.ocr_psm = QComboBox()
        for psm, name in engine.LAYOUTS.items():
            self.ocr_psm.addItem(tr(name), psm)
        self.ocr_psm.setCurrentIndex(max(0, self.ocr_psm.findData(engine.setting("ocr_psm", 3))))
        self.ocr_psm.setToolTip(tr("How tesseract cuts the page into lines: try another when the text comes out "
                                   "in the wrong order or with gaps"))
        form.addRow(tr("The page is:"), self.ocr_psm)
        import os

        self.ocr_workers = QSpinBox(minimum=0, maximum=max(1, os.cpu_count() or 1))
        self.ocr_workers.setSpecialValueText(tr("As many as suit this computer"))
        self.ocr_workers.setValue(engine.setting("ocr_workers", 0))
        self.ocr_workers.setToolTip(tr("How many pages are read at once, each in a process of its own"))
        form.addRow(tr("Pages read at once:"), self.ocr_workers)
        # Las palabras propias: nombres, latín, grafías antiguas; tesseract las prefiere y nunca son dudosas
        self.ocr_words = QPlainTextEdit("\n".join(engine.user_words()))
        self.ocr_words.setPlaceholderText(tr("One on each line: names, Latin words, old spellings…"))
        self.ocr_words.setToolTip(tr("Words tesseract should know: it prefers them when it reads, and they are "
                                     "never doubtful. The review of doubtful words can add to them"))
        self.ocr_words.setFixedHeight(self.ocr_words.fontMetrics().lineSpacing() * 6)
        form.addRow(tr("My words:"), self.ocr_words)
        return page

    def _scrolling_tab(self) -> QWidget:
        """How the pages scroll: with the mouse wheel, with the touchpad, a screen at a time."""
        from . import appearance, performance
        from .scrolling import MAX_OVERLAP

        current = performance.settings()
        page = QWidget()
        form = QFormLayout(page)
        # La rueda del ratón: cuánto lleva cada muesca, si se desliza y cuánto, si acelera
        wheel = QLabel(tr("Mouse wheel"))
        wheel.setStyleSheet("font-weight: bold;")
        form.addRow(wheel)
        self.wheel_speed = QSpinBox(minimum=10, maximum=1000, singleStep=10, suffix=" %")
        self.wheel_speed.setValue(int(current.get("wheel_speed", 100)))
        self.wheel_speed.setToolTip(tr("How far a turn of the mouse wheel scrolls: 100 % is the desktop's usual "
                                       "distance"))
        form.addRow(tr("Speed of the wheel:"), self.wheel_speed)
        self.wheel_accel = QComboBox()
        for key, name in (("off", N_("Off")), ("some", N_("Some (up to twice as far)")),
                          ("more", N_("More (up to four times as far)"))):
            self.wheel_accel.addItem(tr(name), key)
        self.wheel_accel.setCurrentIndex(max(0, self.wheel_accel.findData(current.get("wheel_accel", "off"))))
        self.wheel_accel.setToolTip(tr("When the wheel is turned fast, each notch goes farther, so that a long "
                                       "document is crossed quickly; turned slowly, it goes as far as ever"))
        form.addRow(tr("Speed up when turned fast:"), self.wheel_accel)
        self.smooth_wheel = QCheckBox(tr("Glide instead of jumping"))
        self.smooth_wheel.setChecked(current.get("smooth_wheel", True))
        self.smooth_wheel.setToolTip(tr("A turn of the wheel, and Down a screen, scroll in a short animation; "
                                        "without it, at once"))
        form.addRow("", self.smooth_wheel)
        self.glide_ms = QSpinBox(minimum=30, maximum=1000, singleStep=10, suffix=" ms")
        self.glide_ms.setValue(int(current.get("glide_ms", 140)))
        self.glide_ms.setToolTip(tr("How long a turn of the wheel glides: longer is smoother, shorter is quicker"))
        form.addRow(tr("Length of the glide:"), self.glide_ms)
        # (sin deslizamiento, su duración no cuenta)
        self.glide_ms.setEnabled(self.smooth_wheel.isChecked())
        self.smooth_wheel.toggled.connect(self.glide_ms.setEnabled)
        # El panel táctil: su velocidad y su inercia
        pad = QLabel(tr("Touchpad"))
        pad.setStyleSheet("font-weight: bold;")
        form.addRow(pad)
        self.touchpad_speed = QSpinBox(minimum=10, maximum=1000, singleStep=10, suffix=" %")
        self.touchpad_speed.setValue(int(current.get("touchpad_speed", 100)))
        self.touchpad_speed.setToolTip(tr("How far a touchpad scrolls: 100 % follows the fingers exactly"))
        form.addRow(tr("Speed of the touchpad:"), self.touchpad_speed)
        self.touchpad_inertia = QCheckBox(tr("Keep going after the fingers leave it (inertia)"))
        self.touchpad_inertia.setChecked(current.get("touchpad_inertia", False))
        self.touchpad_inertia.setToolTip(tr("A quick stroke goes on scrolling, slowing down by itself; a touch "
                                            "of the touchpad, or the wheel, stops it"))
        form.addRow("", self.touchpad_inertia)
        # La tecla: lo que Bajar una pantalla deja a la vista de lo que se veía
        keys = QLabel(tr("Keyboard"))
        keys.setStyleSheet("font-weight: bold;")
        form.addRow(keys)
        self.overlap = QSpinBox(minimum=0, maximum=MAX_OVERLAP, suffix=" %")
        self.overlap.setValue(int(appearance.value("overlap") or 0))
        self.overlap.setToolTip(tr("How much of the window Down a screen and Up a screen (Shift+Page Down, "
                                   "Shift+Page Up) keep in sight, so that the last lines read are still there"))
        form.addRow(tr("Overlap when scrolling a screen:"), self.overlap)
        return page

    def _documents_tab(self) -> QWidget:
        """How documents open, what is remembered of them, links, the recent files, the file dialogs."""
        from . import appearance

        page = QWidget()
        form = QFormLayout(page)
        self.opening = QComboBox()
        for key, name in (("document", N_("As the document asks")), ("page", N_("The whole page")),
                          ("width", N_("The width of the page")), ("height", N_("The height of the page")),
                          ("visible", N_("The visible content of the page")), ("actual", N_("Actual size (100 %)"))):
            self.opening.addItem(tr(name), key)
        self.opening.setCurrentIndex(max(0, self.opening.findData(appearance.value("opening"))))
        self.opening.setToolTip(tr("The zoom of a document opened for the first time (one opened before opens "
                                   "where it was left, if that is remembered)"))
        form.addRow(tr("Default zoom:"), self.opening)
        self.places = QCheckBox(tr("Restore the last page, zoom and layout of each document"))
        self.places.setToolTip(tr("Its page and zoom, and whether its pages were one under another, two side by "
                                  "side, with their margins trimmed or the view turned"))
        self.places.setChecked(bool(appearance.value("places")))
        form.addRow("", self.places)
        # (la página siguiente a la misma altura, como en SumatraPDF: leer zoom en mano la parte baja de cada escaneo)
        self.keep_offset = QCheckBox(tr("Keep the place on the page when turning pages"))
        self.keep_offset.setToolTip(tr("Next page and Previous page show the new page at the same height and side "
                                       "as the one left, instead of its top: for reading zoomed in"))
        self.keep_offset.setChecked(bool(appearance.value("keep_offset")))
        form.addRow("", self.keep_offset)
        self.ask_links = QCheckBox(tr("Ask before opening a web or mail address"))
        self.ask_links.setChecked(bool(appearance.value("ask_links")))
        form.addRow("", self.ask_links)
        self.link_preview = QCheckBox(tr("Show a picture of where a link goes, with the pointer over it"))
        self.link_preview.setToolTip(tr("For the links inside the document: a note, a figure, a reference, "
                                        "without leaving the page"))
        self.link_preview.setChecked(bool(appearance.value("link_preview")))
        form.addRow("", self.link_preview)
        # El orden de las palabras para seleccionar y para el cursor de texto (core/readingorder.py)
        self.text_order = QComboBox()
        self.text_order.addItem(tr("By columns (one after the other)"), "columns")
        self.text_order.addItem(tr("As the file has it"), "file")
        self.text_order.setCurrentIndex(max(0, self.text_order.findData(appearance.value("text_order"))))
        self.text_order.setToolTip(tr("The order in which text is selected, copied and gone through with the caret. "
                                      "By columns: a page in two columns reads one column, then the other, "
                                      "whatever order the file keeps its text in"))
        form.addRow(tr("Order of the text:"), self.text_order)
        # La herramienta al entrar en un modo y tras Esc (window.default_tool)
        self.default_tool = QComboBox()
        for tool in ("selecttext", "select", "hand"):
            self.default_tool.addItem(tr(ACTION_NAMES[tool]), tool)
        self.default_tool.setCurrentIndex(max(0, self.default_tool.findData(appearance.value("default_tool"))))
        self.default_tool.setToolTip(tr("The tool chosen when a document opens or a mode is entered, and after "
                                        "Escape leaves a tool that draws (in Read, Select gives the Hand; Redact "
                                        "and Foliate choose their own)"))
        form.addRow(tr("Default tool:"), self.default_tool)
        from . import lookup

        # Los sitios donde buscar el texto seleccionado, uno por línea: nombre | dirección con {q}
        self.lookup = QPlainTextEdit("\n".join(f"{n} | {a}" for n, a in lookup.sites()))
        self.lookup.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.lookup.setFixedHeight(self.lookup.fontMetrics().lineSpacing() * 7)
        self.lookup.setToolTip(tr("One site on each line: its name, a bar, and its address, with {q} where the "
                                  "text goes. They are in the menu of the text selected, in Look up"))
        restore = QPushButton(tr("Restore the usual sites"))
        restore.clicked.connect(lambda: self.lookup.setPlainText("\n".join(lookup.SITES)))
        form.addRow(tr("Look up the selection in:"), self.lookup)
        form.addRow("", restore)
        self._ask_rows(form)
        self.recent = QSpinBox(minimum=0, maximum=30)
        self.recent.setValue(int(appearance.value("recent") or 0))
        self.recent.setSpecialValueText(tr("none"))
        form.addRow(tr("Recent files to keep:"), self.recent)
        clear = QPushButton(tr("Clear recent files"))
        clear.clicked.connect(self._clear_recent)
        form.addRow("", clear)
        # SyncTeX: el editor que abre la fuente LaTeX (un nombre conocido, o una orden con {file} y {line})
        from ..core import synctex

        self.synctex_editor = QComboBox()
        self.synctex_editor.setEditable(True)
        self.synctex_editor.addItem(tr("Automatic (one that is installed)"), "")
        for name in synctex.EDITORS:
            self.synctex_editor.addItem(name, name)
        current = str(appearance.value("synctex_editor") or "")
        found = self.synctex_editor.findData(current)
        if found >= 0:
            self.synctex_editor.setCurrentIndex(found)
        else:
            self.synctex_editor.setEditText(current)
        self.synctex_editor.setToolTip(tr("Ctrl+Shift+click on a PDF made by LaTeX with -synctex=1 opens this editor "
                                          "at the line of the source. A command of your own: {file} and {line} "
                                          "become the file and the line"))
        form.addRow(tr("Editor for SyncTeX:"), self.synctex_editor)
        # (una ventana sin documento muestra los recientes con su primera página: startscreen.py)
        self.start_screen = QCheckBox(tr("Show the recent files in a window with no document"))
        self.start_screen.setChecked(bool(appearance.value("start_screen")))
        self.start_screen.setToolTip(tr("Each with a picture of its first page, its title and its author; a click "
                                        "opens it"))
        form.addRow("", self.start_screen)
        # (los PDF de la web, examinados con ClamAV antes de abrirse: core/virus.py)
        self.scan_downloads = QCheckBox(tr("Scan PDFs from the web with ClamAV before opening them"))
        self.scan_downloads.setChecked(bool(appearance.value("scan_downloads")))
        self.scan_downloads.setToolTip(tr("File > Open online PDF: the file is scanned once downloaded; one that "
                                          "ClamAV finds a threat in is deleted, and one that could not be scanned "
                                          "is kept but not opened"))
        form.addRow("", self.scan_downloads)
        self.dialogs = QComboBox()
        for key, name in (("last", N_("The last folder used")), ("document", N_("The folder of the document"))):
            self.dialogs.addItem(tr(name), key)
        self.dialogs.setCurrentIndex(max(0, self.dialogs.findData(appearance.value("dialogs"))))
        form.addRow(tr("Open and save dialogs start in:"), self.dialogs)
        return page

    def _lookup_value(self):
        """The sites to look up in, as the settings keep them: None if they are the usual ones."""
        from . import lookup

        lines = [line.strip() for line in self.lookup.toPlainText().splitlines() if line.strip()]
        # (iguales a los de siempre, aunque cambien los espacios: no se guardan, y siguen a los que vengan)
        return None if lookup.parse(lines) == lookup.parse(lookup.SITES) else lines

    def _annotations_tab(self, window) -> QWidget:
        """Where the annotations are saved: those of the document open (WINDOW's), those of the documents
        without a separate file yet, and whether those files are hidden (see gui/storing.py)."""
        from .storing import default_storage

        page = QWidget()
        form = QFormLayout(page)
        # (la del documento abierto no está aquí: es el botón Anotaciones en un archivo aparte, de la ventana)
        self.apart_default = QCheckBox(tr("Save those of new documents in a separate file"))
        self.apart_default.setChecked(default_storage() == "file")
        self.apart_default.setToolTip(tr("For documents that have no separate file of annotations yet "
                                         "(NAME.pdf.pdfnotes); unchecked, their annotations are saved in the PDF "
                                         "itself. One that has the file is always saved there"))
        form.addRow("", self.apart_default)
        self.hide_notes = QCheckBox(tr("Hide the separate files of annotations"))
        self.hide_notes.setChecked(bool(config.get("hide_notes")))
        self.hide_notes.setToolTip(tr("Name them .NAME.pdf.pdfnotes, which Linux and macOS hide, and mark them "
                                      "hidden on Windows; a file already saved changes at its next save"))
        form.addRow("", self.hide_notes)
        # Los archivos para imprenta: cuáles cuentan (gui/pressing.py)
        from .pressing import PRESS_MODES, press_mode

        self.press_files = QComboBox()
        for key, name in PRESS_MODES.items():
            self.press_files.addItem(tr(name), key)
        self.press_files.setCurrentIndex(max(0, self.press_files.findData(press_mode())))
        self.press_files.setToolTip(tr("In a file for print, the annotations are kept in a separate file, so that "
                                       "the PDF is not changed, and what changes the content of its pages asks "
                                       "first. Spot colours and bleed are also in many books from publishers"))
        form.addRow(tr("Files for print:"), self.press_files)
        # La ortografía de lo escrito en las anotaciones (core/spelling.py; sin enchant, desactivada)
        from ..core import spelling

        self.spell_check = QCheckBox(tr("Underline misspelt words in what I write"))
        self.spell_check.setChecked(bool(config.get("spell_check")))
        self.spell_check.setToolTip(tr("In comments, notes and text boxes: the right click on an underlined word "
                                       "offers the suggestions of the dictionary"))
        self.spell_language = QComboBox()
        self.spell_language.addItem(tr("Automatic (the language of the interface)"), "")
        for name in spelling.languages():
            self.spell_language.addItem(name, name)
        found = self.spell_language.findData(str(config.get("spell_language") or ""))
        self.spell_language.setCurrentIndex(max(0, found))
        if not spelling.available():
            # (sin enchant o sin diccionarios: se dice por qué, y no se puede activar)
            self.spell_check.setEnabled(False)
            self.spell_language.setEnabled(False)
            self.spell_check.setToolTip(tr("Needs enchant (pyenchant) and a dictionary: on Fedora, the packages "
                                           "python3-enchant and hunspell-es, hunspell-en…"))
        form.addRow(tr("Spelling:"), self.spell_check)
        form.addRow(tr("Dictionary:"), self.spell_language)
        # Comentarios propios, que el clic derecho de la página pone como notas (los que se repiten al corregir)
        self.snippets = QPlainTextEdit("\n".join(snippets()))
        self.snippets.setPlaceholderText(tr("One on each line: Source?, Cite the edition, Good point…"))
        self.snippets.setToolTip(tr("Comments you write often: the right click on a page puts one as a note "
                                    "there (Add a comment here)"))
        self.snippets.setFixedHeight(self.snippets.fontMetrics().lineSpacing() * 6)
        form.addRow(tr("My comments:"), self.snippets)
        # El lápiz y los trazos a mano, en esta página con lo demás de las anotaciones
        heading = QLabel(tr("The pen"))
        font = heading.font()
        font.setBold(True)
        heading.setFont(font)
        form.addRow(heading)
        self._pen_rows(form)
        return page

    def _pen_rows(self, form: QFormLayout):
        """The settings of the pen (and of the strokes drawn by hand), on the page Annotations."""
        self.pen_pressure = QComboBox()
        for key, name in settings.PEN_PRESSURE.items():
            self.pen_pressure.addItem(tr(name), key)
        # Un valor guardado que ya no existe (de otra versión) cae en la primera opción.
        self.pen_pressure.setCurrentIndex(max(self.pen_pressure.findData(self.prefs.pen_pressure), 0))
        self.pen_pressure.setToolTip(tr("For drawing with the pen of a tablet; its eraser end always erases"))
        form.addRow(tr("Pen pressure:"), self.pen_pressure)
        self.pen_curve = QComboBox()
        for key, name in settings.PEN_CURVES.items():
            self.pen_curve.addItem(tr(name), key)
        self.pen_curve.setCurrentIndex(max(self.pen_curve.findData(self.prefs.pen_curve), 0))
        form.addRow(tr("Pen touch:"), self.pen_curve)
        self.pen_button = QComboBox()
        for key, name in settings.PEN_BUTTON.items():
            self.pen_button.addItem(tr(name), key)
        self.pen_button.setCurrentIndex(max(self.pen_button.findData(self.prefs.pen_button), 0))
        form.addRow(tr("Pen side button:"), self.pen_button)
        # (el estabilizador del trazo: la línea sigue al lápiz a una distancia, como una cuerda; canvas.STEADY)
        self.pen_steady = QComboBox()
        for key, name in (("off", N_("Off: the stroke as it is drawn")), ("some", N_("A little")),
                          ("more", N_("More (the line follows the pen from farther behind)"))):
            self.pen_steady.addItem(tr(name), key)
        self.pen_steady.setCurrentIndex(max(0, self.pen_steady.findData(str(config.get("pen_steady")))))
        self.pen_steady.setToolTip(tr("A steadier line for the tools Freehand and Freehand highlight, with the "
                                      "mouse or a pen: the line follows the pointer a little behind it, as a "
                                      "string pulled along, and leaves out the trembling of the hand"))
        form.addRow(tr("Steady the stroke:"), self.pen_steady)

    def _keep_annotations(self):
        """The settings of the page Annotations kept; the document open switched, if asked (it may ask whether
        the PDF keeps its own annotations: cancelled, the box shows again how they are saved)."""
        from .storing import default_storage

        try:
            if self.apart_default.isChecked() != (default_storage() == "file"):
                config.set("annot_storage", "file" if self.apart_default.isChecked() else "pdf")
            if self.hide_notes.isChecked() != bool(config.get("hide_notes")):
                config.set("hide_notes", self.hide_notes.isChecked())
            from .pressing import press_mode

            if self.press_files.currentData() != press_mode():
                config.set("press_files", self.press_files.currentData())
        except (OSError, config.ConfigError) as e:
            QMessageBox.warning(self, tr("Settings"), tr("Could not keep the setting: {error}", error=e))

    def _ask_rows(self, form: QFormLayout):
        """Ask about the selection (core/ask.py): off at first; the address of a model server and its model."""
        from ..core import ask
        from . import appearance

        self.ask_enabled = QCheckBox(tr("Ask a language model about the text selected"))
        self.ask_enabled.setChecked(bool(appearance.value("ask_enabled")))
        self.ask_enabled.setToolTip(tr("Explain, translate, summarise the selection, or ask about it, in its "
                                       "menu. Off at first: the text goes only where the address says"))
        self.ask_address = QComboBox()
        self.ask_address.setEditable(True)
        for name, address in (("Ollama", ask.ADDRESSES["ollama"]), ("LM Studio", ask.ADDRESSES["lmstudio"]),
                              ("llama.cpp", ask.ADDRESSES["llamacpp"])):
            self.ask_address.addItem(f"{address}  ({name})", address)
        self.ask_address.setEditText(str(appearance.value("ask_address") or ask.ADDRESSES["ollama"]))
        self.ask_address.activated.connect(lambda i: self.ask_address.setEditText(self.ask_address.itemData(i)))
        self.ask_model = QComboBox()
        self.ask_model.setEditable(True)
        self.ask_model.setEditText(str(appearance.value("ask_model") or ""))
        find = QPushButton(tr("Find the models"))
        find.setToolTip(tr("Ask the server which models it has"))
        find.clicked.connect(self._find_models)
        self.ask_where = QLabel()
        self.ask_where.setWordWrap(True)
        self.ask_address.editTextChanged.connect(self._ask_where)
        row = QHBoxLayout()
        row.addWidget(self.ask_model, 1)
        row.addWidget(find)
        form.addRow(tr("Ask about the selection:"), self.ask_enabled)
        form.addRow(tr("Address of the server:"), self.ask_address)
        form.addRow(tr("Model:"), row)
        form.addRow("", self.ask_where)
        self._ask_where()

    def _ask_where(self):
        from ..core import ask

        address = self.ask_address.currentText().strip()
        if ask.is_local(address):
            self.ask_where.setText(tr("On this computer: the text selected doesn't leave it."))
            self.ask_where.setStyleSheet("")
        else:
            self.ask_where.setText(tr("Not on this computer: the text selected will be sent to {address}.",
                                      address=address))
            self.ask_where.setStyleSheet("color: #c62828;")

    def _find_models(self) -> list[str]:
        from ..core import ask

        try:
            found = ask.models(self.ask_address.currentText().strip())
        except ask.AskError as e:
            QMessageBox.warning(self, tr("Ask about the selection"), str(e))
            return []
        current = self.ask_model.currentText()
        self.ask_model.clear()
        self.ask_model.addItems(found)
        self.ask_model.setEditText(current if current in found or not found else found[0])
        return found

    def _synctex_value(self) -> str:
        """The editor chosen: a known name, '' (automatic), or the command written."""
        box = self.synctex_editor
        text = box.currentText().strip()
        if box.currentIndex() >= 0 and text == box.itemText(box.currentIndex()):
            return box.currentData() or ""
        return text

    def _clear_recent(self):
        from .window import _WINDOWS

        for win in _WINDOWS:
            win.clear_recent()

    def _keep_appearance(self) -> bool:
        """The settings of Appearance and Documents kept and applied (to every window). Whether the language
        changed (the windows are then built again, after the dialog)."""
        from ..core import interface
        from . import appearance
        from .window import _WINDOWS

        values = {"theme": self.theme.currentData(), "icons": self.icons.currentData(),
                  "scale": self.scale.currentData(),
                  "sharpness": self.sharpness.currentData(),
                  "hints": self.hints.isChecked(), "tooltips": self.tooltips.isChecked(),
                  "annot_panel": self.annot_panel.isChecked(),
                  "opening": self.opening.currentData(),
                  "places": self.places.isChecked(), "ask_links": self.ask_links.isChecked(),
                  "overlap": self.overlap.value(), "lookup": self._lookup_value(),
                  "keep_offset": self.keep_offset.isChecked(),
                  "link_preview": self.link_preview.isChecked(), "text_order": self.text_order.currentData(),
                  "default_tool": self.default_tool.currentData(),
                  "recent": self.recent.value(), "dialogs": self.dialogs.currentData(),
                  "start_screen": self.start_screen.isChecked(), "scan_downloads": self.scan_downloads.isChecked(), "synctex_editor": self._synctex_value(),
                  "ask_enabled": self.ask_enabled.isChecked(),
                  "ask_address": self.ask_address.currentText().strip(),
                  "ask_model": self.ask_model.currentText().strip()}
        changed = {k: v for k, v in values.items() if v != appearance.value(k)}
        if changed:
            try:
                config.set_many(changed)
            except OSError as e:
                QMessageBox.warning(self, tr("Settings"), tr("Could not keep the setting: {error}", error=e))
        if "text_order" in changed:
            for win in _WINDOWS:  # (the words read again, in the new order)
                win.canvas.set_text_order(changed["text_order"])
        if "start_screen" in changed or "recent" in changed:
            for win in _WINDOWS:  # (the windows with no document: shown or hidden now)
                win.show_start()
        if "theme" in changed:
            appearance.apply_theme()  # (and the icons: see apply_icons)
        elif "icons" in changed:
            appearance.apply_icons()
        if "scale" in changed:
            appearance.apply_scale()
        if "tooltips" in changed:
            appearance.apply_tooltips()
        if "sharpness" in changed and appearance.apply_sharpness():
            for win in _WINDOWS:  # (drawn again, with the text as sharp as chosen)
                win.redraw_pages()
        if "recent" in changed:
            for win in _WINDOWS:
                win._recent_menu()
        bars = (self.bar_style.currentData(), self.bar_size.currentData(), self.bar_lock.isChecked())
        if bars != self._bars_before:
            for win in [w for w in _WINDOWS if hasattr(w, "set_bar_look")] or [self.parent()]:
                if win is None:
                    continue
                win.set_bar_look(None, style=bars[0], size=bars[1])
                win.set_bars_locked(bars[2])
        return self.language.currentData() != interface.code()

    def _usual_colours(self):
        # zip relies on the palette rows being made from the same PALETTE, in the same order.
        for (button, edit), (color, _, meaning) in zip(self.palette_rows, settings.PALETTE):
            button.set_color(color)
            edit.setText(tr(meaning) if meaning else "")

    def _categories(self) -> tuple[str, ...] | None:
        """The categories written (None if they are the usual ones)."""
        names = []
        for line in self.categories.toPlainText().splitlines():
            # El punto y coma separa las categorías al guardarlas en la configuración: dentro de un nombre se
            # cambia por una coma.
            name = " ".join(line.replace(";", ",").split())
            if name and name not in names:
                names.append(name)
        # Si coinciden con las de fábrica se guarda None, para que sigan traduciéndose al cambiar de idioma.
        return None if names == settings.Settings().category_list() else tuple(names)

    def _usual_keys(self):
        self.key_profile.setCurrentIndex(max(0, self.key_profile.findData("usual")))
        self._profile_chosen()

    def _profile_chosen(self, *_):
        """The table filled with the keys of the profile chosen (gui/keyprofiles.py)."""
        from . import keyprofiles

        usual = dict(settings.SHORTCUTS) | dict(self.command_usual)
        keys = keyprofiles.keys(self.key_profile.currentData() or "usual", usual)
        for action, edit in self.key_edits.items():
            edit.setKeySequence(QKeySequence(keys.get(action, "")))
        for name, edit in self.command_edits.items():
            edit.setKeySequence(QKeySequence(keys.get(name, "")))

    def _key_rows(self) -> list[tuple[str, str, str, str]]:
        """(id, name shown, key, usual key) of every row of the page Shortcuts."""
        rows = [(a, action_name(a), _portable(e), settings.SHORTCUTS[a]) for a, e in self.key_edits.items()]
        start = len(settings.SHORTCUTS)
        for i, (name, edit) in enumerate(self.command_edits.items()):
            rows.append((name, self.keys.item(start + i, 0).text(), _portable(edit), self.command_usual[name]))
        return rows

    def _filter_keys(self, text: str):
        """Only the rows whose command or key holds TEXT."""
        text = text.strip().lower()
        for row, (_id, name, key, _usual) in enumerate(self._key_rows()):
            self.keys.setRowHidden(row, bool(text) and text not in name.lower() and text not in key.lower())

    def _mark_conflicts(self, *_):
        """The rows whose key is also another's, in red, saying whose (as one types)."""
        rows = self._key_rows()
        owners: dict[str, list[int]] = {}
        for row, (_id, _name, key, _usual) in enumerate(rows):
            if key:
                owners.setdefault(key, []).append(row)
        for row, (_id, _name, key, _usual) in enumerate(rows):
            item = self.keys.item(row, 0)
            others = [rows[r][1] for r in owners.get(key, []) if r != row] if key else []
            item.setForeground(QBrush(QColor(200, 40, 40)) if others else QBrush())
            item.setToolTip(tr("{key} is also the shortcut of: {actions}", key=key, actions=", ".join(others))
                            if others else "")
    def check_configuration(self, window=None):
        """The check of the configuration (gui/health_dialog.py), with the shortcuts of WINDOW."""
        from .health_dialog import HealthDialog

        HealthDialog(window, self).exec()

    def shortcuts(self) -> dict[str, str]:
        # PortableText: the same text on every system and language, as it is saved.
        return {action: _portable(edit) for action, edit in self.key_edits.items()}

    def command_keys(self) -> dict[str, str]:
        """{action name: key} of the commands of the menus, as the page shows them."""
        return {name: _portable(edit) for name, edit in self.command_edits.items()}

    def conflicts(self) -> list[tuple[str, str, str]]:
        """(key, id, id) of each key given to two rows, if one of them was changed (some keys of the program
        are shared on purpose by actions of different modes: those are left alone)."""
        seen: dict[str, tuple[str, bool]] = {}
        out = []
        for ident, _name, key, usual in self._key_rows():
            if not key:
                continue
            if key in seen and (seen[key][1] or key != usual):
                out.append((key, seen[key][0], ident))
            seen.setdefault(key, (ident, key != usual))
        return out

    def accept(self):
        if self.put_in_effect():
            super().accept()

    def _programs_tab(self) -> QWidget:
        """Settings > Programs: where each outside program is (core/programs.py); empty, the one of the PATH,
        which the field shows in grey."""
        from ..core import programs

        page = QWidget()
        form = QFormLayout(page)
        intro = QLabel(tr("The outside programs py-pdftools uses. Leave a field empty to use the one found in the "
                          "PATH (shown in grey), or choose another."))
        intro.setWordWrap(True)
        form.addRow(intro)
        given = programs.chosen()
        self.program_paths: dict[str, QLineEdit] = {}
        for ident, (name, names, use) in programs.PROGRAMS.items():
            edit = QLineEdit(given.get(ident, ""))
            # (el que se usaría sin ruta: el del PATH, o que no se encontró)
            found = shutil.which(names[0]) or next((p for p in map(shutil.which, names) if p), None)
            edit.setPlaceholderText(found or tr("not found"))
            edit.setToolTip(tr(use))
            edit.setClearButtonEnabled(True)
            choose = QPushButton(tr("Choose…"))
            choose.clicked.connect(lambda _=False, e=edit, n=name: self._choose_program(e, n))
            row = QHBoxLayout()
            row.addWidget(edit, 1)
            row.addWidget(choose)
            form.addRow(f"{name}:", row)
            self.program_paths[ident] = edit
        return page

    def _choose_program(self, edit: QLineEdit, name: str):
        from PySide6.QtWidgets import QFileDialog

        start = edit.text() or edit.placeholderText()
        path, _ = QFileDialog.getOpenFileName(self, tr("Where {name} is", name=name),
                                              start if os.path.sep in start else os.path.expanduser("~"))
        if path:
            edit.setText(path)

    def put_in_effect(self) -> bool:
        """Keep the settings chosen and put them in effect (OK and Apply); False if they can't be (two actions
        with one shortcut), and then the window stays open."""
        clash = self.conflicts()
        if clash:
            key, a, b = clash[0]
            names = {ident: name for ident, name, _k, _u in self._key_rows()}
            QMessageBox.warning(self, tr("Shortcuts"), tr("{key} is the shortcut of two actions: {first} and "
                                                          "{second}. Give another to one of them.", key=key,
                                                          first=names[a], second=names[b]))
            return False
        # (el juego de teclas del que se partió, para mostrarlo la próxima vez)
        try:
            config.set("key_profile", self.key_profile.currentData() or "usual")
        except OSError:
            pass
        # (los programas de fuera: guardados, y buscados de nuevo)
        from ..core import programs

        try:
            programs.save({k: e.text() for k, e in self.program_paths.items()})
        except OSError:
            pass
        if self.window_ is not None:
            from . import commandkeys

            # (las teclas de las órdenes: guardadas, y en efecto en todas las ventanas abiertas)
            try:
                commandkeys.save(self.command_keys(), self.window_)
            except OSError:
                pass
            from .window import _WINDOWS

            for win in list(_WINDOWS):
                if win is not self.window_:
                    commandkeys.apply(win)
        # (performance: kept in the configuration file, and in effect at once)
        from . import performance

        values = {"memory": self.memory.currentData(), "transparency": self.transparency.isChecked(),
                  "text_antialias": self.text_antialias.isChecked(),
                  "graphics_antialias": self.graphics_antialias.isChecked(), "thin_lines": self.thin_lines.isChecked(),
                  "smooth": self.smooth.isChecked(),
                  "thumb_cache": self.thumb_cache.isChecked(), "wheel_speed": self.wheel_speed.value(),
                  "touchpad_speed": self.touchpad_speed.value(), "glide_ms": self.glide_ms.value(),
                  "smooth_wheel": self.smooth_wheel.isChecked(), "wheel_accel": self.wheel_accel.currentData(),
                  "touchpad_inertia": self.touchpad_inertia.isChecked()}
        before = performance.settings()
        # (de esta vez: lo que la ventana debe dibujar de nuevo; guardar las miniaturas en el disco no cambia nada
        # de lo dibujado)
        # (ni el desplazamiento: no cambia lo dibujado)
        quiet = ("thumb_cache", "wheel_speed", "touchpad_speed", "glide_ms", "smooth_wheel", "wheel_accel",
                 "touchpad_inertia")
        self.performance_changed = {k: v for k, v in values.items() if k not in quiet} != \
            {k: v for k, v in before.items() if k not in quiet}
        if values != before:
            try:
                config.set_many({k: v for k, v in values.items() if v != before[k]})
            except OSError as e:
                QMessageBox.warning(self, tr("Settings"), tr("Could not keep the setting: {error}", error=e))
            performance.apply(values)
        try:
            if self.reopen.isChecked() != bool(config.get("reopen")):
                config.set("reopen", self.reopen.isChecked())
            if self.whats_new.isChecked() != bool(config.get("whats_new_notice")):
                config.set("whats_new_notice", self.whats_new.isChecked())
            if self.tabs.isChecked() != bool(config.get("tabs")):
                config.set("tabs", self.tabs.isChecked())
            if self.reload.isChecked() != bool(config.get("reload")):
                config.set("reload", self.reload.isChecked())
            if self.gpu.isChecked() != bool(config.get("gpu")):
                config.set("gpu", self.gpu.isChecked())
            if self.ask_backend.isChecked() != bool(config.get("ask_backend")):
                config.set("ask_backend", self.ask_backend.isChecked())
            backend = self.backend.currentData()
            if backend != config.get("backend"):
                config.set("backend", backend)
                from .window import _WINDOWS

                for win in _WINDOWS:  # (every document open, drawn anew with it)
                    if hasattr(win, "set_backend"):
                        win.set_backend(backend)
            # (Settings > OCR: kept for the panel of the mode OCR, the searchable copies and the command)
            ocr_values = {"ocr_rotate": self.ocr_rotate.isChecked(), "ocr_review": self.ocr_review.isChecked(),
                          "ocr_doubtful": self.ocr_doubtful.value(), "ocr_dpi": self.ocr_dpi.currentData(),
                          "ocr_psm": self.ocr_psm.currentData(), "ocr_workers": self.ocr_workers.value(),
                          "ocr_skip_blank": self.ocr_skip_blank.isChecked(),
                          "ocr_deskew": self.ocr_deskew.isChecked(), "ocr_despeckle": self.ocr_despeckle.isChecked(),
                          "ocr_binarize": self.ocr_binarize.isChecked()}
            changed = {k: v for k, v in ocr_values.items() if v != config.get(k)}
            if changed:
                config.set_many(changed)
            from ..core import ocr as engine

            words = [w.strip() for w in self.ocr_words.toPlainText().splitlines() if w.strip()]
            if words != engine.user_words():
                engine.save_user_words(words)
            comments = [line.strip() for line in self.snippets.toPlainText().splitlines() if line.strip()]
            if comments != snippets():
                config.set("snippets", comments or None)
            if self.pen_steady.currentData() != config.get("pen_steady"):
                config.set("pen_steady", self.pen_steady.currentData())
            spell = {"spell_check": self.spell_check.isChecked(), "spell_language": self.spell_language.currentData()}
            if any(v != config.get(k) for k, v in spell.items()):
                config.set_many(spell)
                from .spellcheck import refresh_all

                refresh_all()  # (the editors open, checked again with the new dictionary)
            if self.selection_bar.isChecked() != bool(config.get("selection_bar")):
                config.set("selection_bar", self.selection_bar.isChecked())
            if self.warn_many.isChecked() != bool(config.get("warn_many")):
                config.set("warn_many", self.warn_many.isChecked())
            if self.open_mode.currentData() != config.get("open_mode"):
                config.set("open_mode", self.open_mode.currentData())
            if self.lone_tab.isChecked() != bool(config.get("lone_tab")):
                config.set("lone_tab", self.lone_tab.isChecked())
                from .tabs import apply_tab_bars

                apply_tab_bars()  # (en efecto enseguida, en todas las ventanas de pestañas)
        except (OSError, config.ConfigError) as e:
            QMessageBox.warning(self, tr("Settings"), tr("Could not keep the setting: {error}", error=e))
        # (running in the background: kept in the configuration file, and in effect at once)
        from . import background, instance

        try:
            if self.quit_all.isChecked() != bool(config.get("quit_ends_all")):
                config.set("quit_ends_all", self.quit_all.isChecked())
            if self.tray_recent.value() != config.get("tray_recent"):
                config.set("tray_recent", self.tray_recent.value())
        except (OSError, config.ConfigError) as e:
            QMessageBox.warning(self, tr("Settings"), tr("Could not keep the setting: {error}", error=e))

        on = self.background.isChecked()
        if on != instance.enabled():
            try:
                config.set("background", on)
            except OSError as e:
                QMessageBox.warning(self, tr("Settings"), tr("Could not keep the setting: {error}", error=e))
            else:
                background(on)
        # (el idioma: si cambió alguna vez, aunque fuera con Aplicar, la ventana se rehace al cerrarse el diálogo)
        self.language_changed = self._keep_appearance() or self.language_changed
        from . import autostart

        if self.login.isChecked() != autostart.enabled():
            try:
                autostart.enable(self.login.isChecked())
            except OSError as e:
                QMessageBox.warning(self, tr("Settings"), tr("Could not keep the setting: {error}", error=e))
        self._keep_annotations()
        if self.on_apply is not None:
            self.on_apply(self)
        return True

    def settings(self) -> settings.Settings:
        # Se limitan a 200 caracteres el autor y los significados: van a cada anotación y al archivo de
        # configuración.
        author = " ".join(self.author.text().split())[:200]
        palette = []
        for i, (button, edit) in enumerate(self.palette_rows):
            color, text = button.color, " ".join(edit.text().split())[:200]
            usual_color, _, usual_meaning = settings.PALETTE[i]
            # Un color que sigue como el de fábrica guarda None como significado, de modo que se traduzca
            # en otro idioma.
            same = color == usual_color and text == (tr(usual_meaning) if usual_meaning else "")
            palette.append((color, None if same else text))
        prefs = dataclasses.replace(self.prefs, author=author, autosave=self.autosave.value(),
                                    ocr_language=self._ocr_language(),
                                    pen_pressure=self.pen_pressure.currentData(),
                                    pen_curve=self.pen_curve.currentData(),
                                    pen_button=self.pen_button.currentData(),
                                    categories=self._categories(),
                                    palette=tuple(palette), shortcuts=tuple(self.shortcuts().items()))
        if self.reset.isChecked():
            # Resetting the tools replaces only their styles; the rest of the settings stay as the dialog left them.
            prefs = dataclasses.replace(prefs, styles=settings.DEFAULTS.styles)
        return prefs

    def _show_ocr(self):
        """Tesseract's version, and its languages (the better models marked)."""
        from ..core import ocr

        if not ocr.available():
            self.ocr_found.setText(tr("Tesseract is not installed: there is no OCR"))
            return
        names = [f"{n}{' ★' if ocr.better(n) else ''}" for n in ocr.languages()]
        self.ocr_found.setText(tr("Tesseract {version}: {languages}", version=ocr.version(),
                                  languages=", ".join(names) or tr("no language")) + "  "
                               + (tr("(★ better model; pages can be turned)") if ocr.has_osd()
                                  else tr("(★ better model; osd, to turn pages, is not there)")))

    def _manage_languages(self):
        """The languages of OCR (see ocr_languages.py); then what is there now."""
        from .ocr_languages import LanguagesDialog

        LanguagesDialog(self).exec()
        self._show_ocr()

    def _ocr_language(self) -> str:
        # Commas and spaces are accepted as separators and turned into Tesseract's +; an invalid result
        # keeps the language set before.
        text = "+".join(self.ocr_language.text().replace(",", "+").split()).strip("+")
        return text if settings.valid("ocr_language", text) else self.prefs.ocr_language
