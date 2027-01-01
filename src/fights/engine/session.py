"""A fight folder with its current state: the one mutable thing in the engine.

A `Session` holds the fight's `FightState` and its folder. Every change to the state goes through one of its methods,
which computes the new state with the engine's pure functions and commits it: one entry appended to the command log
(`fight.commands`, JSON lines) and `fight.state` rewritten. The log holds the opening state, then one entry per change
with the dice an `act` or `upkeep` rolled, so a fight can be replayed (`replay()`) and its last change taken back
(`Session.undo()`).

`fight.state` (version 7): `{"version": 7, "seq", "fighters": {id: status}, "present", "ground", "grapples",
"terrain", "sides", "env", "turns"?, "scenario"?, "map"?}`. `grapples` are the clinch, pin and hold relations by
fighter id; nothing stores a range. Older files (by name, by id, with the grapples in the statuses, none at all) are
migrated on read. `turns` and `scenario` are the fight screen's (whose turn it is; the scenario's progress, the round
included): the engine carries them and reads none.
"""

from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from dataclasses import dataclass, replace
from itertools import dropwhile
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import arrange as AR
from fights.engine import dice as D
from fights.engine import filenames as FN
from fights.engine import falls as FL
from fights.engine import marks as MK
from fights.engine import resolve as R
from fights.engine import rips as RIPS
from fights.engine import split as SP
from fights.engine.state import Command, Defs, FightState, Fighter, Traps, Turns, copy_status

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from fights.engine.events import Outcome
    from fights.engine.state import Library, Scene

COMMANDS = "fight.commands"  # in a fight's folder: JSON lines, the header then one entry per change
COMMANDS_FORMAT = 1
BOOKKEEPING = frozenset({"say", "tell", "shelved", "turn", "edited"})  # entries that change no marks (marks_before())
EDIT_OP = "edited"  # a fighter edited by hand (arrange()), after its entries: the narrator starts afresh from here
# a told line's keys beside its text: what the player asked of it, then what the screen shows of it (its turns' numbers,
# the autopsies found in it, what was asked for in words) and how its deaths were told (deaths.Treatment.record())
ABOUT = frozenset({"still", "finishers", "aftermath", "autopsy", "turns", "autopsies", "notes", "deaths", "questions"})
TELL_OP = "tell"  # a narrated line (llm-narration): its text, the entry its window covers through, the model
SHELVED_OP = "shelved"  # a narrated line no longer told: the `tell` entry's keys and `why` (REWRITTEN or TAKEN_BACK)
REWRITTEN, TAKEN_BACK = "rewritten", "taken back"


def is_hidden(e: Mapping) -> bool:
    """Whether the narrated line `e` is out of sight: as the player set it (Session.hide()), else once shelved."""
    return bool(e.get("hidden", e["op"] == SHELVED_OP))


class ReplayError(Exception):
    """A replay that can't follow its log (a die the log doesn't have, an entry that won't apply)."""


@dataclass(frozen=True, slots=True)
class Undone:
    """A turn taken back (`Session.undo_turn()`): its number, who played it and the log entries that were dropped."""

    no: int
    actor: str | None
    entries: list[dict]
    tail: tuple[tuple[str, bool], ...] = ()  # the narrator lines from the first dropped one on, and whether each stays
    seq: int = 0  # the log's entries just after the rewind, before the narrated lines were written again

    def says(self) -> list[str]:
        """The narrator lines the dropped entries held (`say` and `tell`), oldest first."""
        return [e["text"] for e in self.entries if e.get("op") in {"say", TELL_OP}]


# --------------------------------------------------------------------------- dice


class RecordingDice:
    """Dice that keep every roll they serve: `[name, who, spec, value]` (who: the fighter's id), for the log."""

    def __init__(self, dice: D.Dice) -> None:
        """Record the rolls of `dice`."""
        self.dice = dice
        self.rolls: list[list] = []

    def roll(self, name: str, who: dict | None, spec: str = "1d10") -> int:
        """The roll of the dice underneath, recorded."""
        v = self.dice.roll(name, who, spec)
        self.rolls.append([name, who.get("_id") if who is not None else None, spec, v])
        return v

    def pair(self, actor: dict, target: dict, diff: int, marks: tuple[int, ...]) -> tuple[int, int]:  # noqa: ARG002
        """The attack die, then the defense die: two rolls, recorded one by one."""
        return self.roll("attack", actor), self.roll("defense", target)

    def tiebreak(self, name: str, who: dict | None) -> float:
        """The tie-break of the dice underneath, recorded."""
        v = self.dice.tiebreak(name, who)
        self.rolls.append([name, who.get("_id") if who is not None else None, "tiebreak", v])
        return v

    def __getattr__(self, name: str) -> object:
        """Anything else (draws, asked, ...) is the dice underneath's."""
        return getattr(self.dice, name)


class ReplayDice:
    """Dice that hand back the rolls a log recorded, in order, and fail where the replay asks for something else."""

    def __init__(self, rolls: Sequence[Sequence], where: str = "replay") -> None:
        """Serve `rolls` (RecordingDice's); `where` names the entry in the errors."""
        self.rolls = list(rolls)
        self.where = where
        self.at = 0

    def _next(self, name: str, who: dict | None, spec: str) -> float:  # noqa: ARG002  who: a replay checks name and spec
        if self.at >= len(self.rolls):
            msg = f"{self.where} rolled {name} {spec} and the log has no more rolls"
            raise ReplayError(msg)
        want_name, _who, want_spec, value = self.rolls[self.at]
        if (want_name, want_spec) != (name, spec):
            msg = f"{self.where} rolled {name} {spec}, the log has {want_name} {want_spec}"
            raise ReplayError(msg)
        self.at += 1
        return value

    def roll(self, name: str, who: dict | None, spec: str = "1d10") -> int:
        """The next recorded roll, which must be this one."""
        return int(self._next(name, who, spec))

    def pair(self, actor: dict, target: dict, diff: int, marks: tuple[int, ...]) -> tuple[int, int]:  # noqa: ARG002
        """The next two recorded rolls, which must be the attack die and the defense die."""
        return self.roll("attack", actor), self.roll("defense", target)

    def tiebreak(self, name: str, who: dict | None) -> float:
        """The next recorded tie-break, which must be this one."""
        return float(self._next(name, who, "tiebreak"))

    def finished(self) -> bool:
        """Every recorded roll was used."""
        return self.at == len(self.rolls)


# --------------------------------------------------------------------------- views


class LiveFighter(Fighter):
    """A fighter of a session as the app and the tests hold them: its status is always the session's current one.

    One per fighter and session (`Session.fighter()`), so identity comparisons work across commits. `.scene` is a
    read-only look at the current state; the rules that change a status go through the session's methods.
    """

    __slots__ = ("fid", "session")

    def __init__(self, session: Session, sheet: Mapping) -> None:
        """The live view of `sheet`'s fighter in `session`."""
        self.session = session
        self.fid = sheet["_id"]
        self.sheet = sheet
        self._gear = None

    def __setitem__(self, key: str, value: object) -> None:
        """Set a key of the fighter's own sheet (arranging a fighter before the fight, e.g. its side in a test)."""
        self.sheet[key] = value  # type: ignore[index]

    @property
    def status(self) -> dict:
        """The session's current status of this fighter."""
        return self.session.state.fighters[self.fid]

    @property
    def scene(self) -> Scene:  # type: ignore[override]  a property over the base class's slot
        """A read-only look at the session's current state, this fighter's view in it."""
        return self.session.view_scene()

    def __reduce__(self) -> tuple:
        """Pickled as a plain Fighter of the state as it is now (the AI's playout workers: playpool)."""
        return Fighter, (self.sheet, self.status, self.scene)


