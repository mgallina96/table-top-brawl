"""The scenario form's `count` and a preset's zone (scenario-creature-counts), on the editor presenter's harness."""

from __future__ import annotations

from fights.present.editor import scenarios as SC
from fights.present.editor import scnform as SF
from test_editor import data, mirror  # noqa: F401  the fixture
from test_editor_presenter import fewer_sims  # noqa: F401  (autouse)
from test_editor_scenarios_web import editor, open_scenario, select

PRESET = ("fighters", 0)


def mark_zone(h, a: tuple[int, int], b: tuple[int, int]) -> None:
    """`z` on the placer, Enter on the two corners."""
    h.presenter.focused = "placer"
    h.press("z")
    placer = h.presenter.maps["placer"]
    placer.cursor = a
    h.press("enter")
    placer.cursor = b
    h.press("enter")


def in_a_zone(data_dir) -> tuple:
    """The harness on Dogs in the Alley, its first guard dog moved to the zone 20,3 to 23,5."""
    h = editor(data_dir)
    doc = open_scenario(h)
    select(h, PRESET)
    mark_zone(h, (20, 3), (23, 5))
    return h, doc


def hidden(h, cid: str) -> bool:
    return all(h.find(cid).style.get(k) == v for k, v in SF.HIDE.items())


def test_a_zone_for_a_preset(data):
    """editor, "A zone for a preset": the preset has the zone and no `at`, and the placer shades it."""
    h = editor(data)
    doc = open_scenario(h)
    select(h, PRESET)
    h.presenter.focused = "placer"
    h.presenter.maps["placer"].cursor = (22, 4)
    h.press("enter")
    assert doc.data["fighters"][0]["at"] == [22, 4]
    mark_zone(h, (20, 3), (23, 5))
    e = doc.data["fighters"][0]
    assert e["zone"] == [20, 3, 23, 5] and "at" not in e
    grid = h.presenter.scenario_area.grid
    shaded = SC.placer_layers(h.presenter.model, doc, None, grid).zones
    assert {(x, y) for x in range(20, 24) for y in range(3, 6)} <= shaded


def test_moving_a_counted_preset(data):
    """editor, "Moving a counted preset": it keeps its zone, a notice says to mark one."""
    h, doc = in_a_zone(data)
    h.set_field("ent-count", "6")
    undo = len(doc.undo)
    h.presenter.focused = "placer"
    h.presenter.maps["placer"].cursor = (22, 4)
    h.press("enter")
    e = doc.data["fighters"][0]
    assert e["zone"] == [20, 3, 23, 5] and "at" not in e and len(doc.undo) == undo
    assert "z marks" in h.notifications[-1][0]


def test_a_single_preset_moves_out_of_its_zone(data):
    h, doc = in_a_zone(data)
    h.presenter.focused = "placer"
    h.presenter.maps["placer"].cursor = (22, 4)
    h.press("enter")
    e = doc.data["fighters"][0]
    assert e["at"] == [22, 4] and "zone" not in e


def test_six_guard_dogs(data):
    """editor, "Six guard dogs": `count` 6, and the entry list says so with its zone (one undo step)."""
    h, doc = in_a_zone(data)
    undo = len(doc.undo)
    h.set_field("ent-count", "6")
    assert doc.data["fighters"][0]["count"] == 6 and len(doc.undo) == undo + 1
    line = next(o for o in h.options("entries") if "×6" in o)
    assert "Guard dog ×6" in line and "zone 20,3" in line


def test_back_to_one(data):
    """editor, "Back to one": emptied, and 1, remove the key; an empty field over no count is no undo step."""
    h, doc = in_a_zone(data)
    undo = len(doc.undo)
    h.set_field("ent-count", "")
    assert len(doc.undo) == undo
    h.set_field("ent-count", "6")
    h.set_field("ent-count", "")
    assert "count" not in doc.data["fighters"][0]
    h.set_field("ent-count", "6")
    h.set_field("ent-count", "1")
    assert "count" not in doc.data["fighters"][0]


def test_a_bad_count_is_the_schemas_problem(data):
    h, doc = in_a_zone(data)
    h.set_field("ent-count", "0")
    assert doc.data["fighters"][0]["count"] == 0
    assert "count" in h.text("problems")


def test_not_for_a_sheet(data):
    """editor, "Not for a sheet": hidden for a sheet, a slot and an object; shown for a creature preset."""
    h = editor(data)
    doc = open_scenario(h)
    select(h, PRESET)
    assert not hidden(h, "ent-count-line")
    doc.data["fighters"][1] = {"sheet": "fighters/aida_grassi.json", "at": [5, 5]}
    h.presenter.scenario_area.edited()
    select(h, ("fighters", 1))
    assert hidden(h, "ent-count-line")
    select(h, ("slots", 0))
    assert hidden(h, "ent-count-line")
    select(h, ("objects", 0))
    assert hidden(h, "ent-count-line")


def test_a_wave_fighter_takes_a_count(data):
    h = editor(data)
    doc = open_scenario(h)
    sel = next(s for s in map(SC.sel_of, h.option_ids("entries")) if s[0] == "wave_fighters")  # the fourth dog
    select(h, sel)
    assert not hidden(h, "ent-count-line")
    h.set_field("ent-count", "3")
    assert doc.entry(sel)["count"] == 3


def test_the_next_label(data):
    """editor, "The next label": three in the first entry, the next guard dog is the fourth."""
    h, doc = in_a_zone(data)
    h.set_field("ent-count", "3")
    assert doc.data["fighters"][1]["creature"] == "guard_dog"
    assert "Guard dog 4" in h.options("entries")[1]


def test_a_count_needs_a_zone(data):
    """editor, "A count needs a zone": the schema's problem, gone once `z` marks a zone."""
    h = editor(data)
    doc = open_scenario(h)
    select(h, PRESET)
    h.set_field("ent-count", "2")
    assert doc.data["fighters"][0]["count"] == 2
    assert "give a 'zone'" in h.text("problems")
    mark_zone(h, (20, 3), (23, 5))
    assert "give a 'zone'" not in h.text("problems")
