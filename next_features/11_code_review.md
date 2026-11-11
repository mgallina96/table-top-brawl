# 11. Code review: cleaner and faster (2026-11-11)

A review of the whole project for things that could be implemented in a cleaner or more performant way. Nothing was
changed. A session picking one of these up starts here: each item names the files, what the code does now, the
alternative, the evidence and the risk.

## How to read this

- **Verdict**: no serious performance problem. About a dozen cheap wins, a few bigger levers, and several
  structural duplications worth removing.
- **Line numbers** were taken around commit `8314b816`, then every item was re-checked against `1ee648d1`
  (2026-11-11, 68 commits later) and the line numbers refreshed where they had moved. Fixed items and fixed parts
  were removed. Other work lands all the time: search for the function name if a line is off.
- **Marks**: ✔ = confirmed a second time in the code by the session that merged the review (not "done": a ✔ item
  is still open). Everything else is one
  reviewer's reading and measurement, on the fixture data (`FIGHTS_DATA=tests/fixtures/data`), single process, on a
  shared and noisy machine (wall times ±20 to 30%). "Suspected" items were read but not measured or reproduced.
- **Refreeze**: an item says so when it would change the AI's decisions or the dice order
  (`uv run pytest tests/test_frozen_ai.py --snapshot-update`). Unless it says so, the prototype gave identical
  output.
- **The scripts and profiles** are in `.scratch/` (gitignored, so only on the machine that ran the review):
  `rev_core_*.py` (rules core), `rev_prof.py`, `rev_q.py`, `rev_exp*.py`, `rev_ab.py`, `rev_duel.prof`,
  `rev_suggest.prof` (AI), `review_perf*.py`, `review_dead.py` (presenters), `web_review_bench*.py`, `ground_*.`
  (web), `.scratch/review/` (tests). Run with `uv run python .scratch/<name>.py`.
- Most items are small work that goes straight to `main`. The ones marked **change** are big enough for an OpenSpec
  change. Delete an item when it is done, and the note when it is empty.

## 1. Do first: small changes, measured gains

| # | Change | Gain | Where |
|---|---|---|---|
| 1.1 ✔ | Cache `dice.sum_dist()`; one `D.hit_chance()` | small (the `margin_classes` half is done) | `src/fights/engine/dice.py:297` |
| 1.2 | Skip out-of-range (action, target) pairs before the legality walk | deep suggestion -12%, duels -5% | `src/fights/engine/ai.py:1638-1693`, `:2747-2755` |
| 1.3 | Share the potential cache with the probe playouts | deep suggestion -4.5% | `src/fights/engine/ai.py:4961-4995` |
| 1.4 | Split or trim `test_the_same_pictures` | 78 s of a 164 s selection run | `tests/test_shipped_data.py:632-647` |
| 1.5 | One seed or a sample in the per-seed and per-sheet tests | 150 to 200 worker-seconds | `tests/test_ai_crowd.py:148`, `tests/test_rating.py:56-69`, `tests/test_steps.py:357-380` |
| 1.6 | Build the web view once per frame, memoise the map's cells | about two thirds of `frame()` | `src/fights/web/host.py:703-741`, `src/fights/web/tree.py:428`, `src/fights/web/spans.py:201` |
| 1.7 ✔ | Make live status edits use the replay's function | a live state that equals its replay | `src/fights/engine/session.py:631`, `:641`, `:906`, `:912` |

1.1 to 1.3 plus a small `potential()` memo measured -27.5% CPU together on a deep suggestion, with identical
suggestions and duel results (the `margin_classes` cache, about half of that, has landed: `76346af5`).

### 1.1 The rest of the pure dice functions ✔

- **Done**: `margin_classes` is `@cache`d and returns a tuple (`dice.py:313`).
- **Now**: `sum_dist("2d6")` (`dice.py:297`, about 6.4 µs) isn't cached; the callers include `steps/base.py:25`
  (`dice_dist`).
- **Do**: `functools.cache` on `sum_dist`.
- **Also**: the hit chance `sum(n for low, n, _ in D.margin_classes(diff, ()) if low > 0) / D.PAIRS` is written
  out at `ai.py:293` (inside `hit_chance()`), `expect.py:421`, `present/fight/turn.py:523`, and again as
  `balance.margins()` / `odds()` (`balance.py:2647`, `:2665`, as `sum(m > 0 for m in ms) / 100`): one
  `D.hit_chance(diff)`.
- **Risk**: none. Pure, no dice drawn, no refreeze.

### 1.2 Range before legality in `options()`

- **Now**: for every candidate cell, `fits` calls `R.band_between(actor, t2)` once per (action, target); then
  `options()` calls `legal()` -> `why_not_scene` -> `why_not_free` for every (action, target, compel target,
  object). Each builds an `S.Check`, rebuilds `set(env) | set(grid tags)`, runs the "own" stage, and only then fails
  on `band not in a["range"]`.
- **Evidence**: of 235k non-free `legal()` calls, 135k (57%) return "wrong range" and 62k are legal.
  `band_between` is called 258k times from the `fits` generator alone (3.7 s cumulative under the profiler).
- **Do**: compute the band once per (cell, target). In `fits`, test the set of bands against `a["range"]`. In
  `options()`, skip `(a, t)` when the band is not in `a.get("range", R.RANGES)` before calling `legal`. This is
  exact: a band outside the action's range is always refused by `_range_problem` (`resolve.py`) or an
  earlier stage.
- **Also**: `compel_worth_of` (`ai.py:945`, the call at `:957`) calls `options(..., free=True)` with no `usable()`
  prefilter and no `skip_base`, so `base_problem` is redone per target; `_moves` already does it right.
- **Risk**: low. No decision or dice change.

### 1.3 The probe playouts share nothing

- **Now**: `_near_sampled` (`ai.py:4961`) runs `lookahead(ranked[0], ..., runs=1, ...)` (about `:4986`) and its
  `depth=` twin (about `:4991`) without `cache=` or `before=`. Each recomputes `evaluate()` of the untouched scene
  (a `potential()` per fighter); then `play_out` (`ai.py:4618`) makes its own `cache = {}` (`:4657`) and computes
  it a third time.
