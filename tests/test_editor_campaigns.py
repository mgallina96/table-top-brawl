"""editor.py (scenario-campaigns): the Campaigns section and its form, from the editor spec's scenarios (branching
on a flag, a dead end refused), a campaign opened and saved unchanged, and New / Copy / Delete. Driven headless on
copies in tmp_path (test_editor's `data` fixture: the fixtures' campaigns and scenarios, plus a boss scenario and a
branching campaign written here). On the presenter harness (`tests/editor_harness.py`): no app starts.
"""

from __future__ import annotations

import json

import pytest
from widget_kinds import Input, Select

from fights.present.editor import campaigns as PE_CAMPAIGNS
from fights.engine import paths
from fights.present.editor import cpform as PE_CPFORM
from editor_harness import editor_app
from fight_harness import press, settled, until
from test_editor import data, drive, fewer_sims, notes  # noqa: F401  (fixtures)
from editor_harness import tree_label, tree_labels


def write(path, data_) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data_, indent=2) + "\n", encoding="utf-8")


@pytest.fixture
def night(data):
    """A boss scenario beside the fixtures' and a campaign over it: the alley, then the rooftop or the warehouse."""
    sc = json.loads((paths.DATA / "scenarios" / "dogs_in_the_alley.json").read_text(encoding="utf-8"))
    sc["name"] = "Boss Alley"
    sc["fighters"][0]["id"] = "boss"
    write(data / "scenarios" / "boss_alley.json", sc)
    camp = {
        "name": "Branch Night",
        "party": {"size": 2},
        "start": "alley",
        "steps": [
            {
                "id": "alley",
                "scenario": "boss_alley",
                "next": [{"result": "win", "go": "warehouse"}, {"go": "captured"}],
            },
            {"id": "rooftop", "scenario": "boss_alley", "next": [{"go": "free"}]},
            {"id": "warehouse", "scenario": "boss_alley", "next": [{"go": "free"}]},
        ],
        "endings": [
            {"id": "free", "result": "win", "text": "Out."},
            {"id": "captured", "result": "lose", "text": "In."},
        ],
    }
    write(data / "campaigns" / "branch_night.json", camp)
    return data


def cdoc(app, name="Branch Night"):
    return next(d for d in app.campaigns if d.name == name)


async def open_campaign(app, pilot, name="Branch Night"):
    doc = cdoc(app, name)
    app.campaign_form.select_campaign(doc)
    await settled(pilot)
    return doc


def row(app, box: str, i: int):
    return app.main.query(f"#{box} .cprow")[i]


async def type_in(pilot, box: Input, text: str) -> None:
    box.value = text
    await settled(pilot)


def test_the_campaigns_section(night):
    async def test(app, pilot):
        assert tree_label(app, "group:campaign") == "Campaigns" and tree_labels(app, "group:campaign") == [
            "Branch Night",
            "Fixture Night",
        ]
        doc = await open_campaign(app, pilot)
        assert app.mode == "campaign" and app.main.query_one("#forms").current == "form-campaign"
        assert app.main.query_one("#cp-name", Input).value == "Branch Night"
        assert app.main.query_one("#cp-size", Input).value == "2"
        assert app.main.query_one("#cp-start", Select).value == "alley"
        assert app.main.query_one("#cp-sid", Input).value == "alley"
        assert str(app.main.query_one("#cp-scenario").label) == "Boss Alley"
        assert len(app.main.query("#cp-next .cprow")) == 2
        assert len(app.main.query("#cp-endings .cprow")) == 2
        assert json.loads(app.main.query_one("#json").text) == doc.data

    drive(editor_app(night), test)


def test_branching_on_a_flag(night):
    path = night / "campaigns" / "branch_night.json"

    async def test(app, pilot):
        await open_campaign(app, pilot)
        form = app.campaign_form
        form.add_set()
        await settled(pilot)
        flag, when = row(app, "cp-sets", 0).query(Input)
        await type_in(pilot, flag, "boss_spared")
        await type_in(pilot, when, "alive: boss")
        form.add_next()
        await settled(pilot)
        await until(pilot, lambda: len(app.main.query("#cp-next .cprow")) == 3)
        form.up_next(2)
        await settled(pilot)
        form.up_next(1)
        await settled(pilot)
        first = row(app, "cp-next", 0)
        first.query(Select)[0].value = "win"
        await settled(pilot)
        await type_in(pilot, first.query(Input)[0], "boss_spared")
        first.query(Select)[1].value = "rooftop"
        await settled(pilot)
        await press(pilot, "ctrl+s")
        await until(pilot, lambda: not cdoc(app).source.dirty)

    drive(editor_app(night), test)
    step = json.loads(path.read_text(encoding="utf-8"))["steps"][0]
    assert step["sets"] == [{"flag": "boss_spared", "when": {"alive": "boss"}}]
    assert step["next"][0] == {"result": "win", "flags": ["boss_spared"], "go": "rooftop"}
    assert step["next"][1:] == [{"result": "win", "go": "warehouse"}, {"go": "captured"}]