# --------------------------------------------------------------------------- the state file


def state_record(state: FightState, seq: int = 0) -> dict:
    """The state as `fight.state` keeps it (version 7), cells as files write them."""
    grid = state.defs.grid
    out = {
        "version": R.STATE_VERSION,
        "seq": seq,
        "fighters": {i: R.status_cells(copy.deepcopy(s), R.from_cell, None, grid) for i, s in state.fighters.items()},
        "present": [i for i in state.fighters if i in state.present],
        "ground": R.ground_record(state.ground, grid),
        "grapples": copy.deepcopy(list(state.grapples)),
        "terrain": R.traps_record(state.traps, grid),
        "sides": dict(state.sides),
        "env": sorted(state.env),
    }
    if state.turns is not None:
        out["turns"] = state.turns.record()
    if state.scenario is not None:
        out["scenario"] = copy.deepcopy(dict(state.scenario))
    if state.marks:
        out["marks"] = MK.record(state.marks, grid)
    if state.spills:
        out["spills"] = R.spills_record(state.spills, grid)
    if R.leveled(grid) and grid.get("path"):
        out["map"] = grid["path"]
    return out


def state_from_record(rec: Mapping, defs: Defs, where: object = "fight.state") -> FightState:
    """The state a record keeps (cells back to the engine's); who has no sheet in `defs` isn't present.

    A record from before version 5 has the grapples in its statuses (`range`, `pinned_by`, ...): they become relations
    (R.migrate_grapples()).
    """
    grid = defs.grid
    fighters = {i: R.status_cells(copy.deepcopy(s), R.to_cell, where, grid) for i, s in rec["fighters"].items()}
    legacy = R.migrate_grapples(fighters, grid)
    grapples = copy.deepcopy(rec["grapples"]) if isinstance(rec.get("grapples"), list) else legacy
    ground = [R.object_cells(o, R.to_cell, where, grid) for o in copy.deepcopy(rec.get("ground", []))]
    R.place_pool(ground, grid)
    return FightState(
        defs=defs,
        fighters=fighters,
        present=frozenset(i for i in rec.get("present", []) if i in fighters),
        ground=tuple(ground),
        grapples=tuple(grapples),
        traps=R.traps_from(rec.get("terrain") or {}, grid),
        sides=dict(rec.get("sides", {})),
        env=frozenset(rec.get("env", [])),
        turns=Turns.from_record(rec["turns"]) if isinstance(rec.get("turns"), dict) else None,
        scenario=copy.deepcopy(rec["scenario"]) if isinstance(rec.get("scenario"), dict) else None,
        marks=MK.from_record(rec.get("marks"), grid),
        spills=R.spills_from(rec.get("spills"), grid),
    )


def _read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        msg = f"{path}: invalid JSON ({e})"
        raise SystemExit(msg) from e


def _old_settings(folder: Path, index: dict[str, str]) -> dict | None:
    """What a fight folder's `fight.settings` says that fight.state now keeps: present sheets, sides, scene tags."""
    path = folder / R.SETTINGS_FILE
    if not path.exists():
        return None
    data = _read_json(path)
    if not isinstance(data, dict):
        return None
    sides = dict(data.get("sides") or {})
    if "version" not in data:  # keyed by names
        sides = {index[n]: v for n, v in sides.items() if n in index}
    env = [t for t in str(data.get("env", "")).split(",") if t]
    return {"present": [Path(f).stem for f in data.get("sheets", []) if isinstance(f, str)], "sides": sides, "env": env}


def _old_scenario(folder: Path, sheet_paths: Sequence[str | Path], index: dict[str, str] | None) -> dict | None:
    """The scenario progress `fight.settings` kept before it moved into the state: `scenario_state`, else its `round`.

    A settings file without `version` holds names: the scenario state goes through `objectives.migrate_state` (with
    `index`, name -> id, made from the folder when not given). None when the file says neither.
    """
    path = folder / R.SETTINGS_FILE
    data = _read_json(path) if path.exists() else None
    if not isinstance(data, dict):
        return None
    if isinstance(data.get("scenario_state"), dict):
        if "version" in data:
            return dict(data["scenario_state"])
        from fights.engine import objectives as OB  # noqa: PLC0415  objectives imports resolve, as this module does

        return OB.migrate_state(data["scenario_state"], index or R.name_index(folder, sheet_paths))
    r = data.get("round")
    return {"round": r} if isinstance(r, int) and r >= 1 else None


def _v3_record(folder: Path, data: Mapping, sheet_paths: Sequence[str | Path]) -> dict:
    """A current record from a version-3 one: the same, plus the scenario progress from the folder's settings."""
    out = dict(data)
    out["version"] = R.STATE_VERSION
    if (scenario := _old_scenario(folder, sheet_paths, None)) is not None:
        out["scenario"] = scenario
    return out


def _migrated_record(folder: Path, data: Mapping | None, sheet_paths: Sequence[str | Path]) -> dict:
    """A current record from whatever the folder holds: a version-2 or name-keyed state, or only a fight.settings.

    Older files give `present`, `sides` and `env` through the folder's `fight.settings` when it has them (the fight
    screen's fights), else everyone recorded is present with the sheets' own sides and no scene tags.
    """
    index = R.name_index(folder, sheet_paths) if data is None or "version" not in data else {}
    if data is None:  # a fight from before fight states: the sheets' leftovers
        listed = [*map(Path, sheet_paths), *R.settings_sheets(folder)]
        status = {}
        for p in listed:
            if (left := R.leftover_status(p)) is not None and p.stem not in status:
                status[p.stem] = R.status_ids(copy.deepcopy(left), index)
    elif "version" not in data:
        status = R.migrate_status(data["status"], index, R.STATE)
    else:
        status = data["status"]
    old = _old_settings(folder, index) or {}
    present = [i for i in old["present"] if i in status] if old else list(status)
    out = {
        "fighters": status,
        "present": present,
        "ground": data.get("ground", []) if data else [],
        "terrain": (data.get("terrain") or {}) if data else {},
        "sides": old.get("sides", {}),
        "env": old.get("env", []),
    }
    if (scenario := _old_scenario(folder, sheet_paths, index)) is not None:
        out["scenario"] = scenario
    return out


V3 = 3  # the oldest fight.state whose command log is kept


