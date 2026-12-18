"""Fighter size on the fight screen (fighter-size): a big fighter drawn as a block on the map and targeted from any of
its cells, and the placement screen's footprint. The fight screen through tests/test_fight.py's helpers; the editor's side is
tests/test_editor_size.py.
"""

from __future__ import annotations

import asyncio
import json

import pytest
from widget_kinds import MapView
from conftest import ScriptedDice, always
from fights.present.map import draw as PM_DRAW
from fights.present.fight import screens as FD
from fights.present import scenario as FSC
from fights.present.presenter import KeysPresenter
from fights.engine import resolve as R
from test_fight import RecordingApp, cell_style, cell_text, on_map
from fight_harness import press, settled, start, until


# =========================================================================== the fight map


def test_the_cyclops_on_the_map(make_char):
    """A large cyclops at 5,5: cells 5,5 to 6,6 in its colours, its label on 5,5, a block on the others."""
    cy = make_char("Cyclops", size="large", side="monsters")
    a = make_char("A")
    on_map((cy, 5, 5), (a, 2, 2))
    g = R.default_grid()
    text = PM_DRAW.map_text(g, [cy, a], sides={}, colors={"monsters": "#ff0000"})
    assert cell_text(text, g, 5, 5) == "Cy"
    for x, y in ((6, 5), (5, 6), (6, 6)):
        assert cell_text(text, g, x, y) == PM_DRAW.FOOT_GLYPH * 2
        assert "#ff0000" in cell_style(text, g, x, y)
    assert "#ff0000" in cell_style(text, g, 5, 5)


def test_the_cursor_on_any_cell_targets_it(make_char):
    a, cy = make_char("A", initiative=5), make_char("Cyclops", size="large", initiative=1)
    on_map((a, 2, 2), (cy, 5, 5))
    app = RecordingApp([a, cy], "", None)
    app.dice = ScriptedDice({"initiative": always(5)})

    async def t(app, pilot):
        app.actions.set_target(None)
        await settled(pilot)
        app.actions.map_target((6, 6))  # the cyclops's bottom-right cell
        await settled(pilot)
        assert app.target_id == R.fid(cy)
        assert "Cyclops" in app.board.describe_cell((6, 6))

    async def go():
        async with app.run_test(size=(180, 60)) as pilot:
            await start(app, pilot)
            await t(app, pilot)

    asyncio.run(go())


def test_placing_the_cyclops(make_char, tmp_path):
    """The placement cursor on 7,2 for a cyclops with a wall at 8,3: the footprint shows refused, Enter says why."""
    rows = ["." * 12] * 8
    rows = [*rows[:3], "........#...", *rows[4:]]
    path = tmp_path / "room.json"
    path.write_text(json.dumps({"name": "Room", "rows": rows, "legend": {
        "#": {"name": "the wall", "tags": ["wall"], "blocks": True}}}), encoding="utf-8")  # fmt: skip
    cy, a = make_char("Cyclops", size="large", initiative=5), make_char("A", initiative=1)
    app = RecordingApp([cy, a], "", None, placement=True, map_path=str(path))
    app.dice = ScriptedDice({"initiative": always(5)})

    async def t(app, pilot):
        await until(pilot, lambda: isinstance(app.screen, FD.Placement))
        screen = app.screen
        assert screen.current is cy
        view = screen.query_one("#placemap", MapView)
        assert (7, 2) in view.shade  # the cursor may go there: the refusal is said
        view.cursor = (7, 2)
        marks = screen.footprint(cy)
        assert set(marks) == {(8, 2), (7, 3), (8, 3)} and all("red" in s for _, s in marks.values())
        await press(pilot, "enter")
        assert R.position(cy) is None
        assert "cell 8,3 blocks (the wall)" in str(screen.query_one("#placemsg").render())
        view.cursor = (2, 2)
        assert all("green" in s for _, s in screen.footprint(cy).values())
        await press(pilot, "enter")
        assert R.position(cy) == (2, 2)

    async def go():
        async with app.run_test(size=(180, 60)) as pilot:
            await start(app, pilot, screen=FD.Placement)
            await t(app, pilot)

    asyncio.run(go())
