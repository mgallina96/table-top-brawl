"""editor.py (add-tournaments): the Tournaments section and its form, from the editor spec's scenarios (a sixth
participant, an ineligible scenario, rounds following the participants) and New / Copy / Delete / save. Driven
on the editor presenter's harness (tests/editor_harness.py) on copies in tmp_path (test_editor's `data` fixture, the
fixtures' tournaments and scenarios).
"""

from __future__ import annotations

import json
import shutil

from widget_kinds import Input, OptionList, Select, Static

from fights.present.editor import tournaments as PE_TOURNAMENTS
from fights.engine import filenames as FN
from fights.engine import paths
from fights.present.editor import tnform as PE_TNFORM
from widget_kinds import Tick
from test_editor import data, drive, fewer_sims, notes  # noqa: F401  (fixtures)
from editor_harness import tree_label, tree_labels
from fight_harness import press, settled, until
import editor_harness as EH
from editor_harness import editor_app


def tdoc(app, name="Back Alley Cup"):
    return next(d for d in app.tournaments if d.name == name)


async def open_cup(app, pilot, name="Back Alley Cup"):
    doc = tdoc(app, name)
    app.tournament_form.select_tournament(doc)
    await settled(pilot)
    return doc


def rows(app) -> list[str]:
    return [str(b.label) for b in app.main.query("#tn-rounds Button") if b.id.startswith("tn-round-round-")]


def need(app) -> str:
    return str(app.main.query_one("#tn-need", Static).render())


def test_the_tournaments_section(data):
    async def test(app, pilot):
        assert tree_label(app, "group:tournament") == "Tournaments" and tree_labels(app, "group:tournament") == [
            "Back Alley Cup",
            "Crew Cup",
            "Street Sprint",
            "Six at Once",
            "Bit of Everything",
            "Crews at Once",
            "Round Robin Cup",
        ]
        doc = await open_cup(app, pilot)
        assert app.mode == "tournament" and app.main.query_one("#forms").current == "form-tournament"
        assert app.main.query_one("#tn-name").value == "Back Alley Cup"
        assert app.main.query_one("#tn-seed").value == "7"
        assert app.main.query_one("#tn-people", OptionList).option_count == 4
        assert need(app) == "4 participants: 2 rounds"
        assert rows(app) == ["Round 1: Tournament Duel", "Round 2: Tournament Duel"]
        assert json.loads(app.main.query_one("#json").text) == doc.data

    drive(editor_app(data), test)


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

    drive(editor_app(data), test)
    assert (data / "tournaments" / "back_alley_cup.json").read_bytes() == before


def test_an_ineligible_scenario(data):
    async def test(app, pilot):
        await open_cup(app, pilot)
        app.tournament_form.pick_round(0)
        await until(pilot, lambda: isinstance(app.screen, PE_TNFORM.RoundPickPresenter))
        await settled(pilot)
        ol = app.screen.query_one("#picklist", OptionList)
        prompts = [
            (str(ol.get_option_at_index(i).prompt), ol.get_option_at_index(i).disabled) for i in range(ol.option_count)
        ]
        dogs = next(p for p in prompts if p[0].startswith("Dogs in the Alley"))
        assert dogs == ("Dogs in the Alley  needs exactly two slots on two different sides", True)
        assert prompts[0] == ("Tournament Duel", False)  # the eligible ones first
        assert all(p[1] for p in prompts[1:])
        await press(pilot, "escape")

    drive(editor_app(data), test)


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
        await until(pilot, lambda: isinstance(app.screen, PE_TNFORM.RoundPickPresenter))
        await settled(pilot)
        await press(pilot, "enter")  # the first: the eligible duel
        assert doc.data["rounds"] == ["tournament_duel", "tournament_duel", "tournament_duel"]
        assert need(app) == "8 participants: 3 rounds"

    drive(editor_app(data), test)


