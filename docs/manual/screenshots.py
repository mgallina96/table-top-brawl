"""The manual's screenshots: each recipe drives a program's presenters and Chromium takes the picture (a PNG).

    uv run python docs/manual/screenshots.py               # every shot, into docs/manual/images/
    uv run python docs/manual/screenshots.py --only keys   # one shot (repeatable)
    uv run python docs/manual/screenshots.py --list        # the recipes
    uv run python docs/manual/screenshots.py --out DIR     # somewhere else (the tests use a temporary folder)

A recipe is a name, the program it builds (in a scratch folder: the fight's state, spawned creatures and logs never
reach data/fighters/ or the saves), a size in cells and steps: keys to press, a condition to wait for, a call to make.
The steps run on the presenter harness (tests/present.py): nothing runs by itself there, so a step's wait runs the
workers and then the clock until its condition holds, never a timed pause. At the shot, the presenters on the
harness's stack are handed to a web host session, served, and Playwright's Chromium draws them (the DOM client, as a
player sees it) at the recipe's size: a viewport of the client's measured cell times the cells, device scale 1. The
picture is taken once the page's DOM has settled. Every recipe uses a fixed seed, the dark tileset, and motion and
callouts off, so a rerun on unchanged code (with the same Chromium, which uv.lock pins) gives the same files.

Offline, like the benchmarks: run it when a screen a shot shows changes (the house rule in openspec/config.yaml).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))  # tests/present.py (the harness) and tests/web_browser.py (the browser)

from fights import editor as E  # noqa: E402
from fights.engine import campaign as C  # noqa: E402  after tests/ is on the path, like the others
from fights.engine import dice as D  # noqa: E402
from fights.engine import difficulty as DF  # noqa: E402
from fights.engine import dm as DM  # noqa: E402
from fights.engine import fightfiles as FF  # noqa: E402
from fights.engine import filenames as FN  # noqa: E402
from fights.engine import objectives as OB  # noqa: E402
from fights.engine import paths  # noqa: E402
from fights.engine import resolve as R  # noqa: E402
from fights.engine import rips as RIPS  # noqa: E402
from fights.engine import settings as SET  # noqa: E402
from fights.engine import tournament as T  # noqa: E402
from fights.engine import world as W  # noqa: E402
from fights.present import campaign as PC  # noqa: E402
from fights.present import events as PEV  # noqa: E402
from fights.present import kit as K  # noqa: E402
from fights.present import tournament as PT  # noqa: E402
from fights.present.editor import scnform as SCF  # noqa: E402
from fights.present.editor.legend import LegendDetail  # noqa: E402
from fights.present.editor.presenter import EditorProgram  # noqa: E402
from fights.present.fight import screens as FD  # noqa: E402
from fights.present.fight import setup as FS  # noqa: E402
from fights.present.fight.screen import FightPresenter, FightProgram  # noqa: E402
from fights.present.presenter import KeysPresenter, Presenter, Program  # noqa: E402
from fights.present.scenario import ScenarioPick, ScenarioProgram, Slots  # noqa: E402
from fights.present.start import screens as PS  # noqa: E402
from fights.present.world import loop as WL  # noqa: E402
from fights.present.world import screens as WS  # noqa: E402
from fights.present.world import text as WT  # noqa: E402
from fights.present.world.dm import DMMenu  # noqa: E402
from fights.present.world.screen import DMWorld, WorldScreen  # noqa: E402
from fights.present.world.trade import Trade  # noqa: E402
from present import Harness  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

IMAGES = Path(__file__).resolve().parent / "images"
SEED = 7
DANGER_RUNS = 8  # the danger overlay's playouts per rating in its shot (the game plays difficulty.RUNS)
FIGHT_SIZE = (160, 45)
EDITOR_SIZE = (200, 50)
TICK = 0.1  # the harness's clock moves this far at a time while a step waits
QUIET = 0.5  # seconds the page's DOM stays the same before the picture is taken
PAINT_TIMEOUT = 60_000  # milliseconds the first paint may take


# --------------------------------------------------------------------------- driving the harness


def settle(h: Harness) -> None:
    """Run the workers started and the timers due now, until neither is left (what a step leaves pending)."""
    for _ in range(10_000):
        ran = h.run_workers()
        if any(t.due <= h.now + 1e-9 for t in h.timers):
            h.advance(0)
            continue
        if not ran:
            return


def wait(h: Harness, cond: Callable[[], bool], what: str, timeout: float = 60) -> None:
    """Until `cond()` holds: the workers, then the clock a TICK at a time (`timeout`: of the harness's clock)."""
    deadline = h.now + timeout
    while True:
        settle(h)
        if cond():
            return
        if h.now >= deadline:
            msg = f"never reached: {what}"
            raise TimeoutError(msg)
        h.advance(TICK)


@dataclass
class Shot:
    """A recipe's run: the harness, and what the steps read (the presenter on top, the screen under the dialogs)."""

    h: Harness

    @property
    def top(self) -> Presenter:
        """The presenter on top (a dialog's, or the screen)."""
        return self.h.presenter

    @property
    def base(self) -> Presenter:
        """The presenter at the bottom of the stack (the fight, the editor, the world screen)."""
        return self.h.screens[0]


# --------------------------------------------------------------------------- steps


class Press:
    """Press keys, then let what they started run."""

    def __init__(self, *keys: str) -> None:
        """Set up the step: press `keys`, then settle."""
        self.keys = keys

    def run(self, s: Shot) -> None:
        """Press the keys, then settle."""
        s.h.press(*self.keys)
        settle(s.h)


@dataclass
class Wait:
    """Wait until `cond(shot)` holds."""

    cond: Callable
    what: str
    timeout: float = 60

    def run(self, s: Shot) -> None:
        """Wait until `cond(shot)` holds."""
        wait(s.h, lambda: self.cond(s), self.what, self.timeout)


@dataclass
class Do:
    """Call `fn(shot)`, then settle (`workers` False: don't run the workers it started yet)."""

    fn: Callable
    workers: bool = True

    def run(self, s: Shot) -> None:
        """Call `fn(shot)`, then settle."""
        self.fn(s)
        if self.workers:
            settle(s.h)


@dataclass
class Turns:
    """Play `n` of the user's turns, each as the AI would (i, then x); the AI-played fighters answer in between."""

    n: int

    def run(self, s: Shot) -> None:
        """Play the turns, waiting for the user's turn after each."""
        for _ in range(self.n):
            wait(s.h, lambda: users_turn(s), "the user's turn")
            before = fight_of(s).turn_no
            s.h.press("i")
            settle(s.h)
            s.h.press("x")
            wait(s.h, lambda before=before: users_turn(s) and fight_of(s).turn_no > before, "the user's next turn")


def fight_of(s: Shot) -> FightPresenter:
    """The fight presenter under the dialogs."""
    return s.base  # type: ignore[return-value]


def users_turn(s: Shot) -> bool:
    """A turn the user plays, with no AI pick or auto turn pending."""
    fight = fight_of(s)
    return (
        bool(fight.order)
        and fight.turn_no > 0
        and not fight.over
        and not fight.thinking
        and fight.auto_timer is None
        and fight.actor["name"] not in fight.auto
        and s.top is fight
    )


# --------------------------------------------------------------------------- programs


class One(Program):
    """A program of one presenter, under a title."""

    def __init__(self, presenter: Presenter, title: str, help_group: str | None = None) -> None:
        """The program of `presenter`."""
        self.presenter = presenter
        self.TITLE = title
        self.HELP_GROUP = help_group

    def first(self) -> Presenter:
        """The presenter."""
        return self.presenter


def by_name(name: str, folder: Path) -> str:
    """The path of the file of `folder` named `name` (files have uuid names: filenames.find_by_name())."""
    found = FN.find_by_name(name, folder)
    if found is None:
        msg = f"no file named {name!r} in {folder}"
        raise SystemExit(msg)
    return str(found)


def sheet(name: str) -> str:
    """The path of the sheet of fighters/ named `name`."""
    return by_name(name, R.FIGHTERS_PATH)


def fight_program(chars: list[dict], folder: Path, **kw: object) -> FightProgram:
    """A fight program on `chars` (the shots' seed, the dark tileset, no motion or callouts, blocked actions folded)."""
    kw = {"env": "", "delay": 0, "tiles": "dark", "motion": False, "callouts": False, "fold_blocked": True, **kw}
    return FightProgram(FS.FightSetup(chars=chars, seed=SEED, creature_dir=folder, **kw))  # type: ignore[arg-type]


FOGGY_ALLEY_FOG = {"density": 0.45}  # the ground-marks shot's fog over Night Alley


def foggy_alley(work: Path) -> Program:
    """Aida Grassi and Zoie Ross in Night Alley with fog over it (a copy of the map in the scratch folder)."""
    src = Path(by_name("Night Alley", R.MAPS_PATH))
    rec = json.loads(src.read_text(encoding="utf-8"))
    path = work / "foggy_alley.json"
    path.write_text(json.dumps({**rec, "fog": FOGGY_ALLEY_FOG}), encoding="utf-8")
    folder = work / "fight"
    session = R.open_fight(folder)
    chars = [session.join(R.load(sheet(s))) for s in ("Aida Grassi", "Zoie Ross")]
    return fight_program(chars, folder, map_path=str(path))


SHOT = "the manual's shot"  # why a_bloody_minute()'s acts are played whatever their legality


def a_bloody_minute(s: Shot) -> None:
    """Zoie bleeds across the alley, Aida lands a crit on her and lobs a firebomb past her (scripted dice).

    The fog's clock is stopped first, so the shot doesn't depend on how long the run took, and the turn's reach isn't
    shaded, so the marks under it show.
    """
    fight = fight_of(s)
    fight.board.fog_shown = lambda: False
    fight.board.shade_cells = set
    fight.part("map").fog_clock(on=False)
    session = fight.session
    aida, zoie = (next(c for c in fight.chars if c["name"] == n) for n in ("Aida Grassi", "Zoie Ross"))
    session.place(zoie, (4, 7))
    session.place(aida, (12, 7))
    session.set_status(zoie, {**zoie.status, "conditions": {**zoie.status["conditions"], "bleeding": [3]}})
    any_die = D.Scripted({}, otherwise=1)
    for who, to in ((zoie, (7, 7)), (zoie, (10, 7)), (aida, (11, 7))):
        session.act(R.Command(actor=who, action="wait", others=(), to=to), any_die, forced=SHOT)
    jab = R.Command(actor=aida, action="jab", target=zoie, others=())
    session.act(jab, D.Scripted({"attack": 10, "defense": 1}, otherwise=2), forced=SHOT)
    bottle = next(o for o in R.common_objects() if o["name"] == "molotov")
    session.set_status(aida, {**aida.status, "holding": dict(bottle)})
    lob = R.Command(actor=aida, action="lob_firebomb", aim=(16, 8), others=())
    session.act(lob, D.Scripted({"attack": 9}, otherwise=1), forced=SHOT)
    fight.board.refresh_map()


def scenario_fight(name: str, *stems: str) -> Callable[[Path], Program]:
    """The fight screen on a shipped scenario, its slots filled with these sheets (as the slot screen does)."""

    def build(work: Path) -> Program:
        sc = R.load_scenario(FS.find_scenario(name, R.SCENARIOS_PATH))
        folder = work / "fight"
        session = R.open_fight(folder)
        grid = R.load_map(sc["map_path"])
        chars, sides, lethal, auto, zones, env, map_path, intro, refs = FS.scenario_setup(
            session, sc, [sheet(s) for s in stems], folder, grid
        )
        return fight_program(
            chars,
            folder,
            env=env,
            sides=sides,
            lethal=lethal,
            attitudes=FS.scenario_attitudes(sc, chars),
            auto=auto,
            map_path=map_path,
            placement=False,
            zones=zones,
            intro=intro,
            scenario=sc["path"],
            scenario_name=sc["name"],
            objectives=OB.defaults(sc),
            waves=sc["waves"],
            scenario_state={"refs": refs},
        )

    return build


def free_fight(
    map_name: str | None, *stems: str, placement: bool = False, pick_map: bool = False, sides: dict | None = None
) -> Callable[[Path], Program]:
    """The fight screen on sheets from fighters/ (a free fight, nobody AI-played).

    `pick_map`: the map picker first; `sides`: name -> side for this fight (given to the fight by id).
    """

    def build(work: Path) -> Program:
        folder = work / "fight"
        session = R.open_fight(folder)
        chars = [session.join(R.load(sheet(s))) for s in stems]
        return fight_program(
            chars,
            folder,
            sides=None if sides is None else {R.fid(c): sides[c["name"]] for c in chars if c["name"] in sides},
            map_path=None if map_name is None else by_name(map_name, R.MAPS_PATH),
            placement=placement,
            maps=R.map_catalog(R.MAPS_PATH) if pick_map else None,
            maps_folder=str(R.MAPS_PATH) if pick_map else None,
        )

    return build


def bracket(work: Path) -> Program:
    """The Back Alley Cup's bracket after its first match (won by the first slot, a third of their HP left)."""
    state = T.TournamentState.start(
        work / "tournament", T.load_tournament(by_name("Back Alley Cup", R.TOURNAMENTS_PATH))
    )
    winner, loser = state.match(0, 0)["slots"]
    win_id, lose_id = state.find(winner), state.find(loser)  # the slots are names, the statuses are by id
    _, top = PT.fighter_hp(state, win_id)
    status = R.fresh_status(R.read_json(Path(state.sheet_for(win_id)), [])) | {"hp": top // 3}
    outcome = {"type": "last_side", "text": "Red win: red walks out of the pit"}
    state.record_result(0, 0, winner, outcome, {win_id: status, lose_id: {**status, "hp": -5}})
    return One(PT.Bracket(state, countdown=3600), PT.TITLE, "Bracket")  # no automatic start while it is shot


def bracket_round_robin(work: Path) -> Program:
    """The Roster Round Robin's bracket after its first matchday (each match won by its first slot)."""
    record = T.load_tournament(by_name("Roster Round Robin", R.TOURNAMENTS_PATH))
    state = T.TournamentState.start(work / "tournament", record, seed=7)
    for mi, m in enumerate(state.stages[0]["matches"]):
        state.record_result(0, mi, m["slots"][0], {"type": "last_side", "text": "Red win: red walks out"}, {})
    return One(PT.Bracket(state, countdown=3600), PT.TITLE, "Bracket")


def bracket_points(work: Path) -> Program:
    """The All-Rounder's bracket before its third round: the duels won by the first slots, the free for all as drawn."""
    record = T.load_tournament(by_name("All-Rounder", R.TOURNAMENTS_PATH))
    state = T.TournamentState.start(work / "tournament", record, seed=7)
    outcome = {"type": "last_side", "text": "Red win: red walks out"}
    for mi, m in enumerate(state.stages[0]["matches"]):
        state.record_result(0, mi, m["slots"][0], outcome, {})
    state.record_places(1, 0, state.match(1, 0)["slots"], outcome, {})
    return One(PT.Bracket(state, countdown=3600), PT.TITLE, "Bracket")


def campaign_screen(work: Path) -> Program:
    """Night Shift's campaign screen after its first step, won: Aida Grassi hurt, Zoie Ross joined."""
    record = C.load_campaign(by_name("Night Shift", R.CAMPAIGNS_PATH))
    picks = [C.entry({"sheet": sheet(n)}, paths.DATA) for n in ("Aida Grassi", "Pete Rammer")]
    state = C.CampaignState.start(work / "campaign", record, picks)
    state.open_step(state.living())
    end = {n: state.fresh(n) for n in state.current["fighters"]}
    aida = state.find("Aida Grassi")
    end[aida] = end[aida] | {"hp": 3, "knockdowns": 1}
    state.record_step({"side": "players", "result": "win", "text": "the dogs are done"}, end, {})
    return One(PC.Campaign(state, tiles="dark"), PC.TITLE, "Campaign")


def harbor(work: Path, *names: str) -> W.Chronicle:
    """A chronicle of Harbor County with these fighters (the shots' seed)."""
    world = W.load_world(by_name("Harbor County", R.WORLDS_PATH))
    picks = [C.entry({"sheet": sheet(n)}, paths.DATA) for n in names]
    return W.Chronicle.start(work / "chronicle", world, picks, seed=SEED)


def world_screen(work: Path) -> Program:
    """Harbor County's world screen: the party three weeks up the county, over the old bridge."""
    chron = harbor(work, "Aida Grassi", "Pete Rammer")
    for cell in ((6, 9), (9, 7), (10, 4)):
        if why := chron.do({"op": W.MOVE, "to": list(cell)}):
            raise SystemExit(why)
    return One(WorldScreen(chron, tiles="dark"), WT.TITLE)


def journal(work: Path) -> Program:
    """Harbor County with Night Shift under way: the back alley won (Zoie Ross joined), the park pending."""
    chron = harbor(work, "Aida Grassi", "Pete Rammer")
    arcs = {"night_shift": {"step": "alley", "since": 0, "history": [], "ending": None, "stalled": False}}
    at = {"map": "city", "cell": [4, 4]}
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"at": at, "arcs": arcs}, "notes": []})
    if why := chron.do({"op": W.ENTER, "entry": "alley_mouth", "fighters": chron.living()}):
        raise SystemExit(why)
    statuses = {n: chron.fresh(n) for n in chron.state["current"]["fighters"]}
    chron.record_place({"side": "players", "result": "win", "text": "the dogs are done"}, statuses, {})
    return One(WorldScreen(chron, tiles="dark"), WT.TITLE)


