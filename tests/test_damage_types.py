"""Typed damage (the `damage-types` change): parts, defaults, resistance, immunity, ticks by timer parity, the
conditions that grant a resistance, the words and the AI.

One test per Scenario of the `damage-types` spec, on `ScriptedDice`; "Damage over time under resistance" and the
stacking scenarios' parts are here too. The gear scenarios are in tests/test_equipment.py and tests/test_shipped_data.py,
the editor's in tests/test_editor_records.py.
"""

from __future__ import annotations

import copy
import json

import pytest

from conftest import ScriptedDice, action, clinch, common, put
from fights.engine import events as EV
from fights.engine import expect as X
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import vocab
from fights.engine import ai as AI
from fights.engine.events import Events
from fights.engine.steps.base import mean

HIT = {"attack": 6, "defense": 5}  # a hit, no crit
CRIT = {"attack": 10, "defense": 5}  # beats the defense by the crit margin
STRONG = {"STR": 8, "AGI": 5, "END": 5, "TEC": 5, "WIT": 5, "NRV": 5}  # +2 damage
FLAMING = {"step": "damage", "dice": "1d6", "stat": "STR", "type": "slashing", "also": [{"dice": "1d4", "type": "fire"}]}
KNIFE = {"name": "kitchen knife", "tags": ["light", "sharp", "swingable"], "damage": "1d4"}
PISTOL = {"name": "pistol", "tags": ["ranged"], "damage": "1d4"}
MOLOTOV = {"name": "molotov", "tags": ["light", "throwable"], "damage": "1d4", "inflicts": ["burning"]}


def conds(c) -> dict:
    return R.st(c)["conditions"]


def go(actor, act, target=None, dice=None, **kw):
    cmd = R.Command(actor=actor, action=act, target=target, others=(), **kw)
    assert R.why_not(actor.session.state, cmd) is None, R.why_not(actor.session.state, cmd)
    return actor.session.resolve(cmd, dice or ScriptedDice())


def strike(*on_hit, **kw) -> dict:
    return action(on_hit=list(on_hit), **kw)


def hurt(c, *parts, cause="hit"):
    """The parts dealt straight to `c`: (the HP it cost, the events)."""
    ev = Events()
    return R.hurt(c, list(parts), ScriptedDice(), ev, cause=cause), ev


def end_turn(c, dice=None):
    return c.session.upkeep(c, dice or ScriptedDice())


def only_damage(out) -> EV.Damaged:
    found = out.of(EV.Damaged)
    assert len(found) == 1, found
    return found[0]


def resistant(make_char, *kinds, name="B"):
    return make_char(name, resistant=list(kinds))


def immune(make_char, *names, name="B"):
    return make_char(name, immune=list(names))


def fighting(make_char, target):
    """An attacker at striking range of `target`."""
    a = make_char("A", stats=STRONG)
    a.session.set_range(a, target, "striking")
    return a


class TestDamageTypes:
    def test_the_table(self):
        assert vocab.DAMAGE_TYPES == ("blunt", "slashing", "piercing", "fire", "poison", "bleed", "acid")
        assert vocab.PHYSICAL_DAMAGE == ("blunt", "slashing", "piercing")

    def test_an_unknown_type(self):
        """Scenario "An unknown type": `"type": "sonic"` is rejected, naming the accepted types."""
        errs = S.action_errors(action(on_hit=[{"step": "damage", "dice": "1d6", "type": "sonic"}]))
        assert any("slashing" in e and "poison" in e and "acid" in e for e in errs), errs

    def test_acid_is_a_type(self, make_char):
        """Scenario "Acid is a type": an acid hit validates, and a fighter immune to acid takes nothing (no Damaged)."""
        acid = strike({"step": "damage", "dice": "1d6", "type": "acid"})
        assert not S.action_errors(acid)
        b = immune(make_char, "acid")
        a = fighting(make_char, b)
        out = go(a, acid, b, ScriptedDice({**HIT, "damage": 4}))
        assert not out.has(EV.Damaged)
        assert out.has(EV.DamageResisted, who="B", damage_type="acid", immune=True)



class TestParts:
    def test_a_flaming_sword(self, make_char):
        b = make_char("B")
        a = fighting(make_char, b)
        out = go(a, strike(FLAMING), b, ScriptedDice({**HIT, "damage": [3, 2]}))
        d = only_damage(out)
        assert d.amount == 7 and d.parts == (("slashing", 5), ("fire", 2))

    def test_a_crit_favours_the_first_part(self, make_char):
        b = make_char("B")
        a = fighting(make_char, b)
        out = go(a, strike(FLAMING), b, ScriptedDice({**CRIT, "damage": [3, 2]}))
        assert only_damage(out).parts == (("slashing", 7), ("fire", 2))


