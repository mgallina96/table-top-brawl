"""The AI and death actions (the `ai-death-actions` change): a kill's blast in a move's worth, a blast in a cell's cost.

One test per Scenario of the change's `fight-ai` delta spec. The bearers are the fixtures' volatile creatures
(tests/fixtures/data/common/creatures/volatile.json): `blast_mech` (an `around` 2, END against AGI, 3d6 fire),
`dud_mech` (the same without it) and `acid_blobling` (an `around` 1, 1d3 acid), their actions put on synthetic
fighters (every stat 5, 20 HP: dead below -10, so "1 HP above the death line" is -9) on an open room in tmp_path.
"""

from __future__ import annotations

import json

import pytest

from conftest import action, use_grid
from fights.engine import ai as AI
from fights.engine import resolve as R

OPEN = ["." * 14] * 10
ENV = {"open"}
SMASH = action(id="smash", name="smash", damage="6d6")  # sure to kill on a hit (6 at least: below -10 from -9)
THROW = action(id="throw", name="throw", damage="6d6", range=["apart", "striking", "clinch"])
WEAK = action(id="poke", name="poke", damage="1d4")
NEAR_DEATH = {"hp": -9, "conditions": {"down": None}}


@pytest.fixture
def room(tmp_path, fight):
    """An open 14 x 10 room, the test's fight on it."""
    path = tmp_path / "room.json"
    path.write_text(json.dumps({"name": "Room", "rows": OPEN, "legend": {}}), encoding="utf-8")
    grid = R.load_map(str(path))
    use_grid(fight, grid)
    return grid


def bearer(make_char, name: str, cid: str, current: dict | None = None, side: str = "mechs"):
    """A fighter with the death action of the fixture creature `cid` (none for dud_mech)."""
    return make_char(name, actions=R.creature_template(cid)["actions"], side=side, current=current)


def place(fight, *placed) -> None:
    for c, cell in placed:
        fight.place(c, cell)


def scene_of(fight):
    s = fight.state.view()
    return s, list(s.fighters)


def parts_of(fight, grid, who: str, a: dict, target: str, **kw) -> tuple[float, list]:
    """AI.value() of `who` using `a` on `target` where they stand, and its parts (lethality dead)."""
    s, chars = scene_of(fight)
    parts: list = []
    score = AI.value(
        a, s.by_id[who], s.by_id[target], None, chars, sides=s.sides, lethal={who: "dead"}, why=parts, grid=grid, **kw
    )
    return score, parts


def blast_part(parts: list) -> float | None:
    got = [x for label, x in parts if AI.SETS_OFF in label]
    return sum(got) if got else None


def best(fight, grid, who: str, lethal: dict | None = None) -> dict:
    s, chars = scene_of(fight)
    return AI.suggest(s.by_id[who], chars, ENV, s.sides, lethal, grid=grid, deep=False)[0]


def end_cell(r: dict, start: tuple[int, int]) -> tuple[int, int]:
    """Where a suggested move leaves the actor."""
    if r.get("then") is not None:
        return tuple(r["then"])
    return tuple(r["to"]) if r.get("to") is not None else start


# --------------------------------------------------------------------------- a kill's blast


def test_out_of_the_blast(make_char, fight, room):
    """fight-ai, "Out of the blast": a strike from next to a near-dead mech or a throw from 3 cells away, each sure to
    kill: the AI throws, from outside the blast."""
    a = make_char("A", actions=[SMASH, THROW], side="hunters", lethality="dead")
    m = bearer(make_char, "M", "blast_mech", NEAR_DEATH)
    place(fight, (a, (2, 5)), (m, (5, 5)))
    s, chars = scene_of(fight)
    ranked = AI.suggest(s.by_id["A"], chars, ENV, s.sides, grid=room, deep=False)
    r = ranked[0]
    assert r["action"]["id"] == "throw", AI.explain(r)
    assert R.cell_dist(end_cell(r, (2, 5)), (5, 5)) > 2, AI.explain(r)
    smash = next(x for x in ranked if x["action"]["id"] == "smash")
    assert smash["score"] < r["score"] - 1, AI.explain(smash)  # not a tie broken by order: the blast decides


def test_a_small_burst_does_not_scare(make_char, fight, room):
    """fight-ai, "A small burst doesn't scare": next to a near-dead acid blobling, with only a strike: it strikes."""
    a = make_char("A", actions=[SMASH], side="hunters", lethality="dead")
    b = bearer(make_char, "B", "acid_blobling", NEAR_DEATH, side="blobs")
    place(fight, (a, (4, 5)), (b, (5, 5)))
    r = best(fight, room, "A")
    assert r["action"]["id"] == "smash" and r["target"]["name"] == "B", AI.explain(r)
    _, parts = parts_of(fight, room, "A", SMASH, "B")
    assert blast_part(parts) is not None and blast_part(parts) < 0  # it is priced, and still worth it


