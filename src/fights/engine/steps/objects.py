"""Steps about what people hold: `disarm`, `pick_up`, `throw_held`, `break_held`."""

from __future__ import annotations

import copy

from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine.steps.base import Check, Step, StepCtx, View, Expect


class Disarm(Step):
    """The defender drops what they hold."""

    kind = "disarm"
    arranged = False  # the defender's object comes with requires.target_holding
    SLOT = 12.5

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Their object falls to the ground (`Disarmed`)."""
        target = ctx.target
        if R.st(target).get("holding"):
            ctx.ev.emit(EV.Disarmed(who=R.fid(target), by=R.fid(ctx.actor), item=R.st(target)["holding"]["name"]))
            R.drop_held(target)

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["Makes the defender drop what they hold"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002
        """`Disarmed`, when the defender holds something."""
        held = R.st(ctx.target).get("holding") if ctx.target is not None else None
        return [Expect(EV.Disarmed, 1.0 if held else 0.0, what=held["name"] if held else "")]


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

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Take it into the hand and off the ground."""
        obj, sa = ctx.obj, ctx.sa
        sa["holding"] = copy.deepcopy(obj)
        sa["holding"].pop("at", None)  # in the hand, not on the ground
        sa["holding"].setdefault("tags", [])
        R.ground_of(ctx.actor)[:] = [o for o in R.ground_of(ctx.actor) if o is not obj]  # no-op if new

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["Needs an object from the ground (o); add one with n"]

    def arrange(self, p: dict, sc: dict) -> None:  # noqa: ARG002
        """A light object lies next to the attacker."""
        sc["pick_up"] = True

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """The object picked up (`"picked"`), when the actor has a hand free."""
        free = ctx.obj is not None and not R.st(ctx.actor).get("holding")
        return [Expect("picked", 1.0 if free else 0.0, on="self", what=ctx.obj["name"] if free else "")]


class ThrowHeld(Step):
    """What the actor holds is thrown: it leaves the hand, hit or miss, and lies on the defender's cell."""

    kind = "throw_held"
    arranged = False  # the held object comes with requires.holding_tag
    lists = ("always",)
    stage = "range_first"
    SLOT = 7.0

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002
        """Within throwing range."""
        d = R.throw_dist(c.actor, c.target, c.grid)
        return "too far to throw" if d is not None and d > R.THROW_RANGE else None

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Out of the hand onto the defender's cell (`ObjectThrown`)."""
        held = ctx.held
        if held:
            R.drop_held(ctx.actor, at=R.position(ctx.target))
            ctx.ev.emit(EV.ObjectThrown(by=R.fid(ctx.actor), item=held["name"], to=R.position(ctx.target)))

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["Thrown: leaves the hand, hit or miss"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002
        """`ObjectThrown`, when the actor holds something."""
        return [Expect(EV.ObjectThrown, 1.0 if R.st(ctx.actor).get("holding") else 0.0, on="self")]


def _sweep(ctx: StepCtx, name: str, cell: tuple[int, int] | None) -> None:
    """Take the last object called `name` that lies on `cell` off the ground (the one a throw just left there)."""
    ground = R.ground_of(ctx.actor)
    for o in reversed(ground):
        if o["name"] == name and (o.get("at") is None or cell is None or tuple(o["at"]) == tuple(cell)):
            ground.remove(o)
            return


class BreakHeld(Step):
    """What the actor holds breaks on a hit when it is breakable."""

    kind = "break_held"
    arranged = False  # the held object comes with requires.holding_tag
    SLOT = 9.5

    def validate(self, p: dict, a: dict) -> str | None:  # noqa: ARG002
        """It follows the damage of a held object."""
        if not any(s.get("held") for s in Q.steps(a, "damage")):
            return "needs a damage step with held: true"
        return None

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """A breakable object is gone (`ObjectBroke`); a thrown one too, off the cell where it landed."""
        held = ctx.held
        if held and "breakable" in held.get("tags", []):
            ctx.sa["holding"] = None
            if Q.thrown(ctx.a) and ctx.target is not None:  # throw_held put the copy on their cell: it broke there
                _sweep(ctx, held["name"], R.position(ctx.target))
            ctx.ev.emit(EV.ObjectBroke(by=R.fid(ctx.actor), item=held["name"]))

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["A breakable object breaks on a hit"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002
        """`ObjectBroke`, when what the actor holds is breakable (a thrown one is already lost: no chance)."""
        held = R.st(ctx.actor).get("holding") or {}
        if Q.thrown(ctx.a):  # the throw already loses it (ObjectThrown); a hit only breaks it where it landed
            return [Expect(EV.ObjectBroke, 0.0, on="self")]
        return [Expect(EV.ObjectBroke, 1.0 if "breakable" in held.get("tags", []) else 0.0, on="self")]
