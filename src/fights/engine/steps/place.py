"""Steps that move people and change who holds whom.

`clinch`, `unclinch`, `slip_away`, `throw`, `close_in`, `dash`, `disengage`, `push`, `drag`, `flee`, `jump`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine.steps.base import Check, Step, StepCtx, View, Expect

if TYPE_CHECKING:
    from collections.abc import Sequence


def _both_placed(ctx: StepCtx) -> bool:
    """Whether the actor and the defender both stand on the map (a grapple needs both)."""
    return R.position(ctx.actor) is not None and R.position(ctx.target) is not None


def _needs_close_in(p: dict, a: dict) -> str | None:  # noqa: ARG001
    """An action usable from apart that clinches, lets go or throws steps in first: it needs a `close_in`."""
    if "apart" in a.get("range", R.RANGES) and not Q.has(a, "close_in"):
        return "an action usable from apart needs a close_in step (it steps in first)"
    return None


class Clinch(Step):
    """The pair ends up in a clinch (when they stand next to each other)."""

    kind = "clinch"
    arranged = False  # the pair stands next to each other
    against_fixed = "grappled"
    SLOT = 11.0

    def validate(self, p: dict, a: dict) -> str | None:
        """Used from apart it steps in first."""
        return _needs_close_in(p, a)

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Make the clinch when they are adjacent."""
        if _both_placed(ctx) and R.dist(ctx.actor, ctx.target, ctx.grid) == 1:
            R.make_clinch(ctx.actor, ctx.target, while_out=ctx.while_out)

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["Sets range: clinch"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """The pair ends at `clinch`."""
        return [Expect("range", 1.0, what="clinch")]


class Unclinch(Step):
    """Every grapple between the pair ends: they stand at striking range."""

    kind = "unclinch"
    arranged = False  # the pair stands next to each other
    SLOT = 11.0

    def validate(self, p: dict, a: dict) -> str | None:
        """Used from apart it steps in first."""
        return _needs_close_in(p, a)

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """End the grapples when they are adjacent."""
        if _both_placed(ctx) and R.dist(ctx.actor, ctx.target, ctx.grid) == 1:
            R.end_grapples(ctx.actor, ctx.target)

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["Sets range: striking"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """The pair ends at `striking`."""
        return [Expect("range", 1.0, what="striking")]


class SlipAway(Step):
    """The actor steps one cell out of reach, or stays put out of the grip when there is no room."""

    kind = "slip_away"
    arranged = False  # the arena has room to step away
    uses = ("away",)
    carries_movement = True
    stage = "own"
    conflicts = ("dash", "disengage", "drag", "push")
    SLOT = 11.0

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002
        """The actor's own way out: a rooted one can't take it."""
        return "rooted" if R.rooted(c.actor) else None

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Step to `away` when it is one of the cells, else the one farthest from the enemies; stopped by its cell."""
        actor, target = ctx.actor, ctx.target
        if not _both_placed(ctx) or R.band_between(actor, target, ctx.grid) == "apart":
            return
        cells = R.slip_cells(actor, target, ctx.scene, ctx.grid, ctx.sides)
        if not cells:
            R.end_grapples(actor, target)
            ctx.ev.emit(EV.NowhereToGo(who=R.fid(actor)))
            return
        dest = tuple(ctx.away) if ctx.away is not None and tuple(ctx.away) in cells else cells[0]
        stop = R.enter_cell(actor, dest, ctx.grid, ctx.trail, dice=ctx.dice or D.Dice(), ev=ctx.ev, during="action")
        if stop:
            R.interrupt(ctx.ev, actor, stop)  # the slip-away's cell stopped them (the action stands)

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["Slips away out of reach"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """The pair ends `apart`."""
        return [Expect("range", 1.0, what="apart")]


class Throw(Step):
    """A throw: the grapple ends and the defender lands next to the thrower (on `land` when it is one of the cells)."""

    kind = "throw"
    arranged = False  # a clinch (range) and room next to the thrower come with the placement
    uses = ("land",)
    against_fixed = "moved"
    against_bigger = "throw"
    SLOT = 11.1

    def validate(self, p: dict, a: dict) -> str | None:
        """A throw is a clinch action that leaves the defender prone."""
        if a.get("range") != ["clinch"]:
            return "needs range [clinch]"
        if not any(c.cond == "prone" for c in Q.conditions(a, "on_hit")):
            return "needs a condition step for prone (the defender lands on the ground)"
        return _needs_close_in(p, a)

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """End the grapples, then land the defender next to the thrower."""
        if not _both_placed(ctx):
            return
        actor, target, grid = ctx.actor, ctx.target, ctx.grid
        if R.dist(actor, target, grid) == 1:
            R.end_grapples(actor, target)
        cells = R.land_cells(actor, target, ctx.scene, grid)  # thrown: they land next to the thrower
        if not cells:
            return
        dest = tuple(ctx.land) if ctx.land is not None and tuple(ctx.land) in cells else cells[0]
        frm = tuple(R.position(target))
        if dest != R.position(target):
            R.shoved_onto(ctx.trail, target, [dest])
            R.move_to(target, dest, grid)
        ctx.ev.emit(EV.Landed(who=R.fid(target), frm=frm, to=tuple(dest), place=R.place_of(dest, grid)))

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["Throws the defender: they land next to you"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002
        """`Landed` (the pair ends at `striking`)."""
        return [Expect(EV.Landed, 1.0), Expect("range", 1.0, what="striking")]


class CloseIn(Step):
    """From 2 cells away the actor steps next to the defender before the roll."""

    kind = "close_in"
    lists = ("before",)
    carries_movement = True
    stage = "range_apart"
    conflicts = ("dash", "disengage", "drag")
    SLOT = 4.0

    def validate(self, p: dict, a: dict) -> str | None:  # noqa: ARG002
        """It is for an action usable from apart."""
        return None if "apart" in a.get("range", R.RANGES) else "needs apart in the action's range"

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002
        """From `d` cells away it needs to be 2 away, free to move, with room to step in."""
        d = R.dist(c.actor, c.target, c.grid)
        if d is None:
            return None
        if d > R.CLOSE_IN:
            return f"too far to close in ({d} cells; needs 2)"
        scene = R.full_scene(c.actor, c.target, c.others)
        if (why := R.move_block(c.actor, scene)) and d == R.CLOSE_IN:
            return f"can't move: {why}"
        if d == R.CLOSE_IN and R.step_in_cell(c.actor, c.target, scene, c.grid) is None:
            return "no room to close in"
        return None

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Step next to the defender (from exactly 2 cells away) before the roll."""
        actor, target, grid = ctx.actor, ctx.target, ctx.grid
        if (
            ctx.stop is None
            and target is not None
            and R.band_between(actor, target, grid) == "apart"
            and R.dist(actor, target, grid) == R.CLOSE_IN
            and (cell := R.step_in_cell(actor, target, ctx.scene, grid))
        ):
            ctx.stop = R.enter_cell(actor, cell, grid, ctx.trail, dice=ctx.dice, ev=ctx.ev, during="move")

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["Steps in first from 2 cells away"]

    def arrange(self, p: dict, sc: dict) -> None:  # noqa: ARG002
        """The pair stands 2 cells apart: the action steps in first."""
        sc["closing"] = True


def _movement_check(kind: str, c: Check) -> str | None:
    """A movement action (`dash`, `disengage`) needs somewhere to go: the cell given, or one that gains ground."""
    a, actor, target, to = c.a, c.actor, c.target, c.to
    scene = R.full_scene(actor, target, c.others)
    if why := R.move_block(actor, scene):
        return why if why == "not placed" else f"can't move: {why}"
    if to is not None:
        return _move_to_problem(a, actor, to, scene, c.grid, sides=c.sides)
    if target is None:
        return "needs a cell to move to"
    if R.default_destination(a, actor, target, scene, c.grid, sides=c.sides) is None:
        return f"nowhere to go {'closer to' if kind == 'dash' else 'farther from'} {target['name']}"
    return None


def _move_to_problem(
    a: dict, actor: dict, to: tuple[int, int], scene: Sequence[dict], grid: dict, *, sides: dict | None
) -> str | None:
    """_movement_check() for a given cell: why the move can't end on `to`."""
    cells = R.move_cells(a, actor, scene, grid, sides)
    if tuple(to) in cells and tuple(to) != R.position(actor):
        return None
    if tuple(to) == R.position(actor):
        return "the move needs another cell to go to"
    if Q.move(a) == "dash":
        return R.reach_problem(actor, to, scene, grid, sides, budget=2 * R.speed(actor))
    near = [R.fid(o) for o in R.enemies_adjacent(actor, scene, sides)]
    return R.reach_problem(actor, to, scene, grid, sides, ignore=near)


class Dash(Step):
    """The action is the turn's movement: taken (and paid) even if the way stops it, up to twice the speed."""

    kind = "dash"
    arranged = False  # the arena is open
    lists = ("before",)
    uses = ("to",)
    carries_movement = True
    stage = "late"
    conflicts = ("disengage", "drag", "push", "clinch", "unclinch", "slip_away", "throw", "close_in")
    SLOT = 2.0

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002
        """Somewhere to go."""
        return _movement_check("dash", c)

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Pay the cost, then walk to `to` (or the default destination) with twice the speed."""
        ctx.sa["stamina"] -= ctx.a.get("cost", 0)
        ctx.paid = True
        dest = (
            ctx.to
            if ctx.to is not None
            else R.default_destination(ctx.a, ctx.actor, ctx.target, ctx.scene, ctx.grid, sides=ctx.sides)
        )
        if dest is not None:
            stop = R.walk(
                ctx.actor, dest, ctx.scene, ctx.grid, ctx.sides,
                trail=ctx.trail, budget=2 * R.speed(ctx.actor), dice=ctx.dice, ev=ctx.ev,
            )  # fmt: skip
            if stop:
                stop["during"] = "action"
                ctx.stop = stop

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["Dashes: up to twice the speed"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """The pair ends at `striking`."""
        return [Expect("range", 1.0, what="striking")]


class Disengage(Step):
    """On a hit the actor gets away: up to the speed, free of the enemies next to them."""

    kind = "disengage"
    arranged = False  # the arena is open
    uses = ("to",)
    carries_movement = True
    stage = "late"
    conflicts = ("dash", "drag", "push", "clinch", "unclinch", "slip_away", "throw", "close_in")
    SLOT = 11.3

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002
        """Somewhere to go."""
        return _movement_check("disengage", c)

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Walk to `to` (or the default destination), the adjacent enemies left behind."""
        actor = ctx.actor
        dest = (
            ctx.to
            if ctx.to is not None
            else R.default_destination(ctx.a, actor, ctx.target, ctx.scene, ctx.grid, sides=ctx.sides)
        )
        if dest is not None and (
            stop := R.walk(
                actor, dest, ctx.scene, ctx.grid, ctx.sides,
                trail=ctx.trail, dice=ctx.dice, ev=ctx.ev,
                ignore=[R.fid(o) for o in R.enemies_adjacent(actor, ctx.scene, ctx.sides)], during="action",
            )
        ):  # fmt: skip
            R.interrupt(ctx.ev, actor, stop)

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["Gets away on a hit: up to the speed, free of the enemies next to you"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """The pair ends `apart`."""
        return [Expect("range", 1.0, what="apart")]


class Push(Step):
    """The defender is pushed straight away from the actor (an area's: from its origin), stopping before a wall."""

    kind = "push"
    arranged = False  # the arena is open
    targets = ("opponent", "area")
    against_fixed = "moved"
    against_bigger = "move"
    conflicts = ("dash", "disengage", "drag")
    SLOT = 11.4

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """How far the defender goes, and the wall that stops them (cornered against it)."""
        actor, target, ev = ctx.actor, ctx.target, ctx.ev
        info: dict = {}
        p0 = R.position(target)
        frm = (ctx.extras.get("area") or {}).get("push_from")  # an area pushes away from where it comes from
        left = R.push(target, actor, p["cells"], ctx.scene, ctx.grid, info=info, trail=ctx.trail, frm=frm)
        moved = p0 is not None and R.position(target) != p0
        if info.get("slid"):  # skidded on across sliding ground
            ev.emit(EV.Slid(who=R.fid(target), cells=tuple(tuple(c) for c in info["slid"]), on=info["slid_on"]))
        # driven into a wall (at the end of a push or of a slide): backed against it
        if info.get("against") and R.apply(target, "cornered", ev, dice=ctx.dice):
            R.given(ev, target, ["cornered"])
        ev.emit(
            EV.Pushed(
                who=R.fid(target),
                by=R.fid(actor),
                cells=p["cells"] - left,
                blocked=left,
                frm=tuple(p0) if moved else None,
                to=tuple(R.position(target)) if moved else None,
                against=info.get("against"),
            )
        )

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return [f"Pushes the defender {p['cells']} cell{'s' if p['cells'] > 1 else ''} away"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """`Pushed`: the cells it would move them, at most."""
        return [Expect(EV.Pushed, 1.0, ((p["cells"], 1.0),))]


class Drag(Step):
    """A clinch action: the actor goes ahead, the defender follows into the cell they left, still clinched."""

    kind = "drag"
    arranged = False  # a clinch (range) and room come with the placement
    uses = ("to",)
    against_fixed = "moved"
    against_bigger = "move"
    carries_movement = True
    stage = "late"
    conflicts = ("dash", "disengage", "push", "clinch", "unclinch", "slip_away", "throw", "close_in")
    SLOT = 11.2

    def validate(self, p: dict, a: dict) -> str | None:  # noqa: ARG002
        """A drag is a clinch action."""
        return None if a.get("range") == ["clinch"] else "needs range [clinch]"

    def check(self, p: dict, c: Check) -> str | None:
        """A free cell to go to: the one given (`to`), or any (none across a stair: it moves nobody)."""
        actor, target, to, grid = c.actor, c.target, c.to, c.grid
        if target is None or R.position(actor) is None or R.position(target) is None:
            return None
        across = R.link_adjacent(R.position(actor), R.position(target), grid)
        scene = R.full_scene(actor, target, c.others)
        prev = R.drag_paths(actor, target, scene, grid, p["cells"])
        if to is None:
            return None if prev or across else "nowhere to drag them"
        if tuple(to) in prev:
            return None
        return _drag_miss(tuple(to), actor, target, scene, grid, across=across)

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """The actor goes ahead (to `to` when it can), the defender follows into the cell they left."""
        actor, target, grid, trail, ev, to = ctx.actor, ctx.target, ctx.grid, ctx.trail, ctx.ev, ctx.to
        if not _both_placed(ctx):
            return
        prev = R.drag_paths(actor, target, ctx.scene, grid, p["cells"])
        dest = (
            tuple(to)
            if to is not None and tuple(to) in prev
            else R.default_drag(actor, target, ctx.scene, grid, p["cells"])
        )
        if dest is None:
            return
        way = R.path_to(
            prev, dest
        )  # the cells the actor enters; the defender: the actor's start, then each but the last
        if R.foot(actor) > 1 or R.foot(target) > 1:
            _drag_big(actor, target, way, ctx)
        elif not grid.get("hazards"):
            R.entered(trail, way)
            R.shoved_onto(trail, target, [R.position(actor), *way[:-1]])
            R.st(target)["position"] = list(prev[dest])
            R.st(actor)["position"] = list(dest)
        else:  # cell by cell: a cell that stops the actor ends the drag there
            for cell in way:
                left_cell = R.position(actor)
                R.shoved_onto(trail, target, [left_cell])
                R.st(target)["position"] = list(left_cell)
                if stop := R.enter_cell(actor, cell, grid, trail, dice=ctx.dice, ev=ev, during="action"):
                    R.interrupt(ev, actor, stop)
                    break
        R.prune_grapples(actor.scene, grid)
        ev.emit(
            EV.Dragged(
                who=R.fid(target),
                by=R.fid(actor),
                to=tuple(R.position(actor)),
                place=R.place_of(R.position(actor), grid),
            )
        )

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return [f"Drags the defender up to {p['cells']} cells, still clinched"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002
        """`Dragged`."""
        return [Expect(EV.Dragged, 1.0)]


def _drag_big(actor: dict, target: dict, way: list, ctx: StepCtx) -> None:
    """Drag.apply() when a footprint is bigger than a cell: both squares step together along the actor's way.

    Cell by cell on a map with hazards (a cell that stops the actor ends the drag there), else straight to the end.
    """
    grid, trail, ev = ctx.grid, ctx.trail, ctx.ev
    start = R.position(actor)
    if not grid.get("hazards"):
        R.entered(trail, way)
        R.shoved_onto(trail, target, R.covered(target, [R.drag_shift(start, x, target) for x in way]))
        R.st(target)["position"] = list(R.drag_shift(start, way[-1], target))
        R.st(actor)["position"] = list(way[-1])
        return
    for cell in way:
        here = R.position(actor)
        to = R.drag_shift(here, cell, target)
        R.shoved_onto(trail, target, R.covered(target, [to]))
        R.st(target)["position"] = list(to)
        if stop := R.enter_cell(actor, cell, grid, trail, dice=ctx.dice, ev=ev, during="action"):
            R.interrupt(ev, actor, stop)
            break


def _drag_miss(
    to: tuple[int, int], actor: dict, target: dict, scene: Sequence[dict], grid: dict, *, across: bool
) -> str:
    """Drag.check()'s reason a drag can't end on `to`."""
    pre = f"can't drag to {R.fmt_cell(to, grid)}"
    if across:
        return f"{pre}: they brace on the stairs"
    if R.blocking(grid, to):
        return f"{pre}: blocked"
    if (o := R.occupant(to, scene, target)) and o is not actor:
        return f"{pre}: taken by {o['name']}"
    return f"{pre}: too far"


class Flee(Step):
    """On a hit the actor gets away and leaves the fight."""

    kind = "flee"
    arranged = False  # range [apart] and not_in_reach come with the requirements
    carries_movement = True
    stage = "own"
    SLOT = 18.2

    def validate(self, p: dict, a: dict) -> str | None:  # noqa: ARG002
        """A flight starts out of reach, from apart."""
        if a.get("range") != ["apart"] or not a.get("requires", {}).get("not_in_reach"):
            return "needs range [apart] and requires.not_in_reach"
        return None

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002
        """A rooted one can't take it."""
        return "rooted" if R.rooted(c.actor) else None

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Everyone ends up apart from the actor (they leave the grid); `Fled`."""
        R.flee(ctx.actor, R.scene_of(ctx.target, ctx.others), ctx.ev)

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        return ["Gets away on a hit and leaves the fight"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002
        """`Fled`."""
        return [Expect(EV.Fled, 1.0)]


class Jump(Step):
    """A self action: the actor leaps in a straight line to the aimed cell, spending the turn's movement.

    Two AGI checks (distance, precision) say where they come down; the cells flown over apply nothing; the landing
    cell is entered (its `enter` effects), open air falls. Its legality is R.jump_problem(), asked by why_not_scene()
    where the move before it is known.
    """

    kind = "jump"
    lists = ("before",)
    targets = ("self",)
    uses = ("aim",)
    SLOT = 14.9

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Jump to `aim` (R.jump())."""
        R.jump(ctx.actor, ctx.aim, ctx)

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002  the Step interface
        """Words."""
        return ["Jumps to the aimed cell: AGI against 4 per cell + 1 to get there, 2 + 2 per cell to land on the mark"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """`Jump` (where it lands is the AI's to weigh: R.jump_landings())."""
        return [Expect(EV.Jump, 1.0 if ctx.aim is not None else 0.0, on="self")]

    def arrange(self, p: dict, sc: dict) -> None:  # noqa: ARG002  the Step interface
        """The attacker aims at the free cell two cells to their left, or right (`aim` in the scenario)."""
        sc["jump"] = True
