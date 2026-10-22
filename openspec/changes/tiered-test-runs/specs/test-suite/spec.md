## ADDED Requirements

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
- plus `tui_editor` when a path is `src/fights/editor.py`, `src/fights/ui/editor_*`, one of the engine modules
  `schema`, `balance`, `tilesets`, `vocab` or `paths`, a `tests/test_editor*` file, or shared test machinery
  (`tests/conftest.py`, `tests/tui.py`, `tests/fixtures/`);
- plus `tui_fight` when a path is `src/fights/fight.py`, `src/fights/ui/fight_*`, `src/fights/ui/mapview.py`, one of
  the engine modules `resolve`, `ai`, `objectives`, `schema`, `vocab`, `tilesets` or `paths`, a test file whose tests
  carry `tui_fight`, or shared test machinery;
- plus both for any other path under `src/`, and for `pyproject.toml` or `uv.lock`;
- never `slow`, which only full runs include.

Paths under `data/`, `docs/`, `openspec/` and `.claude/` SHALL add nothing beyond the core. The rules SHALL live in one
table in `tests/select.py`, and `tests/test_select.py` SHALL check them.

#### Scenario: A data-only change

- **WHEN** the changed paths are `data/scenarios/death_match_copy.json` and `data/fighters/aida_grassi.json`
- **THEN** the selection is the core only

#### Scenario: An editor form change

- **WHEN** the changed path is `src/fights/ui/editor_maps.py`
- **THEN** the selection is the core plus `tui_editor`

#### Scenario: An engine change

- **WHEN** the changed path is `src/fights/engine/resolve.py`
- **THEN** the selection is the core plus `tui_fight`

#### Scenario: A new module

- **WHEN** the changed path is `src/fights/ui/something_new.py`
- **THEN** the selection is the core plus `tui_editor` and `tui_fight`

### Requirement: Pull requests run the selection, full runs catch the rest

The CI workflow SHALL run, on every pull request, the selection `tests/select.py` makes for the PR's changed paths,
with `-n auto --dist worksteal`; a PR labelled `full-tests` SHALL run the full suite instead. The full suite
(`pytest -n auto --dist worksteal --full`, every marker) SHALL run nightly on `main`, but only when `main` has a
commit the last scheduled full run didn't test (whatever that run's result), and on manual dispatch, always. A push to
`main` SHALL start no test run. The lint job SHALL be unchanged.

#### Scenario: A docs-only pull request

- **WHEN** a PR changes only `docs/manual/playing.md`
- **THEN** its test job runs the core only, and none of the UI or slow tests

#### Scenario: After the merge

- **WHEN** that PR is merged into `main`
- **THEN** no test run starts on `main` until the night

#### Scenario: A night with changes

- **WHEN** the nightly run starts and `main` has moved since the last scheduled full run
- **THEN** the full suite runs on `main`'s head

#### Scenario: A quiet night

- **WHEN** the nightly run starts and `main`'s head is the commit the last scheduled full run tested
- **THEN** the run ends at once without running tests, and says so
