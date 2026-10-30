"""The step about minds: `compel`."""

from __future__ import annotations

from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine.steps.base import Check, Step, StepCtx, View, Expect


class Compel(Step):
    """A mind game: the defender may only use the given kind of action on their next turns."""

    kind = "compel"
    against_fixed = "compelled"
    uses = ("compel_target",)
    stage = "late"
    SLOT = 18.1

    def check(self, p: dict, c: Check) -> str | None:
        """The compulsion's chosen target (checked only when given, so option listings need none)."""
        if p.get("target") != "choose" or c.compel_target is None:
            return None
        if R.dead(c.compel_target):
            return f"{c.compel_target['name']} is dead"
        if c.target is not None and R.fid(c.compel_target) == R.fid(c.target):
            return "the defender can't be compelled to go after themselves"
        return None

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """The defender is compelled (copied onto their sheet), unless they are dead."""
        if not R.dead(ctx.target):
            R.compel(ctx.actor, ctx.target, ctx.a, ctx.compel_target, ctx.ev)

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """The target, the length, the fallback and how it breaks."""
        spec = Q.compel({"on_hit": [{"step": "compel", **p}]})
        who = {"free": "a target of their choice", "actor": "you", "choose": "whoever you pick (c)"}[spec["target"]]
        out = [
            f"Compels the defender to use {R.compel_what(spec)} against {who} for {spec['turns']} of their turns"
            + (f" (margin>={spec['min_margin']})" if spec["min_margin"] else ""),
            "  if they can't comply: " + ("they lose the turn" if spec["fallback"] == "skip" else "they act freely"),
            "  shaken off on d10 + {} vs {} at the end of each of their turns".format(
                spec["resist"]["stat"], spec["resist"]["dc"]
            ),
        ]
        if spec.get("broken_by_damage"):
            out.append(f"  broken by a hit of {spec['broken_by_damage']}+ damage")
        return out

    def arrange(self, p: dict, sc: dict) -> None:
        """A compulsion that sends the defender after a chosen target is given the bystander."""
        sc["choose"] = p.get("target") == "choose"

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:
        """`Compelled`: the turns they obey, from the resist check that can shake it off after each but the last."""
        if ctx.target is None:
            return []
        spec = Q.compel({"on_hit": [{"step": "compel", **p}]})
        stat = R.stat(ctx.target, spec["resist"]["stat"])
        shakes = sum(1 for d in range(1, 11) if d + stat >= spec["resist"]["dc"]) / 10
        turns = spec["turns"]
        dist = [(k, (1 - shakes) ** (k - 1) * shakes) for k in range(1, turns)] + [(turns, (1 - shakes) ** (turns - 1))]
        mean = sum(k * pk for k, pk in dist)
        left = R.st(ctx.target)["conditions"].get("compelled") if R.compulsion(ctx.target) else 0
        left_mean = sum((1 - shakes) ** k for k in range(max(0, left or 0)))  # a compulsion already running is replaced
        data = {"gain": max(0.0, mean - left_mean), "comp": R.new_compulsion(ctx.actor, ctx.a, ctx.compel_target)}
        return [Expect(EV.Compelled, 1.0, tuple((k, pk) for k, pk in dist if pk > 0), data=data)]
