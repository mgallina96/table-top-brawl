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

The repository SHALL provide `tests/stress.sh [N]` (a hand-run tool, not a step of any workflow and not in CI), running the TUI test files N times (default
10) with 16 workers and printing each test that failed with its failure count, or "no failures".

#### Scenario: A clean suite

- **WHEN** `tests/stress.sh` is run on the 8-core development machine after this change
- **THEN** it prints "no failures"

### Requirement: Tests don't depend on the shipped content

The test suite SHALL read its data from `tests/fixtures/data/`, a test-owned copy laid out like one setting's folder
(common actions, objects and creatures, fighters, maps, scenarios, tiles) with no `settings/` folder, so it is the
single implicit setting `default`. Tests of inheritance SHALL use `tests/fixtures/settings/`, a test-owned data root
with a `settings/` folder (`base`, a `child` extending it) and a `settings.json`. `src/fights/engine/paths.py` SHALL
take the data folder from the environment variable `FIGHTS_DATA` when it is set, and `tests/conftest.py` SHALL set it
to the fixtures before `fights` is imported, so every default location and every subprocess the tests start use the
fixtures. No test outside `tests/test_shipped_data.py` SHALL read `data/`, and no test SHALL assert what the shipped
content contains. Changing, adding, renaming or removing files in `data/` SHALL never make a test fail, as long as
they are valid.

#### Scenario: Renaming a scenario

- **WHEN** a scenario is added to or renamed in `data/settings/modern-city/scenarios/`
- **THEN** `uv run pytest` passes

#### Scenario: Changing what a fighter holds

- **WHEN** a sheet in `data/settings/modern-city/fighters/` sets `holding` to null
- **THEN** `uv run pytest` passes, and `tests/test_frozen_ai.py` still matches its snapshots

#### Scenario: The entry points in tests

- **WHEN** a test runs `fights-resolve status fighters/a.json fighters/b.json` as a subprocess
- **THEN** the sheets resolve against `tests/fixtures/data/`

#### Scenario: Without the variable

- **WHEN** `fight` runs outside the tests, with `FIGHTS_DATA` unset
- **THEN** every default location is in the default setting's chain under the project's `data/settings/`, and the
  logs are in the saves root (`FIGHTS_SAVES`, else the per-user data folder's `saves`)

### Requirement: The shipped data is checked for validity only

`tests/test_shipped_data.py` SHALL check the real `data/` for validity, and nothing about its content:
- the settings tree loads and the setting lint reports no error;
- for every shipped setting, every common action, object and creature, sheet, map, scenario and tileset of its merged
  library loads through the schema, and the lint reports no error for it (warnings allowed);
- the `brawl-character` skill's `references/common_actions/` and `references/common_objects/` match
  `data/settings/base/common/`;
- `balance.scenario()` makes every shipped action legal in some scene;
- for each shipped setting and each of its maps, a few seeded random legal fights between its fighters run until one
  side is left or a round cap, without an exception. Nothing is asserted about the outcome.

#### Scenario: A broken file

- **WHEN** a sheet in `data/settings/modern-city/fighters/` has a stat of 25
- **THEN** `tests/test_shipped_data.py` fails, naming the file and the lint error

#### Scenario: A lint warning

- **WHEN** a shipped action's description is 164 characters long
- **THEN** the shipped-data check passes

#### Scenario: Smoke fights

- **WHEN** a new map is added to `data/settings/modern-city/maps/`
- **THEN** the smoke fights run on it too, and pass if nothing crashes

#### Scenario: A broken setting

- **WHEN** `data/settings/modern-city/setting.json` says `"extends": "bsae"`
- **THEN** `tests/test_shipped_data.py` fails, naming the unknown setting

### Requirement: Tests are marked by kind

Every test that starts `EditorApp` SHALL carry the `tui_editor` marker, and every test that starts `FightApp`, or
another app or screen of the fight screen, SHALL carry `tui_fight`. Statistical or exhaustive tests that take more
than a few seconds (simulation brawls, the ladder rating, crowd seeds beyond the first three, search crowds) SHALL
carry `slow`. The markers SHALL be declared in `pyproject.toml`. A guard in `tests/conftest.py` SHALL fail a test that
starts an app (`App.run_test()`) without the marker for that app, naming the marker it needs.

#### Scenario: A new editor test without the marker

- **WHEN** a new test runs `EditorApp(...).run_test()` and carries no `tui_editor` marker
- **THEN** it fails with a message naming `tui_editor`

#### Scenario: The core

- **WHEN** `uv run pytest -m "not tui_editor and not tui_fight and not slow"` runs
- **THEN** no app is started, and the engine, CLI, layout, data-validity and manual tests run

### Requirement: Exhaustive browsing is sampled by default

The editor's "browsing every … changes nothing" tests (actions, characters, maps, scenarios, the legend) SHALL check a
fixed, deterministic sample of their items by default. The sample SHALL include, for every owner or file, at least one
item of each category or shape present. With the pytest option `--full`, they SHALL check every item.

#### Scenario: Default run

- **WHEN** `test_browsing_every_action_changes_nothing` runs without `--full`
- **THEN** it loads a sample covering every action category of every owner, and takes a fraction of its full time

#### Scenario: Full run

- **WHEN** it runs with `--full`
- **THEN** it loads every action of every owner, as before

### Requirement: The tests a change needs are chosen from its paths

`tests/select.py` SHALL turn a list of changed paths (by default the diff of the current branch against `origin/main`)
into a pytest selection, and with `--run` SHALL run it with `-n auto --dist worksteal`:
- always the core (`not tui_editor and not tui_fight and not slow`);
- plus `tui_editor` when a path is `src/fights/editor.py`, `src/fights/ui/editor/*`, one of the engine modules
  `schema`, `balance`, `tilesets`, `vocab` or `paths`, a `tests/test_editor*` file, or shared test machinery
  (`tests/conftest.py`, `tests/tui.py`, `tests/fixtures/`);
- plus `tui_fight` when a path is `src/fights/fight.py`, `src/fights/ui/fight/*`, `src/fights/ui/mapview.py`, one of
  the engine modules `resolve`, `ai`, `objectives`, `schema`, `vocab`, `tilesets` or `paths`, a test file whose tests
  carry `tui_fight`, or shared test machinery;
- plus both for any other path under `src/`, and for `pyproject.toml` or `uv.lock`;
- never `slow`, which only full runs include.

Paths under `data/`, `docs/`, `openspec/` and `.claude/` SHALL add nothing beyond the core. The rules SHALL live in one
table in `tests/select.py`, and `tests/test_select.py` SHALL check them.

A change's selection SHALL run within a budget of five minutes of wall clock (`BUDGET_S`, 300 s) on the development
machine, a run that doesn't fit counting as failed: `--run` SHALL give pytest `--session-timeout` of the budget (the
run stops between tests and still prints the 15 slowest), kill pytest and its workers 30 seconds later if a test is
still running, and exit with 3 for any run past the budget, whatever its tests did; a run within it keeps pytest's
status. A selection over the budget is fixed by selecting better or making tests faster, never by raising the budget.