def test_a_fighter_enters_once(data):
    async def test(app, pilot):
        doc = await open_cup(app, pilot)
        form = app.tournament_form

        async def picker():
            form.add_participant()
            await until(pilot, lambda: isinstance(app.screen, PE_TNFORM.ParticipantPickPresenter))
            await settled(pilot)
            ol = app.screen.query_one("#picklist", OptionList)
            opts = {ol.get_option_at_index(i).id: ol.get_option_at_index(i) for i in range(ol.option_count)}
            await press(pilot, "escape")
            return opts

        opts = await picker()
        dimmed = {i for i, o in opts.items() if o.disabled}
        assert dimmed and all(str(opts[i].prompt).endswith("(in already)") for i in dimmed)  # the cup's fighters
        assert not any(o.disabled for i, o in opts.items() if i.startswith("creature:"))  # creatures: any number
        out = next(i for i, p in enumerate(doc.data["participants"]) if form.sheet_owner(p.get("sheet")) is not None)
        app.main.query_one("#tn-people", OptionList).highlighted = out
        form.remove_participant()
        await settled(pilot)
        freed = {i for i, o in (await picker()).items() if not o.disabled} & dimmed
        assert len(freed) == 1  # out of the cup: pickable again
        form.got_participant(next(iter(freed)))
        await settled(pilot)
        assert {i for i, o in (await picker()).items() if o.disabled} == dimmed

    drive(editor_app(data), test)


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
            "fighters/zoie_ross.json",
            "fighters/aida_grassi.json",
        ]
        assert people.highlighted == 1
        form.ai_participant()
        assert doc.data["participants"][1] == {"sheet": "fighters/aida_grassi.json", "auto": True}
        form.ai_participant()
        assert doc.data["participants"][1] == {"sheet": "fighters/aida_grassi.json"}
        form.remove_participant()
        await settled(pilot)
        assert len(doc.data["participants"]) == 3 and doc.source.dirty

    drive(editor_app(data), test)


def test_new_copy_delete_and_save(data):
    for f in (paths.DATA / "fighters").glob("*.json"):  # the cup's sheets, so its copy lints clean
        shutil.copy(f, data / "fighters" / f.name)

    async def test(app, pilot):
        await open_cup(app, pilot)
        await press(pilot, "ctrl+n")
        await until(pilot, lambda: isinstance(app.screen, EH.AskScreen))
        await settled(pilot)
        app.screen.query_one("Input").value = "Little Cup"
        await press(pilot, "enter")
        new = tdoc(app, "Little Cup")
        assert new.new and new.data == {"name": "Little Cup", "participants": [], "rounds": []}
        form = app.tournament_form
        form.got_participant("creature:rat")
        form.got_participant("creature:wolf")
        form.pick_round(0)
        await until(pilot, lambda: isinstance(app.screen, PE_TNFORM.RoundPickPresenter))
        await settled(pilot)
        await press(pilot, "enter")
        assert new.data["rounds"] == ["tournament_duel"]
        assert app.tournament_form.tournament_problems(new) == ([], [])
        await open_cup(app, pilot)
        app.action_copy()
        await settled(pilot)
        copied = tdoc(app, "Back Alley Cup copy").source.path
        assert FN.is_uuid_name(copied) and copied.parent == data / "tournaments"
        assert FN.is_uuid_name(new.source.path) and new.source.path.parent == data / "tournaments"
        made.extend([new.source.path, copied])
        await open_cup(app, pilot)
        app.action_delete()
        await settled(pilot)
        await press(pilot, "enter")  # confirm
        await until(pilot, lambda: all(d.name != "Back Alley Cup" for d in app.tournaments))
        said = notes(app)
        await press(pilot, "ctrl+s")
        assert any(m.startswith("Saved") for m in said), said

    made = []
    drive(editor_app(data), test)
    folder = data / "tournaments"
    assert not (folder / "back_alley_cup.json").exists()
    little = made[0].read_text(encoding="utf-8")
    assert json.loads(little) == {
        "name": "Little Cup",
        "participants": [{"creature": "rat"}, {"creature": "wolf"}],
        "rounds": ["tournament_duel"],
    }
    assert '\n    {"creature": "rat"},\n' in little.replace("\r\n", "\n")  # compact: a participant per line
    assert json.loads(made[1].read_text(encoding="utf-8"))["name"] == "Back Alley Cup copy"  # "Duplicate a tournament"
    assert not (folder / "back_alley_cup_copy.json").exists() and not (folder / "little_cup.json").exists()


