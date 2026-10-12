"""Randomized whole fights: random legal actions until the fight is over, checking state invariants after
every turn. Runs on in-memory copies of the real sheets (never saved) plus synthetic fighters."""

from __future__ import annotations

import copy
import glob
import json
import random
from pathlib import Path

import pytest

import resolve as R

ROOT = Path(R.__file__).resolve().parent
SHEETS = sorted(glob.glob(str(ROOT / "fighters" / "*.json")))
OBJECTS = [
    {"name": "beer bottle", "tags": ["light", "swingable", "throwable", "breakable"]},
    {"name": "chair", "tags": ["heavy", "swingable", "throwable"]},
    {"name": "broken glass", "tags": ["light", "swingable", "sharp"]},
    {"name": "ashtray", "tags": ["light", "throwable"]},
]


def fresh(path: str) -> dict:
    c = json.loads(Path(path).read_text(encoding="utf-8"))
    c["current_status"] = copy.deepcopy(c["starting_status"])
    c["current_status"]["range"] = {}
    return c


def check_invariants(chars: list[dict], ev: dict):
    by = {c["name"]: c for c in chars}
    for c in chars:
        s = R.st(c)
        assert 0 <= s["stamina"] <= s["max_stamina"], (c["name"], s["stamina"])
        assert s["hp"] <= s["max_hp"]
        for k, v in s["conditions"].items():
            assert k in R.CONDITIONS
            if k == "bleeding":
                assert (
                    isinstance(v, list)
                    and v
                    and all(isinstance(t, int) and t >= 1 for t in v)
                ), (k, v)
            else:
                assert v is None or (isinstance(v, int) and v >= 1), (k, v)
        assert ("down" in s["conditions"]) == (s["hp"] <= 0), (
            c["name"],
            s["hp"],
            s["conditions"],
        )
        if "wounded" in s["conditions"]:
            assert s.get("knockdowns", 0) >= 1 or R.dead(c)
        for other in chars:
            if other is not c:
                assert R.get_range(c, other) == R.get_range(other, c)
        if s.get("pinned_by"):
            assert "pinned" in s["conditions"]
            assert R.get_range(c, by[s["pinned_by"]]) == "clinch"
        if s["holding"] is not None:
            assert (
                {"name", "tags"}
                <= set(s["holding"])
                <= {
                    "name",
                    "tags",
                    "requires",
                    "damage",
                    "damage_stat",
                    "bleeds",
                    "range_mod",
                }
            )
    assert ev["beat"].endswith(".")
    json.dumps(ev)


def fight(chars: list[dict], seed: int, max_turns=300) -> int:
    rng = random.Random(seed)
    env = {"wall", "blinding"} if seed % 2 else set()
    order = sorted(
        chars,
        key=lambda c: (rng.randint(1, 10) + R.initiative_of(c), rng.random()),
        reverse=True,
    )
    turns, i = 0, 0
    while turns < max_turns:
        alive = [c for c in chars if not R.dead(c)]
        if len(alive) <= 1 or not any(R.st(c)["hp"] > 0 for c in chars):
            break
        actor = order[i % len(order)]
        i += 1
        if R.st(actor)["hp"] <= 0:
            continue
        options = []
        for a in R.all_actions(actor):
            obj = rng.choice(OBJECTS) if a.get("picks_up") else None
            if a.get("target", "opponent") == "self":
                if R.why_not(a, actor, None, env, obj) is None:
                    options.append((a, None, obj))
            else:
                for t in chars:
                    if t is not actor and R.why_not(a, actor, t, env, obj) is None:
                        options.append((a, t, obj))
        assert options, (
            f"{actor['name']} has no legal action (wait should always be legal)"
        )
        # prefer doing something to an opponent, so fights finish
        hostile = [o for o in options if o[1] is not None and o[0]["id"] != "help"]
        a, t, obj = rng.choice(hostile if hostile and rng.random() < 0.8 else options)
        ev = R.resolve(actor, a, t, obj, rng)
        check_invariants(chars, ev)
        turns += 1
    return turns


@pytest.mark.skipif(len(SHEETS) < 2, reason="needs fighter sheets")
@pytest.mark.parametrize("seed", range(40))
def test_random_duel_with_real_sheets(seed):
    rng = random.Random(1000 + seed)
    chars = [fresh(p) for p in rng.sample(SHEETS, 2)]
    fight(chars, seed)


@pytest.mark.skipif(len(SHEETS) < 3, reason="needs fighter sheets")
@pytest.mark.parametrize("seed", range(20))
def test_random_brawl_with_real_sheets(seed):
    rng = random.Random(2000 + seed)
    chars = [fresh(p) for p in rng.sample(SHEETS, min(4, len(SHEETS)))]
    fight(chars, seed)


@pytest.mark.parametrize("seed", range(20))
def test_random_duel_synthetic(make_char, seed):
    chars = [
        make_char("A", stats={"STR": 8, "TEC": 6}),
        make_char("B", stats={"AGI": 8, "WIT": 7}),
    ]
    fight(chars, seed)


def test_fights_tend_to_finish(make_char):
    """Not a hard rule of the engine, but random duels should usually end within 300 turns."""
    finished = 0
    for seed in range(10):
        chars = [make_char(f"A{seed}"), make_char(f"B{seed}")]
        fight(chars, seed)
        if sum(not R.dead(c) for c in chars) <= 1 or not any(
            R.st(c)["hp"] > 0 for c in chars
        ):
            finished += 1
    assert finished >= 5
