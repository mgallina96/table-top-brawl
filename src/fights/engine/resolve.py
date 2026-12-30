#!/usr/bin/env python3
"""Brawl action resolver.

Resolves ONE action between characters stored as <char_name>.json files (definitions only),
saves their current status in the fight's state (--fight DIR, default <saves>/cli/: fight.state)
and prints the outcome as JSON.
It never decides when a fight ends: it only reports flags (down, dead, back_up, wants_to_yield, ...).

Commands (uv run fights-resolve COMMAND ...)
  act      ATTACKER.json ACTION_ID [DEFENDER.json] [--with OTHER.json ...] [--env wall,blinding] [--object NAME|JSON] [--item N|NAME] [--seed N] [--dry-run] [--force]
  pool                                                     list objects lying on the ground (dropped, not held)
  objects                                                  list the common objects (<setting>/common/objects/)
  spawn    NAME [-n COUNT]                                 add instance(s) of a common object to the pool
  options  ATTACKER.json [DEFENDER.json] [--with OTHER.json ...] [--env ...]   list actions usable right now
  range    A.json B.json apart|striking|clinch [--with ...]  set distance between two characters (places them to match)
  place    FILE.json X,Y [--with OTHER.json ...]           put a character on a cell of the map
  initiative FILE.json [FILE.json ...] [--seed N]          roll d10 + initiative, print turn order
  upkeep   FILE.json                                       skip a down character's turn (bleeding and timers still tick)
  reset    FILE.json [FILE.json ...]                       back to the starting status; empties the ground
  status   FILE.json [FILE.json ...]                       print current status

Actions: every character can use the common pool in <setting>/common/actions/ (or
--common PATH) plus the actions in their own sheet. Legality (stats, range, stamina, conditions,
scene) is checked here. <setting>/common/actions/, objects/ and creatures/ are folders: every
.json file in them or their subfolders is loaded, whatever its name, and holds an "actions",
"objects" or "creatures" list.

Object pool: whatever a character drops (knocked down, disarmed, thrown, falls prone) lands in
a shared pool kept in the fight's state (the "ground" of fight.state), available to anyone.
Items are {"name", "tags"}; equal items may repeat. A pick-up action takes `--object NAME` to
grab one from the pool, or `--object '{"name": ..., "tags": [...]}'` for a new scene object.
Held objects are never in the pool; broken ones are gone. A fighter's pack (carried, not held) is
named by `--item N|NAME` for a draw or a use from the pack.

One `act` call = the attacker's whole turn: stances cleared and +1 stamina at the start, then the
move (`--to X,Y`, free, up to the fighter's speed), then the action; condition timers and bleeding
applied at the end.

Grid: fighters stand on the cells of a map (`--map PATH`, default <setting>/maps/arena.json; (0, 0) is the
top-left cell). Distance is derived from the cells: next to each other = striking (or clinch, a
relation between adjacent fighters), two cells or more = apart.
"""  # noqa: E501  --help prints this docstring as written

from __future__ import annotations

import argparse
import copy
import dataclasses
import heapq
import itertools
import json
import math
import os
import re
import sys
import tempfile
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from fractions import Fraction
from functools import lru_cache, cache
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from fights.engine import filenames as FN
from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import light as LT
from fights.engine import paths, schema
from fights.engine import settings as ST
from fights.engine import rips as RIPS
from fights.engine import soil as SOIL
from fights.engine.events import Events
from fights.engine import steps as S
from fights.engine.steps import query as Q
from fights.engine.steps.migrate import migrate_action as MIGRATE
from fights.engine.steps.migrate import migrate_sheet
from fights.engine.state import (
    Command,
    Defs,
    Fighter,
    FightState,
    Library,
    Scene,
    Traps,
    copy_grapples,
    copy_ground,
    copy_status,
)
from fights.engine.vocab import (  # re-exported: R.STATS, R.CONDITIONS, ...
    CANCELS,
    CATEGORIES,
    COMPEL_FALLBACKS,
    COMPEL_TARGETS,
    COND_LISTS,
    CONDITIONS,
    CREATURE_TYPES,
    DAMAGE_TYPES,
    DAMAGE_WORDS,
    DOT_DAMAGE,
    DARK,
    DIRECTIONS,
    PHYSICAL_DAMAGE,
    PUSH_DIRS,
    RESIST_PREFIX,
    FOOTPRINT,
    GEAR_MOD_KEYS,
    GEAR_UNSTOPPABLE,
    ATTITUDES,
    DEFAULT_ATTITUDE,
    LETHALITY,
    MOVES,
    NERVE_DC,
    RANGES,
    SEVERITY,
    SIZES,
    SLIPPERY,
    SLOT_PIECES,
    SLOTS,
    SPEED,
    SPILL_KINDS,
    SPOT_MAX,
    SPOTS,
    SPREAD_DC,
    STACKING,
    TRAIT_WITHIN,
    SPLIT_COUNT,
    STAT_MAX,
    STAT_MIN,
    STATS,
    STYLES,
    TARGET_VS_SELF,
    severity,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Iterator, Sequence

    from fights.engine.session import Session

COMMON_PATH = paths.COMMON_ACTIONS  # folders of JSON files (any names, any subfolders), or a single file
COMMON_OBJECTS_PATH = paths.COMMON_OBJECTS
COMMON_CREATURES_PATH = paths.COMMON_CREATURES
COMMON_FINISHERS_PATH = paths.COMMON_FINISHERS
STATE = "fight.state"  # in a fight's folder: {"version": 3, "seq", "fighters": {id: status}, "present", "ground", ...}
STATE_VERSION = 7  # fight.state's version; older ones (by id, by name, none at all) are migrated on read
CLI_FIGHT = paths.LOGS / "cli"  # the CLI's standing scratch fight (--fight)
# traps (cell effects with `once`, legend entries with `hidden`) are the fight state's (`Traps`): `spent` holds
# (x, y, i) for the i-th effect of the cell's entry once it fired there, `revealed` the hidden cells set off
NO_TRAPS: dict = {"spent": frozenset(), "revealed": frozenset()}  # a room nothing has fired in
_SEEN_TRAPS: ContextVar = ContextVar("_SEEN_TRAPS", default=None)  # the traps narration and the map look at
_DISPLAY: dict = {"map": None}  # the map of the session opened last: where fight_map() says cells (display only)
THROW_RANGE = 6  # cells a thrown object reaches; a range_mod's "far" key starts at this distance
CRIT_MARGIN = 5  # an attack beating the defence by this much (or more) is a critical hit
DAZE_MARGIN = 3  # a heavy held object (not a ranged one) hitting by this much (or more) dazes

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
    "burning": "is on fire",
    "wet": "is soaked",
    "poisoned": "is poisoned",
    "pinned": "is pinned down",
    "compelled": "is compelled",
    "guarding": "covers up",
    "bracing": "braces",
    "bolstered": "is bolstered",
    "slowed": "is slowed",
    "rooted": "is rooted to the spot",
    "hastened": "is quick on their feet",
    "bloodlust": "is mad with bloodlust",
    "demoralized": "loses heart",
    **{f"{RESIST_PREFIX}{kind}": f"is warded against the {word}" for kind, word in DAMAGE_WORDS.items()},
}


# --------------------------------------------------------------------------- io


BODY_KEYS = ("died_at", "fell")  # of who lies: a body's cell (bury()), how they fell (falls.py)


def forget_body(s: dict) -> None:
    """Drop from a status what only who lies has: they live again, or another fight or map begins."""
    for key in BODY_KEYS:
        s.pop(key, None)


def fresh_status(c: dict) -> dict:
    """A copy of the sheet's starting status, as a fight starts it: not placed yet, nowhere fallen."""
    s = copy.deepcopy(c["starting_status"])
    s.pop("position", None)
    forget_body(s)
    RIPS.lift(s)
    if s.get("pack"):  # a starting pack's equal stacks join as one
        s["pack"] = merged(s["pack"])
    return drop_grapple_keys(s)  # a starting status never holds a grapple (older sheets list the keys)


def preset_status(c: dict, entry: dict) -> dict | None:
    """The status a scenario's preset or wave fighter starts with when its entry carries a loadout.

    The one place a loadout becomes a status. The entry's `pack` replaces the sheet's or creature's starting pack, its
    equal stacks merged; `worn` replaces what they wear; `holding` (the scenario's, or a peaceful place's memory,
    `peace.setup()`, which may be None) replaces what they start holding; `asleep` (a peaceful place at night,
    `peace.at_night()`) starts them prone with the status key `asleep`. None: the sheet's own fresh status.
    """
    if not {"pack", "worn", "holding"} & entry.keys() and not entry.get("asleep"):
        return None
    s = fresh_status(c)
    if "pack" in entry:
        s["pack"] = merged(copy.deepcopy(entry["pack"] or []))
    if "worn" in entry:
        s["worn"] = copy.deepcopy(entry["worn"] or [])
    if "holding" in entry:
        s["holding"] = copy.deepcopy(entry["holding"])
    if entry.get("asleep"):  # a sleeper of a peaceful place at night (peace.at_night()): prone, marked asleep
        if not immune_to(Fighter.stub(c, s), "prone"):
            s["conditions"]["prone"] = None
        s["asleep"] = True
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
    data = prepare_actions(json.loads(Path(path).read_text(encoding="utf-8")))
    if err := schema.load_error(data):
        msg = f"{path}: {err}"
        raise SystemExit(msg)
    data.pop("current_status", None)
    data["_id"] = Path(path).stem
    data["_path"] = path
    return data


def prepare_actions(data: object) -> object:
    """`data` (a sheet or a creature template) with its actions in the new shape, as every loader reads it.

    Old files keep loading: an action written the old way is converted on read; a new one is left as it is. A size
    tag becomes `size` (migrate_sheet()).
    """
    if isinstance(data, dict) and "stats" in data:
        migrate_sheet(data)
    if isinstance(data, dict) and isinstance(data.get("actions"), list):
        data["actions"] = [MIGRATE(a) if isinstance(a, dict) else a for a in data["actions"]]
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
        f = FN.located(f, folder)  # noqa: PLW2901  a portable path (save-repo) read as this machine's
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
    different ones. Through layers (settings.Layers) that holds within each layer; a layer's entry replaces an
    ancestor's with the same identity (in its place), a new one comes after, and a hidden identity is left out.
    """
    if not (isinstance(root, ST.Layers) and len(root.folders) > 1):
        return _layer_entries(root.own if isinstance(root, ST.Layers) else root, key, ident)
    present = [(i, f) for i, f in enumerate(root.folders) if f.exists()]
    if not present:
        msg = f"{root.own}: no such folder"
        raise SystemExit(msg)
    layers = {i: _layer_entries(f, key, ident) for i, f in present}

    def norm(e: dict) -> str | None:
        k = ident(e)
        return k.lower() if isinstance(k, str) else None

    winner: dict[str, tuple[Path, dict]] = {}
    for i, _ in present:  # own first: the first entry of an identity wins
        hidden = root.hidden_above(i)
        for f, e in layers[i]:
            k = norm(e)
            if k is not None and k not in winner and k not in hidden:
                winner[k] = (f, e)
    out: dict[object, tuple[Path, dict]] = {}
    for i, _ in reversed(present):  # the deepest layer's order, overrides in place
        for n, (f, e) in enumerate(layers[i]):
            k = norm(e)
            if k is None:  # a malformed identity is the validator's to report: kept as it is
                out[(i, n)] = (f, e)
            elif k in winner and k not in out:
                out[k] = winner[k]
    return list(out.values())


def _layer_entries(root: str | Path, key: str, ident: Callable[[dict], object]) -> list[tuple[Path, dict]]:
    """load_entries() of one folder (or file): every entry, a repeated identity an error."""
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
    prepare: Callable[[dict], dict] | None = None,
) -> list[dict]:
    """The `key` entries under `root` (load_entries()), each checked in turn; a SystemExit names the first bad one.

    With `source`, each entry that passed its check gets it as its "source"; `prepare` is applied to each entry first
    (an action migrated to the new shape, a creature's actions too).
    """
    entries = load_entries(root, key, ident)
    if prepare is not None:
        entries = [(f, prepare(e)) for f, e in entries]
    for f, e in entries:
        if err := check(e):
            msg = f"{f}: {label(e)}: {err}"
            raise SystemExit(msg)
        if source is not None:
            e["source"] = source
    return [e for _, e in entries]


_LIBRARIES: dict[tuple, Library] = {}  # the libraries library() handed out, by their folders
_DEFAULT: list[Library] = []  # the app's own library (use_library()): what library() gives by default


def library(
    common: str | Path | None = None, objects: str | Path | None = None, creatures: str | Path | None = None
) -> Library:
    """The `Library` of these folders (default: COMMON_PATH, COMMON_OBJECTS_PATH, COMMON_CREATURES_PATH).

    One per set of folders: asking again gives the same library, with its pools read already (reload_library()
    forgets them). With no folders and an app's own library set (use_library()), that one.
    """
    if _DEFAULT and common is None and objects is None and creatures is None:
        return _DEFAULT[0]
    folders = tuple(
        given if isinstance(given, ST.Layers) else Path(given)
        for given in (
            COMMON_PATH if common is None else common,
            COMMON_OBJECTS_PATH if objects is None else objects,
            COMMON_CREATURES_PATH if creatures is None else creatures,
        )
    )
    key = tuple(f.key if isinstance(f, ST.Layers) else f for f in folders)  # layers: by every folder and hide
    if key not in _LIBRARIES:
        _LIBRARIES[key] = Library(*folders)
    return _LIBRARIES[key]


def default_library() -> Library | None:
    """The app's own library use_library() set (None: library() gives the folders' own)."""
    return _DEFAULT[0] if _DEFAULT else None


def use_library(lib: Library | None) -> None:
    """Make `lib` (built from an app's options) what library() gives by default; None: the defaults again."""
    _DEFAULT.clear()
    if lib is not None:
        _DEFAULT.append(lib)


def reload_library() -> None:
    """Forget every library read so far: the next one reads the folders again (a file was edited or saved)."""
    _LIBRARIES.clear()
    if _DEFAULT:
        _DEFAULT[0] = Library(*_DEFAULT[0].paths)


def common_objects() -> list:
    """Templates of the objects a scene can add to the pool (every file under <setting>/common/objects/)."""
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
    """Why a creature template (from <setting>/common/creatures/) is malformed (schema.CreatureTemplate), or None."""
    return schema.check_creature(t)


def common_creatures() -> list:
    """Templates of the generic creatures a fight can spawn (every file under <setting>/common/creatures/)."""
    return library().creatures


def common_finishers() -> list[dict]:
    """The finisher ideas of <setting>/common/finishers/ ([] without the folder), whoever they are for.

    Read again on every call, as the setting's finisher chance is: an edited file counts at the next press of `l`.
    """
    root = COMMON_FINISHERS_PATH
    if not any(Path(f).exists() for f in (root.folders if isinstance(root, ST.Layers) else (root,))):
        return []
    return checked_entries(
        root, "finishers", lambda f: f.get("id"), schema.check_finisher, lambda f: f"finisher {f.get('id')!r}"
    )


def missing_finishers(entries: object) -> list[str]:
    """The ids a `finishers` list names that no common finisher has ([] when the files can't be read: theirs to say)."""
    named = [f["id"] for f in entries if isinstance(f, dict) and f.get("id")] if isinstance(entries, list) else []
    if not named:
        return []
    try:
        known = {f["id"] for f in common_finishers()}
    except SystemExit:
        return []
    return [i for i in named if i not in known]


def finisher_fits(f: dict, c: dict) -> bool:
    """Whether the common finisher `f` is one `c` may take: its `tags`, `tags_any` and `tags_not`, as an action's."""
    return tags_problem({f"self_{k}": f.get(k, []) for k in ("tags", "tags_any", "tags_not")}, c, "", "self") is None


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
        "low_hp_checked": False,
    }
    if tpl.get("pack"):  # what each one carries (money, a bandage)
        status["pack"] = copy.deepcopy(tpl["pack"])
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
    if size(tpl) != "medium":
        sheet["size"] = size(tpl)
    for key in ("side", "lethality", "attitude", "blood", "gore", "icon"):
        if tpl.get(key):
            sheet[key] = tpl[key]
    for key in ("tags", "resistant", "immune"):
        if tpl.get(key):
            sheet[key] = list(tpl[key])
    for key in ("traits", "split", "finishers"):  # passive reactions; what it becomes when it falls; finisher ideas
        if tpl.get(key):
            sheet[key] = copy.deepcopy(tpl[key])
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
        add_to_ground(ground_of(c), o)
        s["holding"] = None


def drop_pack(c: dict, ev: Events) -> None:
    """Every pack item, then every worn piece, falls on `c`'s cell and joins the pool (one `PackDropped`): dying.

    A stack merges with the same stack already on that cell.
    """
    s = st(c)
    pack, worn = s.get("pack") or [], s.get("worn") or []
    if not pack and not worn:
        return
    cell = position(c)
    for o in (*pack, *worn):
        o2 = copy.deepcopy(o)
        if cell is not None:
            o2["at"] = list(cell)
        add_to_ground(ground_of(c), o2)
    if pack:
        s["pack"] = []
    if worn:
        s["worn"] = []
    ev.emit(EV.PackDropped(who=fid(c), items=tuple(o["name"] for o in (*pack, *worn))))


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


def held_label(o: dict | None) -> str | None:
    """What a held object is called on the screens: its name, with "×N" for a consumable with more than one use left.

    Money is its count and the currency ("37 dollars"), another stack its name with "×N".
    """
    if not o:
        return None
    if is_money(o):
        return money_label(count_of(o))
    if stackable(o) and count_of(o) > 1:
        return f"{o['name']} ×{count_of(o)}"
    n = o.get("uses", 1)
    return o["name"] + (f" ×{n}" if o.get("use") and isinstance(n, int) and n > 1 else "")


LIGHT_WEIGHT = 1  # a light object's weight in a pack
HEAVY_WEIGHT = 8  # a heavy one's
MIN_WEIGHT = 2  # anything else: 1 + its STR requirement, at least this
BULKY = "bulky"  # the tag of an object that can be held but never packed


def unit_weight(o: dict) -> int:
    """What one of `o` weighs: its `weight`, else 1 light, 8 heavy, else 1 + its STR requirement (at least 2)."""
    if isinstance(o.get("weight"), int):
        return o["weight"]
    tags = o.get("tags", [])
    if "light" in tags:
        return LIGHT_WEIGHT
    if "heavy" in tags:
        return HEAVY_WEIGHT
    return max(MIN_WEIGHT, 1 + (o.get("requires") or {}).get("STR", 0))


