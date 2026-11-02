"""Rest and risk on the screens (the `rest-and-risk` change): the world screen's DM heat and its rest keys, an
encounter's fight from the loop, the map form's risk and area layers, and the scenario placer's party zone.

The world is the fixtures' Ashford written into tmp_path with a town map that has risk and an area (the docks); the
encounter is Road Ambush. The editor runs on test_editor's copies (`data`)."""

from __future__ import annotations

import json

import pytest
from textual.widgets import Input

from fights import fight as F
from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import world as W
from fights.ui.editor import layers as LY
from fights.ui.fight import world as FW
from test_campaign_screens import argv, scripted, text_of, win_step
from test_editor import data, drive, make_app, open_map, open_scenario  # noqa: F401
from tui import click, press, settled, until

AIDA = {"sheet": "fighters/aida_grassi.json"}
DOCKS = {"d": {"name": "the docks", "encounters": [{"scenario": "Road Ambush"}]}}


def docks_world(tmp_path):
    """Ashford with a town whose street has risk 5 on the docks (columns 8 to 10) and 0 elsewhere."""
    town = json.loads((paths.DATA / "maps" / "ashford_town.json").read_text(encoding="utf-8"))
    town["risk"] = ["".join("5" if 8 <= x <= 10 and g != "#" else "." for x, g in enumerate(r)) for r in town["rows"]]
    town["areas"] = {
        "rows": ["".join("d" if 8 <= x <= 10 and g != "#" else "." for x, g in enumerate(r)) for r in town["rows"]],
        "legend": DOCKS,
    }
    town["encounters"] = [{"scenario": "Road Ambush"}]
    data = json.loads((paths.DATA / "worlds" / "ashford.json").read_text(encoding="utf-8"))
    folder = tmp_path / "worlds"
    folder.mkdir(parents=True)
    (folder / "town.json").write_text(json.dumps(town), encoding="utf-8")
    data["maps"][1]["map"] = "town.json"
    path = folder / "ashford.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def in_town(tmp_path) -> W.Chronicle:
    world = W.load_world(docks_world(tmp_path))
    folder = tmp_path / "logs" / "2026-11-02_201500_chronicle"
    chron = W.Chronicle.start(folder, world, [C.entry(AIDA, paths.DATA)], seed=1)
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"at": {"map": "town", "cell": [9, 5]}}})
    return chron


# =========================================================================== the world screen


@pytest.mark.tui_fight
def test_the_docks_glow(monkeypatch, tmp_path):
    chron = in_town(tmp_path)
    shown = {}

    async def look(app, pilot):
        await press(pilot, "D")
        app.cursor = (9, 4)
        app.draw()
        await settled(pilot)
        drawn = FW.world_map_text(app.chron, dm=True, tileset=app.tileset)
        line = drawn.split("\n", include_separator=False)[4]
        shown["dock"] = [s.style for s in line.spans if s.start <= 2 * 9 < s.end]
        shown["street"] = [s.style for s in line.spans if s.start <= 2 * 2 < s.end]
        shown["info"] = text_of(app, "#worldinfo")
        await press(pilot, "D")
        shown["player"] = text_of(app, "#worldinfo")
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert any("on #7a4810" in str(s) for s in shown["dock"])
    assert not any("#7a4810" in str(s) for s in shown["street"])
    assert "the docks, 50%" in shown["info"] and "50%" not in shown["player"]


@pytest.mark.tui_fight
def test_waiting_and_an_ambush_from_the_world_screen(monkeypatch, tmp_path):
    """w waits (a short rest), s sleeps: the dice meet Road Ambush, its fight opens on the rolled cells, a win
    sleeps the night and the world screen tells it."""
    chron = in_town(tmp_path)
    chron.write({"op": W.RECONCILE, "by": W.DM,
                 "changes": {"status": {"aida_grassi": chron.fresh("aida_grassi") | {"hp": 4}}}})
    shown = {}
    real = W.Chronicle.next_dice

    def ambush(self):
        from conftest import ScriptedDice  # noqa: PLC0415

        if self.entries and self.entries[-1]["op"] == W.WAIT:  # the sleep after the wait
            return ScriptedDice({"encounter": 1, "encounter_pick": 1, "camp_cell": 2})
        return real(self)

    monkeypatch.setattr(W.Chronicle, "next_dice", ambush)

    async def rest(app, pilot):
        await press(pilot, "w")
        shown["waited"] = app.chron.fresh("aida_grassi")["hp"], text_of(app, "#logtext")
        await press(pilot, "s")

    async def fight(app, pilot):
        shown["fight"] = type(app), {n: list(app.session.state.fighters[n]["position"]) for n in app.step.names}
        await win_step(app, pilot)

    async def back(app, pilot):
        shown["log"] = text_of(app, "#logtext")
        shown["info"] = text_of(app, "#worldinfo")
        await press(pilot, "ctrl+q")

    seen = scripted(monkeypatch, [rest, fight, back])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert [type(a) for a in seen] == [FW.WorldApp, FW.PlaceApp, FW.WorldApp]
    assert shown["waited"][0] == 4 + 15 and W.TOLD["short_rest"] in shown["waited"][1]
    assert shown["fight"][1] == {"aida_grassi": [3, 2]}
    assert W.TOLD["ambushed"] in shown["log"] and W.TOLD["slept"] in shown["log"]
    again = W.Chronicle.load(chron.folder)
    assert again.fresh("aida_grassi")["hp"] == again.fresh("aida_grassi")["max_hp"] and again.state["clock"] == 2


