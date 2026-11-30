"""Jumping (obstacle-courses, the `jumping` spec): the common `jump`, aimed at the cell it lands on, the movement it
spends, what it may fly over, the distance and precision checks, short and off-target landings, the landing's effects
and falls, the `Jump` event and its words; jumping down (hard-course): a jump aimed at open air.

Maps: open rooms written to tmp_path (`room()`), the bar (tests/fixtures/data/maps/bar.json: a hidden plate on 20,1,
chairs, broken glass) and the course (tests/fixtures/data/maps/course.json: the street under "the rooftops", whose
gap of open air is x 5..6 on level 1) and the gauntlet bits (tests/fixtures/data/maps/gauntlet_bits.json: "the
walkway" on level 1 over "the pit", open air on 13,5,1 over plain floor and on 15,6,1 over spikes). The dice are
scripted by name.
"""

from __future__ import annotations

import json

import pytest

from conftest import ScriptedDice, common, rec, use_grid
from fights.engine import events as EV
from fights.engine import narration as N
from fights.engine import paths
from fights.engine import resolve as R

WALL = {"name": "the wall", "tags": ["wall"], "blocks": True}
TABLE = {"name": "a table", "tags": [], "blocks": True, "opaque": False, "cost": 2}
OPEN = ["." * 12] * 8
SIX = {"AGI": 6}  # speed 4, jumping reach 3


def room(tmp_path, rows, **legend) -> dict:
    path = tmp_path / f"room{len(list(tmp_path.glob('room*.json')))}.json"
    path.write_text(json.dumps({"name": "Room", "rows": rows, "legend": {"#": WALL, **legend}}), encoding="utf-8")
    return R.load_map(str(path))


def put(fight, grid, *placed):
    use_grid(fight, grid)
    for c, cell in placed:
        fight.place(c, cell)


def jump(actor, aim=None, **kw) -> R.Command:
    return R.Command(actor=actor, action=common("jump"), aim=aim, **kw)


def why(fight, command):
    return R.why_not(fight.state, command)


def pos(fight, c):
    return R.position(fight.state.view().by_id[R.fid(c)])


@pytest.fixture
def open_room(tmp_path, fight):
    g = room(tmp_path, OPEN)
    use_grid(fight, g)
    return g


@pytest.fixture
def course(fight):
    g = R.load_map(str(paths.DATA / "maps" / "course.json"))
    use_grid(fight, g)
    return g


@pytest.fixture
def bar(fight):
    g = R.load_map(str(paths.DATA / "maps" / "bar.json"))
    use_grid(fight, g)
    return g


def up(g, x, y):
    return R.to_cell([x, y, 1], g)


MET = {"jump_distance": 10, "jump_precision": 10}


class TestTheAction:
    def test_jumping_to_a_cell(self, make_char, fight, open_room):
        a = make_char("A", SIX)
        put(fight, open_room, (a, (2, 2)))
        assert why(fight, jump(a, (4, 2))) is None
        out = fight.act(jump(a, (4, 2)), ScriptedDice(MET))
        assert pos(fight, a) == (4, 2)
        leap = out.first(EV.Jump)
        assert (leap.origin, leap.landed, leap.length) == ((2, 2), (4, 2), 2)

    def test_no_aim(self, make_char, fight, open_room):
        a = make_char("A", SIX)
        put(fight, open_room, (a, (2, 2)))
        before = fight.state
        assert why(fight, jump(a)) == "needs a cell to aim at"
        assert fight.state is before

    def test_prone_cant_jump(self, make_char, fight, open_room):
        a = make_char("A", SIX, current={"conditions": {"prone": None}})
        put(fight, open_room, (a, (2, 2)))
        assert why(fight, jump(a, (4, 2))) == "can't move: on the ground"

    def test_in_the_common_pool(self, make_char):
        a = make_char("A")
        assert "jump" in {x["id"] for x in R.all_actions(a)}


class TestMovement:
    def test_a_run_up(self, make_char, fight, open_room):
        a = make_char("A", SIX)
        put(fight, open_room, (a, (1, 2)))
        command = jump(a, (5, 2), to=(2, 2))
        assert why(fight, command) is None
        fight.act(command, ScriptedDice(MET))
        assert pos(fight, a) == (5, 2)

    def test_out_of_legs(self, make_char, fight, open_room):
        a = make_char("A", SIX)
        put(fight, open_room, (a, (1, 2)))
        assert why(fight, jump(a, (6, 2), to=(3, 2))) == "can't jump to 6,2: too far"

    def test_whats_left_after_the_jump(self, make_char, fight, open_room):
        a = make_char("A", SIX)
        put(fight, open_room, (a, (2, 2)))
        assert why(fight, jump(a, (4, 2), then=(7, 2))) == "can't reach 7,2 after the action: too far"
        assert why(fight, jump(a, (4, 2), then=(6, 2))) is None
        fight.act(jump(a, (4, 2), then=(6, 2)), ScriptedDice(MET))
        assert pos(fight, a) == (6, 2)

    def test_caught_next_to_an_enemy(self, make_char, fight, open_room):
        a, b = make_char("A", SIX), make_char("B")
        put(fight, open_room, (a, (2, 2)), (b, (2, 3)))
        assert why(fight, jump(a, (4, 2))) == "can't jump to 4,2: next to B, one step only"
        assert why(fight, jump(a, (3, 1))) is None


