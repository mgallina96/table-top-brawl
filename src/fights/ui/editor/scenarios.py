"""The editor's scenario form, as the tests and the recipes read it: views over the presenter's scenario area.

The form itself is the editor presenter's (`fights.present.editor.scnform.ScenarioArea`, drawn by the adapter in
Textual and by the web host in a browser); its model is `fights.present.editor.scenarios` (re-exported here). What
is left are the old calls (`app.scenario_form`: `ScenarioFormView`, its `placer()` and `rating`), the pickers' and
New scenario's names (the presenters, so `isinstance(app.screen, PresetPickScreen)` holds), and Textual's own
`PickScreen` (Move's folder picker is one: fights.ui.editor.dialogs).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from rich.text import Text

from fights.present import kit as K
from fights.present.editor import maps as MP
from fights.present.editor import scenarios as SC
from fights.present.editor import scnform as SF
from fights.present.editor.model import _at, _resolve_in  # re-exported
from fights.present.editor.scenarios import (  # re-exported: the scenario form's model (fights.present.editor)
    DELAY,
    ENTRIES_W,
    KIND_WORD,
    LISTS,
    NO_ENTRY,
    NO_OBJECTIVES,
    OBJECTIVE_HELP,
    PLACER_KEYS,
    SCENARIO_HELP,
    SCENARIO_LISTS,
    SELECT_BG,
    SHOWN_FIGHTERS,
    STACK_ENTRIES,
    WAVE_BG,
    WHEN_KINDS,
    ZONE_HINT,
    Layers,
    answers_text,
    cell_problem,
    check_new,
    creature_templates,
    entry_cell,
    entry_field,
    entry_foot,
    entry_label,
    entry_lines,
    entry_names,
    entry_sels,
    entry_zone,
    lint_label,
    loaded,
    map_options,
    name_taken,
    new_data,
    objective_lines,
    objective_words,
    parse_answers,
    party,
    people_label,
    placer_layers,
    placer_text,
    rate,
    rating_text,
    render_difficulty,
    scenario_problems,
    scenario_sides,
    sel_id,
    sel_of,
    selected_wave,
    stacked,
    status_text,
    summary_text,
    summary_who,
    summary_zones,
    trashed_paths,
    wave_lines,
    wave_trigger,
    where_text,
    written,
    written_zone,
    zone_line,
)
from fights.ui.editor.dialogs import PickScreen  # re-exported: Textual's (FolderPickScreen is one)
from fights.ui.editor.views import AreaView

if TYPE_CHECKING:
    from pathlib import Path

    from fights.present import map as PM
    from fights.present.editor.docs import MapDoc, Owner, ScenarioDoc

__all__ = [
    "DELAY", "ENTRIES_W", "KIND_WORD", "LISTS", "NO_ENTRY", "NO_OBJECTIVES", "OBJECTIVE_HELP", "PLACER_KEYS",
    "SCENARIO_HELP", "SCENARIO_LISTS", "SELECT_BG", "SHOWN_FIGHTERS", "STACK_ENTRIES", "WAVE_BG", "WHEN_KINDS",
    "ZONE_HINT", "Layers", "NewScenarioScreen", "ObjectPickScreen", "PickScreen", "PlacerView", "PresetPickScreen",
    "RatingView", "ScenarioFormView", "_at", "_resolve_in", "answers_text", "cell_problem", "check_new",
    "creature_templates", "entry_cell", "entry_field", "entry_foot", "entry_label", "entry_lines", "entry_names",
    "entry_sels", "entry_zone", "lint_label", "loaded", "map_options", "name_taken", "new_data", "objective_lines",
    "objective_words", "parse_answers", "party", "people_label", "placer_layers", "placer_text", "rate",
    "rating_text", "render_difficulty", "scenario_problems", "scenario_sides", "sel_id", "sel_of", "selected_wave",
    "stacked", "status_text", "summary_text", "summary_who", "summary_zones", "trashed_paths", "wave_lines",
    "wave_trigger", "where_text", "written", "written_zone", "zone_line",
]  # fmt: skip

PresetPickScreen = SF.PresetPickPresenter  # f on the placer: the presenter (what app.screen is)
ObjectPickScreen = SF.ObjectPickPresenter  # o on the placer
NewScenarioScreen = SF.NewScenarioPresenter  # New scenario


class PlacerView:
    """The placer (`app.scenario_form.placer()`) as the old ScenarioPlacer was read: the map's state and the form's.

    Its layers (`stubs`, `objects`, `zones`, `selected`, `waves`) are the scenario's on its map as the view draws
    them; `zoning` is the form's; the rest (cursor, anchor, grid, window, level, ...) the placer's MapState.
    """

    LAYERS: ClassVar[tuple[str, ...]] = ("stubs", "objects", "zones", "selected", "waves")

    def __init__(self, app: object) -> None:
        """The placer of `app`'s scenario form."""
        object.__setattr__(self, "app", app)

    @property
    def area(self) -> SF.ScenarioArea:
        """The scenario form."""
        return self.app.ed.scenario_area  # type: ignore[attr-defined]

    @property
    def state(self) -> PM.MapState:
        """The placer's MapState."""
        return self.area.placer

    @property
    def id(self) -> str:
        """The placer's id."""
        return SF.PLACER

    def layers(self) -> Layers:
        """What the placer draws over the map now."""
        a = self.area
        if a.doc is None:
            return Layers()
        return SC.placer_layers(a.model, a.doc, a.entry, a.grid)

    def __getattr__(self, name: str) -> object:
        """A layer, `zoning`, `rows`, else the map's state."""
        if name in self.LAYERS:
            return getattr(self.layers(), name)
        if name in ("zoning", "party", "trigger", "rows", "empty"):
            return getattr(self.area, name)
        if name == "side_colors":
            return self.area.colors
        return getattr(self.state, name)

    def __setattr__(self, name: str, value: object) -> None:
        """The map's state (or the form's `zoning`) set, drawn again."""
        if name == "update":  # a test watching what draw() shows
            object.__setattr__(self, name, value)
            return
        if name in ("zoning", "party", "trigger"):
            setattr(self.area, name, value)
        else:
            setattr(self.state, name, value)
        self.app.redraw()  # type: ignore[attr-defined]

    def focus(self) -> None:
        """The focus on the placer."""
        self.app.ed.focused = SF.PLACER  # type: ignore[attr-defined]
        self.app.redraw()  # type: ignore[attr-defined]

    @property
    def has_focus(self) -> bool:
        """Whether the placer has the focus."""
        return self.app.ed.focused == SF.PLACER  # type: ignore[attr-defined]

    @property
    def content_size(self) -> object:
        """The placer's content size, as laid out."""
        w = self.app.main.query_one(f"#{SF.PLACER}")  # type: ignore[attr-defined]
        got = getattr(w, "content_size", None)
        return got if got is not None else w.size

    def render(self) -> Text:
        """What the placer shows (the scenario on its map, or why there is no map)."""
        comp = K.find(self.app.ed.view(), SF.PLACER)  # type: ignore[attr-defined]
        text = getattr(comp, "text", "")
        return text if isinstance(text, Text) else Text(str(text))

    def draw(self) -> None:
        """Drawn again (what it shows given to `update()`: a test may watch it)."""
        self.app.redraw()  # type: ignore[attr-defined]
        self.update(self.render())

    def update(self, text: Text) -> None:
        """What draw() shows (nothing more here: the view draws it)."""

    def zone_preview(self) -> list:
        """The cells of the zone being marked (from its first corner to the cursor)."""
        s = self.state
        if not self.area.zoning or s.anchor is None or s.cursor is None:
            return []
        return MP.rect_cells(s.anchor, s.cursor)

    def written(self, cell: tuple[int, int]) -> list:
        """A cell as the scenario file writes it."""
        return SC.written(cell, self.state.grid)  # type: ignore[arg-type]

    def written_zone(self, a: tuple[int, int], b: tuple[int, int]) -> list:
        """A zone as the scenario file writes it."""
        return SC.written_zone(a, b, self.state.grid)  # type: ignore[arg-type]


