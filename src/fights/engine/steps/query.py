"""Questions about an action: the one place the rest of the program reads one.

The AI, the fight screen, the balance figures and the rating ask what an action does through these functions and never
look at its lists. Each takes the action's dict (and, for a few, which list a question is about). Pure, no state, and
free of the rest of the engine so the rules, the AI and the screens can all import it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from fights.engine.vocab import NERVE_DC

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Iterator

LISTS = ("before", "always", "on_hit", "on_crit", "on_miss")
HIT_LISTS = ("on_hit", "on_crit")
# the steps that do something to the defender besides giving conditions or a compulsion
AFFECTS = frozenset(
    (
        "damage",
        "kill",
        "heal",
        "dash",
        "disengage",
        "push",
        "drag",
        "clinch",
        "unclinch",
        "slip_away",
        "throw",
        "disarm",
        "submission",
        "break_holds",
        "flee",
        "pick_up",
        "use_held",
    )
)
MOVERS = ("dash", "disengage", "drag", "flee", "close_in", "slip_away")  # the steps that carry the actor's movement


class Cond(NamedTuple):
    """One condition an action gives: its name, a timer override, the margin it needs."""

    cond: str
    turns: int | None = None
    min_margin: int = 0


def entry(e: str | dict) -> Cond:
    """A condition entry (a name, or {cond, min_margin, turns}) as a `Cond`."""
    if isinstance(e, str):
        return Cond(e)
    return Cond(e["cond"], e.get("turns"), e.get("min_margin", 0))


def cond_words(e: str | dict | Cond, *, margin: bool = True) -> str:
    """`dazed (margin>=3, 2 turns)`: a condition entry in words (`margin` False: the margin means nothing here)."""
    c = e if isinstance(e, Cond) else entry(e)
    bits = ([f"margin>={c.min_margin}"] if margin and c.min_margin else []) + ([f"{c.turns} turns"] if c.turns else [])
    return c.cond + (f" ({', '.join(bits)})" if bits else "")


def damage_kinds(kind: object, also: object) -> str:
    """` fire, plus 1d4 poison`: a damage's type and extra parts in words (empty when it names neither)."""
    out = f" {kind}" if kind else ""
    for x in also if isinstance(also, list) else ():
        if isinstance(x, dict):
            out += f"{',' if out else ''} plus {x.get('dice', '?')} {x.get('type', '?')}"
    return out


def source_damage(src: dict) -> str:
    """`1d6 fire, plus 1d4 poison damage`: what a hold or a cell effect deals, in words."""
    return f"{src['damage']}{damage_kinds(src.get('damage_type'), src.get('damage_also'))} damage"


INFLICT_WORDS = {
    "burning": "sets them alight",
    "wet": "soaks them",
    "poisoned": "poisons them",
    "bleeding": "makes them bleed",
}


def inflict_words(o: dict) -> list[str]:
    """What an object's `inflicts` say in words, one phrase per entry ("sets them alight", "gives them dazed")."""
    out = []
    for e in o.get("inflicts") or []:
        if isinstance(e, (str, dict)):
            c = entry(e)
            out.append(
                INFLICT_WORDS.get(c.cond, f"gives them {c.cond}")
                + (f" (margin>={c.min_margin})" if c.min_margin else "")
            )
    return out


# what a consumable gives, in the details' words ("slows"); any other condition is "gives <cond>"
GIVE_WORDS = {
    "slowed": "slows",
    "hastened": "hastens",
    "poisoned": "poisons",
    "bleeding": "makes them bleed",
    "burning": "sets them alight",
    "wet": "soaks them",
    "dazed": "dazes",
    "rattled": "rattles",
    "bolstered": "bolsters",
}


def _avoids(chk: object) -> str:
    """`, END 9 avoids`: a downside's check in words (empty without one)."""
    return f", {chk['stat']} {chk['dc']} avoids" if isinstance(chk, dict) and "stat" in chk and "dc" in chk else ""


