"""Motion on the map (map-motion): the outcome's cells (`moved.path`, `pushed_from` / `pushed_to`, `landed_from`,
`line`, a terrain record's `at`), the frames build_animation() makes of them, map_text(frame=), and the fight
screen playing them (motion off by default, any key finishes, the auto-play delay after the animation, `Z`).

Sheets live in tmp_path; rolls are scripted; the screen tests use tiny timings (the map drawing's MOVE_STEP, FLY_STEP,
FLASH) and the harness's helpers (tests/fight_harness.py).
"""

from __future__ import annotations

import asyncio
import copy
import dataclasses
import json
import time
from pathlib import Path
from typing import ClassVar

import pytest

from fights import fight as F
from fights.present.fight import board as FM  # the module that draws the map pane
from fights.present.fight import keys as FK
from fights.present.fight import roster as FR
from fights.present.map import state as MS
from fights.present.map import draw as MD  # the module that reads the motion and callout constants
from fights.engine import events as EV
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import narration as N
from conftest import use_grid, Dice, ScriptedDice, common, initiative, Ground, made, rec
from fight_harness import HarnessFight, RecordingFight, fight_app, press, served_fights, settled, start, until

BAR = paths.MAPS / "bar.json"
PLATE_CELL = (20, 1)
NEW_KEYS = ("line", "pushed_from", "pushed_to", "landed_from", "fled_path")


def put(chars, cells, grid=None):
    """Place each fighter on its cell, in order (and save them)."""
    for i, (c, cell) in enumerate(zip(chars, cells, strict=True)):
        R.place_scene(c, cell, chars[:i], grid)
    for c in chars:
        c.session.save()
    return chars


def without_cells(out: EV.Outcome) -> EV.Outcome:
    """The outcome without the cells only the map's animation reads (the paths, the effects' cells)."""
    events = tuple(
        dataclasses.replace(e, path=())
        if isinstance(e, EV.Moved)
        else dataclasses.replace(e, at=None)
        if isinstance(e, EV.TerrainEffect)
        else e
        for e in out.events
    )
    return dataclasses.replace(out, events=events)


def walked(ev: dict, start, end, n: int) -> list:
    """The outcome's path, checked: n cells, one step each from `start`, ending on `end`, as move_path() found it."""
    path = [tuple(c) for c in ev["moved"]["path"]]
    assert len(path) == n and path[-1] == tuple(end)
    for p, q in zip([tuple(start), *path], path):
        assert R.cell_dist(p, q) == 1
    return path


def same_summary(ev: dict) -> None:
    assert N.summary(without_cells(ev.out)) == N.summary(ev.out) == ev["summary"]
    assert N.beat(without_cells(ev.out)) == ev["beat"]


@pytest.fixture
def ground(fight):
    return Ground(fight)


def bottle() -> dict:
    return {"name": "beer bottle", "tags": ["light", "throwable", "swingable", "breakable"]}


# =========================================================================== the outcome's cells


