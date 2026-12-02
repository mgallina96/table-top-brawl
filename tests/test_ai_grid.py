"""ai.py on the grid: moves with destinations, positional scoring, the position term with free movement.

Synthetic fighters from conftest on the default arena (10x10, walls on the border, the door at 4,9).
"""

from __future__ import annotations

import copy
import random

import pytest

from conftest import Dice, Ground, spawn_creature, spring_trap, trap_dict, use_grid, rec, Events, clinch
from fights.engine import ai as AI
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine.steps.migrate import migrate_action
from fights.engine.steps import query as Q

ENV = {"open"}
DOOR = (4, 9)


def put(chars, *cells):
    """Place `chars` on `cells`, in order."""
    for c, cell in zip(chars, cells, strict=True):
        R.place_scene(c, cell, chars)
    return chars


def jabs(actor, scene, target, **kw):
    """The jab moves aimed at `target`, with the score value() gives each (the move's own parts included)."""
    jab = next(a for a in R.all_actions(actor) if a["id"] == "jab")
    return [
        (m, AI.value(m.action, actor, m.target, m.object, scene, to=m.to, extra=m.extra, **kw))
        for m in AI.moves(actor, scene, [jab], ENV, scene)
        if m.target is target
    ]


def adjacent(cell, other):
    return R.cell_dist(cell, R.position(other)) == 1


@pytest.fixture
def ground(fight):
    return Ground(fight)


class TestWalkUp:
    def test_the_jab_is_offered_from_cells_next_to_the_opponent(self, make_char, ground):
        a, b = make_char("A"), make_char("B")
        put([a, b], (2, 4), (5, 4))  # 3 apart, speed 3
        moves = [m for m, _ in jabs(a, [a, b], b)]
        assert moves and all(m.to is not None and adjacent(m.to, b) for m in moves)  # stand-still isn't legal
        assert len(moves) <= AI.DEST_PER_ACTION

    def test_walks_up_and_attacks(self, make_char, ground):
        a, b = make_char("A"), make_char("B")
        put([a, b], (2, 4), (5, 4))
        for deep in (False, True):
            best = AI.suggest(a, [a, b], ENV, deep=deep)[0]
            assert best["target"] is b and best["to"] is not None and adjacent(best["to"], b)
            assert "moves next to B" in (best["note"] or "") and "[moves next to B" in AI.explain(best)

    def test_standing_next_to_them_stays_put(self, make_char, ground):
        a, b = make_char("A"), make_char("B")
        put([a, b], (4, 4), (5, 4))
        best = AI.suggest(a, [a, b], ENV, deep=False)[0]
        assert best["to"] is None and best["note"] is None and best["target"] is b

    def test_out_of_reach_is_a_walk_or_a_dash_not_an_attack(self, make_char, ground):
        a, b = make_char("A", {"STR": 8}), make_char("B")
        put([a, b], (1, 4), (8, 4))  # 7 apart: further than a free move and a blow
        best = AI.suggest(a, [a, b], ENV, deep=False)[0]
        assert Q.move(best["action"]) == "dash" or best["action"]["id"] == "wait"  # a free walk (advance)
        assert best["to"] is not None and R.cell_dist(best["to"], R.position(b)) < 7

    def test_an_unplaced_fighter_still_has_moves(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range_scene(a, b, "striking")
        del R.st(a)["position"]
        assert AI.moves(a, [b], R.all_actions(a), ENV, [a, b])  # judged where they stand, no destinations
        assert all(m.to is None for m in AI.moves(a, [b], R.all_actions(a), ENV, [a, b]))


class TestPositionalValue:
    def test_flank(self, make_char, ground):
        """An ally on the far side of the target: standing opposite (or beside the far cell) scores higher."""
        a, b, c = make_char("A", side="bar"), make_char("B"), make_char("C", side="bar")
        put([a, b, c], (3, 3), (5, 4), (6, 4))
        scored = jabs(a, [a, b, c], b)
        flanked = {m.to for m, _ in scored if R.cell_dist(m.to, (5, 4)) == 1 and (m.to[0] < 5)}
        assert flanked, scored
        best = max(scored, key=lambda x: x[1])[0]
        assert best.to[0] < 5  # on the far side from the ally: caught between them
        with AI.placed(a, (5, 3)):  # beside the target, no ally opposite
            assert not R.flank_ally(a, b, [a, b, c])
        with AI.placed(a, (4, 4)):
            assert R.flank_ally(a, b, [a, b, c])
        # the odds count it
        jab = next(x for x in R.all_actions(a) if x["id"] == "jab")
        assert AI.value(jab, a, b, None, [a, b, c], to=(4, 4)) > AI.value(jab, a, b, None, [a, b, c], to=(5, 3))

    def test_not_between_two_wolves(self, make_char, ground):
        a = make_char("A", {"AGI": 8}, side="bar")
        w1, w2 = make_char("Wolf", side="pack"), make_char("Wolf 2", side="pack")
        put([a, w1, w2], (1, 4), (4, 4), (6, 4))
        scored = jabs(a, [a, w1, w2], w1)
        assert scored
        best, _ = max(scored, key=lambda x: x[1])
        assert not adjacent(best.to, w2), best.to  # next to one wolf, not both
        in_the_middle = next((s for m, s in scored if adjacent(m.to, w2)), None)
        assert in_the_middle is None or in_the_middle < max(s for _, s in scored)

    def test_exposure_counts_who_can_reach(self, make_char, ground):
        a, w1, w2 = make_char("A"), make_char("W1"), make_char("W2")
        put([a, w1, w2], (5, 4), (6, 4), (8, 4))
        foes = [w1, w2]
        threats = {id(w): AI.threat(w) for w in foes}
        engaged = {id(w1)}
        both = AI.exposure((7, 4), foes, threats, engaged)  # next to both
        one = AI.exposure((5, 4), foes, threats, engaged)  # next to W1, W2 three cells off (it can still step up)
        away = AI.exposure((1, 4), foes, threats, engaged)  # out of everyone's reach
        assert both > one > away == 0.0
        R.st(w2)["conditions"]["unconscious"] = 3
        assert AI.exposure((7, 4), foes, threats, engaged) < both  # one who can't act exposes nobody

    def test_fetches_the_bottle(self, make_char, ground):
        a, b = make_char("A"), make_char("B")
        put([a, b], (2, 2), (8, 1))  # the enemy is out of reach
        ground[:] = [dict(copy.deepcopy(next(o for o in R.common_objects() if o["name"] == "beer bottle")), at=[4, 3])]
        best = AI.suggest(a, [a, b], ENV, deep=False)[0]
        assert Q.picks_up(best["action"]) and best["object"] is ground[0]
        assert best["to"] is not None and R.cell_dist(best["to"], (4, 3)) <= 1
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=best["action"], object=best["object"], others=[a, b], to=best["to"], env=ENV),
            )
            is None
        )

    def test_heads_for_a_far_bottle(self, make_char, ground):
        """Too far to grab this turn: a move towards it, worth its use next turn (marked LATER)."""
        a, b = make_char("A"), make_char("B")
        put([a, b], (1, 1), (1, 8))
        ground[:] = [dict(copy.deepcopy(next(o for o in R.common_objects() if o["name"] == "beer bottle")), at=[8, 3])]
        goes = [r for r in AI.suggest(a, [a, b], ENV, deep=False) if r["action"]["id"] == "wait" and r["to"]]
        toward = [r for r in goes if any(lab.startswith(AI.LATER + "towards beer bottle") for lab, _ in r["parts"])]
        assert toward and toward[0]["score"] > 0
        assert R.cell_dist(toward[0]["to"], (8, 3)) < R.cell_dist((1, 1), (8, 3))

    def test_drag_toward_the_wall_when_the_slam_pays(self, make_char, ground):
        a, b = make_char("A", {"STR": 9}), make_char("B")
        put([a, b], (8, 5), (7, 5))
        clinch(a, b)
        drag = next(x for x in R.all_actions(a) if x["id"] == "drag")
        assert AI.drag_worth(drag, a, b, [a, b], None, lethal=None, grid=None) > 0
        parts = []
        AI.value(drag, a, b, None, [a, b], why=parts)
        assert any(lab == AI.LATER + "dragged to a wall" and x > 0 for lab, x in parts)
        mid_a, mid_b = make_char("A2", {"STR": 9}), make_char("B2")  # mid-room: no wall within a drag
        put([mid_a, mid_b], (5, 5), (4, 5))
        clinch(mid_a, mid_b)
        assert AI.drag_worth(drag, mid_a, mid_b, [mid_a, mid_b], None, lethal=None, grid=None) == 0.0

    def test_charge_run_up_is_counted(self, make_char, ground):
        a, b = make_char("A"), make_char("B")
        put([a, b], (2, 4), (5, 4))
        tackle = next(x for x in R.all_actions(a) if x["id"] == "tackle")
        straight = AI.value(tackle, a, b, None, [a, b], to=(3, 4))  # a run from 2,4 to 4,4: straight, 2 cells
        short = AI.value(tackle, a, b, None, [a, b], to=(3, 3))  # 2,4 -> 3,3 -> step in: not a straight run
        assert straight > short


