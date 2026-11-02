#!/usr/bin/env python3
"""Interactive turn loop (Textual) on top of fights.engine.resolve.

    uv run fight <setting>/fighters/a.json <setting>/fighters/b.json [--creature wolf ...] [--env wall,blinding] [--seed N]
    uv run fight --resume data/logs/<date>_<time> [--reset]
    uv run fight --scenario dogs_in_the_alley [<setting>/fighters/a.json ...]
    uv run fight                                  (nothing to play: the start menu)

Rolls initiative, then cycles through the fighters in order. Each turn: pick a target and an
action (details shown while you browse), then Act (saves, next turn) or Dry run (shows the
outcome, changes nothing). Ends when one or fewer fighters have HP left. Quit with ctrl+q; ctrl+c copies the log text selected with the mouse.
Every fight has its folder, data/logs/<date>_<time>/ (--logs DIR sets where): the log is written there as log.txt,
and narration.txt keeps only the narrator lines, one paragraph per round (--no-log writes neither); spawned creatures
(--creature, or the roster) get their own sheets there. That folder also keeps the fight's settings (fight.settings:
who is in it, sides, lethality, scene tags, AI-played fighters, the round) and its state (fight.state: everyone's
status and the ground; sheet files are never written), so `--resume data/logs/<date>_<time>` goes on with the
same fight (an older fight's data/logs/<date>_<time>.txt is moved into it as log.txt). Fighters marked auto (--auto NAME, A, or the sides screen) are played by the AI: p pauses, . steps;
--delay SECONDS sets the pause before an AI turn is played (+ faster, - slower).
The map pane (m) shows the room through a window: with it focused, arrows/hjkl move the cursor over the cells the
actor can reach (the window follows), Enter (or a click) sets where they move before acting, Esc stays; w picks where
a slipping-away action ends. H J K L / shift+arrows, PgUp/PgDn and the wheel pan, c recentres on the actor, [ and ]
jump between fighters, z shows the whole map (overview); M gives the map the whole screen. v orders a big fight's
status table. ? lists every key in groups (the footer shows only those of every turn). Unplaced fighters (and
joiners) are put on the map on a placement screen (--place NAME=X,Y, --auto-place; --zone SIDE=X1,Y1,X2,Y2 or z
there gives a side a deploy zone). A fresh fight started without --map, --place or --zone first shows a map picker
(the maps of --maps DIR, default <setting>/maps/; Enter picks, Esc takes the arena) and everyone is placed fresh on the map
picked; cells given with --place / --zone are cells of the default arena unless --map is given. A recorded cell
that doesn't fit the fight's map (off it, on a wall, taken) is dropped and that fighter placed again.
A scenario (<setting>/scenarios/*.json: a map, fighters and creatures on their cells, objects, slots) starts with
--scenario PATH|NAME, the sheets given filling its slots (a slot screen asks for the rest). A campaign (--campaign
PATH|NAME, of --campaigns DIR) is a party through a branching line of scenarios. fight.py with nothing to play (no
sheets, --creature, --resume, --scenario, --tournament or --campaign) opens the start menu: go on with a saved fight,
tournament or campaign of --logs DIR, or a new fight (sheets of --fighters DIR, common creatures), scenario (a picker
of --scenarios DIR), tournament (--tournaments DIR) or campaign (--campaigns DIR); the menu comes back when it ends.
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
from fights.engine import campaign as C
from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import filenames as FN
from fights.engine import objectives as OB
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine.steps import query as Q
from fights.engine import narration as N
from fights.engine import tournament as T
from fights.engine.state import copy_status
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

from fights.ui.fight.text import (  # re-exported: F.fmt_roll, F.out_label, ...
    SELF,
    SUMMARY_STYLE,
    fmt_parts,
    fmt_roll,
    fmt_initiative,
    obj_label,
    out_label,
    is_self,
    groups_text,
    REQUIRES_FLAGS,
    risk_text,
    terrain_risks,
    requires_text,
    obj_details,
)

from fights.ui.fight.map import (  # re-exported: F.LEGEND_LINES, ...
    APART_CELLS,
    LEGEND_LINES,
    RULER_MIN,
    SIGHT_MEMO,
    Board,
)

from fights.ui.fight.log import (
    log_pane,  # re-exported: F.StripLog, F.STRIP_ROWS, ...
    LOG_FILE,
    NARRATION_FILE,
    STRIP_KEEP,
    old_log,
    STRIP_ROWS,
    STRIP_SIZES,
    LogStrip,
    SelectableLog,
    StripLog,
)

from fights.ui.fight.roster import (  # re-exported: F.Roster, F.meter, ...
    BIG_FIGHT,
    HP_COLORS,
    METER_BG,
    METER_W,
    ROSTER_BG,
    ROSTER_NAME_MIN,
    STATUS_ORDERS,
    Roster,
    RosterPane,
    meter,
    pack,
    status_order,
)

from fights.ui.fight.actions import (  # re-exported: F.Selector, F.TurnPanel, ...
    Selector,
    TurnPanel,
    _detail_head,
    _detail_contest,
)

from fights.ui.fight.auto import (  # re-exported: F.AUTO_ROUNDS, ...
    AUTO_ROUNDS,
    DELAYS,
    MIN_DELAY,
    REPEAT_STEP,
    AutoPlay,
)

from fights.ui.fight.layout import (  # re-exported: F.MAP_MIN, F.screen_layout, ...
    DETAIL_MIN_W,
    DETAIL_STACKED,
    LOG_MAX,
    LOG_MIN,
    LOG_SHARE,
    MAP_MIN,
    SIDE_MAX,
    SIDE_MIN,
    SIDE_SHARE,
    TURN_MAX,
    TURN_MIN,
    TURN_SHARE,
    WORK_MIN,
    WORK_SHARE,
    screen_layout,
)

from fights.ui.fight.keys import FIGHT_PANELS
from fights.ui.panels import Panel, PanelKeys, focus_panel, hidden_message, panel_bindings, title_with_key
from fights.ui.fight.panes import (  # re-exported: F.RightPane
    RightPane,
)
from fights.ui.ticks import Tick  # re-exported: F.Tick (the sides screen's AI boxes)

if TYPE_CHECKING:
    from fights.engine.events import Outcome
    from textual import events
    from collections.abc import Callable, Iterable, Sequence

    from textual.selection import Selection

LOG_DIR = paths.LOGS
DELAY = 0.8  # default seconds between an auto fighter's pick showing and it being played, so the log can be followed
MIN_CELLS = 10  # the placement screen's map window is never smaller than this many cells either way
FOOT_MARK = "▒▒"  # the placement screen: a big fighter's footprint under the cursor (its cells but the cursor's)
MIN_FIGHTERS = 2  # a fight needs at least this many fighters who can fight (a trap doesn't count)
ZONE_NUMS = 4  # a deploy zone's numbers: X1,Y1,X2,Y2 (two opposite corners)
MAP_MIN_ROWS = 30  # under this many rows (or NARROW columns) the map starts hidden (m shows it)


SETTINGS = "fight.settings"  # in the fight's folder; not *.json, so nothing takes it for a sheet
SETTINGS_VERSION = 2  # sides, lethal, auto and scenario_state by fighter id; a file without "version" holds names


def load_settings(folder: str | Path) -> dict:
    """A fight folder's saved settings.

    A fight folder's saved settings: {sheets (absolute paths), sides, lethal, attitude, env, auto, delay, map, zones,
    scenario, scenario_name}. One without `attitude` has no attitude override. A file
    from before `auto` was saved loads with no auto fighters, one from before `delay` with the default delay, one
    from before `map` on the default arena (None), one from before `zones` with no deploy zones, one from before
    `scenario` with none (None), one from before scenario objectives with no `objectives` / `waves` /
    `scenario_state` (None: the fight ends as one without a scenario), one from before `round` in round 1. One
    without `version` keys its fighters by name: `sides`, `lethal`, `auto` and `scenario_state` are translated to
    ids (R.name_index(folder); a name it doesn't know is dropped).
    """
    path = Path(folder) / SETTINGS
    data = R.read_json(
        path,
        [
            (
                FileNotFoundError,
                lambda _e: f"{folder}: no {SETTINGS} (not a fight folder, or a fight from before settings were saved)",
            ),
            (ValueError, lambda e: f"{path}: invalid JSON ({e})"),
        ],
    )
    if "version" not in data:
        data = _settings_ids(data, R.name_index(folder))
    return {
        "sheets": list(data.get("sheets", [])),
        "sides": dict(data.get("sides", {})),
        "lethal": dict(data.get("lethal", {})),
        "attitude": dict(data.get("attitude") or {}),
        "env": str(data.get("env", "")),
        "auto": list(data.get("auto", [])),
        "delay": data.get("delay", DELAY),
        "map": data.get("map"),
        "scenario": data.get("scenario"),
        "scenario_name": data.get("scenario_name"),
        "objectives": data["objectives"] if isinstance(data.get("objectives"), list) else None,
        "waves": list(data.get("waves") or []) if isinstance(data.get("waves"), list) else [],
        "scenario_state": data.get("scenario_state") if isinstance(data.get("scenario_state"), dict) else None,
        "round": data["round"] if isinstance(data.get("round"), int) and data["round"] >= 1 else 1,
        "zones": {  # as written: a 5th number is the zone's level (the map turns them into cells: _main_zones())
            str(s): (*zone_rect(r[:2], r[2:4]), *r[4:])
            for s, r in dict(data.get("zones") or {}).items()
            if isinstance(r, list) and len(r) in {ZONE_NUMS, ZONE_NUMS + 1} and all(isinstance(v, int) for v in r)
        },
    }


def _settings_ids(data: dict, index: dict[str, str]) -> dict:
    """load_settings(): a settings file written with names (no `version`), its fighters by id through `index`."""
    out = dict(data)
    for key in ("sides", "lethal", "attitude"):
        out[key] = {index[n]: v for n, v in dict(data.get(key) or {}).items() if n in index}
    out["auto"] = [index[n] for n in data.get("auto") or [] if n in index]
    if isinstance(data.get("scenario_state"), dict):
        out["scenario_state"] = OB.migrate_state(data["scenario_state"], index)
    return out


# ---------------------------------------------------------------------------- deploy zones and the status order


def zone_rect(a: Sequence[int], b: Sequence[int]) -> tuple:
    """The rectangle (x1, y1, x2, y2) with corners `a` and `b`, any order, x1 <= x2 and y1 <= y2."""
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))


def level_first(cells: Iterable[tuple[int, int]], grid: dict, z: int = 0) -> list:
    """The cells of level `z` among `cells` (auto-placement starts there: FightApp.start_level()), else all of them."""
    cells = list(cells)
    return [x for x in cells if R.level_of(x, grid) == z] or cells


def pairs(rect: Sequence[int]) -> tuple:
    """A zone's two corners: (x1, y1), (x2, y2)."""
    return tuple(rect[:2]), tuple(rect[2:4])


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


def nearest_zone_cell(rect: tuple, free: Iterable[tuple[int, int]], n: int = 1) -> tuple | None:
    """The cell of `free` inside the zone nearest its centre, or None.

    The cell of `free` inside the zone nearest its centre (a side fills its zone outward from the middle,
    compactly), or None. `n`: the cells are the top-left of an n x n footprint, all of which must be in the zone.
    """
    cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    inside = [x for x in free if all(in_zone(y, rect) for y in R.square(tuple(x), n))]
    return min(
        inside,
        key=lambda x: (max(abs(x[0] - cx), abs(x[1] - cy)), abs(x[0] - cx) + abs(x[1] - cy), x[1], x[0]),
        default=None,
    )


def parse_zone(text: str) -> tuple[str, tuple]:
    """--zone SIDE=X1,Y1,X2,Y2[,LEVEL] -> (side, rectangle as written: R.zone_to_cells() makes it cells); ValueError."""
    side, eq, rest = text.partition("=")
    side = side.strip()
    if not eq or not side:
        msg = "expected SIDE=X1,Y1,X2,Y2 with the side's name"
        raise ValueError(msg)
    try:
        nums = [int(v) for v in rest.split(",")]
    except ValueError:
        nums = []
    if len(nums) not in {ZONE_NUMS, ZONE_NUMS + 1}:
        msg = "expected SIDE=X1,Y1,X2,Y2 (four whole numbers, two opposite corners; a fifth: the level)"
        raise ValueError(msg)
    return side, (*zone_rect(nums[:2], nums[2:4]), *nums[4:])


def zone_problem(side: str, rect: tuple, grid: dict, chars: list[dict], sides: dict | None = None) -> str | None:
    """Why the zone can't take its side.

    Why the zone can't take its side: a corner off the map, or fewer cells to stand on than the side has living
    fighters.
    """
    a, b = pairs(rect)
    if a not in grid["cells"] or b not in grid["cells"] or R.level_of(a, grid) != R.level_of(b, grid):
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


def map_file(path: str, folder: str | Path | None = None) -> str:
    """A map's file as the picker shows it: relative to the maps folder when it is under it, else its name."""
    try:
        return Path(path).relative_to(Path(folder)).as_posix() if folder is not None else Path(path).name
    except ValueError:
        return Path(path).name


def file_note(path: str, folder: str | Path | None = None) -> str:
    """The file after a map's name in the picker: two spaces and map_file(); nothing for a uuid name."""
    return "" if FN.is_uuid_name(path) else f"  {map_file(path, folder)}"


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
        f"{grid['name']}  {grid['w']}x{grid['h']}{file_note(entry['path'], folder)}",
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


class PlacementScreen(ModalScreen):
    """Put fighters on the map one by one, or a side at once in a deploy zone.

    Put fighters on the map one by one: the cursor moves over the free cells, Enter (or a click) places the
    current one, `a` auto-places the rest, `u` undoes the last one, Esc auto-places the rest. `z` starts a deploy
    zone: Enter on one corner and on the opposite one places every unplaced fighter of the current one's side in
    that rectangle (the app keeps it as the side's zone; both corners on one level), `u` undoes the group, Esc cancels
    the zone. The map is a window like the fight screen's (one level of a map with levels: `<` / `>`, its title
    naming it). `entry`: joiners, the cursor starts by an exit (or in their side's zone).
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
        """Set up the screen for the fighters `names` (their ids); `entry`: they are joiners."""
        super().__init__()
        self.names = list(names)
        self.entry = entry
        # (ids placed, everyone's status before, the zones before), for undo: one fighter, or a zone's group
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
        """The ids placed so far (by hand or in a zone)."""
        return {n for d in self.done for n in d[0]}

    @property
    def current(self) -> dict | None:
        """The next fighter to place, or None when everyone is placed."""
        left = [n for n in self.names if n not in self.placed()]
        return self.app.by_id(left[0]) if left else None

    def on_mount(self) -> None:
        """Set up the map view (the window, the hooks) and start with the first fighter."""
        view = self.query_one("#placemap", MapView)
        view.grid = self.app.grid
        view.window = Viewport.whole(self.app.grid)
        self.fit_window()
        view.redraw, view.pick, view.clear, view.on_z = self.redraw, self.place, self.action_escape, self.action_zone
        view.fighter_cells = self.app.board.fighter_cells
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
        """The cells `c` can be placed on (the top-left of their footprint)."""
        return {x for x in self.app.grid["cells"] if not R.place_problem(c, x, self.app.chars, self.app.grid)}

    def reachable_cells(self, c: dict) -> set:
        """The cells the cursor may go to: where `c` fits; for a big fighter every free cell (a refusal is said)."""
        if R.foot(c) == 1:
            return self.free(c)
        grid = self.app.grid
        return {x for x, e in grid["cells"].items() if not e["blocks"] and not R.occupant(x, self.app.chars, c)}

    def footprint(self, c: dict) -> dict:
        """The marks of a big fighter's footprint under the cursor: green where it fits, red where it is refused."""
        view = self.query_one("#placemap", MapView)
        if R.foot(c) == 1 or view.cursor is None or self.zone_mode:
            return {}
        ok = not R.place_problem(c, view.cursor, self.app.chars, self.app.grid)
        style = "bold green" if ok else "bold red"
        return {x: (FOOT_MARK, style) for x in R.square(tuple(view.cursor), R.foot(c)) if x != tuple(view.cursor)}

    def start(self) -> None:
        """Set up the map for the next fighter to place; everyone placed: done."""
        c = self.current
        if c is None:
            return self.dismiss(sorted(self.placed(), key=self.names.index))
        view = self.query_one("#placemap", MapView)
        self.zone_mode, self.corner = False, None
        view.shade = self.reachable_cells(c)
        fits = self.free(c)
        view.cursor = view.home = self.app.entry_cell(c, fits) if self.entry else self.app.suggest_cell(c)
        view.reveal(view.cursor)
        self.redraw()
        return None

    def zone_shown(self, c: dict) -> set:
        """The cells drawn as a zone: the rectangle being marked, else the current fighter's side's zone."""
        view = self.query_one("#placemap", MapView)
        if self.zone_mode and self.corner is not None and view.cursor is not None:
            if R.level_of(self.corner, self.app.grid) != R.level_of(view.cursor, self.app.grid):
                return {self.corner}  # a zone stays on one level: the corner alone
            rect = zone_rect(self.corner, view.cursor)
        else:
            side = AI.side_of(c, self.app.sides)
            rect = self.app.zones.get(side) if side is not None else None
        if rect is None:
            return set()
        return {(x, y) for y in range(rect[1], rect[3] + 1) for x in range(rect[0], rect[2] + 1)}

    def redraw(self) -> None:
        """Draw the header, the map with the cursor and the legend."""
        with R.seen_traps(self.app.traps):
            self._redraw()

    def _redraw(self) -> None:
        """redraw() with the fight's traps in view."""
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
        if R.leveled(app.grid):
            head += ", < / > the level on the left / right"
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
            objects=app.session.state.ground,
            window=win,
            zone=self.zone_shown(c),
            tileset=app.tileset,
            marks=self.footprint(c),
        )
        text.append("\n")
        text.append_text(
            legend_text(
                app.grid,
                app.chars,
                app.sides,
                app.side_colors,
                max(2 * win.cols, 24),
                objects=app.session.state.ground,
                tileset=app.tileset,
                level=view.level,
            )
        )
        if counts := offscreen(win, app.chars, app.sides):
            text.append("\n")
            text.append_text(offscreen_text(counts, app.side_colors))
        view.update(text)
        view.border_title = app.board.map_title(view) + (
            f"  {R.fmt_cell(view.cursor, app.grid)}" if view.cursor else ""
        )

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
        snap = {R.fid(x): copy_status(R.st(x)) for x in self.app.chars}
        try:
            self.app.session.place(c, cell)
        except ValueError as e:
            return self.say(str(e))
        self.done.append(([R.fid(c)], snap, dict(self.app.zones)))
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
        if R.level_of(cell, app.grid) != R.level_of(self.corner, app.grid):
            first = R.level_name(R.level_of(self.corner, app.grid), app.grid)
            self.say(f"a zone stays on one level: its first corner is on {first}")
            return self.redraw()
        side = AI.side_of(c, app.sides)
        rect = zone_rect(self.corner, cell)
        group = [n for n in self.names if n not in self.placed() and AI.side_of(app.by_id(n), app.sides) == side]
        room = [x for x in zone_cells(rect, app.grid) if not any(R.position(o) == x for o in app.chars if R.on_grid(o))]
        if len(room) < len(group):
            self.corner = None
            self.say(f"the zone holds {len(room)} free cells for {len(group)} fighters: mark a bigger one")
            return self.redraw()
        snap = {R.fid(x): copy_status(R.st(x)) for x in app.chars}
        zones_before = dict(app.zones)
        app.zones[side] = rect
        for n in group:
            app.place_fighter(app.by_id(n))
        self.done.append((group, snap, zones_before))
        app.log_line(
            f"{side} zone {R.fmt_cell(rect[:2])} to {R.fmt_cell(rect[2:])}: "
            + ", ".join(f"{app.by_id(n)['name']} at {R.fmt_cell(R.position(app.by_id(n)))}" for n in group)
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
        ids, snap, zones = self.done.pop()
        for x in self.app.chars:  # back as they were, the ranges the placement changed included
            if R.fid(x) in snap and R.st(x) != snap[R.fid(x)]:
                self.app.session.set_status(x, snap[R.fid(x)])
        self.app.zones.clear()
        self.app.zones.update(zones)
        self.app.log_line(f"{', '.join(self.app.by_id(i)['name'] for i in ids)} taken off the map again")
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
            f"Added {tpl['name']} at {R.fmt_cell(self.app.session.state.ground[-1]['at'])} ({n} on the ground)"
        )
        return None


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


