"""Compulsion: a `compel` action makes the defender use a category (or listed actions) on their next turns,
optionally against a given target, with a fallback when they can't comply, a per-turn resist check and an
optional break on damage. Once applied it lives on the victim's sheet, independent of the compeller.

Synthetic fighters (every stat 5): with ScriptedDice an `attack` X against a `defense` Y has margin X - Y. A
compel hit rolls nothing more; the `resist` d10 is rolled at the end of the victim's own turn.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from textual.widgets import OptionList

from fights.engine import resolve as R
from conftest import ScriptedDice, action, common, initiative, saved_status
from tui import settled, start

HIT = {"attack": 6, "defense": 5}
MISS = {"attack": 1, "defense": 10}
HOLDS = 1  # a resist d10 that fails (1 + NRV 5 < 20)
UNSHAKEABLE = {"stat": "NRV", "dc": 20}


def compel_action(**spec):
    return action(
        id="goad",
        name="goad",
        category="dirty",
        range=["apart", "striking", "clinch"],
        attack="WIT",
        defense="NRV",
        compel={"category": "strike", "resist": UNSHAKEABLE, **spec},
    )


def comp(c):
    return R.compulsion(c)


@pytest.fixture(autouse=True)
def _own_pool(tmp_path, monkeypatch):
    """An empty ground for each test."""
    monkeypatch.setattr(R, "POOL", [])


@pytest.fixture
def trio(make_char):
    """A, B and C all at striking range of each other."""
    a, b, c = make_char("A"), make_char("B"), make_char("C")
    for x, y in ((a, b), (a, c), (b, c)):
        R.set_range(x, y, "striking")
    return a, b, c


def legal(c, aid, t, scene, env=()):
    a = next(x for x in R.all_actions(c) if x["id"] == aid)
    return R.why_not(a, c, t if a.get("target", "opponent") != "self" else None, set(env), None, scene)


# =========================================================================== landing it


class TestLanding:
    def test_hit_compels(self, trio):
        a, b, c = trio
        ev = R.resolve(a, compel_action(turns=2), b, None, ScriptedDice(HIT), trio)
        assert "B:compelled" in ev["flags"]
        assert ev["compelled"] == {"what": "a strike action", "target": None, "turns": 2}
        assert R.st(b)["conditions"]["compelled"] == 2
        cp = comp(b)
        assert cp["by"] == "A" and cp["category"] == ["strike"] and cp["target"] is None
        assert cp["fallback"] == "free" and cp["resist"] == UNSHAKEABLE
        assert "B is compelled to use a strike action (2 turns)" in ev["beat"]

    def test_miss_does_nothing(self, trio):
        a, b, c = trio
        ev = R.resolve(a, compel_action(), b, None, ScriptedDice(MISS), trio)
        assert comp(b) is None and "compelled" not in R.st(b)["conditions"]
        assert "compelled" not in ev

    def test_min_margin(self, trio):
        a, b, c = trio
        R.resolve(a, compel_action(min_margin=3), b, None, ScriptedDice({"attack": 7, "defense": 5}), trio)
        assert comp(b) is None
        R.resolve(a, compel_action(min_margin=3), b, None, ScriptedDice({"attack": 8, "defense": 5}), trio)
        assert comp(b)

    def test_new_compulsion_replaces_the_old(self, trio):
        a, b, c = trio
        R.resolve(a, compel_action(turns=3), b, None, ScriptedDice(HIT), trio)
        other = compel_action(category="grapple", turns=1, target="actor")
        R.resolve(c, other, b, None, ScriptedDice(HIT), trio)
        assert comp(b)["by"] == "C" and comp(b)["category"] == ["grapple"]
        assert comp(b)["target"] == "C" and R.st(b)["conditions"]["compelled"] == 1


# =========================================================================== obeying it


class TestObeying:
    def test_category_gate(self, trio):
        a, b, c = trio
        R.resolve(a, compel_action(), b, None, ScriptedDice(HIT), trio)
        assert legal(b, "jab", a, trio) is None
        assert legal(b, "jab", c, trio) is None  # free target
        assert legal(b, "guard", None, trio) == "compelled by A: may only use a strike action"
        assert legal(b, "shove", c, trio).startswith("compelled by A")

    def test_action_ids_and_categories_combine(self, trio):
        a, b, c = trio
        act = compel_action(category=[], actions=["guard", "shove"])
        R.resolve(a, act, b, None, ScriptedDice(HIT), trio)
        assert legal(b, "guard", None, trio) is None
        assert legal(b, "shove", c, trio) is None
        assert legal(b, "jab", c, trio) == "compelled by A: may only use guard or shove"

    def test_target_actor(self, trio):
        a, b, c = trio
        R.resolve(a, compel_action(target="actor"), b, None, ScriptedDice(HIT), trio)
        assert legal(b, "jab", a, trio) is None
        assert legal(b, "jab", c, trio) == "compelled by A: may only use a strike action against A"

    def test_target_choose(self, trio):
        a, b, c = trio
        act = compel_action(target="choose")
        with pytest.raises(ValueError):
            R.resolve(a, act, b, None, ScriptedDice(), trio)
        R.resolve(a, act, b, None, ScriptedDice(HIT), trio, c)
        assert comp(b)["target"] == "C"
        assert legal(b, "jab", c, trio) is None
        assert legal(b, "jab", a, trio).endswith("against C")

    def test_choose_validation(self, trio):
        a, b, c = trio
        act = compel_action(target="choose")
        assert R.why_not(act, a, b, set(), None, trio) is None  # listing: no pick needed
        assert "themselves" in R.why_not(act, a, b, set(), None, trio, b)
        R.st(c)["hp"] = -50
        assert R.why_not(act, a, b, set(), None, trio, c) == "C is dead"
        assert R.why_not(act, a, b, set(), None, trio, a) is None  # back on the compeller

    def test_self_actions_ignore_the_forced_target(self, trio):
        a, b, c = trio
        act = compel_action(category="defense", target="actor")
        R.resolve(a, act, b, None, ScriptedDice(HIT), trio)
        assert legal(b, "guard", None, trio) is None


# =========================================================================== can't comply


class TestFallback:
    def test_free_lifts_it_when_nothing_matches(self, trio):
        a, b, c = trio
        R.resolve(a, compel_action(category="grapple", target="actor"), b, None, ScriptedDice(HIT), trio)
        assert legal(b, "guard", None, trio).startswith("compelled")  # grab is legal at striking
        R.set_range(a, b, "apart")  # nothing in grapple works from apart (tackle needs STR 5: it does)
        R.st(b)["stamina"] = 1  # ... but not with 1 stamina
        assert legal(b, "guard", None, trio) is None
        assert not R.compel_stuck(b, set(), trio)

    def test_skip_blocks_everything_and_upkeep_takes_the_turn(self, trio):
        a, b, c = trio
        act = compel_action(target="actor", fallback="skip", turns=2)
        R.resolve(a, act, b, None, ScriptedDice(HIT), trio)
        assert not R.compel_stuck(b, set(), trio)
        R.set_range(a, b, "apart")  # no strike reaches A from apart
        assert R.compel_stuck(b, set(), trio)
        assert legal(b, "guard", None, trio).endswith("the turn is lost (upkeep)")
        assert legal(b, "jab", c, trio).endswith("the turn is lost (upkeep)")
        R.st(b)["conditions"]["guarding"] = None
        ev = R.upkeep(b, ScriptedDice({"resist": HOLDS}))
        assert ev["skipped"] and R.st(b)["conditions"]["compelled"] == 1
        assert "guarding" not in R.st(b)["conditions"]  # a lost turn still ends the stance
        R.upkeep(b, ScriptedDice())
        assert comp(b) is None and "compelled" not in R.st(b)["conditions"]
        assert "compelled" not in R.st(b)

    def test_dead_forced_target_falls_back(self, trio):
        a, b, c = trio
        R.resolve(a, compel_action(target="actor"), b, None, ScriptedDice(HIT), trio)
        R.st(a)["hp"] = -50
        assert legal(b, "guard", None, trio) is None

    def test_dead_forced_target_only_drops_the_target(self, trio):
        """With fallback skip a dead target would freeze them for good: cleanup keeps just the category."""
        a, b, c = trio
        act = compel_action(target="choose", fallback="skip", turns=3)
        R.resolve(a, act, b, None, ScriptedDice(HIT), trio, c)
        R.st(c)["hp"] = -50
        assert R.compel_stuck(b, set(), trio)
        notes = R.cleanup(trio)
        assert ("B", "C is dead: B is no longer compelled to go after them") in notes
        assert comp(b)["target"] is None and comp(b)["category"] == ["strike"]
        assert not R.compel_stuck(b, set(), trio)
        assert legal(b, "jab", a, trio) is None
        assert legal(b, "guard", None, trio).startswith("compelled by A")
        assert R.cleanup(trio) == []  # idempotent


# =========================================================================== how it ends


class TestEnding:
    def test_timer_counts_the_victims_turns(self, trio):
        a, b, c = trio
        R.resolve(a, compel_action(turns=2), b, None, ScriptedDice(HIT), trio)
        R.resolve(b, common("jab"), c, None, ScriptedDice(MISS | {"resist": HOLDS}), trio)
        assert R.st(b)["conditions"]["compelled"] == 1
        ev = R.resolve(b, common("jab"), c, None, ScriptedDice(MISS), trio)
        assert comp(b) is None and "compelled" not in R.st(b)
        assert "B is no longer compelled" in ev["flags"]
        assert legal(b, "guard", None, trio) is None

    def test_resist_check_each_turn(self, trio):
        a, b, c = trio
        act = compel_action(turns=3, resist={"stat": "NRV", "dc": 12})
        R.resolve(a, act, b, None, ScriptedDice(HIT), trio)
        rng = ScriptedDice({"attack": 1, "defense": 10, "resist": 6})  # 6 + NRV 5 = 11 < 12
        ev = R.resolve(b, common("jab"), c, None, rng, trio)
        assert ev["resist_check"] == {"roll": 11, "needed": 12, "passed": False,
                                                          "parts": [["d10", 6], ["NRV", 5]]}
        assert comp(b)
        ev = R.resolve(b, common("jab"), c, None, ScriptedDice({"attack": 1, "defense": 10, "resist": 7}), trio)
        assert ev["resist_check"]["passed"] and "B:shook_off" in ev["flags"]
        assert comp(b) is None and "compelled" not in R.st(b)["conditions"]
        assert "B shakes off the compulsion" in ev["beat"]

    def test_resist_defaults_to_nerve_vs_8(self, trio):
        a, b, c = trio
        act = compel_action(turns=2)
        del act["compel"]["resist"]
        R.resolve(a, act, b, None, ScriptedDice(HIT), trio)
        assert comp(b)["resist"] == {"stat": "NRV", "dc": 8}
        ev = R.upkeep(b, ScriptedDice({"resist": 3}))
        assert ev["resist_check"] == {"roll": 8, "needed": 8, "passed": True, "parts": [["d10", 3], ["NRV", 5]]}

    def test_no_resist_roll_on_the_last_turn(self, trio):
        a, b, c = trio
        act = compel_action(turns=1, resist={"stat": "NRV", "dc": 8})
        R.resolve(a, act, b, None, ScriptedDice(HIT), trio)
        rng = ScriptedDice(MISS)  # no resist d10: the timer ran out first
        ev = R.resolve(b, common("jab"), c, None, rng, trio)
        assert "resist_check" not in ev and comp(b) is None

    def test_resist_also_rolls_on_skipped_turns(self, trio):
        a, b, c = trio
        act = compel_action(turns=3, resist={"stat": "WIT|NRV", "dc": 8})
        R.resolve(a, act, b, None, ScriptedDice(HIT), trio)
        ev = R.upkeep(b, ScriptedDice({"resist": 3}))
        assert ev["resist_check"] == {"roll": 8, "needed": 8, "passed": True, "parts": [["d10", 3], ["WIT", 5]]}
        assert comp(b) is None

    def test_broken_by_damage(self, trio):
        a, b, c = trio
        R.resolve(a, compel_action(turns=3, broken_by_damage=4), b, None, ScriptedDice(HIT), trio)
        R.resolve(c, common("jab"), b, None, ScriptedDice({"attack": 6, "defense": 5, "damage": 3}), trio)  # 3 damage
        assert comp(b)
        ev = R.resolve(c, common("jab"), b, None, ScriptedDice({"attack": 6, "defense": 5, "damage": 4}), trio)
        assert comp(b) is None and "B:shook_off" in ev["flags"]

    def test_damage_of_the_compel_hit_itself_doesnt_break_it(self, trio):
        a, b, c = trio
        act = compel_action(broken_by_damage=1, turns=2)
        act["damage"] = "1d4"
        R.resolve(a, act, b, None, ScriptedDice({"attack": 6, "defense": 5, "damage": 4}), trio)
        assert comp(b)

    def test_remove_target_conditions_snaps_them_out(self, trio):
        a, b, c = trio
        R.resolve(a, compel_action(turns=3), b, None, ScriptedDice(HIT), trio)
        snap = action(id="snap", category="recovery", auto=True, remove_target_conditions=["compelled"])
        ev = R.resolve(c, snap, b, None, ScriptedDice(), trio)
        assert comp(b) is None and "compelled" not in R.st(b)
        assert ev["removed_target_conditions"] == ["compelled"]

    def test_independent_of_the_compeller(self, trio):
        a, b, c = trio
        R.resolve(a, compel_action(turns=3), b, None, ScriptedDice(HIT), trio)
        R.st(a)["hp"] = 0
        R.st(a)["conditions"]["unconscious"] = 2
        R.cleanup(trio)
        assert comp(b)["by"] == "A"
        R.st(a)["hp"] = -50
        R.cleanup(trio)
        assert comp(b)["by"] == "A"
        assert legal(b, "guard", None, trio).startswith("compelled by A")

    def test_reset_clears_it(self, trio):
        a, b, c = trio
        R.resolve(a, compel_action(turns=3), b, None, ScriptedDice(HIT), trio)
        R.save(b)
        R.main(["reset", b["_path"]])
        assert "compelled" not in saved_status(b["_path"])


# =========================================================================== the common compel_duel


class TestCompelDuel:
    def test_gates(self, trio):
        a, b, c = trio
        duel = common("compel_duel")
        need = duel["requires"]["min_stat"]["WIT"]
        a["stats"]["WIT"] = need
        assert R.why_not(duel, a, b, set(), None, trio) == "wrong range (striking; needs apart)"
        R.set_range(a, b, "apart")
        assert R.why_not(duel, a, b, set(), None, trio) is None
        a["stats"]["WIT"] = need - 1
        assert R.why_not(duel, a, b, set(), None, trio) == f"needs WIT {need} (has {need - 1})"

    def test_they_must_come_to_the_caller(self, trio):
        a, b, c = trio
        R.set_range(a, b, "apart")
        R.set_range(b, c, "apart")
        ev = R.resolve(a, common("compel_duel"), b, None, ScriptedDice(HIT), trio)
        assert ev["compelled"] == {"what": "close_in", "target": "A", "turns": 1}
        assert legal(b, "close_in", a, trio) is None
        assert legal(b, "close_in", c, trio).endswith("against A")
        assert legal(b, "guard", None, trio) == "compelled by A: may only use close_in against A"
        rng = ScriptedDice()  # close_in is automatic; one turn, so no resist roll
        R.resolve(b, common("close_in"), a, None, rng, trio)
        assert R.get_range(a, b) == "striking" and comp(b) is None
        assert legal(b, "guard", None, trio) is None

    def test_free_when_they_cant_close_in(self, trio):
        a, b, c = trio
        R.set_range(a, b, "apart")
        R.resolve(a, common("compel_duel"), b, None, ScriptedDice(HIT), trio)
        R.st(b)["stamina"] = 0  # close_in costs 1
        assert legal(b, "wait", None, trio) is None  # compelled to close in, can't pay: anything free goes




@pytest.fixture
def cli(trio):
    a, b, c = trio
    goad = compel_action(target="choose", turns=2)
    del goad["source"]
    a["actions"] = [goad]
    sheet = json.loads(Path(a["_path"]).read_text())
    sheet["actions"] = [goad]  # an own action is part of the definition: in the sheet file
    Path(a["_path"]).write_text(json.dumps(sheet))
    R.save_all(trio)  # the statuses go to the fight
    return [x["_path"] for x in trio]


def run(capsys, *argv):
    code = R.main([str(x) for x in argv])
    return code, json.loads(capsys.readouterr().out)


class TestCLI:
    def test_choose_needs_compel_target(self, capsys, cli):
        a, b, c = cli
        code, out = run(capsys, "act", a, "goad", b, "--with", c, "--seed", 1)
        assert code == 1 and "--compel-target" in out["reason"]

    def test_compel_target_needs_its_sheet(self, capsys, cli):
        a, b, c = cli
        code, out = run(capsys, "act", a, "goad", b, "--compel-target", "C")
        assert code == 1 and out["error"] == "more sheets needed"

    def test_compel_target_is_saved(self, capsys, cli):
        a, b, c = cli
        for seed in range(50):  # find a seed that hits
            code, out = run(capsys, "act", a, "goad", b, "--with", c, "--compel-target", "C", "--seed", seed, "--dry-run")
            if out["result"] != "miss":
                break
        code, out = run(capsys, "act", a, "goad", b, "--with", c, "--compel-target", "C", "--seed", seed)
        assert code == 0 and out["compelled"]["target"] == "C"
        assert saved_status(b)["compelled"]["target"] == "C"
        code, out = run(capsys, "options", b, c)
        assert "guard" in out["blocked"] and any(x["id"] == "jab" for x in out["usable"])
        code, out = run(capsys, "act", b, "jab", a, "--with", c, "--seed", 1)
        assert code == 1 and out["reason"].endswith("against C")
        code, out = run(capsys, "act", b, "jab", a, "--seed", 1)  # C's sheet missing
        assert code == 1 and out["error"] == "more sheets needed"
        code, out = run(capsys, "options", b, a)
        assert code == 1 and out["error"] == "more sheets needed"


# =========================================================================== TUI


def drive(chars, test, init=()):
    from test_fight import RecordingApp

    app = RecordingApp(chars, "", None)
    app.dice = initiative(chars, init)

    async def go():
        async with app.run_test(size=(180, 60)) as pilot:
            await start(app, pilot)
            await test(app, pilot)

    asyncio.run(go())
    return app


@pytest.mark.tui_fight
class TestTUI:
    def test_choose_picker_and_forced_target(self, make_char):
        a = make_char("A", initiative=9, actions=[{k: v for k, v in compel_action(target="choose", turns=2).items() if k != "source"}])
        b, c = make_char("B", initiative=5), make_char("C", initiative=1)
        for x, y in ((a, b), (a, c), (b, c)):
            R.set_range(x, y, "striking")
        for x in (a, b, c):
            R.save(x)

        async def t(app, pilot):
            assert app.actor["name"] == "A"
            pane = app.query_one("#compel")
            assert not pane.display
            app.actions.set_target("B")
            ol = app.query_one("#actions", OptionList)
            ol.highlighted = ol.get_option_index("goad")
            await settled(pilot)
            assert pane.display
            assert [i for i, _ in pane.items] == ["C", "A"]  # never the defender; the actor last
            assert pane.value == "C"
            app.dice = ScriptedDice(HIT)
            app.action_act()
            await settled(pilot)
            assert R.compulsion(app.by_name("B"))["target"] == "C"
            assert app.actor["name"] == "B" and app.target_id == "C"  # pre-selected
            assert any("B:compelled" in line for line in app.logged)

        drive([a, b, c], t, init=(1, 1, 1))

    def test_forced_target_leaving_only_drops_the_target(self, make_char):
        a, b, c, d = (make_char(n, initiative=i) for n, i in (("A", 9), ("B", 7), ("C", 5), ("D", 1)))
        R.set_range(b, c, "striking")
        R.st(b)["conditions"]["compelled"] = 2
        R.st(b)["compelled"] = {
            "by": "A", "action": "x", "name": "x", "category": ["strike"], "actions": [],
            "target": "C", "fallback": "skip", "resist": UNSHAKEABLE, "broken_by_damage": None,
        }
        for x in (a, b, c, d):
            R.save(x)

        async def t(app, pilot):
            assert app.leave("C") is None
            assert "B is no longer compelled to go after C" in app.logged
            assert R.compulsion(app.by_name("B"))["target"] is None
            saved = saved_status(b["_path"])["compelled"]
            assert saved["target"] is None

        drive([a, b, c, d], t, init=(1, 1, 1, 1))

    def test_stuck_compelled_fighter_loses_the_turn(self, make_char):
        a, b = make_char("A", initiative=9), make_char("B", initiative=1)
        R.st(b)["conditions"]["compelled"] = 2
        R.st(b)["compelled"] = {
            "by": "A", "action": "x", "name": "x", "category": ["strike"], "actions": [],
            "target": "A", "fallback": "skip", "resist": None, "broken_by_damage": None,
        }
        for x in (a, b):
            R.save(x)  # apart: no strike reaches A

        async def t(app, pilot):
            app.dice = ScriptedDice()
            app.query_one("#actions", OptionList).highlighted = app.query_one("#actions", OptionList).get_option_index("wait")
            await settled(pilot)
            app.action_act()
            await settled(pilot)
            assert any("B is compelled by A" in line and "skips the turn" in line for line in app.logged)
            assert app.actor["name"] == "A"
            assert R.st(app.by_name("B"))["conditions"]["compelled"] == 1

        drive([a, b], t, init=(1, 1))
