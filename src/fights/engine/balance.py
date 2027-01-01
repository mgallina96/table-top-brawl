#!/usr/bin/env python3
"""Balance reference and lint for actions, on top of resolve.py.

    uv run fights-balance [--attacker N|SHEET] [--defender N|SHEET] [--category CAT] [--sheet SHEET ...] [-n N]

Prints every common action (plus the actions of the --sheet files) with its hit and crit chance, average damage
per use and per stamina point, against one matchup (default: every stat 5 on both sides), sorted by damage
per stamina within each category.

Numbers come from the engine itself: hit and crit chance are exact (all 100 pairs of d10s), everything else
is a fixed-seed Monte Carlo through resolve.resolve() on throwaway sheets, so a new mechanic shows up here
without touching this file. The scenario is built from the action's `requires` (range, conditions on either
side, a pin, a held object, scene tags, ...) so the action is legal; when it still isn't, the report says why.

These are single-use numbers: they undercount what an action sets up (a pin for a choke, a compulsion), so a
flag here means "look closer", not "nerf this".

Library: analyze(a, attacker, defender), hit_grid(a), peers(a, pool, attacker, defender), lint(a, ...).
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import dialogue as DL
from fights.engine import objectives as OB
from fights.engine import filenames as FN
from fights.engine import icons as I
from fights.engine import portraits as PT
from fights.engine import marks as M
from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import narration as N
from fights.engine import resolve as R
from fights.engine import rest as RS
from fights.engine import steps as ST
from fights.engine.steps import query as Q
from fights.engine.tilesets import load_tileset, tile_name
from fights.engine import paths
from fights.engine import peace as PC
from fights.engine import schema as S
from fights.engine import settings as SET
from fights.engine import split as SP

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
    from types import ModuleType

    WhoIs = Callable[[dict, str], tuple[str, bool, str | None]]

BUILDER_PATH = paths.SKILL / "scripts" / "build_character.py"
SIMS = 2000  # Monte Carlo runs per analysis
PEER_SIMS = 600

# the field sets of the action schema (schema.py), for the editor's form and the tests
ACTION_FIELDS = S.ACTION_FIELDS
ROLL_FIELDS = S.ROLL_FIELDS
REQUIRES_FIELDS = S.REQUIRES_FIELDS
STEP_KINDS = S.STEP_KINDS
STEP_FIELDS = S.STEP_FIELDS
HOLD_FIELDS = S.HOLD_FIELDS
PASS_OUT_FIELDS = S.PASS_OUT_FIELDS
RESIST_FIELDS = S.RESIST_FIELDS
CATEGORIES = R.CATEGORIES
OP_FACTOR = 1.25  # damage per stamina this far above the best common peer gets flagged
BUILDER_SCORE_MAX = 4.5  # verdicts(): a builder score above this gets flagged
SURE_HIT = 0.85  # ... and a hit chance at even stats from this one
DOWN_SHARE = 0.2  # ... and downing a fresh defender in one use this often
CRIT_MARGIN = 5  # a margin this big is a crit (resolve())


# --------------------------------------------------------------------------- lint


def dice_ok(spec: object) -> bool:
    """Whether `spec` is a dice string like 1d6."""
    return isinstance(spec, str) and bool(S.DICE.match(spec.lower())) and int(spec.lower().split("d")[1]) >= 1


def engine_errors(a: dict) -> list[str]:
    """What would make the engine refuse or crash on this action.

    What would make the engine refuse or crash on this action: schema.Action, the rules tests/test_data.py enforces on
    the shipped data. Anything here blocks a save.
    """
    return S.action_errors(a)


_BUILDER = None


def builder() -> ModuleType | None:
    """The brawl-character skill's build_character module, or None when the skill isn't there.

    The brawl-character skill's build_character module (its check_action holds the guidelines for new actions), or None
    when the skill isn't there.
    """
    global _BUILDER  # noqa: PLW0603  the lazily loaded builder module
    if _BUILDER is None:
        if not BUILDER_PATH.exists():
            _BUILDER = False
        else:
            spec = importlib.util.spec_from_file_location("build_character", BUILDER_PATH)
            _BUILDER = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(_BUILDER)
    return _BUILDER or None


_FEATURE_TAGS: set | None = None


def feature_tags() -> set:
    """Every feature tag a shipped map gives: what `self_near` / `target_near` can ask for.

    Every tag a map of the setting (<setting>/maps/*.json) gives to a legend feature: what `self_near` / `target_near`
    can ask for.
    """
    global _FEATURE_TAGS  # noqa: PLW0603  the lazy cache of the maps' feature tags
    if _FEATURE_TAGS is None:
        _FEATURE_TAGS = set()
        for f in R.data_files(R.MAPS_PATH) if Path(R.MAPS_PATH).is_dir() else []:
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                _FEATURE_TAGS |= {t for e in data.get("legend", {}).values() for t in e.get("tags", [])}
            except OSError, ValueError, AttributeError:
                pass
    return _FEATURE_TAGS


def forget_feature_tags() -> None:
    """Drop the cache of the maps' feature tags (a map was saved): the next lint reads the maps again."""
    global _FEATURE_TAGS  # noqa: PLW0603  the lazy cache of the maps' feature tags
    _FEATURE_TAGS = None


def asked_tags(actions: Iterable[object]) -> tuple[set, set]:
    """(feature tags, scene tags) the actions ask for: `requires.self_near` / `target_near`, and `requires.env_tag`."""
    feats, scene = set(), set()
    for a in actions:
        req = a.get("requires") if isinstance(a, dict) else None
        if not isinstance(req, dict):
            continue
        for k in ("self_near", "target_near"):
            if isinstance(req.get(k), list):
                feats |= {t for t in req[k] if isinstance(t, str)}
        if isinstance(req.get("env_tag"), str):
            scene.add(req["env_tag"])
    return feats, scene


LINT_JUMP = 4  # map_regions(): a jump across a gap this long joins two groups (an AGI 10 jumper's reach)


def map_regions(grid: dict) -> list[list]:
    """The groups of standable cells connected by walking, jumping across a gap or falling, largest first.

    The groups of cells a fighter can stand on that are connected by walking (R.path_steps()), by a jump across a gap
    up to LINT_JUMP long (R.jump_links(): a course's pillars) or by a fall from open air (R.drop_links()), largest
    first (ties: the one with the first cell in reading order); each a list of cells in reading order (y, then x).
    """
    left = {c for c, e in grid["cells"].items() if not e["blocks"]}
    walked = []
    while left:
        start = min(left, key=lambda c: (c[1], c[0]))
        group = set(R.path_steps(grid, start)) & left
        left -= group
        walked.append(group)
    if grid.get("open_cells") and len(walked) > 1:
        walked = _joined(walked, grid)
    out = [sorted(g, key=lambda c: (c[1], c[0])) for g in walked]
    out.sort(key=lambda g: (-len(g), g[0][1], g[0][0]))
    return out


def _joined(groups: list[set], grid: dict) -> list[set]:
    """map_regions()'s walking groups merged where a jump across a gap or a fall leads from one to another."""
    of = {c: i for i, g in enumerate(groups) for c in g}
    parent = list(range(len(groups)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    links = [*R.jump_links(grid, LINT_JUMP).items(), *R.drop_links(grid).items()]
    for landing, ways in links:
        for s, _ in ways:
            if landing in of and s in of:
                parent[root(of[landing])] = root(of[s])
    merged: dict[int, set] = {}
    for i, g in enumerate(groups):
        merged.setdefault(root(i), set()).update(g)
    return list(merged.values())


def map_name_errors(data: object) -> list[str]:
    """A legend name with a digit in it, one message per entry.

    Feature names reach the narrator's summary, which carries no numbers. The map's own `name` never does, so it isn't
    checked.
    """
    legend = data.get("legend") if isinstance(data, dict) else None
    if not isinstance(legend, dict):
        return []
    return [
        f"legend {g!r}: name {e['name']!r} has a digit (the narrator gets no numbers)"
        for g, e in legend.items()
        if isinstance(e, dict) and isinstance(e.get("name"), str) and re.search(r"\d", e["name"])
    ]


def lint_map(
    data: object,
    others: Iterable[object] = (),
    asked: Iterable[object] | None = None,
    tileset: dict | str | None = None,
    *,
    warn: bool = True,
) -> tuple[list[str], list[str]]:
    """(errors, warnings) for a map record.

    Errors are what schema.Map rejects (R.load_map() refuses the file) and feature names with a digit
    (map_name_errors()); warnings: no exit, standable cells that can't be reached from the largest region (crossable
    cells link regions), a legend glyph no row uses (`.` aside), a `.` entry that blocks, terrain that can't work
    (terrain_warnings()), a feature or scene tag no action in `asked` (a list of actions) asks for, and a `name` one of
    `others` (other maps' names, or map records) also has; with a `tileset` (a loaded one, or a name:
    tilesets.load_tileset()), a legend `tile` it lacks (drawn as its default). `warn` False: the errors only (no
    warnings looked for: the regions' walk is the slow part of a map's lint).
    """
    if not isinstance(data, dict):
        return ["a map must be a JSON object"], []
    errors = S.errors(S.Map, data) + map_name_errors(data)
    warnings = []
    names = {o.get("name") if isinstance(o, dict) else o for o in others}
    if isinstance(data.get("name"), str) and data["name"] in names:
        warnings.append(f"another map is also named {data['name']!r}")
    if errors or not warn:
        return errors, warnings
    grid = R.grid_of(data)
    used = _map_layout_warnings(data, grid, warnings)
    warnings += terrain_warnings(data, grid, used)
    if tileset is not None:
        warnings += _tileset_warnings(data, tileset)
    if asked is not None:
        warnings += _asked_warnings(data, used, asked)
    return errors, warnings


def _map_layout_warnings(data: dict, grid: dict, warnings: list[str]) -> set[str]:
    """lint_map()'s layout warnings, added to `warnings`; returns the glyphs the rows use.

    lint_map()'s layout warnings (no exit, cut-off cells, unused legend glyphs, a blocking floor), added to `warnings`;
    returns the glyphs the rows use.
    """
    if not any("exit" in e["tags"] for e in grid["cells"].values()):
        warnings.append("no exit: flee can't be used here")
    regions = map_regions(grid)
    if len(regions) > 1:
        cut = sorted((c for g in regions[1:] for c in g), key=lambda c: (c[1], c[0]))
        warnings.append(
            f"{len(cut)} floor cell{'s' if len(cut) != 1 else ''} can't be reached from the rest "
            f"(first at {R.fmt_cell(cut[0])})"
        )
    used = {g for rows in [data["rows"], *(lv["rows"] for lv in data.get("levels", []))] for row in rows for g in row}
    warnings += _level_warnings(grid)
    for g, e in data["legend"].items():
        if g != "." and g not in used:
            warnings.append(f"legend {g!r} ({e['name']}) is used by no cell")
    if data["legend"].get(".", {}).get("blocks"):
        warnings.append("floor '.' blocks: most of the map is wall")
    return used


def _level_warnings(grid: dict) -> list[str]:
    """lint_map()'s warnings for the levels' layout.

    A level no stairs reach (a fighter can only be placed there, never walk there), and open air above a wall: a
    cell nobody can stand on or cross that isn't open air either (a fall there lands beside it: R.landing_cell()).
    Open air above a table or a counter (crossable) is a fall onto it, on purpose, so it isn't warned about.
    """
    if not R.leveled(grid):
        return []
    reached = {R.level_of(c, grid) for c in grid.get("links", ())}
    out = [
        f"level {z} ({R.level_name(z, grid)}): no stairs reach it" for z in range(1, grid["levels"]) if z not in reached
    ]
    air, step = grid["open_cells"], grid["h"] + 1
    for cell in sorted(air, key=lambda c: (c[1], c[0])):
        below = (cell[0], cell[1] - step)
        if below not in air and R.blocking(grid, below) and not R.crossable(grid, below):
            name = R.shown_entry(grid, below)["name"]
            out.append(f"cell {R.fmt_cell(cell, grid)}: open air above {name}, which nobody can stand on")
    return out


def _tileset_warnings(data: dict, tileset: dict | str) -> list[str]:
    """lint_map()'s warnings for legend tiles the tileset lacks, and for a wet entry's `under` (wet-surfaces).

    `under` names the floor a wet tile's cells are drawn on in the browser: a name the tileset lacks (its `floor` is
    drawn), `under` on an entry whose tile isn't wet, and an `under` that is itself wet or a liquid.
    """
    ts = load_tileset(tileset)
    out = [
        f"legend {g!r}: tile {e['tile']!r} isn't in the {ts['name']} tileset: drawn as its default"
        for g, e in data["legend"].items()
        if e.get("tile") and e["tile"] not in ts["tiles"]
    ]
    for g, e in data["legend"].items():
        under = e.get("under")
        if not under:
            continue
        tile = ts["tiles"].get(tile_name(ts, e, floor=g == "."))
        if not (tile and tile.get("wet")):
            out.append(f"legend {g!r}: under {under!r} is only for a wet tile (wet water or oil): ignored")
        elif under not in ts["tiles"]:
            out.append(f"legend {g!r}: under {under!r} isn't in the {ts['name']} tileset: drawn on its floor")
        elif ts["tiles"][under].get("wet") or ts["tiles"][under].get("liquid"):
            out.append(f"legend {g!r}: under {under!r} is wet or a liquid itself: drawn on the tileset's floor")
    return out


def _asked_warnings(data: dict, used: set[str], asked: Iterable[object]) -> list[str]:
    """lint_map()'s warnings for feature and scene tags no action in `asked` asks for."""
    warnings = []
    feats, scene = asked_tags(asked)
    have = {t for g, e in data["legend"].items() if g in used or g == "." for t in e.get("tags", [])}
    if unasked := sorted(have - feats):
        warnings.append(
            f"no action asks for the feature tag{'s' if len(unasked) > 1 else ''} "
            f"{', '.join(unasked)} (self_near / target_near)"
        )
    if unasked := sorted(set(data.get("tags", [])) - scene):
        warnings.append(
            f"no action asks for the scene tag{'s' if len(unasked) > 1 else ''} {', '.join(unasked)} (env_tag)"
        )
    return warnings


NO_SLOTS = "nothing for the player to fill"
TOO_FEW = "a scenario needs at least two fighters who aren't fixed"
MIN_FIGHTERS = 2  # ... the fighters a scenario needs who aren't fixed


def read_map_file(path: Path) -> object:
    """lint_scenario()'s default map hook: the file's record, None when there is no such file."""
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        msg = f"can't read the map ({e})"
        raise SystemExit(msg) from e


def read_sheet_file(path: Path) -> dict | None:
    """lint_scenario()'s default sheet hook: R.load(path), None when there is no such file."""
    return R.load(str(path)) if path.is_file() else None


def _found(
    raw: str | Path,
    folder: Path | None,
    bases: Iterable[Path | str | None],
    hook: Callable[[Path], object],
    search: Path | str | None = None,
) -> tuple[Path | None, object]:
    """The first candidate path of `raw` the hook knows: (path, record), or (None, None).

    The first candidate path of `raw` (R.resolve_scenario_path()'s order) the hook knows: (path, record), or (None,
    None). A SystemExit from the hook is (path, the message). A uuid name none of them gives is looked for under
    `search` (the kind's folder: a file that moved to a subfolder; the single one the hook knows).
    """
    raw = Path(raw)
    tries = [raw] if raw.is_absolute() else [Path(b) / raw for b in [folder, *bases] if b is not None]
    found = _first_known(tries, hook)
    if found[0] is None and search is not None and FN.is_uuid_name(raw):
        hits = [h for h in (_first_known([p], hook) for p in FN.files_named(raw.name, search)) if h[0] is not None]
        found = hits[0] if len(hits) == 1 else (None, None)
    return found


def _first_known(tries: Iterable[Path], hook: Callable[[Path], object]) -> tuple[Path | None, object]:
    """_found(): the first of `tries` the hook knows, (path, record or the hook's SystemExit message)."""
    for p in tries:
        try:
            rec = hook(p)
        except SystemExit as e:
            return p, str(e)
        if rec is not None:
            return p, rec
    return None, None


def lint_scenario(
    data: object,
    path: str | Path | None = None,
    *,
    grid_for: Callable[[Path], object] | None = None,
    sheet_for: Callable[[Path], dict | None] | None = None,
    creatures: Iterable[object] | None = None,
    objects: Iterable[object] | None = None,
    map_bases: Iterable[Path | str | None] | None = None,
    sheet_bases: Iterable[Path | str | None] | None = None,
    map_root: Path | str | None = None,
    sheet_root: Path | str | None = None,
    warn: bool = True,
) -> tuple[list[str], list[str]]:
    """(errors, warnings) for a scenario record (schema.Scenario).

    `warn` False: the errors only, the costly warnings (the map's lint_map() warnings, stuck_warnings()) not looked
    for, so a list that only asks whether each scenario is usable (fightfiles.scenario_entries()) is quick.
    `path`: its file (paths in it are relative to its folder). Hooks, so a caller can lint what it holds in memory:
    `grid_for(path)` the map record (the JSON) for a candidate path, None when there is none (default: the file);
    `sheet_for(path)` the loaded sheet, None when there is none, SystemExit when it is refused (default: R.load());
    `creatures` the creature templates (default R.common_creatures()); `objects` the object templates (default
    R.common_objects()); `map_bases` / `sheet_bases` the folders tried after the scenario's own (default
    R.scenario_map_bases() / R.scenario_sheet_bases(); the editor passes its own maps and fighters folders). A map
    is looked up in `map_bases` only, never in the scenario's folder. A uuid-named map or sheet that isn't where the
    link says is looked for under `map_root` / `sheet_root` (default R.MAPS_PATH / R.FIGHTERS_PATH).

    Errors: the schema's messages; the map not found or with lint_map() errors; a sheet not found or refused; an
    unknown creature or object; a cell off the map or on a blocking cell; two fighters or slots on one cell; a zone
    off the map, with no side, or with fewer free cells than its slots; a preset's zone off the map or with no room
    left for one placed in it; a side's slots with two zones; two presets with one name; fewer than two fighters who
    aren't fixed; objectives, waves and goals (objective_errors()); a loadout (loadout_problems()). Everything but the
    schema reads the entries a `count` expands to (R.expand_counts()), so its messages say "Woman 7", and a message that
    comes out the same for several clones is reported once.
    Warnings: no slots, the map's own warnings ("map: ..."), an objective for a side with no slot and no preset
    that can act.
    """
    errors = S.scenario_errors(data)
    if errors:
        return errors, []
    data = R.expand_counts(data)
    grid_for = grid_for or read_map_file
    sheet_for = sheet_for or read_sheet_file
    creatures = R.common_creatures() if creatures is None else creatures
    objects = R.common_objects() if objects is None else objects
    folder = Path(path).resolve().parent if path is not None else None
    warnings = []
    grid = _scenario_map(data, map_bases, grid_for, errors=errors, warnings=warnings, root=map_root, warn=warn)
    by_id = {t.get("id"): t for t in creatures if isinstance(t, dict)}
    known_objects = {o.get("name", "").lower() for o in objects if isinstance(o, dict)}
    fighters = data.get("fighters", [])
    slots = data.get("slots", [])
    # who stands where, in file order: (label, cell, fixed); the presets get the names they will have
    spawned: dict[str, int] = {}
    sizes: dict[str, int] = {}  # label -> the side of its footprint, for the presets and wave fighters bigger than 1
    standing = []  # (label, cell) of presets and slots with a cell
    s_bases = R.scenario_sheet_bases() if sheet_bases is None else sheet_bases
    s_root = R.FIGHTERS_PATH if sheet_root is None else sheet_root

    def who_is(f: dict, where: str) -> tuple[str, bool, str | None]:
        """(label, fixed, sheet name or None) of a preset or a wave fighter; errors for one that doesn't resolve."""
        return _who_is(
            f,
            where,
            folder=folder,
            s_bases=(s_bases, s_root),
            sheet_for=sheet_for,
            by_id=by_id,
            spawned=spawned,
            errors=errors,
            sizes=sizes,
        )

    who_is.sizes = sizes  # type: ignore[attr-defined]  the wave checks read the footprints from it
    movable, acting_sides, zoned = _stand_presets(fighters, who_is, standing, errors)
    for s in slots:
        movable += 1
        if s.get("at") is not None:
            standing.append((f"slot {s['label']!r}", tuple(s["at"])))
    if grid is not None:
        _standing_cell_errors(
            standing + [(o["name"], tuple(o["at"])) for o in data.get("objects", [])], grid, errors, sizes
        )
    held = _held_cells(standing, errors, sizes, grid)
    errors += _scenario_object_errors(data.get("objects", []), objects)
    errors += _place_zoned_presets(zoned, grid, held, standing, sizes)
    _slot_zone_errors(slots, grid, held, errors)
    if data.get("party_zone") is not None:
        errors += zone_errors("party_zone", data["party_zone"], grid)
    errors += peace_errors(data, grid)

    def source(f: dict) -> tuple[str, dict | None]:
        return _preset_source(f, folder, (s_bases, s_root), sheet_for, by_id)

    e, w = _loadouts(data, source)
    errors += e
    warnings += w
    if movable < (1 if any(o.get("type") == "finish" for o in data.get("objectives") or ()) else MIN_FIGHTERS):
        errors.append(TOO_FEW)  # a course (a `finish` objective) runs with one
    if not slots:
        warnings.append(NO_SLOTS)
    errors += objective_errors(data, grid, who_is, known_objects)
    if warn and grid is not None and not errors:
        warnings += stuck_warnings(standing, data, grid, sizes)
    acting_sides |= {s["side"] for s in slots if s.get("side")}
    for o in data.get("objectives", []):
        if o.get("side") in known_sides(data) and o["side"] not in acting_sides:
            warnings.append(f"objectives: side {o['side']!r} has no slot and no preset that can act")
    return list(dict.fromkeys(errors)), list(dict.fromkeys(warnings))  # a clone's problem is said once


def _preset_source(
    f: dict,
    folder: Path | None,
    s_bases: tuple[Iterable[Path | str | None], Path | str | None],
    sheet_for: Callable[[Path], dict | None],
    by_id: dict[str, dict],
) -> tuple[str, dict | None]:
    """A preset's label (its id, else the name it gets) and its sheet or creature template (None: unresolved)."""
    if f.get("sheet"):
        _, sheet = _found(f["sheet"], folder, s_bases[0], sheet_for, s_bases[1])
        src = sheet if isinstance(sheet, dict) else None
    else:
        src = by_id.get(f.get("creature"))
    label = f.get("id") or (src or {}).get("name") or f.get("sheet") or f.get("creature")
    return str(label), src


def _loadouts(data: dict, source: Callable[[dict], tuple[str, dict | None]]) -> tuple[list[str], list[str]]:
    """lint_scenario()'s (errors, warnings) of each preset's and wave fighter's loadout (`source`: _preset_source())."""
    errors, warnings = [], []
    for f in data.get("fighters", []):
        e, w = loadout_problems(f, source(f))
        errors += e
        warnings += w
    for i, wave in enumerate(data.get("waves") or [], 1):
        for f in wave.get("fighters") or []:
            errors += loadout_problems(f, source(f), where=f"wave {i}")[0]
    return errors, warnings


def loadout_problems(
    f: dict, found: tuple[str, dict | None], *, where: str = "fighters"
) -> tuple[list[str], list[str]]:
    """(errors, warnings) of a preset's or a wave fighter's loadout, checked as a sheet's starting one.

    Counted as the fighter would start: the entry's `pack` and `worn`, or where it has none its sheet's or creature's.
    Errors (pack_errors()): a bulky object, a load over 2 x STR + 2, a pack on a non-humanoid, a worn object that isn't
    equipment, two pieces in a slot. Warnings, for a preset's own pack only (`where` left alone; a wave fighter is
    nobody to trade with): an object with no `value` ("barman: hip flask has no value: it is not for sale"); money
    needs none.
    """
    label, src = found
    errors = []
    if src is not None and (f.get("pack") is not None or f.get("worn") is not None):
        own = src.get("starting_status") or src  # a sheet's start, or a creature template (its `pack`)
        start = {k: f[k] if k in f else own.get(k) for k in ("pack", "worn")}
        c = {"stats": src["stats"], "creature_type": R.creature_type(src), "starting_status": start}
        errors = [f"{where}: {label}: {e.removeprefix('starting ')}" for e in pack_errors(c)]
    if where != "fighters":
        return errors, []
    warnings = [
        f"{label}: {o['name']} has no value: it is not for sale"
        for o in f.get("pack") or []
        if o.get("value") is None and not R.is_money(o)
    ]
    return errors, warnings


def _scenario_map(
    data: dict,
    map_bases: Iterable[Path | str | None] | None,
    grid_for: Callable[[Path], object],
    *,
    errors: list[str],
    warnings: list[str],
    root: Path | str | None = None,
    warn: bool = True,
) -> dict | None:
    """lint_scenario()'s map: the grid, None when the map is missing or has errors.

    lint_scenario()'s map: its errors and warnings (prefixed "map: ") added to the lists; the grid, None when the map is
    missing or has errors.
    """
    bases = R.scenario_map_bases() if map_bases is None else map_bases
    mpath, mdata = _found(data["map"], None, bases, grid_for, R.MAPS_PATH if root is None else root)
    grid = None
    if mpath is None:
        errors.append(f"map {data['map']!r} not found")
    elif isinstance(mdata, str):
        errors.append(f"map: {mdata}")
    else:
        m_err, m_warn = lint_map(mdata, warn=warn)
        errors += [f"map: {e}" for e in m_err]
        warnings += [f"map: {w}" for w in m_warn]
        if not m_err:
            grid = R.grid_of(mdata, mpath)
    return grid


def _who_is(
    f: dict,
    where: str,
    *,
    folder: Path | None,
    s_bases: tuple[Iterable[Path | str | None], Path | str | None],
    sheet_for: Callable[[Path], dict | None],
    by_id: dict[str, dict],
    spawned: dict[str, int],
    errors: list[str],
    sizes: dict[str, int] | None = None,
) -> tuple[str, bool, str | None]:
    """lint_scenario()'s who_is(): (label, fixed, sheet name or None).

    Errors added to `errors`, `spawned` counting each creature's copies, `sizes` the footprint of a fighter bigger
    than a cell (by label); `s_bases` is (the sheet bases, the fighters folder a moved sheet is looked for in).
    """
    if f.get("sheet"):
        spath, sheet = _found(f["sheet"], folder, s_bases[0], sheet_for, s_bases[1])
        if spath is None:
            errors.append(f"{where}: sheet {f['sheet']!r} not found")
        elif isinstance(sheet, str):
            errors.append(f"{where}: {f['sheet']!r}: {sheet}")
        else:
            if sizes is not None and R.foot(sheet) > 1:
                sizes[sheet["name"]] = R.foot(sheet)
            return sheet["name"], R.fixed(sheet), sheet["name"]
        return f["sheet"], False, None
    tpl = by_id.get(f["creature"])
    if tpl is None:
        errors.append(f"{where}: unknown creature {f['creature']!r}")
        return f["creature"], False, None
    n = spawned[tpl["id"]] = spawned.get(tpl["id"], 0) + 1
    if sizes is not None and R.foot(tpl) > 1:
        sizes[f"{tpl['name']} {n}"] = R.foot(tpl)
    return f"{tpl['name']} {n}", R.fixed(tpl), None


def _stand_presets(
    fighters: list[dict], who_is: WhoIs, standing: list[tuple[str, tuple]], errors: list[str]
) -> tuple[int, set[str], list[tuple[str, dict]]]:
    """lint_scenario()'s presets: returns (how many can move, the sides with a preset able to act, those in a zone).

    lint_scenario()'s presets: each one's (label, cell) added to `standing`, two presets with one name added to
    `errors`; returns (how many can move, the sides with a preset able to act, each (label, preset) with a zone).
    """
    names: dict[str, int] = {}
    movable = 0
    acting_sides = set()  # sides with a slot or a preset able to act
    zoned = []
    for f in fighters:
        label, is_fixed, sheet_name = who_is(f, "fighters")
        if sheet_name:
            names[sheet_name] = names.get(sheet_name, 0) + 1
        movable += not is_fixed
        if f.get("side") and not is_fixed:
            acting_sides.add(f["side"])
        if f.get("at") is not None:
            standing.append((label, tuple(f["at"])))
        else:
            zoned.append((label, f))
    for name, n in names.items():
        if n > 1:
            errors.append(f"two fighters are named {name!r}")
    return movable, acting_sides, zoned


def lint_cell(cell: Sequence[int], grid: dict) -> tuple:
    """A cell as a scenario writes it ([x, y] or [x, y, level]) as a cell of `grid` (R.to_cell()).

    As written (so off the map: its level is missing) when the map has no such level.
    """
    try:
        return R.to_cell(cell, grid)
    except ValueError:
        return tuple(cell)


def lint_zone(zone: Sequence[int], grid: dict) -> tuple | None:
    """A zone as a scenario writes it as cells of `grid`, corners in order (R.zone_to_cells()); None off the map.

    None when the map has no such level, or a corner isn't one of its cells.
    """
    try:
        x1, y1, x2, y2 = R.zone_to_cells(zone, grid)
    except ValueError:
        return None
    rect = (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
    return rect if (rect[0], rect[1]) in grid["cells"] and (rect[2], rect[3]) in grid["cells"] else None


def _standing_cell_errors(
    placed: list[tuple[str, tuple]], grid: dict, errors: list[str], sizes: dict[str, int] | None = None
) -> None:
    """lint_scenario()'s cells off the map or blocking, for each (label, cell) of `placed`.

    A fighter bigger than a cell (`sizes`, by label) has every cell of its footprint checked: the first bad one.
    """
    for label, written in placed:
        top = lint_cell(written, grid)
        for cell in R.square(top, (sizes or {}).get(label, 1)) if len(top) == R.XY_LEN else (top,):
            if cell not in grid["cells"]:
                errors.append(f"{label}: cell {R.fmt_cell(cell, grid)} is off the map ({grid['w']}x{grid['h']})")
                break
            if grid["cells"][cell]["blocks"]:
                errors.append(f"{label}: cell {R.fmt_cell(cell, grid)} blocks ({grid['cells'][cell]['name']})")
                break


def _held_cells(
    standing: list[tuple[str, tuple]], errors: list[str], sizes: dict[str, int] | None = None, grid: dict | None = None
) -> dict[tuple, str]:
    """The label standing on each cell (the first one), a footprint's every cell; two on one cell added to `errors`.

    Cells as written; a footprint bigger than a cell (`sizes`) is laid out on `grid`'s cells (R.to_cell()).
    """
    held: dict[tuple, str] = {}
    for label, cell in standing:
        n = (sizes or {}).get(label, 1)
        cells = [cell]
        if n > 1 and grid is not None:
            top = lint_cell(cell, grid)
            cells = [tuple(R.from_cell(x, grid)) if R.leveled(grid) else x for x in R.square(top, n)]
        for x in cells:
            if x in held and held[x] != label:
                errors.append(f"{held[x]} and {label} share cell {R.fmt_cell(x)}")
                break
            held.setdefault(x, label)
    return held


def _place_zoned_presets(
    zoned: list[tuple[str, dict]],
    grid: dict | None,
    held: dict[tuple, str],
    standing: list[tuple[str, tuple]],
    sizes: dict[str, int],
) -> list[str]:
    """lint_scenario()'s presets in a zone, placed as the fight places them (PO.place_in_zones()): the errors.

    A zone off the map or with no cell to stand on, or no room left for one of them, by the fight's greedy rule (so a
    zone it strands a big fighter in is reported). Each one placed is added to `held` and `standing`, written as a
    file writes it.
    """
    from fights.engine import playout as PO  # noqa: PLC0415  playout imports this module

    errors = []
    for label, f in zoned:
        found = zone_errors(label, f["zone"], grid)
        errors += found
        if found or grid is None:
            continue
        rect = lint_zone(f["zone"], grid)
        n, taken = sizes.get(label, 1), {lint_cell(c, grid) for c in held}
        free = [
            x
            for x in PO.zone_cells(rect, grid)
            if all(y in grid["cells"] and not grid["cells"][y]["blocks"] and y not in taken for y in R.square(x, n))
        ]
        cell = PO.nearest_zone_cell(rect, free, n)
        if cell is None:
            errors.append(f"{label}: {_zone_words(f['zone'])} has no room left")
            continue
        standing.append((label, tuple(R.from_cell(cell, grid))))
        for x in R.square(cell, n):
            held.setdefault(tuple(R.from_cell(x, grid)) if R.leveled(grid) else x, label)
    return errors


def stuck_warnings(standing: list[tuple[str, tuple]], data: dict, grid: dict, sizes: dict[str, int]) -> list[str]:
    """A large or huge preset or wave fighter whose footprint can walk to nobody else's cell from where it starts.

    R.path_steps() for its footprint (walls only: fighters move) to each other preset's, slot's and wave fighter's
    cell; "<label> can't reach anyone from where it starts" when none is in its field.
    """
    entries = list(standing)
    for i, w in enumerate(data.get("waves", [])):
        spawned: dict[str, int] = {}
        for f in w.get("fighters", []):
            if f.get("at") is not None:
                key = f.get("creature") or f.get("sheet")
                spawned[key] = spawned.get(key, 0) + 1
                entries.append((f"waves[{i}] {key}", tuple(f["at"])))
    out = []
    for label, written in standing:
        n = sizes.get(label, 1)
        if n == 1:
            continue
        top = lint_cell(written, grid)
        others = [lint_cell(c, grid) for lab, c in entries if lab != label]
        if others and not any(top in R.path_steps(grid, o, n) for o in others if o in grid["cells"]):
            out.append(f"{label} can't reach anyone from where it starts")
    return out


def _slot_zones(slots: list[dict], errors: list[str]) -> dict[str, list]:
    """The slots' zones by side (each normalised to x1, y1, x2, y2); a zone with no side added to `errors`."""
    zones: dict[str, list] = {}
    for s in slots:
        if s.get("zone") is None:
            continue
        rect = (
            min(s["zone"][0], s["zone"][2]),
            min(s["zone"][1], s["zone"][3]),
            max(s["zone"][0], s["zone"][2]),
            max(s["zone"][1], s["zone"][3]),
            *s["zone"][4:],  # its level
        )
        if not s.get("side"):
            errors.append(f"slot {s['label']!r}: a zone needs a side")
            continue
        zones.setdefault(s["side"], []).append(rect)
    return zones


def _slot_zone_errors(slots: list[dict], grid: dict | None, held: dict[tuple, str], errors: list[str]) -> None:
    """lint_scenario()'s slot zone errors, added to `errors`.

    lint_scenario()'s slot zones: a zone with no side, two zones on one side, a zone off the map or with fewer free
    cells than its slots, added to `errors`.
    """
    zones = _slot_zones(slots, errors)
    for side, rects in zones.items():
        if len(set(rects)) > 1:
            errors.append(f"slots of {side} use two zones")
            continue
        if grid is None:
            continue
        rect = lint_zone(rects[0], grid)
        if rect is None:
            errors.append(f"the {side} zone is outside the map ({grid['w']}x{grid['h']})")
            continue
        taken = {lint_cell(c, grid) for c in held}
        free = [
            (x, y)
            for y in range(rect[1], rect[3] + 1)
            for x in range(rect[0], rect[2] + 1)
            if (x, y) in grid["cells"] and not grid["cells"][(x, y)]["blocks"] and (x, y) not in taken
        ]
        if len(free) < len(rects):
            errors.append(f"the {side} zone holds {len(free)} free cells for {len(rects)} slots")


def known_sides(data: dict) -> set:
    """The sides a scenario's presets, slots and wave fighters are on."""
    entries = [
        *data.get("fighters", []),
        *data.get("slots", []),
        *(f for w in data.get("waves", []) for f in w["fighters"]),
    ]
    return {e["side"] for e in entries if e.get("side")}


def _zone_words(zone: list[int]) -> str:
    """A zone as a file writes it, in words, corners in order: "zone 1,1 to 3,3"."""
    x1, y1, x2, y2 = min(zone[0], zone[2]), min(zone[1], zone[3]), max(zone[0], zone[2]), max(zone[1], zone[3])
    return f"zone {R.fmt_cell((x1, y1, *zone[4:]))} to {R.fmt_cell((x2, y2, *zone[4:]))}"


def zone_errors(label: str, zone: list[int], grid: dict | None) -> list[str]:
    """A zone off the map, or with no cell to stand on."""
    if grid is None:
        return []
    words = _zone_words(zone)
    rect = lint_zone(zone, grid)
    if rect is None:
        return [f"{label}: {words} is outside the map ({grid['w']}x{grid['h']})"]
    x1, y1, x2, y2 = rect
    if all(grid["cells"].get((x, y), {"blocks": True})["blocks"] for y in range(y1, y2 + 1) for x in range(x1, x2 + 1)):
        return [f"{label}: {words} has no cell to stand on"]
    return []


def goal_errors(fighters: Sequence[dict], grid: dict | None, label: str = "fighters") -> list[str]:
    """The presets' (or a wave's fighters') goals (goal-zones) off the map or with no cell to stand on."""
    errors = []
    for k, f in enumerate(fighters, 1):
        if f.get("goal") is not None:
            who = f.get("id") or f.get("creature") or (Path(f["sheet"]).stem if f.get("sheet") else f"fighter {k}")
            errors += zone_errors(f"{label}: {who}: goal", f["goal"], grid)
    return errors


def peace_errors(data: dict, grid: dict | None) -> list[str]:
    """lint_scenario()'s checks of what only a peaceful place reads: the presets' greetings and the trigger zones.

    A preset's `night` other than present, absent or asleep; a greeting with no text, a choice with no text or another
    `then` than end, leave or fight; a trigger zone off the map, with no cell to stand on, or over a party slot (the
    party would start a fight on arrival).
    """
    errors = [
        f"presets: {f.get('id') or f'preset {k}'}: night must be present, absent or asleep"
        for k, f in enumerate(data.get("fighters", []), 1)
        if f.get("night") is not None and f["night"] not in S.NIGHT_PRESENCE
    ]
    for k, f in enumerate(data.get("fighters", []), 1):
        g = f.get("greeting")
        if g is None:
            continue
        label = f"fighters: {f.get('id') or f'preset {k}'}: greeting"
        if not str(g.get("text") or "").strip():
            errors.append(f"{label} has no text")
        for n, ch in enumerate(g.get("choices") or [], 1):
            words = f"{label}: choice {n} ({ch.get('text') or ''!r})"
            if not str(ch.get("text") or "").strip():
                errors.append(f"{label}: choice {n} has no text")
            if ch.get("then", "end") not in PC.THENS:
                errors.append(f"{words} has then {ch.get('then')!r}: it must be end, leave or fight")
    slots = data.get("slots", [])
    for n, t in enumerate(data.get("triggers") or [], 1):
        zone = t["zone"] if isinstance(t, dict) else t
        label = f"triggers: {n}"
        errs = zone_errors(label, zone, grid)
        errors += errs
        if errs:
            continue
        for s in slots:
            rect = [*s["at"][:2], *s["at"][:2]] if s.get("at") is not None else s.get("zone")
            if rect is not None and _overlap(rect, zone):
                errors.append(f"{label}: the zone covers the slot {s['label']!r}: the party would start a fight there")
                break
    return errors


def objective_errors(data: dict, grid: dict | None, who_is: WhoIs, known_objects: set[str]) -> list[str]:
    """lint_scenario()'s checks of objectives and waves (and the presets' ids).

    Duplicate preset ids, an unknown `who` id, an unknown object in `take`, a zone off the map or with no cell to stand
    on, a side nobody is on, a wave fighter that doesn't resolve or whose cell is off the map or blocks, a sheet in a
    repeating wave, a digit in a wave's message, a preset's or a wave fighter's goal off the map or with no cell to
    stand on (goal_errors()).
    """
    errors = []
    ids: dict = {}
    for f in data.get("fighters", []):
        if f.get("id"):
            ids[f["id"]] = ids.get(f["id"], 0) + 1
    errors += [f"two presets have the id {i!r}" for i, n in ids.items() if n > 1]
    sides = known_sides(data)
    for o in data.get("objectives", []):
        errors += _objective_errors(o, sides, ids, known_objects, grid)
    for n, w in enumerate(data.get("waves", []), 1):
        errors += _wave_errors(f"wave {n}", w, sides, grid, who_is)
    return errors + goal_errors(data.get("fighters", []), grid)


def _objective_errors(
    o: dict, sides: set[str], ids: dict[str, int], known_objects: set[str], grid: dict | None
) -> list[str]:
    """objective_errors() for one objective: a side nobody is on, an unknown id or object, its zone's errors."""
    errors = []
    label = f"objectives: {o['type']} for {o['side']}" if o.get("side") else f"objectives: {o['type']} for everyone"
    if o.get("side") and o["side"] not in sides:
        errors.append(f"{label}: no preset, slot or wave is on side {o['side']!r}")
    errors += [f"{label}: unknown id {i!r}" for i in o.get("who") or [] if i not in ids]
    if o.get("object") is not None and o["object"].lower() not in known_objects:
        errors.append(f"{label}: unknown object {o['object']!r}")
    if o.get("zone") is not None:
        errors += zone_errors(label, o["zone"], grid)
    return errors


def _wave_errors(label: str, w: dict, sides: set[str], grid: dict | None, who_is: WhoIs) -> list[str]:
    """objective_errors() for one wave: its trigger's sides and zone, a digit in its message, its fighters."""
    errors = []
    when = w["when"]
    for side in (when.get("side"), when.get("down")):
        if side is not None and side not in sides:
            errors.append(f"{label}: no preset, slot or wave is on side {side!r}")
    if when.get("entered") is not None:
        errors += zone_errors(label, when["entered"], grid)
    if any(ch.isdigit() for ch in w["message"]):
        errors.append(f"{label}: the message has a digit (the narrator's words have no numbers)")
    repeats = (w.get("times") or 1) > 1
    for f in w["fighters"]:
        name, _, _ = who_is(f, label)
        if repeats and f.get("sheet"):
            errors.append(f"{label}: {name} is a sheet, who comes in once: a repeating wave brings creatures")
        if f.get("zone") is not None:
            errors += zone_errors(f"{label}: {name}", f["zone"], grid)
        if f.get("goal") is not None:
            errors += zone_errors(f"{label}: {name}: goal", f["goal"], grid)
        if f.get("at") is not None and grid is not None:
            n = getattr(who_is, "sizes", {}).get(name, 1)
            _standing_cell_errors([(f"{label}: {name}", tuple(f["at"]))], grid, errors, {f"{label}: {name}": n})
    return errors


OPPOSITE = (((0, -1), (0, 1)), ((-1, 0), (1, 0)), ((-1, -1), (1, 1)), ((1, -1), (-1, 1)))


def terrain_warnings(data: dict, grid: dict, used: set) -> list[str]:
    """Terrain that can't work.

    A crossable cell with no way across (nothing walkable or crossable on two opposite sides), a `stay` effect on a
    blocking cell (nobody ends a turn there), an `enter` effect on a cell nobody can enter (blocking and not crossable),
    a `once` effect on `stay` (it fires once ever on a cell, the first time anyone ends a turn there), cover on an
    opaque cell (no shot flies over it), `slide` on a blocking cell, `soft` on a blocking cell with no `shoved` effect,
    and a dark map with no light.
    """
    out = []
    cells = grid["cells"]

    def passable(c: tuple[int, int]) -> bool:
        e = cells.get(c)
        return e is not None and (not e["blocks"] or e["cross"])

    for g, e in data["legend"].items():
        if g not in used and g != ".":
            continue
        k = R.cell_kind(e)
        name = f"legend {g!r} ({e['name']})"
        if k["cross"]:
            mine = [(x, y) for y, row in enumerate(data["rows"]) for x, h in enumerate(row) if h == g]
            stuck = [
                c
                for c in mine
                if not any(
                    passable((c[0] + a[0], c[1] + a[1])) and passable((c[0] + b[0], c[1] + b[1])) for a, b in OPPOSITE
                )
            ]
            if stuck:
                out.append(
                    f"{name}: {len(stuck)} crossable cell{'s' if len(stuck) != 1 else ''} can't be crossed "
                    f"(first at {R.fmt_cell(stuck[0])})"
                )
        whens = {x["when"] for x in k["effects"]}
        if k["blocks"] and "stay" in whens:
            out.append(f"{name}: a stay effect on a blocking cell (nobody ends a turn there)")
        if k["blocks"] and not k["cross"] and "enter" in whens:
            out.append(f"{name}: an enter effect on a cell nobody can enter")
        if any(x.get("once") and x["when"] == "stay" for x in k["effects"]):
            out.append(f"{name}: a once effect on stay fires once ever on each cell (the first turn ended there)")
        if k["cover"] and k["opaque"]:  # a shot never flies over it (flight_line() stops before it)
            out.append(f"{name}: cover on an opaque cell never applies")
        out += _ground_warnings(name, k)
    if data.get("dark") and not grid.get("light_cells"):
        out.append("a dark map with no light: nothing is lit (give a legend entry a light)")
    return out


def _ground_warnings(name: str, k: dict) -> list[str]:
    """terrain_warnings() for one legend entry's slide and soft (R.cell_kind() `k`): ground nothing can be on."""
    out = []
    if k["slide"] and k["blocks"]:
        out.append(f"{name}: slide on a blocking cell (nobody is ever pushed onto it)")
    if k["soft"] and k["blocks"] and not any(x["when"] == "shoved" for x in k["effects"]):
        out.append(f"{name}: soft on a blocking cell with no shoved effect (nothing lands on it)")
    return out


# --------------------------------------------------------------------------- tournaments

TWO_SLOTS = "needs exactly two slots on two different sides"


def slots_problem(sides: list[str | None], team_size: int = 1) -> str | None:
    """Why a scenario's slot sides (`sides`, in slot order) can't hold two entrants of `team_size`, or None."""
    counts: dict[str | None, int] = {}
    for s in sides:
        counts[s] = counts.get(s, 0) + 1
    if len(counts) == MIN_FIGHTERS and None not in counts and set(counts.values()) == {team_size}:
        return None
    return TWO_SLOTS if team_size == 1 else f"needs {team_size} slots on each of two sides"


def scenario_tournament_problems(
    data: object,
    path: str | Path | None = None,
    *,
    lint_errors: list[str] | None = None,
    creatures: Iterable[object] | None = None,
    sheet_for: Callable[[Path], dict | None] | None = None,
    sheet_bases: Iterable[Path | str | None] | None = None,
    team_size: int = 1,
    kind: str = S.DUEL,
    sides: int = 2,
    sheet_root: Path | str | None = None,
) -> list[str]:
    """Why a scenario can't be a tournament round of type `kind` (empty: it can), the first reason first.

    Its lint errors (`lint_errors`, else lint_scenario(data, path)), then, for a duel: slots on exactly two different
    sides, `team_size` on each (slots_problem()); every objective (or default last_side one) for one of those sides;
    each side able to win (an objective of its own, or a `protect` of the other side); every preset and wave fighter on
    one of the two sides, or fixed. A free for all or random teams: _crowd_problems() for `sides` sides of `team_size`;
    an agility round: _course_problems().
    """
    errors = lint_scenario(data, path, warn=False)[0] if lint_errors is None else lint_errors
    if errors:
        return list(errors)
    slot_sides = [s.get("side") for s in data.get("slots", [])]
    if kind == S.DUEL and (why := slots_problem(slot_sides, team_size)):
        return [why]
    creatures = R.common_creatures() if creatures is None else creatures
    by_id = {t.get("id"): t for t in creatures if isinstance(t, dict)}
    folder = Path(path).resolve().parent if path is not None else None
    bases = R.scenario_sheet_bases() if sheet_bases is None else sheet_bases
    sheet_for = sheet_for or read_sheet_file
    entries = [("preset", f) for f in data.get("fighters", [])]
    entries += [(f"wave {i}:", f) for i, w in enumerate(data.get("waves", []), 1) for f in w["fighters"]]
    spawned: dict[str, int] = {}
    others: list[tuple[str, str | None]] = []  # the presets and wave fighters who aren't fixed: (who, side)
    for what, f in entries:
        label, is_fixed, side = _entry_side(
            f, by_id, spawned, lambda raw: _found(raw, folder, bases, sheet_for, sheet_root or R.FIGHTERS_PATH)
        )
        if not is_fixed:
            others.append((f"{what} {label!r}", side))
    if kind in (S.FREE_FOR_ALL, S.RANDOM_TEAMS):
        return _crowd_problems(data, slot_sides, others, team_size, sides)
    if kind == S.AGILITY:
        return _course_problems(data, slot_sides, others)
    out = [f"{who} is {_on_side(side)}" for who, side in others if side not in slot_sides]
    return out + _objective_side_problems(data, set(slot_sides))


def _on_side(side: str | None) -> str:
    return f"on side {side!r}" if side else "on their own"


def _crowd_problems(
    data: dict, slot_sides: list[str | None], others: list[tuple[str, str | None]], team_size: int, sides: int
) -> list[str]:
    """Why a scenario can't be a free for all of `sides` entrants (or random teams) of `team_size`, the first first.

    At least `sides` slot sides, each with at least `team_size` slots; no objective but a `last_side` for each slot side
    (or none at all); nobody else who isn't fixed.
    """
    counts = Counter(s for s in slot_sides if s)
    if len(counts) < sides:
        return [f"needs slots on at least {sides} sides"]
    if None in slot_sides:
        return ["needs a side for every slot"]
    if min(counts.values()) < team_size:
        return [f"needs at least {team_size} slots on each side"]
    out = [f"{who} isn't fixed: only the entrants fight in a free for all" for who, _side in others]
    objectives = data.get("objectives") or []
    out += [
        f"objective {i}: a free for all has last_side objectives only, one for each slot side"
        for i, o in enumerate(objectives, 1)
        if o.get("type") != "last_side" or o.get("side") not in counts
    ]
    if objectives and not out:
        mine = {o["side"] for o in objectives}
        out += [f"side {s!r} can never win" for s in counts if s not in mine]
    return out


def _course_problems(data: dict, slot_sides: list[str | None], others: list[tuple[str, str | None]]) -> list[str]:
    """Why a scenario can't be an agility round: a slot, a `finish` its runner races in, and no other runner of it."""
    if not slot_sides:
        return ["needs a slot for the runner"]
    runner = slot_sides[0]
    finish = [o for o in data.get("objectives") or [] if o.get("type") == "finish" and OB.runner_of(o, runner)]
    if not finish:
        return ["needs a finish objective"]
    return [f"{who} would be a runner too" for who, side in others if any(OB.runner_of(o, side) for o in finish)]


def _objective_side_problems(data: dict, sides: set[str]) -> list[str]:
    """scenario_tournament_problems(): objectives for a third side, and a slot side that can never win."""
    objectives = OB.defaults(data)
    out = [
        f"objective {i}: side {o.get('side')!r} isn't a slot side"
        for i, o in enumerate(objectives, 1)
        if o.get("side") not in sides
    ]
    for s in sorted(sides):
        wins = any(o["side"] == s and o["type"] != "protect" for o in objectives)
        if not wins and not any(o["side"] != s and o["type"] == "protect" for o in objectives):
            out.append(f"side {s!r} can never win")
    return out


def _entry_side(
    f: dict, by_id: dict, spawned: dict[str, int], find: Callable[[str], tuple[Path | None, object]]
) -> tuple[str, bool, str | None]:
    """A preset's or wave fighter's (name as spawned, fixed, side): its own side, else its sheet's or template's."""
    if f.get("creature"):
        tpl = by_id.get(f["creature"]) or {}
        n = spawned[f["creature"]] = spawned.get(f["creature"], 0) + 1
        return f"{tpl.get('name', f['creature'])} {n}", R.fixed(tpl), f.get("side") or tpl.get("side")
    _, sheet = find(f["sheet"])
    sheet = sheet if isinstance(sheet, dict) else {}
    return sheet.get("name", f["sheet"]), R.fixed(sheet), f.get("side") or sheet.get("side")


def tournament_errors(
    data: object,
    path: str | Path | None = None,
    *,
    sheet_for: Callable[[Path], dict | None] | None = None,
    creatures: Iterable[object] | None = None,
    scenarios: str | Path | None = None,
    problems: Callable[[str, int, str, int], list[str]] | None = None,
    sheet_bases: Iterable[Path | str | None] | None = None,
    sheet_root: Path | str | None = None,
) -> list[str]:
    """Every error of a tournament record (schema.Tournament) as written; `path`: its file.

    The schema's messages; a participant's or team member's sheet not found or refused (resolved like a scenario
    preset's, from the tournament's folder), an unknown creature; a team named like a fighter; a round's or playoff
    round's scenario not found (R.find_scenario() in `scenarios`, default R.SCENARIOS_PATH) or not eligible
    (`problems(scenario path, team size, round type, sides)`, default scenario_file_problems(): its first problem).
    """
    errors = S.tournament_errors(data)
    if errors:
        return errors
    folder = Path(path).resolve().parent if path is not None else None
    hooks = {
        "folder": folder,
        "sheet_for": sheet_for or read_sheet_file,
        "creatures": {
            t.get("id"): t for t in (R.common_creatures() if creatures is None else creatures) if isinstance(t, dict)
        },
        "bases": R.scenario_sheet_bases() if sheet_bases is None else sheet_bases,
        "search": R.FIGHTERS_PATH if sheet_root is None else sheet_root,
    }
    names: list[str] = []
    if data.get("teams") is None:
        for i, p in enumerate(data["participants"], 1):
            errors += _entrant_errors(p, f"participants {i}", hooks, names)
    else:
        for i, t in enumerate(data["teams"], 1):
            for j, p in enumerate(t["members"], 1):
                errors += _entrant_errors(p, f"teams {i}: members {j}", hooks, names)
        fighters = set(numbered(names))
        errors += [f"teams: {t['name']!r} is also a fighter's name" for t in data["teams"] if t["name"] in fighters]
    where = R.SCENARIOS_PATH if scenarios is None else scenarios
    problems = problems or scenario_file_problems
    for key in ("rounds", "playoff_rounds"):
        for i, item in enumerate(data.get(key, []), 1):
            raw = S.round_scenario(item)
            kind, team_size, sides = S.round_needs(data, item)
            found = R.find_scenario(raw, where, folder)
            if found is None:
                errors.append(f"{key} {i}: no scenario {raw!r}")
            elif why := problems(found, team_size, kind, sides):
                errors.append(f"{key} {i}: {raw}: {why[0]}")
    return errors


def read_scenario_file(path: str | Path) -> tuple[dict | None, list[str]]:
    """campaign_lint()'s default scenario hook: (the scenario file's record, lint_scenario() errors)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None, [f"can't read the scenario ({e})"]
    return data, lint_scenario(data, path, warn=False)[0]


def campaign_lint(
    data: object,
    path: str | Path | None = None,
    *,
    sheet_for: Callable[[Path], dict | None] | None = None,
    creatures: Iterable[object] | None = None,
    scenarios: str | Path | None = None,
    scenario_for: Callable[[str], tuple[dict | None, list[str]]] | None = None,
    sheet_bases: Iterable[Path | str | None] | None = None,
    sheet_root: Path | str | None = None,
) -> tuple[list[str], list[str]]:
    """(errors, warnings) of a campaign record (schema.Campaign) as written; `path`: its file.

    Errors: the schema's messages; an id two steps or endings share; an unknown `start` or `go`; a roster smaller
    than the party, a roster or `joins` entry that doesn't resolve (like a tournament's participants); per step, a
    scenario not found (R.find_scenario() in `scenarios`, default R.SCENARIOS_PATH, then the campaign's folder), with
    lint errors (`scenario_for(path)`: (record, errors), default read_scenario_file()), with no slot on the party's
    side or one on another side, a `sets` preset the scenario hasn't; no option without flags for a win, or for a
    loss. Warnings: a step or an ending nothing goes to, a flag tested that no step sets.
    """
    errors = S.campaign_errors(data)
    if errors:
        return errors, []
    folder = Path(path).resolve().parent if path is not None else None
    hooks = {
        "folder": folder,
        "sheet_for": sheet_for or read_sheet_file,
        "creatures": {
            t.get("id"): t for t in (R.common_creatures() if creatures is None else creatures) if isinstance(t, dict)
        },
        "bases": R.scenario_sheet_bases() if sheet_bases is None else sheet_bases,
        "search": R.FIGHTERS_PATH if sheet_root is None else sheet_root,
        "scenarios": R.SCENARIOS_PATH if scenarios is None else scenarios,
        "scenario_for": scenario_for or read_scenario_file,
    }
    steps, endings = data["steps"], data.get("endings", [])
    ids = [x["id"] for x in [*steps, *endings]]
    errors += [
        f"id {i!r} is used twice (steps and endings share their ids)"
        for i in sorted({i for i in ids if ids.count(i) > 1})
    ]
    if data["start"] not in {st["id"] for st in steps}:
        errors.append(f"start: unknown step {data['start']!r}")
    errors += _party_errors(data["party"], hooks)
    known = {*ids, S.PARTY_LOST, S.TOO_LATE}
    for st in steps:
        errors += _step_errors(st, known, hooks)
    return errors, _campaign_warnings(data)


def campaign_errors(data: object, path: str | Path | None = None, **hooks: object) -> list[str]:
    """campaign_lint()'s errors alone (the loader's and the editor's refusals)."""
    return campaign_lint(data, path, **hooks)[0]


def _party_errors(party: dict, hooks: dict) -> list[str]:
    """campaign_lint(): the roster's entries that don't resolve, and a roster smaller than the party."""
    roster = party.get("roster")
    if roster is None:
        return []
    out = []
    for i, p in enumerate(roster, 1):
        out += _entrant_errors(p, f"party: roster {i}", hooks, [])
    if len(roster) < party["size"]:
        out.append(f"party: the roster has {len(roster)}, fewer than the party's {party['size']}")
    return out


def _step_errors(st: dict, known: set[str], hooks: dict) -> list[str]:
    """campaign_lint(): one step's scenario, presets, joins and ways on."""
    label = f"steps: {st['id']}"
    out = _step_scenario_errors(st, label, hooks)
    for j, p in enumerate(st.get("joins", []), 1):
        out += _entrant_errors(p, f"{label}: joins {j}", hooks, [])
    out += [f"{label}: next goes to unknown step {o['go']!r}" for o in st["next"] if o["go"] not in known]
    for result, word in (("win", "win"), ("lose", "loss")):
        if not any(fallback(o, result) for o in st["next"]):
            out.append(f"{label}: nothing to go to after a {word}")
    return out


def fallback(option: dict, result: str) -> bool:
    """A `next` option taken after `result` whatever the flags: no `flags`, no `not_flags`, its result or none."""
    return not option.get("flags") and not option.get("not_flags") and option.get("result") in (None, result)


def _step_scenario_errors(st: dict, label: str, hooks: dict) -> list[str]:
    """campaign_lint(): a step's scenario found and linted, its slots all on the party's side, its preset ids."""
    raw = st["scenario"]
    found = R.find_scenario(raw, hooks["scenarios"], hooks["folder"])
    if found is None:
        return [f"{label}: no scenario {raw!r}"]
    sc, errs = hooks["scenario_for"](found)
    if errs or sc is None:
        return [f"{label}: {raw}: {errs[0] if errs else 'not a scenario'}"]
    sides = [s.get("side") for s in sc.get("slots", [])]
    if not sides:
        return [f"{label}: {raw} has no slot for the party"]
    side = st.get("side") or sides[0]
    out = []
    if side not in sides:
        out.append(f"{label}: {raw} has no slot on side {side!r}")
    out += [
        f"{label}: {raw} has a slot on side {other!r}: only the party's side {side!r} is filled"
        for other in dict.fromkeys(x for x in sides if x != side)
    ]
    presets = {f.get("id") for f in sc.get("fighters", []) if f.get("id")}
    for rule in st.get("sets", []):
        when = rule["when"]
        pid = next(iter(when.values())) if isinstance(when, dict) else None
        if pid is not None and pid not in presets:
            out.append(f"{label}: unknown preset {pid!r}")
    return out


def _peace_place_errors(p: dict, hooks: dict) -> list[str]:
    """world_lint(): a peaceful place's scenario is on a map with an exit cell (the party leaves by one)."""
    found = R.find_scenario(p["scenario"], hooks["scenarios"], hooks["folder"])
    if found is None:
        return []
    try:
        grid = R.load_map(R.load_scenario(found)["map_path"])
    except SystemExit, OSError, ValueError:
        return []
    if any("exit" in e["tags"] for e in grid["cells"].values()):
        return []
    return [f"places: {p['id']}: a peaceful place needs an exit to leave by"]


def _campaign_warnings(data: dict) -> list[str]:
    """campaign_lint()'s warnings: a step or an ending nothing goes to, a flag tested and never set."""
    steps, endings = data["steps"], data.get("endings", [])
    gone_to = {o["go"] for st in steps for o in st["next"]}
    out = [
        f"steps: {st['id']}: no step goes here" for st in steps if st["id"] != data["start"] and st["id"] not in gone_to
    ]
    out += [f"endings: {e['id']}: no step goes here" for e in endings if e["id"] not in gone_to]
    set_flags = {r["flag"] for st in steps for r in st.get("sets", [])}
    tested = [f for st in steps for o in st["next"] for f in [*o.get("flags", []), *o.get("not_flags", [])]]
    tested += [j["when"]["flag"] for st in steps for j in st.get("joins", []) if isinstance(j.get("when"), dict)]
    out += [f"flag {f!r} is tested but never set" for f in dict.fromkeys(tested) if f not in set_flags]
    for st in steps:
        late = any(o.get("result") == S.LATE for o in st["next"])
        if st.get("deadline") and not late:
            out.append(f"steps: {st['id']}: late goes to the built-in {S.TOO_LATE}")
        elif late and not st.get("deadline"):
            out.append(f"steps: {st['id']}: a late option without a deadline is never taken")
    return out


# --------------------------------------------------------------------------- worlds


def read_world_map(path: str | Path) -> tuple[dict | None, list[str]]:
    """world_lint()'s default map hook: (the map file's record, lint_map() errors)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None, [f"can't read the map ({e})"]
    return data, lint_map(data)[0]


def world_lint(
    data: object,
    path: str | Path | None = None,
    *,
    maps: str | Path | None = None,
    scenarios: str | Path | None = None,
    map_for: Callable[[str], tuple[dict | None, list[str]]] | None = None,
    scenario_for: Callable[[str], tuple[dict | None, list[str]]] | None = None,
    sheet_for: Callable[[Path], dict | None] | None = None,
    creatures: Iterable[object] | None = None,
    sheet_bases: Iterable[Path | str | None] | None = None,
    sheet_root: Path | str | None = None,
    objects: Iterable[object] | None = None,
    campaigns: str | Path | None = None,
    campaign_for: Callable[[str], tuple[dict | None, list[str]]] | None = None,
) -> tuple[list[str], list[str]]:
    """(errors, warnings) of a world record (schema.World) as written; `path`: its file.

    Errors: the schema's messages; an id two maps, entries or places share; an unknown start map or link; maps that
    aren't a tree under the start map (a map reached by no entry or by two, an entry back up to the start map or an
    ancestor); a place reached by no entry or by two; a map file that doesn't resolve (like --map: the world's
    folder, then `maps`, default R.MAPS_PATH), has lint errors (`map_for(path)`: (record, errors), default
    read_world_map()) or has levels; an entry zone outside its map or with no cell to stand on; an `arrive` or a
    `start.at` that isn't a cell to stand on; a place's scenario not found, with lint errors, or with slots off the
    party's side (as a campaign step's); the party's roster (as a campaign's); the NPCs (_world_npcs()); the arcs
    (_world_arcs(): their campaigns found in `campaigns`, default R.CAMPAIGNS_PATH, and linted by `campaign_for(path)`,
    default campaign_lint() of the file). Warnings: a map other than the start map with no exit cell, two entry zones
    of a map that overlap, a dialogue flag tested and never set or set and never tested, two arcs' steps at one place,
    a world flag with a dot.
    """
    errors = S.world_errors(data)
    if errors:
        return errors, []
    folder = Path(path).resolve().parent if path is not None else None
    hooks = {
        "folder": folder,
        "sheet_for": sheet_for or read_sheet_file,
        "creatures": {
            t.get("id"): t for t in (R.common_creatures() if creatures is None else creatures) if isinstance(t, dict)
        },
        "bases": R.scenario_sheet_bases() if sheet_bases is None else sheet_bases,
        "search": R.FIGHTERS_PATH if sheet_root is None else sheet_root,
        "scenarios": R.SCENARIOS_PATH if scenarios is None else scenarios,
        "scenario_for": scenario_for or read_scenario_file,
        "objects": {
            str(o["name"]).lower()
            for o in (R.common_objects() if objects is None else objects)
            if isinstance(o, dict) and o.get("name")
        },
        "campaigns": R.CAMPAIGNS_PATH if campaigns is None else campaigns,
    }
    hooks["campaign_for"] = campaign_for or (lambda p: read_campaign_file(p, hooks))
    wmaps, places = data["maps"], data.get("places", [])
    ids = [
        *(m["id"] for m in wmaps),
        *(e["id"] for m in wmaps for e in m.get("entries", [])),
        *(p["id"] for p in places),
        *(r["id"] for r in data.get("roads", [])),
        *(g["id"] for m in wmaps for g in m.get("groups", [])),
        *(a["id"] for a in data.get("arcs", [])),
    ]
    errors += [
        f"id {i!r} is used twice (maps, entries and places share their ids)"
        for i in sorted({i for i in ids if ids.count(i) > 1})
    ]
    start = data["start"]["map"]
    map_ids = [m["id"] for m in wmaps]
    if start not in map_ids:
        errors.append(f"start: unknown map {start!r}")
    errors += _party_errors(data["party"], hooks)
    grids = _world_grids(wmaps, folder, maps, map_for or read_world_map, errors)
    into = _world_links(wmaps, {p["id"] for p in places}, errors)
    errors += _world_tree(map_ids, start, into)
    for p in places:
        ways = into.get(("place", p["id"]), [])
        if not ways:
            errors.append(f"places: {p['id']}: no entry leads to it")
        elif len(ways) > 1:
            errors.append(f"places: {p['id']}: reached by two entries ({', '.join(e for _, e in ways)})")
        errors += _step_scenario_errors(p, f"places: {p['id']}", hooks)
    errors += [e for p in places if p.get("peace") for e in _peace_place_errors(p, hooks)]
    errors += _world_cells(data, grids)
    errors += _world_roads(data, grids, hooks)
    group_errors, warnings = _world_groups(wmaps, grids, hooks)
    errors += group_errors
    warnings += _world_warnings(wmaps, start, grids)
    night_errors, night_warnings = _world_night(wmaps)
    errors += night_errors
    warnings += night_warnings
    errors += _world_npcs(data, hooks)
    arc_errors, arc_warnings, arc_flags = _world_arcs(data, hooks)
    errors += arc_errors
    warnings += arc_warnings
    flags_set, flags_tested = DL.flags_used(data.get("npcs", []))
    arc_ids = {a["id"] for a in data.get("arcs", [])}
    tested_by_arcs = [a["start"].get("flag") for a in data.get("arcs", []) if isinstance(a.get("start"), dict)]
    tested_by_arcs = [f for f in tested_by_arcs if f]
    every_set = {*flags_set, *arc_flags}
    tested = dict.fromkeys([*flags_tested, *tested_by_arcs])
    warnings += [f"flag {f!r} is tested but never set" for f in tested if f not in every_set]
    warnings += [
        f"flag {f!r} is set but never tested"
        for f in flags_set
        if f not in flags_tested and f not in tested_by_arcs and "." not in f
    ]
    warnings += [
        f"flag {f!r}: only an arc's flags have a dot ({f.split('.')[0]!r} is no arc of the world)"
        for f in dict.fromkeys([*flags_set, *flags_tested, *tested_by_arcs])
        if "." in f and f.split(".")[0] not in arc_ids
    ]
    warnings += [
        f"places: {p['id']}: a peaceful place is never done: {key} means nothing here"
        for p in places
        if p.get("peace")
        for key in ("once", "done_text")
        if key in p
    ]
    for m in wmaps:
        if (grid := grids.get(m["id"])) is not None:
            errs, warns = encounter_lint(grid, f"maps: {m['id']}", m["turn"], hooks)
            errors += errs
            warnings += warns
    return errors, warnings


def _world_night(wmaps: list[dict]) -> tuple[list[str], list[str]]:
    """world_lint()'s night checks: (errors, warnings).

    Error: a `night_sight` above the map's `sight`. Warnings: a `night_sight` on a long-turn map (it has no night of
    its own), a group's `when` on a long-turn map (the half of the day never changes while the party is there).
    """
    errors, warnings = [], []
    for m in wmaps:
        label, long_turn = f"maps: {m['id']}", not RS.short_turn(m["turn"])
        night_sight, sight = m.get("night_sight"), m.get("sight", S.SIGHT_DEFAULT)
        if night_sight is not None and night_sight > sight:
            errors.append(f"{label}: night_sight {night_sight} is above sight {sight}")
        if night_sight is not None and long_turn:
            warnings.append(f"{label}: night_sight is unused on a long-turn map")
        warnings += [
            f"{label}: group {g['id']}: when on a long-turn map: the half of the day never changes while the party "
            "is there"
            for g in m.get("groups", [])
            if long_turn and g.get("when")
        ]
    return errors, warnings


def world_errors(data: object, path: str | Path | None = None, **hooks: object) -> list[str]:
    """world_lint()'s errors alone (the loader's and the editor's refusals)."""
    return world_lint(data, path, **hooks)[0]


def _world_grids(
    wmaps: list[dict],
    folder: Path | None,
    maps: str | Path | None,
    map_for: Callable[[str], tuple[dict | None, list[str]]],
    errors: list[str],
) -> dict[str, dict]:
    """world_lint(): each overworld map's grid (a map that doesn't resolve, fails its lint or has levels: an error)."""
    grids = {}
    root = R.MAPS_PATH if maps is None else maps
    for m in wmaps:
        label = f"maps: {m['id']}"
        found = R.find_scenario(m["map"], root, folder)
        if found is None and m["map"].lower().endswith(".json"):  # a file name of the maps folder
            hits = FN.files_named(Path(m["map"]).name, root)
            found = str(Path(hits[0]).resolve()) if len(hits) == 1 else None
        if found is None:
            errors.append(f"{label}: no map {m['map']!r}")
            continue
        rec, errs = map_for(found)
        if errs or rec is None:
            errors.append(f"{label}: {m['map']}: {errs[0] if errs else 'not a map'}")
        elif rec.get("levels"):
            errors.append(f"{label}: an overworld map has no levels")
        else:
            grids[m["id"]] = R.grid_of(rec, found)
    return grids


def _world_links(wmaps: list[dict], place_ids: set[str], errors: list[str]) -> dict[tuple[str, str], list]:
    """world_lint(): {(kind, id): [(map id, entry id)]} of what each entry leads to (unknown targets: errors)."""
    map_ids = {m["id"] for m in wmaps}
    into: dict[tuple[str, str], list] = {}
    for m in wmaps:
        for e in m.get("entries", []):
            kind = "map" if e["to"].get("map") is not None else "place"
            target = e["to"][kind]
            if target not in (map_ids if kind == "map" else place_ids):
                errors.append(f"maps: {m['id']}: entry {e['id']} goes to unknown {kind} {target!r}")
            else:
                into.setdefault((kind, target), []).append((m["id"], e["id"]))
    return into


def _world_tree(map_ids: list[str], start: str, into: dict[tuple[str, str], list]) -> list[str]:
    """world_lint(): every map but the start reached by exactly one entry, none leading to the start or above."""
    out = []
    parent = {}
    for mid in map_ids:
        ways = into.get(("map", mid), [])
        if mid == start:
            out += [f"maps: {src}: entry {eid} leads to {mid}, which is above it" for src, eid in ways]
        elif not ways:
            out.append(f"maps: {mid}: no entry leads to it")
        elif len(ways) > 1:
            out.append(f"maps: {mid}: reached by two entries ({', '.join(e for _, e in ways)})")
        else:
            parent[mid] = ways[0][0]
    for mid, src in parent.items():
        at, seen = src, set()
        while at is not None and at not in seen:
            if at == mid:
                eid = into["map", mid][0][1]
                out.append(f"maps: {src}: entry {eid} leads to {mid}, which is above it")
                break
            seen.add(at)
            at = parent.get(at)
    return out


def _world_cells(data: dict, grids: dict[str, dict]) -> list[str]:
    """world_lint(): entry zones on their map with a cell to stand on, `arrive` and `start.at` cells to stand on."""

    def free(grid: dict, cell: tuple[int, int]) -> bool:
        e = grid["cells"].get(cell)
        return e is not None and not e["blocks"]

    out = []
    for m in data["maps"]:
        grid = grids.get(m["id"])
        for e in m.get("entries", []):
            label = f"maps: {m['id']}: entry {e['id']}"
            x1, y1, x2, y2 = e["zone"]
            if grid is not None:
                if max(x1, x2) >= grid["w"] or max(y1, y2) >= grid["h"]:
                    out.append(f"{label}: zone {x1},{y1},{x2},{y2} is outside the map")
                elif not any(
                    free(grid, (x, y))
                    for x in range(min(x1, x2), max(x1, x2) + 1)
                    for y in range(min(y1, y2), max(y1, y2) + 1)
                ):
                    out.append(f"{label}: zone has no cell to stand on")
            target = grids.get(e["to"].get("map") or "")
            if e.get("arrive") and target is not None and not free(target, tuple(e["arrive"])):
                ax, ay = e["arrive"]
                out.append(f"{label}: arrive {ax},{ay} on {e['to']['map']} is not a cell to stand on")
    start = data["start"]
    grid = grids.get(start["map"])
    if grid is not None and not free(grid, tuple(start["at"])):
        sx, sy = start["at"]
        out.append(f"start: {sx},{sy} on {start['map']} is not a cell to stand on")
    return out


def _free(grid: dict, cell: tuple[int, int]) -> bool:
    """A cell of `grid` the party can stand on (on the map, not blocking)."""
    e = grid["cells"].get(cell)
    return e is not None and not e["blocks"]


def _world_roads(data: dict, grids: dict[str, dict], hooks: dict) -> list[str]:
    """world_lint()'s road checks: two ends on two known maps, zones and `arrive` cells to stand on, no overlaps.

    No end's zone may overlap an entry or another road end on its map; a long risky road needs a table (its own or
    both ends' maps').
    """
    out: list[str] = []
    entries = {m["id"]: m.get("entries", []) for m in data["maps"]}
    taken: list[tuple[str, str, list[int]]] = []  # (map id, road id, zone) of the road ends checked so far
    for r in data.get("roads", []):
        label = f"roads: {r['id']}"
        ends = r["ends"]
        for k, end in enumerate(ends, 1):
            out += _road_end_errors(label, k, end, entries, grids)
            mid = end["map"]
            out += [
                f"{label}: end {k} overlaps road {rid} on {mid}"
                for m, rid, zone in taken
                if m == mid and _overlap(zone, end["zone"])
            ]
        if ends[0]["map"] == ends[1]["map"]:
            out.append(f"{label}: both ends are on {ends[0]['map']}")
        taken += [(end["map"], r["id"], end["zone"]) for end in ends]
        out += _road_table_errors(r, label, grids, hooks)
    return out


def _road_end_errors(label: str, k: int, end: dict, entries: dict, grids: dict[str, dict]) -> list[str]:
    """_world_roads(): end `k` on a known map, its zone on it (a cell to stand on, no entry), its `arrive`."""
    mid = end["map"]
    if mid not in entries:
        return [f"{label}: end {k} is on unknown map {mid!r}"]
    out = [
        f"{label}: end {k} overlaps entry {e['id']} on {mid}" for e in entries[mid] if _overlap(e["zone"], end["zone"])
    ]
    grid = grids.get(mid)
    if grid is None:
        return out
    x1, y1, x2, y2 = end["zone"]
    if max(x1, x2) >= grid["w"] or max(y1, y2) >= grid["h"]:
        out.append(f"{label}: end {k} zone {x1},{y1},{x2},{y2} is outside {mid}")
    elif not any(_free(grid, c) for c in _rect_cells(end["zone"])):
        out.append(f"{label}: end {k} zone has no cell to stand on")
    if not _free(grid, tuple(end["arrive"])):
        ax, ay = end["arrive"]
        out.append(f"{label}: end {k} arrives at {ax},{ay} on {mid}, not a cell to stand on")
    return out


def _road_table_errors(r: dict, label: str, grids: dict[str, dict], hooks: dict) -> list[str]:
    """_world_roads(): a long risky road needs a table (its own, else each end map's); its own table linted."""
    grid = next((grids[e["map"]] for e in r["ends"] if e["map"] in grids), None)
    if r.get("encounters"):
        if grid is None:
            return []
        out: list[str] = []
        for e in r["encounters"]:
            out += _encounter_errors(e["scenario"], grid, f"{label}: encounters", hooks)
        return out
    long_risky = not RS.short_turn(r.get("turn", 0)) and r.get("risk", 0) > 0
    if long_risky and not all((grids.get(e["map"]) or {}).get("encounters") for e in r["ends"]):
        return [f"{label}: a long road with risk and no encounter table (its own or both ends' maps')"]
    return []


def _world_groups(wmaps: list[dict], grids: dict[str, dict], hooks: dict) -> tuple[list[str], list[str]]:
    """world_lint()'s checks of each map's roaming groups: (errors, warnings).

    Errors: a scenario as an encounter table's (found, linted, a slot, a `party_zone` six fit in); a `home` outside
    its map or with no cell to stand on; an `at` outside the home or not to stand on; more tokens than the home's cells
    to stand on. Warnings: a home over an entry's zone (a token could wait at the door).
    """
    errors: list[str] = []
    warnings: list[str] = []
    for m in wmaps:
        grid = grids.get(m["id"])
        for g in m.get("groups", []):
            label = f"maps: {m['id']}: group {g['id']}"
            entries = m.get("entries", [])
            warnings += [f"{label}: home overlaps entry {e['id']}" for e in entries if _overlap(e["zone"], g["home"])]
            if grid is not None:
                errors += _encounter_errors(g["scenario"], grid, label, hooks)
                errors += _group_home_errors(g, grid, label)
    return errors, warnings


def _group_home_errors(g: dict, grid: dict, label: str) -> list[str]:
    """_world_groups(): the home on the map with cells to stand on, as many as the tokens; `at` in it, to stand on."""
    x1, y1, x2, y2 = g["home"]
    if max(x1, x2) >= grid["w"] or max(y1, y2) >= grid["h"]:
        return [f"{label}: home {x1},{y1},{x2},{y2} is outside the map"]
    cells = [c for c in _rect_cells(g["home"]) if _free(grid, c)]
    if not cells:
        return [f"{label}: home has no cell to stand on"]
    out = []
    if g.get("at") is not None:
        ax, ay = g["at"]
        if (ax, ay) not in set(_rect_cells(g["home"])):
            out.append(f"{label}: at {ax},{ay} is outside its home")
        elif not _free(grid, (ax, ay)):
            out.append(f"{label}: at {ax},{ay} is not a cell to stand on")
    if g.get("count", 1) > len(cells):
        out.append(f"{label}: {g.get('count', 1)} tokens and only {len(cells)} cells to stand on in its home")
    return out


def _world_npcs(data: dict, hooks: dict) -> list[str]:
    """world_lint()'s NPC checks: sheet or creature, home, dialogue, shop; two NPCs never on one preset."""
    out: list[str] = []
    places = {p["id"]: p for p in data.get("places", [])}
    taken: dict[tuple[str, str], str] = {}
    for npc in data.get("npcs", []):
        label = f"npcs: {npc['id']}"
        out += _entrant_errors(npc, label, hooks, [])
        home = npc["home"]
        place = places.get(home["place"])
        if place is None:
            out.append(f"{label}: home: unknown place {home['place']!r}")
        else:
            out += _npc_home_errors(npc, place, hooks)
            if home.get("preset"):
                key = (home["place"], home["preset"])
                if key in taken:
                    out.append(f"{label}: home: {taken[key]} stands in for preset {home['preset']!r} already")
                taken.setdefault(key, npc["id"])
        out += DL.lint(npc, hooks["objects"], set(places), {a["id"] for a in data.get("arcs", [])})
        shop = npc.get("shop") or {}
        out += [
            f"{label}: shop: unknown object {s['object']!r}"
            for s in shop.get("stock") or []
            if s["object"].lower() not in hooks["objects"]
        ]
    return out


def read_campaign_file(path: str | Path, hooks: dict) -> tuple[dict | None, list[str]]:
    """world_lint()'s default campaign hook: (the campaign file's record, campaign_lint() errors with `hooks`)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None, [f"can't read the campaign ({e})"]
    errors = campaign_errors(
        data,
        path,
        sheet_for=hooks["sheet_for"],
        creatures=list(hooks["creatures"].values()),
        scenarios=hooks["scenarios"],
        scenario_for=hooks["scenario_for"],
        sheet_bases=hooks["bases"],
        sheet_root=hooks["search"],
    )
    return data, errors


def _world_arcs(data: dict, hooks: dict) -> tuple[list[str], list[str], set[str]]:
    """world_lint()'s arc checks: (errors, warnings, the flags the arcs set, by their full names).

    Errors: a campaign not found or failing its lint, a step with no place, a `places` key that is no step, a place
    the world hasn't, a `start` entering a place the world hasn't, an arc called `world` (the prefix of world flags).
    Warnings: two arcs with steps at one place.
    """
    errors: list[str] = []
    places = {p["id"] for p in data.get("places", [])}
    hosts: dict[str, list[str]] = {}
    flags: set[str] = set()
    for a in data.get("arcs", []):
        label = f"arcs: {a['id']}"
        if a["id"] == "world":
            errors.append(f"{label}: 'world' names the world's flags: pick another id")
        start = a.get("start")
        if isinstance(start, dict) and start.get("enter") and start["enter"] not in places:
            errors.append(f"{label}: start: unknown place {start['enter']!r}")
        for sid, pid in a["places"].items():
            if pid not in places:
                errors.append(f"{label}: step {sid!r}: unknown place {pid!r}")
            elif a["id"] not in hosts.setdefault(pid, []):
                hosts[pid].append(a["id"])
        try:
            found = R.find_scenario(a["campaign"], hooks["campaigns"], hooks["folder"])
        except SystemExit as e:
            errors.append(f"{label}: {e}")
            continue
        if found is None:
            errors.append(f"{label}: no campaign {a['campaign']!r}")
            continue
        rec, errs = hooks["campaign_for"](found)
        if errs or not isinstance(rec, dict):
            errors.append(f"{label}: {a['campaign']}: {errs[0] if errs else 'not a campaign'}")
            continue
        steps = [st["id"] for st in rec["steps"]]
        errors += [f"{label}: step {sid!r} has no place" for sid in steps if sid not in a["places"]]
        errors += [f"{label}: places: {k!r} is no step of {rec['name']}" for k in a["places"] if k not in steps]
        for st in rec["steps"]:
            flags |= {_arc_flag(a["id"], r["flag"]) for r in st.get("sets", [])}
    warnings = [f"arcs: {pid} hosts steps of {' and '.join(ids)}" for pid, ids in hosts.items() if len(ids) > 1]
    return errors, warnings, flags


def _arc_flag(aid: str, name: str) -> str:
    """A flag an arc's `sets` names, as the chronicle stores it (arcs.full_name(), without the import)."""
    if "." not in name:
        return f"{aid}.{name}"
    prefix, rest = name.split(".", 1)
    return rest if prefix == "world" else name


def _npc_home_errors(npc: dict, place: dict, hooks: dict) -> list[str]:
    """_world_npcs(): the preset an NPC stands in for is in its place's scenario, or its own cell is one to stand on."""
    label, home = f"npcs: {npc['id']}: home", npc["home"]
    found = R.find_scenario(place["scenario"], hooks["scenarios"], hooks["folder"])
    if found is None:
        return []
    sc, errs = hooks["scenario_for"](found)
    if errs or sc is None:
        return []
    if home.get("preset"):
        ids = {f.get("id") for f in sc.get("fighters", [])}
        return [] if home["preset"] in ids else [f"{label}: no preset {home['preset']!r} in {place['id']}'s scenario"]
    try:
        grid = R.load_map(R.load_scenario(found)["map_path"])
    except SystemExit, OSError, ValueError:
        return []
    x, y = home["at"][:2]
    return [] if _free(grid, (x, y)) else [f"{label}: {x},{y} is not a cell to stand on in {place['id']}"]


def _rect_cells(zone: list[int]) -> list[tuple[int, int]]:
    """Every cell of a zone `[x1, y1, x2, y2]` (corners in any order)."""
    x1, y1, x2, y2 = zone
    return [(x, y) for x in range(min(x1, x2), max(x1, x2) + 1) for y in range(min(y1, y2), max(y1, y2) + 1)]


def _world_warnings(wmaps: list[dict], start: str, grids: dict[str, dict]) -> list[str]:
    """world_lint()'s warnings: a map other than the start with no exit cell, entry zones that overlap."""
    out = []
    for m in wmaps:
        grid = grids.get(m["id"])
        if m["id"] != start and grid is not None and not any("exit" in e["tags"] for e in grid["cells"].values()):
            out.append(f"maps: {m['id']}: no exit cell, the party can't leave it")
        entries = m.get("entries", [])
        for i, a in enumerate(entries):
            out += [
                f"maps: {m['id']}: entries {a['id']} and {b['id']} overlap"
                for b in entries[i + 1 :]
                if _overlap(a["zone"], b["zone"])
            ]
    return out


PARTY_MAX = 6  # the most fighters a party can have: an encounter's party_zone needs this many free cells


def encounter_lint(grid: dict, label: str, turn: int, hooks: dict) -> tuple[list[str], list[str]]:
    """world_lint()'s checks of an overworld map's risk, areas and encounter tables (`label` prefixes each message).

    Errors: an area glyph with no legend entry, a cell with risk whose table is empty (the first such cell), an entry
    whose scenario doesn't resolve, has lint errors, has no slot or no `party_zone`, or a `party_zone` with fewer than
    PARTY_MAX free standable cells. Warnings: an area painted on no cell; on a short-turn map, a table with risk on its
    cells and no entry for the night.
    """
    errors: list[str] = []
    warnings: list[str] = []
    areas = grid.get("areas") or {}
    legend = areas.get("legend") or {}
    painted = {ch for row in areas.get("rows") or [] for ch in row} - {RS.EMPTY}
    errors += [f"{label}: areas: {ch!r} has no legend entry" for ch in sorted(painted - set(legend))]
    warnings += [f"{label}: area {a['name']!r} is painted on no cell" for ch, a in legend.items() if ch not in painted]
    risky: dict[str | None, bool] = {}  # table (area glyph, None: the default) -> some cell of it has risk
    for y in range(grid["h"]):
        for x in range(grid["w"]):
            if not RS.cell_risk(grid, (x, y)):
                continue
            area = RS.area_at(grid, (x, y))
            risky[area["glyph"] if area else None] = True
            if not RS.table_at(grid, (x, y))[1] and not any("risk but no encounter table" in e for e in errors):
                errors.append(f"{label}: cell {x},{y}: risk but no encounter table")
    tables = [(None, "the default table", grid.get("encounters") or [])]
    tables += [(ch, a["name"], a.get("encounters") or []) for ch, a in legend.items()]
    seen: set[str] = set()
    for ch, name, table in tables:
        for e in table:
            if e["scenario"] not in seen:
                seen.add(e["scenario"])
                errors += _encounter_errors(e["scenario"], grid, f"{label}: encounters", hooks)
        if RS.short_turn(turn) and risky.get(ch) and table and not RS.entries_for(table, RS.NIGHT):
            warnings.append(f"{label}: {name}: no encounter for the night")
    return errors, warnings


def _encounter_errors(raw: str, grid: dict, label: str, hooks: dict) -> list[str]:
    """encounter_lint(): one entry's scenario found, linted, with a slot and a party_zone a party fits in."""
    base = Path(grid["path"]).parent if grid.get("path") else None
    found = RS.find_scenario(raw, hooks["scenarios"], base)
    if found is None:
        return [f"{label}: no scenario {raw!r}"]
    sc, errs = hooks["scenario_for"](found)
    shape = (
        (bool(errs) or sc is None, f"{label}: {raw}: {errs[0] if errs else 'not a scenario'}"),
        (not (sc or {}).get("slots"), f"{label}: {raw} has no slot (its first slot's side is the party's)"),
        (not (sc or {}).get("party_zone"), f"{label}: {raw} has no party_zone (where an encounter places the party)"),
    )
    if why := next((msg for bad, msg in shape if bad), None):
        return [why]
    try:
        loaded = R.load_scenario(found)
        free = RS.camp_cells(loaded, R.load_map(loaded["map_path"]))
    except SystemExit as e:
        return [f"{label}: {raw}: {e}"]
    if len(free) < PARTY_MAX:
        return [f"{label}: {raw}: party_zone has {len(free)} free cells, a party can be six"]
    return []


def _overlap(a: list[int], b: list[int]) -> bool:
    """Two zones share a cell."""
    ax1, ax2, ay1, ay2 = min(a[0], a[2]), max(a[0], a[2]), min(a[1], a[3]), max(a[1], a[3])
    bx1, bx2, by1, by2 = min(b[0], b[2]), max(b[0], b[2]), min(b[1], b[3]), max(b[1], b[3])
    return ax1 <= bx2 and bx1 <= ax2 and ay1 <= by2 and by1 <= ay2


def numbered(names: Iterable[str]) -> list[str]:
    """`names` with the second and later copies of a name numbered ("Wolf", "Wolf 2", "Wolf 3")."""
    out: list[str] = []
    for name in names:
        n, label = 1, name
        while label in out:
            n += 1
            label = f"{name} {n}"
        out.append(label)
    return out


def _entrant_errors(p: dict, label: str, hooks: dict, names: list[str]) -> list[str]:
    """tournament_errors(): a participant's or member's sheet or creature (its name added to `names` when found)."""
    if p.get("creature"):
        tpl = hooks["creatures"].get(p["creature"])
        if tpl is None:
            return [f"{label}: unknown creature {p['creature']!r}"]
        names.append(str(tpl.get("name", p["creature"])))
        return []
    found, sheet = _found(p["sheet"], hooks["folder"], hooks["bases"], hooks["sheet_for"], hooks["search"])
    if found is None:
        return [f"{label}: sheet {p['sheet']!r} not found"]
    if isinstance(sheet, str):
        return [f"{label}: {p['sheet']!r}: {sheet}"]
    if isinstance(sheet, dict) and sheet.get("name"):
        names.append(str(sheet["name"]))
    return []


def scenario_file_problems(path: str | Path, team_size: int = 1, kind: str = S.DUEL, sides: int = 2) -> list[str]:
    """scenario_tournament_problems() of a scenario file (its own message when it can't be read)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"can't read the scenario ({e})"]
    return scenario_tournament_problems(data, path, team_size=team_size, kind=kind, sides=sides)


def lint(
    a: dict,
    siblings: Iterable[dict] = (),
    common: Iterable[dict] = (),
    scope: str = "common",
    kind: str = "humanoid",
    *,
    known_tags: Iterable[str] | None = None,
    features: Iterable[str] | None = None,
) -> tuple[list[str], list[str]]:
    """(errors, warnings) for action `a`.

    Errors break the engine or the data tests (tests/test_data.py) and block a save; warnings are the character
    builder's guidelines (shipped data breaks some on purpose) and scope checks. `siblings` are the other actions
    sharing the id space (every common action, or the owner's own); `common` is the common pool, which a sheet or
    creature action with the same id silently replaces; `scope` is common, creature or sheet, and `kind` the creature
    type of a creature template. `known_tags` (the tags the fighters and creatures carry) turns a required tag nobody
    has into a warning: probably a typo. The same for `self_near` / `target_near` tags no map has (`features`, default:
    the shipped maps' legends).
    """
    Q.forget(a)  # the editor edits an action in place and lints it again
    errors = engine_errors(a)
    _scope_errors(a, siblings, scope, kind, errors)
    warnings = _unrolled_warnings(a)
    req = a.get("requires") if isinstance(a.get("requires"), dict) else {}
    warnings += _unknown_tag_warnings(req, errors, known_tags, features)
    warnings += narration_warnings(a)
    warnings += healing_warnings(a)
    warnings += finisher_warnings(a)
    warnings += light_warnings(a)
    shadowed = next((c for c in common if c.get("id") == a.get("id")), None)
    if scope != "common" and shadowed is not None:
        usable = kind in shadowed.get("requires", {}).get("self_type", R.CREATURE_TYPES)
        if scope == "creature" and usable:
            errors.append(f"replaces the common action {a['id']!r}, which a {kind} already has: pick another id")
        else:
            warnings.append(f"replaces the common action {a['id']!r} for this character")
    if b := builder():
        warnings += _builder_warnings(b, a, errors)
    return errors, warnings


def finisher_warnings(x: dict) -> list[str]:
    """A warning per id in `x`'s `finishers` (an action, a sheet, a creature) that no common finisher has."""
    return [
        f"finishers: no common finisher {i!r}: the narrator leaves it out"
        for i in R.missing_finishers(x.get("finishers"))
    ]


def healing_warnings(a: dict) -> list[str]:
    """lint()'s warning for a `heal` with no limit: no `charges`, no consumable (`use_held`), not only for the downed.

    A `mend` is limited already (once per person between two sleeps: the status key `mended`).
    """
    if not any(s.get("step") == "heal" for _, s in Q.all_steps(a)) or a.get("charges"):
        return []
    if any(s.get("step") == "use_held" for _, s in Q.all_steps(a)):
        return []
    if "down" in ((a.get("requires") or {}).get("target_has") or []):
        return []
    return [f"{a.get('id')}: heals without limit: give it charges"]


def light_warnings(a: dict) -> list[str]:
    """lint()'s warning for a `light` on an action whose own steps give no `burning` (lighting-config).

    It lights nothing unless the action is fiery through a held object (a bottle that inflicts burning): a warning,
    not an error.
    """
    if not isinstance(a.get("light"), dict) or M.names_fire(a):
        return []
    return [f"{a.get('id')}: light lights nothing: its steps give no burning (only a held object's fire would)"]


NARRATION_MAX = 100  # characters of the narrator's text in parentheses after an action's name before lint() warns


def narration_warnings(a: dict) -> list[str]:
    """lint()'s warnings for the narrator's texts: `narration` (else `description`) over NARRATION_MAX characters,
    and `narration_hit` or `narration_crit` over it or with a digit.

    The narrator line shows the first in parentheses after the action's name and the others after how hard it landed;
    a long one swamps the line. Guidelines: never an error.
    """  # noqa: D205  the summary is one sentence over two lines
    field = "narration" if a.get("narration") else "description"
    text = a.get(field)
    out = []
    if isinstance(text, str) and len(text) > NARRATION_MAX:
        out.append(
            f"{a.get('id')}: the narrator's text ({field}) is {len(text)} characters; keep it to {NARRATION_MAX} or "
            "add a shorter narration"
        )
    for field in ("narration_hit", "narration_crit"):
        text = a.get(field)
        if isinstance(text, str) and len(text) > NARRATION_MAX:
            out.append(f"{a.get('id')}: {field} is {len(text)} characters; keep it to {NARRATION_MAX}")
        if isinstance(text, str) and re.search(r"\d", text):
            out.append(f"{a.get('id')}: {field} has a digit (the narrator's words have no numbers)")
    return out


def _scope_errors(a: dict, siblings: Iterable[dict], scope: str, kind: str, errors: list[str]) -> None:
    """lint()'s id and scope errors, added to `errors`.

    lint()'s id and scope errors (a duplicate id, a common action closed to humanoids, a creature's action with no
    description or closed to its own type), added to `errors`.
    """
    if any(s.get("id") == a.get("id") for s in siblings):
        errors.append(f"duplicate id {a.get('id')!r}")
    self_type = a.get("requires", {}).get("self_type") if isinstance(a.get("requires"), dict) else None
    if scope == "common" and self_type and "humanoid" not in self_type:
        errors.append("a common action must be open to humanoids (requires.self_type)")
    if scope == "common" and a.get("trigger") == "death":
        errors.append(f"{a.get('id')}: a death action can't be common (everyone would have it): give it to a creature")
    if scope == "creature":
        if not isinstance(a.get("description"), str) or not a["description"].strip():
            errors.append("a creature's action needs a description")
        if self_type and kind not in self_type:
            errors.append(f"requires.self_type excludes this creature's own type ({kind})")


def _unrolled_warnings(a: dict) -> list[str]:
    """lint()'s warnings for a tier or a crit where nothing is rolled, and a hold's condition margin.

    Without a roll (or against clinchers, which has no margin) a `min_margin` has no effect and `on_crit` never
    fires; a hold's conditions are applied with no roll at all.
    """
    warnings = []
    if not Q.rolls(a) or Q.vs_clinchers(a):
        for name, s in Q.all_steps(a):
            if name in Q.HIT_LISTS and s.get("min_margin"):
                warnings.append(
                    f"{name}: {s['step']} min_margin has no effect there (nothing is rolled), the step always applies"
                )
        if a.get("on_crit"):
            warnings.append("on_crit: nothing is rolled, so it never fires")
    sub = Q.submission(a) or {}
    if any(isinstance(e, dict) and e.get("min_margin") for e in (sub.get("hold") or {}).get("conditions") or []):
        warnings.append("submission.hold.conditions: min_margin has no effect there (nothing is rolled)")
    return warnings


def _unknown_tag_warnings(
    req: dict, errors: list[str], known_tags: Iterable[str] | None, features: Iterable[str] | None
) -> list[str]:
    """lint()'s warnings for a required tag no fighter or creature has and a feature tag no map has.

    (only without errors).
    """
    warnings = []
    if known_tags is not None and not errors:
        asked = [t for who in ("self", "target") for k in ("tags", "tags_not") for t in req.get(f"{who}_{k}", [])]
        asked += [t for who in ("self", "target") for g in R.tag_groups(req.get(f"{who}_tags_any", [])) for t in g]
        if unknown := sorted(set(asked) - set(known_tags)):
            warnings.append(f"no fighter or creature is tagged {', '.join(unknown)}")
    if not errors:
        have = feature_tags() if features is None else set(features)
        asked = [t for k in ("self_near", "target_near") for t in (req.get(k) or [])]
        if unknown := sorted(set(asked) - have):
            warnings.append(f"no map has a feature tagged {', '.join(unknown)}")
    return warnings


def _builder_warnings(b: ModuleType, a: dict, errors: list[str]) -> list[str]:
    """lint()'s character builder checks of `a` (builder `b`), its own prefix dropped.

    The ones `errors` already says left out.
    """
    errs, warns = [], []
    try:
        b.check_action({k: v for k, v in a.items() if k != "source"}, errs, warns)
    except Exception as ex:  # noqa: BLE001  malformed shapes the engine check already reported
        errs.append(f"(builder check crashed: {ex})")
    prefix = re.compile(r"^action '[^']*': ")
    return [prefix.sub("", m) for m in errs + warns if prefix.sub("", m) not in " ".join(errors)]


TIERS = {"frail": 24, "average": 30, "fit": 33, "trained": 36, "elite": 40}  # the builder's stat budgets
STYLES = R.STYLES  # the vocabulary's (fights.engine.vocab)
MAX_OWN_ACTIONS = 5
BUILDER_STAT_MIN, BUILDER_STAT_MAX = 1, 10  # the builder's stat range (the engine allows more)
INITIATIVE_SLACK = 2  # the builder allows an initiative this far from the formula, either way


def derived(stats: dict) -> dict:
    """What the character builder derives from the stats: HP, stamina, the initiative formula and the speed."""
    end = stats.get("END", 0) if isinstance(stats.get("END"), int) else 0
    agi = stats.get("AGI", 0) if isinstance(stats.get("AGI"), int) else 0
    wit = stats.get("WIT", 0) if isinstance(stats.get("WIT"), int) else 0
    return {"hp": 18 + 2 * end, "stamina": 10 + end, "initiative": (2 * agi + wit) // 3, "speed": 2 + agi // 3}


def stats_errors(stats: object) -> list[str]:
    """The exact-stats check alone (schema.stats_errors())."""
    return S.stats_errors(stats)


LEFTOVER = "current_status is left over from before fight states: only resuming an old fight reads it"


def lint_sheet(c: dict, other_names: Collection[object] = ()) -> tuple[list[str], list[str]]:
    """(errors, warnings) for a fighter sheet.

    Errors: schema.Sheet (what R.load and tests/test_data.py reject, the actions' content aside: the editor lints each
    action). Warnings: the character builder's guidelines (tier budget, stats 1-10, reasons, initiative, HP from END,
    own actions) and a name another sheet already uses (a fight refuses two fighters with the same name).
    """
    e, w = S.sheet_errors(c), []
    if e:
        return e, w
    w += fixed_warnings(c) + finisher_warnings(c)
    stats, start = c["stats"], c["starting_status"]
    e += pack_errors(c) + icon_errors(c) + portrait_errors(c)
    if c.get("name") in other_names:
        w.append(f"another sheet is also called {c['name']!r}: they can't be in the same fight")
    if "current_status" in c:
        w.append(LEFTOVER)
    if c.get("tier") not in TIERS:
        w.append(f"tier should be one of {', '.join(TIERS)}")
    elif sum(stats.values()) != TIERS[c["tier"]]:
        w.append(f"stats sum {sum(stats.values())}, the {c['tier']} budget is {TIERS[c['tier']]}")
    if c.get("style") not in STYLES:
        w.append(f"style should be one of {', '.join(STYLES)}")
    if any(not BUILDER_STAT_MIN <= v <= BUILDER_STAT_MAX for v in stats.values()):
        w.append("the builder keeps stats within 1-10")
    reasons = c.get("reasons") if isinstance(c.get("reasons"), dict) else {}
    if missing := [k for k in R.STATS if not reasons.get(k)]:
        w.append(f"no reason given for {', '.join(missing)}")
    w += _derived_warnings(c, stats, start)
    n = len(c.get("actions", []))
    if n > MAX_OWN_ACTIONS:
        w.append(f"{n} own actions; the builder keeps it to {MAX_OWN_ACTIONS} or fewer")
    if not n and not R.fixed(c):
        w.append("no own actions: only the common pool")
    return e, w


def pack_errors(c: dict) -> list[str]:
    """A starting pack and worn gear the rules would refuse.

    A bulky item, more than 2 x STR + 2 (the pack and what is worn), a pack on a non-humanoid, and worn_errors().
    """
    pack = c["starting_status"].get("pack") or []
    worn = c["starting_status"].get("worn") or []
    if not pack and not worn:
        return []
    e = [f"starting pack: {o['name']} is too bulky to carry" for o in pack if R.BULKY in o.get("tags", [])]
    load, cap = sum(R.weight(o) for o in (*pack, *worn)), R.capacity(c)
    if load > cap:
        e.append(f"starting {'pack' if pack else 'worn'}: load {load} of {cap} (2 x STR + 2)")
    if R.creature_type(c) != "humanoid":
        e.append(f"starting {'pack' if pack else 'worn'}: only humanoids carry one")
    return e + worn_errors(worn)


def worn_errors(worn: list) -> list[str]:
    """A starting `worn` the rules would refuse: not equipment, two pieces in a slot, three accessories."""
    e = [f"starting worn: {o['name']} isn't equipment" for o in worn if not R.wear_of(o)]
    for slot in R.SLOTS:
        on = [o["name"] for o in worn if R.wear_of(o).get("slot") == slot]
        if len(on) > R.SLOT_PIECES.get(slot, 1):
            what = f"{len(on)} accessories" if slot == "accessory" else f"two pieces for the {slot}"
            e.append(f"starting worn: {what} ({', '.join(on)})")
    return e


def _derived_warnings(c: dict, stats: dict, start: dict) -> list[str]:
    """lint_sheet()'s warnings for HP, stamina and initiative away from what the builder derives from the stats."""
    w = []
    d = derived(stats)
    if start["max_hp"] != d["hp"] or start["max_stamina"] != d["stamina"]:
        w.append(
            f"HP/stamina {start['max_hp']}/{start['max_stamina']}, the builder gives {d['hp']}/{d['stamina']} from END"
        )
    adj = R.initiative_of(c) - d["initiative"]
    if not -INITIATIVE_SLACK <= adj <= INITIATIVE_SLACK:
        w.append(
            f"initiative {R.initiative_of(c)} is {adj:+d} from the formula ({d['initiative']}); the builder "
            "allows -2..+2"
        )
    elif adj and not c.get("initiative_reason"):
        w.append("initiative differs from the formula without an initiative_reason")
    return w


def icon_errors(c: Mapping) -> list[str]:
    """A sheet's or template's `icon` the setting's chain has no valid file for (icons.error()), naming it."""
    name = c.get("icon")
    if not name:
        return []
    why = I.error(name)
    return [f"icon {name!r}: {why}"] if why else []


def portrait_errors(c: Mapping) -> list[str]:
    """A sheet's `portrait` the setting's chain has no valid file for (portraits.error()), naming it."""
    name = c.get("portrait")
    if not name:
        return []
    why = PT.error(name)
    return [f"portrait {name!r}: {why}"] if why else []


def fixed_warnings(c: dict) -> list[str]:
    """A fixture's speed means nothing."""
    return ["speed is ignored: a fixed creature never moves"] if R.fixed(c) and c.get("speed") else []


def lint_creature(
    t: dict, other_ids: Collection[object] = (), others: Mapping[str, dict] | None = None
) -> tuple[list[str], list[str]]:
    """(errors, warnings) for a creature template.

    R.check_creature (schema.CreatureTemplate, what loading the folder rejects; the actions' content aside), an id
    another creature has, and missing prose. With `others` (the setting's other templates by id), its `split`
    (creature-split): an `into` that is no template, and a chain of splits that comes back to one already in it.
    """
    e, w = [], []
    actions = t.get("actions", [])  # only their ids: the editor lints each action on its own
    ids = [{"id": a.get("id")} if isinstance(a, dict) else a for a in actions] if isinstance(actions, list) else actions
    if err := R.check_creature(dict(t, actions=ids)):
        e.append(err)
    if t.get("id") in other_ids:
        e.append(f"another creature already has the id {t['id']!r}")
    if not e:
        e += icon_errors(t)
        w += fixed_warnings(t) + finisher_warnings(t)
        if not t.get("description"):
            w.append("no description")
        if any(not BUILDER_STAT_MIN <= v <= BUILDER_STAT_MAX for v in t["stats"].values()):
            w.append("stats outside 1-10")
        if others is not None and t.get("split"):
            e += split_errors(t, others)
    return e, w


def split_errors(t: dict, others: Mapping[str, dict]) -> list[str]:
    """lint_creature()'s split checks (creature-split) on `t`, among the setting's `others` (templates by id).

    Each piece names a template; the pieces pack into `t`'s footprint as a split places them (SP.fits()); and no chain
    of splits from `t` comes back to a template already in it.
    """
    pool = {**others, t["id"]: t}
    ids = SP.pieces(t["split"], pool.get)
    if unknown := [cid for cid in dict.fromkeys(ids) if cid not in pool]:
        return [f"split.into: {cid!r} is no creature template" for cid in unknown]
    out = []
    if not SP.fits(R.size(t), [R.foot(pool[cid]) for cid in ids]):
        out.append(f"split: the pieces don't fit in its footprint ({R.size(t)}, {R.foot(t)} x {R.foot(t)})")
    if loop := split_loop([t["id"]], pool):
        out.append(f"split chain loops: {' -> '.join(loop)}")
    return out


def split_loop(chain: list[str], pool: Mapping[str, dict]) -> list[str] | None:
    """A chain of splits from `chain`'s last template that comes back to one already in `chain`, or None."""
    sp = (pool.get(chain[-1]) or {}).get("split")
    for p in sp.get("into") or () if isinstance(sp, dict) else ():
        cid = p.get("creature") if isinstance(p, dict) else None
        if cid in chain:
            return [*chain, cid]
        if cid in pool and (found := split_loop([*chain, cid], pool)):
            return found
    return None


# the tags the engine reads
OBJECT_TAGS = (
    "light",
    "heavy",
    "swingable",
    "throwable",
    "breakable",
    "sharp",
    "ranged",
    "consumable",
    "bulky",
    "equipment",
    "stackable",
    "container",
    "money",
)


def lint_object(o: object, other_names: Iterable[object] = ()) -> tuple[list[str], list[str]]:
    """(errors, warnings) for a common object template (<setting>/common/objects/).

    Errors: what loading the folder rejects (schema.check_object(template=True)) and a name another object has, in any
    case. Warnings (only without errors): a tag the engine doesn't know, damage on an object that is neither swung nor
    thrown, a range_mod on one that isn't ranged.
    """
    e, w = [], []
    if err := S.check_object(o, template=True):
        e.append(err)
    name = o.get("name") if isinstance(o, dict) else None
    if isinstance(name, str) and name.lower() in {str(n).lower() for n in other_names}:
        e.append(f"two objects are named {name!r}")
    if e:
        return e, w
    tags = o.get("tags") or []
    if bad := [t for t in tags if t not in OBJECT_TAGS]:
        w.append(
            f"unknown tag{'s' if len(bad) > 1 else ''} {', '.join(bad)}: the engine reads {', '.join(OBJECT_TAGS)}"
        )
    if o.get("damage") and not {"swingable", "throwable", "ranged"} & set(tags):
        w.append("damage on an object that is neither swingable nor throwable (nor ranged): nothing uses it")
    if o.get("range_mod") and "ranged" not in tags:
        w.append("range_mod on an object that isn't ranged: only ranged objects use it")
    return e, w


def lint_tileset(data: object, others: Iterable[object] = ()) -> tuple[list[str], list[str]]:
    """(errors, warnings) for a tileset record (<setting>/tiles/*.json; notes, `_`-prefixed keys, aside).

    Errors: every message schema.Tileset gives (what tilesets.load_tileset() refuses). Warnings (only without errors): a
    tile one of `others` (the other tilesets) has and this one lacks, and a default rule an earlier rule always catches
    first (its tags a subset, its blocks unset or the same).
    """
    if not isinstance(data, dict):
        return ["a tileset must be a JSON object"], []
    errors = S.errors(S.Tileset, {k: v for k, v in data.items() if not (isinstance(k, str) and k.startswith("_"))})
    if errors:
        return errors, []
    warnings = []
    name = data["name"]
    seen = set()
    for other in others:
        tiles = other.get("tiles") if isinstance(other, dict) else None
        for t in tiles if isinstance(tiles, dict) else ():
            if t not in data["tiles"] and t not in seen:
                seen.add(t)
                warnings.append(f"tile {t!r} isn't in {name}: drawn as its default there")
    rules = data["defaults"]
    for j, b in enumerate(rules):
        for i, a in enumerate(rules[:j]):
            if set(a.get("tags") or ()) <= set(b.get("tags") or ()) and a.get("blocks") in (None, b.get("blocks")):
                warnings.append(
                    f"default rule {j + 1} ({', '.join(b.get('tags') or ()) or 'any'} -> {b['tile']}) "
                    f"can never match: rule {i + 1} catches every entry it would"
                )
                break
    return errors, warnings


def builder_score(a: dict) -> float | None:
    """The builder's heuristic: (average damage + 1.5 x on_hit conditions + to_hit) x hits / cost.

    Common strikes are 1.3-3.5, the builder warns above 4.5. An action of several hits counts each of them.
    """
    if not Q.damage_dice(a) or a.get("target", "opponent") != "opponent" or not dice_ok(Q.damage_dice(a)):
        return None
    n, s = Q.damage_dice(a).lower().split("d")
    avg = int(n or 1) * (int(s) + 1) / 2
    return (avg + 1.5 * len(Q.conditions(a, "on_hit")) + Q.to_hit(a)) * Q.hits(a) / max(1, a.get("cost", 0))


# --------------------------------------------------------------------------- matchups


def baseline(level: int = 5, name: str = "Baseline", kind: str = "humanoid", fid: str | None = None) -> dict:
    """A sheet with every stat at `level` (HP and stamina like the character builder).

    Its id is `fid`, else the slug of its name (R.file_slug(): `baseline`).
    """
    tpl = {"id": "baseline", "name": name, "creature_type": kind, "stats": dict.fromkeys(R.STATS, level)}
    c = R.creature_sheet(tpl, name)
    c["_id"] = fid or R.file_slug(name)
    return c


def fighter(sheet: dict, name: str | None = None, fid: str | None = None) -> dict:
    """A clean copy of a sheet for simulations.

    Fresh status, no prose, no own actions; its tags kept (actions may ask for them). Its id is `fid`, else the slug
    of its name (R.file_slug(): "Attacker" is `attacker`).
    """
    c = {
        "_id": fid or R.file_slug(name or sheet["name"]),
        "name": name or sheet["name"],
        "creature_type": R.creature_type(sheet),
        "willing_to_yield": sheet.get("willing_to_yield", True),
        "stats": dict(sheet["stats"]),
        "actions": [],
        "starting_status": copy.deepcopy(sheet["starting_status"]),
    }
    c["starting_status"].pop("position", None)
    if sheet.get("speed"):
        c["speed"] = sheet["speed"]
    if sheet.get("tags"):
        c["tags"] = list(sheet["tags"])
    return c


def give(c: dict, cond: str, by: dict | None = None) -> None:
    """Put `c` in condition `cond` for a scenario (engine states included)."""
    s = R.st(c)
    if cond == "down":
        s["hp"] = 0
        s["conditions"]["down"] = None
    elif cond == "wounded":
        s["knockdowns"] = s.get("knockdowns", 0) + 1
        s["conditions"]["wounded"] = None
    elif cond in R.STACKING:
        s["conditions"][cond] = [3]
    elif cond == "compelled":
        s["conditions"]["compelled"] = 2
        s["compelled"] = {
            "by": None,
            "name": "compelled",
            "category": list(CATEGORIES),
            "actions": [],
            "target": None,
            "fallback": "free",
            "resist": {"stat": "NRV", "dc": 8},
        }
    elif cond == "pinned" and by is not None:
        R.set_range_scene(c, by, "clinch")
        R.grapple_scene("pin", by, c)
    else:
        s["conditions"][cond] = R.CONDITIONS[cond][2]


def object_with(tag: str) -> dict:
    """A copy of the first common object tagged `tag`, or a made-up one with that tag."""
    o = next((o for o in R.common_objects() if tag in o.get("tags", [])), None)
    return copy.deepcopy(o) if o else {"name": f"{tag} object", "tags": [tag]}


def feature_name(grid: dict, tag: str) -> str:
    """The name of the first map feature tagged `tag` ("the wall"), for the notes."""
    return next((c["name"] for c in grid["cells"].values() if tag in c["tags"]), f"the {tag}")


def add_feature(grid: dict, tag: str, beside: tuple[int, int], taken: Collection[tuple] = ()) -> dict:
    """A copy of `grid` with a non-blocking feature tagged `tag` on a free floor cell next to `beside`."""
    cells = dict(grid["cells"])
    cell = next(
        (
            c
            for c in sorted(cells, key=lambda c: (c[1], c[0]))
            if R.cell_dist(c, beside) == 1 and not R.blocking(grid, c) and not cells[c]["tags"] and c not in taken
        ),
        None,
    )
    if cell is None:
        msg = f"no room for a {tag} next to {beside}"
        raise ValueError(msg)
    cells[cell] = R.cell_kind({"name": f"the {tag.replace('_', ' ')}", "tags": [tag]})
    return {**grid, "cells": cells}


def place_by_features(sc: dict, req: dict, r: str, *, closing: bool, notes: list) -> None:
    """Move the pair so the action's `self_near` / `target_near` features are next to the right fighter.

    Adding a feature cell to a copy of the map when the arena has none of that tag.
    """
    grid = sc["grid"]
    actor, target = sc["actor"], sc["defender"]
    ap, tp = R.position(actor), R.position(target)
    want = {"actor": list(req.get("self_near") or []), "defender": list(req.get("target_near") or [])}
    for who, tags in want.items():
        for tag in tags:
            if not any(tag in c["tags"] for c in grid["cells"].values()):
                grid = add_feature(grid, tag, ap if who == "actor" else tp, {ap, tp})
    sc["grid"] = grid

    def fits(cell: tuple[int, int], tags: list[str]) -> bool:
        return all(R.near_cell(cell, t, grid) for t in tags)

    gap = 1 if r != "apart" else 2 if closing else R.APART_SETUP
    walk = [c for c in grid["cells"] if not R.blocking(grid, c)]
    pairs = sorted(
        (
            (p, q)
            for p in walk
            for q in walk
            if R.cell_dist(p, q) == gap and fits(p, want["defender"]) and fits(q, want["actor"])
        ),
        key=lambda pq: (R.cell_dist(pq[0], tp) + R.cell_dist(pq[1], ap), pq[0][1], pq[0][0], pq[1][1], pq[1][0]),
    )
    if not pairs:
        return
    tpos, apos = pairs[0]
    R.st(target)["position"], R.st(actor)["position"] = list(tpos), list(apos)
    R.prune_grapples(actor.scene, grid)
    for who, tags in want.items():
        for tag in tags:
            notes.append(f"{'attacker' if who == 'actor' else who} next to {feature_name(grid, tag)}")


def scenario(a: dict, attacker: dict, defender: dict) -> dict:
    """Throwaway sheets set up so `a` is legal: {actor, target, others, env, obj, compel_target, notes, grid, to}.

    The action's requirement predicates and steps set the scene up (`steps.arrange()`, phase by phase: the sheets, where
    the pair stands, the features beside them, conditions, hands and tags, a bystander, an object, a chosen target).
    """
    Q.forget(a)  # an action edited in place is read again
    sheets = [fighter(attacker, "Attacker"), fighter(defender, "Defender"), fighter(defender, "Bystander")]
    sc: dict = {
        "action": a,
        "notes": [],
        "sheets": sheets,
        "env": set(),
        "near": {},
        "range": "striking" if Q.area(a) else (a.get("range") or list(R.RANGES))[0],  # an area: next to them
        "closing": False,
        "bystander_pinned": False,
        "pick_up": False,
        "choose": False,
        "item": None,
        "container": None,
    }
    notes = sc["notes"]
    ST.arrange(a, sc, "sheets")
    defs = R.make_defs(sheets, R.default_grid())
    work = R.new_state(defs, [R.fid(c) for c in sheets]).thaw()
    actor, target, third = work.fighters
    sc.update(actor=actor, target=target, third=third)
    s = R.st(actor)
    s["stamina"] = s["max_stamina"] = max(s["max_stamina"], a.get("cost", 0))
    self_target = a.get("target", "opponent") == "self"
    ST.arrange(a, sc, "range")
    if Q.vs_clinchers(a):
        sc["range"] = "clinch"
    r = _place_at_range(sc, actor, target, self_target=self_target)
    ST.arrange(a, sc, "near")
    grid = _place_near_features(sc, r, actor, target, self_target=self_target)
    to = _charge_run_up(sc, actor, target, grid) if Q.charge(a) and not self_target else None
    ST.arrange(a, sc, "conditions")
    ST.arrange(a, sc, "hands")
    ST.arrange(a, sc, "scene")
    if sc["bystander_pinned"]:
        give(third, "pinned", target)
        notes.append("defender is pinning a bystander")
    obj = _object_to_pick_up(actor, grid, notes) if sc["pick_up"] else None
    if sc["container"] is not None:
        obj = _container_next_to(actor, grid, notes, **sc["container"])
    aim = R.position(target) if Q.aims(a) else None  # an area aimed at the defender's cell (an around needs none)
    if Q.jumps(a):  # a jump: the first cell two away it can land on
        aim = _jump_aim(actor, [actor, target, third], grid)
        notes.append("jumping two cells")
    if Q.area(a):
        notes.append("the defender alone in the area")
    compel_target = third if sc["choose"] else None
    env = sc["env"]
    state = work.freeze().replace(
        defs=defs.with_grid(grid), env=frozenset(env), ground=(obj,) if obj is not None else ()
    )
    return {
        "actor": actor,
        "target": None if self_target or Q.area(a) else target,  # an area names nobody: it catches the defender
        "defender": target,
        "others": [third],
        "env": env,
        "obj": obj,
        "compel_target": compel_target,
        "notes": notes,
        "grid": grid,
        "to": to,
        "state": state,
        "item": sc["item"],
        "aim": aim,
        "content": 0 if (sc["container"] or {}).get("content") else None,
    }


JUMP_ARRANGED = 2  # scenario(): the length of the jump it arranges


def _jump_aim(actor: dict, scene: Sequence[dict], grid: dict) -> tuple[int, int] | None:
    """scenario()'s aim for a jump: the first cell JUMP_ARRANGED away (the 8 directions in order) it can land on."""
    x, y = R.position(actor)
    for dx, dy in R.DIRECTIONS.values():
        cell = (x + JUMP_ARRANGED * dx, y + JUMP_ARRANGED * dy)
        if R.jump_problem(actor, cell, scene, grid) is None:
            return cell
    return None


def scenario_command(a: dict, sc: dict) -> R.Command:
    """The command that uses `a` in scenario `sc` (on sc["state"]): the attacker on the defender, object by index."""
    return R.Command(
        actor=sc["actor"],
        action=a,
        target=sc["target"],
        others=(sc["actor"], sc["defender"], *sc["others"]),
        object=0 if sc["obj"] is not None else None,
        compel_target=sc["compel_target"],
        to=sc.get("to"),
        item=sc.get("item"),
        aim=sc.get("aim"),
        content=sc.get("content"),
    )


def _place_at_range(sc: dict, actor: dict, target: dict, *, self_target: bool) -> str:
    """scenario()'s range: the pair placed at the range the predicates and steps settled on; returns that range.

    The pair is placed on the arena: adjacent, or 3 cells apart; a closing action is used from 2 cells apart,
    stepping in first.
    """
    r = sc["range"]
    if not self_target or r == "clinch":
        R.set_range_scene(actor, target, r)  # placed on the arena: adjacent, or 3 cells apart
        if r == "apart" and sc["closing"]:  # tackle, lunge: used from 2 cells, stepping in first
            ax, ay = R.position(actor)
            R.st(target)["position"] = [ax + 2, ay]
            sc["notes"].append("2 cells apart (closes in first)")
    if r != "apart":
        sc["notes"].append(f"at {r} range")
    return r


def _place_near_features(sc: dict, r: str, actor: dict, target: dict, *, self_target: bool) -> dict:
    """scenario()'s grid: the default arena with the features the predicates asked for; returns the grid.

    The features go next to the attacker or the defender (placing them by those features).
    """
    grid = R.default_grid()
    notes = sc["notes"]
    if R.position(actor) is None:  # a self action: stands somewhere so features and objects can be next to them
        R.st(actor)["position"] = list(R.start_cell(grid))
    near = {"self_near": sc["near"].get("actor"), "target_near": sc["near"].get("defender")}
    box = {"actor": actor, "defender": target, "grid": grid}
    if not self_target and (near["self_near"] or near["target_near"]):
        place_by_features(box, near, r, closing=sc["closing"] and r == "apart", notes=notes)
    elif self_target and near["self_near"]:
        tag = near["self_near"][0]
        box["grid"] = (
            add_feature(grid, tag, R.position(actor))
            if not any(tag in c["tags"] for c in grid["cells"].values())
            else grid
        )
        notes.append(f"attacker next to {feature_name(box['grid'], tag)}")
    return box["grid"]


def _charge_run_up(sc: dict, actor: dict, target: dict, grid: dict) -> tuple[int, int] | None:
    """scenario()'s charge: the defender 3 cells away in a straight line with room to run (2 cells).

    Returns the cell the attacker moves to first, None when there is no room.
    """
    to = None
    ax, ay = R.position(actor)
    step = next(
        (
            d
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1))
            if all(not R.blocking(grid, (ax + k * d[0], ay + k * d[1])) for k in range(1, 4))
        ),
        None,
    )
    if step:
        R.st(target)["position"] = [ax + 3 * step[0], ay + 3 * step[1]]
        R.prune_grapples(actor.scene, grid)
        to = (ax + (1 if sc["closing"] else 2) * step[0], ay + (1 if sc["closing"] else 2) * step[1])
        sc["notes"].append("a straight run-up of 2 cells")
    return to


def _object_to_pick_up(actor: dict, grid: dict, notes: list[str]) -> dict:
    """scenario()'s object for a pick-up action: a light object on the first free cell next to the attacker."""
    obj = object_with("light")
    ap = R.position(actor)
    at = next(
        (
            c
            for c in sorted(grid["cells"], key=lambda c: (c[1], c[0]))
            if R.cell_dist(c, ap) == 1 and not R.blocking(grid, c)
        ),
        None,
    )
    if at:
        obj["at"] = list(at)
    notes.append(f"picks up {obj['name']} next to the attacker")
    return obj


MADE_UP_CONTAINER = {"name": "made-up box", "tags": ["bulky", "container"], "contents": []}  # when the pool has none
MADE_UP_LOCK = {"stat": "TEC|STR", "dc": 7}  # scenario()'s lock when the container has none


def _container_next_to(actor: dict, grid: dict, notes: list[str], *, locked: bool, content: bool) -> dict:
    """scenario()'s container for unlock, loot and put_in: next to the attacker, locked or open, maybe holding one.

    The pool's first container (a made-up box when it has none), its lock kept (or MADE_UP_LOCK) when `locked`,
    dropped otherwise; with `content`, a light object is all it holds.
    """
    o = next((copy.deepcopy(x) for x in R.common_objects() if R.container(x)), None) or copy.deepcopy(MADE_UP_CONTAINER)
    o.pop("tried", None)
    if locked:
        o["lock"] = o.get("lock") or dict(MADE_UP_LOCK)
    else:
        o.pop("lock", None)
    o["contents"] = [object_with("light")] if content else []
    if (at := _object_to_pick_up(actor, grid, []).get("at")) is not None:
        o["at"] = at
    notes.append(
        f"{'a locked' if locked else 'an open'} {o['name']} next to the attacker"
        + (f", {o['contents'][0]['name']} in it" if content else "")
    )
    return o


def _scenario_object_errors(placed: list[dict], objects: list[dict]) -> list[str]:
    """A scenario's objects the library lacks, and what one sets of its own (a count, contents, a lock) that's wrong."""
    by_name = {o["name"].lower(): o for o in objects}
    errors = []
    for o in placed:
        tpl = by_name.get(o["name"].lower())
        if tpl is None:
            errors.append(f"objects: unknown object {o['name']!r}")
        elif (own := R.object_overrides(o)) and (err := R.check_object({**tpl, **own})):
            errors.append(f"objects: {o['name']}: {err}")
    return errors


def margins(atk: int, dfn: int) -> list[int]:
    """Every attack margin for d10 + atk vs d10 + dfn (100 equally likely pairs)."""
    return [x + atk - (y + dfn) for x in range(1, 11) for y in range(1, 11)]


def roll_bonuses(a: dict, sc: dict, vs: dict | None = None, *, flanked: bool = False) -> tuple[int, int]:
    """The fixed parts of attack and defense for `a` in scenario `sc`, as resolve() adds them.

    R.opposed_scene()'s, for the scenario's pair (after the start of the turn and the cost). `flanked`: an ally stands
    on the far side of the defender (+1 attack); a charge action's run-up in the scenario counts too.
    """
    actor = R.copy_fighters([sc["actor"]])[0]
    target = vs or sc["defender"]
    charged = bool(Q.charge(a) and sc.get("to"))
    op = R.opposed_scene(actor, a, target, [actor, target], grid=sc.get("grid"), charged=charged, flanked=flanked)
    return op.atk, op.dfn


def odds(atk: int, dfn: int) -> tuple[float, float]:
    """(hit chance, crit chance) for d10 + atk vs d10 + dfn, exact."""
    ms = margins(atk, dfn)
    return D.hit_chance(atk - dfn), sum(m >= CRIT_MARGIN for m in ms) / D.PAIRS


def simulate(a: dict, sc: dict, n: int, seed: int = 0) -> dict:
    """Run resolve() n times on copies of the scenario; tallies of what happened."""
    dice = D.Dice(seed)
    t = {
        "hits": 0,
        "crits": 0,
        "damage": [],
        "healed": 0.0,
        "stamina": 0.0,
        "target_conds": {},
        "self_conds": {},
        "flags": {},
    }
    command = scenario_command(a, sc)
    for _ in range(n):
        _, out = R.resolve(sc["state"], command, dice)  # the scenario's state is never changed: nothing to restore
        who = out.target or R.fid(sc["defender"])  # an area names nobody: the defender it caught
        t["hits"] += out.result in ("hit", "crit", "auto")
        t["crits"] += out.result == "crit"
        t["damage"].append(sum(e.amount for e in out.of(EV.Damaged, cause="hit", who=who)))
        t["healed"] += sum(e.amount for e in out.of(EV.Healed))
        t["stamina"] += sum(e.stamina for e in out.of(EV.CaughtBreath))
        for e in out.of(EV.ConditionApplied, who=who, cause="action"):
            t["target_conds"][e.condition] = t["target_conds"].get(e.condition, 0) + 1
        for e in out.of(EV.ConditionApplied, who=out.actor, cause="action"):
            t["self_conds"][e.condition] = t["self_conds"].get(e.condition, 0) + 1
        for who, tag in N.tags(out):  # the copies' ids: attacker, defender, bystander
            key = f"{who.lower()} {tag}"
            t["flags"][key] = t["flags"].get(key, 0) + 1
        if out.has(EV.Knockdown):
            t["flags"]["knockdown"] = t["flags"].get("knockdown", 0) + 1
    return t


def reach(a: dict, speed: int) -> int | None:
    """The farthest starting distance from which an attacker with this speed can move and use `a` in one turn.

    The farthest starting distance, in cells on an empty arena, from which an attacker with this speed can move and use
    `a` in one turn: free movement up to `speed` and then the action, whose range decides how close it has to end up
    (adjacent for striking, 2 for a closing action that steps in, the throwing range for a throw), or a dash's whole
    movement (twice the speed, then adjacent). None: no limit (it works from apart) or not aimed at anyone.
    """
    if a.get("target", "opponent") == "self":
        return None
    if Q.move(a) == "dash":
        return 2 * speed + 1
    return _range_reach(a, speed)


def _range_reach(a: dict, speed: int) -> int | None:
    """reach() for an action aimed at someone that isn't a dash: by its movement, its closing and its range."""
    ranges = a.get("range", R.RANGES)
    if Q.move(a) == "disengage":
        return 1
    if Q.closing(a):
        return speed + 2
    if Q.thrown(a):
        return speed + R.THROW_RANGE
    if "apart" in ranges:
        return None
    return speed + 1 if "striking" in ranges else 1


def as_taken(a: dict) -> dict:
    """A death action as an ordinary `around` area taken in play (size 0 made 1): what analyze() figures for it."""
    out = {k: v for k, v in a.items() if k != "trigger"}
    out["area"] = {**a["area"], "size": max(1, a["area"]["size"])}
    return out


def analyze(
    a: dict, attacker: dict | None = None, defender: dict | None = None, n: int | None = None, seed: int = 0
) -> dict:
    """What one use of `a` does on average, attacker vs defender (default: every stat 5).

    Keys: blocked (why it can't be simulated, or None), notes (scenario assumptions), rolled, hit, crit (exact),
    avg_damage (per use), avg_damage_on_hit, per_stamina, speed and reach (cells: reach() says from how far the attacker
    can move and use it; None = any distance), down (chance the defender goes down), uses_to_down, target_conditions /
    self_conditions / flags ({name: chance}), avg_healed, avg_stamina_gained, builder_score, plus submission
    (uses_to_lock) and compel (chance, expected_turns) when relevant.
    """
    n = n or SIMS
    attacker = attacker or baseline()
    defender = defender or baseline()
    out = {"blocked": None, "notes": [], "builder_score": builder_score(a)}
    if engine_errors(a):
        out["blocked"] = "fix the errors first"
        return out
    a, dying = (as_taken(a), True) if a.get("trigger") == "death" else (a, False)  # never taken: figured as if
    sc = scenario(a, attacker, defender)
    out["notes"] = sc["notes"] + (["a death action, figured as if taken"] if dying else [])
    why = R.why_not(sc["state"], scenario_command(a, sc))
    if why:
        out["blocked"] = why
        return out
    out["speed"] = R.speed(sc["actor"])
    out["reach"] = reach(a, out["speed"])
    out["rolled"] = Q.rolls(a)
    if out["rolled"]:
        atk, dfn = roll_bonuses(a, sc)
        out["hit"], out["crit"] = odds(atk, dfn)
    try:
        t = simulate(a, sc, n, seed)
    except Exception as ex:  # noqa: BLE001  an action shape the engine can't run
        out["blocked"] = f"the engine failed: {type(ex).__name__}: {ex}"
        return out
    if not out["rolled"]:
        out["hit"], out["crit"] = t["hits"] / n, 0.0
    dmg = t["damage"]
    hits = sum(d > 0 for d in dmg)
    out["avg_damage"] = sum(dmg) / n
    out["avg_damage_on_hit"] = sum(dmg) / hits if hits else 0.0
    out["max_damage"] = max(dmg) if dmg else 0
    cost = a.get("cost", 0)
    out["per_stamina"] = out["avg_damage"] / cost if cost else None
    hp = R.st(sc["defender"])["hp"]
    out["uses_to_down"] = hp / out["avg_damage"] if out["avg_damage"] and hp > 0 else None
    out["target_conditions"] = {k: v / n for k, v in t["target_conds"].items()}
    out["self_conditions"] = {k: v / n for k, v in t["self_conds"].items()}
    out["flags"] = {k: v / n for k, v in t["flags"].items()}
    out["down"] = out["flags"].get("defender down", 0.0)
    out["avg_healed"] = t["healed"] / n
    out["avg_stamina_gained"] = t["stamina"] / n
    sub = Q.submission(a)
    if sub and out["hit"]:
        out["submission"] = {"lock_at": sub["lock_at"], "uses_to_lock": sub["lock_at"] / out["hit"]}
    spec = Q.compel(a)
    if spec:
        lands = out["flags"].get("defender compelled", 0.0)
        res = spec["resist"]
        p_resist = (
            sum(d + R.stat(sc["defender"], res.get("stat", "NRV")) >= res.get("dc", 8) for d in range(1, 11)) / 10
        )
        turns = sum((1 - p_resist) ** k for k in range(max(1, spec["turns"])))
        out["compel"] = {"chance": lands, "resist": p_resist, "expected_turns": turns}
    return out


def hit_grid(a: dict, levels: Iterable[int] = (3, 5, 7)) -> list[list[float]] | None:
    """Exact hit chance with every stat at level i (attacker, rows) vs level j (defender, columns).

    In the action's scenario. None for actions that don't roll or can't be set up.
    """
    if not Q.rolls(a) or engine_errors(a):
        return None
    grid = []
    for la in levels:
        row = []
        for ld in levels:
            sc = scenario(a, baseline(la), baseline(ld))
            # the gate applies to the row's stats, not a raised copy
            if a.get("requires", {}).get("min_stat") and any(la < v for v in a["requires"]["min_stat"].values()):
                row.append(None)
                continue
            row.append(odds(*roll_bonuses(a, sc))[0])
        grid.append(row)
    return grid


def peers(
    a: dict, pool: Iterable[dict], attacker: dict | None = None, defender: dict | None = None, n: int | None = None
) -> list:
    """(action, analysis) for the actions of `pool` like `a`, best damage per stamina first.

    (action, analysis) for the actions of `pool` in the same category and with the same kind of target, `a` excluded,
    best damage per stamina first.
    """
    same = [
        p
        for p in pool
        if p.get("id") != a.get("id")
        and p.get("category") == a.get("category")
        and p.get("target", "opponent") == a.get("target", "opponent")
    ]
    out = [(p, analyze(p, attacker, defender, n or PEER_SIMS)) for p in same]
    return sorted(out, key=lambda pa: -(pa[1].get("per_stamina") or pa[1].get("avg_damage") or 0))


def main_effect(rep: dict) -> str:
    """The likeliest thing besides damage a use does to the defender (a condition or a flag), e.g. "prone 28%"."""
    if rep.get("avg_healed"):
        return f"heals {rep['avg_healed']:.1f}"
    effects = dict(rep.get("target_conditions", {}))
    effects.update(
        {
            k.removeprefix("defender "): v
            for k, v in rep.get("flags", {}).items()
            if k.startswith("defender ") and k != "defender down"
        }
    )
    if not effects:
        return ""
    k = max(effects, key=effects.get)
    return f"{k} {effects[k]:.0%}"


def verdicts(a: dict, rep: dict, peer_list: Iterable[tuple[dict, dict]]) -> list[str]:
    """Plain warnings about a report: things worth a closer look, not rules."""
    out = []
    if rep.get("blocked"):
        return out
    score = rep.get("builder_score")
    if score is not None and score > BUILDER_SCORE_MAX:
        out.append(f"builder score {score:.1f} is above 4.5 (common strikes 1.3-3.5)")
    if rep.get("rolled") and rep.get("hit", 0) >= SURE_HIT and rep.get("avg_damage", 0) > 0:
        out.append(f"hits {rep['hit']:.0%} of the time at even stats")
    if a.get("cost", 0) == 0 and rep.get("avg_damage", 0) > 0:
        out.append("free damage: cost 0")
    ps = rep.get("per_stamina")
    best = max((p[1].get("per_stamina") or 0 for p in peer_list if not p[1].get("blocked")), default=0)
    if ps and best and ps > best * OP_FACTOR:
        out.append(f"damage per stamina {ps:.2f} beats every common {a.get('category')} action (best {best:.2f})")
    if rep.get("down", 0) >= DOWN_SHARE:
        out.append(f"downs a fresh defender in one use {rep['down']:.0%} of the time")
    return out


# --------------------------------------------------------------------------- cli


def matchup_arg(v: str) -> dict:
    """--attacker / --defender: every stat at N, or a sheet (a file or a fighter's name)."""
    if v.isdigit():
        return baseline(int(v))
    return R.load(FN.lookup(v, R.FIGHTERS_PATH))


def fmt_pct(x: float | None) -> str:
    """A chance as a 4-wide percentage, `-` for none."""
    return "  -" if x is None else f"{x:4.0%}"


# --------------------------------------------------------------------------- the lint of a whole library


def _files(root: str | Path) -> list[Path]:
    """data_files() of a folder or layers, [] when there is none."""
    try:
        return R.data_files(root)
    except SystemExit:
        return []


def _read(path: Path) -> object:
    """A JSON file's value."""
    return json.loads(path.read_text(encoding="utf-8"))


def _action_errors(where: str, actions: list[dict], **scope: object) -> list[str]:
    """Each action's lint errors, `where` before each."""
    out = []
    for a in actions:
        errors, _ = lint(a, [x for x in actions if x is not a], **scope)  # type: ignore[arg-type]
        out += [f"{where}: action {a.get('id')}: {m}" for m in errors]
    return out


def common_library_errors() -> list[str]:
    """The active library's common actions, objects, creatures and finishers: they load, and lint without errors."""
    try:
        acts = R.load_entries(R.COMMON_PATH, "actions", lambda a: a.get("id"))
        objs = R.load_entries(R.COMMON_OBJECTS_PATH, "objects", lambda o: o.get("name"))
        tpls = R.load_entries(R.COMMON_CREATURES_PATH, "creatures", lambda t: t.get("id"))
        R.common_finishers()
    except SystemExit as e:
        return [f"common: {e}"]
    pool = [a for _, a in acts]
    out = []
    for f, a in acts:
        out += [f"{f.name}: action {a.get('id')}: {m}" for m in lint(a, [p for p in pool if p is not a])[0]]
    for f, o in objs:
        others = [x for _, x in objs if x is not o]
        out += [f"{f.name}: object {o.get('name')}: {m}" for m in lint_object(o, others)[0]]
    for f, t in tpls:
        others = [x.get("id") for _, x in tpls if x is not t]
        rest = {x.get("id"): x for _, x in tpls if x is not t}
        out += [f"{f.name}: creature {t.get('id')}: {m}" for m in lint_creature(t, others, rest)[0]]
        out += _action_errors(
            f"{f.name}: creature {t.get('id')}",
            t.get("actions", []),
            common=pool,
            scope="creature",
            kind=R.creature_type(t),
        )
    return out


def _sheet_library_errors(pool: list[dict]) -> list[str]:
    """library_errors(): every sheet loads and lints."""
    out = []
    for f in _files(R.FIGHTERS_PATH):
        c = _read(f)
        try:
            R.load(str(f))
        except SystemExit as e:
            out.append(f"{f.name}: {e}")
            continue
        out += [f"{f.name}: {m}" for m in lint_sheet(c)[0]]
        out += _action_errors(f.name, c.get("actions", []), common=pool, scope="sheet", kind=R.creature_type(c))
    return out


def _map_library_errors(pool: list[dict]) -> list[str]:
    """library_errors(): every map loads and lints."""
    out = []
    for f in _files(R.MAPS_PATH):
        out += [f"{f.name}: {m}" for m in lint_map(_read(f), asked=pool)[0]]
        try:
            R.load_map(str(f))
        except SystemExit as e:
            out.append(f"{f.name}: {e}")
    return out


def _scenario_library_errors() -> list[str]:
    """library_errors(): every scenario lints, and loads."""
    out = []
    for f in _files(R.SCENARIOS_PATH):
        errors, _ = lint_scenario(_read(f), f, creatures=R.common_creatures(), objects=R.common_objects(), warn=False)
        out += [f"{f.name}: {m}" for m in errors]
        if not errors:
            try:
                R.load_scenario(f)
            except SystemExit as e:
                out.append(f"{f.name}: {e}")
    return out


def _tileset_library_errors() -> list[str]:
    """library_errors(): every tileset lints, and loads."""
    out = []
    sets = {f: _read(f) for f in _files(_tiles_path())}
    for f, data in sets.items():
        out += [f"{f.name}: {m}" for m in lint_tileset(data, [d for g, d in sets.items() if g != f])[0]]
        try:
            load_tileset(f)
        except SystemExit as e:
            out.append(f"{f.name}: {e}")
    return out


def _tiles_path() -> Path:
    """The active tilesets folder (tilesets.TILES_PATH, read now: settings.activate() reassigns it)."""
    from fights.engine import tilesets  # noqa: PLC0415  the module's constant as it is now

    return tilesets.TILES_PATH


def _tournament_library_errors() -> list[str]:
    """library_errors(): every tournament lints, its rounds' scenarios eligible."""
    out = []

    def problems(path: str, team_size: int, kind: str, sides: int) -> list[str]:
        data = _read(Path(path))
        errors, _ = lint_scenario(data, path, creatures=R.common_creatures(), objects=R.common_objects(), warn=False)
        return scenario_tournament_problems(data, path, lint_errors=errors, team_size=team_size, kind=kind, sides=sides)

    for f in _files(R.TOURNAMENTS_PATH):
        errors = tournament_errors(_read(f), f, creatures=R.common_creatures(), problems=problems)
        out += [f"{f.name}: {m}" for m in errors]
    return out


def _campaign_library_errors() -> list[str]:
    """library_errors(): every campaign lints clean, warnings too."""
    out = []

    def scenario_for(path: str) -> tuple[dict | None, list[str]]:
        data = _read(Path(path))
        return data, lint_scenario(data, path, creatures=R.common_creatures(), objects=R.common_objects())[0]

    for f in _files(R.CAMPAIGNS_PATH):
        errors, warnings = campaign_lint(_read(f), f, creatures=R.common_creatures(), scenario_for=scenario_for)
        out += [f"{f.name}: {m}" for m in errors + warnings]
    return out


def _world_library_errors() -> list[str]:
    """library_errors(): every world lints clean, warnings too."""
    out = []
    for f in _files(R.WORLDS_PATH):
        errors, warnings = world_lint(_read(f), f, creatures=R.common_creatures())
        out += [f"{f.name}: {m}" for m in errors + warnings]
    return out


def library_errors() -> list[str]:
    """Every error the loaders and the lint find in the active library (resolve's folders), each naming its file.

    The common pools first (nothing else is read when they fail); the sheets, maps, scenarios and tilesets; then,
    once those are clean, the tournaments, campaigns and worlds that name them.
    """
    out = common_library_errors()
    if out:
        return out
    pool = R.common_actions()
    out += _sheet_library_errors(pool) + _map_library_errors(pool) + _scenario_library_errors()
    out += _tileset_library_errors()
    return out or _tournament_library_errors() + _campaign_library_errors() + _world_library_errors()


def setting_errors(data: str | Path | None = None) -> tuple[list[str], list[str]]:
    """The settings lint: (errors, warnings) of the data root's settings, then each setting's merged library.

    settings.problems() first; when it finds no error, every setting's library is linted as one library
    (library_errors()), each error after the setting's id.
    """
    errors, warnings = SET.problems(data)
    if errors or not SET.is_tree(data):
        return errors, warnings
    known = SET.read_settings(data)
    for setting in known.values():
        with SET.using(setting, known):
            errors += [f"{setting.id}: {e}" for e in library_errors()]
    return errors, warnings


def parser() -> argparse.ArgumentParser:
    """The command line's parser (built here so the manual's tests can read its options)."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--attacker", default="5", help="every stat at N, or a sheet (default 5)")
    p.add_argument("--defender", default="5", help="every stat at N, or a sheet (default 5)")
    p.add_argument("--category", help="only this category")
    p.add_argument("--sheet", action="append", default=[], help="also list this sheet's own actions")
    p.add_argument("--common", help="folder (or one file) of common actions")
    p.add_argument("-n", type=int, default=SIMS, help=f"simulations per action (default {SIMS})")
    p.add_argument(
        "--lint",
        action="store_true",
        help="lint the settings and every setting's library instead: errors and warnings, exit 1 on an error",
    )
    SET.add_argument(p)
    return p


def main(argv: list[str] | None = None) -> int:
    """The command line: print the table of every action against the matchup."""
    p = parser()
    args = p.parse_args(argv)
    if args.lint:
        errors, warnings = setting_errors()
        lines = [f"error: {e}" for e in errors] + [f"warning: {w}" for w in warnings]
        print("\n".join(lines) or "no problem found")
        return 1 if errors else 0
    SET.activate_from(p, args)
    if args.common:
        R.use_library(R.library(args.common))
    att, dfn = matchup_arg(args.attacker), matchup_arg(args.defender)
    rows = [("common", a) for a in R.common_actions()]
    for f in args.sheet:
        c = R.load(FN.lookup(f, R.FIGHTERS_PATH))
        rows += [(c["name"], a) for a in c["actions"]]
    if args.category:
        rows = [r for r in rows if r[1].get("category") == args.category]
    reps = [(src, a, analyze(a, att, dfn, args.n)) for src, a in rows]
    reps.sort(key=lambda r: (r[1].get("category", ""), -(r[2].get("per_stamina") or 0)))
    print(
        f"{'category':<11}{'action':<22}{'source':<14}{'cost':>4} "
        f"{'hit':>5}{'crit':>5}{'dmg':>6}{'/st':>6}{'down':>5}  notes"
    )
    for src, a, rep in reps:
        line = f"{a.get('category', '?'):<11}{a['id'][:21]:<22}{src[:13]:<14}{a.get('cost', 0):>4} "
        if rep["blocked"]:
            print(line + f"  blocked: {rep['blocked']}")
            continue
        ps = rep["per_stamina"]
        conds = ", ".join(f"{k} {v:.0%}" for k, v in rep["target_conditions"].items())
        conds += "".join(f", {k} {v:.0%}" for k, v in rep["flags"].items() if k not in ("knockdown", "defender down"))
        print(
            line
            + f"{fmt_pct(rep['hit']):>5}{fmt_pct(rep['crit'] if rep['rolled'] else None):>5}"
            + f"{rep['avg_damage']:>6.1f}{'' if ps is None else f'{ps:.2f}':>6}{fmt_pct(rep['down']):>5}  {conds}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
