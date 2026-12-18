"""Fire, water and poison (elemental-conditions): `burning`, `wet` and `poisoned`, the stacking kinds, the cancel rule,
the spread in a clinch, slippery, putting out, objects that inflict conditions, and the cells that use them.

Synthetic fighters (every stat 5, 20 HP) and scripted dice; the map is tests/fixtures/data/maps/elemental_yard.json
(burning oil O at 3,2, a puddle ~ at 5,2, a pond w at 8,2, a brazier B at 6,4). A hit is attack 6 against defense 5.
"""

from __future__ import annotations

import copy
import json
import re

import pytest

from conftest import ScriptedDice, action, arrange, clinch, common, rec, use_grid
from fights.present.editor import fields as PE_FIELDS
from fights.present.editor import steps as PE_STEPS
from fights.present.fight import text as PF_TEXT
from fights.engine import ai as AI
from fights.engine import events as EV
from fights.engine import expect as X
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine.steps.base import Expect

HIT, MISS = {"attack": 6, "defense": 5}, {"attack": 1, "defense": 10}
YARD = paths.DATA / "maps" / "elemental_yard.json"
LOFT = paths.DATA / "maps" / "two_level_loft.json"


def conds(c):
    return R.st(c)["conditions"]


def held(name: str) -> dict:
    """A private copy of a common object."""
    return copy.deepcopy(next(o for o in R.common_objects() if o["name"] == name))


def go(actor, act, target=None, dice=None, **kw):
    """The actor takes `act` (against `target`, with everyone else out of it); the outcome."""
    return actor.session.resolve(R.Command(actor=actor, action=act, target=target, others=None, **kw), dice)


def end_turn(c, dice=None):
    """The actor waits: nothing happens but the end of their turn."""
    return go(c, common("wait"), dice=dice or ScriptedDice())


def why(a, act, b=None):
    """Why `act` is refused now (None: legal)."""
    return R.why_not(a.session.state, R.Command(actor=a, action=act, target=b, others=None))


def causes(out) -> list[str]:
    return [e.cause for e in out.events if isinstance(e, EV.Damaged)]


def put(g, *placed):
    done = []
    for c, cell in placed:
        R.place_scene(c, cell, done, g)
        done.append(c)
    return done


@pytest.fixture
def yard():
    return R.load_map(str(YARD))


# =========================================================================== stacking kinds


class TestStacking:
    def test_two_burning_instances(self, pair):
        a, _ = pair
        conds(a)["burning"] = [2, 4]
        out = end_turn(a)
        dmg = out.first(EV.Damaged, who="A")
        assert (dmg.amount, dmg.cause) == (2, "burning")
        assert conds(a)["burning"] == [1, 3] and R.st(a)["hp"] == 18

    def test_poison_is_bleeding_under_its_own_name(self, pair):
        a, _ = pair
        conds(a)["poisoned"] = [5]
        out = end_turn(a)
        assert causes(out) == ["poisoned"] and conds(a)["poisoned"] == [4] and R.st(a)["hp"] == 19
        assert set(conds(a)) == {"poisoned"}  # nothing else happens to them

    def test_fire_and_a_cut_in_the_table_order(self, pair):
        a, _ = pair
        conds(a)["burning"] = [3]
        conds(a)["bleeding"] = [3]
        conds(a)["poisoned"] = [3]
        out = end_turn(a)
        assert causes(out) == ["bleeding", "burning", "poisoned"] and R.st(a)["hp"] == 17

    def test_a_fresh_burn_does_not_tick(self, pair):
        a, _ = pair
        act = action(target="self", self_conditions=["burning"])
        go(a, act, dice=ScriptedDice())
        assert conds(a)["burning"] == [4] and R.st(a)["hp"] == 19  # 1 HP at the end of the turn, no tick yet
        end_turn(a)
        assert conds(a)["burning"] == [3] and R.st(a)["hp"] == 18

    def test_two_burns_in_one_hit(self, pair):
        a, b = pair
        go(a, action(on_hit=["burning", "burning"]), b, ScriptedDice(HIT))
        assert conds(b)["burning"] == [4, 4]
        assert (
            rec(go(a, action(on_hit=["burning", {"cond": "burning", "turns": 2}]), b, ScriptedDice(HIT)))[
                "target_state"
            ]["burning_stacks"]
            == 4
        )

    def test_a_downed_fighter_still_burns(self, pair):
        a, b = pair
        arrange(a, hp=0)
        conds(a)["down"] = None
        conds(a)["burning"] = [2, 3]
        out = a.session.upkeep(a, ScriptedDice())
        assert out.first(EV.Skipped).why == "is down"
        dmg = out.first(EV.Damaged)
        assert (dmg.amount, dmg.cause) == (2, "burning") and conds(a)["burning"] == [1, 2]

    def test_burning_can_kill_before_the_next_kind(self, pair):
        a, _ = pair
        arrange(a, hp=-10)
        conds(a)["down"] = None
        conds(a)["burning"] = [3]
        conds(a)["poisoned"] = [3]
        out = end_turn(a)
        assert R.dead(a) and causes(out) == ["burning"]  # the poison has nobody left to hurt

    def test_old_sheets_stored_an_int(self, pair):
        a, _ = pair
        conds(a)["bleeding"] = 3
        assert R.instances(a, "bleeding") == [3] == R.bleeds(a)
        assert R.instances(a, "burning") == []