def use_words(o: dict) -> list[str]:
    """What using a consumable does, one phrase each: "heals 2d4", "ends bleeding", "poisons, END 9 avoids"."""
    use = o.get("use") if isinstance(o.get("use"), dict) else {}
    out = []
    if use.get("heal"):
        out.append(f"heals {use['heal']}")
    if isinstance(use.get("mend"), int):
        out.append(f"tends {use['mend']} wound" + ("s" if use["mend"] != 1 else ""))
    st = use.get("stamina")
    if isinstance(st, int) and st:
        out.append(f"{st} stamina" if st > 0 else f"takes {-st} stamina")
    if use.get("remove"):
        out.append("ends " + ", ".join(str(c) for c in use["remove"]))
    for e in use.get("gives") or []:
        cond = e if isinstance(e, str) else e.get("cond", "?") if isinstance(e, dict) else "?"
        turns = e.get("turns") if isinstance(e, dict) else None
        words = GIVE_WORDS.get(cond, f"gives {cond}") + (f" ({turns} turns)" if turns else "")
        out.append(words + (_avoids(e.get("check")) if isinstance(e, dict) else ""))
    hurt = use.get("hurt")
    if isinstance(hurt, int):
        out.append(f"costs {hurt} HP")
    elif isinstance(hurt, dict):
        out.append(f"costs {hurt.get('hp', '?')} HP" + _avoids(hurt.get("check")))
    return out


def _signed(terms: object) -> str:
    """{key: n} as "key +n, key -n" (anything else as it is)."""
    if not isinstance(terms, dict):
        return str(terms)
    return ", ".join(f"{k} {n:+d}" if isinstance(n, int) else f"{k} {n}" for k, n in terms.items())


def wear_words(o: dict) -> list[str]:
    """What wearing a piece does, one phrase each: "worn on the head", "resistant to fire", "resists dazed, END 8"."""
    w = o.get("wear") if isinstance(o.get("wear"), dict) else {}
    if not w:
        return []
    out = [f"worn on the {w.get('slot', '?')}" if w.get("slot") != "accessory" else "worn as an accessory"]
    if w.get("stats"):
        out.append(_signed(w["stats"]))
    if w.get("resistant"):
        out.append("resistant to " + ", ".join(str(k) for k in w["resistant"]))
    mods = w.get("mods") if isinstance(w.get("mods"), dict) else {}
    for side in ("attack", "defense"):
        if mods.get(side):
            out.append(f"{side} {_signed(mods[side])}")
    if w.get("immune"):
        out.append("stops " + ", ".join(str(c) for c in w["immune"]))
    for r in w.get("resist") or []:
        if isinstance(r, dict):
            chk = r.get("check") if isinstance(r.get("check"), dict) else {}
            out.append(f"resists {r.get('cond', '?')}, {chk.get('stat', '?')} {chk.get('dc', '?')}")
    return out


def uses_left(o: dict) -> int:
    """How many uses a consumable has left (absent: 1)."""
    n = o.get("uses", 1)
    return n if isinstance(n, int) else 1


# --------------------------------------------------------------------------- the steps themselves


_PLANS: dict[int, tuple[dict, dict, dict]] = {}  # id(action) -> (action, its first step of each type, notes)
PLANS_MAX = 20000  # actions remembered


def plan(a: dict) -> dict[str, dict]:
    """The action's first step of each type, remembered per action (the asks below are made millions of times).

    An action is read as it was the first time it was asked about: whoever edits one in place (the editor's lint and
    analysis, a test arranging one) calls `forget()` first.
    """
    hit = _PLANS.get(id(a))
    if hit is not None and hit[0] is a:
        return hit[1]
    return _read(a)[1]


def notes(a: dict) -> dict:
    """A scratch dict that lives as long as the action is remembered (the rules keep what they worked out in it)."""
    hit = _PLANS.get(id(a))
    return (hit if hit is not None and hit[0] is a else _read(a))[2]


def _read(a: dict) -> tuple[dict, dict, dict]:
    """Read the action's steps and remember them."""
    found: dict[str, dict] = {}
    for name in LISTS:
        for s in a.get(name) or ():
            found.setdefault(s["step"], s)
    if len(_PLANS) >= PLANS_MAX:
        _PLANS.clear()
    _PLANS[id(a)] = entry = (a, found, {})
    return entry


