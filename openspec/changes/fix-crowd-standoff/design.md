## Context

- **`advance()`** (`src/fights/engine/ai.py`) returns the march, `(d, name, worth, marching, e)`. While no blow is
  possible this turn (`marching`, the enemy beyond speed + 1 path steps), its worth is at least `ADVANCE_FLOOR`
  (1.0): "a free move beats waiting".
- **`_walker_goal()`** turns it into a goal. For a march, the risk is the change in exposure to the other enemies
  (`exposure(start) - exposure(d)` over `foe_rows` of the rest) plus any terrain parts. It passes
  `(*risk, ("later: advancing on X", worth))`. When walking towards a pack, the exposure part is −0.8 to −1.6, so the
  march nets about 0.
- **The idle moves:** `_body_self()` gives `catch_breath` "not winded +0.3" at full stamina, `guard` (cover up) its
  stance value (about +0.25 net), and waiting 0.
- **The investigation** (on main after `a10186a`) found:
  - the crowd test (seed 3, 6 people against 20 wolves, `big_map()`) fails on the new sheets, 60 of 60 idle;
  - over seeds 1–8, seeds 4 and 8 fail with the old sheets, and 2, 3 and 4 with the new ones;
  - a monkeypatch of exactly this fix gave 0 idle turns in all 16 runs, with blows in every one;
  - `test_ai.py`, `test_ai_crowd.py`, `test_ai_far.py`, `test_ai_grid.py`, `test_stall.py` and `test_terrain.py` stayed
    green (208 tests);
  - lowering `catch_breath` alone only moved the idling to `guard`.
- **Stall pressure** (`ai.Stall`) is one clock per fight. Any harm elsewhere resets it, so it doesn't break local
  standoffs. It is not changed here.

## Goals / Non-Goals

**Goals:**

- A march nets at least `ADVANCE_FLOOR` after its risk, so packs close in instead of resting.
- The crowd test covers several seeds, so a standoff can't hide behind one lucky seed.

**Non-Goals:**

- A local stall clock for big brawls. It might be a later change if standoffs show up in play again.
- Retuning `catch_breath`, `guard` or the exposure model.

## Decisions

1. **The floor applies to the net, inside `_walker_goal()`.** For `marching`:
   - risk parts first (exposure, terrain), as today;
   - then `advancing = max(worth, ADVANCE_FLOOR - sum(x for _, x in risk))`;
   - then `goal(d, (*risk, (f"{LATER}advancing on {name}", advancing)))`.

   The explanation still shows the exposure. The advancing part is what grows ("advancing +2.3, exposure −1.3").
   When the march lowers the exposure (`delta > 0`), `sum(risk)` is positive and the floor asks for less: `worth`
   still wins through the `max`. Not marching (a blow possible this turn): unchanged. Its docstring and `advance()`'s
   say the floor is net of risk.

   Alternative considered: ignoring the exposure for marches. That would lose the march's preference between cells,
   such as a less exposed approach.

2. **The seeds test.** `test_twenty_wolves_against_six_people_do_not_stall` is parametrized over seeds 1–8 with the
   same bounds: idle at most 10%, blows land, and lone fighters move. A unit test builds the investigation's moment (a
   wolf 6 path steps from a person in a group, full stamina) and asserts that the march's net is at least 1.0, and that
   it ranks above `catch_breath`, `guard` and `wait`. If the 8 seeds make the file noticeably slower, that's fine:
   it's the point. If they take more than a few seconds in total, mark the extra seeds `slow`, but keep at least 3 in
   the default run.

3. **House rules for an AI change.** Refreeze `tests/frozen_ai.json` (`uv run python tests/bench_grid.py --freeze`) in
   the behaviour commit, and say which scenes moved. Rerun the roster ratings
   (`uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30`) and record them against the
   ones before. No strength gate.

## Risks / Trade-offs

- **Fighters walk into packs more readily.** That is the intended rule ("a free move beats waiting"). The exposure
  still ranks one approach cell against another, and it still counts once a blow is possible.
- **Ratings may move.** Duels are 1-on-1 with no pack exposure, so the march's risk there is small and the effect
  should be small. They're rerun and recorded.

## Open Questions

None.

## What changed in practice

- **Idle turns per seed** (the crowd test, six people against twenty wolves, 14 rounds, fixture sheets in
  `tests/fixtures/data/`), idle turns out of checked turns:

  | seed | main | branch |
  |---|---|---|
  | 1 | 4/316 | 0/351 |
  | 2 | 33/349 | 0/302 |
  | 3 | 5/340 | 0/270 |
  | 4 | 54/357 (fails) | 0/341 |
  | 5 | 1/324 | 0/332 |
  | 6 | 0/322 | 0/319 |
  | 7 | 0/232 | 0/336 |
  | 8 | 74/353 (fails) | 0/337 |

  Blows land in every run. The unit test's wolf (6 path steps from the pack) had exposure −2.25 against the floor's
  1.0, so its march netted −1.25 before; now it reads "advancing on P0 +3.2, exposure −2.2", 1.0 net, top of its
  ranking.
- **The 8 seeds all stay in the default run.** Each takes 5–8 s alone (about 55 s serial), more than "a few
  seconds", but the delta spec's scenario names every seed 1–8, the repository has no `slow` marker (adding one would
  mean deselecting it by default and changing CI), and under `pytest -n auto` they run on separate workers, so the
  suite's wall time is set by the editor tests (60+ s for one), not by them.
- **`tests/frozen_ai.json`:** refrozen (`bench_grid.py --freeze`, fixtures); no scene moved, the file is unchanged.
  The frozen scenes are within a blow's reach, or not pack marches.
- **Roster ratings** (`fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30`, real data): every
  level, interval, win rate and action share is identical on main and the branch (for example wolf 6.2 (6.0–6.4),
  cyclops 11.6 (11.2–12.0), zoya_mitchell 6.6 (6.3–6.9), irina_prikhodko 3.6 (3.5–3.8)). Duels have no other enemy
  to be exposed to, so the march's risk there is 0 and the floor already held.
- **pyscn:** `src/` grades B (81) on main and on the branch, with the same sub-scores.
