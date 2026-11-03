"""The editor's scenario area (editor.py, mode "scenario"): the scenario form, the placer and the entry list.

A scenario (<setting>/scenarios/*.json) puts presets, slots and objects on a map, with objectives and reinforcement
waves. The form edits its name, tags, map and briefing; the placer draws it on its map and its keys add, move and
remove entries; the entry list and the entry fields edit the selected one. New, Copy and Delete of a scenario, its
JSON and its lint are here too.
"""

from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.screen import ModalScreen
from textual.suggester import SuggestFromList
from textual.widgets import (
    Button,
    Checkbox,
    ContentSwitcher,
    Input,
    Label,
    OptionList,
    Select,
    SelectionList,
    Static,
    TextArea,
)
from textual.widgets.option_list import Option

from fights.engine import balance as B
from fights.engine import filenames as FN
from fights.engine import paths
from fights.engine import resolve as R
from fights.ui import mapview as MV
from fights.ui.editor.dialogs import Tick
from fights.ui.editor.docs import SCENARIO_LISTS, ScenarioDoc, Source, cell_of, slug, whole_file, zone_of
from fights.ui.editor.scenario_rating import ScenarioRating
from fights.ui.editor.maps import FittedMap, _mapline, _stop_and_create, paint_grid, rect_cells, stacked_rows
from fights.ui.ticks import TickList

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual import events
    from textual.app import ComposeResult
    from textual.screen import Screen
    from textual.widget import Widget

    from fights.editor import EditorApp
    from fights.ui.editor.docs import MapDoc, Owner


KIND_WORD = {
    "fighters": "Preset",
    "slots": "Slot",
    "objects": "Object",
    "objectives": "Objective",
    "waves": "Wave",
    "wave_fighters": "Wave",
}

NO_OBJECTIVES = "No objectives: every side wins by being the last one standing (+ objective adds one)"

ENTRIES_W = 44  # the entry list's width beside the placer (#entries-box)

STACK_ENTRIES = 10  # rows the entry list needs under a placer that shows a whole map

WAVE_BG = "on #4a2e5a"  # the selected wave's fighters on the placer

SCENARIO_HELP = (
    "Arrows / hjkl move the cursor, H J K L pan, v overview. f adds a fighter or a creature on the "
    "cursor (to the selected wave when one is selected), s a slot, o an object, w a wave; Enter or a "
    "click moves the selected entry there; z marks the zone of the selected slot, reach objective, wave "
    "trigger or wave fighter (Enter on two opposite corners, Esc cancels); c clears a slot's or wave "
    "fighter's cell and zone; y marks the party zone (where a random encounter places the party), Y clears it; "
    "Delete removes the entry; ctrl+z / ctrl+y undo and redo."
)

SELECT_BG = "on #2e6b3a"  # the selected entry's cell or zone on the placer


def objective_words(o: object) -> str:
    """One objective in a few words ("players: escape, 1 out", "pack: last side standing")."""
    if not isinstance(o, dict):
        return f"{o!r} (not an objective)"
    kind, side = o.get("type"), o.get("side")
    what = {
        "last_side": "last side standing",
        "defeat": "defeat " + (", ".join(map(str, o.get("who") or [])) or "every enemy"),
        "survive": f"survive {o.get('rounds')} rounds",
        "escape": f"escape, {o.get('count') or 'all'} out",
        "reach": f"reach {o.get('zone')}",
        "take": f"take the {o.get('object')}",
        "protect": "protect " + ", ".join(map(str, o.get("who") or [])) + " (or lose)",
    }.get(kind, repr(kind))
    return f"{side}: {what}" + (f'  "{o["text"]}"' if isinstance(o.get("text"), str) else "")


def objective_lines(data: dict) -> list[str]:
    """The scenario summary's objectives: each in words, or the default (last side standing for every side)."""
    objs = data.get("objectives") if isinstance(data, dict) else None
    if isinstance(objs, list) and objs:
        return [objective_words(o) for o in objs]
    sides = [e.get("side") for k in ("fighters", "slots") for e in (data.get(k) or []) if isinstance(e, dict)]
    sides = [s for s in dict.fromkeys(sides) if isinstance(s, str) and s]
    return [f"none: last side standing wins ({', '.join(sides) or 'no sides'})"]


def wave_lines(data: dict) -> list[str]:
    """The scenario summary's waves: the trigger, who comes and the message."""
    waves = data.get("waves") if isinstance(data, dict) else None
    if not isinstance(waves, list) or not waves:
        return ["none"]
    out = []
    for w in waves:
        if not isinstance(w, dict):
            out.append(f"{w!r} (not a wave)")
            continue
        when = w.get("when") if isinstance(w.get("when"), dict) else {}
        if when.get("round") is not None:
            trig = f"round {when['round']}"
        elif when.get("entered") is not None:
            trig = f"{when.get('side')} enter {when['entered']}"
        elif when.get("down") is not None:
            trig = f"{when.get('count')} of {when['down']} down"
        else:
            trig = "?"
        if isinstance(w.get("times"), int) and w["times"] > 1:
            trig += f", then every {w.get('every')} rounds, {w['times']} times"
        who = [f.get("sheet") or f.get("creature") or "?" for f in (w.get("fighters") or []) if isinstance(f, dict)]
        out.append(f'{trig}: {", ".join(who) or "nobody"}  "{w.get("message", "")}"')
    return out


def where_text(e: dict) -> str:
    """Where an entry stands in words, as the file writes it: its cell, its zone ("1,1,1" on level 1), or "no cell"."""
    if (c := cell_of(e)) is not None:
        return R.fmt_cell(c)
    if (z := zone_of(e)) is not None:
        level = z[4:]
        return f"zone {R.fmt_cell((*z[:2], *level))}–{R.fmt_cell((*z[2:4], *level))}"
    return "no cell"


def wave_trigger(w: dict) -> str:
    """A wave's trigger in a few words: "round 4", "players enter 2,14–15,22", "2 of dogs down"."""
    when = w.get("when") if isinstance(w.get("when"), dict) else {}
    if when.get("round") is not None:
        return f"round {when['round']}"
    if when.get("entered") is not None:
        z = zone_of({"zone": when["entered"]})
        return f"{when.get('side')} enter {where_text({'zone': list(z)})[5:] if z else when['entered']}"
    if when.get("down") is not None:
        return f"{when.get('count')} of {when['down']} down"
    return "?"


class ScenarioPlacer(FittedMap):
    """The scenario's map with its presets, slots, objects and zones, and the keys that edit them.

    The scenario's map (the editor's record of it, unsaved edits included) with its presets as fighter labels in
    side colours, its slots as S1, S2..., its objects by the tileset's object rules and its slot zones shaded; the
    selected entry's cell or zone on SELECT_BG. On a map with levels it shows one level (`<` / `>`: the level on the
    left / right): its cells are the engine's (every level stacked), written as the files write them (written(),
    written_zone()). The owner (the app) fills `grid`, `rows`, `stubs`, `objects`, `zones` and `selected` and answers
    the keys: f / s / o add a preset, a slot or an object on the cursor, Enter or a click move the selected entry
    there, z marks the selected slot's zone (Enter on two corners, or a mouse drag from one to the other; Esc
    cancels), c clears the slot's cell and zone, Delete removes the entry. `v` is MapView's overview (`z` is the zone
    here).
    """

    HELP_GROUP = "Scenario"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("f", "add('fighters')", "Add fighter"),
        Binding("s", "add('slots')", "Add slot"),
        Binding("o", "add('objects')", "Add object"),
        Binding("w", "add_wave", "Add wave"),
        Binding("enter", "pick", "Move here"),
        Binding("escape", "clear", "Cancel zone", show=False),
        Binding("z", "zone", "Zone"),
        Binding("y", "party_zone", "Party zone"),
        Binding("Y", "clear_party_zone", "Clear party zone", show=False),
        Binding("x", "trigger_zone", "Trigger zone", show=False),
        Binding("X", "clear_triggers", "Clear trigger zones", show=False),
        Binding("c", "clear_slot", "Clear slot"),
        Binding("delete", "remove", "Remove"),
        Binding("v", "overview", "Overview", show=False),
    ]

    def __init__(self, *args: object, **kw: object) -> None:
        """Set up the placer: nothing to draw until the app fills it."""
        super().__init__(*args, **kw)
        self.rows: list | None = None
        self.stubs: list = []  # stand-in sheets for the presets and slots with a cell (built fresh each refresh)
        self.objects: list = []
        self.zones: set = set()
        self.selected: set = set()
        self.waves: set = set()  # the cells of the selected wave's fighters (WAVE_BG)
        self.anchor: tuple | None = None  # the zone's first corner
        self.zoning = False  # z was pressed: Enter takes the corners
        self.party = False  # the zone being marked is the scenario's party_zone (p)
        self.trigger = False  # the zone being marked is a new trigger zone (x; peace-mode)
        self.side_colors: dict = {}
        self.empty = "No map to draw."
        self.moved = lambda: None
        self.pick = lambda cell: self.app.scenario_form.scenario_pick(cell)  # noqa: PLW0108  late binding: self.app at call time
        self.clear = lambda: self.app.scenario_form.scenario_escape()  # noqa: PLW0108  late binding: self.app at call time

    def written(self, cell: tuple[int, int]) -> list:
        """A cell of the placer as the scenario file writes it: [x, y], or [x, y, level] above the ground."""
        return R.from_cell(cell, self.grid)

    def written_zone(self, a: tuple[int, int], b: tuple[int, int]) -> list:
        """The zone with corners `a` and `b` as the file writes it: corners sorted, the level 5th above the ground."""
        return R.zone_from_cells([min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])], self.grid)

    def drags(self) -> bool:
        """A mouse drag marks the zone while one is being marked (z, y, x); otherwise a click moves the entry."""
        return self.zoning

    def zone_preview(self) -> list:
        """The cells of the zone being marked (from its first corner to the cursor)."""
        if not self.zoning or self.anchor is None or self.cursor is None:
            return []
        return rect_cells(self.anchor, self.cursor)

    def draw(self) -> None:
        """Draw the map, the presets, slots, objects, zones and the selection (or the overview)."""
        if self.grid is None:
            self.update(Text(self.empty, "yellow"))
        elif self.overview:
            size = self.content_size
            t, self.ov_scale = MV.overview_text(
                self.grid,
                self.stubs,
                colors=self.side_colors,
                window=self.window,
                cursor=self.ov_cursor,
                cols=size.width or None,
                rows=size.height or None,
                glyph_rows=self.rows,
                tileset=self.app.tileset,
            )
            self.update(t)
        else:
            sel = self.selected
            self.update(
                MV.map_text(
                    self.grid,
                    self.stubs,
                    colors=self.side_colors,
                    shade=set(self.zone_preview()),
                    cursor=self.cursor,
                    anchor=self.anchor if self.zoning else None,
                    zone=self.zones - sel,
                    objects=self.objects,
                    window=self.window,
                    rows=self.rows,
                    tileset=self.app.tileset,
                    overlay=lambda c: SELECT_BG if c in sel else WAVE_BG if c in self.waves else None,
                )
            )
        self.moved()

    def action_add(self, kind: str) -> None:
        """`f` / `s` / `o`: add a preset, a slot or an object on the cursor."""
        if self.grid is not None and not self.overview:
            self.app.scenario_form.scenario_add(kind)

    def action_add_wave(self) -> None:
        """`w`: add a wave."""
        if self.grid is not None and not self.overview:
            self.app.scenario_form.add_wave()

    def action_zone(self) -> None:
        """`z`: mark the selected entry's zone."""
        if self.grid is not None and not self.overview:
            self.app.scenario_form.scenario_zone()

    def action_party_zone(self) -> None:
        """`y`: mark the scenario's party zone (where a random encounter places the party)."""
        if self.grid is not None and not self.overview:
            self.app.scenario_form.scenario_party_zone()

    def action_clear_party_zone(self) -> None:
        """`Y`: the scenario loses its party zone."""
        self.app.scenario_form.scenario_clear_party_zone()

    def action_trigger_zone(self) -> None:
        """`x`: mark a new trigger zone (a party fighter walking into it in a peaceful place starts the fight)."""
        if self.grid is not None and not self.overview:
            self.app.scenario_form.scenario_trigger_zone()

    def action_clear_triggers(self) -> None:
        """`X`: the scenario loses its trigger zones."""
        self.app.scenario_form.scenario_clear_triggers()

    def action_clear_slot(self) -> None:
        """`c`: clear the selected slot's cell and zone."""
        self.app.scenario_form.scenario_clear_slot()

    def action_remove(self) -> None:
        """Delete: remove the selected entry."""
        self.app.scenario_form.scenario_remove()

    def action_overview(self) -> None:
        """`v`: MapView's overview."""
        super().action_z()