class TestWantingOut:
    def yielding(self, make_char, a_cell, b_cell):
        a, b = make_char("A"), make_char("B")
        put([a, b], a_cell, b_cell)
        R.want_to_yield(a, Events())
        return a, b

    def test_runs_for_the_door(self, make_char, ground):
        """Out of reach of everyone: a move to the door, then fleeing, which a yielder wants."""
        a, b = self.yielding(make_char, (4, 6), (4, 1))
        best = AI.suggest(a, [a, b], ENV, deep=False)[0]
        assert Q.flee(best["action"]) and best["to"] is not None and R.near_cell(best["to"], "exit", R.default_grid())
        assert any("as they want" in lab for lab, _ in best["parts"])
        assert (
            R.why_not(
                a.session.state,
                R.Command(actor=a, action=best["action"], target=best["target"], others=[a, b], to=best["to"], env=ENV),
            )
            is None
        )

    def test_backs_off_toward_the_door(self, make_char, ground):
        a, b = self.yielding(make_char, (4, 6), (4, 5))  # nose to nose: flee is out, backing off isn't
        ranked = AI.suggest(a, [a, b], ENV, deep=False)
        back = next(r for r in ranked if Q.move(r["action"]) == "disengage")
        assert R.cell_dist(back["to"], DOOR) < R.cell_dist((4, 6), DOOR)
        assert any(lab == AI.LATER + "towards the exit" and x > 0 for lab, x in back["parts"])

    def test_a_calm_fighter_does_not_run(self, make_char, ground):
        a, b = make_char("A"), make_char("B")
        put([a, b], (4, 6), (4, 1))
        assert not AI.wants_out(a)
        assert not any(Q.flee(r["action"]) and r["score"] > 0 for r in AI.suggest(a, [a, b], ENV, deep=False))


class TestLegality:
    def scenes(self, make_char):
        rng = random.Random(11)
        for k in range(8):
            n = rng.choice((2, 3, 4))
            names = [f"F{k}{i}" for i in range(n)]
            chars = [
                make_char(
                    nm,
                    {"STR": rng.randint(3, 8), "AGI": rng.randint(3, 8)},
                    **({"side": side} if (side := rng.choice(("red", "blue", None))) else {}),
                )
                for nm in names
            ]
            cells = rng.sample([(x, y) for x in range(1, 9) for y in range(1, 9)], n)
            put(chars, *cells)
            if rng.random() < 0.4 and n > 2:  # a clinch somewhere: the second fighter next to the first
                x, y = R.position(chars[0])
                free = [
                    (x + dx, y + dy)
                    for dx in (-1, 0, 1)
                    for dy in (-1, 0, 1)
                    if (dx or dy)
                    and not R.blocking(R.default_grid(), (x + dx, y + dy))
                    and not R.occupant((x + dx, y + dy), chars, chars[1])
                ]
                R.place_scene(chars[1], free[0], chars)
                clinch(chars[0], chars[1])
            yield chars

    def test_every_move_is_legal_as_given(self, make_char, ground):
        grid = R.default_grid()
        ground[:] = [{"name": "stone", "tags": ["light", "throwable"], "at": [5, 5]}]
        checked = thens = 0
        for chars in self.scenes(make_char):
            for actor in chars:
                if not R.can_act(actor) or R.move_block(actor) == "not placed":
                    continue
                for m in AI.moves(actor, chars, R.all_actions(actor), ENV, chars):
                    use_grid(actor.session, grid)
                    why = R.why_not(
                        actor.session.state,
                        R.Command(
                            actor=actor,
                            action=m.action,
                            target=m.target,
                            object=m.object,
                            others=chars,
                            compel_target=m.compel_target,
                            to=m.to,
                            then=m.then,
                            env=ENV,
                        ),
                    )
                    assert why is None, (m.action["id"], m.to, m.then, why)
                    checked += 1
                    thens += m.then is not None
        assert checked > 100 and thens > 10

    def test_suggestions_are_legal_and_playable(self, make_char, ground):
        grid = R.default_grid()
        for chars in self.scenes(make_char):
            actor = chars[0]
            for r in AI.suggest(actor, chars, ENV, deep=False)[:12]:
                use_grid(actor.session, grid)
                assert (
                    R.why_not(
                        actor.session.state,
                        R.Command(
                            actor=actor,
                            action=r["action"],
                            target=r["target"],
                            object=r["object"],
                            others=chars,
                            compel_target=r["compel_target"],
                            to=r["to"],
                            then=r["then"],
                            env=ENV,
                        ),
                    )
                    is None
                )
            top = AI.suggest(actor, chars, ENV)[0]
            command = R.Command(
                actor=actor,
                action=top["action"],
                target=top["target"],
                object=top["object"],
                others=chars,
                compel_target=top["compel_target"],
                to=top["to"],
                then=top["then"],
            )
            _, ev = R.resolve(actor.session.state, command, Dice(1))  # on the state: nothing changes
            ev = rec(ev)
            assert ev["result"]  # it resolved without raising: the destination was reachable

    def test_pure_moves_are_waits(self, make_char, ground):
        a, b = make_char("A"), make_char("B")
        put([a, b], (3, 4), (4, 4))
        ground[:] = [dict(copy.deepcopy(next(o for o in R.common_objects() if o["name"] == "beer bottle")), at=[8, 8])]
        pure = [m for m in AI.moves(a, [b], R.all_actions(a), ENV, [a, b]) if m.action["id"] == "wait" and m.to]
        assert all(m.target is None for m in pure)


