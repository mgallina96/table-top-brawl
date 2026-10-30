# V2: the plan

The game stays the same (the actions, the grid, grappling, compulsion, objects, creatures, scenarios, tournaments,
the AI, the rating, the editor, the fight screen, the narration contract). What changes is the foundation it stands
on, which was laid for a much smaller game and has been extended feature by feature since. V2 rebuilds that
foundation **in place**, one OpenSpec change at a time, on the long-lived branch `v2`, with the current test suite as
the safety net. It is not a rewrite from an empty folder: 750 commits of tuned rules, the frozen AI snapshots and the
roster ratings are worth keeping, and each step leaves a working game.

## Why

Today's costs, each traced to a foundation choice:

| Symptom | Root |
|---|---|
| `R.fork()` copies only `current_status`, a dry run restores `R.POOL` by hand, `conftest.py` resets `_COMMON*`, parallel ratings would have to ship module state to workers | the fight's state lives in module globals (`R.FIGHT`, `R.POOL`, 34 + 20 uses) and in a `current_status` dict on each sheet |
| `set_range()`, `relate()`, `sync_ranges()` keep a pairwise `range` map "a cache of what the cells say" in step with positions; pins and holds are status keys on two sheets that must agree | range came before the grid; the grid was retrofitted |
| A renamed sheet loses its fight state; `range`, `pinned_by`, `submission_by`, `compelled.by` all hold names | names are the keys in memory and in `fight.state` (files already moved to uuids) |
| ~40 action fields and ~30 `requires` keys; each new one touches `resolve()`, `schema.Action` and `balance.scenario()`; `resolve.py` is 7 400 lines | the action DSL is a flat bag of fields, each read by its own branch of `resolve()` |
| `ai.py` (4 600 lines) re-derives what an action does (`_harm_damage`, `_harm_conditions`, `_harm_hold_compel`, `soft_landing`, ...) to score it, and can drift from the rules | the rules can't report what an action would do, so the AI keeps its own model of them |
| `summary()` parses flags back out of strings (`_suffix_flag`, `_beat_flag`); 30 `flags.append` sites | the outcome is prose-shaped strings plus a loose `ev` dict, not typed events |
| `ScriptedRNG` depends on the order `resolve()` draws its dice, documented in `docs/dev/testing.md`; a refactor that reorders draws breaks tests | dice are anonymous `randint()` calls |
| CLAUDE.md, `docs/dev/`, the specs and the manual describe the same behaviour two or three times | process grew with the project |

## The target

```
state  = FightState(fighters={id: Fighter}, ground=[...], traps=..., grapples=[...], round=..., sides=...)
legal  = rules.why_not(state, command)                 # None or a reason
state2, events = rules.resolve(state, command, dice)   # pure: state is never mutated
text   = narration.summary(events)                     # templates per event type, no numbers
score  = ai.evaluate(state2) / ai.expect(state, command)  # expectations come from the rules' own effects
```

- **A fight is a value.** `FightState` holds everything that changes during a fight; sheets and the common pools are
  read-only definitions it points to by id. `fight.state` is its serialisation; a fight log is the opening state, a
  seed and the list of commands, so any fight can be replayed, undone or forked.
- **Ids, not names**, for every reference inside the state.
- **Distance comes from positions.** Range bands (`clinch`, `striking`, `apart`) are computed; the clinch, the pin and
  the submission hold are explicit relations in `state.grapples`.
- **Actions are requirements plus effect steps.** Each step type is one class (`check`, `apply`, `describe`,
  `expected`); a new mechanic is a new step, not edits across `resolve()`.
- **Typed events** come out of `resolve()`; narration, the fight screen's log and animations, and the tests read them.
- **Named rolls**: dice are asked for by purpose (`dice.roll("attack", actor, "1d10")`), so a test scripts
  `{"attack": 9, "defense": 2}` instead of a draw order.
- **The AI asks the rules** what a command would do (each step's expectation, or exact branches through `resolve()`),
  and keeps only strategy: goals, style, threat, stall, lookahead.

## The changes, in order

Each is an OpenSpec change in `openspec/changes/`, implemented with `/opsx:apply <name>` like any other, but based on
and merged into `v2` (see **Working on the branch**).

| # | Change | What it does | Depends on |
|---|---|---|---|
| 1 | `v2-fighter-ids` | Every reference in the fight state and the outcome uses the sheet's id, not its name; names are display only | none |
| 2 | `v2-named-rolls` | Dice are drawn by purpose; `ScriptedRNG` takes named rolls; the draw-order docs go | none |
| 3 | `v2-fight-state-value` | `FightState` replaces `R.FIGHT`, `R.POOL` and `current_status` on sheets; `resolve()` returns a new state; logs become commands + seed (replay, undo) | 1 |
| 4 | `v2-typed-events` | `resolve()` emits typed events; flags, `ev` and the summary's string parsing go; narration is templates per event | 3 |
| 5 | `v2-grid-relations` | Range is derived from positions; clinch, pin and hold are `state.grapples` relations; the pairwise range map goes | 3 |
| 6 | `v2-effect-steps` | Actions become `requires` + effect step lists; the data, the skill mirror and the editor's action form migrate; `resolve()` dispatches steps | 4, 5 |
| 7 | `v2-ai-from-rules` | The AI scores from the steps' expectations and exact branches through `resolve()`; the duplicated harm model goes (absorbs the parked `exact-chance-playouts`) | 2, 6 |
| 8 | `v2-docs-consolidation` | Specs + manual are the sources; `docs/dev/` shrinks to architecture and the non-obvious; CLAUDE.md is rewritten for V2 | 1–7 |

1 and 2 are small and independent: they can go first and in parallel. 3 is the pivot. 4 and 5 can run in parallel
after it. 6 is the largest (it touches data and the editor). 7 is where the payoff lands. 8 closes.

## Rules for every V2 change

- **Behaviour stays** unless the change says otherwise: the specs' scenarios keep passing, the shipped data plays the
  same. Where a change has to alter what a player sees (a log line, a file format), it says so in its proposal and
  updates the manual as usual.
- **The narrator's text is the contract.** The external narrator reads only the beat (the fight screen's blue
  `[ACT]` line), the summary (the orange `[...]` line) and `narration.txt`. No V2 change alters their words unless
  it says so on purpose; the JSON fields around them may change.
