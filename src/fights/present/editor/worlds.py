"""The world form's model without Textual (`web-editor-scenarios`): its tables, words, lookups, lint and summary.

The pure halves of `fights.ui.editor.worlds` (re-exported there): a world's cells and zones as the form shows and
reads them, where an entry leads, the editor's map a world map names, the marks on a map (its entries, road ends and
group homes, numbered alike by the world placer and the map picker), the unplaced places and maps, the lint
(`world_problems()`: balance.world_lint() on what the editor holds) and the right column's summary. The placer's
drawing is `fights.present.editor.world_placer`'s, the groups', people's and stories' words are `groups`, `npcs` and
`arcs`'; the form itself is `fights.present.editor.wdform.WorldArea`.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import balance as B
from fights.present.editor import scenarios as SC
from fights.present.editor.docs import scenario_order
from fights.present.editor.mappick import Mark

if TYPE_CHECKING:
    from fights.present.editor.docs import MapDoc, WorldDoc
    from fights.present.editor.model import EditorModel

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
MAP_FILE_PICK = "The overworld map (Enter); the dimmed ones have errors or levels. Esc cancels"
FAR_MAP_PICK = "The map at the road's other end (Enter); the dimmed ones have no map file. Esc cancels"
STEP_SCENARIO_PICK = "The step's scenario (Enter); the dimmed ones have errors. Esc cancels"
PARTICIPANT_PICK = "A fighter or a creature to add (Enter); the dimmed fighters are in already. Esc cancels"


def free_id(taken: set[str], base: str) -> str:
    """`base`, else `base_2`, `base_3` ...: an id none of `taken` is."""
    out, n = base, 2
    while out in taken:
        out, n = f"{base}_{n}", n + 1
    return out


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


def objects_of(d: dict, key: str) -> list[dict]:
    """The items of the list `key` of `d` that are objects."""
    v = d.get(key)
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def entries_of(m: dict | None) -> list[dict]:
    """The entries of world map `m` that are objects."""
    return objects_of(m or {}, "entries")


def groups_of(m: dict | None) -> list[dict]:
    """The groups of world map `m` that are objects."""
    return objects_of(m or {}, "groups")


def world_ids(d: dict) -> list[str]:
    """Every map's, entry's, place's, road's and group's id of record `d` (those that are strings)."""
    maps = objects_of(d, "maps")
    entries = [e for m in maps for e in entries_of(m)]
    groups = [g for m in maps for g in groups_of(m)]
    every = [*maps, *entries, *objects_of(d, "places"), *objects_of(d, "roads"), *groups]
    return [x["id"] for x in every if isinstance(x.get("id"), str)]


def map_doc(m: EditorModel, raw: object) -> MapDoc | None:
    """The editor's map a world map names: by file stem or name (any case), or by its file name."""
    if not isinstance(raw, str) or not raw:
        return None
    want = raw.lower()
    for d in m.maps:
        if want in (d.source.path.stem.lower(), d.source.path.name.lower(), d.name.lower(), d.source.rel.lower()):
            return d
    return None


def map_name(m: EditorModel, raw: object) -> str:
    """A world map's file by name when the editor holds it, else as written."""
    mdoc = map_doc(m, raw)
    if mdoc is not None:
        return mdoc.name
    return "(pick a map)" if not raw else repr(raw)


def scenario_doc(m: EditorModel, raw: object) -> object:
    """The editor's scenario a place or a group names: by file stem or name (any case), or by its path."""
    if not isinstance(raw, str) or not raw:
        return None
    want = raw.lower()
    for d in m.scenarios:
        if want in (d.source.path.stem.lower(), d.name.lower(), d.source.rel.lower()):
            return d
    return None


def scenario_name(m: EditorModel, raw: object) -> str:
    """A scenario by name when the editor holds it, else as written."""
    sdoc = scenario_doc(m, raw)
    if sdoc is not None:
        return sdoc.name  # type: ignore[attr-defined]
    return "(pick a scenario)" if not raw else repr(raw)


