"""La contraseña de un documento protegido: pedida en una página de la ventana (lo demás apagado mientras), y
recordada en el depósito de claves del sistema si se pide: la vez siguiente abre sin preguntar; una guardada que
ya no sirve se olvida."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


@pytest.fixture
def window(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    from py_pdftools.gui.window import MainWindow

    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 700)
    w.show()
    yield w
    w.drop_work()
    w.close()
    QApplication.processEvents()


@pytest.fixture
def locked(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "SECRET")
    path = tmp_path / "locked.pdf"
    doc.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="right", owner_pw="owner")
    return path


@pytest.fixture
def kept(monkeypatch):
    """A keyring of the test's own (a dict), never the system's."""
    from py_pdftools.core import keyring_store as K

    store: dict = {}
    monkeypatch.setattr(K, "available", lambda: True)
    monkeypatch.setattr(K, "recall", lambda path: store.get(K._key(path), ""))
    monkeypatch.setattr(K, "keep", lambda path, pw: store.__setitem__(K._key(path), pw) or True)
    monkeypatch.setattr(K, "forget", lambda path: store.pop(K._key(path), None))
    return store


def test_the_page_asks_and_the_window_waits(window, locked, kept):
    from py_pdftools.gui.passwordpage import PasswordPage

    seen = {}
    steps = []

    def answer(page):
        seen["shown"] = page.isVisible()
        seen["menus off"] = not window.menuBar().isEnabled()
        seen["remember offered"] = page.remember.isVisible()
        QTest.keyClicks(page.field, "wrong")
        QTest.keyClick(page.field, Qt.Key.Key_Return)

    def answer_again(page):
        seen["error shown"] = page.error.isVisible()
        page.field.setText("right")
        page.remember.setChecked(True)
        page.b_open.click()

    todo = [answer, answer_again]

    def look():
        # Cada página, cuando está (no a una hora fija: abrir puede tardar en una tanda de pruebas cargada)
        page = window.centralWidget().findChild(PasswordPage)
        if todo and page is not None and page.isVisible() and page not in steps:
            steps.append(page)
            todo.pop(0)(page)

    poll = QTimer(interval=20)
    poll.timeout.connect(look)
    poll.start()
    assert window.open_path(locked)
    poll.stop()
    assert seen == {"shown": True, "menus off": True, "remember offered": True, "error shown": True}
    assert window.menuBar().isEnabled() and "SECRET" in window.doc[0].get_text()
    assert list(kept.values()) == ["right"]  # (kept, as asked)


def test_a_kept_password_opens_without_asking(window, locked, kept, monkeypatch):
    from py_pdftools.core import keyring_store as K

    kept[K._key(locked)] = "right"
    monkeypatch.setattr(window, "ask_password", lambda path, again=False: pytest.fail("asked"))
    assert window.open_path(locked) and "SECRET" in window.doc[0].get_text()


def test_a_kept_password_that_no_longer_opens_is_forgotten(window, locked, kept, monkeypatch):
    from py_pdftools.core import keyring_store as K

    kept[K._key(locked)] = "old"
    asked = []

    def ask(path, again=False):
        asked.append(again)
        window._keep_password = False
        return "right"

    monkeypatch.setattr(window, "ask_password", ask)
    assert window.open_path(locked)
    assert asked == [False] and kept == {}  # (asked once, as the first time; the old one forgotten)


def test_cancelled(window, locked, kept):
    from py_pdftools.gui.passwordpage import PasswordPage

    QTimer.singleShot(50, lambda: window.centralWidget().findChild(PasswordPage)._cancel())
    assert not window.open_path(locked) and window.doc is None and window.menuBar().isEnabled()


def test_without_the_library_nothing_is_kept(monkeypatch):
    import builtins

    from py_pdftools.core import keyring_store as K

    real = builtins.__import__

    def no_keyring(name, *a, **k):
        if name == "keyring":
            raise ImportError(name)
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_keyring)
    assert not K.available() and K.recall("/x.pdf") == "" and not K.keep("/x.pdf", "pw")
    K.forget("/x.pdf")
