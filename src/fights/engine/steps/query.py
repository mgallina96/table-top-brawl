"""Questions about an action: the one place the rest of the program reads one.

The AI, the fight screen, the balance figures and the rating ask what an action does through these functions and never
look at its fields. Each takes the action's dict (and, for a few, the condition list it is about). Pure, no state, and
free of the rest of the engine so the rules, the AI and the screens can all import it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from fights.engine.vocab import NERVE_DC, RANGES

if TYPE_CHECKING:
    from collections.abc import Iterable


class Cond(NamedTuple):
    """One condition an action gives or takes: its name, a timer override, the margin it needs."""

    cond: str
    turns: int | None = None
    min_margin: int = 0


def entry(e: str | dict) -> Cond:
    """A condition entry (a name, or {cond, min_margin, turns}) as a `Cond`."""
    if isinstance(e, str):
        return Cond(e)
    return Cond(e["cond"], e.get("turns"), e.get("min_margin", 0))


# --------------------------------------------------------------------------- the roll


def rolls(a: dict) -> bool:
    """Whether using `a` rolls attack against defense (an automatic action and a plain self action don't)."""
    if a.get("target", "opponent") == "self":
        return bool(a.get("vs_clinchers"))
    return not a.get("auto")


def auto(a: dict) -> bool:
    """Whether `a` always works: no roll to win."""
    return not rolls(a)


def vs_clinchers(a: dict) -> bool:
    """Whether `a` is a self action contesting every clinched opponent (scramble up)."""
    return bool(a.get("vs_clinchers"))


def attack(a: dict) -> str | None:
    """The stat spec the actor rolls with ("STR", "STR|AGI"), None without a roll."""
    return a.get("attack") if rolls(a) else None


def defense(a: dict) -> str | None:
    """The stat spec the defender rolls with, None without a roll."""
    return a.get("defense") if rolls(a) else None


def to_hit(a: dict) -> int:
    """The flat bonus (or penalty) to the attack."""
    return a.get("to_hit", 0) if rolls(a) else 0


def charge(a: dict) -> bool:
    """Whether `a` is a charge: +1 attack and +1 damage after a straight run-up of 2 cells or more."""
    return bool(a.get("charge"))


# --------------------------------------------------------------------------- harm and help


def damage_dice(a: dict) -> str | None:
    """The dice of the action's own damage ("1d8"), None when it deals none (or only what is held)."""
    return a.get("damage")


def damage_stat(a: dict) -> str | None:
    """The stat whose bonus the damage adds, None when there is none."""
    return a.get("damage_stat")


def held_damage(a: dict) -> bool:
    """Whether the damage comes from the held object's dice (a swing, a throw)."""
    return bool(a.get("held_damage"))


def thrown(a: dict) -> bool:
    """Whether the action throws what is in the hand (it leaves it, hit or miss)."""
    return a.get("held_after") == "drop"


def breaks_held(a: dict) -> bool:
    """Whether the action breaks what is in the hand when it is breakable."""
    return a.get("held_after") == "break_if_breakable"


def heal(a: dict) -> str | None:
    """The dice of the HP the action restores, None when it doesn't heal."""
    return a.get("heal")


def stamina_gain(a: dict) -> int:
    """The stamina a self action restores (catching breath), 0 for none."""
    return a.get("stamina_gain", 0)


def self_damage(a: dict) -> int:
    """The HP the action costs the actor, 0 for none."""
    return a.get("self_damage", 0)


# --------------------------------------------------------------------------- conditions


def conditions(a: dict, slot: str = "on_hit", on: str = "target") -> list[Cond]:
    """The conditions the action gives, in list order.

    `slot` is "on_hit", "on_crit" or "on_miss"; `on` is "target" (the defender's) or "self" (the actor's).
    """
    if on == "target":
        entries = a.get(slot, []) if slot in ("on_hit", "on_crit") else []
    elif slot == "on_hit":
        entries = a.get("self_conditions", [])
    elif slot == "on_miss":
        entries = a.get("on_miss_self", [])
    else:
        entries = []
    return [entry(e) for e in entries]


def applying(entries: Iterable[Cond], margin: int | None = None) -> list[tuple[str, int | None]]:
    """(condition, turns) of the entries the roll's margin reaches (None: no roll, every entry applies)."""
    return [(e.cond, e.turns) for e in entries if margin is None or margin >= e.min_margin]


def removes(a: dict, on: str = "target") -> list[str]:
    """The conditions the action takes off the defender (`on="target"`) or the actor (`on="self"`)."""
    return list(a.get("remove_self_conditions" if on == "self" else "remove_target_conditions", []))


def removes_own(a: dict, cond: str) -> bool:
    """Whether the action takes `cond` off the actor."""
    return cond in removes(a, "self")


# --------------------------------------------------------------------------- places and moves


def set_range(a: dict) -> str | None:
    """The distance a hit leaves the pair at: "clinch", "striking" (it lets go or throws), "apart", or None."""
    return a.get("set_range")


def move(a: dict) -> str | None:
    """The movement the action carries itself: "dash", "disengage", or None."""
    return a.get("move")


def push(a: dict) -> int | None:
    """The cells a hit shoves the defender, None for no shove."""
    return a.get("push")


def drag(a: dict) -> int | None:
    """The cells the actor drags the clinched defender along, None for no drag."""
    return a.get("drag")


def flee(a: dict) -> bool:
    """Whether the action is a flight: the actor leaves the fight."""
    return bool(a.get("flee"))


def closing(a: dict) -> bool:
    """A closing action (tackle, lunge): usable from apart, it ends at striking or in a clinch.

    On the grid it is used from 2 cells away and steps in first.
    """
    return "apart" in a.get("range", RANGES) and a.get("set_range") in ("striking", "clinch") and not a.get("move")


def slipping(a: dict) -> bool:
    """An action that gets the actor out of reach on a hit (a slip-away: no move or push)."""
    return a.get("set_range") == "apart" and not a.get("move") and not a.get("push")


def landing(a: dict) -> bool:
    """A throw: from a clinch to striking distance, the defender ending prone."""
    return (
        a.get("range") == ["clinch"]
        and a.get("set_range") == "striking"
        and any(c.cond == "prone" for c in conditions(a, "on_hit"))
    )


def splits(a: dict) -> bool:
    """Whether the turn's free movement may be split around the action (a move after it, `then`).

    Every action but the ones that carry the movement themselves (a move, a drag, a flight, a closing action's
    step-in, a slip-away).
    """
    return not (a.get("move") or a.get("drag") or a.get("flee") or closing(a) or slipping(a))


# --------------------------------------------------------------------------- objects, holds, minds


def picks_up(a: dict) -> bool:
    """Whether the action picks an object up (the one the command names)."""
    return bool(a.get("picks_up"))


def disarm(a: dict) -> bool:
    """Whether a hit makes the defender drop what they hold."""
    return bool(a.get("disarm"))


def submission(a: dict) -> dict | None:
    """The action's submission as a dict (`true` = a plain lock after 2 hits), None for no hold.

    Keys: lock_at, escape_penalty, hold {stamina, damage, conditions}, pass_out {at, turns, check, dc}, yield_check.
    """
    sub = a.get("submission")
    if not sub:
        return None
    return {"lock_at": 2, **(sub if isinstance(sub, dict) else {})}


def compel(a: dict) -> dict | None:
    """The action's compulsion with its defaults, None for none.

    Keys: category (a list), actions (ids), target free|actor|choose, turns, min_margin, fallback free|skip, resist
    {stat, dc} (NRV against the default DC if missing), broken_by_damage.
    """
    c = a.get("compel")
    if not c:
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
    i = a.get("interrupt")
    if i is None:
        return None
    return {"range": i.get("range", "striking"), "min_margin": i.get("min_margin", 0)}


def affects_target(a: dict) -> bool:
    """Whether the action does something to the defender besides giving conditions or a compulsion.

    Damage (or a held object's), healing, a move of either one, a shove, a drag, a clinch, a throw, a disarm, a hold,
    a break of the defender's hold, a condition taken off them, a flight, a pick-up.
    """
    return bool(
        damage_dice(a)
        or held_damage(a)
        or heal(a)
        or move(a)
        or push(a)
        or drag(a)
        or set_range(a)
        or disarm(a)
        or submission(a)
        or interrupt(a)
        or removes(a)
        or flee(a)
        or picks_up(a)
    )
