"""The world form on the editor presenter (`web-editor-scenarios`): the world, its maps on the placer, its people.

`WorldArea` is the Textual `WorldForm` (with its `WorldPlacer`, `GroupFields`, `NpcSection` and `ArcSection`) as an
area of the editor presenter (`fights.present.editor.area`): it builds the Form tab's world form under `form-world`
with the widget ids the Textual form had (a road end's fields `wd-endzone-0`, a step's place `wd-arcplace-<id>`)
and answers their events. It holds the map shown (`at_map`), the selection on the placer (`(kind, key...)` by ids:
`("entry", id)`, `("road", id, end)`, `("group", id)`, `("place", id)`, `("map", id)`), what p / m / r / g / z is
making while its zone and pickers are under way (`making`, then the pickers in turn and one edit at the end), the
zone being marked (`marking`), the NPC and the arc shown, and what `--open` showed (`opened`). The placer is a
`kit.Map` over its MapState (`wd-placer`, on the presenter's `maps`), its keys `world_placer.PLACER_BINDINGS`, a drag
marking a zone while one is being marked; its body beside or above the list from `Sized` (`fit_body()`'s rule).
Every edit is one undo step of the world; the JSON, the checks and the summary follow. The words, the lookups, the
lint and the summary are `fights.present.editor.worlds`'; the map picker is `mappick.MapPickPresenter`.
"""

from __future__ import annotations

import copy
import dataclasses
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import filenames as FN
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present import map as PM
from fights.present.editor import arcs as AR
from fights.present.editor import forms as FM
from fights.present.editor import groups as GR
from fights.present.editor import layers as LY
from fights.present.editor import npcs as NP
from fights.present.editor import records as PR
from fights.present.editor import world_placer as WP
from fights.present.editor import worlds as WM
from fights.present.editor.area import FormArea
from fights.present.editor.dialogs import Ask
from fights.present.editor.docs import Source, WorldDoc, slug
from fights.present.editor.maps import paint_grid, stacked_rows
from fights.present.editor.mappick import MapPickPresenter, Mark, marks_at, sorted_zone
from fights.present.editor.pick import PickPresenter
from fights.present.map.view import map_component
from fights.present.presenter import INFO, WARNING

if TYPE_CHECKING:
    from collections.abc import Callable

FORM_ID = "form-world"
PLACER = WP.PLACER
MAP_PANEL = KY.Panel("painter|placer|wd-placer", "Map", "M")

# EditorApp.CSS (the world form's rules and the `.tnline` / `.tnhead` / `.cp*` ones it shares), as the styles
FORM_STYLE = {"padding": "0 1", "scrollbar-size-vertical": "2"}
LINE = {"height": "1", "margin": "0 0 1 0"}  # .tnline
LABEL = {"width": "14"}  # .tnline Label
FIELD = {"width": "1fr"}  # .tnline Input, .tnline Select
HEAD = {"text-style": "bold", "margin": "1 0 0 0"}  # .tnhead
SUBHEAD = {"color": "$text-muted", "margin": "1 0 0 0"}  # .cphead
BAR = {"height": "1"}  # .cpbar
BAR_BUTTON = {"margin": "0 1 0 0", "min-width": "4"}  # .cpbar Button
BAR_SELECT = {"width": "32", "margin": "0 1 0 0"}  # .cpbar Select
ROW = {"height": "1", "layout": "grid", "grid-gutter": "0 1"}  # .cprow (a road end's: no grid-size of its own)
ROW_BUTTON = {"min-width": "3"}  # .cprow Button
ROW_FIELD = {"width": "100%"}  # .cprow Input, .cprow Select
AUTO = {"height": "auto"}  # #wd-mapbox, #wd-details, #wd-entrybox, ... #wd-ends
HINT = {"height": "auto", "color": "$text-muted"}  # #wd-hint
BODY = {"height": "auto"}  # #wd-body
STACKED = {"height": "auto", "layout": "vertical"}  # #wd-body.stacked
PLACER_STYLE = {"width": "1fr", "height": "12", "border": "round $primary"}  # #wd-placer
PLACER_FOCUS = {"border": "round $accent"}  # #wd-placer:focus
COLUMN = {"width": "1fr", "height": "auto", "padding": "0 0 0 1"}  # #wd-column
COLUMN_STACKED = {"width": "1fr", "height": "auto", "padding": "0"}  # #wd-body.stacked #wd-column
THINGS = {"height": "auto", "max-height": "12", "border": "round $secondary"}  # #wd-things
UNHEAD = {"color": "$text-muted"}  # #wd-unhead
UNPLACED = {"height": "auto", "max-height": "6"}  # #wd-unplaced
NOTE = {"height": "auto", "margin": "1 0 0 0"}  # #wd-keys, #wd-mapnote, #wd-eto
PREMOVE = {"margin": "1 0 0 0"}  # #wd-premove
TICK = {"background": "transparent"}  # Tick
HIDE = {"display": "none"}

WORLD_LINES = (
    ("wd-name", "name", "The world's name"),
    ("wd-briefing", "briefing", "What the world is about (the start menu and the world screen)"),
    ("wd-size", "party size", "How many fighters the player picks at the start (1 to 6)"),
)
MAP_LINES = (
    ("wd-mid", "id", "The map's id (snake_case, unique among the world's ids; renamed where it is used)"),
    ("wd-turn", "turn", "Half-days one move turn takes on this map (14: a week, 1: half a day)"),
    ("wd-sight", "sight", "Cells the party sees around it (blank: 2)"),
    ("wd-nsight", "night sight", "Cells seen at night on a half-day map (blank: half the sight, at least 1)"),
)
PLACE_LINES = (
    ("wd-pid", "id", "The place's id (snake_case; renamed in its entry, the NPCs' homes and the arcs)"),
    ("wd-pname", "name", "The place's name"),
    ("wd-side", "side", "The party's side in the scenario (blank: its first slot's)"),
    ("wd-pbrief", "briefing", "What the fight screen says before the fight"),
    ("wd-win", "win text", "What the history says when the party wins"),
    ("wd-lose", "lose text", "What the history says when the party loses"),
    ("wd-done", "done text", "What entering it again says once it is done"),
)
ROAD_LINES = (
    ("wd-rid", "id", "The road's id (snake_case, unique among the world's ids)"),
    ("wd-rname", "name", "The road's name, as the world screen shows it"),
    ("wd-rturn", "turn", "Half-days the crossing takes (blank: 0, a seam between neighbour maps)"),
    ("wd-rrisk", "risk", "A long crossing's chance of an encounter, a digit 0 to 9 (blank: 0)"),
    ("wd-rtable", "encounters", "Scenario x2 night; Other scenario (blank: the destination map's table)"),
)
GROUP_LINES = (
    ("wd-gid", "id", "The group's id (snake_case, unique among the world's ids); tokens <id>, <id>_2"),
    ("wd-gname", "name", 'The group\'s name, as the world screen says it ("the wolves")'),
    ("wd-gcount", "count", "How many tokens (blank: 1)"),
    ("wd-gpace", "pace", "Cells a token goes in one map turn, in step costs (blank: 2)"),
    ("wd-gsight", "sight", "How far a token sees the party (blank: the map's sight)"),
    ("wd-grespawn", "respawn", "Days before a beaten token comes back (blank: never)"),
)
NPC_LINES = (
    ("wd-nid", "id", "The NPC's id (snake_case, unique among the NPCs)"),
    ("wd-nname", "name", "The NPC's name, as the fight screen shows it"),
    ("wd-nsheet", "sheet", "A sheet (a path, like a roster's), or blank and a creature"),
    ("wd-ncreature", "creature", "A common creature's id, or blank and a sheet"),
    ("wd-nplace", "home place", "The place the NPC lives in"),
    ("wd-npreset", "home preset", "The preset of its scenario the NPC stands in for (or a cell and side)"),
    ("wd-nat", "home cell", "x,y: the NPC's own cell (with a side, and no preset)"),
    ("wd-nside", "home side", "The NPC's side on its own cell"),
)
NPC_CHOICES = (("wd-nattitude", "attitude"), ("wd-npronoun", "pronoun"), ("wd-nnight", "at night"))
SHOP_LINES = (
    ("wd-smarkup", "markup", "Sells at value times this, rounded up (at least 1; blank: 1.5)"),
    ("wd-sdiscount", "discount", "Buys at value times this, rounded down (0 to 1; blank: 0.5)"),
    ("wd-smoney", "money", "The shop's money, back to this every new day"),
    ("wd-sdc", "haggle dc", "What a haggle (d10 + WIT) must reach (blank: 8)"),
    ("wd-sstock", "stock", "painkillers x2; hip flask x3 daily (daily: refilled every new day)"),
)
BUTTONS = {  # a button's id -> the area's method
    "wd-radd": "add_roster",
    "wd-rremove": "remove_roster",
    "wd-madd": "add_map",
    "wd-mremove": "remove_map",
    "wd-mapfile": "pick_map",
    "wd-premove": "remove_place",
    "wd-scenario": "pick_scenario",
    "wd-pickat": "pick_start",
    "wd-pickezone": "pick_entry_zone",
    "wd-pickearrive": "pick_entry_arrive",
    "wd-nadd": "add_npc",
    "wd-nremove": "remove_npc",
    "wd-noshop": "no_shop",
    "wd-aadd": "add_arc",
    "wd-aremove": "remove_arc",
    **GR.GROUP_BUTTONS,
}
WORLD_FIELDS = ("wd-name", "wd-briefing", "wd-size", "wd-at")  # what a new selection or map leaves as typed
END_PREFIXES = ("wd-endmap-", "wd-endzone-", "wd-endarrive-", "wd-pickendzone-", "wd-pickendarrive-")
ARC_PLACE = "wd-arcplace-"


class MapFilePickPresenter(PickPresenter):
    """An overworld map's file (MapFilePickScreen): the editor's maps, the ones with levels or lint errors dimmed."""

    TITLE_TEXT = WM.MAP_FILE_PICK


class FarMapPickPresenter(PickPresenter):
    """A road's far end (FarMapPickScreen): the world's other maps, the ones without a map file dimmed."""

    TITLE_TEXT = WM.FAR_MAP_PICK


def scenario_picker(rows: list) -> PickPresenter:
    """The step scenario picker (the campaign form's StepScenarioPickScreen) over `rows`."""
    from fights.present.editor.cpform import StepScenarioPickPresenter  # noqa: PLC0415  the campaign form's kind

    return StepScenarioPickPresenter(rows)


def person_picker(rows: list) -> PickPresenter:
    """The participant picker (the tournament form's ParticipantPickScreen) over `rows`."""
    from fights.present.editor.tnform import ParticipantPickPresenter  # noqa: PLC0415  the tournament form's kind

    return ParticipantPickPresenter(rows)


