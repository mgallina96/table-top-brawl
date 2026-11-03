"""The scenario screens' Textual-free helpers: a scenario's map with its slots lit, its briefing, the panes' rows.

Moved from `fights.fight` (web-fight), which re-exports every name; the scenario picker's and the slot screen's
presenters come here in the second part of the change.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import objectives as OB
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine.fightfiles import sheet_name
from fights.present.map.draw import NO_SIDE_COLOR, Look, map_text, overview_text, palette_of, side_color

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

zone_rect = PO.zone_rect


def scenario_stubs(sc: dict, creatures: list[dict] | None = None) -> list[dict]:
    """Stand-ins for the preview's map.

    Stand-ins for the preview's map: a preset (named as it will be) and a slot with a cell, each a minimal
    sheet on its cell with its side.
    """
    by_id = {t["id"]: t for t in (R.common_creatures() if creatures is None else creatures)}
    out, n = [], {}
    for f in sc["fighters"]:
        if f.get("sheet"):
            name = sheet_name(f["sheet"]) or Path(f["sheet"]).stem
        else:
            tpl = by_id.get(f["creature"], {"name": f["creature"]})
            k = n[f["creature"]] = n.get(f["creature"], 0) + 1
            name = f"{tpl['name']} {k}"
        out.append(({"name": name, "side": f.get("side")}, f))
    for s in sc["slots"]:
        out.append(({"name": s["label"], "side": s.get("side")}, s))
    stubs = []
    for i, (c, e) in enumerate(out):
        status = {"hp": 1, "max_hp": 1, "conditions": {}}
        if e.get("at") is not None:
            status["position"] = list(e["at"])
        stubs.append(R.Fighter.stub({"_id": f"stub{i}", **c}, status))
    return stubs


def place_text(e: dict) -> str:
    """Where a slot or preset starts, in words: its cell, its zone, or placed at the start."""
    if e.get("at") is not None:
        return f"at {R.fmt_cell(e['at'])}"
    if e.get("zone") is not None:
        return "zone " + zone_words(e["zone"])
    return "placed at the start"


def zone_words(zone: Sequence[int]) -> str:
    """[x1, y1, x2, y2] in words: "16,1 to 21,3"."""
    return " to ".join(R.fmt_cell(zone[i : i + 2]) for i in (0, 2))


SLOT_TINT = 0.5  # the scenario screens' map: a slot's cell or zone gets its side's colour mixed in this much


BRIEF_MIN = 8  # under a full-size map, the scenario screens' bottom pane (Briefing, Fighter) keeps this many rows


def scenario_colors(sc: dict, tileset: dict | str | None = None) -> dict:
    """Side -> colour on the scenario screens.

    side -> colour on the scenario screens, given out (side_color()) in the order the sides appear: the presets,
    the slots, then the waves' fighters.
    """
    colors: dict = {}
    palette = palette_of(tileset)
    for e in [*sc["fighters"], *sc["slots"], *(f for w in sc["waves"] for f in w["fighters"])]:
        if e.get("side"):
            side_color({"name": "", "side": e["side"]}, None, colors, palette)
    return colors


def place_cells(e: dict, grid: dict) -> set:
    """The cells a slot starts on: its `at`, or every map cell of its zone (none for one placed at the start)."""
    if e.get("at") is not None:
        return {tuple(e["at"])}
    if e.get("zone") is None:
        return set()
    x1, y1, x2, y2 = zone_rect(e["zone"][:2], e["zone"][2:])
    return {(x, y) for y in range(y1, y2 + 1) for x in range(x1, x2 + 1) if (x, y) in grid["cells"]}


def scenario_objects(sc: dict) -> list[dict]:
    """The scenario's objects as pool entries ({name, tags, at}: the common object's tags) for the map."""
    by_name = {o["name"].lower(): o for o in R.common_objects()}
    return [
        {
            **by_name.get(o["name"].lower(), {"name": o["name"], "tags": []}),
            **R.object_overrides(o),
            "at": list(o["at"]),
        }
        for o in sc["objects"]
    ]


def scenario_map(
    sc: dict,
    grid: dict,
    cols: int,
    rows: int,
    *,
    stubs: list[dict] | None = None,
    lit: Iterable[dict] = (),
    colors: dict | None = None,
    tileset: dict | str | None = None,
) -> tuple[Text, bool]:
    """The scenario screens' map in `cols` x `rows` characters.

    When the whole map fits at full size (2 characters a cell): map_text() with the scenario's objects, `stubs` (default
    scenario_stubs()) drawn as the fight's markers (the AI's presets underlined) and the cells of the slots in `lit`
    (place_cells()) tinted with their side's colour (a Look, SLOT_TINT). Else overview_text() fitted to the space.
    Returns (text, full).
    """
    stubs = scenario_stubs(sc) if stubs is None else stubs
    colors = scenario_colors(sc, tileset) if colors is None else colors
    if 2 * grid["w"] > cols or R.tall(grid) > rows:
        text, _ = overview_text(grid, stubs, colors=colors, cols=max(1, cols), rows=max(1, rows), tileset=tileset)
        return text, False
    tint = {}
    for s in lit:
        col = colors.get(s["side"], NO_SIDE_COLOR) if s.get("side") else NO_SIDE_COLOR
        for cell in place_cells(s, grid):
            tint[cell] = Look(tint=col, share=SLOT_TINT)
    auto = {R.fid(stub) for stub, f in zip(stubs, sc["fighters"], strict=False) if f.get("auto", True)}
    text = map_text(
        grid, stubs, colors=colors, auto=auto, objects=scenario_objects(sc), tileset=tileset, overlay=tint.get
    )
    return text, True


def goal_text(o: dict, names: dict) -> str:
    """What an objective asks of its side, in words.

    What an objective asks of its side, in words ("survive 8 rounds", "defeat Wolf Alpha"); `names` maps preset
    ids to their names.
    """
    who = ", ".join(names.get(i, i) for i in o.get("who") or [])
    kind = o["type"]
    if kind == "defeat":
        return f"defeat {who}" if who else "defeat every foe"
    if kind == "survive":
        return f"survive {o['rounds']} round{'s' if o['rounds'] != 1 else ''}"
    if kind == "escape":
        return f"get {o['count']} out" if o.get("count") else "get everyone out"
    return _goal_rest_text(o, who, kind)


def _goal_rest_text(o: dict, who: str, kind: str) -> str:
    """goal_text(): a reach, take or protect objective in words (else the last side standing)."""
    if kind == "reach":
        return f"reach {zone_words(o['zone'])}"
    if kind == "take":
        return f"take the {o['object']}"
    if kind == "protect":
        return f"protect {who}"
    return "be the last side standing"


def wave_when(when: dict) -> str:
    """A wave's trigger in words: "round 5", "when players enter 2,14 to 15,22", "when 2 of dogs are down"."""
    if when.get("round") is not None:
        return f"round {when['round']}"
    if when.get("entered") is not None:
        return f"when {when['side']} enter {zone_words(when['entered'])}"
    return f"when {when['count']} of {when['down']} {'is' if when['count'] == 1 else 'are'} down"