BOTTLE = {"name": "beer bottle", "tags": ["light", "swingable", "throwable", "breakable"]}


class TestThenMoves:
    def throw_scene(self, make_char):
        a = make_char("Aida Grassi", current={"holding": dict(BOTTLE)})
        z = make_char("Zoie Ross", speed=4)
        return put([a, z], (2, 4), (7, 4))

    def test_throw_then_get_out_of_reach(self, make_char, ground):
        a, z = self.throw_scene(make_char)
        throws = [
            m
            for m in AI.moves(a, [z], R.all_actions(a), ENV, [a, z])
            if m.action["id"] == "throw_object" and m.then is not None
        ]
        assert throws and all(m.to is None for m in throws)
        assert any(m.then[0] == 1 for m in throws)  # six from Zoie Ross: out of her next move's reach
        engaged = set()
        foes = [z]
        threats = {id(z): AI.threat(z)}
        rows = AI.foe_rows(foes, threats, engaged)
        here = AI.exposure((2, 4), foes, threats, engaged, rows)
        for m in throws:
            later = dict(m.extra)[f"{AI.LATER}exposure"]
            assert later == pytest.approx(here - AI.exposure(m.then, foes, threats, engaged, rows))

    def test_two_at_most(self, make_char, ground):
        a, z = self.throw_scene(make_char)
        throws = [
            m
            for m in AI.moves(a, [z], R.all_actions(a), ENV, [a, z])
            if m.action["id"] == "throw_object" and m.then is not None
        ]
        assert len(throws) <= AI.THEN_PER_ACTION
        AI.THEN_PER_ACTION, old = 0, AI.THEN_PER_ACTION
        try:
            assert not any(m.then for m in AI.moves(a, [z], R.all_actions(a), ENV, [a, z]))
        finally:
            AI.THEN_PER_ACTION = old

    def test_caught_no_second_move_after_moving(self, make_char, ground):
        a, z = make_char("A"), make_char("Z")
        put([a, z], (3, 4), (4, 4))
        ms = AI.moves(a, [z], R.all_actions(a), ENV, [a, z])
        assert not any(m.then and m.to is not None and tuple(m.to) != (3, 4) for m in ms)
        assert all(R.cell_dist(m.then, (3, 4)) <= 1 and R.cell_dist(m.then, (4, 4)) <= 1 for m in ms if m.then)

    def test_played_out_with_the_second_move(self, make_char, ground):
        a, z = self.throw_scene(make_char)
        m = next(
            m
            for m in AI.moves(a, [z], R.all_actions(a), ENV, [a, z])
            if m.action["id"] == "throw_object" and m.then is not None
        )
        fight = a.session
        pick = lambda actor, targets, acts, scene, grid, dice: m._replace(
            target=next(c for c in scene if c["name"] == "Zoie Ross")
        )  # noqa: E731
        fight.state, _ = AI.play_turn(fight.state.replace(env=frozenset(ENV)), R.fid(a), Dice(1), picker=pick)
        assert R.position(a) == tuple(m.then)
        r = {"action": m.action, "target": z, "object": None, "compel_target": None, "to": None, "then": (2, 5)}
        assert len(AI.lookahead(r, a, [a, z], runs=3, env=ENV)) == 3
        assert R.position(a) == tuple(m.then)  # played on copies

    def test_said_in_the_explanation(self, make_char, ground):
        a, z = self.throw_scene(make_char)
        m = AI.Move(next(x for x in R.all_actions(a) if x["id"] == "throw_object"), z, None, None, then=(1, 4))
        assert AI.describe(m, a, [a, z]) == "then moves to 1,4"
        assert AI.describe(m._replace(to=(2, 5)), a, [a, z]).endswith(", then moves to 1,4")
        r = next(r for r in AI.suggest(a, [a, z], ENV, deep=False) if r["then"] is not None)
        assert f"then moves to {R.fmt_cell(r['then'])}" in AI.explain(r)

    def test_a_chair_may_cost_the_jab(self, make_char, ground):
        bar = R.load_map(str(R.MAPS_PATH / "bar.json"))
        p = make_char("Pete Rammer", stats={"AGI": 3}, speed=3)
        z = make_char("Zoie Ross")
        R.place_scene(p, (4, 8), [], bar)
        R.place_scene(z, (6, 8), [p], bar)
        jab = next(x for x in R.all_actions(p) if x["id"] == "jab")
        parts9, parts7 = [], []
        v9 = AI.value(jab, p, z, None, [p, z], why=parts9, to=(5, 9), grid=bar)
        v7 = AI.value(jab, p, z, None, [p, z], why=parts7, to=(5, 7), grid=bar)
        may = dict(parts9)[AI.MAY_NOT]
        own = sum(x for lab, x in parts9 if lab != AI.MAY_NOT)
        assert may == pytest.approx(-0.2 * own)  # fail chance (6 - 3 - 1) / 10
        assert AI.MAY_NOT not in dict(parts7) and v7 > v9

    def test_plain_floor_costs_nothing(self, make_char, ground):
        a, b = make_char("A"), make_char("B")
        put([a, b], (2, 4), (5, 4))
        jab = next(x for x in R.all_actions(a) if x["id"] == "jab")
        parts = []
        AI.value(jab, a, b, None, [a, b], why=parts, to=(4, 4), grid=R.default_grid())
        assert AI.MAY_NOT not in dict(parts)


class TestDeterminism:
    def test_suggest_is_repeatable_with_moves(self, make_char, ground):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        put([a, b, c], (2, 4), (6, 3), (6, 6))
        first, second = AI.suggest(a, [a, b, c], ENV), AI.suggest(a, [a, b, c], ENV)
        key = lambda rs: [
            (r["action"]["id"], (r["target"] or {}).get("name"), r["to"], round(r["score"], 9)) for r in rs
        ]  # noqa: E731
        assert key(first) == key(second)

    def test_suggestion_leaves_the_scene_alone(self, make_char, ground):
        a, b = make_char("A"), make_char("B")
        put([a, b], (2, 4), (6, 4))
        before = a.session.state.snapshot()
        AI.suggest(a, [a, b], ENV)
        assert a.session.state.snapshot() == before

    def test_choose_is_repeatable(self, make_char, ground):
        a, b = make_char("A"), make_char("B")
        put([a, b], (2, 4), (6, 4))
        opts = AI.moves(a, b, R.all_actions(a), set(), [a, b])
        picks = [AI.choose(opts, a, random.Random(5), [a, b]) for _ in range(3)]
        assert picks[0] == picks[1] == picks[2]

    def test_duels_are_repeatable(self):
        from fights.engine import balance as B
        from fights.engine import rating as RT

        a = RT.duel(B.baseline(5), B.baseline(5), 3, R.common_actions())
        b = RT.duel(B.baseline(5), B.baseline(5), 3, R.common_actions())
        assert {k: v for k, v in a.items()} == {k: v for k, v in b.items()}


