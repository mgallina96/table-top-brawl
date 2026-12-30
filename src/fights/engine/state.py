"""A fight as a value: the definitions it is played with, and (below) the state that changes during it.

`Library` is the common pools (actions, objects, creatures) read from their folders, plus each sheet's action pool.
Definitions never change while a fight is played, so what a library computes from them is cached on it.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from dataclasses import replace as dataclass_replace
from typing import TYPE_CHECKING, NamedTuple

from fights.engine.vocab import STAT_MAX, STAT_MIN

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping
    from pathlib import Path


class Library:
    """The common action, object and creature pools of a set of folders, and the action pool of a sheet.

    The folders are read the first time a pool is asked for (`actions`, `objects`, `creatures`) and not again; a
    library is read-only from then on. `pool(sheet)` is a sheet's own actions over the common ones its creature type
    allows, computed once per sheet (its `actions` list, its creature type and whether it is a fixture) and kept.
    """

    def __init__(self, actions: Path | str, objects: Path | str, creatures: Path | str) -> None:
        """A library of these folders (or single files); nothing is read yet."""
        self.paths: tuple[Path, Path, Path] = (actions, objects, creatures)  # type: ignore[assignment]
        self._actions: list | None = None
        self._objects: list | None = None
        self._creatures: list | None = None
        self._pools: dict[tuple, tuple[list, int, list]] = {}

    @property
    def actions(self) -> list:
        """The pool every character can use (every file under the actions folder)."""
        if self._actions is None:
            from fights.engine import resolve as R  # noqa: PLC0415  resolve imports this module

            self._actions = R.checked_entries(
                self.paths[0],
                "actions",
                lambda a: a.get("id"),
                R.check_action_conditions,
                lambda a: f"action {a.get('id')!r}",
                source="common",
                prepare=R.MIGRATE,
            )
        return self._actions

    @property
    def objects(self) -> list:
        """Templates of the objects a scene can add to the ground (every file under the objects folder)."""
        if self._objects is None:
            from fights.engine import resolve as R  # noqa: PLC0415  resolve imports this module

            self._objects = R.checked_entries(
                self.paths[1],
                "objects",
                lambda o: o.get("name"),
                lambda o: R.check_object(o, template=True),
                lambda o: f"{o.get('name')}",
            )
        return self._objects

    @property
    def creatures(self) -> list:
        """Templates of the generic creatures a fight can spawn (every file under the creatures folder)."""
        if self._creatures is None:
            from fights.engine import resolve as R  # noqa: PLC0415  resolve imports this module

            self._creatures = R.checked_entries(
                self.paths[2],
                "creatures",
                lambda t: t.get("id"),
                R.check_creature,
                lambda t: f"{t.get('id')}",
                prepare=R.prepare_actions,
            )
        return self._creatures

    def pool(self, sheet: Mapping) -> list:
        """The sheet's action pool: the common pool its creature type allows, its own actions winning by id.

        Computed once per sheet and kept (a sheet's `actions` don't change while it is played).
        """
        mine = sheet.get("actions")
        key = (id(mine), sheet.get("creature_type", "humanoid"), bool(sheet.get("fixed")))
        hit = self._pools.get(key)
        if hit is None or hit[0] is not mine or hit[1] != len(mine or ()):
            from fights.engine import resolve as R  # noqa: PLC0415  resolve imports this module

            hit = self._pools[key] = (mine, len(mine or ()), R.build_pool(sheet, self.actions))
        return hit[2]


# --------------------------------------------------------------------------- fighters and the working copy

STATUS_SCALARS = (str, int, float, bool, type(None))  # values copy_status() shares: they can't change in place


def copy_status(s: Mapping) -> dict:
    """A copy of a fighter's status that the rules can change freely.

    The known nested keys by hand (`conditions`, whose values may be lists, `position`, `died_at`, `soil`, `fell`,
    `rips`), the rest of the nested values (`holding`, `compelled`, anything a later change adds) through
    `copy.deepcopy`. About ten times cheaper than deep-copying the whole dict.
    """
    out = {}
    for k, v in s.items():
        if isinstance(v, STATUS_SCALARS):
            out[k] = v
        elif k == "conditions":
            out[k] = {c: (list(t) if isinstance(t, list) else t) for c, t in v.items()}
        elif k in ("position", "died_at"):
            out[k] = list(v)
        elif k in ("soil", "fell"):  # fighter-soil: {look: amount}; map-3d-ragdoll: how they fell
            out[k] = dict(v)
        elif k == "rips":  # torn-clothes: each of flat values but its cell, which never changes in place
            out[k] = [dict(r) for r in v]
        else:
            out[k] = copy.deepcopy(v)
    return out


def copy_grapples(grapples: Iterable[Mapping]) -> list[dict]:
    """The grapple relations as the rules may change them: each entry copied, its `while_out` and `lock` with it."""
    return [copy.deepcopy(dict(g)) for g in grapples]


def copy_ground(ground: Iterable[Mapping]) -> list[dict]:
    """The objects on the ground as the rules may change them: each entry copied, its `tags` and `at` with it."""
    return [copy.deepcopy(o) for o in ground]


class Fighter:
    """One fighter as the rules see them: the sheet (a definition), the status and the scene they are in.

    Reads like the sheet (`c["name"]`, `c.get("stats")`, `"fixed" in c`) and carries the status as `.status`
    (`R.st(c)`) and the scene it belongs to (`.scene`: the ground, the traps and the rest of the working copy). The
    sheet is shared with every other view of the fighter and never changed; the status is the one the rules change. A
    view is made for a stretch of play (a working copy, a read-only view of a state) and compares by identity.

    `c["stats"]` is the sheet's stats with the worn pieces' `stats` added (each within the stat range): every rule
    reads gear through it. With nothing worn it is the sheet's own dict; `R.base_stats()` is always the sheet's.
    """

    __slots__ = ("_gear", "_status", "scene", "sheet")

    def __init__(self, sheet: Mapping, status: dict, scene: Scene | None = None) -> None:
        """A view of `sheet` with `status`, in `scene` (a private empty one when None)."""
        self.sheet = sheet
        self._status = status
        self.scene = scene if scene is not None else Scene()
        self._gear: tuple | None = None  # (the worn pieces, the sheet's stats, the stats with them): geared_stats()

    def geared_stats(self) -> Mapping:
        """The sheet's stats with every worn piece's `stats` added, each kept within STAT_MIN and STAT_MAX.

        Computed again only when the worn pieces (by identity) or the sheet's stats change.
        """
        base = self.sheet["stats"]
        worn = self.status.get("worn")
        if not worn:
            return base
        cached = self._gear
        if (
            cached is not None
            and cached[1] is base
            and len(cached[0]) == len(worn)
            and all(x is y for x, y in zip(cached[0], worn, strict=True))
        ):
            return cached[2]
        out = dict(base)
        for piece in worn:
            for k, n in ((piece.get("wear") or {}).get("stats") or {}).items():
                if k in out:
                    out[k] = out[k] + n
        out = {k: max(STAT_MIN, min(STAT_MAX, v)) if isinstance(v, int) else v for k, v in out.items()}
        self._gear = (tuple(worn), base, out)
        return out

    @classmethod
    def stub(cls, sheet: Mapping, status: dict) -> Fighter:
        """A fighter outside any fight: a sheet (or a few keys of one) and a status, for previews and one-off checks."""
        return cls(sheet, status)

    @property
    def status(self) -> dict:
        """The fighter's status."""
        return self._status

    @property
    def id(self) -> str:
        """The fighter's id (the sheet's `_id`)."""
        return self.sheet["_id"]

    def __getitem__(self, key: str) -> object:
        """The sheet's `key` (`stats` with the worn gear: geared_stats())."""
        if key == "stats" and self.status.get("worn"):
            return self.geared_stats()
        return self.sheet[key]

    def get(self, key: str, default: object = None) -> object:
        """The sheet's `key`, else `default` (`stats` with the worn gear: geared_stats())."""
        if key == "stats" and "stats" in self.sheet and self.status.get("worn"):
            return self.geared_stats()
        return self.sheet.get(key, default)

    def __contains__(self, key: object) -> bool:
        """`key` is a key of the sheet."""
        return key in self.sheet

    def keys(self) -> Iterable[str]:
        """The sheet's keys."""
        return self.sheet.keys()

    def items(self) -> Iterable[tuple[str, object]]:
        """The sheet's items."""
        return self.sheet.items()

    def __iter__(self) -> Iterator[str]:
        """The sheet's keys."""
        return iter(self.sheet)

    def __repr__(self) -> str:
        """The name."""
        return f"Fighter({self.sheet.get('name')!r})"


