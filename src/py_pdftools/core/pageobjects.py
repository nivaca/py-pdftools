"""Los objetos del contenido de una página (los bloques de texto, las imágenes, los formularios o grupos de dibujos,
los trazados), para la herramienta Seleccionar objetos: dónde está cada uno y qué operadores del flujo de contenido
lo dibujan; y los cambios que se les pueden hacer (borrar, mover, escalar, cambiar el color o el grosor, traer al
frente o enviar al fondo) escribiendo de nuevo esos operadores con pikepdf, sin tocar lo demás de la página.

Las cajas se calculan así: la de una imagen o un formulario, por la matriz de transformación vigente (CTM); la de
un trazado, por sus puntos; la de un bloque de texto (BT … ET), por MuPDF, en una copia de la página donde antes de
cada bloque se pone una marca (un trazo pequeño) y se quitan los demás dibujos: los trozos de texto que MuPDF
encuentra entre una marca y la siguiente (por su número de orden) son de ese bloque.

Mover, escalar o girar un objeto cambia su propio ámbito, como lo hace PDFCraft: el q … Q más externo que lo
contiene a él solo, con los recortes (W n) puestos dentro, que así se mueven con él; un cm puesto justo después de
ese q, o el cm que ya estaba allí, cambiado. Sin ámbito propio, el objeto se envuelve en q cm … Q, y el estado que un
bloque de texto cambiaba por dentro (fuente, colores) se pone otra vez después. Un recorte compartido con otras
cosas se queda donde está: si el objeto sale de él, deja de verse (la ventana lo avisa). Traer al frente o enviar
al fondo saca el objeto (o su ámbito) y lo dibuja de nuevo con todo el estado que tenía: recortes, transparencia
(gs), colores, línea y texto.

Todas las cajas y los desplazamientos van en las coordenadas de la página tal como se muestra (girada si tiene
/Rotate), como en el lienzo."""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Iterable

import pikepdf
import pymupdf

from .interface import N_, tr

Matrix = tuple[float, float, float, float, float, float]
Rect = tuple[float, float, float, float]
IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
KINDS = {"text": N_("Text"), "image": N_("Picture"), "form": N_("Group of drawings (form)"),
         "path": N_("Drawing"), "inline": N_("Picture (inline)")}
CONSTRUCT = {"m", "l", "c", "v", "y", "re", "h"}
PAINT = {"S", "s", "f", "F", "f*", "B", "B*", "b", "b*", "n"}
SHOW = {"Tj", "TJ", "'", '"'}
FILL_COLOUR = {"g", "rg", "k", "cs", "sc", "scn"}
STROKE_COLOUR = {"G", "RG", "K", "CS", "SC", "SCN"}
TEXT_STATE = {"Tf", "Tc", "Tw", "Tz", "TL", "Ts", "Tr"}
LINE_STATE = {"w", "J", "j", "M", "d", "ri", "i"}
# (lo que un bloque de texto puede cambiar por dentro y sigue valiendo después de él)
LEAKS = TEXT_STATE | LINE_STATE | FILL_COLOUR | STROKE_COLOUR | {"gs"}
MARK_WIDTH = 0.0  # (the marks of the text blocks: hairlines)


class ObjectError(Exception):
    pass


@dataclasses.dataclass
class PageObject:
    """One object of a page's content: KIND (see KINDS), the operators START..END (both included) that draw it,
    its box RECT (as the page is shown), and the CTM it is drawn with."""
    kind: str
    start: int
    end: int
    rect: Rect
    ctm: Matrix
    name: str = ""  # an XObject's name (/Im1)
    xref: int = 0  # an XObject's object number
    clip: bool = False  # a path that also clips (it can't be moved or wrapped)
    text: str = ""  # the text of a text block
    info: dict = dataclasses.field(default_factory=dict)  # for the properties
    scope: tuple[int, int] | None = None  # its own q … Q: the operators of both (see the module)
    outer: Matrix = IDENTITY  # the CTM just before that q
    clip_box: Rect | None = None  # the clips it shares with what else is drawn (a box, as the page is shown)

    @property
    def movable(self) -> bool:
        return not self.clip or self.scope is not None

    @property
    def scalable(self) -> bool:
        return self.movable

    @property
    def unit(self) -> tuple[int, int]:
        """The operators to take out or draw again: its own scope, or itself."""
        return self.scope or (self.start, self.end)