class RosterScreen(PanelKeys, ModalScreen):
    """Add or remove fighters mid-fight.

    Add or remove fighters mid-fight: Enter on a fighter makes them leave, Enter on a sheet from the sheets
    folder (or a path typed below) brings it in.
    """

    HELP_GROUP = "Roster"
    PANELS = (Panel("rosterlist", "Roster", "l"), Panel("rostersummary", "Summary", "d"))
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "leave_or_close", "Close", tooltip="Leave the path field; then close"),
        Binding("r", "toggle_reset", "Toggle reset"),
        Binding("ctrl+r", "toggle_reset", "Toggle reset", show=False),
        *panel_bindings(PANELS),
    ]
    CSS = """
    RosterScreen { align: center middle; }
    #rosterbox { width: 90%; height: 80%; max-width: 138; border: round $primary; background: $surface; padding: 0 1; }
    #rosterrow { height: 1fr; }
    #rosterlist { width: 1fr; border: round $secondary; }
    #rostersummary { width: 1fr; padding: 0 1; border: round $secondary; }
    #rostermsg { height: auto; }
    """

    def compose(self) -> ComposeResult:
        """The hint, the list with the summary beside it, the reset line, the path field and the message line."""
        with Vertical(id="rosterbox"):
            yield Static(
                "Enter on a fighter: they leave. Enter on a sheet: they join and roll initiative. "
                "Enter on a creature: a new one is spawned and joins. Esc leaves the path field, then closes"
            )
            with Horizontal(id="rosterrow"):
                roster = OptionList(id="rosterlist")
                roster.border_title = title_with_key(self.PANELS[0])
                yield roster
                with VerticalScroll(id="rostersummary") as summary:
                    summary.border_title = title_with_key(self.PANELS[1])
                    yield Static(id="rosterdetail")
            yield Static(id="reset")
            yield Input(placeholder="or a sheet path, then Enter", id="rosterpath")
            yield Static(id="rostermsg")

    reset = True

    def action_leave_or_close(self) -> None:
        """Esc: from the path field, to the roster list; otherwise close the dialog."""
        if isinstance(self.focused, Input):
            self.query_one("#rosterlist", OptionList).focus()
        else:
            self.dismiss()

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
            # dot files skipped, as glob.glob() did; the fighters folder's subfolders read too
            for p in (str(f) for f in sheet_files(folder)):
                if p in here:
                    continue
                here.add(p)  # a subfolder's sheet is offered once (its folder may be a roster folder too)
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
            opts.append(Option(Text(f"leave: {c['name']}", style="dim" if why else ""), id=f"l{R.fid(c)}"))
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
            c = self.app.by_id(oid[1:])
            why, ok, note = self.app.leave_blocker(c), "Can leave the fight", None
        else:
            sheet = self._paths[int(oid[1:])][0]
            why, ok = self.app.join_blocker(sheet, reset=self.reset), "Can join the fight"
            c = R.Fighter.stub(sheet, self.app.joining_status(sheet, reset=self.reset))
            note = "(shown reset to starting status)" if self.reset else "(shown as saved)"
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
        for kind in R.STACKING:
            if b.get(f"{kind}_stacks"):
                conds += f" ({kind} x{b[f'{kind}_stacks']})"
        out.append(f"Conditions: {conds}\n")
        out.append(f"Holding: {R.held_label(R.st(c).get('holding')) or '-'}\n")
        if pack := R.pack_label(c):
            out.append(pack[0].upper() + pack[1:] + "\n")
        if worn := R.worn_label(c):
            out.append(worn[0].upper() + worn[1:] + "\n")
        if oid[0] == "l":
            near = {o["name"]: b["range"][R.fid(o)] for o in self.app.chars if R.fid(o) in b["range"]}
            out.append("Range: " + (", ".join(f"{n} {r}" for n, r in near.items()) or "-") + "\n")
        out.append("\n")
        out.append(why or ok, "red" if why else "green")
        if note and not why:
            out.append("\n" + note, "dim")
        d.update(out)
        return None

    def creature_summary(self, tpl: dict) -> Text:
        """A creature template in words: type, description, stats, initiative, HP, stamina and its own moves."""
        sheet = R.creature_sheet(tpl, tpl["name"])
        c = R.Fighter.stub(sheet, R.fresh_status(sheet))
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
            name = self.app.by_id(rest)["name"]
            self.finish(self.app.leave(rest), f"{name} left the fight")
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


