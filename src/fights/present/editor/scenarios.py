"""The scenario form's model, free of Textual (`web-editor-scenarios`): words, entries, the placer's layers, lint.

What the scenario form (`fights.present.editor.scnform.ScenarioArea`, and the Textual `ScenarioForm` until it goes)
computes from a scenario and the editor's model: an objective's and a wave's words, the entry list's lines and
order, who stands where (the placer's stand-ins, objects, zones and selection: `placer_layers()`, drawn by
`placer_text()`), why an entry can't stand on a cell, the lint, the right column's summary and the difficulty
panel's text, the status line. `fights.ui.editor.scenarios` re-exports every name it had.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import balance as B
from fights.engine import difficulty as DF
from fights.engine import resolve as R
from fights.present import map as PM
from fights.present.editor import codec as CD
from fights.present.editor.docs import SCENARIO_LISTS, ScenarioDoc, cell_of, whole_file, zone_of
from fights.present.editor.fields import Field
from fights.present.editor.maps import rect_cells

if TYPE_CHECKING:
    from fights.present.editor.docs import MapDoc
    from fights.present.editor.model import EditorModel

LOADOUT = {  # a preset's or a wave fighter's loadout fields, read and written as the sheet form's (codec.py)
    "ent-holding": Field("holding", "holding", "holding", ""),
    "ent-pack": Field("pack", "pack", "pack", ""),
    "ent-worn": Field("worn", "pack", "worn", ""),
}

KIND_WORD = {
    "fighters": "Preset",
    "slots": "Slot",
    "objects": "Object",
    "objectives": "Objective",
    "waves": "Wave",
    "wave_fighters": "Wave",
}

NO_OBJECTIVES = "No objectives: every side wins by being the last one standing (+ objective adds one)"

ENTRIES_W = 40  # the entry list's width beside the placer (#entries-box)

STACK_ENTRIES = 10  # rows the entry list needs under a placer that shows a whole map

WAVE_BG = "on #4a2e5a"  # the selected wave's fighters on the placer

SCENARIO_HELP = (
    "Arrows / hjkl move the cursor, H J K L pan, v overview. f adds a fighter or a creature on the "
    "cursor (to the selected wave when one is selected), s a slot, o an object, w a wave; Enter or a "
    "click moves the selected entry there; z marks the zone of the selected slot, preset, reach objective, "
    "wave trigger or wave fighter (Enter on two opposite corners, Esc cancels); c clears a slot's or wave "
    "fighter's cell and zone; a marks the selected preset's or wave fighter's goal (where the AI walks them to), "
    "A clears it; y marks the party zone (where a random encounter places the party), Y clears it; "
    "Delete removes the entry; ctrl+z / ctrl+y undo and redo."
)

SELECT_BG = "on #2e6b3a"  # the selected entry's cell or zone on the placer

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

NO_ENTRY = "No entry: f adds a fighter, s a slot, o an object, w a wave on the placer's cursor."
PLACER_KEYS = "f fighter, s slot, o object, w wave, Enter move, z zone, a goal, c clear, Del remove"
ZONE_HINT = "none: z on the placer marks it"
GOAL_HINT = "none (their side's reach objective, if any): a on the placer marks it"
GOAL_BG = "on #6b5a1e"  # the selected preset's or wave fighter's goal on the placer

# the difficulty panel (ScenarioRating)
DELAY = 0.6  # seconds after the last edit
LISTS = ("fighters", "objects", "slots", "objectives", "waves", "tags")
SHOWN_FIGHTERS = 12  # lines per fighter the panel shows at most


# ---------------------------------------------------------------------- words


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
        "finish": f"finish at {o.get('zone')}" + (f", first {o['count']}" if o.get("count") else ""),
    }.get(kind, repr(kind))
    return f"{side or 'everyone'}: {what}" + (f'  "{o["text"]}"' if isinstance(o.get("text"), str) else "")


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
        who = [count_words(f) for f in (w.get("fighters") or []) if isinstance(f, dict)]
        out.append(f'{trig}: {", ".join(who) or "nobody"}  "{w.get("message", "")}"')
    return out


def entry_count(e: dict) -> int:
    """How many fighters a preset or a wave fighter stands for: its `count`, 1 without a well-formed one."""
    n = e.get("count")
    return n if isinstance(n, int) and not isinstance(n, bool) and n >= 1 else 1


def count_words(f: dict) -> str:
    """A wave fighter in the scenario summary: its sheet or creature, with "×" and its count when above one."""
    n = entry_count(f)
    return (f.get("sheet") or f.get("creature") or "?") + (f" ×{n}" if n > 1 else "")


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


def zone_line(zone: object) -> str:
    """An objective's or a trigger's zone field: the zone in words with how to mark it, or how to mark one."""
    z = zone_of({"zone": zone})
    return where_text({"zone": list(z)})[5:] + "  (z marks it)" if z else ZONE_HINT


def goal_line(zone: object) -> str:
    """A preset's or wave fighter's goal field (goal-zones): the zone in words and how to mark it, or how to."""
    z = zone_of({"zone": zone})
    return where_text({"zone": list(z)})[5:] + "  (a marks it, A clears it)" if z else GOAL_HINT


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


def entry_lines(e: dict | None, kind: str | None, *, people: bool) -> tuple[dict, object, dict | None, str | None]:
    """Which lines of the scenario's entry fields show for entry `e` of `kind`.

    Which lines of the scenario's entry fields show for entry `e` of `kind` (EditorApp.show_entry_fields), with
    an objective's type, and a wave's trigger and its kind.
    """
    e = e or {}
    shown = {
        "ent-side-line": people,
        "ent-lethal-line": people,
        "ent-attitude-line": people and kind != "slots",
        "ent-auto": people,
        "ent-label-line": kind == "slots",
        **dict.fromkeys(
            ("ent-creature-line", "ent-count-line"), kind in ("fighters", "wave_fighters") and bool(e.get("creature"))
        ),
        **dict.fromkeys(("ent-holding-line", "ent-pack-line", "ent-worn-line"), kind in ("fighters", "wave_fighters")),
        "ent-id-line": kind == "fighters",
        "ent-greet-line": kind == "fighters",
        "ent-answers-line": kind == "fighters",
        "ent-night-line": kind == "fighters",
        "ent-goal-line": kind in ("fighters", "wave_fighters"),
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


def people_label(e: dict, kind: str, names: dict, sel: tuple) -> str:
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


def entry_label(doc: ScenarioDoc, names: dict, sel: tuple) -> str:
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
    return people_label(e, kind, names, sel)


def entry_sels(doc: ScenarioDoc) -> list:
    """Every entry in the entry list's order: presets, slots, objects, objectives, then each wave and its fighters."""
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


