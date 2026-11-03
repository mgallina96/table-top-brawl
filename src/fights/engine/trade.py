"""Trade (the trade change): giving between companions, buying and selling with anyone else, free of Textual.

Trade is not a rules action: no roll, no step, no turn, and the AI never trades. Two inventories (the held object
and the pack; worn gear is not traded) are laid side by side and items are moved from one to the other: between
party fighters for free, with anyone else for the item's `value` times the count moved, paid in money from the payer's
pack, then hand. This module decides who may trade with whom (`partners()`, `world_partners()`), what an item costs
(`price()`), why it can't move (`problem()`), moves it (`move()`), plays a list of moves on two statuses (`apply()`),
keeps a panel's session on copies (`Deal`) and says a settled trade in words (`told()`).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fights.engine import peace as PC
from fights.engine import resolve as R
from fights.engine.state import Fighter, copy_status

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping, Sequence

    from fights.engine.npcs import Prices

HUMANOID = "humanoid"
HAND, PACK = "holding", "pack"  # where an item is: the hand or the pack
NOT_FOR_SALE = "not for sale"
PAYMENT_ONLY = "money moves only as payment"
TOO_BULKY = "too bulky for a pack"
NOTHING_LEFT = "none left to move"
SOME = 10  # "some bandages" from here, "a few" below (money_words()'s rule)
TWO = 2


# --------------------------------------------------------------------------- who trades with whom


def trades(c: dict) -> bool:
    """`c` can trade: up (on the map, able to act), humanoid and not a fixture."""
    return PC.up(c) and R.creature_type(c) == HUMANOID and not R.fixed(c)


def hostile_ids(chars: Iterable[dict], party: Collection[str], refs: Mapping[str, str], hostile: Iterable[str]) -> set:
    """The fighters a party won't trade with: the place's hostile presets and whoever the party provoked.

    `hostile` are preset ids (the place's facts); a fighter whose `provoked_by` holds a party fighter is hostile too, as
    `peace.facts()` would write them.
    """
    out = {refs[p] for p in hostile if p in refs}
    out |= {R.fid(c) for c in chars if set(R.st(c).get("provoked_by") or []) & set(party)}
    return out


def partners(
    c: dict,
    chars: Sequence[dict],
    party: Collection[str],
    *,
    hostile: Collection[str] = (),
    attitudes: Mapping[str, str] | None = None,
    grid: dict | None = None,
) -> list[dict]:
    """The fighters party fighter `c` may trade with in peace, in roster order.

    Up, humanoid, at striking or clinch distance, and a party fighter or non-hostile: not in `hostile` (fighter ids)
    and with an attitude (`attitudes`, the fight's overrides, else the sheet's) other than aggressive.
    """
    if R.fid(c) not in party or not trades(c):
        return []
    out = []
    for o in chars:
        if o is c or R.fid(o) == R.fid(c) or not trades(o) or R.band_between(c, o, grid) == "apart":
            continue
        if R.fid(o) not in party:
            att = (attitudes or {}).get(R.fid(o)) or o.get("attitude") or PC.AGGRESSIVE
            if R.fid(o) in hostile or att == PC.AGGRESSIVE:
                continue
        out.append(o)
    return out


def world_partners(fid: str, living: Sequence[str], kinds: Mapping[str, str]) -> list[str]:
    """Who living party fighter `fid` may trade with on the world map: every other living humanoid of the party.

    `kinds` are the party's creature types by fighter id (absent: humanoid).
    """
    if fid not in living or kinds.get(fid, HUMANOID) != HUMANOID:
        return []
    return [n for n in living if n != fid and kinds.get(n, HUMANOID) == HUMANOID]


# --------------------------------------------------------------------------- prices and moves


def price(o: dict, n: int | None = None, *, free: bool = False) -> int:
    """What `n` of item `o` cost (default: all of it): its `value` (0 without one) times the count; 0 when `free`."""
    if free:
        return 0
    return (o.get("value") or 0) * (R.count_of(o) if n is None else n)


@dataclass
class Trader:
    """One side of a trade: a sheet, a status (the deal's own copy) and whether they are a party fighter."""

    sheet: Mapping
    status: dict
    party: bool

    @property
    def name(self) -> str:
        """The trader's name."""
        return self.sheet["name"]

    @property
    def fighter(self) -> Fighter:
        """The trader as the rules read one (capacity, pack load), over the same status."""
        return Fighter.stub(self.sheet, self.status)


@dataclass(frozen=True)
class Item:
    """An item a side can move: where it is (HAND or PACK), its index in the pack (None for the hand), the record."""

    where: str
    index: int | None
    obj: dict


def items(status: Mapping) -> list[Item]:
    """What a status can trade: the held object, then the pack's items (worn gear never)."""
    out = [Item(HAND, None, status["holding"])] if status.get("holding") else []
    return out + [Item(PACK, i, o) for i, o in enumerate(status.get("pack") or [])]


def problem(giver: Trader, receiver: Trader, item: Item, n: int | None = None, *, paid: bool = True) -> str | None:
    """Why `n` of `item` (default all) can't go from `giver` to `receiver` now (None: it can).

    Money with someone who isn't a party fighter moves only as payment; an item with no `value` on such a side is not
    for sale; it must fit the receiver's pack (a bulky object never does); the payer must afford its price (`paid`:
    a shop's deal checks the net payment instead, Deal.problem()).
    """
    free = giver.party and receiver.party
    o, n = item.obj, R.count_of(item.obj) if n is None else n
    if n < 1 or n > R.count_of(o):
        return NOTHING_LEFT
    if (why := _kind_problem(giver, o, free=free)) is not None:
        return why
    part = R.with_count(o, n) if R.stackable(o) else o
    taker = receiver.fighter
    if R.fits_count(taker, part) < n:
        return f"no room: pack {R.pack_load(taker)}/{R.capacity(taker)}"
    cost = price(o, n, free=free) if paid else 0
    if cost > (have := R.money_carried(receiver.status)):
        return f"can't afford: {R.money_label(cost)}, {receiver.name} has {R.money_label(have)}"
    return None


def _kind_problem(giver: Trader, o: dict, *, free: bool) -> str | None:
    """problem()'s checks of the item itself: money only as payment, not for sale, too bulky for a pack."""
    if not free and R.is_money(o):
        return PAYMENT_ONLY
    if not free and not giver.party and o.get("value") is None:
        return NOT_FOR_SALE
    if R.BULKY in o.get("tags", []) or R.container(o):
        return TOO_BULKY
    return None


def _take(status: dict, item: Item, n: int) -> dict:
    """`n` of `item` taken out of `status` (the hand left empty, the pack's entry gone or smaller); the part taken."""
    part, rest = R.split_stack(item.obj, n)
    if item.where == HAND:
        status["holding"] = rest
    else:
        pack = list(status.get("pack") or [])
        if rest is None:
            del pack[item.index]
        else:
            pack[item.index] = rest
        status["pack"] = pack
    return part


def _give(status: dict, o: dict) -> None:
    """`o` put into `status`'s pack, merged into the same stack."""
    pack = list(status.get("pack") or [])
    R.add_to(pack, o)
    status["pack"] = pack


give_to = _give  # a dialogue's `give` and `take` put what changes hands into the pack like a trade


def take_named(status: dict, name: str, n: int) -> list[dict]:
    """`n` of the object called `name` taken out of `status` (its pack first, then the hand): the parts taken."""
    out: list[dict] = []
    left = n
    while left > 0:
        found = [x for x in items(status) if x.obj["name"].lower() == name.lower()]
        if not found:
            break
        x = next((y for y in found if y.where == PACK), found[0])
        take = min(left, R.count_of(x.obj))
        out.append(_take(status, x, take))
        left -= take
    return out


def pay(payer: dict, payee: dict, amount: int) -> None:
    """`amount` of money from `payer`'s status (the pack's money first, then the hand's) into `payee`'s pack."""
    left = amount
    while left > 0:
        found = next((x for x in items(payer) if x.where == PACK and R.is_money(x.obj)), None)
        if found is None:
            found = next((x for x in items(payer) if R.is_money(x.obj)), None)
        if found is None:
            return
        take = min(left, R.count_of(found.obj))
        _give(payee, _take(payer, found, take))
        left -= take


def move(giver: Trader, receiver: Trader, item: Item, n: int | None = None) -> str | None:
    """`n` of `item` (default all) moved from `giver` into `receiver`'s pack, its price paid back; or why it can't."""
    if (why := problem(giver, receiver, item, n)) is not None:
        return why
    n = R.count_of(item.obj) if n is None else n
    cost = price(item.obj, n, free=giver.party and receiver.party)
    _give(receiver.status, _take(giver.status, item, n))
    pay(receiver.status, giver.status, cost)
    return None


def apply(a: Trader, b: Trader, moves: Iterable[tuple[int, int, int | None]]) -> tuple[dict, dict]:
    """The two statuses after `moves` ((side 0 or 1, index in that side's items(), count or None for all)).

    Pure: `a` and `b` are not changed. A move that can't be made raises ValueError with the reason.
    """
    sides = (Trader(a.sheet, copy_status(a.status), a.party), Trader(b.sheet, copy_status(b.status), b.party))
    for k, idx, n in moves:
        giver, receiver = sides[k], sides[1 - k]
        if (why := move(giver, receiver, items(giver.status)[idx], n)) is not None:
            raise ValueError(why)
    return sides[0].status, sides[1].status


# --------------------------------------------------------------------------- a panel's session


def _counts(status: Mapping) -> Counter:
    """How many of each item (by name) a status holds and packs, money aside."""
    out: Counter = Counter()
    for x in items(status):
        if not R.is_money(x.obj):
            out[x.obj["name"]] += R.count_of(x.obj)
    return out


class Deal:
    """A trade panel's session: the two sides on copies of their statuses; nothing touches a state until settled.

    With a shopkeeper (`prices`, side 1 the shop) nothing is paid while the panel is open: the payment is the net
    exchange's, computed once (payment()), so an item moved and moved back costs nothing; statuses() settles it.
    """

    def __init__(self, a: Trader, b: Trader, prices: Prices | None = None) -> None:
        """A deal between `a` (the acting party fighter) and `b` (a shop when `prices`); their statuses are copied."""
        self.before = (copy_status(a.status), copy_status(b.status))
        self.sides = (Trader(a.sheet, copy_status(a.status), a.party), Trader(b.sheet, copy_status(b.status), b.party))
        self.free = a.party and b.party
        self.prices = None if self.free else prices

    @property
    def shop(self) -> bool:
        """The deal is with a shopkeeper (net settlement at its prices)."""
        return self.prices is not None

    def unit_price(self, k: int, o: Mapping) -> int:
        """What one of side `k`'s object `o` costs: free between companions, a shop's price, else its `value`."""
        if self.free:
            return 0
        if self.prices is None:
            return o.get("value") or 0
        return self.prices.sell(o.get("value")) if k == 1 else self.prices.buy(o.get("value"))

    def items(self, k: int) -> list[Item]:
        """Side `k`'s items (the hand, then the pack)."""
        return items(self.sides[k].status)

    def problem(self, k: int, item: Item, n: int | None = None) -> str | None:
        """Why `n` of side `k`'s `item` can't go to the other side now (None: it can).

        With a shop the payer must afford the net payment the move would leave (the running net, not each move).
        """
        if not self.shop:
            return problem(self.sides[k], self.sides[1 - k], item, n)
        if (why := problem(self.sides[k], self.sides[1 - k], item, n, paid=False)) is not None:
            return why
        n = R.count_of(item.obj) if n is None else n
        owed = self.payment((k, item.obj["name"], n))
        payer = 0 if owed > 0 else 1
        have = R.money_carried(self.sides[payer].status)
        if abs(owed) > have:
            return f"can't afford: {R.money_label(abs(owed))}, {self.sides[payer].name} has {R.money_label(have)}"
        return None

    def move(self, k: int, item: Item, n: int | None = None) -> str | None:
        """`n` of side `k`'s `item` moved to the other side, paid for (a shop: at the end); or why it can't."""
        if not self.shop:
            return move(self.sides[k], self.sides[1 - k], item, n)
        if (why := self.problem(k, item, n)) is not None:
            return why
        n = R.count_of(item.obj) if n is None else n
        _give(self.sides[1 - k].status, _take(self.sides[k].status, item, n))
        return None

    def value_of(self, name: str) -> int | None:
        """The `value` of the object called `name`, from any record of it on either side, before or now."""
        for status in (*self.before, *(s.status for s in self.sides)):
            for x in items(status):
                if x.obj["name"] == name:
                    return x.obj.get("value")
        return None

    def payment(self, moving: tuple[int, str, int] | None = None) -> int:
        """What side 0 owes the shop for the net exchange (negative: the shop owes them), a move `moving` added.

        `moving` is (side, name, count) of a move not made yet. Each object's net count to side 0 costs the shop's
        selling price apiece; each one's net count away pays its buying price.
        """
        if self.prices is None:
            return 0
        diff = _counts(self.sides[0].status)
        diff.subtract(_counts(self.before[0]))
        if moving is not None:
            k, name, n = moving
            diff[name] += n if k == 1 else -n
        total = 0
        for name, d in diff.items():
            v = self.value_of(name)
            total += d * self.prices.sell(v) if d > 0 else d * self.prices.buy(v)
        return total

    def money(self, k: int) -> int:
        """The money side `k` carries now (a shop's deal: as it will be once the net is paid)."""
        carried = R.money_carried(self.sides[k].status)
        owed = self.payment()
        return carried - owed if k == 0 else carried + owed

    def balance(self) -> int:
        """The money side 0 has gained (negative: paid) since the panel opened."""
        return self.money(0) - R.money_carried(self.before[0])

    def exchange(self) -> dict:
        """The net exchange from side 0's view: {gave, got (each [{name, count[, money]}]), paid, received}.

        Between party fighters money is an item like any other (in gave and got); with anyone else it is the payment.
        """
        diff = _counts(self.sides[0].status)
        diff.subtract(_counts(self.before[0]))
        gave = [{"name": n, "count": -d} for n, d in diff.items() if d < 0]
        got = [{"name": n, "count": d} for n, d in diff.items() if d > 0]
        cash = self.balance()
        paid, received = (0, 0) if self.free else (max(0, -cash), max(0, cash))
        if self.free and cash:
            money = {"name": R.MONEY, "count": abs(cash), "money": True}
            (got if cash > 0 else gave).append(money)
        return {"gave": gave, "got": got, "paid": paid, "received": received}

    def changed(self) -> bool:
        """Something went either way (a thing taken and put back is nothing)."""
        ex = self.exchange()
        return bool(ex["gave"] or ex["got"] or ex["paid"] or ex["received"])

    def statuses(self) -> tuple[dict, dict]:
        """The two sides' statuses as the deal leaves them (copies; a shop's net payment made)."""
        mine, theirs = copy_status(self.sides[0].status), copy_status(self.sides[1].status)
        owed = self.payment()
        if owed > 0:
            pay(mine, theirs, owed)
        elif owed < 0:
            pay(theirs, mine, -owed)
        return mine, theirs


# --------------------------------------------------------------------------- words


def plural(name: str) -> str:
    """The plural of an item's name ("bandages", "painkillers" as it is)."""
    if name.endswith("s"):
        return name
    return name + ("es" if name.endswith(("sh", "ch", "x")) else "s")


def thing_words(name: str, n: int, *, money: bool = False) -> str:
    """`n` of an item in words, no digits: "a kitchen knife", "painkillers", "two bandages", "a few bandages".

    Money as the narrator says it ("a few dollars").
    """
    if money:
        return R.money_words(n)
    if n == 1:
        if name.endswith("s") and not name.endswith("ss"):
            return name
        return ("an " if name[:1].lower() in "aeiou" else "a ") + name
    if n == TWO:
        return "two " + plural(name)
    return ("a few " if n < SOME else "some ") + plural(name)


def list_words(parts: Sequence[str]) -> str:
    """Words joined: "a", "a and b", "a, b and c"."""
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _things(rows: Iterable[Mapping]) -> tuple[str, bool]:
    """A direction's items in words, and whether it is money alone."""
    rows = list(rows)
    words = [thing_words(r["name"], r.get("count") or 1, money=bool(r.get("money"))) for r in rows]
    return list_words(words), bool(rows) and all(r.get("money") for r in rows)


def told(row: Mapping) -> list[str]:
    """A `trade` entry in words, a line per direction (buys / sells, or gives between companions), no amount said."""
    who = row.get("who") or row.get("fighter") or "someone"
    whom = PC.preset_words(row["partner"]) if row.get("preset") else row.get("whom") or row.get("partner") or "someone"
    out = []
    for rows, buying in ((row.get("got") or [], True), (row.get("gave") or [], False)):
        if not rows:
            continue
        what, cash = _things(rows)
        if not row.get("free"):
            out.append(f"{who} buys {what} from {whom}." if buying else f"{who} sells {what} to {whom}.")
            continue
        giver, taker = (whom, who) if buying else (who, whom)
        out.append(f"{giver} gives {taker} {what}." if cash else f"{giver} gives {what} to {taker}.")
    return [w[:1].upper() + w[1:] for w in out]


def entry_fields(deal: Deal, a: Mapping, b: Mapping, partner: str, *, preset: bool = False) -> dict:
    """A settled deal's `trade` entry fields: who, with whom (a fighter or a preset id), what went each way."""
    return {
        "fighter": a["_id"],
        "partner": partner,
        "who": a["name"],
        "whom": b["name"],
        **({"preset": True} if preset else {}),
        **({"free": True} if deal.free else {}),
        **deal.exchange(),
    }
