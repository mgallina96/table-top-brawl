"""The fight-invariants spec's scenarios, one turn each, checked with tests/invariants.py's checks; and the property
tests' profiles (test-suite: deterministic in CI, a failure reproducible from its blob)."""

from __future__ import annotations

import re

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from conftest import common
from fights.engine import dice as D
from fights.engine import paths
from fights.engine import resolve as R
from invariants import (
    HELD_FIELDS,
    check_fixtures,
    check_invariants,
    check_move_records,
    check_parts,
    check_sheets_unchanged,
    check_traps,
    fight,
    narrator_text,
    sheets_outside_status,
)


def Dice(*values, rest=5):
    """Faces(...) as the rules' dice."""
    return D.Dice(Faces(*values, rest=rest))


class Faces:
    """randint gives the queued values first (checked against the bounds), then `rest` (clamped to them)."""

    def __init__(self, *values, rest=5):
        self.values, self.rest = list(values), rest

    def randint(self, a, b):
        if self.values:
            v = self.values.pop(0)
            assert a <= v <= b, (v, a, b)
            return v
        return min(max(self.rest, a), b)

    def random(self):
        return 0.5


HIT = (10, 1)  # attack d10, defense d10


def act(**kw) -> dict:
    base = {"id": "test_hit", "name": "test hit", "category": "strike", "target": "opponent",
            "range": ["striking", "clinch"], "cost": 0, "attack": "STR", "defense": "AGI", "source": "common"}
    return {**base, **kw}


@pytest.fixture
def ground():
    saved = list(R.POOL)
    R.POOL[:] = []
    yield R.POOL
    R.POOL[:] = saved


def test_a_clinch_on_both_sheets(pair):
    a, b = pair
    ev = R.resolve(a, common("grab"), b, None, Dice(*HIT), [a, b])
    R.cleanup([a, b])
    assert R.get_range(a, b) == R.get_range(b, a) == "clinch"
    assert R.cell_dist(R.position(a), R.position(b)) == 1
    check_invariants([a, b], ev)


def test_killed(pair):
    a, b = pair
    cell = R.position(b)
    R.st(b)["hp"] = 1
    ev = R.resolve(a, act(damage="5d10"), b, None, Dice(*HIT, rest=10), [a, b])
    R.cleanup([a, b])
    assert R.dead(b) and R.position(b) is None
    assert R.st(b)["died_at"] == list(cell) and not R.blocking(R.default_grid(), cell)
    check_invariants([a, b], ev)


def test_the_holder_goes_down(make_char):
    a, b, c = make_char("A"), make_char("B"), make_char("C")
    R.set_range(a, b, "clinch")
    R.set_range(c, a, "striking")
    R.st(b).update(pinned_by="A", submission_progress=1, submission_hold={"by": "A"})
    R.st(b)["conditions"].update(pinned=None, prone=None)
    R.st(a)["hp"] = 1
    ev = R.resolve(c, act(damage="1d4"), a, None, Dice(*HIT, rest=4), [a, b, c])
    R.cleanup([a, b, c])
    assert not R.can_act(a)
    assert R.st(b)["pinned_by"] != "A" and "pinned" not in R.st(b)["conditions"]
    assert not R.st(b).get("submission_hold")
    check_invariants([a, b, c], ev)


def test_knocked_to_zero(pair):
    a, b = pair
    R.st(b)["hp"] = 1
    ev = R.resolve(a, act(damage="1d4"), b, None, Dice(*HIT, rest=1), [a, b])
    R.cleanup([a, b])
    assert R.st(b)["hp"] <= 0 and not R.dead(b)
    assert "down" in R.st(b)["conditions"] and not R.can_act(b)
    check_invariants([a, b], ev)


def test_two_bleeding_wounds(pair):
    a, b = pair
    for _ in range(2):
        ev = R.resolve(a, act(on_hit=["bleeding"]), b, None, Dice(*HIT, rest=1), [a, b])
        R.cleanup([a, b])
        check_invariants([a, b], ev)
    bleeding = R.st(b)["conditions"]["bleeding"]
    assert len(bleeding) == 2 and all(isinstance(t, int) and t >= 1 for t in bleeding)  # noqa: PLR2004


def test_picked_up_from_the_ground(make_char, ground):
    a, b = make_char("A"), make_char("B")
    R.set_range(a, b, "apart")
    chair = {"name": "chair", "tags": ["heavy", "swingable", "throwable"], "at": list(R.position(a))}
    ground.append(chair)
    ev = R.resolve(a, common("pick_up"), None, chair, Dice(), [a, b])
    R.cleanup([a, b])
    held = R.st(a)["holding"]
    assert held["name"] == "chair" and held["tags"] and set(held) <= HELD_FIELDS
    check_invariants([a, b], ev)


