"""The map form's overworld layers, without widgets: the risk and area rows, and encounter tables as one line of text.

An overworld map (a world's map) can carry `risk` (a digit per cell: ten times it in percent), `areas` (rows of area
glyphs and a legend of {name, encounters}) and a default `encounters` table. The map form (maps.py) paints the two
layers with the painter and edits a table as text: entries separated by `;`, each the scenario's name or file, then
an optional weight `xN` and an optional `day` or `night` ("Dogs in the Alley x2 night; Road Ambush").

Any map can carry a `ceiling` (ceiling-lights): rows of light glyphs on each level (the ground's in `ceiling.rows`, a
level's in its own `ceiling`) and one legend of glyph -> light preset ({kind, light, color, blink}). The painter
paints it as a fourth layer, on the level shown; a map saved with no ceiling glyph left loses it (prune_ceiling()).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import resolve as R
from fights.engine import rest as RS

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

CELLS, RISK, AREAS, CEILING = "cells", "risk", "areas", "ceiling"
LAYERS = (CELLS, RISK, AREAS, CEILING)  # what the painter paints: the glyphs, risk digits, area glyphs, ceiling lights
EMPTY = "."  # risk 0, no area
AREA_GLYPHS = "abcdefghijklmnopqrstuvwxyz"  # what a new area takes, the first free
WEIGHT = re.compile(r"x(\d+)")
WHEN = ("day", "night")


def blank(w: int, h: int) -> list[str]:
    """A layer of `h` rows of `w` empty cells."""
    return [EMPTY * w for _ in range(h)]


def fitted(rows: object, w: int, h: int) -> list[str]:
    """`rows` (a layer, maybe missing or of another size) as `h` rows of `w` cells, padded with `.` or cropped."""
    got = [r for r in rows if isinstance(r, str)] if isinstance(rows, list) else []
    out = [(r + EMPTY * w)[:w] for r in got[:h]]
    return out + blank(w, h - len(out))


def paint(rows: list[str], cells: Iterable[tuple[int, int]], ch: str) -> list[str]:
    """`rows` with `ch` on `cells` (cells off the rows left out)."""
    out = [list(r) for r in rows]
    for x, y in cells:
        if 0 <= y < len(out) and 0 <= x < len(out[y]):
            out[y][x] = ch
    return ["".join(r) for r in out]


def new_area_glyph(name: str, taken: Iterable[str]) -> str | None:
    """The glyph a new area takes: the first letter of its name's last word when free, else the first free letter."""
    taken = set(taken)
    words = [w for w in name.lower().split() if w[:1].isalpha()]
    first = words[-1][0] if words else ""
    if first and first in AREA_GLYPHS and first not in taken:
        return first
    return next((g for g in AREA_GLYPHS if g not in taken), None)


def scenario_name(raw: str, folder: Path | None = None) -> str:
    """The name of the scenario an entry names (its file's `name`), else the entry as written."""
    found = RS.find_scenario(raw, folder or R.SCENARIOS_PATH)
    if found is None:
        return raw
    try:
        return str(json.loads(Path(found).read_text(encoding="utf-8")).get("name") or raw)
    except OSError, ValueError:
        return raw


def table_text(entries: object, name_of: Callable[[str], str] = scenario_name) -> str:
    """An encounter table as one line: "Dogs in the Alley x2 night; Road Ambush" (weight 1 and no time left out)."""
    out = []
    for e in entries if isinstance(entries, list) else []:
        if not isinstance(e, dict) or not isinstance(e.get("scenario"), str):
            continue
        bits = [name_of(e["scenario"])]
        if isinstance(e.get("weight"), int) and e["weight"] != 1:
            bits.append(f"x{e['weight']}")
        if e.get("when") in WHEN:
            bits.append(e["when"])
        out.append(" ".join(bits))
    return "; ".join(out)


def parse_table(text: str, find: Callable[[str], str | None]) -> tuple[list[dict], str | None]:
    """A table typed as table_text() writes it: (entries, None), or ([], why it won't do).

    `find(name)` gives the file name an entry is saved under (a scenario's file), or None for no such scenario.
    """
    entries = []
    for part in (p.strip() for p in text.split(";")):
        if not part:
            continue
        words = part.split()
        entry: dict = {}
        if words and words[-1].lower() in WHEN:
            entry["when"] = words.pop().lower()
        if words and (m := WEIGHT.fullmatch(words[-1].lower())):
            words.pop()
            if int(m.group(1)) < 1:
                return [], f"{part}: a weight is 1 or more"
            entry["weight"] = int(m.group(1))
        name = " ".join(words)
        if not name:
            return [], f"{part}: no scenario"
        found = find(name)
        if found is None:
            return [], f"no scenario {name!r}"
        entries.append({"scenario": found} | entry)
    return entries, None


def scenario_file(name: str, folder: Path | None = None) -> str | None:
    """The file name a table saves for a scenario named `name` (its name or file, like --scenario), or None."""
    found = R.find_scenario(name, folder or R.SCENARIOS_PATH)
    return None if found is None else Path(found).name


