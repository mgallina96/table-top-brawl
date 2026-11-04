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
from fights.engine.steps import query as Q
from conftest import ScriptedDice, action, common, initiative, saved_status, rec, tweak
from fight_harness import settled, start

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
    pass


@pytest.fixture
def trio(make_char):
    """A, B and C all at striking range of each other."""
    a, b, c = make_char("A"), make_char("B"), make_char("C")
    for x, y in ((a, b), (a, c), (b, c)):
        R.set_range_scene(x, y, "striking")
    return a, b, c


def legal(c, aid, t, scene, env=()):
    a = next(x for x in R.all_actions(c) if x["id"] == aid)
    return R.why_not(
        c.session.state,
        R.Command(
            actor=c, action=a, target=t if a.get("target", "opponent") != "self" else None, others=scene, env=set(env)
        ),
    )


# =========================================================================== landing it


class TestLanding:
    def test_hit_compels(self, trio):
        a, b, c = trio
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=compel_action(turns=2), target=b, others=trio), ScriptedDice(HIT)
            )
        )
        assert "B:compelled" in ev["flags"]
        assert ev["compelled"] == {"what": "a strike action", "target": None, "turns": 2}
        assert R.st(b)["conditions"]["compelled"] == 2
        cp = comp(b)
        assert cp["by"] == "A" and cp["category"] == ["strike"] and cp["target"] is None
        assert cp["fallback"] == "free" and cp["resist"] == UNSHAKEABLE
        assert "B is compelled to use a strike action (2 turns)" in ev["beat"]

    def test_miss_does_nothing(self, trio):
        a, b, c = trio
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=compel_action(), target=b, others=trio), ScriptedDice(MISS))
        )
        assert comp(b) is None and "compelled" not in R.st(b)["conditions"]
        assert "compelled" not in ev

    def test_min_margin(self, trio):
        a, b, c = trio
        a.session.resolve(
            R.Command(actor=a, action=compel_action(min_margin=3), target=b, others=trio),
            ScriptedDice({"attack": 7, "defense": 5}),
        )
        assert comp(b) is None
        a.session.resolve(
            R.Command(actor=a, action=compel_action(min_margin=3), target=b, others=trio),
            ScriptedDice({"attack": 8, "defense": 5}),
        )
        assert comp(b)

    def test_new_compulsion_replaces_the_old(self, trio):
        a, b, c = trio
        a.session.resolve(R.Command(actor=a, action=compel_action(turns=3), target=b, others=trio), ScriptedDice(HIT))
        other = compel_action(category="grapple", turns=1, target="actor")
        c.session.resolve(R.Command(actor=c, action=other, target=b, others=trio), ScriptedDice(HIT))
        assert comp(b)["by"] == "C" and comp(b)["category"] == ["grapple"]
        assert comp(b)["target"] == "C" and R.st(b)["conditions"]["compelled"] == 1


# =========================================================================== obeying it


class TestObeying:
    def test_category_gate(self, trio):
        a, b, c = trio
        a.session.resolve(R.Command(actor=a, action=compel_action(), target=b, others=trio), ScriptedDice(HIT))
        assert legal(b, "jab", a, trio) is None
        assert legal(b, "jab", c, trio) is None  # free target
        assert legal(b, "guard", None, trio) == "compelled by A: may only use a strike action"
        assert legal(b, "shove", c, trio).startswith("compelled by A")

    def test_action_ids_and_categories_combine(self, trio):
        a, b, c = trio
        act = compel_action(category=[], actions=["guard", "shove"])
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=trio), ScriptedDice(HIT))
        assert legal(b, "guard", None, trio) is None
        assert legal(b, "shove", c, trio) is None
        assert legal(b, "jab", c, trio) == "compelled by A: may only use guard or shove"

    def test_target_actor(self, trio):
        a, b, c = trio
        a.session.resolve(
            R.Command(actor=a, action=compel_action(target="actor"), target=b, others=trio), ScriptedDice(HIT)
        )
        assert legal(b, "jab", a, trio) is None
        assert legal(b, "jab", c, trio) == "compelled by A: may only use a strike action against A"

    def test_target_choose(self, trio):
        a, b, c = trio
        act = compel_action(target="choose")
        with pytest.raises(ValueError):
            a.session.resolve(R.Command(actor=a, action=act, target=b, others=trio), ScriptedDice())
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=trio, compel_target=c), ScriptedDice(HIT))
        assert comp(b)["target"] == "C"
        assert legal(b, "jab", c, trio) is None
        assert legal(b, "jab", a, trio).endswith("against C")

    def test_choose_validation(self, trio):
        a, b, c = trio
        act = compel_action(target="choose")
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=act, target=b, others=trio, env=set())) is None
        )  # listing: no pick needed
        assert "themselves" in R.why_not(
            a.session.state, R.Command(actor=a, action=act, target=b, others=trio, compel_target=b, env=set())
        )
        R.st(c)["hp"] = -50
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=act, target=b, others=trio, compel_target=c, env=set())
            )
            == "C is dead"
        )
        assert (
            R.why_not(
                a.session.state, R.Command(actor=a, action=act, target=b, others=trio, compel_target=a, env=set())
            )
            is None
        )  # back on the compeller

    def test_self_actions_ignore_the_forced_target(self, trio):
        a, b, c = trio
        act = compel_action(category="defense", target="actor")
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=trio), ScriptedDice(HIT))
        assert legal(b, "guard", None, trio) is None


