"""Tras una actualización, un aviso con Novedades, una sola vez; nada tras una primera instalación, ni con el
ajuste desactivado."""

from py_pdftools import __version__
from py_pdftools.core import config
from py_pdftools.gui import new_version_notice


class Window:
    def __init__(self):
        self.said = []

    def notify(self, text, actions=(), error=False):
        self.said.append((text, [label for label, _ in actions]))

    def whats_new(self):
        pass


def test_once_after_an_update():
    win = Window()
    config.set("seen_version", "")  # (a first install: nothing to say)
    assert not new_version_notice(win) and config.get("seen_version") == __version__
    config.set("seen_version", "1.0.0")
    assert new_version_notice(win)
    assert win.said == [(f"py-pdftools {__version__}: there are new things", ["What's new"])]
    assert not new_version_notice(win)  # (once)
    config.set_many({"seen_version": "1.0.0", "whats_new_notice": False})
    assert not new_version_notice(win) and len(win.said) == 1 and config.get("seen_version") == __version__
