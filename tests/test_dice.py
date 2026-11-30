"""The dice (src/fights/engine/dice.py): seeded draws identical to a random.Random, rolls asked for by name, and the
tests' scripts (values, lists, always(), qualified keys, otherwise=, ties=, leftovers)."""

from __future__ import annotations

import random

import pytest

from conftest import Dice, ScriptedDice, always, common, rec, tweak
from fights.engine import dice as D
from fights.engine import resolve as R


@pytest.fixture
def jab_pair(make_char):
    """A and B (every stat 5) at striking range, B with 20 HP."""
    a, b = make_char("A"), make_char("B")
    R.set_range_scene(a, b, "striking")
    return a, b


# --------------------------------------------------------------------------- Dice


class TestSeededDice:
    def test_a_roll_draws_what_random_draws(self):
        d, r = Dice(7), random.Random(7)
        assert d.roll("attack", None) == r.randint(1, 10)
        assert d.roll("damage", None, "2d6") == r.randint(1, 6) + r.randint(1, 6)
        assert d.roll("fall_damage", None, "d6") == r.randint(1, 6)
        assert d.tiebreak("initiative", None) == r.random()
        assert d.draws == 5

    def test_the_random_module_when_unseeded(self):
        random.seed(11)
        want = random.randint(1, 10)
        random.seed(11)
        assert Dice().roll("nerve", None) == want

    def test_a_source_with_randint_and_random(self):
        class Top:
            def randint(self, a, b):
                return b

            def random(self):
                return 0.25

        d = Dice(Top())
        assert d.roll("damage", None, "3d4") == 12
        assert d.tiebreak("initiative", None) == 0.25

    def test_a_misspelt_roll_is_refused(self):
        with pytest.raises(ValueError, match="nerv"):
            Dice(1).roll("nerv", None)
        with pytest.raises(ValueError, match="initiativ"):
            Dice(1).tiebreak("initiativ", None)

    def test_the_eighteen_names(self):
        assert set(D.ROLLS) == {
            "attack",
            "defense",
            "damage",
            "heal",
            "nerve",
            "pass_out",
            "yield",
            "hold_damage",
            "resist",
            "cell_check",
            "cell_damage",
            "fall_check",
            "fall_damage",
            "jump_distance",
            "jump_precision",
            "jump_scatter",
            "area_precision",
            "area_scatter",
            "initiative",
            "spread",
            "use",
            "use_check",
            "gear_check",
            "mend_check",
            "encounter",
            "encounter_pick",
            "camp_cell",
            "lock_check",
            "roam",
            "roam_spawn",
            "haggle",
        }

    def test_recording(self, jab_pair):
        a, b = jab_pair
        d = Dice(1, record=True)
        d.roll("defense", b)
        assert d.asked == [D.Asked("defense", "B", "1d10", d.asked[0].value)]
        assert Dice(1).asked is None

    def test_a_damage_roll_is_one_roll(self, jab_pair):
        """A hit with damage 2d6 on Dice(7, record=True): the damage equals two randint(1, 6) after the two d10s,
        recorded once, as `damage` for the defender with spec 2d6."""
        a, b = jab_pair
        hit = tweak(tweak(common("jab"), "damage", dice="2d6"), roll={"to_hit": 20})
        d = Dice(7, record=True)
        ev = rec(a.session.resolve(R.Command(actor=a, action=hit, target=b, others=[a, b]), d))
        r = random.Random(7)
        r.randint(1, 10), r.randint(1, 10)
        want = r.randint(1, 6) + r.randint(1, 6)
        damage = [x for x in d.asked if x.name == "damage"]
        assert damage == [D.Asked("damage", "B", "2d6", want)]
        assert d.names()[:3] == ["attack", "defense", "damage"]
        assert ev["damage"] >= want

    def test_the_same_seed_the_same_jab(self, jab_pair, make_char):
        """A seeded jab on Dice(seed) plays exactly as on the generator's own draws, in the old order."""
        a, b = jab_pair
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("jab"), target=b, others=[a, b]), Dice(3)))
        r = random.Random(3)
        assert ev["attack_parts"][0][1] == r.randint(1, 10)
        assert ev["defense_parts"][0][1] == r.randint(1, 10)