class SidesScreen(ModalScreen):
    """Who is on which side in this fight, how far and how the AI plays each one (lethality, attitude), and who.

    Starts from the sheets' `side` / `lethality` / `attitude`; changes last for this fight only.
    """

    HELP_GROUP = "Sides"
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "dismiss", "Close")]
    CSS = """
    SidesScreen { align: center middle; }
    #sides { width: 110; height: auto; max-height: 90%; border: thick $primary; background: $surface; padding: 0 1; }
    .siderow { height: 1; margin-bottom: 1; }
    .siderow Label { width: 28; }
    .siderow Input { width: 1fr; }
    .siderow Select { width: 18; }
    .siderow Checkbox { width: 10; }
    #sideshelp { color: $text-muted; margin-bottom: 1; }
    """

    def compose(self) -> ComposeResult:
        """The help line and one row per fighter: side, lethality, attitude and AI."""
        app = self.app
        with VerticalScroll(id="sides"):
            yield Static(
                "Sides: same name = allies; empty = on their own. Lethality: how far the AI takes an "
                "enemy (unconscious, down, dead). Attitude: how the AI plays them (aggressive, defensive, passive, "
                "avoiding, follow). AI: the AI plays their turns. Esc closes.",
                id="sideshelp",
            )
            for c in app.chars:
                side = AI.side_of(c, app.sides)
                with Horizontal(classes="siderow"):
                    yield Label(c["name"])
                    yield Input(side or "", placeholder="on their own", name=R.fid(c), compact=True)
                    yield Select(
                        [(x, x) for x in AI.LETHALITY],
                        value=AI.lethality_of(c, app.lethal),
                        allow_blank=False,
                        name=R.fid(c),
                        compact=True,
                    )
                    yield Select(
                        [(x, x) for x in AI.ATTITUDES],
                        value=AI.attitude_of(c, app.attitudes),
                        allow_blank=False,
                        name=R.fid(c),
                        classes="attitude",
                        compact=True,
                    )
                    yield Tick("AI", R.fid(c) in app.auto, name=R.fid(c), compact=True)

    def on_input_changed(self, ev: Input.Changed) -> None:
        """A side typed: kept for this fight."""
        self.app.set_side(ev.input.name, ev.value.strip())

    def on_select_changed(self, ev: Select.Changed) -> None:
        """A lethality or an attitude picked: kept for this fight."""
        if ev.select.has_class("attitude"):  # the sheet's own is no override: kept out of the settings
            c = next((c for c in self.app.chars if R.fid(c) == ev.select.name), None)
            if c is not None and ev.value == AI.attitude_of(c, {}):
                self.app.attitudes.pop(ev.select.name, None)
            else:
                self.app.attitudes[ev.select.name] = ev.value
        else:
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
        default = str(R.default_map_path().resolve())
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
        """A map's line in the list: name, size and file (not a uuid one; a broken one: unusable)."""
        file = map_file(m["path"], self.folder)
        if m.get("grid") is None:
            return Text(f"{file}  unusable", style="dim")
        g = m["grid"]
        return Text(f"{g['name']}  {g['w']}x{g['h']}{file_note(m['path'], self.folder)}")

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
            Binding("u", "undo", "Undo", tooltip="Take the last turn back", show=False),
            Binding("ctrl+z", "undo", "Undo", tooltip="Take the last turn back", show=False),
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
            Binding("F", "focus_pane('side')", "Fighters", show=False),
            Binding("D", "focus_pane('detailbox')", "Details", show=False),
            Binding("N", "focus_pane('log|strip')", "Log", show=False),
            Binding("escape", "home_pane", "Back to the actions", show=False),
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


def new_dice(seed: int | None) -> D.Dice:
    """A fight's dice on `seed` (None: unseeded)."""
    return D.Dice(seed)


HOME_FROM = ("side", "detailbox", "log")  # the panes Esc returns from, to the action list


