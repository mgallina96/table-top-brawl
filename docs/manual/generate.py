"""The manual's generated sections: the key reference and the editor's field references.

    uv run python docs/manual/generate.py           # rewrite every generated section
    uv run python docs/manual/generate.py --check   # exit 1 naming the pages that are out of date

A generated section lies between `<!-- generated: NAME -->` and `<!-- end generated -->` in a page; only that part
is rewritten. NAME is one of:

- `keys` (keys.md): the fight screen's key table (fights.present.fight.keys.KEY_GROUPS as the fight's keys screen
  rows them, the map's own keys under Map), the fight's other screens (every presenter of `fights.present` with a
  HELP_GROUP and keys of its own, and the programs' app-level keys), then the editor's presenter, panes and dialogs
  (their BINDINGS);
- `action-fields` (actions.md), `sheet-fields` (characters.md), `creature-fields` (creatures.md), `object-fields`
  (objects.md): the editor's form sections (fights.present.editor.fields: SECTIONS, SHEET_SECTIONS,
  CREATURE_SECTIONS, OBJECT_SECTIONS), each field's label, kind and help text;
- `action-steps` (actions.md, and the brawl-character skill's references/action_schema.md): every effect step type
  of an action (schema.STEP_MODELS, the steps registry): what it does, where it goes, its fields with kind and help;
- `event-types` (command-line.md): every event class of the outcome (events.Event.REGISTRY): its `type` as written
  in the outcome's `events`, when it comes (its docstring's first paragraph) and its fields;
- `tournament-fields` (tournaments.md): a tournament file's fields (schema.Tournament, TournamentParticipant,
  TournamentTeam) with
  tournament.FIELD_HELP;
- `campaign-fields` (campaigns.md): a campaign file's fields (schema.Campaign, Party, Step, Ending) with
  campaign.FIELD_HELP;
- `world-fields` (worlds.md): a world file's fields (schema.World, WorldStart, WorldMap, WorldEntry, Place) with
  world.FIELD_HELP;
- `setting-fields` (settings.md): a setting's `setting.json` fields (schema.SettingFile) with settings.FIELD_HELP;
- `lighting-fields` (settings.md): a setting's `lighting.json` keys (schema.LIGHTING_FIELDS) with their schema
  descriptions and the built-in defaults (settings.DEFAULT_LIGHTING).

tests/test_manual.py calls expected() and fails when a page differs from it.
"""

from __future__ import annotations

import argparse
import dataclasses
import importlib
import inspect
import pkgutil
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import fights.present
from fights.engine import campaign as C
from fights.engine import events as EV
from fights.engine import schema as S
from fights.engine import settings as SET
from fights.engine import steps as ST
from fights.engine import tournament as T
from fights.engine import world as W
from fights.present import keys as KY
from fights.present.campaign import PartyPicker
from fights.present.editor import fields as editor_fields
from fights.present.editor import mappick as editor_mappick
from fights.present.editor import scnform as editor_scnform
from fights.present.editor import steps as editor_steps
from fights.present.editor import world_placer as editor_world_placer
from fights.present.fight.screen import FightPresenter
from fights.present.map.state import MAP_BINDINGS
from fights.present.presenter import Program
from fights.present.scenario import ScenarioProgram
from fights.present.start.screens import StartMenu

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from types import ModuleType

    from fights.present.keys import Binding

ROOT = Path(__file__).resolve().parents[2]
MANUAL = Path(__file__).resolve().parent
PAGES = {
    "keys": "keys.md",
    "action-fields": "actions.md",
    "action-steps": "actions.md",
    "event-types": "command-line.md",
    "sheet-fields": "characters.md",
    "creature-fields": "creatures.md",
    "object-fields": "objects.md",
    "tournament-fields": "tournaments.md",
    "campaign-fields": "campaigns.md",
    "world-fields": "worlds.md",
    "setting-fields": "settings.md",
    "lighting-fields": "settings.md",
}
SKILL_SCHEMA = ROOT / ".claude" / "skills" / "brawl-character" / "references" / "action_schema.md"
ALSO_IN = {"action-steps": (SKILL_SCHEMA,)}  # sections that a page outside the manual carries too
BLOCK = re.compile(r"(<!-- generated: (?P<name>[a-z-]+) -->\n)(?P<body>.*?)(<!-- end generated -->)", re.S)


