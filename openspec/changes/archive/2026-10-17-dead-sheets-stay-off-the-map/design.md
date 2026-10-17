## Context

`R.position(c)` is None for anyone not placed, dead or fled. The callers that list "unplaced" fighters use it alone:
`FightApp.start()` (`unplaced = [n for n in self.order if R.position(...) is None]`, then `PlacementScreen` and
`after_placement()` → `place_fighter()`), `cmd_act()` and `cmd_options()` (`{"error": "not placed"}`). `place()` checks
`place_problem()`: off the map, blocking, taken; nothing about the fighter. `R.dead(c)` (HP below −max/2) is the
engine's test for the dead.

## Goals / Non-Goals

**Goals:** a dead sheet in a scene never gets a cell and never blocks a CLI action; the body stays where `died_at`
says.

**Non-Goals:** fled fighters (they leave the fight and are removed from it; a fled sheet rejoins through the roster
and is placed then, as today). Healing the dead (not possible). Bodies as obstacles.

## Decisions

### One helper: `needs_cell(c) = position(c) is None and not dead(c)`

In `resolve.py`, next to `position()`. Every "who still has to be placed" list uses it: the fight screen's start and
`after_placement()`, `cmd_act()` and `cmd_options()`. One rule, one place; a later status (say, a fighter carried off)
changes it once.

### `place_problem()` refuses the dead

First check: `if dead(c): return f"{c['name']} is dead"`. This covers `place()`, the CLI `place` (exit 1 with
`{"error": "can't place", "reason": "Dario is dead"}`), `--place NAME=X,Y` in `fight.py` (exits with the reason, as
for a wall) and the placement screen (which only lists `needs_cell()` fighters, so it never offers them).
`set_range(a, b, ...)` raises `ValueError("<name> is dead")` before placing or moving anyone when either is dead,
so the CLI's `range` refuses too (exit 1, nothing written).

### `drop_misfits()` and the picker

`drop_misfits()` only looks at fighters with a `position`, so the dead are already untouched; their `died_at` is
checked by the drawing (`show-the-dead`: off the map or on a blocking cell = not drawn). The map picker clears
`died_at` as today. Nothing to change; a test pins it.

### The log line

"On <map>: ..." lists only the fighters placed at the start, so the dead are no longer in it ("Dario at 3,4 (auto)"
for a corpse was the visible symptom).

## Risks / Trade-offs

- [A sheet that is dead by HP but was never buried has neither `position` nor `died_at` only if it was never placed;
  one that still has a `position` (hand-edited) keeps it] → `cleanup()` buries it on the first turn as today.

## Open Questions

None.
