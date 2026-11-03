"""NPCs (npcs-and-shops): a world's people, where they stand, what becomes of them, what they sell; free of Textual.

A world's `npcs` are persistent people: each lives in a place (`home`), standing in for one of its scenario's presets
or on its own cell, until a fight kills them, they flee, they hold a grudge or they join the party. Their fates and
what they carry are the chronicle's `npcs` facts, world-wide and by NPC id (a place's own facts never list an NPC).
This module turns an NPC into the scenario entry a visit places (`setup()`, `entry()`), writes the sheet a fight
loads for one (`sheet_file()`), reads their facts back from a fight (`facts()`), restocks a shop lazily on a new day
(`restocked()`) and prices a shop's wares (`Prices`).
"""

from __future__ import annotations

import copy
import json
import math
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import resolve as R
from fights.engine import schema as S

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping

    from fights.engine.state import FightState

DEAD, GONE, HOSTILE, JOINED = "dead", "gone", "hostile", "joined"  # an NPC's fate
FATES = (DEAD, GONE, HOSTILE, JOINED)
AWAY = (DEAD, GONE, JOINED)  # the fates that keep an NPC from its home for good
AGGRESSIVE = "aggressive"
PRONOUN = "they"  # an NPC's pronoun when the record has none
DOESNT = {"they": "they don't"}  # the verb after a pronoun ("he doesn't", "they don't")


def by_id(world: Mapping) -> dict[str, dict]:
    """The world's NPCs by id (load_world()'s `npcs`, else the file's list)."""
    raw = world.get("npcs") or {}
    return dict(raw) if isinstance(raw, dict) else {n["id"]: n for n in raw if isinstance(n, dict) and n.get("id")}


def overlaid(world: Mapping, state: Mapping) -> Mapping:
    """`world` with its NPCs as the chronicle's facts have them: a home or an attitude the DM changed (dm_npc) laid
    over the world's own (the world itself when there is none).
    """  # noqa: D205  the summary is one sentence over two lines
    facts = state.get("npcs") or {}
    if not any("home" in f or "attitude" in f for f in facts.values()):
        return world
    out = {}
    for nid, npc in by_id(world).items():
        f = facts.get(nid) or {}
        out[nid] = npc | {k: f[k] for k in ("home", "attitude") if k in f}
    return {**world, "npcs": out}


def at_home(world: Mapping, place: str) -> list[dict]:
    """The world's NPCs whose home is place `place`, in file order."""
    return [n for n in by_id(world).values() if n["home"]["place"] == place]


def fate(state: Mapping, nid: str) -> str | None:
    """What became of NPC `nid` in a chronicle's state (None: nothing yet)."""
    return ((state.get("npcs") or {}).get(nid) or {}).get("fate")


def present(world: Mapping, state: Mapping, place: str) -> list[dict]:
    """The NPCs a visit to `place` meets: at home there, neither dead, gone nor joined."""
    return [n for n in at_home(world, place) if fate(state, n["id"]) not in AWAY]


def pronoun(npc: Mapping) -> str:
    """The NPC's pronoun ("he", "she", "they")."""
    return npc.get("pronoun") or PRONOUN


def doesnt(npc: Mapping) -> str:
    """The NPC's pronoun with "doesn't" ("he doesn't", "they don't")."""
    p = pronoun(npc)
    return DOESNT.get(p, f"{p} doesn't")


def shop_closed(npc: Mapping, clock: int) -> str | None:
    """Why the NPC's shop won't trade at `clock` (its `hours` against the half of the day), or None when it is open.

    "Vince has shut up shop for the night." (a day shop at night) or "... for the day." (a night shop by day); a
    shop open `always`, or an NPC with no shop, is never closed.
    """
    shop = npc.get("shop")
    if not shop:
        return None
    hours = shop.get("hours") or S.SHOP_DAY
    half = S.SHOP_NIGHT if clock % 2 else S.SHOP_DAY
    if hours in (S.SHOP_ALWAYS, half):
        return None
    return f"{npc['name']} has shut up shop for the {half}."


# --------------------------------------------------------------------------- what a shop carries


def template(name: str, objects: Iterable[dict] | None = None) -> dict | None:
    """The common object called `name` (any case), a copy, or None."""
    pool = R.common_objects() if objects is None else objects
    found = next((o for o in pool if o["name"].lower() == name.lower()), None)
    return copy.deepcopy(found) if found is not None else None


def records(name: str, n: int, objects: Iterable[dict] | None = None) -> list[dict]:
    """`n` of the common object `name` as pack records: one stack of `n`, or `n` copies (none when it's unknown)."""
    tpl = template(name, objects)
    if tpl is None or n < 1:
        return []
    return [R.with_count(tpl, n)] if R.stackable(tpl) else [copy.deepcopy(tpl) for _ in range(n)]


