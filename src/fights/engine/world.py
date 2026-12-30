"""Worlds and chronicles: a tree of overworld maps with places to enter, and one playthrough of it as a log of facts.

Engine only: the presenters (fights.present.world) show the world screen and plays each place as a
scenario fight; this module decides everything that isn't a turn.

- `load_world(path)`: a world file (schema.World, linted by balance.world_lint()) with its maps and scenarios
  resolved, the parent of each map and the entry of each place; `world_catalog(folder)`, `find_world()`.
- The overworld's geometry: `standable()`, `exit_cell()`, `cheapest()` (a move's path), `reachable()`,
  `seen_around()`, `nearest_standable()`, `arrival()`, `parent_cell()`.
- The chronicle's state is a plain dict of facts by id (`opening()`); `why_not(state, world, command)` and
  `apply(state, world, entry)` are one walk of the same checks for `move`, `wait`, `sleep`, `use`, `enter`, `leave`,
  `place_result` and `reconcile`; `reconcile(state, world)` is the load check; `settle()` is what a fighter keeps from
  a place. A command that rolls (a sleep, a long turn, a use) is planned by the Chronicle with its dice and sheets
  (`Chronicle.plan()`): the entry carries the facts that came of it (the statuses, the encounter), never a reroll.
- Rest and encounters (`rest-and-risk`): the short rest (`short_rest` in the state), the encounter a sleep or a long
  turn met (the place in progress, `current`, of kind `encounter`, and the rest it owes, `pending`), `narration()`.
- Peaceful places (`peace-mode`): a place with `peace` opens in peace (engine/peace.py has its rules); its visit
  writes `talk`, `take`, `brawl`, `calm` and `leave_place` entries, and the state keeps each peaceful place's facts
  (`places`: its dead, gone and hostile presets and its ground), the next visit's setup.
- Roads (`sibling-exits-and-zone-painting`): a world's `roads` link two maps that need not be parent and child; `road
  {road}` takes the one whose end the party stands in to the other end's `arrive` (`road_at()`). Roads are not entries:
  the maps stay a tree for `leave`. A crossing longer than half a day is a long turn (its own risk and table).
- Roaming groups (`roaming-encounters`): a map's `groups` walk their home zone as tokens (engine/roam.py moves them);
  the state keeps each token's cell and state per map (`groups`), made on the party's first arrival. Every command that
  moves the clock on such a map is planned (`Chronicle.plan_groups()`): its entry carries the tokens after it, the
  cell a move stopped on (`stop`) and the group met (`met`, its fight an encounter); `apply()` copies them.
- `Chronicle`: a chronicle's folder (`chronicle.commands`, `chronicle.state`, a fight folder per place): start, load
  (replay, then the load check), refresh (entries another process appended), do (check, append under the lock),
  undo, the place in progress.
- Arcs (`arcs`): a world's stories, each a campaign whose steps happen at the world's places (engine/arcs.py decides
  and applies). An `enter` to a place with a pending step plays the step instead (its entry names `arc` and `step`),
  its `place_result` carries the step's flags, joins and way on; an entry that starts arcs carries `started`, one that
  moved the clock past a deadline `late`. Chronicle.write() adds those facts to every new entry (arc_facts()).
- The DM's commands (`dm-tools`): `dm_*` entries by the DM (engine/dm.py checks, plans, applies and tells them);
  undo is split by author (`Chronicle.undo(by=...)`), and a `hidden` DM entry is never told.
"""

from __future__ import annotations

import contextlib
import copy
import heapq
import json
import os
import random
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import arcs as AR
from fights.engine import balance as B
from fights.engine import campaign as C
from fights.engine import dialogue as DL
from fights.engine import dice as D
from fights.engine import dm as DMC
from fights.engine import filenames as FN
from fights.engine import npcs as NP
from fights.engine import peace as PC
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine import rest as RS
from fights.engine import rips as RIPS
from fights.engine import roam as RM
from fights.engine import schema as S
from fights.engine import session as SS
from fights.engine import settings as SET
from fights.engine import tournament as T
from fights.engine import trade as TR
from fights.engine.steps import query as Q

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Sequence