# =========================================================================== can't comply


class TestFallback:
    def test_free_lifts_it_when_nothing_matches(self, trio):
        a, b, c = trio
        a.session.resolve(
            R.Command(actor=a, action=compel_action(category="grapple", target="actor"), target=b, others=trio),
            ScriptedDice(HIT),
        )
        assert legal(b, "guard", None, trio).startswith("compelled")  # grab is legal at striking
        R.set_range_scene(a, b, "apart")  # nothing in grapple works from apart (tackle needs STR 5: it does)
        R.st(b)["stamina"] = 1  # ... but not with 1 stamina
        assert legal(b, "guard", None, trio) is None
        assert not R.compel_stuck(b, set(), trio)

    def test_skip_blocks_everything_and_upkeep_takes_the_turn(self, trio):
        a, b, c = trio
        act = compel_action(target="actor", fallback="skip", turns=2)
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=trio), ScriptedDice(HIT))
        assert not R.compel_stuck(b, set(), trio)
        R.set_range_scene(a, b, "apart")  # no strike reaches A from apart
        assert R.compel_stuck(b, set(), trio)
        assert legal(b, "guard", None, trio).endswith("the turn is lost (upkeep)")
        R.set_range_scene(b, c, "striking")  # c next to b again: the skip, not the range, is what stops b
        assert legal(b, "jab", c, trio).endswith("the turn is lost (upkeep)")
        R.st(b)["conditions"]["guarding"] = None
        ev = rec(R.upkeep_scene(b, ScriptedDice({"resist": HOLDS})))
        assert ev["skipped"] and R.st(b)["conditions"]["compelled"] == 1
        assert "guarding" not in R.st(b)["conditions"]  # a lost turn still ends the stance
        R.upkeep_scene(b, ScriptedDice())
        assert comp(b) is None and "compelled" not in R.st(b)["conditions"]
        assert "compelled" not in R.st(b)

    def test_dead_forced_target_falls_back(self, trio):
        a, b, c = trio
        a.session.resolve(
            R.Command(actor=a, action=compel_action(target="actor"), target=b, others=trio), ScriptedDice(HIT)
        )
        R.st(a)["hp"] = -50
        assert legal(b, "guard", None, trio) is None

    def test_dead_forced_target_only_drops_the_target(self, trio):
        """With fallback skip a dead target would freeze them for good: cleanup keeps just the category."""
        a, b, c = trio
        act = compel_action(target="choose", fallback="skip", turns=3)
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=trio, compel_target=c), ScriptedDice(HIT))
        R.st(c)["hp"] = -50
        assert R.compel_stuck(b, set(), trio)
        notes = R.cleanup_scene(trio)
        assert ("B", "C is dead: B is no longer compelled to go after them") in notes
        assert comp(b)["target"] is None and comp(b)["category"] == ["strike"]
        assert not R.compel_stuck(b, set(), trio)
        assert legal(b, "jab", a, trio) is None
        assert legal(b, "guard", None, trio).startswith("compelled by A")
        assert R.cleanup_scene(trio) == []  # idempotent


# =========================================================================== how it ends