# =========================================================================== cancel


class TestCancel:
    def bucket(self, a):
        arrange(a, holding=held("water bucket"))
        return common("throw_object")

    def test_doused(self, pair):
        a, b = pair
        conds(b)["burning"] = [3, 1]
        out = go(a, self.bucket(a), b, ScriptedDice({**HIT, "damage": 2}))
        assert "burning" not in conds(b) and conds(b)["wet"] == 3
        assert out.has(EV.ConditionRemoved, who="B", condition="burning", cause="cancel")
        assert out.has(EV.ConditionApplied, who="B", condition="wet")
        removed = [i for i, e in enumerate(out.events) if isinstance(e, EV.ConditionRemoved)]
        applied = [i for i, e in enumerate(out.events) if isinstance(e, EV.ConditionApplied)]
        assert removed[0] < applied[0]

    def test_a_dry_target_is_just_soaked(self, pair):
        a, b = pair
        out = go(a, self.bucket(a), b, ScriptedDice({**HIT, "damage": 2}))
        assert conds(b)["wet"] == 3 and not out.has(EV.ConditionRemoved)
        assert [o["name"] for o in R.ground_of(a)] == ["water bucket"]  # not breakable: it lies there

    def test_dried_instead(self, pair):
        a, b = pair
        conds(b)["wet"] = 2
        arrange(a, holding=held("torch"))
        out = go(a, common("swing_object"), b, ScriptedDice({"attack": 8, "defense": 5, "damage": 2}))
        assert "wet" not in conds(b) and "burning" not in conds(b)
        assert out.has(EV.ConditionRemoved, who="B", condition="wet", cause="cancel")
        assert not out.has(EV.ConditionApplied, condition="burning")

    def test_both_in_one_batch(self, pair):
        a, b = pair
        out = go(a, action(on_hit=["burning", "wet"]), b, ScriptedDice(HIT))
        assert "wet" not in conds(b) and "burning" not in conds(b)
        assert not out.has(EV.ConditionApplied, condition="wet") and not out.has(
            EV.ConditionApplied, condition="burning"
        )
        out = go(a, action(on_hit=["wet", "burning"]), b, ScriptedDice(HIT))
        assert not (R.has(b, "wet") or R.has(b, "burning"))

    def test_on_the_actor_too(self, pair):
        a, _ = pair
        conds(a)["burning"] = [2]
        out = go(a, action(target="self", self_conditions=["wet"]), dice=ScriptedDice())
        assert "burning" not in conds(a) and conds(a)["wet"] == 3
        assert out.has(EV.ConditionRemoved, who="A", condition="burning", cause="cancel")

    def test_a_puddle_puts_the_fire_out(self, pair, yard):
        a, b = pair
        put(yard, (a, (4, 2)), (b, (1, 1)))
        use_grid(a.session, yard)
        conds(a)["burning"] = [2]
        out = go(a, common("wait"), dice=ScriptedDice({"cell_check": 5}), to=(5, 2))
        assert conds(a) == {"wet": 3}
        assert out.has(EV.ConditionRemoved, who="A", condition="burning", cause="cancel")

    def test_through_the_puddle(self, pair, yard):
        a, b = pair
        put(yard, (a, (4, 2)), (b, (1, 1)))
        use_grid(a.session, yard)
        out = go(a, common("wait"), dice=ScriptedDice({"cell_check": 5}), to=(5, 2))  # 5 + AGI 5 meets 5
        assert conds(a) == {"wet": 3} and "prone" not in conds(a)
        assert out.first(EV.TerrainEffect, feature="a puddle").check["ok"]

    def test_the_oil_burns_and_standing_in_it_burns_again(self, pair, yard):
        a, b = pair
        put(yard, (a, (2, 2)), (b, (1, 1)))
        use_grid(a.session, yard)
        go(a, common("wait"), dice=ScriptedDice(), to=(3, 2))
        assert conds(a)["burning"] == [3, 3] and R.st(a)["hp"] == 18  # entered, then ended the turn on it

    def test_the_oil_on_a_wet_fighter(self, pair, yard):
        a, b = pair
        put(yard, (a, (2, 2)), (b, (1, 1)))
        use_grid(a.session, yard)
        conds(a)["wet"] = 3
        out = go(a, common("wait"), dice=ScriptedDice(), to=(3, 2))
        assert out.has(EV.ConditionRemoved, who="A", condition="wet", cause="cancel")
        assert conds(a) == {"burning": [3]}  # entering dried them; ending the turn in the oil lit them

    def test_shoved_into_the_brazier(self, pair, yard):
        a, b = pair
        put(yard, (b, (6, 3)), (a, (6, 2)))
        use_grid(a.session, yard)
        out = go(a, common("shove"), b, ScriptedDice({**HIT, "cell_damage": 4}))
        assert R.st(b)["hp"] == 16 and conds(b)["burning"] == [3]
        assert "B is on fire" in rec(out)["summary"]

    def test_a_wet_fighter_shoved_into_the_brazier(self, pair, yard):
        a, b = pair
        put(yard, (b, (6, 3)), (a, (6, 2)))
        use_grid(a.session, yard)
        conds(b)["wet"] = 2
        out = go(a, common("shove"), b, ScriptedDice({**HIT, "cell_damage": 3}))
        assert R.st(b)["hp"] == 17 and not R.has(b, "burning") and not R.has(b, "wet")
        assert out.has(EV.ConditionRemoved, who="B", condition="wet", cause="cancel")
        assert not out.has(EV.ConditionApplied, condition="burning")
        terrain = out.first(EV.TerrainEffect, feature="a brazier")
        assert "burning" not in terrain.conditions
        summary = rec(out)["summary"]
        assert "The fire dries B off instead of catching" in summary and "on fire" not in summary

    def test_shoved_into_the_pond(self, pair, yard):
        a, b = pair
        put(yard, (b, (7, 2)), (a, (6, 2)))
        use_grid(a.session, yard)
        conds(b)["burning"] = [3]
        go(a, common("shove"), b, ScriptedDice(HIT))
        assert R.position(b) == (8, 2) and conds(b)["wet"] == 3 and "burning" not in conds(b)