class FightApp(App):
    """The fight screen: the roster, the map, the turn panel, the details and the log."""

    PANELS = FIGHT_PANELS  # the panel keys (ui/fight/keys.py); the bindings are in KEY_GROUPS

    CSS = """
    #main { height: 1fr; }
    #side { width: 51; height: 1fr; border: round $secondary; padding: 0 0 0 1; scrollbar-gutter: stable; }
    #status { width: 1fr; height: auto; }
    #right { width: 1fr; height: 1fr; }
    #map { width: 1fr; height: 1fr; border: round $primary; padding: 0 1; }
    #map:focus, #side:focus, #detailbox:focus, #log:focus { border: round $warning; }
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
    #strip { display: none; height: 5; background: $surface; padding: 0 1; border-top: solid $secondary; }
    #strip:focus { background: $boost; border-top: solid $warning; }
    #stripnote { display: none; height: 1; color: $warning; padding: 0 1; }
    """
    # declare a new key in KEY_GROUPS
    BINDINGS: ClassVar[list[BindingType]] = [b for _, group in KEY_GROUPS for b in group]
    OUTCOME_HINT = "K keeps going."  # said after a scenario's outcome (a tournament match says how to go back)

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
        attitudes: dict | None = None,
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
        self.session = chars[0].session  # the fight's state and files; `chars` below are its live fighters
        for c in self.session.chars:
            if c not in chars:  # in the session but not in this fight
                self.session.leave(c)
        # the map's tileset (mapview.load_tileset()): `tiles` (--tiles NAME|PATH), else by the theme (pick_tiles())
        self.tiles = tiles
        self.tileset = load_tileset(tiles or "dark")
        self.map_path = str(map_path) if map_path else None  # None = the default arena
        self.grid = R.load_map(map_path)
        self.session.adopt_map(self.grid)  # the fight's cells are saved for its map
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
        if scenario_state is None:
            scenario_state = self.session.state.scenario  # a fight whose state already has its progress
        self.sc = OB.ScenarioState.from_json(scenario_state)
        self.round_due = False  # the turn order wrapped: the next begin_turn() starts a new round
        self.next_up = True  # after an end, the fighter after the last actor is up when play goes on
        if maps is None:
            self.fit_ground()  # an object on a cell this map blocks gets another
        # this fight's sides (in the fight's state) and lethality, by fighter id, over the sheets' `side` /
        # `lethality` (ai.py reads both)
        if sides is not None and dict(sides) != dict(self.session.state.sides):
            self.session.set_sides(sides)
        # ... and the AI's attitude per fighter, over the sheets' `attitude` (ai.attitude_of())
        self.lethal, self.attitudes = dict(lethal or {}), dict(attitudes or {})
        self.auto: set[str] = set(auto or ())  # fighters the AI plays (by id): their turns play themselves
        self.delay: float = DELAY if delay is None else delay  # seconds before an auto turn is played
        self._init_ai_state()
        self.creature_dir = creature_dir  # where spawned creatures' sheets go (the fight's folder)
        # every folder a fighter's sheet came from, kept after they leave or flee, so the roster still offers
        # them (and their neighbours) once the fight is down to the fighters of another folder
        self.sheet_dirs: set[str] = {os.path.dirname(os.path.abspath(c["_path"])) for c in chars if c.get("_path")}  # noqa: PTH100, PTH120  abspath: the user's spelling, `..` collapsed, no symlink followed
        self._init_view_state(log_path, motion=motion, callouts=callouts)
        self.dice = new_dice(seed)
        # the AI's own generator (variety among close calls, ai.pick_varied()): never the dice's, so the dice of a
        # fight don't move; the same seed gives the same picks (not saved: a resume starts it again)
        self.ai_rng = random.Random(f"{seed}:ai") if seed is not None else random.Random()
        self.variety = variety  # off: the AI's pick is always the ranking's first (library use may turn it off)
        self.recent = AI.Recent()  # each fighter's last two actions, noted after their real turns (not saved)
        self.varied: tuple | None = None  # this turn's draw: ((turn_no, actor, ranking), move key, candidates)
        self.env_text = env
        if self.env != set(self.session.state.env):
            self.session.set_env(self.env)
        self.show_blocked = not fold_blocked  # h: the blocked actions listed (else folded into one line); not saved
        self._init_turn_state(placement=placement)
        # deploy zones: side -> (x1, y1, x2, y2), cells inclusive; auto-placement puts the side's fighters in it
        self.zones: dict[str, tuple] = {s: tuple(r) for s, r in (zones or {}).items()}
        self.autoplay = AutoPlay(self)  # auto-play and the AI's pick (fight/auto.py)
        self.roster = RosterPane(self, id="side")  # the sidebar and its roster (fight/roster.py)
        self.right = RightPane(self, id="right")  # the map, the log strip, the turn panel (fight/panes.py)
        self.log_strip = LogStrip(self)  # the log file and the big map's log strip (fight/log.py)
        self.board = Board(self)  # the map pane's logic (fight/map.py)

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
        self.order: list[str] = []  # the turn order, by fighter id
        self.init_keys: dict[str, tuple] = {}  # by fighter id
        self.turn = 0
        self.turn_no = 0  # running count of turns taken (skipped ones included), shown in the log
        self.over = False
        self.target_id: str | None = None  # the selected target's id (or SELF)
        self.action_id: str | None = None
        self.compel_id: str | None = None  # who a compel "choose" action sends the defender after (an id)
        self.last_action: dict[str, str] = {}  # per-fighter (id) last selected action id
        self.last_target: dict[str, str] = {}  # per-fighter (id) target selected when they last acted (or SELF)
        self.saved_settings: dict | None = None  # what fight.settings holds, so it is written only on a change
        # the grid: unplaced fighters at the start and joiners go through PlacementScreen (else auto-placed)
        self.placement = placement
        self.placing = False  # a placement screen is up: auto turns wait
        self.ready = False  # True once start() has run, with its map and log fit (for tests; the app never reads it)
        self.dest: tuple | None = None  # this turn's destination (None = stay; a movement action's engine pick)
        self.away: tuple | None = None  # where a slipping-away action ends (None = the engine's pick)
        self.aim: tuple | None = None  # where an area action is aimed (picked on the map while it is highlighted)
        self.away_mode = False  # the map cursor is picking `away` (w) instead of `dest`
        self.then: tuple | None = None  # where the actor moves after the action (W; None = no move after it)
        self.then_mode = False  # the map cursor is picking `then` (W) instead of `dest`
        self.side_colors: dict[str, str] = {}  # side -> map color, given out in order of appearance
        self.map_shown: bool | None = None  # the user's m toggle (None: shown unless the terminal is narrow)
        self.expanded = False  # M: the map takes the whole screen
        # the log strip under the expanded map: the narrator's lines ("summary") or every line ("all", B), b's height
        self.strip_mode = "summary"
        self.strip_size = 0  # index in STRIP_SIZES
        self.strip_seq = 0
        self.strip_texts: list[str] = []  # what the strip holds now, as plain text (for tests; the app never reads it)
        self.strip_following = True  # at the bottom: new lines keep it there; scrolled up: it holds its place
        self.strip_new = 0  # lines written since it was scrolled up ("↓ N new")
        self.status_mode = "distance"  # how a big fight's status table is ordered (v: STATUS_ORDERS in turn)
        self.status_title = "Fighters"  # the roster's title (says the order in a big fight)
        self.roster_lines: list = []  # the fighter each line of the roster is about (None: the header)
        self.roster_text = Text()

    # ------------------------------------------------------------------ settings
    def settings(self) -> dict:
        """This fight's settings: the sheets in it, lethality and attitude overrides, scene tags, auto fighters."""
        return {
            "version": SETTINGS_VERSION,
            "setting": SET.active_id(),  # the setting the fight was started in: a resume opens it
            "sheets": [os.path.abspath(c["_path"]) for c in self.chars],  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
            "lethal": dict(self.lethal),
            **({"attitude": dict(self.attitudes)} if self.attitudes else {}),
            "auto": sorted(self.auto),
            "delay": self.delay,
            "map": self.map_path,
            "zones": {s: R.zone_from_cells(r, self.grid) for s, r in sorted(self.zones.items())},
            "scenario": self.scenario,
            "scenario_name": self.scenario_name,
            "objectives": copy.deepcopy(self.objectives),
            "waves": copy.deepcopy(self.waves) or None,
        }

    def save_settings(self, *, sync: bool = True) -> None:
        """Write fight.settings in the fight's folder when something in it changed (atomic, like fight.state).

        The turn order, the actor, the round and the scenario's progress go to the fight's state first
        (Undo.sync_turns()): every place that changes them ends here. `sync` False leaves them to the turn that is
        about to begin (begin_turn()), whose `begin` entry carries them.
        """
        if sync:
            self.log_strip.undo.sync_turns()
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
            yield self.roster
            yield self.right
        yield log_pane()
        yield Footer()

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
                self.board.refresh_map()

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
        default = path is None or os.path.abspath(path) == os.path.abspath(R.default_map_path())  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
        self.map_path = None if default else os.path.abspath(path)  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
        self.grid = R.load_map(self.map_path)
        had = [(c, R.position(c)) for c in self.chars if R.position(c) is not None]
        # the objects fitted to it, the traps sprung or seen (another map's) cleared, everyone off the map and no body
        # left from another one
        self.session.use_map(self.grid)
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
        bad = misfits(self.chars, self.grid)
        if bad:
            ids = [R.fid(c) for c, _, _ in bad]
            self.session.update(lambda scene: [R.unplace_scene(scene.by_id[i]) for i in ids])
        for c, cell, why in bad:
            self.log_line(
                f"{c['name']}'s cell {R.fmt_cell(cell)} doesn't fit {self.grid['name']} ({why}): placed again"
            )

    def start(self) -> None:
        """The fight's start, once the map is known.

        The fight's start, once the map is known: the log opened, initiative, the map pane, misfit cells
        dropped, then the placement screen (or auto-placement) and the first turn.
        """
        self.log_strip.open_log()
        for i, line in enumerate(self.intro):
            self.log_line(line, "" if i == 0 else "dim")
        for line in self.pending_log:
            self.log_line(line)
        self.pending_log = []
        if not self.resume_order():
            self.roll_order()
        self.log_line("Order: " + self.order_text())
        self.log_strip.undo.sync_turns()
        self.board.setup_view()
        self.fit_map()
        self.drop_misfits()
        self.refresh_status()  # the table and the map behind the placement screen, before the first turn
        unplaced = [n for n in self.order if R.needs_cell(self.by_id(n))]  # the dead keep no cell
        if unplaced and self.placement:
            self.placing = True
            self.push_screen(PlacementScreen(unplaced), lambda _: self.after_placement(unplaced))
        else:
            self.after_placement(unplaced)
        self.ready = True

    def roll_order(self) -> None:
        """start(): initiative rolled for everyone, logged, and the turn order made from it (highest first)."""
        self.log_line("Rolling initiative...")
        rows = []
        for c in self.chars:
            die, key = self.roll_initiative(c)
            rows.append((key, R.fid(c), die))
        rows.sort(reverse=True)
        self.order = [r[1] for r in rows]
        for key, i, die in rows:
            self.log_line(f"  {self.by_id(i)['name']}: {fmt_initiative(die, key)}")

    def resume_order(self) -> bool:
        """start(): the turn order, actor, turn number and round of a saved fight read back; False when it has none.

        Nothing is rolled, except for a fighter present and not in the saved order (slotted in as a joiner is). A
        fighter who had already played the saved turn is followed by the next one; one who had not begun it is
        numbered the same turn again.
        """
        undo = self.log_strip.undo
        if not undo.read_turns():
            return False
        turns = self.session.state.turns
        actor = turns.order[turns.at] if turns.at < len(turns.order) else None
        here = {R.fid(c) for c in self.chars}
        self.order = [i for i in self.order if i in here]
        self.init_keys = {i: k for i, k in self.init_keys.items() if i in self.order}
        if not self.order:
            return False
        self.turn = self.order.index(actor) if actor in self.order else min(turns.at, len(self.order) - 1)
        for c in self.chars:
            if R.fid(c) not in self.order:
                die, key = self.roll_initiative(c)
                self.slot_in_order(c, key)
                self.log_line(f"  {c['name']}: {fmt_initiative(die, key)}")
        if turns.acted:
            self.advance_turn()
        elif self.turn_no > 0:
            self.turn_no -= 1  # their turn had begun and not been played: begin_turn() numbers it again
        return True

    def slot_in_order(self, c: dict, key: tuple) -> None:
        """`c`, with initiative sort key `key`, put in the turn order after those with a higher one."""
        pos = next((i for i, n in enumerate(self.order) if self.init_keys[n] < key), len(self.order))
        self.order.insert(pos, R.fid(c))
        if pos <= self.turn and len(self.order) > 1:  # keep the current actor on the move
            self.turn += 1

    def after_placement(self, unplaced: list[str]) -> None:
        """The start, once the placement screen (if any) is closed.

        The start, once the placement screen (if any) is closed: whoever is still unplaced is auto-placed, the
        sheets are saved and the first turn begins.
        """
        self.placing = False
        auto = [self.place_fighter(self.by_id(n)) for n in unplaced if R.needs_cell(self.by_id(n))]
        if unplaced:
            self.session.save()
            self.log_line(
                f"On {self.grid['name']}: "
                + ", ".join(
                    f"{self.by_id(n)['name']} at {R.fmt_cell(R.position(self.by_id(n)))}"
                    + (" (auto)" if n in auto and self.placement else "")
                    for n in unplaced
                )
            )
        if self.objectives is not None:
            self.sc.start(self.chars, self.sides)  # who each side has at the start (a resumed state keeps its own)
        self.begin_turn()

    def suggest_cell(self, c: dict) -> tuple:
        """Where auto-placement would put the unplaced `c` now (place_fighter() without keeping it)."""
        return self.auto_cell(c)

    def entry_cell(self, c: dict, free: Iterable[tuple[int, int]] | None) -> tuple | None:
        """Where a joiner's placement cursor starts.

        Where a joiner's placement cursor starts: the free cell nearest an `exit` feature (else the edge of the
        map), out of everyone's reach when there's such a cell.
        """
        if cell := self.zone_cell(c, free or ()):  # their side has a deploy zone: it starts there
            return cell
        z = self.start_level(c)
        free = level_first(free or (), self.grid, z)
        exits = [x for x, cell in self.grid["cells"].items() if "exit" in cell["tags"]]
        others = [R.position(o) for o in self.chars if o is not c and R.on_grid(o)]
        w, h = self.grid["w"], self.grid["h"]
        top = z * (h + 1)  # the level's first row

        def key(x: tuple[int, int]) -> tuple:
            near = min((R.cell_dist(x, e) for e in exits), default=None)
            edge = min(x[0], x[1] - top, w - 1 - x[0], h - 1 - (x[1] - top))
            return (any(R.cell_dist(x, o) < APART_CELLS for o in others), edge if near is None else near, x[1], x[0])

        return min(free, key=key) if free else None

    def place_fighter(self, c: dict) -> str:
        """Put an unplaced fighter on the map (auto_cell()'s pick). Returns their id."""
        self.session.place(c, self.auto_cell(c))
        return R.fid(c)

    def auto_cell(self, c: dict) -> tuple:
        """The cell auto-placement puts an unplaced fighter on.

        They go to the half (west or east) where their side already stands, else the emptier one (west first), near
        its home column and the middle row, out of everyone's reach when there is room; on their side's zone's level
        (start_level()), else the ground level. A deploy zone with room left comes first (zone_cell()).
        """
        others = [o for o in self.chars if o is not c and R.on_grid(o)]
        w, h = self.grid["w"], self.grid["h"]
        free = [x for x in self.grid["cells"] if not R.place_problem(c, x, others, self.grid)]
        if cell := self.zone_cell(c, free):  # their side has a deploy zone with room left
            return cell
        z = self.start_level(c)
        free = level_first(free, self.grid, z)
        mid = z * (h + 1) + (h - 1) / 2  # the level's middle row

        def miss(x: tuple[int, int]) -> int:  # the others the cell would put in reach (they start apart)
            return sum(R.cell_dist(x, R.position(o)) < APART_CELLS for o in others)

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
        return min(
            free,
            key=lambda x: (miss(x), (x[0] < w / 2) != (half == "west"), abs(x[0] - col), abs(x[1] - mid), x[1], x[0]),
        )

    def start_level(self, c: dict) -> int:
        """The level auto-placement puts `c` on: their side's deploy zone's (a scenario slot's), else the ground (0)."""
        side = AI.side_of(c, self.sides)
        rect = self.zones.get(side) if side is not None else None
        return R.level_of(rect[:2], self.grid) if rect else 0

    def zone_cell(self, c: dict, free: Iterable[tuple[int, int]]) -> tuple | None:
        """The free cell of c's side's deploy zone nearest its centre.

        The free cell of c's side's deploy zone nearest its centre (so the side fills it outward from the
        middle, compactly); None without a zone or with the zone full.
        """
        side = AI.side_of(c, self.sides)
        rect = self.zones.get(side) if side is not None else None
        if rect is None:
            return None
        return nearest_zone_cell(rect, free, R.foot(c))

    def roll_initiative(self, c: dict) -> tuple[int, tuple]:
        """Roll d10 + initiative for `c`; remembers the sort key (total, bonus, tiebreak) for later inserts."""
        die = self.dice.roll("initiative", c)
        bonus = R.initiative_of(c)
        key = (die + bonus, bonus, self.dice.tiebreak("initiative", c))
        self.init_keys[R.fid(c)] = key
        return die, key

    @property
    def actions(self) -> TurnPanel:
        """The turn panel (fight/actions.py), in the right column."""
        return self.right.turn

    # ------------------------------------------------------------------ helpers
    @property
    def chars(self) -> list:
        """The fighters in the fight, in join order: live views of the session's state (always as it is now)."""
        return self.session.chars

    @property
    def traps(self) -> dict:
        """The fight's traps as the map and the details read them: {"spent": set, "revealed": set} (read only)."""
        t = self.session.state.traps
        return {"spent": t.spent, "revealed": t.revealed}

    @property
    def sides(self) -> dict[str, str]:
        """The fight's side overrides, by fighter id (the state's: change them with set_side())."""
        return self.session.state.sides

    def set_side(self, fid: str, side: str) -> None:
        """Fighter `fid` is on `side` for this fight (a logged change of the fight's state)."""
        if self.session.state.sides.get(fid) != side:
            self.session.set_sides({**self.session.state.sides, fid: side})

    def fit_ground(self) -> None:
        """The objects on the ground fitted to the map: one on a cell this map blocks gets another."""
        ground = [copy.deepcopy(o) for o in self.session.state.ground]
        R.place_pool(ground, self.grid, missing=False)
        if ground != list(self.session.state.ground):
            self.session.set_ground(ground)

    def joining_status(self, sheet: dict, *, reset: bool) -> dict:
        """The status a sheet joins with: its starting one with `reset`, else the fight's record of them, else fresh."""
        recorded = self.session.state.fighters.get(sheet["_id"])
        return copy_status(recorded) if recorded is not None and not reset else R.fresh_status(sheet)

    def by_id(self, fid: str) -> dict:
        """The fighter with id `fid`."""
        return next(c for c in self.chars if R.fid(c) == fid)

    def by_name(self, name: str) -> dict:
        """The fighter called `name` (names are unique in a fight: what a user or a test types)."""
        return next(c for c in self.chars if c["name"] == name)

    def order_text(self) -> str:
        """The turn order in words: the fighters' names, "A > B > C"."""
        return " > ".join(self.by_id(i)["name"] for i in self.order)

    @property
    def actor(self) -> dict:
        """The fighter whose turn it is."""
        return self.by_id(self.order[self.turn])

    @property
    def env(self) -> set:
        """The fight's scene tags, as a set."""
        return set(filter(None, (s.strip() for s in self.env_text.split(","))))

    def opponents(self) -> list[dict]:
        """Everyone in the fight but the actor."""
        return [c for c in self.chars if c is not self.actor]

    def selected_target(self) -> dict | None:
        """The selected target, or None (self or no target)."""
        if self.target_id in (None, SELF):
            return None
        return self.by_id(self.target_id)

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
        self.log_strip.strip_add("summary" if style == SUMMARY_STYLE else "detail", Text(text, style=style))

    # ------------------------------------------------------------------ the log strip (expanded map)
    def action_strip_size(self) -> None:
        """b: the expanded map's log strip, 4 lines -> 8 lines -> hidden."""
        self.strip_size = (self.strip_size + 1) % len(STRIP_SIZES)
        rows = STRIP_SIZES[self.strip_size]
        self.notify(f"Log strip: {rows} lines" if rows else "Log strip hidden")
        self.log_strip.fit_strip()
        if self.expanded:
            if self.board.fit_window():
                self.board.refresh_map()
            self.call_after_refresh(self.log_strip.redraw_strip)

    def action_strip_mode(self) -> None:
        """B: the strip shows the narrator's lines, or the whole log."""
        self.strip_mode = "all" if self.strip_mode == "summary" else "summary"
        self.notify("Log strip: " + ("the whole log" if self.strip_mode == "all" else "the narrator's lines"))
        self.log_strip.redraw_strip()

    def on_unmount(self) -> None:
        """The app closes: the round in progress goes to the narration log, the log file is closed."""
        self.log_strip.narration.write()
        if self.log_file:
            self.log_file.close()
            self.log_file = None

    def update_subtitle(self) -> None:
        """The ground objects, plus the auto-play delay while the AI plays anyone."""
        text = "On the ground: " + (", ".join(o["name"] for o in self.session.state.ground) or "nothing")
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

    # ------------------------------------------------------------------ the map: destination and away cell
    def action_overlay_cycle(self) -> None:
        """`O`: the map's overlays, in turn: none, threat, sight, threat and sight (the sub-title says which)."""
        self.board.cycle_overlays()

    def action_rulers(self) -> None:
        """`R`: coordinate rulers on the map's top and left edges, or not (shown only when the pane has room)."""
        self.rulers = not self.rulers
        view = self.board.map_view()
        roomy = view is None or self.board.ruler_room()
        self.notify(
            "Rulers "
            + ("on" if self.rulers else "off")
            + ("" if roomy or not self.rulers else " (the map pane has no room for them now)")
        )
        if view is not None:
            self.board.fit_window()
            self.board.refresh_map()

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
        return screen_layout(w, h, pane=self.pane_shown(), grid_h=self.grid["h"], rulers=self.rulers)  # one level shown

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
        self.log_strip.fit_strip()
        if self.board.fit_window() or (view.display and not was):
            self.board.refresh_map()
        self.roster.refresh_roster_text()

    def fit_log(self) -> None:
        """The log's height (layout()), the roster's cap and the details' height in the sidebar."""
        if not self.size.height or not self.panes_up():
            return
        self.query_one("#log").styles.height = self.layout()["log"]

    def on_resize(self, _ev: events.Resize) -> None:
        """The terminal was resized: the screen is laid out again once App has the new size."""
        # this handler runs before App's own, which records the new size: lay out once it has
        self.call_later(self.fit_resized)

    def fit_resized(self) -> None:
        """The layout for the terminal's new size: columns, details, map window, the table's cap, the log."""
        self.fit_map()

    def action_expand(self) -> None:
        """M: the big map in, or back out unchanged."""
        if self.panes_up():
            self.board.set_expanded(on=not self.expanded)

    def action_status_order(self) -> None:
        """v: the next order for a big fight's status table (distance, initiative, side)."""
        self.roster.next_status_order()

    def action_map(self) -> None:
        """m: show and focus the map; on the focused map, hide it (the big map: back and hidden)."""
        view = self.board.map_view()
        if view is None:
            return
        if self.expanded:
            self.board.set_expanded(on=False)
            self.board.show_map(on=False)
            self.query_one("#actions", OptionList).focus()
            return
        if not view.display:
            self.board.show_map(on=True)
            view.focus()
        elif self.focused is view:
            self.board.show_map(on=False)
            self.query_one("#actions", OptionList).focus()
        else:
            view.focus()

    def action_where_away(self) -> None:
        """w: pick on the map where the selected slipping-away action ends."""
        if self.over or not self.panes_up():
            return None
        a = self.selected_action()
        if not a or not (Q.slipping(a) or Q.landing(a)):
            return self.notify("w: only for an action that slips out of reach or throws", severity="warning")
        cells = self.board.away_cells()
        if not cells:
            return self.notify(f"{a['name']}: nowhere to slip away to from there", severity="warning")
        view = self.board.map_view()
        self.away_mode = True
        self.board.show_map(on=True)
        view.cursor = self.away if self.away in cells else cells[0]
        if self.focused is view:
            self.board.refresh_map()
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
        if not Q.splits(a):
            return self.notify(f"W: {a['id']} carries the whole move", severity="warning")
        cells = self.board.then_cells()
        if not cells:
            return self.notify(f"{a['name']}: no move after it from there", severity="warning")
        view = self.board.map_view()
        self.then_mode, self.away_mode = True, False
        self.board.show_map(on=True)
        view.cursor = self.then if self.then in cells else self.board.action_cell(a)
        if self.focused is view:
            self.board.refresh_map()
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

    def _skip_turn(self, c: dict, *, begun: bool = False) -> tuple[bool, object]:
        """_skip_turns(): one skipped turn (upkeep, log, stall clock, scenario).

        (True, what begin_turn() returns) when the fight or the scenario ended. `begun`: the turn already began (a
        fixture the AI found no move for, pass_turn()), so it keeps its number and its heading.
        """
        if begun:
            why = ""
        elif standing(c) and R.fixed(c) and not R.compulsion(c):
            why = "fixed with nothing in reach,"
        elif standing(c):
            comp = R.compulsion(c)
            src = f"compelled by {R.name_in(comp['by'], self.chars)}" if comp.get("by") else comp["name"]
            why = f"{src} ({R.compel_what(comp)}) but can't comply,"
        else:
            why = "unconscious" if R.st(c)["hp"] > 0 else "down"
        before = self.autoplay.stall_view(c)
        ev = self.session.upkeep(c, self.dice)
        self.cleanup()
        if begun:
            self.log_line(f"   {c['name']} finds nothing to do and lets the turn pass", "dim")
        else:
            self.turn_no += 1
            self.log_line(f"--- Turn {self.turn_no}: {c['name']} is {why} and skips the turn ---", "dim")
        self.log_strip.log_checks(ev)
        for f in N.flags(ev):
            self.log_line(f"   ! {f}", "red")
        self.log_strip.log_summary(ev)
        self.autoplay.note_stall(before)
        if self.scenario_tick(ended_turn=c):
            return True, None
        if len(self.alive_chars()) <= 1:
            return True, self.finish()
        return False, None

    def pass_turn(self) -> None:
        """The actor's begun turn passed without a move (a fixture the AI found nothing for), then the next turn."""
        done, _value = self._skip_turn(self.actor, begun=True)
        if done:
            return
        self.advance_turn()
        self.begin_turn()

    def _turn_target(self) -> None:
        """begin_turn(): the target the turn starts on (the compelled one, the last one, else the first standing)."""
        opp = self.actions.target_order()
        ids = [R.fid(c) for c in opp]
        forced = (R.compulsion(self.actor) or {}).get("target")
        remembered = self.last_target.get(R.fid(self.actor))
        if forced in ids:  # compelled to go after someone: start on them
            self.target_id = forced
        elif remembered == SELF or (
            remembered in ids and not R.dead(self.by_id(remembered))
        ):  # the target of this fighter's last turn, while it's still someone to pick
            self.target_id = remembered
        elif self.target_id not in ids or self.target_id == remembered:  # (remembered, but dead)
            pick = [c for c in opp if standing(c)] or [c for c in opp if not R.dead(c)] or opp
            self.target_id = R.fid(pick[0]) if pick else None

    def _turn_action(self) -> None:
        """begin_turn(): this fighter's own last pick, restored when it is usable (else rebuild_actions() picks)."""
        # restore this fighter's own last pick; if it's gone or blocked now, rebuild_actions falls back to the top
        self.action_id = None
        last = self.last_action.get(R.fid(self.actor))
        a = next((a for a in R.all_actions(self.actor) if a["id"] == last), None)
        if a and self.actions.check(a, real=False) is None:
            self.action_id = last

    def begin_turn(self) -> None:
        """Start the next turn (skipped turns, a new round and the fight's end first)."""
        if self.board.finish_motion():
            return None  # the animated turn's own continuation (after_turn()) has begun this one
        self.save_settings(sync=False)  # who is in the fight may have changed (joins, leaves, fleeing)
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
        self.log_strip.undo.sync_turns(begin=True)  # where taking this turn back goes to
        self.dest, self.away, self.away_mode = None, None, False  # every turn starts standing still
        self.then, self.then_mode, self.aim = None, False, None
        self.board.follow_actor()
        self.log_line(f"--- Turn {self.turn_no}: {self.actor['name']}'s turn ---", "bold")
        self.show_turn_start()
        if not self.expanded:  # on the big map the map keeps the focus
            self.query_one("#actions", OptionList).focus()
        self.autoplay.start_auto()
        return None

    def show_turn_start(self) -> None:
        """begin_turn(), and an undo: the target and action a turn starts on, the panels and the map drawn."""
        self._turn_target()
        self.actions.rebuild_targets()
        self._turn_action()
        self.actions.rebuild_actions()
        self.refresh_status()

    def undo_refusal(self) -> str | None:
        """Why a turn can't be taken back now, None when it can (a tournament match refuses once it is recorded)."""
        return None

    def action_undo(self) -> None:
        """u, ctrl+z: take the last played turn back (fight/undo.py)."""
        self.log_strip.undo.undo()

    def cleanup(self) -> None:
        """The dead let go of everyone, and anyone who can't act stops pinning.

        The dead let go of everyone (their grapples end) so nobody stays stuck with a corpse, and anyone who can't act
        any more (down, unconscious) stops holding down whoever they were pinning; their clinches end once (the
        clinch's `while_out` says a later one stays).
        """
        for _i, note in self.session.cleanup():
            self.log_line(note, "dim")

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
        """The fight is over: the outcome logged, notified and saved; the round so far into the narration log."""
        self.over = True
        self.next_up = True
        self.save_settings()
        self.log_strip.narration.write()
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

        True when that ended the fight. The round that ended goes to the narration log first.
        """
        self.log_strip.narration.write()
        self.round_due = False
        self.sc.round += 1
        if self.objectives is None:
            self.save_settings()  # the round, for a resume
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
            self.waves,
            self.chars,
            self.sides,
            self.sc,
            ended_turn=ended_turn,
            round_started=round_started,
            grid=self.grid,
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
            at = R.to_cell(entry["at"], self.grid)  # a wave is kept as the scenario writes it
            cx, cy = (self.grid["w"] - 1) / 2, (self.grid["h"] - 1) / 2  # R.spots()' order on a tie
            z = R.level_of(at, self.grid)  # its own level first
            return min(
                free,
                key=lambda x: (
                    R.level_of(x, self.grid) != z,
                    R.cell_dist(x, at),
                    (x[0] - cx) ** 2 + (x[1] - cy) ** 2,
                    x[1],
                    x[0],
                ),
            )
        if entry.get("zone") is not None and (
            cell := nearest_zone_cell(zone_rect(*pairs(R.zone_to_cells(entry["zone"], self.grid))), free, R.foot(c))
        ):
            return cell
        return self.entry_cell(c, free)

    def bring_wave(self, i: int) -> None:
        """Wave `i` arrives.

        Wave `i` arrives: each fighter (a sheet joins reset to its start, a creature is spawned into the fight's
        folder) with its side, AI (default on) and lethality, on its cell, in its zone or by an exit, never through
        the placement screen; the message logged as a narrator line and notified. Marked done (a repeating wave
        with arrivals left: due again, OB.wave_came()) and saved.
        """
        w = self.waves[i]
        OB.wave_came(self.waves, i, self.sc)

        def placer(entry: dict) -> Callable[[dict], tuple | None]:
            def place(c: dict) -> tuple | None:
                if entry.get("side"):
                    self.set_side(R.fid(c), entry["side"])
                if entry.get("lethality"):
                    self.lethal[R.fid(c)] = entry["lethality"]
                if entry.get("attitude"):
                    self.attitudes[R.fid(c)] = entry["attitude"]
                if entry.get("auto", True):
                    self.auto.add(R.fid(c))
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
        self.log_strip.log_news(w["message"])
        self.notify(w["message"], timeout=8)
        self.save_settings()

    def finish_scenario(self, outcome: dict, *, next_up: bool = True, again: bool = False) -> None:
        """A scenario objective is met: the fight stops (over) with its outcome.

        A scenario objective is met: the fight stops (over) with its outcome, logged bold, notified and saved;
        K plays on. `again`: a resumed fight that had already ended (the outcome said once more).
        """
        self.sc.outcome = outcome
        self.over = True
        self.log_strip.narration.write()
        self.next_up = next_up and not again  # resumed: the order was rolled again, its first fighter is up
        msg = f"{outcome['text']}. {self.OUTCOME_HINT}"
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

    def refresh_status(self) -> None:
        """Draw the roster and the map again."""
        self.roster.refresh_roster_text()
        self.board.refresh_map()

    def action_toggle_blocked(self) -> None:
        """h: the blocked actions in the list (marked, with their reasons in the details), or folded into a line."""
        self.show_blocked = not self.show_blocked
        if not self.over:
            self.actions.rebuild_actions()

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
            self.session.set_env(self.env)
            self.log_line(f"Scene tags: {tags.replace(',', ', ') or 'none'}")
            self.save_settings()
            if not self.over:
                self.actions.rebuild_actions()

        self.push_screen(EnvScreen(self.env_text, self.grid.get("tags") or ()), done)

    # ------------------------------------------------------------------ lists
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
            TargetScreen(self.actions.target_items(), self.target_id),
            lambda name: name is not None and self.actions.set_target(name),
        )

    def panes_up(self) -> bool:
        """The fight's widgets are mounted.

        The fight's widgets are mounted: False once the app is tearing down, when queued events (a highlight
        from a rebuilt list) and timers (an auto turn) can still land.
        """
        return self.is_running and bool(self.screen_stack) and bool(self.screen_stack[0].query("#actions"))

    # ------------------------------------------------------------------ detail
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
            repeats=self.autoplay.repeat_penalty(),
            attitudes=self.attitudes,
        )
        return self.autoplay.take_pick(ranked, quiet=quiet)

    # ------------------------------------------------------------------ auto-play (AI-played fighters)
    def action_toggle_auto(self) -> None:
        """The AI plays the fighter whose turn it is from now on, or gives them back to the user."""
        if self.over:
            return
        name, i = self.actor["name"], R.fid(self.actor)
        if i in self.auto:
            self.auto.discard(i)
            self.autoplay.cancel_auto()
            self.log_line(f"{name} is played by you again", "magenta")
        else:
            self.auto.add(i)
            self.log_line(f"The AI plays {name}" + (" (auto-play is paused: p)" if self.auto_paused else ""), "magenta")
        self.save_settings()
        self.update_subtitle()
        self.refresh_status()
        self.autoplay.start_auto()

    def action_faster(self) -> None:
        """`+`: a shorter pause before each AI turn."""
        self.autoplay.step_delay(faster=True)

    def action_slower(self) -> None:
        """`-`: a longer pause before each AI turn."""
        self.autoplay.step_delay(faster=False)

    def action_pause_auto(self) -> None:
        """`p`: pause auto-play, or resume it."""
        if self.auto_paused:
            self.auto_paused = False
            self.auto_streak = 0
            self.log_line("Auto-play resumed", "magenta")
            self.autoplay.start_auto()
        else:
            self.autoplay.pause_auto("p resumes, . plays one turn")

    def action_step_auto(self) -> None:
        """Play one auto turn now (also while paused; auto-play stays as it was)."""
        if self.over:
            return None
        name = self.actor["name"]
        if R.fid(self.actor) not in self.auto:
            return self.notify(f"{name} is played by you (A hands them to the AI)", severity="warning")
        if not (self.auto_best and self.auto_best[1] == self.turn_no):  # not picked yet (paused): think, then play
            return self.autoplay.think(then="play")
        self.autoplay.cancel_auto()
        self.autoplay.play_auto(auto=False)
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
                f"{c['name']} {self.side_label(c)} ({AI.lethality_of(c, self.lethal)}"
                + (f", {a}" if (a := AI.attitude_of(c, self.attitudes)) != AI.DEFAULT_ATTITUDE else "")
                + ")"
                + (" [AI]" if R.fid(c) in self.auto else "")
                for c in self.chars
            ),
            "dim",
        )
        if R.fid(self.actor) not in self.auto:
            self.autoplay.cancel_auto()
        self.autoplay.start_auto()

    def side_label(self, c: dict) -> str:
        """A fighter's side in words ("on their own", a pack's name with "pack")."""
        s = AI.side_of(c, self.sides)
        return "on their own" if s is None else s.removeprefix("pack:") + (" pack" if s.startswith("pack:") else "")

    # ------------------------------------------------------------------ actions
    def action_focus_pane(self, wid: str) -> None:
        """Focus the pane `wid` (`log|strip`: the log, or the strip under the big map); a hidden pane says so."""
        if not focus_panel(self, wid):
            self.notify(hidden_message(next(p for p in FIGHT_PANELS if p.id == wid)), severity="warning")

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Esc returns to the actions only from the fighters, the details, the log and the one-line choices."""
        if action == "home_pane":
            return isinstance(self.focused, Selector) or getattr(self.focused, "id", None) in HOME_FROM
        return super().check_action(action, parameters)

    def action_home_pane(self) -> None:
        """Esc: the focus goes back to the action list."""
        self.action_focus_pane("actions")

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
        ground = self.session.state.ground
        taken = {R.position(c) for c in self.chars if R.on_grid(c)} | {tuple(o["at"]) for o in ground if o.get("at")}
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
        (new,) = self.session.spawn_object(tpl["name"], 1, at if at is not None else self.spawn_cell())
        self.log_line(f"+ {tpl['name']} added to the ground at {R.fmt_cell(new['at'])}")
        self.actions.rebuild_actions()  # also refreshes the pool list and its "can't handle" dimming
        return len(self.session.state.ground)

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
            if o is not c and not R.dead(o) and R.band_between(c, o, self.grid) == "clinch":
                return f"can't leave: clinched with {o['name']}"
        if sum(not R.dead(o) and not R.fixed(o) for o in self.chars if o is not c) < MIN_FIGHTERS:
            return "can't leave: that would end the fight (add reinforcements first)"
        return None

    def join_blocker(self, c: dict, *, reset: bool) -> str | None:
        """Why the loaded sheet `c` can't join now (None = free to come in).

        Why the loaded sheet `c` can't join now (None = free to come in); `reset` judges them by their
        starting status instead of the saved one.
        """
        if any(R.fid(o) == R.fid(c) for o in self.chars):
            return "already in the fight"
        if err := R.check_scene([*self.chars, c]):
            return err
        view = R.Fighter.stub(c, self.joining_status(c, reset=reset))
        if not standing(view):
            why = out_label(view).strip(" ()") or "out"
            return f"can't join: {why}" + ("" if reset else " (tick reset to bring them in)")
        return None

    def refresh_roster(self) -> None:
        """Redraw everything that lists fighters after the roster changed (without starting a new turn)."""
        ids = [R.fid(c) for c in self.opponents()]
        if self.target_id not in [*ids, SELF]:
            self.target_id = ids[0] if ids else None
        self.actions.rebuild_targets()
        self.actions.rebuild_actions()
        self.refresh_status()

    def leave(self, fid: str) -> str | None:
        """Take a fighter (by id) out of the fight (fleeing). Returns the reason it was refused, or None."""
        if self.over:
            return "the fight is over"
        c = self.by_id(fid)
        if reason := self.leave_blocker(c):
            return reason
        self.notify(f"{c['name']} fled")  # a big event: a toast, whatever the log shows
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
        name, i = c["name"], R.fid(c)
        forgot = []

        def go(scene: R.Scene) -> None:
            R.leave_grid(scene.by_id[i])  # off the map, in no grapple
            forgot.extend(o["name"] for o in scene.fighters if o is not scene.by_id[i] and R.forget_target(o, i))

        self.session.update(go)
        for other in forgot:
            self.log_line(f"{other} is no longer compelled to go after {name}", "dim")
        if self.objectives is not None:
            self.sc.flee(c, self.sides)  # fled, or left through the roster: both count as getting away
        idx = self.order.index(i)
        self.order.pop(idx)
        self.session.leave(c)
        self.init_keys.pop(i, None)
        self.last_action.pop(i, None)
        self.last_target.pop(i, None)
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
        tpl = R.creature_template(cid)
        if R.foot(tpl) > 1:  # a big creature: refused when no square is free for it
            sheet = R.creature_sheet(tpl, tpl["name"])
            probe = R.Fighter.stub(sheet, R.fresh_status(sheet))
            if why := R.room_problem(probe, [x for x in self.chars if R.on_grid(x)], self.grid):
                return why, None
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
        if self.over and self.next_up:  # the last actor already acted; the next in line is up once it resumes
            self.advance_turn()
        status = self.joining_status(c, reset=reset)
        status.pop("position", None)  # a cell from an earlier fight means nothing here
        c = self.session.join(c, status)  # arrives apart from everyone, in no grapple (range key closes)
        die, key = self.roll_initiative(c)
        self.slot_in_order(c, key)
        self.log_line(
            f"+ {c['name']} joins the fight: {fmt_initiative(die, key)}{' (reset)' if reset else ''}", "bold magenta"
        )
        self.log_line("Order: " + self.order_text())
        self.notify(f"{c['name']} joins")
        if place is not None:
            if (cell := place(c)) is not None:
                self.session.place(c, cell)
            self.arrive(c)
        elif self.placement and self.panes_up():  # the user puts them on the map (the cursor starts by an exit)
            self.placing = True
            self.push_screen(PlacementScreen([R.fid(c)], entry=True), lambda _: self.arrive(c))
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
        self.session.save()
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
        nxt = R.RANGES[(R.RANGES.index(R.band_between(self.actor, t, self.grid)) + 1) % len(R.RANGES)]
        try:
            self.session.set_range(self.actor, t, nxt)
        except ValueError as e:
            return self.notify(str(e), severity="warning")
        self.log_line(f"Range {self.actor['name']} / {t['name']} set to {nxt}")
        self.actions.rebuild_actions()
        self.refresh_status()
        return None

    def prepare(self) -> dict | None:
        """The selected action if it can be played now, else None (and a toast saying why)."""
        a = self.selected_action()
        if self.over or not a:
            return None
        reason = self.actions.check(a, real=True)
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
        actor, target = self.actor, None if is_self(a) or Q.area(a) else self.selected_target()
        obj, item = self.actions.chosen_object(), self.actions.chosen_item()
        compel_t = self.actions.chosen_compel_target()
        if self.actions.needs_compel_target(a) and compel_t is None:
            return self.notify(f"{a['name']}: needs a compel target (c)", severity="error")
        fp = None if dry else self.autoplay.fingerprint()  # the situation this move is chosen in
        to, away = self.board.to_for(a), self.away if Q.slipping(a) else None
        land = self.away if Q.landing(a) else None
        state = self.session.state  # where everyone was (the motion's start, the dry run's start)
        if not dry:
            self.stall_before = self.autoplay.stall_view(actor)
        command = R.Command(
            actor=actor,
            action=a,
            target=target,
            object=obj,
            compel_target=compel_t,
            to=to,
            then=self.board.then_for(a),
            away=away,
            land=land,
            item=item,
            aim=self.aim if Q.aims(a) else None,
        )
        if dry:  # a plain step on the state: its result is shown and dropped, nothing to put back
            after, ev = R.step(state, command, self.dice)
            self._log_action(ev, actor, dry=True)
            return self.board.refresh_map(after.view().fighters, "dry run: where they would end up")
        ev = self.session.act(command, self.dice)
        before = None if not self.board.animates() else state.view().fighters
        self._log_action(ev, actor, dry=False)
        return self._finish_action(ev, actor, a, fp, before)

    def _log_action(self, ev: Outcome, actor: dict, *, dry: bool) -> None:
        """do_action(): the turn in the log: the beat, the moves, the rolls, the checks and the flags."""
        tag = "DRY RUN (nothing changed; a real act re-rolls)" if dry else "ACT"
        self.log_line(f"[{tag}] {N.beat(ev, self.grid)}", "yellow" if dry else "bold cyan")
        if mv := ev.first(EV.Moved, phase="before"):
            self.log_line(f"   {actor['name']} moves {R.fmt_cell(mv.frm)} -> {R.fmt_cell(mv.to)}")
        for k in ev.of(EV.Contested):
            vs = ev.names.get(k.vs, k.vs)
            self.log_line(
                f"   vs {vs}: attack {fmt_roll(k.attack.total, k.attack.parts)} "
                f"vs defense {fmt_roll(k.defense.total, k.defense.parts)} "
                f"-> {'beaten' if k.margin > 0 else 'keeps them down'}"
            )
        if (roll := ev.first(EV.Attacked)) is not None:
            self.log_line(
                f"   attack {fmt_roll(roll.attack.total, roll.attack.parts)} "
                f"vs defense {fmt_roll(roll.defense.total, roll.defense.parts)}"
            )
            dmg = "" if ev.result == "miss" else f", damage {sum(e.amount for e in ev.of(EV.Damaged, cause='hit'))}"
            self.log_line(f"   margin {roll.margin} -> {ev.result}{dmg}")
        if mv := ev.first(EV.Moved, phase="after"):
            self.log_line(f"   {actor['name']} then moves {R.fmt_cell(mv.frm)} -> {R.fmt_cell(mv.to)}")
        elif blocked := ev.first(EV.ThenBlocked):
            self.log_line(f"   no move after: {blocked.reason}")
        self.log_strip.log_checks(ev)
        for f in N.flags(ev):
            self.log_line(f"   ! {f}", "red")

    def _finish_action(self, ev: Outcome, actor: dict, a: dict, fp: tuple | None, before: list[dict] | None) -> None:
        """do_action(), a real act: the turn recorded and saved, then animated (when it is) before after_turn()."""
        self.memory.record(R.fid(actor), a["id"], fp)
        self.auto_streak = self.auto_streak + 1 if self.auto_acting else 0  # a user turn (or step) resets it
        self.summaries = []  # a played turn starts the group `s` copies
        self.summary_actor = R.fid(actor)
        self.log_strip.log_summary(ev)
        self.last_target[R.fid(actor)] = self.target_id  # the selection they acted with
        for _i, note in ev.cleanup:
            self.log_line(note, "dim")
        anim = (
            build_animation(ev, before, self.chars, self.grid, tileset=self.tileset, objects=self.session.state.ground)
            if before is not None
            else []
        )
        calls = self.board.turn_callouts(ev, actor, a)
        if not anim:
            if calls:
                self.board.map_view().hold_callouts(calls)
            return self.after_turn(ev, actor)
        callout_frames(anim, calls)
        self.dest, self.away, self.away_mode = None, None, False  # the turn is over: no destination to show
        self.then, self.then_mode, self.aim = None, False, None
        self.refresh_status()
        view = self.board.map_view()

        def done() -> None:
            if calls:
                view.hold_callouts(calls)  # before the next turn begins: its own turn replaces them
            self.after_turn(ev, actor)

        view.play(anim, done)
        return None

    def after_turn(self, ev: Outcome, actor: dict) -> None:
        """The rest of a played turn, once its animation (if any) is over.

        The rest of a played turn, once its animation (if any) is over: one who fled leaves, the fight may end,
        else the next fighter's turn begins (and with it the auto-play delay).
        """
        if self.stall_before is not None:
            self.autoplay.note_stall(self.stall_before)
            self.stall_before = None
        if ev.action:
            self.recent.note(R.fid(actor), ev.action)  # a real turn: recency for the AI's next pick
        if not self.panes_up():
            return None
        if ev.has(EV.Fled):  # got away: out of the fight, and begin_turn ends it if that was the last rival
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
    async def on_event(self, event: events.Event) -> None:
        """Any key or click finishes a running animation first, then does what it does.

        Any key or click finishes a running animation first, then does what it does (a click is seen here
        before the screen gets it, and again when it bubbles back up: by then nothing plays).
        """
        self.board.input_seen(event)
        await super().on_event(event)

    def action_toggle_motion(self) -> None:
        """`Z`: animate turns on the map, or not (logged, in the sub-title; not saved)."""
        self.board.finish_motion()
        self.motion = not self.motion
        self.motion_said = True
        state = "on" if self.motion else "off"
        self.log_line(f"Motion: {state}", "magenta")
        self.notify(f"Motion {state}")
        self.update_subtitle()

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
        """Where the fighters are, in words (N.positions_prose()).

        In turn order, around the last played turn's actor.
        """
        by = {R.fid(c): c for c in self.chars}
        chars = [by[n] for n in self.order if n in by]
        actor = by.get(self.summary_actor)
        return N.positions_prose(chars, self.grid, actor)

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
        self.board.set_expanded(on=False)  # x and d work from the big map too, and bring the panes back
        self.do_action(dry=False)

    def action_dry_run(self) -> None:
        """`d`: dry run (from the big map too, which gives the panes back)."""
        self.board.set_expanded(on=False)
        self.do_action(dry=True)