def test_a_flanked_attack(make_char):
    a, d, f = make_char("A"), make_char("D"), make_char("F")
    R.place(a, (2, 3), [])
    R.place(d, (3, 3), [a])
    R.place(f, (4, 3), [a, d])
    ev = R.resolve(a, common("jab"), d, None, Dice(5, 5, rest=1), [a, d, f],
                   sides={"A": "us", "F": "us", "D": "them"})
    parts = ev["attack_parts"]
    assert ev["flanked_by"] == "F"
    assert parts[0][0] == "d10" and any("flank" in name for name, _ in parts)
    assert sum(v for _, v in parts) == ev["attack_roll"]
    check_parts(ev)


def test_a_plate_goes_off_once(make_char):
    bar, plate = R.load_map(str(paths.MAPS / "bar.json")), (20, 1)
    a = make_char("Aida")
    R.place(a, (20, 2), [], bar)
    R.clear_traps()
    try:
        sprung = 0
        for cell in (plate, (20, 2), plate):
            before = R.save_traps()
            ev = R.resolve(a, common("guard"), None, None, Dice(6), [a], to=cell, grid=bar)
            check_traps(before, ev, bar)
            sprung += sum(1 for r in ev.get("terrain", []) if r.get("sprung"))
            if cell == plate and sprung == 1:
                assert not R.unrevealed(bar, plate)
        assert sprung == 1  # it went off once, and never again
    finally:
        R.clear_traps()


def test_shoved_at_a_blade_trap(make_char):
    a = make_char("A", stats={"STR": 10})
    trap = R.creature_sheet(R.creature_template("blade_trap"), "Blade trap 1")
    R.place(trap, (4, 4), [a, trap])
    R.place(a, (4, 5), [a, trap])
    fixtures = {id(trap): (4, 4)}
    for aid in ("shove", "grab", "tackle", "pin"):
        if R.why_not(common(aid), a, trap, set(), None, [a, trap]) is None:
            ev = R.resolve(a, common(aid), trap, None, Dice(*HIT), [a, trap])
            R.cleanup([a, trap])
            check_invariants([a, trap], ev)
        check_fixtures([a, trap], fixtures)
    assert R.position(trap) == (4, 4)
    assert "pinned" not in R.st(trap)["conditions"] and "clinch" not in R.st(trap)["range"].values()


def test_move_strike_step_away(make_char):
    a, b = make_char("A"), make_char("B")
    R.place(a, (2, 4), [])
    R.place(b, (5, 4), [a])
    jab, start = common("jab"), R.position(a)
    then = (4, 5)  # a step round B (stepping out of reach takes a disengage)
    assert then in R.then_reach(jab, a, b, (4, 4), [a, b], sides=None)
    assert R.why_not(jab, a, b, set(), None, [a, b], to=(4, 4), then=then) is None
    ev = R.resolve(a, jab, b, None, Dice(5, 5, rest=1), [a, b], to=(4, 4), then=then)
    assert ev["moved"]["from"] == list(start)
    assert ev["moved_after"]["from"] == ev["moved"]["to"] == [4, 4]
    assert ev["moved_after"]["to"] == list(R.position(a)) == list(then)
    check_move_records(ev, a, start)


def test_a_whole_fight_changes_only_the_status(make_char):
    chars = [make_char("A", stats={"STR": 7}), make_char("B", stats={"AGI": 7})]
    before = sheets_outside_status(chars)
    fight(chars, 3)
    check_sheets_unchanged(chars, before)


def test_a_hit_with_damage_says_no_number(pair):
    a, b = pair
    ev = R.resolve(a, act(damage="1d4", on_hit=["dazed"]), b, None, Dice(*HIT, rest=3), [a, b])
    R.cleanup([a, b])
    assert ev["summary"].endswith(".") and not re.search(r"\d", narrator_text(ev, [a, b]))
    check_invariants([a, b], ev)


# --------------------------------------------------------------------------- the profiles


def test_the_ci_profile_is_deterministic():
    ci = settings.get_profile("ci")
    assert ci.derandomize and ci.database is None and ci.print_blob and ci.deadline is None
    assert settings.get_profile("dev").deadline is None


def played(runs: list) -> None:
    """A tiny property run under the ci profile, recording every example it plays."""

    @settings(settings.get_profile("ci"), max_examples=5, suppress_health_check=[HealthCheck.function_scoped_fixture])
    @given(st.lists(st.integers(1, 10), min_size=1, max_size=5))
    def roll(dice):
        runs.append(tuple(dice))

    roll()


def test_the_same_run_twice_in_ci():
    first, second = [], []
    played(first)
    played(second)
    assert first == second and first


def test_a_failure_is_reproducible():
    @settings(settings.get_profile("ci"), max_examples=20, suppress_health_check=list(HealthCheck))
    @given(st.integers(1, 10))
    def broken(d):
        assert d < 5  # noqa: PLR2004

    with pytest.raises(AssertionError) as err:
        broken()
    notes = "\n".join(getattr(err.value, "__notes__", []))
    assert "broken(" in notes and "d=5" in notes  # the shrunk example
    assert "@reproduce_failure" in notes  # and the blob that replays it
