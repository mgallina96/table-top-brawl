"""Property-based fights (hypothesis): random legal fights whose every choice and every die is a hypothesis draw,
with every invariant of tests/invariants.py (openspec/specs/fight-invariants) checked after every turn. A failure
shrinks to the shortest fight with the lowest dice and the first options, printed draw by draw.

The fighters are built in memory (synthetic sheets with drawn stats, copies of the fixture roster, creatures from
their templates): nothing writes a sheet or a fight folder, and every example starts a new state (an empty ground, no
trap spent). Profiles (tests/conftest.py): `dev` locally, `ci` (derandomized) in CI; replay a CI failure with the
@reproduce_failure line it prints, or rerun locally with HYPOTHESIS_PROFILE=ci for CI's examples."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from conftest import BASE_STATS, sheet
from fights.engine import dice as D
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine.state import copy_status
from invariants import COMPEL_FIRST, COMPELS, GRAPPLE, SHEETS, play, start

MAX_TURNS = 60  # short fights: shrinking needs them, and most invariants break early when they break
TAGS = ["blinding", "open", "wall"]
ROSTER = {json.loads(Path(p).read_text(encoding="utf-8"))["name"]: p for p in SHEETS}
MAPS = {
    name: R.load_map(str(paths.DATA / "maps" / f"{name}.json"))
    for name in ("arena", "bar", "pit_arena", "warehouse", "alley", "park")
}
# where a fight on a big map is played (within 6 cells of the cell): the bar's room and its back door (the hidden
# plate), the pit, the warehouse's north loading door, the alley, the park
AROUND = {
    "bar": (6, 8),
    "bar_back": (20, 2),
    "pit_arena": (14, 8),
    "warehouse": (24, 5),
    "alley": (12, 4),
    "park": (19, 8),
}

# The autouse `_fight` fixture (conftest.py) is function-scoped, so hypothesis would warn that it isn't reset
# between examples: these tests never touch the fight folder (nothing is saved), and every example plays on a state
# of its own, so there is nothing to reset. A whole fight is one example, so drawing it is "slow" and
# "large" by hypothesis's measure of plain data generation: the turn count (MAX_TURNS) bounds it instead.
SUPPRESSED = [HealthCheck.function_scoped_fixture, HealthCheck.too_slow, HealthCheck.data_too_large]


def fights(examples: int) -> settings:
    """The settings of a property fight test: `examples` fights (on top of the profile), the health checks above
    suppressed."""
    return settings(max_examples=examples, suppress_health_check=SUPPRESSED)


# --------------------------------------------------------------------------- dice and choices from hypothesis


class HypothesisDice(D.Dice):
    """The dice as hypothesis draws, labelled by roll ("attack d10 for B"): shrinking lowers the rolls along with
    the choices, and a failing example prints its rolls by name."""

    def __init__(self, data):
        super().__init__()
        self.data = data

    def draw(self, name: str, who: dict | None, sides: int) -> int:
        self.draws += 1
        return self.data.draw(st.integers(1, sides), label=f"{name} d{sides} for {D.who_name(who)}")

    def tiebreak(self, name: str, who: dict | None) -> float:
        D.check_name(name)
        return self.data.draw(st.floats(0, 1, exclude_max=True), label=f"{name} tie-break for {D.who_name(who)}")


class Pick:
    """A drawn index, printed as what it picks (the failing example reads as a fight, not a list of indices)."""

    def __init__(self, i: int, text: str):
        self.i, self.text = i, text

    def __repr__(self) -> str:
        return self.text


def describe(x) -> str:
    """A short name for a choice: an option (action, target, object, compel target), a cell, an object."""
    if isinstance(x, tuple) and len(x) == 4 and isinstance(x[0], dict):  # noqa: PLR2004  an option
        a, t, obj, ct = x
        text = a["id"] + (f" -> {t}" if t else "")
        text += f" with the {obj['name']}" if obj else ""
        return text + (f" onto {ct}" if ct else "")
    if isinstance(x, dict):
        return x.get("name") or x.get("id") or "?"
    return repr(x)


class DrawChooser:
    """Every random decision of the loop (tests/invariants.py) as a hypothesis draw. A choice shrinks to the first
    item, a chance to False (no move first, no move after, any option rather than a hostile one)."""

    def __init__(self, data):
        self.data = data

    def choice(self, seq, label: str = ""):
        seq = list(seq)
        pick = self.data.draw(st.sampled_from([Pick(i, describe(x)) for i, x in enumerate(seq)]), label=label)
        return seq[pick.i]

    def chance(self, p: float, label: str = "") -> bool:
        cut = 100 - round(100 * p)
        return self.data.draw(st.integers(0, 99).map(lambda v: v >= cut), label=label)

    def sample(self, seq, k: int, label: str = "") -> list:
        order = self.data.draw(st.permutations(range(len(seq))), label=label)
        return [seq[i] for i in order[:k]]


# --------------------------------------------------------------------------- scenes

STATS = st.fixed_dictionaries({k: st.integers(1, 10) for k in BASE_STATS})


def synthetic(data, name: str, actions: list | None = None) -> dict:
    """An in-memory sheet with drawn stats (1-10) and the common pool (plus `actions`)."""
    return sheet(name, data.draw(STATS, label=f"{name}'s stats"), actions)


def roster(data, taken: set) -> dict | None:
    """An in-memory copy of a fixture roster sheet nobody in the scene is yet (read, never written), or None."""
    names = sorted(set(ROSTER) - taken)
    if not names:
        return None
    name = data.draw(st.sampled_from(names), label="from the roster")
    c = json.loads(Path(ROSTER[name]).read_text(encoding="utf-8"))
    c["_id"] = Path(ROSTER[name]).stem  # as R.load() gives it: the stem, not the name
    return c


def fighters(data, low: int = 2, high: int = 4) -> list[dict]:
    """`low` to `high` fighters, each synthetic or from the fixture roster."""
    chars = []
    for n in range(data.draw(st.integers(low, high), label="fighters")):
        c = roster(data, {x["name"] for x in chars}) if data.draw(st.booleans(), label="from the roster") else None
        chars.append(c or synthetic(data, "ABCD"[n]))
    return chars


def creature(cid: str, name: str) -> dict:
    """An in-memory instance of a common creature template."""
    return R.creature_sheet(R.creature_template(cid), name)


def env_of(data) -> set:
    return set(data.draw(st.sets(st.sampled_from(TAGS)), label="scene tags"))


def run(data, chars: list[dict], *, grid: str = "arena", around=None, prefer=None, arrange=None) -> int:
    """Play the fight on in-memory sheets in a new state (`arrange` sets it up: state -> state), every invariant
    checked after every turn."""
    dice = HypothesisDice(data)
    state = start(chars, MAPS[grid])
    if arrange is not None:
        state = arrange(state)
    turns, _ = play(
        state,
        [R.fid(c) for c in chars],
        dice,
        DrawChooser(data),
        env=env_of(data),
        max_turns=MAX_TURNS,
        prefer=prefer,
        around=around,
    )
    return turns


# --------------------------------------------------------------------------- the properties


@fights(25)
@given(st.data())
def test_fights_on_the_arena_keep_the_invariants(data):
    """Two to four fighters, synthetic or from the roster, on the arena."""
    run(data, fighters(data))


@fights(10)
@given(st.data())
def test_fights_with_uuid_ids_keep_the_invariants(data):
    """fight-invariants, "Random fights with uuid-named sheets": every fighter's id a uuid (as a sheet in a uuid-named
    file gets), so a reference that is a name and not an id can't pass check_refs()."""
    chars = fighters(data)
    for c in chars:
        c["_id"] = str(uuid.UUID(int=data.draw(st.integers(0, 2**122), label="id")))
    if len({R.fid(c) for c in chars}) == len(chars):
        run(data, chars)