def sel_id(sel: tuple) -> str:
    """The entry list's option id of entry `sel`."""
    return ":".join(map(str, sel))


def sel_of(oid: str) -> tuple:
    """The entry an entry list's option id names."""
    kind, *rest = oid.split(":")
    return (kind, *map(int, rest))


def scenario_sides(data: dict) -> list:
    """The sides the scenario's presets, slots and wave fighters are on, in order (the side fields offer them)."""
    entries = [e for k in ("fighters", "slots") for e in (data.get(k) or []) if isinstance(e, dict)]
    for w in data.get("waves") or [] if isinstance(data.get("waves"), list) else []:
        entries += [f for f in (w.get("fighters") or []) if isinstance(f, dict)] if isinstance(w, dict) else []
    return list(dict.fromkeys(e["side"] for e in entries if isinstance(e.get("side"), str) and e["side"]))


def entry_field(wid: str, value: object, kind: str) -> tuple | None:  # noqa: PLR0911  one return per field
    """The key, new value and default of the entry field `wid` showing `value`, or None when `kind` doesn't take it.

    EditorApp.entry_field_changed(): a choice's blank is None, a text field's stripped text (empty: None), the
    label as typed, the AI tick's bool.
    """
    text = value.strip() if isinstance(value, str) else value
    choice = None if value is None or value == "" else value
    if wid == "ent-side":
        return "side", text or None, None
    if wid == "ent-label":
        return ("label", value, object()) if kind == "slots" else None
    if wid == "ent-id":
        return ("id", text or None, None) if kind == "fighters" else None
    if wid == "ent-lethal":
        return "lethality", choice, None
    if wid == "ent-attitude":
        return None if kind == "slots" else ("attitude", choice, None)
    if wid == "ent-night":
        return ("night", choice, None) if kind == "fighters" else None
    if wid == "ent-count":
        typed = str(text or "")
        return ("count", int(typed) if typed.isdecimal() else typed or 1, 1) if kind != "slots" else None
    return "auto", bool(value), kind != "slots"


