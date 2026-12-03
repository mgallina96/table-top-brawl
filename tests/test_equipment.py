"""Worn equipment (the `worn-equipment` change): the `wear` record, worn gear in the status, stats, resistance by type, roll mods,
immunity and resistance, putting gear on and taking it off, death, the fight state, the words and the AI.

Scenarios of the equipment spec, of fight-state ("A version-6 fight resumed"), narration-output ("The mask in
words") and fight-ai ("Not poisoning the masked", "Armour lowers the expected damage", "Gearing
up"). The objects spec's "The common pieces" is in tests/test_shipped_data.py (it reads the shipped pool); the screens'
scenarios are in tests/test_fight.py and tests/test_editor_records.py.
"""

from __future__ import annotations

import ast
import copy
import dataclasses
import json
from pathlib import Path

import pytest

from conftest import ScriptedDice, common, put, rec, state_of, status, use_grid
from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import campaign as CP
from fights.engine import events as EV
from fights.engine import expect as X
from fights.engine import narration as N
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine.steps.base import mean

HIT = {"attack": 6, "defense": 5}  # a hit, no crit (jab margin 2, stab 3)
HAY = {"attack": 9, "defense": 3}  # a haymaker by 4: a daze, no crit
LOFT = paths.DATA / "maps" / "two_level_loft.json"
WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}


def gear(name: str, slot: str, weight: int = 1, **wear) -> dict:
    """A piece of equipment of the change's common pool that the fixtures don't carry."""
    return {"name": name, "tags": ["light", "equipment"], "weight": weight, "wear": {"slot": slot, **wear}}


VEST = dict(gear("kevlar vest", "body", 5, stats={"AGI": -1}, resistant=["piercing"]), tags=["equipment"])
KNUCKLES = gear("brass knuckles", "hands", mods={"attack": {"strike": 1}})
GLOVES = gear("work gloves", "hands", mods={"attack": {"grapple": 1}})
BOOTS = dict(
    gear("steel-toe boots", "feet", 3, resist=[{"cond": "slowed", "check": {"stat": "STR", "dc": 7}}]),
    tags=["equipment"],
)
CHARM = gear("lucky charm", "accessory", stats={"NRV": 1})
BANDAGE = {"name": "bandage", "tags": ["light", "consumable"], "uses": 2, "use": {"remove": ["bleeding"]}}


def obj(name: str) -> dict:
    """A copy of the fixtures' common object called `name`."""
    return copy.deepcopy(next(o for o in R.common_objects() if o["name"] == name))


def items(names) -> list[dict]:
    return [obj(n) if isinstance(n, str) else copy.deepcopy(n) for n in names]


def names(objs) -> list[str]:
    return [o["name"] for o in objs]


def act(c, aid, *, target=None, dice=None, **kw):
    """`c` uses the common action `aid` (legal: asserted), through the session."""
    cmd = R.Command(actor=c, action=common(aid), target=target, others=(), **kw)
    assert R.why_not(c.session.state, cmd) is None, R.why_not(c.session.state, cmd)
    return c.session.resolve(cmd, dice or ScriptedDice())


def refused(c, aid, *, target=None, **kw) -> str | None:
    return R.why_not(c.session.state, R.Command(actor=c, action=common(aid), target=target, others=(), **kw))


def parts(roll: EV.RollTotal) -> list[list]:
    return [list(p) for p in roll.parts]


# --------------------------------------------------------------------------- the record


