"""schema.py: the models behind every validator, and their messages (the project's wording, not pydantic's)."""

from __future__ import annotations

import copy

import pytest
from conftest import action
from conftest import sheet as definition

from fights.engine import balance as B
from fights.engine import resolve as R
from fights.engine.steps.migrate import migrate_action
from fights.engine import schema as S


def sheet(name: str, stats: dict | None = None, actions: list | None = None, **extra) -> dict:
    """A sheet as an older file has it: with a `current_status` left over (the schema checks its shape)."""
    data = definition(name, stats, actions, **extra)
    data["current_status"] = copy.deepcopy(data["starting_status"])
    return data


def test_shipped_records_validate():
    for o in R.common_objects():
        assert S.check_object(o) is None, o["name"]
    for t in R.common_creatures():
        assert S.check_creature(t) is None, t["id"]
    for a in R.common_actions():
        assert S.action_errors(a) == [], a["id"]


def test_field_sets_come_from_the_models():
    assert {"roll", "before", "always", "on_hit", "on_crit", "on_miss"} <= S.ACTION_FIELDS
    assert "source" not in S.ACTION_FIELDS and "attack" not in S.ACTION_FIELDS
    assert S.ROLL_FIELDS == {"attack", "defense", "to_hit", "charge", "against"}
    assert "target_tags_any" in S.REQUIRES_FIELDS
    assert S.STEP_FIELDS["push"] == {"cells", "min_margin"}
    assert len(S.STEP_KINDS) == 35 and set(S.STEP_KINDS) == set(S.STEP_MODELS)
    assert R.CREATURE_KEYS == S.CREATURE_FIELDS
    assert {"hp", "conditions", "holding"} <= S.STATUS_FIELDS


@pytest.mark.parametrize(
    "patch, msg",
    [
        ({"zap": 1, "zip": 2}, "unknown fields ['zap', 'zip']"),
        ({"requires": {"x": 1, "y": 2}}, "unknown requires keys ['x', 'y']"),
        (
            {"on_hit": [{"step": "submission", "hold": {"turns": 1}}]},
            "on_hit[0] submission.hold: unknown keys ['turns']",
        ),
        ({"on_hit": [{"step": "submission", "lock_at": 0}]}, "on_hit[0] submission: lock_at must be an integer >= 1"),
        ({"on_hit": [{"step": "compel", "category": "brawl", "resist": {}}]}, "on_hit[0] compel: category"),
        ({"on_hit": [{"step": "compel", "category": "strike"}]}, "on_hit[0] compel: missing 'resist'"),
        ({"on_hit": [{"step": "compel", "resist": {}}]}, "on_hit[0] compel: needs a category and/or action ids"),
        ({"on_hit": [{"step": "break_holds", "range": "far"}]}, "on_hit[0] break_holds: range"),
        ({"target": "self", "on_hit": [{"step": "break_holds"}]}, "on_hit[0] break_holds: only on an opponent action"),
        ({"on_hit": [{"step": "zap"}]}, "on_hit[0]: unknown step 'zap'"),
        ({"on_miss": [{"step": "damage", "dice": "1d4"}]}, "on_miss[0] damage: can't go in on_miss"),
        (
            {"on_hit": [{"step": "damage", "dice": "1d4"}, {"step": "push", "cells": 0}]},
            "on_hit[1] push: cells must be an integer >= 1",
        ),
        ({"on_hit": [{"step": "push", "cells": 1}, {"step": "push", "cells": 2}]}, "push appears twice"),
        ({"on_hit": [{"step": "catch_breath", "stamina": 2}]}, "on_hit[0] catch_breath: only on a self action"),
        ({"before": [{"step": "dash"}], "on_hit": [{"step": "unclinch"}]}, "dash and unclinch can't be combined"),
        ({"on_hit": [{"step": "condition", "cond": "sleepy"}]}, "on_hit[0] condition: unknown condition 'sleepy'"),
        ({"on_hit": [{"step": "condition", "cond": ["prone"]}]}, "on_hit[0] condition: unknown condition ['prone']"),
        ({"on_crit": [{"step": "condition", "cond": "dazed", "for": 2}]}, "on_crit[0] condition: unknown keys ['for']"),
        (
            {"on_hit": [{"step": "condition", "cond": "dazed", "turns": 0}]},
            "on_hit[0] condition: turns must be an integer >= 1",
        ),
        ({"on_hit": [{"step": "condition", "cond": "dazed", "min_margin": "2"}]}, "min_margin must be an integer"),
        (
            {"on_miss": [{"step": "condition", "on": "self", "cond": "prone", "min_margin": 2}]},
            "min_margin has no effect in on_miss",
        ),
        ({"on_hit": [{"step": "flee"}]}, "on_hit[0] flee: needs range [apart] and requires.not_in_reach"),
        (
            {"on_hit": [{"step": "submission", "lock_at": 2, "pass_out": {"at": 1}}]},
            "pass_out.at can't come before lock_at",
        ),
        ({"roll": {"attack": "STR|LCK", "defense": "AGI"}}, "roll.attack must be a stat or 'A|B'"),
        ({"roll": {"attack": "STR", "defense": "AGI", "to_hit": True}}, "roll.to_hit must be an integer"),
        ({"roll": None}, "roll must be an object"),
        ({"range": ["near"]}, "range: must be 'apart', 'striking' or 'clinch'"),
        ({"requires": {"target_has_any": [["prone", "sleepy"]]}}, "unknown condition 'sleepy'"),
        ({"category": "kung_fu"}, "category must be"),
        ({"narration": None}, "narration must be a non-empty string"),
    ],
)
def test_action_messages(patch, msg):
    errors = S.action_errors(action(**patch))
    assert any(msg in e for e in errors), errors


