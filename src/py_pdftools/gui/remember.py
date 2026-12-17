"""Los diálogos recuerdan sus últimas elecciones y su tamaño (como los paneles de PDFsam y los diálogos de calibre):
Reducir, Exportar, Páginas como imágenes, Recortar, Combinar, Superponer, Para imprimir… empezaban siempre de los
mismos valores. Al final de su construcción, se toman sus casillas, listas y campos de número tal como están (los
de siempre) y se ponen los de la última vez; con Aceptar se guardan, con el tamaño; el botón Por omisión vuelve a
los de siempre. Los campos de texto (páginas, rutas) no: son de cada documento. Se guardan en dialogs.json, en la
carpeta de la configuración."""

from __future__ import annotations

import json

from PySide6.QtWidgets import (
    QAbstractButton, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QRadioButton, QSpinBox,
)

from ..core import config
from ..core.interface import tr

FILE = "dialogs.json"
KINDS = (QCheckBox, QRadioButton, QComboBox, QSpinBox, QDoubleSpinBox)


def _path():
    return config.config_dir() / FILE


def _all() -> dict:
    try:
        found = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _get(w):
    if isinstance(w, QAbstractButton):
        return w.isChecked()
    if isinstance(w, QComboBox):
        data = w.currentData()
        return data if isinstance(data, (str, int, float, bool)) else w.currentText()
    return w.value()


def _set(w, value) -> None:
    try:
        if isinstance(w, QAbstractButton):
            w.setChecked(bool(value))
        elif isinstance(w, QComboBox):
            i = w.findData(value)
            i = w.findText(str(value)) if i < 0 else i
            if i >= 0:
                w.setCurrentIndex(i)
        elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
            w.setValue(value)
    except (TypeError, ValueError, OverflowError):
        pass  # (un valor que ya no vale: se queda el de siempre)


def remember(dialog: QDialog, name: str, box: QDialogButtonBox | None = None, skip=(), always: bool = False) -> None:
    """DIALOG remembers its choices and its size under NAME; a Defaults button in BOX puts back the usual ones.
    SKIP: widgets left as they are (those that depend on the moment: the pages chosen...). ALWAYS: kept however
    the dialog is closed (one with only Close), not only with OK."""
    from PySide6.QtWidgets import QWidget

    widgets = [w for w in dialog.findChildren(QWidget) if isinstance(w, KINDS) and w not in skip]
    kinds = [type(w).__name__ for w in widgets]
    usual = [_get(w) for w in widgets]
    kept = _all().get(name, {})
    # (solo si el diálogo tiene los mismos campos que entonces: si cambió, los de siempre)
    if kept.get("kinds") == kinds:
        for w, value in zip(widgets, kept.get("values", []), strict=False):
            _set(w, value)
    if kept.get("size"):
        try:
            dialog.resize(*kept["size"])
        except TypeError:
            pass

    def keep(result: int):
        # (con Cancelar no se guardan, salvo en un diálogo que solo se cierra)
        if result != QDialog.DialogCode.Accepted and not always:
            return
        stored = _all()
        stored[name] = {"kinds": kinds, "values": [_get(w) for w in widgets],
                        "size": [dialog.width(), dialog.height()]}
        try:
            _path().parent.mkdir(parents=True, exist_ok=True)
            _path().write_text(json.dumps(stored, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass  # (la próxima vez, los de siempre)

    dialog.finished.connect(keep)
    if box is not None:
        reset = box.addButton(tr("Defaults"), QDialogButtonBox.ButtonRole.ResetRole)
        reset.setToolTip(tr("The choices as they were at first"))
        reset.clicked.connect(lambda: [_set(w, v) for w, v in zip(widgets, usual, strict=True)])
