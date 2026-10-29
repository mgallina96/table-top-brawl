#!/usr/bin/env python3
"""Brawl action resolver.

Resolves ONE action between characters stored as <char_name>.json files (definitions only),
saves their current status in the fight's state (--fight DIR, default data/logs/cli/: fight.state)
and prints the outcome as JSON.
It never decides when a fight ends: it only reports flags (down, dead, back_up, wants_to_yield, ...).

Commands (uv run fights-resolve COMMAND ...)
  act      ATTACKER.json ACTION_ID [DEFENDER.json] [--with OTHER.json ...] [--env wall,blinding] [--object NAME|JSON] [--seed N] [--dry-run] [--force]
  pool                                                     list objects lying on the ground (dropped, not held)
  objects                                                  list the common objects (data/common/objects/)
  spawn    NAME [-n COUNT]                                 add instance(s) of a common object to the pool
  options  ATTACKER.json [DEFENDER.json] [--with OTHER.json ...] [--env ...]   list actions usable right now
  range    A.json B.json apart|striking|clinch [--with ...]  set distance between two characters (places them to match)
  place    FILE.json X,Y [--with OTHER.json ...]           put a character on a cell of the map
  initiative FILE.json [FILE.json ...] [--seed N]          roll d10 + initiative, print turn order
  upkeep   FILE.json                                       skip a down character's turn (bleeding and timers still tick)
  reset    FILE.json [FILE.json ...]                       back to the starting status; empties the ground
  status   FILE.json [FILE.json ...]                       print current status

Actions: every character can use the common pool in data/common/actions/ (or
--common PATH) plus the actions in their own sheet. Legality (stats, range, stamina, conditions,
scene) is checked here. data/common/actions/, objects/ and creatures/ are folders: every
.json file in them or their subfolders is loaded, whatever its name, and holds an "actions",
"objects" or "creatures" list.

Object pool: whatever a character drops (knocked down, disarmed, thrown, falls prone) lands in
a shared pool kept in the fight's state (the "ground" of fight.state), available to anyone.
Items are {"name", "tags"}; equal items may repeat. A pick-up action takes `--object NAME` to
grab one from the pool, or `--object '{"name": ..., "tags": [...]}'` for a new scene object.
Held objects are never in the pool; broken ones are gone.

One `act` call = the attacker's whole turn: stances cleared and +1 stamina at the start, then the
move (`--to X,Y`, free, up to the fighter's speed), then the action; condition timers and bleeding
applied at the end.

Grid: fighters stand on the cells of a map (`--map PATH`, default data/maps/arena.json; (0, 0) is the
top-left cell). Distance is derived from the cells: next to each other = striking (or clinch, a
relation between adjacent fighters), two cells or more = apart.
"""  # noqa: E501  --help prints this docstring as written

from __future__ import annotations