def test_loose_check_ignores_what_only_the_editor_rejects():
    assert S.action_condition_error(action(zap=1, cost=-3)) is None
    assert S.action_condition_error({"requires": "anything"}) is None
    bad = {"on_hit": [{"step": "condition", "cond": "sleepy"}]}
    assert S.action_condition_error(action(**bad)) == "on_hit[0] condition: unknown condition 'sleepy'"


@pytest.mark.parametrize(
    "patch, msg",
    [
        ({"name": ""}, "missing 'name'"),
        ({"damage": "1d7"}, "damage must look like 1d8"),
        ({"requires": {"STR": 11}}, "requires must map stats"),
        ({"range_mod": {"clinch": -11}}, "range_mod must map"),
        ({"bleeds": "yes"}, "bleeds must be true or false"),
        ({"heft": 3}, "unknown fields ['heft']"),
        ({"weight": 0}, "weight must be an integer >= 1"),
    ],
)
def test_object_messages(patch, msg):
    assert msg in S.check_object({"name": "pipe", "tags": ["heavy"], **patch})


def lint(data: dict) -> list[str]:
    return S.sheet_errors(data)


def test_sheet_messages():
    good = sheet("A", tags=["cop"], tier="fit", reasons={}, notes="prose keys are free")
    assert lint(good) == []
    assert lint(dict(good, stats={**good["stats"], "LCK": 3})) == ["unknown stats ['LCK']"]
    assert lint(dict(good, name=" ")) == ["missing 'name'"]
    assert lint(dict(good, actions=[action(), action()])) == ["duplicate action id 'test_hit'"]

    def status_patch(key, **kw):
        bad = copy.deepcopy(good)
        bad[key].update(kw)
        return lint(bad)

    assert status_patch("current_status", stamina=11) == ["current_status: stamina must be between 0 and max_stamina"]
    assert status_patch("current_status", conditions={"sleepy": 1}) == [
        "current_status.conditions: unknown conditions ['sleepy']"
    ]
    assert status_patch("current_status", holding={"name": "pipe", "damage": "2x"})[0].startswith(
        "current_status.holding.damage must look like"
    )
    assert status_patch("starting_status", hp=10) == ["starting_status must be fresh (full HP, no conditions)"]
    bad = copy.deepcopy(good)
    del bad["current_status"]["low_hp_checked"]
    assert lint(bad) == ["missing 'current_status.low_hp_checked'"]
    # a fight adds keys to the status: still fine
    assert status_patch("current_status", knockdowns=1, submission_hold=None) == []


def test_no_current_status_is_fine():
    from fights.engine import balance as B

    data = sheet("A", tier="fit")
    del data["current_status"]
    assert S.load_error(data) is None and lint(data) == []
    assert B.LEFTOVER not in B.lint_sheet(data)[1]


def test_a_leftover_current_status_is_a_warning():
    from fights.engine import balance as B

    data = sheet("A", tier="fit")
    data["current_status"].update(knockdowns=1, submission_hold=None)
    errors, warnings = B.lint_sheet(data)
    assert errors == [] and B.LEFTOVER in warnings
    assert B.LEFTOVER == ("current_status is left over from before fight states: only resuming an old fight reads it")


