"""The editor's middle column (editor.py): the form and JSON tabs and the help line under them.

The Form tab switches between the record forms (editor/records.py), the object form (editor/objects.py), the map
form (editor/maps.py), the tileset form (editor/tiles.py) and the scenario form (editor/scenarios.py) as the app
selects a record; the JSON tab shows the open record's JSON (the app's json_view()) and applies an edited one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.containers import Horizontal, Vertical
from textual.widgets import Button, ContentSwitcher, Static, TabbedContent, TabPane, TextArea

from fights.ui.editor.maps import MapForm
from fights.ui.editor.objects import ObjectForm
from fights.ui.editor.records import RecordForm
from fights.ui.editor.scenarios import ScenarioForm
from fights.ui.editor.tiles import TilesetForm
from fights.ui.editor.tournaments import TournamentForm

if TYPE_CHECKING:
    from textual.app import ComposeResult

    from fights.editor import EditorApp


class CenterPane(Vertical):
    """The middle column: the Form and JSON tabs, and the help line of the focused field."""

    @property
    def editor(self) -> EditorApp:
        """The editor app: Apply JSON goes to its apply_json()."""
        return self.app

    def compose(self) -> ComposeResult:
        """The tabs (every form in the Form tab's switcher, the JSON and its Apply), then the help line."""
        with TabbedContent(id="tabs"):
            with TabPane("Form", id="formtab"), ContentSwitcher(initial="form", id="forms"):
                yield RecordForm("action", id="form")
                yield RecordForm("sheet", id="form-sheet")
                yield RecordForm("creature", id="form-creature")
                yield ObjectForm(id="form-object")
                yield MapForm(id="form-map")
                yield TilesetForm(id="form-tileset")
                yield ScenarioForm(id="form-scenario")
                yield TournamentForm(id="form-tournament")
            with TabPane("JSON", id="jsontab"):
                yield TextArea(id="json", tab_behavior="indent")
                with Horizontal(id="jsonbar"):
                    yield Button("Apply JSON", id="apply", compact=True, variant="primary")
        yield Static("Hover or focus a field to see what it does.", id="help")

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """Apply JSON: the JSON tab to the open record."""
        if ev.button.id == "apply":
            ev.stop()
            self.editor.apply_json()
