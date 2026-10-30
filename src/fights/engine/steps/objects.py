"""Steps about what people hold: `disarm`, `pick_up`, `throw_held`, `break_held`."""

from __future__ import annotations

import copy

from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine.steps.base import Check, Step, StepCtx, View


class Disarm(Step):
    """The defender drops what they hold."""

    kind = "disarm"
    SLOT = 12.5

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """Their object falls to the ground (`Disarmed`)."""
        target = ctx.target
        if R.st(target).get("holding"):
            ctx.ev.emit(EV.Disarmed(who=R.fid(target), by=R.fid(ctx.actor), item=R.st(target)["holding"]["name"]))
            R.drop_held(target)

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["Makes the defender drop what they hold"]


class PickUp(Step):
    """A self action: the actor picks up the object the command names (from the ground, or a new scene object)."""

    kind = "pick_up"
    targets = ("self",)
    uses = ("object",)
    stage = "own"
    SLOT = 14.4

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002
        """An object within reach that the actor can handle."""
        if not c.obj:
            return "needs --object"
        if why := R.out_of_reach(c.actor, c.obj):
            return why
        if R.obj_unmet(c.actor, c.obj):
            return f"can't handle {c.obj['name']}: needs " + ", ".join(R.obj_unmet(c.actor, c.obj))
        return None

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """Take it into the hand and off the ground."""
        obj, sa = ctx.obj, ctx.sa
        sa["holding"] = copy.deepcopy(obj)
        sa["holding"].pop("at", None)  # in the hand, not on the ground
        sa["holding"].setdefault("tags", [])
        R.ground_of(ctx.actor)[:] = [o for o in R.ground_of(ctx.actor) if o is not obj]  # no-op if new

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["Needs an object from the ground (o); add one with n"]


class ThrowHeld(Step):
    """What the actor holds is thrown: it leaves the hand, hit or miss, and lies on the defender's cell."""

    kind = "throw_held"
    lists = ("always",)
    stage = "range_first"
    SLOT = 7.0

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002
        """Within throwing range."""
        d = R.throw_dist(c.actor, c.target, c.grid)
        return "too far to throw" if d is not None and d > R.THROW_RANGE else None

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """Out of the hand onto the defender's cell (`ObjectThrown`)."""
        held = ctx.held
        if held:
            R.drop_held(ctx.actor, at=R.position(ctx.target))
            ctx.ev.emit(EV.ObjectThrown(by=R.fid(ctx.actor), item=held["name"], to=R.position(ctx.target)))

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["Thrown: leaves the hand, hit or miss"]


class BreakHeld(Step):
    """What the actor holds breaks on a hit when it is breakable."""

    kind = "break_held"
    SLOT = 9.5

    def validate(self, p: dict, a: dict) -> str | None:  # noqa: ARG002
        """It follows the damage of a held object."""
        if not any(s.get("held") for s in Q.steps(a, "damage")):
            return "needs a damage step with held: true"
        return None

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """A breakable object is gone (`ObjectBroke`)."""
        held = ctx.held
        if held and "breakable" in held.get("tags", []):
            ctx.sa["holding"] = None
            ctx.ev.emit(EV.ObjectBroke(by=R.fid(ctx.actor), item=held["name"]))

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["A breakable object breaks on a hit"]
