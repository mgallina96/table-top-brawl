## 0. Before starting

- [x] 0.1 `character-inventory` is merged into main (both changes touch `resolve.py`, `ai.py` and the steps); branch from
  the main that has it

## 1. Size and migration

- [x] 1.1 `vocab.py`: `SIZES`, `FOOTPRINT`; `schema.py`: `size` on `Sheet` and `CreatureTemplate`; `R.size()`,
  `R.size_rank()`
- [x] 1.2 `migrate_sheet()` (sheets and creature templates: size tag → `size`) in every loader and the editor;
  `steps/migrate.py` rewrites size words in tag requirements (design Decision 8), and the skill's byte-equal copy
- [x] 1.3 Rewrite the shipped data, the skill's references and `tests/fixtures/data/` with the migrations; the skill's
  `SKILL.md` asks for `size` instead of size tags
- [x] 1.4 Tests: Scenarios "A cyclops takes four cells", "A rat is still one cell", "No size given", "An old creature",
  "The old hold_creature", "The shipped data"; the migrations are idempotent

## 2. Footprints in the rules

- [x] 2.1 `R.cells_of()`, `R.fighter_dist()` / `fighter_cell_dist()` with a fast branch for two 1-cell fighters
  (design Decisions 2-3); `band_between()`, `dist()`, `reach_of()`, close-in, throw range, shot distance on them
- [x] 2.2 `place_problem()`, `occupant()`, `spots()`, `entry_cell()`, `place_scene()` check footprints
- [x] 2.3 `reachable()`, `move_path()`, `move_block()` (stairs refused for large and huge), `walk()`: top-left cells
  with the whole footprint free and walkable, step cost the highest newly covered (Decision 4)
- [x] 2.4 `push_way()`, drag and the throw landing move the whole footprint; zone of control and flanking count cells
  next to any footprint cell
- [x] 2.5 `enter_cell()` per newly covered cell (once per fighter and effect), `terrain_effects()` and soft ground once
  per fighter; `sees()` / cover / darkness / high ground between the nearest cells that see each other
- [x] 2.6 `tests/invariants.py`: no two footprints overlap, every footprint on walkable cells, after every turn
- [x] 2.7 Tests (a new `tests/test_size.py` and the geometry tests): Scenarios "Under the cyclops", "No room for the
  cyclops", "Surrounding the cyclops", "Too big for the door", "Pushing someone big", "A small fighter is not slowed by
  a big one's room", "One foot on the trap", "Soft under one corner", "No stairs for the cyclops", "Peeking over the
  crate"; every existing grid test unchanged; the steps golden snapshot unchanged

## 3. The floor and the requirements

- [x] 3.1 `against_bigger` on `throw`, `push`, `drag` ("moved"), `submission` and the `pinned` condition ("held");
  `steps.bigger_problem()` in the stage of `fixture_problem()` (Decision 6)
- [x] 3.2 `steps/requires.py`: `self_size`, `target_size`, `target_vs_self` (check, describe, arrange in the `sheets`
  phase); schema models and help; `generate.py` lists them
- [x] 3.3 `hold_creature` in `data/common/actions/actions.json` (migrated form), mirrored into the skill
- [x] 3.4 Tests: Scenarios "Throwing a cyclops", "Hanging on", "The cyclops throws you", "Holding something smaller",
  "Only the huge stomp"; `test_scenarios_make_every_shipped_action_legal` green

## 4. Creatures, scenarios, AI

- [x] 4.1 Shipped sizes (rat, plague rat, swarm bot small; cyclops, devil large); `spawn_creature()` takes the size and
  refuses with no free square. Tests: Scenarios "Spawning the devil", "Nowhere to put the devil"
- [x] 4.2 `balance` scenario lint: footprints of presets, slots, wave fighters and zones; the "can't reach anyone"
  warning; wave arrival on the nearest free footprint (`fight.py` `wave_cell()`). Tests: Scenarios "A cyclops in the
  alley", "Stuck in the corner", "A devil arrives"; every shipped scenario lints as before
- [x] 4.3 AI: footprint-aware distance, threat, flank and crowd checks (Decision 9); cache keys. Tests: Scenarios
  "Around the gap", "No throwing the giant", "Ganging up"
- [x] 4.4 `uv run pytest tests/test_frozen_ai.py` — refreeze with `--snapshot-update` (that file only) if it moved

## 5. Screens

- [x] 5.1 Fight map views: a block per big fighter, the cursor on any cell targets it, the move preview of top-left
  cells; the placement screen with the footprint under the cursor. Tests (`tui_fight`): Scenarios "The cyclops on the
  map", "Placing the cyclops"
- [x] 5.2 Editor: `size` on the sheet and creature forms, the three requirement keys in the action form, footprints on
  the scenario placer. Tests (`tui_editor`): Scenarios "Making a giant", "A stomp for the big"; the round trips stay
  byte equal

## 6. Docs and finish

- [x] 6.1 `docs/manual/characters.md` and `creatures.md` (size), `map.md` and `rules.md` (footprints, gaps, stairs,
  terrain, the floor), `actions.md` (the requirement keys), `scenarios.md` (`at` is the top-left cell)
- [x] 6.2 `uv run python docs/manual/generate.py`; screenshots: `editor-strength` only if the sheet form's visible rows
  change; no fight shot shows a big fighter
- [x] 6.3 `docs/dev/grid.md`: `cells_of()` is the one source of a fighter's cells, `position` is the top-left cell,
  the 1-cell fast branch, once-per-fighter effects; `docs/dev/engine.md` the `against_bigger` floor beside
  `against_fixed`
- [x] 6.4 `uv run ruff format . && uv run ruff check --fix .`; `uv run python tests/select.py --run` green;
  `uv run python tests/bench_grid.py --check` once (on demand, not a gate) to see the cost of footprints