class TestPotential:
    def test_free_movement_counts(self, make_char, ground):
        """Within a free move of a blow the fighter can already hit: close or a few cells off, the same."""
        a, b = make_char("A", {"STR": 9}), make_char("B")
        put([a, b], (4, 4), (5, 4))
        near = AI.potential(a, [a, b], ENV)
        put([a, b], (2, 4), (5, 4))
        assert AI.potential(a, [a, b], ENV) == pytest.approx(near, rel=0.3)
        put([a, b], (1, 1), (8, 8))  # a free move can't cover this: only what works from afar is left
        assert AI.potential(a, [a, b], ENV) <= near

    def test_the_cache_key_has_positions(self, make_char, ground):
        a, b = make_char("A"), make_char("B")
        put([a, b], (2, 4), (5, 4))

        def key() -> tuple:
            return AI.KeyScene([a, b], ENV, sides=None, lethal=None, grid=None, cache=None).key(a)

        one = key()
        put([a, b], (3, 4), (5, 4))
        assert key() != one


# =========================================================================== terrain


def terrain_map(tmp_path, rows, **legend):
    import json

    path = tmp_path / f"terrain{len(list(tmp_path.glob('terrain*.json')))}.json"
    path.write_text(
        json.dumps(
            {
                "name": "Room",
                "rows": rows,
                "legend": {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}, **legend},
            }
        ),
        encoding="utf-8",
    )
    return R.load_map(str(path))


def armed(c, name="sling"):
    R.st(c)["holding"] = copy.deepcopy(next(o for o in R.common_objects() if o["name"] == name))
    return c


CROWD = {"name": "a crowd", "tags": [], "cost": 2, "opaque": True}
GLASS = {"name": "broken glass", "tags": [], "effects": [{"when": "enter", "conditions": ["bleeding"]}]}


class TestTerrain:
    def test_behind_the_crowd(self, make_char, ground, tmp_path):
        g = terrain_map(
            tmp_path,
            [
                "####################",
                "#..................#",
                "#..........%.......#",
                "#..................#",
                "####################",
            ],
            **{"%": CROWD},
        )
        a, b = make_char("A"), armed(make_char("B", speed=1))
        for c, cell in ((a, (17, 1)), (b, (9, 2))):
            R.place_scene(c, cell, [a, b], g)
        hidden, seen = (14, 2), (13, 1)  # both beyond B's reach on foot, within a throw's range
        assert not R.sees((9, 2), hidden, g) and R.sees((9, 2), seen, g)
        foes, threats = [b], {id(b): AI.threat(b)}
        assert AI.exposure(hidden, foes, threats, grid=g) < AI.exposure(seen, foes, threats, grid=g)
        bare = make_char("C", speed=1)  # no ranged weapon: sight changes nothing
        R.place_scene(bare, (9, 3), [a, b], g)
        assert AI.exposure(hidden, [bare], {id(bare): 1.0}, grid=g) == AI.exposure(
            seen, [bare], {id(bare): 1.0}, grid=g
        )

    def test_the_arena_is_unchanged_by_shooters(self, make_char, ground):
        a, b = make_char("A"), armed(make_char("B", speed=1))
        put([a, b], (8, 1), (1, 8))
        foes, threats = [b], {id(b): AI.threat(b)}
        assert all(
            AI.exposure(c, foes, threats, grid=R.default_grid()) == AI.exposure(c, foes, threats)
            for c in R.default_grid()["cells"]
            if not R.blocking(R.default_grid(), c)
        )

    def test_not_through_the_glass(self, make_char, ground, tmp_path, monkeypatch):
        g = terrain_map(tmp_path, ["######", "#..g.#", "#..#.#", "#....#", "######"], g=GLASS)
        a, b = make_char("A"), make_char("B")
        for c, cell in ((a, (1, 2)), (b, (4, 2))):
            R.place_scene(c, cell, [a, b], g)
        assert AI.hazard(a, (3, 1), g) == AI.HARM["bleeding"] and AI.hazard(a, (3, 3), g) == 0.0
        best = AI.suggest(a, [a, b], ENV, grid=g, deep=False)[0]
        assert best["target"] is b and best["to"] is not None and tuple(best["to"]) != (3, 1)
        jab = next(x for x in R.all_actions(a) if x["id"] == "jab")
        scored = {
            m.to: AI.value(jab, a, b, None, [a, b], to=m.to, extra=m.extra, grid=g)
            for m in AI.moves(a, [b], [jab], ENV, [a, b], grid=g)
            if m.action is jab
        }
        assert scored[(3, 1)] < scored[(3, 3)]  # the mirror cells, but one is glass
        monkeypatch.setattr(AI, "HAZARD_WEIGHT", 0.0)
        assert AI.hazard(a, (3, 1), g) == 0.0

    def test_round_the_wall_to_shoot(self, make_char, ground, tmp_path):
        g = terrain_map(tmp_path, ["##########", "#........#", "#...#....#", "#...#....#", "#........#", "##########"])
        a, b = armed(make_char("A")), make_char("B")
        for c, cell in ((a, (2, 2)), (b, (7, 2))):
            R.place_scene(c, cell, [a, b], g)
        assert not R.sees((2, 2), (7, 2), g)
        shoot = next(x for x in R.all_actions(a) if x["id"] == "shoot")
        moves = [m for m in AI.moves(a, [b], [shoot], ENV, [a, b], grid=g) if m.action is shoot]
        assert moves and all(m.to is not None and R.sees(m.to, (7, 2), g) for m in moves)
        use_grid(a.session, g)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=shoot, target=b, others=[a, b], env=ENV))
            == "can't see B"
        )
        ranked = AI.suggest(a, [a, b], ENV, grid=g, deep=False)
        assert any(r["action"]["id"] == "shoot" and r["to"] is not None for r in ranked)


# =========================================================================== fixed creatures


def fixture(fight, cid, tmp_path):
    (c,) = spawn_creature(fight, cid, tmp_path / "den")
    return c


