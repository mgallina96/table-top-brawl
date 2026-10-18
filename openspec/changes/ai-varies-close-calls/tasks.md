## 0. Before starting

- [x] 0.1 `ai-breaks-standoffs` is merged and archived; rebase on main

## 1. AI

- [x] 1.1 `ai.Recent` (per fighter: last two action ids); `pick_varied(ranked, rng, recent, name)` (design Decision 1)
  with `CLOSE_MARGIN` 0.5, `CLOSE_TEMP` 0.5, `RECENT_STEP` 0.75; forced picks untouched
- [x] 1.2 Tests (`tests/test_variety.py`): tied moves both picked over many draws, weights favour the best, a clear
  winner always picked, recency flips a 0.5 lead, a 4.0 lead survives, unplayed entries never candidates, the same
  rng gives the same picks

## 2. Fight screen

- [x] 2.1 `FightApp.ai_rng` (`random.Random(f"{seed}:ai")`), `FightApp.recent` noted in `after_turn()`; the varied
  pick in `thought()` after stall and repeats, drawn once per `turn_no`; `explain_pick()` parts
- [x] 2.2 Tests (`tests/test_fight.py`, `tests/tui.py` helpers): two seeded all-AI fights give identical logs; the
  dice of turn 1 are the same with variety on and off; `i` then the auto turn play the same move

## 3. Checks

- [x] 3.1 No benchmarks or strength gates for this change (the author will try it by hand); `bench_quality.py` is not
  touched
- [x] 3.2 `tests/test_frozen_ai.py` unchanged; the roster rating unchanged; `uv run pytest -n auto` green

## 4. Docs

- [x] 4.1 CLAUDE.md: AI (`pick_varied`, `Recent`, the constants, fight screen only), the fight screen (`ai_rng`, the
  explanation)
