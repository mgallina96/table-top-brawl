"""Steps about objects in hand, in the pack and worn: disarm, pick_up, stow, draw, wear, take_off, throw, use."""

from __future__ import annotations

import copy

from fights.engine import events as EV
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine.steps.base import Check, Step, StepCtx, View, Expect, dice_dist
from fights.engine.steps.conditions import _take_off, condition_facts
from fights.engine.steps.harm import mend, mend_problem
from fights.engine.steps.requires import _b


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

    def check(self, p: dict, c: Check) -> str | None:
        """An object within reach that the actor can handle (and, into the pack, that fits)."""
        if not c.obj:
            return "needs --object"
        if why := R.out_of_reach(c.actor, c.obj):
            return why
        if R.obj_unmet(c.actor, c.obj):
            return f"can't handle {c.obj['name']}: needs " + ", ".join(R.obj_unmet(c.actor, c.obj))
        if p.get("into") == "pack":
            return R.pack_problem(c.actor, c.obj)
        return None

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """Take it into the hand (or the pack, `ItemStowed`) and off the ground."""
        obj, sa = ctx.obj, ctx.sa
        taken = copy.deepcopy(obj)
        taken.pop("at", None)  # in the hand or the pack, not on the ground
        taken.setdefault("tags", [])
        if p.get("into") == "pack":
            sa.setdefault("pack", []).append(taken)
            ctx.ev.emit(EV.ItemStowed(who=R.fid(ctx.actor), item=taken["name"], source="ground"))
        else:
            sa["holding"] = taken
        R.ground_of(ctx.actor)[:] = [o for o in R.ground_of(ctx.actor) if o is not obj]  # no-op if new

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002
        """Words."""
        where = ", into the pack" if p.get("into") == "pack" else ""
        return [f"Needs an object from the ground (o){where}; add one with n"]

    def arrange(self, p: dict, sc: dict) -> None:  # noqa: ARG002
        """A light object lies next to the attacker."""
        sc["pick_up"] = True

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:
        """The object picked up (`"picked"`), when the actor has a hand free (into the pack: when it fits)."""
        if p.get("into") == "pack":
            fits = ctx.obj is not None and R.pack_problem(ctx.actor, ctx.obj) is None
            what = ctx.obj["name"] if fits else ""
            return [Expect("picked", 1.0 if fits else 0.0, on="self", what=what, data={"into": "pack"})]
        free = ctx.obj is not None and not R.st(ctx.actor).get("holding")
        return [Expect("picked", 1.0 if free else 0.0, on="self", what=ctx.obj["name"] if free else "")]


# balance.scenario()'s held or packed object when it needs one of any kind
SPARE_TAG = "light"


def _packed(actor: dict, obj: dict | None) -> int | None:
    """The index in `actor`'s pack of the item a command names (`obj`), or None."""
    return R.pack_slot(actor, obj)


def item_problem(actor: dict, obj: dict | None) -> str | None:
    """Why a command's pack item is no item of `actor`'s pack ("needs --item", "no such item in the pack"), or None."""
    if obj is None:
        return "needs --item"
    return "no such item in the pack" if _packed(actor, obj) is None else None


