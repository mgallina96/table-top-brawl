## 1. Before numbers

- [ ] 1.1 Rerun `uv run python rating.py fighters/*.json --creature wolf --creature cyclops -n 30` and time it; record
  levels and time in design.md

## 2. Options with destinations

- [ ] 2.1 `destinations(actor, a, t, scene, grid, sides)`: range-based cell pruning, `why_not(..., to=)`,
  `place_score()`, `DEST_PER_ACTION = 3`
- [ ] 2.2 Pure movement intents (stay, safest, exit, object, ally in trouble)
- [ ] 2.3 `options()` returns `to` (and `away`/`land` where the action needs them); every suggestion legal as given

## 3. Scoring

- [ ] 3.1 `exposure()` with per-turn cached enemy reach; `EXPOSURE_WEIGHT`
- [ ] 3.2 Flanking through `odds()` in `value()`; `FLANK_WORTH` in `place_score()`
- [ ] 3.3 `potential()` from a cell with one free move; cache key includes positions
- [ ] 3.4 `LATER` parts for movement toward objects and exits
- [ ] 3.5 `explain()` names the move

## 4. Lookahead and fight screen

- [ ] 4.1 `lookahead()` plays `to`/`away`/`land`; position term from the new cells
- [ ] 4.2 `fight.py`: `select_pick()` sets dest/away and shows it on the map; auto turns use it; `rank_with_repeats()`
  fingerprint includes positions

## 5. Ratings and rebalance

- [ ] 5.1 `duel()` placement (3,4 / 7,4, swapped every other duel)
- [ ] 5.2 `balance.analyze()` reports reach
- [ ] 5.3 Rerate; tune speed formula, dash/disengage costs, closing gates, weights until calibration holds; record
  after numbers and every data change in design.md; mirror data to the skill
- [ ] 5.4 Remove the `xfail` from `test_rating.py` calibration

## 6. Tests

- [ ] 6.1 Walk up and punch; flank preferred; not between two wolves; run for the door when wanting to yield; fetch
  the bottle; drag toward the wall when wall_slam pays
- [ ] 6.2 Every option legal as given (random scenes, as in `test_the_ai_only_plays_legal_moves`)
- [ ] 6.3 Determinism for a seed (suggest and duels)
- [ ] 6.4 Fight screen: `i` sets the destination; an auto turn moves and acts
- [ ] 6.5 Suggestion time on the arena with 4 fighters stays under 50 ms (marked slow if needed)
- [ ] 6.6 `test_rating.py` ladder and frail < elite pass; `uv run pytest -n auto`

## 7. Docs

- [ ] 7.1 CLAUDE.md: AI destinations, exposure, potential from a cell, ratings on the arena, the rebalance's data
  changes
