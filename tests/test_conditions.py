"""Condition entries: on_hit, on_crit, on_miss_self, self_conditions and a submission hold's conditions take a
name or {cond, min_margin, turns}. `turns` sets that instance's timer (bleeding: just the new instance);
conditions that last until removed ignore it. Malformed entries are rejected when sheets, creature templates and
the common pool load.

Synthetic fighters (every stat 5): attack d10=X vs defense d10=Y has margin X - Y. (6, 5) is a plain hit,
(10, 1) a crit, (1, 10) a miss.
"""

from __future__ import annotations

import json

import pytest

from fights.engine import resolve as R
from conftest import ScriptedDice, action, spawn_creature, rec, Events, put

HIT, CRIT, MISS = {"attack": 6, "defense": 5}, {"attack": 10, "defense": 1}, {"attack": 1, "defense": 10}


def conds(c):
    return R.st(c)["conditions"]


class TestTurns:
    def test_on_hit_turns(self, pair):
        a, b = pair
        act = action(on_hit=[{"cond": "dazed", "turns": 4}, "rattled"])
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=[a, b]), ScriptedDice(HIT))
        assert conds(b)["dazed"] == 4 and conds(b)["rattled"] == R.CONDITIONS["rattled"][2]

    def test_turns_with_min_margin(self, pair):
        a, b = pair
        act = action(on_hit=[{"cond": "blinded", "min_margin": 3, "turns": 1}])
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=[a, b]), ScriptedDice(HIT))
        assert "blinded" not in conds(b)
        a.session.resolve(
            R.Command(actor=a, action=act, target=b, others=[a, b]), ScriptedDice({"attack": 8, "defense": 5})
        )
        assert conds(b)["blinded"] == 1

    def test_on_crit_accepts_objects(self, pair):
        """The bear's tear: {"cond": "bleeding"} in on_crit used to crash."""
        a, b = pair
        act = action(
            on_hit=["bleeding"], on_crit=[{"cond": "bleeding", "turns": 2}, {"cond": "dazed", "min_margin": 9}]
        )
        ev = rec(a.session.resolve(R.Command(actor=a, action=act, target=b, others=[a, b]), ScriptedDice(CRIT)))
        assert sorted(R.bleeds(b)) == [2, R.CONDITIONS["bleeding"][2]]
        assert "dazed" in conds(b) and ev["target_conditions"] == ["dazed", "bleeding"]

    def test_bleeding_turns_are_per_instance(self, pair):
        a, b = pair
        conds(b)["bleeding"] = [1]
        act = action(on_hit=[{"cond": "bleeding", "turns": 7}, "bleeding"])
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=[a, b]), ScriptedDice(HIT))
        assert R.bleeds(b) == [1, 7, R.CONDITIONS["bleeding"][2]]

    def test_the_longest_timer_wins_within_one_hit(self, pair):
        a, b = pair
        act = action(on_hit=["dazed", {"cond": "dazed", "turns": 5}], on_crit=[{"cond": "dazed", "turns": 1}])
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=[a, b]), ScriptedDice(CRIT))
        assert conds(b)["dazed"] == 5

    def test_untimed_conditions_ignore_turns(self, pair):
        a, b = pair
        act = action(on_hit=[{"cond": "prone", "turns": 2}])
        ev = rec(a.session.resolve(R.Command(actor=a, action=act, target=b, others=[a, b]), ScriptedDice(HIT)))
        assert conds(b)["prone"] is None and "knockdown" in ev["flags"]

    def test_on_miss_self(self, pair):
        a, b = pair
        act = action(on_miss_self=[{"cond": "off_balance", "turns": 3}])
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=[a, b]), ScriptedDice(MISS))
        assert conds(a)["off_balance"] == 3

    def test_self_conditions_on_a_self_action(self, pair):
        a, b = pair
        act = action(target="self", self_conditions=[{"cond": "guarding"}, {"cond": "winded", "turns": 1}])
        ev = rec(a.session.resolve(R.Command(actor=a, action=act, others=[a, b]), ScriptedDice()))
        assert "guarding" in conds(a) and ev["actor_conditions"] == ["guarding", "winded"]
        assert "winded" in conds(a)  # gained this turn: doesn't tick yet

    def test_self_conditions_on_hit_respect_min_margin(self, pair):
        a, b = pair
        act = action(self_conditions=[{"cond": "off_balance", "min_margin": 4}])
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=[a, b]), ScriptedDice(HIT))
        assert "off_balance" not in conds(a)

    def test_hold_conditions(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        put(b, pinned_by="A", submission_progress=2)
        conds(b).update(prone=None)
        put(
            b,
            submission_progress=2,
            submission_hold={
                "by": "A",
                "action": "lock",
                "name": "lock",
                "escape_penalty": 0,
                "hold": {"conditions": [{"cond": "winded", "turns": 3}]},
            },
        )
        R.upkeep_scene(b, ScriptedDice())
        assert conds(b)["winded"] == 3

    def test_ticking(self, pair):
        a, b = pair
        a.session.resolve(
            R.Command(actor=a, action=action(on_hit=[{"cond": "rattled", "turns": 2}]), target=b, others=[a, b]),
            ScriptedDice(HIT),
        )
        R.upkeep_scene(b, ScriptedDice())
        assert conds(b)["rattled"] == 1
        R.upkeep_scene(b, ScriptedDice())
        assert "rattled" not in conds(b)


class TestValidation:
    @pytest.mark.parametrize(
        "field, err",
        [
            (
                {"on_hit": [{"step": "condition", "cond": "dazzled"}]},
                "on_hit[0] condition: unknown condition 'dazzled'",
            ),
            (
                {"on_crit": [{"step": "condition", "cond": "sleepy"}]},
                "on_crit[0] condition: unknown condition 'sleepy'",
            ),
            ({"on_hit": [{"step": "remove", "conds": ["sleepy"]}]}, "on_hit[0] remove: unknown condition 'sleepy'"),
            (
                {"on_hit": [{"step": "submission", "hold": {"conditions": ["sleepy"]}}]},
                "on_hit[0] submission: hold.conditions: unknown condition 'sleepy'",
            ),
        ],
    )
    def test_check_action_conditions(self, field, err):
        assert err in R.check_action_conditions(action(**field))

    @pytest.mark.parametrize(
        "field, err",
        [
            (
                {"on_crit": [{"step": "condition", "cond": "dazed", "for": 2}]},
                "on_crit[0] condition: unknown keys ['for']",
            ),
            ({"on_hit": [{"step": "condition", "cond": "dazed", "turns": 0}]}, "turns must be an integer >= 1"),
            ({"on_hit": [{"step": "condition", "cond": "dazed", "min_margin": "2"}]}, "min_margin must be an integer"),
        ],
    )
    def test_the_editor_rejects_malformed_steps(self, field, err):
        assert any(err in e for e in R.schema.action_errors(action(**field)))

    def test_sheets_fail_on_load(self, make_char):
        with pytest.raises(SystemExit, match=r"action 'test_hit': on_hit\[0\] condition: unknown condition 'dazzled'"):
            make_char("A", actions=[action(on_hit=["dazzled"])])

    def test_creature_templates_fail_on_load(self):
        tpl = {**R.creature_template("wolf")}
        tpl["actions"] = [dict(tpl["actions"][0], on_crit=[{"step": "condition", "cond": "sleepy"}])]
        assert "on_crit[0] condition: unknown condition" in R.check_creature(tpl)

    def test_common_pool_fails_on_load(self, tmp_path, monkeypatch):
        bad = tmp_path / "common.json"
        bad.write_text(json.dumps({"actions": [action(on_hit=["dazzled"])]}))
        monkeypatch.setattr(R, "COMMON_PATH", bad)
        R.reload_library()
        with pytest.raises(SystemExit, match="unknown condition 'dazzled'"):
            R.common_actions()

    def test_every_shipped_action_is_valid(self):
        for a in R.common_actions():
            assert R.check_action_conditions(a) is None, a["id"]
        for t in R.common_creatures():
            assert R.check_creature(t) is None, t["id"]


def test_bear_tear_crits(tmp_path, make_char, fight):
    """The reported crash: the bear's tear landing a crit on someone prone in a clinch."""
    if "bear" not in {t["id"] for t in R.common_creatures()}:
        pytest.skip("no bear template")
    (bear,) = spawn_creature(fight, "bear", tmp_path / "fight")
    luz = make_char("Luz")
    bear.session.set_range(bear, luz, "clinch")
    conds(luz)["prone"] = None
    tear = next(a for a in R.all_actions(bear) if a["id"] == "tear")
    rng = ScriptedDice(CRIT, otherwise=3)  # then 3s for the damage dice and any nerve check
    ev = rec(bear.session.resolve(R.Command(actor=bear, action=tear, target=luz, others=[bear, luz]), rng))
    assert ev["result"] == "crit" and "bleeding" in ev["target_conditions"]


class TestKnockout:
    """`unconscious` in on_hit/on_crit is a knockout blow: the same as a submission's pass-out."""

    KO = {"cond": "unconscious", "turns": 2}

    def test_crit_knocks_out(self, pair, fight):
        a, b = pair
        R.st(b)["holding"] = {"name": "bottle", "tags": ["light"]}
        put(b, submission_hold={"by": "A", "action": "x", "name": "x", "escape_penalty": 0, "hold": {}})
        act = action(damage="1d6", on_crit=[self.KO])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=act, target=b, others=[a, b]),
                ScriptedDice({"attack": 10, "defense": 1, "damage": 6}),
            )
        )
        assert conds(b)["unconscious"] == 2 and "B:unconscious" in ev["flags"]
        assert R.st(b)["holding"] is None and fight.state.ground[-1]["name"] == "bottle"
        assert R.hold_lock(b) is None
        assert not R.can_act(b) and R.has(b, "prone")
        assert ev["damage"] >= R.WAKE_DAMAGE["unconscious"] and "unconscious" in conds(b)  # its own blow doesn't wake
        assert ev["summary"].count("out cold") == 1 and "passes out" not in ev["summary"]

    def test_plain_hit_doesnt(self, pair):
        a, b = pair
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(damage="1d6", on_crit=[self.KO]), target=b, others=[a, b]),
                ScriptedDice(HIT | {"damage": 3}),
            )
        )
        assert "unconscious" not in conds(b) and "B:unconscious" not in ev["flags"]

    def test_wears_off(self, pair):
        a, b = pair
        a.session.resolve(
            R.Command(actor=a, action=action(on_hit=[self.KO]), target=b, others=[a, b]), ScriptedDice(HIT)
        )
        R.upkeep_scene(b, ScriptedDice())
        assert conds(b)["unconscious"] == 1
        ev = rec(R.upkeep_scene(b, ScriptedDice()))
        assert "B:woke_up" in ev["flags"] and "unconscious" not in conds(b) and "dazed" in conds(b)

    def test_a_down_target_isnt_knocked_out(self, pair):
        a, b = pair
        R.st(b)["hp"] = 0
        R.settle(b, Events(), was_down=False, was_dead=False)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(on_hit=[self.KO]), target=b, others=[a, b]), ScriptedDice(HIT)
            )
        )
        assert "unconscious" not in conds(b) and "B:unconscious" not in ev["flags"]

    def test_trample(self, tmp_path, fight):
        """The cyclops's trample: a crit knocks the defender out for 2 turns."""
        (cy,) = spawn_creature(fight, "cyclops", tmp_path)
        (wolf,) = spawn_creature(fight, "wolf", tmp_path)
        R.set_range_scene(cy, wolf, "striking")
        trample = next(a for a in R.all_actions(cy) if a["id"] == "trample")
        rng = ScriptedDice(CRIT, otherwise=1)  # crit, smallest damage dice, then any nerve check
        ev = rec(cy.session.resolve(R.Command(actor=cy, action=trample, target=wolf, others=[cy, wolf]), rng))
        assert ev["result"] == "crit" and f"{R.fid(wolf)}:unconscious" in ev["flags"]
        assert conds(wolf)["unconscious"] == 2 or "down" in conds(wolf)
