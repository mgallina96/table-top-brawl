"""Unit tests for resolve.py: helpers, legality, turn model and resolution, one rule at a time.

All fighters are synthetic (every stat 5, 20 HP, 10 stamina) unless a test says otherwise, so with
ScriptedDice an `attack` X against a `defense` Y has margin X - Y + to_hit + mods.
"""

from __future__ import annotations

import json
import os
import random

import pytest

from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine.steps.migrate import migrate_action
from fights.engine import narration as N
from conftest import Dice, ScriptedDice, action, common, flags_of, made, pin, rec, Events, Events, put, tweak
from fights.engine import dice as D
from fights.engine import events as EV


def conds(c):
    return R.st(c)["conditions"]


# =========================================================================== io


class TestLoadSave:
    def test_load_sets_path(self, make_char):
        a = make_char("A")
        assert a["_path"].endswith("A.json")
        assert a["name"] == "A"

    @pytest.mark.parametrize("missing", ["name", "stats", "actions", "starting_status"])
    def test_load_rejects_missing_key(self, tmp_path, missing):
        from conftest import Dice, ScriptedDice, sheet

        data = sheet("A")
        del data[missing]
        p = tmp_path / "a.json"
        p.write_text(json.dumps(data))
        with pytest.raises(SystemExit, match=f"missing '{missing}'"):
            R.load(str(p))

    def test_save_roundtrip_keeps_path_and_leaves_the_file(self, make_char, tmp_path, _fight):
        a = make_char("A")
        before = (tmp_path / "A.json").read_bytes()
        R.st(a)["hp"] = 7
        a.session.save()
        assert a["_path"].endswith("A.json")
        assert (tmp_path / "A.json").read_bytes() == before
        assert json.loads((_fight.folder / R.STATE).read_text())["fighters"]["A"]["hp"] == 7
        assert R.st(R.open_fight(_fight.folder).join(R.load(a["_path"])))["hp"] == 7

    def test_save_leaves_no_tempfiles(self, make_char, tmp_path, _fight):
        a = make_char("A")
        a.session.save()
        a.session.save()
        assert sorted(os.listdir(tmp_path)) == ["A.json", "fight"]
        assert sorted(os.listdir(_fight.folder)) == ["fight.commands", R.STATE]

    def test_save_keeps_unicode(self, make_char, tmp_path, _fight):
        a = make_char("Zoë")  # Zoë.json: its id is "Zoë"
        a.session.save()
        assert "Zoë" in (_fight.folder / R.STATE).read_text(encoding="utf-8")


# =========================================================================== action pool


class TestActionPool:
    def test_common_actions_tagged_and_cached(self):
        pool = R.common_actions()
        assert pool and all(a["source"] == "common" for a in pool)
        assert R.common_actions() is pool

    def test_all_actions_without_own_is_common_pool(self, make_char):
        a = make_char("A")
        assert [x["id"] for x in R.all_actions(a)] == [x["id"] for x in R.common_actions()]

    def test_own_action_overrides_common_in_place(self, make_char):
        jab = tweak(common("jab"), "damage", dice="1d8")
        jab.pop("source")
        a = make_char("A", actions=[jab])
        acts = R.all_actions(a)
        ids = [x["id"] for x in acts]
        assert ids == [x["id"] for x in R.common_actions()]  # same order, no duplicate
        mine = acts[ids.index("jab")]
        assert mine["source"] == "character" and Q.damage_dice(mine) == "1d8"

    def test_own_new_action_appended(self, make_char):
        sig = {"id": "sig", "name": "signature", "category": "strike"}
        a = make_char("A", actions=[sig])
        acts = R.all_actions(a)
        assert acts[-1]["id"] == "sig" and acts[-1]["source"] == "character"
        assert "source" not in a["actions"][0]  # the sheet itself isn't tagged

    def test_common_path_override(self, tmp_path):
        pool = tmp_path / "pool.json"
        pool.write_text(json.dumps({"actions": [{"id": "only", "name": "only", "category": "recovery"}]}))
        R.COMMON_PATH = pool  # restored by the autouse fixture
        assert [a["id"] for a in R.common_actions()] == ["only"]

    def test_find_action(self, make_char):
        a = make_char("A")
        assert R.find_action(a, "jab")["id"] == "jab"
        with pytest.raises(SystemExit, match="no action 'nope' for A"):
            R.find_action(a, "nope")


# =========================================================================== helpers


