"""Steps that hurt or help: `damage`, `kill`, `heal`, `mend`, `self_damage`, `catch_breath`."""

from __future__ import annotations

from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine.steps.base import Check, Dist, Step, StepCtx, View, Expect, convolved, dice_dist, halved, shifted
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

        The conditions the held object brings are queued. The bonuses go on the first part; the extra parts are rolled
        after it, under the same roll name, and added as they are.
        """
        spec, stat, extra = p.get("dice"), p.get("stat"), []
        held = ctx.held
        kind, also = _part_types(p, ctx.a, held)
        if p.get("held") and held:
            spec, stat, extra = _held_hit(ctx.a, held, p, ctx.margin)
        parts: list[tuple[str, int]] = []
        if spec:
            rolls = ctx.extras.get("area_damage")  # an area's dice are rolled once, on the first one hit
            if rolls is None:
                rolls = [ctx.dice.roll("damage", ctx.target, d) for d in (spec, *(x["dice"] for x in also))]
                if ctx.a.get("target") == "area":
                    ctx.extras["area_damage"] = rolls
            dmg = rolls[0]
            if stat:
                dmg += (R.stat(ctx.actor, stat) - 4) // 2
            dmg = max(1, dmg + (2 if ctx.crit else 0)) + (1 if ctx.charged else 0)
            parts = [(kind, dmg), *((x["type"], n) for x, n in zip(also, rolls[1:], strict=True))]
        ctx.dmg, ctx.extra = parts, extra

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
            lines.append(f"Damage: {p['dice']}{Q.damage_kinds(p.get('type'), p.get('also'))}{bonus} (+2 on crit)")
        if p.get("held"):
            lines += _held_lines(p, view, bonus)
        return lines

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:
        """`Damaged`: the exact distribution of the parts' sum, after the target's immunity and resistance.

        The first part has the stat bonus, +2 on a crit, at least 1, +1 charged. None when nothing would get through.
        """
        spec, stat = p.get("dice"), p.get("stat")
        held = ctx.held if ctx.held is not None else R.st(ctx.actor).get("holding")
        extra: list[tuple[str, int | None]] = []
        if p.get("held") and held:
            spec, stat, extra = _held_hit(ctx.a, held, p, ctx.margin)
        out = []
        if spec:
            bonus = ((R.stat(ctx.actor, stat) - 4) // 2 if stat else 0) + (2 if ctx.crit else 0)
            kind, also = _part_types(p, ctx.a, held)
            first = shifted(dice_dist(spec), bonus, floor=1, after=1 if ctx.charged else 0)
            dist = defended_dist(ctx.target, [(kind, first), *((x["type"], dice_dist(x["dice"])) for x in also)])
            if dist is not None:
                out.append(Expect(EV.Damaged, 1.0, dist))
        for cond, _ in extra:  # what the held object brings along: bleeding, a daze, the fire of a torch
            out += condition_facts(ctx.target, cond)
        return out


def defended_dist(target: dict | None, parts: list[tuple[str, Dist]]) -> Dist | None:
    """The distribution of what `parts`, (type, distribution) pairs, come to on `target`, as R.hurt() deals them.

    Parts of one type are summed before the halving. None when `target` is immune to every part.
    """
    by_type: dict[str, Dist] = {}
    for kind, dist in parts:
        by_type[kind] = convolved(by_type[kind], dist) if kind in by_type else dist
    total: Dist | None = None
    for kind, dist in by_type.items():
        if target is not None and R.immune_to(target, kind):
            continue
        d = halved(dist) if target is not None and R.resistant_to(target, kind) else dist
        total = d if total is None else convolved(total, d)
    return total


def _part_types(p: dict, a: dict, held: dict | None) -> tuple[str, list[dict]]:
    """A hit's first part's type and its extra parts: a held object's with `held: true`, else the step's own.

    No type named: the kind of hit it is (R.hit_kind()).
    """
    kind, also = (
        (held.get("damage_type"), held.get("damage_also")) if p.get("held") and held else (p.get("type"), p.get("also"))
    )
    return kind or R.hit_kind(a, held), also or []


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
    kinds = Q.damage_kinds(held.get("damage_type"), held.get("damage_also"))
    lines.append(
        f"Damage from held {held['name']}: {R.held_dice(held, thrown=thrown)}{kinds}{bonus}"
        f"{' (thrown)' if thrown else ''}"
    )
    return lines


class Kill(Step):
    """The defender dies outright (R.slay()): no dice, nothing resists it, no wound."""

    kind = "kill"
    arranged = False  # the baseline defender can be killed
    targets = ("opponent", "area")
    SLOT = 17.0

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Take the defender just past the death line."""
        R.slay(ctx.target, ctx.ev)

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """What it does."""
        return ["Kills outright, without a wound"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """`Damaged`: all the HP between the defender and death."""
        if ctx.target is None or R.dead(ctx.target):
            return []
        return [Expect(EV.Damaged, 1.0, ((R.hp_to_death(ctx.target), 1.0),))]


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


MENDED = "mended"  # the status key: mended since the last full sleep (a sleep clears it)
MENDED_TEXT = "already patched up today"
NO_WOUNDS = "no wounds to tend"
KEPT_WOUND = "wounded"  # the condition a fighter keeps while they carry knockdowns
CHECK_DIE = 10  # a mend's check: d10 + the stat


def mend_problem(person: dict) -> str | None:
    """Why `person` can't be mended now: mended since their last sleep, or no knockdown (None on the dead)."""
    if R.dead(person):
        return None
    s = R.st(person)
    if s.get(MENDED):
        return MENDED_TEXT
    if not s.get("knockdowns"):
        return NO_WOUNDS
    return None


def mend(by: dict, person: dict, wounds: int, ev: EV.Events) -> int:
    """Take up to `wounds` knockdowns off `person`, `wounded` dropped at none, `mended` set (`Mended`); how many.

    Nothing on the dead, on someone mended since their last sleep or with no knockdown.
    """
    if mend_problem(person) is not None or R.dead(person):
        return 0
    s = R.st(person)
    have = s.get("knockdowns", 0)
    n = min(wounds, have)
    s["knockdowns"] = have - n
    if not s["knockdowns"]:
        s["conditions"].pop(KEPT_WOUND, None)
    s[MENDED] = True
    ev.emit(EV.Mended(by=R.fid(by), who=R.fid(person), wounds=n, left=s["knockdowns"]))
    return n


def _mend_person(ctx_a: dict, actor: dict, target: dict | None) -> dict | None:
    """Whom a mend is for: the actor in a self action, else the defender."""
    return actor if ctx_a.get("target") == "self" else target


class Mend(Step):
    """Wounds (knockdowns) off the defender, `wounded` dropped at none; once per person between two sleeps."""

    kind = "mend"
    targets = ("opponent", "self")
    stage = "own"
    SLOT = 16.2

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002  the Step interface
        """Refused on someone mended since their last sleep, or with no wound to tend."""
        person = _mend_person(c.a, c.actor, c.target)
        return None if person is None else mend_problem(person)

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """The check (`mend_check`, a `Checked`) when there is one, then the wounds taken off (`Mended`)."""
        person = _mend_person(ctx.a, ctx.actor, ctx.target)
        if person is None or R.dead(person) or mend_problem(person) is not None:
            return
        if chk := p.get("check"):
            ck = R.Roll().die(ctx.dice.roll("mend_check", ctx.actor)).stat(ctx.actor, chk["stat"])
            ok = ck.total >= chk["dc"]
            ctx.ev.emit(
                EV.Checked(
                    who=R.fid(ctx.actor), check="mend_check", roll=EV.RollTotal.of(ck), needed=chk["dc"], passed=ok
                )
            )
            if not ok:
                return
        mend(ctx.actor, person, p.get("wounds", 1), ctx.ev)

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """The wounds, and the check."""
        n = p.get("wounds", 1)
        words = f"Tends {n} wound{'s' if n != 1 else ''} (knockdowns), once a day"
        if chk := p.get("check"):
            words += f" (d10 + {chk['stat']} vs {chk['dc']})"
        return [words]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:
        """`Mended`: the wounds taken off, by the check's chance."""
        person = _mend_person(ctx.a, ctx.actor, ctx.target)
        if person is None or mend_problem(person) is not None or R.dead(person):
            return []
        chance = 1.0
        if chk := p.get("check"):
            chance = min(1.0, max(0.0, (CHECK_DIE + 1 - (chk["dc"] - R.stat(ctx.actor, chk["stat"]))) / CHECK_DIE))
        n = min(p.get("wounds", 1), R.st(person).get("knockdowns", 0))
        return [Expect(EV.Mended, chance, ((n, 1.0),), on="self" if person is ctx.actor else "target")]

    def arrange(self, p: dict, sc: dict) -> None:  # noqa: ARG002  the Step interface
        """The defender (the actor in a self action) carries a knockdown and is `wounded`."""
        person = sc["actor"] if sc.get("action", {}).get("target") == "self" else sc["target"]
        s = R.st(person)
        s["knockdowns"] = max(1, s.get("knockdowns", 0))
        s["conditions"][KEPT_WOUND] = None
        s.pop(MENDED, None)
        sc["notes"].append("defender carries a knockdown")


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