def dm_app(work: Path) -> Program:
    """Harbor County's DM app: the party in Harbor City, the danger ratings played short (a few runs each)."""
    chron = harbor(work, "Aida Grassi", "Pete Rammer")
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"at": {"map": "city", "cell": [6, 5]}}, "notes": []})

    def rate(job: dict, party: list, statuses: dict, **kw: object) -> dict | None:
        return DM.rate(job, party, statuses, runs=DANGER_RUNS, **kw)  # type: ignore[arg-type]

    return One(DMWorld(chron, tiles="dark", rater=rate), WT.DM_APP_TITLE, "DM")


def all_rated(s: Shot) -> bool:
    """Every danger job of the map rated."""
    world = s.base
    jobs, results = world.danger.get("jobs") or [], world.danger.get("results") or {}  # type: ignore[attr-defined]
    return bool(jobs) and all(
        "band" in (results.get(k) or {}) or "error" in (results.get(k) or {}) for k in range(len(jobs))
    )


def peace_place(work: Path) -> Program:
    """Harbor County's Lantern in peace: Aida Grassi and Zoie Ross walked in (the party put at the Lantern's door)."""
    chron = harbor(work, "Aida Grassi", "Zoie Ross")
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"at": {"map": "city", "cell": [9, 1]}}, "notes": []})
    if why := chron.do(WL.enter_command(chron, "lantern_door", ("peace",))):
        raise SystemExit(why)
    args = argparse.Namespace(
        env="", seed=SEED, no_log=False, delay=0, auto_place=True, tiles="dark", motion="off", callouts="off"
    )
    return One(WL.place_fight(chron, args), WT.TITLE)


