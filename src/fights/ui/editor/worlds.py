"""The editor's world area (editor.py): the form for a world file of `--worlds DIR`.

`WorldForm` (`#form-world`, `app.world_form`) edits the name, the briefing, the party's size and roster (entries added
from the editor's fighters and creatures, removed), the start (a map among the world's maps, a cell typed `x,y`, or
`s` on the placer), the maps one at a time (picked in the map list; added, removed): each with its id, a map file
picked from the editor's maps, its `turn` and `sight`, and the world placer of the map shown (ui/editor/
world_placer.py), on which entries, places, maps below, roads and groups are made (`p`, `m`, `r`, `g`), selected
(Enter, a click, a row of the list) and edited in the details under it. The selection is `(kind, key)` by ids:
`("entry", id)`, `("road", id, end)`, `("group", id)`, `("place", id)` and `("map", id)` for the unplaced. A `pick`
button beside every cell and zone of the details opens that map in the map picker (ui/editor/mappick.py). The people
(ui/editor/npcs.py) and the stories (ui/editor/world_arcs.py) close the form. Its lint is balance.world_lint() on what
the editor holds (its maps, scenarios and campaigns); New / Copy / Delete come through the app's dispatch().
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, ContentSwitcher, Input, Label, OptionList, Select, Static
from textual.widgets.option_list import Option

from fights.engine import balance as B
from fights.ui.editor import layers as LY
from fights.ui.editor.campaigns import StepScenarioPickScreen, free_id
from fights.ui.editor.dialogs import Ask, AskScreen
from fights.ui.editor.docs import WorldDoc, slug
from fights.ui.editor.mappick import MapPickScreen, Mark, marks_at
from fights.ui.editor.maps import paint_grid, stacked_rows
from fights.ui.editor.npcs import NpcSection
from fights.ui.editor.world_arcs import ArcSection
from fights.ui.editor.tournaments import DimPickScreen, ParticipantPickScreen
from fights.ui.editor.world_groups import GROUP_BUTTONS, GroupFields
from fights.ui.editor.world_placer import WorldPlacer
from fights.ui.ticks import Tick

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual import events
    from textual.app import ComposeResult

    from fights.editor import EditorApp
    from fights.ui.editor.docs import Source

TEXT_FIELDS = {"wd-name": "name", "wd-briefing": "briefing"}  # the world's own text fields (blank: key removed)
NUMBER_FIELDS = {"wd-turn": "turn", "wd-sight": "sight", "wd-nsight": "night_sight"}  # blank: key removed
ENTRY_FIELDS = {"wd-eid": "id", "wd-ename": "name", "wd-ezone": "zone", "wd-earrive": "arrive"}  # the entry selected
PLACE_FIELDS = {
    "wd-pid": "id",
    "wd-pname": "name",
    "wd-side": "side",
    "wd-pbrief": "briefing",
    "wd-win": "win_text",
    "wd-lose": "lose_text",
    "wd-done": "done_text",
}
ROAD_FIELDS = {"wd-rid": "id", "wd-rname": "name"}  # a road's text fields
ROAD_NUMBERS = {"wd-rturn": "turn", "wd-rrisk": "risk"}  # a road's whole numbers (blank: key removed, the default)
KEEP_BLANK = ("name", "id")  # fields written even when blank (the lint says what is wrong)
BUTTONS = {  # a button's id -> the form's method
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
    **GROUP_BUTTONS,
}
ROAD_ENDS = 2  # a road's two ends
ZONE_LEN = 4  # a zone: x1, y1, x2, y2
XY = 2  # a cell: x, y
PICKS = ("pickendzone", "pickendarrive")  # the pick buttons beside a road's ends
SIDE_W = 40  # the list's width beside the placer
PLACER_MAX_H = 24  # the placer's height at most (bigger maps scroll, or the overview `v`)
NO_FILE = "Pick the map's file first"
BROKEN = "The map's rows or legend are broken: fix them in the map's JSON tab."
MARKING = {  # what the hint says is being marked, by the key that started it
    "place": "a new place's zone (then its scenario)",
    "map": "the zone of a way down to a new map (then its file)",
    "road": "the road's end on this map (then the far map)",
    "group": "a new group's home (then its scenario)",
}
PLACER_HELP = (
    "On the map: Enter or a click selects what lies on a cell (again: the next one there), and so "
    "does a row of the list. p makes a place, m a map below, r a road to another map, g a group: each marks a zone "
    "first (Enter on two opposite corners, or a drag; Esc cancels), then asks what it is. s puts the start on the "
    "cursor. z re-marks the selected thing's zone, or places the selected unplaced one; Delete takes it off the map. "
    "> goes down into the map the selected entry leads to, < up to the map above. v is the overview."
)
KEYS_HELP = "Nothing selected. " + PLACER_HELP  # the details with nothing selected


def cells_text(v: object) -> str:
    """A cell or a zone as the form shows it: "4,6" or "10,3,12,5"."""
    return ",".join(str(n) for n in v) if isinstance(v, list) else ""


def parse_cells(text: str) -> object:
    """A cell or zone typed in the form: "4,6" is [4, 6]; anything else as typed (the lint says why)."""
    parts = [p.strip() for p in text.replace(" ", ",").split(",") if p.strip()]
    return [int(p) for p in parts] if parts and all(p.isdigit() for p in parts) else text.strip()


def number(text: str) -> object:
    """A whole number typed in the form, else the text (the lint says why)."""
    text = text.strip()
    return int(text) if text.isdigit() else text


def valid_zone(v: object) -> bool:
    """A zone the placer can shade: four whole numbers from 0."""
    return isinstance(v, list) and len(v) == ZONE_LEN and all(type(n) is int and n >= 0 for n in v)


def to_value(link: object) -> str:
    """An entry's `to` as "map:town" or "place:anchor"."""
    if isinstance(link, dict) and len(link) == 1:
        ((k, v),) = link.items()
        return f"{k}:{v}"
    return ""


def link_of(e: dict) -> tuple[str, object]:
    """Where an entry leads: ("place", id), ("map", id), or ("", None)."""
    to = e.get("to") if isinstance(e.get("to"), dict) else {}
    if "place" in to:
        return "place", to["place"]
    if "map" in to:
        return "map", to["map"]
    return "", None


def entry_label(e: dict) -> str:
    """An entry as the placer's list names it: "The Anchor → place anchor"."""
    return f"{e.get('name') or e.get('id')} → {to_value(e.get('to')).replace(':', ' ')}"


class MapFilePickScreen(DimPickScreen):
    """An overworld map's file: the editor's maps, the ones with levels or lint errors dimmed."""

    TITLE_TEXT = "The overworld map (Enter); the dimmed ones have errors or levels. Esc cancels"


class FarMapPickScreen(DimPickScreen):
    """A road's far end: the world's other maps, the ones without a map file dimmed."""

    TITLE_TEXT = "The map at the road's other end (Enter); the dimmed ones have no map file. Esc cancels"


