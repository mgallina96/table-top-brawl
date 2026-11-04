"""The stall clock (ai-breaks-standoffs): idle moves (ai.idle()), the quiet-round count (ai.Stall) and the pressure
suggest(..., stall=) puts on idle moves while a fight stalls.

Synthetic fighters from conftest on the default arena (10x10, walls on the border).
"""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from fights.engine import ai as AI
from fights.engine import resolve as R
from fights.engine.steps.migrate import migrate_action
from conftest import use_grid, Dice, ScriptedDice, common, Ground, spawn_creature, rec, Events, clinch, arrange

ENV = set()
PAIR = Path(__file__).resolve().parent / "fixtures" / "taunt_loop_pair.json"
STEADY = migrate_action(
    {
        "id": "steady",
        "name": "steady",
        "category": "defense",
        "target": "self",
        "cost": 0,
        "self_conditions": [{"cond": "bolstered", "turns": 1}],
        "description": "Gathers themselves.",
    }
)
HOTEL_VOICE = migrate_action(
    {
        "id": "hotel_voice",
        "name": "hotel voice",
        "category": "defense",
        "target": "self",
        "cost": 1,
        "self_conditions": ["guarding"],
        "description": "A cover up by another name.",
    }
)


@pytest.fixture(autouse=True)
def ground(fight):
    return Ground(fight)


def put(chars, *cells):
    for c, cell in zip(chars, cells, strict=True):
        R.place_scene(c, cell, chars)
    return chars


def act(aid: str, c: dict | None = None) -> dict:
    if c is not None:
        return next(a for a in R.all_actions(c) if a["id"] == aid)
    return common(aid)


def move(a: dict, to=None, target=None) -> AI.Move:
    return AI.Move(a, target, None, None, to)


def knock_out(c: dict) -> None:
    """Down, the way a beating leaves them (HP 0, `down` and `wounded`)."""
    R.st(c)["hp"] = 0
    R.knock_down(c, Events())


class TestIdle:
    @pytest.fixture
    def duo(self, make_char):
        a, b = make_char("A", actions=[HOTEL_VOICE]), make_char("B")
        return put([a, b], (2, 4), (7, 4))

    def test_cover_up_and_a_sheets_own_variant(self, duo):
        a, b = duo
        assert AI.idle(move(act("guard")), a, duo)
        assert AI.idle(move(act("hotel_voice", a)), a, duo)  # only gives guarding: idle without being listed
        assert AI.idle(move(act("brace")), a, duo)

    def test_wait_in_place_and_a_suggest_entry(self, duo):
        a, _ = duo
        assert AI.idle(move(act("wait")), a, duo)
        assert AI.idle({"action": act("wait"), "target": None, "to": None}, a, duo)

    def test_walking_closer_is_not_idle_a_retreat_is(self, duo):
        a, _ = duo
        assert not AI.idle(move(act("wait"), (4, 4)), a, duo)  # 5 -> 3 steps from B
        assert AI.idle(move(act("wait"), (1, 4)), a, duo)  # backs away
        assert AI.idle(move(act("wait"), (2, 3)), a, duo)  # sideways: no closer
        assert not AI.idle(move(act("guard"), (4, 4)), a, duo)  # covering up on the way in is progress

    def test_a_march_is_not_idle_even_scored_without_its_enemy(self, duo):
        """A big fight scores a far fighter's moves on their neighbourhood only: the enemy they march to can be
        missing from that scene, and the march must still not count as idle (it used to get the stall pressure like
        resting, so a far fighter on the bridge sprinted and caught breath for good instead of walking on)."""
        a, _ = duo
        alone = [a]  # the scene without B, as suggest_near() sees it when B is beyond the horizon
        march = AI.Move(act("wait"), None, None, None, (4, 4), extra=((f"{AI.LATER}advancing on B", 1.0),))
        assert not AI.idle(march, a, alone)
        assert not AI.idle({"action": act("wait"), "target": None, "to": (4, 4), "parts": list(march.extra)}, a, alone)
        assert AI.idle(move(act("wait"), (4, 4)), a, alone)  # the same step without the march: nobody to get closer to

    def test_walking_to_a_body_is_idle(self, duo):
        a, b = duo
        knock_out(b)
        assert AI.idle(move(act("wait"), (4, 4)), a, duo)  # down at A's lethality (down): no live foe

    def test_get_up_is_not_idle(self, duo):
        a, _ = duo
        R.st(a)["conditions"]["prone"] = None
        assert not AI.idle(move(act("get_up")), a, duo)

    def test_catch_breath_when_spent_and_when_not(self, duo):
        a, _ = duo
        assert AI.idle(move(act("catch_breath")), a, duo)  # 10 of 10
        R.st(a)["stamina"] = 5
        assert AI.idle(move(act("catch_breath")), a, duo)  # half: still idle
        R.st(a)["stamina"] = 2
        assert not AI.idle(move(act("catch_breath")), a, duo)  # a quarter: resting when spent

    def test_opponent_actions_never_are(self, duo):
        a, b = duo
        assert not AI.idle(move(act("jab"), target=b), a, duo)
        assert not AI.idle(move(act("close_in"), (4, 4), b), a, duo)
        knock_out(b)
        assert not AI.idle(move(act("close_in"), (3, 4), b), a, duo)

    def test_pick_up_and_flee_are_not(self, duo):
        a, _ = duo
        assert not AI.idle(move(act("pick_up")), a, duo)
        assert not AI.idle(move(migrate_action({"id": "run", "target": "self", "flee": True})), a, duo)