def money(n: int, objects: Iterable[dict] | None = None) -> list[dict]:
    """`n` of the setting's money as pack records (none for 0)."""
    tpl = next((o for o in (R.common_objects() if objects is None else objects) if R.is_money(o)), None)
    return [R.with_count(copy.deepcopy(tpl), n)] if tpl is not None and n > 0 else []


def count_carried(carry: Mapping, name: str) -> int:
    """How many of the object `name` a carry ({holding, pack}, or a status) holds, in the hand and the pack."""
    held = [carry["holding"]] if carry.get("holding") else []
    return sum(R.count_of(o) for o in (*held, *(carry.get("pack") or ())) if o["name"].lower() == name.lower())


def opening_carry(shop: Mapping, objects: Iterable[dict] | None = None) -> dict:
    """What a shopkeeper first met carries: the stock, then the money, in the pack; nothing in hand."""
    pack: list = []
    for s in shop.get("stock") or []:
        for o in records(s["object"], s["count"], objects):
            R.add_to(pack, o)
    for o in money(shop.get("money", 0), objects):
        R.add_to(pack, o)
    return {"holding": None, "pack": pack}


def restocked(carry: Mapping, shop: Mapping, objects: Iterable[dict] | None = None) -> dict:
    """A shopkeeper's carry on a new day: each `daily` entry back up to its count (never above), the money to base.

    Nothing is ever taken away but money (the till is emptied to the bank overnight); finite entries never come back.
    """
    out = {"holding": copy.deepcopy(carry.get("holding")), "pack": copy.deepcopy(list(carry.get("pack") or []))}
    if R.is_money(out["holding"]):
        out["holding"] = None
    out["pack"] = [o for o in out["pack"] if not R.is_money(o)]
    for s in shop.get("stock") or []:
        if s.get("daily"):
            for o in records(s["object"], s["count"] - count_carried(out, s["object"]), objects):
                R.add_to(out["pack"], o)
    for o in money(shop.get("money", 0), objects):
        R.add_to(out["pack"], o)
    return out


# --------------------------------------------------------------------------- prices


@dataclass(frozen=True)
class Prices:
    """A shop's prices: it sells at `value × markup` rounded up and buys at `value × discount` rounded down."""

    markup: Fraction
    discount: Fraction

    @classmethod
    def of(cls, shop: Mapping, *, haggled: bool = False) -> Prices:
        """The prices of a `shop` record (haggled for the visit: the gap to the value halved)."""
        p = cls(
            Fraction(str(shop.get("markup", S.MARKUP_DEFAULT))), Fraction(str(shop.get("discount", S.DISCOUNT_DEFAULT)))
        )
        return p.haggled() if haggled else p

    def haggled(self) -> Prices:
        """The prices after a good haggle: markup 1 + (m - 1) / 2, discount d + (1 - d) / 2."""
        return Prices(1 + (self.markup - 1) / 2, self.discount + (1 - self.discount) / 2)

    def sell(self, value: int | None) -> int:
        """What the shop asks for one of an object worth `value` (0 without one)."""
        return math.ceil((value or 0) * self.markup)

    def buy(self, value: int | None) -> int:
        """What the shop pays for one of an object worth `value` (0 without one)."""
        return math.floor((value or 0) * self.discount)


# --------------------------------------------------------------------------- a visit


def entry(npc: Mapping, preset: Mapping | None, facts: Mapping | None, objects: Iterable[dict] | None = None) -> dict:
    """The scenario fighter entry an NPC is placed as (in memory only: `npc` and `name` are no scenario fields).

    On the cell and side of the preset it stands in for (`preset`), else its home's own. Its attitude is aggressive
    when it is hostile, else its own, else the preset's (a sheet's own counts when there is none). What it carries:
    its facts' `carry`, else its shop's stock and money, else the preset's `pack`, else the sheet's.
    """
    home, facts = npc["home"], facts or {}
    out: dict = {"id": npc["id"], "npc": True, "name": npc["name"]}
    out |= {"sheet": npc["sheet"]} if npc.get("sheet") else {"creature": npc["creature"]}
    out["at"] = list((preset or {}).get("at") or home["at"])
    out["side"] = (preset or {}).get("side") if preset is not None else home["side"]
    if not out["side"]:
        out.pop("side")
    if facts.get("fate") == HOSTILE:
        out["grudge"] = True
    att = AGGRESSIVE if facts.get("fate") == HOSTILE else npc.get("attitude") or (preset or {}).get("attitude")
    if att:
        out["attitude"] = att
    for key in ("auto", "lethality"):
        if preset is not None and key in preset:
            out[key] = preset[key]
    if night := npc.get("night") or (preset or {}).get("night"):  # where it is at night: its own, else the preset's
        out["night"] = night
    carry = facts.get("carry")
    if carry is None and npc.get("shop"):
        carry = opening_carry(npc["shop"], objects)
    if carry is not None:
        out["pack"] = copy.deepcopy(list(carry.get("pack") or []))
        out["holding"] = copy.deepcopy(carry.get("holding"))
    elif preset is not None and "pack" in preset:
        out["pack"] = copy.deepcopy(preset["pack"])
    return out


