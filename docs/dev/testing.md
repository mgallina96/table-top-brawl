# Testing

Behaviour: the `test-suite` spec. This file is the how and the why: tiers, fixtures, dice, the harness, the browser tests, CI.
What each test file covers is in its docstring.

## Tiers and selection

- Markers (`pyproject.toml`, `--strict-markers`): `web` (it drives a program in Chromium through Playwright;
  skipped when no Chromium starts, failed instead under `FIGHTS_REQUIRE_CHROMIUM=1`, which CI sets: `uv run playwright install chromium`, or another Playwright build's in the
  browsers folder, `tests/web_browser.py`) and `slow` (statistical or exhaustive; a `web` test is never also `slow`).
  There is no `tui_editor` or `tui_fight` any more: a test carrying one fails collection. `conftest.py`'s
  `pytest_runtest_setup` hook (`check_web_marker()`, before any fixture) fails a test that takes the `chromium` fixture without `web`, naming the
  marker, before any browser is launched.
- **The core** is every test that is neither `web` nor `slow` (`-m "not web and not slow"`): the engine, the command
  lines, the presenters on the harness, the layout, the data and the manual. It starts no browser.
- **The selection** is the core, plus the `web` tests when the changed paths can affect what the browser shows, plus
  the web client's Vitest tests (`client`) when they touch the client. CI runs it; `RULES` in
  `tests/select.py` is the one table: a path under `src/fights/present/`,
  `src/fights/web/`, `web/client/`, the two command lines, `docs/manual/screenshots.py`, a `tests/test_web_*` or
  `tests/web_*` file (and the few other files with a browser test), the shared machinery (`tests/conftest.py`,
  `tests/present.py`, `tests/fixtures/`) or the dependencies adds `web`; `web/client/` and the portrait fixtures its
  tests read add `client`; the engine, `data/`, `docs/`, `openspec/` and `.claude/` add nothing; another `src/` path no rule matches adds `web` (the safe default).
  `tests/test_select.py` checks the table, the markers and the workflow.
- **Before a push**, only the touched test files: `uv run python tests/select.py --touched --run` runs the changed
  `tests/test_*.py` and the `tests/test_<module>.py` of each changed module; name more files after `--touched`. It
  doesn't follow imports: nearly every test imports the engine, so that would select everything.
- **The web client** (web-dom-client): no cell parity. The presenters' behaviour is their harness tests; the
  browser's structure and words are DOM tests in Chromium (`web` marker: `tests/test_web_client.py` per screen
  group and spec scenario, and the `test_web_*.py` files), reading elements by `data-id` (a component's id), never
  pixels; `web/client/test/` (Vitest) holds the style subset, the colours, the store's patching. Every Chromium test
  takes conftest.py's `chromium` fixture: one browser per worker for the whole run, lent to each test (its pages
  closed after it, each in a context of its own). A test waits on a condition, never a bare pause: Playwright's
  wait_for_function, and `tests/web_browser.py`'s `poll()` (the server's side), `frames()` (the next paints),
  `settled()` (an animation ended) and `field_focused()` (a test that types waits for the field's `<input>` to hold
  the focus first). The manual's screenshots are PNGs taken in Chromium (`docs/manual/screenshots.py`).
- **The budget** (the user, 2026-11-04): each CI job of a selection, and each local run of `tests/select.py`, finishes in
  five minutes of wall clock (`BUDGET_S`), since a slower loop costs more than the bugs it catches. A slow run is a
  failed run: `--run` passes `--session-timeout=300` (pytest stops between tests and still prints the 15 slowest),
  kills pytest with its xdist workers 30 s later if a test is still running (`taskkill /T` on Windows, the process
  group elsewhere), and exits 3 for any run past the budget. Full runs have none, only their jobs' time limits. Over
  budget, in this order: one more job for the tier in `TIERS` (a full run has at most `MAX_JOBS` pytest jobs, which
  leaves room under GitHub's 20 at once); select better (a path that pulls in tests it can't affect gets a narrower
  rule); then make the slow tests cheaper: the
  presenter harness instead of a browser, one shared setup (a module-scoped fixture, a fight folder copied rather
  than played to its state) instead of one per test, a parametrised table instead of a test per case, the property
  checked once rather than at every size or seed, an expensive exhaustive check marked `slow`. Never raise
  `BUDGET_S`, and don't drop a test that covers a spec scenario to get under it.
