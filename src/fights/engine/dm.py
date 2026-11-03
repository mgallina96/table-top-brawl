"""The DM's tools on a chronicle (dm-tools): DM commands as chronicle entries, the DM's presence, danger ratings.

Engine only (no Textual). A DM command is an ordinary chronicle entry with `by: "dm"`: world.py's `why_not()`,
`apply()` and `told()` dispatch every `dm_*` op here, and the Chronicle plans the ones that need sheets or dice
(`plan()`: the statuses after a gift, the encounter a spawn meets), so the entry carries its facts and a replay only
copies them.

- The commands (`OPS`): `dm_flag`, `dm_give`, `dm_take`, `dm_hp`, `dm_wounds`, `dm_put`, `dm_npc`, `dm_reveal`,
  `dm_hide`, `dm_spawn`, `dm_result`, `dm_forget`, `dm_say`, `dm_arc`, and the roaming groups' `dm_roam_spawn`,
  `dm_roam_move`, `dm_roam_remove`. Any of them may carry `note` (the DM's own text) and `hidden` (never told, never in
  the player's log). The party commands (`PARTY_OPS`) wait for the end of a fight in progress.
- Undo by author: `undo_refusal()` says why the last entry can't be taken back by the player or by the DM.
- The DM's presence: a heartbeat file (`chronicle.dm`) that the DM app rewrites (`beat()`), a player's screen reads
  (`present()`) and the DM app removes on exit (`leave()`).
- Danger: `danger_jobs()` lists what the DM view's danger overlay rates (each entry into a place, each painted area,
  the map's default table), nearest the cursor first; `rate()` rates one for the party as it is now.
"""

from __future__ import annotations

import contextlib
import copy
import os
import time
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import arcs as AR
from fights.engine import npcs as NP
from fights.engine import peace as PC
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine import rest as RS
from fights.engine import roam as RM
from fights.engine import schema as S
from fights.engine import trade as TR
from fights.engine import world as W

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from fights.engine import dice as D

DM_FLAG, DM_GIVE, DM_TAKE, DM_HP, DM_WOUNDS = "dm_flag", "dm_give", "dm_take", "dm_hp", "dm_wounds"
DM_PUT, DM_NPC, DM_REVEAL, DM_HIDE, DM_SPAWN = "dm_put", "dm_npc", "dm_reveal", "dm_hide", "dm_spawn"
DM_RESULT, DM_FORGET, DM_SAY, DM_ARC = "dm_result", "dm_forget", "dm_say", "dm_arc"
DM_ROAM_SPAWN, DM_ROAM_MOVE, DM_ROAM_REMOVE = "dm_roam_spawn", "dm_roam_move", "dm_roam_remove"
OPS = (
    DM_FLAG,
    DM_GIVE,
    DM_TAKE,
    DM_HP,
    DM_WOUNDS,
    DM_PUT,
    DM_NPC,
    DM_REVEAL,
    DM_HIDE,
    DM_SPAWN,
    DM_RESULT,
    DM_FORGET,
    DM_SAY,
    DM_ARC,
    DM_ROAM_SPAWN,
    DM_ROAM_MOVE,
    DM_ROAM_REMOVE,
)
PARTY_OPS = (DM_HP, DM_WOUNDS, DM_GIVE, DM_TAKE, DM_PUT, DM_SPAWN)  # refused while the party is in a fight
NPC_FIELDS = ("attitude", "fate", "home")
FATES = (NP.DEAD, NP.GONE, NP.HOSTILE)  # what the DM can make of an NPC (joining is the party's business)
IN_FIGHT = "the party is in a fight"
DM_DID = "the DM did that"  # the player's undo of a DM entry
PLAYERS = "the last entry is the player's"  # the DM's undo of a player's entry
SPAWN_BEGUN = "the fight has begun: it can't be taken back"
DM_ONLY = "only the DM can do that"
AT_TABLE = "the DM is at the table"  # a player's `D` while the DM app is open
HEARTBEAT_FILE = "chronicle.dm"  # in a chronicle's folder while a DM app is open on it
BEAT = 10.0  # seconds between two heartbeats
STALE = 60.0  # seconds after which a heartbeat is a DM gone (a closed terminal, a crash)
HELD = "held"  # an arc state's key: stalled by the DM (the load check never resumes it)
SPAWN_KEY = "spawn"  # a dm_spawn entry's encounter (not `encounter`: that one owes a rest)

# the narrator's words for the DM's commands (no digits, never the word for a fight's turn)
WORDS = {
    "flag_set": "Something in the world shifts.",
    "flag_clear": "Something in the world shifts back.",
    "give": "A stranger presses {object} into {fighter}'s hand.",
    "take": "{fighter} finds {object} gone.",
    "hp_up": "{fighter} feels stronger.",
    "hp_down": "{fighter} is hurt.",
    "wounds_up": "{fighter} is wounded.",
    "wounds_down": "{fighter}'s wounds close.",
    "put": "Time seems to fold: the party stands somewhere else.",
    "npc": "Word comes about {npc}.",
    "reveal": "The party learns the lie of the land.",
    "hide": "The way grows hazy in the party's memory.",
    "spawn": "Trouble comes out of nowhere.",
    "result": "The tale of {place} is told differently now.",
    "forget": "{place} forgets the party.",
    "arc_go": "{arc} moves on.",
    "arc_stall": "{arc} waits.",
    "arc_resume": "{arc} goes on.",
    "roam_spawn": "{group} appear.",
    "roam_move": "{group} are on the move.",
    "roam_remove": "{group} are gone.",
}