class Scene:
    """A working copy: the fighters in play, the ground, the traps and the rules' inputs, all for the rules to change.

    Made by `FightState.thaw()` (statuses, ground and traps copied) or `FightState.view()` (the state's own, to be
    read only), and turned back into a state by `freeze()`. It holds what the engine used to reach through module
    globals: `ground` (the objects on the ground), `traps` (`{"spent": set, "revealed": set}`), `hide_unrevealed`
    (the AI's view), the `sides`, the scene tags `env`, the map `grid`, the `library`, the `grapples` (the clinch,
    pin and hold relations of everyone in the fight, not only of the fighters in this scene) and the `spills` (the
    puddles the steps laid on the floor, spills: one record a cell, in the order laid).
    """

    def __init__(self, *, ground: list | None = None, traps: dict | None = None) -> None:
        """An empty scene (nobody, nothing on the ground, no trap spent), or one around the given ground and traps."""
        self.fighters: list[Fighter] = []
        self.by_id: dict[str, Fighter] = {}
        self.ground: list[dict] = [] if ground is None else ground
        self.grapples: list[dict] = []
        self.traps: dict = {"spent": set(), "revealed": set()} if traps is None else traps
        self.spills: list[dict] = []
        self.hide_unrevealed = False
        self.sides: dict[str, str] = {}
        self.env: set[str] = set()
        self.grid: dict | None = None
        self.library: Library | None = None
        self.state: FightState | None = None  # where it was made from (None: not from a state)

    def add(self, sheet: Mapping, status: dict) -> Fighter:
        """Put a fighter with this sheet and status in the scene and return their view."""
        f = Fighter(sheet, status, self)
        self.fighters.append(f)
        self.by_id[sheet["_id"]] = f
        return f

    def freeze(self) -> FightState:
        """The state this scene is now: the origin's definitions, with what the rules changed."""
        origin = self.state
        if origin is None:
            msg = "this scene was not made from a state"
            raise ValueError(msg)
        fighters = dict(origin.fighters)
        fighters.update({i: f.status for i, f in self.by_id.items()})
        return FightState(
            defs=origin.defs,
            fighters=fighters,
            present=origin.present,
            ground=tuple(self.ground),
            grapples=tuple(self.grapples),
            traps=Traps(frozenset(self.traps["spent"]), frozenset(self.traps["revealed"])),
            spills=tuple(self.spills),
            sides=origin.sides,
            env=origin.env,
            hide_unrevealed=origin.hide_unrevealed,
            turns=origin.turns,
            scenario=origin.scenario,
            marks=origin.marks,
        )