# =========================================================================== spread


class TestSpread:
    def burner(self, pair):
        a, b = pair
        clinch(a, b)
        conds(a)["burning"] = [4]
        return a, b

    def test_the_partner_is_caught(self, pair):
        a, b = self.burner(pair)
        out = end_turn(a, ScriptedDice({"spread": 3}))
        assert conds(b)["burning"] == [4]
        chk = out.first(EV.Checked, check="spread")
        assert (chk.who, chk.needed, chk.passed, chk.roll.total) == ("B", R.SPREAD_DC, False, 8)
        applied = out.first(EV.ConditionApplied, who="B", condition="burning")
        assert (applied.cause, applied.by) == ("spread", "A")
        assert conds(a)["burning"] == [3]  # the burner's own timer ticks as ever

    def test_the_partner_jumps_clear(self, pair):
        a, b = self.burner(pair)
        out = end_turn(a, ScriptedDice({"spread": 4}))
        assert "burning" not in conds(b)
        chk = out.first(EV.Checked, check="spread")
        assert chk.passed and chk.roll.total == 9 and chk.needed == 9
        assert not out.has(EV.ConditionApplied, who="B")

    def test_no_clinch_no_roll(self, pair):
        a, b = pair
        conds(a)["burning"] = [4]
        out = end_turn(a, ScriptedDice())  # an unscripted spread would fail the test
        assert not out.has(EV.Checked) and "burning" not in conds(b)

    def test_a_wet_partner_is_dried(self, pair):
        a, b = self.burner(pair)
        conds(b)["wet"] = 2
        out = end_turn(a, ScriptedDice({"spread": 3}))
        assert conds(b) == {} and out.has(EV.ConditionRemoved, who="B", condition="wet", cause="cancel")
        assert not out.has(EV.ConditionApplied, who="B")

    def test_two_partners_roll_in_clinch_order(self, pair, make_char, yard):
        a, b = pair
        c = make_char("C")
        put(yard, (a, (2, 1)), (b, (1, 1)), (c, (3, 1)))
        use_grid(a.session, yard)
        clinch(a, b)
        clinch(a, c)
        conds(a)["burning"] = [4]
        out = end_turn(a, ScriptedDice({"spread:B": 9, "spread:C": 1}))
        checks = [e.who for e in out.events if isinstance(e, EV.Checked)]
        assert checks == ["B", "C"] and "burning" not in conds(b) and conds(c)["burning"] == [4]

    def test_a_skipped_turn_spreads_too(self, pair):
        a, b = self.burner(pair)
        arrange(a, hp=0)
        conds(a)["down"] = None
        a.session.upkeep(a, ScriptedDice({"spread": 1}))
        assert conds(b)["burning"] == [4]

    def test_burning_after_the_damage_before_the_timers(self, pair):
        a, b = self.burner(pair)
        conds(a)["burning"] = [1]
        out = end_turn(a, ScriptedDice({"spread": 1}))
        kinds = [type(e).__name__ for e in out.events]
        assert kinds.index("Damaged") < kinds.index("Checked") and "burning" not in conds(a)
        assert conds(b)["burning"] == [4]  # the last turn of the fire still lit the partner


