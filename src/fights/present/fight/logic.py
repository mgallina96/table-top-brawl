"""The fight screen's logic: FightLogic, which the fight's presenter is.

The turn flow, the order and initiative, the AI's turns, the roster's joins and leaves, the scenario's rounds, waves
and outcomes, the settings saved. What touches a screen goes through the host's side (see FightLogic), which
FightPresenter does with the kit.
"""

from __future__ import annotations

import copy
import json
import os
import random
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import ai as AI
from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import filenames as FN
from fights.engine import marks as M
from fights.engine import narration as N
from fights.engine import objectives as OB
from fights.engine import pickproc, playpool
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine import split as SP
from fights.engine.fightfiles import DELAY, MIN_FIGHTERS, SETTINGS, SETTINGS_VERSION
from fights.engine.state import copy_status
from fights.engine.steps import query as Q
from fights.present.fight.auto import TAKE, AutoPlay
from fights.present.fight.board import Board
from fights.present.fight.layout import fight_layout
from fights.present.fight.log import STRIP_SIZES, LogStrip
from fights.present.fight.narrate import Narrate
from fights.present.fight.roster import RosterPanel, side_words
from fights.present.fight.setup import misfits, zone_problem
from fights.present.fight.stream import Stream
from fights.present.fight.text import NO_SPOT, SELF, SUMMARY_STYLE, fmt_initiative, fmt_roll, is_self, out_label
from fights.present.fight.turn import TurnPanel
from fights.present.map.draw import (
    MOTION_SPEEDS,
    NARROW,
    build_animation,
    callout_frames,
    fighter_flash,
    load_tileset,
    standing,
)
from fights.present.map.layers import walked_paths

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from fights.engine.events import Outcome
    from fights.present.fight.owner import Timer

MAP_MIN_ROWS = 30  # under this many rows (or NARROW columns) the map starts hidden (m shows it)


def new_dice(seed: int | None) -> D.Dice:
    """A fight's dice on `seed` (None: unseeded, on a generator of their own whose state the AI turn stream copies)."""
    return D.Dice(seed if seed is not None else random.Random())


