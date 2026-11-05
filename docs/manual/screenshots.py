"""The manual's screenshots: each recipe drives fight.py or editor.py headless and writes an SVG.

    uv run python docs/manual/screenshots.py               # every shot, into docs/manual/images/
    uv run python docs/manual/screenshots.py --only keys   # one shot (repeatable)
    uv run python docs/manual/screenshots.py --list        # the recipes
    uv run python docs/manual/screenshots.py --out DIR     # somewhere else (the tests use a temporary folder)

A recipe is a name, the app it builds (in a scratch folder: the fight's state, spawned creatures and logs never
reach data/fighters/ or data/logs/), a terminal size and steps: keys to press, a condition to wait for, a call to
make. The apps run through Textual's run_test() and export_screenshot(), waiting through the tests' helpers
(tests/tui.py: start, press, until, settled), never on a timed pause. Every recipe uses a fixed seed, the dark
tileset, and motion and callouts off, so a rerun on unchanged code (and the same Textual version) gives the same files.

Offline, like the benchmarks: run it when a screen a shot shows changes (the house rule in openspec/config.yaml).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))  # tests/tui.py: the TUI test helpers

from fights import editor as E  # noqa: E402
from fights import fight as F  # noqa: E402
from fights.engine import campaign as C  # noqa: E402  after tests/ is on the path, like the others
from fights.engine import dice as D  # noqa: E402
from fights.engine import difficulty as DF  # noqa: E402
from fights.engine import filenames as FN  # noqa: E402
from fights.engine import objectives as OB  # noqa: E402
from fights.engine import paths  # noqa: E402
from fights.engine import resolve as R  # noqa: E402
from fights.engine import settings as SET  # noqa: E402
from fights.engine import tournament as T  # noqa: E402
from fights.ui.fight import campaign as FC  # noqa: E402  after tests/ is on the path, like the others
from fights.ui.fight import world as FW  # noqa: E402  after tests/ is on the path, like the others
from fights.ui.fight import dm as FD  # noqa: E402  after tests/ is on the path, like the others
from fights.engine import dm as DM  # noqa: E402  after tests/ is on the path, like the others
from fights.ui.fight import trade as FTR  # noqa: E402  after tests/ is on the path, like the others
from fights.engine import world as W  # noqa: E402  after tests/ is on the path, like the others
from fights.present import events as PEV  # noqa: E402
from fights.present.start import screens as PS  # noqa: E402
from fights.ui.fight import start as FS  # noqa: E402
from fights.ui.fight import tournament as FT  # noqa: E402
from fights.present.editor import scnform as SCF  # noqa: E402
from textual.widgets import OptionList, Select, Tree  # noqa: E402
from tui import settled, start, until  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from textual.app import App
    from textual.pilot import Pilot
    from textual.widgets.tree import TreeNode

IMAGES = Path(__file__).resolve().parent / "images"
SEED = 7
DANGER_RUNS = 8  # the danger overlay's playouts per rating in its shot (the game plays difficulty.RUNS)
FIGHT_SIZE = (160, 45)
EDITOR_SIZE = (200, 50)


# --------------------------------------------------------------------------- steps


@dataclass
class Press:
    """Press keys, then wait until nothing is pending (`settle=False`: don't, for a fight the AI is playing)."""

    keys: tuple
    settle: bool = True

    def __init__(self, *keys: str, settle: bool = True) -> None:
        """Set up the step: press `keys`, then wait until settled (unless `settle` is False)."""
        self.keys, self.settle = keys, settle

    async def run(self, _app: App, pilot: Pilot) -> None:
        """Press the keys, then wait until nothing is pending."""
        await pilot.press(*self.keys)
        if self.settle:
            await settled(pilot, timeout=30)


@dataclass
class Wait:
    """Wait until `cond(app)` holds."""

    cond: Callable
    what: str
    timeout: float = 30

    async def run(self, app: App, pilot: Pilot) -> None:
        """Wait until `cond(app)` holds."""
        await until(pilot, lambda: self.cond(app), timeout=self.timeout, what=self.what)


@dataclass
class Do:
    """Call `fn(app)` (it may be async), then wait until nothing is pending (`workers` False: but the workers)."""

    fn: Callable
    workers: bool = True

    async def run(self, app: App, pilot: Pilot) -> None:
        """Call `fn(app)` (awaited when async), then wait until nothing is pending."""
        result = self.fn(app)
        if asyncio.iscoroutine(result):
            await result
        if isinstance(app, F.FightApp):
            app.redrawn()  # what `fn` did to the fight's presenter, drawn
        await settled(pilot, timeout=30, workers=self.workers)


@dataclass
class Turns:
    """Play `n` of the user's turns, each as the AI would (i, then x); the AI-played fighters answer in between.

    Waits for the user's next turn after each one, so the shot is taken where nothing is pending.
    """

    n: int

    async def run(self, app: F.FightApp, pilot: Pilot) -> None:
        """Play the turns, waiting for the user's turn after each."""
        for _ in range(self.n):
            await until(pilot, lambda: users_turn(app), timeout=60, what="the user's turn")
            await settled(pilot, timeout=30)
            before = fight_of(app).turn_no
            await pilot.press("i")
            await settled(pilot, timeout=30)
            await pilot.press("x")
            await until(
                pilot,
                lambda before=before: users_turn(app) and fight_of(app).turn_no > before,
                timeout=60,
                what="the user's next turn",
            )
        await settled(pilot, timeout=30)


def fight_of(app: App) -> F.FightPresenter:
    """The fight presenter a fight's app draws (`app.fight`)."""
    return app.fight  # type: ignore[attr-defined]


def users_turn(app: F.FightApp) -> bool:
    """A turn the user plays, with no AI pick or auto turn pending."""
    fight = fight_of(app)
    return (
        bool(fight.order)
        and fight.turn_no > 0
        and not fight.over
        and not fight.thinking
        and fight.auto_timer is None
        and fight.actor["name"] not in fight.auto
    )


# --------------------------------------------------------------------------- apps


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


FOGGY_ALLEY_FOG = {"density": 0.45}  # the ground-marks shot's fog over Night Alley


def foggy_alley(work: Path) -> F.FightApp:
    """Aida Grassi and Zoie Ross in Night Alley with fog over it (a copy of the map in the scratch folder)."""
    src = Path(by_name("Night Alley", R.MAPS_PATH))
    rec = json.loads(src.read_text(encoding="utf-8"))
    path = work / "foggy_alley.json"
    path.write_text(json.dumps({**rec, "fog": FOGGY_ALLEY_FOG}), encoding="utf-8")
    folder = work / "fight"
    session = R.open_fight(folder)
    chars = [session.join(R.load(sheet(s))) for s in ("Aida Grassi", "Zoie Ross")]
    return F.FightApp(chars, "", SEED, None, folder, delay=0, map_path=str(path), tiles="dark", motion=False,
                      callouts=False, fold_blocked=True)  # fmt: skip


def a_bloody_minute(app: F.FightApp) -> None:
    """Zoie bleeds across the alley, Aida lands a crit on her and lobs a firebomb past her (scripted dice).

    The fog's clock is stopped first, so the shot doesn't depend on how long the run took, and the turn's reach isn't
    shaded, so the marks under it show.
    """
    fight = fight_of(app)
    fight.board.fog_shown = lambda _view: False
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


SHOT = "the manual's shot"  # why a_bloody_minute()'s acts are played whatever their legality


def scenario_fight(name: str, *stems: str) -> Callable[[Path], F.FightApp]:
    """The fight screen on a shipped scenario, its slots filled with these sheets (as run_scenario() does)."""

    def build(work: Path) -> F.FightApp:
        sc = R.load_scenario(F.find_scenario(name, R.SCENARIOS_PATH))
        folder = work / "fight"
        session = R.open_fight(folder)
        grid = R.load_map(sc["map_path"])
        chars, sides, lethal, auto, zones, env, map_path, intro, refs = F.scenario_setup(
            session, sc, [sheet(s) for s in stems], folder, grid
        )
        return F.FightApp(
            chars,
            env,
            SEED,
            None,
            folder,
            sides=sides,
            lethal=lethal,
            attitudes=F.scenario_attitudes(sc, chars),
            auto=auto,
            delay=0,
            map_path=map_path,
            placement=False,
            zones=zones,
            tiles="dark",
            motion=False,
            callouts=False,
            fold_blocked=True,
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
) -> Callable[[Path], F.FightApp]:
    """The fight screen on sheets from fighters/ (a free fight, nobody AI-played).

    `pick_map`: the map picker first; `sides`: name -> side for this fight.
    """

    def build(work: Path) -> F.FightApp:
        folder = work / "fight"
        session = R.open_fight(folder)
        chars = [session.join(R.load(sheet(s))) for s in stems]
        catalog = R.map_catalog(R.MAPS_PATH) if pick_map else None
        return F.FightApp(
            chars,
            "",
            SEED,
            None,
            folder,
            sides=sides,
            delay=0,
            map_path=None if map_name is None else by_name(map_name, R.MAPS_PATH),
            placement=placement,
            maps=catalog,
            maps_folder=str(R.MAPS_PATH) if pick_map else None,
            tiles="dark",
            motion=False,
            callouts=False,
            fold_blocked=True,
        )

    return build


def bracket(work: Path) -> FT.TournamentApp:
    """The Back Alley Cup's bracket after its first match (won by the first slot, a third of their HP left)."""
    state = T.TournamentState.start(
        work / "tournament", T.load_tournament(by_name("Back Alley Cup", R.TOURNAMENTS_PATH))
    )
    winner, loser = state.match(0, 0)["slots"]
    win_id, lose_id = state.find(winner), state.find(loser)  # the slots are names, the statuses are by id
    _, top = FT.fighter_hp(state, win_id)
    status = R.fresh_status(R.read_json(Path(state.sheet_for(win_id)), [])) | {"hp": top // 3}
    outcome = {"type": "last_side", "text": "Red win: red walks out of the pit"}
    state.record_result(0, 0, winner, outcome, {win_id: status, lose_id: {**status, "hp": -5}})
    return FT.TournamentApp(state, countdown=3600)  # no automatic start while the shot is taken


def bracket_round_robin(work: Path) -> FT.TournamentApp:
    """The Roster Round Robin's bracket after its first matchday (each match won by its first slot)."""
    record = T.load_tournament(by_name("Roster Round Robin", R.TOURNAMENTS_PATH))
    state = T.TournamentState.start(work / "tournament", record, seed=7)
    for mi, m in enumerate(state.stages[0]["matches"]):
        state.record_result(0, mi, m["slots"][0], {"type": "last_side", "text": "Red win: red walks out"}, {})
    return FT.TournamentApp(state, countdown=3600)  # no automatic start while the shot is taken


def campaign_screen(work: Path) -> FC.CampaignApp:
    """Night Shift's campaign screen after its first step, won: Aida Grassi hurt, Zoie Ross joined."""
    record = C.load_campaign(by_name("Night Shift", R.CAMPAIGNS_PATH))
    picks = [C.entry({"sheet": sheet(n)}, paths.DATA) for n in ("Aida Grassi", "Pete Rammer")]
    state = C.CampaignState.start(work / "campaign", record, picks)
    state.open_step(state.living())
    end = {n: state.fresh(n) for n in state.current["fighters"]}
    aida = state.find("Aida Grassi")
    end[aida] = end[aida] | {"hp": 3, "knockdowns": 1}
    state.record_step({"side": "players", "result": "win", "text": "the dogs are done"}, end, {})
    return FC.CampaignApp(state, tiles="dark")


def world_screen(work: Path) -> FW.WorldApp:
    """Harbor County's world screen: the party three weeks up the county, over the old bridge."""
    world = W.load_world(by_name("Harbor County", R.WORLDS_PATH))
    picks = [C.entry({"sheet": sheet(n)}, paths.DATA) for n in ("Aida Grassi", "Pete Rammer")]
    chron = W.Chronicle.start(work / "chronicle", world, picks, seed=7)
    for cell in ((6, 9), (9, 7), (10, 4)):
        if why := chron.do({"op": W.MOVE, "to": list(cell)}):
            raise SystemExit(why)
    return FW.WorldApp(chron, tiles="dark")


def journal(work: Path) -> FW.WorldApp:
    """Harbor County with Night Shift under way: the back alley won (Zoie Ross joined), the park pending."""
    world = W.load_world(by_name("Harbor County", R.WORLDS_PATH))
    picks = [C.entry({"sheet": sheet(n)}, paths.DATA) for n in ("Aida Grassi", "Pete Rammer")]
    chron = W.Chronicle.start(work / "chronicle", world, picks, seed=SEED)
    arcs = {"night_shift": {"step": "alley", "since": 0, "history": [], "ending": None, "stalled": False}}
    at = {"map": "city", "cell": [4, 4]}
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"at": at, "arcs": arcs}, "notes": []})
    if why := chron.do({"op": W.ENTER, "entry": "alley_mouth", "fighters": chron.living()}):
        raise SystemExit(why)
    statuses = {n: chron.fresh(n) for n in chron.state["current"]["fighters"]}
    chron.record_place({"side": "players", "result": "win", "text": "the dogs are done"}, statuses, {})
    return FW.WorldApp(chron, tiles="dark")