class TestRecord:
    def test_a_dash_records_its_path(self, make_char, ground):
        a, b = put([make_char("A"), make_char("B")], [(2, 4), (7, 4)])
        before = R.copy_fighters([a, b])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("close_in"), target=b, others=[a, b], to=(6, 4)), ScriptedDice()
            )
        )
        path = walked(ev, (2, 4), (6, 4), 4)  # the start left out, the end last
        assert path == R.move_path(before[0], (6, 4), before, budget=6)  # the engine's own way there
        same_summary(ev)
        anim = MD.build_animation(ev.out, before, [a, b], R.default_grid())
        assert [f.fighters["A"] for f in anim] == path
        assert {f.fighters["B"] for f in anim} == {(7, 4)}
        assert [f.duration for f in anim] == [MD.MOVE_STEP] * 4 and not any(f.flash for f in anim)  # auto: no roll

    def test_a_dash_on_the_bar_keeps_to_the_row(self, make_char, ground):
        """straight-paths: 4,8 -> 10,8 on the bar walks along row 8 (the search alone zigzags up to row 6)."""
        bar = R.load_map(str(BAR))
        a, b = put([make_char("A"), make_char("B")], [(4, 8), (11, 8)], bar)
        before = R.copy_fighters([a, b])
        use_grid(a.session, bar)
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("close_in"), target=b, others=[a, b], to=(10, 8)), ScriptedDice()
            )
        )
        row = [(x, 8) for x in range(5, 11)]
        assert walked(ev, (4, 8), (10, 8), 6) == row
        anim = MD.build_animation(ev.out, before, [a, b], bar)
        assert [f.fighters["A"] for f in anim] == row

    def test_a_free_move_then_a_jab(self, make_char, ground):
        a, b = put([make_char("A"), make_char("B")], [(2, 4), (6, 4)])
        before = R.copy_fighters([a, b])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b], to=(5, 4)),
                ScriptedDice({"attack": 9, "defense": 1, "damage": 2}),
            )
        )
        path = walked(ev, (2, 4), (5, 4), 3)
        assert ev["result"] == "crit"
        same_summary(ev)
        anim = MD.build_animation(ev.out, before, [a, b], R.default_grid())
        fades = len(MD.HIT_FADE)
        assert [f.fighters["A"] for f in anim] == [*path, *[(5, 4)] * (2 + fades)]  # arrived: ACT_BEAT, the hit
        hit = anim[-1 - fades]
        assert hit.flash == {(6, 4): MD.CRIT_BG} and hit.duration == MD.HIT_FLASH  # bright for a crit
        assert [f.flash for f in anim[-fades:]] == [{(6, 4): (MD.CRIT_BG, s)} for s in MD.HIT_FADE]  # then it fades

    def test_a_jab_then_a_move(self, make_char, ground):
        """The hit's flash first, then the step along `moved_after.path`."""
        a, b = put([make_char("A"), make_char("B")], [(3, 2), (4, 2)])
        before = R.copy_fighters([a, b])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b], then=(4, 1)),
                ScriptedDice({"attack": 9, "defense": 2, "damage": 3}),
            )
        )
        assert ev["result"] in ("hit", "crit") and ev["moved_after"]["path"] == [[4, 1]] and "moved" not in ev
        same_summary(ev)
        anim = MD.build_animation(ev.out, before, [a, b], R.default_grid())
        flash = next(i for i, f in enumerate(anim) if f.flash)
        step = next(i for i, f in enumerate(anim) if f.fighters["A"] == (4, 1))
        assert flash < step and anim[flash].fighters["A"] == (3, 2)

    def test_a_closing_step_is_one_cell(self, make_char, ground):
        a, b = put([make_char("A"), make_char("B")], [(2, 4), (4, 4)])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("tackle"), target=b, others=[a, b]),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )  # misses: stays next to B
        assert ev["result"] == "miss" and ev["moved"]["path"] == [[3, 4]]
        same_summary(ev)

    def test_a_throw_records_its_line(self, make_char, ground, fight):
        a, b = put([make_char("A"), make_char("B")], [(2, 4), (6, 4)])
        R.st(a)["holding"] = bottle()
        before = R.copy_fighters([a, b])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw_object"), target=b, others=[a, b]),
                ScriptedDice({"attack": 6, "defense": 4, "damage": 2}),
            )
        )
        assert ev["result"] == "hit" and ev["line"] == [[3, 4], [4, 4], [5, 4]]
        assert "moved" not in ev
        same_summary(ev)
        anim = MD.build_animation(ev.out, before, [a, b], R.default_grid(), tileset=None, objects=fight.state.ground)
        flight, hit = anim[:3], anim[3]
        glyph = MD.object_rule(None, bottle())["glyph"]
        assert [list(f.glyphs) for f in flight] == [[(3, 4)], [(4, 4)], [(5, 4)]]
        assert {f.glyphs[c][0] for f in flight for c in f.glyphs} == {glyph}
        assert {f.duration for f in flight} == {MD.FLY_STEP}
        assert hit.flash == {(6, 4): MD.HIT_BG} and len(anim) == 4 + len(MD.HIT_FADE)

    def test_a_miss_flies_and_doesnt_flash(self, make_char, ground, fight):
        a, b = put([make_char("A"), make_char("B")], [(2, 4), (6, 4)])
        R.st(a)["holding"] = bottle()
        before = R.copy_fighters([a, b])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw_object"), target=b, others=[a, b]),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert ev["result"] == "miss" and len(ev["line"]) == 3
        anim = MD.build_animation(ev.out, before, [a, b], R.default_grid(), tileset=None, objects=fight.state.ground)
        assert len(anim) == 3 and not any(f.flash for f in anim)

    def test_a_shot(self, make_char, ground):
        a, b = put([make_char("A"), make_char("B")], [(2, 4), (5, 4)])
        R.st(a)["holding"] = {"name": "sling", "tags": ["ranged"], "damage": "1d6"}
        before = R.copy_fighters([a, b])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shoot"), target=b, others=[a, b]),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert ev["line"] == [[3, 4], [4, 4]]
        same_summary(ev)
        anim = MD.build_animation(ev.out, before, [a, b], R.default_grid())
        assert [f.glyphs for f in anim] == [{(3, 4): MD.SHOT_GLYPH}, {(4, 4): MD.SHOT_GLYPH}]

    def test_no_line_next_to_them(self, make_char, ground):
        a, b = put([make_char("A"), make_char("B")], [(2, 4), (3, 4)])
        R.st(a)["holding"] = bottle()
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw_object"), target=b, others=[a, b]),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert "line" not in ev

    def test_a_push_slides(self, make_char, ground):
        a, b = put([make_char("A"), make_char("B")], [(3, 4), (4, 4)])
        before = R.copy_fighters([a, b])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b]),
                ScriptedDice({"attack": 6, "defense": 4}),
            )
        )
        assert (ev["pushed_from"], ev["pushed_to"]) == ([4, 4], [5, 4])
        same_summary(ev)
        anim = MD.build_animation(ev.out, before, [a, b], R.default_grid())
        assert anim[0].flash == {(4, 4): MD.HIT_BG} and anim[0].fighters["B"] == (4, 4)  # struck where they stood
        slide = anim[1 + len(MD.HIT_FADE) :]  # the flash fades where they were struck, then the push
        assert [f.fighters["B"] for f in slide] == [(5, 4)] and not slide[0].flash

    def test_a_push_into_the_wall_records_no_slide(self, make_char, ground):
        a, b = put([make_char("A"), make_char("B")], [(7, 4), (8, 4)])  # x 9 is the wall
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("shove"), target=b, others=[a, b]),
                ScriptedDice({"attack": 6, "defense": 4}),
            )
        )
        assert ev["push_blocked"] == 1 and "pushed_from" not in ev
        same_summary(ev)

    def test_a_throw_lands(self, make_char, ground):
        a, b = put([make_char("A"), make_char("B")], [(4, 4), (5, 4)])
        a.session.set_range(a, b, "clinch")
        before = R.copy_fighters([a, b])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("throw"), target=b, others=[a, b]),
                ScriptedDice({"attack": 6, "defense": 3, "damage": 3}),
            )
        )
        assert ev["landed_from"] == [5, 4] and ev["landed"] == [3, 4]  # behind the thrower
        same_summary(ev)
        anim = MD.build_animation(ev.out, before, [a, b], R.default_grid())
        assert anim[0].flash == {(5, 4): MD.HIT_BG}
        assert [f.fighters["B"] for f in anim[1 + len(MD.HIT_FADE) :]] == [(4, 4), (3, 4)]  # a straight slide (over the thrower)

    def test_a_drag_moves_the_pair(self, make_char, ground):
        a, b = put([make_char("A"), make_char("B")], [(4, 4), (5, 4)])
        a.session.set_range(a, b, "clinch")
        before = R.copy_fighters([a, b])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("drag"), target=b, others=[a, b], to=(2, 4)),
                ScriptedDice({"attack": 8, "defense": 2}),
            )
        )
        assert ev["moved"]["path"] == [[3, 4], [2, 4]] and R.position(b) == (3, 4)
        same_summary(ev)
        anim = MD.build_animation(ev.out, before, [a, b], R.default_grid())
        assert [(f.fighters["A"], f.fighters["B"]) for f in anim[:2]] == [((3, 4), (4, 4)), ((2, 4), (3, 4))]

    def test_fleeing_records_the_way_out(self, make_char, ground):
        a, b = put([make_char("A"), make_char("B")], [(4, 7), (7, 2)])  # the door is 4,9
        before = R.copy_fighters([a, b])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("flee"), target=b, others=[a, b], to=(4, 8)),
                ScriptedDice({"attack": 9, "defense": 1}),
            )
        )
        assert ev.get("fled") and R.position(a) is None
        assert ev["fled_path"] == [[4, 8]] and "moved" not in ev
        same_summary(ev)
        anim = MD.build_animation(ev.out, before, [a, b], R.default_grid())
        assert anim[0].fighters["A"] == (4, 8)

    def test_a_terrain_record_has_its_cell(self, make_char, ground):
        g = R.load_map(str(BAR))
        aida = put([make_char("Aida")], [(22, 1)], g)[0]
        before = R.copy_fighters([aida])
        use_grid(aida.session, g)
        ev = rec(
            aida.session.resolve(
                R.Command(actor=aida, action=common("wait"), others=[aida], to=PLATE_CELL),
                ScriptedDice({"cell_check": 1, "cell_damage": 2}),
            )
        )
        assert ev["terrain"][0]["at"] == list(PLATE_CELL) and ev["moved"]["path"][-1] == list(PLATE_CELL)
        same_summary(ev)
        anim = MD.build_animation(ev.out, before, [aida], g)
        assert anim[-1].flash == {PLATE_CELL: MD.TRAP_BG} and anim[-1].duration == MD.FLASH

    def test_a_self_action_without_a_move_shows_nothing(self, make_char, ground):
        a, b = put([make_char("A"), make_char("B")], [(2, 4), (6, 4)])
        before = R.copy_fighters([a, b])
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("guard"), others=[a, b]), ScriptedDice()))
        assert MD.build_animation(ev.out, before, [a, b], R.default_grid()) == []

    def test_a_long_move_at_the_same_speed(self):
        """Scenario "A long move at the same speed": 24 cells take 24 x MOVE_STEP, each step MOVE_STEP; 6 cells too."""
        ev = {
            "actor": "A",
            "target": None,
            "result": "auto",
            "moved": {"from": [0, 1], "to": [24, 1], "path": [[x, 1] for x in range(1, 25)]},
        }
        anim = MD.build_animation(made(**ev), {"A": (0, 1)}, [], R.default_grid())
        assert len(anim) == 24 and anim.duration == pytest.approx(24 * MD.MOVE_STEP) == pytest.approx(1.2)
        assert {f.duration for f in anim} == {MD.MOVE_STEP}
        six = {**ev, "moved": {**ev["moved"], "path": [[x, 1] for x in range(1, 7)]}}
        assert {f.duration for f in MD.build_animation(made(**six), {"A": (0, 1)}, [], R.default_grid())} == {
            MD.MOVE_STEP
        }

    def test_a_long_shot_takes_longer(self):
        """Scenario "A long shot takes longer": a 12-cell flight takes FLY_STEP x 8 longer than a 4-cell one."""

        def flight(n: int) -> float:
            cells = tuple((x, 1) for x in range(1, n + 1))
            out = EV.Outcome(actor="A", action="throw", target=None, result="miss", events=(EV.Flew(by="A", cells=cells),))
            return MD.build_animation(out, {"A": (0, 1)}, [], R.default_grid()).duration

        assert flight(12) - flight(4) == pytest.approx(8 * MD.FLY_STEP)

    def test_twice_as_fast(self):
        """Scenario "Twice as fast": at motion speed 2 each step of a 4-cell walk lasts MOVE_STEP / 2 (25 ms)."""
        ev = {
            "actor": "A",
            "target": None,
            "result": "auto",
            "moved": {"from": [0, 1], "to": [4, 1], "path": [[x, 1] for x in range(1, 5)]},
        }
        anim = MD.build_animation(made(**ev), {"A": (0, 1)}, [], R.default_grid(), speed=2)
        assert len(anim) == 4 and [f.duration for f in anim] == pytest.approx([MD.MOVE_STEP / 2] * 4)
        assert anim[0].duration == pytest.approx(0.025) and anim.speed == 2

    def test_the_speed_divides_every_duration(self, make_char, ground):
        """Every duration build_animation() lays is divided by the speed: the beat, the flash and its fade too."""
        ev = {
            "actor": "A",
            "target": "B",
            "action": "jab",
            "result": "hit",
            "moved": {"from": [0, 1], "to": [3, 1], "path": [[1, 1], [2, 1], [3, 1]]},
        }
        cells = {"A": (0, 1), "B": (4, 1)}
        slow = MD.build_animation(made(**ev), cells, [], R.default_grid())
        fast = MD.build_animation(made(**ev), cells, [], R.default_grid(), speed=1.5)
        assert len(slow) == len(fast) and any(f.duration == MD.ACT_BEAT for f in slow)
        assert [f.duration for f in fast] == pytest.approx([f.duration / 1.5 for f in slow])


