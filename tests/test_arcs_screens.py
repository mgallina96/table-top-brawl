"""Arcs on the world screen (WorldApp), from the arcs spec: the journal (`j`), the entry marks, a step's fight.

The world is tests/arcs_world.py's town; the chronicle is started by the engine in tmp_path's logs folder, played
there with its commands, then resumed through fight.main(). The editor's arcs are in tests/test_editor_arcs.py."""

from __future__ import annotations

import copy

import pytest

from arcs_world import AIDA, ARC, WIN, arc_world, enter, statuses, world_data
from fights import fight as F
from fights.engine import campaign as C
from fights.engine import paths
from fights.engine import world as W
from loop_scripts import argv, text_of, world_scripted
from fight_harness import press, until
from fights.present.scenario import Slots



def chronicle(tmp_path, arc: dict) -> W.Chronicle:
    world = W.load_world(arc_world(tmp_path, world_data(arcs=[arc])))
    folder = tmp_path / "logs" / "2026-11-03_201500_chronicle"
    chron = W.Chronicle.start(folder, world, [C.entry(AIDA, paths.DATA)], seed=1)
    every = [[x, y] for y in range(10) for x in range(12)]
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"seen": {"town": every}}})
    return chron


def test_looking_it_up(monkeypatch, tmp_path):
    chron = chronicle(tmp_path, ARC | {"start": "begin"})
    assert enter(chron, "back_alley") is None
    chron.record_place(WIN, statuses(chron), {"boss": "alive"})  # the alley won: the park pending, two days
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"at": {"map": "town", "cell": [8, 6]}}})
    shown = {}

    async def look(app, pilot):
        shown["map"] = text_of(app, "#worldmap").split("\n")[5][18:20]
        shown["entries"] = text_of(app, "#entries")
        await press(pilot, "j")
        await until(pilot, lambda: app.screen.query("#journaltext"), what="the journal")
        shown["journal"] = str(app.screen.query_one("#journaltext").render())
        await press(pilot, "escape")
        await press(pilot, "D", "j")
        await until(pilot, lambda: app.screen.query("#journaltext"), what="the DM's journal")
        shown["dm"] = str(app.screen.query_one("#journaltext").render())
        await press(pilot, "escape", "ctrl+q")

    world_scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    journal = shown["journal"]
    assert "Night Shift" in journal and "The back alley: won" in journal and "The dogs scatter." in journal
    assert "Across the park to the north gate" in journal and "At The park" in journal
    assert "until the night of day 2" in journal
    assert "[night_shift]" not in journal and "[night_shift]" in shown["dm"] and "[park]" in shown["dm"]
    assert shown["map"] == "!!" and "!! Night Shift" in shown["entries"]


def test_a_step_at_a_peaceful_place_opens_the_slot_screen(monkeypatch, tmp_path):
    arc = copy.deepcopy(ARC) | {"start": "begin"}
    arc["places"]["alley"] = "the_lantern"
    chron = chronicle(tmp_path, arc)
    chron.write({"op": W.RECONCILE, "by": W.DM, "changes": {"at": {"map": "town", "cell": [8, 3]}}})
    shown = {}

    async def look(app, pilot):
        await press(pilot, "e")
        await until(pilot, lambda: isinstance(app.screen, Slots), what="the slot screen")
        shown["screen"] = type(app.screen).__name__
        await press(pilot, "escape")
        await press(pilot, "ctrl+q")

    world_scripted(monkeypatch, [look])
    argv(monkeypatch, tmp_path, "--resume", chron.folder)
    assert F.main() == 0
    assert shown["screen"] == "Slots"