class TestFixedFoes:
    def test_a_blade_trap_threatens_the_cells_next_to_it(self, make_char, ground, tmp_path, fight):
        a, trap = make_char("A"), fixture(fight, "blade_trap", tmp_path)
        put([a, trap], (1, 1), (5, 5))
        foes, threats = [trap], {id(trap): AI.threat(trap)}
        g = R.default_grid()
        for cell in g["cells"]:
            if R.blocking(g, cell) or cell == (5, 5):
                continue
            e = AI.exposure(cell, foes, threats, grid=g)
            assert (e > 0) == (R.cell_dist(cell, (5, 5)) == 1), cell  # it never moves: no step up to count

    def test_a_turret_needs_sight(self, make_char, ground, tmp_path, fight):
        g = terrain_map(
            tmp_path,
            [
                "####################",
                "#..................#",
                "#..........%.......#",
                "#..................#",
                "####################",
            ],
            **{"%": CROWD},
        )
        a, turret = make_char("A"), fixture(fight, "crossbow_turret", tmp_path)
        for c, cell in ((a, (17, 1)), (turret, (9, 2))):
            R.place_scene(c, cell, [a, turret], g)
        hidden, seen = (14, 2), (13, 1)
        assert not R.sees((9, 2), hidden, g) and R.sees((9, 2), seen, g)
        foes, threats = [turret], {id(turret): AI.threat(turret)}
        assert AI.shoots(turret) and AI.shot_threat(turret) > 0
        assert AI.exposure(hidden, foes, threats, grid=g) < AI.exposure(seen, foes, threats, grid=g)
        trap = fixture(fight, "blade_trap", tmp_path)  # a blade has no shot: sight changes nothing
        assert not AI.shoots(trap) and AI.shot_threat(trap) == 0.0

    def test_playing_a_trap(self, make_char, ground, tmp_path, fight):
        a, trap = make_char("A"), fixture(fight, "blade_trap", tmp_path)
        put([a, trap], (4, 5), (5, 5))
        best = AI.suggest(trap, [a, trap], ENV, deep=False)[0]
        assert best["action"]["id"] == "swing" and best["target"] is a and best.get("to") is None
        R.place_scene(a, (2, 2), [a, trap])
        assert AI.suggest(trap, [a, trap], ENV, deep=False) == []  # nothing in reach: nothing to do
        assert R.fixed_idle(trap, ENV, [a, trap])

    def test_smashing_a_trap(self, make_char, ground, tmp_path, fight):
        a, trap = make_char("A"), fixture(fight, "blade_trap", tmp_path)
        put([a, trap], (4, 5), (5, 5))
        ranked = AI.suggest(a, [a, trap], ENV, deep=False)
        hits = [r for r in ranked if r["target"] is trap and Q.damage_dice(r["action"])]
        assert hits and all(
            R.why_not(
                a.session.state,
                R.Command(
                    actor=a,
                    action=r["action"],
                    target=trap,
                    object=r.get("object"),
                    others=[a, trap],
                    to=r.get("to"),
                    env=ENV,
                ),
            )
            is None
            for r in hits
        )


def trap_parts(ranked, trap):
    """The worth suggest() gives each blow on `trap`: its "breaks the trap's threat" part (0 when it has none)."""
    return [sum(x for lab, x in r["parts"] if lab == AI.TRAP_PART) for r in ranked if r["target"] is trap]


POCKET = ["#######", "#..#..#", "#..#..#", "#..#..#", "#######"]  # two rooms, no way between them
CORRIDOR = ["##############", "#....#########", "#............#", "#....#########", "##############"]


class TestTrapsAsScenery:
    """ai-traps-as-scenery: a fixture is a hazard, not a goal; a blow on it is worth the threat it takes away."""

    def test_a_trap_is_no_foe(self, make_char, ground, tmp_path, fight):
        a, b, trap = make_char("A"), make_char("B"), fixture(fight, "blade_trap", tmp_path)
        put([a, b, trap], (1, 1), (8, 8), (5, 5))
        assert AI.live_foes(a, [a, b, trap]) == [b]
        assert not AI.real_foe(a, trap) and AI.real_foe(a, b) and AI.real_foe(trap, a)
        assert AI.live_foes(trap, [a, b, trap]) == [a, b]  # the trap's own foes are the fighters

    def test_a_far_trap_is_worth_nothing(self, make_char, ground, tmp_path, fight):
        a, b, trap = make_char("A"), make_char("B"), fixture(fight, "blade_trap", tmp_path)
        put([a, b, trap], (2, 5), (8, 1), (5, 5))  # A can walk up to the blade and hit it this turn
        ranked = AI.suggest(a, [a, b, trap], ENV, deep=False)
        assert trap_parts(ranked, trap) and all(x == 0 for x in trap_parts(ranked, trap))
        assert not any(r["target"] is trap and r["score"] > 0 for r in ranked)
        assert not any("advancing on Blade trap" in lab for r in ranked for lab, _ in r["parts"])
        for deep in (False, True):
            assert AI.suggest(a, [a, b, trap], ENV, deep=deep)[0]["target"] is not trap

    def test_next_to_a_blade_with_no_way_out(self, make_char, ground, tmp_path, fight):
        g = terrain_map(tmp_path, POCKET)
        a, b, trap = make_char("A"), make_char("B"), fixture(fight, "blade_trap", tmp_path)
        for c, cell in ((a, (1, 2)), (b, (5, 2)), (trap, (2, 2))):
            R.place_scene(c, cell, [a, b, trap], g)
        # every cell of A's room is next to the blade, and B is in the other room
        assert all(R.cell_dist(d, (2, 2)) <= 1 for d in R.reachable(a, [a, b, trap], g))
        jab = next(x for x in R.all_actions(a) if x["id"] == "jab")
        assert AI.value(jab, a, trap, None, [a, b, trap], grid=g) > 0  # worth something, unlike a far one
        best = AI.suggest(a, [a, b, trap], ENV, grid=g)[0]  # (the heuristic alone ties it with catching breath)
        assert best["target"] is trap and Q.damage_dice(best["action"]), AI.explain(best)
        assert any(lab == AI.TRAP_PART and x > 0 for lab, x in best["parts"])

    def test_a_fighter_beats_a_trap(self, make_char, ground, tmp_path, fight):
        a, b, trap = make_char("A"), make_char("B"), fixture(fight, "blade_trap", tmp_path)
        put([a, b, trap], (4, 4), (5, 4), (4, 5))  # A next to both
        for deep in (False, True):
            best = AI.suggest(a, [a, b, trap], ENV, deep=deep)[0]
            assert best["target"] is b, AI.explain(best)

    def test_the_threat_removed(self, make_char, ground, tmp_path, fight):
        a, ally, trap = make_char("A", side="red"), make_char("C", side="red"), fixture(fight, "blade_trap", tmp_path)
        put([a, ally, trap], (4, 4), (6, 5), (5, 5))  # both next to the blade
        jab = next(x for x in R.all_actions(a) if x["id"] == "jab")
        parts: list = []
        two = AI.value(jab, a, trap, None, [a, ally, trap], why=parts)
        assert [lab for lab, _ in parts if "damage" in lab] == []  # not the damage itself
        R.place_scene(ally, (8, 8), [a, ally, trap])
        one = AI.value(jab, a, trap, None, [a, ally, trap])
        assert two > one > 0  # it threatens two of A's side, then one
        R.st(trap)["hp"] = 1
        assert AI.value(jab, a, trap, None, [a, ally, trap]) > one  # one blow from broken

    def test_a_playout_with_only_a_trap_left_is_decided(self, make_char, ground, tmp_path, fight):
        a, b, trap = make_char("A"), make_char("B"), fixture(fight, "blade_trap", tmp_path)
        put([a, b, trap], (1, 1), (8, 8), (5, 5))
        assert not AI.decided(a, [a, b, trap], None, set())
        R.st(b)["hp"] = 0
        R.knock_down(b, Events())
        assert AI.decided(a, [a, b, trap], None, set())
        assert not AI.decided(trap, [a, trap], None, set())  # the trap's own playouts: the fighter is still there

    def test_a_trap_in_the_way(self, make_char, ground, tmp_path, fight):
        g = terrain_map(tmp_path, CORRIDOR)
        a, b, trap = make_char("A"), make_char("B"), fixture(fight, "blade_trap", tmp_path)
        scene = [a, b, trap]
        for c, cell in ((a, (1, 2)), (b, (12, 2)), (trap, (5, 2))):  # the blade plugs the corridor
            R.place_scene(c, cell, scene, g)
        assert AI.in_the_way(a, [b], scene, g) is trap
        best = AI.suggest(a, scene, ENV, grid=g, budget=AI.FIGHT)[0]
        assert best["to"] is not None and R.cell_dist(best["to"], (5, 2)) < R.cell_dist((1, 2), (5, 2))
        R.move_to(a, (4, 2))
        best = AI.suggest(a, scene, ENV, grid=g, budget=AI.FIGHT)[0]
        assert best["target"] is trap and Q.damage_dice(best["action"]), AI.explain(best)
        R.st(trap)["hp"] = 0  # broken: the way is open
        R.knock_down(trap, Events())
        assert AI.in_the_way(a, [b], scene, g) is None
        best = AI.suggest(a, scene, ENV, grid=g, budget=AI.FIGHT)[0]
        assert best["to"] is not None and R.steps_to(g, best["to"], (12, 2)) < R.steps_to(g, (4, 2), (12, 2))

    def test_death_match(self, make_char, ground, tmp_path, fight):
        """The shipped scenario: Red and Blue at the gates, two blades by the spikes. Each one's first move closes on
        the other, not on a blade (before ai-traps-as-scenery both walked to the nearest blade)."""
        sc = R.load_scenario(R.SCENARIOS_PATH / "death_match.json")
        g = R.load_map(sc["map_path"])
        traps = [fixture(fight, f["creature"], tmp_path / f"den{i}") for i, f in enumerate(sc["fighters"])]
        for i, t in enumerate(traps):
            t["name"] = f"Blade {i}"
        red, blue = make_char("Red", side="red"), make_char("Blue", side="blue")
        chars = [*traps, red, blue]
        for c, e in zip(chars, [*sc["fighters"], *sc["slots"]], strict=True):
            R.place_scene(c, e["at"], chars, g)
        use_grid(fight, g)
        for o in sc["objects"]:
            fight.spawn_object(o["name"], at=o["at"])
        lethal = {"Red": "dead", "Blue": "dead"}
        for me, other in ((red, blue), (blue, red)):
            best = AI.suggest(me, chars, ENV, None, lethal, grid=g, budget=AI.FIGHT)[0]
            assert best["target"] is None or not R.fixed(best["target"]), AI.explain(best)
            assert not any("Blade" in lab for r in [best] for lab, _ in r["parts"]), AI.explain(best)
            assert best["to"] is not None
            far = R.steps_to(g, R.position(me), R.position(other))
            assert R.steps_to(g, best["to"], R.position(other)) < far, AI.explain(best)

    def test_without_a_trap_nothing_changes(self, make_char, ground, monkeypatch):
        a, b = make_char("A"), make_char("B")
        put([a, b], (2, 4), (6, 4))
        now = picks(AI.suggest(a, [a, b], ENV))
        monkeypatch.setattr(AI, "SCENERY", False)
        assert picks(AI.suggest(a, [a, b], ENV)) == now


