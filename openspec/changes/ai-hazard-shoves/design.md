## Context

A survey of `src/fights/engine/ai.py` (line numbers as of main at 58c04fb):
- `body()` (~610-705) scores an action by its own parts (damage, `on_hit` / `on_crit` conditions times hit chance,
  stamina, range). `hazard(c, cell, grid)` (~1625-1643) is the expected cost of a cell's `enter` / `stay` effects for
  the actor only; it feeds `place_score`, `rough`, `exposed`, the move after the action and `MAY_NOT`. Nothing looks
  at the target's landing cell.
- `range_after()` (~231-242) returns `"apart"` for any action with `push`, so `_add_range` adds "backing off" −2
  (~928-929).
- `WALL_WORTH = 0.5` (~113) in `place_score` (~1617-1621) and half of it in `rough` (~1793-1795) reward a cell where a
  shove ends against `R.blocking`, whatever that cell does.
- Drag moves are left out of the cell search (`_plain_acts`, `_here_scores`) and `to` is never set, so the engine's
  `default_drag` decides; `Move.land` is passed along but never filled, so a throw lands on `land_cells()[0]`.
- The playouts (`lookahead()`, `R.resolve` on forks with the grid) do apply `shoved` effects (`terrain_effects()`), but
  only the heuristic's top 3 (`SEARCH_TOP`) are played out, and ties go back to the heuristic.
- Engine side: `push()` (~2475-2513) moves the target straight away (`snap()` to 8 directions), stops at a blocking cell
  (recorded as shoved onto it) or a fighter; `_land()` (~4636) and `_drag()` run `shoved_onto` for their cells.

A forced 200-run playout on Riverside Loft valued a shove into the stairwell (2d6 + prone) at +4.5 to +5.4 over the
same shove on plain floor, level with the best pick for a STR 5 fighter.

## Goals / Non-Goals

**Goals:** the heuristic sees the target's hazards for push, drag and throw; the AI chooses landing and drag cells;
a push isn't backing off; exposure counts being shoved into a hazard; snapshots and ratings updated.

**Non-Goals:** engine rule changes (e.g. `wall_slam` setting off the wall cell's `shoved` effects: a separate rules
decision); new terrain fields (slide, soft, darkness: the change terrain-slide-dark-soft); raising `SEARCH_TOP`.

## Decisions

### One engine helper for "where would they go"

Add `R.shove_cells(actor, target, action, grid, *, land=None, to=None) -> list[tuple[cell, slammed: bool]]`: the
cells the target would pass through and stop on (and the blocking cell a push ends against, `slammed=True`) for the
action's `push`, `drag` and throw landing, computed with the same functions `resolve()` uses (`push()`'s stepping,
`default_drag`, `land_cells`) but without changing state. `resolve()` itself is untouched; a test checks the helper
against a real `resolve()` on a fork for push, drag and throw. The fight screen's push preview (`mapview.push_cells()`)
may switch to it if the shapes match (not required).

### The hazard part

`shoved_harm(target, cells, grid, known)`: the sum over the cells' `shoved` effects (skipping cells the AI doesn't
know: `R.ai_view()` / the hidden rule) of `hazard()`'s per-effect formula with `when="shoved"` (refactor `hazard()` so
both share one per-effect cost). The part is `hit_chance × shoved_harm`, passed through the same harm path as damage
so lethality and done-with apply (`DONE_PENALTY`), and the style factor treats it as a gain. Label: "terrain: shoved
into <worst cell's name>". For a push, the range part comes from the target's cell after the push (striking if still
adjacent, else apart, with no "backing off" since the actor didn't retreat).

### Choosing landing and drag cells

For a throw, enumerate `land_cells()`; for a drag, the end cells the engine accepts for `to`. Score each by
`shoved_harm`; when they differ, emit the move with the best `land` / `to` (one move per action and target, not one per
cell, to keep the move list size); else leave them None. This keeps the playouts' top-3 budget intact.

### Wall worth and exposure

`place_score` / `rough`: `WALL_WORTH` plus the slammed cell's `shoved_harm` (scaled by the same share `rough` uses).
`exposed`: for each enemy adjacent-or-reachable who has a `push` action usable next turn, `hit_odds × shoved_harm` of
pushing the fighter from that cell, the max over enemies, under a "terrain: could be shoved into X" label, weighted
like the other exposure terms (`HAZARD_WEIGHT`).

## Risks / Trade-offs

- [Speed: the helper runs per push/drag/throw candidate] → cache per (grid, positions, action kind) within a
  suggestion; pushes are cheap (a few cells). Check `tests/bench_grid.py --check` once, not as a gate.
- [The AI may now over-value shoves for weak sheets] → the part is times the real hit chance; playouts still decide
  among the top 3. Odd behaviour gets fixed as it shows up in play.
- [Snapshots move] → refreeze in the implementing commit, say so in the PR, rerun the ratings and record the levels.

## Migration Plan

None: no data or rule change.
