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
PATH|NAME, of --campaigns DIR) is a party through a branching line of scenarios; a world (--world PATH|NAME, of
--worlds DIR) is walked as a chronicle, its places played as scenario fights. fight.py with nothing to play (no
sheets, --creature, --resume, --scenario, --tournament, --campaign or --world) opens the start menu: go on with a
saved fight, tournament, campaign or chronicle of --logs DIR, or a new fight (sheets of --fighters DIR, common
creatures), scenario (a picker of --scenarios DIR), tournament (--tournaments DIR), campaign (--campaigns DIR) or world
(--worlds DIR); the menu comes back when it ends.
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
from fights.engine import campaign as C
from fights.engine import world as W
from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import filenames as FN
from fights.engine import npcs as NP
from fights.engine import objectives as OB
from fights.engine import paths
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine.steps import query as Q
from fights.engine import narration as N
from fights.engine import tournament as T
from fights.engine.state import copy_status
from fights.engine.fightfiles import (  # re-exported: F.load_settings, F.sheet_card, ... (Textual-free)
    DELAY,
    MIN_FIGHTERS,
    ZONE_NUMS,
    SETTINGS,
    SETTINGS_VERSION,
    NBSP,
    load_settings,
    _settings_ids,
    map_file,
    scenario_raw,
    lint_scenario_file,
    scenario_entries,
    sheet_options,
    sheet_name,
    sheet_card,
)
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
    RosterPanel,
    meter,
    pack,
    side_words,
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

from fights.present.fight import keys as FK
from fights.present.fight.logic import (  # re-exported: F.new_dice, F.MAP_MIN_ROWS (Textual-free)
    MAP_MIN_ROWS,
    FightLogic,
    new_dice,
)
from fights.ui.fight.keys import FIGHT_PANELS
from fights.present import events as EV_P
from fights.present.fight import screens as FD
from fights.present.fight.screen import FightPresenter
from fights.present.presenter import Presenter, Program
from fights.ui.presenter_host import (
    PresenterApp,
    PresenterModal,
    PresenterScreen,
    screen_bindings,
    stylesheet,
    textual_binding,
)
from fights.ui.panels import Panel, PanelKeys, focus_panel, hidden_message, panel_bindings, title_with_key
from fights.ui.fight.panes import (  # re-exported: F.RightPane
    RightPane,
)
from fights.present.fight.setup import (  # re-exported: F.scenario_setup, F.misfits, ... (Textual-free)
    parse_zone,
    zone_problem,
    misfits,
    file_note,
    text_lines,
    map_preview,
    SCENARIO_EXCLUSIVE,
    find_scenario,
    preset_names,
    scenario_setup,
    by_fighter,
    scenario_attitudes,
    _setup_chars,
    _setup_entries,
    _setup_zones,
    _scenario_pairs,
    delay_arg,
    unknown_entries,
    sheet_files,
    _resume_settings,
    fight_log_path,
    new_fight_folder,
    _open_main_fight,
    _main_sheets,
    _main_chars,
    _main_pairs,
    _main_map,
    _main_zones,
    zone_on,
    _main_place,
    has_target,
    _scenario_state,
    FightSetup,
    default_settings,
    fight_setup,
    scenario_file,
    scenario_given,
    scenario_fight_setup,
    picker_entries,
    WEB_NOT_HERE,
    web_setup,
)
from fights.present.scenario import (  # re-exported: F.scenario_map, F.bottom_rows, ...
    scenario_stubs,
    place_text,
    zone_words,
    SLOT_TINT,
    BRIEF_MIN,
    scenario_colors,
    place_cells,
    scenario_objects,
    scenario_map,
    goal_text,
    _goal_rest_text,
    wave_when,
    wave_repeat,
    wave_arrivals,
    scenario_briefing,
    bottom_rows,
)
from fights.ui.ticks import Tick  # re-exported: F.Tick (the sides screen's AI boxes)

if TYPE_CHECKING:
    from fights.engine.events import Outcome
    from collections.abc import Callable, Iterable, Sequence

    from textual.dom import DOMNode
    from textual.selection import Selection

