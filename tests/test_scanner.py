"""Escanear (core/scanner.py, gui/scan_dialog.py) con un scanimage de prueba, que hace páginas de verdad."""

import os
import sys
import textwrap

import pymupdf
import pytest

from py_pdftools.core import scanner

pytestmark = pytest.mark.skipif(os.name == "nt", reason="scanimage is SANE's: Linux and macOS")

FAKE = textwrap.dedent('''\
    import sys
    from PIL import Image, ImageDraw
    args = sys.argv[1:]
    if any(a.startswith("--formatted-device-list") for a in args):
        print("test:0\\tNoname frontend-tester")
        print("epson2:net:10.0.0.5\\tEpson PID 08BC flatbed scanner")
        sys.exit(0)
    if "-A" in args:
        print("All options specific to device `test:0':")
        print("    --mode Gray|Color|Lineart [Gray]")
        print("    --resolution 50..1200dpi (in steps of 1) [150]")
        print("    --source Flatbed|Automatic Document Feeder [Flatbed]")
        sys.exit(0)
    def page(n):
        img = Image.new("L", (400, 560), 235)
        ImageDraw.Draw(img).text((40, 40), f"Page {{n}}", fill=0)
        return img
    batch = [a for a in args if a.startswith("--batch=")]
    if batch:
        start = int(next(a for a in args if a.startswith("--batch-start=")).split("=")[1])
        for n in range(start, start + 3):
            page(n).save(batch[0].split("=", 1)[1] % n, "TIFF")
        sys.stderr.write("scanimage: sane_start: Document feeder out of documents\\n")
        sys.exit(7)
    page(1).save(sys.stdout.buffer, "TIFF")
''')


@pytest.fixture
def fake(tmp_path, monkeypatch):
    folder = tmp_path / "bin"
    folder.mkdir()
    # (a shell script that runs the fake with this Python: a #! line can't hold a path with spaces, as macOS's)
    (folder / "fake_scanimage.py").write_text(FAKE.format())
    exe = folder / "scanimage"
    exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{folder / "fake_scanimage.py"}" "$@"\n')
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
    return exe


def test_devices_and_choices(fake):
    assert scanner.available()
    found = scanner.devices()
    assert [d.name for d in found] == ["test:0", "epson2:net:10.0.0.5"]
    assert found[1].description == "Epson PID 08BC flatbed scanner"
    offered = scanner.choices("test:0")
    assert offered.modes == ["Gray", "Color", "Lineart"] and offered.mode == "Gray"
    assert offered.sources == ["Flatbed", "Automatic Document Feeder"] and offered.source == "Flatbed"
    assert 300 in offered.resolutions and offered.resolution == 150
    assert scanner.feeder("Automatic Document Feeder") and scanner.feeder("ADF Duplex") and not scanner.feeder("Flatbed")


def test_scanning(fake, tmp_path):
    folder = tmp_path / "pages"
    one = scanner.scan("test:0", folder, 150, "Gray", "Flatbed")
    assert [p.name for p in one] == ["page-0001.tif"]
    three = scanner.scan("test:0", folder, 150, "Gray", "Automatic Document Feeder", batch=True)
    assert [p.name for p in three] == ["page-0002.tif", "page-0003.tif", "page-0004.tif"]  # (exit 7: the end)


def test_in_the_window(fake, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui import tabs
    from py_pdftools.gui.scan_dialog import ScanDialog
    from py_pdftools.gui.window import MainWindow

    w = MainWindow()
    d = ScanDialog(w, ocr=False)
    try:
        assert len(d.find_devices()) == 2 and d.mode.currentText() == "Gray"
        d.source.setCurrentIndex(1)
        assert d.batch.isChecked()
        d.scan()
        d.worker.wait(20000)
        QApplication.processEvents()
        assert d.pages.count() == 3 and d.make.isEnabled()
        d.pages.setCurrentRow(0)
        d.pages.item(0).setSelected(True)
        d.remove_chosen()
        assert [p.name for p in d.paths()] == ["page-0002.tif", "page-0003.tif"]
        target = tmp_path / "scan.pdf"
        w.ask_new_pdf = lambda title, name: target
        made = w.scan_dialog(d)
        assert made is not None and len(pymupdf.open(target)) == 2
        assert not d.folder.exists()  # (the scanned files taken away)
        for win in list(tabs._HOSTS) + [made]:
            win.close()
    finally:
        w.close()
        w.deleteLater()
