"""Shared fixtures: synthetic sheets in tmp_path, scripted dice (named rolls), and a clean action-pool cache."""

from __future__ import annotations

import asyncio
import copy
import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path

# The tests read their own data, never the shipped data/: set before anything imports fights (paths.DATA reads it
# once), and inherited by every subprocess the tests start. Only test_shipped_data.py reads data/, via paths.SHIPPED.
FIXTURE_DATA = Path(__file__).resolve().parent / "fixtures" / "data"
os.environ.setdefault("FIGHTS_DATA", str(FIXTURE_DATA))
# No playout pool (ai-speed) unless a test makes its own (test_playpool.py): a fight screen with a big fight would
# otherwise spawn workers in every test that opens one.
os.environ.setdefault("FIGHTS_AI_JOBS", "1")
# No pick process (ai-pick-process) either: every pick in-process unless a test makes one (test_pickproc.py).
os.environ.setdefault("FIGHTS_AI_PROCESS", "0")
# No key file but a test's own: the player's real key (paths.api_key_file) is never read, nor sent.
os.environ["FIGHTS_ANTHROPIC_KEY_FILE"] = str(FIXTURE_DATA / "no-anthropic-api-key")

import pytest  # noqa: E402
from hypothesis import settings  # noqa: E402

from fights.engine import dice as D  # noqa: E402
from fights.engine import events as EV  # noqa: E402
from fights.engine import narration as N  # noqa: E402
from fights.engine import paths  # noqa: E402
from fights.engine import resolve as R  # noqa: E402
from fights.engine.steps.migrate import migrate_action  # noqa: E402
from timeout_dump import pytest_configure  # noqa: E402, F401  (a timeout's stacks under xdist)

# The property tests' profiles (test_properties.py), picked by HYPOTHESIS_PROFILE: `dev` (the default) explores new
# examples on every run and remembers failing ones in .hypothesis/; `ci` (the CI workflow sets it) plays the same
# examples on every run, keeps no database and prints the blob that replays a failure (@reproduce_failure). No
# deadline in either: a fight's turns vary a lot in time, and the core tier's budget is set by max_examples.
settings.register_profile("dev", deadline=None)
settings.register_profile("ci", deadline=None, derandomize=True, database=None, print_blob=True)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))

REAL_COMMON = R.COMMON_PATH
REAL_OBJECTS = R.COMMON_OBJECTS_PATH
REAL_CREATURES = R.COMMON_CREATURES_PATH
REAL_FINISHERS = R.COMMON_FINISHERS_PATH

BASE_STATS = {"STR": 5, "AGI": 5, "END": 5, "TEC": 5, "WIT": 5, "NRV": 5}


def status(hp=20, stamina=10, **kw) -> dict:
    s = {
        "hp": hp,
        "max_hp": 20,
        "stamina": stamina,
        "max_stamina": 10,
        "conditions": {},
        "holding": None,
        "low_hp_checked": False,
        "knockdowns": 0,
    }
    s.update(kw)
    return s


def sheet(name: str, stats: dict | None = None, actions: list | None = None, **extra) -> dict:
    st = status()
    return {
        "_id": name,  # in memory only, like R.load()'s: an in-memory sheet's id is its name
        "name": name,
        "stats": {**BASE_STATS, **(stats or {})},
        "actions": actions or [],
        "starting_status": copy.deepcopy(st),
        **extra,
    }


def stub(name="A", stats=None, actions=None, **extra):
    """A fighter outside any fight (no session): a sheet and a fresh status, for tests of what is drawn or computed
    from fighters (R.Fighter.stub())."""
    data = sheet(name, stats, actions, **extra)
    return R.Fighter.stub(data, copy.deepcopy(data["starting_status"]))


Events = EV.Events


def flags_of(events: Events) -> list[str]:
    """The legacy flags the events of one call of the rules (an `Events`) stand for."""
    return N.flags(EV.Outcome(actor="", events=tuple(events)))


class Rec(dict):
    """An outcome as the command line prints it (N.record()), with the `Outcome` it was made from in `.out`."""

    out: EV.Outcome


