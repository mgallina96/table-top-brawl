# test-suite Specification

## Purpose

How the test suite stays reliable: the Textual tests wait for conditions (`tests/tui.py`), the apps signal when
they are ready, and an offline stress run finds intermittent failures.
## Requirements
### Requirement: TUI tests wait for what they assert

The TUI tests SHALL, after any input that changes an app's state, wait for the asserted condition through
`tests/tui.py`'s `until(pilot, cond, timeout=5.0)` (pausing until `cond()` holds, bounded by time) or `settled(pilot)`
(pausing until nothing is pending), and SHALL NOT assert right after a bare `pilot.pause()` or a fixed-delay pause. A
wait that times out SHALL fail naming what it waited for.

#### Scenario: A slow refresh

- **WHEN** a test sets the speed input to 6 and the editor's `Changed` handler runs 300 ms later because the machine
  is loaded
- **THEN** the test waits and passes

#### Scenario: A real bug still fails

- **WHEN** the record's speed never becomes 6
- **THEN** the test fails after 5 s with a message naming the awaited condition

### Requirement: The apps say when they are ready

`EditorApp` and `FightApp` SHALL have a `ready` attribute, false until their start-up work (the editor's start-up tree
cursor, the fight screen's first `start()` with its map and log fit) has run, and true after; the apps SHALL NOT read
it. Test drivers SHALL wait for it instead of a fixed pause.

#### Scenario: The editor's cursor

- **WHEN** an editor test begins
- **THEN** the start-up tree cursor has landed, whatever the machine's load

### Requirement: A stress run finds intermittent failures

The repository SHALL provide `tests/stress.sh [N]` (offline, not in CI), running the TUI test files N times (default
10) with 16 workers and printing each test that failed with its failure count, or "no failures".

#### Scenario: A clean suite

- **WHEN** `tests/stress.sh` is run on the 8-core development machine after this change
- **THEN** it prints "no failures"

### Requirement: Tests don't depend on the shipped content

The test suite SHALL read its data from `tests/fixtures/data/`, a test-owned copy laid out like `data/` (common
actions, objects and creatures, fighters, maps, scenarios, tiles). `src/fights/engine/paths.py` SHALL take the data
folder from the environment variable `FIGHTS_DATA` when it is set, and `tests/conftest.py` SHALL set it to the fixtures
before `fights` is imported, so every default location and every subprocess the tests start use the fixtures. No test
outside `tests/test_shipped_data.py` SHALL read `data/`, and no test SHALL assert what the shipped content contains.
Changing, adding, renaming or removing files in `data/` SHALL never make a test fail, as long as they are valid.

#### Scenario: Renaming a scenario

- **WHEN** `data/scenarios/death_match_copy.json` is added, or `dogs_in_the_alley.json` is renamed
- **THEN** `uv run pytest` passes

#### Scenario: Changing what a fighter holds

- **WHEN** a sheet in `data/fighters/` sets `holding` to null
- **THEN** `uv run pytest` passes, and `tests/test_frozen_ai.py` still matches `frozen_ai.json`

#### Scenario: The entry points in tests

- **WHEN** a test runs `fights-resolve status fighters/a.json fighters/b.json` as a subprocess
- **THEN** the sheets resolve against `tests/fixtures/data/`

#### Scenario: Without the variable

- **WHEN** `fight` runs outside the tests, with `FIGHTS_DATA` unset
- **THEN** every default location is under the project's `data/`

### Requirement: The shipped data is checked for validity only

`tests/test_shipped_data.py` SHALL check the real `data/` for validity, and nothing about its content:
- every common action, object and creature, sheet, map, scenario and tileset loads through the schema, and the lint
  reports no error for it (warnings allowed);
- the `brawl-character` skill's `references/common_actions/` and `references/common_objects/` match `data/common/`;
- `balance.scenario()` makes every shipped action legal in some scene;
- for each shipped map, a few seeded random legal fights between shipped fighters run until one side is left or a
  round cap, without an exception. Nothing is asserted about the outcome.

#### Scenario: A broken file

- **WHEN** a sheet in `data/fighters/` has a stat of 25
- **THEN** `tests/test_shipped_data.py` fails, naming the file and the lint error

#### Scenario: A lint warning

- **WHEN** a shipped action's description is 164 characters long
- **THEN** the shipped-data check passes

#### Scenario: Smoke fights

- **WHEN** a new map is added to `data/maps/`
- **THEN** the smoke fights run on it too, and pass if nothing crashes