class TestTheRecord:
    def test_a_helmet(self):
        helmet = {
            "name": "motorcycle helmet",
            "tags": ["light", "equipment"],
            "weight": 2,
            "wear": {
                "slot": "head",
                "mods": {"defense": {"strike": 1}},
                "resist": [{"cond": "dazed", "check": {"stat": "END", "dc": 8}}],
            },
        }
        assert S.check_object(helmet) is None

    def test_gear_without_the_tag(self):
        assert S.check_object({"name": "x", "tags": ["light"], "wear": {"slot": "head", "immune": ["fire"]}}) == (
            "a wear needs the tag equipment"
        )

    def test_the_tag_without_gear(self):
        assert S.check_object({"name": "x", "tags": ["equipment"]}) == "the tag equipment needs a wear"

    def test_immune_to_being_down(self):
        err = S.check_object({"name": "x", "tags": ["equipment"], "wear": {"slot": "head", "immune": ["down"]}})
        assert err and "down is a condition gear can't stop" in err

    def test_worn_and_used_never(self):
        o = {
            "name": "x",
            "tags": ["equipment", "consumable"],
            "use": {"stamina": 1},
            "wear": {"slot": "head", "immune": ["fire"]},
        }
        assert "not both" in S.check_object(o)

    def test_soak_is_gone(self):
        err = S.check_object({"name": "x", "tags": ["equipment"], "wear": {"slot": "head", "soak": {"blunt": 2}}})
        assert err and "soak" in err

    def test_at_least_one_effect_and_the_ranges(self):
        assert "at least one" in S.check_object({"name": "x", "tags": ["equipment"], "wear": {"slot": "head"}})
        assert S.check_object({"name": "x", "tags": ["equipment"], "wear": {"slot": "head", "stats": {"AGI": 0}}})
        assert S.check_object({"name": "x", "tags": ["equipment"], "wear": {"slot": "head", "resistant": ["sonic"]}})
        assert S.check_object({"name": "x", "tags": ["equipment"], "wear": {"slot": "hat", "immune": ["fire"]}})
        ok = {"slot": "hands", "mods": {"attack": {"shot": 1, "all": -1}, "defense": {"strike": 2}}}
        assert S.check_object({"name": "x", "tags": ["equipment"], "wear": ok}) is None


class TestWornGear:
    def test_dressed_for_the_fight(self, make_char):
        a = make_char("A", starting_status=status(worn=items(["leather jacket", "motorcycle helmet"])))
        assert names(R.worn_of(a)) == ["leather jacket", "motorcycle helmet"]
        assert R.pack_load(a) == 5

    def test_an_old_sheet_wears_nothing(self, make_char):
        a = make_char("A")
        assert "worn" not in R.st(a) and R.worn_of(a) == []

    def test_the_jacket_weighs_too(self, make_char):
        """inventory, "The jacket weighs too": the worn gear counts in the load a stow is checked against."""
        a = make_char("A", stats={"STR": 4})
        put(
            a,
            worn=items(["leather jacket"]),
            pack=[{"name": "big bag", "tags": [], "weight": 6}],
            holding=obj("kitchen knife"),
        )
        assert refused(a, "stow") == "no room for kitchen knife (2): pack 9/10"

    def test_two_helmets(self):
        c = B.fighter(B.baseline())
        c["starting_status"]["worn"] = items(["motorcycle helmet", "gas mask"])
        errors, _ = B.lint_sheet(c)
        assert any("two pieces for the head" in e for e in errors), errors

    def test_three_accessories_and_a_brick(self):
        c = B.fighter(B.baseline())
        c["starting_status"]["worn"] = [copy.deepcopy(CHARM) for _ in range(3)] + [obj("brick")]
        errors, _ = B.lint_sheet(c)
        assert any("3 accessories" in e for e in errors) and any("brick isn't equipment" in e for e in errors)

    def test_over_capacity_with_the_pack(self):
        c = B.fighter(B.baseline())
        c["stats"]["STR"] = 1
        c["starting_status"]["worn"] = [copy.deepcopy(VEST)]
        errors, _ = B.lint_sheet(c)
        assert any("load 5 of 4" in e for e in errors), errors


# --------------------------------------------------------------------------- effects in the rules