- **Evidence**: 16 probe calls are 8.6 s of 56 s profiled (15%); 32 of the 218 `evaluate` calls run with no cache.
- **Do**: create the potential cache in `suggest_near` and pass it to the probes and `play_out`, and/or pass
  `before`. The probe's own result is thrown away although it is run 0 of `ranked[0]` when scene and depth match:
  reusing it is a further saving, not prototyped.
- **Risk**: `_WORK` counts `value()` calls, so the second probe's `per_run` shrinks and the `MAX_UNITS` cut can
  move in pruned FIGHT scenes. Output was identical on the test workload; the frozen cases use `DUEL`, which never
  reaches this code.

### 1.4 `test_the_same_pictures`

- **Now**: one `tui_fight` test runs `docs/manual/screenshots.py` in a fresh interpreter for 15 recipes and
  compares them with the committed SVGs.
- **Evidence**: 39 s at `-n 4`, 78 s at 16 workers: 47% of the last full selection's wall (164.6 s), and xdist
  can't split it. Its `timeout=900` (`:642`) is dead (pytest-timeout is 120 s and the test has no
  `@pytest.mark.timeout`), so at about 1.5 times today's loaded time it gets killed. It also reads shipped `data/`,
  so a content edit that changes a shot fails the suite.
- **Do**: parametrize into 3 or 4 chunks so workers share it; or keep 2 or 3 shots (one menu, one fight, one
  dialog) in the selection and mark the rest `slow`. `tests/test_manual.py:454` already proves the script hasn't
  rotted.

### 1.5 Tests that repeat a property per seed or per sheet

- `tests/test_ai_crowd.py:148`: `parametrize("seed", [1, 2, 3, *slow 4..8])`, 13.6 to 17.2 s each (31 to 41 s
  loaded). Keep one seed in the core.
- `tests/test_steps.py:357-380` (`test_expected_damage_matches_the_simulation`): one test loops over every fixture
  action with `B.simulate(a, sc, 1500)` and `approx(abs=0.45)`; 23 s. The engine has exact enumeration
  (`D.explore(lambda dice: R.resolve(state, command, dice))`, used at `tests/test_branches.py:30`): summing chance
  times damage over the branches would be deterministic and need no tolerance (suspected under a second, not
  measured). Fallback: parametrize per action.
- `tests/test_rating.py:56-69`: `test_every_sheet_rates` and `test_every_creature_rates`, 26 cases at
  `RT.rate(..., n=6)`, 3.5 to 4.9 s each. Use `conftest.sample(..., full)`, the rest under `--full`. Also
  `test_a_given_pool_counts` (`:132`, two `n=20` ratings, 17 s), `test_monsters_get_a_number` (`:156`, 10.6 s) and
  `test_jobs_give_the_same_rating` (`:168`, 9.3 s) could take a smaller `n` or `slow`.

### 1.6 The web host rebuilds and re-serialises the whole view on every update

- **Now**: `frame()` does `trees = [self.serializer.screen(p) for p, _ in shown]`, which calls `presenter.view()`;
  `motion_messages()` then calls `K.walk(self.presenter.view())` again. `FightPresenter.view()` isn't cached.
  `map_cells()` re-cuts the whole map `Text` every frame (unlike `tree.text()` it has no cache).
- **Evidence** (fight screen, layers on):

  | Screen | Map cells | `frame()`, nothing changed | `view()` per call | `map_cells()` | Map cursor move |
  |---|---|---|---|---|---|
  | alley 160x45 | 384 | 3.4 to 3.7 ms | 0.9 to 1.1 ms | 1.0 to 1.2 ms | 8.4 ms |
  | warehouse 160x45 | 850 | 5.4 ms | 1.35 ms | 2.2 ms | 12.1 ms |
  | warehouse 320x90 | 2000 | 14 to 19 ms | 3.5 to 5.1 ms | 6.0 to 7.1 ms | 59 ms |

  The roadmap's budget is 16.7 ms key to paint. The diff (0.05 to 0.07 ms) and the patches (250 to 380 bytes) are
  fine: the rebuild is the cost. `handle()` runs on the event loop, so it blocks every other tab in LAN play. In
  `spans.cells()`, `Style.meta` was read three times per chunk (about 37% of `cells()`); since SOLID, TOP and
  LIQUID it is six times (`spans.py:217-222`), and `flags_of()` (`:196`) runs per cell. `map_cells()` is also called
  per motion frame (`host.py:749`).
- **Do**:
  1. Build the view once per frame and pass it on (`Serializer.screen(p, view)` already takes one;
     `motion_messages()` can take the same view).
  2. Memoise `map_cells` on the map text (a content key `(plain, tuple(spans))` hashed in under 0.01 ms), or cache
     `view()` in `FightPresenter` with a `touch()` as `EditorPresenter` does (`present/editor/presenter.py:1529-1576`).
  3. A `@cache`d per-style `(fg, bg, flags)` lookup in `spans.cells()` that covers the meta flags.
- **Related** (presenter side): `FightPresenter.view()` runs 2 to 3 times per key at 0.67 to 1.25 ms; with layers
  on each view re-runs `Board.map_layers()` (`present/fight/screen.py:474`) and `previews()` (`board.py:613`) runs
  3 times per key (from `map_layers` `:377`, `_map_grid` `:458`, `map_marks` `:611`). `FightPresenter.focused_component()`
  (`screen.py:394-410`) rebuilds by hand a second copy of what `view()` builds, to avoid the rebuild: a cached view
  lets it go. Other `view()` callers: `host.py:850`, `:540/592/597/627/628/662/674`, `Presenter.size_ids()`
  (`present/presenter.py:359`).
- **Risk**: low for 1 and 3. For the cache, a presenter mutated outside `handle()` shows a stale view (the editor
  documents the same pitfall).

### 1.7 Live and replay differ for status edits ✔