def weight(o: dict) -> int:
    """What `o` weighs in a pack: unit_weight(), times ceil(count / bundle) for a stack."""
    return unit_weight(o) * -(-count_of(o) // bundle_of(o))


# --------------------------------------------------------------------------- stacks and containers

STACKABLE = schema.STACKABLE  # the tag of an object with a count
CONTAINER = schema.CONTAINER  # the tag of an object with contents
MONEY = "money"  # the tag the purse and the narrator look for
SOME_MONEY = 10  # the narrator's "some" from here, "a few" below
FAT_ROLL = 100  # "a fat roll of" from here


def stackable(o: dict | None) -> bool:
    """Whether `o` is a stack (tagged stackable)."""
    return bool(o) and STACKABLE in o.get("tags", [])


def count_of(o: dict) -> int:
    """How many `o` is: its `count` for a stack, else 1."""
    return (o.get("count") or 1) if stackable(o) else 1


def bundle_of(o: dict) -> int:
    """How many of a stack weigh as one (its `bundle`, else 1)."""
    return (o.get("bundle") or 1) if stackable(o) else 1


def is_money(o: dict | None) -> bool:
    """Whether `o` is money (tagged money)."""
    return bool(o) and MONEY in o.get("tags", [])


def same_stack(a: dict, b: dict) -> bool:
    """Whether `a` and `b` are the same stack: both stackable and equal once `count` and `at` are set aside."""
    if not (stackable(a) and stackable(b)):
        return False
    skip = ("count", "at")
    return {k: v for k, v in a.items() if k not in skip} == {k: v for k, v in b.items() if k not in skip}


def with_count(o: dict, n: int) -> dict:
    """A copy of stack `o` holding `n` (a count of 1 written as none, as a record without one reads)."""
    out = {k: v for k, v in copy.deepcopy(o).items() if k != "count"}
    if n != 1:
        out["count"] = n
    return out


def split_stack(o: dict, n: int) -> tuple[dict, dict | None]:
    """Stack `o` split in two: `n` of it taken, and the rest (None when nothing is left). Neither shares `o`."""
    total = count_of(o)
    n = max(0, min(n, total))
    return with_count(o, n), (with_count(o, total - n) if total > n else None)


def add_to(items: list, o: dict) -> dict:
    """`o` added to `items` (a pack, a container's contents), merging into the same stack; the entry it ended in.

    The entry merged into is replaced by a new dict (a state's own entries are never changed in place).
    """
    for i, x in enumerate(items):
        if same_stack(x, o):
            items[i] = with_count(x, count_of(x) + count_of(o))
            return items[i]
    items.append(o)
    return o


def add_to_ground(ground: list, o: dict) -> dict:
    """`o` added to the ground, merging into the same stack on the same cell; the entry it ended in."""
    at = o.get("at")
    for i, x in enumerate(ground):
        if same_stack(x, o) and x.get("at") == at:
            ground[i] = with_count(x, count_of(x) + count_of(o))
            return ground[i]
    ground.append(o)
    return o


def merged(items: Iterable[dict]) -> list:
    """`items` with equal stacks merged into the first of them, in order."""
    out: list = []
    for o in items:
        add_to(out, o)
    return out


def fits_count(c: dict, o: dict, without: dict | None = None) -> int:
    """How much of `o` goes into `c`'s pack: all of it, the largest count of a stack that fits, or 0 when none does."""
    if BULKY in o.get("tags", []) or container(o):
        return 0
    room = capacity(c) - pack_load(c, without)
    if not stackable(o):
        return 1 if weight(o) <= room else 0
    bundles = room // unit_weight(o)
    return max(0, min(count_of(o), bundles * bundle_of(o)))


def container(o: dict | None) -> bool:
    """Whether `o` is a container (tagged container)."""
    return bool(o) and CONTAINER in o.get("tags", [])


def contents_of(o: dict) -> list:
    """A container's contents (its own list; [] for anything else)."""
    return o.get("contents") or []


def replace_on_ground(c: dict, old: dict, new: dict) -> None:
    """The ground entry `old` (by identity) replaced by `new`, where it lies in the pool."""
    ground = ground_of(c)
    for i, x in enumerate(ground):
        if x is old:
            ground[i] = new
            return


def money_words(n: int, cur: tuple[str, str] | None = None) -> str:
    """Money as the narrator says it, no digits.

    "a dollar", "a few dollars", "some dollars", "a fat roll of dollars" (`cur`: the currency, else the setting's).
    """
    one, many = cur or ST.currency()
    if n <= 1:
        return f"a {one}"
    if n < SOME_MONEY:
        return f"a few {many}"
    if n < FAT_ROLL:
        return f"some {many}"
    return f"a fat roll of {many}"


def money_carried(s: dict) -> int:
    """How much money a status carries, in the pack and in the hand."""
    held = [s["holding"]] if s.get("holding") else []
    return sum(count_of(o) for o in (*(s.get("pack") or ()), *held) if is_money(o))


def money_label(n: int, cur: tuple[str, str] | None = None) -> str:
    """Money as the screens show it: "37 dollars", "1 dollar"."""
    one, many = cur or ST.currency()
    return f"{n} {one if n == 1 else many}"


def capacity(c: dict) -> int:
    """How much `c`'s pack holds: 2 x STR + 2, from the STR with the worn gear (conditions don't change it)."""
    return 2 * c["stats"]["STR"] + 2


def pack_of(c: dict) -> list:
    """`c`'s pack: the objects carried but not held (the status's own list; a status without one carries nothing).

    A status gets `pack` from a sheet's starting pack or from the first thing put away: a fight where nobody carries
    anything keeps the statuses it had before packs (same seed, same state).
    """
    return st(c).get("pack") or []


def pack_load(c: dict, without: dict | None = None) -> int:
    """The weight of `c`'s pack and worn gear (the hand doesn't count), less the entry `without` (by identity)."""
    return sum(weight(o) for o in pack_of(c) if o is not without) + sum(weight(o) for o in worn_of(c))


# --------------------------------------------------------------------------- equipment: what is worn

EQUIPMENT = schema.EQUIPMENT  # the tag of an object with a `wear`


def worn_of(c: dict) -> list:
    """The equipment `c` wears (the status's own list; a status without one wears nothing), in the order put on."""
    return st(c).get("worn") or []


def base_stats(c: dict) -> dict:
    """`c`'s stats as the sheet has them, without the worn gear (the editor, the rating's sheet figures)."""
    return c.sheet["stats"] if isinstance(c, Fighter) else c["stats"]


def wear_of(o: dict | None) -> dict:
    """An object's `wear` record ({} for anything that isn't equipment)."""
    return (o or {}).get("wear") or {}


def slot_problem(c: dict, o: dict) -> str | None:
    """Why `c` can't put on `o`: not equipment ("a brick isn't worn"), its slot full ("take off the gas mask first")."""
    w = wear_of(o)
    if EQUIPMENT not in o.get("tags", []) or not w:
        return f"a {o['name']} isn't worn"
    on = [x for x in worn_of(c) if wear_of(x).get("slot") == w["slot"]]
    if len(on) >= SLOT_PIECES.get(w["slot"], 1):
        return f"take off the {on[0]['name']} first"
    return None


def worn_label(c: dict) -> str | None:
    """What `c` wears on the screens: "wearing: motorcycle helmet, leather jacket" (None when nothing)."""
    worn = worn_of(c)
    return f"wearing: {', '.join(o['name'] for o in worn)}" if worn else None


class Defense(NamedTuple):
    """Where an immunity or a resistance comes from: a worn piece's name, or None (the sheet, a condition)."""

    item: str | None = None


def immune_to(c: dict, name: str) -> Defense | None:
    """`c`'s immunity to `name`, a damage type or a condition (by name, or through the damage type it deals), or None.

    Their worn pieces first, then their sheet.
    """
    names = (name, DOT_DAMAGE[name]) if name in DOT_DAMAGE else (name,)
    for o in worn_of(c):
        if any(n in (wear_of(o).get("immune") or ()) for n in names):
            return Defense(o["name"])
    own = c.get("immune")
    return Defense() if own and any(n in own for n in names) else None


def resistant_to(c: dict, kind: str) -> Defense | None:
    """`c`'s resistance to the damage type `kind`, or None: their worn pieces, their sheet, a `resist_` condition."""
    for o in worn_of(c):
        if kind in (wear_of(o).get("resistant") or ()):
            return Defense(o["name"])
    own = c.get("resistant")
    return Defense() if (own and kind in own) or f"{RESIST_PREFIX}{kind}" in st(c)["conditions"] else None


def hit_kind(a: dict, held: dict | None) -> str:
    """The damage type of `a`'s hit when nothing names one: piercing, slashing or blunt.

    Piercing with a ranged held object, slashing with a sharp or bleeding one (or when the action gives bleeding on
    the hit), else blunt.
    """
    if held and Q.held_damage(a):
        tags = held.get("tags", [])
        if "ranged" in tags:
            return "piercing"
        if "sharp" in tags or held.get("bleeds"):
            return "slashing"
    if any(c == "bleeding" for slot in Q.HIT_LISTS for c, _ in Q.applying(Q.conditions(a, slot))):
        return "slashing"
    return "blunt"


def softened(parts: list[tuple[str, int]], soft: int) -> list[tuple[str, int]]:
    """`parts` once soft ground has taken `soft` off the physical ones, in order; a part brought to 0 is gone."""
    out = []
    for kind, n in parts:
        left = n
        if kind in PHYSICAL_DAMAGE:
            left = max(0, n - soft)
            soft -= n - left
        if left:
            out.append((kind, left))
    return out


def defended(t: dict, parts: list[tuple[str, int]]) -> tuple[list[tuple[str, int]], list[EV.DamageResisted]]:
    """`parts` as they come through `t`'s defenses, one per type, and a report per type that lost something.

    Parts of one type are summed, then an immunity makes it 0 and a resistance halves it once (rounded down, at least
    1); a type brought to 0 is left out.
    """
    by_type: dict[str, int] = {}
    for kind, n in parts:
        by_type[kind] = by_type.get(kind, 0) + n
    dealt, stopped = [], []
    for kind, n in by_type.items():
        src = immune_to(t, kind)
        immune = src is not None
        left = 0 if immune else n
        if not immune and (src := resistant_to(t, kind)) is not None:
            left = max(1, n // 2)
        if left < n:
            stopped.append(
                EV.DamageResisted(who=fid(t), damage_type=kind, prevented=n - left, immune=immune, item=src.item)
            )
        if left:
            dealt.append((kind, left))
    return dealt, stopped


def source_parts(c: dict, src: dict, roll: str, dice: D.Dice) -> list[tuple[str, int]]:
    """The parts of a hold's or a cell effect's damage on `c`: its dice, then its extras, all under the roll `roll`."""
    parts = [(src.get("damage_type") or "blunt", dice.roll(roll, c, src["damage"]))]
    return parts + [(x["type"], dice.roll(roll, c, x["dice"])) for x in src.get("damage_also") or ()]


def worn_parts(  # noqa: PLR0917  the roll builders pass the sides as they pass them to every other term
    c: dict, which: str, a: dict, actor: dict, target: dict | None, grid: dict | None
) -> list[list]:
    """`[piece, n]` for each worn piece of `c` whose `mods[which]` has `a`'s category, `all`, or `shot` for a shot.

    `which` is "attack" (the actor's gear) or "defense" (the target's); the shot is _shot() of `a` by `actor` on
    `target` as they stand.
    """
    worn = worn_of(c)
    if not worn:
        return []
    out = []
    shot: bool | None = None
    for o in worn:
        terms = (wear_of(o).get("mods") or {}).get(which) or {}
        if not terms:
            continue
        n = terms.get(a["category"], 0) + terms.get("all", 0)
        if "shot" in terms:
            if shot is None:
                shot = _shot(a, actor, target, grid)
            n += terms["shot"] if shot else 0
        if n:
            out.append([o["name"], n])
    return out


def _gear_stop(c: dict, cond: str, ev: Events, dice: D.Dice | None) -> bool:
    """Whether `c`'s worn gear keeps `cond` off.

    A resist check met (`Checked`, the roll gear_check, then `Resisted`); an immunity was seen before (apply()).
    Without `dice` a resistance isn't rolled.
    """
    if dice is None:
        return False
    for o in worn_of(c):
        for r in wear_of(o).get("resist") or ():
            if r["cond"] != cond:
                continue
            chk = r["check"]
            ck = Roll().die(dice.roll("gear_check", c)).stat(c, chk["stat"]).extend(wet_term(c, chk["stat"]))
            ok = ck.total >= chk["dc"]
            ev.emit(EV.Checked(who=fid(c), check="gear_check", roll=EV.RollTotal.of(ck), needed=chk["dc"], passed=ok))
            if ok:
                ev.emit(EV.Resisted(who=fid(c), condition=cond, item=o["name"], check="gear_check"))
                return True
    return False


def gear_through(c: dict | None, cond: str) -> float:
    """The chance a condition given to `c` gets past their worn gear (0 for an immune piece, a resist's fail chance)."""
    if c is None:
        return 1.0
    p = 1.0
    for o in worn_of(c):
        w = wear_of(o)
        if cond in (w.get("immune") or ()):
            return 0.0
        for r in w.get("resist") or ():
            if r["cond"] == cond:
                chk = r["check"]
                wet = sum(v for _, v in wet_term(c, chk["stat"]))
                p *= min(1.0, max(0.0, (chk["dc"] - stat(c, chk["stat"]) - wet - 1) / GEAR_DIE))
    return p


GEAR_DIE = 10  # the gear_check die


def pack_problem(c: dict, o: dict, without: dict | None = None) -> str | None:
    """Why `o` can't go into `c`'s pack ("chair is too bulky to stow", "no room for ...: pack 7/10"), or None.

    `without`: a pack entry counted as gone (a draw takes it out in the same step).
    """
    if container(o):
        return f"the {o['name']} stays where it is"
    if BULKY in o.get("tags", []):
        return f"{o['name']} is too bulky to stow"
    load, cap = pack_load(c, without), capacity(c)
    if load + weight(o) > cap:
        return f"no room for {o['name']} ({weight(o)}): pack {load}/{cap}"
    return None


def pack_slot(c: dict, o: dict | None) -> int | None:
    """The index of `o` in `c`'s pack: the entry itself, else the first equal one (a copy of the fighter's), or None."""
    if o is None:
        return None
    pack = pack_of(c)
    same = next((i for i, x in enumerate(pack) if x is o), None)
    return same if same is not None else next((i for i, x in enumerate(pack) if x == o), None)


def pack_label(c: dict) -> str | None:
    """The pack on the screens: "pack: bandage ×2, kitchen knife · 3/10" (None when it is empty)."""
    pack = pack_of(c)
    if not pack:
        return None
    return f"pack: {', '.join(held_label(o) for o in pack)} · {pack_load(c)}/{capacity(c)}"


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
    """The pool every character can use (every file under <setting>/common/actions/)."""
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
    scene they were in): playing on them touches nothing of the original. Without it they share the ground and the
    traps of that scene, for judging a command from another cell (why_not_scene()) where nothing is written but their
    own statuses and grapples (a copy of those in either case).
    """
    chars = list(chars)
    scenes: dict[int, Scene] = {}
    out = []
    for c in chars:
        old = c.scene
        new = scenes.get(id(old))
        if new is None:
            new = scenes[id(old)] = Scene(
                ground=copy_ground(old.ground) if private else old.ground,
                traps={"spent": set(old.traps["spent"]), "revealed": set(old.traps["revealed"])}
                if private
                else old.traps,
            )
            new.grapples = copy_grapples(old.grapples)  # the copies' relations are theirs in both cases
            new.hide_unrevealed, new.sides, new.env = old.hide_unrevealed, dict(old.sides), set(old.env)
            new.grid, new.library, new.state = old.grid, old.library, old.state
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
    """`c` has the condition (down or unconscious count as prone; `pinned` is the pin relation on them)."""
    if cond == "pinned":
        return pin_on(c) is not None
    conds = st(c)["conditions"]
    return cond in conds or (cond == "prone" and ("down" in conds or "unconscious" in conds))


def dead_status(s: dict) -> bool:
    """A status with HP below -(max_hp/2): dead."""
    return s["hp"] < -s["max_hp"] / 2


def dead(c: dict) -> bool:
    """Dead = HP below -(max_hp/2). Dead characters can't act, be targeted or be healed."""
    return dead_status(st(c))


def can_act_status(s: dict) -> bool:
    """A status with HP above 0 that is not unconscious: it can act."""
    return s["hp"] > 0 and "unconscious" not in s["conditions"]


def can_act(c: dict) -> bool:
    """Alive, above 0 HP and awake. Everyone else skips their turn (upkeep only)."""
    return can_act_status(st(c))


def knock_down(c: dict, ev: Events) -> None:
    """`c` goes down: out of any hold, one knockdown more, down and wounded, dropping what they hold."""
    s = st(c)
    s["conditions"].pop("unconscious", None)  # down supersedes being out cold
    end_hold(c)
    s["knockdowns"] = s.get("knockdowns", 0) + 1
    s["conditions"]["down"] = None
    s["conditions"]["wounded"] = None
    if s.get("holding"):
        ev.emit(EV.Dropped(who=fid(c), item=s["holding"]["name"]))
        drop_held(c)
    ev.emit(EV.Down(who=fid(c)))


def settle(c: dict, ev: Events, *, was_down: bool, was_dead: bool) -> None:
    """Call after HP dropped: knock down on crossing 0, mark dead on crossing -(max_hp/2)."""
    if dead(c):
        st(c)["conditions"]["down"] = None
        st(c)["conditions"].pop("unconscious", None)
        end_hold(c)
        if not was_dead:
            ev.emit(EV.Died(who=fid(c)))
            if st(c).get("holding"):
                ev.emit(EV.Dropped(who=fid(c), item=st(c)["holding"]["name"]))
                drop_held(c)
            drop_pack(c, ev)
    elif st(c)["hp"] <= 0 and not was_down:
        knock_down(c, ev)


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

    def set_die(self, value: int) -> Roll:
        """The die came up `value` (the roll was built with a die of 0 to learn its modifiers first)."""
        self.total += value - self.parts[0][1]
        self.parts[0][1] = value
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


def mod_parts(c: dict, which: str, *, stamina: int | None = None, skip: Collection[str] = ()) -> list[list]:
    """mods()'s terms by name, for `which` "attack" or "defense".

    mods()'s terms by name, for `which` "attack" or "defense": each condition with its own modifier (in the
    sheet's order; `cornered` left out of defense, as in mods()), `knocked down xN`, `out of stamina` for 0 stamina
    (not `winded`: that is the condition, which can come with it).
    Terms of 0 are left out; the values sum to mods()'s. `stamina` and `skip` ask what the terms will be at the roll
    of a turn not yet taken (opposed()): the stamina after the turn's start and the cost, without the stances
    the start drops.
    """
    i = 0 if which == "attack" else 1
    parts = [
        [x, CONDITIONS[x][i]]
        for x in st(c)["conditions"]
        if CONDITIONS[x][i] and not (i == 1 and x == "cornered") and x not in skip
    ]
    if CONDITIONS["pinned"][i] and pin_on(c) is not None:  # derived: never in the stored conditions
        parts.append(["pinned", CONDITIONS["pinned"][i]])
    if k := st(c).get("knockdowns", 0):
        parts.append([f"knocked down x{k}", -k])
    if (st(c)["stamina"] if stamina is None else stamina) <= 0:
        parts.append(["out of stamina", -2])
    return parts


def mods(c: dict) -> tuple[int, int]:
    """The modifiers of `c`'s conditions, knockdowns and stamina: (attack, defense)."""
    conds = st(c)["conditions"]
    k = st(c).get("knockdowns", 0)  # each knockdown is a permanent -1 to attack and defense
    atk = sum(CONDITIONS[x][0] for x in conds) - k
    dfn = sum(CONDITIONS[x][1] for x in conds if x != "cornered") - k
    if pin_on(c) is not None:
        atk, dfn = atk + CONDITIONS["pinned"][0], dfn + CONDITIONS["pinned"][1]
    if st(c)["stamina"] <= 0:
        atk, dfn = atk - 2, dfn - 2
    return atk, dfn


# --------------------------------------------------------------------------- grapples: clinch, pin, hold

GRAPPLE_KINDS = ("clinch", "pin", "hold")
PAIR = 2  # the two ends of a relation
LEGACY_GRAPPLE_KEYS = ("range", "pinned_by", "submission_by", "submission_progress", "submission_hold", "let_go")


def drop_grapple_keys(s: dict) -> dict:
    """A status without the keys grapples used to live in (LEGACY_GRAPPLE_KEYS) and a stored `pinned` condition."""
    for key in LEGACY_GRAPPLE_KEYS:
        s.pop(key, None)
    s.get("conditions", {}).pop("pinned", None)
    return s


def _status_in(scene: Scene, i: str) -> dict | None:
    """The status of fighter `i` in the fight `scene` plays on: the scene's own, else its origin state's."""
    f = scene.by_id.get(i)
    if f is not None:
        return st(f)
    state = scene.state
    return state.fighters.get(i) if state is not None and i in state.present else None


def scene_statuses(c: dict) -> dict[str, dict]:
    """The status of everyone in the fight `c` is in (the scene's fighters, and those of its origin state besides)."""
    sc = c.scene
    out = {i: s for i, s in sc.state.fighters.items() if i in sc.state.present} if sc.state is not None else {}
    out.update({i: st(f) for i, f in sc.by_id.items()})
    return out


def scene_name(scene: Scene, i: str) -> str:
    """The name of fighter `i` in the fight `scene` plays on (the id when nothing knows a sheet for it)."""
    f = scene.by_id.get(i)
    if f is not None:
        return f["name"]
    sheets = scene.state.defs.sheets if scene.state is not None else {}
    return sheets[i]["name"] if i in sheets else i


def _clinch_in(grapples: Iterable[dict], ia: str, ib: str) -> dict | None:
    """The clinch relation joining fighters `ia` and `ib` in `grapples`, or None."""
    for g in grapples:
        if g["kind"] == "clinch" and (
            (g["holder"] == ia and g["held"] == ib) or (g["holder"] == ib and g["held"] == ia)
        ):
            return g
    return None


def pin_on(c: dict) -> dict | None:
    """The pin relation holding `c` down, or None."""
    i = fid(c)
    for g in c.scene.grapples:
        if g["kind"] == "pin" and g["held"] == i:
            return g
    return None


def pinned_by(c: dict) -> str | None:
    """The id of whoever pins `c` down, or None."""
    g = pin_on(c)
    return g["holder"] if g else None


def hold_on(c: dict) -> dict | None:
    """The submission hold relation on `c` (its `progress` and `lock`), or None."""
    i = fid(c)
    for g in c.scene.grapples:
        if g["kind"] == "hold" and g["held"] == i:
            return g
    return None


def hold_lock(c: dict) -> dict | None:
    """The lock of the submission hold on `c` ({action, name, escape_penalty, hold}), None until it closes."""
    g = hold_on(c)
    return g["lock"] if g else None


def hold_progress(c: dict, by: dict | None = None) -> int:
    """The progress of the submission hold on `c` (0 for none; with `by`, only if they are the holder)."""
    g = hold_on(c)
    return g["progress"] if g and (by is None or g["holder"] == fid(by)) else 0


def clinch_between(a: dict, b: dict) -> dict | None:
    """The clinch relation joining `a` and `b`, or None."""
    return _clinch_in(a.scene.grapples, fid(a), fid(b))


def clinch_partners(c: dict) -> list[str]:
    """The ids of everyone `c` is in a clinch with, in the order the relations were made."""
    i = fid(c)
    return [
        g["held"] if g["holder"] == i else g["holder"]
        for g in c.scene.grapples
        if g["kind"] == "clinch" and i in (g["holder"], g["held"])
    ]


def clinched(c: dict) -> bool:
    """`c` is in a clinch with someone."""
    return bool(clinch_partners(c))


def band_between(a: dict, b: dict, grid: dict | None = None) -> str:
    """The range band between `a` and `b`, from their cells and the clinch relations: clinch, striking or apart.

    Apart when either has no cell (unplaced, fled), is dead, or is not next to the other (reach_dist() on `grid`,
    else the map the scene is played on: the two ends of a stair are 1 apart); otherwise clinch when a clinch
    relation joins them, else striking. Nothing stores it.
    """
    pa, pb = cells_of(a), cells_of(b)
    if not pa or not pb or fid(a) == fid(b) or dead(a) or dead(b):
        return "apart"
    sc = a.scene
    if foot_dist(pa, pb, grid if grid is not None else sc.grid or shown_map()) != 1:
        return "apart"
    return "clinch" if _clinch_in(sc.grapples, fid(a), fid(b)) else "striking"


def state_band(state: FightState, a: str, b: str) -> str:
    """band_between() for fighters `a` and `b` (ids) of a state."""
    view = state.view([a, b])
    return band_between(view.by_id[a], view.by_id[b])


def reach_of(c: dict, grid: dict | None = None) -> dict[str, str]:
    """Everyone within reach of `c` in the fight (alive, on a cell next to theirs): {id: "striking" | "clinch"}."""
    p = cells_of(c)
    if not p or dead(c):
        return {}
    sc, me = c.scene, fid(c)
    grid = grid if grid is not None else sc.grid or shown_map()
    near = {}
    for i, s in scene_statuses(c).items():
        q = s.get("position")
        if i != me and q and not dead_status(s) and foot_dist(p, cells_in(sc, i, s), grid) == 1:
            near[i] = "clinch" if _clinch_in(sc.grapples, me, i) else "striking"
    return near


def held_by(h: dict, others: Sequence[dict]) -> list:
    """The characters of `others` that h is holding down: pinned by h, or caught in a submission h has locked."""
    i = fid(h)
    held = {
        g["held"]
        for g in h.scene.grapples
        if g["holder"] == i and (g["kind"] == "pin" or (g["kind"] == "hold" and g["lock"]))
    }
    return [o for o in others if fid(o) != i and fid(o) in held]


def clinchers(c: dict, others: Sequence[dict]) -> list:
    """Everyone in `others` clinched with `c` who can still act.

    Everyone in `others` clinched with `c` who can still act (down or unconscious holders don't keep anyone
    down; the dead have let go already).
    """
    mine = set(clinch_partners(c))
    return [o for o in others if o is not c and fid(o) in mine and not dead(o) and can_act(o)]


def _add_grapple(c: dict, g: dict) -> dict:
    c.scene.grapples.append(g)
    return g


def unable(*chars: dict) -> list[str]:
    """The ids of those of `chars` who can't act (down, unconscious, dead): a clinch made now records them."""
    return [fid(x) for x in chars if not can_act(x)]


def make_clinch(holder: dict, held: dict, *, while_out: Iterable[str] = ()) -> dict:
    """The clinch between two fighters standing next to each other (the one there already when they have one)."""
    if (g := clinch_between(holder, held)) is not None:
        return g
    return _add_grapple(
        holder, {"kind": "clinch", "holder": fid(holder), "held": fid(held), "while_out": sorted(while_out)}
    )


def clinch_problem(a: dict, b: dict, grid: dict | None = None) -> str | None:
    """Why `a` and `b` can't be in a clinch (dead, not both placed, not next to each other), or None."""
    for x in (a, b):
        if dead(x):
            return f"{x['name']} is dead"
    pa, pb = cells_of(a), cells_of(b)
    if not pa or not pb:
        return "both need a cell to be in a clinch"
    if foot_dist(pa, pb, grid if grid is not None else a.scene.grid or shown_map()) != 1:
        return "a clinch needs fighters on adjacent cells"
    return None


def grapple_scene(kind: str, holder: dict, held: dict, **fields: object) -> dict:
    """Add a grapple relation (setup, tests): the checks, then the relation (ValueError with the reason).

    A `clinch` needs both fighters placed on adjacent cells and alive (`while_out`: the ids of the pair who can't
    act); a `pin` or a `hold` (`progress`, `lock`) needs the clinch between them already. A pin replaces the one on
    `held`, a hold the one on `held`. Returns the relation.
    """
    if kind not in GRAPPLE_KINDS:
        msg = f"unknown grapple {kind!r} (known: {', '.join(GRAPPLE_KINDS)})"
        raise ValueError(msg)
    if why := clinch_problem(holder, held):
        raise ValueError(why)
    if kind == "clinch":
        return make_clinch(holder, held, while_out=fields.get("while_out") or ())
    if clinch_between(holder, held) is None:
        msg = f"a {kind} needs a clinch between {holder['name']} and {held['name']}"
        raise ValueError(msg)
    if kind == "pin":
        end_pin(held)
        return _add_grapple(holder, {"kind": "pin", "holder": fid(holder), "held": fid(held)})
    end_hold(held)
    return _add_grapple(
        holder,
        {
            "kind": "hold",
            "holder": fid(holder),
            "held": fid(held),
            "progress": fields.get("progress", 1),
            "lock": fields.get("lock"),
        },
    )


def add_pin(holder: dict, held: dict) -> bool:
    """A hit pinned `held`: the pin, and the clinch it lives in when they are next to each other and not in one yet.

    False when the two can't be in a clinch (nothing is pinned).
    """
    if clinch_problem(holder, held) is not None:
        return False
    make_clinch(holder, held, while_out=unable(holder, held))
    grapple_scene("pin", holder, held)
    return True


def _drop(c: dict, keep: Callable[[dict], bool]) -> None:
    """Keep only the relations of `c`'s scene for which `keep(relation)` holds."""
    gl = c.scene.grapples
    if gl:
        gl[:] = [g for g in gl if keep(g)]


def end_grapples(a: dict, b: dict) -> None:
    """Every relation between `a` and `b` ends: the clinch, a pin either way, a hold either way."""
    ia, ib = fid(a), fid(b)
    _drop(a, lambda g: {g["holder"], g["held"]} != {ia, ib})


def end_all_grapples(c: dict) -> None:
    """Every relation `c` is in ends (they left the fight, or fell)."""
    i = fid(c)
    _drop(c, lambda g: i not in (g["holder"], g["held"]))


def end_pin(c: dict) -> None:
    """The pin on `c` ends."""
    i = fid(c)
    _drop(c, lambda g: not (g["kind"] == "pin" and g["held"] == i))


def end_hold(c: dict) -> None:
    """The submission hold on `c` ends: no progress, no hold effects at the end of their turns."""
    i = fid(c)
    _drop(c, lambda g: not (g["kind"] == "hold" and g["held"] == i))


def release_pin(c: dict) -> None:
    """`c` is free of the pin (and of any hold on them)."""
    end_pin(c)
    end_hold(c)


def clear_while_out(c: dict) -> None:
    """`c` can act again: they are in no clinch's `while_out` any more (going down again ends their clinches)."""
    i = fid(c)
    for g in c.scene.grapples:
        if g["kind"] == "clinch" and i in g["while_out"]:
            g["while_out"] = [x for x in g["while_out"] if x != i]


def _clinch_holds(scene: Scene, g: dict, grid: dict | None) -> bool:
    """A clinch relation can stand: both fighters alive, placed and next to each other.

    A scene made by hand (no state behind it) does not judge a fighter it does not hold.
    """
    ends = [(i, _status_in(scene, i)) for i in (g["holder"], g["held"])]
    if scene.state is None:
        ends = [(i, s) for i, s in ends if s is not None]
    elif any(s is None for _, s in ends):
        return False
    cells = []
    for i, s in ends:
        if dead_status(s) or not s.get("position"):
            return False
        cells.append(cells_in(scene, i, s))
    return len(cells) < PAIR or foot_dist(cells[0], cells[1], grid) == 1


def prune_grapples(scene: Scene, grid: dict | None = None) -> None:
    """Drop the relations that can't hold any more; run after every change of position and by cleanup().

    A clinch ends when its pair is not both alive, placed and next to each other (`grid`, else the scene's map); a
    pin or a hold ends with the clinch between its pair.
    """
    gl = scene.grapples
    if not gl:
        return
    grid = grid if grid is not None else scene.grid or shown_map()
    kept = [g for g in gl if g["kind"] != "clinch" or _clinch_holds(scene, g, grid)]
    pairs = {frozenset((g["holder"], g["held"])) for g in kept if g["kind"] == "clinch"}
    kept = [g for g in kept if g["kind"] == "clinch" or frozenset((g["holder"], g["held"])) in pairs]
    if len(kept) != len(gl):
        gl[:] = kept


def migrate_grapples(fighters: dict[str, dict], grid: dict | None = None) -> list[dict]:
    """The grapple relations an older record's statuses stand for; the old keys leave the statuses.

    `fighters` maps an id to its status (cells as the engine has them): a clinch for each pair either status records
    as clinch, when both are alive, placed and next to each other on `grid`; a pin for each `pinned_by` and a hold for
    each `submission_by` with progress inside such a clinch (its lock from `submission_hold`); the fighters whose
    `let_go` was true in the `while_out` of their clinches. The keys of LEGACY_GRAPPLE_KEYS and a stored `pinned`
    condition are dropped from every status.
    """
    grid = grid if grid is not None else shown_map()
    clinches: dict[frozenset, dict] = {}
    for i, s in fighters.items():
        for o, r in (s.get("range") or {}).items():
            pair = frozenset((i, o))
            if r != "clinch" or o not in fighters or pair in clinches:
                continue
            a, b = s, fighters[o]
            if any(dead_status(x) or not x.get("position") for x in (a, b)):
                continue
            if reach_dist(tuple(a["position"]), tuple(b["position"]), grid) == 1:
                clinches[pair] = {
                    "kind": "clinch",
                    "holder": i,
                    "held": o,
                    "while_out": [x for x in (i, o) if fighters[x].get("let_go")],
                }
    grapples = list(clinches.values())
    for i, s in fighters.items():
        if (by := s.get("pinned_by")) and frozenset((i, by)) in clinches:
            grapples.append({"kind": "pin", "holder": by, "held": i})
        lock = s.get("submission_hold") or None
        by = s.get("submission_by") or (lock or {}).get("by")
        if by and s.get("submission_progress", 0) >= 1 and frozenset((i, by)) in clinches:
            grapples.append(
                {
                    "kind": "hold",
                    "holder": by,
                    "held": i,
                    "progress": s["submission_progress"],
                    "lock": {k: lock[k] for k in ("action", "name", "escape_penalty", "hold") if k in lock}
                    if lock
                    else None,
                }
            )
    for s in fighters.values():
        drop_grapple_keys(s)
    return grapples


def set_range_scene(a: dict, b: dict, r: str, others: Sequence[dict] = (), grid: dict | None = None) -> None:
    """Setup helper: make the distance between a and b `r`, placing them on the map to match.

    Setup helper (tests, the CLI's `range`, balance scenarios, the fight screen's range key): make the distance
    between a and b `r`, placing them on the map to match, and add the clinch relation between them (clinch) or end
    every relation between them (striking, apart). Two unplaced fighters: the first goes to the free cell two left of
    the centre of the middle row, the second east of them (distance 1, or APART_SETUP for apart). One placed: the
    other goes to the nearest free cell at that distance. Both placed: clinch <-> striking is only the relation; a
    distance change moves the second one. Every other placed fighter of the scene (and `others`) is avoided. The
    engine itself only moves fighters through move_to() and push().
    """
    for x in (a, b):
        if dead(x):
            msg = f"{x['name']} is dead"
            raise ValueError(msg)
    grid = grid or a.scene.grid or default_grid()
    anchor, mover = (b, a) if position(a) is None and position(b) is not None else (a, b)
    known = known_cells(anchor, mover, others)
    if position(anchor) is None:
        taken = {x for cells in known.values() for x in cells}
        st(anchor)["position"] = list(start_cell(grid, taken, n=foot(anchor)))
    pa, pm = cells_of(anchor), cells_of(mover)
    d = foot_dist(pa, pm, stairs=False) if pm else None
    ok = d is not None and d > 0 and (d >= APART if r == "apart" else d == 1)
    if not ok:
        st(mover)["position"] = list(setup_cell(mover, pa, r, position(mover), grid, known=known))
    prune_grapples(a.scene, grid)  # the move may have taken the mover out of other clinches
    if r == "clinch":
        make_clinch(a, b, while_out=unable(a, b))
    else:
        end_grapples(a, b)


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
    `light_color` (only when given) what it lights (display only: the map drawing's tile_of(), light_map()); `cover`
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
        **{k: e[k] for k in ("light", "light_color", "under") if e.get(k)},  # under: a wet tile's floor (display)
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
    index = _cell_index(cells)
    ceiling = ceiling_lights(data)
    if ceiling:  # a ceiling light lights as an entry's `light` on its cell does; both on one cell: the larger, once
        lights = dict(index["light_cells"])
        for cell, n, _colour, _kind in ceiling:
            lights[cell] = max(n, lights.get(cell, 0))
        index["light_cells"] = lights
    return {
        "name": data["name"],
        "description": data.get("description"),  # the place, for the prose narrator only (llm-narration)
        "w": len(data["rows"][0]),
        "h": h,
        "cells": cells,
        "tags": list(data.get("tags", [])),
        "path": None if path is None else str(path),
        "floor": legend["."]["name"],  # the floor's name: every other cell is a feature (features())
        "legend_names": _legend_names(legend),
        "floor_kind": kinds["."],  # what an unrevealed hidden cell looks like (shown_entry())
        "dark": bool(data.get("dark", False)),  # only the legend's lights light it (lit_cells(), in_the_dark())
        "fog": data.get("fog"),  # drawn over the map, display only: no rule reads it (map-effects)
        "risk": data.get("risk"),  # an overworld map's layers (rest.py reads them; a fight never does)
        "areas": data.get("areas"),
        "encounters": data.get("encounters") or [],
        "ceiling_lights": ceiling,  # the picture's (light_map(), light_field()); the rules read `light_cells` only
        **index,
        **_level_index(data, cells, index),
    }


CEILING_KINDS = {"fire": "fire", "lamp": "steady"}  # a ceiling light's kind -> how the browser flickers it


def ceiling_lights(data: dict) -> list:
    """The ceiling lights of a map record (ceiling-lights): [(engine cell, N, colour or None, kind)], row by row.

    The ground's `ceiling.rows` and each level's `ceiling` (on its band of the stacked grid), each glyph a preset of
    the map's `ceiling.legend`; `kind` is `fire`, `blink` (a blinking lamp) or `steady` (any other lamp).
    """
    ceiling = data.get("ceiling")
    if not isinstance(ceiling, dict):
        return []
    legend, h = ceiling.get("legend") or {}, len(data["rows"])
    stack = [ceiling.get("rows"), *(lv.get("ceiling") for lv in data.get("levels") or [])]
    out = []
    for z, rows in enumerate(stack):  # lenient: the editor draws maps being edited (a broken preset lights nothing)
        for y, row in enumerate(rows if isinstance(rows, list) else []):
            for x, g in enumerate(row if isinstance(row, str) else ""):
                p = legend.get(g) if isinstance(legend, dict) else None
                if not isinstance(p, dict) or not isinstance(p.get("light"), int) or p["light"] < 1:
                    continue
                kind = "blink" if p.get("blink") else CEILING_KINDS.get(p.get("kind"), "steady")
                out.append(((x, y + z * (h + 1)), p["light"], p.get("color"), kind))
    return out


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
        "cover_groups": cover_groups(cells),  # light.visibility(): an object doesn't shade itself
        "slide_cells": frozenset(c for c, e in cells.items() if e["slide"]),  # push_way()
        "soft_cells": {c: e["soft"] for c, e in cells.items() if e["soft"]},  # soft_at()
        "light_cells": {c: e["light"] for c, e in cells.items() if e.get("light")},  # lit_cells()
    }


def cover_groups(cells: dict) -> dict[tuple[int, int], int]:
    """{cover cell: its object's number (1, 2, ...)}: side by side cover cells of one entry (a row of freezers) are one.

    An object is a run of cover cells joined edge to edge with the same name and cover; numbered in the order of
    their first cell (row by row), so the numbers are the same every time the map is read.
    """
    out: dict[tuple[int, int], int] = {}
    n = 0
    for start in sorted((c for c, e in cells.items() if e["cover"]), key=lambda c: (c[1], c[0])):
        if start in out:
            continue
        n += 1
        kind = (cells[start]["name"], cells[start]["cover"])
        todo = [start]
        out[start] = n
        while todo:
            x, y = todo.pop()
            for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                e = cells.get(c)
                if e is not None and e["cover"] and c not in out and (e["name"], e["cover"]) == kind:
                    out[c] = n
                    todo.append(c)
    return out


def _effect_index(cells: dict) -> dict:
    """_cell_index()'s hidden cells, traps, costs, effects, sight and blocking."""
    return {
        "hidden_cells": (hidden := frozenset(c for c, e in cells.items() if e["hidden"])),
        "traps": bool(hidden) or any(x.get("once") for e in cells.values() for x in e["effects"]),
        "terrain": any(e["cost"] != 1 or e["cross"] for e in cells.values()),
        "hazards": any(e["effects"] for e in cells.values()),
        "enter_cells": frozenset(c for c, e in cells.items() if any(x["when"] == "enter" for x in e["effects"])),
        "shoved_cells": frozenset(c for c, e in cells.items() if any(x["when"] == "shoved" for x in e["effects"])),
        "push_cells": frozenset(c for c, e in cells.items() if any(x.get("push") for x in e["effects"])),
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


def forget_default_map() -> None:
    """Forget which file the default map is (another setting is active, a map was renamed)."""
    _DEFAULT_MAP.clear()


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
CAMPAIGNS_PATH = paths.CAMPAIGNS  # campaign files (schema.Campaign, campaign.py)
WORLDS_PATH = paths.WORLDS  # world files (schema.World, world.py)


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
    if found is not None and isinstance(search, ST.Layers) and ST.origin(found, search) is not None:
        # a file of the setting's layers: the merged view's of that stem (an override wins, a hidden one is gone)
        hits = [p for p in FN.files_named(found.name, search) if exists(p)]
        found = hits[0].resolve() if len(hits) == 1 else None
    if found is None and search is not None and FN.is_uuid_name(raw):
        hits = [p for p in FN.files_named(raw.name, search) if exists(p)]
        found = hits[0].resolve() if len(hits) == 1 else None
    return found


def scenario_map_bases() -> tuple:
    """The folders a scenario's `map` is looked up in (never the scenario's own: a scenario isn't a map).

    The maps folders of the active chain, then its setting folders (own first), the data root and the project.
    """
    maps = ST.layers_of(MAPS_PATH).folders
    return tuple(dict.fromkeys((*maps, *ST.chain_folders(), paths.DATA, paths.ROOT)))  # "maps/x.json", "alley.json"


def scenario_sheet_bases() -> tuple:
    """The folders a scenario's sheets are looked up in after its own: the active chain's setting folders, own first."""
    return tuple(dict.fromkeys((*ST.chain_folders(), paths.DATA, paths.ROOT)))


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
    balance.lint_scenario() says so), and every `count` expanded (expand_counts()). A missing file, bad JSON, a schema
    error or a map that isn't found is a SystemExit naming the file. It loads no sheet and spawns nothing.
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
    data = expand_counts(data)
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


def _expanded(entries: list[dict]) -> list[dict]:
    """expand_counts() of one list: each entry `count` times, without the key, in its place in the list."""
    out = []
    for e in entries:
        plain = {k: v for k, v in e.items() if k != "count"}
        out += [copy.deepcopy(plain) for _ in range(e.get("count") or 1)]
    return out


def expand_counts(data: dict) -> dict:
    """A deep copy of scenario record `data` (valid: schema.Scenario) with one plain entry per fighter a `count` means.

    The presets and each wave's fighters: downstream of the loader nobody reads a `count` (names come from the usual
    numbering, a saved fight keeps plain waves, the presets still zip with the fighters). The editor keeps the raw
    record, so a file round-trips with its `count`.
    """
    out = copy.deepcopy(data)
    if out.get("fighters"):
        out["fighters"] = _expanded(out["fighters"])
    for w in out.get("waves") or []:
        if w.get("fighters"):
            w["fighters"] = _expanded(w["fighters"])
    return out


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
    folder = repr(MAPS_PATH)  # layers: every folder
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


def size(c: dict | None) -> str:
    """The size of `c` (its sheet's `size`, default medium): one of SIZES."""
    got = c.get("size") if c is not None else None
    return got if got in FOOTPRINT else "medium"


def size_rank(c: dict | None) -> int:
    """The place of size() on the scale: 0 for small, 1 for medium, ..."""
    return SIZES.index(size(c))


def foot(c: dict | None) -> int:
    """The side of the square of cells `c` takes (FOOTPRINT: 1 for small and medium, 2 large, 3 huge)."""
    return FOOTPRINT[size(c)]


@cache
def square(cell: tuple[int, int], n: int) -> tuple:
    """The n x n cells whose top-left is `cell`, row by row (the order a footprint enters cells in)."""
    x, y = cell
    return tuple((x + i, y + j) for j in range(n) for i in range(n))


def cells_of(c: dict | None) -> tuple:
    """Every cell `c` takes: the square of foot() cells from their position (its top-left); () when not placed.

    The one source of a fighter's cells: every rule that asks where someone is asks this. A 1-cell fighter's is
    `(position,)`, so the rules give today's answers for them.
    """
    p = position(c)
    if p is None:
        return ()
    n = FOOTPRINT.get(c.get("size") or "medium", 1)
    return (p,) if n == 1 else square(p, n)


def size_in(scene: Scene, i: str) -> str:
    """The size of fighter `i` of the fight `scene` plays on (from the scene's sheet, else its state's)."""
    f = scene.by_id.get(i)
    if f is not None:
        return size(f)
    sheets = scene.state.defs.sheets if scene.state is not None else {}
    return size(sheets.get(i))


def cells_in(scene: Scene, i: str, s: dict) -> tuple:
    """cells_of() for fighter `i` of the fight `scene` plays on, with their status `s` (the scene may not hold them)."""
    p = s.get("position")
    if not p:
        return ()
    n = FOOTPRINT[size_in(scene, i)]
    return ((p[0], p[1]),) if n == 1 else square((p[0], p[1]), n)


def foot_dist(pa: Sequence[tuple], pb: Sequence[tuple], grid: dict | None = None, *, stairs: bool = True) -> int:
    """The distance between the nearest cells of two footprints: reach_dist() (cell_dist() without `stairs`)."""
    if len(pa) == 1 and len(pb) == 1:  # two 1-cell fighters: the one pair
        return reach_dist(pa[0], pb[0], grid) if stairs else cell_dist(pa[0], pb[0])
    if stairs:
        return min(reach_dist(p, q, grid) for p in pa for q in pb)
    return min(cell_dist(p, q) for p in pa for q in pb)


def nearest_pair(pa: Sequence[tuple], pb: Sequence[tuple], grid: dict | None = None) -> tuple:
    """The pair of cells (one of each footprint) at foot_dist(), the first in reading order of each on a tie."""
    if len(pa) == 1 and len(pb) == 1:
        return pa[0], pb[0]
    return min(((p, q) for p in pa for q in pb), key=lambda pq: reach_dist(pq[0], pq[1], grid))


def fighter_dist(a: dict, b: dict, grid: dict | None = None) -> int | None:
    """foot_dist() between where `a` and `b` stand (reach_dist(): stairs count), or None when one isn't placed."""
    pa, pb = cells_of(a), cells_of(b)
    if not pa or not pb:
        return None
    return foot_dist(pa, pb, grid)


def fighter_cell_dist(a: dict, b: dict) -> int | None:
    """foot_dist() by cell_dist() (no stairs: zone of control, flanking, crowding), or None when one isn't placed."""
    pa, pb = cells_of(a), cells_of(b)
    if not pa or not pb:
        return None
    return foot_dist(pa, pb, stairs=False)


def dist_to_cell(c: dict, cell: Sequence[int]) -> int | None:
    """cell_dist() from the nearest cell of `c` to `cell`, or None when `c` isn't placed."""
    pa = cells_of(c)
    if not pa:
        return None
    cell = (cell[0], cell[1])
    return cell_dist(pa[0], cell) if len(pa) == 1 else min(cell_dist(p, cell) for p in pa)


def ring(cells: Sequence[tuple]) -> list:
    """The cells next to a footprint (not in it), in reading order: where someone stands to be next to it."""
    if len(cells) == 1:
        x, y = cells[0]
        return sorted(((x + dx, y + dy) for dx, dy in DIRECTIONS.values()), key=lambda c: (c[1], c[0]))
    own = set(cells)
    out = {(x + dx, y + dy) for x, y in cells for dx, dy in DIRECTIONS.values()} - own
    return sorted(out, key=lambda c: (c[1], c[0]))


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
    """Cells between the nearest cells of a and b by reach_dist() on `grid` (default: shown_map()), or None."""
    return fighter_dist(a, b, grid if grid is not None else shown_map())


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
CELL_LISTS = frozenset(("path", "slid", "line", "fled_path", "cells"))  # and those that hold a list of cells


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
    return cover_at(*sight_pair(actor, target, grid), grid)


DARK_DEFENSE = 2  # "in the dark": + to the defense against a shot or a throw at someone on an unlit cell of a dark map
_LIT: dict = {}  # id(grid) -> (grid, lit_cells())
LIT_MAPS = 32  # _LIT is emptied when it holds more maps than this


def lit_cells(grid: dict) -> frozenset:
    """The cells the map's legend lights light: those whose light level (light.light_levels()) is at least LIT_LEVEL.

    The light model (fights.engine.light): a legend light of radius N reaches LIGHT_REACH x N cells, round, on its own
    level; opaque cells stop it, cover cells dim it, fighters and objects never block it, and lights add up. Tilesets'
    lights never count (they are drawing only); a light's cell keeps its light under a spent name, and a hidden entry
    can't have one, so the trap state never changes it. Cached per map.
    """
    hit = _LIT.get(id(grid))
    if hit is not None and hit[0] is grid:
        return hit[1]
    lit = frozenset(c for c, v in LT.light_levels(grid).items() if v >= LT.LIT_LEVEL)
    if len(_LIT) >= LIT_MAPS:
        _LIT.clear()
    _LIT[id(grid)] = (grid, lit)
    return lit


def soft_at(cell: Sequence[int] | None, grid: dict | None) -> int:
    """The cell's `soft` (how much less a landing on it hurts), 0 for none or off the map."""
    if cell is None or not grid or not grid.get("soft_cells"):
        return 0
    return grid["soft_cells"].get(tuple(cell), 0)


def soft_cell(c: dict, grid: dict | None) -> tuple | None:
    """The softest cell under `c` (the first in reading order on a tie; their own for one cell), None unplaced."""
    mine = cells_of(c)
    if len(mine) <= 1:
        return mine[0] if mine else None
    return max(mine, key=lambda x: soft_at(x, grid))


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
    return dark_at(sight_pair(actor, target, grid)[1], grid)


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
    m = high_ground_at(*sight_pair(actor, target, grid), grid)
    return None if not m else "above" if m > 0 else "below"


def high_ground_mod(a: dict, actor: dict, target: dict, grid: dict | None) -> int:
    """The attack part high_ground() gives: HIGH_GROUND from above, minus it from below, else 0."""
    return {"above": HIGH_GROUND, "below": -HIGH_GROUND}.get(high_ground(a, actor, target, grid) or "", 0)


def _shot(a: dict, actor: dict, target: dict, grid: dict | None = None) -> bool:
    """`a` used by `actor` on `target` as they stand is a shot or a throw from afar (what cover and darkness apply to).

    An opponent action from 2 or more cells away (reach_dist() on `grid`: the ends of a stair are next to each
    other), not a movement action, not a closing one.
    """
    pa, pt = cells_of(actor), cells_of(target)
    return not (
        not pa
        or not pt
        or a.get("target", "opponent") == "self"
        or Q.move(a)
        or Q.closing(a)
        or foot_dist(pa, pt, grid) < APART
    )


def sight_pair(a: dict, b: dict, grid: dict | None = None) -> tuple:
    """The cells sight and shots between `a` and `b` are judged on: the nearest pair (one of each) that sees each other.

    Nearest by reach_dist(), the first in reading order of `a`'s, then `b`'s cells on a tie; the nearest pair when
    none sees the other. Two 1-cell fighters: their two cells. Both must be placed.
    """
    pa, pb = cells_of(a), cells_of(b)
    if len(pa) == 1 and len(pb) == 1:
        return pa[0], pb[0]
    pairs = sorted(((p, q) for p in pa for q in pb), key=lambda pq: reach_dist(pq[0], pq[1], grid))
    return next((pq for pq in pairs if sees(pq[0], pq[1], grid)), pairs[0])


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
    """`c` stands on or next to a cell tagged `tag` (any cell of theirs; False when they have no cell)."""
    grid = grid or default_grid()
    return any(near_cell(p, tag, grid) for p in cells_of(c))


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
    s = st(c)
    return bool(s.get("position")) and not dead_status(s)


def occupant(cell: tuple[int, int], chars: Sequence[dict], besides: dict | None = None) -> dict | None:
    """Who stands on `cell` among `chars` (`besides` left out): whose footprint covers it, or None."""
    x, y = cell[0], cell[1]
    for c in chars:  # the AI's hottest scan: the status read once, a 1-cell footprint compared without a tuple
        if c is besides:
            continue
        s = st(c)
        p = s.get("position")
        if not p or dead_status(s):
            continue
        n = FOOTPRINT.get(c.get("size") or "medium", 1)
        if (p[0] == x and p[1] == y) if n == 1 else (x, y) in square((p[0], p[1]), n):
            return c
    return None


def needs_cell(c: dict) -> bool:
    """Still to be placed: no cell and not dead (the dead keep none; their body is drawn at `died_at`)."""
    return position(c) is None and not dead(c)


def place_problem(c: dict, cell: tuple[int, int], chars: Sequence[dict] = (), grid: dict | None = None) -> str | None:
    """Why `c` can't stand with the top-left of their footprint on `cell`, or None.

    Dead, or a cell of the footprint (square(), row by row) off the map, blocking or under someone else's footprint:
    the first such cell's reason.
    """
    if dead(c):
        return f"{c['name']} is dead"
    grid = grid or default_grid()
    for x in square((cell[0], cell[1]), foot(c)):
        if x not in grid["cells"]:
            return f"cell {fmt_cell(x, grid)} is off the map"
        if grid["cells"][x]["blocks"]:
            return f"cell {fmt_cell(x, grid)} blocks ({grid['cells'][x]['name']})"
        if o := occupant(x, chars, c):
            return f"cell {fmt_cell(x, grid)} is taken by {o['name']}"
    return None


def room_problem(c: dict, chars: Sequence[dict] = (), grid: dict | None = None) -> str | None:
    """Why `c` can't be put anywhere on `grid` (no free square for their footprint), or None."""
    grid = grid or default_grid()
    if any(not place_problem(c, x, chars, grid) for x in grid["cells"]):
        return None
    return f"no room for a {size(c)} creature" if c.get("creature") else f"no room for {c['name']} ({size(c)})"


def place_scene(c: dict, cell: tuple[int, int], chars: Sequence[dict] = (), grid: dict | None = None) -> None:
    """Put `c` on `cell` (ValueError with the reason when it can't); the grapples the move breaks end."""
    if why := place_problem(c, cell, chars, grid):
        raise ValueError(why)
    st(c)["position"] = list(cell)
    prune_grapples(c.scene, grid)


def move_to(c: dict, cell: tuple[int, int], grid: dict | None = None) -> None:
    """The engine moving `c` (its legality is the caller's): new cell, the grapples it breaks ended (on `grid`)."""
    st(c)["position"] = list(cell)
    prune_grapples(c.scene, grid)


def unplace_scene(c: dict) -> None:
    """Take `c` off the map (a recorded cell that means nothing here): no position, in no grapple."""
    st(c).pop("position", None)
    end_all_grapples(c)


def leave_grid(c: dict) -> None:
    """Dead or fled: in no grapple and no cell any more."""
    end_all_grapples(c)
    st(c).pop("position", None)


def known_cells(anchor: dict, mover: dict, others: Sequence[dict] = ()) -> dict:
    """set_range()'s picture of who else stands where.

    set_range()'s picture of who else stands where: the cells (cells_of()) of every other fighter of the fight on the
    map (the scene's, and `others`), keyed by fighter id.
    """
    skip = {fid(anchor), fid(mover)}
    found = {
        i: cells_in(anchor.scene, i, s)
        for i, s in scene_statuses(anchor).items()
        if i not in skip and s.get("position") and not dead_status(s)
    }
    found.update({fid(o): cells_of(o) for o in others if fid(o) not in skip and on_grid(o)})
    return found


def start_cell(grid: dict, taken: Collection[tuple[int, int]] = (), *, n: int = 1) -> tuple:
    """The cell of the first fighter set_range() places (the top-left of an n x n footprint).

    The first fighter set_range() places: two cells left of the centre of the middle row (room all around),
    else the first free cell of the map; every cell of the footprint free and standable.
    """
    y, x0 = (grid["h"] - 1) // 2, (grid["w"] - 1) // 2 - 1
    order = [(x0 - i, y) for i in range(grid["w"])] + [(x0 + i, y) for i in range(1, grid["w"])]
    order += sorted(grid["cells"], key=lambda c: (c[1], c[0]))
    return next(c for c in order if all(not blocking(grid, x) and x not in taken for x in square(c, n)))


def setup_cell(
    mover: dict, anchor_cell: Sequence, r: str, current: tuple[int, int] | None, grid: dict, *, known: dict
) -> tuple:
    """Where set_range() puts `mover` to be `r` from anchor_cell (a cell, or the anchor's cells).

    Where set_range() puts `mover` (the top-left of its footprint) to be `r` from anchor_cell: a free cell at
    distance 1 (striking, clinch) or APART_SETUP (apart; farther, then 2, when there's no room), keeping as many of
    the mover's distances to `known` fighters (in reach or not, as where they stand now) as it can, then the nearest
    to where they stand (or to the east of the anchor).
    """
    anchor = tuple(anchor_cell) if isinstance(anchor_cell[0], int) else tuple(anchor_cell[0])
    anchor_cells = (anchor,) if isinstance(anchor_cell[0], int) else tuple(anchor_cell)
    n = foot(mover)
    rings = [1] if r != "apart" else [APART_SETUP, *range(APART_SETUP + 1, 3 * max(grid["w"], grid["h"])), 2]
    taken = {x for cells in known.values() for x in cells} | set(anchor_cells)
    for want in rings:
        ideal = current or (anchor[0] + want, anchor[1])
        cells = [
            c
            for c in grid["cells"]
            if foot_dist(square(c, n), anchor_cells, stairs=False) == want
            and all(not blocking(grid, x) and x not in taken for x in square(c, n))
        ]
        if not cells:
            continue

        def miss(cell: tuple[int, int]) -> int:
            mine = square(cell, n)
            was = square(current, n) if current is not None else None
            return sum(
                (was is None or foot_dist(was, at, stairs=False) >= APART)
                != (foot_dist(mine, at, stairs=False) >= APART)
                for at in known.values()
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
        and position(c) is not None
        and fighter_cell_dist(c, o) == 1  # never across a stair (reach_dist())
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

    A clinch with someone who can't act (down, unconscious) doesn't hold `c` (they walk away, and the move ends the
    clinch). `others`: the scene, to find that someone in (else the fight `c` is in has them).
    """
    if fixed(c):
        return "fixed"
    if position(c) is None:
        return "not placed"
    return _held_still(c, others)


def _held_still(c: dict, others: Sequence[dict] | None = None) -> str | None:
    """move_block() for a placed fighter: clinched (with someone who can act), pinned, rooted, down."""
    scene = {fid(o): o for o in others} if others is not None else {}
    for n in clinch_partners(c):
        s = st(scene[n]) if n in scene else _status_in(c.scene, n)
        if s is None or can_act_status(s):
            return f"clinched with {scene[n]['name'] if n in scene else scene_name(c.scene, n)}"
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

    Among the ways of least cost, the one entering the fewest cells with known `enter` effects (known_enter_cells())
    or spills that would hurt them (spill_hot()), and among those the straightest: the least sum, over the cells
    entered, of deviation() from the start-`cell` line; remaining ties go to the direction order. A cheapest-first
    search of its own with that key, under reachable()'s rules (the same cells, at the same cost). [] for their own
    cell, None when `cell` isn't reachable.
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
    if (n := foot(c)) > 1:
        return _big_way(c, cell, n, chars, grid, budget=budget, held=(walls, zone, one))
    e = cells.get(cell)
    if e is None or e["blocks"] or any(o is not c and on_grid(o) and cell in cells_of(o) for o in chars):
        return None  # nobody ends a move on a wall or on someone
    return _straightest_way(grid, start, cell, budget, walls, zone=zone, one=one, spilled=spill_hot(c))


def _big_way(
    c: dict, cell: tuple[int, int], n: int, chars: Sequence[dict], grid: dict, *, budget: int, held: tuple
) -> list | None:
    """move_path() for an n x n footprint: its straightest cheapest way of top-left cells, or None.

    `held` is _zone_of_control()'s (walls, zone, caught at the start).
    """
    if not _free_square(cell, n, grid, chars, c):
        return None  # nobody ends a move on a wall or on someone
    walls, zone, one = held
    spent, parent = _big_search(
        grid, position(c), n, budget, walls, zone=zone, one=one, goal=cell, spilled=spill_hot(c)
    )
    return path_to(parent, cell) if cell in spent else None


def _free_square(cell: tuple[int, int], n: int, grid: dict, chars: Sequence[dict], c: dict) -> bool:
    """Every cell of the n x n square from `cell` is on the map, doesn't block and is nobody's but `c`'s."""
    cells = grid["cells"]
    return all(
        (e := cells.get(x)) is not None and not e["blocks"] and not occupant(x, chars, c) for x in square(cell, n)
    )


def _corners(cur: tuple[int, int], dx: int, dy: int, n: int) -> tuple:
    """The two cells a diagonal step of an n x n square from `cur` squeezes between (the corner it cuts)."""
    lead_x, trail_x = (cur[0] + n, cur[0]) if dx > 0 else (cur[0] - 1, cur[0] + n - 1)
    lead_y, trail_y = (cur[1] + n, cur[1]) if dy > 0 else (cur[1] - 1, cur[1] + n - 1)
    return (lead_x, trail_y), (trail_x, lead_y)


def _big_search(
    grid: dict,
    start: tuple[int, int],
    n: int,
    budget: int,
    walls: set[tuple[int, int]],
    *,
    zone: set[tuple[int, int]],
    one: bool,
    goal: tuple[int, int] | None = None,
    spilled: frozenset = frozenset(),
) -> tuple[dict, dict]:
    """reachable()'s and move_path()'s search for an n x n footprint (n > 1), over its top-left cells.

    A step moves the whole square one cell in 8 directions: every cell it newly covers on the map, nobody's wall and
    not blocking (a crossable cell may be passed); a diagonal can't squeeze between two blocking cells (_corners());
    no stairs. It costs the highest `cost` among the newly covered cells. Entering a cell next to an enemy who holds
    (any cell of the square in `zone`) ends the move; `one`: one step only. Cheapest first, then fewer known `enter`
    cells, then (with a `goal`) the straightest way. Returns ({top-left: spent}, {top-left: parent}). `spilled`: the
    spill cells that count as `enter` cells (spill_hot()).
    """
    cells = grid["cells"]
    hot = (known_enter_cells(grid) if grid.get("hazards") else frozenset()) | spilled
    solid = grid["solid"]
    sx, sy = start
    vx, vy = (goal[0] - sx, goal[1] - sy) if goal is not None else (0, 0)
    best = {start: (0, 0, 0)}
    parent: dict = {start: None}
    heap = [(0, 0, 0, 0, start)]
    order = 0
    while heap:
        k, h, d, _, cur = heapq.heappop(heap)
        if best[cur] != (k, h, d):
            continue
        if cur == goal:
            break
        if cur != start and (one or any(x in zone for x in square(cur, n))):
            continue  # entering an enemy's reach ends the move
        old = set(square(cur, n))
        for dx, dy in _STEPS:
            nxt = (cur[0] + dx, cur[1] + dy)
            step, hz, ok = 0, 0, True
            for x in square(nxt, n):
                if x in old:
                    continue
                e = cells.get(x)
                if e is None or x in walls or (e["blocks"] and not e["cross"]):
                    ok = False
                    break
                step = max(step, e["cost"])
                hz += x in hot
            if not ok:
                continue
            if dx and dy and all(x in solid or x not in cells for x in _corners(cur, dx, dy, n)):
                continue  # no cutting the corner between two walls (or tables)
            nk = k + step
            if nk > budget:
                continue
            cr = vx * (nxt[1] - sy) - vy * (nxt[0] - sx)
            nkey = (nk, h + hz, d + cr * cr)
            was = best.get(nxt)
            if was is None or nkey < was:
                best[nxt] = nkey
                parent[nxt] = cur
                order += 1
                heapq.heappush(heap, (*nkey, order, nxt))
    return {x: v[0] for x, v in best.items()}, parent


def _zone_of_control(
    c: dict, chars: Sequence[dict], sides: dict | None, start: tuple[int, int], *, zoc: bool, ignore: Collection[str]
) -> tuple[set, set, bool]:
    """The search's enemies: (the cells they stand on, the cells next to the ones who hold, caught at the start)."""
    foes = [o for o in chars if o is not c and on_grid(o) and can_act(o) and not allied(c, o, sides)]
    walls = {x for o in foes for x in cells_of(o)}
    holders = [x for o in foes if fid(o) not in ignore and not fixed(o) for x in cells_of(o)] if zoc else []
    zone = {(x + dx, y + dy) for x, y in holders for dx, dy in DIRECTIONS.values()}
    mine = cells_of(c)
    one = any(x in zone for x in mine) if len(mine) > 1 else start in zone  # caught: one cell only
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
    spilled: frozenset = frozenset(),
) -> list | None:
    """move_path()'s search, from `start` to `cell` (a free floor cell): the way, or None.

    `spilled`: the spill cells that count as cells with `enter` effects (spill_hot()).
    """
    cells = grid["cells"]
    hot = (known_enter_cells(grid) if grid.get("hazards") else frozenset()) | spilled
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
    taken = {x for o in chars if o is not c and on_grid(o) for x in cells_of(o)}
    cells = grid["cells"]
    if (n := foot(c)) > 1:
        spent, parent = _big_search(grid, start, n, budget, walls, zone=zone, one=one)
        ends = {
            x: k
            for x, k in spent.items()
            if x == start or all(y not in taken and not cells[y]["blocks"] for y in square(x, n))
        }
        return ends, parent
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


PATH_CELLS = 1_000_000  # cells held by all the distance fields together (about 90 bytes each); oldest dropped first
UNREACHABLE = 10**6  # steps_to() of a cell with no way to the goal
_PATHS: dict = {}  # (id(grid), goal[, n]) -> (grid, PathField), in the order they were last asked for or grew
_PATH_LOCK = threading.RLock()  # the fight screen's AI worker and the main thread may grow the same field
path_searches = 0  # how many fields were started (tests read it)
path_cells = 0  # the cells the fields in _PATHS hold together


class PathField(Mapping):
    """{cell: cost} to one goal (path_steps()), searched only as far as the cells asked about need.

    A bucketed cheapest-first search from the goal (every entry cost is at least 1), kept between lookups: once the
    buckets below `k` are processed every cell whose cost is at most `k` is final, so a lookup processes buckets until
    its cell is final or nothing is left, and the next lookup resumes from there. The distances are those of a search
    of the whole map. Iterating, len() and so == finish the search first.
    """

    def __init__(
        self,
        grid: dict,
        goal: tuple[int, int] | None,
        n: int = 1,
        key: tuple | None = None,
        *,
        seeds: list[tuple[int, int]] | None = None,
        jump: tuple[int, ...] = (),
        drop: bool = False,
    ) -> None:
        """A field to `goal` for an n x n footprint, with only its start cells (cost 0) known.

        Args:
            grid: The map.
            goal: The goal cell (None with `seeds`).
            n: The footprint's side; > 1 searches top-left cells of squares that cover `goal`.
            key: The field's key in _PATHS (None: not cached).
            seeds: The start cells in place of `goal`'s (a zone: zone_steps()).
            jump: What a jump across a gap costs, for each length from 2 (jump_costs(); a one-cell field only).
            drop: Drops into open air count too (drop_links(); a one-cell field only).
        """
        self.grid, self.goal, self.n, self.key = grid, goal, n, key
        self.links = jump_links(grid, len(jump) + 1) if jump and n == 1 else {}
        self.drops = drop_links(grid) if drop and n == 1 else {}
        self.jump_cost = jump
        if seeds is not None:
            seeds = list(seeds)
        elif n > 1:
            seeds = [p for p in square((goal[0] - n + 1, goal[1] - n + 1), n) if self._stands(p)]
        else:
            seeds = [] if blocking(grid, goal) else [goal]
        self.seen: dict = dict.fromkeys(seeds, 0)  # cell -> the cheapest cost found so far (final when <= k)
        self.buckets: list = [seeds]  # cost -> the cells reached at that cost (processed ones dropped)
        self.k = 0  # the next bucket to process
        self.exhausted = False
        if not seeds:
            self._done()

    def _passable(self, x: tuple[int, int]) -> bool:
        """Whether `x` is on the map and walkable or crossable."""
        e = self.grid["cells"].get(x)
        return e is not None and (not e["blocks"] or e["cross"])

    def _stands(self, p: tuple[int, int]) -> bool:
        """Whether an n x n square with top-left `p` stands on the map (every cell passable)."""
        return all(self._passable(x) for x in square(p, self.n))

    def _never(self, cell: tuple[int, int] | None) -> bool:
        """Whether `cell` can never have a distance (off the map, blocking and not crossable): no search needed."""
        if cell is None:
            return True
        return not (self._passable(cell) if self.n == 1 else self._stands(cell))

    def _done(self) -> None:
        """Mark the search finished: every cell of `seen` is final (all below k)."""
        self.exhausted, self.k, self.buckets = True, len(self.buckets), []

    def _step(self) -> None:
        """Process bucket k (the cells final at cost k), then move to the next."""
        k = self.k
        if self.n > 1:
            self._big_bucket(k)
        else:
            self._one_bucket(k)
        self.buckets[k] = None
        if k + 1 >= len(self.buckets):
            self._done()
        else:
            self.k = k + 1

    def _one_bucket(self, k: int) -> None:
        """Expand bucket k of a one-cell field (8 directions and a stair's links, no corner cut between walls)."""
        cells, seen, buckets = self.grid["cells"], self.seen, self.buckets
        steps = self.grid.get("steps") or {}  # a stair's cells: the 8 directions, then its links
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
            for n, length in self.links.get(cur, ()):  # a jump across a gap that lands on `cur`
                self._reach(n, k + self.jump_cost[length - 2])
            for n, cost in self.drops.get(cur, ()):  # a drop into open air whose fall lands on `cur`
                self._reach(n, k + cost)

    def _reach(self, n: tuple[int, int], step: int) -> None:
        """`n` reached at cost `step`: kept (and bucketed) when it is cheaper than what was found so far."""
        old = self.seen.get(n)
        if old is None or step < old:
            self.seen[n] = step
            while len(self.buckets) <= step:
                self.buckets.append([])
            self.buckets[step].append(n)

    def _big_bucket(self, k: int) -> None:
        """Expand bucket k of a footprint field.

        A square stands where none of its cells is off the map or blocking (crossable ones are passed); a step costs
        the highest `cost` among the cells it newly covers; no corner cut, no stairs.
        """
        cells, seen, buckets, n = self.grid["cells"], self.seen, self.buckets, self.n
        for cur in buckets[k]:
            if seen[cur] != k:
                continue
            here = set(square(cur, n))
            for dx, dy in _STEPS:
                nb = (cur[0] + dx, cur[1] + dy)
                if not self._stands(nb):
                    continue
                if dx and dy and all(blocking(self.grid, x) for x in _corners(nb, -dx, -dy, n)):
                    continue
                gone = set(square(nb, n))
                step = k + max(cells[x]["cost"] for x in here if x not in gone)  # from nb into cur
                old = seen.get(nb)
                if old is None or step < old:
                    seen[nb] = step
                    while len(buckets) <= step:
                        buckets.append([])
                    buckets[step].append(nb)

    def _run(self, cell: tuple[int, int] | None) -> None:
        """Process buckets until `cell` is final (None: until nothing is left), then report the growth to the cache."""
        with _PATH_LOCK:
            seen, before = self.seen, len(self.seen)
            while not self.exhausted:
                v = seen.get(cell)
                if v is not None and v <= self.k:
                    break
                self._step()
            if len(seen) != before:
                _path_grew(self, len(seen) - before)

    def get(self, cell: tuple[int, int] | None, default: int | None = None) -> int | None:
        """The cost from `cell` to the goal, `default` when it has none.

        Args:
            cell: The cell asked about.
            default: What a cell with no path gives.

        Returns:
            The cost, or `default`.
        """
        k = self.k  # read before the cost: a cost at most k was final when k was set (another thread may search on)
        v = self.seen.get(cell)
        if v is not None and v <= k:
            return v
        if self._never(cell):
            return default
        self._run(cell)
        return self.seen.get(cell, default)

    def __getitem__(self, cell: tuple[int, int]) -> int:
        """The cost from `cell` to the goal; KeyError when it has none."""
        v = self.get(cell)
        if v is None:
            raise KeyError(cell)
        return v

    def __contains__(self, cell: object) -> bool:
        """Whether `cell` has a path to the goal."""
        return self.get(cell) is not None  # type: ignore[arg-type]

    def __iter__(self) -> Iterator:
        """The cells with a path, once the whole search is done."""
        self._run(None)
        return iter(self.seen)

    def __len__(self) -> int:
        """How many cells have a path, once the whole search is done."""
        self._run(None)
        return len(self.seen)

    def __repr__(self) -> str:
        """The finished field, as a dict."""
        return f"PathField({dict(self)!r})"


JUMP_LINK_ODDS = 0.3  # a jump counts in a goal's field only while its distance check is at least this likely
JUMP_LINKS = 16  # the maps x lengths whose jump links are kept (jump_links()); emptied when full
_JUMP_LINKS: dict = {}  # (id(grid), length) -> (grid, {landing: ((take-off, length), ...)})


JUMP_RISK_STEPS = 10  # a jump's cost in a goal's field: its length plus this per expected failed try


def jump_costs(c: dict) -> tuple[int, ...]:
    """What a jump across a gap costs `c` in a goal's field, for each length from 2: () for none.

    Its length plus JUMP_RISK_STEPS for each failed try a success takes on average ((1 - p) / p, p the distance
    check's chance), for the lengths whose distance check is at least JUMP_LINK_ODDS likely (within jump_reach()).
    None for a fighter bigger than medium or without a jump in their pool.
    """
    if size_rank(c) > SIZES.index("medium") or not any(Q.jumps(a) for a in all_actions(c)):
        return ()
    out = []
    for length in range(2, jump_reach(c) + 1):
        p = jump_chances(c, length)[0]
        if p < JUMP_LINK_ODDS:
            break
        out.append(length + round(JUMP_RISK_STEPS * (1 - p) / p))
    return tuple(out)


def jump_gaps(grid: dict) -> frozenset:
    """The cells a jump is worth making over: open air and cells with `enter` effects one can see (not hidden)."""
    return frozenset(grid.get("open_cells") or ()) | (
        frozenset(grid.get("enter_cells") or ()) - frozenset(grid.get("hidden_cells") or ())
    )


def jump_links(grid: dict, reach: int) -> dict:
    """The jumps across a gap of `grid` up to `reach` long, by landing cell: {landing: ((take-off, length), ...)}.

    Both ends standable, on one level, 2 or more apart; the cells between, as jump_problem() walks them, with no wall
    and no squeeze between two blocking cells, and at least one gap cell (jump_gaps()) among them. Fighters don't
    count (they move). Cached per map and length.
    """
    hit = _JUMP_LINKS.get((id(grid), reach))
    if hit is not None and hit[0] is grid:
        return hit[1]
    gaps, cells, air = jump_gaps(grid), grid["cells"], grid.get("open_cells") or ()
    near = {(g[0] + dx, g[1] + dy) for g in gaps for dx in range(1 - reach, reach) for dy in range(1 - reach, reach)}
    links: dict = {}
    for s in sorted(near):
        if s not in cells or blocking(grid, s):
            continue
        for dx in range(-reach, reach + 1):
            for dy in range(-reach, reach + 1):
                t = (s[0] + dx, s[1] + dy)
                if max(abs(dx), abs(dy)) < 2 or t not in cells or blocking(grid, t):  # noqa: PLR2004  a jump, not a step
                    continue
                line = jump_line(s, t)
                mid = line[1:-1]
                if not any(x in gaps for x in mid) or any(_jump_cut(grid, p, q) for p, q in itertools.pairwise(line)):
                    continue
                if all(x in cells and (not blocking(grid, x) or crossable(grid, x) or x in air) for x in mid):
                    links.setdefault(t, []).append((s, max(abs(dx), abs(dy))))
    out = {t: tuple(v) for t, v in links.items()}
    if len(_JUMP_LINKS) >= JUMP_LINKS:
        _JUMP_LINKS.clear()
    _JUMP_LINKS[id(grid), reach] = (grid, out)
    return out


DROP_STEPS = 12  # a drop's cost in a goal's field: this per level fallen (a fall's 1d6 and its likely prone turn)
_DROP_LINKS: dict = {}  # id(grid) -> (grid, drop_links())


def can_drop(c: dict) -> bool:
    """Whether `c` can drop on purpose (a jump aimed at open air): a jump in their pool, no bigger than medium."""
    return size_rank(c) <= SIZES.index("medium") and any(Q.jumps(a) for a in all_actions(c))


def drop_cost(air: Sequence[int], grid: dict) -> tuple[tuple[int, int], int]:
    """A drop into the open air on `air`: (where the fall lands, its cost in a goal's field).

    DROP_STEPS per level fallen, and DROP_STEPS more when the cells the fall ends on have a known `shoved` effect
    (spikes: a second blow). The landing is fall_landing()'s with nobody about.
    """
    below, n, obstacle, dest = fall_landing(tuple(air), None, (), grid)
    hurts = any(
        eff["when"] == "shoved"
        for x in ((below, dest) if obstacle else (dest,))
        for _, eff in live_effects(grid, x, known=True)
    )
    return dest, DROP_STEPS * (n + (1 if hurts else 0))


def drop_links(grid: dict) -> dict:
    """The drops of `grid`, by landing cell: {landing: ((take-off, cost), ...)}, the cheapest per take-off.

    A take-off is a standable cell next to open air on its level with no squeeze between two blocking cells to it;
    the landing and the cost are drop_cost()'s. Fighters don't count (they move). Cached per map.
    """
    hit = _DROP_LINKS.get(id(grid))
    if hit is not None and hit[0] is grid:
        return hit[1]
    best: dict = {}
    for a in sorted(grid.get("open_cells") or ()):
        dest, cost = drop_cost(a, grid)
        for s in _neighbours(a):
            if s not in grid["cells"] or blocking(grid, s) or _jump_cut(grid, s, a):
                continue
            if (s, dest) not in best or cost < best[s, dest]:
                best[s, dest] = cost
    links: dict = {}
    for (s, dest), cost in sorted(best.items()):
        links.setdefault(dest, []).append((s, cost))
    out = {t: tuple(v) for t, v in links.items()}
    if len(_DROP_LINKS) >= JUMP_LINKS:
        _DROP_LINKS.clear()
    _DROP_LINKS[id(grid)] = (grid, out)
    return out


def path_steps(grid: dict, goal: tuple[int, int], n: int = 1) -> PathField:
    """The cheapest cost from every cell to `goal` over the cells a fighter may walk or cross.

    The cheapest cost from every cell to `goal` over the cells a fighter may walk or cross (8 directions, a
    corner can't be cut between two blocking cells, blocking cells excluded unless crossable, the goal never a
    blocking cell), each cell entered on the way costing its `cost` (1 for floor, so a map without costs counts
    steps): {cell: cost}, the goal itself 0, cells with no way there absent. Fighters don't block it (they move).
    A PathField: searched only as far as it is asked about, kept per map and goal in a cache bounded by PATH_CELLS
    cells. `n` > 1: the same for an n x n footprint, over its top-left cells, to any top-left whose square covers
    `goal`.
    """
    goal = tuple(goal)
    key = (id(grid), goal) if n == 1 else (id(grid), goal, n)
    return _cached_field(grid, key, lambda: PathField(grid, goal, n, key))


def zone_steps(
    grid: dict, rect: Sequence[int], n: int = 1, *, jump: tuple[int, ...] = (), drop: bool = False
) -> PathField:
    """path_steps() to the nearest cell of a zone: engine rect `rect` (x1, y1, x2, y2, corners in order).

    Its start cells are the zone's cells one can stand on (`n` > 1: the top-left cells of the squares that stand on
    the map and overlap the zone), so a cell's cost is that of the cheapest way into the zone; cached like path_steps().
    `jump`: jumps across a gap count too, at these costs (jump_costs(), jump_links(); a goal's field only); `drop`:
    drops into open air too (drop_links(); a goal's field only).
    """
    x1, y1, x2, y2 = (int(v) for v in rect)
    jump = tuple(jump) if n == 1 else ()
    drop = drop and n == 1 and bool(grid.get("open_cells"))
    key = (id(grid), "zone", x1, y1, x2, y2, n) + ((jump,) if jump else ()) + (("drop",) if drop else ())

    def passable(x: tuple[int, int]) -> bool:
        e = grid["cells"].get(x)
        return e is not None and (not e["blocks"] or e["cross"])

    def make() -> PathField:
        if n > 1:
            tops = [(x, y) for y in range(y1 - n + 1, y2 + 1) for x in range(x1 - n + 1, x2 + 1)]
            seeds = [p for p in tops if all(passable(x) for x in square(p, n))]
        else:
            seeds = [(x, y) for y in range(y1, y2 + 1) for x in range(x1, x2 + 1) if not blocking(grid, (x, y))]
        return PathField(grid, None, n, key, seeds=seeds, jump=jump, drop=drop)

    return _cached_field(grid, key, make)


def _cached_field(grid: dict, key: tuple, make: Callable[[], PathField]) -> PathField:
    """The field cached under `key` for `grid`, else `make()`'s, cached (the least recently used ones trimmed)."""
    global path_searches, path_cells  # noqa: PLW0603  the cache's counters (the tests read them)
    with _PATH_LOCK:
        hit = _PATHS.pop(key, None)
        if hit is not None and hit[0] is grid:
            _PATHS[key] = hit  # now the most recently used
            return hit[1]
        if hit is not None:  # another map that got the same id: its field goes
            path_cells -= len(hit[1].seen)
        path_searches += 1
        field = make()
        _PATHS[key] = (grid, field)
        path_cells += len(field.seen)
        _path_trim()
        return field


def _path_grew(field: PathField, grown: int) -> None:
    """Count `grown` more cells for `field` (if it is still cached), make it the most recent and trim the cache."""
    global path_cells  # noqa: PLW0603  the cache's cell counter
    hit = _PATHS.get(field.key)
    if hit is None or hit[1] is not field:
        return  # dropped from the cache: no longer counted
    path_cells += grown
    _PATHS[field.key] = _PATHS.pop(field.key)
    _path_trim()


def _path_trim() -> None:
    """Drop the least recently used fields until the cells held are within PATH_CELLS, never the most recent one."""
    global path_cells  # noqa: PLW0603  the cache's cell counter
    while path_cells > PATH_CELLS and len(_PATHS) > 1:
        path_cells -= len(_PATHS.pop(next(iter(_PATHS)))[1].seen)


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
    foot_cells = square(cell, foot(c))
    if any(blocking(grid, x) for x in foot_cells):
        return f"{pre}: blocked"
    if o := next((o for x in foot_cells if (o := occupant(x, chars, c))), None):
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
    if Q.move(a) == "dash":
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
    if a and Q.move(a) == "dash":
        budget = 2 * speed(c)
    elif a and Q.move(a) == "disengage":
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
    field = path_steps(grid, tp, foot(c))
    far = field.get(start, UNREACHABLE)
    if Q.move(a) == "dash":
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


def ghost(c: dict, cell: tuple[int, int]) -> Fighter:
    """A bare copy of `c` standing on `cell`, free of every condition and grip.

    A bare copy of `c` standing on `cell`, free of every condition and grip (what the action could change), for
    the static checks of the move after the action.
    """
    g = {"_id": fid(c), "name": c["name"], "stats": c["stats"]}
    for key in ("speed", "size"):
        if c.get(key):
            g[key] = c[key]
    return Fighter.stub(g, {"position": list(cell), "conditions": {}, "hp": 1})


def then_budget(
    actor: dict,
    to: tuple[int, int] | None,
    scene: Sequence[dict],
    grid: dict | None = None,
    sides: dict | None = None,
    *,
    jump_to: Sequence[int] | None = None,
) -> tuple:
    """What the move before the action leaves the move after it, judged at the start of the turn.

    What the move before the action leaves the move after it, judged at the start of the turn: (the speed left:
    speed() minus what the way to `to` costs, the whole speed without a move; the name of an enemy who holds the
    actor at the start, who then moves one cell in the whole turn, or None; whether the first move moves).
    `jump_to`: the action is a jump aimed there, which spends its length too and always moves.
    """
    start = position(actor)
    near = enemies_adjacent(actor, scene, sides) if start is not None else []
    moved = to is not None and start is not None and tuple(to) != start
    left = speed(actor)
    if moved:
        left -= reachable(actor, scene, grid, sides).get(tuple(to), left)
    if jump_to is not None and start is not None:
        left -= cell_dist(jump_takeoff(actor, to), tuple(jump_to))
        moved = True
    return max(0, left), (near[0]["name"] if near else None), moved


def _then_from(a: dict, to: tuple[int, int] | None, aim: Sequence[int] | None) -> tuple | None:
    """Where the move after `a` starts as judged before the roll: a jump's aim, else `to`."""
    if Q.jumps(a) and aim is not None:
        return tuple(aim)
    return tuple(to) if to is not None else None


def then_reach(
    a: dict,
    actor: dict,
    target: dict | None,
    to: tuple[int, int] | None,
    others: Sequence[dict] = (),
    *,
    sides: dict | None = None,
    grid: dict | None = None,
    aim: Sequence[int] | None = None,
) -> set:
    """The cells then_problem() accepts as the move after `a` (the fight screen's shade).

    The cells then_problem() accepts as the move after `a` (the fight screen's shade): within the speed left over
    the map's terrain, nobody on it, from the cell the action is made from (that cell included: no move); one cell
    for a fighter caught at the start who doesn't move first, none but that cell for one who does.
    """
    grid = grid or default_grid()
    start = position(actor)
    if not Q.splits(a) or start is None or fixed(actor):
        return set()
    jump_to = tuple(aim) if Q.jumps(a) and aim is not None else None
    left, caught, moved = then_budget(actor, to, full_scene(actor, target, others), grid, sides, jump_to=jump_to)
    here = _then_from(a, to, aim) if moved else start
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
    aim: Sequence[int] | None = None,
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
    if not Q.splits(a):
        return f"{a['id']} carries the whole move: no move after it"
    start = position(actor)
    if start is None:
        return "not placed"
    if fixed(actor):
        return "can't move: fixed"
    jump_to = tuple(aim) if Q.jumps(a) and aim is not None else None
    left, caught, moved = then_budget(actor, to, full_scene(actor, target, others), grid, sides, jump_to=jump_to)
    here = _then_from(a, to, aim) if moved else start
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
    if any((e := grid["cells"].get(x)) is None or e["blocks"] for x in square(then, foot(actor))):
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
    n = foot(actor)
    near = [cells_of(o) for o in enemies_adjacent(actor, scene, sides)]
    return {
        c: k
        for c, k in cells.items()
        if all(foot_dist(square(c, n), p, stairs=False) <= 1 for p in near)
        and (not one or here is None or cell_dist(c, here) <= 1)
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
        mine = square(cell, foot(actor))
        if o := next(
            (o for o in enemies_adjacent(actor, scene, sides) if foot_dist(mine, cells_of(o), stairs=False) > 1), None
        ):
            return f"{pre}: next to {o['name']}, stay in reach"
        if caught and cell_dist(cell, here) > 1:
            return f"{pre}: next to {caught}, one step only"
    if (
        caught
        and cell_dist(cell, position(actor)) > 1
        and all(not blocking(grid, x) and not occupant(x, scene, actor) for x in square(cell, foot(actor)))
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
    if foot(c) > 1 or foot(target) > 1:
        return _big_step_in(c, target, chars, grid)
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


def _big_step_in(c: dict, target: dict, chars: Sequence[dict], grid: dict) -> tuple[int, int] | None:
    """step_in_cell() when a footprint is bigger than a cell: the one step of `c` that ends next to `target`.

    Among the 8 top-left cells one step away whose square is free and next to the target's, the one nearest the
    target's middle, then clockwise from north.
    """
    a, n, tc = position(c), foot(c), cells_of(target)
    mx, my = sum(x for x, _ in tc) / len(tc), sum(y for _, y in tc) / len(tc)
    options = [
        cell
        for dx, dy in DIRECTIONS.values()
        if foot_dist(square(cell := (a[0] + dx, a[1] + dy), n), tc, stairs=False) == 1
        and _free_square(cell, n, grid, chars, c)
    ]
    half = (n - 1) / 2
    return min(options, key=lambda x: (x[0] + half - mx) ** 2 + (x[1] + half - my) ** 2, default=None)


def slip_cells(
    c: dict, target: dict, chars: Sequence[dict], grid: dict | None = None, sides: dict | None = None
) -> list:
    """The free cells one step from `c` and 2 from `target` (getting out of reach), best first.

    The free cells one step from `c` and 2 from `target` (getting out of reach), best first: farthest from
    every enemy, then clockwise from north. From the end of a stair the other end is `target`'s: every free
    neighbour on `c`'s own level is out of reach.
    """
    grid = grid or default_grid()
    a, t, n = position(c), cells_of(target), foot(c)
    foes = [cells_of(o) for o in chars if o is not c and on_grid(o) and not allied(c, o, sides)] or [t]
    cells = [
        (a[0] + dx, a[1] + dy)
        for dx, dy in DIRECTIONS.values()
        if foot_dist(square((a[0] + dx, a[1] + dy), n), t, grid) >= APART
        and all(not blocking(grid, x) and not occupant(x, chars, c) for x in square((a[0] + dx, a[1] + dy), n))
    ]
    # stable: ties keep N, NE, ... order
    return sorted(cells, key=lambda x: -min(foot_dist(square(x, n), f, stairs=False) for f in foes))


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
    frm: Sequence[tuple] | None = None,
) -> int:
    """Push `target` up to n cells straight away from `actor`, stopping before a blocking cell or anyone else.

    Returns the cells not covered (0 = all of them; a slide beyond them counts nothing). When a wall stops it,
    `info["against"]` gets the feature's name (a blocking cell tagged `wall`), and `info["slid"]` the cells skidded
    across past the push's own (sliding ground). `trail` (new_trail()) gets the cells they were pushed onto, and the
    blocking cell that stopped them (shoved effects). `frm`: the cells the push comes from instead of the actor's
    (an area's burst: its aimed cell).
    """
    grid = grid or default_grid()
    if position(target) is None or fixed(target):  # a fixture doesn't budge (and isn't driven back)
        return n
    src = tuple(frm) if frm else cells_of(actor)
    way = push_way(src[0] if src else None, target, n, chars, grid, actor_cells=src)
    shoved_onto(trail, target, covered(target, way.cells))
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
        move_to(target, way.cells[-1], grid)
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


def covered(c: dict, positions: Iterable[tuple[int, int]]) -> list:
    """The cells `c`'s footprint newly covers going through `positions` (top-left cells), in order, each once.

    For a 1-cell fighter the positions themselves.
    """
    n = foot(c)
    if n == 1:
        return [tuple(x) for x in positions]
    seen = set(cells_of(c))
    out = []
    for p in positions:
        for x in square(tuple(p), n):
            if x not in seen:
                seen.add(x)
                out.append(x)
    return out


def _middle(cells: Sequence[tuple]) -> tuple:
    """The middle of a footprint (a cell's own coordinates for one cell)."""
    if len(cells) == 1:
        return cells[0]
    return sum(x for x, _ in cells) / len(cells), sum(y for _, y in cells) / len(cells)


def push_way(
    actor_cell: tuple[int, int] | None,
    target: dict,
    n: int,
    chars: Sequence[dict],
    grid: dict,
    *,
    actor_cells: Sequence[tuple] | None = None,
) -> PushWay:
    """Where a push of up to `n` cells from `actor_cell` (or a footprint, `actor_cells`) moves `target`.

    Without moving them. A footprint bigger than a cell moves whole: the direction is from the middle of the actor's
    cells to the middle of the target's, and a step stops at the first cell it newly covers that blocks or is taken.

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
    if actor_cell is None or t is None or fixed(target):
        return PushWay([], None)
    ac = tuple(actor_cells) if actor_cells else (tuple(actor_cell),)
    k = foot(target)
    if len(ac) > 1 or k > 1:
        return _big_push_way(ac, target, n, chars, grid)
    if link_adjacent(actor_cell, t, grid) or tuple(actor_cell) == t:  # a stair's other end, or the burst's own cell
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


def _big_push_way(ac: tuple, target: dict, n: int, chars: Sequence[dict], grid: dict) -> PushWay:
    """push_way() when a footprint is bigger than a cell: the target's whole square steps away from the actor."""
    tc = cells_of(target)
    if foot_dist(ac, tc, grid) == 1 and foot_dist(ac, tc, stairs=False) > 1:
        return PushWay([], None)  # from the other end of a stair: they brace
    (ax, ay), (tx, ty) = _middle(ac), _middle(tc)
    dx, dy = snap(tx - ax, ty - ay)
    if not dx and not dy:  # pushed from their own middle (a burst on them): nowhere to go
        return PushWay([], None)
    k = foot(target)
    slides = grid.get("slide_cells") or ()
    air = grid.get("open_cells") or ()
    cur, cells, slam = position(target), [], None
    while len(cells) < n or (cells and len(cells) < n + SLIDE_MAX and any(x in slides for x in square(cur, k))):
        nxt = (cur[0] + dx, cur[1] + dy)
        old = set(square(cur, k))
        new = [x for x in square(nxt, k) if x not in old]
        if hit := next((x for x in new if blocking(grid, x) and x not in air), None):
            slam = hit
            break
        if any(occupant(x, chars, target) for x in new) or (
            dx and dy and all(blocking(grid, x) for x in _corners(cur, dx, dy, k))
        ):
            break
        cur = nxt
        cells.append(cur)
        if any(x in air for x in new):
            break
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


def _jump_cut(grid: dict, a: tuple[int, int], b: tuple[int, int]) -> bool:
    """A jump's diagonal step from `a` to `b` squeezes between two walls (open air is no wall to a leap)."""
    if a[0] == b[0] or a[1] == b[1]:
        return False
    air = grid.get("open_cells") or ()
    return all(x not in air and blocking(grid, x) for x in ((b[0], a[1]), (a[0], b[1])))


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


def fall(c: dict, *, scene: Sequence[dict], grid: dict, trail: dict | None, dice: D.Dice, ev: Events) -> None:
    """`c`, forced onto open air, falls: down to fall_drop()'s cell (or the nearest free one), hurt and maybe prone.

    The AGI check first (d10 + AGI against fall_dc(); missed: prone), then FALL_DIE damage dice per level, less the
    landing cell's `soft`, through hurt() (which may draw a nerve d10). A `Fell`: {from, to, levels, damage, prone,
    check, edge (the open air's name), level (the landing level's name), place, onto (the obstacle's name, when the
    fall hit one), cushioned}; the obstacle and the landing cell go in the trail (their `shoved` effects apply at the
    end of the turn, as for a slam).
    """
    start = position(c)
    if start is None or start not in (grid.get("open_cells") or ()):
        return
    below, n, obstacle, dest = fall_landing(start, c, scene, grid)
    edge = shown_entry(grid, start, traps_of(c))["name"]
    move_to(c, dest, grid)
    shoved_onto(trail, c, [below, dest] if obstacle else [dest])
    ck = Roll().die(dice.roll("fall_check", c)).stat(c, "AGI").extend(wet_term(c, "AGI"))
    check = {"roll": ck.total, "need": fall_dc(n), "ok": ck.total >= fall_dc(n), "parts": ck.parts}
    if not check["ok"] and apply(c, "prone", ev, dice=dice):
        given(ev, c, ["prone"], new_only=True)
    dmg = max(0, dice.roll("fall_damage", c, f"{n}d{FALL_DIE}") - soft_at(dest, grid))
    parts = [("blunt", dmg)] if dmg else []
    ev.emit(
        EV.Fell(
            who=fid(c),
            frm=tuple(start),
            to=tuple(dest),
            levels=n,
            damage=sum(amount for _, amount in defended(c, parts)[0]),
            prone=not check["ok"],
            check=check,
            edge=edge,
            level=level_name(level_of(dest, grid), grid),
            place=place_of(dest, grid),
            onto=shown_entry(grid, below, traps_of(c))["name"] if obstacle else None,
            cushioned=shown_entry(grid, dest, traps_of(c))["name"] if soft_at(dest, grid) else None,
        )
    )
    if parts:
        hurt(c, parts, dice, ev, cause="fall")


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
    if Q.landing(a):
        cells = land_cells(actor, target, chars, grid)
        dest = tuple(land) if land is not None and tuple(land) in cells else (cells[0] if cells else None)
        if dest is not None and dest != t_at:
            out += [(c, False) for c in covered(target, [dest])]
    if Q.drag(a):
        prev = drag_paths(actor, target, chars, grid, Q.drag(a))
        dest = (
            tuple(to) if to is not None and tuple(to) in prev else default_drag(actor, target, chars, grid, Q.drag(a))
        )
        if dest is not None:
            way = path_to(prev, dest)
            if foot(actor) > 1 or foot(target) > 1:
                out += [(c, False) for c in covered(target, [drag_shift(a_at, x, target) for x in way])]
            else:
                out += [(c, False) for c in [a_at, *way[:-1]]]
    if Q.push(a):
        way = push_way(a_at, target, Q.push(a), chars, grid, actor_cells=cells_of(actor))
        out += [(c, False) for c in covered(target, way.cells)]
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
    if a is None or t is None:
        return None
    if foot(actor) > 1 or foot(target) > 1 or any(foot(o) > 1 for o in chars):
        return _big_flank(cells_of(actor), cells_of(target), actor, target, chars=chars, sides=sides)
    if cell_dist(a, t) != 1:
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


FLANK_COS = (
    -0.7
)  # flanking with footprints: the ally's middle is at least about 135 degrees round the target from yours


def _big_flank(
    ac: Sequence[tuple], tc: Sequence[tuple], actor: dict, target: dict, *, chars: Sequence[dict], sides: dict | None
) -> dict | None:
    """flank_ally() when a footprint is bigger than a cell, with the actor on `ac` and the target on `tc`.

    An ally next to the target's footprint (cell_dist()) whose middle is on the far side of the target's middle from
    the actor's: the angle between the two is at least about 135 degrees (FLANK_COS), as the opposite cell and its two
    neighbours are for one cell.
    """
    if foot_dist(ac, tc, stairs=False) != 1:
        return None
    (tx, ty), (ax, ay) = _middle(tc), _middle(ac)
    va = (ax - tx, ay - ty)
    for o in chars:
        if o is actor or o is target or not on_grid(o) or not can_act(o) or fixed(o) or not allied(actor, o, sides):
            continue
        oc = cells_of(o)
        if foot_dist(oc, tc, stairs=False) != 1:
            continue
        ox, oy = _middle(oc)
        vo = (ox - tx, oy - ty)
        norm = math.hypot(*va) * math.hypot(*vo)
        if norm and (va[0] * vo[0] + va[1] * vo[1]) / norm <= FLANK_COS:
            return o
    return None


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


def drag_paths(  # noqa: PLR0912  the 1-cell search as it was, after the branch to the big one
    actor: dict, target: dict, chars: Sequence[dict], grid: dict | None = None, n: int = 1
) -> dict:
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
    if start is not None and position(target) is not None and (foot(actor) > 1 or foot(target) > 1):
        return _big_drag_paths(actor, target, chars, grid, n, out)
    if start is None or ((t := position(target)) is not None and link_adjacent(start, t, grid)):
        return out
    taken = {x for o in chars if o is not actor and o is not target and on_grid(o) for x in cells_of(o)}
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


def _big_drag_paths(  # noqa: PLR0917  drag_paths()'s arguments and the result it fills
    actor: dict, target: dict, chars: Sequence[dict], grid: dict, n: int, out: DragPaths
) -> DragPaths:
    """drag_paths() when a footprint is bigger than a cell: both squares step together, the same way each step.

    The actor's top-left goes up to `n` steps in 8 directions and the target keeps where it is beside them (it is
    moved by the same steps: drag_shift()); every cell either square newly covers is on the map, doesn't block and is
    nobody else's. No stairs, no corner cut. {actor's top-left: the one before it}, each way the first one found.
    """
    ac, tc = cells_of(actor), cells_of(target)
    if foot_dist(ac, tc, grid) == 1 and foot_dist(ac, tc, stairs=False) > 1:
        return out  # across a stair: they brace
    start, t0, na, nt = position(actor), position(target), foot(actor), foot(target)
    taken = {x for o in chars if o is not actor and o is not target and on_grid(o) for x in cells_of(o)}

    def free(x: tuple[int, int]) -> bool:
        return not blocking(grid, x) and x not in taken

    ways = {start: []}
    frontier = [start]
    for _ in range(n):
        nxt = []
        for p in frontier:
            d0 = (p[0] - start[0], p[1] - start[1])
            for dx, dy in DIRECTIONS.values():
                q = (p[0] + dx, p[1] + dy)
                if q in ways:
                    continue
                t = (t0[0] + d0[0] + dx, t0[1] + d0[1] + dy)
                if not all(free(x) for x in (*square(q, na), *square(t, nt))):
                    continue
                if (
                    dx
                    and dy
                    and (
                        all(blocking(grid, x) for x in _corners(p, dx, dy, na))
                        or all(blocking(grid, x) for x in _corners((t[0] - dx, t[1] - dy), dx, dy, nt))
                    )
                ):
                    continue
                ways[q] = [*ways[p], q]
                out[q] = p
                nxt.append(q)
        frontier = nxt
    out.ways = {q: w for q, w in ways.items() if w}
    return out


def drag_shift(actor_from: tuple[int, int], actor_to: tuple[int, int], target: dict) -> tuple[int, int]:
    """Where a dragged footprint bigger than a cell ends: moved as far, the same way, as the actor's top-left."""
    t = position(target)
    return t[0] + actor_to[0] - actor_from[0], t[1] + actor_to[1] - actor_from[1]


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


def land_cells(actor: dict, target: dict, chars: Sequence[dict], grid: dict | None = None) -> list:
    """The free cells a thrown defender can land on.

    The free cells a thrown defender can land on: next to the actor, first the one behind them (opposite the
    defender), then clockwise. None across a stair: the defender on the other end braces (link_adjacent()).
    """
    grid = grid or default_grid()
    a, t = position(actor), position(target)
    if a is not None and t is not None and (foot(actor) > 1 or foot(target) > 1):
        return _big_land_cells(actor, target, chars, grid)
    if a is None or t is None or link_adjacent(a, t, grid):
        return []
    k = ring_index(a[0] - t[0], a[1] - t[1])
    cells = [(a[0] + _RING[(k + i) % 8][0], a[1] + _RING[(k + i) % 8][1]) for i in range(8)]
    air = grid.get("open_cells") or ()  # thrown over the edge: they fall (fall())
    return [c for c in cells if (not blocking(grid, c) or c in air) and not occupant(c, chars, target)]


def _big_land_cells(actor: dict, target: dict, chars: Sequence[dict], grid: dict) -> list:
    """land_cells() when a footprint is bigger than a cell: the target's top-left cells whose square lands beside.

    Every top-left cell whose square is next to the actor's (not on it), free of others and standable (open air
    too), the one behind the actor first, then clockwise by the angle round the actor's middle.
    """
    ac, tc, k = cells_of(actor), cells_of(target), foot(target)
    if foot_dist(ac, tc, grid) == 1 and foot_dist(ac, tc, stairs=False) > 1:
        return []  # across a stair: they brace
    air = grid.get("open_cells") or ()
    (ax, ay), (tx, ty) = _middle(ac), _middle(tc)
    behind = math.atan2(ay - ty, ax - tx)
    xs, ys = [x for x, _ in ac], [y for _, y in ac]
    half = (k - 1) / 2
    own = set(ac)
    options = []
    for y in range(min(ys) - k, max(ys) + 2):
        for x in range(min(xs) - k, max(xs) + 2):
            sq = square((x, y), k)
            if own.intersection(sq) or foot_dist(sq, ac, stairs=False) != 1:
                continue
            if all((not blocking(grid, c) or c in air) and not occupant(c, chars, target) for c in sq):
                turn = (math.atan2(y + half - ay, x + half - ax) - behind) % (2 * math.pi)
                options.append((round(turn, 9), y, x))
    return [(x, y) for _, y, x in sorted(options)]


def throw_dist(actor: dict, target: dict, grid: dict | None = None) -> int | None:
    """shot_dist() between where `actor` and `target` stand (sight_pair()), None when one has no cell."""
    if not cells_of(actor) or not cells_of(target):
        return None
    return shot_dist(*sight_pair(actor, target, grid), grid)


def range_mod(weapon: dict, actor: dict, target: dict, grid: dict | None = None) -> int:
    """An object's to-hit modifier at the current distance.

    An object's to-hit modifier at the current distance: its `far` key from THROW_RANGE cells (taking
    precedence; across levels by shot_dist() on `grid`), else the one for the range word.
    """
    mods, d = weapon.get("range_mod", {}), throw_dist(actor, target, grid)
    if "far" in mods and d is not None and d >= THROW_RANGE:
        return mods["far"]
    return mods.get(band_between(actor, target, grid), 0)


def pass_out(c: dict, turns: int, ev: Events) -> bool:
    """Choked out: can't act for `turns` of their own turns; False (a `Resisted`) when immune to `unconscious`.

    Drops what they hold; the hold on them is over. The next cleanup() ends their clinches, and the pin with them,
    once (let_go()); the holder can clinch them again and follow up.
    """
    if refuse_immune(c, "unconscious", ev):  # a submission's knockout comes straight here, not through apply()
        return False
    s = st(c)
    s["conditions"]["unconscious"] = turns
    if s.get("holding"):
        ev.emit(EV.Dropped(who=fid(c), item=s["holding"]["name"]))
        drop_held(c)
    end_hold(c)
    ev.emit(EV.PassedOut(who=fid(c), turns=turns))
    return True


def restore_hp(c: dict, amount: int, ev: Events) -> None:
    """`amount` HP back for `c`, capped at the maximum (`Healed`); `BackUp` when it lifts a downed fighter over 0.

    Back in action, but `wounded` and the knockdown count stay. The `heal` step and a consumable's `use` share it.
    Each HP it gives back cleans a point of soil (soil.clean()).
    """
    s = st(c)
    was_down, before = s["hp"] <= 0, s["hp"]
    s["hp"] = min(s["max_hp"], s["hp"] + amount)
    SOIL.clean(s, s["hp"] - before, fid(c))  # fighter-soil: every HP back takes a point of soil off, never the dice
    ev.emit(EV.Healed(who=fid(c), amount=amount))
    if was_down and s["hp"] > 0:
        s["conditions"].pop("down", None)
        ev.emit(EV.BackUp(who=fid(c)))


def wake(c: dict, ev: Events, dice: D.Dice | None = None) -> None:
    """Back from unconscious (timer ran out or woken early): groggy (`dice` for the gear that resists a daze)."""
    if "unconscious" in st(c)["conditions"]:
        del st(c)["conditions"]["unconscious"]
        ev.emit(EV.WokeUp(who=fid(c)))
        apply(c, "dazed", ev, dice=dice)


def instances(c: dict, cond: str) -> list:
    """Remaining turns of each instance of a STACKING condition (a list; old sheets stored a bleeding int)."""
    v = st(c)["conditions"].get(cond)
    return [] if v is None else v if isinstance(v, list) else [v]


def bleeds(c: dict) -> list:
    """Remaining turns of each bleeding instance (instances(c, "bleeding"))."""
    return instances(c, "bleeding")


def refuse_immune(c: dict, cond: str, ev: Events) -> bool:
    """Whether `c` is immune to the condition `cond` (a `Resisted`, naming the piece if it was one)."""
    if cond in GEAR_UNSTOPPABLE or (src := immune_to(c, cond)) is None:
        return False
    ev.emit(EV.Resisted(who=fid(c), condition=cond, item=src.item))
    return True


def apply(c: dict, cond: str, ev: Events, turns: int | None = None, *, dice: D.Dice | None = None) -> bool:
    """Give `c` the condition for `turns` of their turns (default: the CONDITIONS table); False when none was given.

    Conditions that last until removed (prone, pinned, cornered, ...) ignore `turns`. `unconscious` knocks them out
    through pass_out() (event, dropped object, hold over), whatever inflicted it: a submission, an on_hit/on_crit, a
    hold's effects. `pinned` is not a condition that is stored: a hit that pins adds the relation (add_pin()). A
    STACKING condition adds an instance. The one place every source of a condition goes through, so it holds the
    CANCELS rule: giving `wet` puts a fire out, and a wet fighter who would catch fire is dried instead (False), and
    the immunities': refused before anything else happens (False, a `Resisted`). A resisting piece rolls its check
    with `dice` (False when kept off; without `dice` a resistance isn't rolled, so every rule passes its dice).
    """
    s = st(c)
    if cond == "pinned":  # a pin is a relation (add_pin()), made where the holder is known
        return True
    if refuse_immune(c, cond, ev) or (s.get("worn") and cond not in GEAR_UNSTOPPABLE and _gear_stop(c, cond, ev, dice)):
        return False
    default = CONDITIONS[cond][2]
    timer = default if default is None else (turns or default)
    if cond == "unconscious":  # knocked out by a hit: the same as being choked out
        if s["hp"] > 0:  # down (or dead) already says more
            pass_out(c, timer, ev)
        return True
    if (other := CANCELS.get(cond)) and other in s["conditions"]:
        remove_condition(c, other)
        ev.emit(EV.ConditionRemoved(who=fid(c), condition=other, cause="cancel"))
        if cond == "burning":  # the water wins: dried off, not alight
            return False
    if cond in STACKING:  # instances stack, each keeps its own timer
        s["conditions"][cond] = [*instances(c, cond), timer]
        return True
    if cond == "prone" and s.get("holding"):
        ev.emit(EV.Dropped(who=fid(c), item=s["holding"]["name"]))
        drop_held(c)
    s["conditions"][cond] = timer
    if cond == "winded":
        s["stamina"] = max(0, s["stamina"] - 2)
    return True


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


def apply_all(c: dict, entries: list, ev: Events, *, dice: D.Dice | None = None) -> list[str]:
    """Apply (condition, turns) pairs to `c`; returns the names of the conditions that were given.

    Apply (condition, turns) pairs to `c`: every entry of a STACKING kind is its own instance, any other condition
    is applied once (the longest of its timers), those first. Returns the condition names, in order, once each; one
    that was not given (a wet fighter who would burn) or was cancelled in the same batch is left out.
    """
    order, timers, stacked = [], {}, []
    for cond, turns in entries:
        if cond == "pinned" and fixed(c):  # a fixture is never pinned (apply() ignores it too)
            continue
        if cond in STACKING:
            stacked.append((cond, turns))
            continue
        if cond not in timers:
            order.append(cond)
            timers[cond] = turns
        else:
            default = CONDITIONS[cond][2] or 0
            timers[cond] = max(timers[cond] or default, turns or default) or None
    given_ = [cond for cond in order if apply(c, cond, ev, timers[cond], dice=dice)]
    for cond, turns in stacked:
        if apply(c, cond, ev, turns, dice=dice) and cond not in given_:
            given_.append(cond)
    return [cond for cond in given_ if cond not in CANCELS or cond in st(c)["conditions"]]


def remove_condition(c: dict, cond: str) -> bool:
    """Take the condition off `c` (the pin on them for `pinned`); whether they had it."""
    if cond == "pinned":
        had = pin_on(c) is not None
        release_pin(c)
        return had
    return st(c)["conditions"].pop(cond, "-") != "-"


def given(ev: Events, c: dict, conds: Iterable[str], *, new_only: bool = False) -> None:
    """The action gave `c` these conditions: a `ConditionApplied` each (`new_only`: not one they were just given)."""
    for cond in conds:
        if not (new_only and ev.has(EV.ConditionApplied, who=fid(c), condition=cond, cause="action")):
            ev.emit(EV.ConditionApplied(who=fid(c), condition=cond, cause="action"))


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
        "conditions": sorted([*s["conditions"], *(["pinned"] if pin_on(c) else [])]),
        "bleeding_stacks": len(bleeds(c)),
        **{f"{kind}_stacks": n for kind in STACKING[1:] if (n := len(instances(c, kind)))},  # only when there are some
        "holding": (s["holding"] or {}).get("name"),
        "range": reach_of(c),
        "position": s.get("position"),
        "died_at": s.get("died_at"),
        "pinned_by": pinned_by(c),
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
    aim: tuple[int, int] | None = None,
    content: int | None = None,
) -> str | None:
    """Why `actor` can't use `a` on `target` now (None = legal).

    `others` are the other sheets in the scene; `compel_target` is who a `compel: {target: "choose"}` action sends the
    defender after (checked only when given, so option listings don't need one). `to` is the cell the actor moves to
    first (the action is then judged from there, on copies), or the destination of a movement action (`move`); `then`
    the cell they move to after the action (then_problem(): only what the action can't change; the rest is judged after
    the roll); `sides` the fight's sides (zone of control), `grid` the map (default arena). `skip_base`: the checks that
    don't depend on where anyone stands were made already (base_problem()). `aim` is the cell an area action is aimed
    at (area_problem()); any other action refuses one. `content`: the index of what a `loot` takes from the container
    `obj`.
    """
    moving = to is not None and not Q.move(a) and not Q.drag(a) and tuple(to) != position(actor)
    if moving and (why := reach_problem(actor, to, full_scene(actor, target, others), grid, sides)):
        return why
    if Q.jumps(a) and (why := _jump_command_problem(a, actor, target, env, others, to, aim, sides, grid, skip_base)):
        return why
    if then is not None and (
        why := then_problem(a, actor, target, to, then, others=others, sides=sides, grid=grid, aim=aim)
    ):
        return why
    if moving:
        scene = full_scene(actor, target, others)
        copies = copy_fighters(scene, private=False)
        mirror = {id(c): x for c, x in zip(scene, copies, strict=True)}
        me = mirror[id(actor)]
        move_to(me, to, grid)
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
            aim=aim,
            content=content,
        )
    return (
        why_not_free(
            a, actor, target, env, obj, others=others, grid=grid, skip_base=skip_base, aim=aim, content=content
        )
        or _late_problem(a, actor, target, others, to=to, compel_target=compel_target, sides=sides, grid=grid)
        or compelled_block(a, actor, target, env, others, grid=grid)
    )


