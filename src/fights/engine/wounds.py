"""What a fighter's face shows of the damage they took (fighter-faces): HP by look, worked out from the status alone.

`soil` (soil.py) says how much blood a fighter has on them, and healing takes it off; `rips` (rips.py) says with what
they were hit, and healing leaves it. So the blood is given to the newest hits first, and what it doesn't reach has
healed. Nothing is written and no rule reads it: the browser draws it (faces.ts).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.engine.rips import rips_of
from fights.engine.soil import soil_of

if TYPE_CHECKING:
    from collections.abc import Mapping

BLOOD = "blood"  # the soil's look that the hits divide
BLUNT = "blunt"  # blood with no hit known: an older save's
KINDS = (BLUNT, "slashing", "piercing")  # the damage types whose hits bleed


def wounds_of(status: Mapping) -> dict[str, float]:
    """The HP behind each look of `status`'s wounds, those above 0: KINDS for the blood, and the soil's other looks.

    Blood that no hit explains (bleeding) is shared among the kinds in proportion. At the soil's cap, the max HP, a last
    great blow would hide every older hit, so there all of them count, each look up to the max HP.
    """
    out: dict[str, float] = dict(soil_of(status))
    blood = out.pop(BLOOD, 0)
    if not blood:
        return out
    top = status.get("max_hp")
    full = isinstance(top, int) and 0 < top <= blood
    given = dict.fromkeys(KINDS, 0.0)
    left = blood
    for hit in reversed(rips_of(status)):
        if hit["kind"] in given:
            hp = hit["hp"] if full else min(left, hit["hp"])
            given[hit["kind"]] += hp
            left = max(0, left - hp)
    known = sum(given.values())
    if not known:
        return {BLUNT: blood, **out}
    shared = {k: v * (1 + left / known) for k, v in given.items() if v}
    return {k: min(v, top) if full else v for k, v in shared.items()} | out