#### Scenario: Over the budget

- **WHEN** the selection's tests all pass and the run takes 301 seconds
- **THEN** `tests/select.py --run` prints that the budget was exceeded and exits with 3

#### Scenario: A test still running at the limit

- **WHEN** a selection's test sleeps past the run's limit under two workers
- **THEN** pytest and its workers are killed at the limit and the run exits with 3

#### Scenario: A data-only change

- **WHEN** the changed paths are `data/scenarios/death_match_copy.json` and `data/fighters/aida_grassi.json`
- **THEN** the selection is the core only

#### Scenario: An editor form change

- **WHEN** the changed path is `src/fights/ui/editor/maps.py`
- **THEN** the selection is the core plus `tui_editor`

#### Scenario: An engine change

- **WHEN** the changed path is `src/fights/engine/resolve.py`
- **THEN** the selection is the core plus `tui_fight`

#### Scenario: A new module

- **WHEN** the changed path is `src/fights/ui/something_new.py`
- **THEN** the selection is the core plus `tui_editor` and `tui_fight`

### Requirement: Pull requests run the selection, full runs catch the rest

The CI workflow SHALL run, on a pull request labelled `ci`, the selection `tests/select.py` makes for the PR's changed
paths, with `-n auto --dist worksteal`; a PR labelled `full-tests` SHALL run the full suite instead, and a PR with
neither label SHALL run no tests (the local selection of the touched areas is the gate while the project has one author). The full suite
(`pytest -n auto --dist worksteal --full`, every marker) SHALL run nightly on `main`, but only when `main` has a
commit the last scheduled full run didn't test (whatever that run's result), and on manual dispatch, always. A push to
`main` SHALL start no test run. The lint job SHALL run on pull requests with `continue-on-error: true`, so a finding never blocks a merge.

#### Scenario: A docs-only pull request

- **WHEN** a PR labelled `ci` changes only `docs/manual/playing.md`
- **THEN** its test job runs the core only, and none of the UI or slow tests

#### Scenario: A pull request without a label

