"""The menus File, Edit and View, in groups: each is built where its actions are (window.py and the mixins),
and then put in order here, with submenus, so that no menu is a long list. An action keeps its shortcut
wherever it goes. (The menus of the modes are short, and stay as they are.)"""

from __future__ import annotations

from PySide6.QtWidgets import QMenu

from ..core.interface import tr

SEP = "-"


def _all(menu: QMenu) -> set[int]:
    """The ids of the actions of MENU and of its submenus (a submenu counts by its menu action; separators
    don't count)."""
    found = set()
    for act in menu.actions():
        if act.isSeparator():
            continue
        found.add(id(act))
        if act.menu() is not None:
            found |= _all(act.menu())
    return found


def _fill(window, menu: QMenu, layout: list, skip: frozenset = frozenset()):
    """MENU emptied (its actions are not deleted: they belong to the window) and filled with LAYOUT: names
    of actions (a_...) or of menus (m_...) of WINDOW, SEP, and (title, layout) for a submenu. SKIP: the ids of
    actions placed in another menu, which are not kept here."""
    before = [a for a in menu.actions() if not a.isSeparator()]
    for act in list(menu.actions()):
        menu.removeAction(act)
    for item in layout:
        if item == SEP:
            menu.addSeparator()
        elif isinstance(item, tuple):
            title, inner = item
            sub = QMenu(title, window)
            sub.setToolTipsVisible(True)
            _fill(window, sub, inner)
            menu.addMenu(sub)
        else:
            thing = getattr(window, item, None)
            if thing is None:
                continue
            if isinstance(thing, QMenu):
                menu.addMenu(thing)
            else:
                menu.addAction(thing)
    # Lo que el arreglo no nombra no se pierde: va al final (una acción nueva que aún no tiene su lugar).
    placed = _all(menu)
    # (un submenú cuyas acciones están todas en otro lugar ya está puesto)
    rest = [a for a in before if id(a) not in placed and id(a) not in skip
            and not (a.menu() is not None and _all(a.menu()) <= placed)]
    if rest:
        menu.addSeparator()
        for act in rest:
            menu.addAction(act)


def regroup(window):
    """File, Edit and View in groups (see the module's text)."""
    window.m_export_annots.setTitle(tr("Annotations"))
    window.m_import_annots.setTitle(tr("Annotations"))
    window.m_export = QMenu(tr("Export"), window)
    window.m_export.setToolTipsVisible(True)
    _fill(window, window.m_export, ["a_export_pages", "a_export_images", "a_export_text", "a_export_text_txt",
                                    "a_export_document", "a_export_tables", SEP,
                                    "m_export_annots"])
    window.m_import = QMenu(tr("Import"), window)
    window.m_import.setToolTipsVisible(True)
    _fill(window, window.m_import, ["m_import_annots"])
    # Find and Tools first: what they take leaves File, Edit, View and the menu Annotate (each in one menu)
    _fill(window, window.m_find, [
        "a_find_bar", "a_find_next", "a_find_previous", SEP, "a_find", SEP, "a_find_all"])
    found = _all(window.m_find)
    # (las búsquedas se hacían en el menú Anotar, que solo se ve en su modo: de ahí salen)
    for act in list(window.m_tools.actions()):
        if id(act) in found:
            window.m_tools.removeAction(act)
    _fill(window, window.m_utils, [
        "a_sorter", "a_word_index", "a_word_count", "a_looked_up", "a_steps", "a_check_file", "a_inspect", "a_image_res", "a_accessibility", SEP,
        (tr("Compare"), ["a_compare", "a_visual_compare"])])
    moved = frozenset(_all(window.m_utils) | found)
    _fill(window, window.m_file, [
        "a_open", "a_open_url", (tr("Tabs"), ["a_open_tab", "a_reopen_tab", SEP, "a_next_tab", "a_prev_tab", SEP, "a_close_other_tabs", "a_tab_other_side", "a_second_view", "a_scroll_together"]), "m_recent", (tr("New"), ["a_images", "a_from_document", "a_combine", "a_split_doc"]), SEP,
        "a_save", "a_save_as", "m_save_copy", "m_export", "m_import", SEP,
        (tr("Security"), ["a_protect", SEP, "a_sign", "a_check_signatures", "a_make_id"]),
        "a_doc_props", (tr("This file"), ["a_apart", SEP, "a_reveal", SEP, "a_next_file", "a_prev_file", SEP, "a_rename_file",
                                          "a_trash_file", SEP, "a_revert"]), "a_print", SEP, "a_close", "a_quit"],
          skip=moved)
    _fill(window, window.m_edit, [
        "a_undo", "a_redo", SEP, "a_copy", "a_copy_unwrapped", "a_paste", "a_duplicate", SEP,
        "a_props", "a_comment", "a_delete", SEP,
        (tr("Select"), ["a_select_all", "a_select_kind", "a_select_none"]),
        (tr("Arrange"), ["a_group", "a_ungroup", "a_lock", SEP, "m_align", SEP, "a_snap"]),
        (tr("Remove annotations"), ["a_clear_page", "a_clear_all"]), SEP, "m_page_ops", "m_links"], skip=moved)
    _fill(window, window.m_view, [
        (tr("Panels"), ["a_thumbs", "a_panel", "a_outline", "a_form", "a_results", "a_attachments",
                         "a_layers", "a_history", SEP, "a_next_panel", "a_prev_panel"]),
        (tr("Annotations"), ["a_show", "a_only_listed", SEP, "a_next_annot", "a_prev_annot"]),
        (tr("Go to"), ["a_goto_page", SEP, "a_prev", "a_next", "a_screen_down", "a_screen_up", "a_first", "a_last", SEP, "a_back", "a_forward", "a_halfway_on", "a_halfway_back", SEP,
                       "a_mark_place", "a_go_mark", "a_link_hints", "a_caret", SEP,
                       "a_add_bookmark", "a_next_bookmark", "a_prev_bookmark"]),
        (tr("Zoom"), ["a_fit", "a_fit_width", "a_fit_height", "a_fit_visible", "a_actual", SEP, "a_read_columns", SEP,
                      "a_zoom_in", "a_zoom_out"]),
        (tr("Page layout"), ["a_continuous", "a_page_by_page", SEP, "a_single", "a_spread", "a_spread3", "a_spread4", "a_spread6", SEP, "a_cover", "a_rtl", "a_one_width", "a_no_pictures", "a_gaps", "a_trim", SEP, "a_turn_right",
                             "a_turn_left", SEP, "a_upright", "a_turned_right", "a_upside_down", "a_turned_left", SEP,
                             "a_usual_layout", "a_layout_default", SEP, "a_box_links", "a_box_images", "a_box_fields", "a_box_pages", SEP,
                             "m_engine"]),
        "m_reading", (tr("Reading bar"), ["a_reading_bar", "a_bar_dim"]), "m_theme", "m_icons", SEP,
        "a_split", "a_detach", "a_reading_full", "a_present", "a_present_start"], skip=moved)
