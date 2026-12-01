"""Los iconos propios del programa (icons/actions/*.svg), para cuando el tema de iconos del escritorio no trae
uno con ese nombre: cada uno se dibuja desde su SVG en el momento de mostrarse, con los colores de la interfaz
de ese momento. Sobre un fondo oscuro, sus trazos oscuros (el gris de las líneas, el casi negro, el azul
marino de Firma) cambian por otros claros; así el icono se lee en los dos temas, y cambia con ellos sin
volver a cargarse."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QByteArray, QRect, QSize, Qt
from PySide6.QtGui import QGuiApplication, QIcon, QIconEngine, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer

# Colores oscuros de los SVG propios y los que los sustituyen sobre un fondo oscuro. El gris secundario
# (#9ca3af) se oscurece un poco: el principal se aclara más que él, y deben seguir distinguiéndose.
DARK = {"#6b7280": "#b4bac5", "#9ca3af": "#7d8593", "#1d1f24": "#eceff4", "#374151": "#dde1e8",
        "#4b5563": "#c9ced6", "#1a237e": "#a5b4fc", "#2e7d32": "#5cb860", "#c62828": "#ef5350"}
# (dark marks on a light fill of the icon itself stay as they are: the letters on Highlight's yellow)
ON_FILL = {"draw-highlight": {"#1d1f24"}, "highlight-area": {"#4b5563"}}
OWN_ONLY = False  # (the setting icons is 'own': the program's icons, even where the theme has one: see appearance)
_COLOUR = re.compile("|".join(re.escape(c) for c in DARK), re.IGNORECASE)


def dark_interface() -> bool:
    """Whether the interface is dark now (its windows' colour, whatever made it so: the program's theme or
    the desktop's)."""
    return QGuiApplication.palette().color(QPalette.ColorRole.Window).lightness() < 128


def for_dark(svg: str, name: str = "") -> str:
    """SVG (the text of the icon NAME) with its dark colours made light, for a dark background."""
    keep = ON_FILL.get(name, set())
    return _COLOUR.sub(lambda m: m.group(0) if m.group(0).lower() in keep else DARK[m.group(0).lower()], svg)


class OwnIconEngine(QIconEngine):
    """An icon of icons/actions, drawn from its SVG each time, in the colours of the interface then."""

    def __init__(self, path: Path):
        super().__init__()
        self.path = Path(path)
        self._renderers: dict[bool, QSvgRenderer] = {}

    def _renderer(self) -> QSvgRenderer:
        dark = dark_interface()
        if dark not in self._renderers:
            text = self.path.read_text(encoding="utf-8")
            if dark:
                text = for_dark(text, self.path.stem)
            self._renderers[dark] = QSvgRenderer(QByteArray(text.encode("utf-8")))
        return self._renderers[dark]

    def paint(self, painter: QPainter, rect: QRect, mode: QIcon.Mode, state: QIcon.State):
        painter.save()
        if mode == QIcon.Mode.Disabled:  # (a disabled button's icon, faint)
            painter.setOpacity(painter.opacity() * 0.4)
        self._renderer().render(painter, rect)
        painter.restore()

    def pixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QPixmap:
        return self.scaledPixmap(size, mode, state, 1.0)

    def scaledPixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State, scale: float) -> QPixmap:
        # (on a screen of a scale above 1, the pixels are more: the picture is drawn at that many, not enlarged)
        pixmap = QPixmap(QSize(max(1, round(size.width() * scale)), max(1, round(size.height() * scale))))
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        self.paint(painter, pixmap.rect(), mode, state)
        painter.end()
        pixmap.setDevicePixelRatio(scale)
        return pixmap

    def actualSize(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QSize:
        return size

    def clone(self) -> QIconEngine:
        return OwnIconEngine(self.path)

    def key(self) -> str:
        return "py-pdftools-own"


class NamedIconEngine(OwnIconEngine):
    """The icon NAME (a freedesktop name) of the icon theme in use, if it has one and the program's own aren't
    asked for; else the program's own (PATH). Chosen each time it is drawn, so that a change of theme (or of
    the setting icons) shows at once: an icon taken from the theme when the window was built stayed empty in
    a theme without it, and the program's own was never used again."""

    def __init__(self, name: str, path: Path):
        super().__init__(path)
        self.name = name
        self._theme_icon: QIcon | None = None

    def _themed(self) -> QIcon | None:
        if OWN_ONLY or not has_theme_icon(self.name):
            return None
        if self._theme_icon is None:
            self._theme_icon = QIcon.fromTheme(self.name)  # (it follows the theme by itself)
        return self._theme_icon

    def paint(self, painter: QPainter, rect: QRect, mode: QIcon.Mode, state: QIcon.State):
        themed = self._themed()
        if themed is None:
            super().paint(painter, rect, mode, state)
        else:
            themed.paint(painter, rect, Qt.AlignmentFlag.AlignCenter, mode, state)

    def scaledPixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State, scale: float) -> QPixmap:
        themed = self._themed()
        if themed is None:
            return super().scaledPixmap(size, mode, state, scale)
        return themed.pixmap(size, scale, mode, state)

    def clone(self) -> QIconEngine:
        return NamedIconEngine(self.name, self.path)