def dm_app(work: Path) -> FW.DMApp:
    """Harbor County's DM app: the party in Harbor City, the danger ratings played short (a few runs each)."""
    world = W.load_world(by_name("Harbor County", R.WORLDS_PATH))
    picks = [C.entry({"sheet": sheet(n)}, paths.DATA) for n in ("Aida Grassi", "Pete Rammer")]
    chron = W.Chronicle.start(work / "chronicle", world, picks, seed=SEED)
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"at": {"map": "city", "cell": [6, 5]}}, "notes": []})

    def rate(job: dict, party: list, statuses: dict, **kw: object) -> dict | None:
        return DM.rate(job, party, statuses, runs=DANGER_RUNS, **kw)  # type: ignore[arg-type]

    return FW.DMApp(chron, tiles="dark", rater=rate)


def all_rated(app: FW.WorldApp) -> bool:
    """Every danger job of the map rated."""
    jobs, results = app.danger.get("jobs") or [], app.danger.get("results") or {}
    return bool(jobs) and all(
        "band" in (results.get(k) or {}) or "error" in (results.get(k) or {}) for k in range(len(jobs))
    )


def peace_place(work: Path) -> F.FightApp:
    """Harbor County's Lantern in peace: Aida Grassi and Zoie Ross walked in (the party put at the Lantern's door)."""
    world = W.load_world(by_name("Harbor County", R.WORLDS_PATH))
    picks = [C.entry({"sheet": sheet(n)}, paths.DATA) for n in ("Aida Grassi", "Zoie Ross")]
    chron = W.Chronicle.start(work / "chronicle", world, picks, seed=SEED)
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"at": {"map": "city", "cell": [9, 1]}}, "notes": []})
    if why := chron.do(FW.enter_command(chron, "lantern_door", ("peace",))):
        raise SystemExit(why)
    args = argparse.Namespace(
        env="", seed=SEED, no_log=False, delay=0, auto_place=True, tiles="dark", motion="off", callouts="off"
    )
    return FW.place_app(chron, args)