# --------------------------------------------------------------------------- tables


def cell(text: str) -> str:
    """A table cell's text: pipes escaped, newlines as spaces."""
    return text.replace("|", "\\|").replace("\n", " ")


def keys_cell(keys: str) -> str:
    """Keys as the table shows them, each in backticks."""
    return " ".join(f"`{k}`" for k in keys.split())


def key_table(rows: Iterable[tuple]) -> list[str]:
    """A Markdown table of (keys, what they do, ...) rows; a row with no keys is a sub-heading."""
    out = ["| Keys | What they do |", "| --- | --- |"]
    for keys, desc, *_ in rows:
        if keys:
            out.append(f"| {keys_cell(keys)} | {cell(desc)} |")
        else:  # a sub-heading row (the Map group's "on the focused map")
            out.append(f"| | *{cell(desc)}:* |")
    return out


def merged(bindings: Iterable[Binding]) -> list[tuple[str, str]]:
    """Bindings with the same description on one row, as the keys screen shows them (each key once)."""
    rows: dict[str, list[str]] = {}
    for b in bindings:
        keys = rows.setdefault(b.tooltip or b.description, [])
        if (shown := KY.key_display(b)) not in keys:  # the dialogs share Esc "Cancel"
            keys.append(shown)
    return [(" ".join(k), d) for d, k in rows.items()]


def modules(package: ModuleType) -> list[ModuleType]:
    """Every module of `package`, imported, in name order."""
    found = [importlib.import_module(m.name) for m in pkgutil.walk_packages(package.__path__, f"{package.__name__}.")]
    return sorted(found, key=lambda m: m.__name__)


def defined(module: ModuleType, test: Callable[[type], object]) -> list:
    """The classes of `module` passing `test`, in source order."""
    found = [c for _, c in inspect.getmembers(module, inspect.isclass) if c.__module__ == module.__name__ and test(c)]
    return sorted(found, key=lambda c: inspect.getsourcelines(c)[1])


# the kit's Selector (the turn panel's target, object and compel lines) steps on left and right (fights.present.behave)
SELECTOR_KEYS = (KY.Binding("left", "step(-1)", "Previous choice"), KY.Binding("right", "step(1)", "Next choice"))
# the fight's other screens and the programs' keys, in the manual's order: (title, class name or a key list)
FIGHT_OTHER: list[tuple[str | None, str | tuple]] = [
    ("Start menu", "StartMenu"),
    (None, "Home"),
    (None, "SettingPick"),
    (None, "Menu"),
    (None, "FighterPick"),
    (None, "TournamentPick"),
    (None, "CampaignPick"),
    (None, "WorldPick"),
    (None, "Placement"),
    (None, "Spawn"),
    ("Choices in the turn panel (target, object, compel target)", SELECTOR_KEYS),
    (None, "TargetPick"),
    (None, "SpotPick"),
    (None, "SceneTags"),
    (None, "RosterDialog"),
    (None, "FighterEdit"),
    (None, "Sides"),
    (None, "NarratePanel"),
    (None, "AskPanel"),
    (None, "KeyPanel"),
    (None, "MapPick"),
    (None, "ScenarioPick"),
    (None, "Slots"),
    ("Scenario screens", "ScenarioProgram"),
    (None, "Bracket"),
    (None, "Party"),
    ("Party picker", "PartyPicker"),
    (None, "Campaign"),
    (None, "WorldScreen"),
    (None, "Tend"),
    (None, "Journal"),
    (None, "DMWorld"),
    (None, "DMMenu"),
    (None, "DMForm"),
    (None, "PeaceFight"),
    (None, "Talk"),
    (None, "PartnerPick"),
    (None, "Trade"),
    (None, "Count"),
    (None, "LoadSaves"),
    (None, "NameSave"),
    (None, "Sure"),
]
PROGRAMS = {"StartMenu": StartMenu, "ScenarioProgram": ScenarioProgram, "PartyPicker": PartyPicker}
EDITOR_SCREENS = [
    ("Everywhere", ["EditorPresenter"]),
    ("The tree", ["EditorPresenter.TREE_BINDINGS"]),
    ("The map painter", ["MapArea.PAINTER_BINDINGS"]),
    ("The map form", ["MapArea.FORM_BINDINGS"]),
    ("The scenario placer", ["SCENARIO_PLACER"]),
    ("The world placer", ["WORLD_PLACER"]),
    ("The map picker (the world form's pick buttons)", ["MAP_PICKER"]),
    ("The scenario form", ["ScenarioArea.FORM_BINDINGS"]),
    ("The tileset form", ["TilesetArea.FORM_BINDINGS"]),
    (
        "Dialogs",
        [
            "ConfirmPresenter",
            "NewMapPresenter",
            "PickPresenter",
            "NewScenarioPresenter",
            "AskPresenter",
            "LegendDetail",
        ],
    ),
]
SHOWN_ONLY = {"NewMapPresenter", "NewScenarioPresenter", "AskPresenter"}  # a dialog's hidden keys aren't listed
OWNER_MAPS = {  # a map's owner keys, then the map's it doesn't rebind (as a map's owner keys are merged over it)
    "SCENARIO_PLACER": lambda: editor_scnform.PLACER_BINDINGS,
    "WORLD_PLACER": lambda: editor_world_placer.PLACER_BINDINGS,
}  # the map picker: its own two keys only


