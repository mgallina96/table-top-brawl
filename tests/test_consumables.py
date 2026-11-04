"""Consumable objects (the `consumable-objects` change): the `use` record, the `use_held` step, the two common actions,
their words, the AI's worth of them and `balance.scenario()` for them.

Scenarios of the objects spec ("Object record", "Using a consumable", "Common consumables and their actions"), of
action-resolution ("A consumable after the heal"), narration-output ("Using an object in words") and fight-ai ("A
consumable is worth what it does").
"""

from __future__ import annotations

import copy

import pytest

from conftest import ScriptedDice, action, common, put, rec, status, use_grid
from test_path import open_map
from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import events as EV
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import steps as ST

PAINKILLERS = {"name": "painkillers", "tags": ["light", "consumable"], "use": {"heal": "2d4"}}
BANDAGE = {"name": "bandage", "tags": ["light", "consumable"], "uses": 2, "use": {"remove": ["bleeding"]}}
FIELD_DRESSING = {
    "name": "field dressing",
    "tags": ["light", "consumable"],
    "use": {"heal": "2d4", "remove": ["bleeding"], "gives": ["slowed"]},
}
MOONSHINE = {
    "name": "moonshine",
    "tags": ["light", "throwable", "breakable", "consumable"],
    "use": {"stamina": 6, "gives": [{"cond": "poisoned", "check": {"stat": "END", "dc": 9}}]},
}
ADRENALINE = {
    "name": "adrenaline shot",
    "tags": ["light", "consumable"],
    "use": {"stamina": 4, "gives": ["hastened"], "hurt": 2},
}
SALTS = {
    "name": "smelling salts",
    "tags": ["light", "consumable"],
    "uses": 2,
    "use": {"remove": ["dazed", "rattled", "unconscious"]},
}
FLASK = {"name": "hip flask", "tags": ["light", "throwable", "consumable"], "uses": 3, "use": {"stamina": 3}}
TEA = {"name": "bitter tea", "tags": ["consumable"], "use": {"stamina": -2, "remove": ["poisoned"]}}


def conds(c):
    return R.st(c)["conditions"]


def hold(c, obj):
    """`c` holds a copy of `obj`."""
    put(c, holding=copy.deepcopy(obj))


def use_self(a, dice=None):
    """`a` uses what they hold on themselves (the common use_item)."""
    cmd = R.Command(actor=a, action=common("use_item"), others=())
    assert R.why_not(a.session.state, cmd) is None
    return a.session.resolve(cmd, dice or ScriptedDice())


def use_on(a, b, dice=None):
    """`a` uses what they hold on `b` (the common use_item_on)."""
    cmd = R.Command(actor=a, action=common("use_item_on"), target=b, others=())
    assert R.why_not(a.session.state, cmd) is None
    return a.session.resolve(cmd, dice or ScriptedDice())


# --------------------------------------------------------------------------- the record


class TestRecord:
    def test_a_bandage(self):
        assert S.check_object(BANDAGE, template=True) is None

    def test_good_and_bad_together(self):
        moon = {
            "name": "moonshine",
            "tags": ["consumable"],
            "use": {"stamina": 6, "gives": [{"cond": "poisoned", "check": {"stat": "END", "dc": 9}}]},
        }
        assert S.check_object(moon, template=True) is None
        assert S.check_object(TEA, template=True) is None

    def test_a_use_without_the_tag(self):
        err = S.check_object({"name": "pills", "tags": ["light"], "use": {"heal": "2d4"}}, template=True)
        assert err == "a use needs the tag consumable"

    def test_the_tag_without_a_use_and_uses_without_a_use(self):
        assert S.check_object({"name": "pills", "tags": ["consumable"]}) == "the tag consumable needs a use"
        assert S.check_object({"name": "pills", "tags": [], "uses": 2}) == "uses needs a use"

    def test_an_empty_use(self):
        empty = S.check_object({"name": "pills", "tags": ["consumable"], "use": {}}, template=True)
        assert empty == "a use needs at least one of heal, stamina, remove, gives, hurt or mend"
        assert S.check_object({"name": "pills", "tags": ["consumable"], "use": {"stamina": 0}}, template=True)

    def test_bad_entries(self):
        bad = {"name": "x", "tags": ["consumable"], "use": {"hurt": {"hp": 2, "check": {"stat": "XX", "dc": 3}}}}
        assert "check.stat" in S.check_object(bad)
        assert "unknown condition" in S.check_object({"name": "x", "tags": ["consumable"], "use": {"gives": ["nope"]}})

    def test_the_lint_shows_it(self):
        errors, _ = B.lint_object({"name": "pills", "tags": ["light"], "use": {"heal": "2d4"}})
        assert errors == ["a use needs the tag consumable"]
        assert B.lint_object(BANDAGE) == ([], [])


