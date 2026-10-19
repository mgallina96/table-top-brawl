"""editor.py (complete-editor): a scenario's rules in the scenario form (preset ids, objectives, waves and their
fighters, all in the placer's entry list), the legend's effects and lights dialog, and the placer showing whole maps.
Driven headless on copies in tmp_path (test_editor's `data` fixture)."""

from __future__ import annotations

import json

from textual.widgets import Input, Select, SelectionList, Static

import editor as E
from test_editor import (  # noqa: F401  (fixtures)
    data, drive, fewer_sims, make_app, notes, open_scenario, pick_option, placer_at, scndoc, select_entry,
)
from tui import click, press, settled, until


def problems_text(app) -> str:
    return str(app.main.query_one("#problems", Static).render())


def field(app, wid):
    return app.main.query_one(f"#{wid}")


def scenario_lines(d, stem: str) -> list[str]:
    return (d / "scenarios" / f"{stem}.json").read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")


# --------------------------------------------------------------------------- objectives


def test_survive_eight_rounds(data):
    before = scenario_lines(data, "wolves_in_the_park")

    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Wolves in the Park")
        await select_entry(app, pilot, "objectives", 0)
        assert field(app, "ob-type", ).value == "survive" and field(app, "ob-rounds").value == "8"
        assert field(app, "ob-rounds-line").display and not field(app, "ob-who-line").display
        field(app, "ob-rounds").value = "10"
        await until(pilot, lambda: doc.data["objectives"][0].get("rounds") == 10)
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    after = scenario_lines(data, "wolves_in_the_park")
    changed = [(a, b) for a, b in zip(before, after) if a != b]
    assert len(before) == len(after) and len(changed) == 1
    assert json.loads(changed[0][1].strip().rstrip(",")) == {
        "type": "survive", "side": "players", "rounds": 10, "text": "they held out until the wardens came"}


