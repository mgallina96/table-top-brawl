"""The scenario form's `holding`, `pack` and `worn` (scenario-entry-loadout), on the editor presenter's harness."""

from __future__ import annotations

import json
from pathlib import Path

from fights.present import kit as K
from fights.present.editor import fields as FF
from fights.present.editor import scenarios as SC
from fights.present.editor import scnform as SF
from test_editor import data, mirror  # noqa: F401  the fixture
from test_editor_presenter import fewer_sims  # noqa: F401  (autouse)
from test_editor_scenarios_web import editor, open_scenario, select

PRESET = ("fighters", 0)
LINES = ("ent-holding-line", "ent-pack-line", "ent-worn-line")
OWN = {"name": "grandfather's razor", "tags": ["sharp", "swingable"], "damage": "1d4"}


def hidden(h, cid: str) -> bool:
    return all(h.find(cid).style.get(k) == v for k, v in SF.HIDE.items())


def wave_fighter(h) -> tuple:
    return next(s for s in map(SC.sel_of, h.option_ids("entries")) if s[0] == "wave_fighters")


def common(h, name: str) -> dict:
    return next(o for o in h.presenter.model.object_templates() if o["name"] == name)


def on_a_preset(d) -> tuple:
    h = editor(d)
    doc = open_scenario(h)
    select(h, PRESET)
    return h, doc


def test_arming_a_wave(data):
    """editor, "Arming a wave": the wave fighter's `holding` is the common object's record."""
    h = editor(data)
    doc = open_scenario(h)
    sel = wave_fighter(h)
    select(h, sel)
    assert not any(hidden(h, x) for x in LINES)
    h.pick("ent-holding", "kitchen knife")
    assert doc.entry(sel)["holding"] == common(h, "kitchen knife")


def test_a_pack_by_names(data):
    """editor, "A pack by names": the two common objects' records."""
    h, doc = on_a_preset(data)
    h.set_field("ent-pack", "bandage, painkillers")
    assert doc.data["fighters"][0]["pack"] == [common(h, "bandage"), common(h, "painkillers")]


def test_worn_by_name(data):
    h, doc = on_a_preset(data)
    h.set_field("ent-worn", "leather jacket")
    assert doc.data["fighters"][0]["worn"] == [common(h, "leather jacket")]


def test_back_to_their_own(data):
    """editor, "Back to their own": emptied, no `pack` key; the blank `holding`, no `holding` key."""
    h, doc = on_a_preset(data)
    h.set_field("ent-pack", "bandage")
    h.set_field("ent-pack", "")
    assert "pack" not in doc.data["fighters"][0]
    h.pick("ent-holding", "brick")
    h.pick("ent-holding", K.BLANK)
    assert "holding" not in doc.data["fighters"][0]


def test_not_an_object_yet(data):
    """editor, "Not an object yet": a name that isn't one changes nothing, and is no undo step."""
    h, doc = on_a_preset(data)
    undo = len(doc.undo)
    h.set_field("ent-worn", "bandag")
    assert "worn" not in doc.data["fighters"][0] and len(doc.undo) == undo
    h.set_field("ent-worn", "leather jacket")
    worn = doc.data["fighters"][0]["worn"]
    h.set_field("ent-worn", "leather jacket, bandag")
    assert doc.data["fighters"][0]["worn"] == worn


def test_one_undo(data):
    """editor, "One undo": a holding chosen, one ctrl+z, no `holding` key; the field shows it."""
    h, doc = on_a_preset(data)
    undo = len(doc.undo)
    h.pick("ent-holding", "brick")
    assert len(doc.undo) == undo + 1
    h.presenter.focused = "ent-holding"
    h.press("ctrl+z")
    assert "holding" not in doc.data["fighters"][0]
    assert h.find("ent-holding").value == K.BLANK


def with_a_personal_object(d, pack: tuple = ()) -> tuple:
    """The editor on Dogs in the Alley, its file giving the first preset (a dog: no pack saves) a personal `holding`."""
    doc = open_scenario(editor(d))
    path = Path(doc.source.path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["fighters"][0]["holding"] = dict(OWN)
    if pack:
        raw["fighters"][0]["pack"] = list(pack)
    path.write_text(json.dumps(raw), encoding="utf-8")
    h = editor(d)
    doc = open_scenario(h)
    select(h, PRESET)
    return h, doc, path


def test_a_personal_object_kept(data):
    """editor, "A personal object kept": shown by its name; a save rewriting the file leaves it as it was."""
    h, doc, path = with_a_personal_object(data)
    field = h.find("ent-holding")
    assert field.value == FF.CUSTOM and (f"{OWN['name']} (own object)", FF.CUSTOM) in field.options
    h.set_field("ent-side", "hounds")  # a change elsewhere, so that the save writes
    h.press("ctrl+s")
    saved = json.loads(path.read_text(encoding="utf-8"))["fighters"][0]
    assert saved["side"] == "hounds" and saved["holding"] == OWN
    assert doc.data["fighters"][0]["holding"] == OWN


def test_a_personal_object_stays_in_a_pack_typed_on(data):
    h, doc, _ = with_a_personal_object(data, pack=(OWN,))
    assert h.find("ent-pack").value == OWN["name"]
    h.set_field("ent-pack", f"{OWN['name']}, brick")
    assert doc.data["fighters"][0]["pack"] == [OWN, common(h, "brick")]


def test_picking_the_personal_object_again_is_no_change(data):
    h, doc, _ = with_a_personal_object(data)
    undo = len(doc.undo)
    h.presenter.scenario_area.loadout_changed("ent-holding", FF.CUSTOM)
    assert doc.data["fighters"][0]["holding"] == OWN and len(doc.undo) == undo


def test_not_for_a_slot(data):
    """editor, "Not for a slot": hidden for a slot and an object; shown for a preset."""
    h, doc = on_a_preset(data)
    assert not any(hidden(h, x) for x in LINES)
    select(h, ("slots", 0))
    assert all(hidden(h, x) for x in LINES)
    if doc.data.get("objects"):
        select(h, ("objects", 0))
        assert all(hidden(h, x) for x in LINES)


def test_a_slot_takes_no_loadout(data):
    h, doc = on_a_preset(data)
    select(h, ("slots", 0))
    h.presenter.scenario_area.loadout_changed("ent-pack", "bandage")
    assert "pack" not in doc.data["slots"][0]


def test_an_odd_value_in_the_file_opens(data):
    """A malformed `pack` the schema's checks complain of still opens in the form, as nothing."""
    h, doc = on_a_preset(data)
    doc.data["fighters"][0]["pack"] = 3
    select(h, ("slots", 0))
    select(h, PRESET)
    assert h.find("ent-pack").value == ""
