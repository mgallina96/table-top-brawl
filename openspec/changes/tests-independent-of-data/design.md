## Context

- **`src/fights/engine/paths.py`** derives every default location from `DATA = ROOT / "data"`:
  - `COMMON`, `COMMON_ACTIONS`, `COMMON_OBJECTS` and `COMMON_CREATURES`;
  - `FIGHTERS`, `MAPS`, `SCENARIOS`, `TILES` and `LOGS`.

  The modules set their constants from it (`R.COMMON_PATH`, `R.MAPS_PATH`, `R.SCENARIOS_PATH`, the editor's defaults,
  `fight.LOG_DIR`). It raises a clear `SystemExit` when `DATA` is missing.
- **`tests/conftest.py`:** its autouse `_fight` opens a fight in `tmp_path` and points `R.CLI_FIGHT` and
  `fight.LOG_DIR` there. Everything else reads `data/` through the defaults, or through literal paths such as
  `"data/fighters/zoya_mitchell.json"` and `paths.FIGHTERS / ...`.
- **The suite reads shipped content in about 25 files.** The heaviest are `test_fight.py` (62 references),
  `test_editor.py` (37), `test_viewport.py` (18), `test_layout.py` (15), `test_map_lint.py` (14) and `test_grid.py`
  (11). Nearly every engine test reads the common actions. `tests/fixtures/` holds one file today,
  `standoff_warehouse.json`.
- **The 7 failures on main** come from `a10186a` (`holding` null on five sheets) and `2328cbc` (two new scenarios, and
  an edit to `pit_arena.json`). Both are wanted. Before them, at `5986b5c`, the suite passed.
- **The benches** (`tests/bench_grid.py`, `bench_quality.py`) build scenes from shipped sheets and maps.
  `frozen_ai.json` was frozen on them.
- **`tests/test_manual.py`** checks that a scenario, map or fighter named in a manual command exists in `data/`.

## Goals / Non-Goals

**Goals:**

- No content edit in `data/` can fail a test, as long as the edited data is valid.
- The suite keeps every assertion it has today. Only paths change.
- The real data is still checked for validity: the schema and lint errors, the skill mirror, every action usable, and
  smoke fights.

**Non-Goals:**

- Rewriting tests around synthetic sheets. The fixtures are a snapshot, so the tests stay as they are.
- Changing the manual's examples or screenshots. `docs/manual/screenshots.py` keeps illustrating the real data: it's
  a script, not a test, though its test recipe runs on the fixtures.
- Making the fixtures track `data/`: they are deliberately frozen.

## Decisions

1. **The snapshot is `data/` at `5986b5c`, the last green main,** copied to `tests/fixtures/data/` with the same layout
   and file names (`common/{actions,objects,creatures}`, `fighters`, `maps`, `scenarios`, `tiles`), but no `logs/`. With
   the names kept, the tests' assertions stay true unchanged. The folder name, `tests/fixtures`, is what marks it as
   test data. The existing `tests/fixtures/standoff_warehouse.json` stays where it is.

2. **`FIGHTS_DATA`.** `paths.DATA = Path(os.environ["FIGHTS_DATA"]).resolve()` when the variable is set and non-empty,
   else `ROOT / "data"`. The missing-folder guard checks whichever is used. `LOGS` stays under `DATA`, and the tests
   already redirect fight folders to `tmp_path`.
   - **Why an environment variable:** it reaches subprocesses (the entry-point tests, rating worker processes on
     Windows spawn) and is read once at import. Monkeypatching each module's constants would miss the subprocesses and
     every constant set at import.
   - **`tests/conftest.py`** sets `os.environ.setdefault("FIGHTS_DATA", <tests/fixtures/data>)` at its top, before any
     `fights` import. pytest-xdist workers import conftest first too.
   - **`paths.SHIPPED = ROOT / "data"`:** a new name for the real data, ignoring the variable. It's used only by
     `test_shipped_data.py` and the skill-mirror check.

3. **Literal paths in tests.** `"data/fighters/x.json"` and `paths.FIGHTERS / "x.json"` become fixture paths through
   the constants (`paths.FIGHTERS` now points at the fixtures) or a small helper, `fixture("fighters/x.json")`. A test
   that runs a command with relative `data/...` arguments uses the fixture paths. `test_layout.py`'s checks that
   defaults are under `data/` become checks that they are under `paths.DATA`, plus one test that, with the variable
   unset, the defaults are under the project's `data/`.

