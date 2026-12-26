# CLAUDE.md

Orientation for Claude Code (claude.ai/code). The reference is `docs/dev/architecture.md`; read it before changing the
code, then the `docs/dev/` file for the area.

## What this is

A dice-based brawl resolver for fiction. Characters are JSON sheets in `data/settings/modern-city/fighters/`; a fight is played one action at a time, on a
grid map, and every turn ends with a narrator's line in plain words. The program never decides when a fight ends; it
only raises flags. Its front end is the web: `uv run fight` serves the screens to a browser tab (the Textual UI ended
with v2, tag `v2-last`). Dependencies are managed with `uv` (add a package when it makes things better).

## The model (V2)

```
state = FightState(fighters by id, ground, traps, grapples, sides, turns, ...)   # a value, never mutated
why_not(state, command) -> None or a reason
resolve(state, command, dice) -> (new state, outcome with typed events)
narration: events -> summary / beat / narration line       ai: asks the rules what a move would do
```

Sheets and the common pools are read-only definitions; ids, not names, are the keys; range is derived from cells, and
clinch, pin and hold are `state.grapples`; an action is `requires` plus effect steps; dice are asked for by purpose,
so a test scripts `{"attack": 9}`. A `Session` (a fight folder: `fight.state` and the `fight.commands` log) is the one
mutable thing, so any fight replays, undoes or forks. Details and the module map: `docs/dev/architecture.md`.

## Layout

All the Python is the package `fights` under `src/`, installed by `uv sync` (editable). Modules import each other
package-qualified with short aliases (`from fights.engine import resolve as R`).

- `src/fights/fight.py`, `src/fights/editor.py`: the two command lines (`fight`, `editor`); each serves its program
  on the web host.
- `src/fights/present/`: presenters (every screen's state, keys and view in plain Python: the start menu, the fight,
  the runs, the world, the editor), tested in `tests/present.py`'s harness (`docs/dev/presenters.md`).
- `src/fights/web/`: the web front end (the host serving presenter programs to a browser tab, the server, the replay
  viewer, the committed client bundle); its client's sources are in `web/client/` (`docs/dev/web.md`, `docs/dev/ui.md`).
- `src/fights/engine/`: the rules and everything else free of the screens; `paths.py` is the single source of every
  default location (never build a path from a module's `__file__`).
- `data/settings/<setting>/` (one folder per setting, laid out alike: common actions, objects, creatures, fighters,
  maps, scenarios, tournaments, campaigns, tiles; `setting.json` names it, the setting it extends and what it hides):
  `base` holds the common pools and the tilesets, `modern-city` extends it with today's content and is the default
  (`data/settings.json`). Fight folders go in the saves root outside the checkout (`paths.SAVES`, optionally its
  own git repo: `fights-saves`). Then `tests/`, `docs/`,
  `openspec/`, and the `brawl-character` skill in `.claude/skills/`.
- Sheets, maps, scenarios, tournaments and tilesets are `<uuid4>.json` files; the command lines take display names
  (`"Aida Grassi"`, `--map Arena`) or paths.

## Commands

```bash
uv run fight                                           # the start menu in the browser; --scenario NAME, --resume DIR, ...
uv run fight --no-browser --port 8766 [--lan]          # only print the address (a free port by default)
uv run editor                                          # actions, sheets, creatures, objects, maps, scenarios, tilesets
uv run fight --setting base                            # every program takes --setting NAME (else $FIGHTS_SETTING, the default)
uv run fights-resolve act A jab B [--to 4,5] [--seed N]    # one action, outcome as JSON; options, status, undo, reset, ...
uv run fights-rating "Aida Grassi" -n 30               # strength rating;   fights-balance: lint and action figures
uv run fights-web --replay DIR                         # a fight folder replayed in the browser
uv run fights-web --icons --creature cyclops            # an icon as a fight draws it, redrawn on every save
uv run fights-saves where                              # the saves root; init, clone, migrate, sync: its own git repo
uv run python tests/select.py --touched [FILES] --run  # the touched test files, before a push (CI runs the rest)
uv run python schemas/generate.py                      # the data files' JSON Schemas (text editors), from the models
uv run ruff format . && uv run ruff check --fix .      # before every commit
```

Every flag of every command is in `docs/manual/command-line.md`.

## Where things live

- Behaviour: `openspec/specs/<capability>/spec.md` (`openspec list`, `/opsx:apply <name>`, `/opsx:archive`);
  `openspec/config.yaml` has the house rules every change follows.
- Players and creators: `docs/manual/` (start at its `README.md`); its key, field, step and event references are
  generated by `docs/manual/generate.py`, its screenshots by `docs/manual/screenshots.py`. A change that alters what
  they see updates the page and reruns both (`tests/test_manual.py` checks).
- Why the code is shaped this way, invariants, pitfalls, recipes: `docs/dev/`. Function-level facts are in the code and
  its docstrings. `tests/test_docs.py` fails on a stale backticked name or path there, here and in the house rules.
- Planned work: `openspec/changes/`; `next_features/` only for notes that aren't changes.

## Rules that bite

- Tests never read `data/`: `conftest.py` sets `FIGHTS_DATA` to `tests/fixtures/data/`, and opens a fight in `tmp_path`
  for every test. Use `make_char` or a fixture; only `tests/test_shipped_data.py` reads `data/`, for validity.
- Dice in tests are `ScriptedDice` by roll name; an unscripted roll or a scripted value never rolled fails the test.
- A screen's test runs its presenter on the harness (`tests/present.py`: synchronous, its own clock and workers, so
  it asserts at once). A test that drives the browser takes the `chromium` fixture and carries `web` (the conftest
  guard fails it otherwise); it waits on the client's paints, never a bare pause. A flaky `web` test is fixed or
  skipped when it fails.
