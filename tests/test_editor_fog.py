"""The fog fields of the map form and the scenario form (editor, "Fog in the map and scenario forms"), on the
presenter harness: no app, no marker."""

from __future__ import annotations

import json

from fights.present.editor import fog as FG
from test_editor import data  # noqa: F401  the fixture
from test_editor_presenter_maps import editor, open_map
from test_editor_scenarios_web import editor as scenario_editor
from test_editor_scenarios_web import open_scenario


def test_a_foggy_alley(data):
    """Scenario "A foggy alley": the alley's fog density set to 0.4 and saved: the file has "fog": {"density": 0.4};
    back to 0 and saved: no key."""
    h = editor(data)
    doc = open_map(h, "Night Alley")
    path = doc.source.path
    values = [v for _, v in h.find("map-fog").options]
    assert values[0] == FG.NONE and "0.4" in values and values[-1] == "1" and len(values) == FG.STEPS + 1
    h.pick("map-fog", "0.4")
    assert doc.data["fog"] == {"density": 0.4}
    h.press("ctrl+s")
    assert json.loads(path.read_text(encoding="utf-8"))["fog"] == {"density": 0.4}
    h.set_field("map-fog-color", "#202830")
    assert doc.data["fog"] == {"density": 0.4, "color": "#202830"}
    h.set_field("map-fog-color", "")
    assert doc.data["fog"] == {"density": 0.4}
    h.pick("map-fog", FG.NONE)
    assert "fog" not in doc.data
    h.press("ctrl+s")
    assert "fog" not in json.loads(path.read_text(encoding="utf-8"))
    tip = h.find("map-fog").tooltip
    assert tip and "density" in tip


def test_a_clear_night(data):
    """Scenario "A clear night": "no fog" picked on a scenario whose map has fog, and saved: "fog": false."""
    alley = data / "maps" / "alley.json"
    rec = json.loads(alley.read_text(encoding="utf-8"))
    alley.write_text(json.dumps({**rec, "fog": {"density": 0.5}}, indent=2), encoding="utf-8")
    h = scenario_editor(data)
    doc = open_scenario(h)
    path = doc.source.path
    assert h.find("scn-fog-mode").value == FG.AS_MAP and "fog" not in doc.data
    h.pick("scn-fog-mode", FG.CLEAR)
    assert doc.data["fog"] is False
    h.press("ctrl+s")
    assert json.loads(path.read_text(encoding="utf-8"))["fog"] is False
    h.pick("scn-fog-mode", FG.OWN)
    assert doc.data["fog"] == {"density": FG.DEFAULT_DENSITY}
    h.pick("scn-fog", "0.2")
    assert doc.data["fog"] == {"density": 0.2}
    h.pick("scn-fog-mode", FG.AS_MAP)
    assert "fog" not in doc.data
    assert all(h.find(cid).tooltip for cid in ("scn-fog-mode", "scn-fog", "scn-fog-color"))
