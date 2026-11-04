"""The editor's arcs (the arcs change), from the editor spec's scenarios: placing the story, a step left out; and the
campaign form's deadline and `late` result.

Driven headless on test_editor's copies in tmp_path (`data`): the fixtures' Ashford (its one place `anchor`), with a
three-step Night Shift written into the copies' campaigns folder.
"""

from __future__ import annotations

import json

import pytest
from textual.widgets import Input, Select, Static

from editor_harness import editor_app
from fight_harness import settled, until
from test_editor import data, drive, make_app  # noqa: F401  (fixtures)
from test_editor_worlds import open_world, type_in, wdoc

NIGHT = {
    "name": "Night Shift",
    "party": {"size": 2},
    "start": "alley",
    "steps": [
        {"id": "alley", "scenario": "Dogs in the Alley", "next": [{"result": "win", "go": "park"}, {"go": "home"}]},
        {
            "id": "park",
            "scenario": "Wolves in the Park",
            "deadline": 2,
            "next": [{"result": "win", "go": "mezzanine"}, {"result": "late", "go": "home"}, {"go": "home"}],
        },
        {"id": "mezzanine", "scenario": "Bar Brawl", "next": [{"result": "win", "go": "dawn"}, {"go": "home"}]},
    ],
    "endings": [{"id": "dawn", "result": "win", "text": "Dawn."}, {"id": "home", "result": "lose", "text": "Home."}],
}


@pytest.fixture
def night(data):
    (data / "campaigns" / "night_shift.json").write_text(json.dumps(NIGHT), encoding="utf-8")
    return data


def place_select(app, sid: str) -> Select:
    """Step `sid`'s place choice (the old `arcplace:<sid>`: the presenter's `wd-arcplace-<sid>`)."""
    return app.main.query_one(f"#wd-arcplace-{sid}")


async def new_arc(app, pilot, steps=("alley", "park", "mezzanine")) -> None:
    """+ arc on Night Shift, its id night_shift, a place for each of `steps`."""
    app.world_form.add_arc()
    await settled(pilot)
    app.main.query_one("#wd-acampaign", Select).value = "night_shift"
    await until(pilot, lambda: len(app.main.query("#wd-aplaces .wdarcplace")) == 3, what="the step rows")
    await type_in(pilot, app.main.query_one("#wd-aid", Input), "night_shift")
    for sid in steps:
        place_select(app, sid).value = "anchor"
        await settled(pilot)


def test_placing_the_story(night):
    path = night / "worlds" / "ashford.json"

    async def test(app, pilot):
        doc = await open_world(app, pilot)
        await new_arc(app, pilot)
        assert app.world_form.world_problems(doc)[0] == []
        app.action_save()
        await until(pilot, lambda: not wdoc(app).source.dirty)

    drive(editor_app(night), test)
    arcs = json.loads(path.read_text(encoding="utf-8"))["arcs"]
    assert arcs == [
        {
            "id": "night_shift",
            "campaign": "night_shift",
            "places": {"alley": "anchor", "park": "anchor", "mezzanine": "anchor"},
        }
    ]


def test_a_step_left_out(night):
    path = night / "worlds" / "ashford.json"
    before = path.read_text(encoding="utf-8")

    async def test(app, pilot):
        doc = await open_world(app, pilot)
        await new_arc(app, pilot, steps=("alley", "park"))
        assert "arcs: night_shift: step 'mezzanine' has no place" in app.world_form.world_problems(doc)[0]
        app.world_form.show_world_problems()
        await until(
            pilot, lambda: "has no place" in str(app.query_one("#problems", Static).render()), what="the problems pane"
        )
        app.action_save()
        await settled(pilot)
        assert wdoc(app).source.dirty

    drive(editor_app(night), test)
    assert path.read_text(encoding="utf-8") == before


def test_the_campaign_forms_deadline_and_late(night):
    path = night / "campaigns" / "night_shift.json"

    async def test(app, pilot):
        doc = next(d for d in app.campaigns if d.name == "Night Shift")
        form = app.campaign_form
        form.select_campaign(doc)
        await settled(pilot)
        form.query_one("#cp-step", Select).value = "1"
        await settled(pilot)
        assert form.query_one("#cp-deadline", Input).value == "2"
        results = [w.value for w in form.query("#cp-next Select") if (w.id or "").startswith("cp-nextresult")]
        assert results == ["win", "late", "any"]
        form.query_one("#cp-deadline", Input).value = "3"
        await settled(pilot)
        app.action_save()
        await until(pilot, lambda: not doc.source.dirty)

    drive(editor_app(night), test)
    assert json.loads(path.read_text(encoding="utf-8"))["steps"][1]["deadline"] == 3


def test_a_campaign_named_by_its_name_stays_saved(night):
    """An arc naming its campaign by name ("Night Shift"), as Harbor County does: opening the world changes nothing."""
    path = night / "worlds" / "ashford.json"
    world = json.loads(path.read_text(encoding="utf-8"))
    world["arcs"] = [
        {
            "id": "night_shift",
            "campaign": "Night Shift",
            "places": {"alley": "anchor", "park": "anchor", "mezzanine": "anchor"},
        }
    ]
    path.write_text(json.dumps(world), encoding="utf-8")

    async def test(app, pilot):
        await open_world(app, pilot)
        await until(pilot, lambda: len(app.main.query("#wd-aplaces .wdarcplace")) == 3, what="the step rows")
        await settled(pilot)
        assert app.main.query_one("#wd-acampaign", Select).value == "night_shift"
        assert not wdoc(app).source.dirty
        assert wdoc(app).data["arcs"][0]["campaign"] == "Night Shift"

    drive(editor_app(night), test)