# =========================================================================== putting out


class TestPutOut:
    def test_stop_drop_and_roll(self, pair):
        a, _ = pair
        arrange(a, stamina=5)
        conds(a)["burning"] = [3, 2]
        out = go(a, common("put_out"), dice=ScriptedDice())
        assert "burning" not in conds(a) and "prone" in conds(a)
        assert out.has(EV.ConditionRemoved, who="A", condition="burning", cause="action")
        assert R.st(a)["stamina"] == 5 + 1 - 2  # the turn's breath, less the cost

    def test_not_while_held(self, pair):
        a, b = pair
        clinch(a, b)
        conds(a)["burning"] = [3]
        assert why(a, common("put_out"))

    def test_nothing_to_put_out(self, pair):
        a, b = pair
        assert why(a, common("put_out")) and why(b, common("smother"), a)

    def test_a_friend_beats_it_out(self, pair):
        a, b = pair
        conds(a)["burning"] = [3, 2]
        assert why(b, common("smother"), a) is None
        out = go(b, common("smother"), a, ScriptedDice())
        assert "burning" not in conds(a) and "prone" not in conds(a) and not conds(b)
        assert out.has(EV.ConditionRemoved, who="A", condition="burning")

    def test_prone_is_allowed(self, pair):
        a, _ = pair
        conds(a)["burning"] = [3]
        conds(a)["prone"] = None
        assert why(a, common("put_out")) is None


# =========================================================================== slippery


