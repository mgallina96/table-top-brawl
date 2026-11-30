"""The scenario form's `finish` objective (obstacle-courses, the `editor` spec): a finish line marked with `z`, a
sideless race with a count. Driven headless on copies in tmp_path (test_editor's `data` fixture), the alley's dogs.
"""

from __future__ import annotations

import json

import pytest

from editor_harness import editor_app
from fight_harness import click, press, until
from test_editor import data, drive, open_scenario, placer_at  # noqa: F401  (fixtures)
from test_editor_rules import field, problems_text


pytestmark = pytest.mark.tui_editor


def saved(d) -> dict:
    return json.loads((d / "scenarios" / "dogs_in_the_alley.json").read_text(encoding="utf-8"))


async def a_finish_line(app, pilot) -> tuple:
    doc = await open_scenario(app, pilot, "Dogs in the Alley")
    await click(pilot, "#add-objective")
    i = len(doc.data["objectives"]) - 1
    field(app, "ob-side").value = "players"
    await until(pilot, lambda: doc.data["objectives"][i]["side"] == "players")
    field(app, "ob-type").value = "finish"
    await until(pilot, lambda: doc.data["objectives"][i]["type"] == "finish")
    p = await placer_at(app, pilot, (30, 3))
    await press(pilot, "z", "enter")
    p.cursor = (31, 4)
    await press(pilot, "enter")
    return doc, i


def test_a_finish_line(data):
    async def test(app, pilot):
        doc, i = await a_finish_line(app, pilot)
        assert doc.data["objectives"][i] == {"type": "finish", "side": "players", "zone": [30, 3, 31, 4]}
        await until(pilot, lambda: "no problems" in problems_text(app))
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    assert saved(data)["objectives"][-1] == {"type": "finish", "side": "players", "zone": [30, 3, 31, 4]}


def test_a_race_for_everyone(data):
    async def test(app, pilot):
        doc, i = await a_finish_line(app, pilot)
        field(app, "ob-side").value = ""
        await until(pilot, lambda: "side" not in doc.data["objectives"][i])
        field(app, "ob-count").value = "1"
        await until(pilot, lambda: doc.data["objectives"][i].get("count") == 1)
        await until(pilot, lambda: "no problems" in problems_text(app))
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    assert saved(data)["objectives"][-1] == {"type": "finish", "zone": [30, 3, 31, 4], "count": 1}
