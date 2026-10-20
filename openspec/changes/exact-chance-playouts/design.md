## Context

- **Where the dice come from:** every die in the engine goes through `rng.randint(a, b)` (attack and defense d10s,
  `roll_dice()` for damage and heal, nerve, pass-out, resist, scramble contests, initiative) or `rng.random()`
  (initiative tie-breaks only).
- **Playouts:** `ai.lookahead()` wraps a seeded `random.Random` in `Dice` (which counts draws) and runs `resolve()` on
  `R.fork()` copies, run i with `SIM_SEED + i`. After `deeper-ai-search` it rolls depth more turns with `play_turn()`.
- **Exact odds:** `balance.margins(atk, dfn)` gives the 100 margins of the d10 pair, `odds()` the hit and crit shares,
  and `roll_bonuses()` the modifiers `resolve()` applies.
- **Today's default** (after `deeper-ai-search`): depth 1, 10 runs, top 3 moves.

## Goals / Non-Goals

**Goals:**
- Playouts whose score is an exact expectation over the outcomes that matter, with no sampling noise, through
  `resolve()` (no second rules engine).
- At most the cost of `D1x10x3` for the same depth.

**Non-Goals:**
- A tree over moves (only dice branch here).
- Changing `value()` or ratings.
- Exactness beyond the cap: very dice-heavy turns fall back to sampling.

## Decisions

### 1. `BranchDice`: dice that branch

`BranchDice(prefix)` returns `prefix[k]` for the k-th `randint()` call. Past the prefix it records the call's range
(`(a, b)`), returns a provisional value (the range's lowest), and marks the run as incomplete. The playout driver:

1. runs `resolve()` with an empty prefix and reads the first recorded call;
2. expands that call into its branches (Decision 2), each a prefix plus a weight;
3. re-runs each branch on a fresh `R.fork()` and repeats, until every branch is complete;
4. merges branches whose resulting scenes are equal (`state_key()`: every fighter's status plus `R.POOL`), summing
   their weights.

A run is re-executed from the start for each branch (no snapshotting inside `resolve()`). That is simple and keeps
`resolve()` untouched. The cost is bounded by the cap.

`random()` (initiative tie-breaks) is never asked inside a playout turn. If it ever is, it returns 0.5, and a test
watches for it.

### 2. How a call expands

- **The attack/defense d10 pair** is the first two `randint(1, 10)` calls of an opposed action, known from the action
  (`balance.rolls(a)`). They are expanded together into margin classes:
  - **the thresholds:** 0 (hit), 5 (crit), and every `min_margin` in the action's `on_hit` / `on_crit` entries,
    `submission`, `compel` and `interrupt`;
  - **one branch per class:** a representative pair (the most common margin in the class), weighted by the class's
    share of the 100 pairs with the turn's modifiers (`roll_bonuses()`).

  The action's own condition entries use only these thresholds, so the outcome inside a class doesn't depend on
  which pair it was.
- **A damage or heal roll** (`roll_dice()`: n calls of `randint(1, s)`) is expanded as a whole, the sum's distribution
  computed exactly. The values that put the target across a threshold get their own branch: HP ≤ 0, HP < −max/2,
  HP ≤ 30% max (nerve), damage ≥ `WAKE_DAMAGE` for an unconscious target, ≥ `broken_by_damage`. The rest are grouped
  into at most `DAMAGE_BANDS` (3) quantile bands, each with its mean as representative.
- **Any other single d10** (nerve, pass-out, resist, yield) expands into pass and fail at its dc, two branches with
  exact weights. The dc is read from the `randint` call's context: the engine passes it through a keyword (`need=`) on
  those calls, a no-op for ordinary rngs (a small change in `src/fights/engine/resolve.py`, and the only one).

### 3. The cap and the fallback

`MAX_BRANCHES` (64) per move per playout depth. When an expansion would exceed it, the move's remaining uncertainty is
sampled instead: the open branches get `RUNS_FALLBACK` (10) random completions each, as today. Its explanation says
"sampled". With depth 1 and typical actions, an attack's 3-4 classes × damage 2-4 bands × the reply's 3-4 × its 2-4 is
about 36-256 before merging. So the cap is tuned in the bench, and branch merging is what keeps it low.

### 4. Scores and ranking

A move's score is Σ weight × (evaluate(after) − before), with the later-turn parts added as today. Exact moves have no
sampling error, so:

- `apart()` and `tied` don't apply between two exact moves: equal scores within 1e-9 are tied and the heuristic breaks
  them;
- racing doesn't apply (nothing to stop early).

A move that fell back to sampling keeps today's noise rules against the others.

### 5. Measurement and checkpoint

`tests/bench_search.py --what exact`:

- **Strength:** mirror duels (≥ 400), exact depth 1 (`E1`) against `D1x10x3`, and exact depth 2 (`E2`) against
  `D2x20x3`.
- **Speed:** ms per pick (mean, p95) on the arena with 2 and 4 fighters, and the branch counts (mean, p95, how often
  the cap is hit).
- **Crowds:** `bench_grid.py --check` with exact on.

The PR opens as a draft and stops. The author chooses: exact as the default, at which depth, and the cap.

## Risks / Trade-offs

- **Hidden thresholds:** a mechanic whose outcome depends on a die in a way the classes don't capture would be
  mis-weighted. That covers a new effect keyed on an exact margin, or damage that matters at a value we don't list.
  Mitigations:
  - one test compares exact against 10 000 sampled runs on every shipped action's scenario
    (`balance.scenario()`), within tolerance;
  - a new threshold must be added to the list (noted in CLAUDE.md).
- **Cost blow-ups** on dice-heavy turns: bounded by the cap's fallback.
- **The `need=` keyword** touches the engine's dice calls. It's a no-op for `random.Random`, and `ScriptedRNG` ignores
  it.

## Open Questions

- Default, depth and cap: decided at the checkpoint.
