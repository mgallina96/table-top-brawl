"""ai-attitudes: aggressive, defensive, passive, avoiding and follow; who attacked whom (`provoked_by`); harmless foes
come last (fight-ai).

Synthetic fighters (every stat 5) from conftest on the default arena (10x10, walls on the border, the door at 4,9).
"""

from __future__ import annotations

import json

import pytest

from conftest import ScriptedDice, clinch, spawn_creature, use_grid
from fights.engine import ai as AI
from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine import session as SS

ENV = {"open"}
DOOR = (4, 9)


def put(chars, *cells):
    """Place `chars` on `cells`, in order."""
    for c, cell in zip(chars, cells, strict=True):
        R.place_scene(c, cell, chars)
    return chars


def act(c, aid):
    return next(a for a in R.all_actions(c) if a["id"] == aid)


def end_of(m, actor):
    """Where a move (a Move or a suggest() entry) leaves the actor."""
    if isinstance(m, dict):
        return tuple(m.get("then") or m.get("to") or R.position(actor))
    return tuple(m.then or m.to or R.position(actor))


def steps_to(cell, goal):
    return R.path_steps(R.default_grid(), goal)[tuple(cell)]


def mv(a, target, aim=None):
    return AI.Move(a, target, None, None, aim=aim)


def flee(c, frm, scene):
    return c.session.act(
        R.Command(actor=c, action=act(c, "flee"), target=frm, others=scene, env=ENV),
        ScriptedDice({"attack": 9, "defense": 2}),
    )


def all_moves(actor, scene, **kw):
    return AI.moves(actor, scene, R.all_actions(actor), ENV, scene, **kw)


# =========================================================================== an attitude per fighter


class TestAttitudeOf:
    def test_no_attitude_is_aggressive(self, make_char):
        a, b = make_char("A"), make_char("B")
        put([a, b], (3, 4), (6, 4))
        assert AI.attitude_of(a) == "aggressive" and AI.attitude_of(a, {}) == "aggressive"

        def ranked(**kw):
            return [
                (r["action"]["id"], (r["target"] or {}).get("name"), r["to"], round(r["score"], 6))
                for r in AI.suggest(a, [a, b], ENV, **kw)
            ]

        now = ranked(attitudes={})
        with AI.all_aggressive():  # what the AI did before attitudes: everyone plays aggressive
            before = ranked()
        assert now == before

    def test_the_fights_override_wins(self, make_char):
        a = make_char("A", attitude="passive")
        assert AI.attitude_of(a) == "passive"
        assert AI.attitude_of(a, {"A": "defensive"}) == "defensive"
        with AI.attitudes_in({"A": "defensive"}):
            assert AI.attitude_of(a) == "defensive"
        assert AI.attitude_of(make_char("B"), {"B": "timid"}) == "aggressive"  # an unknown value: aggressive

    def test_the_rating_plays_everyone_aggressive(self, make_char):
        a = make_char("A", attitude="avoiding")
        with AI.all_aggressive():
            assert AI.attitude_of(a, {"A": "passive"}) == "aggressive"


# =========================================================================== harmful and harmless


class TestHarmless:
    def test_breaking_free_is_harmless(self, make_char):
        a, b = make_char("A", attitude="passive"), make_char("B")
        put([a, b], (4, 4), (5, 4))
        clinch(b, a)
        ids = {m.action["id"] for m in all_moves(a, [a, b])}
        assert "break_free" in ids and "jab" not in ids
        bf = next(m for m in all_moves(a, [a, b]) if m.action["id"] == "break_free")
        assert not AI.harmful(bf, a, [a, b])

    def test_a_jab_on_an_enemy_is_harmful_and_on_nobody_isnt(self, make_char):
        a, b = make_char("A"), make_char("B")
        put([a, b], (4, 4), (5, 4))
        assert AI.harmful(mv(act(a, "jab"), b), a, [a, b])
        assert not AI.harmful(mv(act(a, "guard"), None), a, [a, b])
        assert not AI.harmful(mv(act(a, "back_off"), b), a, [a, b])