class TestHelpers:
    def test_has_prone_includes_down(self, make_char):
        a = make_char("A", current={"conditions": {"down": None}})
        assert R.has(a, "prone") and R.has(a, "down")
        assert not R.has(a, "pinned")

    @pytest.mark.parametrize("hp,is_dead", [(20, False), (0, False), (-10, False), (-11, True), (-50, True)])
    def test_dead_threshold(self, make_char, hp, is_dead):
        assert R.dead(make_char("A", current={"hp": hp})) is is_dead

    def test_stat_alternatives_take_higher(self, make_char):
        a = make_char("A", stats={"STR": 3, "AGI": 8})
        assert R.stat(a, "STR") == 3
        assert R.stat(a, "STR|AGI") == 8
        assert R.stat(a, "AGI|STR") == 8

    def test_mods_clean(self, make_char):
        assert R.mods(make_char("A")) == (0, 0)

    @pytest.mark.parametrize("cond", sorted(R.CONDITIONS))
    def test_mods_each_condition(self, make_char, cond):
        if cond == "pinned":  # a pin is a grapple, not a stored condition (a status change drops it, as replay does)
            a, b = make_char("A"), make_char("B")
            a.session.set_range(a, b, "clinch")
            pin(b, a)
        else:
            a = make_char("A", current={"conditions": {cond: None}})
        atk, dfn = R.CONDITIONS[cond][:2]
        if cond == "cornered":
            dfn = 0  # only applies against AGI defense, in resolve()
        assert R.mods(a) == (atk, dfn)

    def test_mods_stack(self, make_char):
        a = make_char("A", current={"conditions": {"dazed": 1, "prone": None, "winded": 2}})
        assert R.mods(a) == (-2 - 1 - 1, -2 - 2)

    def test_mods_knockdowns_and_empty_stamina(self, make_char):
        a = make_char("A", current={"knockdowns": 2, "stamina": 0})
        assert R.mods(a) == (-4, -4)

    def test_get_range_defaults_apart(self, pair, make_char):
        a, b = pair
        assert R.band_between(a, b) == "striking"
        assert R.band_between(a, make_char("C")) == "apart"

    def test_set_range_symmetric(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        assert R.band_between(a, b) == R.band_between(b, a) == "clinch"
        assert R.clinched(a) and R.clinched(b)
        assert len(a.session.state.grapples) == 1  # one relation, whoever asks

    def test_leaving_clinch_releases_pin_both_ways(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        put(b, pinned_by="A", submission_progress=1)
        a.session.set_range(a, b, "striking")
        assert R.pinned_by(b) is None
        assert not R.has(b, "pinned")
        assert R.hold_progress(b) == 0

    def test_staying_in_clinch_keeps_pin(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        put(b, pinned_by="A")
        a.session.set_range(a, b, "clinch")
        assert R.pinned_by(b) == "A"

    def test_leaving_clinch_keeps_pin_by_someone_else(self, pair, make_char):
        a, b = pair
        c = make_char("C")
        a.session.set_range(a, b, "clinch")
        c.session.set_range(c, b, "clinch")
        put(b, pinned_by="C")
        a.session.set_range(a, b, "striking")
        assert R.pinned_by(b) == "C" and R.band_between(c, b) == "clinch"

    def test_apply_sets_default_duration(self, make_char):
        a = make_char("A")
        for c in ("dazed", "blinded", "prone"):
            R.apply(a, c, Events())
            assert conds(a)[c] == R.CONDITIONS[c][2]

    def test_apply_winded_costs_stamina_floored(self, make_char):
        a = make_char("A", current={"stamina": 5})
        R.apply(a, "winded", Events())
        assert R.st(a)["stamina"] == 3
        put(a, stamina=1)
        R.apply(a, "winded", Events())
        assert R.st(a)["stamina"] == 0

    def test_apply_prone_drops_held_object(self, make_char):
        a = make_char("A", current={"holding": {"name": "chair", "tags": ["heavy"]}})
        ev = Events()
        R.apply(a, "prone", ev)
        assert R.st(a)["holding"] is None
        assert ev.has(EV.Dropped, who="A", item="chair") and flags_of(ev) == ["A drops chair"]

    @pytest.mark.parametrize("spec,lo,hi", [("1d4", 1, 4), ("2d6", 2, 12), ("d8", 1, 8), ("2D4", 2, 8)])
    def test_roll_bounds(self, spec, lo, hi):
        dice = D.Dice(0)
        vals = {dice.roll("damage", None, spec) for _ in range(2000)}
        assert vals == set(range(lo, hi + 1))

    def test_initiative_of(self, make_char):
        assert R.initiative_of(make_char("A", initiative=7)) == 7
        assert R.initiative_of(make_char("B", stats={"AGI": 7, "WIT": 4})) == (14 + 4) // 3


class TestBand:
    @pytest.mark.parametrize(
        "hp,band",
        [
            (20, "fresh"),
            (16, "fresh"),
            (15, "hurt"),
            (10, "hurt"),
            (9, "badly hurt"),
            (5, "badly hurt"),
            (4, "barely standing"),
            (1, "barely standing"),
            (0, "down"),
            (-10, "down"),
            (-11, "dead"),
        ],
    )
    def test_hp_band(self, make_char, hp, band):
        assert R.band(make_char("A", current={"hp": hp}))["hp_band"] == band

    @pytest.mark.parametrize(
        "sp,band", [(10, "fresh"), (7, "fresh"), (6, "tiring"), (3, "tiring"), (2, "exhausted"), (0, "exhausted")]
    )
    def test_stamina_band(self, make_char, sp, band):
        assert R.band(make_char("A", current={"stamina": sp}))["stamina_band"] == band

    def test_band_fields(self, make_char):
        a = make_char(
            "A",
            current={"conditions": {"rattled": 2, "dazed": 1}, "holding": {"name": "mug", "tags": []}, "knockdowns": 1},
        )
        other = make_char("B")
        make_char("C")  # unplaced: apart, so not listed
        a.session.set_range(a, other, "clinch")
        put(a, pinned_by="B")
        b = R.band(a)
        assert b["conditions"] == ["dazed", "pinned", "rattled"]
        assert b["holding"] == "mug"
        assert b["range"] == {"B": "clinch"}
        assert b["pinned_by"] == "B" and b["knockdowns"] == 1 and b["dead"] is False
        assert "pinned" not in R.st(a)["conditions"]


# =========================================================================== legality


class TestWhyNot:
    def wn(self, a, actor, target=None, env=(), obj=None):
        return R.why_not(
            actor.session.state, R.Command(actor=actor, action=a, target=target, object=obj, others=(), env=set(env))
        )

    def test_ok(self, pair):
        a, b = pair
        assert self.wn(common("jab"), a, b) is None

    def test_actor_dead(self, pair):
        a, b = pair
        put(a, hp=-11)
        assert self.wn(common("jab"), a, b) == "actor is dead"

    def test_actor_down(self, pair):
        a, b = pair
        put(a, hp=0)
        assert self.wn(common("wait"), a) == "actor is down"

    def test_stamina(self, pair):
        a, b = pair
        put(a, stamina=2)
        assert self.wn(common("haymaker"), a, b) == "not enough stamina (2/3)"
        put(a, stamina=3)
        assert self.wn(common("haymaker"), a, b) is None

    def test_stamina_checked_before_turn_regen(self, pair):
        """why_not sees stamina before start_turn's +1, so cost == stamina + 1 is refused."""
        a, b = pair
        put(a, stamina=1)
        assert self.wn(common("cross"), a, b).startswith("not enough stamina")

    def test_prone(self, pair):
        a, b = pair
        conds(a)["prone"] = None
        assert self.wn(common("jab"), a, b) == "actor is on the ground"
        assert self.wn(common("get_up"), a) is None

    def test_pinned(self, pair):
        a, b = pair
        put(a, pinned_by="B")
        assert self.wn(common("jab"), a, b) == "actor is pinned"
        assert self.wn(common("wait"), a) is None

    def test_min_stat(self, pair):
        a, b = pair
        a["stats"]["AGI"] = 3
        assert self.wn(common("kick"), a, b) == "needs AGI 4 (has 3)"

    def test_self_has_and_self_not(self, pair):
        a, b = pair
        assert self.wn(common("get_up"), a) == "actor is not prone"
        act = action(requires={"self_not": ["dazed"]})
        conds(a)["dazed"] = 1
        assert self.wn(act, a, b) == "actor is dazed"

    def test_env_tag(self, pair):
        a, b = pair
        assert self.wn(common("throw_dirt"), a, b) == "scene has no 'blinding' (pass --env)"
        assert self.wn(common("throw_dirt"), a, b, env={"blinding"}) is None

    def test_holding_tag(self, pair):
        a, b = pair
        assert self.wn(common("swing_object"), a, b) == "actor is not holding something swingable"
        put(a, holding={"name": "bottle", "tags": ["throwable"]})
        assert self.wn(common("swing_object"), a, b) == "actor is not holding something swingable"
        put(a, holding={"name": "chair", "tags": ["swingable"]})
        assert self.wn(common("swing_object"), a, b) is None

    def test_not_holding_and_not_clinched(self, pair):
        a, b = pair
        obj = {"name": "x", "tags": []}
        assert self.wn(common("pick_up"), a, obj=obj) is None
        put(a, holding={"name": "chair", "tags": []})
        assert self.wn(common("pick_up"), a, obj=obj) == "actor's hands are full"
        put(a, holding=None)
        a.session.set_range(a, b, "clinch")
        assert self.wn(common("pick_up"), a, obj=obj) == "actor is in a clinch"

    def test_picks_up_needs_object(self, pair):
        a, _ = pair
        assert self.wn(common("pick_up"), a) == "needs --object"

    def test_self_action_ignores_target(self, pair):
        a, b = pair
        put(b, hp=-30)
        assert self.wn(common("guard"), a, None) is None
        assert self.wn(common("guard"), a, b) is None

    def test_needs_defender(self, pair):
        a, _ = pair
        assert self.wn(common("jab"), a, None) == "needs a defender"

    def test_defender_dead(self, pair):
        a, b = pair
        put(b, hp=-11)
        assert self.wn(common("jab"), a, b) == "defender is dead"

    def test_down_defender_is_targetable(self, pair):
        a, b = pair
        put(b, hp=0)
        conds(b)["down"] = None
        assert self.wn(common("stomp"), a, b) is None
        assert self.wn(common("help"), a, b) is None

    @pytest.mark.parametrize("r,ok", [("apart", False), ("striking", True), ("clinch", True)])
    def test_range(self, pair, r, ok):
        a, b = pair
        R.set_range_scene(a, b, r)
        res = self.wn(common("jab"), a, b)
        assert (res is None) is ok
        if not ok:
            assert res == "wrong range (apart; needs striking/clinch)"

    def test_range_missing_means_any(self, pair):
        a, b = pair
        act = action()
        del act["range"]
        for r in R.RANGES:
            R.set_range_scene(a, b, r)
            assert self.wn(act, a, b) is None

    def test_target_has_and_not(self, pair):
        a, b = pair
        assert self.wn(common("stomp"), a, b) == "defender is not prone"
        conds(b)["prone"] = None
        assert self.wn(common("stomp"), a, b) is None
        put(b, pinned_by="A")
        assert self.wn(common("stomp"), a, b) == "defender is pinned"
        assert self.wn(common("help"), a, b) == "defender is not down"

    def test_target_pinned_by_self(self, pair, make_char):
        a, b = pair
        c = make_char("C")
        a.session.set_range(a, b, "clinch")
        c.session.set_range(c, b, "clinch")
        assert self.wn(common("ground_pound"), a, b) == "defender is not pinned by actor"
        put(b, pinned_by="C")
        assert self.wn(common("ground_pound"), a, b) == "defender is not pinned by actor"
        put(b, pinned_by="A")
        assert self.wn(common("ground_pound"), a, b) is None

    def test_check_order_dead_before_stamina(self, pair):
        a, b = pair
        put(a, hp=-11, stamina=0)
        assert self.wn(common("haymaker"), a, b) == "actor is dead"


# =========================================================================== turn model


class TestTurn:
    def test_start_turn_clears_stances_and_regens(self, make_char):
        a = make_char("A", current={"stamina": 4, "conditions": {"guarding": None, "bracing": None, "dazed": 1}})
        R.start_turn(a)
        assert conds(a) == {"dazed": 1}
        assert R.st(a)["stamina"] == 5

    def test_start_turn_regen_capped(self, make_char):
        a = make_char("A")
        R.start_turn(a)
        assert R.st(a)["stamina"] == 10

    def test_start_turn_winded_no_regen(self, make_char):
        a = make_char("A", current={"stamina": 4, "conditions": {"winded": 2}})
        R.start_turn(a)
        assert R.st(a)["stamina"] == 4

    def test_end_turn_ticks(self, make_char):
        a = make_char("A", current={"conditions": {"dazed": 1, "rattled": 2, "prone": None}})
        R.end_turn(a, Events())
        assert conds(a) == {"rattled": 1, "prone": None}
        R.end_turn(a, Events())
        assert conds(a) == {"prone": None}

    def test_end_turn_fresh_conditions_dont_tick(self, make_char):
        a = make_char("A", current={"conditions": {"dazed": 1, "off_balance": 1}})
        R.end_turn(a, Events(), fresh=["off_balance"])
        assert conds(a) == {"off_balance": 1}

    def test_bleeding(self, make_char):
        a = make_char("A", current={"hp": 5, "conditions": {"bleeding": [3]}})
        ev = Events()
        R.end_turn(a, ev)
        assert R.st(a)["hp"] == 4
        assert conds(a)["bleeding"] == [2]
        assert ev.has(EV.Damaged, who="A", amount=1, cause="bleeding") and flags_of(ev) == ["A loses 1 HP to bleeding"]

    def test_bleeding_can_knock_down(self, make_char):
        a = make_char("A", current={"hp": 1, "conditions": {"bleeding": [2]}})
        ev = Events()
        R.end_turn(a, ev)
        assert R.st(a)["hp"] == 0
        assert ev.has(EV.Down, who="A")
        assert {"down", "wounded"} <= set(conds(a))
        assert R.st(a)["knockdowns"] == 1

    def test_bleeding_continues_while_down(self, make_char):
        a = make_char("A", current={"hp": 0, "conditions": {"bleeding": [2], "down": None}})
        ev = Events()
        R.end_turn(a, ev)
        assert R.st(a)["hp"] == -1 and flags_of(ev) == ["A loses 1 HP to bleeding"]
        assert R.st(a).get("knockdowns", 0) == 0  # already down: no second knockdown


# =========================================================================== resolution: rolls


class TestRolls:
    def test_hit(self, pair):
        a, b = pair
        rng = ScriptedDice({"attack": 9, "defense": 5})
        ev = rec(a.session.resolve(R.Command(actor=a, action=action(), target=b, others=()), rng))
        assert (ev["result"], ev["attack_roll"], ev["defense_roll"], ev["margin"]) == ("hit", 14, 10, 4)
        assert rng.names() == ["attack", "defense"]

    def test_margin_zero_misses(self, pair):
        a, b = pair
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(on_miss_self=["off_balance"]), target=b, others=()),
                ScriptedDice({"attack": 5, "defense": 5}),
            )
        )
        assert ev["result"] == "miss" and ev["damage"] == 0
        assert ev["actor_conditions"] == ["off_balance"]
        assert conds(a)["off_balance"] == 1  # fresh: not ticked this turn
        assert "target_state" in ev and "actor_state" in ev

    def test_crit(self, pair):
        a, b = pair
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(damage="1d4", on_crit=["dazed"]), target=b, others=()),
                ScriptedDice({"attack": 10, "defense": 5, "damage": 1}),
            )
        )
        assert ev["result"] == "crit" and ev["margin"] == 5
        assert ev["damage"] == 1 + 2
        assert ev["target_conditions"] == ["dazed"]
        assert R.st(b)["hp"] == 17

    def test_to_hit(self, pair):
        a, b = pair
        out = a.session.resolve(
            R.Command(actor=a, action=action(to_hit=-2), target=b, others=()), ScriptedDice({"attack": 6, "defense": 5})
        )
        assert out.result == "miss"
        out = a.session.resolve(
            R.Command(actor=a, action=action(to_hit=2), target=b, others=()), ScriptedDice({"attack": 4, "defense": 5})
        )
        assert out.result == "hit"

    def test_attack_and_defense_alternatives(self, make_char):
        a = make_char("A", stats={"STR": 2, "TEC": 9})
        b = make_char("B", stats={"AGI": 1, "TEC": 1, "END": 9})
        R.set_range_scene(a, b, "striking")
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(attack="STR|TEC", defense="AGI|TEC"), target=b, others=()),
                ScriptedDice({"attack": 1, "defense": 1}),
            )
        )
        assert (ev["attack_roll"], ev["defense_roll"]) == (10, 2)

    def test_condition_mods_apply(self, pair):
        a, b = pair
        conds(a)["dazed"] = 1  # -2 attack
        conds(b)["off_balance"] = 1  # -2 defense
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(), target=b, others=()), ScriptedDice({"attack": 5, "defense": 5})
            )
        )
        assert (ev["attack_roll"], ev["defense_roll"]) == (8, 8)

    @pytest.mark.parametrize("defense,hits", [("AGI", True), ("STR|AGI", True), ("END", False)])
    def test_cornered_only_vs_agi(self, pair, defense, hits):
        a, b = pair
        conds(b)["cornered"] = None
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(defense=defense), target=b, others=()),
                ScriptedDice({"attack": 5, "defense": 5}),
            )
        )
        assert (ev["result"] == "hit") is hits

    def test_guarding_absorbs_strike_and_is_consumed(self, pair):
        a, b = pair
        conds(b)["guarding"] = None
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(), target=b, others=()), ScriptedDice({"attack": 8, "defense": 5})
            )
        )
        assert ev["defense_roll"] == 13 and ev["result"] == "miss"
        assert "guarding" not in conds(b)
        assert "B's guarding absorbs part of it" in ev["flags"]

    def test_guarding_ignores_grapple(self, pair):
        a, b = pair
        conds(b)["guarding"] = None
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(category="grapple"), target=b, others=()),
                ScriptedDice({"attack": 8, "defense": 5}),
            )
        )
        assert ev["result"] == "hit" and "guarding" in conds(b)

    @pytest.mark.parametrize("cat", ["grapple", "movement"])
    def test_bracing_absorbs_grapple_and_movement(self, pair, cat):
        a, b = pair
        conds(b)["bracing"] = None
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(category=cat), target=b, others=()),
                ScriptedDice({"attack": 8, "defense": 5}),
            )
        )
        assert ev["defense_roll"] == 13 and "bracing" not in conds(b)

    def test_bracing_ignores_strike(self, pair):
        a, b = pair
        conds(b)["bracing"] = None
        a.session.resolve(
            R.Command(actor=a, action=action(), target=b, others=()), ScriptedDice({"attack": 8, "defense": 5})
        )
        assert "bracing" in conds(b)

    def test_auto_skips_rolls(self, pair):
        a, b = pair
        rng = ScriptedDice()
        ev = rec(
            a.session.resolve(
                R.Command(
                    actor=a, action=action(auto=True, on_hit=[{"cond": "dazed", "min_margin": 9}]), target=b, others=()
                ),
                rng,
            )
        )
        assert ev["result"] == "auto" and ev["margin"] is None and ev["attack_roll"] is None
        assert ev["target_conditions"] == ["dazed"]  # min_margin is ignored on auto actions
        assert rng.asked == []

    @pytest.mark.parametrize("die,dazed", [(7, False), (8, True)])
    def test_on_hit_min_margin(self, pair, die, dazed):
        a, b = pair
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(on_hit=[{"cond": "dazed", "min_margin": 3}]), target=b, others=()),
                ScriptedDice({"attack": die, "defense": 5}),
            )
        )
        assert ev["result"] == "hit"
        assert ("dazed" in conds(b)) is dazed

    def test_on_hit_conditions_deduplicated(self, pair):
        a, b = pair
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(on_hit=["dazed"], on_crit=["dazed"]), target=b, others=()),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert ev["target_conditions"] == ["dazed"]

    def test_cost_paid_after_regen(self, pair):
        a, b = pair
        put(a, stamina=5)
        a.session.resolve(
            R.Command(actor=a, action=action(cost=3), target=b, others=()), ScriptedDice({"attack": 1, "defense": 10})
        )
        assert R.st(a)["stamina"] == 3

    def test_actor_old_conditions_tick(self, pair):
        a, b = pair
        conds(a)["dazed"] = 1
        a.session.resolve(
            R.Command(actor=a, action=action(), target=b, others=()), ScriptedDice({"attack": 10, "defense": 1})
        )
        assert "dazed" not in conds(a)

    def test_target_conditions_dont_tick_on_attackers_turn(self, pair):
        a, b = pair
        conds(b)["rattled"] = 2
        a.session.resolve(
            R.Command(actor=a, action=action(), target=b, others=()), ScriptedDice({"attack": 1, "defense": 10})
        )
        assert conds(b)["rattled"] == 2


