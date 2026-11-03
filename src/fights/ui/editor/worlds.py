"""The editor's world area (editor.py): the form for a world file of `--worlds DIR`.

`WorldForm` (`#form-world`, `app.world_form`) edits the name, the briefing, the party's size and roster (entries added
from the editor's fighters and creatures, removed), the start (a map among the world's maps, a cell typed `x,y`),
the maps one at a time (picked in the map list; added, removed): each with its id, a map file picked from the
editor's maps, its `turn` and `sight`, and its rows of entries (id, name, zone typed `x1,y1,x2,y2`, a `to` among the
maps and places, `arrive` typed `x,y`); then the places one at a time (id, name, a scenario picked from the editor's
scenarios, side, briefing, win, lose and done texts, `once`); then the roads one at a time (id, name, `turn`, `risk`,
the encounter table as a line of text, and both ends: a map among the world's maps, a zone and an `arrive`). A `pick`
button beside every cell and zone opens that map in the map picker (ui/editor/mappick.py), which writes what is
picked into the input. The people (ui/editor/npcs.py) and the stories (ui/editor/world_arcs.py: each arc's campaign,
start and a place per step) close the form. Its lint is balance.world_lint() on what the editor holds (its maps,
scenarios and campaigns); New / Copy / Delete come through the app's dispatch().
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
from fights.ui.editor.docs import WorldDoc
from fights.ui.editor.mappick import MapPickScreen
from fights.ui.editor.npcs import NpcSection
from fights.ui.editor.world_arcs import ArcSection
from fights.ui.editor.tournaments import DimPickScreen, ParticipantPickScreen
from fights.ui.editor.world_groups import GROUP_BUTTONS, GroupFields
from fights.ui.ticks import Tick

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual.app import ComposeResult

    from fights.editor import EditorApp
    from fights.ui.editor.docs import Source

TEXT_FIELDS = {"wd-name": "name", "wd-briefing": "briefing"}  # the world's own text fields (blank: key removed)
MAP_FIELDS = {"wd-mid": "id"}
NUMBER_FIELDS = {"wd-turn": "turn", "wd-sight": "sight", "wd-nsight": "night_sight"}  # blank: key removed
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
    "wd-addentry": "add_entry",
    "wd-padd": "add_place",
    "wd-premove": "remove_place",
    "wd-scenario": "pick_scenario",
    "wd-roadadd": "add_road",
    "wd-roadremove": "remove_road",
    "wd-pickat": "pick_start",
    **GROUP_BUTTONS,
}
ROAD_ENDS = 2  # a road's two ends
ZONE_LEN = 4  # a zone: x1, y1, x2, y2
PICKS = ("pickzone", "pickarrive", "pickendzone", "pickendarrive")  # the pick buttons beside entries and road ends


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
    """A zone the picker can shade: four whole numbers from 0."""
    return isinstance(v, list) and len(v) == ZONE_LEN and all(type(n) is int and n >= 0 for n in v)


def to_value(link: object) -> str:
    """An entry's `to` as its Select's value: "map:town" or "place:anchor"."""
    if isinstance(link, dict) and len(link) == 1:
        ((k, v),) = link.items()
        return f"{k}:{v}"
    return ""


class MapFilePickScreen(DimPickScreen):
    """An overworld map's file: the editor's maps, the ones with levels or lint errors dimmed."""

    TITLE_TEXT = "The overworld map (Enter); the dimmed ones have errors or levels. Esc cancels"


class WorldForm(GroupFields, VerticalScroll):
    """The world form: name, briefing, party, start, the roster, the map shown with its entries, the place shown."""

    at_map = 0  # the map the form shows (an index into `maps`)
    at_place = 0  # the place the form shows
    at_road = 0  # the road the form shows
    opened: tuple[str, str] | None = None  # what editor --open showed: (place | entry | npc, its id)

    @property
    def editor(self) -> EditorApp:
        """The editor app (the open world, its folders, the shared helpers)."""
        return self.app

    def compose(self) -> ComposeResult:
        """The fields, the roster, the map list and the map shown, the place list and the place shown."""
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
                ("wd-mid", "id", "The map's id (snake_case, unique among the maps, entries and places)"),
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
            yield Label("Entries (id, name, zone, to, arrive; pick: on the map)", classes="cphead")
            yield Vertical(id="wd-entries")
            yield Button("+ entry", id="wd-addentry", compact=True, tooltip="A way down to a map or into a place")
            yield from self.compose_groups()
        yield Label("Places", classes="tnhead")
        with Horizontal(classes="cpbar"):
            yield Select([], id="wd-place", prompt="(no place)", compact=True)
            yield Button("+ place", id="wd-padd", compact=True, tooltip="Add a place (a scenario fight)")
            yield Button("remove", id="wd-premove", compact=True, tooltip="Remove the place shown")
        with Vertical(id="wd-placebox"):
            for wid, label, hint in (
                ("wd-pid", "id", "The place's id (snake_case, unique among the maps, entries and places)"),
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
                yield Button("(pick a scenario)", id="wd-scenario", compact=True, tooltip="Pick the place's scenario")
            yield Tick("once (done after a win)", id="wd-once", compact=True)
            yield Tick("peace (opens in peace: walk, talk, leave by an exit)", id="wd-peace", compact=True)
        yield from self.compose_roads()
        yield NpcSection(id="wd-npcs")
        yield ArcSection(id="wd-arcs")

    def compose_roads(self) -> ComposeResult:
        """The road list and the road shown: its fields and its two ends."""
        yield Label("Roads", classes="tnhead")
        with Horizontal(classes="cpbar"):
            yield Select([], id="wd-road", prompt="(no road)", compact=True)
            yield Button("+ road", id="wd-roadadd", compact=True, tooltip="Add a road between two maps")
            yield Button("remove", id="wd-roadremove", compact=True, tooltip="Remove the road shown")
        with Vertical(id="wd-roadbox"):
            for wid, label, hint in (
                ("wd-rid", "id", "The road's id (snake_case, unique among the maps, entries, places and roads)"),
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

    @staticmethod
    def _item(d: dict, key: str, at: int) -> dict | None:
        """Item `at` of the list `key` (clamped), when it is an object."""
        v = d.get(key)
        if not isinstance(v, list) or not v:
            return None
        item = v[min(at, len(v) - 1)]
        return item if isinstance(item, dict) else None

    def wmap(self, d: dict | None = None) -> dict | None:
        """The map the form shows (in `d`, default the record)."""
        return self._item(self.data if d is None else d, "maps", self.at_map)

    def place(self, d: dict | None = None) -> dict | None:
        """The place the form shows (in `d`, default the record)."""
        return self._item(self.data if d is None else d, "places", self.at_place)

    def road(self, d: dict | None = None) -> dict | None:
        """The road the form shows (in `d`, default the record)."""
        return self._item(self.data if d is None else d, "roads", self.at_road)

    def roads(self) -> list[dict]:
        """The open world's roads (those that are objects)."""
        v = self.data.get("roads")
        return [r for r in v if isinstance(r, dict)] if isinstance(v, list) else []

    def ids(self) -> list[str]:
        """Every map's, entry's, place's, road's and group's id (those that are strings)."""
        entries = [e for m in self.doc.maps() for e in m.get("entries") or [] if isinstance(e, dict)]
        groups = [g for m in self.doc.maps() for g in self.groups(m)]
        every = [*self.doc.maps(), *entries, *self.doc.places(), *self.roads(), *groups]
        return [x["id"] for x in every if isinstance(x.get("id"), str)]

    # ------------------------------------------------------------------ selection and drawing
    def select_world(self, doc: WorldDoc) -> None:
        """Edit a world in the middle panel (its first map and place shown)."""
        ed = self.editor
        ed.owner = ed.new_owner = None
        ed.action, ed.char, ed.map = None, None, None
        if ed.world is not doc:
            self.at_map = self.at_place = 0
        ed.world = doc
        ed.mode, ed.new_kind = "world", "world"
        ed.main.query_one("#forms", ContentSwitcher).current = "form-world"
        ed.records.show_matchup(on=False)
        self.refresh_form()
        ed.show_json()
        ed.sub_title = f"world: {doc.source.rel}"
        self.world_changed(now=True)

    def open_record(self, rid: str) -> str | None:
        """The open world's place, entry or NPC `rid` shown and highlighted (editor --open); why not, or None.

        A place: the place shown; an entry: its map shown and its row; an NPC: the NPC shown. The highlighted part is
        scrolled to and outlined, and `opened` says what it is ((kind, id)).
        """
        places = [p.get("id") for p in self.doc.places()]
        entries = [
            (k, e.get("id"))
            for k, m in enumerate(self.doc.maps())
            for e in m.get("entries") or []
            if isinstance(e, dict)
        ]
        npcs = [n.get("id") for n in self.query_one(NpcSection).npcs()]
        if rid in places:
            self.at_place = places.index(rid)
            kind, box = "place", "#wd-placebox"
        elif rid in (e for _, e in entries):
            self.at_map = next(k for k, e in entries if e == rid)
            kind, box = "entry", "#wd-mapbox"
        elif rid in npcs:
            self.query_one(NpcSection).at_npc = npcs.index(rid)
            kind, box = "npc", "#wd-npcbox"
        else:
            return f"{self.data.get('name', self.doc.name)} has no place, entry or NPC {rid!r}"
        self.refresh_form()
        self.opened = (kind, rid)
        target = self.query_one(box)
        if kind == "entry":
            target = next(
                (r for r in self.query(".wdentry") if r.query(Input) and r.query(Input)[0].value == rid), target
            )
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
        self.refresh_place()
        self.refresh_road()
        self.query_one(NpcSection).refresh_npcs()
        self.query_one(ArcSection).refresh_arcs()

    def put(self, wid: str, value: object) -> None:
        """An input's text from a value (None: blank), set only when it differs."""
        text = "" if value is None else str(value)
        box = self.query_one(wid, Input)
        if box.value != text:
            box.value = text

    def refresh_choices(self) -> None:
        """The start, map and place lists."""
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
        pids = [p.get("id") for p in self.doc.places()]
        places = self.query_one("#wd-place", Select)
        places.set_options([(f"{k + 1}. {i}", str(k)) for k, i in enumerate(pids)])
        if pids:
            self.at_place = min(self.at_place, len(pids) - 1)
            places.value = str(self.at_place)
        rids = [r.get("id") for r in self.roads()]
        roads = self.query_one("#wd-road", Select)
        roads.set_options([(f"{k + 1}. {i}", str(k)) for k, i in enumerate(rids)])
        if rids:
            self.at_road = min(self.at_road, len(rids) - 1)
            roads.value = str(self.at_road)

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
        """The map shown: its fields and its entries (none: the box hidden)."""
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
        self.refresh_entries()
        self.refresh_groups()

    def to_options(self, current: object) -> list[tuple[str, str]]:
        """Where an entry can go: every map and place (and what it says now)."""
        opts = [f"map:{m.get('id')}" for m in self.doc.maps()] + [f"place:{p.get('id')}" for p in self.doc.places()]
        now = to_value(current)
        return [(o.replace(":", ": "), o) for o in dict.fromkeys([*opts, *([now] if now else [])])]

    def refresh_entries(self) -> None:
        """The map shown's entry rows, rebuilt."""
        m = self.wmap() or {}
        v = m.get("entries")
        items = [e if isinstance(e, dict) else {} for e in v] if isinstance(v, list) else []
        rows = []
        for i, e in enumerate(items):
            now = to_value(e.get("to"))
            rows.append(
                Horizontal(
                    Input(str(e.get("id", "")), name=f"entid:{i}", compact=True, tooltip="The entry's id"),
                    Input(str(e.get("name", "")), name=f"entname:{i}", compact=True, tooltip="The entry's name"),
                    Input(cells_text(e.get("zone")), name=f"entzone:{i}", compact=True, tooltip="x1,y1,x2,y2"),
                    Button("pick", name=f"pickzone:{i}", compact=True, tooltip="Pick the zone on this map"),
                    Select(self.to_options(e.get("to")), value=now or Select.BLANK, name=f"entto:{i}", compact=True),
                    Input(cells_text(e.get("arrive")), name=f"entarrive:{i}", compact=True, tooltip="x,y (a map)"),
                    Button(
                        "pick", name=f"pickarrive:{i}", compact=True, tooltip="Pick the arrival on the map it leads to"
                    ),
                    Button("x", name=f"drop:{i}", compact=True, tooltip="Remove this entry"),
                    classes="cprow wdentry",
                )
            )
        box = self.query_one("#wd-entries", Vertical)
        box.remove_children()
        box.mount_all(rows)

    def refresh_place(self) -> None:
        """The place shown (none: the box hidden)."""
        p = self.place()
        box = self.query_one("#wd-placebox", Vertical)
        box.display = p is not None
        if p is None:
            return
        for wid, key in PLACE_FIELDS.items():
            self.put(f"#{wid}", p.get(key))
        self.query_one("#wd-scenario", Button).label = self.editor.campaign_form.scenario_name(p.get("scenario"))
        once = self.query_one("#wd-once", Tick)
        if once.value != (p.get("once", True) is not False):
            once.value = p.get("once", True) is not False
        peace = self.query_one("#wd-peace", Tick)
        if peace.value != bool(p.get("peace")):
            peace.value = bool(p.get("peace"))

    def refresh_road(self) -> None:
        """The road shown: its fields and its two ends (none: the box hidden)."""
        r = self.road()
        box = self.query_one("#wd-roadbox", Vertical)
        box.display = r is not None
        if r is None:
            return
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

    # ------------------------------------------------------------------ editing
    def edit(self, change: Callable[[dict], None], *, rows: bool = True) -> None:
        """Apply `change` to the open world's data as one undo step, then redraw (`rows`) and lint."""
        doc = self.doc
        trial = copy.deepcopy(doc.data)
        change(trial)
        if trial == doc.data:
            return
        doc.snapshot()
        doc.restore(trial)
        doc.source.dirty = doc.touched()
        self.editor.show_dirty()
        if rows:
            self.refresh_choices()
            self.refresh_roster()
            self.refresh_map()
            self.refresh_place()
            self.refresh_road()
            self.query_one(NpcSection).refresh_npcs()
            self.query_one(ArcSection).refresh_arcs()
        self.editor.show_json()
        self.world_changed()

    def on_map(self, change: Callable[[dict], None], *, rows: bool = False) -> None:
        """`change` on the map shown."""
        self.edit(lambda d: change(m) if (m := self.wmap(d)) is not None else None, rows=rows)

    def on_place(self, change: Callable[[dict], None], *, rows: bool = False) -> None:
        """`change` on the place shown."""
        self.edit(lambda d: change(p) if (p := self.place(d)) is not None else None, rows=rows)

    def on_road(self, change: Callable[[dict], None], *, rows: bool = False) -> None:
        """`change` on the road shown."""
        self.edit(lambda d: change(r) if (r := self.road(d)) is not None else None, rows=rows)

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
        """A field or an entry's text typed."""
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
        elif wid in MAP_FIELDS:
            self.on_map(self.setter("id", value))
            self.refresh_choices()
        elif wid in NUMBER_FIELDS:
            self.on_map(self.setter(NUMBER_FIELDS[wid], number(value) if value.strip() else ""))
        elif wid in PLACE_FIELDS:
            self.on_place(self.setter(PLACE_FIELDS[wid], value))
            if wid == "wd-pid":
                self.refresh_choices()
        elif what in ("entid", "entname", "entzone", "entarrive"):
            key = what[3:]
            text = parse_cells(value) if key in ("zone", "arrive") else value
            self.set_entry(int(i), key, text)
        elif not self.group_input(wid, value):
            self.road_input(wid, what, i, value)

    def road_input(self, wid: str | None, what: str, i: str, value: str) -> None:
        """A road's field typed: its id, name, turn, risk, table, or an end's zone or `arrive`."""
        if wid in ROAD_FIELDS:
            self.on_road(self.setter(ROAD_FIELDS[wid], value))
            if wid == "wd-rid":
                self.refresh_choices()
        elif wid in ROAD_NUMBERS:
            self.on_road(self.setter(ROAD_NUMBERS[wid], number(value) if value.strip() else ""))
        elif wid == "wd-rtable":
            entries, why = LY.parse_table(value, lambda n: LY.scenario_file(n, self.editor.scenarios_root))
            if why is None:
                self.on_road(self.setter("encounters", entries or ""))
        elif what in ("endzone", "endarrive"):
            self.set_end(int(i), what[3:], parse_cells(value))

    def set_end(self, k: int, key: str, value: object) -> None:
        """A field of the shown road's end `k`."""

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

    def set_entry(self, i: int, key: str, value: object) -> None:
        """A field of the shown map's entry `i` (a blank `arrive` removed)."""

        def change(m: dict) -> None:
            items = m.get("entries")
            if not isinstance(items, list) or i >= len(items) or not isinstance(items[i], dict):
                return
            if key == "arrive" and value in ("", None):
                items[i].pop(key, None)
            else:
                items[i][key] = value

        self.on_map(change)

    def on_select_changed(self, ev: Select.Changed) -> None:
        """The start map, the map or place shown, an entry's `to`."""
        ev.stop()
        if self.editor.world is None or ev.value != ev.select.value or ev.value is Select.BLANK:
            return
        value = str(ev.value)
        what, _, i = (ev.select.name or "").partition(":")
        if ev.select.id == "wd-start":
            self.edit(lambda d: self.start(d).__setitem__("map", value), rows=False)
        elif ev.select.id == "wd-map" and int(value) != self.at_map:
            self.at_map = int(value)
            self.at_group = 0
            self.refresh_map()
        elif self.group_select(ev.select.id, value):
            return
        elif ev.select.id == "wd-place" and int(value) != self.at_place:
            self.at_place = int(value)
            self.refresh_place()
        elif ev.select.id == "wd-road" and int(value) != self.at_road:
            self.at_road = int(value)
            self.refresh_road()
        elif what == "entto":
            kind, _, target = value.partition(":")
            self.set_entry(int(i), "to", {kind: target})
        elif what == "endmap":
            self.set_end(int(i), "map", value)

    def on_checkbox_changed(self, ev: Tick.Changed) -> None:
        """`once` ticked or not (ticked: the default, left unwritten); `peace` (unticked: the default, unwritten)."""
        ev.stop()
        if self.editor.world is not None and ev.checkbox.id == "wd-gchase":
            self.group_chase(ev.value)
            return
        if self.editor.world is None or self.place() is None:
            return
        on, key = ev.value, "peace" if ev.checkbox.id == "wd-peace" else "once"
        if bool(self.place().get(key, key == "once")) == on:
            return

        def change(p: dict) -> None:
            if key == "peace":
                if on:
                    p["peace"] = True
                else:
                    p.pop("peace", None)
            elif on:
                p.pop("once", None)
            else:
                p["once"] = False

        self.on_place(change)

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """The buttons, an entry's x."""
        ev.stop()
        if self.editor.world is None:
            return
        what, _, rest = (ev.button.name or "").partition(":")
        if what == "drop":
            i = int(rest)
            self.on_map(lambda m: m["entries"].pop(i) if i < len(m.get("entries") or []) else None, rows=True)
        elif what in PICKS:
            self.pick_on_map(what, int(rest))
        elif (act := BUTTONS.get(ev.button.id or "")) is not None:
            getattr(self, act)()

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """Keep the roster's highlight inside the form."""
        ev.stop()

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

        self.at_map = n
        self.edit(change)

    def remove_map(self) -> None:
        """remove: the map shown leaves the world (what leads to it is the lint's to report)."""
        if self.wmap() is None:
            return
        at = min(self.at_map, len(self.doc.maps()) - 1)
        self.edit(lambda d: d["maps"].pop(at))

    def add_entry(self) -> None:
        """+ entry: a new entry on the map shown (a free id, one cell, to the first place or map)."""
        eid = free_id(set(self.ids()), "entry")
        to = next((f"place:{p.get('id')}" for p in self.doc.places()), None) or next(
            (f"map:{m.get('id')}" for m in self.doc.maps()), "map:"
        )
        kind, _, target = to.partition(":")
        self.on_map(
            lambda m: m.setdefault("entries", []).append(
                {"id": eid, "name": eid, "zone": [1, 1, 1, 1], "to": {kind: target}}
            ),
            rows=True,
        )

    def add_place(self) -> None:
        """+ place: a new place (a free id, no scenario yet), shown."""
        pid = free_id(set(self.ids()), "place")
        self.at_place = len(self.doc.places())
        self.edit(lambda d: d.setdefault("places", []).append({"id": pid, "name": pid, "scenario": ""}))

    def remove_place(self) -> None:
        """remove: the place shown leaves the world."""
        if self.place() is None:
            return
        at = min(self.at_place, len(self.doc.places()) - 1)
        self.edit(lambda d: d["places"].pop(at))

    def add_road(self) -> None:
        """+ road: a new road (a free id, a seam) from the first map to the second, shown; its cells to be picked."""
        rid = free_id(set(self.ids()), "road")
        mids = [str(m.get("id")) for m in self.doc.maps()] or [""]
        ends = [{"map": mid, "zone": [1, 1, 1, 1], "arrive": [1, 1]} for mid in (mids[0], mids[1 % len(mids)])]
        self.at_road = len(self.roads())
        self.edit(lambda d: d.setdefault("roads", []).append({"id": rid, "name": rid, "ends": ends}))

    def remove_road(self) -> None:
        """remove: the road shown leaves the world (an emptied list is removed)."""
        if self.road() is None:
            return
        at = min(self.at_road, len(self.roads()) - 1)

        def change(d: dict) -> None:
            d["roads"].pop(at)
            if not d["roads"]:
                d.pop("roads")

        self.edit(change)

    # ------------------------------------------------------------------ picking cells and zones on a map
    def marks_on(self, mid: str) -> list[tuple[str, list[int]]]:
        """The world's entries and road ends on map `mid`, as the picker labels them: (label, zone)."""
        out = []
        for m in self.doc.maps():
            if m.get("id") != mid:
                continue
            for e in m.get("entries") or []:
                if isinstance(e, dict) and valid_zone(e.get("zone")):
                    out.append((f"{e.get('id')} → {to_value(e.get('to')).replace(':', ' ')}", e["zone"]))
        for r in self.roads():
            ends = [e for e in r.get("ends") or [] if isinstance(e, dict)]
            for k, end in enumerate(ends):
                if end.get("map") == mid and valid_zone(end.get("zone")):
                    other = ends[1 - k].get("map") if len(ends) == ROAD_ENDS else "?"
                    out.append((f"{r.get('id')} → {other}", end["zone"]))
        for m in self.doc.maps():
            if m.get("id") == mid:
                out += [(f"group {g.get('id')}", g["home"]) for g in self.groups(m) if valid_zone(g.get("home"))]
        return out

    def open_picker(self, title: str, mid: object, box: Input, *, zone: bool) -> None:
        """The map picker on the world's map `mid` (its file as the editor holds it); what is picked goes in `box`."""
        wmap = next((m for m in self.doc.maps() if m.get("id") == mid), None)
        mdoc = self.map_doc(wmap.get("map")) if wmap is not None else None
        if mdoc is None:
            self.editor.notify(f"No map {mid!r} to pick on: give it a map file first", severity="warning")
            return
        now = parse_cells(box.value)
        at = now[:2] if isinstance(now, list) and len(now) >= ROAD_ENDS else None

        def got(value: list | None) -> None:
            if value is not None:
                box.value = cells_text(value)

        self.editor.push_screen(MapPickScreen(title, mdoc.data, self.marks_on(str(mid)), zone=zone, at=at), got)

    def named_input(self, name: str) -> Input | None:
        """The form's input with widget name `name` (an entry's or a road end's), or None."""
        return next((w for w in self.query(Input) if w.name == name), None)

    def pick_start(self) -> None:
        """The start cell's pick button: the picker on the start map."""
        start = self.data.get("start") if isinstance(self.data.get("start"), dict) else {}
        self.open_picker("The start cell", start.get("map"), self.query_one("#wd-at", Input), zone=False)

    def pick_on_map(self, what: str, i: int) -> None:
        """A pick button of an entry (its zone on the map shown, its `arrive` on the map it leads to) or a road end."""
        if what in ("pickzone", "pickarrive"):
            items = (self.wmap() or {}).get("entries") or []
            e = items[i] if i < len(items) and isinstance(items[i], dict) else {}
            to = e.get("to") if isinstance(e.get("to"), dict) else {}
            if what == "pickarrive" and not to.get("map"):
                self.editor.notify("An entry into a place has no arrival cell", severity="warning")
                return
            mid = (self.wmap() or {}).get("id") if what == "pickzone" else to.get("map")
            box = self.named_input(f"ent{what[4:]}:{i}")
            title = f"{e.get('id')}: {'zone' if what == 'pickzone' else 'arrive'}"
        else:
            ends = (self.road() or {}).get("ends") or []
            end = ends[i] if i < len(ends) and isinstance(ends[i], dict) else {}
            mid = end.get("map")
            box = self.named_input(f"end{what[8:]}:{i}")
            title = f"{(self.road() or {}).get('id')}, end {i + 1}: {what[8:]}"
        if box is not None:
            self.open_picker(title, mid, box, zone=what.endswith("zone"))

    def pick_map(self) -> None:
        """The map shown's file: the editor's maps (one with lint errors or levels dimmed); written as its file name."""
        form = self.editor.map_form
        rows: list[tuple[Text | str, str, bool]] = []
        for d in self.editor.maps:
            errors = form.map_problems(d)[0]
            bad = errors[0] if errors else ("it has levels" if d.data.get("levels") else "")
            label = Text(d.name, "dim" if bad else "bold")
            if bad:
                label.append(f"  {bad}", "dim italic")
            rows.append((label, d.source.path.name, not bad))

        def got(name: str | None) -> None:
            if name:
                self.on_map(lambda m: m.__setitem__("map", name), rows=True)

        self.editor.push_screen(MapFilePickScreen(rows), got)

    def pick_scenario(self) -> None:
        """The place's scenario: the editor's scenarios (one with lint errors dimmed); written as its file stem."""
        form = self.editor.scenario_form
        rows: list[tuple[Text | str, str, bool]] = []
        for d in self.editor.scenarios:
            errors = form.scenario_problems(d)[0]
            label = Text(d.name, "dim" if errors else "bold")
            if errors:
                label.append(f"  {errors[0]}", "dim italic")
            rows.append((label, d.source.path.stem, not errors))

        def got(stem: str | None) -> None:
            if stem:
                self.on_place(lambda p: p.__setitem__("scenario", stem), rows=True)

        self.editor.push_screen(StepScenarioPickScreen(rows), got)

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
            for e in m.get("entries") or []:
                if isinstance(e, dict):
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