- Textual's behaviours are frozen as syrupy snapshots (`tests/frozen.py`, `tests/__snapshots__/`): a reference, not a
  tripwire to silence. After an intended change, refresh that file's snapshots alone
  (`uv run pytest tests/test_presenters.py --snapshot-update`, never under `-n`).
- A new effect step, event type, condition or status key follows its recipe in `docs/dev/engine.md` and
  `docs/dev/narration.md`; the manual's generated lists refuse an undocumented one.
- A new `requires` key or step that needs setup is taught to `balance.scenario()`.
- A field or a validator added to `schema.py`: rerun `schemas/generate.py` (it names what it needs: a shape, a help
  text); `tests/test_json_schemas.py` checks.
- The narrator's `summary` has no digits and never says "turn".
- Editing base's common actions or objects (`data/settings/base/common/actions/`, `objects/`): mirror the folder into
  the skill's `references/common_actions/` / `references/common_objects/` (`test_shipped_data.py` checks); other
  settings' common files aren't mirrored.
- Nothing imports Textual (`rich` is the dependency); `src/fights/engine/` imports no presenter;
  `src/fights/present/` imports neither `fights.web`, `fights.fight` nor `fights.editor`; the web host imports no
  command line (`tests/test_layout.py` checks).
- The frozen AI snapshots are a tripwire: after an intended change to the AI's decisions, refreeze them with one
  command (`uv run pytest tests/test_frozen_ai.py --snapshot-update`, that file only, never under `-n`). No
  justification, no roster rerating, no strength or speed gate (the benchmarks in `tests/bench_*.py` are on demand).
- Code passes `ruff format` and `ruff check` with `ruff.toml` (annotations, Google docstrings, no magic values); a
  `# noqa: CODE` carries its reason on the line. pyscn is an on-demand tool, not a gate.
- Throwaway scripts and outputs go in `.scratch/` (gitignored); `.pyscn/` holds pyscn's reports only.
- Some files are CRLF in the working tree: scripts that patch files keep each file's own newline.
- Personal project: fast iterations and short lead times beat caution; if a bug happens, fix it. The gate is CI: a PR
  is merged when its `pytest` job is green on its head commit. Locally run only the touched test files
  (`tests/select.py --touched --run`, plus the files you name; `npm test` in `web/client/` when the client changed),
  never the whole selection. If you change behaviour outside an OpenSpec change, update the matching spec too.
- **The test budget: five minutes** for each CI job of a selection and for a local run, enforced by `tests/select.py`
  (stopped at the budget, exit 3, a failure). Fix it in this order: another job for the tier (`TIERS`, up to
  `MAX_JOBS`), a better selection (`RULES`), faster or smarter tests (the run prints the 15 slowest); never by raising
  `BUDGET_S`.

## Development workflow

Small work (fixes, polish, content, small features) goes straight to `main`: no OpenSpec change, no PR. Run the touched
test files, push, then look at the push's test run on `main` and fix a failure with another commit. A bigger feature gets an OpenSpec change (full artifacts: proposal, design, delta specs, tasks; every Scenario of an ADDED or
MODIFIED requirement gets a test). Implementing it (`/opsx:apply <name>`) is delegated: spawn one `change-implementer`
subagent (`.claude/agents/change-implementer.md`) with the change name; don't implement it in this session. One pass in
its own worktree and branch `changes/<name>`: implement, tests per spec scenario, the touched test files green, ruff;
then a PR, merged when its `pytest` job is green (every PR runs its selection; the `full-tests` label asks for the full
suite; `lint` doesn't block: `docs/dev/testing.md`, "CI"). Relay the PR URL. Archiving (`/opsx:archive`) happens after the merge, not
in the PR; the change's artifacts are committed first.

An issue labelled `to do` takes the same road in GitHub Actions (spec, discussion, PR, your approval, merge, archive;
`small` skips the spec): `docs/dev/testing.md`, "The issue pipeline".
