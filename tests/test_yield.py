"""Wanting to yield and fleeing: a failed nerve (low HP, or a submission's yield check) compels the character to
break free, back off or flee (fallback free), and a successful `flee` takes them out of the fight. In the TUI the
fight then ends if that left one fighter, and anyone (the one who fled too) can be brought back in with a join.

Synthetic fighters (every stat 5): attack d10=X vs defense d10=Y has margin X - Y. (6, 5) hits, (1, 10) misses.
"""

from __future__ import annotations

import asyncio
import json

import pytest
from textual.widgets import OptionList

from fights.engine import resolve as R
from conftest import ScriptedDice, action, common, initiative, sheet, spawn_creature, rec, put
from fight_harness import settled, start

HIT = (6, 5)
MISS = {"attack": 1, "defense": 10}
YIELD = "wants to yield: may only use break_free or back_off or flee"


@pytest.fixture(autouse=True)
def _own_pool(tmp_path, monkeypatch):
    """An empty ground for each test."""
    pass


def comp(c):
    return R.compulsion(c)


def legal(c, aid, t, scene):
    a = next(x for x in R.all_actions(c) if x["id"] == aid)
    return R.why_not(
        c.session.state,
        R.Command(
            actor=c, action=a, target=t if a.get("target", "opponent") != "self" else None, others=scene, env=set()
        ),
    )


def break_nerve(a, b, scene):
    """A jabs B from 7 HP down to 4 (<= 30% of 20) and B fails the nerve check (1 + NRV 5 < 7)."""
    R.st(b)["hp"] = 7
    return rec(
        a.session.resolve(
            R.Command(actor=a, action=common("jab"), target=b, others=scene),
            ScriptedDice({"attack": 6, "defense": 5, "damage": 3, "nerve": 1}),
        )
    )


# =========================================================================== wanting to yield


