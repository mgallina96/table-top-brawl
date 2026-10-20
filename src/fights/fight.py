#!/usr/bin/env python3
"""Interactive turn loop (Textual) on top of fights.engine.resolve.

    uv run fight data/fighters/a.json data/fighters/b.json [--creature wolf ...] [--env wall,blinding] [--seed N]
    uv run fight --resume data/logs/<date>_<time> [--reset]
    uv run fight --scenario dogs_in_the_alley [data/fighters/a.json ...]   (no sheets at all: a picker)

Rolls initiative, then cycles through the fighters in order. Each turn: pick a target and an
action (details shown while you browse), then Act (saves, next turn) or Dry run (shows the
outcome, changes nothing). Ends when one or fewer fighters have HP left. Quit with ctrl+q; ctrl+c copies the log text selected with the mouse.
The log is also written to data/logs/<date>_<time>.txt (--logs DIR, --no-log); spawned creatures (--creature, or the
roster) get their own sheets in data/logs/<date>_<time>/. That folder also keeps the fight's settings (fight.settings:
who is in it, sides, lethality, scene tags, AI-played fighters) and its state (fight.state: everyone's
status and the ground; sheet files are never written), so `--resume data/logs/<date>_<time>` goes on with the
same fight. Fighters marked auto (--auto NAME, A, or the sides screen) are played by the AI: p pauses, . steps;
--delay SECONDS sets the pause before an AI turn is played (+ faster, - slower).
The map pane (m) shows the room through a window: with it focused, arrows/hjkl move the cursor over the cells the
actor can reach (the window follows), Enter (or a click) sets where they move before acting, Esc stays; w picks where
a slipping-away action ends. H J K L / shift+arrows, PgUp/PgDn and the wheel pan, c recentres on the actor, [ and ]
jump between fighters, z shows the whole map (overview); M gives the map the whole screen. v orders a big fight's
status table. ? lists every key in groups (the footer shows only those of every turn). Unplaced fighters (and
joiners) are put on the map on a placement screen (--place NAME=X,Y, --auto-place; --zone SIDE=X1,Y1,X2,Y2 or z
there gives a side a deploy zone). A fresh fight started without --map, --place or --zone first shows a map picker
(the maps of --maps DIR, default data/maps/; Enter picks, Esc takes the arena) and everyone is placed fresh on the map
picked; cells given with --place / --zone are cells of the default arena unless --map is given. A recorded cell
that doesn't fit the fight's map (off it, on a wall, taken) is dropped and that fighter placed again.
A scenario (data/scenarios/*.json: a map, fighters and creatures on their cells, objects, slots) starts with
--scenario PATH|NAME, the sheets given filling its slots (a slot screen asks for the rest); fight.py with no sheets
opens a picker of --scenarios DIR (default data/scenarios/), the slot sheets coming from --fighters DIR.
"""  # noqa: E501  --help prints this docstring as written

from __future__ import annotations

import argparse
import contextlib
import copy
import datetime as dt
import json
import math
import os
import random
import sys
import tempfile
from collections import deque
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual import events
from textual.actions import SkipAction
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.css.query import NoMatches
from textual.css.scalar import Scalar
from textual.screen import ModalScreen, Screen
from textual.strip import Strip
from textual.widgets import (
    Label,
    Select,
    Button,
    Checkbox,
    DataTable,
    Footer,
    Header,
    Input,
    OptionList,
    RichLog,
    Static,
)
from textual.widgets.option_list import Option

from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import objectives as OB
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine.vocab import STATS
from fights.ui.mapview import (  # re-exported: F.map_text, F.MapView ...
    terrain_mark,
    AWAY_BG,
    CURSOR_BG,
    DEAD_STYLE,
    DEST_BG,
    LINE_MARK,
    Look,
    Animation,
    Callout,
    Frame,
    build_animation,
    callout_frames,
    callout_specs,
    callouts,
    place_callouts,
    NARROW,
    NO_SIDE_COLOR,
    OBJECT_COLOR,
    OBJECT_GLYPH,
    OVERLAYS,
    PATH_MARK,
    SHADE_BG,
    SIDE_COLORS,
    TILESETS,
    ZONE_BG,
    MapView,
    Viewport,
    bodies,
    framed,
    label_of,
    legend_text,
    load_tileset,
    map_layout,
    map_text,
    offscreen,
    offscreen_text,
    overlay_for,
    overview_cell,
    overview_scale,
    overview_text,
    palette_of,
    preview_marks,
    push_cells,
    ruled,
    seen_cells,
    side_color,
    sight_line,
    standing,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    from textual.selection import Selection

SELF = "__self__"
LOG_DIR = paths.LOGS
SUMMARY_STYLE = "bold #ff9e3d"  # the narrator's line: a color no other log line uses
DELAY = 0.8  # default seconds between an auto fighter's pick showing and it being played, so the log can be followed
DELAYS = (0, 0.2, 0.4, 0.8, 1.5, 3, 6)  # the ladder + and - step through
MIN_DELAY = 0.01  # Textual timers divide by the interval, so a delay of 0 is scheduled with this
REPEAT_STEP = AI.REPEAT_STEP  # AI suggestion: score lost by a move already played n times in this situation
MIN_CELLS = 10  # the placement screen's map window is never smaller than this many cells either way
MIN_FIGHTERS = 2  # a fight needs at least this many fighters who can fight (a trap doesn't count)
APART_CELLS = 2  # cells: fighters this far from each other (or farther) are apart, out of each other's reach
SIGHT_MEMO = 64  # sight overlays the map pane remembers (emptied when it holds more)
ZONE_NUMS = 4  # a deploy zone's numbers: X1,Y1,X2,Y2 (two opposite corners)
LEGEND_LINES = 0  # the legend's lines in the map pane (0: none, hovering a cell says what it is; M shows it all)
MAP_MIN_ROWS = 30  # under this many rows (or NARROW columns) the map starts hidden (m shows it)
# the layout's shares (of the space between header and footer) and their bounds
SIDE_SHARE, SIDE_MIN, SIDE_MAX = 0.32, 36, 56  # the sidebar: roster and turn panel (columns)
LOG_SHARE, LOG_MIN, LOG_MAX = 0.20, 6, 14  # the log, full width at the bottom (rows)
WORK_SHARE, WORK_MIN = 0.42, 12  # the turn panel and the details, side by side under the map (rows)
TURN_SHARE, TURN_MIN, TURN_MAX = 0.5, 36, 60  # the turn panel's width (of the right column)
DETAIL_MIN_W = 34  # narrower than this beside the turn panel, the details go under it instead
DETAIL_STACKED = 0.4  # the details' share of the work row's height when they are under the turn panel
MAP_MIN = (8, 6)  # the smallest map window (cells) the pane shows
RULER_MIN = (12, 8)  # the smallest window (cells) the rulers (R) are drawn on
BIG_FIGHT = 12  # more fighters than this: the status table sorts (actor first, v picks the order)
STATUS_ORDERS = ("distance", "initiative", "side")  # v cycles through these
STRIP_ROWS = 4  # the expanded map's log strip: its rows at first (b cycles STRIP_SIZES; 0 = hidden)
STRIP_SIZES = (STRIP_ROWS, 8, 0)
STRIP_KEEP = 200  # lines of each kind (summary, detail) the strip can show again when it switches (B)
AUTO_ROUNDS = (
    30  # rounds (a pass through the turn order) of auto turns with no user turn in between before auto-play pauses
)


class StripLog(RichLog):
    """The expanded map's log strip.

    The expanded map's log strip (FightApp.strip_*): tells the app when it is scrolled (it follows the newest line
    only while at the bottom) and gives the focus back to the map on Esc.
    """

    def watch_scroll_y(self, old_value: float, new_value: float) -> None:
        """The strip was scrolled: the app is told (it follows the newest line only at the bottom)."""
        super().watch_scroll_y(old_value, new_value)
        if self.is_mounted and hasattr(self.app, "strip_scrolled"):
            self.app.strip_scrolled()

    def at_bottom(self) -> bool:
        """The strip is scrolled to its last line."""
        return self.scroll_y >= self.max_scroll_y

    def on_key(self, event: events.Key) -> None:
        """`escape` in the strip: the focus goes back to the map."""
        if event.key != "escape":
            return
        event.stop()
        event.prevent_default()
        if hasattr(self.app, "map_view") and (view := self.app.map_view()) is not None and view.display:
            self.call_after_refresh(view.focus)  # after this key: the map's own Esc would leave the big map


class SelectableLog(RichLog):
    """A RichLog whose text can be selected with the mouse and copied (ctrl+c).

    A RichLog whose text can be selected with the mouse and copied (ctrl+c), like Textual's plain Log, which
    can't color lines. A message wrapped over several rows copies as several lines.
    """

    ALLOW_SELECT = True

    def get_selection(self, selection: Selection) -> tuple[str, str] | None:
        """The selected text of the log, and the line separator for the copy."""
        return selection.extract("\n".join(line.text for line in self.lines)), "\n"

    def selection_updated(self, _selection: Selection | None) -> None:
        """The selection changed: the lines are drawn again with the new highlight."""
        self._line_cache.clear()
        self.refresh()

    def _render_line(self, y: int, scroll_x: int, width: int) -> Strip:
        if y >= len(self.lines):
            return Strip.blank(width, self.rich_style)
        line = self.lines[y]
        selection = self.text_selection
        if selection is None:
            line = super()._render_line(y, scroll_x, width)
        else:
            if (span := selection.get_span(y)) is not None:
                start, end = span
                end = line.cell_length if end == -1 else min(end, line.cell_length)
                start = min(start, end)  # a selection may start past the end of a short line
                if start < end:
                    # only the highlight: the theme's selection color for text is "transparent", which comes out
                    # as the background color and hides the text, so the text keeps its own color
                    style = Style(bgcolor=self.screen.get_component_rich_style("screen--selection").bgcolor)
                    picked = line.crop(start, end)
                    picked = Strip(Segment.apply_style(picked, post_style=style), picked.cell_length)
                    line = Strip.join([line.crop(0, start), picked, line.crop(end)])
            line = line.crop_extend(scroll_x, scroll_x + width, self.rich_style)
        return line.apply_offsets(scroll_x, y)  # lets the mouse map screen cells back to log text


def fmt_parts(parts: list) -> str:
    """A roll's parts for the log: `d10 5 + AGI 5 - 1 dazed`.

    The die and a stat read label first, any other term value first with its sign (the record already leaves zeros out).
    """
    out = []
    for i, (label, value) in enumerate(parts):
        sign = "-" if value < 0 else "+"
        term = f"{label} {abs(value)}" if label == "d10" or label in STATS else f"{abs(value)} {label}"
        out.append(term if i == 0 and value >= 0 else f"{sign} {term}")
    return " ".join(out)


def fmt_roll(total: int, parts: list | None) -> str:
    """`9 (d10 5 + AGI 5 - 1 dazed)`, or just the total when the record has no parts."""
    return f"{total} ({fmt_parts(parts)})" if parts else str(total)


def fmt_initiative(die: int, key: tuple) -> str:
    """An initiative roll for the log: `10 (d10 4 + 6)` (the total, then the die and the bonus)."""
    bonus = key[1]
    return f"{key[0]} (d10 {die}{f' + {bonus}' if bonus > 0 else f' - {-bonus}' if bonus < 0 else ''})"


def obj_label(o: dict) -> str:
    """A common object on one line: name, tags, requirements, damage, range modifiers, bleeds."""
    bits = [o["name"], f"[{', '.join(o.get('tags', []))}]"]
    if o.get("requires"):
        bits.append(" ".join(f"{k}{v}" for k, v in o["requires"].items()))
    if o.get("damage"):
        bits.append(o["damage"])
    if o.get("range_mod"):
        bits.append(" ".join(f"{k}{v:+d}" for k, v in o["range_mod"].items()))
    if o.get("bleeds"):
        bits.append("bleeds")
    return " ".join(bits)


HP_COLORS = ("#d05050", "#e0b040", "#5cbf5c")  # the roster's HP bar: low, middle, high (by thirds)
METER_W = 7  # the roster's bars (cells), "27/30" written over them
METER_BG = "#3a3a3a"  # the empty part of a bar
# the roster's backgrounds, by dark theme: the stripe, the actor, the target
ROSTER_BG = {True: ("#1d2128", "#1f3a5c", "#4a3a14"), False: ("#eef0f3", "#d4e3f7", "#f7e7bf")}
ROSTER_NAME_MIN = 14  # under this many characters for the name the roster puts the bars on their own line


def meter(value: int, top: int, colors: Sequence[str]) -> Text:
    """A bar of METER_W cells with "value/top" written over it.

    A bar of METER_W cells with "value/top" written over it: the filled share on its colour (thirds of `colors`,
    low to high), the rest on a dark ground.
    """
    share = max(0.0, min(1.0, value / top)) if top else 0.0
    filled = round(share * METER_W)
    col = colors[min(len(colors) - 1, int(share * len(colors)))] if len(colors) > 1 else colors[0]
    label = f"{value}/{top}".center(METER_W)[:METER_W]
    out = Text()
    for i, ch in enumerate(label):
        out.append(ch, style=f"bold #101010 on {col}" if i < filled else f"#d0d0d0 on {METER_BG}")
    return out


def pack(items: list[str], width: int, sep: str = " · ") -> list[str]:
    """Items joined by `sep` into lines of at most `width` characters (an item longer than a line gets its own)."""
    lines, cur = [], ""
    split = []
    for it in items:  # an item longer than a line is broken at its spaces
        rest = it
        while len(rest) > width and " " in rest[:width]:
            cut = rest.rfind(" ", 0, width + 1)
            split.append(rest[:cut])
            rest = rest[cut + 1 :]
        split.append(rest)
    for it in split:
        if cur and len(cur) + len(sep) + len(it) > width:
            lines.append(cur)
            cur = it
        else:
            cur = f"{cur}{sep}{it}" if cur else it
    if cur:
        lines.append(cur)
    return lines


def out_label(c: dict) -> str:
    """What the roster adds after the name of a fighter who is out: " (dead)", " (unconscious)", " (down)"."""
    if R.dead(c):
        return " (dead)"
    if standing(c):
        return ""
    return " (unconscious)" if R.st(c)["hp"] > 0 else " (down)"


SETTINGS = "fight.settings"  # in the fight's folder; not *.json, so nothing takes it for a sheet


def load_settings(folder: str | Path) -> dict:
    """A fight folder's saved settings.

    A fight folder's saved settings: {sheets (absolute paths), sides, lethal, env, auto, delay, map, zones,
    scenario, scenario_name}. A file
    from before `auto` was saved loads with no auto fighters, one from before `delay` with the default delay, one
    from before `map` on the default arena (None), one from before `zones` with no deploy zones, one from before
    `scenario` with none (None), one from before scenario objectives with no `objectives` / `waves` /
    `scenario_state` (None: the fight ends as one without a scenario).
    """
    path = Path(folder) / SETTINGS
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as err:
        msg = f"{folder}: no {SETTINGS} (not a fight folder, or a fight from before settings were saved)"
        raise SystemExit(msg) from err
    except ValueError as e:
        msg = f"{path}: invalid JSON ({e})"
        raise SystemExit(msg) from e
    return {
        "sheets": list(data.get("sheets", [])),
        "sides": dict(data.get("sides", {})),
        "lethal": dict(data.get("lethal", {})),
        "env": str(data.get("env", "")),
        "auto": list(data.get("auto", [])),
        "delay": data.get("delay", DELAY),
        "map": data.get("map"),
        "scenario": data.get("scenario"),
        "scenario_name": data.get("scenario_name"),
        "objectives": data["objectives"] if isinstance(data.get("objectives"), list) else None,
        "waves": list(data.get("waves") or []) if isinstance(data.get("waves"), list) else [],
        "scenario_state": data.get("scenario_state") if isinstance(data.get("scenario_state"), dict) else None,
        "zones": {
            str(s): zone_rect(r[:2], r[2:])
            for s, r in dict(data.get("zones") or {}).items()
            if isinstance(r, list) and len(r) == ZONE_NUMS and all(isinstance(v, int) for v in r)
        },
    }


# ---------------------------------------------------------------------------- deploy zones and the status order


def zone_rect(a: Sequence[int], b: Sequence[int]) -> tuple:
    """The rectangle (x1, y1, x2, y2) with corners `a` and `b`, any order, x1 <= x2 and y1 <= y2."""
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))


def in_zone(cell: tuple[int, int], rect: tuple) -> bool:
    """The cell lies inside the rectangle (x1, y1, x2, y2), edges included."""
    return rect[0] <= cell[0] <= rect[2] and rect[1] <= cell[1] <= rect[3]


def zone_cells(rect: tuple, grid: dict) -> list:
    """The cells of the zone a fighter can stand on (not blocking), row by row."""
    return [
        (x, y)
        for y in range(rect[1], rect[3] + 1)
        for x in range(rect[0], rect[2] + 1)
        if (x, y) in grid["cells"] and not grid["cells"][(x, y)]["blocks"]
    ]


def nearest_zone_cell(rect: tuple, free: Iterable[tuple[int, int]]) -> tuple | None:
    """The cell of `free` inside the zone nearest its centre, or None.

    The cell of `free` inside the zone nearest its centre (a side fills its zone outward from the middle,
    compactly), or None.
    """
    cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    inside = [x for x in free if in_zone(x, rect)]
    return min(
        inside,
        key=lambda x: (max(abs(x[0] - cx), abs(x[1] - cy)), abs(x[0] - cx) + abs(x[1] - cy), x[1], x[0]),
        default=None,
    )


def parse_zone(text: str) -> tuple[str, tuple]:
    """--zone SIDE=X1,Y1,X2,Y2 -> (side, rectangle); ValueError with the reason."""
    side, eq, rest = text.partition("=")
    side = side.strip()
    if not eq or not side:
        msg = "expected SIDE=X1,Y1,X2,Y2 with the side's name"
        raise ValueError(msg)
    try:
        nums = [int(v) for v in rest.split(",")]
    except ValueError:
        nums = []
    if len(nums) != ZONE_NUMS:
        msg = "expected SIDE=X1,Y1,X2,Y2 (four whole numbers, two opposite corners)"
        raise ValueError(msg)
    return side, zone_rect(nums[:2], nums[2:])


def zone_problem(side: str, rect: tuple, grid: dict, chars: list[dict], sides: dict | None = None) -> str | None:
    """Why the zone can't take its side.

    Why the zone can't take its side: a corner off the map, or fewer cells to stand on than the side has living
    fighters.
    """
    if not all(0 <= rect[i] < (grid["w"] if i % 2 == 0 else grid["h"]) for i in range(4)):
        return f"outside the map ({grid['w']}x{grid['h']}, cells 0,0 to {grid['w'] - 1},{grid['h'] - 1})"
    n = sum(AI.side_of(c, sides) == side and not R.dead(c) for c in chars)
    k = len(zone_cells(rect, grid))
    if k < n:
        return f"the zone holds {k} cells for {n} fighters"
    return None


def misfits(chars: list[dict], grid: dict) -> list[tuple[dict, tuple, str]]:
    """The fighters whose recorded cell doesn't fit `grid`, in sheet order, as (c, cell, reason).

    The fighters whose recorded cell doesn't fit `grid`, in sheet order, as (c, cell, reason): off the map, on a
    blocking cell (the feature's name), or on a cell a fighter earlier in the list already holds ("taken by A");
    R.place_problem() against the fighters accepted so far.
    """
    out, kept = [], []
    for c in chars:
        cell = R.position(c)
        if cell is None or R.dead(c):
            continue
        if R.place_problem(c, cell, kept, grid) is None:
            kept.append(c)
        elif cell not in grid["cells"]:
            out.append((c, cell, "off the map"))
        elif grid["cells"][cell]["blocks"]:
            out.append((c, cell, grid["cells"][cell]["name"]))
        else:
            out.append((c, cell, f"taken by {R.occupant(cell, kept, c)['name']}"))
    return out


def unplace(c: dict, chars: list[dict]) -> None:
    """Take `c` off the map at the start (a recorded cell that means nothing here).

    Take `c` off the map at the start (a recorded cell that means nothing here): no position, apart from
    everyone (a clinch or pin recorded with them ends), like a joiner.
    """
    R.st(c).setdefault("range", {})
    R.st(c).pop("position", None)
    for o in chars:
        if o is not c:
            R.st(o).setdefault("range", {})
            R.relate(c, o, "apart")


def map_file(path: str, folder: str | Path | None = None) -> str:
    """A map's file as the picker shows it: relative to the maps folder when it is under it, else its name."""
    try:
        return Path(path).relative_to(Path(folder)).as_posix() if folder is not None else Path(path).name
    except ValueError:
        return Path(path).name


def text_lines(text: str, width: int) -> int:
    """How many rows `text` takes wrapped at `width` columns (one per line at least)."""
    return sum(max(1, math.ceil(len(line) / max(1, width))) for line in text.split("\n"))


def map_preview(
    entry: dict,
    chars: list[dict],
    cols: int,
    rows: int,
    folder: str | Path | None = None,
    *,
    tileset: dict | str | None = None,
) -> Text:
    """The picker's preview of one catalog entry in `cols` x `rows` characters.

    The picker's preview of one catalog entry ({path, grid, error}) in `cols` x `rows` characters: name, file,
    size, the cells one can stand on, exits, scene tags, who will be placed fresh (fighters with a recorded cell),
    then the whole map (overview_text(), no fighters) and its features legend; a broken file: only its reason.
    """
    cols, rows = max(1, cols), max(1, rows)
    grid = entry.get("grid")
    if grid is None:
        return Text(f"{map_file(entry['path'], folder)}: can't use this map\n{entry['error']}")
    stand = sum(not cell["blocks"] for cell in grid["cells"].values())
    exits = sum("exit" in cell["tags"] for cell in grid["cells"].values())
    info = [
        f"{grid['name']}  {grid['w']}x{grid['h']}  {map_file(entry['path'], folder)}",
        f"{stand} cells to stand on, {exits} exit{'' if exits == 1 else 's'}",
        "scene tags: " + (", ".join(grid.get("tags") or []) or "none"),
    ]
    fresh = [f"{c['name']} (was {R.fmt_cell(R.position(c))})" for c in chars if R.position(c) is not None]
    if fresh:
        info.append("Placed fresh: " + ", ".join(fresh))
    head = "\n".join(info)
    legend = legend_text(grid, [], None, {}, cols, tileset=tileset)
    spare = rows - text_lines(head, cols) - (text_lines(legend.plain, cols) if legend.plain else 0)
    out = Text(head + "\n", end="")
    if spare >= 1:
        drawn, _ = overview_text(grid, [], cols=cols, rows=spare, tileset=tileset)
        out.append_text(drawn)
        out.append("\n")
    out.append_text(legend)
    out.rstrip()
    return out


def status_order(chars: list[dict], actor: dict | None, mode: str = "distance", sides: dict | None = None) -> list:
    """A big fight's status rows: the actor first, then the living by `mode`, the dead last.

    A big fight's status rows: `chars` (in initiative order) with the actor first, then the living by `mode` —
    distance to the actor (nearest first, ties by initiative), initiative, or side (by name, those on their own
    last) then distance — and the dead last, in initiative order.
    """
    rank = {id(c): i for i, c in enumerate(chars)}
    here = R.position(actor) if actor is not None else None

    def dist(c: dict) -> float:
        cell = R.position(c)
        return R.cell_dist(here, cell) if here is not None and cell is not None else math.inf

    if mode == "distance":
        key = lambda c: (dist(c), rank[id(c)])  # noqa: E731
    elif mode == "side":
        key = lambda c: (AI.side_of(c, sides) is None, AI.side_of(c, sides) or "", dist(c), rank[id(c)])  # noqa: E731
    else:
        key = lambda c: rank[id(c)]  # noqa: E731
    rest = [c for c in chars if c is not actor]
    first = [actor] if actor is not None and any(c is actor for c in chars) else []
    return first + sorted((c for c in rest if not R.dead(c)), key=key) + [c for c in rest if R.dead(c)]


def is_self(a: dict) -> bool:
    """The action targets its user."""
    return a.get("target", "opponent") == "self"


def groups_text(entries: list) -> str:
    """A `*_any` list: 'prone+dazed or unconscious'."""
    return " or ".join("+".join(g) for g in R.tag_groups(entries))


# requires keys that are a plain yes/no, in words
REQUIRES_FLAGS = {
    "not_holding": "empty hands",
    "not_clinched": "not in a clinch",
    "clinched": "in a clinch",
    "target_pinned_by_self": "you pin the defender",
    "target_holding": "the defender holds something",
    "target_pins_someone": "the defender holds someone down",
    "not_in_reach": "nobody in reach",
}


def risk_text(eff: dict) -> str:
    """A cell effect as the details say it: "AGI 6 or prone", "bleeding", "1d6 damage"."""
    what = ", ".join(
        [c for c, _ in R.cond_entries(eff.get("conditions", []))]
        + ([f"{eff['damage']} damage"] if eff.get("damage") else [])
    )
    chk = eff.get("check")
    return f"{chk['stat']} {chk['dc']} or {what}" if chk else what


def terrain_risks(
    a: dict,
    actor: dict,
    chars: list[dict],
    grid: dict,
    sides: dict | None,
    *,
    to: tuple[int, int] | None,
    after: bool = False,
    budget: int | None = None,
) -> list[str]:
    """What the move to `to` may do to the actor: the effects of the cells on its way and where it ends.

    What the move to `to` may do to the actor: the `enter` effects of the cells on its way ("through the chairs:
    AGI 6 or prone") and the `enter` and `stay` effects of the cell it ends on ("on broken glass: bleeding"), each
    once, in the order met; an `enter` effect that would stop them (prone, pinned, out cold) adds ", ending the turn
    there" on the move before the action, ", ending the move there" on a dash, a disengage or the move after the
    action (`after`: `actor` stands where the action is made from, `budget` the speed left). The way is the
    engine's (R.move_path(), a dash's or a disengage's own reach).
    """
    if to is None or not grid.get("hazards") or not R.on_grid(actor):
        return []
    ignore = ()
    if after:  # the move after the action: `budget` is what is left of the speed
        ignore = ()
    elif a.get("move") == "dash":
        budget = 2 * R.speed(actor)
    elif a.get("move") == "disengage":
        ignore = [o["name"] for o in R.enemies_adjacent(actor, chars, sides)]
    way = R.move_path(actor, to, chars, grid, sides, budget=budget, ignore=ignore) or []
    ending = ", ending the move there" if after or a.get("move") else ", ending the turn there"
    out, seen = [], set()
    for i, cell in enumerate(way):
        e = R.shown_entry(grid, cell)
        last = i == len(way) - 1
        for _, eff in R.live_effects(grid, cell, known=True):  # nothing of an unseen trap, nor of a spent one
            if id(eff) not in seen and (eff["when"] == "enter" or (last and eff["when"] == "stay")):
                seen.add(id(eff))
                stops = eff["when"] == "enter" and any(
                    c in AI.STOPS for c, _ in R.cond_entries(eff.get("conditions", []))
                )
                out.append(f"{'on' if last else 'through'} {e['name']}: {risk_text(eff)}{ending if stops else ''}")
    return out


def requires_text(req: dict) -> str:
    """An action's `requires`, readable: 'TEC 5+; defender: prone; you tagged cop'."""
    bits = []
    for key, v in req.items():
        bits += _require_bits(key, v)
    return "; ".join(bits)


def _require_bits(key: str, v: object) -> list[str]:
    """requires_text(): one `requires` key in words (none for a flag that is off)."""
    who = "you" if key.startswith("self") else "defender"
    if key == "min_stat":
        return [f"{s} {n}+" for s, n in v.items()]
    if key in REQUIRES_FLAGS:
        return [REQUIRES_FLAGS[key]] if v else []
    if key in ("self_has", "target_has", "self_type", "target_type"):
        return [f"{who}: {', '.join(v)}"]
    if key in ("self_not", "target_not"):
        return [f"{who} not: {', '.join(v)}"]
    if key == "target_has_any":
        return [f"defender: {groups_text(v)}"]
    return [_require_tag_bit(key, v, who)]


def _require_tag_bit(key: str, v: object, who: str) -> str:
    """_require_bits(): a tag, scene or held-object `requires` key in words (or a key added later, as it is)."""
    if key.endswith("_tags"):
        return f"{who} tagged {', '.join(v)}"
    if key.endswith("_tags_any"):
        return f"{who} tagged {groups_text(v)}"
    if key.endswith("_tags_not"):
        return f"{who} not tagged {', '.join(v)}"
    if key == "env_tag":
        return f"scene: {v}"
    if key == "holding_tag":
        return f"holding something {v}"
    # a key added later: still shown
    return f"{key} {json.dumps(v)}"


def obj_details(o: dict) -> str:
    """A common object in full, for the add-object screen's info pane."""
    lines = [o["name"], "tags: " + (", ".join(o.get("tags", [])) or "-")]
    if o.get("requires"):
        lines.append("needs: " + ", ".join(f"{k} {v}" for k, v in o["requires"].items()))
    dmg = o.get("damage") or R.held_dice(o) + " (from requirements/tags)"
    lines.append(f"damage: {dmg}" + (f" + {o['damage_stat']} bonus" if o.get("damage_stat") else ""))
    if o.get("bleeds") or "sharp" in o.get("tags", []):
        lines.append("wounds cause bleeding")
    if o.get("range_mod"):
        lines.append("to hit by distance: " + ", ".join(f"{k} {v:+d}" for k, v in o["range_mod"].items()))
    return "\n".join(lines)