def walk_to_the_bar(app: F.FightApp) -> None:
    """In peace: Aida Grassi walks up to the barman, Zoie Ross to a booth."""
    fight = fight_of(app)
    fight.select_party(fight.by_name("Zoie Ross")["_id"])
    fight.walk((6, 3))
    fight.select_party(fight.by_name("Aida Grassi")["_id"])
    fight.walk((12, 3))


def start_menu(work: Path) -> FS.StartApp:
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
        (logs / stamp / F.SETTINGS).write_text(json.dumps(settings), encoding="utf-8")
    return FS.StartApp(logs=logs, fighters=R.FIGHTERS_PATH, scenarios=R.SCENARIOS_PATH, tournaments=R.TOURNAMENTS_PATH)


def scenario_picker(_work: Path) -> F.ScenarioApp:
    """The scenario picker on the shipped scenarios (fight.py with no sheets)."""
    return F.ScenarioApp(
        F.scenario_entries(R.SCENARIOS_PATH), F.sheet_options(R.FIGHTERS_PATH), folder=R.SCENARIOS_PATH, tiles="dark"
    )


def editor(_work: Path) -> E.EditorApp:
    """The editor on the project's own folders, mirror off. Nothing is saved: no recipe presses ctrl+s."""
    app = E.EditorApp(
        R.COMMON_PATH,
        R.COMMON_CREATURES_PATH,
        R.FIGHTERS_PATH,
        None,
        R.MAPS_PATH,
        tiles="dark",
        scenarios=R.SCENARIOS_PATH,
        tournaments=R.TOURNAMENTS_PATH,
        campaigns=R.CAMPAIGNS_PATH,
    )
    SCF.ScenarioArea.AUTO = False  # a scenario's difficulty panel only where a recipe shows it (its runs take minutes)
    return instrumented(app)