def forget(a: dict) -> None:
    """Read `a` again the next time it is asked about (it was edited in place)."""
    _PLANS.pop(id(a), None)


def kinds(a: dict) -> Collection[str]:
    """The step types the action carries."""
    return plan(a).keys()


def steps(a: dict, kind: str, lists: Iterable[str] | None = None) -> list[dict]:
    """The steps of this type, in list order (`lists`: only these lists; default every list)."""
    if kind not in plan(a):
        return []
    return [s for name in lists or LISTS for s in a.get(name) or () if s["step"] == kind]


def first(a: dict, kind: str, lists: Iterable[str] | None = None) -> dict | None:
    """The first step of this type, or None."""
    if lists is None:
        return plan(a).get(kind)
    for name in lists:
        for s in a.get(name) or ():
            if s["step"] == kind:
                return s
    return None


def has(a: dict, kind: str) -> bool:
    """Whether the action has a step of this type."""
    return kind in plan(a)


def all_steps(a: dict) -> Iterator[tuple[str, dict]]:
    """(list name, step) for every step, list by list."""
    for name in LISTS:
        for s in a.get(name) or ():
            yield name, s


# --------------------------------------------------------------------------- the roll


def area(a: dict) -> dict | None:
    """An area action's `area` ({shape, size, aim_range}), None for an action on one defender or on oneself."""
    return a.get("area") if a.get("target") == "area" else None


def aims(a: dict) -> bool:
    """Whether the action is aimed at a cell (an area action other than `around`, a jump): its command carries `aim`."""
    spec = area(a)
    return (spec is not None and spec["shape"] != "around") or jumps(a)


def jumps(a: dict) -> bool:
    """Whether the action is a jump (a `jump` step): aimed at the cell it lands on, spending the turn's movement."""
    return has(a, "jump")


def hits(a: dict) -> int:
    """How many hits the action plays (its `hits`; 1 without)."""
    return a.get("hits") or 1


def spread(a: dict) -> bool:
    """Whether the action's hits may go to fighters (an area's shells to cells) of their own."""
    return bool(a.get("spread")) and hits(a) > 1


def roll(a: dict) -> dict | None:
    """The action's `roll` ({attack, defense, to_hit, charge, against} with its defaults), None when it never rolls."""
    r = a.get("roll")
    if not r:
        return None
    return {"to_hit": 0, "charge": False, "against": "target", **r}


def rolls(a: dict) -> bool:
    """Whether using `a` rolls attack against defense (an automatic action and a plain self action don't)."""
    return bool(a.get("roll"))


def auto(a: dict) -> bool:
    """Whether `a` always works: no roll to win."""
    return not a.get("roll")


def vs_clinchers(a: dict) -> bool:
    """Whether `a` is a self action contesting every clinched opponent (scramble up)."""
    return (a.get("roll") or {}).get("against") == "clinchers"


def attack(a: dict) -> str | None:
    """The stat spec the actor rolls with ("STR", "STR|AGI"), None without a roll."""
    return (a.get("roll") or {}).get("attack")


def defense(a: dict) -> str | None:
    """The stat spec the defender rolls with, None without a roll."""
    return (a.get("roll") or {}).get("defense")


def to_hit(a: dict) -> int:
    """The flat bonus (or penalty) to the attack."""
    return (a.get("roll") or {}).get("to_hit", 0)


def charge(a: dict) -> bool:
    """Whether `a` is a charge: +1 attack and +1 damage after a straight run-up of 2 cells or more."""
    return bool((a.get("roll") or {}).get("charge"))


# --------------------------------------------------------------------------- harm and help


def damage_dice(a: dict) -> str | None:
    """The dice of the action's own damage ("1d8"), None when it deals none (or only what is held)."""
    s = first(a, "damage")
    return s.get("dice") if s else None


def damage_stat(a: dict) -> str | None:
    """The stat whose bonus the damage adds, None when there is none."""
    s = first(a, "damage")
    return s.get("stat") if s else None


def held_damage(a: dict) -> bool:
    """Whether the damage comes from the held object's dice (a swing, a throw)."""
    s = first(a, "damage")
    return bool(s and s.get("held"))


