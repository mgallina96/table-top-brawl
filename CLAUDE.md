# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A dice-based brawl resolver for fiction. It lives inside an Obsidian vault (`../People`, `../Scenes`, `../Clubs` are sibling note folders). `src/fights/engine/resolve.py` (run as `uv run fights-resolve`) is a single-file CLI that resolves **one action at a time** between characters stored as JSON sheets in `data/fighters/`. Sheets are only definitions: each fight keeps everyone's `current_status` and the ground in its own folder (`fight.state`, see **Fight state**); `src/fights/engine/resolve.py` updates that state and prints outcome JSON for a narrator to turn into prose. It never decides when a fight ends; it only raises flags.

The layout: all the program's Python is the package `fights` under `src/` (`src/fights/`), installed in editable mode by `uv sync` (build backend `uv_build`), with the tests in `tests/`. The two apps are `src/fights/fight.py` and `src/fights/editor.py`; the engine package `src/fights/engine/` (`resolve`, `ai`, `rating`, `balance`, `schema`, `vocab`, `tilesets`, `objectives`, `tournament`, `state` (the fight as a value: `FightState`, `Fighter`, `Command`, `Library`), `session` (`Session`: the state kept in `fight.state` and `fight.commands`) and `paths.py`, the single source of every default location: the modules set their own constants such as `R.COMMON_PATH`, `R.MAPS_PATH`, `R.CLI_FIGHT`, `fight.LOG_DIR` from it; its `ROOT` is the project folder, three levels above it); the UI package `src/fights/ui/` (`mapview.py` and `ticks.py`, shared; each app's areas, a subpackage each: `editor/*.py` (the tree, the map, scenario, tileset, object and record forms) reached as `app.map_form`, `app.records`, ..., and `fight/*.py` (the map pane, the log, the roster, the turn panel, auto-play, undo, the layout) reached as `app.board`, `app.actions`, ...: tests call `app.<area>.<method>()`); and every data folder under `data/` at the project folder's root: `data/common/{actions,objects,creatures}/`, `data/fighters/`, `data/maps/`, `data/scenarios/`, `data/tournaments/`, `data/tiles/`, and `data/logs/` (fight logs and folders, gitignored). No `.py` file stays at the root. Modules import each other package-qualified with short aliases (`from fights.engine import resolve as R`, `from fights.engine import ai as AI`, `from fights.ui import mapview as MV`, `from fights import fight as F`). The programs are the entry points `fight`, `editor`, `fights-resolve`, `fights-rating`, `fights-balance` and `fights-uuid-names` (`uv run fight ...`), and run as modules too (`uv run python -m fights.engine.resolve`, `python -m fights.fight`). The scripts `docs/manual/generate.py`, `docs/manual/screenshots.py`, `tests/bench_*.py` and the skill's `build_character.py` stay scripts (`uv run python <path>`) and import `fights`. After pulling a change to `pyproject.toml`, run `uv sync`. Sheets, maps, scenarios, tournaments and tilesets are `<uuid4>.json` files (`src/fights/engine/filenames.py`; the editor's New/Copy make them, Export writes a readable copy to `data/exports/`, `fights-uuid-names` renames hand-dropped files and fixes links); the command lines take display names (`"Aida Grassi"`, `--map Arena`) or paths. Scenario files name sheets as `fighters/<uuid>.json` and maps by file name; those resolve against `data/`.

Dependencies are managed with `uv`; add a package when it makes things better (the project started as a claude.ai skill, hence the old stdlib-only habit, but it no longer is one). Keep the engine modules (`src/fights/engine/resolve.py`, `ai.py`, `rating.py`, `balance.py`, `schema.py`, `vocab.py`, `tilesets.py`, `objectives.py`, `tournament.py`, `state.py`, `session.py`) free of Textual and UI code. `fights.fight` and `fights.editor` are Textual TUIs on top of them (`src/fights/ui/mapview.py` is the fight screen's map: the widget, the drawing, the window, the overview; `fight.py` re-exports it). Runtime dependencies: Textual, pydantic (`src/fights/engine/schema.py`) and wcwidth (a tileset's glyphs must be single-width). Tests are pytest (dev dependency) in `tests/`, run in tiers (the tests keep their state per process, so they run the same in parallel or not): `uv run python tests/select.py --run` runs what a branch's changed paths need, the core (every test that is neither `tui_editor`, `tui_fight` nor `slow`: about 2100 tests, 35 s with 16 workers) plus the UI groups those paths can affect; `uv run pytest -n auto --dist worksteal --full` runs everything (about 2600 tests, 3 minutes with 16 workers: the `slow` statistical tests, and every item of the browse tests, which sample without `--full`). A test that starts an app must carry `tui_editor` (EditorApp) or `tui_fight` (any other app): `conftest.py`'s guard fails it otherwise. Add `--full` only when a change's tasks ask for it; the nightly run and the `full-tests` label cover the rest. CI runs the selection on a PR (the `full-tests` label: everything), the full suite nightly when `main` moved, nothing on a push to `main` (details in `docs/dev/testing.md`). Some files are CRLF in the working tree (git autocrlf): scripts that patch files must keep each file's own newline (read bytes, detect `\r\n`). There is no build step beyond `uv sync` (editable install). The code is lint-clean: `uv run ruff format --check .` and `uv run ruff check .` report nothing (`ruff.toml`: line length 120, py314, Google docstrings, annotations everywhere; `tests/` excluded), and CI's `lint` job checks both on every PR. The whole-tree `ruff format` commit is listed in `.git-blame-ignore-revs` (`git config blame.ignoreRevsFile .git-blame-ignore-revs`). No function in `src/` is above pyscn complexity 19 (`tests/test_layout.py` checks it with `pyscn analyze --select complexity src`).

Tests never read the content of `data/`: `conftest.py` sets `FIGHTS_DATA` (which `paths.DATA` honours) to `tests/fixtures/data/`, a test-owned snapshot, before anything imports `fights`; only `tests/test_shipped_data.py` reads the real data (`paths.SHIPPED`), for validity only. Tests never write `data/fighters/*.json`, `data/common/*` or a real fight folder, by construction: `conftest.py`'s autouse `_fight` opens a fight in `tmp_path / "fight"` for every test (`R.CLI_FIGHT` and `fight.LOG_DIR` point into `tmp_path` too), `make_char` builds synthetic sheets there, and the dice are `ScriptedDice`, scripted by roll name (`{"attack": 6, "defense": 5, "damage": 3}`, never a draw order): a roll the script doesn't cover fails the test (`UnscriptedRoll`, unless `otherwise=`), and so does a value never rolled (`LeftoverRolls`, unless `spare=True`); details in `docs/dev/testing.md`. TUI tests never assert right after a bare `pilot.pause()` or a timed pause: they wait through `tests/tui.py` (`until()`, `settled()`, `press()`, `click()`, `start()`); a fight whose AI plays itself is never settled, so wait for its effect with `until()`. No test waits real time for an app's timer or to see that something didn't happen: `ManualTimers` (`tests/tui.py`) puts the timers and clock in the test's hand, and "won't happen" is asserted on the state that rules it out (`test_layout.py` refuses a timed `pilot.pause()`). `tests/stress.sh 3` (`STRESS_WORKERS=8` on this machine) is a diagnostic, not a step: run it when a TUI test fails in a full run or in CI but passes alone (to reproduce it), or after changing `tests/tui.py`'s waiting helpers; adding or changing a TUI test doesn't need it, since the tests never race real time. No retry plugins. What each test file covers, and the offline benchmarks (`tests/bench_*.py`), and the syrupy snapshot tests (`tests/__snapshots__/`), are in `docs/dev/testing.md`.

Specs and planned work live in `openspec/` (OpenSpec, `spec-driven` schema). `openspec/specs/<capability>/spec.md` describes today's behaviour (action-resolution, grid-movement, grappling, compulsion, objects, creatures, data-validation, narration-output, resolve-cli, fight-state, scenarios, balance-analysis, fight-ai, strength-rating, fight-screen, editor, test-suite, user-docs); `openspec/changes/<name>/` holds each planned change (proposal, design, delta specs, tasks): `openspec list`, `openspec show <name>`, `/opsx:apply <name>` to implement one, `/opsx:archive` when it lands (merges its delta into the specs). `openspec/config.yaml` carries the house rules every change follows. If you change behaviour outside a change, update the matching spec too. `next_features/` keeps two notes that aren't changes: a data balance review (design decisions) and faster simulations (only if ratings get slow).

## Commands

```bash
# A, B, C: a fighter's name ("Aida Grassi", any case) or a sheet file; --map NAME|FILE goes before the command
uv run fights-resolve range A B striking                 # apart|striking|clinch: places them to match
uv run fights-resolve --map "The Bar" place A 3,4 [--with B]   # put a fighter on a cell (0,0 = top-left)
uv run fights-resolve initiative "Aida Grassi" "Zoya Mitchell"  # d10 + initiative, prints turn order
uv run fights-resolve options A B [--with C] --env wall  # usable actions + reason each other one is blocked
uv run fights-resolve act A ACTION_ID B [--with C ...] [--env wall,blinding] [--seed N] [--dry-run] [--force]
uv run fights-resolve act A jab B --to 4,5               # move first (free, up to speed), then act; --away X,Y: where a slip-away ends
uv run fights-resolve act A goad B --with C --compel-target "C Name"   # compel target "choose"
uv run fights-resolve act A pick_up --object '{"name":"beer bottle","tags":["light","swingable","throwable","breakable"]}'
uv run fights-resolve status A B
uv run fights-resolve status data/fighters/*.json --prose [--actor NAME]   # where everyone is, in words (writes nothing)
uv run fights-resolve reset A B                          # fresh again in the CLI fight; empties its ground
uv run fights-resolve undo                               # takes the last change of the fight back (fight.commands)
uv run fights-resolve --fight data/logs/bar act A jab B  # another fight's state (default data/logs/cli/)
uv run fights-uuid-names [--data DIR] [--logs DIR] [--dry-run]   # give hand-dropped sheets/maps/scenarios/... uuid names, fix the links
```

Interactive fight screen (details in `docs/dev/fight-screen.md`):

```bash
uv run fight data/fighters/*.json [--creature wolf --creature wolf] [--env wall,blinding] [--seed N] [--map Arena | --maps DIR] [--place NAME=X,Y ...] [--zone SIDE=X1,Y1,X2,Y2 ...] [--auto-place] [--tiles dark|light|ascii|NAME|PATH]
uv run fight --resume data/logs/<date>_<time> [SHEET ...] [--side NAME=SIDE] [--env ...] [--reset]   # go on with a fight (--reset: start it over)
uv run fight "Aida Grassi" "Zoya Mitchell" --map Arena --tiles light --auto "Zoya Mitchell" --delay 0.4   # sheets/maps/tilesets by name; the AI plays Zoya (repeatable), 0.4 s before each AI turn
uv run fight --scenario "Dogs in the Alley" [A B] [--scenarios DIR] [--fighters DIR]   # a scenario; the sheets fill its slots
uv run fight                                                        # no sheets: the scenario picker (data/scenarios/)
uv run fight --tournament "Back Alley Cup" [--tournaments DIR] [--seed N] [--auto NAME ...]   # a knockout tournament (data/tournaments/): the bracket, then each match
uv run fight --resume data/logs/<date>_<time>_tournament           # a tournament goes on: its bracket, or the match under way
```

Action editor and balance figures:

```bash
uv run editor [--common DIR] [--creatures DIR] [--objects DIR] [--fighters DIR] [--maps DIR] [--scenarios DIR] [--tournaments DIR] [--tilesets DIR] [--mirror DIR | --no-mirror] [--tiles dark|light|ascii|PATH]
uv run fights-balance [--attacker 5|SHEET] [--defender 5|SHEET] [--category strike] [--sheet SHEET ...] [-n N]
uv run fights-rating "Aida Grassi" --creature wolf --level 5 [-n N] [-j JOBS] [--report]
```

## Reference

The detailed developer reference lives in `docs/dev/`. Read the file for the area you're touching before changing it (they aren't loaded automatically). Behaviour is specified in `openspec/specs/<capability>/spec.md`; these files hold the implementation details (function names, caches, constants, test hooks).