class TestSlippery:
    def defense_parts(self, a, b, name):
        out = go(
            a, common(name), b, ScriptedDice({**HIT, "damage": 2, "fall_damage": 2}, spare=True)
        )  # the blow's dice, if any
        parts = [list(p) for p in out.first(EV.Attacked).defense.parts]
        assert sum(v for _, v in parts) == out.first(EV.Attacked).defense.total
        return parts

    def test_a_trip_on_a_wet_floor(self, pair):
        a, b = pair
        conds(b)["wet"] = 2
        assert ["slippery", -1] in self.defense_parts(a, b, "trip")

    def test_hard_to_hold(self, pair):
        a, b = pair
        conds(b)["wet"] = 2
        assert ["slippery", 1] in self.defense_parts(a, b, "grab")

    def test_the_tackle_nets_out(self, pair):
        a, b = pair
        conds(b)["wet"] = 2
        assert not any(label == "slippery" for label, _ in self.defense_parts(a, b, "tackle"))

    def test_a_jab_is_not_a_slip(self, pair):
        a, b = pair
        conds(b)["wet"] = 2
        assert not any(label == "slippery" for label, _ in self.defense_parts(a, b, "jab"))

    def test_a_dry_fighter_has_none(self, pair):
        a, b = pair
        for name in ("trip", "grab", "tackle", "shove"):
            assert not any(label == "slippery" for label, _ in self.defense_parts(a, b, name))
            R.st(b)["conditions"].clear()

    def test_the_cell_check_carries_a_wet_part(self, pair, yard):
        a, b = pair
        put(yard, (a, (4, 2)), (b, (1, 1)))
        use_grid(a.session, yard)
        conds(a)["wet"] = 2
        out = go(a, common("wait"), dice=ScriptedDice({"cell_check": 4}), to=(5, 2))  # 4 + 5 - 1 = 8 meets 5: fine
        check = out.first(EV.TerrainEffect, feature="a puddle").check
        assert ["wet", -1] in [list(p) for p in check["parts"]] and check["roll"] == 8

    def test_a_dry_cell_check_has_none(self, pair, yard):
        a, b = pair
        put(yard, (a, (4, 2)), (b, (1, 1)))
        use_grid(a.session, yard)
        out = go(a, common("wait"), dice=ScriptedDice({"cell_check": 4}), to=(5, 2))
        assert not any(label == "wet" for label, _ in out.first(EV.TerrainEffect, feature="a puddle").check["parts"])

    def test_a_wet_fall(self, pair):
        a, b = pair
        g = R.load_map(str(LOFT))
        put(g, (a, R.to_cell([2, 2, 1], g)), (b, R.to_cell([3, 2, 1], g)))
        use_grid(a.session, g)
        conds(b)["wet"] = 3
        out = go(a, common("shove"), b, ScriptedDice({**HIT, "fall_check": 2, "fall_damage": 3}))
        check = out.first(EV.Fell).check
        assert ["wet", -1] in [list(p) for p in check["parts"]] and check["roll"] == 6  # 2 + 5 - 1


# =========================================================================== objects