class TestClock:
    @pytest.fixture
    def trio(self, make_char):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        return put([a, b, c], (2, 2), (7, 2), (2, 7))

    def turn(self, clock, chars, change=None, n=3):
        before = AI.Stall.view(chars)
        if change:
            change()
        return clock.note(before, AI.Stall.view(chars), n)

    def test_rounds_are_counted_by_order_length(self, trio):
        clock = AI.Stall()
        for k in range(1, 7):
            assert not self.turn(clock, trio)
            assert clock.quiet == k // 3 and clock.run == k
        assert clock.quiet == 2

    def test_a_hit_resets_it(self, trio):
        clock = AI.Stall()
        for _ in range(6):
            self.turn(clock, trio)
        assert clock.quiet == 2
        assert self.turn(clock, trio, lambda: R.st(trio[1]).update(hp=R.st(trio[1])["hp"] - 3))
        assert clock.quiet == 0 and clock.run == 0

    def test_conditions_and_words_dont_reset_it(self, trio):
        a, b, c = trio
        clock = AI.Stall()
        for _ in range(3):
            self.turn(clock, trio)
        assert not self.turn(clock, trio, lambda: R.st(a)["conditions"].update(guarding=None))
        assert not self.turn(clock, trio, lambda: R.st(a)["conditions"].update(rattled=1))  # a taunt that lands
        assert not self.turn(clock, trio, lambda: R.compel(a, b, common("compel_duel"), None, Events()))  # call out
        assert R.compulsion(b)
        assert clock.quiet == 2

    def test_a_taunt_turn_doesnt_reset_it(self, trio, monkeypatch):
        """A real taunt that works: rattled, no harm done; the clock goes on counting."""
        a, b, c = trio
        clock = AI.Stall()
        for _ in range(3):
            self.turn(clock, trio)
        R.place_scene(a, (6, 2), trio)  # next to B
        clock.best_gap = 1
        taunt = next(x for x in R.all_actions(a) if x["id"] == "taunt")
        before = AI.Stall.view(trio)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=taunt, target=b, others=trio), ScriptedDice({"attack": 10, "defense": 1})
            )
        )
        R.cleanup_scene(trio)
        assert ev["result"] in ("hit", "crit") and "rattled" in R.st(b)["conditions"]
        assert not clock.note(before, AI.Stall.view(trio), 3)
        assert clock.quiet == 1 and clock.run == 4

    def test_harm_resets_it(self, trio):
        a, b, _ = trio
        a.session.set_range(a, b, "striking")  # next to each other: a pin needs a clinch
        for change in (
            lambda: arrange(a, pinned_by="B"),
            lambda: arrange(a, submission_hold={"by": "B", "action": "x", "name": "x"}),
            lambda: R.st(b)["conditions"].update(unconscious=2),
        ):  # out cold, no HP lost
            clock = AI.Stall()
            for _ in range(3):
                self.turn(clock, trio)
            assert clock.quiet == 1
            assert self.turn(clock, trio, change)
            assert clock.quiet == 0

    def test_back_and_forth_stays_quiet(self, trio):
        a = trio[0]
        clock = AI.Stall()
        assert self.turn(clock, trio, lambda: R.place_scene(a, (3, 2), trio))  # 5 -> 4: a new low
        for k in range(6):  # back, forth, back ...: never below the low
            cell = (2, 2) if k % 2 == 0 else (3, 2)
            assert not self.turn(clock, trio, lambda cell=cell: R.place_scene(a, cell, trio))
        assert clock.quiet == 2
        assert self.turn(clock, trio, lambda: R.place_scene(a, (4, 2), trio))  # closer than ever: progress
        assert clock.quiet == 0

    def test_a_body_is_no_gap(self, trio):
        a, b, c = trio
        assert AI.gap(trio) == 5
        knock_out(b)
        knock_out(c)
        assert AI.gap(trio) is None  # nobody left who can act against a live foe

    def test_skipped_turns_count(self, trio):
        a, b, c = trio
        knock_out(c)
        clock = AI.Stall()
        rng = Dice(1)
        for _ in range(3):
            before = AI.Stall.view(trio)
            R.upkeep_scene(c, rng)  # c is down: the turn is skipped, and still counts
            assert not clock.note(before, AI.Stall.view(trio), 3)
        assert clock.quiet == 1