import argparse
import copy
import heapq
import json
import math
import os
import re
import sys
import tempfile
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from fractions import Fraction
from functools import lru_cache, cache
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from fights.engine import filenames as FN
from fights.engine import dice as D
from fights.engine import paths, schema
from fights.engine.state import Command, Defs, Fighter, FightState, Library, Scene, Traps, copy_ground, copy_status
from fights.engine.vocab import (  # re-exported: R.STATS, R.CONDITIONS, ...
    CATEGORIES,
    COMPEL_FALLBACKS,
    COMPEL_TARGETS,
    COND_LISTS,
    CONDITIONS,
    CREATURE_TYPES,
    DIRECTIONS,
    LETHALITY,
    MOVES,
    RANGES,
    SPEED,
    STAT_MAX,
    STAT_MIN,
    STATS,
    STYLES,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Iterator, Sequence

    from fights.engine.session import Session

COMMON_PATH = paths.COMMON_ACTIONS  # folders of JSON files (any names, any subfolders), or a single file
COMMON_OBJECTS_PATH = paths.COMMON_OBJECTS
COMMON_CREATURES_PATH = paths.COMMON_CREATURES
STATE = "fight.state"  # in a fight's folder: {"version": 3, "seq", "fighters": {id: status}, "present", "ground", ...}
STATE_VERSION = 3  # fight.state's version; older ones (by id, by name, none at all) are migrated on read
CLI_FIGHT = paths.LOGS / "cli"  # the CLI's standing scratch fight (--fight)
# traps (cell effects with `once`, legend entries with `hidden`) are the fight state's (`Traps`): `spent` holds
# (x, y, i) for the i-th effect of the cell's entry once it fired there, `revealed` the hidden cells set off
NO_TRAPS: dict = {"spent": frozenset(), "revealed": frozenset()}  # a room nothing has fired in
_SEEN_TRAPS: ContextVar = ContextVar("_SEEN_TRAPS", default=None)  # the traps narration and the map look at
_DISPLAY: dict = {"map": None}  # the map of the session opened last: where fight_map() says cells (display only)
THROW_RANGE = 6  # cells a thrown object reaches; a range_mod's "far" key starts at this distance
CRIT_MARGIN = 5  # an attack beating the defence by this much (or more) is a critical hit
DAZE_MARGIN = 3  # a heavy held object (not a ranged one) hitting by this much (or more) dazes
NERVE_DC = 8  # the default DC of a nerve check: the yield check, a compulsion's resist

# damage in one hit that wakes a character from the condition (an early wake-up leaves them dazed)
WAKE_DAMAGE = {"unconscious": 4}
STANCES = {"guarding": {"strike", "improvised", "dirty"}, "bracing": {"grapple", "movement"}}
BEAT_COND = {
    "dazed": "is dazed",
    "winded": "is winded",
    "off_balance": "is off balance",
    "blinded": "can't see",
    "rattled": "is rattled",
    "cornered": "is backed against the wall",
    "prone": "is on the ground",
    "down": "is down",
    "unconscious": "is out cold",
    "wounded": "is badly wounded",
    "bleeding": "is bleeding",
    "pinned": "is pinned down",
    "compelled": "is compelled",
    "guarding": "covers up",
    "bracing": "braces",
    "bolstered": "is bolstered",
    "slowed": "is slowed",
    "rooted": "is rooted to the spot",
    "hastened": "is quick on their feet",
}


# --------------------------------------------------------------------------- io


def fresh_status(c: dict) -> dict:
    """A copy of the sheet's starting status, as a fight starts it: not placed yet, nowhere fallen."""
    s = copy.deepcopy(c["starting_status"])
    s.pop("position", None)
    s.pop("died_at", None)
    return s


def fid(c: dict) -> str:
    """The fighter's id: the stem of the sheet file it was loaded from (load()), or the one a builder gave it.

    Every reference to a fighter in a fight's state, an outcome or a map keyed by fighter is this id; the name is
    display only. A KeyError when the sheet has none: no fallback to the name, which would hide a missed site.
    """
    return c["_id"]


def load(path: str) -> dict:
    """A character sheet: a definition, validated, with its id (`_id`: the file's stem) and `_path`.

    A fighter's status in a fight is the fight's (`FightState.fighters`, joined by `Session.join()`); a
    `current_status` left in the file is dropped (leftover_status() reads it for the migration of an old fight).
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if err := schema.load_error(data):
        msg = f"{path}: {err}"
        raise SystemExit(msg)
    data.pop("current_status", None)
    data["_id"] = Path(path).stem
    data["_path"] = path
    return data


def leftover_status(path: str | Path) -> dict | None:
    """The `current_status` a sheet file still carries from before fight states, else None."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    left = data.get("current_status") if isinstance(data, dict) else None
    return left if isinstance(left, dict) else None


def check_scene(chars: Sequence[dict]) -> str | None:
    """Why these fighters can't share a scene (two with the same id, or the same name), or None."""
    by_id: dict[str, dict] = {}
    for c in chars:
        if (other := by_id.get(fid(c))) is not None and other is not c:
            return (
                f"two fighters have the id {fid(c)!r} ({other.get('_path')}, {c.get('_path')}): "
                "give one a uuid name with fights-uuid-names"
            )
        by_id[fid(c)] = c
    if len({c["name"] for c in chars}) != len(chars):
        return "the same character was given twice"
    return None


def open_fight(
    folder: str | Path, grid: dict | None = None, sheets: Iterable[str | Path] = (), *, library: Library | None = None
) -> Session:
    """Open the fight whose files live in `folder`: a `Session` (session.open_session()).

    The sheets given are loaded and joined (a fighter the fight's state records has its recorded status, any other
    is fresh). A missing folder is an empty fight, created on its first change.
    """
    from fights.engine import session  # noqa: PLC0415  session imports this module

    return session.open_session(folder, grid, sheets, library=library)


def replay(folder: str | Path) -> Session:
    """Rebuild the fight in `folder` from its command log (session.replay())."""
    from fights.engine import session  # noqa: PLC0415  session imports this module

    return session.replay(folder)


STATUS_REFS = ("pinned_by", "submission_by")  # the status keys that hold one fighter (an id; a name before ids)
SETTINGS_FILE = "fight.settings"  # a fight folder's settings (fight.py's SETTINGS): name_index() reads its sheets


def settings_sheets(folder: Path) -> list[Path]:
    """The sheets a fight folder's `fight.settings` lists, each found as a resume finds it.

    As written, else beside the folder, else moved under FIGHTERS_PATH (a uuid name); a sheet none of them finds is
    left out.
    """
    try:
        data = json.loads((folder / SETTINGS_FILE).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return []
    out = []
    for f in data.get("sheets", []) if isinstance(data, dict) else []:
        if not isinstance(f, str):
            continue
        for p in (Path(f), folder / Path(f).name):
            if p.is_file():
                out.append(p)
                break
        else:
            if (moved := FN.find_moved(f, FIGHTERS_PATH)) is not None:
                out.append(moved)
    return out


def name_index(folder: str | Path, sheets: Iterable[str | Path] = ()) -> dict[str, str]:
    """Display name -> fighter id, to read a fight's files written before ids (first hit wins).

    First the sheets given and those the folder's `fight.settings` lists, then the sheets in the folder itself
    (spawned creatures) and in a `participants/` folder in it or beside it (a tournament's copies), then the sheets of
    FIGHTERS_PATH by name (a name two of them share resolves nothing there).
    """
    folder = Path(folder)
    index: dict[str, str] = {}

    def add(paths: Iterable[Path]) -> None:
        for p in paths:
            if (name := FN.name_of(Path(p))) and name not in index:
                index[name] = Path(p).stem

    add(Path(p) for p in sheets)
    add(settings_sheets(folder))
    for d in (folder, folder / "participants", folder.parent / "participants"):
        if d.is_dir():
            add(sorted(f for f in d.glob("*.json") if not f.name.startswith(".")))
    try:
        files = FN.data_files(FIGHTERS_PATH)
    except SystemExit:
        files = []
    shared: dict[str, list[str]] = {}
    for f in files:
        if name := FN.name_of(f):
            shared.setdefault(name, []).append(f.stem)
    index |= {n: stems[0] for n, stems in shared.items() if len(stems) == 1 and n not in index}
    return index


def status_ids(s: dict, index: dict[str, str]) -> dict:
    """A status written with names, its references to fighters by id (`index`: name -> id; unresolved ones dropped).

    The `range` keys, `pinned_by`, `submission_by`, `submission_hold.by`, `compelled.by` and `compelled.target`; a
    reference nothing resolves goes (a `pinned` condition left behind is cleanup()'s stale pin).
    """
    if not isinstance(s, dict):
        return s
    if isinstance(s.get("range"), dict):
        s["range"] = {index[n]: r for n, r in s["range"].items() if n in index}
    for key in STATUS_REFS:
        if s.get(key) is not None:
            s[key] = index.get(s[key])
    for key, refs in (("submission_hold", ("by",)), ("compelled", ("by", "target"))):
        if isinstance(s.get(key), dict):
            for r in refs:
                if s[key].get(r) is not None:
                    s[key][r] = index.get(s[key][r])
    return s


def migrate_status(status: dict, index: dict[str, str], where: str = STATE) -> dict:
    """A name-keyed fight state's statuses keyed by id (status_ids() inside each).

    A name nothing resolves is dropped, with a line on stderr.
    """
    out = {}
    for name, s in status.items():
        if name not in index:
            print(f"{where}: no sheet named {name!r}; their state is dropped", file=sys.stderr)
            continue
        out[index[name]] = status_ids(s, index)
    return out


def status_cells(s: dict, conv: Callable[..., object], where: object = None, grid: dict | None = None) -> dict:
    """A status with its `position` and `died_at` through `conv` (to_cell() or from_cell(), on `grid`).

    A level the map doesn't have is a SystemExit naming `where` (the file).
    """
    for key in ("position", "died_at"):
        if s.get(key):
            s[key] = list(_convert(conv, s[key], where, grid))
    return s


def object_cells(o: dict, conv: Callable[..., object], where: object = None, grid: dict | None = None) -> dict:
    """A ground object with its `at` through `conv` (status_cells())."""
    if o.get("at"):
        o["at"] = list(_convert(conv, o["at"], where, grid))
    return o


def _convert(conv: Callable[..., object], cell: Sequence[int], where: object, grid: dict | None) -> object:
    try:
        return conv(cell, grid)
    except ValueError as e:
        msg = f"{where}: {e}"
        raise SystemExit(msg) from e


def traps_from(terrain: dict, grid: dict | None) -> Traps:
    """The traps a fight state's `terrain` records ({"spent": [[x, y, i]], "revealed": [[x, y]]}; absent = none).

    On a map with levels a spent effect is [x, y, level, i] and a revealed cell [x, y, level].
    """
    up = leveled(grid)
    return Traps(
        frozenset((*to_cell(x[:-1], grid), x[-1]) if up else tuple(x) for x in terrain.get("spent", [])),
        frozenset(to_cell(x, grid) if up else tuple(x) for x in terrain.get("revealed", [])),
    )


def traps_record(traps: Traps | dict, grid: dict | None) -> dict:
    """The traps as the fight state keeps them (sorted lists; with the level on a map with levels: traps_from())."""
    spent, revealed = (traps["spent"], traps["revealed"]) if isinstance(traps, dict) else traps
    if not leveled(grid):
        return {"spent": [list(x) for x in sorted(spent)], "revealed": [list(x) for x in sorted(revealed)]}
    return {
        "spent": [[*from_cell(x[:2], grid)[:2], level_of(x, grid), x[2]] for x in sorted(spent)],
        "revealed": [[*from_cell(x, grid)[:2], level_of(x, grid)] for x in sorted(revealed)],
    }


def trap_state() -> dict:
    """The trap state narration and the map look at: seen_traps() while it is open, else no trap spent or revealed."""
    return _SEEN_TRAPS.get() or NO_TRAPS


data_files = FN.data_files  # every .json file under a folder, path order, hidden ones skipped (filenames.py)


def load_entries(root: str | Path, key: str, ident: Callable[[dict], object]) -> list[tuple[Path, dict]]:
    """The `key` lists of every file under `root`, merged, each entry with the file it came from.

    The `key` lists of every file under `root` (data_files()), merged, each entry with the file it came from.
    A file is an object with that list; other top-level keys must start with "_" (notes like "_doc"). Two entries
    with the same `ident(entry)` (an id, a name; case doesn't matter) are an error, in the same file or in
    different ones.
    """
    out, seen = [], {}
    for f in data_files(root):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            msg = f"{f}: invalid JSON ({e})"
            raise SystemExit(msg) from e
        if not isinstance(data, dict) or not isinstance(data.get(key), list):
            msg = f"{f}: needs a {key!r} list"
            raise SystemExit(msg)
        if extra := sorted(k for k in data if k != key and not k.startswith("_")):
            msg = f"{f}: unknown top-level keys {extra} (only {key!r} and notes starting with '_')"
            raise SystemExit(msg)
        for entry in data[key]:
            if not isinstance(entry, dict):
                msg = f"{f}: every entry in {key!r} must be an object"
                raise SystemExit(msg)
            k = ident(entry)
            k = k.lower() if isinstance(k, str) else None  # a malformed id is the validator's to report
            if k is not None and k in seen:
                where = f if seen[k] == f else f"{seen[k]} and {f}"
                msg = f"duplicate {k!r} in {where}"
                raise SystemExit(msg)
            seen[k] = f
            out.append((f, entry))
    return out


def checked_entries(
    root: str | Path,
    key: str,
    ident: Callable[[dict], object],
    check: Callable[[dict], str | None],
    label: Callable[[dict], str],
    *,
    source: str | None = None,
) -> list[dict]:
    """The `key` entries under `root` (load_entries()), each checked in turn; a SystemExit names the first bad one.

    With `source`, each entry that passed its check gets it as its "source".
    """
    entries = load_entries(root, key, ident)
    for f, e in entries:
        if err := check(e):
            msg = f"{f}: {label(e)}: {err}"
            raise SystemExit(msg)
        if source is not None:
            e["source"] = source
    return [e for _, e in entries]


_LIBRARIES: dict[tuple, Library] = {}  # the libraries library() handed out, by their folders


def library(
    common: str | Path | None = None, objects: str | Path | None = None, creatures: str | Path | None = None
) -> Library:
    """The `Library` of these folders (default: COMMON_PATH, COMMON_OBJECTS_PATH, COMMON_CREATURES_PATH).

    One per set of folders: asking again gives the same library, with its pools read already (reload_library()
    forgets them).
    """
    key = (
        Path(COMMON_PATH if common is None else common),
        Path(COMMON_OBJECTS_PATH if objects is None else objects),
        Path(COMMON_CREATURES_PATH if creatures is None else creatures),
    )
    if key not in _LIBRARIES:
        _LIBRARIES[key] = Library(*key)
    return _LIBRARIES[key]


def reload_library() -> None:
    """Forget every library read so far: the next one reads the folders again (a file was edited or saved)."""
    _LIBRARIES.clear()


def common_objects() -> list:
    """Templates of the objects a scene can add to the pool (every file under data/common/objects/)."""
    return library().objects


# --------------------------------------------------------------------------- creatures

CREATURE_KEYS = schema.CREATURE_FIELDS


def creature_type(c: dict) -> str:
    """The creature type of `c` (default humanoid)."""
    return c.get("creature_type", "humanoid")


def fixed(c: dict) -> bool:
    """A fixture (a trap, a turret: `fixed: true` on the template or the sheet).

    A fixture (a trap, a turret: `fixed: true` on the template or the sheet): only its own actions, never moves
    and is never moved, can't be grappled or compelled, holds no zone of control, doesn't flank, has no nerve.
    """
    return bool(c.get("fixed"))


def tags(c: dict) -> set:
    """A character's tags (sheets and creature templates may list them: "undead", "armored", "wolf"...)."""
    return set(c.get("tags", []))


def tag_groups(entries: list) -> list[list[str]]:
    """A `*_tags_any` list as OR groups: each entry is a tag, or a list of tags that must all be there."""
    return [[g] if isinstance(g, str) else list(g) for g in entries]


def tags_problem(req: dict, c: dict, who: str, prefix: str) -> str | None:
    """Why `c` fails the action's tag requirements for `prefix`, or None.

    Why `c` fails requires.<prefix>_tags (all of them), <prefix>_tags_any (one entry of it) or
    <prefix>_tags_not (none of them), or None.
    """
    have = tags(c)
    if missing := [t for t in req.get(f"{prefix}_tags", []) if t not in have]:
        return f"{who} is not tagged {', '.join(missing)}"
    if barred := [t for t in req.get(f"{prefix}_tags_not", []) if t in have]:
        return f"{who} is tagged {', '.join(barred)}"
    groups = tag_groups(req.get(f"{prefix}_tags_any", []))
    if groups and not any(all(t in have for t in g) for g in groups):
        return f"{who} needs a tag: " + " / ".join("+".join(g) for g in groups)
    return None


def check_creature(t: dict) -> str | None:
    """Why a creature template (from data/common/creatures/) is malformed (schema.CreatureTemplate), or None."""
    return schema.check_creature(t)


def common_creatures() -> list:
    """Templates of the generic creatures a fight can spawn (every file under data/common/creatures/)."""
    return library().creatures


def creature_template(cid: str) -> dict:
    """The common creature template with id `cid` (SystemExit naming the known ones)."""
    tpl = next((t for t in common_creatures() if t["id"] == cid.lower()), None)
    if not tpl:
        msg = f"no common creature '{cid}' (known: {', '.join(t['id'] for t in common_creatures())})"
        raise SystemExit(msg)
    return tpl


def creature_sheet(tpl: dict, name: str) -> dict:
    """A fresh character sheet for one instance of a creature template, named `name`.

    HP and stamina follow the character builder (18 + 2*END, 10 + END) unless the template sets them. Its id is the
    slug of its name (file_slug()) until it is written and loaded (load(): the file's stem).
    """
    max_hp = tpl.get("hp", 18 + 2 * tpl["stats"]["END"])
    max_st = tpl.get("stamina", 10 + tpl["stats"]["END"])
    status = {
        "hp": max_hp,
        "max_hp": max_hp,
        "stamina": max_st,
        "max_stamina": max_st,
        "conditions": {},
        "holding": None,
        "range": {},
        "pinned_by": None,
        "submission_progress": 0,
        "low_hp_checked": False,
    }
    sheet = {
        "_id": file_slug(name),  # in memory only, like current_status: spawn_creature() writes the sheet without it
        "name": name,
        "creature": tpl["id"],
        "creature_type": creature_type(tpl),
        "description": tpl.get("description", ""),
        "willing_to_yield": tpl.get("willing_to_yield", True),
        "stats": dict(tpl["stats"]),
        "actions": copy.deepcopy(tpl.get("actions", [])),
        "starting_status": status,
    }
    for key in ("initiative", "speed"):
        if key in tpl:
            sheet[key] = tpl[key]
    if tpl.get("tags"):
        sheet["tags"] = list(tpl["tags"])
    for key in ("side", "lethality"):
        if tpl.get(key):
            sheet[key] = tpl[key]
    if fixed(tpl):
        sheet["fixed"] = True
    if tpl.get("notes"):
        sheet["notes"] = tpl["notes"]
    return sheet


def file_slug(name: str) -> str:
    """A file name for `name`: lower case, every run of other characters an underscore."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "creature"


def spawn_creature(cid: str, out_dir: str | Path, taken: Iterable[str] = (), count: int = 1) -> list[dict]:
    """Write `count` new instances of a creature template into out_dir and return them loaded.

    Each instance is a separate character with a unique, numbered name ("Wolf 1", "Wolf 2", ..., even a lone one):
    unique against `taken` (the names already in the fight) and the sheets already in out_dir, so the narrator, the log
    and the roster tell them apart. When the bare template name is already taken (a fight from before numbering), the
    numbers start at 2, so "Wolf" and "Wolf 1" never meet. Each is written to a fresh `<uuid4>.json` (FN.new_path()):
    its id can't meet another sheet's.
    """
    tpl = creature_template(cid)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    names = set(taken)
    for p in out.glob("*.json"):
        with suppress(OSError, ValueError, AttributeError):
            names.add(json.loads(p.read_text(encoding="utf-8")).get("name"))
    made = []
    n = 2 if tpl["name"] in names else 1
    for _ in range(count):
        while True:
            name = f"{tpl['name']} {n}"
            n += 1
            if name not in names:
                break
        path = FN.new_path(out)
        sheet = creature_sheet(tpl, name)
        del sheet["_id"]  # its id is the file's stem
        path.write_text(json.dumps(sheet, indent=2, ensure_ascii=False), encoding="utf-8")
        names.add(name)
        made.append(load(str(path)))
    return made


def spots(grid: dict, count: int = 1, ground: Sequence[dict] = ()) -> list:
    """`count` cells for new objects, nearest the map's centre first.

    `count` cells for new objects: the cells that don't block, nearest the map's centre first, skipping the
    ones an object lies on already (all of them taken: the nearest again).
    """
    cx, cy = (grid["w"] - 1) / 2, (grid["h"] - 1) / 2
    free = sorted(
        (c for c in grid["cells"] if not blocking(grid, c)),
        key=lambda c: ((c[0] - cx) ** 2 + (c[1] - cy) ** 2, c[1], c[0]),
    )
    used = {tuple(o["at"]) for o in ground if o.get("at")}
    out = []
    for _ in range(count):
        cell = next((c for c in free if c not in used), free[0])
        used.add(cell)
        out.append(cell)
    return out


def place_pool(ground: list, grid: dict | None = None, *, missing: bool = True) -> None:
    """Put the objects without a cell, or on a blocking one, on the free cells nearest the centre.

    Objects lying around without a cell (files from before the grid; `missing`), or on one this map blocks, go
    to the free cells nearest the centre.
    """
    grid = grid or default_grid()
    for o in [o for o in ground if (missing and not o.get("at")) or (o.get("at") and blocking(grid, o["at"]))]:
        o.pop("at", None)
        o["at"] = list(spots(grid, 1, ground)[0])


def ground_record(ground: Iterable[dict], grid: dict | None = None) -> list:
    """The ground as the fight state keeps it: each object's `at` as files write a cell (from_cell(), on `grid`)."""
    return [object_cells(o, from_cell, None, grid) for o in copy.deepcopy(list(ground))]


def drop_held(c: dict, at: tuple[int, int] | None = None) -> None:
    """The held object falls to the ground and joins the pool.

    The held object falls to the ground and joins the pool (anyone can grab it): on `at` (a thrown object
    lands on the target's cell), else on the holder's cell.
    """
    s = st(c)
    held = s.get("holding")
    if held:
        o = copy.deepcopy(held)
        cell = at if at is not None else position(c)
        if cell is not None:
            o["at"] = list(cell)
        ground_of(c).append(o)
        s["holding"] = None


def pool_object(name: str, ground: Iterable[dict]) -> dict | None:
    """The first object of `ground` named `name` (any case), or None."""
    return next((o for o in ground if o["name"].lower() == name.lower()), None)


# Objects are {"name", "tags", and optionally "requires": {STAT: min, ...} (all must be met to pick it up),
# "damage": "NdS" (swung; thrown is one die step lower), "damage_stat": "STR" or "STR|TEC" (the better one)}.
DICE_LADDER = (4, 6, 8, 10, 12)
# held_dice() of an object with no `damage`, by its highest requirement: 1d4 up to REQ_LIGHT, 1d6 up to REQ_MEDIUM,
# 1d8 up to HEAVY_STR, then 1d10 (thrown: 1d4 up to REQ_LIGHT, 1d6 up to HEAVY_STR, then 1d8)
REQ_LIGHT = 1
REQ_MEDIUM = 3
HEAVY_STR = 5  # an object requiring this much STR (or more) is heavy


def out_of_reach(actor: dict, o: dict) -> str | None:
    """Why `actor` can't grab `o` from where they stand (it lies more than a cell away), or None.

    An object without a cell, or an actor without one (setups that never placed anyone), is in reach.
    """
    at, p = o.get("at"), position(actor)
    if at is None or p is None or cell_dist(p, at) <= 1:
        return None
    return f"{o['name']} is out of reach"


def obj_unmet(actor: dict, o: dict) -> list:
    """The requirements of `o` that `actor` doesn't meet, in words."""
    return [f"{k} {v} (has {actor['stats'][k]})" for k, v in o.get("requires", {}).items() if actor["stats"][k] < v]


def check_object(o: dict, *, template: bool = False) -> str | None:
    """Validation error for an object definition (schema.GameObject; None = ok). Templates have no cell."""
    return schema.check_object(o, template=template)


def is_heavy(o: dict) -> bool:
    """`o` is heavy: tagged so, or requiring HEAVY_STR or more."""
    return "heavy" in o.get("tags", []) or o.get("requires", {}).get("STR", 0) >= HEAVY_STR


def held_dice(o: dict, *, thrown: bool = False) -> str:
    """Damage dice of a held object: its own `damage`, else from its highest requirement, else the tags."""
    if o.get("damage"):
        n, sides = str(o["damage"]).lower().split("d")
        if thrown and int(sides) in DICE_LADDER:  # a thrown object does one die step less
            sides = DICE_LADDER[max(0, DICE_LADDER.index(int(sides)) - 1)]
        return f"{n}d{sides}"
    req = o.get("requires")
    if req:
        w = max(req.values())
        if thrown:
            return "1d4" if w <= REQ_LIGHT else "1d6" if w <= HEAVY_STR else "1d8"
        return "1d4" if w <= REQ_LIGHT else "1d6" if w <= REQ_MEDIUM else "1d8" if w <= HEAVY_STR else "1d10"
    heavy = "heavy" in o.get("tags", [])
    return ("1d8" if heavy else "1d6") if thrown else ("1d10" if heavy else "1d6")


def common_actions() -> list:
    """The pool every character can use (every file under data/common/actions/)."""
    return library().actions


def all_actions(c: dict) -> list:
    """Common pool + the character's own actions (same id: the character's version wins).

    Common actions whose requires.self_type excludes the character's creature type aren't part of their pool at all.
    Computed once per sheet on the library (Library.pool()).
    """
    lib = c.scene.library if isinstance(c, Fighter) else None
    return (lib or library()).pool(c)


def build_pool(c: dict, common: list) -> list:
    """A sheet's action pool over the `common` actions (Library.pool() keeps the result)."""
    own = {a["id"]: dict(a, source="character") for a in c.get("actions", [])}
    if fixed(c):  # a fixture has its own moves only
        return list(own.values())
    kind = creature_type(c)
    pool = [
        own.pop(a["id"]) if a["id"] in own else a
        for a in common
        if a["id"] in own or kind in a.get("requires", {}).get("self_type", CREATURE_TYPES)
    ]
    return pool + list(own.values())


def out(obj: object) -> None:
    """Print `obj` as indented JSON, its cells as files write them (cells_out(): with the level above the ground)."""
    print(json.dumps(cells_out(obj), indent=2, ensure_ascii=False))


# --------------------------------------------------------------------------- helpers


def copy_fighters(chars: Iterable[Fighter], *, private: bool = True) -> list[Fighter]:
    """Copies of the fighters that the rules may change freely: the statuses copied, the sheets shared.

    With `private` (the default) the copies live in a scene of their own (a copy of the ground and the traps of the
    scene they were in): playing on them touches nothing of the original. Without it they share that scene, for
    judging a command from another cell (why_not_scene()) where nothing is written but their own statuses.
    """
    chars = list(chars)
    if not private:
        return [Fighter(c.sheet, copy_status(st(c)), c.scene) for c in chars]
    scenes: dict[int, Scene] = {}
    out = []
    for c in chars:
        old = c.scene
        new = scenes.get(id(old))
        if new is None:
            new = scenes[id(old)] = Scene(
                ground=copy_ground(old.ground),
                traps={"spent": set(old.traps["spent"]), "revealed": set(old.traps["revealed"])},
            )
            new.hide_unrevealed, new.sides, new.env = old.hide_unrevealed, dict(old.sides), set(old.env)
            new.grid, new.library = old.grid, old.library
        out.append(new.add(c.sheet, copy_status(st(c))))
    return out


def st(c: dict) -> dict:
    """The current status of `c`."""
    if type(c) is Fighter:
        return c._status  # noqa: SLF001  the hot path of every rule
    return c.status


def home_of(c: dict) -> Scene:
    """The scene `c` is in: the ground, the traps and the rest of the working copy the rules play on."""
    return c.scene


def ground_of(c: dict) -> list:
    """The objects on the ground where `c` is."""
    return home_of(c).ground


def traps_of(c: dict) -> dict:
    """The traps' state where `c` is: {"spent": set, "revealed": set}."""
    return home_of(c).traps


@contextmanager
def ai_view(c: dict) -> Iterator[None]:
    """While it is open, the scene `c` is in is seen as the AI sees it: unrevealed hidden cells don't fire."""
    scene = home_of(c)
    outer, scene.hide_unrevealed = scene.hide_unrevealed, True
    try:
        yield
    finally:
        scene.hide_unrevealed = outer


def has(c: dict, cond: str) -> bool:
    """`c` has the condition (down or unconscious count as prone)."""
    conds = st(c)["conditions"]
    return cond in conds or (cond == "prone" and ("down" in conds or "unconscious" in conds))


def dead_status(s: dict) -> bool:
    """A status with HP below -(max_hp/2): dead."""
    return s["hp"] < -s["max_hp"] / 2


def dead(c: dict) -> bool:
    """Dead = HP below -(max_hp/2). Dead characters can't act, be targeted or be healed."""
    return dead_status(st(c))


def can_act(c: dict) -> bool:
    """Alive, above 0 HP and awake. Everyone else skips their turn (upkeep only)."""
    return st(c)["hp"] > 0 and "unconscious" not in st(c)["conditions"]


def knock_down(c: dict, flags: list) -> None:
    """`c` goes down: out of any hold, one knockdown more, down and wounded, dropping what they hold."""
    s = st(c)
    s["conditions"].pop("unconscious", None)  # down supersedes being out cold
    clear_hold(c)
    s["knockdowns"] = s.get("knockdowns", 0) + 1
    s["conditions"]["down"] = None
    s["conditions"]["wounded"] = None
    if s.get("holding"):
        flags.append(f"{c['name']} drops {s['holding']['name']}")
        drop_held(c)
    flags.append(f"{fid(c)}:down")


def settle(c: dict, flags: list, *, was_down: bool, was_dead: bool) -> None:
    """Call after HP dropped: knock down on crossing 0, mark dead on crossing -(max_hp/2)."""
    if dead(c):
        st(c)["conditions"]["down"] = None
        st(c)["conditions"].pop("unconscious", None)
        clear_hold(c)
        if not was_dead:
            flags.append(f"{fid(c)}:dead")
            if st(c).get("holding"):
                flags.append(f"{c['name']} drops {st(c)['holding']['name']}")
                drop_held(c)
    elif st(c)["hp"] <= 0 and not was_down:
        knock_down(c, flags)


def stat(c: dict, spec: str) -> int:
    """The value of `spec` for `c`: the higher of its stats for `STR|AGI`."""
    return max(c["stats"][s] for s in spec.split("|"))


def stat_name(c: dict, spec: str) -> str:
    """The stat of `spec` that counts in stat(): for `STR|AGI` the higher, on a tie the first listed."""
    names = spec.split("|")
    return max(names, key=lambda s: (c["stats"][s], -names.index(s)))


class Roll:
    """A d10 total with its parts, in the order they were added.

    A d10 total with its parts, in the order they were added: `[label, value]` pairs (a term of 0 is left
    out), whose values sum to `total`. The record keeps `parts` beside the total; the log prints them.
    """

    def __init__(self) -> None:
        """An empty roll: total 0, no parts."""
        self.total = 0
        self.parts: list[list] = []

    def add(self, label: str, value: int) -> Roll:
        """Add a term (a value of 0 is left out)."""
        if value:
            self.total += value
            self.parts.append([label, value])
        return self

    def die(self, value: int) -> Roll:
        """The die always shows, whatever it came up."""
        self.total += value
        self.parts.append(["d10", value])
        return self

    def stat(self, c: dict, spec: str) -> Roll:
        """The stat that counted, by name (stat()'s value; a 0 is left out like any other term)."""
        name = stat_name(c, spec)
        return self.add(name, c["stats"][name])

    def extend(self, parts: Iterable[list]) -> Roll:
        """Add every [label, value] term of `parts`."""
        for label, value in parts:
            self.add(label, value)
        return self


def mod_parts(c: dict, which: str) -> list[list]:
    """mods()'s terms by name, for `which` "attack" or "defense".

    mods()'s terms by name, for `which` "attack" or "defense": each condition with its own modifier (in the
    sheet's order; `cornered` left out of defense, as in mods()), `knocked down xN`, `out of stamina` for 0 stamina
    (not `winded`: that is the condition, which can come with it).
    Terms of 0 are left out; the values sum to mods()'s.
    """
    i = 0 if which == "attack" else 1
    parts = [
        [x, CONDITIONS[x][i]] for x in st(c)["conditions"] if CONDITIONS[x][i] and not (i == 1 and x == "cornered")
    ]
    if k := st(c).get("knockdowns", 0):
        parts.append([f"knocked down x{k}", -k])
    if st(c)["stamina"] <= 0:
        parts.append(["out of stamina", -2])
    return parts


def mods(c: dict) -> tuple[int, int]:
    """The modifiers of `c`'s conditions, knockdowns and stamina: (attack, defense)."""
    conds = st(c)["conditions"]
    k = st(c).get("knockdowns", 0)  # each knockdown is a permanent -1 to attack and defense
    atk = sum(CONDITIONS[x][0] for x in conds) - k
    dfn = sum(CONDITIONS[x][1] for x in conds if x != "cornered") - k
    if st(c)["stamina"] <= 0:
        atk, dfn = atk - 2, dfn - 2
    return atk, dfn


def get_range(a: dict, b: dict) -> str:
    """The distance between a and b as `a`'s sheet records it (default apart)."""
    return st(a)["range"].get(fid(b), "apart")


def relate_scene(a: dict, b: dict, r: str) -> None:
    """Write the distance between a and b on both sheets (the `range` cache) without moving anyone.

    Leaving a clinch releases a pin or a submission between the two.
    """
    old = get_range(a, b)
    st(a)["range"][fid(b)] = r
    st(b)["range"][fid(a)] = r
    if old == "clinch" and r != "clinch":
        for x, y in ((a, b), (b, a)):
            if st(x).get("pinned_by") == fid(y):
                release_pin(x)
            elif fid(y) in ((st(x).get("submission_hold") or {}).get("by"), st(x).get("submission_by")):
                clear_hold(x)


def set_range_scene(a: dict, b: dict, r: str, others: Sequence[dict] = (), grid: dict | None = None) -> None:
    """Setup helper: make the distance between a and b `r`, placing them on the map to match.

    Setup helper (tests, the CLI's `range`, balance scenarios, the fight screen's range key): make the distance
    between a and b `r`, placing them on the map to match. Two unplaced fighters: the first goes to the free cell
    two left of the centre of the middle row, the second east of them (distance 1, or APART_SETUP for apart). One
    placed: the other goes to the nearest free cell at that distance. Both placed: clinch <-> striking is only the
    relation; a distance change moves the second one. `others` (the rest of the scene) are avoided and, as far as
    possible, kept at the distance the mover's sheet records; without them, whoever set_range()/place() last put
    on the grid under those names is avoided. The engine itself only moves fighters through move_to() and push().
    """
    for x in (a, b):
        if dead(x):
            msg = f"{x['name']} is dead"
            raise ValueError(msg)
    grid = grid or default_grid()
    anchor, mover = (b, a) if position(a) is None and position(b) is not None else (a, b)
    known = known_cells(anchor, mover, others)
    if position(anchor) is None:
        st(anchor)["position"] = list(start_cell(grid, set(known.values())))
    pa, pm = position(anchor), position(mover)
    ok = pm is not None and pm != pa and (cell_dist(pa, pm) >= APART if r == "apart" else cell_dist(pa, pm) == 1)
    if not ok:
        st(mover)["position"] = list(setup_cell(mover, pa, r, pm, grid, known=known))

    relate_scene(a, b, r)


# --------------------------------------------------------------------------- the grid

MAPS_PATH = paths.MAPS
FIGHTERS_PATH = paths.FIGHTERS  # the sheets a command line finds by name (FN.lookup())
DEFAULT_MAP_NAME = "Arena"  # the map used whenever no map is given: the one of MAPS_PATH with this name
_DEFAULT_MAP: dict = {}  # str(MAPS_PATH) -> its default map's path (default_map_path())
FLOOR = {"name": "the floor", "tags": [], "blocks": False}  # `.` when the legend doesn't define it
APART_SETUP = 3  # set_range_scene(..., "apart") puts the second fighter this many cells away
XY_LEN = 2  # a cell on the ground level: [x, y] (a third number is its level)
RECT_LEN = 4  # a zone on the ground level: [x1, y1, x2, y2] (a fifth number is its level)
_GRIDS: dict = {}  # resolved path -> loaded map
_GRIDS_BY_ARG: dict = {}  # the path as given -> loaded map (a shortcut to _GRIDS)


def cell_kind(e: dict) -> dict:
    """A legend entry as the grid keeps it per cell.

    A legend entry as the grid keeps it per cell: {name, tags, blocks, cost, cross, opaque, effects, hidden,
    spent_name, tile}. `cost` is the steps it takes to enter (default 1); `cross`: a blocking cell with a cost can be
    crossed but not stood on; `opaque` blocks sight (default: blocks); `effects` what it does to a fighter
    (schema.CellEffect); `hidden`: floor to the eye until set off (shown_entry()); `spent_name` its name once every
    `once` effect is spent there; `tile` (only when the entry names one) how it is drawn, and `light` /
    `light_color` (only when given) what it lights (display only: mapview.tile_of(), mapview.light_map()); `cover`
    (0 when absent) the defense it gives against a shot or a throw over it (cover_at()); `slide` a pushed fighter
    skids on across it (push_way()); `soft` (0 when absent) how much less a landing on it hurts (_cushion()); `open`
    open air (nobody stands on it: it blocks, without blocking sight, and a fighter forced onto it falls: fall());
    `up` a stair linked to the cell above (grid_of()'s `links`).
    """
    is_open = bool(e.get("open", False))
    blocks = bool(e.get("blocks", False)) or is_open
    opaque = e.get("opaque")
    if opaque is None and is_open:
        opaque = False
    return {
        "name": e["name"],
        "tags": list(e.get("tags", [])),
        "blocks": blocks,
        "cost": e.get("cost") or 1,
        "cross": blocks and e.get("cost") is not None,
        "opaque": blocks if opaque is None else bool(opaque),
        "effects": list(e.get("effects", [])),
        "hidden": bool(e.get("hidden", False)),
        "spent_name": e.get("spent_name"),
        "cover": e.get("cover") or 0,
        "slide": bool(e.get("slide", False)),
        "soft": e.get("soft") or 0,
        **({"open": True} if is_open else {}),  # only when set: a map without levels has the same cells as before
        **({"up": True} if e.get("up") else {}),
        **({"tile": e["tile"]} if e.get("tile") else {}),
        **{k: e[k] for k in ("light", "light_color") if e.get(k)},
    }


def grid_of(data: dict, path: str | Path | None = None) -> dict:
    """The grid of a map record (schema.Map, already valid).

    The grid of a map record (schema.Map, already valid): {name, w, h, cells: {(x, y): cell_kind()}, tags,
    path, ...}. No validation and no cache: load_map() uses it for files, the editor and balance.lint_map() for
    maps being edited. `terrain`: some cell costs more than 1 or can be crossed; `hazards`: some cell has effects
    (`enter_cells`: those with `enter` effects); `opaque`: the cells that block sight; `solid`: the blocking ones.
    """
    legend = {".": FLOOR, **data["legend"]}
    kinds = {g: cell_kind(e) for g, e in legend.items()}
    h = len(data["rows"])
    stack = [data["rows"], *(lv["rows"] for lv in data.get("levels") or [])]
    cells = {
        (x, y + z * (h + 1)): {**kinds[g], "tags": list(kinds[g]["tags"])}  # a glyph's cells share its effects list
        for z, rows in enumerate(stack)
        for y, row in enumerate(rows)
        for x, g in enumerate(row)
    }
    return {
        "name": data["name"],
        "w": len(data["rows"][0]),
        "h": h,
        "cells": cells,
        "tags": list(data.get("tags", [])),
        "path": None if path is None else str(path),
        "floor": legend["."]["name"],  # the floor's name: every other cell is a feature (features())
        "legend_names": _legend_names(legend),
        "floor_kind": kinds["."],  # what an unrevealed hidden cell looks like (shown_entry())
        "dark": bool(data.get("dark", False)),  # only the legend's lights light it (lit_cells(), in_the_dark())
        **(index := _cell_index(cells)),
        **_level_index(data, cells, index),
    }


DEFAULT_GROUND_NAME = "the ground floor"  # a map with levels whose file names no `ground_name`


def _level_index(data: dict, cells: dict, index: dict) -> dict:
    """grid_of()'s levels: their count, names and full height, open air, stair links, the separator rows.

    `levels` (1 on a map without them), `level_names` (the ground's first), `tall` (the rows of the stacked grid:
    every level and the separator row between two), `open_cells` and `links` ({cell: (linked cells,)}, both ways;
    `steps`: a stair cell's steps for the searches, the 8 directions then its links as offsets).
    On a map with levels the separator rows (not cells: off the map) are added to `opaque` and `solid`; stairs make
    it `terrain` (the searches that follow links) and open air `hazards` (a push can drop someone: the AI looks).
    """
    h, n = len(data["rows"]), 1 + len(data.get("levels") or [])
    out = {
        "levels": n,
        "level_names": [data.get("ground_name") or DEFAULT_GROUND_NAME, *(lv["name"] for lv in data.get("levels", []))],
        "tall": n * (h + 1) - 1,
        "open_cells": frozenset(c for c, e in cells.items() if e.get("open")),
        "links": {},
    }
    if n == 1:
        return out
    links: dict = {}
    for (x, y), e in cells.items():
        if e.get("up"):
            above = (x, y + h + 1)
            links.setdefault((x, y), []).append(above)
            links.setdefault(above, []).append((x, y))
    out["links"] = {c: tuple(v) for c, v in links.items()}
    out["steps"] = {c: _STEPS + tuple((x - c[0], y - c[1]) for x, y in v) for c, v in links.items()}
    seps = frozenset((x, z * (h + 1) - 1) for z in range(1, n) for x in range(len(data["rows"][0])))
    out["opaque"], out["solid"] = index["opaque"] | seps, index["solid"] | seps
    out["terrain"] = index["terrain"] or bool(links)
    if out["open_cells"]:
        out["hazards"] = True
        out["shoved_cells"] = index["shoved_cells"] | out["open_cells"]
    return out


def tall(grid: dict) -> int:
    """The rows of the grid as it is stacked in memory: every level and the separator rows (`h` on one level)."""
    return grid.get("tall", grid["h"])


def level_of(cell: Sequence[int], grid: dict | None) -> int:
    """The level an internal cell is on (0: the ground level, and on any map without levels)."""
    if not grid or grid.get("levels", 1) <= 1:
        return 0
    return max(0, cell[1]) // (grid["h"] + 1)


def level_name(z: int, grid: dict) -> str:
    """The name of level `z` of `grid` (the ground's `ground_name` for 0)."""
    names = grid.get("level_names") or [DEFAULT_GROUND_NAME]
    return names[z] if z < len(names) else names[-1]


def leveled(grid: dict | None) -> bool:
    """`grid` has levels above the ground."""
    return bool(grid) and grid.get("levels", 1) > 1


def fight_map() -> dict | None:
    """The map the cells of the session opened last are said on (set_fight_map(), open_fight()), or None."""
    return _DISPLAY["map"]


def set_fight_map(grid: dict | None) -> None:
    """The fight is on `grid`: cells are said on it by default (fmt_cell(), cells_out()). open_fight() sets it."""
    _DISPLAY["map"] = grid


def to_cell(xyz: Sequence[int], grid: dict | None = None) -> tuple:
    """A cell as files and the command line write it ([x, y] or [x, y, level]) as the engine keeps it.

    The engine keeps every level in one grid of stacked bands: level z's row y is row y + z * (h + 1). `grid`
    defaults to the open fight's map (fight_map()). ValueError for a level the map doesn't have.
    """
    x, y = int(xyz[0]), int(xyz[1])
    z = int(xyz[2]) if len(xyz) > XY_LEN else 0
    if not z:
        return x, y
    grid = grid if grid is not None else fight_map()
    if grid is None or not 0 < z < grid.get("levels", 1):
        msg = f"cell {x},{y},{z}: the map has no level {z}"
        raise ValueError(msg)
    return x, y + z * (grid["h"] + 1)


def from_cell(cell: Sequence[int], grid: dict | None = None) -> list:
    """An engine cell as files and the outcome write it: [x, y] on the ground level, [x, y, level] above it."""
    grid = grid if grid is not None else fight_map()
    x, y = int(cell[0]), int(cell[1])
    if not leveled(grid) or y < grid["h"]:
        return [x, y]
    z, y = divmod(y, grid["h"] + 1)
    return [x, y, z]


def zone_to_cells(zone: Sequence[int], grid: dict | None = None) -> tuple:
    """A zone as files write it ([x1, y1, x2, y2] or with a 5th number, its level) as engine cells (x1, y1, x2, y2)."""
    a, b = to_cell([zone[0], zone[1], *zone[4:5]], grid), to_cell([zone[2], zone[3], *zone[4:5]], grid)
    return (*a, *b)


def zone_from_cells(rect: Sequence[int], grid: dict | None = None) -> list:
    """An engine zone (x1, y1, x2, y2) as files write it: with its level as a 5th number above the ground."""
    a, b = from_cell(rect[:2], grid), from_cell(rect[2:4], grid)
    return [*a[:2], *b[:2], *a[2:]]


def cell_in_zone(cell: Sequence[int] | None, zone: Sequence[int], grid: dict | None = None) -> bool:
    """Whether the engine cell `cell` lies in `zone` as files write it (corners in any order; a 5th number: level)."""
    if cell is None:
        return False
    x, y, *z = from_cell(cell, grid)
    x1, y1, x2, y2 = min(zone[0], zone[2]), min(zone[1], zone[3]), max(zone[0], zone[2]), max(zone[1], zone[3])
    return (z[0] if z else 0) == (zone[4] if len(zone) > RECT_LEN else 0) and x1 <= x <= x2 and y1 <= y <= y2


def _legend_names(legend: dict) -> list:
    """grid_of(): every name the legend gives, spent names included, once each in legend order."""
    return list(
        dict.fromkeys(
            [
                *(e["name"] for e in legend.values()),  # legend order (ties)
                *(e["spent_name"] for e in legend.values() if e.get("spent_name")),
            ]
        )
    )


def _cell_index(cells: dict) -> dict:
    """grid_of(): what the search, sight and the traps look up about the cells, computed once."""
    return {**_effect_index(cells), **_ground_index(cells)}


def _ground_index(cells: dict) -> dict:
    """_cell_index()'s ground: cover, sliding and soft cells, lights."""
    return {
        "cover_cells": {c: e["cover"] for c, e in cells.items() if e["cover"]},  # cover_at()
        "slide_cells": frozenset(c for c, e in cells.items() if e["slide"]),  # push_way()
        "soft_cells": {c: e["soft"] for c, e in cells.items() if e["soft"]},  # soft_at()
        "light_cells": {c: e["light"] for c, e in cells.items() if e.get("light")},  # lit_cells()
    }


def _effect_index(cells: dict) -> dict:
    """_cell_index()'s hidden cells, traps, costs, effects, sight and blocking."""
    return {
        "hidden_cells": (hidden := frozenset(c for c, e in cells.items() if e["hidden"])),
        "traps": bool(hidden) or any(x.get("once") for e in cells.values() for x in e["effects"]),
        "terrain": any(e["cost"] != 1 or e["cross"] for e in cells.values()),
        "hazards": any(e["effects"] for e in cells.values()),
        "enter_cells": frozenset(c for c, e in cells.items() if any(x["when"] == "enter" for x in e["effects"])),
        "shoved_cells": frozenset(c for c, e in cells.items() if any(x["when"] == "shoved" for x in e["effects"])),
        "opaque": frozenset(c for c, e in cells.items() if e["opaque"]),
        "solid": frozenset(c for c, e in cells.items() if e["blocks"]),
    }  # blocking cells (crossable ones too)


def load_map(path: str | Path | None = None) -> dict:
    """A map file (schema.Map) as a plain dict (grid_of()). Cached by path; None = the default map."""
    raw = path or default_map_path()
    if (hit := _GRIDS_BY_ARG.get(raw)) is not None:  # resolving the path is slow (the hot loops ask every time)
        return hit
    path = Path(raw)
    key = str(path.resolve())
    if key not in _GRIDS:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
            msg = f"{path}: can't read the map ({e})"
            raise SystemExit(msg) from e
        if err := schema.map_error(data):
            msg = f"{path}: {err}"
            raise SystemExit(msg)
        _GRIDS[key] = grid_of(data, path)
    _GRIDS_BY_ARG[raw] = _GRIDS[key]
    return _GRIDS[key]


def forget_map(path: str | Path) -> None:
    """Drop a map file from the cache (it was saved): the next load_map() of it reads the file again."""
    key = str(Path(path).resolve())
    _DEFAULT_MAP.clear()  # its name may have changed
    old = _GRIDS.pop(key, None)
    for arg in [a for a, g in _GRIDS_BY_ARG.items() if g is old or str(Path(a).resolve()) == key]:
        del _GRIDS_BY_ARG[arg]


def map_catalog(folder: str | Path) -> list[dict]:
    """Every map file under `folder`, as {path, grid, error}.

    Every map file under `folder` (data_files(): subfolders included, hidden ones skipped, path order; a file is
    a list of one; a missing folder raises SystemExit), as {path, grid, error}: `grid` is load_map(path) and
    `error` None, or, for a file load_map() refuses, `grid` None and `error` its message. Never raises for a bad
    file, and caches nothing for one.
    """
    return _catalog(folder, "grid", lambda f: load_map(str(f)))


def _catalog(folder: str | Path, key: str, load: Callable[[Path], dict]) -> list[dict]:
    """{path, <key>, error} for every data file under `folder`: load(file), or None and its message if it refuses."""
    out = []
    for f in data_files(folder):
        try:
            out.append({"path": str(f), key: load(f), "error": None})
        except SystemExit as e:
            out.append({"path": str(f), key: None, "error": str(e)})
    return out


# --------------------------------------------------------------------------- scenarios

SCENARIOS_PATH = paths.SCENARIOS  # scenario files (schema.Scenario): a map, presets, objects, slots
TOURNAMENTS_PATH = paths.TOURNAMENTS  # tournament files (schema.Tournament, tournament.py)


def resolve_scenario_path(
    raw: str | Path,
    folder: str | Path,
    bases: Sequence[str | Path | None] = (),
    exists: Callable[[Path], bool] | None = None,
    *,
    search: str | Path | None = None,
) -> Path | None:
    """The file a scenario names (`map`, a preset's `sheet`), or None.

    The file a scenario names (`map`, a preset's `sheet`): `raw` if absolute, else tried relative to the
    scenario's `folder` (None for a map: maps live in the maps folder), then each of `bases`; the first that
    `exists` (default: on disk) as an absolute path. When none does and `raw` is a uuid name, the file moved: the
    single file of that name under `search` (the kind's folder: MAPS_PATH, FIGHTERS_PATH) that `exists`. Else None.
    """
    exists = exists or (lambda p: p.is_file())
    raw = Path(raw)
    tries = [raw] if raw.is_absolute() else [Path(b) / raw for b in [folder, *bases] if b is not None]
    found = next((p.resolve() for p in tries if exists(p)), None)
    if found is None and search is not None and FN.is_uuid_name(raw):
        hits = [p for p in FN.files_named(raw.name, search) if exists(p)]
        found = hits[0].resolve() if len(hits) == 1 else None
    return found


def scenario_map_bases() -> tuple:
    """The folders a scenario's `map` is looked up in (never the scenario's own: a scenario isn't a map)."""
    return (MAPS_PATH, paths.DATA, paths.ROOT)  # a scenario says fighters/x.json, alley.json: under data/


def scenario_sheet_bases() -> tuple:
    """The folders a scenario's sheets are looked up in after its own."""
    return (paths.DATA, paths.ROOT)


def read_json(path: Path, failures: Sequence[tuple[type | tuple, Callable[[Exception], str]]]) -> object:
    """The JSON value of the file at `path`; a SystemExit with the message of the first failure that matches.

    `failures` are (exception types, message of the exception) pairs, matched in order like `except` clauses; an
    exception none of them names propagates.
    """
    caught = tuple(t for types, _ in failures for t in (types if isinstance(types, tuple) else (types,)))
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except caught as e:
        msg = next(message(e) for types, message in failures if isinstance(e, types))
        raise SystemExit(msg) from e


def load_scenario(path: str | Path) -> dict:
    """A scenario file (schema.Scenario), with its paths made absolute.

    A scenario file (schema.Scenario), with `path` (absolute), `map_path` (absolute, None for the default arena)
    and each preset's and wave fighter's `sheet` made absolute when it is found (else left as written:
    balance.lint_scenario() says so). A missing file, bad JSON, a schema error or a map that isn't found is a
    SystemExit naming the file. It loads no sheet and spawns nothing.
    """
    path = Path(path).resolve()
    data = read_json(
        path,
        [
            ((OSError, UnicodeDecodeError), lambda e: f"{path}: can't read the scenario ({e})"),
            (json.JSONDecodeError, lambda e: f"{path}: invalid JSON ({e})"),
        ],
    )
    if err := schema.scenario_error(data):
        msg = f"{path}: {err}"
        raise SystemExit(msg)
    data = copy.deepcopy(data)
    for key in ("tags", "fighters", "objects", "slots", "objectives", "waves"):
        data.setdefault(key, [])
    found = resolve_scenario_path(data["map"], None, scenario_map_bases(), search=MAPS_PATH)
    if found is None:
        msg = f"{path}: map {data['map']!r} not found"
        raise SystemExit(msg)
    data["path"] = str(path)
    data["map_path"] = None if found == default_map_path().resolve() else str(found)
    for f in [*data["fighters"], *(f for w in data["waves"] for f in w["fighters"])]:
        f.setdefault("auto", True)
        sheet = f.get("sheet") and resolve_scenario_path(
            f["sheet"], path.parent, scenario_sheet_bases(), search=FIGHTERS_PATH
        )
        if sheet:
            f["sheet"] = str(sheet)
    for s in data["slots"]:
        s.setdefault("auto", False)
    _scenario_cells(data, found, path)
    return data


def _scenario_cells(data: dict, map_path: Path, path: Path) -> None:
    """load_scenario(): every `at` and placement `zone` as engine cells on the scenario's map (to_cell()).

    The presets', slots' and objects' cells; the waves (saved with the fight's settings as written) are placed with
    to_cell() when they come in, and an objective's zone and a wave's `entered` stay as written (cell_in_zone()
    reads their level). Nothing to do (and the map isn't read) when no cell names a level.
    """
    entries = [*data["fighters"], *data["slots"], *data["objects"]]
    if not any(len(e.get("at") or ()) > XY_LEN or len(e.get("zone") or ()) > RECT_LEN for e in entries):
        return
    grid = load_map(map_path)
    try:
        for e in entries:
            if e.get("at") is not None:
                e["at"] = list(to_cell(e["at"], grid))
            if e.get("zone") is not None:
                e["zone"] = list(zone_to_cells(e["zone"], grid))
    except ValueError as err:
        msg = f"{path}: {err}"
        raise SystemExit(msg) from err


def scenario_catalog(folder: str | Path) -> list[dict]:
    """Every scenario file under `folder`, as {path, scenario, error}.

    Every scenario file under `folder` (data_files() order; a missing folder raises SystemExit), as
    {path, scenario, error}: `scenario` is load_scenario(path) and `error` None, or, for a file it refuses,
    `scenario` None and `error` its message. Never raises for a bad file.
    """
    return _catalog(folder, "scenario", load_scenario)


def find_scenario(arg: str | Path, folder: str | Path, base: str | Path | None = None) -> str | None:
    """A scenario named on a command line or in a tournament, as an absolute path, or None.

    `arg` is a file (as given, then relative to `base`, a tournament's folder), else a scenario of `folder` whose
    file stem or `name` matches, any case (FN.find_by_name(): a missing folder finds nothing, two matches exit).
    """
    if base is not None and (Path(base) / arg).is_file():
        return str((Path(base) / arg).resolve())
    found = FN.find_by_name(arg, folder)
    return None if found is None else str(found)


def default_map_path() -> Path:
    """The default map's file: the map of MAPS_PATH named DEFAULT_MAP_NAME, else MAPS_PATH / "arena.json".

    Cached per maps folder (forget_map() clears it: a saved map may have been renamed).
    """
    folder = str(MAPS_PATH)
    hit = _DEFAULT_MAP.get(folder)
    if hit is None:
        try:
            files = FN.data_files(MAPS_PATH)
        except SystemExit:
            files = []
        hit = next(
            (f for f in files if FN.name_of(f).lower() == DEFAULT_MAP_NAME.lower()), Path(MAPS_PATH) / "arena.json"
        )
        _DEFAULT_MAP[folder] = hit
    return hit


def default_grid() -> dict:
    """The default map (default_map_path())."""
    return load_map(default_map_path())


def position(c: dict | None) -> tuple | None:
    """The cell `c` stands on, or None (not placed, dead or fled)."""
    if c is None:
        return None
    p = st(c).get("position")
    return (p[0], p[1]) if p else None


APART = 2  # cells: two fighters this far from each other (or farther) are out of reach (1: next to each other)
CLOSE_IN = 2  # cells: a closing action steps in from this far, then acts next to the target


def cell_dist(p: tuple[int, int], q: tuple[int, int]) -> int:
    """Chebyshev distance: the 8 neighbours are 1 away."""
    return max(abs(p[0] - q[0]), abs(p[1] - q[1]))


def link_adjacent(p: Sequence[int], q: Sequence[int], grid: dict | None) -> bool:
    """`p` and `q` are the two ends of a stair of `grid`: an `up` cell and its landing, the cell right above it."""
    return bool(grid) and tuple(q) in grid.get("links", {}).get(tuple(p), ())


def reach_dist(p: tuple[int, int], q: tuple[int, int], grid: dict | None) -> int:
    """cell_dist(), except that the two ends of a stair are 1 apart (link_adjacent()): melee and the range bands.

    Flanking, zone of control, pushes and the AI's crowd checks keep cell_dist(): they never reach across a stair.
    """
    if grid and (links := grid.get("links")) and tuple(q) in links.get(tuple(p), ()):
        return 1
    return cell_dist(p, q)


def dist(a: dict, b: dict, grid: dict | None = None) -> int | None:
    """Cells between a and b by reach_dist() on `grid` (default: shown_map()), or None when one isn't placed."""
    pa, pb = position(a), position(b)
    if pa is None or pb is None:
        return None
    return reach_dist(pa, pb, grid if grid is not None else shown_map())


def fmt_cell(cell: Sequence[int], grid: dict | None = None) -> str:
    """A cell as `X,Y`, or `X,Y,LEVEL` above the ground level.

    An engine cell is said as files write it (from_cell(), on `grid`, else the one shown_map() or the open fight
    gives); a cell already written with its level ([x, y, z]) as it is.
    """
    if len(cell) > XY_LEN:
        return ",".join(str(v) for v in cell)
    return ",".join(str(v) for v in from_cell(cell, grid if grid is not None else shown_map()))


def parse_cell(text: str, grid: dict | None = None) -> tuple:
    """`X,Y` or `X,Y,LEVEL` as an engine cell on `grid` (default: the open fight's map).

    SystemExit when it isn't two or three integers, or names a level the map doesn't have.
    """
    try:
        nums = [int(v) for v in text.split(",")]
    except ValueError:
        nums = []
    if len(nums) not in {XY_LEN, XY_LEN + 1}:
        msg = f"{text!r}: a cell is X,Y or X,Y,LEVEL (integers)"
        raise SystemExit(msg)
    try:
        return to_cell(nums, grid)
    except ValueError as err:
        raise SystemExit(str(err)) from err


_SHOWN: ContextVar[dict | None] = ContextVar("_SHOWN", default=None)  # the map fmt_cell() says cells on (resolve())


def shown_map() -> dict | None:
    """The map whose cells fmt_cell() says by default: the one resolve() is playing on, else the open fight's."""
    return _SHOWN.get() or fight_map()


CELL_KEYS = frozenset(  # the outcome's and the status's fields that hold one cell (cells_out())
    ("position", "died_at", "at", "from", "to", "landed", "landed_from", "pushed_from", "pushed_to", "cell")
)
CELL_LISTS = frozenset(("path", "slid", "line", "fled_path"))  # and those that hold a list of cells


def cells_out(obj: object, grid: dict | None = None) -> object:
    """A copy of an outcome, a status or a ground list with every cell as files write it (from_cell()).

    The fields of CELL_KEYS (a cell) and CELL_LISTS (a list of cells), at any depth; anything else as it is. The
    same object on a map without levels (`grid`, default the open fight's map).
    """
    grid = grid if grid is not None else fight_map()
    if not leveled(grid):
        return obj
    return _cells_out(obj, grid)


def _is_cell(v: object) -> bool:
    return isinstance(v, (list, tuple)) and len(v) == XY_LEN and all(type(n) is int for n in v)


def _cells_out(obj: object, grid: dict) -> object:
    if isinstance(obj, list):
        return [_cells_out(v, grid) for v in obj]
    if not isinstance(obj, dict):
        return obj
    out = {}
    for k, v in obj.items():
        if k in CELL_KEYS and _is_cell(v):
            out[k] = from_cell(v, grid)
        elif k in CELL_LISTS and isinstance(v, list) and all(_is_cell(c) for c in v):
            out[k] = [from_cell(c, grid) for c in v]
        else:
            out[k] = _cells_out(v, grid)
    return out


def blocking(grid: dict, cell: tuple[int, int]) -> bool:
    """Off the map, or a cell nobody can stand on or pass (a wall, the bar)."""
    c = grid["cells"].get(tuple(cell))
    return c is None or c["blocks"]


def cost(grid: dict, cell: tuple[int, int]) -> int | None:
    """The steps it takes to enter `cell` (its legend `cost`, default 1); None off the map."""
    c = grid["cells"].get(tuple(cell))
    return None if c is None else c["cost"]


def crossable(grid: dict, cell: tuple[int, int]) -> bool:
    """A blocking cell with a `cost` (a table, the bar): a move may pass over it, never end on it."""
    c = grid["cells"].get(tuple(cell))
    return c is not None and c["cross"]


def opaque(grid: dict, cell: tuple[int, int]) -> bool:
    """`cell` blocks line of sight (off the map too): its legend `opaque`, else whether it blocks."""
    return tuple(cell) in grid["opaque"] or tuple(cell) not in grid["cells"]


SIGHT_PAIRS = 200_000  # pairs of cells kept per map in the sight cache (it is emptied when full)
SIGHT_MAPS = 32  # maps the sight cache keeps (the oldest goes first)
_SIGHT: dict = {}  # id(grid) -> (grid, {(a, b): bool}) with a <= b


def _line_clear(a: tuple[int, int], b: tuple[int, int], op: Collection[tuple[int, int]]) -> bool:
    """The Bresenham line from a to b crosses no opaque cell strictly between them.

    The Bresenham line from a to b crosses no opaque cell strictly between them, and no diagonal step of it
    passes between two opaque cells.
    """
    x, y = a
    dx, dy = abs(b[0] - x), -abs(b[1] - y)
    sx, sy = (1 if b[0] > x else -1), (1 if b[1] > y else -1)
    err = dx + dy
    while True:
        e2 = 2 * err
        nx, ny = x, y
        if e2 >= dy:
            err += dy
            nx += sx
        if e2 <= dx:
            err += dx
            ny += sy
        if nx != x and ny != y and (nx, y) in op and (x, ny) in op:
            return False  # squeezing between two opaque corners
        x, y = nx, ny
        if (x, y) == b:
            return True
        if (x, y) in op:
            return False


def line_cells(a: tuple[int, int], b: tuple[int, int], grid: dict | None = None) -> list:
    """The cells of the Bresenham line from a to b that sees() walks, strictly between them.

    The cells of the Bresenham line from a to b that sees() walks (_line_clear()), strictly between them, in
    order (the fight screen draws a throw's line with them). With `grid`, two cells on two of its levels give the
    3-D line's cells, each on the level the line is in there (_across_walk()).
    """
    if grid is not None and across(a, b, grid):
        return _across_walk(tuple(a), tuple(b), grid)[0]
    x, y = tuple(a)
    b = tuple(b)
    dx, dy = abs(b[0] - x), -abs(b[1] - y)
    sx, sy = (1 if b[0] > x else -1), (1 if b[1] > y else -1)
    err = dx + dy
    out = []
    while (x, y) != b:
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x += sx
        if e2 <= dx:
            err += dx
            y += sy
        if (x, y) != b:
            out.append((x, y))
    return out


def flight_line(a: tuple[int, int], b: tuple[int, int], grid: dict) -> list:
    """The cells a throw or a shot from `a` to `b` flies over, strictly between them.

    The cells a throw or a shot from `a` to `b` flies over, strictly between them, in order from `a`: a clear
    line of the two sees() tries (a to b first), else the one from a, stopping before its first opaque cell (the
    map pane draws it, and the outcome's `line` records it).
    """
    a, b = tuple(a), tuple(b)
    if across(a, b, grid):
        return _across_flight(a, b, grid)
    op = grid["opaque"]
    there = line_cells(a, b)
    if sees(a, b, grid):
        back = line_cells(b, a)[::-1]
        return there if not any(c in op for c in there) or any(c in op for c in back) else back
    out = []
    for c in there:
        if c in op or c not in grid["cells"]:
            break
        out.append(c)
    return out


def across(a: Sequence[int], b: Sequence[int], grid: dict | None) -> bool:
    """`a` and `b` are on two levels of a map with levels."""
    return leveled(grid) and level_of(a, grid) != level_of(b, grid)


def unfold(cell: Sequence[int], grid: dict) -> tuple[int, int, int]:
    """An internal cell as (x, y on its own level, level)."""
    z = level_of(cell, grid)
    return cell[0], cell[1] - z * (grid["h"] + 1), z


def shot_dist(a: Sequence[int], b: Sequence[int], grid: dict | None = None) -> int:
    """The distance a throw or a shot from `a` to `b` covers: the larger of the x and y gaps, plus 1 per level.

    cell_dist() on one level (and on any map without levels); across levels the gaps are taken on the levels' own
    rows. The throw range and an object's `far` use it; melee and the range bands keep cell_dist().
    """
    if not leveled(grid):
        return cell_dist(a, b)
    ax, ay, az = unfold(a, grid)
    bx, by, bz = unfold(b, grid)
    return max(abs(ax - bx), abs(ay - by)) + abs(az - bz)


HALF = Fraction(1, 2)  # an eye is half a level above its floor (the 3-D sight across levels)


def _floor_steps(k: int, az: int, dz: int, n: int) -> list[int]:
    """The steps of a 3-D line whose cell on level `k` is where it crosses that level's floor.

    The line rises (or falls) from az + 1/2 by `dz` levels over `n` steps; it crosses height k at step s: the cell
    of the step nearest s, or both when s falls halfway between two steps (either one open lets it through).
    """
    if not n:
        return [0]
    s = Fraction(2 * (k - az) - 1, 2 * dz) * n
    if s.denominator == 2:  # noqa: PLR2004  halfway between two steps
        return [math.floor(s), math.ceil(s)]
    return [math.floor(s + HALF)]


def _across_walk(a: tuple[int, int], b: tuple[int, int], grid: dict) -> tuple[list, int | None]:
    """The 3-D line of sight from `a` to `b` on two levels: (its cells strictly between them, the first blocked step).

    The 2-D Bresenham steps from a to b on the levels' own rows, each at a height going from a's level + 1/2 to b's
    level + 1/2; a step's cell is on the level that height is in. Where the height crosses a floor, the cell there
    (_floor_steps()) must be open air on that floor's level; a step strictly between them must not be opaque (nor
    squeeze diagonally between two opaque cells) on its level. The step index is that of the first step that blocks
    (None when nothing does): the cells before it are cells[:index - 1].
    """
    (ax, ay, az), (bx, by, bz) = unfold(a, grid), unfold(b, grid)
    pts = [(ax, ay), *line_cells((ax, ay), (bx, by)), (bx, by)] if (ax, ay) != (bx, by) else [(ax, ay)]
    n, dz, stride = len(pts) - 1, bz - az, grid["h"] + 1
    op, air = grid["opaque"], grid.get("open_cells") or ()

    def at(x: int, y: int, z: int) -> tuple[int, int]:
        return x, y + z * stride

    zs = [math.floor(az + HALF + Fraction(dz * i, n)) if n else az for i in range(n + 1)]
    cells = [at(*pts[i], zs[i]) for i in range(1, n)]
    stops = [
        i
        for i in range(1, n)
        if cells[i - 1] in op
        or (at(pts[i][0], pts[i - 1][1], zs[i]) in op and at(pts[i - 1][0], pts[i][1], zs[i]) in op)
    ]
    for k in range(min(az, bz) + 1, max(az, bz) + 1):
        idx = _floor_steps(k, az, dz, n)
        if not any(at(*pts[i], k) in air for i in idx):
            stops.append(min(idx))
    return cells, min(stops, default=None)


def _sees_across(a: tuple[int, int], b: tuple[int, int], grid: dict) -> bool:
    """sees() for two cells on two levels: the 3-D line one way or the other is clear (_across_walk())."""
    return _across_walk(a, b, grid)[1] is None or _across_walk(b, a, grid)[1] is None


def _across_flight(a: tuple[int, int], b: tuple[int, int], grid: dict) -> list:
    """flight_line() across levels: the clear 3-D line (a to b first), else the one from a up to where it is blocked."""
    there, stop = _across_walk(a, b, grid)
    if stop is None:
        return there
    back, stop_b = _across_walk(b, a, grid)
    if stop_b is None:
        return back[::-1]
    return there[: max(0, stop - 1)]


COVER_PAIRS = 200_000  # (attacker, defender) cells kept per map in the cover cache (emptied when full)
_COVER: dict = {}  # id(grid) -> (grid, {(a, b): (value, cell)})


def cover_at(a: tuple[int, int], b: tuple[int, int], grid: dict | None = None) -> tuple:
    """The cover a defender on `b` has against a shot or a throw from `a`: (value, cell).

    The cover a defender on `b` has against a shot or a throw from `a`: (value, the cell giving it) for the
    highest `cover` among the cells of flight_line() that are next to `b` and not next to `a`, (0, None) when there
    is none or the two are neighbours. Across levels only the line's cells on b's level count, and "next to `a`" is
    next to a's x, y on that level. Cached per map.
    """
    grid = grid or default_grid()
    cc = grid.get("cover_cells")
    a, b = tuple(a), tuple(b)
    if not cc or reach_dist(a, b, grid) < APART:
        return 0, None
    hit = _COVER.get(id(grid))
    if hit is None or hit[0] is not grid:
        hit = _COVER[id(grid)] = (grid, {})
    memo = hit[1]
    key = (a, b)
    if key not in memo:
        best = (0, None)
        a_there = a if not across(a, b, grid) else (a[0], unfold(a, grid)[1] + level_of(b, grid) * (grid["h"] + 1))
        for c in flight_line(a, b, grid):
            v = cc.get(c, 0)
            if v > best[0] and cell_dist(c, b) == 1 and cell_dist(c, a_there) > 1:
                best = (v, c)
        if len(memo) >= COVER_PAIRS:
            memo.clear()
        memo[key] = best
    return memo[key]


def cover_of(a: tuple[int, int], b: tuple[int, int], grid: dict | None = None) -> int:
    """cover_at()'s value."""
    return cover_at(a, b, grid)[0]


def shot_cover(a: dict, actor: dict, target: dict, grid: dict | None = None) -> tuple:
    """The cover `target` has against `a` used by `actor` as they stand.

    The cover `target` has against `a` used by `actor` as they stand: for the actions sight_problem() applies to
    (an opponent action from 2 or more cells away, not a movement action, not a closing one), cover_at(); else
    (0, None).
    """
    if not _shot(a, actor, target, grid):
        return 0, None
    return cover_at(position(actor), position(target), grid)


DARK_DEFENSE = 2  # "in the dark": + to the defense against a shot or a throw at someone on an unlit cell of a dark map
_LIT: dict = {}  # id(grid) -> (grid, lit_cells())
LIT_MAPS = 32  # _LIT is emptied when it holds more maps than this


def lit_cells(grid: dict) -> frozenset:
    """The cells the map's legend lights light: within a light's radius of its cell and in its sight (sees()).

    The cells the map's legend lights light: every cell within Chebyshev distance `light` of a cell whose entry has
    one, on its own level, that the light's cell sees (its own cell too). Tilesets' lights never count (they are
    drawing only); a light's cell keeps its light under a spent name, and a hidden entry can't have one, so the trap
    state never changes it. Cached per map.
    """
    hit = _LIT.get(id(grid))
    if hit is not None and hit[0] is grid:
        return hit[1]
    cells, out = grid["cells"], set()
    for (x0, y0), n in (grid.get("light_cells") or {}).items():
        z = level_of((x0, y0), grid)
        for y in range(y0 - n, y0 + n + 1):
            for x in range(x0 - n, x0 + n + 1):
                if (
                    (x, y) in cells
                    and (x, y) not in out
                    and level_of((x, y), grid) == z
                    and sees((x0, y0), (x, y), grid)
                ):
                    out.add((x, y))
    if len(_LIT) >= LIT_MAPS:
        _LIT.clear()
    lit = frozenset(out)
    _LIT[id(grid)] = (grid, lit)
    return lit


def soft_at(cell: Sequence[int] | None, grid: dict | None) -> int:
    """The cell's `soft` (how much less a landing on it hurts), 0 for none or off the map."""
    if cell is None or not grid or not grid.get("soft_cells"):
        return 0
    return grid["soft_cells"].get(tuple(cell), 0)


def dark_at(cell: Sequence[int], grid: dict | None) -> int:
    """DARK_DEFENSE for a cell no light reaches on a dark map, else 0."""
    if not grid or not grid.get("dark"):
        return 0
    return 0 if tuple(cell) in lit_cells(grid) else DARK_DEFENSE


def shot_dark(a: dict, actor: dict, target: dict, grid: dict | None = None) -> int:
    """The darkness `target` has against `a` used by `actor` as they stand.

    dark_at() of the target's cell for the actions cover applies to (_shot()), else 0.
    """
    grid = grid or default_grid()
    if not grid.get("dark") or not _shot(a, actor, target, grid):
        return 0
    return dark_at(position(target), grid)


HIGH_GROUND = 1  # to hit: an action used across levels, from above (+) or from below (-): "from above" / "from below"


def high_ground_at(a: Sequence[int], b: Sequence[int], grid: dict | None) -> int:
    """HIGH_GROUND when `a` is on a higher level of `grid` than `b`, minus it on a lower one, 0 on the same level."""
    if not across(a, b, grid):
        return 0
    return HIGH_GROUND if level_of(a, grid) > level_of(b, grid) else -HIGH_GROUND


def high_ground(a: dict, actor: dict, target: dict, grid: dict | None) -> str | None:
    """Where a shot is aimed from: "above" or "below" for `a` used by `actor` on `target` across levels, else None.

    Only for what _shot() covers (an opponent action from afar, not a move, not closing in) on a map with levels.
    """
    if not leveled(grid) or not _shot(a, actor, target, grid):
        return None
    m = high_ground_at(position(actor), position(target), grid)
    return None if not m else "above" if m > 0 else "below"


def high_ground_mod(a: dict, actor: dict, target: dict, grid: dict | None) -> int:
    """The attack part high_ground() gives: HIGH_GROUND from above, minus it from below, else 0."""
    return {"above": HIGH_GROUND, "below": -HIGH_GROUND}.get(high_ground(a, actor, target, grid) or "", 0)


def _shot(a: dict, actor: dict, target: dict, grid: dict | None = None) -> bool:
    """`a` used by `actor` on `target` as they stand is a shot or a throw from afar (what cover and darkness apply to).

    An opponent action from 2 or more cells away (reach_dist() on `grid`: the ends of a stair are next to each
    other), not a movement action, not a closing one.
    """
    pa, pt = position(actor), position(target)
    return not (
        pa is None
        or pt is None
        or a.get("target", "opponent") == "self"
        or a.get("move")
        or closing(a)
        or reach_dist(pa, pt, grid) < APART
    )


def sees(a: tuple[int, int], b: tuple[int, int], grid: dict | None = None) -> bool:
    """Line of sight between two cells.

    Line of sight between two cells: clear when the Bresenham line from a to b, or the one from b to a, crosses
    no opaque cell strictly between them (a diagonal step between two opaque cells counts as crossing). Symmetric;
    fighters and objects never block it; neighbours always see each other, and so do the two ends of a stair
    (link_adjacent()). Cached per map.
    """
    a, b = tuple(a), tuple(b)
    if max(abs(a[0] - b[0]), abs(a[1] - b[1])) <= 1:
        return True
    grid = grid or default_grid()
    if link_adjacent(a, b, grid):
        return True
    op = grid["opaque"]
    key = (a, b) if a <= b else (b, a)
    hit = _SIGHT.get(id(grid))
    if hit is None or hit[0] is not grid:
        _SIGHT.pop(id(grid), None)
        while len(_SIGHT) >= SIGHT_MAPS:
            del _SIGHT[next(iter(_SIGHT))]  # the oldest map goes first
        hit = _SIGHT[id(grid)] = (grid, {})
    seen = hit[1]
    got = seen.get(key)
    if got is None:
        got = _sees_across(a, b, grid) if across(a, b, grid) else _line_clear(a, b, op) or _line_clear(b, a, op)
        if len(seen) >= SIGHT_PAIRS:
            seen.clear()
        seen[key] = got
    return got


def shot_window(cell: Sequence[int], r: int, grid: dict) -> list:
    """The cells of `grid` within shot_dist() `r` of `cell`: a square per level, the nearer levels' squares wider.

    Row by row from the top-left of each square, the lowest level first; on a map without levels the plain square.
    """
    cells = grid["cells"]
    if not leveled(grid):
        x0, y0 = cell
        return [(x, y) for y in range(y0 - r, y0 + r + 1) for x in range(x0 - r, x0 + r + 1) if (x, y) in cells]
    x0, y0, z0 = unfold(cell, grid)
    h, out = grid["h"], []
    for z in range(max(0, z0 - r), min(grid["levels"], z0 + r + 1)):
        k = r - abs(z - z0)
        for y in range(max(0, y0 - k), min(h, y0 + k + 1)):
            out += [c for x in range(x0 - k, x0 + k + 1) if (c := (x, y + z * (h + 1))) in cells]
    return out


def near_cell(cell: tuple[int, int], tag: str, grid: dict) -> bool:
    """The cell or one of its 8 neighbours is a map feature tagged `tag`."""
    return any(
        tag in grid["cells"].get((cell[0] + dx, cell[1] + dy), {}).get("tags", ())
        for dx in (-1, 0, 1)
        for dy in (-1, 0, 1)
    )


def near(c: dict, tag: str, grid: dict | None = None) -> bool:
    """`c` stands on or next to a cell tagged `tag` (False when they have no cell)."""
    p = position(c)
    return p is not None and near_cell(p, tag, grid or default_grid())


def near_problem(c: dict, tags: Iterable[str], who: str, grid: dict) -> str | None:
    """Why `c` isn't next to every feature in `tags` ("not next to an exit" for the actor), or None."""
    for tag in tags:
        if not near(c, tag, grid):
            word = tag.replace("_", " ")
            word = f"{'an' if word[0] in 'aeiou' else 'a'} {word}"
            return f"not next to {word}" if who == "actor" else f"{who} isn't next to {word}"
    return None


def on_grid(c: dict) -> bool:
    """Occupies a cell: placed and not dead (the fled have no position)."""
    return position(c) is not None and not dead(c)


def occupant(cell: tuple[int, int], chars: Sequence[dict], besides: dict | None = None) -> dict | None:
    """Who stands on `cell` among `chars` (`besides` left out), or None."""
    cell = tuple(cell)
    return next((c for c in chars if c is not besides and on_grid(c) and position(c) == cell), None)


def needs_cell(c: dict) -> bool:
    """Still to be placed: no cell and not dead (the dead keep none; their body is drawn at `died_at`)."""
    return position(c) is None and not dead(c)


def place_problem(c: dict, cell: tuple[int, int], chars: Sequence[dict] = (), grid: dict | None = None) -> str | None:
    """Why `c` can't stand on `cell` (dead, off the map, a blocking cell, someone else there), or None."""
    if dead(c):
        return f"{c['name']} is dead"
    grid = grid or default_grid()
    cell = tuple(cell)
    if cell not in grid["cells"]:
        return f"cell {fmt_cell(cell, grid)} is off the map"
    if grid["cells"][cell]["blocks"]:
        return f"cell {fmt_cell(cell, grid)} blocks ({grid['cells'][cell]['name']})"
    if o := occupant(cell, chars, c):
        return f"cell {fmt_cell(cell, grid)} is taken by {o['name']}"
    return None


def place_scene(c: dict, cell: tuple[int, int], chars: Sequence[dict] = (), grid: dict | None = None) -> None:
    """Put `c` on `cell` (ValueError with the reason when it can't) and update the distances to `chars`."""
    if why := place_problem(c, cell, chars, grid):
        raise ValueError(why)
    st(c)["position"] = list(cell)

    sync_ranges([c, *(o for o in chars if o is not c)], grid=grid)


def move_to(c: dict, cell: tuple[int, int], chars: Sequence[dict], grid: dict | None = None) -> None:
    """The engine moving `c` (its legality is the caller's): new cell, distances updated for everyone (on `grid`)."""
    st(c)["position"] = list(cell)
    sync_ranges(chars, mover=c, grid=grid)


def unplace_scene(c: dict, chars: Sequence[dict]) -> None:
    """Take `c` off the map (a recorded cell that means nothing here): no position, apart from everyone."""
    st(c).setdefault("range", {})
    st(c).pop("position", None)
    for o in chars:
        if o is not c:
            st(o).setdefault("range", {})
            relate_scene(c, o, "apart")


def leave_grid(c: dict, others: Sequence[dict]) -> None:
    """Dead or fled: apart from everyone (pins and holds between them end) and no cell any more."""
    for o in others:
        if o is not c:
            relate_scene(c, o, "apart")
    st(c).pop("position", None)


def sync_ranges(chars: Iterable[dict], mover: dict | None = None, grid: dict | None = None) -> None:
    """Rewrite the `range` cache of every placed pair from their cells.

    Rewrite the `range` cache of every placed pair from their cells: clinch stays clinch while they are adjacent,
    otherwise striking at distance 1 and apart beyond; a clinch whose pair is no longer adjacent ends through
    relate() (pins and holds are released). Pairs where someone isn't placed keep what they have. With `mover`
    (the one who just moved) only that fighter's pairs are rewritten: the others haven't changed. Distances are
    reach_dist() on `grid` (default: shown_map()): the two ends of a stair are adjacent.
    """
    grid = grid if grid is not None else shown_map()
    live, seen = [], set()
    for c in chars:
        if id(c) not in seen and on_grid(c):
            seen.add(id(c))
            live.append(c)
    if mover is not None:
        if not on_grid(mover):
            return
        pairs = [(mover, b) for b in live if b is not mover]
    else:
        pairs = [(a, b) for i, a in enumerate(live) for b in live[i + 1 :]]
    for a, b in pairs:
        d = reach_dist(position(a), position(b), grid)
        old = get_range(a, b)
        new = "clinch" if old == "clinch" and d == 1 else "striking" if d == 1 else "apart"
        if new != old or fid(b) not in st(a)["range"]:
            relate_scene(a, b, new)


def derived_range(a: dict, b: dict, grid: dict | None = None) -> str | None:
    """What the cache should say about a and b given their cells on `grid` (None when one isn't on the grid)."""
    d = dist(a, b, grid)
    if d is None or dead(a) or dead(b):
        return None
    return ("clinch" if get_range(a, b) == "clinch" else "striking") if d == 1 else "apart"


def known_cells(anchor: dict, mover: dict, others: Sequence[dict] = ()) -> dict:
    """set_range()'s picture of who else stands where.

    set_range()'s picture of who else stands where: `others` (the rest of the scene), keyed by fighter id.
    """
    skip = {fid(anchor), fid(mover)}
    return {fid(o): position(o) for o in others if fid(o) not in skip and on_grid(o)}


def start_cell(grid: dict, taken: Collection[tuple[int, int]] = ()) -> tuple:
    """The cell of the first fighter set_range() places.

    The first fighter set_range() places: two cells left of the centre of the middle row (room all around),
    else the first free cell of the map.
    """
    y, x0 = (grid["h"] - 1) // 2, (grid["w"] - 1) // 2 - 1
    order = [(x0 - i, y) for i in range(grid["w"])] + [(x0 + i, y) for i in range(1, grid["w"])]
    order += sorted(grid["cells"], key=lambda c: (c[1], c[0]))
    return next(c for c in order if not blocking(grid, c) and c not in taken)


def setup_cell(
    mover: dict, anchor_cell: tuple[int, int], r: str, current: tuple[int, int] | None, grid: dict, *, known: dict
) -> tuple:
    """Where set_range() puts `mover` to be `r` from anchor_cell.

    Where set_range() puts `mover` to be `r` from anchor_cell: a free cell at distance 1 (striking, clinch) or
    APART_SETUP (apart; farther, then 2, when there's no room), keeping as many of the mover's recorded distances
    to `known` fighters as it can, then the nearest to where they stand (or to the east of the anchor).
    """
    rings = [1] if r != "apart" else [APART_SETUP, *range(APART_SETUP + 1, 3 * max(grid["w"], grid["h"])), 2]
    taken = set(known.values()) | {tuple(anchor_cell)}
    for want in rings:
        ideal = current or (anchor_cell[0] + want, anchor_cell[1])
        cells = [
            c for c in grid["cells"] if cell_dist(c, anchor_cell) == want and not blocking(grid, c) and c not in taken
        ]
        if not cells:
            continue

        def miss(cell: tuple[int, int]) -> int:
            return sum(
                (st(mover)["range"].get(i, "apart") == "apart") != (cell_dist(cell, at) >= APART)
                for i, at in known.items()
            )

        return min(cells, key=lambda c: (miss(c), (c[0] - ideal[0]) ** 2 + (c[1] - ideal[1]) ** 2, c[1], c[0]))
    msg = f"no room for {mover['name']} at {r} distance"
    raise ValueError(msg)


# --------------------------------------------------------------------------- sides


def side_of(c: dict, sides: dict | None = None) -> str | None:
    """The side of `c`; None = on their own (everyone's enemy).

    The fight's override (`sides`, by fighter id), else the sheet's `side`, else creatures of one template stick
    together; None = on their own (everyone's enemy).
    """
    if sides and fid(c) in sides:
        return sides[fid(c)] or None
    if c.get("side"):
        return c["side"]
    return f"pack:{c['creature']}" if c.get("creature") else None


def allied(a: dict, b: dict, sides: dict | None = None) -> bool:
    """`a` and `b` are on the same side (anyone is allied with themselves)."""
    if a is b:
        return True
    sa, sb = side_of(a, sides), side_of(b, sides)
    return sa is not None and sa == sb


def enemies_adjacent(c: dict, chars: Sequence[dict], sides: dict | None = None) -> list:
    """The enemies next to `c` who can act: the ones whose zone of control holds them."""
    return [
        o
        for o in chars
        if o is not c
        and on_grid(o)
        and can_act(o)
        and not fixed(o)
        and not allied(c, o, sides)
        and (p := position(c)) is not None
        and cell_dist(p, position(o)) == 1  # never across a stair (reach_dist())
    ]


# --------------------------------------------------------------------------- movement


def speed(c: dict) -> int:
    """Cells a fighter covers in a free move: the sheet's `speed`, else 2 + AGI // 3, times their conditions' factors.

    The product of the speed factors of their conditions (SPEED; none = x1), rounded half up, at least 1 unless a
    factor is 0 (rooted: 0). A sheet without a status has no conditions.
    """
    base = c.get("speed") or 2 + c["stats"]["AGI"] // 3
    factor = math.prod(SPEED.get(k, 1.0) for k in st(c).get("conditions", {}))
    if factor == 1.0:
        return base
    if factor <= 0:
        return 0
    return max(1, math.floor(base * factor + 0.5))


def rooted(c: dict) -> bool:
    """`c` has a condition whose speed factor is 0: they make no movement of their own."""
    return any(SPEED.get(k, 1.0) <= 0 for k in st(c)["conditions"])


def move_block(c: dict, others: Sequence[dict] | None = None) -> str | None:
    """Why `c` can't move at all (fixed, not placed, clinched, pinned, on the ground), or None.

    `others`: the scene. With it, a clinch with someone who can't act (down, unconscious) doesn't hold `c` (they
    walk away, and the move ends the clinch); without it, every clinch holds (the safe answer).
    """
    if fixed(c):
        return "fixed"
    if position(c) is None:
        return "not placed"
    return _held_still(c, others)


def _held_still(c: dict, others: Sequence[dict] | None = None) -> str | None:
    """move_block() for a placed fighter: clinched (with someone who can act, when `others` tell), pinned, down."""
    scene = {fid(o): o for o in others} if others is not None else {}
    if n := next(
        (n for n, r in st(c)["range"].items() if r == "clinch" and (n not in scene or can_act(scene[n]))), None
    ):
        return f"clinched with {scene[n]['name'] if n in scene else n}"
    if has(c, "pinned"):
        return "pinned"
    if rooted(c):
        return "rooted"
    if st(c)["hp"] <= 0:
        return "down"
    if has(c, "prone"):
        return "on the ground"
    return None


def reachable(
    c: dict,
    chars: Sequence[dict],
    grid: dict | None = None,
    sides: dict | None = None,
    budget: int | None = None,
    *,
    zoc: bool = True,
    ignore: Collection[str] = (),
    paths: bool = False,
) -> dict | tuple[dict, dict | None]:
    """The cells `c` can end a move on, {cell: steps spent}, their own cell included (0).

    Up to `budget` steps (default speed()) in 8 directions, entering a cell costing its `cost` (1 for floor); no step
    through a blocking cell (a crossable one can be passed, for its cost, never ended on) or a standing enemy, no
    diagonal between two blocking cells; allies, the down, the unconscious and the dead can be passed but not stood on.
    Zone of control (`zoc`): starting next to an enemy who can act allows one cell only (whatever its cost within the
    budget), and entering a cell next to one ends the move there. Enemies named in `ignore` hold nobody (disengaging
    from them). Nothing when they can't move (move_block()). `paths`: ({cell: spent}, {cell: the cell before it}) from
    the same search, a cheapest way to every cell (path_to() walks it); the cells and their costs are the same.
    """
    spent, parent = _search(c, chars, grid, sides, budget, zoc=zoc, ignore=ignore, paths=paths)
    return (spent, parent) if paths else spent


def path_to(prev: dict, cell: tuple[int, int]) -> list:
    """The cells of the way to `cell` in `prev`, in order.

    The cells of the way to `cell` in `prev` (reachable(..., paths=True)'s parents, or drag_paths()), in order,
    the start left out and `cell` last; [] when `cell` is the start or isn't in `prev`.
    """
    cell = tuple(cell)
    ways = getattr(prev, "ways", None)
    if ways is not None:  # drag_paths(): each destination's own way
        return list(ways.get(cell, []))
    out = []
    while prev.get(cell) is not None:
        out.append(cell)
        cell = prev[cell]
    return out[::-1]


def move_path(
    c: dict,
    cell: tuple[int, int],
    chars: Sequence[dict],
    grid: dict | None = None,
    sides: dict | None = None,
    *,
    budget: int | None = None,
    zoc: bool = True,
    ignore: Collection[str] = (),
) -> list | None:
    """The cells a move of `c` to `cell` enters, in order (the start left out, `cell` last).

    Among the ways of least cost, the one entering the fewest cells with known `enter` effects (known_enter_cells()),
    and among those the straightest: the least sum, over the cells entered, of deviation() from the start-`cell` line;
    remaining ties go to the direction order. A cheapest-first search of its own with that key, under reachable()'s
    rules (the same cells, at the same cost). [] for their own cell, None when `cell` isn't reachable.
    """
    grid = grid or default_grid()
    start = position(c)
    if start is None:
        return None
    cell = tuple(cell)
    if cell == start:
        return []
    if move_block(c, chars):
        return None
    budget = speed(c) if budget is None else budget
    walls, zone, one = _zone_of_control(c, chars, sides, start, zoc=zoc, ignore=ignore)
    cells = grid["cells"]
    e = cells.get(cell)
    if e is None or e["blocks"] or any(o is not c and on_grid(o) and position(o) == cell for o in chars):
        return None  # nobody ends a move on a wall or on someone
    return _straightest_way(grid, start, cell, budget, walls, zone=zone, one=one)


def _zone_of_control(
    c: dict, chars: Sequence[dict], sides: dict | None, start: tuple[int, int], *, zoc: bool, ignore: Collection[str]
) -> tuple[set, set, bool]:
    """The search's enemies: (the cells they stand on, the cells next to the ones who hold, caught at the start)."""
    foes = [o for o in chars if o is not c and on_grid(o) and can_act(o) and not allied(c, o, sides)]
    walls = {position(o) for o in foes}
    holders = [position(o) for o in foes if fid(o) not in ignore and not fixed(o)] if zoc else []
    zone = {(x + dx, y + dy) for x, y in holders for dx, dy in DIRECTIONS.values()}
    one = start in zone  # caught: one cell only
    return walls, zone, one


def _straightest_way(
    grid: dict,
    start: tuple[int, int],
    cell: tuple[int, int],
    budget: int,
    walls: set[tuple[int, int]],
    *,
    zone: set[tuple[int, int]],
    one: bool,
) -> list | None:
    """move_path()'s search, from `start` to `cell` (a free floor cell): the way, or None."""
    cells = grid["cells"]
    hot = known_enter_cells(grid) if grid.get("hazards") else frozenset()
    solid = grid["solid"]
    steps = grid.get("steps") or {}  # a stair's cells: the 8 directions, then its links (no corner to cut)
    sx, sy = start
    vx, vy = cell[0] - sx, cell[1] - sy
    best = {start: (0, 0, 0)}
    parent = {start: None}
    heap = [(0, 0, 0, 0, start)]
    order = 0  # push order: the direction order breaks the remaining ties
    while heap:
        k, h, d, _, cur = heapq.heappop(heap)
        if best[cur] != (k, h, d):
            continue  # found better since
        if cur == cell:
            return path_to(parent, cell)
        if cur != start and (one or cur in zone):
            continue  # entering an enemy's reach ends the move
        x, y = cur
        for dx, dy in steps.get(cur, _STEPS):
            n = (x + dx, y + dy)
            e = cells.get(n)
            if e is None or n in walls or (e["blocks"] and not e["cross"]):
                continue
            if (
                dx
                and dy
                and ((x + dx, y) in solid or (x + dx, y) not in cells)
                and ((x, y + dy) in solid or (x, y + dy) not in cells)
            ):
                continue  # no cutting the corner between two walls (or tables)
            nk = k + e["cost"]
            if nk > budget:
                continue
            cr = vx * (n[1] - sy) - vy * (n[0] - sx)
            nkey = (nk, h + 1 if n in hot else h, d + cr * cr)
            old = best.get(n)
            if old is None or nkey < old:
                best[n] = nkey
                parent[n] = cur
                order += 1
                heapq.heappush(heap, (*nkey, order, n))
    return None


def _bfs(
    grid: dict,
    start: tuple[int, int],
    budget: int,
    walls: set[tuple[int, int]],
    zone: set[tuple[int, int]],
    *,
    one: bool,
    taken: set[tuple[int, int]],
    paths: bool,
) -> tuple[dict, dict | None]:
    """_search() on a map where every step costs 1 and no cell has effects (the arena): plain breadth-first."""
    if one:
        budget = min(budget, 1)
    seen, frontier = {start: 0}, [start]
    parent = {start: None} if paths else None
    for step in range(1, budget + 1):
        if not frontier:
            break
        nxt = []
        for x, y in frontier:
            if (x, y) != start and (x, y) in zone:
                continue  # entering an enemy's reach ends the move
            for dx, dy in DIRECTIONS.values():
                n = (x + dx, y + dy)
                if n in seen or n in walls or blocking(grid, n):
                    continue
                if dx and dy and blocking(grid, (x + dx, y)) and blocking(grid, (x, y + dy)):
                    continue  # no cutting the corner between two walls
                seen[n] = step
                if paths:
                    parent[n] = (x, y)
                nxt.append(n)
        frontier = nxt
    return {cell: n for cell, n in seen.items() if cell == start or cell not in taken}, parent


_STEPS = tuple(DIRECTIONS.values())


def _search(
    c: dict,
    chars: Sequence[dict],
    grid: dict | None,
    sides: dict | None,
    budget: int | None,
    *,
    zoc: bool,
    ignore: Collection[str],
    paths: bool = False,
) -> tuple[dict, dict | None]:
    """reachable()'s search, cheapest first.

    reachable()'s search, cheapest first: buckets of cells by steps spent (costs are small integers), each
    bucket in the order its cells were found, so a map with no costs gives the breadth-first order. Ties of cost
    go to the way through fewer cells with `enter` effects. Returns ({end cell: spent}, {cell: parent} when
    `paths`).
    """
    grid = grid or default_grid()
    start = position(c)
    if start is None:
        return {}, {}
    if move_block(c, chars):
        return {start: 0}, {start: None}
    budget = speed(c) if budget is None else budget
    walls, zone, one = _zone_of_control(c, chars, sides, start, zoc=zoc, ignore=ignore)
    taken = {position(o) for o in chars if o is not c and on_grid(o)}
    cells = grid["cells"]
    if not grid.get("terrain") and not grid.get("hazards"):  # every step costs 1: breadth-first, the fast way
        return _bfs(grid, start, budget, walls, zone, one=one, taken=taken, paths=paths)
    spent, parent = _cheapest_first(grid, start, budget, walls, zone=zone, one=one, paths=paths)
    ends = {cell: n for cell, n in spent.items() if cell == start or (cell not in taken and not cells[cell]["blocks"])}
    return ends, parent


def _cheapest_first(
    grid: dict,
    start: tuple[int, int],
    budget: int,
    walls: set[tuple[int, int]],
    *,
    zone: set[tuple[int, int]],
    one: bool,
    paths: bool,
) -> tuple[dict, dict]:
    """_search() on a map with costs or effects: the bucket search, ({cell: spent}, {cell: parent})."""
    cells = grid["cells"]
    hot = known_enter_cells(grid)  # cells with known `enter` effects: the tie-break between equally cheap ways
    solid = grid["solid"]
    steps = grid.get("steps") or {}  # a stair's cells: the 8 directions, then its links
    spent, haz, parent = {start: 0}, {start: 0}, {start: None}
    buckets = [[start]]
    k = 0
    while k < len(buckets):
        for cur in buckets[k]:
            if spent[cur] != k:
                continue  # found cheaper later: expanded from its own bucket
            if cur != start and (one or cur in zone):
                continue  # entering an enemy's reach ends the move
            x, y = cur
            h0 = haz[cur]
            for dx, dy in steps.get(cur, _STEPS):
                n = (x + dx, y + dy)
                e = cells.get(n)
                if e is None or n in walls or (e["blocks"] and not e["cross"]):
                    continue
                if (
                    dx
                    and dy
                    and ((x + dx, y) in solid or (x + dx, y) not in cells)
                    and ((x, y + dy) in solid or (x, y + dy) not in cells)
                ):
                    continue  # no cutting the corner between two walls (or tables)
                nk = k + e["cost"]
                if nk > budget:
                    continue
                nh = h0 + 1 if n in hot else h0
                old = spent.get(n)
                if old is None or nk < old or (nk == old and nh < haz[n]):
                    if old != nk:
                        while len(buckets) <= nk:
                            buckets.append([])
                        buckets[nk].append(n)
                    spent[n], haz[n] = nk, nh
                    if paths:
                        parent[n] = cur
        k += 1
    return spent, parent


PATH_FIELDS = 256  # distance fields kept (the oldest goes first); a field is a few kilobytes
UNREACHABLE = 10**6  # steps_to() of a cell with no way to the goal
_PATHS: dict = {}  # (id(grid), goal) -> (grid, {cell: steps}), in the order they were last asked for
path_searches = 0  # how many fields were computed (tests read it)


def path_steps(grid: dict, goal: tuple[int, int]) -> dict:
    """The cheapest cost from every cell to `goal` over the cells a fighter may walk or cross.

    The cheapest cost from every cell to `goal` over the cells a fighter may walk or cross (8 directions, a
    corner can't be cut between two blocking cells, blocking cells excluded unless crossable, the goal never a
    blocking cell), each cell entered on the way costing its `cost` (1 for floor, so a map without costs counts
    steps): {cell: cost}, the goal itself 0, cells with no way there absent. Fighters don't block it (they move).
    Computed once per map and goal, then reused.
    """
    global path_searches  # noqa: PLW0603  search counter the tests read
    goal = tuple(goal)
    key = (id(grid), goal)
    hit = _PATHS.get(key)
    if hit is not None and hit[0] is grid:
        _PATHS[key] = _PATHS.pop(key)  # now the most recently used
        return hit[1]
    path_searches += 1
    cells = grid["cells"]
    steps = grid.get("steps") or {}  # a stair's cells: the 8 directions, then its links
    seen: dict = {}
    if not blocking(grid, goal):
        seen[goal] = 0
        buckets, k = [[goal]], 0
        while k < len(buckets):
            for cur in buckets[k]:
                if seen[cur] != k:
                    continue
                x, y = cur
                step = k + cells[cur]["cost"]  # from a neighbour into `cur`
                for dx, dy in steps.get(cur, _STEPS):
                    n = (x + dx, y + dy)
                    c = cells.get(n)
                    if c is None or (c["blocks"] and not c["cross"]):
                        continue
                    if (
                        dx
                        and dy
                        and cells.get((x + dx, y), {"blocks": True})["blocks"]
                        and cells.get((x, y + dy), {"blocks": True})["blocks"]
                    ):
                        continue  # no cutting the corner between two walls
                    old = seen.get(n)
                    if old is None or step < old:
                        seen[n] = step
                        while len(buckets) <= step:
                            buckets.append([])
                        buckets[step].append(n)
            k += 1
    _PATHS[key] = (grid, seen)
    while len(_PATHS) > PATH_FIELDS:
        del _PATHS[next(iter(_PATHS))]
    return seen


def steps_to(grid: dict, cell: tuple[int, int], goal: tuple[int, int]) -> int:
    """Steps from `cell` to `goal` (path_steps()), UNREACHABLE when there is no way."""
    return path_steps(grid, goal).get(tuple(cell), UNREACHABLE)


def reach_problem(
    c: dict,
    cell: tuple[int, int],
    chars: Sequence[dict],
    grid: dict | None = None,
    sides: dict | None = None,
    *,
    budget: int | None = None,
    zoc: bool = True,
    ignore: Collection[str] = (),
    after: bool = False,
) -> str | None:
    """Why `c` can't move to `cell` (with reachable()'s rules), or None.

    `after`: the move after the action ("can't reach X,Y after the action: ...").
    """
    grid = grid or default_grid()
    cell = tuple(cell)
    if why := move_block(c, chars):
        return why if why == "not placed" else f"can't move: {why}"
    if cell in reachable(c, chars, grid, sides, budget, zoc=zoc, ignore=ignore):
        return None
    pre = f"can't reach {fmt_cell(cell, grid)}" + (" after the action" if after else "")
    return _unreachable_why(c, cell, chars, grid, sides, budget=budget, zoc=zoc, ignore=ignore, pre=pre)


def _unreachable_why(
    c: dict,
    cell: tuple[int, int],
    chars: Sequence[dict],
    grid: dict,
    sides: dict | None,
    *,
    budget: int | None,
    zoc: bool,
    ignore: Collection[str],
    pre: str,
) -> str:
    """reach_problem() for a cell out of reach: blocked, taken, held by an enemy's reach, or too far."""
    if blocking(grid, cell):
        return f"{pre}: blocked"
    if o := occupant(cell, chars, c):
        return f"{pre}: taken by {o['name']}"
    far = reachable(c, chars, grid, sides, 10**9, zoc=False)
    if cell not in far:
        return f"{pre}: blocked"
    near = [o for o in enemies_adjacent(c, chars, sides) if fid(o) not in ignore] if zoc else []
    if near and cell_dist(position(c), cell) > 1:
        return f"{pre}: next to {near[0]['name']}, one step only"
    if far[cell] > (speed(c) if budget is None else budget):
        return f"{pre}: too far"
    return f"{pre}: an enemy's reach is in the way"


def move_cells(
    a: dict, c: dict, chars: Sequence[dict], grid: dict | None = None, sides: dict | None = None, *, paths: bool = False
) -> dict | tuple[dict, dict | None]:
    """Where a movement action (`move`) can take `c`.

    Where a movement action (`move`) can take `c`: a dash up to twice their speed (zone of control applies), a
    disengage up to their speed, free of the enemies next to them at the start. `paths`: with the parents too
    (reachable(..., paths=True)).
    """
    if a.get("move") == "dash":
        return reachable(c, chars, grid, sides, 2 * speed(c), paths=paths)
    near = [fid(o) for o in enemies_adjacent(c, chars, sides)]
    return reachable(c, chars, grid, sides, speed(c), ignore=near, paths=paths)


def move_way(
    a: dict | None,
    c: dict,
    dest: tuple[int, int],
    chars: Sequence[dict],
    grid: dict | None = None,
    *,
    sides: dict | None = None,
) -> list:
    """The cells `c` enters going to `dest` the way resolve() walks it (move_path()).

    The cells `c` enters going to `dest` the way resolve() walks it (move_path()): within a movement action's
    own reach (move_cells()) for a dash or a disengage, else a free move's. [] when `dest` is their cell or out of
    reach (the fight screen's path preview).
    """
    budget, ignore = None, ()
    if a and a.get("move") == "dash":
        budget = 2 * speed(c)
    elif a and a.get("move") == "disengage":
        ignore = [fid(o) for o in enemies_adjacent(c, chars, sides)]
    return move_path(c, dest, chars, grid, sides, budget=budget, ignore=ignore) or []


def default_destination(
    a: dict, c: dict, target: dict | None, chars: Sequence[dict], grid: dict | None = None, *, sides: dict | None = None
) -> tuple[int, int] | None:
    """Where a movement action goes when no cell is given (the AI, the fight screen).

    Where a movement action goes when no cell is given (the AI, the fight screen): a dash to the reachable cell
    with the fewest path steps to the target (ties: on the straight line to them, then fewest steps taken), a
    disengage to the one with the most (then farthest from the other enemies). None when that gains nothing.
    """
    start, tp = position(c), position(target)
    if start is None or tp is None:
        return None
    grid = grid or default_grid()
    cells = move_cells(a, c, chars, grid, sides)
    field = path_steps(grid, tp)
    far = field.get(start, UNREACHABLE)
    if a.get("move") == "dash":
        best = min(
            cells,
            key=lambda x: (field.get(x, UNREACHABLE), (x[0] - tp[0]) ** 2 + (x[1] - tp[1]) ** 2, cells[x], x[1], x[0]),
        )
        return best if field.get(best, UNREACHABLE) < far else None
    foes = [position(o) for o in chars if o is not c and o is not target and on_grid(o) and not allied(c, o, sides)]
    best = min(
        cells,
        key=lambda x: (
            -field.get(x, UNREACHABLE),
            -min((cell_dist(x, f) for f in foes), default=0),
            cells[x],
            x[1],
            x[0],
        ),
    )
    return best if field.get(best, UNREACHABLE) > far else None


def closing(a: dict) -> bool:
    """A closing action (tackle, lunge).

    A closing action (tackle, lunge): usable from apart, it ends at striking or in a clinch; on the grid it is
    used from 2 cells away and steps in first.
    """
    return "apart" in a.get("range", RANGES) and a.get("set_range") in ("striking", "clinch") and not a.get("move")


def slipping(a: dict) -> bool:
    """An action that gets the actor out of reach on a hit (set_range apart, no move or push)."""
    return a.get("set_range") == "apart" and not a.get("move") and not a.get("push")


def splits(a: dict) -> bool:
    """The turn's free movement may be split around the action (a move after it, `then`).

    The turn's free movement may be split around the action (a move after it, `then`): every action but the
    ones that carry the movement themselves (`move`, `drag`, `flee`, a closing action's step-in, a slip-away).
    """
    return not (a.get("move") or a.get("drag") or a.get("flee") or closing(a) or slipping(a))


def ghost(c: dict, cell: tuple[int, int]) -> Fighter:
    """A bare copy of `c` standing on `cell`, free of every condition and grip.

    A bare copy of `c` standing on `cell`, free of every condition and grip (what the action could change), for
    the static checks of the move after the action.
    """
    g = {"_id": fid(c), "name": c["name"], "stats": c["stats"]}
    if c.get("speed"):
        g["speed"] = c["speed"]
    return Fighter.stub(g, {"position": list(cell), "conditions": {}, "range": {}, "hp": 1})


def then_budget(
    actor: dict, to: tuple[int, int] | None, scene: Sequence[dict], grid: dict | None = None, sides: dict | None = None
) -> tuple:
    """What the move before the action leaves the move after it, judged at the start of the turn.

    What the move before the action leaves the move after it, judged at the start of the turn: (the speed left:
    speed() minus what the way to `to` costs, the whole speed without a move; the name of an enemy who holds the
    actor at the start, who then moves one cell in the whole turn, or None; whether the first move moves).
    """
    start = position(actor)
    near = enemies_adjacent(actor, scene, sides) if start is not None else []
    moved = to is not None and start is not None and tuple(to) != start
    left = speed(actor)
    if moved:
        left -= reachable(actor, scene, grid, sides).get(tuple(to), left)
    return max(0, left), (near[0]["name"] if near else None), moved


def then_reach(
    a: dict,
    actor: dict,
    target: dict | None,
    to: tuple[int, int] | None,
    others: Sequence[dict] = (),
    *,
    sides: dict | None = None,
    grid: dict | None = None,
) -> set:
    """The cells then_problem() accepts as the move after `a` (the fight screen's shade).

    The cells then_problem() accepts as the move after `a` (the fight screen's shade): within the speed left over
    the map's terrain, nobody on it, from the cell the action is made from (that cell included: no move); one cell
    for a fighter caught at the start who doesn't move first, none but that cell for one who does.
    """
    grid = grid or default_grid()
    start = position(actor)
    if not splits(a) or start is None or fixed(actor):
        return set()
    left, caught, moved = then_budget(actor, to, full_scene(actor, target, others), grid, sides)
    here = tuple(to) if moved else start
    if caught and moved:
        return {here}
    cells = set(reachable(ghost(actor, here), [], grid, None, left))
    if caught:
        cells = {c for c in cells if cell_dist(c, here) <= 1}
    return cells


def then_problem(
    a: dict,
    actor: dict,
    target: dict | None,
    to: tuple[int, int] | None,
    then: tuple[int, int] | None,
    *,
    others: Sequence[dict] = (),
    sides: dict | None = None,
    grid: dict | None = None,
) -> str | None:
    """Why the move after `a` to `then` is refused before the roll, or None.

    Why the move after `a` to `then` is refused before the roll, or None: only what the action can't change (it
    doesn't split, the actor isn't placed or is fixed, a cell no move ends on, the speed left over the map's terrain,
    the one cell of a fighter caught at the start). Whether the way is open is judged after the action
    (then_cells()).
    """
    if then is None:
        return None
    grid = grid or default_grid()
    then = tuple(then)
    if not splits(a):
        return f"{a['id']} carries the whole move: no move after it"
    start = position(actor)
    if start is None:
        return "not placed"
    if fixed(actor):
        return "can't move: fixed"
    left, caught, moved = then_budget(actor, to, full_scene(actor, target, others), grid, sides)
    here = tuple(to) if moved else start
    if rooted(actor) and then != here:
        return "can't move after the action: rooted"
    return _then_cell_problem(actor, then, here, left, caught, moved=moved, grid=grid)


def _then_cell_problem(
    actor: dict, then: tuple[int, int], here: tuple[int, int], left: int, caught: str | None, *, moved: bool, grid: dict
) -> str | None:
    """then_problem() once the move before the action is known: `then` from `here`, with the speed `left`."""
    if then == here:
        return None
    if caught and moved:
        return f"can't move after the action: next to {caught}, one step only"
    pre = f"can't reach {fmt_cell(then, grid)} after the action"
    e = grid["cells"].get(then)
    if e is None or e["blocks"]:
        return f"{pre}: blocked"
    if caught and cell_dist(here, then) > 1:
        return f"{pre}: next to {caught}, one step only"
    return _then_way_problem(actor, then, here, left, grid, pre=pre)


def _then_way_problem(
    actor: dict, then: tuple[int, int], here: tuple[int, int], left: int, grid: dict, *, pre: str
) -> str | None:
    """then_problem(): whether the speed left reaches `then` from `here` over the map's terrain."""
    g = ghost(actor, here)
    if then in reachable(g, [], grid, None, left):
        return None
    if then not in reachable(g, [], grid, None, 10**9):
        return f"{pre}: blocked"
    return f"{pre}: too far"


def then_cells(
    actor: dict,
    scene: Sequence[dict],
    grid: dict | None = None,
    sides: dict | None = None,
    budget: int | None = None,
    *,
    one: bool = False,
) -> dict:
    """Where the actor can move after the action, from the scene as it stands.

    Where the actor can move after the action, from the scene as it stands: reachable() with the speed left,
    kept to the cells next to every enemy who can act and is next to the actor now (zone of control after acting:
    one step that stays in their reach), and to the actor's neighbours with `one` (caught at the start).
    """
    cells = reachable(actor, scene, grid, sides, budget)
    here = position(actor)
    near = [position(o) for o in enemies_adjacent(actor, scene, sides)]
    return {
        c: k
        for c, k in cells.items()
        if all(cell_dist(c, p) <= 1 for p in near) and (not one or here is None or cell_dist(c, here) <= 1)
    }


def then_block(
    actor: dict,
    cell: tuple[int, int],
    scene: Sequence[dict],
    grid: dict,
    sides: dict | None,
    *,
    budget: int,
    caught: str | None,
    moved: bool,
) -> str | None:
    """Why the move after the action to `cell` can't be played from the scene the action left, or None.

    Why the move after the action to `cell` can't be played from the scene the action left (then_cells()), in
    reach_problem()'s words "after the action", or None.
    """
    if why := move_block(actor, scene):
        return why if why == "not placed" else f"can't move: {why}"
    if caught and moved:
        return f"can't move after the action: next to {caught}, one step only"
    cell = tuple(cell)
    if cell in then_cells(actor, scene, grid, sides, budget, one=bool(caught)):
        return None
    pre = f"can't reach {fmt_cell(cell, grid)} after the action"
    return _then_reach_block(actor, cell, scene, grid, sides, budget=budget, caught=caught, pre=pre)


def _then_reach_block(
    actor: dict,
    cell: tuple[int, int],
    scene: Sequence[dict],
    grid: dict,
    sides: dict | None,
    *,
    budget: int,
    caught: str | None,
    pre: str,
) -> str | None:
    """then_block() for a cell then_cells() leaves out: the enemy's reach, the one step, or reach_problem()."""
    if cell in reachable(actor, scene, grid, sides, budget):
        here = position(actor)
        if o := next((o for o in enemies_adjacent(actor, scene, sides) if cell_dist(cell, position(o)) > 1), None):
            return f"{pre}: next to {o['name']}, stay in reach"
        if caught and cell_dist(cell, here) > 1:
            return f"{pre}: next to {caught}, one step only"
    if (
        caught
        and cell_dist(cell, position(actor)) > 1
        and not blocking(grid, cell)
        and not occupant(cell, scene, actor)
    ):
        return f"{pre}: next to {caught}, one step only"
    return reach_problem(actor, cell, scene, grid, sides, budget=budget, after=True)


def step_in_cell(c: dict, target: dict, chars: Sequence[dict], grid: dict | None = None) -> tuple[int, int] | None:
    """The cell a closing action steps into, from 2 cells away (None = no room).

    The cell a closing action steps into, from 2 cells away: next to both, the one on the line between them when
    free, else the first free one clockwise from north of the target. None = no room.
    """
    grid = grid or default_grid()
    a, t = position(c), position(target)
    line = (a[0] + round((t[0] - a[0]) / 2), a[1] + round((t[1] - a[1]) / 2))
    for cell in [line] + [(t[0] + dx, t[1] + dy) for dx, dy in DIRECTIONS.values()]:
        if (
            cell_dist(cell, t) == 1
            and cell_dist(cell, a) == 1
            and not blocking(grid, cell)
            and not occupant(cell, chars, c)
        ):
            return cell
    return None


def slip_cells(
    c: dict, target: dict, chars: Sequence[dict], grid: dict | None = None, sides: dict | None = None
) -> list:
    """The free cells one step from `c` and 2 from `target` (getting out of reach), best first.

    The free cells one step from `c` and 2 from `target` (getting out of reach), best first: farthest from
    every enemy, then clockwise from north. From the end of a stair the other end is `target`'s: every free
    neighbour on `c`'s own level is out of reach.
    """
    grid = grid or default_grid()
    a, t = position(c), position(target)
    foes = [position(o) for o in chars if o is not c and on_grid(o) and not allied(c, o, sides)] or [t]
    cells = [
        (a[0] + dx, a[1] + dy)
        for dx, dy in DIRECTIONS.values()
        if reach_dist((a[0] + dx, a[1] + dy), t, grid) >= APART
        and not blocking(grid, (a[0] + dx, a[1] + dy))
        and not occupant((a[0] + dx, a[1] + dy), chars, c)
    ]
    return sorted(cells, key=lambda x: -min(cell_dist(x, f) for f in foes))  # stable: ties keep N, NE, ... order


def snap(dx: int, dy: int) -> tuple:
    """The nearest of the 8 directions to the vector (dx, dy)."""
    if not dx and not dy:
        return 0, 0
    ang = math.atan2(dy, dx)
    k = round(ang / (math.pi / 4)) % 8
    return round(math.cos(k * math.pi / 4)), round(math.sin(k * math.pi / 4))


def push(
    target: dict,
    actor: dict,
    n: int,
    chars: Sequence[dict],
    grid: dict | None = None,
    *,
    info: dict | None = None,
    trail: dict | None = None,
) -> int:
    """Push `target` up to n cells straight away from `actor`, stopping before a blocking cell or anyone else.

    Returns the cells not covered (0 = all of them; a slide beyond them counts nothing). When a wall stops it,
    `info["against"]` gets the feature's name (a blocking cell tagged `wall`), and `info["slid"]` the cells skidded
    across past the push's own (sliding ground). `trail` (new_trail()) gets the cells they were pushed onto, and the
    blocking cell that stopped them (shoved effects).
    """
    grid = grid or default_grid()
    if position(target) is None or fixed(target):  # a fixture doesn't budge (and isn't driven back)
        return n
    way = push_way(position(actor), target, n, chars, grid)
    shoved_onto(trail, target, way.cells)
    if way.slam is not None:
        shoved_onto(trail, target, [way.slam])  # slammed into it
        wall = grid["cells"].get(way.slam)  # None off the map (a door in the edge)
        if info is not None and wall is not None and "wall" in wall.get("tags", ()):
            info["against"] = wall["name"]
    if info is not None and way.slid:
        info["slid"] = way.cells[-way.slid :]
        info["slid_on"] = shown_entry(grid, way.cells[-way.slid - 1], traps_of(target))[
            "name"
        ]  # the ground they skid on
    if way.cells:
        move_to(target, way.cells[-1], chars, grid)
    return max(0, n - len(way.cells))


class PushWay(NamedTuple):
    """push_way()'s answer: the cells moved onto, the blocking cell hit, the slide.

    `cells` in order, `slam` the blocking cell hit (None when none was), `slid` how many of the cells (the last ones)
    were a slide beyond the push.
    """

    cells: list
    slam: tuple[int, int] | None
    slid: int = 0


SLIDE_MAX = 3  # the most cells a pushed fighter skids on across sliding ground beyond the push's own


def push_way(actor_cell: tuple[int, int] | None, target: dict, n: int, chars: Sequence[dict], grid: dict) -> PushWay:
    """Where a push of up to `n` cells from `actor_cell` moves `target`, without moving them.

    The one stepping every push uses (push(), shove_cells(), the fight screen's preview): straight away from the
    actor (snap() to the 8 directions), one cell at a time, stopping before a blocking cell, anyone else, or a
    corner cut between two blocking cells. `cells` are the cells moved onto in order ([] when none, or for a fixed
    target or one off the map), `slam` the blocking cell that stopped them (None when nothing blocking did). A push
    that covers its `n` cells and ends on sliding ground goes on the same way while each cell it reaches slides, at
    most SLIDE_MAX cells more, with the same stops (`slid`: how many; a cell that doesn't slide ends it, on it).
    Open air (a level's edge) stops nothing but ends the push on it: the first open cell entered is the last (they
    fall from there: fall()). A push from the other end of a stair moves nobody: they brace on the stair.
    """
    t = position(target)
    if actor_cell is None or t is None or fixed(target) or link_adjacent(actor_cell, t, grid):
        return PushWay([], None)
    dx, dy = snap(t[0] - actor_cell[0], t[1] - actor_cell[1])
    slides = grid.get("slide_cells") or ()
    air = grid.get("open_cells") or ()
    cur, cells, slam = t, [], None
    while len(cells) < n or (cells and len(cells) < n + SLIDE_MAX and cur in slides):
        nxt = (cur[0] + dx, cur[1] + dy)
        if nxt in air and not occupant(nxt, chars, target):
            cells.append(nxt)
            break
        if blocking(grid, nxt):
            slam = nxt
            break
        if occupant(nxt, chars, target) or (
            dx and dy and blocking(grid, (cur[0] + dx, cur[1])) and blocking(grid, (cur[0], cur[1] + dy))
        ):
            break
        cur = nxt
        cells.append(cur)
    return PushWay(cells, slam, max(0, len(cells) - n))


FALL_DIE = 6  # a fall deals 1 die of this many sides per level fallen
FALL_DC = 8  # the AGI check (d10 + AGI) that keeps a faller on their feet, one level down
FALL_DC_STEP = 2  # ... and this much harder per level beyond the first


def fall_drop(cell: Sequence[int], grid: dict) -> tuple[tuple[int, int], int, bool]:
    """Where a fighter in open air on `cell` comes down, at the same x and y: (that cell, levels fallen, obstacle).

    Straight down while the cell below is open air; the first cell below that isn't stops the fall (the ground
    level's at the latest). `obstacle`: that cell blocks (a table, a counter, a wall): they hit it and land beside
    it (landing_cell()).
    """
    step = grid["h"] + 1
    air = grid.get("open_cells") or ()
    cur, n = (cell[0], cell[1] - step), 1
    while cur in air and level_of(cur, grid) > 0:
        cur, n = (cur[0], cur[1] - step), n + 1
    return cur, n, blocking(grid, cur)


def fall_dc(levels: int) -> int:
    """The AGI check a fall of `levels` asks for to stay on one's feet."""
    return FALL_DC + FALL_DC_STEP * (levels - 1)


LANDINGS = 256  # landing orders kept (_landing_order(), per map and cell); emptied when full
_LANDING: dict = {}  # (id(grid), cell) -> (grid, the standable cells of its level, nearest first)


def _landing_order(cell: tuple[int, int], grid: dict) -> list:
    """The cells of `cell`'s level one can stand on, nearest first, as a fall lands: by walking steps, distance, y, x.

    Walking steps from `cell` (0 for it) when it can be stood on, else from its standable neighbours (1 for them);
    8 directions, no corner cut between two blocking cells, no stairs (the separator rows keep it on the level).
    Cells that no walk reaches are left out: a fall never lands in the next room. Cached per map and cell.
    """
    hit = _LANDING.get((id(grid), cell))
    if hit is not None and hit[0] is grid:
        return hit[1]
    seeds = [cell] if not blocking(grid, cell) else [n for n in _neighbours(cell) if not blocking(grid, n)]
    steps = {s: 0 if s == cell else 1 for s in seeds}
    queue = list(seeds)
    for cur in queue:
        for nxt in _neighbours(cur):
            if nxt in steps or blocking(grid, nxt) or _corner_cut(grid, cur, nxt):
                continue
            steps[nxt] = steps[cur] + 1
            queue.append(nxt)
    order = sorted(steps, key=lambda x: (steps[x], cell_dist(x, cell), x[1], x[0]))
    if len(_LANDING) >= LANDINGS:
        _LANDING.clear()
    _LANDING[(id(grid), cell)] = (grid, order)
    return order


def _neighbours(cell: tuple[int, int]) -> list:
    """The 8 cells round `cell`."""
    return [(cell[0] + dx, cell[1] + dy) for dx, dy in _STEPS]


def _corner_cut(grid: dict, a: tuple[int, int], b: tuple[int, int]) -> bool:
    """A diagonal step from `a` to `b` squeezes between two blocking cells."""
    return a[0] != b[0] and a[1] != b[1] and blocking(grid, (b[0], a[1])) and blocking(grid, (a[0], b[1]))


def landing_cell(cell: tuple[int, int], c: dict, chars: Sequence[dict], grid: dict) -> tuple[int, int] | None:
    """Where `c` lands when a fall stops on `cell`: the first free cell of _landing_order() (None: nowhere).

    `cell` itself when `c` can stand there and nobody else does; else the nearest free standable cell of its level by
    walking steps from it (from beside it when it blocks), then distance, then top-left first.
    """
    cell = tuple(cell)
    return next((x for x in _landing_order(cell, grid) if not occupant(x, chars, c)), None)


def fall_landing(cell: Sequence[int], c: dict, chars: Sequence[dict], grid: dict) -> tuple:
    """A fall from the open air on `cell`: (the cell it stops on, levels fallen, obstacle, where `c` lands).

    fall_drop() then landing_cell() (the stop cell itself when no cell is free); fall() and the AI's fall_cost()
    share it.
    """
    below, n, obstacle = fall_drop(cell, grid)
    return below, n, obstacle, landing_cell(below, c, chars, grid) or below


def fall(
    c: dict, *, scene: Sequence[dict], grid: dict, trail: dict | None, dice: D.Dice, flags: list, ev: dict
) -> None:
    """`c`, forced onto open air, falls: down to fall_drop()'s cell (or the nearest free one), hurt and maybe prone.

    The AGI check first (d10 + AGI against fall_dc(); missed: prone), then FALL_DIE damage dice per level, less the
    landing cell's `soft`, through hurt() (which may draw a nerve d10). `ev["fell"]`: {name, from, to, levels,
    damage, prone, check, edge (the open air's name), level (the landing level's name), place, onto (the obstacle's
    name, when the fall hit one)}; the obstacle and the landing cell go in the trail (their `shoved` effects apply at
    the end of the turn, as for a slam).
    """
    start = position(c)
    if start is None or start not in (grid.get("open_cells") or ()):
        return
    below, n, obstacle, dest = fall_landing(start, c, scene, grid)
    edge = shown_entry(grid, start, traps_of(c))["name"]
    move_to(c, dest, scene, grid)
    shoved_onto(trail, c, [below, dest] if obstacle else [dest])
    ck = Roll().die(dice.roll("fall_check", c)).stat(c, "AGI")
    check = {"roll": ck.total, "need": fall_dc(n), "ok": ck.total >= fall_dc(n), "parts": ck.parts}
    if not check["ok"]:
        apply(c, "prone", flags)
        if "prone" not in ev.get("target_conditions", ["prone"]):
            ev["target_conditions"].append("prone")
    dmg = max(0, dice.roll("fall_damage", c, f"{n}d{FALL_DIE}") - soft_at(dest, grid))
    rec = {"name": c["name"], "id": fid(c), "from": list(start), "to": list(dest), "levels": n, "damage": dmg}
    rec |= {"prone": not check["ok"], "check": check, "edge": edge, "level": level_name(level_of(dest, grid), grid)}
    rec["place"] = place_of(dest, grid)
    if obstacle:
        rec["onto"] = shown_entry(grid, below, traps_of(c))["name"]
    if soft_at(dest, grid):
        rec["cushioned"] = shown_entry(grid, dest, traps_of(c))["name"]
    ev["fell"] = rec
    if dmg:
        hurt(c, dmg, dice, flags)


def shove_cells(
    actor: dict,
    target: dict,
    a: dict,
    chars: Sequence[dict],
    grid: dict | None = None,
    *,
    land: tuple[int, int] | None = None,
    to: tuple[int, int] | None = None,
) -> list[tuple[tuple[int, int], bool]]:
    """The cells a hit of `a` would put `target` on, as (cell, slammed), without changing anything.

    What resolve() records as the target's `shoved` cells for the action's throw landing (on `land` when it is one
    of land_cells(), else the first), drag (to `to` when drag_paths() has it, else default_drag(): the cells the
    actor leaves, the actor's start first) and push (push_way(); the blocking cell it ends against with slammed
    True), from where everyone stands now. [] for an action that moves nobody, a fixed target or one off the map.
    The cell-by-cell drag over hazards that stop the actor on the way is not foreseen (the full way is given).
    """
    grid = grid or default_grid()
    a_at, t_at = position(actor), position(target)
    if a_at is None or t_at is None or fixed(target):
        return []
    out: list = []
    if landing_action(a):
        cells = land_cells(actor, target, chars, grid)
        dest = tuple(land) if land is not None and tuple(land) in cells else (cells[0] if cells else None)
        if dest is not None and dest != t_at:
            out.append((dest, False))
    if a.get("drag"):
        prev = drag_paths(actor, target, chars, grid, a["drag"])
        dest = (
            tuple(to) if to is not None and tuple(to) in prev else default_drag(actor, target, chars, grid, a["drag"])
        )
        if dest is not None:
            way = path_to(prev, dest)
            out += [(c, False) for c in [a_at, *way[:-1]]]
    if a.get("push"):
        way = push_way(a_at, target, a["push"], chars, grid)
        out += [(c, False) for c in way.cells]
        if way.slam is not None:
            out.append((way.slam, True))
    return out


_RING = list(DIRECTIONS.values())  # the 8 neighbours, clockwise from north
CIRCLE_STEPS = 2  # steps round the target's ring (of 8) a move next to them must go to count as circling


@cache
def ring_index(dx: int, dy: int) -> int:
    """The index in _RING of the direction nearest (dx, dy)."""
    return _RING.index(snap(dx, dy))


def flank_ally(actor: dict, target: dict, chars: Sequence[dict], sides: dict | None = None) -> dict | None:
    """An ally of `actor` who can act and stands on the far side of `target`, or None.

    An ally of `actor` who can act and stands on the far side of `target` (the cell opposite the actor around
    them, or one of its two neighbours on their ring), or None. Only for a defender next to the actor.
    """
    a, t = position(actor), position(target)
    if a is None or t is None or cell_dist(a, t) != 1:
        return None
    k = ring_index(t[0] - a[0], t[1] - a[1])
    far = {(t[0] + _RING[(k + i) % 8][0], t[1] + _RING[(k + i) % 8][1]) for i in (-1, 0, 1)}
    return next(
        (
            o
            for o in chars
            if position(o) in far
            and o is not actor
            and o is not target
            and on_grid(o)
            and can_act(o)
            and not fixed(o)
            and allied(actor, o, sides)
        ),
        None,
    )


CHARGE_RUN = 2  # cells in one straight line a move needs to count as a run


def charge_run(start: tuple[int, int] | None, end: tuple[int, int] | None, grid: dict) -> bool:
    """The move from `start` to `end` could have been a run.

    The move from `start` to `end` could have been a run: 2 or more cells in one of the 8 directions, none of
    them a blocking cell.
    """
    if start is None or end is None:
        return False
    dx, dy = end[0] - start[0], end[1] - start[1]
    k = max(abs(dx), abs(dy))
    if k < CHARGE_RUN or (dx and dy and abs(dx) != abs(dy)):
        return False
    sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
    return all(not blocking(grid, (start[0] + i * sx, start[1] + i * sy)) for i in range(1, k + 1))


class DragPaths(dict):
    """drag_paths()'s {cell: the cell before it on the way}, plus `ways`.

    drag_paths()'s {cell: the cell before it on the way}, plus `ways`: {cell: the cells the actor enters to get
    there, in order}, each destination's own straightest way (path_to() reads it).
    """

    ways: dict


def deviation(start: tuple[int, int], dest: tuple[int, int], cell: tuple[int, int]) -> int:
    """How far `cell` is off the straight line from `start` to `dest`.

    How far `cell` is off the straight line from `start` to `dest`: the squared cross product of their offsets
    from `start` (0 on the line). move_path() and drag_paths() keep the way whose cells add up to the least.
    """
    cr = (dest[0] - start[0]) * (cell[1] - start[1]) - (dest[1] - start[1]) * (cell[0] - start[0])
    return cr * cr


def drag_paths(actor: dict, target: dict, chars: Sequence[dict], grid: dict | None = None, n: int = 1) -> dict:
    """Where `actor` can drag `target` to with a drag of up to `n` cells.

    Where `actor` can drag `target` to with a drag of up to `n` cells: {cell: the cell before it on the way},
    free cells only (nobody's, walls excluded, the one being dragged excepted: they follow), no zone of control,
    no cutting a corner between two blocking cells. The actor ends on the cell, the defender on the one before.
    Each cell's way is, among the ways of fewest steps, the straightest (the least sum of deviation() over the
    cells entered), then the one through the cells nearest the line, then reading order (the result's `ways`).
    Nowhere across a stair: the defender on the other end braces (link_adjacent()).
    """
    grid = grid or default_grid()
    start = position(actor)
    out = DragPaths()
    out.ways = {}
    if start is None or ((t := position(target)) is not None and link_adjacent(start, t, grid)):
        return out
    taken = {position(o) for o in chars if o is not actor and o is not target and on_grid(o)}
    level, parents, frontier = {start: 0}, {}, [start]
    for k in range(1, n + 1):
        found: dict = {}  # new cell -> the frontier cells it can be reached from
        for x, y in frontier:
            for dx, dy in DIRECTIONS.values():
                c = (x + dx, y + dy)
                if c in level or c in taken or blocking(grid, c):
                    continue
                if dx and dy and blocking(grid, (x + dx, y)) and blocking(grid, (x, y + dy)):
                    continue
                found.setdefault(c, []).append((x, y))
        for c in found:
            level[c] = k
        parents.update(found)
        frontier = list(found)
    for dest in parents:  # in the order found: by steps, then the search's order
        k = level[dest]
        ex, ey = start[0] + (dest[0] - start[0]) * (k - 1) / k, start[1] + (dest[1] - start[1]) * (k - 1) / k
        best: dict = {start: (0, ())}  # cell -> (deviation so far, the way to it)
        for cell in [*sorted((c for c in parents if level[c] < k), key=level.get), dest]:
            options = [(best[p][0], p) for p in parents[cell] if p in best]
            if not options:
                continue
            if cell == dest:  # the last step: the old rule (nearest the line, then reading order) breaks ties
                d, p = min(options, key=lambda o: (o[0], (o[1][0] - ex) ** 2 + (o[1][1] - ey) ** 2, o[1][1], o[1][0]))
            else:
                d, p = min(options, key=lambda o: o[0])
            best[cell] = (d + deviation(start, dest, cell), best[p][1] + (cell,))
        way = best[dest][1]
        out.ways[dest] = list(way)
        out[dest] = way[-2] if len(way) > 1 else start
    return out


def drag_steps(prev: dict, cell: tuple[int, int]) -> int:
    """The steps of the way to `cell` in `prev` (drag_paths())."""
    n = 0
    while cell in prev:
        cell, n = prev[cell], n + 1
    return n


def default_drag(
    actor: dict, target: dict, chars: Sequence[dict], grid: dict | None = None, n: int = 1
) -> tuple[int, int] | None:
    """Where a drag goes when no cell is given (None = nowhere).

    Where a drag goes when no cell is given: as far as it can, preferring a cell next to a wall (the next
    move may be a slam), then the first in reading order. None = nowhere.
    """
    grid = grid or default_grid()
    prev = drag_paths(actor, target, chars, grid, n)
    if not prev:
        return None
    return min(prev, key=lambda c: (not near_cell(c, "wall", grid), -drag_steps(prev, c), c[1], c[0]))


def drag_problem(
    a: dict, actor: dict, target: dict | None, to: tuple[int, int] | None, others: Sequence[dict], *, grid: dict | None
) -> str | None:
    """A drag needs a free cell to go to: the one given (`to`), or any (none across a stair: it moves nobody)."""
    if not a.get("drag") or target is None or position(actor) is None or position(target) is None:
        return None
    grid = grid or default_grid()
    across = link_adjacent(position(actor), position(target), grid)
    scene = full_scene(actor, target, others)
    prev = drag_paths(actor, target, scene, grid, a["drag"])
    if to is None:
        return None if prev or across else "nowhere to drag them"
    if tuple(to) in prev:
        return None
    return _drag_miss(tuple(to), actor, target, scene, grid, across=across)


def _drag_miss(
    to: tuple[int, int], actor: dict, target: dict, scene: Sequence[dict], grid: dict, *, across: bool
) -> str:
    """drag_problem()'s reason a drag can't end on `to`."""
    pre = f"can't drag to {fmt_cell(to, grid)}"
    if across:
        return f"{pre}: they brace on the stairs"
    if blocking(grid, to):
        return f"{pre}: blocked"
    if (o := occupant(to, scene, target)) and o is not actor:
        return f"{pre}: taken by {o['name']}"
    return f"{pre}: too far"


def landing_action(a: dict) -> bool:
    """A throw: from a clinch to striking distance, the defender ending prone."""
    return (
        a.get("range") == ["clinch"]
        and a.get("set_range") == "striking"
        and any((e if isinstance(e, str) else e.get("cond")) == "prone" for e in a.get("on_hit", []))
    )


def land_cells(actor: dict, target: dict, chars: Sequence[dict], grid: dict | None = None) -> list:
    """The free cells a thrown defender can land on.

    The free cells a thrown defender can land on: next to the actor, first the one behind them (opposite the
    defender), then clockwise. None across a stair: the defender on the other end braces (link_adjacent()).
    """
    grid = grid or default_grid()
    a, t = position(actor), position(target)
    if a is None or t is None or link_adjacent(a, t, grid):
        return []
    k = ring_index(a[0] - t[0], a[1] - t[1])
    cells = [(a[0] + _RING[(k + i) % 8][0], a[1] + _RING[(k + i) % 8][1]) for i in range(8)]
    air = grid.get("open_cells") or ()  # thrown over the edge: they fall (fall())
    return [c for c in cells if (not blocking(grid, c) or c in air) and not occupant(c, chars, target)]


def throw_dist(actor: dict, target: dict, grid: dict | None = None) -> int | None:
    """shot_dist() between where `actor` and `target` stand (None when one has no cell)."""
    pa, pt = position(actor), position(target)
    return None if pa is None or pt is None else shot_dist(pa, pt, grid)


def range_mod(weapon: dict, actor: dict, target: dict, grid: dict | None = None) -> int:
    """An object's to-hit modifier at the current distance.

    An object's to-hit modifier at the current distance: its `far` key from THROW_RANGE cells (taking
    precedence; across levels by shot_dist() on `grid`), else the one for the range word.
    """
    mods, d = weapon.get("range_mod", {}), throw_dist(actor, target, grid)
    if "far" in mods and d is not None and d >= THROW_RANGE:
        return mods["far"]
    return mods.get(get_range(actor, target), 0)


def clear_hold(c: dict) -> None:
    """The submission on c is over: no progress, no hold effects at the end of their turns."""
    st(c)["submission_progress"] = 0
    st(c)["submission_hold"] = None
    st(c)["submission_by"] = None


def release_pin(c: dict) -> None:
    """`c` is free of the pin (and of any hold on them)."""
    st(c)["pinned_by"] = None
    st(c)["conditions"].pop("pinned", None)
    clear_hold(c)


def held_by(h: dict, others: Sequence[dict]) -> list:
    """The characters h is holding down: pinned by h, or caught in a submission h applied."""
    return [
        o
        for o in others
        if fid(o) != fid(h)
        and (st(o).get("pinned_by") == fid(h) or (st(o).get("submission_hold") or {}).get("by") == fid(h))
    ]


def pass_out(c: dict, turns: int, flags: list) -> None:
    """Choked out: can't act for `turns` of their own turns.

    Drops what they hold; the hold on them is over. The next cleanup() ends their clinches, and the pin with them,
    once (let_go()); the holder can clinch them again and follow up.
    """
    s = st(c)
    s["conditions"]["unconscious"] = turns
    if s.get("holding"):
        flags.append(f"{c['name']} drops {s['holding']['name']}")
        drop_held(c)
    clear_hold(c)
    flags.append(f"{fid(c)}:unconscious")


def wake(c: dict, flags: list) -> None:
    """Back from unconscious (timer ran out or woken early): groggy."""
    if "unconscious" in st(c)["conditions"]:
        del st(c)["conditions"]["unconscious"]
        flags.append(f"{fid(c)}:woke_up")
        apply(c, "dazed", flags)


def clinched(c: dict) -> bool:
    """`c` is in a clinch with someone."""
    return any(r == "clinch" for r in st(c)["range"].values())


def bleeds(c: dict) -> list:
    """Remaining turns of each bleeding instance (conditions["bleeding"] is a list; old sheets stored an int)."""
    v = st(c)["conditions"].get("bleeding")
    return [] if v is None else v if isinstance(v, list) else [v]


def apply(c: dict, cond: str, flags: list, turns: int | None = None) -> None:
    """Give `c` the condition for `turns` of their turns (default: the CONDITIONS table).

    Conditions that last until removed (prone, pinned, cornered, ...) ignore `turns`. `unconscious` knocks them out
    through pass_out() (flag, dropped object, hold over), whatever inflicted it: a submission, an on_hit/on_crit, a
    hold's effects.
    """
    s = st(c)
    if cond == "pinned" and fixed(c):  # nothing to hold down
        return
    default = CONDITIONS[cond][2]
    timer = default if default is None else (turns or default)
    if cond == "unconscious":  # knocked out by a hit: the same as being choked out
        if s["hp"] > 0:  # down (or dead) already says more
            pass_out(c, timer, flags)
        return
    if cond == "bleeding":  # instances stack, each keeps its own timer
        s["conditions"]["bleeding"] = [*bleeds(c), timer]
        return
    if cond == "prone" and s.get("holding"):
        flags.append(f"{c['name']} drops {s['holding']['name']}")
        drop_held(c)
    s["conditions"][cond] = timer
    if cond == "winded":
        s["stamina"] = max(0, s["stamina"] - 2)


def cond_entries(entries: list, margin: int | None = None) -> list[tuple[str, int | None]]:
    """(condition, turns) for each entry of a condition list: a name, or {cond, min_margin, turns}.

    Entries whose min_margin the roll didn't reach are left out (margin None = no roll: everything applies).
    """
    out = []
    for e in entries:
        if isinstance(e, str):
            out.append((e, None))
        elif margin is None or margin >= e.get("min_margin", 0):
            out.append((e["cond"], e.get("turns")))
    return out


def apply_all(c: dict, entries: list, flags: list) -> list[str]:
    """Apply (condition, turns) pairs to `c`; returns the condition names.

    Apply (condition, turns) pairs to `c`: every bleeding entry is its own instance, any other condition is
    applied once (the longest of its timers). Returns the condition names, in order, once each.
    """
    order, timers, bleeding = [], {}, []
    for cond, turns in entries:
        if cond == "pinned" and fixed(c):  # a fixture is never pinned (apply() ignores it too)
            continue
        if cond == "bleeding":
            bleeding.append(turns)
            continue
        if cond not in timers:
            order.append(cond)
            timers[cond] = turns
        else:
            default = CONDITIONS[cond][2] or 0
            timers[cond] = max(timers[cond] or default, turns or default) or None
    for cond in order:
        apply(c, cond, flags, timers[cond])
    for turns in bleeding:
        apply(c, "bleeding", flags, turns)
    return order + (["bleeding"] if bleeding else [])


def check_action_conditions(a: dict) -> str | None:
    """Why action `a` can't be loaded, or None.

    Why action `a` can't be loaded (schema.LooseAction: unknown condition or malformed condition entry,
    `narration`, the shape of the tag requirements), or None. The full rules are schema.Action
    (balance.engine_errors()).
    """
    return schema.action_condition_error(a)


# band(): the hp share above which a fighter is fresh, hurt, badly hurt (else barely standing), and the stamina
# share above which they are fresh, tiring (else exhausted)
HP_FRESH, HP_HURT, HP_BADLY = 0.75, 0.45, 0.2
SP_FRESH, SP_TIRING = 0.6, 0.25


def band(c: dict) -> dict:
    """How `c` stands, for the outcome: HP, stamina and their bands, conditions, grips, cell."""
    s = st(c)
    hp = s["hp"] / s["max_hp"]
    sp = s["stamina"] / s["max_stamina"]
    return {
        "hp": s["hp"],
        "max_hp": s["max_hp"],
        "dead": dead(c),
        "knockdowns": s.get("knockdowns", 0),
        "hp_band": "dead"
        if dead(c)
        else "down"
        if s["hp"] <= 0
        else "fresh"
        if hp > HP_FRESH
        else "hurt"
        if hp > HP_HURT
        else "badly hurt"
        if hp > HP_BADLY
        else "barely standing",
        "stamina": s["stamina"],
        "max_stamina": s["max_stamina"],
        "stamina_band": "fresh" if sp > SP_FRESH else "tiring" if sp > SP_TIRING else "exhausted",
        "conditions": sorted(s["conditions"]),
        "bleeding_stacks": len(bleeds(c)),
        "holding": (s["holding"] or {}).get("name"),
        "range": dict(s["range"]),
        "position": s.get("position"),
        "died_at": s.get("died_at"),
        "pinned_by": s.get("pinned_by"),
    }


# --------------------------------------------------------------------------- legality


def why_not_scene(  # noqa: PLR0917  the engine's API: the apps, the docs' library use and the tests pass its arguments positionally
    a: dict,
    actor: dict,
    target: dict | None,
    env: set,
    obj: dict | None,
    others: Sequence[dict] = (),
    compel_target: dict | None = None,
    *,
    to: tuple[int, int] | None = None,
    then: tuple[int, int] | None = None,
    sides: dict | None = None,
    grid: dict | None = None,
    skip_base: bool = False,
) -> str | None:
    """Why `actor` can't use `a` on `target` now (None = legal).

    `others` are the other sheets in the scene; `compel_target` is who a `compel: {target: "choose"}` action sends the
    defender after (checked only when given, so option listings don't need one). `to` is the cell the actor moves to
    first (the action is then judged from there, on copies), or the destination of a movement action (`move`); `then`
    the cell they move to after the action (then_problem(): only what the action can't change; the rest is judged after
    the roll); `sides` the fight's sides (zone of control), `grid` the map (default arena). `skip_base`: the checks that
    don't depend on where anyone stands were made already (base_problem()).
    """
    moving = to is not None and not a.get("move") and not a.get("drag") and tuple(to) != position(actor)
    if moving and (why := reach_problem(actor, to, full_scene(actor, target, others), grid, sides)):
        return why
    if then is not None and (why := then_problem(a, actor, target, to, then, others=others, sides=sides, grid=grid)):
        return why
    if moving:
        scene = full_scene(actor, target, others)
        copies = copy_fighters(scene, private=False)
        mirror = {id(c): x for c, x in zip(scene, copies, strict=True)}
        me = mirror[id(actor)]
        move_to(me, to, copies, grid)
        return why_not_scene(
            a,
            me,
            mirror.get(id(target), target),
            env,
            obj,
            [mirror.get(id(o), o) for o in others],
            mirror.get(id(compel_target), compel_target),
            sides=sides,
            grid=grid,
            skip_base=skip_base,
        )
    return (
        why_not_free(a, actor, target, env, obj, others=others, grid=grid, skip_base=skip_base)
        or movement_problem(a, actor, target, to, others, sides=sides, grid=grid)
        or drag_problem(a, actor, target, to, others, grid=grid)
        or compel_target_problem(a, target, compel_target)
        or compelled_block(a, actor, target, env, others, grid=grid)
    )


def full_scene(actor: dict, target: dict | None, others: Sequence[dict]) -> list:
    """Everyone in the scene once: the others, the target, the actor."""
    out = []
    for c in (*others, target, actor):
        if c is not None and all(c is not x for x in out):
            out.append(c)
    return out


def movement_problem(
    a: dict,
    actor: dict,
    target: dict | None,
    to: tuple[int, int] | None,
    others: Sequence[dict],
    *,
    sides: dict | None,
    grid: dict | None,
) -> str | None:
    """A movement action (`move`) needs somewhere to go.

    A movement action (`move`) needs somewhere to go: the cell given (`to`), or a default destination that
    gains ground (toward the target for a dash, away for a disengage).
    """
    if not a.get("move"):
        return None
    scene = full_scene(actor, target, others)
    if why := move_block(actor, scene):
        return why if why == "not placed" else f"can't move: {why}"
    if to is not None:
        return _move_to_problem(a, actor, to, scene, grid, sides=sides)
    if target is None:
        return "needs a cell to move to"
    if default_destination(a, actor, target, scene, grid, sides=sides) is None:
        return f"nowhere to go {'closer to' if a['move'] == 'dash' else 'farther from'} {target['name']}"
    return None


def _move_to_problem(
    a: dict, actor: dict, to: tuple[int, int], scene: Sequence[dict], grid: dict | None, *, sides: dict | None
) -> str | None:
    """movement_problem() for a given cell: why the move can't end on `to`."""
    cells = move_cells(a, actor, scene, grid, sides)
    if tuple(to) in cells and tuple(to) != position(actor):
        return None
    if tuple(to) == position(actor):
        return "the move needs another cell to go to"
    if a["move"] == "dash":
        return reach_problem(actor, to, scene, grid, sides, budget=2 * speed(actor))
    near = [fid(o) for o in enemies_adjacent(actor, scene, sides)]
    return reach_problem(actor, to, scene, grid, sides, ignore=near)


def base_problem(a: dict, actor: dict, s: dict, env: set) -> str | None:
    """The first checks of why_not_free(): the ones about the actor and the action only.

    The first checks of why_not_free(): the ones about the actor and the action only, not about where anyone
    stands (alive, awake, stamina, stance, type, tags, stats, conditions, the scene's tags, the hands). `env` has
    the map's tags in it already. The same answer from every cell the actor could walk to.
    """
    if why := _awake_problem(actor, s):
        return why
    if why := _stance_problem(a, actor, s):
        return why
    req = a.get("requires", {})
    if why := _self_requires_problem(req, actor):
        return why
    return _scene_requires_problem(req, s, env)


def _awake_problem(actor: dict, s: dict) -> str | None:
    """base_problem(): dead, down, unconscious."""
    if dead(actor):
        return "actor is dead"
    if s["hp"] <= 0:
        return "actor is down"
    if "unconscious" in s["conditions"]:
        return "actor is unconscious"
    return None


def _stance_problem(a: dict, actor: dict, s: dict) -> str | None:
    """base_problem(): the stamina the action costs, and the ground or a pin the actor is held to."""
    if a.get("cost", 0) > s["stamina"]:
        return f"not enough stamina ({s['stamina']}/{a.get('cost', 0)})"
    if has(actor, "prone") and not a.get("allow_prone"):
        return "actor is on the ground"
    if has(actor, "pinned") and not a.get("allow_pinned"):
        return "actor is pinned"
    return None


def _self_requires_problem(req: dict, actor: dict) -> str | None:
    """base_problem(): the action's requirements on the actor (type, tags, stats, conditions)."""
    if req.get("self_type") and creature_type(actor) not in req["self_type"]:
        return f"actor is not {' or '.join(req['self_type'])}"
    if why := tags_problem(req, actor, "actor", "self"):
        return why
    for k, v in req.get("min_stat", {}).items():
        if actor["stats"][k] < v:
            return f"needs {k} {v} (has {actor['stats'][k]})"
    for c in req.get("self_has", []):
        if not has(actor, c):
            return f"actor is not {c}"
    for c in req.get("self_not", []):
        if has(actor, c):
            return f"actor is {c}"
    return None


def _scene_requires_problem(req: dict, s: dict, env: set) -> str | None:
    """base_problem(): the action's requirements on the scene's tags and the actor's hands."""
    if req.get("env_tag") and req["env_tag"] not in env:
        return f"scene has no '{req['env_tag']}' (pass --env)"
    if req.get("holding_tag"):
        held = s.get("holding") or {}
        if req["holding_tag"] not in held.get("tags", []):
            return f"actor is not holding something {req['holding_tag']}"
    if req.get("not_holding") and s.get("holding"):
        return "actor's hands are full"
    return None


def why_not_free(
    a: dict,
    actor: dict,
    target: dict | None,
    env: set,
    obj: dict | None,
    *,
    others: Sequence[dict] = (),
    grid: dict | None = None,
    skip_base: bool = False,
) -> str | None:
    """Legality ignoring any compulsion the actor is under (from where the actor stands).

    `skip_base` leaves out base_problem(), for a caller that has checked it already (it doesn't depend on the cell).
    """
    grid = grid or default_grid()
    env = set(env) | set(grid.get("tags", ()))  # the scene's tags: --env and the map's own
    s = st(actor)
    if not skip_base and (why := base_problem(a, actor, s, env)):
        return why
    req = a.get("requires", {})
    if why := _own_problem(a, actor, obj, s, req, grid=grid):
        return why
    if a.get("target", "opponent") == "self":
        return None
    return _target_problem(a, actor, target, others, req, grid=grid)


def _own_problem(a: dict, actor: dict, obj: dict | None, s: dict, req: dict, *, grid: dict) -> str | None:
    """why_not_free(): the actor's clinch, reach and surroundings, footing, and the object it picks up."""
    if why := _clinch_problem(actor, s, req):
        return why
    if rooted(actor) and (slipping(a) or a.get("flee")):  # the actor's own way out: a rooted one can't take it
        return "rooted"
    if why := near_problem(actor, req.get("self_near", []), "actor", grid):
        return why
    return _pickup_problem(a, actor, obj)


def _clinch_problem(actor: dict, s: dict, req: dict) -> str | None:
    """why_not_free(): in or out of a clinch, within anyone's reach."""
    if req.get("not_clinched") and clinched(actor):
        return "actor is in a clinch"
    if req.get("clinched") and not clinched(actor):
        return "actor is not in a clinch"
    if req.get("not_in_reach"):
        near = sorted(n for n, r in s["range"].items() if r != "apart")
        if near:
            return f"actor is within reach of {', '.join(near)}"
    return None


def _pickup_problem(a: dict, actor: dict, obj: dict | None) -> str | None:
    """why_not_free(): a pick-up needs an object within reach that the actor can handle."""
    if a.get("picks_up") and not obj:
        return "needs --object"
    if a.get("picks_up") and (why := out_of_reach(actor, obj)):
        return why
    if a.get("picks_up") and obj_unmet(actor, obj):
        return f"can't handle {obj['name']}: needs " + ", ".join(obj_unmet(actor, obj))
    return None


def _target_problem(
    a: dict, actor: dict, target: dict | None, others: Sequence[dict], req: dict, *, grid: dict
) -> str | None:
    """why_not_free() for an action on a defender: there is one, alive, at the right range, of the right kind."""
    if target is None:
        return "needs a defender"
    if dead(target):
        return "defender is dead"
    if why := _range_problem(a, actor, target, others, grid):
        return why
    if why := _defender_kind_problem(a, target, req, grid):
        return why
    if why := _defender_conditions_problem(target, req):
        return why
    return _defender_hold_problem(a, actor, target, others, req)


def _range_problem(a: dict, actor: dict, target: dict, others: Sequence[dict], grid: dict) -> str | None:
    """why_not_free(): the throw's range, the action's ranges, closing in, line of sight."""
    if a.get("held_after") == "drop" and (d := throw_dist(actor, target, grid)) is not None and d > THROW_RANGE:
        return "too far to throw"
    r = get_range(actor, target)
    if r not in a.get("range", RANGES):
        return f"wrong range ({r}; needs {'/'.join(a.get('range', RANGES))})"
    if (
        r == "apart"
        and closing(a)
        and (d := dist(actor, target, grid)) is not None
        and (why := _close_in_problem(actor, target, others, grid, d))
    ):
        return why
    if r == "apart" and (why := sight_problem(a, actor, target, grid)):  # nobody is out of sight within reach
        return why
    return None


def _close_in_problem(actor: dict, target: dict, others: Sequence[dict], grid: dict, d: int) -> str | None:
    """why_not_free(): a closing action from `d` cells away needs to be 2 away, free to move, with room to step in."""
    if d > CLOSE_IN:
        return f"too far to close in ({d} cells; needs 2)"
    if (why := move_block(actor, full_scene(actor, target, others))) and d == CLOSE_IN:
        return f"can't move: {why}"
    if d == CLOSE_IN and step_in_cell(actor, target, full_scene(actor, target, others), grid) is None:
        return "no room to close in"
    return None


def _defender_kind_problem(a: dict, target: dict, req: dict, grid: dict) -> str | None:
    """why_not_free(): the defender's type, a fixture's refusals, its tags and surroundings."""
    if req.get("target_type") and creature_type(target) not in req["target_type"]:
        return f"defender is not {' or '.join(req['target_type'])}"
    if fixed(target) and (why := fixture_problem(a, target)):
        return why
    if why := tags_problem(req, target, "defender", "target"):
        return why
    if why := near_problem(target, req.get("target_near", []), "defender", grid):
        return why
    return None


def _defender_conditions_problem(target: dict, req: dict) -> str | None:
    """why_not_free(): the conditions the defender must have, must not have, or one group of."""
    for c in req.get("target_has", []):
        if not has(target, c):
            return f"defender is not {c}"
    for c in req.get("target_not", []):
        if has(target, c):
            return f"defender is {c}"
    groups = [[g] if isinstance(g, str) else g for g in req.get("target_has_any", [])]
    if groups and not any(all(has(target, c) for c in g) for g in groups):
        return "defender needs one of: " + " / ".join("+".join(g) for g in groups)
    return None


def _defender_hold_problem(a: dict, actor: dict, target: dict, others: Sequence[dict], req: dict) -> str | None:
    """why_not_free(): the defender pinned by the actor, holding something, holding someone down."""
    if req.get("target_pinned_by_self") and st(target).get("pinned_by") != fid(actor):
        return "defender is not pinned by actor"
    if req.get("target_holding") and not st(target).get("holding"):
        return "defender is not holding anything"
    if (req.get("target_pins_someone") or a.get("interrupt") is not None) and not held_by(target, others):
        return "defender is not holding anyone down"
    return None


def fixture_problem(a: dict, target: dict) -> str | None:
    """What a fixed defender refuses: being moved, grappled or compelled.

    What a fixed defender refuses: being moved (a drag, a throw), grappled (clinched, pinned, held, submitted)
    or compelled.
    """
    if a.get("drag") or landing_action(a):
        return f"{target['name']} can't be moved"
    pins = any(e == "pinned" for e, _ in cond_entries(a.get("on_hit", []) + a.get("on_crit", [])))
    if (
        a.get("set_range") == "clinch"
        or a.get("submission")
        or a.get("requires", {}).get("target_pinned_by_self")
        or pins
    ):
        return f"{target['name']} can't be grappled"
    if a.get("compel"):
        return f"{target['name']} can't be compelled"
    return None


def sight_problem(a: dict, actor: dict, target: dict, grid: dict) -> str | None:
    """An opponent action used from 2 or more cells away needs line of sight to the defender.

    An opponent action used from 2 or more cells away needs line of sight to the defender (sees()), unless it
    is a movement action (it goes there) or a closing one (it steps in first).
    """
    pa, pt = position(actor), position(target)
    if pa is None or pt is None or reach_dist(pa, pt, grid) < APART or a.get("move") or closing(a):
        return None
    return None if sees(pa, pt, grid) else f"can't see {target['name']}"


# --------------------------------------------------------------------------- compulsion

# a character who wants to yield is compelled (by nobody) to get away: out of the clinch, out of reach, gone
YIELD_COMPEL = {
    "actions": ["break_free", "back_off", "flee"],
    "turns": 3,
    "fallback": "free",
    "resist": {"stat": "NRV", "dc": 9},
}
PLACEHOLDER_OBJ = {"name": "object", "tags": []}


def compel_spec(a: dict) -> dict | None:
    """The action's `compel` with defaults, or None.

    The action's `compel` with defaults: category (str or list) and/or actions (ids) say what the defender
    must use, target free|actor|choose, turns, min_margin, fallback free|skip, resist {stat, dc} (required by
    the validators; NRV vs 8 if missing), broken_by_damage (optional).
    """
    c = a.get("compel")
    if not c:
        return None
    cats = c.get("category", [])
    return {
        "category": [cats] if isinstance(cats, str) else list(cats),
        "actions": list(c.get("actions", [])),
        "target": c.get("target", "free"),
        "turns": c.get("turns", 1),
        "min_margin": c.get("min_margin", 0),
        "fallback": c.get("fallback", "free"),
        "resist": {"stat": "NRV", "dc": NERVE_DC, **(c.get("resist") or {})},
        "broken_by_damage": c.get("broken_by_damage"),
    }


def compulsion(c: dict) -> dict | None:
    """The compulsion `c` is under (current_status["compelled"]), while the condition lasts."""
    if "compelled" not in st(c)["conditions"]:
        return None
    return st(c).get("compelled")


def end_compulsion(c: dict) -> None:
    """`c` is no longer compelled."""
    st(c)["conditions"].pop("compelled", None)
    st(c).pop("compelled", None)


def compel_what(comp: dict) -> str:
    """`a strike action or haymaker`: what the compulsion asks for, for beats and reasons."""
    return " or ".join([f"a {cat} action" for cat in comp.get("category", [])] + list(comp.get("actions", [])))


def obeys(comp: dict, a: dict, target: dict | None) -> bool:
    """Action `a` on `target` is what the compulsion asks for. Self actions ignore the forced target."""
    if a["category"] not in comp.get("category", []) and a["id"] not in comp.get("actions", []):
        return False
    if a.get("target", "opponent") == "self" or not comp.get("target"):
        return True
    return target is not None and fid(target) == comp["target"]


def can_comply(actor: dict, env: set, scene: Sequence[dict], grid: dict | None = None) -> bool:
    """Some action the actor is compelled to use is legal now, on someone in `scene`.

    Some action the actor is compelled to use is legal now, on someone in `scene` (pick-ups are checked
    against a placeholder object).
    """
    comp = compulsion(actor)
    for a in all_actions(actor):
        if a.get("target", "opponent") == "self":
            ok = obeys(comp, a, None) and not why_not_free(
                a, actor, None, env, PLACEHOLDER_OBJ, others=scene, grid=grid
            )
        else:
            ok = any(
                t is not actor
                and obeys(comp, a, t)
                and not why_not_free(a, actor, t, env, PLACEHOLDER_OBJ, others=scene, grid=grid)
                and not movement_problem(a, actor, t, None, scene, sides=None, grid=grid)
                for t in scene
            )
        if ok:
            return True
    return False


def scene_of(target: dict | None, others: Sequence[dict]) -> list:
    """`others` with `target` added when it isn't among them."""
    return list(others) + ([target] if target is not None and all(o is not target for o in others) else [])


def compelled_block(
    a: dict, actor: dict, target: dict | None, env: set, others: Sequence[dict], *, grid: dict | None = None
) -> str | None:
    """A compelled actor may only use what they are compelled to.

    When nothing of that kind is legal, the fallback decides: `free` lifts it for the turn, `skip` blocks everything
    (the turn is lost: upkeep).
    """
    comp = compulsion(actor)
    if not comp or obeys(comp, a, target):
        return None
    stuck = not can_comply(actor, env, scene_of(target, others), grid)
    if stuck and comp.get("fallback", "free") == "free":
        return None
    scene = [actor, *scene_of(target, others)]
    who = f" against {name_in(comp['target'], scene)}" if comp.get("target") else ""
    src = f"compelled by {name_in(comp['by'], scene)}" if comp.get("by") else comp.get("name", "compelled")
    if stuck:
        return f"{src}: may only use {compel_what(comp)}{who}, and can't: the turn is lost (upkeep)"
    return f"{src}: may only use {compel_what(comp)}{who}"


def compel_stuck(c: dict, env: set, others: Sequence[dict]) -> bool:
    """`c` is compelled with fallback skip and can't comply: their turn is lost (callers run upkeep())."""
    comp = compulsion(c)
    return bool(comp and can_act(c) and comp.get("fallback", "free") == "skip" and not can_comply(c, env, list(others)))


def fixed_idle(c: dict, env: set, others: Sequence[dict], grid: dict | None = None, sides: dict | None = None) -> bool:
    """`c` is a fixture that can act but has nothing legal to do.

    `c` is a fixture that can act but has nothing legal to do (nobody in reach or in sight who isn't on its side: a
    trap never turns on its own side): its turn is skipped (callers run upkeep()), as it has no `wait`.
    """
    if not fixed(c) or not can_act(c):
        return False
    scene = [o for o in others if o is not c]
    foes = [o for o in scene if not allied(c, o, sides)]
    for a in all_actions(c):
        targets = [None] if a.get("target", "opponent") == "self" else foes
        if any(not why_not_scene(a, c, t, env, PLACEHOLDER_OBJ, scene, sides=sides, grid=grid) for t in targets):
            return False
    return True


def name_in(i: str, chars: Iterable[dict]) -> str:
    """The name of the fighter with id `i` among `chars` (the id itself when none is: said, not looked up)."""
    return next((c["name"] for c in chars if fid(c) == i), i)


def record_ids(ev: dict) -> set[str]:
    """Every fighter id the outcome record `ev` mentions: its fighter fields, the states' grips, tag flags' subjects."""
    ids = {ev.get("actor"), ev.get("target"), ev.get("flanked_by"), *ev.get("released", ())}
    ids |= {*ev.get("kept_down_by", ()), *(x.get("vs") for x in ev.get("contests", ()))}
    ids.add((ev.get("compelled") or {}).get("target"))
    for key in ("moved", "moved_after"):
        ids |= {(ev.get(key) or {}).get(k) for k in MOVED_FIGHTERS}
    for key in ("actor_state", "target_state"):
        s = ev.get(key) or {}
        ids |= {*(s.get("range") or {}), s.get("pinned_by")}
    ids |= {f.rpartition(":")[0] for f in ev.get("flags", ()) if ":" in f}
    return {i for i in ids if isinstance(i, str) and i}


def name_all(ev: dict, scene: Iterable[dict]) -> None:
    """`ev["names"]` filled for every fighter of `scene` the record mentions (record_ids())."""
    ids = record_ids(ev)
    names = ev.setdefault("names", {})
    for c in scene:
        if fid(c) in ids:
            names.setdefault(fid(c), c["name"])


def name_ref(ev: dict, c: dict) -> str:
    """`c`'s id, for a fighter field of the outcome record `ev`, with their name recorded in `ev["names"]`."""
    ev.setdefault("names", {})[fid(c)] = c["name"]
    return fid(c)


def forget_target(c: dict, gone: str) -> bool:
    """`gone` (an id) is dead or left the fight: a compulsion to go after them loses the target.

    `gone` is dead or left the fight: a compulsion to go after them keeps its kind of action but loses the
    target (otherwise a `skip` victim would lose every remaining turn). True if it changed.
    """
    comp = compulsion(c)
    if comp and comp.get("target") == gone:
        comp["target"] = None
        return True
    return False


def compel_target_problem(a: dict, target: dict | None, compel_target: dict | None) -> str | None:
    """Why the --compel-target of a `choose` compulsion can't be the one, or None."""
    spec = compel_spec(a)
    if not spec or spec["target"] != "choose" or compel_target is None:
        return None
    if dead(compel_target):
        return f"{compel_target['name']} is dead"
    if target is not None and fid(compel_target) == fid(target):
        return "the defender can't be compelled to go after themselves"
    return None


def compel(actor: dict, target: dict, a: dict, compel_target: dict | None, flags: list, *, ev: dict) -> None:
    """A compel action landed: the defender must use what it asks for on their next `turns` turns.

    Copied onto their sheet (current_status["compelled"]) because their turns can't see the action; independent of the
    compeller from now on. A new compulsion replaces the old one.
    """
    spec = compel_spec(a)
    forced_c = {"free": None, "actor": actor, "choose": compel_target}[spec["target"]]
    forced = fid(forced_c) if forced_c else None
    comp = {
        "by": fid(actor),
        "action": a["id"],
        "name": a["name"],
        "category": spec["category"],
        "actions": spec["actions"],
        "target": forced,
        "fallback": spec["fallback"],
        "resist": spec["resist"],
        "broken_by_damage": spec["broken_by_damage"],
    }
    st(target)["compelled"] = comp
    st(target)["conditions"]["compelled"] = spec["turns"]
    flags.append(f"{name_ref(ev, target)}:compelled")
    ev["compelled"] = {
        "what": compel_what(comp),
        "target": name_ref(ev, forced_c) if forced_c else None,
        "turns": spec["turns"],
    }


def want_to_yield(c: dict, flags: list) -> None:
    """Failed nerve: `<name>:wants_to_yield`, and a YIELD_COMPEL compulsion.

    Failed nerve: `<name>:wants_to_yield`, and a YIELD_COMPEL compulsion to break free, back off or flee
    (replacing any other compulsion). Characters with willing_to_yield false never get here.
    """
    flags.append(f"{fid(c)}:wants_to_yield")
    st(c)["compelled"] = {
        "by": None,
        "action": None,
        "name": "wants to yield",
        "category": [],
        "actions": list(YIELD_COMPEL["actions"]),
        "target": None,
        "fallback": YIELD_COMPEL["fallback"],
        "resist": dict(YIELD_COMPEL["resist"]),
        "broken_by_damage": None,
        "yield": True,  # calming down from it is `<name>:steadied`, not `shook_off`
    }
    st(c)["conditions"]["compelled"] = YIELD_COMPEL["turns"]


def flee(actor: dict, others: Sequence[dict], flags: list, ev: dict) -> None:
    """A flee action landed: the actor gets away.

    Everyone in the scene ends up apart from them (they leave the grid), nobody stays compelled to go after them, and
    their own compulsion is over. Callers take them out of the fight (`<name>:fled`).
    """
    leave_grid(actor, others)
    for o in others:
        if o is not actor:
            forget_target(o, fid(actor))
    end_compulsion(actor)
    ev["fled"] = True
    flags.append(f"{name_ref(ev, actor)}:fled")


def resist_compulsion(c: dict, flags: list, dice: D.Dice, ev: dict | None) -> None:
    """End of a compelled character's turn: the roll to shake the compulsion off.

    End of a compelled character's turn, after the timers ticked: d10 + resist.stat vs resist.dc, a success
    ends the compulsion early (`<name>:shook_off`, or `<name>:steadied` for wanting to yield).
    """
    comp = compulsion(c)
    res = (comp or {}).get("resist")
    if not res or dead(c):
        return
    ck = Roll().die(dice.roll("resist", c)).stat(c, res.get("stat", "NRV"))
    r = ck.total
    needed = res.get("dc", NERVE_DC)
    check = {"roll": r, "needed": needed, "passed": r >= needed, "parts": ck.parts}
    if comp.get("yield"):
        check["yield"] = True  # steadying their nerve, not resisting someone
    if ev is not None:
        ev["resist_check"] = check
    if check["passed"]:
        end_compulsion(c)
        flags.append(f"{fid(c)}:{'steadied' if comp.get('yield') else 'shook_off'}")


# --------------------------------------------------------------------------- resolution


def start_turn(c: dict) -> None:
    """The start of `c`'s turn: stances dropped, +1 stamina unless winded."""
    s = st(c)
    s["conditions"].pop("guarding", None)
    s["conditions"].pop("bracing", None)
    if "winded" not in s["conditions"]:
        s["stamina"] = min(s["max_stamina"], s["stamina"] + 1)


def end_turn(
    c: dict, flags: list, fresh: Collection[str] = (), dice: D.Dice | None = None, ev: dict | None = None
) -> None:
    """Tick timers. Conditions the actor gained during this same turn (fresh) don't tick yet.

    A character caught in a submission suffers its hold effects (dice rolls the hold damage), and a compelled
    one still under it rolls to shake it off, last (reported in ev["resist_check"]).
    """
    s = st(c)
    _tick_bleeding(c, s, flags, fresh)
    _tick_conditions(c, s, flags, fresh)
    if s.get("compelled") and "compelled" not in s["conditions"]:
        gone = s.pop("compelled")  # ran out (or was removed)
        if gone.get("yield"):  # the panic passed by itself: as much a story beat as a won resist roll
            flags.append(f"{fid(c)}:steadied")
        else:
            flags.append(f"{c['name']} is no longer compelled")
    before = s.get("compelled")
    apply_hold_effects(c, flags, dice or D.Dice())
    if s.get("compelled") is before:  # one gained just now (the hold broke their nerve) isn't resisted yet
        resist_compulsion(c, flags, dice or D.Dice(), ev)


def _tick_bleeding(c: dict, s: dict, flags: list, fresh: Collection[str]) -> None:
    """end_turn(): the bleeding's hit points, then its timers (not when it is fresh)."""
    if "bleeding" in s["conditions"] and not dead(c):
        n = len(bleeds(c))
        was_down = s["hp"] <= 0
        s["hp"] -= n
        flags.append(f"{c['name']} loses {n} HP to bleeding")
        settle(c, flags, was_down=was_down, was_dead=False)
    if "bleeding" in s["conditions"] and "bleeding" not in fresh:
        left = [t - 1 for t in bleeds(c) if t > 1]
        if left:
            s["conditions"]["bleeding"] = left
        else:
            del s["conditions"]["bleeding"]


def _tick_conditions(c: dict, s: dict, flags: list, fresh: Collection[str]) -> None:
    """end_turn(): every other timed condition ticks (not the fresh ones), then the unconscious one."""
    for k, v in list(s["conditions"].items()):
        if v is not None and k not in fresh and k not in ("bleeding", "unconscious"):
            if v <= 1:
                del s["conditions"][k]
            else:
                s["conditions"][k] = v - 1
    left = s["conditions"].get("unconscious")
    if left is not None and not dead(c):
        if left <= 1:
            wake(c, flags)  # after the tick loop, so the grogginess lasts a full turn
        else:
            s["conditions"]["unconscious"] = left - 1


def apply_hold_effects(c: dict, flags: list, dice: D.Dice) -> None:
    """End of the turn of a character locked in a submission: the hold's own cost.

    End of the turn of a character locked in a submission: the hold's own cost (stamina, conditions,
    then damage, which can down them), as set by the action that locked it.
    """
    hold = st(c).get("submission_hold")
    if not hold or dead(c) or st(c)["hp"] <= 0:
        return
    h = hold.get("hold") or {}
    if h.get("stamina"):
        st(c)["stamina"] = max(0, st(c)["stamina"] - h["stamina"])
    apply_all(c, cond_entries(h.get("conditions", [])), flags)
    flags.append(f"{c['name']} is held in a {hold.get('name') or 'submission'}")
    if h.get("damage"):
        dmg = dice.roll("hold_damage", c, h["damage"])
        flags.append(f"{c['name']} takes {dmg} damage from the hold")
        hurt(c, dmg, dice, flags)


def bury(c: dict, others: Sequence[dict]) -> list:
    """A dead character lets go of everyone and leaves the grid.

    A dead character lets go of everyone: distance to the others becomes apart (which also ends any pin
    between them), holds on them are cleared and they leave the grid (no cell, nobody's way blocked). The cell they
    died on is kept as `died_at` (for the map only: no rule reads it); a later bury() finds no position and leaves
    it alone. Needs the other sheets, so callers pass them. Idempotent; returns the characters whose sheet changed.
    """
    changed = []
    for o in others:
        if o is c:
            continue
        if get_range(c, o) != "apart" or st(o).get("pinned_by") == fid(c):
            relate_scene(c, o, "apart")
            if st(o).get("pinned_by") == fid(c):
                release_pin(o)
            changed.append(o)
    clear_hold(c)
    if (p := st(c).get("position")) is not None:
        st(c)["died_at"] = list(p)
    st(c).pop("position", None)
    return changed


def cleanup_scene(chars: Sequence[dict]) -> list[tuple[str, str]]:
    """Fix up the scene after anything happened to anyone.

    Fix up the scene after anything happened to anyone: the dead let go of everybody (bury) and nobody stays
    compelled to go after them, and a fighter who can no longer act (down, unconscious) loses the pin on whoever
    they were holding, and every clinch they are in ends (striking: the one left standing can move away). The
    clinches end once (let_go()): an opponent may clinch them again while they stay out. Idempotent. Returns (id of
    the sheet changed, note) pairs so callers can save and log.
    """
    notes = []
    for c in chars:
        if dead(c):
            for o in bury(c, chars):
                notes.append((fid(o), f"{c['name']} is dead: {o['name']} is no longer in reach of them"))
            for o in chars:
                if forget_target(o, fid(c)):
                    notes.append((fid(o), f"{c['name']} is dead: {o['name']} is no longer compelled to go after them"))
        elif not can_act(c):
            for o in held_by(c, chars):
                release_pin(o)
                notes.append((fid(o), f"{c['name']} can't hold {o['name']} any more"))
            notes += let_go(c, chars)
        else:
            st(c).pop("let_go", None)  # able again: going down again lets go again
    return notes


def let_go(c: dict, chars: Sequence[dict]) -> list[tuple[str, str]]:
    """cleanup() for `c`, who can't act: every clinch they are in ends, once.

    The first clean-up after they stopped being able to act ends their clinches (striking) and marks them
    (`let_go` in their status); while the mark stays, a clinch an opponent starts with them afterwards stays.
    cleanup() pops the mark when they can act again. Returns cleanup()'s notes.
    """
    if st(c).get("let_go"):
        return []
    st(c)["let_go"] = True
    notes = []
    for o in chars:
        if o is not c and not dead(o) and get_range(c, o) == "clinch":
            relate_scene(c, o, "striking")  # releases a pin or hold between the two either way
            notes.append((fid(o), f"{c['name']} can't keep hold: {o['name']} is out of the clinch"))
    return notes


def upkeep_scene(c: dict, dice: D.Dice | None = None, grid: dict | None = None) -> dict:
    """The turn of a character who can't act.

    The turn of a character who can't act (down, unconscious, or compelled with nothing they can comply
    with and fallback skip): no action, but the `stay` effects of their cell (on `grid`; None = the default arena),
    bleeding and condition timers still run.
    """
    flags: list = []
    st(c)["conditions"].pop("guarding", None)  # a stance lasts until the owner's next turn, lost ones too
    st(c)["conditions"].pop("bracing", None)
    why = (
        "is down"
        if st(c)["hp"] <= 0
        else "is out cold"
        if "unconscious" in st(c)["conditions"]
        else "can't bring themselves to do what they're compelled to"
        if compulsion(c)
        else "does nothing"
    )
    ev = {"actor": fid(c), "names": {fid(c): c["name"]}, "action": None, "skipped": True, "why": why, "flags": flags}
    fresh: list = []
    if recs := stay_effects(c, grid or default_grid(), dice or D.Dice(), flags, fresh):
        ev["terrain"] = recs
    end_turn(c, flags, fresh, dice=dice, ev=ev)
    ev["actor_state"] = band(c)
    name_all(ev, [c])
    ev["summary"] = summary(ev)
    return ev


def hurt(t: dict, dmg: int, dice: D.Dice, flags: list) -> dict | None:
    """`dmg` damage to `t`, then the low-HP nerve check: its record, or None."""
    s = st(t)
    was_down, was_dead = s["hp"] <= 0, dead(t)
    s["hp"] -= dmg
    settle(t, flags, was_down=was_down, was_dead=was_dead)
    comp = compulsion(t)
    if comp and comp.get("broken_by_damage") and dmg >= comp["broken_by_damage"]:
        end_compulsion(t)  # the pain snaps them out of it
        flags.append(f"{fid(t)}:shook_off")
    if s["hp"] <= 0 or fixed(t):  # a fixture has no nerve to lose: no die
        return None
    if s["hp"] <= 0.3 * s["max_hp"]:
        target_n = 9 if s.get("low_hp_checked") else 7
        ck = Roll().die(dice.roll("nerve", t)).stat(t, "NRV").add("rattled", -2 if has(t, "rattled") else 0)
        r = ck.total
        s["low_hp_checked"] = True
        res = {"roll": r, "needed": target_n, "passed": r >= target_n, "parts": ck.parts}
        if not res["passed"] and t.get("willing_to_yield", True):
            want_to_yield(t, flags)
        return res
    return None


def submission_spec(a: dict) -> dict | None:
    """The action's submission as a dict (`true` = a plain lock after 2 hits).

    Keys: lock_at, escape_penalty, hold {stamina, damage, conditions}, pass_out {at, turns, check, dc}, yield_check.
    """
    sub = a.get("submission")
    if not sub:
        return None
    return {"lock_at": 2, **(sub if isinstance(sub, dict) else {})}


def submit(actor: dict, target: dict, a: dict, dice: D.Dice, flags: list, *, ev: dict) -> None:
    """A submission move landed: one more step of progress.

    At lock_at the target is locked (the hold's effects tick at the end of their turns, and escaping is harder), a
    failed END check at pass_out.at or more knocks them out, and yield_check gives them one nerve check the moment the
    lock closes. The pass_out roll comes before the yield roll. A target who can't act (down, out cold) gets
    neither: the progress and the lock count, and nothing is rolled.
    """
    spec = submission_spec(a)
    ts = st(target)
    if ts.get("submission_by") not in (None, fid(actor)):
        clear_hold(target)  # somebody else's progress doesn't carry over
    ts["submission_by"] = fid(actor)
    ts["submission_progress"] = n = ts.get("submission_progress", 0) + 1
    ev["submission_progress"] = n
    if n < spec["lock_at"]:
        return None
    flags.append(f"{name_ref(ev, target)}:submission_locked")
    ts["submission_hold"] = {
        "by": fid(actor),
        "action": a["id"],
        "name": a["name"],
        "escape_penalty": spec.get("escape_penalty", 0),
        "hold": spec.get("hold") or {},
    }
    if not can_act(target):
        return None  # already down or out: nobody to pass out or to yield
    po = spec.get("pass_out")
    if po and n >= po["at"]:
        needed = po.get("dc", 10) + n - po["at"]  # each step past the threshold is harder to resist
        ck = Roll().die(dice.roll("pass_out", target)).stat(target, po.get("check", "END"))
        r = ck.total
        ev["pass_out_check"] = {"roll": r, "needed": needed, "passed": r >= needed, "parts": ck.parts}
        if r < needed:
            return pass_out(target, po.get("turns", 3), flags)
    if spec.get("yield_check") and n == spec["lock_at"]:
        ck = (
            Roll()
            .die(dice.roll("yield", target))
            .stat(target, "NRV")
            .add("rattled", -2 if has(target, "rattled") else 0)
        )
        r = ck.total
        ev["yield_check"] = {"roll": r, "needed": NERVE_DC, "passed": r >= NERVE_DC, "parts": ck.parts}
        if r < NERVE_DC and target.get("willing_to_yield", True) and not fixed(target):
            want_to_yield(target, flags)
    return None


def clinchers(c: dict, others: Sequence[dict]) -> list:
    """Everyone in `others` clinched with `c` who can still act.

    Everyone in `others` clinched with `c` who can still act (down or unconscious holders don't keep anyone
    down; the dead have let go already).
    """
    return [o for o in others if o is not c and not dead(o) and can_act(o) and get_range(c, o) == "clinch"]


def contest_clinchers(actor: dict, a: dict, others: Sequence[dict], dice: D.Dice, flags: list, *, ev: dict) -> bool:
    """A `vs_clinchers` self action (scramble up): one contest against every clinching opponent.

    A `vs_clinchers` self action (scramble up): one full contest against every clinching opponent who can
    act, in scene order (attack d10 then defense d10 for each). It works only if it beats all of them: a single
    one keeps the actor down. Results in ev["contests"].
    """
    held = []
    ev["contests"] = []
    for o in clinchers(actor, others):
        ar = (
            Roll()
            .die(dice.roll("attack", actor))
            .stat(actor, a["attack"])
            .add("to hit", a.get("to_hit", 0))
            .extend(mod_parts(actor, "attack"))
        )
        dr = Roll().die(dice.roll("defense", o)).stat(o, a["defense"]).extend(mod_parts(o, "defense"))
        atk, dfn = ar.total, dr.total
        ev["contests"].append(
            {
                "vs": name_ref(ev, o),
                "attack_roll": atk,
                "defense_roll": dfn,
                "margin": atk - dfn,
                "attack_parts": ar.parts,
                "defense_parts": dr.parts,
            }
        )
        if atk <= dfn:
            held.append(o)
    ev["result"] = "miss" if held else "hit"
    if held:
        ev["kept_down_by"] = [name_ref(ev, o) for o in held]
        flags.append(f"{actor['name']} is kept down by {', '.join(o['name'] for o in held)}")
    return not held


def escape_penalty(actor: dict, a: dict) -> int:
    """Attack penalty for an action that frees the actor from a pin while they are locked in a submission."""
    hold = st(actor).get("submission_hold")
    if hold and has(actor, "pinned") and "pinned" in a.get("remove_self_conditions", []):
        return hold.get("escape_penalty", 0)
    return 0


# --------------------------------------------------------------------------- cell effects (terrain)


def new_trail() -> dict:
    """What a turn did on the map, for cell effects.

    What a turn did on the map, for cell effects: the cells the actor entered on their own (free move, dash,
    disengage, closing step, slip-away, a drag's own path) and, per fighter put somewhere by someone else (pushed,
    dragged, thrown), the cells they were put on (a push stopped by a blocking cell counts that cell). `recs` are the
    turn's terrain records in the order they happened, `seen` the ids of the `enter` effects applied to the actor
    this turn (each once, across both moves), `fresh` the conditions those effects gave (they don't tick yet);
    `then` the move after the action ((cell, speed left, the enemy who held them at the start, moved first)).
    """
    return {"enter": [], "shoved": {}, "recs": [], "seen": set(), "fresh": [], "then": None}


def shoved_onto(trail: dict | None, c: dict, cells: Iterable[tuple[int, int]]) -> None:
    """Record in `trail` that `c` was put on `cells` by someone else."""
    if trail is not None:
        trail["shoved"].setdefault(id(c), (c, []))[1].extend(tuple(x) for x in cells)


def entered(trail: dict | None, cells: Iterable[tuple[int, int]]) -> None:
    """Record in `trail` the cells the actor entered on their own."""
    if trail is not None:
        trail["enter"].extend(tuple(x) for x in cells)


def unrevealed(grid: dict, cell: tuple[int, int], state: dict | None = None) -> bool:
    """A cell of a hidden entry that nothing has set off yet: floor to the eye (shown_entry())."""
    cell = tuple(cell)
    return cell in grid.get("hidden_cells", ()) and cell not in (state or trap_state())["revealed"]


def live_effects(grid: dict, cell: tuple[int, int], *, known: bool = False, state: dict | None = None) -> list:
    """(index, effect) for the effects of `cell` that can still trigger.

    (index, effect) for the effects of `cell` that can still trigger: not spent there (`once`) and, with `known`
    (what a fighter can know of the room: the AI, the details), not on an unrevealed hidden cell.
    """
    cell = tuple(cell)
    e = grid["cells"].get(cell)
    if not e or not e["effects"]:
        return []
    state = state or trap_state()
    if known and unrevealed(grid, cell, state):
        return []
    if not grid.get("traps"):
        return list(enumerate(e["effects"]))
    return [(i, eff) for i, eff in enumerate(e["effects"]) if (cell[0], cell[1], i) not in state["spent"]]


def cell_spent(grid: dict, cell: tuple[int, int], state: dict | None = None) -> bool:
    """Every `once` effect of the cell is spent there (it has one at least)."""
    cell = tuple(cell)
    e = grid["cells"].get(cell)
    once = [i for i, eff in enumerate(e["effects"]) if eff.get("once")] if e else []
    spent = (state or trap_state())["spent"]
    return bool(once) and all((cell[0], cell[1], i) in spent for i in once)


def shown_entry(grid: dict, cell: tuple[int, int], state: dict | None = None) -> dict | None:
    """The cell as the fight sees it (None off the map).

    The cell as the fight sees it: the floor's entry for an unrevealed hidden cell, the entry under its
    `spent_name` once every once-effect is spent there, else the entry. Everything that shows or names the map
    (features(), the map pane, the legend, the details) goes through this. None off the map.
    """
    cell = tuple(cell)
    e = grid["cells"].get(cell)
    if e is None or not grid.get("traps"):
        return e
    state = state or trap_state()
    if unrevealed(grid, cell, state):
        return grid.get("floor_kind") or cell_kind(FLOOR)
    if e["spent_name"] and cell_spent(grid, cell, state):
        return {**e, "name": e["spent_name"]}
    return e


def known_enter_cells(grid: dict) -> frozenset:
    """The cells with an `enter` effect a fighter knows of (move_path()'s tie-break).

    The cells with an `enter` effect a fighter knows of (move_path()'s tie-break): unrevealed hidden cells and
    spent effects left out, so the way taken gives no trap away.
    """
    hot = grid.get("enter_cells") or frozenset()
    if not grid.get("traps") or not hot:
        return hot
    return frozenset(c for c in hot if any(eff["when"] == "enter" for _, eff in live_effects(grid, c, known=True)))


def cell_effects(grid: dict, cells: Iterable[tuple[int, int]], when: str, c: dict) -> list:
    """The effects of `cells` that apply `when`, each once.

    The effects of `cells` that apply `when`, each once (the first cell that has it), as (effect, feature name,
    cell, index in the entry's list). Spent effects are left out, and so are unrevealed hidden cells while the scene
    `c` is in hides them (the AI's playouts).
    """
    out, seen = [], set()
    sc = home_of(c)
    hide, traps = sc.hide_unrevealed, sc.traps
    for raw in cells:
        cell = tuple(raw)
        e = grid["cells"].get(cell)
        for i, eff in live_effects(grid, cell, known=hide, state=traps) if e else ():
            if eff["when"] == when and id(eff) not in seen:
                seen.add(id(eff))
                out.append((eff, e["name"], cell, i))
    return out


def spring(grid: dict, cell: tuple[int, int], i: int, eff: dict, rec: dict, *, c: dict) -> None:
    """A trap triggered (check met or not): spent, revealed, and said in the record.

    A trap triggered (check met or not): a `once` effect is spent on that cell, a hidden cell is revealed; the
    record says `sprung` when either happened (summary: "<name> sets off <feature>").
    """
    if grid is None or cell is None:
        return
    state = traps_of(c)
    sprung = False
    if eff.get("once"):
        state["spent"].add((cell[0], cell[1], i))
        sprung = True
    if cell in grid.get("hidden_cells", ()) and cell not in state["revealed"]:
        state["revealed"].add(cell)
        sprung = True
    if sprung:
        rec["sprung"] = True
        if eff.get("avoid_text"):
            rec["avoid_text"] = eff["avoid_text"]


def apply_effect(
    c: dict,
    eff: dict,
    feature: str,
    when: str,
    dice: D.Dice,
    *,
    flags: list,
    fresh: list | None = None,
    grid: dict | None = None,
    cell: tuple[int, int] | None = None,
    i: int = 0,
) -> dict:
    """One cell effect on `c`; the record for ev["terrain"].

    One cell effect on `c`: the check d10 first (d10 + stat meeting dc avoids it), then the conditions and the
    damage dice (through hurt(), which may draw a nerve d10), less the cell's `soft` for a `shoved` one (soft_at();
    `cushioned`, and no hurt at 0). A trap (`once`, or a hidden cell on `grid`) springs either way (spring()). The
    record for ev["terrain"].
    """
    rec = {
        "name": c["name"],
        "feature": feature,
        "when": when,
        "check": None,
        "conditions": [],
        "damage": 0,
        "text": eff.get("text"),
    }
    if cell is not None:
        rec["at"] = list(cell)  # the cell it happened on (the map flashes it; the narrator never reads it)
    spring(grid, cell, i, eff, rec, c=c)
    if chk := eff.get("check"):
        ck = Roll().die(dice.roll("cell_check", c)).stat(c, chk["stat"])
        r = ck.total
        rec["check"] = {"roll": r, "need": chk["dc"], "ok": r >= chk["dc"], "parts": ck.parts}
        if rec["check"]["ok"]:
            return rec
    rec["conditions"] = apply_all(c, cond_entries(eff.get("conditions", [])), flags)
    if fresh is not None:
        fresh += rec["conditions"]
    if eff.get("damage"):
        soft = soft_at(cell, grid) if when == "shoved" else 0  # padded: its own blow is softer too
        rec["damage"] = max(0, dice.roll("cell_damage", c, eff["damage"]) - soft)
        if soft:
            rec["cushioned"] = True
        if rec["damage"]:
            rec["severity"] = severity(rec["damage"], st(c)["max_hp"])
            hurt(c, rec["damage"], dice, flags)
    return rec


def stopped(c: dict) -> bool:
    """A cell effect has stopped `c`: on the ground, pinned, rooted or down (move_block()), or unable to act."""
    return move_block(c) in ("on the ground", "pinned", "rooted", "down") or not can_act(c)


def stop_text(rec: dict) -> str:
    """What stopped the mover, in words: the effect's text, else its conditions, else the hurt."""
    if rec.get("text"):
        return rec["text"]
    if rec["conditions"]:
        return ", ".join(BEAT_COND[c] for c in rec["conditions"])
    return f"is hurt by {rec['feature']}"


def enter_cell(
    c: dict,
    cell: tuple[int, int],
    scene: Sequence[dict],
    grid: dict,
    trail: dict,
    *,
    dice: D.Dice,
    flags: list,
    during: str,
) -> dict | None:
    """One cell of `c`'s own move: onto it, then its live `enter` effects.

    One cell of `c`'s own move: onto it (in the trail), then its live `enter` effects not yet applied to them this
    turn, on entry (records in trail["recs"] with `during`: "move", "action" or "then"; conditions in trail["fresh"]).
    Returns the stop ({at, feature, text, during}) when an effect left them unable to go on (stopped()), else None.
    """
    cell = tuple(cell)
    entered(trail, [cell])
    move_to(c, cell, scene, grid)
    if not grid.get("hazards") or dead(c):
        return None
    stop = None
    for eff, feat, at_, i in cell_effects(grid, [cell], "enter", c):
        if id(eff) in trail["seen"] or dead(c):
            continue
        trail["seen"].add(id(eff))
        rec = apply_effect(c, eff, feat, "enter", dice, flags=flags, fresh=trail["fresh"], grid=grid, cell=at_, i=i)
        rec["during"] = during
        trail["recs"].append(rec)
        if stop is None and stopped(c):
            stop = {"at": list(cell), "feature": feat, "text": stop_text(rec), "during": during}
    return stop


def step_back(
    c: dict,
    cell: tuple[int, int],
    way: list,
    start: tuple[int, int] | None,
    scene: Sequence[dict],
    *,
    grid: dict | None = None,
) -> None:
    """A mover stopped on a cell where someone else stands steps back to the last free cell.

    A mover stopped on `cell` where someone else stands (an ally, someone down: passed, never stood on) ends on the
    last free cell of the way before it (else where they started).
    """
    if not occupant(cell, scene, c):
        return
    k = way.index(tuple(cell)) if tuple(cell) in way else len(way)
    back = next((x for x in reversed(way[:k]) if not occupant(x, scene, c)), start)
    move_to(c, back, scene, grid)


def terrain_effects(actor: dict, trail: dict, grid: dict, dice: D.Dice, flags: list, *, ev: dict, fresh: list) -> None:
    """The end-of-turn cell effects, at the end of resolve().

    The end-of-turn cell effects, at the end of resolve() (after the action and the move after it, before
    end_turn()): each shoved fighter's `shoved` effects (in the order they were first moved), then the actor's
    `stay` effects; each effect once per fighter, never on the dead. The `enter` effects were applied on entry
    (enter_cell()). Records are added to the turn's (trail["recs"]), which go in ev["terrain"].
    """
    recs = trail["recs"]
    if grid.get("hazards"):
        for c, cells in trail["shoved"].values():
            for eff, feat, cell, i in cell_effects(grid, cells, "shoved", c):
                if not dead(c):
                    recs.append(
                        apply_effect(
                            c,
                            eff,
                            feat,
                            "shoved",
                            dice,
                            flags=flags,
                            fresh=fresh if c is actor else None,
                            grid=grid,
                            cell=cell,
                            i=i,
                        )
                    )
        recs += stay_effects(actor, grid, dice, flags, fresh)
    if recs:
        ev["terrain"] = recs


def stay_effects(c: dict, grid: dict | None, dice: D.Dice, flags: list, fresh: list | None = None) -> list:
    """The `stay` effects of the cell `c` ends their turn on (skipped turns too), unless they are dead."""
    p = position(c)
    if grid is None or not grid.get("hazards") or p is None or dead(c):
        return []
    return [
        apply_effect(c, eff, feat, "stay", dice, flags=flags, fresh=fresh, grid=grid, cell=cell, i=i)
        for eff, feat, cell, i in cell_effects(grid, [p], "stay", c)
        if not dead(c)
    ]


def resolve_scene(  # noqa: PLR0917  the engine's API: the apps, the docs' library use and the tests pass its arguments positionally
    actor: dict,
    a: dict,
    target: dict | None,
    obj: dict | None,
    dice: D.Dice,
    others: Sequence[dict] = (),
    compel_target: dict | None = None,
    *,
    to: tuple[int, int] | None = None,
    then: tuple[int, int] | None = None,
    away: tuple[int, int] | None = None,
    sides: dict | None = None,
    grid: dict | None = None,
    land: tuple[int, int] | None = None,
) -> dict:
    """Resolve one action, with the move before it and the move after it.

    `others` are the sheets of everyone else in the scene: actions that touch a third character (interrupting a hold)
    need them, and every move updates their distances. `compel_target` is who a `compel: {target: "choose"}` action
    sends the defender after. `to` is the cell the actor moves to before the action (free; for a dash or a disengage,
    where the action takes them), `then` the cell they move to after it (free, within what the first move left of their
    speed; played from the scene the action left, or dropped with `then_blocked`), `away` where an action that slips out
    of reach ends (`land`: the cell a thrown defender lands on, `to` the cell a drag goes to); `sides` the fight's
    sides, `grid` the map. Legality is why_not()'s business (called with the same arguments). Movement draws no dice; a
    cell's `enter` effects apply as it is entered, and one that leaves the actor unable to go on ends the turn there
    (before the action: `result` "interrupted"). Callers save every sheet they passed.
    """
    spec = compel_spec(a)
    if spec and spec["target"] == "choose" and compel_target is None:
        msg = f"{a['id']} needs a compel_target"
        raise ValueError(msg)
    start, t_start = position(actor), position(target)
    ground = [(o["name"], tuple(o["at"]) if o.get("at") else None) for o in ground_of(actor)]  # before a pick-up
    grid = grid or default_grid()
    before = None
    if grid.get("traps"):  # the move is told as the room looked before a trap went off on the way
        s0 = traps_of(actor)
        before = {"spent": set(s0["spent"]), "revealed": set(s0["revealed"])}
    ev = _resolve(
        actor,
        a,
        target,
        obj,
        dice,
        others=others,
        compel_target=compel_target,
        spec=spec,
        to=to,
        away=away,
        sides=sides,
        grid=grid,
        land=land,
        then=then,
    )
    path = ev.pop("_path", [])
    mid = ev.pop("_mid", None)
    crossed_after = ev.pop("_crossed_after", None)
    split = mid["split"] if mid else len(path)
    scene = full_scene(actor, target, others)
    token = _SEEN_TRAPS.set(before) if before is not None else None
    try:
        mv = describe_move(
            ev,
            actor,
            target,
            scene,
            grid,
            start=start,
            t_start=t_start,
            obj=obj if a.get("picks_up") else None,
            ground=ground,
            sides=sides,
            end=mid["cell"] if mid else None,
        )
    finally:
        if token is not None:
            _SEEN_TRAPS.reset(token)
    if mv:
        ev["moved"] = mv
        if path[:split]:
            mv["path"] = path[
                :split
            ]  # the cells walked, in order (the start left out): the map's animation, never said
    elif path and ev.get("fled"):
        ev["fled_path"] = path  # the way to the exit of one who got away (they have no cell left to tell it from)
    if mid and position(actor) is not None and position(actor) != mid["cell"]:
        token = _SEEN_TRAPS.set(mid["traps"]) if mid["traps"] is not None else None
        try:
            after = describe_move(
                {"crossed": crossed_after},
                actor,
                target if mid["t_cell"] else None,
                scene,
                grid,
                start=mid["cell"],
                t_start=mid["t_cell"],
                obj=None,
                ground=mid["ground"],
                sides=sides,
            )
        finally:
            if token is not None:
                _SEEN_TRAPS.reset(token)
        if after:
            after["path"] = path[split:]
            ev["moved_after"] = after
    name_all(ev, scene)
    token = _SHOWN.set(grid)  # the beat says cells as files write them
    try:
        ev["beat"], ev["summary"] = beat(ev), summary(ev)
    finally:
        _SHOWN.reset(token)
    return ev


def apply_set_range(
    actor: dict,
    target: dict,
    a: dict,
    scene: Sequence[dict],
    grid: dict,
    *,
    away: tuple[int, int] | None,
    sides: dict | None,
    flags: list,
    trail: dict | None = None,
    dice: D.Dice | None = None,
) -> dict | None:
    """A hit's `set_range` on the grid.

    A hit's `set_range` on the grid: clinch <-> striking is only the relation; slipping away (apart from
    striking or clinch) steps the actor one cell out of reach (`away` if it is one of those cells, else the one
    farthest from the enemies), or leaves them where they are, out of the grip, when there is none. Returns the
    stop of the slip-away's cell effects (enter_cell()), if any.
    """
    r, cur = a["set_range"], get_range(actor, target)
    if position(actor) is None or position(target) is None:
        relate_scene(actor, target, r)  # not on the grid (old setups): only the relation
    elif r == "apart":
        if cur != "apart" and slipping(a):
            cells = slip_cells(actor, target, scene, grid, sides)
            if cells:
                dest = tuple(away) if away is not None and tuple(away) in cells else cells[0]
                if trail is None:
                    move_to(actor, dest, scene, grid)
                else:
                    return enter_cell(
                        actor, dest, scene, grid, trail, dice=dice or D.Dice(), flags=flags, during="action"
                    )
            else:
                relate_scene(actor, target, "striking")
                flags.append(f"{actor['name']} has nowhere to go")
    elif dist(actor, target, grid) == 1:
        relate_scene(actor, target, r)
    return None


def walk(
    c: dict,
    dest: tuple[int, int],
    scene: Sequence[dict],
    grid: dict,
    sides: dict | None,
    *,
    trail: dict,
    budget: int | None = None,
    ignore: Collection[str] = (),
    dice: D.Dice | None = None,
    flags: list | None = None,
    during: str = "move",
) -> dict | None:
    """The actor's own move to `dest` along the way move_path() gives, cell by cell.

    The actor's own move to `dest` (its legality was checked) along the way move_path() gives, cell by cell
    (enter_cell(): the trail, the `enter` effects on entry). Returns the stop when an effect left them unable to go
    on (they stay on that cell, or the last free one before it), else None.
    """
    start = position(c)
    way = move_path(c, dest, scene, grid, sides, budget=budget, ignore=ignore)
    way = way if way is not None else [tuple(dest)]
    if not grid.get("hazards"):  # nothing happens on the way: straight there
        entered(trail, way)
        move_to(c, dest, scene, grid)
        return None
    for cell in way:
        if stop := enter_cell(
            c, cell, scene, grid, trail, dice=dice or D.Dice(), flags=flags if flags is not None else [], during=during
        ):
            step_back(c, cell, way, start, scene, grid=grid)
            return stop
    return None


def close_turn(
    actor: dict,
    trail: dict,
    grid: dict,
    dice: D.Dice,
    flags: list,
    *,
    ev: dict,
    scene: Sequence[dict] | None = None,
    sides: dict | None = None,
) -> None:
    """The end of resolve(): the move after the action, the end-of-turn cell effects, then end_turn().

    The end of resolve(): the move after the action (trail["then"], played from the scene the action left when
    then_cells() allows it, else `then_blocked`), the end-of-turn cell effects, then end_turn() (conditions gained
    this turn don't tick).
    """
    split = len(trail["enter"])
    if crossed := next((grid["cells"][x]["name"] for x in trail["enter"] if crossable(grid, x)), None):
        ev["crossed"] = crossed  # the move went over a table or the bar (describe_move(): climbs over)
    th = trail.get("then")
    if th is not None and not ev.get("interrupted") and on_grid(actor) and scene is not None:
        cell, left, caught, moved = th
        mid = position(actor)
        if tuple(cell) != mid:
            traps = None
            if grid.get("traps"):
                s0 = traps_of(actor)
                traps = {"spent": set(s0["spent"]), "revealed": set(s0["revealed"])}
            t = next((o for o in scene if fid(o) == ev.get("target")), None)
            ev["_mid"] = {
                "cell": mid,
                "t_cell": position(t) if t is not None else None,
                "split": split,
                "ground": [(o["name"], tuple(o["at"]) if o.get("at") else None) for o in ground_of(actor)],
                "traps": traps,
            }
            if why := then_block(actor, cell, scene, grid, sides, budget=left, caught=caught, moved=moved):
                ev["then_blocked"] = why
            else:
                if stop := walk(
                    actor, cell, scene, grid, sides, trail=trail, budget=left, dice=dice, flags=flags, during="then"
                ):
                    ev["interrupted"] = stop
                if crossed := next(
                    (grid["cells"][x]["name"] for x in trail["enter"][split:] if crossable(grid, x)), None
                ):
                    ev["_crossed_after"] = crossed
    fresh = list(ev["actor_conditions"]) + trail["fresh"]
    terrain_effects(actor, trail, grid, dice, flags, ev=ev, fresh=fresh)
    end_turn(actor, flags, fresh, dice, ev)
    ev["_path"] = [list(x) for x in trail["enter"]]  # resolve() puts it in `moved.path` (the map's animation)


def _approach(
    actor: dict,
    a: dict,
    target: dict | None,
    *,
    to: tuple[int, int] | None,
    scene: Sequence[dict],
    grid: dict,
    sides: dict | None,
    trail: dict,
    dice: D.Dice,
    flags: list,
    sa: dict,
) -> dict | None:
    """The movement before the action: the stop that ended it, if any.

    The movement before the action (a dash, a free move to `to`, the step in to close): the stop that ended it,
    if any. Pays the action's cost where the action is made from.
    """
    stop = None
    if a.get("move") == "dash":  # the action is the movement: taken (and paid) even if the way stops it
        sa["stamina"] -= a.get("cost", 0)
        dest = to if to is not None else default_destination(a, actor, target, scene, grid, sides=sides)
        if dest is not None:
            stop = walk(actor, dest, scene, grid, sides, trail=trail, budget=2 * speed(actor), dice=dice, flags=flags)
            if stop:
                stop["during"] = "action"
    elif to is not None and not a.get("move") and not a.get("drag") and tuple(to) != position(actor):
        stop = walk(actor, to, scene, grid, sides, trail=trail, dice=dice, flags=flags)
    if (
        stop is None
        and target is not None
        and closing(a)
        and get_range(actor, target) == "apart"
        and dist(actor, target, grid) == CLOSE_IN
        and (cell := step_in_cell(actor, target, scene, grid))
    ):
        stop = enter_cell(
            actor, cell, scene, grid, trail, dice=dice, flags=flags, during="move"
        )  # closes in before the roll
    if a.get("move") != "dash" and not (stop and stop["during"] == "move"):
        sa["stamina"] -= a.get("cost", 0)  # paid where the action is made from: never for one not taken
    return stop


def _new_event(actor: dict, a: dict, target: dict | None, obj: dict | None, *, sa: dict, flags: list) -> dict:
    """The outcome record before the roll (fighters by id, their names in `names`)."""
    return {
        "actor": fid(actor),
        "names": {fid(c): c["name"] for c in (actor, target) if c is not None},
        "action": a["id"],
        "action_name": a["name"],
        "description": a.get("description"),
        "narration": a.get("narration"),  # the summary's words for the move, when they differ from description
        "source": a.get("source"),
        "category": a["category"],
        "aimed": bool(a.get("damage") or a.get("held_damage")),  # meant to land on the target: a miss never touches
        "target": fid(target) if target else None,
        "object": (obj or {}).get("name") or (sa.get("holding") or {}).get("name")
        if a["category"] == "improvised"
        else None,
        "result": "auto",
        "attack_roll": None,
        "defense_roll": None,
        "attack_parts": None,
        "defense_parts": None,
        "margin": None,
        "damage": 0,
        "target_conditions": [],
        "actor_conditions": [],
        "flags": flags,
        "nerve_check": None,
    }


def _catch_breath(actor: dict, a: dict, sa: dict, flags: list, ev: dict) -> None:
    """A self action's stamina gain (and the guard it drops with someone near)."""
    gain = a["stamina_gain"] + actor["stats"]["END"] // 4
    sa["stamina"] = min(sa["max_stamina"], sa["stamina"] + gain)
    ev["stamina_gained"] = gain
    near = [n for n, r in sa["range"].items() if r != "apart"]
    if near:
        apply(actor, "off_balance", flags)
        ev["actor_conditions"].append("off_balance")
        flags.append(f"{actor['name']} drops their guard to breathe")


def _resolve_self(
    actor: dict,
    a: dict,
    obj: dict | None,
    *,
    others: Sequence[dict],
    dice: D.Dice,
    flags: list,
    ev: dict,
    sa: dict,
    close: Callable[[], None],
) -> dict:
    """An action on oneself (no roll): its conditions, its stamina, the object it picks up."""
    if a.get("vs_clinchers") and not contest_clinchers(
        actor, a, others, dice, flags, ev=ev
    ):  # somebody kept them down: nothing else happens (the cost is paid)
        close()
        ev["actor_state"] = band(actor)
        return ev
    ev["actor_conditions"] += apply_all(actor, cond_entries(a.get("self_conditions", [])), flags)
    for c in a.get("remove_self_conditions", []):
        if c in sa["conditions"]:
            del sa["conditions"][c]
            ev.setdefault("removed_self_conditions", []).append(c)
    if a.get("stamina_gain"):
        _catch_breath(actor, a, sa, flags, ev)
    if a.get("picks_up"):
        sa["holding"] = copy.deepcopy(obj)
        sa["holding"].pop("at", None)  # in the hand, not on the ground
        sa["holding"].setdefault("tags", [])
        ground_of(actor)[:] = [o for o in ground_of(actor) if o is not obj]  # taken from the ground (no-op if new)
    close()
    ev["actor_state"] = band(actor)
    return ev


def _attack_side(
    actor: dict,
    a: dict,
    target: dict,
    *,
    sa: dict,
    charged: bool,
    scene: Sequence[dict],
    sides: dict | None,
    grid: dict,
    dice: D.Dice,
    ev: dict,
) -> Roll:
    """The attacker's roll: the die, the stat and every modifier."""
    ar = (
        Roll()
        .die(dice.roll("attack", actor))
        .stat(actor, a["attack"])
        .add("to hit", a.get("to_hit", 0))
        .extend(mod_parts(actor, "attack"))
    )
    wep = sa.get("holding")
    if a.get("held_damage") and wep and "ranged" in wep.get("tags", []):
        ev["range_mod"] = range_mod(wep, actor, target, grid)  # a bow is poor in a clinch, a sling in the far field
        ar.add("range", ev["range_mod"])
    if hg := high_ground(a, actor, target, grid):  # thrown down from the mezzanine, or up at it
        ar.add(f"from {hg}", high_ground_mod(a, actor, target, grid))
        ev["high_ground"] = hg
        ev["high_ground_level"] = level_name(max(level_of(position(c), grid) for c in (actor, target)), grid)
    if (pt := position(target)) is not None and link_adjacent(position(actor), pt, grid):
        low = min(position(actor), pt, key=lambda c: level_of(c, grid))
        ev["on_stairs"] = stair_name(grid, low, level_of(low, grid))  # a fight between the two ends of a stair
    if charged:
        ar.add("charge", 1)
    if ally := flank_ally(actor, target, scene, sides):
        ar.add(f"flanked by {ally['name']}", 1)  # an ally on the far side: caught between them
        ev["flanked_by"] = name_ref(ev, ally)
    if escape_penalty(actor, a):
        ev["escape_penalty"] = escape_penalty(actor, a)  # fighting out of a lock
        ar.add("escape penalty", -ev["escape_penalty"])
    return ar


def _defense_side(actor: dict, a: dict, target: dict, *, grid: dict, dice: D.Dice, flags: list, ev: dict) -> Roll:
    """The defender's roll: the die, the stat, cornered, cover, the dark and the stance it spends."""
    dr = Roll().die(dice.roll("defense", target)).stat(target, a["defense"]).extend(mod_parts(target, "defense"))
    if has(target, "cornered") and "AGI" in a["defense"].split("|"):
        dr.add("cornered", -2)
    value, cell = shot_cover(a, actor, target, grid)
    if value:  # behind a table, the bar: harder to hit from afar
        name = shown_entry(grid, cell, traps_of(target))["name"]
        dr.add(f"behind {name}", value)
        ev["cover"] = {"cell": list(cell), "name": name, "value": value}
    if dark := shot_dark(a, actor, target, grid):  # an unlit cell of a dark map: hard to make out from afar
        dr.add("in the dark", dark)
        ev["dark"] = True
    for stance, cats in STANCES.items():
        if has(target, stance) and a["category"] in cats:
            dr.add(stance, 3)
            st(target)["conditions"].pop(stance, None)
            flags.append(f"{target['name']}'s {stance} absorbs part of it")
    return dr


def _contest(
    actor: dict,
    a: dict,
    target: dict,
    *,
    sa: dict,
    charged: bool,
    scene: Sequence[dict],
    sides: dict | None,
    grid: dict,
    dice: D.Dice,
    flags: list,
    ev: dict,
) -> tuple[bool, bool, int | None]:
    """The attack against the defense (or an automatic hit): (hit, crit, margin)."""
    if a.get("auto"):
        return True, False, None
    ar = _attack_side(actor, a, target, sa=sa, charged=charged, scene=scene, sides=sides, grid=grid, dice=dice, ev=ev)
    dr = _defense_side(actor, a, target, grid=grid, dice=dice, flags=flags, ev=ev)
    atk, dfn = ar.total, dr.total
    margin = atk - dfn
    hit, crit = margin > 0, margin >= CRIT_MARGIN
    ev.update(
        attack_roll=atk,
        defense_roll=dfn,
        attack_parts=ar.parts,
        defense_parts=dr.parts,
        margin=margin,
        result="crit" if crit else "hit" if hit else "miss",
    )
    return hit, crit, margin


def _let_fly(actor: dict, a: dict, target: dict | None, *, sa: dict, grid: dict, flags: list, ev: dict) -> dict | None:
    """What is in the hand: its flight line when it flies, and the throw that leaves the hand. Returns it."""
    held = sa.get("holding")
    if (
        held
        and target is not None
        and position(actor) is not None
        and position(target) is not None
        and (a.get("held_after") == "drop" or (a.get("held_damage") and "ranged" in held.get("tags", [])))
        and reach_dist(position(actor), position(target), grid) >= APART
    ):
        ev["line"] = [list(x) for x in flight_line(position(actor), position(target), grid)]  # what flies, where
    if a.get("held_after") == "drop" and held:  # thrown: leaves the hand hit or miss
        drop_held(actor, at=position(target))  # lands on the target's cell, hit or miss
        flags.append(f"{held['name']} is thrown")
    return held


def _held_hit(a: dict, held: dict, sa: dict, margin: int | None, flags: list) -> tuple[str, str | None, list[str]]:
    """What the object in the hand does to a hit: (dice, damage stat, extra conditions)."""
    extra = []
    dice = held_dice(held, thrown=a.get("held_after") == "drop")
    dmg_stat = held.get("damage_stat") or a.get("damage_stat")
    if is_heavy(held) and "ranged" not in held.get("tags", []) and margin is not None and margin >= DAZE_MARGIN:
        extra.append("dazed")
    if "sharp" in held.get("tags", []) or held.get("bleeds"):
        extra.append("bleeding")
    if a.get("held_after") == "break_if_breakable" and "breakable" in held.get("tags", []):
        sa["holding"] = None
        flags.append(f"{held['name']} breaks")
    return dice, dmg_stat, extra


def _damage(
    actor: dict,
    a: dict,
    target: dict,
    held: dict | None,
    *,
    sa: dict,
    margin: int | None,
    crit: bool,
    charged: bool,
    dice: D.Dice,
    flags: list,
) -> tuple[int, list[str]]:
    """The hit's damage on `target` and the extra conditions its object brings: (damage, extra)."""
    spec = a.get("damage")
    dmg_stat = a.get("damage_stat")
    extra = []
    if a.get("held_damage") and held:
        spec, dmg_stat, extra = _held_hit(a, held, sa, margin, flags)
    dmg = 0
    if spec:
        dmg = dice.roll("damage", target, spec)
        if dmg_stat:
            dmg += (stat(actor, dmg_stat) - 4) // 2
        dmg = max(1, dmg + (2 if crit else 0)) + (1 if charged else 0)
    return dmg, extra


def _land(
    actor: dict, target: dict, *, scene: Sequence[dict], grid: dict, trail: dict, land: tuple[int, int] | None, ev: dict
) -> None:
    """A landing action's throw: the defender lands next to the thrower (on `land` when it is one of the cells)."""
    cells = land_cells(actor, target, scene, grid)  # thrown: they land next to the thrower
    if cells:
        dest = tuple(land) if land is not None and tuple(land) in cells else cells[0]
        ev["landed_from"] = list(position(target))
        if dest != position(target):
            shoved_onto(trail, target, [dest])
            move_to(target, dest, scene, grid)
        ev["landed"] = list(dest)
        ev["landed_place"] = place_of(dest, grid)


def _drag(
    actor: dict,
    a: dict,
    target: dict,
    *,
    to: tuple[int, int] | None,
    scene: Sequence[dict],
    grid: dict,
    trail: dict,
    dice: D.Dice,
    flags: list,
    ev: dict,
) -> None:
    """A drag: the actor goes ahead, the defender follows into the cell they left (to `to` when it can)."""
    prev = drag_paths(actor, target, scene, grid, a["drag"])
    dest = tuple(to) if to is not None and tuple(to) in prev else default_drag(actor, target, scene, grid, a["drag"])
    if dest is not None:  # the actor goes ahead, the defender follows into the cell they left: still clinched
        way = path_to(prev, dest)  # the cells the actor enters; the defender: the actor's start, then each but the last
        if not grid.get("hazards"):
            entered(trail, way)
            shoved_onto(trail, target, [position(actor), *way[:-1]])
            st(target)["position"] = list(prev[dest])
            st(actor)["position"] = list(dest)
        else:  # cell by cell: a cell that stops the actor ends the drag there
            for cell in way:
                left_cell = position(actor)
                shoved_onto(trail, target, [left_cell])
                st(target)["position"] = list(left_cell)
                if stop := enter_cell(actor, cell, scene, grid, trail, dice=dice, flags=flags, during="action"):
                    ev["interrupted"] = stop
                    break
        sync_ranges(scene, grid=grid)
        ev["dragged"] = {"to": list(position(actor)), "place": place_of(position(actor), grid)}  # the actor's end


def _disengage(
    actor: dict,
    a: dict,
    target: dict,
    *,
    to: tuple[int, int] | None,
    scene: Sequence[dict],
    grid: dict,
    sides: dict | None,
    trail: dict,
    dice: D.Dice,
    flags: list,
    ev: dict,
) -> None:
    """A disengage that hit: the actor gets away (to `to`, or the default destination)."""
    dest = to if to is not None else default_destination(a, actor, target, scene, grid, sides=sides)
    if dest is not None and (
        stop := walk(
            actor,
            dest,
            scene,
            grid,
            sides,
            trail=trail,
            dice=dice,
            flags=flags,
            ignore=[fid(o) for o in enemies_adjacent(actor, scene, sides)],
            during="action",
        )
    ):
        ev["interrupted"] = stop


def _push_back(
    actor: dict, a: dict, target: dict, *, scene: Sequence[dict], grid: dict, trail: dict, flags: list, ev: dict
) -> None:
    """A push: how far the defender goes, and the wall that stops them (cornered against it)."""
    ev["pushed"] = a["push"]
    info: dict = {}
    p0 = position(target)
    left = push(target, actor, a["push"], scene, grid, info=info, trail=trail)
    if p0 is not None and position(target) != p0:
        ev["pushed_from"], ev["pushed_to"] = list(p0), list(position(target))
    if info.get("slid"):  # skidded on across sliding ground
        ev["slid"] = [list(c) for c in info["slid"]]
        ev["slid_on"] = info["slid_on"]
    if left:
        ev["push_blocked"] = left
        ev["pushed"] -= left
    if info.get("against"):  # driven into a wall (at the end of a push or of a slide): backed against it
        ev["against"] = info["against"]
        apply(target, "cornered", flags)
        ev["target_conditions"].append("cornered")
        flags.append(f"{fid(target)}:driven_back")


def _hit_moves(
    actor: dict,
    a: dict,
    target: dict,
    *,
    to: tuple[int, int] | None,
    away: tuple[int, int] | None,
    land: tuple[int, int] | None,
    scene: Sequence[dict],
    grid: dict,
    sides: dict | None,
    trail: dict,
    dice: D.Dice,
    flags: list,
    ev: dict,
) -> None:
    """Where a hit moves people: the set range, the landing, the drag, the disengage, the push."""
    if a.get("set_range") and (
        stop := apply_set_range(
            actor, target, a, scene, grid, away=away, sides=sides, flags=flags, trail=trail, dice=dice
        )
    ):
        ev["interrupted"] = stop  # the slip-away's cell stopped them (the action stands)
    if landing_action(a) and position(actor) is not None and position(target) is not None:
        _land(actor, target, scene=scene, grid=grid, trail=trail, land=land, ev=ev)
    if a.get("drag") and position(actor) is not None and position(target) is not None:
        _drag(actor, a, target, to=to, scene=scene, grid=grid, trail=trail, dice=dice, flags=flags, ev=ev)
    if a.get("move") == "disengage":  # gets away on a hit only
        _disengage(
            actor, a, target, to=to, scene=scene, grid=grid, sides=sides, trail=trail, dice=dice, flags=flags, ev=ev
        )
    if a.get("push"):
        _push_back(actor, a, target, scene=scene, grid=grid, trail=trail, flags=flags, ev=ev)
    if grid.get("open_cells"):  # thrown or pushed over the edge: down they go
        fall(target, scene=scene, grid=grid, trail=trail, dice=dice, flags=flags, ev=ev)


def _hit_target(
    actor: dict, a: dict, target: dict, conds: list[tuple[str, int | None]], *, flags: list, ev: dict
) -> None:
    """The hit's conditions on the defender, the disarm, and the conditions it takes away."""
    for c in apply_all(target, conds, flags):
        if c == "pinned":
            st(target)["pinned_by"] = fid(actor)
        if c not in ev["target_conditions"]:
            ev["target_conditions"].append(c)
    if a.get("disarm") and st(target).get("holding"):
        flags.append(f"{target['name']} is disarmed of {st(target)['holding']['name']}")
        drop_held(target)
    for c in a.get("remove_target_conditions", []):
        if c == "unconscious":
            wake(target, flags)
        elif st(target)["conditions"].pop(c, "-") != "-":
            if c == "compelled":
                end_compulsion(target)
            ev.setdefault("removed_target_conditions", []).append(c)


def _break_holds(
    a: dict,
    target: dict,
    *,
    others: Sequence[dict],
    scene: Sequence[dict],
    grid: dict,
    sides: dict | None,
    flags: list,
    ev: dict,
) -> None:
    """An interrupt: everyone holding the defender lets go, at the range the action leaves them."""
    end = a["interrupt"].get("range", "striking")
    for v in held_by(target, others):
        release_pin(v)  # the hold is over whatever the distance becomes
        if end == "apart" and dist(target, v, grid) == 1 and (cells := slip_cells(v, target, scene, grid, sides)):
            move_to(v, cells[0], scene, grid)
        else:
            relate_scene(target, v, end if end != "apart" or dist(target, v) is None else "striking")
        ev.setdefault("released", []).append(name_ref(ev, v))
        flags.append(f"{fid(v)}:released")


def _hit_self(actor: dict, a: dict, sa: dict, margin: int | None, *, flags: list, ev: dict) -> None:
    """What a hit does to the actor: its self conditions, the ones it takes away, its self damage."""
    ev["actor_conditions"] += apply_all(actor, cond_entries(a.get("self_conditions", []), margin), flags)
    for c in a.get("remove_self_conditions", []):
        if c == "pinned":
            release_pin(actor)
        else:
            sa["conditions"].pop(c, None)
    if a.get("self_damage"):
        sa["hp"] = max(1, sa["hp"] - a["self_damage"])


def _heal(target: dict, a: dict, dice: D.Dice, flags: list, ev: dict) -> None:
    """A heal: the hit points it gives back, and back up when it lifts them over 0."""
    ts = st(target)
    was_down = ts["hp"] <= 0
    ev["healed"] = dice.roll("heal", target, a["heal"])
    ts["hp"] = min(ts["max_hp"], ts["hp"] + ev["healed"])
    if was_down and ts["hp"] > 0:
        ts["conditions"].pop("down", None)  # back in action, but "wounded" and the knockdown count stay
        flags.append(f"{fid(target)}:back_up")


def _resolve(
    actor: dict,
    a: dict,
    target: dict | None,
    obj: dict | None,
    dice: D.Dice,
    *,
    others: Sequence[dict],
    compel_target: dict | None,
    spec: dict | None,
    to: tuple[int, int] | None,
    away: tuple[int, int] | None,
    sides: dict | None,
    grid: dict,
    land: tuple[int, int] | None = None,
    then: tuple[int, int] | None = None,
) -> dict:
    flags: list = []
    scene = full_scene(actor, target, others)
    run_from = position(actor)
    trail = new_trail()
    if then is not None and run_from is not None:
        trail["then"] = (tuple(then), *then_budget(actor, to, scene, grid, sides))
    start_turn(actor)
    sa = st(actor)
    stop = _approach(
        actor, a, target, to=to, scene=scene, grid=grid, sides=sides, trail=trail, dice=dice, flags=flags, sa=sa
    )
    charged = bool(
        a.get("charge")
        and target is not None
        and dist(actor, target, grid) == 1
        and charge_run(run_from, position(actor), grid)
    )  # a straight run of 2+ cells that ended next to the defender
    ev = _new_event(actor, a, target, obj, sa=sa, flags=flags)

    def close() -> None:
        close_turn(actor, trail, grid, dice, flags, ev=ev, scene=scene, sides=sides)

    if charged:
        ev["charged"] = True
    if stop:
        ev["interrupted"] = stop
    if stop and stop["during"] == "move":  # stopped on the way: the action is never taken
        ev["result"] = "interrupted"
        close()
        ev["actor_state"] = band(actor)
        if target is not None:
            ev["target_state"] = band(target)
        return ev

    if a.get("target", "opponent") == "self":
        return _resolve_self(actor, a, obj, others=others, dice=dice, flags=flags, ev=ev, sa=sa, close=close)

    hit, crit, margin = _contest(
        actor, a, target, sa=sa, charged=charged, scene=scene, sides=sides, grid=grid, dice=dice, flags=flags, ev=ev
    )
    held = _let_fly(actor, a, target, sa=sa, grid=grid, flags=flags, ev=ev)

    if not hit:
        ev["actor_conditions"] += apply_all(actor, cond_entries(a.get("on_miss_self", [])), flags)
        close()
        ev["actor_state"], ev["target_state"] = band(actor), band(target)
        return ev

    dmg, extra = _damage(
        actor, a, target, held, sa=sa, margin=margin, crit=crit, charged=charged, dice=dice, flags=flags
    )
    conds = cond_entries(a.get("on_hit", []), margin)
    if crit:
        conds += cond_entries(a.get("on_crit", []), margin)
    conds += [(c, None) for c in extra]
    # damage from the action that knocked them out must not wake them again
    was_out = "unconscious" in st(target)["conditions"]
    _hit_moves(
        actor,
        a,
        target,
        to=to,
        away=away,
        land=land,
        scene=scene,
        grid=grid,
        sides=sides,
        trail=trail,
        dice=dice,
        flags=flags,
        ev=ev,
    )
    _hit_target(actor, a, target, conds, flags=flags, ev=ev)
    if a.get("interrupt") is not None and (margin is None or margin >= a["interrupt"].get("min_margin", 0)):
        _break_holds(a, target, others=others, scene=scene, grid=grid, sides=sides, flags=flags, ev=ev)
    _hit_self(actor, a, sa, margin, flags=flags, ev=ev)
    if "prone" in ev["target_conditions"]:
        flags.append("knockdown")
    dmg = _cushion(target, dmg, grid=grid, ev=ev)
    ev["damage"] = dmg
    _blow_lands(
        actor,
        a,
        target,
        dmg=dmg,
        was_out=was_out,
        spec=spec,
        compel_target=compel_target,
        others=others,
        dice=dice,
        flags=flags,
        ev=ev,
        margin=margin,
    )
    close()
    ev["actor_state"], ev["target_state"] = band(actor), band(target)
    return ev


def _cushion(target: dict, dmg: int, *, grid: dict, ev: dict) -> int:
    """The hit's damage once soft ground has taken its share (`cushioned`: the cell's name).

    When the hit threw, dragged or pushed the target, or left them prone, and they end on a soft cell, its `soft`
    comes off the damage (never below 0); else the damage as it was.
    """
    moved = "landed" in ev or "dragged" in ev or "pushed_to" in ev
    soft = soft_at(position(target), grid) if dmg and (moved or "prone" in ev["target_conditions"]) else 0
    if not soft:
        return dmg
    ev["cushioned"] = shown_entry(grid, position(target), traps_of(target))["name"]
    return max(0, dmg - soft)


def _blow_lands(
    actor: dict,
    a: dict,
    target: dict,
    *,
    dmg: int,
    was_out: bool,
    spec: dict | None,
    compel_target: dict | None,
    others: Sequence[dict],
    dice: D.Dice,
    flags: list,
    ev: dict,
    margin: int | None,
) -> None:
    """The hit's heal, its damage (and the wake it brings), its submission, compulsion and flight.

    A submission counts on a defender who can act, and on one who already couldn't (pinned while down or out cold),
    not on one this very blow put down or out.
    """
    out_before = not can_act(target)
    if a.get("heal") and not dead(target):
        _heal(target, a, dice, flags, ev)
    if dmg:
        ev["nerve_check"] = hurt(target, dmg, dice, flags)
        if was_out and dmg >= WAKE_DAMAGE["unconscious"] and "unconscious" in st(target)["conditions"]:
            wake(target, flags)  # a hard enough hit snaps them out of it
    if a.get("submission") and not dead(target) and (out_before or can_act(target)):
        submit(actor, target, a, dice, flags, ev=ev)
    if spec and not dead(target) and (margin is None or margin >= spec["min_margin"]):
        compel(actor, target, a, compel_target, flags, ev=ev)
    if a.get("flee"):
        flee(actor, scene_of(target, others), flags, ev)


# --------------------------------------------------------------------------- places in words (narration)

NEAR_PLACE = 3  # a feature this many cells away (or fewer) is "near"; at 0 or 1 it is "by"
PROSE_SMALL = 6  # the positions line lists fighters one by one up to this many, then groups them by place (ai.SMALL)
_FEATURES: dict = {}  # id(grid) -> (grid, {trap key: features()})
FEATURE_KEYS = 8  # trap states remembered per grid (reveals are rare in a fight)


def trap_key(grid: dict, state: dict | None = None) -> tuple:
    """What of the trap state changes how `grid` looks: its revealed hidden cells and its cells under a spent name."""
    if not grid.get("traps"):
        return ()
    state = state or trap_state()
    hidden = grid.get("hidden_cells", ())
    shown = frozenset(c for c in state["revealed"] if c in hidden)
    renamed = frozenset(
        c
        for c in {(x, y) for x, y, _ in state["spent"]}
        if c in grid["cells"] and grid["cells"][c]["spent_name"] and cell_spent(grid, c, state)
    )
    return shown, renamed


def features(grid: dict, revealed: tuple | None = None) -> dict:
    """The map's features as the fight sees them.

    The map's features as the fight sees them (shown_entry(): unrevealed hidden cells are floor, a spent trap goes
    by its spent name): every cell whose shown name isn't the floor's, grouped into instances (8-connected cells of
    one name, anchored on their first cell in reading order): {"cell": {cell: instance index}, "instances": [{name,
    tags, wall, rank, at, cells}], "places": {cell: place_of() record}}. Cached per grid and trap state (`revealed`:
    trap_key(); None = the current one), a few states per grid.
    """
    key = trap_key(grid) if revealed is None else revealed
    hit = _FEATURES.get(id(grid))
    if hit is not None and hit[0] is grid:
        if (got := hit[1].get(key)) is not None:
            return got
    else:
        hit = (grid, {})
        _FEATURES[id(grid)] = hit
    floor = grid.get("floor", FLOOR["name"])
    order = grid.get("legend_names") or []
    cells = _shown_cells(grid, key)
    of, instances = _feature_instances(cells, floor, order)
    out = {"cell": of, "instances": instances, "places": {}}
    if len(hit[1]) >= FEATURE_KEYS:
        hit[1].pop(next(iter(hit[1])))
    hit[1][key] = out
    return out


def _shown_cells(grid: dict, key: tuple) -> dict:
    """features(): the cells as the trap state `key` shows them.

    features(): the cells as the trap state `key` shows them (an unrevealed hidden cell is floor, a spent trap
    goes by its spent name).
    """
    if key:
        shown_cells, renamed = key
        floor_kind = grid.get("floor_kind") or cell_kind(FLOOR)
        hidden = grid.get("hidden_cells", ())
        cells = {}
        for c, e in grid["cells"].items():
            shown = e
            if c in hidden and c not in shown_cells:
                shown = floor_kind
            elif c in renamed:
                shown = {**e, "name": e["spent_name"]}
            cells[c] = shown
    elif grid.get("hidden_cells"):
        floor_kind = grid.get("floor_kind") or cell_kind(FLOOR)
        hidden = grid["hidden_cells"]
        cells = {c: floor_kind if c in hidden else e for c, e in grid["cells"].items()}
    else:
        cells = grid["cells"]
    return cells


def _feature_instances(cells: dict, floor: str, order: list[str]) -> tuple[dict, list]:
    """features(): the cells not named like the floor, grouped into instances: ({cell: instance index}, [instance])."""
    feat = sorted((c for c, e in cells.items() if e["name"] != floor), key=lambda c: (c[1], c[0]))
    of: dict = {}
    instances: list = []
    for start in feat:
        if start in of:
            continue
        name, k = cells[start]["name"], len(instances)
        members, todo = [], [start]
        of[start] = k
        while todo:
            x, y = todo.pop()
            members.append((x, y))
            for dx, dy in DIRECTIONS.values():
                n = (x + dx, y + dy)
                if n not in of and n in cells and cells[n]["name"] == name:
                    of[n] = k
                    todo.append(n)
        tags = cells[start]["tags"]
        instances.append(
            {
                "name": name,
                "tags": list(tags),
                "wall": "wall" in tags,
                "rank": order.index(name) if name in order else len(order),
                "at": start,
                "cells": sorted(members, key=lambda c: (c[1], c[0])),
            }
        )
    return of, instances


def _inst_key(inst: dict, d: int) -> tuple:
    """Nearest first; ties: not a wall, then legend order, then reading order."""
    return d, inst["wall"], inst["rank"], inst["at"][1], inst["at"][0]


def features_within(cell: tuple[int, int], grid: dict, r: int) -> dict:
    """{instance index: its distance from `cell`} for every feature instance within `r` cells, on `cell`'s level."""
    f = features(grid)
    found: dict = {}
    x0, y0 = cell
    z = level_of(cell, grid)
    for y in range(y0 - r, y0 + r + 1):
        for x in range(x0 - r, x0 + r + 1):
            k = f["cell"].get((x, y))
            if k is not None and level_of((x, y), grid) == z:
                d = max(abs(x - x0), abs(y - y0))
                if d < found.get(k, r + 1):
                    found[k] = d
    return found


def inst_dist(inst: dict, cell: tuple[int, int]) -> int:
    """Cells between `cell` and the nearest cell of a feature instance."""
    return min(cell_dist(c, cell) for c in inst["cells"])


def inst_seen(inst: dict, cell: tuple[int, int], grid: dict) -> bool:
    """A feature instance on `cell`'s level that `cell` can see: one of its cells is the cell, a neighbour, or in sight.

    In sight: sees(). Only the cell's own level counts: the map in words names nothing on another level.
    """
    z = level_of(cell, grid)
    return any(level_of(c, grid) == z and (cell_dist(c, cell) <= 1 or sees(cell, c, grid)) for c in inst["cells"])


def _place(rel: str, inst: dict | None) -> dict:
    return {"rel": rel, "name": inst and inst["name"], "at": inst and list(inst["at"])}


def place_of(cell: tuple[int, int], grid: dict | None = None) -> dict:
    """Where `cell` is, as the narrator hears it: {rel, name, at}.

    Where `cell` is, as the narrator hears it: {rel, name, at} with `rel` "by" (the nearest feature at 0 or 1
    cells), "near" (within NEAR_PLACE), "middle" (nothing near, on the map's centre cells), "across" (the room from
    the nearest feature that isn't a wall, else the nearest one) or "open" (a map with no features); `name` the
    feature's legend name and `at` its instance's anchor (None for middle and open). Only the instances the cell
    can see count (inst_seen(): never a crate through a wall); a cell that sees none is "open". A map with no
    features is "open" everywhere, its centre included. On a map with levels the record has the cell's `level` (its
    name) too, and the middle is its own level's. Cached per cell.
    """
    grid = grid or default_grid()
    f = features(grid)
    cell = tuple(cell)
    if (hit := f["places"].get(cell)) is not None:
        return copy.deepcopy(hit)
    insts = f["instances"]
    near_ = {k: d for k, d in features_within(cell, grid, NEAR_PLACE).items() if inst_seen(insts[k], cell, grid)}
    if not insts:  # nothing to name anywhere (an all-floor map): the middle is no landmark either
        p = _place("open", None)
    elif near_:
        k = min(near_, key=lambda i: _inst_key(insts[i], near_[i]))
        p = _place("by" if near_[k] <= 1 else "near", insts[k])
    else:
        w, h = grid["w"], grid["h"]
        r = max(1, min(w, h) // 10)
        off = level_of(cell, grid) * (h + 1)
        xs, ys = {(w - 1) // 2, w // 2}, {(h - 1) // 2 + off, h // 2 + off}
        seen = [i for i in insts if inst_seen(i, cell, grid)]
        if any(cell_dist(cell, (x, y)) <= r for x in xs for y in ys):
            p = _place("middle", None)
        elif not seen:
            p = _place("open", None)
        else:
            soft = [i for i in seen if not i["wall"]] or seen
            p = _place("across", min(soft, key=lambda i: _inst_key(i, inst_dist(i, cell))))
    if leveled(grid):
        p["level"] = level_name(level_of(cell, grid), grid)
    f["places"][cell] = p
    return copy.deepcopy(p)


class Namer:
    """Says feature names within one text.

    Says feature names within one text: as written, except a name starting with "a "/"an " said again, which
    becomes "the <rest>"; with `instances`, the same name of another instance becomes "another <rest>".
    """

    def __init__(self, *, instances: bool = False) -> None:
        """Set up the namer (`instances`: tell instances of the same name apart)."""
        self.said: dict = {}  # name -> anchors said
        self.instances = instances

    def __call__(self, name: str, at: Sequence[int] | None = None) -> str:
        """The words for the feature `name` (anchored at `at`) in this text."""
        art, _, rest = name.partition(" ")
        seen = self.said.setdefault(name, [])
        key = tuple(at) if at is not None else None
        out = name
        if art.lower() in ("a", "an") and rest and seen:
            out = f"another {rest}" if self.instances and key not in seen else f"the {rest}"
        if key not in seen:
            seen.append(key)
        return out


def where(p: dict, say: Callable[..., str] | None = None) -> str:
    """A place record (place_of()) in words.

    A place record (place_of()) in words: "by X", "near X", "in the middle of the room", "across the room from
    X", "in the open", then " on <level>" when it has one. `say` words the feature's name (a Namer).
    """
    rel = p["rel"]
    on = f" on {p['level']}" if p.get("level") else ""  # a map with levels: which one
    if rel == "middle":
        return "in the middle of the room" + on
    if rel == "open" or not p.get("name"):
        return "in the open" + on
    name = say(p["name"], p.get("at")) if say else p["name"]
    return {"by": "by", "near": "near", "across": "across the room from"}[rel] + " " + name + on


def exit_near(cell: tuple[int, int], grid: dict, r: int) -> tuple:
    """The nearest exit-tagged feature instance within `r` cells of `cell` and its distance, or (None, None)."""
    f = features(grid)
    found = {k: d for k, d in features_within(cell, grid, r).items() if "exit" in f["instances"][k]["tags"]}
    if not found:
        return None, None
    k = min(found, key=lambda i: _inst_key(f["instances"][i], found[i]))
    return f["instances"][k], found[k]


def flanker_at(
    cell: tuple[int, int] | None,
    t_cell: tuple[int, int] | None,
    actor: dict,
    target: dict,
    chars: Sequence[dict],
    *,
    sides: dict | None = None,
) -> dict | None:
    """flank_ally() with the actor on `cell` and the target on `t_cell`."""
    if cell is None or t_cell is None or cell_dist(cell, t_cell) != 1:
        return None
    k = ring_index(t_cell[0] - cell[0], t_cell[1] - cell[1])
    far = {(t_cell[0] + _RING[(k + i) % 8][0], t_cell[1] + _RING[(k + i) % 8][1]) for i in (-1, 0, 1)}
    return next(
        (
            o
            for o in chars
            if position(o) in far
            and o is not actor
            and o is not target
            and on_grid(o)
            and can_act(o)
            and not fixed(o)
            and allied(actor, o, sides)
        ),
        None,
    )


def describe_move(
    ev: dict,
    actor: dict,
    target: dict | None,
    chars: Sequence[dict],
    grid: dict,
    *,
    start: tuple[int, int] | None,
    t_start: tuple[int, int] | None,
    obj: dict | None = None,
    ground: Sequence[tuple[str, tuple[int, int] | None]] = (),
    sides: dict | None = None,
    end: tuple[int, int] | None = None,
) -> dict | None:
    """The actor's move this turn as facts for the narrator (`ev["moved"]`), or None.

    The actor's move this turn as facts for the narrator (`ev["moved"]`), or None when they ended where they
    started: `from`, `to`, `toward` / `away` (the target's id), `dragging`, plus `how` (the first that applies:
    exit, charge, flank, cut_off, close, circle, object, climb (over a crossable cell), back_off, over; or drag),
    `place` (place_of() of the end cell) and the row's `feature` / `ally` / `object`. `ground` is the pool as
    (name, cell) before the action, `obj` the object the action picks up (None otherwise). Exits are found by
    their tag, never by name. `end` is where the move ended (default the actor's cell): the move before the action
    ends where the action left them, and the move after it (`moved_after`) is told from there with the target's
    cell after the action.
    """
    end = tuple(end) if end is not None else position(actor)
    if start is None or end is None or tuple(start) == end:
        return None
    start = tuple(start)
    mv: dict = {"from": list(start), "to": list(end)}
    t = tuple(t_start) if t_start is not None and target is not None else None
    tn = name_ref(ev, target) if t is not None else None
    d0 = d1 = None
    if t is not None:
        d0, d1 = cell_dist(start, t), cell_dist(end, t)
        if d1 == 1 < d0:
            mv["toward"] = tn
        elif d1 > d0:
            mv["away"] = tn
    mv["place"] = place_of(end, grid)
    if ev.get("dragged"):
        mv = {"from": mv["from"], "to": mv["to"], "dragging": name_ref(ev, target), "how": "drag", "place": mv["place"]}
        if mv["place"]["rel"] in ("by", "near"):
            mv["feature"] = mv["place"]["name"]
        return mv
    how, kw = _move_how(
        ev, actor, target, chars, grid, start=start, end=end, t=t, d0=d0, d1=d1, obj=obj, ground=ground, sides=sides
    )
    mv.update(how=how, **kw)
    return mv


def _move_how(
    ev: dict,
    actor: dict,
    target: dict | None,
    chars: Sequence[dict],
    grid: dict,
    *,
    start: tuple[int, int],
    end: tuple[int, int],
    t: tuple[int, int] | None,
    d0: int | None,
    d1: int | None,
    obj: dict | None,
    ground: Sequence[tuple[str, tuple[int, int] | None]],
    sides: dict | None,
) -> tuple[str, dict]:
    """describe_move(): the first row that applies, as (how, its fields)."""
    if leveled(grid) and (z0 := level_of(start, grid)) != (z1 := level_of(end, grid)):
        return "stairs", {"feature": stair_name(grid, start, min(z0, z1)), "up": z1 > z0, "level": level_name(z1, grid)}
    door, _ = exit_near(end, grid, 1)
    if door and not any(
        o is not actor and on_grid(o) and can_act(o) and cell_dist(position(o), end) == 1 for o in chars
    ):
        return "exit", {"feature": door["name"]}
    if t is not None and (
        row := _how_at_target(ev, actor, target, chars, grid, start=start, end=end, t=t, d0=d0, d1=d1, sides=sides)
    ):
        return row
    if row := _how_on_the_way(ev, obj, ground, start, end):
        return row
    if t is not None and d1 > d0:
        return _how_back_off(grid, start, end)
    return "over", {}


def stair_name(grid: dict, near: Sequence[int], z: int) -> str:
    """The name of the stair (an `up` cell) of level `z` nearest `near` (in x and y), "the stairs" when none is."""
    off = (grid["h"] + 1) * (z - level_of(near, grid))
    ups = [c for c in grid.get("links", ()) if level_of(c, grid) == z and grid["cells"][c].get("up")]
    if not ups:
        return "the stairs"
    best = min(ups, key=lambda c: (cell_dist(c, (near[0], near[1] + off)), c[1], c[0]))
    return grid["cells"][best]["name"]


def _how_at_target(
    ev: dict,
    actor: dict,
    target: dict,
    chars: Sequence[dict],
    grid: dict,
    *,
    start: tuple[int, int],
    end: tuple[int, int],
    t: tuple[int, int],
    d0: int | None,
    d1: int | None,
    sides: dict | None,
) -> tuple[str, dict] | None:
    """_move_how() with a target: charge, flank, cut_off, close, circle (None: none of them)."""
    if ev.get("charged"):
        return "charge", {}
    if (
        d1 == 1
        and (ally := flanker_at(end, t, actor, target, chars, sides=sides))
        and not flanker_at(start, t, actor, target, chars, sides=sides)
    ):
        return "flank", {"ally": name_ref(ev, ally)}
    if d1 == 1 and can_act(target):
        door, dt = exit_near(t, grid, THROW_RANGE)
        if door and inst_dist(door, end) < dt and not (d0 == 1 and inst_dist(door, start) < dt):
            return "cut_off", {"feature": door["name"]}
    if d1 == 1 < d0:
        return "close", {}
    if d0 == d1 == 1:
        k0 = ring_index(start[0] - t[0], start[1] - t[1])
        k1 = ring_index(end[0] - t[0], end[1] - t[1])
        if min((k0 - k1) % 8, (k1 - k0) % 8) >= CIRCLE_STEPS:
            return "circle", {}
    return None


def _how_on_the_way(
    ev: dict,
    obj: dict | None,
    ground: Sequence[tuple[str, tuple[int, int] | None]],
    start: tuple[int, int],
    end: tuple[int, int],
) -> tuple[str, dict] | None:
    """_move_how(): the object the move goes for, or the cell it climbs over (None: neither)."""
    if obj:
        return "object", {"object": obj["name"]}
    for name, at in ground:
        if at is not None and cell_dist(at, end) <= 1 < cell_dist(at, start):
            return "object", {"object": name}
    if ev.get("crossed"):
        return "climb", {"feature": ev["crossed"]}
    return None


def _how_back_off(grid: dict, start: tuple[int, int], end: tuple[int, int]) -> tuple[str, dict]:
    """_move_how(): a back-off, toward the feature it got closer to if any."""
    f = features(grid)
    near_ = features_within(end, grid, NEAR_PLACE)
    was = features_within(start, grid, NEAR_PLACE)
    closer = [k for k, d in near_.items() if was.get(k, NEAR_PLACE + 1) > d]  # the move got closer to it
    if closer:
        k = min(closer, key=lambda i: _inst_key(f["instances"][i], near_[i]))
        return "back_off", {"feature": f["instances"][k]["name"]}
    return "back_off", {}


def move_sentence(mv: dict, a: str, target: str | None, say: Callable[..., str]) -> str:
    """`moved` in words (summary()'s move slot, `target` the action's): one clause, no cells."""
    how = mv.get("how")
    p = mv.get("place") or {}
    if how == "drag" or (how is None and mv.get("dragging")):
        return _drag_sentence(mv, a, p, say)
    if how is None:  # a record from before the words (no `how`)
        return (
            f"{a} closes in on {mv['toward']}"
            if mv.get("toward")
            else f"{a} backs away from {mv['away']}"
            if mv.get("away")
            else f"{a} moves"
        )
    if how == "stairs":  # up or down to another level
        return f"{a} goes {'up' if mv.get('up') else 'down'} {say(mv['feature'])} to {mv['level']}"
    target = target or mv.get("toward") or mv.get("away")
    if (text := _chase_sentence(how, mv, a, target, say)) is not None:
        return text
    if (text := _shift_sentence(how, mv, a, target, say)) is not None:
        return text
    return _place_sentence(a, p, say)


def _drag_sentence(mv: dict, a: str, p: dict, say: Callable[..., str]) -> str:
    """move_sentence() for a drag."""
    if mv.get("feature"):
        return f"{a} hauls {mv['dragging']} toward {say(mv['feature'], p.get('at'))}"
    return f"{a} drags {mv['dragging']} along"


def _chase_sentence(how: str, mv: dict, a: str, target: str | None, say: Callable[..., str]) -> str | None:
    """move_sentence(): an exit, a charge, a flank, a cut-off, a close-in."""
    if how == "exit":
        return f"{a} makes for {say(mv['feature'])}"
    if how == "charge":
        return f"{a} charges at {target}"
    if how == "flank":
        return f"{a} comes at {target} from the other side, opposite {mv['ally']}"
    if how == "cut_off":
        return f"{a} cuts {target} off from {say(mv['feature'])}"
    if how == "close":
        return f"{a} closes in on {target}"
    return None


def _shift_sentence(how: str, mv: dict, a: str, target: str | None, say: Callable[..., str]) -> str | None:
    """move_sentence(): a circle, a go for an object, a climb, a back-off."""
    if how == "circle":
        return f"{a} circles around {target}"
    if how == "object":
        return f"{a} goes for the {mv['object']}"
    if how == "climb":
        return f"{a} climbs over {say(mv['feature'])}"
    if how == "back_off":
        if mv.get("feature"):
            return f"{a} backs off toward {say(mv['feature'])}"
        return f"{a} backs away from {target}"
    return None


def _place_sentence(a: str, p: dict, say: Callable[..., str]) -> str:
    """move_sentence() for any other move: where it ended."""
    on = f" on {p['level']}" if p.get("level") else ""  # a map with levels: which one
    if p.get("rel") in ("by", "near"):
        return f"{a} moves over {p['rel']} {say(p['name'], p.get('at'))}{on}"
    if p.get("rel") == "middle":
        return f"{a} moves into the middle of the room{on}"
    return f"{a} moves{on}"


def names_list(names: Iterable[str]) -> str:
    """Names as "A", "A and B", "A, B and C"."""
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def positions_prose(chars: Iterable[dict], grid: dict | None = None, actor: dict | str | None = None) -> str:
    """Where everyone is, in one line for the narrator.

    Where everyone is, in one line for the narrator: with `actor` (a sheet, a name or an id) the living placed fighters
    within THROW_RANGE of them (the AI's horizon), them included; without one, or when they have no cell, every
    living placed fighter. Up to PROSE_SMALL: one clause each ("Marco is by the loading door, close to Dario");
    beyond: grouped by place ("By the loading door: Marco (locked up with Dario) and Lucia; near a pillar: Ana").
    "" when nobody is on the map.
    """
    grid = grid or default_grid()
    chars = list(chars)
    if isinstance(actor, str):
        actor = next((c for c in chars if actor in (c["name"], fid(c))), None)
    alive = [c for c in chars if not dead(c) and position(c) is not None]
    ac = position(actor)
    listed = [c for c in alive if shot_dist(position(c), ac, grid) <= THROW_RANGE] if ac is not None else alive
    if not listed:
        return ""
    names = {fid(c): c["name"] for c in listed}
    say = Namer(instances=True)

    def rels(c: dict, *, close: bool) -> list:
        s = st(c)
        out = []
        if s["hp"] <= 0:
            out.append("down")
        elif has(c, "unconscious"):
            out.append("out cold")
        pin = s.get("pinned_by") if has(c, "pinned") else None
        locked = [o["name"] for o in listed if o is not c and fid(o) != pin and get_range(c, o) == "clinch"]
        if locked:
            out.append("locked up with " + names_list(locked))
        if pin and pin in names:
            out.append(f"pinned under {names[pin]}")
        if close:
            near_ = [
                o["name"]
                for o in listed
                if o is not c and dist(c, o, grid) == 1 and get_range(c, o) != "clinch" and fid(o) != pin
            ]
            if near_:
                out.append("close to " + names_list(near_))
        return out

    if len(listed) <= PROSE_SMALL:
        text = "; ".join(
            f"{c['name']} is {where(place_of(position(c), grid), say)}" + "".join(f", {r}" for r in rels(c, close=True))
            for c in listed
        )
    else:
        groups: dict = {}
        for c in listed:
            p = place_of(position(c), grid)
            groups.setdefault((p["rel"], p["name"], tuple(p["at"] or ())), (p, []))[1].append(c)
        parts = []
        for p, members in groups.values():
            who = [c["name"] + (f" ({', '.join(r)})" if (r := rels(c, close=False)) else "") for c in members]
            parts.append(f"{where(p, say)}: {names_list(who)}")
        text = "; ".join(parts)
    return text[0].upper() + text[1:] + "."


SEVERITY = (  # damage as a share of the target's max HP -> how the narrator should hear it
    (0.1, "a glancing blow"),
    (0.2, "a solid hit"),
    (0.35, "a heavy hit"),
    (None, "a brutal hit"),
)
FLAG_TEXT = {  # "<name>:<tag>" flags -> plain words ({n} = the name)
    "down": "{n} goes down",
    "dead": "{n} is dead",
    "back_up": "{n} is back on their feet, weakened",
    "wants_to_yield": "{n} loses their nerve and wants out",
    "unconscious": "{n} passes out",
    "woke_up": "{n} comes to, groggy",
    "released": "{n} is pulled free of the hold",
    "submission_locked": "{n} is locked in a hold they can't escape",
    "shook_off": "{n} shakes off the compulsion",
    "steadied": "{n} steadies themselves and stays in the fight",
    "fled": "{n} gets away and leaves the fight",
    "driven_back": "{n} is driven back against the wall",
}
REMOVED_TEXT = {"prone": "{n} is back on their feet", "pinned": "{n} is free of the pin"}


def severity(dmg: int, max_hp: int) -> str:
    """How the narrator should hear `dmg` damage to a fighter of `max_hp` (SEVERITY)."""
    share = dmg / max(1, max_hp)
    return next(w for limit, w in SEVERITY if limit is None or share < limit)


def summary_flag(f: str, e: dict) -> str | None:
    """A flag in words for the narrator, without numbers; None = nothing worth saying."""
    if f == "knockdown":
        return None  # "is on the ground" already says it
    name, _, tag = f.rpartition(":")
    if _flag_said_elsewhere(e, name, tag):
        return None
    if (words := _tagged_flag_words(e, name, tag)) is not None:
        return words
    return _plain_flag_words(f, e)


def _flag_said_elsewhere(e: dict, name: str, tag: str) -> bool:
    """summary_flag(): a flag another sentence already says."""
    if tag == "unconscious" and "unconscious" in e.get(
        "target_conditions" if name == e.get("target") else "actor_conditions", []
    ):
        return True  # "is out cold" already says it
    # the push sentence already says it ("A drives B back against the bar")
    return bool(name and tag == "driven_back" and e.get("against"))


def _tagged_flag_words(e: dict, name: str, tag: str) -> str | None:
    """summary_flag(): a "<name>:<tag>" flag in words (FLAG_TEXT, or the compulsion)."""
    if name and tag in FLAG_TEXT:
        return FLAG_TEXT[tag].format(n=name)
    if name and tag == "compelled":
        cp = e.get("compelled") or {}
        what = (cp.get("what") or "something").replace("_", " ")
        return f"{name} is compelled to use {what}" + (f" against {cp['target']}" if cp.get("target") else "")
    return None


def _plain_flag_words(f: str, e: dict) -> str | None:
    """summary_flag(): any other flag, its numbers taken out (None when it is engine detail)."""
    m = re.fullmatch(r"(.+) loses \d+ HP to bleeding", f)
    if m:
        return f"{m.group(1)} keeps bleeding"
    m = re.fullmatch(r"(.+) takes \d+ damage from the hold", f)
    if m:
        return f"{m.group(1)} is hurt by the hold"
    if re.search(r"\d", f.replace(e.get("actor") or "", "").replace(e.get("target") or "", "")):
        return None  # anything else with numbers in it is engine detail
    return f


DOWN_KEEPS = {"pinned", "bleeding"}  # what still matters about someone who just went down (still held, can bleed out)


def still_matters(cond: str, hp_band: str | None) -> bool:
    """Whether the narrator should hear that someone got `cond`, given how they ended the turn.

    Whether the narrator should hear that someone got `cond`, given how they ended the turn: nothing about the
    dead, and only DOWN_KEEPS about someone down ("goes down" already says they're on the ground).
    """
    if hp_band == "dead":
        return False
    return hp_band != "down" or cond in DOWN_KEEPS


def terrain_sentences(e: dict, say: Callable[..., str], during: str | None = None) -> list:
    """The cell effects that applied this turn whose `during` is `during`, in words.

    The cell effects that applied this turn (ev["terrain"]) whose `during` is `during` (None: the end-of-turn
    ones, and records from before `during`): the effect's text, else its conditions as for a hit and "is hurt by
    <feature>" for damage. An avoided one (check met) says nothing, unless it was a trap going off (`sprung`):
    "<name> sets off <feature>" first, and "... but <avoid_text>" (else "but gets clear") when the check was met.
    """
    out = []
    for r in e.get("terrain", []):
        if r.get("during") != during:
            continue
        avoided = bool(r["check"] and r["check"]["ok"])
        if r.get("sprung"):
            off = f"{r['name']} sets off {say(r['feature'])}"
            out.append(f"{off} but {r.get('avoid_text') or 'gets clear'}" if avoided else off)
        if avoided:
            continue
        if r.get("text"):
            out.append(f"{r['name']} {r['text']}")
            continue
        out += [f"{r['name']} {BEAT_COND[c]}" for c in r["conditions"]]
        if r["damage"]:
            out.append(f"{r['name']} is hurt by {say(r['feature'])}: {r.get('severity', 'a glancing blow')}")
    return out


def miss_word(e: dict) -> str:
    """How a miss is said: "misses" for an action meant to land on the target (it never touches), else "fails"."""
    return "misses" if e.get("aimed") else "fails"


def _aimed_at(e: dict, t: str, prep: str) -> str:
    """_summary_head()'s defender: "against B", across levels "down from the mezzanine at B" / "up at B on it".

    Between the two ends of a stair: "against B on the stairs".
    """
    hg, lvl = e.get("high_ground"), e.get("high_ground_level")
    if hg == "above":
        return f" down from {lvl} at {t}"
    if hg == "below":
        return f" up at {t} on {lvl}"
    if stairs := e.get("on_stairs"):
        return f" {prep} {t} on {stairs}"
    return f" {prep} {t}"


def _summary_head(e: dict, a: str, t: str | None, res: str) -> str:
    """summary(): the action said, with its object, its defender, the flanker and how it went."""
    what = (
        e["action_name"]
        + (f" ({desc})" if (desc := e.get("narration") or e.get("description")) else "")  # the name alone may not say
        + (f" with the {e['object']}" if e.get("object") else "")
    )
    prep = {"movement": "facing", "recovery": "on"}.get(e.get("category"), "against")
    head = f"{a}: {what}" + (_aimed_at(e, t, prep) if t else "")
    if t and e.get("flanked_by"):
        head += f", with {e['flanked_by']} at {t}'s back"
    if res == "miss":
        head += f", but it {miss_word(e)}"
    elif e.get("damage") and e.get("target_state"):
        head += f": {severity(e['damage'], e['target_state']['max_hp'])}" + (
            ", perfectly placed" if res == "crit" else ""
        )
    elif res == "crit":
        head += ": it works perfectly"
    elif res == "hit":
        head += ": it works"
    return head


def _condition_effects(e: dict, a: str, t: str | None, t_band: str | None, a_band: str | None) -> list:
    """summary(): the conditions the turn gave and took away, as still matter."""
    effects = [
        f"{t} {BEAT_COND[c]}"
        for c in e.get("target_conditions", [])
        if still_matters(c, t_band) and not (c == "cornered" and e.get("against"))
    ]  # the push sentence says where
    effects += [f"{a} {BEAT_COND[c]}" for c in e.get("actor_conditions", []) if still_matters(c, a_band)]
    for who, key, band_ in ((a, "removed_self_conditions", a_band), (t, "removed_target_conditions", t_band)):
        for c in e.get(key, []):
            if band_ != "dead":
                effects.append(REMOVED_TEXT.get(c, "{n} is no longer " + c.replace("_", " ")).format(n=who))
    return effects


def _scene_effects(e: dict, a: str, t: str | None, say: Callable[..., str], res: str, *, t_band: str | None) -> list:
    """summary(): the push, the cover, the landing, the heal, the breath caught."""
    effects = []
    if t and t_band != "dead" and (e.get("pushed") or e.get("against")):
        effects.append(f"{a} drives {t} back" + (f" against {say(e['against'])}" if e.get("against") else ""))
    if t and (cv := e.get("cover")) and res in ("miss", "hit", "crit"):  # the cover it met, in words
        effects.append(
            f"{t} ducks behind {say(cv['name'], cv.get('cell'))}"
            + (", and it takes the blow" if res == "miss" else ", not quite far enough")
        )
    if t and t_band != "dead" and e.get("landed_place"):
        effects.append(f"{t} lands {where(e['landed_place'], say)}")
    effects += _ground_effects(e, t, say, res, t_band=t_band)
    if e.get("healed"):
        effects.append(f"{t} gets some help and recovers a little")
    if e.get("stamina_gained"):
        effects.append(f"{a} catches their breath")
    return effects


def _ground_effects(e: dict, t: str | None, say: Callable[..., str], res: str, *, t_band: str | None) -> list:
    """summary(): the slide, the soft ground and the dark, in words (names only)."""
    if not t:
        return []
    out = []
    if t_band != "dead" and e.get("slid_on"):
        out.append(f"{t} skids across {say(e['slid_on'])}")
    if e.get("cushioned"):
        out.append(f"{say(e['cushioned'])} takes the sting out of it for {t}")
    if e.get("dark") and res == "miss":
        out.append(f"{t} is hard to make out in the dark")
    if f := e.get("fell"):  # over the edge: who, from what, down to where (no number)
        out.append(
            f"{f['name']} goes over {say(f['edge'])} and crashes down"
            + (f" onto {say(f['onto'])}" if f.get("onto") else "")
            + f" to {f['level']}"
            + (", landing in a heap" if f["prone"] else ", landing on their feet")
        )
    return out


def _action_sentences(e: dict, a: str, t: str | None, say: Callable[..., str]) -> list:
    """summary(): the action taken, then what it did (a self action is said by its effects alone)."""
    res = e["result"]
    head = _summary_head(e, a, t, res)
    t_band = (e.get("target_state") or {}).get("hp_band")
    a_band = (e.get("actor_state") or {}).get("hp_band")
    effects = _condition_effects(e, a, t, t_band, a_band)
    effects += _scene_effects(e, a, t, say, res, t_band=t_band)
    out = []
    if t or res != "auto" or not effects:  # a self action is said by its effects ("A covers up")
        out.append(head)
    out += effects
    return out


def _closing_sentences(e: dict, a: str, t: str | None) -> list:
    """summary(): how the defender looks, the actor's exhaustion, and where a grapple or a move left them."""
    out = []
    ts = e.get("target_state")
    if t and ts and ts["hp_band"] not in ("fresh", "down", "dead"):
        out.append(f"{t} looks {ts['hp_band']}")
    as_ = e.get("actor_state")
    if as_ and as_["stamina_band"] == "exhausted" and as_["hp_band"] not in ("down", "dead"):
        out.append(f"{a} is exhausted")
    dead_now = "dead" in (ts or {}).get("hp_band", "") or "dead" in (as_ or {}).get("hp_band", "")
    if t and ts and e.get("category") in ("grapple", "movement") and not dead_now:  # the dead are let go
        out.append(
            {
                "apart": "they are apart",
                "striking": "they are within arm's reach",
                "clinch": "they are locked together",
            }[ts["range"].get(a, "apart")]
        )
    return out


def said(e: dict) -> dict:
    """The record `e` as summary() and beat() read it: its fighter fields and tag flags by name (`e["names"]`).

    An id `names` doesn't map (a record built by hand, one from before ids) is said as it is.
    """
    names = e.get("names") or {}
    if not names:
        return e

    def n(i: object) -> object:
        return names.get(i, i) if isinstance(i, str) else i

    out = {**e, "actor": n(e.get("actor")), "target": n(e.get("target"))}
    if e.get("flanked_by"):
        out["flanked_by"] = n(e["flanked_by"])
    for key in ("moved", "moved_after"):
        if mv := e.get(key):
            out[key] = {**mv, **{k: n(mv[k]) for k in MOVED_FIGHTERS if mv.get(k)}}
    if cp := e.get("compelled"):
        out["compelled"] = {**cp, "target": n(cp.get("target"))}
    for key in ("actor_state", "target_state"):
        if s := e.get(key):
            out[key] = {**s, "range": {n(k): v for k, v in (s.get("range") or {}).items()}}
            if s.get("pinned_by"):
                out[key]["pinned_by"] = n(s["pinned_by"])
    out["flags"] = [_said_flag(f, names) for f in e.get("flags", [])]
    return out


MOVED_FIGHTERS = ("toward", "away", "dragging", "ally")  # the fighter fields of a `moved` record (ids)


def _said_flag(f: str, names: dict) -> str:
    """A `<id>:<tag>` flag as `<name>:<tag>` (any other flag as it is)."""
    who, sep, tag = f.rpartition(":")
    return f"{names[who]}{sep}{tag}" if sep and who in names else f


def summary(e: dict) -> str:
    """The whole turn in a few plain sentences for the narrator.

    The whole turn in a few plain sentences for the narrator: who did what to whom, whether it worked, how hard
    it landed, what changed. No rolls, stats or HP numbers.
    """
    return _sentences_text(_summary_sentences(e, acted=True))


WAIT = "wait"  # the common "do nothing" action: narration_line() leaves it out


def narration_line(e: dict) -> str | None:
    """The turn's narrator line for the narration log, without the part that does nothing; None when nothing is left.

    A `wait` ("do nothing") or a skipped turn that just "does nothing" loses that sentence (and the closing ones about
    the action): a move made before it, terrain, bleeding, a hold's effects stay. Any other turn is its summary().
    """
    idle = e.get("action") == WAIT or (e.get("skipped") and e.get("why", "does nothing") == "does nothing")
    out = _summary_sentences(e, acted=not idle)
    return _sentences_text(out) if out else None


def _sentences_text(out: list[str]) -> str:
    """summary(): the sentences joined, each with a capital letter, the last one with its full stop."""
    return ". ".join(x[0].upper() + x[1:] for x in out) + "."


def _summary_sentences(e: dict, *, acted: bool) -> list[str]:
    """summary()'s sentences; without `acted`, the action's own sentences and the closing ones are left out."""
    e = said(e)
    a, t = e["actor"], e.get("target")
    out = []
    say = Namer()  # feature names: "a pillar", then "the pillar"
    if mv := e.get("moved"):  # the move before the action comes first, in words: no cells
        out.append(move_sentence(mv, a, t, say))
    out += terrain_sentences(e, say, "move")  # what the way did to them, as it happened
    if acted:
        out += _turn_sentences(e, a, t, say)
    out += terrain_sentences(e, say, "action")  # a slip-away's, a disengage's or a drag's cells
    if mv := e.get("moved_after"):  # the move after the action, told like the one before
        out.append("Then " + move_sentence(mv, a, t, say))
    out += terrain_sentences(e, say, "then")
    out += terrain_sentences(e, say)  # the end of the turn: shoved, stay
    for f in e["flags"]:
        if (text := summary_flag(f, e)) and text not in out:
            out.append(text)
    if acted:
        out += _closing_sentences(e, a, t)
    return out


def _turn_sentences(e: dict, a: str, t: str | None, say: Callable[..., str]) -> list[str]:
    """summary(): the skip, the interrupted action, or the action taken and what it did."""
    if e.get("skipped"):
        return [f"{a} {e.get('why', 'does nothing')}"]  # no "turn": the narrator doesn't know the game has them
    if e.get("result") == "interrupted":
        return [f"The {e['action_name']} never comes"]  # stopped on the way: the action was never taken
    return _action_sentences(e, a, t, say)


def _beat_action(e: dict, a: str, t: str | None, stop: dict | None) -> list:
    """beat(): the action tried and how it went, or the stop that kept it from being taken."""
    if e["result"] == "interrupted":
        return [f"{a} stopped on {fmt_cell(stop['at'])} by {stop['feature']}; {e['action_name']} not taken"]
    return [
        f"{a} tries: {e['action_name']}" + (f" ({e['object']})" if e.get("object") else "") + (f" on {t}" if t else ""),
        {"miss": f"it {miss_word(e)}", "crit": "it lands perfectly", "hit": "it works"}.get(e["result"], "done"),
    ]


def _beat_effects(e: dict, a: str, t: str | None) -> list:
    """beat(): the flank, the charge, the damage, the landing, the push, the heal, the conditions."""
    parts = []
    if e.get("flanked_by"):
        parts.append(f"{t} is caught between {a} and {e['flanked_by']}")
    if e.get("charged"):
        parts.append(f"{a} charges")
    if e.get("high_ground"):
        parts.append(f"{a} from {e['high_ground']}")
    if e.get("damage"):
        parts.append(f"{e['damage']} damage")
    if e.get("landed") and e.get("target_state"):
        parts.append(f"{t} lands on {fmt_cell(e['landed'])}")
    if e.get("pushed"):
        parts.append(f"{t} is pushed {e['pushed']} cell{'s' if e['pushed'] != 1 else ''}")
    if e.get("push_blocked"):
        parts.append(f"{e['push_blocked']} cell{'s' if e['push_blocked'] != 1 else ''} of the push blocked")
    if e.get("slid"):
        parts.append(f"{t} slides {len(e['slid'])} more cell{'s' if len(e['slid']) != 1 else ''}")
    if f := e.get("fell"):
        n = f["levels"]
        parts.append(
            f"{f['name']} falls {n} level{'s' if n != 1 else ''} to {fmt_cell(f['to'])} "
            f"({f['damage']} damage, AGI {f['check']['roll']} vs {f['check']['need']}{', prone' if f['prone'] else ''})"
        )
    if e.get("cushioned"):
        parts.append(f"cushioned by {e['cushioned']}")
    if e.get("dark"):
        parts.append(f"{t} in the dark")
    if e.get("healed"):
        parts.append(f"{t} recovers {e['healed']} HP")
    parts += [f"{t} {BEAT_COND[c]}" for c in e.get("target_conditions", [])]
    parts += [f"{a} {BEAT_COND[c]}" for c in e.get("actor_conditions", [])]
    return parts


def _beat_terrain(r: dict) -> str:
    """beat(): one cell effect, with its check."""
    chk = r["check"]
    bit = f"{r['name']} vs {r['feature']} ({r['when']}{', sprung' if r.get('sprung') else ''})"
    if chk:
        bit += f": {chk['roll']} vs {chk['need']}, " + ("avoided" if chk["ok"] else "fails")
    if not chk or not chk["ok"]:
        bit += "".join(f", {BEAT_COND[c]}" for c in r["conditions"])
        bit += f", {r['damage']} damage" if r["damage"] else ""
    return bit


# _beat_flag()'s plain flags: (suffix, what follows the name), checked in this order
_HP_FLAGS = (
    (":down", "goes down"),
    (":dead", "is dead"),
    (":back_up", "is back in the fight, weakened"),
    (":wants_to_yield", "wants to give up"),
)
_HOLD_FLAGS = (
    (":unconscious", "passes out"),
    (":woke_up", "comes to, groggy"),
    (":released", "is pulled free of the hold"),
    (":submission_locked", "is caught in a hold they can't escape"),
)


def _suffix_flag(f: str, table: tuple[tuple[str, str], ...]) -> str | None:
    """The beat of flag `f` from the first suffix of `table` it ends with (the name, then the words), or None."""
    for suffix, words in table:
        if f.endswith(suffix):
            return f"{f.split(':', maxsplit=1)[0]} {words}"
    return None


def _beat_flag_hp(f: str) -> str | None:
    """_beat_flag(): down, dead, back up, wanting to yield."""
    return _suffix_flag(f, _HP_FLAGS)


def _beat_flag_hold(f: str) -> str | None:
    """_beat_flag(): out cold, awake again, free of a hold, locked in one."""
    return _suffix_flag(f, _HOLD_FLAGS)


def _beat_flag_will(f: str, e: dict) -> str | None:
    """_beat_flag(): compelled, fled, steadied, shaking off a compulsion."""
    if f.endswith(":compelled") and e.get("compelled"):
        cp = e["compelled"]
        return (
            f"{f.split(':', maxsplit=1)[0]} is compelled to use {cp['what']}"
            + (f" against {cp['target']}" if cp.get("target") else "")
            + f" ({cp['turns']} turn{'s' if cp['turns'] != 1 else ''})"
        )
    if f.endswith(":fled"):
        return f"{f.split(':', maxsplit=1)[0]} gets away and leaves the fight"
    if f.endswith(":steadied"):
        return f"{f.split(':', maxsplit=1)[0]} steadies themselves and stays in the fight"
    if f.endswith(":shook_off"):
        return f"{f.split(':', maxsplit=1)[0]} shakes off the compulsion"
    return None


def _beat_flag(f: str, e: dict) -> str | None:
    """beat(): a flag in words (None for the knockdown, said by the conditions); any other flag as it is."""
    if (text := _beat_flag_hp(f)) is not None:
        return text
    if (text := _beat_flag_hold(f)) is not None:
        return text
    if (text := _beat_flag_will(f, e)) is not None:
        return text
    if f.endswith(":driven_back"):
        return f"{f.split(':', maxsplit=1)[0]} is driven back against {e.get('against', 'the wall')}"
    return f if f != "knockdown" else None


def _beat_state(e: dict, a: str, t: str | None) -> list:
    """beat(): how the defender looks, and the range a grapple or a move left them at."""
    parts = []
    ts = e.get("target_state")
    if ts and ts["hp_band"] not in ("fresh", "down", "dead"):
        parts.append(f"{t} looks {ts['hp_band']}")
    if t and e["category"] in ("grapple", "movement") and ts:
        r = ts["range"].get(a, "apart")
        parts.append(
            {
                "apart": "they are apart",
                "striking": "they are within arm's reach",
                "clinch": "they are locked together",
            }[r]
        )
    return parts


def beat(e: dict) -> str:
    """The turn in one technical line (rolls, cells, damage) for the log."""
    e = said(e)
    a, t = e["actor"], e.get("target")
    parts = []
    if mv := e.get("moved"):
        parts.append(f"{a} moves {fmt_cell(mv['from'])} -> {fmt_cell(mv['to'])}")
    stop = e.get("interrupted")
    parts += _beat_action(e, a, t, stop)
    parts += _beat_effects(e, a, t)
    if mv := e.get("moved_after"):
        parts.append(f"then {a} moves {fmt_cell(mv['from'])} -> {fmt_cell(mv['to'])}")
    if stop and e["result"] != "interrupted":
        parts.append(f"stopped on {fmt_cell(stop['at'])} by {stop['feature']}")
    parts += [_beat_terrain(r) for r in e.get("terrain", [])]
    for f in e["flags"]:
        if (text := _beat_flag(f, e)) is not None:
            parts.append(text)
    parts += _beat_state(e, a, t)
    if e.get("then_blocked"):
        return "; ".join(parts) + f" (no move after: {e['then_blocked']})."
    return "; ".join(parts) + "."


# --------------------------------------------------------------------------- states in, states out


@contextmanager
def seen_traps(traps: dict) -> Iterator[None]:
    """While it is open, what narrates and shows the room (features(), shown_entry()) sees these traps."""
    token = _SEEN_TRAPS.set(traps)
    try:
        yield
    finally:
        _SEEN_TRAPS.reset(token)


def new_state(defs: Defs, ids: Iterable[str] = (), statuses: dict[str, dict] | None = None) -> FightState:
    """A state of `defs` with these fighters present: each with its status in `statuses`, else a fresh one."""
    ids = list(ids)
    given = statuses or {}
    return FightState(
        defs=defs,
        fighters={i: given[i] if i in given else fresh_status(defs.sheets[i]) for i in ids},
        present=frozenset(ids),
    )


def make_defs(sheets: Iterable[dict], grid: dict | None = None, lib: Library | None = None) -> Defs:
    """Definitions of these sheets (each with its `_id`) on `grid` (default: the default map) and the library."""
    return Defs({c["_id"]: c for c in sheets}, lib or library(), grid or default_grid())


def _command_scene(state: FightState, command: Command, *, copy_it: bool) -> tuple[Scene, dict, dict | None]:
    """The scene a command plays on (a working copy, or a view of the state), its actor and its target.

    Everyone `others` names (default: everyone present), then the target, then the actor, once each.
    """
    ids = list(state.ids() if command.others is None else command.others)
    for i in (command.target, command.actor):
        if i is not None and i not in ids:
            ids.append(i)
    scene = state.thaw(ids) if copy_it else state.view(ids)
    if command.env is not None:
        scene.env = set(command.env)
    return scene, scene.by_id[command.actor], scene.by_id.get(command.target) if command.target else None


def _command_action(actor: dict, command: Command) -> dict:
    """The action a command names: its id in the actor's pool (SystemExit naming the known ones), or inline."""
    if not isinstance(command.action, str):
        return command.action
    return find_action(actor, command.action)


def ground_slot(state: FightState, obj: object) -> object:
    """An object for a Command: its index when it is an entry of the state's ground (the same dict), else as given."""
    if isinstance(obj, dict):
        return next((i for i, o in enumerate(state.ground) if o is obj), obj)
    return obj


def _command_object(state: FightState, scene: Scene, command: Command) -> dict | None:
    """The object a command carries.

    The scene's own ground entry for an index (or for the state's own entry), else the new object.
    """
    slot = ground_slot(state, command.object)
    if isinstance(slot, int):
        return scene.ground[slot]
    return command.object


def _command_args(scene: Scene, command: Command) -> dict:
    """The keyword arguments of the scene-level resolve_scene() for a command."""
    return {
        "compel_target": scene.by_id.get(command.compel_target) if command.compel_target else None,
        "to": command.to,
        "then": command.then,
        "sides": scene.sides,
        "grid": scene.grid,
    }


def resolve(state: FightState, command: Command, dice: D.Dice) -> tuple[FightState, dict]:
    """Resolve one command on `state`: the new state and the outcome. `state` is never changed."""
    scene, actor, target = _command_scene(state, command, copy_it=True)
    a = _command_action(actor, command)
    obj = _command_object(state, scene, command)
    with seen_traps(scene.traps):
        ev = resolve_scene(
            actor,
            a,
            target,
            obj,
            dice,
            scene.fighters,
            away=command.away,
            land=command.land,
            **_command_args(scene, command),
        )
    return scene.freeze(), ev


def step(state: FightState, command: Command, dice: D.Dice) -> tuple[FightState, dict]:
    """A whole turn: resolve() then cleanup() of the scene the command played on (the unit a session logs)."""
    scene, actor, target = _command_scene(state, command, copy_it=True)
    a = _command_action(actor, command)
    obj = _command_object(state, scene, command)
    with seen_traps(scene.traps):
        ev = resolve_scene(
            actor,
            a,
            target,
            obj,
            dice,
            scene.fighters,
            away=command.away,
            land=command.land,
            **_command_args(scene, command),
        )
        notes = cleanup_scene(scene.fighters)
    ev["cleanup"] = notes
    return scene.freeze(), ev


def why_not(state: FightState, command: Command, *, skip_base: bool = False) -> str | None:
    """Why the command isn't legal on `state` (None: it is). Nothing is changed."""
    scene, actor, target = _command_scene(state, command, copy_it=False)
    a = _command_action(actor, command)
    with seen_traps(scene.traps):
        return why_not_scene(
            a,
            actor,
            target,
            scene.env,
            _command_object(state, scene, command),
            scene.fighters,
            scene.by_id.get(command.compel_target) if command.compel_target else None,
            to=command.to,
            then=command.then,
            sides=scene.sides,
            grid=scene.grid,
            skip_base=skip_base,
        )


def upkeep(state: FightState, actor_id: str, dice: D.Dice) -> tuple[FightState, dict]:
    """The turn of a fighter who can't act (upkeep_scene()): the new state and the outcome."""
    scene = state.thaw()
    with seen_traps(scene.traps):
        ev = upkeep_scene(scene.by_id[actor_id], dice, scene.grid)
    return scene.freeze(), ev


def cleanup(state: FightState, ids: Iterable[str] | None = None) -> tuple[FightState, list[tuple[str, str]]]:
    """cleanup_scene() of everyone present (or of `ids`): the new state and the notes (id of who changed, note)."""
    scene = state.thaw(ids)
    with seen_traps(scene.traps):
        notes = cleanup_scene(scene.fighters)
    return scene.freeze(), notes


def place(state: FightState, fid_: str, cell: tuple[int, int]) -> FightState:
    """`fid_` on `cell`, the distances to everyone present updated (ValueError with the reason when it can't)."""
    scene = state.thaw()
    place_scene(scene.by_id[fid_], cell, scene.fighters, scene.grid)
    return scene.freeze()


def relate(state: FightState, a: str, b: str, r: str) -> FightState:
    """The distance between fighters `a` and `b` set to `r` without moving anyone (relate_scene())."""
    scene = state.thaw([a, b])
    relate_scene(scene.by_id[a], scene.by_id[b], r)
    return scene.freeze()


def set_range(state: FightState, a: str, b: str, r: str) -> FightState:
    """Fighters `a` and `b` placed to be `r` apart (set_range_scene()), everyone else present kept clear."""
    scene = state.thaw()
    ca, cb = scene.by_id[a], scene.by_id[b]
    set_range_scene(ca, cb, r, [c for c in scene.fighters if c is not ca and c is not cb], scene.grid)
    return scene.freeze()


def spawn_object(state: FightState, name: str, count: int = 1, at: tuple[int, int] | None = None) -> FightState:
    """`count` instances of the common object `name` on the ground (on `at`, else near the map's centre)."""
    lib, grid = state.defs.library, state.defs.grid
    tpl = next((o for o in lib.objects if o["name"].lower() == name.lower()), None)
    if not tpl:
        msg = f"no common object '{name}' (known: {', '.join(o['name'] for o in lib.objects)})"
        raise SystemExit(msg)
    if at is not None:
        at = tuple(at)
        if at not in grid["cells"] or grid["cells"][at]["blocks"]:
            msg = f"can't put {name} on {fmt_cell(at, grid)}: not a floor cell of the map"
            raise SystemExit(msg)
        cells = [at] * count
    else:
        cells = spots(grid, count, state.ground)
    new = [dict(copy.deepcopy(tpl), at=list(c)) for c in cells]
    return state.replace(ground=(*state.ground, *new))


# --------------------------------------------------------------------------- commands


def find_action(c: dict, aid: str) -> dict:
    """The action `aid` in `c`'s pool (SystemExit naming the known ones)."""
    for a in all_actions(c):
        if a["id"] == aid:
            return a
    msg = f"no action '{aid}' for {c['name']}. Known: {', '.join(x['id'] for x in all_actions(c))}"
    raise SystemExit(msg)


def find_fighter(chars: Iterable[dict], arg: str) -> dict | None:
    """The fighter of `chars` a command line names: by name or by id, ignoring case (None: nobody)."""
    want = arg.lower()
    return next((c for c in chars if want in (c["name"].lower(), fid(c).lower())), None)


def _compel_args(a: dict, actor: dict, args: argparse.Namespace, scene: list[dict]) -> tuple[dict | None, dict | None]:
    """The act command's compulsion sheets: (error or None, the --compel-target sheet or None)."""
    comp = compulsion(actor)
    if comp and comp.get("target") and comp["target"] not in {fid(c) for c in scene}:
        return (
            {
                "error": "more sheets needed",
                "reason": f"{actor['name']} is compelled to go after {comp['target']}: pass their sheet with --with",
                "action": a["id"],
            },
            None,
        )
    spec = compel_spec(a)
    compel_t = None
    if spec and spec["target"] == "choose":
        if not args.compel_target:
            return (
                {
                    "error": "action not allowed",
                    "reason": "needs --compel-target NAME: who the defender is compelled to go after",
                    "action": a["id"],
                },
                None,
            )
        compel_t = find_fighter(scene, args.compel_target)
        if compel_t is None:
            return (
                {
                    "error": "more sheets needed",
                    "reason": f"--compel-target {args.compel_target}: pass their sheet with --with",
                    "action": a["id"],
                },
                None,
            )
    return None, compel_t


def _warn_unseen_holds(scene: list[dict], ev: dict) -> None:
    """A holder who can't act lets go, but only of the sheets we have: a warning for the others."""
    loaded = {fid(c) for c in scene}
    for c in scene:  # a holder who can't act lets go, but only of the sheets we have
        if not can_act(c):
            unseen = sorted(n for n, r in st(c)["range"].items() if r != "apart" and n not in loaded)
            if unseen:
                ev["flags"].append(
                    f"warning: {c['name']} can't act but is still in reach of {', '.join(unseen)}; "
                    "pass their sheet with --with so any hold on them is released"
                )


def _report_unplaced(scene: Sequence[dict]) -> bool:
    """Print the "not placed" error when a sheet of the scene has no cell yet; whether it did."""
    if unplaced := [c["name"] for c in scene if needs_cell(c)]:
        out(
            {
                "error": "not placed",
                "names": unplaced,
                "reason": "every sheet in the scene needs a cell: use `place FILE X,Y` (or `range`)",
            }
        )
        return True
    return False


def cmd_creatures(_args: argparse.Namespace) -> int:
    """The `creatures` command: the common creatures."""
    out(
        {
            "creatures": [
                {
                    "id": t["id"],
                    "name": t["name"],
                    "creature_type": creature_type(t),
                    "description": t.get("description"),
                    "stats": t["stats"],
                    "actions": [a["id"] for a in t.get("actions", [])],
                }
                for t in common_creatures()
            ]
        }
    )
    return 0


def cmd_spawn_creature(args: argparse.Namespace) -> int:
    """The `spawn-creature` command: new instance sheets of a creature."""
    taken = [load(p)["name"] for p in args.extra or []]
    made = spawn_creature(args.id, args.out, taken, args.count)
    out(
        {
            "spawned": [{"id": fid(c), "name": c["name"], "path": c["_path"]} for c in made],
            "names": {fid(c): c["name"] for c in made},
        }
    )
    return 0


def _sheets_state(session: Session, paths_: Iterable[str]) -> tuple[FightState, list[dict]]:
    """The session's state with these sheets joined (nothing committed), and their sheets in order.

    The command line's reading commands look at a fight with the sheets they were given, without writing them into it.
    """
    from fights.engine import session as S  # noqa: PLC0415  session imports this module

    sheets = [load(p) for p in paths_]
    if err := check_scene(sheets):
        raise SystemExit(err)
    state = session.state
    for c in sheets:
        state = S.joined_state(state, c)
    return state, sheets


def _act_scene(args: argparse.Namespace) -> tuple[FightState, dict, dict | None, list[dict]]:
    """The act command's scene: (state with everyone joined, attacker, defender or None, everyone in the scene).

    The same one twice is an error. The fighters are views of the (uncommitted) state.
    """
    sheets = [load(args.attacker)]
    if args.defender:
        sheets.append(load(args.defender))
    if len(sheets) > 1 and fid(sheets[1]) == fid(sheets[0]) and sheets[1]["name"] == sheets[0]["name"]:
        msg = "attacker and defender are the same character"
        raise SystemExit(msg)
    sheets += [load(p) for p in args.extra or []]
    if err := check_scene(sheets):
        raise SystemExit(err)
    from fights.engine import session as S  # noqa: PLC0415  session imports this module

    state = args.session.state
    for c in sheets:
        state = S.joined_state(state, c)
    scene = state.view([fid(c) for c in sheets]).fighters
    target = scene[1] if args.defender else None
    return state, scene[0], target, scene


def _held_sheets_error(a: dict, actor: dict, target: dict | None, scene: list[dict]) -> dict | None:
    """The act command's error when a clinch or a hold involves a sheet not given, or None.

    The act command's error when the clinch the actor fights out of, or the hold the action breaks, involves a
    sheet not given.
    """
    if a.get("vs_clinchers"):
        loaded = {fid(c) for c in scene}
        missing = sorted(n for n, r in st(actor)["range"].items() if r == "clinch" and n not in loaded)
        if missing:
            return {
                "error": "more sheets needed",
                "reason": (f"{actor['name']} is in a clinch with {', '.join(missing)}: pass the sheet(s) with --with"),
                "action": a["id"],
            }
    if target and (a.get("interrupt") is not None or a.get("requires", {}).get("target_pins_someone")):
        loaded = {fid(c) for c in scene}
        missing = sorted(n for n, r in st(target)["range"].items() if r != "apart" and n not in loaded)
        if missing:
            return {
                "error": "more sheets needed",
                "reason": f"{target['name']} is in reach of {', '.join(missing)}: pass the sheet(s) with --with",
                "action": a["id"],
            }
    return None


def cmd_act(args: argparse.Namespace) -> int:
    """The `act` command: resolve one action and print the outcome."""
    session = args.session
    state, actor, target, scene = _act_scene(args)
    a = find_action(actor, args.action)
    env = frozenset(filter(None, (args.env or "").split(",")))
    obj = parse_object_arg(args.object, state.ground)
    grid = session.grid
    if _report_unplaced(scene):
        return 1
    to = parse_cell(args.to, grid) if args.to else None
    then = parse_cell(args.then, grid) if args.then else None
    away = parse_cell(args.away, grid) if args.away else None
    if err := _held_sheets_error(a, actor, target, scene):
        out(err)
        return 1
    err, compel_t = _compel_args(a, actor, args, scene)
    if err:
        out(err)
        return 1
    land = parse_cell(args.land, grid) if args.land else None
    command = Command(
        actor=actor,
        action=a["id"],
        target=target if a.get("target", "opponent") != "self" else None,
        others=tuple(fid(c) for c in scene),
        object=obj,
        compel_target=compel_t,
        to=to,
        then=then,
        away=away,
        land=land,
        env=env,
    )
    reason = why_not(state, command)
    if reason and not args.force:
        out({"error": "action not allowed", "reason": reason, "action": a["id"]})
        return 1
    dice = D.Dice(args.seed)
    if args.dry_run:
        new, ev = step(state, command, dice)
    else:
        for c in scene:
            session.join(c.sheet)
        ev = session.act(command, dice, forced=reason)
        new = session.state
    ev.pop("cleanup", None)
    _warn_unseen_holds(new.view([fid(c) for c in scene]).fighters, ev)
    if reason:
        ev["flags"].append(f"forced: {reason}")
    out(ev)
    return 0


def parse_object_arg(raw: str | None, ground: Sequence[dict] = ()) -> int | dict | None:
    """JSON -> a new object; plain text -> the index in `ground` of the first object of that name."""
    if not raw:
        return None
    if raw.lstrip().startswith("{"):
        obj = json.loads(raw)
        if err := check_object(obj):
            msg = f"--object: {err}"
            raise SystemExit(msg)
        return obj
    found = next((i for i, o in enumerate(ground) if o["name"].lower() == raw.lower()), None)
    if found is None:
        msg = f"no '{raw}' in the pool (on the ground: {[o['name'] for o in ground] or 'nothing'})"
        raise SystemExit(msg)
    return found


def cmd_objects(args: argparse.Namespace) -> int:
    """The `objects` command: the common objects and the ground."""
    out({"objects": args.session.library.objects, "ground": list(args.session.state.ground)})
    return 0


def cmd_spawn(args: argparse.Namespace) -> int:
    """The `spawn` command: common objects added to the pool."""
    session = args.session
    new = session.spawn_object(args.name, args.count, parse_cell(args.at, session.grid) if args.at else None)
    out({"added": [o["name"] for o in new], "pool": list(session.state.ground)})
    return 0


def cmd_pool(args: argparse.Namespace) -> int:
    """The `pool` command: what lies on the ground."""
    out({"objects": list(args.session.state.ground)})
    return 0


def cmd_options(args: argparse.Namespace) -> int:
    """The `options` command: the actions usable now and why each other one isn't."""
    state, sheets = _sheets_state(
        args.session, [args.attacker, *([args.defender] if args.defender else []), *(args.extra or [])]
    )
    scene = state.view([fid(c) for c in sheets]).fighters
    actor = scene[0]
    target = scene[1] if args.defender else None
    comp = compulsion(actor)
    if comp and comp.get("target") and comp["target"] not in {fid(c) for c in scene}:
        out(
            {
                "error": "more sheets needed",
                "reason": f"{actor['name']} is compelled to go after {comp['target']}: pass their sheet with --with",
            }
        )
        return 1
    env = set(filter(None, (args.env or "").split(",")))
    grid = args.session.grid
    if _report_unplaced(scene):
        return 1
    dummy_obj = {"name": "object", "tags": []}
    usable, blocked = [], {}
    for a in all_actions(actor):
        t = None if a.get("target", "opponent") == "self" else target
        r = why_not_scene(a, actor, t, env, dummy_obj, scene, grid=grid, sides=state.sides)
        if r is None:
            usable.append(
                {
                    "id": a["id"],
                    "name": a["name"],
                    "category": a["category"],
                    "cost": a.get("cost", 0),
                    "source": a["source"],
                    "description": a.get("description"),
                }
            )
        else:
            blocked[a["id"]] = r
    out(
        {
            "actor": fid(actor),
            "defender": fid(target) if target else None,
            "names": {fid(c): c["name"] for c in scene},
            "state": band(actor),
            "position": st(actor).get("position"),
            "reachable": sorted(([x, y] for x, y in reachable(actor, scene, grid)), key=lambda c: (c[1], c[0])),
            "usable": usable,
            "blocked": blocked,
        }
    )
    return 0


def cmd_upkeep(args: argparse.Namespace) -> int:
    """The `upkeep` command: skip the turn of a character who can't act.

    Skip the turn of a character who can't act (down, unconscious, compelled with no way to comply):
    the `stay` effects of their cell on --map, bleeding and condition timers still tick.
    """
    c = args.session.join(load(args.file))
    out(args.session.upkeep(c, D.Dice()))
    return 0


def cmd_range(args: argparse.Namespace) -> int:
    """The `range` command: set the distance between two characters."""
    session = args.session
    state, sheets = _sheets_state(session, [args.a, args.b, *(args.extra or [])])
    a, b = sheets[0]["_id"], sheets[1]["_id"]
    try:
        set_range(state, a, b, args.range)
    except ValueError as e:
        out({"error": "can't place", "reason": str(e)})
        return 1
    for c in sheets:
        session.join(c)
    session.set_range(a, b, args.range)
    ca, cb = session.fighter(a), session.fighter(b)
    out(
        {
            "range": args.range,
            "between": [fid(ca), fid(cb)],
            "positions": {fid(c): st(c)["position"] for c in (ca, cb)},
            "names": {fid(c): c["name"] for c in (ca, cb)},
        }
    )
    return 0


def cmd_place(args: argparse.Namespace) -> int:
    """The `place` command: put a character on a cell."""
    session = args.session
    state, sheets = _sheets_state(session, [args.file, *(args.extra or [])])
    cell = parse_cell(args.cell, session.grid)
    try:
        place(state, sheets[0]["_id"], cell)
    except ValueError as e:
        out({"error": "can't place", "reason": str(e)})
        return 1
    for c in sheets:
        session.join(c)
    session.place(sheets[0]["_id"], cell)
    c = session.fighter(sheets[0]["_id"])
    out(
        {
            "placed": fid(c),
            "position": st(c)["position"],
            "range": dict(st(c)["range"]),
            "names": {fid(o): o["name"] for o in session.chars if fid(o) in {fid(x) for x in sheets}},
        }
    )
    return 0


def cmd_reset(args: argparse.Namespace) -> int:
    """The `reset` command: the named fighters are fresh again, the ground is emptied, the traps are live.

    The named fighters are fresh again (their starting status), the ground is emptied and the traps are live and
    unseen again, as one `reset` entry in the fight's log; no sheet is written.
    """
    session = args.session
    ids = [session.join(load(p)).fid for p in args.files]
    session.reset(ids)
    out({"reset": args.files, "fight": str(session.folder)})
    return 0


def initiative_of(c: dict) -> int:
    """The initiative bonus of `c` (from AGI and WIT on older sheets)."""
    if "initiative" in c:
        return c["initiative"]
    return (2 * c["stats"]["AGI"] + c["stats"]["WIT"]) // 3  # sheets built before the field existed


def cmd_initiative(args: argparse.Namespace) -> int:
    """The `initiative` command: d10 + initiative for each, the turn order."""
    dice = D.Dice(args.seed)
    rows = []
    for p in args.files:
        c = load(p)
        bonus = initiative_of(c)
        die = dice.roll("initiative", c)
        rows.append(
            {
                "id": fid(c),
                "name": c["name"],
                "file": p,
                "roll": die,
                "initiative": bonus,
                "total": die + bonus,
                "tiebreak": dice.tiebreak("initiative", c),
            }
        )
    rows.sort(key=lambda r: (r["total"], r["initiative"], r["tiebreak"]), reverse=True)
    for r in rows:
        r.pop("tiebreak")
    out({"order": [r["id"] for r in rows], "rolls": rows, "names": {r["id"]: r["name"] for r in rows}})
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """The `status` command: each fighter's state, or with --prose where everyone is."""
    session = args.session
    state, sheets = _sheets_state(session, args.files)
    chars = state.view([c["_id"] for c in sheets]).fighters
    if args.prose:  # where everyone is, in words (writes nothing)
        actor = None
        if args.actor is not None:
            actor = find_fighter(chars, args.actor)
            if actor is None:
                out({"error": "unknown actor", "name": args.actor})
                return 1
        print(positions_prose(chars, session.grid, actor))
        return 0
    res = {fid(c): band(c) for c in chars}
    res["names"] = {fid(c): c["name"] for c in chars}
    if state.ground:
        res["_ground"] = list(state.ground)  # what lies on the floor, each with its cell
    res["fight"] = str(session.folder)  # whose state this is
    out(res)
    return 0


def cmd_undo(args: argparse.Namespace) -> int:
    """The `undo` command: take the last change of the fight back and print it."""
    entry = args.session.undo()
    if entry is None:
        out({"error": "nothing to undo"})
        return 1
    out({"undone": entry})
    return 0


def parser() -> argparse.ArgumentParser:
    """The command line's parser (built here so the manual's tests can read its options)."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    _add_act(sub)
    _add_pool_commands(sub)
    _add_scene_commands(sub)
    p.add_argument("--common", help="folder (or one file) of common actions (default: data/common/actions/)")
    p.add_argument("--map", help="the map: a file or a map's name (default: the map named Arena)")
    p.add_argument(
        "--fight",
        metavar="DIR",
        help="the folder of the fight whose state (statuses and the ground, fight.state) is read and written "
        "(default: data/logs/cli/)",
    )
    p.add_argument("--common-objects", help="folder (or one file) of common objects (default: data/common/objects/)")
    p.add_argument(
        "--common-creatures", help="folder (or one file) of common creatures (default: data/common/creatures/)"
    )
    return p


def _add_act(sub: argparse._SubParsersAction) -> None:
    """parser(): the act command."""
    s = sub.add_parser("act")
    s.add_argument("attacker")
    s.add_argument("action")
    s.add_argument("defender", nargs="?")
    s.add_argument("--env", help="comma-separated scene tags available, e.g. wall,blinding")
    s.add_argument(
        "--object",
        help='object to pick up: a name from the pool, or new JSON {"name": "chair", "tags": ["heavy","swingable"]}',
    )
    s.add_argument(
        "--with",
        dest="extra",
        action="append",
        metavar="FILE",
        help="sheet of a third character the action may touch (e.g. whoever a holder is pinning); repeatable",
    )
    s.add_argument(
        "--compel-target",
        metavar="NAME",
        help=(
            'for a compel action with target "choose": who the defender must go after'
            " (their sheet must be in the scene)"
        ),
    )
    s.add_argument("--seed", type=int)
    s.add_argument("--dry-run", action="store_true", help="roll and report without saving")
    s.add_argument("--force", action="store_true", help="skip legality checks")
    s.add_argument("--to", metavar="X,Y", help="the cell to move to before the action (or where a dash/disengage goes)")
    s.add_argument("--then", metavar="X,Y", help="the cell to move to after the action (within the speed left)")
    s.add_argument("--away", metavar="X,Y", help="where an action that gets out of reach (set_range apart) ends")
    s.add_argument("--land", metavar="X,Y", help="where a thrown defender lands (a free cell next to the thrower)")
    s.set_defaults(fn=cmd_act)


def _add_pool_commands(sub: argparse._SubParsersAction) -> None:
    """parser(): options, the objects and creatures (listed, spawned), upkeep."""
    s = sub.add_parser("options")
    s.add_argument("attacker")
    s.add_argument("defender", nargs="?")
    s.add_argument("--env")
    s.add_argument("--with", dest="extra", action="append", metavar="FILE")
    s.set_defaults(fn=cmd_options)
    s = sub.add_parser("objects")
    s.set_defaults(fn=cmd_objects)
    s = sub.add_parser("spawn")
    s.add_argument("name")
    s.add_argument("-n", "--count", type=int, default=1)
    s.add_argument("--at", metavar="X,Y", help="the cell the objects lie on (default: free cells nearest the centre)")
    s.set_defaults(fn=cmd_spawn)
    s = sub.add_parser("pool")
    s.set_defaults(fn=cmd_pool)
    s = sub.add_parser("creatures")
    s.set_defaults(fn=cmd_creatures)
    s = sub.add_parser("spawn-creature")
    s.add_argument("id")
    s.add_argument("--out", required=True, help="folder for the instance sheets (e.g. the fight's folder)")
    s.add_argument("-n", "--count", type=int, default=1)
    s.add_argument(
        "--with",
        dest="extra",
        action="append",
        metavar="FILE",
        help="sheet already in the fight, so the new names don't clash with it; repeatable",
    )
    s.set_defaults(fn=cmd_spawn_creature)
    s = sub.add_parser("upkeep")
    s.add_argument("file")
    s.set_defaults(fn=cmd_upkeep)
    s = sub.add_parser("undo")
    s.set_defaults(fn=cmd_undo)


def _add_scene_commands(sub: argparse._SubParsersAction) -> None:
    """parser(): range, place, initiative, reset, status."""
    s = sub.add_parser("range")
    s.add_argument("a")
    s.add_argument("b")
    s.add_argument("range", choices=RANGES)
    s.add_argument(
        "--with",
        dest="extra",
        action="append",
        metavar="FILE",
        help="the other sheets in the scene: avoided when placing, distances kept up to date",
    )
    s.set_defaults(fn=cmd_range)
    s = sub.add_parser("place")
    s.add_argument("file")
    s.add_argument("cell", metavar="X,Y", help="the cell: X,Y, or X,Y,LEVEL on a map with levels (0 = the ground)")
    s.add_argument(
        "--with",
        dest="extra",
        action="append",
        metavar="FILE",
        help="the other sheets in the scene (their distances to the placed one are updated)",
    )
    s.set_defaults(fn=cmd_place)
    s = sub.add_parser("initiative")
    s.add_argument("files", nargs="+")
    s.add_argument("--seed", type=int)
    s.set_defaults(fn=cmd_initiative)
    s = sub.add_parser("reset")
    s.add_argument("files", nargs="+")
    s.set_defaults(fn=cmd_reset)
    s = sub.add_parser("status")
    s.add_argument("files", nargs="+")
    s.add_argument("--prose", action="store_true", help="where everyone is, in words, instead of the JSON")
    s.add_argument("--actor", metavar="NAME", help="with --prose: only those within the actor's horizon")
    s.set_defaults(fn=cmd_status)


SHEET_ARGS = ("attacker", "defender", "a", "b", "file")  # the commands' arguments that are one sheet
SHEET_LISTS = ("extra", "files")  # and those that are a list of sheets


def by_name(args: argparse.Namespace) -> None:
    """main(): every sheet argument found by name too (FN.lookup() in FIGHTERS_PATH), and --map in MAPS_PATH."""
    for attr in SHEET_ARGS:
        if getattr(args, attr, None):
            setattr(args, attr, FN.lookup(getattr(args, attr), FIGHTERS_PATH))
    for attr in SHEET_LISTS:
        if getattr(args, attr, None):
            setattr(args, attr, [FN.lookup(f, FIGHTERS_PATH) for f in getattr(args, attr)])
    if args.map:
        args.map = FN.lookup(args.map, MAPS_PATH)


def sheet_args(args: argparse.Namespace) -> list[str]:
    """Every sheet the command line names (after by_name()): the name index of an old fight state starts with them."""
    out_ = [getattr(args, a) for a in SHEET_ARGS if getattr(args, a, None)]
    return out_ + [f for a in SHEET_LISTS for f in getattr(args, a, None) or []]


def main(argv: list[str] | None = None) -> int:
    """Run the command line: open the fight, run the command, return its exit code."""
    p = parser()
    args = p.parse_args(argv)
    by_name(args)
    args.session = open_fight(
        Path(args.fight) if args.fight else CLI_FIGHT,
        load_map(args.map) if args.map else None,
        sheets=sheet_args(args),
        library=library(args.common, args.common_objects, args.common_creatures),
    )
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