LOG_DIR = paths.LOGS
MIN_CELLS = 10  # the placement screen's map window is never smaller than this many cells either way
FOOT_MARK = "▒▒"  # the placement screen: a big fighter's footprint under the cursor (its cells but the cursor's)


# ---------------------------------------------------------------------------- deploy zones and the status order


zone_rect, level_first, pairs = PO.zone_rect, PO.level_first, PO.pairs  # the engine's placement rules, re-exported
in_zone, zone_cells, nearest_zone_cell = PO.in_zone, PO.zone_cells, PO.nearest_zone_cell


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


class TargetScreen(PresenterModal):
    """T's target list (fights.present.fight.screens.TargetPick) as FightApp draws it (dialog_screen())."""

    HELP_GROUP = FD.TargetPick.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = [
        b for b in screen_bindings(FD.TargetPick) if b.show
    ]  # the key reference's rows


class EnvScreen(PresenterModal):
    """e's scene tags (SceneTags) as FightApp draws it."""

    HELP_GROUP = FD.SceneTags.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = [
        b for b in screen_bindings(FD.SceneTags) if b.show
    ]  # the key reference's rows


class SpawnScreen(PresenterModal):
    """n's add-object screen (Spawn) as FightApp draws it."""

    HELP_GROUP = FD.Spawn.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = [b for b in screen_bindings(FD.Spawn) if b.show]  # the key reference's rows


def dialog_screen(base: type[PresenterModal], presenter: Presenter) -> PresenterModal:
    """`presenter`'s screen in FightApp: a class of `base`'s (TargetScreen, ...) with its bindings and its CSS."""
    attrs = {
        "CSS": stylesheet(presenter.view(), base.__name__),
        "BINDINGS": screen_bindings(type(presenter)),
        "HELP_GROUP": presenter.HELP_GROUP,
        "PANELS": presenter.PANELS,
        "__module__": __name__,
    }
    return type(base.__name__, (base,), attrs)(presenter)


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


# The fight screen's keys (fights.present.fight.keys.KEY_GROUPS, the kit's rows) as Textual's Bindings: FightApp's
# BINDINGS are this table flattened, and the manual's key reference reads it
KEY_GROUPS: list[tuple[str, list[Binding]]] = [
    (name, [textual_binding(b) for b in group]) for name, group in FK.KEY_GROUPS
]
MAP_SUBLINE = FK.MAP_SUBLINE  # the Map group's rows after it are MapView's own keys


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


HOME_FROM = ("side", "detailbox", "log", "strip")  # the panes Esc leaves: to the action list (the strip: the map)


FIGHT_CSS = """
* { scrollbar-size-vertical: 1; }
Selector { height: 1; padding: 0 1; background: $boost; }
Selector:focus { background: $primary 40%; }
OptionList:focus { border: round $warning; }
#side:focus-within, #mappane:focus-within, #detailbox:focus-within, #logpane:focus-within { border: round $warning; }
#logpane:focus-within { background-tint: $foreground 5%; }
"""  # what FightApp's CSS gave every screen (its dialogs' lists and selectors); the fight screen's own is the view's

# the presenter's names FightApp keeps as Textual's (or its own), never forwarded
APP_OWN = frozenset({"BINDINGS", "HELP_GROUP", "PANELS", "action_keys", "focused", "on_timer", "handle", "press"})