def sheet_owner(m: EditorModel, doc: WorldDoc, raw: object) -> object:
    """The editor's fighter a roster entry's `sheet` names (resolved like a preset's), or None."""
    if not isinstance(raw, str):
        return None
    for base in (doc.source.path.parent, *m.scenario_sheet_bases()):
        if (o := m.sheet_owner_at(Path(base) / raw)) is not None:
            return o
    return None


def person_label(m: EditorModel, doc: WorldDoc, i: int, p: dict) -> Text:
    """A roster entry: number, who (sheet name, or creature)."""
    t = Text(f"{i:>2}. " if i else "")
    if p.get("creature"):
        return t.append(str(p["creature"]), "bold").append("  creature", "dim")
    o = sheet_owner(m, doc, p.get("sheet"))
    return t.append(o.label if o is not None else str(p.get("sheet")), "bold")  # type: ignore[attr-defined]


def marks_on(doc: WorldDoc, mid: str) -> list[Mark]:
    """The world's entries, road ends and group homes on map `mid`, numbered alike by the placer and the picker."""
    out: list[Mark] = []
    maps = [m for m in doc.maps() if m.get("id") == mid]
    for m in maps:
        out += [
            Mark(entry_label(e), e["zone"], "entry", (e.get("id"),)) for e in entries_of(m) if valid_zone(e.get("zone"))
        ]
    for r in objects_of(doc.data, "roads"):
        ends = [e for e in r.get("ends") or [] if isinstance(e, dict)]
        for k, end in enumerate(ends):
            if end.get("map") == mid and valid_zone(end.get("zone")):
                other = ends[1 - k].get("map") if len(ends) == ROAD_ENDS else "?"
                out.append(Mark(f"{r.get('id')} → {other}", end["zone"], "road", (r.get("id"), k)))
    for m in maps:
        out += [
            Mark(f"group {g.get('name') or g.get('id')}", g["home"], "group", (g.get("id"),))
            for g in groups_of(m)
            if valid_zone(g.get("home"))
        ]
    return out


def unplaced(doc: WorldDoc) -> list[tuple[str, str]]:
    """The places and the maps (but the start map) no entry leads to: ("place" | "map", id)."""
    led = {link_of(e) for m in doc.maps() for e in entries_of(m)}
    start = doc.data.get("start") if isinstance(doc.data.get("start"), dict) else {}
    out = [("place", p["id"]) for p in doc.places() if isinstance(p.get("id"), str)]
    out += [("map", m["id"]) for m in doc.maps() if isinstance(m.get("id"), str) and m["id"] != start.get("map")]
    return [(k, i) for k, i in out if (k, i) not in led]


def scenario_rows(m: EditorModel) -> list[tuple[Text | str, str, bool]]:
    """The editor's scenarios for a picker: (label, file stem, pickable), one with lint errors dimmed."""
    rows: list[tuple[Text | str, str, bool]] = []
    for d in sorted(m.scenarios, key=scenario_order):
        errors = SC.scenario_problems(m, d)[0]
        label = Text(d.name, "dim" if errors else "bold")
        if errors:
            label.append(f"  {errors[0]}", "dim italic")
        rows.append((label, d.source.path.stem, not errors))
    return rows


def map_file_rows(m: EditorModel) -> list[tuple[Text | str, str, bool]]:
    """The editor's maps for the map-file picker: (label, file name, pickable), one with errors or levels dimmed."""
    rows: list[tuple[Text | str, str, bool]] = []
    for d in m.maps:
        errors = m.map_problems(d)[0]
        bad = errors[0] if errors else ("it has levels" if d.data.get("levels") else "")
        label = Text(d.name, "dim" if bad else "bold")
        if bad:
            label.append(f"  {bad}", "dim italic")
        rows.append((label, d.source.path.name, not bad))
    return rows