def _jump_command_problem(  # noqa: PLR0917  why_not_scene()'s arguments, passed on as they came
    a: dict,
    actor: dict,
    target: dict | None,
    env: set,
    others: Sequence[dict],
    to: tuple[int, int] | None,
    aim: tuple[int, int] | None,
    sides: dict | None,
    grid: dict | None,
    skip_base: bool,  # noqa: FBT001
) -> str | None:
    """why_not_scene() of a jump: the checks about the actor first (base_problem()), then jump_problem()."""
    grid = grid or default_grid()
    env = set(env) | set(grid.get("tags", ()))
    if not skip_base and (why := base_problem(a, actor, st(actor), env)):
        return why
    return jump_problem(actor, aim, full_scene(actor, target, others), grid, sides, to=to)


def full_scene(actor: dict, target: dict | None, others: Sequence[dict]) -> list:
    """Everyone in the scene once: the others, the target, the actor."""
    out, seen = [], set()
    for c in (*others, target, actor):
        if c is not None and id(c) not in seen:  # by identity, like `is`: a big scene stays linear
            seen.add(id(c))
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
    """A movement action (a dash, a disengage) needs somewhere to go.

    The cell given (`to`), or a default destination that gains ground (toward the target for a dash, away for a
    disengage). The steps' own check (`steps.place`).
    """
    c = S.Check(a, actor, target, others, grid or default_grid(), set(), sides=sides, to=to)
    return S.problem("late", c, only=("dash", "disengage"))