# =========================================================================== drawing a frame


class TestFrames:
    def test_a_mover_is_drawn_on_the_frame_cell(self, make_char, ground):
        grid = R.default_grid()
        a, b = put([make_char("A"), make_char("B")], [(6, 4), (7, 4)])
        real = MD.map_text(grid, [a, b])
        frame = MD.Frame(0.1, {"A": (3, 4), "B": (7, 4)})
        drawn = MD.map_text(grid, [a, b], frame=frame)
        empty = MD.map_text(grid, [b])
        line = drawn.plain.split("\n")[4]
        assert line[6:8] == "A " and line[12:14] == empty.plain.split("\n")[4][12:14]  # their own cell: the floor
        assert drawn.plain.split("\n")[4][14:16] == "B "
        assert MD.map_text(grid, [a, b], frame=None) == real

    def test_glyphs_and_flashes(self, make_char, ground):
        grid = R.default_grid()
        a, b = put([make_char("A"), make_char("B")], [(2, 4), (6, 4)])
        frame = MD.Frame(0.1, {}, glyphs={(4, 4): ("x ", "bold")}, flash={(6, 4): MD.HIT_BG})
        drawn = MD.map_text(grid, [a, b], frame=frame, cursor=(6, 4))
        assert drawn.plain.split("\n")[4][8:10] == "x "
        styles = [str(s.style) for s in drawn.spans if s.start <= 4 * 21 + 12 < s.end]
        assert any(st.endswith(f"on {MD.HIT_BG}") for st in styles)  # over the selection

    def test_a_hit_fades_over_the_cells_own_background(self, make_char, ground):
        """A fading frame's flash, (colour, share), is that colour laid at the share over the cell as drawn without it:
        a flash, then the cell coming back, not a blink.
        """
        from rich.color import Color
        from rich.style import Style

        grid = R.default_grid()
        a, b = put([make_char("A"), make_char("B")], [(2, 4), (6, 4)])
        at = 4 * 21 + 12  # B's cell in the drawn text

        def bg(text):
            styles = [Style.parse(str(s.style)) for s in text.spans if s.start <= at < s.end]
            got = next((st.bgcolor for st in reversed(styles) if st.bgcolor is not None), None)
            return got.get_truecolor() if got is not None else None

        own = bg(MD.map_text(grid, [a, b], frame=MD.Frame(0.1, {}))) or Color.parse(MD.FADE_BASE).get_truecolor()
        top = Color.parse(MD.HIT_BG).get_truecolor()
        shades = []
        for share in MD.HIT_FADE:
            got = bg(MD.map_text(grid, [a, b], frame=MD.Frame(0.1, {}, flash={(6, 4): (MD.HIT_BG, share)})))
            assert got == tuple(round(u + (t - u) * share) for t, u in zip(top, own, strict=True))
            shades.append(got)
        assert shades[0] != shades[-1] and sorted(MD.HIT_FADE, reverse=True) == list(MD.HIT_FADE)  # fading out

    def test_the_dead_are_drawn_alive_until_the_end(self, make_char, ground):
        grid = R.default_grid()
        a, b = put([make_char("A"), make_char("B")], [(2, 4), (3, 4)])
        R.st(b)["hp"] = -30  # dead: buried, where they fell
        R.cleanup_scene([a, b])
        assert R.position(b) is None and R.st(b)["died_at"] == [3, 4]
        after = MD.map_text(grid, [a, b])
        assert any(str(s.style) == MD.DEAD_STYLE for s in after.spans)
        during = MD.map_text(grid, [a, b], frame=MD.Frame(0.1, {"A": (2, 4), "B": (3, 4)}))
        assert not any(str(s.style).startswith(MD.DEAD_STYLE) for s in during.spans)
        assert during.plain.split("\n")[4][6:8] == "B "


