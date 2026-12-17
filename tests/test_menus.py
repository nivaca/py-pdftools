"""The menus in groups (gui/menus.py): File, Edit and View have submenus, no action of them is lost, and the
shortcuts of the actions in submenus still work."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.gui.window import MainWindow


@pytest.fixture
def window(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.show()
    yield w
    w.close()


def reachable(menu) -> set[int]:
    found = set()
    for act in menu.actions():
        found.add(id(act))
        if act.menu() is not None:
            found |= reachable(act.menu())
    return found


def test_grouped_and_nothing_lost(window):
    for menu, most in ((window.m_file, 16), (window.m_edit, 16), (window.m_view, 14)):  # (View: 14)
        assert len([a for a in menu.actions() if not a.isSeparator()]) <= most
    inside = set()
    for menu in (window.m_file, window.m_edit, window.m_view):
        inside |= reachable(menu)
    for name in ("a_open", "a_images", "a_combine", "a_flat", "a_export_md", "a_import_json", "a_protect",
                 "a_sign", "a_make_id", "a_close", "a_quit", "a_group", "a_select_none", "a_clear_all",
                 "a_links_from_text", "a_thumbs", "a_form", "a_last", "a_fit_visible", "a_gaps", "a_present"):
        assert id(getattr(window, name)) in inside, name
    titles = [a.text() for a in window.m_view.actions() if a.menu() is not None]
    assert titles[:5] == ["Panels", "Annotations", "Go to", "Zoom", "Page layout"]


def test_the_menu_tools(window):
    """Tools, in every mode, between View and Settings: what works on the document as a whole or on several,
    each action in one menu only; the mode Annotate's own menu is called Annotate."""
    bar = [a.text().replace("&", "") for a in window.menuBar().actions()]
    assert "Annotate" in bar and bar.index("Tools") == bar.index("View") + 1 == bar.index("Settings") - 1
    tools = reachable(window.m_utils)
    for name in ("a_sorter", "a_word_index", "a_steps", "a_compare", "a_visual_compare"):
        assert id(getattr(window, name)) in tools, name
    elsewhere = set()
    for menu in (window.m_file, window.m_edit, window.m_view, window.m_find):
        elsewhere |= reachable(menu)
    assert not (tools & elsewhere)
    for mode in window.modes:
        window.set_mode(mode)
        assert window.m_utils.menuAction().isVisible(), mode


def test_the_menu_find(window):
    """Find, in every mode, right after Edit: every search, each in that menu only (they were in the menu of
    the mode Annotate, which the other modes don't show, in Tools and in Edit)."""
    bar = [a.text().replace("&", "") for a in window.menuBar().actions()]
    assert bar.index("Find") == bar.index("Edit") + 1
    found = reachable(window.m_find)
    names = ("a_find", "a_find_next", "a_find_previous", "a_find_bar", "a_find_all")
    for name in names:
        assert id(getattr(window, name)) in found, name
    for menu in (window.m_file, window.m_edit, window.m_view, window.m_utils, window.m_tools):
        assert not (reachable(menu) & found), menu.title()
    for mode in window.modes:
        window.set_mode(mode)
        assert window.m_find.menuAction().isVisible(), mode
    assert window.a_find.shortcut().toString() == "Ctrl+Shift+F" and window.a_find_bar.shortcut().toString() == "Ctrl+F"


def test_shortcuts_kept(window):
    """Every action with a shortcut that was in File, Edit or View is still in a menu of the bar (where Qt
    finds its shortcut), with its keys."""
    inside = set()
    for menu in (window.m_file, window.m_edit, window.m_view):
        inside |= reachable(menu)
    assert window.a_thumbs.shortcut().toString() == "F7" and id(window.a_thumbs) in inside
    for name in ("a_open", "a_save", "a_print", "a_undo", "a_props", "a_select_none", "a_fit", "a_first",
                 "a_spread", "a_present", "a_turn_left"):
        act = getattr(window, name)
        assert id(act) in inside and not act.shortcut().isEmpty(), name


def test_the_command_palette(window, monkeypatch):
    """Ayuda > Buscar una orden (Ctrl+Shift+P, o Ctrl+Alt+I): las acciones de los menús por cualquier palabra de
    su camino, sin acentos ni mayúsculas; la elegida se ejecuta, después de cerrarse la paleta."""
    from py_pdftools.gui import palette

    assert [k.toString() for k in window.a_palette.shortcuts()] == ["Ctrl+Shift+P", "Ctrl+Alt+I"]
    found = palette.commands(window)
    paths = [p for p, _ in found]
    assert "View › Panels › Page thumbnails" in paths
    assert not any(p.endswith("Fit width") for p in paths)  # (no document: it can't be used, so it isn't there)
    assert all(a.isEnabled() for _, a in found) and len({id(a) for _, a in found}) == len(found)
    hits = palette.matching(found, "THUMBNAILS page")
    assert hits and hits[0][1] is window.a_thumbs
    assert palette.matching(found, "zzzz qqq") == []
    assert palette._plain("&Vista Rápida") == "vista rapida"
    before = window.a_thumbs.isChecked()

    def choose(self):
        self.box.setText("page thumb")
        assert "☑" in self.list.currentItem().text() or "☐" in self.list.currentItem().text()
        self.run(self.list.currentItem())
        return 1

    monkeypatch.setattr(palette.Palette, "exec", choose)
    assert window.command_palette() is window.a_thumbs and window.a_thumbs.isChecked() != before


