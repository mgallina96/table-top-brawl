## 1. Engine: the second move

- [x] 1.1 `engine/resolve.py`: `splits(a)` (no `move`, `drag`, `flee`, not `closing()`, not `slipping()`)
- [x] 1.2 `then_cells(actor, scene, grid, sides, budget, one)`: `reachable()` with the speed left, kept to the cells
  next to every enemy who can act and is next to the actor (`enemies_adjacent()`), and to the neighbours when `one`
- [x] 1.3 `then_problem(a, actor, target, to, then, others, sides, grid)`: the static refusals ("<id> carries the whole
  move: no move after it", "not placed", "can't move: fixed", "can't reach X,Y after the action: blocked / too far",
  "can't move after the action: next to <name>, one step only", "can't reach X,Y after the action: next to <name>,
  one step only"); the speed left from `reachable()`'s cost of `to`; `then` equal to the action cell is no move
- [x] 1.4 `then_reach(a, actor, target, to, others, sides, grid)`: the cells `then_problem()` accepts (the fight
  screen's shade)
- [x] 1.5 `reach_problem()`: an "after the action" form, with "next to <name>, stay in reach" for a cell that leaves
  an able enemy's reach
- [x] 1.6 `why_not(..., then=)` (keyword-only): `then_problem()` at the top level, before the recursion onto the
  copies at `to`
- [x] 1.7 `resolve(..., then=)`, `_resolve()`: put `then`, the speed left and `one` on the trail; `close_turn()` plays
  it first (alive and on the map), `walk()` with the speed left, records where the second segment starts in the trail
  and the actor's and target's cells before it, or `ev["then_blocked"]`; then the cell effects and `end_turn()` as now
- [x] 1.8 Split `ev["crossed"]` and `_path` between the two segments; `describe_move()` twice (`moved` up to the
  action's end cell, `moved_after` from there, with the target's post-action cell and the ground after the action)
- [x] 1.9 `summary()`: "Then " + `move_sentence(moved_after)` in the move-after slot, moved before the terrain
  sentences; `beat()`: "then <actor> moves X,Y -> X,Y" or "(no move after: <reason>)"
- [x] 1.10 CLI: `act --then X,Y` (parsed like `--to`), passed to `why_not()` and `resolve()`
- [x] 1.11 `enter` effects on entry: `walk()` cell by cell (`move_to()`, the cell's live `enter` effects not yet
  applied this turn, records on the trail, conditions into `fresh`), the same for the closing step-in, a slip-away, a
  disengage's walk and the actor's cells of a drag; `stopped(actor)` (`move_block()` prone/pinned/down or not
  `can_act()`); `terrain_effects()` keeps only `shoved` and `stay`
- [x] 1.12 A stop before the action: `_resolve()` skips the action (`result` "interrupted", rolls null, `damage` 0,
  `interrupted` `{at, feature, text, during}`), no second move; a stop during a dash, disengage, slip-away or drag drops
  the rest (the drag's defender on the cell the actor left); a stop on the second move drops the rest
- [x] 1.13 The stamina cost subtracted once the actor stands where the action is made from (after the move and the
  step-in), not at the start
- [x] 1.14 Narration: terrain records carry `during`; `summary()` tells each where it happened and "The <action name>
  never comes." for an interrupted turn (no head sentence); `beat()` "stopped on X,Y by <feature>[; <action name> not
  taken]"
- [x] 1.15 `engine/balance.py`: confirm `scenario()` needs nothing (no new `requires` key or setup;
  `test_scenarios_make_every_shipped_action_legal` passes unchanged)

## 2. AI

- [x] 2.1 `engine/ai.py`: `Move.then` (last field, default None); `THEN_PER_ACTION = 2`
- [x] 2.2 `moves()`: the predicted then cells once per action cell (`at()`, `R.then_cells()`, speed − `reach[d]`, `one`
  when caught at the start); for opponent actions and pick-ups, the gain (action cell's exposure − final cell's −
  `hazard()`), the 2 best (move, cell) pairs per (action, target, object, compel target) added with their `extra`
  (exposure at the final cell, terrain of both cells, exit part to the final cell)
- [x] 2.3 `choose()`, `play_turn()`, `lookahead()` pass `then=`; `rank_moves()` / `suggest()` entries carry `then`;
  `describe()` ", then moves to X,Y" / "then moves to X,Y"; `explain()` shows it
- [x] 2.4 `value(..., to=)`: "terrain: may not get there" = −(stop chance over `R.move_path()`'s known incapacitating
  `enter` effects × the action's own worth, when positive), only on maps with hazards; not `LATER`
- [x] 2.5 `potential()`, `idle()`, `Repeats.fingerprint()` unchanged; check `value()` still judges from `to`

## 3. Fight screen

- [x] 3.1 `fight.py`: `FightApp.then` (reset with `dest`/`away` at every turn start and after a turn), `then_mode`,
  `then_for(a)`; `W` (`action_where_then()`, Turn group, `show=False`, "Then move to") and the warning for actions
  that don't split
- [x] 3.2 `shade_cells()` in `then_mode` = `R.then_reach()`; `map_pick()` / `map_clear()` set and clear `then`;
  `fit_dest()` drops a `then` no longer accepted
- [x] 3.3 Details: "Then moves to X,Y", `terrain_risks()` for the second way, the yellow "only if the action clears
  the way (now: <reason>)" from `R.then_cells()` on copies; the subtitle "to X,Y, then X,Y"
- [x] 3.4 Preview: the second way marked `∙` from the action cell (`R.move_path()` on copies with the actor there)
- [x] 3.5 `check()` and `do_action()` pass `then=`; log "   <actor> then moves X,Y -> X,Y" or "   no move after:
  <reason>"; `select_pick()` sets `then`; `move_key()` includes it
- [x] 3.6 `terrain_risks()`: ", ending the turn there" (move before) / ", ending the move there" (move after) for an
  effect that would stop the fighter
- [x] 3.7 `ui/mapview.py` `build_animation()`: walk `moved_after.path` after the flash and the push or landing slide,
  before the terrain flashes; a turn cut short animates up to the stop cell

## 4. Tests

- [x] 4.1 `tests/test_grid.py`: throw then walk, pick up then move, the shared speed ("too far"), shove then follow
  (hit and miss), grab then `then_blocked` "can't move: clinched with ...", get up then step, the actions that don't
  split (close_in, back_off, tackle, drag, flee, a slipping action), `then` equal to the action cell
- [x] 4.2 `tests/test_grid.py`: zone of control after the action (circling 3,2 → 4,1; "stay in reach"; a target
  knocked down frees the actor; one cell in the whole turn, both refusals; a new enemy's reach ends the second move)
- [x] 4.3 `tests/test_resolve.py`: no extra draws and no stamina for the second move (`ScriptedRNG`), bleeding applied
  after the second move
- [x] 4.4 `tests/test_terrain.py`: broken glass entered on the second move bleeds this turn (bar 2,6 → 3,5); a chair on
  the second move rolls after the jab's dice; `stay` on the final cell; each effect once per turn across both segments
- [x] 4.5 `tests/test_terrain.py`: tripping on the way in cancels the jab (bar, Pete Rammer 4,8 → 5,9, die 1: prone,
  no attack, `result` "interrupted", 7 stamina); the second move stopped on the plate (20,2 → 20,0 via 20,1); glass on
  the way bleeds and walks on; a check met walks on; a dash cut short; once per effect across both moves; the new dice
  order (the chair's d10 before the jab's); rewrite the existing tests that scripted the old order
- [x] 4.6 `tests/test_narration.py` / `tests/test_summary.py`: "Pete Rammer closes in on Zoie Ross. Pete Rammer trips
  over a chair. The jab never comes.", the beat, effects told where they happened (glass before the jab's sentence)
- [x] 4.7 `tests/test_ai_grid.py`: "terrain: may not get there" (−0.2 × the jab's worth from 5,9; 5,7 wins), none on
  plain floor
- [x] 4.8 `tests/test_narration.py` / `tests/test_summary.py`: `moved_after` rows ("Then Aida Grassi makes for the
  door.", circling), both moves in order, no `moved` for a then-only turn, the dropped case's beat, the paths;
  `tests/test_motion.py`: summary and beat unchanged without the path keys
- [x] 4.9 `tests/test_simulation.py`: fights with second moves keep the no-digits / no-"turn" rule
- [x] 4.10 `tests/test_cli.py`: `--then` saved, refused for close_in (exit 1, nothing written), dropped after a missed
  shove
- [x] 4.11 `tests/test_ai_grid.py`: throw then out of reach on the arena, at most 2 then-moves per (action, target), no
  `to` + `then` when caught, every suggestion legal with `then`, `play_turn()`/`lookahead()` play it, the explanation
- [x] 4.12 `tests/test_fight.py` (through `tests/tui.py`): `W` sets and Esc clears the second destination, the warning
  for close_in, the details and the yellow note, a new destination drops it, the AI pick sets it, Act logs and saves
  it, the next turn starts without one, the ", ending the turn there" risk line; `TestKeys` still passes (the footer is unchanged); `tests/test_motion.py`: the
  frames order of a jab then a move; run `tests/stress.sh`

## 5. Docs

- [x] 5.1 `docs/dev/grid.md`: "Move, then act" → the move after the action (`splits()`, `then_problem()`,
  `then_cells()`, `then_reach()`, the trail split, `then_blocked`), zone of control after the action
- [x] 5.2 `docs/dev/engine.md`: the turn model (move with `enter` effects on entry, the cost, act, move, `shoved` and
  `stay` effects, `end_turn()`; an interrupted turn); `docs/dev/testing.md`: the `ScriptedRNG` draw order (an `enter`
  effect's check d10, damage dice and nerve d10 drawn as the cell is entered: before the attack d10 for the move
  before the action, the step-in and a dash; after the action's rolls for a slip-away, disengage or drag; then the
  second move's; then `shoved`, `stay`, `end_turn`) and what `test_terrain.py` now covers
- [x] 5.3 `docs/dev/ai.md`: `Move.then`, `THEN_PER_ACTION`, the predicted cells, the scoring, `describe()`, the "may
  not get there" part
- [x] 5.4 `docs/dev/fight-screen.md`: `then`, `then_mode`, `W`, the details, the log line; `docs/dev/map-drawing.md`:
  the second path in the preview and the animation
- [x] 5.5 `docs/dev/narration.md`: `moved_after`, the "Then" sentence and its slot, the beat, `interrupted`, the
  terrain records' `during` and where each is told; `docs/dev/cli.md`:
  `--then`, `why_not(..., then=)` and `resolve(..., then=)` in library use
- [x] 5.6 `docs/manual/rules.md` ("A turn": `enter` effects on entry, a fall ends the turn and the action is neither
  taken nor paid, the move after the action before the end-of-turn effects; zone of control after acting), `docs/manual/map.md` ("Moving": `W`, staying in reach, one cell when caught, a cell that trips you ends the turn), `docs/manual/playing.md`
  (the turn steps), `docs/manual/command-line.md` (`--then`, `moved_after`, `then_blocked`, `result` "interrupted", `interrupted`)
- [x] 5.7 `uv run python docs/manual/generate.py` (the keys page gets `W`); `docs/manual/screenshots.py`: a new recipe
  `then-preview` (a second destination set with `W` after jab), shown in `map.md`; rerun `--only keys` and `--only
  then-preview`; `tests/test_manual.py` passes

## 6. Batch checks (run once for the batch, see the batch PR)

- [x] 6.1 `uv run pytest -n auto` green on the batch (`add-ai-personalities`, `add-cover`, `add-act-then-move`)
- [x] 6.2 Strength gate, run once for the batch (see the batch PR): `uv run python tests/bench_quality.py --what
  versus` (mirror duels, at least 400, the new side's 95% interval reaching 50%; `THEN_PER_ACTION` 0 vs 2 as this
  change's `--param`; also mirror fights on the bar, `--duels 0 --with-fights --map data/maps/bar.json`)
- [x] 6.3 Timing benchmarks, run once for the batch (see the batch PR): `uv run python tests/bench_grid.py --check`
- [x] 6.4 Refreeze, once for the batch (see the batch PR): `uv run python tests/bench_grid.py --freeze`
  (`tests/frozen_ai.json`), in the commit that changes the AI's behaviour; this change moves it twice over (the
  second move, and on terrain maps the dice drawn during moves and the "may not get there" part)
- [x] 6.5 Roster rating rerun, once for the batch (see the batch PR): `uv run python -m engine.rating
  data/fighters/*.json --creature wolf --creature cyclops -n 30`, the new levels recorded in the batch PR
