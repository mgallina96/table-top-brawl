"""Arranging a fighter's state by hand (edit-fighter): what the fight screen's `E` sets, kept to what a fight allows.

`read(c)` is how a fighter stands as an `Edit`; `arrange(scene, fid, edit)` makes them stand as another one says. Only
what differs is changed, so an untouched field keeps its details (a condition's timer, a held object's own count), and
the states the rules tie together follow by themselves: at 0 HP or less they are down, below -(max/2) dead and off the
grid, a knockdown is a wound. Nothing is rolled and no immunity is asked: it is a set-up, not a blow.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fights.engine import resolve as R
from fights.engine.events import Events
from fights.engine.vocab import CANCELS, CONDITIONS, STACKING

if TYPE_CHECKING:
    from fights.engine.state import Scene

DERIVED = frozenset({"down", "wounded", "pinned", "compelled"})  # set by the HP, the knockdowns, a grip, an action
SETTABLE = tuple(c for c in CONDITIONS if c not in DERIVED)  # the conditions an edit gives and takes
CLINCH, PINNED, PINS = "clinch", "pinned", "pins"  # an edit's grip: in a clinch with, pinned by, pinning


@dataclass(frozen=True, slots=True)
class Edit:
    """How a fighter stands: the numbers, the conditions of SETTABLE, what they hold (a name), the cell, the grip.

    `cell` is an engine cell (None: off the map, the dead); `grip` is (CLINCH, PINNED or PINS, the other's id), None
    for nobody. A fighter in several grips reads as the one that says most: pinned, pinning, then a clinch.
    """

    hp: int
    stamina: int
    knockdowns: int
    conditions: frozenset[str] = frozenset()
    holding: str | None = None
    cell: tuple[int, int] | None = None
    grip: tuple[str, str] | None = None


def brink(max_hp: int) -> int:
    """The lowest HP a fighter of `max_hp` lives at: any damage kills them."""
    return -(max_hp // 2)


def read(c: R.Fighter) -> Edit:
    """How `c` stands now."""
    s = R.st(c)
    grip = None
    if (by := R.pinned_by(c)) is not None:
        grip = (PINNED, by)
    elif held := [g["held"] for g in c.scene.grapples if g["kind"] == "pin" and g["holder"] == R.fid(c)]:
        grip = (PINS, held[0])
    elif partners := R.clinch_partners(c):
        grip = (CLINCH, partners[0])
    return Edit(
        hp=s["hp"],
        stamina=s["stamina"],
        knockdowns=s.get("knockdowns", 0),
        conditions=frozenset(x for x in s["conditions"] if x in SETTABLE),
        holding=(s.get("holding") or {}).get("name"),
        cell=R.position(c),
        grip=grip,
    )


def arrange(scene: Scene, fid: str, edit: Edit) -> None:
    """Make fighter `fid` of `scene` stand as `edit` says (ValueError, with the reason, when they can't)."""
    c = scene.by_id[fid]
    s, now = R.st(c), read(c)
    _set_hp(scene, c, edit.hp)
    s["stamina"] = max(0, min(s["max_stamina"], edit.stamina))
    if edit.knockdowns != now.knockdowns:
        s["knockdowns"] = max(0, edit.knockdowns)
    if s["hp"] <= 0 and not R.dead(c):  # down: at least the knockdown that put them there
        s["knockdowns"] = max(1, s.get("knockdowns", 0))
    if s.get("knockdowns"):
        s["conditions"]["wounded"] = None
    else:
        s["conditions"].pop("wounded", None)
    if not R.dead(c):
        _set_conditions(c, edit.conditions, now.conditions)
        if edit.holding != now.holding:
            _set_holding(scene, c, edit.holding)
        if edit.cell is not None and edit.cell != now.cell:
            R.place_scene(c, edit.cell, scene.fighters, scene.grid)
        if edit.grip != now.grip:
            _set_grip(scene, c, edit.grip)
    R.cleanup_scene(scene.fighters)


def _set_hp(scene: Scene, c: R.Fighter, hp: int) -> None:
    """`c`'s HP (within the maximum either side of 0), with what crossing 0 or the line of death brings."""
    s = R.st(c)
    was_dead, was_down = R.dead(c), s["hp"] <= 0
    s["hp"] = max(-s["max_hp"], min(s["max_hp"], hp))
    if s["hp"] > 0:
        s["conditions"].pop("down", None)
    if was_dead and not R.dead(c):
        _stand_again(scene, c)
    R.settle(c, Events(), was_down=was_down, was_dead=was_dead)


def _stand_again(scene: Scene, c: R.Fighter) -> None:
    """The dead brought back: on the cell they died on, else the free one nearest to it."""
    s = R.st(c)
    at = tuple(s.get("died_at") or ())
    R.forget_body(s)
    grid = scene.grid or R.default_grid()
    free = [x for x in grid["cells"] if R.place_problem(c, x, scene.fighters, grid) is None]
    if not free:
        msg = f"no room on the map for {c['name']}"
        raise ValueError(msg)
    s["position"] = list(min(free, key=lambda x: R.cell_dist(x, at)) if at else free[0])


def _set_conditions(c: R.Fighter, wanted: frozenset[str], had: frozenset[str]) -> None:
    """The conditions of `wanted` that `c` didn't have given for their usual time, those left out taken away."""
    conds = R.st(c)["conditions"]
    for cond in had - wanted:
        conds.pop(cond, None)
    for cond in SETTABLE:
        if cond not in wanted - had:
            continue
        if cond == "unconscious":
            if R.st(c)["hp"] <= 0:  # down says more
                continue
            R.drop_held(c)
            R.end_hold(c)
        if (other := CANCELS.get(cond)) is not None:
            conds.pop(other, None)
        turns = CONDITIONS[cond][2]
        conds[cond] = [turns] if cond in STACKING else turns


def _set_holding(scene: Scene, c: R.Fighter, name: str | None) -> None:
    """`c` holds a fresh common object `name` (None: nothing); what they held is gone."""
    if name is None:
        R.st(c)["holding"] = None
        return
    if not R.can_act(c):
        msg = f"{c['name']} can't hold anything: they can't act"
        raise ValueError(msg)
    tpl = next((o for o in scene.library.objects if o["name"] == name), None)
    if tpl is None:
        msg = f"no common object {name!r}"
        raise ValueError(msg)
    R.st(c)["holding"] = copy.deepcopy(tpl)


def _set_grip(scene: Scene, c: R.Fighter, grip: tuple[str, str] | None) -> None:
    """`c` in this grip alone: every other one they were in ends."""
    R.end_all_grapples(c)
    if grip is None:
        return
    kind, other = grip[0], scene.by_id[grip[1]]
    if why := R.clinch_problem(c, other, scene.grid):
        raise ValueError(why)
    holder, held = (other, c) if kind == PINNED else (c, other)
    if kind != CLINCH and not R.can_act(holder):
        msg = f"{holder['name']} can't pin anyone: they can't act"
        raise ValueError(msg)
    if kind == CLINCH:
        R.make_clinch(holder, held, while_out=R.unable(holder, held))
    else:
        R.add_pin(holder, held)
