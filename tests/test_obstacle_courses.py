"""Obstacle courses (obstacle-courses, the `obstacle-courses` spec): the `finish` objective, its runners, finishing
and leaving, the finish order, finished runners in the other objectives, a course with one runner, the shipped
courses.

The objectives are judged on synthetic sheets in memory (conftest's `stub`); the screen's finishing, undo and rounds
on the course fixture (tests/fixtures/data/maps/course.json: the finish zone is 8,1 to 10,5 on "the rooftops", level
1). The shipped Rooftops courses are read from data/ only in tests/test_shipped_data.py.
"""

from __future__ import annotations

import asyncio

import pytest

from conftest import initiative, stub
from fight_harness import fight_app, settled, start, until
from fights.engine import balance as B
from fights.engine import objectives as OB
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import schema as S
from test_fight import choose, on_map_in

COURSE = str(paths.DATA / "maps" / "course.json")
ZONE = [8, 1, 10, 5, 1]  # the finish line, on the rooftops
FINISH = {"type": "finish", "side": "players", "zone": ZONE}
SIDES = {"A": "players", "B": "players", "X": "guards", "Y": "guards"}


def fighters(grid, named=None, **cells):
    """Sheets named by the keys (and `named`'s), on their cells (file cells, a third number the level)."""
    out = []
    for name, cell in {**(named or {}), **cells}.items():
        c = stub(name)
        R.st(c)["position"] = list(R.to_cell(cell, grid))
        out.append(c)
    return out


@pytest.fixture
def grid():
    return R.load_map(COURSE)


def state(chars, sides=SIDES, **kw):
    s = OB.ScenarioState(**kw)
    s.start(chars, sides)
    return s


def check(objs, chars, s, grid, sides=SIDES):
    return OB.check_outcome(objs, chars, grid, sides, s)


def home(s, chars, name, rnd, sides=SIDES):
    """`name` finished in round `rnd`: recorded and gone from the scene (as the screen takes them off)."""
    c = next(c for c in chars if c["name"] == name)
    s.round = rnd
    OB.finish_runner(s, c, sides)
    chars.remove(c)


def down(chars, name):
    R.st(next(c for c in chars if c["name"] == name))["hp"] = 0


# =========================================================================== the objective


class TestTheObjective:
    def test_a_course_objective(self, grid):
        S.Objective.model_validate(FINISH)
        chars = fighters(grid, A=(2, 2, 1), B=(2, 3, 1), X=(4, 1), Y=(4, 2))
        assert OB.runners(FINISH, state(chars)) == ["A", "B"]

    def test_a_free_for_all_race(self, grid):
        race = {"type": "finish", "zone": ZONE}
        chars = fighters(grid, A=(2, 2, 1), B=(2, 3, 1), X=(2, 4, 1))
        trap = stub("Blade trap", fixed=True)
        sides = {"A": "red", "B": "blue", "X": "green"}
        assert OB.runners(race, state([*chars, trap], sides)) == ["A", "B", "X"]
        assert OB.goal_for(None, "red", [race]) == ZONE
        assert OB.goal_for(None, None, [race], fixed=True) is None

    def test_no_zone(self):
        with pytest.raises(Exception, match="finish needs 'zone'"):
            S.Objective.model_validate({"type": "finish", "side": "players"})


# =========================================================================== when it is met


class TestWhenItIsMet:
    def test_everyone_home(self, grid):
        chars = fighters(grid, {"Aida Grassi": (2, 2, 1), "Zoie Ross": (2, 3, 1)})
        sides = {"Aida Grassi": "players", "Zoie Ross": "players"}
        s = state(chars, sides)
        home(s, chars, "Aida Grassi", 4, sides)
        assert check([FINISH], chars, s, grid, sides) is None
        home(s, chars, "Zoie Ross", 6, sides)
        out = check([FINISH], chars, s, grid, sides)
        assert out["result"] == "win" and out["side"] == "players"
        assert [(r["name"], r["round"]) for r in out["finish"]] == [("Aida Grassi", 4), ("Zoie Ross", 6)]
        assert out["text"] == "Players win: they made it: Aida Grassi in round 4, Zoie Ross in round 6"

    def test_one_down_one_home(self, grid):
        chars = fighters(grid, A=(2, 2, 1), B=(2, 3, 1))
        sides = {"A": "players", "B": "players"}
        s = state(chars, sides)
        home(s, chars, "A", 5, sides)
        down(chars, "B")
        out = check([FINISH], chars, s, grid, sides)
        assert out["result"] == "win" and [r["id"] for r in out["finish"]] == ["A"]

    def test_nobody_made_it(self, grid):
        chars = fighters(grid, A=(2, 2, 1))
        sides = {"A": "players"}
        s = state(chars, sides)
        assert check([FINISH], chars, s, grid, sides) is None
        down(chars, "A")
        out = check([FINISH], chars, s, grid, sides)
        assert out["result"] == "lose" and out["text"] == "Players lose: nobody made it" and out["finish"] == []

    def test_first_across_wins(self, grid):
        race = {"type": "finish", "zone": ZONE, "count": 1}
        chars = fighters(grid, {"Pete Rammer": (2, 4, 1)}, A=(2, 2, 1), B=(2, 3, 1))
        sides = {"A": "red", "B": "blue", "Pete Rammer": "green"}
        s = state(chars, sides)
        home(s, chars, "Pete Rammer", 3, sides)
        out = check([race], chars, s, grid, sides)
        assert out["side"] == "green" and [r["name"] for r in out["finish"]] == ["Pete Rammer"]


