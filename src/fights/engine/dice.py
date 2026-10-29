"""The dice: every roll of the rules, asked for by purpose.

Every die the rules roll goes through a `Dice`: `roll(name, who, spec)` for a die or a sum of dice, `tiebreak(name,
who)` for initiative's tie-break float. `name` says what the roll is for (one of `ROLLS`), `who` is the fighter the
roll is about (the sheet dict). A `Dice` on a seed draws, for each roll, one `randint(1, S)` per die of the spec and,
for a tie-break, one `random()`, so a seed plays the same fight as a bare `random.Random(seed)` asked in that order.

`Scripted` is the tests' dice: a script maps roll names (or `"name:who"` for one fighter's rolls) to values, lists or
`always(v)`; a roll the script doesn't cover raises `UnscriptedRoll` unless the script has an `otherwise`.
"""

from __future__ import annotations

import random
from collections import deque
from typing import TYPE_CHECKING, ClassVar, NamedTuple, Protocol

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

ROLLS: dict[str, str] = {
    "attack": "the actor's d10 of an opposed roll (a scramble: each clincher's escape die)",
    "defense": "the defender's d10 of an opposed roll (a scramble: each clincher's hold die)",
    "damage": "a hit's damage dice (the action's or the held object's), on the one hit",
    "heal": "a healing action's dice, on the one healed",
    "nerve": "the low-HP NRV check after damage, on the one hurt",
    "pass_out": "a submission's pass-out check, on the one held",
    "yield": "a submission's yield check, on the one held",
    "hold_damage": "a hold's end-of-turn damage dice, on the one held",
    "resist": "a compulsion's resist check, on the compelled",
    "cell_check": "a cell effect's check (enter, shoved, stay), on the one on the cell",
    "cell_damage": "a cell effect's damage dice, on the one on the cell",
    "fall_check": "a fall's AGI check, on the one falling",
    "fall_damage": "a fall's d6s, one roll of {levels}d6, on the one falling",
    "initiative": "a fighter's initiative d10 (and its tie-break)",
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


class UnscriptedRoll(AssertionError):
    """A roll the test's script doesn't cover."""


class LeftoverRolls(AssertionError):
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
    `ties` (a float, a list, or a dict keyed like the script), else 0.5. `spare`: values left unrolled at the end of
    the test don't fail it.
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
        """The tie-break of `name` about `who`: from `ties` (keyed like the script, or "" for any), else 0.5."""
        check_name(name)
        got = self._entry(self.ties, name, who) or self._entry(self.ties, "", None)
        if got is None:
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


class Sequence(Scripted):
    """TEMPORARY positional mode (the migration of the tests): values served die by die in draw order."""

    def __init__(self, *values: int, random_values: Iterable[float] = (), otherwise: Dice | None = None) -> None:
        """The old ScriptedRNG(*values, random_values=...); `otherwise`: where draws go once the values run out."""
        import sys

        super().__init__({}, spare=True, otherwise=otherwise)
        self.values = deque(values)
        self.random_values = deque(random_values)
        self.calls: list[tuple[int, int]] = []
        self.rolls: list[list] = []
        self.initial = list(values)
        f = sys._getframe(1)
        while f is not None and f.f_code.co_filename.endswith(("dice.py", "conftest.py")):
            f = f.f_back
        self.site = (f.f_code.co_filename, f.f_lineno) if f is not None else None

    def draw(self, name: str, who: dict | None, sides: int) -> int:
        """The next value, checked against the die."""
        self.calls.append((1, sides))
        if not self.values and self.otherwise is not None:
            return self.otherwise.draw(name, who, sides)
        if not self.values:
            msg = f"ScriptedRNG ran out of values (randint(1, {sides}))"
            raise AssertionError(msg)
        v = self.values.popleft()
        if not 1 <= v <= sides:
            msg = f"scripted value {v} outside randint(1, {sides})"
            raise AssertionError(msg)
        self.draws += 1
        return v

    def roll(self, name: str, who: dict | None, spec: str = "1d10") -> int:
        """The roll, die by die from the values; recorded with the values it took."""
        check_name(name)
        n, sides = parse(spec)
        took = [self.draw(name, who, sides) for _ in range(n)]
        self.rolls.append([name, who_name(who), who.get("_id") if who else None, spec, took])
        v = sum(took)
        self.note(name, who, spec, v)
        return v

    def tiebreak(self, name: str, who: dict | None) -> float:
        """The next random value, else 0.5."""
        check_name(name)
        if self.random_values:
            v = self.random_values.popleft()
        elif self.otherwise is not None:
            v = self.otherwise.tiebreak(name, who)
        else:
            v = DEFAULT_TIE
        self.rolls.append([name, who_name(who), who.get("_id") if who else None, "tiebreak", [v]])
        self.note(name, who, "tiebreak", v)
        return v

    def exhausted(self) -> bool:
        """Whether every value was used."""
        return not self.values