class TestReach:
    def test_agility_six(self, make_char, fight, open_room):
        a = make_char("A", SIX, speed=5)
        put(fight, open_room, (a, (1, 2)))
        assert R.jump_reach(a) == 3
        assert why(fight, jump(a, (4, 2))) is None
        assert why(fight, jump(a, (5, 2))) == "can't jump to 5,2: too far to jump"

    def test_agility_two(self, make_char, fight, open_room):
        a = make_char("A", {"AGI": 2}, speed=4)
        put(fight, open_room, (a, (1, 2)))
        assert why(fight, jump(a, (3, 2))) is None
        assert why(fight, jump(a, (4, 2))) == "can't jump to 4,2: too far to jump"


class TestWhatItCrosses:
    def test_over_the_table(self, make_char, fight, tmp_path):
        g = room(tmp_path, ["......", "......", "......", "......", "...T..", "......"], T=TABLE)
        a = make_char("A", SIX)
        put(fight, g, (a, (2, 4)))
        assert why(fight, jump(a, (4, 4))) is None

    def test_not_through_a_wall(self, make_char, fight, tmp_path):
        g = room(tmp_path, ["......", "......", "......", "......", "...#..", "......"])
        a = make_char("A", SIX)
        put(fight, g, (a, (2, 4)))
        assert why(fight, jump(a, (4, 4))) == "can't jump to 4,4: a wall in the way"

    def test_over_the_plate(self, make_char, fight, bar):
        a = make_char("A", SIX)
        put(fight, bar, (a, (19, 1)))
        hp = R.st(fight.state.view().by_id["A"])["hp"]
        out = fight.act(jump(a, (21, 1)), ScriptedDice(MET))
        assert pos(fight, a) == (21, 1)
        assert (20, 1) not in fight.state.traps.revealed and not fight.state.traps.spent
        assert not out.has(EV.TerrainEffect)
        assert R.st(fight.state.view().by_id["A"])["hp"] == hp

    def test_across_the_gap(self, make_char, fight, course):
        a = make_char("A", SIX)
        put(fight, course, (a, up(course, 4, 3)))
        out = fight.act(jump(a, up(course, 7, 3)), ScriptedDice(MET))
        assert pos(fight, a) == up(course, 7, 3)
        assert not out.has(EV.Fell)

    def test_aimed_at_the_air(self, make_char, fight, course):
        a = make_char("A", SIX)
        put(fight, course, (a, up(course, 4, 3)))
        assert why(fight, jump(a, up(course, 5, 3))) is None


@pytest.fixture
def bits(fight):
    g = R.load_map(str(paths.DATA / "maps" / "gauntlet_bits.json"))
    use_grid(fight, g)
    return g


FALL = {"fall_check": 1, "fall_damage": 3}


class TestJumpingDown:
    def test_skipping_the_section(self, make_char, fight, bits):
        a = make_char("A", {"AGI": 2})
        put(fight, bits, (a, up(bits, 12, 5)))
        dice = ScriptedDice(FALL)
        out = fight.act(jump(a, up(bits, 13, 5)), dice)
        assert [x.name for x in dice.asked] == ["fall_check", "fall_damage"]
        assert pos(fight, a) == (13, 5)
        leap = out.first(EV.Jump)
        assert leap.drop and leap.fell and leap.distance is None

    def test_onto_the_spikes(self, make_char, fight, bits):
        a = make_char("A", {"AGI": 2})
        put(fight, bits, (a, up(bits, 15, 5)))
        hp = R.st(fight.state.view().by_id["A"])["hp"]
        fight.act(jump(a, up(bits, 15, 6)), ScriptedDice({**FALL, "cell_damage": 4}))
        assert pos(fight, a) == (15, 6)
        assert R.st(fight.state.view().by_id["A"])["hp"] == hp - 3 - 4

    def test_no_move_after_a_drop(self, make_char, fight, bits):
        a = make_char("A", {"AGI": 6})
        put(fight, bits, (a, up(bits, 12, 5)))
        command = jump(a, up(bits, 13, 5), then=up(bits, 13, 4))
        assert why(fight, command) is None
        out = fight.act(command, ScriptedDice({"fall_check": 10, "fall_damage": 1}))
        assert pos(fight, a) == (13, 5)
        assert not any(m.phase == "after" for m in out.of(EV.Moved))

    def test_told(self, make_char, fight, bits):
        a = make_char("Aida", {"AGI": 2})
        put(fight, bits, (a, up(bits, 12, 5)))
        words = N.summary(fight.act(jump(a, up(bits, 13, 5)), ScriptedDice(FALL)))
        assert "Aida jumps down off the edge" in words
        assert "crashes down to the pit, landing in a heap" in words
        assert not any(ch.isdigit() for ch in words)

    def test_round_trip(self, make_char, fight, bits):
        a = make_char("A", {"AGI": 2})
        put(fight, bits, (a, up(bits, 12, 5)))
        leap = fight.act(jump(a, up(bits, 13, 5)), ScriptedDice(FALL)).first(EV.Jump)
        assert EV.event_from_json(json.loads(json.dumps(leap.to_json()))) == leap