def test_load_tier_is_lenient_where_load_was():
    data = sheet("A", stats={"LCK": 3}, actions=[action(cost=-1)])  # extra stat, an action the editor rejects
    data["current_status"]["conditions"] = {"sleepy": 1}
    assert S.load_error(data) is None
    assert S.load_error({k: v for k, v in data.items() if k != "actions"}) == "missing 'actions'"


@pytest.mark.parametrize("key", ["initiative", "hp", "stamina", "side", "lethality"])
def test_explicit_null_is_not_absent_creature(key):
    """An absent optional field takes its default; an explicit null would reach the engine (max_hp None)."""
    assert key in S.check_creature({**R.creature_template("wolf"), key: None})


@pytest.mark.parametrize("key", ["roll", "narration"])
def test_explicit_null_is_not_absent_action(key):
    assert any(key in e for e in S.action_errors(action(**{key: None})))


def test_ai_style():
    assert S.sheet_errors(sheet("A", ai_style="trickster")) == [] and S.load_error(sheet("A", ai_style="tank")) is None
    msg = "ai_style must be 'brawler', 'grappler', 'dodger', 'trickster' or 'tank'"
    assert S.sheet_errors(sheet("A", ai_style="ninja")) == [msg]
    assert S.load_error(sheet("A", ai_style="ninja")) == msg
    assert R.STYLES == B.STYLES == ("brawler", "grappler", "dodger", "trickster", "tank")


@pytest.mark.parametrize("key", ["side", "lethality", "initiative", "ai_style"])
def test_explicit_null_is_not_absent_sheet(key):
    assert any(key in e for e in S.sheet_errors(sheet("A", **{key: None})))


@pytest.mark.parametrize(
    "rows, legend",
    [
        (["##", "##"], {"#": {"name": "the wall", "blocks": True}}),
        (["#.", ".#"], {"#": {"name": "the wall", "blocks": True}, ".": {"name": "rubble", "blocks": True}}),
    ],
)
def test_map_needs_a_cell_to_stand_on(rows, legend):
    assert S.map_error({"name": "Box", "rows": rows, "legend": legend}) == "the map has no cell to stand on"


def test_map_with_one_standable_cell_is_fine():
    assert S.map_error({"name": "Box", "rows": ["#.", "##"], "legend": {"#": {"name": "w", "blocks": True}}}) is None


def box(legend_entry: dict, glyph: str = "h") -> dict:
    return {
        "name": "Box",
        "rows": ["#" + glyph + "."],
        "legend": {"#": {"name": "w", "blocks": True}, glyph: legend_entry},
    }


@pytest.mark.parametrize(
    "entry, msg",
    [
        ({"name": "chairs", "cost": 0}, "legend 'h': cost must be an integer >= 1"),
        ({"name": "chairs", "cost": True}, "legend 'h': cost must be an integer"),
        ({"name": "chairs", "opaque": "yes"}, "legend 'h': opaque must be true or false"),
        (
            {"name": "chairs", "effects": [{"when": "enter"}]},
            "legend 'h': effects: an effect needs conditions or damage",
        ),
        (
            {"name": "chairs", "effects": [{"when": "leave", "damage": "1d4"}]},
            "legend 'h': effects.when: must be 'enter', 'stay' or 'shoved'",
        ),
        (
            {"name": "chairs", "effects": [{"when": "enter", "damage": "1x4"}]},
            "legend 'h': effects.damage: must look like 1d6",
        ),
        (
            {"name": "chairs", "effects": [{"when": "enter", "conditions": ["sleepy"]}]},
            "legend 'h': effects.conditions: unknown condition 'sleepy'",
        ),
        (
            {"name": "chairs", "effects": [{"when": "enter", "damage": "1d4", "check": {"stat": "LCK", "dc": 6}}]},
            "legend 'h': effects.check.stat: must be a stat or 'A|B'",
        ),
        (
            {"name": "chairs", "effects": [{"when": "enter", "damage": "1d4", "check": {"stat": "AGI"}}]},
            "legend 'h': missing 'effects.check.dc'",
        ),
        (
            {"name": "chairs", "effects": [{"when": "enter", "damage": "1d4", "text": "takes 3 cuts"}]},
            "legend 'h': effects.text: must have no digits",
        ),
        (
            {"name": "chairs", "effects": [{"when": "enter", "damage": "1d4", "zap": 1}]},
            "legend 'h': unknown effects keys ['zap']",
        ),
    ],
)
def test_legend_terrain_messages(entry, msg):
    err = S.map_error(box(entry))
    assert err is not None and msg in err, err