def loadout_parts(cid: str, e: dict, objects: list[dict]) -> CD.Parts:
    """Entry `e`'s value for the loadout field `cid` as its components show it, read against the common `objects`."""
    f = LOADOUT[cid]
    v = e.get(f.path)
    return CD.to_parts(f, v if f.kind == "holding" or isinstance(v, list) else None, objects)


def loadout_value(cid: str, value: object, e: dict, objects: list[dict]) -> object:
    """What the loadout field `cid` showing `value` writes on entry `e` (None: no key).

    Raises ValueError while a name isn't an object (yet). A personal object the entry already has is kept by its name.
    """
    parts = loadout_parts(cid, e, objects)
    parts.values[CD.VALUE] = CD.BLANK if value is None else value
    return CD.from_parts(LOADOUT[cid], parts, objects)


# ---------------------------------------------------------------------- entries on the model


def creature_templates(m: EditorModel) -> list:
    """Every creature template the editor holds."""
    return [o.creature for o in m.owners if o.scope == "creature"]


def creature_options(m: EditorModel, current: object) -> list[tuple[str, str]]:
    """The creature field's (label, id) choices: every creature the editor holds, and `current` if it names none."""
    out = [(f"{o.creature.get('id')} ({o.label})", str(o.creature.get("id"))) for o in m.creature_owners()]
    if isinstance(current, str) and current and current not in {x for _, x in out}:
        out.append((f"{current} (unknown)", current))
    return out


def entry_names(m: EditorModel, doc: ScenarioDoc, data: dict | None = None) -> dict:
    """A name for every entry of the scenario, as it will be in the fight.

    {sel: name}: a preset's name as it will be in the fight (a sheet's name, a creature's with its number), a
    slot's `S1`, `S2`..., a wave fighter's as it will arrive (creatures numbered after the presets and the waves
    before, a `count` taking that many numbers). An entry with a `count` above one reads "Guard dog ×6".
    """
    data = doc.data if data is None else data
    by_id = {t.get("id"): t for t in creature_templates(m)}
    out, n = {}, {}

    def name_of(e: dict) -> str:
        if e.get("sheet"):
            o = m.preset_owner(doc, e["sheet"])
            name = o.source.data.get("name") if o is not None else None
            return name if isinstance(name, str) and name else Path(str(e["sheet"])).stem
        cid = str(e.get("creature"))
        count, first = entry_count(e), n.get(cid, 0) + 1
        n[cid] = first + count - 1
        base = (by_id.get(cid) or {}).get("name") or cid
        return f"{base} ×{count}" if count > 1 else f"{base} {first}"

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


def lint_label(names: dict, data: dict, sel: tuple) -> str:
    """An entry as balance.lint_scenario() names it ("Guard dog", "slot 'First in'", "iron pipe", "wave 1: Wolf 3").

    An entry with a `count` is the one line of the entry list ("Woman ×6"), where the lint says each one ("Woman 3").
    """
    e = ScenarioDoc.entry_of(data, sel)
    if sel[0] == "slots":
        return f"slot {e.get('label')!r}"
    if sel[0] == "objects":
        return str(e.get("name"))
    if sel[0] == "wave_fighters":
        return f"wave {sel[1] + 1}: {names.get(sel, '?')}"
    return names.get(sel, "?")