# --------------------------------------------------------------------------- the step


class TestUsing:
    def test_painkillers(self, make_char):
        a = make_char("A")
        put(a, hp=6)
        hold(a, PAINKILLERS)
        out = use_self(a, ScriptedDice({"use": 5}))
        assert R.st(a)["hp"] == 11 and R.st(a)["holding"] is None
        assert out.has(EV.Healed, who="A", amount=5)
        assert out.has(EV.ItemUsed, by="A", on="A", item="painkillers", left=0)
        assert not R.st(a.session.fighter("A"))["holding"]
        assert not a.session.state.ground  # gone, not dropped

    def test_a_bandage_with_a_use_left(self, pair):
        a, b = pair
        hold(a, BANDAGE)
        conds(b)["bleeding"] = [3]
        out = use_on(a, b)
        assert "bleeding" not in conds(b)
        assert R.st(a)["holding"]["uses"] == 1 and R.st(a)["holding"]["name"] == "bandage"
        assert out.has(EV.ItemUsed, by="A", on="B", left=1)

    def test_back_on_their_feet(self, pair):
        a, b = pair
        hold(a, PAINKILLERS)
        put(b, hp=0, knockdowns=1)
        conds(b).update(down=None, wounded=None)
        out = use_on(a, b, ScriptedDice({"use": 4}))
        assert R.st(b)["hp"] == 4 and "down" not in conds(b) and "wounded" in conds(b)
        assert out.has(EV.BackUp, who="B")

    def test_a_field_dressing_slows(self, make_char):
        a = make_char("A")
        put(a, hp=10)
        conds(a)["bleeding"] = [3]
        hold(a, FIELD_DRESSING)
        use_self(a, ScriptedDice({"use": 6}))
        assert R.st(a)["hp"] == 16 and "bleeding" not in conds(a) and "slowed" in conds(a)

    def test_moonshine_shrugged_off(self, make_char):
        a = make_char("A", stats={"END": 7})
        put(a, stamina=2)
        hold(a, MOONSHINE)
        out = use_self(a, ScriptedDice({"use_check": 3}))
        assert out.of(EV.ItemUsed)[0].stamina == 6 and "poisoned" not in conds(a)
        assert out.has(EV.Checked, who="A", check="use_check", needed=9, passed=True)

    def test_moonshine_taken_badly(self, make_char):
        a = make_char("A", stats={"END": 2})
        put(a, stamina=2)
        hold(a, MOONSHINE)
        out = use_self(a, ScriptedDice({"use_check": 5}))
        assert out.of(EV.ItemUsed)[0].stamina == 6 and "poisoned" in conds(a)
        assert out.has(EV.Checked, who="A", check="use_check", passed=False)

    def test_an_adrenaline_shot_cant_down_you(self, make_char):
        a = make_char("A")
        put(a, hp=2, stamina=3)
        hold(a, ADRENALINE)
        out = use_self(a)
        s = R.st(a)
        assert s["hp"] == 1 and "hastened" in conds(a) and out.of(EV.ItemUsed)[0].stamina == 4
        assert "down" not in conds(a) and R.can_act(a)
        assert out.has(EV.Damaged, who="A", amount=1, cause="use")

    def test_smelling_salts_clear_your_head(self, make_char):
        a = make_char("A")
        conds(a).update(dazed=2, rattled=2)
        hold(a, SALTS)
        use_self(a)
        assert "dazed" not in conds(a) and "rattled" not in conds(a)
        assert R.st(a)["holding"]["uses"] == 1

    def test_stamina_capped(self, make_char):
        a = make_char("A")
        put(a, stamina=9, max_stamina=10)
        hold(a, FLASK)
        use_self(a)
        assert R.st(a)["stamina"] == 10 and R.st(a)["holding"]["uses"] == 2

    def test_stamina_taken(self, make_char):
        a = make_char("A")
        put(a, stamina=1)
        conds(a)["poisoned"] = [3]
        hold(a, TEA)
        use_self(a)
        assert R.st(a)["stamina"] == 0 and "poisoned" not in conds(a)

    def test_dropped_with_what_is_left(self, pair):
        a, b = pair
        put(a, hp=1)
        hold(a, {**FLASK, "uses": 2})
        a.session.resolve(
            R.Command(actor=b, action=action(damage="1d4"), target=a, others=()),
            ScriptedDice({"attack": 9, "defense": 1, "damage": 3}, otherwise=1),
        )
        assert R.st(a)["hp"] <= 0
        ground = a.session.state.ground
        assert [(o["name"], o.get("uses"), tuple(o["at"])) for o in ground] == [("hip flask", 2, tuple(R.position(a)))]

    def test_nothing_to_use(self, make_char):
        a = make_char("A")
        hold(a, {"name": "brick", "tags": ["throwable", "swingable", "breakable"], "damage": "1d6"})
        bare = {**common("use_item"), "requires": {"self_type": ["humanoid"]}}
        assert R.why_not(a.session.state, R.Command(actor=a, action=bare, others=())) == "nothing to use in hand"

    def test_nothing_on_the_dead(self, pair):
        a, b = pair
        hold(a, PAINKILLERS)
        put(b, hp=-30)
        cmd = R.Command(actor=a, action={**common("use_item_on"), "id": "x"}, target=b, others=())
        out = a.session.resolve(cmd, ScriptedDice())
        assert not out.has(EV.ItemUsed) and R.st(a)["holding"]["name"] == "painkillers"

    def test_the_ground_and_the_sheet_never_change(self, make_char, fight):
        a = make_char("A", starting_status=status(holding=copy.deepcopy(SALTS)))
        sheet = a.session.state.defs.sheets["A"]
        sheet_start = copy.deepcopy(sheet["starting_status"])
        assert sheet_start["holding"]["uses"] == 2 and R.st(a)["holding"]["uses"] == 2
        fight.set_ground([{**copy.deepcopy(SALTS), "at": [5, 5]}])
        before = a.session.state
        held_before = copy.deepcopy(before.fighters["A"]["holding"])
        use_self(a)
        assert before.fighters["A"]["holding"] == held_before  # the old state value is untouched
        assert R.st(a)["holding"]["uses"] == 1
        assert a.session.state.ground[0]["uses"] == 2  # the one on the ground keeps its own
        assert sheet["starting_status"] == sheet_start

    def test_a_consumable_after_the_heal(self, pair):
        a, b = pair
        hold(a, PAINKILLERS)
        put(b, hp=0, knockdowns=1)
        conds(b).update(down=None, wounded=None)
        both = action(
            auto=True, range=["striking", "clinch"], on_hit=[{"step": "use_held"}, {"step": "heal", "dice": "1d4"}]
        )
        both["category"] = "recovery"
        out = a.session.resolve(
            R.Command(actor=a, action=both, target=b, others=()), ScriptedDice({"heal": 2, "use": 3})
        )
        kinds = [(type(e).__name__, getattr(e, "amount", None)) for e in out.events]
        mine = [k for k in kinds if k[0] in ("Healed", "BackUp", "ItemUsed")]
        assert mine == [("Healed", 2), ("BackUp", None), ("Healed", 3), ("ItemUsed", None)]
        assert R.st(b)["hp"] == 5