class TestPressure:
    def test_the_pressure_grows_from_quiet_rounds(self):
        assert [AI.stall_pressure(n) for n in range(6)] == [0, 0, 1.0, 2.0, 3.0, 4.0]

    def test_idle_moves_get_the_part_and_others_dont(self, make_char):
        a, b = put([make_char("A"), make_char("B")], (2, 4), (7, 4))
        for stall in (0, 1):  # a fight in progress, or quiet for a round only: no pressure
            assert not any(
                p[0] == AI.STALLING for r in AI.suggest(a, [a, b], ENV, deep=False, stall=stall) for p in r["parts"]
            )
        calm = AI.suggest(a, [a, b], ENV, deep=False)
        ranked = AI.suggest(a, [a, b], ENV, deep=False, stall=3)
        assert ranked
        for r in ranked:
            parts = [x for label, x in r["parts"] if label == AI.STALLING]
            if AI.idle(r, a, [a, b]):
                assert parts == [-2.0] and r["stalling"] == 2.0
                assert "stalling -2.0" in AI.explain(r, top=1)  # said whatever the cut
            else:
                assert parts == [] and "stalling" not in r
        assert len(calm) == len(ranked)
        assert [r["score"] for r in ranked] == sorted((r["score"] for r in ranked), reverse=True)

    def test_played_out_moves_lose_it_too(self, make_char):
        a, b = put([make_char("A", actions=[STEADY]), make_char("B")], (1, 4), (7, 4))
        calm = {r["action"]["id"]: r for r in AI.suggest(a, [a, b], ENV) if r.get("simulated")}
        hot = {r["action"]["id"]: r for r in AI.suggest(a, [a, b], ENV, stall=2) if r.get("simulated")}
        assert "steady" in calm and "steady" in hot
        assert hot["steady"]["score"] == pytest.approx(calm["steady"]["score"] - 1.0)
        assert hot["steady"]["heuristic"] == pytest.approx(calm["steady"]["heuristic"] - 1.0)

    def test_suggest_stays_pure(self, make_char):
        a, b = put([make_char("A"), make_char("B")], (2, 4), (7, 4))
        before = (R.st(a), R.st(b))
        snap = [repr(s) for s in before]
        AI.suggest(a, [a, b], ENV, stall=5)
        assert [repr(s) for s in (R.st(a), R.st(b))] == snap
        again = AI.suggest(a, [a, b], ENV, stall=5)
        assert [r["score"] for r in again] == [r["score"] for r in AI.suggest(a, [a, b], ENV, stall=5)]

    def test_a_standoff_breaks(self, make_char):
        """Two lone fighters 6 apart whose best move is to gather themselves (a sheet's own cover up): without the
        pressure they never move; with it one of them closes in within 4 quiet rounds."""

        def play(pressure: bool) -> int | None:
            a, b = make_char("A", actions=[STEADY]), make_char("B", actions=[STEADY])
            chars = put([a, b], (1, 4), (7, 4))
            clock, rng = AI.Stall(), Dice(3)
            for t in range(16):
                c = chars[t % 2]
                before = AI.Stall.view(chars)
                r = AI.suggest(c, chars, ENV, budget=AI.FIGHT, stall=clock.quiet if pressure else 0)[0]
                if not AI.idle(r, c, chars):
                    return clock.quiet
                c.session.resolve(
                    R.Command(
                        actor=c,
                        action=r["action"],
                        target=r["target"],
                        object=r["object"],
                        others=chars,
                        compel_target=r["compel_target"],
                        to=r.get("to"),
                    ),
                    rng,
                )
                R.cleanup_scene(chars)
                clock.note(before, AI.Stall.view(chars), len(chars))
            return None

        assert play(False) is None  # the standoff as it is today
        broke = play(True)
        assert broke is not None and AI.QUIET_ROUNDS <= broke <= 4

    def test_clinched_with_a_body_walks_away(self, make_char, tmp_path):
        """A survivor clinched with someone they put down isn't held (reclinch-downed): the clinch holds nobody, so
        they march off towards the enemy left, calm or under pressure."""
        from test_path import open_map

        grid = open_map(tmp_path)
        z, body, far = make_char("Z"), make_char("Body"), make_char("Far")
        chars = [z, body, far]
        for c, cell in ((z, (2, 25)), (body, (3, 25)), (far, (40, 25))):
            R.place_scene(c, cell, chars, grid)
        clinch(z, body)
        knock_out(body)
        assert R.move_block(z) is None and R.move_block(z, chars) is None  # the fight knows Body can't act
        for stall in (0, 3):
            best = AI.suggest(z, chars, ENV, grid=grid, budget=AI.FIGHT, stall=stall)[0]
            assert best["action"]["id"] != "break_free" and not AI.idle(best, z, chars, grid=grid)


