## Context

- **Where the docs stand** (measured on `v2` at `bf60e19`, before changes #1-#7):

  | Doc | Size | What it is |
  |---|---|---|
  | CLAUDE.md | 18.6 KB | orientation, module map, test tiers, commands, rules that bite; loaded every session |
  | `docs/dev/` (12 files) | 301 KB | one paragraph per line; ~1 950 backticked names (1 085 distinct); `editor.md` 49 KB, `fight-screen.md` 41 KB, `testing.md` 40 KB, `ai.md` 37 KB, `scenarios.md` 37 KB, `grid.md` 35 KB |
  | `openspec/specs/` (23 capabilities) | 520 KB | behaviour with scenarios; names functions where a requirement is grounded in code |
  | `docs/manual/` (17 pages) | 191 KB | players and creators; six generated sections; checked by `tests/test_manual.py` |
  | `openspec/config.yaml` `context:` | 5 KB | a second module map (V1: `resolve()` + `cleanup()`, `R.fork()`, `current_status`) and the house rules |
  | `docs/v2/plan.md` | 8 KB | the V2 plan: why, the target, the order |
  | `next_features/` | 11 KB | balance review, faster simulations, the grid roadmap (done) |

- **What checks them today:** only the manual (`tests/test_manual.py`: generated sections, links, flags, named
  files, internal names on players' pages, the README's links). Nothing reads `docs/dev/` or CLAUDE.md; of the 1 085
  names `docs/dev/` uses, 9 already resolve to nothing in the repository (most are Textual's), before V2 renames
  anything.
- **The overlap:** `docs/dev/` was "moved from CLAUDE.md" area by area; each landed change then added its
  implementation details there, often restating its spec. The no-digits rule appears in 11 places, "tests never read
  `data/`" in 5, the module map in 4 (CLAUDE.md, `config.yaml`, `engine.md`, the README).
- **After #1-#7** the code has `FightState`, `rules.why_not` / `rules.resolve`, named rolls, typed events, grapples as
  relations, effect steps and an AI that asks the rules (the target in `docs/v2/plan.md`). Each of those changes
  updated the docs it touched, as the house rule says, but the rule says "put its implementation details in
  `docs/dev/`", which is what grew it.

## Goals / Non-Goals

**Goals:**
- One home per kind of fact; everywhere else links to it.
- `docs/dev/` and CLAUDE.md small enough to read whole, and checked against the code so they can't silently rot.
- The manual and the specs describe V2 with no V1 internals.
- `v2` merged into `main`.

**Non-Goals:**
- Rewriting the specs' structure, merging capabilities, or deduplicating requirements across capabilities (each
  capability keeps the scenarios it tests; see Decision 6).
- New manual pages beyond the two generated sections; restyling the manual.
- Docstring coverage work in `src/` (ruff's `D` rules already require one per function).
- Any change to `src/`, the data, the AI snapshots or the ratings.

## Decisions

### 1. Who owns what

| Kind of fact | Home | Others |
|---|---|---|
| What the program does (rules, screens, files, CLI) | `openspec/specs/<capability>/spec.md` | link to the capability; never restate a rule |
| How to play and how to make content | `docs/manual/` | the README links; CLAUDE.md links |
| What a function does, its arguments, its constants | the code and its docstring | `docs/dev/` names it only as an entry point |
| Why the code is shaped this way; invariants; pitfalls; how to extend it; test hooks | `docs/dev/` | — |
| Orientation and the rules that bite | CLAUDE.md | at most a one-line rule plus a pointer |
| House rules for changes | `openspec/config.yaml` | CLAUDE.md doesn't repeat them beyond "rules that bite" |
| Planned work | `openspec/changes/` | `next_features/` only for notes that aren't changes |

The test for a `docs/dev/` paragraph: **would reading the code (or the spec) tell you this?** If yes it goes. What
stays: the reason behind a choice that looks wrong, an invariant two modules rely on, an ordering that matters, a
trap someone fell into, the recipe for adding a step type / an event type / a condition / a status key, and the hooks
a test uses (fixtures, `ManualTimers`, named rolls).

### 2. The target doc set

| File | Purpose | Budget |
|---|---|---|
| `CLAUDE.md` | what this is; the V2 model in five lines; the layout; the commands; where each kind of fact lives; the rules that bite; the workflow (delegated changes) | 8 KB |
| `docs/dev/architecture.md` | **new.** The model (`FightState`, commands, `rules.why_not` / `rules.resolve`, named dice, events, grapples, steps, the AI on top); the module map and the import rules (engine without Textual, editor and fight areas apart); data flow of one turn and of a fight log (opening state + seed + commands); why V2 (the symptom/root table from `docs/v2/plan.md`, as history); determinism; the doc map (this table) | 14 KB |
| `docs/dev/engine.md` | the state value and its invariants (never mutated, ids not names, migrations on read); effect steps: the four methods, how to add one (schema, registry, `balance.scenario()`, the manual's generated list); conditions and status keys (the `CONDITIONS` / `BEAT_COND` / `STANCES` checklist); down and dead; objects and creatures pitfalls | 12 KB |
| `docs/dev/grid.md` | derived range and the grapple relations (why there is no range map); movement, zone of control and levels: the orderings and edge cases that the spec states but the code spreads out | 7 KB |
| `docs/dev/narration.md` | events to text: one template per event type; adding an event type; the no-digits invariant and where it is checked | 4 KB |
| `docs/dev/ai.md` | the layers (rules' expectations, strategy: goals, style, threat, stall, lookahead); budgets and determinism; the frozen snapshots and the rating rerun; what to look at when the AI plays oddly | 8 KB |
| `docs/dev/ui.md` | from `fight-screen.md`, `map-drawing.md` and `editor.md`: the Textual structure (apps, areas, screens), the CBO list with reasons (dev-tooling), timers and readiness, the drawing layers, the editor's forms and mirror; pitfalls | 12 KB |
| `docs/dev/scenarios.md` | objectives, waves, tournaments: their state across matches and resumes, the draw, eligibility pitfalls | 6 KB |
| `docs/dev/testing.md` | tiers and selection, fixtures (`tests/fixtures/data/`, `make_char`), named rolls in tests, TUI helpers and `ManualTimers`, snapshots, benchmarks, the stress run | 8 KB |

Total `docs/dev/`: at most 80 KB (about a quarter of today). `cli.md` goes into `architecture.md` (library use) and
the `resolve-cli` spec; `balance.md` and `rating.md` go into `ai.md` (the rating is duels between AIs) and
`engine.md` (the lint's step checks). `docs/dev/` has no README: `architecture.md` carries the doc map and CLAUDE.md
links to it.

The budgets live in `tests/test_docs.py` as one dict (Decision 5). Raising one is a one-line edit in a change that
says why; they exist to make growth a decision, not to forbid it.

### 3. Writing `docs/dev/` from the code, not from the old files

Each file is written fresh against the V2 code, with the old file and the change archives as a checklist of
pitfalls to keep, not as text to trim. Trimming a 49 KB inventory leaves a 20 KB inventory. Old files are deleted, not
kept under another name; git history holds them.

### 4. CLAUDE.md

Sections and rough sizes: what this is (0.5 KB), the model (1 KB, the five-line sketch from the plan plus a
pointer to `architecture.md`), layout (1 KB), commands (1.5 KB, the most used ones; the rest in the manual's
`command-line.md`), where things live (1 KB, Decision 1 as a list), rules that bite (2 KB), development workflow
(1 KB). The rules that bite are re-checked one by one: a rule a test enforces with a clear message (layout, ruff,
pyscn, tests reading `data/`) becomes one line; a rule nothing enforces keeps its sentence. Rules specific to V1
(`.get()` on status keys of sheets, the summary's string flags) are replaced by their V2 form or dropped.

### 5. The checks: `tests/test_docs.py`

- **Defined names.** One AST pass over `src/`, `tests/` and `docs/manual/*.py` collects every function, class,
  method, module-level and class-level assignment, and module name. From each checked doc it takes the backticked
  spans that look like code (`name()`, `a.b`, `UPPER_CASE`, `CamelCase`, `snake_case_with_underscore`), keeps the last
  dotted part, and asserts it is defined. Checked docs: `docs/dev/*.md`, CLAUDE.md, `openspec/config.yaml`,
  `.claude/agents/change-implementer.md`. A short `THIRD_PARTY` allowlist in the test holds names from Textual,
  pydantic, pytest and the standard library that the docs may name (`run_test`, `export_screenshot`,
  `model_validate`, ...). The failure names the file, the line and the identifier.
- **Specs, as warnings.** The same check over `openspec/specs/*/spec.md` reports each stale name as a pytest
  `UserWarning` (as `test_named_files_exist` does for the manual), not a failure: a spec is edited through a change,
  so a rename on `main` mustn't block a PR. The sweep (Decision 6) clears them once.
- **Paths.** Backticked spans that start with `src/`, `tests/`, `data/`, `docs/`, `openspec/`, `.claude/` or
  `.github/` exist (a `*` or `<...>` makes it a pattern that must match at least one path, or is skipped when it has a
  placeholder).
- **Budgets and the set.** `docs/dev/` holds exactly the files of `BUDGETS`, each under its size; CLAUDE.md under
  8 KB; each `docs/dev/` file is linked from `architecture.md`, and `architecture.md` from CLAUDE.md.

It reads only text and parses Python, no imports of the apps: well under a second, so it sits in the core tier and
runs on every PR. Rejected: importing every module and resolving dotted names with `getattr` (catches more, but slow,
and the engine's import-time checks would make it fragile); a link checker for `docs/dev/` (the paths check covers
the links that matter).

### 6. The spec sweep

The archived deltas of #1-#7 already rewrote the requirements they changed. What is left are V1 names in
requirements those changes didn't touch, and scenarios that record a historical figure (dev-tooling's "`_resolve`
(82 before)"). The sweep runs the stale-name warning over the specs and, for each finding, adds to this change a
MODIFIED requirement that names the behaviour or the V2 name instead. It doesn't move or merge requirements: a rule
repeated across capabilities (no digits in `narration-output`, `fight-screen`, `tournaments`, ...) is a scenario each
of those capabilities tests, so it stays; the restatements removed are the ones in CLAUDE.md, `config.yaml` and
`docs/dev/`.

These deltas can only be written once #1-#7 are merged, so they are added to `specs/` during the implementation and
listed in this file's "What changed in practice". The deltas written now (user-docs, dev-tooling) are the ones known
in advance.

### 7. The generated references for steps and events

- **`step-types`** in `docs/manual/actions.md`, from the effect-step registry `v2-effect-steps` introduces: for each
  step type, its name as written in an action's JSON, a one-line description, and its fields (name, kind, help).
- **`event-types`** in `docs/manual/command-line.md` (the outcome JSON is where a narrator meets them), from the event
  classes `v2-typed-events` introduces: each event's `type`, its fields, and one line on when it comes.
- `generate.py` refuses to write a section when a step or an event has no description or a field has no help, naming
  it (as `tournament_fields_section()` does for `FIELD_HELP`), so a new step can't land undocumented.
- The `brawl-character` skill's `references/action_schema.md` gets the same `step-types` block between the same
  markers, written by the same script, so the skill's list of steps is the code's (`tests/test_manual.py` checks it
  with the manual's pages). If `v2-effect-steps` already made that file generated, this task is done.
- `action-fields` stays (the action form's sections after #6), and its "Damage and effects" section shrinks to the
  pointer to the step list.

### 8. Retirements

- `docs/v2/plan.md`: "Why" (the table) and "The target" go into `architecture.md` as history and model; "The changes,
  in order" becomes one line per change with the archive folder name; "Working on the branch" goes with the branch.
  The folder `docs/v2/` is removed.
- `next_features/14_grid_movement.md`: the roadmap's changes have all landed; removed with its README row.
- `next_features/13_faster_simulations.md`: removed (decided); parallel duels, its one live idea, go into
  `architecture.md`'s list of later work.
- `next_features/08_balance_review.md`: content decisions, unaffected; kept.
- `docs/screenshots/` (`map-look`, `map-motion`, `map-overlays`): referenced only from archived changes; removed,
  with the screenshots requirement's sentence that kept it.

### 9. The merge

The change itself is a PR into `v2`, archived on `v2` like the others. Then:

1. merge `main` into `v2` (content that arrived on `main` since the last sync: action edits go through
   `v2-effect-steps`' migration script) and fix what breaks;
2. on `v2`: `uv run pytest -n auto --dist worksteal --full`, ruff and pyscn clean, `tests/test_frozen_ai.py` and
   `tests/test_shipped_data.py` green;
3. open the PR `v2` → `main` with the `full-tests` label; merge it when green (a merge commit, not a squash, so the
   V2 history and the archive dates stay);
4. on `main`: `openspec list` shows no `v2-*` change left unarchived (archive any leftover), `.claude/agents/
   change-implementer.md` branches from `origin/main` (the change edits it on `v2`, so it is right once merged);
5. delete `v2` locally and on `origin`.

The CI workflow needs nothing: it already takes `BASE: origin/${{ github.base_ref }}`.

## Risks / Trade-offs

- **Losing a pitfall in the shrink** → the old files and change archives are the checklist (Decision 3); git keeps
  the old text; the cost of a forgotten pitfall is a bug found in play, which the house rules accept.
- **The name check is noisy** (a word in backticks that is prose, not code) → it only looks at spans shaped like code
  and has an allowlist; a false positive is fixed by rewording or one allowlist entry.
- **Budgets pushed up change by change** → each raise is a visible one-line diff with a reason in its change.
- **The spec sweep's size is unknown today** → bounded by the warnings' count when #7 lands; if it is large, the
  sweep is split by capability within this change, not deferred.
- **Merge conflicts from `main`** → `main` gets content and small fixes only (the plan); syncing `main` into `v2`
  before step 2 leaves the final PR with no conflict to resolve.

## Open questions

None left.

- **Stale names in the specs**: Decided (2026-10-29): a warning, as designed.
- **The budgets**: Decided (2026-10-29): as in the table; raising one is a one-line edit with a reason.
- **`next_features/13_faster_simulations.md`**: Decided (2026-10-29): removed. Its one live idea, parallel duels for the rating,
  goes into `architecture.md`'s list of later work.

## What changed in practice

- **The step list was already generated.** `v2-effect-steps` made the `action-steps` block (in `actions.md` and the
  skill's `references/action_schema.md`, through `generate.py`'s `ALSO_IN`), so it keeps that name; the deltas say
  `action-steps` where the draft said `step-types`. This change added the refusal of an undocumented step type or
  field and the tests that the skill's file is checked with the pages. Only `event-types` is new (in
  `command-line.md`, under "The outcome").
- **Events have no per-field help.** An event class is described by the first paragraph of its docstring and its
  fields are listed with their type in words (fighter id, cell, roll total, ...), so `generate.py` refuses an event
  without a docstring, not a field without help (a dataclass without a docstring gets its signature as `__doc__`,
  which doesn't count).
- **The name check is a little wider than designed.** Besides the defined names of the design, it counts the
  identifier-shaped string literals of `src/` (status keys, event types, action fields) and the keys and strings of
  the test fixtures' JSON (action and creature ids), which the docs name as data, not as code; and an `EXAMPLES`
  allowlist holds the sheet, creature and object ids the specs use as worked examples (`aida_grassi`, `wolf_copy`,
  ...). Without them a third of the findings were data, not stale code. `tests/test_docs.py` takes about 3 s, not
  under one: parsing `tests/` dominates.
- **No class above CBO 7 is an engine class**, so `architecture.md` has no CBO entries; `ui.md` lists them all.
- **`docs/dev/` sizes.** 301 KB in 12 files became 8 files within the budgets (see the table in
  `tests/test_docs.py`), and CLAUDE.md went from 20.7 KB to under 8 KB.
- **The agent's base-branch note stays** until `v2` is merged into `main` (its removal belongs to that merge); the
  note no longer names `docs/v2/plan.md`, which is removed here.
- **Spec sweep.** After the checker's own noise was dealt with (above), the stale names left in `openspec/specs/`
  were: `ScriptedRNG` (`action-resolution`, `test-suite`), `compel_worth()` (`fight-ai`), the removed module globals
  (`fight-state`) and the scenarios' old file names (`user-docs`, twice). Each has a MODIFIED requirement in this
  change's `specs/` (the whole block, the name replaced by `ScriptedDice`, the compel step's gain, plain words and
  the scenarios' display names). The warnings go away when the change is archived.
- **Screenshots.** Rerunning every recipe rewrote eight SVGs (the fight screen, the big map, levels, the move
  preview, the overview, placement, the start menu's resume and the threat overlay), which hadn't been regenerated
  since the layout changes of #1-#7.