# =========================================================================== resolution: damage


class TestDamage:
    def test_damage_stat_bonus(self, make_char):
        a, b = make_char("A", stats={"STR": 9}), make_char("B", stats={"AGI": 9})
        R.set_range_scene(a, b, "striking")
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(attack="TEC", damage="1d4", damage_stat="STR"), target=b, others=()),
                ScriptedDice({"attack": 9, "defense": 1, "damage": 3}),
            )
        )
        assert ev["damage"] == 3 + (9 - 4) // 2
        assert R.st(b)["hp"] == 20 - 5

    def test_damage_floor_is_one(self, make_char):
        a, b = make_char("A", stats={"STR": 1}), make_char("B")
        R.set_range_scene(a, b, "striking")
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(attack="TEC", damage="1d4", damage_stat="STR"), target=b, others=()),
                ScriptedDice({"attack": 9, "defense": 5, "damage": 1}),
            )
        )
        assert ev["damage"] == 1

    def test_damage_dice_bounds(self, pair):
        a, b = pair
        rng = ScriptedDice({"attack": 9, "defense": 5, "damage": 12})
        ev = rec(a.session.resolve(R.Command(actor=a, action=action(damage="2d6"), target=b, others=()), rng))
        assert ev["damage"] == 12 and rng.asked[2][:3] == ("damage", "B", "2d6")

    def test_no_damage_without_dice(self, pair):
        a, b = pair
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(), target=b, others=()), ScriptedDice({"attack": 9, "defense": 5})
            )
        )
        assert ev["damage"] == 0 and R.st(b)["hp"] == 20 and ev["nerve_check"] is None

    def test_self_damage(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("headbutt"), target=b, others=()),
                ScriptedDice({"attack": 9, "defense": 5, "damage": 1}),
            )
        )
        assert R.st(a)["hp"] == 19
        assert ev["target_conditions"] == ["dazed"]

    def test_self_damage_never_drops_below_one(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        put(a, hp=1)
        a.session.resolve(
            R.Command(actor=a, action=common("headbutt"), target=b, others=()),
            ScriptedDice({"attack": 9, "defense": 5, "damage": 1}),
        )
        assert R.st(a)["hp"] == 1
        assert "down" not in conds(a)


class TestNerve:
    def hit(self, a, b, *dice):
        return rec(
            a.session.resolve(
                R.Command(actor=a, action=action(damage="1d4"), target=b, others=()),
                ScriptedDice({"attack": 9, "defense": 5, "damage": 1} | dict(zip(("nerve",), dice))),
            )
        )

    def test_no_check_above_threshold(self, pair):
        a, b = pair
        put(b, hp=8)
        assert self.hit(a, b)["nerve_check"] is None  # 7 > 6

    def test_pass(self, pair):
        a, b = pair
        put(b, hp=7)
        ev = self.hit(a, b, 2)
        assert ev["nerve_check"] == {"roll": 7, "needed": 7, "passed": True, "parts": [["d10", 2], ["NRV", 5]]}
        assert R.st(b)["low_hp_checked"] is True
        assert "B:wants_to_yield" not in ev["flags"]

    def test_fail_raises_flag(self, pair):
        a, b = pair
        put(b, hp=7)
        ev = self.hit(a, b, 1)
        assert ev["nerve_check"]["passed"] is False
        assert "B:wants_to_yield" in ev["flags"]

    def test_repeat_check_is_harder(self, pair):
        a, b = pair
        put(b, hp=6, low_hp_checked=True)
        ev = self.hit(a, b, 3)
        assert ev["nerve_check"] == {"roll": 8, "needed": 9, "passed": False, "parts": [["d10", 3], ["NRV", 5]]}

    def test_rattled_penalty(self, pair):
        a, b = pair
        put(b, hp=7)
        conds(b)["rattled"] = 2
        assert self.hit(a, b, 3)["nerve_check"]["roll"] == 3 + 5 - 2

    def test_unwilling_to_yield(self, make_char):
        a, b = make_char("A"), make_char("B", willing_to_yield=False)
        R.set_range_scene(a, b, "striking")
        put(b, hp=7)
        ev = self.hit(a, b, 1)
        assert ev["nerve_check"]["passed"] is False
        assert "B:wants_to_yield" not in ev["flags"]


# =========================================================================== down / dead / help


class TestDownAndDead:
    def test_knockdown_at_zero(self, pair):
        a, b = pair
        put(b, hp=3, holding={"name": "chair", "tags": []})
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(damage="1d4"), target=b, others=()),
                ScriptedDice({"attack": 9, "defense": 5, "damage": 3}),
            )
        )
        assert R.st(b)["hp"] == 0
        assert {"down", "wounded"} <= set(conds(b))
        assert R.st(b)["knockdowns"] == 1 and R.st(b)["holding"] is None
        assert "B:down" in ev["flags"] and "B drops chair" in ev["flags"]
        assert ev["nerve_check"] is None
        assert ev["target_state"]["hp_band"] == "down"
        assert "B goes down" in ev["beat"]

    def test_hitting_down_fighter_no_second_knockdown(self, pair):
        a, b = pair
        put(b, hp=0, knockdowns=1)
        conds(b).update(down=None, wounded=None)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(damage="1d4"), target=b, others=()),
                ScriptedDice({"attack": 1, "defense": 10, "damage": 2}),
            )
        )
        assert ev["defense_roll"] == 10 + 5 - 10 - 1
        assert R.st(b)["hp"] == -2
        assert R.st(b)["knockdowns"] == 1
        assert not any(f.endswith(":down") for f in ev["flags"])

    def test_down_to_dead(self, pair):
        a, b = pair
        put(b, hp=0, knockdowns=1)
        conds(b).update(down=None, wounded=None)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(auto=True, damage="2d6"), target=b, others=()),
                ScriptedDice({"damage": 11}),
            )
        )
        assert R.st(b)["hp"] == -11 and R.dead(b)
        assert ev["flags"] == ["B:dead"]
        assert ev["target_state"]["hp_band"] == "dead" and ev["target_state"]["dead"] is True
        assert "B is dead" in ev["beat"]

    def test_dead_flag_only_once(self, pair):
        a, b = pair
        put(b, hp=-15)
        conds(b)["down"] = None
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(auto=True, damage="1d4"), target=b, others=()),
                ScriptedDice({"damage": 4}),
            )
        )
        assert not any(f.endswith(":dead") for f in ev["flags"])

    def test_straight_from_standing_to_dead(self, pair):
        a, b = pair
        put(b, hp=5)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(auto=True, damage="2d10"), target=b, others=()),
                ScriptedDice({"damage": 20}),
            )
        )
        assert R.st(b)["hp"] == -15
        assert ev["flags"] == ["B:dead"]
        assert "down" in conds(b)

    def test_second_knockdown_after_back_up(self, pair):
        a, b = pair
        put(b, hp=2, knockdowns=1)
        conds(b)["wounded"] = None
        a.session.resolve(
            R.Command(actor=a, action=action(damage="1d4"), target=b, others=()),
            ScriptedDice({"attack": 9, "defense": 5, "damage": 2}),
        )
        assert R.st(b)["knockdowns"] == 2
        assert R.mods(b)[0] == -2