PLATE = {
    "name": "a pressure plate",
    "tags": [],
    "hidden": True,
    "effects": [
        {"when": "enter", "once": True, "check": {"stat": "AGI", "dc": 7}, "damage": "1d6", "conditions": ["prone"]}
    ],
}
TRAP_ROWS = ["######", "#..p.#", "#..#.#", "#....#", "######"]


def picks(ranked):
    return [
        (r["action"]["id"], r["target"] and r["target"]["name"], r["to"], round(r["score"], 9), r.get("simulated"))
        for r in ranked
    ]


class TestHiddenTraps:
    def scene(self, make_char, g):
        a, b = make_char("A"), make_char("B")
        for c, cell in ((a, (1, 2)), (b, (4, 2))):
            R.place_scene(c, cell, [a, b], g)
        return a, b

    def test_an_unseen_plate_changes_nothing(self, make_char, ground, tmp_path, fight):
        g = terrain_map(tmp_path, TRAP_ROWS, p=PLATE)
        plain = terrain_map(tmp_path, [r.replace("p", ".") for r in TRAP_ROWS])
        a, b = self.scene(make_char, g)
        assert AI.hazard(a, (3, 1), g) == 0.0
        for deep in (False, True):
            on_trap = picks(AI.suggest(a, [a, b], ENV, grid=g, deep=deep))
            on_floor = picks(AI.suggest(a, [a, b], ENV, grid=plain, deep=deep))
            assert on_trap == on_floor
        assert trap_dict(fight) == {"spent": set(), "revealed": set()}  # the playouts walked over it: nothing sprung

    def test_once_bitten(self, make_char, ground, tmp_path, fight):
        g = terrain_map(tmp_path, TRAP_ROWS, p=PLATE)
        a, b = self.scene(make_char, g)
        jab = next(x for x in R.all_actions(a) if x["id"] == "jab")

        def scored():
            return {
                m.to: AI.value(jab, a, b, None, [a, b], to=m.to, extra=m.extra, grid=g)
                for m in AI.moves(a, [b], [jab], ENV, [a, b], grid=g)
                if m.action is jab
            }

        before = scored()
        assert list(before) == [(3, 1)]  # unknown: as good as its mirror 3,3, and found first
        spring_trap(fight, revealed=(3, 1))
        assert AI.hazard(a, (3, 1), g) > 0
        after = scored()
        assert after[(3, 1)] < after[(3, 3)] == before[(3, 1)]
        spring_trap(fight, spent=(3, 1, 0))  # sprung: harmless now
        assert AI.hazard(a, (3, 1), g) == 0.0

    def test_a_playout_never_reveals_or_spends(self, make_char, ground, tmp_path, fight):
        g = terrain_map(tmp_path, TRAP_ROWS, p=PLATE)
        a, b = self.scene(make_char, g)
        spring_trap(fight, revealed=(3, 1))  # seen and live: the playouts may spring it, on their own copy
        ranked = AI.suggest(a, [a, b], ENV, grid=g, deep=True)
        for r in ranked[:3]:
            AI.lookahead(r, a, [a, b], runs=4, env=ENV, grid=g, depth=2)
        assert trap_dict(fight) == {"spent": set(), "revealed": {(3, 1)}}