class PlacementScreen(ModalScreen):
    """Put fighters on the map one by one, or a side at once in a deploy zone.

    Put fighters on the map one by one: the cursor moves over the free cells, Enter (or a click) places the
    current one, `a` auto-places the rest, `u` undoes the last one, Esc auto-places the rest. `z` starts a deploy
    zone: Enter on one corner and on the opposite one places every unplaced fighter of the current one's side in
    that rectangle (the app keeps it as the side's zone), `u` undoes the group, Esc cancels the zone. The map is a
    window like the fight screen's. `entry`: joiners, the cursor starts by an exit (or in their side's zone).
    Dismissed with the names placed by hand.
    """

    HELP_GROUP = "Placing"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("a", "auto", "Auto-place the rest"),
        Binding("u", "undo", "Undo"),
        Binding("z", "zone", "Zone for the side"),
        Binding("escape", "escape", "Auto-place the rest", show=False),
    ]
    CSS = """
    PlacementScreen { align: center middle; }
    #placebox { width: auto; height: auto; max-width: 90%; border: round $primary; background: $surface;
                padding: 0 1; }
    #placehead { width: auto; max-width: 70; }
    #placemap { width: auto; height: auto; border: round $secondary; padding: 0 1; }
    #placemap:focus { border: round $warning; }
    """

    def __init__(self, names: list[str], *, entry: bool = False) -> None:
        """Set up the screen for the fighters `names`; `entry`: they are joiners."""
        super().__init__()
        self.names = list(names)
        self.entry = entry
        # (names placed, everyone's status before, the zones before), for undo: one name, or a zone's group
        self.done: list[tuple[list, dict, dict]] = []
        self.zone_mode = False  # z: the cursor marks a zone's corners
        self.corner: tuple | None = None  # the zone's first corner, once marked

    def compose(self) -> ComposeResult:
        """The header, the map and the message line."""
        with Vertical(id="placebox"):
            yield Static(id="placehead")
            yield MapView(id="placemap")
            yield Static(id="placemsg")

    def placed(self) -> set:
        """The names placed so far (by hand or in a zone)."""
        return {n for d in self.done for n in d[0]}

    @property
    def current(self) -> dict | None:
        """The next fighter to place, or None when everyone is placed."""
        left = [n for n in self.names if n not in self.placed()]
        return self.app.by_name(left[0]) if left else None

    def on_mount(self) -> None:
        """Set up the map view (the window, the hooks) and start with the first fighter."""
        view = self.query_one("#placemap", MapView)
        view.grid = self.app.grid
        view.window = Viewport.whole(self.app.grid)
        self.fit_window()
        view.redraw, view.pick, view.clear, view.on_z = self.redraw, self.place, self.action_escape, self.action_zone
        view.fighter_cells = self.app.fighter_cells
        self.start()
        view.focus()

    def fit_window(self) -> None:
        """The window for the screen.

        The window for the screen: the box takes up to 90% of the width, the header, messages and legend come
        out of the height.
        """
        view = self.query_one("#placemap", MapView)
        w, h = self.app.size.width, self.app.size.height
        if w and h:
            view.window.fit(self.app.grid, max(MIN_CELLS, (w * 9 // 10 - 8) // 2), max(MIN_CELLS, h - 14))

    def on_resize(self, _ev: events.Resize) -> None:
        """The terminal was resized: the window is fitted again and the map drawn."""
        self.fit_window()
        self.redraw()

    def free(self, c: dict) -> set:
        """The cells `c` can be placed on."""
        return {x for x in self.app.grid["cells"] if not R.place_problem(c, x, self.app.chars, self.app.grid)}

    def start(self) -> None:
        """Set up the map for the next fighter to place; everyone placed: done."""
        c = self.current
        if c is None:
            return self.dismiss(sorted(self.placed(), key=self.names.index))
        view = self.query_one("#placemap", MapView)
        self.zone_mode, self.corner = False, None
        view.shade = self.free(c)
        view.cursor = view.home = self.app.entry_cell(c, view.shade) if self.entry else self.app.suggest_cell(c)
        view.reveal(view.cursor)
        self.redraw()
        return None

    def zone_shown(self, c: dict) -> set:
        """The cells drawn as a zone: the rectangle being marked, else the current fighter's side's zone."""
        view = self.query_one("#placemap", MapView)
        if self.zone_mode and self.corner is not None and view.cursor is not None:
            rect = zone_rect(self.corner, view.cursor)
        else:
            side = AI.side_of(c, self.app.sides)
            rect = self.app.zones.get(side) if side is not None else None
        if rect is None:
            return set()
        return {(x, y) for y in range(rect[1], rect[3] + 1) for x in range(rect[0], rect[2] + 1)}

    def redraw(self) -> None:
        """Draw the header, the map with the cursor and the legend."""
        # not `is_mounted`: Textual sets it only after on_mount, whose start() is the first draw
        c, app = self.current, self.app
        try:
            view = self.query_one("#placemap", MapView)
        except NoMatches:  # not composed yet, or already gone (the map's blur on dismiss)
            return
        if c is None:
            return
        n = len(self.names)
        i = len(self.placed()) + 1
        if self.zone_mode:
            head = (
                f"Zone for {app.side_label(c)}: Enter on {'the opposite corner' if self.corner else 'one corner'}"
                f"{f' (from {R.fmt_cell(self.corner)})' if self.corner else ''}, Esc cancels"
            )
        else:
            head = (
                f"Place {c['name']} ({app.side_label(c)}){f', {i} of {n}' if n > 1 else ''}: arrows/hjkl move, "
                "Enter or a click places, z zone for the side, a auto-places the rest, u undoes the last one, "
                "Esc = auto-place the rest"
            )
        self.query_one("#placehead", Static).update(Text(head))
        win = view.window  # (z is the zone here, not the overview)
        text = map_text(
            app.grid,
            app.chars,
            sides=app.sides,
            colors=app.side_colors,
            auto=app.auto,
            shade=view.shade,
            cursor=view.cursor,
            ghost=None if self.zone_mode else label_of(c["name"], [x["name"] for x in app.chars]),
            objects=R.POOL,
            window=win,
            zone=self.zone_shown(c),
            tileset=app.tileset,
        )
        text.append("\n")
        text.append_text(
            legend_text(
                app.grid,
                app.chars,
                app.sides,
                app.side_colors,
                max(2 * win.cols, 24),
                objects=R.POOL,
                tileset=app.tileset,
            )
        )
        if counts := offscreen(win, app.chars, app.sides):
            text.append("\n")
            text.append_text(offscreen_text(counts, app.side_colors))
        view.update(text)
        view.border_title = app.grid["name"] + (f"  {R.fmt_cell(view.cursor)}" if view.cursor else "")

    def say(self, text: str = "", style: str = "red") -> None:
        """Show `text` on the message line (empty: clear it)."""
        self.query_one("#placemsg", Static).update(Text(text, style=style) if text else "")

    def place(self, cell: tuple[int, int]) -> None:
        """Enter or a click on `cell`: the current fighter goes there (in zone mode: a corner is marked)."""
        c = self.current
        if c is None:
            return None
        if self.zone_mode:
            return self.mark_corner(tuple(cell))
        snap = {x["name"]: copy.deepcopy(x["current_status"]) for x in self.app.chars}
        try:
            R.place(c, cell, self.app.chars, self.app.grid)
        except ValueError as e:
            return self.say(str(e))
        self.done.append(([c["name"]], snap, dict(self.app.zones)))
        self.app.log_line(f"{c['name']} placed at {R.fmt_cell(cell)}")
        self.app.refresh_status()  # the fight screen behind shows them on the map
        self.say()
        self.start()
        return None

    def action_zone(self) -> None:
        """z: mark a deploy zone for the current fighter's side (z again, or Esc, cancels)."""
        c = self.current
        if c is None:
            return None
        if self.zone_mode:
            return self.action_escape()
        if AI.side_of(c, self.app.sides) is None:
            return self.say(f"{c['name']} is on their own: zones are for a side (g sets sides)")
        view = self.query_one("#placemap", MapView)
        self.zone_mode, self.corner = True, None
        view.shade = {x for x, cell in self.app.grid["cells"].items() if not cell["blocks"]}
        self.say("")
        self.redraw()
        return None

    def mark_corner(self, cell: tuple[int, int]) -> None:
        """A zone corner on `cell`: the first one is kept, the second places the side's unplaced fighters."""
        if self.corner is None:
            self.corner = cell
            return self.redraw()
        c, app = self.current, self.app
        side = AI.side_of(c, app.sides)
        rect = zone_rect(self.corner, cell)
        group = [n for n in self.names if n not in self.placed() and AI.side_of(app.by_name(n), app.sides) == side]
        room = [x for x in zone_cells(rect, app.grid) if not any(R.position(o) == x for o in app.chars if R.on_grid(o))]
        if len(room) < len(group):
            self.corner = None
            self.say(f"the zone holds {len(room)} free cells for {len(group)} fighters: mark a bigger one")
            return self.redraw()
        snap = {x["name"]: copy.deepcopy(x["current_status"]) for x in app.chars}
        zones_before = dict(app.zones)
        app.zones[side] = rect
        for n in group:
            app.place_fighter(app.by_name(n))
        R.sync_ranges(app.chars)
        self.done.append((group, snap, zones_before))
        app.log_line(
            f"{side} zone {R.fmt_cell(rect[:2])} to {R.fmt_cell(rect[2:])}: "
            + ", ".join(f"{n} at {R.fmt_cell(R.position(app.by_name(n)))}" for n in group)
        )
        app.refresh_status()
        self.say()
        self.start()
        return None

    def action_undo(self) -> None:
        """`u`: undo the last placement (one fighter, or a zone's group)."""
        if self.zone_mode:
            return self.action_escape()
        if not self.done:
            return self.say("nothing to undo")
        names, snap, zones = self.done.pop()
        for x in self.app.chars:  # back as they were, the ranges the placement changed included
            if x["name"] in snap:
                x["current_status"].clear()
                x["current_status"].update(snap[x["name"]])
        self.app.zones.clear()
        self.app.zones.update(zones)
        self.app.log_line(f"{', '.join(names)} taken off the map again")
        self.app.refresh_status()
        self.start()
        return None

    def action_escape(self) -> None:
        """Esc: cancel the zone being marked, else auto-place the rest."""
        if self.zone_mode:
            self.zone_mode, self.corner = False, None
            c = self.current
            if c is not None:
                self.query_one("#placemap", MapView).shade = self.free(c)
            self.say("zone cancelled", style="")
            return self.redraw()
        self.action_auto()
        return None

    def action_auto(self) -> None:
        """`a`: close the screen; the app auto-places whoever is left."""
        self.dismiss(sorted(self.placed(), key=self.names.index))  # the app auto-places whoever is left


class SpawnScreen(ModalScreen):
    """Pick a common object and drop an instance of it on the ground (the shared pool)."""

    HELP_GROUP = "Add object"
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "dismiss", "Close")]
    CSS = """
    SpawnScreen { align: center middle; }
    #spawnbox { width: 90%; height: 80%; max-width: 110; border: round $primary; background: $surface; padding: 0 1; }
    #spawnrow { height: 1fr; }
    #spawnlist { width: 1fr; }
    #spawninfo { width: 1fr; padding: 0 1; }
    #spawncell { height: 3; }
    #spawnmsg { height: 1; }
    """

    def compose(self) -> ComposeResult:
        """The object list, its details, the cell field and the message line."""
        with Vertical(id="spawnbox"):
            yield Static("Add an object to the ground: Enter adds one, Esc closes")
            with Horizontal(id="spawnrow"):
                yield OptionList(
                    *[Option(obj_label(o), id=f"c{i}") for i, o in enumerate(R.common_objects())], id="spawnlist"
                )
                yield Static(id="spawninfo")
            yield Input(placeholder="cell X,Y (blank: the free cell nearest the actor)", id="spawncell")
            yield Static(id="spawnmsg")

    def on_mount(self) -> None:
        """The object list focused, the first one highlighted."""
        self.query_one("#spawnlist", OptionList).focus()
        self.query_one("#spawnlist", OptionList).highlighted = 0

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """An object highlighted: its details are shown."""
        if ev.option is not None:
            self.query_one("#spawninfo", Static).update(obj_details(R.common_objects()[int(ev.option.id[1:])]))

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """Enter on an object: one is added on the cell typed (blank: the free cell nearest the actor)."""
        tpl = R.common_objects()[int(ev.option.id[1:])]
        text = self.query_one("#spawncell", Input).value.strip()
        at = None
        if text:  # blank: the free cell nearest the actor
            try:
                at = R.parse_cell(text)
            except SystemExit as e:
                return self.query_one("#spawnmsg", Static).update(str(e))
            cell = self.app.grid["cells"].get(at)
            if cell is None or cell["blocks"]:
                return self.query_one("#spawnmsg", Static).update(f"{R.fmt_cell(at)} isn't a floor cell of the map")
        n = self.app.spawn(tpl, at)
        self.query_one("#spawnmsg", Static).update(
            f"Added {tpl['name']} at {R.fmt_cell(R.POOL[-1]['at'])} ({n} on the ground)"
        )
        return None


class Selector(Static, can_focus=True):
    """One choice among several on one line: "Target ◂ Aida Grassi · 2 ▸  1/4 (t)".

    ← and → (focused) or a click on its left or right half step through `items` ([(id, label Text)]); the owner's
    `changed(id)` hears it.
    """

    HELP_GROUP = "Turn"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("left", "step(-1)", "Previous choice", show=False),
        Binding("right", "step(1)", "Next choice", show=False),
    ]

    def __init__(self, title: str, key: str, **kw: object) -> None:
        """Set up the selector titled `title`, with `key` the key that cycles it."""
        super().__init__(**kw)
        self.title, self.key = title, key
        self.items: list[tuple[str, Text]] = []
        self.index: int | None = None
        self.changed = lambda _value: None

    @property
    def value(self) -> str | None:
        """The id of the current choice, or None."""
        return self.items[self.index][0] if self.index is not None else None

    def set_items(self, items: list, current: str | None = None) -> None:
        """The choices, keeping `current` when it is one of them (else the first)."""
        self.items = items
        ids = [i for i, _ in items]
        self.index = ids.index(current) if current in ids else 0 if items else None
        self.show()

    def show(self) -> None:
        """Draw the current choice with its position among the items."""
        t = Text(f"{self.title} ", style="bold")
        if self.index is None:
            t.append("none", style="dim")
        else:
            t.append("◂ ", style="bold cyan")
            t.append_text(self.items[self.index][1])
            t.append(" ▸", style="bold cyan")
            t.append(f"  {self.index + 1}/{len(self.items)} ({self.key})", style="dim")
        t.no_wrap, t.overflow = True, "ellipsis"
        self.update(t)

    def action_step(self, d: int) -> None:
        """Step `d` choices along (wrapping round) and tell the owner."""
        if not self.items:
            return
        self.index = (self.index + d) % len(self.items)
        self.show()
        self.changed(self.value)

    def on_click(self, ev: events.Click) -> None:
        """A click on the left half steps back, on the right half forward."""
        off = ev.get_content_offset(self)
        if off is not None:
            self.action_step(-1 if off.x < self.size.width // 2 else 1)


class Roster(Static):
    """The sidebar's list of fighters (FightApp.refresh_roster_text()); a click on a fighter makes them the target."""

    def on_click(self, ev: events.Click) -> None:
        """A click on a fighter's line makes them the target."""
        off = ev.get_content_offset(self)
        if off is not None:
            self.app.roster_click(off.y)


class TargetScreen(ModalScreen[str | None]):
    """T: the target from a list (nearest first), filtered by what is typed; Enter picks, Esc cancels."""

    HELP_GROUP = "Choose target"
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", "Cancel")]
    CSS = """
    TargetScreen { align: center middle; }
    #tgtbox { width: 60; height: 80%; border: round $primary; background: $surface; padding: 0 1; }
    #tgtlist { height: 1fr; }
    """

    def __init__(self, items: list, current: str | None) -> None:
        """Set up the list of `items` ([(name, label)]) with `current` highlighted."""
        super().__init__()
        self.items, self.current = items, current

    def compose(self) -> ComposeResult:
        """The hint, the filter field and the list."""
        with Vertical(id="tgtbox"):
            yield Static("Target: type to filter, Enter picks, Esc cancels")
            yield Input(placeholder="name", id="tgtfilter")
            yield OptionList(id="tgtlist")

    def on_mount(self) -> None:
        """The full list, the filter focused."""
        self.fill("")
        self.query_one("#tgtfilter", Input).focus()

    def fill(self, text: str) -> None:
        """The list filtered by `text` (any case), keeping the current target highlighted."""
        ol = self.query_one("#tgtlist", OptionList)
        ol.clear_options()
        shown = [(i, label) for i, label in self.items if text.lower() in label.plain.lower()]
        ol.add_options([Option(label, id=i) for i, label in shown])
        ids = [i for i, _ in shown]
        ol.highlighted = ids.index(self.current) if self.current in ids else 0 if ids else None

    def on_input_changed(self, ev: Input.Changed) -> None:
        """The filter changed: the list follows it."""
        self.fill(ev.value)

    def on_input_submitted(self, _ev: Input.Submitted) -> None:
        """Enter in the filter: the highlighted target is picked."""
        ol = self.query_one("#tgtlist", OptionList)
        if ol.highlighted is not None:
            self.dismiss(ol.get_option_at_index(ol.highlighted).id)

    def on_key(self, ev: events.Key) -> None:
        """`up` and `down` in the filter move the list."""
        if ev.key in ("up", "down"):  # the arrows move the list while the filter has the focus
            ol = self.query_one("#tgtlist", OptionList)
            ol.action_cursor_up() if ev.key == "up" else ol.action_cursor_down()
            ev.stop()

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """Enter on a target: it is picked."""
        self.dismiss(ev.option.id)

    def action_cancel(self) -> None:
        """`escape`: closed without a pick."""
        self.dismiss(None)


class EnvScreen(ModalScreen[str | None]):
    """e: the fight's scene tags (comma-separated; the map's own come on top). Enter applies, Esc cancels."""

    HELP_GROUP = "Scene tags"
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", "Cancel")]
    CSS = """
    EnvScreen { align: center middle; }
    #envbox { width: 70; height: auto; border: round $primary; background: $surface; padding: 0 1; }
    #envmap { color: $text-muted; }
    """

    def __init__(self, value: str, map_tags: Iterable[str]) -> None:
        """Set up the field with `value`, the map's own tags (`map_tags`) shown under it."""
        super().__init__()
        self.value, self.map_tags = value, list(map_tags)

    def compose(self) -> ComposeResult:
        """The hint, the tags field and the map's own tags."""
        with Vertical(id="envbox"):
            yield Static("Scene tags, comma-separated (wall, blinding): Enter applies, Esc cancels")
            yield Input(self.value, placeholder="wall,blinding", id="envinput")
            yield Static("The map's own: " + (", ".join(self.map_tags) or "none"), id="envmap")

    def on_mount(self) -> None:
        """The tags field focused."""
        self.query_one("#envinput", Input).focus()

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        """Enter in the field: the tags typed are applied."""
        self.dismiss(ev.value)

    def action_cancel(self) -> None:
        """`escape`: closed without a change."""
        self.dismiss(None)


class RosterScreen(ModalScreen):
    """Add or remove fighters mid-fight.

    Add or remove fighters mid-fight: Enter on a fighter makes them leave, Enter on a sheet from the sheets
    folder (or a path typed below) brings it in.
    """

    HELP_GROUP = "Roster"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "dismiss", "Close"),
        Binding("r", "toggle_reset", "Toggle reset"),
        Binding("ctrl+r", "toggle_reset", "Toggle reset", show=False),
    ]
    CSS = """
    RosterScreen { align: center middle; }
    #rosterbox { width: 90%; height: 80%; max-width: 138; border: round $primary; background: $surface; padding: 0 1; }
    #rosterrow { height: 1fr; }
    #rosterlist { width: 1fr; }
    #rostersummary { width: 1fr; padding: 0 1; border: round $secondary; }
    #rostermsg { height: auto; }
    """

    def compose(self) -> ComposeResult:
        """The hint, the list with the summary beside it, the reset line, the path field and the message line."""
        with Vertical(id="rosterbox"):
            yield Static(
                "Enter on a fighter: they leave. Enter on a sheet: they join and roll initiative. "
                "Enter on a creature: a new one is spawned and joins. Esc closes"
            )
            with Horizontal(id="rosterrow"):
                yield OptionList(id="rosterlist")
                with VerticalScroll(id="rostersummary"):
                    yield Static(id="rosterdetail")
            yield Static(id="reset")
            yield Input(placeholder="or a sheet path, then Enter", id="rosterpath")
            yield Static(id="rostermsg")

    reset = True

    def on_mount(self) -> None:
        """The reset line and the list, focused."""
        self.show_reset()
        self.rebuild()
        self.query_one("#rosterlist", OptionList).focus()

    def show_reset(self) -> None:
        """Draw the reset line with its checkbox."""
        self.query_one("#reset", Static).update(
            Text(  # a Text, not a str: Static would read "[x]" as markup and swallow it
                f"[{'x' if self.reset else ' '}] Reset joining fighters to their starting status"
                "  (r, or ctrl+r while typing a path; click to toggle)"
            )
        )

    def action_toggle_reset(self) -> None:
        """`r` (or ctrl+r, or a click): toggle resetting joiners to their starting status."""
        self.reset = not self.reset
        self.show_reset()
        self.rebuild()  # who can join depends on it

    def on_click(self, ev: events.Click) -> None:
        """A click on the reset line toggles it."""
        if getattr(ev.widget, "id", None) == "reset":
            self.action_toggle_reset()

    def candidates(self) -> list[tuple[dict, str]]:
        """(sheet, path) of the sheets in the fight's folders (FightApp.roster_dirs()) that aren't in the fight."""
        here = {os.path.abspath(c["_path"]) for c in self.app.chars}  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
        out = []
        for folder in self.app.roster_dirs():
            # dot files skipped, as glob.glob() did
            for p in sorted(str(f) for f in Path(folder).glob("*.json") if not f.name.startswith(".")):
                if p in here:
                    continue
                with contextlib.suppress(SystemExit, OSError, ValueError):  # not a character sheet: skipped
                    out.append((R.load(p), p))
        return out

    def rebuild(self) -> None:
        """The list again: who can leave, the sheets that can join, the creatures that can be spawned."""
        ol = self.query_one("#rosterlist", OptionList)
        keep = ol.highlighted or 0
        self._paths = self.candidates()
        opts = []
        for c in self.app.chars:
            if R.fixed(c):  # a trap never leaves: not offered
                continue
            why = self.app.leave_blocker(c)
            opts.append(Option(Text(f"leave: {c['name']}", style="dim" if why else ""), id=f"l{c['name']}"))
        for i, (c, path) in enumerate(self._paths):
            why = self.app.join_blocker(c, reset=self.reset)
            opts.append(
                Option(Text(f"join:  {c['name']}  ({Path(path).name})", style="dim" if why else ""), id=f"j{i}")
            )
        for t in R.common_creatures():
            opts.append(
                Option(
                    Text(
                        f"spawn: {t['name']}  ({R.creature_type(t)})", style="dim" if not self.app.creature_dir else ""
                    ),
                    id=f"s{t['id']}",
                )
            )
        ol.clear_options()
        ol.add_options(opts)
        ol.highlighted = min(keep, len(opts) - 1) if opts else None
        self.show_summary()

    def show_summary(self) -> None:
        """Side panel for the highlighted row: a character summary and whether they can leave/join."""
        ol = self.query_one("#rosterlist", OptionList)
        d = self.query_one("#rosterdetail", Static)
        if ol.highlighted is None:
            return d.update("")
        oid = ol.get_option_at_index(ol.highlighted).id
        if oid[0] == "s":
            return d.update(self.creature_summary(R.creature_template(oid[1:])))
        if oid[0] == "l":
            c = self.app.by_name(oid[1:])
            why, ok, note = self.app.leave_blocker(c), "Can leave the fight", None
        else:
            c = copy.deepcopy(self._paths[int(oid[1:])][0])
            why, ok = self.app.join_blocker(c, reset=self.reset), "Can join the fight"
            if self.reset:
                c["current_status"] = copy.deepcopy(c["starting_status"])
                note = "(shown reset to starting status)"
            else:
                note = "(shown as saved)"
            note += "\nArrives apart from everyone and rolls initiative"
        out = Text()
        out.append(c["name"] + "\n", "bold")
        if R.creature_type(c) != "humanoid":
            out.append(f"Type: {R.creature_type(c)}\n")
        out.append("  ".join(f"{k} {v}" for k, v in c["stats"].items()) + "\n")
        out.append(f"Initiative bonus {R.initiative_of(c)}\n\n")
        b = R.band(c)
        out.append(f"HP {b['hp']}/{b['max_hp']} ({b['hp_band']})\n")
        out.append(f"Stamina {b['stamina']}/{b['max_stamina']} ({b['stamina_band']})\n")
        conds = ", ".join(b["conditions"]) or "-"
        if b["bleeding_stacks"]:
            conds += f" (bleeding x{b['bleeding_stacks']})"
        out.append(f"Conditions: {conds}\n")
        out.append(f"Holding: {b['holding'] or '-'}\n")
        if oid[0] == "l":
            near = {n: r for n, r in b["range"].items() if any(o["name"] == n for o in self.app.chars)}
            out.append("Range: " + (", ".join(f"{n} {r}" for n, r in near.items()) or "-") + "\n")
        out.append("\n")
        out.append(why or ok, "red" if why else "green")
        if note and not why:
            out.append("\n" + note, "dim")
        d.update(out)
        return None

    def creature_summary(self, tpl: dict) -> Text:
        """A creature template in words: type, description, stats, initiative, HP, stamina and its own moves."""
        c = R.creature_sheet(tpl, tpl["name"])
        out = Text()
        out.append(f"{tpl['name']} ({R.creature_type(tpl)})\n", "bold")
        if tpl.get("description"):
            out.append(tpl["description"] + "\n", "italic")
        out.append("  ".join(f"{k} {v}" for k, v in c["stats"].items()) + "\n")
        out.append(f"Initiative bonus {R.initiative_of(c)}\n")
        b = R.band(c)
        out.append(f"HP {b['max_hp']}, stamina {b['max_stamina']}\n")
        out.append("Own moves: " + (", ".join(a["name"] for a in tpl.get("actions", [])) or "-") + "\n")
        out.append(f"{len(R.all_actions(c))} actions in all (common ones its type allows)\n\n")
        if self.app.creature_dir:
            out.append("Spawns a new one (its own sheet, a unique name) that joins apart from everyone", "green")
        else:
            out.append("No creature folder for this fight", "red")
        return out

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """A row highlighted: the summary follows it."""
        if ev.option_list.id == "rosterlist":
            self.show_summary()

    def finish(self, err: str | None, ok: str) -> None:
        """Show the outcome of a leave or join (`err`, else `ok`) and rebuild the list."""
        self.query_one("#rostermsg", Static).update(err or ok)
        self.rebuild()

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """Enter on a row: the fighter leaves, the sheet joins or the creature is spawned."""
        kind, rest = ev.option.id[0], ev.option.id[1:]
        if kind == "l":
            self.finish(self.app.leave(rest), f"{rest} left the fight")
        elif kind == "s":
            err, name = self.app.spawn_creature(rest)
            self.finish(err, f"{name} joined the fight")
        else:
            c, path = self._paths[int(rest)]
            name = c["name"]
            self.finish(self.app.join(path, reset=self.reset), f"{name} joined the fight")

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        """Enter in the path field: the sheet at that path joins."""
        if ev.input.id == "rosterpath" and ev.value.strip():
            path = ev.value.strip().strip('"')
            self.finish(self.app.join(path, reset=self.reset), f"{path} joined the fight")


class TickBox(Checkbox):
    """A checkbox drawn as `[x]` / `[ ]`: Textual's always shows an X and only recolors it, which is hard to read."""

    @property
    def _button(self) -> Content:
        return Content("[x]" if self.value else "[ ]")


class SidesScreen(ModalScreen):
    """Who is on which side in this fight, how far each one goes (the AI's lethality) and who the AI plays.

    Starts from the sheets' `side` / `lethality`; changes last for this fight only.
    """

    HELP_GROUP = "Sides"
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "dismiss", "Close")]
    CSS = """
    SidesScreen { align: center middle; }
    #sides { width: 90; height: auto; max-height: 90%; border: thick $primary; background: $surface; padding: 0 1; }
    .siderow { height: 1; margin-bottom: 1; }
    .siderow Label { width: 28; }
    .siderow Input { width: 1fr; }
    .siderow Select { width: 18; }
    .siderow Checkbox { width: 10; }
    #sideshelp { color: $text-muted; margin-bottom: 1; }
    """

    def compose(self) -> ComposeResult:
        """The help line and one row per fighter: side, lethality and AI."""
        app = self.app
        with VerticalScroll(id="sides"):
            yield Static(
                "Sides: same name = allies; empty = on their own. Lethality: how far the AI takes an "
                "enemy (unconscious, down, dead). AI: the AI plays their turns. Esc closes.",
                id="sideshelp",
            )
            for c in app.chars:
                side = AI.side_of(c, app.sides)
                with Horizontal(classes="siderow"):
                    yield Label(c["name"])
                    yield Input(side or "", placeholder="on their own", name=c["name"], compact=True)
                    yield Select(
                        [(x, x) for x in AI.LETHALITY],
                        value=AI.lethality_of(c, app.lethal),
                        allow_blank=False,
                        name=c["name"],
                        compact=True,
                    )
                    yield TickBox("AI", c["name"] in app.auto, name=c["name"], compact=True)

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A side typed: kept for this fight."""
        self.app.sides[ev.input.name] = ev.value.strip()

    def on_select_changed(self, ev: Select.Changed) -> None:
        """A lethality picked: kept for this fight."""
        self.app.lethal[ev.select.name] = ev.value

    def on_checkbox_changed(self, ev: Checkbox.Changed) -> None:
        """The AI checkbox toggled: the AI plays the fighter or not."""
        if ev.value:
            self.app.auto.add(ev.checkbox.name)
        else:
            self.app.auto.discard(ev.checkbox.name)


class MapPickScreen(ModalScreen):
    """The room for a fresh fight: the maps of the folder with a preview of the highlighted one.

    The room for a fresh fight: the maps of the folder (a catalog, R.map_catalog()) listed with their size and
    file, a preview of the highlighted one (map_preview()), the default arena preselected. Enter (or a click) on a
    usable map dismisses with its path; on a broken one it says why and stays. Esc dismisses with the preselected
    map. ctrl+q (the app's) quits.
    """

    HELP_GROUP = "Map pick"
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "default", "Take the default map")]
    CSS = """
    MapPickScreen { align: center middle; }
    #pickbox { width: 95%; height: 90%; border: round $primary; background: $surface; padding: 0 1; }
    #pickhead { height: 1; color: $text-muted; }
    #pickpanes { height: 1fr; }
    #picklist { width: 40; border: round $secondary; }
    #picklist:focus { border: round $warning; }
    #pickpreview { width: 1fr; height: 1fr; border: round $secondary; padding: 0 1; }
    #pickmsg { height: auto; color: $warning; }
    """

    def __init__(self, maps: list[dict], folder: str | Path | None = None) -> None:
        """Set up the picker on the catalog `maps`, files shown relative to `folder`."""
        super().__init__()
        self.maps = list(maps)
        self.folder = folder
        default = str(R.DEFAULT_MAP.resolve())
        usable = [i for i, m in enumerate(self.maps) if m.get("grid") is not None]
        self.default = next(
            (i for i in usable if str(Path(self.maps[i]["path"]).resolve()) == default), usable[0] if usable else None
        )
        self.message = ""  # the status line (a broken map's "can't use")
        self.shown: Text | None = None  # the preview as last drawn

    def compose(self) -> ComposeResult:
        """The hint, the list beside the preview, and the message line."""
        with Vertical(id="pickbox"):
            yield Static("Pick the room: Enter starts on the highlighted map, Esc on the default one", id="pickhead")
            with Horizontal(id="pickpanes"):
                yield OptionList(*(self.label(m) for m in self.maps), id="picklist")
                yield Static(id="pickpreview")
            yield Static(id="pickmsg")

    def label(self, m: dict) -> Text:
        """A map's line in the list: name, size and file (a broken one: unusable)."""
        file = map_file(m["path"], self.folder)
        if m.get("grid") is None:
            return Text(f"{file}  unusable", style="dim")
        g = m["grid"]
        return Text(f"{g['name']}  {g['w']}x{g['h']}  {file}")

    def on_mount(self) -> None:
        """The default map highlighted and the list focused; the preview once laid out."""
        ol = self.query_one("#picklist", OptionList)
        if self.default is not None:
            ol.highlighted = self.default
        ol.focus()
        self.call_after_refresh(self.redraw)

    @property
    def current(self) -> dict | None:
        """The highlighted catalog entry, or None."""
        i = self.query_one("#picklist", OptionList).highlighted
        return self.maps[i] if i is not None and 0 <= i < len(self.maps) else None

    def preview_size(self) -> tuple[int, int]:
        """The preview pane's size in characters (columns, rows)."""
        size = self.query_one("#pickpreview", Static).content_region.size
        return max(1, size.width), max(1, size.height)

    def redraw(self) -> None:
        """Draw the preview of the highlighted map."""
        m = self.current
        pane = self.query_one("#pickpreview", Static)
        if m is None:
            self.shown = None
            pane.update("")
            return
        cols, rows = self.preview_size()
        self.shown = map_preview(m, self.app.chars, cols, rows, self.folder, tileset=self.app.tileset)
        pane.update(self.shown)

    def say(self, text: str) -> None:
        """Show `text` on the message line."""
        self.message = text
        self.query_one("#pickmsg", Static).update(text)

    def on_option_list_option_highlighted(self, _ev: OptionList.OptionHighlighted) -> None:
        """A map highlighted: its preview is drawn."""
        self.say("")
        self.redraw()

    def on_resize(self, _ev: events.Resize) -> None:
        """The terminal was resized: the preview is drawn again once laid out."""
        self.call_after_refresh(self.redraw)

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """Enter on a map: dismissed with its path (a broken one says why)."""
        m = self.maps[ev.option_index]
        if m.get("grid") is None:
            self.say(f"can't use {map_file(m['path'], self.folder)}: {m['error']}")
            return
        self.dismiss(m["path"])

    def action_default(self) -> None:
        """`escape`: dismissed with the preselected map."""
        self.dismiss(self.maps[self.default]["path"] if self.default is not None else None)


# The fight screen's keys, by what they are for (the keys screen, ?, lists them in this order). FightApp.BINDINGS is
# this table flattened: a new key goes in a group here (tests/test_fight.py checks it). Only the keys of every turn
# are shown in the footer; MapView and the modal screens name their own group with HELP_GROUP.
KEY_GROUPS: list[tuple[str, list[Binding]]] = [
    (
        "General",
        [
            Binding("question_mark", "keys", "Keys", priority=True),  # priority: works over the modal screens too
            Binding("ctrl+c", "copy_log", "Copy the selected log text", show=False, priority=True),
            Binding("ctrl+q", "quit", "Quit", priority=True),
        ],
    ),
    (
        "Turn",
        [
            Binding("x", "act", "Act"),
            Binding("d", "dry_run", "Dry run"),
            Binding("w", "where_away", "Slip away to", show=False),
            Binding("W", "where_then", "Then move to", show=False),
            Binding("r", "cycle_range", "Range", show=False),
            Binding("h", "toggle_blocked", "Show or hide blocked actions", show=False),
        ],
    ),
    (
        "Panes",
        [
            Binding("t", "cycle('targets')", "Next target (nearest first)", show=False),
            Binding("T", "pick_target", "Choose the target from a list", show=False),
            Binding("a", "focus_pane('actions')", "Actions", show=False),
            Binding("o", "cycle('pool')", "Next object on the ground", show=False),
            Binding("c", "cycle('compel')", "Next compel target", show=False),
        ],
    ),
    (
        "AI",
        [
            Binding("i", "ai_suggest", "AI suggest"),
            Binding("A", "toggle_auto", "AI plays them", show=False),
            Binding("p", "pause_auto", "Pause AI", show=False),
            Binding("full_stop", "step_auto", "Step AI", show=False),
            Binding("plus", "faster", "AI faster", show=False),
            Binding("equals_sign", "faster", "AI faster", show=False),
            Binding("minus", "slower", "AI slower", show=False),
        ],
    ),
    (
        "Map",
        [
            Binding("m", "map", "Map"),
            Binding("M", "expand", "Big map", show=False),
            Binding("v", "status_order", "Order fighters", show=False),
            Binding("O", "overlay_cycle", "Overlays: threat, sight", show=False),
            Binding("R", "rulers", "Rulers", show=False),
            Binding("b", "strip_size", "Big map's log strip: 4, 8 lines, hidden", show=False),
            Binding("B", "strip_mode", "Big map's log strip: narrator's lines or the whole log", show=False),
            Binding(
                "Z", "toggle_motion", "Motion", tooltip="Animate turns on the map (any key finishes one)", show=False
            ),
        ],
    ),
    (
        "Fight",
        [
            Binding("f", "roster", "Fighters", tooltip="Add or remove fighters"),
            Binding("g", "sides", "Sides", show=False),
            Binding("e", "scene_tags", "Scene tags", show=False),
            Binding("n", "spawn_object", "Add object", show=False),
            Binding("s", "copy_summary", "Copy summary", show=False),
            Binding(
                "P",
                "toggle_positions",
                "With positions",
                tooltip="s also copies where everyone is, in words, before the summaries",
                show=False,
            ),
            Binding(
                "K",
                "keep_going",
                "Keep going",
                tooltip="After a scenario's outcome: play on, with no more objectives",
                show=False,
            ),
        ],
    ),
]
MAP_SUBLINE = "on the focused map"  # the Map group's rows after it are MapView's own keys


def binding_rows(app: App, bindings: Iterable[Binding]) -> list[tuple[str, str]]:
    """Bindings as the keys screen's rows.

    Bindings as the keys screen's rows: those with the same description (a tooltip, when there is one) share a
    row, keys in declaration order as app.get_key_display() shows them.
    """
    merged: dict[str, list[str]] = {}
    for b in bindings:
        merged.setdefault(b.tooltip or b.description, []).append(app.get_key_display(b))
    return [(" ".join(keys), desc) for desc, keys in merged.items()]


def key_rows(app: App, screen: Screen | None = None) -> list[tuple[str, list[tuple[str, str]]]]:
    """The keys screen's content: [(group, [(keys, description)])], built from the bindings themselves.

    KEY_GROUPS in order, the Map group followed by MapView's keys (after a row ("", MAP_SUBLINE)), ctrl+p for the
    command palette in General; bindings of a group with the same description share a row (keys in declaration order, as
    app.get_key_display() shows them; a binding's tooltip, when it has one, is the description). `screen`: a modal
    screen with a HELP_GROUP, whose keys come first.
    """

    def rows(bindings: Iterable[Binding]) -> list[tuple[str, str]]:
        return binding_rows(app, bindings)

    out = []
    for name, bindings in KEY_GROUPS:
        group = rows(bindings)
        if name == "General" and app.ENABLE_COMMAND_PALETTE:
            palette = Binding(app.COMMAND_PALETTE_BINDING, "command_palette", "Command palette")
            group.append((app.get_key_display(palette), "Command palette"))
        if name == "Map":
            group += [("", MAP_SUBLINE), *rows(MapView.BINDINGS)]
        out.append((name, group))
    if screen is not None and getattr(screen, "HELP_GROUP", None):
        out.insert(0, (screen.HELP_GROUP, rows(type(screen).BINDINGS)))
    return out


class KeysScreen(ModalScreen):
    """Every key of the fight screen, in groups (key_rows()); opened with ?, closed with Esc, ? or q."""

    HELP_GROUP = None  # its own keys are not listed
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "dismiss", "Close"),
        Binding("question_mark", "dismiss", "Close"),
        Binding("q", "dismiss", "Close"),
    ]
    CSS = """
    KeysScreen { align: center middle; }
    #keysbox { width: auto; height: auto; max-height: 90%; max-width: 90%; border: round $primary;
               background: $surface; padding: 0 1; }
    #keyshint { color: $text-muted; margin-bottom: 1; }
    .keygroup { width: auto; margin-bottom: 1; }
    """

    def __init__(self, groups: list[tuple[str, list[tuple[str, str]]]]) -> None:
        """Set up the screen for `groups` (key_rows())."""
        super().__init__()
        self.groups = groups

    def compose(self) -> ComposeResult:
        """The hint and one block per group of keys."""
        width = max((len(k) for _, rows in self.groups for k, _ in rows), default=0)
        with VerticalScroll(id="keysbox"):
            yield Static("Keys. Esc, ? or q close (in a text field, Esc leaves it first)", id="keyshint")
            for name, rows in self.groups:
                text = Text()
                text.append(name, style="bold underline")  # a span: the rows under it stay plain
                text.append("\n")
                for keys, desc in rows:
                    if keys:
                        text.append(f"  {keys:<{width}}  ", "bold")
                        text.append(desc + "\n")
                    else:
                        text.append(f"  {desc}\n", "dim italic")
                text.rstrip()
                yield Static(text, classes="keygroup")