def rec(out: EV.Outcome) -> Rec:
    """An outcome as the command line prints it (N.record()): the narrator's keys, for tests that read the record."""
    r = Rec(N.record(out))
    r.out = out
    return r


ScriptedDice = D.Scripted
Dice = D.Dice
always = D.always


def initiative(chars, init=(), **kw) -> D.Scripted:
    """Dice whose initiative d10s are `init`, one per fighter of `chars` in order (keyed by name); values past the
    fighters go to whoever rolls initiative later, in order. Any other roll is unscripted (UnscriptedRoll) unless
    `kw` says otherwise (`otherwise=`, `spare=`)."""
    script = {f"initiative:{c['name']}": v for c, v in zip(chars, init)}
    if len(init) > len(chars):  # the rest for whoever joins later (a wave, a spawned creature), in order
        script["initiative"] = list(init[len(chars) :])
    return D.Scripted(script, **kw)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Keep each phase's report on the item (rep_setup, rep_call, ...): the leftover check reads rep_call."""
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


@pytest.fixture(autouse=True)
def _scripted_dice(request):
    """Every ScriptedDice built during the test registers itself; a passed test fails if one of them holds a value
    it never rolled (LeftoverRolls, unless built with spare=True). A failed test reports its own error instead."""
    D.Scripted.live = live = []
    yield
    D.Scripted.live = None
    rep = getattr(request.node, "rep_call", None)
    if rep is not None and rep.passed:
        D.check_leftovers(live)


def pytest_addoption(parser):
    parser.addoption(
        "--full",
        action="store_true",
        default=False,
        help="exhaustive tests check every item (the browse tests check a sample otherwise)",
    )


@pytest.fixture
def full(request) -> bool:
    """Whether the run is a full one (`--full`): the exhaustive tests check every item, not a sample."""
    return request.config.getoption("--full")


@pytest.fixture(scope="session")
def _browser():
    """Playwright's Chromium, launched once per worker for the whole run. Without one the test skips, or fails under
    FIGHTS_REQUIRE_CHROMIUM=1 (CI sets it: a skipped browser test would read as a green gate)."""
    sync_api = pytest.importorskip("playwright.sync_api")
    from web_browser import launch  # noqa: PLC0415  only the web tests start a browser

    with sync_api.sync_playwright() as p:
        browser, why = launch(p)
        if browser is None:
            if os.environ.get("FIGHTS_REQUIRE_CHROMIUM") == "1":
                pytest.fail(why, pytrace=False)
            pytest.skip(why)
        _PLAYWRIGHT_LOOP.append(asyncio.events._get_running_loop())  # noqa: SLF001  the loop the sync API marks
        yield browser
        _PLAYWRIGHT_LOOP.clear()
        browser.close()


_PLAYWRIGHT_LOOP: list = []  # while the session's browser lives: the event loop Playwright's sync API marks running


@pytest.fixture(autouse=True)
def _playwright_loop_hidden(request):
    """Between its calls Playwright's sync API leaves its own loop marked as the thread's running loop, so a later
    test's asyncio.run() (a web session, a harness) would refuse to start: a test that doesn't take `chromium`
    runs with the mark lifted, put back after it."""
    loop = _PLAYWRIGHT_LOOP[0] if _PLAYWRIGHT_LOOP else None
    if loop is None or "chromium" in request.fixturenames:
        yield
        return
    asyncio.events._set_running_loop(None)  # noqa: SLF001  Playwright's own way of lifting it
    try:
        yield
    finally:
        asyncio.events._set_running_loop(loop)  # noqa: SLF001  as Playwright left it for its next call


@pytest.fixture
def chromium(_browser):
    """The shared browser for one test: `new_page()` as Browser's (a context of its own), every page closed after."""
    from web_browser import Pages  # noqa: PLC0415  only the web tests start a browser

    pages = Pages(_browser)
    yield pages
    pages.close()


def sample(items, key, full: bool = False) -> list:
    """`items` as an exhaustive test checks them: all of them with `full`, else a fixed sample in their own order,
    the first item of each `key(item)` (a category, a shape) plus the first and the last."""
    items = list(items)
    if full or len(items) <= 2:
        return items
    seen, keep = set(), {0, len(items) - 1}
    for i, item in enumerate(items):
        k = key(item)
        if k not in seen:
            seen.add(k)
            keep.add(i)
    return [item for i, item in enumerate(items) if i in keep]


