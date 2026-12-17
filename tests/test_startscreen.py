"""La pantalla de inicio (startscreen.py): los recientes, con su primera página, su título y su autor, si el
ajuste lo pide (apagado al principio: entonces solo las tareas y cómo abrir un documento)."""

import pymupdf
import pytest


@pytest.fixture
def window(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.core import config
    from py_pdftools.gui.window import MainWindow

    config.set("start_screen", True)  # (the recent documents: off at first, see test_off_at_first)
    w = MainWindow()
    yield w
    w.drop_work()
    w.close()
    w.deleteLater()


def made(path, title=""):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "First page", fontsize=30)
    if title:
        doc.set_metadata({"title": title, "author": "Vergilius"})
    doc.save(path)
    return path


def test_the_recent_documents(window, tmp_path):
    from PySide6.QtCore import Qt

    from py_pdftools.gui.startscreen import first_page

    assert window.start.isVisibleTo(window) and not window.canvas.isVisibleTo(window)
    assert window.start.grid.count() == 0 and window.start.empty.isVisibleTo(window)
    a, b = made(tmp_path / "a.pdf", "Aeneis"), made(tmp_path / "b.pdf")
    window._set_recent([a.resolve(), b.resolve(), tmp_path / "gone.pdf"])
    window.show_start()
    grid = window.start.grid
    assert grid.count() == 2  # (not the file that is gone)
    image, title, author = first_page(a)
    assert image is not None and image.height() == 160 and (title, author) == ("Aeneis", "Vergilius")
    assert first_page(b)[1:] == ("b", "")
    while window.start._waiting:
        window.start._draw_next()
    assert grid.item(0).text() == "Aeneis\nVergilius"
    # Un clic lo abre: las páginas en lugar de la pantalla de inicio
    window.start._open(grid.item(1))
    assert window.path == b.resolve() or window.path == b
    assert window.canvas.isVisibleTo(window) and not window.start.isVisibleTo(window)
    assert grid.item(0).data(Qt.ItemDataRole.UserRole)
    window.start.forget.emit(a.resolve())
    assert a.resolve() not in window.recent_files()


def test_turned_off(window, tmp_path):
    """Without the recent documents: the tasks and how to open one, and no first page read or drawn."""
    from py_pdftools.core import config

    window._set_recent([made(tmp_path / "a.pdf").resolve()])
    config.set("start_screen", False)
    window.show_start()
    start = window.start
    assert start.isVisibleTo(window) and not window.canvas.isVisibleTo(window)
    assert start.grid.count() == 0 and not start._waiting and not start.grid.isVisibleTo(window)
    assert start.empty.isVisibleTo(window) and "Ctrl+O" in start.empty.text()
    assert "No recent" not in start.empty.text() and start.task_buttons


def test_off_at_first(tmp_path, monkeypatch):
    """The recent documents are off at first; a new window, without them, starts (in 1.40.0 and 1.41.0 it
    failed: the screen asked for the action of the thumbnails before the menus had made it), with the
    buttons of the tasks, and without the thumbnails."""
    from PySide6.QtWidgets import QApplication

    from py_pdftools.core import config

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    assert config.get("start_screen") is False
    w = MainWindow()
    try:
        assert w.start.isVisibleTo(w) and not w.start.grid.isVisibleTo(w)
        from py_pdftools.gui.startscreen import TASKS

        assert set(w.start.task_buttons) == {name for name, _ in TASKS if getattr(w, name, None) is not None}
        assert "a_open" in w.start.task_buttons
        QApplication.processEvents()  # (the thumbnails are hidden a moment later: see show_start)
        assert not w.thumbs_box.isVisibleTo(w)
    finally:
        w.drop_work()
        w.close()
        w.deleteLater()


def test_the_list_cleared_by_its_button(window, tmp_path, monkeypatch):
    """Clear the list, beside the title: asked first, then the recent documents forgotten (the files stay), in
    every window."""
    a = made(tmp_path / "a.pdf")
    window._set_recent([a.resolve()])
    window.show_start()
    assert window.start.clear.isVisibleTo(window)
    # (la respuesta No: nada cambia)
    asked = []
    monkeypatch.setattr(window.start, "confirm_clear", lambda: asked.append(1) or False)
    window.start.clear.click()
    assert asked and window.recent_files() == [a.resolve()] and window.start.grid.count() == 1
    monkeypatch.setattr(window.start, "confirm_clear", lambda: True)
    window.start.clear.click()
    assert window.recent_files() == [] and a.exists()
    assert window.start.grid.count() == 0 and not window.start.clear.isVisibleTo(window)
    assert window.start.empty.isVisibleTo(window)
    window.m_recent.aboutToShow.emit()
    assert not window.m_recent.actions()[-1].isEnabled()  # (File ▸ Open recent: empty too)


def test_no_thumbnails_over_the_start_screen(window, tmp_path):
    """The panel of thumbnails is hidden while the start screen shows, and back with a document; F7 keeps its
    setting."""
    from PySide6.QtWidgets import QApplication

    window.show_start()
    QApplication.processEvents()  # (hidden a moment later: a document that replaces another doesn't hide them)
    assert window.start.isVisibleTo(window) and not window.thumbs_box.isVisibleTo(window)
    assert window.a_thumbs.isChecked()
    # (F7 sin documento: el ajuste cambia, el panel sigue oculto)
    window.a_thumbs.setChecked(False)
    window.a_thumbs.setChecked(True)
    assert not window.thumbs_box.isVisibleTo(window)
    assert window.open_path(made(tmp_path / "a.pdf"))
    assert window.thumbs_box.isVisibleTo(window) and not window.start.isVisibleTo(window)