class TestObjects:
    def test_inflicts_in_the_record(self):
        assert (
            R.check_object({"name": "torch", "tags": ["light"], "inflicts": [{"cond": "burning", "min_margin": 2}]})
            is None
        )
        assert R.check_object({"name": "x", "tags": [], "inflicts": ["wet", {"cond": "poisoned", "turns": 2}]}) is None
        assert "singed" in R.check_object({"name": "x", "tags": [], "inflicts": ["singed"]})
        assert R.check_object({"name": "x", "tags": [], "inflicts": [{"cond": "burning", "min_margin": "2"}]})
        assert "unknown fields" in R.check_object({"name": "x", "tags": [], "heft": 3})

    def test_a_torch_needs_a_good_hit(self, pair):
        a, b = pair
        arrange(a, holding=held("torch"))
        go(a, common("swing_object"), b, ScriptedDice({"attack": 6, "defense": 5, "damage": 2}))  # margin 1
        assert "burning" not in conds(b)
        arrange(a, holding=held("torch"))
        go(a, common("swing_object"), b, ScriptedDice({"attack": 7, "defense": 5, "damage": 2}))  # margin 2
        assert conds(b)["burning"] == [4]

    def test_a_molotov(self, pair):
        a, b = pair
        arrange(a, holding=held("molotov"))
        assert why(a, common("throw_firebomb"), b) is None
        out = go(a, common("throw_firebomb"), b, ScriptedDice({**HIT, "damage": 2}))
        assert conds(b)["burning"] == [4] and R.st(a)["holding"] is None
        assert out.has(EV.ObjectBroke, item="molotov")
        assert [o["name"] for o in R.ground_of(a)] == []  # the thrown copy broke on them

    def test_a_missed_molotov_lies_whole(self, pair):
        a, b = pair
        arrange(a, holding=held("molotov"))
        out = go(a, common("throw_firebomb"), b, ScriptedDice(MISS))
        assert "burning" not in conds(b) and R.st(a)["holding"] is None
        assert [o["name"] for o in R.ground_of(a)] == ["molotov"] and not out.has(EV.ObjectBroke)

    def test_a_molotov_needs_a_molotov(self, pair):
        a, b = pair
        assert why(a, common("throw_firebomb"), b)
        arrange(
            a,
            holding=held("beer bottle")
            if any(o["name"] == "beer bottle" for o in R.common_objects())
            else held("brick"),
        )
        assert why(a, common("throw_firebomb"), b)

    def test_a_poisoned_blade(self, pair):
        a, b = pair
        arrange(a, holding=held("poisoned dagger"))
        go(a, common("swing_object"), b, ScriptedDice({"attack": 7, "defense": 5, "damage": 2}))
        assert R.instances(b, "bleeding") == [5] and R.instances(b, "poisoned") == [5]

    def test_a_sharp_graze_only_bleeds(self, pair):
        a, b = pair
        arrange(a, holding=held("poisoned dagger"))
        go(a, common("swing_object"), b, ScriptedDice({"attack": 6, "defense": 5, "damage": 2}))
        assert R.bleeds(b) == [5] and "poisoned" not in conds(b)

    def test_bleeds_and_sharp_still_bleed(self, pair):
        a, b = pair
        arrange(a, holding={"name": "nail", "tags": ["swingable"], "bleeds": True, "damage": "1d4"})
        go(a, common("swing_object"), b, ScriptedDice({**HIT, "damage": 2}))
        assert R.bleeds(b) == [5]

    def test_the_extras_are_pairs(self, pair):
        from fights.engine.steps.harm import _held_hit

        a, _ = pair
        torch = held("torch")
        _, _, extra = _held_hit(common("swing_object"), torch, {}, 3)
        assert extra == [("burning", None)]
        _, _, extra = _held_hit(common("swing_object"), torch, {}, 1)
        assert extra == []
        _, _, extra = _held_hit(common("swing_object"), {**torch, "inflicts": [{"cond": "wet", "turns": 2}]}, {}, None)
        assert extra == [("wet", 2)]


# =========================================================================== the common data


class TestData:
    def test_the_conditions(self):
        assert R.CONDITIONS["burning"] == (0, 0, 4) and R.CONDITIONS["wet"] == (0, 0, 3)
        assert R.CONDITIONS["poisoned"] == (0, 0, 5)
        assert R.STACKING == ("bleeding", "burning", "poisoned")
        assert R.CANCELS == {"wet": "burning", "burning": "wet"}

    def test_the_new_actions_and_objects_are_valid(self):
        for aid in ("put_out", "smother", "throw_firebomb"):
            assert not R.check_action_conditions(common(aid))
        for name in ("torch", "molotov", "water bucket", "poisoned dagger"):
            assert R.check_object(held(name), template=True) is None
        assert held("molotov")["tags"] == ["light", "throwable", "breakable", "molotov"]

    def test_the_schema_help_mentions_the_new_kinds(self):
        assert "burning" in S.COND_HELP and "poison" in S.COND_HELP

    def test_the_yard_is_a_valid_map(self):
        data = json.loads(YARD.read_text(encoding="utf-8"))
        assert {"O", "~", "w", "B"} <= set(data["legend"]) and re.fullmatch(r"#+", data["rows"][0])


# =========================================================================== the AI