def check_web_marker(node, fixtures) -> None:
    """Fail the test `node` if it takes the `chromium` fixture (among `fixtures`, its fixture names) without the `web`
    marker, naming it: the selection (tests/select.py) and the core (`-m "not web"`) rely on it."""
    if "chromium" in fixtures and node.get_closest_marker("web") is None:
        pytest.fail(
            f"{node.name if hasattr(node, 'name') else 'this test'} uses the chromium fixture: mark it web",
            pytrace=False,
        )


def pytest_runtest_setup(item):
    """Every test that takes `chromium` carries `web`: checked before any fixture is set up (a session fixture, the
    browser's, would otherwise run first, and skip where there is no browser)."""
    check_web_marker(item, item.fixturenames)


@pytest.fixture(autouse=True)
def _short_stream(monkeypatch):
    """The AI turn stream plays one AI turn ahead (STREAM_AHEAD 1): a harness runs a worker to its end at once, so a
    fight on auto-play would compute every pick of the full stream, most never played (an all-AI match ends where the
    stream can't see it). tests/test_ai_stream.py sets the real one back."""
    from fights.present.fight import stream as ST

    monkeypatch.setattr(ST, "STREAM_AHEAD", 1)


@pytest.fixture(autouse=True)
def _no_real_narrator(monkeypatch):
    """No test reaches Claude (llm-narration): making the narrator's real provider (narrator.default_provider(), what a
    fight uses when it was given none) or the SDK's client (llm.sdk_client()) fails the test. A test of the Anthropic
    provider gives it a stub client; the fight harness gives every fight a ScriptedProvider."""
    from fights.engine import llm as LLM
    from fights.engine import narrator as NR

    def refuse(*_args, **_kw):
        pytest.fail("a test reached the real narrator (narrator.default_provider() or llm.sdk_client())")

    monkeypatch.setattr(NR, "default_provider", refuse)
    monkeypatch.setattr(LLM, "sdk_client", refuse)


@pytest.fixture(autouse=True)
def _clean_globals(monkeypatch):
    """main(['--common', ...]) and fight.main set the app's library (R.use_library()); what it loads is cached.

    Every program activates a setting (settings.activate()): what it changed is put back after the test."""
    from fights.engine import settings as SET

    saved = SET.snapshot()
    monkeypatch.setattr(R, "COMMON_PATH", REAL_COMMON)
    monkeypatch.setattr(R, "COMMON_OBJECTS_PATH", REAL_OBJECTS)
    monkeypatch.setattr(R, "COMMON_CREATURES_PATH", REAL_CREATURES)
    monkeypatch.setattr(R, "COMMON_FINISHERS_PATH", REAL_FINISHERS)
    R.use_library(None)
    R.reload_library()
    yield
    SET.restore(saved)
    R.use_library(None)
    R.reload_library()
    R.forget_default_map()


@pytest.fixture(autouse=True)
def _fixture_flags_kept(monkeypatch):
    """A screen's switch remembered in settings.json (the log hidden, the 3D view) is never written into the fixtures'
    data root, which every other test reads; a test's own data root is written as it is for real."""
    from fights.engine import settings as SET

    real, fixtures = SET.set_flag, (Path(__file__).parent / "fixtures" / "data").resolve()

    def set_flag(key, value, data=None):
        if Path(SET._data(data)).resolve() != fixtures:  # noqa: SLF001  the root the real one writes in
            real(key, value, data)

    monkeypatch.setattr(SET, "set_flag", set_flag)


@pytest.fixture(autouse=True)
def _flat_map(monkeypatch):
    """A missing `map_3d` reads as false (map-3d-motion made it true): a fight opens on the flat map unless the test
    turns the 3D view on (a settings.json with `"map_3d": true`, or `shipped_3d_default`)."""
    from fights.engine import settings as SET

    monkeypatch.setattr(SET, "MAP_3D_DEFAULT", False)


