"""fight.py (area-actions): aiming an area action with the map, the area shaded with whom it catches marked (allies
in the warning colour), the details' odds, a refused aim, and acting with the aim. Driven headless (test_fight's
`drive()`), the dice scripted by name."""

from __future__ import annotations

import copy

import pytest
from textual.widgets import Static

from conftest import ScriptedDice, status
from fights.engine import events as EV
from fights.engine import resolve as R
from fights.ui import mapview as MV
from test_fight import choose, drive, on_map
from fight_harness import settled, until

pytestmark = pytest.mark.tui_fight

MOLOTOV = {"name": "molotov", "tags": ["light", "throwable", "breakable", "molotov"], "damage": "1d4",
           "inflicts": ["burning"]}  # fmt: skip


def details(app) -> str:
    return str(app.query_one("#detail", Static).render())


def trio(make_char, a_at=(2, 5)):
    a = make_char("A", side="red", starting_status=status(holding=copy.deepcopy(MOLOTOV)))
    b, c = make_char("B", side="blue"), make_char("C", side="red")
    return on_map((a, *a_at), (b, 5, 5), (c, 6, 6))


def test_aiming_the_firebomb(make_char):
    chars = trio(make_char)

    async def t(app, pilot):
        await choose(app, pilot, "lob_firebomb")
        assert app.board.aiming()
        app.board.map_pick((5, 5))
        await settled(pilot)
        assert app.aim == (5, 5)
        cells, caught = app.board.area_preview()
        assert set(cells) == {(x, y) for x in (4, 5, 6) for y in (4, 5, 6)}
        assert [R.fid(c) for c in caught] == ["B", "C"]
        look = app.board.map_overlay(app.actor, app.chars)
        assert look((6, 6)).tint == MV.AREA_WARN and look((5, 5)).tint == MV.AREA_FOE
        assert look((4, 4)).tint == MV.AREA_BG
        text = details(app)
        assert "B (foe):" in text and "C (ally):" in text and "to be hit" in text

    drive(chars, t, init=(9, 1, 1))


def test_out_of_reach_on_the_map(make_char):
    # the arena is 10 cells wide: 7 cells away is the farthest it has, still past the aim_range of 6
    chars = trio(make_char, a_at=(1, 1))
    R.place_scene(chars[1], (8, 8), [chars[0], chars[2]])
    chars[1].session.save()

    async def t(app, pilot):
        await choose(app, pilot, "lob_firebomb")
        app.board.map_pick((8, 8))
        await settled(pilot)
        assert "too far to aim" in details(app)
        before = app.session.state
        app.do_action(dry=False)
        await settled(pilot)
        assert app.session.state is before  # nothing was played
        assert any("too far to aim" in m for m, _ in app.notes)

    drive(chars, t, init=(9, 1, 1))


def test_acting_sends_the_aim(make_char):
    chars = trio(make_char)

    async def t(app, pilot):
        await choose(app, pilot, "lob_firebomb")
        app.board.map_pick((5, 5))
        await settled(pilot)
        app.dice = ScriptedDice({"attack": 9, "defense:B": 1, "defense:C": 9, "damage": 2}, otherwise=1, spare=True)
        app.do_action(dry=False)
        await until(pilot, lambda: R.has(app.by_id("B"), "burning"))
        assert not R.has(app.by_id("C"), "burning")

    drive(chars, t, init=(9, 1, 1))


def test_an_around_shows_its_area_at_once(make_char):
    a = make_char("A", side="red")
    b = make_char("B", side="blue")
    chars = on_map((a, 4, 4), (b, 5, 4))

    async def t(app, pilot):
        await choose(app, pilot, "sweep")
        assert not app.board.aiming()
        cells, caught = app.board.area_preview()
        assert len(cells) == 8 and [R.fid(c) for c in caught] == ["B"]
        assert "B (foe):" in details(app)

    drive(chars, t, init=(9, 1))
