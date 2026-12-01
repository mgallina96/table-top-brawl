# Grid, relations and movement

The orderings and edge cases the spec states and the code spreads out. Behaviour: the specs `grid-movement`,
`grappling`, `objects` (cells) and `data-validation` (map records). The model is in
[architecture.md](architecture.md); how a map is drawn is in [ui.md](ui.md).

## Derived range and grapple relations

- **Nothing stores a range.** `band_between(a, b, grid=None)` is `apart` when either has no cell, is dead or is the
  same fighter, or `reach_dist()` isn't 1; else `clinch` when a clinch relation joins them, else `striking`. An
  unplaced fighter is apart from everyone and can't be in a grapple. Every fight has a map (the default arena when
  none is named), so there is always a grid to measure on.
- **Grapples are relations in `state.grapples`**: `clinch` (one per pair, symmetric: `holder` is who made it and
  nothing reads it), `pin` and `hold` (one per held fighter). They replaced the `pinned` condition and the
  `submission_*` keys, and `range` keys on two sheets that had to agree.
- **One consistency rule**, `prune_grapples()`: a clinch ends when its pair isn't both alive, placed and at
  `reach_dist()` 1; a pin or hold ends with the clinch between its pair. `move_to()`, `place_scene()`, `bury()`, the
  drag and `cleanup_scene()` run it or end relations themselves, so nothing is rewritten after a move and walking back
  never brings a clinch back.
- `while_out` is "who couldn't act at that moment": an action takes it before its moves, `set_range_scene()`,
  `add_pin()` and `submit()`'s own clinch take it when they run. That is why `range A B clinch` on a downed B survives
  the next cleanup.
- `scene_statuses(c)` is everyone in the fight `c` is in, including present fighters the scene doesn't hold (a command
  line scene of two sheets): `reach_of()`, `known_cells()` and `not_in_reach` are judged over the whole fight. A scene
  made by hand has no state behind it and doesn't judge a clinch with a fighter it doesn't hold.