class TestWantsToYield:
    def test_failed_nerve_compels_them_to_get_away(self, pair):
        a, b = pair
        ev = break_nerve(a, b, [a, b])
        assert "B:wants_to_yield" in ev["flags"] and not ev["nerve_check"]["passed"]
        cp = comp(b)
        assert cp["by"] is None and cp["name"] == "wants to yield" and cp["target"] is None
        assert cp["actions"] == ["break_free", "back_off", "flee"] and cp["fallback"] == "free"
        assert cp["resist"] == R.YIELD_COMPEL["resist"]
        assert R.st(b)["conditions"]["compelled"] == R.YIELD_COMPEL["turns"]
        assert legal(b, "back_off", a, [a, b]) is None
        assert legal(b, "jab", a, [a, b]) == YIELD
        assert "B wants to give up" in ev["beat"]

    def test_passed_nerve_or_unwilling_doesnt(self, pair, make_char):
        a, b = pair
        R.st(b)["hp"] = 7
        a.session.resolve(
            R.Command(actor=a, action=common("jab"), target=b, others=[a, b]),
            ScriptedDice({"attack": 6, "defense": 5, "damage": 3, "nerve": 2}),
        )  # 2 + 5 = 7: passes
        assert comp(b) is None
        c = make_char("C", willing_to_yield=False)
        R.set_range_scene(a, c, "striking")
        ev = break_nerve(a, c, [a, c])
        assert "C:wants_to_yield" not in ev["flags"] and comp(c) is None

    def test_in_a_clinch_they_must_break_free(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        break_nerve(a, b, [a, b])
        assert legal(b, "break_free", a, [a, b]) is None
        assert legal(b, "knee", a, [a, b]) == YIELD

    def test_free_when_none_of_them_works(self, pair):
        a, b = pair
        break_nerve(a, b, [a, b])
        R.st(b)["conditions"]["prone"] = None  # back off doesn't work from the ground
        assert legal(b, "get_up", None, [a, b]) is None

    def test_submission_yield_check(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        put(b, pinned_by="A", submission_progress=1)
        R.st(b)["conditions"].update(prone=None)
        lock = action(
            id="lock",
            category="grapple",
            range=["clinch"],
            defense="STR",
            requires={"target_pinned_by_self": True},
            submission={"lock_at": 2, "yield_check": True},
        )
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=lock, target=b, others=[a, b]),
                ScriptedDice({"attack": 6, "defense": 5, "yield": 1}),
            )
        )
        assert "B:wants_to_yield" in ev["flags"] and comp(b)["name"] == "wants to yield"
        assert legal(b, "break_free", a, [a, b]) is None

    def test_no_resist_roll_on_the_turn_the_hold_breaks_them(self, pair):
        a, b = pair
        a.session.set_range(a, b, "clinch")
        R.st(b).update(hp=7, pinned_by="A", submission_progress=2)
        R.st(b)["conditions"].update(prone=None)
        put(
            b,
            submission_hold={
                "by": "A",
                "action": "lock",
                "name": "lock",
                "escape_penalty": 0,
                "hold": {"damage": "1d4"},
            },
        )
        rng = ScriptedDice(
            {"hold_damage": 3, "nerve": 1}
        )  # hold damage 3 (7 -> 4), nerve 1 + 5 < 7; then no resist d10
        ev = rec(b.session.resolve(R.Command(actor=b, action=common("wait"), others=[a, b]), rng))
        assert "B:wants_to_yield" in ev["flags"]
        assert "resist_check" not in ev and R.st(b)["conditions"]["compelled"] == R.YIELD_COMPEL["turns"]

    def test_resist_check_lets_them_steady(self, pair):
        a, b = pair
        break_nerve(a, b, [a, b])
        ev = rec(
            b.session.resolve(
                R.Command(actor=b, action=common("back_off"), target=a, others=[a, b]),
                ScriptedDice(MISS | {"resist": 4}),
            )
        )
        assert ev["resist_check"] == {
            "roll": 9,
            "needed": 9,
            "passed": True,
            "yield": True,
            "parts": [["d10", 4], ["NRV", 5]],
        }
        assert comp(b) is None and "B:steadied" in ev["flags"] and "B:shook_off" not in ev["flags"]
        assert "B steadies themselves and stays in the fight" in ev["beat"]

    def test_running_out_steadies_them_too(self, pair):
        a, b = pair
        break_nerve(a, b, [a, b])
        flags = []
        for _ in range(R.YIELD_COMPEL["turns"] - 1):  # every resist roll fails (1 + NRV 5 < 9)
            ev = rec(
                b.session.resolve(
                    R.Command(actor=b, action=common("back_off"), target=a, others=[a, b]),
                    ScriptedDice(MISS | {"resist": 1}),
                )
            )
            flags += ev["flags"]
        assert "B:steadied" not in flags and comp(b)
        ev = rec(
            b.session.resolve(
                R.Command(actor=b, action=common("back_off"), target=a, others=[a, b]), ScriptedDice(MISS)
            )
        )  # last turn: no roll
        assert comp(b) is None and "B:steadied" in ev["flags"]
        assert "B is no longer compelled" not in ev["flags"]
        assert "B steadies themselves and stays in the fight" in ev["beat"]

    def test_other_compulsions_keep_their_wording(self, pair):
        a, b = pair
        goad = action(
            id="goad",
            category="dirty",
            attack="WIT",
            defense="NRV",
            compel={"category": "strike", "turns": 1, "resist": {"stat": "NRV", "dc": 8}},
        )
        a.session.resolve(
            R.Command(actor=a, action=goad, target=b, others=[a, b]), ScriptedDice({"attack": 6, "defense": 5})
        )
        ev = rec(
            b.session.resolve(R.Command(actor=b, action=common("jab"), target=a, others=[a, b]), ScriptedDice(MISS))
        )
        assert "B is no longer compelled" in ev["flags"] and "B:steadied" not in ev["flags"]


class TestLogWording:
    def test_steadying_check_is_logged_as_such(self, make_char):
        a, b = make_char("A", initiative=9), make_char("B", initiative=1)
        R.set_range_scene(a, b, "striking")
        R.st(b)["hp"] = 7
        for x in (a, b):
            x.session.save()

        async def t(app, pilot):
            ol = app.query_one("#actions", OptionList)
            ol.highlighted = ol.get_option_index("jab")
            await settled(pilot)
            app.dice = ScriptedDice({"attack": 6, "defense": 5, "damage": 3, "nerve": 1})  # B breaks
            app.action_act()
            await settled(pilot)
            assert app.actor["name"] == "B"
            ol.highlighted = ol.get_option_index("back_off")
            await settled(pilot)
            app.dice = ScriptedDice(MISS | {"resist": 4})  # 4 + NRV 5 = 9: steadied
            app.action_act()
            await settled(pilot)
            assert "   steadying check (wants to yield): 9 (d10 4 + NRV 5) vs 9 -> steadied" in app.logged
            assert not any("shaken off" in line for line in app.logged)

        drive([a, b], t, init=(1, 1))


# =========================================================================== flee


