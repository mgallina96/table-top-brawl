> **Superseded on the `v2` branch (2026-10-29)** by `v2-ai-from-rules`, which builds exact playouts on named
> rolls and the pure `resolve()` (see its design.md, Decision 7, for what of this change it reuses). Kept here as the
> record; on `main` it stays parked.

> **Parked (2026-10-17):** written to keep the idea. Not the next step. The author's order is `deeper-ai-search`,
> then mechanics (`add-grid-terrain`, `add-fixed-creatures`, `add-trap-cells`). Implement only when the author picks
> it up again.

## Why

The AI's playouts sample dice: each candidate move is resolved about 10 times with random rolls (common across
candidates), the reply is played, and the results are averaged. With so few runs, luck still decides some picks: a
lucky run can make a worse move look better. That is probably part of why deeper playouts stopped helping in
`deeper-ai-search`: each extra turn adds dice, and the noise grows.

The rules' probabilities are fixed. A player choosing "the best odds on paper" doesn't sample. The quick heuristic
(`value()`) already works this way for one move (exact hit and crit odds from `balance.odds()`, expected damage), but it
can't see the reply. The best of both would be the playouts' generality (everything goes through `resolve()`, so any
mechanic counts) with exact weights instead of random runs.

## What Changes

**Exact-chance playouts, behind a switch:** instead of N random runs, each move (and each reply) is resolved once per
**outcome branch**, each branch weighted by its exact probability.

- **`BranchDice`** replaces `Dice` in a playout. `resolve()` draws every die through `randint()` (11 call sites), so
  `BranchDice` can:
  - feed chosen values;
  - record what was asked;
  - let the playout enumerate the branches.
- **The attack and defense pair** (100 combinations) collapses into margin classes taken from the action: miss, hit,
  crit (margin ≥ 5), and a band for each `min_margin` the action's effects use. One representative pair per class, the
  class's exact weight from the 100 pairs.
- **Other dice** (damage, nerve, pass-out, holds, resists) are enumerated by value, and branches that lead to the same
  scene state are merged. Damage averaged across its range would hide the thresholds that change a fight (0 HP down,
  dead, the 30% nerve check, 4 damage waking someone), so damage values are enumerated when they cross one, and
  grouped into quantiles otherwise.
- **A cap per move** (`MAX_BRANCHES`) bounds the work. Beyond it the playout falls back to sampling, and the
  explanation says so.
- **Scoring:** a move's score is the probability-weighted mean of `evaluate()` over its branches. There is no noise,
  so no `tied` and no racing are needed for exact moves. The variance can still be reported.

**Measured, with a checkpoint** (as before): exact depth 1 against `D1x10x3` (today, after `deeper-ai-search`) in
mirror duels (≥ 400) and on speed (arena with 2 and 4 fighters, `bench_grid.py --check`). Also exact depth 2 against
sampled depth 2, to see whether removing the noise unlocks depth.

**If exact wins** it becomes the default, and it is the base for a later tree search (the "line finder" idea: branching
over moves as well as dice, offline, to find multi-turn setups).

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-ai`: exact-chance playouts (a switch, chosen by measurement).

## Impact

- `src/fights/engine/ai.py`: `BranchDice`, branch enumeration and merging in `lookahead()`, `Budget.exact`, the margin classes per action
  (reusing `balance.margins()` / `roll_bonuses()`).
- `src/fights/engine/resolve.py`: no rule changes; maybe a helper exposing an action's margin thresholds.
- New bench mode in `tests/bench_search.py`.
- Tests: weights sum to 1, exact equals the analytic odds for a single jab, merged states, the cap's fallback,
  determinism, scene and pool untouched.
- Ratings unchanged (they use `choose()`).