- **Now**: `Session.set_status()` and `trade()` commit `copy_status(status)`. Their replays, `_op_status` and
  `_op_trade`, apply `R.drop_grapple_keys(...)`. A status carrying a legacy key or a stored `pinned` condition
  gives a live state that differs from its own replay, undo or fork.
- **More of the same**: every session operation is written twice, the live method and its `OPS` entry: `_play()`
  `:505-507` vs `_op_act` `:881-883`; `upkeep()` `:533-534` vs `_op_upkeep` `:887-888`; `leave()` `:622-625` vs the
  `OPS["leave"]` lambda `:952-954`; `set_sides` / `set_env` / `set_ground` / `place` / `set_range` vs their entries.
- **Do**: each method builds its entry and gets the new state from the function replay uses
  (`new = OPS[entry["op"]](self.state, entry, rec)`): live equals replay by construction, about 40 lines go.
  Entries must stay byte-identical.
- **Smaller, same file**: the header is built three ways (`_header()` `:462`, the `sheets` override in
  `_write_log_line` `:476`, by hand in `_rewrite_log` `:784`); `_catch_up()` appends to `session.history` at
  `:1062` and unconditionally clears it at `:1065` (the append is dead).

## 2. Possible bugs found on the way

- **CI skips all 44 `web` tests silently**: `.github/workflows/tests.yml` runs `uv sync --locked` (`:47`, `:108`,
  `:131`) then pytest (`:56`, `:112`) with no `playwright install chromium`, and the fixtures `pytest.skip` when
  the launch fails (`tests/test_web_client.py:198-200`). Add `uv run playwright install --with-deps chromium`
  (cached), or make a skip fail when `CI` is set. The comments at lines 31 and 65 ("the full suite takes 18 min
  today") are stale too.
- **Web sessions leak** (read, not reproduced; `src/fights/web/host.py:950-958` `Sessions.get`, `:216` `tabs`,
  `:463` `used`, `src/fights/web/server.py:143`, `:162-163`):
  - idle sessions are only deleted from `by_id`, and only when another hello arrives; their `call_later` timers
    are never cancelled, so an auto-playing fight or tournament in a dropped session keeps running, unreachable;
  - `used` is only bumped by `handle()`, so a tab left watching an unattended tournament for an hour can be
    dropped while connected;
  - a duplicated browser tab copies `sessionStorage`, so two sockets share one `Session`: the second overwrites
    `session.send`, and both are diffed against the single `Sent`, so each misses the other's changes.
  - **Do**: a `Session.close()` that cancels timers and holds, called on drop; skip sessions with `tabs > 0`; sweep
    on the `ChronicleWatch` tick; refuse or fork a second socket, or keep `Sent` per socket.
- **AI per-suggestion state in module globals** (suspected hazard): `ai.py:159` (`_PERCHES`), `:255` (`_WORK`),
  `:256` (`_MARCH`), `:641` (`_CACHE`), `:1336-1337` (`_NEUTRAL_STYLES`, `_PLAYING_AS`), `expect.py:115`
  (`_CACHE`). `suggest()` runs in worker threads (the fight screen's `think()`, the editor's workers, one program
  per browser tab). Two overlapping suggestions would share the work counter (budget cuts stop being
  deterministic), and a rating thread's `neutral_styles()` would make a concurrently thinking fighter play
  neutral. Not verified that two threads overlap today. **Do**: one context object in a single `ContextVar` (the
  attitudes already use one) or passed in `Look`. Touches about 40 functions.
- **`can_comply()`** (`resolve.py:5737`) takes no `sides` and passes `sides=None` to `movement_problem` (`:5754`)
  where real legality passes the fight's `sides` (`_late_problem`, `:5455`): with side overrides, "stuck" may be
  judged with a different zone of control. Its caller at `:5792` passes no grid either. Suspected.
- **`compel_worth_of`** (`ai.py:957-958`) calls `options()` and `value()` without `grid=` and with `env=set()`, so
  the compelled defender's options are judged on the default arena, not the fight's map. Suspected; fixing it
  changes decisions (refreeze).
- **A real undefined name**: `tests/test_editor_records.py:364` (`-> "Path"` with `Path` never imported).

## 3. Bigger performance levers

### 3.1 `potential()` is 54% of a deep suggestion and its cache misses 70% (refreeze)

- **Where**: `ai.py:3531` (`potential`), `:3587` (`situation_key`), `:3597` (`evaluate`).
- **Now**: every playout run ends with `evaluate()`, which wants `potential(c)` for each fighter of the view: a
  full `moves()` (17.6 ms profiled) plus an un-memoised `value()` per move. The cache key is the `repr` of every
  fighter's whole status plus ground and grapples, so one hit point on anyone invalidates everybody's entry.
- **Evidence**: 931 computed of 1324 asked; 31 s of 56 s profiled.
- **Do**: key each fighter's potential on what it reads (own status, everyone's cells, the statuses of the foes it
  can reach); or skip the `then` variants and the `rough()` scoring of every near cell before the `[:cells]` cut
  (`ai.py:2364`) when called from `potential`. Not prototyped. Up to about 2x on FIGHT suggestions if the hit rate
  went from 30% to about 80%.
- **Decision-neutral part**: a `memo={}` passed to `value()` in `potential` (2208 of 22287 calls are exact
  duplicates): within noise, low value.

### 3.2 The web client's ground layer (mostly done)

- **Done** (gpu-mosaic, `d3eb1016`, `3f5b71b4`): settled clusters are rastered once and cached as images, young
  ones re-rastered at most every 80 ms (`YOUNG_FRAME_MS`); while marks are young only the changed cells repaint
  (`repaintSome()`); the five effects coalesce into one paint per microtask (`invalidate()`, boxes from
  `dirty.ts`).