# ----------------------------------------------------------------- matrices (as PDF writes them: row vectors)

def mul(a: Matrix, b: Matrix) -> Matrix:
    """A then B."""
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def inverse(m: Matrix) -> Matrix:
    det = m[0] * m[3] - m[1] * m[2]
    if abs(det) < 1e-12:
        raise ObjectError(tr("The object is drawn flat: it can't be changed"))
    a, b, c, d = m[3] / det, -m[1] / det, -m[2] / det, m[0] / det
    return a, b, c, d, -(m[4] * a + m[5] * c), -(m[4] * b + m[5] * d)


def apply(m: Matrix, x: float, y: float) -> tuple[float, float]:
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def box_of(m: Matrix, points: Iterable[tuple[float, float]]) -> Rect:
    xs, ys = zip(*(apply(m, x, y) for x, y in points))
    return min(xs), min(ys), max(xs), max(ys)


def translation(dx: float, dy: float) -> Matrix:
    return 1.0, 0.0, 0.0, 1.0, dx, dy


def scaling(sx: float, sy: float, x: float, y: float) -> Matrix:
    """Scaled by SX, SY around the point X, Y."""
    return sx, 0.0, 0.0, sy, x - sx * x, y - sy * y


def shown_matrix(page: pymupdf.Page) -> Matrix:
    """From the PDF's user space to the page as it is shown."""
    t = page.transformation_matrix * page.rotation_matrix
    return t.a, t.b, t.c, t.d, t.e, t.f


def _nums(operands) -> list[float]:
    return [float(v) for v in operands]


# ----------------------------------------------------------------- finding the objects

def _xobjects(pdf_page: pikepdf.Page) -> dict:
    res = pdf_page.obj.get("/Resources")
    found = res.get("/XObject") if isinstance(res, pikepdf.Dictionary) else None
    return found if isinstance(found, pikepdf.Dictionary) else {}


def scan(pdf_page: pikepdf.Page, ops: list) -> list[PageObject]:
    """The objects of the operators OPS of PDF_PAGE, their boxes in the PDF's user space (text: none yet), each with
    its own scope and the clips it shares (see the module)."""
    xobjects = _xobjects(pdf_page)
    out: list[PageObject] = []
    stack: list[tuple[int, Matrix, int]] = []  # the open q: (its operator, the CTM before it, clips before it)
    clips: list[Rect] = []  # the clips in force (boxes in user space)
    ctm = IDENTITY
    path_start, points, clip = None, [], False
    text_start = None
    paints: list[int] = []  # where something is drawn (an object, a shading)
    pairs: dict[int, int] = {}  # q -> its Q
    opened: dict[int, list] = {}  # id of an object -> the q open around it, and the clips in force

    def found(obj: PageObject):
        out.append(obj)
        paints.append(obj.start)
        opened[id(obj)] = [list(stack), list(clips)]

    for i, op in enumerate(ops):
        if isinstance(op, pikepdf.ContentStreamInlineImage):
            found(PageObject("inline", i, i, box_of(ctm, ((0, 0), (1, 0), (0, 1), (1, 1))), ctm))
            continue
        name, args = str(op.operator), op.operands
        if name == "q":
            stack.append((i, ctm, len(clips)))
        elif name == "Q":
            if stack:
                qi, ctm, kept = stack.pop()
                pairs[qi] = i
                del clips[kept:]
            else:
                ctm = IDENTITY
        elif name == "cm" and len(args) == 6:
            ctm = mul(tuple(_nums(args)), ctm)
        elif name == "BT":
            text_start = i
        elif name == "ET" and text_start is not None:
            found(PageObject("text", text_start, i, (0, 0, 0, 0), ctm))
            text_start = None
        elif text_start is not None:
            continue  # (dentro de un bloque de texto no hay trazados ni imágenes)
        elif name == "sh":
            paints.append(i)
        elif name in CONSTRUCT:
            if path_start is None:
                path_start, points, clip = i, [], False
            nums = _nums(args)
            if name == "re" and len(nums) == 4:
                x, y, w, h = nums
                points += [(x, y), (x + w, y + h)]
            else:
                points += list(zip(nums[0::2], nums[1::2]))
        elif name in ("W", "W*"):
            clip = True
        elif name in PAINT and path_start is not None:
            if clip and points:
                clips.append(box_of(ctm, points))
            if name != "n" and points:
                obj = PageObject("path", path_start, i, box_of(ctm, points), ctm, clip=clip)
                obj.info["paint"] = name
                found(obj)
            path_start = None
        elif name == "Do" and args:
            key = str(args[0])
            target = xobjects.get(key)
            kind = _name(target.get("/Subtype")) if isinstance(target, pikepdf.Stream) else ""
            xref = target.objgen[0] if isinstance(target, pikepdf.Stream) and target.is_indirect else 0
            if kind == "/Image":
                obj = PageObject("image", i, i, box_of(ctm, ((0, 0), (1, 0), (0, 1), (1, 1))), ctm, key, xref)
                obj.info.update(width=int(target.get("/Width", 0)), height=int(target.get("/Height", 0)),
                                bits=int(target.get("/BitsPerComponent", 0) or 0),
                                space=str(target.get("/ColorSpace", "")) [:40],
                                filter=str(target.get("/Filter", "")))
                found(obj)
            elif kind == "/Form":
                bbox = _nums(target.get("/BBox", [0, 0, 0, 0]))
                matrix = tuple(_nums(target.get("/Matrix", IDENTITY)))
                m = mul(matrix, ctm)
                corners = ((bbox[0], bbox[1]), (bbox[2], bbox[1]), (bbox[0], bbox[3]), (bbox[2], bbox[3]))
                found(PageObject("form", i, i, box_of(m, corners), ctm, key, xref))
            else:
                paints.append(i)  # (something else drawn: it belongs to no object)
    _scopes(out, paints, pairs, opened)
    return out