# =========================================================================== hidden traps


def plain_bar(tmp_path):
    data = json.loads(BAR.read_text(encoding="utf-8"))
    data["rows"] = [r.replace("p", ".") for r in data["rows"]]
    del data["legend"]["p"]
    path = tmp_path / "plain_bar.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return R.load_map(str(path))


class TestHiddenTraps:
    def test_an_animated_turn_past_the_plate_leaves_no_trace(self, make_char, ground, tmp_path):
        """A turn animated next to an unrevealed plate draws, frame by frame, as on the bar without one."""
        bar, plain = R.load_map(str(BAR)), plain_bar(tmp_path)
        drawn = []
        for g in (bar, plain):
            aida, bo = put([make_char("Aida"), make_char("Bo")], [(22, 2), (18, 2)], g)
            before = R.copy_fighters([aida, bo])
            use_grid(aida.session, g)
            ev = rec(
                aida.session.resolve(
                    R.Command(actor=aida, action=common("jab"), target=bo, others=[aida, bo], to=(19, 2)),
                    ScriptedDice({"attack": 6, "defense": 4, "damage": 2}),
                )
            )
            assert "terrain" not in ev and list(PLATE_CELL) not in ev["moved"]["path"]
            anim = MD.build_animation(ev.out, before, [aida, bo], g, tileset="dark")
            assert not any(MD.TRAP_BG in f.flash.values() for f in anim)
            for ts in ("dark", "ascii"):
                drawn.append([MD.map_text(g, [aida, bo], actor=aida, tileset=ts, frame=f) for f in anim])
        assert drawn[:2] == drawn[2:]

    def test_a_path_across_it_springs_it_and_then_it_flashes(self, make_char, ground, tmp_path):
        g = R.load_map(str(BAR))
        aida = put([make_char("Aida")], [(20, 2)], g)[0]
        assert R.unrevealed(g, PLATE_CELL)
        before = R.copy_fighters([aida])
        use_grid(aida.session, g)
        ev = rec(
            aida.session.resolve(
                R.Command(actor=aida, action=common("wait"), others=[aida], to=(20, 0)), ScriptedDice({"cell_check": 6})
            )
        )
        assert ev["moved"]["path"] == [list(PLATE_CELL), [20, 0]]  # over the plate to the back door
        assert not R.unrevealed(g, PLATE_CELL)  # sprung (jumped clear): revealed
        anim = MD.build_animation(ev.out, before, [aida], g)
        assert anim[-1].flash == {PLATE_CELL: MD.TRAP_BG}

    def test_the_ai_playouts_record_no_flash(self, make_char, ground):
        g = R.load_map(str(BAR))
        aida = put([make_char("Aida")], [(22, 1)], g)[0]
        use_grid(aida.session, g)
        _, ev = R.resolve(
            aida.session.state.ai_view(),
            R.Command(actor=aida, action=common("wait"), others=[], to=PLATE_CELL),
            ScriptedDice(),
        )
        ev = rec(ev)
        assert "terrain" not in ev and R.unrevealed(g, PLATE_CELL)