def test_a_dead_end_refused(night):
    path = night / "campaigns" / "branch_night.json"
    before = path.read_bytes()

    async def test(app, pilot):
        await open_campaign(app, pilot)
        app.campaign_form.drop_row("next", 1)  # the only way on after a loss
        await settled(pilot)
        said = notes(app)
        await press(pilot, "ctrl+s")
        assert any("steps: alley: nothing to go to after a loss" in m for m in said), said

    drive(editor_app(night), test)
    assert path.read_bytes() == before


def test_opened_and_saved_unchanged(night):
    files = sorted((night / "campaigns").glob("*.json"))
    before = {f: f.read_bytes() for f in files}

    async def test(app, pilot):
        for name in ("Fixture Night", "Branch Night"):
            await open_campaign(app, pilot, name)
            app.campaign_form.at = 1
            app.campaign_form.refresh_step()
            await settled(pilot)
        said = notes(app)
        await press(pilot, "ctrl+s")
        assert not any(d.source.dirty for d in app.campaigns)
        assert "Nothing to save" in said

    drive(editor_app(night), test)
    assert {f: f.read_bytes() for f in files} == before


def test_a_new_id_renames_its_ways_in(night):
    async def test(app, pilot):
        doc = await open_campaign(app, pilot)
        app.campaign_form.at = 2
        app.campaign_form.refresh_step()
        await settled(pilot)
        await type_in(pilot, app.main.query_one("#cp-sid", Input), "depot")
        assert [s["id"] for s in doc.data["steps"]] == ["alley", "rooftop", "depot"]
        assert doc.data["steps"][0]["next"][0]["go"] == "depot"

    drive(editor_app(night), test)


def test_steps_roster_and_endings(night):
    async def test(app, pilot):
        doc = await open_campaign(app, pilot)
        form = app.campaign_form
        form.add_step()
        await settled(pilot)
        assert [s["id"] for s in doc.data["steps"]][-1] == "step" and form.at == 3
        form.add_next()
        form.add_ending()
        await settled(pilot)
        assert doc.data["steps"][3]["next"] == [{"go": "free"}]
        assert doc.data["endings"][-1] == {"id": "ending", "result": "win", "text": ""}
        form.up_step()
        await settled(pilot)
        assert [s["id"] for s in doc.data["steps"]] == ["alley", "rooftop", "step", "warehouse"]
        form.remove_step()
        await settled(pilot)
        assert [s["id"] for s in doc.data["steps"]] == ["alley", "rooftop", "warehouse"]
        form.add_roster()
        await until(pilot, lambda: isinstance(app.screen, PE_CPFORM.PersonPickPresenter))
        await settled(pilot)
        await press(pilot, "enter")  # the first: the one fighter of the copies
        await settled(pilot)
        assert doc.data["party"]["roster"] == [{"sheet": "fighters/pete_rammer.json"}]
        form.remove_roster()
        await settled(pilot)
        assert "roster" not in doc.data["party"]

    drive(editor_app(night), test)


def test_new_copy_delete(night):
    async def test(app, pilot):
        form = app.campaign_form
        await open_campaign(app, pilot)
        form.copy_campaign()
        await settled(pilot)
        assert app.campaign.name == "Branch Night copy" and app.campaign.new
        form.delete_campaign()
        await settled(pilot)
        await press(pilot, "enter")
        await settled(pilot)
        assert "Branch Night copy" not in [d.name for d in app.campaigns]

    drive(editor_app(night), test)


def test_the_park_step(data):
    """web-editor, "The park step": Fixture Night open, its step choice set to the second step: the step's fields
    show `park`, Wolves in the Park and the briefing "The park, and its wolves.".
    """

    async def test(app, pilot):
        await open_campaign(app, pilot, "Fixture Night")
        app.main.query_one("#cp-step", Select).value = "1"
        await settled(pilot)
        assert app.campaign_form.at == 1
        assert app.main.query_one("#cp-sid", Input).value == "park"
        assert str(app.main.query_one("#cp-scenario").label) == "Wolves in the Park"
        assert app.main.query_one("#cp-sbrief", Input).value == "The park, and its wolves."

    drive(editor_app(data), test)


def test_when_text_round_trip():
    assert PE_CAMPAIGNS.parse_when("alive: boss") == {"alive": "boss"}
    assert PE_CAMPAIGNS.when_text({"alive": "boss"}) == "alive: boss"
    assert PE_CAMPAIGNS.parse_when(" win ") == "win"
    assert PE_CAMPAIGNS.parse_flags("a, b c") == ["a", "b", "c"]
    assert PE_CAMPAIGNS.flags_text(["a", "b"]) == "a, b"
