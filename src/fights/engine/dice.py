"""The dice: every roll of the rules, asked for by purpose.

Every die the rules roll goes through a `Dice`: `roll(name, who, spec)` for a die or a sum of dice, `tiebreak(name,
who)` for initiative's tie-break float. `name` says what the roll is for (one of `ROLLS`), `who` is the fighter the
roll is about (the sheet dict). A `Dice` on a seed draws, for each roll, one `randint(1, S)` per die of the spec and,
for a tie-break, one `random()`, so a seed plays the same fight as a bare `random.Random(seed)` asked in that order.

`Scripted` is the tests' dice: a script maps roll names (or `"name:who"` for one fighter's rolls) to values, lists or
`always(v)`; a roll the script doesn't cover raises `UnscriptedRoll` unless the script has an `otherwise`.

`BranchDice` is the AI's: it answers the rolls of one resolution from a script of values and raises `Unrolled` at the
first it has no value for, and `explore()` runs a resolution once for every way its rolls can go, each with its exact
weight: the attack and defense pair as one roll that falls into margin classes, a roll of several dice as its sum
distribution, any other roll as its values. A resolution is pure, so an aborted run leaves nothing behind.
"""

from __future__ import annotations

import random
from collections import deque
from functools import cache
from typing import TYPE_CHECKING, ClassVar, NamedTuple, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping


ROLLS: dict[str, str] = {
    "attack": "the actor's d10 of an opposed roll (a scramble: each clincher's escape die; an area: its one attack)",
    "defense": (
        "the defender's d10 of an opposed roll (a scramble: each clincher's hold die; an area: each one caught's)"
    ),
    "damage": "a hit's damage dice (the action's or the held object's), on the one hit (an area: the first one hit)",
    "heal": "a healing action's dice, on the one healed",
    "use": "a consumable's healing dice (use.heal), on the one it is used on",
    "use_check": "a consumable's check against one of its downsides, on the one it is used on",
    "gear_check": "a worn piece's check against a condition it resists (d10 + its stat), on the wearer",
    "lock_check": "trying a container's lock (d10 + the lock's stat against its dc), on the one who tries",
    "nerve": "the low-HP NRV check after damage, on the one hurt",
    "pass_out": "a submission's pass-out check, on the one held",
    "yield": "a submission's yield check, on the one held",
    "hold_damage": "a hold's end-of-turn damage dice, on the one held",
    "resist": "a compulsion's resist check, on the compelled",
    "cell_check": "a cell effect's check (enter, shoved, stay), on the one on the cell",
    "cell_damage": "a cell effect's damage dice, on the one on the cell",
    "fall_check": "a fall's AGI check, on the one falling",
    "spread": "a clinch partner's AGI check against catching fire from a burning fighter, on the partner",
    "fall_damage": "a fall's d6s, one roll of {levels}d6, on the one falling",
    "jump_distance": "a jump's distance check (d10 + AGI against 4 x its length + 1), on the one jumping",
    "jump_precision": "a jump's precision check (d10 + AGI against 2 + 2 x its length), on the one jumping",
    "jump_scatter": "where a jump off target lands, among the free cells round the mark (1d<cells>), on the jumper",
    "area_precision": (
        "an aimed area's precision check (d10 + its attack stat and precision against 2 + 2 x the distance up to 4, "
        "+1 per further 6 cells), on the actor"
    ),
    "area_scatter": (
        "where an aimed area off the mark lands, among the cells within its spread (1d<cells>), on the actor"
    ),
    "initiative": "a fighter's initiative d10 (and its tie-break)",
    "mend_check": "a mend step's check (d10 + the actor's stat), on the one mending",
    "encounter": "a chronicle's d100 for an encounter (a sleep, a long turn), about nobody",
    "encounter_pick": "a chronicle's pick of an encounter table's entry (1d<total weight>), about nobody",
    "camp_cell": "a chronicle's pick of a party fighter's cell in an encounter's party_zone (1d<free cells>)",
    "roam": "a chronicle's pick of a wandering group token's cell among those it reaches (1d<cells>), on the token",
    "roam_spawn": "a chronicle's pick of a beaten group token's cell when it comes back (1d<home cells>), on the token",
    "haggle": "a party fighter's haggle with a shopkeeper (d10 + WIT against the shop's haggle_dc), on the haggler",
}
DEFAULT_TIE = 0.5  # a scripted tie-break nobody scripted