def read_state(folder: Path, sheet_paths: Sequence[str | Path] = ()) -> tuple[dict | None, bool]:
    """The record a fight folder holds, and whether it came from an older form (None: nothing there).

    A record of a version before 5 still has the grapples in its statuses (state_from_record() moves them); one before
    6 gets an empty pack for everyone (_with_packs()), one before 7 an empty `worn` (_with_worn()). A version-3 to
    version-6 file keeps its command log (the entries replay the same): only a form older than that starts a new one.

    `fight.state` of a newer version stops with a message; an invalid one names the file.
    """
    path = folder / R.STATE
    if not path.exists():
        if (folder / R.SETTINGS_FILE).exists():
            return _with_worn(_with_packs(_migrated_record(folder, None, sheet_paths))), True
        return None, False
    data = _read_json(path)
    if not isinstance(data, dict) or not (
        (isinstance(data.get("status"), dict) or isinstance(data.get("fighters"), dict))
        and isinstance(data.get("ground"), list)
    ):
        msg = f'{path}: expected an object with "fighters" (an object) and "ground" (a list)'
        raise SystemExit(msg)
    version = data.get("version", 1)
    if version > R.STATE_VERSION:
        msg = f"fight.state: version {version} is newer than this program"
        raise SystemExit(msg)
    if version == V3:
        return _with_worn(_with_packs(_v3_record(folder, data, sheet_paths))), False
    if V3 < version < R.STATE_VERSION:  # 4: the grapples in the statuses (state_from_record() moves them)
        return _with_worn(_with_packs(data)), False
    if version < R.STATE_VERSION:
        return _with_worn(_with_packs(_migrated_record(folder, data, sheet_paths))), True
    return data, False


def _with_worn(rec: Mapping) -> dict:
    """A record from before version 7 with an empty `worn` for every fighter (nobody wore anything then)."""
    out = dict(rec)
    out["fighters"] = {i: {**s, "worn": s.get("worn", [])} for i, s in rec["fighters"].items()}
    return out


def _with_packs(rec: Mapping) -> dict:
    """A record from before version 6 with an empty `pack` for every fighter (nobody carried anything then)."""
    out = dict(rec)
    out["fighters"] = {i: {**s, "pack": s.get("pack", [])} for i, s in rec["fighters"].items()}
    return out


# --------------------------------------------------------------------------- the session


