"""Escanear desde un escáner, como el complemento de escáner de PDF4QT: con scanimage, la orden de SANE (Linux; en
macOS, el sane-backends de Homebrew). Los dispositivos se listan con su descripción; sus opciones (origen: cristal o
alimentador; modo: color, gris, blanco y negro; resolución) se leen de lo que el propio dispositivo dice
(scanimage -A); cada página escaneada es un archivo TIFF en una carpeta temporal, y con ellas se hace el PDF
(pages/combine.from_images). Sin scanimage, nada de esto está."""

from __future__ import annotations

import dataclasses
import os
import re
import subprocess
from collections.abc import Callable
from pathlib import Path

from .interface import tr

TIMEOUT = 30  # seconds: listing the devices or their options
SCAN_TIMEOUT = 600  # seconds: one page, or a whole feeder


class ScanError(Exception):
    pass


@dataclasses.dataclass
class Device:
    name: str  # (as scanimage takes it: epson2:net:192.168.1.5)
    description: str


@dataclasses.dataclass
class Choices:
    """What a device offers: its sources, modes and resolutions, and those it has at first."""
    sources: list[str] = dataclasses.field(default_factory=list)
    modes: list[str] = dataclasses.field(default_factory=list)
    resolutions: list[int] = dataclasses.field(default_factory=list)
    source: str = ""
    mode: str = ""
    resolution: int = 300


def program() -> str | None:
    from .programs import find

    return find("scanimage")


def available() -> bool:
    return program() is not None


def _run(args: list[str], timeout: int = TIMEOUT) -> str:
    exe = program()
    if exe is None:
        raise ScanError(tr("scanimage (of SANE) is not installed: there is no scanning"))
    try:
        done = subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ScanError(tr("The scanner didn't answer")) from None
    except OSError as e:
        raise ScanError(str(e)) from None
    if done.returncode != 0:
        raise ScanError((done.stderr or done.stdout).strip().splitlines()[-1] if (done.stderr or done.stdout).strip()
                        else tr("scanimage failed"))
    return done.stdout


def devices() -> list[Device]:
    """The scanners SANE finds (those on the network too, if its backends look for them)."""
    out = _run(["--formatted-device-list=%d\t%v %m%n"])
    found = []
    for line in out.splitlines():
        name, _, description = line.partition("\t")
        if name.strip():
            found.append(Device(name.strip(), " ".join(description.split()) or name.strip()))
    return found


def _values(text: str) -> tuple[list[str], str]:
    """'Flatbed|ADF [Flatbed]' as (['Flatbed', 'ADF'], 'Flatbed')."""
    m = re.match(r"\s*(.*?)\s*(?:\[(.*?)\])?\s*$", text)
    listed, current = (m.group(1), m.group(2) or "") if m else (text, "")
    return [v.strip() for v in listed.split("|") if v.strip()], current.strip()


def _resolutions(text: str) -> list[int]:
    """'75|150|300|600dpi' or '50..1200dpi (in steps of 1)' as the resolutions to offer."""
    text = text.split("[")[0]
    if ".." in text:
        nums = [int(n) for n in re.findall(r"\d+", text)[:2]]
        if len(nums) == 2:
            low, high = nums
            return [r for r in (75, 100, 150, 200, 300, 400, 600, 1200) if low <= r <= high] or [low]
    return sorted({int(n) for n in re.findall(r"\d+", text)})


def choices(device: str) -> Choices:
    """What DEVICE offers (see Choices), as scanimage -A lists it."""
    out = _run(["-d", device, "-A"])
    found = Choices()
    for line in out.splitlines():
        m = re.match(r"\s+--(source|mode|resolution)\s+(.*)$", line)
        if not m:
            continue
        what, rest = m.groups()
        if what == "resolution":
            found.resolutions = _resolutions(rest)
            current = re.search(r"\[(\d+)", rest)
            if current:
                found.resolution = int(current.group(1))
        else:
            values, current = _values(rest)
            setattr(found, what + "s", values)
            setattr(found, what, current or (values[0] if values else ""))
    if found.resolutions and found.resolution not in found.resolutions:
        found.resolution = min(found.resolutions, key=lambda r: abs(r - 300))
    return found


def feeder(source: str) -> bool:
    """Whether SOURCE is a document feeder (ADF, Automatic Document Feeder, Duplex...)."""
    s = source.lower()
    return "adf" in s or "feeder" in s or "duplex" in s


def scan(device: str, folder: Path, resolution: int, mode: str = "", source: str = "", batch: bool = False,
         started: Callable[[subprocess.Popen], None] | None = None) -> list[Path]:
    """One page (or, with BATCH, every page of the feeder) scanned into FOLDER, as TIFF files named in order.
    STARTED gets the process, to stop it. Returns the files made (in order)."""
    exe = program()
    if exe is None:
        raise ScanError(tr("scanimage (of SANE) is not installed: there is no scanning"))
    folder.mkdir(parents=True, exist_ok=True)
    before = set(folder.glob("*.tif"))
    first = len(before) + 1
    args = [exe, "-d", device, "--format=tiff", f"--resolution={resolution}"]
    if mode:
        args.append(f"--mode={mode}")
    if source:
        args.append(f"--source={source}")
    if batch:
        args += [f"--batch={folder / 'page-%04d.tif'}", f"--batch-start={first}"]
        target = None
    else:
        target = folder / f"page-{first:04d}.tif"
    try:
        with (open(target, "wb") if target is not None else open(os.devnull, "wb")) as out:
            proc = subprocess.Popen(args, stdout=out, stderr=subprocess.PIPE)
            if started is not None:
                started(proc)
            _, err = proc.communicate(timeout=SCAN_TIMEOUT)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise ScanError(tr("The scanner didn't answer")) from None
    except OSError as e:
        raise ScanError(str(e)) from None
    made = sorted(set(folder.glob("*.tif")) - before)
    made = [p for p in made if p.stat().st_size > 0]
    if target is not None and target.exists() and target.stat().st_size == 0:
        target.unlink()
    # (el alimentador vacío al final de un lote da un error que no lo es: «Document feeder out of documents»)
    message = err.decode("utf-8", "replace").strip()
    if proc.returncode not in (0, 7) and not made:
        raise ScanError(message.splitlines()[-1] if message else tr("scanimage failed"))
    if not made:
        raise ScanError(tr("Nothing was scanned (is there paper in the feeder?)"))
    return made