def a_bloody_wall(s: Shot) -> None:
    """On the Dive Bar: Aida crits Zoie (down at 1 HP) under the north wall, then lobs a firebomb by the wall.

    Scripted dice, played whatever their legality (the manual's shot); the gore flag is the recipe's `gore`.
    """
    fight = fight_of(s)
    session = fight.session
    aida, zoie = (next(c for c in fight.chars if c["name"] == n) for n in ("Aida Grassi", "Zoie Ross"))
    session.place(zoie, (10, 1))
    session.place(aida, (11, 2))
    session.set_status(zoie, {**zoie.status, "hp": 1})
    jab = R.Command(actor=aida, action="jab", target=zoie, others=())
    session.act(jab, D.Scripted({"attack": 10, "defense": 1}, otherwise=4), forced=SHOT)
    bottle = next(o for o in R.common_objects() if o["name"] == "molotov")
    session.set_status(aida, {**aida.status, "holding": dict(bottle)})
    lob = R.Command(actor=aida, action="lob_firebomb", aim=(7, 1), others=())
    session.act(lob, D.Scripted({"attack": 9}, otherwise=1), forced=SHOT)
    fight.board.refresh_map()


def a_torn_dress(s: Shot) -> None:
    """On the Dive Bar: Daisy and Marie-Claire side by side after a few hard hits (their rips written as hits do)."""
    fight = fight_of(s)
    session = fight.session
    hits = {
        "Daisy Murray": ((9, 4), [("slashing", 6, "the belly"), ("slashing", 5, "the arm"), ("blunt", 4, "the jaw")]),
        "Marie-Claire Girardot": (
            (11, 4),
            [
                ("slashing", 9, "the thigh"),
                ("fire", 5, "the arm"),
                ("slashing", 7, "the knee"),
                ("blunt", 4, "the eye"),
            ],
        ),
    }
    for c in list(fight.chars):
        if c["name"] in hits:
            cell, taken = hits[c["name"]]
            session.place(c, cell)
            status = {**c.status}
            for kind, hp, spot in taken:
                RIPS.rip(status, [(kind, hp)], R.fid(c), spot=spot)
            session.set_status(c, status)
    fight.board.refresh_map()


def walk_to_the_bar(s: Shot) -> None:
    """In peace: Aida Grassi walks up to the barman, Zoie Ross to a booth."""
    fight = fight_of(s)
    fight.select_party(fight.by_name("Zoie Ross")["_id"])
    fight.walk((6, 3))
    fight.select_party(fight.by_name("Aida Grassi")["_id"])
    fight.walk((12, 3))


def start_menu(work: Path) -> Program:
    """The start menu over a logs folder built for the shot: a tournament, a scenario fight and a free fight."""
    logs = work / "logs"
    T.TournamentState.start(
        logs / "2026-10-27_095200_tournament",
        T.load_tournament(by_name("Back Alley Cup", R.TOURNAMENTS_PATH)),
        seed=SEED,
    )
    saved = {
        "2026-10-26_213000": {
            "sheets": [sheet("Aida Grassi"), sheet("Zoie Ross")],
            "scenario": by_name("Dogs in the Alley", R.SCENARIOS_PATH),
            "scenario_name": "Dogs in the Alley",
            "map": by_name("Night Alley", R.MAPS_PATH),
            "round": 4,
        },
        "2026-10-25_183000": {
            "sheets": [sheet("Pete Rammer"), sheet("Lola Corredor")],
            "map": by_name("The Bar", R.MAPS_PATH),
            "round": 7,
        },
    }
    for stamp, settings in saved.items():
        (logs / stamp).mkdir(parents=True)
        (logs / stamp / FF.SETTINGS).write_text(json.dumps(settings), encoding="utf-8")
    return PS.StartMenu(logs=logs, fighters=R.FIGHTERS_PATH, scenarios=R.SCENARIOS_PATH, tournaments=R.TOURNAMENTS_PATH)