class TestHelp:
    def downed(self, b, hp=0):
        put(b, hp=hp, knockdowns=1)
        conds(b).update(down=None, wounded=None)

    def test_help_brings_back_up(self, pair):
        a, b = pair
        self.downed(b)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("help"), target=b, others=()), ScriptedDice({"heal": 3}))
        )
        assert ev["healed"] == 3 and R.st(b)["hp"] == 3
        assert "down" not in conds(b) and "wounded" in conds(b)
        assert R.st(b)["knockdowns"] == 1
        assert "B:back_up" in ev["flags"]
        assert "B recovers 3 HP" in ev["beat"] and "B is back in the fight, weakened" in ev["beat"]
        assert (
            R.why_not(b.session.state, R.Command(actor=b, action=common("jab"), target=a, others=(), env=set())) is None
        )

    def test_help_not_enough(self, pair):
        a, b = pair
        self.downed(b, hp=-5)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("help"), target=b, others=()), ScriptedDice({"heal": 3}))
        )
        assert R.st(b)["hp"] == -2 and "down" in conds(b)
        assert "B:back_up" not in ev["flags"]

    def test_heal_capped_at_max(self, pair):
        a, b = pair
        put(b, hp=19)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(auto=True, heal="1d4"), target=b, others=()), ScriptedDice({"heal": 4})
            )
        )
        assert R.st(b)["hp"] == 20 and ev["healed"] == 4
        assert not any(f.endswith(":back_up") for f in ev["flags"])

    def test_dead_cannot_be_healed(self, pair):
        a, b = pair
        put(b, hp=-12)
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=common("help"), target=b, others=(), env=set()))
            == "defender is dead"
        )
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(auto=True, heal="1d4"), target=b, others=()), ScriptedDice()
            )
        )
        assert "healed" not in ev and R.st(b)["hp"] == -12

    def test_help_costs_stamina(self, pair):
        a, b = pair
        self.downed(b)
        put(a, stamina=5)
        a.session.resolve(R.Command(actor=a, action=common("help"), target=b, others=()), ScriptedDice({"heal": 1}))
        assert R.st(a)["stamina"] == 4