class TestStats:
    def test_a_heavy_vest(self, pair):
        a, b = pair
        put(a, worn=[copy.deepcopy(VEST)])
        out = b.session.resolve(
            R.Command(actor=b, action=common("jab"), target=a, others=()), ScriptedDice({"attack": 1, "defense": 9})
        )
        assert ["AGI", 4] in parts(out.first(EV.Attacked).defense)
        assert R.base_stats(a)["AGI"] == 5 and a["stats"]["AGI"] == 4

    def test_a_lucky_charm_and_the_nerve(self, pair):
        a, b = pair
        put(a, worn=[copy.deepcopy(CHARM)], hp=7)
        a.sheet["stats"]["NRV"] = 4
        out = b.session.resolve(
            R.Command(actor=b, action=common("jab"), target=a, others=()),
            ScriptedDice({"attack": 9, "defense": 2, "damage": 3, "nerve": 6}),
        )
        nerve = out.first(EV.Checked, check="nerve")
        assert ["NRV", 5] in parts(nerve.roll)

    def test_clamped_and_capacity(self, make_char):
        a = make_char("A", stats={"STR": 1})
        put(a, worn=[gear("weights", "accessory", stats={"STR": -3})])
        assert a["stats"]["STR"] == 0 and R.capacity(a) == 2

    def test_nothing_worn_is_the_sheets_own_dict(self, make_char):
        a = make_char("A")
        assert a["stats"] is a.sheet["stats"]


class TestResistantGear:
    def test_a_jacket_against_a_knife(self, pair):
        a, b = pair
        put(a, holding=obj("kitchen knife"))
        put(b, worn=items(["leather jacket"]))
        out = act(a, "stab", target=b, dice=ScriptedDice({**HIT, "damage": 4}))
        assert R.st(b)["hp"] == 20 - 4 and not out.has(EV.DamageResisted)  # it takes a point off the roll, not the hurt

    def test_a_vest_against_a_pistol(self, pair):
        a, b = pair
        put(a, holding={"name": "pistol", "tags": ["ranged"], "damage": "1d8"})
        put(b, worn=[copy.deepcopy(VEST)])
        out = act(a, "shoot", target=b, dice=ScriptedDice({**HIT, "damage": 8}))
        assert R.st(b)["hp"] == 20 - 4
        assert out.has(EV.DamageResisted, who="B", item="kevlar vest", prevented=4, damage_type="piercing", immune=False)

    def test_the_jacket_is_a_defense_term(self, pair):
        a, b = pair
        put(b, worn=items(["leather jacket"]))
        out = act(a, "jab", target=b, dice=ScriptedDice({"attack": 1, "defense": 9}))
        assert ["leather jacket", 1] in parts(out.first(EV.Attacked).defense)

    def test_still_bleeding(self, make_char):
        b = make_char("B")
        put(b, worn=[copy.deepcopy(VEST)], conditions={"bleeding": [3]})
        act(b, "wait")
        assert R.st(b)["hp"] == 19

    def test_boots_do_nothing_for_the_landing(self, pair):
        a, b = pair
        g = R.load_map(str(LOFT))
        R.place_scene(a, R.to_cell([2, 2, 1], g), [], g)
        R.place_scene(b, R.to_cell([3, 2, 1], g), [a], g)
        use_grid(a.session, g)
        put(b, worn=[copy.deepcopy(BOOTS)])
        out = a.session.resolve(
            R.Command(actor=a, action=common("shove"), target=b, others=None),
            ScriptedDice({"attack": 6, "defense": 5, "fall_check": 9, "fall_damage": 5}),
        )
        assert out.has(EV.Fell, who="B", damage=5)
        assert R.st(b)["hp"] == 20 - 5 and out.has(EV.Damaged, who="B", cause="fall", parts=(("blunt", 5),))