# =========================================================================== the fight screen


class App(HarnessFight):
    """The fight that keeps what it logged and every animation it played (with when it started and ended)."""

    def __init__(self, *args, **kw):
        self.logged: list[str] = []
        self.played: list[tuple[float, MD.Animation]] = []
        self.ended: list[float] = []
        super().__init__(*args, **kw)

    def log_line(self, text, style=""):
        self.logged.append(text)
        super().log_line(text, style)

    def after_turn(self, ev, actor):
        self.ended.append(self.harness.now)  # the harness's clock: the motion's frames fall due on it
        super().after_turn(ev, actor)


@pytest.fixture
def quick(monkeypatch):
    for name in ("MOVE_STEP", "FLY_STEP", "FLASH", "HIT_FLASH", "HIT_FADE_STEP"):
        monkeypatch.setattr(MD, name, 0.001)


@pytest.fixture
def slow(monkeypatch):
    """An animation that doesn't end on its own during the test."""
    for name in ("MOVE_STEP", "FLY_STEP", "FLASH", "HIT_FLASH", "HIT_FADE_STEP"):
        monkeypatch.setattr(MD, name, 30)


@pytest.fixture
def scene(make_char, ground):
    a, b = make_char("A", initiative=5), make_char("B", initiative=1)
    return put([a, b], [(2, 4), (7, 4)])