def test_into_the_crowd(make_char, fight, room):
    """fight-ai, "Into the crowd": a shot from outside the blast kills a mech with two of the shooter's foes next to
    it: a positive "sets off" part, and more than the same shot on a mech without a death action."""
    a = make_char("A", actions=[THROW], side="hunters", lethality="dead")
    m = bearer(make_char, "M", "blast_mech", NEAR_DEATH)
    d = bearer(make_char, "D", "dud_mech", NEAR_DEATH)
    f1, f2 = make_char("F1", side="mechs"), make_char("F2", side="mechs")
    place(fight, (a, (1, 5)), (m, (5, 5)), (f1, (6, 5)), (f2, (5, 6)), (d, (10, 2)))
    with_blast, parts = parts_of(fight, room, "A", THROW, "M")
    assert blast_part(parts) > 0, parts
    s, chars = scene_of(fight)
    r = next(x for x in AI.suggest(s.by_id["A"], chars, ENV, s.sides, {"A": "dead"}, grid=room, deep=False)
             if x["target"] is not None and x["target"]["name"] == "M" and x["to"] is None)  # fmt: skip
    assert AI.SETS_OFF in AI.explain(r)
    place(fight, (m, (10, 8)), (d, (5, 5)))  # the dud where the mech stood, the same foes next to it
    without, parts = parts_of(fight, room, "A", THROW, "D")
    assert blast_part(parts) is None
    assert with_blast > without


def test_an_ally_in_the_blast(make_char, fight, room):
    """fight-ai, "An ally in the blast": the same shot with only an ally of the shooter next to the mech: the
    "sets off" part is negative."""
    a = make_char("A", actions=[THROW], side="hunters", lethality="dead")
    m = bearer(make_char, "M", "blast_mech", NEAR_DEATH)
    ally = make_char("P", side="hunters")
    place(fight, (a, (1, 5)), (m, (5, 5)), (ally, (6, 5)))
    _, parts = parts_of(fight, room, "A", THROW, "M")
    assert blast_part(parts) < 0, parts


def test_no_kill_no_blast(make_char, fight, room):
    """fight-ai, "No kill, no blast": a weak blow on a full-HP mech: no "sets off" part."""
    a = make_char("A", actions=[WEAK], side="hunters", lethality="dead")
    m = bearer(make_char, "M", "blast_mech")
    place(fight, (a, (4, 5)), (m, (5, 5)))
    _, parts = parts_of(fight, room, "A", WEAK, "M")
    assert blast_part(parts) is None, parts
    assert AI.kill_chance(AI.X.expect_scene(fight.state.view().by_id["A"], WEAK, fight.state.view().by_id["M"],
                                            None, list(fight.state.view().fighters)), m) == 0  # fmt: skip


# --------------------------------------------------------------------------- a blast in a cell's cost


def test_away_from_the_bleeding_mech(make_char, fight, room):
    """fight-ai, "Away from the bleeding mech": next to a down, bleeding mech 1 HP above the death line, with another
    foe in range outside the blast: the move ends outside the mech's blast."""
    a = make_char("A", actions=[THROW], side="hunters")
    m = bearer(make_char, "M", "blast_mech", {"hp": -9, "conditions": {"down": None, "bleeding": [3]}})
    f = make_char("F", side="mechs")
    place(fight, (a, (4, 5)), (m, (5, 5)), (f, (10, 5)))
    r = best(fight, room, "A")
    assert R.cell_dist(end_cell(r, (4, 5)), (5, 5)) > 2, AI.explain(r)
    assert any(AI.IN_BLAST in label for label, _ in r["parts"]), AI.explain(r)


def test_a_healthy_mech_is_just_a_foe(make_char, fight, room):
    """fight-ai, "A healthy mech is just a foe": a full-HP mech next to a cell: that cell's place score has no blast
    cost."""
    a = make_char("A", actions=[SMASH], side="hunters")
    m = bearer(make_char, "M", "blast_mech")
    f = make_char("F", side="mechs")
    place(fight, (a, (4, 5)), (m, (5, 5)), (f, (9, 9)))
    s, chars = scene_of(fight)
    me = s.by_id["A"]
    assert AI.ripe(s.by_id["M"], me, chars, s.sides) == 0
    assert AI.BlastView.of(me, chars, s.sides, room) is None
    view = AI.BlastView(me, [s.by_id["M"]], chars, s.sides, room)
    assert view.cost((4, 5)) == 0
    foes = [s.by_id["M"], s.by_id["F"]]
    threats = {id(o): AI.threat(o) for o in foes}
    kw = {"grid": room, "run_from": (4, 5), "foes": foes, "threats": threats}
    assert AI.place_score(SMASH, me, s.by_id["F"], chars, s.sides, blasts=view, **kw) == AI.place_score(
        SMASH, me, s.by_id["F"], chars, s.sides, **kw
    )


def test_nothing_changes_without_death_actions(make_char, fight, room, monkeypatch):
    """fight-ai, "Nothing changes without death actions": a scene without a bearer ranks every move the same with the
    death-action pricing or without it (and the frozen AI snapshots, tests/test_frozen_ai.py, match unrefrozen)."""
    a = make_char("A", actions=[SMASH, THROW], side="hunters")
    b, c = make_char("B", side="mechs"), make_char("C", side="mechs")
    place(fight, (a, (2, 5)), (b, (5, 5)), (c, (7, 3)))
    s, chars = scene_of(fight)

    def ranked() -> list:
        return [(AI.explain(r), r["score"]) for r in AI.suggest(s.by_id["A"], chars, ENV, s.sides, grid=room)]

    priced = ranked()
    monkeypatch.setattr(AI, "blast_parts", lambda *_a, **_k: [])
    monkeypatch.setattr(AI.BlastView, "of", classmethod(lambda *_a, **_k: None))
    monkeypatch.setattr(AI, "then_blast", lambda *_a, **_k: ())
    assert ranked() == priced