class Session:
    """A fight's current state, its folder and its command log; every change goes through a method.

    `folder` None is a fight in memory (nothing written; `save()` says "no fight open"). `log` False keeps no command
    log (`fight.state` is still written). `history` holds the states before each entry still in memory, for `undo()`.
    """

    def __init__(
        self, state: FightState, folder: str | Path | None = None, *, seed: int | None = None, log: bool = True
    ) -> None:
        """A session on `state`; `folder` is where it is kept (None: in memory)."""
        self.state = state
        self.folder = Path(folder) if folder is not None else None
        self.seed = seed
        self.log_on = log
        self.entries: list[dict] = []
        self.history: list[FightState] = []
        self.seq = 0  # the last entry fight.state includes
        self.opening: dict | None = None  # the record the log starts from (set at the first entry)
        self._live: dict[str, LiveFighter] = {}
        self._dirty: set[str] = set()
        self._view: tuple[FightState, Scene] | None = None
        R.set_fight_map(state.defs.grid)

    # ------------------------------------------------------------------ views
    @property
    def grid(self) -> dict:
        """The fight's map."""
        return self.state.defs.grid

    @property
    def library(self) -> Library:
        """The fight's common pools."""
        return self.state.defs.library

    def view_scene(self) -> Scene:
        """A read-only look at the current state (made once per state)."""
        if self._view is None or self._view[0] is not self.state:
            self._view = (self.state, self.state.view())
        return self._view[1]

    def marks_before(self) -> tuple[dict, ...] | None:
        """The ground marks before the last change: the state before the newest entry that isn't bookkeeping.

        The marks the current state has beyond these are the ones that change made (a web client animates only
        those, web-mapview). A `say` or `turn` entry after an act is bookkeeping of the same change, so it is skipped.
        None when there is no such entry, or its state isn't kept in memory (a resumed session's earlier entries).
        """
        before, _entry = self.last_change()
        return tuple(before.marks) if before is not None else None

    def last_change(self) -> tuple[FightState | None, dict | None]:
        """The newest entry that isn't bookkeeping (BOOKKEEPING) and the state before it.

        (None, the entry) when its state isn't kept in memory (a resumed session's earlier entries); (None, None)
        with no such entry. marks_before() and the web's lying labels (web-lying-labels) read the change shown.
        """
        offset = len(self.entries) - len(self.history)
        last = next((i for i in range(len(self.entries) - 1, -1, -1) if self.entries[i]["op"] not in BOOKKEEPING), None)
        if last is None:
            return None, None
        return (self.history[last - offset] if last >= offset else None), self.entries[last]

    def fighter(self, fid: str) -> LiveFighter:
        """The live view of fighter `fid` (KeyError when the state has no sheet for them)."""
        sheet = self.state.defs.sheets[fid]
        live = self._live.get(fid)
        if live is None or live.sheet is not sheet:
            live = self._live[fid] = LiveFighter(self, sheet)
        return live

    @property
    def chars(self) -> list[LiveFighter]:
        """The fighters present, in join order, as live views."""
        return [self.fighter(i) for i in self.state.ids()]

    # ------------------------------------------------------------------ the commit point
    def _flush_edits(self) -> None:
        """Log the in-place edits made through edit() as `status` entries (at the next change or save)."""
        for fid in sorted(self._dirty & set(self.state.fighters)):
            entry = {"op": "status", "id": fid, "status": self._status_record(self.state.fighters[fid])}
            self._append(entry, self.state)
        self._dirty.clear()

    def _status_record(self, status: dict) -> dict:
        return R.status_cells(copy.deepcopy(status), R.from_cell, None, self.grid)

    def _append(self, entry: dict, new: FightState) -> None:
        """Append `entry` to the log (kept in memory, written to the file) and make `new` the current state."""
        if self.opening is None:
            self.opening = state_record(self.state)
        entry["n"] = len(self.entries) + 1
        self.entries.append(entry)
        self.history.append(self.state)
        self.state = new
        self.seq = entry["n"]
        if self.folder is not None:
            if self.log_on:
                self._write_log_line(entry)
            self._write_state()

    def _commit(self, entry: dict, new: FightState) -> None:
        """The one commit point: flush the edits made in place, then log `entry` and make `new` current."""
        self._flush_edits()
        self._append(entry, new)

    def _apply(self, entry: dict, state: FightState | None = None) -> None:
        """Commit `entry` with the state replay makes of it (OPS, from `state`, else the current one).

        Live and replay then agree by construction. `state` is the current state with what the entry can't carry
        (a sheet that joins) known already.
        """
        self._commit(entry, OPS[entry["op"]](self.state if state is None else state, entry, None))

    def _header(self, sheets_of: FightState | None = None) -> dict:
        """The log's first line: the sheets of `sheets_of` (else the current state), the map of the current one."""
        defs = (self.state if sheets_of is None else sheets_of).defs
        sheets = {i: s["_path"] for i, s in defs.sheets.items() if s.get("_path")}
        head = {"format": COMMANDS_FORMAT, "seed": self.seed, "opening": self.opening, "sheets": sheets}
        if self.grid.get("path"):
            head["map"] = self.grid["path"]
        return head

    def _write_log_line(self, entry: dict) -> None:
        path = self.folder / COMMANDS
        path.parent.mkdir(parents=True, exist_ok=True)
        fresh = not path.exists()
        with path.open("a", encoding="utf-8") as fh:
            if fresh:  # the sheets known before the first entry (a join's sheet is the entry's)
                fh.write(json.dumps(on_disk(self._header(self.history[-1]), self.folder), ensure_ascii=False) + "\n")
            fh.write(json.dumps(on_disk(entry, self.folder), ensure_ascii=False) + "\n")

    def _write_state(self) -> None:
        """The whole state file, atomically (a temporary file in the folder, then replace)."""
        self.folder.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.folder, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(on_disk(state_record(self.state, self.seq), self.folder), fh, indent=2, ensure_ascii=False)
            Path(tmp).replace(self.folder / R.STATE)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def save(self) -> None:
        """Write the state file as it is now (RuntimeError "no fight open" for a session in memory)."""
        if self.folder is None:
            msg = "no fight open"
            raise RuntimeError(msg)
        self._flush_edits()
        self._write_state()

    # ------------------------------------------------------------------ the changes
    def _play(self, command: Command, dice: D.Dice, *, cleanup: bool, forced: str | None) -> Outcome:
        if isinstance(command.object, dict) and isinstance(slot := R.ground_slot(self.state, command.object), int):
            command = replace(command, object=slot)  # an entry of the ground is logged by its index
        rec = RecordingDice(dice)
        record = command.record(self.grid)
        if not isinstance(command.action, str):  # an action of the actor's pool is logged by its id
            pool = self.state.defs.library.pool(self.state.defs.sheets[command.actor])
            if any(a == command.action for a in pool):
                record["action"] = command.action["id"]
        entry: dict = {"op": "act", "command": record, "dice": rec.rolls}  # the rolls fill in as it is played
        if not cleanup:
            entry["cleanup"] = False
        if forced:
            entry["forced"] = forced
        new, ev = _played(self.state, entry, rec)
        self._commit(entry, new)
        return ev

    def act(self, command: Command, dice: D.Dice, *, forced: str | None = None) -> Outcome:
        """A whole turn (R.step()): logged with the dice it rolled. `forced`: the reason it was made though illegal."""
        return self._play(command, dice, cleanup=True, forced=forced)

    def resolve(self, command: Command, dice: D.Dice) -> Outcome:
        """R.resolve() without the cleanup (tests), logged as an act."""
        return self._play(command, dice, cleanup=False, forced=None)

    def upkeep(self, actor: str | Fighter, dice: D.Dice) -> Outcome:
        """The turn of a fighter who can't act (R.upkeep()), logged with the dice it rolled."""
        fid = actor if isinstance(actor, str) else actor["_id"]
        rec = RecordingDice(dice)
        entry = {"op": "upkeep", "id": fid, "dice": rec.rolls}
        new, ev = _upkept(self.state, entry, rec)
        self._commit(entry, new)
        return ev

    def turn(
        self,
        *,
        order: Sequence[str] | None = None,
        keys: Mapping[str, Sequence] | None = None,
        at: int | None = None,
        no: int | None = None,
        due: bool | None = None,
        scenario: Mapping | None = None,
        begin: bool = False,
    ) -> None:
        """The fight screen's turn bookkeeping: a `turn` entry with only the fields that differ from the state's.

        `begin` marks the start of a turn a fighter can play (what `undo_turn()` goes back to). Nothing is committed
        when nothing differs and `begin` is False, so the app may call this whenever it saves. The entry clears `acted`,
        unless it neither moves `at` nor begins a turn (it is then bookkeeping in the same turn: `acted` stays).
        """
        cur = self.state.turns
        base = cur or Turns()
        given = {
            "order": tuple(order) if order is not None else None,
            "keys": {i: tuple(k) for i, k in keys.items()} if keys is not None else None,
            "at": at,
            "no": no,
            "due": due,
        }
        changed = {k: v for k, v in given.items() if v is not None and (cur is None or getattr(base, k) != v)}
        if scenario is not None and scenario != self.state.scenario:
            changed["scenario"] = copy.deepcopy(dict(scenario))
        if not changed and not begin:
            return
        entry: dict = {"op": "turn"}
        if begin:
            entry["begin"] = True
        for k, v in changed.items():
            entry[k] = list(v) if k == "order" else ({i: list(t) for i, t in v.items()} if k == "keys" else v)
        if cur is not None and cur.acted and not begin and "at" not in entry:
            entry["acted"] = True  # the fighter has played still: this bookkeeping isn't their next turn
        self._apply(entry)

    def say(self, text: str) -> None:
        """A narrator line the fight screen kept: an entry with no change of state (what an undo takes back)."""
        self._apply({"op": "say", "text": text})

    def tell(self, text: str, through: int, model: str, first: int | None = None, about: Mapping | None = None) -> None:
        """A narrated line (llm-narration): bookkeeping, covering the played entries up to number `through`.

        `first`: the number of the first one when the line is about that turn alone (picked with `L`); else it goes
        on from the line before. `about`: what the player asked of it, as the entry's own keys (`still`: it tells no
        turn; narrator.Choices.record()'s).
        """
        extra = {} if first is None else {"first": first}
        self._apply({"op": TELL_OP, "text": text, "through": through, **extra, **(about or {}), "model": model})

    def retell(self, i: int, text: str, model: str, about: Mapping | None = None) -> None:
        """The `tell` entry `entries[i]` rewritten: `text` by `model`, at its place, covering the same turns.

        `about`: what was asked of it this time (tell()'s), in place of what the entry had. A `tell` changes no state,
        so nothing is replayed: the entry is replaced and the log written again. The old line is shelved (shelve()).
        """
        old = self.entries[i]
        if old["op"] != TELL_OP:
            msg = f"entry {old.get('n')} is a {old['op']!r}, not a told line"
            raise ValueError(msg)
        kept = {k: v for k, v in old.items() if k not in ABOUT and k != "hidden"}
        self.entries[i] = {**kept, "text": text, **(about or {}), "model": model}
        if self.folder is not None and self.log_on:
            self._rewrite_log()
        self.shelve(old, REWRITTEN)

    def shelve(self, told: Mapping, why: str) -> None:
        """The `tell` entry `told`, rewritten or taken back (`why`), kept as a `shelved` one: to be read, no more.

        It changes no state and an undo leaves it in the log. It is hidden, and the narrator doesn't read it, unless
        the player had restored it (hide()) and it is shelved again for the same reason.
        """
        left = {"n"} if told.get("why") == why else {"n", "hidden"}
        self._apply({**{k: v for k, v in told.items() if k not in left}, "op": SHELVED_OP, "why": why})

    def hide(self, i: int, *, on: bool) -> None:
        """The narrated line `entries[i]` (told or shelved) hidden by the player, or restored, and the log written.

        The entry itself is changed, not replaced: a retry on its way still finds the line it rewrites.
        """
        e = self.entries[i]
        if e["op"] not in {TELL_OP, SHELVED_OP}:
            msg = f"entry {e.get('n')} is a {e['op']!r}, not a narrated line"
            raise ValueError(msg)
        e["hidden"] = on
        if self.folder is not None and self.log_on:
            self._rewrite_log()

    def add_answer(self, i: int, asked: Mapping) -> None:
        """A question on the autopsy of the narrated line `entries[i]` and its answer (narrator.Asked's keys), kept in
        the entry after the earlier ones, and the log written. As hide(), the entry is changed, not replaced.
        """  # noqa: D205  the summary is one sentence over two lines
        e = self.entries[i]
        if e["op"] not in {TELL_OP, SHELVED_OP}:
            msg = f"entry {e.get('n')} is a {e['op']!r}, not a narrated line"
            raise ValueError(msg)
        e["questions"] = [*(e.get("questions") or ()), dict(asked)]
        if self.folder is not None and self.log_on:
            self._rewrite_log()

    def kept(self, i: int) -> bool:
        """The state before `entries[i]` is in memory (`history`): the session played that entry."""
        return 0 <= i - (len(self.entries) - len(self.history)) < len(self.history)

    def state_before(self, i: int) -> FightState:
        """The state before `entries[i]`: the one in memory, else a replay from the log's opening (ReplayError)."""
        if self.kept(i):
            return self.history[i - (len(self.entries) - len(self.history))]
        return _replayed(self, self.entries[:i])

    def cleanup(self) -> list[tuple[str, str]]:
        """R.cleanup() of everyone present, logged as a `cleanup` entry when it changed something."""
        new, notes = R.cleanup(self.state)
        if notes or new.fighters != self.state.fighters or new.grapples != self.state.grapples:
            self._commit({"op": "cleanup"}, new)
        return notes

    def place(self, who: str | Fighter, cell: tuple[int, int]) -> None:
        """`who` on `cell`, distances updated (ValueError with the reason when it can't)."""
        fid = who if isinstance(who, str) else who["_id"]
        self._apply({"op": "place", "id": fid, "cell": R.from_cell(cell, self.grid)})

    def set_range(self, a: str | Fighter, b: str | Fighter, r: str) -> None:
        """`a` and `b` placed to be `r` apart (R.set_range())."""
        ida, idb = (x if isinstance(x, str) else x["_id"] for x in (a, b))
        self._apply({"op": "range", "a": ida, "b": idb, "r": r})

    def join(self, sheet: dict, status: dict | None = None) -> LiveFighter:
        """`sheet`'s fighter joins the scene: with `status`, else the one the fight recorded, else a fresh one."""
        fid = sheet["_id"]
        st = self.state
        if fid in st.present and status is None:  # already here: the same sheet loaded again changes nothing
            self.know(sheet)
            return self.fighter(fid)
        entry: dict = {"op": "join", "id": fid, "sheet": sheet.get("_path")}
        if status is not None:
            entry["status"] = self._status_record(status)
        knows = st if st.defs.sheets.get(fid) is sheet else st.replace(defs=st.defs.with_sheet(sheet))
        self._apply(entry, knows)  # the replay's join, with the sheet the entry names by its path known already
        return self.fighter(fid)

    def split(self, who: str | Fighter, pieces: Sequence[str], folder: str | Path | None = None) -> list[LiveFighter]:
        """`who` splits (creature-split) where there is no turn order (`fights-resolve act`): the pieces that came.

        `who` leaves (off the map, in no grapple, nobody compelled after them); each piece (a template id, in placement
        order: the `Split` event's) is written into `folder` (default the fight's own), joined with `who`'s side and
        placed where SP.place_pieces() puts it in `who`'s footprint; one with no room doesn't come. Every change is a
        log entry.
        """
        fid = who if isinstance(who, str) else who["_id"]
        parent = self.fighter(fid)
        cells = SP.place_pieces(SP.footprint(parent), pieces, self.grid, [c for c in self.chars if c["_id"] != fid])
        side = R.side_of(parent, self.state.sides)

        def go(scene: Scene) -> None:
            R.leave_grid(scene.by_id[fid])
            for o in scene.fighters:
                if o is not scene.by_id[fid]:
                    R.forget_target(o, fid)

        self.update(go)
        self.leave(fid)
        out_dir = Path(folder) if folder is not None else self.folder
        came: list[LiveFighter] = []
        for cid, cell in zip(pieces, cells, strict=True):
            if cell is None or out_dir is None:
                continue
            (sheet,) = R.spawn_creature(cid, out_dir, [c["name"] for c in self.chars])
            c = self.join(sheet, R.fresh_status(sheet))
            if side is not None:
                self.set_sides({**self.state.sides, c["_id"]: side})
            self.place(c, cell)
            came.append(c)
        return came

    def know(self, sheet: dict) -> None:
        """Add `sheet` to the definitions without joining it (no entry: the definitions are not state)."""
        if self.state.defs.sheets.get(sheet["_id"]) is not sheet:
            self.state = self.state.replace(defs=self.state.defs.with_sheet(sheet))

    def leave(self, who: str | Fighter) -> None:
        """`who` leaves the scene (their status is kept)."""
        fid = who if isinstance(who, str) else who["_id"]
        if fid in self.state.present:
            self._apply({"op": "leave", "id": fid})

    def set_status(self, who: str | Fighter, status: dict) -> None:
        """`who`'s status replaced by a copy of `status` (its grapple keys dropped, as the replay does)."""
        fid = who if isinstance(who, str) else who["_id"]
        self._apply({"op": "status", "id": fid, "status": self._status_record(status)})

    def trade(self, statuses: Mapping[str, dict]) -> None:
        """A settled trade (engine/trade.py): the two traders' statuses replaced at once, one `trade` entry.

        The entry carries both statuses as they are after the trade, so a replay applies them as they were written.
        """
        self._apply({"op": "trade", "statuses": {fid: self._status_record(s) for fid, s in statuses.items()}})

    def edit(self, who: str | Fighter) -> dict:
        """A fresh copy of `who`'s status, made the current one: write into it to arrange a state in place.

        The returned dict belongs to the new current state only (no older state shares it). The change is logged as a
        `status` entry at the next change or save.
        """
        fid = who if isinstance(who, str) else who["_id"]
        status = copy_status(self.state.fighters[fid])
        self.state = self.state.with_status(fid, status)
        self._dirty.add(fid)
        return status

    def update(self, fn: Callable[[Scene], object]) -> None:
        """Change the state through a working copy: `fn(scene)` plays on a copy of everyone present.

        For setup and app code that arranges fighters in place (placing, taking off the map, re-relating): whoever's
        status changed becomes a `status` entry, a changed ground a `ground` entry and changed grapples a `grapples`
        entry, so the log stays complete. The traps and the scene's inputs are not changed this way.
        """
        before = self.state
        scene = before.thaw()
        fn(scene)
        for i, f in scene.by_id.items():
            if f.status != before.fighters[i]:
                self._apply({"op": "status", "id": i, "status": self._status_record(f.status)})
        if tuple(scene.ground) != tuple(before.ground):
            self._apply({"op": "ground", "ground": R.ground_record(tuple(scene.ground), self.grid)})
        if tuple(scene.grapples) != before.grapples:
            self._apply({"op": "grapples", "grapples": copy.deepcopy(list(scene.grapples))})

    def arrange(self, who: str | Fighter, edit: AR.Edit) -> bool:
        """`who` made to stand as `edit` says (arrange.arrange(): ValueError when they can't); False: nothing changed.

        The changes are `update()`'s entries, then an `edited` one, which changes no state: the narrator tells nothing
        from before it (narrator.window()).
        """
        fid = who if isinstance(who, str) else who["_id"]
        before = len(self.entries)
        self.update(lambda scene: AR.arrange(scene, fid, edit))
        if len(self.entries) == before:
            return False
        self._apply({"op": EDIT_OP, "id": fid})
        return True

    def set_ground(self, objects: Iterable[dict]) -> None:
        """The ground replaced by these objects (copied)."""
        self._apply({"op": "ground", "ground": R.ground_record(tuple(objects), self.grid)})

    def spawn_object(
        self, name: str, count: int = 1, at: tuple[int, int] | None = None, fields: Mapping | None = None
    ) -> list[dict]:
        """`count` instances of a common object on the ground; the new entries.

        `fields`: what they have of their own (a count, contents, a lock).
        """
        ground = R.spawn_object(self.state, name, count, at, fields).ground
        self._apply({"op": "ground", "ground": R.ground_record(ground, self.grid)})
        return list(self.state.ground[-count:])

    def set_sides(self, sides: Mapping[str, str]) -> None:
        """The fight's side overrides replaced (fighter id -> side; None: none)."""
        self._apply({"op": "sides", "sides": dict(sides or {})})

    def set_env(self, env: Iterable[str]) -> None:
        """The fight's scene tags replaced."""
        self._apply({"op": "env", "env": sorted(frozenset(env))})

    def reset(self, ids: Iterable[str]) -> None:
        """These fighters fresh again, the ground emptied and every trap unsprung (the CLI's reset)."""
        self._apply({"op": "reset", "ids": list(ids)})

    def use_map(self, grid: dict) -> None:
        """The fight moves to another map: the ground fitted to it, the traps cleared, nobody placed or fallen."""
        self._commit({"op": "map", "map": grid.get("path")}, _moved(self.state, grid))

    def adopt_map(self, grid: dict) -> None:
        """The fight is on `grid` from here on, nobody moved (the app's map, when not the one the fight opened on)."""
        if self.state.defs.grid is not grid:
            self._commit(
                {"op": "grid", "map": grid.get("path")}, self.state.replace(defs=self.state.defs.with_grid(grid))
            )
            R.set_fight_map(grid)

    # ------------------------------------------------------------------ undo
    def undo(self) -> dict | None:
        """Take the last entry of the log back (None, nothing changed, when there is none)."""
        self._flush_edits()
        if not self.entries:
            return None
        return self._rewind(len(self.entries) - 1)[0]

    def undo_turn(self) -> Undone | None:
        """Take the last played turn back: the state just after its `begin` entry, everything logged since dropped.

        But a `tell` entry whose window ends before that turn: it is written again after the `begin` entry, as it was.
        Any other `tell` is shelved (shelve()), and the ones shelved before stay so (a restored one
        whose turns go is hidden again).

        With `a` the last `act` entry and `b` the last `turn` entry with `begin` before it, the entries up to `b` stay.
        None, nothing changed, when there is no act or no `begin` before it (a turn played before turn entries, or by
        the CLI). A state that can't be rebuilt raises `ReplayError` and changes nothing.
        """
        self._flush_edits()
        begin = self._last_turn_begin()
        if begin is None:
            return None
        dropped = self._rewind(begin + 1)
        seq = len(self.entries)
        kept = [e for e in dropped if e["op"] == TELL_OP and int(e.get("through") or 0) <= seq]
        for e in kept:  # a narrated line of turns still played stays (it was written once the next turn had begun)
            self._apply({k: v for k, v in e.items() if k != "n"})
        for e in dropped:
            if e["op"] == SHELVED_OP:
                gone = not is_hidden(e) and int(e.get("through") or 0) > seq  # restored, and its turns go now
                self.shelve(e, TAKEN_BACK if gone else e["why"])
            elif e["op"] == TELL_OP and not any(e is k for k in kept):
                self.shelve(e, TAKEN_BACK)
        texts = [(str(e["text"]), any(e is k for k in kept)) for e in dropped if e["op"] in {"say", TELL_OP}]
        tail = tuple(dropwhile(lambda t: t[1], texts))
        dropped = [e for e in dropped if e["op"] != SHELVED_OP and not any(e is k for k in kept)]
        turns = self.state.turns
        actor = turns.order[turns.at] if turns is not None and turns.at < len(turns.order) else None
        return Undone(turns.no if turns is not None else 0, actor, dropped, tail, seq)

    def can_undo_turn(self) -> bool:
        """There is a played turn to take back (`undo_turn()` would do something)."""
        return self._last_turn_begin() is not None

    def _last_turn_begin(self) -> int | None:
        """The index of the `begin` entry the last played turn started at (None: no `act` after a `begin`)."""
        acts = [i for i, e in enumerate(self.entries) if e["op"] == "act"]
        if not acts:
            return None
        begins = [i for i, e in enumerate(self.entries[: acts[-1]]) if e["op"] == "turn" and e.get("begin")]
        return begins[-1] if begins else None

    def _rewind(self, keep: int) -> list[dict]:
        """The log cut to its first `keep` entries and the state that follows them; the dropped entries.

        The state is the one in memory (`history`) when the session played those entries, else a replay from the
        log's opening (ReplayError, before anything is changed).
        """
        offset = len(self.entries) - len(self.history)  # a resumed session has no history of the entries it read
        before = self.history[keep - offset] if keep >= offset and self.history else None
        if before is None:
            before = _replayed(self, self.entries[:keep])
        dropped = self.entries[keep:]
        del self.entries[keep:]
        del self.history[max(0, keep - offset) :]
        self.state = before
        self.seq = len(self.entries)
        if self.folder is not None:
            self._rewrite_log()
            self._write_state()
        return dropped

    def _rewrite_log(self) -> None:
        path = self.folder / COMMANDS
        if not self.entries:
            path.unlink(missing_ok=True)
            return
        lines = [json.dumps(on_disk(x, self.folder), ensure_ascii=False) for x in (self._header(), *self.entries)]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- operations (live and replayed)