def test_the_menu_annotate_in_submenus(window):
    w = window
    titles = [a.text() for a in w.m_tools.actions() if a.menu() is not None]
    assert titles == ["Selection", "Text markup", "Notes and text", "Shapes", "Drawing"]
    notes = w.m_tool_groups["notes"]
    assert w.tool_actions["stamp"] in notes.actions()
    # El Enlace, solo en Editar > Enlaces (no repetido en el menú Anotar); Con texto buscable, solo en OCR
    assert w.tool_actions["link"] not in notes.actions() and w.tool_actions["link"] in w.m_links.actions()
    assert w.a_ocr not in w.m_save_copy.actions()
    assert w.tool_actions["rect"] in w.m_tool_groups["shapes"].actions()
    # Every tool of the mode Annotate in one submenu (Mark for redaction is the mode Redact's), its key as before
    from py_pdftools.gui.window import TOOLS

    placed = [a for sub in w.m_tool_groups.values() for a in sub.actions()]
    annotate = [w.tool_actions[t] for group in TOOLS for t, _, _ in group]
    assert set(annotate) == set(placed) and len(placed) == len(set(placed))
    assert w.tool_actions["rect"].shortcut().toString() == "R" and w.tool_actions["highlight"].shortcut().toString() == "H"


def test_the_pages_in_the_edit_menu(window, tmp_path):
    """Edit > Pages, in any mode: what the thumbnails' menu does (rotate, duplicate, delete, move, insert, split
    before them...), for the pages chosen or the page shown; without Ctrl+A, which is Edit > Select all."""
    import pymupdf

    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page()
    doc.save(tmp_path / "d.pdf")
    assert window.open_path(tmp_path / "d.pdf")
    menu = window.m_page_ops
    assert menu.menuAction() in window.menuBar().actions()[1].menu().actions()  # (in Edit)
    window.show_page(1)
    menu.aboutToShow.emit()
    texts = [a.text().replace("&", "") for a in menu.actions() if not a.isSeparator()]
    for wanted in ("Rotate", "Duplicate", "Delete", "Move", "Insert", "Copy the page", "Choose the pages",
                   "Split the document before this page…"):
        assert any(t.startswith(wanted) for t in texts), wanted
    every = next(a for a in menu.actions() if a.text() == "Select all the pages")
    assert every.shortcut().isEmpty()
    rotate = next(a for a in menu.actions() if a.text().replace("&", "") == "Rotate").menu()
    next(a for a in rotate.actions() if a.text().startswith("90° clockwise")).trigger()
    assert window.doc[1].rotation == 90 and window.doc[0].rotation == 0
    window.maybe_discard = lambda *a, **k: True  # (closing: no question about the change)


def test_the_edit_menu_greys_only_while_open(window, tmp_path):
    """Edit greys Select all, Group... as things are when it opens, and enables them again when it closes: they
    stayed grey before, and their keys (Ctrl+A, Ctrl+G) did nothing until the menu was opened again."""
    import pymupdf

    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Some text to select")
    doc.save(tmp_path / "e.pdf")
    assert window.open_path(tmp_path / "e.pdf")
    edit = window.menuBar().actions()[1].menu()
    acts = (window.a_select_all, window.a_select_kind, window.a_clear_page, window.a_group, window.a_ungroup)
    window.set_tool("select")  # (the default tool may be Select text, where Select all takes the text)
    edit.aboutToShow.emit()
    # (no annotations on the page, nothing selected: grey while the menu is open)
    assert not any(a.isEnabled() for a in acts)
    edit.aboutToHide.emit()
    assert all(a.isEnabled() for a in acts) and window.m_align.isEnabled()
    # With Select text, Select all takes the text of the page, annotations or not
    window.set_tool("selecttext")
    edit.aboutToShow.emit()
    assert window.a_select_all.isEnabled()
    edit.aboutToHide.emit()
    # The right-click menu shares Group: enabled again after it closes as well
    window.set_tool("select")
    window.show_menu = lambda menu, where: None
    window.annotation_menu(-1, None, 0, None)
    assert all(a.isEnabled() for a in acts)