@pytest.fixture
def shipped_3d_default(monkeypatch):
    """The shipped default back (a missing `map_3d` reads as true), for the tests of that default."""
    from fights.engine import settings as SET

    monkeypatch.setattr(SET, "MAP_3D_DEFAULT", True)


@pytest.fixture(autouse=True)
def _fight(tmp_path, monkeypatch):
    """Every test plays in its own fight, a Session on tmp_path/fight, and the CLI's default scratch fight is that
    folder too: whatever the session writes lands there, never in the repo (sheets, data/logs/cli/, and
    fight.main()'s data/logs/<date>_<time>/, which goes under tmp_path/logs)."""
    folder = tmp_path / "fight"
    monkeypatch.setattr(R, "CLI_FIGHT", folder)
    saves = tmp_path / "logs"  # the saves root (save-repo): this test's, for it and every subprocess it starts
    monkeypatch.setenv("FIGHTS_SAVES", str(saves))
    monkeypatch.setattr(paths, "SAVES", saves)
    monkeypatch.setattr(paths, "LOGS", saves)
    monkeypatch.setattr(paths, "OLD_LOGS", tmp_path / "old-logs")  # never the checkout's data/logs/
    if (
        F := sys.modules.get("fights.fight")
    ) is not None:  # fight.main()'s new fights go under --logs (default LOG_DIR)
        monkeypatch.setattr(F, "LOG_DIR", tmp_path / "logs")
    session = R.open_fight(folder)
    token = R._SEEN_TRAPS.set(SessionTraps(session))  # what narrates and draws the room sees this fight's traps
    yield session
    R._SEEN_TRAPS.reset(token)


class SessionTraps:
    """The traps of a session as the engine's default view of the room reads them ({"spent", "revealed"})."""

    def __init__(self, session) -> None:
        self.session = session

    def __getitem__(self, key: str):
        t = self.session.state.traps
        return t.spent if key == "spent" else t.revealed

    def __bool__(self) -> bool:
        return True


@pytest.fixture(autouse=True)
def _no_scenario_rating(request, monkeypatch):
    """The editor's scenario difficulty panel starts no rating (its playouts would load every editor test that opens
    a scenario), unless the test asks for it with the `scenario_rating` fixture."""
    if "scenario_rating" in request.fixturenames:
        return
    area = sys.modules.get("fights.present.editor.scnform")
    if area is not None:
        monkeypatch.setattr(area.ScenarioArea, "AUTO", False)


@pytest.fixture
def scenario_rating():
    """The editor's scenario form rates the open scenario, as in the app (the tests of its difficulty panel)."""


@pytest.fixture
def fight(_fight):
    """The test's fight: the Session every make_char fighter has joined."""
    return _fight


def state_of(folder, name: str | None = None):
    """The fight state saved in `folder` (fight.state): one fighter's status, or the whole record."""
    data = json.loads((Path(folder) / R.STATE).read_text(encoding="utf-8"))
    return data if name is None else data["fighters"][name]


def saved_status(path) -> dict:
    """The status the open fight saved for the sheet in `path`, read back from its fight.state (not the sheet); a
    fighter it doesn't record (never saved, or reset) is fresh."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    state = R.CLI_FIGHT / R.STATE
    status = state_of(R.CLI_FIGHT)["fighters"] if state.exists() else {}
    fid = Path(path).stem  # the fighter's id
    return status[fid] if fid in status else R.fresh_status(data)


def saved_grapples() -> list:
    """The grapples the open fight saved in its fight.state (none when nothing was saved)."""
    state = R.CLI_FIGHT / R.STATE
    return state_of(R.CLI_FIGHT)["grapples"] if state.exists() else []


class Ground:
    """A list-like handle on a fight's ground, for tests that arrange it: reads and writes go through the session."""

    def __init__(self, fight) -> None:
        self.fight = fight

    def _list(self) -> list:
        return list(self.fight.state.ground)

    def __iter__(self):
        return iter(self._list())

    def __len__(self) -> int:
        return len(self.fight.state.ground)

    def __getitem__(self, i):
        return self._list()[i]

    def _set(self, items) -> None:
        """The ground becomes these very objects (not copies: a test that kept one can name it in a Command)."""
        self.fight.state = self.fight.state.replace(ground=tuple(items))

    def __setitem__(self, i, value) -> None:
        items = self._list()
        items[i] = value
        self._set(items)

    def append(self, o) -> None:
        self._set([*self._list(), o])

    def extend(self, objs) -> None:
        self._set([*self._list(), *objs])

    def clear(self) -> None:
        self._set([])

    def __eq__(self, other) -> bool:
        return self._list() == list(other)

    def __repr__(self) -> str:
        return repr(self._list())


