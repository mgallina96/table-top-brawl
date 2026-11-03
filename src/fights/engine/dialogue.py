"""Dialogue (npcs-and-shops): what an NPC says, what the player may answer, what an answer does, free of Textual.

A talk gets each node through a provider (`Provider.reply(ctx)`): the authored tree today (`AuthoredProvider`), an
LLM later, both answering `{line, choices}` shaped as a tree's node. Every reply is validated against the world
before it is shown (`validate()`, `checked_reply()`): a bad one becomes "…" with one choice that ends the talk. A
choice is hidden when its flags aren't met (`visible()`), greyed with a reason when its items or money aren't
carried or one of its effects can't apply (`problem()`), and its typed effects are applied all or nothing
(`play()`), their results being what the chronicle's `talk` entry records and replays.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

from fights.engine import npcs as NP
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import trade as TR

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Mapping, Sequence

SET_FLAG, GIVE, TAKE, TRADE, JOIN, START_FIGHT, REVEAL_PLACE, END, START_ARC = S.EFFECT_KINDS
ENDS_TALK = (TRADE, JOIN, START_FIGHT, END)  # the effects after which the talk closes whatever `go` says
LINE_MAX = 400  # the longest line a reply may have
CHOICES_MAX = 6  # the most choices a reply may offer
PARTY_MAX = 6  # the campaign party limit: a join is refused at this many living fighters
SILENCE = "…"  # the line of a reply that failed validation
GOODBYE = "Goodbye."  # the one choice of a reply that failed validation, or of a node with none
NOT_CARRIED = "you don't have it"
NO_MONEY = "you don't have the money"
PARTY_FULL = "the party is full"
NO_ROOM = "no room in your pack"
KNOWN = "you already know about it"  # a start_arc on an arc already started


@dataclass
class Ctx:
    """What a provider knows when it writes a reply.

    `npc` ({id, name, attitude, fate, pronoun, carry: [{name, count}], prices: {name: {sell, buy}}, stock: [names]}),
    `place` ({id, name}), `night`, the world `flags`, the talking `fighter` ({id, name, money, items: [{name,
    count}]}), the `party`'s names, the `talk` so far ([{line, choice}]), the authored `node` (or None), and `known`,
    what validate() checks against ({objects: lower-case names of the setting's library, places: ids, nodes: ids}).
    """

    npc: dict
    place: dict
    night: bool
    flags: list[str]
    fighter: dict
    party: list[str]
    talk: list[dict] = field(default_factory=list)
    node: dict | None = None
    known: dict = field(default_factory=dict)
    arcs: list[str] = field(default_factory=list)  # the arcs started (a start_arc on one of them is greyed out)


class Provider(Protocol):
    """Who writes an NPC's replies: given the context, a node `{line, choices}` shaped as a tree's."""

    def reply(self, ctx: Ctx) -> dict:
        """The NPC's next line and the player's choices."""
        ...


class AuthoredProvider:
    """The dialogue tree as a provider: each reply is the node the context names, its hidden choices left out."""

    def __init__(self, dialogue: Mapping) -> None:
        """A provider of the tree `dialogue` ({start, nodes})."""
        self.dialogue = dialogue
        self.nodes = {n["id"]: n for n in dialogue.get("nodes") or []}

    @property
    def start(self) -> str:
        """The node a talk starts at."""
        return self.dialogue["start"]

    def node(self, nid: str | None) -> dict | None:
        """Node `nid` of the tree, or None."""
        return self.nodes.get(nid or "")

    def reply(self, ctx: Ctx) -> dict:
        """The context's node, its choices those visible with the world's flags."""
        node = ctx.node or {}
        return {
            "line": node.get("line", ""),
            "choices": [copy.deepcopy(c) for c in node.get("choices") or [] if visible(c, ctx.flags)],
        }


# --------------------------------------------------------------------------- conditions


def visible(choice: Mapping, flags: Sequence[str]) -> bool:
    """A choice is shown: every flag of its `needs.flags` set, none of its `needs.not_flags`."""
    needs = choice.get("needs") or {}
    have = set(flags)
    return all(f in have for f in needs.get("flags") or []) and not any(f in have for f in needs.get("not_flags") or [])


def needs_problem(choice: Mapping, status: Mapping) -> str | None:
    """Why the talking fighter (their status) can't take a choice for what it needs carried (None: they can)."""
    needs = choice.get("needs") or {}
    if any(NP.count_carried(status, n["object"]) < n.get("count", 1) for n in needs.get("items") or []):
        return NOT_CARRIED
    if needs.get("money") and R.money_carried(status) < needs["money"]:
        return NO_MONEY
    return None


# --------------------------------------------------------------------------- effects


@dataclass
class Played:
    """What a choice did: the effects' `results` (the `talk` entry's), the two statuses after them, what follows."""

    results: list[dict]
    fighter: dict
    npc: dict
    moved: bool = False  # an object or money changed hands (the fight log gets the statuses)
    trade: bool = False
    join: bool = False
    fight: bool = False

    @property
    def ends(self) -> bool:
        """The talk closes after this choice whatever its `go` says."""
        return any(r["effect"] in ENDS_TALK for r in self.results)


@dataclass
class Sides:
    """The two sides of a talk: the fighter and the NPC as traders (their sheets and statuses), and the NPC record."""

    fighter: TR.Trader
    npc: TR.Trader
    record: Mapping
    npc_fid: str
    living: int  # the party's living fighters (a join is refused at PARTY_MAX)
    reveal: Callable[[str], dict]  # a place id -> {name, seen: [{map, cells}]}: what the entries leading there show
    started: Collection[str] = ()  # the arcs started already (arcs): a start_arc on one is refused
    arc_name: Callable[[str], str] = str  # an arc id -> its name (the campaign's), for the words
    closed: str | None = None  # why the NPC's shop won't trade now (its hours), greying out a `trade` effect


def play(choice: Mapping, sides: Sides) -> Played | str:
    """A choice's effects applied in order on copies of the two statuses, all or nothing: what they did, or why not.

    The needs are checked first (needs_problem()), then each effect: `give` needs the NPC to carry it and the fighter
    room for it, `take` the fighter to carry it, `join` a party under six, `start_arc` an arc not started yet.
    """
    if (why := needs_problem(choice, sides.fighter.status)) is not None:
        return why
    me = TR.Trader(sides.fighter.sheet, copy.deepcopy(sides.fighter.status), party=True)
    them = TR.Trader(sides.npc.sheet, copy.deepcopy(sides.npc.status), party=False)
    out = Played([], me.status, them.status)
    for e in choice.get("effects") or []:
        why = _effect(e, me, them, sides, out)
        if why is not None:
            return why
    return out


def _effect(e: Mapping, me: TR.Trader, them: TR.Trader, sides: Sides, out: Played) -> str | None:
    """One effect applied to `out` (its traders' statuses changed in place); why it can't be, or None."""
    kind = e["effect"]
    if kind == GIVE:
        return _give(e, them, me, sides.record, out)
    if kind == TAKE:
        return _take(e, me, them, out)
    if kind == JOIN and sides.living >= PARTY_MAX:
        return PARTY_FULL
    if kind == START_ARC and e["arc"] in sides.started:
        return KNOWN
    if kind == TRADE and sides.closed:
        return sides.closed
    result: dict = {"effect": kind}
    if kind == JOIN:
        out.join = True
        result |= {"npc": sides.record["id"], "fighter": NP.record(sides.record, sides.npc_fid)}
    elif kind == REVEAL_PLACE:
        result |= {"place": e["place"], **sides.reveal(e["place"])}
    elif kind == SET_FLAG:
        result["flag"] = e["flag"]
    elif kind == START_ARC:
        result |= {"arc": e["arc"], "name": sides.arc_name(e["arc"])}
    out.trade |= kind == TRADE
    out.fight |= kind == START_FIGHT
    out.results.append(result)
    return None


def _give(e: Mapping, them: TR.Trader, me: TR.Trader, npc: Mapping, out: Played) -> str | None:
    """`give {object, count}`: from the NPC's carry into the fighter's pack."""
    n = e.get("count") or 1
    if NP.count_carried(them.status, e["object"]) < n:
        return f"{NP.doesnt(npc)} have it"
    parts = TR.take_named(them.status, e["object"], n)
    for part in parts:
        if R.fits_count(me.fighter, part) < R.count_of(part):
            return NO_ROOM
        TR.give_to(me.status, part)
    out.moved = True
    out.results.append({"effect": GIVE, "object": parts[0]["name"], "count": n})
    return None


def _take(e: Mapping, me: TR.Trader, them: TR.Trader, out: Played) -> str | None:
    """`take {object | money, count}`: from the fighter to the NPC."""
    if e.get("money"):
        if R.money_carried(me.status) < e["money"]:
            return NO_MONEY
        TR.pay(me.status, them.status, e["money"])
        out.results.append({"effect": TAKE, "money": e["money"]})
    else:
        n = e.get("count") or 1
        if NP.count_carried(me.status, e["object"]) < n:
            return NOT_CARRIED
        parts = TR.take_named(me.status, e["object"], n)
        for part in parts:
            TR.give_to(them.status, part)
        out.results.append({"effect": TAKE, "object": parts[0]["name"], "count": n})
    out.moved = True
    return None


# --------------------------------------------------------------------------- validation


def validate(reply: object, ctx: Ctx) -> list[str]:
    """Why a provider's reply can't be shown (none: it can), against the world the context knows.

    Shaped as a node (a line of at most LINE_MAX characters, at most CHOICES_MAX choices, at least one), each choice
    valid by the schema, every effect's object in the setting's library, a `give` only of what the NPC carries or
    stocks, a place of the world, a `go` to a node of the tree.
    """
    if not isinstance(reply, dict) or not isinstance(reply.get("line"), str):
        return ["a reply needs a line"]
    out = []
    if len(reply["line"]) > LINE_MAX:
        out.append(f"the line is longer than {LINE_MAX} characters")
    choices = reply.get("choices")
    if not isinstance(choices, list) or not choices:
        return [*out, "a reply needs at least one choice"]
    if len(choices) > CHOICES_MAX:
        out.append(f"more than {CHOICES_MAX} choices")
    for c in choices:
        out += _choice_problems(c, ctx)
    return out


def _choice_problems(c: object, ctx: Ctx) -> list[str]:
    """validate() of one choice."""
    if errs := S.errors(S.DialogueChoice, c):
        return errs
    if not isinstance(c, dict):  # the schema says so already: for the type checker
        return ["a choice must be an object"]
    known = ctx.known
    objects, places, nodes, arcs = known.get("objects"), known.get("places"), known.get("nodes"), known.get("arcs")
    has = {n.lower() for n in [*(i["name"] for i in ctx.npc.get("carry") or []), *(ctx.npc.get("stock") or [])]}
    out = []
    for e in c.get("effects") or []:
        name = e.get("object")
        if name and objects is not None and name.lower() not in objects:
            out.append(f"{c['text']!r}: unknown object {name!r}")
        elif e["effect"] == GIVE and name.lower() not in has:
            out.append(f"{c['text']!r}: {ctx.npc.get('name')} has no {name!r} to give")
        if e["effect"] == REVEAL_PLACE and places is not None and e["place"] not in places:
            out.append(f"{c['text']!r}: unknown place {e['place']!r}")
        if e["effect"] == START_ARC and arcs is not None and e["arc"] not in arcs:
            out.append(f"{c['text']!r}: unknown arc {e['arc']!r}")
    if c.get("go") and nodes is not None and c["go"] not in nodes:
        out.append(f"{c['text']!r}: goes to unknown node {c['go']!r}")
    return out


def silence() -> dict:
    """What an invalid reply becomes: "…" and one choice that ends the talk."""
    return {"line": SILENCE, "choices": [{"text": GOODBYE}]}


def checked_reply(provider: Provider, ctx: Ctx, warn: Callable[[str], None]) -> dict:
    """The provider's reply when it is valid, else silence() with a warning (`warn`) naming what was wrong."""
    try:
        reply = provider.reply(ctx)
    except (KeyError, TypeError, ValueError) as e:
        warn(f"{ctx.npc.get('name')}: the dialogue failed ({e}): the reply is replaced by silence")
        return silence()
    problems = validate(reply, ctx)
    if problems:
        warn(f"{ctx.npc.get('name')}: an invalid reply ({problems[0]}): replaced by silence")
        return silence()
    return reply


def items_of(status: Mapping) -> list[dict]:
    """What a status carries as the context says it: [{name, count}], the hand then the pack, money aside."""
    return [{"name": x.obj["name"], "count": R.count_of(x.obj)} for x in TR.items(status) if not R.is_money(x.obj)]


# --------------------------------------------------------------------------- the lint


def lint(npc: Mapping, objects: set[str], places: set[str], arcs: Collection[str] = ()) -> list[str]:
    """A dialogue's static errors: its start and every `go` a node, node ids unique, effects' objects, places, arcs."""
    d = npc.get("dialogue")
    if not d:
        return []
    label = f"npcs: {npc['id']}: dialogue"
    ids = [n["id"] for n in d["nodes"]]
    out = [f"{label}: node {i!r} is used twice" for i in dict.fromkeys(ids) if ids.count(i) > 1]
    if d["start"] not in ids:
        out.append(f"{label}: start node {d['start']!r} is unknown")
    for n in d["nodes"]:
        for c in n.get("choices") or []:
            if c.get("go") and c["go"] not in ids:
                out.append(f"{label}: choice {c['text']!r} goes to unknown node {c['go']!r}")
            needs = c.get("needs") or {}
            names = [e["object"] for e in c.get("effects") or [] if e.get("object")]
            names += [i["object"] for i in needs.get("items") or []]
            out += [f"{label}: choice {c['text']!r}: unknown object {o!r}" for o in names if o.lower() not in objects]
            out += [
                f"{label}: choice {c['text']!r}: unknown place {e['place']!r}"
                for e in c.get("effects") or []
                if e["effect"] == REVEAL_PLACE and e["place"] not in places
            ]
            out += [
                f"{label}: choice {c['text']!r}: unknown arc {e['arc']!r}"
                for e in c.get("effects") or []
                if e["effect"] == START_ARC and e["arc"] not in arcs
            ]
    return out


def flags_used(npcs: Sequence[Mapping]) -> tuple[list[str], list[str]]:
    """The flags the world's dialogues set and those they test, each in order of first use."""
    set_, tested = [], []
    for npc in npcs:
        for n in (npc.get("dialogue") or {}).get("nodes") or []:
            for c in n.get("choices") or []:
                needs = c.get("needs") or {}
                tested += [*needs.get("flags", []), *needs.get("not_flags", [])]
                set_ += [e["flag"] for e in c.get("effects") or [] if e["effect"] == SET_FLAG]
    return list(dict.fromkeys(set_)), list(dict.fromkeys(tested))


# --------------------------------------------------------------------------- a talk


class Talk:
    """One talk between a party fighter and an NPC: the node shown, its reply, what each choice would do, the log.

    `chron` is the chronicle (its world, state and reveal()); `me` and `them` the two sides as traders (their sheets
    and statuses as the place has them now); `npc_fid` the NPC's fighter id; `party` the party's names, `living` how
    many are alive. The provider defaults to the tree; `warn` gets a bad reply's warning.
    """

    def __init__(
        self,
        chron: object,
        npc: Mapping,
        me: TR.Trader,
        them: TR.Trader,
        *,
        npc_fid: str,
        party: Sequence[str],
        provider: Provider | None = None,
        warn: Callable[[str], None] = lambda _w: None,
    ) -> None:
        """A talk with `npc` (its world record) at its dialogue's start."""
        self.chron, self.npc, self.me, self.them, self.npc_fid = chron, npc, me, them, npc_fid
        self.party = list(party)
        self.tree = AuthoredProvider(npc.get("dialogue") or {"start": "", "nodes": []})
        self.provider = provider or self.tree
        self.warn = warn
        self.at: str | None = self.tree.start
        self.said: list[dict] = []
        self.reply = self.ask()

    def ctx(self) -> Ctx:
        """The context of the node the talk is at."""
        chron, npc = self.chron, self.npc
        state, world = chron.state, chron.world  # type: ignore[attr-defined]
        cur = state.get("current") or {}
        shop = npc.get("shop") or {}
        prices = NP.Prices.of(shop) if shop else None
        carry = items_of(self.them.status)
        return Ctx(
            npc={
                "id": npc["id"],
                "name": npc["name"],
                "attitude": npc.get("attitude"),
                "fate": NP.fate(state, npc["id"]),
                "pronoun": NP.pronoun(npc),
                "carry": carry,
                "stock": [s["object"] for s in shop.get("stock") or []],
                "prices": {
                    i["name"]: {"sell": prices.sell(v), "buy": prices.buy(v)}
                    for i in carry
                    if prices is not None and (v := (NP.template(i["name"]) or {}).get("value")) is not None
                },
            },
            place={"id": cur.get("place"), "name": cur.get("name")},
            night=state["clock"] % 2 == 1,
            flags=list(state.get("flags") or []),
            fighter={
                "id": R.fid(self.me.sheet),
                "name": self.me.name,
                "money": R.money_carried(self.me.status),
                "items": items_of(self.me.status),
            },
            party=self.party,
            talk=list(self.said),
            node=self.tree.node(self.at),
            known={
                "objects": {o["name"].lower() for o in R.common_objects()},
                "places": set(world["places"]),
                "nodes": set(self.tree.nodes),
                "arcs": {a["id"] for a in world.get("arcs") or []},
            },
            arcs=list(state.get("arcs") or {}),
        )

    def ask(self) -> dict:
        """The provider's reply for the node the talk is at, validated (a bad one: silence())."""
        return checked_reply(self.provider, self.ctx(), self.warn)

    def sides(self) -> Sides:
        """The two sides as play() takes them."""
        chron = self.chron
        names = {a["id"]: a["name"] for a in chron.world.get("arcs") or []}  # type: ignore[attr-defined]
        return Sides(
            self.me,
            self.them,
            self.npc,
            self.npc_fid,
            len(self.party),
            chron.reveal,  # type: ignore[attr-defined]
            started=set(chron.state.get("arcs") or {}),  # type: ignore[attr-defined]
            arc_name=lambda a: names.get(a, a),
            closed=NP.shop_closed(self.npc, chron.state["clock"]),  # type: ignore[attr-defined]
        )

    def choices(self) -> list[tuple[dict, str | None]]:
        """The reply's choices, each with why it can't be taken (None: it can)."""
        out = []
        for c in self.reply["choices"]:
            got = play(c, self.sides())
            out.append((c, got if isinstance(got, str) else None))
        return out

    def take(self, k: int) -> tuple[dict, Played | str]:
        """Choice `k` played (nothing written): the choice and what it did, or why it can't be taken."""
        c = self.reply["choices"][k]
        return c, play(c, self.sides())

    def fields(self, c: Mapping, played: Played) -> dict:
        """The `talk` entry's fields for choice `c` played."""
        return {
            "fighter": R.fid(self.me.sheet),
            "who": self.me.name,
            "npc": self.npc["id"],
            "whom": self.npc["name"],
            "node": self.at,
            "line": self.reply["line"],
            "choice": c["text"],
            "effects": played.results,
        }

    def go_on(self, c: Mapping, played: Played) -> bool:
        """After choice `c`: the next node asked for (True), or the talk is over (False). The statuses carried on."""
        self.said.append({"line": self.reply["line"], "choice": c["text"]})
        self.me.status, self.them.status = played.fighter, played.npc
        if played.ends or not c.get("go"):
            self.at = None
            return False
        self.at = c["go"]
        self.reply = self.ask()
        return True