# what each field of a world file does (the manual's generated field reference reads this)
FIELD_HELP = {
    "name": "The world's name (the world screen's title; --world finds it by name too).",
    "briefing": "What the world is about, shown on the start menu and the party screen.",
    "party": "The party the player brings, as a campaign's: `size` and an optional `roster`.",
    "party.size": "How many fighters the player picks at the start, 1 to 6.",
    "party.roster": "The fighters to choose from (each a `sheet` or a `creature`); without one, any sheet of the "
    "fighters folder or common creature. It needs at least `size` entries.",
    "start": 'Where a chronicle starts: `{"map": a map id, "at": [x, y]}`, a cell to stand on.',
    "start.map": "The start map's id: the root of the tree of maps.",
    "start.at": "The party's first cell on the start map.",
    "maps": "The overworld maps: each map other than the start map is reached by exactly one entry, so they form a "
    "tree under the start map.",
    "maps.id": "The map's id (snake_case): unique among the maps, entries and places. A chronicle stores it.",
    "maps.map": "The map file, by file name, name or path (like --map). An overworld map has no levels; its cells' "
    "`blocks` and `cost` count, their effects, objects and cover don't.",
    "maps.turn": "How many half-days one move turn takes on this map: 14 for a region where a turn is a week, 1 for "
    "a city.",
    "maps.sight": "How far the party sees on this map, in cells (default 2): the cells within it are seen.",
    "maps.night_sight": "How far the party sees at night on a half-day map (`turn` 1), from 1 to `sight` (default: "
    "half the sight, rounded down, at least 1). A move made at night, and an arrival at night, see only that far. A "
    "long-turn map has no night of its own and always uses `sight`.",
    "maps.entries": "The zones of the map that lead down to a child map or into a place.",
    "maps.groups": "The roaming groups of the map: visible trouble that walks a home zone as tokens; touching one "
    "starts its scenario's fight, as an encounter.",
    "groups.id": "The group's id (snake_case): unique among the maps, entries, places, roads and groups. Its "
    "tokens are `<id>`, `<id>_2`, ...",
    "groups.name": 'The group\'s name, as the world screen and the chronicle say it ("the wolves").',
    "groups.scenario": "The group's fight, by file name, name or path, found like an encounter table's scenario: it "
    "needs a slot and a `party_zone` six fighters fit in.",
    "groups.home": "The zone the group's tokens never leave, `[x1, y1, x2, y2]`: a token chasing the party stops "
    "at its edge.",
    "groups.at": "The first token's start cell, in the home (default: the home's first free cells, row by row).",
    "groups.count": "How many tokens the group has (default 1); each is beaten and comes back on its own.",
    "groups.pace": "How far a token goes in one map turn, in the map's step costs (default 2).",
    "groups.sight": "How far a token sees the party, in cells (default: the map's `sight`).",
    "groups.chase": "Whether a token that sees the party walks towards it (default true); otherwise it only wanders.",
    "groups.when": "`day` or `night`: the only half of the day the group is out (default: always).",
    "groups.respawn": "Days before a beaten token comes back on its home (default: never).",
    "entries.id": "The entry's id (snake_case): unique among the maps, entries and places.",
    "entries.name": "The entry's name, as the world screen shows it.",
    "entries.zone": "The cells of the entry, `[x1, y1, x2, y2]`: the party enters from any of them.",
    "entries.to": 'Where it leads: `{"map": a map id}` (down to a child map) or `{"place": a place id}`.',
    "entries.arrive": "For a map: the party's cell on arrival (default: the child map's first exit cell, else its "
    "first cell to stand on).",
    "places": "The places: each a scenario fight, entered from exactly one entry.",
    "places.id": "The place's id (snake_case): unique among the maps, entries and places.",
    "places.name": "The place's name (the history keeps it as it was).",
    "places.scenario": "The place's scenario, by file name, name or path (like --scenario). Every slot of it must be "
    "on the party's side.",
    "places.side": "The party's side in the scenario (default: the side of its first slot).",
    "places.briefing": "What the fight screen says before the place's fight.",
    "places.win_text": "What the history says when the party wins (default: the outcome's own text).",
    "places.lose_text": "What the history says when the party loses (default: the outcome's own text).",
    "places.once": "Done after a win (default true): entering it again is refused. False: it can be played again.",
    "places.done_text": "What entering a done place says (default: nothing more happens here).",
    "places.peace": "The place opens in peace (default false): no initiative, the party walks, talks, picks things up "
    "and tends itself until someone starts a fight on the same map; the fight calms down back to peace, and the party "
    "leaves by an exit cell. A peaceful place is never done (`once` and `done_text` mean nothing) and remembers its "
    "dead, its gone, who holds a grudge and what lies on its floor.",
    "roads": "Roads between two maps that need not be parent and child (two neighbouring cities): each is taken both "
    "ways, from either end's zone to the other end's `arrive`. Roads are not entries: the maps stay a tree, and "
    "leaving a map reached by a road goes up to its tree parent.",
    "roads.id": "The road's id (snake_case): unique among the maps, entries, places and roads.",
    "roads.name": "The road's name, as the world screen shows it.",
    "roads.ends": "The road's two ends, each `{map, zone, arrive}`, on two different maps.",
    "roads.turn": "How many half-days the crossing takes (default 0: a seam between neighbour maps). Above 1, the "
    "crossing is a long turn: it rolls for an encounter against `risk` and sleeps the nights.",
    "roads.risk": "The chance of an encounter on a long crossing, a digit 0 to 9 (ten times it in percent; default 0).",
    "roads.encounters": "The long crossing's encounter table, as a map's (default: the destination map's own table).",
    "ends.map": "The map id this end is on.",
    "ends.zone": "The cells of this end, `[x1, y1, x2, y2]`: the party takes the road from any of them. It may not "
    "overlap an entry or another road end on the same map.",
    "ends.arrive": "Where the party lands on this end's map when it comes from the other end, a cell to stand on.",
    "npcs": "The world's people: each lives in a place, in place of one of its scenario's presets or on a cell of its "
    "own, until they die, flee, hold a grudge or join the party. What becomes of them is remembered world-wide.",
    "npcs.id": "The NPC's id (snake_case, unique among the world's NPCs). A chronicle stores it.",
    "npcs.name": "The NPC's name, as the fight screen and the history say it.",
    "npcs.sheet": "The NPC's sheet (a path, like a roster's); give a sheet or a `creature`.",
    "npcs.creature": "A common creature's id the NPC is made from (named by `name`); give a creature or a `sheet`.",
    "npcs.home": 'Where the NPC lives: `{"place", "preset"}` (standing in for that preset of the place\'s scenario, '
    'which plays on its own with its plain preset) or `{"place", "at", "side"}` (a cell and a side of its own).',
    "npcs.pronoun": "How the words say the NPC: he, she, it or they (default they).",
    "npcs.attitude": "How the AI plays the NPC (default: the preset's, else the sheet's); aggressive once it holds a "
    "grudge.",
    "npcs.dialogue": "What the NPC says when talked to in peace: `{start, nodes}`, a tree of lines and choices.",
    "npcs.shop": "What the NPC sells and buys: prices, money and stock (none: not a shopkeeper).",
    "npcs.night": "Where the NPC is when its place opens in peace at night: `present` (the default), `absent` (gone "
    "home: not there, nothing remembered against them) or `asleep` (there, prone; talking wakes them, a fight wakes "
    "them prone and dazed).",
    "home.place": "The place the NPC lives in.",
    "home.preset": "The preset of the place's scenario the NPC stands in for (its cell, side and slot).",
    "home.at": "The NPC's own cell in the place, `[x, y]` (with `side`, and no `preset`).",
    "home.side": "The NPC's side on its own cell.",
    "dialogue.start": "The node a talk starts at.",
    "dialogue.nodes": "The dialogue's nodes, each `{id, line, choices}`.",
    "nodes.id": "The node's id (snake_case, unique in the dialogue).",
    "nodes.line": "What the NPC says (at most 400 characters are shown).",
    "nodes.choices": "The player's answers (at most six are shown); none: one that ends the talk.",
    "choices.text": "What the player says.",
    "choices.needs": "What the choice needs: `flags` and `not_flags` (else it is hidden), `items` "
    "(`[{object, count}]`) and `money` (else it is greyed out with the reason).",
    "choices.effects": "What the choice does, in order, all or none: `set_flag {flag}`, `give {object, count}`, `take "
    "{object, count}` or `take {money}`, `trade`, `join`, `start_fight`, `reveal_place {place}`, `start_arc {arc}`, "
    "`end`.",
    "choices.go": "The node the talk goes on to (absent: the talk ends after the effects).",
    "needs.flags": "World flags that must all be set for the choice to show (an arc's flag by its full name, "
    "`night_shift.boss_spared`).",
    "needs.not_flags": "World flags none of which may be set for the choice to show (arc flags by their full name).",
    "needs.items": "Objects the talking fighter must carry, `[{object, count}]` (else greyed out).",
    "needs.money": "Money the talking fighter must carry (else greyed out).",
    "effects.effect": "The effect's kind: set_flag, give, take, trade, join, start_fight, reveal_place, start_arc or "
    "end.",
    "effects.flag": "set_flag: the world flag set (snake_case; only an arc's flags have a dot).",
    "effects.arc": "start_arc: the arc of the world the choice starts (greyed out once it has started: you already "
    "know about it).",
    "effects.object": "give, take: the object (by name) that changes hands.",
    "effects.count": "give, take: how many (default 1).",
    "effects.money": "take: the money the fighter pays the NPC.",
    "effects.place": "reveal_place: the place whose entries the party now knows (their cells seen on the map).",
    "shop.markup": "The shop sells at value times this, rounded up (at least 1, default 1.5).",
    "shop.discount": "The shop buys at value times this, rounded down (0 to 1, default 0.5).",
    "shop.money": "The shop's money: what it starts with, and what it is back to every new day.",
    "shop.stock": "What the shop sells: `[{object, count, daily}]`; a `daily` entry is filled back up to its count "
    "every new day, the others are sold for good.",
    "shop.haggle_dc": "What a haggle (d10 + WIT, once a visit) must reach to halve the gap to the value (default 8).",
    "shop.hours": "When the shop trades: `day` (the default), `night` or `always`. A closed shop refuses to trade "
    "(its keeper still talks).",
    "stock.object": "The object sold (by name, from the setting's objects).",
    "stock.count": "How many the shop has (at least 1).",
    "stock.daily": "Refilled to `count` every new day (default false: sold is gone for good).",
    "arcs": "The world's stories: each a campaign file (unchanged, still playable on its own) whose steps happen at "
    "the world's places. Several can run at once; a pending step replaces its place's own fight.",
    "arcs.id": "The arc's id (snake_case): unique among the world's ids, and the prefix of its flags "
    "(`night_shift.boss_spared`).",
    "arcs.campaign": "The arc's campaign, by file name, name or path (like --campaign).",
    "arcs.start": 'How the arc starts: `"talk"` (the default: only a dialogue\'s `start_arc`), `"begin"` (with the '
    'chronicle), `{"flag": name}` (when that flag is set; an arc\'s flag by its full name) or `{"enter": place id}` '
    "(when the party enters that place: its first step there is played at once).",
    "arcs.places": "Where each step of the campaign happens: an object mapping every step id to a place id of the "
    "world.",
}
STATE_FILE = SET.CHRONICLE_STATE  # in a chronicle's folder: the state after the last entry
LOG_FILE = "chronicle.commands"  # the header line, then one JSON line per entry
LOCK_FILE = "chronicle.lock"  # held for one append (or an undo's rewrite)
FORMAT = "chronicle"
STATE_VERSION = 1
LOCK_STALE = 60.0  # seconds after which a lock is a dead writer's, and broken
LOCK_WAIT = 5.0  # seconds a writer waits for the lock before giving up
LOCK_POLL = 0.02
SEED_MAX = 2**31
PLAYER, DM = "player", "dm"  # who gave a command (an entry's `by`)
MOVE, ENTER, LEAVE, PLACE_RESULT, RECONCILE = "move", "enter", "leave", "place_result", "reconcile"
WAIT, SLEEP, USE = "wait", "sleep", "use"
ROAD = "road"  # a road taken (sibling-exits-and-zone-painting)
TALK, TAKE, BRAWL, CALM, LEAVE_PLACE = "talk", "take", "brawl", "calm", "leave_place"  # a peaceful place's visit
UNLOCK = "unlock"  # a peaceful visit's try at a container's lock
TRADE = "trade"  # a settled trade: in a peaceful place (with its fight's entry), or between companions on the map
HAGGLE = "haggle"  # a party fighter's haggle with a shopkeeper (npcs-and-shops): its roll, written at once
WAKE = "wake"  # a sleeper woken in a peaceful place at night (night-that-matters): by a word, or by a fight
WOKEN_BY_TALK, WOKEN_BY_FIGHT = "talk", "fight"  # a `wake` entry's `how`
PEACE_OPS = (TALK, TAKE, UNLOCK, BRAWL, CALM, LEAVE_PLACE, HAGGLE, WAKE)
UNDOABLE = (MOVE, ENTER, LEAVE, WAIT, SLEEP, USE, TALK, TAKE, UNLOCK, ROAD, TRADE, HAGGLE, WAKE)
SPOKEN = "words can't be taken back now"  # undo of a talk that joined someone or started a fight
NO_HAGGLE = "won't haggle again today"
ENCOUNTER = "encounter"  # the kind of a place in progress that a sleep or a long turn met
LONG_SLEEP = "a long turn sleeps already"
ENCOUNTERED = "an encounter came of it: it can't be taken back"
NOT_LIMITED = "only actions with charges, a consumable or a mend can be used outside a fight"
SEED_STEP = 1_000_003  # a chronicle's dice for entry n: Dice(seed * SEED_STEP + n)
OVER_TEXT = C.PARTY_LOST_TEXT
DONE_TEXT = "nothing more happens here"
RECORDED = "the place is recorded: it can't be taken back"
BEGUN = "the place's fight has begun: it can't be taken back"
FIXED = "the load check's fix can't be taken back"
NOTHING = "nothing to undo"
IN_PLACE = "a place is in progress: its fight comes first"
WIN, LOSE = S.RESULTS
NEIGHBOURS = tuple((dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy)
HALF_DAYS = 2  # a day is a day and a night


class Race(Exception):  # noqa: N818  a lost race, not an error: the writer refreshes and tries again
    """Another writer appended first: the entry's `seq` isn't the next."""


class Refused(Exception):  # noqa: N818  a command the rules refuse while it is planned: its reason, nothing written
    """A command refused while it is planned (Chronicle.plan()): the reason is the message."""


limited = PC.limited  # an action limited outside a fight (the world map's `use` and peace offer only these)


def find_encounter(raw: str, grid: dict) -> str | None:
    """An encounter entry's scenario, like --scenario (relative to the map's folder first), or None."""
    base = Path(grid["path"]).parent if grid.get("path") else None
    return RS.find_scenario(raw, R.SCENARIOS_PATH, base)


def _read(path: Path, what: str = "world") -> object:
    """The JSON of a file, a SystemExit naming it when it can't be read."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as e:
        msg = f"{path}: can't read the {what} ({e})"
        raise SystemExit(msg) from e
    except json.JSONDecodeError as e:
        msg = f"{path}: invalid JSON ({e})"
        raise SystemExit(msg) from e


# ---------------------------------------------------------------------------- world files


def find_map(raw: str, base: str | Path | None, maps: str | Path | None = None) -> str | None:
    """An overworld map a world names, like --map: a file (relative to the world's folder), else by stem or name."""
    root = R.MAPS_PATH if maps is None else maps
    found = R.find_scenario(raw, root, base)
    if found is None and raw.lower().endswith(".json"):  # a file name of the maps folder ("alley.json")
        hits = FN.files_named(Path(raw).name, root)
        found = str(Path(hits[0]).resolve()) if len(hits) == 1 else None
    return found


def load_world(
    path: str | Path,
    *,
    maps: str | Path | None = None,
    scenarios: str | Path | None = None,
    campaigns: str | Path | None = None,
) -> dict:
    """A world file, linted, with its maps and scenarios resolved.

    {name, path, stem, briefing, party: {size, roster: [campaign.entry()] or None}, start: {map, at}, maps: {id:
    {id, map (absolute), map_name, turn, sight, night_sight, entries, parent, via}}, order (map ids in file order),
    places: {id: {id, name, scenario (absolute), scenario_name, side, briefing, win_text, lose_text, once, done_text,
    map, entry}}, entries: {entry id: (map id, entry)}, roads: {id: {id, name, ends, turn, risk, encounters}}, npcs,
    arcs (arcs.load_arcs())}: `parent` the map holding the entry that leads to it (`via`), a place's `map` and `entry`
    where it is entered. Any error of balance.world_lint() is a SystemExit naming the file.
    """
    path = Path(path).resolve()
    data = _read(path)
    if errors := B.world_errors(data, path, maps=maps, scenarios=scenarios, campaigns=campaigns):
        msg = f"{path}: {errors[0]}"
        raise SystemExit(msg)
    roster = data["party"].get("roster")
    out_maps: dict[str, dict] = {}
    entries: dict[str, tuple[str, dict]] = {}
    for m in data["maps"]:
        found = find_map(m["map"], path.parent, maps)
        grid = R.load_map(found)
        out_maps[m["id"]] = {
            "id": m["id"],
            "map": found,
            "map_name": grid["name"],
            "turn": m["turn"],
            "sight": m.get("sight", S.SIGHT_DEFAULT),
            "night_sight": m.get("night_sight", night_sight_default(m.get("sight", S.SIGHT_DEFAULT))),
            "entries": copy.deepcopy(m.get("entries", [])),
            "groups": [_group(g, grid, m.get("sight", S.SIGHT_DEFAULT)) for g in m.get("groups", [])],
            "parent": None,
            "via": None,
        }
        for e in m.get("entries", []):
            entries[e["id"]] = (m["id"], copy.deepcopy(e))
    places: dict[str, dict] = {}
    for mid, e in entries.values():
        if "map" in e["to"]:
            out_maps[e["to"]["map"]] |= {"parent": mid, "via": e["id"]}
    folder = R.SCENARIOS_PATH if scenarios is None else scenarios
    for pl in data.get("places", []):
        found = R.find_scenario(pl["scenario"], folder, path.parent)
        sc = _read(Path(found), "scenario")
        mid, e = next((mid, e) for mid, e in entries.values() if e["to"].get("place") == pl["id"])
        places[pl["id"]] = {
            "id": pl["id"],
            "name": pl["name"],
            "scenario": found,
            "scenario_name": sc["name"],
            "side": pl.get("side") or sc["slots"][0]["side"],
            "briefing": pl.get("briefing"),
            "win_text": pl.get("win_text"),
            "lose_text": pl.get("lose_text"),
            "once": pl.get("once", True),
            "done_text": pl.get("done_text"),
            "peace": bool(pl.get("peace", False)),
            "map": mid,
            "entry": e["id"],
        }
    return {
        "name": data["name"],
        "path": str(path),
        "stem": path.stem,
        "briefing": data.get("briefing"),
        "party": {
            "size": data["party"]["size"],
            "roster": None if roster is None else [C.entry(r, path.parent) for r in roster],
        },
        "start": {"map": data["start"]["map"], "at": list(data["start"]["at"])},
        "maps": out_maps,
        "order": [m["id"] for m in data["maps"]],
        "places": places,
        "entries": entries,
        "roads": {
            r["id"]: {
                "id": r["id"],
                "name": r["name"],
                "ends": copy.deepcopy(r["ends"]),
                "turn": r.get("turn", 0),
                "risk": r.get("risk", 0),
                "encounters": copy.deepcopy(r.get("encounters", [])),
            }
            for r in data.get("roads", [])
        },
        "npcs": {n["id"]: _npc(n, path.parent) for n in data.get("npcs", [])},
        "arcs": AR.load_arcs(data.get("arcs", []), path.parent, campaigns, folder),
    }


def _group(g: dict, grid: dict, sight: int) -> dict:
    """A map's group as load_world() lists it: its scenario found (like an encounter entry's), the defaults filled."""
    return {
        "id": g["id"],
        "name": g["name"],
        "scenario": find_encounter(g["scenario"], grid) or g["scenario"],
        "home": list(g["home"]),
        "at": list(g["at"]) if g.get("at") else None,
        "count": g.get("count", 1),
        "pace": g.get("pace", S.GROUP_PACE),
        "sight": g.get("sight", sight),
        "chase": g.get("chase", True),
        "when": g.get("when"),
        "respawn": g.get("respawn"),
    }


def groups_of(world: dict, mid: str) -> list[dict]:
    """The groups of the world's map `mid`, in file order ([] for a map gone or without any)."""
    return (world["maps"].get(mid) or {}).get("groups") or []


def tokens_of(state: dict, mid: str) -> dict[str, dict]:
    """The group tokens the chronicle keeps on map `mid` ({} before the party's first arrival)."""
    return (state.get("groups") or {}).get(mid) or {}


def group_of(world: dict, mid: str, token: dict) -> dict | None:
    """The group a token of map `mid` belongs to, or None when the world no longer has it."""
    return next((g for g in groups_of(world, mid) if g["id"] == token.get("group")), None)


def visible_tokens(state: dict, world: dict) -> dict[str, dict]:
    """The tokens the player sees on the party's map: out (not beaten, awake now), within its sight now (sight_now()).

    The sight is from the party's cell now: a group seen once isn't followed through the fog.
    """
    mid = state["at"]["map"]
    m = world["maps"].get(mid)
    if m is None:
        return {}
    when, party = RS.time_of(state["clock"]), cell_of(state["at"]["cell"])
    out = {}
    for tid, t in tokens_of(state, mid).items():
        group = group_of(world, mid, t)
        if group is None or t.get("state") == RM.BEATEN or not RM.awake(group, when):
            continue
        if RM.distance(t["cell"], party) <= sight_now(m, state["clock"]):
            out[tid] = t
    return out


def token_state(token: dict, group: dict | None, clock: int) -> str:
    """A token's state as the DM view says it: active, asleep by day (or night), beaten until day N, sated."""
    if token.get("state") == RM.BEATEN:
        respawn = (group or {}).get("respawn")
        if respawn is None:
            return "beaten for good"
        return f"beaten until day {day_of(int(token.get('beaten', 0)) + RM.HALF_DAYS * int(respawn))}"
    if token.get("state") == RM.SATED:
        return "sated"
    when = RS.time_of(clock)
    if group is not None and not RM.awake(group, when):
        return f"asleep by {when}"
    return "active"


def _npc(raw: dict, base: Path) -> dict:
    """An NPC as loaded: its record, its sheet made absolute (like a roster's, C.entry())."""
    out = copy.deepcopy(raw)
    if out.get("sheet"):
        out["sheet"] = str(
            R.resolve_scenario_path(out["sheet"], base, R.scenario_sheet_bases(), search=R.FIGHTERS_PATH)
        )
    return out


def world_catalog(folder: str | Path, scenarios: str | Path | None = None) -> list[dict]:
    """Every world file under `folder` as {path, world, error} (a missing folder raises SystemExit)."""
    out = []
    for f in R.data_files(folder):
        try:
            out.append({"path": str(f), "world": load_world(f, scenarios=scenarios), "error": None})
        except SystemExit as e:
            out.append({"path": str(f), "world": None, "error": str(e)})
    return out


def find_world(arg: str, folder: str | Path) -> str | None:
    """--world PATH|NAME: a file, else a world of `folder` whose file stem or `name` matches (any case)."""
    found = FN.find_by_name(arg, folder)
    return None if found is None else str(found)


def grid_of(world: dict, mid: str) -> dict:
    """The grid of the world's map `mid`."""
    return R.load_map(world["maps"][mid]["map"])


def map_name(world: dict, mid: str) -> str:
    """The name of the world's map `mid` (its file's), else its id."""
    m = world["maps"].get(mid)
    return m["map_name"] if m else mid


# ---------------------------------------------------------------------------- the overworld's geometry


def cell_of(raw: Sequence[int]) -> tuple[int, int]:
    """A cell as a tuple (files and the state write lists)."""
    return (int(raw[0]), int(raw[1]))


def standable(grid: dict, cell: Sequence[int]) -> bool:
    """A cell of the map the party can stand on (on the map, not blocking)."""
    e = grid["cells"].get(cell_of(cell))
    return e is not None and not e["blocks"]


def exit_cell(grid: dict, cell: Sequence[int]) -> bool:
    """A cell whose legend entry is tagged `exit`."""
    e = grid["cells"].get(cell_of(cell))
    return e is not None and "exit" in e["tags"]


def zone_cells(zone: Sequence[int]) -> list[tuple[int, int]]:
    """A zone's cells ([x1, y1, x2, y2], corners in any order), row by row."""
    x1, x2 = sorted((zone[0], zone[2]))
    y1, y2 = sorted((zone[1], zone[3]))
    return [(x, y) for y in range(y1, y2 + 1) for x in range(x1, x2 + 1)]


def in_zone(cell: Sequence[int], zone: Sequence[int]) -> bool:
    """Whether a cell lies in a zone."""
    return cell_of(cell) in set(zone_cells(zone))


def first_standable(grid: dict, cells: Iterable[tuple[int, int]]) -> tuple[int, int] | None:
    """The first of `cells` to stand on, or None."""
    return next((c for c in cells if standable(grid, c)), None)


def all_cells(grid: dict) -> list[tuple[int, int]]:
    """Every cell of a map, row by row."""
    return [(x, y) for y in range(grid["h"]) for x in range(grid["w"])]


def _steps(grid: dict, cell: tuple[int, int]) -> Iterator[tuple[tuple[int, int], int]]:
    """The cells one step from `cell` the party can enter, with what entering each costs."""
    for dx, dy in NEIGHBOURS:
        nxt = (cell[0] + dx, cell[1] + dy)
        e = grid["cells"].get(nxt)
        if e is not None and not e["blocks"]:
            yield nxt, max(int(e["cost"]), 1)


def reachable(grid: dict, start: Sequence[int], budget: int | None = None) -> dict[tuple[int, int], int]:
    """Every cell the party can reach from `start` with what the cheapest path costs (within `budget`)."""
    start = cell_of(start)
    best = {start: 0}
    todo = [(0, start)]
    while todo:
        cost, cell = heapq.heappop(todo)
        if cost > best.get(cell, cost):
            continue
        for nxt, step in _steps(grid, cell):
            total = cost + step
            if (budget is None or total <= budget) and total < best.get(nxt, total + 1):
                best[nxt] = total
                heapq.heappush(todo, (total, nxt))
    return best


def cheapest(grid: dict, start: Sequence[int], goal: Sequence[int]) -> tuple[int, list[tuple[int, int]]] | None:
    """The cheapest path from `start` to `goal` (each step costing the entered cell's `cost`): (cost, cells), or None.

    The cells run from `start` to `goal`, both included; ties go to the first found in the neighbours' order.
    """
    start, goal = cell_of(start), cell_of(goal)
    best = {start: 0}
    came: dict[tuple[int, int], tuple[int, int]] = {}
    todo = [(0, start)]
    while todo:
        cost, cell = heapq.heappop(todo)
        if cell == goal:
            path = [cell]
            while path[-1] != start:
                path.append(came[path[-1]])
            return cost, path[::-1]
        if cost > best.get(cell, cost):
            continue
        for nxt, step in _steps(grid, cell):
            total = cost + step
            if total < best.get(nxt, total + 1):
                best[nxt], came[nxt] = total, cell
                heapq.heappush(todo, (total, nxt))
    return None


def seen_around(grid: dict, cells: Iterable[Sequence[int]], sight: int) -> set[tuple[int, int]]:
    """The cells of the map within `sight` (the grid's distance, walls ignored) of any of `cells`."""
    out = set()
    for c in cells:
        x, y = cell_of(c)
        for yy in range(max(0, y - sight), min(grid["h"], y + sight + 1)):
            for xx in range(max(0, x - sight), min(grid["w"], x + sight + 1)):
                out.add((xx, yy))
    return out


def nearest_standable(grid: dict, cell: Sequence[int]) -> tuple[int, int] | None:
    """The cell to stand on nearest `cell` by steps over the map (walls crossed), then in row order; None: none."""
    start = cell_of(cell)
    if standable(grid, start):
        return start
    seen, ring = {start}, [start]
    while ring:
        nxt = []
        for c in ring:
            for dx, dy in NEIGHBOURS:
                n = (c[0] + dx, c[1] + dy)
                if n in grid["cells"] and n not in seen:
                    seen.add(n)
                    nxt.append(n)
        hits = sorted((c for c in nxt if standable(grid, c)), key=lambda c: (c[1], c[0]))
        if hits:
            return hits[0]
        ring = nxt
    return None


def arrival(world: dict, entry: dict) -> tuple[int, int] | None:
    """Where the party arrives on an entry's child map: its `arrive`, else the first exit cell, else the first free."""
    grid = grid_of(world, entry["to"]["map"])
    if entry.get("arrive"):
        return cell_of(entry["arrive"])
    cells = all_cells(grid)
    return next((c for c in cells if exit_cell(grid, c) and standable(grid, c)), None) or first_standable(grid, cells)


def parent_cell(world: dict, mid: str) -> tuple[str, tuple[int, int]] | None:
    """Where leaving map `mid` puts the party: the parent map and the first cell to stand on of its entry's zone."""
    m = world["maps"].get(mid)
    if m is None or m["parent"] is None:
        return None
    _, e = world["entries"][m["via"]]
    cell = first_standable(grid_of(world, m["parent"]), zone_cells(e["zone"]))
    return None if cell is None else (m["parent"], cell)


# ---------------------------------------------------------------------------- the clock


def day_of(clock: int) -> int:
    """The day a clock of half-days falls on (clock 0: the morning of day 1)."""
    return clock // HALF_DAYS + 1


def night(clock: int) -> bool:
    """Whether a clock of half-days is at night (odd)."""
    return clock % HALF_DAYS == 1


def clock_text(clock: int) -> str:
    """The day and the half of it: "Day 3, night"."""
    return f"Day {day_of(clock)}, {'night' if night(clock) else 'day'}"


def night_sight_default(sight: int) -> int:
    """A map's `night_sight` when it gives none: half its `sight`, rounded down, at least 1 (never above `sight`)."""
    return min(sight, max(1, sight // HALF_DAYS))


def sight_now(m: dict, clock: int) -> int:
    """How far the party sees on map `m` (load_world()'s) at `clock`: its `night_sight` at night on a half-day map.

    A long-turn map has no night of its own (a turn of days keeps the clock's half): it always uses its `sight`.
    """
    if night(clock) and RS.short_turn(m["turn"]):
        return m.get("night_sight", night_sight_default(m["sight"]))
    return m["sight"]


def half_crossed(before: int, after: int) -> str | None:
    """The half of the day a short turn from `before` to `after` crosses into ("night" or "day"), or None."""
    then, now = RS.time_of(before), RS.time_of(after)
    return now if then != now else None


# ---------------------------------------------------------------------------- the state


def opening(world: dict, fighters: list[dict], setting: str) -> dict:
    """The state a chronicle starts from: the party at the world's start, the cells around it seen, the clock at 0."""
    start = world["start"]
    m = world["maps"][start["map"]]
    grid = grid_of(world, start["map"])
    seen = seen_around(grid, [start["at"]], sight_now(m, 0))
    out = {
        "version": STATE_VERSION,
        "seq": 0,
        "world": world["stem"],
        "setting": setting,
        "fighters": fighters,
        "party": [f["id"] for f in fighters],
        "status": {},
        "dead": [],
        "at": {"map": start["map"], "cell": list(start["at"])},
        "clock": 0,
        "seen": {start["map"]: sorted([list(c) for c in seen])},
        "done": [],
        "history": [],
        "current": None,
        "over": False,
        "short_rest": True,
        "pending": None,
        "places": {},
        **({"groups": {start["map"]: RM.start_tokens(grid, m["groups"])}} if m.get("groups") else {}),
        "flags": [],
        "npcs": {},
        "arcs": {},
    }
    AR.apply_started(out, world, [AR.start_record(world, a) for a in AR.begun(world)])
    return out


def living(state: dict) -> list[str]:
    """The party fighters still in the chronicle (not dead), in party order."""
    return [f for f in state["party"] if f not in state["dead"]]


def entry_at(state: dict, world: dict) -> dict | None:
    """The entry of the party's map whose zone the party stands in, or None."""
    m = world["maps"].get(state["at"]["map"])
    if m is None:
        return None
    return next((e for e in m["entries"] if in_zone(state["at"]["cell"], e["zone"])), None)


def road_end(state: dict, road: dict) -> int | None:
    """The end of `road` the party stands in (0 or 1), or None."""
    mid, cell = state["at"]["map"], state["at"]["cell"]
    return next((k for k, e in enumerate(road["ends"]) if e["map"] == mid and in_zone(cell, e["zone"])), None)


def road_at(state: dict, world: dict) -> tuple[dict, int] | None:
    """The road whose end on the party's map holds the party, and that end's index (0 or 1), or None."""
    for r in world.get("roads", {}).values():
        if (k := road_end(state, r)) is not None:
            return r, k
    return None


def _see(state: dict, mid: str, cells: Iterable[tuple[int, int]]) -> None:
    """Add `cells` to what the party has seen of map `mid` (in place, on a state being made)."""
    have = {cell_of(c) for c in state["seen"].get(mid, [])}
    have |= set(cells)
    state["seen"][mid] = sorted([list(c) for c in have])


def _arrive(state: dict, world: dict, mid: str) -> None:
    """The party on map `mid` (in place, on a state being made): its groups' tokens made on the first arrival."""
    groups = groups_of(world, mid)
    if groups and mid not in (state.get("groups") or {}):
        state.setdefault("groups", {})[mid] = RM.start_tokens(grid_of(world, mid), groups)


see, arrive = _see, _arrive  # the DM's commands see and arrive as the party's do (engine/dm.py)


def seen_of(state: dict, mid: str) -> set[tuple[int, int]]:
    """The cells of map `mid` the party has seen."""
    return {cell_of(c) for c in state["seen"].get(mid, [])}


def place_done(state: dict, place: dict) -> str | None:
    """Why a place can't be entered again (its done text), or None."""
    if place["id"] in state["done"] and not place.get("peace"):
        return place.get("done_text") or DONE_TEXT
    return None


def why_not(state: dict, world: dict, command: dict, pace: int | None = None) -> str | None:  # noqa: PLR0911  a dispatch
    """Why `command` can't be applied to `state` in `world` (None: it can).

    `pace` is the party's (needed for a move: pace_of()); `move {to}`, `enter {entry}`, `leave`, `place_result`,
    `reconcile` (always legal: the DM's fix).
    """
    op = command.get("op")
    if op == RECONCILE:
        return None
    if op in DMC.OPS:
        return DMC.why_not(state, world, command)
    if op == PLACE_RESULT or op in PEACE_OPS or (op == TRADE and state["current"] is not None):
        why = _place_op_problem(state, op)
        return why if why is not None or op != HAGGLE else _haggle_problem(state, world, command)
    if state["over"]:
        return OVER_TEXT
    if state["current"] is not None:
        return IN_PLACE
    mid = state["at"]["map"]
    if mid not in world["maps"]:
        return f"the party's map {mid!r} is gone"
    checks = {
        MOVE: lambda: _move_problem(grid_of(world, mid), state["at"]["cell"], command.get("to"), pace),
        ENTER: lambda: _enter_problem(state, world, command.get("entry")),
        LEAVE: lambda: _leave_problem(state, world),
        ROAD: lambda: _road_problem(state, world, command.get("road")),
        WAIT: lambda: None,
        SLEEP: lambda: None if RS.short_turn(world["maps"][mid]["turn"]) else LONG_SLEEP,
        USE: lambda: _use_problem(state, command),
        TRADE: lambda: _trade_problem(state, command),
    }
    check = checks.get(op)
    return check() if check is not None else f"unknown command {op!r}"


def _place_op_problem(state: dict, op: str) -> str | None:
    """why_not() for a place's result and a peaceful visit's entries: a place (a peaceful one) in progress."""
    cur = state["current"]
    if op == PLACE_RESULT:
        return None if cur is not None else "no place is in progress"
    return None if cur is not None and cur.get("peace") else "no peaceful place is in progress"


def _haggle_problem(state: dict, world: dict, command: dict) -> str | None:
    """why_not() for a haggle: a shopkeeper of the world, by a living party fighter, once per visit."""
    npc = NP.by_id(world).get(command.get("npc"))
    if npc is None or not npc.get("shop"):
        return "only a shopkeeper haggles"
    if command.get("fighter") not in living(state):
        return "only a living party fighter can do that"
    if npc["id"] in (state["current"].get("haggled") or {}):
        return f"{NP.pronoun(npc)} {NO_HAGGLE}"
    return None


def _use_problem(state: dict, command: dict) -> str | None:
    """why_not() for a use, as far as the state says (the rules' own refusal comes from Chronicle.plan())."""
    alive = living(state)
    if command.get("actor") not in alive:
        return "only a living party fighter can do that"
    if command.get("target") not in alive:
        return "only on a living party fighter"
    if not isinstance(command.get("action"), str):
        return "a use needs an action"
    return None


def _trade_problem(state: dict, command: dict) -> str | None:
    """why_not() for a trade on the world map: between two living party fighters, their statuses after it given."""
    alive = living(state)
    fighter, partner = command.get("fighter"), command.get("partner")
    if fighter not in alive or partner not in alive:
        return "only living party fighters trade on the map"
    if fighter == partner:
        return "a fighter can't trade with themselves"
    if set(command.get("statuses") or {}) != {fighter, partner}:
        return "a trade needs both statuses after it"
    return None


def _leave_problem(state: dict, world: dict) -> str | None:
    """why_not() for a leave."""
    mid = state["at"]["map"]
    if not exit_cell(grid_of(world, mid), state["at"]["cell"]):
        return "not on an exit: stand on one to leave"
    if parent_cell(world, mid) is None:
        return "this is the world's first map: there is nowhere above it"
    return None


def _move_problem(grid: dict, here: Sequence[int], to: object, pace: int | None) -> str | None:
    """why_not() for a move."""
    if not (isinstance(to, list | tuple) and len(to) == S.XY):
        return "a move needs a cell"
    if cell_of(to) == cell_of(here):
        return "the party is there already"
    if not standable(grid, to):
        return f"{to[0]},{to[1]} is not a cell to stand on"
    found = cheapest(grid, here, to)
    if found is None:
        return "no way there"
    if pace is not None and found[0] > pace:
        return f"too far: {found[0]} steps, the party covers {pace}"
    return None


def _road_problem(state: dict, world: dict, rid: object) -> str | None:
    """why_not() for a road: the party in one of its ends, the other end's map there with its `arrive` to stand on."""
    road = world.get("roads", {}).get(rid) if isinstance(rid, str) else None
    if road is None:
        return f"no road {rid!r}"
    k = road_end(state, road)
    if k is None:
        return f"not at {road['name']}: stand at one of its ends"
    far = road["ends"][1 - k]
    if far["map"] not in world["maps"] or not standable(grid_of(world, far["map"]), far["arrive"]):
        return f"{road['name']} leads nowhere to stand"
    return None


def _enter_problem(state: dict, world: dict, eid: object) -> str | None:
    """why_not() for an enter."""
    found = world["entries"].get(eid) if isinstance(eid, str) else None
    if found is None or found[0] != state["at"]["map"]:
        return f"no entry {eid!r} on this map"
    _, e = found
    if not in_zone(state["at"]["cell"], e["zone"]):
        return f"not at {e['name']}: stand in its zone"
    if "place" in e["to"]:
        if AR.would_play(state, world, e["to"]["place"]) is not None:  # an arc's step: even at a done place
            return None
        return place_done(state, world["places"][e["to"]["place"]])
    if arrival(world, e) is None:
        return f"{e['name']} leads to a map with no cell to stand on"
    return None


def apply(state: dict, world: dict, entry: dict) -> dict:
    """The state after `entry` (an entry of the log, or a command checked by why_not()): a new dict.

    No check is made (a replay applies what was legal when it was written); what the world no longer has is skipped,
    and the load check (reconcile()) says so afterwards.
    """
    s = copy.deepcopy(state)
    s["seq"] = entry.get("seq", s["seq"] + 1)
    op = entry["op"]
    if op in (MOVE, WAIT, ROAD, SLEEP):
        _apply_turn(s, world, entry)
    elif op in (USE, TRADE):  # a trade in a peaceful place has no statuses: its fight's entry holds them
        s["status"].update(copy.deepcopy(entry.get("statuses") or {}))
    elif op == ENTER:
        _apply_enter(s, world, entry)
    elif op == LEAVE:
        found = parent_cell(world, s["at"]["map"])
        if found is not None:
            s["at"] = {"map": found[0], "cell": list(found[1])}
            _arrive(s, world, found[0])
    elif op == PLACE_RESULT:
        _apply_result(s, world, entry)
    elif op == CALM:
        _keep_facts(s, entry)
    elif op in (TALK, HAGGLE):
        _apply_talk(s, entry)
    elif op == LEAVE_PLACE:
        _apply_leave_place(s, entry)
    elif op == RECONCILE:
        for key, value in entry.get("changes", {}).items():
            s[key] = copy.deepcopy(value)
    elif op in DMC.OPS:
        DMC.apply(s, world, entry)
    _apply_arcs(s, world, entry)
    return s


def _apply_arcs(s: dict, world: dict, entry: dict) -> None:
    """apply() of what an entry recorded for the arcs: those it started (an enter's: before its place), then `late`."""
    if entry["op"] != ENTER and entry.get("started"):
        AR.apply_started(s, world, entry["started"])
    if entry["op"] == TALK:
        AR.apply_started(s, world, [r for r in entry.get("effects") or [] if r.get("effect") == DL.START_ARC])
    if entry.get("late"):
        AR.apply_late(s, entry["late"])


def _apply_turn(s: dict, world: dict, entry: dict) -> None:
    """apply() of a move, a wait, a road or a sleep: the map's group tokens after it, the turn, then what came of it.

    A group met begins its fight; else a long turn's encounter or sleep (_after_turn()), a sleep's (_apply_sleep()).
    """
    op = entry["op"]
    before = s["clock"]
    if op != ROAD and entry.get("groups") is not None:  # the map's tokens after the command
        s.setdefault("groups", {})[s["at"]["map"]] = copy.deepcopy(entry["groups"])
    if op != SLEEP:
        {MOVE: _apply_move, WAIT: _apply_wait, ROAD: _apply_road}[op](s, world, entry)
    if entry.get("met"):
        _begin_met(s, entry["met"])
    elif op == SLEEP:
        _apply_sleep(s, entry)
    else:
        _after_turn(s, entry)
    if (s.get("current") or {}).get("kind") == ENCOUNTER:  # begun now: the clock its command began at (save-games)
        s["current"]["clock_before"] = before


def _apply_move(s: dict, world: dict, entry: dict) -> None:
    """apply() of a move: the party on `to` (or where it stopped), the clock on by the map's turn, the way seen."""
    mid = s["at"]["map"]
    m = world["maps"].get(mid)
    to = cell_of(entry.get("stop") or entry["to"])
    if m is None:
        s["at"]["cell"] = list(to)
        return
    grid = grid_of(world, mid)
    found = cheapest(grid, s["at"]["cell"], to)
    path = found[1] if found is not None else [to]
    s["at"]["cell"] = list(to)
    sight = sight_now(m, s["clock"])  # a move is made in the half it starts in
    s["clock"] += m["turn"]
    _see(s, mid, seen_around(grid, path, sight))


def _apply_road(s: dict, world: dict, entry: dict) -> None:
    """apply() of a road: the party at the far end's `arrive`, the clock on by the road's turn, the cells around seen.

    The end left by is the entry's `from` (else the one the party stands in); a road gone, or its far map, is skipped.
    A long crossing's encounter or sleep follows in apply() (_after_turn()).
    """
    road = world.get("roads", {}).get(entry.get("road"))
    if road is None:
        return
    k = entry.get("from")
    if k is None:
        k = road_end(s, road)
    if k not in (0, 1):
        return
    far = road["ends"][1 - k]
    if far["map"] not in world["maps"]:
        return
    cell = cell_of(far["arrive"])
    s["at"] = {"map": far["map"], "cell": list(cell)}
    s["clock"] += road["turn"]
    _arrive(s, world, far["map"])
    sight = sight_now(world["maps"][far["map"]], s["clock"])  # the arrival: the clock as the party lands
    _see(s, far["map"], seen_around(grid_of(world, far["map"]), [cell], sight))


def _apply_wait(s: dict, world: dict, entry: dict) -> None:
    """apply() of a wait: the clock on by the map's turn; the short rest's statuses when it gave one."""
    m = world["maps"].get(s["at"]["map"])
    s["clock"] += m["turn"] if m is not None else 1
    if entry.get("short_rest"):
        s["status"].update(copy.deepcopy(entry.get("statuses") or {}))
        s["short_rest"] = False


def _after_turn(s: dict, entry: dict) -> None:
    """A long turn's end (an entry with `encounter`): its encounter begun, else the nights' sleep (its statuses)."""
    if "encounter" not in entry:  # a short turn (or an entry written before rest-and-risk): nothing more
        return
    if entry["encounter"]:
        _begin_encounter(s, entry["encounter"], "turn")
        return
    s["status"].update(copy.deepcopy(entry.get("statuses") or {}))
    s["short_rest"] = True


def _apply_sleep(s: dict, entry: dict) -> None:
    """apply() of a sleep: the encounter it met begun (the sleep owed), else slept: statuses, short rest, the clock."""
    if entry.get("encounter"):
        _begin_encounter(s, entry["encounter"], "sleep")
        return
    s["status"].update(copy.deepcopy(entry.get("statuses") or {}))
    s["short_rest"] = True
    s["clock"] = RS.next_day_half(s["clock"])


def _begin_encounter(s: dict, enc: dict, kind: str | None) -> None:
    """An encounter's fight as the place in progress (kind `encounter`), and the rest it owes in `pending`.

    It is `night` (its fight dark) when it comes at night, but for a long turn's: a long-turn map has no night.
    """
    s["current"] = {
        "kind": ENCOUNTER,
        "place": None,
        "name": enc.get("scenario_name") or ENCOUNTER,
        "side": enc["side"],
        "folder": f"encounter{len(s['history']) + 1}",
        "fighters": list(enc["cells"]),
        "scenario": enc["scenario"],
        "cells": copy.deepcopy(enc["cells"]),
        "area": enc.get("area"),
        **({"night": True} if enc.get("when") == RS.NIGHT and kind != "turn" else {}),
    }
    s["pending"] = {"kind": kind, "encounter": copy.deepcopy(enc)}


begin_encounter = _begin_encounter  # a DM's spawn begins its encounter as a sleep's does (engine/dm.py)


def _begin_met(s: dict, met: dict) -> None:
    """A group met: its fight as an encounter naming the token (`group`), the rest it owes (`met.rest`) when any.

    The place in progress keeps the map, the token and the cell the command began on (`back`): the result reads them.
    """
    _begin_encounter(s, met["encounter"], met.get("rest"))
    s["current"] |= {"group": met["token"], "map": s["at"]["map"], "back": list(met["back"]), "met": met["name"]}
    if met.get("rest") is None:  # a short turn owes no rest
        s["pending"] = None


def _apply_talk(s: dict, entry: dict) -> None:
    """apply() of a talk (its effects' results that are the chronicle's: flags, cells seen, who joined) or a haggle."""
    if entry["op"] == HAGGLE:
        if s["current"] is not None:
            s["current"].setdefault("haggled", {})[entry["npc"]] = bool(entry.get("met_dc"))
        return
    for r in entry.get("effects") or []:
        kind = r.get("effect")
        if kind == DL.SET_FLAG and r["flag"] not in s.setdefault("flags", []):
            s["flags"].append(r["flag"])
        elif kind == DL.REVEAL_PLACE:
            for seen in r.get("seen") or []:
                _see(s, seen["map"], [cell_of(c) for c in seen["cells"]])
        elif kind == DL.JOIN:
            rec = copy.deepcopy(r["fighter"])
            if rec["id"] not in s["party"]:
                s["fighters"].append(rec)
                s["party"].append(rec["id"])
            if s["current"] is not None and rec["id"] not in s["current"]["fighters"]:
                s["current"]["fighters"].append(rec["id"])
            s.setdefault("npcs", {}).setdefault(r["npc"], {})["fate"] = NP.JOINED
            s["npcs"][r["npc"]].pop("carry", None)


def _restock(s: dict, world: dict, place: str) -> None:
    """The shops at home in `place` on entering it: restocked on a later day than the last (lazily), the day kept."""
    today = day_of(s["clock"])
    for npc in NP.present(NP.overlaid(world, s), s, place):
        if not npc.get("shop"):
            continue
        rec = s.setdefault("npcs", {}).setdefault(npc["id"], {})
        last = (rec.get("shop") or {}).get("day")
        if last is not None and last < today and rec.get("carry") is not None:
            rec["carry"] = NP.restocked(rec["carry"], npc["shop"])
        rec["shop"] = {"day": today}


def _apply_enter(s: dict, world: dict, entry: dict) -> None:
    """apply() of an enter: down to the child map, or into a place (its fight folder and fighters set)."""
    found = world["entries"].get(entry["entry"])
    if found is None:
        return
    _, e = found
    if "map" in e["to"]:
        child = e["to"]["map"]
        if child not in world["maps"] or (cell := arrival(world, e)) is None:
            return
        s["at"] = {"map": child, "cell": list(cell)}
        _see(s, child, seen_around(grid_of(world, child), [cell], sight_now(world["maps"][child], s["clock"])))
        _arrive(s, world, child)
        return
    place = world["places"].get(e["to"]["place"])
    if place is None:
        return
    AR.apply_started(s, world, entry.get("started") or [])
    if entry.get("arc"):
        _enter_step(s, world, entry, place)
        return
    s["current"] = {
        "place": place["id"],
        "name": place["name"],
        "side": place["side"],
        "folder": f"place{len(s['history']) + 1}_{place['id']}",
        "fighters": list(entry.get("fighters", [])),
        **({"peace": True} if entry.get("peace", place.get("peace")) else {}),
        **({"night": True} if night(s["clock"]) else {}),  # a visit is all night or all day: the clock stands still
    }
    _restock(s, world, place["id"])


def _enter_step(s: dict, world: dict, entry: dict, place: dict) -> None:
    """apply() of an enter that plays an arc's step at `place`: the step's fight as the place in progress.

    A straight fight (never in peace) with the step's scenario and side; the place's own facts are not touched.
    """
    step = AR.step_of(AR.arc_of(world, entry["arc"]), entry["step"])
    if step is None:
        return
    s["current"] = {
        "place": place["id"],
        "name": place["name"],
        "side": step["side"],
        "folder": f"place{len(s['history']) + 1}_{place['id']}",
        "fighters": list(entry.get("fighters", [])),
        "arc": entry["arc"],
        "step": entry["step"],
        "scenario": step["scenario"],
    }


def _apply_result(s: dict, world: dict, entry: dict) -> None:
    """apply() of a place's result: the party settled, the history, the place done after a win, the end."""
    cur = s["current"]
    if cur is None:
        return
    result = C.step_result(entry["outcome"], cur["side"])
    _settle_party(s, cur["fighters"], entry.get("statuses", {}))
    _keep_facts(s, entry)
    place = world["places"].get(cur["place"], {}) if cur["place"] is not None else {}
    text = place.get("win_text" if result == WIN else "lose_text") or entry["outcome"].get("text") or ""
    if cur.get("arc"):  # an arc's step: its own texts; the place itself is untouched (never done by it)
        text = entry.get("text") or entry["outcome"].get("text") or ""
        place = {"once": False}
    s["history"].append(
        {
            "place": cur["place"],
            "name": cur["name"],
            "folder": cur["folder"],
            "result": result,
            "text": text,
            "clock": s["clock"],
            "fighters": list(cur["fighters"]),
            **({"kind": ENCOUNTER} if cur.get("kind") == ENCOUNTER else {}),
            **({"group": cur["group"]} if cur.get("group") else {}),
            **({"arc": cur["arc"], "step": cur["step"]} if cur.get("arc") else {}),
        }
    )
    never = cur.get("peace") or place.get("peace")  # a peaceful place is never done
    if (
        cur["place"] is not None
        and result == WIN
        and place.get("once", True)
        and not never
        and cur["place"] not in s["done"]
    ):
        s["done"].append(cur["place"])
    s["current"] = None
    if cur.get("arc") and entry.get("arc") == cur["arc"]:
        AR.apply_step(s, entry, cur["place"])
    if cur.get("group"):
        _group_result(s, cur, result)
    if cur.get("kind") == ENCOUNTER:
        _owed_rest(s, result)
    if not living(s):
        s["over"] = True


def _group_result(s: dict, cur: dict, result: str) -> None:
    """After a group's fight: a win beats the token (`beaten` the clock); else, someone alive, the token is sated.

    A party driven back stands again on the cell its command began on.
    """
    token = tokens_of(s, cur["map"]).get(cur["group"])
    if result == WIN:
        if token is not None:
            token.update(state=RM.BEATEN, beaten=s["clock"])
        return
    if not living(s):
        return
    if token is not None:
        token["state"] = RM.SATED
    if s["at"]["map"] == cur["map"]:
        s["at"]["cell"] = list(cur["back"])


def _settle_party(s: dict, fighters: Iterable[str], statuses: dict) -> None:
    """The party's statuses from a place: the dead marked dead, the others settled (settle())."""
    for fid in fighters:
        st = statuses.get(fid)
        if st is None:
            continue
        if R.dead_status(st):
            s["status"][fid] = copy.deepcopy(st)
            if fid not in s["dead"]:
                s["dead"].append(fid)
        else:
            s["status"][fid] = settle(st)


def _keep_facts(s: dict, entry: dict) -> None:
    """A place's facts kept: its own (an entry's `facts`, under the place in progress), the NPCs' (`npcs`, by id)."""
    cur = s["current"]
    if entry.get("facts") is not None and cur is not None and cur.get("place") is not None:
        s.setdefault("places", {})[cur["place"]] = copy.deepcopy(entry["facts"])
    for nid, rec in (entry.get("npcs") or {}).items():
        s.setdefault("npcs", {})[nid] = copy.deepcopy(rec)


def _apply_leave_place(s: dict, entry: dict) -> None:
    """apply() of a leave_place: the party settled, the facts kept, the place over (never done)."""
    cur = s["current"]
    if cur is None:
        return
    _settle_party(s, cur["fighters"], entry.get("statuses", {}))
    _keep_facts(s, entry)
    s["current"] = None
    if not living(s):
        s["over"] = True


def _owed_rest(s: dict, result: str) -> None:
    """After an encounter's fight: the rest it interrupted (a win), or a rough night; `pending` cleared."""
    owed = s.get("pending") or {}
    s["pending"] = None
    kind = owed.get("kind")
    if result == WIN and kind is not None:
        for fid in living(s):
            if fid in s["status"]:
                s["status"][fid] = RS.slept(s["status"][fid])
        s["short_rest"] = True
    if kind == "sleep":
        s["clock"] = RS.next_day_half(s["clock"])


def settle(status: dict) -> dict:
    """What a fighter keeps from a place: HP, knockdowns and `wounded` as they ended, the held object and the pack.

    Full stamina, no other condition, no position (nothing heals: resting is the rest change's).
    """
    s = copy.deepcopy(status)
    s["stamina"] = s.get("max_stamina", s.get("stamina", 0))
    wounded = s.get("conditions", {}).get(T.KEPT_WOUND)
    s["conditions"] = {T.KEPT_WOUND: wounded} if wounded is not None and s.get("knockdowns") else {}
    s["low_hp_checked"] = False
    for key in T.RESET_KEYS:
        s.pop(key, None)
    RIPS.lift(s)
    return R.drop_grapple_keys(s)


# ---------------------------------------------------------------------------- the load check


def reconcile(state: dict, world: dict, sheet_ok: dict[str, bool] | None = None) -> tuple[dict, list[str]]:
    """The fixes a state needs against the world as it is now ({state key: new value}), and the warnings.

    The party's map gone: the start; its cell no longer to stand on: the nearest one; the place in progress gone:
    dropped; a done place gone: dropped from `done`; seen cells of a map gone, or outside a map now smaller: dropped
    (no warning). `sheet_ok` ({fighter: their sheet is there}): a missing one is a warning (no fix).
    """
    changes: dict = {}
    warnings: list[str] = []
    at = state["at"]
    if at["map"] not in world["maps"]:
        start = world["start"]
        changes["at"] = {"map": start["map"], "cell": list(start["at"])}
        warnings.append(f"the party's map {at['map']!r} is gone: back at the start")
    else:
        grid = grid_of(world, at["map"])
        if not standable(grid, at["cell"]):
            cell = nearest_standable(grid, at["cell"]) or cell_of(world["start"]["at"])
            changes["at"] = {"map": at["map"], "cell": list(cell)}
            x, y = at["cell"]
            warnings.append(f"the party's cell {x},{y} on {at['map']!r} is blocked: moved to {cell[0]},{cell[1]}")
    cur = state["current"]
    if cur is not None and cur.get("kind") != ENCOUNTER and cur["place"] not in world["places"]:
        changes["current"] = None
        warnings.append(f"the place {cur['place']!r} is gone: its fight is dropped")
    gone = [p for p in state["done"] if p not in world["places"]]
    if gone:
        changes["done"] = [p for p in state["done"] if p in world["places"]]
        warnings += [f"done place {p!r} no longer exists" for p in gone]
    seen = {}
    for mid, cells in state["seen"].items():
        if mid not in world["maps"]:
            continue
        grid = grid_of(world, mid)
        seen[mid] = [c for c in cells if 0 <= c[0] < grid["w"] and 0 <= c[1] < grid["h"]]
    if seen != state["seen"]:
        changes["seen"] = seen
    places, notes = _reconcile_places(state.get("places") or {}, world)
    if notes:
        changes["places"] = places
        warnings += notes
    groups, notes = _reconcile_groups(state, world)
    if notes:
        changes["groups"] = groups
        warnings += notes
    known = NP.by_id(world)
    if gone := [n for n in state.get("npcs") or {} if n not in known]:
        changes["npcs"] = {n: v for n, v in state["npcs"].items() if n in known}
        warnings += [f"no NPC {n!r} in the world any more: what became of them is forgotten" for n in gone]
    arcs, notes = AR.reconcile(state, world)
    if arcs is not None:
        changes["arcs"] = arcs
    warnings += notes
    names = {f["id"]: f["name"] for f in state["fighters"]}
    warnings += [f"{names.get(fid, fid)}'s sheet is missing" for fid, ok in (sheet_ok or {}).items() if not ok]
    return changes, warnings


def _reconcile_places(places: dict, world: dict) -> tuple[dict, list[str]]:
    """The load check of the peaceful places' facts: (the facts kept, the warnings).

    The facts of a place the world no longer has are dropped; preset ids its scenario no longer has are dropped; a
    ground saved on another map than the scenario's is dropped (the scenario's own objects come back).
    """
    out: dict = {}
    notes: list[str] = []
    for pid, facts in places.items():
        place = world["places"].get(pid)
        if place is None:
            notes.append(f"the place {pid!r} is gone: what it remembered is dropped")
            continue
        try:
            sc = R.load_scenario(place["scenario"])
        except SystemExit, OSError, ValueError:
            out[pid] = facts
            continue
        replaced = {n["home"].get("preset") for n in NP.at_home(world, pid)} - {None}
        ids = set(PC.presets(sc)) - replaced
        kept = copy.deepcopy(facts)
        for key in ("dead", "gone", "hostile"):
            unknown = [p for p in kept.get(key) or [] if p not in ids]
            if unknown:
                kept[key] = [p for p in kept[key] if p in ids]
                notes += [
                    f"{pid}: preset {p!r} is an NPC's now: forgotten"
                    if p in replaced
                    else f"{pid}: no preset {p!r} in its scenario any more: forgotten"
                    for p in unknown
                ]
        if gone := [p for p in kept.get("packs") or {} if p not in ids]:
            kept["packs"] = {p: v for p, v in kept["packs"].items() if p in ids}
            notes += [f"{pid}: no preset {p!r} in its scenario any more: what they carried is forgotten" for p in gone]
        saved = kept.get("map")
        if kept.get("ground") is not None and saved and Path(saved).resolve() != Path(sc["map_path"]).resolve():
            kept["ground"], kept["map"] = None, None
            notes.append(f"{pid}: its scenario is on another map now: the floor it remembered is dropped")
        out[pid] = kept
    return out, notes


def _reconcile_groups(state: dict, world: dict) -> tuple[dict, list[str]]:
    """The load check of the group tokens: (the tokens kept, the warnings).

    The tokens of a group gone (or of a map gone) are dropped; a group's extra tokens (a smaller `count`) too; a group
    on a map the party has seen gets its missing tokens at their start cells; a token whose cell isn't to stand on or
    outside its home moves to the nearest free one of its home (none: dropped). The token met by the encounter in
    progress is left alone.
    """
    out: dict = {}
    notes: list[str] = []
    kept = state.get("groups") or {}
    cur = state.get("current") or {}
    for mid in dict.fromkeys([*kept, *state["seen"]]):
        tokens, groups = copy.deepcopy(kept.get(mid) or {}), groups_of(world, mid)
        by_id = {g["id"]: g for g in groups}
        gone = list(dict.fromkeys(t["group"] for t in tokens.values() if t["group"] not in by_id))
        notes += [f"groups: {gid} is gone" for gid in gone]
        tokens = {tid: t for tid, t in tokens.items() if t["group"] in by_id}
        if not groups:
            if mid in kept and (tokens or gone):
                out[mid] = tokens
            continue
        grid = grid_of(world, mid)
        for g in groups:
            wanted = RM.token_ids(g)
            for tid in [t for t, tok in tokens.items() if tok["group"] == g["id"] and t not in wanted]:
                del tokens[tid]
                notes.append(f"groups: {tid} is gone (fewer tokens)")
            for tid in wanted:
                if tid in tokens and not (cur.get("group") == tid and cur.get("map") == mid):
                    notes += _token_home(grid, g, tid, tokens)
            missing = [t for t in wanted if t not in tokens]
            if missing and (mid in kept or mid in state["seen"]):
                taken = [RM.cell_of(t["cell"]) for t in tokens.values()]
                made = RM.start_tokens(grid, [g | {"count": len(wanted)}], taken)
                for tid in missing:
                    if tid in made:
                        tokens[tid] = made[tid]
                        x, y = made[tid]["cell"]
                        notes.append(f"groups: {tid} is new on {mid}: at {x},{y}")
        out[mid] = {tid: tokens[tid] for g in groups for tid in RM.token_ids(g) if tid in tokens}
    return out, notes


def _token_home(grid: dict, group: dict, tid: str, tokens: dict) -> list[str]:
    """_reconcile_groups(): token `tid` back in its home when its cell isn't to stand on or outside it (in place)."""
    cell = RM.cell_of(tokens[tid]["cell"])
    if RM.standable(grid, cell) and RM.in_home(cell, group["home"]):
        return []
    taken = {RM.cell_of(t["cell"]) for k, t in tokens.items() if k != tid}
    free = RM.free_home(grid, group, taken)
    if not free:
        del tokens[tid]
        return [f"groups: {tid} has no cell in its home: dropped"]
    to = min(free, key=lambda c: (RM.distance(c, cell), c[1], c[0]))
    tokens[tid]["cell"] = list(to)
    return [f"groups: {tid} is off its home: moved to {to[0]},{to[1]}"]


# ---------------------------------------------------------------------------- pace


def base_speed(sheet: dict) -> int:
    """A sheet's speed without conditions: its `speed`, else 2 + AGI // 3."""
    return sheet.get("speed") or 2 + sheet["stats"]["AGI"] // 3


def pace_of(speeds: Iterable[int]) -> int:
    """The party's pace: the average of its living fighters' base speeds, rounded half up, at least 1."""
    values = list(speeds)
    if not values:
        return 1
    return max(1, (2 * sum(values) + len(values)) // (2 * len(values)))


# ---------------------------------------------------------------------------- the log


def read_log(folder: Path) -> tuple[dict, list[dict]]:
    """A chronicle's log: (header, entries)."""
    path = folder / LOG_FILE
    try:
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    except OSError as e:
        msg = f"{path}: can't read the chronicle ({e})"
        raise SystemExit(msg) from e
    try:
        rows = [json.loads(ln) for ln in lines]
    except json.JSONDecodeError as e:
        msg = f"{path}: invalid JSON ({e})"
        raise SystemExit(msg) from e
    if not rows or not isinstance(rows[0], dict) or rows[0].get("format") != FORMAT:
        msg = f"{path}: not a chronicle's log"
        raise SystemExit(msg)
    rows = FN.located_tree(rows, folder)  # the paths as this machine finds them (save-repo: portable forms)
    return rows[0], rows[1:]


def canonical(row: dict, folder: Path) -> dict:
    """A log row as read_log() gives it back once written (its paths through portable() then located())."""
    return FN.located_tree(FN.portable_tree(row, folder), folder)  # type: ignore[return-value]


@contextlib.contextmanager
def locked(folder: Path) -> Iterator[None]:
    """The chronicle's lock for the block: `chronicle.lock` made exclusively, removed after (a stale one is broken)."""
    lock = folder / LOCK_FILE
    waited = 0.0
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            with contextlib.suppress(OSError):
                if time.time() - lock.stat().st_mtime > LOCK_STALE:
                    lock.unlink()
                    continue
            if waited >= LOCK_WAIT:
                msg = f"{lock}: another writer holds the chronicle"
                raise SystemExit(msg) from None
            time.sleep(LOCK_POLL)
            waited += LOCK_POLL
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        with contextlib.suppress(OSError):
            lock.unlink()


def _line(row: dict, folder: Path) -> str:
    """One line of the log of the chronicle in `folder`, its paths portable (FN.portable())."""
    return json.dumps(FN.portable_tree(row, folder), ensure_ascii=False) + "\n"


class Chronicle(T.RunState):
    """A chronicle in its folder: the log, the state folded from it, who controls whom, the world it plays.

    `header` (the log's first line), `state` (the facts: opening() then apply() of every entry), `entries`,
    `control` ({fighter: "ai" | "player"}, kept in the state file only: not a fact of the story), `warnings` (the load
    check's, shown once by the world screen).
    """

    STATE_FILE = STATE_FILE

    def __init__(self, folder: str | Path, world: dict, header: dict, entries: list[dict]) -> None:
        """A chronicle of `world` in `folder` with its log's `header` and `entries`, its state replayed."""
        self.folder = Path(folder)
        self.world = world
        self.header = header
        self.entries: list[dict] = []
        self.state = copy.deepcopy(header["opening"])
        self.control: dict[str, str] = {f["id"]: T.PLAYER for f in self.state["fighters"]}
        self.warnings: list[str] = []
        self.dice: D.Dice | None = None  # the dice of the next commands (tests script them); None: the seed's
        self.rewound = False  # refresh() found the log rewound elsewhere (an undo, a load): the screen says so
        for e in entries:
            self.entries.append(e)
            self.state = apply(self.state, world, e)

    # ------------------------------------------------------------------ files
    @classmethod
    def start(
        cls,
        folder: str | Path,
        world: dict,
        picks: Iterable[dict],
        *,
        seed: int | None = None,
        setting: str | None = None,
    ) -> Chronicle:
        """A new chronicle of `world` in `folder` with the party `picks` (campaign.entry()s), written."""
        folder = Path(folder)
        people: list[dict] = []
        for p in picks:
            name = B.numbered([*(f["name"] for f in people), p["name"]])[-1]
            f = {"name": name, "sheet": p.get("sheet"), "creature": p.get("creature")}
            f["id"] = T.fighter_id(f)
            people.append(f)
        setting = setting or SET.active_id()
        header = {
            "format": FORMAT,
            "version": STATE_VERSION,
            "world": world["stem"],
            "world_path": world["path"],
            "world_name": world["name"],
            "setting": setting,
            "seed": random.randrange(SEED_MAX) if seed is None else seed,
            "party": [{"name": f["name"], "sheet": f["sheet"], "creature": f["creature"]} for f in people],
            "opening": opening(world, people, setting),
        }
        folder.mkdir(parents=True, exist_ok=True)
        (folder / LOG_FILE).write_text(_line(header, folder), encoding="utf-8")
        header = canonical(header, folder)  # as a reload reads it, so refresh() sees the same header
        chron = cls(folder, world, header, [])
        chron.save()
        return chron

    @classmethod
    def load(cls, folder: str | Path, world: dict | None = None) -> Chronicle:
        """The chronicle in `folder`: the log replayed on the world as it is now, then the load check.

        `world` (load_world()'s) is found from the header when None: its file, else by its uuid stem in R.WORLDS_PATH.
        A world that fails its lint, or a log that can't be read, is a SystemExit and nothing is written. Each fix of
        the load check is one `reconcile` entry by the DM; its warnings are in `warnings`.
        """
        folder = Path(folder)
        header, entries = read_log(folder)
        if world is None:
            world = load_world(world_file(header))
        chron = cls.from_disk(folder, world, header, entries)
        for f in chron.state["fighters"]:
            if f.get("sheet") and not Path(f["sheet"]).is_file():  # moved since: found again by its uuid name
                f["sheet"] = str(FN.find_moved(f["sheet"], R.FIGHTERS_PATH) or f["sheet"])
        changes, warnings = reconcile(chron.state, world, chron.sheets_found())
        if changes:
            chron.write({"op": RECONCILE, "by": DM, "changes": changes, "notes": warnings, "rolls": []})
        else:
            chron.save()
        chron.warnings = warnings
        return chron

    @classmethod
    def from_disk(cls, folder: Path, world: dict, header: dict, entries: list[dict]) -> Chronicle:
        """The chronicle as its files hold it: the state file trusted when it matches the log, the rest replayed."""
        saved = _saved_state(folder, entries)
        if saved is None:
            chron = cls(folder, world, header, entries)
        else:  # the facts as written: only the entries past them are applied (a world edit can't rewrite the past)
            chron = cls(folder, world, header, [])
            chron.entries, chron.state = list(entries[: saved["seq"]]), saved
            for e in entries[saved["seq"] :]:
                chron.entries.append(e)
                chron.state = apply(chron.state, world, e)
        chron.control |= chron.saved_control()
        return chron

    def world_path(self) -> Path:
        """The world file this chronicle plays (world_file() of its header)."""
        return world_file(self.header)

    def world_stamp(self) -> float:
        """When the world file was last written (0 when it can't be read): an edit during play changes it."""
        try:
            return self.world_path().stat().st_mtime
        except OSError, SystemExit:
            return 0.0

    def reload_world(self) -> list[str]:
        """The world file read again (the DM edited it during play), then the load check, as a load runs it.

        Its fixes are one `reconcile` entry by the DM, its warnings kept in `warnings` and returned. A world that
        fails its lint is a SystemExit and nothing changes.
        """
        world = load_world(self.world_path())
        self.world = world
        self.refresh()
        while True:
            changes, warnings = reconcile(self.state, world, self.sheets_found())
            if not changes:
                break
            try:
                self.write({"op": RECONCILE, "by": DM, "changes": changes, "notes": warnings, "rolls": []})
                break
            except Race:
                self.refresh()
        self.warnings = warnings
        return warnings

    def saved_control(self) -> dict[str, str]:
        """Who controlled whom, as the state file last said ({} without one)."""
        try:
            data = json.loads((self.folder / STATE_FILE).read_text(encoding="utf-8"))
        except OSError, ValueError:
            return {}
        control = data.get("control") if isinstance(data, dict) else None
        return {k: v for k, v in (control or {}).items() if v in (T.AI, T.PLAYER)}

    def sheets_found(self) -> dict[str, bool]:
        """{fighter: their sheet (or creature) can be loaded} for every living party fighter."""
        out = {}
        for fid in living(self.state):
            try:
                out[fid] = Path(self.sheet_for(fid)).is_file()
            except OSError, ValueError, KeyError, SystemExit:
                out[fid] = False
        return out

    def to_json(self) -> dict:
        """The state file: the facts and who controls whom."""
        return {**self.state, "control": self.control}

    def save(self) -> None:
        """Write the state file atomically, with the chronicle's own setting."""
        self.folder.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.folder, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(FN.portable_tree(self.to_json(), self.folder), fh, indent=2, ensure_ascii=False)
        Path(tmp).replace(self.folder / STATE_FILE)

    def fighter_records(self) -> list[dict]:
        """Every fighter of the chronicle: {id, name, sheet, creature}."""
        return self.state["fighters"]

    # ------------------------------------------------------------------ the log
    @property
    def seq(self) -> int:
        """The number of the last entry applied."""
        return self.state["seq"]

    def refresh(self) -> int:
        """Apply the entries another process appended since this one's `seq`; how many there were.

        A log rewound elsewhere (an undo, or a save loaded: a shorter log, other entries or another header) reopens
        the chronicle from its files (from_disk()) and sets `rewound`.
        """
        header, entries = read_log(self.folder)
        if len(entries) < len(self.entries) or entries[: len(self.entries)] != self.entries or header != self.header:
            fresh = Chronicle.from_disk(self.folder, self.world, header, entries)
            self.header, self.entries, self.state, self.control = (
                fresh.header,
                fresh.entries,
                fresh.state,
                fresh.control,
            )
            self.rewound = True
            return len(entries)
        new = entries[len(self.entries) :]
        for e in new:
            self.entries.append(e)
            self.state = apply(self.state, self.world, e)
        if new:
            self.save()
        return len(new)

    def write(self, entry: dict) -> dict:
        """Append `entry` as the next one (its `seq` set when it has none); the new state saved.

        Race when its `seq` isn't the next one on disk (another writer was first): nothing is written.
        """
        row = {"seq": self.seq + 1, **entry} if "seq" not in entry else dict(entry)
        if "rolls" not in row:
            row["rolls"] = []
        row |= self.arc_facts(row)
        with locked(self.folder):
            _, on_disk = read_log(self.folder)
            last = on_disk[-1]["seq"] if on_disk else 0
            if row["seq"] != last + 1 or last != self.seq:
                raise Race(row["seq"])
            with (self.folder / LOG_FILE).open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(_line(row, self.folder))
        row = canonical(row, self.folder)  # as the log reads back: refresh() and undo() compare them
        before = self.state
        self.entries.append(row)
        self.state = apply(self.state, self.world, row)
        self.save()
        self.autosave_after(before, row)
        return row

    def autosave_after(self, before: dict, row: dict) -> None:
        """The day's autosave when the entry `row` ended a command on a later day's day half (save-games).

        A command whose encounter is still to be fought autosaves when its result settles it, from the clock the
        command began at; the load check's (and a DM's) `reconcile` never autosaves, nor do undo and replay (they
        don't write()).
        """
        if row["op"] == RECONCILE or self.is_encounter():
            return
        start = before["clock"]
        cur = before.get("current") or {}
        if cur.get("kind") == ENCOUNTER:  # this entry settled the encounter its command met
            start = cur.get("clock_before", start)
        from fights.engine import saves as SV  # noqa: PLC0415  saves imports this module

        if SV.autosave_due(start, self.state["clock"]):
            SV.save(self.folder, SV.AUTO, world=self.world)

    def arc_facts(self, row: dict) -> dict:
        """What a new entry brings about for the world's arcs, as facts for it ({}: nothing).

        Before it applies: an `enter` into a place starts the arcs its hooks name and plays the arc step pending
        there (`started`, `arc`, `step`); a `place_result` of an arc's step records its result, flags, joins and way on
        (arcs.step_facts()). After it applies: the arcs whose flag hook is now set start (`started`), and when the
        entry moved the clock, the steps past their deadline are late (`late`).
        """
        state, world, out = self.state, self.world, {}
        if not AR.arcs_of(world):
            return out
        if row["op"] == ENTER and "arc" not in row:
            found = world["entries"].get(row.get("entry"))
            if found is not None and "place" in found[1]["to"]:
                out = AR.enter_facts(state, world, found[1]["to"]["place"])
        elif row["op"] == PLACE_RESULT and (state["current"] or {}).get("arc") and "go" not in row:
            statuses = row.get("statuses") or {}
            alive = [f for f in living(state) if not R.dead_status(statuses.get(f) or {})]
            cur = state["current"]
            out = AR.step_facts(state, world, cur, row["outcome"], fates=row.get("fates") or {}, living=len(alive))
        after = apply(state, world, row | out)
        hooked = AR.started_by_flags(after, world)
        if hooked:
            out["started"] = [*out.get("started", []), *(AR.start_record(world, a) for a in hooked)]
            after = apply(state, world, row | out)
        if after["clock"] > state["clock"] and (late := AR.late(after, world)):
            out["late"] = late
        return out

    def pace(self) -> int:
        """The party's pace (pace_of() over the living party's base speeds)."""
        speeds = []
        for fid in living(self.state):
            try:
                speeds.append(base_speed(json.loads(Path(self.sheet_for(fid)).read_text(encoding="utf-8"))))
            except OSError, ValueError, KeyError, SystemExit:
                continue
        return pace_of(speeds)

    def why_not(self, command: dict) -> str | None:
        """Why `command` can't be given now (None: it can), after picking up what others appended."""
        self.refresh()
        pace = self.pace() if command.get("op") == MOVE else None
        return why_not(self.state, self.world, command, pace)

    def do(self, command: dict, by: str = PLAYER) -> str | None:
        """Check `command` and append it (by `by`); the reason when it is refused (nothing appended).

        A command that rolls or rests is planned first (plan()): the entry carries what came of it and the rolls
        drawn. A lost race refreshes and checks the command again against the new state.
        """
        if command.get("op") in DMC.OPS and by != DM:
            return DMC.DM_ONLY
        while True:
            if (why := self.why_not(command)) is not None:
                return why
            row = {"op": command["op"], "by": by, **{k: v for k, v in command.items() if k != "op"}}
            rec = SS.RecordingDice(self.next_dice())
            try:
                facts = self.plan(command, rec)
            except Refused as e:
                return str(e)
            if facts:
                row |= facts
                row["rolls"] = rec.rolls
            try:
                self.write(row)
            except Race:
                continue
            return None

    def next_dice(self) -> D.Dice:
        """The dice of the next entry: the ones set on the chronicle, else the seed's for that entry's number."""
        if self.dice is not None:
            return self.dice
        return D.Dice(int(self.header.get("seed", 0)) * SEED_STEP + self.seq + 1)

    # ------------------------------------------------------------------ rest and encounters
    def plan(self, command: dict, dice: D.Dice) -> dict:  # noqa: PLR0911  one plan per kind of command
        """What a command that rests or rolls brings about, as facts for its entry ({}: nothing to add).

        A wait (the short rest's statuses), a sleep (the encounter roll, then the encounter or the slept statuses), a
        move or a wait on a long-turn map (the same, against the average risk of the cells stood on), a use (the
        statuses the rules give). Refused with the rules' reason for a use they refuse.
        """
        op = command["op"]
        if op in DMC.OPS:
            return DMC.plan(self, command, dice)
        if op == USE:
            return self.plan_use(command, dice)
        if op == HAGGLE:
            return self.plan_haggle(command, dice)
        if op == ROAD:
            return self.plan_road(command, dice)
        if op not in (WAIT, SLEEP, MOVE):
            return {}
        roamed = self.plan_groups(command, dice) | self.plan_half(command)
        if roamed.get("met"):  # one encounter per command: no risk roll
            return roamed
        return self.plan_rest(command, dice) | roamed

    def plan_half(self, command: dict) -> dict:
        """A short-turn move or wait's crossing into the night or the day: {half: "night" | "day"}, or {}."""
        m = self.world["maps"].get(self.state["at"]["map"])
        if command["op"] not in (MOVE, WAIT) or m is None or not RS.short_turn(m["turn"]):
            return {}
        clock = self.state["clock"]
        half = half_crossed(clock, clock + m["turn"])
        return {"half": half} if half is not None else {}

    def plan_rest(self, command: dict, dice: D.Dice) -> dict:
        """plan() of a wait, a sleep or a move: the short rest, or the encounter roll and the slept statuses."""
        op = command["op"]
        mid = self.state["at"]["map"]
        if RS.short_turn(self.world["maps"][mid]["turn"]) and op != SLEEP:
            return self.plan_short(op)
        grid = grid_of(self.world, mid)
        here = self.state["at"]["cell"]
        if op == SLEEP:
            cells, end, when = [here], here, RS.NIGHT
        elif op == WAIT:
            cells, end, when = [here], here, RS.time_of(self.state["clock"])
        else:
            found = cheapest(grid, here, command["to"])
            cells = found[1][1:] if found is not None else [cell_of(command["to"])]
            end, when = command["to"], RS.time_of(self.state["clock"])
        enc = self.roll_encounter(grid, RS.path_risk(grid, cells), end, when, dice)
        if enc is not None:
            return {"encounter": enc}
        return {"encounter": None, "statuses": {f: RS.slept(self.fresh(f)) for f in self.living()}}

    def plan_groups(self, command: dict, dice: D.Dice) -> dict:
        """plan() of a move, a wait or a sleep on a map with groups (roam.turn()); {} on a map without any.

        {groups: the map's tokens after it, stop: the cell a move stopped on (when short of `to`), met: the group met,
        {token, group, how, name, rest (the rest it owes: sleep, turn or None), back (the party's cell before the
        command), encounter (as roll_encounter() gives one)}}.
        """
        op, s = command["op"], self.state
        mid = s["at"]["map"]
        groups, tokens = groups_of(self.world, mid), tokens_of(s, mid)
        if not groups or not tokens:
            return {}
        m = self.world["maps"][mid]
        grid = grid_of(self.world, mid)
        here = cell_of(s["at"]["cell"])
        path: list[tuple[int, int]] = [here]
        if op == MOVE:
            found = cheapest(grid, here, command["to"])
            path = found[1] if found is not None else [here, cell_of(command["to"])]
        sleep = op == SLEEP
        when = RS.NIGHT if sleep else RS.time_of(s["clock"])
        after = RS.next_day_half(s["clock"]) if sleep else s["clock"] + m["turn"]
        how = RM.CAMP if sleep else RM.CAME
        dark = when == RS.NIGHT and RS.short_turn(m["turn"])  # a group notices the party at night only half as far
        res = RM.turn(
            grid, groups, tokens, path, when=when, clock=after, dice=dice, sight=m["sight"], how=how, dark=dark
        )
        facts: dict = {"groups": res["tokens"]}
        if res["stop"] is not None:
            facts["stop"] = res["stop"]
        met = res["met"]
        group = next((g for g in groups if met is not None and g["id"] == met["group"]), None)
        enc = None if group is None else self.place_encounter(group["scenario"], None, when, dice)
        if met is not None and enc is not None:
            rest = "sleep" if sleep else (None if RS.short_turn(m["turn"]) else "turn")
            facts["met"] = met | {"name": group["name"], "rest": rest, "back": list(here), "encounter": enc}
        return facts

    def plan_road(self, command: dict, dice: D.Dice) -> dict:
        """plan() of a road: the end left by (`from`) and its name; a long crossing's encounter roll, else its sleep.

        A crossing above one half-day rolls `encounter` against the road's risk (ten times the digit) and picks from
        the road's table, else the destination map's default table.
        """
        road = self.world["roads"][command["road"]]
        k = road_end(self.state, road)
        facts: dict = {"from": k, "name": road["name"]}
        if RS.short_turn(road["turn"]):
            return facts
        far = road["ends"][1 - k]
        grid = grid_of(self.world, far["map"])
        chance = road["risk"] * RS.RISK_STEP
        table = road["encounters"] or list(grid.get("encounters") or [])
        when = RS.time_of(self.state["clock"])
        enc = self.roll_encounter(grid, chance, far["arrive"], when, dice, table=table)
        if enc is not None:
            return facts | {"encounter": enc}
        return facts | {"encounter": None, "statuses": {f: RS.slept(self.fresh(f)) for f in self.living()}}

    def plan_haggle(self, command: dict, dice: D.Dice) -> dict:
        """plan() of a haggle: the fighter's `haggle` (d10 + WIT) against the shop's dc, and whether it met it."""
        sheet = self.sheet(command["fighter"])
        shop = NP.by_id(self.world)[command["npc"]]["shop"]
        roll = dice.roll("haggle", sheet, "1d10")
        total = roll + sheet["stats"]["WIT"]
        dc = shop.get("haggle_dc", S.HAGGLE_DC_DEFAULT)
        return {"roll": roll, "total": total, "dc": dc, "met_dc": total >= dc}

    def haggle(self, fighter: str, npc: str, **fields: object) -> tuple[dict | None, str | None]:
        """A haggle by `fighter` with the shopkeeper `npc` in the place in progress: (the entry written, or why not)."""
        cur = self.state["current"] or {}
        rec = NP.by_id(self.world).get(npc) or {}
        command = {
            "op": HAGGLE,
            "fighter": fighter,
            "who": self.name_of(fighter),
            "npc": npc,
            "whom": rec.get("name", npc),
            "place": cur.get("place"),
            "name": cur.get("name"),
            **fields,
        }
        why = self.do(command)
        return (None, why) if why is not None else (self.entries[-1], None)

    def reveal(self, pid: str) -> dict:
        """What hearing of place `pid` shows: its name and the cells of every entry zone leading to it, by map."""
        place = self.world["places"].get(pid) or {}
        seen = []
        for mid, e in self.world["entries"].values():
            if e["to"].get("place") == pid:
                seen.append({"map": mid, "cells": [list(c) for c in zone_cells(e["zone"])]})
        return {"name": place.get("name", pid), "seen": seen}

    def plan_short(self, op: str) -> dict:
        """plan() of a move or a wait on a short-turn map: nothing for a move; a wait's short rest when it is ready."""
        if op != WAIT:
            return {}
        if not self.state.get("short_rest", True):
            return {"short_rest": False}
        return {"short_rest": True, "statuses": {f: RS.short_rest(self.fresh(f)) for f in self.living()}}

    def roll_encounter(
        self, grid: dict, chance: int, cell: Sequence[int], when: str, dice: D.Dice, *, table: list[dict] | None = None
    ) -> dict | None:
        """The roll `encounter` (1d100) against `chance`; on a hit the cell's table for `when`, picked, and placed.

        `table`: the table to pick from instead of the cell's (a road's), with no area.

        The pick is `encounter_pick` (1d<total weight>) over the entries left by the time filter (none left: no
        encounter); then each living party fighter's cell in the scenario's `party_zone` (rest.place_party()).
        Returns {scenario, scenario_name, area, when, side, cells: {fighter: [x, y]}} or None.
        """
        if dice.roll("encounter", None, "1d100") > chance:
            return None
        area, table = RS.table_at(grid, cell) if table is None else (None, table)
        entries = RS.entries_for(table, when)
        if not entries:
            return None
        e = RS.pick(entries, dice.roll("encounter_pick", None, f"1d{RS.total_weight(entries)}"))
        path = find_encounter(e["scenario"], grid)
        if path is None:
            return None
        return self.place_encounter(path, area, when, dice)

    def place_encounter(self, path: str, area: str | None, when: str, dice: D.Dice) -> dict | None:
        """An encounter with the scenario at `path`: each living party fighter's cell in its `party_zone` (camp_cell).

        Returns {scenario, scenario_name, area, when, side, cells: {fighter: [x, y]}}, or None for a scenario that
        can't be loaded any more.
        """
        try:
            sc = R.load_scenario(path)
        except SystemExit, OSError, ValueError:
            return None
        free = RS.camp_cells(sc, R.load_map(sc["map_path"]))
        people = self.living()
        cells = RS.place_party(free, [{"_id": f, "name": self.name_of(f)} for f in people], dice)
        return {
            "scenario": path,
            "scenario_name": sc["name"],
            "area": area,
            "when": when,
            "side": PO.party_side(sc),
            "cells": {f: list(c) for f, c in zip(people, cells, strict=False)},
        }

    def open_encounter(self) -> dict:
        """The encounter in progress's fight opened in its folder: every fighter it names on their rolled cell.

        As open_place() returns it: the scenario's slots replaced by one per fighter, at their cell, on the party's
        side (the slot screen isn't shown).
        """
        cur = self.state["current"]
        sc = R.load_scenario(cur["scenario"])
        names = list(cur["fighters"])
        folder = self.folder / cur["folder"]
        files = [self.sheet_for(n) for n in names]
        fight = R.open_fight(folder, sheets=files)
        for n, path in zip(names, files, strict=True):
            if n in self.state["status"] and n not in fight.state.fighters:
                fight.join(R.load(path), self.state["status"][n])
        slots = [{"label": self.name_of(n), "side": cur["side"], "at": list(cur["cells"][n])} for n in names]
        return {
            "folder": folder,
            "session": fight,
            "scenario": sc | {"slots": slots},
            "names": names,
            "files": files,
            "auto": {n for n in names if self.control.get(n) == T.AI},
            "dark": bool(cur.get("night")),
        }

    def is_encounter(self) -> bool:
        """The place in progress is an encounter (a sleep's or a long turn's)."""
        cur = self.state["current"]
        return cur is not None and cur.get("kind") == ENCOUNTER

    # ------------------------------------------------------------------ tending the party
    def sheet(self, fid: str) -> dict:
        """Fighter `fid`'s sheet, loaded (its `_id` the chronicle's id)."""
        c = R.load(self.sheet_for(fid))
        c["_id"] = fid
        return c

    def use_options(self, fid: str) -> list[dict]:
        """The actions `fid` can play on the map: their limited `recovery` actions (limited()), in pool order."""
        if fid not in self.living():
            return []
        return [a for a in R.all_actions(self.sheet(fid)) if a.get("category") == "recovery" and limited(a)]

    def plan_use(self, command: dict, dice: D.Dice) -> dict:
        """A use on the map: the action resolved on a throwaway state of the actor and the target, side by side.

        Range is ignored (they stand together), the cost and stamina aren't spent; a consumable from the pack is used
        from there (the rules' `use_held` from the pack: back in the pack while uses are left). Returns {statuses} of
        the two; Refused with the rules' reason.
        """
        actor, target = command["actor"], command["target"]
        a = next((x for x in self.use_options(actor) if x["id"] == command["action"]), None)
        if a is None:
            raise Refused(NOT_LIMITED)
        self_use = a.get("target") == "self"
        if self_use and target != actor:
            msg = "that one is for oneself"
            raise Refused(msg)
        ids = list(dict.fromkeys([actor, target]))
        sheets = [self.sheet(f) for f in ids]
        statuses = {f: copy.deepcopy(self.fresh(f)) for f in ids}
        stamina = {f: s["stamina"] for f, s in statuses.items()}
        for k, f in enumerate(ids):
            statuses[f]["position"] = [1 + k, 1]
            statuses[f]["stamina"] = max(statuses[f]["stamina"], statuses[f].get("max_stamina", 0), a.get("cost", 0))
        state = R.new_state(R.make_defs(sheets), ids, statuses)
        cmd = R.Command(actor=actor, action=a["id"], target=None if self_use else target, item=command.get("item"))
        if why := R.why_not(state, cmd):
            raise Refused(why)
        new, _ = R.resolve(state, cmd, dice)
        out = {}
        for f in ids:
            s = copy.deepcopy(dict(new.fighters[f]))
            s["stamina"] = stamina[f]
            s.pop("position", None)
            RIPS.lift(s)
            out[f] = s
        return {"statuses": out}

    def undo_refusal(self, by: str = PLAYER) -> str | None:
        """Why `by` (the player or the DM) can't take the last entry back (None: they can).

        Undo is split by author (dm.undo_refusal()): the player's never takes back the DM's entries, the DM's only
        theirs. A DM entry is always undoable but a spawn whose fight has begun.
        """
        if not self.entries:
            return NOTHING
        last = self.entries[-1]
        begun = self.state["current"] is not None and self.place_begun()
        if (why := DMC.undo_refusal(last, by, begun=begun)) is not None or by == DM:
            return why
        spoke = {r.get("effect") for r in last.get("effects") or []} & {DL.JOIN, DL.START_FIGHT}
        refusals = (
            (last["op"] in (PLACE_RESULT, CALM, LEAVE_PLACE), RECORDED),
            (last["op"] == BRAWL, PC.BEGUN),
            (bool(last.get("encounter")) or bool(last.get("met")), ENCOUNTERED),
            (last["op"] == TALK and bool(spoke), SPOKEN),
            (last["op"] not in UNDOABLE, FIXED),
            (last["op"] == ENTER and self.state["current"] is not None and self.place_begun(), BEGUN),
        )
        return next((why for hit, why in refusals if hit), None)

    def undo(self, by: str = PLAYER) -> str | None:
        """Take back the last entry when `by` may (undo_refusal(): a move, a leave, an enter not into a begun fight, a
        DM's entry by the DM); else why not.
        """  # noqa: D205  the summary is one sentence over two lines
        self.refresh()
        if (why := self.undo_refusal(by)) is not None:
            return why
        with locked(self.folder):
            header, on_disk = read_log(self.folder)
            if on_disk != self.entries:
                return "another writer was first: try again"
            rows = [header, *on_disk[:-1]]
            fd, tmp = tempfile.mkstemp(dir=self.folder, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("".join(_line(r, self.folder) for r in rows))
            Path(tmp).replace(self.folder / LOG_FILE)
        fresh = Chronicle(self.folder, self.world, header, on_disk[:-1])
        self.entries, self.state = fresh.entries, fresh.state
        self.save()
        return None

    # ------------------------------------------------------------------ the party and places
    @property
    def party(self) -> list[str]:
        """The party's fighters (ids, the dead included), in party order."""
        return self.state["party"]

    @property
    def dead(self) -> list[str]:
        """The party's dead."""
        return self.state["dead"]

    def living(self) -> list[str]:
        """The party fighters still in the chronicle, in party order."""
        return living(self.state)

    def fresh(self, fid: str) -> dict:
        """Fighter `fid`'s status going into their next place: as settled, else their sheet's starting one."""
        if fid in self.state["status"]:
            return self.state["status"][fid]
        return R.fresh_status(json.loads(Path(self.sheet_for(fid)).read_text(encoding="utf-8")))

    def place_folder(self) -> Path | None:
        """The fight folder of the place in progress, or None."""
        cur = self.state["current"]
        return None if cur is None else self.folder / cur["folder"]

    def place_begun(self) -> bool:
        """The place in progress has a fight saved in its folder."""
        folder = self.place_folder()
        return folder is not None and (folder / "fight.settings").exists()

    def place(self) -> dict:
        """The place in progress, as the world says."""
        return self.world["places"][self.state["current"]["place"]]

    def place_slots(self, pid: str) -> list[int]:
        """The indexes of place `pid`'s scenario slots on the party's side."""
        place = self.world["places"][pid]
        sc = R.load_scenario(place["scenario"])
        return [k for k, s in enumerate(sc["slots"]) if s.get("side") == place["side"]]

    def fight_at(self, pid: str) -> dict:
        """What entering place `pid` would play: {scenario (a path), side, briefing, arc, step, peace}.

        The arc step pending there (its hooks run first: arcs.would_play()), else the place's own scenario.
        """
        place = self.world["places"][pid]
        found = AR.would_play(self.state, self.world, pid)
        if found is None:
            return {
                "scenario": place["scenario"],
                "side": place["side"],
                "briefing": place.get("briefing"),
                "arc": None,
                "step": None,
                "peace": bool(place.get("peace")),
            }
        step = AR.step_of(AR.arc_of(self.world, found[0]), found[1]) or {}
        return {
            "scenario": step["scenario"],
            "side": step["side"],
            "briefing": step.get("briefing"),
            "arc": found[0],
            "step": found[1],
            "peace": False,
        }

    def open_place(self) -> dict:
        """The place in progress's fight opened in its folder, its fighters in the party's slots.

        Each fighter joins with the status they carry (fresh when they have none). Returns {folder, session, scenario
        (its slots those filled), names (slot order), files, auto (the fighters on the AI), peace, dark (entered at
        night: the scene tag `dark`), facts, ground, grudge}. A peaceful place entered at night has its people at
        night (peace.at_night()).
        """
        cur = self.state["current"]
        place = self.place()
        sc = R.load_scenario(cur.get("scenario") or place["scenario"])
        facts = self.place_facts(place["id"]) if cur.get("peace") else None
        if cur.get("peace"):
            sc = PC.setup(sc, facts)
        if not cur.get("arc"):  # an arc's step is its own scenario: the place's people aren't in it
            sc = NP.setup(sc, NP.overlaid(self.world, self.state), place["id"], self.state)
            if cur.get("peace") and cur.get("night"):
                sc = PC.at_night(sc)
        slots = [k for k, s in enumerate(sc["slots"]) if s.get("side") == cur["side"]]
        names = list(cur["fighters"])
        folder = self.folder / cur["folder"]
        files = [self.sheet_for(n) for n in names]
        fight = R.open_fight(folder, sheets=files)
        for n, path in zip(names, files, strict=True):
            if n in self.state["status"] and n not in fight.state.fighters:
                fight.join(R.load(path), self.state["status"][n])
        mine = [sc["slots"][k] for k in slots[: len(names)]]
        if cur.get("peace"):  # the whole party: the extra fighters placed by their side's zone at the start
            mine += [{"label": self.name_of(n), "side": cur["side"]} for n in names[len(mine) :]]
        return {
            "folder": folder,
            "session": fight,
            "scenario": sc | {"slots": mine},
            "names": names,
            "files": files,
            "auto": {n for n in names if self.control.get(n) == T.AI},
            "peace": bool(cur.get("peace")),
            "dark": bool(cur.get("night")),
            "facts": facts,
            "ground": PC.ground_objects(facts, R.load_map(sc["map_path"])) if cur.get("peace") else None,
            "grudge": (NP.grudge(sc) or PC.grudge(sc, facts)) if cur.get("peace") else None,
        }

    def npcs_here(self, refs: dict[str, str]) -> set[str]:
        """The NPC ids among a place's `refs` (its scenario's ids -> fighter ids): the place in progress's people."""
        cur = self.state["current"] or {}
        return NP.ids_here(refs, NP.overlaid(self.world, self.state), cur.get("place"))

    def npc_facts(self, state: object, refs: dict[str, str], fled: Iterable[str], party: Iterable[str]) -> dict:
        """The NPC facts a fight state leaves for the people of the place in progress (npcs.facts())."""
        here = self.npcs_here(refs)
        return NP.facts(state, refs, fled, list(party), npcs=here, before=self.state.get("npcs"))  # type: ignore[arg-type]

    def place_facts(self, pid: str) -> dict | None:
        """What the peaceful place `pid` remembers (its facts), or None before its first visit."""
        return (self.state.get("places") or {}).get(pid)

    def peace_do(self, op: str, **fields: object) -> dict:
        """A peaceful visit's entry (`talk`, `take`, `brawl`, `calm`, `leave_place`) for the place in progress.

        The entry carries the place's id and name (the words read them), then `fields`. Returns the entry written; a
        lost race refreshes and writes it again.
        """
        while True:
            cur = self.state["current"]
            if (why := why_not(self.state, self.world, {"op": op})) is not None:
                raise Refused(why)
            row = {"op": op, "by": PLAYER, "place": cur["place"], "name": cur["name"], **fields}
            try:
                return self.write(row)
            except Race:
                self.refresh()

    def take_back(self, ops: Iterable[str]) -> bool:
        """The chronicle's last entry taken back when it is one of `ops` (the fight screen's undo in peace)."""
        self.refresh()
        if not self.entries or self.entries[-1]["op"] not in set(ops):
            return False
        return self.undo() is None

    def record_place(
        self,
        outcome: dict,
        statuses: dict[str, dict],
        fates: dict[str, str],
        facts: dict | None = None,
        npcs: dict | None = None,
    ) -> str:
        """The place in progress reached `outcome`: one `place_result` entry; the party's result ("win" or "lose").

        `facts`: a peaceful place's facts after its lost fight (kept in `places`); `npcs`: what became of the people
        present (kept in `npcs`).
        """
        side = self.state["current"]["side"]
        row = {"op": PLACE_RESULT, "by": PLAYER, "outcome": outcome, "statuses": statuses, "fates": fates}
        if facts is not None:
            row["facts"] = facts
        if npcs:
            row["npcs"] = npcs
        while True:
            try:
                self.write(row)
                break
            except Race:
                self.refresh()
                if self.state["current"] is None:
                    break
        return C.step_result(outcome, side)


# the chronicle's words for rest and encounters (narration(): no digits, never the word for a fight's turn)
TOLD = {
    "waited": "The party waits.",
    "short_rest": "The party catches its breath.",
    "slept": "The party makes camp and sleeps till morning.",
    "ambushed": "Shapes close in on the camp in the dark: the party is up and fighting.",
    "encountered": "Trouble finds the party on the way.",
    "encountered_in": "Trouble finds the party on the way ({area}).",
    "rough_night": "Nobody gets any sleep that night.",
    "walks_in": "The party walks into {place}.",
    "road": "The party takes {road}.",
    "talks": "{fighter} talks to {preset}.",
    "haggled": "{fighter} haggles with {preset} and gets a better price.",
    "no_deal": "{fighter} haggles with {preset}, who won't budge.",
    "given": "{preset} gives {fighter} {object}.",
    "paid": "{fighter} gives {preset} {object}.",
    "handed": "{fighter} gives {object} to {preset}.",
    "joins": "{preset} joins the party.",
    "heard_of": "{fighter} hears where to find {place}.",
    "takes": "{fighter} picks up {object}.",
    "takes_from": "{fighter} takes {object} from the {container}.",
    "unlocks": "{fighter} gets the {container} open.",
    "lock_holds": "The {container}'s lock holds against {fighter}.",
    "breaks_out": "A fight breaks out in {place}.",
    "grudge": "{preset} remembers the party: a fight breaks out at once.",
    "calm": "Things calm down in {place}.",
    "leaves": "The party leaves {place}.",
    "runs_into": "The party runs into {group}.",
    "catch_up": "{group} catch up with the party.",
    "close_in": "{group} close in on the camp in the dark.",
    "beaten": "{group} won't trouble the road for a while.",
    "falls_back": "The party falls back.",
    "nightfall": "Night falls.",
    "daybreak": "Day breaks.",
    "wakes": "{preset} wakes up.",
    "wakes_start": "{preset} wakes with a start.",
}
HALF_WORDS = {RS.NIGHT: "nightfall", RS.DAY: "daybreak"}  # a short turn's crossing into a half: its words
MET_WORDS = {RM.MOVED: "runs_into", RM.CAME: "catch_up", RM.CAMP: "close_in"}  # how a group was met: its words


def met_words(met: dict) -> str:
    """The words of a group met (an entry's `met`): the party ran into it, it caught up, it closed in on the camp."""
    return _cap(TOLD[MET_WORDS.get(met.get("how"), "catch_up")].format(group=met.get("name") or "trouble"))


def _cap(words: str) -> str:
    """A sentence with its first letter up."""
    return words[:1].upper() + words[1:]


cap = _cap


def told(row: dict, owed: dict | None) -> tuple[list[str], dict | None]:
    """What the chronicle tells of one entry, and the encounter still owed after it.

    `owed`: the encounter an earlier sleep or long turn began ({kind, side}), whose fight's result this entry may be.
    The entry's own words first (_told_entry()), then what it did to the arcs (arcs.told()).
    """
    if row["op"] in DMC.OPS:  # the DM's words (none for a hidden entry); a spawn's encounter is followed to its result
        return ([] if DMC.hidden(row) else DMC.told(row) + AR.told(DMC.arc_view(row))), DMC.owed(row) or owed
    lines, owed = _told_entry(row, owed)
    return lines + AR.told(row), owed


def _told_entry(row: dict, owed: dict | None) -> tuple[list[str], dict | None]:
    """told() of the entry itself: rest and encounters, a peaceful visit, a trade, a road."""
    op, enc, met = row["op"], row.get("encounter"), row.get("met")
    if op == TRADE:
        return TR.told(row), owed
    if (op in PEACE_OPS or (op == ENTER and row.get("peace"))) and (words := _told_peace(row)):
        return (_told_talk(row) if op == TALK and row.get("npc") else [words]), owed
    out = _told_turn(row)
    if met:
        out.append(met_words(met))
        return out, {"kind": met.get("rest"), "side": met["encounter"]["side"], "group": met.get("name")}
    if op == SLEEP:
        out.append(TOLD["ambushed"] if enc else TOLD["slept"])
    elif op in (MOVE, WAIT, ROAD) and "encounter" in row:
        if enc:
            out.append(TOLD["encountered_in"].format(area=enc["area"]) if enc.get("area") else TOLD["encountered"])
        else:
            out.append(TOLD["slept"])
    if enc:
        return out, {"kind": "sleep" if op == SLEEP else "turn", "side": enc["side"]}
    if op == PLACE_RESULT and owed is not None:
        return out + _told_result(row, owed), None
    return out, owed


def _told_turn(row: dict) -> list[str]:
    """told()'s own lines of a road taken, a wait (and its short rest), then a short turn's nightfall or daybreak."""
    op, out = row["op"], []
    if op == ROAD:
        out.append(TOLD["road"].format(road=PC.place_words(row.get("name") or "the road")))
    if op == WAIT:
        out.append(TOLD["waited"])
        if row.get("short_rest"):
            out.append(TOLD["short_rest"])
    if op in (MOVE, WAIT) and row.get("half") in HALF_WORDS:
        out.append(TOLD[HALF_WORDS[row["half"]]])
    return out


def _told_result(row: dict, owed: dict) -> list[str]:
    """told() of an encounter's result: a group beaten or the party driven back, then the rest it owed or not."""
    out = []
    won = C.step_result(row["outcome"], owed["side"]) == WIN
    if owed.get("group"):
        alive = any(not R.dead_status(st) for st in (row.get("statuses") or {}).values())
        if won or alive:
            out.append(_cap(TOLD["beaten"].format(group=owed["group"])) if won else TOLD["falls_back"])
    if owed.get("kind") is not None:
        out.append(TOLD["slept"] if won else TOLD["rough_night"])
    return out


def _told_peace(row: dict) -> str | None:
    """The words of a peaceful visit's entry (arriving, talking, taking, a fight, a grudge, the calm, leaving)."""
    op = row["op"]
    if op == BRAWL and row.get("how") == PC.GRUDGE:
        op = PC.GRUDGE
    key = {
        ENTER: "walks_in",
        TALK: "talks",
        TAKE: "takes",
        PC.GRUDGE: "grudge",
        BRAWL: "breaks_out",
        CALM: "calm",
        LEAVE_PLACE: "leaves",
        WAKE: "wakes_start" if row.get("how") == WOKEN_BY_FIGHT else "wakes",
    }.get(op)
    if op == TAKE and row.get("from"):
        key = "takes_from"
    if op == UNLOCK:
        key = "unlocks" if row.get("opened") else "lock_holds"
    if op == HAGGLE:
        key = "haggled" if row.get("met_dc") else "no_deal"
    if key is None:
        return None
    words = TOLD[key].format(
        place=PC.place_words(row.get("name") or row.get("place") or ""),
        fighter=row.get("who", row.get("fighter")),
        preset=row.get("whom") or PC.preset_words(row.get("preset") or "someone"),
        object=_taken_words(row),
        container=row.get("from") or row.get("container"),
    )
    return words[:1].upper() + words[1:]


def _told_talk(row: dict) -> list[str]:
    """A talk with an NPC in words: who talked to whom, then what changed hands, who joined, what was heard of."""
    fighter, whom = row.get("who", row.get("fighter")), row.get("whom") or row.get("npc")
    out = [TOLD["talks"].format(fighter=fighter, preset=whom)]
    for r in row.get("effects") or []:
        kind, line = r.get("effect"), None
        if kind == DL.GIVE:
            line = TOLD["given"].format(preset=whom, fighter=fighter, object=TR.thing_words(r["object"], r["count"]))
        elif kind == DL.TAKE and r.get("money"):
            line = TOLD["paid"].format(fighter=fighter, preset=whom, object=R.money_words(r["money"]))
        elif kind == DL.TAKE:
            line = TOLD["handed"].format(fighter=fighter, preset=whom, object=TR.thing_words(r["object"], r["count"]))
        elif kind == DL.JOIN:
            line = TOLD["joins"].format(preset=whom)
        elif kind == DL.REVEAL_PLACE:
            line = TOLD["heard_of"].format(fighter=fighter, place=PC.place_words(r.get("name") or r["place"]))
        if line:
            out.append(line[:1].upper() + line[1:])
    return out


def _taken_words(row: dict) -> str | None:
    """What a `take` entry took, in words: money as the narrator says it ("some dollars"), else its name."""
    if row.get("money"):
        return R.money_words(row.get("count") or 1)
    return row.get("object")


def narration(entries: Iterable[dict]) -> list[str]:
    """The chronicle's words for its rest and encounters, entry by entry (told())."""
    out: list[str] = []
    owed = None
    for row in entries:
        lines, owed = told(row, owed)
        out += lines
    return out


def _saved_state(folder: Path, entries: list[dict]) -> dict | None:
    """The state file's facts when they match the log (its `seq` one of the log's), else None: replay them all."""
    try:
        data = json.loads((folder / STATE_FILE).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    if not isinstance(data, dict) or data.get("version") != STATE_VERSION or not isinstance(data.get("seq"), int):
        return None
    seq = data["seq"]
    if seq > len(entries) or (seq and entries[seq - 1].get("seq") != seq):
        return None
    data.pop("control", None)
    return FN.located_tree(data, folder)  # type: ignore[return-value]


def world_file(header: dict) -> Path:
    """The world file a chronicle's header names: its path, else the file of its uuid stem under R.WORLDS_PATH."""
    raw = header.get("world_path") or f"{header['world']}.json"
    found = FN.find_moved(raw, R.WORLDS_PATH) if not Path(raw).is_file() else Path(raw)
    if found is None:
        found = next(iter(FN.files_named(f"{header['world']}.json", R.WORLDS_PATH)), None)
    if found is None:
        msg = f"the world {header.get('world_name', header['world'])!r} is gone"
        raise SystemExit(msg)
    return Path(found)