- **Full**: `uv run pytest -n auto --dist worksteal --full` (about 5,850 tests): the `slow` tests and every
  item of the editor's browse tests (without `--full`, `conftest.sample()` keeps the first of each key plus the first
  and last). Not a gate: the nightly run, a dispatch and the `full-tests` label use it; run it by hand only when chasing a failure.
- Every test runs under pytest-timeout (120 s, `pyproject.toml`); a test that legitimately runs longer carries
  `@pytest.mark.timeout(N)` with a comment saying why (`tests/test_timeouts.py` checks).
- **CI**: the next section.
- Layout rules are tests: `tests/test_layout.py` (import rules, no Textual anywhere, no test that waits a set time). There is no complexity or
  coupling gate (pyscn is an on-demand tool), and no test asserts wall-clock speed.

## CI

`.github/workflows/tests.yml` runs the selection on every pull request and on every push to `main`, and the full suite
nightly when `main` moved, on dispatch and on a PR labelled `full-tests`. A PR is merged when its `pytest` job is green
on its head commit. What isn't obvious:

- **The table is `TIERS` in `tests/select.py`**, jobs and workers per tier; the workflow holds no number.
  `uv run python tests/select.py --job core:2/4 --run` repeats a job here (its tests can differ a little from CI's,
  which splits by the recorded durations: a failed test's name is the surer way).
- **The browser jobs have two workers** each: some `web` tests wait on the client's paints and fail on a loaded machine.
  If they do, use fewer workers and more jobs, never a retry.
- **The durations travel as the run's artifact.** `plan` reads the last record from the cache and hands the same one to
  every job. A job reading the cache itself could get a newer record than its siblings, split differently, and leave a
  test that runs nowhere, with every job green. A full run on `main` refreshes the record; a cache unread for a week is
  deleted, and the split is then by count, less even but complete, until the next full run.
- **`pytest` reads the other jobs' results itself**, because GitHub counts a skipped job as passed, and skips the
  dependents of a failed one: without it, a failed `plan` would look green. The issue pipeline finds it by that name and
  ignores a skipped one, so no other job may be called `pytest`.
- **A label other than `full-tests`** starts a run that does nothing, in a concurrency group of its own: in the PR's
  group it would cancel the tests going on. For the same reason no job has a group of its own.
- **A push to `main`** is compared with the commit `main` was at before, and never cancelled, or its paths would go
  untested. What the issue pipeline merges starts no run (a push made with `GITHUB_TOKEN`): the nightly run tests it.
- **A fork's green check proves nothing by itself**: a PR carries its own copy of the workflow and of the tests, so read
  its diff before merging. Its runs get no secret and a read-only token, and wait for the owner's approval (Settings,
  Actions, General).
- **The runner is Linux**: path case and CRLF assumptions that Windows or macOS forgive fail there.
- When Actions is down, the tiers can be run here one `--job` at a time, and the owner decides on that.

## The issue pipeline

An issue goes from the `to do` label to a merged PR in GitHub Actions (behaviour: the `issue-pipeline` spec). The steps
are in `.github/issue-pipeline/pipeline.py`, Claude's instructions beside it, one Markdown file per stage. What isn't
obvious:

- **Two workflows.** `.github/workflows/issue-router.yml` reads the event and dispatches
  `.github/workflows/issue-agent.yml`. On a PR's own events the Claude action treats Claude's PR as an outsider's: it
  denies `uv` and pytest and puts `.claude/` back to main's. A dispatch has neither problem, and always runs main's files.
- **Two tokens.** Claude pushes and opens the PR as the Claude app, since what `GITHUB_TOKEN` pushes starts no test run,
  and a PR of your own couldn't be approved by you. The router, the merge and the archive use `GITHUB_TOKEN`.
- **The app's token lasts an hour.** A longer session commits and ends; the "Deliver" step pushes with a new one.
- **The state is on GitHub**: the labels, the branch `changes/issue-<number>`, the PR. Nothing else is remembered between
  runs, so any stage can be started by hand: `gh workflow run issue-agent.yml -f stage=spec -f issue=12`.
- **It's a public repository.** Only the owner's labels, comments and reviews count, and only the owner's and Claude's
  words are given to Claude, besides the issue itself: read someone else's issue before labelling it.