- **Left**, in `web/client/src/kit/Map.svelte` and `ground.ts`:
  - `compose()` (`Map.svelte:137-167`, from `paintBoxes()` `:209-216`) always runs `ground.compose()`,
    `drawPaths` and `drawFigures`, even when only paths or figures changed: a dirty flag per layer.
    `Ground.compose()` (`ground.ts:732-815`) still clears both full-size canvases (`:736-739`) and blits every
    cluster each time.
  - The `?? []` / `?? {}` deriveds (`Map.svelte:48-77`) make fresh values on every `set` (`box.n` is copied per
    `set`, `store.svelte.ts:86`): for a map without layers (the editor's) `iconShapes` and `baselines` change on
    a hover `tip`, and the effect at `:460-463` calls `invalidate(null)`, a whole-map repaint (once per update
    now). **Do**: module-level `EMPTY` constants.
  - `drawFigures()` (`web/client/src/icons.ts:333`, `make(fw, fh)` at `:361`, `:363`) allocates two canvases per
    figure per paint and re-rasterises the rim, now on every partial paint too (each 80 ms young-mark step);
    cache the rim canvas beside the mosaic.

### 3.3 Test selection barely selects (**change**-sized if done fully)

- **Where**: `tests/select.py:60-164` (`RULES`), `:175-181` (`groups_of`).
- **Now**: 5,845 tests; `tui_fight` 77, `tui_editor` 25, `slow` 25, `web` 44; the core (5,718) is 98% of the suite. Of 197
  `src/` files, 91 select `tui_fight`, 30 `tui_editor`, 76 both, none neither: every code change runs at least
  5,548 tests, and the 90 rules only decide whether 23 or 77 more join. A docs-only, data-only or openspec-only
  change runs the whole core, about 2.8 min (`tests/test_select.py:31,48` assert exactly that).
- **Do**, cheapest first:
  1. Path classes for non-code changes: `docs/**`, `openspec/**`, `CLAUDE.md`, `.claude/**` run `test_docs.py`,
     `test_manual.py`, `test_layout.py`; `data/**` runs `test_shipped_data.py` plus `test_manual.py`;
     `web/client/**` runs the `web` marker. About 20 lines plus tests; 2.8 min down to about 20 s.
  2. Derive the 35 per-test-file rules from the markers (`test_select.py:158` already checks the hand-kept list
     against them).
  3. With 100 marked tests left, consider keeping `tui_editor` as the one selectable group and folding
     `tui_fight` minus the pictures test into the core.

### 3.4 Other test time

- **Three "counts" files** spawn about ten `pytest --collect-only` subprocesses to hold finished-migration tables
  (`tests/test_editor_counts.py:26-41`, `:93-96`, `tests/test_fight_counts.py:56-75`,
  `tests/test_world_counts.py:43-60`; the tables are `docs/dev/testing.md:141-371`): 23 s at `-n 4`, one took 25.5 s
  loaded. Retire them with the tables; the live invariant is already checked without a subprocess by
  `tests/test_select.py:150-170` (`_files_marked`, `test_the_fight_test_files_are_the_marked_ones` `:161`).
- **The Chromium fixture is copied eight times**, seven function-scoped: `tests/test_web_client.py:192` is
  `scope="module"`; `test_web_editor.py:172`, `test_web_fight.py:515`, `test_web_mapview.py:313`,
  `test_web_replay.py:386`, `test_web_shell.py:521`, `test_editor_scenarios_web.py:286`,
  `test_kit_scenarios.py:84` are not (`docs/dev/testing.md:22` says each file shares one browser). 0.5 s of setup
  per test, and four of the 15 slowest entries under load are Chromium teardowns (16 to 26 s). **Do**: one
  session-scoped fixture plus `poll` and `field_focused` in `tests/web_browser.py` (`poll()` is duplicated at
  `test_web_client.py:213` and `test_web_fight.py:533`).
- **The 23 `tui_editor` tests** cost 4 to 8 s each, mostly EditorApp start-up (`tests/test_editor_adapter.py` 12
  tests, 55.7 s; `tests/test_editor_folders.py` 7 tests, 33.2 s). The folder tests look like presenter logic that
  could move onto `editor_harness.editor_app()` (0.55 s a test); not checked what in them needs Textual.
- **Real waits in the core**: `tests/test_select.py:252-259` waits the full 8 s (2 s proves the same kill);
  `tests/test_web_mapview.py` uses bare `page.wait_for_timeout(300..1000)` at `:616-655`, `:848-864`,
  `:1045-1066` (13 calls, more than 6 s), and there are more in `test_kit_scenarios.py:128`,
  `test_web_shell.py:536`, `test_web_client.py:346`, `:403`, `:620` (`test_layout.py:237` only polices
  `pilot.pause`).
- **Every commit rewrites `fight.state`** (`session.py:443-455`, `:480-490`, `:577-579`): 9.4 ms per turn on disk
  against 0.5 ms in memory; a fight-screen turn is three commits and `say` passes the state unchanged. The log is
  already the source of truth and `_catch_up` handles a lagging state, so `_append` could write only the log line
  and defer the state to turn boundaries, or at least skip it when `new is self.state`. Every test opens a disk
  session, so this may matter for the budget (suite impact not measured).

### 3.5 `balance.analyze()` samples what `expect` gives exactly

- **Where**: `balance.py:2671` (`simulate`), `:2734` (`analyze`), `:2822` (`peers`).
- **Now**: 2000 `R.resolve()` per action (600 per peer). `jab` takes 0.20 s CPU, its 11 peers 0.70 s;
  `X.expect(sc["state"], scenario_command(a, sc))` gives the exact figure in under 1 ms (mean damage 1.795 against
  the simulated 1.7915).
- **Do**: take hit/crit, average damage and condition chances from `Expectation`; keep the sampling only for what
  has no fact (narration flags, `down`, `max_damage`). The editor's figures change in the second decimal, so tests
  pinning them move. No AI decision involved.

### 3.6 The reach search is re-run on unchanged situations

- **Where**: `resolve.py:3363` `reachable()` to `:3648` `_search()`. Repeat callers: `steps/place.py:218-229`
  `_movement_check()` -> `default_destination()` (`resolve.py:4072`) -> `move_cells()` (`:4034`), once per (dash
  or disengage action x target) though the search doesn't depend on the target; `reach_problem()` (`:3979`) then
  `then_problem()` (`:4169`) -> `then_budget()` (`:4121`); `_then_way_problem()` (`:4221`); `move_path`
  (`:3405`), `then_cells` (`:4233`).
- **Evidence**: 72% repeats when listing options and playing (2,476 searches, 697 distinct), 79% under
  `AI.suggest`. One search costs 90 to 380 µs. Upper bound: about 3.7% of a suggestion, about 20% of an option
  listing.
- **Do**: a small LRU beside `_PATHS`, keyed by the grid, the mover's cell, speed and move-block inputs, each other
  fighter's cells / can_act / fixed / side, `ignore`, `zoc`, `paths` and the trap key (`docs/dev/grid.md` warns the
  key must include grapples and trap state). Lighter: a memo dict on scenes made by `FightState.view()`, which are
  read-only by contract.