class Source(Protocol):
    """Where a `Dice` takes its faces: a `random.Random`, the `random` module, or anything with the two calls."""

    def randint(self, a: int, b: int) -> int:
        """A random integer from `a` to `b`."""
        ...

    def random(self) -> float:
        """A random float in [0, 1)."""
        ...


class Asked(NamedTuple):
    """One roll as a `Dice` served it: what it was for, whose it was (the fighter's name), the spec, the value."""

    name: str
    who: str | None
    spec: str
    value: int | float


class UnscriptedRoll(AssertionError):  # noqa: N818  the name the spec and the tests use
    """A roll the test's script doesn't cover."""


class LeftoverRolls(AssertionError):  # noqa: N818  the name the spec and the tests use
    """Scripted values the test never rolled."""


def parse(spec: str) -> tuple[int, int]:
    """`spec` ("NdS", N optional) as (N, S)."""
    n, sides = spec.lower().split("d")
    return int(n or 1), int(sides)


def check_name(name: str) -> None:
    """Refuse a roll name outside ROLLS (ValueError naming it)."""
    if name not in ROLLS:
        msg = f"unknown roll {name!r} (known: {', '.join(ROLLS)})"
        raise ValueError(msg)


def who_name(who: dict | None) -> str | None:
    """The fighter a roll is about, as its name (None for a roll about nobody)."""
    return None if who is None else who.get("name")


class Dice:
    """The rules' dice: each roll asked for by name and by fighter, each face drawn from `source`."""

    def __init__(self, source: Source | int | None = None, *, record: bool = False) -> None:
        """Dice on `source`: an int seeds a `random.Random`, None is the `random` module (unseeded).

        `record`: keep every roll in `asked`.
        """
        if source is None:
            source = random
        elif isinstance(source, int):
            source = random.Random(source)
        self.source: Source = source
        self.draws = 0
        self.asked: list[Asked] | None = [] if record else None

    def draw(self, name: str, who: dict | None, sides: int) -> int:  # noqa: ARG002  a subclass draws by name
        """One die of `sides` faces for the roll `name` about `who`: `source.randint(1, sides)`."""
        self.draws += 1
        return self.source.randint(1, sides)

    def total(self, name: str, who: dict | None, spec: str) -> int:
        """The sum of the dice of `spec`, one draw() each, in order."""
        n, sides = parse(spec)
        return sum(self.draw(name, who, sides) for _ in range(n))

    def roll(self, name: str, who: dict | None, spec: str = "1d10") -> int:
        """The roll `name` (one of ROLLS) about `who`: the sum of the dice of `spec`."""
        check_name(name)
        v = self.total(name, who, spec)
        self.note(name, who, spec, v)
        return v

    def tiebreak(self, name: str, who: dict | None) -> float:
        """The tie-break float of the roll `name` about `who`: `source.random()`."""
        check_name(name)
        self.draws += 1
        v = self.source.random()
        self.note(name, who, "tiebreak", v)
        return v

    def pair(self, actor: dict, target: dict, diff: int, marks: tuple[int, ...]) -> tuple[int, int]:  # noqa: ARG002
        """The attack die of `actor` and the defense die of `target`, in that order: two rolls.

        `diff` (the attack's modifiers less the defense's) and `marks` (the margins where the outcome changes) say what
        the pair will be used for; only a `BranchDice` looks at them.
        """
        return self.roll("attack", actor), self.roll("defense", target)

    def note(self, name: str, who: dict | None, spec: str, value: float) -> None:
        """Record a roll in `asked` when recording."""
        if self.asked is not None:
            self.asked.append(Asked(name, who_name(who), spec, value))

    def names(self) -> list[str]:
        """The names of the rolls asked so far, in order (recorded dice only)."""
        return [x.name for x in self.asked or []]


