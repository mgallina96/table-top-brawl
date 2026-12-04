## 1. The shared area

- [x] 1.1 Expose (or reuse) a rules helper that gives a death action's caught fighters from a bearer's cells with
      someone placed on a given cell, the same code `fire_death_actions()` fires with; the one-target expectation of
      a death action with the bearer as actor (attack on stat + `to_hit` only)

## 2. The kill's blast

- [x] 2.1 In a move's worth, for each target (one-target, hits, areas) that a class's expected damage brings below the
      death line and that has death actions: the "sets off <action name>" part, the summed signed trouble of the blast
      over everyone caught (the actor on the move's end cell), times the chance to kill
- [x] 2.2 Tests (`tests/test_ai_death_actions.py`, fixture creatures in `tests/fixtures/data/` named for what they're
      for): "Out of the blast", "A small burst doesn't scare", "Into the crowd", "An ally in the blast", "No kill, no
      blast"

## 3. The blast as exposure

- [x] 3.1 `ripe()` per the design (bleeding below 0 → 1; else margin against the foes' `threat()` in reach), cached
      per suggestion
- [x] 3.2 `place_score()`: the blast cost per bearer whose area would catch the cell, skipped with one cached check
      when no bearer is near; not paid for a bearer the move kills
- [x] 3.3 Tests: "Away from the bleeding mech", "A healthy mech is just a foe", "Nothing changes without death
      actions" (the frozen snapshots run, `uv run pytest tests/test_frozen_ai.py`; if they move, find out why before
      any refreeze)

## 4. Explain, docs, gate

- [x] 4.1 `explain()` shows both parts with readable labels
- [x] 4.2 `docs/dev/ai.md`: a "Death actions" bullet under "Strategy that bites" (one blast deep, ripeness, why the
      AI asks the rules' area helper, the no-double-count rule, any constant and how it was tuned);
      `docs/manual/ai.md` if it lists what the AI weighs
- [x] 4.3 A scratch fight (`.scratch/`): two fighters against a shipped siege mech, seeded, checked by eye that they
      finish it from outside the blast when they can
- [x] 4.4 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run` within the
      budget
