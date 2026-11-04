"""Fighter size in the editor (fighter-size): the sheet and creature forms' `size` field and the action form's size
requirements, on a copy of the fixture data (tests/test_editor.py's `data`).
"""

from __future__ import annotations

import json

import pytest
from textual.widgets import Select

from test_editor import common_file, data, drive, fewer_sims, make_app, owner, pick
from fight_harness import press, settled
import editor_harness as EH
from editor_harness import editor_app


# =========================================================================== the editor


def test_making_a_giant(data):
    def creature_file():
        return data / "common_creatures" / "creatures.json"

    before = json.loads(creature_file().read_text(encoding="utf-8"))

    async def test(app, pilot):
        o = owner(app, "creature", "Wolf")
        app.select_char(o)
        await settled(pilot)
        rows = app.char_rows["creature"]
        assert rows["size"].query_one(Select).value == "medium"
        rows["size"].query_one(Select).value = "huge"
        await settled(pilot)
        assert o.creature["size"] == "huge"
        await press(pilot, "ctrl+s")
        assert not o.source.dirty
        after = json.loads(creature_file().read_text(encoding="utf-8"))
        wolf = next(t for t in after["creatures"] if t["id"] == "wolf")
        old = next(t for t in before["creatures"] if t["id"] == "wolf")
        assert wolf["size"] == "huge" and {k: v for k, v in wolf.items() if k != "size"} == old
        rows["size"].query_one(Select).value = "medium"
        await settled(pilot)
        assert "size" not in o.creature
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    assert json.loads(creature_file().read_text(encoding="utf-8")) == before


def test_a_stomp_for_the_big(data):
    async def test(app, pilot):
        a = await pick(app, pilot, "cross")
        row = app.rows["requires.self_size"]
        next(s for s in row.query(Select) if s.name == "min").value = "large"
        app.rows["requires.target_vs_self"].query_one(Select).value = "smaller"
        await settled(pilot)
        assert a["requires"]["self_size"] == {"min": "large"} and a["requires"]["target_vs_self"] == "smaller"
        await press(pilot, "ctrl+s")
        assert not app.owner.source.dirty
        next(s for s in row.query(Select) if s.name == "min").clear()
        await settled(pilot)
        assert "self_size" not in a["requires"]

    drive(editor_app(data), test)
    saved = next(a for a in json.loads(common_file(data).read_text(encoding="utf-8"))["actions"] if a["id"] == "cross")
    assert saved["requires"]["self_size"] == {"min": "large"} and saved["requires"]["target_vs_self"] == "smaller"
