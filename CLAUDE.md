# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A dice-based brawl resolver for fiction. It lives inside an Obsidian vault (`../People`, `../Scenes`, `../Clubs` are sibling note folders). `resolve.py` is a single-file CLI that resolves **one action at a time** between characters stored as JSON sheets in `fighters/`. Sheets are only definitions: each fight keeps everyone's `current_status` and the ground in its own folder (`fight.state`, see **Fight state**); `resolve.py` updates that state and prints outcome JSON for a narrator to turn into prose. It never decides when a fight ends; it only raises flags.

Dependencies are managed with `uv`; add a package when it makes things better (the project started as a claude.ai skill, hence the old stdlib-only habit, but it no longer is one). Keep the engine modules (`resolve.py`, `ai.py`, `rating.py`, `balance.py`, `schema.py`, `vocab.py`, `tilesets.py`, `objectives.py`) free of Textual and UI code. `fight.py` and `editor.py` are Textual TUIs on top of them (`mapview.py` is the fight screen's map: the widget, the drawing, the window, the overview; `fight.py` re-exports it). Runtime dependencies: Textual, pydantic (`schema.py`) and wcwidth (a tileset's glyphs must be single-width). Tests are pytest (dev dependency) in `tests/`: `uv run pytest`, or `uv run pytest -n auto` (pytest-xdist: every test file in parallel, about 35 s instead of 3 minutes; the tests keep their state per process, so they run the same either way). Some files are CRLF in the working tree (git autocrlf): scripts that patch files must keep each file's own newline (read bytes, detect `\r\n`). There is no build step; `ruff` is a dev dependency but not configured or enforced yet (the `add-ruff-lint` change in `openspec/changes/`).

Tests never write `fighters/*.json`, `common_*` or a real fight folder, by construction: `conftest.py`'s autouse `_fight` opens a fight in `tmp_path / "fight"` for every test (`R.CLI_FIGHT` and `fight.LOG_DIR` point into `tmp_path` too), `make_char` builds synthetic sheets there, and the RNG is a `ScriptedRNG` whose queued `randint` values are consumed in the order `resolve()` draws them (the full draw order is in `docs/dev/testing.md`). TUI tests never assert right after a bare `pilot.pause()` or a timed pause: they wait through `tests/tui.py` (`until()`, `settled()`, `press()`, `click()`, `start()`); a fight whose AI plays itself is never settled, so wait for its effect with `until()`. Run `tests/stress.sh [N]` after touching the TUI tests; no retry plugins. What each test file covers, and the offline benchmarks (`tests/bench_*.py`, `frozen_ai.json`), are in `docs/dev/testing.md`.

Specs and planned work live in `openspec/` (OpenSpec, `spec-driven` schema). `openspec/specs/<capability>/spec.md` describes today's behaviour (action-resolution, grid-movement, grappling, compulsion, objects, creatures, data-validation, narration-output, resolve-cli, balance-analysis, fight-ai, strength-rating, fight-screen, editor); `openspec/changes/<name>/` holds each planned change (proposal, design, delta specs, tasks): `openspec list`, `openspec show <name>`, `/opsx:apply <name>` to implement one, `/opsx:archive` when it lands (merges its delta into the specs). `openspec/config.yaml` carries the house rules every change follows. If you change behaviour outside a change, update the matching spec too. `next_features/` keeps two notes that aren't changes: a data balance review (design decisions) and faster simulations (only if ratings get slow).

## Commands

```bash
uv run python resolve.py range fighters/a.json fighters/b.json striking   # apart|striking|clinch: places them to match
uv run python resolve.py place fighters/a.json 3,4 [--with fighters/b.json]   # put a fighter on a cell (0,0 = top-left)
uv run python resolve.py initiative fighters/a.json fighters/b.json       # d10 + initiative, prints turn order
uv run python resolve.py options fighters/a.json fighters/b.json [--with c.json] --env wall   # usable actions + reason each other one is blocked
uv run python resolve.py act fighters/a.json ACTION_ID fighters/b.json [--with fighters/c.json ...] [--env wall,blinding] [--seed N] [--dry-run] [--force]
uv run python resolve.py act fighters/a.json jab fighters/b.json --to 4,5     # move first (free, up to speed), then act; --away X,Y: where a slip-away ends
uv run python resolve.py act fighters/a.json goad fighters/b.json --with fighters/c.json --compel-target "C Name"   # compel target "choose"
uv run python resolve.py act fighters/a.json pick_up --object '{"name":"beer bottle","tags":["light","swingable","throwable","breakable"]}'
uv run python resolve.py status fighters/a.json fighters/b.json
uv run python resolve.py status fighters/*.json --prose [--actor NAME]   # where everyone is, in words (writes nothing)
uv run python resolve.py reset fighters/a.json fighters/b.json            # fresh again in the CLI fight; empties its ground
uv run python resolve.py --fight logs/bar act fighters/a.json jab fighters/b.json   # another fight's state (default logs/cli/)
```

Interactive fight screen (details in `docs/dev/fight-screen.md`):