def test_json_apply(data):
    async def test(app, pilot):
        doc = await open_cup(app, pilot)
        new = dict(doc.data, seed=11)
        app.main.query_one("#json").load_text(json.dumps(new))
        app.apply_json()
        await settled(pilot)
        assert doc.data["seed"] == 11 and app.main.query_one("#tn-seed").value == "11" and doc.source.dirty

    drive(editor_app(data), test)


def test_rounds_line():
    assert PE_TOURNAMENTS.rounds_line(4, 2) == "4 participants: 2 rounds"
    assert PE_TOURNAMENTS.rounds_line(2, 1) == "2 participants: 1 round"
    assert PE_TOURNAMENTS.rounds_line(8, 2) == "8 participants: 3 rounds (1 to fill)"
    assert PE_TOURNAMENTS.rounds_line(4, 3) == "4 participants: 2 rounds (1 too many)"
    assert PE_TOURNAMENTS.rounds_line(6, 2).startswith("6 is not a power of 2")


# =========================================================================== formats, playoffs and teams (generalize-tournaments)


def test_matchdays_follow_the_format(data):
    async def test(app, pilot):
        doc = await open_cup(app, pilot)
        form = app.tournament_form
        form.got_participant("creature:rat")
        await settled(pilot)
        assert need(app).startswith("5 is not a power of 2")
        app.main.query_one("#tn-format", Select).value = "round_robin"
        await until(pilot, lambda: doc.data.get("format") == "round_robin")
        await settled(pilot)
        assert need(app) == "5 participants: 5 matchdays (3 to fill)"
        assert rows(app)[:3] == [
            "Matchday 1: Tournament Duel",
            "Matchday 2: Tournament Duel",
            "Matchday 3: (pick a scenario)",
        ]
        assert app.main.query_one("#tn-playoffline").display
        app.main.query_one("#tn-playoff", Select).value = "4"
        await until(pilot, lambda: doc.data.get("playoff") == 4)
        await settled(pilot)
        assert need(app).endswith("playoff of 4: 2 rounds (2 to fill)")
        playoff_rows = [
            str(b.label) for b in app.main.query("#tn-playoffrounds Button") if b.id.startswith("tn-round-playoff-")
        ]
        assert playoff_rows == ["Playoff round 1: (pick a scenario)", "Playoff round 2: (pick a scenario)"]
        assert app.main.query_one("#tn-playoffrounds").display  # the header and both rows on screen
        app.main.query_one("#tn-format", Select).value = "knockout"
        await until(pilot, lambda: "format" not in doc.data)
        assert "playoff" not in doc.data and "playoff_rounds" not in doc.data

    drive(editor_app(data), test)


def test_teams_pick_team_sized_scenarios(data):
    async def test(app, pilot):
        await open_cup(app, pilot, "Crew Cup")
        assert need(app) == "4 teams: 2 rounds"
        app.tournament_form.pick_round(0)
        await until(pilot, lambda: isinstance(app.screen, PE_TNFORM.RoundPickPresenter))
        await settled(pilot)
        ol = app.screen.query_one("#picklist", OptionList)
        prompts = [
            (str(ol.get_option_at_index(i).prompt), ol.get_option_at_index(i).disabled) for i in range(ol.option_count)
        ]
        assert prompts[0] == ("Tournament Teams", False)
        assert ("Tournament Duel  needs 2 slots on each of two sides", True) in prompts
        await press(pilot, "escape")

    drive(editor_app(data), test)