class WorldArea(FormArea):
    """The world form of the editor presenter (see the module's docstring)."""

    KIND = "world"
    PREFIX = "wd_"

    def __init__(self, ed: object) -> None:
        """The area of `ed`: no map shown yet, nothing selected, the placer's state on the presenter."""
        super().__init__(ed)  # type: ignore[arg-type]
        self.at_map = 0
        self.selection: tuple | None = None
        self.making: str | None = None
        self.marking: str | None = None  # what a zone is being marked for (the hint says it), or None
        self.opened: tuple[str, str] | None = None  # what editor --open showed: (place | entry | npc, its id)
        self.at_npc = 0
        self.at_arc = 0
        self.marks: list[Mark] = []
        self.start: tuple[int, int] | None = None
        self.selected: int | None = None  # the index of the selected mark
        self.rows: list = []
        self.empty = WM.NO_FILE
        self.shown_map: object = None  # the grid the placer was last filled with (a new one is refitted)
        state = ed.add_map(PLACER, PM.MapState())  # type: ignore[attr-defined]
        state.fitted = True
        state.keep_cursor = True
        state.redraw = ed.touch  # type: ignore[attr-defined]

    # ------------------------------------------------------------------ the parts

    @property
    def placer(self) -> PM.MapState:
        """The placer's state."""
        return self.ed.maps[PLACER]

    @property
    def data(self) -> dict:
        """The open world's record."""
        doc = self.doc
        return doc.data if doc is not None else {}

    def owns(self, cid: str) -> bool:
        """Whether component `cid` is the world form's (every one of it starts `wd-`)."""
        return cid.startswith("wd-")

    def wmap(self, d: dict | None = None) -> dict | None:
        """The map the form shows (in `d`, default the record)."""
        v = (self.data if d is None else d).get("maps")
        if not isinstance(v, list) or not v:
            return None
        item = v[min(self.at_map, len(v) - 1)]
        return item if isinstance(item, dict) else None

    def maps(self) -> list[dict]:
        """The open world's maps (those that are objects)."""
        return WM.objects_of(self.data, "maps")

    def roads(self, d: dict | None = None) -> list[dict]:
        """The open world's roads (those that are objects)."""
        return WM.objects_of(self.data if d is None else d, "roads")

    def ids(self) -> list[str]:
        """Every map's, entry's, place's, road's and group's id."""
        return WM.world_ids(self.data)

    def entry(self, d: dict | None = None, eid: object = None) -> dict | None:
        """The selected entry (or entry `eid`) of the map shown, in `d` (default the record)."""
        if eid is None:
            sel = self.selection
            if not sel or sel[0] != "entry":
                return None
            eid = sel[1]
        return next((e for e in WM.entries_of(self.wmap(d)) if e.get("id") == eid), None)

    def place(self, d: dict | None = None, pid: object = None) -> dict | None:
        """The selected place (an unplaced one, or the one the selected entry leads to), or place `pid`, in `d`."""
        d = self.data if d is None else d
        if pid is None:
            sel = self.selection
            if sel and sel[0] == "place":
                pid = sel[1]
            elif (e := self.entry(d)) is not None and WM.link_of(e)[0] == "place":
                pid = WM.link_of(e)[1]
            else:
                return None
        return next((p for p in WM.objects_of(d, "places") if p.get("id") == pid), None)

    def road(self, d: dict | None = None, rid: object = None) -> dict | None:
        """The selected road (or road `rid`) in `d` (default the record)."""
        if rid is None:
            sel = self.selection
            if not sel or sel[0] != "road":
                return None
            rid = sel[1]
        return next((r for r in self.roads(d) if r.get("id") == rid), None)

    def groups(self, m: dict | None = None) -> list[dict]:
        """The groups of map `m` (default the map shown)."""
        return WM.groups_of(self.wmap() if m is None else m)

    def group(self, m: dict | None = None) -> dict | None:
        """The selected group (in map `m`, default the map shown), or None."""
        sel = self.selection
        if not sel or sel[0] != "group":
            return None
        return next((g for g in self.groups(m) if g.get("id") == sel[1]), None)

    def unplaced(self) -> list[tuple[str, str]]:
        """The places and the maps (but the start map) no entry leads to."""
        doc = self.doc
        return WM.unplaced(doc) if doc is not None else []  # type: ignore[arg-type]

    def npcs(self, d: dict | None = None) -> list[dict]:
        """The world's NPCs (those that are objects)."""
        return WM.objects_of(self.data if d is None else d, "npcs")

    def npc(self, d: dict | None = None) -> dict | None:
        """The NPC shown (in `d`, default the record)."""
        items = self.npcs(d)
        return items[min(self.at_npc, len(items) - 1)] if items else None

    def arcs(self, d: dict | None = None) -> list[dict]:
        """The world's arcs (those that are objects)."""
        return WM.objects_of(self.data if d is None else d, "arcs")

    def arc(self, d: dict | None = None) -> dict | None:
        """The arc shown (in `d`, default the record)."""
        items = self.arcs(d)
        return items[min(self.at_arc, len(items) - 1)] if items else None

    def map_name(self, raw: object) -> str:
        """A world map's file by name when the editor holds it, else as written."""
        return WM.map_name(self.model, raw)

    def map_doc(self, raw: object) -> object:
        """The editor's map a world map names, or None."""
        return WM.map_doc(self.model, raw)

    def wmap_doc(self, mid: object) -> object:
        """The editor's map file of the world's map `mid`, or None."""
        wm = next((m for m in self.maps() if m.get("id") == mid), None)
        return self.map_doc(wm.get("map")) if wm is not None else None

    def map_file_of(self, mid: object) -> object:
        """The map file the world's map `mid` names."""
        return next((m.get("map") for m in self.maps() if m.get("id") == mid), None)

    def marks_on(self, mid: str) -> list[Mark]:
        """The world's entries, road ends and group homes on map `mid`."""
        doc = self.doc
        return WM.marks_on(doc, mid) if doc is not None else []  # type: ignore[arg-type]

    def tileset(self) -> dict:
        """The tileset the map side draws with."""
        return self.model.drawing_tileset()

    # ------------------------------------------------------------------ opening

    def open(self, doc: WorldDoc) -> None:
        """Edit a world in the middle panel (its first map shown, nothing selected: WorldForm.select_world())."""
        m = self.model
        m.owner = m.new_owner = None
        m.action, m.char, m.map = None, None, None
        if m.world is not doc:
            self.at_map, self.at_npc, self.at_arc = 0, 0, 0
            self.selection = self.making = self.marking = None
            self.placer.cursor, self.placer.anchor = None, None
        m.world = doc
        m.mode, m.new_kind = "world", "world"
        self.ed.fields, self.ed.steps = {}, {}
        self.forget(everything=True)
        self.refresh_placer()
        self.ed.sub_title = f"world: {doc.source.rel}"
        self.ed.show_json()
        self.changed()

    def open_target(self, what: str) -> None:
        """--open world:NAME[/ID]: the world it names opened, at its place, entry or NPC `ID` (else a warning)."""
        kind, _, rest = what.partition(":")
        doc, rid = None, None
        if kind == "world":
            doc = WM.world_named(self.model, rest)
            if doc is None and "/" in rest:
                name, rid = rest.rsplit("/", 1)
                doc = WM.world_named(self.model, name)
        if doc is None:
            self.ed.notify(f"--open: no world {rest or what!r}", WARNING, 8)
            return
        self.open(doc)
        self.ed.cursor_on("world", doc)
        if rid and (why := self.open_record(rid)):
            self.ed.notify(why, WARNING, 8)

    def open_record(self, rid: str) -> str | None:
        """The open world's place, entry or NPC `rid` shown and marked (editor --open); why not, or None."""
        entries = [(k, e) for k, m in enumerate(self.maps()) for e in WM.entries_of(m)]
        places = [p.get("id") for p in WM.objects_of(self.data, "places")]
        npcs = [n.get("id") for n in self.npcs()]
        if rid in places:
            into = next(((k, e) for k, e in entries if WM.link_of(e) == ("place", rid)), None)
            if into is not None:
                self.at_map, self.selection = into[0], ("entry", into[1].get("id"))
            else:
                self.selection = ("place", rid)
            kind, box = "place", "wd-placebox"
        elif (hit := next(((k, e) for k, e in entries if e.get("id") == rid), None)) is not None:
            self.at_map, self.selection = hit[0], ("entry", rid)
            kind, box = "entry", "wd-entrybox"
        elif rid in npcs:
            self.at_npc = npcs.index(rid)
            kind, box = "npc", "wd-npcbox"
        else:
            return f"{self.data.get('name', getattr(self.doc, 'name', ''))} has no place, entry or NPC {rid!r}"
        self.forget(everything=True)
        self.refresh_placer()
        self.opened = (kind, rid)
        self.ed.touch()
        self.ed.scroll_to(box, top=True)
        return None

    def forget(self, *, everything: bool = False, prefix: str = "wd-") -> None:
        """The typed values of the form's fields forgotten (they show the data again); the world's own kept."""
        for store in (self.ed.values, self.ed.selected):
            for k in [k for k in store if k.startswith(prefix) and (everything or k not in WORLD_FIELDS)]:
                store.pop(k, None)

    def text(self, cid: str, value: object) -> str:
        """A field's text: as typed, else the data's (None: blank)."""
        return self.ed.values.get(cid, "" if value is None else str(value))

    # ------------------------------------------------------------------ the placer

    def refresh_placer(self) -> None:
        """The placer from the map shown (its file as the editor holds it), the marks, the start, the selection."""
        self.valid_selection()
        m = self.wmap() or {}
        mid = m.get("id")
        mdoc = self.map_doc(m.get("map"))
        grid = paint_grid(mdoc.data) if mdoc is not None else None  # type: ignore[attr-defined]
        p = self.placer
        self.empty = WM.NO_FILE if mdoc is None else WM.BROKEN
        self.marks = self.marks_on(str(mid)) if grid is not None else []
        start = self.data.get("start") if isinstance(self.data.get("start"), dict) else {}
        at = start.get("at")
        ok = isinstance(at, list) and len(at) == WM.XY and all(type(n) is int for n in at)
        self.start = (at[0], at[1]) if start.get("map") == mid and ok else None
        self.selected = next((k for k, mk in enumerate(self.marks) if (mk.kind, *mk.key) == self.selection), None)
        self.rows = stacked_rows(mdoc.data) if grid is not None else []  # type: ignore[attr-defined]
        name = grid["name"] if grid is not None else None
        new = name != self.shown_map
        self.shown_map = name
        p.grid = grid
        p.shade = set(grid["cells"]) if grid is not None else set()
        if grid is None:
            self.marking, p.anchor = None, None
            return
        if p.window is None:
            p.window = PM.Viewport()
        if p.cursor is None or p.cursor not in p.shade:
            p.cursor = self.start if self.start in p.shade else (0, 0)
        if new:
            if p.fit_size is not None:
                p.refit()
            else:
                p.window.fit(grid, grid["w"], grid["h"])
            p.reveal(p.cursor)

    def valid_selection(self) -> None:
        """A selection that names nothing any more becomes none."""
        sel = self.selection
        if sel is None:
            return
        ok = {
            "entry": lambda: self.entry() is not None,
            "road": lambda: self.road() is not None,
            "group": lambda: self.group() is not None,
            "place": lambda: ("place", sel[1]) in self.unplaced(),
            "map": lambda: ("map", sel[1]) in self.unplaced(),
        }.get(sel[0], lambda: False)()
        if not ok:
            self.selection = None

    def select(self, sel: tuple | None) -> None:
        """Select `sel` (None: nothing) and show it."""
        if sel != self.selection:
            self.forget()
        self.selection = sel
        self.refresh_placer()

    def show_map(self, at: int, sel: tuple | None = None) -> None:
        """Show map `at` with `sel` selected (a marking under way is dropped)."""
        self.at_map, self.selection, self.making = at, sel, None
        self.marking = self.placer.anchor = None
        self.forget()
        self.refresh_placer()

    def side(self) -> bool | None:
        """Whether the placer stands beside the list (None: the body not laid out yet)."""
        size = self.ed.laid_sizes.get("wd-body")
        if not size or not size[0]:
            return None
        grid = self.placer.grid
        need_w = 2 * grid["w"] + 2 if grid is not None else 0
        return grid is not None and need_w + WM.SIDE_W <= size[0]

    # ------------------------------------------------------------------ the view

    def field(self, cid: str, value: object, tip: str, style: dict | None = None) -> K.Input:
        """A compact text field (its text as typed, else the data's)."""
        return K.Input(
            id=cid, value=self.text(cid, value), compact=True, parts=FM.PLACEHOLDER, style=style or FIELD, tooltip=tip
        )

    def choice(
        self,
        cid: str,
        options: list[tuple[str, str]],
        value: object,
        style: dict,
        *,
        prompt: str = "Select",
        allow_blank: bool = True,
        tip: str | None = None,
    ) -> K.Select:
        """A compact choice of the data's value (blank when the value isn't one of the options)."""
        val = K.BLANK if value is None else str(value)
        if val not in {x for _, x in options}:
            val = K.BLANK if allow_blank else (options[0][1] if options else K.BLANK)
        return K.Select(
            id=cid,
            expanded=self.ed.opened.get(cid, False),
            options=tuple((str(a), str(b)) for a, b in options),
            value=val,
            prompt=prompt,
            allow_blank=allow_blank,
            compact=True,
            parts=FM.CHOICE,
            style=style,
            tooltip=tip,
        )

    @staticmethod
    def line(label: str, *items: K.Component, lid: str | None = None, classes: str = "tnline") -> K.Row:
        """A labelled line (.tnline)."""
        return K.Row(K.Static(label, style=LABEL), *items, id=lid, classes=classes, style=LINE)

    @staticmethod
    def button(bid: str, label: str, tip: str, style: dict | None = None) -> K.Button:
        """A compact button."""
        return K.Button(id=bid, label=label, compact=True, style=style or {}, tooltip=tip)

    def tick(self, cid: str, label: str, on: bool) -> K.Checkbox:  # noqa: FBT001  the tick's state
        """A tick box (the editor's Tick)."""
        return K.Checkbox(id=cid, label=label, value=on, compact=True, parts=FM.TICK, style=TICK)

    def view(self) -> K.Pane:
        """The world form (WorldForm.compose() with its refresh_*()), from the open world."""
        self.refresh_placer()
        doc = self.doc
        data = self.data
        party = data.get("party") if isinstance(data.get("party"), dict) else {}
        start = data.get("start") if isinstance(data.get("start"), dict) else {}
        own = {"wd-name": data.get("name"), "wd-briefing": data.get("briefing"), "wd-size": party.get("size")}
        body: list[K.Component] = [self.line(lab, self.field(c, own[c], tip)) for c, lab, tip in WORLD_LINES]
        mids = [m.get("id") for m in self.maps()]
        smap = start.get("map")
        starts = [(str(i), str(i)) for i in dict.fromkeys([*mids, *([smap] if isinstance(smap, str) else [])])]
        body.append(
            self.line(
                "start",
                self.choice("wd-start", starts, smap if isinstance(smap, str) and smap else None, FIELD,
                            prompt="(no map)"),
                self.field("wd-at", WM.cells_text(start.get("at")), "The party's first cell on the start map: x,y"),
                self.button("wd-pickat", "pick", "Pick the start cell on the start map"),
            )
        )  # fmt: skip
        body += self.roster_view(doc)
        body.append(K.Static("Maps", classes="tnhead", style=HEAD))
        if mids:
            self.at_map = min(self.at_map, len(mids) - 1)
        body.append(
            K.Row(
                self.choice("wd-map", [(f"{k + 1}. {i}", str(k)) for k, i in enumerate(mids)],
                            str(self.at_map) if mids else None, BAR_SELECT, prompt="(no map)"),
                self.button("wd-madd", "+ map", "Add an overworld map", BAR_BUTTON),
                self.button("wd-mremove", "remove", "Remove the map shown", BAR_BUTTON),
                classes="cpbar",
                style=BAR,
            )
        )  # fmt: skip
        body.append(self.map_box())
        body.append(self.npc_view())
        body.append(self.arc_view())
        return K.Pane(id=FORM_ID, body=tuple(body), scroll=True, classes="", style=FORM_STYLE)

    def roster_view(self, doc: object) -> list[K.Component]:
        """The roster's head, its note, its list and its buttons."""
        roster = doc.roster() if doc is not None else None  # type: ignore[attr-defined]
        anyone = "" if roster else "(no roster: any fighter of the fighters folder or common creature can come)"
        opts = tuple(
            K.Option(str(i), WM.person_label(self.model, doc, i, p))  # type: ignore[arg-type]
            for i, p in enumerate(roster or [], 1)
        )
        hl = self.ed.highlighted.get("wd-roster")
        hl = None if not opts else min(max(hl or 0, 0), len(opts) - 1)
        self.ed.highlighted["wd-roster"] = hl
        return [
            K.Static("Roster", classes="tnhead", style=HEAD),
            K.Static(Text(anyone, "dim"), id="wd-anyone"),
            K.OptionList(id="wd-roster", options=opts, highlighted=hl, style={} if roster else HIDE),
            K.Row(
                self.button("wd-radd", "+ fighter or creature", "Add to the roster", BAR_BUTTON),
                self.button("wd-rremove", "remove", "Take the selected entry off the roster", BAR_BUTTON),
                classes="cpbar",
                style=BAR,
            ),
        ]

    def map_box(self) -> K.Column:
        """The map shown: its fields, the hint, the placer with its list beside or above, the details."""
        m = self.wmap()
        m_ = m or {}
        lines = [self.line(lab, self.field(c, m_.get(WM.NUMBER_FIELDS.get(c, "id")), tip)) for c, lab, tip in MAP_LINES]
        lines.append(self.line("map file", self.button("wd-mapfile", self.map_name(m_.get("map")),
                                                       "Pick the overworld map")))  # fmt: skip
        p = self.placer
        hint = WP.placer_hint(p.cursor, p.anchor, self.marking) if p.grid is not None else ""
        lines.append(K.Static(Text(hint, "bold"), id="wd-hint", style=HINT))
        side = self.side()
        stacked = side is False
        lines.append(
            K.Row(self.placer_view(side=side), self.column(stacked=stacked), id="wd-body", report_size=True,
                  style=STACKED if stacked else BODY)
        )  # fmt: skip
        lines.append(self.details())
        return K.Column(*lines, id="wd-mapbox", style=AUTO if m is not None else AUTO | HIDE)

    def placer_view(self, *, side: bool | None) -> K.Component:
        """The world placer: the map shown, its marks numbered, the selection, the start, the zone being marked."""
        p = self.placer
        focused = self.ed.focused == PLACER
        style = dict(PLACER_STYLE)
        if side is not None:
            grid = p.grid
            need_w, need_h = (2 * grid["w"] + 2, grid["h"] + 2) if grid is not None else (0, 3)
            style["width"] = str(need_w) if side else "1fr"
            style["height"] = str(min(need_h, WM.PLACER_MAX_H))
        if p.grid is None:
            comp: K.Component = K.Static(Text(self.empty, "yellow"), id=PLACER, style=style, can_focus=True)
            return K.Pane(title=MAP_PANEL.title, key=MAP_PANEL.key, body=(comp,), classes="")
        p.drags = self.marking is not None

        def detail(_frame: object) -> Text:
            return WP.world_placer_text(
                p.grid,  # type: ignore[arg-type]
                self.marks,
                selected=self.selected,
                start=self.start,
                cursor=p.cursor,
                anchor=p.anchor,
                marking=self.marking,
                window=p.window,
                rows=self.rows,
                tileset=self.tileset(),
            )

        def overview() -> tuple[Text, int]:
            cols, rows = p.fit_size or (None, None)
            return PM.overview_text(p.grid, (), window=p.window, cursor=p.ov_cursor, cols=cols, rows=rows,  # type: ignore[arg-type]
                                    glyph_rows=self.rows, tileset=self.tileset())  # fmt: skip

        comp = map_component(p, detail, overview, focused=focused, style=style, bindings=WP.PLACER_BINDINGS, fit=True)
        comp = dataclasses.replace(comp, focus_style=PLACER_FOCUS if focused else {})
        return K.Pane(title=MAP_PANEL.title, key=MAP_PANEL.key, body=(comp,), classes="")

    def column(self, *, stacked: bool) -> K.Column:
        """The list beside the placer and the unplaced under it."""
        things = tuple(K.Option(str(k - 1), f"{k} {mk.label}") for k, mk in enumerate(self.marks, 1))
        hl = self.ed.highlighted["wd-things"] = self.selected  # set_options() drops the highlight; the selection's
        items = self.unplaced()
        names = {p.get("id"): p.get("name") for p in WM.objects_of(self.data, "places")}
        files = {m.get("id"): self.map_name(m.get("map")) for m in self.maps()}
        unplaced = tuple(
            K.Option(f"{k}:{i}", f"{k} {i}  ({names.get(i) if k == 'place' else files.get(i)})") for k, i in items
        )
        sel = tuple(self.selection) if self.selection else None
        uhl = self.ed.highlighted["wd-unplaced"] = items.index(sel) if sel in items else None  # type: ignore[arg-type]
        hide = {} if items else HIDE
        return K.Column(
            K.OptionList(id="wd-things", options=things, highlighted=hl, style=THINGS | ({} if things else HIDE)),
            K.Static("Unplaced (no entry leads there: select one, z on the map places it)", id="wd-unhead",
                     style=UNHEAD | hide),
            K.OptionList(id="wd-unplaced", options=unplaced, highlighted=uhl, style=UNPLACED | hide),
            id="wd-column",
            style=COLUMN_STACKED if stacked else COLUMN,
        )  # fmt: skip

    def details(self) -> K.Column:
        """The selected thing's fields: an entry with its place, a road, a group; the keys when nothing is."""
        sel = self.selection
        e, p, r = self.entry(), self.place(), self.road()
        note = ""
        if sel and sel[0] == "map":
            wm = next((m for m in self.maps() if m.get("id") == sel[1]), {})
            note = (
                f"Map {sel[1]} ({self.map_name(wm.get('map'))}): no entry leads to it. z marks a way down to it "
                "on the map shown; the Maps list above shows it."
            )
        parts: list[K.Component] = [
            K.Static(Text(WM.KEYS_HELP, "dim"), id="wd-keys", style=NOTE | ({} if sel is None else HIDE)),
            K.Static(Text(note, "dim"), id="wd-mapnote", style=NOTE | ({} if note else HIDE)),
            self.entry_box(e),
            self.place_box(p),
            self.road_box(r),
            self.group_box(self.group()),
        ]
        return K.Column(*parts, id="wd-details", style=AUTO)

    def entry_box(self, e: dict | None) -> K.Column:
        """The selected entry's fields."""
        e_ = e or {}
        kind, target = WM.link_of(e_) if e is not None else ("", None)
        wm = next((m for m in self.maps() if m.get("id") == target), {})
        leads = f"leads to the map {target} ({self.map_name(wm.get('map'))}); > goes down into it"
        eto = "" if e is None else leads if kind == "map" else f"leads to the place {target}"
        return K.Column(
            K.Static("Entry", classes="cphead", style=SUBHEAD),
            self.line("id", self.field("wd-eid", e_.get("id"),
                                       "The entry's id (snake_case, unique among the world's ids)")),
            self.line("name", self.field("wd-ename", e_.get("name"), "The entry's name, as the world screen says it")),
            self.line("zone", self.field("wd-ezone", WM.cells_text(e_.get("zone")),
                                         "x1,y1,x2,y2 on the map shown (z re-marks it)"),
                      self.button("wd-pickezone", "pick", "Pick the zone on this map")),
            K.Row(K.Static("arrive", style=LABEL),
                  self.field("wd-earrive", WM.cells_text(e_.get("arrive")),
                             "x,y on the map it leads to (blank: its exit)"),
                  self.button("wd-pickearrive", "pick", "Pick the arrival on the map it leads to"),
                  id="wd-arriveline", classes="tnline", style=LINE | ({} if kind == "map" else HIDE)),
            K.Static(Text(eto, "dim"), id="wd-eto", style=NOTE),
            id="wd-entrybox",
            classes=self.opened_class("entry"),
            style=AUTO | ({} if e is not None else HIDE),
        )  # fmt: skip

    def opened_class(self, kind: str) -> str:
        """The class `opened` on the box --open showed."""
        return "opened" if self.opened is not None and self.opened[0] == kind else ""

    def place_box(self, p: dict | None) -> K.Column:
        """The place's fields."""
        p_ = p or {}
        rows: list[K.Component] = [K.Static("Place", classes="cphead", style=SUBHEAD)]
        rows += [self.line(lab, self.field(c, p_.get(WM.PLACE_FIELDS[c]), tip)) for c, lab, tip in PLACE_LINES]
        rows.append(self.line("scenario", self.button(
            "wd-scenario", WM.scenario_name(self.model, p_.get("scenario")), "Pick the place's scenario")))  # fmt: skip
        rows.append(self.tick("wd-once", "once (done after a win)", p_.get("once", True) is not False))
        rows.append(
            self.tick("wd-peace", "peace (opens in peace: walk, talk, leave by an exit)", bool(p_.get("peace")))
        )
        rows.append(self.button("wd-premove", "remove place", "Remove the place (and its entry) for good", PREMOVE))
        return K.Column(
            *rows, id="wd-placebox", classes=self.opened_class("place"), style=AUTO | ({} if p is not None else HIDE)
        )

    def road_box(self, r: dict | None) -> K.Column:
        """The selected road's fields and its two ends."""
        r_ = r or {}
        rows: list[K.Component] = [K.Static("Road", classes="cphead", style=SUBHEAD)]
        own = {"wd-rid": r_.get("id"), "wd-rname": r_.get("name"), "wd-rturn": r_.get("turn"),
               "wd-rrisk": r_.get("risk"), "wd-rtable": LY.table_text(r_.get("encounters"))}  # fmt: skip
        rows += [self.line(lab, self.field(c, own[c], tip)) for c, lab, tip in ROAD_LINES]
        rows.append(K.Static("Ends (map, zone, arrive; pick: on the map)", classes="cphead", style=SUBHEAD))
        ends = r_.get("ends") if isinstance(r_.get("ends"), list) else []
        mids = [str(m.get("id")) for m in self.maps()]
        end_rows = []
        for k, end in enumerate(e if isinstance(e, dict) else {} for e in ends):
            here = end.get("map")
            opts = [(i, i) for i in dict.fromkeys([*mids, *([here] if isinstance(here, str) and here else [])])]
            end_rows.append(
                K.Grid(
                    self.choice(f"wd-endmap-{k}", opts, here, ROW_FIELD),
                    self.field(f"wd-endzone-{k}", WM.cells_text(end.get("zone")), "x1,y1,x2,y2", ROW_FIELD),
                    self.button(f"wd-pickendzone-{k}", "pick", "Pick the zone on this end's map", ROW_BUTTON),
                    self.field(f"wd-endarrive-{k}", WM.cells_text(end.get("arrive")), "x,y", ROW_FIELD),
                    self.button(f"wd-pickendarrive-{k}", "pick", "Pick the arrival on this map", ROW_BUTTON),
                    id=f"wd-end-{k}",
                    classes="cprow wdend",
                    style=ROW,
                )
            )
        rows.append(K.Column(*end_rows, id="wd-ends", style=AUTO))
        return K.Column(*rows, id="wd-roadbox", style=AUTO | ({} if r is not None else HIDE))

    def group_box(self, g: dict | None) -> K.Column:
        """The selected group's fields."""
        g_ = g or {}
        rows: list[K.Component] = [
            K.Static("Group (roaming trouble: tokens that walk their home; touching one starts its fight)",
                     classes="cphead", style=SUBHEAD)
        ]  # fmt: skip
        for c, lab, tip in GROUP_LINES:
            key = GR.GROUP_TEXT.get(c) or GR.GROUP_NUMBERS[c]
            rows.append(self.line(lab, self.field(c, g_.get(key), tip)))

        def cells(key: str) -> object:
            v = g_.get(key)
            return ",".join(str(n) for n in v) if isinstance(v, list) else v

        rows.append(self.line("home", self.field("wd-ghome", cells("home"),
                                                 "The zone its tokens never leave: x1,y1,x2,y2"),
                              self.button("wd-pickhome", "pick", "Pick the home on the map shown")))  # fmt: skip
        rows.append(self.line("at", self.field("wd-gat", cells("at"),
                                               "The first token's start cell: x,y (blank: the home's)"),
                              self.button("wd-pickgat", "pick", "Pick the start cell on the map shown")))  # fmt: skip
        rows.append(self.line("scenario", self.button(
            "wd-gscenario", WM.scenario_name(self.model, g_.get("scenario")), "Pick the group's fight")))  # fmt: skip
        when = g_.get("when") if g_.get("when") in ("day", "night") else GR.ALWAYS
        rows.append(self.line("when", self.choice("wd-gwhen", list(GR.WHEN_OPTIONS), when, FIELD, allow_blank=False)))
        rows.append(
            self.tick("wd-gchase", "chase (walks towards the party it sees)", g_.get("chase", True) is not False)
        )
        return K.Column(*rows, id="wd-groupbox", style=AUTO | ({} if g is not None else HIDE))

    def npc_view(self) -> K.Column:
        """The people: the NPC list and the NPC shown, its shop, its dialogue's outline (NpcSection)."""
        ids = [n.get("id") for n in self.npcs()]
        if ids:
            self.at_npc = min(self.at_npc, len(ids) - 1)
        n = self.npc()
        n_ = n or {}
        home = n_.get("home") if isinstance(n_.get("home"), dict) else {}
        shop = n_.get("shop") if isinstance(n_.get("shop"), dict) else {}
        own = {**{c: n_.get(k) for c, k in NP.TEXT.items()}, **{c: home.get(k) for c, k in NP.HOME.items()}}
        own["wd-nat"] = ",".join(str(v) for v in home["at"]) if isinstance(home.get("at"), list) else ""
        rows: list[K.Component] = [self.line(lab, self.field(c, own[c], tip)) for c, lab, tip in NPC_LINES]
        for c, lab in NPC_CHOICES:
            key, values = NP.SELECTS[c]
            value = n_.get(key) if n_.get(key) in values else None
            rows.append(self.line(lab, self.choice(c, [(v, v) for v in values], value, FIELD, prompt="(default)")))
        rows.append(K.Static("Shop (blank: none)", classes="cphead", style=SUBHEAD))
        shop_own = {c: shop.get(k) for c, k in NP.SHOP_NUMBERS.items()} | {
            "wd-sstock": NP.stock_text(shop.get("stock"))
        }
        rows += [self.line(lab, self.field(c, shop_own[c], tip)) for c, lab, tip in SHOP_LINES]
        hours = shop.get("hours") if shop.get("hours") in NP.S.SHOP_HOURS else None
        rows.append(self.line("hours", self.choice("wd-shours", [(v, v) for v in NP.S.SHOP_HOURS], hours, FIELD,
                                                   prompt="(default: day)",
                                                   tip="When the shop trades: day, night or always")))  # fmt: skip
        rows.append(self.button("wd-noshop", "no shop", "Remove the NPC's shop"))
        rows.append(K.Static("Dialogue (edit it in the JSON tab)", classes="cphead", style=SUBHEAD))
        rows.append(K.Static(NP.outline(n_.get("dialogue")), id="wd-outline"))
        return K.Column(
            K.Static("People (NPCs)", classes="tnhead", style=HEAD),
            K.Row(
                self.choice(
                    "wd-npc",
                    [(f"{k + 1}. {i}", str(k)) for k, i in enumerate(ids)],
                    str(self.at_npc) if ids else None,
                    BAR_SELECT,
                    prompt="(no NPC)",
                ),
                self.button("wd-nadd", "+ NPC", "Add a person of the world", BAR_BUTTON),
                self.button("wd-nremove", "remove", "Remove the NPC shown", BAR_BUTTON),
                classes="cpbar",
                style=BAR,
            ),
            K.Column(*rows, id="wd-npcbox", classes=self.opened_class("npc"), style={} if n is not None else HIDE),
            id="wd-npcs",
        )  # fmt: skip  (no height of their own: Textual's Vertical, as NpcSection's were)

    def campaign_doc(self, raw: object) -> object:
        """The editor's campaign an arc names (by file stem, file name or name), or None."""
        if not isinstance(raw, str) or not raw:
            return None
        want = raw.lower()
        for doc in self.model.campaigns:
            path = doc.source.path
            if want in {path.stem.lower(), path.name.lower(), doc.name.lower()} or Path(raw).name == path.name:
                return doc
        return None

    def campaign_options(self, current: object) -> list[tuple[str, str]]:
        """The editor's campaigns as (name, file stem), and what the arc says now when it is none of them."""
        out = [(doc.name, doc.source.path.stem) for doc in self.model.campaigns if not doc.deleted]
        if isinstance(current, str) and current and self.campaign_doc(current) is None:
            out.append((f"{current} (not found)", current))
        return out

    def arc_view(self) -> K.Column:
        """The stories: the arc list and the arc shown, a row per step of its campaign (ArcSection)."""
        ids = [a.get("id") for a in self.arcs()]
        if ids:
            self.at_arc = min(self.at_arc, len(ids) - 1)
        a = self.arc()
        a_ = a or {}
        cdoc = self.campaign_doc(a_.get("campaign"))
        value = cdoc.source.path.stem if cdoc is not None else a_.get("campaign")  # type: ignore[attr-defined]
        start = a_.get("start")
        rows: list[K.Component] = [
            self.line("id", self.field("wd-aid", a_.get("id"), "The arc's id (snake_case): its flags' prefix")),
            self.line("campaign", self.choice("wd-acampaign", self.campaign_options(a_.get("campaign")),
                                              value if isinstance(value, str) and value else None, FIELD,
                                              prompt="(pick a campaign)")),
            self.line("start", self.choice("wd-astart", AR.STARTS, AR.start_kind(start), FIELD, allow_blank=False),
                      self.field("wd-astartarg", AR.start_arg(start), "The flag's name, or the place's id")),
            K.Static("Places (each step of the campaign at a place of the world)", classes="cphead", style=SUBHEAD),
        ]  # fmt: skip
        place_rows: list[K.Component] = []
        if a is not None and cdoc is not None:
            places = a_.get("places") if isinstance(a_.get("places"), dict) else {}
            pids = [p["id"] for p in WM.objects_of(self.data, "places") if isinstance(p.get("id"), str)]
            for st in cdoc.steps():  # type: ignore[attr-defined]
                sid = st.get("id")
                if not isinstance(sid, str):
                    continue
                pid = places.get(sid)
                opts = [(i, i) for i in dict.fromkeys([*pids, *([pid] if isinstance(pid, str) and pid else [])])]
                place_rows.append(
                    K.Row(
                        K.Static(sid, style=LABEL),
                        self.choice(f"{ARC_PLACE}{sid}", opts, pid if isinstance(pid, str) and pid else None, FIELD,
                                    prompt=AR.NO_PLACE),
                        id=f"wd-arcrow-{sid}",
                        classes="tnline wdarcplace",
                        style=LINE,
                    )
                )  # fmt: skip
        rows.append(K.Column(*place_rows, id="wd-aplaces"))
        return K.Column(
            K.Static("Arcs (stories)", classes="tnhead", style=HEAD),
            K.Row(
                self.choice(
                    "wd-arc",
                    [(f"{k + 1}. {i}", str(k)) for k, i in enumerate(ids)],
                    str(self.at_arc) if ids else None,
                    BAR_SELECT,
                    prompt="(no arc)",
                ),
                self.button("wd-aadd", "+ arc", "Add a story: a campaign at the world's places", BAR_BUTTON),
                self.button("wd-aremove", "remove", "Remove the arc shown", BAR_BUTTON),
                classes="cpbar",
                style=BAR,
            ),
            K.Column(*rows, id="wd-arcbox", style={} if a is not None else HIDE),
            id="wd-arcs",
        )  # fmt: skip  (no height of their own: Textual's Vertical, as ArcSection's were)

    def help_of(self, cid: str) -> Text | None:
        """The help line for the world placer (its keys), else None."""
        if cid == PLACER:
            return Text.assemble(("world map", "bold"), "  ", WM.PLACER_HELP)
        return None

    # ------------------------------------------------------------------ the checks and the summary

    def changed(self) -> None:
        """Lint the open world into the right column and show its summary."""
        doc = self.doc
        if doc is None:
            return
        self.ed.problems = PR.lint_text(*WM.world_problems(self.model, doc))  # type: ignore[arg-type]
        self.ed.stats = WM.summary_text(self.model, doc)  # type: ignore[arg-type]

    def world_problems(self, doc: WorldDoc) -> tuple[list, list]:
        """A world's lint (on the model)."""
        return WM.world_problems(self.model, doc)

    # ------------------------------------------------------------------ editing

    def edit(self, change: Callable[[dict], None], *, rows: bool = True) -> None:
        """Apply `change` to the open world's data as one undo step, then redraw (`rows`: the fields from the data)."""
        doc = self.doc
        if doc is None:
            return
        trial = copy.deepcopy(doc.data)
        change(trial)
        if trial == doc.data:
            self.refresh_placer()
            return
        doc.snapshot()
        doc.restore(trial)
        doc.source.dirty = doc.touched()
        if rows:
            self.forget(everything=True)
        self.refresh_placer()
        self.ed.show_json()
        self.changed()

    def on_map_(self, change: Callable[[dict], None], *, rows: bool = False) -> None:
        """`change` on the map shown (WorldForm.on_map())."""
        self.edit(lambda d: change(m) if (m := self.wmap(d)) is not None else None, rows=rows)

    def on_entry(self, change: Callable[[dict], None], eid: object, *, rows: bool = False) -> None:
        """`change` on the entry `eid` of the map shown."""
        self.edit(lambda d: change(e) if (e := self.entry(d, eid)) is not None else None, rows=rows)

    def on_place(self, change: Callable[[dict], None], *, rows: bool = False, pid: object = None) -> None:
        """`change` on the selected place (or place `pid`)."""
        if pid is None:
            pid = (self.place() or {}).get("id")
        self.edit(lambda d: change(p) if pid is not None and (p := self.place(d, pid)) is not None else None, rows=rows)

    def on_road(self, change: Callable[[dict], None], *, rows: bool = False, rid: object = None) -> None:
        """`change` on the selected road (or road `rid`)."""
        if rid is None:
            rid = (self.road() or {}).get("id")
        self.edit(lambda d: change(r) if rid is not None and (r := self.road(d, rid)) is not None else None, rows=rows)

    def on_group(self, change: Callable[[dict], None], *, rows: bool = False, gid: object = None) -> None:
        """`change` on the selected group (or on the group `gid` of the map shown)."""
        if gid is None:
            gid = self.selection[1] if self.selection and self.selection[0] == "group" else None

        def apply(m: dict) -> None:
            g = next((x for x in WM.groups_of(m) if x.get("id") == gid), None)
            if gid is not None and g is not None:
                change(g)

        self.on_map_(apply, rows=rows)

    def on_npc(self, change: Callable[[dict], None], *, rows: bool = False) -> None:
        """`change` on the NPC shown."""
        self.edit(lambda d: change(n) if (n := self.npc(d)) is not None else None, rows=rows)

    def on_arc(self, change: Callable[[dict], None], *, rows: bool = False) -> None:
        """`change` on the arc shown."""
        self.edit(lambda d: change(a) if (a := self.arc(d)) is not None else None, rows=rows)

    @staticmethod
    def setter(key: str, value: object) -> Callable[[dict], None]:
        """A change writing `key` (a blank value removes it, unless the key is always written)."""

        def change(d: dict) -> None:
            if value not in ("", None) or key in WM.KEEP_BLANK:
                d[key] = value
            else:
                d.pop(key, None)

        return change

    @staticmethod
    def party(d: dict) -> dict:
        """The record's party (made when it isn't an object)."""
        if not isinstance(d.get("party"), dict):
            d["party"] = {}
        return d["party"]

    @staticmethod
    def start_of(d: dict) -> dict:
        """The record's start (made when it isn't an object)."""
        if not isinstance(d.get("start"), dict):
            d["start"] = {}
        return d["start"]

    # ------------------------------------------------------------------ events

    def on_changed(self, cid: str, value: object) -> None:  # noqa: PLR0912  one case per field
        """A field typed or a choice picked."""
        if self.doc is None:
            return
        text = str(value)
        if cid in WM.TEXT_FIELDS:
            self.edit(self.setter(WM.TEXT_FIELDS[cid], text), rows=False)
        elif cid == "wd-size":
            self.edit(lambda d: self.party(d).__setitem__("size", WM.number(text)), rows=False)
        elif cid == "wd-at":
            self.edit(lambda d: self.start_of(d).__setitem__("at", WM.parse_cells(text)), rows=False)
        elif cid == "wd-mid":
            self.rename_map(text)
        elif cid in WM.NUMBER_FIELDS:
            self.on_map_(self.setter(WM.NUMBER_FIELDS[cid], WM.number(text) if text.strip() else ""))
        elif cid in WM.ENTRY_FIELDS:
            self.entry_input(cid, text)
        elif cid == "wd-pid":
            self.rename_place(text)
        elif cid in WM.PLACE_FIELDS:
            self.on_place(self.setter(WM.PLACE_FIELDS[cid], text))
        elif cid in (*GR.GROUP_TEXT, *GR.GROUP_NUMBERS, *GR.GROUP_CELLS):
            self.group_input(cid, text)
        elif cid in (*WM.ROAD_FIELDS, *WM.ROAD_NUMBERS, "wd-rtable") or cid.startswith(
            ("wd-endzone-", "wd-endarrive-")
        ):
            self.road_input(cid, text)
        elif cid in (*NP.TEXT, *NP.HOME, "wd-nat", *NP.SHOP_NUMBERS, "wd-sstock"):
            self.npc_input(cid, text)
        elif cid in ("wd-aid", "wd-astartarg"):
            self.arc_input(cid, text.strip())
        else:
            self.ed.values.pop(cid, None)  # a choice: the data's value is what it shows
            self.choice_changed(cid, text)

    def choice_changed(self, cid: str, value: str) -> None:  # noqa: PLR0912  one case per choice
        """The start map, the map shown, a group's `when`, a road end's map, the NPC's and the arc's choices."""
        blank = value == K.BLANK
        if cid == "wd-start":
            if not blank:
                self.edit(lambda d: self.start_of(d).__setitem__("map", value), rows=False)
        elif cid == "wd-map":
            if value.isdigit() and int(value) != self.at_map:
                self.show_map(int(value))
        elif cid == "wd-gwhen":
            self.on_group(GR.set_or_drop("when", "" if value == GR.ALWAYS else value))
        elif cid.startswith("wd-endmap-"):
            if not blank:
                self.set_end(int(cid.rpartition("-")[2]), "map", value)
        elif cid == "wd-npc":
            if not blank and int(value) != self.at_npc:
                self.at_npc = int(value)
                self.forget(prefix="wd-n")
                self.forget(prefix="wd-s")
        elif cid in NP.SELECTS and self.npc() is not None:
            key = NP.SELECTS[cid][0]
            new = "" if blank else value
            if (self.npc() or {}).get(key, "") != new:
                self.on_npc(lambda n: NP.set_key(n, key, new))
        elif cid in NP.SHOP_SELECTS and self.npc() is not None:
            key = NP.SHOP_SELECTS[cid][0]
            new = "" if blank else value
            if ((self.npc() or {}).get("shop") or {}).get(key, "") != new:
                self.on_npc(lambda n: NP.set_key(NP.shop(n), key, new))
        elif cid == "wd-arc":
            if not blank and int(value) != self.at_arc:
                self.at_arc = int(value)
                self.forget(prefix="wd-a")
        elif self.arc() is None:
            return
        elif cid == "wd-acampaign":
            if not blank and not self.same_campaign(value, (self.arc() or {}).get("campaign")):
                self.on_arc(lambda a: a.__setitem__("campaign", value))
        elif cid == "wd-astart":
            self.set_arc_start(value)
        elif cid.startswith(ARC_PLACE):
            sid = cid.removeprefix(ARC_PLACE)
            self.on_arc(lambda a: AR.set_place(a, sid, "" if blank else value))

    def on_toggled(self, cid: str, _on: bool) -> None:  # noqa: FBT001  the tick's state
        """`once`, `peace` or a group's `chase` ticked or not."""
        on = self.ed.ticked(cid)
        self.ed.selected.pop(cid, None)
        if cid == "wd-gchase":
            self.group_chase(on)
            return
        p = self.place()
        if p is None or cid not in ("wd-once", "wd-peace"):
            return
        key = "peace" if cid == "wd-peace" else "once"
        if bool(p.get(key, key == "once")) == on:
            return

        def change(x: dict) -> None:
            if key == "peace":
                if on:
                    x["peace"] = True
                else:
                    x.pop("peace", None)
            elif on:
                x.pop("once", None)
            else:
                x["once"] = False

        self.on_place(change)

    def on_highlighted(self, cid: str, option: str | None) -> None:
        """A row of the placer's list or of the unplaced list highlighted: that thing selected."""
        if self.doc is None or not option:
            return
        if cid == "wd-things":
            k = int(option)
            sel = (self.marks[k].kind, *self.marks[k].key) if k < len(self.marks) else None
        elif cid == "wd-unplaced":
            kind, _, rid = option.partition(":")
            sel = (kind, rid)
        else:
            return
        if sel != self.selection:
            self.select(sel)

    def on_pressed(self, cid: str) -> None:
        """The buttons, a road end's pick buttons."""
        if self.doc is None:
            return
        for what in WM.PICKS:
            if cid.startswith(f"wd-{what}-"):
                self.pick_end(what, int(cid.rpartition("-")[2]))
                return
        if (act := BUTTONS.get(cid)) is not None:
            getattr(self, act)()

    def on_map(self, event: EV.MapEvent) -> None:
        """Enter or a click: a corner while marking, else a selection; Esc: the marking dropped; a drag: the zone."""
        p = self.placer
        if isinstance(event, EV.MapPicked):
            self.picked(event.cell)
        elif isinstance(event, EV.MapCleared):
            self.cancel()
        elif isinstance(event, EV.ZoneMarked) and self.marking is not None:
            self.marking, p.anchor = None, None
            self.placer_zone(sorted_zone(event.a, event.b))

    # ------------------------------------------------------------------ the fields' writes

    def entry_input(self, cid: str, value: str) -> None:
        """A field of the selected entry typed (a blank `arrive` removed); a new id keeps it selected."""
        e = self.entry()
        if e is None:
            return
        key, eid = WM.ENTRY_FIELDS[cid], e.get("id")
        text = WM.parse_cells(value) if key in ("zone", "arrive") else value

        def change(x: dict) -> None:
            if key == "arrive" and text in ("", None):
                x.pop(key, None)
            else:
                x[key] = text

        if key == "id":
            self.selection = ("entry", value)
        self.on_entry(change, eid)

    def rename_map(self, new: str) -> None:
        """The map shown's id typed: renamed in the entries' `to`, the start and the road ends, in one edit."""
        m = self.wmap()
        if m is None:
            return
        old = m.get("id")

        def change(d: dict) -> None:
            wm = self.wmap(d)
            if wm is None:
                return
            wm["id"] = new
            for x in WM.objects_of(d, "maps"):
                for e in WM.entries_of(x):
                    if WM.link_of(e) == ("map", old):
                        e["to"] = {"map": new}
            if isinstance(d.get("start"), dict) and d["start"].get("map") == old:
                d["start"]["map"] = new
            for r in self.roads(d):
                for end in r.get("ends") or []:
                    if isinstance(end, dict) and end.get("map") == old:
                        end["map"] = new

        if self.selection == ("map", old):
            self.selection = ("map", new)
        self.edit(change, rows=False)

    def rename_place(self, new: str) -> None:
        """The place's id typed: renamed in its entry's `to`, the NPCs' homes and the arcs, in one edit."""
        p = self.place()
        if p is None:
            return
        old = p.get("id")

        def change(d: dict) -> None:
            q = self.place(d, old)
            if q is None:
                return
            q["id"] = new
            for x in WM.objects_of(d, "maps"):
                for e in WM.entries_of(x):
                    if WM.link_of(e) == ("place", old):
                        e["to"] = {"place": new}
            for n in WM.objects_of(d, "npcs"):
                if isinstance(n.get("home"), dict) and n["home"].get("place") == old:
                    n["home"]["place"] = new
            for a in WM.objects_of(d, "arcs"):
                places = a.get("places") if isinstance(a.get("places"), dict) else {}
                for sid, pid in places.items():
                    if pid == old:
                        places[sid] = new
                if isinstance(a.get("start"), dict) and a["start"].get("enter") == old:
                    a["start"]["enter"] = new

        if self.selection == ("place", old):
            self.selection = ("place", new)
        self.edit(change, rows=False)
        self.forget(prefix="wd-nplace")

    def road_input(self, cid: str, value: str) -> None:
        """A road's field typed: its id, name, turn, risk, table, or an end's zone or `arrive`."""
        r = self.road()
        if r is None:
            return
        rid = r.get("id")
        if cid in WM.ROAD_FIELDS:
            if cid == "wd-rid" and self.selection:
                self.selection = ("road", value, *self.selection[2:])
            self.on_road(self.setter(WM.ROAD_FIELDS[cid], value), rid=rid)
        elif cid in WM.ROAD_NUMBERS:
            self.on_road(self.setter(WM.ROAD_NUMBERS[cid], WM.number(value) if value.strip() else ""), rid=rid)
        elif cid == "wd-rtable":
            entries, why = LY.parse_table(value, lambda n: LY.scenario_file(n, self.model.scenarios_root))
            if why is None:
                self.on_road(self.setter("encounters", entries or ""), rid=rid)
        else:
            what, _, k = cid.removeprefix("wd-").rpartition("-")
            self.set_end(int(k), what[3:], WM.parse_cells(value))

    def set_end(self, k: int, key: str, value: object) -> None:
        """A field of the selected road's end `k`."""

        def change(r: dict) -> None:
            ends = r.get("ends")
            if isinstance(ends, list) and k < len(ends) and isinstance(ends[k], dict):
                ends[k][key] = value

        self.on_road(change)

    def group_input(self, cid: str, value: str) -> None:
        """A group's field typed."""
        if cid in GR.GROUP_TEXT:
            g = self.group()
            if g is not None:
                key, gid = GR.GROUP_TEXT[cid], g.get("id")
                if cid == "wd-gid":
                    self.selection = ("group", value)  # the selection is by id: it follows the rename
                self.on_group(lambda x: x.__setitem__(key, value), gid=gid)
        elif cid in GR.GROUP_NUMBERS:
            text = value.strip()
            self.on_group(GR.set_or_drop(GR.GROUP_NUMBERS[cid], int(text) if text.isdigit() else text))
        else:
            parts = [p.strip() for p in value.replace(" ", ",").split(",") if p.strip()]
            cells = [int(p) for p in parts] if parts and all(p.isdigit() for p in parts) else value.strip()
            self.on_group(GR.set_or_drop(GR.GROUP_CELLS[cid], cells, keep=cid == "wd-ghome"))

    def group_chase(self, on: bool) -> None:  # noqa: FBT001  a tick's value
        """`chase` ticked (the default, unwritten) or not (false written)."""
        g = self.group()
        if g is None or (g.get("chase", True) is not False) == on:
            return

        def change(x: dict) -> None:
            if on:
                x.pop("chase", None)
            else:
                x["chase"] = False

        self.on_group(change)

    def npc_input(self, cid: str, value: str) -> None:
        """A field typed: the NPC's, its home's, its shop's."""
        if self.npc() is None:
            return
        if cid in NP.TEXT:
            self.on_npc(lambda n: NP.set_key(n, NP.TEXT[cid], value))
        elif cid in NP.HOME or cid == "wd-nat":
            self.on_npc(lambda n: NP.set_home(n, cid, value))
        elif cid in NP.SHOP_NUMBERS:
            self.on_npc(lambda n: NP.set_key(NP.shop(n), NP.SHOP_NUMBERS[cid], NP.number(value) if value else ""))
        elif cid == "wd-sstock":
            self.on_npc(lambda n: NP.set_key(NP.shop(n), "stock", NP.parse_stock(value) or ""))

    def arc_input(self, cid: str, value: str) -> None:
        """The arc's id, or the start's flag or place typed."""
        if self.arc() is None:
            return
        if cid == "wd-aid":
            self.on_arc(lambda a: a.__setitem__("id", value))
        else:
            kind = AR.start_kind((self.arc() or {}).get("start"))
            if kind in (AR.FLAG, AR.ENTER):
                self.on_arc(lambda a: a.__setitem__("start", {kind: value}))

    def same_campaign(self, stem: str, current: object) -> bool:
        """Whether the choice's `stem` is the campaign the arc names now (by stem, file name or name).

        The choice shows a campaign by its file stem; an arc may name it by its name ("Night Shift"). Showing it
        must not rewrite the arc, or opening a world would mark it unsaved.
        """
        if stem == current:
            return True
        doc = self.campaign_doc(current)
        return doc is not None and doc.source.path.stem == stem  # type: ignore[attr-defined]

    def set_arc_start(self, kind: str) -> None:
        """The arc's start as `kind`: talk (the default, unwritten), begin, or a flag or a place with the typed text."""
        arg = self.text("wd-astartarg", AR.start_arg((self.arc() or {}).get("start"))).strip()
        if AR.start_kind((self.arc() or {}).get("start")) == kind:
            return
        if kind == AR.TALK:
            self.on_arc(lambda a: a.pop("start", None))
        elif kind == AR.BEGIN:
            self.on_arc(lambda a: a.__setitem__("start", AR.BEGIN))
        else:
            self.on_arc(lambda a: a.__setitem__("start", {kind: arg}))

    # ------------------------------------------------------------------ the placer's keys

    def action_key(self, what: str) -> None:
        """A placer key (nothing while marking, in the overview or without a map)."""
        p = self.placer
        if self.doc is None or p.grid is None or p.overview or self.marking is not None:
            return
        self.placer_key(what)

    def mark(self, what: str) -> None:
        """Start marking a zone for `what` (the hint says it): Enter on two corners, or a drag."""
        self.marking, self.placer.anchor = what, None

    def picked(self, cell: tuple[int, int]) -> None:
        """Enter or a click: a corner while marking (the second gives the zone), else a selection on the cell."""
        p = self.placer
        if self.marking is None:
            self.placer_select(cell)
            return
        if p.anchor is None:
            p.anchor = cell
            return
        a = p.anchor
        self.marking, p.anchor = None, None
        self.placer_zone(sorted_zone(a, cell))

    def cancel(self) -> None:
        """Esc: a marking cancelled (nothing made)."""
        if self.marking is None:
            return
        self.marking, self.placer.anchor = None, None
        self.making = None

    def placer_select(self, cell: tuple[int, int]) -> None:
        """Enter or a click on a cell: what lies there selected (again: the next one there; nothing: none)."""
        here = marks_at(self.marks, cell)
        now = self.selected
        if not here:
            k = None
        elif now in here:
            k = here[(here.index(now) + 1) % len(here)]
        else:
            k = here[0]
        self.select(None if k is None else (self.marks[k].kind, *self.marks[k].key))

    def placer_key(self, what: str) -> None:
        """A placer key: make a thing, the start, re-mark, remove, up or down."""
        if what in ("place", "map", "group"):
            self.making = what
            self.mark(WM.MARKING[what])
        elif what == "road":
            if not self.far_maps():
                self.ed.notify("A road needs another map with a file", WARNING)
                return
            self.making = what
            self.mark(WM.MARKING[what])
        elif what == "start":
            self.put_start()
        elif what == "zone":
            self.rezone()
        elif what == "remove":
            self.remove_selected()
        elif what == "up":
            self.go_up()
        elif what == "down":
            self.go_down()

    def placer_zone(self, zone: list[int]) -> None:
        """A zone marked: the next step of what is being made."""
        making, self.making = self.making, None
        if making == "place":
            self.pick_scenario_for(lambda stem, name: self.make_place(zone, stem, name))
        elif making == "group":
            self.pick_scenario_for(lambda stem, name: self.make_group(zone, stem, name))
        elif making == "map":
            self.pick_map_file(lambda fname: self.make_map(zone, fname))
        elif making == "road":
            self.road_far_end(zone)
        elif making == "zone":
            self.apply_zone(zone)

    def pick_scenario_for(self, then: Callable[[str, str], None]) -> None:
        """The scenario picker; `then(stem, name)` with the one picked (Esc: nothing)."""
        names = {d.source.path.stem: d.name for d in self.model.scenarios}

        def got(stem: object) -> None:
            if isinstance(stem, str) and stem:
                then(stem, names.get(stem, stem))

        self.ed.show(scenario_picker(WM.scenario_rows(self.model)), got)

    def pick_map_file(self, then: Callable[[str], None]) -> None:
        """The map-file picker; `then(file name)` with the one picked (Esc: nothing)."""

        def got(name: object) -> None:
            if isinstance(name, str) and name:
                then(name)

        self.ed.show(MapFilePickPresenter(WM.map_file_rows(self.model)), got)

    def make_place(self, zone: list[int], stem: str, name: str) -> None:
        """A place from scenario `stem` and its entry on `zone` of the map shown, in one edit; the entry selected."""
        taken = set(self.ids())
        pid = WM.free_id(taken, slug(name))
        eid = WM.free_id(taken | {pid}, f"{pid}_door")

        def change(d: dict) -> None:
            d.setdefault("places", []).append({"id": pid, "name": name, "scenario": stem})
            m = self.wmap(d)
            if m is not None:
                m.setdefault("entries", []).append({"id": eid, "name": name, "zone": zone, "to": {"place": pid}})

        self.selection = ("entry", eid)
        self.edit(change)

    def make_map(self, zone: list[int], fname: str) -> None:
        """A world map of file `fname` and the entry down to it on `zone` of the map shown, in one edit; selected."""
        mdoc = self.map_doc(fname)
        name = mdoc.name if mdoc is not None else Path(fname).stem  # type: ignore[attr-defined]
        taken = set(self.ids())
        mid = WM.free_id(taken, slug(name))
        eid = WM.free_id(taken | {mid}, f"to_{mid}")

        def change(d: dict) -> None:
            m = self.wmap(d)
            d.setdefault("maps", []).append({"id": mid, "map": fname, "turn": 1, "entries": []})
            if m is not None:
                m.setdefault("entries", []).append({"id": eid, "name": name, "zone": zone, "to": {"map": mid}})

        self.selection = ("entry", eid)
        self.edit(change)

    def make_group(self, zone: list[int], stem: str, name: str) -> None:
        """A group from scenario `stem` with its home on `zone` of the map shown; selected."""
        gid = WM.free_id(set(self.ids()), slug(name))
        new = {"id": gid, "name": name, "scenario": stem, "home": zone}
        self.selection = ("group", gid)
        self.on_map_(lambda m: m.setdefault("groups", []).append(new), rows=True)

    def far_maps(self) -> list[dict]:
        """The world's other maps with a map file (a road's far end)."""
        mid = (self.wmap() or {}).get("id")
        return [m for m in self.maps() if m.get("id") != mid and self.map_doc(m.get("map")) is not None]

    def road_far_end(self, near: list[int]) -> None:
        """A road's near end marked: the far map, its zone and its arrival picked, then the road made."""
        mid = (self.wmap() or {}).get("id")
        rows = [
            (f"{m.get('id')}  {self.map_name(m.get('map'))}", str(m.get("id")), self.map_doc(m.get("map")) is not None)
            for m in self.maps()
            if m.get("id") != mid
        ]

        def far(fid: object) -> None:
            fdoc = self.wmap_doc(fid) if isinstance(fid, str) and fid else None
            if fdoc is None:
                return

            def zoned(fz: object) -> None:
                if not isinstance(fz, list):
                    return

                def arrived(at: object) -> None:
                    if isinstance(at, list):
                        self.make_road(near, str(fid), fz, at)

                self.ed.show(self.picker(f"{fid}: the road's arrival", fdoc, str(fid), at=fz[:2]), arrived)

            self.ed.show(self.picker(f"{fid}: the road's end", fdoc, str(fid), zone=True), zoned)

        self.ed.show(FarMapPickPresenter(rows), far)

    def picker(self, title: str, mdoc: object, mid: str, *, zone: bool = False, at: object = None) -> MapPickPresenter:
        """The map picker on map file `mdoc` (the world's map `mid`), its marks numbered."""
        return MapPickPresenter(
            title,
            mdoc.data,
            self.marks_on(mid),
            zone=zone,
            at=at,
            tileset=self.tileset(),  # type: ignore[attr-defined]
        )

    def stand_cell(self, zone: list[int]) -> list[int]:
        """The zone's first cell (row by row) a party can stand on, on the map shown (none: its first cell)."""
        grid = self.placer.grid
        solid = grid.get("solid", ()) if grid is not None else ()
        for y in range(zone[1], zone[3] + 1):
            for x in range(zone[0], zone[2] + 1):
                if (x, y) not in solid:
                    return [x, y]
        return zone[:2]

    def make_road(self, near: list[int], fid: str, far: list[int], at: list[int]) -> None:
        """The road from `near` on the map shown to `far` on map `fid` (arriving at `at`); its near end selected."""
        m = self.wmap() or {}
        rid = WM.free_id(set(self.ids()), "road")
        name = f"{self.map_name(m.get('map'))} to {self.map_name(self.map_file_of(fid))}"
        ends = [
            {"map": m.get("id"), "zone": near, "arrive": self.stand_cell(near)},
            {"map": fid, "zone": far, "arrive": at},
        ]
        self.selection = ("road", rid, 0)
        self.edit(lambda d: d.setdefault("roads", []).append({"id": rid, "name": name, "ends": ends}))

    def put_start(self) -> None:
        """`s`: the world's start on the map shown and the cursor's cell."""
        cell, mid = self.placer.cursor, (self.wmap() or {}).get("id")
        if cell is None or mid is None:
            return

        def change(d: dict) -> None:
            self.start_of(d)["map"] = mid
            self.start_of(d)["at"] = [cell[0], cell[1]]

        self.edit(change)
        self.ed.values.pop("wd-at", None)

    def rezone(self) -> None:
        """`z`: mark a new zone for the selected thing (an unplaced one: a way into it on the map shown)."""
        sel = self.selection
        if sel is None:
            self.ed.notify("Select something on the map (or among the unplaced) first", WARNING)
            return
        what = {
            "entry": f"{sel[1]}'s zone",
            "road": f"{sel[1]}'s end on this map",
            "group": f"{sel[1]}'s home",
            "place": f"a way into {sel[1]}",
            "map": f"a way down to {sel[1]}",
        }[sel[0]]
        self.making = "zone"
        self.mark(what)

    def apply_zone(self, zone: list[int]) -> None:
        """The re-marked zone: the selected entry's zone, road end's zone or group's home; an unplaced one placed."""
        sel = self.selection
        if sel is None:
            return
        kind = sel[0]
        if kind == "entry":
            self.on_entry(lambda e: e.__setitem__("zone", zone), sel[1], rows=True)
        elif kind == "road":
            self.set_end(sel[2], "zone", zone)
            self.forget()
        elif kind == "group":
            self.on_group(lambda g: g.__setitem__("home", zone), rows=True)
        else:
            self.place_unplaced(kind, sel[1], zone)

    def place_unplaced(self, kind: str, rid: str, zone: list[int]) -> None:
        """An entry on `zone` of the map shown into the unplaced place or map `rid`, selected."""
        taken = set(self.ids())
        if kind == "place":
            eid = WM.free_id(taken, f"{rid}_door")
            name = (self.place(pid=rid) or {}).get("name") or rid
        else:
            eid = WM.free_id(taken, f"to_{rid}")
            name = self.map_name(self.map_file_of(rid))
        new = {"id": eid, "name": name, "zone": zone, "to": {kind: rid}}
        self.selection = ("entry", eid)
        self.on_map_(lambda m: m.setdefault("entries", []).append(new), rows=True)

    def remove_selected(self) -> None:
        """Delete: the selected entry (its place or map left unplaced), road or group off the map."""
        sel = self.selection
        if sel is None:
            self.ed.notify("Nothing selected", WARNING)
        elif sel[0] == "entry":
            e = self.entry() or {}
            eid, link = sel[1], WM.link_of(e)
            self.selection = link if link[0] else None
            self.on_map_(
                lambda m: m.__setitem__("entries", [x for x in WM.entries_of(m) if x.get("id") != eid]), rows=True
            )
        elif sel[0] == "road":
            rid = sel[1]

            def change(d: dict) -> None:
                d["roads"] = [r for r in self.roads(d) if r.get("id") != rid]
                if not d["roads"]:
                    d.pop("roads")

            self.selection = None
            self.edit(change)
        elif sel[0] == "group":
            self.remove_group()
        elif sel[0] == "place":
            self.ed.notify("remove place (in its details) removes it for good", WARNING)
        else:
            self.ed.notify("The Maps section's remove takes a map out of the world", WARNING)

    def remove_group(self) -> None:
        """Delete on the placer: the selected group leaves the map (an emptied list is removed)."""
        g = self.group()
        if g is None:
            return
        gid = g.get("id")

        def change(m: dict) -> None:
            m["groups"] = [x for x in m.get("groups") or [] if not (isinstance(x, dict) and x.get("id") == gid)]
            if not m["groups"]:
                m.pop("groups")

        self.selection = None
        self.on_map_(change, rows=True)

    def go_down(self) -> None:
        """`>`: the map the selected entry leads to."""
        e = self.entry()
        link = WM.link_of(e) if e is not None else ("", None)
        if link[0] != "map":
            why = "a place has no map below" if link[0] == "place" else "select an entry into a map first"
            self.ed.notify(why, WARNING)
            return
        mids = [m.get("id") for m in self.maps()]
        if link[1] not in mids:
            self.ed.notify(f"no map {link[1]!r} in the world", WARNING)
            return
        self.show_map(mids.index(link[1]))

    def go_up(self) -> None:
        """`<`: the map whose entry leads to the map shown, that entry selected."""
        mid = (self.wmap() or {}).get("id")
        for k, m in enumerate(self.maps()):
            for e in WM.entries_of(m):
                if WM.link_of(e) == ("map", mid):
                    self.show_map(k, ("entry", e.get("id")))
                    return
        self.ed.notify(f"no map above {mid}", WARNING)

    # ------------------------------------------------------------------ the roster, maps, places, people, stories

    def add_roster(self) -> None:
        """+ fighter or creature: an entry at the end of the roster."""
        m, doc = self.model, self.doc
        opts: list[tuple[Text | str, str, bool]] = [
            (f"fighter: {o.label}", f"sheet:{o.source.path}", True) for o in m.sheet_owners()
        ]
        opts += [
            (f"creature: {o.creature.get('id')} ({o.label})", f"creature:{o.creature.get('id')}", True)
            for o in m.creature_owners()
        ]

        def got(oid: object) -> None:
            if not isinstance(oid, str) or not oid or doc is None:
                return
            what, _, rest = oid.partition(":")
            if what == "creature":
                e = {"creature": rest}
            else:
                o = m.sheet_owner_at(rest)
                if o is None:
                    return
                e = {"sheet": m.sheet_ref(doc.source.path.parent, o)}  # type: ignore[attr-defined]
            self.edit(lambda d: self.party(d).setdefault("roster", []).append(e))

        self.ed.show(person_picker(opts), got)

    def remove_roster(self) -> None:
        """remove: the highlighted entry off the roster; an emptied roster is removed (anyone may come)."""
        i = self.ed.highlighted.get("wd-roster")
        if i is None or not (self.doc and self.doc.roster()):  # type: ignore[attr-defined]
            return

        def change(d: dict) -> None:
            roster = self.party(d).get("roster")
            if isinstance(roster, list) and i < len(roster):
                roster.pop(i)
            if not roster:
                self.party(d).pop("roster", None)

        self.edit(change)

    def add_map(self) -> None:
        """+ map: a new map (a free id, turn 1, no file yet), shown; the start when it is the first."""
        mid = WM.free_id(set(self.ids()), "map")
        n = len(self.maps())

        def change(d: dict) -> None:
            d.setdefault("maps", []).append({"id": mid, "map": "", "turn": 1, "entries": []})
            if not self.start_of(d).get("map"):
                self.start_of(d)["map"] = mid
                self.start_of(d).setdefault("at", [1, 1])

        self.at_map, self.selection = n, None
        self.edit(change)

    def remove_map(self) -> None:
        """remove: the map shown leaves the world (what leads to it is the lint's to report)."""
        if self.wmap() is None:
            return
        at = min(self.at_map, len(self.maps()) - 1)
        self.selection = None
        self.edit(lambda d: d["maps"].pop(at))

    def remove_place(self) -> None:
        """Remove place: the selected place and every entry into it leave the world."""
        p = self.place()
        if p is None:
            return
        pid = p.get("id")

        def change(d: dict) -> None:
            d["places"] = [x for x in WM.objects_of(d, "places") if x.get("id") != pid]
            for m in WM.objects_of(d, "maps"):
                if isinstance(m.get("entries"), list):
                    m["entries"] = [e for e in WM.entries_of(m) if WM.link_of(e) != ("place", pid)]

        self.selection = None
        self.edit(change)

    def add_npc(self) -> None:
        """+ NPC: a new NPC (a free id, the first common creature, the first place's first preset), shown."""
        taken = {n.get("id") for n in self.npcs()}
        k = 1
        while f"npc{k}" in taken:
            k += 1
        place = next((p for p in WM.objects_of(self.data, "places") if isinstance(p.get("id"), str)), {})
        from fights.present.editor import scenarios as SC  # noqa: PLC0415  the creature templates' one place

        creature = next(iter(c.get("id") for c in SC.creature_templates(self.model)), "man")
        new = {
            "id": f"npc{k}",
            "name": f"Npc {k}",
            "creature": creature,
            "home": {"place": place.get("id", ""), "preset": "barman"},
        }
        self.at_npc = len(self.npcs())
        self.edit(lambda d: d.setdefault("npcs", []).append(copy.deepcopy(new)))

    def remove_npc(self) -> None:
        """remove: the NPC shown off the world."""
        if self.npc() is not None:
            at = min(self.at_npc, len(self.npcs()) - 1)
            self.edit(lambda d: AR.drop(d, at, "npcs"))

    def no_shop(self) -> None:
        """No shop: the NPC's shop removed."""
        self.on_npc(lambda n: n.pop("shop", None), rows=True)

    def add_arc(self) -> None:
        """+ arc: a new arc (a free id, the first campaign, no places yet), shown."""
        taken = set(self.ids()) | {a.get("id") for a in self.arcs()}
        k = 1
        while f"arc{k}" in taken:
            k += 1
        first = next((doc for doc in self.model.campaigns if not doc.deleted), None)
        new = {"id": f"arc{k}", "campaign": first.source.path.stem if first else "", "places": {}}
        self.at_arc = len(self.arcs())
        self.edit(lambda d: d.setdefault("arcs", []).append(copy.deepcopy(new)))

    def remove_arc(self) -> None:
        """remove: the arc shown off the world."""
        if self.arc() is not None:
            at = min(self.at_arc, len(self.arcs()) - 1)
            self.edit(lambda d: AR.drop(d, at))

    # ------------------------------------------------------------------ picking cells and zones on a map

    def open_picker(self, title: str, mid: object, cid: str, *, zone: bool, then: Callable | None = None) -> None:
        """The map picker on the world's map `mid` (its file as the editor holds it); what is picked goes in `cid`.

        `then(value)`: what a pick does (default: the field `cid` set to it, as a typed value would be).
        """
        mdoc = self.wmap_doc(mid)
        if mdoc is None:
            self.ed.notify(f"No map {mid!r} to pick on: give it a map file first", WARNING)
            return
        comp = K.find(self.ed.view(), cid)
        now = WM.parse_cells(getattr(comp, "value", ""))
        at = now[:2] if isinstance(now, list) and len(now) >= WM.XY else None

        def got(value: object) -> None:
            if isinstance(value, list):
                text = WM.cells_text(value)
                self.ed.values[cid] = text
                self.on_changed(cid, text)

        self.ed.show(self.picker(title, mdoc, str(mid), zone=zone, at=at), then or got)

    def pick_start(self) -> None:
        """The start cell's pick button: the picker on the start map."""
        start = self.data.get("start") if isinstance(self.data.get("start"), dict) else {}
        self.open_picker("The start cell", start.get("map"), "wd-at", zone=False)

    def pick_entry_zone(self) -> None:
        """The selected entry's zone pick button: the picker on the map shown."""
        e = self.entry() or {}
        self.open_picker(f"{e.get('id')}: zone", (self.wmap() or {}).get("id"), "wd-ezone", zone=True)

    def pick_entry_arrive(self) -> None:
        """The selected entry's `arrive` pick button: the picker on the map it leads to."""
        e = self.entry() or {}
        kind, target = WM.link_of(e)
        if kind != "map":
            self.ed.notify("An entry into a place has no arrival cell", WARNING)
            return
        self.open_picker(f"{e.get('id')}: arrive", target, "wd-earrive", zone=False)

    def pick_end(self, what: str, i: int) -> None:
        """A pick button of the selected road's end `i`: its zone or its `arrive`, on the end's map."""
        r = self.road() or {}
        ends = r.get("ends") or []
        end = ends[i] if i < len(ends) and isinstance(ends[i], dict) else {}
        key = what[8:]
        title = f"{r.get('id')}, end {i + 1}: {key}"
        self.open_picker(title, end.get("map"), f"wd-end{key}-{i}", zone=what.endswith("zone"))

    def pick_group_home(self) -> None:
        """The home's pick button: the picker on the map shown, a zone."""
        g = self.group() or {}
        self.open_picker(f"{g.get('id')}: home", (self.wmap() or {}).get("id"), "wd-ghome", zone=True)

    def pick_group_at(self) -> None:
        """The start cell's pick button: the picker on the map shown, a cell."""
        g = self.group() or {}
        self.open_picker(f"{g.get('id')}: at", (self.wmap() or {}).get("id"), "wd-gat", zone=False)

    def pick_map(self) -> None:
        """The map shown's file: the editor's maps (one with lint errors or levels dimmed); written as its file name."""
        self.pick_map_file(lambda name: self.on_map_(lambda m: m.__setitem__("map", name), rows=True))

    def pick_scenario(self) -> None:
        """The place's scenario: the editor's scenarios (one with lint errors dimmed); written as its file stem."""
        self.pick_scenario_for(lambda stem, _name: self.on_place(lambda p: p.__setitem__("scenario", stem), rows=True))

    def pick_group_scenario(self) -> None:
        """The group's scenario: the editor's scenarios (one with lint errors dimmed); written as its file stem."""
        self.pick_scenario_for(lambda stem, _name: self.on_group(lambda g: g.__setitem__("scenario", stem), rows=True))

    # ------------------------------------------------------------------ New, Copy, Delete, JSON

    def new_world(self) -> None:
        """New world: ask its name; it starts with a party of two and no map."""

        def done(r: dict) -> None:
            path = self.ed.folders.new_path("world")
            data = {"name": r["name"], "party": {"size": 2}, "start": {"map": "", "at": [1, 1]}, "maps": []}
            self.add_world(data | {"places": []}, path)

        self.ed.ask(
            [Ask("name", label="name")], "New world (written on ctrl+s)", lambda v: WM.check_new(self.model, v), done
        )

    def copy_world(self) -> None:
        """The open world as "<name> copy", in a new `<uuid4>.json` next to it; written on save."""
        src = self.doc
        if self.model.worlds_root is None or src is None:
            self.ed.notify("Open a world to copy it (--worlds)", WARNING)
            return
        base = f"{src.name} copy"
        name, n = base, 2
        while WM.name_taken(self.model, name):
            name, n = f"{base} {n}", n + 1
        data = copy.deepcopy(src.data)
        data["name"] = name
        self.add_world(data, FN.new_path(src.source.path.parent), like=src.source)  # type: ignore[attr-defined]

    def add_world(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new world in the tree, unsaved (its file is written on ctrl+s), opened, the tree's cursor on it."""
        root = self.model.worlds_root
        src = Source(
            "world", path, data, dirty=True, trailing=True, rel=path.relative_to(root).as_posix(), layout="compact"
        )
        if like is not None:
            src.indent, src.newline, src.trailing, src.layout = like.indent, like.newline, like.trailing, like.layout
        doc = WorldDoc(src, new=True)
        self.model.worlds.append(doc)
        self.open(doc)
        self.ed.cursor_on("world", doc)

    def delete_world(self) -> None:
        """Delete the open world, once confirmed (chronicles under way can't go on without it)."""
        doc = self.doc
        if doc is None:
            self.ed.notify("Open a world to delete it", WARNING)
            return
        self.ed.confirm_delete(
            f"Delete the world {doc.name!r} ({doc.source.rel})? Chronicles of it can't go on without it.",
            lambda: self.drop(doc),
        )

    def drop(self, doc: WorldDoc) -> None:
        """A world deleted: out of the tree and every list; its file goes on ctrl+s."""
        m = self.model
        if doc not in m.worlds:
            return
        m.worlds.remove(doc)
        doc.deleted = True
        m.trash.append(doc)
        if m.world is doc:
            m.world = None
            self.ed.clear_panel()

    def apply_json(self) -> None:
        """Apply the JSON tab to the open world (one undo step)."""
        doc = self.doc
        if doc is None or (new := self.ed.json_object("a world")) is None:
            return
        if new == doc.data:
            self.ed.notify("JSON applied (no change)")
            return
        doc.snapshot()
        doc.restore(new)
        doc.source.dirty = doc.touched()
        self.open(doc)
        self.ed.notify("JSON applied", INFO)