- **Old files still load.** `fight.state` files, fight logs, sheets and actions written before V2 load through a
  one-way migration on read (and `fights-uuid-names`-style tooling where a file must be rewritten). A V2 change never
  leaves `data/` unloadable.
- **Seeded results may change** (named rolls and the state value can reorder draws): such a change refreezes the AI
  snapshots and reruns the roster ratings, recording the levels, like an AI change.
- **Each change deletes what it replaces** in the same change (no parallel old and new paths left behind), except a
  compatibility shim it names and the change that removes it.
- The house rules in `openspec/config.yaml` apply unchanged (tests never read `data/`, engine without Textual, ruff
  clean, pyscn complexity ≤ 19, determinism per seed).

## Working on the branch

- `v2` is long-lived, created from `main` at `bf60e19`. Each change is a branch `changes/<name>` from `origin/v2`,
  merged into `v2` by PR (CI runs the selection on PRs to any base: `BASE: origin/${{ github.base_ref }}`).
- The `change-implementer` agent branches from `origin/main` today: when applying a `v2-*` change, tell it to use
  `origin/v2` as the base and to open the PR against `v2`.
- `main` keeps receiving content and small fixes; merge `main` into `v2` now and then (data edits merge cleanly
  until `v2-effect-steps`, after which `main`'s action edits need its migration script).
- Archive each change on `v2` after its PR merges, so `openspec/specs/` on `v2` describes V2. When V2 is done, `v2`
  merges into `main`.

## Shared formats across the changes

- **Fighter id**: the sheet file's stem, kept in memory as `c["_id"]`, read through `R.fid(c)` (#1).
- **`fight.state` versions**: no `version` = name-keyed (today); `"version": 2` = id-keyed (#1); `3` = the
  `FightState` record with `fighters`, `present`, `seq`, `sides`, `env` (#3); `4` = plus `turns` and `scenario` (the undo follow-up); `5` = plus `grapples` (#5). Each change
  reads every older version through one migration chain. `fight.commands` (#3) has its own `format` in its header.
- **Dice**: `dice.roll(name, who, spec)` with the names in `dice.ROLLS` (#2); the command log records each draw (#3).
- **`resolve(state, command, dice) -> (state, outcome)`** (#3); the outcome carries typed `events` and `names` (#4);
  effect steps emit those events and report `expected()` (#6), which the AI reads (#7).

## Decisions (2026-10-29)

Every question raised while writing the changes is settled; each change's design.md ("Open Questions") has the
detail. The author decided #1, #2 and #3's undo; the rest follows the changes' proposals, chosen by Claude at the
author's request.

- #1: display names stay unique within a fight. The CLI's JSON carries ids plus a `names` map (the narrator reads
  only the beat, the summary and `narration.txt`, which keep their words).
- #2: an unscripted roll fails the test unless the script passes `otherwise=`; a scripted value never rolled fails
  it too (`spare=True` opts out, with a reason).
- #3: undo on the fight screen is a follow-up (below); the CLI gets `fights-resolve undo` here. Turn order, round and
  `scenario_state` stay out of the state until that follow-up. `sides` and `env` move into `fight.state`. (The
  follow-up moved them in, and a resume keeps the saved order and actor instead of rolling initiative again.)
- #4: the CLI JSON keeps its flat keys next to `events` (#8 doesn't trim them). Events for facts not reported today
  come with the change that needs them.
- #5: CLI `status` stays per fighter.
- #6: `step` and `on_miss` as names; `on_crit` its own list; both `remove` semantics kept; cell effects stay out of
  the steps.
- #7: `R.expect_cells()` covers cell effects; no `trouble()` overrides up front; the defaults follow the
  checkpoint's numbers (exact if at most twice the cost and not weaker, else sampled on named rolls).
- #8: stale names in the specs warn; the budgets as designed; `next_features/13_faster_simulations.md` goes.

## Follow-ups (not written as changes yet)

- **Undo on the fight screen** (`v2-fight-screen-undo`, done, merged after #3 and alongside #4): `u` / `ctrl+z` takes
  the last turn back; turn order, round and the scenario state moved into `fight.state` (version 4). A resume now keeps
  the saved turn order instead of re-rolling initiative (on purpose).
- **Cell effects as steps**, after #7: not needed (decided 2026-10-30). `expect.py`'s `cells_events()` /
  `expect_cells()` are about 70 lines on the engine's own helpers (`fail_chance()`, `R.fall_landing()`,
  `R.cond_entries()`); the overlap with the `condition` and `damage` steps is a dozen lines.
- **#7's outcome**: the rules-based scoring is the default (it won 51.2% of 4000 mirror duels against the old one);
  exact playouts only tied the sampled ones at 2.2 times the cost, so by the decided rule sampled playouts stay the
  default (on named rolls) and exact ones are kept behind `Budget.exact`.

## Out of scope

- New game features. They go on `main` (or on `v2` once its foundation is in), not into these changes.
- Replacing Textual, pydantic or uv, or the JSON data format as a whole.
- Performance work beyond what falls out of the state value (parallel ratings become easy; do them when wanted).
