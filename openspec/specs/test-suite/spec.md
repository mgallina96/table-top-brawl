# test-suite Specification

## Purpose

How the test suite stays reliable: the Textual tests wait for conditions (`tests/tui.py`), the apps signal when
they are ready, and an offline stress run finds intermittent failures.
## Requirements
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

Every test that drives a browser (Playwright's Chromium, through the `chromium` fixture) SHALL carry the `web` marker,
and is skipped where that Chromium isn't installed. Statistical or exhaustive tests that take more than a few seconds
(simulation brawls, the ladder rating, crowd seeds beyond the first three, search crowds) SHALL carry `slow`. The
markers SHALL be declared in `pyproject.toml`, which SHALL declare no `tui_editor` or `tui_fight` marker. A guard in
`tests/conftest.py` SHALL fail a test that uses the `chromium` fixture without `web`, naming the marker.

#### Scenario: A new editor test without the marker

- **WHEN** a new test drives the editor in the browser through the `chromium` fixture and carries no `web` marker
- **THEN** it fails with a message naming `web`

#### Scenario: The core

- **WHEN** `uv run pytest -m "not web and not slow"` runs
- **THEN** no browser is started, and the engine, CLI, presenter, layout, render, data-validity and manual tests run

#### Scenario: An old marker

- **WHEN** a test carries `@pytest.mark.tui_fight`
- **THEN** collection fails under `--strict-markers`, naming `tui_fight`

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
into a selection:
- always the core (`not web and not slow`);
- plus `web` when a path is under `src/fights/web/`, `src/fights/present/` or `web/client/`, is
  `docs/manual/screenshots.py`, a `tests/test_web_*` file, or shared test machinery (`tests/conftest.py`,
  `tests/present.py`, `tests/fixtures/`), or is `pyproject.toml` or `uv.lock`;
- plus `client`, the web client's Vitest tests, when a path is under `web/client/` or
  `tests/fixtures/data/portraits/`;
- never `slow`, which only full runs include.

Paths under `data/`, `docs/` (but `docs/manual/screenshots.py`), `openspec/` and `.claude/`, and the engine's modules,
SHALL add nothing beyond the core. When the commit to compare with can't be found, the selection SHALL be everything
but `slow`. With `--run` it SHALL run the selection's pytest tests with `-n auto --dist worksteal`. The rules SHALL live
in one table in `tests/select.py`, and `tests/test_select.py` SHALL check them.

#### Scenario: A data-only change

- **WHEN** the changed paths are `data/scenarios/death_match_copy.json` and `data/fighters/aida_grassi.json`
- **THEN** the selection is the core only

#### Scenario: An editor form change

- **WHEN** the changed path is `src/fights/present/editor/maps.py`
- **THEN** the selection is the core plus `web`

#### Scenario: A new module

- **WHEN** the changed path is `src/fights/present/something_new.py`
- **THEN** the selection is the core plus `web`

#### Scenario: An engine change

- **WHEN** the changed path is `src/fights/engine/resolve.py`
- **THEN** the selection is the core only

#### Scenario: The client

- **WHEN** the changed path is `web/client/src/App.svelte`
- **THEN** the selection is the core plus `web` and `client`

#### Scenario: An unknown base

- **WHEN** the commit to compare with isn't in the repository
- **THEN** the selection is the core plus `web` and `client`

### Requirement: Pull requests run the selection, full runs catch the rest

The CI workflow SHALL run, on every pull request and on every push to `main`, the selection `tests/select.py` makes for
the changed paths: a pull request's against its base branch, a push's against the commit `main` was at before it. A
pull request labelled `full-tests` SHALL run the full suite instead (`--full`, every marker, and the client's tests);
adding any other label SHALL neither start nor cancel a test run. A new push to a pull request SHALL cancel its earlier
run; a run on `main` SHALL never be cancelled by a later one. The full suite SHALL also run nightly on `main`, but only
when `main` has a commit the last scheduled full run didn't test (whatever that run's result), and on manual dispatch,
always. Jobs with `web` tests SHALL install Playwright's Chromium, and in CI a browser test that finds no Chromium SHALL
fail instead of skipping. The lint job SHALL keep `continue-on-error: true`, so a finding never blocks a merge.

#### Scenario: A docs-only pull request

- **WHEN** a PR changes only `docs/manual/playing.md`
- **THEN** its jobs run the core only, and none of the `web`, `client` or slow tests

#### Scenario: A pull request without a label

- **WHEN** a PR is opened with no label
- **THEN** its selection runs

#### Scenario: Another label

- **WHEN** the label `visuals` is added to a PR whose tests are running
- **THEN** those tests go on, and no other test run starts

#### Scenario: After the merge

- **WHEN** a PR is merged into `main` by its owner
- **THEN** the selection for the merged paths runs on `main`

#### Scenario: Two quick pushes to main

- **WHEN** a second commit is pushed to `main` while the first one's tests run
- **THEN** both runs end, each on its own paths

#### Scenario: No browser in CI

- **WHEN** a `web` test runs in CI and Chromium doesn't start
- **THEN** the test fails, saying why

#### Scenario: A night with changes

- **WHEN** the nightly run starts and `main` has moved since the last scheduled full run
- **THEN** the full suite runs on `main`'s head, the `web` tests in Chromium included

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

The suite SHALL fail when a presenter of the fight program or the editor shows a focusable component that is more than
one control (a list, a scroll pane, a map, a code editor, a log, a tree, a record form) without a row in the
presenter's `PANELS` table, without a key bound to focus it, or without that key at the end of its border title (for
the editor's form and JSON areas, of its tab's label). It SHALL fail when two panels shown together share a key, when
a panel key is also bound by the presenter or a component on it, when a panel key is bound with a modifier (panel keys
are plain letters), and when Esc in a text field of a presenter with panel keys does not move the focus to a panel
(the tests press Esc and then the key from a focused field, on the harness). Presenters with a single panel SHALL be
exempt. It SHALL also fail when a `Presenter` subclass of `fights.present` is neither given a `PANELS` table nor
listed, with its reason, as having at most one panel, so a new screen can't be added unchecked. All of it SHALL run
in the core tier.