def acts(app) -> list[str]:
    return [x for x in app.logged if x.startswith("[ACT]")]


def run(app, test, *, init=(5, 5), rng=None, size=(180, 60)):
    app.dice = initiative(app.chars, init, otherwise=Dice(1)) if rng is None else rng
    real = MS.MapState.play  # the motion plays on the map's state (the presenter's; the widget draws it)

    def spy(view, anim, done=None):
        app.played.append((app.harness.now if app.harness else 0.0, MD.Animation(anim)))
        real(view, anim, done)

    async def go():
        async with app.run_test(size=size) as pilot:
            await start(app, pilot)
            await test(app, pilot)

    MS.MapState.play = spy
    try:
        asyncio.run(go())
    finally:
        MS.MapState.play = real
    return app


async def dash(app, pilot, to=(6, 4)):
    ol = app.query_one("#actions")
    ol.highlighted = ol.get_option_index("close_in")
    await settled(pilot)
    app.board.map_pick(to)
    await settled(pilot)
    assert app.action_id == "close_in" and app.dest == to


class TestScreen:
    def test_off_by_default(self, scene):
        assert fight_app(scene, "", None).motion is False

        async def t(app, pilot):
            await dash(app, pilot)
            await press(pilot, "x")
            assert acts(app) and app.played == [] and app.actor["name"] == "B"

        run(App(scene, "", None), t)

    def test_a_dash_plays_and_ends_on_the_real_state(self, scene, quick, monkeypatch):
        seen = []
        real = MD.map_text

        def spy(*a, **kw):
            seen.append(kw.get("frame"))
            return real(*a, **kw)

        monkeypatch.setattr(FM, "map_text", spy)  # the map pane draws through it

        async def t(app, pilot):
            await dash(app, pilot)
            await press(pilot, "x")
            view = app.part("map")
            await until(pilot, lambda: not view.playing and app.ended)
            await settled(pilot)
            ((_, anim),) = app.played
            path = [f.fighters["A"] for f in anim]
            assert len(path) == 4 and path[-1] == (6, 4)
            assert [f.fighters["A"] for f in seen if f is not None] == path
            assert seen[-1] is None and view.frame_now is None and app.actor["name"] == "B"  # the real state last
            assert R.position(app.by_name("A")) == (6, 4)

        run(App(scene, "", None, motion=True), t)

    def test_the_rosters_flash_is_the_maps(self, make_char, ground, quick, monkeypatch):
        """A hit: every frame that flashes the target's cell on the map draws the target's roster lines with that
        same flash (the map's frame timer redraws both); the roster is plain again once the motion is over.
        """
        a, b = make_char("A", initiative=5), make_char("B", initiative=1)
        put([a, b], [(2, 4), (3, 4)])
        drawn = []
        real = FR.RosterPanel.refresh_roster

        def spy(panel):
            real(panel)
            view = panel.fight.part("map")
            drawn.append((view.frame_now if view.playing else None, panel.fight.roster_flash))

        monkeypatch.setattr(FR.RosterPanel, "refresh_roster", spy)

        async def t(app, pilot):
            ol = app.query_one("#actions")
            ol.highlighted = ol.get_option_index("jab")
            await settled(pilot)
            app.dice = ScriptedDice({"attack": 9, "defense": 1, "damage": 2})
            drawn.clear()
            await press(pilot, "x")
            view = app.part("map")
            await until(pilot, lambda: not view.playing and app.ended)
            await settled(pilot)
            ((_, anim),) = app.played
            lit = [f for f in anim if MD.fighter_flash(f, R.fid(b))]
            assert len(lit) == 1 + len(MD.HIT_FADE)  # the hit, then its fading frames
            for f in lit:
                assert (f, {R.fid(b): f.flash[f.fighters[R.fid(b)]]}) in drawn  # drawn with that frame
            assert drawn[-1][1] == {} and not app.roster_flashed

        run(App([a, b], "", None, motion=True), t)

    def test_the_roster_draws_a_flash(self, make_char, ground):
        """roster_cards()'s `flash`: the fighter's card in the flash's colour; a fading one laid over the card's own
        background at its share (the actor's, or the theme's under a card with none), as the map fades it.
        """
        a, b = put([make_char("A"), make_char("B")], [(2, 4), (3, 4)])

        def bg_of(fid, flash):
            cards = FR.roster_cards(
                [a, b], ["A", "B"], a, sides=None, colors={}, palette=MD.palette_of(None),
                grid=R.default_grid(), flash=flash,
            )  # fmt: skip
            return next(c.background for c in cards if c.id == fid)

        mine = FR.ROSTER_BG[0]
        assert (bg_of("A", {}), bg_of("B", {})) == (mine, "")
        assert bg_of("B", {"B": MD.HIT_BG}) == MD.HIT_BG
        assert bg_of("B", {"B": (MD.HIT_BG, 0.45)}) == FR.fade_over(MD.HIT_BG, 0.45, FR.ROSTER_BASE)
        assert bg_of("A", {"A": (MD.HIT_BG, 0.45)}) == FR.fade_over(MD.HIT_BG, 0.45, mine)

    def test_a_key_finishes_it_and_still_does_its_job(self, scene, slow):
        async def t(app, pilot):
            await dash(app, pilot)
            await press(pilot, "x")
            view = app.part("map")
            assert view.playing and app.actor["name"] == "A" and len(acts(app)) == 1  # B's turn waits for it
            app.last_action["B"] = "jab"
            await press(pilot, "x")  # finishes the motion (B's turn begins), then acts for B
            assert not view.playing
            assert len(acts(app)) == 2 and "B tries: jab" in acts(app)[1]

        run(App(scene, "", None, motion=True), t)

    def test_a_click_finishes_it(self, scene, slow):
        async def t(app, pilot):
            await dash(app, pilot)
            await press(pilot, "x")
            view = app.part("map")
            assert view.playing
            await pilot.click("#status")
            await until(pilot, lambda: not view.playing and app.actor["name"] == "B")

        run(App(scene, "", None, motion=True), t)

    def test_dry_runs_are_not_animated(self, scene, quick):
        async def t(app, pilot):
            await dash(app, pilot)
            await press(pilot, "X")
            assert app.played == [] and any(x.startswith("[DRY RUN") for x in app.logged)

        run(App(scene, "", None, motion=True), t)

    def test_not_with_the_map_hidden(self, scene, quick):
        async def t(app, pilot):
            await dash(app, pilot)
            app.screen_told("", ["mappane"])  # the page hid it
            await settled(pilot)
            assert not app.board.animates()
            app.action_act()
            await settled(pilot)
            assert acts(app) and app.played == [] and app.actor["name"] == "B"

        run(App(scene, "", None, motion=True), t)

    def test_the_ai_waits_for_the_motion(self, scene, monkeypatch):
        """B (AI-played) is resolved no earlier than A's animation plus the delay after A's turn was resolved."""
        monkeypatch.setattr(MD, "MOVE_STEP", 0.06)
        monkeypatch.setattr(MD, "FLASH", 0.06)
        monkeypatch.setattr(MD, "HIT_FLASH", 0.06)
        monkeypatch.setattr(MD, "HIT_FADE_STEP", 0.001)
        resolved = []
        real = R.step

        def spy(*a, **kw):
            out = real(*a, **kw)
            resolved.append((app.harness.now, out[1].actor))
            return out

        monkeypatch.setattr(R, "step", spy)
        app = App(scene, "", None, motion=True, auto={"B"}, delay=0.2)

        async def t(app, pilot):
            await dash(app, pilot)
            await press(pilot, "x")
            await until(pilot, lambda: [n for _, n in resolved] == ["A", "B"], timeout=10)
            (t0, anim), *_ = app.played
            assert anim.duration == pytest.approx(0.24)
            assert app.ended[0] >= t0 + anim.duration
            assert resolved[1][0] - resolved[0][0] >= anim.duration + app.delay

        run(app, t)

    def test_step_finishes_and_plays(self, scene, slow):
        async def t(app, pilot):
            app.auto_paused = True
            await dash(app, pilot)
            await press(pilot, "x")
            view = app.part("map")
            assert view.playing
            await pilot.press("full_stop")
            await until(pilot, lambda: len(acts(app)) == 2, timeout=10)
            assert acts(app)[1].startswith("[ACT] B")

        run(App(scene, "", None, motion=True, auto={"B"}), t)

    def test_the_more_list_toggles_it(self, scene):
        async def t(app, pilot):
            assert not app.motion and "motion" not in app.sub_title
            await press(pilot, "ctrl+k", "m")
            assert app.motion and "Motion: on" in app.logged and "motion off" not in app.sub_title
            await press(pilot, "ctrl+k", "m")
            assert not app.motion and app.logged[-1] == "Motion: off" and app.sub_title.endswith("motion off")

        run(App(scene, "", None), t)

    def test_it_is_on_the_more_list_and_not_the_footer(self):
        b = next(b for b in dict(FK.KEY_GROUPS)["More"] if b.action == "toggle_motion")
        assert b.key == "ctrl+k m" and not b.show

    def test_main_passes_motion(self, scene, monkeypatch, tmp_path):
        apps = []
        served_fights(monkeypatch, apps)  # the fight main() would serve, not started
        for argv, want in (([], True), (["--motion", "off"], False), (["--motion", "on"], True)):
            monkeypatch.setattr(
                "sys.argv",
                [
                    "fight.py",
                    *[c["_path"] for c in scene],
                    "--no-log",
                    "--auto-place",
                    "--map",
                    str(R.default_map_path()),
                    *argv,
                ],
            )
            assert F.main() == 0
            assert apps[-1].motion is want


