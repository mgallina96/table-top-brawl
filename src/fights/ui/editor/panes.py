"""The editor's middle column (editor.py): the form and JSON tabs and the help line under them.

The Form tab switches between the record forms (editor/records.py), the object form (editor/objects.py), the map
form (editor/maps.py), the tileset form (editor/tiles.py) and the scenario form (editor/scenarios.py) as the app
selects a record; the JSON tab shows the open record's JSON (the app's json_view()) and applies an edited one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.containers import Horizontal, Vertical
from textual.widgets import Button, ContentSwitcher, Input, Select, Static, TabbedContent, TabPane, TextArea

from fights.ui.editor.maps import MapForm
from fights.ui.editor.objects import ObjectForm
from fights.ui.editor.records import RecordForm
from fights.ui.editor.scenarios import ScenarioForm
from fights.ui.editor.tiles import TilesetForm
from fights.ui.editor.campaigns import CampaignForm
from fights.ui.editor.worlds import WorldForm
from fights.ui.editor.tournaments import TournamentForm
from fights.ui.panels import Panel, focus_panel, shown, title_with_key

if TYPE_CHECKING:
    from textual.app import ComposeResult
    from textual.widget import Widget

    from fights.editor import EditorApp

# The editor's panel keys (ui/panels.py). Plain letters, active whenever no text field has the focus; `F` and `n`
# open their tab first, `M` serves the painter, the scenario placer or the world placer (only one is ever shown).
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
    Panel("painter|placer|wd-placer", "Map", "M"),
    Panel("palette", "Glyphs", "g"),
    Panel("entries", "Entries", "e"),
    Panel("entry-fields", "Entry", "d"),
    Panel("scn-briefing", "Briefing", "b"),
    Panel("tn-people", "People", "p"),
    Panel("ts-tiles", "Tiles", "T"),
    Panel("ts-right", "Rules", "R"),
)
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
    return len(app.screen_stack) == 1 and (isinstance(f, (Input, TextArea)) or closed_choice)


def leave_field(app: EditorApp) -> None:
    """Esc in a text field: the focus goes to the panel that holds it, else to the tree. Nothing is edited."""
    ids = {one for p in EDITOR_PANELS for one in p.id.split("|")}
    holder: Widget | None = next(
        (a for a in (app.focused.ancestors if app.focused else ()) if getattr(a, "can_focus", False) and a.id in ids),
        None,
    )
    (holder or app.main.query_one("#tree")).focus()


class CenterPane(Vertical):
    """The middle column: the Form and JSON tabs, and the help line of the focused field."""

    @property
    def editor(self) -> EditorApp:
        """The editor app: Apply JSON goes to its apply_json()."""
        return self.app

    def compose(self) -> ComposeResult:
        """The tabs (every form in the Form tab's switcher, the JSON and its Apply), then the help line."""
        with TabbedContent(id="tabs"):
            with TabPane(title_with_key(FORM), id="formtab"), ContentSwitcher(initial="form", id="forms"):
                yield RecordForm("action", id="form")
                yield RecordForm("sheet", id="form-sheet")
                yield RecordForm("creature", id="form-creature")
                yield ObjectForm(id="form-object")
                yield MapForm(id="form-map")
                yield TilesetForm(id="form-tileset")
                yield ScenarioForm(id="form-scenario")
                yield TournamentForm(id="form-tournament")
                yield CampaignForm(id="form-campaign")
                yield WorldForm(id="form-world")
            with TabPane(title_with_key(JSON), id="jsontab"):
                yield TextArea(id="json", tab_behavior="indent")
                with Horizontal(id="jsonbar"):
                    yield Button("Apply JSON", id="apply", compact=True, variant="primary")
        yield Static("Hover or focus a field to see what it does.", id="help")

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """Apply JSON: the JSON tab to the open record."""
        if ev.button.id == "apply":
            ev.stop()
            self.editor.apply_json()