# =========================================================================== ai-stall-and-hidden-threats


class TestWords:
    """A move whose only effect on its target is words is idle, whatever it is aimed at."""

    @pytest.fixture
    def duo(self, make_char):
        a, b = make_char("A"), make_char("B")
        return put([a, b], (2, 4), (7, 4))

    def test_a_taunt_is_idle_a_blow_is_not(self, duo):
        a, b = duo
        R.place_scene(a, (6, 4), duo)  # next to B
        assert AI.idle(move(act("taunt"), target=b), a, duo)
        assert AI.idle({"action": act("taunt"), "target": b, "to": None}, a, duo)
        assert AI.idle(move(act("compel_duel"), target=b), a, duo)  # a compulsion is words too
        assert not AI.idle(move(act("jab"), target=b), a, duo)
        assert not AI.idle(move(act("feint"), target=b), a, duo)  # off balance: harm

    def test_taunting_on_the_way_in_is_progress_and_back_out_is_not(self, duo):
        a, b = duo
        assert not AI.idle(move(act("taunt"), (4, 4), b), a, duo)  # 5 -> 3 steps from B
        assert AI.idle(AI.Move(act("taunt"), b, None, None, (4, 4), then=(2, 4)), a, duo)  # taunts and steps back
        assert AI.idle(AI.Move(act("taunt"), b, None, None, None, then=(1, 4)), a, duo)

    def test_taunts_get_the_stalling_part(self, duo):
        a, b = duo
        R.place_scene(a, (6, 4), duo)
        ranked = AI.suggest(a, duo, ENV, deep=False, stall=AI.QUIET_ROUNDS)
        taunts = [r for r in ranked if r["action"]["id"] == "taunt"]
        assert taunts and all((AI.STALLING, -1.0) in r["parts"] for r in taunts)
        assert not any(AI.STALLING in dict(r["parts"]) for r in ranked if r["action"]["id"] == "jab")