class Traps(NamedTuple):
    """The traps' state of a fight: the `once` effects that fired as (x, y, i), and the hidden cells set off."""

    spent: frozenset = frozenset()
    revealed: frozenset = frozenset()


@dataclass(frozen=True, slots=True, eq=False)
class Defs:
    """What a fight is played with and nothing changes: the sheets by id, the library and the map.

    Every state of a fight shares one. Joining someone makes a new `Defs` with one more sheet.
    """

    sheets: Mapping[str, dict]
    library: Library
    grid: dict

    def with_sheet(self, sheet: dict) -> Defs:
        """These definitions plus `sheet` (replacing the one with its id)."""
        return Defs({**self.sheets, sheet["_id"]: sheet}, self.library, self.grid)

    def with_grid(self, grid: dict) -> Defs:
        """These definitions on another map."""
        return Defs(self.sheets, self.library, grid)


@dataclass(frozen=True, slots=True)
class Turns:
    """Whose turn it is on the fight screen: carried by the state, never read by the rules.

    `order` is the fighters' ids, highest initiative first, with each one's sort key in `keys` (`(total, bonus,
    tiebreak)`, which slots a joiner); `at` is the index in `order` of the fighter whose turn it is, `no` the turns
    taken so far (skipped ones included), `due` whether the order wrapped (the next turn starts a round) and `acted`
    whether the fighter at `at` has played (an act or an upkeep) since their turn began.
    """

    order: tuple[str, ...] = ()
    keys: Mapping[str, tuple] = field(default_factory=dict)
    at: int = 0
    no: int = 0
    due: bool = False
    acted: bool = False

    def record(self) -> dict:
        """The turns as `fight.state` keeps them."""
        return {
            "order": list(self.order),
            "keys": {i: list(k) for i, k in self.keys.items()},
            "at": self.at,
            "no": self.no,
            "due": self.due,
            "acted": self.acted,
        }

    @classmethod
    def from_record(cls, rec: Mapping) -> Turns:
        """The turns a record keeps (`record()` read back)."""
        return cls(
            order=tuple(rec.get("order", ())),
            keys={i: tuple(k) for i, k in dict(rec.get("keys") or {}).items()},
            at=int(rec.get("at", 0)),
            no=int(rec.get("no", 0)),
            due=bool(rec.get("due", False)),
            acted=bool(rec.get("acted", False)),
        )