# ---------------------------------------------------------------------------- checks


def why_not(state: dict, world: dict, command: dict) -> str | None:
    """Why the DM command `command` can't be applied to `state` in `world` (None: it can).

    What needs sheets (a take of something not carried) is refused while it is planned (plan(): world.Refused).
    """
    op = command.get("op")
    if op in PARTY_OPS and state["current"] is not None:
        return IN_FIGHT
    if op in (DM_PUT, DM_SPAWN) and state["over"]:
        return W.OVER_TEXT
    check = {
        DM_FLAG: _flag_problem,
        DM_GIVE: _give_problem,
        DM_TAKE: _give_problem,
        DM_HP: _delta_problem,
        DM_WOUNDS: _delta_problem,
        DM_PUT: _put_problem,
        DM_NPC: _npc_problem,
        DM_REVEAL: _cells_problem,
        DM_HIDE: _cells_problem,
        DM_SPAWN: _spawn_problem,
        DM_RESULT: _result_problem,
        DM_FORGET: _forget_problem,
        DM_SAY: _say_problem,
        DM_ARC: _arc_problem,
        DM_ROAM_SPAWN: _roam_spawn_problem,
        DM_ROAM_MOVE: _roam_move_problem,
        DM_ROAM_REMOVE: _roam_remove_problem,
    }.get(op)
    return check(state, world, command) if check is not None else f"unknown command {op!r}"


def _name(state: Mapping, fid: str) -> str:
    """A chronicle fighter's name (its id when unknown)."""
    return next((f["name"] for f in state["fighters"] if f["id"] == fid), fid)


def _fighter_problem(state: dict, fid: object) -> str | None:
    """Why `fid` isn't a living party fighter (None: they are)."""
    if fid not in state["party"]:
        return f"no party fighter {fid!r}"
    if fid in state["dead"]:
        return f"{_name(state, fid)} is dead"
    return None


def _count(command: Mapping, key: str = "count") -> object:
    """A command's whole number (default 1 for a count)."""
    return command.get(key, 1 if key == "count" else None)


def _flag_problem(state: dict, _world: dict, command: dict) -> str | None:
    """dm_flag: a flag name; set when it isn't, cleared when it is."""
    flag = command.get("flag")
    if not isinstance(flag, str) or not S.FLAG.fullmatch(flag):
        return f"{flag!r} is no flag name: snake_case, or <arc>.<flag>"
    have = flag in (state.get("flags") or [])
    if command.get("set", True) and have:
        return f"{flag} is set already"
    if not command.get("set", True) and not have:
        return f"{flag} isn't set"
    return None


def template(item: object) -> dict | None:
    """The common object a DM's gift names (any case; "money": the setting's money), a copy, or None."""
    if not isinstance(item, str):
        return None
    found = NP.template(item)
    if found is None and item.lower() == R.MONEY:
        found = next((copy.deepcopy(o) for o in R.common_objects() if R.is_money(o)), None)
    return found


def _give_problem(state: dict, _world: dict, command: dict) -> str | None:
    """dm_give / dm_take: a living party fighter, an object of the library, a count of one or more."""
    if why := _fighter_problem(state, command.get("fighter")):
        return why
    if template(command.get("item")) is None:
        return f"no object {command.get('item')!r}"
    n = _count(command)
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        return "the count must be a whole number, 1 or more"
    return None


def _delta_problem(state: dict, _world: dict, command: dict) -> str | None:
    """dm_hp / dm_wounds: a living party fighter and a change that isn't 0."""
    if why := _fighter_problem(state, command.get("fighter")):
        return why
    d = command.get("delta")
    if not isinstance(d, int) or isinstance(d, bool) or d == 0:
        return "the change must be a whole number other than 0"
    return None


def _cell(raw: object) -> tuple[int, int] | None:
    """A command's cell [x, y], or None."""
    if isinstance(raw, list | tuple) and len(raw) == S.XY and all(isinstance(v, int) for v in raw):
        return int(raw[0]), int(raw[1])
    return None


def _put_problem(_state: dict, world: dict, command: dict) -> str | None:
    """dm_put: a map of the world and a cell of it to stand on."""
    mid = command.get("map")
    if mid not in world["maps"]:
        return f"no map {mid!r}"
    cell = _cell(command.get("cell"))
    if cell is None:
        return "a cell is x,y"
    if not W.standable(W.grid_of(world, mid), cell):
        return f"{cell[0]},{cell[1]} on {mid} is not a cell to stand on"
    return None