def scenario_picker(_work: Path) -> Program:
    """The scenario picker on the shipped scenarios (fight with no sheets: New scenario)."""
    return ScenarioProgram(
        FF.scenario_entries(R.SCENARIOS_PATH), FF.sheet_options(R.FIGHTERS_PATH), folder=R.SCENARIOS_PATH,
        tileset="dark",
    )  # fmt: skip


def tiles_folder() -> Path:
    """The active tilesets folder (read at call time: settings.activate() sets it)."""
    from fights.engine import tilesets  # noqa: PLC0415  its constant as settings.activate() left it

    return tilesets.TILES_PATH


def editor_args(**folders: Path) -> argparse.Namespace:
    """The editor's command line on the setting's folders (these replaced), mirror off."""
    args = argparse.Namespace(
        common=R.COMMON_PATH,
        creatures=R.COMMON_CREATURES_PATH,
        fighters=R.FIGHTERS_PATH,
        objects=R.COMMON_OBJECTS_PATH,
        no_mirror=True,
        mirror=None,
        maps=R.MAPS_PATH,
        scenarios=R.SCENARIOS_PATH,
        tilesets=tiles_folder(),
        tournaments=R.TOURNAMENTS_PATH,
        campaigns=R.CAMPAIGNS_PATH,
        worlds=R.WORLDS_PATH,
        open=None,
    )
    for k, v in folders.items():
        setattr(args, k, v)
    return args


def editor(_work: Path) -> Program:
    """The editor on the setting's own folders, mirror off. Nothing is saved: no recipe presses ctrl+s."""
    SCF.ScenarioArea.AUTO = False  # a scenario's difficulty panel only where a recipe shows it (its runs take minutes)
    return EditorProgram(E.web_model(editor_args()))


def editor_rating(work: Path) -> Program:
    """The editor, its scenario form rating the open scenario (the difficulty panel's shot)."""
    program = editor(work)
    SCF.ScenarioArea.AUTO = True
    return program


def rate_for(names: str) -> Callable[[Shot], None]:
    """Type `names` in the scenario form's "rate for" field."""
    return lambda s: s.h.set_field("scn-ratefor", names)


def rated_for_party(s: Shot) -> bool:
    """The scenario panel shows both the level and the whole difficulty for the party typed."""
    shown = s.base.scenario_area.rating  # type: ignore[attr-defined]
    d = shown.get("difficulty")
    return bool(shown.get("level")) and d is not None and d.get("runs") == DF.RUNS


def show_difficulty(s: Shot) -> None:
    """Scroll the figures pane down to the scenario's difficulty (its last lines)."""
    lines = s.base.stats.plain.splitlines()  # type: ignore[attr-defined]
    first = next(i for i, line in enumerate(lines) if line.startswith("Difficulty"))
    s.base.ctx.scroll_to("stats", lines=(first, len(lines) - first))


def editor_folders(work: Path) -> Program:
    """The editor on a copy of the data with folders.

    Three fighters in fighters/act_one/ (one of them in act_one/extras/), two maps in maps/city/; the scenarios and
    tournaments follow the moved files by their uuid names. Mirror off, nothing saved.
    """
    data = work / "data"
    for sub, folder in (
        ("fighters", R.FIGHTERS_PATH),
        ("maps", R.MAPS_PATH),
        ("scenarios", R.SCENARIOS_PATH),
        ("tournaments", R.TOURNAMENTS_PATH),
        ("tiles", tiles_folder()),
    ):
        for f in R.data_files(folder):  # the setting's merged view, laid out as in its folders
            layer = next(x for x in SET.layers_of(folder).folders if f.is_relative_to(x))
            (data / sub / f.relative_to(layer)).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, data / sub / f.relative_to(layer))
    for name, folder in (("Aida Grassi", "act_one"), ("Zoie Ross", "act_one"), ("Lola Corredor", "act_one/extras")):
        moved_into(Path(by_name(name, data / "fighters")), data / "fighters" / folder)
    for name in ("Night Alley", "The Bar"):
        moved_into(Path(by_name(name, data / "maps")), data / "maps" / "city")
    SCF.ScenarioArea.AUTO = False
    args = editor_args(
        fighters=data / "fighters",
        maps=data / "maps",
        scenarios=data / "scenarios",
        tournaments=data / "tournaments",
        tilesets=data / "tiles",
    )
    return EditorProgram(E.web_model(args))


def moved_into(path: Path, folder: Path) -> None:
    """Move a file into `folder` (made first), its name kept."""
    folder.mkdir(parents=True, exist_ok=True)
    path.replace(folder / path.name)


def mark_fighters(*names: str) -> Callable[[Shot], None]:
    """Fold the common actions, open the Fighters' folders, mark these fighters (as m does)."""

    def fn(s: Shot) -> None:
        ed = s.base
        tree_open = ed.expanded["tree"]  # type: ignore[attr-defined]
        tree_open.discard("group:common")
        tree_open.add("group:sheet")
        tree_open.update(f"folder:fighter:{rel}" for rel in ed.folders.dirs["fighter"])  # type: ignore[attr-defined]
        for name in names:
            ed.folders.marks.append(next(x for x in ed.model.sheet_owners() if x.label == name))  # type: ignore[attr-defined]

    return fn


def cursor_on(kind: str, rel: str) -> Callable[[Shot], None]:
    """The tree's cursor on folder `rel` of `kind` (New goes into it)."""

    def fn(s: Shot) -> None:
        s.base.cursors["tree"] = f"folder:{kind}:{rel}"  # type: ignore[attr-defined]
        s.base.folders.highlight_folder(kind, rel)  # type: ignore[attr-defined]

    return fn


# --------------------------------------------------------------------------- step helpers


def highlight(cid: str, match: Callable[[str], bool]) -> Callable[[Shot], None]:
    """Highlight the first option of list `cid` on the presenter on top for which `match(label)`."""

    def fn(s: Shot) -> None:
        oid = next(i for i, label in zip(s.h.option_ids(cid), s.h.options(cid), strict=True) if match(label))
        s.h.highlight(cid, oid)

    return fn


def fill_slots(*stems: str) -> Callable[[Shot], None]:
    """Fill the slot screen's slots with these sheets, in order."""

    def fn(s: Shot) -> None:
        for i, stem in enumerate(stems):
            s.h.pick(f"slot{i}", str(Path(sheet(stem)).resolve()))

    return fn


def node_data(ed: Presenter, nid: str) -> dict:
    """A tree node's record: {"owner": o, "action": a}, {"map": doc}, ... (the presenter's `refs`)."""
    ref = ed.refs.get(nid)  # type: ignore[attr-defined]
    if not ref:
        return {}
    kind = ref[0]
    if kind == "action":
        return {"owner": ref[1], "action": ref[2]}
    if kind == "category":
        return {"owner": ref[1], "category": ref[2]}
    if kind == "owner":
        return {"owner": ref[1]}
    if kind == "folder":
        return {"folder": (ref[1], ref[2])}
    return {kind: ref[1]} if len(ref) > 1 else {}