class TestEverySource:
    def test_untyped_knife_and_punch(self, pair):
        a, b = pair
        out = go(a, common("jab"), b, ScriptedDice({**HIT, "damage": 2}))
        assert only_damage(out).parts[0][0] == "blunt"
        put(a, holding=copy.deepcopy(KNIFE))
        out = go(a, common("stab"), b, ScriptedDice({**HIT, "damage": 2}))
        assert only_damage(out).parts[0][0] == "slashing"

    def test_a_pistol(self, pair):
        a, b = pair
        put(a, holding=copy.deepcopy(PISTOL))
        out = go(a, common("shoot"), b, ScriptedDice({**HIT, "damage": 2}))
        assert only_damage(out).parts[0][0] == "piercing"

    def test_a_held_objects_type_replaces_the_steps(self, pair):
        a, b = pair
        put(a, holding={**KNIFE, "damage_type": "fire", "damage_also": [{"dice": "1d4", "type": "poison"}]})
        act = strike({"step": "damage", "held": True, "dice": "1d4", "type": "blunt"}, requires={"holding_tag": "light"})
        out = go(a, act, b, ScriptedDice({**HIT, "damage": [2, 1]}))
        assert only_damage(out).parts == (("fire", 2), ("poison", 1))

    def test_the_steps_type_bare_handed(self, pair):
        a, b = pair
        act = strike({"step": "damage", "held": True, "dice": "1d4", "type": "fire"})
        out = go(a, act, b, ScriptedDice({**HIT, "damage": 2}))
        assert only_damage(out).parts == (("fire", 2),)

    def test_a_fire_cell(self, make_char):
        c = make_char("B")
        eff = {"when": "enter", "check": {"stat": "AGI", "dc": 9}, "damage": "1d6", "damage_type": "fire"}
        ev = Events()
        rec = R.apply_effect(c, eff, "a vent", "enter", ScriptedDice({"cell_check": 1, "cell_damage": 3}), ev=ev)
        assert ev.first(EV.Damaged, cause="terrain").parts == (("fire", 3),) and rec.damage == 3

    def test_a_cell_reports_what_got_through(self, make_char):
        c = resistant(make_char, "fire")
        eff = {"when": "enter", "damage": "1d6", "damage_type": "fire", "damage_also": [{"dice": "1d4", "type": "fire"}]}
        rec = R.apply_effect(c, eff, "a vent", "enter", ScriptedDice({"cell_damage": [3, 2]}), ev=Events())
        assert rec.damage == 2 and R.st(c)["hp"] == 18

    def test_an_untyped_cell_and_hold_are_blunt(self, make_char):
        c = make_char("B")
        ev = Events()
        R.apply_effect(c, {"when": "enter", "damage": "1d6"}, "a beam", "enter", ScriptedDice({"cell_damage": 3}), ev=ev)
        assert ev.first(EV.Damaged).parts == (("blunt", 3),)
        assert R.source_parts(c, {"damage": "1d4"}, "hold_damage", ScriptedDice({"hold_damage": 2})) == [("blunt", 2)]

    def test_hold_parts_under_the_holds_roll(self, make_char):
        c = make_char("B")
        hold = {"damage": "1d4", "damage_type": "fire", "damage_also": [{"dice": "1d4", "type": "poison"}]}
        got = R.source_parts(c, hold, "hold_damage", ScriptedDice({"hold_damage": [2, 3]}))
        assert got == [("fire", 2), ("poison", 3)]

    def test_a_price_is_not_damage(self, make_char):
        b = make_char("B")
        a = make_char("A", immune=["blunt"])
        a.session.set_range(a, b, "striking")
        act = strike({"step": "self_damage", "hp": 2})
        go(a, act, b, ScriptedDice(HIT))
        assert R.st(a)["hp"] == 18


