## 1. Maps

- [ ] 1.1 `schema.Map` / `LegendEntry` (rows, legend, blocks, tags; messages as in the spec); `vocab.DIRECTIONS`
  (N, NE, E, SE, S, SW, W, NW)
- [ ] 1.2 `R.load_map(path)` → plain dict `{name, w, h, cells}`; `R.DEFAULT_MAP`; `maps/arena.json` (10×10, walls,
  one door on the south wall)
- [ ] 1.3 `tests/test_data.py`: every `maps/*.json` validates

## 2. Positions and derived distance

- [ ] 2.1 `position(c)`, `dist(a, b)` (Chebyshev), `occupant(cell, chars)`; `place(c, cell, chars, grid)` with the
  "taken" / "blocks" refusals
- [ ] 2.2 `sync_ranges(chars)`: rewrite every pair's `range` from positions, keeping clinch when adjacent and going
  through `set_range()`'s release path when a clinch's pair is no longer adjacent
- [ ] 2.3 `set_range()` as a setup helper: places unplaced fighters on the arena; a distance change between placed
  fighters moves the second one; clinch ↔ striking only changes the relation
- [ ] 2.4 `bury()` and `flee()` clear `position`; `reset` clears it; dead/fled are apart from everyone

## 3. Sides in the engine

- [ ] 3.1 Move `side_of()` / `allied()` to `resolve.py`, re-export from `ai.py`; `sides=None` keyword on `why_not`,
  `resolve`, `reachable`
- [ ] 3.2 `enemies_adjacent(c, chars, sides)`: enemies who `can_act` at distance 1

## 4. The move phase

- [ ] 4.1 `speed(c)`; optional `speed` on `schema.LoadSheet` / `Sheet` / `CreatureTemplate`, copied to spawned
  creatures
- [ ] 4.2 `reachable(c, chars, grid, sides, budget=None, zoc=True)`: BFS with passing rules, no corner cutting, zone
  of control (1-step start, stop on entering), 0 when clinched/pinned/prone/down; returns `{cell: steps}`
- [ ] 4.3 `why_not(..., to=None)`: refusals "can't reach X,Y: too far / next to <name>, one step only / blocked / can't
  move: clinched with <name>"; judge the action on a fork with the actor at `to`
- [ ] 4.4 `resolve(..., to=None)`: move after `start_turn`, before the roll; `sync_ranges`; `ev["moved"]`

## 5. Movement actions and set_range

- [ ] 5.1 `schema.Action`: `move` (dash|disengage), `push` (int ≥ 1), the combination errors
- [ ] 5.2 dash: whole movement up to 2× speed; disengage: roll first, then move on a hit ignoring the starting ZOC
- [ ] 5.3 `push()`: snapped direction, stop before blocking cells and fighters, `ev["push_blocked"]`; clinch released
  when pushed out of it
- [ ] 5.4 Closing actions from distance 2 (step-in cell on the line, else clockwise from N; "no room to close in")
- [ ] 5.5 Slipping away: `away=` or the cell farthest from enemies; `<name> has nowhere to go`
- [ ] 5.6 Migrate `close_in` (dash), `back_off` (disengage), `shove` (push 1); mirror to the skill's
  `references/common_actions/`

## 6. CLI

- [ ] 6.1 Global `--map`; `act --to X,Y --away X,Y`; "not placed" error
- [ ] 6.2 `place FILE X,Y [--with ...]`; `range` places; `status` prints position; `options` adds `reachable`

## 7. Narration

- [ ] 7.1 `summary()` opens with the move sentence (closes in / backs away / moves); `BEAT` gets the cells

## 8. Callers

- [ ] 8.1 `balance.scenario()` places fighters (distance per range, closing at 2, dash/disengage destinations,
  bystander next to the defender)
- [ ] 8.2 `editor.py`: `move`, `push`, `speed` fields (`test_form_covers_every_field`)
- [ ] 8.3 `fight.py`: `--map`, auto-placement (sides west/east), dash/disengage go toward/away from the target by
  the shortest path; `fight.settings` saves `map`
- [ ] 8.4 `rating.duel()` places both fighters on the arena 4 cells apart; mark `test_rating.py` calibration `xfail`
  until `add-grid-ai` if it fails, with the reason

## 9. Tests

- [ ] 9.1 `tests/test_grid.py`: map loading errors, Chebyshev adjacency, three fighters consistent, speed formula,
  reachable with walls, corner cutting, passing allies and the down, ZOC (one step, stop on entry, packmates free),
  clinched/pinned/prone can't move, move-then-jab, dice order unchanged with a move (`ScriptedRNG`)
- [ ] 9.2 dash, disengage hit and miss, push (free, into a wall, out of a clinch releasing a pin), tackle from 2,
  "no room to close in", slipping away with and without room
- [ ] 9.3 CLI: `place`, `range` placing, `act --to`, "not placed", `options` reachable (monkeypatch `R.POOL_PATH`)
- [ ] 9.4 Summary movement sentence; no digits
- [ ] 9.5 `test_simulation.py`: invariants every turn (no two living fighters share a cell, clinched pairs adjacent,
  `range` equals the derived value, dead/fled have no position); random fights pick random reachable cells
- [ ] 9.6 Rewrite three-fighter tests whose geometry is impossible with explicit placements
- [ ] 9.7 `test_scenarios_make_every_shipped_action_legal` passes on the arena
- [ ] 9.8 `uv run pytest -n auto`

## 10. Docs

- [ ] 10.1 CLAUDE.md: maps, positions, derived range, move phase, ZOC, movement fields, CLI commands, the `ScriptedRNG`
  note (movement draws nothing)
- [ ] 10.2 Update `next_features/14_grid_movement.md` if a decision changed
