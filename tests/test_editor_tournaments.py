"""editor.py (add-tournaments): the Tournaments section and its form, from the editor spec's scenarios (a sixth
participant, an ineligible scenario, rounds following the participants) and New / Copy / Delete / save. Driven
headless on copies in tmp_path (test_editor's `data` fixture, the fixtures' tournaments and scenarios)."""

from __future__ import annotations

import json
import shutil

import pytest
from textual.widgets import OptionList, Static

from fights.engine import paths
from fights.ui import editor_tournaments as ET
from test_editor import data, drive, fewer_sims, make_app, notes  # noqa: F401  (fixtures)
from tui import press, settled, until

pytestmark = pytest.mark.tui_editor


def tdoc(app, name="Back Alley Cup"):
    return next(d for d in app.tournaments if d.name == name)


async def open_cup(app, pilot, name="Back Alley Cup"):
    doc = tdoc(app, name)
    app.tournament_form.select_tournament(doc)
    await settled(pilot)
    return doc


def rows(app) -> list[str]:
    return [str(b.label) for b in app.main.query("#tn-rounds Button") if (b.name or "").startswith("round:")]


def need(app) -> str:
    return str(app.main.query_one("#tn-need", Static).render())


def test_the_tournaments_section(data):
    async def test(app, pilot):
        node = app.groups["tournament"]
        assert str(node.label) == "Tournaments" and [str(n.label) for n in node.children] == ["Back Alley Cup"]
        doc = await open_cup(app, pilot)
        assert app.mode == "tournament" and app.main.query_one("#forms").current == "form-tournament"
        assert app.main.query_one("#tn-name").value == "Back Alley Cup"
        assert app.main.query_one("#tn-seed").value == "7"
        assert app.main.query_one("#tn-people", OptionList).option_count == 4
        assert need(app) == "4 participants: 2 rounds"
        assert rows(app) == ["Round 1: Tournament Duel", "Round 2: Tournament Duel"]
        assert json.loads(app.main.query_one("#json").text) == doc.data

    drive(make_app(data), test)


def test_a_sixth_participant(data):
    before = (data / "tournaments" / "back_alley_cup.json").read_bytes()

    async def test(app, pilot):
        await open_cup(app, pilot)
        form = app.tournament_form
        form.got_participant("creature:rat")
        form.got_participant("creature:bear")
        await settled(pilot)
        assert need(app).startswith("6 is not a power of 2")
        said = notes(app)
        await press(pilot, "ctrl+s")
        assert any("participants: 6 is not a power of 2 (2, 4, 8, 16 or 32)" in m for m in said), said

    drive(make_app(data), test)
    assert (data / "tournaments" / "back_alley_cup.json").read_bytes() == before


def test_an_ineligible_scenario(data):
    async def test(app, pilot):
        await open_cup(app, pilot)
        app.tournament_form.pick_round(0)
        await until(pilot, lambda: isinstance(app.screen, ET.RoundPickScreen))
        await settled(pilot)
        ol = app.screen.query_one("#picklist", OptionList)
        prompts = [(str(ol.get_option_at_index(i).prompt), ol.get_option_at_index(i).disabled)
                   for i in range(ol.option_count)]
        dogs = next(p for p in prompts if p[0].startswith("Dogs in the Alley"))
        assert dogs == ("Dogs in the Alley  needs exactly two slots on two different sides", True)
        assert prompts[0] == ("Tournament Duel", False)  # the eligible ones first
        assert all(p[1] for p in prompts[1:])
        await press(pilot, "escape")

    drive(make_app(data), test)


def test_rounds_follow_the_participants(data):
    async def test(app, pilot):
        doc = await open_cup(app, pilot)
        form = app.tournament_form
        for cid in ("rat", "bear", "wolf", "rat"):
            form.got_participant(f"creature:{cid}")
        await settled(pilot)
        assert need(app) == "8 participants: 3 rounds (1 to fill)"
        await until(pilot, lambda: len(rows(app)) == 3)
        assert rows(app)[2] == "Round 3: (pick a scenario)"
        form.pick_round(2)
        await until(pilot, lambda: isinstance(app.screen, ET.RoundPickScreen))
        await settled(pilot)
        await press(pilot, "enter")  # the first: the eligible duel
        assert doc.data["rounds"] == ["tournament_duel", "tournament_duel", "tournament_duel"]
        assert need(app) == "8 participants: 3 rounds"

    drive(make_app(data), test)