def entry_foot(m: EditorModel, e: object) -> int:
    """The side of a preset's or wave fighter's footprint (its creature's or sheet's size); 1 for anything else."""
    if not isinstance(e, dict):
        return 1
    if e.get("creature"):
        tpl = next((t for t in creature_templates(m) if t.get("id") == e["creature"]), None)
        return R.foot(tpl)
    if isinstance(e.get("sheet"), str):
        name = Path(e["sheet"]).name
        o = next((o for o in m.owners if o.scope == "sheet" and o.source.path.name == name), None)
        return R.foot(o.source.data) if o is not None and isinstance(o.source.data, dict) else 1
    return 1


def cell_problem(  # noqa: PLR0917  the entry, its scenario and where it goes
    m: EditorModel, doc: ScenarioDoc, data: dict, sel: tuple, cell: tuple[int, int], grid: dict | None
) -> str | None:
    """Why entry `sel` of `data` can't stand on `cell`, in the lint's words; None: fine.

    Off the map, a blocking cell, a cell another preset or slot holds; objects and wave fighters only the first two.
    """
    if grid is None:
        return "the map can't be drawn: fix it first"
    names = entry_names(m, doc, data)
    label = lint_label(names, data, sel)
    me = ScenarioDoc.entry_of(data, sel) if sel[0] != "objects" else None
    mine = R.square(tuple(cell), entry_foot(m, me) if me else 1)  # a big fighter: every cell of its footprint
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
            if both := set(mine) & set(R.square(at, entry_foot(m, e))):
                where = R.fmt_cell(min(both, key=lambda c: (c[1], c[0])), grid)
                return f"{lint_label(names, data, (kind, i))} and {label} share cell {where}"
    return None


def entry_zone(doc: ScenarioDoc, sel: tuple | None, grid: dict | None) -> tuple | None:
    """The zone an entry marks: a slot's or a wave fighter's `zone`, a reach objective's, an `entered` trigger's."""
    e = doc.entry(sel)
    if e is None or sel is None:
        return None
    if sel[0] == "waves":
        when = e.get("when") if isinstance(e.get("when"), dict) else {}
        return zone_of({"zone": when.get("entered")}, grid)
    return zone_of(e, grid)


def entry_cell(doc: ScenarioDoc, sel: tuple | None, grid: dict | None) -> tuple | None:
    """The cell an entry stands on (a zone's first corner) on the placer's grid, or None (no grid: None)."""
    e = doc.entry(sel)
    if e is None or grid is None:
        return None
    z = entry_zone(doc, sel, grid)
    return cell_of(e, grid) or (z[:2] if z else None)


def selected_wave(doc: ScenarioDoc, sel: tuple | None) -> int | None:
    """The wave the selection is in (the wave itself or one of its fighters), else None."""
    if sel and sel[0] in ("waves", "wave_fighters") and doc.entry(("waves", sel[1])):
        return sel[1]
    return None


def written(cell: tuple[int, int], grid: dict) -> list:
    """A cell of the placer as the scenario file writes it: [x, y], or [x, y, level] above the ground."""
    return R.from_cell(cell, grid)


def written_zone(a: tuple[int, int], b: tuple[int, int], grid: dict) -> list:
    """The zone with corners `a` and `b` as the file writes it: corners sorted, the level 5th above the ground."""
    return R.zone_from_cells([min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])], grid)


# ---------------------------------------------------------------------- the placer


@dataclass
class Layers:
    """What the placer draws over the map: the stand-ins, the selected wave's cells, objects, zones, the selection."""

    stubs: list = field(default_factory=list)
    waves: set = field(default_factory=set)
    objects: list = field(default_factory=list)
    zones: set = field(default_factory=set)
    selected: set = field(default_factory=set)
    goal: set = field(default_factory=set)


