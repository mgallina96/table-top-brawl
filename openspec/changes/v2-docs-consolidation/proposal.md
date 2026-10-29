> **V2 (#8 of 8, the closing one):** part of the V2 foundation rebuild (see `docs/v2/plan.md`, which this change
> retires). Based on and merged into branch `v2`; its last tasks merge `v2` into `main`.

## Why

After `v2-fighter-ids`, `v2-named-rolls`, `v2-fight-state-value`, `v2-typed-events`, `v2-grid-relations`,
`v2-effect-steps` and `v2-ai-from-rules`, the code is V2 but most of the prose still describes V1: `R.FIGHT`,
`current_status`, `set_range()`, the `ScriptedRNG` draw order, flags parsed out of strings, the AI's own harm model.

The same behaviour is also written down three or four times. Measured on `v2` at `bf60e19`:

- `docs/dev/` is 301 KB in 12 files, almost all of it one paragraph per line, naming about 1 950 functions and
  constants in backticks (1 085 distinct). It is a function-by-function inventory of what the code and its docstrings
  already say; `editor.md` (49 KB) and `fight-screen.md` (41 KB) are the largest.
- CLAUDE.md is 18.6 KB, loaded into every session, and repeats `docs/dev/` (the module map, the test tiers, the
  paths) and the specs.
- One rule, "the narrator's summary has no digits and no 'turn'", is stated in CLAUDE.md, `openspec/config.yaml`,
  `narration-output` (four times), `fight-screen`, `scenarios`, `tournaments`, `balance-analysis`, `data-validation`
  and `fight-invariants`. "Tests never read `data/`" is in CLAUDE.md (twice), `config.yaml`, `docs/dev/testing.md`
  and `test-suite`.
- Nothing checks `docs/dev/` or CLAUDE.md: when a function is renamed or removed, the docs keep naming it. V2 renames
  or removes hundreds.

V2's last step is to make the docs as small and as honest as the code it rebuilt, then merge `v2` into `main`.

## What Changes

**One source per kind of fact:**

- **Behaviour**: `openspec/specs/` (what the program does, with scenarios). Swept so they no longer name V1
  internals.
- **Players and creators**: `docs/manual/`. Swept for V1 statements; two new generated references, **step types**
  (in `actions.md`, from the effect-step registry) and **event types** (in `command-line.md`, from the event
  classes), so a creator writing an action and a narrator reading the outcome JSON see the list the code has.
- **Architecture and the non-obvious**: `docs/dev/`, shrunk from 12 files and 301 KB to 8 files and at most 80 KB:
  - a new `architecture.md`: the V2 model, the module map, why V2 (from `docs/v2/plan.md`);
  - one file per area, holding only what the code can't say: why, invariants, pitfalls, how to add a step / an event /
    a condition, test hooks.
  - `cli.md`, `balance.md` and `rating.md` are folded in; `fight-screen.md`, `map-drawing.md` and `editor.md` become
    `ui.md`.
- **Orientation**: CLAUDE.md rewritten as a short V2 orientation (at most 8 KB): what this is, the V2 model in five
  lines, the layout, the commands, where each kind of fact lives, the rules that bite.
- **House rules**: `openspec/config.yaml`'s `context:` rewritten for V2 modules (it describes `resolve()`/`cleanup()`,
  `R.fork()` and `current_status` today); its "when a change lands" rule says what goes in `docs/dev/` now.

**Checks that keep it honest** (`tests/test_docs.py`, core tier, under a second):

- every backticked code name in `docs/dev/*.md`, CLAUDE.md, `openspec/config.yaml` and
  `.claude/agents/change-implementer.md` is defined somewhere in `src/`, `tests/` or `docs/manual/*.py`; a stale name
  in `openspec/specs/` is a pytest warning;
- every repository path they name exists;
- each `docs/dev/` file stays under its size budget, CLAUDE.md under 8 KB, and `docs/dev/` holds exactly the listed
  files.

**Retired:** `docs/v2/plan.md` (its "why" and target move into `architecture.md`); `next_features/14_grid_movement.md`
(the grid changes all landed); `next_features/13_faster_simulations.md` if the state value made parallel ratings a
plain change (decided in the task); the old `docs/screenshots/` folder, unused since the manual.

**Agent:** `.claude/agents/change-implementer.md` branches from `origin/main` again once `v2` is merged, and reads
`docs/dev/architecture.md` first.

**The merge:** `v2` into `main`, the full suite with `--full`, the leftover archives, and the `v2` branch deleted.

No behaviour of the apps changes.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `user-docs`: the README's developer section, the generated references (step types, event types), the old
  screenshots folder, and the house rule's pointer to CLAUDE.md.
- `dev-tooling`: the developer docs have a fixed set, budgets and a check against stale names and paths; the CBO
  list lives in `docs/dev/ui.md`.

## Impact

- Docs: CLAUDE.md, `docs/dev/*` (rewritten), `docs/manual/*` (swept, two generated sections), `README.md`'s developer
  section, `openspec/config.yaml`, `.claude/agents/change-implementer.md`, `.claude/skills/brawl-character/
  references/action_schema.md` (its step list generated), `next_features/`, `docs/v2/` and `docs/screenshots/`
  (removed).
- Specs: deltas from the sweep, added to this change before it is archived (see design, Decision 6).
- Code: `docs/manual/generate.py` (two sections, plus the skill's step list), `tests/test_docs.py` (new, in the
  core, so every PR runs it), `tests/test_manual.py` (README targets, the new sections).
- No change to `src/`, the data, the AI snapshots or the ratings.
- Git: `v2` merged into `main` and deleted.
