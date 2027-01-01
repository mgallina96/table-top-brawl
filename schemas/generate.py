"""The JSON Schemas of the data files, for text editors: completion, help on hover and errors as you type.

    uv run python schemas/generate.py           # rewrite schemas/*.json
    uv run python schemas/generate.py --check   # only say which are out of date (exit 1)

One schema per kind of file (FILES), built from the engine's own models (fights.engine.schema), so they say what the
programs accept. Three things are added to what pydantic writes by itself:

- the shape of the models' hand-written validators (SHAPES, shape_of()), which pydantic can't see into;
- a description for every field: the model's own, else the editor form's help, else the engine's FIELD_HELP tables,
  else HELP below;
- the keys the loaders allow beside a model's: `_` notes, and a sheet's prose.

It refuses to write (naming what is missing) when a validator has no shape or a field no help, so a new one can't be
forgotten. Rules between fields ("a burst needs aim_range") and between files stay with the programs' own checks.

The files of each kind are tied to its schema in `.vscode/settings.json`, and in the `.zed/settings.json` that
`--zed` writes for this checkout (not committed: Zed needs whole addresses); tests/test_json_schemas.py checks both
against FILES.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic.json_schema import GenerateJsonSchema

from fights.engine import campaign as C
from fights.engine import portraits as PT
from fights.engine import schema as S
from fights.engine import settings as SET
from fights.engine import tournament as T
from fights.engine import vocab as V
from fights.engine import world as W
from fights.present.editor import fields as F
from fights.present.editor import maps as M

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

HERE = Path(__file__).resolve().parent
DRAFT = "http://json-schema.org/draft-07/schema#"  # the newest draft every editor supports in full
MODEL = "x-model"  # a placeholder for a model, until definitions() puts its definition in
CARRIED = "CarriedObject"  # an object that lies nowhere (carried, held, or a common one): a GameObject with no `at`
ALIASES = {CARRIED: "GameObject"}
NOTES = {"^_": {"description": "A note: any key starting with _ is ignored."}}

FILES = {  # schema -> the files it describes, under data/
    "action": "settings/*/common/actions/**/*.json",
    "object": "settings/*/common/objects/**/*.json",
    "creature": "settings/*/common/creatures/**/*.json",
    "finisher": "settings/*/common/finishers/**/*.json",
    "fighter": "settings/*/fighters/**/*.json",
    "map": "settings/*/maps/**/*.json",
    "scenario": "settings/*/scenarios/**/*.json",
    "tournament": "settings/*/tournaments/**/*.json",
    "campaign": "settings/*/campaigns/**/*.json",
    "world": "settings/*/worlds/**/*.json",
    "tileset": "settings/*/tiles/**/*.json",
    "portrait": "settings/*/portraits/**/*.json",
    "setting": "settings/*/setting.json",
    "lighting": "settings/*/lighting.json",
    "settings": "settings.json",
}


# --------------------------------------------------------------------------- the validators' shapes


def model(name: str) -> dict:
    """A placeholder for the model `name`."""
    return {MODEL: name}


def one_of(values: Iterable[str]) -> dict:
    """One of some fixed words."""
    return {"enum": list(values)}


def pattern(regex: str) -> dict:
    """A text that matches `regex` from end to end."""
    return {"type": "string", "pattern": f"^(?:{regex})$"}


def whole(low: int | None = None, high: int | None = None) -> dict:
    """A whole number, from `low` to `high` when given."""
    limits = {"minimum": low, "maximum": high}
    return {"type": "integer"} | {k: n for k, n in limits.items() if n is not None}


def listing(items: dict, *, some: bool = False) -> dict:
    """A list of `items`, with at least one when `some`."""
    return {"type": "array", "items": items} | ({"minItems": 1} if some else {})


def numbers(low: int, high: int) -> dict:
    """A cell or a zone: `low` to `high` whole numbers from 0."""
    return listing(whole(0)) | {"minItems": low, "maxItems": high}


def keyed(keys: Iterable[str], value: dict) -> dict:
    """An object with some of `keys`, each a `value`."""
    return {"type": "object", "properties": dict.fromkeys(keys, value), "additionalProperties": False}


def record(required: list[str], **properties: dict) -> dict:
    """An object with these keys alone, the `required` ones always there."""
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


def either(*shapes: dict) -> dict:
    """Any one of some shapes."""
    return {"anyOf": list(shapes)}


SNAKE = pattern(S.SNAKE.pattern)
FLAG = pattern(S.FLAG.pattern)
TEXT = {"type": "string", "pattern": r"\S"}
NO_DIGITS = {"type": "string", "pattern": r"^\D*[^\d\s]\D*$"}  # some text, with no digits
COND = one_of(V.CONDITIONS)
ANY_STAT = "|".join(V.STATS)
STAT_SPEC = pattern(rf"(?:{ANY_STAT})(?:\|(?:{ANY_STAT}))*") | {"examples": F.STAT_SPECS}
HEX = pattern(r"#[0-9a-fA-F]{6}")
OUTCOME = one_of([*S.RESULTS, S.ALWAYS])
NOT_ZERO = {"not": {"const": 0}}
BONUS = whole(-S.GEAR_STAT_MAX, S.GEAR_STAT_MAX) | NOT_ZERO
STOPPABLE = [c for c in V.CONDITIONS if c not in V.GEAR_UNSTOPPABLE]
ZONE = numbers(S.RECT, S.RECT_Z)

SHAPES: dict[Callable, dict] = {  # a validator of schema.py -> what it takes
    S._narration: TEXT,
    S._stat: one_of(V.STATS),
    S._stat_spec: STAT_SPEC,
    S._dice: pattern(r"\d*[dD]0*[1-9]\d*") | {"examples": ["1d4", "1d6", "1d8", "2d6"]},
    S._damage_type: one_of(V.DAMAGE_TYPES),
    S._cond: COND,
    S._trait_cond: COND,
    S._cond_entry: either(COND, record(["cond"], cond=COND, min_margin=whole(), turns=whole(1))),
    S._cond_groups: listing(either(COND, listing(COND))),
    S._tags: listing(SNAKE),
    S._near: listing(SNAKE, some=True),
    S._tag_groups: listing(either(SNAKE, listing(SNAKE, some=True))),
    S._min_stat: keyed(V.STATS, whole()),
    S._position: numbers(S.XY, S.XYZ),
    S._zone: ZONE,
    S._cell_xy: numbers(S.XY, S.XY),
    S._rect: numbers(S.RECT, S.RECT),
    S._finisher_text: NO_DIGITS,
    S._trait_text: NO_DIGITS,
    S._effect_text: NO_DIGITS,
    S._hex_colour: HEX,
    S._light_colour: HEX,
    S._colour: either(one_of(["default"]), HEX),
    S._cell_glyph: {"type": "string", "minLength": S.CELL_WIDTH, "maxLength": S.CELL_WIDTH},
    S._light_radius: whole(1, S.LIGHT_MAX),
    S._fog_density: {"type": "number", "exclusiveMinimum": 0, "maximum": 1},
    S._opacity: {"type": "number", "minimum": 0, "maximum": 1},
    S._tile_height: {"type": "number", "minimum": 0, "maximum": S.TILE_HEIGHT_MAX},
    S._tile_inset: {"type": "number", "minimum": 0, "maximum": S.TILE_INSET_MAX},
    S._obj_requires: keyed(V.STATS, whole(S.OBJ_STAT_MIN, S.OBJ_STAT_MAX)),
    S._obj_dice: pattern(r"\d*d(?:4|6|8|10|12)") | {"examples": ["1d4", "1d6", "1d8", "1d10", "1d12"]},
    S._range_mod: keyed([*V.RANGES, "far"], whole(S.RANGE_MOD_MIN, S.RANGE_MOD_MAX)),
    S._use_gives: listing(either(COND, model("UseGives"))),
    S._use_hurt: either(whole(1), model("UseHurt")),
    S._stamina_change: whole() | NOT_ZERO,
    S._gear_cond: one_of(STOPPABLE),
    S._immunity: one_of([*V.DAMAGE_TYPES, *STOPPABLE]),
    S._gear_stats: keyed(V.STATS, BONUS),
    S._gear_mods: keyed(["attack", "defense"], keyed([*V.CATEGORIES, *V.GEAR_MOD_KEYS], BONUS)),
    S._contents: listing(model(CARRIED)),
    S._pack: listing(model(CARRIED)),
    S._holding: model(CARRIED),
    S._side: TEXT,
    S._conditions: {"type": "object", "propertyNames": COND},
    S._scenario_fog: either({"const": False}, model("Fog")),
    S._glyph_legend: {
        "type": "object",
        "propertyNames": {"minLength": 1, "maxLength": 1},
        "additionalProperties": model("LegendEntry"),
    },
    S._peace_trigger: either(ZONE, record(["zone"], zone=ZONE, text={"type": ["string", "null"]})),
    S._extra_turns: either({"type": "boolean"}, whole(0, S.HIGH_RISK_MAX)),
    S._flag: FLAG,
    S._party_size: whole(S.PARTY_MIN, S.PARTY_MAX),
    S._fate: either(OUTCOME, *(record([k], **{k: SNAKE}) for k in S.FATES)),
    S._join_when: either(OUTCOME, record(["flag"], flag=FLAG)),
    S._turn: whole(1),
    S._sight: whole(0),
    S._night_sight: whole(1),
    S._from_one: whole(1),
    S._road_turn: whole(0),
    S._risk_digit: whole(0, S.RISK_MAX),
    S._arc_start: either(one_of(S.ARC_STARTS), record(["flag"], flag=FLAG), record(["enter"], enter=SNAKE)),
    S._arc_places: {"type": "object", "additionalProperties": SNAKE},
}
NARROWED: dict[Callable, dict] = {  # a check before or after a field's own type -> what it adds to it
    S._snake: {"pattern": SNAKE["pattern"]},
    S._text: {"pattern": TEXT["pattern"]},
    S._some_pieces: {"minItems": 1},
    S._two_ends: {"minItems": S.ROAD_ENDS, "maxItems": S.ROAD_ENDS},
    S._precision.func: {"minimum": S.PRECISION_MIN, "maximum": S.PRECISION_MAX},
    S._hits_count.func: {"minimum": S.HITS_MIN, "maximum": S.HITS_MAX},
    S._trait_within.func: {"minimum": 1, "maximum": V.TRAIT_WITHIN_MAX},
    S._spill_turns.func: {"minimum": 1, "maximum": V.SPILL_TURNS_MAX},
    S._split_count.func: {"minimum": 1, "maximum": V.SPLIT_MAX},
}
UNSAID = {S._unique_traits, S._unique_npcs}  # what a schema can't say (no two alike): the field's own type stands


def captured(f: Callable) -> dict[str, Any]:
    """What a validator made by a function of schema.py was made with (its closure's names and values)."""
    return dict(zip(f.__code__.co_freevars, (c.cell_contents for c in f.__closure__ or ()), strict=True))


def shape_of(f: Callable) -> dict | None:
    """What a plain validator takes: SHAPES, or the shape of one made with arguments (a number's limits, ...)."""
    if f in SHAPES:
        return SHAPES[f]
    maker = f.__qualname__.split(".")[0]
    if maker == "_number":
        made = captured(f)
        low, high = (
            "exclusiveMinimum" if made["above"] else "minimum",
            "exclusiveMaximum" if made["below"] else "maximum",
        )
        return {"type": "number", low: made["lo"], high: made["hi"]}
    if maker == "_number_from":
        limits = {"minimum": captured(f)["low"], "maximum": captured(f)["high"]}
        return {"type": "number"} | {k: n for k, n in limits.items() if n is not None}
    if maker == "_stats":
        stats = {k: whole(V.STAT_MIN, V.STAT_MAX) | {"description": F.STAT_HELP[k]} for k in V.STATS}
        return record(list(V.STATS), **stats)
    if maker == "_own_actions":
        return listing(model("Action"))
    return None


class Generator(GenerateJsonSchema):
    """pydantic's generator, taught the shapes of the models' own validators."""

    unknown: set[str] = set()  # noqa: RUF012  shared on purpose: what no table knows, for finished() to report

    def function_plain_schema(self, schema: dict) -> dict:  # type: ignore[override]
        """A field checked by a function alone: its shape."""
        f = schema["function"]["function"]
        shape = shape_of(f)
        if shape is None:
            self.unknown.add(f"{f.__qualname__} (line {f.__code__.co_firstlineno})")
            return {}
        return json.loads(json.dumps(shape))  # a copy: the tables' shapes are shared

    def narrowed(self, schema: dict) -> dict:
        """A field checked by its type and a function: the type's schema and what the function adds."""
        inner = self.generate_inner(schema["schema"])
        f = schema["function"]["function"]
        if f in UNSAID or "$ref" in inner or "properties" in inner:  # a model's own rules are between its fields
            return inner
        if f is S._not_empty:
            return inner | {"minProperties" if inner.get("type") == "object" else "minItems": 1}
        if f is S._listify:  # a text alone stands for a list of one
            return either(inner, inner["items"])
        if f.__qualname__.startswith("_at_least."):
            return inner | {"minimum": captured(f)["n"]}
        adds = NARROWED.get(f) or SHAPES.get(f, {})  # some stand behind a type in one place and alone in another
        if not adds:
            self.unknown.add(f"{f.__qualname__} (line {f.__code__.co_firstlineno})")
        return inner | adds

    def function_before_schema(self, schema: dict) -> dict:  # type: ignore[override]
        """A check that runs before the field's type."""
        return self.narrowed(schema)

    def function_after_schema(self, schema: dict) -> dict:  # type: ignore[override]
        """A check that runs after the field's type."""
        return self.narrowed(schema)


# --------------------------------------------------------------------------- the fields' help

FORMS = {  # a model -> the sections of its form in the editor
    "Action": F.SECTIONS,
    "Sheet": F.SHEET_SECTIONS,
    "CreatureTemplate": F.CREATURE_SECTIONS,
    "GameObject": F.OBJECT_SECTIONS,
}
TABLES: dict[str, tuple[dict[str, str], str]] = {  # a model -> a help table and its fields' prefix there
    "Tournament": (T.FIELD_HELP, ""),
    "TournamentParticipant": (T.FIELD_HELP, "participants."),
    "TournamentTeam": (T.FIELD_HELP, "teams."),
    "Campaign": (C.FIELD_HELP, ""),
    "Party": (C.FIELD_HELP, "party."),
    "Step": (C.FIELD_HELP, "steps."),
    "Ending": (C.FIELD_HELP, "endings."),
    "SettingFile": (SET.FIELD_HELP, ""),
    "World": (W.FIELD_HELP, ""),
    "WorldStart": (W.FIELD_HELP, "start."),
    "WorldMap": (W.FIELD_HELP, "maps."),
    "WorldEntry": (W.FIELD_HELP, "entries."),
    "WorldGroup": (W.FIELD_HELP, "groups."),
    "Place": (W.FIELD_HELP, "places."),
    "Road": (W.FIELD_HELP, "roads."),
    "RoadEnd": (W.FIELD_HELP, "ends."),
    "Npc": (W.FIELD_HELP, "npcs."),
    "NpcHome": (W.FIELD_HELP, "home."),
    "Dialogue": (W.FIELD_HELP, "dialogue."),
    "DialogueNode": (W.FIELD_HELP, "nodes."),
    "DialogueChoice": (W.FIELD_HELP, "choices."),
    "ChoiceNeeds": (W.FIELD_HELP, "needs."),
    "DialogueEffect": (W.FIELD_HELP, "effects."),
    "Shop": (W.FIELD_HELP, "shop."),
    "StockEntry": (W.FIELD_HELP, "stock."),
    "Arc": (W.FIELD_HELP, "arcs."),
    "Tile": (M.TILE_HELP, ""),
}
SHEET_PATH = "A fighter sheet, as a path under the setting's folder: fighters/<file>.json."
CREATURE_ID = "A common creature's id (wolf)."
ZONE_HELP = "[x1, y1, x2, y2], corners included (a fifth number: the level)."
LIGHT_COLOUR = "The light's colour (#rrggbb). Absent: the default warm light."
ENTRY = {  # a preset's and a wave fighter's fields
    "sheet": SHEET_PATH + " A sheet or a creature, not both.",
    "creature": CREATURE_ID + " A sheet or a creature, not both.",
    "side": "The side they fight for, in place of their sheet's.",
    "auto": "true (the default): the AI plays them. false: you do.",
    "lethality": "How far they go, in place of their sheet's.",
    "attitude": "How the AI plays them, in place of their sheet's.",
    "count": "That many clones of a creature, written as one entry (with a zone, not an at).",
    "goal": "The zone the AI walks them to and holds: " + ZONE_HELP,
    "holding": "What they hold here, in place of their sheet's.",
    "pack": "What they carry here, in place of their sheet's.",
    "worn": "What they wear here, in place of their sheet's.",
}
HELP: dict[str, dict[str, str]] = {  # the fields documented nowhere else, by model
    "Action": {
        "area": "The cells an area action (target area) catches.",
        "requires": "What must hold for the action to be taken. Absent: nothing.",
        "before": "The steps played before the roll.",
        "always": "The steps played whatever the roll.",
        "on_hit": "The steps played on a success (a self action with no roll: always).",
        "on_crit": "The steps a critical adds to on_hit's.",
        "on_miss": "The steps played on a miss.",
        "light": "How its flames light the map, over the setting's lighting.json. Display only.",
    },
    "FinisherEntry": {
        "text": "An idea of its own: how the killer finishes a victim the action has broken (no digits). Or an id.",
        "id": "The id of a common finisher, in place of a text.",
        "chance": "The percent it is the idea given to the narrator (above 0, at most 100).",
    },
    "CommonFinisher": {
        "text": "How the killer finishes a victim the action has broken, for the prose narrator (no digits).",
        "chance": "The percent it is the idea given to the narrator (above 0, at most 100).",
        "id": "Its id (snake_case): what a finishers list names it by.",
        "tags": "The killer must have all of these tags. Absent: anyone.",
        "tags_any": "The killer must have one of these: a tag, or a [tag, tag] group that must all be there.",
        "tags_not": "The killer must have none of these tags.",
    },
    "SizeSpan": {"min": "The smallest size that fits.", "max": "The largest size that fits."},
    "Sheet": {
        "stats": "The six stats.",
        "actions": "Their own actions, on top of the common pool. No two ids alike.",
        "starting_status": "How they start a fight: fresh, at full HP and with no conditions.",
        "current_status": "A leftover of older sheets.",
    },
    "CreatureTemplate": {"stats": "The six stats.", "actions": "Its own actions."},
    "Status": {
        "hp": "HP now. A starting status: max_hp.",
        "max_hp": "HP at full health.",
        "stamina": "Stamina now, at most max_stamina.",
        "max_stamina": "Stamina when rested.",
        "conditions": "The conditions on them. A starting status: none.",
        "holding": "The object in their hands, or null.",
        "low_hp_checked": "Whether the low-HP check was made. A starting status: false.",
        "pack": "The objects carried, not held.",
        "worn": "The equipment worn.",
        "position": "Their cell, [x, y]. Absent: not placed.",
    },
    "GameObject": {"at": "The cell it lies on, [x, y] or [x, y, level]."},
    "Map": {
        "name": "The map's name: what --map and a scenario find it by.",
        "description": "The place in a line or two, for the prose narrator.",
        "rows": "The cells, a string per row, all the same length. '.' is floor; every other glyph is in legend.",
        "legend": "What each glyph of the rows is, by its character.",
        "tags": "Scene tags of the whole map.",
        "dark": "true: only the legend's lights light it, and a shot at someone in the dark is harder.",
        "levels": "The floors above rows (the ground level), the lowest first, each the same size.",
        "ground_name": "The ground level's name when the map has levels. Absent: the ground floor.",
        "risk": "An overworld map's chance of an encounter per cell, in rows: a digit (x 10%) or '.'.",
        "areas": "An overworld map's painted areas, each with its encounter table.",
        "encounters": "An overworld map's default encounter table.",
        "fog": "Fog drifting over the map. Display only.",
        "ceiling": "Lights over the cells, blocking nothing.",
    },
    "LegendEntry": {
        "name": "What the cell is, as the narrator says it.",
        "tags": "What it counts as (snake_case), for the actions that need something near.",
        "blocks": "Nobody can stand on it.",
        "cost": "The steps it takes to enter (default 1). On a blocking cell: it can be crossed for that many.",
        "opaque": "It blocks sight. Absent: as blocks.",
        "effects": "What it does to whoever is on it.",
        "hidden": "Drawn and named as the floor until one of its effects sets off.",
        "spent_name": "Its name once each of its once effects is spent (a sprung trap).",
        "tile": "The tileset's tile it is drawn with. Display only.",
        "under": "The floor tile under a wet tile. Display only.",
        "light": "It lights the cells it sees within this many cells.",
        "light_color": LIGHT_COLOUR,
        "cover": "Cover against a shot or a throw over it: 1 low, 2 high.",
        "slide": "A pushed fighter keeps skidding across it.",
        "soft": "Padding: being thrown, pushed or knocked down onto it hurts this much less.",
        "open": "Open air, on a level above the ground only: whoever is put there falls.",
        "up": "A stair top, a ladder or a hatch: linked to the cell right above it.",
    },
    "CellEffect": {
        "when": "enter: they step on it on their own turn. stay: they end their turn on it. shoved: they are forced "
        "onto it.",
        "check": "The roll that avoids it.",
        "conditions": "The conditions it gives.",
        "damage": "Its damage dice (1d6).",
        "damage_type": "The damage's type. Absent: blunt.",
        "damage_also": "Extra parts of the damage, each with its own dice and type.",
        "text": "What the narrator says it does (no digits): steps on broken glass.",
        "once": "A trap: spent on a cell the first time it sets off there, check met or not.",
        "avoid_text": "What the narrator says when the check is met (no digits): jumps clear.",
        "push": "It throws them some cells one way (not with shoved).",
    },
    "EffectCheck": {
        "stat": "The stat they roll with (d10 + stat); A|B takes the higher.",
        "dc": "Meeting it avoids the effect.",
    },
    "PushSpec": {"cells": "How many cells they are thrown.", "dir": "Which way: a compass direction."},
    "Level": {
        "name": "The floor's name, said as written (the mezzanine).",
        "rows": "Its cells, the same size as the map's rows.",
        "ceiling": "Its ceiling lights, in rows: glyphs of the map's ceiling legend, or '.' for none.",
    },
    "EncounterEntry": {
        "scenario": "The encounter's scenario, by file name, name or path.",
        "weight": "How likely it is beside the table's other entries (default 1).",
        "when": "The only half of the day it happens. Absent: any time.",
    },
    "MapArea": {"name": "The area's name.", "encounters": "The area's own encounter table."},
    "MapAreas": {
        "rows": "The areas, in rows the size of the map: a glyph of legend, or '.' for none.",
        "legend": "What each glyph of the rows is, by its character.",
    },
    "MapCeiling": {
        "rows": "The lights, in rows the size of the map: a glyph of legend, or '.' for none.",
        "legend": "What each glyph of the rows is, by its character.",
    },
    "CeilingLight": {
        "kind": "A fire flickers; a lamp is steady.",
        "light": "How far it lights, in cells.",
        "color": LIGHT_COLOUR,
        "blink": "A lamp that fails at random. Display only.",
    },
    "Fog": {"density": "How thick it is (above 0, at most 1).", "color": "Its colour (#rrggbb). Absent: #b8c2ca."},
    "Scenario": {
        "name": "The scenario's name: what --scenario finds it by.",
        "briefing": "What the fight screen says before the fight.",
        "map": "The map, by file name, name or path.",
        "tags": "Scene tags, on top of the map's.",
        "fighters": "The fighters already there.",
        "objects": "The objects lying on the ground.",
        "slots": "The places for the fighters the player brings.",
        "objectives": "What ends the scenario.",
        "waves": "Reinforcements that come during the fight.",
        "party_zone": "Where a random encounter of a world places the party: " + ZONE_HELP,
        "triggers": "In a peaceful place, the zones that start the fight: each a zone, or {zone, text}.",
        "fog": "Fog over the map, in place of the map's own; false: none. Display only.",
    },
    "ScenarioFighter": ENTRY
    | {
        "id": "What objectives, campaigns and NPCs call them by (snake_case, unique in the scenario).",
        "at": "Their cell, [x, y] or [x, y, level]. An at or a zone, not both.",
        "zone": "They start on its free cell nearest the centre: " + ZONE_HELP + " An at or a zone, not both.",
        "greeting": "What they say when talked to in a peaceful place.",
        "night": "Where they are when a peaceful place opens at night: present, absent or asleep.",
    },
    "WaveFighter": ENTRY
    | {
        "at": "The cell they come in on. With no at and no zone: by an exit.",
        "zone": "They come in on its free cells nearest the centre: " + ZONE_HELP,
    },
    "ScenarioObject": {
        "name": "The common object's name (any case).",
        "at": "The cell it lies on, [x, y] or [x, y, level].",
        "count": "How many are in this stack, in place of the object's own.",
        "contents": "What this container holds, in place of the object's own.",
        "lock": "This container's lock, in place of the object's own.",
    },
    "Slot": {
        "label": "What the place is called.",
        "side": "The side its fighter joins.",
        "auto": "true: the AI plays its fighter. false (the default): you do.",
        "lethality": "How far its fighter goes, in place of their sheet's.",
        "at": "Its cell, [x, y] or [x, y, level]. An at or a zone, not both.",
        "zone": "The cells its fighter may be placed on: " + ZONE_HELP + " An at or a zone, not both.",
    },
    "Objective": {
        "type": "last_side: the only side left standing. defeat: every one of who (else every enemy) down or gone. "
        "survive: rounds have passed. escape: count of the side fled. reach: one ends a turn in the zone. take: one "
        "ends a turn holding the object. protect: lost when one of who is down. finish: a race to the zone.",
        "side": "The side the objective is for (a finish may leave it out: everyone races).",
        "text": "How the outcome is said.",
        "who": "defeat, protect: the ids of the presets.",
        "rounds": "survive: how many rounds.",
        "count": "escape: how many must flee (absent: all). finish: how many must arrive.",
        "zone": "reach, finish: " + ZONE_HELP,
        "object": "take: the object's name.",
    },
    "Wave": {
        "when": "When they arrive: exactly one of round, entered (with side) or down (with count).",
        "message": "What the narrator says as they arrive.",
        "fighters": "Who arrives.",
        "times": "How many times the wave comes (above 1 it needs every).",
        "every": "The rounds between two arrivals (with times).",
    },
    "Trigger": {
        "round": "At the start of this round.",
        "entered": "When one of side ends a turn in this zone: " + ZONE_HELP,
        "side": "With entered: the side.",
        "down": "When count of this side can't act.",
        "count": "With down: how many.",
    },
    "Greeting": {"text": "What they say.", "choices": "The player's answers."},
    "GreetingChoice": {"text": "What the player says.", "then": "What it does: end, leave or fight."},
    "TournamentRound": {
        "scenario": "The round's scenario, by file name, name or path.",
        "high_risk": "Turns each fighter still has after the outcome, to the death (true is 1; 0 a normal round).",
        "type": "A mixed tournament's round: what is played.",
        "team_size": "With random_teams: how many fighters make a team.",
    },
    "CampaignEntry": {"sheet": SHEET_PATH, "creature": CREATURE_ID},
    "Join": {
        "sheet": SHEET_PATH,
        "creature": CREATURE_ID,
        "when": 'When they join: win (the default), lose, always or {"flag": a flag}.',
    },
    "FlagRule": {
        "flag": "The flag set.",
        "when": 'When it is set: win, lose, always, or a preset\'s fate ({"alive": id}, {"dead": id}, {"fled": id}).',
    },
    "NextOption": {
        "result": "The step's result it is for. Absent: a win or a loss.",
        "flags": "Flags that must all be set.",
        "not_flags": "Flags none of which may be set.",
        "go": "The id of the step or ending it goes to.",
    },
    "Currency": {"one": "The word for one (dollar).", "many": "The word for more (dollars)."},
    "WorldLink": {"map": "The id of a child map.", "place": "The id of a place."},
    "ItemNeed": {"object": "The object's name.", "count": "How many (default 1)."},
    "Tileset": {
        "name": "The tileset's name: what --tiles finds it by.",
        "tiles": "The tiles, by name.",
        "defaults": "Which tile draws a legend entry that names none: the first rule that fits. The last has no tags.",
        "floor": "The floor's tile.",
        "objects": "How a ground object is drawn: the first rule that fits. The last has no tags.",
        "sides": "The sides' colours, in order.",
        "side_sample": "How the legend shows a side: a sample label, or a square.",
        "braille": "The old overview map's, read by nothing: a file may keep it.",
        "overview": "The old overview map's colours, read by nothing: a file may keep them.",
        "marks": "How the marks on the ground (blood, scorch) look.",
    },
    "Tile": {"cold": "Snow or ice: blood dries slowly on it in the browser."},
    "TileRule": {
        "tags": "The legend entry must have all of these.",
        "blocks": "The legend entry must block, or must not. Absent: either.",
        "tile": "The tile's name.",
    },
    "ObjectRule": {
        "tags": "The object must have all of these.",
        "glyph": "2 characters, each single-width in a terminal.",
        "fg": "The glyph's colour: #rrggbb, or default.",
    },
    "OverviewColours": {
        "floor": "The floor's colour.",
        "block": "The colour of what blocks.",
        "feature": "The colour of every other feature.",
    },
    "TileMarks": {
        "opacity": "How opaque the marks are, 0 to 1.",
        "blood": "The blood's colour (#rrggbb).",
        "scorch": "The scorch marks' colour (#rrggbb).",
        "glyphs": "The glyphs of each kind of mark.",
    },
}
PROSE = {  # the keys a sheet carries beside the model's and the form's, offered but never checked
    "schema_version": "The version of the sheet's format.",
    "reasons": "Why each stat is what it is, by stat.",
}
ROOT_FIELDS = {  # data/settings.json, which no model describes (settings.py reads it key by key)
    "default": ("string", "The setting the programs open with no --setting: a setting's folder name."),
    "gore": ("boolean", "Whether the browser draws gore (default false)."),
    "gore_overkill": ("boolean", "With gore: an overkill is drawn past the usual caps (default false)."),
    "gore_most_covered": (
        "number",
        "With gore: how much of a fighter's 3D card one kind of stain covers at most, 0 to 1 (default 0.35).",
    ),
    "gore_spare_face": (
        "number",
        "With gore: how much the face on a 3D card is spared by the stains, 0 (not at all) to 1 (default 0.6).",
    ),
    "tearing": (
        "number",
        "How much a hit tears clothes in the 3D view, on a portrait with layers: 0 (never) to 3 (default 2).",
    ),
    "shoes_slip": ("number", "How easily their shoes come off in the 3D view: 0 (never) to 3 (default 1)."),
    "map_3d": ("boolean", "Whether fights open with the map in 3D (the fight screen's 3 key writes it; default true)."),
    "narrator_model": ("string", "The model the prose narrator asks. $FIGHTS_NARRATOR_MODEL wins over it."),
}


def target(node: dict, defs: dict[str, dict]) -> dict:
    """The definition a field's schema points to (through an optional's anyOf), else the schema itself."""
    for part in (node, *node.get("anyOf", ())):
        if "$ref" in part:
            return defs[part["$ref"].rsplit("/", 1)[1]]
    return node


def describe_from_form(name: str, defs: dict[str, dict]) -> None:
    """Give the fields of the definition `name`, and those inside them, the help of its form in the editor."""
    for field in (f for _, fields in FORMS.get(ALIASES.get(name, name), ()) for f in fields):
        node = defs[name]
        *parents, last = field.path.split(".")
        for key in parents:
            node = target(node.get("properties", {}).get(key, {}), defs)
        if field.help and last in node.get("properties", {}):
            node["properties"][last].setdefault("description", field.help)


def describe(defs: dict[str, dict]) -> list[str]:
    """Give every field without one its description; the fields still without any ("Action.cost")."""
    for name in defs:
        describe_from_form(name, defs)
    missing = []
    for name, node in defs.items():
        known = ALIASES.get(name, name)
        table, prefix = TABLES.get(known, ({}, ""))
        for key, field in node.get("properties", {}).items():
            if help_text := table.get(prefix + key) or HELP.get(known, {}).get(key):
                field.setdefault("description", help_text)
            if not field.get("description"):
                missing.append(f"{name}.{key}")
    return missing


# --------------------------------------------------------------------------- the schemas


def tidy(node: object) -> None:
    """Drop what helps nobody: pydantic's titles, null defaults (a null may be refused) and the OpenAPI keys."""
    if isinstance(node, dict):
        if isinstance(node.get("title"), str):
            del node["title"]
        if "default" in node and node["default"] is None:
            del node["default"]
        if "mapping" in node.get("discriminator", ()):
            del node["discriminator"]
    for child in node.values() if isinstance(node, dict) else node if isinstance(node, list) else ():
        tidy(child)


def placeholders(node: object) -> list[dict]:
    """Every placeholder for a model in `node`."""
    if isinstance(node, dict) and MODEL in node:
        return [node]
    children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else ()
    return [p for child in children for p in placeholders(child)]


def definitions(root: str) -> dict[str, dict]:
    """The model `root` and every model it reaches, each a definition by name."""
    defs: dict[str, dict] = {}
    todo = [root]
    while todo:
        name = todo.pop()
        if name in defs:
            continue
        made = getattr(S, ALIASES.get(name, name)).model_json_schema(schema_generator=Generator)
        inner = made.pop("$defs", {})
        if name == CARRIED:
            del made["properties"]["at"]
        for key, node in {**inner, name: made}.items():
            defs.setdefault(key, node)
        for holder in placeholders(list(defs.values())):
            wanted = holder.pop(MODEL)
            holder["$ref"] = f"#/$defs/{wanted}"
            todo.append(wanted)
    return defs


def finished(root: str) -> dict[str, dict]:
    """definitions() with every field's help; a SystemExit names the validators and the fields nothing describes."""
    defs = definitions(root)
    if Generator.unknown:
        msg = f"schemas/generate.py: validators with no shape (SHAPES, NARROWED, UNSAID): {sorted(Generator.unknown)}"
        raise SystemExit(msg)
    tidy(defs)
    for node in defs.values():
        node.pop("description", None)  # a model's docstring is for the code's readers
        step = node.get("properties", {}).get("step", {})
        if step.get("const") in S.STEP_MODELS:  # but a step's says what it does: the manual shows it too
            step["description"] = " ".join((S.STEP_MODELS[step["const"]].__doc__ or "").split())
    if root == "Sheet":
        prose = {f.path: f.help for _, fields in F.SHEET_SECTIONS for f in fields if "." not in f.path} | PROSE
        for key, text in prose.items():
            defs[root]["properties"].setdefault(key, {"description": text})
    if missing := describe(defs):
        msg = f"schemas/generate.py: fields with no help (HELP, or a description on the model's field): {missing}"
        raise SystemExit(msg)
    return defs


def document(title: str, root: dict, defs: dict[str, dict]) -> dict:
    """A whole schema: its header, the root's own keys and the definitions, in a fixed order."""
    ordered = {"$defs": {k: defs[k] for k in sorted(defs)}} if defs else {}
    return {"$schema": DRAFT, "title": title, **root, **ordered}


def file_of(title: str, name: str, *, notes: bool = True) -> dict:
    """The schema of a file that is one `name` record; `notes`: its `_` keys are ignored."""
    defs = finished(name)
    root = defs.pop(name)
    return document(title, root | ({"patternProperties": NOTES} if notes else {}), defs)


def pool_of(title: str, key: str, name: str, *, notes: bool = False) -> dict:
    """The schema of a common file: a `key` list of `name` records, and `_` notes (`notes`: in a record too)."""
    defs = finished(name)
    if notes:
        defs[name]["patternProperties"] = NOTES
    items = listing({"$ref": f"#/$defs/{name}"}) | {"description": f"The {key} of this file."}
    return document(title, record([key], **{key: items}) | {"patternProperties": NOTES}, defs)


def settings_file() -> dict:
    """The schema of data/settings.json."""
    fields = {k: {"type": kind, "description": text} for k, (kind, text) in ROOT_FIELDS.items()}
    return document("Settings of the data folder", {"type": "object", "properties": fields}, {})


ROW = "[.0-9a-zA-Z]+"  # a row of a portrait or of its parts: portraits.py's DIGITS and EMPTY


def portrait_parts() -> dict:
    """The schema of a portrait's `parts` (map-3d-ragdoll)."""
    place = whole(0, PT.MAX_PART)
    point = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
    piece = record(
        ["x", "y", "rows"],
        x=place | {"description": "Its left edge in the T-pose, in the parts' pixels."},
        y=place | {"description": "Its top edge."},
        rows=listing(pattern(ROW), some=True) | {"description": "Its rows, as the portrait's."},
    )
    garment = record(
        ["x", "y", "rows", "follow"],
        **piece["properties"],
        follow={"enum": list(PT.FOLLOWS), "description": "The thighs it hangs on; left and right are the picture's."},
        behind={"type": "boolean", "description": "Drawn behind the legs: a coat's lining."},
        closed={"type": "boolean", "description": "A skirt: it goes all round, on both legs, in front of them."},
    )
    back = record(
        ["pieces"],
        pieces=record(list(PT.PIECES), **dict.fromkeys(PT.PIECES, piece))
        | {"description": "The ten parts from behind, mirrored into the front's places."},
        garments=listing(piece) | {"description": "Each of the parts' garments from behind, in the same order."},
        hair=piece | {"description": "What hangs from the head over the back."},
    )
    rows = listing(pattern(ROW), some=True) | {"description": "Its rows, as the portrait's."}
    own = keyed(PT.PIECES, rows)
    covered = listing(pattern(f"[{PT.EMPTY}{PT.COVERED}]+"), some=True) | {"description": "Its rows: 1 where it is."}
    covers = record(
        ["rows", "pieces"],
        rows=covered | {"description": "Where the garment is on the portrait: rows of 1, and . elsewhere."},
        pieces=keyed(PT.PIECES, covered) | {"description": "Where it is on each of the ten parts."},
    )
    layer = record(
        [],
        name={"type": "string", "description": "What its garment is called."},
        rows=rows | {"description": "The portrait with this layer outermost (the first: the portrait's own)."},
        pieces=own | {"description": "The ten parts with this layer outermost, each in its piece's place."},
        back=own | {"description": "The same from behind, each in its back piece's place."},
        covers=covers | {"description": "What its garment covers: what a tear in it shows the next layer through."},
    )
    shoes = record(
        ["from"],
        **{"from": place | {"description": "The parts' row the shoes start at: they are the first layer's below it."}},
        fit={"type": "number", "exclusiveMinimum": 0, "description": "How firmly they sit (default 1; boots 1.8)."},
    )
    return record(
        ["scale", "joints", "pieces"],
        scale={"const": PT.SCALE, "description": "The parts' pixels to one of the portrait's."},
        joints=record(list(PT.JOINTS), **dict.fromkeys(PT.JOINTS, point))
        | {"description": "Where the pieces turn, [x, y] in the parts' pixels; left and right are the picture's."},
        stand=keyed(PT.PIECES, {"type": "number"})
        | {"description": "Each piece's angle in the portrait's pose, in degrees (one missing: 0)."},
        pieces=record(list(PT.PIECES), **dict.fromkeys(PT.PIECES, piece))
        | {"description": "The ten parts of the body, cut from a T-pose."},
        garments=listing(garment)
        | {"description": "What hangs over the legs (a skirt, a coat's panels), from the back to the front."},
        back=back | {"description": "The same body from behind (fights-portrait --t-pose-back makes it)."},
        layers=listing(layer)
        | {
            "minItems": PT.LAYERS[0],
            "maxItems": PT.LAYERS[-1],
            "description": "The same body with one garment less each, from the outermost in, for the clothes hits tear "
            "(fights-portrait --layer makes them); the innermost never tears.",
        },
        shoes=shoes | {"description": "The first layer's shoes, which come off instead of tearing."},
        pose=record(list(PT.POSE_JOINTS), **dict.fromkeys(PT.POSE_JOINTS, point))
        | {"description": "Where the portrait's own joints are, [x, y] in its pixels; the layers need it."},
    ) | {"description": "The body in parts, for a death in the 3D view (fights-portrait --t-pose makes them)."}


def portrait_face() -> dict:
    """The schema of a portrait's `face` (fighter-faces)."""

    def square(chars: str, says: str) -> dict:
        size = {"minItems": PT.FACE_SIDE, "maxItems": PT.FACE_SIDE, "description": says}
        return listing(pattern(f"[{chars}]{{{PT.FACE_SIDE}}}"), some=True) | size

    point = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
    place = whole(0, PT.FACE_SIDE - 1)
    grid = {key: f".{PT.FACE_PARTS}" if key == "parts" else ".0-9a-z" for key in PT.PATCH_GRIDS}
    patch = record(
        list(PT.PATCH_KEYS),
        x=place,
        y=place,
        **{
            key: listing(pattern(f"[{chars}]{{1,{PT.FACE_SIDE}}}"), some=True) | {"maxItems": PT.FACE_SIDE}
            for key, chars in grid.items()
        },
    ) | {"description": "What the look changes: its place, then rows, parts and closed of one size, . for no change."}
    return record(
        list(PT.FACE_KEYS),
        palette=listing(pattern(PT.COLOUR.pattern), some=True)
        | {"maxItems": PT.FACE_COLOURS, "description": "Its colours, #rrggbb each, the darkest first."},
        rows=square(".0-9a-z", "The face from the front, as the portrait's rows: 56 of 56."),
        parts=square(
            f".{PT.FACE_PARTS}",
            "What each pixel is, for the wounds: s skin, n neck, h hair, e eye, l lips, g glasses, c cloth, "
            "m the inside of an open mouth; "
            ". where the rows have nothing.",
        ),
        closed=square(".0-9a-z", "What the closed eyes change, over the rows; . leaves the pixel as it is."),
        points=record(list(PT.FACE_POINTS), **dict.fromkeys(PT.FACE_POINTS, point))
        | {"description": "Where the features are, [x, y] in its pixels."},
        looks=record([], **dict.fromkeys(PT.LOOKS, patch))
        | {
            "description": "The same face out cold, struck down, hurt and so on, as patches on it (fights-portrait "
            "--look makes them)."
        },
    ) | {"description": "The face on the fighters' bar, which shows their wounds (fights-portrait --face makes it)."}


def portrait_file() -> dict:
    """The schema of a portrait (portraits.py checks it by hand: no model)."""
    side = whole(1, PT.MAX_SIDE)
    root = record(
        list(PT.KEYS),
        width=side | {"description": "Its width in pixels."},
        height=whole(1, PT.MAX_SIDE + PT.MAX_RAISED) | {"description": "Its height in pixels: as many rows."},
        raised=whole(0, PT.MAX_RAISED)
        | {"description": "How many of the rows are above the head, an arm held up: they add no size to the fighter."},
        palette=listing(pattern(PT.COLOUR.pattern), some=True)
        | {"maxItems": PT.MAX_COLOURS, "description": "Its colours, #rrggbb each."},
        rows=listing(pattern(ROW), some=True)
        | {
            "description": "Its rows from the top: per pixel a colour of the palette, 0-9 then a-z then A-Z, or . for "
            "nothing (a palette of 32 colours or fewer: a capital reads as its small letter)."
        },
        parts=portrait_parts(),
        face=portrait_face(),
        source={"type": "object", "description": "The hints fights-portrait made it with; the game ignores it."},
    )
    return document("Portrait", root, {})


BUILD: dict[str, Callable[[], dict]] = {  # schema -> how it is made (the keys are FILES')
    "action": lambda: pool_of("Common actions", "actions", "Action"),
    "object": lambda: pool_of("Common objects", "objects", CARRIED),
    "creature": lambda: pool_of("Common creatures", "creatures", "CreatureTemplate"),
    "finisher": lambda: pool_of("Common finishers", "finishers", "CommonFinisher", notes=True),
    "fighter": lambda: file_of("Fighter sheet", "Sheet", notes=False),
    "map": lambda: file_of("Map", "Map", notes=False),
    "scenario": lambda: file_of("Scenario", "Scenario"),
    "tournament": lambda: file_of("Tournament", "Tournament"),
    "campaign": lambda: file_of("Campaign", "Campaign"),
    "world": lambda: file_of("World", "World"),
    "tileset": lambda: file_of("Tileset", "Tileset"),
    "portrait": portrait_file,
    "setting": lambda: file_of("Setting", "SettingFile"),
    "lighting": lambda: file_of("Lighting", "Lighting"),
    "settings": settings_file,
}


def text_of(name: str) -> str:
    """The file schemas/<name>.json as it should be now."""
    return json.dumps(BUILD[name](), ensure_ascii=False, indent=2) + "\n"


def stale(folder: Path = HERE) -> dict[str, str]:
    """The schemas whose file in `folder` is missing or out of date, each with the text it should have."""
    wanted = {name: text_of(name) for name in BUILD}
    files = {name: folder / f"{name}.json" for name in BUILD}
    return {n: t for n, t in wanted.items() if not files[n].is_file() or files[n].read_text(encoding="utf-8") != t}


def zed_settings(folder: Path = HERE) -> str:
    """Zed's project settings: each kind of file tied to its schema in `folder`, by its whole address."""
    ties = [{"fileMatch": [f"data/{glob}"], "url": (folder / f"{kind}.json").as_uri()} for kind, glob in FILES.items()]
    server = {"settings": {"json": {"schemas": ties}}}
    return json.dumps({"lsp": {"json-language-server": server}}, indent=2) + "\n"


def write_zed(root: Path) -> int:
    """Write `root`'s .zed/settings.json, unless there is one already (it may hold settings of yours)."""
    path = root / ".zed" / "settings.json"
    if path.exists():
        print(".zed/settings.json is there already: delete it to have it written again")
        return 1
    path.parent.mkdir(exist_ok=True)
    path.write_text(zed_settings(), encoding="utf-8", newline="\n")
    print(".zed/settings.json: written")
    return 0


def main(argv: list[str] | None = None) -> int:
    """The command line: rewrite the schemas that changed, or only name them."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if a schema is out of date")
    ap.add_argument("--zed", action="store_true", help="write Zed's settings for this checkout, and nothing else")
    args = ap.parse_args(argv)
    if args.zed:
        return write_zed(HERE.parent)
    old = stale()
    for name, text in old.items():
        if not args.check:
            (HERE / f"{name}.json").write_text(text, encoding="utf-8", newline="\n")
        print(f"schemas/{name}.json: {'out of date' if args.check else 'written'}")
    if not old:
        print("the schemas are up to date")
    return int(args.check and bool(old))


if __name__ == "__main__":
    sys.exit(main())