def joined_state(state: FightState, sheet: dict, status: dict | None = None) -> FightState:
    """`state` with `sheet`'s fighter present: their given status, else the recorded one, else a fresh one."""
    fid = sheet["_id"]
    fighters = dict(state.fighters)
    if status is not None:
        fighters[fid] = R.drop_grapple_keys(copy_status(status))
    elif fid not in fighters:
        fighters[fid] = R.fresh_status(sheet)
    return state.replace(
        defs=state.defs.with_sheet(sheet) if state.defs.sheets.get(fid) is not sheet else state.defs,
        fighters=fighters,
        present=state.present | {fid},
    )


def _reset(state: FightState, ids: Iterable[str]) -> FightState:
    ids = list(ids)
    fighters = dict(state.fighters)
    for i in ids:
        if i in state.defs.sheets:
            fighters[i] = R.fresh_status(state.defs.sheets[i])
        else:
            fighters.pop(i, None)
    kept = tuple(g for g in state.grapples if not {g["holder"], g["held"]} & set(ids))
    return state.replace(
        fighters=fighters, ground=(), grapples=kept, traps=Traps(), turns=None, scenario=None, marks=(), spills=()
    )


def stained(before: FightState, after: FightState, outcome: Outcome, command: Command | None = None) -> FightState:
    """`after` with what the turn left for the maps: the ground marks (marks.stain()) and how its dead fell (falls.py).

    What came off them is of the turn's overkill (marks.overkills()). The play path and OPS both call it.
    """
    marks = MK.stain(before, after, outcome, command)
    after = after if marks is after.marks else after.replace(marks=marks)
    actor = command.actor if command is not None else outcome.actor
    return FL.recorded(before, after, actor, MK.overkills(before, outcome), outcome.events)