class FightScreen(PresenterScreen):
    """FightPresenter drawn in FightApp: no bindings of its own (the app's answer the keys, as before)."""

    AUTO_FOCUS = "#log"  # FightApp's first focus (behind a map picker or placement): the presenter's from the start

    def on_click(self, ev: events.Click) -> None:
        """A click on the roster (#status): its line, to the presenter (a fighter's line makes them the target)."""
        w = ev.widget
        if w is not None and w.id == "status" and self.known(w) is not None:
            off = ev.get_content_offset(w)
            if off is not None:
                self.deliver(EV_P.Click("status", None, (off.x, off.y)))

    delivering = 0  # an event is being handed to the presenter (the screen is drawn at its end)

    def deliver(self, event: EV_P.Event) -> bool:
        """Hand `event` to the presenter, then draw (a forwarded call meanwhile waits for that draw)."""
        self.delivering += 1
        try:
            taken = self.presenter.handle(event)
        finally:
            self.delivering -= 1
        self.redraw()
        return taken

    def redraw(self) -> None:
        """The view drawn again; Act and Dry run disabled as their parts are (the view's #controls are hidden)."""
        super().redraw()
        for pid in ("act", "dry"):
            w, part = self.widgets.get(pid), self.presenter.parts[pid]  # type: ignore[attr-defined]
            if w is not None and w.disabled != part.disabled:
                w.disabled = part.disabled

    def on_mount(self) -> None:
        """The big map's log strip tells the presenter when it is scrolled (it follows only at the bottom)."""
        if (w := self.widgets.get("strip")) is not None:
            self.watch(w, "scroll_y", self.strip_moved, init=False)

    def strip_moved(self) -> None:
        """The strip was scrolled: at its bottom or not, to the presenter (LogStrip.strip_scrolled())."""
        w, fight = self.widgets["strip"], self.presenter
        fight.parts["strip"].bottom = w.scroll_y >= w.max_scroll_y  # type: ignore[attr-defined]
        fight.log_strip.strip_scrolled()  # type: ignore[attr-defined]
        self.redraw()

    def on_resize(self, ev: events.Resize) -> None:
        """The screen's new size: the presenter lays the fight out again (EV.Resized)."""
        self.deliver(EV_P.Resized(ev.size.width, ev.size.height))


class _OneFight(Program):
    """FightApp's program: the fight presenter it built."""

    TITLE = "Brawl"

    def __init__(self, fight: FightPresenter) -> None:
        """The program of `fight`."""
        self.fight = fight

    def first(self) -> FightPresenter:
        """The fight."""
        return self.fight