def open_node(test: Callable[[dict], bool]) -> Callable[[Shot], None]:
    """Move the editor tree's cursor to the first node whose record passes `test` (as the arrows do), opening it."""

    def fn(s: Shot) -> None:
        ed = s.base
        ed.focused = "tree"
        ed.view()  # the tree's nodes and their records (`refs`), as they are now
        nid = next((n for n in ed.refs if test(node_data(ed, n))), None)  # type: ignore[attr-defined]
        if nid is None:
            msg = "no such node in the editor's tree"
            raise LookupError(msg)
        s.h.tree_to("tree", nid)

    return fn


def action_node(aid: str, scope: str = "common") -> Callable[[dict], bool]:
    """A tree test: the action `aid` of `scope` (common by default)."""
    return lambda d: d.get("action") is not None and d["action"].get("id") == aid and d["owner"].scope == scope


def owner_node(label: str) -> Callable[[dict], bool]:
    """A tree test: the sheet or creature labelled `label`."""
    return lambda d: (
        d.get("owner") is not None
        and "category" not in d
        and d.get("action") is None
        and d["owner"].scope != "common"
        and d["owner"].label == label
    )


def doc_node(kind: str, name: str) -> Callable[[dict], bool]:
    """A tree test: the map, scenario, tournament or campaign named `name`."""
    return lambda d: d.get(kind) is not None and d[kind].data.get("name") == name


def named_node(kind: str, name: str) -> Callable[[dict], bool]:
    """A tree test: the object or tileset named `name`."""
    return lambda d: d.get(kind) is not None and d[kind].name == name


def legend_more(glyph: str) -> Callable[[Shot], None]:
    """Highlight `glyph` in the open map's palette and press the legend panel's more… (its effects and light)."""

    def fn(s: Shot) -> None:
        s.h.highlight("palette", glyph)
        settle(s.h)
        s.h.presenter.handle(PEV.Pressed("lg-more"))

    return fn


def cursor_east(s: Shot) -> None:
    """Put the focused map's cursor on the reachable cell farthest east (the actor's row first)."""
    state = fight_of(s).maps["map"]
    y0 = R.st(fight_of(s).actor)["position"][1]
    state.cursor = max(state.shade, key=lambda c: (c[0], -abs(c[1] - y0)))


def next_to_the_target(s: Shot) -> None:
    """The destination on the free cell next to the selected target nearest the actor (none when next already)."""
    fight = fight_of(s)
    t = fight.selected_target()
    tp, here = R.position(t), R.position(fight.actor)
    if R.cell_dist(here, tp) > 1:
        cells = [d for d in fight.board.shade_cells_for_dest() if R.cell_dist(d, tp) == 1]
        fight.board.map_pick(min(cells, key=lambda d: (R.cell_dist(d, here), d[1], d[0])))


def then_cursor(s: Shot) -> None:
    """Put the focused map's cursor on the second-destination cell farthest from the action cell."""
    fight = fight_of(s)
    state = fight.maps["map"]
    home = fight.board.action_cell(fight.selected_action())
    state.cursor = max(state.shade, key=lambda c: (R.cell_dist(c, home), -c[1], -c[0]))


def select_entry(kind: str, i: int) -> Callable[[Shot], None]:
    """Highlight entry `i` of `kind` in the open scenario's entry list."""
    return lambda s: s.h.highlight("entries", f"{kind}:{i}")


def world_open(s: Shot) -> None:
    """Harbor County's world form."""
    ed = s.base
    ed.world_area.open(next(d for d in ed.model.worlds if d.name == "Harbor County"))  # type: ignore[attr-defined]


def world_on_city(s: Shot) -> None:
    """Harbor County's world form on its city map, The Lantern's door selected and the placer in view at the top."""
    area = s.base.world_area  # type: ignore[attr-defined]
    area.show_map(1, ("entry", "lantern_door"))
    area.placer.cursor = (9, 1)
    s.base.focused = "wd-placer"
    s.base.ctx.scroll_to("wd-placer", top=True)


def mode_is(mode: str, name: str) -> Callable[[Shot], bool]:
    """The editor's open record: `mode` (map, scenario, ...) and its name."""

    def ok(s: Shot) -> bool:
        m = s.base.model  # type: ignore[attr-defined]
        if m.mode != mode:
            return False
        doc = getattr(m, mode, None)
        data = getattr(doc, "data", None)
        return (data.get("name") if isinstance(data, dict) else getattr(doc, "name", None)) == name

    return ok


# --------------------------------------------------------------------------- recipes


@dataclass
class Recipe:
    """A shot: its name, what it shows, the program it builds, the size in cells, the steps."""

    name: str
    what: str  # what the shot shows (--list)
    app: Callable  # builds the program in a scratch folder
    size: tuple = FIGHT_SIZE
    steps: list = field(default_factory=list)
    keys: tuple = ()  # pressed on the page before the shot (Playwright's names): its zoom, its switches (`M`, `>`)
    gpu: bool = False  # shot in a Chromium launched with the GPU (GPU_ARGS): the 3D view needs WebGL2
    gore: bool = False  # shot with the gore flag on (gore_flag()), whatever the data root's settings.json says


DOGS = scenario_fight("Dogs in the Alley", "Aida Grassi", "Zoie Ross")
BAR_FOUR = ("Aida Grassi", "Zoie Ross", "Pete Rammer", "Lola Corredor")
TWO_SIDES = {"Aida Grassi": "red", "Zoie Ross": "red", "Pete Rammer": "blue", "Lola Corredor": "blue"}