class FightLogic:
    """The fight screen's logic, whichever host draws it: the turn flow, the order, the AI, the roster, the scenario.

    `FightPresenter` (any presenter host: the web's, the harness) is this class with its host's side (the methods under
    "the host's side": the parts, the clock, the workers, the dialogs). `setup_fight()` takes FightSetup's arguments.
    The areas (`actions`, `board`, `roster`, `log_strip`, `autoplay`) are its controllers. A subclass app (a
    tournament's match, a campaign's step, a place of a world) overrides its methods as before.
    """

    narrator = None  # the narrator's provider (narrator.Provider; None: Claude, made at the first `l`)
    OUTCOME_HINT = "K keeps going."  # said after a scenario's outcome (a tournament match says how to go back)
    # the AI turn stream (ai-turn-stream): the AI's picks computed ahead while turns animate (FightPresenter sets it;
    # off, the AI thinks turn by turn, the reference path tests/test_ai_stream.py compares with)
    streams = False

    def setup_fight(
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
        goals: dict | None = None,
        auto: Iterable[str] | None = None,
        delay: float = DELAY,
        motion_speed: float = 1.0,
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
        self.map_catalog = maps  # the map picker's maps, None: no picker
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
        # ... and the goal zones the AI walks them to and holds (goal-zones; ai.goal_of()), a scenario's
        self.goals: dict = {i: list(z) for i, z in (goals or {}).items()}
        self.auto: set[str] = set(auto or ())  # fighters the AI plays (by id): their turns play themselves
        self.delay: float = delay  # seconds before an auto turn is played
        self.motion_speed: float = motion_speed  # every duration of a turn's animation divided by it (MOTION_SPEEDS)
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
        self._init_areas()

    def _init_areas(self) -> None:
        """setup_fight(): the areas (fights.present.fight), plain controllers the fight is given to."""
        self.turn_panel = TurnPanel(self)  # the turn panel's logic (turn.py): app.actions
        self.autoplay = AutoPlay(self)  # auto-play and the AI's pick (auto.py)
        self.roster = RosterPanel(self)  # the sidebar's logic (roster.py)
        self.log_strip = LogStrip(self)  # the log file and the big map's log strip (log.py)
        self.board = Board(self)  # the map pane's logic (board.py)
        self.teller = Narrate(self)  # the narrator key, l (narrate.py)

    def _init_ai_state(self) -> None:
        """setup_fight(): auto-play, the AI's thinking, its memory of the fight and the stall clock."""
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
        self.motion_target: str | None = None  # the target of the turn being animated (its hit lights the roster)
        self.roster_flashed = False  # the roster was last drawn with a flash on (drawn again once the frame has none)
        self.history: dict[tuple, int] = self.memory.history
        # the stall clock: quiet rounds in a row, passed to every suggestion (idle moves cost more; not saved)
        self.stall = AI.Stall()
        # the potentials every suggestion of this fight shares (ai-speed): new with the fight (a reset, a resume)
        self.potentials = AI.PotentialCache()
        self.stream = Stream()  # the AI turn stream: the picks computed ahead (`streams`)
        self.ai_version = 0  # bumped by every change of an AI setting kept beside the state (ai_changed())
        self.delay_over: int | None = None  # the turn whose delay ran out before its pick landed (streams)
        self.stall_before: dict | None = None  # the scene as the turn being played found it (Stall.view())
        self.ai_note: dict | None = None  # the last suggestion, shown in the details while it's still the pick

    def _init_view_state(self, log_path: Path | None, *, motion: bool, callouts: bool) -> None:
        """setup_fight(): the log file, the copied summaries, the map's overlays, rulers, motion and callouts."""
        self.log_path = log_path  # every log line is also appended here (opened on mount)
        self.log_file = None
        self.summaries: list[str] = []  # narrator lines of the last played turn and the skipped ones after it, for `s`
        self.summary_actor: str | None = None  # who played that turn (the positions line's horizon)
        self.with_positions = False  # `P`: `s` copies the positions line first (not saved)
        self.overlays: tuple = ()  # `O`: the map's overlays, OVERLAYS in turn (not saved)
        self.side_overlay = False  # `S`: every fighter's side drawn above the map's layers (side-overlay; not saved)
        self.target_list_open = False  # `T`'s list is up: a pick under way (the side overlay shows)
        self.rulers = False  # `R`: coordinate rulers on the map pane (when it has room; not saved)
        self.view3d = SET.map_3d()  # `3`: the map in 3D (web-map-3d), as the data root's settings.json remembers it
        # `Z` / --motion: a turn is animated on the map before the next one starts (off in library use and tests)
        self.motion = motion
        self.motion_said = motion  # the sub-title says "motion off" once motion was on (or Z was pressed)
        # --callouts: the action and its outcome as short labels on the map after each turn (off in library use)
        self.callouts = callouts
        self.threat_memo: tuple | None = None  # (situation key, ai.threat_cells()) of the last threat tint
        self.sight_memo: dict = {}  # (id(grid), the actor's cell) -> {cell: seen} (mapview.seen_cells())

    def _init_turn_state(self, *, placement: bool) -> None:
        """setup_fight(): the turn order, the selection, placement, the panes, the log strip and the roster."""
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
        self.shells: list[tuple] = []  # a spread area's shells after the first: their aims, picked in turn on the map
        self.hit_ids: dict[int, str] = {}  # a spread action's blows (2 and up) the user sent to a fighter: their ids
        self.spot: str | None = None  # where on the body an action with `hit_spot` is aimed, in words (None: anywhere)
        self.away_mode = False  # the map cursor is picking `away` (w) instead of `dest`
        self.then: tuple | None = None  # where the actor moves after the action (W; None = no move after it)
        self.then_mode = False  # the map cursor is picking `then` (W) instead of `dest`
        self.side_colors: dict[str, str] = {}  # side -> map color, given out in order of appearance
        self.map_shown: bool | None = None  # the user's m toggle (None: shown unless the terminal is narrow)
        self.map_tall = False  # m's step: the map takes the turn panel's and the details' columns (both hidden)
        self.log_shown = not SET.hide_log()  # `G`: the log pane, as the data root's settings.json remembers it
        self.expanded = False  # M: the map takes the whole screen
        self.log_tall = False  # N on the focused log: the log takes the whole screen (over the big map too)
        self.narration_on = False  # V: the narration panel is open
        self.narration_all = False  # X: it shows the hidden passages too
        # the log strip under the expanded map: the narrator's lines ("summary") or every line ("all", B), b's height
        self.strip_mode = "summary"
        self.strip_size = 0  # index in STRIP_SIZES
        self.strip_seq = 0
        self.strip_texts: list[str] = []  # what the strip holds now, as plain text (for tests; the app never reads it)
        self.strip_following = True  # at the bottom: new lines keep it there; scrolled up: it holds its place
        self.strip_new = 0  # lines written since it was scrolled up ("↓ N new")
        self.status_mode = "initiative"  # how a big fight's status table is ordered (v: STATUS_ORDERS in turn)
        self.status_title = "Fighters"  # the roster's title (says the order in a big fight)
        self.roster_cards: tuple = ()  # the fighters' bar as last made (kit.FighterCard)

    def scenario_record(self) -> dict | None:
        """The scenario file the fight started from, as written (None: none, or it can't be read); read once."""
        path = getattr(self, "scenario", None)
        cached = getattr(self, "_scenario_rec", None)
        if cached is not None and cached[0] == path:
            return cached[1]
        rec = None
        if path:
            try:
                data = json.loads(Path(path).read_text(encoding="utf-8"))
            except OSError, ValueError:
                data = None
            rec = data if isinstance(data, dict) else None
        self._scenario_rec = (path, rec)
        return rec

    # ------------------------------------------------------------------ settings
    def settings(self) -> dict:
        """This fight's settings: the sheets in it, lethality and attitude overrides, scene tags, auto fighters."""
        return {
            "version": SETTINGS_VERSION,
            "setting": SET.active_id(),  # the setting the fight was started in: a resume opens it
            "sheets": [os.path.abspath(c["_path"]) for c in self.chars],  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
            "lethal": dict(self.lethal),
            **({"attitude": dict(self.attitudes)} if self.attitudes else {}),
            **({"goal": {i: list(z) for i, z in self.goals.items()}} if self.goals else {}),
            "auto": sorted(self.auto),
            "delay": self.delay,
            "motion_speed": self.motion_speed,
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
            json.dump(FN.portable_tree(data, folder), fh, indent=2, ensure_ascii=False)
        Path(tmp).replace(folder / SETTINGS)
        self.saved_settings = data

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
        self.ai_changed()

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
            self.open_placement(unplaced, lambda: self.after_placement(unplaced))
        else:
            self.after_placement(unplaced)
        if len(self.chars) > AI.SMALL:  # a big fight: the pick process (or the playout workers) start now
            if pickproc.in_use():
                pickproc.warm_up()  # its playout pool starts inside it
            else:
                playpool.warm_up()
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
        """`c`, with initiative sort key `key`, slotted in the turn order after higher keys (PO.slot_in_order())."""
        self.init_keys[R.fid(c)] = key
        self.order, self.turn = PO.slot_in_order(self.order, self.init_keys, R.fid(c), self.turn)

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
        elif not self.sc.peace and (self.too_few() or self.nobody_left_to_act()):
            # a resumed fight that had ended: no new round is counted
            self.finish()
            self.next_up = False  # resume_order() has gone past the last actor already
            return
        self.begin_turn()

    def suggest_cell(self, c: dict) -> tuple:
        """Where auto-placement would put the unplaced `c` now (place_fighter() without keeping it)."""
        return self.auto_cell(c)

    def entry_cell(self, c: dict, free: Iterable[tuple[int, int]] | None) -> tuple | None:
        """Where a joiner's placement cursor starts (PO.entry_cell(): their zone, else by an exit, out of reach)."""
        return PO.entry_cell(c, free, self.chars, self.grid, self.zones, self.sides)

    def place_fighter(self, c: dict) -> str:
        """Put an unplaced fighter on the map (auto_cell()'s pick). Returns their id."""
        self.session.place(c, self.auto_cell(c))
        return R.fid(c)

    def auto_cell(self, c: dict) -> tuple:
        """The cell auto-placement puts an unplaced fighter on (PO.auto_cell(): the engine's rule, as a playout's)."""
        return PO.auto_cell(c, self.chars, self.grid, self.zones, self.sides)

    def start_level(self, c: dict) -> int:
        """The level auto-placement puts `c` on: their side's deploy zone's (a scenario slot's), else the ground (0)."""
        return PO.start_level(c, self.grid, self.zones, self.sides)

    def zone_cell(self, c: dict, free: Iterable[tuple[int, int]]) -> tuple | None:
        """The free cell of c's side's deploy zone nearest its centre (PO.zone_cell()); None without room."""
        return PO.zone_cell(c, free, self.zones, self.sides)

    def roll_initiative(self, c: dict) -> tuple[int, tuple]:
        """Roll d10 + initiative for `c` (PO.roll_initiative()); remembers the sort key for later inserts."""
        die, key = PO.roll_initiative(c, self.dice)
        self.init_keys[R.fid(c)] = key
        return die, key

    @property
    def actions(self) -> TurnPanel:
        """The turn panel's logic (fights.present.fight.turn); its widget is in the right column."""
        return self.turn_panel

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

    def listed_actions(self, actor: dict) -> list[dict]:
        """The actions the turn panel lists for `actor`: their whole pool (a peaceful place lists fewer in peace).

        Not a death action (death-actions): it fires by itself, never taken.
        """
        return [a for a in R.all_actions(actor) if a.get("trigger") != "death"]

    def actions_hint(self) -> str:
        """The action list's bottom line: the keys that play the selected action."""
        return "x act · d dry run"

    def move_reach(self) -> dict:
        """The cells the actor's free move reaches, with their cost (a peaceful place: any distance, in peace)."""
        return R.reachable(self.actor, self.chars, self.grid, self.sides)

    def map_picked(self, cell: tuple[int, int]) -> bool:  # noqa: ARG002  the hook's signature; the base uses no cell
        """A cell picked on the map, taken by the app itself (True: the map does nothing more with it)."""
        return False

    def shell_aims(self, a: dict | None) -> tuple | None:
        """Each shell's aim of a `spread` area (the first the aim, then the ones picked after it), None otherwise.

        The shells not picked fall on the first aim (the command leaves them out).
        """
        if not a or not Q.spread(a) or not Q.aims(a) or self.aim is None:
            return None
        return (self.aim, *self.shells[: Q.hits(a) - 1])

    def selected_action(self) -> dict | None:
        """The selected action of the actor, or None."""
        if not self.action_id:
            return None
        return next((a for a in R.all_actions(self.actor) if a["id"] == self.action_id), None)

    def log_line(self, text: str, style: str = "") -> None:
        """Write a line to the log pane, the log file and the strip."""
        self.part("log").write(Text(text, style=style))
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
            self.after_refresh(self.log_strip.redraw_strip)

    def action_strip_mode(self) -> None:
        """B: the strip shows the narrator's lines, or the whole log."""
        self.strip_mode = "all" if self.strip_mode == "summary" else "summary"
        self.notify("Log strip: " + ("the whole log" if self.strip_mode == "all" else "the narrator's lines"))
        self.log_strip.redraw_strip()

    def update_subtitle(self) -> None:
        """The ground objects, plus the auto-play delay while the AI plays anyone, and the motion speed when not 1."""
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
        if self.side_overlay:
            text += "  |  sides"
        if self.motion_said and not self.motion:
            text += "  |  motion off"
        if self.motion_speed != 1:
            text += f"  |  motion ×{self.motion_speed:g}"
        self.show_sub_title(text)

    # ------------------------------------------------------------------ the map: destination and away cell
    def action_overlay_cycle(self) -> None:
        """`O`: the map's overlays, in turn: none, threat, sight, threat and sight (the sub-title says which)."""
        self.board.cycle_overlays()

    def action_side_overlay(self) -> None:
        """`S`: the side overlay on or off (side-overlay; the sub-title says when it is on)."""
        self.side_overlay = not self.side_overlay
        self.notify("Sides " + ("shown" if self.side_overlay else "hidden"))
        self.update_subtitle()
        if self.panes_up():
            self.board.refresh_map()

    def action_view_3d(self) -> None:
        """`3`: the map in 3D or the tactical view (web-map-3d), drawn at once.

        The client plays the transition (map-3d-tactical-transition); the choice is written to the data root's
        settings.json.
        """
        self.view3d = not self.view3d
        SET.set_flag("map_3d", self.view3d)
        self.notify("3D view" if self.view3d else "Tactical view")
        if self.panes_up():
            self.board.refresh_map()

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
        w, h = self.screen_size()
        return w >= NARROW and h >= MAP_MIN_ROWS

    def layout(self) -> dict:
        """The screen's sizes for the terminal (columns and rows).

        fight_layout()'s: the fighters' bar, the turn panel and the details, the map and its window (cells), the log.
        """
        w, h = self.screen_size()
        pane = self.pane_shown()
        tall = pane and self.map_tall
        return fight_layout(w, h, pane=pane, tall=tall, log=self.log_shown)

    def fit_map(self) -> None:
        """Lay the screen out for the terminal (layout()).

        Lay the screen out for the terminal (layout()): the map pane shown unless the terminal is narrow and the
        user hasn't asked for it (m) (the big map, M, takes everything), the turn panel's width, the map's window
        fitted, the log's height.
        """
        if not self.panes_up():
            return
        view = self.part("map")
        was = view.display
        view.display = self.expanded or self.pane_shown()
        self.apply_layout(self.layout())  # the host's widths and heights (the log's too)
        self.log_strip.fit_strip()
        if self.board.fit_window() or (view.display and not was):
            self.board.refresh_map()
        self.roster.refresh_roster()

    def action_toggle_log(self) -> None:
        """G: the log pane hidden (its rows go to the map and the panels) or shown; remembered for the next fights."""
        self.show_log(on=not self.log_shown)

    def show_log(self, *, on: bool) -> None:
        """The log pane shown or hidden, the choice written to the data root's settings.json."""
        self.log_shown = on
        SET.set_flag("hide_log", not on)
        if not on:
            if self.log_tall:
                self.set_log_tall(on=False)
            elif self.has_focus("log"):
                self.part("actions").focus()
        self.notify("Log shown" if on else "Log hidden: G or N shows it")
        self.fit_map()

    def action_zoom_fit(self) -> None:
        """0: the map zoomed so the whole map (its level) fits the pane, kept fitted on a resize; 0 again: 100%.

        Only a host that scales the map's characters (the browser's, a `layers` client) can: the terminal says so.
        """
        view = self.board.map_view()
        if view is None or not view.zoomable:
            return
        if not self.layers:
            self.notify("Zoom to fit works in the browser (fight --web)")
            return
        view.fitted = not view.fitted
        if not view.fitted:
            view.zoom = 1.0
        self.board.zoomed()

    def action_zoom(self, step: int) -> None:
        """ctrl+plus (`step` 1) / ctrl+minus (-1): the map's zoom a step of ZOOMS in or out, the window fitted to it.

        Only a host that scales the map's characters can, as for zoom to fit.
        """
        view = self.board.map_view()
        if view is None or not view.zoomable:
            return
        if not self.layers:
            self.notify("Zoom works in the browser (fight --web)")
            return
        if view.zoom_step(step):
            self.drain_maps()

    def action_expand(self) -> None:
        """M: the big map in, or back out unchanged (from the big log: the big map, whatever it covered)."""
        if self.panes_up():
            if self.log_tall:
                self.set_log_tall(on=False)
                self.board.set_expanded(on=True)
                return
            self.board.set_expanded(on=not self.expanded)

    def action_status_order(self) -> None:
        """v: the next order for a big fight's status table (distance, initiative, side)."""
        self.roster.next_status_order()

    def action_map(self) -> None:
        """m: show and focus the map; focused, the tall map; tall, hide it (the big map: back and hidden).

        The tall map takes the turn panel's and the details' columns (both hidden; Board.set_tall()).
        """
        view = self.board.map_view()
        if view is None:
            return
        if self.log_tall:
            self.set_log_tall(on=False)
        if self.expanded:
            self.board.set_expanded(on=False)
            self.board.show_map(on=False)
            self.part("actions").focus()
            return
        if not view.display:
            self.board.show_map(on=True)
            view.focus()
        elif not self.has_focus("map"):
            view.focus()
        elif not self.map_tall:
            self.board.set_tall(on=True)
        else:
            self.board.show_map(on=False)
            self.part("actions").focus()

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
        if self.has_focus("map"):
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
        if self.has_focus("map"):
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
        if ev.has(EV.Split) and self.split_fighters(ev):  # they split apart: the order already points at the next
            if self.scenario_tick(next_up=False):
                return True, None
            return True, self.begin_turn()
        if self.scenario_tick(ended_turn=c):
            return True, None
        if self.too_few():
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
        if self.too_few() or self.nobody_left_to_act():
            return self.finish()
        done, value = self._skip_turns()
        if done:
            return value
        self.turn_no += 1
        self.log_strip.undo.sync_turns(begin=True)  # where taking this turn back goes to
        self.dest, self.away, self.away_mode = None, None, False  # every turn starts standing still
        self.then, self.then_mode, self.aim = None, False, None
        self.shells, self.hit_ids, self.spot = [], {}, None
        self.board.follow_actor()
        self.log_line(f"--- Turn {self.turn_no}: {self.actor['name']}'s turn ---", "bold")
        self.show_turn_start()
        if not (self.expanded or self.covered()):  # the big map and the big log keep the focus
            self.part("actions").focus()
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

    def action_narrate(self) -> None:
        """l: the narrator tells the turns since its last line (fight/narrate.py)."""
        self.teller.press()

    def action_narrate_choosing(self) -> None:
        """L: the same, the turns (or one turn) and each kill's finisher chosen from lists first."""
        self.teller.press(choose=True)

    def action_narration(self) -> None:
        """V: the narration panel opened and focused; focused, closed."""
        raise NotImplementedError

    def action_narration_all(self) -> None:
        """X: the hidden passages shown in the narration panel, or hidden again."""
        raise NotImplementedError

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

    def too_few(self) -> bool:
        """Too few left for the fight to go on: one or nobody alive (a course runs with one runner, not with none)."""
        n = len(self.alive_chars())
        return n == 0 or (n == 1 and not self.course())

    def course(self) -> bool:
        """The scenario has a `finish` objective (obstacle-courses): one runner alone keeps the fight going."""
        return any(o.get("type") == "finish" for o in self.objectives or ())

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
        self.autoplay.drop_stream()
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
        self.actions.set_acting(on=False)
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
        """Where a wave's fighter arrives (PO.wave_cell(): its `at`, else its `zone`, else by an exit)."""
        by_exit = lambda c, free: self.entry_cell(c, free)  # noqa: E731, PLW0108  looked up only when needed
        return PO.wave_cell(entry, c, self.chars, self.grid, fallback=by_exit)

    def bring_wave(self, i: int) -> None:
        """Wave `i` arrives.

        Wave `i` arrives: each fighter (a sheet joins reset to its start, a creature is spawned into the fight's
        folder) with its loadout, side, AI (default on) and lethality, on its cell, in its zone or by an exit, never
        through the placement screen; the message logged as a narrator line and notified. Marked done (a repeating wave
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
                if goal := OB.goal_for(entry, self.sides.get(R.fid(c)), self.objectives, fixed=R.fixed(c)):
                    self.goals[R.fid(c)] = goal
                if entry.get("auto", True):
                    self.auto.add(R.fid(c))
                return self.wave_cell(entry, c)

            return place

        for entry in w["fighters"]:
            if entry.get("sheet"):
                why = self.join(entry["sheet"], reset=True, place=placer(entry), entry=entry)
            else:
                try:
                    why, _ = self.spawn_creature(entry["creature"], place=placer(entry), entry=entry)
                except SystemExit as e:
                    why = str(e)
            if why:
                self.log_line(f"wave: {entry.get('sheet') or entry.get('creature')} can't come in: {why}", "yellow")
        self.log_strip.log_news(w["message"])
        self.notify(w["message"], timeout=8)
        self.save_settings()

    def finish_scenario(
        self, outcome: dict, *, next_up: bool = True, again: bool = False, hint: str | None = None
    ) -> None:
        """A scenario objective is met: the fight stops (over) with its outcome.

        A scenario objective is met: the fight stops (over) with its outcome, logged bold, notified and saved;
        K plays on. `again`: a resumed fight that had already ended (the outcome said once more); `hint`: what is
        said after the outcome (None: `OUTCOME_HINT`; a high-risk match says its extra rounds).
        """
        self.sc.outcome = outcome
        self.over = True
        self.autoplay.drop_stream()
        self.log_strip.narration.write()
        self.next_up = next_up and not again  # resumed: the order was rolled again, its first fighter is up
        msg = f"{outcome['text']}. {self.OUTCOME_HINT if hint is None else hint}"
        self.log_line(msg, "bold green" if outcome["result"] == "win" else "bold red")
        self.notify(msg, timeout=10)
        self.actions.set_acting(on=False)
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
        self.actions.set_acting(on=True)
        self.log_line("Keep going: the objectives are done with, the fight goes on.", "bold green")
        if self.next_up:
            self.advance_turn()
        self.save_settings()
        self.begin_turn()
        return None

    def refresh_status(self) -> None:
        """Draw the roster and the map again."""
        self.roster.refresh_roster()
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
            self.ai_changed()
            self.log_line(f"Scene tags: {tags.replace(',', ', ') or 'none'}")
            self.save_settings()
            if not self.over:
                self.actions.rebuild_actions()

        self.open_scene_tags(done)

    def action_edit_fighter(self) -> None:
        """E: anyone's state edited by hand in a dialog (a set-up to test), then the fight goes on from it."""
        if not self.panes_up():
            return
        if self.sc.peace:
            self.notify("Editing a fighter is for a fight", severity="warning")
            return
        self.board.finish_motion()  # a turn being animated goes on first
        if self.thinking:
            self.notify("The AI is still thinking", severity="warning")
            return
        if self.over and (why := self.undo_refusal()):  # recorded: the run has moved on
            self.notify(why, severity="warning")
            return
        if self.auto and not self.over and not self.auto_paused:
            self.autoplay.pause_auto("editing: p resumes, . plays one turn")

        def done(changed: object) -> None:
            if changed:
                self.after_edit()

        target = self.selected_target()
        self.open_fighter_edit(R.fid(target if target is not None else self.actor), done)

    def after_edit(self) -> None:
        """Fighters were edited by hand: the turn starts over from how things stand now (undo comes back here).

        A fight that had ended goes on when there is someone to fight again (a scenario's outcome stays: K).
        """
        self.ai_changed()
        self.autoplay.cancel_auto()
        self.auto_best = self.ai_note = None  # picked for how things stood before
        self.dest, self.away, self.away_mode = None, None, False
        self.then, self.then_mode, self.aim = None, False, None
        self.shells, self.hit_ids, self.spot = [], {}, None
        stuck = self.too_few() or self.nobody_left_to_act()
        if self.over:
            if stuck or (self.sc.outcome and not self.sc.done):
                self.save_settings()
                self.refresh_status()
                return
            self.over = False
            self.actions.set_acting(on=True)
            self.log_line("The fight resumes.", "bold green")
            self.begin_turn()
            return
        if stuck or not standing(self.actor):
            self.begin_turn()  # ends the fight, or skips to who can act
            return
        self.log_strip.undo.sync_turns(begin=True)
        self.save_settings()
        self.refresh_roster()

    # ------------------------------------------------------------------ lists
    def action_cycle(self, which: str) -> None:
        """t, o, c: the next target, object or compel target."""
        if self.over or not self.panes_up():
            return
        sel = self.part(which)
        if sel.display:
            sel.action_step(1)

    def action_pick_target(self) -> None:
        """T: the target from a filterable list."""
        if self.over or not self.panes_up():
            return
        self.target_list_open = True  # a pick under way: the side overlay shows (side-overlay)
        if self.panes_up():
            self.board.refresh_map()

        def done(name: str | None) -> None:
            self.target_list_open = False
            if name is not None:
                self.actions.set_target(name)
            if self.panes_up():
                self.board.refresh_map()

        self.open_target_pick(done)

    def action_pick_spot(self) -> None:
        """C: where the selected action hits, from a list or in the player's own words (an action with `hit_spot`)."""
        if self.over or not self.panes_up():
            return
        a = self.selected_action()
        if not a or not a.get("hit_spot"):
            self.notify(NO_SPOT.format(a["name"] if a else "This action"))
            return

        def done(spot: str | None) -> None:
            if spot is not None:
                self.actions.set_spot(spot)
                self.actions.rebuild_spot()

        self.open_spot_pick(done)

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
        inputs = self.autoplay.inputs()
        if self.streams and self.stream.verdict(self.turn_no, inputs.actor, inputs) == TAKE:
            ranked = self.stream.relink(self.stream.pick_for(self.turn_no), self.session.state.ground)
            if not isinstance(ranked, Exception):
                return self.autoplay.take_pick(ranked, quiet=quiet)
        # the stream's thread owns the fight's potentials while it may run: a throwaway cache here
        cache = AI.PotentialCache() if self.streams else self.potentials
        scene = R.copy_fighters(self.chars, private=False)
        # never starts the pick process or a pool here: the main thread doesn't wait for a start-up
        ranked = inputs.suggest(scene, cache=cache, picker=pickproc.ready(), pool=playpool.ready)
        return self.autoplay.take_pick(ranked, quiet=quiet)

    def ai_changed(self) -> None:
        """An AI setting kept beside the state changed: `ai_version` moves on, the AI turn stream is dropped.

        The settings: sides, lethality, attitudes, goals, who is AI-played, the scene tags, the map.
        """
        self.ai_version += 1
        self.autoplay.drop_stream()

    # ------------------------------------------------------------------ auto-play (AI-played fighters)
    def action_toggle_auto(self) -> None:
        """The AI plays the fighter whose turn it is from now on, or gives them back to the user."""
        if self.over:
            return
        name, i = self.actor["name"], R.fid(self.actor)
        self.ai_changed()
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

    def action_motion_faster(self) -> None:
        """`}`: turns animated faster (the next rung of MOTION_SPEEDS)."""
        self.step_motion_speed(faster=True)

    def action_motion_slower(self) -> None:
        """`{`: turns animated slower (the rung below on MOTION_SPEEDS)."""
        self.step_motion_speed(faster=False)

    def step_motion_speed(self, *, faster: bool) -> None:
        """Move the motion speed one rung along MOTION_SPEEDS (the nearest rung that way from an off-ladder value).

        Applies from the next motion: logged, notified, the sub-title and the fight's settings updated; a warning
        at either end of the ladder.
        """
        speed = self.motion_speed
        if faster:
            new = min((s for s in MOTION_SPEEDS if s > speed), default=None)
        else:
            new = max((s for s in MOTION_SPEEDS if s < speed), default=None)
        if new is None:
            self.notify(
                f"Motion is already as {'fast' if faster else 'slow'} as it goes (×{speed:g})", severity="warning"
            )
            return
        self.motion_speed = new
        self.log_line(f"Motion speed: ×{new:g}", "magenta")
        self.notify(f"Motion ×{new:g}")
        self.update_subtitle()
        self.save_settings()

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
        self.open_sides(self.after_sides)

    def after_sides(self) -> None:
        """The sides screen closed: saved, drawn again and logged (the AI turn stream dropped)."""
        self.ai_changed()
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
        return side_words(c, self.sides)

    def action_spawn_object(self) -> None:
        """`n`: the add-object screen."""
        if self.thinking:
            return self.notify("The AI is still thinking", severity="warning")
        self.open_spawn()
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
        self.open_roster()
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

    def remove_fighter(self, c: dict, *, how: str = "fled") -> bool:
        """Take `c` out of the scene and the turn order (roster leave, a successful flee, a finish, a split), unchecked.

        True if it was the actor's turn (self.turn then already points at the next fighter). `how`: `fled`
        counts as gone for `escape` and `defeat`; `finished` is a runner who finished (obstacle-courses); `split` is a
        fighter who split apart (creature-split): beaten, never fled.
        """
        name, i = c["name"], R.fid(c)
        forgot = []
        self.autoplay.drop_stream()

        def go(scene: R.Scene) -> None:
            R.leave_grid(scene.by_id[i])  # off the map, in no grapple
            forgot.extend(o["name"] for o in scene.fighters if o is not scene.by_id[i] and R.forget_target(o, i))

        self.session.update(go)
        for other in forgot:
            self.log_line(f"{other} is no longer compelled to go after {name}", "dim")
        if self.objectives is not None and how == "fled":
            self.sc.flee(c, self.sides)  # fled, or left through the roster: both count as getting away
        elif self.objectives is not None and how == "split":
            self.sc.split_off(c, self.sides)
        idx = self.order.index(i)
        self.order.pop(idx)
        self.session.leave(c)
        self.init_keys.pop(i, None)
        self.last_action.pop(i, None)
        self.last_target.pop(i, None)
        self.log_line(f"- {name} {'splits apart' if how == 'split' else 'leaves the fight'}", "bold magenta")
        if idx < self.turn:
            self.turn -= 1
        elif idx == self.turn:
            if self.order and idx >= len(self.order):  # the last in the order left: the order wraps
                self.round_due = True
            self.turn %= max(1, len(self.order))
            return True
        return False

    def split_fighters(self, ev: Outcome) -> bool:
        """The turn's splits (creature-split), before its waves and objectives: each parent out, its pieces in.

        For each `Split` in order: the parent leaves (remove_fighter(how="split")) and each piece is spawned into the
        fight's folder (spawn_creature()), with the parent's side, auto-play, lethality, attitude and goal, on the
        square of the parent's footprint SP.place_pieces() gives it; one with no room (unlinted data) is logged and
        doesn't come. True when the actor was among the parents (the turn then already points at the next fighter).
        """
        actor_left = False
        for e in ev.of(EV.Split):
            if e.who not in self.order:
                continue  # already gone
            c = self.by_id(e.who)
            side = R.side_of(c, self.sides)
            lethal, attitude, goal = self.lethal.get(e.who), self.attitudes.get(e.who), self.goals.get(e.who)
            auto = e.who in self.auto
            parent = SP.footprint(c)
            try:
                cells = SP.place_pieces(parent, e.pieces, self.grid, [x for x in self.chars if x is not c])
            except SystemExit as err:  # a piece names no template (the lint says so)
                self.log_line(f"{c['name']} can't split: {err}", "yellow")
                continue
            actor_left = self.remove_fighter(c, how="split") or actor_left
            for cid, cell in zip(e.pieces, cells, strict=True):
                if cell is None:
                    self.log_line(SP.no_room(R.creature_template(cid)["name"]), "yellow")
                    continue
                why, _ = self.spawn_creature(
                    cid, place=self.split_placer(cell, side, lethal, attitude, goal, auto=auto)
                )
                if why:
                    self.log_line(f"split: {cid} can't come in: {why}", "yellow")
        return actor_left

    def split_placer(
        self,
        cell: tuple[int, int],
        side: str | None,
        lethal: str | None,
        attitude: str | None,
        goal: list | None,
        *,
        auto: bool,
    ) -> Callable[[dict], tuple | None]:
        """split_fighters(): a piece's `place` for join(): the parent's settings given to it, then its cell."""

        def place(c: dict) -> tuple | None:
            i = R.fid(c)
            if side is not None:
                self.set_side(i, side)
            if lethal:
                self.lethal[i] = lethal
            if attitude:
                self.attitudes[i] = attitude
            if goal:
                self.goals[i] = goal
            if auto:
                self.auto.add(i)
            return cell

        return place

    def spawn_creature(
        self, cid: str, place: Callable[[dict], tuple | None] | None = None, *, entry: dict | None = None
    ) -> tuple[str | None, str | None]:
        """Spawn a new instance of a common creature into the fight's folder and bring it in (`place`, `entry`: join's).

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
        return self.join(c["_path"], reset=False, place=place, entry=entry), c["name"]

    def join(
        self, path: str, *, reset: bool, place: Callable[[dict], tuple | None] | None = None, entry: dict | None = None
    ) -> str | None:
        """Bring a character into the fight (reinforcements): rolls initiative and slots them into the order.

        Returns the reason it was refused, or None. Joining a finished fight restarts it. `place(c)` (a wave): called
        once they are in the order, returns their cell (None: auto-placed), never the placement screen. `entry` (a
        wave's): the scenario entry whose loadout they arrive with (R.preset_status()), if it has one.
        """
        try:
            c = R.load(path)
        except SystemExit as e:
            return str(e)
        except (OSError, ValueError) as e:
            return f"can't read {path}: {e}"
        if reason := self.join_blocker(c, reset=reset):
            return reason
        self.autoplay.drop_stream()
        self.sheet_dirs.add(os.path.dirname(os.path.abspath(path)))  # noqa: PTH100, PTH120  abspath: the user's spelling, `..` collapsed, no symlink followed
        if self.over and self.next_up:  # the last actor already acted; the next in line is up once it resumes
            self.advance_turn()
        status = R.preset_status(c, entry) if entry else None
        if status is None:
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
            self.open_placement([R.fid(c)], lambda: self.arrive(c), entry=True)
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
            self.actions.set_acting(on=True)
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
            content=self.actions.chosen_content(),
            targets=self.actions.chosen_targets(a),
            aims=self.shell_aims(a),
            spot=self.actions.chosen_spot(a),
        )
        if dry:  # a plain step on the state: its result is shown and dropped, nothing to put back
            after, ev = R.step(state, command, self.dice)
            self._log_action(ev, actor, dry=True)
            return self.board.refresh_map(after.view().fighters, "dry run: where they would end up")
        previewed = tuple(self.board.previews().paths())
        ev = self.session.act(command, self.dice)
        self.board.turn_paths = walked_paths(ev, previewed, R.position(actor))  # web-path-lines: played with the turn
        before = None if not self.board.animates() else state.view().fighters
        fire = M.fire_areas(state, ev, command) if before is not None and self.board.layers() else ()
        spray = M.spill_areas(state, ev, command) if before is not None and self.board.layers() else ()
        gore = M.bursts(state, ev) if before is not None and self.board.layers() and SET.gore() else ()
        hits = M.mark_hits(state, self.session.state, ev, command) if before is not None and self.board.layers() else ()
        self._log_action(ev, actor, dry=False)
        return self._finish_action(ev, actor, a, fp, before, fire=fire, gore=gore, hits=hits, spray=spray)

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

    def _finish_action(
        self,
        ev: Outcome,
        actor: dict,
        a: dict,
        fp: tuple | None,
        before: list[dict] | None,
        *,
        fire: tuple = (),
        gore: tuple = (),
        hits: tuple = (),
        spray: tuple = (),
    ) -> None:
        """do_action(), a real act: the turn recorded and saved, then animated (when it is) before after_turn().

        `fire`: the turn's fiery areas (marks.fire_areas()) for a host that draws their flames (web-fire-areas);
        `gore`: its gore bursts (marks.bursts()) for one that draws them with the flag on (gore-effects); `hits`: the
        hit each of its new marks belongs to (marks.mark_hits()) for one that lays them hit by hit (web-hit-by-hit).
        A host that draws the layers flies the shots itself (web-shot-lines). `spray`: the areas that lay a spill
        (marks.spill_areas()) for a host that draws their spray (spills).
        """
        self.memory.record(R.fid(actor), a["id"], fp)
        self.auto_streak = self.auto_streak + 1 if self.auto_acting else 0  # a user turn (or step) resets it
        self.summaries = []  # a played turn starts the group `s` copies
        self.summary_actor = R.fid(actor)
        self.log_strip.log_summary(ev)
        self.last_target[R.fid(actor)] = self.target_id  # the selection they acted with
        for _i, note in ev.cleanup:
            self.log_line(note, "dim")
        anim = (
            build_animation(
                ev,
                before,
                self.chars,
                self.grid,
                tileset=self.tileset,
                objects=self.session.state.ground,
                fire=fire,
                gore=gore,
                fly=self.board.layers(),
                mark_hits=hits,
                speed=self.motion_speed,
                spray=spray,
            )
            if before is not None
            else []
        )
        calls = self.board.turn_callouts(ev, actor, a)
        if not anim:
            if calls:
                self.board.map_view().hold_callouts(calls)
            return self.after_turn(ev, actor)
        calls = callout_frames(anim, calls, ev.actor, ev.target)  # with a move after the action: shown before it
        self.motion_target = ev.target
        self.dest, self.away, self.away_mode = None, None, False  # the turn is over: no destination to show
        self.then, self.then_mode, self.aim = None, False, None
        self.shells, self.hit_ids = [], {}
        self.refresh_status()
        view = self.board.map_view()

        def done() -> None:
            if calls:
                view.hold_callouts(calls)  # before the next turn begins: its own turn replaces them
            self.after_turn(ev, actor)

        view.play(anim, done)
        return None

    @property
    def roster_flash(self) -> dict:
        """{id: flash} for the roster: the hit's or the crit's flash on the target in the frame the map shows now.

        The map's own frame, so the two flash together: the map's timer redraws the roster with it (Board), and the
        web's frames carry each frame's roster (FightPresenter.motion_frames()).
        """
        view = self.board.map_view()
        shown = view.frame_now if view is not None and view.playing else None
        return fighter_flash(shown, self.motion_target)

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
        if ev.has(EV.Split) and self.split_fighters(ev):  # the actor split apart: the turn already points on
            self.refresh_status()
            return None if self.scenario_tick(next_up=False) else self.begin_turn()
        if ev.has(EV.Fled):  # got away: out of the fight, and begin_turn ends it if that was the last rival
            self.notify(f"{actor['name']} fled")
            self.remove_fighter(actor)
            if self.scenario_tick(next_up=False):  # the turn already points at the next fighter
                return None
            return self.begin_turn()
        if self.objectives is not None and OB.finishing(self.objectives, actor, self.sides, self.sc, self.grid):
            return self.cross_the_line(actor)
        self.refresh_status()
        if not self.scenario_tick(ended_turn=actor):
            self.next_turn()
        return None

    def next_turn(self) -> None:
        """after_turn() with no outcome: the fight ends with too few left, else the next fighter's turn begins."""
        if self.too_few():
            self.finish()
            return
        self.advance_turn()
        self.begin_turn()

    def cross_the_line(self, c: dict) -> None:
        """`c`, a runner, ended their own turn in the finish zone: recorded with the round, off the map, the next up.

        The objectives are checked (the turn already points at the next runner), then the next turn begins.
        """
        OB.finish_runner(self.sc, c, self.sides)
        self.notify(f"{c['name']} finished")
        self.log_line(f"*** {c['name']} crosses the finish line in round {self.round_no} ***", "bold green")
        self.remove_fighter(c, how="finished")
        self.update_subtitle()
        if not self.scenario_tick(next_up=False):
            self.begin_turn()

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
        self.copy_text("\n".join(lines))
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

    def ai_choosing(self) -> bool:
        """The AI is still picking an AI-played actor's move: the panes' selection is the last turn's, not shown."""
        return self.thinking and self.actor is not None and R.fid(self.actor) in self.auto

    def action_act(self) -> None:
        """`x`: act (from the big map and the big log too, which give the panes back)."""
        self.set_log_tall(on=False)
        self.board.set_expanded(on=False)  # x and d work from the big map too, and bring the panes back
        self.do_action(dry=False)

    def action_dry_run(self) -> None:
        """`d`: dry run (from the big map and the big log too, which give the panes back)."""
        self.set_log_tall(on=False)
        self.board.set_expanded(on=False)
        self.do_action(dry=True)

    # ------------------------------------------------------------------ the host's side (FightPresenter)
    def part(self, pid: str) -> object | None:
        """The part drawn under the id `pid` (fights.present.fight.owner), None while it isn't there."""
        raise NotImplementedError

    def panes_up(self) -> bool:
        """The fight's parts are there (False before they are, and once the host is tearing down)."""
        raise NotImplementedError

    def has_focus(self, pid: str) -> bool:
        """The part `pid` has the focus."""
        raise NotImplementedError

    def screen_size(self) -> tuple[int, int]:
        """The screen's (columns, rows)."""
        raise NotImplementedError

    def apply_layout(self, sizes: dict) -> None:
        """The widths and heights of fight_layout() (`sizes`) given to the parts (the log's height too)."""
        raise NotImplementedError

    def set_log_tall(self, *, on: bool) -> None:
        """The log on the whole screen (`on`), or back in its pane."""
        raise NotImplementedError

    def covered(self) -> bool:
        """The log or the narration panel has the whole screen: the panes are hidden and the focus stays there."""
        return self.log_tall

    def show_passage(self, entry: int) -> None:
        """The passage just written at log index `entry` shown in the narration panel."""
        raise NotImplementedError

    def show_answer(self, entry: int, who: str) -> None:
        """The answer just given on the autopsy of `who` in the passage `entry` shown in the narration panel."""
        raise NotImplementedError

    def show_expanded(self, *, on: bool) -> None:
        """The big map in (`on`) or out: the sidebar, the work row and the log hidden or shown."""
        raise NotImplementedError

    def show_sub_title(self, text: str) -> None:
        """The header's sub-title."""
        raise NotImplementedError

    def after_refresh(self, fn: Callable[[], None]) -> None:
        """`fn()` once the screen is drawn again (now, where nothing waits for a paint)."""
        raise NotImplementedError

    def later(self, seconds: float, name: str, fn: Callable[[], None]) -> Timer:
        """`fn()` in `seconds` on the host's clock (`name`: the timer's); a handle whose stop() cancels it."""
        raise NotImplementedError

    def in_worker(self, name: str, job: Callable[[], object], done: Callable[[object], None]) -> None:
        """`job()` off the screen's thread; `done(result)` back on it once it ends."""
        raise NotImplementedError

    def in_stream(
        self,
        job: Callable[[Callable[[object], None], Callable[[], bool]], object],
        post: Callable[[object], None],
        done: Callable[[object], None],
    ) -> None:
        """The AI turn stream's worker: `job(send, stopped)` off the screen's thread (`streams` hosts only).

        Each `send(value)` reaches `post(value)` on the screen's thread, in order, then `done(result)`; `stopped()` is
        true once another stream worker started or the screen is gone.
        """
        raise NotImplementedError

    def copy_text(self, text: str) -> None:
        """`text` to the clipboard."""
        raise NotImplementedError

    def open_map_pick(self, done: Callable[[str | None], None]) -> None:
        """The map picker of `map_catalog`; `done(the map picked, None: the default arena)`."""
        raise NotImplementedError

    def open_placement(self, ids: list[str], done: Callable[[], None], *, entry: bool = False) -> None:
        """The placement screen for the fighters `ids` (`entry`: joiners, by an exit), then `done()`."""
        raise NotImplementedError

    def open_scene_tags(self, done: Callable[[str | None], None]) -> None:
        """The scene tags dialog; `done(the tags typed, None: cancelled)`."""
        raise NotImplementedError

    def open_fighter_edit(self, who: str, done: Callable[[object], None]) -> None:
        """The edit dialog (E) on fighter `who`; `done(whether anything was changed)`."""
        raise NotImplementedError

    def open_target_pick(self, done: Callable[[str | None], None]) -> None:
        """The target list (T); `done(the id picked, None: cancelled)`."""
        raise NotImplementedError

    def open_spot_pick(self, done: Callable[[str | None], None]) -> None:
        """The list of where a blow may hit (C); `done(the words, ANYWHERE, None: cancelled)`."""
        raise NotImplementedError

    def open_narrate(self, offers: list, done: Callable[[object], None]) -> None:
        """The narrator's panel (L) over what can be told (narrate.Offer); `done(the one picked, None: cancelled)`."""
        raise NotImplementedError

    def open_ask(self, name: str, body: str, asked: list, done: Callable[[str | None], None]) -> None:
        """The panel for a question on the autopsy of `name` (`body`); `done(the question, None: cancelled)`."""
        raise NotImplementedError

    def open_key(self, why: str, path: Path, done: Callable[[str | None], None]) -> None:
        """The prompt for the narrator's API key (`why` there is none, `path` where it goes); `done(the key, None)`."""
        raise NotImplementedError

    def open_sides(self, done: Callable[[], None], sides: object = None) -> None:
        """The sides screen (g; `sides`: a locked one, a match's or a step's), then `done()`."""
        raise NotImplementedError

    def open_spawn(self) -> None:
        """The add-object screen (n)."""
        raise NotImplementedError

    def open_roster(self) -> None:
        """The roster screen (f)."""
        raise NotImplementedError