@pytest.mark.tui_fight
def test_tending_from_the_world_screen(monkeypatch, tmp_path):
    chron = in_town(tmp_path)
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"status": {"aida_grassi": chron.fresh("aida_grassi") | {
        "knockdowns": 1, "conditions": {"wounded": None},
        "pack": [{"name": "first aid kit", "tags": ["light", "consumable"], "uses": 3,
                  "use": {"mend": 1, "remove": ["bleeding"]}}]}}}})
    shown = {}

    async def tend(app, pilot):
        app.query_one("#party").highlighted = 0
        await press(pilot, "t")
        await until(pilot, lambda: isinstance(app.screen, FW.TendScreen))
        screen = app.screen
        shown["choices"] = [label for label, _ in screen.choices]
        k = next(i for i, (label, _) in enumerate(screen.choices) if "first aid kit" in label)
        screen.query_one("#tendlist").highlighted = k
        await settled(pilot)
        await press(pilot, "enter")
        await until(pilot, lambda: not isinstance(app.screen, FW.TendScreen))
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [tend])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert all("jab" not in c for c in shown["choices"])
    s = W.Chronicle.load(chron.folder).fresh("aida_grassi")
    assert s["knockdowns"] == 0 and s["pack"][0]["uses"] == 2


# =========================================================================== the editor


def on_disk(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.tui_editor
def test_painting_risk(data):
    path = data / "maps" / "arena.json"

    async def test(app, pilot):
        doc = await open_map(app, pilot, "Arena")
        assert "risk" not in doc.data
        await click(pilot, "#layer-risk")
        p = app.map_form.painter()
        p.focus()
        p.cursor = (3, 2)
        await settled(pilot)
        await press(pilot, "4")
        assert "risk 40%" in text_of(app, "#map-status")
        await press(pilot, "ctrl+z")
        assert "risk" not in doc.data
        await press(pilot, "4")
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    saved = on_disk(path)
    assert saved["risk"][2] == "...4......" and all(set(r) == {"."} for k, r in enumerate(saved["risk"]) if k != 2)
    assert "areas" not in saved


@pytest.mark.tui_editor
def test_an_area_table(data):
    path = data / "maps" / "arena.json"

    async def test(app, pilot):
        await open_map(app, pilot, "Arena")
        await click(pilot, "#layer-areas")
        app.main.query_one("#area-name", Input).value = "the docks"
        await settled(pilot)
        await click(pilot, "#area-add")
        table = app.main.query_one("#area-table", Input)
        table.value = "Dogs in the Alley x2"
        await settled(pilot)
        table.focus()
        await press(pilot, "enter")
        p = app.map_form.painter()
        p.focus()
        p.cursor = (5, 5)
        await settled(pilot)
        await press(pilot, "space")
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    saved = on_disk(path)
    assert saved["areas"]["legend"]["d"] == {
        "name": "the docks", "encounters": [{"scenario": "dogs_in_the_alley.json", "weight": 2}]
    }
    assert saved["areas"]["rows"][5][5] == "d" and "risk" not in saved


def test_a_table_as_text():
    entries, why = LY.parse_table("Dogs in the Alley x2 night; Road Ambush", lambda n: n.lower().replace(" ", "_"))
    assert why is None and entries == [
        {"scenario": "dogs_in_the_alley", "weight": 2, "when": "night"}, {"scenario": "road_ambush"}
    ]
    assert LY.table_text(entries, lambda s: s) == "dogs_in_the_alley x2 night; road_ambush"
    assert LY.parse_table("Nowhere", lambda _n: None) == ([], "no scenario 'Nowhere'")
    assert LY.new_area_glyph("the docks", "a") == "d" and LY.new_area_glyph("the docks", "d") == "a"


@pytest.mark.tui_editor
def test_marking_the_camp(data):
    path = data / "scenarios" / "dogs_in_the_alley.json"

    async def test(app, pilot):
        doc = await open_scenario(app, pilot, "Dogs in the Alley")
        p = app.scenario_form.placer()
        p.focus()
        await settled(pilot)
        await press(pilot, "p")
        p.cursor = (2, 2)
        await press(pilot, "enter")
        p.cursor = (4, 3)
        await press(pilot, "enter")
        assert doc.data["party_zone"] == [2, 2, 4, 3]
        await press(pilot, "ctrl+s")

    drive(make_app(data), test)
    assert on_disk(path)["party_zone"] == [2, 2, 4, 3]

    async def clear(app, pilot):
        doc = await open_scenario(app, pilot, "Dogs in the Alley")
        app.scenario_form.placer().focus()
        await settled(pilot)
        await press(pilot, "P")
        assert "party_zone" not in doc.data
        await press(pilot, "ctrl+s")

    drive(make_app(data), clear)
    assert "party_zone" not in on_disk(path)