class TestRollParts:
    def test_brass_knuckles(self, pair):
        a, b = pair
        put(a, worn=[copy.deepcopy(KNUCKLES)])
        out = act(a, "jab", target=b, dice=ScriptedDice({"attack": 1, "defense": 9}))
        assert ["brass knuckles", 1] in parts(out.first(EV.Attacked).attack)
        out = act(a, "grab", target=b, dice=ScriptedDice({"attack": 1, "defense": 9}))
        assert not any(p[0] == "brass knuckles" for p in parts(out.first(EV.Attacked).attack))

    def test_gloves_for_the_grab(self, pair):
        a, b = pair
        put(a, worn=[copy.deepcopy(GLOVES)])
        out = act(a, "grab", target=b, dice=ScriptedDice({"attack": 1, "defense": 9}))
        assert ["work gloves", 1] in parts(out.first(EV.Attacked).attack)

    def test_a_defense_term_and_the_odds(self, pair):
        a, b = pair
        put(b, worn=[gear("riot shield", "accessory", mods={"defense": {"all": 2}})])
        before = R.opposed(a.session.state, R.Command(actor=a, action=common("jab"), target=b, others=()))
        out = act(a, "jab", target=b, dice=ScriptedDice({"attack": 1, "defense": 9}))
        assert ["riot shield", 2] in parts(out.first(EV.Attacked).defense)
        put(b, worn=[])
        after = R.opposed(a.session.state, R.Command(actor=a, action=common("jab"), target=b, others=()))
        assert before.dfn == after.dfn + 2


class TestImmuneAndResistant:
    def test_a_gas_mask_in_the_smoke(self, pair):
        a, b = pair
        put(a, holding=obj("poisoned dagger"))
        put(b, worn=items(["gas mask"]))
        out = act(a, "stab", target=b, dice=ScriptedDice({**HIT, "damage": 2}))
        assert "poisoned" not in R.st(b)["conditions"]
        assert out.has(EV.Resisted, who="B", condition="poisoned", item="gas mask", check=None)

    def test_a_helmet_against_the_daze(self, pair):
        a, b = pair
        b.sheet["stats"]["END"] = 4
        put(b, worn=items(["motorcycle helmet"]))
        out = act(a, "haymaker", target=b, dice=ScriptedDice({**HAY, "damage": 3, "gear_check": 5}))
        assert "dazed" not in R.st(b)["conditions"]
        assert out.has(EV.Checked, who="B", check="gear_check", passed=True)
        assert out.has(EV.Resisted, who="B", condition="dazed", check="gear_check")
        put(a, stamina=10)
        out = act(a, "haymaker", target=b, dice=ScriptedDice({**HAY, "damage": 3, "gear_check": 2}))
        assert "dazed" in R.st(b)["conditions"]
        assert out.has(EV.Checked, who="B", check="gear_check", passed=False) and not out.has(EV.Resisted)

    def test_gas_on_the_cell(self, make_char, tmp_path):
        gas = {"name": "the gas", "tags": [], "effects": [{"when": "stay", "conditions": ["poisoned"]}]}
        path = tmp_path / "room.json"
        path.write_text(
            json.dumps({"name": "Room", "rows": ["#####", "#.g.#", "#####"], "legend": {"#": WALL, "g": gas}})
        )
        g = R.load_map(str(path))
        b = make_char("B")
        R.place_scene(b, (1, 1), [], g)
        use_grid(b.session, g)
        put(b, worn=items(["gas mask"]))
        out = b.session.resolve(R.Command(actor=b, action=common("wait"), others=[b], to=(2, 1)), ScriptedDice())
        assert "poisoned" not in R.st(b)["conditions"] and out.has(EV.Resisted, condition="poisoned")

    def test_without_the_mask(self, pair):
        a, b = pair
        put(a, holding=obj("poisoned dagger"))
        act(a, "stab", target=b, dice=ScriptedDice({**HIT, "damage": 2}))
        assert "poisoned" in R.st(b)["conditions"]

    def test_every_rule_passes_its_dice_to_apply(self):
        """The rule modules call apply() and apply_all() with `dice=`, so a resistance is always rolled."""

        def gives(f: ast.expr) -> bool:  # apply(...) / apply_all(...) in resolve.py, R.apply(...) in the steps
            if isinstance(f, ast.Name):
                return f.id in ("apply", "apply_all")
            return (
                isinstance(f, ast.Attribute) and f.attr in ("apply", "apply_all") and getattr(f.value, "id", "") == "R"
            )

        engine = paths.ROOT / "src" / "fights" / "engine"
        missing, seen = [], 0
        for path in [engine / "resolve.py", *sorted((engine / "steps").glob("*.py"))]:
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and gives(node.func):
                    seen += 1
                    if not any(k.arg == "dice" for k in node.keywords):
                        missing.append(f"{Path(path).name}:{node.lineno}")
        assert seen >= 10 and not missing, missing