def test_legend_terrain_is_fine():
    entry = {
        "name": "the chairs",
        "tags": [],
        "cost": 2,
        "opaque": False,
        "effects": [
            {
                "when": "enter",
                "check": {"stat": "STR|AGI", "dc": 6},
                "conditions": ["prone", {"cond": "bleeding", "turns": 2}],
                "damage": "1d4",
                "text": "trips over a chair",
            },
            {"when": "stay", "damage": "1d6"},
            {"when": "shoved", "conditions": ["dazed"]},
        ],
    }
    assert S.map_error(box(entry)) is None
    assert {"cost", "opaque", "effects"} <= S.LEGEND_FIELDS and {"when", "check", "text"} <= S.EFFECT_FIELDS


# --------------------------------------------------------------------------- tilesets


def tileset(**kw) -> dict:
    base = {
        "name": "t",
        "tiles": {"floor": {"glyph": "· "}, "wall": {"glyph": "██", "join": "wall"}, "thing": {"fg": "#aabbcc"}},
        "defaults": [{"tags": ["wall"], "tile": "wall"}, {"tile": "thing"}],
        "floor": "floor",
        "objects": [{"tags": ["sharp"], "glyph": "/ "}, {"glyph": "o "}],
    }
    return {**base, **kw}


def test_a_minimal_tileset_is_fine():
    assert S.tileset_error(tileset()) is None
    assert S.tileset_error(tileset(_doc="notes are fine")) is None
    assert {"tiles", "defaults", "floor", "objects", "sides"} <= S.TILESET_FIELDS
    assert {"glyph", "fg", "bg", "variants", "checker", "join"} <= S.TILE_FIELDS


@pytest.mark.parametrize(
    "change, msg",
    [
        (lambda t: t["tiles"].update(brick={"glyph": "🧱 "}), "glyph '🧱' is not single-width"),
        (lambda t: t["tiles"]["floor"].update(variants=["· ", "́ "]), "is not single-width"),
        (lambda t: t["tiles"]["floor"].update(glyph="·"), "tiles.floor.glyph must be exactly 2 characters"),
        (lambda t: t["tiles"]["floor"].update(fg="red"), "tiles.floor.fg must be a colour '#rrggbb' or 'default'"),
        (lambda t: t["tiles"]["thing"].update(lines="dotted"), "tiles.thing.lines"),
        (lambda t: t.update(defaults=[{"tags": ["wall"], "tile": "wall"}]), "the last default rule must have no tags"),
        (lambda t: t.update(defaults=[{"blocks": True, "tile": "wall"}]), "the last default rule must have no tags"),
        (lambda t: t.update(defaults=[{"tile": "stone"}]), "unknown tile 'stone'"),
        (lambda t: t.update(floor="sand"), "unknown tile 'sand'"),
        (lambda t: t.update(objects=[{"tags": ["sharp"], "glyph": "/ "}]), "the last object rule must have no tags"),
        (lambda t: t.update(sides=["#12345"]), "sides: must be a colour"),
        (lambda t: t.update(zap=1), "unknown fields ['zap']"),
    ],
)
def test_tileset_messages(change, msg):
    t = tileset()
    change(t)
    err = S.tileset_error(t)
    assert err is not None and msg in err, err


def test_a_legend_entry_names_a_tile():
    legend = {"#": {"name": "w", "blocks": True, "tile": "stone_wall"}}
    assert S.map_error({"name": "Box", "rows": ["#."], "legend": legend}) is None
    legend["#"]["tile"] = "Stone Wall"
    assert (
        S.map_error({"name": "Box", "rows": ["#."], "legend": legend})
        == "legend '#': tile must be snake_case (a-z, 0-9, _)"
    )


