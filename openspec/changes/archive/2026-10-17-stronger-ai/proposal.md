> **Revised at the checkpoint (2026-10-17):** ratings use `choose()` always taking the best move (no lookahead,
> no repeat penalty in duels), racing goes into every profile, and mirror duels are the strength gate. See
> design.md "Decided at the checkpoint". The lookahead and quick-mode parts below are superseded.

## Why

The AI work so far treated "the strength ratings don't change" as a requirement. It isn't one. The AI should try to
make the best move (with the repeat avoidance it has today) and stay reasonably fast. If a stronger AI finds that a
"frail" sheet has a loophole that makes it strong, or that an "elite" one is weaker than it looks, the ratings should
say so.

That requirement left its mark in three places:

- **Ratings are played by a weak AI.** `rating.duel()` picks with `ai.choose()`: the heuristic one move ahead, no
  playouts, no position term, and 15% of the time one of the 2nd-4th best moves at random. The fight screen's
  `suggest()` plays the best 5 moves 100 times each. A loophole that needs one more turn to show is invisible to
  ratings.
- **AI changes were judged by agreement with the old AI.** `optimize-grid-ai` gated every decision-changing technique
  on top-1 agreement and regret against the unpruned AI, so a different move that wins more counted as a loss. The
  `DUEL` profile was kept bit-identical to the old behaviour (`frozen_ai.json`), and racing (stopping the playouts of
  a move clearly behind) was only allowed above 6 fighters.
- **A calibration rule.** `openspec/config.yaml` asks to rerun the roster after any `value()` change and check the
  frail sheets stay below the elite ones, and `test_roster_follows_the_tiers` asserts it.

## What Changes

**Measure first.** The first part is a measurement, ending at a checkpoint where the author picks the settings.
- A new offline tool, `tests/bench_rating.py`, rates the roster under candidate rating AIs:
  - today's `choose()`;
  - `choose()` always taking the best move;
  - `suggest()`'s lookahead at several run and move counts, with racing on and off and with repeat avoidance.
- For each candidate it reports:
  - **speed:** ms per AI turn, s per rung, and the roster time serial and with parallel duels;
  - **strength:** head-to-head mirror duels against today's AI and against the full lookahead;
  - **the levels:** how far each sheet's level moves.
- It proposes the cheapest candidate that isn't measurably weaker than the full lookahead and meets the time targets.

**Then, with the chosen settings:**
- **A rating profile, `ai.RATE`.** Duels pick the best suggestion (after the repeat penalty) through the lookahead
  with the chosen runs and moves. The random 15% is gone. `choose()` stays as a `quick` mode for tests and for the
  editor's first estimate.
- **Repeat avoidance moves into `ai.py`.** `ai.Repeats` holds the history, `fingerprint()` and the re-ranking. The
  fight screen and the duels share it. The fight screen's behaviour is unchanged.
- **Parallel duels.** `rate(..., jobs=)`, `rating.py -j N` (default: the CPU count), the editor's worker. Results are
  identical for any number of jobs: the seeds are per duel, and results are gathered in duel order.
- **Racing in every profile**, unless the measurement shows it costs strength. Then `DUEL` keeps all its runs.
- **Strength replaces stability as the gate.** An AI change is judged by self-play against the previous behaviour
  (kept behind a parameter while measured) and by the timing benchmarks, never by "ratings unchanged" or "agrees with
  the old AI".
  - Agreement and regret stay in `bench_quality.py` as information.
  - `frozen_ai.json` stays as a refactor guard and is refrozen when behaviour changes on purpose.
  - The tier test becomes a printed report.
  - The `config.yaml` house rule is rewritten to match.
- **Optional speed-ups, only if the time targets are missed:** situation caches keyed by HP band, and fewer playout
  runs for clearly calm turns. Each is kept only if it passes the strength gate.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-ai`:
  - duels choose the best suggestion, with the random pick removed;
  - the profiles: `RATE`, and racing everywhere;
  - repeat avoidance becomes part of the AI;
  - "Speed does not cost strength" is judged by self-play.
- `strength-rating`:
  - duels play with the `RATE` profile, with a quick mode;
  - duels run in parallel with identical results;
  - calibration keeps the baselines and drops the roster tiers.

## Impact

- `ai.py`: `RATE`, `Repeats` (from `fight.py`'s `history` / `fingerprint()` / `rank_with_repeats()`), racing in
  `lookahead()` for every profile, `choose()` without the random pick.
- `rating.py`: `duel()`, `rung()`, `rate()` (`jobs`, `quick`), CLI `-j`, `--quick`.
- `fight.py`: uses `ai.Repeats`; no behaviour change.
- `editor.py`: the rating worker runs the duels in processes; `stop` cancels the pending ones; quick estimate first.
- New `tests/bench_rating.py`; `tests/bench_quality.py` gains a self-play mode for a parameter's old and new values.
- Tests: `test_rating.py` (the tier test goes; jobs identity; quick vs `RATE`), `test_ai*.py`, `frozen_ai.json`
  refrozen.
- `openspec/config.yaml` house rule, CLAUDE.md (Strength rating, AI).
- **Ratings will move**, possibly a lot. The new roster levels are recorded in design.md.
- Pending changes `add-roster-rating`, `add-pack-rating`, `add-ai-personalities`, `rate-with-scene-tags` and
  `tag-aware-rating` say "the ladder stays exactly as it is". They need that line updated to "uses the rating
  profile" before they are implemented. Personalities also say "duels score moves without styles, so ratings don't
  move", which still holds for styles.
