## MODIFIED Requirements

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

### Requirement: The tests a change needs are chosen from its paths

`tests/select.py` SHALL turn a list of changed paths (by default the diff of the current branch against `origin/main`)
into a pytest selection, and with `--run` SHALL run it with `-n auto --dist worksteal`:
- always the core (`not web and not slow`);
- plus `web` when a path is under `src/fights/web/`, `src/fights/present/` or `web/client/`, is
  `docs/manual/screenshots.py`, a `tests/test_web_*` file, or shared test machinery (`tests/conftest.py`,
  `tests/present.py`, `tests/fixtures/`), or is `pyproject.toml` or `uv.lock`;
- never `slow`, which only full runs include.

Paths under `data/`, `docs/` (but `docs/manual/screenshots.py`), `openspec/` and `.claude/`, and the engine's modules,
SHALL add nothing beyond the core. The rules SHALL live in one table in `tests/select.py`, and `tests/test_select.py`
SHALL check them.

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
- **THEN** the selection is the core plus `web`

### Requirement: Pull requests run the selection, full runs catch the rest

The CI workflow SHALL install Playwright's Chromium (`uv run playwright install --with-deps chromium`) before the
tests, so the `web` tests run instead of skipping. It SHALL run, on a pull request labelled `ci`, the selection
`tests/select.py` makes for the PR's changed paths, with `-n auto --dist worksteal`; a PR labelled `full-tests` SHALL
run the full suite instead, and a PR with neither label SHALL run no tests (the local selection of the touched areas is
the gate while the project has one author). The full suite (`pytest -n auto --dist worksteal --full`, every marker)
SHALL run nightly on `main`, but only when `main` has a commit the last scheduled full run didn't test (whatever that
run's result), and on manual dispatch, always. A push to `main` SHALL start no test run. The lint job SHALL run on pull
requests with `continue-on-error: true`, so a finding never blocks a merge.

#### Scenario: A docs-only pull request

- **WHEN** a PR labelled `ci` changes only `docs/manual/playing.md`
- **THEN** its test job runs the core only, and none of the `web` or slow tests

#### Scenario: A pull request without a label

- **WHEN** a PR is opened without the `ci` or `full-tests` label
- **THEN** only the lint job runs

#### Scenario: After the merge

- **WHEN** that PR is merged into `main`
- **THEN** no test run starts on `main` until the night

#### Scenario: A night with changes

- **WHEN** the nightly run starts and `main` has moved since the last scheduled full run
- **THEN** the full suite runs on `main`'s head, the `web` tests in Chromium included

#### Scenario: A quiet night

- **WHEN** the nightly run starts and `main`'s head is the commit the last scheduled full run tested
- **THEN** the run ends at once without running tests, and says so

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

- **WHEN** a panel is given the key `h`, which the focused map binds
- **THEN** the core test fails naming `h` and the map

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

## REMOVED Requirements

### Requirement: TUI tests wait for what they assert

**Reason**: `tests/tui.py`'s `until()` and `settled()` waited on a Textual pilot; no test starts a Textual app after
the cut-over, and `tests/tui.py` is deleted.

**Migration**: Presenter tests run on the harness, which is synchronous and owns the clock and the workers, so they
assert at once; browser tests wait on the client's paint (`window.__fights`) with Playwright's `wait_for_function`.

### Requirement: The apps say when they are ready

**Reason**: `FightApp.ready` and `EditorApp.ready` told Textual test drivers when start-up had run; the apps are
deleted.

**Migration**: A web program's first `view` is its readiness: the harness returns after the first draw, the browser
tests wait for the client's first paint.

### Requirement: A stress run finds intermittent failures

**Reason**: `tests/stress.sh` ran the TUI test files many times to find flaky ones; the TUI tests are gone, and the
presenter tests are deterministic.

**Migration**: A flaky `web` test is fixed or skipped when it fails, as the house rules say of a flaky screen test;
a suspected one is rerun by hand (`uv run pytest -k NAME` in a shell loop).