def fight_classes() -> dict[str, type]:
    """The presenters of `fights.present` (but the editor's) with a HELP_GROUP and keys of their own, by name."""
    return {
        c.__name__: c
        for m in modules(fights.present)
        if not m.__name__.startswith("fights.present.editor")
        for c in defined(m, lambda c: getattr(c, "HELP_GROUP", None) and "BINDINGS" in c.__dict__)
        if not issubclass(c, Program)
    }


def other_screens() -> list[tuple[str, list]]:
    """The fight's other screens' tables, (title, bindings) in FIGHT_OTHER's order (one missing there stops the run)."""
    found = fight_classes()
    listed = {name for _, name in FIGHT_OTHER if isinstance(name, str)}
    if missing := sorted(set(found) - listed):
        msg = f"generate.py: presenters with keys and no place in FIGHT_OTHER: {missing}"
        raise SystemExit(msg)
    out = []
    for title, name in FIGHT_OTHER:
        if not isinstance(name, str):
            out.append((title, list(name)))
            continue
        cls = PROGRAMS.get(name) or found[name]
        out.append((title or cls.HELP_GROUP, list(cls.BINDINGS) if name in PROGRAMS else own_bindings(cls)))
    return out


def own_bindings(cls: type) -> list:
    """A presenter's keys; a fight screen's own (a peaceful place's) but those listed for the fight screen above."""
    if not issubclass(cls, FightPresenter):
        return list(cls.__dict__["BINDINGS"])
    fight = {(b.key, b.action, b.description) for _, bindings in fight_groups() for b in bindings}
    return [b for b in cls.__dict__["BINDINGS"] if (b.key, b.action, b.description) not in fight]


# classes whose keys are another's or none of their own (the key reference shows them once)
SAME_KEYS = {
    "EditorProgram": None,  # the program's own keys: none (ctrl+q is the editor presenter's)
    "FolderPickPresenter": None,  # Move's picker: Esc cancels (no table of its own)
    "MapPickPresenter": None,  # its keys are its map's (MAP_PICKER) and Esc
}


def editor_modules() -> list[ModuleType]:
    """The editor's presenter modules."""
    return modules(importlib.import_module("fights.present.editor"))