# --------------------------------------------------------------------------- putting it on and off, death


class TestWearAndTakeOff:
    def test_helmet_on(self, make_char):
        a = make_char("A")
        put(a, pack=items(["motorcycle helmet"]), stamina=6)
        out = act(a, "wear", item=0)
        assert names(R.worn_of(a)) == ["motorcycle helmet"] and R.pack_of(a) == []
        assert R.st(a)["stamina"] == 6 + 1 - 2
        assert out.has(EV.ItemWorn, who="A", item="motorcycle helmet")

    def test_slot_taken(self, make_char):
        a = make_char("A")
        put(a, worn=items(["gas mask"]), pack=items(["motorcycle helmet"]))
        assert refused(a, "wear", item=0) == "take off the gas mask first"

    def test_a_brick_isnt_worn(self, make_char):
        a = make_char("A")
        put(a, pack=items(["brick", "motorcycle helmet"]))
        assert refused(a, "wear", item=0) == "a brick isn't worn"

    def test_take_off_and_the_load(self, make_char):
        a = make_char("A")
        put(a, worn=items(["gas mask", "leather jacket"]))
        load = R.pack_load(a)
        out = act(a, "take_off", item=1)
        assert names(R.worn_of(a)) == ["gas mask"] and names(R.pack_of(a)) == ["leather jacket"]
        assert R.pack_load(a) == load and out.has(EV.ItemTakenOff, who="A", item="leather jacket")
        assert refused(a, "take_off", item=3) == "not wearing that"

    def test_not_in_a_clinch(self, pair):
        from conftest import clinch

        a, b = pair
        put(a, pack=items(["motorcycle helmet"]))
        clinch(a, b)
        assert refused(a, "wear", item=0)

    def test_disarmed_but_dressed(self, pair):
        a, b = pair
        put(a, worn=[copy.deepcopy(KNUCKLES)], holding=obj("baseball bat"))
        b.session.resolve(
            R.Command(actor=b, action=common("disarm"), target=a, others=()), ScriptedDice(HIT, otherwise=1, spare=True)
        )
        assert R.st(a)["holding"] is None and "baseball bat" in names(b.session.state.ground)
        assert names(R.worn_of(a)) == ["brass knuckles"]

    def test_down_keeps_it(self, pair):
        a, b = pair
        put(a, worn=items(["leather jacket"]), hp=1)
        act(b, "haymaker", target=a, dice=ScriptedDice({**HAY, "damage": 3}, otherwise=1, spare=True))
        assert R.st(a)["hp"] <= 0 and not R.dead(a) and names(R.worn_of(a)) == ["leather jacket"]

    def test_killed_in_a_jacket(self, pair):
        a, b = pair
        R.place_scene(b, (6, 6), [a])
        R.place_scene(a, (4, 4), [b])
        R.place_scene(b, (5, 4), [a])
        put(a, worn=items(["leather jacket"]), pack=[copy.deepcopy(BANDAGE)], hp=1, max_hp=4)
        out = b.session.resolve(
            R.Command(actor=b, action=common("haymaker"), target=a, others=()),
            ScriptedDice({**HAY, "damage": 8}, otherwise=1, spare=True),
        )
        assert R.dead(a) and R.worn_of(a) == [] and R.pack_of(a) == []
        ground = b.session.state.ground
        assert names(ground) == ["bandage", "leather jacket"] and all(tuple(o["at"]) == (4, 4) for o in ground)
        assert out.has(EV.PackDropped, who="A", items=("bandage", "leather jacket"))

    def test_the_scenario_builder_arranges_both(self):
        for aid in ("wear", "take_off"):
            a = common(aid)
            sc = B.scenario(a, B.fighter(B.baseline(name="A", fid="A")), B.fighter(B.baseline(name="B", fid="B")))
            assert R.why_not(sc["state"], B.scenario_command(a, sc)) is None, aid