def _detail_head(out: Text, a: dict) -> None:
    """FightApp.update_detail(): the action's name, category, cost, source, description and narration."""
    out.append(f"{a['name']}  ({a['id']})\n", "bold")
    out.append(
        f"{a['category']} · cost {a.get('cost', 0)} · {'personal' if a['source'] == 'character' else 'common'}\n"
    )
    if a.get("description"):
        out.append(a["description"] + "\n", "italic")
    if a.get("narration"):  # what the summary says instead of the description
        out.append(f"narrated as: {a['narration']}\n", "dim italic")
    out.append("\n")


def _detail_contest(out: Text, a: dict, actor: dict, t: dict | None) -> None:
    """FightApp.update_detail(): the target or range, and the roll: attack against defense."""
    if is_self(a):
        out.append("Target: self\n")
    else:
        out.append("Range: " + " / ".join(a.get("range", R.RANGES)) + "\n")
    if a.get("vs_clinchers"):
        out.append(
            f"Contest against every clinching opponent: {a['attack']} {R.stat(actor, a['attack'])} "
            f"{R.mods(actor)[0]:+d} conditions vs their {a['defense']}; one win of theirs keeps you down\n"
        )
    elif a.get("auto"):
        out.append("Always succeeds\n")
    elif a.get("attack"):
        am = R.mods(actor)[0]
        ep = R.escape_penalty(actor, a)
        out.append(
            f"Attack: {a['attack']} {R.stat(actor, a['attack'])}"
            f" {a.get('to_hit', 0):+d} to-hit {am:+d} conditions"
            + (f" {-ep:+d} escaping the lock" if ep else "")
            + "\n"
        )
        if t:
            out.append(f"Defense: {a['defense']} {R.stat(t, a['defense'])} {R.mods(t)[1]:+d} conditions\n")
        else:
            out.append(f"Defense: {a['defense']}\n")
        out.append("Hit if attack d10 beats defense d10; crit by 5+\n")


def _detail_damage(out: Text, a: dict, actor: dict, t: dict | None) -> None:
    """FightApp.update_detail(): the damage, the action's own or the held object's."""
    if a.get("damage"):
        ds = (
            f" + (({a['damage_stat']}-4)//2 = {(actor['stats'][a['damage_stat']] - 4) // 2:+d})"
            if a.get("damage_stat")
            else ""
        )
        out.append(f"Damage: {a['damage']}{ds} (+2 on crit)\n")
    if a.get("held_damage"):
        held = R.st(actor).get("holding")
        if held:
            thrown = a.get("held_after") == "drop"
            ds = held.get("damage_stat") or a.get("damage_stat")
            bonus = f" + (({ds}-4)//2 = {(R.stat(actor, ds) - 4) // 2:+d})" if ds else ""
            if "ranged" in held.get("tags", []) and t:
                rm = held.get("range_mod", {}).get(R.get_range(actor, t), 0)
                out.append(f"Weapon at this distance ({R.get_range(actor, t)}): {rm:+d} to hit\n")
            if held.get("bleeds") or "sharp" in held.get("tags", []):
                out.append("A hit makes the target bleed\n")
            out.append(
                f"Damage from held {held['name']}: {R.held_dice(held, thrown=thrown)}{bonus}"
                f"{' (thrown)' if thrown else ''}\n"
            )
        else:
            out.append("Damage from held object: (nothing held)\n")


def _detail_conds(items: list) -> str:
    """FightApp.update_detail(): conditions in words (names, or {cond, turns, min_margin} entries)."""

    def one(i: str | dict) -> str:
        if isinstance(i, str):
            return i
        bits = ([f"margin>={i['min_margin']}"] if i.get("min_margin") else []) + (
            [f"{i['turns']} turns"] if i.get("turns") else []
        )
        return i["cond"] + (f" ({', '.join(bits)})" if bits else "")

    return ", ".join(one(i) for i in items)


def _detail_effects(out: Text, a: dict) -> None:
    """FightApp.update_detail(): the conditions the action gives and takes, and its other effects."""
    for key, label in (
        ("on_hit", "On hit"),
        ("on_crit", "On crit"),
        ("on_miss_self", "On miss, self"),
        ("self_conditions", "Self gains"),
        ("remove_self_conditions", "Self loses"),
    ):
        if a.get(key):
            out.append(f"{label}: {_detail_conds(a[key])}\n")
    if a.get("disarm"):
        out.append("Makes the defender drop what they hold\n")
    if a.get("set_range"):
        out.append(f"Sets range: {a['set_range']}\n")
    if a.get("stamina_gain"):
        out.append(f"Recovers {a['stamina_gain']} + END//4 stamina\n")
    if a.get("self_damage"):
        out.append(f"Costs you {a['self_damage']} HP\n")


def _detail_submission(out: Text, a: dict) -> None:
    """FightApp.update_detail(): a submission hold's lock, hold, pass-out and yield; an interrupt's break."""
    if a.get("submission"):
        sub = R.submission_spec(a)
        out.append(f"Submission hold: {sub['lock_at']} hits lock it\n")
        if sub.get("escape_penalty"):
            out.append(f"  escaping a lock: -{sub['escape_penalty']} to hit\n")
        if h := sub.get("hold"):
            bits = (
                ([f"-{h['stamina']} stamina"] if h.get("stamina") else [])
                + ([f"{h['damage']} damage"] if h.get("damage") else [])
                # names or {cond, turns} entries; a hold doesn't roll, so min_margin means nothing there
                + (
                    [
                        _detail_conds(
                            [
                                c if isinstance(c, str) else {k: v for k, v in c.items() if k != "min_margin"}
                                for c in h["conditions"]
                            ]
                        )
                    ]
                    if h.get("conditions")
                    else []
                )
            )
            out.append(f"  each turn locked: {', '.join(bits)}\n")
        if po := sub.get("pass_out"):
            out.append(
                f"  from hit {po['at']}: {po.get('check', 'END')} check (DC {po.get('dc', 10)}, rising) "
                f"or out cold for {po.get('turns', 3)} turns\n"
            )
        if sub.get("yield_check"):
            out.append("  one nerve check to yield when the lock closes\n")
    if a.get("interrupt") is not None:
        end = a["interrupt"].get("range", "striking")
        out.append(f"Breaks the defender's hold on whoever they pin: those two end up {end}\n")


def _detail_compel(out: Text, a: dict) -> None:
    """FightApp.update_detail(): a compulsion's target, length, fallback and how it breaks."""
    if spec := R.compel_spec(a):
        who = {"free": "a target of their choice", "actor": "you", "choose": "whoever you pick (c)"}[spec["target"]]
        out.append(
            f"Compels the defender to use {R.compel_what(spec)} against {who}"
            f" for {spec['turns']} of their turns"
            + (f" (margin>={spec['min_margin']})" if spec["min_margin"] else "")
            + "\n"
        )
        out.append(
            "  if they can't comply: "
            + ("they lose the turn" if spec["fallback"] == "skip" else "they act freely")
            + "\n"
        )
        if res := spec.get("resist"):
            out.append(
                f"  shaken off on d10 + {res.get('stat', 'NRV')} vs {res.get('dc', 8)} "
                "at the end of each of their turns\n"
            )
        if spec.get("broken_by_damage"):
            out.append(f"  broken by a hit of {spec['broken_by_damage']}+ damage\n")


