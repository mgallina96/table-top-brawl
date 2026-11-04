"""Seeded random fights that check coverage: the rules, moves and terrain random legal fights reach (flags seen,
traps sprung, fights finish). The invariants they check after every turn, and the loop itself, live in
tests/invariants.py (shared with the property tests of test_properties.py)."""

from __future__ import annotations

import json
import random
import re
from collections import Counter

import pytest

from fights.engine import paths
from fights.engine import resolve as R
from invariants import COMPEL_FIRST, COMPELS, GRAPPLE, fight, narrator_text
from conftest import only, use_grid, rec, put

ROOT = paths.ROOT


WAREHOUSE = R.load_map(str(paths.DATA / "maps" / "warehouse.json"))


@pytest.mark.slow
def test_warehouse_brawls_tell_the_moves(make_char):
    seen: Counter = Counter()
    for seed in range(12):
        chars = [make_char(f"{n}{seed}", stats={"STR": 6, "TEC": 6}) for n in "ABCD"]
        fight(chars, seed, max_turns=120, seen=seen, grid=WAREHOUSE, around=(24, 5))
    for how in ("close", "over", "back_off", "exit"):
        assert seen["moved " + how], f"never saw a '{how}' move: {dict(seen)}"


BAR = R.load_map(str(paths.DATA / "maps" / "bar.json"))


@pytest.mark.slow
def test_bar_brawls_reach_the_terrain(make_char):
    seen: Counter = Counter()
    for seed in range(16):
        chars = [make_char(f"{n}{seed}", stats={"STR": 6, "AGI": 3}) for n in "ABCD"]
        fight(chars, seed, max_turns=120, seen=seen, grid=BAR, around=(6, 8))
    for key in ("terrain enter", "moved climb", "used shove"):
        assert seen[key], f"never saw '{key}': {dict(seen)}"


def test_bar_brawls_by_the_back_door_spring_the_plate(make_char):
    """Round the back room, where the hidden pressure plate lies one cell inside the back door: it springs once,
    stays revealed, never fires again (check_traps()), and the narration of it carries no digits."""
    seen: Counter = Counter()
    for seed in range(12):
        chars = [make_char(f"{n}{seed}", stats={"STR": 6, "AGI": 3}) for n in "ABCD"]
        fight(chars, seed, max_turns=80, seen=seen, grid=BAR, around=(20, 2))
    assert seen["trap sprung"], f"the plate never went off: {dict(seen)}"


@pytest.mark.slow
def test_pit_brawls_reach_the_spikes(make_char):
    """In the pit, someone ends up on the spikes: walked into, shoved onto, or caught there at the end of a turn."""
    seen: Counter = Counter()
    grid = R.load_map(str(paths.DATA / "maps" / "pit_arena.json"))
    for seed in range(12):
        chars = [make_char(f"{n}{seed}", stats={"STR": 6, "AGI": 4}) for n in "ABCD"]
        fight(chars, seed, max_turns=100, seen=seen, grid=grid, around=(14, 8))
    assert seen["terrain enter"] or seen["terrain shoved"] or seen["terrain stay"], dict(seen)


def test_feature_names_are_removed_before_the_check(make_char, tmp_path):
    """A map may name a feature with "turn" in it: the check removes the map's names first."""
    path = tmp_path / "gate.json"
    path.write_text(
        json.dumps(
            {
                "name": "Gate",
                "rows": ["#######", "#.....#", "#.....#", "###T###"],
                "legend": {
                    "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
                    "T": {"name": "the turn", "tags": ["exit"]},
                },
            }
        ),
        encoding="utf-8",
    )
    grid = R.load_map(path)
    a, b = make_char("Marco"), make_char("Dario")
    R.place_scene(a, (1, 1), [], grid)
    R.place_scene(b, (5, 1), [a], grid)
    wait = next(x for x in R.all_actions(a) if x["id"] == "wait")
    use_grid(a.session, grid)
    ev = rec(a.session.resolve(R.Command(actor=a, action=wait, others=[a, b], to=(3, 2)), random.Random(1)))
    assert ev["summary"].startswith("Marco makes for the turn.")
    assert not re.search(r"\bturns?\b", narrator_text(ev, [a, b], grid))