class TestDefenses:
    def test_a_condition_is_not_a_resistance(self, make_char):
        with pytest.raises(SystemExit, match="slashing"):
            make_char("X", resistant=["dazed"])

    def test_immune_to_being_pinned(self):
        tpl = copy.deepcopy(R.common_creatures()[0])
        assert R.check_creature(tpl) is None
        err = R.check_creature({**tpl, "immune": ["pinned"]})
        assert err and "pinned" in err

    def test_the_union(self, make_char):
        c = make_char("B", resistant=["fire"], immune=["dazed"])
        assert R.resistant_to(c, "fire") == R.Defense(None)
        put(c, worn=[{"name": "vest", "tags": ["equipment"], "wear": {"slot": "body", "resistant": ["piercing"]}}])
        assert R.resistant_to(c, "piercing") == R.Defense("vest")
        conds(c)["resist_poison"] = 2
        assert R.resistant_to(c, "poison") == R.Defense(None)
        assert R.resistant_to(c, "blunt") is None
        assert R.immune_to(c, "dazed") == R.Defense(None) and R.immune_to(c, "prone") is None

    def test_a_spawned_creature_keeps_them(self):
        tpl = {**copy.deepcopy(R.common_creatures()[0]), "resistant": ["fire"], "immune": ["poison", "dazed"]}
        sheet = R.creature_sheet(tpl, "Thing")
        assert sheet["resistant"] == ["fire"] and sheet["immune"] == ["poison", "dazed"]


class TestImmunityToDamage:
    def test_fire_on_the_fireproof(self, make_char):
        c = immune(make_char, "fire")
        dealt, ev = hurt(c, ("slashing", 5), ("fire", 2))
        d = ev.first(EV.Damaged)
        assert dealt == 5 and d.amount == 5 and d.parts == (("slashing", 5),)
        assert ev.has(EV.DamageResisted, damage_type="fire", prevented=2, immune=True, item=None)

    def test_nothing_gets_through(self, make_char):
        c = immune(make_char, "fire")
        dealt, ev = hurt(c, ("fire", 4))
        assert dealt == 0 and not ev.has(EV.Damaged) and R.st(c)["hp"] == 20


class TestResistanceHalves:
    def test_halved_and_rounded_down(self, make_char):
        c = resistant(make_char, "slashing")
        assert hurt(c, ("slashing", 5))[0] == 2 and R.st(c)["hp"] == 18

    def test_a_scratch_still_scratches(self, make_char):
        c = resistant(make_char, "blunt")
        dealt, ev = hurt(c, ("blunt", 1))
        assert dealt == 1 and R.st(c)["hp"] == 19 and not ev.has(EV.DamageResisted)

    def test_resistance_does_not_stack(self, make_char):
        c = resistant(make_char, "piercing")
        put(c, worn=[{"name": "vest", "tags": ["equipment"], "wear": {"slot": "body", "resistant": ["piercing"]}}])
        assert hurt(c, ("piercing", 8))[0] == 4 and R.st(c)["hp"] == 16

    def test_two_parts_of_one_type(self, make_char):
        c = resistant(make_char, "fire")
        assert hurt(c, ("fire", 1), ("fire", 2))[0] == 1 and R.st(c)["hp"] == 19

    def test_resistant_and_immune(self, make_char):
        c = make_char("B", resistant=["fire"], immune=["fire"])
        assert hurt(c, ("fire", 6))[0] == 0 and R.st(c)["hp"] == 20


