"""The parts of every roll: Roll and mod_parts() in resolve.py, the `*_parts` / `parts` fields of the outcome
record, and fight.py's fmt_parts() / fmt_roll() / fmt_initiative() that print them in the log.

Synthetic fighters (every stat 5) with ScriptedDice: the attack, defense, damage and nerve rolls are scripted by
name, so every part below is known in advance.
"""

from __future__ import annotations

from fights.present.fight import text as PF_TEXT
from fights import fight as F
from fights.engine import resolve as R
from fights.engine.vocab import CONDITIONS
from conftest import ScriptedDice, action, common, rec


def conds(c):
    return R.st(c)["conditions"]


def total(parts):
    return sum(v for _, v in parts)


# =========================================================================== the builder


class TestRoll:
    def test_terms_in_order_and_zeros_left_out(self, make_char):
        a = make_char("A", stats={"STR": 4, "AGI": 6, "END": 5, "TEC": 0, "WIT": 5, "NRV": 5})
        r = R.Roll().die(3).stat(a, "STR|AGI").add("to hit", 0).add("charge", 1).stat(a, "TEC").add("cornered", -2)
        assert r.parts == [["d10", 3], ["AGI", 6], ["charge", 1], ["cornered", -2]]
        assert r.total == 8 == total(r.parts)

    def test_the_die_always_shows(self):
        assert R.Roll().die(1).parts == [["d10", 1]]

    def test_a_tie_names_the_first_listed(self, make_char):
        a = make_char("A")
        assert R.stat_name(a, "WIT|NRV") == "WIT" and R.stat_name(a, "NRV|WIT") == "NRV"


class TestModParts:
    def test_sums_to_mods(self, make_char):
        a = make_char("A")
        for x in ("dazed", "rattled", "cornered", "prone", "bolstered", "guarding"):
            conds(a)[x] = None
        R.st(a)["knockdowns"] = 2
        R.st(a)["stamina"] = 0
        atk, dfn = R.mods(a)
        assert total(R.mod_parts(a, "attack")) == atk
        assert total(R.mod_parts(a, "defense")) == dfn

    def test_names_each_term(self, make_char):
        a = make_char("A")
        for x in ("dazed", "cornered", "guarding"):
            conds(a)[x] = None
        R.st(a)["knockdowns"] = 2
        R.st(a)["stamina"] = 0
        assert R.mod_parts(a, "attack") == [
            ["dazed", CONDITIONS["dazed"][0]],
            ["knocked down x2", -2],
            ["out of stamina", -2],
        ]
        # cornered counts only against an AGI defense (resolve() adds it there); guarding is 0: left out
        assert R.mod_parts(a, "defense") == [
            ["dazed", CONDITIONS["dazed"][1]],
            ["knocked down x2", -2],
            ["out of stamina", -2],
        ]

    def test_winded_and_out_of_stamina_are_two_terms(self, pair):
        """The winded condition (-1) and the -2 at 0 stamina read apart, in the record and in the log."""
        a, b = pair
        conds(a)["winded"] = 2
        R.st(a)["stamina"] = 0
        assert R.mod_parts(a, "attack") == [["winded", -1], ["out of stamina", -2]]
        assert R.mod_parts(a, "defense") == [["out of stamina", -2]]  # winded doesn't touch defense
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=JAB, target=b, others=()),
                ScriptedDice({"attack": 9, "defense": 2, "damage": 3}),
            )
        )
        assert ev["attack_parts"] == [["d10", 9], ["AGI", 5], ["winded", -1], ["out of stamina", -2]]
        assert ev["attack_roll"] == 11
        assert PF_TEXT.fmt_roll(ev["attack_roll"], ev["attack_parts"]) == "11 (d10 9 + AGI 5 - 1 winded - 2 out of stamina)"

    def test_a_fresh_fighter_has_none(self, make_char):
        assert R.mod_parts(make_char("A"), "attack") == [] == R.mod_parts(make_char("B"), "defense")


# =========================================================================== the record


JAB = action(id="jab", name="jab", attack="AGI", defense="AGI", damage="1d4", range=["striking"])


