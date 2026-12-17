"""The fight's setup, free of Textual: the command line's and the start menu's paths to a fight.

Zones and placement checked, the scenario's fighters and sides set up, the sheets loaded, the fight's folder opened,
the map picker's preview. Moved from `fights.fight` (web-fight), which re-exports every name and runs the apps.
"""

from __future__ import annotations

import argparse
import datetime as dt
import math
import os
import sys
from dataclasses import dataclass, fields
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import ai as AI
from fights.engine import campaign as C
from fights.engine import filenames as FN
from fights.engine import npcs as NP
from fights.engine import objectives as OB
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine import tournament as T
from fights.engine import world as W
from fights.engine.fightfiles import (
    MIN_FIGHTERS,
    ZONE_NUMS,
    lint_scenario_file,
    load_settings,
    map_file,
    picker_scenarios,
    sheet_name,
)
from fights.present.map.draw import legend_text, overview_text, standing
from fights.present.scenario import preset_names, scenario_stubs, text_lines  # re-exported: F.text_lines

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

LOG_FILE = "log.txt"  # the fight's log, in its folder (not *.json: the roster never takes it for a sheet)
zone_rect, zone_cells, pairs = PO.zone_rect, PO.zone_cells, PO.pairs


def old_log(log_path: Path) -> Path:
    """Where a fight's log was kept before it moved into the fight's folder: `<folder>.txt` beside the folder."""
    return log_path.parent.parent / f"{log_path.parent.name}.txt"


def parse_zone(text: str) -> tuple[str, tuple]:
    """--zone SIDE=X1,Y1,X2,Y2[,LEVEL] -> (side, rectangle as written: R.zone_to_cells() makes it cells); ValueError."""
    side, eq, rest = text.partition("=")
    side = side.strip()
    if not eq or not side:
        msg = "expected SIDE=X1,Y1,X2,Y2 with the side's name"
        raise ValueError(msg)
    try:
        nums = [int(v) for v in rest.split(",")]
    except ValueError:
        nums = []
    if len(nums) not in {ZONE_NUMS, ZONE_NUMS + 1}:
        msg = "expected SIDE=X1,Y1,X2,Y2 (four whole numbers, two opposite corners; a fifth: the level)"
        raise ValueError(msg)
    return side, (*zone_rect(nums[:2], nums[2:4]), *nums[4:])


def zone_problem(side: str, rect: tuple, grid: dict, chars: list[dict], sides: dict | None = None) -> str | None:
    """Why the zone can't take its side.

    Why the zone can't take its side: a corner off the map, or fewer cells to stand on than the side has living
    fighters.
    """
    a, b = pairs(rect)
    if a not in grid["cells"] or b not in grid["cells"] or R.level_of(a, grid) != R.level_of(b, grid):
        return f"outside the map ({grid['w']}x{grid['h']}, cells 0,0 to {grid['w'] - 1},{grid['h'] - 1})"
    n = sum(AI.side_of(c, sides) == side and not R.dead(c) for c in chars)
    k = len(zone_cells(rect, grid))
    if k < n:
        return f"the zone holds {k} cells for {n} fighters"
    return None


def misfits(chars: list[dict], grid: dict) -> list[tuple[dict, tuple, str]]:
    """The fighters whose recorded cell doesn't fit `grid`, in sheet order, as (c, cell, reason).

    The fighters whose recorded cell doesn't fit `grid`, in sheet order, as (c, cell, reason): off the map, on a
    blocking cell (the feature's name), or on a cell a fighter earlier in the list already holds ("taken by A");
    R.place_problem() against the fighters accepted so far.
    """
    out, kept = [], []
    for c in chars:
        cell = R.position(c)
        if cell is None or R.dead(c):
            continue
        if R.place_problem(c, cell, kept, grid) is None:
            kept.append(c)
        elif cell not in grid["cells"]:
            out.append((c, cell, "off the map"))
        elif grid["cells"][cell]["blocks"]:
            out.append((c, cell, grid["cells"][cell]["name"]))
        else:
            out.append((c, cell, f"taken by {R.occupant(cell, kept, c)['name']}"))
    return out


def file_note(path: str, folder: str | Path | None = None) -> str:
    """The file after a map's name in the picker: two spaces and map_file(); nothing for a uuid name."""
    return "" if FN.is_uuid_name(path) else f"  {map_file(path, folder)}"


