"""editor.py (complete-editor): a scenario's rules in the scenario form (preset ids, objectives, waves and their
fighters, all in the placer's entry list), the legend's effects and lights dialog, and the placer showing whole maps.
Driven headless on copies in tmp_path (test_editor's `data` fixture)."""

from __future__ import annotations

import json

import pytest
from textual.widgets import Input, Select, SelectionList, Static

from fights import editor as E
from fights.engine import resolve as R
from test_editor import (  # noqa: F401  (fixtures)
    data, drive, fewer_sims, make_app, notes, open_scenario, pick_option, placer_at, scndoc, select_entry,
)
from fight_harness import click, press, settled, until
import editor_harness as EH
from editor_harness import editor_app



def problems_text(app) -> str:
    return str(app.main.query_one("#problems", Static).render())


def field(app, wid):
    return app.main.query_one(f"#{wid}")


def scenario_lines(d, stem: str) -> list[str]:
    return (d / "scenarios" / f"{stem}.json").read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")


# --------------------------------------------------------------------------- objectives


@pytest.mark.tui_editor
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


@pytest.mark.tui_editor
def test_type_change_drops_a_field(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Wolves in the Park")
        await select_entry(app, pilot, "objectives", 0)
        field(app, "ob-type").value = "defeat"
        await until(pilot, lambda: doc.data["objectives"][0]["type"] == "defeat")
        assert doc.data["objectives"][0] == {"type": "defeat", "side": "players",
                                             "text": "they held out until the wardens came"}
        await until(pilot, lambda: field(app, "ob-who-line").display and not field(app, "ob-rounds-line").display)
        app.scenario_form.placer().focus()
        await settled(pilot)
        await press(pilot, "ctrl+z")  # one undo step
        assert doc.data["objectives"][0]["rounds"] == 8 and doc.data["objectives"][0]["type"] == "survive"

    drive(make_app(data), test)


@pytest.mark.tui_editor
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


@pytest.mark.tui_editor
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


@pytest.mark.tui_editor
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


@pytest.mark.tui_editor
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


@pytest.mark.tui_editor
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


@pytest.mark.tui_editor
def test_a_repeating_wave(data):
    before = json.loads((data / "scenarios" / "death_match.json").read_text(encoding="utf-8"))

    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Death Match")
        await select_entry(app, pilot, "waves", 0)
        assert field(app, "wv-times").value == "" and field(app, "wv-every").value == ""
        field(app, "wv-times").value = "4"
        await until(pilot, lambda: doc.data["waves"][0].get("times") == 4)
        await until(pilot, lambda: "'times' goes with an 'every'" in problems_text(app))
        field(app, "wv-every").value = "2"
        await until(pilot, lambda: doc.data["waves"][0].get("every") == 2)
        await until(pilot, lambda: "no problems" in problems_text(app))
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    after = json.loads((data / "scenarios" / "death_match.json").read_text(encoding="utf-8"))
    before["waves"][0] |= {"times": 4, "every": 2}
    assert after == before


@pytest.mark.tui_editor
def test_adding_a_reinforcement(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Wolves in the Park")
        await select_entry(app, pilot, "waves", 0)
        p = app.scenario_form.placer()
        assert {(38, 11), (38, 12)} <= p.waves  # the selected wave's fighters are drawn
        p = await placer_at(app, pilot, (38, 13))
        await press(pilot, "f")
        await pick_option(pilot, app.screen, "creature:wolf")
        assert doc.data["waves"][0]["fighters"][-1] == {"creature": "wolf", "at": [38, 13]}
        assert app.entry == ("wave_fighters", 0, 2) and (38, 13) in p.waves
        assert any(R.st(s)["position"] == [38, 13] for s in p.stubs)
        ol = app.main.query_one("#entries", E.OptionList)
        prompts = [str(ol.get_option_at_index(i).prompt) for i in range(ol.option_count)]
        assert "Wave 1: Wolf 6 (AI) 38,13" in prompts and "Wave 1: Wolf 4 (pack, AI) 38,11" in prompts
        await select_entry(app, pilot, "fighters", 0)
        assert not p.waves  # another entry: the wave isn't drawn

    drive(make_app(data), test)


@pytest.mark.tui_editor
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


@pytest.mark.tui_editor
def test_an_entered_trigger(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Wolves in the Park")
        await select_entry(app, pilot, "waves", 0)
        assert field(app, "wv-side").value == "players" and "2,14–15,22" in str(field(app, "wv-zone").render())
        assert {(2, 14), (15, 22)} <= app.scenario_form.placer().zones
        p = await placer_at(app, pilot, (3, 15))
        await press(pilot, "z", "enter")
        p.cursor = (5, 16)
        await press(pilot, "enter")
        assert doc.data["waves"][0]["when"] == {"entered": [3, 15, 5, 16], "side": "players"}

    drive(make_app(data), test)


@pytest.mark.tui_editor
def test_a_wave_fighter_is_edited_like_a_preset(data):
    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Death Match")
        await select_entry(app, pilot, "wave_fighters", 0, 0)
        assert field(app, "ent-side").value == "ghoul" and field(app, "ent-lethal").value == "dead"
        assert not field(app, "ent-id-line").display and not field(app, "ent-label-line").display
        field(app, "ent-auto").value = False
        await until(pilot, lambda: doc.data["waves"][0]["fighters"][0].get("auto") is False)
        field(app, "ent-auto").value = True  # back to the default: removed
        await until(pilot, lambda: "auto" not in doc.data["waves"][0]["fighters"][0])

    drive(make_app(data), test)


# --------------------------------------------------------------------------- legend effects and lights


async def open_map(app, pilot, name):
    doc = next(m for m in app.maps if m.name == name)
    app.map_form.select_map(doc)
    await settled(pilot)
    return doc


async def legend_panel(app, pilot, glyph) -> E.LegendPanel:
    """The legend panel on `glyph`, highlighted in the palette first (as a click there would)."""
    pal = app.main.query_one("#palette", E.OptionList)
    pal.highlighted = next(i for i in range(pal.option_count) if pal.get_option_at_index(i).id == glyph)
    panel = app.map_form.panel()
    await until(pilot, lambda: panel.glyph == glyph and panel.g.value == glyph)
    await settled(pilot)
    return panel


async def detail(app, pilot, glyph) -> E.LegendDetailScreen:
    await click(pilot, (await legend_panel(app, pilot, glyph)).more)
    assert isinstance(app.screen, EH.LegendDetailScreen)
    return app.screen


def dialog_errors(app) -> str:
    return str(app.screen.query_one("#ld-errors", Static).render())


async def press_button(app, pilot, bid):
    """Press a dialog button once its layout has settled: the errors line above Apply grows and shrinks as the
    checks change, so a click aimed at the old place could land beside it."""
    await settled(pilot)
    app.screen.query_one(f"#{bid}").press()
    await settled(pilot)


def test_broken_glass(data):
    async def test(app, pilot):
        doc = await open_map(app, pilot, "Arena")
        app.map_form.add_legend()
        await settled(pilot)
        row = await legend_panel(app, pilot, "C")
        row.name_in.value = "broken glass"
        await until(pilot, lambda: doc.data["legend"]["C"]["name"] == "broken glass")
        assert str(row.more.label) == "more…"
        screen = await detail(app, pilot, "C")
        await press_button(app, pilot, "ld-add")
        assert "an effect needs conditions or damage" in dialog_errors(app)
        await press_button(app, pilot, "ld-apply")
        assert isinstance(app.screen, EH.LegendDetailScreen)  # refused
        (er,) = screen.rows()
        er.damage.value = "1d4"
        er.text.value = "steps on broken glass"
        await until(pilot, lambda: dialog_errors(app) == "")
        await press_button(app, pilot, "ld-apply")
        assert not isinstance(app.screen, EH.LegendDetailScreen)
        assert doc.data["legend"]["C"] == {"name": "broken glass", "tags": [], "effects": [
            {"when": "enter", "damage": "1d4", "text": "steps on broken glass"}]}
        assert str((await legend_panel(app, pilot, "C")).more.label) == "effects (1)"
        await until(pilot, lambda: "broken glass: enter: 1d4 damage (steps on broken glass)"
                    in str(app.stats_box().render()))
        (await legend_panel(app, pilot, "C")).name_in.focus()
        await press(pilot, "ctrl+z")  # one undo step
        assert "effects" not in doc.data["legend"]["C"]

    drive(editor_app(data), test)


def test_light_without_a_radius(data):
    async def test(app, pilot):
        doc = await open_map(app, pilot, "Arena")
        before = json.dumps(doc.data["legend"]["D"])
        await detail(app, pilot, "D")
        app.screen.query_one("#ld-color", Input).value = "#ffcc66"
        await until(pilot, lambda: "light_color needs a light" in dialog_errors(app))
        await press_button(app, pilot, "ld-apply")
        assert isinstance(app.screen, EH.LegendDetailScreen)
        app.screen.query_one("#ld-light", Input).value = "3"
        await until(pilot, lambda: dialog_errors(app) == "")
        await press_button(app, pilot, "ld-apply")
        assert doc.data["legend"]["D"] == {**json.loads(before), "light": 3, "light_color": "#ffcc66"}
        assert str((await legend_panel(app, pilot, "D")).more.label) == "light"

    drive(editor_app(data), test)


def test_a_hidden_entry_gets_no_light(data):
    async def test(app, pilot):
        doc = await open_map(app, pilot, "The Bar")
        await detail(app, pilot, "p")
        app.screen.query_one("#ld-light", Input).value = "2"
        await until(pilot, lambda: "a hidden entry can't give light" in dialog_errors(app))
        await press_button(app, pilot, "ld-apply")
        await press(pilot, "escape")
        assert "light" not in doc.data["legend"]["p"] and not doc.source.dirty

    drive(editor_app(data), test)


def test_the_fireplace_round_trip(data):
    """Open the bar's fireplace (and the pressure plate, whose effect keys aren't in the dialog's order), Apply
    with no change: nothing changes, nothing is unsaved."""

    async def test(app, pilot):
        doc = await open_map(app, pilot, "The Bar")
        for g in ("F", "p", "h", "g"):
            before = json.dumps(doc.data["legend"][g])
            screen = await detail(app, pilot, g)
            assert dialog_errors(app) == ""
            assert screen.result() == json.loads(before)
            await press_button(app, pilot, "ld-apply")
            assert json.dumps(doc.data["legend"][g]) == before, g
        assert not doc.source.dirty and not doc.undo
        assert str((await legend_panel(app, pilot, "F")).more.label) == "effects (1)"

    drive(editor_app(data), test)


# --------------------------------------------------------------------------- the placer shows whole maps


def placer_size(app):
    p = app.scenario_form.placer()
    return p.content_size.width, p.content_size.height, p.window.cols, p.window.rows


@pytest.mark.tui_editor
def test_night_alley_whole_at_200x50(data):
    """Dogs in the Alley in an editor sized 200x50: the placer draws all 32x12 cells of Night Alley."""

    async def go():
        app = make_app(data)
        async with app.run_test(size=(200, 50)) as pilot:
            from tui import start
            await start(app, pilot)
            await open_scenario(app, pilot, "Dogs in the Alley")
            p = app.scenario_form.placer()
            await until(pilot, lambda: p.grid is not None and p.content_size.height > 0)
            await settled(pilot)
            assert (p.grid["w"], p.grid["h"]) == (32, 12)
            assert p.window.is_whole, placer_size(app)
            lines = [line for line in str(p.render()).split("\n") if line.strip()]
            assert len(lines) >= 12 and not p.overview

    import asyncio
    asyncio.run(go())


@pytest.mark.tui_editor
def test_the_warehouse_still_uses_a_window(data):
    """A map too big for the form stays beside the entry list, through the window (the placer isn't stacked)."""

    async def go():
        app = make_app(data)
        async with app.run_test(size=(200, 50)) as pilot:
            from tui import start
            await start(app, pilot)
            doc = scndoc(app, "Dogs in the Alley")
            doc.data["map"] = "warehouse.json"
            await open_scenario(app, pilot, "Dogs in the Alley")
            p = app.scenario_form.placer()
            await until(pilot, lambda: p.grid is not None and p.grid["w"] == 50 and p.content_size.width > 0)
            await settled(pilot)
            assert not p.window.is_whole and not app.main.query_one("#scn-body").has_class("stacked")
            doc.data["map"] = "arena.json"  # a small map beside the list, as before
            app.scenario_form.select_scenario(doc)
            await settled(pilot)
            await until(pilot, lambda: p.window.is_whole and p.grid["w"] == 10)
            assert not app.main.query_one("#scn-body").has_class("stacked")

    import asyncio
    asyncio.run(go())