@dataclass(frozen=True, slots=True, eq=False)
class FightState:
    """Everything that changes during a fight, as a value; nothing in the engine changes one once it is built.

    `fighters` maps an id to the fighter's status (the keys `current_status` had), in join order; `present` says who is
    in the scene now (the others left or fled, their entry is kept); `ground` is the objects on the ground, `traps`
    the traps' state, `grapples` the clinch, pin and hold relations between fighters (by id, see resolve.grapple()),
    `sides` the fight's override of each fighter's side, `env` the scene tags and `hide_unrevealed` the AI's view
    (unrevealed hidden cells don't fire). `defs` is what it is played with (`Defs`). `turns` and
    `scenario` (the fight screen's `ScenarioState.to_json()`, the round included) are carried for the screen and
    never read by the rules; None outside it. `marks` is the ground's marks (blood, scorch: marks.py), the newest last,
    written by the session after a turn and never read by the rules either (the AI's view carries none). `spills` are
    rule state (spills): the puddles a `spill` step laid, `{at, kind, by, left, turns, effect}` each, one a cell, in the
    order laid.
    """

    defs: Defs
    fighters: Mapping[str, dict]
    present: frozenset[str] = frozenset()
    ground: tuple[dict, ...] = ()
    grapples: tuple[dict, ...] = ()
    traps: Traps = field(default_factory=Traps)
    sides: Mapping[str, str] = field(default_factory=dict)
    env: frozenset[str] = frozenset()
    hide_unrevealed: bool = False
    turns: Turns | None = None
    scenario: Mapping | None = None
    marks: tuple[dict, ...] = ()
    spills: tuple[dict, ...] = ()

    def _fields(self) -> tuple:
        return (
            self.fighters,
            self.present,
            self.ground,
            self.grapples,
            self.traps,
            self.sides,
            self.env,
            self.hide_unrevealed,
            self.turns,
            self.scenario,
            self.marks,
            self.spills,
        )

    def __eq__(self, other: object) -> bool:
        """The same fighters, ground, traps and so on, on the same definitions (or equal ones)."""
        if not isinstance(other, FightState):
            return NotImplemented
        same_defs = self.defs is other.defs or (
            self.defs.sheets == other.defs.sheets and self.defs.grid is other.defs.grid
        )
        return same_defs and self._fields() == other._fields()

    __hash__ = None  # type: ignore[assignment]  a state holds dicts

    def snapshot(self) -> tuple:
        """A copy of everything that changes (not the definitions), to compare a state with itself later."""
        return (
            {i: copy_status(s) for i, s in self.fighters.items()},
            self.present,
            copy.deepcopy(self.ground),
            copy.deepcopy(self.grapples),
            self.traps,
            dict(self.sides),
            self.env,
            self.hide_unrevealed,
            self.turns,
            copy.deepcopy(self.scenario),
            copy.deepcopy(self.marks),
            copy.deepcopy(self.spills),
        )

    def ids(self) -> list[str]:
        """Who is in the scene now, in join order (those with a sheet: a recorded fighter without one waits)."""
        sheets = self.defs.sheets
        return [i for i in self.fighters if i in self.present and i in sheets]

    def status(self, fid: str) -> dict:
        """The status of fighter `fid` (KeyError when the state has none)."""
        return self.fighters[fid]

    def replace(self, **changes: object) -> FightState:
        """This state with some fields changed."""
        return dataclass_replace(self, **changes)

    def with_status(self, fid: str, status: dict) -> FightState:
        """This state with fighter `fid`'s status replaced (added at the end when new)."""
        return self.replace(fighters={**self.fighters, fid: status})

    def ai_view(self) -> FightState:
        """This state as the AI sees it: unrevealed hidden cells don't fire, and no ground marks."""
        if self.hide_unrevealed and not self.marks:
            return self
        return self.replace(hide_unrevealed=True, marks=())

    def _scene(self, ids: Iterable[str] | None, *, copy_it: bool) -> Scene:
        scene = Scene()
        scene.state = self
        scene.library, scene.grid = self.defs.library, self.defs.grid
        scene.hide_unrevealed, scene.sides, scene.env = self.hide_unrevealed, dict(self.sides), set(self.env)
        if copy_it:
            scene.ground = copy_ground(self.ground)
            scene.grapples = copy_grapples(self.grapples)
            scene.traps = {"spent": set(self.traps.spent), "revealed": set(self.traps.revealed)}
            scene.spills = [dict(x) for x in self.spills]  # a record is replaced whole, never changed in place
        else:
            scene.ground = list(self.ground)
            scene.grapples = list(self.grapples)
            scene.traps = {"spent": self.traps.spent, "revealed": self.traps.revealed}
            scene.spills = list(self.spills)
        for i in self.ids() if ids is None else list(ids):
            status = self.fighters[i]
            scene.add(self.defs.sheets[i], copy_status(status) if copy_it else status)
        return scene

    def thaw(self, ids: Iterable[str] | None = None) -> Scene:
        """A working copy for the rules to change: statuses, ground and traps copied, one `Fighter` per id.

        The ids default to everyone present.
        """
        return self._scene(ids, copy_it=True)

    def view(self, ids: Iterable[str] | None = None) -> Scene:
        """A read-only look: `Fighter`s over the state's own statuses, nothing copied. Nobody must change them."""
        return self._scene(ids, copy_it=False)

    def scene(self) -> list[Fighter]:
        """Views of everyone present, in join order (read only)."""
        return self.view().fighters