- **Same memo fits**: `can_comply()` (`resolve.py:5737`), which `compelled_block()` (`:5767`) recomputes for every
  non-obeying option; `known_enter_cells()` (`:6406`), rebuilt on every search (`trap_key()` at `:7464` is its
  cache key already).
- **Risk**: no dice change, but a wrong key moves the AI snapshots.

### 3.7 Smaller ones

- **`place_score()`** (`ai.py:1986`, called at `:2708` and `:2761`) recomputes `exposure`, `hazard` and
  `pushers` / `shove_exposure` (cell-only) and `R.flank_ally` (cell and target) for every option of the cell:
  60,361 calls, 6.4% of a deep suggestion. Compute the cell base once per cell, keeping the addition order so the
  floats don't move. About 3%.
- **`Compel.describe()` / `expected()`** (`steps/mind.py:37`, `:59`) build a throwaway action for `Q.compel(...)`,
  which stores each in `_PLANS` (`steps/query.py:184-213`). At `PLANS_MAX = 20000` the whole cache is cleared,
  about every 20 suggestions. **Do**: split out `Q.compel_spec(step_dict)`. Separately, `Submission` rebuilds
  `Q.submission()`'s defaults inline at `steps/holds.py:32`, `:56` (`query.py:494`). `Q.uses(a)` (`query.py:552`)
  rebuilds a
  frozenset with a lazy import on every `takes_item()` (79,760 calls per 10 suggestions): put it in `Q.notes(a)`.
- **`thaw()`** (`state.py:105-132`, `:445-461`) deep-copies ground objects, grapples and the nested status fields
  the rules already never mutate in place: 16 to 19% of a step. One-level copies take 10 to 24 µs against 54 to
  107. Low payoff (the AI thaws rarely); a missed in-place write would corrupt the input state
  (`tests/invariants.check_input_unchanged` is the net). Known in-place writes: `forget_target()`
  (`resolve.py:5730`), `rel["progress"]` / `rel["lock"]` / `g["while_out"]`, `place_pool()`. ai / world / peace /
  trade not audited.
- **A dialog pushed or popped, and every resize step, sends the whole view** (`web/host.py:708`, `:871`: the key
  includes `self.size`; `onResize` in `web/client/src/App.svelte:224-232` has no debounce): 22 to 87 KB, and the client rebuilds every
  node and the map's canvas with its glyph caches. **Do**: drop `size` from the key (a resize becomes `set`s);
  diff the screens whose presenter persists and send push/pop ops; `separators=(",", ":")` in `server.py:146`,
  `:174` (11% smaller for free).
- **Timers always flush a frame**, even an empty one (`web/host.py:333-337`, `:427-436`, `frame()` `:724-728`): the icon preview's
  0.25 s watch timer sends `{"type": "patch", "ops": [], "focus": null}` forever. Don't send a patch with no ops,
  the same focus and the same toasts.
- **The world chronicle** (`world.py:1712-1735`, `:1747`, `:1798-1802`, `:918`; `present/world/screen.py:354-363`):
  `refresh()` reads and parses the whole log on the poll timer and before every command; one command costs three
  full `copy.deepcopy(state)`. Stat the log first or read past the known offset; reuse the state `arc_facts`
  produced. `Chronicle.pace()` (`:1807-1815`) parses every living fighter's sheet twice per call
  (`tournament.py:441-449`), from both `reach()` and the header on every draw: cache `{fid: (path, mtime, sheet)}`.
  Cheap today, quadratic over a long campaign.
- **The editor** rebuilds and re-serialises its whole tree on every event (`build_view()` `:1590`, 3.4 ms; `tree()`
  1.1 ms plus 1.2 ms to serialise 328 nodes), even while the tree is hidden: memoise as `tabs_cached` does
  (`present/editor/presenter.py:1648`). Only if the roster grows.
- **The map goes cells -> Rich `Text` -> split/join -> cells again** (`present/map/draw.py:313-459`,
  `present/fight/screen.py:498-509`, `web/spans.py:193-222`): about 2.8 ms of a 7.5 ms map key is conversion. Have
  `map_text` return a cell grid. High effort (the draw tests compare `Text`): after the cutover.
- **CodeMirror** is statically imported (`web/client/src/code.ts:6-8`) into the one 409 KB chunk: a dynamic
  `import()` would split it. Negligible on localhost.

## 4. Cleanliness

### 4.1 The editor's forms (**change**-sized)

- **Record verbs copied across five forms**: New / Copy / add / Delete / drop / apply_json at
  `present/editor/tnform.py:528-600`, `cpform.py:655-728`, `wdform.py:1903-1977`, `scnform.py:1451-1540`,
  `mapform.py:1447-1540`; a variant in `tileform.py:754`, `:924-990`. `name_taken()` / `check_new()` are four
  copies differing in one noun (`tournaments.py:317-329`, `campaigns.py:254-267`, `worlds.py:341-354`,
  `scenarios.py:914-927`), with near-copies in `mapform.py:1431`, `tileform.py:920`, `objects.py:161`. The edit
  pipeline (deepcopy, change, compare, snapshot, restore, dirty, show_json) is at `tnform.py:242-273`,
  `cpform.py:325-346`, `wdform.py:953-971`, `tileform.py:657`, and three times in `scnform.py` (`creature_changed`
  `:967`, `add_entry` `:1222`, `add_wave_fighter` `:1242`).
  **Do**: put them on `FormArea` (`present/editor/area.py`), driven by class data, with an `after_edit()` hook.
  About 350 to 400 lines.