def test_teams_are_edited(data):
    async def test(app, pilot):
        doc = await open_cup(app, pilot)
        form = app.tournament_form
        app.main.query_one("#tn-mode", Select).value = "teams"
        await until(pilot, lambda: isinstance(app.screen, EH.ConfirmScreen))
        await press(pilot, "escape")  # cancelled: the participants stay
        await until(pilot, lambda: app.main.query_one("#tn-mode", Select).value == "participants")
        assert len(doc.data["participants"]) == 4
        app.main.query_one("#tn-mode", Select).value = "teams"
        await until(pilot, lambda: isinstance(app.screen, EH.ConfirmScreen))
        await settled(pilot)
        app.screen.dismiss(True)
        await until(pilot, lambda: doc.data.get("teams") == [])
        assert "participants" not in doc.data and app.main.query_one("#tn-team").display
        for name in ("Night Shift", "The Pack"):
            form.add_team()
            await until(pilot, lambda: isinstance(app.screen, EH.AskScreen))
            await settled(pilot)
            app.screen.query_one("Input").value = name
            await press(pilot, "enter")
            await until(pilot, lambda name=name: any(t["name"] == name for t in doc.data["teams"]))
            form.got_participant("creature:wolf")
            form.got_participant("creature:rat")
        await settled(pilot)
        assert doc.data["teams"] == [
            {"name": "Night Shift", "members": [{"creature": "wolf"}, {"creature": "rat"}]},
            {"name": "The Pack", "members": [{"creature": "wolf"}, {"creature": "rat"}]},
        ]
        people = app.main.query_one("#tn-people", OptionList)
        assert people.option_count == 6
        people.highlighted = 5  # The Pack's rat
        form.up_participant()
        form.ai_participant()
        assert doc.data["teams"][1]["members"] == [{"creature": "rat", "auto": True}, {"creature": "wolf"}]
        people.highlighted = 3  # The Pack
        form.rename_team()
        await until(pilot, lambda: isinstance(app.screen, EH.AskScreen))
        await settled(pilot)
        app.screen.query_one("Input").value = "Night Shift"
        await press(pilot, "enter")
        assert "Another team is named 'Night Shift'." in str(app.screen.query_one("#ask-error").render())
        app.screen.query_one("Input").value = "Strays"
        await press(pilot, "enter")
        await until(pilot, lambda: doc.data["teams"][1]["name"] == "Strays")
        people.highlighted = 0
        form.remove_participant()
        await settled(pilot)
        assert [t["name"] for t in doc.data["teams"]] == ["Strays"]

    drive(editor_app(data), test)


def test_full_recovery_tick(data):
    async def test(app, pilot):
        doc = await open_cup(app, pilot)
        app.main.query_one("#tn-full", Tick).value = True
        await until(pilot, lambda: doc.data.get("full_recovery") is True)
        app.main.query_one("#tn-full", Tick).value = False
        await until(pilot, lambda: "full_recovery" not in doc.data)

    drive(editor_app(data), test)


def test_lines():
    assert PE_TOURNAMENTS.rounds_line(5, 4, "round_robin") == "5 participants: 5 matchdays (1 to fill)"
    assert PE_TOURNAMENTS.rounds_line(4, 3, "round_robin", "teams") == "4 teams: 3 matchdays"
    assert PE_TOURNAMENTS.rounds_line(2, 1, "round_robin") == "2 participants: a round robin needs 3 to 16"
    assert PE_TOURNAMENTS.playoff_line(4, 1) == "playoff of 4: 2 rounds (1 to fill)"


def risk_field(app, i: int, kind: str = "round") -> Input:
    return app.main.query_one(f"#tn-risk-{kind}-{i}", Input)


def cup_with_sheets(data):
    for f in (paths.DATA / "fighters").glob("*.json"):  # the cup's sheets, so it saves clean
        shutil.copy(f, data / "fighters" / f.name)
    return data / "tournaments" / "back_alley_cup.json"


def test_the_extra_turns_field(data):
    cup = cup_with_sheets(data)
    saved = []

    async def save(app, pilot, doc):
        await press(pilot, "ctrl+s")
        await until(pilot, lambda: not doc.source.dirty)
        saved.append(json.loads(cup.read_text(encoding="utf-8"))["rounds"])

    async def test(app, pilot):
        doc = await open_cup(app, pilot)
        assert risk_field(app, 0).value == "0" and risk_field(app, 1).value == "0"
        risk_field(app, 1).value = "2"  # the final
        await until(pilot, lambda: isinstance(doc.data["rounds"][1], dict))
        assert doc.data["rounds"][1] == {"scenario": "tournament_duel", "high_risk": 2}
        await save(app, pilot, doc)
        form = app.tournament_form
        form.pick_round(1)  # another pick keeps the number
        await until(pilot, lambda: isinstance(app.screen, PE_TNFORM.RoundPickPresenter))
        await settled(pilot)
        await press(pilot, "enter")
        await settled(pilot)
        assert doc.data["rounds"][1] == {"scenario": "tournament_duel", "high_risk": 2}
        assert risk_field(app, 1).value == "2"
        risk_field(app, 1).value = "12"  # past the cap: not written, marked invalid
        await settled(pilot)
        assert doc.data["rounds"][1] == {"scenario": "tournament_duel", "high_risk": 2}
        assert risk_field(app, 1).has_class("-invalid")
        risk_field(app, 1).value = "0"
        await until(pilot, lambda: doc.data["rounds"][1] == "tournament_duel")
        await save(app, pilot, doc)

    drive(editor_app(data), test)
    assert saved == [
        ["tournament_duel", {"scenario": "tournament_duel", "high_risk": 2}],
        ["tournament_duel", "tournament_duel"],
    ]