class FightApp(App):
    """The fight screen: the roster, the map, the turn panel, the details and the log."""

    CSS = """
    #main { height: 1fr; }
    #side { width: 51; height: 1fr; border: round $secondary; padding: 0 0 0 1; scrollbar-gutter: stable; }
    #status { width: 1fr; height: auto; }
    #right { width: 1fr; height: 1fr; }
    #map { width: 1fr; height: 1fr; border: round $primary; padding: 0 1; }
    #map:focus { border: round $warning; }
    .-expanded #side, .-expanded #work, .-expanded #log { display: none; }
    * { scrollbar-size-vertical: 1; }
    Selector { height: 1; padding: 0 1; background: $boost; }
    Selector:focus { background: $primary 40%; }
    #actions { height: 1fr; min-height: 5; border: round $primary; text-wrap: nowrap; text-overflow: ellipsis; }
    #detailbox { width: 1fr; height: 1fr; border: round $secondary; padding: 0 1; }
    #work { height: 1fr; }
    #turn { width: 44; height: 1fr; }
    OptionList:focus { border: round $warning; }
    #controls { display: none; }
    #controls Button { height: 1; min-width: 0; border: none; margin: 0 1 0 0; padding: 0 1; }
    #log { height: 11; border: round $secondary; }
    #strip { display: none; height: 4; background: $surface; padding: 0 1; }
    #strip:focus { background: $boost; }
    #stripnote { display: none; height: 1; color: $warning; padding: 0 1; }
    """
    # declare a new key in KEY_GROUPS
    BINDINGS: ClassVar[list[BindingType]] = [b for _, group in KEY_GROUPS for b in group]

    def __init__(
        self,
        chars: list[dict],
        env: str,
        seed: int | None,
        log_path: Path | None = None,
        creature_dir: Path | None = None,
        *,
        sides: dict | None = None,
        lethal: dict | None = None,
        auto: Iterable[str] | None = None,
        delay: float | None = None,
        map_path: str | None = None,
        placement: bool = False,
        zones: dict | None = None,
        maps: list | None = None,
        maps_folder: str | None = None,
        tiles: str | None = None,
        motion: bool = False,
        variety: bool = True,
        callouts: bool = False,
        fold_blocked: bool = False,
        intro: list[str] | None = None,
        scenario: str | None = None,
        scenario_name: str | None = None,
        objectives: list | None = None,
        waves: list | None = None,
        scenario_state: dict | None = None,
    ) -> None:
        """Set up the fight of `chars` (the sheets loaded), with the options of the command line."""
        super().__init__()
        self.chars = chars
        # the map's tileset (mapview.load_tileset()): `tiles` (--tiles NAME|PATH), else by the theme (pick_tiles())
        self.tiles = tiles
        self.tileset = load_tileset(tiles or "dark")
        self.map_path = str(map_path) if map_path else None  # None = the default arena
        self.grid = R.load_map(map_path)
        # a catalog (R.map_catalog()): the map picker comes first (use_map() fits the objects to the picked map)
        self.maps = maps
        self.maps_folder = maps_folder
        self.pending_log: list[str] = []  # lines from before the log is opened (the pick), written by start()
        # a scenario's opening lines ("Scenario: <name>", then the briefing, dimmed), first in the log
        self.intro: list[str] = list(intro or [])
        self.scenario = str(scenario) if scenario else None  # the scenario file it started from (saved)
        self.scenario_name = scenario_name
        # a scenario's objectives and reinforcement waves (objectives.py): None = no objectives (a fight started from
        # sheets, or a scenario fight from before them): it ends as always; the state is saved in fight.settings
        self.objectives: list | None = [dict(o) for o in objectives] if objectives is not None else None
        self.waves: list = copy.deepcopy(list(waves or []))
        self.sc = OB.ScenarioState.from_json(scenario_state)
        self.round_due = False  # the turn order wrapped: the next begin_turn() starts a new round
        self.next_up = True  # after an end, the fighter after the last actor is up when play goes on
        if maps is None:
            R.place_pool(self.grid, missing=False)  # an object on a cell this map blocks gets another
        # this fight's sides and lethality, by name, over the sheets' `side` / `lethality` (ai.py reads both)
        self.sides: dict[str, str] = dict(sides or {})
        self.lethal: dict[str, str] = dict(lethal or {})
        self.auto: set[str] = set(auto or ())  # fighters the AI plays (by name): their turns play themselves
        self.delay: float = DELAY if delay is None else delay  # seconds before an auto turn is played
        self._init_ai_state()
        self.creature_dir = creature_dir  # where spawned creatures' sheets go (the fight's folder)
        # every folder a fighter's sheet came from, kept after they leave or flee, so the roster still offers
        # them (and their neighbours) once the fight is down to the fighters of another folder
        self.sheet_dirs: set[str] = {os.path.dirname(os.path.abspath(c["_path"])) for c in chars}  # noqa: PTH100, PTH120  abspath: the user's spelling, `..` collapsed, no symlink followed
        self._init_view_state(log_path, motion=motion, callouts=callouts)
        self.rng = random.Random(seed)
        # the AI's own generator (variety among close calls, ai.pick_varied()): never the dice's, so the dice of a
        # fight don't move; the same seed gives the same picks (not saved: a resume starts it again)
        self.ai_rng = random.Random(f"{seed}:ai") if seed is not None else random.Random()
        self.variety = variety  # off: the AI's pick is always the ranking's first (library use may turn it off)
        self.recent = AI.Recent()  # each fighter's last two actions, noted after their real turns (not saved)
        self.varied: tuple | None = None  # this turn's draw: ((turn_no, actor, ranking), move key, candidates)
        self.env_text = env
        self.show_blocked = not fold_blocked  # h: the blocked actions listed (else folded into one line); not saved
        self._init_turn_state(placement=placement)
        # deploy zones: side -> (x1, y1, x2, y2), cells inclusive; auto-placement puts the side's fighters in it
        self.zones: dict[str, tuple] = {s: tuple(r) for s, r in (zones or {}).items()}

    def _init_ai_state(self) -> None:
        """__init__(): auto-play, the AI's thinking, its memory of the fight and the stall clock."""
        self.auto_paused = False
        self.auto_streak = (
            0  # auto turns played in a row with no user turn in between (pauses after AUTO_ROUNDS rounds)
        )
        self.thinking = False  # a worker thread is computing the AI's pick (the sheets must stay as they are)
        self.think_again = False  # a pick was asked for meanwhile: start it when the thread is done
        self.think_then = "schedule"  # what to do when the pick lands: "schedule" (play after the delay) or "play"
        self.auto_acting = False  # the turn being played is an auto one (for the streak)
        self.auto_timer = None  # the pending auto turn: (Timer, turn_no it was scheduled for)
        self.auto_best = None  # the AI's pick for an auto turn: (suggest() entry, turn_no)
        # how often each (fighter, action id, situation) was played this fight: the AI penalizes loops (not saved)
        self.memory = AI.Repeats()
        self.history: dict[tuple, int] = self.memory.history
        # the stall clock: quiet rounds in a row, passed to every suggestion (idle moves cost more; not saved)
        self.stall = AI.Stall()
        self.stall_before: dict | None = None  # the scene as the turn being played found it (Stall.view())
        self.ai_note: dict | None = None  # the last suggestion, shown in the details while it's still the pick

    def _init_view_state(self, log_path: Path | None, *, motion: bool, callouts: bool) -> None:
        """__init__(): the log file, the copied summaries, the map's overlays, rulers, motion and callouts."""
        self.log_path = log_path  # every log line is also appended here (opened on mount)
        self.log_file = None
        self.summaries: list[str] = []  # narrator lines of the last played turn and the skipped ones after it, for `s`
        self.summary_actor: str | None = None  # who played that turn (the positions line's horizon)
        self.with_positions = False  # `P`: `s` copies the positions line first (not saved)
        self.overlays: tuple = ()  # `O`: the map's overlays, OVERLAYS in turn (not saved)
        self.rulers = False  # `R`: coordinate rulers on the map pane (when it has room; not saved)
        # `Z` / --motion: a turn is animated on the map before the next one starts (off in library use and tests)
        self.motion = motion
        self.motion_said = motion  # the sub-title says "motion off" once motion was on (or Z was pressed)
        # --callouts: the action and its outcome as short labels on the map after each turn (off in library use)
        self.callouts = callouts
        self.threat_memo: tuple | None = None  # (situation key, ai.threat_cells()) of the last threat tint
        self.sight_memo: dict = {}  # (id(grid), the actor's cell) -> {cell: seen} (mapview.seen_cells())

    def _init_turn_state(self, *, placement: bool) -> None:
        """__init__(): the turn order, the selection, placement, the panes, the log strip and the roster."""
        self.order: list[str] = []
        self.init_keys: dict[str, tuple] = {}
        self.turn = 0
        self.turn_no = 0  # running count of turns taken (skipped ones included), shown in the log
        self.over = False
        self.target_name: str | None = None
        self.action_id: str | None = None
        self.compel_name: str | None = None  # who a compel "choose" action sends the defender after
        self.last_action: dict[str, str] = {}  # per-fighter last selected action id
        self.last_target: dict[str, str] = {}  # per-fighter target selected when they last acted (or SELF)
        self._building = False
        self.saved_settings: dict | None = None  # what fight.settings holds, so it is written only on a change
        # the grid: unplaced fighters at the start and joiners go through PlacementScreen (else auto-placed)
        self.placement = placement
        self.placing = False  # a placement screen is up: auto turns wait
        self.ready = False  # True once start() has run, with its map and log fit (for tests; the app never reads it)
        self.dest: tuple | None = None  # this turn's destination (None = stay; a movement action's engine pick)
        self.away: tuple | None = None  # where a slipping-away action ends (None = the engine's pick)
        self.away_mode = False  # the map cursor is picking `away` (w) instead of `dest`
        self.then: tuple | None = None  # where the actor moves after the action (W; None = no move after it)
        self.then_mode = False  # the map cursor is picking `then` (W) instead of `dest`
        self.side_colors: dict[str, str] = {}  # side -> map color, given out in order of appearance
        self.map_shown: bool | None = None  # the user's m toggle (None: shown unless the terminal is narrow)
        self.expanded = False  # M: the map takes the whole screen
        # the log strip under the expanded map: the narrator's lines ("summary") or every line ("all", B), b's height
        self.strip_mode = "summary"
        self.strip_size = 0  # index in STRIP_SIZES
        self.strip_buf = {"summary": deque(maxlen=STRIP_KEEP), "detail": deque(maxlen=STRIP_KEEP)}
        self.strip_seq = 0
        self.strip_texts: list[str] = []  # what the strip holds now, as plain text (for tests; the app never reads it)
        self.strip_following = True  # at the bottom: new lines keep it there; scrolled up: it holds its place
        self.strip_new = 0  # lines written since it was scrolled up ("↓ N new")
        self.status_mode = STATUS_ORDERS[0]  # how a big fight's status table is ordered (v)
        self.status_title = "Fighters"  # the roster's title (says the order in a big fight)
        self.roster_lines: list = []  # the fighter each line of the roster is about (None: the header)
        self.roster_text = Text()

    # ------------------------------------------------------------------ settings
    def settings(self) -> dict:
        """This fight's settings: the sheets in it, sides and lethality overrides, scene tags, auto fighters."""
        env = ",".join(sorted(self.env)) if self.is_mounted else self.env_text
        return {
            "sheets": [os.path.abspath(c["_path"]) for c in self.chars],  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
            "sides": dict(self.sides),
            "lethal": dict(self.lethal),
            "env": env,
            "auto": sorted(self.auto),
            "delay": self.delay,
            "map": self.map_path,
            "zones": {s: list(r) for s, r in sorted(self.zones.items())},
            "scenario": self.scenario,
            "scenario_name": self.scenario_name,
            "objectives": copy.deepcopy(self.objectives),
            "waves": copy.deepcopy(self.waves) or None,
            "scenario_state": self.sc.to_json() if self.objectives is not None else None,
        }

    def save_settings(self) -> None:
        """Write fight.settings in the fight's folder when something in it changed (atomic, like R.save)."""
        if not self.creature_dir:
            return
        data = self.settings()
        if data == self.saved_settings:
            return
        folder = Path(self.creature_dir)
        folder.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        Path(tmp).replace(folder / SETTINGS)
        self.saved_settings = data

    # ------------------------------------------------------------------ layout
    def compose(self) -> ComposeResult:
        """The header, the sidebar (roster), the map and its strip, the turn panel, the details and the log."""
        yield Header()
        with Horizontal(id="main"):
            with VerticalScroll(id="side"):
                yield Roster(id="status")
            with Vertical(id="right"):
                yield MapView(id="map")
                yield StripLog(id="strip", wrap=True, markup=False, max_lines=2 * STRIP_KEEP)
                yield Static(id="stripnote")
                with Horizontal(id="work"):
                    with Vertical(id="turn"):
                        yield Selector("Target", "t", id="targets")
                        yield OptionList(id="actions")
                        yield Selector("Object", "o", id="pool")
                        yield Selector("Compel", "c", id="compel")
                        with Horizontal(id="controls"):
                            yield Button("Act x", id="act", variant="success")
                            yield Button("Dry run d", id="dry", variant="primary")
                    yield self.details_box()
        log = SelectableLog(id="log", wrap=True, markup=False)
        log.can_focus = False
        yield log
        yield Footer()

    @staticmethod
    def details_box() -> VerticalScroll:
        """The details pane, beside the turn panel under the map."""
        return VerticalScroll(Static(id="detail"), id="detailbox")

    def pick_tiles(self, *_: object) -> None:
        """The tileset: --tiles, else `light` on a light theme and `dark` otherwise.

        The tileset: --tiles, else `light` on a light theme and `dark` otherwise (again when the theme changes;
        the sides' colors are given out again from its palette).
        """
        if self.tiles:
            return
        ts = load_tileset("dark" if self.current_theme.dark else "light")
        if ts is not self.tileset:
            self.tileset = ts
            self.side_colors.clear()
            if _:  # the theme changed (the signal's callback), not the start
                self.refresh_map()

    def on_mount(self) -> None:
        """Lay the screen out, then the map picker or the fight's start."""
        self.title = "Brawl"
        self.pick_tiles()  # no argument: at the start
        if not self.tiles:
            self.theme_changed_signal.subscribe(self, self.pick_tiles)
        self.fit_map()  # the columns, the details' side and the log for the terminal (the map's window once it has one)
        if self.maps is not None:
            self.push_screen(MapPickScreen(self.maps, self.maps_folder), self.picked)
        else:
            self.start()

    def picked(self, path: str | None) -> None:
        """The map picker closed with `path` (None: the default arena): the fight starts on it."""
        self.use_map(path)
        self.start()

    def use_map(self, path: str | None) -> None:
        """The fight is on the map `path` (picked).

        The fight is on the map `path` (picked): map_path (None for the default arena, saved as null), the grid,
        the ground objects fitted to it, every fighter's recorded cell and `died_at` cleared (they are all placed
        fresh; logged once start() opens the log) and the deploy zones that don't fit it dropped.
        """
        default = path is None or os.path.abspath(path) == os.path.abspath(R.DEFAULT_MAP)  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
        self.map_path = None if default else os.path.abspath(path)  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
        self.grid = R.load_map(self.map_path)
        R.place_pool(self.grid, missing=False)
        R.clear_traps()  # the traps sprung or seen were another map's
        had = [(c, R.position(c)) for c in self.chars if R.position(c) is not None]
        for c, _ in had:
            unplace(c, self.chars)
        for c in self.chars:
            R.st(c).pop("died_at", None)  # the bodies were on another map
        if had:
            self.pending_log.append(
                f"On {self.grid['name']}: everyone is placed fresh ("
                + ", ".join(f"{c['name']} was at {R.fmt_cell(cell)}" for c, cell in had)
                + ")"
            )
        self.zones = {
            s: r for s, r in self.zones.items() if zone_problem(s, r, self.grid, self.chars, self.sides) is None
        }

    def drop_misfits(self) -> None:
        """Fighters whose recorded cell doesn't fit this map are taken off it and placed again.

        Fighters whose recorded cell doesn't fit this map (misfits()) are taken off it, logged, and placed again
        with the unplaced.
        """
        for c, cell, why in misfits(self.chars, self.grid):
            unplace(c, self.chars)
            self.log_line(
                f"{c['name']}'s cell {R.fmt_cell(cell)} doesn't fit {self.grid['name']} ({why}): placed again"
            )

    def start(self) -> None:
        """The fight's start, once the map is known.

        The fight's start, once the map is known: the log opened, initiative, the map pane, misfit cells
        dropped, then the placement screen (or auto-placement) and the first turn.
        """
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            self.log_file = self.log_path.open(  # the log stays open for the whole fight
                "a", encoding="utf-8", buffering=1
            )
            self.log_file.write(
                f"# Fight started {dt.datetime.now().astimezone():%Y-%m-%d %H:%M:%S}: "
                + ", ".join(c["name"] for c in self.chars)
                + (f" (scene: {self.env_text})" if self.env_text else "")
                + "\n"
            )
        for i, line in enumerate(self.intro):
            self.log_line(line, "" if i == 0 else "dim")
        for line in self.pending_log:
            self.log_line(line)
        self.pending_log = []
        self.log_line("Rolling initiative...")
        rows = []
        for c in self.chars:
            die, key = self.roll_initiative(c)
            rows.append((key, c["name"], die))
        rows.sort(reverse=True)
        self.order = [r[1] for r in rows]
        for key, name, die in rows:
            self.log_line(f"  {name}: {fmt_initiative(die, key)}")
        self.log_line("Order: " + " > ".join(self.order))
        view = self.query_one("#map", MapView)
        view.grid = self.grid
        view.window = Viewport.whole(self.grid)  # sized by fit_window() from the terminal
        view.describe, view.pick_fighter = self.describe_cell, self.map_target
        view.redraw, view.pick, view.clear, view.blurred = (
            self.refresh_map,
            self.map_pick,
            self.map_clear,
            self.map_blurred,
        )
        view.actor_cell, view.fighter_cells = self.actor_cell, self.fighter_cells
        self.fit_map()
        self.drop_misfits()
        self.refresh_status()  # the table and the map behind the placement screen, before the first turn
        unplaced = [n for n in self.order if R.needs_cell(self.by_name(n))]  # the dead keep no cell
        if unplaced and self.placement:
            self.placing = True
            self.push_screen(PlacementScreen(unplaced), lambda _: self.after_placement(unplaced))
        else:
            self.after_placement(unplaced)
        self.ready = True

    def after_placement(self, unplaced: list[str]) -> None:
        """The start, once the placement screen (if any) is closed.

        The start, once the placement screen (if any) is closed: whoever is still unplaced is auto-placed, the
        sheets are saved and the first turn begins.
        """
        self.placing = False
        auto = [self.place_fighter(self.by_name(n)) for n in unplaced if R.needs_cell(self.by_name(n))]
        if unplaced:
            R.sync_ranges(self.chars)
            R.save_all(self.chars)
            self.log_line(
                f"On {self.grid['name']}: "
                + ", ".join(
                    f"{n} at {R.fmt_cell(R.position(self.by_name(n)))}"
                    + (" (auto)" if n in auto and self.placement else "")
                    for n in unplaced
                )
            )
        if self.objectives is not None:
            self.sc.start(self.chars, self.sides)  # who each side has at the start (a resumed state keeps its own)
        self.begin_turn()

    def suggest_cell(self, c: dict) -> tuple:
        """Where auto-placement would put the unplaced `c` now (place_fighter() without keeping it)."""
        self.place_fighter(c)
        return tuple(R.st(c).pop("position"))

    def entry_cell(self, c: dict, free: Iterable[tuple[int, int]] | None) -> tuple | None:
        """Where a joiner's placement cursor starts.

        Where a joiner's placement cursor starts: the free cell nearest an `exit` feature (else the edge of the
        map), out of everyone's reach when there's such a cell.
        """
        if cell := self.zone_cell(c, free or ()):  # their side has a deploy zone: it starts there
            return cell
        exits = [x for x, cell in self.grid["cells"].items() if "exit" in cell["tags"]]
        others = [R.position(o) for o in self.chars if o is not c and R.on_grid(o)]
        w, h = self.grid["w"], self.grid["h"]

        def key(x: tuple[int, int]) -> tuple:
            near = min((R.cell_dist(x, e) for e in exits), default=None)
            edge = min(x[0], x[1], w - 1 - x[0], h - 1 - x[1])
            return (any(R.cell_dist(x, o) < APART_CELLS for o in others), edge if near is None else near, x[1], x[0])

        return min(free, key=key) if free else None

    def place_fighter(self, c: dict) -> str:
        """Put an unplaced fighter on the map.

        Someone their sheet says they are in reach of (a fight saved before the grid) puts them next to that one,
        keeping the other recorded distances as far as possible; otherwise they go to the half (west or east) where
        their side already stands, else the emptier one (west first), near its home column and the middle row, out of
        everyone's reach when there is room. Returns their name.
        """
        others = [o for o in self.chars if o is not c and R.on_grid(o)]
        w, h = self.grid["w"], self.grid["h"]
        free = [x for x in self.grid["cells"] if not R.place_problem(c, x, others, self.grid)]
        if cell := self.zone_cell(c, free):  # their side has a deploy zone with room left
            R.st(c)["position"] = list(cell)
            return c["name"]

        def miss(x: tuple[int, int]) -> int:  # recorded distances the cell would contradict
            return sum((R.get_range(c, o) == "apart") != (R.cell_dist(x, R.position(o)) >= APART_CELLS) for o in others)

        near = [o for o in others if R.get_range(c, o) != "apart"]
        if near:
            at = R.position(near[0])
            cell = min(free, key=lambda x: (miss(x), R.cell_dist(x, at), x[1], x[0]))
        else:
            west = [o for o in others if R.position(o)[0] < w / 2]
            east = [o for o in others if R.position(o)[0] >= w / 2]
            side = AI.side_of(c, self.sides)
            if side is not None and any(AI.side_of(o, self.sides) == side for o in west):
                half = "west"
            elif side is not None and any(AI.side_of(o, self.sides) == side for o in east):
                half = "east"
            else:
                half = "west" if len(west) <= len(east) else "east"
            col = 2 if half == "west" else w - 3
            cell = min(
                free,
                key=lambda x: (
                    miss(x),
                    (x[0] < w / 2) != (half == "west"),
                    abs(x[0] - col),
                    abs(x[1] - (h - 1) / 2),
                    x[1],
                    x[0],
                ),
            )
        R.st(c)["position"] = list(cell)
        return c["name"]

    def zone_cell(self, c: dict, free: Iterable[tuple[int, int]]) -> tuple | None:
        """The free cell of c's side's deploy zone nearest its centre.

        The free cell of c's side's deploy zone nearest its centre (so the side fills it outward from the
        middle, compactly); None without a zone or with the zone full.
        """
        side = AI.side_of(c, self.sides)
        rect = self.zones.get(side) if side is not None else None
        if rect is None:
            return None
        return nearest_zone_cell(rect, free)

    def roll_initiative(self, c: dict) -> tuple[int, tuple]:
        """Roll d10 + initiative for `c`; remembers the sort key (total, bonus, tiebreak) for later inserts."""
        die = self.rng.randint(1, 10)
        bonus = R.initiative_of(c)
        key = (die + bonus, bonus, self.rng.random())
        self.init_keys[c["name"]] = key
        return die, key

    # ------------------------------------------------------------------ helpers
    def by_name(self, name: str) -> dict:
        """The fighter named `name`."""
        return next(c for c in self.chars if c["name"] == name)

    @property
    def actor(self) -> dict:
        """The fighter whose turn it is."""
        return self.by_name(self.order[self.turn])

    @property
    def env(self) -> set:
        """The fight's scene tags, as a set."""
        return set(filter(None, (s.strip() for s in self.env_text.split(","))))

    def opponents(self) -> list[dict]:
        """Everyone in the fight but the actor."""
        return [c for c in self.chars if c is not self.actor]

    def selected_target(self) -> dict | None:
        """The selected target, or None (self or no target)."""
        if self.target_name in (None, SELF):
            return None
        return self.by_name(self.target_name)

    def selected_action(self) -> dict | None:
        """The selected action of the actor, or None."""
        if not self.action_id:
            return None
        return next((a for a in R.all_actions(self.actor) if a["id"] == self.action_id), None)

    def log_line(self, text: str, style: str = "") -> None:
        """Write a line to the log pane, the log file and the strip."""
        self.query_one("#log", RichLog).write(Text(text, style=style))
        if self.log_file:
            self.log_file.write(text + "\n")
        self.strip_add("summary" if style == SUMMARY_STYLE else "detail", Text(text, style=style))

    # ------------------------------------------------------------------ the log strip (expanded map)
    def strip_shows(self, kind: str) -> bool:
        """The strip shows lines of `kind` (summary or detail) in its mode."""
        return self.strip_mode == "all" or kind == "summary"

    def strip_add(self, kind: str, line: Text) -> None:
        """A log line into the strip's buffers and, when it shows its kind, into the strip.

        A log line into the strip's buffers (the last STRIP_KEEP of each kind) and, when the strip is shown and
        shows its kind, into the strip: kept at the bottom while following, else counted for the "↓ N new" note.
        """
        self.strip_seq += 1
        self.strip_buf[kind].append((self.strip_seq, line))
        if not self.strip_shows(kind):
            return
        strip = self.strip_widget()
        if strip is None or not strip.display:  # hidden: redraw_strip() fills it from the buffers when it shows
            return
        strip.write(line, scroll_end=self.strip_following)
        self.strip_texts.append(line.plain)
        del self.strip_texts[: -2 * STRIP_KEEP]
        if not self.strip_following:
            self.strip_new += 1
            self.strip_note()

    def strip_widget(self) -> StripLog | None:
        """The log strip of the fight screen, or None before it is composed."""
        found = self.screen_stack[0].query("#strip") if self.screen_stack else None
        return found.first() if found else None

    def strip_lines(self) -> list:
        """The lines the strip shows in its mode, oldest first (from the buffers)."""
        kinds = ("summary", "detail") if self.strip_mode == "all" else ("summary",)
        return [t for _, t in sorted((e for k in kinds for e in self.strip_buf[k]), key=lambda e: e[0])]

    def redraw_strip(self) -> None:
        """The strip written again from the buffers (a switch of mode or size), at the bottom, following."""
        strip = self.strip_widget()
        if strip is None:
            return
        strip.clear()
        lines = self.strip_lines()
        for line in lines:
            strip.write(line, scroll_end=False)
        self.strip_texts = [t.plain for t in lines]
        self.strip_following, self.strip_new = True, 0
        strip.scroll_end(animate=False, immediate=False)
        self.strip_note()

    def strip_scrolled(self) -> None:
        """The strip moved: at the bottom it follows again (the note goes), above it holds."""
        strip = self.strip_widget()
        if strip is None:
            return
        following = strip.at_bottom()
        if following != self.strip_following:
            self.strip_following = following
            if following:
                self.strip_new = 0
            self.strip_note()

    def strip_rows(self) -> int:
        """Rows the strip takes under the expanded map (0: not shown)."""
        return STRIP_SIZES[self.strip_size] if self.expanded else 0

    def strip_note(self) -> None:
        """The "↓ N new" line under the strip while it holds with new lines below.

        The "↓ N new" line under the strip while it holds with new lines below; its row comes out of the
        strip's own, so the map keeps its size.
        """
        if not self.panes_up():
            return
        note = self.query_one("#stripnote", Static)
        rows = self.strip_rows()
        on = bool(rows and self.strip_new and not self.strip_following)
        note.update(f"↓ {self.strip_new} new" if on else "")
        note.display = on
        strip = self.strip_widget()
        strip.display = bool(rows)
        if rows:
            strip.styles.height = max(1, rows - on)

    def fit_strip(self) -> None:
        """The strip shown under the expanded map at its size (b), hidden otherwise."""
        if self.panes_up():
            self.strip_note()

    def action_strip_size(self) -> None:
        """b: the expanded map's log strip, 4 lines -> 8 lines -> hidden."""
        self.strip_size = (self.strip_size + 1) % len(STRIP_SIZES)
        rows = STRIP_SIZES[self.strip_size]
        self.notify(f"Log strip: {rows} lines" if rows else "Log strip hidden")
        self.fit_strip()
        if self.expanded:
            if self.fit_window():
                self.refresh_map()
            self.call_after_refresh(self.redraw_strip)

    def action_strip_mode(self) -> None:
        """B: the strip shows the narrator's lines, or the whole log."""
        self.strip_mode = "all" if self.strip_mode == "summary" else "summary"
        self.notify("Log strip: " + ("the whole log" if self.strip_mode == "all" else "the narrator's lines"))
        self.redraw_strip()

    def on_unmount(self) -> None:
        """The app closes: the log file is closed."""
        if self.log_file:
            self.log_file.close()
            self.log_file = None

    def chosen_object(self) -> dict | None:
        """Object for a pick-up action: the highlighted pool entry.

        Object for a pick-up action: the highlighted pool entry (the same dict, so resolve() takes it off the
        ground).
        """
        a = self.selected_action()
        if not a or not a.get("picks_up"):
            return None
        v = self.query_one("#pool", Selector).value
        return R.POOL[int(v[1:])] if v else None

    def in_reach(self, o: dict) -> bool:
        """The object lies on or next to the cell the actor will pick it up from.

        The object lies on or next to the cell the actor will pick it up from (the destination, else where they
        stand); objects without a cell, or an actor without one, count as in reach.
        """
        a = self.selected_action()
        p = self.to_for(a) or R.position(self.actor)
        at = o.get("at")
        return at is None or p is None or R.cell_dist(p, at) <= 1

    def rebuild_pool(self) -> None:
        """The objects selector again: the ground objects in the actor's reach, dimmed when they can't handle them."""
        sel = self.query_one("#pool", Selector)
        a = self.selected_action()
        near = [
            (
                f"p{i}",
                Text(
                    obj_label(o) + (f" @{R.fmt_cell(o['at'])}" if o.get("at") else ""),
                    style="dim" if R.obj_unmet(self.actor, o) else "",
                ),
            )
            for i, o in enumerate(R.POOL)
            if self.in_reach(o)
        ]
        sel.set_items(near, sel.value)
        sel.display = bool(a and a.get("picks_up"))
        self.update_subtitle()

    def update_subtitle(self) -> None:
        """The ground objects, plus the auto-play delay while the AI plays anyone."""
        text = "On the ground: " + (", ".join(o["name"] for o in R.POOL) or "nothing")
        if self.objectives is not None:  # "Round 3 · survive to round 8"
            hint = OB.hint(self.objectives, self.chars, self.sides, self.sc)
            text = f"Round {self.round_no}" + (f" · {hint}" if hint else "") + "  |  " + text
        if self.scenario:
            text = f"Scenario: {self.scenario_name or Path(self.scenario).stem}  |  " + text
        if self.auto:
            text += f"  |  AI delay {self.delay:g} s"
        if self.with_positions:
            text += "  |  with positions"
        if self.overlays:
            text += "  |  " + " + ".join(self.overlays)
        if self.motion_said and not self.motion:
            text += "  |  motion off"
        self.sub_title = text

    def needs_compel_target(self, a: dict | None) -> bool:
        """The action `a` compels a target the user picks (`choose`)."""
        spec = R.compel_spec(a) if a else None
        return bool(spec and spec["target"] == "choose")

    def compel_candidates(self) -> list[dict]:
        """Who the defender can be compelled to go after: anyone alive but the defender (the actor last)."""
        t = self.selected_target()
        return [c for c in [*self.opponents(), self.actor] if c is not t and not R.dead(c)]

    def chosen_compel_target(self) -> dict | None:
        """The compel target picked for the selected action, or None."""
        if not self.needs_compel_target(self.selected_action()):
            return None
        return next((c for c in self.compel_candidates() if c["name"] == self.compel_name), None)

    def rebuild_compel(self) -> None:
        """The compel selector again: who the selected action may compel."""
        sel = self.query_one("#compel", Selector)
        sel.changed = self.set_compel
        cands = self.compel_candidates()
        names = [c["name"] for c in cands]
        if self.compel_name not in names:
            self.compel_name = names[0] if names else None
        sel.set_items(
            [(c["name"], Text(c["name"] + (" (you)" if c is self.actor else out_label(c)))) for c in cands],
            self.compel_name,
        )
        sel.display = self.needs_compel_target(self.selected_action())

    def set_compel(self, name: str | None) -> None:
        """The compel selector changed: `name` is the compel target."""
        self.compel_name = name

    def check(self, a: dict, *, real: bool) -> str | None:
        """Legality reason (None = ok) for action `a` against the current selection."""
        obj = self.chosen_object() if real else {"name": "object", "tags": []}
        if a.get("picks_up") and real and not obj:
            return "needs an object: pick one from the ground (o), or add one with n"
        t = None if is_self(a) else self.selected_target()
        if not is_self(a) and t is None:
            return "needs a defender: select a target"
        ct = self.chosen_compel_target() if real else None
        if real and self.needs_compel_target(a) and ct is None:
            return "needs a compel target: pick who they must go after (c)"
        return R.why_not(
            a,
            self.actor,
            t,
            self.env,
            obj,
            self.chars,
            ct,
            to=self.to_for(a),
            then=self.then_for(a),
            sides=self.sides,
            grid=self.grid,
        )

    # ------------------------------------------------------------------ the map: destination and away cell
    def to_for(self, a: dict | None) -> tuple | None:  # noqa: ARG002  then_for()'s signature; tests pass the action
        """The `to` for why_not()/resolve().

        The `to` for why_not()/resolve(): the destination, unless it is where the actor stands (stay; for a
        movement action, the engine's default destination).
        """
        if self.dest is None or self.over or not self.order or self.dest == R.position(self.actor):
            return None
        return self.dest

    def then_for(self, a: dict | None) -> tuple | None:
        """The `then` for why_not()/resolve().

        The `then` for why_not()/resolve(): the second destination, for an action that splits (one that carries
        the whole move goes without it).
        """
        if self.then is None or self.over or not self.order or a is None or not R.splits(a):
            return None
        return self.then

    def then_cells(self) -> set:
        """The cells the selected action accepts as its second destination.

        The cells the selected action accepts as its second destination (R.then_reach(): what may be asked before
        the roll, not what will be open after it).
        """
        a = self.selected_action()
        if self.over or not a or not R.on_grid(self.actor) or not R.splits(a):
            return set()
        t = None if is_self(a) else self.selected_target()
        return R.then_reach(a, self.actor, t, self.to_for(a), self.chars, sides=self.sides, grid=self.grid)

    def action_cell(self, a: dict | None) -> tuple | None:
        """Where the action is made from: the destination, else where the actor stands."""
        return self.to_for(a) or R.position(self.actor)

    def then_now(self, a: dict) -> tuple:
        """The move after `a` as the scene stands, on copies with the actor on the action cell.

        The move after `a` as the scene stands, on copies with the actor on the action cell: (the copies, the
        actor's copy, the speed left, why the move isn't open now (R.then_block(), None when it is)).
        """
        to = self.to_for(a)
        left, caught, moved = R.then_budget(self.actor, to, self.chars, self.grid, self.sides)
        copies = R.fork(self.chars)
        me = next(c for c in copies if c["name"] == self.actor["name"])
        if to is not None:
            R.move_to(me, to, copies)
        why = R.then_block(me, self.then, copies, self.grid, self.sides, budget=left, caught=caught, moved=moved)
        return copies, me, left, why

    def shade_cells(self) -> set:
        """Where the map cursor may go.

        Where the map cursor may go: the away cells while picking one (w), the second destination's cells while
        picking it (W), a movement action's own reach (dash: twice the speed; disengage: free of the starting zone
        of control), else the free move's reach.
        """
        if self.over or not self.order or not self.turn_no or not R.on_grid(self.actor):
            return set()
        if self.away_mode:
            return set(self.away_cells())
        if self.then_mode:
            return self.then_cells()
        a = self.selected_action()
        if a and a.get("move"):
            return set(R.move_cells(a, self.actor, self.chars, self.grid, self.sides))
        if a and a.get("drag"):  # a drag: where the actor can haul the clinched defender to
            t = self.selected_target()
            if t is not None and R.on_grid(t):
                return set(R.drag_paths(self.actor, t, self.chars, self.grid, a["drag"]))
        return set(R.reachable(self.actor, self.chars, self.grid, self.sides))

    def away_cells(self) -> list:
        """The cells the selected slipping-away action can end on.

        The cells the selected slipping-away action can end on (or a throw can land the defender on), seen from
        the destination (on copies).
        """
        a, t = self.selected_action(), self.selected_target()
        if (
            self.over
            or not a
            or not (R.slipping(a) or R.landing_action(a))
            or t is None
            or not R.on_grid(t)
            or not R.on_grid(self.actor)
        ):
            return []
        copies = R.fork(self.chars)
        by = {c["name"]: c for c in copies}
        me = by[self.actor["name"]]
        if (to := self.to_for(a)) is not None:
            R.move_to(me, to, copies)
        if R.landing_action(a):
            return R.land_cells(me, by[t["name"]], copies, self.grid)
        return R.slip_cells(me, by[t["name"]], copies, self.grid, self.sides)

    def fit_dest(self) -> bool:
        """Drop a destination the selection can't reach any more (and an away cell that's no longer one).

        True when the destination changed (the actions' legality with it).
        """
        changed = False
        if self.dest is not None and self.dest not in self.shade_cells_for_dest():
            self.dest, changed = None, True
        if self.away is not None and self.away not in self.away_cells():
            self.away = None
        if self.away_mode and not self.away_cells():
            self.away_mode = False
        if self.then is not None and self.then not in self.then_cells():
            self.then = None
        if self.then_mode and not self.then_cells():
            self.then_mode = False
        return changed

    def shade_cells_for_dest(self) -> set:
        """The free move's reach, whatever is being picked (the away cell or the second destination)."""
        mode, self.away_mode = self.away_mode, False
        then_mode, self.then_mode = self.then_mode, False
        try:
            return self.shade_cells()
        finally:
            self.away_mode, self.then_mode = mode, then_mode

    def map_view(self) -> MapView | None:
        """The map pane, or None when the panes are not up."""
        return self.query_one("#map", MapView) if self.panes_up() else None

    def refresh_map(self, scene: list | None = None, note: str = "") -> None:
        """Draw the map pane: the fight, or `scene` (a dry run's copies) with `note` under it."""
        view = self.map_view()
        if view is None:
            return
        chars = self.chars if scene is None else scene
        actor = None
        if not self.over and self.order and self.turn_no:
            actor = next((c for c in chars if c["name"] == self.order[self.turn]), None)
        shown = view.frame_now if view.playing and scene is None else None  # a turn being animated
        if shown is not None:
            scene = chars  # no selection, preview or shading while it plays: the turn is over
        self._map_home(view, actor, scene)
        win = view.window
        frame = view.frame  # the pane's fixed window: the map, 2 legend lines and the off-screen line, always
        overview = view.overview and self.focused is view
        hint = Text("overview: arrows move the window, Enter or a click goes there, z or Esc back", style="dim")
        if overview:
            text = self._map_overview(view, chars, actor, win)
            if frame is None:
                text.append("\n")
                text.append_text(hint)
        else:
            text = self._map_grid(view, chars, actor, win, scene=scene, shown=shown)
        if frame is not None:
            px, py = (0, 0) if overview else view.pad
            text = framed(text, px, py, frame[1])
        width = 2 * frame[0] if frame else max(2 * (win.cols if win else self.grid["w"]), 24)
        self._map_legend(text, chars, actor, width, frame)
        self._map_offscreen(text, view, chars, actor, win=win, frame=frame, overview=overview, hint=hint, width=width)
        view.update(text)
        view.border_title = self.grid["name"]  # the frame's title: the map's name (m shows and hides it)
        view.border_subtitle = self._map_subtitle(view, actor, win, note)

    def _map_home(self, view: MapView, actor: dict | None, scene: list | None) -> None:
        """refresh_map(): the shaded cells, the cell the map's cursor comes home to, and the cursor."""
        view.shade = set() if scene is not None else self.shade_cells()
        view.home = self.away if self.away_mode else self.dest or (R.position(actor) if actor else None)
        if self.away_mode and view.home is None and view.shade:
            view.home = self.away_cells()[0]
        if self.then_mode and actor is not None:
            view.home = self.then or self.action_cell(self.selected_action())
        if self.focused is view and view.cursor not in view.shade:
            view.cursor = view.home if view.home in view.shade else None

    def _map_overview(self, view: MapView, chars: list, actor: dict | None, win: Viewport | None) -> Text:
        """refresh_map(): the overview of the whole map (its scale kept on the view)."""
        cols, rows = view.budget or (2 * self.grid["w"], self.grid["h"])
        text, view.ov_scale = overview_text(
            self.grid,
            chars,
            sides=self.sides,
            colors=self.side_colors,
            actor=actor,
            window=win,
            cursor=view.ov_cursor,
            cols=cols,
            rows=rows,
            tileset=self.tileset,
        )
        return text

    def _map_grid(
        self,
        view: MapView,
        chars: list,
        actor: dict | None,
        win: Viewport | None,
        *,
        scene: list | None,
        shown: Frame | None,
    ) -> Text:
        """refresh_map(): the map's window, cell by cell, with its ruler."""
        text = map_text(
            self.grid,
            chars,
            sides=self.sides,
            colors=self.side_colors,
            actor=actor,
            auto=self.auto,
            shade=view.shade,
            cursor=view.cursor if self.focused is view else None,
            dest=None if scene is not None else self.dest,
            away=None if scene is not None else self.away,
            objects=R.POOL,
            window=win,
            tileset=self.tileset,
            overlay=self.map_overlay(actor, chars),
            marks=None if scene is not None else self.map_marks(),
            frame=shown,
            callouts=place_callouts(view.shown_callouts(), self.grid, win)
            if scene is None or shown is not None
            else None,
        )
        if view.ruler != (0, 0) and win is not None:
            text = ruled(text, win)
        return text

    def _map_legend(self, text: Text, chars: list, actor: dict | None, width: int, frame: tuple | None) -> None:
        """refresh_map(): the legend after the map."""
        if frame is None or LEGEND_LINES:  # the legend after the map: the map gives the sides' colors out first
            text.append("\n")
            legend = legend_text(
                self.grid,
                chars,
                self.sides,
                self.side_colors,
                width,
                objects=R.POOL,
                max_lines=LEGEND_LINES if frame else None,
                tileset=self.tileset,
                overlays=self.overlays if actor is not None else (),
            )
            if frame is not None:  # exactly LEGEND_LINES lines
                legend.append("\n" * (LEGEND_LINES - 1 - legend.plain.count("\n")))
            text.append_text(legend)

    def _map_offscreen(
        self,
        text: Text,
        view: MapView,
        chars: list,
        actor: dict | None,
        *,
        win: Viewport | None,
        frame: tuple | None,
        overview: bool,
        hint: Text,
        width: int,
    ) -> None:
        """refresh_map(): the off-screen line (or the overview's hint) under the legend."""
        counts = None if view.overview else offscreen(win, chars, self.sides, actor)
        if frame is not None:  # the off-screen line, blank when everyone is in the window; the overview's hint
            text.append("\n")
            if overview:
                hint.truncate(width, overflow="ellipsis")
                text.append_text(hint)
            elif counts:
                text.append_text(offscreen_text(counts, self.side_colors, width))
        elif counts:
            text.append("\n")
            text.append_text(offscreen_text(counts, self.side_colors))

    def _map_subtitle(self, view: MapView, actor: dict | None, win: Viewport | None, note: str) -> str:
        """refresh_map(): the line under the map: the overview's scale, the note, the cursor's cell, the move."""
        if view.overview and self.focused is view:
            s = view.ov_scale
            sub = f"overview, 1 character = {getattr(s, 'cw', s)}x{getattr(s, 'ch', 2 * s)} cells" + (
                " (braille)" if getattr(s, "mode", "half") == "braille" else ""
            )
        elif note:
            sub = note
        elif self.focused is view and view.cursor is not None:
            sub = ("slip away to " if self.away_mode else "then to " if self.then_mode else "go to ") + R.fmt_cell(
                view.cursor
            )
            if what := self.describe_cell(view.cursor, short=True):
                sub += f" · {what}"
        elif self.dest is not None:
            sub = f"to {R.fmt_cell(self.dest)}" + (f", then {R.fmt_cell(self.then)}" if self.then else "")
        elif self.then is not None:
            sub = f"then {R.fmt_cell(self.then)}"
        else:
            sub = ""
        if actor is not None and win is not None and R.on_grid(actor) and not win.contains(R.position(actor)):
            sub = f"{actor['name']} off screen (c)" + (f" · {sub}" if sub else "")
        return sub

    def describe_cell(self, cell: tuple[int, int], *, short: bool = False) -> str | None:
        """What a cell of the map is, for the hover tooltip and the cursor's line.

        What a cell of the map is, for the hover tooltip (and, `short`, the cursor's line under the map): the
        feature as the fight sees it (an unrevealed trap is floor) with its cost and what it does, who stands or lies
        there, and the objects on it.
        """
        e = R.shown_entry(self.grid, cell)
        if e is None:
            return None
        bits = []
        floor = e["name"] == self.grid.get("floor")
        if not floor or not short:
            name = e["name"] + terrain_mark(e)
            if e["blocks"] and not e.get("cross"):
                name += " (blocks)"
            effects = [f"{eff['when']}: {risk_text(eff)}" for _, eff in R.live_effects(self.grid, cell, known=True)]
            bits.append(name + (f" — {'; '.join(effects)}" if effects and not short else ""))
        for c in self.chars:
            if R.position(c) == tuple(cell):
                bits.append(c["name"] + out_label(c) + f" ({self.side_label(c)})")
            elif R.dead(c) and R.st(c).get("died_at") and tuple(R.st(c)["died_at"]) == tuple(cell):
                bits.append(f"{c['name']}'s body")
        objs = [o["name"] for o in R.POOL if o.get("at") and tuple(o["at"]) == tuple(cell)]
        if objs:
            bits.append("on the ground: " + ", ".join(objs))
        return (" · " if short else "\n").join(bits) or None

    def map_overlay(self, actor: dict | None, chars: list) -> Callable[[tuple[int, int]], Look | None] | None:
        """The map's overlay hook for the active overlays (O).

        The map's overlay hook for the active overlays (O): the threat tint of the actor's enemies
        (ai.threat_cells(), kept while the situation doesn't change: everyone's cell, whether they can act and move,
        the sides) and the dimming of what the actor can't see (mapview.seen_cells(), kept per actor cell). None
        when no overlay is on or nobody's turn.
        """
        if not self.overlays or actor is None or not R.on_grid(actor):
            return None
        threat = seen = None
        if "threat" in self.overlays:
            key = (
                id(self.grid),
                actor["name"],
                tuple(sorted(self.sides.items())) if self.sides else (),
                tuple(
                    (c["name"], R.position(c), R.can_act(c), R.move_block(c), R.speed(c)) for c in chars if R.on_grid(c)
                ),
            )
            if self.threat_memo is None or self.threat_memo[0] != key:
                self.threat_memo = (key, AI.threat_cells(actor, chars, self.grid, self.sides))
            threat = self.threat_memo[1]
        if "sight" in self.overlays:
            k = (id(self.grid), R.position(actor))
            if k not in self.sight_memo:
                if len(self.sight_memo) > SIGHT_MEMO:
                    self.sight_memo.clear()
                self.sight_memo[k] = {}
            seen = seen_cells(R.position(actor), self.grid, self.sight_memo[k])
        return overlay_for(self.overlays, threat, seen)

    def map_marks(self) -> dict:
        """What the map previews of the turn as selected (mapview.preview_marks()).

        What the map previews of the turn as selected (mapview.preview_marks()): the path to the destination (the
        free move's, a movement action's or a drag's, the way the engine walks it), the line to
        the target of an action used from 2+ cells away (not a move or a closing step, which go there), stopping at
        what blocks sight, and a push's arrow on the cells it drives the defender over (on the cell beyond them
        when it can't move them: into the wall).
        """
        if self.over or not self.order or not self.turn_no or not R.on_grid(self.actor):
            return {}
        actor, a, t = self.actor, self.selected_action(), self.selected_target()
        start = R.position(actor)
        t_ok = t is not None and t is not actor and R.on_grid(t)
        path: list = []
        if self.dest is not None and self.dest != start:
            if a and a.get("drag"):
                if t_ok:
                    path = R.path_to(R.drag_paths(actor, t, self.chars, self.grid, a["drag"]), self.dest)
            else:  # the way the move will take (R.move_way(): the straightest of the cheapest)
                path = R.move_way(a, actor, self.dest, self.chars, self.grid, sides=self.sides)
        line: list = []
        arrow = None
        if a and t_ok and not is_self(a) and not a.get("move") and not a.get("drag"):
            end = self.to_for(a) or start
            tp = R.position(t)
            if not R.closing(a) and R.cell_dist(end, tp) >= APART_CELLS:
                line = sight_line(end, tp, self.grid)
            if a.get("push") and end != tp:
                others = [c for c in self.chars if c is not actor] if end != start else self.chars
                cells = push_cells(end, t, others, self.grid, a["push"])
                d = R.snap(tp[0] - end[0], tp[1] - end[1])
                if not cells and not R.fixed(t) and (tp[0] + d[0], tp[1] + d[1]) in self.grid["cells"]:
                    cells = [(tp[0] + d[0], tp[1] + d[1])]
                arrow = (cells, d) if cells else None
        then_path: list = []
        if a and (then := self.then_for(a)) is not None and then != self.action_cell(a):
            copies, me, left, _ = self.then_now(a)  # the way after the action, from the action cell
            then_path = R.move_path(me, then, copies, self.grid, self.sides, budget=left) or []
        return preview_marks(path, line, arrow, then=then_path)

    def action_overlay_cycle(self) -> None:
        """`O`: the map's overlays, in turn: none, threat, sight, threat and sight (the sub-title says which)."""
        self.overlays = OVERLAYS[(OVERLAYS.index(self.overlays) + 1) % len(OVERLAYS)]
        self.notify("Map overlays: " + (" + ".join(self.overlays) or "off"))
        self.update_subtitle()
        if self.panes_up():
            self.fit_window()
            self.refresh_map()

    def action_rulers(self) -> None:
        """`R`: coordinate rulers on the map's top and left edges, or not (shown only when the pane has room)."""
        self.rulers = not self.rulers
        view = self.map_view()
        roomy = view is None or self.ruler_room()
        self.notify(
            "Rulers "
            + ("on" if self.rulers else "off")
            + ("" if roomy or not self.rulers else " (the map pane has no room for them now)")
        )
        if view is not None:
            self.fit_window()
            self.refresh_map()

    def ruler_room(self) -> bool:
        """The map pane has room for the rulers: the big map, or the pane at a window bigger than the smallest."""
        cols, rows = self.window_size()
        return self.expanded or (cols >= RULER_MIN[0] and rows >= RULER_MIN[1])

    def map_pick(self, cell: tuple[int, int]) -> None:
        """Enter or a click on the map: the cell becomes the destination (or the away cell with w)."""
        if self.over or not self.panes_up():
            return None
        if self.away_mode:
            self.away, self.away_mode = tuple(cell), False
            self.refresh_map()
            return self.update_detail()
        if self.then_mode:
            a = self.selected_action()
            self.then = None if tuple(cell) == self.action_cell(a) else tuple(cell)
            self.then_mode = False
            self.rebuild_actions()
            if self.expanded:
                self.set_expanded(on=False)
            return None
        self.dest = None if tuple(cell) == R.position(self.actor) else tuple(cell)
        self.away = None
        self.rebuild_actions()  # every action judged from there
        if self.expanded:  # picked on the big map: back to the panes, the window showing the destination
            self.set_expanded(on=False)
        return None

    def map_clear(self) -> None:
        """Esc on the map: stay (or let the engine pick where to slip away to)."""
        if self.over or not self.panes_up():
            return
        view = self.map_view()
        if self.away_mode:
            self.away_mode, self.away = False, None
        elif self.then_mode:
            self.then_mode, self.then = False, None
        else:
            self.dest, self.away = None, None
        view.cursor = R.position(self.actor)
        self.rebuild_actions()
        if self.expanded:
            self.set_expanded(on=False)

    def map_blurred(self) -> None:
        """The map lost the focus: picking the away cell or the second destination ends."""
        if self.away_mode:  # leaving the map ends picking the away cell
            self.away_mode = False
        self.then_mode = False  # ... and the second destination

    def pane_shown(self) -> bool:
        """The map pane is shown in the normal layout: the user's m, else from NARROW columns and MAP_MIN_ROWS rows."""
        if self.map_shown is not None:
            return self.map_shown
        return self.size.width >= NARROW and self.size.height >= MAP_MIN_ROWS

    def layout(self) -> dict:
        """The screen's sizes for the terminal (columns and rows).

        The screen's sizes for the terminal (columns and rows): the sidebar's (the roster's) width, the log's
        height, the map pane's and the work row's (turn panel and details) heights, the turn panel's width and the
        map window (cells). Shares are of the space between header and footer.
        """
        w, h = self.size
        body = max(1, h - 2)
        log = max(LOG_MIN, min(LOG_MAX, int(LOG_SHARE * body + 0.5)))
        main = max(1, body - log)
        side = max(SIDE_MIN, min(SIDE_MAX, int(SIDE_SHARE * w + 0.5)))
        right = max(1, w - side)
        if self.pane_shown():
            work = max(WORK_MIN, int(WORK_SHARE * main + 0.5))
            map_h = max(MAP_MIN[1] + 3 + LEGEND_LINES, main - work)  # the map, shown, keeps its smallest window
            work = max(0, main - map_h)
            need = self.grid["h"] + 3 + LEGEND_LINES + int(bool(self.rulers))  # the border, the off-screen line
            if need < map_h:  # a map shorter than the pane: the pane fits it and the work row takes the rows left
                work += map_h - need
                map_h = need
        else:
            work, map_h = main, 0
        turn = max(TURN_MIN, min(TURN_MAX, int(TURN_SHARE * right + 0.5)))
        stacked = right - turn < DETAIL_MIN_W
        cols = max(MAP_MIN[0], (right - 4) // 2)  # the padding and the border
        rows = max(MAP_MIN[1], map_h - 2 - LEGEND_LINES - 1)  # the border, the legend, the off-screen line
        return {
            "side": side,
            "log": log,
            "work": work,
            "map": map_h,
            "turn": turn,
            "window": (cols, rows),
            "main": main,
            "stacked": stacked,
        }

    def window_size(self) -> tuple[int, int]:
        """The map pane's window (cols, rows of cells): as many as the pane's content holds."""
        return self.layout()["window"]

    def fit_map(self) -> None:
        """Lay the screen out for the terminal (layout()).

        Lay the screen out for the terminal (layout()): the map pane shown unless the terminal is narrow and the
        user hasn't asked for it (m) (the big map, M, takes everything), the roster's width, the turn panel's, the
        map's height (the work row under it takes the rest), the map's window fitted, the log's height.
        """
        if not self.panes_up():
            return
        view = self.query_one("#map", MapView)
        was = view.display
        view.display = self.expanded or self.pane_shown()
        sizes = self.layout()
        self.query_one("#side").styles.width = sizes["side"]
        work, turn, box = self.query_one("#work"), self.query_one("#turn"), self.query("#detailbox")
        stacked = sizes["stacked"]  # a narrow right column: the details under the turn panel, not beside it
        work.styles.layout = "vertical" if stacked else "horizontal"
        turn.styles.width = "1fr" if stacked else sizes["turn"]
        turn.styles.height = "1fr"
        if box:
            box.first().styles.height = f"{int(100 * DETAIL_STACKED)}%" if stacked else "1fr"
        view.styles.height = "1fr" if self.expanded else sizes["map"]
        self.fit_log()
        self.fit_strip()
        if self.fit_window() or (view.display and not was):
            self.refresh_map()
        self.refresh_roster_text()

    def fit_log(self) -> None:
        """The log's height (layout()), the roster's cap and the details' height in the sidebar."""
        if not self.size.height or not self.panes_up():
            return
        self.query_one("#log").styles.height = self.layout()["log"]

    def fit_window(self) -> bool:
        """The map's window: in the pane, or the whole screen with M.

        The map's window: in the pane, the fixed cols x rows of window_size() (a map smaller than that drawn whole,
        centred in the frame through `pad`; the overview gets the frame's characters); the whole screen with M (the
        full legend and the off-screen line come out of its rows). True when the window changed.
        """
        view = self.map_view()
        if view is None or view.grid is None or view.window is None or not self.size.width:
            return False
        w, h = self.size.width, self.size.height
        before = (view.window.key(), view.frame, view.pad, view.ruler)
        rw = int(self.rulers and self.ruler_room())  # the rulers take a cell column (2 characters) and a line
        view.ruler = (2 * rw, rw)
        if self.expanded:
            cols, rows = max(1, (w - 4) // 2), max(1, h - 4 - self.strip_rows())  # header, footer, border, strip
            width = max(2 * min(cols, self.grid["w"]), 24)
            lines = legend_text(
                self.grid,
                self.chars,
                self.sides,
                dict(self.side_colors),
                width,
                objects=R.POOL,
                tileset=self.tileset,
                overlays=self.overlays,
            ).plain
            spare = lines.count("\n") + 1 + 1  # the legend, and a line for the fighters off screen
            view.window.fit(self.grid, max(1, cols - rw), max(1, rows - spare - rw))
            view.budget = (2 * cols, max(1, rows - 1 - (lines.count("\n") + 1)))  # the overview's hint, the legend
            view.frame, view.pad = None, (0, 0)
        else:
            cols, rows = self.window_size()
            view.window.fit(self.grid, cols - rw, rows - rw)
            view.budget = (2 * cols, rows)
            view.frame = (cols, rows)
            view.pad = (cols - view.window.cols - rw, (rows - view.window.rows - rw) // 2)
        return (view.window.key(), view.frame, view.pad, view.ruler) != before

    def actor_cell(self) -> tuple | None:
        """Where the map's c recentres: the actor (nobody's turn yet: None)."""
        if self.over or not self.order or not self.turn_no:
            return None
        return R.position(self.actor)

    def fighter_cells(self) -> list:
        """The cells [ and ] go through: everyone on the map, in initiative order."""
        return [R.position(self.by_name(n)) for n in self.order if R.on_grid(self.by_name(n))]

    def on_resize(self, _ev: events.Resize) -> None:
        """The terminal was resized: the screen is laid out again once App has the new size."""
        # this handler runs before App's own, which records the new size: lay out once it has
        self.call_later(self.fit_resized)

    def fit_resized(self) -> None:
        """The layout for the terminal's new size: columns, details, map window, the table's cap, the log."""
        self.fit_map()

    def set_expanded(self, *, on: bool) -> None:
        """`M`: the map takes the whole screen, or comes back to its pane.

        M: the map takes the whole screen (the panes, controls, log and table hidden; the map focused), or comes
        back to its pane. The window is fitted again, around the cursor going in and the destination coming out.
        """
        view = self.map_view()
        if view is None or self.expanded == on:
            return
        self.expanded = on
        self.screen_stack[0].set_class(on, "-expanded")
        self.fit_map()
        self.fit_window()
        if on:
            view.focus()
            self.call_after_refresh(self.redraw_strip)  # the strip comes in at the bottom of the newest lines
            cell = view.cursor or self.dest or self.actor_cell()
            if cell is not None:
                view.window.centre_on(cell)
        else:
            view.overview = False
            if (cell := self.dest or view.cursor or self.actor_cell()) is not None:
                view.reveal(cell)
            if not view.display and self.focused is view:
                self.query_one("#actions", OptionList).focus()
        self.refresh_map()

    def action_expand(self) -> None:
        """M: the big map in, or back out unchanged."""
        if self.panes_up():
            self.set_expanded(on=not self.expanded)

    def action_status_order(self) -> None:
        """v: the next order for a big fight's status table (distance, initiative, side)."""
        self.status_mode = STATUS_ORDERS[(STATUS_ORDERS.index(self.status_mode) + 1) % len(STATUS_ORDERS)]
        if len(self.order) <= BIG_FIGHT:
            self.notify(f"Fighters ordered by {self.status_mode} once more than {BIG_FIGHT} are in the fight")
        self.refresh_status()

    def action_map(self) -> None:
        """m: show and focus the map; on the focused map, hide it (the big map: back and hidden)."""
        view = self.map_view()
        if view is None:
            return
        if self.expanded:
            self.set_expanded(on=False)
            self.show_map(on=False)
            self.query_one("#actions", OptionList).focus()
            return
        if not view.display:
            self.show_map(on=True)
            view.focus()
        elif self.focused is view:
            self.show_map(on=False)
            self.query_one("#actions", OptionList).focus()
        else:
            view.focus()

    def show_map(self, *, on: bool) -> None:
        """m: the map pane shown or hidden; the layout follows (the details fold or come back under it)."""
        self.map_shown = on
        self.fit_map()

    def action_where_away(self) -> None:
        """w: pick on the map where the selected slipping-away action ends."""
        if self.over or not self.panes_up():
            return None
        a = self.selected_action()
        if not a or not (R.slipping(a) or R.landing_action(a)):
            return self.notify("w: only for an action that slips out of reach or throws", severity="warning")
        cells = self.away_cells()
        if not cells:
            return self.notify(f"{a['name']}: nowhere to slip away to from there", severity="warning")
        view = self.map_view()
        self.away_mode = True
        self.show_map(on=True)
        view.cursor = self.away if self.away in cells else cells[0]
        if self.focused is view:
            self.refresh_map()
        else:
            view.focus()
        return None

    def action_where_then(self) -> None:
        """W: pick on the map where the actor moves after the selected action (the shade: R.then_reach())."""
        if self.over or not self.panes_up():
            return None
        a = self.selected_action()
        if not a:
            return None
        if not R.splits(a):
            return self.notify(f"W: {a['id']} carries the whole move", severity="warning")
        cells = self.then_cells()
        if not cells:
            return self.notify(f"{a['name']}: no move after it from there", severity="warning")
        view = self.map_view()
        self.then_mode, self.away_mode = True, False
        self.show_map(on=True)
        view.cursor = self.then if self.then in cells else self.action_cell(a)
        if self.focused is view:
            self.refresh_map()
        else:
            view.focus()
        return None

    # ------------------------------------------------------------------ turn flow
    def _skip_turns(self) -> tuple[bool, object]:
        """begin_turn(): the turns of those who can't act played as skips.

        (True, what begin_turn() returns) when the fight or the scenario ended, or a new round took over; (False, None)
        when the actor can act.
        """
        while (
            not standing(self.actor)
            or R.compel_stuck(self.actor, self.env, self.chars)
            or R.fixed_idle(self.actor, self.env, self.chars, self.grid, self.sides)
        ):
            c = self.actor
            if not R.dead(
                c
            ):  # down, out cold, compelled with no way to comply, or a fixture with nothing in reach: skips the turn
                done, value = self._skip_turn(c)
                if done:
                    return True, value
            self.advance_turn()
            if self.round_due and self.start_round():
                return True, None
        return False, None

    def _skip_turn(self, c: dict) -> tuple[bool, object]:
        """_skip_turns(): one skipped turn (upkeep, log, stall clock, scenario).

        (True, what begin_turn() returns) when the fight or the scenario ended.
        """
        if standing(c) and R.fixed(c) and not R.compulsion(c):
            why = "fixed with nothing in reach,"
        elif standing(c):
            comp = R.compulsion(c)
            src = f"compelled by {comp['by']}" if comp.get("by") else comp["name"]
            why = f"{src} ({R.compel_what(comp)}) but can't comply,"
        else:
            why = "unconscious" if R.st(c)["hp"] > 0 else "down"
        before = self.stall_view()
        ev = R.upkeep(c, self.rng, self.grid)
        R.save(c)
        self.cleanup()
        self.turn_no += 1
        self.log_line(f"--- Turn {self.turn_no}: {c['name']} is {why} and skips the turn ---", "dim")
        self.log_checks(ev)
        for f in ev["flags"]:
            self.log_line(f"   ! {f}", "red")
        self.log_summary(ev)
        self.note_stall(before)
        if self.scenario_tick(ended_turn=c):
            return True, None
        if len(self.alive_chars()) <= 1:
            return True, self.finish()
        return False, None

    def _turn_target(self) -> None:
        """begin_turn(): the target the turn starts on (the compelled one, the last one, else the first standing)."""
        opp = self.target_order()
        names = [c["name"] for c in opp]
        forced = (R.compulsion(self.actor) or {}).get("target")
        remembered = self.last_target.get(self.actor["name"])
        if forced in names:  # compelled to go after someone: start on them
            self.target_name = forced
        elif remembered == SELF or (
            remembered in names and not R.dead(self.by_name(remembered))
        ):  # the target of this fighter's last turn, while it's still someone to pick
            self.target_name = remembered
        elif self.target_name not in names or self.target_name == remembered:  # (remembered, but dead)
            pick = [c for c in opp if standing(c)] or [c for c in opp if not R.dead(c)] or opp
            self.target_name = pick[0]["name"] if pick else None

    def _turn_action(self) -> None:
        """begin_turn(): this fighter's own last pick, restored when it is usable (else rebuild_actions() picks)."""
        # restore this fighter's own last pick; if it's gone or blocked now, rebuild_actions falls back to the top
        self.action_id = None
        last = self.last_action.get(self.actor["name"])
        a = next((a for a in R.all_actions(self.actor) if a["id"] == last), None)
        if a and self.check(a, real=False) is None:
            self.action_id = last

    def begin_turn(self) -> None:
        """Start the next turn (skipped turns, a new round and the fight's end first)."""
        if self.finish_motion():
            return None  # the animated turn's own continuation (after_turn()) has begun this one
        self.save_settings()  # who is in the fight may have changed (joins, leaves, fleeing)
        if self.objectives is not None and self.sc.outcome and not self.sc.done and not self.over:
            return self.finish_scenario(self.sc.outcome, again=True)  # a resumed fight that had ended
        if self.round_due and self.start_round():
            return None
        if len(self.alive_chars()) <= 1 or self.nobody_left_to_act():
            return self.finish()
        done, value = self._skip_turns()
        if done:
            return value
        self.turn_no += 1
        self.dest, self.away, self.away_mode = None, None, False  # every turn starts standing still
        self.then, self.then_mode = None, False
        self.follow_actor()
        self.log_line(f"--- Turn {self.turn_no}: {self.actor['name']}'s turn ---", "bold")
        self._turn_target()
        self.rebuild_targets()
        self._turn_action()
        self.rebuild_actions()
        self.refresh_status()
        if not self.expanded:  # on the big map the map keeps the focus
            self.query_one("#actions", OptionList).focus()
        self.start_auto()
        return None

    def follow_actor(self) -> None:
        """At the start of a turn the window centres on the actor.

        At the start of a turn the window centres on the actor: always for a fighter the user plays (they must see
        them), for an AI-played one only while the map follows (c), so a user looking elsewhere isn't pulled away.
        """
        view = self.map_view()
        if view is None or view.window is None or not R.on_grid(self.actor):
            return
        if self.actor["name"] not in self.auto or view.follow:
            view.window.centre_on(R.position(self.actor))

    def cleanup(self) -> None:
        """The dead let go of everyone, and anyone who can't act stops pinning.

        The dead let go of everyone (range -> apart, pins released) so nobody stays stuck with a corpse, and
        anyone who can't act any more (down, unconscious) stops holding down whoever they were pinning.
        """
        touched = []
        for name, note in R.cleanup(self.chars):
            self.log_line(note, "dim")
            touched.append(self.by_name(name))
        touched += [c for c in self.chars if R.dead(c) and c not in touched]
        if touched:
            R.save_all(touched)

    def nobody_left_to_act(self) -> bool:
        """Nobody can act now and nobody will wake up (unconscious fighters still count: they come round).

        Fixed creatures (traps) don't count.
        """
        return not any(R.st(c)["hp"] > 0 for c in self.chars if not R.fixed(c))

    def alive_chars(self) -> list[dict]:
        """Everyone not dead and not fixed.

        Everyone not dead and not fixed (the fight ends when one or fewer remain: a trap still standing doesn't
        keep it going).
        """
        return [c for c in self.chars if not R.dead(c) and not R.fixed(c)]

    def finish(self) -> None:
        """The fight is over: the outcome logged, notified and saved."""
        self.over = True
        self.next_up = True
        self.save_settings()
        left = self.alive_chars()
        if len(left) == 1:
            msg = f"Fight over: {left[0]['name']} is the last one in the fight."
        elif left:
            msg = "Nobody is left standing (everyone alive is down). Fight stopped."
        else:
            msg = "Fight over: everybody is dead."
        msg += " Press f to bring in a fighter and go on."
        self.log_line(msg, "bold green")
        self.notify(msg, timeout=10)
        self.query_one("#act", Button).disabled = True
        self.query_one("#dry", Button).disabled = True
        self.refresh_status()

    # ------------------------------------------------------------------ scenario objectives, rounds and waves
    @property
    def round_no(self) -> int:
        """The round (from 1): one more each time the turn order wraps (saved with the scenario state)."""
        return self.sc.round

    def advance_turn(self) -> None:
        """The next fighter in the order; wrapping to the first one starts a new round at the next begin_turn()."""
        self.turn = (self.turn + 1) % len(self.order)
        if self.turn == 0:
            self.round_due = True

    def start_round(self) -> bool:
        """A new round: counted, logged in a scenario fight, the round's waves brought in and the objectives checked.

        True when that ended the fight.
        """
        self.round_due = False
        self.sc.round += 1
        if self.objectives is None:
            return False
        self.log_line(f"=== Round {self.round_no} ===", "bold")
        self.update_subtitle()
        ended = self.scenario_tick(round_started=True, next_up=False)
        self.save_settings()
        return ended

    def scenario_tick(
        self, ended_turn: dict | None = None, *, round_started: bool = False, next_up: bool = True
    ) -> bool:
        """The waves due come in, then the objectives are checked.

        After a played or skipped turn (`ended_turn`: whose), a fighter leaving, or at a round's start: the
        waves due come in, then the objectives are checked (not after K). True when an outcome ended the fight;
        `next_up`: play goes on (K) with the fighter after the current one.
        """
        if self.objectives is None or self.over:
            return False
        for i in OB.due_waves(
            self.waves, self.chars, self.sides, self.sc, ended_turn=ended_turn, round_started=round_started
        ):
            self.bring_wave(i)
        if self.sc.done:
            return False
        outcome = OB.check_outcome(self.objectives, self.chars, self.grid, self.sides, self.sc, ended_turn=ended_turn)
        if outcome is None:
            return False
        self.finish_scenario(outcome, next_up=next_up)
        return True

    def wave_cell(self, entry: dict, c: dict) -> tuple | None:
        """Where a wave's fighter arrives.

        Where a wave's fighter arrives: its `at` (taken: the nearest free cell, nearest the map's centre on a
        tie), else the free cell of its `zone` nearest the zone's centre, else by an exit (entry_cell()).
        """
        others = [o for o in self.chars if o is not c and R.on_grid(o)]
        free = [x for x in self.grid["cells"] if not R.place_problem(c, x, others, self.grid)]
        if not free:
            return None
        if entry.get("at") is not None:
            at = tuple(entry["at"])
            cx, cy = (self.grid["w"] - 1) / 2, (self.grid["h"] - 1) / 2  # R.spots()' order on a tie
            return min(free, key=lambda x: (R.cell_dist(x, at), (x[0] - cx) ** 2 + (x[1] - cy) ** 2, x[1], x[0]))
        if entry.get("zone") is not None and (
            cell := nearest_zone_cell(zone_rect(entry["zone"][:2], entry["zone"][2:]), free)
        ):
            return cell
        return self.entry_cell(c, free)

    def bring_wave(self, i: int) -> None:
        """Wave `i` arrives.

        Wave `i` arrives: each fighter (a sheet joins reset to its start, a creature is spawned into the fight's
        folder) with its side, AI (default on) and lethality, on its cell, in its zone or by an exit, never through
        the placement screen; the message logged as a narrator line and notified. Marked done and saved.
        """
        w = self.waves[i]
        self.sc.waves_done.append(i)

        def placer(entry: dict) -> Callable[[dict], tuple | None]:
            def place(c: dict) -> tuple | None:
                if entry.get("side"):
                    self.sides[c["name"]] = entry["side"]
                if entry.get("lethality"):
                    self.lethal[c["name"]] = entry["lethality"]
                if entry.get("auto", True):
                    self.auto.add(c["name"])
                return self.wave_cell(entry, c)

            return place

        for entry in w["fighters"]:
            if entry.get("sheet"):
                why = self.join(entry["sheet"], reset=True, place=placer(entry))
            else:
                try:
                    why, _ = self.spawn_creature(entry["creature"], place=placer(entry))
                except SystemExit as e:
                    why = str(e)
            if why:
                self.log_line(f"wave: {entry.get('sheet') or entry.get('creature')} can't come in: {why}", "yellow")
        self.summaries.append(f"[{w['message']}]")
        self.log_line(self.summaries[-1], SUMMARY_STYLE)
        self.notify(w["message"], timeout=8)
        self.save_settings()

    def finish_scenario(self, outcome: dict, *, next_up: bool = True, again: bool = False) -> None:
        """A scenario objective is met: the fight stops (over) with its outcome.

        A scenario objective is met: the fight stops (over) with its outcome, logged bold, notified and saved;
        K plays on. `again`: a resumed fight that had already ended (the outcome said once more).
        """
        self.sc.outcome = outcome
        self.over = True
        self.next_up = next_up and not again  # resumed: the order was rolled again, its first fighter is up
        msg = f"{outcome['text']}. K keeps going."
        self.log_line(msg, "bold green" if outcome["result"] == "win" else "bold red")
        self.notify(msg, timeout=10)
        self.query_one("#act", Button).disabled = True
        self.query_one("#dry", Button).disabled = True
        self.save_settings()
        self.refresh_status()
        self.update_subtitle()

    def action_keep_going(self) -> None:
        """K, after a scenario's outcome: play goes on with no more objective checks (waves still come)."""
        if self.objectives is None or not self.over or not self.sc.outcome or self.sc.done:
            return self.notify("K keeps a scenario going after its outcome", severity="warning")
        if len(self.alive_chars()) <= 1 or self.nobody_left_to_act():
            return self.notify("Nobody left to keep going with: press f to bring in a fighter", severity="warning")
        self.sc.done = True
        self.over = False
        self.query_one("#act", Button).disabled = False
        self.query_one("#dry", Button).disabled = False
        self.log_line("Keep going: the objectives are done with, the fight goes on.", "bold green")
        if self.next_up:
            self.advance_turn()
        self.save_settings()
        self.begin_turn()
        return None

    def submission_note(self, c: dict) -> str:
        """`bear hug by Pete: 2/1, out at 3` — progress/lock_at, plus the pass-out threshold if the move has one.

        Thresholds come from the holder's action (not stored on the sheet); without it, progress only.
        """
        s = R.st(c)
        hold = s.get("submission_hold") or {}
        n = s.get("submission_progress", 0)
        by = s.get("submission_by") or hold.get("by")
        if not n or not by:
            return ""
        holder = next((x for x in self.chars if x["name"] == by), None)
        aid = hold.get("action")
        a = holder and next((x for x in R.all_actions(holder) if x["id"] == aid), None)
        spec = R.submission_spec(a) if a else None
        name = hold.get("name") or (a or {}).get("name") or "submission"
        note = f"{name} by {by.split()[0]}: {n}"
        if spec:
            note += f"/{spec['lock_at']}"
            if spec.get("pass_out"):
                note += f", out at {spec['pass_out']['at']}"
        return ("locked " if hold else "") + note

    def refresh_status(self) -> None:
        """Draw the roster and the map again."""
        self.refresh_roster_text()
        self.refresh_map()

    def refresh_roster_text(self) -> None:
        """The roster (the sidebar): per fighter their bars, distance, side and conditions.

        The roster (the sidebar): per fighter a line with the actor's mark, the map label in the side's colour,
        the name (AI-played: "AI"), HP and stamina bars with "value/max" over them and the distance to the actor in
        steps, then their side and every condition in full (timers, holds, compulsions), wrapped to the sidebar's
        width. Big fights: the actor first, then the order v picks, the dead last.
        """
        if not self.panes_up() or not self.order:
            return
        box = self.query_one("#side")
        actor = self.actor if not self.over and self.turn_no else None  # nobody's turn before the first one
        rows = [self.by_name(n) for n in self.order]
        big = len(rows) > BIG_FIGHT
        if big:  # the actor pinned first, the rest in the order v picks, the dead last
            rows = status_order(rows, actor, self.status_mode, self.sides)
        box.border_title = self.status_title = f"Fighters, by {self.status_mode} (v)" if big else "Fighters"
        inner = max(20, self.layout()["side"] - 2 - 1 - 1)  # the border, the padding, the scrollbar's gutter
        nw = inner - 4 - 1 - METER_W - 1 - METER_W - 5
        stacked = nw < ROSTER_NAME_MIN  # too narrow: the bars go on a line of their own under the name
        if stacked:
            nw = inner - 4 - 5
        names = [c["name"] for c in self.chars]
        palette = palette_of(self.tileset)
        here = R.position(actor) if actor is not None else None
        head = " " * 4 + "".ljust(nw)
        if not stacked:
            head += " " + "HP".center(METER_W) + " " + "Stamina".center(METER_W)
        out = Text(head + " " + "dist".rjust(4), style="dim")
        lines: list = [None]  # the fighter each line of the roster is about (roster_click())
        dark = self.current_theme.dark if self.current_theme else True
        stripe, mine, aimed = ROSTER_BG[dark]
        for i, c in enumerate(rows):
            name = c["name"]
            row = self._roster_row(
                c, actor=actor, names=names, palette=palette, nw=nw, stacked=stacked, here=here, inner=inner
            )
            # every other fighter on a stripe; the actor and the target each lit in their own colour
            bg = mine if c is actor else aimed if name == self.target_name else stripe if i % 2 else None
            for line in row.split("\n"):
                lines.append(name)
                line.pad_right(inner - line.cell_len)
                if bg:
                    line.stylize_before(f"on {bg}")
                out.append("\n")
                out.append_text(line)
        self.roster_lines, self.roster_text = lines, out
        self.query_one("#status", Static).update(out)

    def _roster_row(
        self,
        c: dict,
        *,
        actor: dict | None,
        names: list,
        palette: tuple,
        nw: int,
        stacked: bool,
        here: tuple | None,
        inner: int,
    ) -> Text:
        """One fighter's lines of the roster (refresh_roster_text()).

        refresh_roster_text(): one fighter's lines: the mark, the label, the name, the bars, the distance to the
        actor, then their kind, side and conditions.
        """
        name = c["name"]
        b = R.band(c)
        style = "dim strike" if b["dead"] else "dim" if not standing(c) else "bold" if c is actor else ""
        out = Text()
        if c is actor:
            out.append("▶", style="bold")
        elif name == self.target_name:
            out.append("◎", style="bold yellow")
        else:
            out.append(" ")
        out.append(label_of(name, names), style=f"bold {side_color(c, self.sides, self.side_colors, palette)}")
        out.append(" ")
        label = name + (" AI" if name in self.auto else "")
        if len(label) > nw:
            label = label[: nw - 1] + "…"
        out.append(label[: len(name)], style=style)
        out.append(label[len(name) :], style="magenta")
        out.append(" " * (nw - len(label)))
        bars = Text()
        bars.append_text(meter(b["hp"], b["max_hp"], HP_COLORS))
        bars.append(" ")
        bars.append_text(meter(b["stamina"], b["max_stamina"], ("#5aa0e0",)))
        if not stacked:
            out.append(" ")
            out.append_text(bars)
        if c is actor or here is None:
            dist = "—" if c is actor else ""
        elif R.position(c) is None:
            dist = "off"
        else:
            steps = R.steps_to(self.grid, R.position(c), here)
            dist = str(steps) if steps < R.UNREACHABLE else "∞"
        out.append(" " + dist.rjust(4))
        if stacked:
            out.append("\n    ")
            out.append_text(bars)
        side = [self.side_label(c)] if AI.side_of(c, self.sides) is not None else []
        kind = [R.creature_type(c)] if R.creature_type(c) != "humanoid" else []
        items = kind + side + (["fixed"] if R.fixed(c) else []) + self.full_conditions(c)
        for line in pack(items, inner - 4):
            out.append("\n    " + line, style="dim")
        return out

    def full_conditions(self, c: dict) -> list[str]:
        """Every condition of a fighter for the roster.

        Every condition of a fighter for the roster: timers in brackets, bleeding's instances, the wounds, a
        submission hold's progress, a compulsion's order.
        """
        b = R.band(c)
        out = []
        for k, v in R.st(c)["conditions"].items():
            if k == "wounded":
                continue
            if k == "bleeding":
                n = len(R.bleeds(c))
                out.append("bleeding" + (f" ×{n}" if n > 1 else "") + f" ({', '.join(map(str, R.bleeds(c)))})")
            else:
                out.append(f"{k} ({v})" if v else k)
        if b["knockdowns"]:
            out.append("wounded" + (f" ×{b['knockdowns']}" if b["knockdowns"] > 1 else ""))
        if sub := self.submission_note(c):
            out.append(sub)
        if comp := R.compulsion(c):
            out.append(f"→ {R.compel_what(comp)}" + (f" vs {comp['target']}" if comp.get("target") else ""))
        if hold := b.get("holding"):
            out.append(f"holding {hold}")
        return out

    def action_toggle_blocked(self) -> None:
        """h: the blocked actions in the list (marked, with their reasons in the details), or folded into a line."""
        self.show_blocked = not self.show_blocked
        if not self.over:
            self.rebuild_actions()

    def action_scene_tags(self) -> None:
        """e: edit the fight's scene tags in a dialog (logged, saved, the actions judged again)."""
        if not self.panes_up():
            return

        def done(value: str | None) -> None:
            if value is None:
                return
            tags = ",".join(sorted(set(filter(None, (t.strip() for t in value.split(","))))))
            if tags == ",".join(sorted(self.env)):
                return
            self.env_text = tags
            self.log_line(f"Scene tags: {tags.replace(',', ', ') or 'none'}")
            self.save_settings()
            if not self.over:
                self.rebuild_actions()

        self.push_screen(EnvScreen(self.env_text, self.grid.get("tags") or ()), done)

    # ------------------------------------------------------------------ lists
    def target_order(self) -> list[dict]:
        """The actor's opponents nearest first.

        The actor's opponents nearest first (path steps from the actor's cell), those without a cell after them
        and the dead last; ties keep the turn order.
        """
        here = R.position(self.actor) if self.order else None

        def key(c: dict) -> tuple:
            if R.dead(c):
                return (2, 0)
            p = R.position(c)
            if p is None or here is None:
                return (1, 0)
            return (0, R.steps_to(self.grid, p, here))

        return sorted(self.opponents(), key=key)

    def target_label(self, c: dict) -> Text:
        """A target in the selector and the T list: name, state, steps away."""
        t = Text(c["name"] + out_label(c), style="" if standing(c) else "dim")
        here, p = R.position(self.actor), R.position(c)
        if here is not None and p is not None and not R.dead(c):
            steps = R.steps_to(self.grid, p, here)
            t.append(f" · {steps if steps < R.UNREACHABLE else '∞'}", style="dim")
        return t

    def target_items(self) -> list:
        """The target selector's items: the opponents nearest first, then self."""
        return [(c["name"], self.target_label(c)) for c in self.target_order()] + [
            (SELF, Text("self / no target", style="dim"))
        ]

    def rebuild_targets(self) -> None:
        """The target selector again."""
        sel = self.query_one("#targets", Selector)
        sel.changed = self.set_target
        sel.set_items(self.target_items(), self.target_name)

    def set_target(self, name: str | None) -> None:
        """The target changed (the selector, t, T, a click on the map or the roster): the actions are judged again."""
        if name == self.target_name:
            return
        self.target_name = name
        if self.query_one("#targets", Selector).value != name:
            self.rebuild_targets()
        self.rebuild_actions()  # legality depends on the target
        self.refresh_roster_text()

    def action_cycle(self, which: str) -> None:
        """t, o, c: the next target, object or compel target."""
        if self.over or not self.panes_up():
            return
        sel = self.query_one(f"#{which}", Selector)
        if sel.display:
            sel.action_step(1)

    def action_pick_target(self) -> None:
        """T: the target from a filterable list."""
        if self.over or not self.panes_up():
            return
        self.push_screen(
            TargetScreen(self.target_items(), self.target_name), lambda name: name is not None and self.set_target(name)
        )

    def map_target(self, cell: tuple[int, int]) -> None:
        """A click on an opponent on the map: they become the target."""
        c = next((o for o in self.opponents() if R.position(o) == tuple(cell)), None)
        if c is not None and not self.over:
            self.set_target(c["name"])

    def roster_click(self, line: int) -> None:
        """A click on a fighter's lines in the roster: an opponent becomes the target."""
        names = getattr(self, "roster_lines", [])
        if self.over or not 0 <= line < len(names) or names[line] is None:
            return
        if names[line] in [c["name"] for c in self.opponents()]:
            self.set_target(names[line])

    def panes_up(self) -> bool:
        """The fight's widgets are mounted.

        The fight's widgets are mounted: False once the app is tearing down, when queued events (a highlight
        from a rebuilt list) and timers (an auto turn) can still land.
        """
        return self.is_running and bool(self.screen_stack) and bool(self.screen_stack[0].query("#actions"))

    def rebuild_actions(self) -> None:
        """The action list again: usable actions first, by category; the blocked ones marked, or folded (h)."""
        if not self.panes_up():
            return
        self.fit_dest()
        ol = self.query_one("#actions", OptionList)
        self._building = True
        ol.clear_options()
        checked = [(a, self.check(a, real=False)) for a in R.all_actions(self.actor)]
        # usable first, then by category, then by name
        checked.sort(key=lambda x: (x[1] is not None, x[0].get("category", ""), x[0]["name"].lower()))
        # category sits in its own left column on the first action of each group
        hidden = 0
        if not self.show_blocked:  # folded into one line (h shows them); the selected one stays in view
            hidden = sum(1 for a, why in checked if why is not None and a["id"] != self.action_id)
            checked = [(a, why) for a, why in checked if why is None or a["id"] == self.action_id]
        cats = [a.get("category") or "other" for a, _ in checked]
        cwidth = max((len(c) for c in cats), default=0) + 2
        opts = []
        group = None
        for (a, blocked), cat in zip(checked, cats, strict=True):
            key = (blocked is not None, cat)
            label = Text(no_wrap=True, overflow="ellipsis")
            if key != group:
                group = key
                label.append(
                    f" {cat} ".ljust(cwidth), style="bold white on #7a2e2e" if key[0] else "bold white on #2e6b3a"
                )
            else:
                label.append(" " * cwidth)
            tag = "" if not a.get("cost") else f" [{a['cost']}]"
            label.append(f" {'✗ ' if blocked else '  '}{a['name']}{tag}", style="italic #b86a6a" if blocked else "")
            if a["source"] == "character":
                label.append("  ★", style="yellow")
            opts.append(Option(label, id=a["id"]))
        if hidden:
            opts.append(Option(Text(f"  + {hidden} blocked (h)", style="italic #b86a6a"), disabled=True))
        ol.add_options(opts)
        ol.border_title = "Action (a)  [cost]  ★ personal" + ("  ✗ blocked (h hides)" if self.show_blocked else "")
        ol.border_subtitle = "x act · d dry run"
        ids = [o.id for o in opts if o.id is not None]
        if self.action_id not in ids:
            self.action_id = ids[0] if ids else None
        if self.action_id:
            ol.highlighted = ol.get_option_index(self.action_id)
        self._building = False
        self.update_detail()
        self.rebuild_pool()
        self.rebuild_compel()
        self.refresh_map()

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """A row highlighted in the action list: the action selected, the panes and the details follow."""
        if self._building or ev.option is None or not self.panes_up():
            return None
        if ev.option is not ev.option_list.highlighted_option:
            return None  # queued before the list was rebuilt (a new turn, an AI pick): it would undo the new selection
        if ev.option_list.id == "actions":
            self.action_id = ev.option.id
            self.last_action[self.actor["name"]] = ev.option.id
            if self.fit_dest():  # the destination is out of this action's reach: back to standing still
                return self.rebuild_actions()
            self.update_detail()
            self.rebuild_pool()
            self.rebuild_compel()
            self.refresh_map()
        return None

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """Enter on an action: on to the object or compel choice when it needs one."""
        # Enter on an action: on to the object or compel choice when it needs one
        if ev.option_list.id == "actions":
            nxt = next((w for w in ("#pool", "#compel") if self.query_one(w).display), None)
            if nxt:
                self.query_one(nxt).focus()

    # ------------------------------------------------------------------ detail
    def update_detail(self) -> None:
        """Draw the details of the selected action against the selected target."""
        a = self.selected_action()
        found = self.query("#detail")
        if not found:  # not mounted yet
            return None
        d = found.first(Static)
        self.query_one("#detailbox").border_title = "Details"
        if not a:
            return d.update("")
        actor, t = self.actor, self.selected_target()
        out = Text()
        _detail_head(out, a)
        self._detail_moves(out, a, actor)
        out.append("\n")
        _detail_contest(out, a, actor, t)
        _detail_damage(out, a, actor, t)
        _detail_effects(out, a)
        _detail_submission(out, a)
        _detail_compel(out, a)
        self._detail_tail(out, a, actor)
        d.update(out)
        return None

    def _detail_moves(self, out: Text, a: dict, actor: dict) -> None:
        """update_detail(): whether the action is usable, and the cells it moves to (before, after, slips, lands)."""
        reason = self.check(a, real=False)
        out.append("Usable now\n" if not reason else f"Blocked: {reason}\n", "green" if not reason else "red")
        to = self.to_for(a)
        if a.get("move"):
            out.append(
                f"Moves to {R.fmt_cell(to)}\n" if to else "Moves to the cell the engine picks (set one on the map, m)\n"
            )
        elif to:
            out.append(f"From {R.fmt_cell(to)} (moving there first)\n")
        if to and not a.get("drag"):
            for line in terrain_risks(a, actor, self.chars, self.grid, self.sides, to=to):
                out.append(f"  {line}\n", "yellow")
        self._detail_then(out, a)
        if R.slipping(a) and self.away:
            out.append(f"Slips away to {R.fmt_cell(self.away)}\n")
        elif R.slipping(a) and R.on_grid(actor):
            out.append("Slips away to the cell the engine picks (w picks one)\n")
        if R.landing_action(a) and self.away:
            out.append(f"They land on {R.fmt_cell(self.away)}\n")
        elif R.landing_action(a) and R.on_grid(actor):
            out.append("They land behind the thrower, or the first free cell clockwise (w picks one)\n")
        if a.get("drag"):
            out.append(
                f"Drags them to {R.fmt_cell(to)}\n"
                if to
                else "Drags them to the cell the engine picks (set one on the map, m)\n"
            )

    def _detail_then(self, out: Text, a: dict) -> None:
        """update_detail(): the cell the actor moves to after the action, and its risks."""
        if (then := self.then_for(a)) is not None and then != self.action_cell(a):
            out.append(f"Then moves to {R.fmt_cell(then)}\n")
            copies, me, left, why = self.then_now(a)
            for line in terrain_risks(a, me, copies, self.grid, self.sides, to=then, after=True, budget=left):
                out.append(f"  {line}\n", "yellow")
            if why:
                out.append(f"  only if the action clears the way (now: {why})\n", "yellow")

    def _detail_tail(self, out: Text, a: dict, actor: dict) -> None:
        """update_detail(): what the defender loses, what the action needs, and the AI's suggestion."""
        if a.get("remove_target_conditions"):
            out.append(f"Defender loses: {_detail_conds(a['remove_target_conditions'])}\n")
        if a.get("picks_up"):
            out.append("Needs an object from the ground (o); add one with n\n")
        req = a.get("requires")
        if req:
            out.append("Needs: " + requires_text(req) + "\n")
        note = self.ai_note
        if note and note["turn"] == self.turn_no and note["actor"] == actor["name"]:
            out.append("\nAI suggestion\n", "bold cyan")
            for i, line in enumerate(note["lines"]):
                out.append(("> " if i == 0 else "  ") + line + "\n", "cyan" if i == 0 else "dim")

    # ------------------------------------------------------------------ AI
    def action_ai_suggest(self, *, quiet: bool = False) -> dict | None:
        """Pick the action and target the AI (ai.py) would choose for the fighter whose turn it is.

        Nothing is played: Act or Dry run confirms it. Returns the pick (None: no legal move); `quiet` skips the toasts
        (auto turns log instead).
        """
        if self.over:
            return None
        if self.thinking:
            if not quiet:
                self.notify("The AI is still thinking", severity="warning")
            return None
        ranked = AI.suggest(
            self.actor,
            self.chars,
            self.env,
            self.sides,
            self.lethal,
            grid=self.grid,
            budget=AI.FIGHT,
            order=list(self.order),
            stall=self.stall.quiet,
        )
        return self.take_pick(ranked, quiet=quiet)

    def take_pick(self, ranked: list[dict], *, quiet: bool = False) -> dict | None:
        """Put a suggest() ranking through the anti-loop penalty and select its best move in the panes.

        Put a suggest() ranking through the anti-loop penalty and select its best move in the panes (None: no
        legal move).
        """
        actor = self.actor
        ranked = self.rank_with_repeats(ranked)
        if not ranked:
            if not quiet:
                self.notify("The AI sees no legal move", severity="warning")
            return None
        ranked = self.vary_pick(ranked)
        best = ranked[0]
        self.ai_note = {
            "turn": self.turn_no,
            "actor": actor["name"],
            "lines": [self.explain_pick(r) for r in ranked[:4]],
        }
        self.select_pick(best)
        self.query_one("#act", Button).focus()
        if not quiet:
            self.notify(f"AI: {self.explain_pick(best, top=2)}", timeout=6)
        return best

    def fingerprint(self) -> tuple:
        """The situation, for the AI's loop check (ai.Repeats.fingerprint): the actor's neighbourhood."""
        actor = self.actor if self.order and self.chars and self.actor in self.chars else None
        return self.memory.fingerprint(actor, self.chars, self.sides, self.grid)

    def stall_view(self) -> dict:
        """The scene as the stall clock compares it (ai.Stall.view())."""
        return AI.Stall.view(self.chars, self.grid, self.sides, self.lethal)

    def note_stall(self, before: dict) -> None:
        """Count the turn just over on the stall clock (played or skipped).

        Count the turn just over on the stall clock (played or skipped); once the pressure starts, and every
        time it grows by a step, say so in the log.
        """
        was = self.stall.quiet
        self.stall.note(before, self.stall_view(), len(self.order))
        if self.stall.quiet > was and self.stall.quiet >= AI.QUIET_ROUNDS:
            self.log_line(f"The fight has stalled ({self.stall.quiet} rounds): idle moves cost more", "magenta")
            if was < AI.QUIET_ROUNDS:  # a toast when it starts; the log says every further quiet round
                self.notify(
                    f"The fight has stalled ({self.stall.quiet} rounds): idle moves cost more", severity="warning"
                )

    def repeats(self, name: str, action_id: str, fp: tuple) -> int:
        """How many times `name` played `action_id` in the situation `fp`."""
        return self.memory.count(name, action_id, fp)

    def rank_with_repeats(self, ranked: list[dict]) -> list[dict]:
        """suggest()'s ranking with the anti-loop penalty of this fight (ai.Repeats.rank)."""
        if not any(r.get("simulated") for r in ranked):
            return ranked
        return self.memory.rank(ranked, self.actor["name"], self.fingerprint())

    def explain_pick(self, r: dict, top: int = 4) -> str:
        """An AI pick in words for the log, with its repeat penalty and close calls."""
        line = AI.explain(r, top=top)
        if r.get("repeat"):
            line += f" [repeat -{r['repeat']:.1f}: played {r['played']}x in this situation]"
        if (r.get("close_calls") or 0) > 1:
            line += f" [picked among {r['close_calls']} close calls]"
        return line

    @staticmethod
    def move_key(r: dict) -> tuple:
        """What identifies a suggested move across two suggest() calls of the same turn."""

        def name(c: dict | None) -> str | None:
            return c["name"] if c is not None else None

        obj = r.get("object")
        return (
            r["action"]["id"],
            name(r.get("target")),
            name(r.get("compel_target")),
            obj.get("name") if obj is not None else None,
            *(tuple(r[k]) if r.get(k) else None for k in ("to", "away", "land", "then")),
        )

    def vary_pick(self, ranked: list[dict]) -> list[dict]:
        """The ranking with recency and the varied pick first.

        The ranking (after the playouts, the stall pressure and the repeat penalty) with recency
        (ai.rank_recent()) and the varied pick first (ai.pick_varied(), drawn from `ai_rng`). The draw is made once
        per turn: asking again in the same turn (`i` twice, `i` then the auto turn) gives the same move.
        """
        if not self.variety:
            return ranked
        name = self.actor["name"]
        forced = bool((R.compulsion(self.actor) or {}).get("target"))
        if not forced:
            ranked = AI.rank_recent(ranked, self.recent, name)
        for r in ranked:
            r.pop("close_calls", None)
        # the same turn and the same ranking (suggest() is deterministic): the same draw; a changed scene draws anew
        turn = (self.turn_no, name, tuple((self.move_key(r), round(r.get("varied", r["score"]), 6)) for r in ranked))
        pick, n = None, 1
        if self.varied and self.varied[0] == turn:
            pick = next((r for r in ranked if self.move_key(r) == self.varied[1]), None)
            n = self.varied[2]
        if pick is None:
            pick, n = AI.pick_varied(ranked, self.ai_rng, self.recent, name, forced=forced)
            self.varied = (turn, self.move_key(pick), n)
        pick["close_calls"] = n
        return [pick] + [r for r in ranked if r is not pick]

    def select_pick(self, best: dict) -> None:
        """Select a suggest() pick in the panes.

        Destination, target, action, the object to pick up, the compel target.
        """
        self.target_name = best["target"]["name"] if best["target"] is not None else SELF
        self.action_id = best["action"]["id"]
        self.dest = tuple(best["to"]) if best.get("to") else None
        cell = best.get("away") or best.get("land")
        self.away = tuple(cell) if cell else None
        self.away_mode = False
        self.then = tuple(best["then"]) if best.get("then") else None
        self.then_mode = False
        self.last_action[self.actor["name"]] = self.action_id
        if best["compel_target"] is not None:
            self.compel_name = best["compel_target"]["name"]
        self.rebuild_targets()
        self.rebuild_actions()
        if best["object"] is not None:  # pick-ups: the object it had in mind
            idx = next((i for i, o in enumerate(R.POOL) if o is best["object"]), None)
            if idx is not None:
                sel = self.query_one("#pool", Selector)
                sel.set_items(sel.items, f"p{idx}")

    # ------------------------------------------------------------------ auto-play (AI-played fighters)
    def auto_stop_reason(self) -> str | None:
        """Why auto-play should pause before this auto turn (None = go on)."""
        able = [c for c in self.chars if standing(c)]
        if all(c["name"] in self.auto for c in able) and all(AI.allied(a, b, self.sides) for a in able for b in able):
            return "nobody left to fight (only AI-played allies can act)"
        if self.auto_streak >= AUTO_ROUNDS * max(1, len(self.order)):
            return f"{AUTO_ROUNDS} rounds of AI turns in a row (p resumes, . plays one more)"
        return None

    def pause_auto(self, why: str) -> None:
        """Pause auto-play, saying `why` in the log and a toast."""
        self.auto_paused = True
        self.cancel_auto()
        self.log_line(f"Auto-play paused: {why}", "bold magenta")
        self.notify(f"Auto-play paused: {why}", severity="warning")

    def cancel_auto(self) -> None:
        """Stop the timer of a scheduled auto turn."""
        if self.auto_timer:
            self.auto_timer[0].stop()
            self.auto_timer = None

    def think(self, then: str = "schedule") -> None:
        """Compute the AI's pick for the auto actor in a worker thread.

        Compute the AI's pick for the auto actor in a worker thread, so the screen stays alive (a big fight's
        suggestion takes a while). `then`: what to do when it lands, "schedule" (play after the delay) or "play"
        (now). Act and Dry run stay off meanwhile: the sheets and the ground are read by the thread.
        """
        if self.thinking:
            self.think_again, self.think_then = True, then
            return
        self.thinking, self.think_then = True, then
        self.set_acting(on=False)
        actor, turn = self.actor, self.turn_no
        scene, env, sides, lethal = list(self.chars), set(self.env), dict(self.sides), dict(self.lethal)
        grid, order, stall = self.grid, list(self.order), self.stall.quiet

        def job() -> None:
            try:
                got = AI.suggest(actor, scene, env, sides, lethal, grid=grid, budget=AI.FIGHT, order=order, stall=stall)
            except Exception as e:  # noqa: BLE001  a worker's safety net: reported on the main thread
                got = e
            with contextlib.suppress(Exception):  # the app is closing: nobody is waiting for it
                self.call_from_thread(self.thought, actor["name"], turn, got)

        self.run_worker(job, thread=True, group="ai", exit_on_error=False)

    def set_acting(self, *, on: bool) -> None:
        """Act and Dry run on or off (off while the AI thinks and when the fight is over)."""
        try:
            for button in ("#act", "#dry"):
                self.query_one(button, Button).disabled = not on or self.over
        except NoMatches:
            pass

    def thought(self, name: str, turn: int, got: list[dict] | Exception) -> None:
        """The worker's result, on the main thread.

        The worker's result, on the main thread: applied if it is still this turn's auto fighter's and auto-play
        isn't paused, dropped otherwise.
        """
        self.thinking = False
        if not self.panes_up():
            return None
        self.set_acting(on=not self.over)
        then, again = self.think_then, self.think_again
        self.think_again, self.think_then = False, "schedule"
        current = (
            not self.over
            and (then == "play" or not self.auto_paused)
            and turn == self.turn_no
            and self.actor["name"] == name
            and name in self.auto
        )
        if not current:
            if again:
                self.start_auto()
            return None
        return self._apply_thought(name, turn, got, then)

    def _apply_thought(self, name: str, turn: int, got: list[dict] | Exception, then: str) -> None:
        """thought(): this turn's pick taken, checked, and played now (`then` "play") or after the delay."""
        if isinstance(got, Exception):
            return self.pause_auto(f"the AI failed for {name}: {got}")
        best = self.take_pick(got, quiet=True)
        if best is None:
            return self.pause_auto(f"the AI sees no legal move for {name}")
        self.log_line(f"   AI ({name}): {self.explain_pick(best)}", "dim")
        if reason := self.check(best["action"], real=True):
            return self.pause_auto(f"{name}'s pick is blocked ({best['action']['name']}: {reason})")
        self.auto_best = (best, self.turn_no)
        if then == "play":
            self.cancel_auto()
            return self.play_auto(auto=False)
        self.auto_timer = (self.set_timer(max(self.delay, MIN_DELAY), lambda: self.auto_fire(turn)), turn)
        return None

    def start_auto(self) -> None:
        """At the start of a turn: an AI-played actor's move picked now and played after the delay.

        At the start of a turn: if the actor is AI-played and auto-play runs, pick their move now and play it
        after the delay (the pick shows in the meantime).
        """
        if self.over or self.auto_paused or self.actor["name"] not in self.auto:
            return None
        if self.auto_timer and self.auto_timer[1] == self.turn_no:
            return None  # already scheduled for this turn
        if why := self.auto_stop_reason():
            return self.pause_auto(why)
        self.think()
        return None

    def auto_fire(self, turn: int) -> None:
        """The delayed half of an auto turn; does nothing if things moved on in the meantime."""
        if self.auto_timer and self.auto_timer[1] == turn:
            self.auto_timer = None
        if (
            not self.panes_up()
            or self.over
            or self.auto_paused
            or turn != self.turn_no
            or self.actor["name"] not in self.auto
        ):
            return
        if self.placing:  # someone is being placed: try again after the delay
            self.auto_timer = (self.set_timer(max(self.delay, MIN_DELAY), lambda: self.auto_fire(turn)), turn)
            return
        self.play_auto(auto=True)

    def play_auto(self, *, auto: bool) -> None:
        """Act this turn's AI pick as a real turn.

        `auto`: counts towards AUTO_ROUNDS (a step doesn't). The pick is selected again first: highlight events queued
        by the panes' rebuilds may have moved the selection.
        """
        best, turn = self.auto_best or (None, None)
        if best is None or turn != self.turn_no:
            return None
        self.select_pick(best)
        a = best["action"]
        if reason := self.check(a, real=True):
            return self.pause_auto(f"{self.actor['name']}'s pick is blocked ({a['name']}: {reason})")
        self.auto_best = None
        self.auto_acting = auto
        try:
            self.do_action(dry=False)
        finally:
            self.auto_acting = False

    def action_toggle_auto(self) -> None:
        """The AI plays the fighter whose turn it is from now on, or gives them back to the user."""
        if self.over:
            return
        name = self.actor["name"]
        if name in self.auto:
            self.auto.discard(name)
            self.cancel_auto()
            self.log_line(f"{name} is played by you again", "magenta")
        else:
            self.auto.add(name)
            self.log_line(f"The AI plays {name}" + (" (auto-play is paused: p)" if self.auto_paused else ""), "magenta")
        self.save_settings()
        self.update_subtitle()
        self.refresh_status()
        self.start_auto()

    def step_delay(self, *, faster: bool) -> None:
        """Move the auto-play delay one rung along DELAYS (the nearest rung in that direction from an off-ladder value).

        Applies from the next auto turn scheduled.
        """
        if faster:
            options = [d for d in DELAYS if d < self.delay]
            new = max(options) if options else None
        else:
            options = [d for d in DELAYS if d > self.delay]
            new = min(options) if options else None
        if new is None:
            return self.notify(
                f"Auto-play is already as {'fast' if faster else 'slow'} as it goes ({self.delay:g} s)",
                severity="warning",
            )
        self.delay = new
        self.log_line(f"Auto-play delay: {new:g} s", "magenta")
        self.notify(f"AI delay {new:g} s")
        self.update_subtitle()
        self.save_settings()
        return None

    def action_faster(self) -> None:
        """`+`: a shorter pause before each AI turn."""
        self.step_delay(faster=True)

    def action_slower(self) -> None:
        """`-`: a longer pause before each AI turn."""
        self.step_delay(faster=False)

    def action_pause_auto(self) -> None:
        """`p`: pause auto-play, or resume it."""
        if self.auto_paused:
            self.auto_paused = False
            self.auto_streak = 0
            self.log_line("Auto-play resumed", "magenta")
            self.start_auto()
        else:
            self.pause_auto("p resumes, . plays one turn")

    def action_step_auto(self) -> None:
        """Play one auto turn now (also while paused; auto-play stays as it was)."""
        if self.over:
            return None
        name = self.actor["name"]
        if name not in self.auto:
            return self.notify(f"{name} is played by you (A hands them to the AI)", severity="warning")
        if not (self.auto_best and self.auto_best[1] == self.turn_no):  # not picked yet (paused): think, then play
            return self.think(then="play")
        self.cancel_auto()
        self.play_auto(auto=False)
        return None

    def action_sides(self) -> None:
        """`g`: the sides screen."""
        self.push_screen(SidesScreen(), lambda _: self.after_sides())

    def after_sides(self) -> None:
        """The sides screen closed: saved, drawn again and logged."""
        self.save_settings()
        self.refresh_status()
        self.log_line(
            "Sides: "
            + "; ".join(
                f"{c['name']} {self.side_label(c)} ({AI.lethality_of(c, self.lethal)})"
                + (" [AI]" if c["name"] in self.auto else "")
                for c in self.chars
            ),
            "dim",
        )
        if self.actor["name"] not in self.auto:
            self.cancel_auto()
        self.start_auto()

    def side_label(self, c: dict) -> str:
        """A fighter's side in words ("on their own", a pack's name with "pack")."""
        s = AI.side_of(c, self.sides)
        return "on their own" if s is None else s.removeprefix("pack:") + (" pack" if s.startswith("pack:") else "")

    # ------------------------------------------------------------------ actions
    def action_focus_pane(self, wid: str) -> None:
        """Focus the pane `wid`."""
        self.query_one(f"#{wid}").focus()

    def action_spawn_object(self) -> None:
        """`n`: the add-object screen."""
        if self.thinking:
            return self.notify("The AI is still thinking", severity="warning")
        self.push_screen(SpawnScreen())
        return None

    def spawn_cell(self) -> tuple:
        """Where a new object goes by default: the free cell nearest the actor (no fighter, no object on it)."""
        p = R.position(self.actor) if self.order and self.chars else None
        if p is None:
            return R.spots(self.grid)[0]
        taken = {R.position(c) for c in self.chars if R.on_grid(c)} | {tuple(o["at"]) for o in R.POOL if o.get("at")}
        cells = sorted(
            (c for c in self.grid["cells"] if not R.blocking(self.grid, c) and c not in taken),
            key=lambda c: (R.cell_dist(c, p), (c[0] - p[0]) ** 2 + (c[1] - p[1]) ** 2, c[1], c[0]),
        )
        return cells[0] if cells else R.spots(self.grid)[0]

    def spawn(self, tpl: dict, at: tuple[int, int] | None = None) -> int:
        """Add one instance of a common object to the pool.

        Add one instance of a common object to the pool, on `at` (default: spawn_cell()); returns how many
        objects are on the ground.
        """
        R.spawn_object(tpl["name"], at=at if at is not None else self.spawn_cell(), grid=self.grid)
        R.save_pool()
        self.log_line(f"+ {tpl['name']} added to the ground at {R.fmt_cell(R.POOL[-1]['at'])}")
        self.rebuild_actions()  # also refreshes the pool list and its "can't handle" dimming
        return len(R.POOL)

    def action_roster(self) -> None:
        """`f`: the roster screen (add or remove fighters)."""
        if self.thinking:
            return self.notify("The AI is still thinking", severity="warning")
        self.push_screen(RosterScreen())
        return None

    def leave_blocker(self, c: dict) -> str | None:
        """Why `c` can't leave the fight now (None = free to go).

        Only fighters who are up and not in a clinch can flee; striking and apart are fine.
        """
        if self.over:
            return "can't leave: the fight is over (a joiner can restart it)"
        if R.fixed(c):
            return "can't leave: fixed in place"
        if not standing(c):
            return "can't leave: " + out_label(c).strip(" ()")
        for o in self.chars:
            if o is not c and not R.dead(o) and R.get_range(c, o) == "clinch":
                return f"can't leave: clinched with {o['name']}"
        if sum(not R.dead(o) and not R.fixed(o) for o in self.chars if o is not c) < MIN_FIGHTERS:
            return "can't leave: that would end the fight (add reinforcements first)"
        return None

    def join_blocker(self, c: dict, *, reset: bool) -> str | None:
        """Why the loaded sheet `c` can't join now (None = free to come in).

        Why the loaded sheet `c` can't join now (None = free to come in); `reset` judges them by their
        starting status instead of the saved one.
        """
        if any(o["name"] == c["name"] for o in self.chars):
            return "already in the fight"
        view = {**c, "current_status": c["starting_status"]} if reset else c
        if not standing(view):
            why = out_label(view).strip(" ()") or "out"
            return f"can't join: {why}" + ("" if reset else " (tick reset to bring them in)")
        return None

    def refresh_roster(self) -> None:
        """Redraw everything that lists fighters after the roster changed (without starting a new turn)."""
        names = [c["name"] for c in self.opponents()]
        if self.target_name not in [*names, SELF]:
            self.target_name = names[0] if names else None
        self.rebuild_targets()
        self.rebuild_actions()
        self.refresh_status()

    def leave(self, name: str) -> str | None:
        """Take a fighter out of the fight (fleeing). Returns the reason it was refused, or None."""
        if self.over:
            return "the fight is over"
        c = self.by_name(name)
        if reason := self.leave_blocker(c):
            return reason
        self.notify(f"{name} fled")  # a big event: a toast, whatever the log shows
        if self.remove_fighter(c):  # the actor left: the next fighter is up
            if not self.scenario_tick(next_up=False):
                self.begin_turn()
        else:
            self.refresh_roster()
            self.scenario_tick(next_up=False)  # the actor's turn starts again if play goes on (K)
        return None

    def roster_dirs(self) -> list[str]:
        """The folders the roster offers sheets from.

        The folders the roster offers sheets from: those of everyone who was ever in the fight, the fight's
        creature folder (a creature that fled can come back) and those of whoever is in it now.
        """
        dirs = set(self.sheet_dirs) | {os.path.dirname(os.path.abspath(c["_path"])) for c in self.chars}  # noqa: PTH100, PTH120  abspath: the user's spelling, `..` collapsed, no symlink followed
        if self.creature_dir and Path(self.creature_dir).is_dir():
            dirs.add(os.path.abspath(self.creature_dir))  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
        return sorted(dirs)

    def remove_fighter(self, c: dict) -> bool:
        """Take `c` out of the scene and the turn order (roster leave, or a successful flee), without any check.

        True if it was the actor's turn (self.turn then already points at the next fighter).
        """
        name = c["name"]
        R.leave_grid(c, self.chars)  # apart from everyone, off the map; both sheets stay symmetric
        for o in self.chars:
            if o is not c and R.forget_target(o, name):
                self.log_line(f"{o['name']} is no longer compelled to go after {name}", "dim")
        R.save_all(self.chars)
        if self.objectives is not None:
            self.sc.flee(c, self.sides)  # fled, or left through the roster: both count as getting away
        idx = self.order.index(name)
        self.order.pop(idx)
        self.chars.remove(c)
        self.init_keys.pop(name, None)
        self.last_action.pop(name, None)
        self.last_target.pop(name, None)
        self.log_line(f"- {name} leaves the fight", "bold magenta")
        if idx < self.turn:
            self.turn -= 1
        elif idx == self.turn:
            if self.order and idx >= len(self.order):  # the last in the order left: the order wraps
                self.round_due = True
            self.turn %= max(1, len(self.order))
            return True
        return False

    def spawn_creature(
        self, cid: str, place: Callable[[dict], tuple | None] | None = None
    ) -> tuple[str | None, str | None]:
        """Spawn a new instance of a common creature into the fight's folder and bring it in (`place`: join()'s).

        Returns (reason it was refused or None, the new creature's name).
        """
        if not self.creature_dir:
            return "no creature folder for this fight", None
        (c,) = R.spawn_creature(cid, self.creature_dir, [x["name"] for x in self.chars])
        self.log_line(f"+ spawned {c['name']} ({R.creature_type(c)})", "bold magenta")
        return self.join(c["_path"], reset=False, place=place), c["name"]

    def join(self, path: str, *, reset: bool, place: Callable[[dict], tuple | None] | None = None) -> str | None:
        """Bring a character into the fight (reinforcements): rolls initiative and slots them into the order.

        Returns the reason it was refused, or None. Joining a finished fight restarts it. `place(c)` (a wave): called
        once they are in the order, returns their cell (None: auto-placed), never the placement screen.
        """
        try:
            c = R.load(path)
        except SystemExit as e:
            return str(e)
        except (OSError, ValueError) as e:
            return f"can't read {path}: {e}"
        if reason := self.join_blocker(c, reset=reset):
            return reason
        self.sheet_dirs.add(os.path.dirname(os.path.abspath(path)))  # noqa: PTH100, PTH120  abspath: the user's spelling, `..` collapsed, no symlink followed
        if reset:
            c["current_status"] = copy.deepcopy(c["starting_status"])
        if self.over and self.next_up:  # the last actor already acted; the next in line is up once it resumes
            self.advance_turn()
        present = {o["name"] for o in self.chars}
        if R.st(c).get("pinned_by") not in present:  # stale pin from an earlier fight
            R.release_pin(c)
        R.st(c).setdefault("range", {})
        R.st(c).pop("position", None)  # a cell from an earlier fight means nothing here
        for o in self.chars:
            R.relate(c, o, "apart")  # arrives at a distance; use the range key to close in
        die, key = self.roll_initiative(c)
        pos = next((i for i, n in enumerate(self.order) if self.init_keys[n] < key), len(self.order))
        self.order.insert(pos, c["name"])
        self.chars.append(c)
        if pos <= self.turn:  # keep the current actor on the move
            self.turn += 1
        self.log_line(
            f"+ {c['name']} joins the fight: {fmt_initiative(die, key)}{' (reset)' if reset else ''}", "bold magenta"
        )
        self.log_line("Order: " + " > ".join(self.order))
        self.notify(f"{c['name']} joins")
        if place is not None:
            if (cell := place(c)) is not None:
                R.st(c)["position"] = list(cell)
            self.arrive(c)
        elif self.placement and self.panes_up():  # the user puts them on the map (the cursor starts by an exit)
            self.placing = True
            self.push_screen(PlacementScreen([c["name"]], entry=True), lambda _: self.arrive(c))
        else:
            self.arrive(c)
        return None

    def arrive(self, c: dict) -> None:
        """A joiner on the map.

        A joiner on the map: auto-placed unless the placement screen put them somewhere; sheets saved, and a
        finished fight resumes.
        """
        self.placing = False
        if R.position(c) is None:
            self.place_fighter(c)
            self.log_line(f"{c['name']} arrives at {R.fmt_cell(R.position(c))}")
        R.sync_ranges(self.chars)
        R.save_all(self.chars)
        if self.over:  # reinforcements arrive after the end: the fight resumes with the next fighter in line
            self.over = False
            self.query_one("#act", Button).disabled = False
            self.query_one("#dry", Button).disabled = False
            self.log_line("The fight resumes.", "bold green")
            self.begin_turn()
        else:
            self.refresh_roster()

    def action_cycle_range(self) -> None:
        """`r`: the range between the actor and the target moves to the next one."""
        t = self.selected_target()
        if self.over or t is None:
            return self.notify("Select an opponent as target first", severity="warning")
        nxt = R.RANGES[(R.RANGES.index(R.get_range(self.actor, t)) + 1) % len(R.RANGES)]
        try:
            R.set_range(self.actor, t, nxt, [o for o in self.chars if o is not self.actor and o is not t], self.grid)
        except ValueError as e:
            return self.notify(str(e), severity="warning")
        R.sync_ranges(self.chars)
        R.save_all(self.chars)
        self.log_line(f"Range {self.actor['name']} / {t['name']} set to {nxt}")
        self.rebuild_actions()
        self.refresh_status()
        return None

    def prepare(self) -> dict | None:
        """The selected action if it can be played now, else None (and a toast saying why)."""
        a = self.selected_action()
        if self.over or not a:
            return None
        reason = self.check(a, real=True)
        if reason:
            self.notify(f"{a['name']}: {reason}", severity="error")
            return None
        return a

    def do_action(self, *, dry: bool) -> None:
        """Act (`dry`: a dry run) with the selected action, target, object and destinations."""
        if self.thinking:
            return self.notify("The AI is still thinking", severity="warning")
        a = self.prepare()
        if not a:
            return None
        actor, target = self.actor, None if is_self(a) else self.selected_target()
        obj = self.chosen_object()
        compel_t = self.chosen_compel_target()
        if self.needs_compel_target(a) and compel_t is None:
            return self.notify(f"{a['name']}: needs a compel target (c)", severity="error")
        pool_before, traps_before = list(R.POOL), R.save_traps()
        fp = None if dry else self.fingerprint()  # the situation this move is chosen in
        if dry:
            actor, target = copy.deepcopy(actor), copy.deepcopy(target)
        scene = self.chars
        if dry:  # the whole scene is copied: interrupts touch third characters
            scene = copy.deepcopy(self.chars)
            by = {c["name"]: c for c in scene}
            actor = by[actor["name"]]
            target = by[target["name"]] if target else None
            compel_t = by[compel_t["name"]] if compel_t else None
        to, away = self.to_for(a), self.away if R.slipping(a) else None
        land = self.away if R.landing_action(a) else None
        before = None if dry or not self.animates() else R.fork(self.chars)  # where everyone was, for the motion
        if not dry:
            self.stall_before = self.stall_view()
        ev = R.resolve(
            actor,
            a,
            target,
            obj,
            self.rng,
            scene,
            compel_t,
            to=to,
            away=away,
            sides=self.sides,
            grid=self.grid,
            land=land,
            then=self.then_for(a),
        )
        if dry:
            R.cleanup(scene)  # on the copies: someone killed in the dry run is drawn as a body where they fell
            R.POOL[:] = pool_before  # drops and pick-ups of a dry run don't stick
            R.restore_traps(traps_before)  # nor traps it set off
        self._log_action(ev, actor, dry=dry)
        if dry:
            return self.refresh_map(scene, "dry run: where they would end up")
        return self._finish_action(ev, actor, a, fp, before)

    def _log_action(self, ev: dict, actor: dict, *, dry: bool) -> None:
        """do_action(): the turn in the log: the beat, the moves, the rolls, the checks and the flags."""
        tag = "DRY RUN (nothing changed; a real act re-rolls)" if dry else "ACT"
        self.log_line(f"[{tag}] {ev['beat']}", "yellow" if dry else "bold cyan")
        if mv := ev.get("moved"):
            self.log_line(f"   {actor['name']} moves {R.fmt_cell(mv['from'])} -> {R.fmt_cell(mv['to'])}")
        for k in ev.get("contests", []):
            self.log_line(
                f"   vs {k['vs']}: attack {fmt_roll(k['attack_roll'], k.get('attack_parts'))} "
                f"vs defense {fmt_roll(k['defense_roll'], k.get('defense_parts'))} "
                f"-> {'beaten' if k['margin'] > 0 else 'keeps them down'}"
            )
        if ev["result"] not in ("auto", "interrupted") and "contests" not in ev:
            self.log_line(
                f"   attack {fmt_roll(ev['attack_roll'], ev.get('attack_parts'))} "
                f"vs defense {fmt_roll(ev['defense_roll'], ev.get('defense_parts'))}"
            )
            dmg = "" if ev["result"] == "miss" else f", damage {ev['damage']}"
            self.log_line(f"   margin {ev['margin']} -> {ev['result']}{dmg}")
        if mv := ev.get("moved_after"):
            self.log_line(f"   {actor['name']} then moves {R.fmt_cell(mv['from'])} -> {R.fmt_cell(mv['to'])}")
        elif ev.get("then_blocked"):
            self.log_line(f"   no move after: {ev['then_blocked']}")
        self.log_checks(ev)
        for f in ev["flags"]:
            self.log_line(f"   ! {f}", "red")

    def _finish_action(self, ev: dict, actor: dict, a: dict, fp: tuple | None, before: list[dict] | None) -> None:
        """do_action(), a real act: the turn recorded and saved, then animated (when it is) before after_turn()."""
        self.memory.record(actor["name"], a["id"], fp)
        self.auto_streak = self.auto_streak + 1 if self.auto_acting else 0  # a user turn (or step) resets it
        self.summaries = []  # a played turn starts the group `s` copies
        self.summary_actor = actor["name"]
        self.log_summary(ev)
        self.last_target[actor["name"]] = self.target_name  # the selection they acted with
        R.save_all(self.chars, pool=True)
        self.cleanup()
        anim = (
            build_animation(ev, before, self.chars, self.grid, tileset=self.tileset, objects=R.POOL)
            if before is not None
            else []
        )
        calls = self.turn_callouts(ev, actor, a)
        if not anim:
            if calls:
                self.map_view().hold_callouts(calls)
            return self.after_turn(ev, actor)
        callout_frames(anim, calls)
        self.dest, self.away, self.away_mode = None, None, False  # the turn is over: no destination to show
        self.then, self.then_mode = None, False
        self.refresh_status()
        view = self.map_view()

        def done() -> None:
            if calls:
                view.hold_callouts(calls)  # before the next turn begins: its own turn replaces them
            self.after_turn(ev, actor)

        view.play(anim, done)
        return None

    def turn_callouts(self, ev: dict, actor: dict, a: dict | None = None) -> list:
        """The callouts of a played turn (mapview.callout_specs(), not yet placed).

        The callouts of a played turn (mapview.callout_specs(), not yet placed): with callouts on and the map
        showing; the actor's and the target's cells as they ended (a body where it fell), the hit in the actor's
        side colour.
        """
        view = self.map_view()
        if not self.callouts or view is None or not view.display or not (self.expanded or self.pane_shown()):
            return []

        def cell(name: str | None) -> tuple | None:
            c = next((x for x in self.chars if x["name"] == name), None)
            if c is None:
                return None
            return R.position(c) or (tuple(R.st(c)["died_at"]) if R.st(c).get("died_at") else None)

        colour = side_color(actor, self.sides, self.side_colors, palette_of(self.tileset))
        return callout_specs(ev, cell(actor["name"]), cell(ev.get("target")), colour, a)

    def after_turn(self, ev: dict, actor: dict) -> None:
        """The rest of a played turn, once its animation (if any) is over.

        The rest of a played turn, once its animation (if any) is over: one who fled leaves, the fight may end,
        else the next fighter's turn begins (and with it the auto-play delay).
        """
        if self.stall_before is not None:
            self.note_stall(self.stall_before)
            self.stall_before = None
        if ev.get("action"):
            self.recent.note(actor["name"], ev["action"])  # a real turn: recency for the AI's next pick
        if not self.panes_up():
            return None
        if ev.get("fled"):  # got away: out of the fight, and begin_turn ends it if that was the last rival
            self.notify(f"{actor['name']} fled")
            self.remove_fighter(actor)
            if self.scenario_tick(next_up=False):  # the turn already points at the next fighter
                return None
            return self.begin_turn()
        self.refresh_status()
        if self.scenario_tick(ended_turn=actor):
            return None
        if len(self.alive_chars()) <= 1:
            return self.finish()
        self.advance_turn()
        self.begin_turn()
        return None

    # ------------------------------------------------------------------ motion
    def animates(self) -> bool:
        """A played turn is animated: motion on (Z, --motion) and the map pane showing."""
        if not self.motion:
            return False
        view = self.map_view()
        return view is not None and view.display and (self.expanded or self.pane_shown())

    def motion_playing(self) -> bool:
        """A turn is being animated on the map."""
        view = self.map_view() if self.is_running else None
        return view is not None and view.playing

    def finish_motion(self) -> bool:
        """Finish a running animation at once (the real state drawn, the turn going on). False when none runs."""
        view = self.map_view() if self.is_running else None
        return view is not None and view.finish_motion()

    async def on_event(self, event: events.Event) -> None:
        """Any key or click finishes a running animation first, then does what it does.

        Any key or click finishes a running animation first, then does what it does (a click is seen here
        before the screen gets it, and again when it bubbles back up: by then nothing plays).
        """
        if isinstance(event, (events.Key, events.MouseDown)):
            if self.motion_playing():
                self.finish_motion()
            view = self.map_view() if self.is_running else None
            if view is not None and view.held:
                view.clear_callouts()  # any key or click clears the turn's callouts
        await super().on_event(event)

    def action_toggle_motion(self) -> None:
        """`Z`: animate turns on the map, or not (logged, in the sub-title; not saved)."""
        self.finish_motion()
        self.motion = not self.motion
        self.motion_said = True
        state = "on" if self.motion else "off"
        self.log_line(f"Motion: {state}", "magenta")
        self.notify(f"Motion {state}")
        self.update_subtitle()

    def log_summary(self, ev: dict) -> None:
        """The turn in plain words, without rolls or numbers: the line meant for the narrator."""
        self.summaries.append(f"[{ev['summary']}]")
        self.log_line(self.summaries[-1], SUMMARY_STYLE)

    def action_copy_summary(self) -> None:
        """Copy the narrator lines of the last played turn and of the skipped turns after it.

        Copy the narrator lines of the last played turn and of the skipped turns that followed it on their own
        (down, out cold), one per line, brackets included.
        """
        if not self.summaries:
            self.notify("No summary yet", severity="warning")
            return
        lines = list(self.summaries)
        if self.with_positions and (where := self.positions_line()):
            lines.insert(0, where)
        self.copy_to_clipboard("\n".join(lines))
        n = len(self.summaries)
        self.notify(
            ("Summary copied" if n == 1 else f"{n} summaries copied") + (" with positions" if len(lines) > n else "")
        )

    def positions_line(self) -> str:
        """Where the fighters are, in words (R.positions_prose()).

        In turn order, around the last played turn's actor.
        """
        by = {c["name"]: c for c in self.chars}
        chars = [by[n] for n in self.order if n in by]
        actor = next((c for c in chars if c["name"] == self.summary_actor), None)
        return R.positions_prose(chars, self.grid, actor)

    def action_toggle_positions(self) -> None:
        """`P`: copy the positions line with the summaries (`s`), or not."""
        self.with_positions = not self.with_positions
        state = "on" if self.with_positions else "off"
        self.log_line(
            f"With positions: {state} (s copies where everyone is first)"
            if self.with_positions
            else "With positions: off"
        )
        self.notify(f"With positions {state}")
        self.update_subtitle()

    def log_checks(self, ev: dict) -> None:
        """Log the checks of an outcome (pass-out, yield, nerve, compulsion resist): roll, needed, result."""
        for key, label, ok in (
            ("pass_out_check", "pass-out check (END)", "resisted"),
            ("yield_check", "yield check (NRV)", "resisted"),
            ("nerve_check", "nerve check", "passed"),
            ("resist_check", "compulsion resist check", "shaken off"),
        ):
            if ev.get(key):
                n = ev[key]
                what, good = ("steadying check (wants to yield)", "steadied") if n.get("yield") else (label, ok)
                self.log_line(
                    f"   {what}: {fmt_roll(n['roll'], n.get('parts'))} vs {n['needed']} "
                    f"-> {good if n['passed'] else 'FAILED'}"
                )

    def action_keys(self) -> None:
        """`?`: the keys screen (KeysScreen), over a modal screen with that screen's keys first.

        Touches no fight state. With the keys screen already up it steps aside (SkipAction), so that screen's own ?
        closes it. A priority binding (modal screens cut the app's other keys off), but a focused Input still types
        the ?.
        """
        if isinstance(self.screen, KeysScreen):
            raise SkipAction
        own = self.screen if isinstance(self.screen, ModalScreen) and getattr(self.screen, "HELP_GROUP", None) else None
        self.push_screen(KeysScreen(key_rows(self, own)))

    def action_copy_log(self) -> None:
        """ctrl+c copies the text selected in the log (it never quits: that's ctrl+q)."""
        if self.screen.get_selected_text():
            self.screen.action_copy_text()
            self.screen.clear_selection()
            self.notify("Copied")
        else:
            self.notify("Select some log text to copy (ctrl+q quits)")

    def action_act(self) -> None:
        """`x`: act (from the big map too, which gives the panes back)."""
        self.set_expanded(on=False)  # x and d work from the big map too, and bring the panes back
        self.do_action(dry=False)

    def action_dry_run(self) -> None:
        """`d`: dry run (from the big map too, which gives the panes back)."""
        self.set_expanded(on=False)
        self.do_action(dry=True)

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """The Act or Dry run button: act, or a dry run."""
        self.do_action(dry=ev.button.id == "dry")


# ---------------------------------------------------------------------------- scenarios

SCENARIO_EXCLUSIVE = "--scenario sets the map, the cells and the creatures"
FIGHTERS_PATH = paths.FIGHTERS  # the sheets the slot screen offers (--fighters DIR)


def scenario_raw(path: str | Path) -> dict:
    """A scenario file's record as written (balance.lint_scenario() lints this, not load_scenario()'s)."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def lint_scenario_file(path: str | Path) -> tuple[list[str], list[str]]:
    """balance.lint_scenario() of a file on disk (its own errors when it can't be read)."""
    try:
        data = scenario_raw(path)
    except (OSError, ValueError) as e:
        return [f"can't read the scenario ({e})"], []
    return B.lint_scenario(data, path)


def scenario_entries(folder: str | Path) -> list[dict]:
    """The scenarios of `folder` (R.scenario_catalog()), each loaded one linted.

    R.scenario_catalog(folder) with each loaded scenario linted: one with lint errors gets `error` (its first
    message) and stays listed, unusable. A missing folder raises SystemExit.
    """
    out = []
    for e in R.scenario_catalog(folder):
        entry = e
        if e["scenario"] is not None:
            errors, _ = lint_scenario_file(e["path"])
            if errors:
                entry = {**e, "error": errors[0]}
        out.append(entry)
    return out


def find_scenario(arg: str, folder: str | Path) -> str | None:
    """--scenario PATH|NAME: a file, else a scenario of `folder` whose file stem or `name` matches (any case)."""
    if Path(arg).is_file():
        return str(Path(arg).resolve())
    try:
        found = R.scenario_catalog(folder)
    except SystemExit:
        return None
    want = arg.lower()
    for e in found:
        name = (e["scenario"] or {}).get("name", "")
        if Path(e["path"]).stem.lower() == want or name.lower() == want:
            return str(Path(e["path"]).resolve())
    return None


def sheet_options(folder: str | Path) -> list[tuple[str, str]]:
    """The sheets the slot screen offers: (name, absolute path) of every sheet under `folder` that loads.

    The sheets the slot screen offers: (name, absolute path) of every sheet under `folder` (R.data_files() order)
    that loads; none for a missing folder.
    """
    out = []
    try:
        files = R.data_files(folder)
    except SystemExit:
        return out
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except OSError, ValueError:
            continue
        if isinstance(data, dict) and R.schema.load_error(data) is None:
            out.append((data["name"], str(f.resolve())))
    return out


def sheet_name(path: str | Path) -> str | None:
    """The `name` of the sheet in `path`, or None when it can't be read."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    return data.get("name") if isinstance(data, dict) else None


def preset_names(sc: dict) -> list[str]:
    """The names of the sheets a scenario's presets bring (creatures get unique names when spawned)."""
    return [n for f in sc["fighters"] if f.get("sheet") and (n := sheet_name(f["sheet"]))]


def scenario_setup(
    sc: dict,
    slot_files: Iterable[str],
    creature_dir: str | Path,
    grid: dict,
    sides: dict | None = None,
    *,
    lethal: dict | None = None,
    auto: Iterable[str] = (),
    env: str = "",
) -> tuple[list[dict], dict, dict, set, dict, str, str | None, list[str], dict]:
    """Everything a scenario (R.load_scenario()) puts in place, in the open fight.

    Everything a scenario (R.load_scenario()) puts in place, in the open fight (R.open_fight(creature_dir), a new
    folder, so everyone is fresh): the preset sheets and the slot sheets loaded, each preset creature spawned into
    `creature_dir` in file order, presets and slots with `at` on their cells, slots with a zone in it (nearest its
    centre first: the zone becomes their side's), the objects on their cells, then one save. Sides, lethality and
    AI from the presets and slots, `sides` / `lethal` / `auto` (the command line's) on top; the scene tags are the
    scenario's plus `env`. Returns (chars, sides, lethal, auto, zones, env, map_path, intro, refs), `refs` the
    presets' ids -> the names they got (objectives call them by id). ValueError when a cell can't be used or two
    fighters share a name.
    """
    slot_chars = [R.load(f) for f in slot_files]
    taken = [c["name"] for c in slot_chars] + preset_names(sc)
    zones = {}
    chars, placed, refs = _setup_chars(sc, slot_chars, creature_dir, taken)
    names = [c["name"] for c in chars]
    if len(set(names)) != len(names):
        dup = next(n for n in names if names.count(n) > 1)
        msg = f"{dup} is already in the scene"
        raise ValueError(msg)
    out_sides, out_lethal, out_auto = _setup_entries(placed, chars, grid)
    _setup_zones(placed, chars, grid, zones)
    for o in sc["objects"]:
        R.spawn_object(o["name"], at=o["at"], grid=grid)
    R.save_all(chars, pool=True)
    out_sides.update(sides or {})
    out_lethal.update(lethal or {})
    out_auto |= set(auto)
    tags = list(dict.fromkeys([*sc["tags"], *(t.strip() for t in env.split(",") if t.strip())]))
    intro = [f"Scenario: {sc['name']}"] + ([sc["briefing"]] if sc.get("briefing") else [])
    return chars, out_sides, out_lethal, out_auto, zones, ",".join(tags), sc["map_path"], intro, refs


def _setup_chars(sc: dict, slot_chars: list[dict], creature_dir: str | Path, taken: list) -> tuple[list, list, dict]:
    """The presets then the slots, for scenario_setup().

    scenario_setup(): the presets (sheets loaded, creatures spawned) then the slots; (chars, placed, refs),
    `placed` each fighter with its scenario entry.
    """
    chars, placed = [], []
    for f in sc["fighters"]:
        c = R.load(f["sheet"]) if f.get("sheet") else R.spawn_creature(f["creature"], creature_dir, taken)[0]
        taken.append(c["name"])
        chars.append(c)
        placed.append((c, f))
    refs = {f["id"]: c["name"] for c, f in placed if f.get("id")}
    for c, s in zip(slot_chars, sc["slots"], strict=False):
        chars.append(c)
        placed.append((c, s))
    return chars, placed, refs


def _setup_entries(placed: list, chars: list[dict], grid: dict) -> tuple[dict, dict, set]:
    """scenario_setup(): the entries' sides, lethality and AI; those with `at` put on their cells."""
    out_sides, out_lethal, out_auto = {}, {}, set()
    for c, e in placed:
        if e.get("side"):
            out_sides[c["name"]] = e["side"]
        if e.get("lethality"):
            out_lethal[c["name"]] = e["lethality"]
        if e.get("auto"):
            out_auto.add(c["name"])
        if e.get("at") is not None:
            R.place(c, e["at"], chars, grid)
    return out_sides, out_lethal, out_auto


def _setup_zones(placed: list, chars: list[dict], grid: dict, zones: dict) -> None:
    """The entries with a zone placed in it, for scenario_setup().

    scenario_setup(): the entries with a zone placed in it, nearest its centre first (the zone kept as their
    side's in `zones`).
    """
    for c, e in placed:  # the zones once every cell given is taken
        if e.get("zone") is None:
            continue
        rect = zone_rect(e["zone"][:2], e["zone"][2:])
        zones[e["side"]] = rect
        free = [x for x in zone_cells(rect, grid) if R.occupant(x, chars) is None]
        cell = nearest_zone_cell(rect, free)
        if cell is None:
            msg = f"the {e['side']} zone is full"
            raise ValueError(msg)
        R.place(c, cell, chars, grid)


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
            name = tpl["name"] if k == 1 else f"{tpl['name']} {k}"
        out.append(({"name": name, "side": f.get("side")}, f))
    for s in sc["slots"]:
        out.append(({"name": s["label"], "side": s.get("side")}, s))
    stubs = []
    for c, e in out:
        status = {"hp": 1, "max_hp": 1, "conditions": {}}
        if e.get("at") is not None:
            status["position"] = list(e["at"])
        stubs.append({**c, "current_status": status})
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


NBSP = "\u00a0"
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
        {**by_name.get(o["name"].lower(), {"name": o["name"], "tags": []}), "at": list(o["at"])} for o in sc["objects"]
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
    if 2 * grid["w"] > cols or grid["h"] > rows:
        text, _ = overview_text(grid, stubs, colors=colors, cols=max(1, cols), rows=max(1, rows), tileset=tileset)
        return text, False
    tint = {}
    for s in lit:
        col = colors.get(s["side"], NO_SIDE_COLOR) if s.get("side") else NO_SIDE_COLOR
        for cell in place_cells(s, grid):
            tint[cell] = Look(tint=col, share=SLOT_TINT)
    auto = {stub["name"] for stub, f in zip(stubs, sc["fighters"], strict=False) if f.get("auto", True)}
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
    colour, what it asks (goal_text()) and its `text`), Waves (when (wave_when()) and what arrives
    (wave_arrivals())), In the scene (the presets by side: names, AI or player) and Slots (label, side, place).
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


def sheet_card(path: str | Path | None) -> Text:
    """The slot screen's Fighter pane for the sheet in `path`.

    The slot screen's Fighter pane for the sheet in `path` (None: "(choose a sheet)"): the name, tier and style,
    the six stats, HP and stamina as a fight starts them (R.fresh_status()), initiative and speed, what they hold,
    and how many actions of their own. It only reads the file.
    """
    if path is None:
        return Text("(choose a sheet)", style="dim")
    name = Path(path).name
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return Text(f"can't read {name} ({e})", style="red")
    if err := R.schema.load_error(data):
        return Text(f"{name}: {err}", style="red")
    status = R.fresh_status(data)
    out = Text(end="")
    out.append(data["name"], style="bold")
    out.append(f"\n{data.get('tier') or '-'} · {data.get('style') or '-'}", style="dim")
    out.append("\n")
    for i, s in enumerate(STATS):  # a stat and its value never part on a narrow pane
        out.append(f"{'  ' if i else ''}{s}{NBSP}", style="bold")
        out.append(str(data["stats"][s]))
    out.append(
        f"\nHP{NBSP}{status['max_hp']} · stamina{NBSP}{status['max_stamina']}"
        f"\ninitiative{NBSP}{R.initiative_of(data)} · speed{NBSP}{R.speed(data)}"
    )
    if held := status.get("holding"):
        out.append(f"\nholding {held['name']}")
    n = len(data.get("actions") or [])
    out.append(f"\n{n} own action{'' if n == 1 else 's'}", style="dim")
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
        left = height - (grid["h"] + 2)
        if left >= min(need, BRIEF_MIN):
            return min(need, left)
    return max(3, min(need, height // 2))


def map_pane() -> MapView:
    """The scenario screens' map: a MapView that can't take focus (no cursor, no picks), drawn by its screen."""
    view = MapView(id="scnmap", classes="mappane")
    view.can_focus = False
    return view


class ScenarioPanes:
    """What the picker and the slot screen share: the map pane over a bottom pane.

    What the picker and the slot screen share: the map pane (#scnmap) over a bottom pane (`BOTTOM`, its id) in
    the right column (`RIGHT`). fit() sizes the bottom pane (bottom_rows()) for its text, then draws the map in what
    is left: map_text() at full size when it fits, else the overview; the map pane's title is the map's name and
    size.
    """

    RIGHT = BOTTOM = LEFT = ""
    LEFT_W = (20, 32)  # the left pane's width: 2/7 of the screen's, within these
    grid: dict | None = None
    bottom_text: Text | None = None

    def map_args(self) -> dict:
        """scenario_map()'s keywords (stubs, lit, colors) for the screen's scenario; None: nothing to draw."""
        raise NotImplementedError

    def fit(self) -> None:
        """Size the left column and the bottom pane for the screen, then draw the map."""
        try:
            left = self.query_one(f"#{self.LEFT}")
            right = self.query_one(f"#{self.RIGHT}")
            bottom = self.query_one(f"#{self.BOTTOM}")
        except NoMatches:
            return None
        lo, hi = self.LEFT_W
        width = max(lo, min(hi, self.size.width * 2 // 7))
        if self.size.width and left.styles.width != Scalar.parse(str(width)):
            left.styles.width = width
            return self.call_after_refresh(self.fit)  # the right column's new size first
        size = right.content_region.size
        if not size.width or self.bottom_text is None:
            return None
        need = text_lines(self.bottom_text.plain, max(1, size.width - 4)) + 2
        bottom.styles.height = bottom_rows(size.height, size.width, need, self.grid)
        self.call_after_refresh(self.draw_map)
        return None

    def draw_map(self) -> None:
        """Draw the scenario's map in the map pane (map_args()), titled with its name and size."""
        try:
            view = self.query_one("#scnmap", MapView)
        except NoMatches:
            return
        args = self.map_args() if self.grid is not None else None
        if args is None:
            view.border_title = ""
            view.update("")
            return
        size = view.content_region.size
        text, view.full = scenario_map(
            args.pop("sc"), self.grid, size.width, size.height, tileset=self.app.tileset, **args
        )
        view.update(text)
        view.border_title = f"{self.grid['name']}  {self.grid['w']}×{self.grid['h']}"

    def on_resize(self, _ev: events.Resize) -> None:
        """The terminal was resized: the panes are fitted again once laid out."""
        self.call_after_refresh(self.fit)


class ScenarioPickScreen(ScenarioPanes, Screen):
    """The scenario picker (fight.py with no sheets), in the fight screen's frame.

    The scenario picker (fight.py with no sheets), in the fight screen's frame: the `Scenarios` pane (an
    OptionList the height of the screen, two lines a scenario: the name, then the presets' sides and the slot count;
    broken ones dimmed "unusable"), and on the right the highlighted one's map (scenario_map(), its slots lit) over the
    `Briefing` pane (scenario_briefing(), scrolling). Enter (or a click) on a usable one opens the slot screen; on a
    broken one it says why and stays. Esc or ctrl+q quit (nothing written).
    """

    HELP_GROUP = "Scenario pick"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "play", "Play", tooltip="Fill the highlighted scenario's slots", priority=True),
        Binding("escape", "app.quit", "Quit"),
    ]
    RIGHT, BOTTOM, LEFT = "scnright", "scnbrief", "scnlist"
    CSS = """
    #scnpanes { height: 1fr; }
    #scnlist { width: 32; height: 1fr; }
    #scnright { width: 1fr; height: 1fr; }
    #scnbrief { height: auto; }
    #scnmsg { height: auto; color: $warning; padding: 0 1; }
    """

    def __init__(self, entries: list[dict], folder: str | Path | None = None) -> None:
        """Set up the picker on `entries` (scenario_entries()), files shown relative to `folder`."""
        super().__init__()
        self.entries = list(entries)
        self.folder = folder
        self.message = ""
        self.shown: Text | None = None  # the Briefing pane's text
        self.sub_title = "pick a scenario"

    def compose(self) -> ComposeResult:
        """The header, the scenarios list, the map over the briefing, the message line and the footer."""
        yield Header()
        with Horizontal(id="scnpanes"):
            ol = OptionList(*(self.label(e) for e in self.entries), id="scnlist", classes="pane")
            ol.border_title = "Scenarios"
            yield ol
            with Vertical(id="scnright"):
                yield map_pane()
                with VerticalScroll(id="scnbrief", classes="pane") as brief:
                    brief.border_title = "Briefing"
                    yield Static(id="scnbrieftext")
        yield Static(id="scnmsg")
        yield Footer()

    def label(self, e: dict) -> Text:
        """A scenario's two lines in the list: the name, then the presets' sides and the slot count."""
        file = map_file(e["path"], self.folder)
        if e.get("scenario") is None or e.get("error"):
            return Text(f"{file}\nunusable", style="dim")
        sc = e["scenario"]
        sides = list(dict.fromkeys(f["side"] for f in sc["fighters"] if f.get("side")))
        n = len(sc["slots"])
        out = Text(sc["name"], style="bold")
        out.append("\n" + " · ".join([*sides, f"{n} slot{'' if n == 1 else 's'}"]), style="dim")
        return out

    def on_mount(self) -> None:
        """The first usable scenario highlighted and the list focused."""
        ol = self.query_one("#scnlist", OptionList)
        usable = [i for i, e in enumerate(self.entries) if e.get("scenario") is not None and not e.get("error")]
        if self.entries:
            ol.highlighted = usable[0] if usable else 0
        ol.focus()
        self.say("")
        self.show()
        self.call_after_refresh(self.fit)
        self.app.ready = True

    @property
    def current(self) -> dict | None:
        """The highlighted catalog entry, or None."""
        i = self.query_one("#scnlist", OptionList).highlighted
        return self.entries[i] if i is not None and 0 <= i < len(self.entries) else None

    def show(self) -> None:
        """The highlighted entry in the map and Briefing panes."""
        e = self.current
        sc = e.get("scenario") if e is not None and not e.get("error") else None
        if e is None:
            self.grid, self.shown = None, Text("")
        elif sc is None:
            self.grid = None
            self.shown = Text(f"{map_file(e['path'], self.folder)}: can't use this scenario\n{e['error']}")
        else:
            self.grid = R.load_map(sc["map_path"])
            self.shown = scenario_briefing(sc, scenario_colors(sc, self.app.tileset))
        self.bottom_text = self.shown
        self.query_one("#scnbrieftext", Static).update(self.shown)
        self.query_one("#scnbrief").scroll_home(animate=False)
        self.fit()

    def map_args(self) -> dict | None:
        """The arguments of the map (scenario_map()) for the highlighted scenario, or None."""
        sc = (self.current or {}).get("scenario")
        if sc is None:
            return None
        return {"sc": sc, "lit": sc["slots"], "colors": scenario_colors(sc, self.app.tileset)}

    def say(self, text: str) -> None:
        """Show `text` on the message line (shown only when there is one)."""
        self.message = text
        msg = self.query_one("#scnmsg", Static)
        msg.update(text)
        if msg.display != bool(text):  # a line more or less for the panes
            msg.display = bool(text)
            self.call_after_refresh(self.fit)

    def on_option_list_option_highlighted(self, _ev: OptionList.OptionHighlighted) -> None:
        """A scenario highlighted: its map and briefing are shown."""
        self.say("")
        self.show()

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """Enter on a scenario: on to its slots."""
        self.play(self.entries[ev.option_index])

    def action_play(self) -> None:
        """Enter: on to the highlighted scenario's slots."""
        if (e := self.current) is not None:
            self.play(e)

    def play(self, e: dict) -> None:
        """The slot screen for the scenario `e` (a broken one says why)."""
        if e.get("scenario") is None or e.get("error"):
            self.say(f"can't use {map_file(e['path'], self.folder)}: {e['error']}")
            return
        self.app.push_screen(SlotScreen(e["scenario"], self.app.fighters, back=True))


class SlotScreen(ScenarioPanes, Screen):
    """A sheet per slot of the scenario `sc`, in the fight screen's frame.

    A sheet per slot of the scenario `sc`, in the fight screen's frame: the `Slots` pane (per slot its label, side
    and place over a Select of the sheets, `options` (name, path); `given` (the command line's) fill the first
    slots), and on the right the map (the focused slot's cell or zone lit, the presets and the sheets chosen for
    slots with a cell) over the `Fighter` pane (sheet_card() of the focused slot's sheet). A name a preset brings or
    another slot holds is refused ("<name> is already in the scene") and the slot emptied. Enter starts once every
    slot is filled (else "fill every slot first: ..."): the app exits with (scenario path, sheet paths). Esc goes back
    to the picker (`back`) or quits; nothing is written.
    """

    HELP_GROUP = "Slots"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "start", "Start", tooltip="Start the fight", priority=True),
        Binding("escape", "back", "Back", tooltip="Back to the scenarios (or quit)"),
    ]
    RIGHT, BOTTOM, LEFT = "slotright", "slotcard", "slotlist"
    LEFT_W = (28, 44)
    CSS = """
    #slotpanes { height: 1fr; }
    #slotlist { width: 44; height: 1fr; }
    .slot { height: auto; margin-bottom: 1; }
    .slot Select { width: 1fr; }
    #slotright { width: 1fr; height: 1fr; }
    #slotcard { height: auto; }
    #slotmsg { height: auto; color: $warning; padding: 0 1; }
    """

    def __init__(
        self, sc: dict, options: Iterable[tuple[str, str]], given: Iterable[str] = (), *, back: bool = False
    ) -> None:
        """Set up the slots of `sc` with the sheets `options`, the first slots filled from `given`."""
        super().__init__()
        self.sc = sc
        self.back_to = back
        self.options = list(options)
        known = {p for _, p in self.options}
        self.given = [str(Path(g).resolve()) for g in given]
        for g in self.given:
            if g not in known:
                self.options.append((sheet_name(g) or Path(g).stem, g))
        self.names = {p: n for n, p in self.options}
        self.presets = set(preset_names(sc))
        self.message = ""
        self.slot = 0  # the slot the Fighter pane and the map show (the focused one)
        self.sub_title = f"{sc['name']}: fill the slots"

    def compose(self) -> ComposeResult:
        """The header, the slots with their selects, the map over the fighter pane, the message line, the footer."""
        colors = scenario_colors(self.sc, self.app.tileset)
        yield Header()
        with Horizontal(id="slotpanes"):
            with VerticalScroll(id="slotlist", classes="pane") as pane:
                pane.border_title = "Slots"
                for i, s in enumerate(self.sc["slots"]):
                    with Vertical(classes="slot"):
                        line = Text(s["label"], style="bold")
                        if s.get("side"):
                            line.append("  ")
                            line.append(s["side"], style=f"bold {colors.get(s['side'], NO_SIDE_COLOR)}")
                        line.append("  " + place_text(s).replace(" ", NBSP), style="dim")  # wraps whole
                        yield Static(line, classes="slotline")
                        value = self.given[i] if i < len(self.given) else Select.NULL
                        yield Select(
                            [(n, p) for n, p in self.options], value=value, prompt="(choose a sheet)", id=f"slot{i}"
                        )
            with Vertical(id="slotright"):
                yield map_pane()
                card = Static(id="slotcard", classes="pane")
                card.border_title = "Fighter"
                yield card
        yield Static(id="slotmsg")
        yield Footer()

    def on_mount(self) -> None:
        """The map loaded and drawn, the first slot shown."""
        self.grid = R.load_map(self.sc["map_path"])
        self.say("")
        self.show()
        self.call_after_refresh(self.fit)
        self.app.ready = True

    def say(self, text: str) -> None:
        """Show `text` on the message line (shown only when there is one)."""
        self.message = text
        msg = self.query_one("#slotmsg", Static)
        msg.update(text)
        if msg.display != bool(text):
            msg.display = bool(text)
            self.call_after_refresh(self.fit)

    def picks(self) -> list:
        """The sheet path picked in each slot (Select.NULL when empty)."""
        return [self.query_one(f"#slot{i}", Select).value for i in range(len(self.sc["slots"]))]

    def show(self) -> None:
        """The focused slot's sheet in the Fighter pane, and the map."""
        if not self.sc["slots"]:
            self.bottom_text = sheet_card(None)
        else:
            value = self.picks()[self.slot]
            self.bottom_text = sheet_card(None if value is Select.NULL else value)
        self.query_one("#slotcard", Static).update(self.bottom_text)
        self.fit()

    def map_args(self) -> dict:
        """The arguments of the map (scenario_map()): the stubs named by the sheets picked, the focused slot lit."""
        stubs = scenario_stubs(self.sc)
        base = len(self.sc["fighters"])
        for i, v in enumerate(self.picks()):
            if v is not Select.NULL and v in self.names:
                stubs[base + i]["name"] = self.names[v]
        lit = [self.sc["slots"][self.slot]] if self.sc["slots"] else []
        return {"sc": self.sc, "stubs": stubs, "lit": lit, "colors": scenario_colors(self.sc, self.app.tileset)}

    def on_descendant_focus(self, ev: events.DescendantFocus) -> None:
        """A slot's select focused: it becomes the slot shown."""
        for node in ev.widget.ancestors_with_self:
            if isinstance(node, Select) and (node.id or "").startswith("slot"):
                i = int(node.id[4:])
                if i != self.slot:
                    self.slot = i
                    self.show()
                return

    def on_select_changed(self, ev: Select.Changed) -> None:
        """A sheet picked for a slot: refused when its name is already in the scene."""
        if ev.value is not Select.NULL and ev.select.value is not Select.NULL:
            name = self.names.get(ev.value)
            others = [
                self.names.get(v)
                for i, v in enumerate(self.picks())
                if f"slot{i}" != ev.select.id and v is not Select.NULL
            ]
            if name in self.presets or name in others:
                self.say(f"{name} is already in the scene")
                ev.select.clear()
            else:
                self.say("")
        self.show()

    def action_start(self) -> None:
        """Enter: the app exits with the scenario and the sheets once every slot is filled."""
        if any(s.expanded for s in self.query(Select)):
            raise SkipAction  # Enter picks in the open list
        picks = self.picks()
        empty = [s["label"] for s, v in zip(self.sc["slots"], picks, strict=False) if v is Select.NULL]
        if empty:
            self.say("fill every slot first: " + ", ".join(empty))
            return
        self.app.exit((self.sc["path"], [str(v) for v in picks]))

    def action_back(self) -> None:
        """`escape`: back to the picker, or quit."""
        if self.back_to:
            self.app.pop_screen()
        else:
            self.app.exit(None)


class ScenarioApp(App):
    """The scenario picker and the slot screen, run by main() before FightApp.

    The scenario picker and the slot screen, run by main() before FightApp (which needs its fighters when it is
    built), in the fight screen's frame (the header "Brawl" with the screen's purpose, rounded titled panes lit when
    focused, the footer). `entries` (scenario_entries()) for the picker, or `scenario` (a loaded one, with
    --scenario) to go straight to its slots with `given` (the command line's sheets). run() returns (scenario path,
    sheet paths), or None when quit (ctrl+q, or Esc). It writes nothing. ? lists the screen's keys and these.
    """

    HELP_GROUP = "Scenario screens"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+q", "quit", "Quit", priority=True),
        Binding("question_mark", "keys", "Keys"),
    ]
    CSS = """
    .pane { border: round $secondary; padding: 0 1; }
    .pane:focus, .pane:focus-within { border: round $warning; }
    .mappane { width: 1fr; height: 1fr; border: round $primary; padding: 0 1; content-align: center middle; }
    * { scrollbar-size-vertical: 1; }
    """

    def __init__(
        self,
        entries: list[dict] | None = None,
        fighters: Iterable[tuple[str, str]] = (),
        scenario: dict | None = None,
        given: Iterable[str] = (),
        folder: str | Path | None = None,
        *,
        tiles: str | None = None,
    ) -> None:
        """Set up the picker on `entries`, or the slots of `scenario` with `given`."""
        super().__init__()
        self.entries = list(entries or [])
        self.fighters = list(fighters)
        self.scenario = scenario
        self.given = list(given)
        self.folder = folder
        self.tileset = load_tileset(tiles or "dark")
        self.ready = False  # True once the first screen is up (for tests; the app never reads it)

    def on_mount(self) -> None:
        """The slot screen for --scenario, else the picker."""
        self.title = "Brawl"
        if self.scenario is not None:
            self.push_screen(SlotScreen(self.scenario, self.fighters, self.given))
        else:
            self.push_screen(ScenarioPickScreen(self.entries, self.folder))

    def key_groups(self) -> list[tuple[str, list[tuple[str, str]]]]:
        """The keys screen's groups here: the screen's keys, then General (this app's and the command palette)."""
        general = binding_rows(self, self.BINDINGS)
        if self.ENABLE_COMMAND_PALETTE:
            palette = Binding(self.COMMAND_PALETTE_BINDING, "command_palette", "Command palette")
            general.append((self.get_key_display(palette), "Command palette"))
        out = [("General", general)]
        if getattr(self.screen, "HELP_GROUP", None):
            out.insert(0, (self.screen.HELP_GROUP, binding_rows(self, type(self.screen).BINDINGS)))
        return out

    def action_keys(self) -> None:
        """`?`: the keys screen, with the current screen's keys first."""
        if isinstance(self.screen, KeysScreen):
            raise SkipAction
        self.push_screen(KeysScreen(self.key_groups()))


def _scenario_pairs(p: argparse.ArgumentParser, args: argparse.Namespace) -> dict:
    """run_scenario(): --side and --lethality as {"sides": {name: side}, "lethal": {name: level}}."""
    pairs = {}
    for raw, out_, check in (
        (args.side, pairs.setdefault("sides", {}), None),
        (args.lethality, pairs.setdefault("lethal", {}), AI.LETHALITY),
    ):
        for item in raw:
            name, eq, value = item.partition("=")
            if not eq:
                p.error(f"{item!r}: expected NAME=VALUE with the name of a fighter in this fight")
            if check and value not in check:
                p.error(f"{item!r}: lethality must be one of {', '.join(check)}")
            out_[name] = value.strip()
    return pairs


def run_scenario(p: argparse.ArgumentParser, args: argparse.Namespace, path: str | None, files: list[str]) -> int:
    """main() for a scenario: `path` (a scenario file; None: the picker), `files` the slot sheets given.

    Missing slots are asked for (ScenarioApp); then the fight's folder is opened, scenario_setup() and FightApp.
    """
    if path is None:  # the picker
        result = ScenarioApp(args.entries, sheet_options(args.fighters), folder=args.scenarios, tiles=args.tiles).run()
        if not result:
            return 0
        path, files = result
    sc = R.load_scenario(path)
    if len(files) > len(sc["slots"]):
        p.error(f"the scenario has {len(sc['slots'])} slots")
    presets = set(preset_names(sc))
    names = [sheet_name(f) for f in files]
    for f, n in zip(files, names, strict=True):
        if n is None:
            R.load(f)  # says why
        if n in presets or names.count(n) > 1:
            p.error(f"{n} is already in the scene")
    if len(files) < len(sc["slots"]):
        result = ScenarioApp(fighters=sheet_options(args.fighters), scenario=sc, given=files, tiles=args.tiles).run()
        if not result:
            return 0
        files = result[1]
    pairs = _scenario_pairs(p, args)
    stamp = f"{dt.datetime.now().astimezone():%Y-%m-%d_%H%M%S}"
    creature_dir = Path(args.logs) / stamp
    R.open_fight(creature_dir)
    grid = R.load_map(sc["map_path"])
    try:
        chars, sides, lethal, auto, zones, env, map_path, intro, refs = scenario_setup(
            sc, files, creature_dir, grid, pairs["sides"], lethal=pairs["lethal"], auto=args.auto, env=args.env
        )
    except ValueError as e:
        p.error(f"--scenario: {e}")
    names = {c["name"] for c in chars}
    for name in [*pairs["sides"], *pairs["lethal"], *args.auto]:
        if name not in names:
            p.error(f"{name!r}: not the name of a fighter in this fight")
    log_path = None if args.no_log else Path(args.logs) / f"{stamp}.txt"
    FightApp(
        chars,
        env,
        args.seed,
        log_path,
        creature_dir,
        sides=sides,
        lethal=lethal,
        auto=auto,
        delay=DELAY if args.delay is None else args.delay,
        map_path=map_path,
        placement=not args.auto_place,
        zones=zones,
        tiles=args.tiles,
        motion=args.motion == "on",
        callouts=args.callouts == "on",
        fold_blocked=True,
        intro=intro,
        scenario=sc["path"],
        scenario_name=sc["name"],
        objectives=OB.defaults(sc),
        waves=sc["waves"],
        scenario_state={"refs": refs},
    ).run()
    return 0


def delay_arg(text: str) -> float:
    """--delay: a finite number of seconds >= 0."""
    try:
        value = float(text)
    except ValueError as err:
        msg = f"{text!r} is not a number"
        raise argparse.ArgumentTypeError(msg) from err
    if not math.isfinite(value) or value < 0:
        msg = "must be a finite number >= 0"
        raise argparse.ArgumentTypeError(msg)
    return value


def unknown_entries(chars: list[dict], folder: str | Path) -> list[str]:
    """Names the open fight's state records that match no sheet.

    Names the open fight's state records that match no sheet: neither one loaded nor one in a folder the roster
    offers (the loaded sheets' folders and the fight's own, where a fighter who fled still has theirs).
    """
    names = {c["name"] for c in chars}
    dirs = {Path(c["_path"]).resolve().parent for c in chars} | {Path(folder).resolve()}
    for d in dirs:
        for f in d.glob("*.json"):
            with contextlib.suppress(OSError, ValueError, AttributeError):
                names.add(json.loads(f.read_text(encoding="utf-8")).get("name"))
    return sorted(n for n in R.FIGHT["status"] if n not in names)


def parser() -> argparse.ArgumentParser:
    """The command line's parser (built here so the manual's tests can read its options)."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="*", help="character sheets (with the creatures, at least 2)")
    p.add_argument(
        "--creature",
        action="append",
        default=[],
        metavar="ID",
        help="spawn a common creature (from data/common/creatures/) into the fight; repeat for more (two wolves: "
        "--creature wolf --creature wolf)",
    )
    p.add_argument("--common-creatures", help="folder (or one file) of common creatures")
    p.add_argument("--env", default="", help="comma-separated scene tags, e.g. wall,blinding")
    p.add_argument("--seed", type=int)
    p.add_argument(
        "--side",
        action="append",
        default=[],
        metavar="NAME=SIDE",
        help="put a fighter on a side for this fight (same side = allies for the AI); repeatable",
    )
    p.add_argument(
        "--lethality",
        action="append",
        default=[],
        metavar="NAME=LEVEL",
        help="how far the AI takes an enemy for this fighter: unconscious, down (default) or dead",
    )
    p.add_argument(
        "--auto",
        action="append",
        default=[],
        metavar="NAME",
        help="the AI plays this fighter (their turns play themselves; A toggles, p pauses); repeatable",
    )
    p.add_argument(
        "--delay",
        type=delay_arg,
        metavar="SECONDS",
        help=f"seconds before an AI-played turn is played (default {DELAY:g}; 0 = as fast as the screen "
        "can go); + and - change it during the fight",
    )
    p.add_argument(
        "--reset",
        action="store_true",
        help="with --resume: everyone back to their starting status and the ground emptied first (a new fight "
        "always starts fresh)",
    )
    p.add_argument("--common", help="folder (or one file) of common actions")
    p.add_argument("--logs", default=str(LOG_DIR), help="folder for fight logs (default: data/logs/)")
    p.add_argument("--no-log", action="store_true", help="don't write a log file")
    p.add_argument(
        "--resume",
        metavar="DIR",
        help="go on with a fight: its folder (data/logs/<date>_<time>/). Its sheets, sides, lethality, scene "
        "tags, AI-played fighters, map and deploy zones come back (fight.settings), the log goes on "
        "in the same file; --side, --lethality, --env, --delay, --map and --zone given too win, "
        "--auto adds, and sheet files given too join",
    )
    p.add_argument(
        "--map",
        help="the map file (default: the map picker, else data/maps/arena.json; with --resume, the "
        "fight's own). Cells given with --place / --zone are this map's (without it, the "
        "default arena's)",
    )
    p.add_argument(
        "--maps",
        metavar="DIR",
        default=str(R.MAPS_PATH),
        help="the folder the map picker lists (default: data/maps/). The picker is shown for "
        "a fresh fight without --map, --place or --zone when it holds two or more usable maps; with "
        "one, that map is used",
    )
    p.add_argument(
        "--place",
        action="append",
        default=[],
        metavar="NAME=X,Y",
        help="put a fighter on a cell before the fight starts; repeatable. Whoever is still unplaced is "
        "placed on the placement screen (a auto-places, sides on opposite halves)",
    )
    p.add_argument(
        "--zone",
        action="append",
        default=[],
        metavar="SIDE=X1,Y1,X2,Y2",
        help="a deploy zone: the side's fighters are placed in this rectangle (two opposite corners, cells "
        "included), filled from its centre; repeatable, saved with the fight",
    )
    p.add_argument(
        "--motion",
        choices=("on", "off"),
        default="on",
        help="animate each turn on the map: moves, flights, hits (default on; Z toggles it; any key "
        "finishes an animation)",
    )
    p.add_argument(
        "--callouts",
        choices=("on", "off"),
        default="on",
        help="short labels on the map after each turn: the action next to the actor, what happened over "
        "the target (default on; any key clears them)",
    )
    p.add_argument(
        "--auto-place", action="store_true", help="no placement screen: unplaced fighters are auto-placed (joiners too)"
    )
    p.add_argument(
        "--tiles",
        metavar="NAME|PATH",
        help=f"how the map is drawn: a tileset of data/tiles/ ({', '.join(TILESETS)}) or a tileset file "
        "(default: dark or light, following the theme; ascii for terminals and fonts without "
        "box-drawing or braille characters)",
    )
    p.add_argument(
        "--scenario",
        metavar="PATH|NAME",
        help="start a scenario: a file, or the file stem or name of one in --scenarios DIR. The sheets "
        "given fill its slots in order (the slot screen asks for the rest); not with --resume, "
        "--map, --place, --zone or --creature",
    )
    p.add_argument(
        "--scenarios",
        metavar="DIR",
        default=str(R.SCENARIOS_PATH),
        help="the folder of scenarios (default: data/scenarios/); fight.py with no sheets opens a picker of them",
    )
    p.add_argument(
        "--fighters",
        metavar="DIR",
        default=str(FIGHTERS_PATH),
        help="the sheets the slot screen offers (default: data/fighters/)",
    )
    return p


def _apply_paths(p: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """main(): --tiles checked, --common and --common-creatures set."""
    if args.tiles:
        try:
            load_tileset(args.tiles)
        except SystemExit as e:
            p.error(f"--tiles: {e}")
    if args.common:
        R.COMMON_PATH = R.Path(args.common)
    if args.common_creatures:
        R.COMMON_CREATURES_PATH = R.Path(args.common_creatures)


def _main_scenario(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --scenario: the file found, loaded and linted, then run_scenario()."""
    if args.resume or args.map or args.place or args.zone or args.creature:
        p.error(SCENARIO_EXCLUSIVE)
    path = find_scenario(args.scenario, args.scenarios)
    if path is None:
        p.error(f"--scenario {args.scenario!r}: no such file, nor a scenario of that name in {args.scenarios}")
    try:
        R.load_scenario(path)
    except SystemExit as e:
        p.error(f"--scenario: {e}")
    errors, _ = lint_scenario_file(path)
    if errors:
        p.error(f"--scenario {args.scenario!r}:" + "".join(f"\n  {e}" for e in errors))
    return run_scenario(p, args, path, list(args.files))


def _main_picker(p: argparse.ArgumentParser, args: argparse.Namespace) -> int | None:
    """main() with no sheets, creatures or --resume: the scenario picker's result (None: no picker, go on)."""
    try:
        args.entries = scenario_entries(args.scenarios)
    except SystemExit:
        args.entries = []
    if any(e["scenario"] is not None and not e["error"] for e in args.entries):
        return run_scenario(p, args, None, [])
    return None


def _default_settings() -> dict:
    """main(): the settings of a fresh fight (what load_settings() gives back for a resumed one)."""
    return {
        "sheets": [],
        "sides": {},
        "lethal": {},
        "env": "",
        "auto": [],
        "delay": DELAY,
        "map": None,
        "zones": {},
        "scenario": None,
        "scenario_name": None,
        "objectives": None,
        "waves": [],
        "scenario_state": None,
    }


def _resume_settings(args: argparse.Namespace) -> dict:
    """main() with --resume: the fight's settings; args.files becomes its sheets still there, then the given ones."""
    saved = load_settings(args.resume)
    found = []
    for f in saved["sheets"]:
        # the folder may have moved: try the sheet next to the settings, then by name in the fighters folder
        # (a fight recorded before the sheets moved to data/fighters/ finds them there)
        alt = next(
            (str(a) for a in (Path(args.resume) / Path(f).name, Path(args.fighters) / Path(f).name) if a.is_file()),
            None,
        )
        if Path(f).exists() or alt:
            found.append(f if Path(f).exists() else alt)
        else:
            print(f"--resume: {f} is gone, going on without it", file=sys.stderr)
    known = {os.path.abspath(f) for f in found}  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
    args.files = found + [f for f in args.files if os.path.abspath(f) not in known]  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
    return saved


def _open_main_fight(args: argparse.Namespace) -> tuple[Path, str]:
    """main(): the fight's folder (a new one, or --resume's) opened, --reset applied; its folder and log stamp."""
    stamp = f"{dt.datetime.now().astimezone():%Y-%m-%d_%H%M%S}"
    creature_dir = Path(args.logs) / stamp  # the fight's folder, next to its log, and where its state is kept
    if args.resume:  # the same folder and log file
        creature_dir = Path(args.resume)
        args.logs, stamp = str(creature_dir.parent), creature_dir.name
    R.open_fight(creature_dir)  # a new folder has no state: a new fight is fresh
    if args.reset and args.resume:  # everyone back to their starting status, nothing on the ground
        R.FIGHT["status"].clear()
        R.FIGHT["legacy"] = False  # an old fight's leftovers don't count either
        R.POOL.clear()
        R.clear_traps()  # every trap live and unseen again
        R.save_pool()
    elif args.reset:
        print("--reset: a new fight always starts fresh (it only means something with --resume)", file=sys.stderr)
    return creature_dir, stamp


def _main_chars(p: argparse.ArgumentParser, args: argparse.Namespace, creature_dir: Path) -> list[dict]:
    """main(): the sheets loaded and the creatures spawned, checked for a fight that can go on."""
    chars = [R.load(f) for f in args.files]
    if len({c["name"] for c in chars}) != len(chars):
        p.error("character names must be unique")
    if args.resume:
        for name in unknown_entries(chars, creature_dir):
            print(f"{R.STATE}: no sheet named {name} (renamed?), its entry is kept", file=sys.stderr)
    templates = [R.creature_template(cid) for cid in args.creature]  # unknown id: exits with the known ones
    if sum(not R.fixed(c) for c in chars + templates) < MIN_FIGHTERS:  # a trap doesn't make a fight
        p.error("need at least two characters")
    for cid in args.creature:
        chars += R.spawn_creature(cid, creature_dir, [c["name"] for c in chars])
    if sum(not R.dead(c) and not R.fixed(c) for c in chars) < MIN_FIGHTERS or not any(
        standing(c) and not R.fixed(c) for c in chars
    ):
        p.error("the fight is already over: fewer than two characters alive, or nobody standing (use --reset)")
    return chars


def _main_pairs(
    p: argparse.ArgumentParser, args: argparse.Namespace, saved: dict, chars: list[dict]
) -> tuple[dict, dict]:
    """main(): the sides and the lethality, saved ones overridden by --side and --lethality."""
    sides, lethal = dict(saved["sides"]), dict(saved["lethal"])
    for raw, out_, check in ((args.side, sides, None), (args.lethality, lethal, AI.LETHALITY)):
        for item in raw:
            name, _, value = item.partition("=")
            if not _ or name not in {c["name"] for c in chars}:
                p.error(f"{item!r}: expected NAME=VALUE with the name of a fighter in this fight")
            if check and value not in check:
                p.error(f"{item!r}: lethality must be one of {', '.join(check)}")
            out_[name] = value.strip()
    return sides, lethal


def _main_map(p: argparse.ArgumentParser, args: argparse.Namespace, saved: dict) -> tuple[str | None, list | None]:
    """main(): the map's path (None: the default arena) and the map picker's catalog (None: no picker)."""
    map_path = os.path.abspath(args.map) if args.map else saved["map"]  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
    if map_path and not args.map and not Path(map_path).exists():
        print(f"--resume: the map {map_path} is gone, going on in the default arena", file=sys.stderr)
        map_path = None
    catalog = None  # the map picker's maps: a fresh fight with no map and no cells given
    if not (args.map or args.resume or args.place or args.zone):
        try:
            found = R.map_catalog(args.maps)
        except SystemExit as e:
            p.error(f"--maps: {e}")
        usable = [m for m in found if m["grid"] is not None]
        if not usable:
            p.error(f"no usable map in {args.maps}" + "".join(f"\n  {m['error']}" for m in found))
        if len(usable) == 1:
            path = usable[0]["path"]
            map_path = None if os.path.abspath(path) == os.path.abspath(R.DEFAULT_MAP) else os.path.abspath(path)  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
        else:
            catalog = found
    return map_path, catalog


def _main_zones(
    p: argparse.ArgumentParser, args: argparse.Namespace, saved: dict, grid: dict, *, chars: list[dict], sides: dict
) -> dict:
    """main(): the deploy zones, the resumed fight's that still fit, then --zone's."""
    zones = {}
    for side, rect in saved["zones"].items():  # a resumed fight's zones, unless the map changed under them
        if zone_problem(side, rect, grid, [], sides) is None:
            zones[side] = rect
        else:
            print(f"--resume: the {side} zone doesn't fit {grid['name']}, going on without it", file=sys.stderr)
    for item in args.zone:  # given ones win, side by side
        try:
            side, rect = parse_zone(item)
        except ValueError as e:
            p.error(f"--zone {item!r}: {e}")
        if why := zone_problem(side, rect, grid, chars, sides):
            p.error(f"--zone {item!r}: {why}")
        zones[side] = rect
    return zones


def _main_place(
    p: argparse.ArgumentParser, args: argparse.Namespace, chars: list[dict], names: set, grid: dict
) -> None:
    """main(): --place's fighters put on their cells (and saved)."""
    for item in args.place:
        name, _, cell = item.partition("=")
        if not _ or name not in names:
            p.error(f"--place {item!r}: expected NAME=X,Y with the name of a fighter in this fight")
        try:
            R.place(next(c for c in chars if c["name"] == name), R.parse_cell(cell), chars, grid)
        except (SystemExit, ValueError) as e:
            p.error(f"--place {item!r}: {e}")
    if args.place:
        R.save_all(chars)


def main() -> int:
    """The fight screen's command line: a scenario, the picker, or a fight of the sheets given."""
    p = parser()
    args = p.parse_args()
    _apply_paths(p, args)
    if args.scenario:
        return _main_scenario(p, args)
    if not args.files and not args.creature and not args.resume:
        picked = _main_picker(p, args)
        if picked is not None:
            return picked
    saved = _default_settings()
    if args.resume:
        saved = _resume_settings(args)
    if len(args.files) + len(args.creature) < MIN_FIGHTERS:
        p.error("need at least two characters")
    creature_dir, stamp = _open_main_fight(args)
    chars = _main_chars(p, args, creature_dir)
    log_path = None
    if not args.no_log:
        log_path = Path(args.logs) / f"{stamp}.txt"
    sides, lethal = _main_pairs(p, args, saved, chars)
    names = {c["name"] for c in chars}
    for name in args.auto:
        if name not in names:
            p.error(f"--auto {name!r}: not the name of a fighter in this fight")
    auto = {n for n in saved["auto"] if n in names} | set(args.auto)  # a saved name no longer here is dropped
    map_path, catalog = _main_map(p, args, saved)
    grid = R.load_map(map_path)
    zones = _main_zones(p, args, saved, grid, chars=chars, sides=sides)
    _main_place(p, args, chars, names, grid)
    FightApp(
        chars,
        args.env or saved["env"],
        args.seed,
        log_path,
        creature_dir,
        sides=sides,
        lethal=lethal,
        auto=auto,
        delay=saved["delay"] if args.delay is None else args.delay,
        map_path=map_path,
        placement=not args.auto_place,
        zones=zones,
        maps=catalog,
        maps_folder=args.maps,
        tiles=args.tiles,
        motion=args.motion == "on",
        callouts=args.callouts == "on",
        fold_blocked=True,
        scenario=saved["scenario"],
        scenario_name=saved["scenario_name"],
        objectives=saved["objectives"],
        waves=saved["waves"],
        scenario_state=saved["scenario_state"],
    ).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