- **Three forms bypass `FormArea`**: `MapArea` (`mapform.py:153`), `TilesetArea` (`tileform.py:161`),
  `ScenarioArea` (`scnform.py:174`). So `present/editor/presenter.py` carries about 18 one-line forwarders
  (`:685-755`) and special cases for timers and workers (`:991`, `:1065`, `:1082`), after save (`:1443-1459`) and on
  tree open (`:482`). **Do**: make them subclasses with a `PREFIX` and loop over `self.areas.values()`. About 120 lines.
  The record half of `EditorPresenter` (150 methods; `:631-950`, `:1137-1382`) could become a `RecordArea`: the
  same change, larger.
- **Each form defines its own field helpers** (`text` / `field` / `choice` / `line` / `button` / `tick` /
  `forget`): `cpform.py:132-188`, `wdform.py:404-412`, `:491-537`, `tnform.py:107-162`, `scnform.py:388-420`,
  `mapform.py:543-574`, `tileform.py:453-467`. Put them on `FormArea` next to `editor/forms.py:152-210`. About 130
  lines.

### 4.2 Presenters

- **113 `self.ctx is None` guards**, 41 of them `if self.ctx is not None: self.ctx.pop(...)` (`fight/screens.py:146-149`,
  `world/trade.py:292-295`, `world/dm.py:206-209`, `editor/pick.py:61-64`, `saves.py:172`, `:238`). **Do**:
  `Presenter.pop()`, `push()`, `set_timer()`, `cancel()`, `run_worker()` with the guard inside, or a no-op default
  context; a shared `action_cancel` then removes most per-dialog copies.
- **Bespoke dialogs duplicate generic ones**: four list pickers of about 28 lines each (`world/screens.py:64-93`
  `Tend`, `world/trade.py:266-295` `PartnerPick`, `world/dm.py:169-209` `DMMenu`, `editor/pick.py:26-64`); and
  `NewMapPresenter` (`mapform.py:1563`) and `NewScenarioPresenter` (`scnform.py:1565`) re-implement
  `AskPresenter` (`editor/presenter.py:1957`). The New dialogs' layout differs slightly, so the manual's screenshots would move.
- **Run-fight setup builders**: `tournament.py:797-828` and `campaign.py:631-657` share about 22 lines;
  `tournament.py:750-785`, `campaign.py:592-628` and `fight/setup.py:705-748` build the same `FightSetup`. A new
  field is added in five places today.
- **`FightLogic` has one subclass**: `fight/logic.py:1693-1765` is 19 `NotImplementedError` stubs that
  `fight/screen.py:130-225` implements; `fight/parts.py` keeps widget-shaped objects (`LogPart.write(text,
  scroll_end)`, `MapPart.__getattr__/__setattr__`, `StaticPart.update()`). Merge after the cutover.
- **`present/map/draw.py`** is 2,683 lines in eight sections (cells, stains/fog/light, levels, overlays, legend,
  animation, callouts, `Viewport`, overview); `map_text()` (`:313`) takes 24 keyword arguments, partly packed
  into anonymous tuples read by index (`ctx.spots[4]` at `:671`, `:693`; `_Cells` `:610` is a NamedTuple whose
  `picks` / `spots` / `look` are bare tuples). Split by section with re-exports; make the tuples
  NamedTuples.
- **Knobs the cutover leaves behind** (suspected, grep only): `markup_titles` (`fight/screen.py:385`),
  `INLINE_STYLES`, `REDRAW_ON_FOCUS`, `MapState.whole_motion`, `EditorPresenter.host`
  (`editor/presenter.py:234`). None is read by `web/` (`whole_motion` is read by `fight/screen.py:519`, the rest
  only by `fight.py` and `ui/presenter_host.py`). `openspec/changes/v3-cutover/tasks.md:68` still lists
  `FightPresenter.HOOKS`, `StepFight.HOOKS` and `FIGHT_STATE`, which no longer exist.

### 4.3 The rules core

- **`resolve.py` is 8,807 lines** (`docs/dev/architecture.md` says about 6,900). Blocks with no rule in them that
  could move behind the facade (the module `__getattr__` at `:8800` already does it for `expect`): the CLI
  (`:8096-8797`, about 700 lines), "places in words" (`:7457-7858`, about 400 lines), files / pools / objects /
  creatures with the pre-V2 migration helpers (`:177-1342`, `migrate_status` `:378`, `migrate_grapples` `:1879`,
  pairing with `session.py:226-350`). `describe_move()` runs inside every `resolve_scene()` (`:6652`, called at
  `:6721`, `:6745`), playouts included: 7.7% of a step.
- **Verbatim duplicates**:
  - `flank_ally` (`resolve.py:4736`) and `flanker_at` (`:7658`);
  - `resolve()` (`:7963`) and `step()` (`:7983`), 15 lines repeated;
  - "index by identity, else by equality" three times (`resolve.py:1270` `pack_slot`, `:7925` `item_slot`,
    `steps/objects.py:216` `_worn_slot`);
  - the check-roll boilerplate at about 11 sites (`resolve.py:1226`, `:4653`, `:5940`, `:6021`, `:6218`, `:6263`,
    `:6279`, `:6480`; `steps/objects.py:362`, `:617`; `steps/harm.py:248`): one `check(c, roll_name, stat, dc,
    dice, *, wet=False, extra=())` returning `(Roll, ok)`, keeping roll and event order;
  - its AI-side formula four times (`resolve.py:1248` `gear_through`, `steps/objects.py:605`, `steps/harm.py:274`
    without the wet term, `expect.py:186`);
  - the trap-state snapshot four times (`state.py:453`, `resolve.py:1363`, `:6695`, `:6845`).
