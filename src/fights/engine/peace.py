"""Peaceful places (peace-mode): the rules of a place that opens in peace, free of Textual.

A world's place with `peace` opens its scenario on the fight screen in a peace state (the scenario record's `peace`,
`objectives.ScenarioState`): no initiative, the party walks freely, talks, picks things up and tends itself, until
someone starts a fight on the same map; the fight calms down back to peace. This module decides what that needs and
the chronicle keeps: what a party fighter is offered (`offered()`, `talk_targets()`, `move_problem()`), the trigger
zones (`trigger_at()`), the two endings of a peaceful place's fight (`lost()`, `calm()`), the place's facts a visit
leaves (`facts()`) and a fresh visit set up from them (`setup()`, `grudge()`).
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine.steps import query as Q

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Sequence

    from fights.engine.state import FightState

ATTACK, GREETING, TRIGGER, GRUDGE = "attack", "greeting", "trigger", "grudge"  # how a fight starts (a brawl's `how`)
HOWS = (ATTACK, GREETING, TRIGGER, GRUDGE)
END, LEAVE, FIGHT = "end", "leave", "fight"  # what a greeting's choice does
THENS = (END, LEAVE, FIGHT)
FIGHTING = ("aggressive", "defensive")  # the attitudes that keep a fight going
AGGRESSIVE = "aggressive"
FAR = 10**6  # a peace move's budget: any distance
NO_WAY = "no way there"
NOT_UP = "only a party fighter who is up can move"
BEGUN = "the fight has begun: it can't be taken back"
WAKING_DAZE = 1  # the turns a sleeper woken by a fight stays dazed


def limited(a: dict) -> bool:
    """An action limited outside a fight: `charges`, a consumable (`use_held`), only for the downed, or a mend alone.

    An unlimited heal (a heal step with none of these) is never offered on the map or in peace.
    """
    steps = [s.get("step") for _, s in Q.all_steps(a)]
    if a.get("charges") or "use_held" in steps:
        return True
    if "down" in ((a.get("requires") or {}).get("target_has") or []):
        return True
    return "mend" in steps and "heal" not in steps


def picks_up(a: dict) -> bool:
    """An action with a `pick_up` step (grab an object, grab and stash)."""
    return any(s.get("step") == "pick_up" for _, s in Q.all_steps(a))


CONTAINER_STEPS = ("unlock", "loot", "put_in")  # the steps of trying a lock, looting and putting into a container


def opens_containers(a: dict) -> bool:
    """An action that tries a container's lock, takes from it or puts into it."""
    return any(s.get("step") in CONTAINER_STEPS for _, s in Q.all_steps(a))


def peaceful(a: dict) -> bool:
    """An action peace offers: a pick-up, a container's (unlock, loot, put in), or a limited recovery action."""
    return picks_up(a) or opens_containers(a) or (a.get("category") == "recovery" and limited(a))


def offered(c: dict) -> list[dict]:
    """The actions a party fighter may play in peace, in pool order (moving and talking are not actions)."""
    return [a for a in R.all_actions(c) if peaceful(a)]


def up(c: dict) -> bool:
    """On the map and able to act: not down, not out cold, not dead, not fled."""
    return R.position(c) is not None and not R.dead(c) and R.can_act(c)


def empty_facts() -> dict:
    """A place's facts before any visit."""
    return {"dead": [], "gone": [], "hostile": [], "ground": None, "map": None, "packs": {}}


def presets(sc: dict) -> dict[str, dict]:
    """A scenario's presets with an id, by id."""
    return {f["id"]: f for f in sc.get("fighters", []) if f.get("id")}


def greeting(sc: dict, pid: str) -> dict | None:
    """Preset `pid`'s greeting ({text, choices}), or None."""
    g = presets(sc).get(pid, {}).get("greeting")
    return dict(g) if g else None


def choices(g: dict) -> list[dict]:
    """A greeting's choices; none written: one that ends the talk."""
    return [dict(c) for c in g.get("choices") or []] or [{"text": "Goodbye.", "then": END}]