def placer_layers(m: EditorModel, doc: ScenarioDoc, sel: tuple | None, grid: dict | None) -> Layers:
    """The scenario on its map (ScenarioForm.refresh_placer()).

    The stand-ins (presets by name, slots S1..., fresh sheets on their cells, full HP and no conditions, so no fade
    and no marker; the selected wave's fighters, WAVE_BG), the objects, the slots' and presets' zones (the party zone,
    the trigger zones, and the selected objective's or trigger's) and the selected entry's cell or zone.
    """
    out = Layers()
    if grid is None:
        return out
    names = entry_names(m, doc)
    wave = selected_wave(doc, sel)
    sels = [(k, i) for k in ("fighters", "slots") for i in range(len(doc.data.get(k) or []))]
    if wave is not None:
        sels += [("wave_fighters", wave, i) for i in range(len(doc.waves()[wave].get("fighters") or []))]
    for one in sels:
        e = doc.entry(one)
        cell = cell_of(e, grid) if e is not None else None
        if cell is None or cell not in grid["cells"]:
            continue
        side = e.get("side") if isinstance(e.get("side"), str) and e.get("side") else None
        n = entry_foot(m, e) if one[0] != "slots" else 1
        out.stubs.append(
            R.Fighter.stub(
                {
                    "_id": f"stub{len(out.stubs)}",  # a stand-in's id: the map tells them apart by it
                    "name": names.get(one, "?"),
                    "side": side,
                    **({"size": next(k for k, v in R.FOOTPRINT.items() if v == n)} if n > 1 else {}),
                },
                {"hp": 1, "max_hp": 1, "conditions": {}, "position": list(cell)},
            )
        )
        if one[0] == "wave_fighters":
            out.waves.add(cell)
    kinds = {o["name"].lower(): o for o in m.object_templates() if isinstance(o.get("name"), str)}
    out.objects = [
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

    for e in [*doc.entries("slots"), *doc.entries("fighters")]:
        out.zones |= cells(zone_of(e, grid))
    out.zones |= cells(zone_of({"zone": doc.data.get("party_zone")}, grid))
    for t in doc.data.get("triggers") or []:
        out.zones |= cells(zone_of({"zone": t.get("zone") if isinstance(t, dict) else t}, grid))
    if sel is not None and sel[0] in ("objectives", "waves"):
        out.zones |= cells(entry_zone(doc, sel, grid))  # a reach objective's or an entered trigger's, while selected
    e = doc.entry(sel)
    if e is not None and sel is not None and sel[0] in ("fighters", "wave_fighters"):
        out.goal = cells(zone_of({"zone": e.get("goal")}, grid))  # the selected one's goal, with its own mark
    out.selected = (
        set()
        if e is None or (sel and sel[0] in ("objectives", "waves"))
        else {cell_of(e, grid)}
        if cell_of(e, grid) is not None
        else cells(zone_of(e, grid))
    )
    return out


def placer_text(
    grid: dict,
    layers: Layers,
    *,
    cursor: tuple | None,
    anchor: tuple | None,
    zoning: bool,
    window: PM.Viewport | None,
    rows: list | None,
    tileset: dict | str | None,
    colors: dict,
) -> Text:
    """The placer's detail view (ScenarioPlacer.draw()): the map, the stand-ins in side colours, the objects, the
    zones shaded, the zone being marked from its anchor to the cursor, the selection on SELECT_BG, the selected
    wave on WAVE_BG.
    """  # noqa: D205  two lines
    sel = layers.selected
    preview = set(rect_cells(anchor, cursor)) if zoning and anchor is not None and cursor is not None else set()
    return PM.map_text(
        grid,
        layers.stubs,
        colors=colors,
        shade=preview,
        cursor=cursor,
        anchor=anchor if zoning else None,
        zone=layers.zones - sel,
        objects=layers.objects,
        window=window,
        rows=rows,
        tileset=tileset,
        overlay=lambda c: (
            SELECT_BG if c in sel else WAVE_BG if c in layers.waves else GOAL_BG if c in layers.goal else None
        ),
    )


def stacked(size: tuple[int, int], grid: dict | None) -> bool:
    """Whether the scenario body puts the placer above the entry list (ScenarioForm.fit_scenario_body()).

    The placer shows the whole map whenever 2 x width by height cells fit the body: beside the entry list when
    both fit side by side, else above it (as tall as the map); a map too big for either stays beside the list.
    """
    if grid is None:
        return False
    need_w, need_h = 2 * grid["w"] + 2, grid["h"] + 2
    return need_w + ENTRIES_W > size[0] and need_w <= size[0] and need_h + STACK_ENTRIES <= size[1]


def status_text(m: EditorModel, doc: ScenarioDoc, p: PM.MapState, *, zoning: bool) -> Text:
    """The line above the placer: the level, the cursor's cell and what is there, or the zone being marked."""
    t = Text()
    if p.level is not None:
        t.append(f"{R.level_name(p.level, p.grid)} ", "bold").append("(< > levels)   ", "dim")
    if p.grid is not None and p.cursor is not None and p.cursor in p.grid["cells"]:
        t.append(f"{R.fmt_cell(p.cursor, p.grid)} ", "bold").append(f"{p.grid['cells'][p.cursor]['name']}   ")
    if zoning:
        t.append(
            f"zone from {R.fmt_cell(p.anchor, p.grid)}: Enter on the opposite corner"
            if p.anchor is not None
            else "zone: Enter on a corner",
            "cyan",
        ).append(", Esc cancels", "cyan")
        return t
    unplaced = [
        n
        for sel, n in entry_names(m, doc).items()
        if sel[0] == "slots"
        and cell_of(doc.data["slots"][sel[1]]) is None
        and zone_of(doc.data["slots"][sel[1]]) is None
    ]
    if unplaced:
        t.append(f"no cell: {', '.join(unplaced)}   ", "yellow")
    return t.append(PLACER_KEYS, "dim")


# ---------------------------------------------------------------------- the lint and the summary


def trashed_paths(m: EditorModel) -> set:
    """The resolved paths of the deleted whole-file records: the scenario lint takes them as gone."""
    return {r.source.path.resolve() for r in m.trash if whole_file(r)}


def scenario_problems(m: EditorModel, doc: ScenarioDoc) -> tuple[list, list]:
    """balance.lint_scenario() on what the editor holds: its maps, sheets and creatures (unsaved edits too) and the
    common objects; files the editor doesn't hold are read from disk, deleted ones as gone.
    """  # noqa: D205  two lines
    gone = trashed_paths(m)  # deleted, still on disk until ctrl+s: as if gone

    def grid_for(p: str | Path) -> dict | None:
        d = m.map_doc_at(p)
        if d is None and Path(p).resolve() in gone:
            return None
        return d.data if d is not None else B.read_map_file(Path(p))

    def sheet_for(p: str | Path) -> dict | None:
        o = m.sheet_owner_at(p)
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
        creatures=creature_templates(m),
        objects=m.object_templates(),
        map_bases=m.scenario_map_bases(),
        sheet_bases=m.scenario_sheet_bases(),
        map_root=m.maps_root,
        sheet_root=m.fighters_root,
    )