- `docs/dev/testing.md`: `ScriptedDice` (named rolls), what each test file covers, the benchmarks and the TUI test helpers
- `docs/dev/cli.md`: `src/fights/engine/resolve.py` options and errors, `--with`, library use
- `docs/dev/engine.md`: schema, common data folders, sheets, fight state, the action DSL, submissions, interrupts, compulsion, the turn model, conditions, down/dead, objects, creatures, fixed creatures
- `docs/dev/grid.md`: maps, movement, terrain, traps, movement actions, flanking, drag, charge, landing
- `docs/dev/narration.md`: the output contract (`summary`, `beat`, flags) and the map in words
- `docs/dev/fight-screen.md`: `fight.py` (its parts in `src/fights/ui/fight/*.py`): logs and fight folders, resume, placement, map picker, keys, layout, roster, the log strip, toasts, the mid-fight roster
- `docs/dev/map-drawing.md`: tiles, overlays, motion, callouts
- `docs/dev/scenarios.md`: scenarios, objectives and waves, tournaments (files, eligibility, the draw, the state)
- `docs/dev/ai.md`: `src/fights/engine/ai.py`: scoring, moves, budgets, stall pressure, lookahead, auto-play
- `docs/dev/rating.md`: `src/fights/engine/rating.py`, the strength rating
- `docs/dev/balance.md`: `src/fights/engine/balance.py`: lint and action analysis
- `docs/dev/editor.md`: `editor.py`: actions, sheets, creatures, objects, maps, scenarios, tilesets; New / Copy / Delete (forms in `src/fights/ui/editor/*.py`)