- **Mirrored `Self*` / `Target*` predicates** in `steps/requires.py`: `SelfType` / `TargetType` (`:127`, `:411`),
  `Tags` (`:147`, `:431`), `Size` (`:169`, `:453`), `Has` (`:218`, `:520`), `Not` (`:238`, `:540`), `Near` (`:396`,
  `:505`). One class per kind with a `who` parameter; the reason strings must stay identical. About 150 lines.
- **Docstrings with the summary repeated** as the first sentence of the body (a D205-style fix): 62 in
  `resolve.py`, 236 across `src/fights` (`.scratch/rev_core_doc.py` counts them). Mechanical.
- Not findings: the `_big_*` searches (deliberate), and `_bfs` beside `_cheapest_first` (measured: the fast path
  earns its place).

### 4.4 The AI and the rest of the engine

- **Sampled and exact playouts are near-copies**: `play_out` (`ai.py:4618`) vs `play_out_exact` (`:4543`);
  `_mark_ties` (`:4730`) vs `_mark_exact_ties` (`:4606`); `_near_sampled` (`:4961`) vs `_near_exact` (`:4907`).
  "Resolve this move" is unpacked at `:3707`, `:4079`, `:4183`; the `value(m.action, actor, m.target, ...)`
  unpacking at `:3479`, `:3569`, `:4458`, `:4781` and `tests/bench_rating.py:75`. The exact machinery (plus
  `_near_exact`, `_cut_exact` `:5132`, `DEPTH_COST` `:5120`, about 600 lines) is reached only with `Budget.exact`
  (`:4647`, `:5088`), from the benches: it could be its own module. **Do**: `value_of(move, ...)`,
  `resolve_move(...)`, one `play_out` with a strategy.
- **Tuning constants**: `-20.0` written out at `ai.py:4100`, `:4202` although `FLEE_AGAINST` exists (`:708`);
  unnamed tunings at about `:933`, `:1628-1636`, about `:3528`; constants spread over several places; fixed
  switches with dead branches (`WIDE = 1` `:182`, `THEN_PER_ACTION` `:136`). `SCENERY = True` (`:191`) is
  deliberate: its comment says it is kept so the strength gate can set it with `--param`.
- **`balance.py`** is 3,138 lines, of which `:76-2301` is content lint; the rating imports it only for
  `baseline()` / `fighter()`. Split into lint, simulation fixtures and action analysis.
- **Load and save plumbing**: `_read()` four times (`tournament.py:89`, `campaign.py:75`, `world.py:273`,
  `balance.py:2906`), inline `json.loads(...read_text)` in `balance.py` (`:127`, `:306`, `:1128`, `:1290`,
  `:1697`, `:1912`), and `_read_json` in `filenames.py:345` and `session.py:218`; the atomic write (mkstemp, dump,
  replace) eight times in `src/fights` (`session.py:483`, `filenames.py:308`, `tournament.py:416`,
  `world.py:1697`, `:2170`, `present/editor/docs.py:368`, `present/fight/log.py:125`, `present/fight/logic.py:297`). One `read_json(path, what)`
  and one `write_atomic(path, text)`.

### 4.5 The web

- **`host.py`'s motion post-processing** (`:730-863`) emits ops from the diff, then searches and deletes them with
  four copies of the same loop (`:793-797`, `:817-820`, `:838-841`, and `moving_paths()` `:860-863` from
  gpu-mosaic). **Do**: its own module with one
  `take_field(ops, id, name)`; better, overwrite the held fields in the new tree before diffing.
  `tests/test_web_mapview.py` covers it.
- **Three callers assemble the same `map_text(...)` + `ground_layers(...)` pair** (`web/replay.py:273`, `:415`;
  `web/iconlab.py:471`, `:486`; `present/fight/board.py:366`, `:443`), each repeating the layers contract
  that `docs/dev/web.md` records as a pitfall. One helper in `present/map` returning `(text, layers)`.
  `Replay.log_text()` (`replay.py:293-304`, `:488-496`) hand-wraps its log with Rich at a guessed width: `K.Log`
  does it. `_pane()`, `DEFAULT_SIZE` and `TILESET` are defined two and three times.
- **The protocol is hand-mirrored and untyped on the client**: `Node` is `{k, id, ..., [field: string]: unknown}`
  so every component casts; `MapLayers` (`web/client/src/protocol.ts:135-147`) is unused; `PROTOCOL`
  (`:149`) is never sent; the cell flag bits (now with SOLID, TOP, WATER, LAVA), `DIM_FACTOR` and `FIRE_MS` are
  mirrored with no test holding them equal (`web/spans.py:35-52` vs `grid.ts:12-16`, `colour.ts:9`;
  `present/map/draw.py:1728` vs `fire.ts:32`).
  Minimum: a discriminated union per kind and one test on the constants. Better: generate them, as `theme.py` does
  for colours.
- **Kit components** repeat the block-cursor ink in six files (`OptionList.svelte:24-33`, `Tree.svelte:20-25`,
  `Select.svelte:42-45`, `Tabs.svelte:23`, `:36`, `Checkbox.svelte:29-33`, `Collapsible.svelte:20`) and the same
  preamble in all 14; `spanCss` re-parses colours for every span on every `set` (`text.ts:9-24`,
  `colour.ts:46-61`). A `cursorInk()` helper, a `useBox()`, and a memo on `parse()` / `inkOn()`.

### 4.6 Tests and tooling

- **Ruff never lints `tests/`** and selects neither `F` nor `I` (`ruff.toml:3-6`; `[lint.isort]
  known-first-party` is dead config). With them: 745 F401 in `src` and `docs` (226 in `src/fights/fight.py`, 180 in
  `src/fights/editor.py`, probably facade re-exports), 44 I001; in `tests` 337 F811, 113 F401, 15 F841 and the
  F821 above. Tests carry 420 `# noqa` comments nothing reads. The facades need a per-file ignore or `__all__`.