class Stow(Step):
    """A self action: what the actor holds goes into their pack, when it fits."""

    kind = "stow"
    targets = ("self",)
    stage = "own"
    SLOT = 14.5

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002  the Step interface
        """Something in hand that fits in the pack."""
        held = R.st(c.actor).get("holding")
        return R.pack_problem(c.actor, held) if held else "nothing in hand to stow"

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Out of the hand into the pack (`ItemStowed`)."""
        held = ctx.sa.get("holding")
        if held:
            ctx.sa.setdefault("pack", []).append(copy.deepcopy(held))
            ctx.sa["holding"] = None
            ctx.ev.emit(EV.ItemStowed(who=R.fid(ctx.actor), item=held["name"], source="hand"))

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002  the Step interface
        """Words."""
        return ["Puts what they hold into the pack"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """`ItemStowed`, when something is in hand (worth nothing of its own to the AI: only what it unlocks)."""
        held = R.st(ctx.actor).get("holding")
        return [Expect(EV.ItemStowed, 1.0 if held else 0.0, on="self", what=held["name"] if held else "")]

    def arrange(self, p: dict, sc: dict) -> None:  # noqa: ARG002  the Step interface
        """The attacker holds a light object."""
        if not R.st(sc["actor"]).get("holding"):
            held = _b().object_with(SPARE_TAG)
            R.st(sc["actor"])["holding"] = held
            sc["notes"].append(f"attacker holds {held['name']}")


class Draw(Step):
    """A self action: the pack item the command names goes into the hand; what was held goes into the pack."""

    kind = "draw"
    targets = ("self",)
    uses = ("item",)
    stage = "own"
    SLOT = 14.6

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002  the Step interface
        """An item of the pack; what is held must fit in the pack with that item out of it."""
        if why := item_problem(c.actor, c.obj):
            return why
        held = R.st(c.actor).get("holding")
        if held:
            return R.pack_problem(c.actor, held, without=R.pack_of(c.actor)[_packed(c.actor, c.obj)])
        return None

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """The item into the hand, what was held into the pack (`ItemDrawn`)."""
        slot = _packed(ctx.actor, ctx.obj)
        if slot is None:
            return
        pack = ctx.sa.setdefault("pack", [])
        drawn, held = pack.pop(slot), ctx.sa.get("holding")
        if held:
            pack.append(held)
        ctx.sa["holding"] = drawn
        ctx.ev.emit(EV.ItemDrawn(who=R.fid(ctx.actor), item=drawn["name"], stowed=held["name"] if held else None))

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002  the Step interface
        """Words."""
        return ["Takes the chosen pack item into the hand (i), putting what they hold away"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """`ItemDrawn` of the chosen item (`data`: what is put away for it)."""
        if _packed(ctx.actor, ctx.obj) is None:
            return []
        held = R.st(ctx.actor).get("holding")
        stowed = held["name"] if held else None
        return [Expect(EV.ItemDrawn, 1.0, on="self", what=ctx.obj["name"], data={"stowed": stowed})]

    def arrange(self, p: dict, sc: dict) -> None:  # noqa: ARG002  the Step interface
        """The attacker's pack has a light object, and the command names its first item."""
        _pack_something(sc, None)


MADE_UP_GEAR = {  # balance.scenario()'s piece of equipment when the pool has none
    "name": "made-up cap",
    "tags": ["light", "equipment"],
    "wear": {"slot": "head", "soak": {"blunt": 1}},
}
EQUIPMENT = "equipment"


def _worn_slot(actor: dict, obj: dict | None) -> int | None:
    """The index in `actor`'s worn gear of the piece a command names (`obj`): itself, else the first equal one."""
    if obj is None:
        return None
    worn = R.worn_of(actor)
    same = next((i for i, x in enumerate(worn) if x is obj), None)
    return same if same is not None else next((i for i, x in enumerate(worn) if x == obj), None)


def _gear_something(sc: dict, where: str) -> None:
    """balance.scenario(): the attacker carries (`where` "pack") or wears ("worn") a piece, and the command names it."""
    s = R.st(sc["actor"])
    items = s.setdefault(where, [])
    slot = next((i for i, o in enumerate(items) if R.wear_of(o)), None)
    if slot is None:
        o = _b().object_with(EQUIPMENT)
        if not R.wear_of(o):
            o = copy.deepcopy(MADE_UP_GEAR)
        items.append(o)
        slot = len(items) - 1
        sc["notes"].append(f"attacker {'carries' if where == 'pack' else 'wears'} {o['name']}")
    sc["item"] = slot


