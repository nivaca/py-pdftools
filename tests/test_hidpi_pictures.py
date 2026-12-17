"""Las miniaturas y las portadas de la pantalla de inicio, con todos los píxeles de una pantalla de escala 2: se
dibujaban al tamaño lógico y Qt las duplicaba, borrosas. Cada escala en un proceso propio (QT_SCALE_FACTOR)."""

import json
import os
import subprocess
import sys

import pymupdf

PROBE = r"""
import json, sys
from pathlib import Path
from PySide6.QtWidgets import QApplication
app = QApplication([])
from py_pdftools.gui import startscreen
from py_pdftools.gui.window import MainWindow
w = MainWindow()
w.resize(900, 700)
w.show()
assert w.open_path(Path(sys.argv[1]))
import time
end = time.time() + 20
while time.time() < end:
    app.processEvents()
    if 0 in w._thumbs and not w.pages.item(0).icon().isNull():
        break
    w._draw_thumbnails()
    time.sleep(0.01)
size = w.thumb
pixmap = w.pages.item(0).icon().pixmap(size, w.pages.devicePixelRatioF())
cover, _, _ = startscreen.first_page(Path(sys.argv[1]))
icon = startscreen.framed(cover).pixmap(startscreen.PICTURE + 8, startscreen.PICTURE + 8)
print(json.dumps({"thumb": [w._thumbs[0].width(), size.width()], "thumb_ratio": pixmap.devicePixelRatio(),
                  "cover": [cover.width(), cover.height()], "icon_ratio": icon.devicePixelRatio()}))
w.drop_work()
"""


def probe(tmp_path, scale):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "A page")
    path = tmp_path / f"p{scale}.pdf"
    doc.save(path)
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR=str(scale),
               XDG_CONFIG_HOME=str(tmp_path / f"x{scale}"), PY_PDFTOOLS_CONFIG=str(tmp_path / f"c{scale}.toml"),
               PY_PDFTOOLS_SOCKET=f"hidpi-test-{scale}-{os.getpid()}")
    out = subprocess.run([sys.executable, "-c", PROBE, str(path)], env=env, capture_output=True, text=True,
                         timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_thumbnails_and_covers_at_the_screen_s_scale(tmp_path):
    one, two = probe(tmp_path, 1), probe(tmp_path, 2)
    # (at a scale of 1, as before: the picture as wide as the thumbnail, at most)
    assert one["thumb"][0] <= one["thumb"][1] + 1 and one["thumb_ratio"] == 1
    # at 2, twice the pixels, shown at the same logical size
    assert two["thumb"][0] >= 1.9 * one["thumb"][0] and two["thumb_ratio"] == 2
    assert max(two["cover"]) >= 1.9 * max(one["cover"]) and two["icon_ratio"] == 2 and one["icon_ratio"] == 1