def base_problem(a: dict, actor: dict, s: dict, env: set) -> str | None:
    """The first checks of why_not_free(): the ones about the actor and the action only.

    Not a death action (it fires by itself), alive, awake, stamina, stance, then the requirements about the actor
    (type, tags, stats, conditions, the scene's tags, the hands). `env` has the map's tags in it already. The same
    answer from every cell the actor could walk to.
    """
    if a.get("trigger") == "death":
        return ONLY_DYING
    if why := _awake_problem(actor, s):
        return why
    if why := _stance_problem(a, actor, s):
        return why
    if a.get("charges") and charges_left(actor, a) <= 0:
        return NO_CHARGES
    return S.problem("actor", S.Check(a, actor, None, (), {}, env))


NO_CHARGES = "no charges left until a sleep"
ONLY_DYING = "only as it dies"  # why_not() of a death action (death-actions): it fires by itself
CHARGES_USED = "charges_used"  # the status key: {action id: charges spent since the last recharge}


def charges_left(c: dict, a: dict) -> int:
    """How many more times `c` can play `a` before a recharge (an action without `charges`: always 1 or more)."""
    if not a.get("charges"):
        return 1
    return a["charges"] - (st(c).get(CHARGES_USED) or {}).get(a["id"], 0)


def spend_charge(s: dict, a: dict) -> None:
    """One charge of `a` spent in the status `s` (an action without `charges`: nothing)."""
    if a.get("charges"):
        used = dict(s.get(CHARGES_USED) or {})
        used[a["id"]] = used.get(a["id"], 0) + 1
        s[CHARGES_USED] = used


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
    aim: tuple[int, int] | None = None,
    content: int | None = None,
) -> str | None:
    """Legality ignoring any compulsion the actor is under (from where the actor stands).

    `skip_base` leaves out base_problem(), for a caller that has checked it already (it doesn't depend on the cell).
    `aim`: the cell an area action is aimed at (area_problem()); any other action refuses one.
    """
    grid = grid or default_grid()
    if aim is not None and not Q.area(a) and not Q.jumps(a):
        return f"{a['id']} takes no aim"
    env = set(env) | set(grid.get("tags", ()))  # the scene's tags: --env and the map's own
    if not skip_base and (why := base_problem(a, actor, st(actor), env)):
        return why
    c = S.Check(a, actor, target, others, grid, env, obj, aim=aim, content=content)
    if why := S.problem("own", c):
        return why
    if a.get("target", "opponent") == "self":
        return None
    if Q.area(a):
        return area_problem(c)
    return _target_problem(c)


def _target_problem(c: S.Check) -> str | None:
    """why_not_free() for an action on a defender: there is one, alive, at the right range, of the right kind."""
    if c.target is None:
        return "needs a defender"
    if dead(c.target):
        return "defender is dead"
    if why := _range_problem(c):
        return why
    return S.problem("kind", c) or S.problem("conditions", c) or S.problem("hold", c)


def _range_problem(c: S.Check) -> str | None:
    """why_not_free(): the throw's range, the action's ranges, closing in, line of sight."""
    if why := S.problem("range_first", c):
        return why
    actor, target, grid = c.actor, c.target, c.grid
    r = band_between(actor, target, grid)
    if r not in c.a.get("range", RANGES):
        return f"wrong range ({r}; needs {'/'.join(c.a.get('range', RANGES))})"
    if r == "apart" and (why := S.problem("range_apart", c)):
        return why
    if r == "apart" and (why := sight_problem(c.a, actor, target, grid)):  # nobody is out of sight within reach
        return why
    return None


def compel_target_problem(a: dict, target: dict | None, compel_target: dict | None) -> str | None:
    """Why the --compel-target of a `choose` compulsion can't be the one, or None."""
    c = S.Check(a, {}, target, (), {}, set(), compel_target=compel_target)
    return S.problem("late", c, only=("compel",))


def _late_problem(
    a: dict,
    actor: dict,
    target: dict | None,
    others: Sequence[dict],
    *,
    to: tuple[int, int] | None,
    compel_target: dict | None,
    sides: dict | None,
    grid: dict | None,
) -> str | None:
    """why_not_scene(): what the movement steps, a drag and a compulsion's chosen target add."""
    c = S.Check(
        a, actor, target, others, grid or default_grid(), set(), sides=sides, to=to, compel_target=compel_target
    )
    return S.problem("late", c)


def sight_problem(a: dict, actor: dict, target: dict, grid: dict) -> str | None:
    """An opponent action used from 2 or more cells away needs line of sight to the defender.

    An opponent action used from 2 or more cells away needs line of sight to the defender (sees()), unless it
    is a movement action (it goes there) or a closing one (it steps in first).
    """
    pa, pt = cells_of(actor), cells_of(target)
    if not pa or not pt or foot_dist(pa, pt, grid) < APART or Q.move(a) or Q.closing(a):
        return None
    return None if sees(*sight_pair(actor, target, grid), grid) else f"can't see {target['name']}"


# --------------------------------------------------------------------------- jumps (obstacle-courses)

PRECISION_BASE = 2  # a precision check's DC (a jump's, an aimed area's): this, ...
PRECISION_PER_CELL = 2  # ... plus this per cell of the distance up to PRECISION_NEAR cells, ...
PRECISION_NEAR = 4
PRECISION_FAR_STEP = 6  # ... then one more per this many further cells
SPREAD_BASE = 1  # how far a missed precision check lands from the aim: this many cells, ...
SPREAD_FROM = 8  # ... up to this distance, ...
SPREAD_STEP = 8  # ... then one more per this many further cells


def precision_dc(d: int) -> int:
    """The precision check's DC at a distance of `d` cells (a jump's length, an aimed area's distance)."""
    return (
        PRECISION_BASE + PRECISION_PER_CELL * min(d, PRECISION_NEAR) + max(0, d - PRECISION_NEAR) // PRECISION_FAR_STEP
    )


def precision_spread(d: int) -> int:
    """How many cells from the aim a missed precision check may land, at a distance of `d` cells."""
    return SPREAD_BASE + max(0, d - SPREAD_FROM) // SPREAD_STEP