def _scopes(objects: list[PageObject], paints: list[int], pairs: dict[int, int], opened: dict[int, list]) -> None:
    """For each of OBJECTS, its own scope: the outermost q … Q around it that draws nothing else; and the box of
    the clips in force that were set outside it (shared with other things)."""
    import bisect

    paints.sort()
    for obj in objects:
        around, in_force = opened[id(obj)]
        shared = in_force
        for qi, before, kept in around:  # (de afuera hacia adentro)
            end = pairs.get(qi)
            if end is None or end <= obj.end:
                continue
            drawn = bisect.bisect_left(paints, end) - bisect.bisect_right(paints, qi)
            if drawn == 1:
                obj.scope, obj.outer = (qi, end), before
                shared = in_force[:kept]
                break
        if shared:
            x0, y0 = max(b[0] for b in shared), max(b[1] for b in shared)
            x1, y1 = min(b[2] for b in shared), min(b[3] for b in shared)
            obj.clip_box = (x0, y0, max(x0, x1), max(y0, y1))


def _name(value) -> str:
    return str(value) if isinstance(value, pikepdf.Name) else ""


def _text_boxes(pdf: pikepdf.Pdf, index: int, ops: list, texts: list[PageObject]) -> None:
    """The boxes (in MuPDF's coordinates of the page, not turned) and the text of the text blocks TEXTS, found
    by MuPDF on a copy of the page with a mark before each block and no other drawing (see the module)."""
    marked = []
    starts = {t.start for t in texts}
    for i, op in enumerate(ops):
        if isinstance(op, pikepdf.ContentStreamInlineImage):
            continue
        name = str(op.operator)
        if i in starts:
            marked += pikepdf.parse_content_stream(pikepdf.Stream(pdf, b"q 0 w 0 0 m 1 1 l S Q"))
        if name in PAINT:
            marked.append(pikepdf.ContentStreamInstruction([], pikepdf.Operator("n")))
        elif name in ("Do", "sh"):
            continue
        else:
            marked.append(op)
    scratch = pikepdf.new()
    scratch.pages.append(pdf.pages[index])
    page = scratch.pages[0]
    page.obj.Contents = scratch.make_stream(pikepdf.unparse_content_stream(marked))
    for key in ("/Annots",):
        if key in page.obj:
            del page.obj[key]
    page.obj.Rotate = 0
    import io

    data = io.BytesIO()
    scratch.save(data)
    with pymupdf.open("pdf", data.getvalue()) as doc:
        mpage = doc[0]
        marks = sorted(d["seqno"] for d in mpage.get_drawings())
        spans = sorted(mpage.get_texttrace(), key=lambda s: s["seqno"])
    import bisect

    for span in spans:
        at = bisect.bisect_left(marks, span["seqno"]) - 1
        if not 0 <= at < len(texts):
            continue
        block = texts[at]
        x0, y0, x1, y1 = span["bbox"]
        r = block.info.setdefault("box", None)
        block.info["box"] = (x0, y0, x1, y1) if r is None else (min(r[0], x0), min(r[1], y0), max(r[2], x1),
                                                                 max(r[3], y1))
        block.info.setdefault("invisible", True)
        if span.get("type") != 3:
            block.info["invisible"] = False
        block.text += "".join(chr(c[0]) for c in span.get("chars", ()) if c[0] > 0)
        block.info.setdefault("fonts", set()).add((span.get("font", ""), round(span.get("size", 0), 1)))
        block.info.setdefault("colour", span.get("color"))