def trap_dict(fight) -> dict:
    """The fight's traps as {"spent": set, "revealed": set}."""
    t = fight.state.traps
    return {"spent": set(t.spent), "revealed": set(t.revealed)}


def set_traps(fight, spent=(), revealed=()) -> None:
    """The fight's traps replaced (no argument: nothing spent or revealed). A test arrangement, not a logged change."""
    fight.state = fight.state.replace(traps=R.Traps(frozenset(spent), frozenset(revealed)))


def spring_trap(fight, *, spent=None, revealed=None) -> None:
    """One more effect spent (x, y, i) or one more hidden cell revealed (x, y), as if it had gone off."""
    t = fight.state.traps
    set_traps(
        fight, t.spent | ({tuple(spent)} if spent else set()), t.revealed | ({tuple(revealed)} if revealed else set())
    )


def spawn_creature(fight, cid, out_dir, taken=(), count=1) -> list:
    """R.spawn_creature(): new instances of a creature written into `out_dir`, each joined to `fight`."""
    return [fight.join(c) for c in R.spawn_creature(cid, out_dir, taken, count)]


@contextmanager
def working(fight, *ids):
    """A working copy of the fight's state for arranging it with the rules (R.apply(), R.knock_down(), ...): the
    scene's fighters (`scene.by_id`, `scene.ground`, `scene.traps`) are changed in place, and the result becomes the
    fight's state when the block ends."""
    scene = fight.state.thaw(ids or None)
    yield scene
    fight.state = scene.freeze()


def ground_slot(fight, obj):
    """An object for a Command: its index when it lies on `fight`'s ground (identity), else the object itself."""
    if obj is None:
        return None
    return next((i for i, o in enumerate(fight.state.ground) if o is obj), obj)


def use_library(session, lib=None) -> None:
    """Play with the library of the engine's default folders as they are now (or `lib`): a test that changed
    R.COMMON_*_PATH after its fight opened."""
    defs = session.state.defs
    session.state = session.state.replace(defs=type(defs)(defs.sheets, lib or R.library(), defs.grid))


def use_grid(session, grid) -> None:
    """Play on `grid` (a test's own map) without moving anyone: only the fight's definitions change."""
    if session.state.defs.grid is not grid:
        session.state = session.state.replace(defs=session.state.defs.with_grid(grid))
        R.set_fight_map(grid)


@pytest.fixture
def make_char(tmp_path, _fight):
    """Write a sheet (a definition: no current_status) to tmp_path, join it to the test's fight and return its live
    view: its status is always the fight's current one. `current` is laid over the fresh status (a `status` change of
    the fight). The file is `<name>.json`, so the fighter's id is its name (`file=` names another file: its stem is
    the id)."""

    def make(name="A", stats=None, actions=None, current=None, file=None, **extra):
        data = sheet(name, stats, actions, **extra)
        del data["_id"]
        path = tmp_path / (file or f"{name}.json")
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        loaded = R.load(str(path))
        c = _fight.join(loaded, R.fresh_status(loaded))  # a name made again is a new fighter: fresh
        if current:
            s = copy.deepcopy(c.status)
            s.update(copy.deepcopy(current))
            _fight.set_status(c, s)
        return c

    return make


@pytest.fixture
def pair(make_char, _fight):
    """Two fresh fighters at striking range."""
    a, b = make_char("A"), make_char("B")
    _fight.set_range(a, b, "striking")
    return a, b


