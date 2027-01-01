"""A fighter's soil (fighter-soil): the HP of damage taken per look, in the status, written by the rules, read by none.

`soil` is an optional status key, `{look: amount}` (vocab.SOIL_LOOKS: blood, burnt, acid, poison), each look capped at
the fighter's max HP; absent reads clean. hurt() and the damage-over-time ticks add what was actually taken
(`soil()`); every HP back takes a point off a look picked at random, weighted by the looks' amounts (`clean()`), from a
generator seeded by the fighter, the soil and the amount, never the fight's dice. The browser draws it (bloodied.ts).
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

from fights.engine.vocab import SOIL_LOOKS

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

SOIL = "soil"  # the status key
STEP = 0.05  # the shares the browser gets are rounded to this, so a point of HP seldom repaints


def soil_of(status: Mapping) -> dict[str, int]:
    """The looks of `status`'s soil above 0 (a copy; {} when clean)."""
    raw = status.get(SOIL) or {}
    return {k: v for k, v in raw.items() if isinstance(v, int) and v > 0}


def shares(looks: Mapping[str, float], top: object) -> dict[str, float]:
    """`looks` (HP by look) over the max HP `top`, rounded to STEP, those above 0 by name ({}: there is no max HP)."""
    if not isinstance(top, int | float) or top <= 0:
        return {}
    out = {k: round(round(v / top / STEP) * STEP, 2) for k, v in sorted(looks.items())}
    return {k: v for k, v in out.items() if v > 0}


def soil(status: dict, parts: Iterable[tuple[str, int]]) -> None:
    """Add `parts`, (damage type, HP taken) pairs, to `status`'s soil by look, each look capped at the max HP.

    A type with no look (none so far) adds nothing.
    """
    looks = soil_of(status)
    top = status.get("max_hp")
    for kind, n in parts:
        look = SOIL_LOOKS.get(kind)
        if look is None or n <= 0:
            continue
        more = looks.get(look, 0) + n
        looks[look] = min(top, more) if isinstance(top, int) and top > 0 else more
    if looks:
        status[SOIL] = looks


def clean(status: dict, amount: int, who: str = "") -> None:
    """`amount` HP back cleans `status`: a point off a look per HP, picked with weights the looks' amounts.

    The picks come from a `random.Random` seeded by `who` (the fighter's id), the soil before and the amount, so a
    replay cleans the same looks and the fight's dice are never touched. The key goes once nothing is left.
    """
    looks = soil_of(status)
    if amount <= 0 or not looks:
        return
    pick = random.Random(f"{who}|{sorted(looks.items())}|{amount}")
    for _ in range(min(amount, sum(looks.values()))):
        names = sorted(looks)
        look = pick.choices(names, weights=[looks[k] for k in names])[0]
        looks[look] -= 1
        if not looks[look]:
            del looks[look]
    if looks:
        status[SOIL] = looks
    else:
        status.pop(SOIL, None)