def editor_rating(work: Path) -> E.EditorApp:
    """The editor, its scenario form rating the open scenario (the difficulty panel's shot)."""
    app = editor(work)
    SCF.ScenarioArea.AUTO = True
    return app


def rate_for(names: str) -> Callable[[E.EditorApp], None]:
    """Type `names` in the scenario form's "rate for" field."""

    def fn(app: E.EditorApp) -> None:
        app.main.query_one("#scn-ratefor").value = names

    return fn


def rated_for_party(app: E.EditorApp) -> bool:
    """The scenario panel shows both the level and the whole difficulty for the party typed."""
    shown = app.scenario_form.rating.shown
    d = shown.get("difficulty")
    return bool(shown.get("level")) and d is not None and d.get("runs") == DF.RUNS


def instrumented(app: E.EditorApp) -> E.EditorApp:
    """The editor app, telling which edit the figures and the rating on screen are for (stats_gen, rating_gen)."""
    done = app.ed.on_worker_done

    def shown(event: object) -> None:  # which edit the figures on screen are for (as tests/test_editor.py does)
        done(event)  # type: ignore[arg-type]
        result = getattr(event, "result", None)
        if isinstance(result, tuple) and result[0] == app.gen:
            if getattr(event, "name", "") == "rating":
                app.rating_gen = app.gen
            else:
                app.stats_gen = app.gen

    progress = app.ed.show_rating

    def rated(r: object) -> None:  # a rating shown at once (cached, or with no duels to fight)
        progress(r)  # type: ignore[arg-type]
        app.rating_gen = app.gen

    app.stats_gen, app.ed.on_worker_done = None, shown
    app.rating_gen, app.ed.show_rating = None, rated
    return app


def editor_folders(work: Path) -> E.EditorApp:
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
    app = E.EditorApp(
        R.COMMON_PATH,
        R.COMMON_CREATURES_PATH,
        data / "fighters",
        None,
        data / "maps",
        tiles="dark",
        scenarios=data / "scenarios",
        tournaments=data / "tournaments",
        tilesets=data / "tiles",
        logs=None,
    )
    return instrumented(app)


def moved_into(path: Path, folder: Path) -> None:
    """Move a file into `folder` (made first), its name kept."""
    folder.mkdir(parents=True, exist_ok=True)
    path.replace(folder / path.name)


def mark_fighters(*names: str) -> Callable[[E.EditorApp], None]:
    """Fold the common actions, open the Fighters' folders, mark these fighters (as m does).

    The cursor goes on act_one in a step of its own (`cursor_on()`), once the tree is drawn again: Textual's tree
    keeps its cursor's line through a redraw that moves the lines, and its highlight of whatever is on that line
    would land after this and take the presenter's cursor along.
    """

    def fn(app: E.EditorApp) -> None:
        tree_open = app.ed.expanded["tree"]
        tree_open.discard("group:common")
        tree_open.add("group:sheet")
        tree_open.update(f"folder:fighter:{rel}" for rel in app.folders.dirs["fighter"])
        for name in names:
            app.folders.marks.append(next(x for x in app.sheet_owners() if x.label == name))
        app.redraw()

    return fn


def cursor_on(kind: str, rel: str) -> Callable[[E.EditorApp], None]:
    """The tree's cursor on folder `rel` of `kind` (New goes into it)."""

    def fn(app: E.EditorApp) -> None:
        app.ed.cursors["tree"] = f"folder:{kind}:{rel}"
        app.ed.folders.highlight_folder(kind, rel)
        app.redraw()

    return fn


# --------------------------------------------------------------------------- step helpers


def highlight(selector: str, match: Callable[[str], bool]) -> Callable[[App], None]:
    """Highlight the first option of the OptionList `selector` on the current screen for which `match(text)`."""

    def fn(app: App) -> None:
        ol = app.screen.query_one(selector, OptionList)
        ol.highlighted = next(i for i in range(ol.option_count) if match(str(ol.get_option_at_index(i).prompt)))

    return fn


def fill_slots(*stems: str) -> Callable[[App], None]:
    """Fill the slot screen's slots with these sheets, in order."""

    def fn(app: App) -> None:
        for i, s in enumerate(stems):
            app.screen.query_one(f"#slot{i}", Select).value = str(Path(sheet(s)).resolve())

    return fn


def node_data(app: E.EditorApp, nid: object) -> dict:
    """A tree node's record as the tests below read it: {"owner": o, "action": a}, {"map": doc}, ...

    The editor's tree is the presenter's: a node's data is its kit id, its record the presenter's `refs`.
    """
    ref = app.ed.refs.get(str(nid))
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