```bash
uv run python fight.py fighters/*.json [--creature wolf --creature wolf] [--env wall,blinding] [--seed N] [--map maps/arena.json | --maps DIR] [--place NAME=X,Y ...] [--zone SIDE=X1,Y1,X2,Y2 ...] [--auto-place] [--tiles dark|light|ascii|PATH]
uv run python fight.py --resume logs/<date>_<time> [more.json ...] [--side NAME=SIDE] [--env ...] [--reset]   # go on with a fight (--reset: start it over)
uv run python fight.py fighters/a.json fighters/b.json --auto B --delay 0.4   # the AI plays B (repeatable), 0.4 s before each AI turn
uv run python fight.py --scenario dogs_in_the_alley [fighters/a.json fighters/b.json] [--scenarios DIR] [--fighters DIR]   # a scenario; the sheets fill its slots
uv run python fight.py                                                        # no sheets: the scenario picker (scenarios/)
```

Action editor and balance figures:

```bash
uv run python editor.py [--common DIR] [--creatures DIR] [--fighters DIR] [--maps DIR] [--scenarios DIR] [--mirror DIR | --no-mirror] [--tiles dark|light|ascii|PATH]
uv run python balance.py [--attacker 5|SHEET] [--defender 5|SHEET] [--category strike] [--sheet SHEET ...] [-n N]
uv run python rating.py fighters/x.json --creature wolf --level 5 [-n N] [-j JOBS] [--report]
```

## Reference

The detailed developer reference lives in `docs/dev/`. Read the file for the area you're touching before changing it (they aren't loaded automatically). Behaviour is specified in `openspec/specs/<capability>/spec.md`; these files hold the implementation details (function names, caches, constants, test hooks).

- `docs/dev/testing.md`: the `ScriptedRNG` draw order, what each test file covers, the benchmarks and the TUI test helpers
- `docs/dev/cli.md`: `resolve.py` options and errors, `--with`, library use
- `docs/dev/engine.md`: schema, common data folders, sheets, fight state, the action DSL, submissions, interrupts, compulsion, the turn model, conditions, down/dead, objects, creatures, fixed creatures
- `docs/dev/grid.md`: maps, movement, terrain, traps, movement actions, flanking, drag, charge, landing
- `docs/dev/narration.md`: the output contract (`summary`, `beat`, flags) and the map in words
- `docs/dev/fight-screen.md`: `fight.py`: logs and fight folders, resume, placement, map picker, keys, layout, roster, the log strip, toasts, the mid-fight roster
- `docs/dev/map-drawing.md`: tiles, overlays, motion, callouts
- `docs/dev/scenarios.md`: scenarios, objectives and waves
- `docs/dev/ai.md`: `ai.py`: scoring, moves, budgets, stall pressure, lookahead, auto-play
- `docs/dev/rating.md`: `rating.py`, the strength rating
- `docs/dev/balance.md`: `balance.py`: lint and action analysis
- `docs/dev/editor.md`: `editor.py`: actions, sheets, creatures, maps, scenarios

The user manual (players and creators) is `docs/manual/` (start at `docs/manual/README.md`); its key and field references are generated by `docs/manual/generate.py` and its screenshots by `docs/manual/screenshots.py` (offline, headless). A change that alters what a player or creator sees updates the manual page and reruns both scripts as needed (house rule in `openspec/config.yaml`; `tests/test_manual.py` checks it).

When a change adds or alters behaviour, put the details in the matching `docs/dev/` file (and the spec), not here: this file stays an orientation.

## Rules that bite

- A new action field does nothing until `resolve.py` handles it, and it is rejected until it is in `schema.Action` (or the nested model). A new `requires` key or a mechanic that needs setup must be taught to `balance.scenario()` (`test_scenarios_make_every_shipped_action_legal`).
- A new condition: update `CONDITIONS` (`vocab.py`), `BEAT_COND` and possibly `STANCES` together.
- A new status key must be read with `.get()` (real sheets don't have it).
- The narrator's `summary` has no numbers and never says "turn": a new flag or field that carries a number must be reworded in `summary()`.
- Editing `common_actions/` or `common_objects/`: mirror the folder into the `brawl-character` skill's `references/` (`test_data.py` checks it).
- A change to the AI's decisions goes through the strength gate (`tests/bench_quality.py --what versus`) and the timing benchmarks, and `frozen_ai.json` is refrozen (`bench_grid.py --freeze`) in the commit that changes behaviour on purpose.
- If you change behaviour outside an OpenSpec change, update the matching spec too.

## Development workflow

Implementing an OpenSpec change (`/opsx:apply <name>` or the `openspec-apply-change` skill) is always delegated: after selecting the change, don't implement it in this session. Spawn one `change-implementer` subagent (`.claude/agents/change-implementer.md`) with the change name. It works in its own worktree and branch `changes/<name>` (from `origin/main`), adds or updates the tests, pushes and opens a GitHub PR titled with the change name and a short summary. `.github/workflows/tests.yml` runs `uv run pytest -n auto` on every PR. Relay the PR URL when it finishes. Archiving (`/opsx:archive`) happens after the PR is merged, not in the PR. The change's artifacts must be committed on main first, since the worktree starts from there.