def test_commands_that_need_a_document_are_greyed_without_one(window, tmp_path):
    """Without a document, the commands that act on one are greyed (they did nothing, or said something
    untrue); the settings of the view are not. A document opened enables them, and a change of mode doesn't
    enable them without one."""
    import pymupdf

    from py_pdftools.gui.window import NEEDS_DOCUMENT

    assert window.doc is None
    for name in ("a_fit_height", "a_actual", "a_turn_right", "a_export_pages", "a_protect", "a_goto_page"):
        assert not getattr(window, name).isEnabled(), name
    assert window.a_spread.isEnabled() and window.a_open.isEnabled() and window.a_settings.isEnabled()
    window.set_mode("redact")
    assert not window.a_redact_find.isEnabled()
    window.set_mode("annotate")
    doc = pymupdf.open()
    doc.new_page()
    doc.save(tmp_path / "n.pdf")
    assert window.open_path(tmp_path / "n.pdf")
    for name in ("a_fit_height", "a_actual", "a_turn_right", "a_export_pages", "a_protect", "a_goto_page"):
        assert getattr(window, name).isEnabled(), name
    assert all(hasattr(window, n) for n in NEEDS_DOCUMENT)


def test_select_all_says_what_it_selects(window):
    """Edit > Select all on this page names, while the menu is open, what it will take: the text with Select
    text, the annotations otherwise; closed, the general name again."""
    window.set_tool("selecttext")
    window._edit_menu()
    assert window.a_select_all.text() == "Select all the text of this page"
    window.set_tool("select")
    window._edit_menu()
    assert window.a_select_all.text() == "Select all the annotations of this page"
    window._edit_menu_closed()
    assert window.a_select_all.text() == "Select all on this page"


def test_keys_for_the_members_of_families(window, tmp_path):
    """Layers has Shift+F12 (beside the Bookmarks' F12), the bookmarks Alt+Shift+Down and Alt+Shift+Up (as
    the annotations Alt+Down and Alt+Up), Rename F2; in the bookmarks' tree, F2 still renames the bookmark."""
    from PySide6.QtTest import QTest
    from PySide6.QtCore import Qt

    keys = {a: a.shortcut().toString() for a in (window.a_layers, window.a_next_bookmark, window.a_prev_bookmark,
                                                window.a_rename_file)}
    assert list(keys.values()) == ["Shift+F12", "Alt+Shift+Down", "Alt+Shift+Up", "F2"]
    # No key used twice in the window
    from PySide6.QtGui import QAction

    used = {}
    for act in window.findChildren(QAction):
        for k in act.shortcuts():
            if k.toString() in ("Shift+F12", "Alt+Shift+Down", "Alt+Shift+Up", "F2"):
                used.setdefault(k.toString(), set()).add(act)
    assert all(len(acts) == 1 for acts in used.values()), used
    # (F2 in the tree of the bookmarks: its own Rename, not the file's)
    import pymupdf

    doc = pymupdf.open()
    doc.new_page()
    doc.set_toc([[1, "Chapter", 1]])
    doc.save(tmp_path / "b.pdf")
    assert window.open_path(tmp_path / "b.pdf")
    files = []
    window.rename_file = lambda: files.append(1)
    window.a_outline.setChecked(True)
    tree = window.outline_tree
    tree.setCurrentItem(tree.topLevelItem(0))
    tree.setFocus()
    QTest.qWaitForWindowExposed(window)
    window.activateWindow()  # (active, as in CI: then the window's F2 competes)
    QTest.qWaitForWindowActive(window)
    QTest.keyClick(tree, Qt.Key.Key_F2)
    assert tree.state() == tree.State.EditingState and files == []
    window.drop_work()


def test_toolbars_and_the_panels_of_the_mode_in_the_menus(window):
    """Settings > Toolbars lists the toolbars of the mode (ticked: shown); View > Panels ends with the panels
    of the mode on, under its name: a closed panel comes back without a right click on a toolbar."""
    from PySide6.QtWidgets import QMenu

    window.set_mode("pages")
    window._toolbars_menu()
    listed = {a for a in window.m_toolbars.actions()}
    assert all(bar.toggleViewAction() in listed for bar in window._bars_of_mode())
    assert window._bars_of_mode() and all(bar.toggleViewAction() in listed for bar in window.modes["pages"].bars)
    panels = next(o for o in window.a_thumbs.associatedObjects() if isinstance(o, QMenu) and o is not window.m_view)
    window._panels_menu(panels)
    docks = window.modes["pages"].docks
    assert docks and all(d.toggleViewAction() in panels.actions() for d in docks)
    assert "Foliate" in [a.text() for a in panels.actions()]
    # Another mode: its panels instead, not added to the others
    window.set_mode("read")
    window._panels_menu(panels)
    assert not any(d.toggleViewAction() in panels.actions() for d in docks)