4. **`tests/test_shipped_data.py`,** the only reader of the real data:
   - every file in `paths.SHIPPED` loads (`schema` models, `tilesets.load`, the scenario loader), and `balance.lint` /
     `lint_map` / `lint_scenario` / `lint_object` / `lint_tileset` / the sheet and creature lint report no error, each
     failure naming the file and message;
   - the skill mirror (moved from `test_data.py`);
   - `balance.scenario()` legality for every shipped action (moved from wherever
     `test_scenarios_make_every_shipped_action_legal` reads it, now pointed at the real data);
   - smoke fights: for each map, 3 seeds; fighters are picked from the shipped sheets by seed, 2 to 4 per fight on
     opposite sides, and play random legal actions (`test_simulation.py`'s player) for at most 40 rounds. The only
     assertions are that no exception is raised and that the summary rules hold (no digits, no "turn"), which are
     software rules.

   It runs inside the normal suite and stays under a few seconds.

5. **`tests/test_data.py`.** Its content assertions (`test_the_three_scenarios_ship`, specific sheets' fields) run on
   the fixtures. Its validity checks move to `test_shipped_data.py`.

6. **The manual check warns.** In `tests/test_manual.py`, the file-existence part of "Examples use shipped data"
   collects missing names and calls `warnings.warn(...)` with the page and the name. It never fails. Flags, links,
   anchors and generated sections still fail.

7. **The benches and the frozen reference.** `bench_grid.py` and `bench_quality.py` use the fixtures by default,
   setting `FIGHTS_DATA` the same way if it's unset, with a `--shipped` flag to run on the real data on demand.
   `frozen_ai.json` keeps matching, because the fixtures are the data it was frozen on. No refreeze.

8. **House rule.** CLAUDE.md ("Rules that bite"), `openspec/config.yaml` and `docs/dev/testing.md`:
   - tests never depend on the content of `data/`;
   - new tests use `make_char` or the fixtures;
   - only `test_shipped_data.py` reads the real data, for validity;
   - when a test needs a new kind of fixture, add it to `tests/fixtures/data/` with a name that says what it's for.

## Risks / Trade-offs

- **The fixtures drift from the real data.** That's the point, but a software change that breaks every real sheet
  while the fixtures still pass would be missed. The shipped-data lint and the smoke fights cover that: a schema or
  engine change that invalidates real content fails there.
- **Duplicated JSON, about 200 KB.** It's acceptable. The fixtures are small, and diffs only happen when tests need
  them.
- **The AI on today's real data isn't tested for quality.** That's intended: odd behaviour gets fixed as it shows up
  in play. The current wolves-crowd stall is investigated separately.

## Open Questions

None.

## What changed in practice

- **The entry-point scenario.** The CLI reads a sheet path relative to the working directory, not to `paths.DATA`, so
  `fights-resolve status fighters/a.json fighters/b.json` reads the fixtures when run from `paths.DATA`
  (`test_the_entry_points_read_the_fixtures`). The same test checks that a subprocess inherits `FIGHTS_DATA` (its
  `R.COMMON_PATH` is the fixtures'). Making the CLI resolve relative sheets against `DATA` would be a behaviour change
  this change doesn't ask for.
- **`test_layout.py`'s "a path from the root still works".** It now passes the fixtures' sheet as a path from the
  root (`tests/fixtures/data/fighters/aida_grassi.json`) instead of `data/fighters/aida_grassi.json`: a path change,
  the assertion unchanged.
- **`test_data.py` keeps its validity tests,** now on the fixtures, rather than moving them: several assert no
  warnings either (`test_shipped_scenarios_lint_clean`, the content maps), which `test_shipped_data.py` must not
  assert on the real data, and the goal was to keep every assertion. Only the skill-mirror check moved, since the
  mirror copies the real `data/common/`. `test_shipped_data.py` has its own generic validity checks on `paths.SHIPPED`.
- **The checks of the checks** in `test_shipped_data.py` (a broken sheet, a long description, the content edits)
  copy the fixtures, not the real `data/`, into `tmp_path`: they test the checking functions, which need a data
  folder known to be valid, and they must not fail twice when the real data has a real error (found by trying task
  4.2: deleting a map failed the shipped check and those three as well).
- **The manual check reads the real data** (`paths.SHIPPED`), since what it checks is that the manual names files
  that ship. It only warns there, so it can't fail on content. Creature ids named with `--creature` warn the same
  way (they're content too); a data path written outside `data/` still fails.
- **The benches** share `tests/bench_data.py`, imported before `fights`: it sets `FIGHTS_DATA` (fixtures by
  default, `data/` with `--shipped`), and each bench's parser accepts `--shipped`.
- **Two parametrized `"data/maps/..."` strings stay in `test_fight.py`** (`test_no_picker_with_a_map_or_cells`,
  `test_refused_with`): they are test ids and arguments refused before any file is read, never data reads.
- **Task 4.2** was run in a scratch git worktree (its `data/` edited: a scenario renamed, a sheet renamed and its
  `holding` nulled, `park.json` deleted), not on the real `data/`: only the shipped-data check failed, naming
  `wolves_in_the_park.json: map 'park.json' not found`; the manual check warned about `dogs_in_the_alley`.