- Setup: the Claude GitHub App on the repository, the secret `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`, valid
  a year), the labels `to do`, `small` and `spec approved`. The runs use the subscription's limits.

## Tests never read `data/`

`conftest.py` sets `FIGHTS_DATA` (which `paths.DATA` honours) to `tests/fixtures/data/`, a test-owned snapshot laid
out like `data/`, before anything imports `fights`; only `tests/test_shipped_data.py` reads the real data
(`paths.SHIPPED`), and only for validity. A content edit must never fail the suite. A test that needs a new kind of
fixture adds it there under a name that says what it is for, or builds a synthetic sheet. Fixture files keep readable
stems (`aida_grassi.json` is "Aida Grassi") while shipped files are uuids: tests assert ids (the file stem), and
spawned creatures have uuid ids.

That root has no `settings/` folder, so it is one implicit setting, `default`, and every program run in a test
activates it unchanged. Inheritance is tested on `tests/fixtures/settings/` (`base`, a `child` extending it, child the
default): a test copies it into `tmp_path` and points `paths.DATA` at the copy (the `tree` fixture of
`tests/test_settings.py`). Every program a test runs activates a setting; `conftest.py` puts the constants back
afterwards (`settings.snapshot()` / `restore()`). `test_shipped_data.py` checks each shipped setting's merged library.

## One fight per test, in `tmp_path`

An autouse `_fight` fixture opens a fight in `tmp_path / "fight"`; `R.CLI_FIGHT` and `fight.LOG_DIR` point into
`tmp_path` too, so nothing reaches `data/`. `make_char("A", stats=, actions=, current=)` writes a synthetic sheet
(`A.json`: the id is the name, `file=` makes it another stem), joins it to the test's fight and returns a live view of
its status. A sheet dict built by hand needs an `_id` (`R.fid()` has no fallback). Helpers: `arrange()` and `only()`
for positions and the scene, `clinch()`, `pin()` and `grapple()` for relations, `saved_status()` and `state_of()` to
read `fight.state` back. Actions: `conftest.action(**kw)` builds a minimal strike in the step shape (`damage=`,
`on_hit=`, `roll=`, `before=`, `on_miss=`, lists of steps), `tweak()` edits one step; a hand-written old-style dict
goes through `migrate_action()` first, since the engine reads only the new shape.

An autouse `_flat_map` fixture makes a missing `map_3d` read as false (`settings.MAP_3D_DEFAULT`): fights open on
the flat map in tests unless one turns the 3D view on; a test of the shipped default (true) takes `shipped_3d_default`.

## Dice are named, not ordered

`ScriptedDice` (`dice.Scripted`) serves rolls by name from `dice.ROLLS`, so reordering the engine's draws breaks
nothing:

- `ScriptedDice({"attack": 6, "defense": 5, "damage": 3})` is a jab that hits for 3. A damage, heal, hold, cell or fall
  roll is scripted as its total, checked against its spec.
- A list is consumed in the order that name is rolled; `"name:who"` (a fighter's name or id) is used before the plain
  key, which tells two clinchers' `defense` apart; `always(v)` never runs out.
- An unscripted roll fails the test (`UnscriptedRoll`, naming what is scripted) unless `otherwise=` gives a `Dice` or a
  face; `ties=` scripts tie-breaks.
- A scripted value never rolled fails the test at the end (an autouse check), unless `spare=True`; give a reason. A
  value outside the die fails at once.

`spread` is rolled by a burning fighter's clinch partner at the end of the burning fighter's turn. The fire-and-water
cells are `tests/fixtures/data/maps/elemental_yard.json`.

Assert on events, not strings: `out.has(EV.Down, who="B")`, `out.first(EV.Moved, phase="before")`. Where the narrator's
JSON is the subject, use `conftest.rec(out)` (what the command line prints). `tests/test_events.py` checks every event
type has its template, round-trips JSON and carries no digit in a notice.

## Snapshots

Reference values use syrupy with the JSON extension, one readable file per assertion under `tests/__snapshots__/`:
`test_frozen_ai.py` (the AI's suggestions and duels), `test_narration_golden.py` (the narrator's words and the command
line's JSON on seeded fights), `test_steps_golden.py` (every fixture action's outcomes on seeds 0 to 19 plus hand-made
scenes) and `test_viewport.py`. Update a snapshot only on purpose, for that one file, never under `-n`:
`uv run pytest tests/test_frozen_ai.py --snapshot-update`. A narration or step snapshot that changes means a
player-visible change: it needs the change's say-so. The AI's snapshots are a tripwire: refreeze after an intended
AI change with the one command above, no justification and no rerating (`docs/dev/ai.md`).

### Textual's behaviours, frozen

Until v3 the kit's behaviours (a list's keys, a tree's cursor, a field's text, the selector's halves, a log's scroll,
...) were held equal to Textual's widgets by driving both with the same inputs. Before Textual was removed, its side
was recorded as syrupy snapshots (`tests/frozen.py`; one `.ambr` per file: `test_presenters`, `test_kit_components`,
`test_kit_fight`, `test_kit_maps`, `test_world_frozen`, `test_web_shell`, `test_web_replay`): a trace of one line per
input, `"<input>: <state>"`, which `frozen.check(snapshot, inputs, kit)` compares with the kit's states, naming the
input and both states on a difference. They are plain references now: Textual is gone, so they can't be recorded
from it again (the code that recorded them is at the tag `v2-last`). After an intended change to a behaviour,
refresh that file's snapshots alone (`uv run pytest tests/test_presenters.py --snapshot-update`, never under `-n`)
and say why in the change.

