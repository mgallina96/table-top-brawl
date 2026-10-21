## Why

The test suite reads the shipped data in `data/`, and many tests assert what that data contains:
- `test_the_three_scenarios_ship` lists the scenarios;
- the scenario picker test counts 3 entries;
- `test_sheet_card` expects "holding hardback library book";
- `test_frozen_ai.py` and `test_ai_crowd.py` play shipped sheets on shipped maps.

About 25 test files reference `data/fighters`, `data/maps`, `data/scenarios` or a named fighter, map or scenario, and
nearly every engine test reads the common actions in `data/common/`.

So editing content breaks the build. Two wanted data commits, renaming scenarios and changing what fighters start
holding, turned main red with 7 failures that say nothing about the software. As the project moves from building the
engine to writing content, a content edit must never fail the tests. The software and the data have to be independent.

## What Changes

- **Tests read their own data.** `tests/fixtures/data/` holds a snapshot of `data/`, taken from the last commit where
  the suite passed: the common actions, objects and creatures, the fighters, maps, scenarios and tiles. The test suite
  points every default location at it, so no test reads `data/` unless it says so on purpose. The snapshot is
  test-owned: it changes only when a test needs it to, never because content changed.
- **One switch for the data root.** `src/fights/engine/paths.py` takes the data folder from the `FIGHTS_DATA`
  environment variable when set, else `data/`. Every location already derives from `paths.DATA`. `tests/conftest.py`
  sets it to the fixtures before anything imports `fights`, so subprocess tests (the entry points) inherit it.
- **The shipped data is checked only generically,** in one file, `tests/test_shipped_data.py`, against the real
  `data/`:
  - every file loads (the schema) and the lint reports no error (warnings are fine);
  - the brawl-character skill's mirror matches `data/common/`;
  - `balance.scenario()` makes every shipped action legal somewhere;
  - smoke fights: a few seeded random legal fights on each shipped map with shipped fighters run to the end or to a
    round cap without an exception. Nothing is asserted about who wins or what happens.

  None of these depends on what the content says, only on it being valid.
- **The manual's file references warn instead of failing.** The "Examples use shipped data and work" check
  (`tests/test_manual.py`) reports a scenario, map or fighter the manual names but `data/` lacks as a pytest warning,
  so renaming content shows up without breaking the build. Flags, links and generated sections still fail as before:
  those are software.
- **A house rule.** CLAUDE.md and `openspec/config.yaml`: tests never depend on the content of `data/`. A new test
  uses the fixtures, or synthetic sheets through `make_char`. Only `test_shipped_data.py` reads the real data, and only
  for validity.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `test-suite`: tests are independent of the shipped data; the generic checks on the shipped data.
- `user-docs`: a missing file named in the manual is a warning, not a failure.

## Impact

- `src/fights/engine/paths.py`: `FIGHTS_DATA`.
- `tests/conftest.py` (the environment, set first), `tests/fixtures/data/` (new), and every test that names
  `data/...` paths: about 25 files, with path changes only and no assertion changes.
- `tests/test_data.py` is split: its content assertions move to the fixtures, and its validity checks move to
  `tests/test_shipped_data.py`.
- The benches (`tests/bench_*.py`) and `frozen_ai.json` use the fixtures.
- Docs: `docs/dev/testing.md`, CLAUDE.md, `openspec/config.yaml`.