def summary_who(t: Text, doc: ScenarioDoc, names: dict) -> None:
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


def summary_zones(t: Text, doc: ScenarioDoc, names: dict, grid: dict | None) -> None:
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


def summary_text(m: EditorModel, doc: ScenarioDoc, grid: dict | None, rating: dict) -> Text:
    """The right column (show_scenario_summary()): the map, who is in it by side, each zone's free cells against its
    slots, the party and trigger zones, the objects, the objectives, the waves, then the difficulty panel.
    """  # noqa: D205  two lines
    t = Text()
    t.append(doc.name, "bold").append(f"  {doc.source.rel}{'  (new)' if doc.new else ''}\n", "dim")
    mdoc = m.scenario_map(doc)
    t.append("Map ", "bold")
    if mdoc is None:
        t.append(f"{doc.data.get('map')!r} isn't one of the editor's maps\n", "yellow")
    else:
        size = f"{grid['w']}x{grid['h']}" if grid is not None else "broken"
        t.append(f"{mdoc.name}  {size}  ").append(f"{mdoc.source.rel}\n", "dim")
    names = entry_names(m, doc)
    summary_who(t, doc, names)
    summary_zones(t, doc, names, grid)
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
        "\nPresets and sheets are referred to by file and creature id: renaming one keeps the scenario working.", "dim"
    )
    rating_text(t, rating)
    return t