# --------------------------------------------------------------------------- the common actions and data


class TestCommon:
    def test_waking_a_friend(self, pair, make_char):
        a, b = pair
        hold(a, SALTS)
        put(b, hp=10)
        conds(b)["unconscious"] = 2
        st = a.session.state
        assert R.why_not(st, R.Command(actor=a, action=common("use_item_on"), target=b, others=())) is None
        assert R.why_not(st, R.Command(actor=a, action=common("use_item"), others=())) is None
        dog = make_char("Dog", creature_type="beast")
        a.session.set_range(dog, b, "striking")
        hold(dog, SALTS)
        st = a.session.state
        assert R.why_not(st, R.Command(actor=dog, action=common("use_item_on"), target=b, others=()))
        assert R.why_not(st, R.Command(actor=dog, action=common("use_item"), others=()))

    def test_waking_wakes(self, pair):
        a, b = pair
        hold(a, SALTS)
        conds(b)["unconscious"] = 2
        out = use_on(a, b)
        assert out.has(EV.WokeUp, who="B") and "unconscious" not in conds(b)
        assert "dazed" not in conds(b)  # the salts clear the grogginess waking up brings

    def test_too_far_to_help(self, make_char, fight):
        a, b = make_char("A"), make_char("B")
        put(a, position=[0, 0])
        put(b, position=[3, 0])
        hold(a, BANDAGE)
        why = R.why_not(a.session.state, R.Command(actor=a, action=common("use_item_on"), target=b, others=()))
        assert why is not None and "range" in why

    @pytest.mark.parametrize("aid", ["use_item", "use_item_on"])
    def test_the_scenario_makes_it_legal(self, aid):
        rep = B.analyze(common(aid), n=10)
        assert rep["blocked"] is None
        sc = B.scenario(common(aid), B.baseline(5), B.baseline(5))
        assert R.st(sc["actor"])["holding"]["use"]

    @pytest.mark.parametrize("aid", ["use_item", "use_item_on"])
    def test_the_scenario_without_a_consumable_in_the_pool(self, aid, monkeypatch):
        pool = [o for o in R.common_objects() if "consumable" not in o.get("tags", [])]
        monkeypatch.setattr(R, "common_objects", lambda *_a, **_k: pool)
        assert B.analyze(common(aid), n=10)["blocked"] is None
        sc = B.scenario(common(aid), B.baseline(5), B.baseline(5))
        held = R.st(sc["actor"])["holding"]
        assert held["name"] == "consumable object" and S.check_object(held) is None

    def test_the_fixture_pool_has_them(self):
        names = {o["name"] for o in R.common_objects()}
        assert {"bandage", "painkillers", "smelling salts", "moonshine"} <= names
        for o in R.common_objects():
            assert S.check_object(o, template=True) is None

    def test_the_registry(self):
        assert ST.STEPS["use_held"].SLOT == 16.5
        assert "use_held" in S.STEP_MODELS