def thrown(a: dict) -> bool:
    """Whether the action throws what is in the hand (it leaves it, hit or miss)."""
    return has(a, "throw_held")


def breaks_held(a: dict) -> bool:
    """Whether the action breaks what is in the hand when it is breakable."""
    return has(a, "break_held")


def flies(a: dict, held: dict | None) -> bool:
    """Whether what is in the hand flies at the defender: thrown, or a ranged weapon shot."""
    return bool(held) and (thrown(a) or (held_damage(a) and "ranged" in held.get("tags", [])))


def aimed(a: dict) -> bool:
    """Whether the action is meant to land on the defender (a miss never touches them): it hurts, kills or swings."""
    return has(a, "damage") or has(a, "kill")


def heal(a: dict) -> str | None:
    """The dice of the HP the action restores, None when it doesn't heal."""
    s = first(a, "heal")
    return s["dice"] if s else None


def stamina_gain(a: dict) -> int:
    """The stamina a self action restores (catching breath), 0 for none."""
    s = first(a, "catch_breath")
    return s["stamina"] if s else 0


def uses_held(a: dict) -> bool:
    """Whether the action uses the held consumable (a `use_held` step)."""
    return has(a, "use_held")


def self_damage(a: dict) -> int:
    """The HP the action costs the actor, 0 for none."""
    s = first(a, "self_damage")
    return s["hp"] if s else 0


# --------------------------------------------------------------------------- conditions


def conditions(a: dict, slot: str = "on_hit", on: str = "target") -> list[Cond]:
    """The conditions the action gives in a list (`slot`: "on_hit", "on_crit" or "on_miss"), in list order.

    `on` is "target" (the defender's) or "self" (the actor's).
    """
    return [
        Cond(s["cond"], s.get("turns"), s.get("min_margin", 0))
        for s in steps(a, "condition", (slot,))
        if s.get("on", "target") == on
    ]


def applying(entries: Iterable[Cond], margin: int | None = None) -> list[tuple[str, int | None]]:
    """(condition, turns) of the entries the roll's margin reaches (None: no roll, every entry applies)."""
    return [(e.cond, e.turns) for e in entries if margin is None or margin >= e.min_margin]


def removes(a: dict, on: str = "target") -> list[str]:
    """The conditions the action takes off the defender (`on="target"`) or the actor (`on="self"`)."""
    return [c for s in steps(a, "remove") if s.get("on", "target") == on for c in s["conds"]]


def removes_own(a: dict, cond: str) -> bool:
    """Whether the action takes `cond` off the actor."""
    return cond in removes(a, "self")


# --------------------------------------------------------------------------- places and moves


def set_range(a: dict) -> str | None:
    """The distance a hit leaves the pair at: "clinch", "striking" (it lets go or throws), "apart", or None."""
    k = plan(a)
    if "clinch" in k:
        return "clinch"
    if "unclinch" in k or "throw" in k:
        return "striking"
    return "apart" if "slip_away" in k else None


def move(a: dict) -> str | None:
    """The movement the action carries itself: "dash", "disengage", or None."""
    k = plan(a)
    if "dash" in k:
        return "dash"
    return "disengage" if "disengage" in k else None


def push(a: dict) -> int | None:
    """The cells a hit shoves the defender, None for no shove."""
    s = first(a, "push")
    return s["cells"] if s else None


def drag(a: dict) -> int | None:
    """The cells the actor drags the clinched defender along, None for no drag."""
    s = first(a, "drag")
    return s["cells"] if s else None


def flee(a: dict) -> bool:
    """Whether the action is a flight: the actor leaves the fight."""
    return has(a, "flee")


def closing(a: dict) -> bool:
    """A closing action (tackle, lunge): usable from apart, it steps in first (a `close_in` step)."""
    return has(a, "close_in")


def slipping(a: dict) -> bool:
    """An action that gets the actor out of reach on a hit (a `slip_away` step)."""
    return has(a, "slip_away")


def landing(a: dict) -> bool:
    """A throw: from a clinch to striking distance, the defender ending prone (a `throw` step)."""
    return has(a, "throw")