JUMP_DISTANCE_DC = 4  # the distance check's DC per cell of the jump's length, ...
JUMP_DISTANCE_BASE = 1  # ... plus this
JUMP_SHORT_PER = 2  # a missed distance check comes down a cell short per this many points missed (rounded up)
JUMP_DIE = 10  # the jump checks' die: a cell is in jumping reach while the distance check can still be met on it


def jump_terms(c: dict) -> list[list]:
    """The terms a jump check adds to its d10: AGI and a wet fighter's footing (a terrain check's modifiers)."""
    return Roll().stat(c, "AGI").extend(wet_term(c, "AGI")).parts


def jump_dcs(length: int) -> tuple[int, int]:
    """A jump of `length` cells: (the distance check's DC, the precision check's DC)."""
    return JUMP_DISTANCE_BASE + JUMP_DISTANCE_DC * length, precision_dc(length)


def jump_reach(c: dict) -> int:
    """The longest jump `c` can make: the largest length whose distance DC a d10 + their terms can still meet."""
    bonus = sum(v for _, v in jump_terms(c))
    return max(0, (JUMP_DIE + bonus - JUMP_DISTANCE_BASE) // JUMP_DISTANCE_DC)


def d10_chance(bonus: int, dc: int) -> float:
    """The chance a d10 + `bonus` meets `dc`."""
    return max(0, min(JUMP_DIE, JUMP_DIE + 1 + bonus - dc)) / JUMP_DIE


def jump_chances(c: dict, length: int) -> tuple[float, float]:
    """(the distance check's chance, the precision check's chance) of a jump of `length` cells by `c`."""
    bonus = sum(v for _, v in jump_terms(c))
    distance, precision = jump_dcs(length)
    return d10_chance(bonus, distance), d10_chance(bonus, precision)


def jump_line(takeoff: Sequence[int], aim: Sequence[int]) -> list:
    """The cells of a jump from `takeoff` to `aim`, both ends included (the line sees() walks between them)."""
    return [tuple(takeoff), *line_cells(tuple(takeoff), tuple(aim)), tuple(aim)]


def jump_takeoff(actor: dict, to: Sequence[int] | None) -> tuple[int, int] | None:
    """Where a jump leaves from: where the move before it (`to`) took the actor, else where they stand."""
    return tuple(to) if to is not None else position(actor)


def jump_left(actor: dict, to: Sequence[int] | None, scene: Sequence[dict], grid: dict, sides: dict | None) -> int:
    """The speed a jump may spend: speed() less what the move before it (`to`) costs."""
    left = speed(actor)
    start = position(actor)
    if to is not None and start is not None and tuple(to) != start:
        left -= reachable(actor, scene, grid, sides).get(tuple(to), left)
    return max(0, left)


def jump_problem(
    actor: dict,
    aim: Sequence[int] | None,
    scene: Sequence[dict],
    grid: dict | None = None,
    sides: dict | None = None,
    *,
    to: Sequence[int] | None = None,
    left: int | None = None,
) -> str | None:
    """Why `actor` can't jump to `aim` (after the move before it to `to`), or None.

    The aim, the actor's size and whether they can move (move_block()), then the landing cell (on the map, on the
    take-off's level, one a move can end on, free), zone of control as a move (caught at the start: one cell in the
    whole turn), the speed left after the move before, agility's reach, and the cells flown over (no wall, no
    diagonal squeeze between two blocking cells, no standing enemy). `left`: jump_left(), when the caller has it.
    """
    grid = grid or default_grid()
    if aim is None:
        return "needs a cell to aim at"
    if size_rank(actor) > SIZES.index("medium"):
        return "too big to jump"
    if why := move_block(actor, scene):
        return why if why == "not placed" else f"can't move: {why}"
    aim, start = tuple(aim), position(actor)
    takeoff = jump_takeoff(actor, to)
    pre = f"can't jump to {fmt_cell(aim, grid)}"
    if why := _jump_aim_problem(actor, aim, takeoff, scene, grid):
        return f"{pre}: {why}"
    if why := _jump_length_problem(actor, aim, takeoff, start, scene, grid, sides, to=to, left=left):
        return f"{pre}: {why}"
    return _jump_line_problem(actor, jump_line(takeoff, aim), scene, grid, sides, pre=pre)


def _jump_length_problem(  # noqa: PLR0917  jump_problem()'s own values, passed on
    actor: dict,
    aim: tuple[int, int],
    takeoff: tuple[int, int],
    start: tuple[int, int],
    scene: Sequence[dict],
    grid: dict,
    sides: dict | None,
    *,
    to: Sequence[int] | None,
    left: int | None,
) -> str | None:
    """jump_problem()'s length: zone of control as a move, the speed left, agility's reach."""
    length = cell_dist(takeoff, aim)
    near = enemies_adjacent(actor, scene, sides)
    if near and (takeoff != start or length > 1):
        return f"next to {near[0]['name']}, one step only"
    if length > (jump_left(actor, to, scene, grid, sides) if left is None else left):
        return "too far"
    return "too far to jump" if length > jump_reach(actor) else None


def _jump_aim_problem(
    actor: dict, aim: tuple[int, int], takeoff: tuple[int, int], scene: Sequence[dict], grid: dict
) -> str | None:
    """jump_problem()'s landing cell: on the map, on the take-off's level, not take-off, standable and free (or air)."""
    if aim not in grid["cells"]:
        return "off the map"
    if level_of(aim, grid) != level_of(takeoff, grid):
        return "another level"
    if aim == takeoff:
        return "the jump needs another cell to land on"
    if aim in (grid.get("open_cells") or ()):
        return None  # a drop: down from there (jump())
    if blocking(grid, aim):
        return "blocked"
    o = occupant(aim, scene, actor)
    return f"taken by {o['name']}" if o else None


def _jump_line_problem(
    actor: dict, line: Sequence[tuple], scene: Sequence[dict], grid: dict, sides: dict | None, *, pre: str
) -> str | None:
    """jump_problem()'s cells flown over: a wall, a squeeze between two blocking cells, a standing enemy."""
    air = grid.get("open_cells") or ()
    for p, q in itertools.pairwise(line):
        if _jump_cut(grid, p, q):
            return f"{pre}: a wall in the way"
    for x in line[1:-1]:
        if x not in grid["cells"] or (blocking(grid, x) and not crossable(grid, x) and x not in air):
            return f"{pre}: a wall in the way"
        o = occupant(x, scene, actor)
        if o is not None and can_act(o) and not allied(actor, o, sides):
            return f"{pre}: {o['name']} in the way"
    return None


def jump_cells(
    actor: dict,
    scene: Sequence[dict],
    grid: dict | None = None,
    sides: dict | None = None,
    *,
    to: Sequence[int] | None = None,
    over: Collection[tuple[int, int]] | None = None,
) -> set:
    """The cells `actor` can jump to (after the move before it to `to`): jump_problem() accepts each.

    `over`: only the jumps that fly over one of these cells (the AI's: jump_over()).
    """
    grid = grid or default_grid()
    takeoff = jump_takeoff(actor, to)
    if takeoff is None or move_block(actor, scene) or size_rank(actor) > SIZES.index("medium"):
        return set()
    left = jump_left(actor, to, scene, grid, sides)
    n = min(jump_reach(actor), left)
    x0, y0 = takeoff
    return {
        cell
        for dx in range(-n, n + 1)
        for dy in range(-n, n + 1)
        if (dx or dy)
        and (cell := (x0 + dx, y0 + dy)) in grid["cells"]
        and (over is None or any(x in over for x in line_cells(takeoff, cell)))
        and not jump_problem(actor, cell, scene, grid, sides, to=to, left=left)
    }


_JUMP_OVER: dict = {}  # id(grid) -> (grid, jump_over())


def jump_over(grid: dict) -> frozenset:
    """The cells a jump is worth making over, for the AI: jump_gaps() and the crossable obstacles (cached per map)."""
    hit = _JUMP_OVER.get(id(grid))
    if hit is not None and hit[0] is grid:
        return hit[1]
    out = jump_gaps(grid) | frozenset(c for c, e in grid["cells"].items() if e["cross"])
    if len(_JUMP_OVER) >= JUMP_LINKS:
        _JUMP_OVER.clear()
    _JUMP_OVER[id(grid)] = (grid, out)
    return out


def _short_cell(line: Sequence[tuple], k: int, actor: dict, scene: Sequence[dict], grid: dict) -> tuple:
    """Where a jump `k` cells along `line` comes down: (that cell or the one before it, the obstacle it hit or None).

    A taken cell or a crossable obstacle short of the aim sends them down on the cell before it (take-off: they stay).
    """
    cell = line[k]
    if k < len(line) - 1 and (crossable(grid, cell) or occupant(cell, scene, actor)):
        return line[k - 1], (cell if crossable(grid, cell) else None)
    return cell, None


def scatter_cells(cell: Sequence[int], takeoff: Sequence[int], actor: dict, scene: Sequence[dict], grid: dict) -> list:
    """Where a jump off target may land round `cell`: its neighbours on its level, no wall or obstacle, free.

    Open air and cells with effects count (that is the danger); the take-off cell doesn't. In _neighbours() order.
    """
    air = grid.get("open_cells") or ()
    return [
        x
        for x in _neighbours(tuple(cell))
        if x in grid["cells"]
        and (x in air or not blocking(grid, x))
        and x != tuple(takeoff)
        and not occupant(x, scene, actor)
    ]


def _short_by(total: int, dc: int, length: int) -> int:
    """How many cells short a distance check of `total` against `dc` comes down (never less than one cell out)."""
    if total >= dc:
        return 0
    return min(length - 1, -(-(dc - total) // JUMP_SHORT_PER))


def jump_landings(actor: dict, aim: Sequence[int], scene: Sequence[dict], grid: dict) -> list[tuple]:
    """Every way a jump of `actor` from where they stand to `aim` can end: (cell, chance, short, scattered).

    The expectation's view of jump(): each face of the distance die, then the precision check met or each scatter
    cell. A drop (open air aimed at) comes down there for sure. Draws no dice.
    """
    if tuple(aim) in (grid.get("open_cells") or ()):
        return [(tuple(aim), 1.0, 0, False)]
    takeoff = position(actor)
    line = jump_line(takeoff, aim)
    length = len(line) - 1
    bonus = sum(v for _, v in jump_terms(actor))
    ddc, pdc = jump_dcs(length)
    p_prec = d10_chance(bonus, pdc)
    out: dict[tuple, float] = {}
    standing = [c for c in scene if on_grid(c)]  # occupant() looks at no one else: the faces share the scan
    scatters: dict[tuple, list] = {}  # scatter_cells() by the cell reached: most faces reach the same few
    for face in range(1, JUMP_DIE + 1):
        short = _short_by(face + bonus, ddc, length)
        reached, _ = _short_cell(line, length - short, actor, standing, grid)
        gone = length - line.index(reached)
        out[reached, gone, False] = out.get((reached, gone, False), 0.0) + p_prec / JUMP_DIE
        if reached not in scatters:
            scatters[reached] = scatter_cells(reached, takeoff, actor, standing, grid)
        cands = scatters[reached]
        for x in cands or [reached]:
            key = (x, gone, bool(cands))
            out[key] = out.get(key, 0.0) + (1 - p_prec) / JUMP_DIE / max(1, len(cands))
    return [(cell, p, short, scattered) for (cell, short, scattered), p in out.items() if p > 0]


def jump(actor: dict, aim: Sequence[int] | None, ctx: S.StepCtx) -> None:
    """The jump step's play: the two checks, where they come down, a `Jump`, then the landing (entered, or a fall).

    Dice: `jump_distance`, `jump_precision`, then `jump_scatter` when the precision check fails with two or more
    cells to land on; none for a drop (aimed at open air: _jump_down()). The cells flown over apply nothing. A
    landing in open air falls (fall(): its dice after the jump's) and loses the move after it; a landing cell's
    `enter` effect that stops them ends the turn there.
    """
    grid, dice, ev, scene, trail = ctx.grid, ctx.dice, ctx.ev, ctx.scene, ctx.trail
    takeoff = position(actor)
    if takeoff is None or aim is None:
        return
    line = jump_line(takeoff, aim)
    length = len(line) - 1
    if tuple(aim) in (grid.get("open_cells") or ()):
        _jump_down(actor, tuple(takeoff), tuple(aim), length, ctx)
        return
    terms = jump_terms(actor)
    ddc, pdc = jump_dcs(length)
    dk = Roll().die(dice.roll("jump_distance", actor)).extend(terms)
    reached, obstacle = _short_cell(line, length - _short_by(dk.total, ddc, length), actor, scene, grid)
    pk = Roll().die(dice.roll("jump_precision", actor)).extend(terms)
    landed, scattered = reached, False
    if pk.total < pdc and (cands := scatter_cells(reached, takeoff, actor, scene, grid)):
        pick = dice.roll("jump_scatter", actor, f"1d{len(cands)}") if len(cands) > 1 else 1
        landed, scattered = cands[pick - 1], True
    if obstacle is not None:
        shoved_onto(trail, actor, [obstacle])  # came down on the table: its `shoved` effects at the end of the turn
    fell = landed in (grid.get("open_cells") or ())
    ev.scratch["jump_split"] = len(trail["enter"])
    ev.emit(
        EV.Jump(
            actor=fid(actor),
            origin=tuple(takeoff),
            aim=tuple(aim),
            landed=tuple(landed),
            length=length,
            short=length - line.index(reached),
            scattered=scattered,
            fell=fell,
            distance={"roll": dk.total, "need": ddc, "ok": dk.total >= ddc, "parts": dk.parts},
            precision={"roll": pk.total, "need": pdc, "ok": pk.total >= pdc, "parts": pk.parts},
        )
    )
    if landed == takeoff:
        return
    if fell:
        move_to(actor, landed, grid)
        fall(actor, scene=scene, grid=grid, trail=trail, dice=dice, ev=ev)
        trail["then"] = None  # down off the roof: no move after it
        return
    if stop := enter_cell(actor, landed, grid, trail, dice=dice, ev=ev, during="action"):
        interrupt(ev, actor, stop)


LEVEL_WORDS = ("no level", "one level", "two levels", "three levels", "four levels")


def drop_words(cell: Sequence[int], c: dict, chars: Sequence[dict], grid: dict) -> str:
    """A drop from the open air on `cell`, for the details: "drop: falls one level, 1d6, prone unless AGI against 8"."""
    _, n, _, _ = fall_landing(cell, c, chars, grid)
    levels = LEVEL_WORDS[n] if n < len(LEVEL_WORDS) else f"{n} levels"
    return f"drop: falls {levels}, {n}d{FALL_DIE}, prone unless AGI against {fall_dc(n)}"


def _jump_down(actor: dict, takeoff: tuple[int, int], aim: tuple[int, int], length: int, ctx: S.StepCtx) -> None:
    """jump() aimed at open air: no checks, a `Jump` (drop), then the fall from the aim; no move after it."""
    ctx.ev.scratch["jump_split"] = len(ctx.trail["enter"])
    ctx.ev.emit(
        EV.Jump(
            actor=fid(actor),
            origin=takeoff,
            aim=aim,
            landed=aim,
            length=length,
            short=0,
            scattered=False,
            fell=True,
            distance=None,
            precision=None,
            drop=True,
        )
    )
    move_to(actor, aim, ctx.grid)
    fall(actor, scene=ctx.scene, grid=ctx.grid, trail=ctx.trail, dice=ctx.dice, ev=ctx.ev)
    ctx.trail["then"] = None  # down into the pit: no move after it


# --------------------------------------------------------------------------- areas (area-actions)

CONE_SPREAD = 45.0  # degrees: a cone keeps the cells this close to the aimed direction, either side
ANGLE_SLACK = 1e-9  # a cell exactly on the cone's edge is in it


def area_origin(actor: dict, a: dict, aim: Sequence[int] | None) -> tuple | None:
    """Where an area action's area comes from: the aimed cell for a burst, else the actor's cell nearest the aim.

    For `around` (no aim) the actor's own cell (its top-left for a big one); None when the actor isn't placed.
    """
    spec = Q.area(a)
    mine = cells_of(actor)
    if spec is None or not mine:
        return None
    if spec["shape"] == "burst":
        return tuple(aim) if aim is not None else None
    if aim is None or len(mine) == 1:
        return mine[0]
    return min(mine, key=lambda c: (cell_dist(c, tuple(aim)), c[1], c[0]))


def area_cells(
    actor: dict, a: dict, aim: Sequence[int] | None, grid: dict | None = None, *, dying: bool = False
) -> tuple:
    """The cells an area action of `actor` aimed at `aim` covers, in reading order (() when it can't be made).

    Chebyshev distance on the origin's level; a cell is kept only when the area's origin sees it (line of effect:
    walls stop an area, fighters and objects don't), and never a blocking cell (nobody stands there) or one of the
    actor's own. See the `area-actions` spec for the four shapes. `dying`: a death action's `around` (death-actions),
    from the cells `actor` died on (death_cells()), those cells included.
    """
    grid = grid or default_grid()
    spec = Q.area(a)
    origin = death_origin(actor) if dying else area_origin(actor, a, aim)
    if spec is None or origin is None:
        return ()
    shape, n = spec["shape"], spec["size"]
    mine = set() if dying else set(cells_of(actor))
    if shape == "line":
        got = _line_area(origin, tuple(aim), n, mine, grid)
    else:
        own = death_cells(actor) if dying else mine
        centres = sorted(own) if shape == "around" else [origin]  # around: within size of any of the actor's cells
        z = level_of(origin, grid)
        got = {
            c
            for cx, cy in centres
            for y in range(cy - n, cy + n + 1)
            for x in range(cx - n, cx + n + 1)
            if _area_cell(c := (x, y), mine, z, grid)
            and (shape != "cone" or _in_cone(origin, tuple(aim), c))
            and any(sees(o, c, grid) for o in centres)
        }
    return tuple(sorted(got, key=lambda c: (c[1], c[0])))


def death_cells(c: dict) -> tuple:
    """The cells a dead `c` lies on (death-actions): their own, else their footprint at `died_at`, else ()."""
    if mine := cells_of(c):
        return mine
    at = st(c).get("died_at")
    if not at:
        return ()
    n = FOOTPRINT.get(c.get("size") or "medium", 1)
    return square((at[0], at[1]), n)


def death_origin(c: dict) -> tuple | None:
    """A death action's origin: the top-left cell the dead `c` lies on (death_cells()), None without one."""
    mine = death_cells(c)
    return mine[0] if mine else None


def _area_cell(c: tuple[int, int], mine: Collection, z: int, grid: dict) -> bool:
    """`c` may be in an area: on the map and the origin's level `z`, not blocking, not one of the actor's cells."""
    return c not in mine and c in grid["cells"] and not blocking(grid, c) and level_of(c, grid) == z


def _in_cone(origin: tuple[int, int], aim: tuple[int, int], c: tuple[int, int]) -> bool:
    """`c` lies within CONE_SPREAD degrees of the direction from `origin` to `aim` (not on the origin itself)."""
    ax, ay = aim[0] - origin[0], aim[1] - origin[1]
    cx, cy = c[0] - origin[0], c[1] - origin[1]
    if (not ax and not ay) or (not cx and not cy):
        return False
    cos = (ax * cx + ay * cy) / (math.hypot(ax, ay) * math.hypot(cx, cy))
    return math.degrees(math.acos(max(-1.0, min(1.0, cos)))) <= CONE_SPREAD + ANGLE_SLACK


def _line_area(origin: tuple[int, int], aim: tuple[int, int], n: int, mine: set, grid: dict) -> set:
    """A line's cells: the first `n` of the walk from `origin` toward `aim` (and on past it), the actor's skipped.

    The walk is the one sees() uses (line_cells()), carried on beyond the aimed cell when it is nearer than `n`; it
    stops before the first blocking or opaque cell, or the edge of the map, or the origin's level.
    """
    dx, dy = aim[0] - origin[0], aim[1] - origin[1]
    if not dx and not dy:
        return set()
    k = max(1, -(-(n + len(mine)) // max(abs(dx), abs(dy))))  # far enough along to cover n cells
    far = (origin[0] + dx * k, origin[1] + dy * k)
    z = level_of(origin, grid)
    out: set = set()
    count = 0
    for c in [*line_cells(origin, far), far]:
        if c in mine:
            continue
        if c not in grid["cells"] or blocking(grid, c) or opaque(grid, c) or level_of(c, grid) != z:
            break
        out.add(c)
        count += 1
        if count >= n:
            break
    return out


def aimed_area(a: dict) -> bool:
    """`a` is an area aimed at a cell (a burst): the one kind that draws a precision check."""
    spec = Q.area(a)
    return spec is not None and spec["shape"] == "burst"


def aim_distance(actor: dict, aim: Sequence[int]) -> int:
    """The distance in cells from the actor's nearest cell to `aim` (0 when the actor isn't placed)."""
    mine = cells_of(actor)
    return min(cell_dist(x, tuple(aim)) for x in mine) if mine else 0


def area_precision_terms(actor: dict, a: dict, held: dict | None) -> list[list]:
    """The terms an aimed area's precision check adds to its d10: the attack stat, the action's and the weapon's.

    `held`: the object the action is made with (the one held), whose `precision` counts too.
    """
    r = Roll().stat(actor, Q.attack(a)).add("precision", a.get("precision", 0))
    if held is not None:
        r.add(f"{held['name']} precision", held.get("precision", 0))
    return r.parts


def area_precision_odds(actor: dict, a: dict, aim: Sequence[int], held: dict | None) -> tuple[float, int, int]:
    """An aimed area at `aim`: (the chance its precision check is met, the check's DC, the spread on a miss)."""
    d = aim_distance(actor, aim)
    dc = precision_dc(d)
    bonus = sum(v for _, v in area_precision_terms(actor, a, held))
    return d10_chance(bonus, dc), dc, precision_spread(d)


def area_scatter_cells(aim: Sequence[int], n: int, grid: dict) -> list:
    """Where an aimed area off the mark may land: the cells within `n` of `aim` (not it).

    On the map, on its level, not blocking; in reading order (row, then column). Who stands there doesn't matter.
    """
    x0, y0 = aim = tuple(aim)
    z = level_of(aim, grid)
    return [
        c
        for y in range(y0 - n, y0 + n + 1)
        for x in range(x0 - n, x0 + n + 1)
        if (c := (x, y)) != aim and c in grid["cells"] and not blocking(grid, c) and level_of(c, grid) == z
    ]


def _area_land(ctx: S.StepCtx, aim: tuple | None) -> tuple[tuple | None, dict | None]:
    """Where an area aimed at `aim` comes down: (the landing cell, the precision check's record or None).

    A burst draws `area_precision` (area_precision_terms() against precision_dc() of the distance); met, it lands on
    the aim; failed, `area_scatter` picks among area_scatter_cells() within precision_spread() (drawn only with two
    or more; none: the aim stands). Any other shape, or no aim: the aim, no check.
    """
    if aim is None or not aimed_area(ctx.a) or not cells_of(ctx.actor):
        return aim, None
    actor, dice = ctx.actor, ctx.dice
    _, dc, n = area_precision_odds(actor, ctx.a, aim, ctx.held)
    pk = Roll().die(dice.roll("area_precision", actor)).extend(area_precision_terms(actor, ctx.a, ctx.held))
    ok = pk.total >= dc
    check = {"roll": pk.total, "need": dc, "ok": ok, "parts": pk.parts}
    if ok:
        return aim, check
    cands = area_scatter_cells(aim, n, ctx.grid)
    if not cands:
        return aim, check
    pick = dice.roll("area_scatter", actor, f"1d{len(cands)}") if len(cands) > 1 else 1
    return cands[pick - 1], check


def caught_in(actor: dict, cells: Iterable[tuple[int, int]], origin: tuple | None, scene: Sequence[dict]) -> list:
    """Who an area over `cells` catches: everyone in `scene` but the actor whose footprint meets them, once each.

    The living and placed only (the down too: they lie there; fixtures too); nearest `origin` first, then by
    top-left cell (row, then column): the order of the defense rolls, the steps and the events.
    """
    cells = set(cells)
    out = [c for c in scene if c is not actor and not dead(c) and cells.intersection(cells_of(c))]
    o = tuple(origin) if origin is not None else None

    def key(c: dict) -> tuple:
        p = position(c)
        near = min(cell_dist(o, x) for x in cells_of(c)) if o is not None else 0
        return near, p[1], p[0]

    return sorted(out, key=key)


def caught(state: FightState, command: Command) -> list[str]:
    """The ids of whom `command`'s area action would catch on `state` as everyone stands now ([] for no area)."""
    scene, actor, _ = _command_scene(state, command, copy_it=False)
    a = _command_action(actor, command)
    if not Q.area(a):
        return []
    cells = area_cells(actor, a, command.aim, scene.grid)
    return [fid(c) for c in caught_in(actor, cells, area_origin(actor, a, command.aim), scene.fighters)]


def area_problem(c: S.Check) -> str | None:
    """why_not_free() of an area action: its aim (or none for `around`), then whether anyone is in the area."""
    actor, aim, grid = c.actor, c.aim, c.grid
    if not cells_of(actor):
        return "actor is not on the map"
    if why := _aim_problem(c.a, actor, aim, grid):
        return why
    cells = area_cells(actor, c.a, aim, grid)
    if not caught_in(actor, cells, area_origin(actor, c.a, aim), full_scene(actor, None, c.others)):
        return "nobody in the area"
    return None


def _aim_problem(a: dict, actor: dict, aim: Sequence[int] | None, grid: dict) -> str | None:
    """area_problem()'s aim: none for an around; else one on the map, a burst's within reach and sight, not on you."""
    spec, mine = Q.area(a), cells_of(actor)
    if spec["shape"] == "around":
        return f"{a['id']} takes no aim" if aim is not None else None
    if aim is None:
        return "needs a cell to aim at"
    aim = tuple(aim)
    reason = None
    if aim not in grid["cells"]:
        reason = "can't aim off the map"
    elif spec["shape"] != "burst":
        reason = "aim away from yourself" if aim in mine else None
    elif min(cell_dist(x, aim) for x in mine) > spec["aim_range"]:
        reason = "too far to aim"
    elif not any(sees(x, aim, grid) for x in mine):
        reason = "can't see where to aim"
    return reason


_ONE_TARGET: dict[int, tuple[dict, dict]] = {}  # id(area action) -> (it, its one-target copy): one_target()'s cache
_BARE: dict[int, tuple[dict, dict]] = {}  # id(area action) -> (it, its copy with nothing of the actor's): bare_target()
ACTOR_STEPS = schema.ACTOR_STEPS  # what an area does to its actor (and conditions on self)


def one_target(a: dict) -> dict:
    """An area action as the same action on one defender (no area, any range): what it does to each one caught.

    The AI's and the expectations' view of an area: its worth is the sum of this action's on each one caught. Cached
    by identity (Q.plan() caches the copy's steps the same way); an action that isn't an area is itself.
    """
    if not Q.area(a):
        return a
    hit = _ONE_TARGET.get(id(a))
    if hit is None or hit[0] is not a:
        one = {k: v for k, v in a.items() if k != "area"} | {"target": "opponent"}
        hit = _ONE_TARGET[id(a)] = (a, one)
    return hit[1]


def bare_target(a: dict) -> dict:
    """one_target() without what the action costs or does to its actor.

    An area's share for each one caught after the first: the cost, the actor's own steps and the thrown object count
    once.
    """
    if not Q.area(a):
        return a
    hit = _BARE.get(id(a))
    if hit is None or hit[0] is not a:
        one = dict(one_target(a), cost=0)
        for name in Q.LISTS:
            if name in one:
                one[name] = [p for p in one[name] if p["step"] not in ACTOR_STEPS and p.get("on", "target") != "self"]
        hit = _BARE[id(a)] = (a, one)
    return hit[1]


_ONE_HIT: dict[int, tuple[dict, dict]] = {}  # id(action of several hits) -> (it, its one-hit copy): one_hit()'s cache
_LATER_HIT: dict[int, tuple[dict, dict]] = {}  # ... -> (it, a later hit of it): later_hit()'s cache


def one_hit(a: dict) -> dict:
    """An action of several hits as one hit of it (no `hits`, no `spread`); any other action is itself.

    What the first hit does (the cost and the actor's own steps with it), for the expectations. Cached by identity, as
    one_target() is.
    """
    if Q.hits(a) <= 1:
        return a
    hit = _ONE_HIT.get(id(a))
    if hit is None or hit[0] is not a:
        hit = _ONE_HIT[id(a)] = (a, {k: v for k, v in a.items() if k not in {"hits", "spread"}})
    return hit[1]


def later_hit(a: dict) -> dict:
    """one_hit() without the cost and the actor's own steps: what each hit after the first adds."""
    if Q.hits(a) <= 1:
        return a
    hit = _LATER_HIT.get(id(a))
    if hit is None or hit[0] is not a:
        one = dict(one_hit(a), cost=0)
        for name in Q.LISTS:
            if name in one:
                one[name] = [p for p in one[name] if p["step"] not in ACTOR_STEPS and p.get("on", "target") != "self"]
        hit = _LATER_HIT[id(a)] = (a, one)
    return hit[1]


def area_cover(origin: tuple[int, int], target: dict, grid: dict) -> tuple:
    """The cover `target` has against an area from `origin` (cover_at() from their nearest cell), as for a shot."""
    cell = min(cells_of(target), key=lambda x: (cell_dist(origin, x), x[1], x[0]))
    if cell_dist(origin, cell) < APART:
        return 0, None
    return cover_at(origin, cell, grid)


def area_dark(origin: tuple[int, int], target: dict, grid: dict) -> int:
    """The darkness `target` has against an area from `origin`: dark_at() of their cell when 2+ cells away."""
    cell = min(cells_of(target), key=lambda x: (cell_dist(origin, x), x[1], x[0]))
    return dark_at(cell, grid) if cell_dist(origin, cell) >= APART else 0


def area_height(origin: tuple[int, int], target: dict, grid: dict) -> int:
    """high_ground_at() from `origin` to `target`'s nearest cell: + when the area comes from above."""
    cell = min(cells_of(target), key=lambda x: (cell_dist(origin, x), x[1], x[0]))
    return high_ground_at(origin, cell, grid)


# --------------------------------------------------------------------------- compulsion

# a character who wants to yield is compelled (by nobody) to get away: out of the clinch, out of reach, gone
YIELD_COMPEL = {
    "actions": ["break_free", "back_off", "flee"],
    "turns": 3,
    "fallback": "free",
    "resist": {"stat": "NRV", "dc": 9},
}
PLACEHOLDER_OBJ = {"name": "object", "tags": []}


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
    return target is not None and fid(target) == comp["target"]  # an area has no target: never the forced one


def can_comply(actor: dict, env: set, scene: Sequence[dict], grid: dict | None = None) -> bool:
    """Some action the actor is compelled to use is legal now, on someone in `scene`.

    Some action the actor is compelled to use is legal now, on someone in `scene` (pick-ups are checked
    against a placeholder object).
    """
    comp = compulsion(actor)
    for a in all_actions(actor):
        if a.get("target", "opponent") in ("self", "area"):  # an area names nobody (an aimed one: not without an aim)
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


def new_compulsion(actor: dict, a: dict, compel_target: dict | None) -> dict:
    """The compulsion a landed compel action `a` of `actor` puts on its defender (what compel() copies onto them)."""
    spec = Q.compel(a)
    forced_c = {"free": None, "actor": actor, "choose": compel_target}[spec["target"]]
    forced = fid(forced_c) if forced_c else None
    return {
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


def compel(actor: dict, target: dict, a: dict, compel_target: dict | None, ev: Events) -> None:
    """A compel action landed: the defender must use what it asks for on their next `turns` turns.

    Copied onto their sheet (current_status["compelled"]) because their turns can't see the action; independent of the
    compeller from now on. A new compulsion replaces the old one.
    """
    comp = new_compulsion(actor, a, compel_target)
    turns = Q.compel(a)["turns"]
    st(target)["compelled"] = comp
    st(target)["conditions"]["compelled"] = turns
    ev.emit(EV.Compelled(who=fid(target), by=fid(actor), what=compel_what(comp), target=comp["target"], turns=turns))


def freezes(c: dict) -> bool:
    """A passive fighter (the sheet's `attitude`), cornered or pinned and willing to yield: a hit makes them yield.

    The rules read the sheet's attitude only; a fight's override (the sides screen, a scenario entry) shapes the AI's
    picks and nothing else.
    """
    return (
        c.get("attitude") == "passive" and c.get("willing_to_yield", True) and (has(c, "cornered") or has(c, "pinned"))
    )


def provoked_by(c: dict) -> list[str]:
    """The ids of the fighters who made a rolled attack on `c` this fight, in the order they first did (ai-attitudes).

    A status key the rules add to (provoke()) and never clear; absent until the first attack, so a fresh status and an
    older `fight.state` read as nobody.
    """
    return st(c).get("provoked_by") or []


def provoke(actor: dict, target: dict, a: dict) -> None:
    """A rolled action `a` of `actor` on `target`, hit or miss: `actor` joins `target`'s `provoked_by` (no repeats).

    A fixture (a trap, a turret) is never a grudge, nor is getting away (break free, back off, run for it: the
    YIELD_COMPEL actions), and nobody provokes themselves.
    """
    if fixed(actor) or actor is target or a.get("id") in YIELD_COMPEL["actions"]:
        return
    i, got = fid(actor), provoked_by(target)
    if i not in got:
        st(target)["provoked_by"] = [*got, i]


def want_to_yield(c: dict, ev: Events) -> None:
    """Failed nerve: `WantsToYield`, and a YIELD_COMPEL compulsion.

    Failed nerve: `WantsToYield`, and a YIELD_COMPEL compulsion to break free, back off or flee
    (replacing any other compulsion). Characters with willing_to_yield false never get here.
    """
    ev.emit(EV.WantsToYield(who=fid(c)))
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
        "yield": True,  # calming down from it is `Steadied`, not `ShookOff`
    }
    st(c)["conditions"]["compelled"] = YIELD_COMPEL["turns"]


def flee(actor: dict, others: Sequence[dict], ev: Events) -> None:
    """A flee action landed: the actor gets away.

    Everyone in the scene ends up apart from them (they leave the grid), nobody stays compelled to go after them, and
    their own compulsion is over. Callers take them out of the fight (`Fled`).
    """
    leave_grid(actor)
    for o in others:
        if o is not actor:
            forget_target(o, fid(actor))
    end_compulsion(actor)
    ev.emit(EV.Fled(who=fid(actor)))


def resist_compulsion(c: dict, ev: Events, dice: D.Dice) -> None:
    """End of a compelled character's turn: the roll to shake the compulsion off.

    End of a compelled character's turn, after the timers ticked: d10 + resist.stat vs resist.dc, a success
    ends the compulsion early (`ShookOff`, or `Steadied` for wanting to yield).
    """
    comp = compulsion(c)
    res = (comp or {}).get("resist")
    if not res or dead(c):
        return
    ck = Roll().die(dice.roll("resist", c)).stat(c, res.get("stat", "NRV"))
    r = ck.total
    needed = res.get("dc", NERVE_DC)
    steady = bool(comp.get("yield"))  # steadying their nerve, not resisting someone
    ev.emit(
        EV.Checked(
            who=fid(c),
            check="steady" if steady else "resist",
            roll=EV.RollTotal.of(ck),
            needed=needed,
            passed=r >= needed,
        )
    )
    if r >= needed:
        end_compulsion(c)
        ev.emit(EV.Steadied(who=fid(c), cause="resist") if steady else EV.ShookOff(who=fid(c), cause="resist"))


# --------------------------------------------------------------------------- resolution


def start_turn(c: dict) -> None:
    """The start of `c`'s turn: stances dropped, +1 stamina unless winded."""
    s = st(c)
    s["conditions"].pop("guarding", None)
    s["conditions"].pop("bracing", None)
    if "winded" not in s["conditions"]:
        s["stamina"] = min(s["max_stamina"], s["stamina"] + 1)


def end_turn(c: dict, ev: Events, fresh: Collection[str] = (), dice: D.Dice | None = None) -> None:
    """Tick timers. Conditions the actor gained during this same turn (fresh) don't tick yet.

    A character caught in a submission suffers its hold effects (dice rolls the hold damage), and a compelled
    one still under it rolls to shake it off, last (a `Checked` and its `ShookOff`).
    """
    s = st(c)
    _damage_instances(c, s, ev)
    _spread(c, ev, dice or D.Dice())
    _tick_instances(c, s, fresh)
    _tick_conditions(c, s, ev, fresh, dice)
    if s.get("compelled") and "compelled" not in s["conditions"]:
        gone = s.pop("compelled")  # ran out (or was removed)
        if gone.get("yield"):  # the panic passed by itself: as much a story beat as a won resist roll
            ev.emit(EV.Steadied(who=fid(c), cause="timer"))
        else:
            ev.emit(EV.CompulsionEnded(who=fid(c)))
    before = s.get("compelled")
    apply_hold_effects(c, ev, dice or D.Dice())
    if s.get("compelled") is before:  # one gained just now (the hold broke their nerve) isn't resisted yet
        resist_compulsion(c, ev, dice or D.Dice())


def _damage_instances(c: dict, s: dict, ev: Events) -> None:
    """end_turn(): 1 HP per instance of each STACKING kind, kind after kind (one who died takes none of the next).

    Timer parity is the halving of 1 HP: to a resistant bearer an instance costs its HP only when its remaining turns
    are even (no new state for undo and replay to carry). To an immune one it costs nothing. No `Damaged` at 0.
    """
    for cond in STACKING:
        if cond in s["conditions"] and not dead(c):
            kind, timers = DOT_DAMAGE[cond], instances(c, cond)
            if immune_to(c, kind):
                continue
            n = sum(1 for t in timers if t % 2 == 0) if resistant_to(c, kind) else len(timers)
            if not n:
                continue
            was_down = s["hp"] <= 0
            s["hp"] -= n
            SOIL.soil(s, ((kind, n),))
            RIPS.rip(s, ((kind, n),), fid(c), cause=cond)  # torn-clothes: a tick grows the last tear of its kind
            ev.emit(EV.Damaged(who=fid(c), amount=n, cause=cond, max_hp=s["max_hp"], parts=((kind, n),)))
            settle(c, ev, was_down=was_down, was_dead=False)


def _spread(c: dict, ev: Events, dice: D.Dice) -> None:
    """end_turn(): a burning `c` sets their clinch partners alight unless the partner's AGI check meets SPREAD_DC."""
    if "burning" not in st(c)["conditions"] or dead(c):
        return
    for pid in clinch_partners(c):
        p = c.scene.by_id.get(pid)
        if p is None or dead(p) or immune_to(p, "burning"):
            continue
        ck = Roll().die(dice.roll("spread", p)).stat(p, "AGI")
        ok = ck.total >= SPREAD_DC
        ev.emit(EV.Checked(who=pid, check="spread", roll=EV.RollTotal.of(ck), needed=SPREAD_DC, passed=ok))
        if not ok and apply(p, "burning", ev, dice=dice):
            ev.emit(
                EV.ConditionApplied(
                    who=pid, condition="burning", turns=CONDITIONS["burning"][2], cause="spread", by=fid(c)
                )
            )


def _tick_instances(c: dict, s: dict, fresh: Collection[str]) -> None:
    """end_turn(): the timers of each instance of a STACKING kind (not the kinds gained this turn)."""
    for kind in STACKING:
        if kind in s["conditions"] and kind not in fresh:
            if left := [t - 1 for t in instances(c, kind) if t > 1]:
                s["conditions"][kind] = left
            else:
                del s["conditions"][kind]


def _tick_conditions(c: dict, s: dict, ev: Events, fresh: Collection[str], dice: D.Dice | None = None) -> None:
    """end_turn(): every other timed condition ticks (not the fresh ones), then the unconscious one."""
    for k, v in list(s["conditions"].items()):
        if v is not None and k not in fresh and k not in (*STACKING, "unconscious"):
            if v <= 1:
                del s["conditions"][k]
            else:
                s["conditions"][k] = v - 1
    left = s["conditions"].get("unconscious")
    if left is not None and not dead(c):
        if left <= 1:
            wake(c, ev, dice)  # after the tick loop, so the grogginess lasts a full turn
        else:
            s["conditions"]["unconscious"] = left - 1


def apply_hold_effects(c: dict, ev: Events, dice: D.Dice) -> None:
    """End of the turn of a character locked in a submission: the hold's own cost.

    End of the turn of a character locked in a submission: the hold's own cost (stamina, conditions,
    then damage, which can down them), as set by the action that locked it.
    """
    rel = hold_on(c)
    hold = rel["lock"] if rel else None
    if not hold or dead(c) or st(c)["hp"] <= 0:
        return
    h = hold.get("hold") or {}
    if h.get("stamina"):
        st(c)["stamina"] = max(0, st(c)["stamina"] - h["stamina"])
    apply_all(c, cond_entries(h.get("conditions", [])), ev, dice=dice)
    ev.emit(EV.HoldSqueezed(who=fid(c), by=rel["holder"], hold=hold.get("name") or "submission"))
    if h.get("damage"):
        hurt(c, source_parts(c, h, "hold_damage", dice), dice, ev, cause="hold")


def bury(c: dict, others: Sequence[dict]) -> list:
    """A dead character lets go of everyone and leaves the grid.

    A dead character lets go of everyone: every grapple they are in ends, and they leave the grid (no cell, nobody's
    way blocked). The cell they died on is kept as `died_at` (for the map only: no rule reads it); a later bury()
    finds no position and leaves it alone. Needs the other sheets, so callers pass them. Idempotent; returns the
    characters who were within reach of them (their sheet is the one that changed).
    """
    p = position(c)
    mine = cells_of(c)
    changed = [
        o
        for o in others
        if o is not c
        and p is not None
        and not dead(o)
        and (q := cells_of(o))
        and foot_dist(mine, q, c.scene.grid or shown_map()) == 1
    ]
    end_hold(c)
    end_all_grapples(c)
    if p is not None:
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
            end_holds_by(c)
            notes += let_go(c, chars)
        else:
            clear_while_out(c)  # able again: going down again lets go again
    if chars:
        prune_grapples(chars[0].scene)
    return notes


def end_holds_by(c: dict) -> None:
    """The pins and locked holds `c` has on anyone end (whether or not their sheets are in the scene)."""
    i = fid(c)
    _drop(c, lambda g: not (g["holder"] == i and (g["kind"] == "pin" or (g["kind"] == "hold" and g["lock"]))))


def let_go(c: dict, chars: Sequence[dict]) -> list[tuple[str, str]]:
    """cleanup() for `c`, who can't act: every clinch they are in ends, once.

    The first clean-up after they stopped being able to act ends their clinches (striking), and a pin or hold with
    them; a clinch an opponent starts with them afterwards, while they stay out, has them in its `while_out` and stays.
    cleanup() takes them out of every `while_out` when they can act again. Returns cleanup()'s notes.
    """
    notes = []
    i = fid(c)
    by_id = {fid(o): o for o in chars}
    for g in [g for g in c.scene.grapples if g["kind"] == "clinch" and i in (g["holder"], g["held"])]:
        if i in g["while_out"]:
            continue
        other = g["held"] if g["holder"] == i else g["holder"]
        _drop(c, lambda x, pair={i, other}: {x["holder"], x["held"]} != pair)  # the pin or hold goes with it
        if (o := by_id.get(other)) is not None and not dead(o):
            notes.append((other, f"{c['name']} can't keep hold: {o['name']} is out of the clinch"))
    return notes


def upkeep_scene(
    c: dict, dice: D.Dice | None = None, grid: dict | None = None, scene: Sequence[dict] | None = None
) -> EV.Outcome:
    """The turn of a character who can't act.

    The turn of a character who can't act (down, unconscious, or compelled with nothing they can comply
    with and fallback skip): no action, but the spill under them (spills), the `stay` effects of their cell (on
    `grid`; None = the default arena), bleeding and condition timers still run, and their spills dry a turn.
    `scene` is everyone present, to name them in the outcome.
    """
    ev = Events()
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
    ev.emit(EV.Skipped(who=fid(c), why=why))
    fresh: list = []
    start_spills(c, dice or D.Dice(), ev, set())  # lying in acid burns too
    stay_effects(c, grid or default_grid(), dice or D.Dice(), ev, fresh)
    end_turn(c, ev, fresh, dice=dice)
    dry_spills(c, ev)
    sides = c.scene.sides if isinstance(c, Fighter) else None
    fire_death_actions(ev, scene or [c], dice or D.Dice(), grid=grid or default_grid(), sides=sides)
    fire_traits(ev, scene or [c], sides, dice)
    fire_splits(ev, scene or [c])
    ev.scratch["actor_state"] = band(c)
    return outcome_of(c, None, None, ev, scene or [c])


def death_actions(c: dict) -> list[dict]:
    """The death actions of `c` (death-actions), in the order of their own actions: [] for most."""
    return [a for a in c.get("actions") or () if isinstance(a, dict) and a.get("trigger") == "death"]


def fire_death_actions(
    ev: Events, scene: Sequence[dict], dice: D.Dice, *, grid: dict, sides: dict | None = None
) -> None:
    """The end of a turn, before the traits and the splits: each death action of each fighter who died (death-actions).

    The turn's `Died` events in order, each fighter once; a death a death action causes is added to the end, so a
    chain fires in the same pass. A splitter's `Down` counts as its death (it splits and leaves the fight for good,
    never to die). Each action, in the order of the fighter's actions: a `LastAct`, then the area played by the dead
    (_death_area()). A turn without a `Died` or `Down` costs a scan of the events, and a scene without a death action
    nothing more: no die is drawn (a fight without death actions draws exactly what it did).
    """
    if not any(isinstance(e, (EV.Died, EV.Down)) for e in ev):
        return
    by_id = {fid(c): c for c in scene}
    if not any(death_actions(c) for c in scene):
        return
    done: set[str] = set()
    i = 0
    while i < len(ev):
        e = ev[i]
        i += 1
        if not isinstance(e, (EV.Died, EV.Down)) or e.who in done:
            continue
        c = by_id.get(e.who)
        if isinstance(e, EV.Down) and (c is None or not c.get("split")):
            continue  # down is not dead, but for a splitter
        done.add(e.who)
        if c is None or not death_cells(c):
            continue
        for a in death_actions(c):
            ev.emit(EV.LastAct(who=e.who, action=a["id"], name=a.get("name")))
            _death_area(c, a, scene, dice, ev, grid=grid, sides=sides)


def death_area(c: dict, a: dict, scene: Sequence[dict], grid: dict) -> tuple[tuple, tuple | None, list]:
    """Where the death action `a` of `c` would strike if it fired now: (its cells, its origin, whom it catches).

    The one source of who a death action catches (ai-death-actions): the rules fire with it (_death_area()) and the
    AI asks it, with `c` still alive (their own cells) and anyone placed where a move would leave them.
    """
    cells = area_cells(c, a, None, grid, dying=True)
    origin = death_origin(c)
    return cells, origin, caught_in(c, cells, origin, scene)


def death_attack(c: dict, a: dict, die: int) -> Roll:
    """A death action's attack roll: the die, the action's stat and its `to_hit`, nothing else.

    The dead have no conditions, gear or stance that count.
    """
    return Roll().die(die).stat(c, Q.attack(a)).add("to hit", Q.to_hit(a))


def death_opposed(c: dict, a: dict, t: dict, grid: dict) -> Opposed:
    """What `c`'s death action `a` would roll against `t`, caught in it.

    death_attack() against the defense from the area's origin, as _death_area() rolls them (the AI's expectation,
    ai-death-actions).
    """
    dr, _ = _defense_roll(c, a, t, grid=grid, die=0, ctx={}, origin=death_origin(c))
    return Opposed(death_attack(c, a, 0).total, dr.total, margin_thresholds(a))


def _death_area(
    c: dict, a: dict, scene: Sequence[dict], dice: D.Dice, ev: Events, *, grid: dict, sides: dict | None
) -> None:
    """A death action of the dead `c` played as an `around` area from the cells they died on (death-actions).

    No cost, `requires` or charges (why_not() is never asked: it refuses the dead); its attack is the die, the
    action's stat and `to_hit` alone, rolled only when someone is caught; with nobody caught only `always` plays.
    The turn's `result` and scratch stay the turn's actor's.
    """
    cells, origin, victims = death_area(c, a, scene, grid)
    ctx = S.StepCtx(
        actor=c,
        a=a,
        target=None,
        obj=None,
        others=[o for o in scene if o is not c],
        scene=scene,
        grid=grid,
        sides=sides,
        dice=dice,
        ev=ev,
        trail=new_trail(),
        sa=st(c),
        paid=True,
    )
    ctx.extras["area"] = {"origin": origin, "aim": None, "push_from": death_cells(c)}
    ev.emit(
        EV.AreaStruck(
            actor=fid(c),
            shape="around",
            origin=tuple(origin),
            cells=tuple(tuple(x) for x in cells),
            caught=tuple(fid(t) for t in victims),
        )
    )
    rolled = []
    if victims:
        ar = death_attack(c, a, dice.roll("attack", c))
        for t in victims:
            tctx: dict = {}
            dr, spent = _defense_roll(c, a, t, grid=grid, die=0, ctx=tctx, origin=origin)
            dr.set_die(dice.roll("defense", t))
            for stance in spent:
                st(t)["conditions"].pop(stance, None)
                ev.emit(EV.StanceAbsorbed(who=fid(t), stance=stance))
            margin = ar.total - dr.total
            hit, crit = margin > 0, margin >= CRIT_MARGIN
            ev.emit(
                EV.Attacked(
                    actor=fid(c),
                    target=fid(t),
                    attack=EV.RollTotal.of(ar),
                    defense=EV.RollTotal.of(dr),
                    margin=margin,
                    result="crit" if crit else "hit" if hit else "miss",
                    **tctx,
                )
            )
            rolled.append((t, hit, crit, margin))
    hits = [r for r in rolled if r[1]]
    ctx.hit, ctx.crit = bool(hits), any(r[2] for r in hits)
    ctx.margin = max((r[3] for r in rolled), default=None)
    if hits:
        _area_hits(ctx, hits, None)
    elif rolled:
        S.run(ctx, 8, 9)  # the price of a miss (on_miss)
    S.run(ctx, 19.5, 20)  # what the area leaves on the floor, hit or miss


TRAIT_DOWNS = (EV.Down, EV.PassedOut, EV.WantsToYield)  # what a trait's `on: down` hears (and Died: `on: died`)


def fire_traits(ev: Events, scene: Sequence[dict], sides: dict | None, dice: D.Dice | None) -> None:
    """The end of a turn (traits): every trait the turn's deaths and downs set off, after end_turn().

    The subjects are the fighters of the turn's `Died` and downs (`Down`, `PassedOut`, `WantsToYield`), once each in
    the order they happened; one who went down and died is "died" only. Each bearer of `scene` who can act, in join
    order, fires each of their traits in order on each subject it matches (trait_hears()): its condition through
    apply() (a held condition's timer refreshed, never stacked), then a `TraitFired` and its `ConditionApplied`
    (cause "trait"). Played after end_turn(), so a condition the actor gets on their own turn lasts its full turns.
    No dice of its own: a fight with no traits draws and changes exactly what it did.
    """
    subjects: dict[str, str] = {}
    for e in ev:
        if isinstance(e, EV.Died):
            subjects[e.who] = "died"
        elif isinstance(e, TRAIT_DOWNS):
            subjects.setdefault(e.who, "down")
    if not subjects:
        return
    bearers = [c for c in scene if c.get("traits")]
    if not bearers:
        return
    by_id = {fid(c): c for c in scene}
    for c in join_order(bearers):
        for tr in c["traits"]:
            for sid, what in subjects.items():
                s = by_id.get(sid)
                if s is None or what != tr["on"] or not can_act(c) or not trait_hears(c, tr, s, sides):
                    continue
                gives = tr["gives"]
                if not apply(c, gives["cond"], ev, gives.get("turns"), dice=dice):
                    continue
                cond = gives["cond"]
                ev.emit(
                    EV.TraitFired(who=fid(c), trait=tr["id"], subject=sid, on=what, condition=cond, text=tr.get("text"))
                )
                turns = CONDITIONS[cond][2] and (gives.get("turns") or CONDITIONS[cond][2])
                ev.emit(EV.ConditionApplied(who=fid(c), condition=cond, turns=turns, cause="trait", by=sid))


def fire_splits(ev: Events, scene: Sequence[dict]) -> None:
    """The very end of a turn, after the traits (creature-split): a `Split` for each splitter who went down or died.

    Once per fighter (one who went down and died splits once), in the order their first `Down` or `Died` happened.
    Passing out or wanting to yield doesn't split. No dice, nothing changed: the host that plays the turn takes the
    fighter out and brings the pieces in (engine/split.py). A turn with no `Down` or `Died` costs a scan of the events.
    """
    by_id: dict[str, dict] | None = None
    done: set[str] = set()
    for e in list(ev):
        if not isinstance(e, (EV.Down, EV.Died)) or e.who in done:
            continue
        if by_id is None:
            by_id = {fid(c): c for c in scene}
        c = by_id.get(e.who)
        sp = c.get("split") if c is not None else None
        if not sp:
            continue
        done.add(e.who)
        lib = c.scene.library if isinstance(c, Fighter) else None
        tpls = {t["id"]: t for t in (lib or library()).creatures}
        ids = tuple(split_pieces(sp, tpls.get))
        names = tuple(tpls[i]["name"] if i in tpls else i.replace("_", " ") for i in ids)
        ev.emit(EV.Split(who=e.who, pieces=ids, names=names, text=sp.get("text")))


def split_pieces(split: dict, template: Callable[[str], dict | None]) -> list[str]:
    """The template id of each piece of `split`, one by one, in placement order: largest first, ties as listed.

    `template(cid)`: the template of that id, or None (an unknown one counts as medium; the lint reports it).
    """
    out = [p["creature"] for p in split.get("into") or () for _ in range(p.get("count", SPLIT_COUNT))]
    return sorted(out, key=lambda cid: -FOOTPRINT[size(template(cid))])  # sorted() is stable: ties as listed


def join_order(chars: Sequence[dict]) -> list:
    """`chars` in the order they joined the fight (their scene's), those of no scene last as given."""

    def rank(c: dict) -> int:
        sc = c.scene if isinstance(c, Fighter) else None
        order = sc.fighters if sc is not None else ()
        return next((i for i, o in enumerate(order) if o is c), len(order))

    return sorted(chars, key=rank)


def trait_hears(c: dict, tr: dict, s: dict, sides: dict | None) -> bool:
    """`c`'s trait `tr` matches what happened to `s`: not `c`, the `who` filter, within `within` cells of `c`.

    The side as `c` sees it (allied(), the fight's `sides` first), tags and creature type from the sheet of `s`; the
    place is where `s` stands, or `died_at` for the dead (bury() has run when the pass runs after a clean-up).
    """
    if s is c:
        return False
    who = tr.get("who") or {}
    side = who.get("side", "any")
    if side != "any" and allied(c, s, sides) != (side == "ally"):
        return False
    tags = set(s.get("tags") or ())
    if who.get("tags") and not tags & set(who["tags"]):
        return False
    if tags & set(who.get("not_tags") or ()):
        return False
    if who.get("creature_type") and creature_type(s) != who["creature_type"]:
        return False
    there = cells_of(s) or ((tuple(st(s)["died_at"][:2]),) if st(s).get("died_at") else ())
    near = [d for q in there if (d := dist_to_cell(c, q)) is not None]
    return bool(near) and min(near) <= tr.get("within", TRAIT_WITHIN)


def hurt(
    t: dict, parts: list[tuple[str, int]], dice: D.Dice, ev: Events, *, cause: str = "hit", spot: str | None = None
) -> int:
    """`parts`, (damage type, amount) pairs, through `t`'s defenses; the HP they cost.

    The one place immunity and halving happen (defended()): a `DamageResisted` per type that lost something, one
    `Damaged` of this `cause` unless nothing got through (its parts soil `t`: soil.soil(), and tear their
    clothes where `spot`, the action's aim, says: rips.rip()), then the low-HP nerve check (a `Checked` for a hit's).
    """
    dealt, stopped = defended(t, parts)
    for e in stopped:
        ev.emit(e)
    dmg = sum(n for _, n in dealt)
    if not dmg:
        return 0
    s = st(t)
    was_down, was_dead = s["hp"] <= 0, dead(t)
    s["hp"] -= dmg
    SOIL.soil(s, dealt)  # fighter-soil: what was actually taken, by look
    RIPS.rip(s, dealt, fid(t), cause=cause, spot=spot, at=position(t) or s.get("died_at"))  # torn-clothes
    ev.emit(EV.Damaged(who=fid(t), amount=dmg, cause=cause, max_hp=s["max_hp"], parts=tuple(dealt)))
    settle(t, ev, was_down=was_down, was_dead=was_dead)
    comp = compulsion(t)
    if comp and comp.get("broken_by_damage") and dmg >= comp["broken_by_damage"]:
        end_compulsion(t)  # the pain snaps them out of it
        ev.emit(EV.ShookOff(who=fid(t), cause="damage"))
    if s["hp"] <= 0 or fixed(t):  # a fixture has no nerve to lose: no die
        return dmg
    if cause == "hit" and freezes(t):  # a bystander with nowhere to go gives up at once: no die
        if not (compulsion(t) or {}).get("yield"):
            want_to_yield(t, ev)
        return dmg
    if s["hp"] <= 0.3 * s["max_hp"]:
        target_n = 9 if s.get("low_hp_checked") else 7
        ck = Roll().die(dice.roll("nerve", t)).stat(t, "NRV").add("rattled", -2 if has(t, "rattled") else 0)
        r = ck.total
        s["low_hp_checked"] = True
        if cause == "hit":  # the others (a hold, a cell, a fall) roll it too but report nothing of it
            ev.emit(
                EV.Checked(who=fid(t), check="nerve", roll=EV.RollTotal.of(ck), needed=target_n, passed=r >= target_n)
            )
        if r < target_n and t.get("willing_to_yield", True):
            want_to_yield(t, ev)
    return dmg


def hp_to_death(c: dict) -> int:
    """The HP `c` would have to lose to be dead, and no more (the first whole number below -(max_hp/2))."""
    s = st(c)
    return s["hp"] + s["max_hp"] // 2 + 1


def slay(t: dict, ev: Events) -> None:
    """`t` dies outright (a `kill` step), just past the death line: nothing resists it, nothing on the dead.

    Its `Damaged` has the cause EV.KILL and no parts, so it is no hit: no blood, no soil, no overkill.
    """
    if dead(t):
        return
    s, n = st(t), hp_to_death(t)
    was_down = s["hp"] <= 0
    s["hp"] -= n
    ev.emit(EV.Damaged(who=fid(t), amount=n, cause=EV.KILL, max_hp=s["max_hp"]))
    settle(t, ev, was_down=was_down, was_dead=False)


def submit(actor: dict, target: dict, a: dict, dice: D.Dice, ev: Events) -> None:
    """A submission move landed: one more step of progress.

    At lock_at the target is locked (the hold's effects tick at the end of their turns, and escaping is harder), a
    failed END check at pass_out.at or more knocks them out, and yield_check gives them one nerve check the moment the
    lock closes. The pass_out roll comes before the yield roll. A target who can't act (down, out cold) gets
    neither: the progress and the lock count, and nothing is rolled.
    """
    spec = Q.submission(a)
    if (rel := hold_on(target)) is not None and rel["holder"] != fid(actor):
        end_hold(target)  # somebody else's progress doesn't carry over
        rel = None
    if rel is None:
        if clinch_problem(actor, target) is not None:
            return
        make_clinch(actor, target, while_out=unable(actor, target))  # a hold lives inside a clinch
        rel = grapple_scene("hold", actor, target, progress=0)
    rel["progress"] = n = rel["progress"] + 1
    ev.emit(EV.SubmissionProgress(who=fid(target), by=fid(actor), progress=n))
    if n < spec["lock_at"]:
        return
    ev.emit(EV.Locked(who=fid(target), by=fid(actor), hold=a["name"]))
    rel["lock"] = {
        "action": a["id"],
        "name": a["name"],
        "escape_penalty": spec.get("escape_penalty", 0),
        "hold": spec.get("hold") or {},
    }
    if not can_act(target):
        return  # already down or out: nobody to pass out or to yield
    po = spec.get("pass_out")
    if po and n >= po["at"]:
        needed = po.get("dc", 10) + n - po["at"]  # each step past the threshold is harder to resist
        ck = Roll().die(dice.roll("pass_out", target)).stat(target, po.get("check", "END"))
        r = ck.total
        ev.emit(
            EV.Checked(who=fid(target), check="pass_out", roll=EV.RollTotal.of(ck), needed=needed, passed=r >= needed)
        )
        if r < needed and pass_out(target, po.get("turns", 3), ev):
            return
    if spec.get("yield_check") and n == spec["lock_at"]:
        ck = (
            Roll()
            .die(dice.roll("yield", target))
            .stat(target, "NRV")
            .add("rattled", -2 if has(target, "rattled") else 0)
        )
        r = ck.total
        ev.emit(
            EV.Checked(who=fid(target), check="yield", roll=EV.RollTotal.of(ck), needed=NERVE_DC, passed=r >= NERVE_DC)
        )
        if r < NERVE_DC and target.get("willing_to_yield", True) and not fixed(target):
            want_to_yield(target, ev)


def contest_terms(actor: dict, a: dict, o: dict) -> tuple[Roll, Roll]:
    """The two sides of a scramble against one clincher `o` before the dice: the actor's attack and `o`'s defense."""
    ar = Roll().die(0).stat(actor, Q.attack(a)).add("to hit", Q.to_hit(a)).extend(mod_parts(actor, "attack"))
    return ar, Roll().die(0).stat(o, Q.defense(a)).extend(mod_parts(o, "defense"))


def contest_clinchers(actor: dict, a: dict, others: Sequence[dict], dice: D.Dice, ev: Events) -> bool:
    """A `vs_clinchers` self action (scramble up): one contest against every clinching opponent.

    A `vs_clinchers` self action (scramble up): one full contest against every clinching opponent who can
    act, in scene order (attack d10 then defense d10 for each). It works only if it beats all of them: a single
    one keeps the actor down. A `Contested` each, then `KeptDown` when somebody did.
    """
    held = []
    for o in clinchers(actor, others):
        ar, dr = contest_terms(actor, a, o)
        die_a, die_d = dice.pair(actor, o, ar.total - dr.total, ())  # a scramble only asks whether it beats them
        ar.set_die(die_a)
        dr.set_die(die_d)
        atk, dfn = ar.total, dr.total
        ev.emit(
            EV.Contested(
                actor=fid(actor), vs=fid(o), attack=EV.RollTotal.of(ar), defense=EV.RollTotal.of(dr), margin=atk - dfn
            )
        )
        if atk <= dfn:
            held.append(o)
    ev.result = "miss" if held else "hit"
    if held:
        ev.emit(EV.KeptDown(who=fid(actor), by=tuple(fid(o) for o in held)))
    return not held


def escape_penalty(actor: dict, a: dict) -> int:
    """Attack penalty for an action that frees the actor from a pin while they are locked in a submission."""
    hold = hold_lock(actor)
    if hold and has(actor, "pinned") and Q.removes_own(a, "pinned"):
        return hold.get("escape_penalty", 0)
    return 0


# --------------------------------------------------------------------------- cell effects (terrain)


def new_trail() -> dict:
    """What a turn did on the map, for cell effects.

    What a turn did on the map, for cell effects: the cells the actor entered on their own (free move, dash,
    disengage, closing step, slip-away, a drag's own path) and, per fighter put somewhere by someone else (pushed,
    dragged, thrown), the cells they were put on (a push stopped by a blocking cell counts that cell). `seen` the ids
    of the `enter` effects applied to the actor this turn (each once, across both moves), `fresh` the conditions those
    effects gave (they don't tick yet); `then` the move after the action ((cell, speed left, the enemy who held them
    at the start, moved first)); `spilled` the (fighter id, cell) spill checks made this turn (spills: once a cell).
    """
    return {"enter": [], "shoved": {}, "seen": set(), "fresh": [], "then": None, "spilled": set()}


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


def spring(grid: dict, cell: tuple[int, int], i: int, eff: dict, *, c: dict) -> tuple[bool, str | None]:
    """A trap triggered (check met or not): spent, revealed; whether it sprang and its `avoid_text`.

    A trap triggered (check met or not): a `once` effect is spent on that cell, a hidden cell is revealed; it
    `sprung` when either happened (summary: "<name> sets off <feature>"), and then says how it was avoided.
    """
    if grid is None or cell is None:
        return False, None
    state = traps_of(c)
    sprung = False
    if eff.get("once"):
        state["spent"].add((cell[0], cell[1], i))
        sprung = True
    if cell in grid.get("hidden_cells", ()) and cell not in state["revealed"]:
        state["revealed"].add(cell)
        sprung = True
    return sprung, (eff.get("avoid_text") or None) if sprung else None


def apply_effect(
    c: dict,
    eff: dict,
    feature: str,
    when: str,
    dice: D.Dice,
    *,
    ev: Events,
    fresh: list | None = None,
    grid: dict | None = None,
    cell: tuple[int, int] | None = None,
    i: int = 0,
    during: str | None = None,
    trail: dict | None = None,
) -> EV.TerrainEffect:
    """One cell effect on `c`; the `TerrainEffect` it emits (and returns).

    One cell effect on `c`: the check d10 first (d10 + stat meeting dc avoids it), then the conditions and the
    damage dice (through hurt(), which may draw a nerve d10), less the cell's `soft` for a `shoved` one (soft_at();
    `cushioned`, and no hurt at 0), then the `push` (effect_push(): after the `TerrainEffect`, the fall from open air).
    A trap (`once`, or a hidden cell on `grid`) springs either way (spring()). The cells a push puts them on go in
    `trail` (their `shoved` effects at the end of the turn); without one (a `stay` push, upkeep) they apply at once.
    """
    sprung, avoid_text = spring(grid, cell, i, eff, c=c)
    check, conditions, damage, hurt_word, cushioned = None, [], 0, None, False
    way: tuple = (0, 0, False)  # a push: (cells covered, cells not covered, ended in open air)
    own = trail if trail is not None else new_trail()
    if chk := eff.get("check"):
        ck = Roll().die(dice.roll("cell_check", c)).stat(c, chk["stat"]).extend(wet_term(c, chk["stat"]))
        r = ck.total
        check = {"roll": r, "need": chk["dc"], "ok": r >= chk["dc"], "parts": ck.parts}
    if not (check and check["ok"]):
        conditions = apply_all(c, cond_entries(eff.get("conditions", [])), ev, dice=dice)
        if fresh is not None:
            fresh += conditions
        if eff.get("damage"):
            soft = soft_at(cell, grid) if when == "shoved" else 0  # padded: its own blow is softer too
            rolled = source_parts(c, eff, "cell_damage", dice)
            cushioned = bool(soft) and any(kind in PHYSICAL_DAMAGE for kind, _ in rolled)
            if parts := softened(rolled, soft):
                damage = hurt(c, parts, dice, ev, cause="terrain")
                hurt_word = severity(damage, st(c)["max_hp"]) if damage else None
        if (spec := eff.get("push")) and grid is not None and not dead(c):
            way = effect_push(c, spec, grid, own)
    rec = EV.TerrainEffect(
        who=fid(c),
        feature=feature,
        at=tuple(cell) if cell is not None else None,
        when=when,
        during=during,
        check=check,
        conditions=tuple(conditions),
        damage=damage,
        severity=hurt_word,
        text=eff.get("text"),
        sprung=sprung,
        avoid_text=avoid_text,
        cushioned=cushioned,
        push=eff["push"]["dir"] if eff.get("push") else None,
        pushed=way[0],
        push_blocked=way[1],
        fell=way[2],
    )
    ev.emit(rec)
    if way[2]:
        fall(c, scene=home_of(c).fighters, grid=grid, trail=own, dice=dice, ev=ev)
    if trail is None and way[0]:
        shoved_now(c, own, grid, dice, ev, fresh=fresh)
    return rec


def effect_push(c: dict, spec: dict, grid: dict, trail: dict) -> tuple[int, int, bool]:
    """A cell effect's `push` on `c`: (cells covered, cells not covered, ended in open air).

    push() from `c`'s own cells one step against the direction, so its snap gives exactly that direction: stopped
    by walls, fighters and corners as a shove is, ended on the first open-air cell (the caller makes them fall).
    The cells pushed onto go in `trail`; the grapples a push breaks go.
    """
    dx, dy = PUSH_DIRS[spec["dir"]]
    frm = [(x - dx, y - dy) for x, y in cells_of(c)]
    left = push(c, c, spec["cells"], home_of(c).fighters, grid, trail=trail, frm=frm)
    covered = spec["cells"] - left
    if covered:
        prune_grapples(home_of(c), grid)
    return covered, left, bool(covered) and position(c) in (grid.get("open_cells") or ())


def shoved_now(c: dict, trail: dict, grid: dict, dice: D.Dice, ev: Events, *, fresh: list | None) -> None:
    """The `shoved` effects of the cells `trail` says `c` was put on, at once (a push from a `stay` effect)."""
    for _, cells in trail["shoved"].values():
        for eff, feat, cell, i in cell_effects(grid, cells, "shoved", c):
            if not dead(c):
                apply_effect(c, eff, feat, "shoved", dice, ev=ev, fresh=fresh, grid=grid, cell=cell, i=i)


def stopped(c: dict) -> bool:
    """A cell effect has stopped `c`: on the ground, pinned, rooted or down (move_block()), or unable to act."""
    return move_block(c) in ("on the ground", "pinned", "rooted", "down") or not can_act(c)


def stop_text(rec: EV.TerrainEffect) -> str:
    """What stopped the mover, in words: the effect's text, else its conditions, else the hurt."""
    if rec.text:
        return rec.text
    if rec.conditions:
        return ", ".join(BEAT_COND[c] for c in rec.conditions)
    if rec.pushed and not rec.damage:
        return f"is thrown by {rec.feature}"
    return f"is hurt by {rec.feature}"


def enter_cell(
    c: dict, cell: tuple[int, int], grid: dict, trail: dict, *, dice: D.Dice, ev: Events, during: str
) -> dict | None:
    """One cell of `c`'s own move: onto it, then its live `enter` effects.

    One cell of `c`'s own move: onto it (in the trail), then its live `enter` effects not yet applied to them this
    turn, on entry (a `TerrainEffect` each with `during`: "move", "action" or "then"; conditions in trail["fresh"]).
    Returns the stop ({at, feature, text, during}) when an effect left them unable to go on (stopped()), else None.
    """
    cell = tuple(cell)
    before = cells_of(c)
    entered(trail, [cell])
    move_to(c, cell, grid)
    if not hazardous(c, grid) or dead(c):
        return None
    stop = None
    mine = cells_of(c)
    new = [x for x in mine if x not in before] if len(mine) > 1 else [cell]  # every cell the footprint newly covers
    for eff, feat, at_, i in cell_effects(grid, new, "enter", c) if grid.get("hazards") else ():
        if id(eff) in trail["seen"] or dead(c):
            continue
        trail["seen"].add(id(eff))
        rec = apply_effect(
            c,
            eff,
            feat,
            "enter",
            dice,
            ev=ev,
            fresh=trail["fresh"],
            grid=grid,
            cell=at_,
            i=i,
            during=during,
            trail=trail,
        )
        if rec.pushed:  # off their way: the move ends, wherever the push left them (no step back)
            ev.scratch.setdefault("pushed_at", {})[during] = cell  # where the move ended, for its words
            return {"at": list(cell), "feature": feat, "text": stop_text(rec), "during": during, "pushed": True}
        if stop is None and stopped(c):
            stop = {"at": list(cell), "feature": feat, "text": stop_text(rec), "during": during}
    for x in new:  # spills: each cell newly covered checks on its own
        rec = spill_check(c, x, "enter", dice, ev, trail["spilled"], during=during)
        if rec is not None and stop is None and stopped(c):
            stop = {"at": list(cell), "feature": rec.feature, "text": stop_text(rec), "during": during}
    return stop


def interrupt(ev: Events, actor: dict, stop: dict) -> None:
    """The cell effect `stop` (enter_cell()) left the actor unable to go on: an `Interrupted`."""
    ev.emit(
        EV.Interrupted(
            who=fid(actor), at=tuple(stop["at"]), feature=stop["feature"], text=stop["text"], during=stop["during"]
        )
    )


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
    n = foot(c)

    def taken(x: tuple[int, int]) -> bool:
        return any(occupant(y, scene, c) for y in square(tuple(x), n))

    if not taken(cell):
        return
    k = way.index(tuple(cell)) if tuple(cell) in way else len(way)
    back = next((x for x in reversed(way[:k]) if not taken(x)), start)
    move_to(c, back, grid)


def terrain_effects(actor: dict, trail: dict, grid: dict, dice: D.Dice, ev: Events, *, fresh: list) -> None:
    """The end-of-turn cell effects, at the end of resolve().

    The end-of-turn cell effects, at the end of resolve() (after the action and the move after it, before
    end_turn()): each shoved fighter's `shoved` effects (in the order they were first moved), then the actor's
    `stay` effects; each effect once per fighter, never on the dead. The `enter` effects were applied on entry
    (enter_cell()). Each is a `TerrainEffect`. Then each shoved fighter's spill checks, a cell each (spills).
    """
    if spills_of(actor):
        for c, cells in trail["shoved"].values():
            for x in dict.fromkeys(cells):
                spill_check(c, x, "shoved", dice, ev, trail["spilled"])
    if grid.get("hazards"):
        for c, cells in trail["shoved"].values():
            for eff, feat, cell, i in cell_effects(grid, cells, "shoved", c):
                if not dead(c):
                    apply_effect(
                        c,
                        eff,
                        feat,
                        "shoved",
                        dice,
                        ev=ev,
                        fresh=fresh if c is actor else None,
                        grid=grid,
                        cell=cell,
                        i=i,
                    )
        stay_effects(actor, grid, dice, ev, fresh)


def stay_effects(c: dict, grid: dict | None, dice: D.Dice, ev: Events, fresh: list | None = None) -> None:
    """The `stay` effects of the cell `c` ends their turn on (skipped turns too), unless they are dead."""
    p = cells_of(c)
    if grid is None or not grid.get("hazards") or not p or dead(c):
        return
    for eff, feat, cell, i in cell_effects(grid, p, "stay", c):
        if not dead(c):
            apply_effect(c, eff, feat, "stay", dice, ev=ev, fresh=fresh, grid=grid, cell=cell, i=i)


# --------------------------------------------------------------------------- spills (acid-splash)


def spill_hot(c: dict) -> frozenset:
    """The spill cells `c` would rather not step in: those whose damage gets through their immunities."""
    spills = spills_of(c)
    if not spills:
        return frozenset()
    immune: dict[str, bool] = {}  # immune_to() once a damage type: a floor holds many spills of a few kinds

    def resisted(kind: str) -> bool:
        if kind not in immune:
            immune[kind] = immune_to(c, kind) is not None
        return immune[kind]

    return frozenset(
        tuple(x["at"])
        for x in spills
        if not all(
            resisted(kind)
            for kind in (
                x["effect"].get("damage_type") or "blunt",
                *(p["type"] for p in x["effect"].get("damage_also") or ()),
            )
        )
    )


def spills_of(c: dict) -> list[dict]:
    """The spills on the floor of the scene `c` is in (spills: rule state, one record a cell, in the order laid)."""
    sc = getattr(c, "scene", None)
    return sc.spills if sc is not None else []


def spill_at(c: dict, cell: Sequence[int]) -> dict | None:
    """The spill on `cell` of the scene `c` is in, or None."""
    cell = tuple(cell)
    return next((x for x in spills_of(c) if tuple(x["at"]) == cell), None)


def hazardous(c: dict, grid: dict | None) -> bool:
    """Something on the floor may act on `c`'s moves: the map's cell effects, or a spill in their scene."""
    return bool(grid and grid.get("hazards")) or bool(spills_of(c))


def spill_check(  # noqa: PLR0917  the trigger's place, its kind and the turn's set, as enter_cell() passes them
    c: dict, cell: Sequence[int], when: str, dice: D.Dice, ev: Events, seen: set, *, during: str | None = None
) -> EV.TerrainEffect | None:
    """The spill on `cell` acting on `c` (apply_effect() with its effect: the check, the damage through hurt()).

    `when` is "enter", "shoved" or "start"; `seen` the (fighter id, cell) checks the turn made: a cell checks a fighter
    once a turn. None when there is no spill there, it checked them already this turn, or they are dead.
    """
    rec = spill_at(c, cell)
    key = (fid(c), tuple(cell))
    if rec is None or key in seen or dead(c):
        return None
    seen.add(key)
    return apply_effect(c, rec["effect"], rec["kind"], when, dice, ev=ev, cell=tuple(cell), during=during)


START = "start"  # a spill's check as a turn starts: its `when` and its `during` (narration tells it first)


def start_spills(c: dict, dice: D.Dice, ev: Events, seen: set) -> EV.TerrainEffect | None:
    """The spills under `c` as their turn starts (played or skipped), each cell checked: the last one, or None."""
    last = None
    for x in cells_of(c) if spills_of(c) and on_grid(c) else ():
        last = spill_check(c, x, START, dice, ev, seen, during=START) or last
    return last


def lay_spill(c: dict, cells: Iterable[Sequence[int]], *, kind: str, turns: int, effect: dict, ev: Events) -> list:
    """`kind` laid by `c` on `cells` for `turns` of their turns, each cell's older spill replaced: the cells laid.

    Each record is new (`{at, kind, by, left, turns, effect}`) and remembered in the turn's scratch, so it doesn't dry
    this turn (dry_spills()).
    """
    sc = home_of(c)
    laid = list(dict.fromkeys(tuple(x) for x in cells))
    if not laid:
        return []
    here = set(laid)
    sc.spills[:] = [x for x in sc.spills if tuple(x["at"]) not in here]
    fresh = ev.scratch.setdefault("spills_laid", set())
    for cell in laid:
        rec = {"at": cell, "kind": kind, "by": fid(c), "left": turns, "turns": turns, "effect": effect}
        sc.spills.append(rec)
        fresh.add(id(rec))
    return laid


def _orphan(sc: Scene, by: str) -> bool:
    """The layer of a spill is dead or no longer present (its spills dry on everyone's turns)."""
    layer = sc.by_id.get(by)
    if layer is not None:
        return dead(layer)
    origin = sc.state
    if origin is None:
        return False  # a scene made by hand that doesn't hold them: they are elsewhere
    status = origin.fighters.get(by)
    return by not in origin.present or status is None or dead_status(status)


def dry_spills(c: dict, ev: Events) -> None:
    """The end of `c`'s turn for the spills: theirs, and every orphan's (_orphan()), count down a turn.

    Not one laid this turn. One at 0 is gone; those gone together make one `SpillDried` per kind and layer.
    """
    sc = getattr(c, "scene", None)
    if sc is None or not sc.spills:
        return
    me, fresh = fid(c), ev.scratch.get("spills_laid") or set()
    kept, dried, orphans = [], {}, {}
    for rec in sc.spills:
        by = rec["by"]
        if by not in orphans:
            orphans[by] = _orphan(sc, by)
        if id(rec) in fresh or (by != me and not orphans[by]):
            kept.append(rec)
        elif rec["left"] > 1:
            kept.append({**rec, "left": rec["left"] - 1})
        else:
            dried.setdefault((rec["kind"], by), []).append(tuple(rec["at"]))
    sc.spills[:] = kept
    for (kind, by), cells in dried.items():
        ev.emit(EV.SpillDried(kind=kind, cells=tuple(cells), by=by))


def spills_record(spills: Iterable[dict], grid: dict | None) -> list[dict]:
    """The spills as `fight.state` keeps them: their cells as files write them (from_cell()), the rest as it is."""
    return [{**copy.deepcopy(x), "at": from_cell(x["at"], grid)} for x in spills]


def spills_from(recs: object, grid: dict | None) -> tuple[dict, ...]:
    """The spills a `fight.state` record keeps (spills_record() read back); none when absent (an older fight)."""
    if not isinstance(recs, list):
        return ()
    return tuple(
        {**copy.deepcopy(rec), "at": to_cell(rec["at"], grid)}
        for rec in recs
        if isinstance(rec, dict)
        and rec.get("kind") in SPILL_KINDS
        and "at" in rec
        and isinstance(rec.get("effect"), dict)
    )


def outcome_of(actor: dict, a: dict | None, target: dict | None, ev: Events, scene: Iterable[dict]) -> EV.Outcome:
    """The turn's outcome: the header of action `a` (None: a skipped turn), the events, the states, who is who."""
    a = a or {}
    out = EV.Outcome(
        actor=fid(actor),
        action=a.get("id"),
        action_name=a.get("name"),
        description=a.get("description"),
        narration=a.get("narration"),  # the summary's words for the move, when they differ from description
        narration_hit=a.get("narration_hit"),
        narration_crit=a.get("narration_crit"),
        source=a.get("source"),
        category=a.get("category"),
        aimed=bool(Q.damage_dice(a) or Q.held_damage(a)),  # meant to land on the target: a miss never touches
        target=fid(target) if target else None,
        object=ev.scratch.get("object"),
        result=ev.result if a else None,
        events=tuple(ev),
        actor_state=ev.scratch.get("actor_state"),
        target_state=ev.scratch.get("target_state"),
    )
    ids = out.ids()
    return dataclasses.replace(out, names={fid(c): c["name"] for c in scene if fid(c) in ids})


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
    aim: tuple[int, int] | None = None,
    content: int | None = None,
    targets: Sequence[dict] | None = None,
    aims: Sequence[tuple] | None = None,
    spot: str | None = None,
) -> EV.Outcome:
    """Resolve one action, with the move before it and the move after it.

    `others` are the sheets of everyone else in the scene: actions that touch a third character (interrupting a hold)
    need them, and every move updates their distances. `compel_target` is who a `compel: {target: "choose"}` action
    sends the defender after. `to` is the cell the actor moves to before the action (free; for a dash or a disengage,
    where the action takes them), `then` the cell they move to after it (free, within what the first move left of their
    speed; played from the scene the action left, or dropped with a `ThenBlocked`), `away` where an action that slips
    out of reach ends (`land`: the cell a thrown defender lands on, `to` the cell a drag goes to); `aim` the cell an
    area action is aimed at (`target` is None for one), `content` what a `loot` takes from the container `obj`;
    `targets` / `aims` each hit's target / each shell's aim of an action of several hits (the rest go to the first,
    else to `target` / `aim`); `sides` the fight's sides, `grid` the map. Legality is
    why_not()'s business (called with the same arguments). Movement draws no dice; a cell's `enter` effects apply
    as it is entered, and one that leaves the actor unable to go on ends the turn there
    (before the action: `result` "interrupted"). Callers save every sheet they passed. Returns the `Outcome`: no
    prose in it (narration.py says it).
    """
    spec = Q.compel(a)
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
        to=to,
        away=away,
        sides=sides,
        grid=grid,
        land=land,
        then=then,
        aim=aim,
        content=content,
        targets=targets,
        aims=aims,
        spot=spot,
    )
    path = ev.scratch.pop("path", [])
    mid = ev.scratch.pop("mid", None)
    crossed_after = ev.scratch.pop("crossed_after", None)
    split = mid["split"] if mid else len(path)
    leap = next(iter(ev.of(EV.Jump)), None)  # a jump: the move before it ends at its take-off (the `Jump` tells it)
    before_end = leap.origin if leap is not None else (mid["cell"] if mid else None)
    pushed_at = ev.scratch.pop("pushed_at", {})  # a move a cell's push ended: told up to that cell, not the fall
    if before_end is None:
        before_end = pushed_at.get("move") or pushed_at.get("action")
    before_split = ev.scratch.pop("jump_split", split) if leap is not None else split
    scene = full_scene(actor, target, others)
    facts = {"charged": ev.has(EV.Charged), "dragged": ev.has(EV.Dragged), "crossed": ev.scratch.get("crossed")}
    token = _SEEN_TRAPS.set(before) if before is not None else None
    try:
        mv = describe_move(
            facts,
            actor,
            target,
            scene,
            grid,
            start=start,
            t_start=t_start,
            obj=obj if Q.picks_up(a) else None,
            ground=ground,
            sides=sides,
            end=before_end,
        )
    finally:
        if token is not None:
            _SEEN_TRAPS.reset(token)
    if mv:
        ev.emit(_moved(actor, "before", mv, path[:before_split]))
    elif path and ev.has(EV.Fled):  # the way to the exit of one who got away (they have no cell left to tell it from)
        i = next(i for i, e in enumerate(ev) if isinstance(e, EV.Fled))
        ev[i] = dataclasses.replace(ev[i], path=tuple(tuple(c) for c in path))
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
                end=pushed_at.get("then"),
            )
        finally:
            if token is not None:
                _SEEN_TRAPS.reset(token)
        if after:
            ev.emit(_moved(actor, "after", after, path[split:]))
    return outcome_of(actor, a, target, ev, scene)


def _moved(actor: dict, phase: str, mv: dict, path: Sequence[Sequence[int]]) -> EV.Moved:
    """describe_move()'s facts as the `Moved` of this `phase` ("before" or "after" the action), over `path`."""
    keep = {
        k: mv[k]
        for k in ("how", "place", "toward", "away", "feature", "ally", "object", "dragging", "up", "level")
        if k in mv
    }
    return EV.Moved(
        who=fid(actor),
        phase=phase,
        frm=tuple(mv["from"]),
        to=tuple(mv["to"]),
        path=tuple(tuple(c) for c in path),
        **keep,
    )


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
    ev: Events | None = None,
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
    if not hazardous(c, grid):  # nothing happens on the way: straight there
        entered(trail, way)
        move_to(c, dest, grid)
        return None
    for cell in way:
        if stop := enter_cell(
            c, cell, grid, trail, dice=dice or D.Dice(), ev=ev if ev is not None else Events(), during=during
        ):
            if not stop.get("pushed"):
                step_back(c, cell, way, start, scene, grid=grid)
            return stop
    return None


def close_turn(
    actor: dict,
    trail: dict,
    grid: dict,
    dice: D.Dice,
    ev: Events,
    *,
    scene: Sequence[dict] | None = None,
    sides: dict | None = None,
) -> None:
    """The end of resolve(): the move after the action, the end-of-turn cell effects, then end_turn().

    The end of resolve(): the move after the action (trail["then"], played from the scene the action left when
    then_cells() allows it, else a `ThenBlocked`), the end-of-turn cell effects, then end_turn() (conditions gained
    this turn don't tick).
    """
    split = len(trail["enter"])
    if crossed := next((grid["cells"][x]["name"] for x in trail["enter"] if crossable(grid, x)), None):
        ev.scratch["crossed"] = crossed  # the move went over a table or the bar (describe_move(): climbs over)
    th = trail.get("then")
    if th is not None and not ev.has(EV.Interrupted) and on_grid(actor) and scene is not None:
        cell, left, caught, moved = th
        mid = position(actor)
        if tuple(cell) != mid:
            traps = None
            if grid.get("traps"):
                s0 = traps_of(actor)
                traps = {"spent": set(s0["spent"]), "revealed": set(s0["revealed"])}
            t = next((o for o in scene if fid(o) == ev.scratch.get("target")), None)
            ev.scratch["mid"] = {
                "cell": mid,
                "t_cell": position(t) if t is not None else None,
                "split": split,
                "ground": [(o["name"], tuple(o["at"]) if o.get("at") else None) for o in ground_of(actor)],
                "traps": traps,
            }
            if why := then_block(actor, cell, scene, grid, sides, budget=left, caught=caught, moved=moved):
                ev.emit(EV.ThenBlocked(who=fid(actor), reason=why))
            else:
                if stop := walk(
                    actor, cell, scene, grid, sides, trail=trail, budget=left, dice=dice, ev=ev, during="then"
                ):
                    interrupt(ev, actor, stop)
                if crossed := next(
                    (grid["cells"][x]["name"] for x in trail["enter"][split:] if crossable(grid, x)), None
                ):
                    ev.scratch["crossed_after"] = crossed
    fresh = [e.condition for e in ev.of(EV.ConditionApplied, who=fid(actor), cause="action")] + trail["fresh"]
    terrain_effects(actor, trail, grid, dice, ev, fresh=fresh)
    end_turn(actor, ev, fresh, dice)
    dry_spills(actor, ev)
    ev.scratch["path"] = [list(x) for x in trail["enter"]]  # resolve() puts it in the `Moved` (the map's animation)


def _approach(ctx: S.StepCtx) -> None:
    """The movement before the action, leaving the stop that ended it (if any) in `ctx.stop`.

    A dash, a free move to `to`, the step in to close (the `before` steps and the core's own move); pays the action's
    cost where the action is made from.
    """
    a, actor = ctx.a, ctx.actor
    S.run(ctx, 2, 3)  # a dash: the action is the movement, taken (and paid) even if the way stops it
    if Q.move(a) is None and not Q.drag(a) and ctx.to is not None and tuple(ctx.to) != position(actor):
        ctx.stop = walk(actor, ctx.to, ctx.scene, ctx.grid, ctx.sides, trail=ctx.trail, dice=ctx.dice, ev=ctx.ev)
    S.run(ctx, 4, 5)  # closing in, before the roll
    if not ctx.paid and not (ctx.stop and ctx.stop["during"] == "move"):
        ctx.sa["stamina"] -= a.get("cost", 0)  # paid where the action is made from: never for one not taken


def _flush(ctx: S.StepCtx, side: str) -> None:
    """The conditions the steps queued for `side` ("self" or "target"), applied together.

    The defender's also get what the held object brings, after the action's own. A pin needs the two next to each
    other. What the action gave is reported (`ConditionApplied`).
    """
    actor, target, ev = ctx.actor, ctx.target, ctx.ev
    if side == "self":
        given(ev, actor, apply_all(actor, ctx.conds["self"], ev, dice=ctx.dice))
        return
    for c in apply_all(target, ctx.conds["target"] + ctx.extra, ev, dice=ctx.dice):
        if c == "pinned" and not add_pin(actor, target):
            continue  # nothing to hold them down with: not next to each other
        given(ev, target, [c], new_only=True)


def _resolve_self(ctx: S.StepCtx, close: Callable[[], None]) -> Events:
    """An action on oneself: its contest against the clinchers (if any), then its steps."""
    actor, ev = ctx.actor, ctx.ev
    if Q.vs_clinchers(ctx.a) and not contest_clinchers(
        actor, ctx.a, ctx.others, ctx.dice, ev
    ):  # somebody kept them down: nothing else happens (the cost is paid)
        close()
        ev.scratch["actor_state"] = band(actor)
        return ev
    S.run(ctx, 14, 14.05)
    _flush(ctx, "self")
    S.run(ctx, 14.05, 15)  # a jump at 14.9
    S.run(ctx, 16, 17)  # what the held consumable does
    close()
    ev.scratch["actor_state"] = band(actor)
    return ev


def _fly(ctx: S.StepCtx) -> None:
    """What is in the hand, flying at the defender from 2 cells or more away: a `Flew`."""
    actor, target = ctx.actor, ctx.target
    if (
        Q.flies(ctx.a, ctx.held)
        and target is not None
        and position(actor) is not None
        and position(target) is not None
        and fighter_dist(actor, target, ctx.grid) >= APART
    ):
        cells = flight_line(*sight_pair(actor, target, ctx.grid), ctx.grid)  # what flies, where
        ctx.ev.emit(EV.Flew(by=fid(actor), cells=tuple(tuple(x) for x in cells)))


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
    die: int,
    ctx: dict,
    ahead: dict | None = None,
    flanked: bool | None = None,
) -> Roll:
    """The attacker's roll: the die, the stat and every modifier (what counted goes in `ctx`, for the `Attacked`).

    `ahead` (opposed()) asks the actor's condition terms at the roll of a turn not yet taken (mod_parts()'s
    `stamina` and `skip`), `flanked` says whether an ally flanks when the scene doesn't (balance's scenarios).
    """
    ar = (
        Roll()
        .die(die)
        .stat(actor, Q.attack(a))
        .add("to hit", Q.to_hit(a))
        .extend(mod_parts(actor, "attack", **(ahead or {})))
        .extend(worn_parts(actor, "attack", a, actor, target, grid))
    )
    wep = sa.get("holding")
    if Q.held_damage(a) and wep and "ranged" in wep.get("tags", []):
        ctx["range_mod"] = range_mod(wep, actor, target, grid)  # a bow is poor in a clinch, a sling in the far field
        ar.add("range", ctx["range_mod"])
    if hg := high_ground(a, actor, target, grid):  # thrown down from the mezzanine, or up at it
        ar.add(f"from {hg}", high_ground_mod(a, actor, target, grid))
        ctx["high_ground"] = hg
        ctx["high_ground_level"] = level_name(max(level_of(position(c), grid) for c in (actor, target)), grid)
    if (
        position(target) is not None
        and position(actor) is not None
        and link_adjacent(*(pair := nearest_pair(cells_of(actor), cells_of(target), grid)), grid)
    ):
        low = min(pair, key=lambda c: level_of(c, grid))
        ctx["on_stairs"] = stair_name(grid, low, level_of(low, grid))  # a fight between the two ends of a stair
    if charged:
        ar.add("charge", 1)
    if flanked is None:
        ally = flank_ally(actor, target, scene, sides)
    else:
        ally = {"name": "an ally", "_id": None} if flanked else None
    if ally:
        ar.add(f"flanked by {ally['name']}", 1)  # an ally on the far side: caught between them
        ctx["flanked_by"] = fid(ally) if ally.get("_id") else None
    if escape_penalty(actor, a):
        ctx["escape_penalty"] = escape_penalty(actor, a)  # fighting out of a lock
        ar.add("escape penalty", -ctx["escape_penalty"])
    return ar


def wet_term(c: dict, spec: str) -> list[list]:
    """The `[label, value]` part a wet `c` has in an AGI check (a cell effect's, a fall's), [] for a dry one."""
    if has(c, "wet") and "AGI" in spec.split("|"):
        return [["wet", SLIPPERY["footing"]]]
    return []


def slippery_term(target: dict, a: dict) -> list[list]:
    """The `[label, value]` part a wet `target` has in the defense against `a`, [] for a dry one or when it nets 0.

    SLIPPERY["footing"] against an action that would put them on the ground or push them, SLIPPERY["grip"] against
    one that would clinch or pin them (the tackle does both: no part).
    """
    if not has(target, "wet"):
        return []
    hit = [c for slot in Q.HIT_LISTS for c, _ in Q.applying(Q.conditions(a, slot))]
    footing = bool(Q.push(a) or Q.landing(a) or "prone" in hit)
    grip = Q.set_range(a) == "clinch" or "pinned" in hit
    value = (SLIPPERY["footing"] if footing else 0) + (SLIPPERY["grip"] if grip else 0)
    return [["slippery", value]] if value else []


def _defense_roll(
    actor: dict, a: dict, target: dict, *, grid: dict, die: int, ctx: dict, origin: tuple | None = None
) -> tuple[Roll, list[str]]:
    """The defender's roll without its side effects: the die, the stat, cornered, cover, the dark, the stances.

    Also the stances that counted (the ones a roll spends): see _defense_side(). `origin`: an area's, from where
    the cover, the dark and the height of the defender are judged (area_cover(), area_dark(), area_height()).
    """
    dr = Roll().die(die).stat(target, Q.defense(a)).extend(mod_parts(target, "defense"))
    dr.extend(slippery_term(target, a))
    if has(target, "cornered") and "AGI" in Q.defense(a).split("|"):
        dr.add("cornered", -2)
    value, cell = shot_cover(a, actor, target, grid) if origin is None else area_cover(origin, target, grid)
    if value:  # behind a table, the bar: harder to hit from afar
        name = shown_entry(grid, cell, traps_of(target))["name"]
        dr.add(f"behind {name}", value)
        ctx["cover"] = {"cell": list(cell), "name": name, "value": value}
    dark = shot_dark(a, actor, target, grid) if origin is None else area_dark(origin, target, grid)
    if dark:  # an unlit cell of a dark map: hard to make out from afar
        dr.add("in the dark", dark)
        ctx["dark"] = True
    if origin is not None and (hg := area_height(origin, target, grid)):  # the area comes down on them, or up
        dr.add("from above" if hg > 0 else "from below", -hg)
        ctx["high_ground"] = "above" if hg > 0 else "below"
    spent = []
    for stance, cats in STANCES.items():
        if has(target, stance) and a["category"] in cats:
            dr.add(stance, 3)
            spent.append(stance)
    dr.extend(worn_parts(target, "defense", a, actor, target, grid))
    return dr, spent


class Opposed(NamedTuple):
    """The fixed sides of an attack roll, before the dice: what d10 + `atk` against d10 + `dfn` is rolled with.

    `thresholds` are the margins from 1 up where the action's outcome changes: its crit margin and every `min_margin`
    its steps ask (a hit is any margin above 0).
    """

    atk: int
    dfn: int
    thresholds: tuple[int, ...]


def opposed_scene(
    actor: dict,
    a: dict,
    target: dict,
    scene: Sequence[dict],
    *,
    sides: dict | None = None,
    grid: dict | None = None,
    charged: bool = False,
    flanked: bool | None = None,
) -> Opposed:
    """What resolve() will roll `a` with from where `actor` and `target` stand now: the modifiers and the thresholds.

    The same terms _contest() adds (the stat, `to_hit`, the conditions, the escape penalty, a ranged weapon's range
    modifier, high ground, a charge, a flank, cover, the dark, cornered, the stances), the actor's with the turn's
    start and the cost taken into account (+1 stamina unless winded, the stances dropped, the cost paid: an actor
    left on 0 stamina is at -2). `charged` says whether the run-up counts; `flanked` overrides the scene's own flank
    (None: look at the scene).
    """
    grid = grid or default_grid()
    if Q.area(a):  # an area's attack against this one defender: no flank, no charge (area_opposed() for the origin)
        a, flanked, charged = one_target(a), False, False
    s = st(actor)
    left = min(s["max_stamina"], s["stamina"] + (0 if "winded" in s["conditions"] else 1)) - a.get("cost", 0)
    ctx: dict = {}
    ar = _attack_side(
        actor, a, target, sa=s, charged=charged, scene=scene, sides=sides, grid=grid, die=0, ctx=ctx,
        ahead={"stamina": left, "skip": ("guarding", "bracing")}, flanked=flanked,
    )  # fmt: skip
    dr, _ = _defense_roll(actor, a, target, grid=grid, die=0, ctx=ctx)
    return Opposed(ar.total, dr.total, margin_thresholds(a, held=s.get("holding")))


def margin_thresholds(a: dict, *, held: dict | None = None) -> tuple[int, ...]:
    """The margins (1 and up) where `a`'s outcome changes: a crit, every `min_margin`, a heavy held object's daze."""
    marks = {CRIT_MARGIN, *Q.thresholds(a)}
    if Q.held_damage(a) and held and is_heavy(held) and "ranged" not in held.get("tags", []):
        marks.add(DAZE_MARGIN)
    if Q.held_damage(a) and held:  # the margin a held object's `inflicts` asks for
        marks.update(Q.entry(e).min_margin for e in held.get("inflicts") or [])
    return tuple(sorted(m for m in marks if m > 0))


def opposed(state: FightState, command: Command, *, charged: bool = False) -> Opposed:
    """opposed_scene() of a command on a state (the actor stays where they are; the scene as the command names it)."""
    scene, actor, target = _command_scene(state, command, copy_it=False)
    a = _command_action(actor, command)
    return opposed_scene(actor, a, target, scene.fighters, sides=scene.sides, grid=scene.grid, charged=charged)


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
    ev: Events,
) -> tuple[bool, bool, int | None]:
    """The attack against the defense (or an automatic hit): (hit, crit, margin). A rolled one is an `Attacked`."""
    if Q.auto(a):
        return True, False, None
    ctx: dict = {}
    ar = _attack_side(actor, a, target, sa=sa, charged=charged, scene=scene, sides=sides, grid=grid, die=0, ctx=ctx)
    dr, spent = _defense_roll(actor, a, target, grid=grid, die=0, ctx=ctx)
    marks = margin_thresholds(a, held=sa.get("holding"))
    die_a, die_d = dice.pair(actor, target, ar.total - dr.total, marks)  # the attack die, then the defense die
    ar.set_die(die_a)
    dr.set_die(die_d)
    for stance in spent:  # the stance the defender spends
        st(target)["conditions"].pop(stance, None)
        ev.emit(EV.StanceAbsorbed(who=fid(target), stance=stance))
    atk, dfn = ar.total, dr.total
    margin = atk - dfn
    hit, crit = margin > 0, margin >= CRIT_MARGIN
    ev.result = "crit" if crit else "hit" if hit else "miss"
    ev.emit(
        EV.Attacked(
            actor=fid(actor),
            target=fid(target),
            attack=EV.RollTotal.of(ar),
            defense=EV.RollTotal.of(dr),
            margin=margin,
            result=ev.result,
            **ctx,
        )
    )
    provoke(actor, target, a)
    return hit, crit, margin