def test_participants_move_and_change_control(data):
    async def test(app, pilot):
        doc = await open_cup(app, pilot)
        form = app.tournament_form
        people = app.main.query_one("#tn-people", OptionList)
        people.highlighted = 0
        await press(pilot, "tab")  # nothing else changes the selection
        people.highlighted = 0
        form.down_participant()
        await settled(pilot)
        assert [p.get("sheet") or p.get("creature") for p in doc.data["participants"]][:2] == [
            "fighters/zoie_ross.json", "fighters/aida_grassi.json"]
        assert people.highlighted == 1
        form.ai_participant()
        assert doc.data["participants"][1] == {"sheet": "fighters/aida_grassi.json", "auto": True}
        form.ai_participant()
        assert doc.data["participants"][1] == {"sheet": "fighters/aida_grassi.json"}
        form.remove_participant()
        await settled(pilot)
        assert len(doc.data["participants"]) == 3 and doc.source.dirty

    drive(make_app(data), test)


def test_new_copy_delete_and_save(data):
    for f in (paths.DATA / "fighters").glob("*.json"):  # the cup's sheets, so its copy lints clean
        shutil.copy(f, data / "fighters" / f.name)

    async def test(app, pilot):
        await open_cup(app, pilot)
        await press(pilot, "ctrl+n")
        await until(pilot, lambda: isinstance(app.screen, ET.AskScreen))
        await settled(pilot)
        app.screen.query_one("Input").value = "Little Cup"
        await press(pilot, "enter")
        new = tdoc(app, "Little Cup")
        assert new.new and new.data == {"name": "Little Cup", "participants": [], "rounds": []}
        form = app.tournament_form
        form.got_participant("creature:rat")
        form.got_participant("creature:wolf")
        form.pick_round(0)
        await until(pilot, lambda: isinstance(app.screen, ET.RoundPickScreen))
        await settled(pilot)
        await press(pilot, "enter")
        assert new.data["rounds"] == ["tournament_duel"]
        assert app.tournament_form.tournament_problems(new) == ([], [])
        await open_cup(app, pilot)
        app.action_copy()
        await settled(pilot)
        assert tdoc(app, "Back Alley Cup copy").source.path.name == "back_alley_cup_copy.json"
        await open_cup(app, pilot)
        app.action_delete()
        await settled(pilot)
        await press(pilot, "enter")  # confirm
        await until(pilot, lambda: all(d.name != "Back Alley Cup" for d in app.tournaments))
        said = notes(app)
        await press(pilot, "ctrl+s")
        assert any(m.startswith("Saved") for m in said), said

    drive(make_app(data), test)
    folder = data / "tournaments"
    assert not (folder / "back_alley_cup.json").exists()
    little = (folder / "little_cup.json").read_text(encoding="utf-8")
    assert json.loads(little) == {"name": "Little Cup", "participants": [{"creature": "rat"}, {"creature": "wolf"}],
                                  "rounds": ["tournament_duel"]}
    assert '\n    {"creature": "rat"},\n' in little.replace("\r\n", "\n")  # compact: a participant per line
    assert json.loads((folder / "back_alley_cup_copy.json").read_text(encoding="utf-8"))["name"] == "Back Alley Cup copy"


def test_json_apply(data):
    async def test(app, pilot):
        doc = await open_cup(app, pilot)
        new = dict(doc.data, seed=11)
        app.main.query_one("#json").load_text(json.dumps(new))
        app.apply_json()
        await settled(pilot)
        assert doc.data["seed"] == 11 and app.main.query_one("#tn-seed").value == "11" and doc.source.dirty

    drive(make_app(data), test)


def test_rounds_line():
    assert ET.rounds_line(4, 2) == "4 participants: 2 rounds"
    assert ET.rounds_line(2, 1) == "2 participants: 1 round"
    assert ET.rounds_line(8, 2) == "8 participants: 3 rounds (1 to fill)"
    assert ET.rounds_line(4, 3) == "4 participants: 2 rounds (1 too many)"
    assert ET.rounds_line(6, 2).startswith("6 is not a power of 2")