# =========================================================================== passive


class TestPassive:
    def test_a_bystander_covers_up(self, make_char):
        woman, thug = make_char("Woman", attitude="passive"), make_char("Thug")
        put([woman, thug], (4, 4), (5, 4))
        ranked = AI.suggest(woman, [woman, thug], ENV)
        assert ranked
        for r in ranked:
            m = mv(r["action"], r["target"], aim=r.get("aim"))
            assert not AI.harmful(m, woman, [woman, thug]), r["action"]["id"]
            assert r["action"]["id"] not in ("slap", "flee")
        assert ranked[0]["action"]["id"] in ("guard", "back_off", "wait", "catch_breath", "brace", "sprint")

    def test_cornered_and_hit(self, make_char):
        man, b = make_char("Man", attitude="passive"), make_char("B")
        put([man, b], (1, 4), (2, 4))
        man.session.set_status(man, {**man.status, "conditions": {"cornered": None}})
        out = b.session.resolve(
            R.Command(actor=b, action=act(b, "jab"), target=man, others=()),
            ScriptedDice({"attack": 9, "defense": 2, "damage": 1}),
        )
        assert out.of(EV.WantsToYield, who="Man")  # no nerve die was asked for (ScriptedDice would fail)
        assert (R.compulsion(man) or {}).get("yield")

    def test_hit_in_the_open_is_no_yield(self, make_char):
        man, b = make_char("Man", attitude="passive"), make_char("B")
        put([man, b], (4, 4), (5, 4))
        out = b.session.resolve(
            R.Command(actor=b, action=act(b, "jab"), target=man, others=()),
            ScriptedDice({"attack": 9, "defense": 2, "damage": 1}),
        )
        assert not out.of(EV.WantsToYield) and R.compulsion(man) is None


# =========================================================================== avoiding


class TestAvoiding:
    def test_running_for_the_door(self, make_char):
        woman, thug = make_char("Woman", attitude="avoiding"), make_char("Thug")
        put([woman, thug], DOOR, (5, 2))
        for deep in (False, True):
            best = AI.suggest(woman, [woman, thug], ENV, deep=deep)[0]
            assert best["action"]["id"] == "flee", AI.explain(best)
        out = flee(woman, thug, [woman, thug])
        assert out.has(EV.Fled) and not R.on_grid(woman)

    def test_heading_for_the_door(self, make_char):
        woman, thug = make_char("Woman", attitude="avoiding"), make_char("Thug")
        put([woman, thug], (4, 4), (4, 1))  # five steps from the door, the thug three cells away on the other side
        assert steps_to((4, 4), DOOR) == 5
        best = AI.suggest(woman, [woman, thug], ENV)[0]
        assert steps_to(end_of(best, woman), DOOR) < 5, AI.explain(best)

    def test_on_a_map_with_no_exit_the_safest_cell(self, make_char, tmp_path):
        woman, thug = make_char("Woman", attitude="avoiding"), make_char("Thug")
        path = tmp_path / "box.json"
        path.write_text(
            json.dumps(
                {
                    "name": "Box",
                    "rows": ["#######", "#.....#", "#.....#", "#######"],
                    "legend": {"#": {"name": "the wall", "tags": ["wall"], "blocks": True}},
                }
            )
        )
        g = R.load_map(str(path))
        use_grid(woman.session, g)
        for c, cell in ((woman, (2, 1)), (thug, (1, 1))):
            R.place_scene(c, cell, [woman, thug], g)
        best = AI.suggest(woman, [woman, thug], ENV, grid=g)[0]
        assert R.cell_dist(end_of(best, woman), (1, 1)) > 1, AI.explain(best)


# =========================================================================== defensive