# --------------------------------------------------------------------------- words


class TestWords:
    def test_the_last_painkillers(self, make_char):
        a = make_char("Aida")
        put(a, hp=6)
        hold(a, PAINKILLERS)
        out = use_self(a, ScriptedDice({"use": 5}))
        beat = N.beat(out)
        assert "Aida uses the painkillers, the last of it" in beat
        assert not any(ch.isdigit() for ch in beat)
        summary = N.summary(out)
        assert not any(ch.isdigit() for ch in summary) and "turn" not in summary.lower()

    def test_shrugging_it_off(self, make_char):
        b = make_char("Bruno", stats={"END": 7})
        hold(b, MOONSHINE)
        out = use_self(b, ScriptedDice({"use_check": 3}))
        beat, summary = N.beat(out), N.summary(out)
        assert "Bruno uses the moonshine" in beat and "Bruno shrugs off the moonshine" in beat
        assert "Bruno shrugs off the moonshine" in summary
        assert "poison" not in beat and "poison" not in summary
        assert not any(ch.isdigit() for ch in summary)

    def test_bandaging_a_friend(self, make_char):
        a, b = make_char("Aida"), make_char("Bruno")
        a.session.set_range(a, b, "striking")
        hold(a, BANDAGE)
        conds(b)["bleeding"] = [3]
        out = use_on(a, b)
        beat = N.beat(out)
        assert "Aida uses the bandage on Bruno" in beat and "Bruno is no longer bleeding" in beat
        assert "Bruno is no longer bleeding" in N.summary(out)
        assert not any(ch.isdigit() for ch in N.summary(out))

    def test_the_cli_record(self, make_char):
        a = make_char("A")
        hold(a, FLASK)
        ev = rec(use_self(a))
        assert ev["used"] == [
            {"by": "A", "on": "A", "item": "hip flask", "left": 2, "stamina": ev["used"][0]["stamina"]}
        ]

    def test_the_details(self, make_char):
        a = make_char("A")
        hold(a, BANDAGE)
        lines = ST.describe(common("use_item"), a)
        assert any("ends bleeding" in x and "2 uses left" in x for x in lines)
        hold(a, MOONSHINE)
        lines = ST.describe(common("use_item"), a)
        assert any("6 stamina" in x and "poisons, END 9 avoids" in x for x in lines)
        assert ST.describe(common("use_item")) == ["Uses the held object (what it does depends on it)"]


