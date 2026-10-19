## 1. Baseline

- [ ] 1.1 `tests/bench_quality.py --what deathmatch [-n N]`: Death Match with two roster sheets in Red and Blue, both AI-played, fixed seeds, a round cap; reports the share of acts aimed at a fixture, the finish rate and mean rounds
- [ ] 1.2 Run it on the current AI (at least 100 seeds) and record the figures in this change's design (a "Results" section)

## 2. AI

- [ ] 2.1 `engine/ai.py`: `real_foe(actor, o, sides)` (not allied, not fixed); use it in `live_foes()`, `potential()`'s targets and `decided()`
- [ ] 2.2 `evaluate()`: skip a fixture's `trouble()` and done-with score; its own potential still counts
- [ ] 2.3 `body()`: harm on a fixed enemy becomes one part, "breaks the trap's threat" (`removed * menace * TRAP_TURNS`, plus the kill bonus); `menace` from `threat()` / `fixed_shot()` times the actor's side members it reaches now; `TRAP_TURNS = 3`
- [ ] 2.4 `advance()`: with no real foe reachable, recompute paths with fixtures passable; the fixture on the shortest path nearest the actor becomes the goal, valued as threatening the actor
- [ ] 2.5 `explain()` shows the new part by its label

## 3. Tests

- [ ] 3.1 `tests/test_ai_grid.py` (fixed creatures section): a far trap is worth 0 and isn't a goal; next to a blade with no way out and no fighter in reach, the AI hits it; next to both a blade and a fighter, it hits the fighter; a playout with only one side and a trap left is decided; the plugged corridor (synthetic map) is marched to and broken, then the AI walks on
- [ ] 3.2 Death Match on the shipped scenario: a short seeded test that both AI-played fighters' first moves close on each other, not on a blade
- [ ] 3.3 `uv run pytest -n auto`; `tests/test_frozen_ai.py` passes unchanged (no frozen position has a fixture; if one does, refreeze with `tests/bench_grid.py --freeze` in the behaviour commit)

## 4. Gates

- [ ] 4.1 `--what deathmatch` after the change: fixture share below 10% over at least 100 seeds, finish rate not lower; tune `TRAP_TURNS` if needed; record the figures in the design's Results
- [ ] 4.2 Strength gate `uv run python tests/bench_quality.py --what versus` (at least 400) for the record (expected unchanged: no fixtures in mirror duels)
- [ ] 4.3 Timing: `uv run python tests/bench_grid.py --check` (compare with main: five targets already miss there)
- [ ] 4.4 Ratings: none to rerun (fixtures aren't rated, rating duels have none); say so in the PR

## 5. Docs

- [ ] 5.1 `docs/dev/ai.md`: fixtures as hazards, the threat-removed worth, `TRAP_TURNS`, the in-the-way goal, the deathmatch bench; `docs/dev/testing.md`: the new bench mode
- [ ] 5.2 Manual: `docs/manual/ai.md` and `docs/manual/creatures.md` (how the AI treats traps)