## The screens' tests

Every screen is a presenter, tested in `tests/present.py`'s harness (no browser, no marker: keys, clicks, the view by
id, a manual clock, workers in step; see [presenters.md](presenters.md)). Nothing runs by itself, so a test asserts at
once after the step that causes it.

- **No test waits real time.** The harness's `advance(seconds)` runs what falls due; `tests/fight_harness.py`'s
  `ManualTimers` is that clock in the old tests' shape. "It won't happen" is asserted on the state that rules it out
  (no timer armed), never by waiting. `test_layout.py` refuses a timed wait.
- **The old tests' shape.** `tests/fight_harness.py`'s `RecordingFight` (a fight presenter that records what it
  plays) with `press()`, `settled()` (runs the workers), `until()` (the workers, then the clock a timer at a time; it
  fails when nothing is left to run), `start()` and `click()` on a `HarnessPilot`; `tests/editor_harness.py`'s
  `HarnessEditor` (`editor_app(d)`, the editor presenter on the model, its views in `tests/editor_views.py`) with
  `tree_to()`, `node_id()`, `tree_label()` and `tree_labels()` (a record or a kit node id: `group:sheet`,
  `folder:map:city`, `owner:<key>`, `action:<key>:<id>`, `map:<path>`), its nodes `NodeView`s.
