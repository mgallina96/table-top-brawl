> **V2, change #6** (see `docs/v2/plan.md`): based on and merged into the branch `v2`, after `v2-typed-events` (#4) and
> `v2-grid-relations` (#5).

## Why

An action is a flat bag of 40 fields (`schema.Action`) plus 25 `requires` keys, each read by its own branch of
`why_not()` or `resolve()` (`_resolve_self()`, `_contest()`, `_damage()`, `_hit_moves()`, `_hit_target()`,
`_break_holds()`, `_hit_self()`, `_blow_lands()`, `fixture_problem()`, `_pickup_problem()`, `movement_problem()`,
`drag_problem()` ...). A new mechanic touches `schema.Action` and its cross-field rules, `resolve()`, `why_not()`,
`balance.scenario()`, the editor's form (`fields.SECTIONS`), the fight screen's details (`_detail_effects()`), the
skill's `build_character.py` and its `action_schema.md`, and the AI's own model of what the action does. Several
behaviours are derived from field combinations nobody wrote down as such: `closing()` (range has `apart` and
`set_range` is striking or clinch), `slipping()`, `landing_action()` (range `[clinch]` + `set_range: striking` +
`prone` on hit), `splits()`.

The rules can't report what an action does without running it, which is why `ai.py` keeps a second model of them
(`_harm_damage`, `_harm_conditions`, `_harm_hold_compel` ...). `v2-ai-from-rules` (#7) removes that model; it needs
each effect to say what it would do.

## What Changes

- **An action is action-level fields, `requires`, and effect step lists.** Action level keeps `id`, `name`,
  `description`, `narration`, `category`, `target`, `range`, `cost`, `allow_prone`, `allow_pinned`, and a new `roll`
  object (`attack`, `defense`, `to_hit`, `charge`, `against`) whose absence means automatic (today's `auto: true`
  and every self action). The effects go into five lists keyed by when they apply: `before` (before the roll: a dash,
  a closing step-in), `always` (after the roll, hit or miss: a thrown object leaving the hand), `on_hit`, `on_crit`,
  `on_miss`. Each entry is a step `{"step": "<type>", ...params}`; every step may carry `min_margin` (the outcome
  tier: today's condition entries, `compel.min_margin` and `interrupt.min_margin` are the same thing).
- **23 step types, one class each** in `src/fights/engine/steps/`: `damage`, `heal`, `self_damage`, `catch_breath`,
  `condition`, `remove`, `clinch`, `unclinch`, `slip_away`, `throw`, `close_in`, `dash`, `disengage`, `push`, `drag`,
  `flee`, `disarm`, `pick_up`, `throw_held`, `break_held`, `submission`, `break_holds`, `compel`. Each has its own
  pydantic model and `check` (legality it adds), `apply` (emits #4's typed events), `describe` (words for the fight
  screen, the editor and the manual), `expected` (what it would do, for #7), `arrange` (what `balance.scenario()`
  must set up). `resolve()` runs the steps in one fixed order that reproduces today's: **seeded results stay
  identical**, no AI snapshot refreeze, no rating rerun.
- **`requires` keeps its JSON shape** (an object, one key per predicate); each key becomes a predicate class
  (`check`, `describe`, `arrange`) in a registry, checked in today's order with today's reasons.
- **Derived behaviours become explicit steps:** `closing()` is a `close_in` step, a landing throw is a `throw` step,
  `set_range` is `clinch` / `unclinch` / `slip_away` (relations and moves on #5's `state.grapples`), `move` is `dash` /
  `disengage`, `vs_clinchers` is `roll.against: "clinchers"`.
- **One-way migration, on read and once on disk:** `migrate_action()` (pure, stdlib only, idempotent) converts an old
  action; every loader runs it, so old sheets, creature files, hand-dropped files and `main`'s action edits still
  load. `uv run fights-migrate-actions` rewrites `data/common/actions/`, `data/common/creatures/`, `data/fighters/`,
  the skill's `references/common_actions/` and `tests/fixtures/data/` in the new format, once, in this change.
  The on-read migration stays (old files still load); nothing else keeps the old shape.
- **The editor's action form** keeps one row per field for the action level and `requires`, and edits the five lists
  with a step list widget (a block per step: its type, its summary from `describe`, its fields from its model; add,
  remove). The `submission`, `compel` and `interrupt` toggle sections go: they are steps.
- **The skill** (`build_character.py`, `action_schema.md`, `SKILL.md`'s example) writes and checks the new shape;
  `build_character.py` migrates old-style drafts with a vendored copy of the migration module (a test keeps the copy
  equal).
- **What a player or creator sees:** the action JSON format, the editor's action form, the action pages of the
  manual (`actions.md`'s anatomy and generated field reference, plus a generated step reference), the fight screen's
  effect lines in the action details (now each step's `describe`). Outcomes, the summary and the log do not change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `action-resolution`: actions are requirements plus effect steps applied in a fixed order; `roll` replaces
  `attack`/`defense`/`to_hit`/`auto`; damage, conditions, healing and catching breath are steps.
- `data-validation`: the action schema (action level, `roll`, step lists, step models, cross-field rules per step);
  old actions migrate on read; the field sets come from the step registry.
- `editor`: the step list editor replaces the effect fields and the toggle sections.
- `balance-analysis`: `scenario()` is assembled from the predicates' and steps' `arrange`; the builder score reads
  steps.
- `user-docs`: the generated step reference (`action-steps`) in `actions.md` and the skill's `action_schema.md`.

## Impact

- New: `src/fights/engine/steps/` (`__init__.py` registry and order, `base.py`, `harm.py`, `conditions.py`, `place.py`,
  `holds.py`, `mind.py`, `objects.py`, `requires.py`, `migrate.py`, `query.py`), the entry point
  `fights-migrate-actions`.
- `src/fights/engine/resolve.py`: `why_not()` and `resolve()` dispatch predicates and steps; `_resolve_self()`,
  `_damage()`, `_held_hit()`, `_hit_moves()`, `_hit_target()`, `_break_holds()`, `_hit_self()`, `_heal()`,
  `_catch_breath()`, `_blow_lands()`, `apply_set_range()`, `fixture_problem()`, `_pickup_problem()`,
  `movement_problem()`, `drag_problem()`, `closing()`, `slipping()`, `landing_action()`, `compel_spec()`,
  `submission_spec()` move into steps or go. Several thousand lines leave `resolve.py`.
- `src/fights/engine/schema.py` (`Action`, `Roll`, the step union; `Requires` kept; `Submission`, `Hold`, `PassOut`,
  `Compel`, `Resist`, `Interrupt` become step models), `vocab.py` (`COND_LISTS`, `MOVES` go).
- `src/fights/engine/balance.py` (`scenario()`, `rolls()`, `reach()`, `builder_score()`), `ai.py` and `fight.py` /
  `src/fights/ui/fight/actions.py` (their action field reads go through `steps.query`), `rating.py` (a few reads).
- `src/fights/ui/editor/fields.py`, `records.py`, `dialogs.py` (a `StepList` beside `CondList`), `docs.py`.
- `docs/manual/generate.py` (`action-steps`), `docs/manual/actions.md`, `editor.md`, `objects.md`, `characters.md`,
  `creatures.md`, `command-line.md`; screenshots `editor-action`, `then-preview`, `fight`.
- `.claude/skills/brawl-character/` (script, references, mirror); `data/` and `tests/fixtures/data/` rewritten once.
- Tests: `conftest.action(**kw)` migrates its keywords, so old-style test actions keep working; new tests for the
  registry, the order, every step type, the migration (round trip on every shipped and fixture action: same outcome
  for the same dice), the editor's step list.
