"""goal-zones in the scenario editor: `a` marks the selected preset's or wave fighter's goal on the placer, `A`
clears it (the editor spec's "A goal in the scenario form"; not `g` and `G` as it proposed: `g` is the Glyphs
panel's key). The editor presenter in the harness, on the copies of the data tests/test_editor.py makes.
"""

from __future__ import annotations

import json

from fights.present.editor import scenarios as SC
from test_editor import data, mirror  # noqa: F401  the fixture
from test_editor_scenarios_web import editor, open_scenario, select


def mark_goal(h, a, b) -> None:
    h.presenter.focused = "placer"
    h.press("a")
    for cell in (a, b):
        h.presenter.maps["placer"].cursor = cell
        h.press("enter")


def test_sending_the_platoon_east(data):
    """Sending the platoon east: a preset selected, `a` on two corners, saved: the file's preset has the goal, its
    cell unchanged; the field says it, the placer marks it, one ctrl+z takes it back."""
    h = editor(data)
    doc = open_scenario(h)
    select(h, ("fighters", 0))
    at = list(doc.data["fighters"][0]["at"])
    mark_goal(h, (22, 2), (20, 1))
    assert doc.data["fighters"][0]["goal"] == [20, 1, 22, 2]
    assert "20,1" in h.text("ent-goal") and "A clears it" in h.text("ent-goal")
    layers = SC.placer_layers(h.presenter.model, doc, ("fighters", 0), h.presenter.scenario_area.grid)
    assert (21, 2) in layers.goal
    h.press("ctrl+s")
    saved = json.loads((data / "scenarios" / "dogs_in_the_alley.json").read_text(encoding="utf-8"))
    assert saved["fighters"][0]["goal"] == [20, 1, 22, 2] and saved["fighters"][0]["at"] == at
    h.presenter.focused = "placer"
    h.press("ctrl+z")
    assert "goal" not in doc.data["fighters"][0]


def test_clearing_a_goal(data):
    """Clearing a goal: a preset with a goal selected and `A`: no `goal` key."""
    h = editor(data)
    doc = open_scenario(h)
    select(h, ("fighters", 0))
    mark_goal(h, (20, 1), (22, 2))
    assert "goal" in doc.data["fighters"][0]
    h.press("A")
    assert "goal" not in doc.data["fighters"][0]
    assert h.text("ent-goal") == SC.GOAL_HINT


def test_a_slot_takes_no_goal(data):
    h = editor(data)
    doc = open_scenario(h)
    i = next(i for i, s in enumerate(doc.data["slots"]) if s.get("label") == "First in")
    select(h, ("slots", i))
    before = json.loads(json.dumps(doc.data))
    h.presenter.focused = "placer"
    h.press("a")
    assert not h.presenter.scenario_area.zoning and doc.data == before
