"""Editar el texto de una página en su propio flujo de contenido, como lo hace PDFCraft (crates/edit/src/text,
leído y portado aquí): el texto se interpreta operador por operador (sus fuentes, tamaños, colores y matrices), un
bloque son las piezas de texto que caen en su caja, agrupadas en líneas, y el texto nuevo se escribe con la misma
fuente, el mismo tamaño y el mismo color, en las mismas líneas: cada letra sin cambiar conserva su estilo, y la
nueva toma el de las que reemplaza. La fuente se conserva donde tiene los glifos (un subconjunto solo guarda los
que el documento usa); una palabra que no puede escribir va en la fuente estándar de su familia (Times, Helvetica,
Courier). El texto viejo se quita dejando su avance (un TJ con solo un número), así que lo que sigue en la misma
línea no se mueve. Lo demás de la página no se toca."""

from __future__ import annotations

import dataclasses
import difflib
import math

import pikepdf

from .interface import tr
from .pageobjects import IDENTITY, Matrix, apply, box_of, inverse, mul
from .pdffont import PdfFont, Standard

SHOWS = {"Tj", "TJ", "'", '"'}
FILL = {"g", "rg", "k", "cs", "sc", "scn"}


class TextEditError(ValueError):
    pass


@dataclasses.dataclass(frozen=True)
class Style:
    """How a piece of text looks: its font (the name in the resources), its size in the frame of the paragraph,
    its fill colour (the operators that set it), its horizontal scale, character spacing and rendering mode."""
    font: str
    size: float
    fill: tuple
    scale: float = 100.0
    spacing: float = 0.0
    render: int = 0


@dataclasses.dataclass
class Show:
    """One operator that shows text: where it is, what it shows, how, and how far it moves the pen."""
    index: int
    bt: int  # (its BT)
    op: str
    font: str
    size: float  # (Tf's)
    tm: Matrix
    ctm: Matrix
    th: float  # (Tz / 100)
    tc: float
    tw: float
    rise: float
    render: int
    fill: tuple
    text: str
    advance: float  # (in text space, Th included)

    @property
    def matrix(self) -> Matrix:
        return mul(self.tm, self.ctm)

    @property
    def start(self) -> tuple[float, float]:
        return apply(self.matrix, 0.0, self.rise)

    @property
    def end(self) -> tuple[float, float]:
        return apply(self.matrix, self.advance, self.rise)

    @property
    def scale(self) -> float:
        """How long one unit of text space up is, in user space (the size on the page per unit of Tf)."""
        m = self.matrix
        return math.hypot(m[2], m[3])

    def box(self) -> tuple[float, float, float, float]:
        s = self.size
        return box_of(self.matrix, ((0, self.rise - 0.25 * s), (self.advance, self.rise - 0.25 * s),
                                    (0, self.rise + 0.85 * s), (self.advance, self.rise + 0.85 * s)))


def _op(name: str, *operands) -> pikepdf.ContentStreamInstruction:
    return pikepdf.ContentStreamInstruction(list(operands), pikepdf.Operator(name))


def _num(v: float) -> float:
    return round(float(v), 4)


def fonts_of(page: pikepdf.Page) -> dict[str, PdfFont]:
    res = page.obj.get("/Resources")
    found = res.get("/Font") if isinstance(res, pikepdf.Dictionary) else None
    out = {}
    if isinstance(found, pikepdf.Dictionary):
        for key in found.keys():
            try:
                out[key] = PdfFont(found[key])
            except (pikepdf.PdfError, ValueError, TypeError, KeyError):
                continue
    return out