def _resolve(
    actor: dict,
    a: dict,
    target: dict | None,
    obj: dict | None,
    dice: D.Dice,
    *,
    others: Sequence[dict],
    compel_target: dict | None,
    to: tuple[int, int] | None,
    away: tuple[int, int] | None,
    sides: dict | None,
    grid: dict,
    land: tuple[int, int] | None = None,
    then: tuple[int, int] | None = None,
    aim: tuple[int, int] | None = None,
    content: int | None = None,
    targets: Sequence[dict] | None = None,
    aims: Sequence[tuple] | None = None,
    spot: str | None = None,
) -> Events:
    """One action and what it did, as the events in the order they happened (resolve_scene() adds the moves' words).

    The core of the turn (the move, the cost, the roll, the damage dealt, the end of the turn) with the steps run
    between: the order of docs/dev/engine.md, slot by slot. `targets` and `aims`: each hit's of an action of several
    hits (_resolve_multi(), _resolve_shells()).
    """
    ev = Events()
    scene = full_scene(actor, target, others)
    run_from = position(actor)
    trail = new_trail()
    if then is not None and run_from is not None:
        jump_to = tuple(aim) if Q.jumps(a) and aim is not None else None
        trail["then"] = (tuple(then), *then_budget(actor, to, scene, grid, sides, jump_to=jump_to))
    start_turn(actor)
    burnt = start_spills(actor, dice, ev, trail["spilled"])  # starting in a spill counts as stepping in it
    ctx = S.StepCtx(
        actor=actor,
        a=a,
        target=target,
        obj=obj,
        others=others,
        scene=scene,
        grid=grid,
        sides=sides,
        dice=dice,
        ev=ev,
        trail=trail,
        to=to,
        away=away,
        land=land,
        compel_target=compel_target,
        aim=tuple(aim) if aim is not None else None,
        content=content,
        spot=spot,
        sa=st(actor),
    )
    if burnt is not None and not can_act(actor):  # the acid under them put them down: the action is never taken
        ctx.stop = {"at": list(burnt.at), "feature": burnt.feature, "text": stop_text(burnt), "during": "move"}
    else:
        _approach(ctx)
    ctx.charged = bool(
        Q.charge(a)
        and target is not None
        and dist(actor, target, grid) == 1
        and charge_run(run_from, position(actor), grid)
    )  # a straight run of 2+ cells that ended next to the defender
    ev.scratch["target"] = fid(target) if target else None
    ev.scratch["object"] = (
        (obj or {}).get("name") or (ctx.sa.get("holding") or {}).get("name") if a["category"] == "improvised" else None
    )

    def close() -> None:
        close_turn(actor, trail, grid, dice, ev, scene=scene, sides=sides)
        fire_death_actions(ev, scene, dice, grid=grid, sides=sides)
        fire_traits(ev, scene, sides, dice)
        fire_splits(ev, scene)

    if ctx.charged:
        ev.emit(EV.Charged(who=fid(actor), target=fid(target)))
    if ctx.stop:
        interrupt(ev, actor, ctx.stop)
    if ctx.stop and ctx.stop["during"] == "move":  # stopped on the way: the action is never taken
        ev.result = "interrupted"
        close()
        ev.scratch["actor_state"] = band(actor)
        if target is not None:
            ev.scratch["target_state"] = band(target)
        return ev
    spend_charge(ctx.sa, a)  # played: a charge is spent, hit or miss

    if a.get("target", "opponent") == "self":
        return _resolve_self(ctx, close)
    if Q.area(a):
        return _resolve_shells(ctx, close, aims) if Q.hits(a) > 1 else _resolve_area(ctx, close)
    if Q.hits(a) > 1:
        return _resolve_multi(ctx, close, targets)

    ctx.hit, ctx.crit, ctx.margin = _contest(
        actor, a, target, sa=ctx.sa, charged=ctx.charged, scene=scene, sides=sides, grid=grid, dice=dice, ev=ev
    )
    ctx.held = ctx.sa.get("holding")
    _fly(ctx)
    S.run(ctx, 7, 8)  # what is thrown leaves the hand, hit or miss

    if not ctx.hit:
        S.run(ctx, 8, 9)  # the price of a miss
        _flush(ctx, "self")
        close()
        ev.scratch["actor_state"], ev.scratch["target_state"] = band(actor), band(target)
        return ev

    return _resolve_hit(ctx, close)


