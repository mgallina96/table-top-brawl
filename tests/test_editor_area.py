"""editor.py (area-actions): an action's `target: area` and its Area section in the action form, `range` hidden for
an area, and the lint's refusal of a step an area can't carry. Driven headless on copies in tmp_path (test_editor's
`data` fixture)."""

from __future__ import annotations

import json

import pytest
from textual.widgets import Input, Select, Static

from test_editor import common_file, data, drive, fewer_sims, make_app, pick  # noqa: F401  (fixtures)
from fight_harness import press, settled
import editor_harness as EH
from editor_harness import editor_app



def problems_text(app) -> str:
    return str(app.main.query_one("#problems", Static).render())


def test_a_new_sweep(data):
    async def test(app, pilot):
        a = await pick(app, pilot, "jab")
        app.rows["target"].query_one(Select).value = "area"
        await settled(pilot)
        assert a["target"] == "area" and a["area"] == {"shape": "around", "size": 1} and "range" not in a
        assert not app.rows["range"].display and app.rows["area.shape"].display
        assert not app.rows["area.aim_range"].display  # an around has no aim
        app.rows["area.size"].query_one(Input).value = "1"
        await settled(pilot)
        await press(pilot, "ctrl+s")
        assert not app.owner.source.dirty, (problems_text(app), app.screen, [n.message for n in app._notifications])

    drive(editor_app(data), test)
    jab = next(a for a in json.loads(common_file(data).read_text(encoding="utf-8"))["actions"] if a["id"] == "jab")
    assert jab["target"] == "area" and jab["area"] == {"shape": "around", "size": 1} and "range" not in jab


def test_a_burst_gets_its_aim_range(data):
    async def test(app, pilot):
        a = await pick(app, pilot, "jab")
        app.rows["target"].query_one(Select).value = "area"
        await settled(pilot)
        app.rows["area.shape"].query_one(Select).value = "burst"
        await settled(pilot)
        assert a["area"]["aim_range"] == 6 and app.rows["area.aim_range"].display
        app.rows["target"].query_one(Select).value = "opponent"
        await settled(pilot)
        assert "area" not in a and a["range"] == ["striking", "clinch"]  # the range comes back

    drive(editor_app(data), test)


def test_a_grab_in_an_area(data):
    async def test(app, pilot):
        a = await pick(app, pilot, "grab")
        assert any(s["step"] == "clinch" for s in a["on_hit"])
        app.rows["target"].query_one(Select).value = "area"
        await settled(pilot)
        assert "clinch: can't be in an area action" in problems_text(app)
        await press(pilot, "ctrl+s")
        assert app.owner.source.dirty  # refused

    drive(editor_app(data), test)