def _acted(state: FightState) -> FightState:
    """`state` with the fighter whose turn it is marked as having played (nothing when it has no turn order)."""
    t = state.turns
    return state if t is None or t.acted else state.replace(turns=replace(t, acted=True))


def _turned(state: FightState, e: Mapping) -> FightState:
    """`state` after a `turn` entry: the fields it records merged into the turns, the scenario replaced.

    `acted` is cleared, unless the entry says it stays (`"acted": true`).
    """
    t = state.turns or Turns()
    fields: dict = {"acted": bool(e.get("acted"))}
    if "order" in e:
        fields["order"] = tuple(e["order"])
    if "keys" in e:
        fields["keys"] = {i: tuple(k) for i, k in e["keys"].items()}
    fields.update({k: e[k] for k in ("at", "no", "due") if k in e})
    scenario = copy.deepcopy(e["scenario"]) if "scenario" in e else state.scenario
    return state.replace(turns=replace(t, **fields), scenario=scenario)


def _moved(state: FightState, grid: dict) -> FightState:
    """`state` on another map: the ground fitted to it, no trap spent, nobody placed, no body left."""
    scene = state.thaw()
    for c in scene.fighters:
        if R.position(c) is not None:
            R.unplace_scene(c)
    for c in scene.fighters:
        R.forget_body(R.st(c))
        RIPS.lift(R.st(c))
    fighters = dict(state.fighters)
    fighters.update({i: f.status for i, f in scene.by_id.items()})
    for i, s in state.fighters.items():
        if i not in scene.by_id:
            fighters[i] = copy_status(s)
            fighters[i].pop("position", None)
            R.forget_body(fighters[i])
            RIPS.lift(fighters[i])
    ground = [copy.deepcopy(o) for o in state.ground]
    R.place_pool(ground, grid, missing=False)
    return state.replace(
        defs=state.defs.with_grid(grid),
        fighters=fighters,
        ground=tuple(ground),
        grapples=(),
        traps=Traps(),
        marks=(),
        spills=(),
    )


