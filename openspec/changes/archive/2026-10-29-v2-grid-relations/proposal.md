> Part of V2 (see `docs/v2/plan.md`, row 5): based on and merged into branch `v2`. Assumes `v2-fighter-ids` (#1) and
> `v2-fight-state-value` (#3) have landed; independent of `v2-typed-events` (#4).

## Why

Range came before the grid. Each fighter's `current_status.range` is a per-opponent map (keyed by name, kept
symmetric on both sheets) that the grid then had to keep honest: `sync_ranges()` rewrites it after every move,
`relate()` writes both sides and releases pins and holds when a clinch ends, `derived_range()` says what it should
be, `known_cells()` and `_PLACED` guess who else stands where from the names in it, and the AI's `at()` saves and
restores it around every hypothetical cell. The docs call it "a cache of what the cells say".

What the cache still says that positions don't is one bit per adjacent pair: **clinch or striking**. Everything else
in it is derivable (striking at reach distance 1, apart beyond, apart when someone is unplaced, dead or fled). The
grapples themselves are spread over status keys on two sheets that must agree: `pinned_by` plus the `pinned`
condition, `submission_by`, `submission_progress`, `submission_hold`, and the `let_go` mark. 121 lines of
`resolve.py`, 24 of `ai.py`, 18 of `fight.py` and 236 test lines touch these keys.

With the fight a value (#3), the relations can live in the state itself, once, by id.

## What Changes

- **Range bands are derived.** `band_between(state, a, b)` (replacing `get_range()`): `apart` when either is
  unplaced, dead or fled, or `reach_dist()` ≠ 1 on the state's map (the ends of a stair are 1 apart); otherwise
  `clinch` when a clinch relation joins them, else `striking`. Nothing stores a range.
- **Grapples are explicit relations** in `state.grapples`, a list of
  `{"kind": "clinch" | "pin" | "hold", "holder": id, "held": id, ...}`:
  - `clinch`: symmetric for every rule (`holder` is who made it, read by nothing), plus `while_out`: the ids of the
    pair who couldn't act when it was made (replaces the `let_go` mark);
  - `pin`: replaces `pinned_by` **and** the stored `pinned` condition (`has(c, "pinned")` and `mods()` read the
    relation; `pinned` never sits in `conditions` again);
  - `hold`: `progress` and `lock` (`{action, name, escape_penalty, hold}` once locked, else null), replacing
    `submission_by`, `submission_progress` and `submission_hold`.
- **One rule keeps them consistent** (`prune_grapples()`, run by every position change and by `cleanup()`): a clinch
  needs both placed, alive and at reach distance 1; a pin or hold needs a clinch between its pair; ending a clinch
  ends what it carried. This replaces the symmetry and release code in `relate()`, `sync_ranges()`, `release_pin()`,
  `clear_hold()`, `let_go()`, `bury()`, `leave_grid()` and `cleanup()`.
- **Every fight has a map.** No no-grid mode: the state's map (named, else the default arena, as today) measures
  every band. An unplaced fighter is apart from everyone and can't be in a grapple; the "not on the grid (old
  setups): only the relation" branch of `apply_set_range()` goes.
- **Setup helpers stay, simpler.** `set_range(state, a, b, r)` (CLI `range`, the fight screen's `r`,
  `balance.scenario()`, tests) places to match and adds or removes the clinch; `_PLACED` and `known_cells()`'s name
  guessing go (the state knows everyone). New `grapple(state, kind, holder, held, ...)` helpers replace writing
  status keys by hand (`balance.give()`, tests).
- **Old files migrate on read.** A `fight.state`, a tournament's statuses or a sheet's `starting_status` with
  `range`, `pinned_by`, `submission_*` or `let_go` loads through a one-way migration (clinches only where the cells
  agree). The shipped sheets, the fixtures, the editor's new-sheet template and the skill's builder drop the keys.
- **Visible differences (named on purpose):**
  - the outcome's `actor_state` / `target_state` and the CLI's `status` / `place` keep `range` and `pinned_by`,
    derived; `range` lists only fighters within reach (absent = apart);
  - the CLI's post-action warning "can't act but is still in reach of ..." goes: the relations live in the state,
    so `cleanup()` ends them whether or not the other sheet was passed;
  - a resumed pre-grid state whose fighters had no cells loses its recorded ranges (auto-placement no longer tries
    to honour them).
- **Removed:** `relate()`, `sync_ranges()`, `derived_range()`, `get_range()`, `release_pin()` / `clear_hold()` as
  status writers, `let_go()`, `_PLACED`, `known_cells()`'s fallback, the AI `at()`'s range save and restore, and the
  status keys `range`, `pinned_by`, `submission_by`, `submission_progress`, `submission_hold`, `let_go`.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `grid-movement`: distance and range bands are computed from positions; nothing stored.
- `action-resolution`: distance between characters, the dead out of reach, without a stored map.
- `grappling`: clinch, pin and hold are relations in the fight state; the "let go once" mark becomes a property of
  the clinch.
- `fight-state`: the state file carries `grapples`; older states, tournament statuses and sheets migrate on read.
- `fight-invariants`: positions and relations are the truth; no recorded range to compare.
- `narration-output`: the states' `range` and `pinned_by` are derived, `range` lists only fighters within reach.
- `resolve-cli`: `range` and `status` read and write relations; the unseen-holds warning goes.
- `fight-screen`: leaving ends the leaver's grapples; the repeat fingerprint reads grapples.
- `fight-ai`: the repeat fingerprint reads grapples.

## Impact

- `src/fights/engine/resolve.py`: the range and grapple helpers (about 120 lines of call sites), `why_not()`'s
  `_clinch_problem()`, `_range_problem()`, `_defender_hold_problem()`, `_held_still()`, `apply_set_range()`,
  `_break_holds()`, `_hit_target()`, `_hit_self()`, `submit()`, `apply_hold_effects()`, `escape_penalty()`,
  `knock_down()`, `pass_out()`, `bury()`, `flee()`, `cleanup()`, `band()`, `positions_prose()`, `cmd_range()`,
  `cmd_place()`, the migration on `open_fight()` / `load()`.
- `src/fights/engine/ai.py`: `at()`, submission and trouble terms, `held_by` uses, the Repeats fingerprint.
- `src/fights/engine/balance.py` (`give()`, the scenario's run-up), `src/fights/engine/tournament.py` (`recover()`,
  `RESET_KEYS`), `src/fights/engine/schema.py` (`Status`).
- `src/fights/fight.py` (join, leave, `unplace()`, `place_fighter()`, `action_cycle_range()`, the detail pane's
  range line), `src/fights/ui/mapview.py`, `src/fights/ui/fight/roster.py`, `src/fights/ui/editor/records.py`.
- Data: the 13 shipped sheets' `starting_status`, `tests/fixtures/data/fighters/*.json`, the skill's
  `build_character.py`, `SKILL.md` and `references/action_schema.md`.
- Tests: 56 `R.relate()` calls, 48 `["range"]` lines and 236 lines on the grapple keys move to the helpers;
  `tests/invariants.py`; new tests for derivation, relations, pruning and migration.
- Docs: `docs/dev/grid.md`, `docs/dev/engine.md`, `docs/dev/scenarios.md`, `docs/dev/ai.md`;
  manual `characters.md`, `command-line.md`.
- The game plays the same: no AI snapshot or rating change is expected (task 6 checks).
