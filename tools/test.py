#!/usr/bin/env python3
"""Corre a la vez las pruebas de py-pdftools: uv run python tools/test.py [-j N] [-v] [-x NOMBRE] [NOMBRE ...]

Cada archivo de pruebas (tests/**/test_*.py) corre en un proceso de pytest propio, tantos a la vez como
procesadores tenga el computador (-j lo cambia), primero los más lentos (según lo que tardaron la vez anterior,
guardado en build/test-times.json); así, la suite entera tarda más o menos lo que su archivo más lento, y no la
suma de todos. Los tres archivos más largos van partidos en tres procesos cada uno (SPLIT), y la caché de
fuentes de LuaLaTeX se hace una sola vez para todos (build/test-texmf-var). Cada proceso tiene su carpeta
personal, su carpeta temporal de pytest y su carpeta de ejecución (donde va el enchufe del programa en segundo
plano), además de la configuración propia que cada prueba ya tiene (conftest.py) y su pantalla virtual (Xvfb,
si está instalado).

Los NOMBRE eligen qué correr: un archivo (test_findbar), un patrón (test_*bar*) o una carpeta (pages). Al
final aparecen los archivos que fallaron, con su salida, y los totales; -v muestra además cada archivo a medida
que termina. El código de salida es 1 si falló alguna prueba. (uv run pytest las corre una tras otra, como
antes.) Así las corren también la publicación y el %check del RPM, con el Python del sistema y el paquete ya
instalado en su raíz de construcción.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
# Los archivos que más tardan, que arrancan primero cuando no hay tiempos guardados (en el RPM, en una copia
# nueva): medidos con -v el 2026-12-17, con 28 procesadores, por su ruta en tests/
SLOW = ("test_navigation.py", "annotate/test_gui.py", "test_pandoc.py", "pages/test_reduce.py", "impose/test_gui.py",
        "test_ocr.py", "test_fetch.py", "test_formula.py", "redact/test_gui.py", "pages/test_gui.py",
        "test_printsafety.py", "test_renderer.py", "annotate/test_sidecar_gui.py", "signatures/test_sign.py")
# Files with many tests, each run in so many processes (a test of every N in each; see conftest.py): alone,
# each took longer than the rest of the suite together.
SPLIT = {"test_navigation.py": 3, "annotate/test_gui.py": 3, "test_pandoc.py": 3}
# How long each part took the last time, so that the slowest start first even as they change.
TIMES = ROOT / "build" / "test-times.json"
# La caché de fuentes de LuaLaTeX, una para todos los procesos: cada carpeta personal nueva la rehacía (5 s
# solo, más de un minuto con la máquina llena), en cada proceso que usa LaTeX.
TEXMFVAR = ROOT / "build" / "test-texmf-var"


class Part(NamedTuple):
    """A test file, or one of the parts of a file in SPLIT (shard I of N)."""
    path: Path
    shard: int = 0
    of: int = 1

    @property
    def name(self) -> str:
        name = self.path.relative_to(TESTS).as_posix()
        return name if self.of == 1 else f"{name} [{self.shard + 1}/{self.of}]"


def saved_times() -> dict[str, float]:
    """The seconds each part took the last time (none if never run here, or the file is spoilt)."""
    try:
        times = json.loads(TIMES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: float(v) for k, v in times.items() if isinstance(v, (int, float))} if isinstance(times, dict) else {}


def save_times(times: dict[str, float]):
    """The times of this run added to those kept (a run of a few files keeps the others')."""
    try:
        TIMES.parent.mkdir(exist_ok=True)
        TIMES.write_text(json.dumps({**saved_times(), **times}, indent=0, sort_keys=True), encoding="utf-8")
    except OSError:
        pass  # (una carpeta de solo lectura: el orden de SLOW basta)


def font_cache(env: dict):
    """LuaLaTeX's font names made once, before the tests, in TEXMFVAR, which all the processes share (0.3 s when
    they are already there). Without luaotfload-tool, or if it fails, each process makes its own, as before."""
    tool = shutil.which("luaotfload-tool")
    if not tool:
        return
    try:
        TEXMFVAR.mkdir(parents=True, exist_ok=True)
        done = subprocess.run([tool, "--update"], env={**env, "TEXMFVAR": str(TEXMFVAR)},
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
    except (OSError, subprocess.SubprocessError):
        return
    if done.returncode == 0:
        env["TEXMFVAR"] = str(TEXMFVAR)


def matches(p: Path, names: list[str]) -> bool:
    """Whether the test file P is one of NAMES: a file (test_findbar), a pattern (test_*bar*) or a folder (pages)."""
    return any(fnmatch.fnmatch(p.name, n) or fnmatch.fnmatch(p.stem, n) or n in p.relative_to(TESTS).parts[:-1]
               for n in names)


def files(names: list[str], exclude: list[str] = ()) -> list[Part]:
    """The parts to run, the slowest first: by the times kept, else by SLOW, then the rest alphabetically."""
    found = sorted(TESTS.rglob("test_*.py"))
    if names:
        found = [p for p in found if matches(p, names)]
    # (los que se dejan fuera, como test_packaging en la integración continua, que no tiene el árbol de fuentes)
    found = [p for p in found if not matches(p, list(exclude))]
    parts = []
    for p in found:
        n = SPLIT.get(p.relative_to(TESTS).as_posix(), 1)
        parts += [Part(p, i, n) for i in range(n)]
    times = saved_times()

    def rank(part: Part) -> tuple[int, float]:
        # Con tiempos guardados, el más lento primero; un archivo nuevo, después, por SLOW y luego por nombre.
        if part.name in times:
            return 0, -times[part.name]
        name = part.path.relative_to(TESTS).as_posix()
        return 1, SLOW.index(name) if name in SLOW else len(SLOW)

    return sorted(parts, key=rank)


def run(part: Part, work: Path, env: dict) -> tuple[Part, int, str, float]:
    """PART run by pytest in a process of its own: (part, exit status, output, seconds)."""
    path = part.path
    own = work / re.sub(r"[^\w.-]", "_", f"{path.relative_to(TESTS)}.{part.shard}")
    for sub in ("home", "tmp", "run"):
        (own / sub).mkdir(parents=True, exist_ok=True)
    (own / "run").chmod(0o700)
    env = {**env, "HOME": str(own / "home"), "XDG_RUNTIME_DIR": str(own / "run")}
    if part.of > 1:
        env["PY_PDFTOOLS_TEST_SHARD"] = f"{part.shard}/{part.of}"
    start = time.time()
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                           "-o", "faulthandler_timeout=120", f"--basetemp={own / 'tmp'}", str(path)],
                          cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          errors="replace")
    return part, done.returncode, done.stdout, time.time() - start


