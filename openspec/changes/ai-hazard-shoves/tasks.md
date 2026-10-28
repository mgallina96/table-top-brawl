## 1. Engine helper

- [ ] 1.1 `resolve.py`: `shove_cells()` returning the cells a push / drag / throw landing would move the target through and stop on (and the blocking cell a push ends against), with no state change, built from the same code paths `resolve()` uses.
- [ ] 1.2 Tests: on a fixture map, the helper's cells match the target's real path and stop in a `resolve()` on a fork, for push (free run, stopped by a wall, stopped by a fighter), drag (default and given `to`) and throw (default and given `land`).

## 2. The AI

- [ ] 2.1 Refactor `hazard()` so one per-effect cost serves `enter`/`stay` (the actor) and `shoved` (a target); `shoved_harm()`.
- [ ] 2.2 The "terrain: shoved into X" part for push / drag / throw, times hit chance, through the damage harm path (lethality, done-with, style).
- [ ] 2.3 Push range: no "backing off"; the range part from the target's cell after the push.
- [ ] 2.4 Throw `land` and drag `to` chosen by hazard worth when they differ (drag moves included in the moves list for that).
- [ ] 2.5 `WALL_WORTH` plus the slammed cell's harm in `place_score` / `rough`; exposure term "terrain: could be shoved into X".
- [ ] 2.6 Keep functions at pyscn complexity 19 or less.
- [ ] 2.7 Tests (`tests/test_ai_hazards.py`, fixture map under `tests/fixtures/data/maps/` named for its purpose, e.g. `shove_hazards.json`, with a stairwell-like `shoved` hazard, a window-like blocking hazard and a hidden one): every scenario of the delta spec; plus a suggestion test where the shove into the hazard is among the playouts' top 3 and chosen for a STR 5 sheet in the stairwell set-up.

## 3. Snapshots, ratings, docs, checks

- [ ] 3.1 Refreeze `uv run pytest tests/test_frozen_ai.py --snapshot-update` (that file only, not under -n) in the commit that changes behaviour; say so in the PR.
- [ ] 3.2 Rerun `uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30` and record the levels in design.md ("What changed in practice").
- [ ] 3.3 `docs/dev/ai.md` (the hazard part, the helper, landing/drag choice, exposure); the manual page that says what the AI considers, if any.
- [ ] 3.4 `uv run ruff format --check .`, `uv run ruff check .`, `pyscn analyze src` (grade B or better), `uv run python tests/select.py --run`.
