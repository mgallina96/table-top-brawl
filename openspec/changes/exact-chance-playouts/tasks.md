## 0. Before starting

- [ ] 0.1 The author has picked this change up (it is parked); `deeper-ai-search` is merged and archived; rebase on
  main

## 1. Branching dice (ends at the checkpoint)

- [ ] 1.1 `src/fights/engine/resolve.py`: `need=` keyword on the single-check `randint()` calls (nerve, pass-out, resist, yield), a no-op
  for ordinary rngs and `ScriptedRNG`
- [ ] 1.2 `ai.BranchDice` (prefix, records past it, incomplete flag); `state_key()` for merging
- [ ] 1.3 Expansion: the attack/defense pair by margin classes (`balance.margins()` with `roll_bonuses()`), damage and
  heal by exact distribution with threshold branches and `DAMAGE_BANDS` quantiles, single checks as pass and fail
- [ ] 1.4 `lookahead(..., exact=True)`: enumerate, merge, weight; depth through `play_turn()`; `MAX_BRANCHES` with
  sampled fallback; scores and ties per design Decision 4; `Budget.exact` (default off)
- [ ] 1.5 Tests: weights sum to 1; jab hit weight equals `odds()`; exact vs 10 000 samples on every shipped action's
  `balance.scenario()` within tolerance; seed-independent; merging; the cap's fallback and its explanation; scene and
  pool untouched; the AI reference snapshots (`tests/test_frozen_ai.py`) unchanged with the switch off
- [ ] 1.6 `tests/bench_search.py --what exact`: E1 vs D1x10x3 and E2 vs D2x20x3 in mirror duels (≥ 400); ms per
  pick (2 and 4 fighters); branch counts; `bench_grid.py --check` with exact on
- [ ] 1.7 Results into design.md, `uv run pytest -n auto` green, push, draft PR, **stop** for the author

## 2. After the checkpoint

- [ ] 2.1 The chosen defaults (exact on or off, depth, cap); refreeze the AI reference (`uv run pytest tests/test_frozen_ai.py --snapshot-update`) if behaviour
  changes
- [ ] 2.2 CLAUDE.md: AI (exact playouts, `BranchDice`, the thresholds list to extend with new mechanics), the tests
  paragraph