def counts(output: str) -> dict[str, int]:
    """{'passed': n, 'failed': n, 'skipped': n, 'error': n} of pytest's summary: the last line that says how long
    it took (not simply the last line: Qt may write something after it, as a process ends)."""
    lines = [line for line in output.splitlines() if re.search(r"\bin \d+(\.\d+)?s\b", line)]
    last = lines[-1] if lines else ""
    return {k: int(n) for n, k in re.findall(r"(\d+) (passed|failed|skipped|errors?)", last)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="tools/test.py",
                                     description="Run the tests of py-pdftools, each file in a process of its own, "
                                                 "at once.")
    parser.add_argument("names", nargs="*", metavar="NAME", help="files, patterns or folders to run (default: all)")
    parser.add_argument("-j", "--jobs", type=int, default=os.cpu_count() or 2,
                        help="how many at a time (default: the processors)")
    parser.add_argument("-v", "--verbose", action="store_true", help="show each file as it ends")
    parser.add_argument("-x", "--exclude", action="append", default=[], metavar="NAME",
                        help="leave out these files, patterns or folders (may be given again)")
    args = parser.parse_args(argv)
    todo = files(args.names, args.exclude)
    if not todo:
        print("tools/test.py: no tests match " + " ".join(args.names), file=sys.stderr)
        return 2
    work = Path(tempfile.mkdtemp(prefix="py-pdftools-tests-"))
    # (dibujos fuera de la pantalla si nada se pidió: los de Xvfb o el escritorio siguen en manos de conftest.py)
    env = {**os.environ}
    font_cache(env)
    start = time.time()
    failed: list[tuple[Part, str]] = []
    totals: dict[str, int] = {}
    took: dict[str, float] = {}
    try:
        with ThreadPoolExecutor(max(1, args.jobs)) as pool:
            jobs = [pool.submit(run, path, work, env) for path in todo]
            for n, job in enumerate(as_completed(jobs), 1):
                part, status, output, seconds = job.result()
                took[part.name] = round(seconds, 1)
                found = counts(output)
                for k, v in found.items():
                    totals[k] = totals.get(k, 0) + v
                # (5: pytest no encontró pruebas en el archivo; no es un fallo)
                if status not in (0, 5):
                    failed.append((part, output))
                if args.verbose or status not in (0, 5):
                    mark = "ok" if status in (0, 5) else "FAILED"
                    print(f"[{n}/{len(todo)}] {part.name}: {found.get('passed', 0)} passed, "
                          f"{seconds:.1f}s, {mark}", flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    save_times(took)
    for part, output in failed:
        print(f"\n{'=' * 70}\n{part.name}\n{'=' * 70}\n{output.rstrip()}")
    said = ", ".join(f"{v} {k}" for k, v in sorted(totals.items()))
    files_run = len({part.path for part in todo})
    print(f"\n{said} ({files_run} files) in {time.time() - start:.1f}s: "
          + (f"FAILED ({len(failed)} files)" if failed else "OK"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
