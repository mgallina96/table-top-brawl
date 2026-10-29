## 0. Before starting

- [x] 0.1 `v2-fighter-ids` and `v2-fight-state-value` are merged into `v2` and archived; branch `changes/v2-grid-relations`
  from `origin/v2`, PR against `v2`
- [x] 0.2 Re-copy every MODIFIED requirement block in `specs/` from `openspec/specs/` as #1 and #3 left them (names
  to ids, `current_status` to the state) and reapply this change's edits; if `v2-typed-events` landed first, move
  design Decision 7's fields onto its state snapshot

## 1. Tests first (from the delta specs)

- [x] 1.1 `tests/test_grid.py`: bands derived (diagonal adjacent, three fighters, unplaced apart, stair ends adjacent,
  two levels apart), no `range` key on any status after a push
- [x] 1.2 New `tests/test_grapples.py`: one clinch per pair, symmetric for `move_block()` and `scramble_up`; pin as a
  relation and a derived `pinned` (not in stored `conditions`, still −3 defense); one hold per held, someone else's
  reset; lock at `lock_at`; `prune_grapples()` after a shove, a fall, a slip-away, a drag, death and flee; no
  resurrection by walking back; a hit that pins an adjacent unclinched pair also clinches
- [x] 1.3 `tests/test_reclinch.py`: `while_out` replaces `let_go` (re-clinch stays, a tackle that downs ends, going
  down a second time ends, cleanup twice is a no-op)
- [x] 1.4 Migration tests (fixtures under `tests/fixtures/data/` named for it, e.g. `legacy_states/`): a version 4
  `fight.state` with clinch + pin + locked hold + `let_go`; a clinch the cells deny; an old sheet `starting_status`; an
  old tournament `status`
- [x] 1.5 `tests/test_cli.py`: `range ... clinch` writes one relation; `status` prints derived `range`, `pinned_by`,
  `hold`; the unseen-holds warning is gone and the pin ends anyway; "more sheets needed" for `pull_off` and
  `scramble_up` still refuses
- [x] 1.6 `tests/test_narration.py` / `tests/test_summary.py`: the target state's `range` lists only fighters within
  reach; "they are locked together" unchanged
- [x] 1.7 `tests/invariants.py`: "positions are the truth" and "pins and holds live inside a clinch" checked on
  `state.grapples` (no recorded range to compare)

## 2. Engine: derive bands, store relations

- [x] 2.1 `src/fights/engine/resolve.py`: `band_between(state, a, b)`; `clinched()`, `clinchers()`, `held_by()`,
  `_held_still()` (the `others=None` "safe answer" goes: the state has everyone), `_clinch_problem()` (`not_in_reach`
  over the state), `_range_problem()`, `range_mod()`, `positions_prose()` read it
- [x] 2.2 `state.grapples` and its helpers: `grapple()`, `end_grapples(a, b)`, `release_pin(c)`, `end_hold(c)`,
  `prune_grapples()`; `has()` / `mods()` / `band()` derive `pinned`
- [x] 2.3 Writers moved to relations: `apply_set_range()` (the "old setups" branch goes), `_hit_target()`,
  `_hit_self()`, `_break_holds()`, `submit()`, `apply_hold_effects()`, `escape_penalty()`, `knock_down()`,
  `pass_out()`, `settle()`, `bury()`, `flee()` / `leave_grid()`, `move_to()` / `place()` (prune instead of
  `sync_ranges()`), `cleanup()` with `while_out` (design Decision 5; `out_before` from `_blow_lands()`)
- [x] 2.4 `set_range(state, a, b, r)`: placement as today, avoiding every placed fighter; `_PLACED` and
  `known_cells()`'s name fallback go
- [x] 2.5 Delete `relate()`, `sync_ranges()`, `derived_range()`, `get_range()`, `let_go()`, `_warn_unseen_holds()`;
  `band()` derives `range` (within reach only) and `pinned_by`; `cmd_range()`, `cmd_place()`, `cmd_status()` read
  relations; "more sheets needed" detection reads the grapples
- [x] 2.6 `migrate_grapples()` (design Decision 8) on `open_fight()`, `load()` and the tournament state's read;
  `schema.Status` stops requiring `range`, `pinned_by`, `submission_progress`