# =========================================================================== self actions


class TestSelfActions:
    def test_guard(self, pair):
        a, _ = pair
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("guard"), others=()), ScriptedDice()))
        assert ev["result"] == "auto" and ev["target"] is None
        assert conds(a) == {"guarding": None}
        assert "target_state" not in ev
        assert ev["beat"] == "A tries: cover up; done; A covers up."
        R.start_turn(a)
        assert "guarding" not in conds(a)

    def test_catch_breath_apart(self, make_char):
        a = make_char("A", current={"stamina": 2})
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("catch_breath"), others=()), ScriptedDice()))
        assert ev["stamina_gained"] == 4 + 5 // 4
        assert R.st(a)["stamina"] == 2 + 1 + 5
        assert conds(a) == {}

    def test_catch_breath_near_opponent_drops_guard(self, pair):
        a, _ = pair
        put(a, stamina=2)
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("catch_breath"), others=()), ScriptedDice()))
        assert conds(a) == {"off_balance": 1}
        assert "A drops their guard to breathe" in ev["flags"]

    def test_catch_breath_capped(self, make_char):
        a = make_char("A", current={"stamina": 9})
        a.session.resolve(R.Command(actor=a, action=common("catch_breath"), others=()), ScriptedDice())
        assert R.st(a)["stamina"] == 10

    def test_get_up(self, make_char):
        a = make_char("A", current={"conditions": {"prone": None}})
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("get_up"), others=()), ScriptedDice()))
        assert conds(a) == {} and ev["removed_self_conditions"] == ["prone"]

    def test_pick_up_copies_tags(self, make_char):
        a = make_char("A")
        obj = {"name": "beer bottle", "tags": ["light", "throwable"]}
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("pick_up"), object=obj, others=()), ScriptedDice()))
        obj["tags"].append("mutated")
        assert R.st(a)["holding"] == {"name": "beer bottle", "tags": ["light", "throwable"]}
        assert ev["object"] == "beer bottle"
        assert "(beer bottle)" in ev["beat"]

    def test_wait_only_ticks(self, make_char):
        a = make_char("A", current={"stamina": 3, "conditions": {"dazed": 1}})
        a.session.resolve(R.Command(actor=a, action=common("wait"), others=()), ScriptedDice())
        assert R.st(a)["stamina"] == 4 and conds(a) == {}


