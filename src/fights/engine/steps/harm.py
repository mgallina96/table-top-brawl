"""Steps that hurt or help: `damage`, `heal`, `self_damage`, `catch_breath`."""

from __future__ import annotations

from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine.steps.base import Step, StepCtx, View, Expect, dice_dist, shifted
from fights.engine.steps.conditions import condition_facts


class Damage(Step):
    """Rolls the damage on a hit (dealt later, once soft ground has had its say)."""

    kind = "damage"
    arranged = False  # the baseline defender can be hurt
    targets = ("opponent", "area")
    SLOT = 9.0

    def validate(self, p: dict, a: dict) -> str | None:  # noqa: ARG002  the Step interface
        """It needs dice, or the held object's."""
        if not p.get("dice") and not p.get("held"):
            return "needs dice, or held: true"
        return None

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """Roll the action's dice (or the held object's) with the stat bonus, +2 on a crit, +1 charged.

        The conditions the held object brings are queued.
        """
        spec, stat, extra = p.get("dice"), p.get("stat"), []
        held = ctx.held
        if p.get("held") and held:
            spec, stat, extra = _held_hit(ctx.a, held, p, ctx.margin)
        dmg = 0
        if spec:
            dmg = ctx.extras.get("area_damage")  # an area's dice are rolled once, on the first one hit
            if dmg is None:
                dmg = ctx.dice.roll("damage", ctx.target, spec)
                if ctx.a.get("target") == "area":
                    ctx.extras["area_damage"] = dmg
            if stat:
                dmg += (R.stat(ctx.actor, stat) - 4) // 2
            dmg = max(1, dmg + (2 if ctx.crit else 0)) + (1 if ctx.charged else 0)
        ctx.dmg, ctx.extra = dmg, extra

    def describe(self, p: dict, view: View) -> list[str]:
        """The dice with the stat bonus, or the held object's."""
        lines = []
        stat = p.get("stat")
        bonus = ""
        if stat and view.actor is not None:
            bonus = f" + (({stat}-4)//2 = {(view.actor['stats'][stat] - 4) // 2:+d})"
        elif stat:
            bonus = f" + (({stat}-4)//2)"
        if p.get("dice") and not p.get("held"):
            lines.append(f"Damage: {p['dice']}{bonus} (+2 on crit)")
        if p.get("held"):
            lines += _held_lines(p, view, bonus)
        return lines

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:
        """`Damaged`: the dice's exact distribution with the stat bonus, crit and charge, less the target's soak.

        Plus the stat bonus, +2 on a crit, at least 1, +1 charged; less the target's soak for the hit's kind (never
        below 0).
        """
        spec, stat = p.get("dice"), p.get("stat")
        held = ctx.held if ctx.held is not None else R.st(ctx.actor).get("holding")
        extra: list[tuple[str, int | None]] = []
        if p.get("held") and held:
            spec, stat, extra = _held_hit(ctx.a, held, p, ctx.margin)
        out = []
        if spec:
            bonus = ((R.stat(ctx.actor, stat) - 4) // 2 if stat else 0) + (2 if ctx.crit else 0)
            dist = shifted(dice_dist(spec), bonus, floor=1, after=1 if ctx.charged else 0)
            if ctx.target is not None and (soak := R.soak_total(ctx.target, R.hit_kind(ctx.a, held))):
                dist = shifted(dist, -soak, floor=0)  # the target's jacket, vest or helmet
            out.append(Expect(EV.Damaged, 1.0, dist))
        for cond, _ in extra:  # what the held object brings along: bleeding, a daze, the fire of a torch
            out += condition_facts(ctx.target, cond)
        return out


def _held_hit(a: dict, held: dict, p: dict, margin: int | None) -> tuple[str, str | None, list[tuple[str, int | None]]]:
    """What the object in the hand does to a hit: (dice, damage stat, extra (condition, turns) pairs)."""
    extra: list[tuple[str, int | None]] = []
    dice = R.held_dice(held, thrown=Q.thrown(a))
    stat = held.get("damage_stat") or p.get("stat")
    if R.is_heavy(held) and "ranged" not in held.get("tags", []) and margin is not None and margin >= R.DAZE_MARGIN:
        extra.append(("dazed", None))
    if "sharp" in held.get("tags", []) or held.get("bleeds"):
        extra.append(("bleeding", None))
    extra += R.cond_entries(held.get("inflicts") or [], margin)
    return dice, stat, extra


def _held_lines(p: dict, view: View, bonus: str) -> list[str]:
    """The details of a held object's damage: its dice at this distance, what a hit does, the damage."""
    actor, target = view.actor, view.target
    held = R.st(actor).get("holding") if actor is not None else None
    if actor is None or not held:
        return ["Damage from held object: (nothing held)"]
    stat = held.get("damage_stat") or p.get("stat")
    bonus = f" + (({stat}-4)//2 = {(R.stat(actor, stat) - 4) // 2:+d})" if stat else ""
    lines = []
    if "ranged" in held.get("tags", []) and target is not None:
        band = R.band_between(actor, target)
        lines.append(f"Weapon at this distance ({band}): {held.get('range_mod', {}).get(band, 0):+d} to hit")
    if held.get("bleeds") or "sharp" in held.get("tags", []):
        lines.append("A hit makes the target bleed")
    lines += [f"A hit {words}" for words in Q.inflict_words(held)]
    thrown = bool(view.a) and Q.thrown(view.a)
    lines.append(
        f"Damage from held {held['name']}: {R.held_dice(held, thrown=thrown)}{bonus}{' (thrown)' if thrown else ''}"
    )
    return lines


class Heal(Step):
    """Hit points back for the defender, and back up when it lifts them over 0."""

    kind = "heal"
    arranged = False  # the baseline defender can be healed
    targets = ("opponent", "area")
    SLOT = 16.0

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """Roll the dice, restore the HP (capped at the maximum), `BackUp` when it lifts a downed fighter."""
        target = ctx.target
        if R.dead(target):
            return
        R.restore_hp(target, ctx.dice.roll("heal", target, p["dice"]), ctx.ev)

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """The dice."""
        return [f"Heals {p['dice']} HP"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:
        """`Healed`: the dice's exact distribution (before the cap at max HP); `BackUp` when it lifts them over 0."""
        dist = dice_dist(p["dice"])
        out = [Expect(EV.Healed, 1.0, dist)]
        if (
            ctx is not None
            and ctx.target is not None
            and (hp := R.st(ctx.target)["hp"]) <= 0
            and not R.dead(ctx.target)
        ):
            out.append(Expect(EV.BackUp, sum(q for v, q in dist if hp + v > 0)))
        return out


class SelfDamage(Step):
    """The actor loses hit points (never below 1)."""

    kind = "self_damage"
    arranged = False  # nothing to arrange
    targets = ("opponent", "area")
    SLOT = 14.2

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """Lower the actor's HP, to 1 at the least."""
        ctx.sa["hp"] = max(1, ctx.sa["hp"] - p["hp"])

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """The cost."""
        return [f"Costs you {p['hp']} HP"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """`Damaged` on the actor: the hit points it costs."""
        return [Expect(EV.Damaged, 1.0, ((p["hp"], 1.0),), on="self")]


class CatchBreath(Step):
    """A self action's stamina gain (and the guard it drops with someone near)."""

    kind = "catch_breath"
    arranged = False  # nothing to arrange
    targets = ("self",)
    SLOT = 14.3

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """Restore stamina + END // 4; off balance when anyone is within reach."""
        actor, sa = ctx.actor, ctx.sa
        gain = p["stamina"] + actor["stats"]["END"] // 4
        sa["stamina"] = min(sa["max_stamina"], sa["stamina"] + gain)
        near = R.reach_of(actor)
        if near and R.apply(actor, "off_balance", ctx.ev, dice=ctx.dice):
            R.given(ctx.ev, actor, ["off_balance"])
        ctx.ev.emit(EV.CaughtBreath(who=R.fid(actor), stamina=gain, exposed=bool(near)))

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """The gain."""
        return [f"Recovers {p['stamina']} + END//4 stamina"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:
        """`CaughtBreath`: the stamina it gives, and `off_balance` when anyone is within reach."""
        out = [Expect(EV.CaughtBreath, 1.0, ((p["stamina"] + ctx.actor["stats"]["END"] // 4, 1.0),), on="self")]
        if R.reach_of(ctx.actor):
            out.append(Expect(EV.ConditionApplied, 1.0, on="self", what="off_balance"))
        return out