# --------------------------------------------------------------------------- the fight state and campaigns


class TestFightState:
    def test_a_version_6_fight_resumed(self, tmp_path):
        folder = tmp_path / "old"
        folder.mkdir()
        marco = B.fighter(B.baseline(name="Marco", fid="marco"))
        path = tmp_path / "marco.json"
        sheet = {k: v for k, v in marco.items() if not k.startswith("_")}
        path.write_text(json.dumps(sheet), encoding="utf-8")
        s = dict(copy.deepcopy(sheet["starting_status"]), hp=6, pack=[copy.deepcopy(BANDAGE)])
        s.pop("worn", None)
        record = {"version": 6, "fighters": {"marco": s}, "present": ["marco"], "ground": []}
        (folder / R.STATE).write_text(json.dumps(record), encoding="utf-8")
        session = R.open_fight(folder, sheets=[str(path)])
        st = session.state.fighters["marco"]
        assert st["pack"] == [BANDAGE] and st["worn"] == []
        session.set_env(["wall"])
        assert state_of(folder)["version"] == 7

    def test_worn_gear_is_carried_into_the_next_step(self):
        end = dict(status(hp=4), worn=items(["gas mask"]), pack=[copy.deepcopy(BANDAGE)])
        assert CP.carry(end)["worn"] == items(["gas mask"]) and CP.carry(end)["pack"] == [BANDAGE]


# --------------------------------------------------------------------------- words


class TestWords:
    def test_a_vest_in_words(self, pair):
        a, b = pair
        b.sheet["name"] = "Bruno"
        put(a, holding={"name": "pistol", "tags": ["ranged"], "damage": "1d4"})
        put(b, worn=[copy.deepcopy(VEST)])
        out = act(a, "shoot", target=b, dice=ScriptedDice({**HIT, "damage": 4}))
        word = N.DAMAGE_WORDS["piercing"]
        assert f"Bruno takes only part of the {word}" in N.beat(out)
        words = N.TELL[EV.DamageResisted].beat(out.first(EV.DamageResisted), out)
        assert words == f"Bruno takes only part of the {word}" and not any(ch.isdigit() for ch in words)
        quiet = dataclasses.replace(out, events=tuple(e for e in out.events if not isinstance(e, EV.DamageResisted)))
        assert N.summary(out) == N.summary(quiet)  # no notice
        assert rec(out)["damage_resisted"] == [
            {"who": "B", "type": "piercing", "prevented": 2, "immune": False, "item": "kevlar vest"}
        ]

    def test_no_soaked_event(self):
        assert not hasattr(EV, "Soaked")

    def test_the_mask_in_words(self, pair):
        a, b = pair
        b.sheet["name"] = "Bruno"
        put(a, holding=obj("poisoned dagger"))
        put(b, worn=items(["gas mask"]))
        out = act(a, "stab", target=b, dice=ScriptedDice({**HIT, "damage": 2}))
        assert "the gas mask keeps Bruno from being poisoned" in N.beat(out)

    def test_shrugging_off_and_putting_on(self, pair):
        a, b = pair
        b.sheet["name"] = "Bruno"
        put(b, worn=items(["motorcycle helmet"]))
        out = act(a, "haymaker", target=b, dice=ScriptedDice({**HAY, "damage": 3, "gear_check": 9}))
        assert "Bruno shrugs off the daze" in N.beat(out)
        put(a, pack=items(["gas mask"]))
        a.sheet["name"] = "Aida"
        out = act(a, "wear", item=0)
        assert "Aida puts on the gas mask" in N.beat(out)
        out = act(a, "take_off", item=0)
        assert "Aida takes off the gas mask" in N.beat(out)