# =========================================================================== grapples, pins, range


class TestGrapple:
    def test_grab_sets_clinch(self, pair):
        a, b = pair
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("grab"), target=b, others=()),
                ScriptedDice({"attack": 9, "defense": 5}),
            )
        )
        assert R.band_between(a, b) == R.band_between(b, a) == "clinch"
        assert ev["beat"].endswith("they are locked together.")

    def test_missed_grab_keeps_range(self, pair):
        a, b = pair
        a.session.resolve(
            R.Command(actor=a, action=common("grab"), target=b, others=()), ScriptedDice({"attack": 1, "defense": 10})
        )
        assert R.band_between(a, b) == "striking"

    def test_close_in(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range_scene(a, b, "apart")  # on the arena, 3 cells apart: a dash covers it
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("close_in"), target=b, others=()), ScriptedDice()))
        assert R.band_between(b, a) == "striking" and R.dist(a, b) == 1
        assert ev["beat"].endswith("they are within arm's reach.")

    def test_back_off_removes_cornered(self, pair):
        a, b = pair
        conds(a)["cornered"] = None
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("back_off"), target=b, others=()),
                ScriptedDice({"attack": 9, "defense": 5}),
            )
        )
        assert "cornered" not in conds(a)
        assert ev["beat"].endswith("they are apart.")

    def test_tackle_hit(self, pair):
        a, b = pair
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("tackle"), target=b, others=()),
                ScriptedDice({"attack": 9, "defense": 5, "damage": 1}),
            )
        )
        assert "prone" in conds(b) and "knockdown" in ev["flags"]
        assert R.band_between(a, b) == "clinch"
        assert "knockdown" not in ev["beat"]

    def test_tackle_miss_puts_actor_down(self, pair):
        a, b = pair
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("tackle"), target=b, others=()),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert "prone" in conds(a) and "prone" not in conds(b)
        assert R.band_between(a, b) == "striking"
        assert "A is on the ground" in ev["beat"]

    def test_pin_and_choke_to_submission(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        conds(b)["prone"] = None
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("pin"), target=b, others=()), ScriptedDice({"attack": 9, "defense": 5})
            )
        )
        assert ev["result"] in ("hit", "crit")
        assert R.has(b, "pinned") and R.pinned_by(b) == "A"

        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("choke"), target=b, others=()),
                ScriptedDice({"attack": 5, "defense": 5}),
            )
        )
        assert ev["submission_progress"] == 1 and "winded" in conds(b)
        assert "B:submission_locked" not in ev["flags"]

        # attack, defense, then the one-time yield check (d10 + NRV 5 vs 8)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("choke"), target=b, others=()),
                ScriptedDice({"attack": 5, "defense": 5, "yield": 9}),
            )
        )
        assert ev["submission_progress"] == 2
        assert ev["yield_check"] == {"roll": 14, "needed": 8, "passed": True, "parts": [["d10", 9], ["NRV", 5]]}
        assert "B:submission_locked" in ev["flags"]
        assert "B is caught in a hold they can't escape" in ev["beat"]

    def test_missed_choke_no_progress(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        put(b, pinned_by="A")
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("choke"), target=b, others=()),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert ev["result"] == "miss" and R.hold_progress(b) == 0

    def test_submission_stops_when_target_down(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        put(b, pinned_by="A", hp=1)
        act = tweak(common("choke"), "damage", dice="1d4")
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=act, target=b, others=()),
                ScriptedDice({"attack": 5, "defense": 5, "damage": 4}),
            )
        )
        assert "submission_progress" not in ev and R.hold_progress(b) == 0

    def test_break_free(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        put(b, pinned_by="A", submission_progress=1)
        conds(b).update(prone=None)
        assert (
            R.why_not(b.session.state, R.Command(actor=b, action=common("break_free"), target=a, others=(), env=set()))
            is None
        )
        b.session.resolve(
            R.Command(actor=b, action=common("break_free"), target=a, others=()),
            ScriptedDice({"attack": 9, "defense": 5}),
        )
        assert R.pinned_by(b) is None and not R.has(b, "pinned")
        assert R.hold_progress(b) == 0
        assert R.band_between(a, b) == "striking"

    def test_failed_break_free_stays_pinned(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        put(b, pinned_by="A")
        b.session.resolve(
            R.Command(actor=b, action=common("break_free"), target=a, others=()),
            ScriptedDice({"attack": 1, "defense": 10}),
        )
        assert R.pinned_by(b) == "A"

    def test_shove_releases_pin(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        put(b, pinned_by="A", submission_progress=1)
        a.session.resolve(
            R.Command(actor=a, action=common("shove"), target=b, others=()), ScriptedDice({"attack": 5, "defense": 5})
        )
        assert R.band_between(a, b) == "apart"
        assert R.pinned_by(b) is None and R.hold_progress(b) == 0


# =========================================================================== held objects

BOTTLE = {"name": "beer bottle", "tags": ["light", "swingable", "throwable", "breakable"]}
CHAIR = {"name": "chair", "tags": ["heavy", "swingable", "throwable"]}
KNIFE = {"name": "broken glass", "tags": ["light", "swingable", "sharp"]}


class TestHeldObjects:
    def hold(self, c, obj):
        put(c, holding=json.loads(json.dumps(obj)))

    def test_bottle_breaks(self, pair):
        a, b = pair
        self.hold(a, BOTTLE)
        rng = ScriptedDice({"attack": 9, "defense": 5, "damage": 4})
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("swing_object"), target=b, others=()), rng))
        assert rng.asked[2][:3] == ("damage", "B", "1d6")
        assert ev["damage"] == 4 and ev["object"] == "beer bottle"
        assert R.st(a)["holding"] is None
        assert "beer bottle breaks" in ev["flags"]

    def test_missed_swing_keeps_bottle(self, pair):
        a, b = pair
        self.hold(a, BOTTLE)
        a.session.resolve(
            R.Command(actor=a, action=common("swing_object"), target=b, others=()),
            ScriptedDice({"attack": 1, "defense": 10}),
        )
        assert R.st(a)["holding"]["name"] == "beer bottle"

    @pytest.mark.parametrize("die,dazed", [(7, False), (8, True)])
    def test_heavy_swing(self, pair, die, dazed):
        a, b = pair
        self.hold(a, CHAIR)
        rng = ScriptedDice({"attack": die, "defense": 5, "damage": 10})
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("swing_object"), target=b, others=()), rng))
        assert rng.asked[2][:3] == ("damage", "B", "1d10")
        assert ("dazed" in ev["target_conditions"]) is dazed
        assert R.st(a)["holding"]["name"] == "chair"

    def test_sharp_causes_bleeding(self, pair):
        a, b = pair
        self.hold(a, KNIFE)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("swing_object"), target=b, others=()),
                ScriptedDice({"attack": 9, "defense": 5, "damage": 2}),
            )
        )
        assert "bleeding" in ev["target_conditions"] and conds(b)["bleeding"] == [R.CONDITIONS["bleeding"][2]]

    def test_throw_drops_on_hit(self, pair):
        a, b = pair
        self.hold(a, CHAIR)
        rng = ScriptedDice({"attack": 9, "defense": 5, "damage": 8})
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("throw_object"), target=b, others=()), rng))
        assert rng.asked[2][:3] == ("damage", "B", "1d8")
        assert ev["damage"] == 8 and R.st(a)["holding"] is None
        assert "chair is thrown" in ev["flags"]

    def test_throw_drops_on_miss(self, pair):
        a, b = pair
        self.hold(a, BOTTLE)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw_object"), target=b, others=()),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert ev["result"] == "miss" and R.st(a)["holding"] is None
        assert "beer bottle is thrown" in ev["flags"]

    def test_light_throw_dice(self, pair):
        a, b = pair
        self.hold(a, BOTTLE)
        rng = ScriptedDice({"attack": 9, "defense": 5, "damage": 6})
        a.session.resolve(R.Command(actor=a, action=common("throw_object"), target=b, others=()), rng)
        assert rng.asked[2][:3] == ("damage", "B", "1d6")