class PickScreen(ModalScreen[str | None]):
    """A list to pick one thing from: Enter or a click picks (the option's id), Esc cancels."""

    CSS = """
    PickScreen { align: center middle; }
    #pickbox { width: 64; height: 24; border: thick $primary; background: $surface; padding: 1 2; }
    #picklist { height: 1fr; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", "Cancel")]
    TITLE_TEXT = "Pick one (Enter), Esc cancels"

    def __init__(self, options: list[tuple[str, str]]) -> None:
        """Set up the list: `options` are (label, id) pairs."""
        super().__init__()
        self.options = options

    def compose(self) -> ComposeResult:
        """The title and the list."""
        with Vertical(id="pickbox"):
            yield Static(self.TITLE_TEXT)
            yield OptionList(*(Option(label, id=oid) for label, oid in self.options), id="picklist")

    def on_mount(self) -> None:
        """The list takes the focus."""
        self.query_one("#picklist", OptionList).focus()

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """Enter or a click: the option's id."""
        ev.stop()
        self.dismiss(ev.option.id)

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """Keep the highlight inside the dialog."""
        ev.stop()

    def action_cancel(self) -> None:
        """Esc: cancel (None)."""
        self.dismiss(None)


class PresetPickScreen(PickScreen):
    """f on the placer: the editor's fighters (by name, `sheet:<path>`) and creatures (by id, `creature:<id>`)."""

    TITLE_TEXT = "A fighter or a creature for the cursor's cell (Enter), Esc cancels"


class ObjectPickScreen(PickScreen):
    """o on the placer: the common objects (`object:<name>`)."""

    TITLE_TEXT = "An object for the cursor's cell (Enter), Esc cancels"


WHEN_KINDS = ("round", "entered", "down")  # a wave's trigger

OBJECTIVE_HELP = {
    "last_side": "the side wins when it is the only one left standing",
    "defeat": "the side wins once every preset of `who` (else every enemy) is down or gone",
    "survive": "the side wins when `rounds` rounds have passed and one of it can still act",
    "escape": "the side wins once `count` of it (default all) fled",
    "reach": "the side wins when one of it ends a turn in the zone (z marks it)",
    "take": "the side wins when one of it ends a turn holding the object",
    "protect": "the side loses when one of `who` is down",
}


def rule_fields() -> ComposeResult:
    """The entry fields of an objective (ob-*) and a wave's trigger and message (wv-*), shown for those entries."""

    def line(key: str, label: str, widget: Widget) -> ComposeResult:
        with Horizontal(classes="mapline", id=f"{key}-line"):
            yield Label(label)
            yield widget

    sides = {"suggester": SuggestFromList([], case_sensitive=False), "compact": True}
    yield from line(
        "ob-type",
        "type",
        Select(
            [(t, t) for t in R.schema.OBJECTIVE_TYPES],
            allow_blank=False,
            id="ob-type",
            compact=True,
            tooltip="what the side must do; a change drops the fields the new type doesn't take",
        ),
    )
    yield from line(
        "ob-side",
        "side",
        Input(
            placeholder="side",
            id="ob-side",
            tooltip="whose objective it is: a side of the scenario's presets, slots or waves",
            **sides,
        ),
    )
    yield from line(
        "ob-text",
        "text",
        Input(
            placeholder="the default words",
            id="ob-text",
            compact=True,
            tooltip="how the outcome is said, after '<Side> win: ' (no digits)",
        ),
    )
    with Vertical(classes="ruleblock", id="ob-who-line"):
        yield Label("who")
        yield TickList(id="ob-who", compact=True)
    yield from line(
        "ob-rounds",
        "rounds",
        Input(
            placeholder="rounds",
            type="integer",
            id="ob-rounds",
            compact=True,
            tooltip="survive: the rounds to hold out (at least 1)",
        ),
    )
    yield from line(
        "ob-count",
        "count",
        Input(
            placeholder="all of the side",
            type="integer",
            id="ob-count",
            compact=True,
            tooltip="escape: how many must flee (empty: all)",
        ),
    )
    yield from line("ob-zone", "zone", Static(id="ob-zone"))
    yield from line(
        "ob-object",
        "object",
        Select([], prompt="an object", id="ob-object", compact=True, tooltip="take: the common object to hold"),
    )
    yield from line(
        "wv-when",
        "when",
        Select(
            [(k, k) for k in WHEN_KINDS],
            allow_blank=False,
            id="wv-when",
            compact=True,
            tooltip="round: at the start of that round; entered: "
            "when one of a side ends a turn in the zone (z marks it); down: when "
            "that many of a side can't act",
        ),
    )
    yield from line(
        "wv-round",
        "round",
        Input(
            placeholder="round",
            type="integer",
            id="wv-round",
            compact=True,
            tooltip="the round it arrives at the start of",
        ),
    )
    yield from line(
        "wv-side",
        "side",
        Input(
            placeholder="side", id="wv-side", tooltip="entered: whose turn ending in the zone brings the wave", **sides
        ),
    )
    yield from line(
        "wv-down", "down", Input(placeholder="side", id="wv-down", tooltip="down: the side counted", **sides)
    )
    yield from line(
        "wv-count",
        "count",
        Input(
            placeholder="count",
            type="integer",
            id="wv-count",
            compact=True,
            tooltip="down: how many of the side can't act",
        ),
    )
    yield from line("wv-zone", "zone", Static(id="wv-zone"))
    yield from line(
        "wv-times",
        "times",
        Input(
            placeholder="once",
            type="integer",
            id="wv-times",
            compact=True,
            tooltip="how many times it comes in all (empty: once); more than once needs an 'every'",
        ),
    )
    yield from line(
        "wv-every",
        "every",
        Input(
            placeholder="rounds",
            type="integer",
            id="wv-every",
            compact=True,
            tooltip="the rounds between arrivals, at the start of the round (with 'times')",
        ),
    )
    yield from line(
        "wv-message",
        "message",
        Input(
            placeholder="what the narrator says",
            id="wv-message",
            compact=True,
            tooltip="the narrator's line when it arrives (no digits)",
        ),
    )


class NewScenarioScreen(ModalScreen[dict | None]):
    """New scenario: a name and a map (the editor's maps). `check(name)` returns why it is refused (None: fine)."""

    CSS = """
    NewScenarioScreen { align: center middle; }
    #newscn { width: 64; height: auto; border: thick $primary; background: $surface; padding: 1 2; }
    #newscn Horizontal { height: auto; margin-top: 1; }
    #newscn Button { margin-right: 2; }
    #newscn-error { color: $error; height: auto; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, check: Callable[[str], str | None], maps: list[tuple[str, str]]) -> None:
        """Set up the dialog: `check(name)` says why a name is refused; `maps` are (label, value) pairs."""
        super().__init__()
        self.check, self.maps = check, maps

    def compose(self) -> ComposeResult:
        """Name, map and the buttons."""
        with Vertical(id="newscn"):
            yield Static("New scenario (written on ctrl+s)")
            yield Input(placeholder="name", id="newscn-name")
            yield Select(self.maps, value=self.maps[0][1] if self.maps else Select.NULL, prompt="map", id="newscn-map")
            yield Static("", id="newscn-error")
            with Horizontal():
                yield Button("Create", id="newscn-create", variant="primary")
                yield Button("Cancel", id="newscn-cancel")

    def create(self) -> None:
        """Create: the new scenario's name and map, unless refused."""
        name = self.query_one("#newscn-name", Input).value.strip()
        sel = self.query_one("#newscn-map", Select)
        why = self.check(name) or (None if not sel.is_blank() else "Pick a map.")
        if why:
            self.query_one("#newscn-error", Static).update(why)
            return
        self.dismiss({"name": name, "map": sel.value})

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """Create or Cancel."""
        ev.stop()
        self.create() if ev.button.id == "newscn-create" else self.dismiss(None)

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        """Enter in the name: create."""
        _stop_and_create(self, ev)

    def on_input_changed(self, ev: Input.Changed) -> None:
        """Keep the field's change inside the dialog."""
        ev.stop()

    def on_select_changed(self, ev: Select.Changed) -> None:
        """Keep the map choice inside the dialog."""
        ev.stop()

    def action_cancel(self) -> None:
        """Esc: cancel (None)."""
        self.dismiss(None)


def _resolve_in(
    doc: ScenarioDoc,
    raw: object,
    bases: Callable[[], list[Path]],
    at: Callable[[Path], object],
    *,
    own: bool = True,
    search: Path | None = None,
) -> object:
    """What `at` finds at the path `raw` names in scenario `doc`, or None.

    What `at` finds at the path `raw` names in scenario `doc` (R.resolve_scenario_path() over the scenario's folder
    when `own`, then `bases()`), or None (EditorApp.scenario_map, EditorApp.preset_owner).
    """
    if not isinstance(raw, str) or not raw:
        return None
    folder = doc.source.path.resolve().parent if own else None
    p = R.resolve_scenario_path(raw, folder, bases(), exists=lambda q: at(q) is not None, search=search)
    return None if p is None else at(p)


def _at(src: Source, key: Path) -> bool:
    """Whether a record's file is `key` (resolved), or was until a move that ctrl+s hasn't made yet."""
    return src.path.resolve() == key or (src.moved_from is not None and src.moved_from.resolve() == key)


def _entry_lines(e: dict, kind: str, *, people: bool) -> tuple[dict, object, dict | None, str | None]:
    """Which lines of the scenario's entry fields show for entry `e` of `kind`.

    Which lines of the scenario's entry fields show for entry `e` of `kind` (EditorApp.show_entry_fields), with
    an objective's type, and a wave's trigger and its kind.
    """
    shown = {
        "ent-side-line": people,
        "ent-lethal-line": people,
        "ent-attitude-line": people and kind != "slots",
        "ent-auto": people,
        "ent-label-line": kind == "slots",
        "ent-id-line": kind == "fighters",
        "ent-greet-line": kind == "fighters",
        "ent-answers-line": kind == "fighters",
        "ent-night-line": kind == "fighters",
    }
    otype = e.get("type") if kind == "objectives" else None
    takes = R.schema.OBJECTIVE_TAKES.get(otype, ())
    for k in ("type", "side", "text"):
        shown[f"ob-{k}-line"] = kind == "objectives"
    for k in ("who", "rounds", "count", "zone", "object"):
        shown[f"ob-{k}-line"] = kind == "objectives" and k in takes
    when = e.get("when") if kind == "waves" and isinstance(e.get("when"), dict) else {}
    wkind = next((k for k in WHEN_KINDS if when.get(k) is not None), "round") if kind == "waves" else None
    shown.update(
        {
            "wv-when-line": kind == "waves",
            "wv-message-line": kind == "waves",
            "wv-times-line": kind == "waves",
            "wv-every-line": kind == "waves",
            "wv-round-line": wkind == "round",
            "wv-side-line": wkind == "entered",
            "wv-zone-line": wkind == "entered",
            "wv-down-line": wkind == "down",
            "wv-count-line": wkind == "down",
        }
    )
    return shown, otype, when, wkind