def _npc_problem(_state: dict, world: dict, command: dict) -> str | None:
    """dm_npc: an NPC of the world and at least one of attitude, fate and home, each one it can take (None clears)."""
    npc = NP.by_id(world).get(command.get("npc"))
    if npc is None:
        return f"no NPC {command.get('npc')!r}"
    if not any(k in command for k in NPC_FIELDS):
        return "say what changes: attitude, fate or home"
    att, fate, home = command.get("attitude"), command.get("fate"), command.get("home")
    if att is not None and att not in S.ATTITUDES:
        return f"an attitude is one of {', '.join(S.ATTITUDES)}"
    if fate is not None and fate not in FATES:
        return f"a fate is one of {', '.join(FATES)} (or none: at home)"
    if home is not None:
        return _home_problem(world, home)
    return None


def _home_problem(world: dict, home: object) -> str | None:
    """dm_npc's home: {place, preset} or {place, at, side}, the place one of the world's."""
    if not isinstance(home, dict) or home.get("place") not in world["places"]:
        return f"no place {(home or {}).get('place') if isinstance(home, dict) else home!r}"
    if not home.get("preset") and not (_cell(home.get("at")) and home.get("side")):
        return "a home is a place and a preset of its scenario (or a cell and a side)"
    return None


def _cells_problem(_state: dict, world: dict, command: dict) -> str | None:
    """dm_reveal / dm_hide: an entry of the world, or a map and a zone x1,y1,x2,y2 on it."""
    if command.get("entry") is not None:
        return None if command["entry"] in world["entries"] else f"no entry {command['entry']!r}"
    mid = command.get("map")
    if mid not in world["maps"]:
        return f"no map {mid!r}"
    zone = command.get("zone")
    if not (isinstance(zone, list | tuple) and len(zone) == 2 * S.XY and all(isinstance(v, int) for v in zone)):
        return "a zone is x1,y1,x2,y2"
    return None


def _spawn_problem(_state: dict, _world: dict, command: dict) -> str | None:
    """dm_spawn: a scenario named (found and placed by plan())."""
    return None if isinstance(command.get("scenario"), str) and command["scenario"] else "a spawn needs a scenario"


def _result_problem(state: dict, _world: dict, command: dict) -> str | None:
    """dm_result: a row of the history and a result it doesn't have."""
    k, result = command.get("history"), command.get("result")
    if not isinstance(k, int) or isinstance(k, bool) or not 0 <= k < len(state["history"]):
        return f"no history row {k!r}"
    if result not in S.RESULTS:
        return "a result is win or lose"
    if state["history"][k]["result"] == result:
        return f"{state['history'][k]['name']} is a {result} already"
    return None


def _forget_problem(state: dict, world: dict, command: dict) -> str | None:
    """dm_forget: a place of the world that remembers something, not the one in progress."""
    pid = command.get("place")
    if pid not in world["places"]:
        return f"no place {pid!r}"
    if (state["current"] or {}).get("place") == pid:
        return f"the party is in {world['places'][pid]['name']}"
    if pid not in (state.get("places") or {}):
        return f"{world['places'][pid]['name']} remembers nothing"
    return None


def _say_problem(_state: dict, _world: dict, command: dict) -> str | None:
    """dm_say: some text."""
    return None if isinstance(command.get("text"), str) and command["text"].strip() else "say something"


def _arc_problem(state: dict, world: dict, command: dict) -> str | None:  # noqa: PLR0911  one refusal per check
    """dm_arc: an arc of the world, and a step or ending of its campaign to go to, or a stall (true) / resume."""
    aid = command.get("arc")
    arc = AR.arc_of(world, aid) if isinstance(aid, str) else None
    if arc is None:
        return f"no arc {aid!r}"
    if (state["current"] or {}).get("arc") == aid:
        return f"the party is in a step of {arc['name']}"
    if "go" in command:
        go = command["go"]
        if AR.step_of(arc, go) is None and AR.ending_of(arc, go) is None:
            return f"{arc['name']} has no step or ending {go!r}"
        return None
    if "stall" not in command:
        return "say where the arc goes, or stall it"
    st = AR.states(state).get(aid)
    if st is None or st.get("ending") is not None:
        return f"{arc['name']} isn't under way"
    if bool(command["stall"]) == bool(st.get(HELD)):
        return f"{arc['name']} is {'stalled' if st.get(HELD) else 'going'} already"
    return None


def _token_at(state: Mapping, tid: object) -> tuple[str, dict] | None:
    """The map and the token of token `tid`, wherever it is."""
    for mid, tokens in (state.get("groups") or {}).items():
        if tid in tokens:
            return mid, tokens[tid]
    return None


def _token_cell_problem(state: dict, world: dict, mid: str, group: dict, cell: object, tid: str | None) -> str | None:  # noqa: PLR0917  one check's inputs
    """A cell a token can stand on: on its map, standable, in its group's home, nobody else's."""
    c = _cell(cell)
    if c is None:
        return "a cell is x,y"
    grid = W.grid_of(world, mid)
    if not W.standable(grid, c) or not RM.in_home(c, group["home"]):
        return f"{c[0]},{c[1]} is not in the home of {group['name']}"
    out = W.tokens_of(state, mid)  # a beaten token is off the map: its cell is free
    taken = {RM.cell_of(t["cell"]) for k, t in out.items() if k != tid and t.get("state") != RM.BEATEN}
    if c in taken:
        return f"{c[0]},{c[1]} is taken"
    return None