def map_preview(
    entry: dict,
    chars: list[dict],
    cols: int,
    rows: int,
    folder: str | Path | None = None,
    *,
    tileset: dict | str | None = None,
) -> Text:
    """The picker's preview of one catalog entry in `cols` x `rows` characters.

    The picker's preview of one catalog entry ({path, grid, error}) in `cols` x `rows` characters: name, file,
    size, the cells one can stand on, exits, scene tags, who will be placed fresh (fighters with a recorded cell),
    then the whole map (overview_text(), no fighters) and its features legend; a broken file: only its reason.
    """
    cols, rows = max(1, cols), max(1, rows)
    grid = entry.get("grid")
    if grid is None:
        return Text(f"{map_file(entry['path'], folder)}: can't use this map\n{entry['error']}")
    stand = sum(not cell["blocks"] for cell in grid["cells"].values())
    exits = sum("exit" in cell["tags"] for cell in grid["cells"].values())
    info = [
        f"{grid['name']}  {grid['w']}x{grid['h']}{file_note(entry['path'], folder)}",
        f"{stand} cells to stand on, {exits} exit{'' if exits == 1 else 's'}",
        "scene tags: " + (", ".join(grid.get("tags") or []) or "none"),
    ]
    fresh = [f"{c['name']} (was {R.fmt_cell(R.position(c))})" for c in chars if R.position(c) is not None]
    if fresh:
        info.append("Placed fresh: " + ", ".join(fresh))
    head = "\n".join(info)
    legend = legend_text(grid, [], None, {}, cols, tileset=tileset)
    spare = rows - text_lines(head, cols) - (text_lines(legend.plain, cols) if legend.plain else 0)
    out = Text(head + "\n", end="")
    if spare >= 1:
        drawn, _ = overview_text(grid, [], cols=cols, rows=spare, tileset=tileset)
        out.append_text(drawn)
        out.append("\n")
    out.append_text(legend)
    out.rstrip()
    return out


SCENARIO_EXCLUSIVE = "--scenario sets the map, the cells and the creatures"


def find_scenario(arg: str, folder: str | Path) -> str | None:
    """--scenario PATH|NAME: a file, else a scenario of `folder` whose file stem or `name` matches (any case)."""
    return R.find_scenario(arg, folder)


def scenario_setup(
    session: R.Session,
    sc: dict,
    slot_files: Iterable[str],
    creature_dir: str | Path,
    grid: dict,
    *,
    sides: dict | None = None,
    lethal: dict | None = None,
    auto: Iterable[str] = (),
    env: str = "",
) -> tuple[list[dict], dict, dict, set, dict, str, str | None, list[str], dict]:
    """Everything a scenario (R.load_scenario()) puts in place, in the fight of `session`.

    Everything a scenario (R.load_scenario()) puts in place, in the fight of `session` (R.open_fight(creature_dir), a
    new folder, so everyone is fresh): the preset sheets and the slot sheets loaded, each preset creature spawned into
    `creature_dir` in file order, presets and slots with `at` on their cells, slots with a zone in it (nearest its
    centre first: the zone becomes their side's), the objects on their cells, then one save. Sides, lethality and
    AI from the presets and slots, `sides` / `lethal` / `auto` (the command line's, each fighter a name or an id; one
    that names nobody is left out) on top; the scene tags are the scenario's plus `env`. Returns (chars, sides, lethal,
    auto, zones, env, map_path, intro, refs), every fighter by id, `refs` the presets' ids -> the fighters' ids
    (objectives call them by preset id). ValueError when a cell can't be used or two fighters share a name or an id.
    """
    session.adopt_map(grid)  # the fight's cells are saved for the scenario's map
    slot_sheets = [R.load(f) for f in slot_files]
    taken = [c["name"] for c in slot_sheets] + preset_names(sc)
    zones = {}
    sheets, placed, refs = _setup_chars(sc, slot_sheets, creature_dir, taken)
    names = [c["name"] for c in sheets]
    if len(set(names)) != len(names):
        dup = next(n for n in names if names.count(n) > 1)
        msg = f"{dup} is already in the scene"
        raise ValueError(msg)
    if err := R.check_scene(sheets):
        raise ValueError(err)
    entry_of = {id(c): e for c, e in placed}  # a preset's own pack (or what a peaceful place remembers) at join
    live = {R.fid(c): session.join(c, R.preset_status(c, entry_of[id(c)])) for c in sheets}
    chars = list(live.values())
    placed = [(live[R.fid(c)], e) for c, e in placed]
    out_sides, out_lethal, out_auto = _setup_entries(session, placed)
    _setup_zones(session, placed, chars, grid, zones)
    for o in sc["objects"]:
        session.spawn_object(o["name"], 1, o["at"], R.object_overrides(o))
    out_sides.update(by_fighter(chars, sides or {}))
    out_lethal.update(by_fighter(chars, lethal or {}))
    out_auto |= set(by_fighter(chars, dict.fromkeys(auto)))
    tags = list(dict.fromkeys([*sc["tags"], *(t.strip() for t in env.split(",") if t.strip())]))
    intro = [f"Scenario: {sc['name']}"] + ([sc["briefing"]] if sc.get("briefing") else [])
    return chars, out_sides, out_lethal, out_auto, zones, ",".join(tags), sc["map_path"], intro, refs


