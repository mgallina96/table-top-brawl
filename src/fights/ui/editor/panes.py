"""The editor's panel keys in Textual (editor.py): the panels' table, their titles, Esc out of a native form's field.

The columns themselves (the tree, the Form and JSON tabs, the help line, the right column) and the map and tileset
forms are the editor presenter's, drawn by the adapter, their panels the presenter's `EDITOR_PANELS` (the app binds
that table); the native forms (scenarios, tournaments, campaigns, worlds) sit in its Form tab's switcher, and the
rows here are the panels they hold (with the record half's four, whose titles and Esc the native forms share).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.widgets import ContentSwitcher, Input, Select, TabbedContent, TextArea

from fights.ui.panels import Panel, focus_panel, shown, title_with_key

if TYPE_CHECKING:
    from textual.widget import Widget

    from fights.editor import EditorApp

# The native forms' panel keys (ui/panels.py). Plain letters, active whenever no text field has the focus; `F` and
# `n` open their tab first, `M` serves the scenario placer or the world placer here (the painter: the presenter's).
# The key is on the border, or on the tab's label for the form and the JSON. The letters avoid the tree's `m`, the
# painter's `r o e -`, the scenario placer's `f s o w z c v x` and the map's `h j k l H J K L c z`; the world
# placer's `p` and `g` are the People and Glyphs keys, panels never shown with it.
TREE = Panel("tree", "Records", "t")
FORM = Panel(
    "form|form-sheet|form-creature|form-object|form-tournament|form-campaign|form-world", "Form", "F"
)  # the open one
JSON = Panel("json", "JSON", "n")
EDITOR_PANELS = (
    TREE,
    FORM,
    JSON,
    Panel("right", "Figures", "i"),
    Panel("placer|wd-placer", "Map", "M"),
    Panel("entries", "Entries", "e"),
    Panel("entry-fields", "Entry", "d"),
    Panel("scn-briefing", "Briefing", "b"),
    Panel("tn-people", "People", "p"),
)  # the presenter's EDITOR_PANELS has these and the map and tileset forms' (`painter`, `palette`, `ts-tiles`, ...)
TABBED = (FORM, JSON)  # the panels whose key is on a tab's label
NO_PANEL = "No {} for this record"  # what a key says when its panel isn't there


def title_panels(app: EditorApp) -> None:
    """Write each panel's title and key on its border (the tabs' labels are made by CenterPane)."""
    for panel in EDITOR_PANELS:
        if panel not in TABBED:
            for one in panel.id.split("|"):
                for w in app.main.query(f"#{one}"):
                    w.border_title = title_with_key(panel)


def focus_editor_panel(app: EditorApp, pid: str) -> None:
    """Focus the panel `pid` (the Form and JSON tabs open first); one that isn't shown says so."""
    if pid == FORM.id:
        app.main.query_one("#tabs", TabbedContent).active = "formtab"
        ok = focus_form(app)
    elif pid == JSON.id:
        app.main.query_one("#tabs", TabbedContent).active = "jsontab"
        ok = focus_panel(app, JSON.id)
    else:
        ok = focus_panel(app, pid)
    if not ok:
        title = next(p.title for p in EDITOR_PANELS if p.id == pid)
        app.notify(NO_PANEL.format(title.lower()), severity="warning")


def focus_form(app: EditorApp) -> bool:
    """Focus the open record's form: itself when it takes the focus, else its first field (a map, a scenario...)."""
    form = app.main.query_one("#forms", ContentSwitcher).visible_content
    if form is None:
        return False
    if form.can_focus:
        form.focus()
        return True
    for w in form.query(Input):
        if shown(w):
            w.focus()
            return True
    return False


def in_text_field(app: EditorApp) -> bool:
    """The focus is in an input, a closed choice or a text area of the main screen (what Esc leaves)."""
    f = app.focused
    closed_choice = isinstance(f, Select) or type(f).__name__ == "SelectCurrent"  # an open list has the overlay focused
    return app.screen is app.main and (isinstance(f, (Input, TextArea)) or closed_choice)


def leave_field(app: EditorApp) -> None:
    """Esc in a text field: the focus goes to the panel that holds it, else to the tree. Nothing is edited."""
    ids = {one for p in EDITOR_PANELS for one in p.id.split("|")}
    holder: Widget | None = next(
        (a for a in (app.focused.ancestors if app.focused else ()) if getattr(a, "can_focus", False) and a.id in ids),
        None,
    )
    (holder or app.main.query_one("#tree")).focus()