class FightApp(PresenterApp):
    """The fight screen in Textual: FightPresenter (fights.present.fight.screen) drawn by the Textual adapter.

    The presenter holds the fight (FightLogic's state and areas); FightApp forwards them (`app.board`, `app.over = ...`,
    `app.begin_turn()`: FIGHT_STATE, and any name of the presenter's), keeps the fight's Textual bindings (KEY_GROUPS,
    as before: an owner's own BINDINGS and check_action() join them) and the dialogs (ModalScreens). A subclass app (a
    tournament's match, a campaign's step, a place) overrides FightLogic's methods on the app as before: the presenter
    calls those overrides (its hooks, fight_hooks()), and an override's super() reaches the presenter's own.
    """

    PANELS = FIGHT_PANELS  # the panel keys (ui/fight/keys.py); the bindings are in KEY_GROUPS
    CSS = FIGHT_CSS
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
        """Set up the fight of `chars` (the sheets loaded), with the options of the command line (FightSetup's)."""
        setup = FightSetup(
            chars=chars,
            env=env,
            seed=seed,
            log_path=log_path,
            creature_dir=creature_dir,
            sides=sides,
            lethal=lethal,
            attitudes=attitudes,
            auto=auto,
            delay=DELAY if delay is None else delay,
            map_path=map_path,
            placement=placement,
            zones=zones,
            maps=maps,
            maps_folder=maps_folder,
            tiles=tiles,
            motion=motion,
            variety=variety,
            callouts=callouts,
            fold_blocked=fold_blocked,
            intro=intro,
            scenario=scenario,
            scenario_name=scenario_name,
            objectives=objectives,
            waves=waves,
            scenario_state=scenario_state,
        )
        self._redraw_due = False
        fight = FightPresenter(setup, hooks=fight_hooks(self), owner_data=owner_data(type(self)))
        fight.maps["map"].whole_motion = False  # a motion's frames drawn one by one, on the app's timers, as before
        fight.markup_titles = True  # Textual reads the border titles' markup, as it did
        super().__init__(_OneFight(fight))
        self.fight = fight

    # ------------------------------------------------------------------ the presenter's state, forwarded
    def __getattr__(self, name: str) -> object:
        """A name the app hasn't: the fight presenter's (its state and areas)."""
        fight = self.__dict__.get("fight")
        if fight is None or name.startswith("__"):
            raise AttributeError(name)
        try:
            got = getattr(fight, name)
        except AttributeError:
            msg = f"{type(self).__name__!r} object has no attribute {name!r}"
            raise AttributeError(msg) from None
        self.redraw_soon()  # an area reached from outside (app.actions.set_target(...)) may change what is shown
        return got

    def __setattr__(self, name: str, value: object) -> None:
        """A name of the presenter's state goes to the presenter (and the screen is drawn again); others to the app."""
        fight = self.__dict__.get("fight")
        if fight is not None and name in vars(fight) and name not in APP_OWN and not hasattr(App, name):
            setattr(fight, name, value)
            self.redraw_soon()
            return
        super().__setattr__(name, value)

    @property
    def ready(self) -> bool:
        """The fight has started (its map and log fit): the presenter's `ready` (for tests)."""
        fight = self.__dict__.get("fight")
        return bool(fight is not None and fight.ready)

    @ready.setter
    def ready(self, value: bool) -> None:
        """The adapter's "the first screen is up" is not the fight's start: kept apart."""
        self.__dict__["screen_up"] = value

    @property
    def sub_title(self) -> str:
        """The header's sub-title: the presenter's."""
        fight = self.__dict__.get("fight")
        return fight.sub_title if fight is not None else self.__dict__.get("_sub_title", "")

    @sub_title.setter
    def sub_title(self, value: str) -> None:
        """The header's sub-title, given to the presenter (its view's header)."""
        fight = self.__dict__.get("fight")
        if fight is None:
            self.__dict__["_sub_title"] = value
        else:
            fight.sub_title = value
            self.redraw_soon()

    @property
    def maps(self) -> list | None:
        """The map picker's maps (FightLogic.map_catalog; None: no picker)."""
        return self.fight.map_catalog

    @maps.setter
    def maps(self, value: list | None) -> None:
        """The map picker's maps."""
        self.fight.map_catalog = value

    @property
    def fight_screen(self) -> FightScreen | None:
        """The screen drawing the fight (None before it is up)."""
        return next((s for s in self.screen_stack if isinstance(s, FightScreen)), None)

    def _get_dom_base(self) -> DOMNode:
        """app.query() looks in the fight's screen (FightApp's widgets were the default screen's before)."""
        return self.fight_screen or super()._get_dom_base()

    def dialog_open(self) -> bool:
        """A screen is up over the fight's (a dialog, the keys screen)."""
        return self.screen is not self.fight_screen

    def redraw_soon(self) -> None:
        """The fight screen drawn again once the current handler is done (once, however often it is asked)."""
        if self.__dict__.get("_redraw_due", True) or not self.is_running:
            return
        self._redraw_due = True
        self.call_later(self._redraw)

    def redrawn(self) -> None:
        """After a call from outside the screen's events: the screen drawn now (inside one, at its end).

        A test's app.action_act(), a dialog's app.join(): the widgets then say what the presenter does.
        """
        screen = self.fight_screen
        if screen is not None and not screen.delivering and screen.is_attached and self.is_running:
            screen.redraw()
        else:
            self.redraw_soon()

    def _redraw(self) -> None:
        """The fight screen drawn from the presenter's state."""
        self._redraw_due = False
        screen = self.fight_screen
        if screen is not None and screen.is_attached:
            screen.redraw()

    # ------------------------------------------------------------------ Textual's side
    def on_mount(self, event: events.Mount) -> None:
        """The tileset for the theme, the presenter's size, then the fight's screen (its start: FightPresenter's).

        PresenterApp's own on_mount isn't run (prevent_default): this one pushes the fight's screen.
        """
        event.prevent_default()
        self.title = "Brawl"
        self.pick_tiles()  # no argument: at the start
        if not self.tiles:
            self.theme_changed_signal.subscribe(self, self.pick_tiles)
        self.fight.size = tuple(self.size)
        attrs = {"CSS": stylesheet(self.fight.view(), "FightScreen"), "__module__": __name__}
        self.push_screen(type("FightScreen", (FightScreen,), attrs)(self.fight))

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

    def on_unmount(self) -> None:
        """The app closes: the round in progress goes to the narration log, the log file is closed."""
        self.fight.close()

    def dark_theme(self) -> bool:
        """The theme is a dark one (the roster's backgrounds)."""
        return self.current_theme.dark if self.current_theme else True

    # ------------------------------------------------------------------ actions
    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Esc returns to the actions only from the fighters, the details, the log and the one-line choices."""
        if action == "home_pane":
            return isinstance(self.focused, Selector) or getattr(self.focused, "id", None) in HOME_FROM
        return super().check_action(action, parameters)

    async def on_event(self, event: events.Event) -> None:
        """Any key or click finishes a running animation first, then does what it does.

        Any key or click finishes a running animation first, then does what it does (a click is seen here
        before the screen gets it, and again when it bubbles back up: by then nothing plays).
        """
        if isinstance(event, (events.Key, events.MouseDown)) and "fight" in self.__dict__:
            self.board.input_seen()
            self.redraw_soon()
        await super().on_event(event)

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
        """ctrl+c copies the text selected in the log (FightPresenter's), then the selection goes, as before."""
        had = self.fight.text_selected.get("log", "")
        FightPresenter.action_copy_log(self.fight)
        if had:
            self.screen.clear_selection()
            self.fight.text_selected["log"] = ""

    # ------------------------------------------------------------------ the dialogs (the presenter's hooks)
    def after_dialog(self, done: Callable[..., None]) -> Callable[..., None]:
        """`done` for a dialog's result, then the fight screen drawn (the result changed the fight)."""

        def answered(*value: object) -> None:
            done(*value)
            self.redrawn()

        return answered

    def open_map_pick(self, done: Callable[[str | None], None]) -> None:
        """The map picker (MapPickScreen), then `done(the map picked)`."""
        self.push_screen(MapPickScreen(self.maps, self.maps_folder), self.after_dialog(done))

    def open_placement(self, ids: list[str], done: Callable[[], None], *, entry: bool = False) -> None:
        """The placement screen (PlacementScreen) for `ids`, then `done()`."""
        self.push_screen(PlacementScreen(ids, entry=entry), self.after_dialog(lambda _: done()))

    def open_scene_tags(self, done: Callable[[str | None], None]) -> None:
        """The scene tags dialog (EnvScreen)."""
        dialog = FD.SceneTags(self.env_text, self.grid.get("tags") or ())
        self.push_screen(dialog_screen(EnvScreen, dialog), self.after_dialog(done))

    def open_target_pick(self, done: Callable[[str | None], None]) -> None:
        """The target list (TargetScreen)."""
        dialog = FD.TargetPick(self.actions.target_items(), self.target_id)
        self.push_screen(dialog_screen(TargetScreen, dialog), self.after_dialog(done))

    def open_sides(self, done: Callable[[], None]) -> None:
        """The sides screen (SidesScreen), then `done()`."""
        self.push_screen(SidesScreen(), self.after_dialog(lambda _: done()))

    def open_spawn(self) -> None:
        """The add-object screen (SpawnScreen)."""
        self.push_screen(dialog_screen(SpawnScreen, FD.Spawn(self.fight)), self.after_dialog(lambda _: None))

    def open_roster(self) -> None:
        """The roster screen (RosterScreen)."""
        self.push_screen(RosterScreen(), self.after_dialog(lambda _: None))


def _forwarded(name: str, impl: object) -> object:
    """FightApp's forwarder of the presenter's `name`: its own implementation (FightPresenter's), then a redraw.

    An owner's override's super() lands here, so it reaches the presenter's own code, not the override again.
    """
    if isinstance(impl, property):

        def get(self: FightApp) -> object:
            self.redraw_soon()  # what it gives (an area) may be acted on
            return impl.fget(self.fight)  # type: ignore[misc]

        def put(self: FightApp, value: object) -> None:
            impl.fset(self.fight, value)  # type: ignore[misc]
            self.redraw_soon()

        return property(get, put if impl.fset is not None else None, doc=impl.__doc__)

    def forward(self: FightApp, *args: object, **kw: object) -> object:
        out = impl(self.fight, *args, **kw)  # type: ignore[operator]
        self.redrawn()
        return out

    forward.__name__ = forward.__qualname__ = name
    forward.__doc__ = getattr(impl, "__doc__", None)
    return forward


FORWARD_MORE = (
    "close",
    "not_here",
    "action_close_fight",
    "action_copy_log",
    "key_rows",
    "action_focus_pane",
    "action_home_pane",
    "open_map_pick",
)


def _forward_names() -> dict[str, object]:
    """The presenter's names FightApp forwards: FightLogic's methods and properties, and the presenter's few more."""
    names = {**vars(FightLogic), **{n: vars(FightPresenter)[n] for n in FORWARD_MORE}}
    return {
        n: _forwarded(n, v if isinstance(v, property) else getattr(FightPresenter, n))
        for n, v in names.items()
        if not n.startswith("__")
        and n not in APP_OWN
        and n not in vars(FightApp)
        and (callable(v) or isinstance(v, property))
    }


FORWARDERS = _forward_names()
for _name, _fn in FORWARDERS.items():
    setattr(FightApp, _name, _fn)
HOOKABLE = tuple(
    n
    for n, v in {**vars(FightLogic), **{n: vars(FightPresenter)[n] for n in FORWARD_MORE}}.items()
    if callable(v) and not n.startswith("__") and n not in APP_OWN
)
FIGHT_STATE = frozenset(FORWARDERS)  # the names FightApp forwards to its presenter (its state: any instance name too)
HOOK_DATA = ("OUTCOME_HINT",)  # the class data an owner may set for the presenter to read


def fight_hooks(app: FightApp) -> dict[str, Callable[..., object]]:
    """The presenter's methods that `app`'s class defines: its hooks, called by the presenter instead of its own.

    FightApp's dialogs, a subclass app's overrides, a test's patch (FightPresenter's `hooks`).
    """
    out = {}
    for name in HOOKABLE:
        own = next((k.__dict__[name] for k in type(app).__mro__ if name in k.__dict__), None)
        if own is not None and own is not FORWARDERS.get(name):
            out[name] = getattr(app, name)
    return out


def owner_data(cls: type) -> dict[str, object]:
    """The class data of HOOK_DATA a subclass app sets (a match's OUTCOME_HINT), for the presenter."""
    return {n: getattr(cls, n) for n in HOOK_DATA if hasattr(cls, n)}


# ---------------------------------------------------------------------------- scenarios

FIGHTERS_PATH = R.FIGHTERS_PATH  # the sheets the slot screen offers (--fighters DIR)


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


def run_scenario(p: argparse.ArgumentParser, args: argparse.Namespace, path: str | None, files: list[str]) -> int:
    """main() for a scenario: `path` (a scenario file; None: the picker), `files` the slot sheets given.

    Missing slots are asked for (ScenarioApp); then the fight's setup (scenario_fight_setup()) and FightApp.
    """
    if path is None:  # the picker
        result = ScenarioApp(args.entries, sheet_options(args.fighters), folder=args.scenarios, tiles=args.tiles).run()
        if not result:
            return 0
        path, files = result
    sc = scenario_given(p, path, files)
    if len(files) < len(sc["slots"]):
        result = ScenarioApp(fighters=sheet_options(args.fighters), scenario=sc, given=files, tiles=args.tiles).run()
        if not result:
            return 0
        files = result[1]
    FightApp(**scenario_fight_setup(p, args, sc, files)).run()
    return 0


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
        "--dm",
        metavar="DIR",
        help="open a chronicle's folder as its DM: the world screen's DM view, locked on, with the DM menu, the "
        "overlays and the editor; no player command. The players' world screen keeps its DM view off meanwhile",
    )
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
        "--world",
        metavar="PATH|NAME",
        help="start a chronicle of a world: a file, or the file stem or name of one in --worlds DIR. The party "
        "screen comes first, then the world screen; --auto NAME starts a party fighter on the AI",
    )
    p.add_argument(
        "--worlds",
        metavar="DIR",
        default=R.WORLDS_PATH,  # the object itself: apply_setting() tells it from a folder given
        help="the folder of worlds (default: <setting>/worlds/); the start menu's New world lists them",
    )
    p.add_argument(
        "--fighters",
        metavar="DIR",
        default=FIGHTERS_PATH,  # the object itself: apply_setting() tells it from a folder given
        help="the sheets the slot screen offers (default: <setting>/fighters/)",
    )
    p.add_argument(
        "--web",
        action="store_true",
        help="play in the browser instead of the terminal: the start menu, or the fight given (sheets, --resume, "
        "--scenario); tournaments, campaigns and worlds aren't there yet",
    )
    p.add_argument("--port", type=int, default=0, help="with --web: the port to serve on (default: a free one)")
    p.add_argument(
        "--lan", action="store_true", help="with --web: serve on every interface, with a token in the address"
    )
    p.add_argument("--no-browser", action="store_true", help="with --web: don't open the browser")
    SET.add_argument(p)
    return p


