"""Attitudes in the editor (ai-attitudes): the creature and sheet forms' `attitude` select and the scenario
editor's preset field, on a copy of the fixture data (tests/test_editor.py's `data`).
"""

from __future__ import annotations

import json

import pytest
from textual.widgets import Select

from test_editor import data, drive, fewer_sims, make_app, open_scenario, owner, select_entry
from fight_harness import press, settled, until
import editor_harness as EH
from editor_harness import editor_app

__all__ = ["data", "fewer_sims"]


def test_making_a_creature_avoid(data):
    path = data / "common_creatures" / "creatures.json"

    async def test(app, pilot):
        o = owner(app, "creature", "Wolf")
        app.select_char(o)
        await settled(pilot)
        sel = app.char_rows["creature"]["attitude"].query_one(Select)
        assert sel.is_blank()
        sel.value = "avoiding"
        await settled(pilot)
        assert o.creature["attitude"] == "avoiding"
        await press(pilot, "ctrl+s")
        assert not o.source.dirty
        wolf = next(t for t in json.loads(path.read_text(encoding="utf-8"))["creatures"] if t["id"] == "wolf")
        assert wolf["attitude"] == "avoiding"
        sel.clear()
        await settled(pilot)
        assert "attitude" not in o.creature

    drive(editor_app(data), test)


@pytest.mark.tui_editor
def test_clearing_a_presets_attitude(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot)
        await select_entry(app, pilot, "fighters", 1)
        assert app.main.query_one("#ent-attitude-line").display
        sel = app.main.query_one("#ent-attitude", Select)
        sel.value = "follow"
        await until(pilot, lambda: doc.data["fighters"][1].get("attitude") == "follow")
        sel.clear()
        await until(pilot, lambda: "attitude" not in doc.data["fighters"][1])
        await press(pilot, "ctrl+s")
        await select_entry(app, pilot, "slots", 0)
        assert not app.main.query_one("#ent-attitude-line").display  # a slot is the player's: no attitude

    drive(make_app(data), test)
