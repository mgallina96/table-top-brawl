"""Peaceful places in the editor (peace-mode): the place form's `peace`, a preset's greeting and answers, and the
scenario placer's trigger zones. On test_editor's copies (`data`).
"""

from __future__ import annotations

import json

from widget_kinds import Input

from fights.present.editor import scenarios as PE_SCENARIOS
from editor_harness import editor_app
from test_editor import data, drive, make_app, open_scenario, select_entry  # noqa: F401  (fixtures)
from test_editor_worlds import open_world, select_at, wdoc
from fight_harness import press, settled, until


def on_disk(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_a_peaceful_place(data):
    path = data / "worlds" / "ashford.json"

    async def test(app, pilot):
        await open_world(app, pilot)
        await select_at(app, pilot, 1, (3, 2))  # the Anchor's door on the town
        app.main.query_one("#wd-peace").value = True
        await settled(pilot)
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(editor_app(data), test)
    assert on_disk(path)["places"][0]["peace"] is True

    async def back(app, pilot):
        await open_world(app, pilot)
        await select_at(app, pilot, 1, (3, 2))
        assert app.main.query_one("#wd-peace").value is True
        app.main.query_one("#wd-peace").value = False
        await settled(pilot)
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(editor_app(data), back)
    assert "peace" not in on_disk(path)["places"][0]


def test_a_greeting_and_its_answers(data):
    path = data / "scenarios" / "bar_brawl.json"

    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Bar Brawl")
        await select_entry(app, pilot, "fighters", 0)
        app.main.query_one("#ent-greet", Input).value = "Squeak?"
        await settled(pilot)
        app.main.query_one("#ent-answers", Input).value = "Shoo; Here, rat > fight"
        await settled(pilot)
        assert doc.data["fighters"][0]["greeting"] == {
            "text": "Squeak?",
            "choices": [{"text": "Shoo", "then": "end"}, {"text": "Here, rat", "then": "fight"}],
        }
        assert app.scenario_form.scenario_problems(doc)[0] == []
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    assert on_disk(path)["fighters"][0]["greeting"]["text"] == "Squeak?"


def test_the_answers_line():
    choices = PE_SCENARIOS.parse_answers("Just a beer; Nothing, we're off > leave ;  Make me >fight")
    assert choices == [
        {"text": "Just a beer", "then": "end"},
        {"text": "Nothing, we're off", "then": "leave"},
        {"text": "Make me", "then": "fight"},
    ]
    assert PE_SCENARIOS.answers_text(choices) == "Just a beer; Nothing, we're off > leave; Make me > fight"


def test_marking_a_trigger_zone(data):
    path = data / "scenarios" / "bar_brawl.json"

    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Bar Brawl")
        p = app.scenario_form.placer()
        p.focus()
        await settled(pilot)
        await press(pilot, "x")
        p.cursor = (1, 1)
        await press(pilot, "enter")
        p.cursor = (11, 3)
        await press(pilot, "enter")
        assert doc.data["triggers"] == [[1, 1, 11, 3]]
        await press(pilot, "ctrl+s")

    drive(editor_app(data), test)
    assert on_disk(path)["triggers"] == [[1, 1, 11, 3]]

    async def clear(app, pilot):
        doc = await open_scenario(app, pilot, "Bar Brawl")
        app.scenario_form.placer().focus()
        await settled(pilot)
        await press(pilot, "X")
        assert "triggers" not in doc.data
        await press(pilot, "ctrl+s")

    drive(editor_app(data), clear)
    assert "triggers" not in on_disk(path)