class TestSoftGround:
    def test_thrown_onto_a_mattress_while_burning_hot(self, tmp_path, make_char):
        data = {
            "name": "Mat room",
            "rows": ["#####", "#.mm#", "#####"],
            "legend": {
                "#": {"name": "wall", "tags": ["wall"], "blocks": True},
                ".": {"name": "floor", "tags": []},
                "m": {"name": "a mattress", "tags": [], "soft": 2},
            },
        }
        path = tmp_path / "mat.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        grid = R.load_map(str(path))
        a, b = make_char("A", stats=STRONG), make_char("B")
        R.place_scene(a, (1, 1), [a, b], grid)
        R.place_scene(b, (2, 1), [a, b], grid)
        a.session.state = a.session.state.replace(defs=a.session.state.defs.with_grid(grid))
        R.set_fight_map(grid)
        out = go(a, strike(FLAMING, {"step": "condition", "cond": "prone"}), b, ScriptedDice({**HIT, "damage": [3, 2]}))
        assert out.has(EV.Cushioned, who="B")
        assert only_damage(out).parts == (("slashing", 3), ("fire", 2))

    def test_acid_is_not_physical(self, tmp_path, make_char):
        """Scenario "Acid is not physical": shoved onto a soft cell whose `shoved` effect deals 1d4 acid, the acid
        part is not softened."""
        data = {
            "name": "Acid mat",
            "rows": ["#####", "#.mm#", "#####"],
            "legend": {
                "#": {"name": "wall", "tags": ["wall"], "blocks": True},
                ".": {"name": "floor", "tags": []},
                "m": {
                    "name": "a soaked mattress",
                    "tags": [],
                    "soft": 2,
                    "effects": [{"when": "shoved", "damage": "1d4", "damage_type": "acid"}],
                },
            },
        }
        path = tmp_path / "acidmat.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        grid = R.load_map(str(path))
        b = make_char("B")
        scene = b.session.state.replace(defs=b.session.state.defs.with_grid(grid)).thaw()
        c = scene.by_id["B"]
        R.place_scene(c, (2, 1), [c], grid)
        ev = Events()
        eff = grid["cells"][(2, 1)]["effects"][0]
        rec = R.apply_effect(c, eff, "a soaked mattress", "shoved", ScriptedDice({"cell_damage": 3}), ev=ev, grid=grid, cell=(2, 1))
        assert rec.damage == 3 and not rec.cushioned
        assert [d.parts for d in ev.of(EV.Damaged)] == [(("acid", 3),)]

    def test_softened(self):

        assert R.softened([("blunt", 1), ("fire", 2), ("slashing", 4)], 2) == [("fire", 2), ("slashing", 3)]
        assert R.softened([("fire", 2)], 5) == [("fire", 2)]


class TestDice:
    def test_rolling_against_the_immune(self, make_char):
        b = immune(make_char, "fire", "slashing")
        a = fighting(make_char, b)
        out = go(a, strike(FLAMING), b, ScriptedDice({**HIT, "damage": [3, 2]}))  # an unused value would fail the test
        assert not out.has(EV.Damaged)
        assert N.summary(out) and not any(ch.isdigit() for ch in N.summary(out))

    def test_an_area_keeps_each_parts_roll(self, make_char):
        act = {
            "id": "blast",
            "name": "blast",
            "category": "strike",
            "target": "area",
            "area": {"shape": "around", "size": 1},
            "cost": 0,
            "roll": {"attack": "STR", "defense": "AGI"},
            "on_hit": [{"step": "damage", "dice": "1d6", "also": [{"dice": "1d4", "type": "fire"}]}],
            "source": "common",
        }
        a, b, c = make_char("A"), make_char("B"), make_char("C")
        for f, cell in ((a, (1, 1)), (b, (2, 1)), (c, (1, 2))):
            R.place_scene(f, cell, [a, b, c])
        out = a.session.resolve(
            R.Command(actor=a, action=act, target=None, others=None),
            ScriptedDice({"attack": 6, "defense": [5, 5], "damage": [3, 2]}),
        )
        got = [d.parts for d in out.of(EV.Damaged)]
        assert got == [(("blunt", 3), ("fire", 2))] * 2


class TestTicks:
    def test_an_even_timer(self, make_char):
        c = resistant(make_char, "fire")
        conds(c)["burning"] = [4]
        out = end_turn(c)
        assert R.st(c)["hp"] == 19 and conds(c)["burning"] == [3]
        d = out.first(EV.Damaged)
        assert d.parts == (("fire", 1),) and d.cause == "burning"

    def test_an_odd_timer(self, make_char):
        c = resistant(make_char, "fire")
        conds(c)["burning"] = [3]
        out = end_turn(c)
        assert R.st(c)["hp"] == 20 and not out.has(EV.Damaged) and conds(c)["burning"] == [2]

    def test_instances_count_apart(self, make_char):
        c = resistant(make_char, "fire")
        conds(c)["burning"] = [2, 3]
        end_turn(c)
        assert R.st(c)["hp"] == 19

    def test_immunity_gained_after_catching_fire(self, make_char):
        c = make_char("B")
        put(c, worn=[{"name": "suit", "tags": ["equipment"], "wear": {"slot": "body", "immune": ["fire"]}}])
        conds(c)["burning"] = [4]
        out = end_turn(c)
        assert R.st(c)["hp"] == 20 and not out.has(EV.Damaged) and conds(c)["burning"] == [3]

    def test_no_report_for_a_tick(self, make_char):
        c = resistant(make_char, "fire")
        conds(c)["burning"] = [4]
        assert not end_turn(c).has(EV.DamageResisted)

    def test_two_burning_instances_have_a_fire_part(self, make_char):
        c = make_char("B")
        conds(c)["burning"] = [2, 4]
        d = end_turn(c).first(EV.Damaged)
        assert (d.amount, d.cause, d.parts) == (2, "burning", (("fire", 2),)) and conds(c)["burning"] == [1, 3]

    @pytest.mark.parametrize(("cond", "kind"), [("bleeding", "bleed"), ("poisoned", "poison")])
    def test_each_kind_has_its_type(self, make_char, cond, kind):
        c = make_char("B")
        conds(c)[cond] = [5]
        assert end_turn(c).first(EV.Damaged).parts == ((kind, 1),)