def _resolve_hit(ctx: S.StepCtx, close: Callable[[], None]) -> Events:
    """What a hit does, slot by slot: the damage rolled, the moves, the conditions, the heal and what follows."""
    _hit_lands(ctx, own=lambda: _own_steps(ctx))
    close()
    ctx.ev.scratch["actor_state"], ctx.ev.scratch["target_state"] = band(ctx.actor), band(ctx.target)
    return ctx.ev


def _own_steps(ctx: S.StepCtx) -> None:
    """The actor's own steps of a hit (slots 14 to 15): their conditions together, a removal, the price in HP."""
    S.run(ctx, 14, 14.05)
    _flush(ctx, "self")
    S.run(ctx, 14.05, 15)


def _hit_lands(ctx: S.StepCtx, *, own: Callable[[], None] | None, damage_to: float = 10) -> None:
    """A hit on `ctx.target`, slot by slot: the damage rolled, the moves, the conditions, the heal and what follows.

    The one walk of the slots a hit plays on its defender, shared by an action on one defender (_resolve_hit()) and
    an area's each one hit (_resolve_area()). `own` plays the actor's own steps between the defender's conditions
    and the damage dealt (None: the caller plays them, once, elsewhere); `damage_to` ends the damage slots (an area
    breaks the held object once, after everyone: 9.5).
    """
    actor, target, ev, grid, dice = ctx.actor, ctx.target, ctx.ev, ctx.grid, ctx.dice
    S.run(ctx, 9, damage_to)  # the damage is rolled here (and dealt after the moves: soft ground and falls change it)
    was_out = "unconscious" in st(target)["conditions"]  # damage from the action that knocked them out must not wake
    ctx.while_out = unable(actor, target)  # who can't act before this hit: a clinch it makes keeps them in
    S.run(ctx, 11, 12)  # where a hit moves people
    if grid.get("open_cells"):  # thrown or pushed over the edge: down they go
        fall(target, scene=ctx.scene, grid=grid, trail=ctx.trail, dice=dice, ev=ev)
    S.run(ctx, 12, 12.5)
    _flush(ctx, "target")
    S.run(ctx, 12.5, 14)  # the disarm, what is taken off the defender, the hold broken
    if own is not None:
        own()
    if ev.has(EV.ConditionApplied, who=fid(target), condition="prone", cause="action"):
        ev.emit(EV.Knockdown(who=fid(target)))
    ctx.dmg = _cushion(target, ctx.dmg, grid=grid, ev=ev)
    _blow_lands(ctx, was_out=was_out)


