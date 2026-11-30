"""Several files dropped or chosen at once: the first opens in the window, each of the others in a tab of its own
beside it (MainWindow.open_paths)."""

from __future__ import annotations

import pymupdf
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QApplication


def test_several_files_dropped(tmp_path, monkeypatch):
    from py_pdftools.gui import tabs
    from py_pdftools.gui.window import _WINDOWS, MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(tabs, "_ask_close_many", lambda parent, count, quitting: (True, True))
    paths = []
    for name in ("a", "b", "c"):
        doc = pymupdf.open()
        doc.new_page().insert_text((72, 72), name)
        doc.save(tmp_path / f"{name}.pdf")
        paths.append(tmp_path / f"{name}.pdf")
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(p)) for p in paths] + [QUrl.fromLocalFile(str(tmp_path / "x.txt"))])
        w.dropEvent(QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton,
                               Qt.KeyboardModifier.NoModifier))
        QApplication.processEvents()
        assert w.path == paths[0]
        assert w.host is not None and [x.path for x in w.host.windows()] == paths
    finally:
        for x in list(_WINDOWS) + [w]:
            x.annotations = x.saved = []
            if x.host is not None:
                x.host.close()
            x.close()
        QApplication.processEvents()