# --------------------------------------------------------------------------- the AI


def far_apart(make_char, tmp_path, *names_stats):
    """Fighters on an open map, far from each other: (name, stats, cell) each."""
    grid = open_map(tmp_path)
    out = []
    for name, stats, cell in names_stats:
        c = make_char(name, stats=stats, side=name if name == "Foe" else "us")
        out.append(c)
    for c, (_, _, cell) in zip(out, names_stats, strict=True):
        R.place_scene(c, cell, [o for o in out if o is not c], grid)
    use_grid(out[0].session, grid)
    return grid, out


def best(me, chars, grid):
    """The AI's move for `me`."""
    return AI.suggest(me, chars, set(), grid=grid)[0]


def worth(me, chars, aid="use_item", target=None):
    """What the action is worth to `me` (the quick score)."""
    return AI.value(common(aid), me, target, None, chars)


class TestAI:
    def test_painkillers_when_hurt(self, make_char, tmp_path):
        grid, (me, foe) = far_apart(make_char, tmp_path, ("A", None, (2, 25)), ("Foe", None, (47, 25)))
        put(me, hp=4)
        hold(me, PAINKILLERS)
        assert best(me, [me, foe], grid)["action"]["id"] == "use_item"

    def test_painkillers_at_full_health(self, make_char, tmp_path):
        grid, (me, foe) = far_apart(make_char, tmp_path, ("A", None, (2, 25)), ("Foe", None, (47, 25)))
        hold(me, PAINKILLERS)
        assert worth(me, [me, foe]) <= 0
        assert best(me, [me, foe], grid)["action"]["id"] != "use_item"

    def test_moonshine_for_the_sturdy(self, make_char, tmp_path):
        grid, (sturdy, frail, foe) = far_apart(
            make_char, tmp_path, ("S", {"END": 8}, (2, 20)), ("F", {"END": 1}, (2, 30)), ("Foe", None, (47, 25))
        )
        for c in (sturdy, frail):
            put(c, stamina=1, max_stamina=10)
            hold(c, MOONSHINE)
        chars = [sturdy, frail, foe]
        assert best(sturdy, chars, grid)["action"]["id"] == "use_item"
        assert worth(frail, chars) < worth(sturdy, chars)

    def test_not_for_the_enemy(self, pair):
        me, foe = pair
        hold(me, SALTS)
        put(foe, hp=10)
        conds(foe)["unconscious"] = 2
        pick = AI.suggest(me, [me, foe], set())[0]
        assert not (pick["action"]["id"] == "use_item_on" and R.fid(pick["target"]) == "B")
        assert worth(me, [me, foe], "use_item_on", foe) < 0