RECIPES = [
    Recipe(
        "start-menu", "fight with nothing to play: the start menu's home, its title over New and Resume", start_menu
    ),
    Recipe(
        "start-resume",
        "the start menu's Resume list, a saved scenario fight highlighted",
        start_menu,
        steps=[
            Press("r"),
            Wait(lambda s: isinstance(s.top, PS.Menu), "the Resume list"),
            Do(highlight("menu", lambda t: t.startswith("Dogs in the Alley"))),
        ],
    ),
    Recipe(
        "scenario-picker",
        "the start menu's New scenario: the scenario picker, Wolves in the Park highlighted",
        scenario_picker,
        steps=[
            Wait(lambda s: isinstance(s.top, ScenarioPick), "the scenario picker"),
            Do(highlight("scnlist", lambda t: t.startswith("Wolves in the Park"))),
        ],
    ),
    Recipe(
        "slot-screen",
        "the slot screen of Wolves in the Park, two of its three slots filled",
        scenario_picker,
        steps=[
            Do(highlight("scnlist", lambda t: t.startswith("Wolves in the Park"))),
            Press("enter"),
            Wait(lambda s: isinstance(s.top, Slots), "the slot screen"),
            Do(fill_slots("Aida Grassi", "Zoie Ross")),
        ],
    ),
    Recipe(
        "map-picker",
        "the map picker of a free fight, the warehouse highlighted",
        free_fight(None, "Aida Grassi", "Zoie Ross", pick_map=True),
        steps=[
            Wait(lambda s: isinstance(s.top, FD.MapPick), "the map picker"),
            Do(highlight("picklist", lambda t: t.startswith("Warehouse"))),
        ],
    ),
    Recipe(
        "placement",
        "the placement screen on the bar: the first fighter placed, the second on the cursor",
        free_fight("The Bar", *BAR_FOUR, placement=True),
        steps=[
            Wait(lambda s: isinstance(s.top, FD.Placement), "the placement screen"),
            Press("enter"),
            Press("left", "left", "up"),
        ],
    ),
    Recipe("fight", "the fight screen at 160x45 in Dogs in the Alley, a few turns in", DOGS, steps=[Turns(6)]),
    Recipe(
        "move-preview",
        "a destination picked on the focused map: the reachable cells shaded, the path marked",
        DOGS,
        steps=[Turns(1), Press("m"), Do(cursor_east), Press("enter")],
    ),
    Recipe(
        "then-preview",
        "W after a jab: the second destination's cells shaded, its way marked in green",
        DOGS,
        steps=[
            Turns(1),
            Do(next_to_the_target),
            Do(lambda s: s.h.highlight("actions", "jab")),
            Press("W"),
            Do(then_cursor),
            Press("enter"),
            Press("W"),
        ],
    ),
    Recipe(
        "ai-suggestion",
        "i: the AI's pick selected and its top four moves in the details",
        DOGS,
        steps=[Turns(2), Press("i")],
    ),
    Recipe(
        "big-map",
        "m, z: the expanded map of the warehouse with its log strip of narrator lines",
        free_fight("Warehouse", *BAR_FOUR, sides=TWO_SIDES),
        steps=[Turns(6)],
        keys=("m", "z"),
    ),
    Recipe(
        "levels",
        "a map with levels: ctrl+. shows the mezzanine, the bar floor seen through the railing gap",
        scenario_fight("Up on the Mezzanine", "Aida Grassi", "Zoie Ross"),
        steps=[Turns(1)],
        keys=("m", "Control+."),
    ),
    Recipe(
        "map-3d-levels",
        "the same in 3D: the mezzanine on its slab, the bar floor a storey under it through the gap",
        scenario_fight("Up on the Mezzanine", "Aida Grassi", "Zoie Ross"),
        steps=[Turns(1)],
        keys=("m", "Control+."),
        gpu=True,
    ),
    Recipe(
        "threat-overlay",
        "ctrl+k o: the threat overlay on the bar",
        free_fight("The Bar", *BAR_FOUR, sides=TWO_SIDES),
        steps=[Wait(users_turn, "the first turn"), Press("ctrl+k", "o")],
    ),
    Recipe(
        "map-3d",
        "the Dive Bar in 3D (a Chromium that draws WebGL2: launched with the GPU)",
        free_fight("Dive Bar", *BAR_FOUR, sides=TWO_SIDES),
        steps=[Wait(users_turn, "the first turn")],
        gpu=True,
    ),
    Recipe(
        "map-3d-stains",
        "the Dive Bar in 3D after a crit under its north wall and a firebomb by it: blood and char on it, gore on",
        free_fight("Dive Bar", *BAR_FOUR, sides=TWO_SIDES),
        steps=[Wait(users_turn, "the first turn"), Do(a_bloody_wall)],
        keys=("m", "z", *("Control+Equal",) * 3),
        gpu=True,
        gore=True,
    ),
    Recipe(
        "map-3d-torn",
        "Daisy Murray and Marie-Claire Girardot in 3D after a few hard hits: torn clothes, a shoe off, gore on",
        free_fight("Dive Bar", "Daisy Murray", "Marie-Claire Girardot"),
        steps=[Wait(users_turn, "the first turn"), Do(a_torn_dress)],
        keys=("m", "z", *("Control+Equal",) * 5),
        gpu=True,
        gore=True,
    ),
    Recipe(
        "ground-marks",
        "blood, a crit's spray and a firebomb's scorch on Night Alley, under fog",
        foggy_alley,
        steps=[Wait(users_turn, "the first turn"), Do(a_bloody_minute)],
        keys=("m", "z"),
    ),
    Recipe(
        "keys",
        "?: the keys screen",
        DOGS,
        steps=[
            Wait(users_turn, "the first turn"),
            Press("question_mark"),
            Wait(lambda s: isinstance(s.top, KeysPresenter), "the keys screen"),
        ],
    ),
    Recipe(
        "editor-action",
        "the editor on the common haymaker, with its balance figures",
        editor,
        EDITOR_SIZE,
        steps=[
            Do(open_node(action_node("haymaker"))),
            Wait(lambda s: (s.base.model.action or {}).get("id") == "haymaker", "the haymaker"),
        ],
    ),
    Recipe(
        "editor-strength",
        "the editor on Pete Rammer's sheet, with the strength panel",
        editor,
        EDITOR_SIZE,
        steps=[
            Do(open_node(owner_node("Pete Rammer"))),
            Wait(lambda s: s.base.model.mode == "sheet" and s.base.model.char.get("name") == "Pete Rammer", "Pete"),
            Wait(lambda s: "roster" in (s.base.model.last_rating or {}), "Pete's rating and roster line", 900),
        ],
    ),
    Recipe(
        "map-painter",
        "the editor's map painter on Night Alley",
        editor,
        EDITOR_SIZE,
        steps=[Do(open_node(doc_node("map", "Night Alley"))), Wait(mode_is("map", "Night Alley"), "the alley's map")],
    ),
    Recipe(
        "map-levels",
        "the editor's map painter on the Mezzanine Bar's mezzanine: the level bar, the bar floor faint through the gap",
        editor,
        EDITOR_SIZE,
        steps=[
            Do(open_node(doc_node("map", "Mezzanine Bar"))),
            Wait(mode_is("map", "Mezzanine Bar"), "the bar's map"),
            Do(lambda s: s.base.map_area.select_level(1)),
            Wait(lambda s: s.base.map_area.painter.level == 1, "the mezzanine"),
        ],
    ),
    Recipe(
        "scenario-placer",
        "the editor's scenario placer on Dogs in the Alley, a slot selected",
        editor,
        EDITOR_SIZE,
        steps=[
            Do(open_node(doc_node("scenario", "Dogs in the Alley"))),
            Wait(mode_is("scenario", "Dogs in the Alley"), "the scenario"),
            Do(select_entry("slots", 0)),
            Wait(lambda s: s.base.scenario_area.entry == ("slots", 0), "the first slot"),
        ],
    ),
    Recipe(
        "editor-object",
        "the editor's object form on the katana",
        editor,
        EDITOR_SIZE,
        steps=[
            Do(open_node(named_node("object", "katana"))),
            Wait(lambda s: s.base.model.mode == "object" and s.base.model.object.name == "katana", "the katana"),
        ],
    ),
    Recipe(
        "legend-effects",
        "the legend dialog of the bar's pressure plate: its trap effect and spent name",
        editor,
        EDITOR_SIZE,
        steps=[
            Do(open_node(doc_node("map", "The Bar"))),
            Wait(mode_is("map", "The Bar"), "the bar's map"),
            Do(legend_more("p")),
            Wait(lambda s: isinstance(s.top, LegendDetail), "the legend dialog"),
        ],
    ),
    Recipe(
        "scenario-objectives",
        "Wolves in the Park in the scenario form, its survive objective selected",
        editor,
        EDITOR_SIZE,
        steps=[
            Do(open_node(doc_node("scenario", "Wolves in the Park"))),
            Wait(mode_is("scenario", "Wolves in the Park"), "the scenario"),
            Do(select_entry("objectives", 0)),
            Wait(lambda s: s.base.scenario_area.entry == ("objectives", 0), "the first objective"),
        ],
    ),
    Recipe(
        "scenario-difficulty",
        "Dogs in the Alley in the scenario form, rated for Aida Grassi and Zoie Ross: its level and difficulty",
        editor_rating,
        EDITOR_SIZE,
        steps=[
            Do(open_node(doc_node("scenario", "Dogs in the Alley")), workers=False),  # its level is rated for minutes
            Do(rate_for("Aida Grassi, Zoie Ross"), workers=False),
            Wait(rated_for_party, "the level and the difficulty", timeout=1800),
            Do(show_difficulty),
        ],
    ),
    Recipe(
        "tileset-editor",
        "the editor's tileset form on dark, the wooden table selected",
        editor,
        EDITOR_SIZE,
        steps=[
            Do(open_node(named_node("tileset", "dark"))),
            Wait(lambda s: s.base.model.mode == "tileset" and s.base.model.tileset_doc.name == "dark", "dark"),
            Do(lambda s: s.h.highlight("ts-tiles", "wood_table")),
            Wait(lambda s: s.base.model.tile_sel == "wood_table", "the wooden table"),
        ],
    ),
    Recipe("bracket", "the Back Alley Cup's bracket screen after its first match", bracket),
    Recipe(
        "bracket-round-robin", "the Roster Round Robin's table and matchday 2 after matchday 1", bracket_round_robin
    ),
    Recipe("bracket-points", "the All-Rounder's points table and its agility round after two rounds", bracket_points),
    Recipe(
        "editor-tournament-mixed",
        "the editor's tournament form on the All-Rounder, a type and a team size in its rounds",
        editor,
        EDITOR_SIZE,
        steps=[
            Do(open_node(doc_node("tournament", "All-Rounder"))),
            Wait(mode_is("tournament", "All-Rounder"), "the mixed tournament"),
        ],
    ),
    Recipe(
        "editor-tournament",
        "the editor's tournament form on the Back Alley Cup",
        editor,
        EDITOR_SIZE,
        steps=[
            Do(open_node(doc_node("tournament", "Back Alley Cup"))),
            Wait(mode_is("tournament", "Back Alley Cup"), "the cup"),
        ],
    ),
    Recipe("campaign-screen", "Night Shift's campaign screen after its first step, won", campaign_screen),
    Recipe(
        "editor-campaign",
        "the editor's campaign form on Night Shift, its park step shown",
        editor,
        EDITOR_SIZE,
        steps=[
            Do(open_node(doc_node("campaign", "Night Shift"))),
            Wait(mode_is("campaign", "Night Shift"), "the campaign"),
            Do(lambda s: s.h.pick("cp-step", "1")),  # the step choice
            Wait(lambda s: s.base.campaign_area.at == 1, "the park step"),
        ],
    ),
    Recipe(
        "editor-world",
        "the editor's world form on Harbor County's city map, The Lantern selected on the world placer",
        editor,
        EDITOR_SIZE,
        steps=[
            Do(world_open),
            Wait(lambda s: s.base.model.mode == "world", "Harbor County"),
            Do(world_on_city),
            Wait(lambda s: s.base.world_area.selection == ("entry", "lantern_door"), "The Lantern selected"),
        ],
    ),
    Recipe("world-screen", "Harbor County's world screen after three moves", world_screen),
    Recipe(
        "dm-menu",
        "the DM app on Harbor City with its DM menu open",
        dm_app,
        steps=[Press("M"), Wait(lambda s: isinstance(s.top, DMMenu), "the DM menu")],
    ),
    Recipe(
        "danger-overlay",
        "the DM app's danger overlay on Harbor City, every place and table rated for the party",
        dm_app,
        steps=[Press("ctrl+k", "o"), Wait(all_rated, "the danger ratings", timeout=600)],
    ),
    Recipe(
        "journal",
        "the journal on Harbor County's world screen: Night Shift with the alley won and the park pending",
        journal,
        steps=[Press("j"), Wait(lambda s: isinstance(s.top, WS.Journal), "the journal")],
    ),
    Recipe(
        "peace",
        "a peaceful place: Harbor County's Lantern in peace, Aida Grassi at the bar by the barman",
        peace_place,
        steps=[Do(walk_to_the_bar), Wait(lambda s: fight_of(s).in_peace, "the peace state")],
    ),
    Recipe(
        "trade",
        "the trade panel at the Lantern's bar: Aida Grassi buying a hip flask from the barman",
        peace_place,
        steps=[
            Do(walk_to_the_bar),
            Wait(lambda s: fight_of(s).in_peace, "the peace state"),
            Press("B"),
            Wait(lambda s: isinstance(s.top, Trade), "the trade panel"),
            Press("b", "left"),
        ],
    ),
    Recipe(
        "editor-folders",
        "the editor's tree with folders: fighters in act_one (two marked to move), maps in city",
        editor_folders,
        EDITOR_SIZE,
        steps=[
            Do(open_node(lambda d: d.get("folder") == ("map", "city"))),
            Do(mark_fighters("Aida Grassi", "Zoie Ross")),
            Do(cursor_on("fighter", "act_one")),
            Wait(lambda s: s.base.folders.folder_at == ("fighter", "act_one"), "the cursor on act_one"),
        ],
    ),
]
BY_NAME = {r.name: r for r in RECIPES}