def by_fighter(chars: Iterable[dict], named: dict) -> dict:
    """`named` ({a fighter's name or id: value}, from a command line) keyed by fighter id; unknown ones left out."""
    out = {}
    for n, v in named.items():
        if (c := R.find_fighter(chars, n)) is not None:
            out[R.fid(c)] = v
    return out


def scenario_attitudes(sc: dict, chars: Sequence[dict], attitude: dict | None = None) -> dict:
    """The fight's attitude overrides of a scenario: its presets' `attitude` by fighter id, `attitude` on top.

    `chars` as scenario_setup() returns them (the presets first, in file order); `attitude` the command line's
    ({a fighter's name or id: attitude}; one that names nobody is left out).
    """
    out = {R.fid(c): f["attitude"] for c, f in zip(chars, sc["fighters"], strict=False) if f.get("attitude")}
    out.update(by_fighter(chars, attitude or {}))
    return out


def scenario_goals(sc: dict, chars: Sequence[dict], sides: dict | None = None) -> dict:
    """The fight's goal zones of a scenario (goal-zones), by fighter id: OB.goal_for() of each preset and slot.

    `chars` as scenario_setup() returns them (the presets first, in file order, then the slots'), `sides` the fight's
    sides by fighter id (a fighter not in it: its entry's side).
    """
    objectives = OB.defaults(sc)
    out = {}
    for c, e in zip(chars, [*sc["fighters"], *sc["slots"]], strict=False):
        if goal := OB.goal_for(e, (sides or {}).get(R.fid(c)) or e.get("side"), objectives, fixed=R.fixed(c)):
            out[R.fid(c)] = goal
    return out


def _setup_chars(sc: dict, slot_chars: list[dict], creature_dir: str | Path, taken: list) -> tuple[list, list, dict]:
    """The presets then the slots, for scenario_setup().

    scenario_setup(): the presets (sheets loaded, creatures spawned) then the slots; (chars, placed, refs),
    `placed` each fighter with its scenario entry.
    """
    chars, placed = [], []
    for f in sc["fighters"]:
        if f.get("npc"):  # a world's NPC (npcs.setup()): its own sheet, or one written under its name
            c = R.load(NP.sheet_file(f, creature_dir))
        elif f.get("sheet"):
            c = R.load(f["sheet"])
        else:
            c = R.spawn_creature(f["creature"], creature_dir, taken)[0]
        taken.append(c["name"])
        chars.append(c)
        placed.append((c, f))
    refs = {f["id"]: R.fid(c) for c, f in placed if f.get("id")}
    for c, s in zip(slot_chars, sc["slots"], strict=False):
        chars.append(c)
        placed.append((c, s))
    return chars, placed, refs


def _setup_entries(session: R.Session, placed: list) -> tuple[dict, dict, set]:
    """scenario_setup(): the entries' sides, lethality and AI; those with `at` put on their cells."""
    out_sides, out_lethal, out_auto = {}, {}, set()
    for c, e in placed:
        if e.get("side"):
            out_sides[R.fid(c)] = e["side"]
        if e.get("lethality"):
            out_lethal[R.fid(c)] = e["lethality"]
        if e.get("auto"):
            out_auto.add(R.fid(c))
        if e.get("at") is not None:
            session.place(c, e["at"])
    return out_sides, out_lethal, out_auto


def _setup_zones(session: R.Session, placed: list, chars: list[dict], grid: dict, zones: dict) -> None:
    """scenario_setup(): the entries with a zone placed in it (PO.place_in_zones(), the rule a playout follows)."""
    PO.place_in_zones(placed, chars, grid, zones, session.place)