class TestFixturesOnTheClock:
    """Harm done by a fixture alone, or done to one, doesn't make a turn active."""

    @pytest.fixture
    def scene(self, make_char, tmp_path, fight):
        a, b = make_char("A"), make_char("B")
        (turret,) = spawn_creature(fight, "crossbow_turret", tmp_path / "den")
        return put([a, b, turret], (2, 2), (7, 2), (5, 7))

    def turn(self, clock, chars, actor, change):
        before = AI.Stall.view(chars, actor=actor)
        change()
        return clock.note(before, AI.Stall.view(chars, actor=actor), len(chars))

    def test_the_turrets_dont_keep_it_going(self, scene):
        a, b, turret = scene
        clock = AI.Stall()
        for _ in range(3):
            self.turn(clock, scene, a, lambda: None)
        assert clock.quiet == 1
        assert not self.turn(clock, scene, turret, lambda: R.st(a).update(hp=R.st(a)["hp"] - 4))  # a bolt
        assert not self.turn(clock, scene, a, lambda: R.st(turret).update(hp=R.st(turret)["hp"] - 4))  # hits it
        assert clock.quiet == 1 and clock.run == 5
        assert self.turn(clock, scene, a, lambda: R.st(b).update(hp=R.st(b)["hp"] - 3))  # a fighter's blow
        assert clock.quiet == 0


def ranked_entry(aid: str, score: float, *, simulated: bool) -> dict:
    """A suggest() entry for the promotion test: only what promoted() reads."""
    r = {"action": {"id": aid}, "target": None, "score": score, "parts": []}
    if simulated:
        r.update(simulated=True, heuristic=score)
    return r


class TestPromotion:
    """A sunk repeat promotes another move: the best one not played out is played out too."""

    def test_taunts_all_penalised(self):
        sims = [ranked_entry("taunt", 2.0, simulated=True) for _ in range(3)]
        slap, wait = ranked_entry("slap", 0.4, simulated=False), ranked_entry("wait", 0.1, simulated=False)
        ranked = [*sims, slap, wait]

        def by(table):
            return lambda r: table.get(r["action"]["id"], 0.0)

        assert AI.promoted(ranked, by({"taunt": 12.5})) is slap
        assert AI.promoted(ranked, by({"taunt": 1.0})) is None  # still ahead of the slap
        assert AI.promoted(ranked, by({})) is None  # nothing penalised: nothing to promote
        assert AI.promoted(ranked, by({"taunt": 12.5, "slap": 1.0})) is wait  # the best one not penalised
        sims[1]["action"] = {"id": "jab"}  # one played-out move not penalised
        assert AI.promoted(ranked, by({"taunt": 12.5})) is None

    def test_suggest_plays_the_promoted_move_out(self, make_char):
        a, b = make_char("A"), make_char("B")
        chars = put([a, b], (4, 4), (5, 4))
        first = AI.suggest(a, chars, ENV)
        sunk = {r["action"]["id"] for r in first if r.get("simulated")}
        mem, fp = AI.Repeats(), ("situation",)
        for aid in sunk:
            for _ in range(4):
                mem.record("A", aid, fp)
        ranked = AI.suggest(a, chars, ENV, repeats=mem.penalty("A", fp))
        sims = [r for r in ranked if r.get("simulated")]
        extra = [r for r in sims if r["action"]["id"] not in sunk]
        assert len(sims) == len([r for r in first if r.get("simulated")]) + 1 and len(extra) == 1
        assert mem.rank(ranked, "A", fp)[0] is extra[0]  # its playout beats the sunk ones