def talk_targets(c: dict, chars: Sequence[dict], sc: dict, refs: dict[str, str], grid: dict) -> list[tuple[str, dict]]:
    """The presets `c` can talk to: with a greeting, up, at striking or clinch distance. [(preset id, fighter)]."""
    by_id = {R.fid(o): o for o in chars}
    out = []
    for pid, f in presets(sc).items():
        o = by_id.get(refs.get(pid, ""))
        if f.get("greeting") and o is not None and up(o) and R.band_between(c, o, grid) != "apart":
            out.append((pid, o))
    return out


def reachable(c: dict, chars: Sequence[dict], grid: dict, sides: dict | None = None) -> dict:
    """The free cells `c` can walk to in peace (any distance, no zone of control), with what each costs."""
    return R.reachable(c, chars, grid, sides, budget=FAR, zoc=False)


def move_problem(
    c: dict, cell: Sequence[int], chars: Sequence[dict], grid: dict, sides: dict | None = None
) -> str | None:
    """Why `c` can't walk to `cell` in peace (None: they can): up, a free cell, a way there."""
    if not up(c):
        return NOT_UP
    cell = tuple(cell)
    if cell == tuple(R.position(c)):
        return "already there"
    if (why := R.place_problem(c, cell, [o for o in chars if o is not c], grid)) is not None:
        return why
    return None if cell in reachable(c, chars, grid, sides) else NO_WAY


def trigger_at(sc: dict, cell: Sequence[int] | None, grid: dict | None = None) -> dict | None:
    """The scenario's trigger zone holding `cell` as {zone, text} (text may be None), or None."""
    if cell is None:
        return None
    for t in sc.get("triggers") or []:
        zone, text = (t["zone"], t.get("text")) if isinstance(t, dict) else (t, None)
        if R.cell_in_zone(tuple(cell), zone, grid):
            return {"zone": list(zone), "text": text}
    return None


def lost(chars: Iterable[dict], party: Collection[str]) -> bool:
    """A peaceful place's fight is lost: no party fighter is up (down, out cold, fled or dead)."""
    return not any(up(c) for c in chars if R.fid(c) in party)


def calm(
    chars: Iterable[dict], party: Collection[str], party_side: str, sides: dict | None, attitudes: dict | None
) -> bool:
    """A peaceful place's fight calms down: nobody up of another side has an attitude that fights.

    `attitudes` are the fight's overrides by fighter id (ai.attitude_of()'s), over each sheet's own `attitude`.
    """
    for c in chars:
        if R.fid(c) in party or not up(c) or R.fixed(c) or R.side_of(c, sides) == party_side:
            continue
        att = (attitudes or {}).get(R.fid(c)) or c.get("attitude") or AGGRESSIVE
        if att in FIGHTING:
            return False
    return True


def facts(
    state: FightState, refs: dict[str, str], fled: Iterable[str], party: Collection[str], before: dict | None = None
) -> dict:
    """The place's facts a fight state leaves: its dead, gone and hostile presets, its ground, its map, their packs.

    A preset dead is dead; one who fled is gone; one alive whose `provoked_by` holds a party fighter is hostile, and
    once hostile always hostile (`before`, the facts so far). `ground` is the ground as the state keeps it in files.
    `packs` holds what each preset still present and alive carries ({holding, pack}), so a trade is remembered.
    """
    old = before or empty_facts()
    fled = set(fled)
    dead, gone, hostile = list(old.get("dead", [])), list(old.get("gone", [])), list(old.get("hostile", []))
    for pid, fid in refs.items():
        s = state.fighters.get(fid)
        if s is None:
            continue
        if R.dead_status(s):
            dead.append(pid)
        elif fid in fled or fid not in state.present:
            gone.append(pid)
        elif set(s.get("provoked_by") or []) & set(party):
            hostile.append(pid)
    dead = list(dict.fromkeys(dead))
    gone = [p for p in dict.fromkeys(gone) if p not in dead]
    packs = {p: v for p, v in (old.get("packs") or {}).items() if p not in dead and p not in gone}
    for pid, fid in refs.items():
        s = state.fighters.get(fid)
        if s is not None and pid not in dead and pid not in gone:
            packs[pid] = {"holding": copy.deepcopy(s.get("holding")), "pack": copy.deepcopy(list(s.get("pack") or []))}
    hostile = [p for p in dict.fromkeys(hostile) if p not in dead and p not in gone]
    grid = state.defs.grid
    return {
        "dead": dead,
        "gone": gone,
        "hostile": hostile,
        "ground": R.ground_record(state.ground, grid),
        "map": grid.get("path"),
        "packs": packs,
    }