# --------------------------------------------------------------------------- Scripted


class TestScripted:
    def test_a_jab_that_hits_for_3(self, jab_pair):
        a, b = jab_pair
        d = ScriptedDice({"attack": 6, "defense": 5, "damage": 3})
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("jab"), target=b, others=[a, b]), d))
        assert (ev["attack_roll"], ev["defense_roll"]) == (12, 10)
        assert ev["result"] == "hit" and ev["damage"] == 3
        assert d.exhausted()

    def test_a_list_is_used_in_order(self):
        d = ScriptedDice({"nerve": [3, 8]})
        assert [d.roll("nerve", None), d.roll("nerve", None)] == [3, 8]
        assert d.exhausted()

    def test_always_never_runs_out(self):
        d = ScriptedDice({"attack": always(10)})
        assert [d.roll("attack", None) for _ in range(5)] == [10] * 5
        assert d.exhausted()

    def test_a_qualified_key_comes_first(self):
        b, c = {"name": "B"}, {"name": "C"}
        d = ScriptedDice({"defense": 4, "defense:C": 9})
        assert d.roll("defense", c) == 9
        assert d.roll("defense", b) == 4
        assert d.exhausted()

    def test_a_qualified_key_by_id(self):
        d = ScriptedDice({"nerve:abc": 2})
        assert d.roll("nerve", {"name": "B", "_id": "abc"}) == 2

    def test_two_defenders_told_apart(self, make_char, fight):
        """B, prone and clinched with A and C, scrambles: B beats A (11 vs 10), C keeps B down (11 vs 11),
        whichever clincher comes first."""
        for order in ("AC", "CA"):
            fight.set_ground([])
            a, b, c = (make_char(n) for n in "ABC")
            a.session.set_range(a, b, "clinch")
            c.session.set_range(c, b, "clinch")
            R.st(b)["conditions"]["prone"] = None
            scene = [b, *(a if n == "A" else c for n in order)]
            d = ScriptedDice({"attack": [7, 7], "defense:C": 6, "defense:A": 5})
            ev = rec(b.session.resolve(R.Command(actor=b, action=common("scramble_up"), others=scene), d))
            by = {k["vs"]: (k["attack_roll"], k["defense_roll"]) for k in ev["contests"]}
            assert by == {"A": (11, 10), "C": (11, 11)}
            assert ev["kept_down_by"] == ["C"]

    def test_a_total_outside_the_spec(self):
        d = ScriptedDice({"damage": 13}, spare=True)  # refused on its roll: nothing is used
        with pytest.raises(AssertionError, match="outside 2d6"):
            d.roll("damage", None, "2d6")
        assert ScriptedDice({"damage": 12}).roll("damage", None, "2d6") == 12
        with pytest.raises(AssertionError, match="outside"):
            ScriptedDice({"attack": 0}, spare=True).roll("attack", None)

    def test_a_typo_fails_at_once(self):
        with pytest.raises(ValueError, match="atack"):
            ScriptedDice({"atack": 6})
        with pytest.raises(ValueError, match="nerv"):
            ScriptedDice({"nerv:B": 6})
        with pytest.raises(ValueError, match="initiativ"):
            ScriptedDice(ties={"initiativ:A": 0.1})

    def test_a_die_nobody_scripted(self, make_char):
        """A jab leaves B at or below 30% of max HP: the nerve d10 nobody scripted fails the test, naming it."""
        a, b = make_char("A"), make_char("B", current={"hp": 7})
        R.set_range_scene(a, b, "striking")
        d = ScriptedDice({"attack": 6, "defense": 5, "damage": 4})
        with pytest.raises(D.UnscriptedRoll) as e:
            a.session.resolve(R.Command(actor=a, action=common("jab"), target=b, others=[a, b]), d)
        assert "nerve for B (1d10)" in str(e.value)
        assert str(e.value).endswith("scripted: attack, defense, damage")

    def test_the_unscripted_message_lists_what_is_left(self):
        d = ScriptedDice({"attack": 6, "defense": 5}, spare=True)
        with pytest.raises(D.UnscriptedRoll, match=r"unscripted roll: nerve for B \(1d10\); scripted: attack, defense"):
            d.roll("nerve", {"name": "B"})

    def test_otherwise_a_dice(self):
        d = ScriptedDice({"initiative:A": 9, "initiative:B": 3}, otherwise=Dice(1))
        r = random.Random(1)
        assert d.roll("initiative", {"name": "A"}) == 9
        assert d.roll("initiative", {"name": "B"}) == 3
        assert d.roll("attack", {"name": "A"}) == r.randint(1, 10)
        assert d.roll("damage", {"name": "B"}, "2d4") == r.randint(1, 4) + r.randint(1, 4)

    def test_otherwise_a_face_clamped(self):
        d = ScriptedDice({}, otherwise=8)
        assert d.roll("attack", None) == 8
        assert d.roll("damage", None, "2d4") == 8  # each die clamped to 4
        assert ScriptedDice({}, otherwise=1).roll("fall_damage", None, "3d6") == 3

    def test_ties(self):
        assert ScriptedDice().tiebreak("initiative", None) == 0.5
        assert ScriptedDice(ties=0.1).tiebreak("initiative", None) == 0.1
        d = ScriptedDice(ties=[0.9, 0.2])
        assert [d.tiebreak("initiative", None) for _ in range(3)] == [0.9, 0.2, 0.5]
        d = ScriptedDice(ties={"initiative:B": 0.7})
        assert d.tiebreak("initiative", {"name": "A"}) == 0.5
        assert d.tiebreak("initiative", {"name": "B"}) == 0.7

    def test_asked_and_names(self):
        d = ScriptedDice({"attack": 6, "defense": 5})
        d.roll("attack", {"name": "A"})
        d.roll("defense", {"name": "B"})
        assert d.asked == [D.Asked("attack", "A", "1d10", 6), D.Asked("defense", "B", "1d10", 5)]
        assert d.names() == ["attack", "defense"]
        assert "damage" not in d.names()

    def test_reordering_draws_breaks_nothing(self):
        """A nerve d10 before a fall's AGI d10 or after: each script value lands on its own roll."""
        c = {"name": "B"}
        for order in (("nerve", "fall_check"), ("fall_check", "nerve")):
            d = ScriptedDice({"nerve": 2, "fall_check": 9})
            got = {name: d.roll(name, c) for name in order}
            assert got == {"nerve": 2, "fall_check": 9}