- **WHEN** a PR is opened without the `ci` or `full-tests` label
- **THEN** only the lint job runs

#### Scenario: After the merge

- **WHEN** that PR is merged into `main`
- **THEN** no test run starts on `main` until the night

#### Scenario: A night with changes

- **WHEN** the nightly run starts and `main` has moved since the last scheduled full run
- **THEN** the full suite runs on `main`'s head

#### Scenario: A quiet night

- **WHEN** the nightly run starts and `main`'s head is the commit the last scheduled full run tested
- **THEN** the run ends at once without running tests, and says so

### Requirement: Property-based fight tests are deterministic in CI

The property-based fight tests (hypothesis) SHALL run in the core tier with a small number of examples per test (their
heavier variants carrying `slow`), with no time deadline, and SHALL be deterministic in CI: a `ci` profile
(derandomized, no example database, the reproduction blob printed on failure) selected by `HYPOTHESIS_PROFILE=ci` in
the CI workflow, while local runs use a `dev` profile that explores new examples and remembers failing ones. They
SHALL build their fighters and states in memory (never writing a sheet or a fight folder), a new state for every
example, and SHALL check that no turn changes the state it was played on.

#### Scenario: The same run twice in CI

- **WHEN** CI runs the property tests twice on the same commit
- **THEN** both runs play the same examples and give the same result

#### Scenario: A failure is reproducible

- **WHEN** a property test fails in CI
- **THEN** its output carries the shrunk fight and a blob that replays it locally with `@reproduce_failure`

### Requirement: A hung test fails in bounded time

Every test SHALL run under a per-test timeout configured in `pyproject.toml` (pytest-timeout, the thread method),
set from measured durations with a wide margin; a test that legitimately runs longer SHALL carry its own timeout
marker with the reason. A test that exceeds its timeout SHALL fail, reporting the stacks of all threads; it SHALL NOT
be retried. Every CI job SHALL have a time limit as a backstop for hangs outside a test.

#### Scenario: A TUI wait that never ends

- **WHEN** a TUI test waits with `until()` for a condition that never becomes true
- **THEN** it fails after the timeout with the stacks of every thread, and the rest of the run goes on

#### Scenario: A long statistical test

- **WHEN** a `slow` test needs longer than the default timeout
- **THEN** it carries `@pytest.mark.timeout(N)` with a comment saying why, and passes

### Requirement: Snapshot tests use syrupy

Tests that compare a computed value with a stored reference SHALL use syrupy snapshots (the JSON extension, stored
under `tests/__snapshots__/`), and a snapshot SHALL be updated only on purpose, with `--snapshot-update` limited to the
test file whose reference changes. Exact expected text that is itself specified (summaries, beats, messages) SHALL stay
an explicit assertion.

#### Scenario: A failing snapshot

- **WHEN** a snapshot test's value differs from its snapshot
- **THEN** it fails with a diff of the two values

#### Scenario: An intended change

- **WHEN** `uv run pytest tests/test_frozen_ai.py --snapshot-update` runs after an intended AI change
- **THEN** only that test's snapshots are rewritten

### Requirement: Scripted dice name their rolls

Tests SHALL script dice by roll name, never by draw order, through `dice.Scripted` (`ScriptedDice` in
`tests/conftest.py`), a `Dice` whose script maps a name of `dice.ROLLS` to a value (one roll: a die's face, or a
damage or heal roll's total, checked against the range of the spec asked), a list (consumed in the order that name
is drawn) or `always(v)` (never used up). A key `"name:who"` SHALL match only rolls about the fighter named `who`, and
SHALL be used before the plain key. A key outside `dice.ROLLS` SHALL be refused when the script is built. A roll the
script doesn't cover SHALL fail the test with `UnscriptedRoll`, naming the roll, the fighter, the spec and the
scripted names, unless the script was given `otherwise=` (a `Dice` the uncovered rolls come from, or a face every
uncovered die shows, clamped to the die). Tie-breaks SHALL come from `ties=`, else be 0.5. The script SHALL record
every roll it served (`asked`: name, who, spec, value) and report whether every scripted value was used
(`exhausted()`). A script with a value or list entry never rolled SHALL fail the test at its end with `LeftoverRolls`
naming them, unless the script was built with `spare=True`; `always()` and `otherwise=` SHALL never count as left over. The order in which `resolve()` draws its dice SHALL NOT be something a test depends on.

#### Scenario: A jab that hits for 3

- **WHEN** A jabs B (every stat 5) with `ScriptedDice({"attack": 6, "defense": 5, "damage": 3})`
- **THEN** the attack total is 12 against 10, the jab hits for 3, and `exhausted()` is true