def grapple(kind, holder, held, **fields):
    """Arrange a grapple between two fighters of a fight (a test's setup, logged): the relation `kind` with `holder`
    and `held` (R.grapple_scene(): both placed next to each other). A pin or a hold gets its clinch if it has none."""

    def add(scene):
        h, d = scene.by_id[R.fid(holder)], scene.by_id[R.fid(held)]
        if kind != "clinch":
            R.make_clinch(h, d, while_out=R.unable(h, d))
        R.grapple_scene(kind, h, d, **fields)

    holder.session.update(add)


def arrange(c, **kw):
    """Update a fighter's status in place (a test's arrangement). The keys grapples used to live in become relations:
    `pinned_by` a pin by that fighter (None: released), `submission_progress` / `submission_hold` / `submission_by` a
    hold (the lock from `submission_hold`; progress 0 ends it)."""
    pin_by = kw.pop("pinned_by", False)
    progress = kw.pop("submission_progress", None)
    lock = kw.pop("submission_hold", None)
    by = kw.pop("submission_by", None) or (lock or {}).get("by") or (pin_by or None)
    R.st(c).update(kw)
    if pin_by is None:
        R.release_pin(c)
    elif pin_by:
        pin(c.session.fighter(pin_by), c)
    if progress == 0 and lock is None:
        c.session.update(lambda sc: R.end_hold(sc.by_id[R.fid(c)]))
    elif progress or lock:
        spec = None
        if lock:
            spec = {
                "action": lock.get("action", "lock"),
                "name": lock.get("name", "lock"),
                "escape_penalty": lock.get("escape_penalty", 0),
                "hold": lock.get("hold", {}),
            }
        grapple("hold", c.session.fighter(by), c, progress=progress or 1, lock=spec)


put = arrange


def only(*chars):
    """The fight is between these fighters: whoever else the test's session holds (an earlier round's) leaves the scene."""
    session = chars[0].session
    session.state = session.state.replace(present=frozenset(R.fid(c) for c in chars))


def only(*chars):
    """The fight is between these fighters: whoever else the test's session holds (an earlier round's) leaves the scene."""
    session = chars[0].session
    session.state = session.state.replace(present=frozenset(R.fid(c) for c in chars))


def clinch(a, b, **fields):
    """A clinch between two fighters standing next to each other (grapple())."""
    grapple("clinch", a, b, **fields)


def pin(holder, held):
    """`holder` pins `held` down, in their clinch (grapple())."""
    grapple("pin", holder, held)


def end_grapples(a, b):
    """Every grapple between `a` and `b` ends (a test's setup, logged)."""
    a.session.update(lambda scene: R.end_grapples(scene.by_id[R.fid(a)], scene.by_id[R.fid(b)]))


def common(aid: str) -> dict:
    """A private copy of a common action (all_actions hands out the cached dicts by reference)."""
    return copy.deepcopy(next(a for a in R.common_actions() if a["id"] == aid))


def tweak(a: dict, kind: str | None = None, *, where: str = "on_hit", **params) -> dict:
    """A copy of a new-shape action with a step changed: the first step of type `kind` takes `params` (one is added to
    the list `where` when there is none); with no `kind`, action-level keys are set (`roll=` is merged)."""
    a = copy.deepcopy(a)
    if kind is None:
        for k, v in params.items():
            a[k] = {**a[k], **v} if isinstance(v, dict) and isinstance(a.get(k), dict) else v
        return a
    steps = a.setdefault(where, [])
    step = next((s for s in steps if s["step"] == kind), None)
    if step is None:
        step = {"step": kind}
        steps.append(step)
    step.update(params)
    return a


def action(**kw) -> dict:
    """A minimal opponent-targeting strike, overridable field by field.

    Old keywords (`damage=`, `on_hit=["prone"]`, `set_range="clinch"`) are migrated; the new ones (`roll=`, `before=`,
    `always=`, `on_miss=` and lists of steps) replace what the old ones built."""
    base = {
        "id": "test_hit",
        "name": "test hit",
        "category": "strike",
        "target": "opponent",
        "range": ["striking", "clinch"],
        "cost": 0,
        "attack": "STR",
        "defense": "AGI",
        "source": "common",
    }
    new = {k: kw.pop(k) for k in ("roll", "before", "always", "on_miss") if k in kw}
    if "on_hit" in kw and any(isinstance(e, dict) and "step" in e for e in kw["on_hit"] or ()):
        new["on_hit"] = kw.pop("on_hit")  # a list of steps: the new shape, kept as it is
    if "on_crit" in kw and any(isinstance(e, dict) and "step" in e for e in kw["on_crit"] or ()):
        new["on_crit"] = kw.pop("on_crit")
    base.update(kw)  # the old keywords (attack=, damage=, on_hit=["prone"], set_range=...): migrated
    return {**migrate_action(base), **new}