def _put_entry(main: Screen, wid: str, v: object) -> None:
    """An entry field's Input shows `v` (empty for None)."""
    main.query_one(f"#{wid}", Input).value = "" if v is None else str(v)


def _choose_entry(main: Screen, wid: str, v: object) -> None:
    """An entry field's Select picks `v` (cleared for None), without a Changed."""
    sel = main.query_one(f"#{wid}", Select)
    with sel.prevent(Select.Changed):
        if v is None or v is Select.NULL:
            sel.clear()
        else:
            sel.value = v


def _show_people_fields(main: Screen, e: dict, kind: str) -> None:
    """EditorApp.show_entry_fields() of a fighter, a slot or a wave fighter."""
    _put_entry(main, "ent-side", e.get("side") if isinstance(e.get("side"), str) else "")
    _put_entry(main, "ent-label", str(e.get("label", "")) if kind == "slots" else "")
    _put_entry(main, "ent-id", e.get("id") if kind == "fighters" and isinstance(e.get("id"), str) else "")
    g = e.get("greeting") if kind == "fighters" and isinstance(e.get("greeting"), dict) else {}
    _put_entry(main, "ent-greet", g.get("text") if isinstance(g.get("text"), str) else "")
    _put_entry(main, "ent-answers", answers_text(g.get("choices")))
    sel = main.query_one("#ent-lethal", Select)
    if e.get("lethality") in R.LETHALITY:
        sel.value = e["lethality"]
    else:
        sel.clear()
    _choose_entry(main, "ent-attitude", e["attitude"] if e.get("attitude") in R.ATTITUDES else None)
    night = e.get("night") if kind == "fighters" and e.get("night") in R.schema.NIGHT_PRESENCE else None
    _choose_entry(main, "ent-night", night)
    main.query_one("#ent-auto", Tick).value = bool(e.get("auto", kind != "slots"))


def _show_wave_fields(main: Screen, e: dict, when: dict, wkind: str) -> None:
    """EditorApp.show_entry_fields() of a wave: its trigger and its message."""
    _choose_entry(main, "wv-when", wkind)
    _put_entry(main, "wv-round", when.get("round"))
    _put_entry(main, "wv-side", when.get("side") if isinstance(when.get("side"), str) else "")
    _put_entry(main, "wv-down", when.get("down") if isinstance(when.get("down"), str) else "")
    _put_entry(main, "wv-count", when.get("count"))
    _put_entry(main, "wv-message", e.get("message") if isinstance(e.get("message"), str) else "")
    _put_entry(main, "wv-times", e.get("times"))
    _put_entry(main, "wv-every", e.get("every"))
    z = zone_of({"zone": when.get("entered")})
    main.query_one("#wv-zone", Static).update(
        where_text({"zone": list(z)})[5:] + "  (z marks it)" if z else "none: z on the placer marks it"
    )


def _people_label(e: dict, kind: str, names: dict, sel: tuple) -> str:
    """EditorApp.entry_label() of a slot, a wave fighter or a preset."""
    bits = [e["side"]] if isinstance(e.get("side"), str) and e.get("side") else []
    bits += ["AI"] if e.get("auto", kind != "slots") else []
    bits += [e["lethality"]] if e.get("lethality") else []
    bits += [e["attitude"]] if e.get("attitude") else []
    paren = f" ({', '.join(bits)})" if bits else ""
    if kind == "slots":
        return f"Slot {names[sel]}: {e.get('label')}{paren} {where_text(e)}"
    if kind == "wave_fighters":
        where = where_text(e) if cell_of(e) or zone_of(e) else "by an exit"
        return f"Wave {sel[1] + 1}: {names.get(sel, '?')}{paren} {where}"
    pid = f" [{e['id']}]" if isinstance(e.get("id"), str) and e.get("id") else ""
    return f"Preset: {names[sel]}{pid}{paren} {where_text(e)}"


def answers_text(choices: object) -> str:
    """A greeting's choices as the editor's line: "Just a beer; Make me > fight" (`end` is not written)."""
    if not isinstance(choices, list):
        return ""
    out = []
    for c in choices:
        if isinstance(c, dict):
            then = c.get("then", "end")
            out.append(str(c.get("text", "")) + ("" if then == "end" else f" > {then}"))
    return "; ".join(out)


def parse_answers(text: str) -> list[dict]:
    """The editor's answers line as a greeting's choices: `;` between them, `> then` after one (default end)."""
    out = []
    for part in text.split(";"):
        words, _, then = part.partition(">")
        if words.strip():
            out.append({"text": words.strip(), "then": then.strip() or "end"})
    return out


def _entry_field(w: Input | Select | Tick, kind: str) -> tuple | None:
    """The key, new value and default of the entry field `w`, or None when `kind` doesn't take it.

    EditorApp.entry_field_changed(): (key, new value, default) of the entry field `w`, or None when `kind`
    doesn't take it.
    """
    if w.id == "ent-side":
        r = "side", w.value.strip() or None, None
    elif w.id == "ent-label":
        if kind != "slots":
            return None
        r = "label", w.value, object()
    elif w.id == "ent-id":
        if kind != "fighters":
            return None
        r = "id", w.value.strip() or None, None
    elif w.id == "ent-lethal":
        r = "lethality", None if w.is_blank() else w.value, None
    elif w.id == "ent-attitude":
        if kind == "slots":
            return None
        r = "attitude", None if w.is_blank() else w.value, None
    elif w.id == "ent-night":
        if kind != "fighters":
            return None
        r = "night", None if w.is_blank() else w.value, None
    else:
        r = "auto", w.value, kind != "slots"
    return r


def _summary_who(t: Text, doc: ScenarioDoc, names: dict) -> None:
    """show_scenario_summary(): who is in the scenario (presets and slots), by side."""
    sides: dict = {}
    for kind in ("fighters", "slots"):
        for i, e in enumerate(doc.data.get(kind) or []):
            if not isinstance(e, dict):
                continue
            side = e.get("side") if isinstance(e.get("side"), str) and e.get("side") else None
            who = names[(kind, i)] + (f" {e.get('label')}" if kind == "slots" else "")
            who += " (AI)" if e.get("auto", kind == "fighters") else ""
            sides.setdefault(side, []).append(who)
    t.append("\nWho\n", "bold")
    if not sides:
        t.append("  nobody yet\n", "dim")
    for side, who in sides.items():
        t.append(f"  {side or 'own side (sheet or pack)'}: ", "bold" if side else "dim").append(", ".join(who) + "\n")


def _summary_zones(t: Text, doc: ScenarioDoc, names: dict, grid: dict | None) -> None:
    """show_scenario_summary(): each slot zone's free cells against its slots."""
    zones: dict = {}
    for i, e in enumerate(doc.data.get("slots") or []):
        if isinstance(e, dict) and (z := zone_of(e, grid)) is not None:
            zones.setdefault((e.get("side"), z), []).append(names[("slots", i)])
    if zones:
        t.append("\nZones\n", "bold")
        held = {cell_of(e, grid) for k in ("fighters", "slots") for e in doc.entries(k)} - {None}
        for (side, z), slots in zones.items():
            cells = rect_cells(z[:2], z[2:])
            free = (
                sum(1 for c in cells if c in grid["cells"] and not grid["cells"][c]["blocks"] and c not in held)
                if grid is not None
                else "?"
            )
            shown = R.zone_from_cells(z, grid) if grid is not None else list(z)
            t.append(f"  {side or '(no side)'} {where_text({'zone': shown})[5:]}: ")
            t.append(
                f"{free} free cells for {len(slots)} slot{'s' if len(slots) != 1 else ''} ({', '.join(slots)})\n",
                "red" if isinstance(free, int) and free < len(slots) else "",
            )