#### Scenario: A die scripted and never rolled

- **WHEN** a test jabs with `ScriptedDice({"attack": 2, "defense": 9, "damage": 3})` and the jab misses
- **THEN** the test fails at its end with "never rolled: damage 3"

#### Scenario: Two defenders told apart

- **WHEN** B, prone and clinched with A and C (every stat 5), scrambles up with
  `ScriptedDice({"attack": [7, 7], "defense:C": 6, "defense:A": 5})`
- **THEN** B beats A (11 against 10), C keeps B down (11 against 11), and `kept_down_by` is ["C"], whichever
  clincher is contested first

#### Scenario: A die nobody scripted

- **WHEN** a jab with `ScriptedDice({"attack": 6, "defense": 5, "damage": 4})` leaves B at or below 30% of max HP,
  so a nerve d10 is asked
- **THEN** the test fails with `UnscriptedRoll` saying `nerve for B (1d10)` and listing attack, defense, damage

#### Scenario: The rest of the fight on a seed

- **WHEN** a fight screen test sets `app.dice = ScriptedDice({"initiative:A": 9, "initiative:B": 3},
  otherwise=Dice(1))`
- **THEN** A acts first, and every later roll comes from `Dice(1)`

#### Scenario: A typo in a script

- **WHEN** a test builds `ScriptedDice({"atack": 6})`
- **THEN** it fails at once, naming `atack`

#### Scenario: Reordering draws breaks nothing

- **WHEN** a refactor makes `resolve()` roll a hit's nerve d10 before a fall's AGI d10 instead of after, with the
  rules unchanged
- **THEN** every test that scripts those rolls by name still passes

### Requirement: Every test plays in its own session

`conftest.py` SHALL open, for every test, a `Session` on `tmp_path / "fight"` (the CLI's default fight points there
too) and yield it; `make_char` SHALL write the sheet to `tmp_path`, join it to that session (its `current` laid over
the fresh status as a `status` change) and return a live view whose status is always the session's current one. No
test SHALL need to reset module state between tests.

#### Scenario: The status follows the session

- **WHEN** a test makes A and B with `make_char`, and the session acts a jab of A on B that deals 3
- **THEN** `R.st(b)["hp"]` reads 17 without reloading anything

#### Scenario: Two tests, two fights

- **WHEN** one test drops a bottle on its session's ground and another test runs after it in the same worker
- **THEN** the second test's ground is empty

### Requirement: Every focusable panel has a key and a label

The suite SHALL fail when a screen of the fight program or the editor has a focusable widget that is more than one
control (a list, a scroll area, a map, a text area, a record form) without a row in the screen's `PANELS` table, without
a key bound to focus it, or without that key at the end of its border title (for the editor's form and JSON areas, of
its tab's label). It SHALL fail when two panels shown together share a key, when a panel key is also bound by the app,
the screen or a widget on it, when a panel key is bound with a modifier (panel keys are plain letters), and when Esc in a text field of a screen with panel keys does not move
the focus to a panel (the tests press Esc and then the key from a focused field). Screens with a single panel SHALL be exempt. It SHALL also fail when a `Screen`, `ModalScreen` or `App` class of
the program is neither given a `PANELS` table nor listed, with its reason, as having at most one panel, so a new screen
can't be added unchecked. The tests that start the apps SHALL carry `tui_fight` or `tui_editor`; the table and class
checks SHALL run in the core tier.

#### Scenario: A new pane without a key

- **WHEN** a focusable `VerticalScroll` is added to the fight screen with no `PANELS` row
- **THEN** the fight panel-key test fails naming `VerticalScroll` and its id

#### Scenario: A key that is already taken

- **WHEN** a panel is given the key `h`, which the focused map binds
- **THEN** the core test fails naming `h` and `MapView`

#### Scenario: A new screen

- **WHEN** a `Screen` subclass is added that is in neither list
- **THEN** the core test fails naming the class

### Requirement: Quit is ctrl+q everywhere

The suite SHALL fail when a screen or app of the program binds a plain `q` to a quit action, or when a top-level app
(`FightApp`, the tournament match, `StartApp`, `ScenarioApp`, `TournamentApp`, `EditorApp`) lacks a `ctrl+q` binding that
quits, and SHALL check that each shows `^q` in its footer (the editor's quit still asks first when changes are unsaved).

#### Scenario: A plain q quits

- **WHEN** a screen binds `q` to `quit`
- **THEN** the core test fails naming the class

#### Scenario: A new app

- **WHEN** a top-level `App` is added without `ctrl+q`
- **THEN** the core test fails naming it