class TestAI:
    def test_trouble_counts_every_instance(self, pair):
        a, _ = pair
        base = AI.trouble(a)
        conds(a)["burning"] = [3, 3]
        assert AI.trouble(a) - base == pytest.approx(2 * AI.HARM["burning"])
        conds(a)["poisoned"] = [2, 2, 2]
        assert AI.trouble(a) - base == pytest.approx(2 * AI.HARM["burning"] + 3 * AI.HARM["poisoned"])
        conds(a)["wet"] = 2
        assert AI.HARM["wet"] > 0 and AI.HARM["burning"] > AI.HARM["bleeding"]

    def test_putting_itself_out(self, pair):
        a, b = pair
        scene = [a, b]
        conds(a)["burning"] = [4]
        one = AI.value(common("put_out"), a, None, None, scene)
        conds(a)["burning"] = [4, 4]
        two = AI.value(common("put_out"), a, None, None, scene)
        jab = AI.value(common("jab"), a, b, None, scene)
        assert two > jab > AI.value(common("wait"), a, None, None, scene) and one < jab

    def test_not_before_a_kill(self, pair):
        a, b = pair
        conds(a)["burning"] = [4, 4]
        arrange(b, hp=1)
        assert AI.value(common("jab"), a, b, None, [a, b]) > AI.value(common("put_out"), a, None, None, [a, b])

    def test_a_bucket_for_a_friend(self, make_char):
        a, friend, foe = make_char("A", side="bar"), make_char("F", side="bar"), make_char("E")
        for other in (friend, foe):
            R.set_range_scene(a, other, "striking")
        arrange(a, holding=held("water bucket"))
        scene = [a, friend, foe]
        sides = {"A": "bar", "F": "bar", "E": "pit"}
        throw = common("throw_object")

        def worth(target):
            return AI.value(throw, a, target, None, scene, sides=sides)

        dry_friend = worth(friend)
        conds(friend)["burning"] = [4, 4]
        burning_friend = worth(friend)
        assert burning_friend > dry_friend
        dry_foe = worth(foe)
        assert dry_foe < AI.value(common("jab"), a, foe, None, scene, sides=sides)  # a splash on a dry foe is little
        conds(foe)["burning"] = [4]
        assert worth(foe) < dry_foe  # and it would put their fire out

    def test_smother_is_for_friends(self, make_char):
        a, friend, foe = make_char("A", side="bar"), make_char("F", side="bar"), make_char("E")
        for other in (friend, foe):
            R.set_range_scene(a, other, "striking")
        scene, sides = [a, friend, foe], {"A": "bar", "F": "bar", "E": "pit"}
        for c in (friend, foe):
            conds(c)["burning"] = [4, 4]
        smother = common("smother")
        assert (
            AI.value(smother, a, friend, None, scene, sides=sides)
            > 0
            > AI.value(smother, a, foe, None, scene, sides=sides)
        )

    def test_a_torch_on_a_wet_enemy(self, pair):
        a, b = pair
        arrange(a, holding=held("torch"))
        conds(b)["wet"] = 2
        exp = X.expect_scene(a, common("swing_object"), b, None, [a, b])
        facts = {(e.event, e.what) for e in exp.facts()}
        assert (EV.Damaged, "") in facts and (EV.ConditionRemoved, "wet") in facts
        assert (EV.ConditionApplied, "burning") not in facts
        del conds(b)["wet"]
        dry = {(e.event, e.what) for e in X.expect_scene(a, common("swing_object"), b, None, [a, b]).facts()}
        assert (EV.ConditionApplied, "burning") in dry

    def test_condition_facts_both_ways(self, pair):
        a, _ = pair
        assert [(e.event, e.what) for e in X.condition_facts(a, "burning")] == [(EV.ConditionApplied, "burning")]
        conds(a)["burning"] = [2]
        assert [(e.event, e.what) for e in X.condition_facts(a, "wet")] == [
            (EV.ConditionRemoved, "burning"),
            (EV.ConditionApplied, "wet"),
        ]
        del conds(a)["burning"]
        conds(a)["wet"] = 2
        assert [(e.event, e.what) for e in X.condition_facts(a, "burning")] == [(EV.ConditionRemoved, "wet")]

    def test_a_bucket_removes_every_instance_in_the_facts(self, pair):
        a, b = pair
        conds(b)["burning"] = [4, 3, 2]
        e = Expect(EV.ConditionRemoved, 1.0, what="burning")
        assert AI.trouble_of(e, b) == pytest.approx(-3 * AI.HARM["burning"])

    def test_fire_cells_are_hazards_and_water_is_welcome(self, pair, yard):
        a, b = pair
        put(yard, (a, (2, 2)), (b, (1, 1)))
        use_grid(a.session, yard)
        oil, puddle, floor = (3, 2), (5, 2), (4, 3)
        assert AI.hazard(a, oil, yard) > AI.hazard(a, floor, yard) == 0
        assert AI.hazard(a, puddle, yard) > 0  # the slip, and a soaking that does nothing for a dry fighter
        conds(a)["burning"] = [4, 4]
        assert AI.hazard(a, puddle, yard) < AI.hazard(a, floor, yard) + 1e-9  # a puddle puts the fire out