class ScenarioForm(Vertical):
    """The scenario form (the scenario area): name, tags, map, briefing, the placer and the entry list.

    ctrl+z / ctrl+y work from any of its fields; a resize refits its body (the placer beside or above the entry
    list). It handles its own fields' events; the open scenario, the selected entry and the mode are the app's.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+z", "scenario_undo", "Undo"),
        Binding("ctrl+y", "scenario_redo", "Redo"),
    ]

    _rating: ScenarioRating | None = None

    @property
    def editor(self) -> EditorApp:
        """The editor app: the open scenario, the selected entry, the mode and the other areas."""
        return self.app

    @property
    def rating(self) -> ScenarioRating:
        """The difficulty panel (editor/scenario_rating.py)."""
        if self._rating is None:
            self._rating = ScenarioRating(self)
        return self._rating

    def on_resize(self, _ev: events.Resize) -> None:
        """A resize: refit the scenario body."""
        if self.editor.mode == "scenario" and self.editor.scenario is not None:
            self.fit_scenario_body()

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A typed value: to the scenario's, the entry's, the objective's or the wave's field it belongs to."""
        ev.stop()
        if ev.value != ev.input.value:  # queued before the field was rewritten (another scenario, another entry)
            return
        if ev.input.id in ("scn-name", "scn-tags"):
            self.scenario_field_changed(ev.input)
        elif ev.input.id == "scn-ratefor":  # not the scenario's: who its difficulty is rated for
            self.rating.schedule()
        elif ev.input.id in ("ent-side", "ent-label", "ent-id"):
            self.entry_field_changed(ev.input)
        elif ev.input.id in ("ent-greet", "ent-answers"):
            self.greeting_changed()
        elif ev.input.id and ev.input.id[:3] in ("ob-", "wv-"):
            self.rule_field_changed(ev.input)

    def on_text_area_changed(self, ev: TextArea.Changed) -> None:
        """The scenario's briefing changed."""
        ev.stop()
        if ev.text_area.id == "scn-briefing":
            self.scenario_field_changed(ev.text_area)

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """The entry list's highlight moved: follow it."""
        ev.stop()
        if ev.option_list.id == "entries" and ev.option_list.highlighted == ev.option_index:
            self.entry_highlighted(ev.option.id)

    def on_select_changed(self, ev: Select.Changed) -> None:
        """A picked value: the map, an entry's lethality or attitude, an objective's type or object, a wave trigger."""
        ev.stop()
        if ev.value != ev.select.value:
            return
        if ev.select.id == "scn-map":
            self.scenario_field_changed(ev.select)
        elif ev.select.id in ("ent-lethal", "ent-attitude", "ent-night"):
            self.entry_field_changed(ev.select)
        elif ev.select.id in ("ob-type", "ob-object", "wv-when"):
            self.rule_field_changed(ev.select)

    def on_selection_list_selected_changed(self, ev: SelectionList.SelectedChanged) -> None:
        """The objective's who list changed."""
        ev.stop()
        if ev.selection_list.id == "ob-who":
            self.rule_field_changed(ev.selection_list)

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        """The entry's AI tick."""
        ev.stop()
        if ev.checkbox.id == "ent-auto":
            self.entry_field_changed(ev.checkbox)

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """+ objective, + wave, the entry list's arrows and x."""
        ev.stop()
        bid = ev.button.id
        press = {"add-objective": self.add_objective, "add-wave": self.add_wave, "ent-remove": self.scenario_remove}
        if bid in press:
            press[bid]()
        elif bid in ("ent-up", "ent-down"):
            self.move_entry(-1 if bid == "ent-up" else 1)

    def compose(self) -> ComposeResult:
        """The scenario form: name, tags, map, briefing, the placer and its entries."""
        yield from _mapline(
            "name",
            {
                "placeholder": "scenario name",
                "id": "scn-name",
                "compact": True,
                "tooltip": "the scenario's name (the fight's scenario picker lists names)",
            },
            "tags",
            {
                "placeholder": "none (scene tags: blinding, ...)",
                "id": "scn-tags",
                "compact": True,
                "tooltip": "scene tags added to the map's (requires.env_tag), comma separated",
            },
        )
        with Horizontal(classes="mapline"):
            yield Label("map")
            yield Select(
                [],
                prompt="(no map)",
                id="scn-map",
                compact=True,
                tooltip="the map, one of the editor's: written relative to the maps "
                "folder (else to the project, else absolute)",
            )
            yield Label("rate for")
            yield Input(
                placeholder="fighters' names, comma separated",
                id="scn-ratefor",
                compact=True,
                tooltip="the right panel rates the scenario's difficulty for them (not saved in the scenario)",
            )
        yield TextArea(
            id="scn-briefing",
            soft_wrap=True,
            tooltip='the briefing: what the log says after "Scenario: <name>" when the fight starts',
        )
        yield Static(id="scn-status")
        with Horizontal(id="scn-body"):
            yield ScenarioPlacer(id="placer")
            with Vertical(id="entries-box"):
                yield OptionList(id="entries")
                with Vertical(id="entry-side"):
                    with Horizontal(id="entry-buttons"):
                        yield Button(
                            "+ objective",
                            id="add-objective",
                            compact=True,
                            tooltip="a new objective (the first met wins)",
                        )
                        yield Button(
                            "+ wave",
                            id="add-wave",
                            compact=True,
                            tooltip="a new wave of reinforcements (w on the placer)",
                        )
                        yield Button("↑", id="ent-up", compact=True, tooltip="the selected objective or wave one up")
                        yield Button(
                            "↓", id="ent-down", compact=True, tooltip="the selected objective or wave one down"
                        )
                        yield Button(
                            "x",
                            id="ent-remove",
                            compact=True,
                            tooltip="remove the selected entry (Delete on the placer)",
                        )
                    yield from self._compose_entry_fields()

    def _compose_entry_fields(self) -> ComposeResult:
        """The selected scenario entry's fields, and the objectives' and waves'."""
        with VerticalScroll(id="entry-fields"):
            yield Static(id="entry-title")
            with Horizontal(classes="mapline", id="ent-id-line"):
                yield Label("id")
                yield Input(
                    placeholder="none (snake_case)",
                    id="ent-id",
                    compact=True,
                    tooltip="what objectives call this preset by (defeat, "
                    "protect): snake_case, unique in the scenario; empty: "
                    "none. Renaming it renames it in the objectives",
                )
            with Horizontal(classes="mapline", id="ent-greet-line"):
                yield Label("greeting")
                yield Input(
                    placeholder="none",
                    id="ent-greet",
                    compact=True,
                    tooltip="what they say when a party fighter talks to them in a peaceful place (empty: they "
                    "have nothing to say)",
                )
            with Horizontal(classes="mapline", id="ent-answers-line"):
                yield Label("answers")
                yield Input(
                    placeholder="just goodbye",
                    id="ent-answers",
                    compact=True,
                    tooltip="the answers, `;` between them, `> leave` or `> fight` after one that leaves the place "
                    "or starts a fight (default: the talk ends)",
                )
            with Horizontal(classes="mapline", id="ent-side-line"):
                yield Label("side")
                yield Input(
                    placeholder="on their own",
                    id="ent-side",
                    compact=True,
                    suggester=SuggestFromList([], case_sensitive=False),
                    tooltip="the side they start on (any name); empty: the sheet's own (a creature: its pack)",
                )
            with Horizontal(classes="mapline", id="ent-label-line"):
                yield Label("label")
                yield Input(
                    placeholder="label",
                    id="ent-label",
                    compact=True,
                    tooltip="what the slot screen asks the player to fill",
                )
            with Horizontal(classes="mapline", id="ent-lethal-line"):
                yield Label("lethality")
                yield Select(
                    [(x, x) for x in R.LETHALITY],
                    prompt="the sheet's own",
                    id="ent-lethal",
                    compact=True,
                    tooltip="how far the AI takes an enemy for them (empty: the sheet's own)",
                )
            with Horizontal(classes="mapline", id="ent-attitude-line"):
                yield Label("attitude")
                yield Select(
                    [(x, x) for x in R.ATTITUDES],
                    prompt="the sheet's own",
                    id="ent-attitude",
                    compact=True,
                    tooltip="how the AI plays them: aggressive, defensive, passive, avoiding, follow (empty: the "
                    "sheet's own)",
                )
            with Horizontal(classes="mapline", id="ent-night-line"):
                yield Label("at night")
                yield Select(
                    [(x, x) for x in R.schema.NIGHT_PRESENCE],
                    prompt="present",
                    id="ent-night",
                    compact=True,
                    tooltip="where they are when a peaceful place opens at night: present, absent (gone home) or "
                    "asleep (prone; a word or a fight wakes them); ignored anywhere else",
                )
            yield Tick(
                "AI plays them",
                id="ent-auto",
                compact=True,
                tooltip="the AI plays this fighter (presets: on by default, slots: off)",
            )
            yield from rule_fields()

    def placer(self) -> ScenarioPlacer:
        """The scenario placer."""
        return self.editor.main.query_one("#placer", ScenarioPlacer)

    def scenario_map_bases(self) -> tuple:
        """Where a scenario's map is looked for (not its own folder): the editor's maps folder, then the project."""
        return R.scenario_map_bases() if self.editor.maps_root is None else (self.editor.maps_root, paths.ROOT)

    def scenario_sheet_bases(self) -> tuple:
        """... and a preset's sheet: the folder holding the editor's fighters folder, then the project."""
        return (
            R.scenario_sheet_bases()
            if self.editor.fighters_root is None
            else (Path(self.editor.fighters_root).parent, paths.ROOT)
        )

    def map_doc_at(self, p: str | Path) -> MapDoc | None:
        """The map the editor holds at file `p` (or that a move not saved yet takes from there), or None."""
        key = Path(p).resolve()
        return next((d for d in self.editor.maps if _at(d.source, key)), None)

    def sheet_owner_at(self, p: str | Path) -> Owner | None:
        """The sheet the editor holds at file `p` (or that a move not saved yet takes from there), or None."""
        key = Path(p).resolve()
        return next((o for o in self.editor.owners if o.scope == "sheet" and _at(o.source, key)), None)

    def scenario_map(self, doc: ScenarioDoc) -> MapDoc | None:
        """The editor's map a scenario names (R.resolve_scenario_path()'s order, with the editor's folders)."""
        raw = doc.data.get("map")
        return _resolve_in(doc, raw, self.scenario_map_bases, self.map_doc_at, own=False, search=self.editor.maps_root)

    def preset_owner(self, doc: ScenarioDoc, raw: object) -> Owner | None:
        """The fighter a preset's `sheet` names (the editor's), or None."""
        return _resolve_in(doc, raw, self.scenario_sheet_bases, self.sheet_owner_at, search=self.editor.fighters_root)

    @staticmethod
    def ref_to(path: Path, base: Path | None, folder: Path) -> str:
        """How a scenario writes a file: relative to `base` when it is inside it, else to the scenario's folder."""
        path = path.resolve()
        if base is not None:
            try:
                return path.relative_to(Path(base).resolve()).as_posix()
            except ValueError:
                pass
        return Path(os.path.relpath(path, folder.resolve())).as_posix()

    def map_ref(self, mdoc: MapDoc) -> str:
        """How a scenario names map `mdoc`: relative to the first of its map folders holding it, else absolute."""
        path = mdoc.source.path.resolve()
        for base in self.scenario_map_bases():  # a map is never found from the scenario's folder
            if base is not None and path.is_relative_to(Path(base).resolve()):
                return path.relative_to(Path(base).resolve()).as_posix()
        return str(path)

    def sheet_ref(self, folder: Path, o: Owner) -> str:
        """How a scenario in `folder` names the sheet of `o`."""
        base = None if self.editor.fighters_root is None else Path(self.editor.fighters_root).parent
        return self.ref_to(o.source.path, base, folder)

    def creature_templates(self) -> list:
        """Every creature template the editor holds."""
        return [o.creature for o in self.editor.owners if o.scope == "creature"]

    def entry_names(self, doc: ScenarioDoc, data: dict | None = None) -> dict:
        """A name for every entry of the scenario, as it will be in the fight.

        {sel: name}: a preset's name as it will be in the fight (a sheet's name, a creature's with its number), a
        slot's `S1`, `S2`..., a wave fighter's as it will arrive (creatures numbered after the presets and the waves
        before).
        """
        data = doc.data if data is None else data
        by_id = {t.get("id"): t for t in self.creature_templates()}
        out, n = {}, {}

        def name_of(e: dict) -> str:
            if e.get("sheet"):
                o = self.preset_owner(doc, e["sheet"])
                name = o.source.data.get("name") if o is not None else None
                return name if isinstance(name, str) and name else Path(str(e["sheet"])).stem
            cid = str(e.get("creature"))
            k = n[cid] = n.get(cid, 0) + 1
            base = (by_id.get(cid) or {}).get("name") or cid
            return f"{base} {k}"

        for i, e in enumerate(data.get("fighters") or []):
            if isinstance(e, dict):
                out[("fighters", i)] = name_of(e)
        for i, _e in enumerate(data.get("slots") or []):
            out[("slots", i)] = f"S{i + 1}"
        for wi, w in enumerate(data.get("waves") or [] if isinstance(data.get("waves"), list) else []):
            for fi, e in enumerate(w.get("fighters") or [] if isinstance(w, dict) else []):
                if isinstance(e, dict):
                    out[("wave_fighters", wi, fi)] = name_of(e)
        return out

    def lint_label(self, names: dict, data: dict, sel: tuple) -> str:
        """An entry as balance.lint_scenario() names it.

        An entry as balance.lint_scenario() names it ("Guard dog", "slot 'First in'", "iron pipe", "wave 1: Wolf
        3").
        """
        e = ScenarioDoc.entry_of(data, sel)
        if sel[0] == "slots":
            return f"slot {e.get('label')!r}"
        if sel[0] == "objects":
            return str(e.get("name"))
        if sel[0] == "wave_fighters":
            return f"wave {sel[1] + 1}: {names.get(sel, '?')}"
        return names.get(sel, "?")

    def cell_problem(self, doc: ScenarioDoc, data: dict, sel: tuple, cell: tuple[int, int]) -> str | None:
        """Why entry `sel` of `data` can't stand on `cell`, in the lint's words; None: fine.

        Why entry `sel` of `data` can't stand on `cell`, in the lint's words (off the map, a blocking cell, a
        cell another preset or slot holds; objects and wave fighters only the first two); None: fine.
        """
        grid = self.placer().grid
        if grid is None:
            return "the map can't be drawn: fix it first"
        names = self.entry_names(doc, data)
        label = self.lint_label(names, data, sel)
        me = doc.entry(sel) if sel[0] != "objects" else None
        mine = R.square(tuple(cell), self.entry_foot(me) if me else 1)  # a big fighter: every cell of its footprint
        for x in mine:
            where = R.fmt_cell(x, grid)
            if x not in grid["cells"]:
                return f"{label}: cell {where} is off the map ({grid['w']}x{grid['h']})"
            if grid["cells"][x]["blocks"]:
                return f"{label}: cell {where} blocks ({grid['cells'][x]['name']})"
        if sel[0] in ("objects", "wave_fighters"):
            return None
        for kind in ("fighters", "slots"):
            for i, e in enumerate(data.get(kind) or []):
                if (kind, i) == sel or (at := cell_of(e, grid)) is None:
                    continue
                if both := set(mine) & set(R.square(at, self.entry_foot(e))):
                    where = R.fmt_cell(min(both, key=lambda c: (c[1], c[0])), grid)
                    return f"{self.lint_label(names, data, (kind, i))} and {label} share cell {where}"
        return None

    def entry_foot(self, e: dict) -> int:
        """The side of a preset's or wave fighter's footprint (its creature's or sheet's size); 1 for anything else."""
        if not isinstance(e, dict):
            return 1
        if e.get("creature"):
            tpl = next((t for t in self.creature_templates() if t.get("id") == e["creature"]), None)
            return R.foot(tpl)
        if isinstance(e.get("sheet"), str):
            name = Path(e["sheet"]).name
            o = next((o for o in self.editor.owners if o.scope == "sheet" and o.source.path.name == name), None)
            return R.foot(o.source.data) if o is not None and isinstance(o.source.data, dict) else 1
        return 1

    def select_scenario(self, doc: ScenarioDoc) -> None:
        """Edit a scenario in the middle panel: name, tags, map, briefing, the placer and the entry list."""
        self.editor.owner = self.editor.new_owner = None
        self.editor.action, self.editor.char, self.editor.map = None, None, None
        if doc is not self.editor.scenario:
            self.editor.entry = None
            self.placer().side_colors.clear()
            self.placer().cursor = None
        self.editor.scenario = doc
        self.editor.mode, self.editor.new_kind = "scenario", "scenario"
        self.editor.main.query_one("#forms", ContentSwitcher).current = "form-scenario"
        self.editor.records.show_matchup(on=False)
        self.placer().zoning, self.placer().anchor = False, None
        self.refresh_scenario_form()
        self.editor.show_json()
        self.editor.sub_title = f"scenario: {doc.source.rel}"
        self.scenario_changed(now=True)

    def refresh_scenario_form(self) -> None:
        """Every widget of the scenario form from its data (after a load, an undo, a JSON apply...)."""
        doc, main, data = self.editor.scenario, self.editor.main, self.editor.scenario.data
        main.query_one("#scn-name", Input).value = data.get("name") if isinstance(data.get("name"), str) else ""
        tags = data.get("tags")
        main.query_one("#scn-tags", Input).value = ", ".join(map(str, tags)) if isinstance(tags, list) else ""
        brief = main.query_one("#scn-briefing", TextArea)
        text = data.get("briefing") if isinstance(data.get("briefing"), str) else ""
        if brief.text != text:
            brief.load_text(text)
        self.show_map_select()
        if self.editor.entry is not None and doc.entry(self.editor.entry) is None:
            self.editor.entry = None
        fresh = self.editor.entry is None
        if fresh:
            self.editor.entry = next(((k, 0) for k in SCENARIO_LISTS if doc.entries(k)), None)
        self.refresh_placer(refit=True)
        if fresh and (cell := self.entry_cell(self.editor.entry)) is not None:  # on the map's grid, its level too
            self.placer().cursor = cell
            self.placer().reveal(cell)
            self.placer().draw()
        self.rebuild_entries()
        self.show_entry_fields()

    def show_map_select(self) -> None:
        """The map Select: the editor's maps by name.

        The map Select: the editor's maps by name; the one the scenario names keeps its written value (so
        showing it writes nothing back); a map that isn't the editor's is listed as written.
        """
        doc = self.editor.scenario
        raw = doc.data.get("map")
        cur = self.scenario_map(doc)
        folder = doc.source.path.resolve().parent
        opts = [(m.label, raw if m is cur else self.map_ref(m)) for m in self.editor.maps]
        if isinstance(raw, str) and raw and cur is None:
            opts.append((f"{raw} (not one of the editor's maps)", raw))
        sel = self.editor.main.query_one("#scn-map", Select)
        with sel.prevent(Select.Changed):
            sel.set_options(opts)
            if isinstance(raw, str) and raw:
                sel.value = raw
            else:
                sel.clear()

    def entry_zone(self, sel: tuple | None) -> tuple | None:
        """The zone an entry marks: a slot's or a wave fighter's `zone`, a reach objective's, an `entered` trigger's."""
        e = self.editor.scenario.entry(sel) if self.editor.scenario is not None else None
        if e is None:
            return None
        grid = self.placer().grid
        if sel[0] == "waves":
            when = e.get("when") if isinstance(e.get("when"), dict) else {}
            return zone_of({"zone": when.get("entered")}, grid)
        return zone_of(e, grid)

    def entry_cell(self, sel: tuple | None) -> tuple | None:
        """The cell an entry stands on (a zone's first corner) on the placer's grid, or None (no grid: None)."""
        e = self.editor.scenario.entry(sel) if self.editor.scenario is not None else None
        if e is None or self.placer().grid is None:
            return None
        z = self.entry_zone(sel)
        return cell_of(e, self.placer().grid) or (z[:2] if z else None)

    def selected_wave(self) -> int | None:
        """The wave the selection is in (the wave itself or one of its fighters), else None."""
        if (
            self.editor.entry
            and self.editor.entry[0] in ("waves", "wave_fighters")
            and self.editor.scenario.entry(("waves", self.editor.entry[1]))
        ):
            return self.editor.entry[1]
        return None

    def refresh_placer(self, *, refit: bool = False) -> None:
        """Draw the scenario on its map.

        Draw the scenario on its map: the stand-ins (presets by name, slots S1..., fresh sheets on their cells,
        full HP and no conditions, so no fade and no marker; the selected wave's fighters on WAVE_BG), the objects,
        the slot zones (and the selected objective's or trigger's) and the selection.
        """
        doc, placer = self.editor.scenario, self.placer()
        mdoc = self.scenario_map(doc)
        grid = paint_grid(mdoc.data) if mdoc is not None else None
        raw = doc.data.get("map")
        placer.empty = (
            f"The map {mdoc.name!r} is broken: fix it in its form."
            if mdoc is not None
            else f"No map {raw!r} among the editor's maps: pick one above."
            if raw
            else "Pick a map above."
        )
        old = placer.grid
        placer.grid = grid
        placer.rows = stacked_rows(mdoc.data) if grid is not None else None
        placer.shade = set(grid["cells"]) if grid is not None else set()
        if grid is None:
            placer.stubs, placer.objects, placer.zones, placer.selected = [], [], set(), set()
            placer.waves = set()
            placer.zoning, placer.anchor = False, None
            return placer.draw()
        if placer.cursor is not None and placer.cursor not in grid["cells"]:
            placer.cursor = (min(placer.cursor[0], grid["w"] - 1), min(placer.cursor[1], grid["h"] - 1))
        names = self.entry_names(doc)
        wave = self.selected_wave()
        stubs, wave_cells = [], set()
        sels = [(k, i) for k in ("fighters", "slots") for i in range(len(doc.data.get(k) or []))]
        if wave is not None:
            sels += [("wave_fighters", wave, i) for i in range(len(doc.waves()[wave].get("fighters") or []))]
        for sel in sels:
            e = doc.entry(sel)
            cell = cell_of(e, grid) if e is not None else None
            if cell is None or cell not in grid["cells"]:
                continue
            side = e.get("side") if isinstance(e.get("side"), str) and e.get("side") else None
            n = self.entry_foot(e) if sel[0] != "slots" else 1
            stubs.append(
                R.Fighter.stub(
                    {
                        "_id": f"stub{len(stubs)}",  # a stand-in's id: the map tells them apart by it
                        "name": names.get(sel, "?"),
                        "side": side,
                        **({"size": next(k for k, v in R.FOOTPRINT.items() if v == n)} if n > 1 else {}),
                    },
                    {"hp": 1, "max_hp": 1, "conditions": {}, "position": list(cell)},
                )
            )
            if sel[0] == "wave_fighters":
                wave_cells.add(cell)
        placer.stubs, placer.waves = stubs, wave_cells
        kinds = {o["name"].lower(): o for o in self.editor.object_templates() if isinstance(o.get("name"), str)}
        placer.objects = [
            {
                "name": e.get("name"),
                "tags": (kinds.get(str(e.get("name")).lower()) or {}).get("tags", []),
                "at": list(cell_of(e, grid)),
            }
            for e in doc.entries("objects")
            if cell_of(e, grid) is not None
        ]

        def cells(z: tuple | None) -> set:
            return {c for c in rect_cells(z[:2], z[2:]) if c in grid["cells"]} if z else set()

        zones = set()
        for e in doc.entries("slots"):
            zones |= cells(zone_of(e, grid))
        zones |= cells(zone_of({"zone": doc.data.get("party_zone")}, grid))
        for t in doc.data.get("triggers") or []:
            zones |= cells(zone_of({"zone": t.get("zone") if isinstance(t, dict) else t}, grid))
        sel = self.editor.entry
        if sel is not None and sel[0] in ("objectives", "waves"):
            zones |= cells(self.entry_zone(sel))  # a reach objective's or an entered trigger's, while selected
        placer.zones = zones
        e = doc.entry(sel)
        placer.selected = (
            set()
            if e is None or (sel and sel[0] in ("objectives", "waves"))
            else {cell_of(e, grid)}
            if cell_of(e, grid) is not None
            else cells(zone_of(e, grid))
        )
        if refit or old is None or (old["w"], old["h"]) != (grid["w"], grid["h"]):
            self.fit_scenario_body()
            placer.fit()
        placer.draw()
        return None

    def fit_scenario_body(self) -> None:
        """Fit the placer to the form: the whole map beside or above the entry list when it fits.

        The placer shows the whole map whenever 2 x width by height cells fit the form: beside the entry list
        when both fit side by side, else above it (the body `stacked`, the placer as tall as the map); a map too big
        for either stays beside the list, through the window or the overview.
        """
        body, placer = self.editor.main.query_one("#scn-body"), self.placer()
        size, grid = body.content_size, placer.grid
        if not size.width or not size.height:  # not laid out yet (the form was hidden): once it is
            return self.editor.call_after_refresh(self.fit_scenario_body) if self.editor.mode == "scenario" else None
        need_w, need_h = (2 * grid["w"] + 2, grid["h"] + 2) if grid is not None else (0, 0)
        stacked = (
            grid is not None
            and need_w + ENTRIES_W > size.width
            and need_w <= size.width
            and need_h + STACK_ENTRIES <= size.height
        )
        if stacked:
            placer.styles.height = need_h
        else:
            placer.styles.height = None
        body.set_class(stacked, "stacked")
        return None

    def entry_label(self, doc: ScenarioDoc, names: dict, sel: tuple) -> str:
        """The entry list's line for entry `sel`."""
        e = doc.entry(sel)
        kind = sel[0]
        if e is None:
            return f"{KIND_WORD.get(kind, kind)}: ?"
        if kind == "objects":
            return f"Object: {e.get('name')} {where_text(e)}"
        if kind == "objectives":
            return f"Objective {sel[1] + 1}: {objective_words(e)}"
        if kind == "waves":
            return f'Wave {sel[1] + 1}: {wave_trigger(e)}  "{e.get("message", "")}"'
        return _people_label(e, kind, names, sel)

    def entry_sels(self, doc: ScenarioDoc) -> list:
        """Every entry in the entry list's order.

        Every entry in the entry list's order: presets, slots, objects, objectives, then each wave followed by
        its fighters.
        """
        out = [
            (k, i)
            for k in (*SCENARIO_LISTS, "objectives")
            for i in range(len(doc.data.get(k) or []))
            if isinstance(doc.data.get(k), list) and isinstance(doc.data[k][i], dict)
        ]
        for wi, w in enumerate(doc.data.get("waves") or [] if isinstance(doc.data.get("waves"), list) else []):
            if not isinstance(w, dict):
                continue
            out.append(("waves", wi))
            fs = w.get("fighters") if isinstance(w.get("fighters"), list) else []
            out += [("wave_fighters", wi, fi) for fi, f in enumerate(fs) if isinstance(f, dict)]
        return out

    @staticmethod
    def sel_id(sel: tuple) -> str:
        """The entry list's option id of entry `sel`."""
        return ":".join(map(str, sel))

    def rebuild_entries(self) -> None:
        """The entry list, the selected entry highlighted.

        The entry list (presets, slots, objects, objectives, waves and their fighters), the selected entry
        highlighted; with no objectives, a line says the default.
        """
        doc = self.editor.scenario
        names = self.entry_names(doc)
        ol = self.editor.main.query_one("#entries", OptionList)
        sels = self.entry_sels(doc)
        opts = [Option(self.entry_label(doc, names, s), id=self.sel_id(s)) for s in sels]
        if not doc.entries("objectives"):
            at = next((i for i, s in enumerate(sels) if s[0] in ("waves",)), len(sels))
            opts.insert(at, Option(Text(NO_OBJECTIVES, "dim italic"), disabled=True))
        ol.clear_options()
        ol.add_options(opts)
        ids = [o.id for o in opts]
        key = self.sel_id(self.editor.entry) if self.editor.entry else None
        if key in ids:
            ol.highlighted = ids.index(key)

    def entry_highlighted(self, oid: str | None) -> None:
        """An entry picked in the list: the placer's cursor goes to it and its fields show."""
        if self.editor.mode != "scenario" or self.editor.scenario is None or not oid:
            return
        kind, *rest = oid.split(":")
        sel = (kind, *map(int, rest))
        if sel == self.editor.entry or self.editor.scenario.entry(sel) is None:
            return
        self.editor.entry = sel
        placer = self.placer()
        placer.zoning, placer.anchor = False, None
        if (cell := self.entry_cell(sel)) is not None:
            placer.cursor = cell
            placer.reveal(cell)
        self.refresh_placer()
        self.show_entry_fields()

    def scenario_sides(self, data: dict | None = None) -> list:
        """The sides the scenario's presets, slots and wave fighters are on, in order (the side fields offer them)."""
        data = self.editor.scenario.data if data is None else data
        entries = [e for k in ("fighters", "slots") for e in (data.get(k) or []) if isinstance(e, dict)]
        for w in data.get("waves") or [] if isinstance(data.get("waves"), list) else []:
            entries += [f for f in (w.get("fighters") or []) if isinstance(f, dict)] if isinstance(w, dict) else []
        return list(dict.fromkeys(e["side"] for e in entries if isinstance(e.get("side"), str) and e["side"]))

    def show_entry_fields(self) -> None:
        """The entry fields for the selected entry: the lines it takes and their values."""
        main, doc = self.editor.main, self.editor.scenario
        e = doc.entry(self.editor.entry) if doc else None
        kind = self.editor.entry[0] if e is not None else None
        title = main.query_one("#entry-title", Static)
        people = kind in ("fighters", "slots", "wave_fighters")
        shown, otype, when, wkind = _entry_lines(e, kind, people=people)
        for wid, on in shown.items():
            main.query_one(f"#{wid}").display = on
        updown = kind in ("objectives", "waves")
        main.query_one("#ent-up").display = main.query_one("#ent-down").display = updown
        sides = self.scenario_sides() if doc else []
        for wid in ("ent-side", "ob-side", "wv-side", "wv-down"):
            main.query_one(f"#{wid}", Input).suggester = SuggestFromList(sides, case_sensitive=False)
        if e is None:
            title.update("No entry: f adds a fighter, s a slot, o an object, w a wave on the placer's cursor.")
            return
        names = self.entry_names(doc)
        title.update(self.entry_label(doc, names, self.editor.entry))
        if people:
            _show_people_fields(main, e, kind)
        elif kind == "objectives":
            self._show_objective_fields(main, doc, e, otype)
        elif kind == "waves":
            _show_wave_fields(main, e, when, wkind)

    def _show_objective_fields(self, main: Screen, doc: ScenarioDoc, e: dict, otype: object) -> None:
        """show_entry_fields() of an objective: its type, side, text, rounds, count and zone, then its choices."""
        if otype not in R.schema.OBJECTIVE_TYPES:
            sel = main.query_one("#ob-type", Select)
            with sel.prevent(Select.Changed):
                sel.set_options([(t, t) for t in R.schema.OBJECTIVE_TYPES] + [(f"{otype!r} (unknown)", otype)])
        _choose_entry(main, "ob-type", otype)
        _put_entry(main, "ob-side", e.get("side") if isinstance(e.get("side"), str) else "")
        _put_entry(main, "ob-text", e.get("text") if isinstance(e.get("text"), str) else "")
        _put_entry(main, "ob-rounds", e.get("rounds"))
        _put_entry(main, "ob-count", e.get("count"))
        z = zone_of(e)
        main.query_one("#ob-zone", Static).update(
            where_text({"zone": list(z)})[5:] + "  (z marks it)" if z else "none: z on the placer marks it"
        )
        self._show_objective_choices(main, doc, e)

    def _show_objective_choices(self, main: Screen, doc: ScenarioDoc, e: dict) -> None:
        """An objective's object (the common ones, plus its own) and who (the presets' ids, plus the picked ones)."""
        objs = main.query_one("#ob-object", Select)
        names_ = [o["name"] for o in self.editor.object_templates() if isinstance(o.get("name"), str)]
        own = e.get("object")
        opts = [(n, n) for n in names_] + (
            [(f"{own} (not a common object)", own)] if isinstance(own, str) and own not in names_ else []
        )
        with objs.prevent(Select.Changed):
            objs.set_options(opts)
            if isinstance(own, str):
                objs.value = own
        who = main.query_one("#ob-who", SelectionList)
        ids = [f["id"] for f in doc.entries("fighters") if isinstance(f.get("id"), str) and f["id"]]
        picked = [i for i in (e.get("who") or []) if isinstance(i, str)]
        shown = (self.editor.entry, tuple(dict.fromkeys(ids + picked)), tuple(picked))
        if shown != self.editor.who_shown:  # rebuilt only when it changes (a rebuild loses the highlight)
            self.editor.who_shown = shown
            with who.prevent(SelectionList.SelectedChanged):
                who.clear_options()
                who.add_options([(i, i, i in picked) for i in shown[1]])
        main.query_one("#ob-who-line Label", Label).update(
            "who (the presets' ids)" if ids else "who: no preset has an id yet (give one in its fields)"
        )

    def scenario_edited(self, *, entries: bool = True) -> None:
        """After a change to the scenario: unsaved unless back to what is on disk, redraw, lint."""
        doc = self.editor.scenario
        doc.source.dirty = doc.touched()
        self.editor.show_dirty()
        if doc.entry(self.editor.entry) is None:
            self.editor.entry = None
        self.refresh_placer()
        if entries:
            self.rebuild_entries()
            self.show_entry_fields()
        self.editor.show_json()
        self.scenario_changed()

    def scenario_field_changed(self, w: Input | TextArea | Select) -> None:
        """Name, tags, map and briefing; untouched values write nothing back (one undo step per change)."""
        doc = self.editor.scenario if self.editor.mode == "scenario" else None
        if doc is None:
            return
        data = doc.data
        if w.id == "scn-name":
            if w.value == data.get("name"):
                return
            doc.snapshot()
            data["name"] = w.value
        elif w.id == "scn-tags":
            new = [t.strip() for t in w.value.split(",") if t.strip()]
            old = data.get("tags")
            if new == (old if isinstance(old, list) else []):
                return
            doc.snapshot()
            data["tags"] = new
        elif w.id == "scn-briefing":
            new = w.text
            if new == (data.get("briefing") if isinstance(data.get("briefing"), str) else ""):
                return
            doc.snapshot()
            if new:
                data["briefing"] = new
            else:
                data.pop("briefing", None)
        elif w.id == "scn-map":
            if w.is_blank() or w.value == data.get("map"):
                return
            doc.snapshot()
            data["map"] = w.value
            self.placer().side_colors.clear()
            self.refresh_placer(refit=True)
        self.scenario_edited(entries=w.id == "scn-map")

    def entry_field_changed(self, w: Input | Select | Tick) -> None:
        """The selected entry's side, label, lethality, attitude, AI and a preset's id.

        The selected entry's side, label, lethality, attitude, AI and a preset's id; a value set back to its default is
        removed. A preset's id renamed is renamed in the objectives' `who` too (one undo step).
        """
        doc = self.editor.scenario if self.editor.mode == "scenario" else None
        e = doc.entry(self.editor.entry) if doc is not None else None
        kind = self.editor.entry[0] if e is not None else None
        if kind not in ("fighters", "slots", "wave_fighters"):
            return
        field_of = _entry_field(w, kind)
        if field_of is None:
            return
        key, new, default = field_of
        old = e.get(key, default)
        if new == old:
            return
        doc.snapshot()
        if new == default or new is None:
            e.pop(key, None)
        else:
            e[key] = new
        if key == "id" and isinstance(old, str) and old and new:
            for o in doc.entries("objectives"):
                if isinstance(o.get("who"), list):
                    o["who"] = [new if i == old else i for i in o["who"]]
        self.scenario_edited(entries=key in ("side", "auto", "lethality", "attitude", "id", "label"))

    def greeting_changed(self) -> None:
        """The selected preset's greeting and answers typed: its `greeting` (both empty: none; one undo step)."""
        doc = self.editor.scenario if self.editor.mode == "scenario" else None
        e = doc.entry(self.editor.entry) if doc is not None else None
        if e is None or self.editor.entry[0] != "fighters":
            return
        main = self.editor.main
        text = main.query_one("#ent-greet", Input).value
        choices = parse_answers(main.query_one("#ent-answers", Input).value)
        new = ({"text": text} | ({"choices": choices} if choices else {})) if text.strip() or choices else None
        if new == e.get("greeting"):
            return
        doc.snapshot()
        if new is None:
            e.pop("greeting", None)
        else:
            e["greeting"] = new
        self.scenario_edited(entries=False)

    def rule_field_changed(self, w: Input | Select) -> None:
        """An objective's or a wave's field (one undo step per change).

        An objective's or a wave's field (one undo step per change; a field emptied is removed, a type or
        trigger change drops what the new kind doesn't take).
        """
        doc = self.editor.scenario if self.editor.mode == "scenario" else None
        e = doc.entry(self.editor.entry) if doc is not None else None
        kind = self.editor.entry[0] if e is not None else None
        wid = w.id
        if kind == "objectives" and wid.startswith("ob-"):
            return self.objective_changed(doc, e, wid, w)
        if kind == "waves" and wid in ("wv-times", "wv-every"):
            return self._wave_repeat_changed(doc, e, wid[3:], w)
        if kind == "waves" and wid.startswith("wv-"):
            return self.wave_changed(doc, e, wid, w)
        return None

    @staticmethod
    def int_of(w: Input) -> int | None:
        """The integer in Input `w` (None when empty)."""
        text = w.value.strip()
        return int(text) if text else None  # ValueError on a half-typed "-"

    def objective_changed(self, doc: ScenarioDoc, e: dict, wid: str, w: Input | Select) -> None:
        """An objective's field changed (one undo step; a type change drops what the new type doesn't take)."""
        if wid == "ob-type":
            t = w.value
            if t == e.get("type") or t is Select.NULL:
                return None
            doc.snapshot()
            keep = {
                k: v
                for k, v in e.items()
                if k in ("type", "side", "text") or k in R.schema.OBJECTIVE_TAKES[t] or k not in R.schema.OBJECTIVE_KEYS
            }
            keep["type"] = t
            e.clear()
            e.update(keep)
            return self.scenario_edited()
        if wid == "ob-who":
            new = list(w.selected) or None
            key = "who"
        elif wid == "ob-object":
            new, key = (None if w.is_blank() else w.value), "object"
        elif wid in ("ob-rounds", "ob-count"):
            try:
                new = self.int_of(w)
            except ValueError:
                return None
            key = wid[3:]
        else:
            new, key = (w.value.strip() or None), wid[3:]
        if new == e.get(key):
            return None
        doc.snapshot()
        if new is None:
            e.pop(key, None)
        else:
            e[key] = new
        self.scenario_edited(entries=True)
        return None

    def wave_changed(self, doc: ScenarioDoc, e: dict, wid: str, w: Input | Select) -> None:
        """A wave's field changed: its message or its trigger (one undo step)."""
        when = e.get("when") if isinstance(e.get("when"), dict) else None
        if wid == "wv-message":
            new = w.value
            if new == e.get("message"):
                return None
            doc.snapshot()
            e["message"] = new
            return self.scenario_edited()
        if wid == "wv-when":
            return self._wave_when_changed(doc, e, when, w)
        key = {"wv-round": "round", "wv-side": "side", "wv-down": "down", "wv-count": "count"}[wid]
        if key in ("round", "count"):
            try:
                new = self.int_of(w)
            except ValueError:
                return None
        else:
            new = w.value.strip() or None
        if when is None:
            when = {}
        if new == when.get(key):
            return None
        doc.snapshot()
        if new is None:
            when.pop(key, None)
        else:
            when[key] = new
        e["when"] = when
        self.scenario_edited()
        return None

    def _wave_repeat_changed(self, doc: ScenarioDoc, e: dict, key: str, w: Input) -> None:
        """A wave's `times` or `every` changed (one undo step; empty: the key goes)."""
        try:
            new = self.int_of(w)
        except ValueError:
            return None
        if new == e.get(key):
            return None
        doc.snapshot()
        if new is None:
            e.pop(key, None)
        else:
            e[key] = new
        return self.scenario_edited()

    def _wave_when_changed(self, doc: ScenarioDoc, e: dict, when: dict, w: Select) -> None:
        """A wave's trigger kind changed: a fresh trigger of that kind (round 1, the cursor's cell, or a side down)."""
        k = w.value
        cur = next((x for x in WHEN_KINDS if (when or {}).get(x) is not None), None)
        if k == cur or k is Select.NULL:
            return None
        doc.snapshot()
        side = next(iter(self.scenario_sides()), "players")
        cell = self.placer().cursor or (0, 0)
        e["when"] = (
            {"round": 1}
            if k == "round"
            else {"entered": self.placer().written_zone(cell, cell), "side": side}
            if k == "entered"
            else {"down": side, "count": 1}
        )
        return self.scenario_edited()

    def scenario_add(self, kind: str) -> None:
        """`f` / `s` / `o` on the placer: a preset, a slot or an object on the cursor's cell.

        f / s / o on the placer: a preset (picked; with a wave selected, a fighter of that wave), a slot or an
        object (picked) on the cursor's cell.
        """
        doc, cell = self.editor.scenario, self.placer().cursor
        if self.editor.mode != "scenario" or doc is None or cell is None:
            return None
        folder = doc.source.path.resolve().parent
        if kind == "slots":
            labels = {e.get("label") for e in doc.entries("slots")}
            n = len(doc.entries("slots")) + 1
            while f"Slot {n}" in labels:
                n += 1
            e = {"label": f"Slot {n}"}
            cur = doc.entry(self.editor.entry)
            if (
                self.editor.entry
                and self.editor.entry[0] == "slots"
                and isinstance(cur.get("side"), str)
                and cur["side"]
            ):
                e["side"] = cur["side"]
            e["at"] = self.placer().written(cell)
            return self.add_entry("slots", e)
        if kind == "objects":
            opts = [
                (o["name"], f"object:{o['name']}")
                for o in self.editor.object_templates()
                if isinstance(o.get("name"), str)
            ]

            def got_object(oid: str | None) -> None:
                if oid:
                    self.add_entry("objects", {"name": oid.partition(":")[2], "at": self.placer().written(cell)})

            return self.editor.push_screen(ObjectPickScreen(opts), got_object)
        opts = [(f"fighter: {o.label}", f"sheet:{o.source.path}") for o in self.editor.sheet_owners()]
        opts += [
            (f"creature: {o.creature.get('id')} ({o.label})", f"creature:{o.creature.get('id')}")
            for o in self.editor.creature_owners()
        ]
        wave = self.selected_wave()

        def got_preset(oid: str | None) -> None:
            if not oid:
                return None
            what, _, rest = oid.partition(":")
            if what == "creature":
                e = {"creature": rest, "at": self.placer().written(cell)}
            else:
                o = self.sheet_owner_at(rest)
                if o is None:
                    return None
                e = {"sheet": self.sheet_ref(folder, o), "at": self.placer().written(cell)}
            if wave is not None:
                return self.add_wave_fighter(wave, e)
            self.add_entry("fighters", e)
            return None

        self.editor.push_screen(PresetPickScreen(opts), got_preset)
        return None

    def add_entry(self, kind: str, e: dict) -> None:
        """Add entry `e` to list `kind` of the open scenario and select it (one undo step)."""
        doc = self.editor.scenario
        if self.editor.mode != "scenario" or doc is None:
            return None
        trial = copy.deepcopy(doc.data)
        if not isinstance(trial.get(kind), list):
            trial[kind] = []
        trial[kind].append(e)
        sel = (kind, len(trial[kind]) - 1)
        if "at" in e and (why := self.cell_problem(doc, trial, sel, tuple(e["at"]))):
            return self.editor.notify(why, severity="error")
        doc.snapshot()
        if not isinstance(doc.data.get(kind), list):
            doc.data[kind] = []
        doc.data[kind].append(e)
        self.editor.entry = sel
        self.scenario_edited()
        return None

    def add_wave_fighter(self, wave: int, e: dict) -> None:
        """`f` with a wave selected: a fighter of that wave on the cursor's cell.

        f with a wave selected: a fighter of that wave on the cursor's cell (off the map or a blocking cell is
        refused; they arrive later, so a taken cell isn't).
        """
        doc = self.editor.scenario
        trial = copy.deepcopy(doc.data)
        w = trial["waves"][wave]
        if not isinstance(w.get("fighters"), list):
            w["fighters"] = []
        w["fighters"].append(e)
        sel = ("wave_fighters", wave, len(w["fighters"]) - 1)
        if why := self.cell_problem(doc, trial, sel, cell_of(e, self.placer().grid)):
            return self.editor.notify(why, severity="error")
        doc.snapshot()
        live = doc.data["waves"][wave]
        if not isinstance(live.get("fighters"), list):
            live["fighters"] = []
        live["fighters"].append(e)
        self.editor.entry = sel
        self.scenario_edited()
        return None

    def add_objective(self) -> None:
        """+ objective: last side standing for the first side the scenario has (players when it has none)."""
        doc = self.editor.scenario if self.editor.mode == "scenario" else None
        if doc is None:
            return
        side = next(iter(self.scenario_sides()), "players")
        self.add_entry("objectives", {"type": "last_side", "side": side})

    def add_wave(self) -> None:
        """`w` on the placer (or + wave): a wave at round 1 with nobody yet and a message to write.

        w on the placer (or + wave): a wave at round 1 with nobody yet and a message to write (the lint asks for
        both until they are there).
        """
        doc = self.editor.scenario if self.editor.mode == "scenario" else None
        if doc is None:
            return
        n = len(doc.waves()) + 1
        self.add_entry(
            "waves",
            {"when": {"round": 1}, "message": f"Write what the narrator says when wave {n} arrives.", "fighters": []},
        )

    def move_entry(self, step: int) -> None:
        """↑ / ↓: the selected objective (the first met wins) or wave one place up or down."""
        doc, sel = self.editor.scenario, self.editor.entry
        if self.editor.mode != "scenario" or doc is None or not sel or sel[0] not in ("objectives", "waves"):
            return self.editor.notify("Select an objective or a wave to move it", severity="warning")
        lst, i = doc.data[sel[0]], sel[1]
        j = i + step
        if not 0 <= j < len(lst):
            return None
        doc.snapshot()
        lst[i], lst[j] = lst[j], lst[i]
        self.editor.entry = (sel[0], j)
        self.scenario_edited()
        return None

    def scenario_pick(self, cell: tuple[int, int]) -> None:
        """Enter or a click on the placer: a zone's corner while marking one, else the selected entry moves there."""
        doc, placer = self.editor.scenario, self.placer()
        if self.editor.mode != "scenario" or doc is None:
            return None
        if placer.zoning:
            return self._zone_corner(placer, cell)
        e = doc.entry(self.editor.entry)
        if e is None or self.editor.entry[0] in ("objectives", "waves"):
            return self.editor.notify(
                "Select a fighter, a slot or an object first (or add one: f, s, o)", severity="warning"
            )
        if cell_of(e, placer.grid) == cell:
            return None
        if why := self.cell_problem(doc, doc.data, self.editor.entry, cell):
            return self.editor.notify(why, severity="error")
        doc.snapshot()
        e.pop("zone", None)
        e["at"] = placer.written(cell)
        self.scenario_edited()
        return None

    def _zone_corner(self, placer: ScenarioPlacer, cell: tuple[int, int]) -> None:
        """scenario_pick() while marking a zone: the first corner, or the second (the zone is applied)."""
        if placer.anchor is None:
            placer.anchor = cell
            return placer.draw()
        return self.apply_zone(placer.anchor, cell)

    def selected_slot(self) -> dict | None:
        """The selected slot, or None."""
        if self.editor.scenario is None or not self.editor.entry or self.editor.entry[0] != "slots":
            return None
        return self.editor.scenario.entry(self.editor.entry)

    def scenario_zone(self) -> None:
        """`z`: mark the zone of the selected entry (Enter on two opposite corners).

        z: mark the zone of the selected slot (its side's slots all take it), reach objective, wave trigger
        (`entered`) or wave fighter: Enter on two opposite corners.
        """
        doc, sel = self.editor.scenario, self.editor.entry
        e = doc.entry(sel) if doc is not None else None
        if e is None or sel[0] == "objects" or sel[0] == "fighters":
            return self.editor.notify(
                "Select a slot, an objective, a wave or a wave's fighter to mark its zone", severity="warning"
            )
        if sel[0] == "slots" and not (isinstance(e.get("side"), str) and e["side"]):
            return self.editor.notify(f"slot {e.get('label')!r}: a zone needs a side", severity="error")
        if sel[0] == "objectives" and "zone" not in R.schema.OBJECTIVE_TAKES.get(e.get("type"), ()):
            return self.editor.notify(f"objectives: {e.get('type')} takes no zone (reach does)", severity="warning")
        placer = self.placer()
        placer.zoning, placer.anchor = True, None
        placer.draw()
        return None

    def scenario_party_zone(self) -> None:
        """`y`: mark the scenario's party_zone (Enter on two opposite corners)."""
        if self.editor.scenario is None:
            return
        placer = self.placer()
        placer.zoning, placer.anchor, placer.party = True, None, True
        placer.draw()

    def scenario_trigger_zone(self) -> None:
        """`x`: mark a new trigger zone (Enter on two opposite corners)."""
        if self.editor.scenario is None:
            return
        placer = self.placer()
        placer.zoning, placer.anchor, placer.trigger = True, None, True
        placer.draw()

    def scenario_clear_triggers(self) -> None:
        """`X`: the trigger zones removed."""
        doc = self.editor.scenario
        if doc is None or "triggers" not in doc.data:
            return
        doc.snapshot()
        doc.data.pop("triggers")
        self.scenario_edited()

    def scenario_clear_party_zone(self) -> None:
        """`Y`: the party_zone key removed."""
        doc = self.editor.scenario
        if doc is None or "party_zone" not in doc.data:
            return
        doc.snapshot()
        doc.data.pop("party_zone")
        self.scenario_edited()

    def apply_zone(self, a: tuple[int, int], b: tuple[int, int]) -> None:
        """The zone with corners `a` and `b` for the selected entry (a slot's side takes it on every slot).

        While marking the party zone (`y`): the scenario's `party_zone`.
        """
        placer, doc, sel = self.placer(), self.editor.scenario, self.editor.entry
        placer.zoning, placer.anchor = False, None
        if placer.trigger:
            placer.trigger = False
            if doc is not None:
                doc.snapshot()
                doc.data.setdefault("triggers", []).append(list(placer.written_zone(a, b)))
                self.scenario_edited()
            return placer.draw()
        if placer.party:
            placer.party = False
            if doc is not None:
                doc.snapshot()
                doc.data["party_zone"] = list(placer.written_zone(a, b))
                self.scenario_edited()
            return placer.draw()
        e = doc.entry(sel) if doc is not None else None
        if e is None:
            return placer.draw()
        rect = placer.written_zone(a, b)
        doc.snapshot()
        if sel[0] == "slots":
            for s in doc.entries("slots"):
                if s.get("side") == e["side"]:
                    s.pop("at", None)
                    s["zone"] = list(rect)
        elif sel[0] == "waves":
            when = e.get("when") if isinstance(e.get("when"), dict) else {}
            side = (
                when.get("side") if isinstance(when.get("side"), str) else next(iter(self.scenario_sides()), "players")
            )
            e["when"] = {"entered": list(rect), "side": side}
        else:  # a reach objective, a wave fighter
            e.pop("at", None)
            e["zone"] = list(rect)
        if doc.data == doc.undo[-1]:
            doc.undo.pop()
        self.scenario_edited()
        return None

    def scenario_escape(self) -> None:
        """Esc on the placer: stop marking a zone."""
        placer = self.placer()
        if placer.zoning:
            placer.zoning, placer.anchor, placer.party = False, None, False
            placer.draw()

    def scenario_clear_slot(self) -> None:
        """`c`: the selected slot or wave fighter loses its cell and zone.

        c: the selected slot or wave fighter loses its cell and zone (the fight places a slot like anyone without
        a cell; a wave fighter arrives by an exit).
        """
        sel = self.editor.entry
        e = self.editor.scenario.entry(sel) if self.editor.scenario is not None else None
        if e is None or sel[0] not in ("slots", "wave_fighters"):
            return self.editor.notify(
                "Select a slot or a wave's fighter to clear its cell and zone", severity="warning"
            )
        if "at" not in e and "zone" not in e:
            return None
        self.editor.scenario.snapshot()
        e.pop("at", None)
        e.pop("zone", None)
        self.scenario_edited()
        return None

    def scenario_remove(self) -> None:
        """Delete on the placer (or x): the selected entry goes (the next one in its list is selected)."""
        doc = self.editor.scenario
        if self.editor.mode != "scenario" or doc is None or doc.entry(self.editor.entry) is None:
            return
        lst = doc.entry_list(self.editor.entry)
        i = self.editor.entry[-1]
        doc.snapshot()
        del lst[i]
        n = len(lst)
        self.editor.entry = (
            (*self.editor.entry[:-1], min(i, n - 1))
            if n
            else (("waves", self.editor.entry[1]) if self.editor.entry[0] == "wave_fighters" else None)
        )
        self.scenario_edited()

    def action_scenario_undo(self) -> None:
        """ctrl+z on a scenario: undo."""
        if self.editor.mode != "scenario":
            return None
        if not self.editor.scenario.step_back():
            return self.editor.notify("Nothing to undo")
        self.after_scenario_step()
        return None

    def action_scenario_redo(self) -> None:
        """ctrl+y on a scenario: redo."""
        if self.editor.mode != "scenario":
            return None
        if not self.editor.scenario.step_forward():
            return self.editor.notify("Nothing to redo")
        self.after_scenario_step()
        return None

    def after_scenario_step(self) -> None:
        """After an undo or redo: unsaved state, form, JSON and lint follow."""
        doc = self.editor.scenario
        doc.source.dirty = doc.touched()
        self.editor.show_dirty()
        doc.node.set_label(("* " if doc.source.dirty else "") + doc.label)
        self.placer().zoning = False
        self.refresh_scenario_form()
        self.editor.show_json()
        self.scenario_changed()

    def scenario_problems(self, doc: ScenarioDoc) -> tuple[list, list]:
        """balance.lint_scenario() on what the editor holds (unsaved edits too).

        balance.lint_scenario() on what the editor holds: its maps, sheets and creatures (unsaved edits too) and
        the common objects; files the editor doesn't hold are read from disk.
        """
        gone = self.trashed_paths()  # deleted, still on disk until ctrl+s: as if gone

        def grid_for(p: str | Path) -> dict | None:
            d = self.map_doc_at(p)
            if d is None and Path(p).resolve() in gone:
                return None
            return d.data if d is not None else B.read_map_file(Path(p))

        def sheet_for(p: str | Path) -> dict | None:
            o = self.sheet_owner_at(p)
            if o is None and Path(p).resolve() in gone:
                return None
            if o is None:
                return B.read_sheet_file(Path(p))
            if err := R.schema.load_error(o.source.data):
                raise SystemExit(err)
            return o.source.data

        return B.lint_scenario(
            doc.data,
            doc.source.path,
            grid_for=grid_for,
            sheet_for=sheet_for,
            creatures=self.creature_templates(),
            objects=self.editor.object_templates(),
            map_bases=self.scenario_map_bases(),
            sheet_bases=self.scenario_sheet_bases(),
            map_root=self.editor.maps_root,
            sheet_root=self.editor.fighters_root,
        )

    def scenario_changed(self, *, now: bool = False) -> None:
        """Lint the open scenario into #problems (debounced 0.2 s after an edit) and show its summary; rate it again."""
        self.rating.schedule()
        return self.editor.debounce("_scenario_timer", self.show_scenario_problems, now=now)

    def show_scenario_problems(self) -> None:
        """Lint the open scenario into #problems and show its summary."""
        self.editor.show_problems("scenario", self.editor.scenario, self.scenario_problems, self.show_scenario_summary)

    def show_scenario_summary(self) -> None:
        """The map, who is in it by side (presets and slots), each zone's free cells against its slots, the objects."""
        if self.editor.mode != "scenario" or (box := self.editor.stats_box()) is None:
            return
        doc = self.editor.scenario
        t = Text()
        t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
        mdoc, grid = self.scenario_map(doc), self.placer().grid
        t.append("Map ", "bold")
        if mdoc is None:
            t.append(f"{doc.data.get('map')!r} isn't one of the editor's maps\n", "yellow")
        else:
            size = f"{grid['w']}x{grid['h']}" if grid is not None else "broken"
            t.append(f"{mdoc.name}  {size}  ").append(f"{mdoc.source.rel}\n", "dim")
        names = self.entry_names(doc)
        _summary_who(t, doc, names)
        _summary_zones(t, doc, names, grid)
        pz = doc.data.get("party_zone")
        t.append("\nParty zone ", "bold").append(
            where_text({"zone": pz})[5:] if isinstance(pz, list) else "none", "" if pz else "dim"
        )
        t.append("  (random encounters place the party here: y marks it, Y clears it)\n", "dim")
        trig = [x.get("zone") if isinstance(x, dict) else x for x in doc.data.get("triggers") or []]
        t.append("Trigger zones ", "bold").append(
            ", ".join(where_text({"zone": z})[5:] for z in trig if isinstance(z, list)) or "none", "" if trig else "dim"
        )
        t.append("  (a peaceful place's fight starts there: x marks one, X clears them)\n", "dim")
        objs = doc.entries("objects")
        t.append("\nObjects ", "bold").append(", ".join(f"{e.get('name')} {where_text(e)}" for e in objs) or "none")
        t.append("\n\nObjectives", "bold").append("  (in the entry list: + objective)\n", "dim")
        for line in objective_lines(doc.data):
            t.append(f"  {line}\n")
        t.append("\nWaves", "bold").append("  (in the entry list: w or + wave)\n", "dim")
        for line in wave_lines(doc.data):
            t.append(f"  {line}\n")
        t.append(
            "\nPresets and sheets are referred to by file and creature id: renaming one keeps the scenario working.",
            "dim",
        )
        self.rating.render(t)
        box.update(t)

    def show_scenario_status(self) -> None:
        """The line above the placer: the cursor's cell and what is there, or the zone being marked."""
        if self.editor.mode != "scenario":
            return
        try:
            line = self.editor.main.query_one("#scn-status", Static)
        except NoMatches:
            return
        p = self.placer()
        t = Text()
        if p.level is not None:
            t.append(f"{R.level_name(p.level, p.grid)} ", "bold").append("(< > levels)   ", "dim")
        if p.grid is not None and p.cursor is not None and p.cursor in p.grid["cells"]:
            t.append(f"{R.fmt_cell(p.cursor, p.grid)} ", "bold").append(f"{p.grid['cells'][p.cursor]['name']}   ")
        if p.zoning:
            t.append(
                f"zone from {R.fmt_cell(p.anchor, p.grid)}: Enter on the opposite corner"
                if p.anchor is not None
                else "zone: Enter on a corner",
                "cyan",
            ).append(", Esc cancels", "cyan")
        else:
            unplaced = [
                n
                for sel, n in self.entry_names(self.editor.scenario).items()
                if sel[0] == "slots"
                and cell_of(self.editor.scenario.data["slots"][sel[1]]) is None
                and zone_of(self.editor.scenario.data["slots"][sel[1]]) is None
            ]
            if unplaced:
                t.append(f"no cell: {', '.join(unplaced)}   ", "yellow")
            t.append("f fighter, s slot, o object, w wave, Enter move, z zone, c clear, Del remove", "dim")
        line.update(t)

    def scenario_name_taken(self, name: str, doc: ScenarioDoc | None = None) -> bool:
        """Whether another scenario than `doc` has `name` (case-insensitive)."""
        return any(d is not doc and d.name.lower() == name.lower() for d in self.editor.scenarios)

    def check_new_scenario(self, name: str) -> str | None:
        """Why a new scenario's name won't do, or None."""
        if not name:
            return "A scenario needs a name."
        if self.scenario_name_taken(name):
            return f"Another scenario is named {name!r}."
        if self.editor.scenarios_root is None:
            return "No scenarios folder (--scenarios)."
        return None

    def new_scenario(self) -> None:
        """New scenario: ask its name and map, then add it."""
        opts = [(m.label, str(i)) for i, m in enumerate(self.editor.maps)]
        if not opts:
            return self.editor.notify("No map to set a scenario on (--maps)", severity="error")

        def done(r: dict | None) -> None:
            if r:
                path = self.editor.folders.new_path("scenario")  # in the folder highlighted
                data = {
                    "name": r["name"],
                    "map": self.map_ref(self.editor.maps[int(r["map"])]),
                    "tags": [],
                    "fighters": [],
                    "objects": [],
                    "slots": [],
                }
                self.add_scenario(data, path)

        self.editor.push_screen(NewScenarioScreen(self.check_new_scenario, opts), done)
        return None

    def copy_scenario(self) -> None:
        """The open scenario as "<name> copy", in a new file next to it; written on save."""
        src = self.editor.scenario
        if self.editor.scenarios_root is None:
            return self.editor.notify("No scenarios folder (--scenarios)", severity="error")
        self.editor.copy_doc(src, self.scenario_name_taken, self.add_scenario)
        return None

    def add_scenario(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new scenario in the tree, unsaved (its file is written on ctrl+s), and open it."""
        self.editor.add_doc(
            "scenario",
            data,
            path,
            like=like,
            root=self.editor.scenarios_root,
            make=ScenarioDoc,
            docs=self.editor.scenarios,
            select=self.select_scenario,
        )

    def apply_scenario_json(self) -> None:
        """Apply the JSON tab to the open scenario (one undo step)."""
        if (new := self.editor.json_object("a scenario")) is None:
            return None
        doc = self.editor.scenario
        if new == doc.data:
            return self.editor.notify("JSON applied (no change)")
        doc.snapshot()
        doc.data.clear()
        doc.data.update(new)
        doc.source.dirty = doc.touched()
        self.editor.show_dirty()
        self.select_scenario(doc)
        self.editor.notify("JSON applied")
        return None

    def trashed_paths(self) -> set:
        """The resolved paths of the deleted whole-file records: the scenario lint takes them as gone."""
        return {r.source.path.resolve() for r in self.editor.trash if whole_file(r)}

    def delete_scenario(self) -> None:
        """Delete the open scenario, once confirmed."""
        doc = self.editor.scenario if self.editor.mode == "scenario" else None
        if doc is None:
            return self.editor.notify("Open a scenario to delete it", severity="warning")
        self.editor.confirm_delete(
            f"Delete the scenario {doc.name!r} ({doc.source.rel})? Saved fights keep their own objectives and waves.",
            lambda: self.editor.drop_doc(doc, self.editor.scenarios),
        )
        return None
