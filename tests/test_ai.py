"""ai.py: sides, help-or-hurt scoring, lethality, rescue, and the suggestion the fight screen shows.

Synthetic fighters (every stat 5) from conftest; nothing is resolved, only scored.
"""

from __future__ import annotations

import json

import pytest

import ai as AI
import resolve as R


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
        R.set_range(x, y, "striking")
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
                assert r["score"] <= 0.3, AI.explain(r)
        assert best(a, [a, b, c])[1] in ("C", None)

    def test_free_for_all_by_default(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range(a, b, "striking")
        assert best(a, [a, b])[1] == "B"


class TestHelpOrHurt:
    def test_helps_a_downed_ally_up(self, three):
        a, b, c = three
        down(b)
        R.set_range(a, c, "apart")  # the enemy is out of reach: helping is the move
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
            R.set_range(x, y, "striking")
        down(b)
        assert best(a, [a, b, c])[1] == "C"  # goes for the one still standing
        stomp = [r for r in AI.suggest(a, [a, b, c], set()) if r["target"] is b and r["action"]["id"] == "stomp"]
        assert stomp and any("lethality down" in lab for lab, _ in stomp[0]["parts"])

    def test_dead_keeps_going(self, make_char):
        a, b = make_char("A", lethality="dead"), make_char("B")
        R.set_range(a, b, "striking")
        down(b)
        action, target = best(a, [a, b])
        assert target == "B" and action != "help"

    def test_override_and_unconscious(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range(a, b, "striking")
        R.st(b)["conditions"]["unconscious"] = 2
        assert best(a, [a, b])[1] == "B"  # down: an unconscious enemy can still be beaten down
        assert best(a, [a, b], lethal={"A": "unconscious"})[1] is None  # done: waits or tends to itself
        assert AI.lethality_of(a) == "down" and AI.lethality_of(a, {"A": "dead"}) == "dead"

    def test_finishing_respects_the_goal(self, make_char):
        a, b = make_char("A"), make_char("B")
        R.set_range(a, b, "striking")
        R.st(b)["hp"] = 1
        parts = AI.suggest(a, [a, b], set())[0]["parts"]
        assert any(lab == "can finish them" for lab, _ in parts)


def test_rescue(make_char):
    """An ally pinned by an enemy: pulling the holder off is the move."""
    a, b, c = make_char("A", side="bar"), make_char("B", side="bar"), make_char("C")
    R.set_range(b, c, "clinch")
    R.set_range(a, c, "clinch")
    R.set_range(a, b, "striking")
    R.st(b)["conditions"]["pinned"] = None
    R.st(b)["pinned_by"] = "C"
    action, target = best(a, [a, b, c])
    assert (action, target) == ("pull_off", "C")


def test_suggest_explains_itself(three):
    a, b, c = three
    ranked = AI.suggest(a, [a, b, c], set())
    for r in ranked:
        assert sum(x for _, x in r["parts"]) == pytest.approx(r["score"])
    assert [r["score"] for r in ranked] == sorted((r["score"] for r in ranked), reverse=True)
    line = AI.explain(ranked[0])
    assert line.startswith(ranked[0]["action"]["name"]) and "(" in line
    for r in ranked:  # every suggestion is legal
        assert R.why_not(r["action"], a, r["target"], set(), r["object"], [a, b, c], r["compel_target"]) is None


class TestFields:
    def test_load_validates(self, make_char, tmp_path):
        c = {k: v for k, v in make_char("A").items() if k != "_path"}
        for bad in ({"side": ""}, {"lethality": "maim"}):
            path = tmp_path / "x.json"
            path.write_text(json.dumps(dict(c, **bad)), encoding="utf-8")
            with pytest.raises(SystemExit):
                R.load(str(path))

    def test_creatures_pass_them_on(self, tmp_path, monkeypatch):
        import copy

        tpl = dict(copy.deepcopy(R.creature_template("wolf")), side="forest", lethality="dead")
        assert R.check_creature(tpl) is None and "lethality" in R.check_creature(dict(tpl, lethality="x"))
        monkeypatch.setattr(R, "creature_template", lambda cid: tpl)
        (w,) = R.spawn_creature("wolf", tmp_path)
        assert AI.side_of(w) == "forest" and AI.lethality_of(w) == "dead"