def _roam_spawn_problem(state: dict, world: dict, command: dict) -> str | None:
    """dm_roam_spawn: a group of the map, one of its tokens away (beaten or never made), a free cell of its home."""
    mid = command.get("map")
    if mid not in world["maps"]:
        return f"no map {mid!r}"
    group = next((g for g in W.groups_of(world, mid) if g["id"] == command.get("group")), None)
    if group is None:
        return f"no group {command.get('group')!r} on {mid}"
    if spare_token(state, mid, group) is None:
        return f"every one of {group['name']} is out already"
    return _token_cell_problem(state, world, mid, group, command.get("cell"), None)


def _roam_move_problem(state: dict, world: dict, command: dict) -> str | None:
    """dm_roam_move: a token that is out, a free cell of its home."""
    found = _token_at(state, command.get("token"))
    if found is None:
        return f"no token {command.get('token')!r}"
    mid, token = found
    group = W.group_of(world, mid, token)
    if group is None:
        return f"the group of {command['token']} is gone"
    if token.get("state") == RM.BEATEN:
        return f"{command['token']} is beaten: bring it back instead"
    return _token_cell_problem(state, world, mid, group, command.get("cell"), command["token"])


def _roam_remove_problem(state: dict, world: dict, command: dict) -> str | None:  # noqa: ARG001  the checks' interface
    """dm_roam_remove: a token that is out."""
    found = _token_at(state, command.get("token"))
    if found is None:
        return f"no token {command.get('token')!r}"
    if found[1].get("state") == RM.BEATEN:
        return f"{command['token']} is gone already"
    return None


def spare_token(state: Mapping, mid: str, group: Mapping) -> str | None:
    """The first token of `group` on map `mid` that isn't out (beaten, or never made), or None."""
    tokens = W.tokens_of(state, mid)
    return next((t for t in RM.token_ids(group) if t not in tokens or tokens[t].get("state") == RM.BEATEN), None)


# ---------------------------------------------------------------------------- planning (sheets and dice)


def plan(chron: W.Chronicle, command: dict, dice: D.Dice) -> dict:  # noqa: PLR0911  one plan per kind of command
    """The facts a DM command brings about, for its entry: the statuses it leaves, the encounter it starts, the names
    the words need. world.Refused with the reason for what the state can't tell (a take of something not carried).
    """  # noqa: D205  the summary is one sentence over two lines
    op = command["op"]
    st = chron.state
    if op in (DM_GIVE, DM_TAKE, DM_HP, DM_WOUNDS):
        return _plan_party(chron, command)
    if op == DM_SPAWN:
        return _plan_spawn(chron, command, dice)
    if op in (DM_REVEAL, DM_HIDE):
        return _plan_cells(chron.world, command)
    if op == DM_RESULT:
        return _plan_result(chron.world, st, command)
    if op == DM_NPC:
        return {"whom": NP.by_id(chron.world)[command["npc"]]["name"]}
    if op == DM_FORGET:
        return {"name": chron.world["places"][command["place"]]["name"]}
    if op == DM_ARC:
        return _plan_arc(chron.world, command)
    if op in (DM_ROAM_SPAWN, DM_ROAM_MOVE, DM_ROAM_REMOVE):
        return _plan_roam(chron, command)
    return {}


def _plan_party(chron: W.Chronicle, command: dict) -> dict:
    """dm_give, dm_take, dm_hp, dm_wounds: the fighter's status after it, their name, what moved."""
    op, fid = command["op"], command["fighter"]
    status = copy.deepcopy(chron.fresh(fid))
    who = chron.name_of(fid)
    facts: dict = {"who": who}
    if op in (DM_GIVE, DM_TAKE):
        tpl = template(command["item"]) or {}
        n, money = _count(command), R.is_money(tpl)
        facts |= {"object": tpl["name"], "count": n, **({"money": True} if money else {})}
        if op == DM_GIVE:
            for rec in NP.money(n) if money else NP.records(tpl["name"], n):
                TR.give_to(status, rec)
        else:
            have = R.money_carried(status) if money else NP.count_carried(status, tpl["name"])
            if have < n:
                msg = f"{who} doesn't carry {TR.thing_words(tpl['name'], n, money=money)}"
                raise W.Refused(msg)
            if money:
                TR.pay(status, {}, n)
            else:
                TR.take_named(status, tpl["name"], n)
    elif op == DM_HP:
        top = status.get("max_hp", status.get("hp", 1))
        status["hp"] = max(1, min(top, status.get("hp", top) + command["delta"]))
    else:
        k = max(0, status.get("knockdowns", 0) + command["delta"])
        status["knockdowns"] = k
        conditions = status.setdefault("conditions", {})
        if k:
            conditions[RS.KEPT_WOUND] = None
        else:
            conditions.pop(RS.KEPT_WOUND, None)
    return facts | {"statuses": {fid: status}}


def find_spawn(world: dict, state: Mapping, raw: str) -> str | None:
    """The scenario a dm_spawn names: by name or path, the party's map's folder first, else the scenarios folder."""
    mid = state["at"]["map"]
    if mid in world["maps"] and (found := W.find_encounter(raw, W.grid_of(world, mid))):
        return found
    return RS.find_scenario(raw, R.SCENARIOS_PATH)