def command_id(x: object) -> str | None:
    """A fighter reference as an id: None, an id, or anything with an id (a `Fighter`, a sheet dict)."""
    if x is None or isinstance(x, str):
        return x
    return x["_id"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Command:
    """One action: who does what to whom, with the move around it. Fighters by id; a `Fighter` is turned into its id.

    `action` is an id in the actor's pool or an inline action (tests, balance, the editor); `object` an index into the
    state's ground (a pick-up from the ground) or a new object; `item` an index into the actor's pack (a draw, a use
    from the pack); `content` an index into the contents of the container `object` names (a loot); `others` the scene
    beside the actor and target (None:
    everyone present); `to`, `then`, `away`, `land` and `aim` (the cell an area action is aimed at) are engine cells;
    `env` the scene tags for this command (None: the state's). `targets` is the target of each hit of an action of
    several hits, in order (the ones it leaves out go to `target`; `target` is its first when only it is given),
    `aims` the cell of each shell of an area of several hits beside `aim` the same way (multi-hit-actions). `spot` is
    where on the body the player aims an action with `hit_spot`, in words ("the jaw"): for the narrator alone.
    """

    actor: str
    action: str | Mapping
    target: str | None = None
    others: tuple[str, ...] | None = None
    object: int | Mapping | None = None
    compel_target: str | None = None
    to: tuple | None = None
    then: tuple | None = None
    away: tuple | None = None
    land: tuple | None = None
    env: frozenset[str] | None = None
    item: int | None = None
    aim: tuple | None = None
    content: int | None = None
    targets: tuple[str, ...] | None = None
    aims: tuple[tuple, ...] | None = None
    spot: str | None = None

    def __post_init__(self) -> None:
        """Turn fighters into ids, cells into tuples, `others` into a tuple and `env` into a frozenset.

        `targets` and `aims` become tuples, `target` and `aim` their first when not given; an empty one is None.
        """
        setter = object.__setattr__
        setter(self, "actor", command_id(self.actor))
        if self.targets is not None:
            setter(self, "targets", tuple(command_id(t) for t in self.targets) or None)
            if self.target is None and self.targets:
                setter(self, "target", self.targets[0])
        if self.aims is not None:
            setter(self, "aims", tuple(tuple(c) for c in self.aims) or None)
            if self.aim is None and self.aims:
                setter(self, "aim", self.aims[0])
        setter(self, "target", command_id(self.target))
        setter(self, "compel_target", command_id(self.compel_target))
        if self.others is not None:
            ids = (o if isinstance(o, str) else command_id(o) for o in self.others)
            setter(self, "others", tuple(i for i in ids if i is not None))  # a missing target in the list is no one
        for k in ("to", "then", "away", "land", "aim"):
            if getattr(self, k) is not None:
                setter(self, k, tuple(getattr(self, k)))
        if self.env is not None:
            setter(self, "env", frozenset(self.env))
        if self.spot is not None:
            setter(self, "spot", " ".join(self.spot.split()) or None)

    def record(self, grid: dict | None = None) -> dict:
        """The command as the log writes it: only what is set, cells as files write them (with the level)."""
        from fights.engine import resolve as R  # noqa: PLC0415  resolve imports this module

        out: dict = {"actor": self.actor, "action": self.action}
        for k in ("target", "compel_target"):
            if getattr(self, k) is not None:
                out[k] = getattr(self, k)
        if self.others is not None:
            out["others"] = list(self.others)
        if self.object is not None:
            out["object"] = self.object
        if self.item is not None:
            out["item"] = self.item
        if self.content is not None:
            out["content"] = self.content
        for k in ("to", "then", "away", "land", "aim"):
            if getattr(self, k) is not None:
                out[k] = R.from_cell(getattr(self, k), grid)
        if self.env is not None:
            out["env"] = sorted(self.env)
        if self.targets is not None and any(t != self.target for t in self.targets):
            out["targets"] = list(self.targets)  # "all on the target" is what an absent one says
        if self.aims is not None and any(c != self.aim for c in self.aims):
            out["aims"] = [R.from_cell(c, grid) for c in self.aims]
        if self.spot is not None:
            out["spot"] = self.spot
        return out

    @classmethod
    def from_record(cls, rec: Mapping, grid: dict | None = None) -> Command:
        """The command a log entry wrote (`record()` read back)."""
        from fights.engine import resolve as R  # noqa: PLC0415  resolve imports this module

        keys = ("actor", "action", "target", "compel_target", "object", "item", "content", "spot")
        kw: dict = {k: rec[k] for k in keys if k in rec}
        if "others" in rec:
            kw["others"] = tuple(rec["others"])
        for k in ("to", "then", "away", "land", "aim"):
            if k in rec:
                kw[k] = R.to_cell(rec[k], grid)
        if "env" in rec:
            kw["env"] = frozenset(rec["env"])
        if "targets" in rec:
            kw["targets"] = tuple(rec["targets"])
        if "aims" in rec:
            kw["aims"] = tuple(R.to_cell(c, grid) for c in rec["aims"])
        return cls(**kw)