# --------------------------------------------------------------------------- follow-camera: what the camera keeps in view
class TestFocus:
    ROOM: ClassVar[dict] = {"w": 20, "h": 10}

    def test_the_actor_and_the_target(self):
        """Each frame's box holds both, wherever they are in it, and a big one's whole footprint."""
        frames = [MD.Frame(0.1, {"a": (1, 2), "b": (6, 4)}), MD.Frame(0.1, {"a": (3, 2), "b": (6, 4)})]
        assert MD.focus_of(frames, {"b": 2}, self.ROOM) == ((1, 2, 7, 4), (3, 2, 5, 4))

    def test_what_the_action_strikes_from_the_start(self):
        """The cells an action flies to or flashes are in view from the first frame, and no more once they are over; a
        trap's flash after it only as it shows.
        """
        a = {"a": (1, 1)}
        frames = [
            MD.Frame(0.1, a, phase=MD.MOVE),
            MD.Frame(0.1, a, flash={(8, 1): "red"}, phase=MD.ACT),
            MD.Frame(0.1, a, phase=MD.AFTER),
            MD.Frame(0.1, a, flash={(1, 5): "red"}, phase=MD.AFTER),
        ]
        assert MD.focus_of(frames, {}, self.ROOM) == ((1, 1, 8, 1), (1, 1, 8, 1), (1, 1, 1, 1), (1, 1, 1, 5))

    def test_two_levels_seen_from_above(self):
        """A box is in a level's cells: a fighter upstairs counts where they stand over the floor."""
        frames = [MD.Frame(0.1, {"a": (1, 2), "b": (3, 2 + 11)})]
        assert MD.focus_of(frames, {}, {**self.ROOM, "levels": 2}) == ((1, 2, 3, 1),)

    def test_a_built_turn_has_one_a_frame(self, make_char, ground):
        chars = [make_char("A"), make_char("B")]
        put(chars, [(1, 1), (2, 1)])
        ev = EV.Outcome(actor=R.fid(chars[0]), target=R.fid(chars[1]), action="jab", result="miss")
        assert not MD.build_animation(ev, chars, chars, self.ROOM)
        beat = MD.moment(ev, chars, chars, self.ROOM, 2.0)
        assert [f.duration for f in beat] == [MD.ACT_BEAT / 2]
        assert beat.focus == ((1, 1, 2, 1),)
        assert not MD.moment(dataclasses.replace(ev, target=None), chars, chars, self.ROOM)
