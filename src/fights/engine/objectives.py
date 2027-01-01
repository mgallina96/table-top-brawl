"""A scenario's objectives and reinforcement waves: when a scenario fight ends, and who comes in when.

Engine only: the fight screen (fights.present.fight.logic) keeps a `ScenarioState`, calls `due_waves()` and
`check_outcome()` after every played or skipped turn and at the start of every round, brings the waves in and
stops the fight on an outcome. Records are a scenario's `objectives` and `waves` (schema.Objective / schema.Wave),
as plain dicts.

- `able(c)`: in the fight, not dead, able to act (R.can_act()) and not fixed: who counts for the objectives.
- Objective types (the side's win unless said): `last_side` (everyone able is on the side, at least one),
  `defeat` (every one of `who`, preset ids, else every enemy ever in the fight, is not able or has fled),
  `survive` (round `rounds` + 1 has begun and one of the side is able), `escape` (`count`, default everyone of
  the side at the start, of the side have fled), `reach` (the fighter whose turn just ended is of the side, able,
  in `zone`), `take` (that fighter is of the side and holds an object named `object`), `protect` (the side
  **loses** when one of `who` is not able), `finish` (obstacle-courses: `count` runners, else every runner, have
  finished or are out; a win when one finished, else a loss).
- Runners of a `finish` (the side's fighters who aren't fixed, every one without a side) who end their own turn in its
  zone able *finish* (`finishing()`, `finish_runner()`): recorded with the round in `ScenarioState.finished` and taken
  off the map like one who flees, but not fled. A finished runner counts as standing and safe for every other
  objective.
- The order of falling (points-tournaments): a match that places its fighters by it starts with `ScenarioState.fallen`
  a list, which `check_outcome()` keeps up to date (`note_fallen()`); in every other fight it is None and not saved.
- `preset_fates(state, statuses)`: what became of each preset at the outcome (a campaign's flags read it).
- Triggers: `round` (at the start of that round), `entered` + `side` (one of the side ends a turn in the zone),
  `down` + `count` (that many of the side are not able).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from fights.engine import resolve as R

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

# how an outcome is said when the objective has no `text`
DEFAULT_TEXT = {
    "last_side": "everyone left standing is with them",
    "defeat": "every foe is out of the fight",
    "survive": "they held out",
    "escape": "they got away",
    "reach": "the job is done",
    "take": "the job is done",
    "finish": "they made it",
}
DEAD_SHARE = -1.0  # a dead fighter's share of max HP (hp_share()): below anyone alive
NOBODY = "nobody made it"  # a `finish` with no runner home


@dataclass
class ScenarioState:
    """Where a scenario fight stands.

    Where a scenario fight stands, every fighter in it by id: the round (from 1), preset ids -> fighter ids
    (`refs`), who fled, who each side had at the start (`started`), everyone who was ever in the fight (`seen`: id ->
    side, fixtures left out; `names`: id -> name, so an outcome can name someone no longer in the scene),
    the waves already in (indexes; `repeats`: a repeating wave still to come again, its index -> [arrivals so far,
    the round it comes next]), the outcome ({side, result: win|lose, text}) and whether play went on after
    it (`done`: no objective is checked again); `aftermath`: a tournament's high-risk match's extra round after its
    outcome, the fighters still to take their turn in it (None: no extra round, or none yet); `aftermath_cycle`: the
    full turn order of an extra round, set at the outcome (each further extra round starts from it again);
    `aftermath_left`: the extra rounds still to start after the current one. `peace`: a peaceful place's fight is in
    its peace state (peace-mode: no turn order, nobody fights). `finished`: the runners of a `finish` objective who
    made it, in finishing order, as {id, round} (obstacle-courses). `split`: the fighters who split apart and left
    (creature-split): down for `protect`, never fled, never finished. `fallen`: in a match whose places are the order
    of falling (a tournament's free for all), the fighters who started it and are out now, in the order they went out,
    as {id, round, turn, share: their share of max HP then, None when they left}; None: not kept.
    """

    round: int = 1
    refs: dict = field(default_factory=dict)
    fled: list = field(default_factory=list)
    started: dict = field(default_factory=dict)
    seen: dict = field(default_factory=dict)
    names: dict = field(default_factory=dict)
    waves_done: list = field(default_factory=list)
    repeats: dict = field(default_factory=dict)
    outcome: dict | None = None
    done: bool = False
    aftermath: list | None = None
    aftermath_cycle: list | None = None
    aftermath_left: int = 0
    peace: bool = False
    finished: list = field(default_factory=list)
    split: list = field(default_factory=list)
    fallen: list | None = None

    def to_json(self) -> dict:
        """The state as plain JSON values (from_json() reads it back)."""
        return {
            "round": self.round,
            "refs": dict(self.refs),
            "fled": list(self.fled),
            "started": {s: list(n) for s, n in self.started.items()},
            "seen": dict(self.seen),
            "names": dict(self.names),
            "waves_done": list(self.waves_done),
            "repeats": {str(i): list(r) for i, r in self.repeats.items()},
            "outcome": dict(self.outcome) if self.outcome else None,
            "done": self.done,
            "aftermath": list(self.aftermath) if self.aftermath is not None else None,
            "aftermath_cycle": list(self.aftermath_cycle) if self.aftermath_cycle is not None else None,
            "aftermath_left": self.aftermath_left,
            **({"peace": True} if self.peace else {}),
            **({"finished": [dict(f) for f in self.finished]} if self.finished else {}),
            **({"split": list(self.split)} if self.split else {}),
            **({"fallen": [dict(f) for f in self.fallen]} if self.fallen is not None else {}),
        }

    @classmethod
    def from_json(cls, data: object, index: dict[str, str] | None = None) -> ScenarioState:
        """A saved state (to_json()); None or something else is a fresh one, missing keys their defaults.

        With `index` (name -> id, R.name_index()) the state was saved with names (a `fight.settings` without
        `version`): every fighter in it is translated to an id, a name it doesn't know is dropped, and `names`
        is filled from it.
        """
        if not isinstance(data, dict):
            return cls()
        out = cls()
        if index is not None:
            data = migrate_state(data, index)
        if isinstance(data.get("round"), int) and data["round"] >= 1:
            out.round = data["round"]
        out.refs = {str(k): str(v) for k, v in dict(data.get("refs") or {}).items()}
        out.fled = [str(n) for n in data.get("fled") or []]
        out.started = {str(s): [str(n) for n in names] for s, names in dict(data.get("started") or {}).items()}
        out.seen = {str(k): v for k, v in dict(data.get("seen") or {}).items()}
        out.names = {str(k): str(v) for k, v in dict(data.get("names") or {}).items()}
        out.waves_done = [i for i in data.get("waves_done") or [] if isinstance(i, int)]
        out.repeats = {
            int(i): [int(n) for n in r]
            for i, r in dict(data.get("repeats") or {}).items()
            if str(i).isdigit() and isinstance(r, list) and len(r) == 2  # noqa: PLR2004 - [arrivals, next round]
        }
        out.outcome = dict(data["outcome"]) if isinstance(data.get("outcome"), dict) else None
        out.done = bool(data.get("done"))
        if isinstance(data.get("aftermath"), list):
            out.aftermath = [str(n) for n in data["aftermath"]]
        if isinstance(data.get("aftermath_cycle"), list):
            out.aftermath_cycle = [str(n) for n in data["aftermath_cycle"]]
        left = data.get("aftermath_left")
        out.aftermath_left = left if isinstance(left, int) and not isinstance(left, bool) and left > 0 else 0
        out.peace = data.get("peace") is True
        out.finished = [
            {"id": str(f["id"]), "round": int(f.get("round", 1))}
            for f in data.get("finished") or []
            if isinstance(f, dict) and f.get("id") is not None
        ]
        out.split = [str(n) for n in data.get("split") or []]
        if isinstance(data.get("fallen"), list):
            out.fallen = [dict(f) for f in data["fallen"] if isinstance(f, dict) and f.get("id") is not None]
        return out

    def note(self, chars: Sequence[dict], sides: dict | None = None) -> None:
        """Remember everyone in the fight now (id -> side, and their name; not fixtures), for `defeat` and `escape`."""
        for c in chars:
            if not R.fixed(c):
                self.seen[R.fid(c)] = R.side_of(c, sides)
                self.names[R.fid(c)] = c["name"]

    def start(self, chars: Sequence[dict], sides: dict | None = None) -> None:
        """The sides as the fight starts (once: a resumed state keeps its own)."""
        self.note(chars, sides)
        if self.started:
            return
        for c in chars:
            side = R.side_of(c, sides)
            if side is not None and not R.fixed(c):
                self.started.setdefault(side, []).append(R.fid(c))

    def note_fallen(self, chars: Sequence[dict], sides: dict | None, turn: int) -> None:
        """Bring `fallen` up to date after turn number `turn` (nothing when it isn't kept).

        Of the fighters who started the fight, those out now and not listed go to its end, those back in come off it.
        One who split apart is out when nobody of their side can act (the pieces stand for them).
        """
        if self.fallen is None:
            return
        by_id = {R.fid(c): c for c in chars}
        standing = {R.side_of(c, sides) for c in chars if able(c)}

        def out(fid: str, side: str) -> bool:
            if fid in self.split:
                return side not in standing
            return fid not in by_id or not able(by_id[fid])

        gone = [i for side, ids in self.started.items() for i in ids if out(i, side)]
        kept = [f for f in self.fallen if f["id"] in gone]
        listed = {f["id"] for f in kept}
        self.fallen = kept + [
            {"id": i, "round": self.round, "turn": turn, "share": hp_share(by_id[i]) if i in by_id else None}
            for i in gone
            if i not in listed
        ]

    def finished_ids(self) -> list[str]:
        """The runners who finished, in finishing order."""
        return [f["id"] for f in self.finished]

    def split_off(self, c: dict, sides: dict | None = None) -> None:
        """`c` split apart and left the fight (creature-split): beaten, not fled (the pieces stand for its side)."""
        self.note([c], sides)
        if R.fid(c) not in self.split:
            self.split.append(R.fid(c))

    def flee(self, c: dict, sides: dict | None = None) -> None:
        """`c` left the fight (fled, or left through the roster): counts for `escape` and `defeat`."""
        self.note([c], sides)
        if R.fid(c) not in self.fled:
            self.fled.append(R.fid(c))


def migrate_state(data: dict, index: dict[str, str]) -> dict:
    """A scenario state saved with names (before fighter ids), its fighters by id through `index` (name -> id).

    `refs` values, `fled`, `started`, `seen` keys, `aftermath` and `aftermath_cycle`; a name `index` doesn't know is
    dropped. `names` maps each id back to the name it was saved under.
    """

    def ids(names: object) -> list[str]:
        return [index[n] for n in names or [] if isinstance(n, str) and n in index]

    out = dict(data)
    out["refs"] = {k: index[v] for k, v in dict(data.get("refs") or {}).items() if v in index}
    out["fled"] = ids(data.get("fled"))
    out["started"] = {s: ids(n) for s, n in dict(data.get("started") or {}).items()}
    out["seen"] = {index[n]: s for n, s in dict(data.get("seen") or {}).items() if n in index}
    for key in ("aftermath", "aftermath_cycle"):
        if isinstance(data.get(key), list):
            out[key] = ids(data[key])
    names = [*dict(data.get("seen") or {}), *dict(data.get("refs") or {}).values(), *(data.get("fled") or [])]
    out["names"] = {index[n]: n for n in names if isinstance(n, str) and n in index}
    return out


def defaults(scenario: dict) -> list[dict]:
    """A scenario's objectives: its own, else `last_side` for every side of its presets and slots (file order)."""
    if scenario.get("objectives"):
        return [dict(o) for o in scenario["objectives"]]
    sides = [e["side"] for k in ("fighters", "slots") for e in scenario.get(k) or [] if e.get("side")]
    return [{"type": "last_side", "side": s} for s in dict.fromkeys(sides)]


def preset_fates(state: ScenarioState, statuses: dict[str, dict]) -> dict[str, str]:
    """What became of each preset with an id at the outcome: {preset id: "fled" | "dead" | "alive"}.

    `fled` when its fighter is in the state's `fled`, `dead` when its status (`statuses`, by fighter id: the fight
    state's, which keeps the fled) is dead, else `alive` (down and out cold count as alive). A preset whose fighter
    has no status is alive.
    """
    out = {}
    for pid, fid in state.refs.items():
        s = statuses.get(fid)
        out[pid] = "fled" if fid in state.fled else ("dead" if s is not None and R.dead_status(s) else "alive")
    return out


def able(c: dict) -> bool:
    """Counts for the objectives: not dead, able to act, not a fixture."""
    return not R.dead(c) and R.can_act(c) and not R.fixed(c)


def hp_share(c: dict) -> float:
    """A fighter's HP as a share of their max (dead: below anyone alive), to tell apart who is better off."""
    if R.dead(c):
        return DEAD_SHARE
    s = R.st(c)
    return s["hp"] / max(s["max_hp"], 1)


def side_name(side: str) -> str:
    """The side's name with a capital first letter, for an outcome's text."""
    return side[:1].upper() + side[1:]


def in_rect(cell: Sequence[int] | None, zone: Sequence[int], grid: dict | None = None) -> bool:
    """Whether the engine cell `cell` lies in `zone` as the scenario writes it.

    (x1, y1, x2, y2, corners in any order; a 5th number is its level, on `grid`: R.cell_in_zone()).
    """
    return R.cell_in_zone(cell, zone, grid)


def goal_for(
    entry: dict | None, side: str | None, objectives: Iterable[dict] | None, *, fixed: bool = False
) -> list | None:
    """A fighter's goal zone (goal-zones): its entry's `goal`, else its side's first `reach` or `finish` zone.

    Else, for a fighter who isn't `fixed`, the zone of the first `finish` objective with no side (everyone races).
    `entry` is its preset, wave fighter or slot (None: none), `side` its side in the fight, `objectives` the
    fight's. The zone as the scenario writes it (a copy).
    """
    if entry and entry.get("goal"):
        return list(entry["goal"])
    objectives = list(objectives or ())
    own = (
        next((o for o in objectives if o.get("type") in ("reach", "finish") and o.get("side") == side), None)
        if side is not None
        else None
    )
    if own is None and not fixed:
        own = next((o for o in objectives if o.get("type") == "finish" and not o.get("side")), None)
    return list(own["zone"]) if own and own.get("zone") else None


def runner_of(o: dict, side: str | None, *, fixed: bool = False) -> bool:
    """Whether a fighter of `side` (`fixed` or not) races in the `finish` objective `o`."""
    return not fixed and (not o.get("side") or side == o["side"])


def finishing(
    objectives: Iterable[dict], c: dict, sides: dict | None, state: ScenarioState, grid: dict | None = None
) -> dict | None:
    """The `finish` objective `c` finishes now, ending their own turn (able, in its zone, not finished yet), or None."""
    if state.done or not able(c) or R.fid(c) in state.finished_ids():
        return None
    side = R.side_of(c, sides)
    return next(
        (
            o
            for o in objectives
            if o.get("type") == "finish"
            and runner_of(o, side, fixed=R.fixed(c))
            and in_rect(R.position(c), o["zone"], grid)
        ),
        None,
    )


def finish_runner(state: ScenarioState, c: dict, sides: dict | None = None) -> None:
    """`c` finished: recorded with the round, in finishing order (the caller takes them off the map, not as fled)."""
    state.note([c], sides)
    if R.fid(c) not in state.finished_ids():
        state.finished.append({"id": R.fid(c), "round": state.round})


def runners(o: dict, state: ScenarioState) -> list[str]:
    """The runners of the `finish` objective `o`: everyone ever in the fight (not fixed) of its side, or everyone."""
    return [i for i, side in state.seen.items() if runner_of(o, side)]


def outcome_of(o: dict, result: str = "win", name: str | None = None) -> dict:
    """Objective `o`'s outcome: {side, result, type, text}."""
    side = o["side"]
    if result == "lose":
        text = o.get("text") or f"{name} is down"
        return {"side": side, "result": "lose", "type": o["type"], "text": f"{side_name(side)} lose: {text}"}
    text = o.get("text") or DEFAULT_TEXT[o["type"]]
    return {"side": side, "result": "win", "type": o["type"], "text": f"{side_name(side)} win: {text}"}


def fled_of(side: str, state: ScenarioState) -> list[str]:
    """The fighters of `side` who fled."""
    return [n for n in state.fled if state.seen.get(n) == side]


def _met_able(
    o: dict, kind: str, chars: Sequence[dict], mine: Callable[[dict], bool], state: ScenarioState
) -> dict | None:
    home = [state.seen.get(i) for i in state.finished_ids()]  # finished: standing for their side
    if kind == "last_side":
        up = [c for c in chars if able(c)]
        ours = all(mine(c) for c in up) and all(h == o["side"] for h in home)
        return outcome_of(o) if (up or home) and ours else None
    alive = any(able(c) and mine(c) for c in chars) or o["side"] in home
    return outcome_of(o) if state.round > o["rounds"] and alive else None


def _met_defeat(o: dict, side: str, by_id: dict[str, dict], state: ScenarioState) -> dict | None:
    if o.get("who"):
        ids = [state.refs.get(i) for i in o["who"]]
        if None in ids:
            return None  # not in the fight (yet)
    else:
        ids = [n for n, s in state.seen.items() if s != side]
    if not ids:
        return None
    home = state.finished_ids()  # finished is not beaten
    beaten = all(n not in home and (n in state.fled or n not in by_id or not able(by_id[n])) for n in ids)
    return outcome_of(o) if beaten else None


def _met_finish(o: dict, by_id: dict[str, dict], state: ScenarioState) -> dict | None:
    """A `finish`: `count` runners home, else (or when that can't come any more) every runner home or out."""
    field_ = runners(o, state)
    home = [i for i in state.finished_ids() if i in field_]
    if not field_:
        return None
    if o.get("count") and len(home) >= o["count"]:
        return finish_outcome(o, home, state)
    out = all(i in home or i in state.fled or i not in by_id or not able(by_id[i]) for i in field_)
    return finish_outcome(o, home, state) if out else None


def finish_outcome(o: dict, home: Sequence[str], state: ScenarioState) -> dict:
    """A `finish` objective's outcome: a win listing who made it, in order, with their rounds; else a loss.

    With no `side` the side is the first finisher's (None when nobody made it).
    """
    side = o.get("side") or (state.seen.get(home[0]) if home else None)
    rounds = {f["id"]: f["round"] for f in state.finished}
    order = [{"id": i, "name": state.names.get(i, i), "round": rounds[i]} for i in home]
    if not home:
        text = o.get("text") or NOBODY
        said = f"{side_name(side)} lose: {text}" if side else f"Nobody wins: {text}"
        return {"side": side, "result": "lose", "type": "finish", "text": said, "finish": []}
    said = ", ".join(f"{r['name']} in round {r['round']}" for r in order)
    text = o.get("text") or DEFAULT_TEXT["finish"]
    head = f"{side_name(side)} win" if side else f"{order[0]['name']} wins"  # a sideless race: the first one home
    return {"side": side, "result": "win", "type": "finish", "text": f"{head}: {text}: {said}", "finish": order}


def _met_reach_take(
    o: dict,
    kind: str,
    by_id: dict[str, dict],
    mine: Callable[[dict], bool],
    ended_turn: dict | None,
    *,
    grid: dict | None = None,
) -> dict | None:
    c = ended_turn
    if c is None or R.fid(c) not in by_id or not mine(c):
        return None
    if kind == "reach":
        return outcome_of(o) if able(c) and in_rect(R.position(c), o["zone"], grid) else None
    held = R.st(c).get("holding")
    ok = isinstance(held, dict) and str(held.get("name", "")).lower() == o["object"].lower()
    return outcome_of(o) if ok else None


def _met_protect(o: dict, by_id: dict[str, dict], state: ScenarioState) -> dict | None:
    for i in o["who"]:
        ref = state.refs.get(i)
        if ref in state.split:  # split apart: down for good (creature-split)
            return outcome_of(o, "lose", state.names.get(ref) or ref)
        c = by_id.get(ref) if ref else None
        if c is not None and not able(c):
            return outcome_of(o, "lose", state.names.get(ref) or c["name"])
    return None


def met(
    o: dict,
    chars: Sequence[dict],
    sides: dict | None,
    state: ScenarioState,
    ended_turn: dict | None = None,
    *,
    grid: dict | None = None,
) -> dict | None:
    """Objective `o`'s outcome when it holds now, else None (`grid`: the map a zone's level is on)."""
    side, kind = o.get("side"), o["type"]
    by_id = {R.fid(c): c for c in chars}
    mine = lambda c: R.side_of(c, sides) == side  # noqa: E731
    if kind == "finish":
        return _met_finish(o, by_id, state)
    if kind in ("last_side", "survive"):
        return _met_able(o, kind, chars, mine, state)
    if kind == "defeat":
        return _met_defeat(o, side, by_id, state)
    if kind == "escape":
        need = o.get("count") or len(state.started.get(side, ()))
        return outcome_of(o) if need and len(fled_of(side, state)) >= need else None
    if kind in ("reach", "take"):
        return _met_reach_take(o, kind, by_id, mine, ended_turn, grid=grid)
    return _met_protect(o, by_id, state) if kind == "protect" else None


def check_outcome(
    objectives: list[dict],
    chars: Sequence[dict],
    grid: dict | None,
    sides: dict | None,
    state: ScenarioState,
    *,
    ended_turn: dict | None = None,
    turn: int = 0,
) -> dict | None:
    """The first objective met, in list order, as an outcome, or None (who fell, in turn number `turn`, noted first).

    The first objective met, in list order, as an outcome ({side, result, type, text}), or None. `ended_turn`:
    the fighter whose turn just ended (reach, take).
    """
    state.note(chars, sides)
    state.note_fallen(chars, sides, turn)
    for o in objectives:
        if out := met(o, chars, sides, state, ended_turn, grid=grid):
            return out
    return None


def due_waves(
    waves: list[dict],
    chars: Sequence[dict],
    sides: dict | None,
    state: ScenarioState,
    *,
    ended_turn: dict | None = None,
    round_started: bool = False,
    grid: dict | None = None,
) -> list[int]:
    """The indexes of the waves to bring in now (none already in).

    The indexes of the waves to bring in now (none already in): `round` when that round has just started (or a
    later one: a resumed fight), `entered` when `ended_turn` is of the side and ends in the zone, `down` when at
    least `count` of the side are not able; a repeating wave that came already, when the round it comes next has
    started (wave_came()).
    """
    out = []
    for i, w in enumerate(waves):
        if i in state.waves_done:
            continue
        when = w["when"]
        if i in state.repeats:
            if round_started and state.round >= state.repeats[i][1]:
                out.append(i)
        elif when.get("round") is not None:
            if round_started and state.round >= when["round"]:
                out.append(i)
        elif when.get("entered") is not None:
            c = ended_turn
            if (
                c is not None
                and any(o is c for o in chars)
                and R.side_of(c, sides) == when["side"]
                and not R.dead(c)
                and in_rect(R.position(c), when["entered"], grid)
            ):
                out.append(i)
        elif when.get("down") is not None:
            side = [c for c in chars if R.side_of(c, sides) == when["down"] and not R.fixed(c)]
            if sum(not able(c) for c in side) >= when["count"]:
                out.append(i)
    return out


def wave_came(waves: list[dict], i: int, state: ScenarioState) -> None:
    """Wave `i` came in: done, or (a repeating wave with arrivals left) due again `every` rounds from this one."""
    w = waves[i]
    came = state.repeats.get(i, [0, 0])[0] + 1
    if came >= (w.get("times") or 1):
        state.repeats.pop(i, None)
        state.waves_done.append(i)
    else:
        state.repeats[i] = [came, state.round + w["every"]]


def hint(objectives: list[dict], _chars: Sequence[dict], _sides: dict | None, state: ScenarioState) -> str:
    """The sub-title's word on the first objective with a count or a round, or "".

    The sub-title's word on the first objective with a count or a round ("survive to round 8", "1 of 2 out"),
    or "".
    """
    for o in objectives:
        if o["type"] == "survive":
            return f"survive to round {o['rounds']}"
        if o["type"] == "finish":
            field_ = runners(o, state)
            home = [i for i in state.finished_ids() if i in field_]
            return f"Finished {len(home)}/{len(field_)}"
        if o["type"] == "escape":
            need = o.get("count") or len(state.started.get(o["side"], ()))
            return f"{len(fled_of(o['side'], state))} of {need} out"
    return ""
