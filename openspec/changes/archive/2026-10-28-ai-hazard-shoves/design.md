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

## What changed in practice

- `R.shove_cells(actor, target, a, chars, grid=None, *, land=None, to=None)` takes the scene (`chars`) as well: the
  occupants decide where a push stops and which landing and drag cells are free. The push stepping is
  `R.push_way(actor_cell, target, n, chars, grid)` (a `PushWay(cells, slam)`), which `push()`, `shove_cells()` and the
  fight screen's preview (`mapview.push_cells()`, until now a copy of the loop) all use, so terrain-slide-dark-soft
  extends one function. A drag over a cell whose `enter` effect stops the actor is not foreseen (the whole way is
  given). `grid["shoved_cells"]` indexes the cells with a `shoved` effect (for a quick "anything near?" check).
- A push gets no range part at all: striking or apart after it, neither is a part for the one who pushes (the
  design's "range from the target's cell after the push" comes to that). `range_after()` still says `apart`, which
  `potential()` reads.
- `place_score()` adds the harm of every cell the push puts the target on (not only the slammed wall's) plus
  `WALL_WORTH` when it slams; `rough()` does the same with the actor's longest push, halved. Both only rank the cells a
  move is tried from; the scored part is body()'s.
- The exposure term is a part of a move's place like the exposure delta: "later: terrain: could be shoved into X"
  (`SHOVE_RISK`, LATER like the exposure part), the risk where the actor stands less the risk at the move's cell; it is
  also taken off `rough()` and `place_score()` so the cell search avoids those cells. An enemy who must step next to
  the cell first counts `REACH_SHARE` (from any free cell round it), as in `exposure()`; no `EXPOSURE_WEIGHT`.
- A drag's end is chosen by the target's harm less the actor's own `hazard()` on the cells they walk (the actor goes
  first through the same cells).
- Speed: `pushers()` and `shove_exposure()` are cached per suggestion and skipped unless a `shoved` cell is within
  the longest push. `tests/bench_grid.py --only bar`: shallow 24 / 57 ms (main 31 / 53 ms), deep 1.7 / 2.6 s (main
  1.1 / 2.1 s), the deep difference being different moves played out; the 50x50 and camps timings miss the same
  targets on main as on the branch on this machine.
- The fixture map is `tests/fixtures/data/maps/shove_hazards.json` (an open stairwell, a tall window in the wall, a
  low glass table one can land on, a hidden loose board), in the editor's compact layout; the editor's tests that list
  the fixture maps (`test_maps_in_the_tree`, `test_map_round_trip`) name it too.
- AI snapshots: `tests/test_frozen_ai.py` still passes unchanged (its cases are on the arena, which has no cell
  effects, and dropping "backing off" changed none of its picks), so nothing was refrozen.
- Ratings (`uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30`, on the arena), before
  and after, identical: Marie-Claire Girardot 3.8, Pete Rammer 8.7, Hatsumi Masane 5.2, Luz Avalos 5.9, Britney Rogers
  4.8, Julia Hartman 5.5, Zoie Ross 5.5, Aida Grassi 4.9, Irina Prikhodko 3.6, Zoya Mitchell 6.8, Aria Calder 5.0,
  Lola Corredor 4.8, Daisy Murray 4.9, wolf 6.2, cyclops 11.5.
- In play (Riverside Loft, 20 seeded AI-vs-AI duels of random roster pairs, the fight screen's AI, up to 40 rounds):
  main played out no push, drag or throw at all in 632 turns; the branch played out 11 shoves (9 of them towards a
  hazard), picked 6 (all towards a hazard) in 596 turns, and 2 landed someone in a tall window. Nobody went down the
  stairwell in those duels: the fighters seldom stand next to it.
