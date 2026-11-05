"""ai.py: sides, help-or-hurt scoring, lethality, rescue, and the suggestion the fight screen shows.

Synthetic fighters (every stat 5) from conftest; nothing is resolved, only scored.
"""

from __future__ import annotations

import copy
import json
import random
from pathlib import Path

import pytest

from fights.engine import ai as AI
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine.steps.migrate import migrate_action
from conftest import Dice, ScriptedDice, action, Ground, spawn_creature, clinch, put


def best(actor, scene, sides=None, lethal=None):
    r = AI.suggest(actor, scene, set(), sides, lethal)[0]
    return r["action"]["id"], (r["target"] or {}).get("name")


def down(c):
    R.st(c)["hp"] = 0
    R.st(c)["conditions"]["down"] = None


@pytest.fixture
def three(make_char):
    """A and B on one side, C against them; everyone within striking range of everyone."""
    a, b, c = make_char("A", side="bar"), make_char("B", side="bar"), make_char("C")
    for x, y in ((a, b), (a, c), (b, c)):
        R.set_range_scene(x, y, "striking")
    return a, b, c


class TestSides:
    def test_side_of(self, make_char):
        a, b = make_char("A", side="bar"), make_char("B")
        assert AI.side_of(a) == "bar" and AI.side_of(b) is None
        assert AI.side_of(b, {"B": "bar"}) == "bar" and AI.side_of(a, {"A": ""}) is None  # the fight's say
        assert AI.allied(a, make_char("C", side="bar")) and not AI.allied(a, b) and not AI.allied(b, make_char("D"))
        assert AI.side_of({"name": "Wolf 2", "creature": "wolf"}) == "pack:wolf"

    def test_never_attacks_an_ally(self, three):
        a, b, c = three
        for r in AI.suggest(a, [a, b, c], set()):
            if r["target"] is b:  # anything aimed at the ally scores no better than helping or doing nothing
                own = sum(x for lab, x in r["parts"] if "exposure" not in lab)  # (a safer cell helps any action)
                assert own <= 0.3, AI.explain(r)
        assert best(a, [a, b, c])[1] in ("C", None)

    def test_free_for_all_by_default(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range_scene(a, b, "striking")
        assert best(a, [a, b])[1] == "B"


class TestHelpOrHurt:
    def test_helps_a_downed_ally_up(self, three):
        a, b, c = three
        down(b)
        R.set_range_scene(a, c, "apart")  # the enemy is out of reach: helping is the move
        assert best(a, [a, b, c]) == ("help", "B")

    def test_wont_help_a_downed_enemy(self, three):
        a, b, c = three
        down(c)
        help_c = [r for r in AI.suggest(a, [a, b, c], set()) if r["action"]["id"] == "help" and r["target"] is c]
        assert help_c and help_c[0]["score"] < 0

    def test_conditions_have_a_polarity(self):
        assert AI.harm_of("dazed") > 0 and AI.harm_of("bolstered") < 0 and AI.harm_of("guarding") < 0
        assert all(isinstance(AI.harm_of(c), float) for c in R.CONDITIONS)


class TestLethality:
    def test_default_stops_at_down(self, make_char):
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        for x, y in ((a, b), (a, c)):
            R.set_range_scene(x, y, "striking")
        down(b)
        assert best(a, [a, b, c])[1] == "C"  # goes for the one still standing
        stomp = [r for r in AI.suggest(a, [a, b, c], set()) if r["target"] is b and r["action"]["id"] == "stomp"]
        assert stomp and any("lethality down" in lab for lab, _ in stomp[0]["parts"])

    def test_dead_keeps_going(self, make_char):
        a, b = make_char("A", lethality="dead"), make_char("B")
        R.set_range_scene(a, b, "striking")
        down(b)
        action, target = best(a, [a, b])
        assert target == "B" and action != "help"

    def test_override_and_unconscious(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range_scene(a, b, "striking")
        R.st(b)["conditions"]["unconscious"] = 2
        assert best(a, [a, b])[1] == "B"  # down: an unconscious enemy can still be beaten down
        assert best(a, [a, b], lethal={"A": "unconscious"})[1] is None  # done: waits or tends to itself
        assert AI.lethality_of(a) == "down" and AI.lethality_of(a, {"A": "dead"}) == "dead"

    def test_finishing_respects_the_goal(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range_scene(a, b, "striking")
        R.st(b)["hp"] = 1
        parts = AI.suggest(a, [a, b], set())[0]["parts"]
        assert any(lab == "can finish them" for lab, _ in parts)


def test_rescue(make_char):
    """An ally pinned by an enemy: pulling the holder off is the move. (Without TEC for a throw: a thrown holder
    lands next to the thrower, away from the ally, which frees them too.)"""
    a, b, c = make_char("A", {"TEC": 3}, side="bar"), make_char("B", side="bar"), make_char("C")
    b.session.set_range(b, c, "clinch")
    a.session.set_range(a, c, "clinch")
    R.set_range_scene(a, b, "striking")
    put(b, pinned_by="C")
    action, target = best(a, [a, b, c])
    assert (action, target) == ("pull_off", "C")


def test_suggest_explains_itself(three):
    a, b, c = three
    ranked = AI.suggest(a, [a, b, c], set())
    for r in ranked:  # the parts explain the heuristic score; the played-out ones keep it aside
        assert sum(x for _, x in r["parts"]) == pytest.approx(r.get("heuristic", r["score"]))
    top = AI.playouts(AI.DUEL)[0]
    played, rest = ranked[:top], ranked[top:]
    assert all(r.get("simulated") for r in played) and not any(r.get("simulated") for r in rest)
    # the moves tied with the best lead, by heuristic; the others follow by their played-out score
    lead = [r for r in played if r is played[0] or r.get("tied")]
    assert played[: len(lead)] == lead
    assert [r["heuristic"] for r in lead] == sorted((r["heuristic"] for r in lead), reverse=True)
    others = played[len(lead) :]
    assert [r["score"] for r in others] == sorted((r["score"] for r in others), reverse=True)
    assert [r["score"] for r in rest] == sorted((r["score"] for r in rest), reverse=True)
    assert min(r["heuristic"] for r in played) >= max((r["score"] for r in rest), default=-1e9)
    line = AI.explain(ranked[0])
    assert line.startswith(ranked[0]["action"]["name"]) and "(" in line
    for r in ranked:  # every suggestion is legal
        assert (
            R.why_not(
                a.session.state,
                R.Command(
                    actor=a,
                    action=r["action"],
                    target=r["target"],
                    object=r["object"],
                    others=[a, b, c],
                    compel_target=r["compel_target"],
                    env=set(),
                ),
            )
            is None
        )


class TestFields:
    def test_load_validates(self, make_char, tmp_path):
        c = {k: v for k, v in make_char("A").items() if k != "_path"}
        for bad in ({"side": ""}, {"lethality": "maim"}):
            path = tmp_path / "x.json"
            path.write_text(json.dumps(dict(c, **bad)), encoding="utf-8")
            with pytest.raises(SystemExit):
                R.load(str(path))

    def test_creatures_pass_them_on(self, tmp_path, monkeypatch, fight):
        import copy

        tpl = dict(copy.deepcopy(R.creature_template("wolf")), side="forest", lethality="dead")
        assert R.check_creature(tpl) is None and "lethality" in R.check_creature(dict(tpl, lethality="x"))
        monkeypatch.setattr(R, "creature_template", lambda cid: tpl)
        (w,) = spawn_creature(fight, "wolf", tmp_path)
        assert AI.side_of(w) == "forest" and AI.lethality_of(w) == "dead"

    def test_a_creatures_attitude(self, tmp_path, monkeypatch, fight):
        """creatures "A creature's attitude": every instance carries it; an unknown one is refused."""
        tpl = dict(copy.deepcopy(R.creature_template("wolf")), attitude="passive")
        assert R.check_creature(tpl) is None and "attitude" in R.check_creature(dict(tpl, attitude="scared"))
        monkeypatch.setattr(R, "creature_template", lambda cid: tpl)
        (w,) = spawn_creature(fight, "wolf", tmp_path)
        assert w["attitude"] == "passive" and AI.attitude_of(w) == "passive"

    def test_a_sheets_attitude_is_checked(self, make_char, tmp_path):
        c = {k: v for k, v in make_char("A").items() if k != "_path"}
        path = tmp_path / "x.json"
        path.write_text(json.dumps(dict(c, attitude="timid")), encoding="utf-8")
        with pytest.raises(SystemExit):
            R.load(str(path))


# --------------------------------------------------------------------------- smarter choices


def ids(ranked):
    return [(r["action"]["id"], (r["target"] or {}).get("name"), (r["object"] or {}).get("name")) for r in ranked]


@pytest.fixture
def ground(fight):
    return Ground(fight)


@pytest.mark.parametrize("strength, pick", [(6, "big stone"), (3, "small stone")])
def test_picks_the_best_object_it_can_lift(make_char, ground, strength, pick):
    a, b = make_char("A", stats={"STR": strength}), make_char("B")
    ground[:] = [copy.deepcopy(o) for o in R.common_objects() if o["name"] in ("small stone", "big stone")]
    ups = [r for r in AI.suggest(a, [a, b], set(), deep=False) if r["action"]["id"] == "pick_up"]  # not the stash
    assert ups[0]["object"]["name"] == pick
    assert len({r["object"]["name"] for r in ups}) == len(ups)  # one option per kind of object


def test_a_gun_beats_a_stone(make_char, ground):
    a, b = make_char("A"), make_char("B")
    pistol = next(o for o in R.common_objects() if "ranged" in o.get("tags", []))
    ground[:] = [
        copy.deepcopy(next(o for o in R.common_objects() if o["name"] == "small stone")),
        copy.deepcopy(pistol),
    ]
    stone, gun = (AI.weapon_worth(a, o) for o in ground)
    assert gun > stone > 0
    assert AI.weapon_worth(make_char("W", creature_type="beast"), ground[0]) == 0  # nothing to use it with


SIC = migrate_action(
    {
        "id": "sic_them",
        "name": "sic them",
        "category": "dirty",
        "target": "opponent",
        "range": ["striking"],
        "cost": 1,
        "attack": "WIT",
        "defense": "NRV",
        "compel": {"category": "strike", "target": "choose", "turns": 2, "resist": {"stat": "NRV", "dc": 8}},
    }
)


def test_choose_sends_them_after_their_own(make_char):
    """A "choose" compulsion is tried on everyone; turning an enemy on their own ally beats drawing fire."""
    a = make_char("A", side="bar", stats={"WIT": 9}, actions=[SIC])
    c, d = make_char("C", side="gang"), make_char("D", side="gang")
    for x, y in ((a, c), (a, d), (c, d)):
        R.set_range_scene(x, y, "striking")
    for deep in (False, True):
        sics = [r for r in AI.suggest(a, [a, c, d], set(), deep=deep) if r["action"]["id"] == "sic_them"]
        assert {(r["target"]["name"], r["compel_target"]["name"]) for r in sics} == {
            ("C", "A"),
            ("C", "D"),
            ("D", "A"),
            ("D", "C"),
        }
        assert sics[0]["compel_target"]["name"] in ("C", "D") and sics[0]["compel_target"] is not sics[0]["target"]


def test_choose_names_only_those_it_is_aimed_among(make_char):
    """A "choose" compulsion names only the actor and `targets` (the fighters a big fight's playouts are played with),
    never someone of the wider `scene` beyond them: a lookahead among the members had no copy of them (KeyError on
    their id: "the AI failed for Succubus: 4513792576")."""
    a = make_char("A", side="bar", stats={"WIT": 9}, actions=[SIC])
    c, d, e = make_char("C", side="gang"), make_char("D", side="gang"), make_char("E", side="gang")
    for x, y in ((a, c), (a, d), (c, d)):
        R.set_range_scene(x, y, "striking")
    opts = AI.options(a, [a, c, d], [SIC], set(), [a, c, d, e])
    named = {o[3]["name"] for o in opts if o[0]["id"] == "sic_them"}
    assert named and "E" not in named and named <= {"A", "C", "D"}


def test_compelling_the_compelled_is_worth_little(make_char):
    """The fear spam: a compulsion replaces the one running, so only the turns beyond it count."""

    a, b = make_char("A", stats={"STR": 8}), make_char("B")
    R.set_range_scene(a, b, "striking")
    fear = next(x for x in R.all_actions(a) if x["id"] == "fear")
    fresh = AI.value(fear, a, b, None, [a, b])
    a.session.resolve(
        R.Command(actor=a, action=fear, target=b, others=[a, b]), ScriptedDice({"attack": 10, "defense": 1})
    )
    assert R.compulsion(b)
    assert AI.value(fear, a, b, None, [a, b]) < fresh / 3


def test_lookahead_finds_the_choke(make_char):
    """Pinned enemy, choke available: playing it out, the choke beats a jab."""
    a, b = make_char("A", stats={"TEC": 6}), make_char("B")
    a.session.set_range(a, b, "clinch")
    R.st(b)["conditions"].update(prone=None)
    put(b, pinned_by="A")
    ranked = AI.suggest(a, [a, b], set())
    order = [r["action"]["id"] for r in ranked]
    assert "choke" in order and order.index("choke") < order.index("jab")


def test_suggest_is_repeatable(three):
    a, b, c = three
    first, second = AI.suggest(a, [a, b, c], set()), AI.suggest(a, [a, b, c], set())
    assert ids(first) == ids(second) and [r["score"] for r in first] == [r["score"] for r in second]


def test_lookahead_leaves_the_scene_alone(make_char, ground, fight):
    a, b = make_char("A"), make_char("B")
    R.set_range_scene(a, b, "striking")
    ground[:] = [{"name": "small stone", "tags": ["light", "throwable", "swingable"]}]
    before = fight.state.snapshot()
    AI.suggest(a, [a, b], set())
    assert fight.state.snapshot() == before


def bear_hugged(fight, stamina: int):
    """Luz Avalos (a real sheet, read-only) in the cyclops's bear hug: break free is about a 1% shot."""
    luz = json.loads((paths.FIGHTERS / "luz_avalos.json").read_text(encoding="utf-8"))
    luz["_id"] = "luz_avalos"
    luz = fight.join(luz)
    cy = fight.join(R.creature_sheet(R.creature_template("cyclops"), "Cyclops"))  # its id: "cyclops"
    luz.session.set_range(luz, cy, "clinch")
    put(
        luz,
        hp=26,
        stamina=stamina,
        pinned_by="cyclops",
        submission_progress=1,
        submission_by="cyclops",
        submission_hold={
            "by": "cyclops",
            "action": "bear_hug",
            "name": "bear hug",
            "escape_penalty": 3,
            "hold": {"stamina": 2, "damage": "1d6", "conditions": ["winded"]},
        },
    )
    R.st(luz)["conditions"].update(prone=None)
    R.st(cy).update(hp=44, stamina=2)
    return luz, cy


@pytest.mark.parametrize("stamina, move", [(15, "break_free"), (4, "wait")])
def test_struggles_in_a_hold_while_stamina_lasts(stamina, move, fight):
    """Held in a hold, a long shot at escaping beats letting it run, unless the stamina is needed."""
    luz, cy = bear_hugged(fight, stamina)
    bf = next(a for a in R.all_actions(luz) if a["id"] == "break_free")
    assert AI.hit_chance(bf, luz, cy, [luz, cy]) <= 0.02
    assert AI.hold_cost(luz, [luz, cy]) > AI.hold_cost(luz)  # the holder's bear hug can choke her out
    assert AI.suggest(luz, [luz, cy], set(), style=AI.NEUTRAL)[0]["action"]["id"] == move  # the logic, unstyled
    if stamina == 4:  # Luz is a dodger: getting out of the hold (defense) counts half again, so she struggles on
        assert AI.suggest(luz, [luz, cy], set())[0]["action"]["id"] == "break_free"


def test_playouts_within_the_noise_are_a_tie():
    assert not AI.apart([1.0, 2.0, 3.0, 4.0], [1.5, 1.5, 3.5, 3.5])
    assert AI.apart([5.0, 6.0, 5.5, 6.5], [1.0, 1.2, 0.9, 1.1])
    assert not AI.apart([2.0] * 5, [2.0] * 5)


# --------------------------------------------------------------------------- the position term


@pytest.fixture
def mismatch(make_char):
    """A strong fighter and a weak one, apart and with nothing on the ground (a clean scene to compare moves in)."""
    strong = make_char("Strong", stats={"STR": 9, "AGI": 9, "END": 9, "TEC": 9})
    weak = make_char("Weak", stats={"STR": 2, "AGI": 2, "END": 2, "TEC": 2})
    R.set_range_scene(strong, weak, "apart")
    return strong, weak


def rank_of(actor, scene, action_id):
    """Where the action first ranks, used where it stands (no move after it: a taunt that then steps out of reach
    isn't the idle taunt)."""
    return [(r["action"]["id"], r.get("then")) for r in AI.suggest(actor, scene, {"open"})].index((action_id, None))


def test_stronger_fighter_closes_in(mismatch, ground):
    """Closing in ranks above the idle moves (taunt, cover up) for the one who is better at striking range."""
    strong, weak = mismatch
    close = rank_of(strong, [strong, weak], "close_in")
    assert close < rank_of(strong, [strong, weak], "taunt")
    assert close < rank_of(strong, [strong, weak], "guard")


def test_weaker_fighter_does_not_close_in(mismatch, ground):
    strong, weak = mismatch
    ranked = AI.suggest(weak, [weak, strong], {"open"})
    ids_ = [r["action"]["id"] for r in ranked]
    assert ids_.index("close_in") > ids_.index("taunt") and ids_.index("close_in") > ids_.index("guard")
    assert next(r for r in ranked if r["action"]["id"] == "close_in")["score"] < 0  # worse than standing still


def test_potential_is_what_you_can_do_at_this_range(mismatch, ground):
    strong, weak = mismatch
    apart = AI.potential(strong, [strong, weak], {"open"})
    R.set_range_scene(strong, weak, "striking")
    scene = [strong, weak]
    assert AI.potential(strong, scene, {"open"}) > apart  # more to do from here (a tackle reaches from apart)
    assert AI.potential(strong, scene, {"open"}) > AI.potential(weak, scene, {"open"}) > 0


def test_a_fighter_who_cannot_act_adds_nothing(mismatch, ground):
    strong, weak = mismatch
    R.set_range_scene(strong, weak, "striking")
    assert AI.potential(weak, [strong, weak], {"open"}) > 0
    down(weak)
    assert AI.potential(weak, [strong, weak], {"open"}) == 0.0
    (weak2,) = R.copy_fighters([weak])
    R.st(weak2)["hp"] = 5
    R.st(weak2)["conditions"] = {"unconscious": 3}
    assert AI.potential(weak2, [strong, weak2], {"open"}) == 0.0


def test_position_term_signs(mismatch, ground):
    strong, weak = mismatch
    R.set_range_scene(strong, weak, "striking")
    scene = [strong, weak]
    plain = AI.evaluate(strong, scene)
    with_pos = AI.evaluate(strong, scene, env={"open"})
    p_strong, p_weak = AI.potential(strong, scene, {"open"}), AI.potential(weak, scene, {"open"})
    assert with_pos == pytest.approx(plain + AI.POSITION_WEIGHT * (p_strong - p_weak))
    assert AI.evaluate(weak, scene, env={"open"}) == pytest.approx(
        AI.evaluate(weak, scene) - AI.POSITION_WEIGHT * (p_strong - p_weak)
    )


def test_choose_does_not_use_the_position_term(mismatch, ground, monkeypatch):
    strong, weak = mismatch
    monkeypatch.setattr(AI, "potential", lambda *a, **k: pytest.fail("duels must not compute potential"))
    opts = AI.options(strong, weak, R.all_actions(strong), {"open"}, [strong, weak])
    import random

    AI.choose(opts, strong, random.Random(1), [strong, weak])


def play(attacker, defender, turns, seed=3):
    """Both fighters play suggest()'s first move through resolve(), alternating; returns the HP each lost."""
    rng = Dice(seed)
    order = [attacker, defender]
    start = [R.st(c)["hp"] for c in order]
    for i in range(turns):
        me = order[i % 2]
        other = order[(i + 1) % 2]
        scene = [me, other]
        if not R.can_act(me):
            R.upkeep_scene(me, rng)
            R.cleanup_scene(scene)
            continue
        r = AI.suggest(me, scene, {"open"})[0]
        me.session.resolve(
            R.Command(
                actor=me,
                action=r["action"],
                target=r["target"],
                object=r["object"],
                others=scene,
                compel_target=r["compel_target"],
            ),
            rng,
        )
        R.cleanup_scene(scene)
        if r["action"]["id"] == "flee":
            break
    return [s - R.st(c)["hp"] for s, c in zip(start, order, strict=True)]


def test_kiting_still_ends_in_damage(mismatch, ground):
    """The strong one closes in and the weak one backs off: they don't dance forever without a blow."""
    strong, weak = mismatch
    lost_strong, lost_weak = play(strong, weak, 40)
    assert lost_weak > 0


class TestRepeats:
    """ai.Repeats: the anti-loop memory of the fight screen (rating duels don't use one)."""

    @staticmethod
    def entry(aid, score, **kw):
        return {"action": {"id": aid}, "score": score, "simulated": True, **kw}

    def test_three_plays_cost_three(self, make_char):
        a, b = make_char("A"), make_char("B")
        mem = AI.Repeats()
        fp = mem.fingerprint(a, [a, b])
        for _ in range(3):
            mem.record("A", "cover_up", fp)
        ranked = mem.rank([self.entry("cover_up", 10.0), self.entry("jab", 8.0)], "A", fp)
        assert [r["action"]["id"] for r in ranked] == ["jab", "cover_up"]
        assert ranked[1]["repeat"] == 3.0 and ranked[1]["played"] == 3
        assert mem.rank([self.entry("cover_up", 10.0)], "B", fp)[0].get("repeat") is None  # someone else

    def test_the_fingerprint_ignores_timers_and_stances(self, make_char):
        a, b = make_char("A"), make_char("B")
        fp = AI.Repeats.fingerprint(a, [a, b])
        R.st(a)["conditions"]["guarding"] = 1
        assert AI.Repeats.fingerprint(a, [a, b]) == fp
        R.st(a)["conditions"]["dazed"] = 1
        moved = AI.Repeats.fingerprint(a, [a, b])
        R.st(a)["conditions"]["dazed"] = 2
        assert moved != fp and AI.Repeats.fingerprint(a, [a, b]) == moved


def test_profiles_play_the_chosen_search_and_race():
    """deeper-ai-search's checkpoint: the reply is played (depth 1), 10 runs of the 3 best, today's evaluation."""
    assert AI.playouts(AI.DUEL) == AI.playouts(AI.FIGHT) == (AI.SEARCH_TOP, AI.SEARCH_RUNS) == (3, 10)
    assert AI.DUEL.depth == AI.FIGHT.depth == AI.SEARCH_DEPTH == 1
    assert all(b.later and b.weight is None and b.score == "trouble" for b in (AI.DUEL, AI.FIGHT))
    assert AI.DUEL.race_small and AI.FIGHT.race_small
    assert AI.playouts(AI.DUEL._replace(top=None, runs=None)) == (AI.SIM_TOP, AI.SIM_RUNS)
    assert AI.playouts(AI.DUEL._replace(top=3, runs=20)) == (3, 20)


class LuckyRng(random.Random):
    """An rng that would take the old 15% pick every time (random() is 0) and pick the last of any choice."""

    def random(self):
        return 0.0

    def choice(self, seq):
        return seq[-1]


def test_choose_never_returns_a_second_best(make_char):
    a, b = make_char("A"), make_char("B")
    R.set_range_scene(a, b, "striking")
    opts = AI.options(a, [b], R.all_actions(a), set(), [a, b])
    scored = sorted(
        ((AI.value(o[0], a, o[1], o[2], [a, b], ct=o[3]), i) for i, o in enumerate(opts)), key=lambda x: (-x[0], x[1])
    )
    want = opts[scored[0][1]][0]["id"]
    for rng in (LuckyRng(), random.Random(1), random.Random(2)):
        assert AI.choose(opts, a, rng, [a, b]).action["id"] == want


def test_a_duel_races(make_char, monkeypatch):
    """Two fighters, the DUEL profile: a played-out move clearly behind the best stops after RACE_RUNS runs, the
    best goes on to SIM_RUNS (a profile playing SIM_RUNS: racing needs more than RACE_RUNS runs)."""
    a, b = make_char("A"), make_char("B")
    R.set_range_scene(a, b, "striking")
    calls = []
    real = AI.lookahead

    def watch(r, *args, **kw):
        out = real(r, *args, **kw)
        calls.append((r["_i"], kw.get("first", 0), kw.get("runs")))
        return out

    monkeypatch.setattr(AI, "lookahead", watch)
    ranked = AI.suggest(a, [a, b], set(), budget=AI.DUEL._replace(top=None, runs=None, depth=0))
    played = {i: max(runs for j, _, runs in calls if j == i) for i, *_ in calls}
    assert played[ranked[0]["_i"]] == AI.SIM_RUNS
    assert AI.RACE_RUNS in played.values(), played


# =========================================================================== fighting styles (add-ai-personalities)

PUNCH = action(id="punch", name="punch", damage="1d6", range=["clinch", "striking"])
CHOKE = action(id="choke", name="choke", category="grapple", range=["clinch"], submission=True)
WILD = action(id="wild", name="wild swing", damage="1d6", to_hit=1, on_miss_self=["off_balance"])
STYLED = [PUNCH, CHOKE, WILD]


def clinched(make_char, style=None, **kw):
    a = make_char("A", actions=STYLED, **({"style": style} if style else {}), **kw)
    b = make_char("B")
    R.place_scene(a, (3, 4), [])
    R.place_scene(b, (4, 4), [a])
    clinch(a, b)
    return a, b


def top(actor, scene, deep=False):
    return AI.suggest(actor, scene, set(), acts=STYLED, deep=deep)


def test_grappler_and_brawler_in_the_same_clinch(make_char, ground):
    g, b = clinched(make_char, "grappler")
    assert top(g, [g, b])[0]["action"]["category"] == "grapple"
    s, b2 = clinched(make_char, "brawler")
    assert top(s, [s, b2])[0]["action"]["category"] == "strike"


def test_a_careful_dodger(make_char, ground):
    def gap(style):
        a, b = clinched(make_char, style)
        return AI.value(PUNCH, a, b, None, [a, b]) - AI.value(WILD, a, b, None, [a, b])

    assert gap("dodger") > gap("brawler")


def test_neutral_is_exactly_the_unstyled_score(ground, fight):
    """Every legal move of a few real sheets scores the same as a neutral style and with the style removed."""
    names = ("aida_grassi", "pete_rammer", "hatsumi_masane", "zoie_ross")
    sheets = [fight.join(R.load(str(paths.FIGHTERS / f"{n}.json"))) for n in names]
    for i, c in enumerate(sheets):
        o = sheets[(i + 1) % len(sheets)]
        R.place_scene(c, (3, 4), [])
        R.place_scene(o, (4, 4), [c])
        plain = R.Fighter({k: v for k, v in c.sheet.items() if k not in ("style", "ai_style")}, R.st(c), c.scene)
        assert AI.style_of(plain) == AI.NEUTRAL
        checked = 0
        for m in AI.moves(c, [o], R.all_actions(c), set(), [c, o]):
            n = AI.value(
                m.action, c, m.target, m.object, [c, o], ct=m.compel_target, to=m.to, extra=m.extra, style=AI.NEUTRAL
            )
            p = AI.value(m.action, plain, m.target, m.object, [plain, o], ct=m.compel_target, to=m.to, extra=m.extra)
            assert n == p, m.action["id"]
            checked += 1
        assert checked > 5
        R.st(c).pop("position", None)
        R.st(o).pop("position", None)


def test_where_the_style_comes_from(make_char):
    assert AI.style_of({"style": "tank", "ai_style": "trickster"}) == "trickster"
    assert AI.style_of({"style": "tank"}) == "tank"
    assert AI.style_of({"style": "ninja"}) == AI.NEUTRAL and AI.style_of({}) == AI.NEUTRAL
    for s in R.STYLES:
        assert set(AI.STYLE_WEIGHTS[s]) <= set(AI.KNOBS)
        assert all(0.7 <= f <= 1.5 for f in AI.STYLE_WEIGHTS[s].values())
    a = make_char("A", style="ninja")
    with AI.playing_as(a, "grappler"):
        assert AI.style_for(a) == "grappler"
    with AI.neutral_styles():
        assert AI.style_for(make_char("B", style="tank")) == AI.NEUTRAL
    assert AI.style_for(a) == AI.NEUTRAL


def test_the_explanation_names_the_style(make_char, ground):
    g, b = clinched(make_char, "grappler")
    assert " as a grappler" in AI.explain(top(g, [g, b])[0])
    n, b2 = clinched(make_char)
    assert " as a " not in AI.explain(top(n, [n, b2])[0])


def test_a_grapplers_playout_keeps_the_grapple_first(make_char, ground):
    """The playouts judge neutrally (the choke and the punch are equal or close there); the style's taste is added
    on top, so the choke still ranks first."""
    g, b = clinched(make_char, "grappler")
    ranked = top(g, [g, b], deep=True)
    assert ranked[0]["action"]["id"] == "choke" and ranked[0]["simulated"]
    assert ranked[0]["style_delta"] > 0