def _scenario_pairs(p: argparse.ArgumentParser, args: argparse.Namespace) -> dict:
    """run_scenario(): --side, --lethality and --attitude as {"sides": {name: side}, "lethal": {name: level}, ...}."""
    pairs = {}
    for raw, out_, check, what in (
        (args.side, pairs.setdefault("sides", {}), None, "side"),
        (args.lethality, pairs.setdefault("lethal", {}), AI.LETHALITY, "lethality"),
        (args.attitude, pairs.setdefault("attitude", {}), AI.ATTITUDES, "attitude"),
    ):
        for item in raw:
            name, eq, value = item.partition("=")
            if not eq:
                p.error(f"{item!r}: expected NAME=VALUE with the name of a fighter in this fight")
            if check and value not in check:
                p.error(f"{item!r}: {what} must be one of {', '.join(check)}")
            out_[name] = value.strip()
    return pairs


def delay_arg(text: str) -> float:
    """--delay: a finite number of seconds >= 0."""
    try:
        value = float(text)
    except ValueError as err:
        msg = f"{text!r} is not a number"
        raise argparse.ArgumentTypeError(msg) from err
    if not math.isfinite(value) or value < 0:
        msg = "must be a finite number >= 0"
        raise argparse.ArgumentTypeError(msg)
    return value


def motion_speed_arg(text: str) -> float:
    """--motion-speed: a positive finite number (the motion speed, MOTION_SPEEDS' rungs or any other)."""
    try:
        value = float(text)
    except ValueError as err:
        msg = f"{text!r} is not a number"
        raise argparse.ArgumentTypeError(msg) from err
    if not math.isfinite(value) or value <= 0:
        msg = "must be a positive finite number"
        raise argparse.ArgumentTypeError(msg)
    return value


def unknown_entries(session: R.Session, chars: list[dict], folder: str | Path) -> list[str]:
    """The ids the open fight's state records that match no sheet.

    The ids the open fight's state records that match no sheet: neither one loaded nor one in a folder the roster
    offers (the loaded sheets' folders and the fight's own, where a fighter who fled still has theirs).
    """
    ids = {R.fid(c) for c in chars}
    dirs = {Path(c["_path"]).resolve().parent for c in chars} | {Path(folder).resolve()}
    for d in dirs:
        ids |= {f.stem for f in sheet_files(d)}
    return sorted(i for i in session.state.fighters if i not in ids)


def sheet_files(folder: str | Path) -> list[Path]:
    """The .json files of a folder the roster offers sheets from, path order, hidden ones skipped.

    The fighters folder (R.FIGHTERS_PATH) and its subfolders are read with their subfolders (R.data_files()), so a
    sheet the editor moved into a folder is still offered; any other folder (a fight's own) only its own files.
    """
    if isinstance(folder, SET.Layers):  # a setting's fighters: its merged view
        try:
            return R.data_files(folder)
        except SystemExit:
            return []
    folder = Path(folder)
    if not folder.is_dir():
        return []
    if folder.resolve().is_relative_to(Path(R.FIGHTERS_PATH).resolve()):
        return R.data_files(folder)
    return sorted(f for f in folder.glob("*.json") if not f.name.startswith("."))


def _resume_settings(args: argparse.Namespace) -> dict:
    """main() with --resume: the fight's settings; args.files becomes its sheets still there, then the given ones."""
    saved = load_settings(args.resume)
    found = []
    for f in saved["sheets"]:
        # the folder may have moved: try the sheet next to the settings, then by name in the fighters folder
        # (a fight recorded before the sheets moved to a fighters folder finds them there), then a uuid-named sheet
        # anywhere under it (moved into a subfolder)
        alt = next(
            (str(a) for a in (Path(args.resume) / Path(f).name, Path(args.fighters) / Path(f).name) if a.is_file()),
            None,
        ) or (str(moved) if (moved := FN.find_moved(f, args.fighters)) else None)
        if Path(f).exists() or alt:
            found.append(f if Path(f).exists() else alt)
        else:
            print(f"--resume: {f} is gone, going on without it", file=sys.stderr)  # noqa: T201  main() reports on stderr, as in fight.py
    known = {os.path.abspath(f) for f in found}  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
    args.files = found + [f for f in args.files if os.path.abspath(f) not in known]  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
    return saved


def fight_log_path(folder: Path) -> Path:
    """The log of the fight in `folder` (LOG_FILE in it), an older fight's log moved in first.

    An older fight kept its log beside the folder as `<folder>.txt`: when only that one exists it is moved into the
    folder, so the resumed fight appends to it; with both, the old one is left where it is (the log notes it).
    """
    path = folder / LOG_FILE
    old = old_log(path)
    if old.exists() and not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        old.replace(path)
    return path