class TestDistance:
    def test_a_little_short(self, make_char, fight, open_room):
        a = make_char("A", SIX)
        put(fight, open_room, (a, (2, 2)))
        out = fight.act(jump(a, (5, 2)), ScriptedDice({"jump_distance": 5, "jump_precision": 10}))
        assert pos(fight, a) == (4, 2)
        assert out.first(EV.Jump).short == 1

    def test_far_short(self, make_char, fight, open_room):
        a = make_char("A", SIX)
        put(fight, open_room, (a, (2, 2)))
        fight.act(jump(a, (5, 2)), ScriptedDice({"jump_distance": 1, "jump_precision": 10}))
        assert pos(fight, a) == (3, 2)

    def test_short_into_the_gap(self, make_char, fight, course):
        a = make_char("A", SIX)
        put(fight, course, (a, up(course, 4, 3)))
        dice = ScriptedDice({"jump_distance": 4, "jump_precision": 10, "fall_check": 10, "fall_damage": 3})
        out = fight.act(jump(a, up(course, 7, 3)), dice)
        fell = out.first(EV.Fell)
        assert fell is not None and fell.frm == up(course, 5, 3) and fell.levels == 1
        assert pos(fight, a) == (5, 3)  # the street below
        assert [x.name for x in dice.asked] == ["jump_distance", "jump_precision", "fall_check", "fall_damage"]


class TestPrecision:
    def test_off_target(self, make_char, fight, open_room):
        a = make_char("A", {"AGI": 3})
        put(fight, open_room, (a, (2, 2)))
        scene = fight.state.view()
        cands = R.scatter_cells((5, 2), (2, 2), scene.by_id["A"], scene.fighters, open_room)
        assert len(cands) == 8
        dice = ScriptedDice({"jump_distance": 10, "jump_precision": 4, "jump_scatter": 3})
        out = fight.act(jump(a, (5, 2)), dice)
        assert pos(fight, a) == cands[2]
        assert out.first(EV.Jump).scattered

    def test_onto_the_glass(self, make_char, fight, bar):
        a = make_char("A", {"AGI": 3})
        put(fight, bar, (a, (4, 8)))
        scene = fight.state.view()
        cands = R.scatter_cells((4, 6), (4, 8), scene.by_id["A"], scene.fighters, bar)
        glass = cands.index((4, 5))
        dice = ScriptedDice({"jump_distance": 10, "jump_precision": 1, "jump_scatter": glass + 1})
        fight.act(jump(a, (4, 6)), dice)
        assert pos(fight, a) == (4, 5)
        assert "bleeding" in R.st(fight.state.view().by_id["A"])["conditions"]

    def test_the_dice_order(self, make_char, fight, bar):
        a = make_char("A", {"AGI": 3})
        put(fight, bar, (a, (5, 6)))
        scene = fight.state.view()
        cands = R.scatter_cells((5, 8), (5, 6), scene.by_id["A"], scene.fighters, bar)
        chair = cands.index((5, 9))
        dice = ScriptedDice({"jump_distance": 10, "jump_precision": 1, "jump_scatter": chair + 1, "cell_check": 1})
        fight.act(jump(a, (5, 8)), dice)
        assert [x.name for x in dice.asked] == ["jump_distance", "jump_precision", "jump_scatter", "cell_check"]