FOLDER_OPTIONS = {  # the per-folder options and the constant each defaults to (settings.activate() sets them)
    "maps": ("fights.engine.resolve", "MAPS_PATH"),
    "scenarios": ("fights.engine.resolve", "SCENARIOS_PATH"),
    "tournaments": ("fights.engine.resolve", "TOURNAMENTS_PATH"),
    "campaigns": ("fights.engine.resolve", "CAMPAIGNS_PATH"),
    "worlds": ("fights.engine.resolve", "WORLDS_PATH"),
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
    """main() with --scenario: the file found, loaded and linted (scenario_file()), then run_scenario()."""
    return run_scenario(p, args, scenario_file(p, args), list(args.files))


def main_picker(p: argparse.ArgumentParser, args: argparse.Namespace) -> int | None:
    """The start menu's New scenario: the scenario picker, then its fight (None: no usable scenario, no picker)."""
    if picker_entries(args) is not None:
        return run_scenario(p, args, None, [])
    return None


def main() -> int:
    """The fight screen's command line: the start menu, or what the command line says to play (run_target())."""
    p = parser()
    args = p.parse_args()
    if args.dm:  # the chronicle's own setting, as --resume finds it
        args.resume = args.dm
    apply_setting(p, args)
    _apply_paths(p, args)
    if args.web:
        return run_web(p, args)
    if not has_target(args):
        from fights.ui.fight import start as FS  # noqa: PLC0415  it builds on this module (the paths below)

        return FS.menu(p, args)
    return run_target(p, args)


def run_web(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """`fight --web`: the start menu, or the fight the command line gives, served to the browser (web_setup()).

    What the web can't play yet (a tournament, a campaign, a world, a scenario's slot screen) is said, status 1.
    """
    first = web_setup(p, args) if has_target(args) else None
    if isinstance(first, str):
        print(WEB_NOT_HERE.format(first), file=sys.stderr)
        return 1
    from fights.web import server as WEB  # noqa: PLC0415  the web server only when asked for

    if first is None:
        return WEB.serve_start_menu(args)
    return WEB.serve_fight(args, first, lambda: web_setup(p, args))


def run_target(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """A world, a campaign or a tournament (or --resume on one's folder), a scenario, or a fight of the sheets.

    What the command line says to play, and what the start menu chose (its Choice made into these arguments).
    """
    if getattr(args, "dm", None):
        from fights.ui.fight import world as FW  # noqa: PLC0415  it builds on this module (FightApp)

        return FW.dm_world(p, args)
    if args.world or (args.resume and (Path(args.resume) / W.STATE_FILE).is_file()):
        from fights.ui.fight import world as FW  # noqa: PLC0415  it builds on this module (FightApp)

        return FW.run_world(p, args) if args.world else FW.resume_world(p, args)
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
    """A fight of the sheets and creatures given, or the fight in --resume's folder (fight_setup())."""
    FightApp(**fight_setup(p, args)).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