def new_fight_folder(logs: str | Path) -> Path:
    """A new fight's folder under `logs`: `<date>_<time>`, made unique.

    `_2`, `_3` ... go after the name when that folder exists (two fights started from the start menu within a second).
    """
    stamp = f"{dt.datetime.now().astimezone():%Y-%m-%d_%H%M%S}"
    folder, n = Path(logs) / stamp, 2
    while folder.exists():
        folder, n = Path(logs) / f"{stamp}_{n}", n + 1
    return folder


def _open_main_fight(args: argparse.Namespace, grid: dict | None = None) -> R.Session:
    """main(): the fight's folder (a new one, or --resume's) opened on `grid`, --reset applied; its session."""
    # the fight's folder: its log, its state and its spawned creatures
    creature_dir = new_fight_folder(args.logs)
    if args.resume:  # the same folder, with its log
        creature_dir = Path(args.resume)
        args.logs = str(creature_dir.parent)
    session = R.open_fight(creature_dir, grid, args.files)  # a new folder has no state: a new fight is fresh
    if args.reset and args.resume:  # everyone back to their starting status, nothing on the ground, every trap live
        session.reset(list(session.state.fighters))
    elif args.reset:
        print("--reset: a new fight always starts fresh (it only means something with --resume)", file=sys.stderr)  # noqa: T201  main() reports on stderr, as in fight.py
    return session


def _main_sheets(p: argparse.ArgumentParser, args: argparse.Namespace) -> list[dict]:
    """main(): the sheets loaded and checked (before anything is written); a saved fight may be down to one."""
    sheets = [R.load(f) for f in args.files]
    if len({c["name"] for c in sheets}) != len(sheets):
        p.error("character names must be unique")
    if err := R.check_scene(sheets):
        p.error(err)
    templates = [R.creature_template(cid) for cid in args.creature]  # unknown id: exits with the known ones
    if (
        not args.resume and sum(not R.fixed(c) for c in sheets + templates) < MIN_FIGHTERS
    ):  # a trap doesn't make a fight
        p.error("need at least two characters")
    return sheets


def _main_chars(
    p: argparse.ArgumentParser, args: argparse.Namespace, session: R.Session, sheets: list[dict]
) -> list[dict]:
    """main(): the sheets joined and the creatures spawned and joined, checked for a fight that can start.

    A resumed one may be over already: it opens at its end (FightLogic.after_placement()).
    """
    creature_dir = session.folder
    chars = [session.join(c) for c in sheets]
    if args.resume:
        for i in unknown_entries(session, chars, creature_dir):
            print(f"{R.STATE}: no sheet for {i} (deleted?), its entry is kept", file=sys.stderr)  # noqa: T201  main() reports on stderr, as in fight.py
    for cid in args.creature:
        chars += [session.join(c) for c in R.spawn_creature(cid, creature_dir, [c["name"] for c in chars])]
    if not args.resume and (
        sum(not R.dead(c) and not R.fixed(c) for c in chars) < MIN_FIGHTERS
        or not any(standing(c) and not R.fixed(c) for c in chars)
    ):
        p.error("the fight would be over at once: fewer than two characters alive, or nobody standing")
    return chars


def _main_pairs(
    p: argparse.ArgumentParser, args: argparse.Namespace, saved: dict, chars: list[dict]
) -> tuple[dict, dict, dict]:
    """main(): the sides, lethality and attitudes (by fighter id), saved ones overridden by the command line's."""
    sides = dict(chars[0].session.state.sides)  # the fight state's own
    lethal = dict(saved["lethal"])
    ids = {R.fid(c) for c in chars}
    attitudes = {i: v for i, v in saved.get("attitude", {}).items() if i in ids}
    for raw, out_, check, what in (
        (args.side, sides, None, "side"),
        (args.lethality, lethal, AI.LETHALITY, "lethality"),
        (args.attitude, attitudes, AI.ATTITUDES, "attitude"),
    ):
        for item in raw:
            name, _, value = item.partition("=")
            if not _ or (c := R.find_fighter(chars, name)) is None:
                p.error(f"{item!r}: expected NAME=VALUE with the name of a fighter in this fight")
            if check and value not in check:
                p.error(f"{item!r}: {what} must be one of {', '.join(check)}")
            out_[R.fid(c)] = value.strip()
    return sides, lethal, attitudes


