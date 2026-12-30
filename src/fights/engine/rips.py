"""What tore a fighter's clothes (torn-clothes): the hits, in order, in the status; the rules write it, none reads it.

`rips` is an optional status key, a list of `{kind, hp, seed, part, side, at}`: the damage type, the HP it took, a seed,
the part of the body (PARTS), `front` or `back`, and the cell they stood on (missing: they stood on none, or it was
another map). Absent reads as whole clothes. The browser works the holes out from them (tears.ts), so a save holds no
pixels. The seeds are made of the fighter, how many rips they have and the damage, never of the fight's dice; a small
tick grows the last rip of its type, so the list stays short.
"""

from __future__ import annotations

import hashlib
import zlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

RIPS = "rips"  # the status key
KINDS = ("slashing", "piercing", "blunt", "fire", "acid")  # the damage types that tear
MOST = 40  # past so many, a hit grows the last rip of its type too
HIT = "hit"  # the cause of a Damaged that makes a rip of its own
FRONT, BACK = "front", "back"
LEFT, RIGHT = "left", "right"

HEAD, TORSO = "head", "torso"
LIMB = {  # a limb's parts from the body out: each its name and the share of the limb's hits on it
    "arm": (("upper_arm", 0.51), ("lower_arm", 0.36), ("hand", 0.13)),
    "leg": (("upper_leg", 0.51), ("lower_leg", 0.39), ("foot", 0.1)),
}
PARTS = (HEAD, TORSO, *(f"{side}_{name}" for side in (LEFT, RIGHT) for limb in LIMB.values() for name, _ in limb))
HEAD_SHARE = 0.15  # of the hits with no aim
TRUNK_SHARE, ARM_SHARE = 0.46, 0.2  # of the others: the torso's and the two arms'; the legs take the rest
FRONT_SHARE = 0.65  # on the front
HALF = 0.5  # of a limb's, on the left one

AIMS = {  # vocab.SPOTS: the part each names; a limb's with no side (the seed picks it)
    "the face": HEAD,
    "the jaw": HEAD,
    "the nose": HEAD,
    "the mouth": HEAD,
    "the eye": HEAD,
    "the temple": HEAD,
    "the ear": HEAD,
    "the back of the head": HEAD,
    "the throat": HEAD,
    "the shoulder": "upper_arm",
    "the arm": "upper_arm",
    "the hand": "hand",
    "the chest": TORSO,
    "the ribs": TORSO,
    "the belly": TORSO,
    "the side": TORSO,
    "the back": TORSO,
    "the hip": TORSO,
    "the groin": TORSO,
    "the thigh": "upper_leg",
    "the knee": "lower_leg",
    "the shin": "lower_leg",
    "the foot": "foot",
}
BEHIND = frozenset({"the back", "the back of the head"})  # the aims on the back


def rips_of(status: Mapping) -> list[dict]:
    """The rips of `status`, the oldest first ([]: whole clothes)."""
    return list(status.get(RIPS) or ())


def seed_of(who: str, count: int, kind: str, hp: int) -> int:
    """The seed of a rip: of the fighter's id, how many rips they had and the damage."""
    return zlib.crc32(f"{who}|{count}|{kind}|{hp}".encode())


def place_of(seed: int, spot: str | None = None) -> tuple[str, str]:
    """(part, side) of the rip of `seed`, aimed at `spot` (one of vocab.SPOTS; None or other words: by chance)."""
    on_the_front, on_the_head, limb, along, which = _chances(seed)
    part = AIMS.get(spot) if spot else None
    if part is not None:
        side = BACK if spot in BEHIND else FRONT
    else:
        side = FRONT if on_the_front < FRONT_SHARE else BACK
        part = HEAD if on_the_head < HEAD_SHARE else _under_the_head(limb, along)
    return (part if part in PARTS else f"{LEFT if which < HALF else RIGHT}_{part}"), side


def _chances(seed: int) -> tuple[float, ...]:
    """Five numbers from 0 to 1 made of `seed` alone: no random generator, which the AI's playouts must not use."""
    digest = hashlib.blake2b(str(seed).encode(), digest_size=20).digest()
    return tuple(int.from_bytes(digest[i : i + 4]) / 2**32 for i in range(0, 20, 4))


def _under_the_head(limb: float, along: float) -> str:
    """The part a hit with no aim is on when it isn't the head, by two numbers from 0 to 1; a limb's with no side."""
    if limb < TRUNK_SHARE:
        return TORSO
    for name, share in LIMB["arm" if limb < TRUNK_SHARE + ARM_SHARE else "leg"]:
        if along < share:
            return name
        along -= share
    return name


def rip(
    status: dict,
    parts: Iterable[tuple[str, int]],
    who: str,
    *,
    cause: str = HIT,
    spot: str | None = None,
    at: Sequence[int] | None = None,
) -> None:
    """Write `parts`, (damage type, HP taken) pairs, into `status`'s rips.

    `who`: the fighter's id; `cause`: the Damaged's; `spot`: the action's aim; `at`: the cell they stood on (None: their
    `position`). What isn't a hit, and anything past MOST rips, adds its HP to the last rip of its type if there is one.
    """
    rips = status.get(RIPS) or []
    cell = at if at is not None else status.get("position")
    for kind, hp in parts:
        if kind not in KINDS or hp <= 0:
            continue
        last = next((r for r in reversed(rips) if r["kind"] == kind), None)
        if last is not None and (cause != HIT or len(rips) >= MOST):
            last["hp"] += hp
            continue
        seed = seed_of(who, len(rips), kind, hp)
        part, side = place_of(seed, spot)
        new = {"kind": kind, "hp": hp, "seed": seed, "part": part, "side": side}
        if cell is not None:
            new["at"] = [int(v) for v in cell]
        rips = [*rips, new]
    if rips:
        status[RIPS] = rips


def lift(status: dict) -> None:
    """The rips of `status` with no cell: they were made on another map."""
    if status.get(RIPS):
        status[RIPS] = [{k: v for k, v in r.items() if k != "at"} for r in status[RIPS]]


def mend(status: dict) -> None:
    """Whole clothes: a night has passed, and they have changed."""
    status.pop(RIPS, None)