# =========================================================================== beat


def ev(**kw):
    base = migrate_action(
        {
            "actor": "A",
            "target": "B",
            "action_name": "jab",
            "object": None,
            "result": "hit",
            "damage": 0,
            "flags": [],
            "target_conditions": [],
            "actor_conditions": [],
            "category": "strike",
            "target_state": {"hp_band": "fresh", "range": {"A": "striking"}},
        }
    )
    base.update(kw)
    return made(**base)


class TestBeat:
    @pytest.mark.parametrize(
        "result,word", [("hit", "it works"), ("crit", "it lands perfectly"), ("miss", "it fails"), ("auto", "done")]
    )
    def test_result_words(self, result, word):
        assert N.beat(ev(result=result)) == f"A tries: jab on B; {word}."

    def test_an_aimed_miss_misses(self):
        assert N.beat(ev(result="miss", aimed=True)) == "A tries: jab on B; it misses."

    def test_aimed_is_set_by_damage(self, pair):
        a, b = pair
        assert (
            a.session.resolve(
                R.Command(actor=a, action=action(name="shove"), target=b, others=()),
                ScriptedDice({"attack": 1, "defense": 10}),
            ).aimed
            is False
        )
        assert (
            a.session.resolve(
                R.Command(actor=a, action=action(name="jab", damage="1d4"), target=b, others=()),
                ScriptedDice({"attack": 1, "defense": 10}),
            ).aimed
            is True
        )

    def test_full_sentence(self):
        s = N.beat(
            ev(
                damage=3,
                object="chair",
                target_conditions=["dazed"],
                actor_conditions=["off_balance"],
                target_state={"hp_band": "hurt", "range": {}},
            )
        )
        assert s == "A tries: jab (chair) on B; it works; 3 damage; B is dazed; A is off balance; B looks hurt."

    @pytest.mark.parametrize(
        "flag,text",
        [
            ("B:down", "B goes down"),
            ("B:dead", "B is dead"),
            ("B:back_up", "B is back in the fight, weakened"),
            ("B:wants_to_yield", "B wants to give up"),
            ("B:submission_locked", "B is caught in a hold they can't escape"),
            ("B drops chair", "B drops chair"),
        ],
    )
    def test_flags(self, flag, text):
        assert N.beat(ev(flags=[flag])) == f"A tries: jab on B; it works; {text}."

    def test_knockdown_flag_silent(self):
        assert N.beat(ev(flags=["knockdown"])) == "A tries: jab on B; it works."

    @pytest.mark.parametrize("band", ["fresh", "down", "dead"])
    def test_no_looks_for_fresh_down_dead(self, band):
        assert "looks" not in N.beat(ev(target_state={"hp_band": band, "range": {}}))

    @pytest.mark.parametrize("cat", ["grapple", "movement"])
    def test_range_sentence(self, cat):
        assert N.beat(ev(category=cat)).endswith("they are within arm's reach.")

    def test_heal(self):
        assert "B recovers 2 HP" in N.beat(ev(healed=2))

    @pytest.mark.parametrize("cond", sorted(R.CONDITIONS))
    def test_every_condition_has_prose(self, cond):
        assert N.beat(ev(target_conditions=[cond])).count(R.BEAT_COND[cond]) == 1