- [x] 2.7 `src/fights/engine/balance.py`: `give(..., "pinned")` and the scenario's run-up through `set_range()` /
  `grapple()`; `src/fights/engine/tournament.py`: `recover()` and `RESET_KEYS` lose the grapple keys

## 3. AI and apps

- [x] 3.1 `src/fights/engine/ai.py`: `at()` is a derived state (no range save and restore; merge with `placed()`
  when nothing needs the difference); submission progress, trouble terms, `held()` and the struggle terms read
  relations; the Repeats fingerprint and the stall clock's pinned / held bits read grapples
- [x] 3.2 `src/fights/fight.py`: join (the "stale pin from an earlier fight" fix goes), `leave_blocker()`, leave,
  `unplace()`, `place_fighter()` (the recorded-range `miss` / `near` hint goes), `action_cycle_range()`, the detail
  pane's range line; `src/fights/ui/mapview.py` (held marker), `src/fights/ui/fight/roster.py`
  (`submission_note()`), `src/fights/ui/fight/actions.py` (`range_mod` line)
- [x] 3.3 `src/fights/ui/editor/records.py`: the new-sheet `starting_status` without the grapple keys

## 4. Data and the skill

- [x] 4.1 A `.scratch/` script drops `range`, `pinned_by`, `submission_progress` from the 13 `data/fighters/*.json`
  and `tests/fixtures/data/fighters/*.json` `starting_status` (keeping each file's newline); `tests/test_shipped_data.py`
  still green
- [x] 4.2 `.claude/skills/brawl-character/scripts/build_character.py`, `SKILL.md` (the `starting_status` list) and
  `references/action_schema.md` (submission text: "progress", not `submission_progress` on the sheet)
- [x] 4.3 Tests that wrote the keys: 56 `R.relate()` calls, 48 `["range"]` lines, 236 lines on `pinned_by` /
  `submission_*` / `let_go` move to `set_range()` / `grapple()` and to reading relations (`conftest.py`'s `status()`
  loses the keys)

## 5. Docs

- [x] 5.1 `docs/dev/grid.md`: the range cache paragraph becomes `band_between()`, `prune_grapples()`, unplaced =
  apart, every fight has a map; the stair paragraph's `sync_ranges()` / `derived_range()` mentions
- [x] 5.2 `docs/dev/engine.md`: character sheets (status keys), submissions, interrupts, down / dead (`cleanup()`,
  `while_out`), fixed creatures' grapples; `docs/dev/scenarios.md` (`recover()`); `docs/dev/ai.md` (`at()`)
- [x] 5.3 Manual: `docs/manual/characters.md` (the `starting_status` example), `docs/manual/command-line.md` (`status`
  fields); no screenshot changes; `uv run python docs/manual/generate.py` if a generated section moved

## 6. Checks

- [x] 6.0 A latent bug found while implementing `v2-named-rolls` (2026-10-29): under the local `dev` Hypothesis
  profile, `tests/test_properties.py::test_fights_on_every_map_keep_the_invariants` finds a fight where, after a
  `bear_hug`, a submission hold remains while its holder or victim can't act (it fails on a clean `v2` too; the `ci`
  profile passes). Reproduce it (the example database in `.hypothesis/`), check that `prune_grapples()` / `cleanup()`
  end that hold, and keep the failing example as a regression test (`@example` or a `make_char` test)
- [x] 6.1 `uv run pytest tests/test_frozen_ai.py`: expected unchanged. If it moves, find the cause (likely `at()` no
  longer leaking released pins); refreeze (`--snapshot-update`, that file only, never under `-n`) only for that, say so
  in the PR, and rerun `uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30`, recording
  the levels here
- [x] 6.2 `uv run ruff format --check .`, `uv run ruff check .`, `pyscn analyze src` (grade B or better, complexity
  ≤ 19); `uv run python tests/select.py --run --full` (the change touches every grapple path)
- [x] 6.3 Play one fight with grapples on `The Bar` (`uv run fight "Aida Grassi" "Zoya Mitchell" --map "The Bar"
  --auto "Zoya Mitchell"`) and resume it once