class RatingView:
    """The difficulty panel (`app.scenario_form.rating`) as the old ScenarioRating was read: `shown`, `gen`, show()."""

    def __init__(self, app: object) -> None:
        """The difficulty panel of `app`'s scenario form."""
        self.app = app

    @property
    def area(self) -> SF.ScenarioArea:
        """The scenario form."""
        return self.app.ed.scenario_area  # type: ignore[attr-defined]

    @property
    def shown(self) -> dict:
        """What the panel shows: {level, level_progress, difficulty, party, error, note}."""
        return self.area.rating

    @property
    def gen(self) -> int:
        """The edit the panel is for."""
        return self.area.gen

    @property
    def cache(self) -> dict:
        """The results by content."""
        return self.area.cache

    def show(self, gen: int, shown: dict) -> None:
        """Show `shown`, unless the edit `gen` is stale."""
        self.area.show(gen, shown)
        self.app.redraw()  # type: ignore[attr-defined]

    def compute(self) -> None:
        """Rate the open scenario now."""
        self.area.compute_rating()
        self.app.redraw()  # type: ignore[attr-defined]


class ScenarioFormView(AreaView):
    """The scenario form's old calls (`app.scenario_form`) on the presenter's scenario area (scnform)."""

    KIND = "scenario"
    ALIASES: ClassVar[dict[str, str]] = {
        "scenario_add": "add",
        "scenario_zone": "zone",
        "scenario_party_zone": "party_zone",
        "scenario_trigger_zone": "trigger_zone",
        "scenario_remove": "remove",
        "scenario_pick": "pick",
        "scenario_escape": "escape",
        "scenario_clear_slot": "clear_slot",
        "apply_scenario_json": "apply_json",
        "scenario_changed": "changed",
    }

    def placer(self) -> PlacerView:
        """The placer."""
        return PlacerView(self.app)

    @property
    def rating(self) -> RatingView:
        """The difficulty panel."""
        return RatingView(self.app)

    @property
    def m(self) -> object:
        """The editor's model."""
        return self.app.model  # type: ignore[attr-defined]

    def scenario_problems(self, doc: ScenarioDoc) -> tuple[list, list]:
        """A scenario's lint (on the model)."""
        return SC.scenario_problems(self.m, doc)  # type: ignore[arg-type]

    def trashed_paths(self) -> set:
        """The files of the deleted records."""
        return SC.trashed_paths(self.m)  # type: ignore[arg-type]

    def entry_names(self, doc: ScenarioDoc, data: dict | None = None) -> dict:
        """Each entry's name in the list."""
        return SC.entry_names(self.m, doc, data)  # type: ignore[arg-type]

    @staticmethod
    def entry_sels(doc: ScenarioDoc) -> list:
        """The entry list's selections, in order."""
        return SC.entry_sels(doc)

    def creature_templates(self) -> list:
        """The creature templates the editor holds."""
        return SC.creature_templates(self.m)  # type: ignore[arg-type]

    def scenario_map(self, doc: ScenarioDoc) -> MapDoc | None:
        """The editor's map a scenario names."""
        return self.m.scenario_map(doc)  # type: ignore[attr-defined]

    def map_doc_at(self, p: str | Path) -> MapDoc | None:
        """The editor's map at path `p`."""
        return self.m.map_doc_at(p)  # type: ignore[attr-defined]

    def sheet_owner_at(self, p: str | Path) -> Owner | None:
        """The editor's fighter at path `p`."""
        return self.m.sheet_owner_at(p)  # type: ignore[attr-defined]

    def sheet_ref(self, folder: Path, o: Owner) -> str:
        """How a file in `folder` names fighter `o`."""
        return self.m.sheet_ref(folder, o)  # type: ignore[attr-defined]

    def scenario_map_bases(self) -> tuple:
        """Where a scenario's map is looked for."""
        return self.m.scenario_map_bases()  # type: ignore[attr-defined]

    def scenario_sheet_bases(self) -> tuple:
        """Where a scenario's sheets are looked for."""
        return self.m.scenario_sheet_bases()  # type: ignore[attr-defined]

    def show_scenario_status(self) -> None:
        """The status line again."""
        self.redraw()

    def refresh_placer(self, *, refit: bool = False) -> None:
        """The placer from the scenario's map again."""
        self.area.refresh_placer(refit=refit)
        self.redraw()