- **A command line on the harness.** `served_fights(monkeypatch, apps)` (`tests/fight_harness.py`) replaces
  `serve_fight()`: `fight.main()` builds the fight it would serve and the test gets it (a scenario's slots are
  answered from a list). `served(monkeypatch, scripts, size)` (`tests/loop_scripts.py`) replaces `serve()`: the
  program runs in one Harness and each screen at the bottom of the stack is driven by the next script (a plain
  `script(h)` must end the screen; an async `script(presenter, pilot)` drives a fight's pilot); `flow_scripted()` and
  `world_scripted()` are the runs' and the world's names for it.
- Panel keys: `tests/panel_check.py` (`problems(presenter)`, `panels_of()`, `title_of()`, `shown_rows_of()`: reads the
  view only) is asked of each screen on the harness; `test_panel_keys.py` holds the static checks over every
  `Presenter` subclass, `test_panel_keys_fight.py` and `test_panel_keys_editor.py` open the screens and press the
  keys.
- The editor's rating runs only with the `rating` fixture; other editor tests leave
  `EditorPresenter.compute_rating` a no-op. The scenario form's difficulty panel likewise rates only with the
  `scenario_rating` fixture (conftest switches `ScenarioRating.auto` off otherwise: its playouts would load every test
  that opens a scenario).
- Two fight folders built alike are compared: build each with `FS.fight_setup()` from the same command line (its own
  `--logs`), never one session shared by both. A motion on the web host waits for its timer, which a test runs by hand
  (`maps["map"].on_timer("motion")`, then `drain_maps()`).
- No retry plugins; a flaky `web` test is fixed or skipped when it fails (rerun a suspect by hand,
  `uv run pytest -k NAME` in a shell loop).

The AI turn stream (ai-turn-stream) runs in the harness too, as one worker played to its end by `run_workers()`.
conftest's `_short_stream` sets `STREAM_AHEAD` to 1 for every test, since an all-AI fight would otherwise compute a
full stream of picks it mostly never plays (a tournament match ends where the stream can't see it): the round-robin
test went from 17 s to 49 s with the real 8. `tests/test_ai_stream.py` sets 8 back and holds the stream's own
scenarios; it counts suggest() calls through a spy (`deep=False` there: the mechanics don't need playouts), and its
identity test (`fight.commands` with the stream and without) plays out with a cheaper `AI.FIGHT`. A dice script
(`D.Scripted`) can't be copied, so a fight on scripted dice keeps the stream off (the old worker `ai`): the stream's
tests use plain seeded dice and initiative bonuses ten apart for the order.

### A browser smoke test per screen group

Every screen group keeps one `web` test that drives it in Chromium with keys and the mouse and checks the next paints
(the `web-app` spec; a test reads this table: one row per group, the file and the test in backticks):

| Screen group | File | Smoke test |
|---|---|---|
| the start menu | `tests/test_web_shell.py` | `test_keys_and_a_click_in_chromium` |
| the fight, its pickers and slots | `tests/test_web_fight.py` | `test_a_turn_in_chromium` |
| the tournament and its match | `tests/test_web_campaign_tournament.py` | `test_a_cup_in_chromium` |
| the campaign and its party | `tests/test_web_campaign_tournament.py` | `test_a_campaign_in_chromium` |
| the world, its places, peace, trade, talk, journal and saves | `tests/test_web_world.py` | `test_a_walk_in_chromium` |
| the DM view and DM app | `tests/test_web_client.py` | `test_the_dm_app_in_the_browser` |
| the editor's records | `tests/test_web_editor.py` | `test_the_editor_in_chromium` |
| the editor's maps, tilesets, scenarios, tournaments, campaigns and worlds | `tests/test_web_editor.py` | `test_the_painter_in_chromium` |

### The adapter's tests (v3-cutover)

When Textual was removed, the tests that started a Textual app (`tui_fight`, `tui_editor`) were deleted when they
proved only what Textual drew, or moved to the harness or a `web` test when they proved a behaviour:

- Deleted: the Textual test helpers (`tui.py`, the stress script), `test_tui.py`, the adapters' own tests
  (`test_fight_adapter.py`, `test_editor_adapter.py`), the side-by-side page's script, `test_ticks.py` (Textual's
  checkboxes), `test_editor_tree.py` (the presenter's tree held equal to Textual's), the tests of the old modules'
  re-exports, the log's mouse selection in Textual, the footer drawn headless, the light theme's tiles, the
  Textual-only start menu loop, the countdown under Textual's timers, and the shipped start-menu pictures redrawn
  from Textual.
- Moved: `test_world_adapter.py` became `tests/test_world_frozen.py` (its three behaviours frozen); the panel-key
  checks run on the harness over a Textual-free `tests/panel_check.py`; the fight's, the runs', the world's and the
  DM's `tui_fight` tests run on the harness through `served_fights()` and `served()`; the behaviour parity tests
  compare with the frozen snapshots.

## Benchmarks

Offline, not collected, hand-run tools: `tests/bench_grid.py --check` (suggestion timings per scene, and
`frozen_cases()` for the snapshot), `bench_quality.py --what versus` (mirror duels), `bench_rating.py`,
`bench_search.py` (playout candidates), `bench_fidelity.py`, `bench_data.py`, `bench_ui.py` (the web host's and
Chromium's timings of the screens, against the Textual figures kept as the bar; see [web.md](web.md)). No gate; odd AI behaviour is fixed as it shows up.

## The docs are tests too

`tests/test_docs.py` (core): every backticked code name and repository path in `docs/dev/*.md`, CLAUDE.md,
`openspec/config.yaml` and the agent file must exist (`ast` over `src/`, `tests/` and `docs/manual/*.py`; data ids
count); `docs/dev/` is a fixed set of files (no size budgets); a stale name in a spec is a warning. A false positive is fixed
by rewording, or one `THIRD_PARTY` entry. `tests/test_manual.py` checks the manual's generated sections, links, flags
and screenshots (PNGs; a `web` test shoots one recipe twice).