class WorldForm(GroupFields, VerticalScroll):
    """The world form: name, briefing, party, start, the roster, the map shown with its placer and details."""

    at_map = 0  # the map the form shows (an index into `maps`)
    selection: tuple | None = None  # what is selected on the placer: (kind, key...) by ids
    making: str | None = None  # what p / m / r / g / z is making while its zone and pickers are under way
    opened: tuple[str, str] | None = None  # what editor --open showed: (place | entry | npc, its id)

    @property
    def editor(self) -> EditorApp:
        """The editor app (the open world, its folders, the shared helpers)."""
        return self.app

    def compose(self) -> ComposeResult:
        """The fields, the roster, the map list and the map shown with its placer, list and details."""
        for wid, label, hint in (
            ("wd-name", "name", "The world's name"),
            ("wd-briefing", "briefing", "What the world is about (the start menu and the world screen)"),
            ("wd-size", "party size", "How many fighters the player picks at the start (1 to 6)"),
        ):
            with Horizontal(classes="tnline"):
                yield Label(label)
                yield Input(id=wid, compact=True, tooltip=hint)
        with Horizontal(classes="tnline"):
            yield Label("start")
            yield Select([], id="wd-start", prompt="(no map)", compact=True)
            yield Input(id="wd-at", compact=True, tooltip="The party's first cell on the start map: x,y")
            yield Button("pick", id="wd-pickat", compact=True, tooltip="Pick the start cell on the start map")
        yield Label("Roster", classes="tnhead")
        yield Static("", id="wd-anyone")
        yield OptionList(id="wd-roster")
        with Horizontal(classes="cpbar"):
            yield Button("+ fighter or creature", id="wd-radd", compact=True, tooltip="Add to the roster")
            yield Button("remove", id="wd-rremove", compact=True, tooltip="Take the selected entry off the roster")
        yield Label("Maps", classes="tnhead")
        with Horizontal(classes="cpbar"):
            yield Select([], id="wd-map", prompt="(no map)", compact=True)
            yield Button("+ map", id="wd-madd", compact=True, tooltip="Add an overworld map")
            yield Button("remove", id="wd-mremove", compact=True, tooltip="Remove the map shown")
        with Vertical(id="wd-mapbox"):
            for wid, label, hint in (
                ("wd-mid", "id", "The map's id (snake_case, unique among the world's ids; renamed where it is used)"),
                ("wd-turn", "turn", "Half-days one move turn takes on this map (14: a week, 1: half a day)"),
                ("wd-sight", "sight", "Cells the party sees around it (blank: 2)"),
                (
                    "wd-nsight",
                    "night sight",
                    "Cells seen at night on a half-day map (blank: half the sight, at least 1)",
                ),
            ):
                with Horizontal(classes="tnline"):
                    yield Label(label)
                    yield Input(id=wid, compact=True, tooltip=hint)
            with Horizontal(classes="tnline"):
                yield Label("map file")
                yield Button("(pick a map)", id="wd-mapfile", compact=True, tooltip="Pick the overworld map")
            yield Static("", id="wd-hint")
            with Horizontal(id="wd-body"):
                yield WorldPlacer(id="wd-placer")
                with Vertical(id="wd-column"):
                    yield OptionList(id="wd-things")
                    yield Label("Unplaced (no entry leads there: select one, z on the map places it)", id="wd-unhead")
                    yield OptionList(id="wd-unplaced")
            yield from self.compose_details()
        yield NpcSection(id="wd-npcs")
        yield ArcSection(id="wd-arcs")

    def compose_details(self) -> ComposeResult:
        """The selected thing's fields: an entry with its place, a road, a group; the keys when nothing is."""
        with Vertical(id="wd-details"):
            yield Static(Text(KEYS_HELP, "dim"), id="wd-keys")
            yield Static("", id="wd-mapnote")
            with Vertical(id="wd-entrybox"):
                yield Label("Entry", classes="cphead")
                for wid, label, hint in (
                    ("wd-eid", "id", "The entry's id (snake_case, unique among the world's ids)"),
                    ("wd-ename", "name", "The entry's name, as the world screen says it"),
                ):
                    with Horizontal(classes="tnline"):
                        yield Label(label)
                        yield Input(id=wid, compact=True, tooltip=hint)
                with Horizontal(classes="tnline"):
                    yield Label("zone")
                    yield Input(id="wd-ezone", compact=True, tooltip="x1,y1,x2,y2 on the map shown (z re-marks it)")
                    yield Button("pick", id="wd-pickezone", compact=True, tooltip="Pick the zone on this map")
                with Horizontal(classes="tnline", id="wd-arriveline"):
                    yield Label("arrive")
                    yield Input(id="wd-earrive", compact=True, tooltip="x,y on the map it leads to (blank: its exit)")
                    yield Button(
                        "pick", id="wd-pickearrive", compact=True, tooltip="Pick the arrival on the map it leads to"
                    )
                yield Static("", id="wd-eto")
            with Vertical(id="wd-placebox"):
                yield Label("Place", classes="cphead")
                for wid, label, hint in (
                    ("wd-pid", "id", "The place's id (snake_case; renamed in its entry, the NPCs' homes and the arcs)"),
                    ("wd-pname", "name", "The place's name"),
                    ("wd-side", "side", "The party's side in the scenario (blank: its first slot's)"),
                    ("wd-pbrief", "briefing", "What the fight screen says before the fight"),
                    ("wd-win", "win text", "What the history says when the party wins"),
                    ("wd-lose", "lose text", "What the history says when the party loses"),
                    ("wd-done", "done text", "What entering it again says once it is done"),
                ):
                    with Horizontal(classes="tnline"):
                        yield Label(label)
                        yield Input(id=wid, compact=True, tooltip=hint)
                with Horizontal(classes="tnline"):
                    yield Label("scenario")
                    yield Button(
                        "(pick a scenario)", id="wd-scenario", compact=True, tooltip="Pick the place's scenario"
                    )
                yield Tick("once (done after a win)", id="wd-once", compact=True)
                yield Tick("peace (opens in peace: walk, talk, leave by an exit)", id="wd-peace", compact=True)
                yield Button(
                    "remove place", id="wd-premove", compact=True, tooltip="Remove the place (and its entry) for good"
                )
            yield from self.compose_roads()
            yield from self.compose_groups()

    def compose_roads(self) -> ComposeResult:
        """The selected road's fields and its two ends."""
        with Vertical(id="wd-roadbox"):
            yield Label("Road", classes="cphead")
            for wid, label, hint in (
                ("wd-rid", "id", "The road's id (snake_case, unique among the world's ids)"),
                ("wd-rname", "name", "The road's name, as the world screen shows it"),
                ("wd-rturn", "turn", "Half-days the crossing takes (blank: 0, a seam between neighbour maps)"),
                ("wd-rrisk", "risk", "A long crossing's chance of an encounter, a digit 0 to 9 (blank: 0)"),
                ("wd-rtable", "encounters", "Scenario x2 night; Other scenario (blank: the destination map's table)"),
            ):
                with Horizontal(classes="tnline"):
                    yield Label(label)
                    yield Input(id=wid, compact=True, tooltip=hint)
            yield Label("Ends (map, zone, arrive; pick: on the map)", classes="cphead")
            yield Vertical(id="wd-ends")

    # ------------------------------------------------------------------ what the open world is
    @property
    def doc(self) -> WorldDoc:
        """The open world."""
        return self.editor.world

    @property
    def data(self) -> dict:
        """The open world's record."""
        return self.doc.data

    @property
    def placer(self) -> WorldPlacer:
        """The world placer."""
        return self.query_one("#wd-placer", WorldPlacer)

    def wmap(self, d: dict | None = None) -> dict | None:
        """The map the form shows (in `d`, default the record)."""
        v = (self.data if d is None else d).get("maps")
        if not isinstance(v, list) or not v:
            return None
        item = v[min(self.at_map, len(v) - 1)]
        return item if isinstance(item, dict) else None

    @staticmethod
    def _maps(d: dict) -> list[dict]:
        """The maps of record `d` that are objects."""
        v = d.get("maps")
        return [m for m in v if isinstance(m, dict)] if isinstance(v, list) else []

    @staticmethod
    def _entries(m: dict | None) -> list[dict]:
        """The entries of map `m` that are objects."""
        v = (m or {}).get("entries")
        return [e for e in v if isinstance(e, dict)] if isinstance(v, list) else []

    @staticmethod
    def _list(d: dict, key: str) -> list[dict]:
        """The items of the list `key` of `d` that are objects."""
        v = d.get(key)
        return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []

    def roads(self, d: dict | None = None) -> list[dict]:
        """The open world's roads (those that are objects)."""
        return self._list(self.data if d is None else d, "roads")

    def ids(self) -> list[str]:
        """Every map's, entry's, place's, road's and group's id (those that are strings)."""
        maps = self.doc.maps()
        entries = [e for m in maps for e in self._entries(m)]
        groups = [g for m in maps for g in self.groups(m)]
        every = [*maps, *entries, *self.doc.places(), *self.roads(), *groups]
        return [x["id"] for x in every if isinstance(x.get("id"), str)]

    # ------------------------------------------------------------------ the selection
    def entry(self, d: dict | None = None, eid: object = None) -> dict | None:
        """The selected entry (or entry `eid`) of the map shown, in `d` (default the record)."""
        if eid is None:
            sel = self.selection
            if not sel or sel[0] != "entry":
                return None
            eid = sel[1]
        return next((e for e in self._entries(self.wmap(d)) if e.get("id") == eid), None)

    def place(self, d: dict | None = None, pid: object = None) -> dict | None:
        """The selected place (an unplaced one, or the one the selected entry leads to), or place `pid`, in `d`."""
        d = self.data if d is None else d
        if pid is None:
            sel = self.selection
            if sel and sel[0] == "place":
                pid = sel[1]
            elif (e := self.entry(d)) is not None and link_of(e)[0] == "place":
                pid = link_of(e)[1]
            else:
                return None
        return next((p for p in self._list(d, "places") if p.get("id") == pid), None)

    def road(self, d: dict | None = None, rid: object = None) -> dict | None:
        """The selected road (or road `rid`) in `d` (default the record)."""
        if rid is None:
            sel = self.selection
            if not sel or sel[0] != "road":
                return None
            rid = sel[1]
        return next((r for r in self.roads(d) if r.get("id") == rid), None)

    def unplaced(self) -> list[tuple[str, str]]:
        """The places and the maps (but the start map) no entry leads to: ("place" | "map", id)."""
        led = {link_of(e) for m in self.doc.maps() for e in self._entries(m)}
        start = self.data.get("start") if isinstance(self.data.get("start"), dict) else {}
        out = [("place", p["id"]) for p in self.doc.places() if isinstance(p.get("id"), str)]
        out += [
            ("map", m["id"]) for m in self.doc.maps() if isinstance(m.get("id"), str) and m["id"] != start.get("map")
        ]
        return [(k, i) for k, i in out if (k, i) not in led]

    def valid_selection(self) -> None:
        """A selection that names nothing any more becomes none."""
        sel = self.selection
        if sel is None:
            return
        kind = sel[0]
        ok = {
            "entry": lambda: self.entry() is not None,
            "road": lambda: self.road() is not None,
            "group": lambda: self.group() is not None,
            "place": lambda: ("place", sel[1]) in self.unplaced(),
            "map": lambda: ("map", sel[1]) in self.unplaced(),
        }.get(kind, lambda: False)()
        if not ok:
            self.selection = None

    def select(self, sel: tuple | None) -> None:
        """Select `sel` (None: nothing) and show it."""
        self.selection = sel
        self.refresh_placer()
        self.refresh_details()

    # ------------------------------------------------------------------ selection and drawing
    def select_world(self, doc: WorldDoc) -> None:
        """Edit a world in the middle panel (its first map shown, nothing selected)."""
        ed = self.editor
        ed.owner = ed.new_owner = None
        ed.action, ed.char, ed.map = None, None, None
        if ed.world is not doc:
            self.at_map = 0
            self.selection = self.making = None
        ed.world = doc
        ed.mode, ed.new_kind = "world", "world"
        ed.show_form()
        ed.records.show_matchup(on=False)
        self.refresh_form()
        ed.show_json()
        ed.set_subtitle(f"world: {doc.source.rel}")
        self.world_changed(now=True)

    def open_record(self, rid: str) -> str | None:
        """The open world's place, entry or NPC `rid` shown and highlighted (editor --open); why not, or None.

        A place: the map holding its entry, the entry selected (an unplaced place: selected among the unplaced); an
        entry: its map, it selected; an NPC: the NPC shown. The highlighted details are scrolled to and outlined, and
        `opened` says what it is ((kind, id)).
        """
        entries = [(k, e) for k, m in enumerate(self.doc.maps()) for e in self._entries(m)]
        places = [p.get("id") for p in self.doc.places()]
        npcs = [n.get("id") for n in self.query_one(NpcSection).npcs()]
        if rid in places:
            into = next(((k, e) for k, e in entries if link_of(e) == ("place", rid)), None)
            if into is not None:
                self.at_map, self.selection = into[0], ("entry", into[1].get("id"))
            else:
                self.selection = ("place", rid)
            kind, box = "place", "#wd-placebox"
        elif (hit := next(((k, e) for k, e in entries if e.get("id") == rid), None)) is not None:
            self.at_map, self.selection = hit[0], ("entry", rid)
            kind, box = "entry", "#wd-entrybox"
        elif rid in npcs:
            self.query_one(NpcSection).at_npc = npcs.index(rid)
            kind, box = "npc", "#wd-npcbox"
        else:
            return f"{self.data.get('name', self.doc.name)} has no place, entry or NPC {rid!r}"
        self.refresh_form()
        self.opened = (kind, rid)
        target = self.query_one(box)
        target.add_class("opened")
        target.styles.outline = ("round", "orange")
        self.call_after_refresh(self.scroll_to_widget, target, top=True)
        return None

    def refresh_form(self) -> None:
        """Every widget from the open world's data."""
        data = self.data
        party = data.get("party") if isinstance(data.get("party"), dict) else {}
        start = data.get("start") if isinstance(data.get("start"), dict) else {}
        self.put("#wd-name", data.get("name"))
        self.put("#wd-briefing", data.get("briefing"))
        self.put("#wd-size", party.get("size"))
        self.put("#wd-at", cells_text(start.get("at")))
        self.refresh_choices()
        self.refresh_roster()
        self.refresh_map()
        self.query_one(NpcSection).refresh_npcs()
        self.query_one(ArcSection).refresh_arcs()

    def put(self, wid: str, value: object) -> None:
        """An input's text from a value (None: blank), set only when it differs."""
        text = "" if value is None else str(value)
        box = self.query_one(wid, Input)
        if box.value != text:
            box.value = text

    def refresh_choices(self) -> None:
        """The start and map lists."""
        mids = [m.get("id") for m in self.doc.maps()]
        start = (self.data.get("start") or {}).get("map") if isinstance(self.data.get("start"), dict) else None
        sel = self.query_one("#wd-start", Select)
        sel.set_options(
            [(str(i), str(i)) for i in dict.fromkeys([*mids, *([start] if isinstance(start, str) else [])])]
        )
        if isinstance(start, str) and start:
            sel.value = start
        maps = self.query_one("#wd-map", Select)
        maps.set_options([(f"{k + 1}. {i}", str(k)) for k, i in enumerate(mids)])
        if mids:
            self.at_map = min(self.at_map, len(mids) - 1)
            maps.value = str(self.at_map)

    def refresh_roster(self) -> None:
        """The roster list, and whether anyone may come."""
        roster = self.doc.roster()
        ol = self.query_one("#wd-roster", OptionList)
        at = ol.highlighted
        ol.clear_options()
        form = self.editor.campaign_form
        ol.add_options([Option(form.person_label(i, p)) for i, p in enumerate(roster or [], 1)])
        if ol.option_count:
            ol.highlighted = min(max(at or 0, 0), ol.option_count - 1)
        anyone = "" if roster else "(no roster: any fighter of the fighters folder or common creature can come)"
        self.query_one("#wd-anyone", Static).update(Text(anyone, "dim"))
        ol.display = bool(roster)

    def refresh_map(self) -> None:
        """The map shown: its fields, its placer, its list and the details (no map: the box hidden)."""
        m = self.wmap()
        box = self.query_one("#wd-mapbox", Vertical)
        box.display = m is not None
        if m is None:
            return
        self.put("#wd-mid", m.get("id"))
        self.put("#wd-turn", m.get("turn"))
        self.put("#wd-sight", m.get("sight"))
        self.put("#wd-nsight", m.get("night_sight"))
        self.query_one("#wd-mapfile", Button).label = self.map_name(m.get("map"))
        self.refresh_placer()
        self.refresh_details()

    def refresh_placer(self) -> None:
        """The placer from the map shown (its file as the editor holds it), the list beside it, the unplaced."""
        self.valid_selection()
        m = self.wmap() or {}
        mid = m.get("id")
        mdoc = self.map_doc(m.get("map"))
        grid = paint_grid(mdoc.data) if mdoc is not None else None
        placer = self.placer
        placer.owner = self
        placer.empty = NO_FILE if mdoc is None else BROKEN
        marks = self.marks_on(str(mid)) if grid is not None else []
        start = self.data.get("start") if isinstance(self.data.get("start"), dict) else {}
        at = start.get("at")
        cell = (
            (at[0], at[1])
            if start.get("map") == mid and isinstance(at, list) and len(at) == XY and all(type(n) is int for n in at)
            else None
        )
        placer.selected = next((k for k, mk in enumerate(marks) if (mk.kind, *mk.key) == self.selection), None)
        placer.show(grid, stacked_rows(mdoc.data) if grid is not None else [], marks, cell)
        self.refresh_things(marks)
        self.refresh_unplaced()
        self.fit_body()

    def refresh_things(self, marks: list[Mark]) -> None:
        """The list beside the placer: each numbered thing, the selected one highlighted."""
        ol = self.query_one("#wd-things", OptionList)
        ol.set_options([Option(f"{k} {mk.label}", id=str(k - 1)) for k, mk in enumerate(marks, 1)])
        ol.display = bool(marks)
        if self.placer.selected is not None:
            ol.highlighted = self.placer.selected

    def refresh_unplaced(self) -> None:
        """The unplaced places and maps under the list (none: hidden), the selected one highlighted."""
        items = self.unplaced()
        ol = self.query_one("#wd-unplaced", OptionList)
        names = {p.get("id"): p.get("name") for p in self.doc.places()}
        files = {m.get("id"): self.map_name(m.get("map")) for m in self.doc.maps()}
        ol.set_options(
            [Option(f"{k} {i}  ({names.get(i) if k == 'place' else files.get(i)})", id=f"{k}:{i}") for k, i in items]
        )
        ol.display = self.query_one("#wd-unhead", Label).display = bool(items)
        if self.selection and tuple(self.selection) in items:
            ol.highlighted = items.index(tuple(self.selection))

    def fit_body(self) -> None:
        """The placer beside the list when the whole map and the list fit the form, else above it."""
        body, placer = self.query_one("#wd-body", Horizontal), self.placer
        width = self.content_size.width
        if not width:  # not laid out yet (the form was hidden): once it is
            if self.editor.mode == "world":
                self.call_after_refresh(self.fit_body)
            return
        grid = placer.grid
        need_w, need_h = (2 * grid["w"] + 2, grid["h"] + 2) if grid is not None else (0, 3)
        side = grid is not None and need_w + SIDE_W <= width
        placer.styles.width = need_w if side else "1fr"
        placer.styles.height = min(need_h, PLACER_MAX_H)
        body.set_class(not side, "stacked")

    def on_resize(self, _ev: events.Resize) -> None:
        """A resize: the placer beside or above the list again."""
        if self.editor.mode == "world" and self.editor.world is not None:
            self.fit_body()

    def refresh_details(self) -> None:
        """The details under the list: the selected entry with its place, a road, a group, an unplaced map."""
        sel = self.selection
        e, p, r = self.entry(), self.place(), self.road()
        self.query_one("#wd-keys", Static).display = sel is None
        note = self.query_one("#wd-mapnote", Static)
        note.display = bool(sel) and sel[0] == "map"
        if note.display:
            wm = next((m for m in self.doc.maps() if m.get("id") == sel[1]), {})
            note.update(
                Text(
                    f"Map {sel[1]} ({self.map_name(wm.get('map'))}): no entry leads to it. z marks a way down to it "
                    "on the map shown; the Maps list above shows it.",
                    "dim",
                )
            )
        self.query_one("#wd-entrybox", Vertical).display = e is not None
        if e is not None:
            kind, target = link_of(e)
            self.put("#wd-eid", e.get("id"))
            self.put("#wd-ename", e.get("name"))
            self.put("#wd-ezone", cells_text(e.get("zone")))
            self.put("#wd-earrive", cells_text(e.get("arrive")))
            self.query_one("#wd-arriveline").display = kind == "map"
            wm = next((m for m in self.doc.maps() if m.get("id") == target), {})
            leads = f"leads to the map {target} ({self.map_name(wm.get('map'))}); > goes down into it"
            self.query_one("#wd-eto", Static).update(
                Text(leads if kind == "map" else f"leads to the place {target}", "dim")
            )
        self.query_one("#wd-placebox", Vertical).display = p is not None
        if p is not None:
            self.refresh_place(p)
        self.query_one("#wd-roadbox", Vertical).display = r is not None
        if r is not None:
            self.refresh_road(r)
        self.refresh_groups()

    def refresh_place(self, p: dict) -> None:
        """The place's fields."""
        for wid, key in PLACE_FIELDS.items():
            self.put(f"#{wid}", p.get(key))
        self.query_one("#wd-scenario", Button).label = self.editor.campaign_form.scenario_name(p.get("scenario"))
        once = self.query_one("#wd-once", Tick)
        if once.value != (p.get("once", True) is not False):
            once.value = p.get("once", True) is not False
        peace = self.query_one("#wd-peace", Tick)
        if peace.value != bool(p.get("peace")):
            peace.value = bool(p.get("peace"))

    def refresh_road(self, r: dict) -> None:
        """The road's fields and its two ends."""
        for wid, key in (*ROAD_FIELDS.items(), *ROAD_NUMBERS.items()):
            self.put(f"#{wid}", r.get(key))
        self.put("#wd-rtable", LY.table_text(r.get("encounters")))
        ends = r.get("ends") if isinstance(r.get("ends"), list) else []
        mids = [str(m.get("id")) for m in self.doc.maps()]
        rows = []
        for k, end in enumerate(e if isinstance(e, dict) else {} for e in ends):
            here = end.get("map")
            opts = [(i, i) for i in dict.fromkeys([*mids, *([here] if isinstance(here, str) and here else [])])]
            rows.append(
                Horizontal(
                    Select(opts, value=here if here in dict(opts) else Select.BLANK, name=f"endmap:{k}", compact=True),
                    Input(cells_text(end.get("zone")), name=f"endzone:{k}", compact=True, tooltip="x1,y1,x2,y2"),
                    Button("pick", name=f"pickendzone:{k}", compact=True, tooltip="Pick the zone on this end's map"),
                    Input(cells_text(end.get("arrive")), name=f"endarrive:{k}", compact=True, tooltip="x,y"),
                    Button("pick", name=f"pickendarrive:{k}", compact=True, tooltip="Pick the arrival on this map"),
                    classes="cprow wdend",
                )
            )
        holder = self.query_one("#wd-ends", Vertical)
        holder.remove_children()
        holder.mount_all(rows)

    def map_doc(self, raw: object) -> object:
        """The editor's map a world map names: by file stem or name (any case), or by its file name."""
        if not isinstance(raw, str) or not raw:
            return None
        want = raw.lower()
        for d in self.editor.maps:
            if want in (d.source.path.stem.lower(), d.source.path.name.lower(), d.name.lower(), d.source.rel.lower()):
                return d
        return None

    def map_name(self, raw: object) -> str:
        """A world map's file by name when the editor holds it, else as written."""
        mdoc = self.map_doc(raw)
        if mdoc is not None:
            return mdoc.name
        return "(pick a map)" if not raw else repr(raw)

    def wmap_doc(self, mid: object) -> object:
        """The editor's map file of the world's map `mid`, or None."""
        wm = next((m for m in self.doc.maps() if m.get("id") == mid), None)
        return self.map_doc(wm.get("map")) if wm is not None else None

    # ------------------------------------------------------------------ editing
    def edit(self, change: Callable[[dict], None], *, rows: bool = True) -> None:
        """Apply `change` to the open world's data as one undo step, then redraw (`rows`: the details too) and lint."""
        doc = self.doc
        trial = copy.deepcopy(doc.data)
        change(trial)
        if trial == doc.data:
            self.refresh_placer()
            return
        doc.snapshot()
        doc.restore(trial)
        doc.source.dirty = doc.touched()
        self.editor.show_dirty()
        if rows:
            self.refresh_choices()
            self.refresh_roster()
            self.refresh_map()
            self.query_one(NpcSection).refresh_npcs()
            self.query_one(ArcSection).refresh_arcs()
        else:
            self.refresh_placer()
        self.editor.show_json()
        self.world_changed()

    def on_map(self, change: Callable[[dict], None], *, rows: bool = False) -> None:
        """`change` on the map shown."""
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

    @staticmethod
    def setter(key: str, value: object) -> Callable[[dict], None]:
        """A change writing `key` (a blank value removes it, unless the key is always written)."""

        def change(d: dict) -> None:
            if value not in ("", None) or key in KEEP_BLANK:
                d[key] = value
            else:
                d.pop(key, None)

        return change

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A field typed."""
        ev.stop()
        if self.editor.world is None or ev.value != ev.input.value:
            return
        wid, value = ev.input.id, ev.value
        what, _, i = (ev.input.name or "").partition(":")
        if wid in TEXT_FIELDS:
            self.edit(self.setter(TEXT_FIELDS[wid], value), rows=False)
        elif wid == "wd-size":
            self.edit(lambda d: self.party(d).__setitem__("size", number(value)), rows=False)
        elif wid == "wd-at":
            self.edit(lambda d: self.start(d).__setitem__("at", parse_cells(value)), rows=False)
        elif wid == "wd-mid":
            self.rename_map(value)
        elif wid in NUMBER_FIELDS:
            self.on_map(self.setter(NUMBER_FIELDS[wid], number(value) if value.strip() else ""))
        elif wid in ENTRY_FIELDS:
            self.entry_input(wid, value)
        elif wid == "wd-pid":
            self.rename_place(value)
        elif wid in PLACE_FIELDS:
            self.on_place(self.setter(PLACE_FIELDS[wid], value))
        elif not self.group_input(wid, value):
            self.road_input(wid, what, i, value)

    def entry_input(self, wid: str, value: str) -> None:
        """A field of the selected entry typed (a blank `arrive` removed); a new id keeps it selected."""
        e = self.entry()
        if e is None:
            return
        key, eid = ENTRY_FIELDS[wid], e.get("id")
        text = parse_cells(value) if key in ("zone", "arrive") else value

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
            for x in self._maps(d):
                for e in self._entries(x):
                    if link_of(e) == ("map", old):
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
        self.refresh_choices()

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
            for x in self._maps(d):
                for e in self._entries(x):
                    if link_of(e) == ("place", old):
                        e["to"] = {"place": new}
            for n in self._list(d, "npcs"):
                if isinstance(n.get("home"), dict) and n["home"].get("place") == old:
                    n["home"]["place"] = new
            for a in self._list(d, "arcs"):
                places = a.get("places") if isinstance(a.get("places"), dict) else {}
                for sid, pid in places.items():
                    if pid == old:
                        places[sid] = new
                if isinstance(a.get("start"), dict) and a["start"].get("enter") == old:
                    a["start"]["enter"] = new

        if self.selection == ("place", old):
            self.selection = ("place", new)
        self.edit(change, rows=False)
        self.query_one(NpcSection).refresh_npcs()
        self.query_one(ArcSection).refresh_arcs()

    def road_input(self, wid: str | None, what: str, i: str, value: str) -> None:
        """A road's field typed: its id, name, turn, risk, table, or an end's zone or `arrive`."""
        r = self.road()
        if r is None:
            return
        rid = r.get("id")
        if wid in ROAD_FIELDS:
            if wid == "wd-rid" and self.selection:
                self.selection = ("road", value, *self.selection[2:])
            self.on_road(self.setter(ROAD_FIELDS[wid], value), rid=rid)
        elif wid in ROAD_NUMBERS:
            self.on_road(self.setter(ROAD_NUMBERS[wid], number(value) if value.strip() else ""), rid=rid)
        elif wid == "wd-rtable":
            entries, why = LY.parse_table(value, lambda n: LY.scenario_file(n, self.editor.scenarios_root))
            if why is None:
                self.on_road(self.setter("encounters", entries or ""), rid=rid)
        elif what in ("endzone", "endarrive"):
            self.set_end(int(i), what[3:], parse_cells(value))

    def set_end(self, k: int, key: str, value: object) -> None:
        """A field of the selected road's end `k`."""

        def change(r: dict) -> None:
            ends = r.get("ends")
            if isinstance(ends, list) and k < len(ends) and isinstance(ends[k], dict):
                ends[k][key] = value

        self.on_road(change)

    def party(self, d: dict) -> dict:
        """The record's party (made when it isn't an object)."""
        if not isinstance(d.get("party"), dict):
            d["party"] = {}
        return d["party"]

    def start(self, d: dict) -> dict:
        """The record's start (made when it isn't an object)."""
        if not isinstance(d.get("start"), dict):
            d["start"] = {}
        return d["start"]

    def on_select_changed(self, ev: Select.Changed) -> None:
        """The start map, the map shown, a group's `when`, a road end's map."""
        ev.stop()
        if self.editor.world is None or ev.value != ev.select.value or ev.value is Select.BLANK:
            return
        value = str(ev.value)
        what, _, i = (ev.select.name or "").partition(":")
        if ev.select.id == "wd-start":
            self.edit(lambda d: self.start(d).__setitem__("map", value), rows=False)
        elif ev.select.id == "wd-map":
            if value.isdigit() and int(value) != self.at_map:
                self.show_map(int(value))
        elif self.group_select(ev.select.id, value):
            return
        elif what == "endmap":
            self.set_end(int(i), "map", value)

    def show_map(self, at: int, sel: tuple | None = None) -> None:
        """Show map `at` with `sel` selected (a marking under way is dropped)."""
        self.at_map, self.selection, self.making = at, sel, None
        self.placer.marking = self.placer.anchor = None
        self.refresh_choices()
        self.refresh_map()

    def on_checkbox_changed(self, ev: Tick.Changed) -> None:
        """`once` ticked or not (ticked: the default, left unwritten); `peace` (unticked: the default, unwritten)."""
        ev.stop()
        if self.editor.world is not None and ev.checkbox.id == "wd-gchase":
            self.group_chase(ev.value)
            return
        p = self.place() if self.editor.world is not None else None
        if p is None:
            return
        on, key = ev.value, "peace" if ev.checkbox.id == "wd-peace" else "once"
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

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """The buttons, a road end's pick buttons."""
        ev.stop()
        if self.editor.world is None:
            return
        what, _, rest = (ev.button.name or "").partition(":")
        if what in PICKS:
            self.pick_end(what, int(rest))
        elif (act := BUTTONS.get(ev.button.id or "")) is not None:
            getattr(self, act)()

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """A row of the placer's list or of the unplaced list highlighted: that thing selected."""
        ev.stop()
        ol = ev.option_list
        if self.editor.world is None or ol.highlighted != ev.option_index:
            return
        if ol.id == "wd-things":
            marks = self.placer.marks
            k = int(ev.option.id or 0)
            sel = (marks[k].kind, *marks[k].key) if k < len(marks) else None
        elif ol.id == "wd-unplaced":
            kind, _, rid = (ev.option.id or "").partition(":")
            sel = (kind, rid)
        else:
            return
        if sel != self.selection:
            self.select(sel)

    # ------------------------------------------------------------------ the placer's keys
    def placer_moved(self) -> None:
        """The placer redrawn: its hint line."""
        self.query_one("#wd-hint", Static).update(Text(self.placer.hint(), "bold"))

    def placer_select(self, cell: tuple[int, int]) -> None:
        """Enter or a click on a cell: what lies there selected (again: the next one there; nothing: none)."""
        marks = self.placer.marks
        here = marks_at(marks, cell)
        now = self.placer.selected
        if not here:
            k = None
        elif now in here:
            k = here[(here.index(now) + 1) % len(here)]
        else:
            k = here[0]
        self.select(None if k is None else (marks[k].kind, *marks[k].key))

    def placer_key(self, what: str) -> None:
        """A placer key: make a thing, the start, re-mark, remove, up or down."""
        if what in ("place", "map", "group"):
            self.making = what
            self.placer.mark(MARKING[what])
        elif what == "road":
            if not self.far_maps():
                self.editor.notify("A road needs another map with a file", severity="warning")
                return
            self.making = what
            self.placer.mark(MARKING[what])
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

    def placer_cancel(self) -> None:
        """Esc while marking: nothing made."""
        self.making = None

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

    def scenario_rows(self) -> list[tuple[Text | str, str, bool]]:
        """The editor's scenarios for a picker: (label, file stem, pickable), one with lint errors dimmed."""
        form = self.editor.scenario_form
        rows: list[tuple[Text | str, str, bool]] = []
        for d in self.editor.scenarios:
            errors = form.scenario_problems(d)[0]
            label = Text(d.name, "dim" if errors else "bold")
            if errors:
                label.append(f"  {errors[0]}", "dim italic")
            rows.append((label, d.source.path.stem, not errors))
        return rows

    def pick_scenario_for(self, then: Callable[[str, str], None]) -> None:
        """The scenario picker; `then(stem, name)` with the one picked (Esc: nothing)."""
        names = {d.source.path.stem: d.name for d in self.editor.scenarios}

        def got(stem: str | None) -> None:
            if stem:
                then(stem, names.get(stem, stem))

        self.editor.push_screen(StepScenarioPickScreen(self.scenario_rows()), got)

    def map_file_rows(self) -> list[tuple[Text | str, str, bool]]:
        """The editor's maps for the map-file picker: (label, file name, pickable), one with errors or levels dimmed."""
        form = self.editor.map_form
        rows: list[tuple[Text | str, str, bool]] = []
        for d in self.editor.maps:
            errors = form.map_problems(d)[0]
            bad = errors[0] if errors else ("it has levels" if d.data.get("levels") else "")
            label = Text(d.name, "dim" if bad else "bold")
            if bad:
                label.append(f"  {bad}", "dim italic")
            rows.append((label, d.source.path.name, not bad))
        return rows

    def pick_map_file(self, then: Callable[[str], None]) -> None:
        """The map-file picker; `then(file name)` with the one picked (Esc: nothing)."""

        def got(name: str | None) -> None:
            if name:
                then(name)

        self.editor.push_screen(MapFilePickScreen(self.map_file_rows()), got)

    def make_place(self, zone: list[int], stem: str, name: str) -> None:
        """A place from scenario `stem` and its entry on `zone` of the map shown, in one edit; the entry selected."""
        taken = set(self.ids())
        pid = free_id(taken, slug(name))
        eid = free_id(taken | {pid}, f"{pid}_door")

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
        name = mdoc.name if mdoc is not None else Path(fname).stem
        taken = set(self.ids())
        mid = free_id(taken, slug(name))
        eid = free_id(taken | {mid}, f"to_{mid}")

        def change(d: dict) -> None:
            m = self.wmap(d)
            d.setdefault("maps", []).append({"id": mid, "map": fname, "turn": 1, "entries": []})
            if m is not None:
                m.setdefault("entries", []).append({"id": eid, "name": name, "zone": zone, "to": {"map": mid}})

        self.selection = ("entry", eid)
        self.edit(change)

    def make_group(self, zone: list[int], stem: str, name: str) -> None:
        """A group from scenario `stem` with its home on `zone` of the map shown; selected."""
        gid = free_id(set(self.ids()), slug(name))
        new = {"id": gid, "name": name, "scenario": stem, "home": zone}
        self.selection = ("group", gid)
        self.on_map(lambda m: m.setdefault("groups", []).append(new), rows=True)

    def far_maps(self) -> list[dict]:
        """The world's other maps with a map file (a road's far end)."""
        mid = (self.wmap() or {}).get("id")
        return [m for m in self.doc.maps() if m.get("id") != mid and self.map_doc(m.get("map")) is not None]

    def road_far_end(self, near: list[int]) -> None:
        """A road's near end marked: the far map, its zone and its arrival picked, then the road made."""
        mid = (self.wmap() or {}).get("id")
        rows: list[tuple[Text | str, str, bool]] = [
            (f"{m.get('id')}  {self.map_name(m.get('map'))}", str(m.get("id")), self.map_doc(m.get("map")) is not None)
            for m in self.doc.maps()
            if m.get("id") != mid
        ]

        def far(fid: str | None) -> None:
            fdoc = self.wmap_doc(fid) if fid else None
            if fdoc is None:
                return

            def zoned(fz: list | None) -> None:
                if fz is None:
                    return

                def arrived(at: list | None) -> None:
                    if at is not None:
                        self.make_road(near, str(fid), fz, at)

                self.editor.push_screen(
                    MapPickScreen(f"{fid}: the road's arrival", fdoc.data, self.marks_on(str(fid)), at=fz[:2]), arrived
                )

            self.editor.push_screen(
                MapPickScreen(f"{fid}: the road's end", fdoc.data, self.marks_on(str(fid)), zone=True), zoned
            )

        self.editor.push_screen(FarMapPickScreen(rows), far)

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
        rid = free_id(set(self.ids()), "road")
        name = f"{self.map_name(m.get('map'))} to {self.map_name(self.map_file_of(fid))}"
        ends = [
            {"map": m.get("id"), "zone": near, "arrive": self.stand_cell(near)},
            {"map": fid, "zone": far, "arrive": at},
        ]
        self.selection = ("road", rid, 0)
        self.edit(lambda d: d.setdefault("roads", []).append({"id": rid, "name": name, "ends": ends}))

    def map_file_of(self, mid: object) -> object:
        """The map file the world's map `mid` names."""
        return next((m.get("map") for m in self.doc.maps() if m.get("id") == mid), None)

    def put_start(self) -> None:
        """`s`: the world's start on the map shown and the cursor's cell."""
        cell, mid = self.placer.cursor, (self.wmap() or {}).get("id")
        if cell is None or mid is None:
            return

        def change(d: dict) -> None:
            self.start(d)["map"] = mid
            self.start(d)["at"] = [cell[0], cell[1]]

        self.edit(change)
        self.put("#wd-at", cells_text([cell[0], cell[1]]))

    def rezone(self) -> None:
        """`z`: mark a new zone for the selected thing (an unplaced one: a way into it on the map shown)."""
        sel = self.selection
        if sel is None:
            self.editor.notify("Select something on the map (or among the unplaced) first", severity="warning")
            return
        what = {
            "entry": f"{sel[1]}'s zone",
            "road": f"{sel[1]}'s end on this map",
            "group": f"{sel[1]}'s home",
            "place": f"a way into {sel[1]}",
            "map": f"a way down to {sel[1]}",
        }[sel[0]]
        self.making = "zone"
        self.placer.mark(what)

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
            self.refresh_details()
        elif kind == "group":
            self.on_group(lambda g: g.__setitem__("home", zone), rows=True)
        else:
            self.place_unplaced(kind, sel[1], zone)

    def place_unplaced(self, kind: str, rid: str, zone: list[int]) -> None:
        """An entry on `zone` of the map shown into the unplaced place or map `rid`, selected."""
        taken = set(self.ids())
        if kind == "place":
            eid = free_id(taken, f"{rid}_door")
            name = (self.place(pid=rid) or {}).get("name") or rid
        else:
            eid = free_id(taken, f"to_{rid}")
            name = self.map_name(self.map_file_of(rid))
        new = {"id": eid, "name": name, "zone": zone, "to": {kind: rid}}
        self.selection = ("entry", eid)
        self.on_map(lambda m: m.setdefault("entries", []).append(new), rows=True)

    def remove_selected(self) -> None:
        """Delete: the selected entry (its place or map left unplaced), road or group off the map."""
        sel = self.selection
        if sel is None:
            self.editor.notify("Nothing selected", severity="warning")
        elif sel[0] == "entry":
            e = self.entry() or {}
            eid, link = sel[1], link_of(e)
            self.selection = link if link[0] else None
            self.on_map(
                lambda m: m.__setitem__("entries", [x for x in self._entries(m) if x.get("id") != eid]), rows=True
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
            self.editor.notify("remove place (in its details) removes it for good", severity="warning")
        else:
            self.editor.notify("The Maps section's remove takes a map out of the world", severity="warning")

    def go_down(self) -> None:
        """`>`: the map the selected entry leads to."""
        e = self.entry()
        link = link_of(e) if e is not None else ("", None)
        if link[0] != "map":
            why = "a place has no map below" if link[0] == "place" else "select an entry into a map first"
            self.editor.notify(why, severity="warning")
            return
        mids = [m.get("id") for m in self.doc.maps()]
        if link[1] not in mids:
            self.editor.notify(f"no map {link[1]!r} in the world", severity="warning")
            return
        self.show_map(mids.index(link[1]))

    def go_up(self) -> None:
        """`<`: the map whose entry leads to the map shown, that entry selected."""
        mid = (self.wmap() or {}).get("id")
        for k, m in enumerate(self.doc.maps()):
            for e in self._entries(m):
                if link_of(e) == ("map", mid):
                    self.show_map(k, ("entry", e.get("id")))
                    return
        self.editor.notify(f"no map above {mid}", severity="warning")

    # ------------------------------------------------------------------ the roster, maps and places
    def add_roster(self) -> None:
        """+ fighter or creature: an entry at the end of the roster."""
        ed = self.editor
        opts: list[tuple[Text | str, str, bool]] = [
            (f"fighter: {o.label}", f"sheet:{o.source.path}", True) for o in ed.sheet_owners()
        ]
        opts += [
            (f"creature: {o.creature.get('id')} ({o.label})", f"creature:{o.creature.get('id')}", True)
            for o in ed.creature_owners()
        ]

        def got(oid: str | None) -> None:
            if not oid:
                return
            what, _, rest = oid.partition(":")
            if what == "creature":
                e = {"creature": rest}
            else:
                sform = ed.scenario_form
                o = sform.sheet_owner_at(rest)
                if o is None:
                    return
                e = {"sheet": sform.sheet_ref(self.doc.source.path.parent, o)}
            self.edit(lambda d: self.party(d).setdefault("roster", []).append(e))

        ed.push_screen(ParticipantPickScreen(opts), got)

    def remove_roster(self) -> None:
        """remove: the highlighted entry off the roster; an emptied roster is removed (anyone may come)."""
        ol = self.query_one("#wd-roster", OptionList)
        i = ol.highlighted if ol.option_count else None
        if i is None:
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
        mid = free_id(set(self.ids()), "map")
        n = len(self.doc.maps())

        def change(d: dict) -> None:
            d.setdefault("maps", []).append({"id": mid, "map": "", "turn": 1, "entries": []})
            if not self.start(d).get("map"):
                self.start(d)["map"] = mid
                self.start(d).setdefault("at", [1, 1])

        self.at_map, self.selection = n, None
        self.edit(change)

    def remove_map(self) -> None:
        """remove: the map shown leaves the world (what leads to it is the lint's to report)."""
        if self.wmap() is None:
            return
        at = min(self.at_map, len(self.doc.maps()) - 1)
        self.selection = None
        self.edit(lambda d: d["maps"].pop(at))

    def remove_place(self) -> None:
        """Remove place: the selected place and every entry into it leave the world."""
        p = self.place()
        if p is None:
            return
        pid = p.get("id")

        def change(d: dict) -> None:
            d["places"] = [x for x in self._list(d, "places") if x.get("id") != pid]
            for m in self._maps(d):
                if isinstance(m.get("entries"), list):
                    m["entries"] = [e for e in self._entries(m) if link_of(e) != ("place", pid)]

        self.selection = None
        self.edit(change)

    # ------------------------------------------------------------------ picking cells and zones on a map
    def marks_on(self, mid: str) -> list[Mark]:
        """The world's entries, road ends and group homes on map `mid`, numbered alike by the placer and the picker."""
        out: list[Mark] = []
        maps = [m for m in self.doc.maps() if m.get("id") == mid]
        for m in maps:
            out += [
                Mark(entry_label(e), e["zone"], "entry", (e.get("id"),))
                for e in self._entries(m)
                if valid_zone(e.get("zone"))
            ]
        for r in self.roads():
            ends = [e for e in r.get("ends") or [] if isinstance(e, dict)]
            for k, end in enumerate(ends):
                if end.get("map") == mid and valid_zone(end.get("zone")):
                    other = ends[1 - k].get("map") if len(ends) == ROAD_ENDS else "?"
                    out.append(Mark(f"{r.get('id')} → {other}", end["zone"], "road", (r.get("id"), k)))
        for m in maps:
            out += [
                Mark(f"group {g.get('name') or g.get('id')}", g["home"], "group", (g.get("id"),))
                for g in self.groups(m)
                if valid_zone(g.get("home"))
            ]
        return out

    def open_picker(self, title: str, mid: object, box: Input, *, zone: bool) -> None:
        """The map picker on the world's map `mid` (its file as the editor holds it); what is picked goes in `box`."""
        mdoc = self.wmap_doc(mid)
        if mdoc is None:
            self.editor.notify(f"No map {mid!r} to pick on: give it a map file first", severity="warning")
            return
        now = parse_cells(box.value)
        at = now[:2] if isinstance(now, list) and len(now) >= XY else None

        def got(value: list | None) -> None:
            if value is not None:
                box.value = cells_text(value)

        self.editor.push_screen(MapPickScreen(title, mdoc.data, self.marks_on(str(mid)), zone=zone, at=at), got)

    def named_input(self, name: str) -> Input | None:
        """The form's input with widget name `name` (a road end's), or None."""
        return next((w for w in self.query(Input) if w.name == name), None)

    def pick_start(self) -> None:
        """The start cell's pick button: the picker on the start map."""
        start = self.data.get("start") if isinstance(self.data.get("start"), dict) else {}
        self.open_picker("The start cell", start.get("map"), self.query_one("#wd-at", Input), zone=False)

    def pick_entry_zone(self) -> None:
        """The selected entry's zone pick button: the picker on the map shown."""
        e = self.entry() or {}
        box = self.query_one("#wd-ezone", Input)
        self.open_picker(f"{e.get('id')}: zone", (self.wmap() or {}).get("id"), box, zone=True)

    def pick_entry_arrive(self) -> None:
        """The selected entry's `arrive` pick button: the picker on the map it leads to."""
        e = self.entry() or {}
        kind, target = link_of(e)
        if kind != "map":
            self.editor.notify("An entry into a place has no arrival cell", severity="warning")
            return
        self.open_picker(f"{e.get('id')}: arrive", target, self.query_one("#wd-earrive", Input), zone=False)

    def pick_end(self, what: str, i: int) -> None:
        """A pick button of the selected road's end `i`: its zone or its `arrive`, on the end's map."""
        r = self.road() or {}
        ends = r.get("ends") or []
        end = ends[i] if i < len(ends) and isinstance(ends[i], dict) else {}
        box = self.named_input(f"end{what[8:]}:{i}")
        if box is not None:
            title = f"{r.get('id')}, end {i + 1}: {what[8:]}"
            self.open_picker(title, end.get("map"), box, zone=what.endswith("zone"))

    def pick_map(self) -> None:
        """The map shown's file: the editor's maps (one with lint errors or levels dimmed); written as its file name."""
        self.pick_map_file(lambda name: self.on_map(lambda m: m.__setitem__("map", name), rows=True))

    def pick_scenario(self) -> None:
        """The place's scenario: the editor's scenarios (one with lint errors dimmed); written as its file stem."""
        self.pick_scenario_for(lambda stem, _name: self.on_place(lambda p: p.__setitem__("scenario", stem), rows=True))

    # ------------------------------------------------------------------ lint and summary
    def world_problems(self, doc: WorldDoc) -> tuple[list, list]:
        """balance.world_lint() on what the editor holds (its maps, sheets, creatures and scenarios)."""
        form = self.editor.scenario_form

        def sheet_for(p: str | Path) -> dict | None:
            o = form.sheet_owner_at(p)
            return o.source.data if o is not None else B.read_sheet_file(Path(p))

        def scenario_for(path: str) -> tuple[dict | None, list[str]]:
            key = Path(path).resolve()
            sdoc = next((d for d in self.editor.scenarios if d.source.path.resolve() == key), None)
            if sdoc is None:
                return B.read_scenario_file(path)
            return sdoc.data, form.scenario_problems(sdoc)[0]

        def map_for(path: str) -> tuple[dict | None, list[str]]:
            key = Path(path).resolve()
            mdoc = next((d for d in self.editor.maps if d.source.path.resolve() == key), None)
            if mdoc is None:
                return B.read_world_map(path)
            return mdoc.data, self.editor.map_form.map_problems(mdoc)[0]

        def campaign_for(path: str) -> tuple[dict | None, list[str]]:
            key = Path(path).resolve()
            cdoc = next((d for d in self.editor.campaigns if d.source.path.resolve() == key), None)
            if cdoc is None:
                return B.read_campaign_file(path, hooks)
            return cdoc.data, self.editor.campaign_form.campaign_problems(cdoc)[0]

        hooks = {
            "sheet_for": sheet_for,
            "creatures": {t.get("id"): t for t in form.creature_templates() if isinstance(t, dict)},
            "scenarios": self.editor.scenarios_root,
            "scenario_for": scenario_for,
            "bases": form.scenario_sheet_bases(),
            "search": self.editor.fighters_root,
        }

        return B.world_lint(
            doc.data,
            doc.source.path,
            maps=self.editor.maps_root,
            scenarios=self.editor.scenarios_root,
            map_for=map_for,
            scenario_for=scenario_for,
            sheet_for=sheet_for,
            creatures=form.creature_templates(),
            sheet_bases=form.scenario_sheet_bases(),
            sheet_root=self.editor.fighters_root,
            campaigns=self.editor.campaigns_root,
            campaign_for=campaign_for,
        )

    def world_changed(self, *, now: bool = False) -> None:
        """Lint the open world into #problems (debounced 0.2 s after an edit) and show its summary."""
        return self.editor.debounce("_world_timer", self.show_world_problems, now=now)

    def show_world_problems(self) -> None:
        """Lint the open world into #problems and show its summary."""
        ed = self.editor
        ed.show_problems("world", ed.world, self.world_problems, self.show_world_summary)

    def show_world_summary(self) -> None:
        """The party, the maps as a tree with their entries, the places."""
        if self.editor.mode != "world" or (box := self.editor.stats_box()) is None:
            return
        doc = self.doc
        t = Text()
        t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
        party = doc.data.get("party") if isinstance(doc.data.get("party"), dict) else {}
        roster = doc.roster()
        t.append(f"a party of {party.get('size', '?')}, " + (f"from {len(roster)}" if roster else "from anyone"))
        t.append("\n\n")
        for m in doc.maps():
            t.append(f"{m.get('id')}", "bold").append(f"  {self.map_name(m.get('map'))}, turn {m.get('turn')}\n")
            for e in self._entries(m):
                t.append(f"  {e.get('id')} → {to_value(e.get('to'))}\n", "dim")
        for p in doc.places():
            name = self.editor.campaign_form.scenario_name(p.get("scenario"))
            t.append(f"{p.get('id')}", "bold").append(f"  {name}\n", "dim")
        for r in self.roads():
            ends = " ↔ ".join(str(e.get("map")) for e in r.get("ends") or [] if isinstance(e, dict))
            t.append(f"{r.get('id')}", "bold").append(f"  {ends}\n", "dim")
        t.append(
            "\nThe maps are a tree under the start map: every other map is reached by exactly one entry, and each "
            "place by one entry. A map's turn is how many half-days one move takes there. Roads link two maps that "
            "need not be parent and child, both ways; they don't change the tree.\n",
            "dim",
        )
        box.update(t)

    # ------------------------------------------------------------------ new, copy, delete, JSON
    def name_taken(self, name: str, doc: WorldDoc | None = None) -> bool:
        """Whether another world than `doc` has `name` (case-insensitive)."""
        return any(d is not doc and d.name.lower() == name.lower() for d in self.editor.worlds)

    def check_new(self, values: dict) -> str | None:
        """Why a new world's name won't do, or None."""
        name = values["name"]
        if not name:
            return "A world needs a name."
        if self.name_taken(name):
            return f"Another world is named {name!r}."
        if self.editor.worlds_root is None:
            return "No worlds folder (--worlds)."
        return None

    def new_world(self) -> None:
        """New world: ask its name; it starts with a party of two and no map."""

        def done(r: dict | None) -> None:
            if r:
                path = self.editor.folders.new_path("world")
                data = {"name": r["name"], "party": {"size": 2}, "start": {"map": "", "at": [1, 1]}, "maps": []}
                self.add_world(data | {"places": []}, path)

        self.editor.push_screen(
            AskScreen(self.check_new, [Ask("name", label="name")], heading="New world (written on ctrl+s)"), done
        )

    def copy_world(self) -> None:
        """The open world as "<name> copy", in a new `<uuid4>.json` next to it; written on save."""
        if self.editor.worlds_root is None or self.editor.world is None:
            return self.editor.notify("Open a world to copy it (--worlds)", severity="warning")
        self.editor.copy_doc(self.editor.world, self.name_taken, self.add_world)
        return None

    def add_world(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new world in the tree, unsaved (its file is written on ctrl+s), and open it."""
        self.editor.add_doc(
            "world",
            data,
            path,
            like=like,
            root=self.editor.worlds_root,
            make=WorldDoc,
            docs=self.editor.worlds,
            select=self.select_world,
        )

    def apply_world_json(self) -> None:
        """Apply the JSON tab to the open world (one undo step)."""
        if (new := self.editor.json_object("a world")) is None:
            return None
        doc = self.doc
        if new == doc.data:
            return self.editor.notify("JSON applied (no change)")
        doc.snapshot()
        doc.restore(new)
        doc.source.dirty = doc.touched()
        self.editor.show_dirty()
        self.select_world(doc)
        self.editor.notify("JSON applied")
        return None

    def delete_world(self) -> None:
        """Delete the open world, once confirmed (chronicles under way can't go on without it)."""
        doc = self.editor.world if self.editor.mode == "world" else None
        if doc is None:
            return self.editor.notify("Open a world to delete it", severity="warning")
        self.editor.confirm_delete(
            f"Delete the world {doc.name!r} ({doc.source.rel})? Chronicles of it can't go on without it.",
            lambda: self.editor.drop_doc(doc, self.editor.worlds),
        )
        return None


from fights.ui.editor.views import AreaView  # noqa: E402  (the native form above goes)


class WorldFormView(AreaView):
    """The world form's old calls on the presenter's world area."""

    KIND = "world"
