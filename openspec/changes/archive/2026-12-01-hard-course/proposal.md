## Why

Rooftop Run is a gentle course: gaps, loose tiles, a fire escape round every wide gap. The user wants a hard one, with
traps that throw a runner off the course, spiked pits, and a run of one-cell pillars to hop across. A runner who can't
make a jump needs a way out other than standing at the edge. Two rules are missing for that. No cell effect moves
anyone, so a trap can hurt or trip but never push. And a jump can't be aimed at open air, so dropping off the course on
purpose is impossible: a runner can only fall by failing a jump.

## What Changes

- **Traps that push.** A cell effect accepts `push`: `{"cells": N, "dir": "n" | "ne" | "e" | "se" | "s" | "sw" | "w" |
  "nw"}`. When the effect applies (its check failed, or no check), the fighter is pushed N cells that way as a shove
  pushes, stopping at walls and fighters. A push into open air falls; the cells pushed onto apply their `shoved`
  effects. A push on entering a cell ends the fighter's movement, as a trip does: the rest of the move is lost, and a
  push on the move before the action cancels the action. `push` is allowed on `enter` and `stay` effects, not on
  `shoved` ones, so traps can't chain. An effect may now push and do nothing else.
- **Jumping down.** A jump may be aimed at open air on the actor's level: a drop. The length, speed and line rules are
  the same, no distance or precision check is drawn, and the actor falls from the aimed cell (the fall's damage per
  level and its prone check). A runner who can't clear a section can drop into the pit under it and walk to the way
  back up, at the price of damage and the turns lost.
- **The AI.** A fall is priced with what it lands on (the landing cell's `shoved` effects, today left out of the AI's
  model though the rules apply them). Push traps are priced by where they push (falls included). The goal's path field
  gets drop links (from a standable cell over adjacent open air to where the fall lands, at a cost of the fall's
  price), so a runner who can't jump a section drops into its pit when that is the shorter way. The AI lists a drop
  only when the drop's landing is nearer the goal than any jump or walk it has.
- **The fight screen.** Aiming a jump also shades the open-air cells a drop can reach. Under the cursor, the details
  say it is a drop and give the fall's damage dice and prone chance instead of the two jump chances.
- **The map editor.** The effects dialog edits an effect's `push` (cells and direction).
- **Content.** A modern-city map, The Gauntlet: a course on level 1 in three sections plus a finish stretch, with the
  pits below on level 0.
  - **Push plates:** a narrow walkway between drops, with spring plates that push sideways into the air. Some are
    hidden.
  - **Spiked pits:** a floor with holes over spikes, to jump across.
  - **Pillars:** one-cell pillars separated by gaps of one and two cells.
  - **Finish stretch:** a mixed run with a push plate placed where a jump lands, then the finish.

  Under each section is a walled pit room of its own. Falling into a room drops you into that section's pit, and its
  only way out is a stair up to the end of that section, so a runner who falls loses that section's progress but not
  the course. Nobody can walk from one pit room to the next. A scenario on it, The Gauntlet, has a `finish` for
  `players` and one to four runner slots.
- Housekeeping: the `obstacle-courses` change is archived in this branch's first commit (its specs were needed as the
  base of this change's deltas).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `grid-movement`: cell effects that push.
- `jumping`: the aim may be open air (a drop); a drop draws no jump checks and falls.
- `fight-ai`: falls priced with their landing cell; push traps priced; drop links in the goal field and drop moves.
- `fight-screen`: aiming a drop.
- `editor`: `push` in the effects dialog.
- `obstacle-courses`: The Gauntlet shipped.

## Impact

- `src/fights/engine/schema.py` (`CellEffect.push`, `_does_something`, refuse `push` on `shoved`), `vocab.py` (the
  eight directions), `resolve.py` (`apply_effect()` pushing through `push()` with a source cell opposite the direction,
  the fall after it, the interruption on entry; `_jump_aim_problem()` and `jump()` for a drop), `events.py` /
  `narration.py` (a pushed-by-a-trap record, a drop told).
- `src/fights/engine/expect.py` (`fall_events()` with the landing cell's `shoved` effects; push effects in
  `cells_events()`), `ai.py` (drop links, drop moves, `jump_parts()` for a drop).
- `src/fights/present/fight/board.py` and the details (aiming a drop), `src/fights/present/editor/` (the effects
  dialog).
- `data/settings/modern-city/maps/` (The Gauntlet), `data/settings/modern-city/scenarios/` (The Gauntlet), tiles if a
  spring plate or spikes tile is missing (in `data/settings/base/tiles/`).
- `docs/manual/` (maps: push effects; actions: jumping down; scenarios: The Gauntlet; the fight screen), generated
  references, `docs/dev/` (engine, ai).
- The frozen AI snapshots may move (falls now priced with their landing): refreeze.