# =========================================================================== finished is not beaten


class TestFinishedIsNotBeaten:
    CHASE = [FINISH, {"type": "last_side", "side": "guards"}]

    def test_the_chase(self, grid):
        chars = fighters(grid, A=(2, 2, 1), B=(2, 3, 1), X=(4, 1), Y=(4, 2))
        s = state(chars)
        home(s, chars, "A", 3)
        assert check(self.CHASE, chars, s, grid) is None  # B still running: the guards haven't won
        home(s, chars, "B", 4)
        out = check(self.CHASE, chars, s, grid)
        assert (out["side"], out["type"], out["result"]) == ("players", "finish", "win")
        assert check([{"type": "last_side", "side": "guards"}], chars, s, grid) is None
        assert check([{"type": "defeat", "side": "guards"}], chars, s, grid) is None
        assert check([{"type": "escape", "side": "players"}], chars, s, grid) is None

    def test_caught_on_the_roofs(self, grid):
        chars = fighters(grid, A=(2, 2, 1), B=(2, 3, 1), X=(4, 1), Y=(4, 2))
        s = state(chars)
        down(chars, "A")
        down(chars, "B")
        out = check(self.CHASE, chars, s, grid)
        assert (out["type"], out["result"]) == ("finish", "lose")
        out = check(self.CHASE[::-1], chars, s, grid)
        assert (out["type"], out["side"], out["result"]) == ("last_side", "guards", "win")

    def test_the_protected_runner(self, grid):
        chars = fighters(grid, A=(2, 2, 1), B=(2, 3, 1), X=(4, 1))
        s = state(chars, refs={"witness": "A"})
        home(s, chars, "A", 2)
        assert check([{"type": "protect", "side": "players", "who": ["witness"]}], chars, s, grid) is None
        assert check([{"type": "survive", "side": "players", "rounds": 1}], chars, s, grid) is not None


# =========================================================================== the state


class TestTheState:
    def test_resumed(self, grid):
        chars = fighters(grid, A=(2, 2, 1), B=(2, 3, 1))
        s = state(chars)
        home(s, chars, "A", 4)
        back = OB.ScenarioState.from_json(s.to_json())
        assert back.finished == [{"id": "A", "round": 4}]
        assert OB.ScenarioState.from_json({"round": 2}).finished == []
        assert "finished" not in OB.ScenarioState().to_json()  # an old state's shape when nobody finished


# =========================================================================== the lint


class TestALoneRunner:
    def scenario(self, **over):
        data = {
            "name": "Course Run",
            "map": "course.json",
            "fighters": [],
            "slots": [{"label": "Runner", "side": "players", "at": [2, 3, 1]}],
            "objectives": [FINISH],
        }
        data.update(over)
        return data

    def test_a_lone_runner(self):
        errors, _ = B.lint_scenario(self.scenario())
        assert errors == []

    def test_traps_one_slot_and_a_finish_line(self):
        traps = [{"creature": "blade_trap", "at": [3, 1, 1]}, {"creature": "blade_trap", "at": [3, 4, 1]}]
        errors, _ = B.lint_scenario(self.scenario(fighters=traps))
        assert B.TOO_FEW not in errors

    def test_a_finish_line_with_no_cell_to_stand_on(self):
        errors, _ = B.lint_scenario(self.scenario(objectives=[{**FINISH, "zone": [5, 1, 6, 5, 1]}]))
        assert any("finish for players" in e and "no cell to stand on" in e for e in errors), errors

    def test_a_race_for_everyone_lints(self):
        errors, _ = B.lint_scenario(self.scenario(objectives=[{"type": "finish", "zone": ZONE, "count": 1}]))
        assert errors == []