# --------------------------------------------------------------------------- the AI


def damage_facts(exp) -> list:
    """The `Damaged` facts on the target of a plain hit (a crit's +2 left out)."""
    case = next(c for c in exp.cases if c.hit and not c.crit)
    return [e for e in case.events if e.event is EV.Damaged and e.on == "target"]


class TestAI:
    def test_not_poisoning_the_masked(self, pair):
        a, b = pair
        put(a, holding=obj("poisoned dagger"))
        put(b, worn=items(["gas mask"]))
        facts = {(e.event, e.what) for e in X.expect_scene(a, common("stab"), b, None, [a, b]).facts()}
        assert (EV.ConditionApplied, "poisoned") not in facts
        put(b, worn=[])
        facts = {(e.event, e.what) for e in X.expect_scene(a, common("stab"), b, None, [a, b]).facts()}
        assert (EV.ConditionApplied, "poisoned") in facts

    def test_armour_lowers_the_expected_damage(self, pair):
        a, b = pair
        put(a, holding={"name": "pistol", "tags": ["ranged"], "damage": "1d4"})
        bare = damage_facts(X.expect_scene(a, common("shoot"), b, None, [a, b]))
        put(b, worn=[copy.deepcopy(VEST)])
        dressed = damage_facts(X.expect_scene(a, common("shoot"), b, None, [a, b]))
        assert mean(dressed[0].dist) == pytest.approx(sum(max(1, v // 2) * p for v, p in bare[0].dist))
        assert min(v for v, _ in dressed[0].dist) >= 1

    def test_gearing_up(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.place_scene(a, (1, 1), [a, b])
        R.place_scene(b, (8, 8), [a, b])
        put(a, pack=items(["motorcycle helmet"]))
        got = AI.suggest(a, [a, b], set(), deep=False)
        best = got[0]
        assert best["action"]["id"] == "wear" and best["object"]["name"] == "motorcycle helmet", AI.explain(best)

    def test_not_with_a_foe_in_reach(self, pair):
        a, b = pair
        put(a, pack=items(["motorcycle helmet"]))
        assert not [r for r in AI.suggest(a, [a, b], set(), deep=False) if r["action"]["id"] == "wear"]

    def test_taking_off_is_worth_nothing(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.place_scene(a, (1, 1), [a, b])
        R.place_scene(b, (8, 8), [a, b])
        put(a, worn=items(["motorcycle helmet"]))
        offs = [r for r in AI.suggest(a, [a, b], set(), deep=False) if r["action"]["id"] == "take_off"]
        assert all(r["score"] <= 0 for r in offs)

    def test_gear_worth(self, make_char):
        a = make_char("A")
        assert AI.gear_worth(a, obj("leather jacket")) == pytest.approx(AI.GEAR_MOD)
        assert AI.gear_worth(a, VEST) == pytest.approx(AI.GEAR_RESISTANT - AI.GEAR_STAT)
        assert AI.gear_worth(a, gear("asbestos coat", "body", immune=["fire"])) == pytest.approx(AI.GEAR_TYPE_IMMUNE)
        assert AI.gear_worth(a, obj("gas mask")) == pytest.approx(
            AI.GEAR_IMMUNE * (AI.HARM["poisoned"] + AI.HARM["blinded"]) - AI.GEAR_STAT
        )