class Always(NamedTuple):
    """A scripted value that never runs out."""

    value: int


def always(v: int) -> Always:
    """A scripted value every roll of its key gets, never used up."""
    return Always(v)


def _key_name(key: str) -> str:
    """The roll name of a script key ("defense:C" -> "defense")."""
    return key.split(":", 1)[0]


def _entry_of(v: object, *, single: type | None = None) -> deque | Always:
    """A script value as its entry: always() as is, a list as a queue, one value as a queue of one (or `single`)."""
    if isinstance(v, Always):
        return v
    if isinstance(v, (list, tuple)):
        return deque(v)
    return single(v) if single else deque([v])


class Scripted(Dice):
    """The tests' dice: rolls served from a script by name, never by draw order.

    A script maps a roll name (or `"name:who"`, a roll about that fighter only, used before the plain key) to a
    value (one roll: a die's face, or a damage or heal roll's total), a list (consumed in the order that name is
    drawn) or always(v). A roll the script doesn't cover raises UnscriptedRoll, unless `otherwise` is given: a Dice
    the uncovered rolls come from, or a face every uncovered die shows (clamped to the die). Tie-breaks come from
    `ties` (a float, a list, or a dict keyed like the script), else from `otherwise` when it is a Dice, else 0.5.
    `spare`: values left unrolled at the end of the test don't fail it.
    """

    live: ClassVar[list[Scripted] | None] = None  # the scripts built during the running test (the leftover check)

    def __init__(
        self,
        script: Mapping[str, int | list[int] | Always] | None = None,
        *,
        ties: float | list[float] | Mapping[str, float | list[float]] | None = None,
        otherwise: Dice | int | None = None,
        spare: bool = False,
    ) -> None:
        """A script (see the class); unknown roll names in its keys fail here."""
        super().__init__(random.Random(0), record=True)
        script = dict(script or {})
        tie_table = ties if isinstance(ties, dict) else ({} if ties is None else {"": ties})
        for key in [*script, *tie_table]:
            if key:
                check_name(_key_name(key))
        self.script: dict[str, deque | Always] = {k: _entry_of(v) for k, v in script.items()}
        self.ties: dict[str, deque | Always] = {k: _entry_of(v, single=Always) for k, v in tie_table.items()}
        self.otherwise = otherwise
        self.spare = spare
        if Scripted.live is not None:
            Scripted.live.append(self)

    def _entry(self, table: dict, name: str, who: dict | None) -> deque | Always | None:
        """The script entry a roll `name` about `who` takes: the qualified key first, then the plain one."""
        keys = [f"{name}:{who.get(k)}" for k in ("_id", "name") if who is not None and who.get(k) is not None]
        for key in [*keys, name]:
            got = table.get(key)
            if isinstance(got, Always) or got:
                return got
        return None

    def roll(self, name: str, who: dict | None, spec: str = "1d10") -> int:
        """The roll `name` about `who`, from the script (see the class)."""
        check_name(name)
        n, sides = parse(spec)
        got = self._entry(self.script, name, who)
        if got is None:
            v = self._unscripted(name, who, spec, n, sides)
        else:
            v = got.value if isinstance(got, Always) else got.popleft()
            if not n <= v <= n * sides:
                msg = f"scripted {name} {v} for {who_name(who)} outside {spec} ({n}..{n * sides})"
                raise AssertionError(msg)
            self.draws += n
        self.note(name, who, spec, v)
        return v

    def _unscripted(self, name: str, who: dict | None, spec: str, n: int, sides: int) -> int:
        """A roll the script doesn't cover: from `otherwise`, else UnscriptedRoll."""
        if isinstance(self.otherwise, Dice):
            self.draws += n
            return self.otherwise.roll(name, who, spec)
        if self.otherwise is not None:
            self.draws += n
            return n * max(1, min(sides, self.otherwise))
        held = ", ".join(self.script) or "nothing"
        msg = f"unscripted roll: {name} for {who_name(who)} ({spec}); scripted: {held}"
        raise UnscriptedRoll(msg)

    def tiebreak(self, name: str, who: dict | None) -> float:
        """The tie-break of `name` about `who`: from `ties` (keyed like the script), else `otherwise`, else 0.5."""
        check_name(name)
        got = self._entry(self.ties, name, who) or self._entry(self.ties, "", None)
        if got is None and isinstance(self.otherwise, Dice):
            v = self.otherwise.tiebreak(name, who)
        elif got is None:
            v = DEFAULT_TIE
        else:
            v = got.value if isinstance(got, Always) else got.popleft()
        self.note(name, who, "tiebreak", v)
        return v

    def leftovers(self) -> list[str]:
        """The scripted values never rolled, as "name value" (always() aside)."""
        return [f"{k} {v}" for k, q in self.script.items() if not isinstance(q, Always) for v in q]

    def exhausted(self) -> bool:
        """Whether every scripted value has been rolled (always() aside)."""
        return not self.leftovers()


