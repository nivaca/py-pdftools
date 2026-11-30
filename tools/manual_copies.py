"""Las copias de los manuales que van con el programa (src/py_pdftools/help/MANUAL_en.pdf y MANUAL_es.pdf), que
Ayuda > Manual de usuario abre: hechas más pequeñas que las de docs/ (sus capturas a 150 ppp, como la copia más
pequeña «media» del programa), de 7 MB a 1,5 MB cada una. Se rehacen cada vez que cambian los manuales."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from py_pdftools.pages import reduce  # noqa: E402


def main() -> int:
    options = dict((name, o) for name, _t, _d, o in reduce.LEVELS)["medium"]
    for lang in ("en", "es"):
        source = ROOT / "docs" / f"MANUAL_{lang}.pdf"
        target = ROOT / "src" / "py_pdftools" / "help" / f"MANUAL_{lang}.pdf"
        reduce.reduce(source, target, options)
        print(f"{target.relative_to(ROOT)}: {target.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
