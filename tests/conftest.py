"""Shared fixtures: synthetic sheets in tmp_path, scripted dice (named rolls), and a clean action-pool cache."""

from __future__ import annotations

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

import pytest  # noqa: E402
from hypothesis import settings  # noqa: E402

from fights.engine import dice as D  # noqa: E402
from fights.engine import resolve as R  # noqa: E402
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

BASE_STATS = {"STR": 5, "AGI": 5, "END": 5, "TEC": 5, "WIT": 5, "NRV": 5}


def status(hp=20, stamina=10, **kw) -> dict:
    s = {
        "hp": hp,
        "max_hp": 20,
        "stamina": stamina,
        "max_stamina": 10,
        "conditions": {},
        "range": {},
        "holding": None,
        "pinned_by": None,
        "submission_progress": 0,
        "low_hp_checked": False,
        "knockdowns": 0,
    }
    s.update(kw)
    return s


def sheet(
    name: str, stats: dict | None = None, actions: list | None = None, **extra
) -> dict:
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


ScriptedDice = D.Scripted
Dice = D.Dice
always = D.always


def initiative(chars, init=(), **kw) -> D.Scripted:
    """Dice whose initiative d10s are `init`, one per fighter of `chars` in order (keyed by name); values past the
    fighters go to whoever rolls initiative later, in order. Any other roll is unscripted (UnscriptedRoll) unless
    `kw` says otherwise (`otherwise=`, `spare=`)."""
    script = {f"initiative:{c['name']}": v for c, v in zip(chars, init)}
    if len(init) > len(chars):  # the rest for whoever joins later (a wave, a spawned creature), in order
        script["initiative"] = list(init[len(chars):])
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
    parser.addoption("--full", action="store_true", default=False,
                     help="exhaustive tests check every item (the browse tests check a sample otherwise)")


@pytest.fixture
def full(request) -> bool:
    """Whether the run is a full one (`--full`): the exhaustive tests check every item, not a sample."""
    return request.config.getoption("--full")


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


def app_marker(app) -> str:
    """The marker a test that starts `app` must carry: tui_editor for EditorApp (or a subclass), else tui_fight."""
    return "tui_editor" if any(c.__name__ == "EditorApp" for c in type(app).__mro__) else "tui_fight"


def check_app_marker(node, app) -> None:
    """Fail the test `node` if it starts `app` without the marker for it, naming the marker."""
    need = app_marker(app)
    if node.get_closest_marker(need) is None:
        pytest.fail(f"this test starts {type(app).__name__}: mark it {need}", pytrace=False)


@pytest.fixture(autouse=True)
def _app_marker_guard(request, monkeypatch):
    """Every App.run_test() checks that the running test carries the marker for its app (tui_editor, tui_fight), so
    the selection by changed paths (tests/select.py) never leaves a UI test out by mistake."""
    from textual.app import App

    original = App.run_test

    def run_test(self, *args, **kw):
        check_app_marker(request.node, self)
        return original(self, *args, **kw)

    monkeypatch.setattr(App, "run_test", run_test)
    yield


@pytest.fixture(autouse=True)
def _clean_globals(monkeypatch):
    """main(['--common', ...]) and fight.main rebind the COMMON_*PATH folders; what they load is cached."""
    monkeypatch.setattr(R, "COMMON_PATH", REAL_COMMON)
    monkeypatch.setattr(R, "COMMON_OBJECTS_PATH", REAL_OBJECTS)
    monkeypatch.setattr(R, "COMMON_CREATURES_PATH", REAL_CREATURES)
    R.reload_library()
    yield
    R.reload_library()


@pytest.fixture(autouse=True)
def _fight(tmp_path, monkeypatch):
    """Every test plays in its own fight, a Session on tmp_path/fight, and the CLI's default scratch fight is that
    folder too: whatever the session writes lands there, never in the repo (sheets, data/logs/cli/, and
    fight.main()'s data/logs/<date>_<time>/, which goes under tmp_path/logs)."""
    folder = tmp_path / "fight"
    monkeypatch.setattr(R, "CLI_FIGHT", folder)
    if (F := sys.modules.get("fights.fight")) is not None:  # fight.main()'s new fights go under --logs (default LOG_DIR)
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
    set_traps(fight, t.spent | ({tuple(spent)} if spent else set()), t.revealed | ({tuple(revealed)} if revealed else set()))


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


def common(aid: str) -> dict:
    """A private copy of a common action (all_actions hands out the cached dicts by reference)."""
    return copy.deepcopy(next(a for a in R.common_actions() if a["id"] == aid))


def action(**kw) -> dict:
    """A minimal opponent-targeting strike, overridable field by field."""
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
    base.update(kw)
    return base
