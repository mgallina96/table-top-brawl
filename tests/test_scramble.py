"""Getting up in a clinch: `get_up` only works when nobody is clinched with you; `scramble_up` (vs_clinchers)
must win a full contest against every clinching opponent who can act. One of them winning keeps you down,
which is what gives `pin` its window.

Synthetic fighters (every stat 5). Scramble attack: d10 + AGI|STR 5 - 1 (prone); each clincher's defense:
d10 + STR|TEC 5: one `attack` roll per clincher, and each clincher's `defense` (`"defense:C"` for C's).
"""

from __future__ import annotations

import asyncio
import json

import pytest
from textual.widgets import OptionList

from fights.engine import resolve as R
from conftest import ScriptedDice, common, rec, put
from fight_harness import settled, start


@pytest.fixture(autouse=True)
def _own_pool(tmp_path, monkeypatch):
    pass


@pytest.fixture
def floored(make_char):
    """B is on the ground in a clinch with A and C; D stands apart."""
    a, b, c, d = (make_char(n) for n in "ABCD")
    a.session.set_range(a, b, "clinch")
    c.session.set_range(c, b, "clinch")
    R.st(b)["conditions"]["prone"] = None
    return a, b, c, d


def wn(aid, c, scene):
    return R.why_not(c.session.state, R.Command(actor=c, action=common(aid), others=scene, env=set()))


class TestLegality:
    def test_get_up_needs_nobody_in_the_clinch(self, floored):
        a, b, c, d = floored
        assert wn("get_up", b, floored) == "actor is in a clinch"
        assert wn("scramble_up", b, floored) is None
        a.session.set_range(a, b, "striking")
        c.session.set_range(c, b, "apart")
        assert wn("get_up", b, floored) is None
        assert wn("scramble_up", b, floored) == "actor is not in a clinch"

    def test_scramble_needs_to_be_down_and_not_pinned(self, floored):
        a, b, c, d = floored
        a.session.set_range(a, d, "clinch")
        assert wn("scramble_up", d, floored) == "actor is not prone"
        put(b, pinned_by="A")
        assert wn("scramble_up", b, floored) == "actor is pinned"


class TestContest:
    def test_beating_everyone_gets_you_up(self, floored):
        a, b, c, d = floored
        rng = ScriptedDice({"attack": [7, 7], "defense:A": 5, "defense:C": 5})
        ev = rec(b.session.resolve(R.Command(actor=b, action=common("scramble_up"), others=floored), rng))
        assert ev["result"] == "hit"
        assert [k["vs"] for k in ev["contests"]] == ["A", "C"]
        assert all(k["margin"] == 1 for k in ev["contests"])
        assert "prone" not in R.st(b)["conditions"]
        assert R.band_between(a, b) == R.band_between(c, b) == "clinch"  # up, but still wrapped up
        assert R.st(b)["stamina"] == 8  # full 10 (the +1 at turn start is capped), minus the cost of 2

    def test_one_holder_is_enough_to_keep_you_down(self, floored):
        a, b, c, d = floored
        rng = ScriptedDice({"attack": [7, 6], "defense:A": 5, "defense:C": 5})
        ev = rec(b.session.resolve(R.Command(actor=b, action=common("scramble_up"), others=floored), rng))
        assert ev["result"] == "miss" and ev["kept_down_by"] == ["C"]
        assert "prone" in R.st(b)["conditions"]
        assert "B is kept down by C" in ev["flags"] and "it fails" in ev["beat"]

    def test_everyone_is_rolled_against(self, floored):
        a, b, c, d = floored
        ev = rec(
            b.session.resolve(
                R.Command(actor=b, action=common("scramble_up"), others=floored),
                ScriptedDice({"attack": [6, 6], "defense:A": 5, "defense:C": 5}),
            )
        )
        assert ev["kept_down_by"] == ["A", "C"]

    def test_holders_who_cant_act_dont_count(self, floored):
        a, b, c, d = floored
        R.st(c)["conditions"]["unconscious"] = 2
        rng = ScriptedDice({"attack": 7, "defense": 5})  # only A rolls
        ev = rec(b.session.resolve(R.Command(actor=b, action=common("scramble_up"), others=floored), rng))
        assert [k["vs"] for k in ev["contests"]] == ["A"]
        R.st(b)["conditions"]["prone"] = None
        R.st(a)["hp"] = 0
        R.st(a)["conditions"]["down"] = None
        rng = ScriptedDice()  # nobody left to hold them: up for free
        ev = rec(b.session.resolve(R.Command(actor=b, action=common("scramble_up"), others=floored), rng))
        assert ev["result"] == "hit" and ev["contests"] == [] and "prone" not in R.st(b)["conditions"]

    def test_conditions_count(self, floored):
        a, b, c, d = floored
        c.session.set_range(c, b, "apart")
        R.st(a)["conditions"]["off_balance"] = 1  # -2 defense
        ev = rec(
            b.session.resolve(
                R.Command(actor=b, action=common("scramble_up"), others=floored),
                ScriptedDice({"attack": 6, "defense": 5}),
            )
        )
        assert ev["contests"][0]["defense_roll"] == 8 and ev["result"] == "hit"

    def test_the_pin_window(self, floored):
        """Kept down in the clinch: the holder pins on their turn."""
        a, b, c, d = floored
        c.session.set_range(c, b, "apart")
        b.session.resolve(
            R.Command(actor=b, action=common("scramble_up"), others=floored), ScriptedDice({"attack": 6, "defense": 5})
        )
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("pin"), target=b, others=floored),
                ScriptedDice({"attack": 6, "defense": 5}),
            )
        )
        assert "pinned" in ev["target_conditions"] and R.pinned_by(b) == "A"


class TestCLI:
    def test_needs_every_clinchers_sheet(self, capsys, floored):
        a, b, c, d = floored
        for x in floored:
            x.session.save()
        assert R.main(["act", b["_path"], "scramble_up", "--with", a["_path"]]) == 1
        out = json.loads(capsys.readouterr().out)
        assert out["error"] == "more sheets needed" and "C" in out["reason"]
        assert (
            R.main(["act", b["_path"], "scramble_up", "--with", a["_path"], "--with", c["_path"], "--seed", "1"]) == 0
        )
        ev = json.loads(capsys.readouterr().out)
        assert [k["vs"] for k in ev["contests"]] == ["A", "C"]


class TestTUI:
    def test_contests_are_logged(self, make_char):
        a, b = make_char("A", initiative=0), make_char("B", initiative=9)
        a.session.set_range(a, b, "clinch")
        R.st(b)["conditions"]["prone"] = None
        for x in (a, b):
            x.session.save()

        from test_fight import RecordingApp

        app = RecordingApp([a, b], "", None)
        app.dice = ScriptedDice({"initiative:A": 1, "initiative:B": 1})

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                assert app.actor["name"] == "B"
                ol = app.query_one("#actions", OptionList)
                ol.highlighted = ol.get_option_index("scramble_up")
                await settled(pilot)
                assert "Contest against every clinching opponent" in str(app.query_one("#detail").render())
                app.dice = ScriptedDice({"attack": 6, "defense": 5})
                app.action_act()
                await settled(pilot)
                assert (
                    "   vs A: attack 10 (d10 6 + AGI 5 - 1 prone) vs defense 10 (d10 5 + STR 5) -> keeps them down"
                    in app.logged
                )
                assert not any(line.startswith("   attack None") for line in app.logged)

        asyncio.run(go())
