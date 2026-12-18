"""The world's components held to Textual's widgets (web-world, ui-presenters: "The world's components behave as
Textual's"): the presenter on the harness after the same keys, compared with Textual's states frozen as syrupy
snapshots (tests/frozen.py) before Textual was removed. The world is the fixtures' Ashford.
"""

from __future__ import annotations

from fights.present.saves import NameSave
from fights.present.world.screen import WorldProgram, WorldScreen
from fights.present.world.trade import Count
import frozen as FZ
from present import Harness
from test_worlds import start

SIZE = (160, 45)


def test_the_world_maps_arrows_in_textual(tmp_path, snapshot):
    """ "The world map's arrows": right moves the cursor east; after p and left the party list has the focus."""

    h = Harness(WorldProgram(WorldScreen(start(tmp_path / "again"))), SIZE)
    h.press("right")
    kit = [(h.presenter.cursor, h.focused)]
    h.press("p", "left")
    kit.append((h.presenter.cursor, h.focused))
    FZ.check(snapshot, ["right", "p left"], kit)
    assert kit == [((5, 6), "worldmap"), ((5, 6), "party")]


def test_enter_in_a_field_in_textual(snapshot):
    """ "Enter in a field": "docks" typed in the save-as name and Enter: the answer is "docks"."""

    h = Harness(NameSave(), SIZE)
    kit = []
    h.stack[-1].on_result = kit.append
    h.press(*"docks", "enter")
    FZ.check(snapshot, ["docks enter"], [kit])
    assert kit == ["docks"]


def test_only_digits_in_textual(snapshot):
    """ "Only digits": the count field holding "3" gets backspace, x, 2: "2"."""

    h = Harness(Count("bandage", 3), SIZE)
    h.press("backspace", "x", "2")
    FZ.check(snapshot, ["backspace x 2"], [h.presenter.values["countin"]])
    assert h.presenter.values["countin"] == "2"