def check_leftovers(scripts: Iterable[Scripted]) -> None:
    """Raise LeftoverRolls naming every value the `scripts` (but the spare ones) never rolled."""
    left = [x for s in scripts if not s.spare for x in s.leftovers()]
    if left:
        msg = f"never rolled: {', '.join(left)}"
        raise LeftoverRolls(msg)


# --------------------------------------------------------------------------- exact branches


@cache  # pure, and asked for the same few specs over and over
def sum_dist(spec: str) -> tuple[tuple[int, float], ...]:
    """The exact distribution of the sum of dice like "2d6" (a bare "d6" is one die): (value, chance) by value."""
    n, sides = parse(spec)
    dist: dict[int, float] = {0: 1.0}
    for _ in range(n):
        nxt: dict[int, float] = {}
        for total, p in dist.items():
            for face in range(1, sides + 1):
                nxt[total + face] = nxt.get(total + face, 0.0) + p / sides
        dist = nxt
    return tuple(sorted(dist.items()))


PAIRS = 100  # the d10 against d10 pairs of an opposed roll


@cache  # a deep AI turn asks about 20,000 times for a few dozen different rolls
def margin_classes(diff: int, marks: tuple[int, ...]) -> tuple[tuple[int, int, tuple[int, int]], ...]:
    """The classes of an opposed roll d10 + a against d10 + b, with a - b = `diff`, by their margin.

    (lowest margin of the class, pairs of the 100 that fall in it, one pair of dice in it), the miss first. A miss is a
    margin of 0 or less (its lowest margin is 0); the first margin above 0 and every mark of `marks` (margins above
    1, sorted) start a class. The pair is the first in dice order, so margins inside a class are all alike to the
    rules (`marks` holds every margin they tell apart).
    """
    cuts = [1, *[m for m in marks if m > 1]]
    found: dict[int, list] = {}
    for x in range(1, 11):
        for y in range(1, 11):
            margin = x + diff - y
            k = 0 if margin <= 0 else max(i for i, m in enumerate(cuts, 1) if margin >= m)
            hit = found.setdefault(k, [0, (x, y)])
            hit[0] += 1
    lows = [0, *cuts]
    return tuple((lows[k], n, pair) for k, (n, pair) in sorted(found.items()))


@cache
def hit_chance(diff: int) -> float:
    """The chance that d10 + a beats d10 + b, with a - b = `diff`: a margin above 0, exact."""
    return sum(n for low, n, _ in margin_classes(diff, ()) if low > 0) / PAIRS