class TestSpent:
    """A fighter too spent to pay for their blows: moving closer gains them nothing, catching breath what it unlocks
    (the Ghoul Omega that walked about on 1 stamina for ten turns, its claws all costing more)."""

    MAUL = {
        "id": "maul",
        "name": "maul",
        "category": "strike",
        "target": "opponent",
        "range": ["striking", "clinch"],
        "cost": 6,
        "roll": {"attack": "STR", "defense": "AGI"},
        "on_hit": [{"step": "damage", "dice": "4d8", "stat": "STR"}],
    }

    def brute(self, make_char, stamina):
        return make_char("A", {"STR": 9}, actions=[self.MAUL], current={"stamina": stamina})

    def test_the_threat_they_can_pay_for(self, make_char, ground):
        a = self.brute(make_char, 1)
        assert AI.ready_threat(a) < AI.threat(a)  # the maul isn't theirs next turn
        assert AI.ready_threat(a, -10) == AI.threat(a)  # with ten more it is
        R.st(a)["stamina"] = R.st(a)["max_stamina"]
        assert AI.ready_threat(a) == AI.threat(a)

    def test_closing_in_spent_is_worth_less(self, make_char, ground):
        def closing(stamina):
            a, b = self.brute(make_char, stamina), make_char("B")
            put([a, b], (1, 4), (8, 4))
            ranked = AI.suggest(a, [a, b], ENV, deep=False)
            got = [x for r in ranked for label, x in r["parts"] if "closer for the next turn" in label]
            R.leave_grid(a)
            R.leave_grid(b)
            return max(got)

        assert closing(1) < closing(20)

    def test_catching_breath_is_worth_what_it_unlocks(self, make_char, ground):
        a, b = self.brute(make_char, 1), make_char("B")
        put([a, b], (1, 4), (8, 4))
        assert AI.breath_worth(a, 6) > AI.LOW_BREATH  # the maul back within reach
        assert AI.breath_worth(a, 1) == AI.LOW_BREATH  # a breath that unlocks nothing: the floor
        best = AI.suggest(a, [a, b], ENV, deep=False)[0]
        assert best["action"]["id"] == "catch_breath"


class TestLiveFoes:
    """ai-breaks-standoffs: enemies the actor is done with are no goals (no dash towards them, no march to them),
    and a body within the horizon doesn't stop the march to a live enemy."""

    @staticmethod
    def down(c):
        R.st(c)["hp"] = 0
        R.knock_down(c, Events())

    def test_live_foes(self, make_char, ground):
        a, b, c, d = make_char("A"), make_char("B"), make_char("C", side="red"), make_char("D")
        put([a, b, c, d], (2, 2), (5, 2), (2, 5), (7, 7))
        a["side"] = "red"
        self.down(b)
        R.leave_grid(d)
        assert AI.live_foes(a, [a, b, c, d]) == []  # B is down, C an ally, D off the map
        assert AI.live_foes(a, [a, b, c, d], lethal={"A": "dead"}) == [b]  # a killer isn't done with the downed

    def test_no_dash_to_a_body(self, make_char, ground):
        z, h, l = make_char("Z"), make_char("H"), make_char("L")
        put([z, h, l], (1, 4), (6, 3), (6, 6))
        self.down(h)
        self.down(l)
        for deep in (False, True):
            ranked = AI.suggest(z, [z, h, l], ENV, deep=deep, budget=AI.FIGHT)
            assert ranked
            assert not any("closer for the next turn" in label for r in ranked for label, _ in r["parts"])
            assert not any("advancing on" in label for r in ranked for label, _ in r["parts"])
        # the dash is still listed (it is legal), only worth its own parts
        assert any(Q.move(m.action) == "dash" for m in AI.moves(z, [h, l], R.all_actions(z), ENV, [z, h, l]))
        live = AI.suggest(z, [z, h, l], ENV, deep=False, lethal={"Z": "dead"})  # a killer still goes for them
        assert any("closer for the next turn" in label for r in live for label, _ in r["parts"])

    def test_a_body_doesnt_stop_the_march(self, make_char, ground, tmp_path):
        from test_path import open_map

        grid = open_map(tmp_path)
        lola, body, far = make_char("Lola"), make_char("Body"), make_char("Far")
        for c, cell in ((lola, (2, 25)), (body, (5, 25)), (far, (40, 25))):
            R.place_scene(c, cell, [lola, body, far], grid)
        self.down(body)
        chars = [lola, body, far]
        assert R.cell_dist(R.position(far), R.position(lola)) > AI.horizon(lola, AI.FIGHT)
        best = AI.suggest(lola, chars, ENV, grid=grid, budget=AI.FIGHT)[0]
        assert best["action"]["id"] == "wait" and best["to"] is not None
        assert any(label.endswith("advancing on Far") for label, _ in best["parts"])
        assert R.steps_to(grid, tuple(best["to"]), (40, 25)) < R.steps_to(grid, (2, 25), (40, 25))
        assert not best.get("simulated")  # the march: no lookahead


class TestCover:
    def test_shooting_into_cover(self, make_char, ground, tmp_path):
        """B behind a dumpster, C in the open, the same distance: the throw at B is a smaller chance and worth less."""
        path = tmp_path / "yard.json"
        path.write_text(
            __import__("json").dumps(
                {
                    "name": "Yard",
                    "rows": ["#########", "#.......#", "#.......#", "#....U..#", "#.......#", "#########"],
                    "legend": {
                        "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
                        "U": {"name": "a dumpster", "tags": [], "blocks": True, "opaque": False, "cover": 2},
                    },
                }
            )
        )
        g = R.load_map(str(path))
        a = make_char("A", current={"holding": {"name": "stone", "tags": ["light", "throwable"]}})
        b, c = make_char("B"), make_char("C")
        R.place_scene(a, (2, 3), [], g)
        R.place_scene(b, (6, 3), [a], g)  # behind the dumpster on 5,3
        R.place_scene(c, (6, 1), [a, b], g)
        throw = next(x for x in R.all_actions(a) if x["id"] == "throw_object")
        assert R.shot_cover(throw, a, b, g)[0] == 2 and R.shot_cover(throw, a, c, g)[0] == 0
        scene = [a, b, c]
        assert AI.hit_chance(throw, a, b, scene, g) < AI.hit_chance(throw, a, c, scene, g)
        assert AI.value(throw, a, b, None, [a, b, c], grid=g) < AI.value(throw, a, c, None, [a, b, c], grid=g)

    def test_ducking_behind_the_bench(self, make_char, ground, tmp_path):
        path = tmp_path / "green.json"
        path.write_text(
            __import__("json").dumps(
                {
                    "name": "Green",
                    "rows": ["##########", "#........#", "#........#", "#....n...#", "#........#", "##########"],
                    "legend": {
                        "#": {"name": "the wall", "tags": ["wall"], "blocks": True},
                        "n": {"name": "a bench", "tags": [], "blocks": True, "cost": 2, "opaque": False, "cover": 1},
                    },
                }
            )
        )
        g = R.load_map(str(path))
        shooter = make_char(
            "S", speed=1, current={"holding": {"name": "crossbow", "tags": ["ranged"], "damage": "1d8"}}
        )
        R.place_scene(shooter, (1, 3), [], g)
        foes, threats = [shooter], {id(shooter): AI.threat(shooter)}
        behind, open_ = (6, 3), (6, 1)  # both 5 from the shooter, beyond their move; the bench on the line to 6,3
        assert R.cover_of((1, 3), behind, g) == 1 and R.cover_of((1, 3), open_, g) == 0
        assert AI.exposure(behind, foes, threats, grid=g) < AI.exposure(open_, foes, threats, grid=g)
        assert AI.COVER_SHARE * 2 < AI.REACH_SHARE  # out of sight stays safer than high cover