class TestEnding:
    def test_timer_counts_the_victims_turns(self, trio):
        a, b, c = trio
        a.session.resolve(R.Command(actor=a, action=compel_action(turns=2), target=b, others=trio), ScriptedDice(HIT))
        b.session.resolve(
            R.Command(actor=b, action=common("jab"), target=c, others=trio), ScriptedDice(MISS | {"resist": HOLDS})
        )
        assert R.st(b)["conditions"]["compelled"] == 1
        ev = rec(b.session.resolve(R.Command(actor=b, action=common("jab"), target=c, others=trio), ScriptedDice(MISS)))
        assert comp(b) is None and "compelled" not in R.st(b)
        assert "B is no longer compelled" in ev["flags"]
        assert legal(b, "guard", None, trio) is None

    def test_resist_check_each_turn(self, trio):
        a, b, c = trio
        act = compel_action(turns=3, resist={"stat": "NRV", "dc": 12})
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=trio), ScriptedDice(HIT))
        rng = ScriptedDice({"attack": 1, "defense": 10, "resist": 6})  # 6 + NRV 5 = 11 < 12
        ev = rec(b.session.resolve(R.Command(actor=b, action=common("jab"), target=c, others=trio), rng))
        assert ev["resist_check"] == {"roll": 11, "needed": 12, "passed": False, "parts": [["d10", 6], ["NRV", 5]]}
        assert comp(b)
        ev = rec(
            b.session.resolve(
                R.Command(actor=b, action=common("jab"), target=c, others=trio),
                ScriptedDice({"attack": 1, "defense": 10, "resist": 7}),
            )
        )
        assert ev["resist_check"]["passed"] and "B:shook_off" in ev["flags"]
        assert comp(b) is None and "compelled" not in R.st(b)["conditions"]
        assert "B shakes off the compulsion" in ev["beat"]

    def test_resist_defaults_to_nerve_vs_8(self, trio):
        a, b, c = trio
        act = compel_action(turns=2)
        next(s for s in act["on_hit"] if s["step"] == "compel").pop("resist")
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=trio), ScriptedDice(HIT))
        assert comp(b)["resist"] == {"stat": "NRV", "dc": 8}
        ev = rec(R.upkeep_scene(b, ScriptedDice({"resist": 3})))
        assert ev["resist_check"] == {"roll": 8, "needed": 8, "passed": True, "parts": [["d10", 3], ["NRV", 5]]}

    def test_no_resist_roll_on_the_last_turn(self, trio):
        a, b, c = trio
        act = compel_action(turns=1, resist={"stat": "NRV", "dc": 8})
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=trio), ScriptedDice(HIT))
        rng = ScriptedDice(MISS)  # no resist d10: the timer ran out first
        ev = rec(b.session.resolve(R.Command(actor=b, action=common("jab"), target=c, others=trio), rng))
        assert "resist_check" not in ev and comp(b) is None

    def test_resist_also_rolls_on_skipped_turns(self, trio):
        a, b, c = trio
        act = compel_action(turns=3, resist={"stat": "WIT|NRV", "dc": 8})
        a.session.resolve(R.Command(actor=a, action=act, target=b, others=trio), ScriptedDice(HIT))
        ev = rec(R.upkeep_scene(b, ScriptedDice({"resist": 3})))
        assert ev["resist_check"] == {"roll": 8, "needed": 8, "passed": True, "parts": [["d10", 3], ["WIT", 5]]}
        assert comp(b) is None

    def test_broken_by_damage(self, trio):
        a, b, c = trio
        a.session.resolve(
            R.Command(actor=a, action=compel_action(turns=3, broken_by_damage=4), target=b, others=trio),
            ScriptedDice(HIT),
        )
        c.session.resolve(
            R.Command(actor=c, action=common("jab"), target=b, others=trio),
            ScriptedDice({"attack": 6, "defense": 5, "damage": 3}),
        )  # 3 damage
        assert comp(b)
        ev = rec(
            c.session.resolve(
                R.Command(actor=c, action=common("jab"), target=b, others=trio),
                ScriptedDice({"attack": 6, "defense": 5, "damage": 4}),
            )
        )
        assert comp(b) is None and "B:shook_off" in ev["flags"]

    def test_damage_of_the_compel_hit_itself_doesnt_break_it(self, trio):
        a, b, c = trio
        act = compel_action(broken_by_damage=1, turns=2)
        act = tweak(act, "damage", dice="1d4")
        a.session.resolve(
            R.Command(actor=a, action=act, target=b, others=trio),
            ScriptedDice({"attack": 6, "defense": 5, "damage": 4}),
        )
        assert comp(b)

    def test_remove_target_conditions_snaps_them_out(self, trio):
        a, b, c = trio
        a.session.resolve(R.Command(actor=a, action=compel_action(turns=3), target=b, others=trio), ScriptedDice(HIT))
        snap = action(id="snap", category="recovery", auto=True, remove_target_conditions=["compelled"])
        ev = rec(c.session.resolve(R.Command(actor=c, action=snap, target=b, others=trio), ScriptedDice()))
        assert comp(b) is None and "compelled" not in R.st(b)
        assert ev["removed_target_conditions"] == ["compelled"]

    def test_independent_of_the_compeller(self, trio):
        a, b, c = trio
        a.session.resolve(R.Command(actor=a, action=compel_action(turns=3), target=b, others=trio), ScriptedDice(HIT))
        R.st(a)["hp"] = 0
        R.st(a)["conditions"]["unconscious"] = 2
        R.cleanup_scene(trio)
        assert comp(b)["by"] == "A"
        R.st(a)["hp"] = -50
        R.cleanup_scene(trio)
        assert comp(b)["by"] == "A"
        assert legal(b, "guard", None, trio).startswith("compelled by A")

    def test_reset_clears_it(self, trio):
        a, b, c = trio
        a.session.resolve(R.Command(actor=a, action=compel_action(turns=3), target=b, others=trio), ScriptedDice(HIT))
        b.session.save()
        R.main(["reset", b["_path"]])
        assert "compelled" not in saved_status(b["_path"])