def tree_node(app: E.EditorApp, test: Callable[[dict], bool]) -> tuple[Tree, TreeNode]:
    """The editor tree's first node whose data passes `test`, its parents expanded."""
    tree = app.query_one(Tree)
    stack = [tree.root]
    while stack:
        node = stack.pop(0)
        if node is not tree.root and test(node_data(app, node.data)):
            parent = node.parent
            while parent is not None:
                parent.expand()
                parent = parent.parent
            return tree, node
        stack.extend(node.children)
    msg = "no such node in the editor's tree"
    raise LookupError(msg)


def open_node(test: Callable[[dict], bool]) -> Callable[[E.EditorApp], Awaitable[None]]:
    """Move the editor tree's cursor to a node (what the user does with the arrows), which opens it."""

    async def fn(app: E.EditorApp) -> None:
        tree, node = tree_node(app, test)
        tree.focus()
        await asyncio.sleep(0)
        tree.move_cursor(node)
        tree.scroll_to_node(node, animate=False)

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


def map_node(name: str) -> Callable[[dict], bool]:
    """A tree test: the map named `name`."""
    return lambda d: d.get("map") is not None and d["map"].data.get("name") == name


def scenario_node(name: str) -> Callable[[dict], bool]:
    """A tree test: the scenario named `name`."""
    return lambda d: d.get("scenario") is not None and d["scenario"].data.get("name") == name


def tournament_node(name: str) -> Callable[[dict], bool]:
    """A tree test: the tournament named `name`."""
    return lambda d: d.get("tournament") is not None and d["tournament"].data.get("name") == name


def campaign_node(name: str) -> Callable[[dict], bool]:
    """A tree test: the campaign named `name`."""
    return lambda d: d.get("campaign") is not None and d["campaign"].data.get("name") == name


def object_node(name: str) -> Callable[[dict], bool]:
    """A tree test: the object named `name`."""
    return lambda d: d.get("object") is not None and d["object"].name == name


def tileset_node(name: str) -> Callable[[dict], bool]:
    """A tree test: the tileset named `name`."""
    return lambda d: d.get("tileset") is not None and d["tileset"].name == name


def legend_more(glyph: str) -> Callable[[E.EditorApp], None]:
    """Highlight `glyph` in the open map's palette and press the legend panel's button (its effects and light)."""

    def fn(app: E.EditorApp) -> None:
        pal = app.main.query_one("#palette", OptionList)
        pal.highlighted = [pal.get_option_at_index(i).id for i in range(pal.option_count)].index(glyph)
        app.map_form.show_legend_entry(glyph)
        app.map_form.panel().more.press()

    return fn


def tile(name: str) -> Callable[[E.EditorApp], None]:
    """Highlight a tile in the open tileset's tile list."""

    def fn(app: E.EditorApp) -> None:
        ol = app.main.query_one("#ts-tiles", OptionList)
        ol.highlighted = [ol.get_option_at_index(i).id for i in range(ol.option_count)].index(name)

    return fn


def cursor_east(app: F.FightApp) -> None:
    """Put the focused map's cursor on the reachable cell farthest east (the actor's row first)."""
    view = app.query_one("#map", F.MapView)
    y0 = R.st(fight_of(app).actor)["position"][1]
    view.cursor = max(view.shade, key=lambda c: (c[0], -abs(c[1] - y0)))
    view.reveal(view.cursor)
    view.redraw()


def next_to_the_target(app: F.FightApp) -> None:
    """The destination on the free cell next to the selected target nearest the actor.

    The destination on the free cell next to the selected target nearest the actor (none when next to them already).
    """
    fight = fight_of(app)
    t = fight.selected_target()
    tp, here = R.position(t), R.position(fight.actor)
    if R.cell_dist(here, tp) > 1:
        cells = [d for d in fight.board.shade_cells_for_dest() if R.cell_dist(d, tp) == 1]
        fight.board.map_pick(min(cells, key=lambda d: (R.cell_dist(d, here), d[1], d[0])))


def then_cursor(app: F.FightApp) -> None:
    """Put the focused map's cursor on the second-destination cell farthest from the action cell."""
    view = app.query_one("#map", F.MapView)
    home = fight_of(app).board.action_cell(fight_of(app).selected_action())
    view.cursor = max(view.shade, key=lambda c: (R.cell_dist(c, home), -c[1], -c[0]))
    view.reveal(view.cursor)
    view.redraw()


def select_entry(kind: str, i: int) -> Callable[[E.EditorApp], None]:
    """Highlight entry `i` of `kind` in the open scenario's entry list."""

    def fn(app: E.EditorApp) -> None:
        ol = app.main.query_one("#entries", OptionList)
        ol.highlighted = [ol.get_option_at_index(j).id for j in range(ol.option_count)].index(f"{kind}:{i}")

    return fn


def world_open(app: E.EditorApp) -> None:
    """Harbor County's world form (its widgets mounted before the next step shows another map; the tree as it was)."""
    app.ed.world_area.open(next(d for d in app.worlds if d.name == "Harbor County"))
    app.redraw()


def world_on_city(app: E.EditorApp) -> None:
    """Harbor County's world form on its city map, The Lantern's door selected and the placer in view."""
    form = app.world_form
    form.show_map(1, ("entry", "lantern_door"))
    form.placer.cursor = (9, 1)
    form.placer.focus()
    form.call_after_refresh(form.scroll_to_widget, form.placer, animate=False, top=True)


