"""Steps about holds: `submission`, `break_holds`."""

from __future__ import annotations

from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine.steps.base import Check, Step, StepCtx, View, Expect


class Submission(Step):
    """A hold: each hit adds 1 to the defender's progress; at lock_at they are locked."""

    kind = "submission"
    arranged = False  # the pin comes with requires.target_pinned_by_self
    against_fixed = "grappled"
    against_bigger = "hold"
    SLOT = 18.0

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """One more step of progress on a defender who can act, or who already couldn't.

        Not on one this very blow put down or out. The lock, the pass-out check and the yield check follow from the
        progress.
        """
        target = ctx.target
        if not R.dead(target) and (ctx.out_before or R.can_act(target)):
            R.submit(ctx.actor, target, ctx.a, ctx.dice, ctx.ev)

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """The lock, the hold's effects each turn, the pass-out and the yield check."""
        sub = {"lock_at": 2, **{k: v for k, v in p.items() if k not in ("step", "min_margin")}}
        out = [f"Submission hold: {sub['lock_at']} hits lock it"]
        if sub.get("escape_penalty"):
            out.append(f"  escaping a lock: -{sub['escape_penalty']} to hit")
        if h := sub.get("hold"):
            bits = ([f"-{h['stamina']} stamina"] if h.get("stamina") else []) + (
                [Q.source_damage(h)] if h.get("damage") else []
            )
            if h.get("conditions"):  # a hold doesn't roll, so min_margin means nothing there
                bits.append(", ".join(Q.cond_words(c, margin=False) for c in h["conditions"]))
            out.append(f"  each turn locked: {', '.join(bits)}")
        if po := sub.get("pass_out"):
            out.append(
                f"  from hit {po['at']}: {po.get('check', 'END')} check (DC {po.get('dc', 10)}, rising) "
                f"or out cold for {po.get('turns', 3)} turns"
            )
        if sub.get("yield_check"):
            out.append("  one nerve check to yield when the lock closes")
        return out

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:
        """The progress, the lock when this hit reaches it, the pass-out check and its chance, the yield check."""
        if ctx.target is None:
            return []
        spec = {"lock_at": 2, **{k: v for k, v in p.items() if k not in ("step", "min_margin")}}
        rel = R.hold_on(ctx.target)
        n = (rel["progress"] if rel is not None and rel["holder"] == R.fid(ctx.actor) else 0) + 1
        locks = n >= spec["lock_at"]
        end = spec["pass_out"]["at"] if spec.get("pass_out") else spec["lock_at"]  # the hit that pays the whole hold
        out = [
            Expect(EV.SubmissionProgress, 1.0, ((n, 1.0),), data={"end": end, "pass_out": bool(spec.get("pass_out"))}),
            Expect(EV.Locked, 1.0 if locks else 0.0),
        ]
        if locks and (po := spec.get("pass_out")) and n >= po["at"]:
            needed = po.get("dc", 10) + n - po["at"]
            stat = R.stat(ctx.target, po.get("check", "END"))
            fails = sum(1 for d in range(1, 11) if d + stat < needed) / 10
            out.append(Expect(EV.Checked, 1.0))
            if not R.immune_to(ctx.target, "unconscious"):
                out.append(Expect(EV.PassedOut, fails))
        if locks and spec.get("yield_check") and n == spec["lock_at"]:
            out.append(Expect(EV.Checked, 1.0))
        return out


class BreakHolds(Step):
    """The defender is holding someone down: everyone they hold is released."""

    kind = "break_holds"
    stage = "hold"
    SLOT = 13.0

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002
        """The defender must be holding someone down."""
        return None if R.held_by(c.target, c.others) else "defender is not holding anyone down"

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """Everyone holding the defender lets go, at the range the action leaves them (`Released`)."""
        target, grid = ctx.target, ctx.grid
        end = p.get("range", "striking")
        for v in R.held_by(target, ctx.others):
            R.release_pin(v)  # the hold is over whatever the distance becomes
            if (
                end == "apart"
                and R.dist(target, v, grid) == 1
                and (cells := R.slip_cells(v, target, ctx.scene, grid, ctx.sides))
            ):
                R.move_to(v, cells[0], grid)
            elif end != "clinch":
                R.end_grapples(target, v)  # striking (or apart with no room to step away): out of the grip
            ctx.ev.emit(EV.Released(who=R.fid(v), by=R.fid(target)))

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return [f"Breaks the defender's hold on whoever they pin: those two end up {p.get('range', 'striking')}"]

    def arrange(self, p: dict, sc: dict) -> None:  # noqa: ARG002
        """The defender pins a bystander."""
        sc["bystander_pinned"] = True

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002
        """`Released`, when the defender holds someone down."""
        if ctx.target is None:
            return []
        return [Expect(EV.Released, 1.0 if R.held_by(ctx.target, ctx.others) else 0.0)]