class Unrolled(Exception):  # noqa: N818  a signal, not an error
    """A roll a `BranchDice` has no value for: its key `(name, fighter id, k)`, its spec and how to split a pair.

    `k` counts the rolls of that name about that fighter in the resolution. `diff` and `marks` are a pair's (see
    `Dice.pair()`); `spec` is the dice of any other roll.
    """

    def __init__(self, key: tuple, spec: str = "", diff: int = 0, marks: tuple[int, ...] = ()) -> None:
        """The roll `key` of dice `spec`."""
        super().__init__(f"unrolled: {key} {spec}")
        self.key, self.spec, self.diff, self.marks = key, spec, diff, marks

    def branches(self) -> list[tuple[float, object]]:
        """Every way the roll can go: (chance, value). A pair's value is `(attack die, defense die)`."""
        if self.key[0] == "pair":
            return [(n / PAIRS, pair) for _, n, pair in margin_classes(self.diff, self.marks)]
        return [(p, v) for v, p in sum_dist(self.spec)]


class BranchDice(Dice):
    """Dice that answer from a script and stop a resolution at the first roll the script has no value for.

    The script maps `(name, fighter id, k)` (the k-th roll of that name about that fighter, from 0) to a value, and
    `("pair", attacker id, k)` to a pair of dice. Nothing is drawn: there is no random generator, and a tie-break or a
    `random()` is a bug in a suggestion (initiative is not rolled in a turn).
    """

    def __init__(self, script: Mapping[tuple, object]) -> None:
        """Dice that answer from `script`."""
        self.source = None  # type: ignore[assignment]  nothing is drawn
        self.draws = 0
        self.asked = None
        self.script = script
        self.counts: dict[tuple, int] = {}

    def _key(self, name: str, who: dict | None) -> tuple:
        """The key of the next roll `name` about `who`."""
        base = (name, None if who is None else who.get("_id") or who.get("name"))
        k = self.counts.get(base, 0)
        self.counts[base] = k + 1
        return (*base, k)

    def roll(self, name: str, who: dict | None, spec: str = "1d10") -> int:
        """The scripted value of this roll, or `Unrolled`."""
        check_name(name)
        key = self._key(name, who)
        if key not in self.script:
            raise Unrolled(key, spec)
        self.draws += parse(spec)[0]
        return self.script[key]  # type: ignore[return-value]

    def pair(self, actor: dict, target: dict, diff: int, marks: tuple[int, ...]) -> tuple[int, int]:  # noqa: ARG002
        """The scripted pair of dice of this contest, or `Unrolled` with what it takes to split it."""
        key = self._key("pair", actor)
        if key not in self.script:
            raise Unrolled(key, "", diff, marks)
        self.draws += 2
        return self.script[key]  # type: ignore[return-value]

    def tiebreak(self, name: str, who: dict | None) -> float:
        """Refused: a suggestion draws no random numbers."""
        msg = f"a suggestion draws no random numbers (tiebreak {name} for {who_name(who)})"
        raise TypeError(msg)

    def random(self) -> float:
        """Refused: a suggestion draws no random numbers."""
        msg = "a suggestion draws no random numbers"
        raise TypeError(msg)


def explore[T](run: Callable[[BranchDice], T], script: Mapping[tuple, object] | None = None) -> list[tuple[float, T]]:
    """`run` once for every way its rolls can go: (chance, its result), the chances summing to 1.

    `run(dice)` resolves something on the `BranchDice` it is given, starting from nothing each time (a resolution is
    pure). The first roll with no value splits the run in its ways (Unrolled.branches()), each run again with that
    value scripted, until every run completes.
    """
    out: list[tuple[float, T]] = []
    todo: list[tuple[float, Mapping[tuple, object]]] = [(1.0, dict(script or {}))]
    while todo:
        w, scripted = todo.pop()
        try:
            result = run(BranchDice(scripted))
        except Unrolled as u:
            todo.extend((w * p, {**scripted, u.key: v}) for p, v in reversed(u.branches()))
        else:
            out.append((w, result))
    return out
