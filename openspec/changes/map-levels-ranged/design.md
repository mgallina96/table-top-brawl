## Context

From a survey of main after map-levels-core (resolve.py line numbers approximate):
- Sight: `sees()` (~1794: neighbours true, else `_line_clear` either way, cached in `_SIGHT` per map, ≤200k pairs).
  Separator rows are in `grid["opaque"]`, so every cross-level line is blocked today (`test_levels.py`
  `test_right_above` asserts it). `flight_line` (~1653) and `line_cells` (~1628) walk the stacked rows.
  `sight_problem` (~3770) is checked by `_range_problem` (~3695) for every opponent action at `apart`.
- Range: `THROW_RANGE = 6`; only throws have a maximum (`_range_problem` ~3683), `range_mod` (~3226) applies an
  object's `far` at `dist >= THROW_RANGE`. `dist()` / `cell_dist` are stacked Chebyshev and must stay so (they keep
  levels apart for melee and range bands).
- Rolls: `_attack_side` (~5014: range, charge, flank, escape), `_defense_side` (~5049: cornered, cover via `shot_cover`,
  dark via `shot_dark`, stances); `cover_at` (~1678) takes cover cells on the flight line next to the defender.
- Leaks once sight crosses levels: `lit_cells` scans a stacked square around each light; `inst_seen` /
  `features_within` (narration `place_of`) would see features on other levels; mapview's light and sight overlays.
- AI: `threat_cells` (ai.py ~1562) scans a stacked ±THROW_RANGE square; `exposure` (~1643) computes stacked Chebyshev
  inline; `_near_cells` (~2296) proposes cells by stacked distance; the horizon (`_split_by_horizon`, `play_view`) uses
  stacked distance; `_engage` (~768) and `place_score` (~1704) hold the roll-bonus mirrors; `fall_cost` (~1784) mirrors
  `fall_drop`.
- Falls: `fall_drop` (~2924) steps down while `blocking` (so through tables and walls on intermediate levels);
  `landing_cell` (~2942) ranks by stacked Chebyshev, ignoring walls (can land in the next room); `path_steps` returns
  `{}` for a blocking goal.

Decisions taken with the user: +1 attacking from above, −1 attacking upward; distance = horizontal + 1 per level;
the fall fixes are folded into this change.

## Goals / Non-Goals

**Goals:** cross-level sight, range, high ground, cover; lights and the map in words kept per level; the AI aware;
the fall landing fixes and lint.

**Non-Goals:** melee across levels (no reaching up or down); jumping down on purpose; drawing (map-levels-screen
consumes the new sight for its overlay).

## Decisions

### `sees()` branches only across levels

In `sees()`, after the neighbour test, when the map has levels and the two cells' levels differ, call
`_sees_across(a, b, grid)`; same-level pairs take today's path untouched (one `.get` added). Results share `_SIGHT`
(internal cells are unique). `_sees_across` unfolds both cells to (x, y, z), walks the 2-D Bresenham cells from a to b
(the same walk as `line_cells` on local coordinates), and gives each step a height interpolated from za + 0.5 to
zb + 0.5; when the height crosses an integer k (a floor), the cell at that step on level k must be open air; every cell
strictly between the ends must not be opaque on the level the height is in at that step. Tried both ways (a→b, b→a)
like the 2-D check. A cell directly above or below (same x, y) is seen when every floor between them is open air there.

`flight_line(a, b, grid)` across levels returns the internal cells of that 3-D walk (each step on its level), so
`ev["line"]`, `cover_at` and the screen's line drawing work; `line_cells` gets the same cross-level branch.

### Distance for range: `shot_dist()`

`shot_dist(a, b, grid)`: horizontal Chebyshev on (x, local y) plus |dz|; equals `cell_dist` on one level. Used by the
throw range check, `range_mod`'s `far`, the AI's threat and exposure, the horizon, and `positions_prose`'s horizon.
`cell_dist` / range bands are unchanged.

### High ground and cover

`_attack_side`: after the range part, when the action is one `_shot()` covers and the levels differ,
`("from above", +1)` or `("from below", -1)` (`HIGH_GROUND = 1`), `ev["high_ground"] = "above" | "below"`.
`cover_at` across levels: only line cells on the defender's level count, next to the defender and not next to the
attacker's (x, y) projected on that level. `_engage` and `balance.roll_bonuses` mirror the high-ground part.

### Keeping lights and words per level

`lit_cells` restricts each light to cells of its own level. `inst_seen` / `features_within` (and so `place_of`)
consider only the fighter's level. mapview's own light loop gets the same filter (its sight overlay is
map-levels-screen's).

### The AI

`threat_cells` scans, for a shooter, each level's window of cells within `shot_dist ≤ THROW_RANGE` that `sees()`;
`exposure` uses `shot_dist` and adds the shooter's high-ground modifier to the hit chance it assumes. `_near_cells`
also proposes, on a leveled map, cells on other levels within `NEAR_TARGET` by path steps that see a target within
throw range. `place_score` adds `HIGH_GROUND_WORTH` (to tune; start 0.5) for a cell above a target the fighter can
shoot from there. The horizon uses `shot_dist`. All of it gated on leveled grids, so single-level behaviour (and the
frozen AI snapshots) don't move.

### Narration

`_summary_head`: "throws the bottle down from the mezzanine at B" / "throws ... up at A on the mezzanine" keyed on
`ev["high_ground"]`; the beat gets "from above" / "from below" like "in the dark". No numbers.

### Falls

`fall_drop(cell, grid)`: step down while the cell below is open air; stop on the first level whose cell isn't, return
that cell, the level count, and whether it is a blocking obstacle. `landing_cell(below, c, chars, grid)`: if `below`
is standable and free, it; else a BFS over standable cells of that level seeded from `below` (when standable) or its
standable neighbours (when not), following no stairs, ranked by (steps, `cell_dist`, y, x); the first free cell wins.
When `below` is an obstacle, `shoved_onto(trail, c, [below])` as for a slam, so its `shoved` effects apply; `ev["fell"]`
gets `onto` (its name). `ai.fall_cost` and `shove_cells` follow the same functions (shared helper, no copy). Lint
(`balance._level_warnings`): a warning for each open-air cell whose cell below can't be stood on and isn't open air.

## Risks / Trade-offs

- [3-D sight cost] → only for cross-level pairs on leveled maps, cached like 2-D pairs.
- [The interpolated eye height is a simplification] → documented; tune by tests on the fixture loft (seen through the
  edge, hidden under the floor).
- [Actions other than throws cross levels too (taunts, compels)] → intended: whatever needs sight at range today works
  when seen; only `_shot()` actions get the high-ground part.

## Migration Plan

None: single-level maps unchanged; `test_right_above`'s sight assertion changes on purpose (seen through open air).