def terrain_fight(data, maps: list[str]) -> None:
    where = data.draw(st.sampled_from(maps), label="map")
    grid = "bar" if where == "bar_back" else where
    run(data, fighters(data, 2, 4), grid=grid, around=AROUND[where])


@fights(10)
@given(st.data())
def test_fights_on_terrain_and_traps_keep_the_invariants(data):
    """The bar (slow chairs and crowds, crossable tables, glass, the fireplace, the hidden plate by the back door) and
    the pit (spikes)."""
    terrain_fight(data, ["bar", "bar_back", "pit_arena"])


@pytest.mark.slow
@fights(60)
@given(st.data())
def test_fights_on_every_map_keep_the_invariants(data):
    """Every fixture map with terrain, more examples: the bar, the pit, the warehouse, the alley, the park."""
    terrain_fight(data, sorted(AROUND))


@fights(10)
@given(st.data())
def test_grapple_fights_keep_the_invariants(data):
    """Biased towards pins, holds, rescues and shaking people awake, A already holding B down and C next to A."""
    a, b, c, d = (synthetic(data, n) for n in "ABCD")

    def arrange(state):
        state = R.set_range(R.set_range(state, R.fid(a), R.fid(b), "clinch"), R.fid(c), R.fid(a), "striking")
        state = R.grapple(state, "pin", R.fid(a), R.fid(b))
        pinned = copy_status(state.fighters[R.fid(b)])
        pinned["conditions"].update(prone=None)
        return state.with_status(R.fid(b), pinned)

    run(data, [a, b, c, d], prefer=GRAPPLE, arrange=arrange)


@fights(10)
@given(st.data())
def test_compel_fights_keep_the_invariants(data):
    """Everyone has the three compel moves (each target mode and fallback) and prefers them."""
    chars = [synthetic(data, n, COMPELS) for n in "ABC"]
    run(
        data, chars, prefer=COMPEL_FIRST, arrange=lambda s: R.set_range(s, R.fid(chars[0]), R.fid(chars[1]), "striking")
    )


@fights(10)
@given(st.data())
def test_pack_fights_keep_the_invariants(data):
    """Two people against wolves and a guard dog: instances of one template, whose names are their identities."""
    chars = [synthetic(data, "P"), synthetic(data, "Q")]
    wolves = data.draw(st.integers(1, 3), label="wolves")
    chars += [creature("wolf", f"Wolf {n}") for n in range(1, wolves + 1)]
    if data.draw(st.booleans(), label="a guard dog"):
        chars.append(creature("guard_dog", "Guard dog 1"))
    run(data, chars, arrange=lambda s: R.set_range(s, R.fid(chars[0]), R.fid(chars[2]), "striking"))


@fights(10)
@given(st.data())
def test_blade_trap_fights_keep_the_invariants(data):
    """Fighters grappling round a blade trap in the middle of the room, someone starting next to it: it swings, is
    hit back, and is never moved, pinned or clinched."""
    chars = [synthetic(data, n) for n in "ABC"]
    trap = creature("blade_trap", "Blade trap 1")
    run(
        data,
        [*chars, trap],
        prefer=GRAPPLE,
        around=(4, 4),
        arrange=lambda s: R.place(R.place(s, R.fid(trap), (4, 4)), R.fid(chars[0]), (4, 5)),
    )