def _plan_spawn(chron: W.Chronicle, command: dict, dice: D.Dice) -> dict:
    """dm_spawn: the encounter met where the party stands (as roll_encounter() gives one), the party in its zone.

    A scenario with no `party_zone` places the party in its party side's first slot zone instead.
    """
    path = find_spawn(chron.world, chron.state, command["scenario"])
    if path is None:
        msg = f"no scenario {command['scenario']!r}"
        raise W.Refused(msg)
    try:
        sc = R.load_scenario(path)
        grid = R.load_map(sc["map_path"])
    except (SystemExit, OSError, ValueError) as e:
        msg = f"{command['scenario']}: {e}"
        raise W.Refused(msg) from None
    side = PO.party_side(sc)
    if not sc.get("party_zone"):
        zone = next((s["zone"] for s in sc["slots"] if s.get("side") == side and s.get("zone")), None)
        sc = sc | ({"party_zone": zone} if zone else {})
    people = chron.living()
    cells = RS.place_party(RS.camp_cells(sc, grid), [{"_id": f, "name": chron.name_of(f)} for f in people], dice)
    if len(cells) < len(people):
        msg = f"{sc['name']} has no room for the party (a party zone)"
        raise W.Refused(msg)
    when = RS.time_of(chron.state["clock"])
    enc = {
        "scenario": path,
        "scenario_name": sc["name"],
        "area": None,
        "when": when,
        "side": side,
        "cells": {f: list(c) for f, c in zip(people, cells, strict=False)},
    }
    return {SPAWN_KEY: enc, "name": sc["name"]}


def _plan_cells(world: dict, command: dict) -> dict:
    """dm_reveal / dm_hide: the cells (an entry's zone, or the zone given) and their map."""
    if command.get("entry") is not None:
        mid, e = world["entries"][command["entry"]]
        return {"map": mid, "cells": [list(c) for c in W.zone_cells(e["zone"])], "name": e["name"]}
    return {"cells": [list(c) for c in W.zone_cells(command["zone"])]}


def _plan_result(world: dict, state: dict, command: dict) -> dict:
    """dm_result: the row's name, and the place's text for the new result (its own when the place has none)."""
    h = state["history"][command["history"]]
    place = world["places"].get(h.get("place")) or {}
    text = place.get("win_text" if command["result"] == W.WIN else "lose_text")
    return {"name": h["name"], **({"text": text} if text and not h.get("arc") else {})}


def _plan_arc(world: dict, command: dict) -> dict:
    """dm_arc: the arc's name, and the ending a `go` reaches ({id, result, text}) when it is one."""
    arc = AR.arc_of(world, command["arc"]) or {}
    out: dict = {"name": arc.get("name", command["arc"])}
    go = command.get("go")
    if go is not None and AR.step_of(arc, go) is None and (end := AR.ending_of(arc, go)) is not None:
        out["to_ending"] = {"id": end["id"], "result": end.get("result"), "text": end.get("text")}
    return out


def _plan_roam(chron: W.Chronicle, command: dict) -> dict:
    """The roaming commands: the token and its map, and the group's name for the words."""
    if command["op"] == DM_ROAM_SPAWN:
        mid = command["map"]
        group = next(g for g in W.groups_of(chron.world, mid) if g["id"] == command["group"])
        return {"token": spare_token(chron.state, mid, group), "name": group["name"]}
    mid, token = _token_at(chron.state, command["token"]) or ("", {})
    group = W.group_of(chron.world, mid, token) or {}
    return {"map": mid, "name": group.get("name", command["token"])}


# ---------------------------------------------------------------------------- applying


def apply(s: dict, world: dict, entry: dict) -> None:  # noqa: PLR0912  one branch per kind of command
    """A DM entry applied to `s` (in place, a state being made by world.apply()): only what the entry says."""
    op = entry["op"]
    if op == DM_FLAG:
        flags = s.setdefault("flags", [])
        if entry.get("set", True) and entry["flag"] not in flags:
            flags.append(entry["flag"])
        elif not entry.get("set", True) and entry["flag"] in flags:
            flags.remove(entry["flag"])
    elif op in (DM_GIVE, DM_TAKE, DM_HP, DM_WOUNDS):
        s["status"].update(copy.deepcopy(entry.get("statuses") or {}))
    elif op == DM_PUT:
        _apply_put(s, world, entry)
    elif op == DM_NPC:
        rec = s.setdefault("npcs", {}).setdefault(entry["npc"], {})
        for key in NPC_FIELDS:
            if key in entry:
                if entry[key] is None:
                    rec.pop(key, None)
                else:
                    rec[key] = copy.deepcopy(entry[key])
    elif op in (DM_REVEAL, DM_HIDE):
        _apply_cells(s, entry)
    elif op == DM_SPAWN:
        m = world["maps"].get(s["at"]["map"])
        long_turn = m is not None and not RS.short_turn(m["turn"])  # a long-turn map has no night of its own
        W.begin_encounter(s, entry[SPAWN_KEY], "turn" if long_turn else None)
        s["pending"] = None  # the DM's encounter owes no rest
        s["current"]["spawned"] = True
    elif op == DM_RESULT:
        _apply_result(s, world, entry)
    elif op == DM_FORGET:
        (s.get("places") or {}).pop(entry["place"], None)
    elif op == DM_ARC:
        _apply_arc(s, world, entry)
    elif op in (DM_ROAM_SPAWN, DM_ROAM_MOVE, DM_ROAM_REMOVE):
        _apply_roam(s, entry)


