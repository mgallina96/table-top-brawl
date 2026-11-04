"""The fight-invariants spec's scenarios, one turn each, checked with tests/invariants.py's checks; and the property
tests' profiles (test-suite: deterministic in CI, a failure reproducible from its blob)."""

from __future__ import annotations

import re

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from conftest import use_grid, ScriptedDice, always, common, set_traps, Ground, rec, put, action
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine.steps.migrate import migrate_action
from invariants import (
    HELD_FIELDS,
    check_fixtures,
    check_chars,
    check_move_records,
    check_parts,
    check_defs_unchanged,
    check_traps,
    fight,
    narrator_text,
    defs_outside,
)


def faces(script=None, rest=5):
    """Named rolls from `script` first, then `rest` on every other die (clamped to it)."""
    return ScriptedDice(script or {}, otherwise=rest)


HIT = {"attack": 10, "defense": 1}


def act(**kw) -> dict:
    return action(**kw)


@pytest.fixture
def ground(fight):
    return Ground(fight)


def test_a_clinch_on_both_sheets(pair):
    a, b = pair
    ev = rec(a.session.resolve(R.Command(actor=a, action=common("grab"), target=b, others=[a, b]), faces(HIT)))
    R.cleanup_scene([a, b])
    assert R.band_between(a, b) == R.band_between(b, a) == "clinch"
    assert R.cell_dist(R.position(a), R.position(b)) == 1
    check_chars([a, b], ev)


def test_killed(pair):
    a, b = pair
    cell = R.position(b)
    R.st(b)["hp"] = 1
    ev = rec(
        a.session.resolve(R.Command(actor=a, action=act(damage="5d10"), target=b, others=[a, b]), faces(HIT, rest=10))
    )
    R.cleanup_scene([a, b])
    assert R.dead(b) and R.position(b) is None
    assert R.st(b)["died_at"] == list(cell) and not R.blocking(R.default_grid(), cell)
    check_chars([a, b], ev)


def test_the_holder_goes_down(make_char):
    a, b, c = make_char("A"), make_char("B"), make_char("C")
    a.session.set_range(a, b, "clinch")
    R.set_range_scene(c, a, "striking", [b])
    put(b, pinned_by="A", submission_progress=1, submission_hold={"by": "A"})
    R.st(b)["conditions"].update(prone=None)
    R.st(a)["hp"] = 1
    ev = rec(
        c.session.resolve(R.Command(actor=c, action=act(damage="1d4"), target=a, others=[a, b, c]), faces(HIT, rest=4))
    )
    R.cleanup_scene([a, b, c])
    assert not R.can_act(a)
    assert R.pinned_by(b) != "A" and not R.has(b, "pinned")
    assert not R.hold_lock(b)
    check_chars([a, b, c], ev)


def test_knocked_to_zero(pair):
    a, b = pair
    R.st(b)["hp"] = 1
    ev = rec(
        a.session.resolve(R.Command(actor=a, action=act(damage="1d4"), target=b, others=[a, b]), faces(HIT, rest=1))
    )
    R.cleanup_scene([a, b])
    assert R.st(b)["hp"] <= 0 and not R.dead(b)
    assert "down" in R.st(b)["conditions"] and not R.can_act(b)
    check_chars([a, b], ev)


def test_two_bleeding_wounds(pair):
    a, b = pair
    for _ in range(2):
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=act(on_hit=["bleeding"]), target=b, others=[a, b]), faces(HIT, rest=1)
            )
        )
        R.cleanup_scene([a, b])
        check_chars([a, b], ev)
    bleeding = R.st(b)["conditions"]["bleeding"]
    assert len(bleeding) == 2 and all(isinstance(t, int) and t >= 1 for t in bleeding)  # noqa: PLR2004


def test_picked_up_from_the_ground(make_char, ground):
    a, b = make_char("A"), make_char("B")
    R.set_range_scene(a, b, "apart")
    chair = {"name": "chair", "tags": ["heavy", "swingable", "throwable"], "at": list(R.position(a))}
    ground.append(chair)
    ev = rec(a.session.resolve(R.Command(actor=a, action=common("pick_up"), object=chair, others=[a, b]), faces()))
    R.cleanup_scene([a, b])
    held = R.st(a)["holding"]
    assert held["name"] == "chair" and held["tags"] and set(held) <= HELD_FIELDS
    check_chars([a, b], ev)