def test_progress_and_pins(window, tmp_path):
    """A recent document shows how far it was read (page of how many, and a bar), and can be pinned to the top."""
    import json

    from PySide6.QtCore import Qt

    doc = pymupdf.open()
    for _ in range(10):
        doc.new_page()
    doc.save(tmp_path / "long.pdf")
    long, short = (tmp_path / "long.pdf").resolve(), made(tmp_path / "short.pdf").resolve()
    window._set_recent([short, long])
    places = {window._file_key(long): [3, 0.0, 1.0, "", {}]}  # (left at its fourth page)
    window.settings.setValue("places", json.dumps(places))
    window.show_start()
    start = window.start
    while start._waiting:
        start._draw_next()
    texts = {start.grid.item(i).data(Qt.ItemDataRole.UserRole): start.grid.item(i).text()
             for i in range(start.grid.count())}
    assert "page 4 of 10" in texts[str(long)] and "page" not in texts[str(short)]
    assert start.grid.item(0).data(Qt.ItemDataRole.UserRole) == str(short)
    start.pin(long, True)
    assert start.grid.item(0).data(Qt.ItemDataRole.UserRole) == str(long)
    start.pin(long, False)
    assert start.grid.item(0).data(Qt.ItemDataRole.UserRole) == str(short)


def test_the_tasks_offered(window, monkeypatch):
    """Without a document, the start screen offers what can be done without one: each button runs its command of
    the menus, and is greyed when that command can't be used."""
    w = window
    w.show_start()
    start = w.start
    names = [b.text() for b in start.task_buttons.values()]
    assert names == ["Open", "Combine files", "PDF from pictures", "From a document", "Run steps"]
    asked = []
    monkeypatch.setattr(w, "combine_dialog", lambda *a: asked.append("combine"))
    start.task_buttons["a_combine"].click()
    assert asked == ["combine"]
    w.a_images.setEnabled(False)
    assert not start.task_buttons["a_images"].isEnabled()
    w.a_images.setEnabled(True)
    assert start.task_buttons["a_images"].isEnabled()


def test_a_document_replaced_keeps_the_thumbnails(window, tmp_path):
    """A document opened in place of another leaves the window a moment with none: the thumbnails stay, so the
    width of the view doesn't change twice (a fit redone late changed the zoom set after it, on Windows)."""
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QApplication

    assert window.open_path(made(tmp_path / "a.pdf"))
    QApplication.processEvents()
    hidden = []

    class Watch(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Type.Hide:
                hidden.append(1)
            return False

    watch = Watch()
    window.thumbs_box.installEventFilter(watch)
    assert window.open_path(made(tmp_path / "b.pdf"))
    QApplication.processEvents()
    window.thumbs_box.removeEventFilter(watch)
    assert not hidden and window.thumbs_box.isVisibleTo(window)


def test_the_keys_named_are_the_keys_in_use(window):
    """The start screen names the keys of Open and Find a command as they are now: a profile of keys, or
    Settings > Shortcuts, may have changed them (with Okular's, Ctrl+Shift+P is Present), or left none."""
    from PySide6.QtGui import QKeySequence

    start = window.start
    start.refresh(False)
    assert "Ctrl+O" in start.empty.text()
    assert window.a_palette.shortcut().toString(QKeySequence.SequenceFormat.NativeText) in start.empty.text()
    window.a_palette.setShortcut(QKeySequence("Ctrl+K"))
    window.a_open.setShortcut(QKeySequence())
    start.refresh(False)
    text = start.empty.text()
    assert "Ctrl+K finds any command" in text and "Ctrl+Shift+P" not in text
    assert "File ▸ Open, or drop it here" in text and "Ctrl+O" not in text
    window.a_palette.setShortcut(QKeySequence())
    start.refresh(False)
    assert "Help ▸ Find a command… finds any command" in start.empty.text()


def test_recent_files_that_tell_themselves_apart(window, tmp_path):
    """File > Open recent: a repeated name with its folder, a missing file greyed (Remove the missing ones
    takes it out), the pinned ones at the top."""
    import json

    import pymupdf

    paths = []
    for folder in ("a", "b", "c"):
        (tmp_path / folder).mkdir()
        doc = pymupdf.open()
        doc.new_page()
        name = "notes.pdf" if folder != "c" else "other.pdf"
        doc.save(tmp_path / folder / name)
        paths.append(tmp_path / folder / name)
    gone = tmp_path / "gone.pdf"
    window.m_recent.clear()
    window._set_recent([*paths, gone])
    # Nada se comprueba hasta que el menú se abre (un disco de red ausente no frena al abrir un PDF).
    assert window.m_recent.actions() == []
    window.m_recent.aboutToShow.emit()
    texts = [a.text() for a in window.m_recent.actions() if not a.isSeparator()]
    assert texts[0].startswith("&1 notes.pdf [") and texts[0] != texts[1] and texts[2] == "&3 other.pdf"
    missing = [a for a in window.m_recent.actions() if a.text().endswith("gone.pdf")]
    assert missing and not missing[0].isEnabled()
    window.settings.setValue("pinned_recent", json.dumps([str(paths[2])]))
    window._fill_recent_menu()
    assert window.m_recent.actions()[0].text() == "&1 📌 other.pdf"
    remove = next(a for a in window.m_recent.actions() if a.text() == "Remove the missing ones")
    assert remove.isEnabled()
    remove.trigger()
    assert gone not in window.recent_files() and len(window.recent_files()) == 3