def _op_grid(state: FightState, e: Mapping, _dice: D.Dice) -> FightState:
    return state.replace(defs=state.defs.with_grid(R.load_map(e["map"])))


def _played(state: FightState, e: Mapping, dice: D.Dice) -> tuple[FightState, Outcome]:
    """An `act` entry played on `state`: the new state and the outcome (Session.act() and the replay)."""
    command = Command.from_record(e["command"], state.defs.grid)
    new, ev = (R.resolve if e.get("cleanup") is False else R.step)(state, command, dice)
    return stained(state, _acted(new), ev, command), ev


def _upkept(state: FightState, e: Mapping, dice: D.Dice) -> tuple[FightState, Outcome]:
    """An `upkeep` entry played on `state`: the new state and the outcome (Session.upkeep() and the replay)."""
    new, ev = R.upkeep(state, e["id"], dice)
    return stained(state, _acted(new), ev), ev


def entry_outcome(before: FightState, e: Mapping) -> Outcome | None:
    """A played entry's outcome (`act`, `upkeep`) re-derived from its recorded dice on the state `before` it.

    None for any other entry, or one that no longer resolves (an edited sheet). The replay viewer and the narrator's
    request read it, so nothing but the command and its dice is stored per turn.
    """
    play = {"act": _played, "upkeep": _upkept}.get(e["op"])
    if play is None:
        return None
    try:
        return play(before, e, ReplayDice(e.get("dice", []), f"replay: entry {e.get('n')}"))[1]
    except KeyError, ValueError, ReplayError, D.UnscriptedRoll:
        return None


def _op_join(state: FightState, e: Mapping, _dice: D.Dice) -> FightState:
    sheet = state.defs.sheets.get(e["id"])
    if sheet is None:
        if not e.get("sheet"):
            msg = f"replay: {e['id']} has no sheet to join with"
            raise ReplayError(msg)
        sheet = R.load(e["sheet"])
    status = None
    if "status" in e:
        status = R.status_cells(copy.deepcopy(e["status"]), R.to_cell, None, state.defs.grid)
    return joined_state(state, sheet, status)


def _op_status(state: FightState, e: Mapping, _dice: D.Dice) -> FightState:
    status = R.status_cells(copy.deepcopy(e["status"]), R.to_cell, None, state.defs.grid)
    return state.with_status(e["id"], R.drop_grapple_keys(status))


def _op_trade(state: FightState, e: Mapping, _dice: D.Dice) -> FightState:
    for fid, rec in e["statuses"].items():
        status = R.status_cells(copy.deepcopy(rec), R.to_cell, None, state.defs.grid)
        state = state.with_status(fid, R.drop_grapple_keys(status))
    return state


def _op_grapples(state: FightState, e: Mapping, _dice: D.Dice) -> FightState:
    return state.replace(grapples=tuple(copy.deepcopy(e["grapples"])))


def _op_relate(state: FightState, e: Mapping, _dice: D.Dice) -> FightState:
    """An entry of a log from before grapples were relations: the distance between two set without moving anyone."""
    scene = state.thaw([e["a"], e["b"]])
    a, b = scene.by_id[e["a"]], scene.by_id[e["b"]]
    if e["r"] == "clinch":
        if R.clinch_problem(a, b) is None:
            R.make_clinch(a, b, while_out=R.unable(a, b))
    else:
        R.end_grapples(a, b)
    return scene.freeze()


def _op_ground(state: FightState, e: Mapping, _dice: D.Dice) -> FightState:
    ground = [R.object_cells(o, R.to_cell, None, state.defs.grid) for o in copy.deepcopy(e["ground"])]
    return state.replace(ground=tuple(ground))


def _op_map(state: FightState, e: Mapping, _dice: D.Dice) -> FightState:
    return _moved(state, R.load_map(e["map"]))


