"""Steps that put conditions on someone or take them off: `condition`, `remove`."""

from __future__ import annotations

from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine.steps.base import Step, StepCtx, View, Expect


def _who(p: dict) -> str:
    """Who the step is for: "self" or "target"."""
    return p.get("on", "target")


def _margin_words(p: dict) -> str:
    """` (margin>=3, 2 turns)`: what a condition entry asks for and gives, or an empty string."""
    bits = ([f"margin>={p['min_margin']}"] if p.get("min_margin") else []) + (
        [f"{p['turns']} turns"] if p.get("turns") else []
    )
    return f" ({', '.join(bits)})" if bits else ""


def condition_facts(c: dict | None, cond: str, on: str = "target", p: float = 1.0) -> list[Expect]:
    """The facts of giving `cond` to `c` (`on`: "target" or "self"), by the cancel rule of R.apply().

    A `ConditionApplied`; when `c` has the condition `cond` cancels, its `ConditionRemoved` too (for `burning` on a wet
    fighter, instead of the `ConditionApplied`). `p` is the chance the fact happens (a cell effect's failed check),
    times the chance it gets past `c`'s worn gear (R.gear_through()); nothing at all when `c` is immune to it.
    """
    if c is not None and cond not in R.GEAR_UNSTOPPABLE and R.immune_to(c, cond):
        return []
    if c is not None and R.worn_of(c):
        p *= R.gear_through(c, cond)
        if not p:
            return []
    other = R.CANCELS.get(cond)
    if c is not None and other and R.has(c, other):
        gone = [Expect(EV.ConditionRemoved, p, on=on, what=other)]
        return gone if cond == "burning" else [*gone, Expect(EV.ConditionApplied, p, on=on, what=cond)]
    return [Expect(EV.ConditionApplied, p, on=on, what=cond)]


class Condition(Step):
    """A condition on the defender or the actor; the ones of one side are applied together, at the end of their slot."""

    kind = "condition"
    arranged = False  # the baseline fighters can take any condition
    lists = ("on_hit", "on_crit", "on_miss")
    targets = ("opponent", "self", "area")
    once = False

    def slot(self, p: dict, where: str) -> float:
        """The miss (the price of a wild swing), the defender's, the actor's."""
        if where == "on_miss":
            return 8.0
        return 14.0 if _who(p) == "self" else 12.0

    def validate(self, p: dict, a: dict) -> str | None:
        """On a self action it is the actor's; on a miss it is the actor's too."""
        if _who(p) == "target" and a.get("target") == "self":
            return "on a self action a condition is for the actor (on: self)"
        return None

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """Queue (condition, turns): the core applies the side's queue together."""
        ctx.conds[_who(p)].append((p["cond"], p.get("turns")))

    def describe(self, p: dict, view: View) -> list[str]:
        """Who gets it, and when."""
        label = {
            ("target", "on_hit"): "On hit",
            ("target", "on_crit"): "On crit",
            ("self", "on_hit"): "Self gains",
            ("self", "on_crit"): "On crit, self",
            ("self", "on_miss"): "On miss, self",
        }.get((_who(p), view.where or "on_hit"), "Gives")
        return [f"{label}: {p['cond']}{_margin_words(p)}"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:
        """`ConditionApplied`, for the defender or the actor (by the cancel rule: see condition_facts())."""
        return condition_facts(ctx.actor if _who(p) == "self" else ctx.target, p["cond"], _who(p))


class Remove(Step):
    """Conditions taken off the defender or the actor."""

    kind = "remove"
    arranged = False  # nothing to arrange (the conditions come with the requirements, if the action needs them)
    targets = ("opponent", "self", "area")
    once = False

    def slot(self, p: dict, where: str) -> float:  # noqa: ARG002
        """The defender's after their conditions and the disarm, the actor's after theirs."""
        return 14.1 if _who(p) == "self" else 12.6

    def validate(self, p: dict, a: dict) -> str | None:
        """On a self action it is the actor's."""
        if _who(p) == "target" and a.get("target") == "self":
            return "on a self action a removal is for the actor (on: self)"
        return None

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """Take the conditions off.

        The defender's: unconscious wakes them, compelled ends the compulsion, a `ConditionRemoved` each. The actor's,
        in an opponent action: the pin is released, the rest dropped (nothing reported); in a self action: a
        `ConditionRemoved` each, as the defender's.
        """
        if _who(p) == "target":
            for c in p["conds"]:
                _take_off(ctx.target, c, ctx.ev, ctx.dice)
        elif ctx.a.get("target") == "self":
            for c in p["conds"]:
                if R.remove_condition(ctx.actor, c):
                    ctx.ev.emit(EV.ConditionRemoved(who=R.fid(ctx.actor), condition=c))
        else:
            for c in p["conds"]:
                if c == "pinned":
                    R.release_pin(ctx.actor)
                else:
                    ctx.sa["conditions"].pop(c, None)

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Who loses what."""
        who = "Self loses" if _who(p) == "self" else "Defender loses"
        return [f"{who}: {', '.join(p['conds'])}"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:
        """`ConditionRemoved` for each of the conditions the one it is taken off has now."""
        who = ctx.actor if _who(p) == "self" else ctx.target
        if who is None:
            return []
        return [Expect(EV.ConditionRemoved, 1.0, on=_who(p), what=c) for c in p["conds"] if R.has(who, c)]


def _take_off(target: dict, cond: str, ev: R.Events, dice: R.D.Dice | None = None) -> None:
    """One condition off the defender, in words the log tells (the wake-up, the end of a compulsion)."""
    if cond == "unconscious":
        R.wake(target, ev, dice)
    elif R.remove_condition(target, cond):
        if cond == "compelled":
            R.end_compulsion(target)
        ev.emit(EV.ConditionRemoved(who=R.fid(target), condition=cond))