class TestDefensive:
    def test_holding_its_ground(self, make_char):
        d, e = make_char("D", attitude="defensive"), make_char("E")
        put([d, e], (2, 4), (6, 4))
        opts = all_moves(d, [d, e])
        assert opts
        assert all(R.dist_to_cell(e, end_of(m, d)) >= 4 for m in opts)
        assert R.cell_dist(end_of(AI.suggest(d, [d, e], ENV)[0], d), (6, 4)) >= 4

    def test_answering_an_attack(self, make_char, fight):
        d, e = make_char("D", attitude="defensive"), make_char("E")
        put([d, e], (2, 4), (6, 4))
        bottle = next(o for o in R.common_objects() if o["name"] == "beer bottle")
        e.session.set_status(e, {**e.status, "holding": dict(bottle)})
        out = e.session.resolve(
            R.Command(
                actor=e, action=act(e, "throw_object"), target=d, object=e.status["holding"], others=[d, e], env=ENV
            ),
            ScriptedDice({"attack": 2, "defense": 9}),
        )
        assert out.has(EV.Attacked) and R.provoked_by(d) == ["E"]
        opts = all_moves(d, [d, e])
        assert any(R.dist_to_cell(e, end_of(m, d)) < 4 or (m.target is e and AI.Q.closing(m.action)) for m in opts)

    def test_in_reach_is_enough(self, make_char):
        d, e = make_char("D", attitude="defensive"), make_char("E")
        put([d, e], (4, 4), (5, 4))
        assert any(m.action["id"] == "jab" and m.target is e and m.to is None for m in all_moves(d, [d, e]))

    def test_no_walk_up_to_hit_who_never_attacked(self, make_char):
        d, e = make_char("D", attitude="defensive"), make_char("E")
        put([d, e], (3, 4), (5, 4))  # two apart: a jab needs a step first
        assert not any(m.target is e and AI.harmful(m, d, [d, e]) for m in all_moves(d, [d, e]))


# =========================================================================== follow


class TestFollow:
    def test_staying_with_the_rescuer(self, make_char):
        woman, hero = make_char("Woman", attitude="follow", side="good"), make_char("Hero", side="good")
        thug = make_char("Thug")
        put([woman, hero, thug], (2, 2), (6, 2), (7, 7))
        assert AI.leader_of(woman, [woman, hero, thug]) is hero
        best = AI.suggest(woman, [woman, hero, thug], ENV)[0]
        assert R.dist_to_cell(hero, end_of(best, woman)) == 1, AI.explain(best)

    def test_out_with_the_rescuer(self, make_char):
        woman, hero = make_char("Woman", attitude="follow", side="good"), make_char("Hero", side="good")
        thug = make_char("Thug")
        put([woman, hero, thug], DOOR, (3, 8), (7, 2))
        flee(hero, thug, [woman, hero, thug])
        assert not R.on_grid(hero)
        assert AI.leader_of(woman, [woman, hero, thug]) is None and AI.heads_out(woman, [woman, hero, thug])
        assert AI.suggest(woman, [woman, hero, thug], ENV)[0]["action"]["id"] == "flee"

    def test_nobody_to_follow(self, make_char):
        woman, friend = (
            make_char("Woman", attitude="follow", side="good"),
            make_char("F", side="good", attitude="passive"),
        )
        thug = make_char("Thug")
        put([woman, friend, thug], (4, 4), (6, 6), (4, 1))
        scene = [woman, friend, thug]
        assert AI.leader_of(woman, scene) is None and AI.heads_out(woman, scene)
        best = AI.suggest(woman, scene, ENV)[0]
        assert steps_to(end_of(best, woman), DOOR) < steps_to((4, 4), DOOR), AI.explain(best)


# =========================================================================== who attacked them