# --------------------------------------------------------------------------- hand-made outcomes

_ROLL = EV.RollTotal(total=5, parts=(("d10", 5),))


def _flag_event(f: str, d: dict) -> EV.Event:
    """The event a legacy flag string stands for (a hand-written record's `flags`)."""
    target = d.get("target")
    if f == "knockdown":
        return EV.Knockdown(who=target)
    who, sep, tag = f.rpartition(":")
    if sep:
        by = d.get("actor")
        comp = d.get("compelled") or {}
        return {
            "down": lambda: EV.Down(who=who),
            "dead": lambda: EV.Died(who=who),
            "back_up": lambda: EV.BackUp(who=who),
            "wants_to_yield": lambda: EV.WantsToYield(who=who),
            "unconscious": lambda: EV.PassedOut(who=who, turns=2),
            "woke_up": lambda: EV.WokeUp(who=who),
            "released": lambda: EV.Released(who=who, by=by),
            "submission_locked": lambda: EV.Locked(who=who, by=by, hold="hold"),
            "shook_off": lambda: EV.ShookOff(who=who, cause="resist"),
            "steadied": lambda: EV.Steadied(who=who, cause="resist"),
            "fled": lambda: EV.Fled(who=who),
            "compelled": lambda: EV.Compelled(
                who=who,
                by=by,
                what=comp.get("what", "something"),
                target=comp.get("target"),
                turns=comp.get("turns", 2),
            ),
            "driven_back": lambda: EV.Pushed(who=who, by=by, cells=0, blocked=1, against=d.get("against", "the wall")),
        }[tag]()
    if " drops " in f:
        name, _, item = f.partition(" drops ")
        return EV.Dropped(who=name, item=item)
    raise AssertionError(f"made(): no event for the flag {f!r}")