class TestImmunityToConditions:
    def test_immune_to_a_daze(self, make_char):
        b = immune(make_char, "dazed")
        a = fighting(make_char, b)
        act = strike({"step": "damage", "dice": "1d6"}, {"step": "condition", "cond": "dazed"})
        out = go(a, act, b, ScriptedDice({**HIT, "damage": 3}))
        assert R.st(b)["hp"] == 17 and "dazed" not in conds(b)
        assert out.first(EV.Resisted, condition="dazed").item is None

    def test_fire_immunity_stops_burning(self, make_char):
        b = immune(make_char, "fire")
        a = fighting(make_char, b)
        put(a, holding=copy.deepcopy(MOLOTOV))
        out = go(a, strike({"step": "damage", "held": True, "dice": "1d4"}, requires={"holding_tag": "light"}), b,
                 ScriptedDice({**HIT, "damage": 2}))
        assert out.has(EV.Resisted, condition="burning")
        assert "burning" not in conds(b)

    def test_no_spread_to_the_fireproof(self, make_char):
        a, b = make_char("A"), immune(make_char, "fire")
        a.session.set_range(a, b, "clinch")
        clinch(a, b)
        conds(a)["burning"] = [3]
        out = end_turn(a)  # an unscripted spread roll would fail the test
        assert "burning" not in conds(b) and not out.has(EV.Checked, check="spread")

    def test_resistance_does_not_stop_the_burn(self, make_char):
        b = resistant(make_char, "fire")
        a = fighting(make_char, b)
        go(a, strike({"step": "condition", "cond": "burning"}), b, ScriptedDice(HIT))
        assert conds(b)["burning"] == [4]

    def test_a_choke_on_the_unchokeable(self, make_char):
        b = immune(make_char, "unconscious")
        a = make_char("A")
        a.session.set_range(a, b, "clinch")
        clinch(a, b)
        choke = action(
            id="choke",
            range=["clinch"],
            on_hit=[{"step": "submission", "lock_at": 1, "pass_out": {"at": 1, "dc": 30}}],
        )
        out = go(a, choke, b, ScriptedDice({**HIT, "pass_out": 1}))
        assert "unconscious" not in conds(b) and out.has(EV.Resisted, condition="unconscious")
        assert not out.has(EV.PassedOut)

    def test_wet_and_fire_immune(self, make_char):
        c = immune(make_char, "fire")
        conds(c)["wet"] = 2
        ev = Events()
        assert R.apply(c, "burning", ev) is False
        assert "wet" in conds(c) and "burning" not in conds(c)
        assert ev.has(EV.Resisted, condition="burning")

    def test_a_consumable_a_cell_and_a_hold(self, make_char):
        """The other sources all go through R.apply()."""
        c = immune(make_char, "poisoned")
        ev = Events()
        got = R.apply_all(c, [("poisoned", None)], ev)
        assert got == [] and "poisoned" not in conds(c)

    def test_a_sleeper_immune_to_prone(self, make_char):
        sheet = make_char("B", immune=["prone"]).sheet
        s = R.preset_status(sheet, {"asleep": True})
        assert s["asleep"] and "prone" not in s["conditions"]


class TestResistConditions:
    def test_a_ward(self, make_char):
        c = make_char("B")
        conds(c)["resist_fire"] = 3
        assert hurt(c, ("fire", 4))[0] == 2 and R.st(c)["hp"] == 18

    def test_it_lapses(self, make_char):
        c = make_char("B")
        conds(c)["resist_fire"] = 1
        end_turn(c)
        assert "resist_fire" not in conds(c)
        assert hurt(c, ("fire", 4))[0] == 4 and R.st(c)["hp"] == 16

    def test_a_new_type_brings_its_condition(self):
        for kind in vocab.DAMAGE_TYPES:
            assert vocab.CONDITIONS[f"resist_{kind}"] == (0, 0, 3)
        names = [c for c in vocab.CONDITIONS if c.startswith("resist_")]
        assert len(names) == len(vocab.DAMAGE_TYPES)

    def test_words_and_prices(self):
        for kind in vocab.DAMAGE_TYPES:
            cond = f"resist_{kind}"
            assert R.BEAT_COND[cond] and N.REMOVED_TEXT[cond] and AI.harm_of(cond) < 0