# =========================================================================== on the fight screen


def course_app(chars, tmp_path, objectives, init, sides):
    app = fight_app(
        chars, creature_dir=tmp_path / "fight", sides=dict(sides), objectives=objectives, waves=[], map_path=COURSE
    )
    app.dice = initiative(chars, init)
    return app


def run(app, test):
    async def go():
        async with app.run_test(size=(180, 60)) as pilot:
            await start(app, pilot)
            await test(app, pilot)

    asyncio.run(go())
    return app


async def wait(app, pilot):
    """The actor does nothing: the turn passes."""
    turn = app.turn_no
    await choose(app, pilot, "wait")
    app.action_act()
    await settled(pilot)
    await until(pilot, lambda: app.turn_no > turn or app.over, what="the turn to pass")


def up(x, y):
    return R.to_cell([x, y, 1], R.load_map(COURSE))


@pytest.mark.tui_fight
class TestOnTheScreen:
    def test_over_the_line_and_pushed_in_doesnt_count(self, make_char, tmp_path):
        b = make_char("B", initiative=5)
        a = make_char("Aida", initiative=1)
        c = make_char("C", initiative=0)
        chars = on_map_in(COURSE, (b, *up(2, 2)), (a, *up(9, 3)), (c, *up(2, 4)))
        sides = {"B": "players", "Aida": "players", "C": "players"}

        async def t(app, pilot):
            assert app.actor["name"] == "B"
            await wait(app, pilot)  # B's turn ends with Aida in the zone: she hasn't finished
            assert app.sc.finished == []
            assert app.actor["name"] == "Aida"
            await wait(app, pilot)  # her own turn ends there: she has
            assert app.sc.finished == [{"id": "Aida", "round": 1}]
            assert "Aida" not in app.order and all(x["name"] != "Aida" for x in app.chars)
            gone = app.session.state
            assert "Aida" not in gone.present and gone.fighters["Aida"].get("position") is None
            assert "Finished 1/3" in app.sub_title
            assert app.actor["name"] == "C" and not app.over
            await wait(app, pilot)  # C: round 2, B up
            await until(pilot, lambda: app.actor["name"] == "B" and app.round_no == 2, what="round 2")
            assert app.session.state.scenario["finished"] == [{"id": "Aida", "round": 1}]
            app.action_undo()  # C's turn back
            await settled(pilot)
            app.action_undo()  # Aida's turn back: she is on the map again, not finished
            await settled(pilot)
            assert app.actor["name"] == "Aida" and app.sc.finished == []
            assert any(x["name"] == "Aida" for x in app.chars) and R.position(app.by_name("Aida")) == up(9, 3)

        run(course_app(chars, tmp_path, [FINISH], (9, 5, 1), sides), t)

    def test_rounds_of_one(self, make_char, tmp_path):
        a = make_char("A", initiative=5)
        chars = on_map_in(COURSE, (a, *up(2, 2)))

        async def t(app, pilot):
            assert "Round 1" in app.sub_title and not app.over
            await wait(app, pilot)
            await wait(app, pilot)
            await until(pilot, lambda: app.round_no == 3, what="round 3")
            assert "Round 3" in app.sub_title and not app.over

        run(course_app(chars, tmp_path, [FINISH], (5,), {"A": "players"}), t)

    def test_finished_the_last_runner_ends_it(self, make_char, tmp_path):
        a = make_char("A", initiative=5)
        chars = on_map_in(COURSE, (a, *up(9, 2)))

        async def t(app, pilot):
            await wait(app, pilot)
            await until(pilot, lambda: app.over, what="the outcome")
            assert app.sc.outcome["text"] == "Players win: they made it: A in round 1"

        run(course_app(chars, tmp_path, [FINISH], (5,), {"A": "players"}), t)


# =========================================================================== goals (goal-zones, scenarios)


class TestRunnersHeadForTheFinish:
    def test_the_sides_finish_line(self):
        assert OB.goal_for({"creature": "wolf"}, "players", [{"type": "last_side", "side": "dogs"}, FINISH]) == ZONE

    def test_no_goal(self):
        objectives = [{"type": "last_side", "side": "players"}, {**FINISH, "side": "dogs"}]
        assert OB.goal_for({"creature": "wolf"}, "players", objectives) is None

    def test_runners_head_for_the_finish(self, tmp_path):
        import json  # noqa: PLC0415

        from fights.engine import playout as PO  # noqa: PLC0415

        data = TestALoneRunner().scenario()
        path = tmp_path / "course_run.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        pl = PO.setup(R.load_scenario(path), [B.baseline(1, "Hero")])
        assert pl.goals == {"hero": ZONE}