# =========================================================================== the common compel_duel


class TestCompelDuel:
    def test_gates(self, trio):
        a, b, c = trio
        duel = common("compel_duel")
        need = duel["requires"]["min_stat"]["WIT"]
        a["stats"]["WIT"] = need
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=duel, target=b, others=trio, env=set()))
            == "wrong range (striking; needs apart)"
        )
        R.set_range_scene(a, b, "apart")
        assert R.why_not(a.session.state, R.Command(actor=a, action=duel, target=b, others=trio, env=set())) is None
        a["stats"]["WIT"] = need - 1
        assert (
            R.why_not(a.session.state, R.Command(actor=a, action=duel, target=b, others=trio, env=set()))
            == f"needs WIT {need} (has {need - 1})"
        )

    def test_they_must_come_to_the_caller(self, trio):
        a, b, c = trio
        R.set_range_scene(a, b, "apart")
        R.set_range_scene(b, c, "apart")
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("compel_duel"), target=b, others=trio), ScriptedDice(HIT)
            )
        )
        assert ev["compelled"] == {"what": "close_in", "target": "A", "turns": 1}
        assert legal(b, "close_in", a, trio) is None
        assert legal(b, "close_in", c, trio).endswith("against A")
        assert legal(b, "guard", None, trio) == "compelled by A: may only use close_in against A"
        rng = ScriptedDice()  # close_in is automatic; one turn, so no resist roll
        b.session.resolve(R.Command(actor=b, action=common("close_in"), target=a, others=trio), rng)
        assert R.band_between(a, b) == "striking" and comp(b) is None
        assert legal(b, "guard", None, trio) is None

    def test_free_when_they_cant_close_in(self, trio):
        a, b, c = trio
        R.set_range_scene(a, b, "apart")
        a.session.resolve(R.Command(actor=a, action=common("compel_duel"), target=b, others=trio), ScriptedDice(HIT))
        R.st(b)["stamina"] = 0  # close_in costs 1
        assert legal(b, "wait", None, trio) is None  # compelled to close in, can't pay: anything free goes


@pytest.fixture
def cli(trio, fight):
    a, b, c = trio
    goad = compel_action(target="choose", turns=2)
    del goad["source"]
    a["actions"] = [goad]
    sheet = json.loads(Path(a["_path"]).read_text())
    sheet["actions"] = [goad]  # an own action is part of the definition: in the sheet file
    Path(a["_path"]).write_text(json.dumps(sheet))
    fight.save()  # the statuses go to the fight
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
            code, out = run(
                capsys, "act", a, "goad", b, "--with", c, "--compel-target", "C", "--seed", seed, "--dry-run"
            )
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


class TestTUI:
    def test_choose_picker_and_forced_target(self, make_char):
        a = make_char(
            "A",
            initiative=9,
            actions=[{k: v for k, v in compel_action(target="choose", turns=2).items() if k != "source"}],
        )
        b, c = make_char("B", initiative=5), make_char("C", initiative=1)
        for x, y in ((a, b), (a, c), (b, c)):
            R.set_range_scene(x, y, "striking")
        for x in (a, b, c):
            x.session.save()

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
        R.set_range_scene(b, c, "striking")
        R.st(b)["conditions"]["compelled"] = 2
        R.st(b)["compelled"] = {
            "by": "A",
            "action": "x",
            "name": "x",
            "category": ["strike"],
            "actions": [],
            "target": "C",
            "fallback": "skip",
            "resist": UNSHAKEABLE,
            "broken_by_damage": None,
        }
        for x in (a, b, c, d):
            x.session.save()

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
            "by": "A",
            "action": "x",
            "name": "x",
            "category": ["strike"],
            "actions": [],
            "target": "A",
            "fallback": "skip",
            "resist": None,
            "broken_by_damage": None,
        }
        for x in (a, b):
            x.session.save()  # apart: no strike reaches A

        async def t(app, pilot):
            app.dice = ScriptedDice()
            app.query_one("#actions", OptionList).highlighted = app.query_one("#actions", OptionList).get_option_index(
                "wait"
            )
            await settled(pilot)
            app.action_act()
            await settled(pilot)
            assert any("B is compelled by A" in line and "skips the turn" in line for line in app.logged)
            assert app.actor["name"] == "A"
            assert R.st(app.by_name("B"))["conditions"]["compelled"] == 1

        drive([a, b], t, init=(1, 1))
