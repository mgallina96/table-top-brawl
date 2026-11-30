## Why

An area aimed at a distant cell (a mortar barrage, the colossus's missile storm, a thrown molotov) always lands
exactly where it was aimed, however far: a shell across the battlefield is as sure as a bottle across a bar. Jumps
already have a precision check, with a fixed one-cell error. Making where an aimed area lands depend on distance,
and on how precise the action and the weapon are, makes long-range bombardment a gamble and gives a sniper rifle
something a mortar doesn't have.

## What Changes

- An area aimed at a cell (a `burst`, the shapes with an `aim_range`) draws a precision check before its contest:
  d10 + the action's attack stat + the action's `precision` + the held weapon's `precision`, against a DC that grows
  with the distance from the actor to the aimed cell. On a miss the area lands on a cell picked within a spread
  radius of the aim that also grows with the distance. Cones, lines and arounds don't roll.
- One distance rule for jumps and areas: the DC is 2 + 2 per cell up to 4 cells, then +1 per further 6 cells; the
  spread is 1 cell up to 15 cells away, then +1 per further 8 cells. A jump (at most 4 cells) keeps its DC and its
  one-cell error exactly as today.
- A new optional `precision` (an integer, default 0) on actions and on objects; the action form and the object form
  edit it.
- Every shell of a `spread` area rolls its own precision.
- The outcome records the aimed cell, where the area landed, and the check; the narrator says when a shot lands off
  the mark; the map draws the area where it landed.
- The AI values an aimed area by the precision chance: as aimed when the check is met, else the average over a
  sample of the cells it may land on.
- The fight screen's area aiming shows the precision chance and the spread radius.

## Capabilities

### New Capabilities

- `area-precision`: the precision check of an aimed area, the distance rule shared with jumps, the `precision`
  modifier of actions and objects, the landing on a miss, the record and the words.

### Modified Capabilities

- `fight-ai`: an aimed area is valued over where it may land.
- `fight-screen`: aiming an area shows the precision chance and the spread.
- `editor`: the action and object forms edit `precision`.

## Impact

- `src/fights/engine/resolve.py` (the area's resolution, `_resolve_area()` / `_area_strike()`, the jump's DCs moved
  onto the shared rule), `schema.py` (`precision` on Action and GameObject), `dice.py` (`area_precision`,
  `area_scatter`), `events.py` (the area event's aim, landing and check), `narration.py`.
- `src/fights/engine/ai.py` and `expect.py` (an aimed area's expectation over its landings).
- The fight screen's area aiming (TUI and web presenters), the map's area drawing (it reads where the area landed).
- `src/fights/present/editor/` action and object forms; `docs/manual/` (actions, objects, rules, fight screen; the
  generated field, step and event references); `.claude/skills/brawl-character/` references if the schema text is
  mirrored there.
- The frozen AI snapshots move (areas are valued differently): refrozen.