# Los nombres que el tema de iconos en uso no tiene, guardados entre sesiones: preguntarle a Qt por uno que
# falta cuesta unos 4 a 13 ms (lo busca en toda la cadena de temas heredados, y luego con el nombre acortado
# por cada guion), y la ventana pregunta por unos veinte al dibujarse por primera vez; uno que tiene cuesta
# 0,03 ms. Van con una clave de los temas de la cadena (sus carpetas y las fechas de sus índices): un tema
# instalado o puesto al día de nuevo los vuelve a buscar todos.
_MISSING: dict[str, set[str]] = {}  # (the key of a chain of themes: the names it lacks)
_KEYS: dict[tuple, str] = {}  # (a theme, where themes are looked for: the key of its chain, once in a session)
_SAVING = False  # (a save of the file is waiting: see _save_later)
_KEPT = 4  # (the chains of themes the file keeps: the last ones used)


def _misses_file() -> Path:
    import os

    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "py-pdftools" / "icon-misses.json"


def _theme_folders(name: str) -> list[Path]:
    """The folders of the icon theme NAME, in the paths where Qt looks for themes."""
    out = []
    for root in QIcon.themeSearchPaths():
        if root.startswith(":"):  # (the resources compiled into Qt: they don't change)
            continue
        folder = Path(root, name)
        if (folder / "index.theme").is_file():
            out.append(folder)
    return out


def _chain_key(name: str) -> str:
    """A key of the theme NAME and those it inherits (and the fallback, and hicolor): their folders, and the
    dates of their index files and of icon-theme.cache, which gtk-update-icon-cache writes again when the
    icons change."""
    import configparser

    seen, todo, parts = [], [name], []
    while todo:
        theme = todo.pop(0)
        if not theme or theme in seen:
            continue
        seen.append(theme)
        for folder in _theme_folders(theme):
            stamps = []
            for item in (folder, folder / "index.theme", folder / "icon-theme.cache"):
                try:
                    stamps.append(str(item.stat().st_mtime_ns))
                except OSError:
                    stamps.append("-")
            parts.append(f"{folder}:{','.join(stamps)}")
        # Los temas que hereda, según el index.theme del primero que se halle
        folders = _theme_folders(theme)
        if folders:
            index = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                index.read(folders[0] / "index.theme", encoding="utf-8")
                inherits = index.get("Icon Theme", "Inherits", fallback="")
            except (configparser.Error, OSError, UnicodeDecodeError):
                inherits = ""
            todo += [t.strip() for t in inherits.split(",")]
        if not todo:
            todo += [QIcon.fallbackThemeName(), "hicolor"]
    return "|".join(parts)


def _missing() -> set[str]:
    """The names the icon theme in use lacks, as far as is known (read from the file the first time)."""
    theme = QIcon.themeName()
    # (con el tema, dónde se buscan y el de reserva: otras carpetas de temas con el mismo nombre son otro tema)
    where = (theme, tuple(QIcon.themeSearchPaths()), QIcon.fallbackThemeName())
    key = _KEYS.get(where)
    if key is None:
        key = _KEYS[where] = _chain_key(theme)
        if key not in _MISSING:
            import json

            try:
                saved = json.loads(_misses_file().read_text(encoding="utf-8"))
            except (OSError, ValueError):
                saved = {}
            names = saved.get(key) if isinstance(saved, dict) else None
            _MISSING[key] = {n for n in names if isinstance(n, str)} if isinstance(names, list) else set()
    return _MISSING[key]


def has_theme_icon(name: str) -> bool:
    """Whether the icon theme in use has an icon NAME: QIcon.hasThemeIcon, without asking again for a name
    it was found to lack (in this session or an earlier one, with the same themes)."""
    missing = _missing()
    if name in missing:
        return False
    if QIcon.hasThemeIcon(name):
        return True
    missing.add(name)
    _save_later()
    return False


def _save_later() -> None:
    """The file written a few seconds after the last name found missing: the first window asks for its
    icons all at once, and one write takes them all."""
    global _SAVING
    if _SAVING:
        return
    from PySide6.QtCore import QCoreApplication, QTimer

    if QCoreApplication.instance() is None:
        _save()
        return
    _SAVING = True
    QTimer.singleShot(3000, _save)


def _save() -> None:
    global _SAVING
    import json

    _SAVING = False
    path = _misses_file()
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(saved, dict):
            saved = {}
    except (OSError, ValueError):
        saved = {}
    # Las cadenas de esta sesión, al final (las más recientes); de las demás, solo las últimas
    for key, names in _MISSING.items():
        saved.pop(key, None)
        saved[key] = sorted(names)
    saved = dict(list(saved.items())[-_KEPT:])
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(saved), encoding="utf-8")
        temporary.replace(path)
    except OSError:  # (a cache that can't be written: the names are looked for again next time)
        pass


def named_icon(name: str, path: Path) -> QIcon:
    """The icon NAME of the theme in use, or the program's own at PATH: see NamedIconEngine."""
    return QIcon(NamedIconEngine(name, path))


def own_icon(path: Path) -> QIcon:
    """The icon of the SVG at PATH (one of icons/actions), in the colours of the interface when it shows."""
    return QIcon(OwnIconEngine(path))
