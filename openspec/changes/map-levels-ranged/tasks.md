## 1. Sight and range

- [ ] 1.1 `_sees_across()` and the cross-level branch in `sees()`; `flight_line` / `line_cells` across levels; shared `_SIGHT` cache.
- [ ] 1.2 `shot_dist()`; the throw range check, `range_mod`'s far, `positions_prose`'s horizon use it.
- [ ] 1.3 `lit_cells`, mapview's light loop, `inst_seen` / `features_within` restricted to one level.
- [ ] 1.4 Tests in `tests/test_levels.py` (fixture `two_level_loft.json`, extended if needed with a railing with cover and a counter under open air; update the editor fixture-map lists if a new fixture map is added): every scenario of "Sight and range across levels", "Rules stay within a level" (the lamp), `test_right_above` updated (apart, no jab; sight now depends on the open air).

## 2. Rolls and narration

- [ ] 2.1 High ground in `_attack_side` (`HIGH_GROUND`), `ev["high_ground"]`; cover across levels in `cover_at`; mirrors in `ai._engage` and `balance.roll_bonuses`.
- [ ] 2.2 Narration: summary head and beat for throwing down / up (names, no numbers; the no-digits check passes).
- [ ] 2.3 Tests: "High ground" and "Cover across levels" scenarios.

## 3. Falls and lint

- [ ] 3.1 `fall_drop` stops at the first non-open cell; `landing_cell` by walking steps from below (BFS from its standable neighbours when it blocks); obstacle `shoved` effects and `ev["fell"]["onto"]`; `ai.fall_cost` / `shove_cells` share the helpers.
- [ ] 3.2 Lint warning: open air above a cell that can't be stood on.
- [ ] 3.3 Tests: every "Falls" scenario (onto the counter, not into the next room, stopped on the middle level, lint).

## 4. AI

- [ ] 4.1 `threat_cells` per level with `shot_dist` and sight; `exposure` with `shot_dist` and the high-ground modifier; `_near_cells` proposes cross-level shooting cells; `place_score` `HIGH_GROUND_WORTH`; horizon with `shot_dist`; all gated on leveled grids.
- [ ] 4.2 Tests: the fight-ai scenarios; AI snapshots expected unchanged (single-level), refreeze only if they move and say why.

## 5. Docs and checks

- [ ] 5.1 `docs/dev/grid.md` (3-D sight, `shot_dist`, high ground, cross-level cover, fall landing), `docs/dev/ai.md`, `docs/manual/maps.md` / `rules.md` (what levels mean for throws and falls); `uv run python docs/manual/generate.py`.
- [ ] 5.2 `uv run ruff format --check .`, `uv run ruff check .`, `pyscn analyze src` (grade B or better), `uv run python tests/select.py --run`.
