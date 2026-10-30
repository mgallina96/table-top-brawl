"""The fight screen's words (fight.py): rolls, labels, risks and requirements as the log and the panels write them.

Shared by the fight screen's areas: the log (fight/log.py), the map pane (fight/map.py), the roster
(fight/roster.py), the turn panel and its details (fight/actions.py) and the app itself.
"""

from __future__ import annotations

import json

from fights.engine import ai as AI
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine.vocab import STATS
from fights.ui.mapview import standing

SELF = "__self__"

SUMMARY_STYLE = "bold #ff9e3d"  # the narrator's line: a color no other log line uses


def fmt_parts(parts: list) -> str:
    """A roll's parts for the log: `d10 5 + AGI 5 - 1 dazed`.

    The die and a stat read label first, any other term value first with its sign (the record already leaves zeros out).
    """
    out = []
    for i, (label, value) in enumerate(parts):
        sign = "-" if value < 0 else "+"
        term = f"{label} {abs(value)}" if label == "d10" or label in STATS else f"{abs(value)} {label}"
        out.append(term if i == 0 and value >= 0 else f"{sign} {term}")
    return " ".join(out)


def fmt_roll(total: int, parts: list | None) -> str:
    """`9 (d10 5 + AGI 5 - 1 dazed)`, or just the total when the record has no parts."""
    return f"{total} ({fmt_parts(parts)})" if parts else str(total)


def fmt_initiative(die: int, key: tuple) -> str:
    """An initiative roll for the log: `10 (d10 4 + 6)` (the total, then the die and the bonus)."""
    bonus = key[1]
    return f"{key[0]} (d10 {die}{f' + {bonus}' if bonus > 0 else f' - {-bonus}' if bonus < 0 else ''})"


def obj_label(o: dict) -> str:
    """A common object on one line: name, tags, requirements, damage, range modifiers, bleeds."""
    bits = [o["name"], f"[{', '.join(o.get('tags', []))}]"]
    if o.get("requires"):
        bits.append(" ".join(f"{k}{v}" for k, v in o["requires"].items()))
    if o.get("damage"):
        bits.append(o["damage"])
    if o.get("range_mod"):
        bits.append(" ".join(f"{k}{v:+d}" for k, v in o["range_mod"].items()))
    if o.get("bleeds"):
        bits.append("bleeds")
    return " ".join(bits)


def out_label(c: dict) -> str:
    """What the roster adds after the name of a fighter who is out: " (dead)", " (unconscious)", " (down)"."""
    if R.dead(c):
        return " (dead)"
    if standing(c):
        return ""
    return " (unconscious)" if R.st(c)["hp"] > 0 else " (down)"


def is_self(a: dict) -> bool:
    """The action targets its user."""
    return a.get("target", "opponent") == "self"


def groups_text(entries: list) -> str:
    """A `*_any` list: 'prone+dazed or unconscious'."""
    return " or ".join("+".join(g) for g in R.tag_groups(entries))


# requires keys that are a plain yes/no, in words
REQUIRES_FLAGS = {
    "not_holding": "empty hands",
    "not_clinched": "not in a clinch",
    "clinched": "in a clinch",
    "target_pinned_by_self": "you pin the defender",
    "target_holding": "the defender holds something",
    "target_pins_someone": "the defender holds someone down",
    "not_in_reach": "nobody in reach",
}


def risk_text(eff: dict) -> str:
    """A cell effect as the details say it: "AGI 6 or prone", "bleeding", "1d6 damage"."""
    what = ", ".join(
        [c for c, _ in R.cond_entries(eff.get("conditions", []))]
        + ([f"{eff['damage']} damage"] if eff.get("damage") else [])
    )
    chk = eff.get("check")
    return f"{chk['stat']} {chk['dc']} or {what}" if chk else what


