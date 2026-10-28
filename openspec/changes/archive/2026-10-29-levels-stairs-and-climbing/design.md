## Context

- Levels are stacked bands of one 2-D grid (map-levels-core): two cells on different levels are always far apart by
  `cell_dist`, so range bands, melee, flanking and zone of control never cross levels. Stairs are `grid["links"]`
  (an `up` cell ↔ the cell above it), used only by the movement searches.
- A one-wide stair deadlocks: a fighter on the landing and one on the stair block each other's path, are "apart" and
  can't attack; the AI covers up (seen in a smoke run on Riverside Loft before its stairs were made two wide).
- The AI's cross-level play (map-levels-ranged): `_shooting_cells()` proposes up to `SHOT_CELLS` (2) cells on another
  level in sight and throw range of a target for an actor holding something throwable; `place_score` adds
  `HIGH_GROUND_WORTH` (0.5); the hit odds include "from above". These are only one-turn moves: a perch farther than
  this turn's speed never shows. `advance()` / the goal search heads for enemies by path steps.
- Smoke (36 fights per map, three pairs): Riverside Loft with ground starts, nobody climbed in 12 fights; Rec Center
  Court, 1 throw across levels in 36; Club Nocturne, 4 shoves through the gallery rail.

## Goals / Non-Goals

**Goals:** no stair deadlock; fighters with something to throw plan to reach high ground; a measured change in play.

**Non-Goals:** climbing for fighters with nothing to throw; jumping down on purpose; the stall around the Bridge's
chains (a taunt loop unrelated to levels, a separate stall-pressure issue).

## Decisions

### Stair ends are adjacent: one distance function

`R.dist()` / the range-band derivation (`sync_ranges`, `derived_range`) treat a pair of cells joined by a link as
distance 1 (a `link_adjacent(a, b, grid)` check before the stacked Chebyshev). `sees()` returns True for them like
neighbours. Flanking (`flank_ally`) and zone of control (`_zone_of_control`, `enemies_adjacent`) keep using the
stacked geometry, so they never reach across (documented). Forced movement between link ends: `push_way()` from a
link-adjacent attacker returns no cells (the target braces), and the drag / landing helpers refuse a cell on the other
level; the action's conditions still apply. Narration: "on the stairs" for a fight between link ends.

### Perches in the goal search

In the AI's advance (the move toward a goal when no target can be hit this turn), add perch goals for an actor with a
throwable or ranged object in hand (or one on its path: the object goal logic already exists): for each enemy, the
cells on a higher level that `sees()` the enemy within `shot_dist ≤ THROW_RANGE`, cached per (grid, enemy cell); the
best perch by path steps from the actor. Compare with closing in: head for the perch when
`steps(perch) ≤ steps(enemy) + PERCH_SLACK` (start at 3; to tune), and record the choice in the move's parts
("goal: the mezzanine's edge"). `_shooting_cells` stays for this turn's moves.

### Measuring

Before and after, AI-vs-AI smoke on Riverside Loft with ground starts (a tmp copy of the scenario) and on Rec Center
Court, 3 pairs × 3 seeds × both sides: count fights with a climb, with a throw from above, and the win split. Record
both in "What changed in practice".

## Risks / Trade-offs

- [Adjacency through a link changes range bands for everything on stair ends] → only on leveled maps; tests on the
  fixture loft.
- [Perch planning makes ranged fighters passive] → only when the perch is about as close as the enemy; tune
  `PERCH_SLACK`; stall pressure still applies.
- [AI snapshots] → single-level only, expected unchanged.

## Migration Plan

None.

## What changed in practice

- **Distance takes the grid.** `dist()`, `sync_ranges()`, `derived_range()` and `move_to()` gained an optional
  `grid` (default `shown_map()`: the map `resolve()` is saying, else the open fight's), and every engine, screen,
  balance and AI caller passes its own grid; the measure is `reach_dist()` (`cell_dist()` but 1 between linked
  cells). `enemies_adjacent()` (zone of control) moved to `cell_dist()` explicitly, so it never crosses a stair.
- **A drag across a stair is legal and moves nobody** (`drag_problem()` passes without `to`; with a `to` it says
  "they brace on the stairs"), like the push and the throw, so the action's other effects apply as the spec says.
- **Empty-handed perch marches go for the throwable first.** With only "a throwable on the way", both fighters of a
  mirrored duel climbed and then walked past the bottles: the goal is now the throwable's cell, and the pick-up of that
  throwable carries the perch part too (otherwise a pick-up, about +2.5, lost to the march, +2.5 with
  `PERCH_WORTH`).
- **A pre-existing AI bug blocked every pick-up of a second object with the same name**: `options()` marked a name
  as seen even when the first object of that name was out of reach, so on Riverside Loft (two ground bottles listed
  before the four upstairs) nobody upstairs could ever pick up a bottle. Fixed (a name is seen once one of its objects
  is offered); the frozen AI snapshots didn't move, so no refreeze and no ratings rerun.
- `PERCH_WORTH` (1.0) was added: a perch march is worth the advance's worth plus this, so it beats the plain march.

Smoke (`.scratch/levels/compare.py`: 3 pairs, Aida Grassi / Zoie Ross, Zoya Mitchell / Pete Rammer, Luz Avalos /
Hatsumi Masane, × 3 seeds × both sides = 18 fights per map, FIGHT budget with the stall clock, 60-round cap):

| Run | Riverside Loft, ground starts | Rec Center Court |
| --- | --- | --- |
| before (main, aa3f2b3) | climb 3/18, throw from above 0/18, any attack from above 0, round cap 0 | climb 4/18, throw from above 0/18, attack from above 0, cap 0 |
| perches, slack 3, before the pick-up fixes | climb 18/18, throw from above 0/18, attack from above 2 (taunts) | climb 6/18, throw 0/18 |
| after (slack 3, pick-up fixes) | climb 18/18, throw from above 2/18 (4 throws), attack from above 4, cap 0 | climb 6/18, throw 0/18, attack from above 2, cap 0 |
| slack 1 | as slack 3 on the loft | climb 7/18, throw 0/18 |
| slack 6 | as slack 3 on the loft (one win differs) | climb 4/18, throw 0/18 |

Wins stay spread (no side or pair dominates more than before). In mirrored duels both fighters climb, so once both
are upstairs the fight goes on hand to hand there; throws from above happen when one is still below. `PERCH_SLACK`
barely matters on these maps (their perches are nearer than the enemy): it stays at 3.