def _apply_put(s: dict, world: dict, entry: dict) -> None:
    """dm_put: the party on the cell, the map's tokens made on a first arrival, the cells around it seen."""
    mid, cell = entry["map"], W.cell_of(entry["cell"])
    s["at"] = {"map": mid, "cell": list(cell)}
    if mid not in world["maps"]:
        return
    W.arrive(s, world, mid)
    m = world["maps"][mid]
    W.see(s, mid, W.seen_around(W.grid_of(world, mid), [cell], W.sight_now(m, s["clock"])))


def _apply_cells(s: dict, entry: dict) -> None:
    """dm_reveal / dm_hide: the cells added to, or taken off, what the party has seen of the map."""
    mid = entry["map"]
    cells = {W.cell_of(c) for c in entry.get("cells") or []}
    if entry["op"] == DM_REVEAL:
        W.see(s, mid, cells)
        return
    left = W.seen_of(s, mid) - cells
    s["seen"][mid] = sorted([list(c) for c in left])


def _apply_result(s: dict, world: dict, entry: dict) -> None:
    """dm_result: the history row's result (and text), the place done after a win, no longer done after a loss."""
    k = entry["history"]
    if not 0 <= k < len(s["history"]):
        return
    h = s["history"][k]
    h["result"] = entry["result"]
    if entry.get("text"):
        h["text"] = entry["text"]
    pid = h.get("place")
    place = world["places"].get(pid) if pid is not None else None
    if place is None or h.get("arc") or h.get("kind") == W.ENCOUNTER:
        return
    won = any(r.get("place") == pid and r["result"] == W.WIN and not r.get("arc") for r in s["history"])
    once = place.get("once", True) and not place.get("peace")
    if won and once and pid not in s["done"]:
        s["done"].append(pid)
    elif not won and pid in s["done"]:
        s["done"].remove(pid)


def _apply_arc(s: dict, world: dict, entry: dict) -> None:
    """dm_arc: the arc to a step (pending from now) or an ending; or stalled by the DM, or going again."""
    aid = entry["arc"]
    st = AR.states(s).get(aid)
    if "go" in entry:
        if st is None:
            AR.apply_started(s, world, [{"arc": aid, "name": entry.get("name", aid), "step": entry["go"]}])
            return
        st.pop(HELD, None)
        if entry.get("to_ending"):
            AR.end_arc(st, entry["to_ending"])
        else:
            st.update(step=entry["go"], since=s["clock"], stalled=False, ending=None, result=None, text=None)
        return
    if st is None:
        return
    if entry.get("stall"):
        st[HELD] = True
    else:
        st.pop(HELD, None)
        st["since"] = s["clock"]


def _apply_roam(s: dict, entry: dict) -> None:
    """The roaming commands: a token back out on a cell, moved, or beaten (gone until its group's respawn)."""
    op = entry["op"]
    if op == DM_ROAM_SPAWN:
        tokens = s.setdefault("groups", {}).setdefault(entry["map"], {})
        tokens[entry["token"]] = {"group": entry["group"], "cell": list(entry["cell"]), "state": RM.ACTIVE}
        return
    tokens = (s.get("groups") or {}).get(entry.get("map"), {})
    token = tokens.get(entry["token"])
    if token is None:
        return
    if op == DM_ROAM_MOVE:
        token["cell"] = list(entry["cell"])
    else:
        token.update(state=RM.BEATEN, beaten=s["clock"])


# ---------------------------------------------------------------------------- words


def hidden(row: Mapping) -> bool:
    """A DM entry the players never hear of."""
    return bool(row.get("hidden")) and row.get("by") == W.DM


def owed(row: Mapping) -> dict | None:
    """The encounter a dm_spawn begins, as world.told() follows it to its result (no rest owed); None otherwise."""
    enc = row.get(SPAWN_KEY) if row["op"] == DM_SPAWN else None
    return {"kind": None, "side": enc["side"]} if enc else None


def told(row: Mapping) -> list[str]:
    """What the narrator says of a DM entry ([] for a hidden one); `dm_say` as the DM wrote it."""
    if hidden(row):
        return []
    op = row["op"]
    if op == DM_SAY:
        return [row["text"]]
    key = _words_key(row)
    if key is None:
        return []
    who = row.get("who") or row.get("fighter") or ""
    thing = TR.thing_words(row.get("object") or "", row.get("count") or 1, money=bool(row.get("money")))
    place = PC.place_words(row.get("name") or row.get("place") or "")
    words = WORDS[key].format(
        fighter=who,
        object=thing,
        npc=row.get("whom") or row.get("npc"),
        place=place,
        arc=row.get("name") or row.get("arc"),
        group=row.get("name") or row.get("group") or row.get("token"),
    )
    return [W.cap(words)]