def terrain_risks(
    a: dict,
    actor: dict,
    chars: list[dict],
    grid: dict,
    sides: dict | None,
    *,
    to: tuple[int, int] | None,
    after: bool = False,
    budget: int | None = None,
) -> list[str]:
    """What the move to `to` may do to the actor: the effects of the cells on its way and where it ends.

    What the move to `to` may do to the actor: the `enter` effects of the cells on its way ("through the chairs:
    AGI 6 or prone") and the `enter` and `stay` effects of the cell it ends on ("on broken glass: bleeding"), each
    once, in the order met; an `enter` effect that would stop them (prone, pinned, out cold) adds ", ending the turn
    there" on the move before the action, ", ending the move there" on a dash, a disengage or the move after the
    action (`after`: `actor` stands where the action is made from, `budget` the speed left). The way is the
    engine's (R.move_path(), a dash's or a disengage's own reach).
    """
    if to is None or not grid.get("hazards") or not R.on_grid(actor):
        return []
    ignore = ()
    if after:  # the move after the action: `budget` is what is left of the speed
        ignore = ()
    elif Q.move(a) == "dash":
        budget = 2 * R.speed(actor)
    elif Q.move(a) == "disengage":
        ignore = [R.fid(o) for o in R.enemies_adjacent(actor, chars, sides)]
    way = R.move_path(actor, to, chars, grid, sides, budget=budget, ignore=ignore) or []
    ending = ", ending the move there" if after or Q.move(a) else ", ending the turn there"
    out, seen = [], set()
    for i, cell in enumerate(way):
        e = R.shown_entry(grid, cell, R.traps_of(actor))
        last = i == len(way) - 1
        for _, eff in R.live_effects(
            grid, cell, known=True, state=R.traps_of(actor)
        ):  # nothing of an unseen trap, nor of a spent one
            if id(eff) not in seen and (eff["when"] == "enter" or (last and eff["when"] == "stay")):
                seen.add(id(eff))
                stops = eff["when"] == "enter" and any(
                    c in AI.STOPS for c, _ in R.cond_entries(eff.get("conditions", []))
                )
                out.append(f"{'on' if last else 'through'} {e['name']}: {risk_text(eff)}{ending if stops else ''}")
    return out


def requires_text(req: dict) -> str:
    """An action's `requires`, readable: 'TEC 5+; defender: prone; you tagged cop'."""
    bits = []
    for key, v in req.items():
        bits += _require_bits(key, v)
    return "; ".join(bits)


def _require_bits(key: str, v: object) -> list[str]:
    """requires_text(): one `requires` key in words (none for a flag that is off)."""
    who = "you" if key.startswith("self") else "defender"
    if key == "min_stat":
        return [f"{s} {n}+" for s, n in v.items()]
    if key in REQUIRES_FLAGS:
        return [REQUIRES_FLAGS[key]] if v else []
    if key in ("self_has", "target_has", "self_type", "target_type"):
        return [f"{who}: {', '.join(v)}"]
    if key in ("self_not", "target_not"):
        return [f"{who} not: {', '.join(v)}"]
    if key == "target_has_any":
        return [f"defender: {groups_text(v)}"]
    return [_require_tag_bit(key, v, who)]


def _require_tag_bit(key: str, v: object, who: str) -> str:
    """_require_bits(): a tag, scene or held-object `requires` key in words (or a key added later, as it is)."""
    if key.endswith("_tags"):
        return f"{who} tagged {', '.join(v)}"
    if key.endswith("_tags_any"):
        return f"{who} tagged {groups_text(v)}"
    if key.endswith("_tags_not"):
        return f"{who} not tagged {', '.join(v)}"
    if key == "env_tag":
        return f"scene: {v}"
    if key == "holding_tag":
        return f"holding something {v}"
    # a key added later: still shown
    return f"{key} {json.dumps(v)}"


def obj_details(o: dict) -> str:
    """A common object in full, for the add-object screen's info pane."""
    lines = [o["name"], "tags: " + (", ".join(o.get("tags", [])) or "-")]
    if o.get("requires"):
        lines.append("needs: " + ", ".join(f"{k} {v}" for k, v in o["requires"].items()))
    dmg = o.get("damage") or R.held_dice(o) + " (from requirements/tags)"
    lines.append(f"damage: {dmg}" + (f" + {o['damage_stat']} bonus" if o.get("damage_stat") else ""))
    if o.get("bleeds") or "sharp" in o.get("tags", []):
        lines.append("wounds cause bleeding")
    if o.get("range_mod"):
        lines.append("to hit by distance: " + ", ".join(f"{k} {v:+d}" for k, v in o["range_mod"].items()))
    return "\n".join(lines)