class Wear(Step):
    """A self action: the pack item the command names is put on, into its slot (the load doesn't change)."""

    kind = "wear"
    targets = ("self",)
    uses = ("item",)
    stage = "own"
    SLOT = 14.7

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002  the Step interface
        """An item of the pack, a piece of equipment whose slot is free."""
        if why := item_problem(c.actor, c.obj):
            return why
        return R.slot_problem(c.actor, c.obj)

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Out of the pack onto the wearer (`ItemWorn`)."""
        slot = _packed(ctx.actor, ctx.obj)
        if slot is None:
            return
        piece = ctx.sa.setdefault("pack", []).pop(slot)
        ctx.sa.setdefault("worn", []).append(piece)
        ctx.ev.emit(EV.ItemWorn(who=R.fid(ctx.actor), item=piece["name"]))

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002  the Step interface
        """Words."""
        return ["Puts on the chosen piece of equipment from the pack (i), if its slot is free"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """`ItemWorn` of the chosen piece (what it is worth is the AI's: ai.gear_worth())."""
        if _packed(ctx.actor, ctx.obj) is None or R.slot_problem(ctx.actor, ctx.obj):
            return []
        return [Expect(EV.ItemWorn, 1.0, on="self", what=ctx.obj["name"])]

    def arrange(self, p: dict, sc: dict) -> None:  # noqa: ARG002  the Step interface
        """The attacker's pack has a piece of equipment, and the command names it."""
        _gear_something(sc, "pack")


class TakeOff(Step):
    """A self action: the worn piece the command names goes into the pack (it always fits: the load doesn't change)."""

    kind = "take_off"
    targets = ("self",)
    uses = ("item",)
    stage = "own"
    SLOT = 14.7

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002  the Step interface
        """A piece the actor wears (the command's `item` indexes the worn gear)."""
        if c.obj is None:
            return "needs --item"
        return "not wearing that" if _worn_slot(c.actor, c.obj) is None else None

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Off the wearer into the pack (`ItemTakenOff`)."""
        slot = _worn_slot(ctx.actor, ctx.obj)
        if slot is None:
            return
        piece = ctx.sa["worn"].pop(slot)
        ctx.sa.setdefault("pack", []).append(piece)
        ctx.ev.emit(EV.ItemTakenOff(who=R.fid(ctx.actor), item=piece["name"]))

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002  the Step interface
        """Words."""
        return ["Takes off the chosen worn piece (i) and puts it in the pack"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
        """`ItemTakenOff` (worth nothing to the AI)."""
        if _worn_slot(ctx.actor, ctx.obj) is None:
            return []
        return [Expect(EV.ItemTakenOff, 1.0, on="self", what=ctx.obj["name"])]

    def arrange(self, p: dict, sc: dict) -> None:  # noqa: ARG002  the Step interface
        """The attacker wears a piece of equipment, and the command names it."""
        _gear_something(sc, "worn")


class ThrowHeld(Step):
    """What the actor holds is thrown: it leaves the hand, hit or miss, and lies on the defender's cell."""

    kind = "throw_held"
    arranged = False  # the held object comes with requires.holding_tag
    targets = ("opponent", "area")
    lists = ("always",)
    stage = "range_first"
    SLOT = 7.0

    def validate(self, p: dict, a: dict) -> str | None:  # noqa: ARG002  the Step interface
        """In an area action, only a burst is thrown (it lands on the aimed cell)."""
        spec = Q.area(a)
        if spec is not None and spec["shape"] != "burst":
            return "an area action throws only in a burst"
        return None

    def check(self, p: dict, c: Check) -> str | None:  # noqa: ARG002  the Step interface
        """Within throwing range."""
        d = R.throw_dist(c.actor, c.target, c.grid)
        return "too far to throw" if d is not None and d > R.THROW_RANGE else None

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """Out of the hand onto the defender's cell, or an area's aimed cell (`ObjectThrown`)."""
        held = ctx.held
        if held:
            to = ctx.aim if Q.area(ctx.a) else R.position(ctx.target)
            R.drop_held(ctx.actor, at=to)
            ctx.ev.emit(EV.ObjectThrown(by=R.fid(ctx.actor), item=held["name"], to=to))

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002  the Step interface
        """Words."""
        return ["Thrown: leaves the hand, hit or miss"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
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
    targets = ("opponent", "area")
    SLOT = 9.5

    def validate(self, p: dict, a: dict) -> str | None:  # noqa: ARG002  the Step interface
        """It follows the damage of a held object."""
        if not any(s.get("held") for s in Q.steps(a, "damage")):
            return "needs a damage step with held: true"
        return None

    def apply(self, p: dict, ctx: StepCtx) -> None:  # noqa: ARG002  the Step interface
        """A breakable object is gone (`ObjectBroke`); a thrown one too, off the cell where it landed."""
        held = ctx.held
        if held and "breakable" in held.get("tags", []):
            ctx.sa["holding"] = None
            if Q.thrown(ctx.a) and Q.area(ctx.a):  # thrown in a burst: it broke on the aimed cell
                _sweep(ctx, held["name"], ctx.aim)
            elif Q.thrown(ctx.a) and ctx.target is not None:  # throw_held put the copy on their cell: it broke there
                _sweep(ctx, held["name"], R.position(ctx.target))
            ctx.ev.emit(EV.ObjectBroke(by=R.fid(ctx.actor), item=held["name"]))

    def describe(self, p: dict, view: View) -> list[str]:  # noqa: ARG002  the Step interface
        """Words."""
        return ["A breakable object breaks on a hit"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:  # noqa: ARG002  the Step interface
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


def _pack_something(sc: dict, tag: str | None) -> None:
    """balance.scenario(): the attacker carries an object (tagged `tag`; any for None), and the command names it."""
    pack = R.st(sc["actor"]).setdefault("pack", [])
    slot = next((i for i, o in enumerate(pack) if tag is None or tag in o.get("tags", [])), None)
    if slot is None:
        o = _b().object_with(tag or SPARE_TAG)
        if tag == CONSUMABLE and not o.get("use"):
            o = copy.deepcopy(MADE_UP_CONSUMABLE)
        pack.append(o)
        slot = len(pack) - 1
        sc["notes"].append(f"attacker carries {o['name']}")
    sc["item"] = slot


CONSUMABLE = "consumable"


def _source(p: dict, actor: dict | None, obj: dict | None) -> dict | None:
    """What `use_held` uses: the held object, or (`from: "pack"`) the pack item the command names."""
    if actor is None:
        return None
    if p.get("from") == "pack":
        slot = _packed(actor, obj)
        return R.pack_of(actor)[slot] if slot is not None else None
    return R.st(actor).get("holding")


class UseHeld(Step):
    """The held consumable (or the pack's, `from: "pack"`) is used on the actor or the defender; a use is spent."""

    kind = "use_held"
    targets = ("self", "opponent")
    stage = "own"
    SLOT = 16.5

    def uses_of(self, p: dict) -> tuple[str, ...]:
        """From the pack it reads the command's `item`."""
        return ("item",) if p.get("from") == "pack" else ()

    def check(self, p: dict, c: Check) -> str | None:
        """Something with a `use` in hand (or, from the pack, the named item has one); a mender with work to do."""
        if p.get("from") == "pack":
            if why := item_problem(c.actor, c.obj):
                return why
            if not (_source(p, c.actor, c.obj) or {}).get("use"):
                return "nothing to use in the pack"
        else:
            held = R.st(c.actor).get("holding")
            if not (held and held.get("use")):
                return "nothing to use in hand"
        person = c.actor if c.a.get("target") == "self" else c.target
        return idle_mender(_source(p, c.actor, c.obj), person)

    def apply(self, p: dict, ctx: StepCtx) -> None:
        """Benefits (heal, stamina, remove), then downsides (gives, hurt), each with its check; then a use is spent."""
        held = _source(p, ctx.actor, ctx.obj)
        person, _ = _person(ctx)
        if not held or not held.get("use") or person is None or R.dead(person):
            return
        use, ps, ev = held["use"], R.st(person), ctx.ev
        if use.get("heal"):
            R.restore_hp(person, ctx.dice.roll("use", person, use["heal"]), ev)
        if use.get("mend"):
            mend(ctx.actor, person, use["mend"], ev)
        before = ps["stamina"]
        if use.get("stamina"):
            ps["stamina"] = max(0, min(ps["max_stamina"], before + use["stamina"]))
        for cond in sorted(use.get("remove") or (), key=lambda c: c != "unconscious"):  # woken first: then undazed
            _take_off(person, cond, ev, ctx.dice)
        given = [(cond, turns) for cond, turns, chk in _entries(use) if not _resisted(person, chk, ctx)]
        if given:
            R.given(ev, person, R.apply_all(person, given, ev, dice=ctx.dice))
        hp, chk = _hurt(use)
        if hp and not _resisted(person, chk, ctx) and (lost := min(hp, ps["hp"] - 1)) > 0:
            ps["hp"] -= lost
            ev.emit(EV.Damaged(who=R.fid(person), amount=lost, cause="use", max_hp=ps["max_hp"]))
        left = Q.uses_left(held) - 1
        after = {**held, "uses": left} if left > 0 else None  # a new dict: the old one may be shared
        if p.get("from") == "pack":
            pack, slot = ctx.sa["pack"], _packed(ctx.actor, held)
            pack[slot : slot + 1] = [after] if after else []  # used up: it leaves the pack
        else:
            ctx.sa["holding"] = after
        ev.emit(
            EV.ItemUsed(
                by=R.fid(ctx.actor),
                on=R.fid(person),
                item=held["name"],
                left=max(0, left),
                stamina=ps["stamina"] - before,
            )
        )

    def describe(self, p: dict, view: View) -> list[str]:
        """What the held object does, and its uses left."""
        if p.get("from") == "pack":
            return ["Uses the chosen pack item (i): what it does depends on it"]
        held = R.st(view.actor).get("holding") if view.actor is not None else None
        if not held or not held.get("use"):
            return ["Uses the held object (what it does depends on it)"]
        n = Q.uses_left(held)
        return [f"Uses the held {held['name']}: {', '.join(Q.use_words(held))} ({n} use{'s' if n != 1 else ''} left)"]

    def expected(self, p: dict, ctx: StepCtx) -> list[Expect]:
        """Healing, getting up, stamina, the conditions ended and given, the HP lost; a downside by its fail chance."""
        person, on = _person(ctx)
        return use_facts(_source(p, ctx.actor, ctx.obj), person, on)

    def arrange(self, p: dict, sc: dict) -> None:
        """The attacker holds (or carries) something with a `use` (a made-up one when the pool has no consumable)."""
        if p.get("from") == "pack":
            _pack_something(sc, CONSUMABLE)
            return
        if not (R.st(sc["actor"]).get("holding") or {}).get("use"):
            R.st(sc["actor"])["holding"] = copy.deepcopy(MADE_UP_CONSUMABLE)
            sc["notes"].append(f"attacker holds {MADE_UP_CONSUMABLE['name']}")


def idle_mender(held: dict | None, person: dict | None) -> str | None:
    """Why a consumable whose `use` mends can't help `person`: nothing in its `use` would apply (None: it can).

    Only for a mending object (others are used whatever they do): its mend can't apply (no knockdown, or `mended`)
    and no other benefit applies (HP or stamina to give back, a condition it ends).
    """
    use = (held or {}).get("use") or {}
    if not use.get("mend") or person is None or R.dead(person):
        return None
    if mend_problem(person) is None:
        return None
    s = R.st(person)
    if use.get("heal") and s["hp"] < s["max_hp"]:
        return None
    if use.get("stamina", 0) > 0 and s["stamina"] < s["max_stamina"]:
        return None
    if any(R.has(person, c) for c in use.get("remove") or ()):
        return None
    if use.get("gives") or use.get("hurt"):
        return None
    return f"nothing the {held['name']} can do for them"


def use_facts(held: dict | None, person: dict | None, on: str) -> list[Expect]:
    """What using the consumable `held` on `person` would do (`on`: "self" or "target"), as UseHeld expects it."""
    if not held or not held.get("use") or person is None or R.dead(person):
        return []
    use, ps = held["use"], R.st(person)
    out = []
    if use.get("heal"):
        dist = dice_dist(use["heal"])
        out.append(Expect(EV.Healed, 1.0, dist, on=on))
        if ps["hp"] <= 0:
            out.append(Expect(EV.BackUp, sum(q for v, q in dist if ps["hp"] + v > 0), on=on))
    if use.get("mend") and mend_problem(person) is None:
        out.append(Expect(EV.Mended, 1.0, ((min(use["mend"], ps.get("knockdowns", 0)), 1.0),), on=on))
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
