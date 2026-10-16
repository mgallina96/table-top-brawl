## 1. Before numbers

- [x] 1.1 Rerun `uv run python rating.py fighters/*.json --creature wolf --creature cyclops -n 30` and time it; record
  levels and time in design.md

## 2. Options with destinations

- [x] 2.1 `destinations(actor, a, t, scene, grid, sides)`: range-based cell pruning, `why_not(..., to=)`,
  `place_score()`, `DEST_PER_ACTION = 3`
- [x] 2.2 Pure movement intents (stay, safest, exit, object, ally in trouble)
- [x] 2.3 `options()` returns `to` (and `away`/`land` where the action needs them); every suggestion legal as given

## 3. Scoring

- [x] 3.1 `exposure()` with per-turn cached enemy reach; `EXPOSURE_WEIGHT`
- [x] 3.2 Flanking through `odds()` in `value()`; `FLANK_WORTH` in `place_score()`
- [x] 3.3 `potential()` from a cell with one free move; cache key includes positions
- [x] 3.4 `LATER` parts for movement toward objects and exits
- [x] 3.5 `explain()` names the move

## 4. Lookahead and fight screen

- [x] 4.1 `lookahead()` plays `to`/`away`/`land`; position term from the new cells
- [x] 4.2 `fight.py`: `select_pick()` sets dest/away and shows it on the map; auto turns use it; `rank_with_repeats()`
  fingerprint includes positions

## 5. Ratings and rebalance

- [x] 5.1 `duel()` placement (3,4 / 7,4, swapped every other duel)
- [x] 5.2 `balance.analyze()` reports reach
- [x] 5.3 Rerate; tune speed formula, dash/disengage costs, closing gates, weights until calibration holds; record
  after numbers and every data change in design.md; mirror data to the skill
- [x] 5.4 Remove the `xfail` from `test_rating.py` calibration (there was none left: the calibration tests pass as they are)

## 6. Tests

- [x] 6.1 Walk up and punch; flank preferred; not between two wolves; run for the door when wanting to yield; fetch
  the bottle; drag toward the wall when wall_slam pays
- [x] 6.2 Every option legal as given (random scenes, as in `test_the_ai_only_plays_legal_moves`)
- [x] 6.3 Determinism for a seed (suggest and duels)
- [x] 6.4 Fight screen: `i` sets the destination; an auto turn moves and acts
- [x] 6.5 Suggestion time on the arena with 4 fighters stays under 50 ms (marked slow if needed)
- [x] 6.6 `test_rating.py` ladder and frail < elite pass; `uv run pytest -n auto`

## 7. Docs

- [x] 7.1 CLAUDE.md: AI destinations, exposure, potential from a cell, ratings on the arena, the rebalance's data
  changes