class TestProvokedBy:
    def test_a_miss_still_counts(self, make_char):
        a, b = make_char("a"), make_char("b")
        put([a, b], (4, 4), (5, 4))
        out = a.session.resolve(
            R.Command(actor=a, action=act(a, "jab"), target=b, others=()), ScriptedDice({"attack": 1, "defense": 9})
        )
        assert out.of(EV.Attacked)[0].result == "miss"
        assert R.provoked_by(b) == ["a"] and R.provoked_by(a) == []
        a.session.resolve(
            R.Command(actor=a, action=act(a, "jab"), target=b, others=()), ScriptedDice({"attack": 1, "defense": 9})
        )
        assert R.provoked_by(b) == ["a"]  # no repeats

    def test_a_trap_is_no_grudge(self, make_char, fight, tmp_path):
        b = make_char("B")
        (trap,) = spawn_creature(fight, "blade_trap", tmp_path / "den")
        put([b, trap], (4, 5), (5, 5))
        swing = next(a for a in trap["actions"] if a["id"] == "swing")
        out = trap.session.resolve(
            R.Command(actor=trap, action=swing, target=b, others=()),
            ScriptedDice({"attack": 9, "defense": 2, "damage": 1}),
        )
        assert out.has(EV.Attacked) and R.provoked_by(b) == []

    def test_a_replay_rebuilds_it(self, make_char, fight):
        a, b = make_char("A"), make_char("B")
        put([a, b], (4, 4), (5, 4))
        a.session.act(
            R.Command(actor=a, action=act(a, "jab"), target=b, others=[a, b], env=ENV),
            ScriptedDice({"attack": 1, "defense": 9}),
        )
        assert R.provoked_by(b) == ["A"]
        again = SS.replay(fight.folder)
        assert again.state.fighters["B"]["provoked_by"] == ["A"]
        assert SS.read_state(fight.folder)[0]["fighters"]["B"]["provoked_by"] == ["A"]

    def test_a_fresh_status_has_no_key(self, make_char):
        a = make_char("A")
        assert "provoked_by" not in a.status and R.provoked_by(a) == []


# =========================================================================== harmless foes last (fight-ai)


class TestHarmlessFoesLast:
    def test_the_thug_ignores_the_bystander(self, make_char):
        thug, woman, brawler = make_char("Thug"), make_char("Woman", attitude="passive"), make_char("Brawler")
        put([thug, woman, brawler], (2, 4), (4, 4), (8, 4))
        scene = [thug, woman, brawler]
        assert AI.live_foes(thug, scene) == [brawler]
        best = AI.suggest(thug, scene, ENV)[0]
        assert best["target"] is not woman
        assert R.dist_to_cell(brawler, end_of(best, thug)) < R.dist_to_cell(brawler, (2, 4)), AI.explain(best)

    def test_nobody_else_left(self, make_char):
        thug, woman, brawler = make_char("Thug"), make_char("Woman", attitude="passive"), make_char("Brawler")
        put([thug, woman, brawler], (2, 4), (4, 4), (8, 4))
        brawler.session.set_status(brawler, {**brawler.status, "hp": 0, "conditions": {"down": None}})
        assert woman in AI.live_foes(thug, [thug, woman, brawler])

    def test_no_fear_of_a_bystander(self, make_char, monkeypatch):
        thug, man = make_char("Thug"), make_char("Man", attitude="passive")
        put([thug, man], (4, 4), (5, 4))
        seen = []
        real = R.resolve_scene

        def spy(actor, a, target, *args, **kw):
            if R.fid(actor) == "Man":
                seen.append(
                    (
                        a["id"],
                        AI.harmful(
                            mv(a, target, aim=kw.get("aim")), actor, [actor, target] if target is not None else [actor]
                        ),
                    )
                )
            return real(actor, a, target, *args, **kw)

        monkeypatch.setattr(R, "resolve_scene", spy)
        AI.suggest(thug, [thug, man], ENV)
        assert seen and not any(h for _, h in seen), seen
        assert not any(aid == "flee" for aid, _ in seen)