def _area_attack_side(actor: dict, a: dict, *, grid: dict, ctx: dict, ahead: dict | None = None) -> Roll:
    """An area action's one attack roll: the die, the stat, `to_hit`, the actor's conditions, gear and lock penalty.

    Nothing that needs one defender (a flank, a charge, a ranged weapon's range, high ground: that is judged per
    defender, from the area's origin, in _defense_roll()). `ahead`: as for _attack_side() (area_opposed()).
    """
    ar = (
        Roll()
        .die(0)
        .stat(actor, Q.attack(a))
        .add("to hit", Q.to_hit(a))
        .extend(mod_parts(actor, "attack", **(ahead or {})))
        .extend(worn_parts(actor, "attack", a, actor, None, grid))
    )
    if escape_penalty(actor, a):
        ctx["escape_penalty"] = escape_penalty(actor, a)
        ar.add("escape penalty", -ctx["escape_penalty"])
    return ar


def _resolve_area(ctx: S.StepCtx, close: Callable[[], None]) -> Events:
    """An area action: one attack, a defense for each one caught, then a hit's slots for each one hit.

    The order of the dice: the attack, then each defense in the catch order (caught_in()), then the damage on the
    first one hit (rolled once, dealt to each). The actor's own steps play once, after everyone hit; `on_miss` once
    when nobody was.
    """
    actor, ev = ctx.actor, ctx.ev
    ctx.held = ctx.sa.get("holding")
    rolled, ctx.aim = _area_strike(ctx, ctx.aim)  # from here on, the area is where it landed
    hits = [r for r in rolled if r[1]]
    _area_result(ctx, rolled)
    S.run(ctx, 7, 8)  # what is thrown leaves the hand, hit or miss
    if not hits:
        S.run(ctx, 8, 9)  # the price of a miss
        _flush(ctx, "self")
        S.run(ctx, 19.5, 20)  # what the area leaves on the floor, hit or miss
        close()
        ev.scratch["actor_state"] = band(actor)
        return ev
    _area_hits(ctx, hits, ctx.aim)
    S.run(ctx, 9.5, 10)  # the bottle breaks once, on whoever it hit
    _own_steps(ctx)
    S.run(ctx, 19.5, 20)  # what the area leaves on the floor, hit or miss
    close()
    ev.scratch["actor_state"] = band(actor)
    return ev


def _area_result(ctx: S.StepCtx, rolled: Sequence[tuple]) -> None:
    """The outcome of an area's rolls (each one caught's (them, hit, crit, margin)): any hit, any crit, the best."""
    hits = [r for r in rolled if r[1]]
    ctx.hit = bool(hits)
    ctx.crit = any(r[2] for r in hits)
    ctx.margin = max((r[3] for r in rolled), default=None)
    ctx.ev.result = "crit" if ctx.crit else "hit" if ctx.hit else "miss"


def _area_strike(ctx: S.StepCtx, aim: tuple | None) -> tuple[list[tuple], tuple | None]:
    """An area aimed at `aim`: where it lands, its attack die, its `AreaStruck`, a defense for each one caught.

    Where it lands is _area_land()'s; its flight follows. (each one caught as (them, hit, crit, margin), in the catch
    order; the cell it landed on). `ctx.extras["area"]`
    says where it came from (the pushes read it).
    """
    actor, a, ev, grid, dice = ctx.actor, ctx.a, ctx.ev, ctx.grid, ctx.dice
    spec = Q.area(a)
    aimed, (aim, check) = aim, _area_land(ctx, aim)
    origin = area_origin(actor, a, aim)
    cells = area_cells(actor, a, aim, grid)
    victims = caught_in(actor, cells, origin, ctx.scene)
    push_from = (origin,) if spec["shape"] == "burst" else cells_of(actor)
    ctx.extras["area"] = {"origin": origin, "aim": aim, "push_from": push_from}
    actx: dict = {}
    ar = _area_attack_side(actor, a, grid=grid, ctx=actx)
    ar.set_die(dice.roll("attack", actor))
    ev.emit(
        EV.AreaStruck(
            actor=fid(actor),
            shape=spec["shape"],
            origin=tuple(origin),
            cells=tuple(tuple(c) for c in cells),
            caught=tuple(fid(t) for t in victims),
            aim=tuple(aimed) if aimed is not None else None,
            landed=tuple(aim) if aim is not None else None,
            precision=check,
        )
    )
    rolled = []
    for t in victims:
        tctx: dict = {}
        dr, spent = _defense_roll(actor, a, t, grid=grid, die=0, ctx=tctx, origin=origin)
        dr.set_die(dice.roll("defense", t))
        for stance in spent:
            st(t)["conditions"].pop(stance, None)
            ev.emit(EV.StanceAbsorbed(who=fid(t), stance=stance))
        margin = ar.total - dr.total
        hit, crit = margin > 0, margin >= CRIT_MARGIN
        result = "crit" if crit else "hit" if hit else "miss"
        ev.emit(
            EV.Attacked(
                actor=fid(actor),
                target=fid(t),
                attack=EV.RollTotal.of(ar),
                defense=EV.RollTotal.of(dr),
                margin=margin,
                result=result,
                **actx,
                **tctx,
            )
        )
        provoke(actor, t, a)
        rolled.append((t, hit, crit, margin))
    if Q.flies(a, ctx.held) and spec["shape"] == "burst" and origin != position(actor):
        cells_flown = flight_line(nearest_cell(actor, origin), origin, grid)
        ev.emit(EV.Flew(by=fid(actor), cells=tuple(tuple(x) for x in cells_flown)))
    return rolled, aim


def _area_hits(ctx: S.StepCtx, hits: Sequence[tuple], aim: tuple | None) -> None:
    """A hit's slots on each one an area hit (9 to 19, the held object's break and the actor's own steps apart)."""
    for t, _, crit, margin in hits:
        one = dataclasses.replace(
            ctx,
            target=t,
            aim=aim,
            hit=True,
            crit=crit,
            margin=margin,
            dmg=[],
            extra=[],
            conds={"target": [], "self": []},
            while_out=[],
            out_before=False,
        )
        _hit_lands(one, own=None, damage_to=9.5)


def _resolve_shells(ctx: S.StepCtx, close: Callable[[], None], aims: Sequence[tuple] | None) -> Events:
    """An area action of several hits: each shell an area coming down of its own, then the actor's steps once.

    Each shell is a `HitBegins` (on its aim: `aims` in order, the rest on the first, else on `ctx.aim`), then as an
    area's: its attack, a defense for each one caught, its own damage roll dealt to each it hit, its pushes from its
    own origin, or its `on_miss` when it hit nobody. A later shell whose area catches nobody is lost (`HitLost`, no
    dice). The cost was paid once; the actor's own steps play once, when any shell hit.
    """
    actor, a, ev, grid = ctx.actor, ctx.a, ctx.ev, ctx.grid
    order = hit_order(Q.hits(a), aims, ctx.aim)
    ctx.held = ctx.sa.get("holding")
    rolled: list[tuple] = []
    for i, cell in enumerate(order, 1):
        aim = tuple(cell) if cell is not None else None
        ev.emit(EV.HitBegins(actor=fid(actor), target=None, aim=aim, hit=i, of=len(order)))
        cells = area_cells(actor, a, aim, grid)
        if i > 1 and not caught_in(actor, cells, area_origin(actor, a, aim), ctx.scene):
            ev.emit(EV.HitLost(actor=fid(actor), target=None, hit=i, reason=HIT_LOST_NOBODY))
            continue
        ctx.extras.pop("area_damage", None)  # each shell rolls its own damage
        shell, aim = _area_strike(ctx, aim)  # from here on, the shell is where it landed
        rolled += shell
        if hits := [r for r in shell if r[1]]:
            _area_hits(ctx, hits, aim)
        else:
            miss = dataclasses.replace(ctx, aim=aim, hit=False, crit=False, conds={"target": [], "self": []})
            S.run(miss, 8, 9)  # the price of this shell's miss
            _flush(miss, "self")
        S.run(dataclasses.replace(ctx, aim=aim), 19.5, 20)  # what this shell leaves on the floor, hit or miss
    ctx.extras.pop("area_damage", None)
    _area_result(ctx, rolled)
    if ctx.hit:
        _own_steps(ctx)
    close()
    ev.scratch["actor_state"] = band(actor)
    return ev


def hit_order(n: int, given: Sequence | None, first: object) -> list:
    """Each of `n` hits' target (or aim): `given` in order, the rest on the first of them (none given: `first`)."""
    out = list(given or ())[:n]
    return out + [out[0] if out else first] * (n - len(out))


# why a later hit finds nobody (HitLost.reason)
HIT_LOST_DEAD, HIT_LOST_FLED, HIT_LOST_REACH, HIT_LOST_NOBODY = "dead", "fled", "out_of_reach", "nobody"


def hit_lost(actor: dict, a: dict, target: dict, grid: dict, *, killed: frozenset[str] = frozenset()) -> str | None:
    """Why a later hit of `a` on `target` finds nobody (dead, fled, out of the action's range), None when it can land.

    Only these: the cost is paid and the actor's state may have changed since why_not(). The down are still hit, and
    so is the body of one this very action killed (`killed`: their ids), where it lies (a blow on the body).
    """
    if dead(target) and fid(target) not in killed:
        return HIT_LOST_DEAD
    if position(target) is None:
        return HIT_LOST_FLED
    if position(actor) is None:
        return None
    ranges = a.get("range", RANGES)
    if dead(target):  # the body: next to the actor is within a close blow's reach (a clinch ends with a death)
        near = foot_dist(cells_of(actor), cells_of(target), grid) == 1
        return (
            None
            if (near and {"striking", "clinch"} & set(ranges)) or (not near and "apart" in ranges)
            else HIT_LOST_REACH
        )
    if band_between(actor, target, grid) not in ranges:
        return HIT_LOST_REACH
    return None


def _resolve_multi(ctx: S.StepCtx, close: Callable[[], None], targets: Sequence[dict] | None) -> Events:
    """An action of several hits on one defender each: each hit a contest of its own, the actor's own steps once.

    Each hit is a `HitBegins`, then (when its target is still there to be hit: hit_lost()) the roll as for one
    defender (a charge counts for the first only) and, on a hit, the slots a hit plays on its defender, or on a miss
    that hit's `on_miss`. A hit on the body of one an earlier hit of this action killed rolls as ever and, on a hit,
    deals only its damage (body_blow()): the overkill grows, nothing else happens to a corpse. The actor's own steps
    play once after the last, those of `on_hit` when any landed and of `on_crit` when any was a crit; the result is
    the best of the hits'.
    """
    actor, a, ev = ctx.actor, ctx.a, ctx.ev
    order = hit_order(Q.hits(a), targets, ctx.target)
    ctx.held = ctx.sa.get("holding")
    alive = {fid(t) for t in order if not dead(t)}  # who this action may kill (and then go on hitting)
    results: list[tuple[bool, bool, int | None]] = []
    for i, t in enumerate(order, 1):
        ev.emit(EV.HitBegins(actor=fid(actor), target=fid(t), aim=None, hit=i, of=len(order)))
        killed = frozenset(fid(x) for x in order if fid(x) in alive and dead(x))
        if i > 1 and (why := hit_lost(actor, a, t, ctx.grid, killed=killed)):
            ev.emit(EV.HitLost(actor=fid(actor), target=fid(t), hit=i, reason=why))
            continue
        one = dataclasses.replace(
            ctx,
            target=t,
            charged=ctx.charged and i == 1,  # the run ended before the first blow
            dmg=[],
            extra=[],
            conds={"target": [], "self": []},
            while_out=[],
            out_before=False,
        )
        one.hit, one.crit, one.margin = _contest(
            actor, a, t, sa=ctx.sa, charged=one.charged, scene=ctx.scene, sides=ctx.sides, grid=ctx.grid,
            dice=ctx.dice, ev=ev,
        )  # fmt: skip
        results.append((one.hit, one.crit, one.margin))
        if fid(t) in killed:
            if one.hit:
                body_blow(one)
            continue
        _fly(one)
        if one.hit:
            _hit_lands(one, own=None)
        else:
            S.run(one, 8, 9)  # the price of this blow's miss
            _flush(one, "self")
    ctx.hit = any(h for h, _, _ in results)
    ctx.crit = any(c for h, c, _ in results if h)
    ctx.margin = max((m for _, _, m in results if m is not None), default=None)
    if not Q.auto(a):  # an automatic action's result stays "auto"
        ev.result = "crit" if ctx.crit else "hit" if ctx.hit else "miss"
    if ctx.hit:
        _own_steps(ctx)
    close()
    ev.scratch["actor_state"], ev.scratch["target_state"] = band(actor), band(ctx.target)
    return ev


def body_blow(ctx: S.StepCtx) -> None:
    """A hit of several on the body of one an earlier hit of the action killed: its damage only, past the death line.

    The damage slots roll it (the crit's +2 counted) and hurt() deals it through the body's resistances: a `Damaged`,
    no second `Died`, no nerve. Nothing else of the hit (moves, conditions, a hold, a heal) is played on a corpse.
    """
    S.run(ctx, 9, 10)
    if ctx.dmg:
        hurt(ctx.target, ctx.dmg, ctx.dice, ctx.ev, spot=ctx.spot)


def area_opposed(actor: dict, a: dict, target: dict, aim: Sequence[int] | None, grid: dict | None = None) -> Opposed:
    """What an area action will roll against `target`, one of those it catches: the one attack against their defense.

    The terms _resolve_area() adds (the attack once, the defense with the cover, the dark and the height from the
    area's origin), the actor's at the roll of the turn as opposed_scene() takes them (the turn's start, the cost).
    """
    grid = grid or default_grid()
    s = st(actor)
    left = min(s["max_stamina"], s["stamina"] + (0 if "winded" in s["conditions"] else 1)) - a.get("cost", 0)
    ctx: dict = {}
    ar = _area_attack_side(actor, a, grid=grid, ctx=ctx, ahead={"stamina": left, "skip": ("guarding", "bracing")})
    origin = area_origin(actor, a, aim)
    dr, _ = _defense_roll(actor, a, target, grid=grid, die=0, ctx=ctx, origin=origin)
    return Opposed(ar.total, dr.total, margin_thresholds(a, held=s.get("holding")))


def nearest_cell(c: dict, cell: Sequence[int]) -> tuple:
    """The cell of `c`'s footprint nearest `cell` (the first in reading order on a tie)."""
    return min(cells_of(c), key=lambda x: (cell_dist(x, tuple(cell)), x[1], x[0]))


def _cushion(target: dict, parts: list[tuple[str, int]], *, grid: dict, ev: Events) -> list[tuple[str, int]]:
    """The hit's parts once soft ground has taken its share (a `Cushioned`: the cell's name).

    When the hit threw, dragged or pushed the target, or left them prone, and they end on a soft cell, its `soft`
    comes off the physical parts, in order (softened()); else the parts as they were.
    """
    moved = ev.has(EV.Landed) or ev.has(EV.Dragged) or any(e.to is not None for e in ev.of(EV.Pushed))
    prone = ev.has(EV.ConditionApplied, who=fid(target), condition="prone", cause="action")
    cell = soft_cell(target, grid)
    physical = any(kind in PHYSICAL_DAMAGE for kind, _ in parts)
    soft = soft_at(cell, grid) if physical and (moved or prone) else 0
    if not soft:
        return parts
    ev.emit(EV.Cushioned(who=fid(target), feature=shown_entry(grid, cell, traps_of(target))["name"]))
    return softened(parts, soft)


def _blow_lands(ctx: S.StepCtx, *, was_out: bool) -> None:
    """The hit's heal, its damage (and the wake it brings), its kill, its submission, compulsion and flight.

    A submission counts on a defender who can act, and on one who already couldn't (pinned while down or out cold),
    not on one this very blow put down or out.
    """
    target, ev, dice = ctx.target, ctx.ev, ctx.dice
    ctx.out_before = not can_act(target)
    S.run(ctx, 16, 17)  # the heal, the held consumable
    if ctx.dmg:
        dealt = hurt(target, ctx.dmg, dice, ev, spot=ctx.spot)
        if was_out and dealt >= WAKE_DAMAGE["unconscious"] and "unconscious" in st(target)["conditions"]:
            wake(target, ev, dice)  # a hard enough hit snaps them out of it
    S.run(ctx, 17, 18)  # a death with no wound
    S.run(ctx, 18, 19)  # the hold, the compulsion, the flight


# --------------------------------------------------------------------------- places in words (narration)

NEAR_PLACE = 3  # a feature this many cells away (or fewer) is "near"; at 0 or 1 it is "by"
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
    if cell is None or t_cell is None:
        return None
    if foot(actor) > 1 or foot(target) > 1 or any(foot(o) > 1 for o in chars):
        ac, tc = square(tuple(cell), foot(actor)), square(tuple(t_cell), foot(target))
        return _big_flank(ac, tc, actor, target, chars=chars, sides=sides)
    if cell_dist(cell, t_cell) != 1:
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
    facts: dict,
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
    """The actor's move this turn as facts for the narrator , or None.

    The actor's move this turn as facts for the narrator , or None when they ended where they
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
    tn = fid(target) if t is not None else None
    d0 = d1 = None
    if t is not None:
        na, nt = foot(actor), foot(target)
        d0 = foot_dist(square(start, na), square(t, nt), stairs=False)
        d1 = foot_dist(square(end, na), square(t, nt), stairs=False)
        if d1 == 1 < d0:
            mv["toward"] = tn
        elif d1 > d0:
            mv["away"] = tn
    mv["place"] = place_of(end, grid)
    if facts.get("dragged"):
        mv = {"from": mv["from"], "to": mv["to"], "dragging": fid(target), "how": "drag", "place": mv["place"]}
        if mv["place"]["rel"] in ("by", "near"):
            mv["feature"] = mv["place"]["name"]
        return mv
    how, kw = _move_how(
        facts, actor, target, chars, grid, start=start, end=end, t=t, d0=d0, d1=d1, obj=obj, ground=ground, sides=sides
    )
    mv.update(how=how, **kw)
    return mv


def _move_how(
    facts: dict,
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
        row := _how_at_target(facts, actor, target, chars, grid, start=start, end=end, t=t, d0=d0, d1=d1, sides=sides)
    ):
        return row
    if row := _how_on_the_way(facts, obj, ground, start, end):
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
    facts: dict,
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
    if facts.get("charged"):
        return "charge", {}
    if (
        d1 == 1
        and (ally := flanker_at(end, t, actor, target, chars, sides=sides))
        and not flanker_at(start, t, actor, target, chars, sides=sides)
    ):
        return "flank", {"ally": fid(ally)}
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
    facts: dict,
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
    if facts.get("crossed"):
        return "climb", {"feature": facts["crossed"]}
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
    for i in (*(command.targets or ()), command.target, command.actor):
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


NO_ITEM = {"name": "no such item", "tags": []}  # what an item index outside the actor's pack names: in no pack


def item_entries(c: dict, a: dict) -> list:
    """The list of `c`'s that a command's `item` indexes for action `a`: the worn gear (a take-off), else the pack."""
    return worn_of(c) if Q.item_list(a) == "worn" else pack_of(c)


def item_slot(c: dict, a: dict, o: dict | None) -> int | None:
    """The index of `o` in the list `a`'s `item` indexes (item_entries()): the entry itself, else an equal one."""
    if o is None:
        return None
    items = item_entries(c, a)
    same = next((i for i, x in enumerate(items) if x is o), None)
    return same if same is not None else next((i for i, x in enumerate(items) if x == o), None)


def _command_object(state: FightState, scene: Scene, command: Command) -> dict | None:
    """The object a command carries.

    The actor's own pack entry (worn piece, for a take-off) for an `item` (NO_ITEM for an index outside the list);
    else the scene's own ground entry for an index (or for the state's own entry), else the new object.
    """
    if command.item is not None:
        actor = scene.by_id[command.actor]
        items = item_entries(actor, _command_action(actor, command))
        return items[command.item] if 0 <= command.item < len(items) else NO_ITEM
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
        "aim": command.aim,
        "content": command.content,
        "targets": [scene.by_id[t] for t in command.targets] if command.targets else None,
        "aims": command.aims,
        "spot": command.spot,
    }


def resolve(state: FightState, command: Command, dice: D.Dice) -> tuple[FightState, EV.Outcome]:
    """Resolve one command on `state`: the new state and the outcome. `state` is never changed."""
    scene, actor, target = _command_scene(state, command, copy_it=True)
    a = _command_action(actor, command)
    obj = _command_object(state, scene, command)
    with seen_traps(scene.traps):
        out_ = resolve_scene(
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
    return scene.freeze(), dataclasses.replace(out_, spot=command.spot)


def step(state: FightState, command: Command, dice: D.Dice) -> tuple[FightState, EV.Outcome]:
    """A whole turn: resolve() then cleanup() of the scene the command played on (the unit a session logs)."""
    scene, actor, target = _command_scene(state, command, copy_it=True)
    a = _command_action(actor, command)
    obj = _command_object(state, scene, command)
    with seen_traps(scene.traps):
        out_ = resolve_scene(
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
    return scene.freeze(), dataclasses.replace(out_, cleanup=tuple(notes), spot=command.spot)


def why_not(state: FightState, command: Command, *, skip_base: bool = False) -> str | None:
    """Why the command isn't legal on `state` (None: it is). Nothing is changed."""
    scene, actor, target = _command_scene(state, command, copy_it=False)
    a = _command_action(actor, command)
    if why := hits_shape_problem(a, command) or spot_problem(a, command.spot):
        return why
    with seen_traps(scene.traps):

        def one(t: dict | None, aim: tuple | None) -> str | None:
            return why_not_scene(
                a,
                actor,
                t,
                scene.env,
                _command_object(state, scene, command),
                scene.fighters,
                scene.by_id.get(command.compel_target) if command.compel_target else None,
                to=command.to,
                then=command.then,
                sides=scene.sides,
                grid=scene.grid,
                skip_base=skip_base,
                aim=aim,
                content=command.content,
            )

        if why := one(target, command.aim):
            return why
        for t in dict.fromkeys(command.targets or ()):  # each other fighter a hit goes to, checked as the target is
            if t != command.target and (why := one(scene.by_id[t], command.aim)):
                return f"the hit on {scene.by_id[t]['name']}: {why}"
        for aim in dict.fromkeys(command.aims or ()):  # each other cell a shell falls on, checked as the aim is
            if aim != command.aim and (why := one(target, aim)):
                return f"the shell on {fmt_cell(aim)}: {why}"
        return None


SPOT_REFUSED = re.compile(r"\d|[.!?;:\n]|\b(?:turn|round)s?\b", re.IGNORECASE)


def spot_problem(a: dict, spot: str | None) -> str | None:
    """Why `spot` can't say where action `a` is aimed on the body (None: it can, or there is none).

    Only an action with `hit_spot` takes one, and it is a few words the narrator's summary can hold: no digit, no game
    word, no sentence of its own.
    """
    if spot is None:
        return None
    if not a.get("hit_spot"):
        return f"{a['id']} doesn't take where it hits (hit_spot)"
    if len(spot) > SPOT_MAX:
        return f"where it hits: keep it to {SPOT_MAX} characters"
    if SPOT_REFUSED.search(spot):
        return "where it hits: a few words, with no numbers, no full stops and no 'turn' or 'round'"
    return None


ONE_TARGET = "this action strikes one target"
ONE_PLACE = "this action strikes one place"


def hits_shape_problem(a: dict, command: Command) -> str | None:
    """why_not() of a command's `targets` and `aims`: no more than the hits, one fighter or cell unless `spread`.

    `targets` is for an action on an opponent, `aims` for an area. None when they fit (or are absent).
    """
    n = Q.hits(a)
    for given, first, name, one, fits in (
        (command.targets, command.target, "targets", ONE_TARGET, not Q.area(a) and a.get("target") != "self"),
        (command.aims, command.aim, "aims", ONE_PLACE, bool(Q.aims(a))),
    ):
        if given is None:
            continue
        if not fits:
            return f"{a['id']} takes no {name}"
        if len(given) > n:
            return f"more {name} than hits ({len(given)}/{n})"
        if not Q.spread(a) and any(x != first for x in given):
            return one
    return None


def upkeep(state: FightState, actor_id: str, dice: D.Dice) -> tuple[FightState, EV.Outcome]:
    """The turn of a fighter who can't act (upkeep_scene()): the new state and the outcome."""
    scene = state.thaw()
    with seen_traps(scene.traps):
        out_ = upkeep_scene(scene.by_id[actor_id], dice, scene.grid, scene.fighters)
    return scene.freeze(), out_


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


def set_range(state: FightState, a: str, b: str, r: str) -> FightState:
    """Fighters `a` and `b` placed to be `r` apart (set_range_scene()), everyone else present kept clear.

    The clinch relation is added, or every grapple between the two ends; grapples the move breaks end with it.
    """
    scene = state.thaw()
    set_range_scene(scene.by_id[a], scene.by_id[b], r, grid=scene.grid)
    return scene.freeze()


def grapple(state: FightState, kind: str, holder: str, held: str, **fields: object) -> FightState:
    """A grapple relation added between fighters `holder` and `held` (grapple_scene(): ValueError when it can't be)."""
    scene = state.thaw()
    grapple_scene(kind, scene.by_id[holder], scene.by_id[held], **fields)
    return scene.freeze()


def object_overrides(o: Mapping) -> dict:
    """What a scenario's object sets over its common object's (schema.OBJECT_OVERRIDES: a count, contents, a lock)."""
    return {k: copy.deepcopy(o[k]) for k in schema.OBJECT_OVERRIDES if o.get(k) is not None}


def spawn_object(
    state: FightState, name: str, count: int = 1, at: tuple[int, int] | None = None, fields: Mapping | None = None
) -> FightState:
    """`count` instances of the common object `name` on the ground (on `at`, else near the map's centre).

    `fields`: what each instance has of its own over the template (object_overrides(): a count, contents, a lock).
    """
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
    new = [dict(copy.deepcopy(tpl), **copy.deepcopy(dict(fields or {})), at=list(c)) for c in cells]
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
    spec = Q.compel(a)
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
    loaded = {fid(c) for c in scene}
    if Q.vs_clinchers(a) and (missing := sorted(set(clinch_partners(actor)) - loaded)):
        return {
            "error": "more sheets needed",
            "reason": (
                f"{actor['name']} is in a clinch with "
                f"{', '.join(scene_name(actor.scene, n) for n in missing)}: pass the sheet(s) with --with"
            ),
            "action": a["id"],
        }
    if target and (Q.interrupt(a) is not None or a.get("requires", {}).get("target_pins_someone")):
        grips = {
            n
            for g in target.scene.grapples
            if fid(target) in (g["holder"], g["held"])
            for n in (g["holder"], g["held"])
        }
        if missing := sorted(grips - loaded):
            return {
                "error": "more sheets needed",
                "reason": (
                    f"{target['name']} is in a grapple with "
                    f"{', '.join(scene_name(target.scene, n) for n in missing)}: pass the sheet(s) with --with"
                ),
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
    item = parse_item_arg(args.item, actor, a)
    content = args.content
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
    aim = parse_cell(args.aim, grid) if args.aim else None
    if aim is not None and not Q.area(a) and not Q.jumps(a):
        msg = f"--aim: {a['id']} takes no aim (only an area action or a jump is aimed)"
        raise SystemExit(msg)
    targets = parse_targets_arg(args.targets, scene)
    aims = tuple(parse_cell(c.strip(), grid) for c in args.aims.split(";") if c.strip()) if args.aims else None
    command = Command(
        actor=actor,
        action=a["id"],
        target=target if a.get("target", "opponent") == "opponent" else None,
        others=None if Q.area(a) else tuple(fid(c) for c in scene),  # an area catches whoever is in the fight
        object=obj,
        compel_target=compel_t,
        to=to,
        then=then,
        away=away,
        land=land,
        env=env,
        item=item,
        aim=aim,
        content=content,
        targets=targets,
        aims=aims,
        spot=args.spot,
    )
    reason = why_not(state, command)
    if reason and not args.force:
        out({"error": "action not allowed", "reason": reason, "action": a["id"]})
        return 1
    dice = D.Dice(args.seed)
    if args.dry_run:
        new, outcome = step(state, command, dice)
    else:
        for c in scene:
            session.join(c.sheet)
        outcome = session.act(command, dice, forced=reason)
        for e in outcome.of(EV.Split):  # creature-split: the pieces come in, written into the fight's folder
            session.split(e.who, e.pieces)
        new = session.state
    notes = [EV.Note(kind="forced", text=f"forced: {reason}")] if reason else []
    from fights.engine import narration as N  # noqa: PLC0415  narration imports this module

    out(N.record(dataclasses.replace(outcome, events=(*outcome.events, *notes), cleanup=()), grid))
    return 0


def parse_targets_arg(raw: str | None, scene: Sequence[dict]) -> tuple[str, ...] | None:
    """`--targets A,B,...`: each hit's target by name or id, among the sheets of the scene (SystemExit otherwise)."""
    if not raw:
        return None
    out = []
    for name in (x.strip() for x in raw.split(",") if x.strip()):
        found = next((c for c in scene if name in (fid(c), c["name"]) or c["name"].lower() == name.lower()), None)
        if found is None:
            msg = f"--targets: no {name!r} in the scene (pass their sheet with --with)"
            raise SystemExit(msg)
        out.append(fid(found))
    return tuple(out)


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


def parse_item_arg(raw: str | None, actor: dict, a: dict | None = None) -> int | None:
    """A number -> that index of the actor's pack; a name -> the first entry of that name (any case).

    For a take-off, the list is what they wear (item_entries()).
    """
    if raw is None or not raw.strip():
        return None
    if raw.strip().lstrip("-").isdigit():
        return int(raw)
    worn = a is not None and Q.item_list(a) == "worn"
    pack = worn_of(actor) if worn else pack_of(actor)
    found = next((i for i, o in enumerate(pack) if o["name"].lower() == raw.strip().lower()), None)
    if found is None:
        where = "worn gear" if worn else "pack"
        msg = f"no '{raw}' in {actor['name']}'s {where} (in it: {[o['name'] for o in pack] or 'nothing'})"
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
    from fights.engine import narration as N  # noqa: PLC0415  narration imports this module

    out(N.record(args.session.upkeep(c, D.Dice()), args.session.grid))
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
            "range": reach_of(c),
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


def hold_view(c: dict) -> dict | None:
    """The submission hold on `c` as `status` prints it: {by, progress, locked}, or None."""
    g = hold_on(c)
    return {"by": g["holder"], "progress": g["progress"], "locked": bool(g["lock"])} if g else None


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
        from fights.engine import narration as N  # noqa: PLC0415  narration imports this module

        print(N.positions_prose(chars, session.grid, actor))
        return 0
    res = {fid(c): {**band(c), "hold": hold_view(c), **pack_view(c)} for c in chars}
    res["names"] = {fid(c): c["name"] for c in chars}
    if state.ground:
        res["_ground"] = list(state.ground)  # what lies on the floor, each with its cell
    res["fight"] = str(session.folder)  # whose state this is
    out(res)
    return 0


def pack_view(c: dict) -> dict:
    """The status command's pack of `c`: the items by name and the load against the capacity ("3/10")."""
    out = {"pack": [held_label(o) for o in pack_of(c)], "load": f"{pack_load(c)}/{capacity(c)}"}
    if worn_of(c):
        out["worn"] = [o["name"] for o in worn_of(c)]
    return out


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
    p.add_argument("--common", help="folder (or one file) of common actions (default: <setting>/common/actions/)")
    p.add_argument("--map", help="the map: a file or a map's name (default: the map named Arena)")
    p.add_argument(
        "--fight",
        metavar="DIR",
        help="the folder of the fight whose state (statuses and the ground, fight.state) is read and written "
        "(default: cli/ in the saves root)",
    )
    p.add_argument(
        "--common-objects", help="folder (or one file) of common objects (default: <setting>/common/objects/)"
    )
    p.add_argument(
        "--common-creatures", help="folder (or one file) of common creatures (default: <setting>/common/creatures/)"
    )
    ST.add_argument(p)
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
        "--item",
        metavar="N|NAME",
        help="pack item to draw, use or put on (draw, use_packed, use_packed_on, wear): its index in the actor's "
        "pack, or a name (the first of that name); for take_off a worn piece",
    )
    s.add_argument(
        "--content",
        type=int,
        metavar="N",
        help="what to take from the container --object names (loot): the index of one of its contents, from 0",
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
    s.add_argument(
        "--aim",
        metavar="X,Y",
        help="the cell an area action is aimed at (a burst's centre, a line's or a cone's direction; X,Y,LEVEL above "
        "the ground level); not for an around",
    )
    s.add_argument(
        "--spot",
        metavar="WORDS",
        help="where on the body the blow is aimed ('the jaw'), for an action with hit_spot: the narrator's words and "
        "the torn clothes, no rule",
    )
    s.add_argument(
        "--targets",
        metavar="A,B,...",
        help="each hit's target of an action of several hits, in order (names or ids; their sheets in the scene); "
        "the hits left out go to the first",
    )
    s.add_argument(
        "--aims",
        metavar="X,Y;X,Y;...",
        help="each shell's cell of an area action of several hits, in order; the shells left out fall on the first",
    )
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
    ST.activate_from(p, args)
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


def __getattr__(name: str) -> object:
    """`R.expect`, `R.expect_scene`, `R.expect_cells`: what a move would do, in expect.py (which reads this module)."""
    if name in ("expect", "expect_scene", "expect_cells"):
        from fights.engine import expect as X  # noqa: PLC0415  expect.py imports this module

        return getattr(X, name)
    msg = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(msg)
