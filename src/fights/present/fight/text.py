"""The fight screen's words (fight.py): rolls, labels, risks and requirements as the log and the panels write them.

Shared by the fight screen's areas: the log (fight/log.py), the map pane (fight/map.py), the roster
(fight/roster.py), the turn panel and its details (fight/actions.py) and the app itself.
"""

from __future__ import annotations

import json

from fights.engine import ai as AI
from fights.engine import resolve as R
from fights.engine import steps as ST
from fights.engine.steps import query as Q
from fights.engine.steps.requires import FLAGS as REQUIRES_FLAGS
from fights.engine.steps.requires import groups_text
from fights.engine.vocab import STATS
from fights.present.map.describe import out_label, risk_text  # re-exported: the fight screen's names
from fights.present.map.draw import standing

ANYWHERE = "anywhere"  # the choice of where a blow hits that leaves it to the narrator
NO_SPOT = "{} doesn't take where it hits (the action's hit_spot)"
SELF = "__self__"

SUMMARY_STYLE = "bold #ff9e3d"  # the narrator's line: a color no other log line uses
TELL_STYLE = "italic #ffc27a"  # a narrated line (llm-narration) in the replay viewer's log: lighter, in italics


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
    bits = [R.held_label(o) if R.stackable(o) else o["name"], f"[{', '.join(o.get('tags', []))}]"]
    if o.get("requires"):
        bits.append(" ".join(f"{k}{v}" for k, v in o["requires"].items()))
    if o.get("damage"):
        bits.append(o["damage"] + Q.damage_kinds(o.get("damage_type"), o.get("damage_also")))
    if o.get("range_mod"):
        bits.append(" ".join(f"{k}{v:+d}" for k, v in o["range_mod"].items()))
    if o.get("bleeds"):
        bits.append("bleeds")
    bits += Q.inflict_words(o)
    return " ".join(bits)


def is_self(a: dict) -> bool:
    """The action targets its user."""
    return a.get("target", "opponent") == "self"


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
    if to is None or not R.hazardous(actor, grid) or not R.on_grid(actor):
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
        if (spill := R.spill_at(actor, cell)) is not None:  # a spill acts on whoever enters it (spills)
            out.append(f"{'on' if last else 'through'} the {spill['kind']}: {risk_text(spill['effect'])}")
        for _, eff in (
            R.live_effects(grid, cell, known=True, state=R.traps_of(actor)) if grid.get("hazards") else ()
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
    return "; ".join(ST.needs(req))


def trait_lines(c: dict) -> list[str]:
    """A fighter's traits (traits) as the details list them: "leader falls: The pack loses heart ..." each."""
    return [f"{t['name']}: {t['description']}" for t in c.get("traits") or ()]


def obj_details(o: dict) -> str:
    """A common object in full, for the add-object screen's info pane."""
    lines = [o["name"], "tags: " + (", ".join(o.get("tags", [])) or "-")]
    if o.get("requires"):
        lines.append("needs: " + ", ".join(f"{k} {v}" for k, v in o["requires"].items()))
    kinds = Q.damage_kinds(o.get("damage_type"), o.get("damage_also"))
    dmg = o.get("damage", "") + kinds if o.get("damage") else R.held_dice(o) + kinds + " (from requirements/tags)"
    lines.append(f"damage: {dmg}" + (f" + {o['damage_stat']} bonus" if o.get("damage_stat") else ""))
    if o.get("bleeds") or "sharp" in o.get("tags", []):
        lines.append("wounds cause bleeding")
    lines += [f"a hit {words}" for words in Q.inflict_words(o)]
    if o.get("range_mod"):
        lines.append("to hit by distance: " + ", ".join(f"{k} {v:+d}" for k, v in o["range_mod"].items()))
    return "\n".join(lines)