def test_a_flanked_attack(make_char):
    a, d, f = make_char("A"), make_char("D"), make_char("F")
    R.place_scene(a, (2, 3), [])
    R.place_scene(d, (3, 3), [a])
    R.place_scene(f, (4, 3), [a, d])
    a.session.set_sides({"A": "us", "F": "us", "D": "them"})
    ev = rec(
        a.session.resolve(
            R.Command(actor=a, action=common("jab"), target=d, others=[a, d, f]),
            faces({"attack": 5, "defense": 5}, rest=1),
        )
    )
    parts = ev["attack_parts"]
    assert ev["flanked_by"] == "F"
    assert parts[0][0] == "d10" and any("flank" in name for name, _ in parts)
    assert sum(v for _, v in parts) == ev["attack_roll"]
    check_parts(ev)


def test_a_plate_goes_off_once(make_char, fight):
    bar, plate = R.load_map(str(paths.MAPS / "bar.json")), (20, 1)
    a = make_char("Aida")
    R.place_scene(a, (20, 2), [], bar)
    set_traps(fight)
    try:
        sprung = 0
        for cell in (plate, (20, 2), plate):
            before = fight.state.traps
            use_grid(a.session, bar)
            ev = rec(
                a.session.resolve(
                    R.Command(actor=a, action=common("guard"), others=[a], to=cell), faces({"cell_check": always(6)})
                )
            )
            check_traps(before, ev, fight.state.traps, bar)
            sprung += sum(1 for r in ev.get("terrain", []) if r.get("sprung"))
            if cell == plate and sprung == 1:
                assert not R.unrevealed(bar, plate)
        assert sprung == 1  # it went off once, and never again
    finally:
        set_traps(fight)


def test_shoved_at_a_blade_trap(make_char):
    a = make_char("A", stats={"STR": 10})
    trap = a.session.join(R.creature_sheet(R.creature_template("blade_trap"), "Blade trap 1"))
    R.place_scene(trap, (4, 4), [a, trap])
    R.place_scene(a, (4, 5), [a, trap])
    fixtures = {R.fid(trap): (4, 4)}
    for aid in ("shove", "grab", "tackle", "pin"):
        if (
            R.why_not(a.session.state, R.Command(actor=a, action=common(aid), target=trap, others=[a, trap], env=set()))
            is None
        ):
            ev = rec(
                a.session.resolve(R.Command(actor=a, action=common(aid), target=trap, others=[a, trap]), faces(HIT))
            )
            a.session.cleanup()
            check_chars([a, trap], ev)
        check_fixtures([a, trap], fixtures)
    assert R.position(trap) == (4, 4)
    assert not R.has(trap, "pinned") and not R.clinched(trap)


def test_move_strike_step_away(make_char):
    a, b = make_char("A"), make_char("B")
    R.place_scene(a, (2, 4), [])
    R.place_scene(b, (5, 4), [a])
    jab, start = common("jab"), R.position(a)
    then = (4, 5)  # a step round B (stepping out of reach takes a disengage)
    assert then in R.then_reach(jab, a, b, (4, 4), [a, b], sides=None)
    assert (
        R.why_not(
            a.session.state, R.Command(actor=a, action=jab, target=b, others=[a, b], to=(4, 4), then=then, env=set())
        )
        is None
    )
    ev = rec(
        a.session.resolve(
            R.Command(actor=a, action=jab, target=b, others=[a, b], to=(4, 4), then=then),
            faces({"attack": 5, "defense": 5}, rest=1),
        )
    )
    assert ev["moved"]["from"] == list(start)
    assert ev["moved_after"]["from"] == ev["moved"]["to"] == [4, 4]
    assert ev["moved_after"]["to"] == list(R.position(a)) == list(then)
    check_move_records(ev, a, start)


def test_a_whole_fight_changes_only_the_status(make_char):
    chars = [make_char("A", stats={"STR": 7}), make_char("B", stats={"AGI": 7})]
    session = chars[0].session
    before = defs_outside(session.state)
    fight(chars, 3)
    check_defs_unchanged(session.state, before)


def test_a_hit_with_damage_says_no_number(pair):
    a, b = pair
    ev = rec(
        a.session.resolve(
            R.Command(actor=a, action=act(damage="1d4", on_hit=["dazed"]), target=b, others=[a, b]), faces(HIT, rest=3)
        )
    )
    R.cleanup_scene([a, b])
    assert ev["summary"].endswith(".") and not re.search(r"\d", narrator_text(ev, [a, b]))
    check_chars([a, b], ev)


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