def page_objects(pdf: pikepdf.Pdf, index: int, mpage: pymupdf.Page) -> tuple[list, list[PageObject]]:
    """The operators of page INDEX of PDF and its objects (in the order they are drawn), with their boxes as
    MPAGE (the same page, in PyMuPDF) is shown. Invisible text (OCR's) and empty blocks are left out."""
    pdf_page = pdf.pages[index]
    try:
        ops = list(pikepdf.parse_content_stream(pdf_page))
    except pikepdf.PdfError as e:
        raise ObjectError(tr("The content of the page can't be read: {error}", error=e)) from None
    found = scan(pdf_page, ops)
    shown = shown_matrix(mpage)
    texts = [o for o in found if o.kind == "text"]
    if texts:
        _text_boxes(pdf, index, ops, texts)
    rot = mpage.rotation_matrix
    out = []
    for obj in found:
        if obj.kind == "text":
            box = obj.info.get("box")
            if box is None or obj.info.get("invisible"):
                continue
            r = pymupdf.Rect(box) * rot  # (de la página sin girar a la mostrada)
        else:
            x0, y0, x1, y1 = obj.rect
            r = pymupdf.Rect(box_of(shown, ((x0, y0), (x1, y1), (x0, y1), (x1, y0))))
        if r.is_empty and obj.kind != "path":
            continue
        obj.rect = (r.x0, r.y0, r.x1, r.y1)
        if obj.clip_box is not None:
            x0, y0, x1, y1 = obj.clip_box
            obj.clip_box = box_of(shown, ((x0, y0), (x1, y1), (x0, y1), (x1, y0)))
        out.append(obj)
    return ops, out


def outside(obj: PageObject, rect: Rect, by: float = 1.0) -> bool:
    """Whether RECT (where OBJ is now) goes out of the clips OBJ shares, so that part of it is hidden."""
    if obj.clip_box is None:
        return False
    x0, y0, x1, y1 = obj.clip_box
    return rect[0] < x0 - by or rect[1] < y0 - by or rect[2] > x1 + by or rect[3] > y1 + by


def at(objects: list[PageObject], x: float, y: float, near: float = 2.0) -> PageObject | None:
    """The object at X, Y: the topmost (the last drawn) whose box has it, the smallest first if several."""
    hits = [o for o in objects if o.rect[0] - near <= x <= o.rect[2] + near and o.rect[1] - near <= y <= o.rect[3] + near]
    if not hits:
        return None
    # (lo más pequeño gana: un trazado de fondo de toda la página no tapa el texto encima)
    return min(reversed(hits), key=lambda o: (o.rect[2] - o.rect[0]) * (o.rect[3] - o.rect[1]))


def inside(objects: list[PageObject], rect: Rect) -> list[PageObject]:
    """The objects whose box is all inside RECT."""
    x0, y0, x1, y1 = rect
    return [o for o in objects if o.rect[0] >= x0 and o.rect[1] >= y0 and o.rect[2] <= x1 and o.rect[3] <= y1]


# ----------------------------------------------------------------- changes

def _op(name: str, *operands) -> pikepdf.ContentStreamInstruction:
    return pikepdf.ContentStreamInstruction(list(operands), pikepdf.Operator(name))


def _matrix_ops(m: Matrix) -> pikepdf.ContentStreamInstruction:
    return _op("cm", *(round(v, 6) for v in m))


def local(obj: PageObject, user: Matrix) -> Matrix:
    """USER (a change in the PDF's user space) as a cm to put just before OBJ: CTM · USER · CTM⁻¹."""
    return mul(mul(obj.ctm, user), inverse(obj.ctm))