def setup(sc: dict, world: Mapping, place: str, state: Mapping, objects: Iterable[dict] | None = None) -> dict:
    """A visit's scenario with the place's NPCs in it.

    An NPC at home takes the place of the preset its home names (that entry replaced in place); one on its own cell
    is added after the presets. An NPC dead, gone or joined is nowhere: the preset it stands in for is left out too.
    """
    out = copy.deepcopy(sc)
    mine = at_home(world, place)
    if not mine:
        return out
    facts = state.get("npcs") or {}
    by_preset = {n["home"]["preset"]: n for n in mine if n["home"].get("preset")}
    fighters = []
    for f in out.get("fighters", []):
        npc = by_preset.get(f.get("id"))
        if npc is None:
            fighters.append(f)
        elif fate(state, npc["id"]) not in AWAY:
            fighters.append(entry(npc, f, facts.get(npc["id"]), objects))
    fighters += [
        entry(n, None, facts.get(n["id"]), objects)
        for n in mine
        if not n["home"].get("preset") and fate(state, n["id"]) not in AWAY
    ]
    out["fighters"] = fighters
    return out


def grudge(sc: Mapping) -> str | None:
    """The first NPC of a visit's scenario (setup()'s) that holds a grudge (placed aggressive for it), or None."""
    return next((f["id"] for f in sc.get("fighters", []) if f.get("npc") and f.get("grudge")), None)


def sheet_file(e: Mapping, folder: str | Path) -> str:
    """The sheet file a fight loads for an NPC's entry: its own sheet when the names agree, else one written once.

    The written sheet is `<folder>/<file_slug(name)>.json` (a creature's sheet under the NPC's name, or a copy of the
    sheet renamed), so the fighter's id is what a chronicle calls the NPC once it joins (tournament.fighter_id()).
    """
    if e.get("sheet"):
        data = json.loads(Path(e["sheet"]).read_text(encoding="utf-8"))
        if data.get("name") == e["name"]:
            return str(e["sheet"])
        data = data | {"name": e["name"]}
    else:
        data = R.creature_sheet(R.creature_template(e["creature"]), e["name"])
        data.pop("_id", None)
    data.pop("current_status", None)
    out = Path(folder) / f"{R.file_slug(e['name'])}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        out.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return str(out)


def record(npc: Mapping, fid: str) -> dict:
    """The chronicle's fighter record of an NPC who joins: {id, name, sheet, creature}."""
    return {"id": fid, "name": npc["name"], "sheet": npc.get("sheet"), "creature": npc.get("creature")}


def ids_here(refs: Mapping[str, str], world: Mapping, place: str | None) -> set[str]:
    """The ids of `refs` (a scenario's preset ids -> fighter ids) that are NPCs at home in `place`."""
    if place is None:
        return set()
    return {n["id"] for n in at_home(world, place)} & set(refs)


def facts(
    state: FightState,
    refs: Mapping[str, str],
    fled: Iterable[str],
    party: Collection[str],
    *,
    npcs: Collection[str],
    before: Mapping | None = None,
) -> dict:
    """The facts a fight leaves for the NPCs present (`npcs`, ids in `refs`): {id: {fate?, carry?, shop?}}.

    Dead: `dead`; fled or off the map: `gone`; alive with a party fighter in `provoked_by`: `hostile`, and once hostile
    always (`before`, the chronicle's `npcs`); the carry (held object and pack) of those still there. A joined NPC is
    the party's: left out.
    """
    old, fled = before or {}, set(fled)
    out: dict = {}
    for nid in npcs:
        fid = refs.get(nid)
        s = state.fighters.get(fid) if fid is not None else None
        rec = copy.deepcopy(dict(old.get(nid) or {}))
        if s is None or rec.get("fate") == JOINED or fid in party:
            continue
        if R.dead_status(s):
            rec["fate"] = DEAD
            rec.pop("carry", None)
        elif fid in fled or fid not in state.present:
            rec["fate"] = GONE
            rec.pop("carry", None)
        else:
            if set(s.get("provoked_by") or []) & set(party):
                rec["fate"] = HOSTILE
            rec["carry"] = {
                "holding": copy.deepcopy(s.get("holding")),
                "pack": copy.deepcopy(list(s.get("pack") or [])),
            }
        out[nid] = rec
    return out


def without(refs: Mapping[str, str], npcs: Collection[str]) -> dict[str, str]:
    """`refs` without the NPCs (what a place's own facts are written from)."""
    return {p: f for p, f in refs.items() if p not in npcs}