def _main_map(p: argparse.ArgumentParser, args: argparse.Namespace, saved: dict) -> tuple[str | None, list | None]:
    """main(): the map's path (None: the default arena) and the map picker's catalog (None: no picker)."""
    map_path = os.path.abspath(args.map) if args.map else saved["map"]  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
    if map_path and not args.map and (moved := FN.find_moved(map_path, args.maps)) is not None:
        map_path = str(moved)  # itself, or a uuid-named map moved into a subfolder of the maps folder
    if map_path and not args.map and not Path(map_path).exists():
        print(f"--resume: the map {map_path} is gone, going on in the default arena", file=sys.stderr)  # noqa: T201  main() reports on stderr, as in fight.py
        map_path = None
    catalog = None  # the map picker's maps: a fresh fight with no map and no cells given
    if not (args.map or args.resume or args.place or args.zone):
        try:
            found = R.map_catalog(args.maps)
        except SystemExit as e:
            p.error(f"--maps: {e}")
        usable = [m for m in found if m["grid"] is not None]
        if not usable:
            p.error(f"no usable map in {args.maps}" + "".join(f"\n  {m['error']}" for m in found))
        if len(usable) == 1:
            path = usable[0]["path"]
            map_path = None if os.path.abspath(path) == os.path.abspath(R.default_map_path()) else os.path.abspath(path)  # noqa: PTH100  abspath: the user's spelling, `..` collapsed, no symlink followed
        else:
            catalog = found
    return map_path, catalog


def _main_zones(
    p: argparse.ArgumentParser, args: argparse.Namespace, saved: dict, grid: dict, *, chars: list[dict], sides: dict
) -> dict:
    """main(): the deploy zones, the resumed fight's that still fit, then --zone's."""
    zones = {}
    for side, written in saved["zones"].items():  # a resumed fight's zones, unless the map changed under them
        rect = zone_on(written, grid)
        if rect is not None and zone_problem(side, rect, grid, [], sides) is None:
            zones[side] = rect
        else:
            print(f"--resume: the {side} zone doesn't fit {grid['name']}, going on without it", file=sys.stderr)  # noqa: T201  main() reports on stderr, as in fight.py
    for item in args.zone:  # given ones win, side by side
        try:
            side, rect = parse_zone(item)
            rect = R.zone_to_cells(rect, grid)
        except ValueError as e:
            p.error(f"--zone {item!r}: {e}")
        if why := zone_problem(side, rect, grid, chars, sides):
            p.error(f"--zone {item!r}: {why}")
        zones[side] = rect
    return zones


def zone_on(rect: Sequence[int], grid: dict) -> tuple | None:
    """A zone as written (a 5th number its level) as cells of `grid` (R.zone_to_cells()); None for a missing level."""
    try:
        return R.zone_to_cells(rect, grid)
    except ValueError:
        return None


def _main_place(p: argparse.ArgumentParser, args: argparse.Namespace, chars: list[dict], grid: dict) -> None:
    """main(): --place's fighters (a name or an id) put on their cells (and saved)."""
    session = chars[0].session
    for item in args.place:
        name, _, cell = item.partition("=")
        if not _ or (c := R.find_fighter(chars, name)) is None:
            p.error(f"--place {item!r}: expected NAME=X,Y with the name of a fighter in this fight")
        try:
            session.place(c, R.parse_cell(cell, grid))
        except (SystemExit, ValueError) as e:
            p.error(f"--place {item!r}: {e}")


def has_target(args: argparse.Namespace) -> bool:
    """What to play is given: sheets, a creature, --resume, --scenario, --tournament, --campaign, --world."""
    return bool(
        args.files or args.creature or args.resume or args.scenario or args.tournament or args.campaign or args.world
    )


def _scenario_state(session: R.Session, saved: dict, *, reset: bool = False) -> dict:
    """main(): the scenario progress a fight goes on with.

    The fight state's; else, for a fight saved before it moved there, its settings' (the round alone for a fight with
    no scenario); a new one after --reset.
    """
    if session.state.scenario is not None:
        return dict(session.state.scenario)
    return {"round": 1} if reset else saved["scenario_state"] or {"round": saved["round"]}


# ---------------------------------------------------------------------------- the setup: what FightApp is built with


