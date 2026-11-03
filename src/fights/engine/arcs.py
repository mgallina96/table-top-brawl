"""Arcs (arcs): a world's stories, each a campaign file whose steps happen at the world's places; free of Textual.

A world's `arcs` name a campaign (unchanged, still playable on its own), how it starts (`start`: a talk's
`start_arc`, the chronicle's beginning, a flag set, or the party entering a place) and where each of its steps happens
(`places`). The chronicle keeps each started arc's state in `arcs` ({arc id: {step, since, history, ending, result,
text, stalled}}): the step pending (at its place, since the clock `since`), the story so far, the ending once over.

This module loads the arcs of a world file (`load_arcs()`), says what is pending where (`pending_at()`,
`pending_places()`), decides what an entry brings about for the arcs (`enter_facts()`, `step_facts()`,
`started_by_flags()`, `late()`) and applies what an entry recorded (`apply_started()`, `apply_step()`,
`apply_late()`), so a replay never decides again. Flags: an arc's own are stored among the chronicle's flags as
`<arc>.<flag>` (`full_name()`); the arc reads the chronicle's flags through `view()`.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

from fights.engine import balance as B
from fights.engine import campaign as C
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import tournament as T

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from pathlib import Path

TALK, BEGIN = S.ARC_STARTS
WORLD = "world"  # the prefix of a world flag inside an arc's names
HALF_DAYS = 2  # a deadline's day is a day and a night
PARTY_MAX = S.PARTY_MAX
TOO_LATE_WORDS = "Too late: {missed}"
BEGINS_WORDS = "A new story begins: {name}."
OVER_WORDS = "{name} is over."
MISSED = "the chance is gone"  # what a late step without a briefing missed
KNOWN = "you already know about it"  # a talk's start_arc on an arc already started
FULL = "the party is full: {name} doesn't join"


# --------------------------------------------------------------------------- the world's arcs


def find_campaign(raw: str, base: str | Path | None, campaigns: str | Path | None = None) -> str | None:
    """An arc's campaign, like --campaign: a file (relative to the world's folder first), else by stem or name."""
    try:
        return R.find_scenario(raw, R.CAMPAIGNS_PATH if campaigns is None else campaigns, base)
    except SystemExit:
        return None


def load_arcs(
    raw: Iterable[Mapping], base: str | Path | None, campaigns: str | Path | None, scenarios: str | Path | None
) -> list[dict]:
    """A world file's arcs as load_world() lists them, in file order.

    {id, campaign (as written), path (the campaign file, or None), start, places, record (campaign.load_campaign()'s,
    or None when it doesn't resolve or load), name (the campaign's, else the arc's id)}.
    """
    out = []
    for a in raw:
        path = find_campaign(a["campaign"], base, campaigns)
        record = None
        if path is not None:
            try:
                record = C.load_campaign(path, scenarios)
            except SystemExit:
                record = None
        out.append(
            {
                "id": a["id"],
                "campaign": a["campaign"],
                "path": path,
                "start": copy.deepcopy(a.get("start", TALK)),
                "places": dict(a["places"]),
                "record": record,
                "name": record["name"] if record else a["id"],
            }
        )
    return out


def arcs_of(world: Mapping) -> list[dict]:
    """The world's arcs, in file order."""
    return list(world.get("arcs") or [])


def arc_of(world: Mapping, aid: str) -> dict | None:
    """The world's arc `aid`, or None."""
    return next((a for a in arcs_of(world) if a["id"] == aid), None)


def step_of(arc: Mapping | None, sid: str | None) -> dict | None:
    """Step `sid` of an arc's campaign, or None (no campaign, no such step)."""
    rec = (arc or {}).get("record")
    if rec is None or sid is None:
        return None
    return next((st for st in rec["steps"] if st["id"] == sid), None)


def ending_of(arc: Mapping | None, eid: str) -> dict | None:
    """Ending `eid` of an arc's campaign (the built-in `party_lost` and `too_late` too), or None."""
    rec = (arc or {}).get("record")
    if rec is None:
        return C.ending_of({"endings": []}, eid)
    return C.ending_of(rec, eid)


def states(state: Mapping) -> dict[str, dict]:
    """The chronicle's started arcs ({arc id: arc state}; {} for none)."""
    return state.get("arcs") or {}


def pending(st: Mapping | None) -> str | None:
    """The step an arc state has pending (None: over, stalled, or not started)."""
    if not st or st.get("ending") is not None or st.get("stalled") or st.get("held"):  # held: stalled by the DM
        return None
    return st.get("step")


def pending_at(state: Mapping, world: Mapping, pid: str) -> tuple[str, str] | None:
    """The arc step pending at place `pid` (the first arc in the world's order): (arc id, step id), or None."""
    have = states(state)
    for a in arcs_of(world):
        sid = pending(have.get(a["id"]))
        if sid is not None and a["places"].get(sid) == pid and step_of(a, sid) is not None:
            return a["id"], sid
    return None


def pending_places(state: Mapping, world: Mapping) -> dict[str, tuple[str, str]]:
    """Every place with an arc step pending: {place id: (arc id, step id)} (the first arc in order at each)."""
    out: dict[str, tuple[str, str]] = {}
    have = states(state)
    for a in arcs_of(world):
        sid = pending(have.get(a["id"]))
        pid = a["places"].get(sid) if sid is not None else None
        if pid is not None and step_of(a, sid) is not None:
            out.setdefault(pid, (a["id"], sid))
    return out


# --------------------------------------------------------------------------- flags


def full_name(aid: str, name: str) -> str:
    """A flag as an arc names it, as the chronicle stores it: plain is the arc's own, `world.x` is `x`, else as is."""
    if "." not in name:
        return f"{aid}.{name}"
    prefix, rest = name.split(".", 1)
    return rest if prefix == WORLD else name


def view(aid: str, flags: Iterable[str]) -> set[str]:
    """The chronicle's flags as arc `aid` names them: its own plain, world flags as `world.x`, other arcs' as is."""
    out = set()
    own = f"{aid}."
    for f in flags:
        if f.startswith(own):
            out.add(f[len(own) :])
        elif "." not in f:
            out.add(f"{WORLD}.{f}")
        else:
            out.add(f)
    return out


# --------------------------------------------------------------------------- starting


def started(state: Mapping, aid: str) -> bool:
    """Arc `aid` has started (it is in the chronicle's `arcs`, over or not)."""
    return aid in states(state)


def begun(world: Mapping) -> list[str]:
    """The arcs a chronicle starts with (`start`: "begin")."""
    return [a["id"] for a in arcs_of(world) if a["start"] == BEGIN]


def enter_hooks(state: Mapping, world: Mapping, pid: str) -> list[str]:
    """The arcs not started yet whose hook is entering place `pid`."""
    return [
        a["id"]
        for a in arcs_of(world)
        if isinstance(a["start"], dict) and a["start"].get("enter") == pid and not started(state, a["id"])
    ]


def started_by_flags(state: Mapping, world: Mapping) -> list[str]:
    """The arcs not started yet whose hook is a flag the chronicle has set."""
    have = set(state.get("flags") or [])
    return [
        a["id"]
        for a in arcs_of(world)
        if isinstance(a["start"], dict) and a["start"].get("flag") in have and not started(state, a["id"])
    ]


def start_record(world: Mapping, aid: str) -> dict:
    """What an entry records of arc `aid` starting: {arc, name, step (the campaign's start)}."""
    arc = arc_of(world, aid) or {}
    rec = arc.get("record")
    return {"arc": aid, "name": arc.get("name", aid), "step": rec["start"] if rec else None}


def apply_started(s: dict, world: Mapping, records: Iterable[Mapping]) -> None:
    """Arcs started (in place, on a state being made): each start step pending since now, or its ending at once.

    An arc started already is left alone; one whose start step the campaign doesn't have is stalled.
    """
    for r in records:
        aid = r["arc"]
        if started(s, aid):
            continue
        arc = arc_of(world, aid)
        sid = r["step"] if "step" in r else start_record(world, aid)["step"]  # a talk's start_arc names no step
        st = {"step": sid, "since": s["clock"], "history": [], "ending": None, "stalled": False}
        s.setdefault("arcs", {})[aid] = st
        if sid is not None and ending_of(arc, sid) is not None and step_of(arc, sid) is None:
            _end(st, ending_of(arc, sid))
        elif step_of(arc, sid) is None:
            st["stalled"] = True


# --------------------------------------------------------------------------- entering a place


def enter_facts(state: Mapping, world: Mapping, pid: str) -> dict:
    """What an `enter` into place `pid` records for the arcs: the arcs its hooks start, the arc step it plays.

    {started: [start_record()], arc, step} (keys left out when there are none): the hooks run first, so a hook at the
    first step's place plays that step at once.
    """
    hooks = enter_hooks(state, world, pid)
    out: dict = {}
    after = state
    if hooks:
        out["started"] = [start_record(world, a) for a in hooks]
        after = copy.deepcopy(dict(state))
        apply_started(after, world, out["started"])
    found = pending_at(after, world, pid)
    if found is not None:
        out["arc"], out["step"] = found
    return out


def would_play(state: Mapping, world: Mapping, pid: str) -> tuple[str, str] | None:
    """The arc step an `enter` into place `pid` would play now (its hooks run), or None."""
    facts = enter_facts(state, world, pid)
    return (facts["arc"], facts["step"]) if "arc" in facts else None


# --------------------------------------------------------------------------- a step's end


def step_facts(
    state: Mapping, world: Mapping, cur: Mapping, outcome: Mapping, *, fates: Mapping[str, str], living: int
) -> dict:
    """What a `place_result` of the arc step in progress (`cur`) records: the result, the flags, the joins, the go.

    `living`: the party's living fighters once the step's dead are out. {arc, step, result, text, sets (full names
    newly set), joined (fighter records), skipped (names past six), go, ending ({id, result, text} when it ended),
    name (the arc's)}.
    """
    aid, sid = cur["arc"], cur["step"]
    arc = arc_of(world, aid)
    st = step_of(arc, sid)
    if st is None:
        return {"arc": aid, "step": sid}
    result = C.step_result(dict(outcome), st["side"])
    text = st.get("win_text" if result == C.WIN else "lose_text") or outcome.get("text") or ""
    flags = list(state.get("flags") or [])
    sets = []
    for rule in st["sets"]:
        name = full_name(aid, rule["flag"])
        if name not in flags and name not in sets and C.rule_holds(rule["when"], result, dict(fates)):
            sets.append(name)
    seen = view(aid, [*flags, *sets])
    joined, skipped = [], []
    names = [f["name"] for f in state["fighters"]]
    for j in st["joins"]:
        if not C.join_holds(j["when"], result, seen):
            continue
        if living + len(joined) >= PARTY_MAX:
            skipped.append(j["name"])
            continue
        name = B.numbered([*names, j["name"]])[-1]
        rec = {"name": name, "sheet": j.get("sheet"), "creature": j.get("creature")}
        rec["id"] = T.fighter_id(rec)
        names.append(name)
        joined.append(rec)
    go = C.next_go(st["next"], result, seen) or S.PARTY_LOST
    out = {"arc": aid, "step": sid, "result": result, "text": text, "sets": sets, "go": go, "name": arc["name"]}
    if joined:
        out["joined"] = joined
    if skipped:
        out["skipped"] = skipped
    if (end := ending_of(arc, go)) is not None and step_of(arc, go) is None:
        out["ending"] = end
    return out


def apply_step(s: dict, entry: Mapping, place: str | None) -> None:
    """A place_result's arc facts applied (in place): the history, the flags, who joined, the way on."""
    aid = entry["arc"]
    st = states(s).get(aid)
    if st is None or "go" not in entry:
        return
    for name in entry.get("sets") or []:
        if name not in s.setdefault("flags", []):
            s["flags"].append(name)
    for rec in entry.get("joined") or []:
        if rec["id"] not in s["party"]:
            s["fighters"].append(copy.deepcopy(rec))
            s["party"].append(rec["id"])
    row = {"step": entry["step"], "place": place, "result": entry["result"], "text": entry.get("text", "")}
    row["clock"] = s["clock"]
    if entry.get("skipped"):
        row["note"] = "; ".join(FULL.format(name=n) for n in entry["skipped"])
    st["history"].append(row)
    _go(st, s["clock"], entry["go"], entry.get("ending"))


def _go(st: dict, clock: int, go: str, ending: Mapping | None) -> None:
    """An arc state on to `go`: the ending recorded (over), else the step pending since `clock`."""
    if ending is not None:
        _end(st, ending)
        return
    st.update(step=go, since=clock, stalled=False)


def _end(st: dict, ending: Mapping) -> None:
    """An arc state over at `ending` ({id, result, text})."""
    st.update(step=None, since=None, ending=ending["id"], result=ending.get("result"), text=ending.get("text"))


end_arc = _end  # the DM's dm_arc to an ending (engine/dm.py)


# --------------------------------------------------------------------------- deadlines


def due(arc: Mapping | None, st: Mapping) -> int | None:
    """The clock at which the arc's pending step is late (its `since` + 2 × `deadline`), or None (no deadline)."""
    sid = pending(st)
    step = step_of(arc, sid)
    if step is None or not step.get("deadline") or st.get("since") is None:
        return None
    return int(st["since"]) + HALF_DAYS * int(step["deadline"])


def late(state: Mapping, world: Mapping) -> list[dict]:
    """The arc steps late at the state's clock (none in progress): what each does, as an entry's `late` records them.

    {arc, step, go (the first `late` option whose flags hold, else `too_late`), name, missed (the step's briefing),
    place, ending ({id, result, text} when it ends the arc)}.
    """
    out = []
    cur = state.get("current") or {}
    have = states(state)
    for a in arcs_of(world):
        st = have.get(a["id"])
        when = due(a, st) if st else None
        if when is None or state["clock"] < when or cur.get("arc") == a["id"]:
            continue
        sid = st["step"]
        step = step_of(a, sid)
        go = C.next_go(step["next"], S.LATE, view(a["id"], state.get("flags") or [])) or S.TOO_LATE
        rec = {
            "arc": a["id"],
            "step": sid,
            "go": go,
            "name": a["name"],
            "missed": step.get("briefing") or MISSED,
            "place": a["places"].get(sid),
        }
        if (end := ending_of(a, go)) is not None and step_of(a, go) is None:
            rec["ending"] = end
        out.append(rec)
    return out


def apply_late(s: dict, records: Iterable[Mapping]) -> None:
    """An entry's `late` applied (in place): each step missed in the arc's history, then its way on."""
    for r in records:
        st = states(s).get(r["arc"])
        if st is None:
            continue
        text = TOO_LATE_WORDS.format(missed=r.get("missed") or MISSED)
        st["history"].append({"step": r["step"], "place": r.get("place"), "result": S.LATE, "text": text})
        st["history"][-1]["clock"] = s["clock"]
        _go(st, s["clock"], r["go"], r.get("ending"))


# --------------------------------------------------------------------------- the load check


def reconcile(state: Mapping, world: Mapping) -> tuple[dict | None, list[str]]:
    """The load check of the arcs: (the arcs' new state, or None when nothing changes; the warnings).

    An arc the world no longer has: dropped. A pending step whose campaign doesn't load, which the campaign no longer
    has, or whose place is gone: stalled. A stalled arc found whole again: no longer stalled, its `since` this clock.
    An arc that begins with the chronicle and hasn't started (added since): started now.
    """
    have = copy.deepcopy(states(state))
    notes: list[str] = []
    for aid in [a for a in have if arc_of(world, a) is None]:
        del have[aid]
        notes.append(f"arcs: {aid} is gone: its story is dropped")
    for a in arcs_of(world):
        st = have.get(a["id"])
        if st is None or st.get("ending") is not None:
            continue
        why = _broken(a, st.get("step"), world)
        if why and not st.get("stalled"):
            st["stalled"] = True
            notes.append(f"arcs: {a['id']}: {why}: stalled")
        elif not why and st.get("stalled"):
            st.update(stalled=False, since=state["clock"])
            notes.append(f"arcs: {a['id']}: whole again: step {st['step']!r} is pending")
    fresh = [a for a in begun(world) if a not in have]
    if fresh:
        s = {"clock": state["clock"], "arcs": have}
        apply_started(s, world, [start_record(world, a) for a in fresh])
        notes += [f"arcs: {a} begins" for a in fresh]
    return (have if have != states(state) else None), notes


def _broken(arc: Mapping, sid: str | None, world: Mapping) -> str | None:
    """Why an arc's pending step can't happen (None: it can)."""
    if arc.get("record") is None:
        return "its campaign is gone"
    if step_of(arc, sid) is None:
        return f"step {sid!r} no longer exists"
    pid = arc["places"].get(sid)
    if pid is None or pid not in world["places"]:
        return f"step {sid!r} has no place"
    return None


# --------------------------------------------------------------------------- words


def told(row: Mapping) -> list[str]:
    """What the chronicle tells of an entry's arcs: a story beginning, a step's result, too late, an arc over."""
    out = []
    starts = [*(row.get("started") or []), *(e for e in row.get("effects") or [] if e.get("effect") == "start_arc")]
    out += [BEGINS_WORDS.format(name=r.get("name") or r["arc"]) for r in starts]
    if row.get("arc") and row.get("go"):
        if row.get("text"):
            out.append(row["text"])
        if row.get("ending"):
            out.append(_over(row.get("name") or row["arc"], row["ending"]))
    for r in row.get("late") or []:
        out.append(TOO_LATE_WORDS.format(missed=r.get("missed") or MISSED))
        if r.get("ending"):
            out.append(_over(r.get("name") or r["arc"], r["ending"]))
    return out


def _over(name: str, ending: Mapping) -> str:
    """An arc's end in words: its name, then its ending's text."""
    words = OVER_WORDS.format(name=name)
    return f"{words} {ending['text']}" if ending.get("text") else words
