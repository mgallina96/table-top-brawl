## 1. Measure (ends at the checkpoint)

- [ ] 1.1 `ai.Budget` gains `top`, `runs`, `race` (`DUEL`/`FIGHT` unchanged by default); `rating.duel()` takes a
  `picker` so a candidate can play a duel (default today's `choose()`, nothing else changes yet)
- [ ] 1.2 `ai.Repeats` (moved from `fight.py`: history, `fingerprint()`, re-ranking, `REPEAT_STEP`); `FightApp` uses
  it with no behaviour change (the existing repeat tests pass unchanged)
- [ ] 1.3 `rung(..., jobs=)` / `rate(..., jobs=)` with a process pool, results by duel index, `stop` cancelling;
  identity test `jobs=1` vs `jobs=2`
- [ ] 1.4 `tests/bench_rating.py` (offline): candidates `Q0`, `Q1`, `L10x3r`, `L20x3r`, `L20x5r`, `L50x5r`,
  `L100x5r`, `L100x5` (ceiling); per candidate ms per AI turn (mean, p95), s per 30-duel rung, the house-rule roster
  rating's wall time at `-j 1` and `-j 8`, every roster sheet's and creature's level with low/high and its shift from
  `Q0`, mean duel turns and draw share
- [ ] 1.5 Strength in the bench: head-to-head duels (roster sheets against each other and against baselines 4, 5 and
  6, both colours, swapped, same seeds, draws half) of each candidate against `Q0` and against the ceiling, at least
  400 duels each, win share with the 95% interval; `L100x5r` against `L100x5` for racing
- [ ] 1.6 The selection rule printed as a proposal (cheapest candidate not measurably weaker than the ceiling that
  meets ≤ 180 s roster at `-j 8` and ≤ 30 s per sheet; else the trade-off), and the racing verdict
- [ ] 1.7 Write the results into `design.md` ("Results": the tables, old and new roster levels, the proposal), keep
  `uv run pytest -n auto` green, push, open the PR as a **draft** and **stop**: report the results to the author;
  the author picks the candidate and confirms the targets

## 2. Ratings with the chosen profile

- [ ] 2.1 `ai.RATE` with the chosen `RATE_TOP`, `RATE_RUNS` and racing; `lookahead()` races per the profile; racing
  in `DUEL`/`FIGHT` only if the racing comparison passed
- [ ] 2.2 `choose()` without the random pick (always the best, ties by option order)
- [ ] 2.3 `rating.duel()` plays the first move of `suggest(..., budget=AI.RATE)` after the duel's `Repeats`;
  `rate(..., quick=True)` / `rating.py --quick` use `choose()` and are marked quick in `describe()`
- [ ] 2.4 `rating.py -j N` (default `os.cpu_count()`), `rating.py --report` (each sheet's level, tier, stat sum)
- [ ] 2.5 Editor: the rating worker shows the quick estimate first, then the full rating with
  `jobs=max(1, cpu_count - 1)`; `stop` cancels pending duels; `rating_cache` keyed with the mode

## 3. The strength gate

- [ ] 3.1 `tests/bench_quality.py --what versus --param NAME=OLD,NEW` (mirror duels and fights, ≥ 400, interval);
  `--what decisions` keeps agreement and regret as information
- [ ] 3.2 Replace `test_roster_follows_the_tiers` by the baselines calibration only (5 and 6 within 0.6, 6 above
  5); refreeze `tests/frozen_ai.json` (behaviour changes on purpose here) and note it in the commit
- [ ] 3.3 `openspec/config.yaml` house rule: AI decision changes run the strength gate and the timing benchmarks;
  ratings may move: rerun the roster and record the new levels in the change

## 4. Optional speed-ups (only if 1.6 found no candidate within the targets)

- [ ] 4.1 HP bands in `situation_key`, behind a parameter, through the strength gate
- [ ] 4.2 Calm turns (no enemy reachable this turn, none in reach of the actor) get `RACE_RUNS` only, behind a
  parameter, through the strength gate

## 5. Tests

- [ ] 5.1 `tests/test_rating.py`: rating tests that check mechanics use `quick`; one `RATE` determinism test (one
  rung, few duels); `jobs=1` vs `jobs=2` identical; stop with a pool returns None; `--quick` and `--report` on the
  CLI; the suite grows by at most about 15 s on `-n auto`
- [ ] 5.2 `tests/test_ai*.py`: `choose()` never returns a second-best; `Repeats` penalty 3.0 after three plays; the
  `RATE` profile plays `RATE_TOP` moves; racing per profile
- [ ] 5.3 `tests/test_fight.py`: the repeat tests unchanged and passing through `ai.Repeats`
- [ ] 5.4 `uv run pytest -n auto` green; `tests/bench_grid.py --check` no worse than on main

## 6. Rerun and docs

- [ ] 6.1 Rerun `uv run python rating.py fighters/*.json --creature wolf --creature cyclops -n 30` and record the old
  and new levels in `design.md`; look at the biggest movers' breakdowns and note what they exploit (or the engine
  bug they found)
- [ ] 6.2 CLAUDE.md: Strength rating (RATE, quick, `-j`, `--report`, no tier requirement), AI (`Repeats`, profiles,
  racing, the strength gate), the tests paragraph (`bench_rating.py`)