# =========================================================================== the words


class TestWords:
    def said(self, out) -> str:
        text = rec(out)["summary"]
        assert not re.search(r"\d", text) and "turn" not in text
        return text

    def test_a_molotov(self, pair):
        a, b = pair
        arrange(a, holding=held("molotov"))
        text = self.said(go(a, common("throw_firebomb"), b, ScriptedDice({**HIT, "damage": 2})))
        assert "B is on fire" in text

    def test_a_burning_turn(self, pair):
        a, _ = pair
        conds(a)["burning"] = [3]
        conds(a)["poisoned"] = [3]
        text = self.said(end_turn(a))
        assert "A keeps burning" in text and "A suffers from the poison" in text
        assert rec(end_turn(a))["flags"] == ["A loses 1 HP to the flames", "A loses 1 HP to poison"]

    def test_a_catch(self, pair):
        a, b = pair
        clinch(a, b)
        conds(a)["burning"] = [3]
        out = end_turn(a, ScriptedDice({"spread": 2}))
        assert "B catches fire from A" in self.said(out) and "B:caught_fire" in rec(out)["flags"]
        assert rec(out)["spread_check"]["needed"] == R.SPREAD_DC

    def test_a_bucket_on_a_burning_fighter(self, pair):
        a, b = pair
        arrange(a, holding=held("water bucket"))
        conds(b)["burning"] = [3]
        text = self.said(go(a, common("throw_object"), b, ScriptedDice({**HIT, "damage": 2})))
        assert "B is soaked" in text and "B is doused and the flames go out" in text and "no longer" not in text

    def test_stop_drop_and_roll(self, pair):
        a, _ = pair
        conds(a)["burning"] = [3]
        assert "A is no longer on fire" in self.said(go(a, common("put_out"), dice=ScriptedDice()))

    def test_the_band_after_a_hit(self, pair):
        a, b = pair
        record = rec(go(a, action(on_hit=["burning", "burning"]), b, ScriptedDice(HIT)))
        assert record["target_state"]["burning_stacks"] == 2 and "burning" in record["target_state"]["conditions"]


class TestScreens:
    def test_the_object_lines_say_what_it_inflicts(self):
        from fights.present.editor.objects import object_words

        torch, bucket, dagger = held("torch"), held("water bucket"), held("poisoned dagger")
        assert "sets them alight (margin>=2)" in object_words(torch)
        assert "soaks them" in object_words(bucket) and "poisons them" in object_words(dagger)
        assert "makes them bleed" in object_words(dagger)
        assert "sets them alight" in PF_TEXT.obj_label(held("molotov")) and "a hit soaks them" in PF_TEXT.obj_details(
            bucket
        )

    def test_the_pickers_offer_the_new_conditions(self):
        for cond in ("burning", "wet", "poisoned"):
            assert cond in PE_STEPS.PATH_KINDS["cond"][1] and cond in PE_STEPS.PATH_KINDS["conds"][1]
            assert any(cond in f.choices for f in PE_FIELDS.OBJECT_FIELDS if f.path == "inflicts")


class TestScenarios:
    def arranged(self, aid):
        from fights.engine import balance as B

        a = common(aid)
        sc = B.scenario(a, B.baseline(), B.baseline())
        assert R.why_not(sc["state"], B.scenario_command(a, sc)) is None, aid
        return sc

    def test_put_out_has_a_burning_actor_with_a_list(self):
        sc = self.arranged("put_out")
        assert R.st(sc["actor"])["conditions"]["burning"] == [3] and not R.clinched(sc["actor"])

    def test_smother_has_a_burning_target(self):
        sc = self.arranged("smother")
        assert R.st(sc["defender"])["conditions"]["burning"] == [3]

    def test_the_firebomb_has_a_molotov_in_hand(self):
        sc = self.arranged("throw_firebomb")
        assert "molotov" in R.st(sc["actor"])["holding"]["tags"]

    def test_give_stores_a_list_for_every_stacking_kind(self):
        from fights.engine import balance as B

        c = B.baseline()
        for kind in R.STACKING:
            sc = B.scenario(action(target="self", requires={"self_has": [kind]}), c, c)
            assert R.st(sc["actor"])["conditions"][kind] == [3]