def made(**d: object) -> EV.Outcome:
    """An `Outcome` from the fields of a hand-written legacy record (tests of what narration says, not of the rules).

    The header keys (`actor`, `target`, `action`, `action_name`, `category`, `result`, `object`, `aimed`, the states),
    `damage`, `healed`, `target_conditions` / `actor_conditions`, `flags` (their events), `moved` / `moved_after`,
    `terrain`, `fell`, `pushed` / `against` / `push_blocked`, `landed_place`, `flanked_by`, `cover`, `dark` and the
    other roll context, `charged`, `interrupted`, `then_blocked`, `skipped` / `why`: each becomes its event(s).
    """
    actor, target = d.get("actor"), d.get("target")
    events: list = []
    if d.get("skipped"):
        events.append(EV.Skipped(who=actor, why=d.get("why", "does nothing")))
    max_hp = (d.get("target_state") or {}).get("max_hp", 20)
    if mv := d.get("moved"):
        events.append(_moved(actor, "before", mv))
    ctx = {
        k: d[k] for k in ("flanked_by", "high_ground", "high_ground_level", "on_stairs", "range_mod", "cover") if k in d
    }
    if ctx or d.get("dark") or d.get("escape_penalty") or d.get("attack_roll") is not None:
        events.append(
            EV.Attacked(
                actor=actor,
                target=target,
                attack=_ROLL,
                defense=_ROLL,
                margin=d.get("margin", 1),
                result=d.get("result", "hit"),
                dark=bool(d.get("dark")),
                escape_penalty=d.get("escape_penalty"),
                **ctx,
            )
        )
    if d.get("charged"):
        events.append(EV.Charged(who=actor, target=target))
    for c in d.get("target_conditions", []):
        events.append(EV.ConditionApplied(who=target, condition=c))
    for c in d.get("actor_conditions", []):
        events.append(EV.ConditionApplied(who=actor, condition=c))
    for c in d.get("removed_target_conditions", []):
        events.append(EV.ConditionRemoved(who=target, condition=c))
    for c in d.get("removed_self_conditions", []):
        events.append(EV.ConditionRemoved(who=actor, condition=c))
    if d.get("damage"):
        events.append(EV.Damaged(who=target, amount=d["damage"], cause="hit", max_hp=max_hp))
    if d.get("healed"):
        events.append(EV.Healed(who=target, amount=d["healed"]))
    if d.get("stamina_gained"):
        events.append(EV.CaughtBreath(who=actor, stamina=d["stamina_gained"], exposed=False))
    if d.get("cushioned"):
        events.append(EV.Cushioned(who=target, feature=d["cushioned"]))
    if d.get("pushed") is not None or d.get("against"):
        events.append(
            EV.Pushed(
                who=target,
                by=actor,
                cells=d.get("pushed") or 0,
                blocked=d.get("push_blocked", 0),
                against=d.get("against"),
            )
        )
    if d.get("slid_on"):
        events.append(EV.Slid(who=target, cells=tuple(map(tuple, d.get("slid", ()))), on=d["slid_on"]))
    if d.get("landed_place"):
        events.append(
            EV.Landed(
                who=target,
                frm=tuple(d.get("landed_from", (0, 0))),
                to=tuple(d.get("landed", (0, 0))),
                place=d["landed_place"],
            )
        )
    if f := d.get("fell"):
        events.append(
            EV.Fell(
                who=f.get("id", f["name"]),
                frm=tuple(f["from"]),
                to=tuple(f["to"]),
                levels=f["levels"],
                damage=f["damage"],
                prone=f["prone"],
                check=f["check"],
                edge=f["edge"],
                level=f["level"],
                place=f.get("place", {}),
                onto=f.get("onto"),
                cushioned=f.get("cushioned"),
            )
        )
    for r in d.get("terrain", []):
        events.append(
            EV.TerrainEffect(
                who=r.get("id", r["name"]),
                feature=r["feature"],
                at=tuple(r["at"]) if r.get("at") else None,
                when=r["when"],
                during=r.get("during"),
                check=r.get("check"),
                conditions=tuple(r.get("conditions", ())),
                damage=r.get("damage", 0),
                severity=r.get("severity"),
                text=r.get("text"),
                sprung=bool(r.get("sprung")),
                avoid_text=r.get("avoid_text"),
                cushioned=bool(r.get("cushioned")),
            )
        )
    if s := d.get("interrupted"):
        events.append(
            EV.Interrupted(who=actor, at=tuple(s["at"]), feature=s["feature"], text=s["text"], during=s["during"])
        )
    if mv := d.get("moved_after"):
        events.append(_moved(actor, "after", mv))
    if d.get("then_blocked"):
        events.append(EV.ThenBlocked(who=actor, reason=d["then_blocked"]))
    for f in d.get("flags", []):
        if f.endswith(":driven_back") and "against" in d:
            continue  # the push says it
        events.append(_flag_event(f, d))
    return EV.Outcome(
        actor=actor,
        action=None if d.get("skipped") else d.get("action", d.get("action_name")),
        action_name=d.get("action_name"),
        description=d.get("description"),
        narration=d.get("narration"),
        source=d.get("source"),
        category=d.get("category"),
        aimed=bool(d.get("aimed")),
        target=target,
        object=d.get("object"),
        result=None if d.get("skipped") else d.get("result", "hit"),
        events=tuple(events),
        actor_state=d.get("actor_state"),
        target_state=d.get("target_state"),
        names=dict(d.get("names") or {}),
    )


def _moved(actor: str, phase: str, mv: dict) -> EV.Moved:
    keep = {
        k: mv[k]
        for k in ("how", "place", "toward", "away", "feature", "ally", "object", "dragging", "up", "level")
        if k in mv
    }
    return EV.Moved(
        who=actor,
        phase=phase,
        frm=tuple(mv["from"]),
        to=tuple(mv["to"]),
        path=tuple(map(tuple, mv.get("path", ()))),
        **keep,
    )