# ---------------------------------------------------------------------------- scenarios

SCENARIO_EXCLUSIVE = "--scenario sets the map, the cells and the creatures"
FIGHTERS_PATH = R.FIGHTERS_PATH  # the sheets the slot screen offers (--fighters DIR)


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
    return R.find_scenario(arg, folder)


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
    session: R.Session,
    sc: dict,
    slot_files: Iterable[str],
    creature_dir: str | Path,
    grid: dict,
    *,
    sides: dict | None = None,
    lethal: dict | None = None,
    auto: Iterable[str] = (),
    env: str = "",
) -> tuple[list[dict], dict, dict, set, dict, str, str | None, list[str], dict]:
    """Everything a scenario (R.load_scenario()) puts in place, in the fight of `session`.

    Everything a scenario (R.load_scenario()) puts in place, in the fight of `session` (R.open_fight(creature_dir), a
    new folder, so everyone is fresh): the preset sheets and the slot sheets loaded, each preset creature spawned into
    `creature_dir` in file order, presets and slots with `at` on their cells, slots with a zone in it (nearest its
    centre first: the zone becomes their side's), the objects on their cells, then one save. Sides, lethality and
    AI from the presets and slots, `sides` / `lethal` / `auto` (the command line's, each fighter a name or an id; one
    that names nobody is left out) on top; the scene tags are the scenario's plus `env`. Returns (chars, sides, lethal,
    auto, zones, env, map_path, intro, refs), every fighter by id, `refs` the presets' ids -> the fighters' ids
    (objectives call them by preset id). ValueError when a cell can't be used or two fighters share a name or an id.
    """
    session.adopt_map(grid)  # the fight's cells are saved for the scenario's map
    slot_sheets = [R.load(f) for f in slot_files]
    taken = [c["name"] for c in slot_sheets] + preset_names(sc)
    zones = {}
    sheets, placed, refs = _setup_chars(sc, slot_sheets, creature_dir, taken)
    names = [c["name"] for c in sheets]
    if len(set(names)) != len(names):
        dup = next(n for n in names if names.count(n) > 1)
        msg = f"{dup} is already in the scene"
        raise ValueError(msg)
    if err := R.check_scene(sheets):
        raise ValueError(err)
    live = {R.fid(c): session.join(c) for c in sheets}
    chars = list(live.values())
    placed = [(live[R.fid(c)], e) for c, e in placed]
    out_sides, out_lethal, out_auto = _setup_entries(session, placed)
    _setup_zones(session, placed, chars, grid, zones)
    for o in sc["objects"]:
        session.spawn_object(o["name"], 1, o["at"])
    out_sides.update(by_fighter(chars, sides or {}))
    out_lethal.update(by_fighter(chars, lethal or {}))
    out_auto |= set(by_fighter(chars, dict.fromkeys(auto)))
    tags = list(dict.fromkeys([*sc["tags"], *(t.strip() for t in env.split(",") if t.strip())]))
    intro = [f"Scenario: {sc['name']}"] + ([sc["briefing"]] if sc.get("briefing") else [])
    return chars, out_sides, out_lethal, out_auto, zones, ",".join(tags), sc["map_path"], intro, refs