- `set_range()` and `grapple()` are setup helpers (tests, the CLI's `range`, `balance.scenario()`): they place
  unplaced fighters, then make or end the relation. The rules move fighters only through `move_to()` and `push()`.

## Footprints

- **`cells_of()` is the one source of a fighter's cells.** `position` stays the top-left of the square of
  `vocab.FOOTPRINT` cells, so files, states and commands keep one cell; a 1-cell fighter's `cells_of()` is
  `(position,)` and every helper built on it (`foot_dist()`, `fighter_dist()`, `occupant()`, `place_problem()`,
  `sight_pair()`) has a fast branch for two 1-cell footprints, which is why the steps golden snapshot and the frozen
  AI cases of 1-cell fighters don't move. A rule that reads `position(c)` to mean "where they are" for distance,
  occupancy, reach or terrain is a bug for a big fighter: read `cells_of()`.
- A status read without its sheet (`scene_statuses()`, a fighter the scene doesn't hold) gets its size through
  `size_in()` / `cells_in()` from the state's sheets.
- **Big moves are their own searches** (`_big_search()`, `PathField._big_bucket()`, `_big_push_way()`,
  `_big_drag_paths()`, `_big_land_cells()`, `_big_flank()`) so the 1-cell ones stay exactly as they were. They search top-left cells; a
  step costs the highest `cost` among the cells it newly covers, and a diagonal can't cut between the two corner
  cells `_corners()` names. Big fighters never take stairs: the big searches only use the 8 directions.
- A drag with a footprint bigger than a cell moves both squares by the same steps (`drag_shift()`): the 1-cell drag
  puts the defender on the cell the actor left, which would overlap a square.
- **Once per fighter.** `enter_cell()` applies the `enter` effects of every cell the footprint newly covers, and
  `cell_effects()` keeps each effect once however many cells have it, so a cyclops on two spike cells is hurt once;
  `stay_effects()` reads every cell of the footprint; soft ground is the softest cell under it (`soft_cell()`).
- The AI's path fields take the footprint (`path_steps(grid, goal, n)`): a field for one cell would send a cyclops to
  a gap it can't pass.
- **Path distance is lazy.** `path_steps()` returns a `PathField`, a resumable bucketed search from the goal: since
  every entry cost is at least 1, once the buckets below `k` are processed a cell costing at most `k` is final, so a
  lookup processes buckets only until its cell is final and the next lookup resumes. The answers are those of a
  whole-map search (the frozen AI snapshots hold that); off-map and blocking non-crossable cells answer at once, but
  a cell with no path still searches its whole connected group. Iterating, its length and `==` finish the search
  (`balance.map_regions()` and tests only). The fast path reads `k` before the cost, and the slow path holds
  `_PATH_LOCK`: the fight screen's AI worker thread and the main thread (`steps_to()` in the roster and the action
  list) can grow the same field.
- **The cache is bounded by cells, not fields.** `_PATHS` keeps the fields least recently used first, `path_cells`
  counts what they hold, and a field that grows on a lookup reports it and becomes the most recent; the oldest go
  until the total is within `PATH_CELLS`, never the one being read (alone it may exceed it). A dropped field a
  caller still holds keeps working, uncounted; asking `path_steps()` again starts a new search (`path_searches`
  counts started searches, a resume isn't one). Tests patch `PATH_CELLS` small with `monkeypatch`.

## Moving

- **Cost, then straightness.** `reachable()` is a cheapest-first search (the answer is a cost per cell);
  `move_path()` finds the cells a move enters with its own search keyed by (cost, known `enter`-effect cells,
  deviation from the straight line): an unseen trap never shows in a path, and the AI never reads a path's shape.
  `walk()` uses it for free moves, dashes, disengages and flee walks.
- `speed(c)` is the sheet's speed (else `2 + AGI // 3`) times the `vocab.SPEED` factors of its conditions, rounded
  half up, at least 1 unless the product is 0. **Rooted** (a factor of 0) refuses every self-move: the free move, `to`,
  dash, disengage, a closing step-in, a slip-away, flee and the move after the action; forced movement (push, drag,
  throw landing) never asks `move_block()` of the moved fighter, so it still happens.
- **The move after the action is checked twice.** Before the roll `then_problem()` refuses only what the action can't
  change (no split, not placed, fixed, off the map or blocked, too far, the caught rule); after the action
  `close_turn()` plays it from where the action ended, kept to cells that stay in every adjacent enemy's reach, and a
  second move that has become impossible leaves the actor where the action left them and reports `ThenBlocked`. It
  draws no dice and costs no stamina. Actions that carry their own movement (`move`, `drag`, `flee`, closing,
  slipping) don't split.
- **`enter` effects apply cell by cell** (`enter_cell()`); a move that stops the actor ends on that cell
  (`stopped()`), and a stop before the action skips it (`result` "interrupted", nothing rolled or paid). `shoved` and
  `stay` effects apply at the end of the turn through `terrain_effects()`. The stamina cost is paid once the actor
  stands where the action is made from.
- Closing actions (`closing()`) are used from exactly 2 cells; charge counts the free move, dash and closing step
  together.

## Terrain

- **Order in a defense roll:** cover, then the stance, then darkness are added as named parts after `cornered`;
  cover and darkness apply only to what `_shot()` covers (an opponent action from 2+ cells that isn't a move or a
  closing one). Cover never changes `sees()`.
- **Pushes** step through `push_way()`, shared by `push()`, `shove_cells()` (the AI) and the screen's preview. A push
  that has covered its cells goes on while the cell reached slides, at most `SLIDE_MAX`; a blocking cell is a slam
  and counts for `shoved` effects. Soft ground lowers damage after the hit landed, was dragged, pushed or knocked
  down there.
- **Traps:** a spent `once` effect is `(x, y, i)` in `traps.spent`; hidden cells are in `traps.revealed` once found.
  Everything that shows or names the map goes through `shown_entry()`, so an unrevealed trap looks like floor on
  every screen and in every sentence. `R.ai_view()` makes unrevealed hidden cells not fire for the AI's playouts (each
  playout thaws its own copy of the trap sets); the real turn runs without it. A dry run or a playout works on a copy,
  so there is nothing to restore.
- **Light** (`fights.engine.light`, web-dynamic-lighting): `lit_cells()` is the cells whose `light_levels()` reach
  `LIT_LEVEL`; it reads only the grid (fighters never block it), so it caches per map like `sees()`. The web client
  draws the same model from `light.model`, so its numbers change in one place only, and both traversals step x on a
  tie: an exact diagonal grazes the corner cells, and one on the x side that is opaque leaves the cell dark (the
  dark_room fixture's 5,4 behind the chimney).
- **Where lights come from.** The rules' lights are `grid["light_cells"]` only: a legend entry's `light` and each
  ceiling light (ceiling-lights, `R.ceiling_lights()`, joined in grid_of(): the larger N where a cell has both, so a
  lamp over a lit cell isn't counted twice). A tileset's light never counts. The ceiling changes nothing else of the
  grid (no entry, `solid`, `opaque` or cover), so no other rule can see it; `grid["ceiling_lights"]` keeps the kind
  and colour for the picture only. A blinking lamp is in `light_cells` like any lamp: the rules stay deterministic and
  the picture's blink never reaches them.
- Map-keyed caches are dropped with `R.forget_map()`; a cache keyed by a situation must include the grapples and the
  trap state, or a stale entry moves the frozen AI snapshots (it did).

## Levels

- A leveled map is **one tall 2-D grid**: level z's row y sits at internal row `y + z * (h + 1)`, and the separator
  rows between levels are not cells (off the map, opaque, solid). Every 2-D rule therefore stays within a level
  (fighters on two levels are at least 2 rows apart: "apart", no melee, no flanking, no zone of control) and caches
  keep 2-D keys; a map without levels is exactly the grid it was.
- **Stairs** are links (`grid["links"]`): the two ends are adjacent for melee, the range bands and sight
  (`reach_dist()` is 1), and for nothing else: zone of control, flanking, `step_in_cell()` and charge keep the stacked
  distance. Forced movement between the ends moves nobody (the target braces); a throw lands nobody there.
- **Sight across levels** (`sees()` → `_sees_across()`) unfolds both cells, walks the 2-D line at exact heights
  (`Fraction`) and needs open air where the height crosses a floor. Shot distance adds 1 per level; high ground is
  +1 / -1 and applies to what `_shot()` covers.
- **Falls:** open air is a blocking cell nobody stands on; `fall_landing()` drops straight down, then looks for the
  nearest standable cell no walk crosses a wall to reach; an obstacle is entered like a slam. AGI check first, then
  damage by levels less the landing's soft ground.
- **Cells at the edges:** in memory every cell is internal. `R.to_cell()` / `R.from_cell()` convert at the files'
  boundary (`fight.state`, settings, scenarios, the CLI's `X,Y(,Z)`), and a state saved on a leveled map names it.