def test_type_change_drops_a_field(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Wolves in the Park")
        await select_entry(app, pilot, "objectives", 0)
        field(app, "ob-type").value = "defeat"
        await until(pilot, lambda: doc.data["objectives"][0]["type"] == "defeat")
        assert doc.data["objectives"][0] == {"type": "defeat", "side": "players",
                                             "text": "they held out until the wardens came"}
        await until(pilot, lambda: field(app, "ob-who-line").display and not field(app, "ob-rounds-line").display)
        app.placer().focus()
        await settled(pilot)
        await press(pilot, "ctrl+z")  # one undo step
        assert doc.data["objectives"][0]["rounds"] == 8 and doc.data["objectives"][0]["type"] == "survive"

    drive(make_app(data), test)


def test_protect_needs_an_id(data):
    before = (data / "scenarios" / "wolves_in_the_park.json").read_bytes()

    async def test(app, pilot):
        seen = notes(app)
        doc = await open_scenario(app, pilot, "Wolves in the Park")
        await click(pilot, "#add-objective")
        i = len(doc.data["objectives"]) - 1
        assert app.entry == ("objectives", i) and doc.data["objectives"][i] == {"type": "last_side", "side": "pack"}
        field(app, "ob-side").value = "players"
        await until(pilot, lambda: doc.data["objectives"][i]["side"] == "players")
        field(app, "ob-type").value = "protect"
        await until(pilot, lambda: doc.data["objectives"][i] == {"type": "protect", "side": "players"})
        await until(pilot, lambda: "objectives: protect needs 'who'" in problems_text(app))
        assert "no preset has an id yet" in str(app.main.query_one("#ob-who-line Label").render())
        await press(pilot, "ctrl+s")
        assert any("protect needs 'who'" in m for m in seen) and doc.source.dirty

    drive(make_app(data), test)
    assert (data / "scenarios" / "wolves_in_the_park.json").read_bytes() == before


def test_naming_the_alpha(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Wolves in the Park")
        await select_entry(app, pilot, "fighters", 0)
        assert field(app, "ent-id-line").display
        field(app, "ent-id").value = "alpha"
        await until(pilot, lambda: doc.data["fighters"][0].get("id") == "alpha")
        await click(pilot, "#add-objective")
        i = len(doc.data["objectives"]) - 1
        field(app, "ob-side").value = "players"
        await until(pilot, lambda: doc.data["objectives"][i]["side"] == "players")
        field(app, "ob-type").value = "defeat"
        await until(pilot, lambda: field(app, "ob-who-line").display)
        who = field(app, "ob-who")
        assert [o.value for o in who._options] == ["alpha"]
        who.select("alpha")
        await until(pilot, lambda: doc.data["objectives"][i].get("who") == ["alpha"])
        # renaming the id renames it in the objectives, in the same undo step
        await select_entry(app, pilot, "fighters", 0)
        field(app, "ent-id").value = "alpha_wolf"
        await until(pilot, lambda: doc.data["objectives"][i].get("who") == ["alpha_wolf"])
        assert doc.undo[-1]["objectives"][i]["who"] == ["alpha"] and doc.undo[-1]["fighters"][0]["id"] == "alpha"
        field(app, "ent-id").value = "alpha"
        await until(pilot, lambda: doc.data["objectives"][i].get("who") == ["alpha"])
        await until(pilot, lambda: "no problems" in problems_text(app))
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    saved = json.loads((data / "scenarios" / "wolves_in_the_park.json").read_text(encoding="utf-8"))
    assert saved["fighters"][0] == {"creature": "wolf_alpha", "at": [15, 18], "side": "pack", "id": "alpha"}
    assert saved["objectives"][-1] == {"type": "defeat", "side": "players", "who": ["alpha"]}


def test_objectives_move_and_go(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Dogs in the Alley")
        types = lambda: [o["type"] for o in doc.data["objectives"]]  # noqa: E731
        await select_entry(app, pilot, "objectives", 2)
        await click(pilot, "#ent-up")
        assert types() == ["escape", "last_side", "defeat"] and app.entry == ("objectives", 1)
        await click(pilot, "#ent-remove")
        assert types() == ["escape", "defeat"]
        for _ in range(2):
            await select_entry(app, pilot, "objectives", 0)
            await click(pilot, "#ent-remove")
        assert doc.data["objectives"] == []
        ol = app.main.query_one("#entries", E.OptionList)
        prompts = [str(ol.get_option_at_index(i).prompt) for i in range(ol.option_count)]
        assert E.NO_OBJECTIVES in prompts  # the default, said
        await until(pilot, lambda: "none: last side standing wins (dogs, players)" in str(app.stats_box().render()))

    drive(make_app(data), test)


def test_a_reach_zone(data):
    async def test(app, pilot):
        seen = notes(app)
        doc = await open_scenario(app, pilot, "Dogs in the Alley")
        await select_entry(app, pilot, "objectives", 0)
        p = await placer_at(app, pilot, (30, 3))
        await press(pilot, "z")
        assert not p.zoning and any("escape takes no zone" in m for m in seen)
        await select_entry(app, pilot, "objectives", 0)
        field(app, "ob-type").value = "reach"
        await until(pilot, lambda: doc.data["objectives"][0]["type"] == "reach")
        p = await placer_at(app, pilot, (30, 3))
        await press(pilot, "z", "enter")
        p.cursor = (31, 4)
        await press(pilot, "enter")
        assert doc.data["objectives"][0]["zone"] == [30, 3, 31, 4]
        assert {(30, 3), (31, 4)} <= p.zones  # drawn while it is selected
        await until(pilot, lambda: "no problems" in problems_text(app))

    drive(make_app(data), test)


# --------------------------------------------------------------------------- waves


def test_a_wave_at_round_three(data):
    before = json.loads((data / "scenarios" / "death_match.json").read_text(encoding="utf-8"))

    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Death Match")
        await select_entry(app, pilot, "waves", 0)
        assert field(app, "wv-when").value == "round" and field(app, "wv-round").value == "5"
        field(app, "wv-round").value = "3"
        await until(pilot, lambda: doc.data["waves"][0]["when"] == {"round": 3})
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    after = json.loads((data / "scenarios" / "death_match.json").read_text(encoding="utf-8"))
    assert after["waves"][0]["when"] == {"round": 3}
    before["waves"][0]["when"] = {"round": 3}
    assert after == before


def test_adding_a_reinforcement(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Wolves in the Park")
        await select_entry(app, pilot, "waves", 0)
        p = app.placer()
        assert {(38, 11), (38, 12)} <= p.waves  # the selected wave's fighters are drawn
        p = await placer_at(app, pilot, (38, 13))
        await press(pilot, "f")
        await pick_option(pilot, app.screen, "creature:wolf")
        assert doc.data["waves"][0]["fighters"][-1] == {"creature": "wolf", "at": [38, 13]}
        assert app.entry == ("wave_fighters", 0, 2) and (38, 13) in p.waves
        assert any(s["current_status"]["position"] == [38, 13] for s in p.stubs)
        ol = app.main.query_one("#entries", E.OptionList)
        prompts = [str(ol.get_option_at_index(i).prompt) for i in range(ol.option_count)]
        assert "Wave 1: Wolf 6 (AI) 38,13" in prompts and "Wave 1: Wolf 4 (pack, AI) 38,11" in prompts
        await select_entry(app, pilot, "fighters", 0)
        assert not p.waves  # another entry: the wave isn't drawn

    drive(make_app(data), test)


def test_a_new_wave_and_its_message(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Dogs in the Alley")
        p = await placer_at(app, pilot, (12, 6))
        await press(pilot, "w")
        assert doc.data["waves"][-1]["when"] == {"round": 1} and app.entry == ("waves", 1)
        await until(pilot, lambda: "waves.fighters: must not be empty" in problems_text(app))  # nobody yet
        p.focus()
        await settled(pilot)
        await press(pilot, "f")
        await pick_option(pilot, app.screen, "creature:guard_dog")
        assert doc.data["waves"][1]["fighters"] == [{"creature": "guard_dog", "at": [12, 6]}]
        await until(pilot, lambda: "wave 2: the message has a digit" in problems_text(app))  # the placeholder's
        await select_entry(app, pilot, "waves", 1)
        field(app, "wv-message").value = "2 more dogs"  # "A digit in the message"
        await until(pilot, lambda: doc.data["waves"][1]["message"] == "2 more dogs")
        await until(pilot, lambda: "wave 2: the message has a digit (the narrator's words have no numbers)"
                    in problems_text(app))
        field(app, "wv-message").value = "More dogs."
        await until(pilot, lambda: doc.data["waves"][1]["message"] == "More dogs.")
        await select_entry(app, pilot, "wave_fighters", 1, 0)
        p = await placer_at(app, pilot, (12, 6))
        await press(pilot, "z", "enter")  # a wave fighter's zone: its cell goes
        p.cursor = (13, 7)
        await press(pilot, "enter")
        assert doc.data["waves"][1]["fighters"][0] == {"creature": "guard_dog", "zone": [12, 6, 13, 7]}
        await press(pilot, "c")  # neither: by an exit
        assert doc.data["waves"][1]["fighters"][0] == {"creature": "guard_dog"}
        await select_entry(app, pilot, "waves", 1)
        field(app, "wv-when").value = "down"
        await until(pilot, lambda: doc.data["waves"][1]["when"] == {"down": "dogs", "count": 1})
        field(app, "wv-count").value = "2"
        await until(pilot, lambda: doc.data["waves"][1]["when"] == {"down": "dogs", "count": 2})
        await until(pilot, lambda: "no problems" in problems_text(app))
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    saved = json.loads((data / "scenarios" / "dogs_in_the_alley.json").read_text(encoding="utf-8"))
    assert saved["waves"][1] == {"when": {"down": "dogs", "count": 2}, "message": "More dogs.",
                                 "fighters": [{"creature": "guard_dog"}]}
    raw = (data / "scenarios" / "dogs_in_the_alley.json").read_text(encoding="utf-8")
    assert raw == E.scenario_json_compact(saved) + "\n"  # one wave per line, as the shipped ones


def test_an_entered_trigger(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Wolves in the Park")
        await select_entry(app, pilot, "waves", 0)
        assert field(app, "wv-side").value == "players" and "2,14–15,22" in str(field(app, "wv-zone").render())
        assert {(2, 14), (15, 22)} <= app.placer().zones
        p = await placer_at(app, pilot, (3, 15))
        await press(pilot, "z", "enter")
        p.cursor = (5, 16)
        await press(pilot, "enter")
        assert doc.data["waves"][0]["when"] == {"entered": [3, 15, 5, 16], "side": "players"}

    drive(make_app(data), test)
