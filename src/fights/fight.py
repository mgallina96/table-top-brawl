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
from fights.present import layout as L
from fights.present.presenter import KeysPresenter, Presenter, Program
from fights.ui.presenter_host import (
    PresenterApp,
    PresenterHost,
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
    web_setup,
)
from fights.present.scenario import (  # re-exported: F.scenario_map, F.bottom_rows, ...
    ScenarioPick,
    ScenarioProgram,
    Slots,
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


PANE_CSS = f"""
.pane {{ border: {L.PANE_STYLE["border"]}; padding: {L.PANE_STYLE["padding"]}; }}
.pane:focus, .pane:focus-within {{ border: {L.PANE_FOCUS_BORDER}; }}
"""  # the layout engine's panes (fights.present.layout): a dialog's map pane lit while the map has the focus


class FightDialog(PresenterModal):
    """A fight dialog's presenter (fights.present.fight.screens) as FightApp draws it (dialog_screen()).

    What the dialog does to the fight (a fighter placed, a side set) shows on the fight screen below at once.
    """

    def __getattr__(self, name: str) -> object:
        """A name the screen hasn't: its presenter's (`screen.current`, `screen.shown`), as the native screen's."""
        presenter = self.__dict__.get("presenter")
        if presenter is None or name.startswith("_"):
            raise AttributeError(name)
        return getattr(presenter, name)

    def deliver(self, event: EV_P.Event) -> bool:
        """The event to the dialog's presenter, then the fight screen below drawn again."""
        taken = super().deliver(event)
        self.fight_changed()
        return taken

    def on_resize(self, ev: events.Resize) -> None:
        """The screen's size, to the dialog's presenter (the map picker's preview, placement's window)."""
        self.deliver(EV_P.Resized(ev.size.width, ev.size.height))

    def after_map(self) -> None:
        """The dialog's map acted (a cell picked): its events, then the fight screen below drawn again."""
        super().after_map()
        self.fight_changed()

    def fight_changed(self) -> None:
        """The fight screen below drawn from the presenter (FightApp.redraw_soon())."""
        redraw = getattr(self.app, "redraw_soon", None)
        if redraw is not None:
            redraw()


def shown_bindings(presenter: type[Presenter]) -> list[BindingType]:
    """A dialog presenter's shown bindings as Textual's: its screen's rows in the manual's key reference."""
    return [b for b in screen_bindings(presenter) if b.show]


def dialog_bindings(presenter: type[Presenter], *leave: str) -> list[BindingType]:
    """A dialog presenter's bindings as Textual's, as the native screen declared them (the key reference's rows).

    Its `?` is left out (FightApp's own answers it), and the keys `leave` (an Enter the native field submitted).
    """
    return [b for b in screen_bindings(presenter) if b.key not in {"question_mark", *leave}]


class PlacementScreen(FightDialog):
    """Placing fighters (fights.present.fight.screens.Placement) as FightApp draws it."""

    HELP_GROUP = FD.Placement.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = dialog_bindings(FD.Placement)  # the key reference's rows


class MapPickScreen(FightDialog):
    """The map picker (MapPick) as FightApp draws it."""

    HELP_GROUP = FD.MapPick.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = dialog_bindings(FD.MapPick)  # the key reference's rows


class SidesScreen(FightDialog):
    """The sides screen (Sides) as FightApp draws it: each row's widgets named after its fighter's id."""

    HELP_GROUP = FD.Sides.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = dialog_bindings(FD.Sides)  # the key reference's rows

    def on_mount(self) -> None:
        """Each row's field, selects and box carry its fighter's id as their name, as the native screen's did."""
        for i, fid in enumerate(self.presenter.ids):  # type: ignore[attr-defined]
            for kind in ("side", "leth", "att", "ai"):
                if (w := self.widgets.get(f"{kind}{i}")) is not None:
                    w._name = fid  # noqa: SLF001  Textual's `name` is read-only after construction


class RosterScreen(FightDialog):
    """The roster screen (RosterDialog) as FightApp draws it."""

    HELP_GROUP = FD.RosterDialog.HELP_GROUP
    PANELS = FD.RosterDialog.PANELS
    BINDINGS: ClassVar[list[BindingType]] = dialog_bindings(FD.RosterDialog, "enter")  # the key reference's rows


class TargetScreen(FightDialog):
    """T's target list (fights.present.fight.screens.TargetPick) as FightApp draws it (dialog_screen())."""

    HELP_GROUP = FD.TargetPick.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = shown_bindings(FD.TargetPick)  # the key reference's rows


class EnvScreen(FightDialog):
    """e's scene tags (SceneTags) as FightApp draws it."""

    HELP_GROUP = FD.SceneTags.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = shown_bindings(FD.SceneTags)  # the key reference's rows


class SpawnScreen(FightDialog):
    """n's add-object screen (Spawn) as FightApp draws it."""

    HELP_GROUP = FD.Spawn.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = dialog_bindings(FD.Spawn)  # the key reference's rows


def dialog_screen(base: type[PresenterModal], presenter: Presenter) -> PresenterModal:
    """`presenter`'s screen in FightApp: a class of `base`'s (TargetScreen, ...) with its bindings and its CSS.

    One class per dialog shown: a view's ids (the sides screen's rows) depend on the fight.
    """
    attrs = {
        "CSS": stylesheet(presenter.view(), base.__name__) + PANE_CSS,
        "BINDINGS": screen_bindings(type(presenter)),
        "HELP_GROUP": presenter.HELP_GROUP,
        "PANELS": presenter.PANELS,
        "__module__": __name__,
    }
    return type(base.__name__, (base,), attrs)(presenter)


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


KEYS_GROUPS_MAX = 40  # the keys screen's stylesheet covers this many groups (keygroup0 ...)


class KeysScreen(PresenterModal):
    """Every key of a screen, in groups (key_rows()): KeysPresenter drawn; opened with ?, closed with Esc, ? or q."""

    HELP_GROUP = None  # its own keys are not listed
    CSS = stylesheet(KeysPresenter([("", [])] * KEYS_GROUPS_MAX).view(), "KeysScreen")
    BINDINGS: ClassVar[list[BindingType]] = screen_bindings(KeysPresenter)

    def __init__(self, groups: list[tuple[str, list[tuple[str, str]]]]) -> None:
        """The keys screen of `groups` (key_rows())."""
        super().__init__(KeysPresenter(groups))
        self.groups = groups


HOME_FROM = ("side", "detailbox", "log", "strip")  # the panes Esc leaves: to the action list (the strip: the map)


FIGHT_CSS = """
* { scrollbar-size-vertical: 1; }
Selector { height: 1; padding: 0 1; background: $boost; }
Selector:focus { background: $primary 40%; }
OptionList:focus { border: round $warning; }
SelectOverlay:focus { border: none; }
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
    PRESENTER: ClassVar[type[FightPresenter]] = FightPresenter  # the presenter class an app builds (MatchFight ...)
    # declare a new key in KEY_GROUPS
    BINDINGS: ClassVar[list[BindingType]] = [b for _, group in KEY_GROUPS for b in group]

    def __init__(
        self,
        chars: list[dict] | None = None,
        env: str = "",
        seed: int | None = None,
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
        presenter: FightPresenter | None = None,
        presenter_args: dict | None = None,
    ) -> None:
        """Set up the fight of `chars` (the sheets loaded), with the options of the command line (FightSetup's).

        `presenter`: a fight presenter built already (a flow's match or step), drawn as it is, the app's hooks given
        to it; else one of `PRESENTER` is built from the arguments, with `presenter_args` (a match's, a step's).
        """
        self._redraw_due = False
        if presenter is not None:
            for name, fn in fight_hooks(self).items():
                setattr(presenter, name, fn)
            for name, value in owner_data(type(self)).items():
                setattr(presenter, name, value)
            self.adopt(presenter)
            return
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
        fight = self.PRESENTER(
            setup, hooks=fight_hooks(self), owner_data=owner_data(type(self)), **(presenter_args or {})
        )
        self.adopt(fight)

    def adopt(self, fight: FightPresenter) -> None:
        """The app drawing `fight`: its motions frame by frame on the app's timers, its titles read as markup."""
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

    def screen_of(self, presenter: Presenter) -> Screen:
        """A dialog the fight's presenter pushes (a peaceful place's talk, trade, saves) with its registered screen."""
        return drawn_screen(presenter) or super().screen_of(presenter)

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

    def push_dialog(self, base: type[PresenterModal], dialog: Presenter, done: Callable[..., None]) -> None:
        """The fight dialog `dialog` drawn as a `base` screen; `done(its answer)`, then the fight drawn again."""
        dialog.handle(EV_P.Resized(self.size.width, self.size.height))  # its first view at the screen's size
        self.push_screen(dialog_screen(base, dialog), self.after_dialog(done))

    def open_map_pick(self, done: Callable[[str | None], None]) -> None:
        """The map picker (MapPickScreen), then `done(the map picked)`."""
        self.push_dialog(MapPickScreen, FD.MapPick(self.fight, self.maps or [], self.maps_folder), done)

    def open_placement(self, ids: list[str], done: Callable[[], None], *, entry: bool = False) -> None:
        """The placement screen (PlacementScreen) for `ids`, then `done()`."""
        self.push_dialog(PlacementScreen, FD.Placement(self.fight, ids, entry=entry), lambda _: done())

    def open_scene_tags(self, done: Callable[[str | None], None]) -> None:
        """The scene tags dialog (EnvScreen)."""
        self.push_dialog(EnvScreen, FD.SceneTags(self.env_text, self.grid.get("tags") or ()), done)

    def open_target_pick(self, done: Callable[[str | None], None]) -> None:
        """The target list (TargetScreen)."""
        self.push_dialog(TargetScreen, FD.TargetPick(self.actions.target_items(), self.target_id), done)

    def open_sides(self, done: Callable[[], None], sides: FD.Sides | None = None) -> None:
        """The sides screen (SidesScreen) of `sides` (None: the fight's, nothing locked), then `done()`."""
        self.push_dialog(SidesScreen, sides or FD.Sides(self.fight), lambda _: done())

    def open_spawn(self) -> None:
        """The add-object screen (SpawnScreen)."""
        self.push_dialog(SpawnScreen, FD.Spawn(self.fight), lambda _: None)

    def open_roster(self) -> None:
        """The roster screen (RosterScreen)."""
        self.push_dialog(RosterScreen, FD.RosterDialog(self.fight), lambda _: None)


def _forwarded(name: str, impl: object) -> object:
    """FightApp's forwarder of the presenter's `name`: the presenter's class's own implementation, then a redraw.

    An owner's override's super() lands here, so it reaches the presenter's own code (a MatchFight's, a StepFight's
    override, else FightPresenter's), not the override again.
    """
    if isinstance(impl, property):

        def get(self: FightApp) -> object:
            self.redraw_soon()  # what it gives (an area) may be acted on
            return getattr(type(self.fight), name).fget(self.fight)

        def put(self: FightApp, value: object) -> None:
            getattr(type(self.fight), name).fset(self.fight, value)
            self.redraw_soon()

        return property(get, put if impl.fset is not None else None, doc=impl.__doc__)

    def forward(self: FightApp, *args: object, **kw: object) -> object:
        out = getattr(type(self.fight), name)(self.fight, *args, **kw)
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


MORE_FORWARDERS: dict[str, object] = {}  # the forwarders of a presenter subclass's own hooks (StepFight.HOOKS)


def forward_hooks(cls: type[FightApp]) -> None:
    """`cls` forwards its presenter class's own HOOKS (StepFight's `record_step` ...): an override's super() lands."""
    for name in getattr(cls.PRESENTER, "HOOKS", ()):
        fn = _forwarded(name, getattr(cls.PRESENTER, name))
        MORE_FORWARDERS[name] = fn
        setattr(cls, name, fn)


def fight_hooks(app: FightApp) -> dict[str, Callable[..., object]]:
    """The presenter's methods that `app`'s class defines: its hooks, called by the presenter instead of its own.

    FightApp's dialogs, a subclass app's overrides (of FightLogic's names and of its presenter class's HOOKS), a
    test's patch (FightPresenter's `hooks`).
    """
    out = {}
    for name in (*HOOKABLE, *getattr(type(app).PRESENTER, "HOOKS", ())):
        own = next((k.__dict__[name] for k in type(app).__mro__ if name in k.__dict__), None)
        if own is not None and own is not FORWARDERS.get(name) and own is not MORE_FORWARDERS.get(name):
            out[name] = getattr(app, name)
    return out


def owner_data(cls: type) -> dict[str, object]:
    """The class data of HOOK_DATA a subclass app sets (a match's OUTCOME_HINT), for the presenter."""
    return {n: getattr(cls, n) for n in HOOK_DATA if hasattr(cls, n)}


# ---------------------------------------------------------------------------- scenarios

FIGHTERS_PATH = R.FIGHTERS_PATH  # the sheets the slot screen offers (--fighters DIR)


class ViewScreen(PresenterScreen):
    """A presenter's screen whose stylesheet is made from its own view (its ids depend on its data: a slot each).

    `Screen(presenter)` or `Screen(*the presenter's arguments)`: each screen is of a class of its own made from its
    presenter's first view, named as this one (Textual scopes a screen's CSS to its class's name).
    """

    PRESENTER: ClassVar[type[Presenter]] = Presenter

    def __new__(cls, *args: object, **kw: object) -> ViewScreen:
        """A screen of a class of its own, for the presenter given (or built from the arguments)."""
        given = len(args) == 1 and not kw and isinstance(args[0], cls.PRESENTER)
        presenter = args[0] if given else cls.PRESENTER(*args, **kw)
        attrs = {"CSS": stylesheet(presenter.view(), cls.__name__), "__module__": cls.__module__}
        if "BINDINGS" in vars(presenter):  # keys of its own (a campaign's slot screen: ctrl+q and ?)
            attrs["BINDINGS"] = screen_bindings(presenter)  # type: ignore[arg-type]
        screen = super().__new__(type(cls.__name__, (cls,), attrs))
        screen.__dict__["made_for"] = presenter
        return screen

    def __init__(self, *_args: object, **_kw: object) -> None:
        """The screen of the presenter __new__() made it for."""
        super().__init__(self.__dict__["made_for"])

    def __getattr__(self, name: str) -> object:
        """A name the screen hasn't: its presenter's (`screen.message`, `screen.sc`), as the native screen had them."""
        made = self.__dict__.get("made_for")
        if made is None or name.startswith("_"):
            raise AttributeError(name)
        return getattr(made, name)

    def on_resize(self, ev: events.Resize) -> None:
        """The screen's size, to the presenter (its panes' arithmetic)."""
        self.deliver(EV_P.Resized(ev.size.width, ev.size.height))

    def on_mount(self) -> None:
        """The app's tileset for a presenter given none (a campaign's slot screen draws with the campaign's)."""
        if getattr(self.presenter, "tileset", "") is None and getattr(self.app, "tileset", None) is not None:
            self.presenter.tileset = self.app.tileset  # type: ignore[attr-defined]
            self.redraw()


class ViewModal(PresenterModal):
    """A dialog presenter's screen whose stylesheet is made from its view, as ViewScreen's (a class per instance).

    `Screen(presenter)` or `Screen(*the presenter's arguments)` (`TradeScreen(deal, haggle=...)` as before). A
    subclass names its `PRESENTER`, `HELP_GROUP` and `BINDINGS` (the key reference reads them) and is registered in
    `DRAWN`, so an app's screen_of() draws that presenter with it (drawn_screen()).
    """

    PRESENTER: ClassVar[type[Presenter]] = Presenter

    def __new__(cls, *args: object, **kw: object) -> ViewModal:
        """A screen of a class of its own, for the presenter given (or built from the arguments)."""
        given = len(args) == 1 and not kw and isinstance(args[0], cls.PRESENTER)
        presenter = args[0] if given else cls.PRESENTER(*args, **kw)
        attrs = {
            "CSS": stylesheet(presenter.view(), cls.__name__),
            "BINDINGS": screen_bindings(type(presenter)),
            "__module__": cls.__module__,
        }
        screen = super().__new__(type(cls.__name__, (cls,), attrs))
        screen.__dict__["made_for"] = presenter
        return screen

    def __init__(self, *_args: object, **_kw: object) -> None:
        """The screen of the presenter __new__() made it for."""
        super().__init__(self.__dict__["made_for"])

    def __getattr__(self, name: str) -> object:
        """A name the screen hasn't: its presenter's (`screen.message`, `screen.deal`), as the native screen had."""
        made = self.__dict__.get("made_for")
        if made is None or name.startswith("_"):
            raise AttributeError(name)
        return getattr(made, name)


DRAWN: dict[type[Presenter], type[PresenterHost]] = {}  # the screen class an app draws a presenter class with


def drawn_screen(presenter: Presenter) -> Screen | None:
    """`presenter`'s screen of its registered class (DRAWN, along its class's MRO), or None."""
    for cls in type(presenter).__mro__:
        if (base := DRAWN.get(cls)) is not None:
            return base(presenter)  # type: ignore[call-arg, return-value]
    return None


class ScenarioPickScreen(ViewScreen):
    """The scenario picker (fights.present.scenario.ScenarioPick) as Textual draws it."""

    PRESENTER = ScenarioPick
    HELP_GROUP = ScenarioPick.HELP_GROUP
    PANELS = ScenarioPick.PANELS
    BINDINGS: ClassVar[list[BindingType]] = screen_bindings(ScenarioPick)


class SlotScreen(ViewScreen):
    """The slot screen (fights.present.scenario.Slots) as Textual draws it: `SlotScreen(sc, options, given, back=)`.

    A native app (a campaign, a world) pushes one; its Enter ends that app with (scenario path, sheet paths).
    """

    PRESENTER = Slots
    HELP_GROUP = Slots.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = screen_bindings(Slots)

    def action_present(self, key: str) -> None:
        """A binding of the slots': Enter in an open list is the list's (Textual's overlay holds its highlight)."""
        if key == "enter" and any(w.expanded for w in self.query(Select)):
            raise SkipAction
        super().action_present(key)

    def picks(self) -> list:
        """The sheet path picked in each slot (Select.NULL when empty, as the native screen's Selects said)."""
        return [Select.NULL if v == K_BLANK else v for v in self.presenter.picks()]  # type: ignore[attr-defined]


K_BLANK = ""  # a kit Select's empty value (fights.present.kit.BLANK)
SCENARIO_SCREENS: dict[type[Presenter], type[ViewScreen]] = {ScenarioPick: ScenarioPickScreen, Slots: SlotScreen}


class ScenarioApp(PresenterApp):
    """The scenario picker and the slot screen (ScenarioProgram), run by main() before FightApp.

    In the fight screen's frame (the header "Brawl" with the screen's purpose, rounded titled panes lit when focused,
    the footer). `entries` (scenario_entries()) for the picker, or `scenario` (a loaded one, with --scenario) to go
    straight to its slots with `given` (the command line's sheets). run() returns (scenario path, sheet paths), or
    None when quit (ctrl+q, or Esc). It writes nothing. ? lists the screen's keys and these.
    """

    HELP_GROUP = "Scenario screens"
    BINDINGS: ClassVar[list[BindingType]] = [textual_binding(b) for b in ScenarioProgram.BINDINGS]
    CSS = PANE_CSS + "* { scrollbar-size-vertical: 1; }"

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
        self.tileset = load_tileset(tiles or "dark")
        super().__init__(ScenarioProgram(entries, fighters, scenario, given, folder, tileset=self.tileset))
        self.entries = list(entries or [])
        self.fighters = list(fighters)
        self.scenario = scenario
        self.given = list(given)
        self.folder = folder

    def screen_of(self, presenter: Presenter) -> Screen:
        """The picker's and the slot screen's own screen classes (ScenarioPickScreen, SlotScreen)."""
        made = SCENARIO_SCREENS.get(type(presenter))
        return made(presenter) if made is not None else super().screen_of(presenter)

    def on_mount(self, event: events.Mount) -> None:
        """The title, then the first screen (the slot screen for --scenario, else the picker)."""
        event.prevent_default()
        self.title = self.program.TITLE
        self.push_screen(self.screen_of(self.program.first()))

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
        help="play in the browser instead of the terminal: the start menu, or the fight, tournament or campaign "
        "given (sheets, --resume, --scenario, --tournament, --campaign); worlds and the DM aren't there yet",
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
    """`fight --web`: the start menu, or the fight, tournament, campaign, world or DM app the command line gives.

    A fight's setup (web_setup()) or a run's flow (a tournament's, a campaign's, a world's: run_flow_for()) is built
    once from the command line, its errors `p.error()`'s, before anything is served; each further tab gets a new one
    (a resumed folder is resumed by every tab: the table). `--dm DIR` serves the DM app on a server of its own.
    """
    from fights.present import loop as LP  # noqa: PLC0415  the presenters only when asked for
    from fights.web import server as WEB  # noqa: PLC0415  the web server only when asked for

    if getattr(args, "dm", None):
        try:
            W.Chronicle.load(args.dm)
        except SystemExit as e:
            p.error(f"--dm: {e}")
        return WEB.serve_dm(args)

    if (flow := LP.run_flow_for(p, args)) is not None:
        return WEB.serve_flow(args, flow, lambda: LP.run_flow_for(p, args))
    first = web_setup(p, args) if has_target(args) else None
    if first is None:
        return WEB.serve_start_menu(args, p)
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