def user_change(mpage: pymupdf.Page, shown: Matrix) -> Matrix:
    """SHOWN (a change of the page as shown) in the PDF's user space."""
    p = shown_matrix(mpage)
    return mul(mul(p, shown), inverse(p))


def _is(op, *names) -> bool:
    return not isinstance(op, pikepdf.ContentStreamInlineImage) and str(op.operator) in names


class Editor:
    """The changes to the operators OPS of one page, kept apart and written at once with write() (so that every
    index keeps pointing at its operator)."""

    def __init__(self, ops: list):
        self.ops = list(ops)
        self.before: dict[int, list] = {}  # operators to put before index i
        self.after: dict[int, list] = {}
        self.replace: dict[int, list] = {}  # index -> its operators instead (an empty list: taken out)
        self.back: list = []  # (drawn before everything)
        self.front: list = []  # (and after everything: the page's own content then inside q … Q)

    def wrap(self, obj: PageObject, inner: list):
        """OBJ drawn inside q … Q with INNER (a cm, colours) first."""
        if obj.clip:
            raise ObjectError(tr("This drawing also clips what follows: it can't be changed"))
        self.before.setdefault(obj.start, []).extend([_op("q"), *inner])
        self.after.setdefault(obj.end, []).insert(0, _op("Q"))

    def leaks(self, obj: PageObject) -> list:
        """What the text block OBJ changes inside it that still holds after it (its font, colours…), to put again
        after a Q that closes it."""
        out = []
        for i in range(obj.start + 1, obj.end):
            op = self.ops[i]
            if isinstance(op, pikepdf.ContentStreamInlineImage):
                continue
            name = str(op.operator)
            if name in LEAKS:
                out.append(op)
            elif name == "TD" and len(op.operands) == 2:  # (TD also sets the leading)
                out.append(_op("TL", -float(op.operands[1])))
            elif name == '"' and len(op.operands) == 3:  # (and " the spacing of words and letters)
                out += [_op("Tw", op.operands[0]), _op("Tc", op.operands[1])]
        return out

    def delete(self, obj: PageObject):
        if obj.kind in ("image", "form", "inline"):
            self.replace[obj.start] = []
        elif obj.kind == "path":
            self.replace[obj.end] = [_op("n")]  # (the clip, if there is one, stays)
        elif obj.kind == "text":
            # Solo se quita lo que muestra letras: lo demás del estado del texto sigue, para el texto que viene
            for i in range(obj.start, obj.end + 1):
                op = self.ops[i]
                if isinstance(op, pikepdf.ContentStreamInlineImage):
                    continue
                name = str(op.operator)
                if name in ("Tj", "TJ"):
                    self.replace[i] = []
                elif name == "'":
                    self.replace[i] = [_op("T*")]
                elif name == '"' and len(op.operands) == 3:
                    aw, ac, _ = op.operands
                    self.replace[i] = [_op("Tw", aw), _op("Tc", ac), _op("T*")]

    def transform(self, obj: PageObject, user: Matrix):
        """OBJ moved, scaled or turned by USER (in the PDF's user space), with the clips of its own scope."""
        if obj.scope is not None:
            qi, _ = obj.scope
            m = mul(mul(obj.outer, user), inverse(obj.outer))
            first = self.ops[qi + 1] if qi + 1 < len(self.ops) else None
            if first is not None and _is(first, "cm") and len(first.operands) == 6 and qi + 1 not in self.replace:
                # (el cm que ya abría el ámbito, cambiado: mover otra vez no anida más q … Q)
                self.replace[qi + 1] = [_matrix_ops(mul(tuple(_nums(first.operands)), m))]
            else:
                self.after.setdefault(qi, []).append(_matrix_ops(m))
            return
        m = local(obj, user)
        if obj.kind == "text":
            # (q y Q no pueden ir dentro de BT … ET: van afuera, y lo que el bloque cambiaba se pone otra vez)
            self.before.setdefault(obj.start, []).extend([_op("q"), _matrix_ops(m)])
            self.after.setdefault(obj.end, [])[:0] = [_op("Q"), *self.leaks(obj)]
            return
        self.wrap(obj, [_matrix_ops(m)])

    def colour(self, obj: PageObject, fill: tuple | None = None, stroke: tuple | None = None,
               width: float | None = None):
        """OBJ (a drawing) with another fill or stroke colour (r, g, b from 0 to 1), or line width."""
        inner = []
        if fill is not None:
            inner.append(_op("rg", *(round(v, 4) for v in fill)))
        if stroke is not None:
            inner.append(_op("RG", *(round(v, 4) for v in stroke)))
        if width is not None:
            inner.append(_op("w", round(width, 3)))
        # (justo antes del operador que pinta: algunos programas, MuPDF también, ponen allí los colores del trazado)
        if obj.scope is None:
            self.wrap(obj, [])
        self.before.setdefault(obj.end, []).extend(inner)

    def text_colour(self, obj: PageObject, colour: tuple, restore: list):
        """The text block OBJ in COLOUR; RESTORE: the operators of the fill colour that was in force after it
        (put back after ET, for what comes next)."""
        rgb = [round(v, 4) for v in colour]
        self.after.setdefault(obj.start, []).append(_op("rg", *rgb))
        for i in range(obj.start + 1, obj.end):
            if _is(self.ops[i], *FILL_COLOUR):
                self.replace[i] = [_op("rg", *rgb)]
        self.after.setdefault(obj.end, []).extend(restore)

    def to_front(self, obj: PageObject, front: bool = True, user: Matrix | None = None):
        """OBJ drawn last (FRONT) or first: taken out (its own scope with it), and drawn again with the whole state
        it had (clips, transparency, colours, line, text, its CTM). With USER (a change in the PDF's user space), it
        is also moved by it, and free of the clips it shared: so it can go where they would hide it."""
        if obj.clip and obj.scope is None:
            raise ObjectError(tr("This drawing also clips what follows: it can't be changed"))
        first, last = obj.unit
        state, ctm = state_at(self.ops, first, clips=user is None)
        if user is not None:
            ctm = mul(ctm, user)
        drawn = [_op("q"), *state, _matrix_ops(ctm), *self.ops[first:last + 1], _op("Q")]
        for i in range(first, last + 1):
            self.replace[i] = []
        if obj.scope is None and obj.kind == "text":
            self.after.setdefault(last, []).extend(self.leaks(obj))
        (self.front if front else self.back).extend(drawn)

    def write(self) -> bytes:
        body = []
        for i, op in enumerate(self.ops):
            body += self.before.get(i, [])
            body += self.replace.get(i, [op])
            body += self.after.get(i, [])
        if self.front:
            # (el contenido de la página, entre q y Q: lo que va al frente se dibuja con el estado de al principio)
            body = [_op("q"), *body, _op("Q"), *self.front]
        return pikepdf.unparse_content_stream(self.back + body)