# --------------------------------------------------------------------------- recipes


@dataclass
class Recipe:
    """A shot: its name, what it shows, the app it builds, the size, the steps, a first screen, the title."""

    name: str
    what: str  # what the shot shows (--list)
    app: Callable  # builds the app in a scratch folder
    size: tuple = FIGHT_SIZE
    steps: list = field(default_factory=list)
    ready: type | None = None  # a screen the app's start may stop on (a picker before the fight)
    title: str = "fight.py"


DOGS = scenario_fight("Dogs in the Alley", "Aida Grassi", "Zoie Ross")
BAR_FOUR = ("Aida Grassi", "Zoie Ross", "Pete Rammer", "Lola Corredor")
TWO_SIDES = {"Aida Grassi": "red", "Zoie Ross": "red", "Pete Rammer": "blue", "Lola Corredor": "blue"}

RECIPES = [
    Recipe(
        "start-menu", "fight.py with nothing to play: the start menu's home, its title over New and Resume", start_menu
    ),
    Recipe(
        "start-resume",
        "the start menu's Resume list, a saved scenario fight highlighted",
        start_menu,
        steps=[
            Press("r"),
            Wait(lambda app: isinstance(app.presenter, PS.Menu), "the Resume list"),
            Do(highlight("#menu", lambda t: t.startswith("Dogs in the Alley"))),
        ],
    ),
    Recipe(
        "scenario-picker",
        "the start menu's New scenario: the scenario picker, Wolves in the Park highlighted",
        scenario_picker,
        ready=F.ScenarioPickScreen,
        steps=[
            Do(highlight("#scnlist", lambda t: t.startswith("Wolves in the Park"))),
            Wait(
                lambda app: (app.screen.query_one("#scnmappane").border_title or "").startswith("City Park"),
                "the map and briefing of Wolves in the Park",
            ),
        ],
    ),
    Recipe(
        "slot-screen",
        "the slot screen of Wolves in the Park, two of its three slots filled",
        scenario_picker,
        ready=F.ScenarioPickScreen,
        steps=[
            Do(highlight("#scnlist", lambda t: t.startswith("Wolves in the Park"))),
            Press("enter"),
            Wait(lambda app: isinstance(app.screen, F.SlotScreen), "the slot screen"),
            Do(fill_slots("Aida Grassi", "Zoie Ross")),
            Wait(
                lambda app: str(app.screen.query_one("#slotcardtext").content).startswith("Aida Grassi"),
                "the Fighter pane on the first slot",
            ),
        ],
    ),
    Recipe(
        "map-picker",
        "the map picker of a free fight, the warehouse highlighted",
        free_fight(None, "Aida Grassi", "Zoie Ross", pick_map=True),
        ready=F.MapPickScreen,
        steps=[
            Wait(lambda app: isinstance(app.screen, F.MapPickScreen), "the map picker"),
            Do(highlight("#picklist", lambda t: t.startswith("Warehouse"))),
            Wait(
                lambda app: app.screen.shown is not None and "Warehouse" in app.screen.shown.plain,
                "the preview of the warehouse",
            ),
        ],
    ),
    Recipe(
        "placement",
        "the placement screen on the bar: the first fighter placed, the second on the cursor",
        free_fight("The Bar", *BAR_FOUR, placement=True),
        ready=F.PlacementScreen,
        steps=[
            Wait(lambda app: isinstance(app.screen, F.PlacementScreen), "the placement screen"),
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
            Do(
                lambda app: setattr(
                    q := app.query_one("#actions", OptionList), "highlighted", q.get_option_index("jab")
                )
            ),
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
        "M: the expanded map of the warehouse with its log strip of narrator lines",
        free_fight("Warehouse", *BAR_FOUR, sides=TWO_SIDES),
        steps=[Turns(6), Press("M")],
    ),
    Recipe(
        "overview",
        "z on the focused map: the overview of the warehouse in the map pane",
        free_fight("Warehouse", *BAR_FOUR, sides=TWO_SIDES),
        steps=[Wait(users_turn, "the first turn"), Press("m"), Press("z")],
    ),
    Recipe(
        "levels",
        "a map with levels: > on the focused map shows the mezzanine, the bar floor seen through the railing gap",
        scenario_fight("Up on the Mezzanine", "Aida Grassi", "Zoie Ross"),
        steps=[Turns(1), Press("m"), Press("greater_than_sign")],
    ),
    Recipe(
        "threat-overlay",
        "O: the threat overlay on the bar",
        free_fight("The Bar", *BAR_FOUR, sides=TWO_SIDES),
        steps=[Wait(users_turn, "the first turn"), Press("O")],
    ),
    Recipe(
        "ground-marks",
        "blood, a crit's spray and a firebomb's scorch on Night Alley, under fog",
        foggy_alley,
        steps=[Wait(users_turn, "the first turn"), Do(a_bloody_minute), Press("M")],
    ),
    Recipe(
        "keys",
        "?: the keys screen",
        DOGS,
        steps=[
            Wait(users_turn, "the first turn"),
            Press("question_mark"),
            Wait(lambda app: isinstance(app.screen, F.KeysScreen), "the keys screen"),
        ],
    ),
    Recipe(
        "editor-action",
        "the editor on the common haymaker, with its balance figures",
        editor,
        EDITOR_SIZE,
        title="editor.py",
        steps=[
            Do(open_node(action_node("haymaker"))),
            Wait(lambda app: app.action is not None and app.action.get("id") == "haymaker", "the haymaker"),
            Wait(lambda app: app.stats_gen == app.gen, "the haymaker's figures", timeout=300),
        ],
    ),
    Recipe(
        "editor-strength",
        "the editor on Pete Rammer's sheet, with the strength panel",
        editor,
        EDITOR_SIZE,
        title="editor.py",
        steps=[
            Do(open_node(owner_node("Pete Rammer"))),
            Wait(lambda app: app.mode == "sheet" and app.char.get("name") == "Pete Rammer", "Pete's sheet"),
            Wait(
                lambda app: app.rating_gen == app.gen and "roster" in (app.last_rating or {}),
                "Pete's rating and roster line",
                timeout=900,
            ),
        ],
    ),
    Recipe(
        "map-painter",
        "the editor's map painter on Night Alley",
        editor,
        EDITOR_SIZE,
        title="editor.py",
        steps=[
            Do(open_node(map_node("Night Alley"))),
            Wait(lambda app: app.mode == "map" and app.map.data.get("name") == "Night Alley", "the alley's map"),
        ],
    ),
    Recipe(
        "map-levels",
        "the editor's map painter on the Mezzanine Bar's mezzanine: the level bar, the bar floor faint through the gap",
        editor,
        EDITOR_SIZE,
        title="editor.py",
        steps=[
            Do(open_node(map_node("Mezzanine Bar"))),
            Wait(lambda app: app.mode == "map" and app.map.data.get("name") == "Mezzanine Bar", "the bar's map"),
            Do(lambda app: app.map_form.level_bar().select_level(1)),
            Wait(lambda app: app.map_form.level_bar().level == 1, "the mezzanine"),
        ],
    ),
    Recipe(
        "scenario-placer",
        "the editor's scenario placer on Dogs in the Alley, a slot selected",
        editor,
        EDITOR_SIZE,
        title="editor.py",
        steps=[
            Do(open_node(scenario_node("Dogs in the Alley"))),
            Wait(
                lambda app: app.mode == "scenario" and app.scenario.data.get("name") == "Dogs in the Alley",
                "the scenario",
            ),
            Do(select_entry("slots", 0)),
            Wait(lambda app: app.entry == ("slots", 0), "the first slot"),
        ],
    ),
]
RECIPES += [
    Recipe(
        "editor-object",
        "the editor's object form on the katana",
        editor,
        EDITOR_SIZE,
        title="editor.py",
        steps=[
            Do(open_node(object_node("katana"))),
            Wait(lambda app: app.mode == "object" and app.object.name == "katana", "the katana"),
        ],
    ),
    Recipe(
        "legend-effects",
        "the legend dialog of the bar's pressure plate: its trap effect and spent name",
        editor,
        EDITOR_SIZE,
        title="editor.py",
        steps=[
            Do(open_node(map_node("The Bar"))),
            Wait(lambda app: app.mode == "map" and app.map.data.get("name") == "The Bar", "the bar's map"),
            Do(legend_more("p")),
            Wait(lambda app: isinstance(getattr(app.screen, "presenter", None), E.LegendDetail), "the legend dialog"),
        ],
    ),
    Recipe(
        "scenario-objectives",
        "Wolves in the Park in the scenario form, its survive objective selected",
        editor,
        EDITOR_SIZE,
        title="editor.py",
        steps=[
            Do(open_node(scenario_node("Wolves in the Park"))),
            Wait(
                lambda app: app.mode == "scenario" and app.scenario.data.get("name") == "Wolves in the Park",
                "the scenario",
            ),
            Do(select_entry("objectives", 0)),
            Wait(lambda app: app.entry == ("objectives", 0), "the first objective"),
        ],
    ),
    Recipe(
        "scenario-difficulty",
        "Dogs in the Alley in the scenario form, rated for Aida Grassi and Zoie Ross: its level and difficulty",
        editor_rating,
        EDITOR_SIZE,
        title="editor.py",
        steps=[
            Do(open_node(scenario_node("Dogs in the Alley")), workers=False),  # its level is rated for minutes
            Do(rate_for("Aida Grassi, Zoie Ross"), workers=False),
            Wait(rated_for_party, "the level and the difficulty", timeout=1800),
        ],
    ),
    Recipe(
        "tileset-editor",
        "the editor's tileset form on dark, the wooden table selected",
        editor,
        EDITOR_SIZE,
        title="editor.py",
        steps=[
            Do(open_node(tileset_node("dark"))),
            Wait(lambda app: app.mode == "tileset" and app.tileset_doc.name == "dark", "the dark tileset"),
            Do(tile("wood_table")),
            Wait(lambda app: app.tile_sel == "wood_table", "the wooden table"),
        ],
    ),
]
RECIPES += [
    Recipe("bracket", "the Back Alley Cup's bracket screen after its first match", bracket),
    Recipe(
        "bracket-round-robin", "the Roster Round Robin's table and matchday 2 after matchday 1", bracket_round_robin
    ),
    Recipe(
        "editor-tournament",
        "the editor's tournament form on the Back Alley Cup",
        editor,
        EDITOR_SIZE,
        title="editor.py",
        steps=[
            Do(open_node(tournament_node("Back Alley Cup"))),
            Wait(lambda app: app.mode == "tournament" and app.tournament.name == "Back Alley Cup", "the cup"),
        ],
    ),
]
RECIPES += [
    Recipe("campaign-screen", "Night Shift's campaign screen after its first step, won", campaign_screen),
    Recipe(
        "editor-campaign",
        "the editor's campaign form on Night Shift, its park step shown",
        editor,
        EDITOR_SIZE,
        title="editor.py",
        steps=[
            Do(open_node(campaign_node("Night Shift"))),
            Wait(lambda app: app.mode == "campaign" and app.campaign.name == "Night Shift", "the campaign"),
            Do(lambda app: (app.ed.handle(PEV.Changed("cp-step", "1")), app.redraw())),  # the step choice
            Wait(lambda app: app.campaign_form.at == 1, "the park step"),
        ],
    ),
    Recipe(
        "editor-world",
        "the editor's world form on Harbor County's city map, The Lantern selected on the world placer",
        editor,
        EDITOR_SIZE,
        title="editor.py",
        steps=[
            Do(world_open),
            Wait(lambda app: app.mode == "world" and app.world.name == "Harbor County", "Harbor County"),
            Do(world_on_city),
            Wait(
                lambda app: (
                    app.mode == "world"
                    and app.world_form.selection == ("entry", "lantern_door")
                    and app.world_form.placer.grid is not None
                ),
                "the city map with The Lantern selected",
            ),
        ],
    ),
]
RECIPES += [Recipe("world-screen", "Harbor County's world screen after three moves", world_screen)]
RECIPES += [
    Recipe(
        "dm-menu",
        "the DM app on Harbor City with its DM menu open",
        dm_app,
        steps=[Press("M"), Wait(lambda app: isinstance(app.screen, FD.DMMenuScreen), "the DM menu")],
    ),
    Recipe(
        "danger-overlay",
        "the DM app's danger overlay on Harbor City, every place and table rated for the party",
        dm_app,
        steps=[
            Press("R", settle=False),
            Wait(all_rated, "the danger ratings", timeout=600),
            Do(lambda app: app.draw()),
        ],
    ),
]
RECIPES += [
    Recipe(
        "journal",
        "the journal on Harbor County's world screen: Night Shift with the alley won and the park pending",
        journal,
        steps=[Press("j"), Wait(lambda app: isinstance(app.screen, FW.JournalScreen), "the journal")],
    )
]
RECIPES += [
    Recipe(
        "peace",
        "a peaceful place: Harbor County's Lantern in peace, Aida Grassi at the bar by the barman",
        peace_place,
        steps=[Do(walk_to_the_bar), Wait(lambda app: fight_of(app).in_peace, "the peace state")],
    ),
    Recipe(
        "trade",
        "the trade panel at the Lantern's bar: Aida Grassi buying a hip flask from the barman",
        peace_place,
        steps=[
            Do(walk_to_the_bar),
            Wait(lambda app: fight_of(app).in_peace, "the peace state"),
            Press("T"),
            Wait(lambda app: isinstance(app.screen, FTR.TradeScreen), "the trade panel"),
            Press("b", "left"),
        ],
    ),
]
RECIPES += [
    Recipe(
        "editor-folders",
        "the editor's tree with folders: fighters in act_one (two marked to move), maps in city",
        editor_folders,
        EDITOR_SIZE,
        title="editor.py",
        steps=[
            Wait(lambda app: app.stats_gen == app.gen, "the first action's figures", timeout=300),
            Do(open_node(lambda d: d.get("folder") == ("map", "city"))),
            Do(lambda app: app.main.query_one(Tree).focus()),
            Do(mark_fighters("Aida Grassi", "Zoie Ross")),
            Do(cursor_on("fighter", "act_one")),
            Wait(lambda app: app.folders.folder_at == ("fighter", "act_one"), "the cursor on act_one"),
        ],
    )
]
BY_NAME = {r.name: r for r in RECIPES}


# --------------------------------------------------------------------------- running


async def shoot(recipe: Recipe, out: Path, work: Path) -> Path:
    """Run one recipe and write `out / <name>.svg`."""
    app = recipe.app(work)
    async with app.run_test(size=recipe.size) as pilot:
        await start(app, pilot, timeout=60, screen=recipe.ready)
        for step in recipe.steps:
            await step.run(app, pilot)
        app.clear_notifications()  # toasts come and go with time: never in a shot
        await settled(pilot, timeout=30)
        svg = app.export_screenshot(title=recipe.title)
    path = out / f"{recipe.name}.svg"
    path.write_text(svg, encoding="utf-8", newline="\n")
    return path


def tiles_folder() -> Path:
    """The active tilesets folder (read at call time: settings.activate() sets it)."""
    from fights.engine import tilesets  # noqa: PLC0415  its constant as settings.activate() left it

    return tilesets.TILES_PATH


def run(names: list[str], out: Path) -> list[Path]:
    """Shoot the named recipes (in RECIPES order) into `out`, each in its own scratch folder, in the default setting."""
    SET.activate(SET.choose(env=False))  # as a program opens it: the default setting's library
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for recipe in [r for r in RECIPES if r.name in names]:
        with tempfile.TemporaryDirectory(prefix="fights_shot_") as tmp:
            written.append(asyncio.run(shoot(recipe, out, Path(tmp))))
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
    p.add_argument("--out", type=Path, default=IMAGES, help="the folder the SVGs go to (default docs/manual/images)")
    p.add_argument("--list", action="store_true", help="list the recipes and exit")
    args = p.parse_args(argv)
    if args.list:
        for r in RECIPES:
            print(f"{r.name:<18} {r.size[0]}x{r.size[1]}  {r.what}")
        return 0
    for path in run(args.only or list(BY_NAME), args.out):
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
