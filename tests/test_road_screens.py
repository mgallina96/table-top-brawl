"""Roads on the world screen (WorldApp), from the world-roads spec: the DM sees the road, `e` at a road end.

The world is test_roads' coast in tmp_path; the chronicle is started by the engine in tmp_path's logs folder, the DM
puts the party at the harbor's east edge (the cells there seen), and the world screen is resumed through fight.main()."""

from __future__ import annotations

import pytest

from fights import fight as F
from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import world as W
from test_campaign_screens import argv, scripted, text_of
from test_roads import AIDA, fix, world_file
from tui import press

pytestmark = pytest.mark.tui_fight


def at_the_east_gate(tmp_path) -> W.Chronicle:
    world = W.load_world(world_file(tmp_path))
    folder = tmp_path / "logs" / "2026-11-03_101500_chronicle"
    chron = W.Chronicle.start(folder, world, [C.entry(AIDA, paths.DATA)], seed=1)
    seen = dict(chron.state["seen"]) | {"harbor": [[18, 5], [19, 5]]}
    fix(chron, at={"map": "harbor", "cell": [19, 5]}, seen=seen)  # the DM puts the party there, seen around it
    return chron


def test_the_dm_sees_the_road_and_e_takes_it(monkeypatch, tmp_path):
    chron = at_the_east_gate(tmp_path)
    shown = {}

    async def look(app, pilot):
        shown["player"] = text_of(app, "#entries")
        await press(pilot, "D")
        shown["dm"] = text_of(app, "#entries")
        await press(pilot, "D")
        await press(pilot, "e")
        shown["after"] = dict(app.chron.state["at"]), app.message, text_of(app, "#logtext")
        await press(pilot, "ctrl+q")

    scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert "> Coast road  19,4-19,6" in shown["player"] and "coast_road" not in shown["player"]
    assert "Coast road  19,4-19,6" in shown["dm"] and "coast_road → cove" in shown["dm"]
    where, message, log = shown["after"]
    assert where == {"map": "cove", "cell": [1, 3]} and message == ""
    assert "took Coast road" in log and "The party takes Coast road." in log