# ---------------------------------------------------------------------- the difficulty


def party(m: EditorModel, text: str) -> tuple[list[dict], list[str]]:
    """The sheets the "Rate for" field's `text` names (the editor's, unsaved edits too), and the names none matches."""
    names = [n.strip() for n in text.split(",") if n.strip()]
    sheets = {}
    for o in m.sheet_owners():
        data = o.source.data
        if isinstance(data, dict) and isinstance(data.get("name"), str) and R.schema.load_error(data) is None:
            sheets.setdefault(data["name"].lower(), (o, data))
    out, missing = [], []
    for n in names:
        hit = sheets.get(n.lower())
        if hit is None:
            missing.append(n)
            continue
        _o, data = hit
        sheet = {k: copy.deepcopy(v) for k, v in data.items() if k not in ("current_status", "_path")}
        sheet["_id"] = R.file_slug(data["name"])
        out.append(sheet)
    return out, missing


def loaded(m: EditorModel, doc: ScenarioDoc, grid: dict | None) -> tuple[dict, dict] | None:
    """The open scenario as R.load_scenario() makes it (each `count` expanded), and its map's grid (None without one).

    Called on a scenario that passed the lint.
    """
    if grid is None:
        return None
    data = R.expand_counts({k: v for k, v in doc.data.items() if not str(k).startswith("_")})
    for key in LISTS:
        data.setdefault(key, [])
    for e in [*data["fighters"], *data["slots"], *data["objects"]]:
        if e.get("at") is not None:
            e["at"] = list(R.to_cell(e["at"], grid))
        if e.get("zone") is not None:
            e["zone"] = list(R.zone_to_cells(e["zone"], grid))
    folder = doc.source.path.parent
    for f in [*data["fighters"], *(f for w in data["waves"] for f in w.get("fighters", []))]:
        f.setdefault("auto", True)
        if f.get("sheet"):
            found = R.resolve_scenario_path(f["sheet"], folder, m.scenario_sheet_bases(), search=m.fighters_root)
            if found:
                f["sheet"] = str(found)
    for s in data["slots"]:
        s.setdefault("auto", False)
    data["map_path"], data["path"] = None, str(doc.source.path)
    return data, grid


def rate(
    sc: dict, grid: dict, roster: list[dict], error: str | None, *, stop: object, post: object, jobs: int
) -> dict | None:
    """The rating's work (ScenarioRating.worker()): the difficulty for `roster` (first, batch by batch), then the
    level, rung by rung, each step posted as what the panel shows; None when stopped.
    """  # noqa: D205  two lines
    out: dict = {"error": error, "party": [c["name"] for c in roster]}
    try:
        if roster:
            d = DF.difficulty(
                sc, roster, grid=grid, stop=stop, jobs=jobs, progress=lambda p: post(out | {"difficulty": p})
            )  # type: ignore[operator]
            if d is None:
                return None
            out["difficulty"] = d
            post(out)  # type: ignore[operator]
        level = DF.scenario_level(
            sc, grid=grid, stop=stop, jobs=jobs, progress=lambda p: post(out | {"level_progress": p["rungs"]})
        )  # type: ignore[operator]
    except Exception as ex:  # noqa: BLE001  safety net: a scenario the engine can't play
        level = {"error": f"{type(ex).__name__}: {ex}"}
    if level is None:
        return None
    out["level"] = level
    return out


