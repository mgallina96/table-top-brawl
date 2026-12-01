"""The editor's files and documents (editor.py): what it loads, edits in memory and writes on ctrl+s.

A Source is one JSON file read raw (its indent, newline style and layout kept); an Owner is whoever an action list
belongs to (a common file, a creature template, a fighter sheet); ObjectDoc, MapDoc, ScenarioDoc and TilesetDoc are
the records the forms edit, with their undo history. The compact writers give maps, scenarios and tilesets the
shipped files' layout. The forms (editor/maps.py, editor/scenarios.py, ...) and the app share them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Static

if TYPE_CHECKING:
    from textual.app import ComposeResult

from fights.present.editor.docs import (
    COMPACT_LISTS,
    CampaignDoc,
    LEVELED_ZONE,
    MapDoc,
    ObjectDoc,
    Owner,
    PRUNE,
    SCENARIO_COMPACT,
    SCENARIO_LISTS,
    ScenarioDoc,
    Source,
    TILESET_COMPACT,
    TilesetDoc,
    TournamentDoc,
    UNDO_KEYS,
    UNDO_MAX,
    WorldDoc,
    XY,
    XYZ,
    ZONE,
    _SourceDoc,
    _WholeDocUndo,
    _ints,
    _load_docs,
    _new_file_problem,
    ancestors_view,
    cell_of,
    entry_in,
    entry_list_in,
    get_path,
    layer_files,
    load_campaigns,
    load_maps,
    load_objects,
    load_owners,
    load_scenarios,
    load_tilesets,
    load_tournaments,
    load_worlds,
    scenario_order,
    map_json_compact,
    mark_file,
    mark_pool,
    migrate_owner,
    numbered,
    paint_rows,
    present,
    problems_text,
    scenario_json_compact,
    set_path,
    slug,
    sorted_actions,
    tileset_json_compact,
    whole_file,
    write_atomic,
    zone_of,
)


class ConfirmScreen(ModalScreen[bool]):
    """A yes / cancel question: dismissed with True for yes."""

    CSS = """
    ConfirmScreen { align: center middle; }
    #box { width: 64; height: auto; border: thick $warning; background: $surface; padding: 1 2; }
    #box Horizontal { height: 3; margin-top: 1; }
    #box Button { margin-right: 2; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "no", "Cancel")]

    def __init__(self, question: str, yes: str = "Yes") -> None:
        """Set up the dialog: the `question` and the label of its yes button."""
        super().__init__()
        self.question, self.yes = question, yes

    def compose(self) -> ComposeResult:
        """The question and its two buttons."""
        with Vertical(id="box"):
            yield Static(self.question)
            with Horizontal():
                yield Button(self.yes, id="yes", variant="error")
                yield Button("Cancel", id="no")

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """A button: True for yes, False for cancel."""
        self.dismiss(ev.button.id == "yes")

    def action_no(self) -> None:
        """Esc: cancel (False)."""
        self.dismiss(result=False)


def _put_problems(box: Static, errors: list, warnings: list) -> None:
    """The lint into #problems (problems_text()): the map's, the scenario's, the tileset's."""
    box.update(problems_text(errors, warnings))