OPS: dict[str, Callable[[FightState, Mapping, D.Dice], FightState]] = {
    "act": lambda s, e, d: _played(s, e, d)[0],
    "upkeep": lambda s, e, d: _upkept(s, e, d)[0],
    "turn": lambda s, e, _d: _turned(s, e),
    "say": lambda s, _e, _d: s,
    TELL_OP: lambda s, _e, _d: s,
    SHELVED_OP: lambda s, _e, _d: s,
    EDIT_OP: lambda s, _e, _d: s,
    "cleanup": lambda s, _e, _d: R.cleanup(s)[0],
    "place": lambda s, e, _d: R.place(s, e["id"], R.to_cell(e["cell"], s.defs.grid)),
    "range": lambda s, e, _d: R.set_range(s, e["a"], e["b"], e["r"]),
    "relate": _op_relate,
    "grapples": _op_grapples,
    "join": _op_join,
    "leave": lambda s, e, _d: s.replace(
        present=s.present - {e["id"]}, grapples=tuple(g for g in s.grapples if e["id"] not in (g["holder"], g["held"]))
    ),
    "status": _op_status,
    "trade": _op_trade,
    "ground": _op_ground,
    "sides": lambda s, e, _d: s.replace(sides=dict(e["sides"])),
    "env": lambda s, e, _d: s.replace(env=frozenset(e["env"])),
    "reset": lambda s, e, _d: _reset(s, e["ids"]),
    "map": _op_map,
    "grid": _op_grid,
}


def apply_entry(state: FightState, entry: Mapping) -> FightState:
    """The state after one log entry, its recorded dice handed back (ReplayError where it can't follow)."""
    where = f"replay: entry {entry.get('n')}"
    dice = ReplayDice(entry.get("dice", []), where)
    op = OPS.get(entry["op"])
    if op is None:
        msg = f"{where}: unknown operation {entry['op']!r}"
        raise ReplayError(msg)
    try:
        new = op(state, entry, dice)
    except (KeyError, ValueError) as e:
        msg = f"{where} ({entry['op']}) can't be applied: {e}"
        raise ReplayError(msg) from e
    if not dice.finished():
        msg = f"{where} rolled fewer dice than the log has"
        raise ReplayError(msg)
    return new


def _replayed(session: Session, entries: Sequence[Mapping]) -> FightState:
    """The state after `entries` from the log's opening (undo() without the states in memory)."""
    if session.opening is None:
        msg = "nothing to replay from"
        raise ReplayError(msg)
    defs = session.state.defs
    state = state_from_record(session.opening, defs, "fight.commands")
    for e in entries:
        state = apply_entry(state, e)
    return state


# --------------------------------------------------------------------------- opening and replaying


def _read_log(folder: Path) -> tuple[dict | None, list[dict]]:
    """The command log of a fight folder: its header and its entries (None and none when there is no file)."""
    path = folder / COMMANDS
    if not path.exists():
        return None, []
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    try:
        head, *entries = (json.loads(ln) for ln in lines)
    except ValueError as e:
        msg = f"{path}: invalid JSON ({e})"
        raise SystemExit(msg) from e
    return FN.located_tree(head, folder), [from_disk(e, folder) for e in entries]


def read_log(folder: str | Path) -> tuple[dict | None, list[dict]]:
    """The command log of a fight folder, its paths located on this machine (the replay viewer reads it)."""
    return _read_log(Path(folder))


PATH_KEYS = ("sheet", "map")  # the keys of a log entry or a state record that hold a file's path


def on_disk(record: dict, folder: Path | None) -> dict:
    """A log line or a state record as the fight's files keep it: its paths portable (FN.portable(), a copy).

    The header (its sheets, its map, its opening state's map) is walked whole; an entry or a state record only at
    PATH_KEYS, so a long fight's writes stay cheap.
    """
    if "opening" in record:
        return FN.portable_tree(record, folder)  # type: ignore[return-value]
    if not any(isinstance(record.get(k), str) for k in PATH_KEYS):
        return record
    return {k: FN.portable(v, folder) if k in PATH_KEYS and isinstance(v, str) else v for k, v in record.items()}


def from_disk(record: dict, folder: Path | None) -> dict:
    """A log entry or a state record as read: its paths located on this machine (FN.located())."""
    if not any(isinstance(record.get(k), str) for k in PATH_KEYS):
        return record
    return {k: FN.located(v, folder) if k in PATH_KEYS and isinstance(v, str) else v for k, v in record.items()}


def open_session(
    folder: str | Path, grid: dict | None = None, sheets: Iterable[str | Path] = (), *, library: Library | None = None
) -> Session:
    """The session of the fight in `folder` (R.open_fight()).

    The record `fight.state` keeps (older forms migrated) becomes the state; `sheets` are loaded into the definitions
    (and name an old state's fighters). An entry the log has past the state's `seq` is applied. `grid` is the map the
    saved cells are on (else the one the file names, else the default arena).
    """
    folder = Path(folder)
    paths_ = [str(p) for p in sheets]
    rec, old = read_state(folder, paths_)
    rec = from_disk(rec, folder) if rec else rec
    if grid is None and rec and isinstance(rec.get("map"), str) and Path(rec["map"]).is_file():
        grid = R.load_map(rec["map"])
    grid = grid or R.default_grid()
    R.set_fight_map(grid)
    loaded = {}
    for p in paths_:
        c = R.load(p)
        loaded.setdefault(c["_id"], c)
    head, entries = _read_log(folder)
    for i, p in (head or {}).get("sheets", {}).items():
        if i not in loaded and Path(p).is_file():
            loaded[i] = R.load(p)
    defs = Defs(loaded, library or R.library(), grid)
    state = state_from_record(rec, defs, folder / R.STATE) if rec else FightState(defs=defs, fighters={})
    session = Session(state, folder)
    session.entries = entries
    session.history = []
    session.seq = 0 if old or rec is None else rec.get("seq", 0)
    session.opening = head["opening"] if head else None
    session.seed = head.get("seed") if head else None
    if old or rec is None:  # a log for another form of the file, or for a state that is gone: start a new one
        session.entries, session.opening, entries = [], None, []
    _catch_up(session, entries)
    return session


def _catch_up(session: Session, entries: list[dict]) -> None:
    """Apply the entries the log has past the state's `seq` (a crash between the two writes), then rewrite the state."""
    if not entries:
        return
    if session.seq > len(entries):  # the log is older than the state (deleted, replaced): start a new one
        session.entries, session.opening = [], None
        return
    pending = entries[session.seq :]
    for e in pending:
        session.state = apply_entry(session.state, e)
    if pending:
        session.seq = len(entries)
        session._write_state()  # noqa: SLF001  the same module's class


def replay(folder: str | Path) -> Session:
    """Rebuild the fight in `folder` from its command log: the opening state, then every entry in order.

    The definitions are the ones of now (the sheets' paths the log records): a sheet edited since may make the
    replay stop (ReplayError naming the entry).
    """
    folder = Path(folder)
    head, entries = _read_log(folder)
    if head is None:
        msg = f"{folder}: no {COMMANDS}"
        raise SystemExit(msg)
    grid = R.load_map(head["map"]) if head.get("map") and Path(head["map"]).is_file() else R.default_grid()
    sheets = {}
    for i, p in head.get("sheets", {}).items():
        sheets[i] = R.load(p)
    defs = Defs(sheets, R.library(), grid)
    session = Session(state_from_record(head["opening"], defs, "fight.commands"), None, seed=head.get("seed"))
    session.opening = head["opening"]
    for e in entries:
        session.state = apply_entry(session.state, e)
        session.entries.append(e)
    session.seq = len(entries)
    return session