# --------------------------------------------------------------------------- the browser


class Blank(Presenter):
    """A presenter showing nothing: the web session's first, replaced by the harness's stack."""

    def view(self) -> K.Root:
        """Nothing."""
        return K.Root()


def session_of(h: Harness) -> object:
    """A web host session holding the harness's stack (the presenters as the steps left them)."""
    from fights.web import host as H  # noqa: PLC0415  the web host only to shoot

    stack = h.screens
    program = h.program

    class Held(Program):
        """The program's title and keys; the stack given."""

        TITLE = program.TITLE
        SUB_TITLE = program.SUB_TITLE
        HELP_GROUP = program.HELP_GROUP
        BINDINGS = program.BINDINGS

        def first(self) -> Presenter:
            return Blank()  # the session mounts its first presenter: never one of the stack's, started already

    s = H.Session(Held(), h.size)
    s.stack.clear()
    for p in stack:
        p.attach(H.WebContext(s, p))
        if callable(getattr(p, "touch", None)):
            p.touch()
        s.stack.append(H.Frame(p))
    s.shot_scrolls = list(h.scrolled)  # what the steps scrolled into view: done in the page once it is drawn
    return s


def settled(page: object) -> None:
    """Until the page's DOM has stayed the same for QUIET seconds (the sizes it reported answered, the fonts in)."""
    page.evaluate("document.fonts.ready.then(() => true)")  # type: ignore[attr-defined]
    read = "document.body.innerHTML.length + ':' + document.body.innerHTML.slice(-4000)"
    frame = "new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))"
    deadline = time.monotonic() + 30
    last, since = page.evaluate(read), time.monotonic()  # type: ignore[attr-defined]
    while time.monotonic() - since < QUIET and time.monotonic() < deadline:
        page.evaluate(frame)  # type: ignore[attr-defined]
        now = page.evaluate(read)  # type: ignore[attr-defined]
        if now != last:
            last, since = now, time.monotonic()


SCROLL = """([cid, top, lines]) => {
  const el = document.querySelector(`[data-id="${cid}"]`);
  if (!el) return;
  let pane = el.parentElement;
  while (pane && pane.scrollHeight <= pane.clientHeight) pane = pane.parentElement;
  if (!pane) return;
  const line = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--line'));
  const at = el.getBoundingClientRect().top - pane.getBoundingClientRect().top;
  if (lines) pane.scrollTop += at + lines[0] * line - Math.max(0, pane.clientHeight - lines[1] * line);
  else if (top) pane.scrollTop += at;
  else el.scrollIntoView({block: 'nearest'});
}"""  # a scroll the steps asked for (ctx.scroll_to()): the client's own came before the page was drawn


ANGLE = "metal" if sys.platform == "darwin" else "d3d11"  # what draws WebGL2: Metal on a Mac, Direct3D on Windows
GPU_ARGS = [f"--use-angle={ANGLE}", "--enable-gpu", "--ignore-gpu-blocklist"]  # Chromium on the GPU
MODE_3D = "document.querySelector('canvas.map3d')?.dataset.mode"


