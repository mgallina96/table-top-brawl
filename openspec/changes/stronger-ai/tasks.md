## 1. Measure (ends at the checkpoint)

- [x] 1.1 `ai.Budget` gains `top`, `runs`, `race` (`DUEL`/`FIGHT` unchanged by default); `rating.duel()` takes a
  `picker` so a candidate can play a duel (default today's `choose()`, nothing else changes yet)
- [x] 1.2 `ai.Repeats` (moved from `fight.py`: history, `fingerprint()`, re-ranking, `REPEAT_STEP`); `FightApp` uses
  it with no behaviour change (the existing repeat tests pass unchanged)
- [x] 1.3 `rung(..., jobs=)` / `rate(..., jobs=)` with a process pool, results by duel index, `stop` cancelling;
  identity test `jobs=1` vs `jobs=2`
- [x] 1.4 `tests/bench_rating.py` (offline): candidates `Q0`, `Q1`, `L10x3r`, `L20x3r`, `L20x5r`, `L50x5r`,
  `L100x5r`, `L100x5` (ceiling); per candidate ms per AI turn (mean, p95), s per 30-duel rung, the house-rule roster
  rating's wall time at `-j 1` and `-j 8`, every roster sheet's and creature's level with low/high and its shift from
  `Q0`, mean duel turns and draw share
- [x] 1.5 Strength in the bench: head-to-head duels (roster sheets against each other and against baselines 4, 5 and
  6, both colours, swapped, same seeds, draws half) of each candidate against `Q0` and against the ceiling, at least
  400 duels each, win share with the 95% interval; `L100x5r` against `L100x5` for racing
- [x] 1.6 The selection rule printed as a proposal (cheapest candidate not measurably weaker than the ceiling that
  meets ≤ 180 s roster at `-j 8` and ≤ 30 s per sheet; else the trade-off), and the racing verdict
- [x] 1.7 Write the results into `design.md` ("Results": the tables, old and new roster levels, the proposal), keep
  `uv run pytest -n auto` green, push, open the PR as a **draft** and **stop**: report the results to the author;
  the author picks the candidate and confirms the targets

## 2. Ratings with Q1, racing everywhere

- [ ] 2.1 `choose()` without the random pick (always the best, ties by option order); `rating.duel()`'s default
  picker is that `choose()`, with no `Repeats`; remove the duel's `Repeats` recording
- [ ] 2.2 `DUEL` and `FIGHT` with `race_small=True`; refreeze `tests/frozen_ai.json` and say so in the commit
- [ ] 2.3 `rating.py -j N` (default `os.cpu_count()`), `rating.py --report` (each sheet's level, tier, stat sum)
- [ ] 2.4 Editor: the rating worker runs the duels with `jobs=max(1, cpu_count - 1)`; `stop` cancels pending duels;
  progress per rung as today

## 3. The strength gate

- [ ] 3.1 `tests/bench_quality.py --what versus --param NAME=OLD,NEW`: mirror duels (≥ 400, sides swapped, interval)
  and mirror fights; `--what decisions` keeps agreement and regret as information
- [ ] 3.2 Replace `test_roster_follows_the_tiers` by the baselines calibration only (5 and 6 within 0.6, 6 above 5)
- [ ] 3.3 `openspec/config.yaml` house rule: AI decision changes run the mirror-duel strength gate and the timing
  benchmarks; ratings may move: rerun the roster and record the new levels in the change

## 4. Tests

- [ ] 4.1 `tests/test_rating.py`: `jobs=1` vs `jobs=2` identical (kept from part 1); stop with a pool; `--report` and
  `-j` on the CLI; duels are repeatable and pick the best move
- [ ] 4.2 `tests/test_ai*.py`: `choose()` never returns a second-best for any rng state; racing in `DUEL` (a clearly
  worse move stops after 20 runs in a two-fighter scene)
- [ ] 4.3 `tests/test_fight.py`: the repeat tests unchanged
- [ ] 4.4 `uv run pytest -n auto` green; `tests/bench_grid.py --check` no worse than on main

## 5. Rerun and docs

- [ ] 5.1 Rerun `uv run python rating.py fighters/*.json --creature wolf --creature cyclops -n 30` and record the old
  (Q0) and new (Q1) levels in `design.md`
- [ ] 5.2 Mirror duels for racing in `DUEL` (L100x5r vs L100x5, already measured) noted as the gate's first use
- [ ] 5.3 CLAUDE.md: Strength rating (the best move, no repeat penalty, `-j`, `--report`, no tier requirement), AI
  (`Repeats`, racing in every profile, the mirror-duel strength gate), the tests paragraph (`bench_rating.py`)