def test_an_old_switch_opens_as_one(data):
    cup = cup_with_sheets(data)
    raw = json.loads(cup.read_text(encoding="utf-8"))
    raw["rounds"][1] = {"scenario": "tournament_duel", "high_risk": True}
    cup.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    seen = {}

    async def test(app, pilot):
        doc = await open_cup(app, pilot)
        seen["fields"] = (risk_field(app, 0).value, risk_field(app, 1).value)
        seen["dirty"] = doc.source.dirty
        assert rows(app) == ["Round 1: Tournament Duel", "Round 2: Tournament Duel"]
        app.main.query_one("#tn-seed").value = "8"  # any edit: the old switch is written as its number
        await until(pilot, lambda: doc.data.get("seed") == 8)
        await press(pilot, "ctrl+s")
        await until(pilot, lambda: not doc.source.dirty)

    drive(editor_app(data), test)
    assert seen == {"fields": ("0", "1"), "dirty": False}
    assert json.loads(cup.read_text(encoding="utf-8"))["rounds"][1] == {"scenario": "tournament_duel", "high_risk": 1}


def test_the_summary_notes():
    from fights.engine import schema as S

    assert S.high_risk_note(0) == "" and S.high_risk_note(1) == "  (high risk)"
    assert S.high_risk_note(3) == "  (high risk, 3 extra turns)"


def test_participant_rows_and_their_tooltips(data):
    async def test(app, pilot):
        await open_cup(app, pilot)
        people = app.main.query_one("#tn-people", OptionList)
        lines = [str(people.get_option_at_index(i).prompt) for i in range(people.option_count)]
        assert [line[:9] for line in lines] == [" 1. you  ", " 2. AI   ", " 3. AI   ", " 4. you  "]  # a fixed column
        assert lines[2:] == [" 3. AI   wolf  creature", " 4. you  Pete Rammer"]
        assert [o.tooltip for o in people.options] == [
            "sheet: fighters/aida_grassi.json",
            "sheet: fighters/zoie_ross.json",
            "creature: wolf",
            "sheet: fighters/pete_rammer.json",
        ]
        assert people.options[1].tooltip == "sheet: fighters/zoie_ross.json"  # the row under the mouse: its own
        assert people.tooltip is None  # the list's own: none

    drive(editor_app(data), test)


# =========================================================================== web-editor-scenarios (task 4.5)


def test_the_back_alley_cups_rounds(data):
    """web-editor, "The Back Alley Cup's rounds": the rounds' line and the four entrants in order."""

    async def test(app, pilot):
        doc = await open_cup(app, pilot)
        assert need(app) == "4 participants: 2 rounds"
        people = app.main.query_one("#tn-people", OptionList)
        lines = [str(people.get_option_at_index(i).prompt) for i in range(people.option_count)]
        assert [line[:4] for line in lines] == [" 1. ", " 2. ", " 3. ", " 4. "]
        assert len(doc.data["participants"]) == 4 and lines[2].endswith("wolf  creature")

    drive(editor_app(data), test)


