"""The outcomes of every fixture action, frozen (v2-effect-steps): recorded on the commit before the engine moved to
effect steps, never updated by the change that moves it. Whatever runs the actions, the same dice give the same events
and the same state afterwards.

Two parts: every action of `tests/fixtures/data/` (the common pool, the creature files, the sheets), set up by
`balance.scenario()` against every-stat-5 baselines and resolved with seeds 0-19 (one digest per seed, plus the event
types of seed 0 to see what a mismatch is about), and a few hand-made scenes the sweep does not reach, played on
scripted dice and snapshotted whole (events and the state after)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from syrupy.extensions.json import JSONSnapshotExtension

from conftest import ScriptedDice, action, clinch, common, pin, use_grid
from fights.engine import balance as B
from fights.engine import dice as D
from fights.engine import paths
from fights.engine import resolve as R

SEEDS = range(20)
MAPS = paths.DATA / "maps"


@pytest.fixture
def snapshot_json(snapshot):
    return snapshot.use_extension(JSONSnapshotExtension)


def _plain(o: object) -> object:
    if isinstance(o, (set, frozenset)):
        return sorted(o, key=repr)
    return str(o)


def dump(o: object) -> str:
    """Canonical JSON text of anything the engine hands out (sets sorted, other odd values as text)."""
    return json.dumps(o, sort_keys=True, default=_plain)


# status keys added after the freeze (ai-attitudes, fighter-soil, map-3d-ragdoll, torn-clothes): not what the steps do
LATER_KEYS = ("provoked_by", "soil", "fell", "rips")


def after(state) -> dict:
    """What a state holds after a turn: every status (but LATER_KEYS), the ground, the relations, the traps."""
    return {
        "fighters": {i: {k: v for k, v in s.items() if k not in LATER_KEYS} for i, s in state.fighters.items()},
        "present": sorted(state.present),
        "ground": [dict(o) for o in state.ground],
        "grapples": [dict(g) for g in state.grapples],
        "traps": {"spent": sorted(state.traps.spent), "revealed": sorted(state.traps.revealed)},
    }


def fixture_actions() -> list[tuple[str, dict]]:
    """(source, action) of the common pool, the creature templates and the sheets of the fixture data."""
    found = [("common", a) for a in R.common_actions()]
    for tpl in R.common_creatures():
        found += [(f"creature {tpl['id']}", a) for a in tpl.get("actions", [])]
    for f in sorted((paths.DATA / "fighters").glob("*.json")):
        c = R.load(str(f))
        found += [(c["name"], a) for a in c["actions"]]
    return found


def one_run(a: dict, seed: int) -> str:
    """The outcome of `a` in its balance scenario on `seed`, with the state after: a digest, or why it is illegal."""
    sc = B.scenario(a, B.baseline(), B.baseline())
    command = B.scenario_command(a, sc)
    if why := R.why_not(sc["state"], command):
        return f"blocked: {why}"
    state, out = R.resolve(sc["state"], command, D.Dice(seed))
    text = dump({"outcome": out.to_json(), "after": after(state)})
    return hashlib.sha1(text.encode()).hexdigest()[:12]  # noqa: S324  a fingerprint, not security


def test_every_fixture_action_on_seeds(snapshot_json):
    got = {}
    for source, a in fixture_actions():
        digests = [one_run(a, seed) for seed in SEEDS]
        sc = B.scenario(a, B.baseline(), B.baseline())
        command = B.scenario_command(a, sc)
        kinds = (
            []
            if R.why_not(sc["state"], command)
            else [type(e).__name__ for e in R.resolve(sc["state"], command, D.Dice(0))[1].events]
        )
        got[f"{source}: {a['id']}"] = {"seeds": digests, "events of seed 0": kinds}
    assert got == snapshot_json(name="sweep")


# --------------------------------------------------------------------------- hand-made scenes


def grid(name: str) -> dict:
    return R.load_map(str(MAPS / f"{name}.json"))


def put(g: dict, *placements) -> list:
    chars = [c for c, _ in placements]
    for c, cell in placements:
        R.place_scene(c, cell, chars, g)
    return chars


def play(a, act, target, scene, script, **kw) -> dict:
    """One command through the session (the state it leaves is the fight's), and what came out of it."""
    out = a.session.resolve(
        R.Command(actor=a, action=act, target=target, others=scene, **kw), ScriptedDice(script, otherwise=1, spare=True)
    )
    return {"outcome": out.to_json(), "after": after(a.session.state)}


def test_a_throw_onto_soft_ground(make_char, snapshot_json):
    g = grid("soft_mat")
    a, b = make_char("A"), make_char("Bo")
    scene = put(g, (a, (2, 3)), (b, (1, 3)))
    clinch(a, b)
    use_grid(a.session, g)
    got = {"mat": play(a, common("throw"), b, scene, {"attack": 6, "defense": 4, "damage": 5})}
    assert got == snapshot_json(name="throw onto soft ground")


def test_a_push_over_an_edge(make_char, snapshot_json):
    g = grid("shove_hazards")
    a, b = make_char("A"), make_char("B")
    scene = put(g, (a, (6, 3)), (b, (5, 3)))
    use_grid(a.session, g)
    script = {"attack": 9, "defense": 2, "cell_damage": 4, "cell_check": 3, "fall_check": 3, "fall_damage": 4}
    got = {"stairwell": play(a, common("shove"), b, scene, script)}
    assert got == snapshot_json(name="push over an edge")


def test_a_drag_over_a_trap(make_char, snapshot_json):
    g = grid("shove_hazards")
    a, b = make_char("A"), make_char("B")
    scene = put(g, (a, (11, 6)), (b, (10, 6)))
    clinch(a, b)
    use_grid(a.session, g)
    script = {"attack": 9, "defense": 2, "damage": 3, "cell_damage": 3, "cell_check": 2}
    got = {"board": play(a, common("drag"), b, scene, script, to=(12, 6))}
    assert got == snapshot_json(name="drag over a trap")


def test_a_choke_to_pass_out(make_char, snapshot_json):
    a, b = make_char("A", stats={"TEC": 6}), make_char("B")
    a.session.set_range(a, b, "clinch")
    scene = [a, b]
    R.st(b)["conditions"]["prone"] = None
    pin(a, b)
    choke = common("choke")
    got = {
        "first": play(a, choke, b, scene, {"attack": 9, "defense": 2}),
        "second": play(a, choke, b, scene, {"attack": 9, "defense": 2, "yield": 9}),
        "third": play(a, choke, b, scene, {"attack": 9, "defense": 2, "pass_out": 2}),
    }
    assert got == snapshot_json(name="choke to pass-out")


def test_a_compel_choose(make_char, snapshot_json):
    a, b, c = make_char("A", stats={"WIT": 8}), make_char("B"), make_char("C")
    for x, y in ((a, b), (a, c), (b, c)):
        R.set_range_scene(x, y, "striking")
    scene = [a, b, c]
    act = action(
        id="order",
        range=["striking"],
        attack="WIT",
        defense="NRV",
        on_hit=[],
        compel={
            "category": ["strike"],
            "target": "choose",
            "turns": 2,
            "fallback": "free",
            "resist": {"stat": "NRV", "dc": 8},
        },
    )
    got = {
        "ordered": play(a, act, b, scene, {"attack": 8, "defense": 2}, compel_target=c),
        "obeying": play(b, common("jab"), c, scene, {"attack": 8, "defense": 2, "damage": 2, "resist": 2}),
    }
    assert got == snapshot_json(name="compel choose")


def test_a_scramble_up_against_two_clinchers(make_char, snapshot_json):
    a, b, c, d = (make_char(n) for n in "ABCD")
    a.session.set_range(a, b, "clinch")
    c.session.set_range(c, b, "clinch")
    R.st(b)["conditions"]["prone"] = None
    scene = [a, b, c, d]
    scramble = common("scramble_up")
    got = {
        "one wins": play(b, scramble, None, scene, {"attack": [9, 2], "defense": [3, 8]}),
        "both lose": play(b, scramble, None, scene, {"attack": [9, 9], "defense": [3, 3]}),
    }
    assert got == snapshot_json(name="scramble up")


def test_a_pick_up(make_char, snapshot_json, fight):
    a, b = make_char("A"), make_char("B")
    a.session.set_range(a, b, "striking")
    scene = [a, b]
    bottle = {"name": "beer bottle", "tags": ["light", "swingable", "throwable", "breakable"]}
    got = {"bottle": play(a, common("pick_up"), None, scene, {}, object=bottle)}
    assert got == snapshot_json(name="pick up")