def wave_repeat(w: dict) -> str:
    """How often a repeating wave comes, after its trigger ("then every 2 rounds, 10 times in all"), or ""."""
    times = w.get("times") or 1
    if times <= 1:
        return ""
    every = w["every"]
    return f"then every {'round' if every == 1 else f'{every} rounds'}, {times} times in all"


def wave_arrivals(fighters: list[dict], creatures: list[dict] | None = None) -> str:
    """What a wave brings, counted by name in order of appearance ("Wolf ×2"), with the side(s) they join."""
    by_id = {t["id"]: t for t in (R.common_creatures() if creatures is None else creatures)}
    counts: dict = {}
    for f in fighters:
        if f.get("sheet"):
            name = sheet_name(f["sheet"]) or Path(f["sheet"]).stem
        else:
            name = by_id.get(f["creature"], {"name": f["creature"]})["name"]
        counts[name] = counts.get(name, 0) + 1
    out = ", ".join(n if k == 1 else f"{n} ×{k}" for n, k in counts.items())
    sides = list(dict.fromkeys(f["side"] for f in fighters if f.get("side")))
    return out + (f" ({', '.join(sides)})" if sides else "")


def scenario_briefing(sc: dict, colors: dict | None = None, creatures: list[dict] | None = None) -> Text:
    """The picker's Briefing pane.

    The picker's Briefing pane: the briefing, then Goals (each objective (OB.defaults()): its side, in the side's
    colour, what it asks (goal_text()) and its `text`), Waves (when (wave_when()), what arrives (wave_arrivals())
    and how often (wave_repeat())), In the scene (the presets by side: names, AI or player) and Slots (label, side,
    place).
    """
    colors = scenario_colors(sc) if colors is None else colors
    stubs = scenario_stubs(sc, creatures)
    names = {f["id"]: s["name"] for s, f in zip(stubs, sc["fighters"], strict=False) if f.get("id")}
    out = Text(end="")

    def side(s: str | None, width: int = 0) -> Text:
        word = s or "no side"
        return Text(word.ljust(width), style=f"bold {colors.get(s, NO_SIDE_COLOR)}" if s else "dim")

    def head(title: str) -> None:
        if out.plain:
            out.append("\n")
        out.append(title, style="bold")

    if sc.get("briefing"):
        out.append(sc["briefing"] + "\n")
    goals = OB.defaults(sc)
    if goals:
        head("Goals")
        width = max(len(o["side"]) for o in goals)
        for o in goals:
            out.append("\n  ")
            out.append_text(side(o["side"], width))
            out.append(f"  {goal_text(o, names)}")
            if o.get("text"):
                out.append(f" · {o['text']}", style="italic dim")
    if sc["waves"]:
        head("Waves")
        for w in sc["waves"]:
            out.append(f"\n  {wave_when(w['when'])}: ", style="bold")
            out.append(wave_arrivals(w["fighters"], creatures))
            if again := wave_repeat(w):
                out.append(f" · {again}", style="dim")
    if sc["fighters"]:
        head("In the scene")
        groups: dict = {}
        for stub, f in zip(stubs, sc["fighters"], strict=False):
            groups.setdefault((f.get("side"), f.get("auto", True)), []).append(stub["name"])
        width = max(len(s or "no side") for s, _ in groups)
        for (s, auto), who in groups.items():
            out.append("\n  ")
            out.append_text(side(s, width))
            out.append(f"  {', '.join(who)}  ")
            out.append("AI" if auto else "player", style="dim")
    head("Slots")
    if not sc["slots"]:
        out.append("\n  none", style="dim")
    width = max((len(s["label"]) for s in sc["slots"]), default=0)
    sides = max((len(s.get("side") or "no side") for s in sc["slots"]), default=0)
    for s in sc["slots"]:
        out.append(f"\n  {s['label']:<{width}}  ", style="bold")
        out.append_text(side(s.get("side"), sides))
        out.append(f"  {place_text(s)}", style="dim")
    return out


def bottom_rows(height: int, width: int, need: int, grid: dict | None) -> int:
    """The rows of the scenario screens' bottom pane under the map pane.

    The rows of the scenario screens' bottom pane (Briefing, Fighter: `need` rows with its border) under the map
    pane, in a right column of `width` x `height`. When the map fits at full size (border and padding counted): all
    it needs if the map still fits above it, else what the map leaves (at least BRIEF_MIN, or `need` if less). When
    it doesn't, or that leaves no room: at most half the column (the map falls back to its overview).
    """
    need = max(3, need)
    if grid is not None and 2 * grid["w"] + 4 <= width:
        left = height - (R.tall(grid) + 2)
        if left >= min(need, BRIEF_MIN):
            return min(need, left)
    return max(3, min(need, height // 2))