class TestLanding:
    def test_tripped_on_landing(self, make_char, fight, bar):
        a = make_char("A", {"AGI": 3})
        put(fight, bar, (a, (3, 9)))
        dice = ScriptedDice({"jump_distance": 10, "jump_precision": 10, "cell_check": 1})
        out = rec(fight.act(jump(a, (5, 9), then=(3, 8)), dice))
        assert pos(fight, a) == (5, 9)
        assert "prone" in R.st(fight.state.view().by_id["A"])["conditions"]
        assert out.out.first(EV.Interrupted).during == "action"

    def test_short_off_the_roof_ends_the_run(self, make_char, fight, course):
        a = make_char("A", SIX)
        put(fight, course, (a, up(course, 4, 3)))
        dice = ScriptedDice({"jump_distance": 4, "jump_precision": 10, "fall_check": 10, "fall_damage": 1})
        out = fight.act(jump(a, up(course, 7, 3), then=up(course, 8, 3)), dice)
        assert out.has(EV.Fell)
        assert pos(fight, a) == (5, 3)
        assert not any(m.phase == "after" for m in out.of(EV.Moved))


class TestRecord:
    def test_told(self, make_char, fight, course):
        a = make_char("Aida", SIX)
        put(fight, course, (a, up(course, 4, 3)))
        dice = ScriptedDice({"jump_distance": 4, "jump_precision": 10, "fall_check": 1, "fall_damage": 2})
        words = N.summary(fight.act(jump(a, up(course, 7, 3)), dice))
        assert "Aida leaps for the far side and comes up short" in words
        assert "crashes down to the street" in words
        assert not any(ch.isdigit() for ch in words)

    def test_round_trip(self, make_char, fight, open_room):
        a = make_char("A", SIX)
        put(fight, open_room, (a, (2, 2)))
        leap = fight.act(jump(a, (4, 2)), ScriptedDice(MET)).first(EV.Jump)
        assert EV.event_from_json(json.loads(json.dumps(leap.to_json()))) == leap


# =========================================================================== on the fight screen (fight-screen)


def details(app) -> str:
    from textual.widgets import Static  # noqa: PLC0415  only the screen tests read the details

    return str(app.query_one("#detail", Static).render())


def run_screen(chars, test):
    import asyncio  # noqa: PLC0415

    from conftest import initiative  # noqa: PLC0415
    from fight_harness import fight_app, start  # noqa: PLC0415

    app = fight_app(chars, map_path=str(paths.DATA / "maps" / "course.json"))
    app.dice = initiative(chars, (9, 1))

    async def go():
        async with app.run_test(size=(180, 60)) as pilot:
            await start(app, pilot)
            await test(app, pilot)

    asyncio.run(go())


@pytest.mark.tui_fight
class TestAimingOnTheScreen:
    def test_aiming_across_the_gap(self, make_char):
        from fight_harness import settled  # noqa: PLC0415
        from test_fight import choose, on_map_in  # noqa: PLC0415

        g = R.load_map(str(paths.DATA / "maps" / "course.json"))
        a = make_char("A", SIX)
        chars = on_map_in(str(paths.DATA / "maps" / "course.json"), (a, *up(g, 4, 3)), (make_char("B"), 9, 5))

        async def t(app, pilot):
            await choose(app, pilot, "jump")
            assert app.board.aiming()
            shaded = app.board.shade_cells()
            assert up(g, 7, 3) in shaded and up(g, 5, 3) in shaded and up(g, 8, 3) not in shaded  # 5,3: a drop
            app.board.map_pick(up(g, 7, 3))
            await settled(pilot)
            assert app.aim == up(g, 7, 3)
            assert "distance 40%, precision 90%" in details(app)

        run_screen(chars, t)

    def test_looking_down(self, make_char):
        from fight_harness import settled  # noqa: PLC0415
        from test_fight import choose, on_map_in  # noqa: PLC0415

        g = R.load_map(str(paths.DATA / "maps" / "course.json"))
        a = make_char("A", SIX)
        chars = on_map_in(str(paths.DATA / "maps" / "course.json"), (a, *up(g, 4, 3)), (make_char("B"), 9, 5))

        async def t(app, pilot):
            await choose(app, pilot, "jump")
            assert up(g, 5, 3) in app.board.shade_cells()
            app.board.map_pick(up(g, 5, 3))
            await settled(pilot)
            assert app.aim == up(g, 5, 3)
            assert "drop: falls one level, 1d6, prone unless AGI against 8" in details(app)

        run_screen(chars, t)

    def test_out_of_reach(self, make_char):
        from fight_harness import settled  # noqa: PLC0415
        from test_fight import choose, on_map_in  # noqa: PLC0415

        g = R.load_map(str(paths.DATA / "maps" / "course.json"))
        a = make_char("A", SIX)
        chars = on_map_in(str(paths.DATA / "maps" / "course.json"), (a, *up(g, 4, 3)), (make_char("B"), 9, 5))

        async def t(app, pilot):
            await choose(app, pilot, "jump")
            app.board.map_pick(up(g, 9, 3))  # five cells away
            await settled(pilot)
            assert "too far" in details(app)
            before = app.session.state
            app.do_action(dry=False)
            await settled(pilot)
            assert app.session.state is before

        run_screen(chars, t)