def world_problems(m: EditorModel, doc: WorldDoc) -> tuple[list, list]:
    """balance.world_lint() on what the editor holds (its maps, sheets, creatures, scenarios and campaigns)."""
    from fights.present.editor import campaigns as CPM  # noqa: PLC0415  the campaign form's lint, its own module

    def sheet_for(p: str | Path) -> dict | None:
        o = m.sheet_owner_at(p)
        return o.source.data if o is not None else B.read_sheet_file(Path(p))

    def scenario_for(path: str) -> tuple[dict | None, list[str]]:
        key = Path(path).resolve()
        sdoc = next((d for d in m.scenarios if d.source.path.resolve() == key), None)
        if sdoc is None:
            return B.read_scenario_file(path)
        return sdoc.data, SC.scenario_problems(m, sdoc)[0]

    def map_for(path: str) -> tuple[dict | None, list[str]]:
        key = Path(path).resolve()
        mdoc = next((d for d in m.maps if d.source.path.resolve() == key), None)
        if mdoc is None:
            return B.read_world_map(path)
        return mdoc.data, m.map_problems(mdoc)[0]

    def campaign_for(path: str) -> tuple[dict | None, list[str]]:
        key = Path(path).resolve()
        cdoc = next((d for d in m.campaigns if d.source.path.resolve() == key), None)
        if cdoc is None:
            return B.read_campaign_file(path, hooks)
        return cdoc.data, CPM.campaign_problems(m, cdoc)[0]

    creatures = SC.creature_templates(m)
    hooks = {
        "sheet_for": sheet_for,
        "creatures": {t.get("id"): t for t in creatures if isinstance(t, dict)},
        "scenarios": m.scenarios_root,
        "scenario_for": scenario_for,
        "bases": m.scenario_sheet_bases(),
        "search": m.fighters_root,
    }
    return B.world_lint(
        doc.data,
        doc.source.path,
        maps=m.maps_root,
        scenarios=m.scenarios_root,
        map_for=map_for,
        scenario_for=scenario_for,
        sheet_for=sheet_for,
        creatures=creatures,
        sheet_bases=m.scenario_sheet_bases(),
        sheet_root=m.fighters_root,
        campaigns=m.campaigns_root,
        campaign_for=campaign_for,
    )


def summary_text(m: EditorModel, doc: WorldDoc) -> Text:
    """The right column's summary: the party, the maps as a tree with their entries, the places, the roads."""
    t = Text()
    t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
    party = doc.data.get("party") if isinstance(doc.data.get("party"), dict) else {}
    roster = doc.roster()
    t.append(f"a party of {party.get('size', '?')}, " + (f"from {len(roster)}" if roster else "from anyone"))
    t.append("\n\n")
    for wm in doc.maps():
        t.append(f"{wm.get('id')}", "bold").append(f"  {map_name(m, wm.get('map'))}, turn {wm.get('turn')}\n")
        for e in entries_of(wm):
            t.append(f"  {e.get('id')} → {to_value(e.get('to'))}\n", "dim")
    for p in doc.places():
        t.append(f"{p.get('id')}", "bold").append(f"  {scenario_name(m, p.get('scenario'))}\n", "dim")
    for r in objects_of(doc.data, "roads"):
        ends = " ↔ ".join(str(e.get("map")) for e in r.get("ends") or [] if isinstance(e, dict))
        t.append(f"{r.get('id')}", "bold").append(f"  {ends}\n", "dim")
    t.append(
        "\nThe maps are a tree under the start map: every other map is reached by exactly one entry, and each "
        "place by one entry. A map's turn is how many half-days one move takes there. Roads link two maps that "
        "need not be parent and child, both ways; they don't change the tree.\n",
        "dim",
    )
    return t


def name_taken(m: EditorModel, name: str, doc: WorldDoc | None = None) -> bool:
    """Whether another world than `doc` has `name` (case-insensitive)."""
    return any(d is not doc and d.name.lower() == name.lower() for d in m.worlds)


def check_new(m: EditorModel, values: dict) -> str | None:
    """Why a new world's name won't do, or None."""
    name = values["name"]
    if not name:
        return "A world needs a name."
    if name_taken(m, name):
        return f"Another world is named {name!r}."
    if m.worlds_root is None:
        return "No worlds folder (--worlds)."
    return None


def world_named(m: EditorModel, name: str) -> WorldDoc | None:
    """The world whose name, file stem or path is `name` (any case), or None."""
    low = name.lower()
    for d in m.worlds:
        if low in (str(d.name).lower(), d.source.path.stem.lower()) or str(d.source.path) == name:
            return d
    return None
