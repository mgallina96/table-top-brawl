"""Rest and risk on the world screen (the `rest-and-risk` change): the DM's heat, the rest and tend keys, an
encounter's fight from the loop. The world is the fixtures' Ashford written into tmp_path with a town map that has
risk and an area (the docks); the encounter is Road Ambush."""

from __future__ import annotations

import json

import pytest

from fights.present.world.place import PlaceFight
from fights.present.world.screen import WorldScreen
from fights.present.world import text as PW_TEXT
from fights import fight as F
from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import world as W
from loop_scripts import argv, text_of, win_step, world_scripted
from fight_harness import press, settled, until
from fights.present.world.screens import Tend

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


def test_the_docks_glow(monkeypatch, tmp_path):
    chron = in_town(tmp_path)
    shown = {}

    async def look(app, pilot):
        await press(pilot, "D")
        app.cursor = (9, 4)
        app.draw()
        await settled(pilot)
        drawn = PW_TEXT.world_map_text(app.chron, dm=True, tileset=app.tileset)
        line = drawn.split("\n", include_separator=False)[4]
        shown["dock"] = [s.style for s in line.spans if s.start <= 2 * 9 < s.end]
        shown["street"] = [s.style for s in line.spans if s.start <= 2 * 2 < s.end]
        shown["info"] = text_of(app, "#worldinfo")
        await press(pilot, "D")
        shown["player"] = text_of(app, "#worldinfo")
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert any("on #7a4810" in str(s) for s in shown["dock"])
    assert not any("#7a4810" in str(s) for s in shown["street"])
    assert "the docks, 50%" in shown["info"] and "50%" not in shown["player"]


def test_waiting_and_an_ambush_from_the_world_screen(monkeypatch, tmp_path):
    """w waits (a short rest), s sleeps: the dice meet Road Ambush, its fight opens on the rolled cells, a win
    sleeps the night and the world screen tells it."""
    chron = in_town(tmp_path)
    chron.write(
        {"op": W.RECONCILE, "by": W.DM, "changes": {"status": {"aida_grassi": chron.fresh("aida_grassi") | {"hp": 4}}}}
    )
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

    seen = world_scripted(monkeypatch, [rest, fight, back])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert [type(a) for a in seen] == [WorldScreen, PlaceFight, WorldScreen]
    assert shown["waited"][0] == 4 + 15 and W.TOLD["short_rest"] in shown["waited"][1]
    assert shown["fight"][1] == {"aida_grassi": [3, 2]}
    assert W.TOLD["ambushed"] in shown["log"] and W.TOLD["slept"] in shown["log"]
    again = W.Chronicle.load(chron.folder)
    assert again.fresh("aida_grassi")["hp"] == again.fresh("aida_grassi")["max_hp"] and again.state["clock"] == 2


def test_tending_from_the_world_screen(monkeypatch, tmp_path):
    chron = in_town(tmp_path)
    chron.write(
        {
            "op": W.RECONCILE,
            "by": W.DM,
            "changes": {
                "status": {
                    "aida_grassi": chron.fresh("aida_grassi")
                    | {
                        "knockdowns": 1,
                        "conditions": {"wounded": None},
                        "pack": [
                            {
                                "name": "first aid kit",
                                "tags": ["light", "consumable"],
                                "uses": 3,
                                "use": {"mend": 1, "remove": ["bleeding"]},
                            }
                        ],
                    }
                }
            },
        }
    )
    shown = {}

    async def tend(app, pilot):
        app.query_one("#party").highlighted = 0
        await press(pilot, "t")
        await until(pilot, lambda: isinstance(app.screen, Tend))
        screen = app.screen
        shown["choices"] = [label for label, _ in screen.choices]
        k = next(i for i, (label, _) in enumerate(screen.choices) if "first aid kit" in label)
        screen.query_one("#tendlist").highlighted = k
        await settled(pilot)
        await press(pilot, "enter")
        await until(pilot, lambda: not isinstance(app.screen, Tend))
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [tend])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert all("jab" not in c for c in shown["choices"])
    s = W.Chronicle.load(chron.folder).fresh("aida_grassi")
    assert s["knockdowns"] == 0 and s["pack"][0]["uses"] == 2