def editor_bindings(name: str) -> list:
    """The bindings an EDITOR_SCREENS name stands for: a class's BINDINGS, or `Class.ATTR` (a pane's scoped keys)."""
    if name == "MAP_PICKER":
        return list(editor_mappick.PICK_BINDINGS)
    if name in OWNER_MAPS:
        own = list(OWNER_MAPS[name]())
        return own + [b for b in MAP_BINDINGS if b.key not in {x.key for x in own}]
    cls_name, _, attr = name.partition(".")
    cls = next(getattr(m, cls_name) for m in editor_modules() if cls_name in vars(m))
    if name == "MapArea.PAINTER_BINDINGS":  # the painter's own keys, then the map's it doesn't rebind
        own = list(cls.PAINTER_BINDINGS)
        return own + [b for b in MAP_BINDINGS if b.key not in {x.key for x in own}]
    if attr:
        return list(getattr(cls, attr))
    if name in SHOWN_ONLY:
        return [b for b in cls.__dict__["BINDINGS"] if b.show]
    return list(cls.__dict__["BINDINGS"])


def same_keys(a: list, b: list) -> bool:
    """Whether two binding lists bind the same keys to the same actions."""
    return sorted((x.key, x.action) for x in a) == sorted((x.key, x.action) for x in b)


def editor_tables() -> list[tuple[str, list]]:
    """The editor's tables: (title, bindings), in EDITOR_SCREENS' order (a class with keys missing there stops it)."""
    named = {n.partition(".")[0] for _, cs in EDITOR_SCREENS for n in cs}
    found = [c for m in editor_modules() for c in defined(m, lambda c: "BINDINGS" in c.__dict__)]
    missing = [c.__name__ for c in found if c.__name__ not in named and c.__name__ not in SAME_KEYS]
    for c in found:
        other = SAME_KEYS.get(c.__name__)
        if other is not None and not same_keys(list(c.__dict__["BINDINGS"]), editor_bindings(other)):
            missing.append(f"{c.__name__} (its keys differ from {other}'s)")
    if missing:
        msg = f"generate.py: editor classes with keys and no place in EDITOR_SCREENS: {missing}"
        raise SystemExit(msg)
    return [(title, [b for n in names for b in editor_bindings(n)]) for title, names in EDITOR_SCREENS]


def fight_groups() -> list[tuple[str, list]]:
    """The fight screen's groups as bindings (the map's own keys at the end of Map)."""
    from fights.present.fight import keys as FK  # noqa: PLC0415

    return [(name, [*bindings, *(FK.FIGHT_MAP_BINDINGS if name == "Map" else [])]) for name, bindings in FK.KEY_GROUPS]


def binding_tables() -> list[tuple[str, str, list]]:
    """Every table of the key reference as bindings: (part, title, bindings), in the reference's order.

    The browser-key audit (tests/test_web_shell.py) reads every binding of every program from here.
    """
    out = [("The fight screen", name, bindings) for name, bindings in fight_groups()]
    out += [("The fight's other screens", title, bindings) for title, bindings in other_screens()]
    out += [("The editor", title, bindings) for title, bindings in editor_tables()]
    return out


def keys_section() -> list[str]:
    """The `keys` section: the fight screen's keys (as its keys screen shows them), its other screens, the editor's."""
    out = ["## The fight screen", ""]
    for group, rows in FightPresenter.key_rows(None):  # type: ignore[arg-type]  it reads no state
        out += [f"### {group}", "", *key_table(rows), ""]
    out += ["## The fight's other screens", ""]
    for title, bindings in other_screens():
        out += [f"### {title}", "", *key_table(merged(bindings)), ""]
    out += ["## The editor", ""]
    for title, bindings in editor_tables():
        out += [f"### {title}", "", *key_table(merged(bindings)), ""]
    return out[:-1]


KINDS = {
    "text": "text",
    "id": "snake_case id",
    "bool": "yes / no",
    "int": "number",
    "dice": "dice (NdS)",
    "conds": "condition rows",
    "minstat": "stat minimums",
    "csv": "comma-separated words",
    "anygroups": "tag groups",
    "toggle": "section on / off",
    "holding": "an object",
    "pack": "object names",
    "rangemod": "to-hit per distance",
    "gives": "condition rows with a check",
    "size": "one of: small, medium (the default), large, huge",
    "span": "a smallest and a largest size (either may be empty)",
    "json": "JSON (a list of records, or one record)",
}


