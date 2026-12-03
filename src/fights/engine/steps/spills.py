"""The step that lays something on the floor: `spill` (spills: acid that hurts whoever steps in it, then dries)."""

from __future__ import annotations

from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine.schema import SPILL_CHECK
from fights.engine.steps import query as Q
from fights.engine.steps.base import Expect, Step, StepCtx, View, dice_dist
from fights.engine.steps.harm import defended_dist
from fights.engine.steps.objects import fail_chance

DEFAULT_TYPE = "acid"  # a spill's damage type when the step names none


def spill_effect(p: dict) -> dict:
    """The cell effect a spill of step `p` carries (copied: a puddle never changes with its action).

    `when` "enter", the step's check (else SPILL_CHECK), its damage, type (else acid) and extra parts.
    """
    out = {
        "when": "enter",
        "check": dict(p.get("check") or SPILL_CHECK),
        "damage": p["damage"],
        "damage_type": p.get("damage_type") or DEFAULT_TYPE,
    }
    if p.get("damage_also"):
        out["damage_also"] = [dict(x) for x in p["damage_also"]]
    return out


class Spill(Step):
    """Coats the area's floor, hit or miss: a puddle on each floor cell it struck (not a wall, not open air).

    Plays once an area (a shell of several hits: once each), after everyone's hit, so a fighter caught in it takes the
    blow, and the puddle checks them when their next turn starts. Needs no setup: an area action is legal without one
    (`arranged` False).
    """

    kind = "spill"
    lists = ("always",)
    targets = ("area",)
    arranged = False  # balance.scenario(): an area action with a spill is legal as it is
    SLOT = 19.5

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """Lay the spill on the floor cells of the area just struck (`SpillLaid`), each cell's older one replaced."""
        struck = next((e for e in reversed(ctx.ev) if isinstance(e, EV.AreaStruck)), None)
        if struck is None:
            return
        grid, air = ctx.grid, ctx.grid.get("open_cells") or ()
        cells = [tuple(c) for c in struck.cells if not R.blocking(grid, tuple(c)) and tuple(c) not in air]
        laid = R.lay_spill(ctx.actor, cells, kind=p["kind"], turns=p["turns"], effect=spill_effect(p), ev=ctx.ev)
        if laid:
            ctx.ev.emit(EV.SpillLaid(by=R.fid(ctx.actor), kind=p["kind"], cells=tuple(laid), turns=p["turns"]))

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002  the Step interface
        """The puddle: what, how long, the check and the damage."""
        eff = spill_effect(p)
        chk = eff["check"]
        kinds = Q.damage_kinds(eff["damage_type"], eff.get("damage_also"))
        return [
            (
                f"Spill: {p['kind']} on the area's floor for {p['turns']} of the actor's turns; whoever enters it, is "
                f"shoved onto it or starts a turn in it: {chk['stat']} {chk['dc']} or {eff['damage']}{kinds}"
            )
        ]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:
        """`Damaged` on the defender, who is left standing in it: the fail chance times what gets through.

        Nothing for one immune to every part (defended_dist()).
        """
        t = ctx.target
        if t is None:
            return []
        eff = spill_effect(p)
        chance = fail_chance(t, eff["check"])
        parts = [(eff["damage_type"], dice_dist(eff["damage"]))]
        parts += [(x["type"], dice_dist(x["dice"])) for x in eff.get("damage_also") or ()]
        dist = defended_dist(t, parts)
        if not chance or dist is None:
            return []
        return [Expect(EV.Damaged, chance, dist, data={"spill": p["kind"]})]