@pytest.mark.parametrize(
    "entry, msg",
    [
        ({"name": "a lamp", "light": 0}, "legend 'h': light must be an integer from 1 to 20"),
        ({"name": "a lamp", "light": 21}, "legend 'h': light must be an integer from 1 to 20"),
        ({"name": "a lamp", "light": True}, "legend 'h': light must be an integer from 1 to 20"),
        ({"name": "a lamp", "light": 3, "light_color": "yellow"}, "legend 'h': light_color must be a colour '#rrggbb'"),
        ({"name": "a lamp", "light_color": "#ffcc66"}, "legend 'h': light_color needs a light"),
        (
            {"name": "a plate", "hidden": True, "light": 2, "effects": [{"when": "enter", "damage": "1d4"}]},
            "legend 'h': a hidden entry can't give light (it would give itself away)",
        ),
    ],
)
def test_light_messages(entry, msg):
    """Scenario "A light too far" (light 21 refused, 1 to 20 named) and the other legend light messages."""
    err = S.map_error(box(entry))
    assert err is not None and msg in err, err


def test_lights_are_fine():
    assert S.map_error(box({"name": "a lamp", "blocks": True, "light": 4, "light_color": "#ffcc66"})) is None
    assert S.map_error(box({"name": "a beacon", "light": 20})) is None  # Scenario "A big light"
    assert {"light", "light_color"} <= S.LEGEND_FIELDS and {"light", "light_color"} <= S.TILE_FIELDS
    t = tileset()
    t["tiles"]["thing"].update(light=3, light_color="#ff8800")
    assert S.tileset_error(t) is None
    t["tiles"]["thing"].update(light=20)
    assert S.tileset_error(t) is None
    t["tiles"]["thing"].update(light=21)
    assert "tiles.thing.light must be an integer from 1 to 20" in S.tileset_error(t)
    del t["tiles"]["thing"]["light"]
    assert "light_color needs a light" in S.tileset_error(t)


def test_a_liquid_tile():
    """Scenario "A liquid tile": a tile with `"liquid": "water"` is accepted (liquid-surfaces)."""
    t = tileset()
    t["tiles"]["pond"] = {"glyph": "≈≈", "fg": "#5ab0e0", "bg": "#10263a", "liquid": "water"}
    assert S.tileset_error(t) is None
    t["tiles"]["pond"]["liquid"] = "lava"
    assert S.tileset_error(t) is None
    assert "liquid" in S.TILE_FIELDS


def test_a_tile_with_flames():
    """A tile's `flames` is accepted as "fire", display only, and nothing else (standing-flames)."""
    t = tileset()
    t["tiles"]["thing"]["flames"] = "fire"
    assert S.tileset_error(t) is None
    t["tiles"]["thing"]["flames"] = "smoke"
    assert "flames" in S.tileset_error(t)


def test_an_unknown_liquid():
    """Scenario "An unknown liquid": `"liquid": "oil"` is rejected, naming `liquid` and the values it may take."""
    t = tileset()
    t["tiles"]["thing"]["liquid"] = "oil"
    err = S.tileset_error(t)
    assert err is not None and "liquid" in err and "water" in err and "lava" in err, err


def test_a_wet_tile():
    """Scenario "A wet tile": `{"glyph": "~ ", "fg": "#5a8ab0", "wet": "water"}` is accepted (wet-surfaces), oil too."""
    t = tileset()
    t["tiles"]["puddle"] = {"glyph": "~ ", "fg": "#5a8ab0", "wet": "water"}
    assert S.tileset_error(t) is None
    t["tiles"]["puddle"]["wet"] = "oil"
    assert S.tileset_error(t) is None
    assert "wet" in S.TILE_FIELDS


def test_an_unknown_wet_surface():
    """Scenario "An unknown wet surface": `"wet": "lava"` is rejected, naming `wet` and the values it may take."""
    t = tileset()
    t["tiles"]["thing"]["wet"] = "lava"
    err = S.tileset_error(t)
    assert err is not None and "wet" in err and "water" in err and "oil" in err, err


def test_wet_and_liquid_at_once():
    """Scenario "Wet and liquid at once": a tile with `"liquid": "water"` and `"wet": "water"` is rejected."""
    t = tileset()
    t["tiles"]["thing"].update(liquid="water", wet="water")
    err = S.tileset_error(t)
    assert err is not None and "wet" in err and "liquid" in err, err


# --------------------------------------------------------------------------- lighting-config


def test_a_brighter_breath():
    """Scenario "A brighter breath": the creature action fire_breath with a light (brightness 2, #ffd060) loads."""
    import copy

    drake = copy.deepcopy(R.creature_template("drake"))
    breath = next(a for a in drake["actions"] if a["id"] == "fire_breath")
    breath["light"] = {"brightness": 2, "color": "#ffd060"}
    assert S.check_creature(drake) is None
    assert S.action_errors(breath) == []
    assert S.action_errors({**breath, "light": {"brightness": 2, "color": "#ffd060", "radius": 4.5}}) == []
    assert S.action_errors({**breath, "light": {"brightness": 100, "radius": 20}}) == []  # the caps themselves