The user manual (players and creators) is `docs/manual/` (start at `docs/manual/README.md`); its key and field references are generated by `docs/manual/generate.py` and its screenshots by `docs/manual/screenshots.py` (offline, headless). A change that alters what a player or creator sees updates the manual page and reruns both scripts as needed (house rule in `openspec/config.yaml`; `tests/test_manual.py` checks it).

When a change adds or alters behaviour, put the details in the matching `docs/dev/` file (and the spec), not here: this file stays an orientation.

## Rules that bite

- Personal project: a fast development loop beats catching every bug. Prefer targeted checks to full runs and gates, and fix what shows up in play.
- Tests never depend on what `data/` contains: a content edit must never fail the suite. New tests use `make_char` or `tests/fixtures/data/` (add a fixture there under a name that says what it's for); only `tests/test_shipped_data.py` reads the real data, and only checks it is valid.
- A new action field does nothing until `src/fights/engine/resolve.py` handles it, and it is rejected until it is in `schema.Action` (or the nested model). A new `requires` key or a mechanic that needs setup must be taught to `balance.scenario()` (`test_scenarios_make_every_shipped_action_legal`).
- A new rule that rolls a die asks `dice.roll(name, who, spec)` with a name it adds to `dice.ROLLS` (`src/fights/engine/dice.py`; the table in `docs/dev/engine.md`); no rule calls `randint()` itself.
- A new condition: update `CONDITIONS` (`src/fights/engine/vocab.py`), `BEAT_COND` and possibly `STANCES` together.
- A new status key must be read with `.get()` (real sheets don't have it), and copied by `copy_status()` (`src/fights/engine/state.py`) when it nests (a dict or list).
- Fighters are referred to by `R.fid(c)` (the sheet file's stem, `c["_id"]`), never by name, in the fight state, outcomes, flags (`<id>:<tag>`) and every map keyed by fighter; names are display only (the summary, the beat, logs). A sheet built in memory needs an `_id`. Details: **Fighter ids** in `docs/dev/engine.md`.
- The narrator's `summary` has no numbers and never says "turn": a new flag or field that carries a number must be reworded in `summary()`.
- Editing `data/common/actions/` or `data/common/objects/`: mirror the folder into the `brawl-character` skill's `references/common_actions/` / `references/common_objects/` (`test_shipped_data.py` checks it).
- A new default location goes in `src/fights/engine/paths.py` and the module's constant is set from it; never build a path from a module's own `__file__` (it would point into `src/fights/engine/` or `src/fights/ui/`: `tests/test_layout.py` checks). `src/fights/engine/` never imports Textual (`test_layout.py` checks that too).
- `src/fights/ui/editor/` never imports `fights.ui.fight` or `fights.fight`, and `src/fights/ui/fight/` never imports `fights.ui.editor` or `fights.editor` (any import, lazy or `TYPE_CHECKING` too: `test_layout.py` checks); code both apps need goes in `src/fights/ui/` itself or the engine.
- A change to the AI's decisions refreezes the AI reference snapshots (`uv run pytest tests/test_frozen_ai.py --snapshot-update`: that file only, never under `-n`) in the commit that changes behaviour on purpose, says so in the PR, and reruns the roster ratings (recording the levels in the change). `tests/test_frozen_ai.py` fails on any AI change nobody meant. The strength gate (`tests/bench_quality.py --what versus`) and the timing benchmarks (`bench_grid.py --check`) are on-demand tools, not requirements: odd AI behaviour gets fixed as it shows up in play.
- If you change behaviour outside an OpenSpec change, update the matching spec too.
- Throwaway scripts and outputs (one-off checks, map generators, profiles, durations) go in `.scratch/` (gitignored); `.pyscn/` holds pyscn's reports only.
- New code passes `ruff format` and `ruff check` with the repository's `ruff.toml` (annotations, Google docstrings, no magic values, keyword-only flags); a `# noqa: CODE` carries its reason on the line, and an ignore in `ruff.toml` is only for a house convention, with a comment. Keep every function at pyscn complexity 19 or less: split it into well-named helpers. No class above pyscn CBO 20, and `EditorApp` and `FightApp` at 15 or less (`test_class_coupling_bound`): new app code goes in the area it belongs to.

## Development workflow

Implementing an OpenSpec change (`/opsx:apply <name>` or the `openspec-apply-change` skill) is always delegated: after selecting the change, don't implement it in this session. Spawn one `change-implementer` subagent (`.claude/agents/change-implementer.md`) with the change name. It works in its own worktree and branch `changes/<name>` (from `origin/main`), writes or updates the tests from the change's specs, implements it, runs a quality pass (main is always clean, so any finding on the branch is the branch's to fix: `ruff format --check .` and `ruff check .` report nothing, and `pyscn analyze src` grades B or better with `.pyscn.toml` as it is, improved from its suggestions when it drops; `.pyscn/` is gitignored), reruns the whole suite (looping back to the quality pass on a failure), then pushes, opens a GitHub PR titled with the change name and a short summary, and fixes CI until it is green. `.github/workflows/tests.yml` runs the selection (`tests/select.py`) on every PR, the full suite with the `full-tests` label, and nightly on `main`. Relay the PR URL when it finishes. Archiving (`/opsx:archive`) happens after the PR is merged, not in the PR. The change's artifacts must be committed on main first, since the worktree starts from there.
