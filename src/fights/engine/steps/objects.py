"""Steps about what people hold: `disarm`, `pick_up`, `throw_held`, `break_held`, `use_held`."""

from __future__ import annotations

import copy

from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine.steps.base import Check, Step, StepCtx, View, Expect, dice_dist
from fights.engine.steps.conditions import _take_off, condition_facts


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


# balance.scenario()'s held object when the pool has no consumable: legal and valid, never saved
MADE_UP_CONSUMABLE = {"name": "consumable object", "tags": ["consumable"], "use": {"stamina": 1}}
CHECK_DIE = 10  # a downside's check: d10 + the stat


def _person(ctx: StepCtx) -> tuple[dict | None, str]:
    """Whom the held object is used on, and as `Expect.on` says it: the actor in a self action, else the defender."""
    return (ctx.actor, "self") if ctx.a.get("target") == "self" else (ctx.target, "target")


def _entries(use: dict) -> list[tuple[str, int | None, dict | None]]:
    """The `gives` entries as (condition, turns, check)."""
    out = []
    for e in use.get("gives") or []:
        if isinstance(e, str):
            out.append((e, None, None))
        else:
            out.append((e["cond"], e.get("turns"), e.get("check")))
    return out


def _hurt(use: dict) -> tuple[int, dict | None]:
    """The HP a use costs and the check that avoids it ((0, None): none)."""
    h = use.get("hurt")
    if h is None:
        return 0, None
    return (h, None) if isinstance(h, int) else (h["hp"], h.get("check"))


def fail_chance(c: dict, chk: dict | None) -> float:
    """The chance `c` fails a downside's check (d10 + the stat, wet counted, below the dc): 1 without a check."""
    if not chk:
        return 1.0
    wet = sum(v for _, v in R.wet_term(c, chk["stat"]))
    return min(1.0, max(0.0, (chk["dc"] - R.stat(c, chk["stat"]) - wet - 1) / CHECK_DIE))


def _resisted(person: dict, chk: dict | None, ctx: StepCtx) -> bool:
    """Roll a downside's check for `person` (`use_check`, a `Checked`): whether it is avoided (False without one)."""
    if not chk:
        return False
    ck = (
        R.Roll()
        .die(ctx.dice.roll("use_check", person))
        .stat(person, chk["stat"])
        .extend(R.wet_term(person, chk["stat"]))
    )
    ok = ck.total >= chk["dc"]
    ctx.ev.emit(EV.Checked(who=R.fid(person), check="use_check", roll=EV.RollTotal.of(ck), needed=chk["dc"], passed=ok))
    return ok


class UseHeld(Step):
    """The held consumable is used on the actor (a self action) or the defender, and one of its uses is spent."""

    kind = "use_held"
    targets = ("self", "opponent")
    stage = "own"
    SLOT = 16.5

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002
        """Something with a `use` in hand."""
        held = R.st(c.actor).get("holding")
        return None if held and held.get("use") else "nothing to use in hand"

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Benefits (heal, stamina, remove), then downsides (gives, hurt), each with its check; then a use is spent."""
        held = ctx.sa.get("holding")
        person, _ = _person(ctx)
        if not held or not held.get("use") or person is None or R.dead(person):
            return
        use, ps, ev = held["use"], R.st(person), ctx.ev
        if use.get("heal"):
            R.restore_hp(person, ctx.dice.roll("use", person, use["heal"]), ev)
        before = ps["stamina"]
        if use.get("stamina"):
            ps["stamina"] = max(0, min(ps["max_stamina"], before + use["stamina"]))
        for cond in sorted(use.get("remove") or (), key=lambda c: c != "unconscious"):  # woken first: then undazed
            _take_off(person, cond, ev)
        given = [(cond, turns) for cond, turns, chk in _entries(use) if not _resisted(person, chk, ctx)]
        if given:
            R.given(ev, person, R.apply_all(person, given, ev))
        hp, chk = _hurt(use)
        if hp and not _resisted(person, chk, ctx) and (lost := min(hp, ps["hp"] - 1)) > 0:
            ps["hp"] -= lost
            ev.emit(EV.Damaged(who=R.fid(person), amount=lost, cause="use", max_hp=ps["max_hp"]))
        left = Q.uses_left(held) - 1
        ctx.sa["holding"] = {**held, "uses": left} if left > 0 else None  # a new dict: the old one may be shared
        ev.emit(
            EV.ItemUsed(
                by=R.fid(ctx.actor),
                on=R.fid(person),
                item=held["name"],
                left=max(0, left),
                stamina=ps["stamina"] - before,
            )
        )

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """What the held object does, and its uses left."""
        held = R.st(view.actor).get("holding") if view.actor is not None else None
        if not held or not held.get("use"):
            return ["Uses the held object (what it does depends on it)"]
        n = Q.uses_left(held)
        return [f"Uses the held {held['name']}: {', '.join(Q.use_words(held))} ({n} use{'s' if n != 1 else ''} left)"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """Healing, getting up, stamina, the conditions ended and given, the HP lost; a downside by its fail chance."""
        held = R.st(ctx.actor).get("holding")
        person, on = _person(ctx)
        if not held or not held.get("use") or person is None or R.dead(person):
            return []
        use, ps = held["use"], R.st(person)
        out = []
        if use.get("heal"):
            dist = dice_dist(use["heal"])
            out.append(Expect(EV.Healed, 1.0, dist, on=on))
            if ps["hp"] <= 0:
                out.append(Expect(EV.BackUp, sum(q for v, q in dist if ps["hp"] + v > 0), on=on))
        if st := use.get("stamina"):  # what "stamina" stands for: points lost (a gain is negative)
            change = max(-ps["stamina"], min(ps["max_stamina"] - ps["stamina"], st))
            if change:
                out.append(Expect("stamina", 1.0, ((-change, 1.0),), on=on, what="use"))
        out += [Expect(EV.ConditionRemoved, 1.0, on=on, what=c) for c in use.get("remove") or () if R.has(person, c)]
        for cond, _, chk in _entries(use):
            if q := fail_chance(person, chk):
                out += condition_facts(person, cond, on, p=q)
        hp, chk = _hurt(use)
        if hp and (lost := min(hp, ps["hp"] - 1)) > 0 and (q := fail_chance(person, chk)):
            out.append(Expect(EV.Damaged, q, ((lost, 1.0),), on=on))
        return out

    def arrange(self, p: dict, sc: dict) -> None:  # noqa: ARG002
        """The attacker holds something with a `use` (a made-up one when the pool has no consumable)."""
        if not (R.st(sc["actor"]).get("holding") or {}).get("use"):
            R.st(sc["actor"])["holding"] = copy.deepcopy(MADE_UP_CONSUMABLE)
            sc["notes"].append(f"attacker holds {MADE_UP_CONSUMABLE['name']}")
