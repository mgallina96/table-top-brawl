"""The scenario form's `creature` field: an entry switched to another creature, on the editor presenter's harness."""

from __future__ import annotations

import pytest
from textual.widgets import Select

import test_editor as TE
from editor_harness import editor_app
from fight_harness import until
from fights.present.editor import scenarios as SC
from fights.present.editor import scnform as SF
from test_editor import data, mirror  # noqa: F401  the fixture
from test_editor_presenter import fewer_sims  # noqa: F401  (autouse)
from test_editor_scenarios_web import editor, open_scenario, select

LINE = "ent-creature-line"
SECOND = ("fighters", 1)  # at 28,5: a large creature there would stand on the third dog, at 29,6


def hidden(h) -> bool:
    return all(h.find(LINE).style.get(k) == v for k, v in SF.HIDE.items())


def on_a_preset(d, sel: tuple = ("fighters", 0)) -> tuple:
    h = editor(d)
    doc = open_scenario(h)
    select(h, sel)
    return h, doc


def errors(h) -> str:
    return " ".join(str(n) for n in h.notifications)


def test_a_dog_becomes_a_wolf(data):
    """editor, "A dog becomes a wolf": only `creature` changes, in one undo step, and the list follows."""
    h, doc = on_a_preset(data)
    before = dict(doc.data["fighters"][0])
    undo = len(doc.undo)
    h.pick("ent-creature", "wolf")
    assert doc.data["fighters"][0] == before | {"creature": "wolf"}
    assert len(doc.undo) == undo + 1
    assert h.find("ent-creature").value == "wolf"
    assert "Wolf 1" in SC.entry_label(doc, SC.entry_names(h.presenter.model, doc), ("fighters", 0))
    h.presenter.focused = "ent-creature"
    h.press("ctrl+z")
    assert doc.data["fighters"][0] == before
    assert h.find("ent-creature").value == "guard_dog"


def test_a_wave_fighter_switches_too(data):
    h = editor(data)
    doc = open_scenario(h)
    sel = next(s for s in map(SC.sel_of, h.option_ids("entries")) if s[0] == "wave_fighters")
    select(h, sel)
    h.pick("ent-creature", "bear")
    assert doc.entry(sel)["creature"] == "bear"


def test_too_big_for_the_cell(data):
    """editor, "Too big for the cell": the reason is said, the entry keeps its creature, no undo step."""
    h, doc = on_a_preset(data, SECOND)
    undo = len(doc.undo)
    h.pick("ent-creature", "cyclops")
    assert doc.entry(SECOND)["creature"] == "guard_dog" and len(doc.undo) == undo
    assert h.find("ent-creature").value == "guard_dog"
    assert "share cell" in errors(h)


def test_a_bigger_one_that_fits(data):
    h, doc = on_a_preset(data)
    doc.data["fighters"][0]["at"] = [20, 4]  # open alley, clear of the other dogs
    h.pick("ent-creature", "cyclops")
    assert doc.data["fighters"][0]["creature"] == "cyclops"


def test_a_big_creature_added_is_checked_whole(data):
    """Adding a preset checks its whole footprint, as moving one does."""
    h, doc = on_a_preset(data)
    n = len(doc.data["fighters"])
    h.presenter.scenario_area.add_entry("fighters", {"creature": "cyclops", "at": [28, 3]})  # its 2x2 reaches 29,4
    assert len(doc.data["fighters"]) == n and "share cell" in errors(h)


def test_not_for_a_sheet_or_a_slot(data):
    """editor, "Not for a sheet or a slot": hidden for both, and shown for a creature."""
    h, doc = on_a_preset(data)
    assert not hidden(h)
    select(h, ("slots", 0))
    assert hidden(h)
    doc.data["fighters"][1] = {"sheet": "pete_rammer.json", "at": [28, 5], "side": "dogs"}
    select(h, SECOND)
    assert hidden(h)
    h.presenter.scenario_area.creature_changed("wolf")
    assert "creature" not in doc.data["fighters"][1]


def test_an_unknown_creature(data):
    """editor, "An unknown creature": shown as its own choice."""
    h, doc = on_a_preset(data)
    doc.data["fighters"][1]["creature"] = "unicorn"
    select(h, SECOND)
    field = h.find("ent-creature")
    assert field.value == "unicorn" and ("unicorn (unknown)", "unicorn") in field.options


@pytest.mark.tui_editor
def test_the_field_in_the_textual_editor(data):
    """The choice is drawn and followed in Textual: switched, moved to another entry, refused."""

    async def test(app, pilot):
        doc = await TE.open_scenario(app, pilot, "Dogs in the Alley")
        await TE.select_entry(app, pilot, "fighters", 0)
        choice = app.main.query_one("#ent-creature", Select)
        assert choice.value == "guard_dog"
        choice.value = "wolf"
        await until(pilot, lambda: doc.data["fighters"][0]["creature"] == "wolf")
        await TE.select_entry(app, pilot, "fighters", 1)
        await until(pilot, lambda: app.main.query_one("#ent-creature", Select).value == "guard_dog")
        assert doc.data["fighters"][0]["creature"] == "wolf"
        assert doc.data["fighters"][1]["creature"] == "guard_dog"
        app.main.query_one("#ent-creature", Select).value = "cyclops"  # on the third dog: refused, the field goes back
        await until(pilot, lambda: app.main.query_one("#ent-creature", Select).value == "guard_dog")
        assert doc.data["fighters"][1]["creature"] == "guard_dog"

    TE.drive(editor_app(data), test)