def splits(a: dict) -> bool:
    """Whether the turn's free movement may be split around the action (a move after it, `then`).

    Every action but the ones that carry the movement themselves (a dash, a disengage, a drag, a flight, a closing
    action's step-in, a slip-away).
    """
    return plan(a).keys().isdisjoint(MOVERS)


# --------------------------------------------------------------------------- objects, holds, minds


def picks_up(a: dict) -> bool:
    """Whether the action picks an object up (the one the command names)."""
    return has(a, "pick_up")


def on_container(a: dict) -> bool:
    """Whether the action works on a container the command names (unlock, loot, put_in)."""
    return has(a, "unlock") or has(a, "loot") or has(a, "put_in")


def takes_content(a: dict) -> bool:
    """Whether the command names one of a container's contents for this action (a loot)."""
    return has(a, "loot")


def disarm(a: dict) -> bool:
    """Whether a hit makes the defender drop what they hold."""
    return has(a, "disarm")


def submission(a: dict) -> dict | None:
    """The action's submission as a dict, None for no hold.

    Keys: lock_at (2 when the step has none), escape_penalty, hold {stamina, damage, conditions}, pass_out {at, turns,
    check, dc}, yield_check (the ones the step has).
    """
    s = first(a, "submission")
    if s is None:
        return None
    return {"lock_at": 2, **{k: v for k, v in s.items() if k not in ("step", "min_margin")}}


def compel(a: dict) -> dict | None:
    """The action's compulsion with its defaults, None for none.

    Keys: category (a list), actions (ids), target free|actor|choose, turns, min_margin, fallback free|skip, resist
    {stat, dc} (NRV against the default DC if missing), broken_by_damage.
    """
    c = first(a, "compel")
    if c is None:
        return None
    cats = c.get("category", [])
    return {
        "category": [cats] if isinstance(cats, str) else list(cats),
        "actions": list(c.get("actions", [])),
        "target": c.get("target", "free"),
        "turns": c.get("turns", 1),
        "min_margin": c.get("min_margin", 0),
        "fallback": c.get("fallback", "free"),
        "resist": {"stat": "NRV", "dc": NERVE_DC, **(c.get("resist") or {})},
        "broken_by_damage": c.get("broken_by_damage"),
    }


def interrupt(a: dict) -> dict | None:
    """What a hit does to the defender's hold on someone: {"range": where the two end up, "min_margin"}, or None."""
    s = first(a, "break_holds")
    if s is None:
        return None
    return {"range": s.get("range", "striking"), "min_margin": s.get("min_margin", 0)}


def affects_target(a: dict) -> bool:
    """Whether the action does something to the defender besides giving conditions or a compulsion.

    Damage (or a held object's), healing, a move of either one, a shove, a drag, a clinch, a throw, a disarm, a hold,
    a break of the defender's hold, a condition taken off them, a flight, a pick-up.
    """
    return any(
        s["step"] in AFFECTS or (s["step"] == "remove" and s.get("on", "target") == "target") for _, s in all_steps(a)
    )


def thresholds(a: dict) -> list[int]:
    """Every `min_margin` the action's steps ask for, sorted (the margins where its outcome changes)."""
    return sorted({s["min_margin"] for name, s in all_steps(a) if name in HIT_LISTS and s.get("min_margin")})


def uses(a: dict) -> frozenset[str]:
    """Which choices the command may carry for this action: to, away, land, object, item, compel_target."""
    from fights.engine import steps as S  # noqa: PLC0415  the step classes import this module

    return frozenset(u for _, s in all_steps(a) for u in S.STEPS[s["step"]].uses_of(s))


def takes_item(a: dict) -> bool:
    """Whether the command names a pack item for this action (a draw, a use from the pack)."""
    return "item" in uses(a)


def draws(a: dict) -> bool:
    """Whether the action takes a pack item into the hand (a `draw` step)."""
    return has(a, "draw")


def item_list(a: dict) -> str:
    """Which of the actor's lists the command's `item` indexes for this action: "pack", or "worn" (a `take_off`)."""
    return "worn" if has(a, "take_off") else "pack"


def wears(a: dict) -> bool:
    """Whether the action puts on a piece of equipment from the pack (a `wear` step)."""
    return has(a, "wear")