MANY_CHOICES = 10  # more choices than this: named ("the conditions"), not listed


def kind_of(f: editor_fields.Field) -> str:  # noqa: PLR0911  one return per kind of field
    """What kind of value a form field takes, in words (its choices listed when few)."""
    if words := getattr(f.choices, "words", None):  # choices read from the data (the setting's icons)
        return words
    choices = [c for c in f.choices if c]
    if f.kind == "flag":
        return f"yes / no (default {'yes' if f.default else 'no'})"
    if f.kind in ("enum", "multi", "stat"):
        lead = {"enum": "one of", "multi": "any of", "stat": "a stat"}[f.kind]
        if f.kind == "stat" and len(choices) > MANY_CHOICES:
            return "a stat, or `A|B` for the better of two".replace("|", "\\|")
        if len(choices) > MANY_CHOICES:
            return f"{lead} the conditions"
        return f"{lead}: " + ", ".join(choices) if choices else lead
    if f.kind == "keyed":
        return "a number per: " + ", ".join(choices) if len(choices) <= MANY_CHOICES else "a number per key"
    return KINDS.get(f.kind, f.kind)


def fields_section(sections: Iterable[tuple[str, list[editor_fields.Field]]]) -> list[str]:
    """A field reference: a table per form section, each field's name, kind and help."""
    out = []
    for title, fields in sections:
        out += [f"### {title}", "", "| Field | Kind | What it does |", "| --- | --- | --- |"]
        for f in fields:
            name = f"`{f.path}`" if f.label in (f.path, f.path.rsplit(".", 1)[-1]) else f"{f.label} (`{f.path}`)"
            out.append(f"| {name} | {cell(kind_of(f))} | {cell(f.help)} |")
        out.append("")
    return out[:-1]


def undocumented_steps() -> list[str]:
    """The step types and fields with no description or help.

    Returns:
        `kind` for a step type with no description (model docstring), `kind.field` for a field with no help.
    """
    found = []
    for kind, model in S.STEP_MODELS.items():
        if not (model.__doc__ or "").strip():
            found.append(kind)
        found += [f"{kind}.{f.path}" for f in editor_steps.step_fields(kind) if not f.help.strip()]
    return found


def steps_section() -> list[str]:
    """The `action-steps` section: a heading per step type with what it does, where it goes and its fields."""
    if undocumented := undocumented_steps():
        msg = f"generate.py: step types or fields with no description or help: {undocumented}"
        raise SystemExit(msg)
    out = []
    for kind, model in S.STEP_MODELS.items():
        step = ST.STEPS[kind]
        who = {
            ("opponent",): "opponent actions only",
            ("self",): "self actions only",
            ("opponent", "area"): "opponent and area actions",
            ("self", "opponent"): "opponent and self actions",
        }.get(step.targets, "any action")
        lists = ", ".join(f"`{name}`" for name in step.lists)
        out += [
            f"### `{kind}`",
            "",
            cell((model.__doc__ or "").strip()),
            "",
            f"Goes in {lists}; {who}{'; at most once' if step.once else ''}.",
            "",
            "| Field | Kind | What it does |",
            "| --- | --- | --- |",
        ]
        for f in editor_steps.step_fields(kind):
            out.append(f"| `{f.path}` | {cell(kind_of(f))} | {cell(f.help)} |")
        out.append("")
    return out[:-1]


EVENT_KINDS = {
    "FighterId": "fighter id",
    "Cell": "cell",
    "RollTotal": "roll total",
    "str": "text",
    "int": "number",
    "bool": "yes / no",
    "dict": "object",
}


def event_kind(annotation: str) -> str:
    """An event field's type in words: `FighterId | None` is "fighter id, or none", `tuple[Cell, ...]` a list."""
    optional = annotation.endswith("| None")
    base = annotation.removesuffix("| None").strip()
    if base.startswith("tuple["):
        base = "list of " + event_kind(base.removeprefix("tuple[").split(",")[0].rstrip("]"))
    else:
        base = EVENT_KINDS.get(base, base)
    return f"{base}, or none" if optional else base