def _words_key(row: Mapping) -> str | None:
    """The key in WORDS of a DM entry's words."""
    op = row["op"]
    sign = (row.get("delta") or 0) > 0
    keys = {
        DM_FLAG: "flag_set" if row.get("set", True) else "flag_clear",
        DM_GIVE: "give",
        DM_TAKE: "take",
        DM_HP: "hp_up" if sign else "hp_down",
        DM_WOUNDS: "wounds_up" if sign else "wounds_down",
        DM_PUT: "put",
        DM_NPC: "npc",
        DM_REVEAL: "reveal",
        DM_HIDE: "hide",
        DM_SPAWN: "spawn",
        DM_RESULT: "result",
        DM_FORGET: "forget",
        DM_ROAM_SPAWN: "roam_spawn",
        DM_ROAM_MOVE: "roam_move",
        DM_ROAM_REMOVE: "roam_remove",
    }
    if op == DM_ARC:
        return "arc_go" if "go" in row else ("arc_stall" if row.get("stall") else "arc_resume")
    return keys.get(op)


def arc_view(row: Mapping) -> Mapping:
    """What arcs.told() reads of an entry: a DM entry's own `go` is no step's result (its `started` and `late` are)."""
    if row["op"] != DM_ARC:
        return row
    return {k: v for k, v in row.items() if k not in ("arc", "go", "text", "ending")}


def entry_text(row: Mapping) -> str:
    """A DM entry as the DM view's log lists it: the command and its arguments (digits allowed: it isn't narration)."""
    op = row["op"]
    args = {
        DM_FLAG: lambda: f"{'set' if row.get('set', True) else 'clear'} {row.get('flag')}",
        DM_GIVE: lambda: f"give {row.get('who')} {row.get('object')} x{row.get('count', 1)}",
        DM_TAKE: lambda: f"take {row.get('object')} x{row.get('count', 1)} from {row.get('who')}",
        DM_HP: lambda: f"HP {row.get('delta'):+d} to {row.get('who')}",
        DM_WOUNDS: lambda: f"wounds {row.get('delta'):+d} to {row.get('who')}",
        DM_PUT: lambda: f"put the party on {row.get('map')} {row['cell'][0]},{row['cell'][1]}",
        DM_NPC: lambda: f"{row.get('whom')}: " + ", ".join(f"{k} {row[k]}" for k in NPC_FIELDS if k in row),
        DM_REVEAL: lambda: f"reveal {row.get('name') or row.get('zone')} on {row.get('map')}",
        DM_HIDE: lambda: f"hide {row.get('name') or row.get('zone')} on {row.get('map')}",
        DM_SPAWN: lambda: f"spawn {row.get('name')}",
        DM_RESULT: lambda: f"{row.get('name')}: {row.get('result')}",
        DM_FORGET: lambda: f"forget {row.get('name')}",
        DM_SAY: lambda: f"say {row.get('text')!r}",
        DM_ARC: lambda: (
            f"{row.get('name')}: "
            + (f"go to {row['go']}" if "go" in row else ("stall" if row.get("stall") else "resume"))
        ),
        DM_ROAM_SPAWN: lambda: f"{row.get('token')} out at {row['cell'][0]},{row['cell'][1]}",
        DM_ROAM_MOVE: lambda: f"{row.get('token')} to {row['cell'][0]},{row['cell'][1]}",
        DM_ROAM_REMOVE: lambda: f"{row.get('token')} gone",
    }
    text = args[op]() if op in args else op
    return text + (f" ({row['note']})" if row.get("note") else "")


# ---------------------------------------------------------------------------- undo by author


def undo_refusal(last: Mapping, by: str, *, begun: bool) -> str | None:
    """Why `by` can't take back the entry `last` by author (None: as far as authors go, they can).

    The player never takes back the DM's entries; the DM never the player's, nor the load check's, nor a spawn whose
    fight has begun (`begun`). The reasons common to everyone (world.Chronicle.undo_refusal()) come after.
    """
    mine = last.get("by") == W.DM and last["op"] != W.RECONCILE
    if by == W.PLAYER:
        return DM_DID if mine else None
    if last["op"] == W.RECONCILE:
        return W.FIXED
    if not mine:
        return PLAYERS
    if last["op"] == DM_SPAWN and begun:
        return SPAWN_BEGUN
    return None


# ---------------------------------------------------------------------------- the DM's presence


def heartbeat(folder: str | Path) -> Path:
    """The heartbeat file of the chronicle in `folder`."""
    return Path(folder) / HEARTBEAT_FILE


def beat(folder: str | Path) -> None:
    """The DM app is here: the heartbeat file (re)written with its pid and the time."""
    with contextlib.suppress(OSError):
        heartbeat(folder).write_text(f"{os.getpid()} {time.time():.0f}\n", encoding="utf-8")


def present(folder: str | Path, now: float | None = None) -> bool:
    """A DM app is open on the chronicle: its heartbeat file is there and younger than STALE seconds."""
    try:
        age = (time.time() if now is None else now) - heartbeat(folder).stat().st_mtime
    except OSError:
        return False
    return age < STALE