def interpret(ops: list, fonts: dict[str, PdfFont]) -> list[Show]:
    """Every text shown by OPS (the page's own content, not that of its forms), with its state."""

    @dataclasses.dataclass
    class G:
        ctm: Matrix = IDENTITY
        fill: tuple = ()
        tc: float = 0.0
        tw: float = 0.0
        th: float = 1.0
        tl: float = 0.0
        font: str = ""
        size: float = 0.0
        render: int = 0
        rise: float = 0.0

    g, stack = G(), []
    tm = tlm = IDENTITY
    bt = -1
    out: list[Show] = []

    def td(tx, ty):
        nonlocal tm, tlm
        tlm = mul((1.0, 0.0, 0.0, 1.0, tx, ty), tlm)
        tm = tlm

    def show(i, name, data: bytes | None, array=None):
        nonlocal tm
        font = fonts.get(g.font)
        text, adv = "", 0.0
        items = array if array is not None else [data]
        for item in items:
            if isinstance(item, (bytes, bytearray)):
                if font is None:
                    continue
                for code, n in font.codes(bytes(item)):
                    w = font.width(code) * g.size + g.tc + (g.tw if code == 32 and n == 1 else 0.0)
                    adv += w * g.th
                    text += font.text_of(code)
            else:
                move = -float(item) / 1000 * g.size * g.th
                adv += move
                # (un hueco grande entre letras es un espacio, también al empezar: así separa pdfTeX las palabras)
                if move > 0.2 * g.size * g.th and not text.endswith(" "):
                    text += " "
        out.append(Show(i, bt, name, g.font, g.size, tm, g.ctm, g.th, g.tc, g.tw, g.rise, g.render, g.fill,
                        text, adv))
        tm = mul((1.0, 0.0, 0.0, 1.0, adv, 0.0), tm)

    for i, op in enumerate(ops):
        if isinstance(op, pikepdf.ContentStreamInlineImage):
            continue
        name, args = str(op.operator), op.operands
        try:
            if name == "q":
                stack.append(dataclasses.replace(g))
            elif name == "Q":
                g = stack.pop() if stack else G()
            elif name == "cm" and len(args) == 6:
                g.ctm = mul(tuple(float(a) for a in args), g.ctm)
            elif name in ("cs", "g", "rg", "k"):
                g.fill = (op,)
            elif name in ("sc", "scn"):
                g.fill = (g.fill[0], op) if g.fill and str(g.fill[0].operator) == "cs" else (op,)
            elif name == "BT":
                tm = tlm = IDENTITY
                bt = i
            elif name == "Tf" and len(args) == 2:
                g.font, g.size = str(args[0]), float(args[1])
            elif name == "Tc":
                g.tc = float(args[0])
            elif name == "Tw":
                g.tw = float(args[0])
            elif name == "Tz":
                g.th = float(args[0]) / 100
            elif name == "TL":
                g.tl = float(args[0])
            elif name == "Ts":
                g.rise = float(args[0])
            elif name == "Tr":
                g.render = int(args[0])
            elif name == "Td":
                td(float(args[0]), float(args[1]))
            elif name == "TD":
                g.tl = -float(args[1])
                td(float(args[0]), float(args[1]))
            elif name == "Tm" and len(args) == 6:
                tm = tlm = tuple(float(a) for a in args)
            elif name == "T*":
                td(0.0, -g.tl)
            elif name == "Tj":
                show(i, name, bytes(args[0]))
            elif name == "'":
                td(0.0, -g.tl)
                show(i, name, bytes(args[0]))
            elif name == '"' and len(args) == 3:
                g.tw, g.tc = float(args[0]), float(args[1])
                td(0.0, -g.tl)
                show(i, name, bytes(args[2]))
            elif name == "TJ":
                show(i, name, None, [bytes(a) if isinstance(a, pikepdf.String) else float(a) for a in args[0]])
        except (ValueError, TypeError, IndexError):
            continue
    return out


# ----------------------------------------------------------------- the paragraph