def test_extra_turns_out_of_range(data):
    """web-editor, "Extra turns out of range": "2" writes the first round as high risk; "11" is drawn invalid and
    leaves the round as it was.
    """
    from fights.engine import schema as S

    async def test(app, pilot):
        doc = await open_cup(app, pilot)
        risk_field(app, 0).value = "2"
        await settled(pilot)
        assert doc.data["rounds"][0] == {"scenario": "tournament_duel", "high_risk": 2}
        risk_field(app, 0).value = str(S.HIGH_RISK_MAX + 1)
        await settled(pilot)
        assert risk_field(app, 0).has_class("-invalid")
        assert doc.data["rounds"][0] == {"scenario": "tournament_duel", "high_risk": 2}

    drive(editor_app(data), test)


def test_a_fighter_already_in(data):
    """web-editor, "A fighter already in": + participant lists Aida Grassi dimmed and not pickable, the creatures
    pickable.
    """
    cup_with_sheets(data)

    async def test(app, pilot):
        await open_cup(app, pilot)
        app.main.query_one("#tn-add").press()
        await until(pilot, lambda: isinstance(app.screen, PE_TNFORM.ParticipantPickPresenter))
        ol = app.screen.query_one("#picklist", OptionList)
        opts = [ol.get_option_at_index(i) for i in range(ol.option_count)]
        aida = next(o for o in opts if str(o.prompt).startswith("fighter: Aida Grassi"))
        assert str(aida.prompt) == "fighter: Aida Grassi  (in already)" and aida.disabled
        assert all(not o.disabled for o in opts if o.id.startswith("creature:"))
        await press(pilot, "escape")

    drive(editor_app(data), test)


# =========================================================================== the points formats (points-tournaments)


def fields(app, start: str) -> list[str]:
    """The ids of the form's components starting with `start`, in order."""
    return [w.id for kind in ("Input", "Select") for w in app.main.query(f"#tn-rounds {kind}") if w.id.startswith(start)]


async def make_mixed(app, pilot):
    """A mixed tournament of six written in the form: a duel round and random teams of three."""
    doc = await open_cup(app, pilot)
    form = app.tournament_form
    for creature in ("rat", "bear"):
        form.got_participant(f"creature:{creature}")
    form.set_format("mixed")
    await settled(pilot)
    form.set_type(1, "random_teams")
    await settled(pilot)
    return doc, form


def test_a_mixed_tournament_written(data):
    slots = [{"label": f"{s} {i}", "side": s, "at": [x, i + 1]} for s, x in (("red", 2), ("blue", 7)) for i in range(3)]
    (data / "scenarios" / "threes.json").write_text(
        json.dumps({"name": "Threes", "map": "arena.json", "slots": slots}), encoding="utf-8"
    )

    async def test(app, pilot):
        doc, form = await make_mixed(app, pilot)
        assert doc.data["rounds"][1] == {"scenario": "tournament_duel", "type": "random_teams", "team_size": 2}
        app.main.query_one("#tn-size-round-1", Input).value = "3"
        await settled(pilot)
        assert need(app) == "6 participants: 2 rounds"
        form.pick_round(1)
        await until(pilot, lambda: isinstance(app.screen, PE_TNFORM.RoundPickPresenter))
        await settled(pilot)
        await press(pilot, "enter")  # the first: the eligible one, its type and team size kept
        beasts = [{"creature": c} for c in ("rat", "bear", "wolf", "rat", "bear", "wolf")]  # sheets aren't in `data`
        form.edit(lambda d: d.update(participants=beasts))
        said = notes(app)
        await press(pilot, "ctrl+s")
        assert any(m.startswith("Saved") for m in said), said

    drive(editor_app(data), test)
    saved = json.loads((data / "tournaments" / "back_alley_cup.json").read_text(encoding="utf-8"))
    assert saved["format"] == "mixed" and saved["rounds"] == [
        {"scenario": "tournament_duel", "type": "duel"},
        {"scenario": "threes", "type": "random_teams", "team_size": 3},
    ]


def test_picking_a_course(data):
    async def test(app, pilot):
        _, form = await make_mixed(app, pilot)
        form.set_type(0, "agility")
        await settled(pilot)
        form.pick_round(0)
        await until(pilot, lambda: isinstance(app.screen, PE_TNFORM.RoundPickPresenter))
        await settled(pilot)
        ol = app.screen.query_one("#picklist", OptionList)
        options = [ol.get_option_at_index(i) for i in range(ol.option_count)]
        prompts = [(str(o.prompt), o.disabled) for o in options]
        assert prompts[0] == ("Tournament Course", False)
        assert ("Tournament Duel  needs a finish objective", True) in prompts
        await press(pilot, "escape")

    drive(editor_app(data), test)


