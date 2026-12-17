"""Brillo y contraste, marcado mientras los niveles no son los normales, y Brillo y contraste normales a su lado."""

from PySide6.QtWidgets import QApplication

from py_pdftools.gui import reading


def test_ticked_while_changed(monkeypatch):
    QApplication.instance() or QApplication([])
    from py_pdftools.gui import levels_dialog
    from py_pdftools.gui.window import MainWindow

    monkeypatch.setattr(reading, "LEVELS", reading.NORMAL_LEVELS)
    w = MainWindow()
    try:
        assert not w.a_levels.isChecked() and not w.a_levels_normal.isEnabled()
        w.set_levels((20, 10, 1.5))
        assert w.a_levels.isChecked() and w.a_levels_normal.isEnabled()
        # (a click on the entry opens the dialog; closed, the mark is as the levels say, not as the click left it)
        monkeypatch.setattr(levels_dialog.LevelsDialog, "exec", lambda self: 0)
        w.a_levels.trigger()
        assert w.a_levels.isChecked()
        w.a_levels_normal.trigger()
        assert tuple(reading.LEVELS) == reading.NORMAL_LEVELS
        assert not w.a_levels.isChecked() and not w.a_levels_normal.isEnabled()
    finally:
        w.close()
        w.deleteLater()