@dataclasses.dataclass
class Line:
    shows: list[Show]
    along: float  # (where it starts, along the text's direction)
    end: float
    across: float  # (its baseline, across)
    text: str = ""
    styles: list = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Paragraph:
    """The text of a block as the page's own operators show it, by lines, with the style of every letter."""
    shows: list[Show]
    lines: list[Line]
    text: str
    styles: list[Style]  # (one per letter of TEXT)
    starts: list[tuple[int, str]]  # (where each line but the first begins in TEXT, and what joins it: a space,
    # a hyphen taken out, a line break)
    anchor: Show  # (the first shown: its BT and its CTM are where the new text goes)
    u: tuple[float, float]  # (the direction of the text, in user space)
    flowing: bool
    align: str
    lead: float  # (from one baseline to the next, in user space)
    shown: Matrix  # (from the user space to the page as shown)
    limit: float = math.inf  # (how far along no line may go: the margin, or the next column)
    floor: float = -math.inf  # (and how far across, downwards: the lowest text of the page)

    def frame(self) -> float:
        """How long one unit of the anchor's text space up is, in user space."""
        return self.anchor.scale


def _style(s: Show, frame: float) -> Style:
    k = s.scale / frame if frame else 1.0
    return Style(s.font, round(s.size * k, 3), s.fill, round(s.th * 100, 3), round(s.tc * k, 4), s.render)