# --------------------------------------------------------------------------- leftovers


class TestLeftovers:
    def test_a_die_scripted_and_never_rolled(self, jab_pair):
        a, b = jab_pair
        d = ScriptedDice({"attack": 2, "defense": 9, "damage": 3})
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("jab"), target=b, others=[a, b]), d))
        assert ev["result"] == "miss"
        with pytest.raises(D.LeftoverRolls, match="never rolled: damage 3"):
            D.check_leftovers([d])
        d.spare = True  # what the teardown check would have failed on: this test checks it itself

    def test_the_teardown_check_sees_every_script(self):
        d = ScriptedDice({"nerve": [2, 4]})
        assert d in D.Scripted.live
        d.roll("nerve", None)
        assert d.leftovers() == ["nerve 4"]
        d.roll("nerve", None)

    def test_always_otherwise_and_spare_never_count(self):
        D.check_leftovers(
            [
                ScriptedDice({"attack": always(10)}),
                ScriptedDice({}, otherwise=Dice(1)),
                ScriptedDice({}, otherwise=1),
                ScriptedDice({"defense:C": 6, "nerve": 2}, spare=True),
            ]
        )

    def test_the_message_names_each_value(self):
        with pytest.raises(D.LeftoverRolls, match="never rolled: defense:C 6, nerve 2"):
            D.check_leftovers([ScriptedDice({"defense:C": 6, "nerve": 2})])
        for s in D.Scripted.live:
            s.spare = True
