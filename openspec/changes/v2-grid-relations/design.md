## Context

- **Today's range map.** `current_status.range` is `{name: "clinch" | "striking" | "apart"}` on both sheets. Writers:
  `relate()` (both sides, and it releases a pin or hold when a clinch ends), `sync_ranges()` (after `move_to()`,
  `place()`, a push, a fall, the fight screen's placement), `set_range()` (setup), `apply_set_range()` (an action's
  `set_range`), `bury()` / `leave_grid()` (apart from everyone), `let_go()` (striking), `_break_holds()`. Readers:
  `get_range()` (legality, `range_mod()`, the AI), `clinched()`, `_held_still()`, `clinchers()`, `_clinch_problem()`
  (`not_in_reach`), `band()` (the outcome's states), the summary and the beat (`ts["range"].get(a)`),
  `positions_prose()`, `_warn_unseen_holds()`, `known_cells()`, `fight.py`'s `place_fighter()` and `leave_blocker()`,
  and the AI's Repeats fingerprint.
- **What it holds that positions don't.** On the grid, `sync_ranges()` already derives it: `clinch` stays while the
  pair is at `reach_dist()` 1, else `striking` at 1 and `apart` beyond. So for placed pairs the only stored fact is
  clinch vs striking. For unplaced pairs it keeps whatever was written (`apply_set_range()`'s "old setups" branch,
  tests that `relate()` without placing, a pre-grid `fight.state`). The CLI refuses unplaced sheets in `act` and
  `options` (`_report_unplaced()`); the fight screen places everyone before the first turn; `rating.py` and
  `balance.scenario()` place. The engine always has a map (`grid or default_grid()` everywhere).
- **Grapple keys today.** `pinned_by` (name) plus the `pinned` condition; `submission_by` and `submission_progress`
  (counted in a clinch: every shipped submission action has `range: ["clinch"]`); `submission_hold`
  `{by, action, name, escape_penalty, hold}` once locked; `let_go` (cleanup's "already let go once" mark). `pinned`
  only ever comes from an `on_hit` / `on_crit` entry (the actor is the holder) and is removed by
  `remove_self_conditions` (`break_free`); no shipped action puts it in `self_conditions` or a hold's `conditions`.
- **After #3** a fight is a `FightState` value with fighters by id, the ground, the traps and the map;
  `resolve(state, command, dice)` returns a new state. After #1 every reference is an id.

## Goals / Non-Goals

**Goals:**
- No stored range: bands are a function of the state.
- Clinch, pin and hold stored once, by id, in the state; one place that keeps them consistent.
- Same rules, same outcomes, same dice: the shipped data plays the same and the AI snapshots hold.
- Old `fight.state` files, tournament states and sheets load.

**Non-Goals:**
- New grapple mechanics (multi-holder pins, directional clinches).
- Changing the action DSL's `range`, `set_range`, `requires` keys or `interrupt` (that is `v2-effect-steps`).
- Typed events for grapples (`v2-typed-events` may add them; this change keeps today's flags).

## Decisions

### 1. Bands are derived from the state

`band_between(state, a, b) -> "clinch" | "striking" | "apart"`:

1. `apart` if either has no position (unplaced, dead, fled) or `a == b`;
2. `apart` if `reach_dist(pa, pb, grid)` ≠ 1 (`grid` is the state's map: the two ends of a stair are 1 apart, two
   levels otherwise apart, as today);
3. `clinch` if a clinch relation joins them, else `striking`.

`get_range()`, `derived_range()` and `sync_ranges()` go; every reader calls `band_between()`. `clinched(state, c)` is
"any clinch relation with c" (the invariant keeps those pairs adjacent). `not_in_reach` is "no living placed fighter at
reach distance 1", over the whole state (today: over the names recorded on the sheet, which `sync_ranges()` kept
equal to everyone placed).

*Alternatives:* keep the map as a cache rebuilt from positions on every change (what we have: the bookkeeping is the
cost); store bands per pair in the state instead of on sheets (still a cache, still has to be pruned).

### 2. Every fight has a map; no no-grid mode

The engine already falls back to the default arena everywhere, and every way into a fight places its fighters before
the first action. So V2 states it: a `FightState` always resolves a map (the one it names, else the default arena),
and bands are measured on it. An unplaced fighter (a joiner before placement, a misfit at resume) is apart from
everyone and in no grapple. No new refusal: what an unplaced fighter can't do follows from being apart (the CLI keeps
`_report_unplaced()`).

*Alternative:* a no-grid mode where bands are stored for unplaced pairs (what `apply_set_range()`'s "old setups"
branch and `relate()` without positions do today). Rejected: only tests and pre-grid states use it, and keeping it is
keeping the cache.

### 3. `state.grapples`: one list, three kinds

```json
"grapples": [
  {"kind": "clinch", "holder": "<id A>", "held": "<id B>", "while_out": []},
  {"kind": "pin",    "holder": "<id A>", "held": "<id B>"},
  {"kind": "hold",   "holder": "<id A>", "held": "<id B>", "progress": 2,
   "lock": {"action": "choke", "name": "choke", "escape_penalty": 3, "hold": {"stamina": 1}}}
]
```

- **clinch**: one per pair; every rule treats it as symmetric (`holder` is who made it: the actor of the
  `set_range: clinch` hit, the first fighter of the `range` command; nothing reads it). `while_out`: the ids of the
  pair who couldn't act *before the action that made it* (Decision 5).
- **pin**: at most one per `held` (a fighter can pin several). `has(c, "pinned")`, `mods()`, `move_block()`,
  `allow_pinned`, `target_has` / `target_not` and `band()["conditions"]` read it: `pinned` is a derived condition and
  is never stored in `conditions`. Applying `pinned` from a hit adds the pin with the actor as holder (and the clinch,
  if the pair is adjacent and not clinched yet: a pin is always inside a clinch; every shipped pinning action already
  clinches or needs one). A fixture is never pinned (as today).
- **hold**: at most one per `held`. A submission hit by A on B: if B's hold belongs to someone else it is dropped,
  then A's `progress` + 1; at `lock_at`, `lock` is filled (copied from the action, as `submission_hold` is today). The
  outcome keeps `submission_progress`; the flag `<name>:submission_locked` stays.

Order in the list is creation order; rules that iterate (scramble-up contests: "in scene order") keep iterating the
fighters in the state's order and look the relations up, so the dice are drawn in the same order as today.

*Alternatives:* three separate collections (`clinches`, `pins`, `holds`): clearer types, but every cascade touches
three lists; status keys holding ids instead of names (`pinned_by: id`): keeps the two-sheet agreement problem. A
directional clinch: no rule needs it.

### 4. One consistency rule: `prune_grapples(state)`

Run after every position change (`move_to()`, `place()`, push, fall, drag, landing, slip-away, flee, death) and by
`cleanup()`; a pure function of the state:

- a clinch whose pair isn't both alive, placed and at reach distance 1 ends;
- a pin or a hold without a clinch between its pair ends;
- a lock on a hold below `lock_at` can't happen (the lock is only written at `lock_at`).

Explicit ends call `end_grapples(state, a, b)` (all relations between the two: a slip-away, `set_range: striking`,
"has nowhere to go", an interrupt) or `release_pin(state, c)` (the pin on c and any hold on c, as today) or
`end_hold(state, c)` (knock-down, pass-out, death, someone else's submission). This replaces `relate()`'s release path,
`sync_ranges()`, `release_pin()` / `clear_hold()` as status writers, `bury()`'s and `leave_grid()`'s loops and
`_break_holds()`'s `relate()`.

### 5. "Let go once" is a property of the clinch

Today `cleanup()` ends the clinches of a fighter who can't act once, marks them `let_go`, and keeps clinches started
afterwards. V2: `cleanup()` ends every clinch with a fighter who can't act unless that fighter's id is in the clinch's
`while_out`; when a fighter can act again, `cleanup()` removes their id from every `while_out` (so going down again
ends it). A clinch made by an action records in `while_out` whichever of the pair couldn't act before the action
(`_blow_lands()`'s `out_before` already knows this for the defender), not after it, so a tackle that both clinches and
downs its target still ends at cleanup, as today. The pins and locked holds of a holder who can't act are released at
every cleanup, as today.

*Alternative:* keep `let_go` as a fighter flag in the state. It works, but it is a second fact about the clinches
that must agree with them; on the relation it can't go stale.

### 6. Setup helpers

- `set_range(state, a, b, r) -> state`: placement as today (`start_cell()`, `setup_cell()`, `APART_SETUP`), avoiding
  every placed fighter in the state (the `_PLACED` hint and `known_cells()`'s name lookup go: the state has
  everyone), then adds the clinch (`clinch`) or ends every relation between the two (`striking`, `apart`). Raises "<name>
  is dead" as today.
- `grapple(state, kind, holder, held, **fields) -> state`: adds a relation after the same checks (both placed and
  adjacent for a clinch; a clinch first for a pin or hold), for `balance.give()` and tests (replacing
  `s["pinned_by"] = ...`, `R.relate(..., "clinch")` and `st(x)["range"][...] = "clinch"`).

### 7. Outcome and status views

`band(state, c)` keeps its keys. `range` is derived and lists only the fighters within reach (`striking` or `clinch`;
absent means apart), so the summary's and the beat's `ts["range"].get(a, "apart")` read the same; `pinned_by` is the
pin's holder. The CLI's `status` and `place` print the same derived fields; `status` adds `hold`
(`{by, progress, locked}` or null) in place of `submission_by` / `submission_progress` / `submission_hold`. If #4
reshapes the outcome first, these become fields of its state snapshot; the derivation is the same.

### 8. Migration on read

`fight.state` goes from version 4 (#3's record plus the undo follow-up's `turns` and `scenario`) to version 5, the same plus
`"grapples": [...]`. One function, `migrate_grapples(raw, grid)`, runs after #3's format migration (which already
turns names into ids) wherever an old status set is read: `open_fight()` (`fight.state`), the opening state of an
older `fight.commands` log (its `range` commands replay through `set_range()` and derive on their own), the tournament
state's `status`, and `load()` / `schema` for a sheet's `starting_status`:

- a clinch for each pair where either status says `clinch` and both are alive, placed and at reach distance 1 on the
  state's map (pairs on no cells lose it);
- a pin for each `pinned_by` (with the `pinned` condition) inside such a clinch; the `pinned` condition is dropped from
  `conditions` either way;
- a hold for each `submission_by` with `submission_progress` ≥ 1 inside such a clinch, `lock` from `submission_hold`;
- `while_out` gets a fighter of the pair whose old status had `let_go` true;
- the keys `range`, `pinned_by`, `submission_by`, `submission_progress`, `submission_hold`, `let_go` are dropped.

The first save writes the new shape. A sheet's `starting_status` with the old keys loads (they are dropped and a
starting status never holds a grapple); the shipped sheets and the fixtures are rewritten without them in this change,
and `schema.Status` no longer requires `range`, `pinned_by` or `submission_progress`.

## Risks / Trade-offs

- **Hidden order dependence.** `clinchers()` and `held_by()` return lists in scene order, and scramble-up draws a
  contest per clincher. Mitigation: iterate fighters in state order and look relations up (Decision 3); the frozen AI
  snapshots and the seeded tests show any drift.
- **The AI's hypothetical cells.** `ai.at()` moves the actor with `move_to()`, which can end a clinch with a downed
  partner and release pins that today are not restored (only range entries are). On a state value `at()` is a derived
  state, so nothing leaks. That fixes a latent leak and may change a pick: if `tests/test_frozen_ai.py` moves,
  investigate first, refreeze only when the new pick is the leak's fix, and rerun the roster ratings.
- **`not_in_reach` over everyone.** Today it reads the sheet's map, equal to everyone placed only because
  `sync_ranges()` ran; derived it is everyone, always. Same in every real fight.
- **Pre-grid states lose ranges** for pairs without cells. Only states written before the grid, which also had no
  positions to resume.
- **CLI partial scenes.** The relations live in the state, so a cleanup in the CLI ends them even for sheets not
  passed (better than today's warning). Contests still need the clinchers' sheets ("more sheets needed" stays for
  scramble-up).
- **Parallel #4.** It may move `band()` into an event's state snapshot and replace flag strings; Decision 7's fields
  move with it. Whichever lands second rebases.

## Migration Plan

1. Land on `v2` after #3. 2. `migrate_grapples()` runs on every read; old files are rewritten on their first save.
3. Shipped data and fixtures rewritten in the same PR (a `.scratch/` script that drops the keys, keeping each file's
newline). No compatibility shim stays.

## Open Questions

None left.

- **CLI `status`**: Decided (2026-10-29): per fighter (`range`, `pinned_by`, `hold`), as designed; close to today's output.

## What changed in practice

Written after the implementation (`v2-fighter-ids`, `v2-named-rolls`, `v2-fight-state-value`, the undo follow-up and
`v2-typed-events` landed first, so the names are theirs).

- **Names.** The scene-level functions take `Fighter` views: `band_between(a, b, grid=None)` (the design's
  `band_between(state, a, b)` is `state_band(state, a_id, b_id)`), `grapple_scene(kind, holder, held, **fields)` and
  the state-level `grapple(state, kind, holder_id, held_id, **fields)`. More helpers than listed: `make_clinch()`,
  `add_pin()` (a hit's pin, with its clinch), `end_pin()`, `end_hold()`, `end_all_grapples()`, `end_holds_by()`,
  `clear_while_out()`, `unable()` (who can't act: what a clinch made now keeps in `while_out`), `clinch_problem()`,
  `clinch_partners()`, `pin_on()` / `pinned_by()` / `hold_on()` / `hold_lock()` / `hold_progress()`, `reach_of()`,
  `scene_statuses()`, `scene_name()`, `remove_condition()` (`pinned` takes the pin off), `drop_grapple_keys()`,
  `hold_view()`. Signatures that lost a parameter nothing reads any more: `move_to(c, cell, grid=None)`,
  `unplace_scene(c)`, `leave_grid(c)`, `enter_cell(c, cell, grid, trail, ...)`, `ai.at(actor, cell, grid=None)`.
- **The scene holds the relations.** `Scene.grapples` is a list of dicts (copied by `thaw()`, shared by `view()`);
  `copy_fighters()` forks the grapples in both its modes (the non-private fork still shares the ground and traps, so
  `why_not_scene(..., to=)` can move a copy without touching the real scene) and keeps `scene.state`, so a fork still
  sees the fighters it doesn't hold. A scene made by hand (no state behind it) doesn't judge a clinch with a fighter it
  doesn't hold. `reach_of()`, `known_cells()` and `move_block()` read the whole fight through `scene_statuses()`.
- **`while_out` is "who couldn't act at that moment".** An action takes it before `_hit_moves()`; `set_range_scene()`,
  `add_pin()` and `submit()`'s own clinch take it when they run, so `range A B clinch` on a downed B stays through the
  next cleanup (the old `let_go` mark behaved the same once B had been let go).
- **Cleanup also ends the holder's pins and locked holds** whether or not the held fighter's sheet is in the scene
  (`end_holds_by()`), and `Session.cleanup()` commits when only the grapples changed.
- **Older files.** A version-4 `fight.state` keeps its command log (like version 3 did); `state_from_record()` runs
  `migrate_grapples()` for any record without `grapples`, so the opening of an old log migrates too. An old `relate`
  log entry replays through `_op_relate()` (the clinch, or its end), `status` / `join` entries drop the old keys. A
  tournament's statuses drop them on read (`TournamentState.load()`), a starting status in `fresh_status()`.
- **A hold makes its clinch.** `submit()` adds the clinch when the pair is adjacent and has none (an action with a
  `submission` and no clinch range), since a hold lives in a clinch.
- **The AI.** `ai.at()` saves and restores the scene's grapples (no range save and restore), `held()`, `hold_cost()`,
  `trouble()` (it adds `harm_of("pinned")` as the stored `pinned` condition used to), `holder_id()`, the stall
  clock's bits and the Repeats fingerprint (`grips()`: clinch partners, pinner, holder) read relations. The caches
  keyed by a situation include the grapples (`situation_key()`) or the pin (`pushers()`, `shove_risk()`): a stale
  cache entry was the only thing that moved `tests/test_frozen_ai.py` while this was written. **No refreeze**: the
  snapshots pass untouched, and no rating rerun was needed (same draws, same picks).
- **Narration contract.** `tests/test_narration_golden.py` passes with its snapshots untouched (words and the CLI
  JSON). Its fights had to be played by the fighters of each round only (`invariants.fight()` leaves earlier rounds'
  fighters out of the scene, `conftest.only()`): the old tests relied on a range map that listed only the pairs
  somebody had related. `ev["range"]` of the states lists only fighters within reach, as designed.
- **Not as designed.** `place_by_features` and `_charge_run_up` prune with the scenario's grid instead of syncing; the
  fight screen's join needs no stale-pin fix (a joiner arrives without position or grapples); `auto_cell()` keeps its
  "out of everyone's reach when there is room" rule, now as the count of others the cell would put in reach.
- **Task 6.0 (the latent bug).** `tests/test_properties.py::test_fights_on_every_map_keep_the_invariants` found a
  locked bear hug on a victim who was down: A re-clinches a B who is down and already let go (B is in the clinch's
  `while_out`), pins and bear-hugs them; the lock closes by design (grappling spec, "Pinning and choking a downed
  opponent"). What the invariant asked for was wrong about the victim (`can_act` on both), not the engine: the holder
  must be able to act (cleanup ends their pins and locked holds every time), the victim only if they weren't out
  when the clinch was made. `check_status()` says so now, the spec's "Pins and holds live inside a clinch" has the
  clause and a scenario, and `tests/test_reclinch.py` keeps the example (bear hug on a downed fighter, then the holder
  goes down).
- **Tests.** `conftest.py` gains `grapple()`, `clinch()`, `pin()`, `end_grapples()`, `arrange()` (alias `put`: a
  status update where the old grapple keys become relations), `only()` and `saved_grapples()`. New files:
  `tests/test_grapples.py` (relations, pruning, bands), `tests/test_grapple_migration.py` (version 4 states with a
  clinch, pin, locked hold and `let_go`, a clinch the cells deny, an old sheet, a recovered tournament status, the old
  `relate` entry; the fixtures are written inline, not as files under `tests/fixtures/data/`). Tests that arranged a
  scene in place through `R.relate_scene()` / `["range"]` / `pinned_by` use the session (a `LiveFighter`'s scene is a
  read-only view: an arrangement of grapples goes through `Session.update()` or `Session.set_range()`).
- **Measurements.** pyscn on `src/`: grade B (83) on the branch, B (82) on `v2`; ruff clean.