def by_fighter(chars: Iterable[dict], named: dict) -> dict:
    """`named` ({a fighter's name or id: value}, from a command line) keyed by fighter id; unknown ones left out."""
    out = {}
    for n, v in named.items():
        if (c := R.find_fighter(chars, n)) is not None:
            out[R.fid(c)] = v
    return out


def scenario_attitudes(sc: dict, chars: Sequence[dict], attitude: dict | None = None) -> dict:
    """The fight's attitude overrides of a scenario: its presets' `attitude` by fighter id, `attitude` on top.

    `chars` as scenario_setup() returns them (the presets first, in file order); `attitude` the command line's
    ({a fighter's name or id: attitude}; one that names nobody is left out).
    """
    out = {R.fid(c): f["attitude"] for c, f in zip(chars, sc["fighters"], strict=False) if f.get("attitude")}
    out.update(by_fighter(chars, attitude or {}))
    return out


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
    refs = {f["id"]: R.fid(c) for c, f in placed if f.get("id")}
    for c, s in zip(slot_chars, sc["slots"], strict=False):
        chars.append(c)
        placed.append((c, s))
    return chars, placed, refs


def _setup_entries(session: R.Session, placed: list) -> tuple[dict, dict, set]:
    """scenario_setup(): the entries' sides, lethality and AI; those with `at` put on their cells."""
    out_sides, out_lethal, out_auto = {}, {}, set()
    for c, e in placed:
        if e.get("side"):
            out_sides[R.fid(c)] = e["side"]
        if e.get("lethality"):
            out_lethal[R.fid(c)] = e["lethality"]
        if e.get("auto"):
            out_auto.add(R.fid(c))
        if e.get("at") is not None:
            session.place(c, e["at"])
    return out_sides, out_lethal, out_auto