@pytest.mark.parametrize(
    ("light", "named"),
    [
        ({"brightness": -1}, "light.brightness"),
        ({"brightness": 101}, "light.brightness"),
        ({"radius": 0}, "light.radius"),
        ({"radius": 20.5}, "light.radius"),
        ({"color": "orange"}, "light.color"),
        ({"glare": 1}, "light"),
    ],
)
def test_an_effect_light_out_of_range(light, named):
    """Scenario "Out of range": an action with `"light": {"brightness": -1}` (and the other bounds) is refused,
    naming the field."""
    found = S.action_errors(action(light=light))
    assert found and any(named in e for e in found), found


def test_a_null_light():
    """Scenario "Null light": `"light": null` is refused as an explicit null."""
    assert any("light" in e for e in S.action_errors(action(light=None)))


def test_a_light_on_an_action_never_fiery_warns():
    """A light on an action whose steps give no burning: accepted, with a lint warning that it lights nothing."""
    plain = action(light={"brightness": 2})
    assert S.action_errors(plain) == []
    assert any("light" in w for w in B.light_warnings(plain))
    fiery = action(light={"brightness": 2}, on_hit=[{"step": "condition", "cond": "burning"}])
    assert B.light_warnings(fiery) == []


def test_a_lighting_with_an_unknown_key():
    """Scenario "An unknown key": a lighting.json with `"exposure": 2` is refused, naming exposure; notes pass."""
    found = S.lighting_errors({"exposure": 2})
    assert found and "exposure" in found[0]
    assert S.lighting_errors({"_doc": "a note", "glow": 0.2}) == []


@pytest.mark.parametrize(
    ("data", "named"),
    [
        ({"ambient": 2}, "ambient"),
        ({"glow": -0.1}, "glow"),
        ({"tint": "half"}, "tint"),
        ({"eye": {"key": 1}}, "eye.key"),
        ({"eye": {"min": 0}}, "eye.min"),
        ({"eye": {"max": 101}}, "eye.max"),
        ({"eye": {"min": 3, "max": 2}}, "eye.max"),
        ({"eye": {"open_s": 0}}, "eye.open_s"),
        ({"eye": {"close_s": 11}}, "eye.close_s"),
        ({"effects": {"brightness": 100.5}}, "effects.brightness"),
        ({"effects": {"color": "#fff"}}, "effects.color"),
        ({"eye": None}, "eye"),
    ],
)
def test_the_lighting_files_bounds(data, named):
    """The lighting file's fields: a value out of range or of a wrong type is refused, naming the key."""
    found = S.lighting_errors(data)
    assert found and named in found[0], found


# web-map-3d: a tile's 3D shape


def test_a_standing_tile():
    """Scenario "A standing tile": a tile with `height` 0.5, `inset` 0.06 and `face` "plank" is accepted."""
    t = tileset()
    t["tiles"]["table"] = {"glyph": "▤▤", "fg": "#d09a5c", "bg": "#3b2814", "height": 0.5, "inset": 0.06, "face": "plank"}
    assert S.tileset_error(t) is None
    assert {"height", "inset", "face"} <= set(S.TILE_FIELDS)


def test_too_tall():
    """Scenario "Too tall": `"height": 4` is rejected, naming `height` (a bool or a negative one too)."""
    for bad in (4, -1, True, "1"):
        t = tileset()
        t["tiles"]["thing"]["height"] = bad
        err = S.tileset_error(t)
        assert err is not None and "height" in err, (bad, err)


def test_an_unknown_face():
    """Scenario "An unknown face": `"face": "marble"` is rejected, naming `face` and the faces it accepts."""
    t = tileset()
    t["tiles"]["thing"].update(height=1, face="marble")
    err = S.tileset_error(t)
    assert err is not None and "face" in err and all(f in err for f in S.FACES), err


def test_a_face_with_no_height():
    """Scenario "A face with no height": `"face": "brick"` without `height` is rejected; so is an `inset` alone."""
    for extra in ({"face": "brick"}, {"inset": 0.1}):
        t = tileset()
        t["tiles"]["thing"].update(extra)
        err = S.tileset_error(t)
        assert err is not None and "height" in err, (extra, err)