def deck_fight(make_char, tmp_path, seed: int, rounds: int = 30) -> int | None:
    """AI-vs-AI on the Turret Deck as the fight screen plays it: A snared by the chains, B two cells off, two
    turrets whose range covers the cells behind the hoardings (the pair is two dodgers whose moves looped on The
    Bridge, tests/fixtures/taunt_loop_pair.json). The round a fighter's blow landed or the fight ended; None when
    neither happened within `rounds`."""
    from test_ai_grid import chains, deck

    g = deck()
    pair = json.loads(PAIR.read_text(encoding="utf-8"))
    a, b = (make_char(name, **pair[key]) for name, key in (("A", "held"), ("B", "taunter")))
    ch = chains(make_char)
    turrets = spawn_creature(a.session, "crossbow_turret", tmp_path / "den", count=2)
    chars = [a, b, ch, *turrets]
    for c, cell in ((ch, (6, 3)), (a, (5, 3)), (b, (7, 3)), (turrets[0], (15, 1)), (turrets[1], (15, 5))):
        R.place_scene(c, cell, chars, g)
    clinch(a, ch)
    rng = Dice(seed)
    order = sorted(
        chars,
        key=lambda c: (rng.roll("initiative", c) + R.initiative_of(c), rng.tiebreak("initiative", c)),
        reverse=True,
    )
    stall, memory = AI.Stall(), AI.Repeats()
    fighters = (a, b)
    for n in range(1, rounds + 1):
        for actor in order:
            if sum(R.can_act(c) for c in fighters) <= 1:
                return n
            before = AI.Stall.view(chars, g, actor=actor)
            hp = [R.st(c)["hp"] for c in fighters]
            if not R.can_act(actor) or R.fixed_idle(actor, set(), chars, g):
                R.upkeep_scene(actor, rng, g)
            else:
                fp = memory.fingerprint(actor, chars, None, g)
                ranked = AI.suggest(
                    actor,
                    chars,
                    set(),
                    grid=g,
                    budget=AI.FIGHT,
                    order=order,
                    stall=stall.quiet,
                    repeats=memory.penalty(actor["name"], fp),
                )
                ranked = memory.rank(ranked, actor["name"], fp)
                if ranked:
                    r = ranked[0]
                    use_grid(actor.session, g)
                    actor.session.resolve(
                        R.Command(
                            actor=actor,
                            action=r["action"],
                            target=r["target"],
                            object=r["object"],
                            others=chars,
                            compel_target=r["compel_target"],
                            to=r.get("to"),
                            then=r.get("then"),
                            away=r.get("away"),
                            land=r.get("land"),
                        ),
                        rng,
                    )
                    memory.record(actor["name"], r["action"]["id"], fp)
                else:
                    R.upkeep_scene(actor, rng, g)
            R.cleanup_scene(chars)
            stall.note(before, AI.Stall.view(chars, g, actor=actor), len(order))
            if not R.fixed(actor) and any(R.st(c)["hp"] < h for c, h in zip(fighters, hp, strict=True)):
                return n
    return None


@pytest.mark.parametrize("seed", [1, 2])  # both looped before ai-stall-and-hidden-threats
def test_no_taunt_loop_on_the_deck(make_char, tmp_path, ground, seed):
    """The Bridge's loop (a fighter taunting a snared one and stepping back behind the hoarding): a blow lands
    or the fight ends within 30 rounds."""
    assert deck_fight(make_char, tmp_path, seed) is not None