def event_doc(cls: type) -> str:
    """An event class's own docstring (a dataclass without one gets its signature, which isn't a description)."""
    doc = inspect.cleandoc(cls.__doc__ or "")
    return "" if doc.startswith(f"{cls.__name__}(") else doc


def event_types_section() -> list[str]:
    """The `event-types` section: a heading per event class with when it comes and its fields (kind).

    Refuses an event whose class has no docstring.
    """
    classes = sorted(EV.Event.REGISTRY.values(), key=lambda c: c.__name__)
    if missing := [c.__name__ for c in classes if not event_doc(c)]:
        msg = f"generate.py: events with no docstring (their description): {missing}"
        raise SystemExit(msg)
    out = []
    for cls in classes:
        first = event_doc(cls).split(chr(10) * 2)[0]
        fields = [
            f"`{'from' if f.name == 'frm' else f.name}` ({event_kind(str(f.type))})" for f in dataclasses.fields(cls)
        ]
        out += [f"### `{cls.__name__}`", "", cell(first), "", "Fields: " + ", ".join(fields) + ".", ""]
    return out[:-1]


def tournament_fields_section() -> list[str]:
    """The `tournament-fields` section: the fields of a tournament file, a participant and a team, with what they do."""
    names = [
        *S.TOURNAMENT_FIELDS,
        *(f"participants.{k}" for k in S.PARTICIPANT_FIELDS),
        *(f"teams.{k}" for k in S.TEAM_FIELDS),
    ]
    if missing := sorted(n for n in names if n not in T.FIELD_HELP):
        msg = f"generate.py: tournament fields with no help in tournament.FIELD_HELP: {missing}"
        raise SystemExit(msg)
    out = ["| Field | What it does |", "| --- | --- |"]
    return out + [f"| `{n}` | {cell(help_text)} |" for n, help_text in T.FIELD_HELP.items() if n in names]


def setting_fields_section() -> list[str]:
    """The `setting-fields` section: the fields of a setting's setting.json, with what they do."""
    if missing := sorted(n for n in S.SETTING_FIELDS if n not in SET.FIELD_HELP):
        msg = f"generate.py: setting fields with no help in settings.FIELD_HELP: {missing}"
        raise SystemExit(msg)
    out = ["| Field | What it does |", "| --- | --- |"]
    return out + [f"| `{n}` | {cell(help_text)} |" for n, help_text in SET.FIELD_HELP.items() if n in S.SETTING_FIELDS]


def lighting_fields_section() -> list[str]:
    """The `lighting-fields` section: every key of a setting's lighting.json, its default and what it does."""
    out = ["| Key | Default | What it does |", "| --- | --- | --- |"]
    for name in S.LIGHTING_FIELDS:
        head, _, rest = name.partition(".")
        default = SET.DEFAULT_LIGHTING[head][rest] if rest else SET.DEFAULT_LIGHTING[head]
        out.append(f"| `{name}` | `{default}` | {cell(S.lighting_field(name))} |")
    return out


def campaign_fields_section() -> list[str]:
    """The `campaign-fields` section: the fields of a campaign file, its party, a step and an ending."""
    names = [
        *S.CAMPAIGN_FIELDS,
        *(f"party.{k}" for k in S.PARTY_FIELDS),
        *(f"steps.{k}" for k in S.STEP_FIELDS_CAMPAIGN),
        *(f"endings.{k}" for k in S.ENDING_FIELDS),
    ]
    if missing := sorted(n for n in names if n not in C.FIELD_HELP):
        msg = f"generate.py: campaign fields with no help in campaign.FIELD_HELP: {missing}"
        raise SystemExit(msg)
    out = ["| Field | What it does |", "| --- | --- |"]
    return out + [f"| `{n}` | {cell(help_text)} |" for n, help_text in C.FIELD_HELP.items() if n in names]