class TestFlee:
    def test_gates(self, trio_apart):
        a, b, c = trio_apart
        flee = common("flee")
        for x, cell in ((a, (4, 4)), (b, (4, 8)), (c, (1, 1))):  # B by the door at 4,9
            R.place_scene(x, cell, trio_apart)
        assert (
            R.why_not(b.session.state, R.Command(actor=b, action=flee, target=a, others=trio_apart, env=set())) is None
        )
        R.place_scene(b, (4, 6), trio_apart)
        assert (
            R.why_not(b.session.state, R.Command(actor=b, action=flee, target=a, others=trio_apart, env=set()))
            == "not next to an exit"
        )  # nowhere to run
        R.place_scene(b, (4, 8), trio_apart)
        R.set_range_scene(b, c, "striking")
        assert (
            R.why_not(b.session.state, R.Command(actor=b, action=flee, target=a, others=trio_apart, env=set()))
            == "actor is within reach of C"
        )
        R.set_range_scene(b, c, "apart")
        R.set_range_scene(a, b, "striking")
        assert (
            R.why_not(b.session.state, R.Command(actor=b, action=flee, target=a, others=trio_apart, env=set()))
            == "actor is within reach of A"
        )

    def test_success_takes_them_away(self, trio_apart):
        a, b, c = trio_apart
        R.st(b)["compelled"] = dict(
            R.st(b).get("compelled") or {},
            by=None,
            name="wants to yield",
            category=[],
            actions=["flee"],
            target=None,
            fallback="free",
            resist={"stat": "NRV", "dc": 9},
            broken_by_damage=None,
        )
        R.st(b)["conditions"]["compelled"] = 2
        R.st(c)["compelled"] = {
            "by": "A",
            "action": "x",
            "name": "x",
            "category": ["strike"],
            "actions": [],
            "target": "B",
            "fallback": "skip",
            "resist": {"stat": "NRV", "dc": 8},
            "broken_by_damage": None,
        }
        R.st(c)["conditions"]["compelled"] = 2
        ev = rec(
            b.session.resolve(
                R.Command(actor=b, action=common("flee"), target=a, others=trio_apart),
                ScriptedDice({"attack": 6, "defense": 5}),
            )
        )
        assert ev["fled"] and "B:fled" in ev["flags"]
        assert "B gets away and leaves the fight" in ev["beat"]
        assert comp(b) is None and "compelled" not in R.st(b)
        assert comp(c)["target"] is None  # nobody is stuck chasing someone who left
        assert all(R.band_between(b, o) == "apart" for o in (a, c))

    def test_miss_keeps_them_in(self, trio_apart):
        a, b, c = trio_apart
        ev = rec(
            b.session.resolve(
                R.Command(actor=b, action=common("flee"), target=a, others=trio_apart), ScriptedDice(MISS)
            )
        )
        assert not ev.get("fled") and "B:fled" not in ev["flags"]

    def test_cli(self, capsys, pair):
        a, b = pair
        R.set_range_scene(a, b, "apart")
        R.place_scene(b, (4, 8), [a])  # next to the door
        for x in (a, b):
            x.session.save()
        for seed in range(50):
            R.main(["act", b["_path"], "flee", a["_path"], "--seed", str(seed), "--dry-run"])
            if json.loads(capsys.readouterr().out)["result"] != "miss":
                break
        assert R.main(["act", b["_path"], "flee", a["_path"], "--seed", str(seed)]) == 0
        assert "B:fled" in json.loads(capsys.readouterr().out)["flags"]


@pytest.fixture
def trio_apart(make_char):
    return [make_char("A"), make_char("B"), make_char("C")]


# =========================================================================== TUI


def drive(chars, test, init=(), env=""):
    from test_fight import RecordingApp

    app = RecordingApp(chars, env, None)
    app.dice = initiative(chars, init)

    async def go():
        async with app.run_test(size=(180, 60)) as pilot:
            await start(app, pilot)
            await test(app, pilot)

    asyncio.run(go())
    return app


async def flee_now(app, pilot, target):
    app.actions.set_target(target)
    await settled(pilot)
    ol = app.query_one("#actions", OptionList)
    ol.highlighted = ol.get_option_index("flee")
    await settled(pilot)
    app.dice = ScriptedDice({"attack": 6, "defense": 5})
    app.action_act()
    await settled(pilot)


