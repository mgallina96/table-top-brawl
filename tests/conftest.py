"""Shared fixtures: synthetic sheets in tmp_path, a scripted RNG, and a clean action-pool cache."""

from __future__ import annotations

import copy
import json
import os
import sys
from collections import deque
from pathlib import Path

# The tests read their own data, never the shipped data/: set before anything imports fights (paths.DATA reads it
# once), and inherited by every subprocess the tests start. Only test_shipped_data.py reads data/, via paths.SHIPPED.
FIXTURE_DATA = Path(__file__).resolve().parent / "fixtures" / "data"
os.environ.setdefault("FIGHTS_DATA", str(FIXTURE_DATA))

import pytest  # noqa: E402
from hypothesis import settings  # noqa: E402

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
        "current_status": copy.deepcopy(st),
        **extra,
    }


class ScriptedRNG:
    """Stands in for random.Random. randint() pops scripted values and checks them against the bounds,
    so a test fails loudly if resolve() draws in a different order than the test expects.

    resolve() draws: first the `enter` effects of the cells the actor enters before the action (the move before
    it, a dash, a closing step-in), as each cell is entered; then attack d10, defense d10, damage dice, heal dice,
    nerve d10 (never for a fixed creature: it has no nerve), then a submission's pass-out d10 and yield d10; the
    `enter` effects of a slip-away, a disengage's walk or a drag come after the action's own rolls, then those of
    the move after the action; then the end-of-turn cell effects (each shoved fighter's `shoved` effects, the
    actor's `stay` effects); per effect its check d10, then its damage dice and the nerve d10 the damage may call
    for; last, in end_turn, a hold's damage dice and nerve d10, then a compulsion's resist d10. upkeep() draws its
    `stay` effects first, then end_turn's. A fall off a level (pushed or thrown onto open air) draws its AGI d10,
    its d6s and their nerve d10 right after the hit's moves: after the damage dice, before the hit's nerve d10.
    Movement itself (free, dash, disengage, push, the move after the action)
    draws nothing."""

    def __init__(self, *values, random_values=()):
        self.values = deque(values)
        self.random_values = deque(random_values)
        self.calls: list[tuple[int, int]] = []

    def randint(self, a, b):
        self.calls.append((a, b))
        if not self.values:
            raise AssertionError(f"ScriptedRNG ran out of values (randint({a}, {b}))")
        v = self.values.popleft()
        if not a <= v <= b:
            raise AssertionError(f"scripted value {v} outside randint({a}, {b})")
        return v

    def random(self):
        return self.random_values.popleft() if self.random_values else 0.5

    def exhausted(self) -> bool:
        return not self.values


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
    monkeypatch.setattr(R, "_COMMON", None)
    monkeypatch.setattr(R, "_COMMON_OBJECTS", None)
    monkeypatch.setattr(R, "_COMMON_CREATURES", None)
    yield


@pytest.fixture(autouse=True)
def _fight(tmp_path, monkeypatch):
    """Every test plays in its own fight in tmp_path, and the CLI's default scratch fight is that folder too:
    whatever R.save() / R.save_pool() write lands there, never in the repo (sheets, data/logs/cli/, and fight.main()'s
    data/logs/<date>_<time>/, which goes under tmp_path/logs)."""
    folder = tmp_path / "fight"
    monkeypatch.setattr(R, "CLI_FIGHT", folder)
    if (F := sys.modules.get("fights.fight")) is not None:  # fight.main()'s new fights go under --logs (default LOG_DIR)
        monkeypatch.setattr(F, "LOG_DIR", tmp_path / "logs")
    R.open_fight(folder)
    yield folder
    R.close_fight()


def state_of(folder, name: str | None = None):
    """The fight state saved in `folder` (fight.state): one fighter's status, or the whole record."""
    data = json.loads((Path(folder) / R.STATE).read_text(encoding="utf-8"))
    return data if name is None else data["status"][name]


def saved_status(path) -> dict:
    """The status the open fight saved for the sheet in `path`, read back from its fight.state (not the sheet); a
    fighter it doesn't record (never saved, or reset) is fresh."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    state = R.FIGHT["dir"] / R.STATE
    status = state_of(R.FIGHT["dir"])["status"] if state.exists() else {}
    fid = Path(path).stem  # the fighter's id
    return status[fid] if fid in status else R.fresh_status(data)


@pytest.fixture
def make_char(tmp_path):
    """Write a sheet (a definition: no current_status) to tmp_path and return it loaded; `current` is laid over its
    status and saved in the open fight, so loading the file again gives it back. The file is `<name>.json`, so the
    fighter's id is its name (`file=` names another file: its stem is the id)."""

    def make(name="A", stats=None, actions=None, current=None, file=None, **extra):
        data = sheet(name, stats, actions, **extra)
        del data["current_status"]
        del data["_id"]
        path = tmp_path / (file or f"{name}.json")
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        c = R.load(str(path))
        if current:
            c["current_status"].update(copy.deepcopy(current))
            R.save(c)
        return c

    return make


@pytest.fixture
def pair(make_char):
    """Two fresh fighters at striking range."""
    a, b = make_char("A"), make_char("B")
    R.set_range(a, b, "striking")
    R.save(a)
    R.save(b)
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
