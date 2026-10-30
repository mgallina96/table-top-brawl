## 0. Before starting

- [x] 0.1 `v2-typed-events` (#4) and `v2-grid-relations` (#5) are merged into `v2` and archived; branch
  `changes/v2-effect-steps` from `origin/v2` (the PR goes to `v2`)
- [x] 0.2 Rebase the delta specs on the archived specs: copy the current text of each MODIFIED requirement from
  `openspec/specs/` and reapply this change's edits; recount the field reads named in design.md's Context
- [x] 0.3 Align names with what #2-#5 actually shipped (event classes, roll names, `state.grapples` helpers, the
  command's fields) and update design.md where they differ

- [x] 0.4 Left over from `v2-fight-state-value` (its task 1.3, see its design.md "What changed in practice"): the
  CLI builds its `Library` from its options, but `fight.py` and the editor's `main()` still rebind
  `R.COMMON_*_PATH`. This change rewrites the action loading, so build the `Library` from the options there too and
  drop the rebinding

## 1. Golden outcomes (before any engine change)

- [x] 1.1 `tests/test_steps_golden.py` (syrupy): every action of `tests/fixtures/data/` (common pool, creatures,
  sheets) set up by `balance.scenario()` against every-stat-5 baselines, seeds 0-19, plus the hand-made scenes of
  design Decision 5 (throw onto soft ground, push over an edge, drag over a trap, choke to pass-out, compel `choose`,
  scramble-up against two clinchers, pick-up); snapshot each outcome's events and the state after
- [x] 1.2 Record the snapshot on the base commit (`--snapshot-update`, that file only) and commit it alone

## 2. One reader: `steps.query` (old format still; no behaviour change)

- [x] 2.1 `src/fights/engine/steps/query.py` with design Decision 7's functions, reading today's fields
  (`closing()`, `slipping()`, `landing_action()`, `splits()`, `compel_spec()`, `submission_spec()`, `cond_entries()`,
  `balance.rolls()` move there)
- [x] 2.2 Route every action read in `ai.py`, `fight.py`, `src/fights/ui/fight/*.py`, `balance.py`, `rating.py`
  through it (the fight screen's choices through `query.uses()`)
- [x] 2.3 Tests: `tests/test_query.py` (each function on fixture actions); the selection green, `test_frozen_ai.py`
  and the golden test untouched

## 3. Steps, predicates, schema, migration on read (the fight works on migrated actions)

- [x] 3.1 `steps/migrate.py`: `migrate_action()` (pure, stdlib only, idempotent; design Decisions 1-2 and 8, the
  `close_in` and `throw` derivations, inert `damage_stat` and `set_range: apart` + `push` dropped)
- [x] 3.2 `schema.py`: `Action` (action level, `Roll`, `Requires`, five lists), one `Params` model per step type,
  the discriminated union from the registry, step-scoped messages; `LooseAction` on the new shape; field sets
  (`ROLL_FIELDS`, `STEP_KINDS`, each step's fields); `vocab.COND_LISTS` and `vocab.MOVES` go
- [x] 3.3 `steps/base.py` (`Step`, `StepCtx`, `Expect`), the step modules (design Decision 3), `steps/requires.py`
  (the predicates, design Decision 4 tables), `steps/__init__.py` (`STEPS`, `PREDICATES`, `SLOTS`, `CHECKS`,
  `run()`, `checks()`); each class's `validate`, `check`, `apply`, `describe`; `expected` and `arrange` may stub
  until groups 5-6
- [x] 3.4 `resolve.py`: `why_not()` walks `CHECKS`; `resolve()` runs the slots; the old branches go
  (`_resolve_self()`, `_damage()`, `_held_hit()`, `_hit_moves()`, `_hit_target()`, `_break_holds()`, `_hit_self()`,
  `_heal()`, `_catch_breath()`, `_blow_lands()`' action parts, `apply_set_range()`, `fixture_problem()`,
  `_pickup_problem()`, `movement_problem()`, `drag_problem()`, `compel_target_problem()`'s action reads)
- [x] 3.5 Loaders migrate on read: `load_entries()`, `R.load()`, creature templates, `balance --sheet`;
  `steps.query` reimplemented on steps
- [x] 3.6 Tests: `conftest.action(**kw)` migrates; rewrite the hand-written action dicts passed straight to
  `why_not()` / `resolve()`; `tests/test_migrate.py` (every fixture action: the migrated action validates, migrating
  twice changes nothing, the design.md examples exactly); `tests/test_steps.py` (registry complete: every kind has a
  model, a slot, help on every field; the order table; each step type's check reasons and events on scripted dice;
  the step-scoped messages; `min_margin` tiers on a non-condition step); update `test_schema.py`,
  `test_data.py`-style message assertions; the golden test and `test_frozen_ai.py` pass unchanged (a failure is a
  port bug: fix it, don't refreeze)
- [x] 3.7 The fight screen, the CLI and a rating run on old-format data on disk (spot check:
  `uv run fights-rating "Aida Grassi" --creature wolf -n 4`, a fight with `--auto` on every side)

## 4. Rewrite the data once

- [x] 4.1 `fights-migrate-actions` entry point (`pyproject.toml`, `uv sync`): paths, `--dry-run`, each file's own
  indent and newline, `schema_version` 2 on sheets, a line per changed file
- [x] 4.2 Run it on `data/common/actions/`, `data/common/creatures/`, `data/fighters/`, the skill's
  `references/common_actions/`, `tests/fixtures/data/` and the loose fixtures in `tests/fixtures/`; commit alone
- [x] 4.3 Tests: `tests/test_shipped_data.py` (valid, mirror equal, every action usable, smoke fights); a test that
  the script leaves an already migrated folder byte-identical

## 5. Balance and expectations

- [x] 5.1 `arrange()` on every predicate and step; `balance.scenario()` built from them (design Decision 10);
  `rolls()`, `reach()`, `builder_score()` on steps
- [x] 5.2 `expected()` on every step (design Decision 9)
- [x] 5.3 Tests: `test_scenarios_make_every_shipped_action_legal` passes; a registry test fails for a class without
  `arrange()` (unless `arranged = False`); per step, `expected()` agrees with `apply()`: the same event types, and
  for `damage` / `heal` the mean of the distribution equals the exact mean of the dice with the bonuses; over the
  fixture actions, expected damage weighted by `balance.odds()` matches `balance.simulate()` within tolerance;
  `test_balance.py` figures unchanged

## 6. Words: the details pane

- [x] 6.1 `describe()` on every step and predicate; `ui/fight/actions.py`'s `_detail_effects()`,
  `_detail_submission()`, `_detail_compel()` and the static half of `_detail_damage()` become the steps' lines
  ("Needs:" from the predicates)
- [x] 6.2 Tests: describe lines for the design.md examples; `tests/test_fight.py`'s details assertions updated

## 7. The editor's action form

- [x] 7.1 `src/fights/ui/editor/steps.py`: `StepList` (blocks, type picker, slot insertion, remove, stash per type,
  margin box rule, help from `Params` descriptions); `fields.SECTIONS` keeps Basics, Roll, Requirements, Stance
- [x] 7.2 `records.py`: the action form with the step lists; writes back only touched lists; an old-format file opens
  migrated, marked unsaved, with the notice
- [x] 7.3 Tests (`tui_editor`): browsing every action writes nothing; adding a `push` to the jab and saving writes
  `{"step": "push", "cells": 1}` in `on_hit`; removing and re-adding a compel restores its values; no margin box in
  `on_miss`; an old-format sheet opens unsaved and saves in the new format; every step field has a row with help
- [x] 7.4 `docs/dev/editor.md`: the step list

## 8. The skill

- [x] 8.1 `build_character.py`: step tables and checks (design Decision 12); imports
  `scripts/migrate_actions.py` (a copy of `steps/migrate.py`)
- [x] 8.2 `references/action_schema.md` (generated step section), `SKILL.md`'s example draft
- [x] 8.3 Tests: the vendored copy equals `steps/migrate.py`; the builder builds the old-style example draft and the
  new one to the same sheet; `balance`'s builder warnings still run

## 9. Docs and manual

- [x] 9.1 `docs/manual/generate.py`: the `action-steps` section (manual and skill pages); rerun it
- [x] 9.2 Manual pages: `actions.md` (anatomy, what it does, holds and compulsions, field and step reference),
  `editor.md` (the step lists), `objects.md` (pick-up, held damage, throwing), `characters.md`, `creatures.md`,
  `command-line.md` (wording of the actions that carry the whole move)
- [x] 9.3 Screenshots: `uv run python docs/manual/screenshots.py --only editor-action`, `--only then-preview`,
  `--only fight` (the details pane), and `--list` to check no other recipe shows an action's effects
- [x] 9.4 `docs/dev/engine.md` (the action DSL paragraph: steps, predicates, slots, `query`, migration; submissions,
  interrupts, compulsion, waking, objects in step terms), `grid.md` (movement steps), `balance.md` (`arrange()`),
  `ai.md` (reads through `query`), `fight-screen.md` (choices from `query.uses()`), `narration.md`, `testing.md`
  (the golden test, `conftest.action()` migrating)
- [x] 9.5 CLAUDE.md rules that bite: "a new action field" becomes "a new step or predicate class: model, slot,
  `check`/`apply`/`describe`/`expected`/`arrange`, registry"; the `balance.scenario()` rule; "editing
  `data/common/actions/`" mentions the migration script for `main` merges

## 10. Finish

- [x] 10.1 `uv run ruff format --check .` and `uv run ruff check .` clean; `pyscn analyze src` grade B or better, no
  function above complexity 19, `EditorApp` and `FightApp` CBO ≤ 15
- [x] 10.2 `uv run pytest -n auto --dist worksteal --full` (the whole suite: the change touches every action); the
  golden test and `tests/test_frozen_ai.py` unchanged, no `--snapshot-update` besides 1.2
- [x] 10.3 PR against `v2`, titled `v2-effect-steps` with a short summary, noting: no seeded result changes, no AI
  refreeze, no rating rerun; the data rewrite commit; the merge procedure for `main`'s action edits
- [ ] 10.4 After the merge: archive on `v2`, and in the archive commit rename the old field names left in
  `openspec/specs/` (grappling, compulsion, objects, grid-movement, narration-output) to step names