def test_fights_tend_to_finish(make_char):
    """Not a hard rule of the engine, but random duels should usually end within 300 turns."""
    finished = 0
    for seed in range(10):
        chars = [make_char(f"A{seed}"), make_char(f"B{seed}")]
        fight(chars, seed)
        if sum(not R.dead(c) for c in chars) <= 1 or not any(R.st(c)["hp"] > 0 for c in chars):
            finished += 1
    assert finished >= 5


@pytest.mark.slow
def test_grapple_heavy_brawls_reach_the_submission_rules(make_char):
    """Biased towards pins, holds, rescues and shaking people awake, starting with A already holding B down
    (C next to A), so the invariants above (a holder who can't act has let go, locks live inside the clinch,
    unconscious means HP above 0) see real use."""
    seen: Counter = Counter()
    for seed in range(40):
        a, b, c, d = (make_char(f"{n}{seed}", stats={"STR": 6, "TEC": 9, "END": 3}) for n in "ABCD")
        only(a, b, c, d)
        a.session.set_range(a, b, "clinch")
        R.set_range_scene(c, a, "striking", [b, d])  # B is already on a cell: C goes elsewhere
        put(b, pinned_by=a["name"])
        R.st(b)["conditions"].update(prone=None)
        fight([a, b, c, d], seed, prefer=GRAPPLE, seen=seen)
    for key in ("unconscious", "woke_up", "released", "submission_locked", "used choke", "used scramble_up"):
        assert seen[key], f"never saw '{key}': {dict(seen)}"


@pytest.mark.slow
def test_compel_heavy_brawls_reach_the_compulsion_rules(make_char):
    """Everyone has the three compel moves and prefers them, so compelled fighters (forced targets, lost turns,
    resist checks, damage breaking it) are exercised against the invariants."""
    seen: Counter = Counter()
    for seed in range(30):
        chars = [make_char(f"{n}{seed}", stats={"WIT": 8, "STR": 6}, actions=COMPELS) for n in "ABC"]
        R.set_range_scene(chars[0], chars[1], "striking")
        fight(chars, seed, prefer=COMPEL_FIRST, seen=seen)
    for key in ("compelled", "shook_off", "used goad", "used turn_them", "used freeze"):
        assert seen[key], f"never saw '{key}': {dict(seen)}"


@pytest.mark.slow
def test_pack_brawls_with_spawned_creatures(make_char, tmp_path):
    """Two people against three wolves and a guard dog: separate instances of the same template fighting at
    once (names are identities: ranges, pins and compulsions must never mix them up)."""
    seen: Counter = Counter()
    for seed in range(20):
        den = tmp_path / f"fight{seed}"
        chars = [make_char(f"P{seed}"), make_char(f"Q{seed}", stats={"STR": 7})]
        chars += [chars[0].session.join(c) for c in R.spawn_creature("wolf", den, [c["name"] for c in chars], count=3)]
        chars += [chars[0].session.join(c) for c in R.spawn_creature("guard_dog", den, [c["name"] for c in chars])]
        assert len({c["name"] for c in chars}) == len(chars)
        R.set_range_scene(chars[0], chars[2], "striking")
        fight(chars, seed, seen=seen)
    for key in ("used bite", "used lunge", "used maul", "used latch_on", "down"):
        assert seen[key], f"never saw '{key}': {dict(seen)}"


def test_brawls_round_a_blade_trap(make_char, tmp_path):
    """Three fighters, grappling when they can, around a blade trap in the middle of the room: it swings at whoever
    stands next to it, is hit back, and is never moved, pinned or clinched."""
    seen: Counter = Counter()
    for seed in range(12):
        den = tmp_path / f"fight{seed}"
        chars = [make_char(f"{n}{seed}", stats={"STR": 7, "TEC": 6}) for n in "ABC"]
        (trap,) = [chars[0].session.join(c) for c in R.spawn_creature("blade_trap", den, [c["name"] for c in chars])]
        R.place_scene(trap, (4, 4), chars + [trap])
        R.place_scene(chars[0], (4, 5), chars + [trap])  # someone starts next to it
        fight(chars + [trap], seed, prefer=GRAPPLE, seen=seen, around=(4, 4))
    assert seen["used swing"], dict(seen)