# =========================================================================== out of sight, control (ai-stall-and-hidden-threats)

DECK = paths.DATA / "maps" / "turret_deck.json"  # a deck between two hoardings, cells behind them out of sight
SNARE = migrate_action(
    {
        "id": "snare",
        "name": "snare",
        "category": "grapple",
        "target": "opponent",
        "range": ["striking"],
        "cost": 0,
        "attack": "AGI",
        "defense": "AGI|TEC",
        "set_range": "clinch",
    }
)
HAUL_DOWN = migrate_action(
    {
        "id": "haul_down",
        "name": "haul down",
        "category": "grapple",
        "target": "opponent",
        "range": ["clinch"],
        "cost": 0,
        "attack": "STR",
        "defense": "STR|AGI",
        "requires": {"target_not": ["prone"]},
        "on_hit": ["prone"],
    }
)
BIND = migrate_action(
    {
        "id": "bind",
        "name": "bind",
        "category": "grapple",
        "target": "opponent",
        "range": ["clinch"],
        "cost": 0,
        "attack": "STR",
        "defense": "STR|AGI",
        "to_hit": 1,
        "requires": {"target_has": ["prone"], "target_not": ["pinned"]},
        "on_hit": ["pinned"],
    }
)


def chains(make_char, name="Chains"):
    """A snare-and-bind fixture: no damage, only control (the moves of the shipped chains)."""
    return make_char(
        name,
        actions=copy.deepcopy([SNARE, HAUL_DOWN, BIND]),
        fixed=True,
        side="traps",
        stats={"STR": 6, "AGI": 6, "END": 8, "TEC": 4, "WIT": 0, "NRV": 10},
    )


def deck():
    return R.load_map(str(DECK))


class TestOutOfSight:
    """Out of a shooter's sight is no safer than out of its reach."""

    def test_behind_the_hoarding(self, make_char, ground, tmp_path, fight):
        g = deck()
        a, turret = make_char("A"), fixture(fight, "crossbow_turret", tmp_path)
        for c, cell in ((a, (2, 3)), (turret, (15, 1))):
            R.place_scene(c, cell, [a, turret], g)
        hidden, beyond, seen = (12, 3), (5, 3), (16, 3)
        assert R.shot_dist((15, 1), hidden, g) <= R.THROW_RANGE and not R.sees((15, 1), hidden, g)
        assert R.shot_dist((15, 1), beyond, g) > R.THROW_RANGE
        assert R.shot_dist((15, 1), seen, g) <= R.THROW_RANGE and R.sees((15, 1), seen, g)
        foes, threats = [turret], {id(turret): AI.threat(turret)}
        assert AI.exposure(hidden, foes, threats, grid=g) == AI.exposure(beyond, foes, threats, grid=g)
        assert AI.exposure(seen, foes, threats, grid=g) > AI.exposure(hidden, foes, threats, grid=g)

    def test_cover_never_beats_out_of_reach(self, make_char, ground, tmp_path):
        g = terrain_map(
            tmp_path,
            ["############", "#..........#", "#..........#", "#....n.....#", "#..........#", "############"],
            n={"name": "a bench", "tags": [], "blocks": True, "cost": 2, "opaque": False, "cover": 2},
        )
        shooter = make_char(
            "S", speed=1, current={"holding": {"name": "crossbow", "tags": ["ranged"], "damage": "1d8"}}
        )
        R.place_scene(shooter, (1, 3), [], g)
        foes, threats = [shooter], {id(shooter): AI.threat(shooter)}
        behind, beyond = (6, 3), (9, 3)  # high cover against the shooter; out of their range
        assert R.cover_of((1, 3), behind, g) == 2 and R.shot_dist((1, 3), beyond, g) > R.THROW_RANGE
        assert AI.exposure(behind, foes, threats, grid=g) >= AI.exposure(beyond, foes, threats, grid=g)


class TestControlThreat:
    """Control is a threat: snaring, knocking down, pinning count even without damage."""

    def test_next_to_the_chains(self, make_char, ground):
        a, ch = make_char("A"), chains(make_char)
        put([a, ch], (1, 1), (5, 5))
        assert AI.threat(ch) > 0
        foes, threats = [ch], {id(ch): AI.threat(ch)}
        assert AI.exposure((5, 4), foes, threats) > AI.exposure((1, 8), foes, threats)

    def test_a_blow_on_the_chains_is_worth_the_threat(self, make_char, ground):
        a, ch = make_char("A"), chains(make_char)
        put([a, ch], (4, 5), (5, 5))
        assert AI.menace(ch, a, [a, ch]) > 0
        jab = next(x for x in R.all_actions(a) if x["id"] == "jab")
        parts: list = []
        assert AI.value(jab, a, ch, None, [a, ch], why=parts) > 0
        assert any(lab == AI.TRAP_PART and x > 0 for lab, x in parts)

    def test_breaking_free(self, make_char, ground):
        a, ch = make_char("A"), chains(make_char)
        put([a, ch], (4, 5), (5, 5))
        clinch(a, ch)  # snared
        free = next(x for x in R.all_actions(a) if x["id"] == "break_free")
        assert AI.value(free, a, ch, None, [a, ch]) > -AI.stamina_cost(a, free["cost"])


class TestPackmates:
    """Copies of one creature template are a pack (side_of()): the AI never attacks a packmate."""

    def test_no_attack_on_a_packmate_in_a_stall(self, make_char):
        w1 = make_char("Woman 1", creature="woman")
        w2 = make_char("Woman 2", creature="woman")
        foe = make_char("Zoya")
        scene = put([w1, w2, foe], (2, 2), (3, 2), (8, 7))  # the enemy far out of reach; the packmate next to her
        assert AI.allied(w1, w2) and not AI.allied(w1, foe)
        ranked = AI.suggest(w1, scene, ENV, stall=6)  # a long stall: idle moves cost more
        on_mate = [r["action"]["id"] for r in ranked if r["target"] is w2]
        assert not any(AI.attacks(r["action"], w1, w2, scene) for r in ranked if r["target"] is w2), on_mate
        assert ranked[0]["target"] is not w2, AI.explain(ranked[0])

    def test_help_on_a_packmate_is_still_offered(self, make_char):
        w1 = make_char("Woman 1", creature="woman")
        w2 = make_char("Woman 2", creature="woman", current={"hp": 0, "conditions": {"down": None}})
        foe = make_char("Zoya")
        scene = put([w1, w2, foe], (2, 2), (3, 2), (8, 7))
        moves = AI.moves(w1, scene, R.all_actions(w1), ENV, scene)
        assert any(m.action["id"] == "help" and m.target is w2 for m in moves)
        assert not any(m.action["id"] == "grab" and m.target is w2 for m in moves)