class TestWords:
    def test_fire_on_the_fireproof_in_words(self, make_char):
        b = make_char("B", immune=["fire"])
        b.sheet["name"] = "Bruno"
        a = fighting(make_char, b)
        out = go(a, strike(FLAMING), b, ScriptedDice({**HIT, "damage": [3, 2]}))
        words = N.TELL[EV.DamageResisted].beat(out.first(EV.DamageResisted), out)
        assert words == "the fire does nothing to Bruno" and words in N.beat(out)
        assert not any(ch.isdigit() for ch in words)

    def test_every_type_has_a_word(self):
        assert set(N.DAMAGE_WORDS) == set(vocab.DAMAGE_TYPES) and all(N.DAMAGE_WORDS.values())

    def test_an_immunity_on_the_sheet_in_words(self, make_char):
        b = make_char("B", immune=["dazed"])
        b.sheet["name"] = "Bruno"
        a = fighting(make_char, b)
        out = go(a, strike({"step": "condition", "cond": "dazed"}), b, ScriptedDice(HIT))
        assert "Bruno cannot be dazed" in N.beat(out)


def expected_damage(a, act, b) -> list:
    """The `Damaged` facts on `b` of `act`'s plain hit (a crit's +2 left out)."""
    case = next(c for c in X.expect_scene(a, act, b, None, [a, b]).cases if c.hit and not c.crit)
    return [e for e in case.events if e.event is EV.Damaged and e.on == "target"]


class TestAI:
    def test_halved_expectation(self, make_char):
        act = strike({"step": "damage", "dice": "1d8", "type": "blunt"})
        b, c = resistant(make_char, "blunt"), make_char("C")
        a = make_char("A")
        a.session.set_range(a, b, "striking")
        a.session.set_range(a, c, "striking")
        assert mean(expected_damage(a, act, c)[0].dist) == pytest.approx(4.5)
        assert mean(expected_damage(a, act, b)[0].dist) == pytest.approx(2.125)

    def test_a_pointless_extra_part(self, make_char):
        act = strike({"step": "damage", "dice": "1d6", "type": "slashing", "also": [{"dice": "1d4", "type": "fire"}]})
        b = immune(make_char, "fire")
        a = make_char("A")
        a.session.set_range(a, b, "striking")
        assert mean(expected_damage(a, act, b)[0].dist) == pytest.approx(3.5)

    def test_both_parts_add_up(self, make_char):
        act = strike({"step": "damage", "dice": "1d6", "type": "slashing", "also": [{"dice": "1d4", "type": "fire"}]})
        b = make_char("B")
        a = make_char("A")
        a.session.set_range(a, b, "striking")
        assert mean(expected_damage(a, act, b)[0].dist) == pytest.approx(6.0)

    def test_no_damage_fact_when_all_is_stopped(self, make_char):
        act = strike({"step": "damage", "dice": "1d6", "type": "fire"})
        b = immune(make_char, "fire")
        a = fighting(make_char, b)
        assert expected_damage(a, act, b) == []

    def test_no_poison_on_the_immune(self, make_char):
        b = immune(make_char, "poison")
        a = fighting(make_char, b)
        dagger = {"name": "poisoned dagger", "tags": ["light", "sharp"], "damage": "1d4", "inflicts": ["poisoned"]}
        put(a, holding=dagger)
        facts = {(e.event, e.what) for e in X.expect_scene(a, common("stab"), b, None, [a, b]).facts()}
        assert (EV.ConditionApplied, "poisoned") not in facts

    def test_damage_over_time_is_priced_by_defense(self, make_char):
        plain, half, none = make_char("P"), resistant(make_char, "fire", name="R"), immune(make_char, "fire", name="I")
        full = AI.cond_trouble("burning", plain)
        assert AI.cond_trouble("burning", half) == pytest.approx(full / 2)
        assert AI.cond_trouble("burning", none) == 0.0
        assert AI.cond_trouble("dazed", none) == AI.harm_of("dazed")