- **Helpers**: `put()` is defined in 22 test files (four identical: `test_ai_attitudes.py:23`,
  `test_ai_grid.py:24`, `test_branches.py:23`, `test_expect.py:24`) while conftest exports `put = arrange`
  (`conftest.py:454`) with another meaning; `conftest.py:457`, `:463` define `only()` twice. 83 test files import
  helpers from other `test_*.py` files (41 from `test_editor.py`, 2,599 lines): `data`, `make_app`, `drive`,
  `owner`, `pick`, `open_map` belong in `editor_harness.py` (that import pattern is the reason for the F811s).
- **`tests/select.py` shadows the stdlib `select`**: a 17-line shim (`:21-37`) and two subprocess tests of it
  (`tests/test_select.py:262-282`). Rename the file and update about ten references (CLAUDE.md, docs, the workflow,
  `openspec/config.yaml`).
- **`tests/stress.sh:10-12`** hard-codes 16 files, most no longer TUI tests: use `-m "tui_fight or tui_editor"`.
  `tests/select.py:144-147` carries two stacked comments from a merge.

## 5. Dead code, safe to delete now

- ✔ `kit.MapCells` (`present/kit.py:727`), never constructed, with its handling: `web/host.py:607`,
  `web/tree.py:331`, `:455`, `web/client/src/kit/props.ts:28`, `style.ts:139`, `kit/Node.svelte:41`.
- ✔ `present/behave.py:404-450`: `log_scroll`, `log_follow`, `text_selection`, `selection_span` (the
  `text_selection` in `ui/` is a widget attribute of the same name, not a caller).
- ✔ `present/editor/scnform.py:1636` (`zone_text`), `present/editor/wdform.py:155` (`END_PREFIXES`),
  `Presenter.panel_title` and `Presenter.list_state` (`present/presenter.py:477-483`).
- Test-only: `Board.map_marks` (`present/fight/board.py:609`), `behave.selector_half` (`behave.py:396`).
- Engine: `R.pool_object` (`resolve.py:826`), `S.kinds_of` (`steps/__init__.py:399`), `MOVERS` and `RELATIONS` in
  `steps/place.py:19-20` (the live `MOVERS` is `steps/query.py:40`).
- Web: `cellAt()` and `MoveCoalescer` (`web/client/src/input.ts:67`, `:72`, test-only); `MapLayers` and
  `PROTOCOL` in `protocol.ts`; `spans()` (`web/spans.py:138-149`, the v1 wire, test-only; the module docstring
  still says "protocol is v0", `:14`); the second `rng()` in `fog.ts:25-33` (the exported one is `ground.ts:96`);
  the `variables` block of `src/fights/web/theme.json` (`:17`, written by `theme.py:78`, read only by
  `tests/test_web_replay.py:357`).
- Tests: the no-op autouse `_own_pool` in `test_compel.py:46`, `test_creatures.py:37`, `test_scramble.py:23`,
  `test_summary.py:25`, `test_yield.py:26`.
- `pyproject.toml:9`: `uvicorn[standard]` pulls `httptools` and `watchfiles`, which nothing imports. But it also
  pulls `websockets`, which `ws="websockets-sansio"` needs (`web/server.py:247`, `tests/web_browser.py:50`): drop
  the extra only with an explicit `websockets` dependency.
- `filenames.data_files()` (`:58`; the two passes at `:74`, `:80`) scans each layer twice (0.5 to 0.8 ms: tidy
  only).

## 6. Stale docs

- `docs/dev/testing.md:14,36`: "about 2100 tests, 35 s" and "about 2600 tests, 3 minutes"; it is 5,845 tests
  (core 5,718) and 164 s for a full selection at 16 workers. Lines 21-22 on the shared Chromium fixture hold for
  one file.
- `docs/dev/architecture.md`: `resolve.py` "about 6 900 lines" (`:67-68`; it is 8,807); "Later work"
  (`:209-213`) lists parallel duels, which exist (`rating.rate(jobs=)`, `duel_task`, `rating.py:223-233`).
- `web/client/package.json`'s description still says "regions ... protocol v1".

## 7. Checked and fine

- Presenters have no hot spot: a fight key is 5 to 11 ms, an editor key 4.4 to 6.1 ms; no file read, library
  load, `why_not` or AI call inside view building.
- The tree diff (keyed, O(nodes), 0.05 to 0.15 ms) and the wire (typical patches 250 to 400 bytes; `cells` ops
  bypass Svelte). The replay computes states once at load (one nit: each `act` entry is resolved twice,
  `replay.py:102` then `:105`). Animation clocks are all `requestAnimationFrame`. AI work is off the event loop.
- The legality walk is cached per action; geometry and sight are cached and bounded; loading is fast (library
  2.6 ms cold, a sheet 0.13 ms, a map 0.8 ms cold); no repeated validation in a hot path.
- Nothing in the session is quadratic in log length: append is O(1), undo O(n) (166 µs at 360 entries).
- Baselines: `R.step()` 335 µs (4 fighters) and 619 µs (8); `R.why_not()` 123 to 267 µs; a rating duel turn
  5.3 ms; a deep suggestion (`budget=FIGHT`) 1 to 2 s.
- conftest's autouse fixtures (about 12 ms a test, 4 to 5 s of wall over the suite), the budget stop in
  `select.py:242-272`, `timeout_dump.py`, `test_docs.py`, `test_layout.py`'s fresh-interpreter checks.
- `kit.py`, `events.py`, `keys.py`, `focus.py`, `present/presenter.py`, `expect.py`, `rating.py`, `playout.py`,
  `difficulty.py`, `schema.py`, `settings.py`, `narration.py`: clean.
- Not examined in depth: whether `tests/fixtures/data` has drifted from the shipped shapes, the `bench_*.py`
  files, the internals of `docs/manual/generate.py`, `src/fights/ui/` (the cutover deletes it).