@dataclass
class FightSetup:
    """The arguments a fight screen is built with (FightApp's, FightPresenter's), Textual-free.

    A mapping too, so `FightApp(**setup)` builds the app: the first five are FightApp's positional arguments, given
    by keyword. `delay` None is the fight screen's default (`DELAY`, read where the screen is built, so a test that
    patches it is heard); `motion_speed` None is 1.
    """

    chars: list[dict]
    env: str
    seed: int | None
    log_path: Path | None = None
    creature_dir: Path | None = None
    sides: dict | None = None
    lethal: dict | None = None
    attitudes: dict | None = None
    goals: dict | None = None
    auto: Iterable[str] | None = None
    delay: float | None = None
    motion_speed: float | None = None
    map_path: str | None = None
    placement: bool = False
    zones: dict | None = None
    maps: list | None = None
    maps_folder: str | None = None
    tiles: str | None = None
    motion: bool = False
    variety: bool = True
    callouts: bool = False
    fold_blocked: bool = False
    intro: list[str] | None = None
    scenario: str | None = None
    scenario_name: str | None = None
    objectives: list | None = None
    waves: list | None = None
    scenario_state: dict | None = None

    def keys(self) -> list[str]:
        """The arguments' names (a mapping's keys: `**setup`)."""
        return [f.name for f in fields(self)]

    def __getitem__(self, name: str) -> object:
        """The argument `name`."""
        return getattr(self, name)


def default_settings() -> dict:
    """The settings of a fresh fight (what load_settings() gives back for a resumed one); delay None: the default."""
    return {
        "sheets": [],
        "sides": {},
        "lethal": {},
        "attitude": {},
        "goal": {},
        "env": "",
        "auto": [],
        "delay": None,
        "motion_speed": None,
        "map": None,
        "zones": {},
        "scenario": None,
        "scenario_name": None,
        "objectives": None,
        "waves": [],
        "scenario_state": None,
        "round": 1,
    }


def fight_setup(p: argparse.ArgumentParser, args: argparse.Namespace) -> FightSetup:
    """A fight of the sheets and creatures given, or the fight in --resume's folder (its folder opened); p.error()s."""
    saved = default_settings()
    if args.resume:
        saved = _resume_settings(args)
    given = len(args.files) + len(args.creature)
    if args.resume and not given:
        p.error("nobody is left in that fight")
    if not args.resume and given < MIN_FIGHTERS:
        p.error("need at least two characters")
    map_path, catalog = _main_map(p, args, saved)
    grid = R.load_map(map_path)
    sheets = _main_sheets(p, args)
    session = _open_main_fight(args, grid)
    creature_dir = session.folder
    chars = _main_chars(p, args, session, sheets)
    log_path = None if args.no_log else fight_log_path(creature_dir)
    sides, lethal, attitudes = _main_pairs(p, args, saved, chars)
    ids = {R.fid(c) for c in chars}
    goals = {i: z for i, z in saved.get("goal", {}).items() if i in ids}  # a scenario's, kept by the fight
    for name in args.auto:
        if R.find_fighter(chars, name) is None:
            p.error(f"--auto {name!r}: not the name of a fighter in this fight")
    # a saved fighter no longer here is dropped
    auto = {n for n in saved["auto"] if n in ids} | set(by_fighter(chars, dict.fromkeys(args.auto)))
    zones = _main_zones(p, args, saved, grid, chars=chars, sides=sides)
    _main_place(p, args, chars, grid)
    return FightSetup(
        chars,
        args.env or ",".join(sorted(session.state.env)),
        args.seed,
        log_path,
        creature_dir,
        sides=sides,
        lethal=lethal,
        attitudes=attitudes,
        goals=goals,
        auto=auto,
        delay=saved["delay"] if args.delay is None else args.delay,
        motion_speed=saved["motion_speed"] if getattr(args, "motion_speed", None) is None else args.motion_speed,
        map_path=map_path,
        placement=not args.auto_place,
        zones=zones,
        maps=catalog,
        maps_folder=args.maps,
        tiles=args.tiles,
        motion=args.motion == "on",
        callouts=args.callouts == "on",
        fold_blocked=True,
        scenario=saved["scenario"],
        scenario_name=saved["scenario_name"],
        objectives=saved["objectives"],
        waves=saved["waves"],
        scenario_state=_scenario_state(session, saved, reset=args.reset),
    )


def scenario_file(p: argparse.ArgumentParser, args: argparse.Namespace) -> str:
    """--scenario: the file found (a path or a name in --scenarios), loaded and linted; p.error()s."""
    if args.resume or args.map or args.place or args.zone or args.creature:
        p.error(SCENARIO_EXCLUSIVE)
    path = find_scenario(args.scenario, args.scenarios)
    if path is None:
        p.error(f"--scenario {args.scenario!r}: no such file, nor a scenario of that name in {args.scenarios}")
    try:
        R.load_scenario(path)
    except SystemExit as e:
        p.error(f"--scenario: {e}")
    errors, _ = lint_scenario_file(path, warn=False)
    if errors:
        p.error(f"--scenario {args.scenario!r}:" + "".join(f"\n  {e}" for e in errors))
    return path