#### Scenario: A new pane without a key

- **WHEN** a focusable scroll pane is added to the fight screen's view with no `PANELS` row
- **THEN** the fight panel-key test fails naming the component and its id

#### Scenario: A key that is already taken

- **WHEN** a panel is given the key `v`, which the focused map binds
- **THEN** the core test fails naming `v` and the map

#### Scenario: A new screen

- **WHEN** a `Presenter` subclass is added that is in neither list
- **THEN** the core test fails naming the class

### Requirement: Quit is ctrl+q everywhere

The suite SHALL fail when a presenter of the program binds a plain `q` to a quit action, or when a presenter a
program starts with (the start menu's home, the fight screen, a match, the scenario picker, the bracket, the party
picker, the campaign screen, the world screen, the DM app, the editor) lacks a `ctrl+q` binding that quits, and SHALL
check that each shows `^q` in its footer (the editor's quit still asks first when changes are unsaved).

#### Scenario: A plain q quits

- **WHEN** a presenter binds `q` to `quit`
- **THEN** the core test fails naming the class

#### Scenario: A new app

- **WHEN** a `Program` is added whose first presenter has no `ctrl+q`
- **THEN** the core test fails naming it

### Requirement: A run's tests are split into even parallel jobs

CI SHALL run each tier (core, `web`, `slow`) as several parallel jobs that together run every test of the tier exactly
once. The number of jobs and of pytest workers per tier SHALL be one table in `tests/select.py`, with at most 14 pytest
jobs in a full run. The tests SHALL be shared out by their recorded durations, or by count when there are none. Every
job of a run SHALL use the same record. Full runs on `main` SHALL refresh the record, with nothing to commit. One failing
job SHALL NOT stop the others.

#### Scenario: The parts make the whole

- **WHEN** the core is split into 4 jobs
- **THEN** every core test is in exactly one of them, with recorded durations and without

#### Scenario: One heavy file

- **WHEN** one file's tests take over half of the `web` tier's recorded time
- **THEN** its tests are spread over several jobs

#### Scenario: A job repeated by hand

- **WHEN** `uv run python tests/select.py --job core:2/4 --run` runs
- **THEN** it runs only that part of the core, with the tier's number of workers

#### Scenario: Too many jobs

- **WHEN** the table asks for more than 14 pytest jobs in a full run
- **THEN** `tests/test_select.py` fails

### Requirement: One check gates a merge

The workflow SHALL end in one job named `pytest` that passes only when every test job the run asked for passed, and a
pull request SHALL be merged only when that job passed on its head commit. A failed, cancelled or missing job SHALL make
it fail, never be skipped. No local run of the full selection is required before a push or a merge.

#### Scenario: One part fails

- **WHEN** one of the 5 `web` jobs fails and every other job passes
- **THEN** `pytest` fails and names the failed job

#### Scenario: The jobs couldn't be chosen

- **WHEN** the job that chooses the others fails, so none of them starts
- **THEN** `pytest` fails

#### Scenario: A tier that isn't needed

- **WHEN** an engine change needs no `client` job and its core jobs pass
- **THEN** `pytest` passes

### Requirement: The touched test files run locally

`tests/select.py --touched --run` SHALL run the changed `tests/test_*.py` files, `tests/test_<module>.py` for each
changed module of that name where the file exists, and any test file named after it, without the `slow` tests. With
nothing to run it SHALL say so and succeed.

#### Scenario: A module and its test file

- **WHEN** the changed paths are `src/fights/engine/resolve.py` and `tests/test_cli.py`
- **THEN** `tests/test_resolve.py` and `tests/test_cli.py` run

#### Scenario: Nothing touched

- **WHEN** the only changed path is `docs/dev/web.md`
- **THEN** no test runs and the exit status is 0

### Requirement: Every selection run has a five-minute budget

Each CI job of a selection, and each local run of `tests/select.py --run`, SHALL finish its tests within 300 seconds
(`BUDGET_S`). A run past it SHALL be stopped and count as failed (exit 3), printing its slowest tests and what to do:
first another job for the tier, then a better selection or faster tests, never a larger budget. Full runs SHALL have no
budget, only their jobs' time limits.

#### Scenario: A job over the budget

- **WHEN** a core job is still running tests after 300 seconds
- **THEN** it is stopped, exits 3, and `pytest` fails

#### Scenario: A slow night

- **WHEN** a job of the nightly full run takes 320 seconds and its tests pass
- **THEN** it passes

### Requirement: Runs for outsiders' pull requests hold nothing of value

The test workflow SHALL use no secret, SHALL ask for read permissions only, and SHALL NOT be started by
`pull_request_target`. Its checkouts SHALL NOT keep credentials, and recorded durations SHALL be saved only by runs on
`main`.

#### Scenario: A pull request from a fork

- **WHEN** a fork's PR changes the tests to print the environment and push a commit
- **THEN** no secret is there to print, and the push is refused

#### Scenario: A write permission is added

- **WHEN** a job of `tests.yml` asks for `contents: write`
- **THEN** `tests/test_select.py` fails