class TestActionParts:
    def test_a_dazed_jab(self, pair):
        a, b = pair
        conds(a)["dazed"] = 2
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=JAB, target=b, others=()),
                ScriptedDice({"attack": 5, "defense": 2, "damage": 3}),
            )
        )
        assert ev["attack_parts"] == [["d10", 5], ["AGI", 5], ["dazed", -2]] and ev["attack_roll"] == 8
        assert ev["defense_parts"] == [["d10", 2], ["AGI", 5]] and ev["defense_roll"] == 7
        assert ev["margin"] == 1 and ev["result"] == "hit"

    def test_a_rattled_jab(self, pair):
        """The spec's jab: AGI against AGI, rattled (-1 to attack), dice 5 and 2, a 3 on the damage die."""
        a, b = pair
        conds(a)["rattled"] = 2
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=JAB, target=b, others=()),
                ScriptedDice({"attack": 5, "defense": 2, "damage": 3}),
            )
        )
        assert ev["attack_parts"] == [["d10", 5], ["AGI", 5], ["rattled", -1]] and ev["attack_roll"] == 9
        assert ev["defense_parts"] == [["d10", 2], ["AGI", 5]] and ev["defense_roll"] == 7
        assert ev["margin"] == 2 and ev["damage"] == 3
        line = (
            f"attack {PF_TEXT.fmt_roll(ev['attack_roll'], ev['attack_parts'])} "
            f"vs defense {PF_TEXT.fmt_roll(ev['defense_roll'], ev['defense_parts'])}"
        )
        assert line == "attack 9 (d10 5 + AGI 5 - 1 rattled) vs defense 7 (d10 2 + AGI 5)"

    def test_the_higher_stat_counts(self, make_char):
        a = make_char("A", stats={"STR": 4, "AGI": 6, "END": 5, "TEC": 5, "WIT": 5, "NRV": 5})
        b = make_char("B")
        R.set_range_scene(a, b, "striking")
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(attack="STR|AGI"), target=b, others=()),
                ScriptedDice({"attack": 5, "defense": 5}),
            )
        )
        assert ev["attack_parts"] == [["d10", 5], ["AGI", 6]] and ev["attack_roll"] == 11

    def test_to_hit(self, pair):
        a, b = pair
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=()),
                ScriptedDice({"attack": 9, "defense": 5, "damage": 3}),
            )
        )
        assert ev["attack_parts"] == [["d10", 9], ["TEC", 5], ["to hit", 1]] and ev["attack_roll"] == 15

    def test_a_stance_absorbs(self, pair):
        a, b = pair
        conds(b)["guarding"] = None
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(damage="1d4"), target=b, others=()),
                ScriptedDice({"attack": 9, "defense": 1, "damage": 2}),
            )
        )
        assert ev["defense_parts"][-1] == ["guarding", 3]
        assert ev["defense_roll"] == total(ev["defense_parts"]) == 9

    def test_cornered_on_an_agi_defense(self, pair):
        a, b = pair
        conds(b)["cornered"] = None
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(), target=b, others=()), ScriptedDice({"attack": 5, "defense": 5})
            )
        )
        assert ev["defense_parts"] == [["d10", 5], ["AGI", 5], ["cornered", -2]] and ev["defense_roll"] == 8

    def test_an_auto_action_has_no_parts(self, pair):
        a, b = pair
        ev = rec(a.session.resolve(R.Command(actor=a, action=action(auto=True), target=b, others=()), ScriptedDice()))
        assert ev["attack_parts"] is None and ev["defense_parts"] is None

    def test_a_flanked_miss(self, make_char):
        a, d, f = make_char("A"), make_char("D"), make_char("F")
        R.place_scene(a, (2, 3), [])
        R.place_scene(d, (3, 3), [a])
        R.place_scene(f, (4, 3), [a, d])  # opposite the attacker
        jab = action(range=["striking"], damage="1d4")
        a.session.set_sides({"A": "us", "F": "us", "D": "them"})
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=jab, target=d, others=[a, d, f]), ScriptedDice({"attack": 1, "defense": 9})
            )
        )
        assert ev["result"] == "miss" and ev["flanked_by"] == "F"
        assert ev["attack_parts"] == [["d10", 1], ["STR", 5], ["flanked by F", 1]]
        line = f"attack {PF_TEXT.fmt_roll(ev['attack_roll'], ev['attack_parts'])}"
        assert line == "attack 7 (d10 1 + STR 5 + 1 flanked by F)"


class TestCheckParts:
    def test_a_rattled_nerve_check(self, pair):
        a, b = pair
        R.st(b)["hp"] = 7
        conds(b)["rattled"] = 2
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=action(damage="1d4"), target=b, others=()),
                ScriptedDice({"attack": 9, "defense": 5, "damage": 1, "nerve": 3}),
            )
        )
        assert ev["nerve_check"] == {
            "roll": 6,
            "needed": 7,
            "passed": False,
            "parts": [["d10", 3], ["NRV", 5], ["rattled", -2]],
        }

    def test_a_scramble_contest(self, make_char):
        a, b = make_char("A"), make_char("B")
        a.session.set_range(a, b, "clinch")
        conds(b)["prone"] = None
        ev = rec(
            b.session.resolve(
                R.Command(actor=b, action=common("scramble_up"), others=[a, b]),
                ScriptedDice({"attack": 6, "defense": 5}),
            )
        )
        (k,) = ev["contests"]
        assert k["attack_parts"] == [["d10", 6], ["AGI", 5], ["prone", -1]] and k["attack_roll"] == 10
        assert k["defense_parts"] == [["d10", 5], ["STR", 5]] and k["defense_roll"] == 10


# =========================================================================== the log


class TestLogFormat:
    def test_fmt_parts(self):
        assert PF_TEXT.fmt_parts([["d10", 5], ["AGI", 5], ["dazed", -2]]) == "d10 5 + AGI 5 - 2 dazed"
        assert PF_TEXT.fmt_parts([["d10", 2], ["AGI", 5], ["guarding", 3]]) == "d10 2 + AGI 5 + 3 guarding"
        assert PF_TEXT.fmt_parts([["d10", 3], ["NRV", 5], ["rattled", -2]]) == "d10 3 + NRV 5 - 2 rattled"

    def test_fmt_roll(self):
        assert PF_TEXT.fmt_roll(8, [["d10", 5], ["AGI", 5], ["dazed", -2]]) == "8 (d10 5 + AGI 5 - 2 dazed)"
        assert PF_TEXT.fmt_roll(8, None) == "8"  # a record from before the parts

    def test_fmt_initiative(self):
        assert PF_TEXT.fmt_initiative(4, (10, 6, 0.5)) == "10 (d10 4 + 6)"
        assert PF_TEXT.fmt_initiative(4, (4, 0, 0.5)) == "4 (d10 4)"
        assert PF_TEXT.fmt_initiative(4, (3, -1, 0.5)) == "3 (d10 4 - 1)"
