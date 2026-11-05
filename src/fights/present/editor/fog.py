"""The fog fields of the map form and the scenario form (map-effects): the density choice, the colour, the mode.

Plain helpers both forms use: the density's choices (0 to 1 in steps of 0.05; 0 is no fog), the record a density and
a colour make, and the scenario's three modes ("as the map" leaves the key out, "fog", "no fog" writes `false`).
"""

from __future__ import annotations

import re

from fights.present import kit as K

DENSITY_STEP = 0.05
STEPS = 20  # 1 / DENSITY_STEP: the density's choices go 0, 0.05, ... 1
NONE = "0"  # the density choice that means no fog
DEFAULT_DENSITY = 0.5  # what the scenario's "fog" mode starts with when no density is set
COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
AS_MAP, OWN, CLEAR = "map", "fog", "none"  # the scenario's fog modes (the choice's values)
MODES = (("as the map", AS_MAP), ("fog", OWN), ("no fog", CLEAR))

DENSITY_TIP = (
    "fog drawn over the map (display only: it hides nobody and changes no rule), drifting slowly while the map shows: "
    "its density, 0 (no fog) to 1"
)
COLOUR_TIP = "the fog's colour as #rrggbb; empty: the default, a cold grey (#b8c2ca)"
MODE_TIP = "the scenario's fog: as its map has it, its own (the density and colour beside), or none at all"


def density_text(d: float) -> str:
    """A density as its choice shows it ("0", "0.05", ... "1")."""
    return f"{round(d, 2):g}"


def density_options() -> list[tuple[str, str]]:
    """The density choice's (label, value): 0 (no fog) to 1 in steps of DENSITY_STEP."""
    out = []
    for i in range(STEPS + 1):
        v = density_text(i * DENSITY_STEP)
        out.append(("0 (no fog)" if v == NONE else v, v))
    return out


def density_of(fog: object) -> str:
    """The density choice's value for a `fog` record (NONE without one)."""
    if isinstance(fog, dict) and isinstance(fog.get("density"), (int, float)):
        return density_text(fog["density"])
    return NONE


def colour_of(fog: object) -> str:
    """The colour field's text for a `fog` record (empty: the default)."""
    return str(fog.get("color") or "") if isinstance(fog, dict) else ""


def fog_record(density: object, colour: object) -> dict | None:
    """The `fog` a density and a colour make (None: no key): a density of 0 is none, an empty or bad colour left out."""
    try:
        d = float(str(density))
    except ValueError:
        return None
    if d <= 0:
        return None
    out: dict = {"density": round(min(d, 1.0), 2)}
    text = str(colour or "").strip()
    if COLOUR.fullmatch(text):
        out["color"] = text
    return out


def mode_of(data: dict) -> str:
    """A scenario's fog mode: AS_MAP (no key), CLEAR (`false`) or OWN."""
    if "fog" not in data or data["fog"] is None:
        return AS_MAP
    return CLEAR if data["fog"] is False else OWN


def blank_or(value: object) -> str:
    """A choice's value as text (the blank as an empty string)."""
    return "" if value in (None, K.BLANK) else str(value)