# ---------------------------------------------------------------------- the ceiling (ceiling-lights)

CEILING_KIND_CHOICES = (("a fire (it flickers)", "fire"), ("a lamp", "lamp"))
NEW_CEILING_LIGHT = {"kind": "lamp", "light": 4}  # what + add light makes


def ceiling_of(data: dict | None) -> dict:
    """The map's `ceiling` ({} without one)."""
    c = data.get("ceiling") if isinstance(data, dict) else None
    return c if isinstance(c, dict) else {}


def ceiling_legend(data: dict | None) -> dict:
    """The map's ceiling legend ({} without one)."""
    lg = ceiling_of(data).get("legend")
    return lg if isinstance(lg, dict) else {}


def level_dicts(data: dict) -> list:
    """The map's levels that are objects ([] without levels)."""
    lv = data.get("levels")
    return [x for x in lv if isinstance(x, dict)] if isinstance(lv, list) else []


def ceiling_stack(data: dict | None, w: int, h: int) -> list[str]:
    """The ceiling rows of every level, fitted, stacked as the painter's grid is (a `.` row between two levels)."""
    if not isinstance(data, dict):
        return []
    out = fitted(ceiling_of(data).get("rows"), w, h)
    for lv in level_dicts(data):
        out += [EMPTY * w, *fitted(lv.get("ceiling"), w, h)]
    return out


def paint_ceiling(data: dict, cells: Iterable[tuple[int, int]], ch: str, w: int, h: int) -> bool:
    """`ch` (a ceiling glyph, `.` erasing) on the painter's `cells` (stacked: every level), in the map's ceiling rows.

    The ground's go to `ceiling.rows`, a level's to its own `ceiling` (made on its first light). Whether anything
    changed.
    """
    by_level: dict[int, list[tuple[int, int]]] = {}
    for x, y in cells:
        z, ly = divmod(y, h + 1)
        if ly < h and 0 <= x < w:
            by_level.setdefault(z, []).append((x, ly))
    levels = level_dicts(data)
    changed = False
    for z, got in by_level.items():
        if z > len(levels):
            continue
        holder = ceiling_of(data) if z == 0 else levels[z - 1]
        key = "rows" if z == 0 else "ceiling"
        old = fitted(holder.get(key), w, h)
        new = paint(old, got, ch)
        if new == old and (holder.get(key) is not None or ch == EMPTY):
            continue
        if z == 0:
            data["ceiling"] = {"rows": new, "legend": ceiling_legend(data)}
        else:
            holder["ceiling"] = new
            data.setdefault("ceiling", {"rows": blank(w, h), "legend": {}})
        changed = True
    return changed


def prune_ceiling(data: dict) -> None:
    """A map with no ceiling glyph left loses its `ceiling` and its levels'; a level with none loses its own."""
    if not isinstance(data, dict):
        return
    levels = level_dicts(data)
    for lv in levels:
        if isinstance(lv.get("ceiling"), list) and not lights_in(lv["ceiling"]):
            del lv["ceiling"]
    if "ceiling" in data and not lights_in(ceiling_of(data).get("rows")) and not any("ceiling" in x for x in levels):
        del data["ceiling"]


def resize_ceiling(data: dict, w: int, h: int) -> None:
    """The map's ceiling rows (the ground's and the levels') fitted to a new size, as the map's rows are."""
    holders = [(ceiling_of(data), "rows"), *((lv, "ceiling") for lv in level_dicts(data))]
    for holder, key in holders:
        if isinstance(holder.get(key), list):
            holder[key] = fitted(holder[key], w, h)


def lights_in(rows: object) -> bool:
    """Whether the ceiling rows `rows` hold any light glyph."""
    return isinstance(rows, list) and any(isinstance(r, str) and r.strip(EMPTY) for r in rows)


def erase_ceiling_glyph(data: dict, g: str) -> None:
    """Every `g` of the map's ceiling rows (the ground's and the levels') made `.`."""
    holders = [(ceiling_of(data), "rows"), *((lv, "ceiling") for lv in level_dicts(data))]
    for holder, key in holders:
        rows = holder.get(key)
        if isinstance(rows, list):
            holder[key] = [r.replace(g, EMPTY) if isinstance(r, str) else r for r in rows]


def new_ceiling_glyph(taken: Iterable[str]) -> str | None:
    """The glyph a new ceiling light takes: the first free letter `a` to `z`."""
    taken = set(taken)
    return next((g for g in AREA_GLYPHS if g not in taken), None)


def ceiling_label(g: str, light: object) -> str:
    """A ceiling preset as the palette says it: "a  lamp 5 #f4f8ff blinking" (`.`: no light)."""
    if g == EMPTY or not isinstance(light, dict):
        return f"{g}  no light"
    bits = [str(light.get("kind", "?")), str(light.get("light", "?"))]
    bits += [str(light["color"])] if light.get("color") else []
    bits += ["blinking"] if light.get("blink") else []
    return f"{g}  {' '.join(bits)}"