def world_fields_section() -> list[str]:
    """The `world-fields` section: a world file's fields, its party, start, maps, entries, places, roads and groups."""
    names = [
        *S.WORLD_FIELDS,
        *(f"party.{k}" for k in S.PARTY_FIELDS),
        *(f"start.{k}" for k in S.WORLD_START_FIELDS),
        *(f"maps.{k}" for k in S.WORLD_MAP_FIELDS),
        *(f"entries.{k}" for k in S.WORLD_ENTRY_FIELDS),
        *(f"places.{k}" for k in S.PLACE_FIELDS),
        *(f"roads.{k}" for k in S.ROAD_FIELDS),
        *(f"ends.{k}" for k in S.ROAD_END_FIELDS),
        *(f"groups.{k}" for k in S.GROUP_FIELDS),
        *(f"npcs.{k}" for k in S.NPC_FIELDS),
        *(f"home.{k}" for k in S.NPC_HOME_FIELDS),
        *(f"dialogue.{k}" for k in S.DIALOGUE_FIELDS),
        *(f"nodes.{k}" for k in S.NODE_FIELDS),
        *(f"choices.{k}" for k in S.CHOICE_FIELDS),
        *(f"needs.{k}" for k in S.NEEDS_FIELDS),
        *(f"effects.{k}" for k in S.DIALOGUE_EFFECT_FIELDS),
        *(f"shop.{k}" for k in S.SHOP_FIELDS),
        *(f"stock.{k}" for k in S.STOCK_FIELDS),
    ]
    if missing := sorted(n for n in names if n not in W.FIELD_HELP):
        msg = f"generate.py: world fields with no help in world.FIELD_HELP: {missing}"
        raise SystemExit(msg)
    out = ["| Field | What it does |", "| --- | --- |"]
    return out + [f"| `{n}` | {cell(help_text)} |" for n, help_text in W.FIELD_HELP.items() if n in names]


SECTIONS = {
    "keys": keys_section,
    "action-fields": lambda: fields_section(editor_fields.SECTIONS),
    "action-steps": steps_section,
    "event-types": event_types_section,
    "sheet-fields": lambda: fields_section(editor_fields.SHEET_SECTIONS),
    "creature-fields": lambda: fields_section(editor_fields.CREATURE_SECTIONS),
    "object-fields": lambda: fields_section(editor_fields.OBJECT_SECTIONS),
    "tournament-fields": tournament_fields_section,
    "campaign-fields": campaign_fields_section,
    "world-fields": world_fields_section,
    "setting-fields": setting_fields_section,
    "lighting-fields": lighting_fields_section,
}


# --------------------------------------------------------------------------- pages


def render(name: str) -> str:
    """The generated section `name` as it goes between its markers."""
    return "\n" + "\n".join(SECTIONS[name]()) + "\n\n"


def expected(page: Path) -> str:
    """The page's text with every generated section as generate.py writes it now (its newlines kept)."""
    raw = page.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")

    def sub(m: re.Match) -> str:
        if m["name"] not in SECTIONS:
            msg = f"{page.name}: unknown generated section {m['name']!r}"
            raise SystemExit(msg)
        return m.group(1) + render(m["name"]) + m.group(4)

    out = BLOCK.sub(sub, text)
    return out.replace("\n", "\r\n") if crlf else out


def pages() -> list[Path]:
    """The pages that hold a generated section: the manual's, and the skill's action schema."""
    return [
        *(MANUAL / p for p in dict.fromkeys(PAGES.values())),
        *dict.fromkeys(p for ps in ALSO_IN.values() for p in ps),
    ]


def main(argv: list[str] | None = None) -> int:
    """Rewrite the generated sections (--check: name the pages out of date); returns the exit code."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--check", action="store_true", help="change nothing; exit 1 when a page is out of date")
    args = p.parse_args(argv)
    stale = []
    for page in pages():
        want = expected(page)
        if want != page.read_bytes().decode("utf-8"):
            stale.append(page)
            if not args.check:
                page.write_bytes(want.encode("utf-8"))
                print(f"rewrote {page.relative_to(ROOT)}")
    if args.check and stale:
        for page in stale:
            print(f"{page.relative_to(ROOT).as_posix()} is out of date: run uv run python docs/manual/generate.py")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