def state_at(ops: list, end: int, clips: bool = True) -> tuple[list, Matrix]:
    """The graphics state in force just before OPS[END], as operators to draw something with it from the start of
    the page: the clips (each with its own CTM), the transparency (gs), the colours, the line and the text; and the
    CTM there. Without CLIPS, the clips are left out."""

    @dataclasses.dataclass
    class State:
        ctm: Matrix = IDENTITY
        clips: list = dataclasses.field(default_factory=list)  # (CTM, path operators, W or W*)
        gs: list = dataclasses.field(default_factory=list)
        fill: list = dataclasses.field(default_factory=list)
        stroke: list = dataclasses.field(default_factory=list)
        line: dict = dataclasses.field(default_factory=dict)
        text: dict = dataclasses.field(default_factory=dict)

        def copy(self):
            return State(self.ctm, list(self.clips), list(self.gs), list(self.fill), list(self.stroke),
                         dict(self.line), dict(self.text))

    now, stack, path, clipping = State(), [], [], None
    for op in ops[:end]:
        if isinstance(op, pikepdf.ContentStreamInlineImage):
            continue
        name, args = str(op.operator), op.operands
        if name == "q":
            stack.append(now.copy())
        elif name == "Q":
            now = stack.pop() if stack else State()
        elif name == "cm" and len(args) == 6:
            now.ctm = mul(tuple(_nums(args)), now.ctm)
        elif name in CONSTRUCT:
            path.append(op)
        elif name in ("W", "W*"):
            clipping = op
        elif name in PAINT:
            if clipping is not None and path:
                now.clips.append((now.ctm, path, clipping))
            path, clipping = [], None
        elif name == "gs":
            now.gs.append(op)
        elif name in ("cs", "g", "rg", "k"):
            now.fill = [op]
        elif name in ("sc", "scn"):
            now.fill = now.fill[:1] + [op] if now.fill and str(now.fill[0].operator) == "cs" else [op]
        elif name in ("CS", "G", "RG", "K"):
            now.stroke = [op]
        elif name in ("SC", "SCN"):
            now.stroke = now.stroke[:1] + [op] if now.stroke and str(now.stroke[0].operator) == "CS" else [op]
        elif name in LINE_STATE:
            now.line[name] = op
        elif name in TEXT_STATE:
            now.text[name] = op
        elif name == "TD" and len(args) == 2:
            now.text["TL"] = _op("TL", -float(args[1]))
        elif name == '"' and len(args) == 3:
            now.text["Tw"], now.text["Tc"] = _op("Tw", args[0]), _op("Tc", args[1])
    out = []
    for ctm, ops_of_path, how in now.clips if clips else ():
        # (cada recorte con su propia matriz, y de vuelta: los siguientes, con la de la página)
        out += [_matrix_ops(ctm), *ops_of_path, how, _op("n"), _matrix_ops(inverse(ctm))]
    out += now.gs + now.fill + now.stroke + list(now.line.values()) + list(now.text.values())
    return out, now.ctm