class TestTUI:
    def test_fleeing_the_last_rival_ends_the_fight_and_they_can_come_back(self, make_char):
        a, b = make_char("A", initiative=9), make_char("B", initiative=1)
        R.place_scene(a, (4, 8))  # A stands by the door
        R.place_scene(b, (4, 2), [a])

        async def t(app, pilot):
            await flee_now(app, pilot, "B")  # A runs from B
            assert app.over and [c["name"] for c in app.chars] == ["B"]
            assert "- A leaves the fight" in app.logged
            assert app.logged[-1] == (
                "Fight over: B is the last one in the fight. Press f to bring in a fighter and go on."
            )
            app.open_roster()
            await settled(pilot)
            roster = app.screen
            assert any(c["name"] == "A" for c, _ in roster.candidates())
            app.screen.ctx.pop(None)
            app.dice = ScriptedDice({"initiative": 5})
            assert app.join(a["_path"], reset=True) is None
            assert not app.over and {c["name"] for c in app.chars} == {"A", "B"}

        drive([a, b], t, init=(1, 1), env="open")

    def test_after_fleeing_a_creature_the_roster_still_offers_the_sheets_folder(self, tmp_path, fight):
        """The reported bug: the one who fled was the last fighter from fighters/, the creature left behind has
        its sheet in the fight's folder, and the roster only looked in the folders of who was still fighting."""
        from fights import fight as F

        sheets, fight_dir = tmp_path / "fighters", tmp_path / "fight"
        sheets.mkdir()
        for name in ("Luz", "Irina"):
            (sheets / f"{name.lower()}.json").write_text(json.dumps(sheet(name, initiative=9)))
        luz = fight.join(R.load(str(sheets / "luz.json")))
        (wolf,) = spawn_creature(fight, "wolf", fight_dir)
        fight.place(luz, (4, 8))  # Luz stands by the door
        fight.place(wolf, (4, 2))

        async def t(app, pilot):
            assert app.actor["name"] == "Luz"
            app.actions.set_target(R.fid(wolf))
            ol = app.query_one("#actions", OptionList)
            ol.highlighted = ol.get_option_index("flee")
            await settled(pilot)
            app.dice = ScriptedDice({"attack": 10, "defense": 1})  # a sure getaway: the wolf is quicker than Luz
            app.action_act()
            await settled(pilot)
            assert app.over and [c["name"] for c in app.chars] == ["Wolf 1"]
            app.open_roster()
            await settled(pilot)
            assert {c["name"] for c, _ in app.screen.candidates()} == {"Luz", "Irina"}
            ol = app.screen.query_one("#rosterlist", OptionList)
            rows = [str(ol.get_option_at_index(i).prompt) for i in range(ol.option_count)]
            assert "join:  Luz  (luz.json)" in rows and "join:  Irina  (irina.json)" in rows
            app.screen.ctx.pop(None)
            app.dice = ScriptedDice({"initiative": 5})
            assert app.join(str(sheets / "irina.json"), reset=True) is None  # the fight goes on
            assert not app.over

        app = __import__("test_fight").RecordingApp([luz, wolf], "open", None, creature_dir=fight_dir)
        app.dice = ScriptedDice({"initiative:Luz": 10, "initiative:Wolf 1": 1})

        async def go():
            async with app.run_test(size=(180, 60)) as pilot:
                await start(app, pilot)
                await t(app, pilot)

        asyncio.run(go())

    def test_fleeing_a_brawl_lets_it_go_on(self, make_char):
        a, b, c = (make_char(n, initiative=i) for n, i in (("A", 9), ("B", 5), ("C", 1)))
        R.place_scene(a, (4, 8))  # A stands by the door
        R.place_scene(b, (4, 2), [a])
        R.place_scene(c, (7, 2), [a, b])

        async def t(app, pilot):
            await flee_now(app, pilot, "B")
            assert not app.over and app.order == ["B", "C"] and app.actor["name"] == "B"
            assert "--- Turn 2: B's turn ---" in app.logged

        drive([a, b, c], t, init=(1, 1, 1), env="open")

    def test_dry_run_flee_changes_nothing(self, make_char):
        a, b = make_char("A", initiative=9), make_char("B", initiative=1)

        async def t(app, pilot):
            ol = app.query_one("#actions", OptionList)
            ol.highlighted = ol.get_option_index("flee")
            await settled(pilot)
            app.dice = ScriptedDice()
            app.action_dry_run()
            await settled(pilot)
            assert not app.over and len(app.chars) == 2 and app.actor["name"] == "A"

        drive([a, b], t, init=(1, 1))