def test_back_to_a_round_robin(data):
    async def test(app, pilot):
        doc, form = await make_mixed(app, pilot)
        assert fields(app, "tn-type-") == ["tn-type-round-0", "tn-type-round-1"]
        form.set_high_risk(0, "rounds", 2)
        form.set_format("round_robin")
        await settled(pilot)
        assert doc.data["rounds"] == [{"scenario": "tournament_duel", "high_risk": 2}, "tournament_duel"]
        assert need(app) == "6 participants: 5 matchdays (3 to fill)"
        assert len(doc.data["participants"]) == 6 and fields(app, "tn-type-") == []

    drive(editor_app(data), test)


def test_rounds_added_and_removed(data):
    async def test(app, pilot):
        doc = await open_cup(app, pilot)
        form = app.tournament_form
        form.set_format("free_for_all")
        await settled(pilot)
        assert need(app) == "4 participants: 2 rounds" and len(rows(app)) == 2
        form.add_round()
        await until(pilot, lambda: isinstance(app.screen, PE_TNFORM.RoundPickPresenter))
        await settled(pilot)
        await press(pilot, "enter")  # the first: the eligible one
        assert doc.data["rounds"][2] == "tournament_free_for_all" and len(rows(app)) == 3
        app.main.query_one("#tn-drop-round-0").press()
        await settled(pilot)
        assert doc.data["rounds"] == ["tournament_duel", "tournament_free_for_all"]
        form.edit(lambda d: d.update(rounds=["tournament_free_for_all"] * 20))
        form.add_round()  # no more than twenty
        await settled(pilot)
        assert not isinstance(app.screen, PE_TNFORM.RoundPickPresenter) and len(doc.data["rounds"]) == 20

    drive(editor_app(data), test)


def test_a_mixed_tournaments_new_round(data):
    async def test(app, pilot):
        doc, form = await make_mixed(app, pilot)
        form.add_round()
        await settled(pilot)
        assert doc.data["rounds"][2] == {"type": "duel"} and rows(app)[2] == "Round 3: (pick a scenario)"
        form.set_type(2, "agility")
        await settled(pilot)
        form.pick_round(2)
        await until(pilot, lambda: isinstance(app.screen, PE_TNFORM.RoundPickPresenter))
        await settled(pilot)
        await press(pilot, "enter")
        assert doc.data["rounds"][2] == {"scenario": "tournament_course", "type": "agility"}
        assert "tn-risk-round-2" not in fields(app, "tn-risk-")  # a course is never high risk
        assert fields(app, "tn-size-") == ["tn-size-round-1"]

    drive(editor_app(data), test)


def test_teams_to_a_format_without_them(data):
    async def test(app, pilot):
        doc = await open_cup(app, pilot, "Crew Cup")
        form = app.tournament_form
        form.set_format("free_for_all")
        await settled(pilot)
        assert len(doc.data["teams"]) == 4  # a free for all takes teams
        form.set_format("agility")
        await settled(pilot)
        assert doc.data["format"] == "free_for_all" and app.screen is not app.main  # asked first
        await press(pilot, "escape")
        assert doc.data["format"] == "free_for_all" and len(doc.data["teams"]) == 4
        form.set_format("agility")
        await settled(pilot)
        await press(pilot, "enter")
        assert doc.data["format"] == "agility" and "teams" not in doc.data and doc.data["participants"] == []
        assert doc.data["rounds"] == ["tournament_teams", "tournament_teams"]

    drive(editor_app(data), test)


def test_the_playoff_hidden(data):
    async def test(app, pilot):
        doc = await open_cup(app, pilot, "Round Robin Cup")
        form = app.tournament_form
        form.edit(lambda d: d.update(playoff=2, playoff_rounds=["tournament_duel"]))
        form.set_format("mixed")
        await settled(pilot)
        assert "playoff" not in doc.data and "playoff_rounds" not in doc.data
        assert all(r["type"] == "duel" for r in doc.data["rounds"])

    drive(editor_app(data), test)
