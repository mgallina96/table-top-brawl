## 0. Before starting

- [x] 0.1 `v2-fighter-ids` to `v2-ai-from-rules` (#1-#7) are merged into `v2` and archived there; branch
  `changes/v2-docs-consolidation` from `origin/v2`, PR against `v2`
- [x] 0.2 Measure the starting point into `.scratch/`: `docs/dev/` sizes, and the stale-name and missing-path counts
  per doc (a first draft of `tests/test_docs.py`'s helpers, run over every doc and spec)

## 1. The checks first

- [x] 1.1 `tests/test_docs.py`: the defined-names collector (`ast` over `src/`, `tests/`, `docs/manual/*.py`), the
  backticked-span extractor, `THIRD_PARTY`, the path check, `BUDGETS` (design Decision 2), the set and link checks,
  the spec warnings; one test per scenario of the dev-tooling delta (synthetic docs in `tmp_path` for the failing
  cases)
- [x] 1.2 Run it on today's docs to see it fail for the right reasons (old files, stale names); keep the list as the
  sweep's to-do

## 2. `docs/dev/`

- [x] 2.1 `architecture.md`: the model, the module map and import rules, one turn and one fight log end to end,
  determinism, why V2 (from `docs/v2/plan.md`'s "Why" and "The target"), the eight V2 changes with their archive
  folders, the doc map (design Decision 1), the engine's CBO entries if any, library use (from `cli.md`)
- [x] 2.2 `engine.md`: the state and its invariants, migrations on read, effect steps and how to add one, the
  condition / status-key checklist, down and dead, objects and creatures pitfalls, the lint's step checks (from
  `balance.md`)
- [x] 2.3 `grid.md`, `narration.md` (events to templates, adding an event type), `ai.md` (with the rating, from
  `rating.md`), `scenarios.md`, `testing.md` (named rolls replace the draw order)
- [x] 2.4 `ui.md` from `fight-screen.md`, `map-drawing.md` and `editor.md`, with the CBO list and reasons (dev-tooling)
- [x] 2.5 Delete `cli.md`, `balance.md`, `rating.md`, `fight-screen.md`, `map-drawing.md`, `editor.md`; written fresh
  against the code with the old files and `openspec/changes/archive/` as the pitfall checklist (design Decision 3);
  every file under budget

## 3. CLAUDE.md, config, agent, README

- [x] 3.1 CLAUDE.md rewritten (design Decision 4): under 8 KB, links `docs/dev/architecture.md`, the rules that bite
  re-checked one by one for V2 (drop `.get()` on sheet status keys and the summary's string flags; add the step and
  event recipes as pointers)
- [x] 3.2 `openspec/config.yaml` `context:`: the V2 module map in a few lines pointing to `architecture.md`; the
  "when a change lands" rule says `docs/dev/` gets only reasons, invariants, pitfalls and recipes; the manual rule
  names step and event types (user-docs delta)
- [x] 3.3 `.claude/agents/change-implementer.md`: base `origin/main` (true again once `v2` merges; drop any V2 base
  note added by #1-#7), read `docs/dev/architecture.md` first, the `docs/dev/` rule as in 3.2
- [x] 3.4 `README.md` developer section links `docs/dev/architecture.md`; `tests/test_manual.py`'s README targets
  updated

## 4. The manual

- [x] 4.1 `generate.py`: `step-types` (registry from `v2-effect-steps`) and `event-types` (event classes from
  `v2-typed-events`), refusing an undocumented step, event or field; the `step-types` block in the skill's
  `references/action_schema.md`; `tests/test_manual.py` checks the skill file with the pages; tests for the user-docs
  scenarios (a new step appears, an undocumented one is refused, the event reference)
- [x] 4.2 Add the markers to `actions.md` (under "What it does", which now explains steps) and `command-line.md`
  ("The outcome"); add descriptions and help where the registry lacks them (in `src/`, docstrings or help strings
  only); `uv run python docs/manual/generate.py`
- [x] 4.3 Sweep every page for V1 statements (fight logs, the outcome's flags, range, effects fields); rerun the
  screenshots whose screens changed in #1-#7 if any still differ (`uv run python docs/manual/screenshots.py`, then
  `git diff --stat docs/manual/images/`)

## 5. Specs

- [x] 5.1 Run the stale-name warnings over `openspec/specs/`; for each finding add a MODIFIED requirement to this
  change's `specs/<capability>/spec.md` (whole block copied, the name replaced by the behaviour or the V2 name, a
  historical "before" figure dropped); list them in design.md "What changed in practice"
- [x] 5.2 `openspec validate v2-docs-consolidation --strict`

## 6. Retire

- [x] 6.1 Remove `docs/v2/` (after 2.1), `docs/screenshots/`, `next_features/14_grid_movement.md` and its README row,
  `13_faster_simulations.md` and its README row (parallel duels into `architecture.md`'s later work)
- [x] 6.2 `grep -rn "docs/v2\|next_features/14\|docs/screenshots" --exclude-dir=archive .` finds nothing outside
  `openspec/changes/archive/`

## 7. Quality and PR into `v2`

- [x] 7.1 `uv run pytest tests/test_docs.py tests/test_manual.py`, then `uv run python tests/select.py --run`; ruff
  clean; pyscn grade B or better. No AI snapshot or rating change (nothing in `src/` but help strings)
- [x] 7.2 Push, PR against `v2`, CI green; after the merge, archive this change on `v2` (`/opsx:archive`)

## 8. Merge `v2` into `main` (after 7.2)

- [x] 8.1 Merge `origin/main` into `v2`; action edits from `main` through `v2-effect-steps`' migration script;
  `tests/test_shipped_data.py` green
- [x] 8.2 On `v2`: `uv run pytest -n auto --dist worksteal --full`, `uv run pytest tests/test_frozen_ai.py`, ruff and
  pyscn clean; fix on `v2` what fails
- [ ] 8.3 PR `v2` → `main` with the `full-tests` label; merge with a merge commit when green
- [ ] 8.4 On `main`: `openspec list` shows no `v2-*` change; archive any leftover; `git log` shows the V2 archives
- [ ] 8.5 Delete `v2` (`git branch -d v2`, `git push origin --delete v2`) and any leftover `changes/v2-*` branches and
  worktrees