def leave(folder: str | Path) -> None:
    """The DM app is gone: its heartbeat file removed."""
    with contextlib.suppress(OSError):
        heartbeat(folder).unlink()


# ---------------------------------------------------------------------------- danger


def danger_jobs(chron: W.Chronicle, cursor: Sequence[int]) -> list[dict]:
    """What the danger overlay rates on the party's map, nearest to `cursor` first.

    Each entry into a place ({kind: "entry", id, label, cells, scenario (a path), side}), each painted area with a
    table ({kind: "area", id (its glyph), label, cells, table}) and the map's default table ({kind: "table", cells: the
    cells of no area}); a table's entries are {scenario (a path), weight}, those found. A place is rated as its fight
    would be (an arc's step pending there: the step's scenario; a peaceful place: its scenario as a fight).
    """
    world, s = chron.world, chron.state
    mid = s["at"]["map"]
    m = world["maps"].get(mid)
    if m is None:
        return []
    grid = W.grid_of(world, mid)
    out: list[dict] = []
    for e in m["entries"]:
        pid = e["to"].get("place")
        if pid is None or pid not in world["places"]:
            continue
        fight = chron.fight_at(pid)
        label = world["places"][pid]["name"]
        cells = W.zone_cells(e["zone"])
        out.append({"kind": "entry", "id": e["id"], "label": label, "cells": cells} | _scenario_of(fight))
    areas: dict[str, dict] = {}
    plain: list[tuple[int, int]] = []
    for cell in W.all_cells(grid):
        area = RS.area_at(grid, cell)
        if area is None:
            plain.append(cell)
        elif area.get("encounters"):
            job = areas.setdefault(
                area["glyph"], {"kind": "area", "id": area["glyph"], "label": area["name"], "cells": [], "table": []}
            )
            job["cells"].append(cell)
            job["table"] = _found_table(area["encounters"], grid)
    out += [j for j in areas.values() if j["table"]]
    table = _found_table(grid.get("encounters") or [], grid)
    if table and plain:
        out.append({"kind": "table", "id": "", "label": "the map's encounters", "cells": plain, "table": table})
    here = W.cell_of(cursor)
    return sorted(out, key=lambda j: min(RM.distance(here, c) for c in j["cells"]))


def _scenario_of(fight: Mapping) -> dict:
    """A place's fight as a danger job holds it: its scenario's path and the party's side."""
    return {"scenario": fight["scenario"], "side": fight["side"]}


def _found_table(table: Iterable[Mapping], grid: dict) -> list[dict]:
    """An encounter table's entries whose scenario is found: {scenario (a path), weight}."""
    out = []
    for e in table:
        path = W.find_encounter(e["scenario"], grid)
        if path is not None:
            out.append({"scenario": path, "weight": e.get("weight", 1)})
    return out


def party_of(chron: W.Chronicle) -> tuple[list[dict], dict[int, dict]]:
    """The living party as difficulty() takes it: their sheets, and their statuses now by party index."""
    sheets, statuses = [], {}
    for fid in chron.living():
        try:
            sheet = chron.sheet(fid)
        except OSError, ValueError, KeyError, SystemExit:
            continue
        statuses[len(sheets)] = copy.deepcopy(chron.fresh(fid))
        sheets.append(sheet)
    return sheets, statuses


def rate(
    job: Mapping,
    party: Sequence[dict],
    statuses: Mapping[int, dict],
    *,
    stop: Callable[[], bool] | None = None,
    progress: Callable[[dict], None] | None = None,
    runs: int | None = None,
) -> dict | None:
    """One danger job (danger_jobs()) rated for `party` with `statuses` (party_of()): difficulty(), or
    table_difficulty() for a table, batch by batch (`progress` after each); `runs` playouts (default difficulty's).

    {band, range, ...} as difficulty() gives it, {"error": why} when it can't be rated, None when stopped.
    """  # noqa: D205  the summary is one sentence over two lines
    from fights.engine import difficulty as DF  # noqa: PLC0415  difficulty plays fights: loaded when a rating runs

    if not party:
        return {"error": "nobody to rate"}
    kw: dict = {"statuses": dict(statuses), "stop": stop, "progress": progress} | ({"n": runs} if runs else {})
    try:
        if job["kind"] == "entry":
            return DF.difficulty(R.load_scenario(job["scenario"]), party, side=job.get("side"), **kw)
        table = [{"scenario": R.load_scenario(e["scenario"]), "weight": e["weight"]} for e in job["table"]]
        return DF.table_difficulty(table, party, **kw)
    except (SystemExit, OSError, ValueError) as e:
        return {"error": str(e)}


def band_line(job: Mapping, result: Mapping | None) -> str:
    """The cursor's line for a rated job: "the docks: hard (deadly to easy)"; "rating..." while none is in."""
    if result is None:
        return f"{job['label']}: rating..."
    if "error" in result:
        return f"{job['label']}: {result['error']}"
    lo, hi = result.get("range") or (result["band"], result["band"])
    return f"{job['label']}: {result['band']}" + ("" if lo == hi else f" ({lo} to {hi})")