def rating_text(t: Text, s: dict) -> None:
    """The difficulty panel's section, after the scenario's summary (ScenarioRating.render())."""
    t.append("\n\nDifficulty", "bold").append("  (the AI plays every side: a relative measure)\n", "dim")
    if s.get("error"):
        t.append(f"{s['error']}\n", "bold red")
    lv = s.get("level")
    if lv is not None and "error" in lv:
        t.append(f"Level: {lv['error']}\n", "yellow")
    elif lv is not None:
        t.append("Level ", "bold").append(f"{lv['level']}", "bold cyan").append(f" for {lv['size']}")
        t.append(f"  ({lv['low']}-{lv['high']})\n", "dim")
        t.append("  " + ", ".join(f"{k} {v:.0%}" for k, v in sorted(lv["rungs"].items())) + "\n", "dim")
    elif s.get("level_progress"):
        done = ", ".join(f"level {k}: {v:.0%}" for k, v in sorted(s["level_progress"].items()))
        t.append(f"Level: playing the ladder... {done}\n", "dim")
    elif s.get("note"):
        t.append(f"{s['note']}\n", "dim")
    if (d := s.get("difficulty")) is not None:
        render_difficulty(t, d, s.get("party", []))


def render_difficulty(t: Text, d: dict, names: list[str]) -> None:
    """A difficulty for the panel: the band, the numbers and a line per fighter."""
    if "error" in d:
        t.append(f"Rate for: {d['error']}\n", "yellow")
        return
    t.append(f"\nFor {', '.join(names)}  ", "bold").append(DF.band_text(d), "bold cyan")
    t.append(f"  ({d['runs']} runs)\n", "dim")
    t.append(
        f"  score {d['score']:.0%} (won {d['won']:.0%}, drawn {d['drawn']:.0%}), deaths {d['deaths']:.2f} a run, "
        f"someone down in {d['down_share']:.0%}\n  knockdowns {d['knockdowns']:.1f}, HP left {d['hp_left']:.0%}, "
        f"~{d['rounds']:.0f} rounds\n"
    )
    for n in d["notes"]:
        t.append(f"  {n}\n", "dim")
    for f in d["fighters"][:SHOWN_FIGHTERS]:
        part = "" if f["runs"] == d["runs"] else f", in {f['runs']} of {d['runs']}"
        t.append(f"  {f['name'][:20]:<21}", "bold" if f["party"] else "")
        t.append(f"down {f['down']:.0%} dead {f['dead']:.0%} HP {f['hp_left']:.0%} deals {f['dealt']:.0f}{part}\n")


# ---------------------------------------------------------------------- New


def name_taken(m: EditorModel, name: str, doc: ScenarioDoc | None = None) -> bool:
    """Whether another scenario than `doc` has `name` (case-insensitive)."""
    return any(d is not doc and d.name.lower() == name.lower() for d in m.scenarios)


def check_new(m: EditorModel, name: str) -> str | None:
    """Why a new scenario's name won't do, or None."""
    if not name:
        return "A scenario needs a name."
    if name_taken(m, name):
        return f"Another scenario is named {name!r}."
    if m.scenarios_root is None:
        return "No scenarios folder (--scenarios)."
    return None


def new_data(name: str, map_ref: str) -> dict:
    """A new scenario's data: its name and map, and nothing on it yet."""
    return {"name": name, "map": map_ref, "tags": [], "fighters": [], "objects": [], "slots": []}


def map_options(m: EditorModel, doc: ScenarioDoc) -> list[tuple[str, str]]:
    """The map choice: the editor's maps by name, the one the scenario names keeping its written value (so showing
    it writes nothing back); a map that isn't the editor's listed as written.
    """  # noqa: D205  two lines
    raw = doc.data.get("map")
    cur: MapDoc | None = m.scenario_map(doc)
    opts = [(d.label, raw if d is cur else m.map_ref(d)) for d in m.maps]
    if isinstance(raw, str) and raw and cur is None:
        opts.append((f"{raw} (not one of the editor's maps)", raw))
    return opts