class Camera:
    """Chromium and a server, started once for a run: `shoot(session, size, path)` writes the picture of a session."""

    def __init__(self, browser: object = None, *, gpu: bool = False) -> None:
        """Start the server, Playwright and Chromium (SystemExit when it's missing), or use `browser`.

        `gpu`: Chromium launched with GPU_ARGS (falling back to the usual launch), for the 3D view's shots.
        """
        from fights.web import server as SV  # noqa: PLC0415  the web server only to shoot
        from web_browser import serving  # noqa: PLC0415

        camera = self
        self.session: object = None  # the session the next page opens on

        class Given(SV.Server):
            def new_session(self, _size: tuple[int, int]) -> object:
                camera.session.hub = self.watch  # type: ignore[attr-defined]
                return camera.session

        self.stack = contextlib.ExitStack()
        self.cell: tuple[float, float] | None = None
        self.url = self.stack.enter_context(serving(Given(lambda: None).app()))  # type: ignore[arg-type]
        self.browser = browser
        if browser is not None:
            return
        from playwright.sync_api import sync_playwright  # noqa: PLC0415

        from web_browser import launch  # noqa: PLC0415

        p = self.stack.enter_context(sync_playwright())
        self.browser, why = None, ""
        if gpu:
            with contextlib.suppress(Exception):
                self.browser = p.chromium.launch(channel="chromium", args=GPU_ARGS)
        if self.browser is None:
            self.browser, why = launch(p)
        if self.browser is None:
            self.stack.close()
            raise SystemExit(why)
        self.stack.callback(self.browser.close)  # type: ignore[attr-defined]

    def close(self) -> None:
        """Stop the Chromium it started, Playwright and the server (a browser given is left open)."""
        self.stack.close()

    def page(self, query: str, **kw: object) -> object:
        """A page on the session given, painted once."""
        page = self.browser.new_page(**kw)  # type: ignore[attr-defined]
        page.goto(self.url + query)
        page.wait_for_function("window.__fights && window.__fights.firstPaint !== null", timeout=PAINT_TIMEOUT)
        return page

    @staticmethod
    def closed(page: object) -> None:
        """Close a page, its socket closed first (navigated away), so the server never shuts down on a closing one."""
        page.goto("about:blank")  # type: ignore[attr-defined]
        page.close()  # type: ignore[attr-defined]

    def shoot(self, session: object, size: tuple[int, int], path: Path, *, gpu: bool = False, keys: tuple = ()) -> None:
        """Serve `session` and write Chromium's picture of it at `size` in cells to `path`.

        `keys` are pressed on the page first. `gpu`: the shot shows the 3D view; SystemExit when this Chromium draws no
        WebGL2 (the flat map would show).
        """
        self.session = session
        query = f"?cols={size[0]}&rows={size[1]}"
        if self.cell is None:  # the client's cell in pixels, measured once
            probe = self.page(query)
            css = "getComputedStyle(document.documentElement)"
            cell = probe.evaluate(f"['--cell', '--line'].map(v => parseFloat({css}.getPropertyValue(v)))")  # type: ignore[attr-defined]
            self.cell = (cell[0], cell[1])
            self.closed(probe)
        cw, lh = self.cell
        viewport = {"width": round(size[0] * cw), "height": round(size[1] * lh)}
        page = self.page(query + "&contrast=0", viewport=viewport, device_scale_factor=1)
        settled(page)
        for cid, top, *lines in getattr(session, "shot_scrolls", ()):
            page.evaluate(SCROLL, [cid, bool(top), list(lines[0]) if lines else None])  # type: ignore[attr-defined]
        settled(page)
        for key in keys:
            page.keyboard.press(key)  # type: ignore[attr-defined]
        if keys:
            settled(page)
        if gpu:
            page.wait_for_function(f"['gl', 'off', 'lost'].includes({MODE_3D})", timeout=PAINT_TIMEOUT)  # type: ignore[attr-defined]
            if page.evaluate(MODE_3D) != "gl":  # type: ignore[attr-defined]
                self.closed(page)
                msg = f"{path.stem}: this Chromium draws no WebGL2 (the 3D view needs a GPU): not shot"
                raise SystemExit(msg)
            page.wait_for_function(f"Number({MODE_3D.replace('mode', 'renders')}) > 0", timeout=PAINT_TIMEOUT)  # type: ignore[attr-defined]
            settled(page)
        page.screenshot(path=str(path))  # type: ignore[attr-defined]
        self.closed(page)


# --------------------------------------------------------------------------- running


@contextlib.contextmanager
def opened_with(**flags: bool) -> Iterator[None]:
    """Fights open with `flags` (`map_3d`, `hide_log`) while it lasts, whatever the data root's settings.json says.

    Nothing is written. The manual's map pictures stay flat, but the `map-3d` ones (map-3d-motion made 3D the default).
    """
    real = {name: getattr(SET, name) for name in flags}
    for name, on in flags.items():
        setattr(SET, name, lambda _data=None, on=on: on)
    try:
        yield
    finally:
        for name, read in real.items():
            setattr(SET, name, read)


@contextlib.contextmanager
def gore_flag(*, on: bool) -> Iterator[None]:
    """The gore flag on while it lasts (`on`), whatever the data root's settings.json says; nothing is written."""
    if not on:
        yield
        return
    real = SET.gore
    SET.gore = lambda _data=None: True
    try:
        yield
    finally:
        SET.gore = real


def drive(recipe: Recipe, work: Path) -> Harness:
    """Build the recipe's program in `work` and run its steps on the harness; the harness as they left it."""
    h = Harness(recipe.app(work), recipe.size)
    shot = Shot(h)
    settle(h)
    for step in recipe.steps:
        step.run(shot)
    h.notifications.clear()  # toasts come and go with time: never in a shot
    return h


def run(names: list[str], out: Path, browser: object = None) -> list[Path]:
    """Shoot the named recipes (in RECIPES order) into `out`, each in its own scratch folder, in the default setting.

    `browser`: Chromium already started (anything with Playwright's `new_page()`), else one of its own.
    """
    SET.activate(SET.choose(env=False))  # as a program opens it: the default setting's library
    out.mkdir(parents=True, exist_ok=True)
    written = []
    camera, gpu = None, False  # one at a time: Playwright runs once in a thread
    try:
        for recipe in [r for r in RECIPES if r.name in names]:
            if camera is None or recipe.gpu != gpu:
                if camera is not None:
                    camera.close()
                    camera = None  # closed: not again, should the next one fail to start
                camera, gpu = Camera(browser, gpu=recipe.gpu), recipe.gpu
            with (
                tempfile.TemporaryDirectory(prefix="fights_shot_", ignore_cleanup_errors=True) as tmp,
                gore_flag(on=recipe.gore),
                opened_with(map_3d=recipe.gpu, hide_log=False),  # as the page finds them: the view, the log
            ):
                h = drive(recipe, Path(tmp))
                path = out / f"{recipe.name}.png"
                camera.shoot(session_of(h), recipe.size, path, gpu=recipe.gpu, keys=recipe.keys)
                written.append(path)
    finally:
        if camera is not None:
            camera.close()
    return written


def main(argv: list[str] | None = None) -> int:
    """Shoot the recipes (or list them); returns the exit code."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="NAME",
        choices=list(BY_NAME),
        help="regenerate only this shot (repeatable)",
    )
    p.add_argument("--out", type=Path, default=IMAGES, help="the folder the PNGs go to (default docs/manual/images)")
    p.add_argument("--list", action="store_true", help="list the recipes and exit")
    args = p.parse_args(argv)
    if args.list:
        for r in RECIPES:
            print(f"{r.name:<18} {r.size[0]}x{r.size[1]}  {r.what}")
        return 0
    for path in run(args.only or list(BY_NAME), args.out):
        print(path, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