def scenario_given(p: argparse.ArgumentParser, path: str, files: list[str]) -> dict:
    """The scenario at `path` loaded, `files` (the slot sheets given) checked against it; p.error()s."""
    sc = R.load_scenario(path)
    if len(files) > len(sc["slots"]):
        p.error(f"the scenario has {len(sc['slots'])} slots")
    presets = set(preset_names(sc))
    names = [sheet_name(f) for f in files]
    for f, n in zip(files, names, strict=True):
        if n is None:
            R.load(f)  # says why
        if n in presets or names.count(n) > 1:
            p.error(f"{n} is already in the scene")
    return sc


def scenario_fight_setup(
    p: argparse.ArgumentParser, args: argparse.Namespace, sc: dict, files: list[str]
) -> FightSetup:
    """The fight of scenario `sc` with its slots filled by `files`: its folder opened, scenario_setup(); p.error()s."""
    pairs = _scenario_pairs(p, args)
    creature_dir = new_fight_folder(args.logs)
    grid = R.load_map(sc["map_path"])
    session = R.open_fight(creature_dir, grid)
    try:
        chars, sides, lethal, auto, zones, env, map_path, intro, refs = scenario_setup(
            session,
            sc,
            files,
            creature_dir,
            grid,
            sides=pairs["sides"],
            lethal=pairs["lethal"],
            auto=args.auto,
            env=args.env,
        )
    except ValueError as e:
        p.error(f"--scenario: {e}")
    for name in [*pairs["sides"], *pairs["lethal"], *pairs["attitude"], *args.auto]:
        if R.find_fighter(chars, name) is None:
            p.error(f"{name!r}: not the name of a fighter in this fight")
    attitudes = scenario_attitudes(sc, chars, pairs["attitude"])
    goals = scenario_goals(sc, chars, sides)
    log_path = None if args.no_log else creature_dir / LOG_FILE
    return FightSetup(
        chars,
        env,
        args.seed,
        log_path,
        creature_dir,
        sides=sides,
        lethal=lethal,
        attitudes=attitudes,
        goals=goals,
        auto=auto,
        delay=args.delay,
        motion_speed=getattr(args, "motion_speed", None),  # a command line built by hand may have none
        map_path=map_path,
        placement=not args.auto_place,
        zones=zones,
        tiles=args.tiles,
        motion=args.motion == "on",
        callouts=args.callouts == "on",
        fold_blocked=True,
        intro=intro,
        scenario=sc["path"],
        scenario_name=sc["name"],
        objectives=OB.defaults(sc),
        waves=sc["waves"],
        scenario_state={"refs": refs},
    )


def picker_problem(args: argparse.Namespace) -> str | None:
    """The start menu's New scenario: the picker's entries set (args.entries); why none is usable, or None."""
    args.entries, problem = picker_scenarios(args.scenarios)
    return problem


def run_kind(args: argparse.Namespace) -> str | None:
    """A tournament's or a campaign's run (`--tournament`, `--campaign`, `--resume` of their folder): which, or None."""
    if getattr(args, "campaign", None) or (args.resume and (Path(args.resume) / C.STATE_FILE).is_file()):
        return "campaign"
    if getattr(args, "tournament", None) or (args.resume and (Path(args.resume) / T.STATE_FILE).is_file()):
        return "tournament"
    return None


@dataclass
class SlotsToFill:
    """`fight --web --scenario` with fewer sheets than slots: the slot screen first, then the fight (loop.py's)."""

    p: argparse.ArgumentParser
    args: argparse.Namespace
    sc: dict
    files: list[str]


def web_setup(p: argparse.ArgumentParser, args: argparse.Namespace) -> FightSetup | SlotsToFill:
    """The fight `fight --web` plays from its command line (sheets, --creature, --resume, --scenario).

    A scenario whose slots the sheets given don't fill: its slot screen first (SlotsToFill).
    """
    if args.scenario:
        sc = scenario_given(p, scenario_file(p, args), list(args.files))
        if len(args.files) < len(sc["slots"]):
            return SlotsToFill(p, args, sc, list(args.files))
        return scenario_fight_setup(p, args, sc, list(args.files))
    return fight_setup(p, args)
