## 1. Data and setup

- [ ] 1.1 `schema.py`: an optional `goal` on scenario fighter entries and wave fighter entries, the same shape and
      validation as `zone` (four numbers, an optional level); it reaches the field reference via
      `docs/manual/generate.py`
- [ ] 1.2 Scenario lint (`balance.py` / `fightfiles.py`): a goal off the map, badly shaped or with no standable cell
      is an error
- [ ] 1.3 A helper that computes the fight's goals from a scenario: each fighter's entry `goal`, else its side's first
      `reach` objective's zone, in engine cells by fighter id; used by `playout.setup()` (a `goals` on `Playout`, next
      to `attitudes`) and by the fight screen's scenario setup (`present/fight/setup.py`, next to
      `scenario_attitudes()`)
- [ ] 1.4 Waves: a wave fighter's goal (its entry's, else the fallback) added to the goals when it arrives (the fight
      screen's `logic.py` and the playout's waves)
- [ ] 1.5 Persistence: `fight.settings` keeps `"goal"` ({fighter id: zone}) next to `"attitude"` (`fightfiles.py`
      read and write, `logic.py` settings), restored on `--resume`; none when absent

## 2. The AI

- [ ] 2.1 `goals_in()` / `goal_of()` in `ai.py`, a context like `attitudes_in()`; every entry point that takes
      `attitudes` takes `goals` and sets it (`suggest()`, `moves()`, `choose()`, `rank_moves()`, `play_turn()` and the
      playouts); `auto.py` passes the fight's goals to `AI.suggest()`
- [ ] 2.2 Attitudes over goals: `goal_of()` reads none for `passive`, `avoiding` and `follow`; a `defensive` fighter
      with a goal marches on it
- [ ] 2.3 The goal's place parts on every move (`Move.extra`): "advancing on the goal" per path step gained or lost
      (a steps field from the zone, the footprint for a big fighter, cached per suggestion), the arrival worth, and
      "leaves the goal" for a move out of a zone the fighter is in; constants `GOAL_STEP`, `GOAL_ARRIVE`,
      `GOAL_LEAVE`, scaled by the style's advance knob
- [ ] 2.4 The march on the goal: `advance()` (or a goal variant of it) and `suggest_near()`'s march and far-shooter
      branches head for the zone when the fighter has a goal it isn't in; in the zone with nobody near, it waits
- [ ] 2.5 Tune `GOAL_STEP` / `GOAL_ARRIVE` / `GOAL_LEAVE` on the Battlefield (a few auto-played rounds via a
      `.scratch/` script: the platoons advance and shoot, they don't walk past a finishing blow) and record the values
      and why in `docs/dev/` (the AI file)

## 3. The editor

- [ ] 3.1 The scenario form: `g` marks the selected preset's or wave fighter's goal in the placer (anchor, then the
      opposite corner), `G` clears it (other keys if those are taken, said in the manual); the goal drawn with its own
      mark; one undo step each
- [ ] 3.2 The keys reference and the scenario editor page of the manual updated; `docs/manual/generate.py` rerun

## 4. Content and docs

- [ ] 4.1 The modern-city Battlefield
      (`data/settings/modern-city/scenarios/5e378afa-ec68-4a14-8ace-d10bec8ce34c.json`): every west preset and the
      wave's fighters get `"goal": [43, 2, 47, 21]`; the objectives unchanged; `tests/test_shipped_data.py` passes
- [ ] 4.2 `docs/manual/scenarios.md`: the `goal` field, the fallback on a `reach` objective, attitudes over goals,
      holding the zone; screenshots rerun only if an affected shot exists (`docs/manual/screenshots.py --only NAME`)
- [ ] 4.3 `docs/dev/`: the goals context, why the fallback is resolved at setup, the tuned constants

## 5. Tests

- [ ] 5.1 goal-zones scenarios: the entry's own goal, the side's reach objective, no goal (moves unchanged), a step
      and a shot, a better blow wins, holding the trench, a hostage ignores the goal, a defensive squad still
      advances, the squad in the rollout
- [ ] 5.2 fight-ai scenarios: wading for the far bank (no lookahead), shooting on the way
- [ ] 5.3 scenarios scenarios: a platoon sent across (count 8), reinforcements keep the goal, a goal in the river, a
      goal off the map, resuming the crossing, an old fight (tests use fixtures under `tests/fixtures/data/`, never
      `data/`; a new fixture scenario if needed, named for what it's for)
- [ ] 5.4 editor scenarios: sending the platoon east, clearing a goal (harness or presenter tests, not an app where
      the presenter suffices)
- [ ] 5.5 The frozen AI snapshots: run `tests/test_frozen_ai.py`; refreeze with `--snapshot-update` (that file only,
      never under `-n`) if they moved
- [ ] 5.6 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run` green within
      the five-minute budget
