"""Campos de formulario nuevos, dibujados sobre la página, como los hace pdfcpu: de texto, casillas, botones de
opción (los de un mismo grupo, con un mismo nombre), listas, listas desplegables, fechas (un campo de texto con el
formato de fecha que entienden los lectores de PDF) y campos de firma, vacíos, para firmar después. Los hace
PyMuPDF (Page.add_widget)."""

from __future__ import annotations

import pymupdf

from ..core.interface import N_, tr

# kind: (name shown, PyMuPDF's type, the stem of a new field's name)
KINDS = {
    "text": (N_("Text field"), pymupdf.PDF_WIDGET_TYPE_TEXT, "Text"),
    "check": (N_("Check box"), pymupdf.PDF_WIDGET_TYPE_CHECKBOX, "Check"),
    "radio": (N_("Radio button"), pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON, "Choice"),
    "list": (N_("List"), pymupdf.PDF_WIDGET_TYPE_LISTBOX, "List"),
    "combo": (N_("Drop-down list"), pymupdf.PDF_WIDGET_TYPE_COMBOBOX, "Dropdown"),
    "date": (N_("Date"), pymupdf.PDF_WIDGET_TYPE_TEXT, "Date"),
    "signature": (N_("Signature field"), pymupdf.PDF_WIDGET_TYPE_SIGNATURE, "Signature"),
}
DATE_FORMAT = "yyyy-mm-dd"


class FieldError(ValueError):
    pass


def names(doc: pymupdf.Document) -> set[str]:
    """The names of the fields DOC has."""
    return {w.field_name for page in doc for w in (page.widgets() or [])}


def new_name(doc: pymupdf.Document, kind: str) -> str:
    """A name for a new field of KIND, not yet taken: Text1, Text2..."""
    taken, stem = names(doc), KINDS[kind][2]
    n = 1
    while f"{stem}{n}" in taken:
        n += 1
    return f"{stem}{n}"


def add_field(doc: pymupdf.Document, number: int, rect, kind: str, name: str = "", choices: list[str] | None = None,
              tip: str = "") -> str:
    """A new field of KIND on page NUMBER of DOC, in RECT (points, as the page is shown), named NAME (a new name
    if empty). CHOICES: the items of a list, or the value of a radio button. TIP: what it shows under the
    pointer. Its name."""
    if kind not in KINDS:
        raise FieldError(tr("Unknown kind of field: {kind}", kind=kind))
    page = doc[number]
    box = pymupdf.Rect(rect) * page.derotation_matrix  # (in the page's own coordinates, if it is turned)
    box.normalize()
    if box.is_empty or box.width < 4 or box.height < 4:
        raise FieldError(tr("The field is too small"))
    choices = [c.strip() for c in (choices or []) if c.strip()]
    if kind in ("list", "combo") and not choices:
        raise FieldError(tr("A list needs its choices"))
    name = name.strip() or new_name(doc, kind)
    if kind != "radio" and name in names(doc):
        raise FieldError(tr("There is a field named {name} already", name=name))
    widget = pymupdf.Widget()
    widget.field_type = KINDS[kind][1]
    widget.field_name = name
    widget.rect = box
    widget.field_label = tip or None
    widget.text_fontsize = 0  # (the size of the letters made to fit the box)
    if kind in ("list", "combo"):
        widget.choice_values = choices
    if kind == "radio":
        # (los botones de un grupo comparten el nombre; cada uno, su valor)
        widget.button_caption = None
        widget.field_value = False
        if choices:
            widget.on_state = choices[0]
    if kind == "check":
        widget.field_value = False
    if kind == "date":
        widget.script_format = f'AFDate_FormatEx("{DATE_FORMAT}");'
        widget.script_keystroke = f'AFDate_KeystrokeEx("{DATE_FORMAT}");'
    try:
        made = page.add_widget(widget)
        if kind == "date":
            _keystroke(doc, made, f'AFDate_KeystrokeEx("{DATE_FORMAT}");')
    except (RuntimeError, ValueError) as e:
        raise FieldError(tr("The field cannot be made: {error}", error=e)) from None
    return name


def _keystroke(doc: pymupdf.Document, widget, script: str) -> None:
    """The script SCRIPT run as each key is typed in the field of WIDGET (PyMuPDF writes only the one of the
    format, in /AA of the field, its parent)."""
    kind, value = doc.xref_get_key(widget.xref, "Parent")
    field = int(value.split()[0]) if kind == "xref" else widget.xref
    if doc.xref_get_key(field, "AA/K")[0] != "null":
        return
    action = doc.get_new_xref()
    text = script.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    doc.update_object(action, f"<< /S /JavaScript /JS ({text}) >>")
    doc.xref_set_key(field, "AA/K", f"{action} 0 R")