def _setup_zones(session: R.Session, placed: list, chars: list[dict], grid: dict, zones: dict) -> None:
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
        session.place(c, cell)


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
        f"\ninitiative{NBSP}{R.initiative_of(data)} · speed{NBSP}{R.speed(R.Fighter.stub(data, status))}"
    )
    if held := status.get("holding"):
        out.append(f"\nholding {R.held_label(held)}")
    if packed := R.pack_label(R.Fighter.stub(data, status)):
        out.append(f"\n{packed}")
    if worn := R.worn_label(R.Fighter.stub(data, status)):
        out.append(f"\n{worn}")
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
        left = height - (R.tall(grid) + 2)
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


class ScenarioPickScreen(PanelKeys, ScenarioPanes, Screen):
    """The scenario picker (the start menu's New scenario), in the fight screen's frame.

    The scenario picker (the start menu's New scenario), in the fight screen's frame: the `Scenarios` pane (an
    OptionList the height of the screen, two lines a scenario: the name, then the presets' sides and the slot count;
    broken ones dimmed "unusable"), and on the right the highlighted one's map (scenario_map(), its slots lit) over the
    `Briefing` pane (scenario_briefing(), scrolling). Enter (or a click) on a usable one opens the slot screen; on a
    broken one it says why and stays. Esc or ctrl+q quit (nothing written).
    """

    HELP_GROUP = "Scenario pick"
    PANELS = (Panel("scnlist", "Scenarios", "s"), Panel("scnbrief", "Briefing", "b"))
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "play", "Play", tooltip="Fill the highlighted scenario's slots", priority=True),
        Binding("escape", "app.quit", "Quit"),
        *panel_bindings(PANELS),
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
            ol.border_title = title_with_key(self.PANELS[0])
            yield ol
            with Vertical(id="scnright"):
                yield map_pane()
                with VerticalScroll(id="scnbrief", classes="pane") as brief:
                    brief.border_title = title_with_key(self.PANELS[1])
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
                stubs[base + i].sheet["name"] = self.names[v]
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
    """run_scenario(): --side, --lethality and --attitude as {"sides": {name: side}, "lethal": {name: level}, ...}."""
    pairs = {}
    for raw, out_, check, what in (
        (args.side, pairs.setdefault("sides", {}), None, "side"),
        (args.lethality, pairs.setdefault("lethal", {}), AI.LETHALITY, "lethality"),
        (args.attitude, pairs.setdefault("attitude", {}), AI.ATTITUDES, "attitude"),
    ):
        for item in raw:
            name, eq, value = item.partition("=")
            if not eq:
                p.error(f"{item!r}: expected NAME=VALUE with the name of a fighter in this fight")
            if check and value not in check:
                p.error(f"{item!r}: {what} must be one of {', '.join(check)}")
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
    creature_dir = new_fight_folder(args.logs)
    grid = R.load_map(sc["map_path"])
    session = R.open_fight(creature_dir, grid)
    try:
        chars, sides, lethal, auto, zones, env, map_path, intro, refs = scenario_setup(
            session,
            sc,
            files,
            creature_dir,
            grid,
            sides=pairs["sides"],
            lethal=pairs["lethal"],
            auto=args.auto,
            env=args.env,
        )
    except ValueError as e:
        p.error(f"--scenario: {e}")
    for name in [*pairs["sides"], *pairs["lethal"], *pairs["attitude"], *args.auto]:
        if R.find_fighter(chars, name) is None:
            p.error(f"{name!r}: not the name of a fighter in this fight")
    attitudes = scenario_attitudes(sc, chars, pairs["attitude"])
    log_path = None if args.no_log else creature_dir / LOG_FILE
    FightApp(
        chars,
        env,
        args.seed,
        log_path,
        creature_dir,
        sides=sides,
        lethal=lethal,
        attitudes=attitudes,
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


def unknown_entries(session: R.Session, chars: list[dict], folder: str | Path) -> list[str]:
    """The ids the open fight's state records that match no sheet.

    The ids the open fight's state records that match no sheet: neither one loaded nor one in a folder the roster
    offers (the loaded sheets' folders and the fight's own, where a fighter who fled still has theirs).
    """
    ids = {R.fid(c) for c in chars}
    dirs = {Path(c["_path"]).resolve().parent for c in chars} | {Path(folder).resolve()}
    for d in dirs:
        ids |= {f.stem for f in sheet_files(d)}
    return sorted(i for i in session.state.fighters if i not in ids)


def sheet_files(folder: str | Path) -> list[Path]:
    """The .json files of a folder the roster offers sheets from, path order, hidden ones skipped.

    The fighters folder (R.FIGHTERS_PATH) and its subfolders are read with their subfolders (R.data_files()), so a
    sheet the editor moved into a folder is still offered; any other folder (a fight's own) only its own files.
    """
    if isinstance(folder, SET.Layers):  # a setting's fighters: its merged view
        try:
            return R.data_files(folder)
        except SystemExit:
            return []
    folder = Path(folder)
    if not folder.is_dir():
        return []
    if folder.resolve().is_relative_to(Path(R.FIGHTERS_PATH).resolve()):
        return R.data_files(folder)
    return sorted(f for f in folder.glob("*.json") if not f.name.startswith("."))


def parser() -> argparse.ArgumentParser:
    """The command line's parser (built here so the manual's tests can read its options)."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument(
        "files", nargs="*", help="character sheets: files or fighters' names (with the creatures, at least 2)"
    )
    p.add_argument(
        "--creature",
        action="append",
        default=[],
        metavar="ID",
        help="spawn a common creature (from <setting>/common/creatures/) into the fight; repeat for more (two wolves: "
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
        "--attitude",
        action="append",
        default=[],
        metavar="NAME=ATTITUDE",
        help="how the AI plays this fighter: aggressive (default), defensive, passive, avoiding or follow",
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
    p.add_argument(
        "--logs",
        default=str(LOG_DIR),
        help="folder for the fights' folders, each with its log.txt and narration.txt (default: data/logs/)",
    )
    p.add_argument("--no-log", action="store_true", help="don't write log.txt and narration.txt")
    p.add_argument(
        "--resume",
        metavar="DIR",
        help="go on with a fight: its folder (data/logs/<date>_<time>/). Its sheets, sides, lethality, scene "
        "tags, AI-played fighters, map and deploy zones come back (fight.settings), the log goes on "
        "in the same file; --side, --lethality, --attitude, --env, --delay, --map and --zone given too win, "
        "--auto adds, and sheet files given too join",
    )
    p.add_argument(
        "--map",
        help="the map: a file or a map's name (default: the map picker, else the map named Arena; with --resume, the "
        "fight's own). Cells given with --place / --zone are this map's (without it, the "
        "default arena's)",
    )
    p.add_argument(
        "--maps",
        metavar="DIR",
        default=R.MAPS_PATH,  # the object itself: apply_setting() tells it from a folder given
        help="the folder the map picker lists (default: <setting>/maps/). The picker is shown for "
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
        help=f"how the map is drawn: a tileset's name ({', '.join(TILESETS)}) or a tileset file "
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
        default=R.SCENARIOS_PATH,  # the object itself: apply_setting() tells it from a folder given
        help="the folder of scenarios (default: <setting>/scenarios/); the start menu's New scenario lists them",
    )
    p.add_argument(
        "--tournament",
        metavar="PATH|NAME",
        help="play a knockout tournament: a file, or the file stem or name of one in --tournaments DIR. Its "
        "bracket screen comes first; --seed sets the draws, --auto NAME starts a participant on the AI",
    )
    p.add_argument(
        "--tournaments",
        metavar="DIR",
        default=R.TOURNAMENTS_PATH,  # the object itself: apply_setting() tells it from a folder given
        help="the folder of tournaments (default: <setting>/tournaments/)",
    )
    p.add_argument(
        "--campaign",
        metavar="PATH|NAME",
        help="play a campaign: a file, or the file stem or name of one in --campaigns DIR. The party screen comes "
        "first, then the campaign screen; --auto NAME starts a party fighter on the AI",
    )
    p.add_argument(
        "--campaigns",
        metavar="DIR",
        default=R.CAMPAIGNS_PATH,  # the object itself: apply_setting() tells it from a folder given
        help="the folder of campaigns (default: <setting>/campaigns/); the start menu's New campaign lists them",
    )
    p.add_argument(
        "--fighters",
        metavar="DIR",
        default=FIGHTERS_PATH,  # the object itself: apply_setting() tells it from a folder given
        help="the sheets the slot screen offers (default: <setting>/fighters/)",
    )
    SET.add_argument(p)
    return p


FOLDER_OPTIONS = {  # the per-folder options and the constant each defaults to (settings.activate() sets them)
    "maps": ("fights.engine.resolve", "MAPS_PATH"),
    "scenarios": ("fights.engine.resolve", "SCENARIOS_PATH"),
    "tournaments": ("fights.engine.resolve", "TOURNAMENTS_PATH"),
    "campaigns": ("fights.engine.resolve", "CAMPAIGNS_PATH"),
    "fighters": ("fights.fight", "FIGHTERS_PATH"),
}


def apply_setting(p: argparse.ArgumentParser, args: argparse.Namespace, setting: SET.Setting | None = None) -> None:
    """main(): the setting made active (`setting`, else --setting, the run's own with --resume, or the default).

    Each per-folder option not given (--maps DIR, ...) is then the setting's layers of that kind; a given one keeps
    its folder (args.given_folders remembers which, so another setting picked on the start menu keeps them too).
    """
    if not hasattr(args, "given_folders"):
        args.given_folders = {k for k in FOLDER_OPTIONS if getattr(args, k, None) is not p.get_default(k)}
    if setting is None:
        SET.activate_from(p, args)
    else:
        SET.activate(setting)
    for k, (module, attr) in FOLDER_OPTIONS.items():
        if k not in args.given_folders:
            setattr(args, k, getattr(sys.modules[module], attr))


def _apply_paths(p: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """main(): sheets and --map found by name too, --tiles checked, --common and --common-creatures set."""
    try:
        args.files = [FN.lookup(f, args.fighters) for f in args.files]
        if args.map:
            args.map = FN.lookup(args.map, args.maps)
    except SystemExit as e:
        p.error(str(e))
    if args.tiles:
        try:
            load_tileset(args.tiles)
        except SystemExit as e:
            p.error(f"--tiles: {e}")
    if args.common or args.common_creatures:
        R.use_library(R.library(args.common, None, args.common_creatures))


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


def main_picker(p: argparse.ArgumentParser, args: argparse.Namespace) -> int | None:
    """The start menu's New scenario: the scenario picker, then its fight (None: no usable scenario, no picker)."""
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
        "attitude": {},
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
        "round": 1,
    }


def _resume_settings(args: argparse.Namespace) -> dict:
    """main() with --resume: the fight's settings; args.files becomes its sheets still there, then the given ones."""
    saved = load_settings(args.resume)
    found = []
    for f in saved["sheets"]:
        # the folder may have moved: try the sheet next to the settings, then by name in the fighters folder
        # (a fight recorded before the sheets moved to a fighters folder finds them there), then a uuid-named sheet
        # anywhere under it (moved into a subfolder)
        alt = next(
            (str(a) for a in (Path(args.resume) / Path(f).name, Path(args.fighters) / Path(f).name) if a.is_file()),
            None,
        ) or (str(moved) if (moved := FN.find_moved(f, args.fighters)) else None)
        if Path(f).exists() or alt:
            found.append(f if Path(f).exists() else alt)
        else:
            print(f"--resume: {f} is gone, going on without it", file=sys.stderr)
    known = {os.path.abspath(f) for f in found}  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
    args.files = found + [f for f in args.files if os.path.abspath(f) not in known]  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
    return saved


def fight_log_path(folder: Path) -> Path:
    """The log of the fight in `folder` (LOG_FILE in it), an older fight's log moved in first.

    An older fight kept its log beside the folder as `<folder>.txt`: when only that one exists it is moved into the
    folder, so the resumed fight appends to it; with both, the old one is left where it is (the log notes it).
    """
    path = folder / LOG_FILE
    old = old_log(path)
    if old.exists() and not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        old.replace(path)
    return path


def new_fight_folder(logs: str | Path) -> Path:
    """A new fight's folder under `logs`: `<date>_<time>`, made unique.

    `_2`, `_3` ... go after the name when that folder exists (two fights started from the start menu within a second).
    """
    stamp = f"{dt.datetime.now().astimezone():%Y-%m-%d_%H%M%S}"
    folder, n = Path(logs) / stamp, 2
    while folder.exists():
        folder, n = Path(logs) / f"{stamp}_{n}", n + 1
    return folder


def _open_main_fight(args: argparse.Namespace, grid: dict | None = None) -> R.Session:
    """main(): the fight's folder (a new one, or --resume's) opened on `grid`, --reset applied; its session."""
    # the fight's folder: its log, its state and its spawned creatures
    creature_dir = new_fight_folder(args.logs)
    if args.resume:  # the same folder, with its log
        creature_dir = Path(args.resume)
        args.logs = str(creature_dir.parent)
    session = R.open_fight(creature_dir, grid, args.files)  # a new folder has no state: a new fight is fresh
    if args.reset and args.resume:  # everyone back to their starting status, nothing on the ground, every trap live
        session.reset(list(session.state.fighters))
    elif args.reset:
        print("--reset: a new fight always starts fresh (it only means something with --resume)", file=sys.stderr)
    return session


def _main_sheets(p: argparse.ArgumentParser, args: argparse.Namespace) -> list[dict]:
    """main(): the sheets loaded and checked for a fight that can go on (before anything is written)."""
    sheets = [R.load(f) for f in args.files]
    if len({c["name"] for c in sheets}) != len(sheets):
        p.error("character names must be unique")
    if err := R.check_scene(sheets):
        p.error(err)
    templates = [R.creature_template(cid) for cid in args.creature]  # unknown id: exits with the known ones
    if sum(not R.fixed(c) for c in sheets + templates) < MIN_FIGHTERS:  # a trap doesn't make a fight
        p.error("need at least two characters")
    return sheets


def _main_chars(
    p: argparse.ArgumentParser, args: argparse.Namespace, session: R.Session, sheets: list[dict]
) -> list[dict]:
    """main(): the sheets joined and the creatures spawned and joined, checked for a fight that can go on."""
    creature_dir = session.folder
    chars = [session.join(c) for c in sheets]
    if args.resume:
        for i in unknown_entries(session, chars, creature_dir):
            print(f"{R.STATE}: no sheet for {i} (deleted?), its entry is kept", file=sys.stderr)
    for cid in args.creature:
        chars += [session.join(c) for c in R.spawn_creature(cid, creature_dir, [c["name"] for c in chars])]
    if sum(not R.dead(c) and not R.fixed(c) for c in chars) < MIN_FIGHTERS or not any(
        standing(c) and not R.fixed(c) for c in chars
    ):
        p.error("the fight is already over: fewer than two characters alive, or nobody standing (use --reset)")
    return chars


def _main_pairs(
    p: argparse.ArgumentParser, args: argparse.Namespace, saved: dict, chars: list[dict]
) -> tuple[dict, dict, dict]:
    """main(): the sides, lethality and attitudes (by fighter id), saved ones overridden by the command line's."""
    sides = dict(chars[0].session.state.sides)  # the fight state's own
    lethal = dict(saved["lethal"])
    ids = {R.fid(c) for c in chars}
    attitudes = {i: v for i, v in saved.get("attitude", {}).items() if i in ids}
    for raw, out_, check, what in (
        (args.side, sides, None, "side"),
        (args.lethality, lethal, AI.LETHALITY, "lethality"),
        (args.attitude, attitudes, AI.ATTITUDES, "attitude"),
    ):
        for item in raw:
            name, _, value = item.partition("=")
            if not _ or (c := R.find_fighter(chars, name)) is None:
                p.error(f"{item!r}: expected NAME=VALUE with the name of a fighter in this fight")
            if check and value not in check:
                p.error(f"{item!r}: {what} must be one of {', '.join(check)}")
            out_[R.fid(c)] = value.strip()
    return sides, lethal, attitudes


def _main_map(p: argparse.ArgumentParser, args: argparse.Namespace, saved: dict) -> tuple[str | None, list | None]:
    """main(): the map's path (None: the default arena) and the map picker's catalog (None: no picker)."""
    map_path = os.path.abspath(args.map) if args.map else saved["map"]  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
    if map_path and not args.map and (moved := FN.find_moved(map_path, args.maps)) is not None:
        map_path = str(moved)  # itself, or a uuid-named map moved into a subfolder of the maps folder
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
            map_path = None if os.path.abspath(path) == os.path.abspath(R.default_map_path()) else os.path.abspath(path)  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
        else:
            catalog = found
    return map_path, catalog


def _main_zones(
    p: argparse.ArgumentParser, args: argparse.Namespace, saved: dict, grid: dict, *, chars: list[dict], sides: dict
) -> dict:
    """main(): the deploy zones, the resumed fight's that still fit, then --zone's."""
    zones = {}
    for side, written in saved["zones"].items():  # a resumed fight's zones, unless the map changed under them
        rect = zone_on(written, grid)
        if rect is not None and zone_problem(side, rect, grid, [], sides) is None:
            zones[side] = rect
        else:
            print(f"--resume: the {side} zone doesn't fit {grid['name']}, going on without it", file=sys.stderr)
    for item in args.zone:  # given ones win, side by side
        try:
            side, rect = parse_zone(item)
            rect = R.zone_to_cells(rect, grid)
        except ValueError as e:
            p.error(f"--zone {item!r}: {e}")
        if why := zone_problem(side, rect, grid, chars, sides):
            p.error(f"--zone {item!r}: {why}")
        zones[side] = rect
    return zones


def zone_on(rect: Sequence[int], grid: dict) -> tuple | None:
    """A zone as written (a 5th number its level) as cells of `grid` (R.zone_to_cells()); None for a missing level."""
    try:
        return R.zone_to_cells(rect, grid)
    except ValueError:
        return None


def _main_place(p: argparse.ArgumentParser, args: argparse.Namespace, chars: list[dict], grid: dict) -> None:
    """main(): --place's fighters (a name or an id) put on their cells (and saved)."""
    session = chars[0].session
    for item in args.place:
        name, _, cell = item.partition("=")
        if not _ or (c := R.find_fighter(chars, name)) is None:
            p.error(f"--place {item!r}: expected NAME=X,Y with the name of a fighter in this fight")
        try:
            session.place(c, R.parse_cell(cell, grid))
        except (SystemExit, ValueError) as e:
            p.error(f"--place {item!r}: {e}")


def has_target(args: argparse.Namespace) -> bool:
    """The command line says what to play: sheets, a creature, --resume, --scenario, --tournament or --campaign."""
    return bool(args.files or args.creature or args.resume or args.scenario or args.tournament or args.campaign)


def main() -> int:
    """The fight screen's command line: the start menu, or what the command line says to play (run_target())."""
    p = parser()
    args = p.parse_args()
    apply_setting(p, args)
    _apply_paths(p, args)
    if not has_target(args):
        from fights.ui.fight import start as FS  # noqa: PLC0415  it builds on this module (the paths below)

        return FS.menu(p, args)
    return run_target(p, args)


def run_target(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """A campaign or a tournament (or --resume on one's folder), a scenario, or a fight of the sheets.

    What the command line says to play, and what the start menu chose (its Choice made into these arguments).
    """
    if args.campaign or (args.resume and (Path(args.resume) / C.STATE_FILE).is_file()):
        from fights.ui.fight import campaign as FC  # noqa: PLC0415  it builds on this module (FightApp)

        return FC.run_campaign(p, args) if args.campaign else FC.resume_campaign(p, args)
    if args.tournament or (args.resume and (Path(args.resume) / T.STATE_FILE).is_file()):
        from fights.ui.fight import tournament as FT  # noqa: PLC0415  it builds on this module (FightApp)

        return FT.run_tournament(p, args) if args.tournament else FT.resume_tournament(p, args)
    if args.scenario:
        return _main_scenario(p, args)
    return _main_fight(p, args)


def _main_fight(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """A fight of the sheets and creatures given, or the fight in --resume's folder."""
    saved = _default_settings()
    if args.resume:
        saved = _resume_settings(args)
    if len(args.files) + len(args.creature) < MIN_FIGHTERS:
        p.error("need at least two characters")
    map_path, catalog = _main_map(p, args, saved)
    grid = R.load_map(map_path)
    sheets = _main_sheets(p, args)
    session = _open_main_fight(args, grid)
    creature_dir = session.folder
    chars = _main_chars(p, args, session, sheets)
    log_path = None if args.no_log else fight_log_path(creature_dir)
    sides, lethal, attitudes = _main_pairs(p, args, saved, chars)
    ids = {R.fid(c) for c in chars}
    for name in args.auto:
        if R.find_fighter(chars, name) is None:
            p.error(f"--auto {name!r}: not the name of a fighter in this fight")
    auto = {n for n in saved["auto"] if n in ids} | set(by_fighter(chars, dict.fromkeys(args.auto)))  # a saved
    # fighter no longer here is dropped
    zones = _main_zones(p, args, saved, grid, chars=chars, sides=sides)
    _main_place(p, args, chars, grid)
    FightApp(
        chars,
        args.env or ",".join(sorted(session.state.env)),
        args.seed,
        log_path,
        creature_dir,
        sides=sides,
        lethal=lethal,
        attitudes=attitudes,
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
        scenario_state=_scenario_state(session, saved, reset=args.reset),
    ).run()
    return 0


def _scenario_state(session: R.Session, saved: dict, *, reset: bool = False) -> dict:
    """main(): the scenario progress a fight goes on with.

    The fight state's; else, for a fight saved before it moved there, its settings' (the round alone for a fight with
    no scenario); a new one after --reset.
    """
    if session.state.scenario is not None:
        return dict(session.state.scenario)
    return {"round": 1} if reset else saved["scenario_state"] or {"round": saved["round"]}


if __name__ == "__main__":
    sys.exit(main())