def paragraph(page: pikepdf.Page, ops: list, shown: Matrix, rect, flowing: bool = False, align: str = "left",
              room: tuple[float, float] | None = None) -> Paragraph | None:
    """The paragraph of the page whose text falls in RECT (as the page is shown); None if the page's own
    operators show none there (text inside a form, say). ROOM: how far right and down (as the page is shown)
    its text may go (see text_room); else to the page's margins."""
    fonts = fonts_of(page)
    x0, y0, x1, y1 = rect
    chosen = []
    for s in interpret(ops, fonts):
        if not s.text.strip() or s.render == 7:
            continue
        b = s.box()
        c = apply(shown, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        if x0 - 1 <= c[0] <= x1 + 1 and y0 - 1 <= c[1] <= y1 + 1:
            chosen.append(s)
    if not chosen:
        return None
    anchor = min(chosen, key=lambda s: s.index)
    m = anchor.matrix
    norm = math.hypot(m[0], m[1]) or 1.0
    u = (m[0] / norm, m[1] / norm)
    for s in chosen:
        mm = s.matrix
        n = math.hypot(mm[0], mm[1]) or 1.0
        if abs(mm[0] / n - u[0]) > 0.02 or abs(mm[1] / n - u[1]) > 0.02:
            raise TextEditError(tr("The block has text in more than one direction"))
        if s.render >= 4:
            raise TextEditError(tr("The block's text also clips what follows"))
        if s.font not in fonts:
            raise TextEditError(tr("The block's font can't be read"))
        if fonts[s.font].vertical:
            raise TextEditError(tr("Vertical text can't be edited yet"))

    def along(p):
        return p[0] * u[0] + p[1] * u[1]

    def across(p):
        return u[0] * p[1] - u[1] * p[0]

    frame = anchor.scale
    # Líneas: las piezas de un mismo renglón, de arriba abajo, cada una de izquierda a derecha
    rows: list[list[Show]] = []
    for s in sorted(chosen, key=lambda s: (-across(s.start), along(s.start))):
        tol = 0.35 * s.size * s.scale
        if rows and abs(across(rows[-1][0].start) - across(s.start)) <= tol:
            rows[-1].append(s)
        else:
            rows.append([s])
    lines = []
    parts = []
    for row in rows:
        row.sort(key=lambda s: along(s.start))
        text, styles = "", []
        for k, s in enumerate(row):
            st = _style(s, frame)
            if k:
                gap = along(s.start) - along(row[k - 1].end)
                if gap > 0.15 * s.size * s.scale and not text.endswith(" ") and not s.text.startswith(" "):
                    text += " "
                    styles.append(styles[-1] if styles else st)
            text += s.text
            styles += [st] * len(s.text)
        # (los espacios de los extremos no son parte de la línea)
        while text.endswith(" "):
            text, styles = text[:-1], styles[:-1]
        while text.startswith(" "):
            text, styles = text[1:], styles[1:]
        lines.append(Line(row, along(row[0].start), max(along(s.end) for s in row), across(row[0].start), text,
                          styles))
    # Un párrafo, sus líneas en una (una palabra partida al final de una línea, unida otra vez); si no, línea a línea
    flowing = flowing and len(lines) > 1
    text, styles, starts = lines[0].text, list(lines[0].styles), []
    for ln in lines[1:]:
        if not flowing:
            text, styles = text + "\n", styles + [styles[-1] if styles else ln.styles[0]]
            starts.append((len(text), "newline"))
        elif text.endswith("-") and ln.text[:1].islower():
            text, styles = text[:-1], styles[:-1]
            starts.append((len(text), "hyphen"))
        else:
            text, styles = text + " ", styles + [styles[-1] if styles else ln.styles[0]]
            starts.append((len(text), "space"))
        text, styles = text + ln.text, styles + ln.styles
    steps = [lines[k].across - lines[k + 1].across for k in range(len(lines) - 1)]
    lead = sorted(steps)[len(steps) // 2] if steps else 1.2 * anchor.size * frame
    if align == "left" and len(lines) > 1:
        # (centrado o a la derecha, si todas las líneas comparten su centro o su final y no su comienzo)
        begins = [ln.along for ln in lines]
        ends = [ln.end for ln in lines]
        mids = [(a + b) / 2 for a, b in zip(begins, ends)]
        if max(begins) - min(begins) > 3:
            if max(mids) - min(mids) < 1.5:
                align = "center"
            elif max(ends) - min(ends) < 1.5:
                align = "right"
    # Hasta dónde puede llegar el texto: lo que diga ROOM, o el margen de la página
    back = inverse(shown)
    if room is not None:
        right, bottom = room
        limit = along(apply(back, right, (y0 + y1) / 2))
        floor = across(apply(back, (x0 + x1) / 2, bottom))
    else:
        box = [float(v) for v in page.obj.get("/MediaBox", [0, 0, 612, 792])]
        reach = [along((x, y)) for x in (box[0], box[2]) for y in (box[1], box[3])]
        limit, floor = max(reach) - min(36.0, 0.06 * (max(reach) - min(reach))), -math.inf
    limit = max(limit, max(ln.end for ln in lines))  # (never narrower than the text was)
    return Paragraph(chosen, lines, text, styles, starts, anchor, u, flowing, align, lead, shown, limit, floor)


def text_room(blocks: list[tuple[float, float, float, float]], rect, single_line: bool) -> tuple[float, float]:
    """How far right and down (as the page is shown) the text of the block at RECT may go, among the BLOCKS of
    text of its page: a paragraph, its own width; a line on its own, up to the next text on its right (another
    column) or the right edge of the page's text; and down to the lowest text of the page."""
    x0, y0, x1, y1 = rect
    area_right = max([b[2] for b in blocks] + [x1])
    bottom = max([b[3] for b in blocks] + [y1])
    if not single_line:
        return x1, bottom
    beside = [b[0] for b in blocks if b[1] < y1 and b[3] > y0 and b[0] >= x1 - 1 and tuple(b) != tuple(rect)]
    return (min(beside) - 4 if beside else area_right), bottom


# ----------------------------------------------------------------- the new text

def restyled(para: Paragraph, new: str) -> list[Style]:
    """A style for each letter of NEW: an unchanged letter keeps its own; a new one takes that of the letter it
    replaces, or of the one before it."""
    old, styles = para.text, para.styles
    out: list[Style] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == "equal":
            out += styles[i1:i2]
        elif tag == "replace":
            span = styles[i1:i2]
            out += [span[min(k, len(span) - 1)] for k in range(j2 - j1)]
        elif tag == "insert":
            near = out[-1] if out else styles[i1] if i1 < len(styles) else styles[-1]
            out += [near] * (j2 - j1)
    return out


@dataclasses.dataclass
class Piece:
    """A run of letters written in one font: the resource name, how to encode it, its width per letter."""
    resource: str
    data: bytes
    width: float  # (in the paragraph's frame, size included)
    style: Style


class Setter:
    """Writes letters in their own font where it has them, else in the standard font of its family."""

    def __init__(self, fonts: dict[str, PdfFont], overrides: dict):
        self.fonts = fonts
        self.overrides = overrides
        self.standards: dict[str, Standard] = {}  # (resource -> font: those to add to the page)
        self.substituted = False

    def _standard(self, style: Style) -> Standard:
        f = self.fonts.get(style.font)
        family = self.overrides.get("family") or (f.family if f else "sans-serif")
        bold = self.overrides.get("bold", f.bold if f else False)
        italic = self.overrides.get("italic", f.italic if f else False)
        std = Standard(family, bold, italic)
        self.standards[std.resource] = std
        return std

    def space_width(self, style: Style) -> float:
        """The width of a space in STYLE's font (its own space, or a third of the size)."""
        f = self.fonts.get(style.font)
        if f is not None and not self.overrides.get("restyle"):
            data = f.encode(" ")
            if data is not None:
                return f.width(f.codes(data)[0][0]) * style.size
            w = [f.width(c) for c, t in f.unicode.items() if t == " " and f.has_glyph(c)]
            if w:
                return w[0] * style.size
        return 0.33 * style.size

    def word(self, text: str, style: Style) -> Piece:
        """TEXT (no spaces) in STYLE: its own font if it can, or another subset of the same face on the page (some
        programs split a face in several), else the standard font of its family."""
        f = self.fonts.get(style.font)
        if f is not None and not self.overrides.get("restyle"):
            same = [style.font] + [k for k, g in self.fonts.items() if k != style.font and g.name == f.name]
            for name in same:
                g = self.fonts[name]
                data = g.encode(text)
                if data is not None:
                    w = sum(g.width(c) for c, _ in g.codes(data)) * style.size
                    return Piece(name, data, (w + style.spacing * len(text)) * style.scale / 100, style)
        std = self._standard(style)
        data = std.encode(text)
        if data is None:
            raise TextEditError(tr("Some letters can be shown neither in the text's font nor in {font}: {text}",
                                   font=std.base, text=text))
        self.substituted = self.substituted or not self.overrides.get("restyle")
        w = sum(std.width_of(ch) for ch in text) * style.size
        return Piece(std.resource, data, (w + style.spacing * len(text)) * style.scale / 100, style)


def _words(text: str, styles: list[Style]) -> list[tuple[str, list[Style]]]:
    """TEXT cut into words and single spaces (each with its styles)."""
    out, cur, st = [], "", []
    for ch, s in zip(text, styles):
        if ch == " ":
            if cur:
                out.append((cur, st))
            out.append((" ", [s]))
            cur, st = "", []
        else:
            cur += ch
            st.append(s)
    if cur:
        out.append((cur, st))
    return out


def _runs(word: str, styles: list[Style]) -> list[tuple[str, Style]]:
    """A word cut where its style changes."""
    out: list[tuple[str, Style]] = []
    for ch, s in zip(word, styles):
        if out and out[-1][1] == s:
            out[-1] = (out[-1][0] + ch, s)
        else:
            out.append((ch, s))
    return out


def _lines_of(para: Paragraph, new: str, styles: list[Style], setter: Setter) -> list[tuple[str, list[Style]]]:
    """NEW cut into lines: where the old lines began and the edit left that place as it was, a line begins
    again; a changed line that no longer fits its room sends its last words on, to the next line (in a paragraph)
    or to a line of its own below it (in other text)."""
    lines = para.lines
    room_left = min(ln.along for ln in lines)
    right = max(ln.end for ln in lines)
    frame = para.frame()

    def avail(k: int) -> float:
        start = lines[k].along if k < len(lines) else (lines[1].along if len(lines) > 1 else room_left)
        # (una línea sola, hasta el límite; las de un bloque de varias, hasta su borde; nunca más allá del límite)
        edge = para.limit if len(lines) == 1 else min(right, para.limit)
        return edge - start + 0.5

    def width(text: str, st: list[Style]) -> float:
        total = 0.0
        for word, ws in _words(text, st):
            total += (setter.space_width(ws[0]) if word == " " else
                      sum(setter.word(w, s).width for w, s in _runs(word, ws))) * frame
        return total

    def fill(text: str, st: list[Style], k: int) -> tuple[tuple[str, list[Style]], tuple[str, list[Style]]]:
        """The words of TEXT that fit line K, and the rest."""
        words = _words(text, st)
        row, row_st, rest_at = "", [], len(words)
        for idx, (word, ws) in enumerate(words):
            trial = row + word
            if word != " " and row.strip() and width(trial, row_st + ws) > avail(k):
                rest_at = idx
                break
            if word != " " and not row.strip() and width(word, ws) > avail(k):
                # Una palabra más larga que la línea: se parte donde llega al borde
                cut = 1
                while cut < len(word) and width(word[:cut + 1], ws[:cut + 1]) <= avail(k):
                    cut += 1
                row, row_st = word[:cut], ws[:cut]
                words = words[:idx + 1] + [(word[cut:], ws[cut:])] + words[idx + 1:]
                rest_at = idx + 1
                break
            row, row_st = trial, row_st + ws
        n = len(row.rstrip(" "))
        rest = words[rest_at:]
        while rest and rest[0][0] == " ":
            rest = rest[1:]
        return (row[:n], row_st[:n]), ("".join(w for w, _ in rest), [s for _, ws in rest for s in ws])

    if not para.flowing:
        out, pos = [], 0
        for line in new.split("\n"):
            st = styles[pos:pos + len(line)]
            pos += len(line) + 1
            k = len(out)
            if (k < len(lines) and line == lines[k].text) or not line or width(line, st) <= avail(k):
                out.append((line, st))
                continue
            # (demasiado larga: lo que no cabe, en líneas suyas debajo)
            while line:
                (row, row_st), (line, st) = fill(line, st, len(out))
                out.append((row, row_st))
        return out
    old = para.text
    blocks = [b for b in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes() if b[0] == "equal"]

    def mapped(i: int) -> int | None:
        for _, i1, i2, j1, _j2 in blocks:
            if i1 <= i < i2:
                return j1 + i - i1
        return None

    # Los cortes que el texto nuevo conserva: (dónde empieza la línea, cuántos caracteres los separan, guion)
    cuts = []
    for pos, kind in para.starts:
        j = mapped(pos)
        if j is None:
            continue
        if kind == "space":
            if j >= 1 and new[j - 1] == " " and mapped(pos - 1) == j - 1:
                cuts.append((j, 1, False))
        elif kind == "hyphen" and j >= 1 and new[j - 1] != " " and mapped(pos - 1) == j - 1:
            cuts.append((j, 0, True))
    segments, prev = [], 0
    for j, skip, hyphen in cuts + [(len(new) + 1, 0, False)]:
        end = min(j - skip, len(new))
        segments.append([new[prev:end], styles[prev:end], hyphen])
        prev = j
    out: list[tuple[str, list[Style]]] = []
    carry: tuple[str, list[Style]] = ("", [])
    for n, (text, st, _hyphen) in enumerate(segments):
        if carry[0]:
            text, st = carry[0] + " " + text, carry[1] + [carry[1][-1]] + st
            carry = ("", [])
        k = len(out)
        # (la línea partida con guion lo conserva al final)
        shown = text + ("-" if n + 1 < len(segments) and segments[n + 1][2] else "")
        shown_st = st + ([st[-1]] if shown != text and st else [])
        if "\n" not in text and (k < len(lines) and shown == lines[k].text or
                                 width(shown, shown_st) <= avail(k)):
            out.append((shown, shown_st))
            continue
        first, carry = fill(text.replace("\n", " "), st, k)
        out.append(first)
    while carry[0]:
        # (lo que sobra al final: líneas nuevas debajo)
        first, carry = fill(carry[0], carry[1], len(out))
        out.append(first)
    return out


@dataclasses.dataclass
class Rewritten:
    """What rewrite() made: the page's new content, whether some words went to a standard font, and how many
    lines the text has more than before (it may then run into what follows)."""
    data: bytes
    substituted: bool
    more_lines: int


def rewrite(ops: list, page: pikepdf.Page, para: Paragraph, new: str, overrides: dict | None = None) -> Rewritten:
    """The page's content with NEW in place of PARA's text.
    OVERRIDES (from the dialog): size, colour (r, g, b from 0 to 1), family, bold, italic, align. Only the lines
    that change are written again; the others keep their own operators."""
    overrides = dict(overrides or {})
    fonts = fonts_of(page)
    if any(k in overrides for k in ("family", "bold", "italic")):
        overrides["restyle"] = True
    text = new.replace("\r", "")
    styles = restyled(para, text) if text else []
    main = max(set(para.styles), key=para.styles.count) if para.styles else None
    restyle = bool(overrides.get("restyle"))
    if main is not None and overrides.get("size") and abs(overrides["size"] - main.size * para.frame()) > 0.01:
        k = overrides["size"] / (main.size * para.frame())
        styles = [dataclasses.replace(s, size=round(s.size * k, 3), spacing=s.spacing * k) for s in styles]
        restyle = True
    if overrides.get("colour") is not None:
        rgb = tuple(_num(v) for v in overrides["colour"])
        styles = [dataclasses.replace(s, fill=(_op("rg", *rgb),)) for s in styles]
        restyle = True
    align = overrides.get("align") or para.align
    restyle = restyle or align != para.align
    setter = Setter(fonts, overrides)
    frame = para.frame()
    u = para.u
    n = (-u[1], u[0])
    lines = para.lines
    rows = _lines_of(para, text, styles, setter) if text else []
    left = min(ln.along for ln in lines)
    right = max(ln.end for ln in lines)

    def origin(k: int, row_width: float, last: bool) -> tuple[float, float, float]:
        """Where line K starts (along, across), and the extra room for justifying it."""
        if k < len(lines):
            start, base = lines[k].along, lines[k].across
        else:
            start = lines[1].along if len(lines) > 1 else lines[0].along
            base = lines[-1].across - para.lead * (k - len(lines) + 1)
        if align in ("center", "right"):
            start = left if k else min(start, left)
        room = right - start - row_width
        if align == "center":
            return start + room / 2, base, 0.0
        if align == "right":
            return start + room, base, 0.0
        if align == "justify" and not last and para.flowing:
            return start, base, room
        return start, base, 0.0

    # Ninguna línea nueva por debajo del texto más bajo de la página
    if len(rows) > len(lines) and main is not None:
        last = lines[-1].across - para.lead * (len(rows) - len(lines))
        if last - 0.3 * main.size * frame < para.floor - 0.5:
            raise TextEditError(tr("The text doesn't fit above the lowest text of the page: shorten it, or make it "
                                   "smaller"))
    # Las líneas que quedan como estaban conservan sus operadores
    kept = {k for k, (row, st) in enumerate(rows)
            if not restyle and k < len(lines) and row == lines[k].text and st == lines[k].styles}
    anchor = para.anchor
    ctm_back = inverse(anchor.ctm)
    a0, b0, c0, d0 = anchor.tm[:4]
    body = [_op("q"), _op("BT"), _op("Tw", 0), _op("Ts", 0)]
    current: dict = {}
    for k, (row_text, row_styles) in enumerate(rows):
        if k in kept:
            continue
        items: list = []
        spaces = 0
        for word, st in _words(row_text, row_styles):
            if word == " ":
                items.append(("space", st[0]))
                spaces += 1
            else:
                items += [("piece", setter.word(w, s)) for w, s in _runs(word, st)]
        row_w = sum((setter.space_width(x) if kind == "space" else x.width) for kind, x in items) * frame
        start, base, room = origin(k, row_w, k == len(rows) - 1)
        extra = room / spaces / frame if spaces and room > 0 else 0.0
        p = (start * u[0] + base * n[0], start * u[1] + base * n[1])
        e, f = apply(ctm_back, *p)
        body.append(_op("Tm", _num(a0), _num(b0), _num(c0), _num(d0), _num(e), _num(f)))
        array: list = []

        def flush():
            if array:
                body.append(_op("TJ", pikepdf.Array([pikepdf.String(x) if isinstance(x, bytes) else _num(x)
                                                     for x in array])))
                array.clear()

        for kind, x in items:
            if kind == "space":
                # (un espacio: un hueco del ancho del espacio de la fuente, más lo que pida justificar)
                if "font" not in current:  # (no font yet: a space at the start of the line is left out)
                    continue
                gap = setter.space_width(x) + extra
                array.append(-gap / (current["size"] * current.get("th", 1.0)) * 1000)
                continue
            st, res = x.style, x.resource
            if current.get("font") != (res, st.size):
                flush()
                body.append(_op("Tf", pikepdf.Name("/" + res.lstrip("/")), _num(st.size)))
                current["font"], current["size"] = (res, st.size), st.size
            if current.get("fill") != st.fill:
                flush()
                body += list(st.fill) if st.fill else [_op("g", 0)]
                current["fill"] = st.fill
            if current.get("scale") != st.scale:
                flush()
                body.append(_op("Tz", _num(st.scale)))
                current["scale"], current["th"] = st.scale, st.scale / 100
            if current.get("spacing") != st.spacing:
                flush()
                body.append(_op("Tc", _num(st.spacing)))
                current["spacing"] = st.spacing
            if current.get("render") != st.render:
                flush()
                body.append(_op("Tr", st.render))
                current["render"] = st.render
            array.append(x.data)
        flush()
    body += [_op("ET"), _op("Q")]
    written = len(body) > 6

    # El texto viejo de las líneas cambiadas se quita, y cada pieza deja su avance: lo que sigue no se mueve
    dropped = {s.index: s for k, ln in enumerate(lines) if k not in kept for s in ln.shows}
    out = []
    for i, op in enumerate(ops):
        if i == anchor.bt and written:
            out += body
        s = dropped.get(i)
        if s is None:
            out.append(op)
            continue
        if s.op == "'":
            out.append(_op("T*"))
        elif s.op == '"':
            aw, ac, _ = op.operands
            out += [_op("Tw", aw), _op("Tc", ac), _op("T*")]
        if s.size and s.th:
            out.append(_op("TJ", pikepdf.Array([_num(-s.advance / (s.size * s.th) * 1000)])))
    # Las fuentes estándar usadas, en los recursos de la página
    if setter.standards:
        res = page.obj.get("/Resources")
        if not isinstance(res, pikepdf.Dictionary):
            page.obj.Resources = res = pikepdf.Dictionary()
        if not isinstance(res.get("/Font"), pikepdf.Dictionary):
            res.Font = pikepdf.Dictionary()
        for name, std in setter.standards.items():
            if "/" + name not in res.Font:
                res.Font["/" + name] = std.dictionary()
    return Rewritten(pikepdf.unparse_content_stream(out), setter.substituted, max(0, len(rows) - len(lines)))