# =========================================================================== output contract


class TestContract:
    def test_event_keys_and_json(self, pair):
        a, b = pair
        e = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=()),
                ScriptedDice({"attack": 9, "defense": 5, "damage": 2}),
            )
        )
        for k in (
            "actor",
            "action",
            "action_name",
            "description",
            "source",
            "category",
            "target",
            "object",
            "result",
            "attack_roll",
            "defense_roll",
            "margin",
            "damage",
            "target_conditions",
            "actor_conditions",
            "flags",
            "nerve_check",
            "actor_state",
            "target_state",
            "beat",
        ):
            assert k in e
        assert e["source"] == "common" and e["action"] == "jab"
        assert e["beat"].endswith(".")
        for s in (e["actor_state"], e["target_state"]):
            assert {"hp_band", "stamina_band"} <= set(s)
        json.dumps(e)

    def test_non_improvised_has_no_object(self, pair):
        a, b = pair
        put(a, holding={"name": "chair", "tags": []})
        out = a.session.resolve(
            R.Command(actor=a, action=common("jab"), target=b, others=()),
            ScriptedDice({"attack": 9, "defense": 5, "damage": 2}),
        )
        assert out.object is None


class TestTargetHasAny:
    def wn(self, a, b, req):
        return R.why_not(
            a.session.state,
            R.Command(actor=a, action=action(range=["striking"], requires=req), target=b, others=(), env=set()),
        )

    def test_or_and_groups(self, pair):
        a, b = pair
        req = {"target_has_any": [["prone", "dazed"], "unconscious"]}
        assert self.wn(a, b, req) == "defender needs one of: prone+dazed / unconscious"
        conds(b)["dazed"] = 1
        assert self.wn(a, b, req) is not None  # dazed alone isn't a full group
        conds(b)["down"] = None  # down counts as prone
        assert self.wn(a, b, req) is None

    def test_single_condition(self, pair):
        a, b = pair
        req = {"target_has_any": ["dazed", "unconscious"]}
        assert self.wn(a, b, req) is not None
        conds(b)["unconscious"] = 2
        assert self.wn(a, b, req) is None