def setup(sc: dict, place_facts: dict | None) -> dict:
    """A fresh visit's scenario from the place's facts: dead and gone presets left out, hostile ones aggressive.

    The saved ground (when there is one) replaces the scenario's objects: the caller puts it on the map
    (`ground_objects()`), so the scenario's own `objects` are dropped. A preset whose pack is remembered gets it as its
    `pack` and `holding` (`R.preset_status()` starts them with those). Cells and HP are never remembered.
    """
    out = copy.deepcopy(sc)
    if not place_facts:
        return out
    away = set(place_facts.get("dead") or []) | set(place_facts.get("gone") or [])
    hostile = set(place_facts.get("hostile") or [])
    packs = place_facts.get("packs") or {}
    fighters = []
    for f in out.get("fighters", []):
        if f.get("id") in away:
            continue
        if f.get("id") in hostile:
            f["attitude"] = AGGRESSIVE
        if f.get("id") in packs:
            f["pack"] = copy.deepcopy(packs[f["id"]].get("pack") or [])
            f["holding"] = copy.deepcopy(packs[f["id"]].get("holding"))
        fighters.append(f)
    out["fighters"] = fighters
    if place_facts.get("ground") is not None:
        out["objects"] = []
    return out


def at_night(sc: dict) -> dict:
    """A peaceful place's scenario opened at night: its `absent` people left out, its `asleep` ones marked asleep.

    A preset's (or an NPC entry's) `night`: present (the default) changes nothing; absent is not placed (gone home:
    not a fate, nothing remembered); asleep is placed with `asleep` (in memory only, like `holding`), which
    `R.preset_status()` turns into a prone sleeper.
    """
    out = copy.deepcopy(sc)
    fighters = []
    for f in out.get("fighters", []):
        how = f.get("night") or S.PRESENT
        if how == S.ABSENT:
            continue
        if how == S.ASLEEP:
            f["asleep"] = True
        fighters.append(f)
    out["fighters"] = fighters
    return out


def asleep(c: dict) -> bool:
    """Fighter `c` sleeps (a preset asleep at night that nobody woke yet)."""
    return bool(R.st(c).get("asleep"))


def woken(status: dict, *, by_fight: bool) -> dict:
    """A sleeper's status once woken: by a word, up on their feet; by a fight, still prone and dazed for one turn."""
    out = copy.deepcopy(status)
    out.pop("asleep", None)
    if by_fight:
        out["conditions"]["dazed"] = WAKING_DAZE
    else:
        out["conditions"].pop("prone", None)
    return out


def ground_objects(place_facts: dict | None, grid: dict) -> list[dict] | None:
    """The saved ground as the fight state keeps objects (cells on `grid`), or None when nothing was saved."""
    if not place_facts or place_facts.get("ground") is None:
        return None
    return [R.object_cells(o, R.to_cell, None, grid) for o in copy.deepcopy(place_facts["ground"])]


def grudge(sc: dict, place_facts: dict | None) -> str | None:
    """The first hostile preset the visit's scenario still has (the visit starts in a fight), or None."""
    hostile = (place_facts or {}).get("hostile") or []
    return next((f["id"] for f in sc.get("fighters", []) if f.get("id") in hostile), None)


def preset_words(pid: str) -> str:
    """A preset as the chronicle's words say it: "the barman" for `barman`."""
    return "the " + pid.replace("_", " ")


def place_words(name: str) -> str:
    """A place as the chronicle's words say it: "the Tavern" for "The Tavern"; another name as it is."""
    return "the " + name[4:] if name.lower().startswith("the ") else name