def fill_colours(ops: list) -> dict[int, list]:
    """{index of an ET: the operators of the fill colour in force just after it}, for text_colour."""
    current: list = [_op("g", 0)]
    stack: list[list] = []
    pending: list = []
    out = {}
    for i, op in enumerate(ops):
        if isinstance(op, pikepdf.ContentStreamInlineImage):
            continue
        name = str(op.operator)
        if name == "q":
            stack.append(current)
        elif name == "Q":
            current = stack.pop() if stack else current
        elif name == "cs":
            pending = [op]
        elif name in ("sc", "scn"):
            current = pending + [op]
        elif name in ("g", "rg", "k"):
            current, pending = [op], []
        elif name == "ET":
            out[i] = list(current)
    return out


def set_contents(pdf: pikepdf.Pdf, index: int, data: bytes) -> None:
    pdf.pages[index].obj.Contents = pdf.make_stream(data)


def page_matrix(mpage: pymupdf.Page) -> Matrix:
    return shown_matrix(mpage)


def describe(obj: PageObject) -> list[tuple[str, str]]:
    """The properties of OBJ to show: (name, value), in the language of the interface."""
    x0, y0, x1, y1 = obj.rect
    mm = 25.4 / 72
    rows = [(tr("Kind"), tr(KINDS[obj.kind])),
            (tr("Place"), tr("{x} × {y} mm from the top left", x=round(x0 * mm, 1), y=round(y0 * mm, 1))),
            (tr("Size"), tr("{w} × {h} mm", w=round((x1 - x0) * mm, 1), h=round((y1 - y0) * mm, 1)))]
    if obj.kind == "text":
        fonts = sorted(obj.info.get("fonts", ()))
        rows.append((tr("Fonts"), ", ".join(f"{f} {s} pt" for f, s in fonts[:6])))
        rows.append((tr("Text"), obj.text.strip()[:300]))
    elif obj.kind == "image":
        w, h = obj.info.get("width", 0), obj.info.get("height", 0)
        shown = max(x1 - x0, 1e-6) / 72
        rows.append((tr("Pixels"), f"{w} × {h}"))
        rows.append((tr("Resolution"), tr("{dpi} dpi", dpi=round(w / shown))))
        rows.append((tr("Colour space"), obj.info.get("space", "")))
        rows.append((tr("Compression"), obj.info.get("filter", "") or tr("none")))
        rows.append((tr("Object"), f"{obj.xref} 0 R ({obj.name})"))
    elif obj.kind == "form":
        rows.append((tr("Object"), f"{obj.xref} 0 R ({obj.name})"))
    elif obj.kind == "path":
        paint = obj.info.get("paint", "")
        what = {"S": N_("Stroked"), "s": N_("Stroked"), "f": N_("Filled"), "F": N_("Filled"), "f*": N_("Filled"),
                "B": N_("Filled and stroked"), "B*": N_("Filled and stroked"), "b": N_("Filled and stroked"),
                "b*": N_("Filled and stroked")}.get(paint, "")
        if what:
            rows.append((tr("Painted"), tr(what)))
    scale = math.hypot(obj.ctm[0], obj.ctm[1])
    if obj.kind in ("text", "path") and abs(scale - 1) > 1e-3:
        rows.append((tr("Scale"), f"{scale:.3g}"))
    return rows
