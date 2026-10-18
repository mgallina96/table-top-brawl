## Why

A scenario (`add-scenarios`) sets up a scene but ends like any fight: when one fighter or fewer is left alive, or
nobody is standing. That fits a duel, not "get past the dogs to the avenue", "hold out until help comes" or "keep the
witness alive". With a team, the fight doesn't even end when the other side is down but alive. And a scene can't change
as it goes: the second wave of wolves has to be brought in by hand with `f`.

## What Changes

- **Objectives** in a scenario (`objectives`, a list): each names a `side` and what it must do, the first met ends the
  fight with an outcome ("Players win: they got away through the avenue"):
  - `last_side` (the default when a scenario has none): the side wins when everyone able to act is on it;
  - `defeat`: every one of `who` (preset ids; default every enemy of the side) can't act, is dead or has fled;
  - `survive`: at least one of the side can still act when round `rounds` + 1 begins;
  - `escape`: `count` of the side (default all who started) have fled;
  - `reach`: one of the side who can act ends a turn inside `zone`;
  - `take`: one of the side holds an object named `object` at the end of a turn;
  - `protect`: the side **loses** when one of `who` can't act or is dead.
- **Reinforcements** (`waves`, a list): fighters entries like the presets' (a sheet or a creature, an `at` cell or a
  `zone`, or neither: by an exit), plus a `message` for the narrator and a trigger `when`:
  - `{"round": N}`: at the start of round N;
  - `{"entered": [x1, y1, x2, y2], "side": S}`: when one of side S ends a turn in that zone;
  - `{"down": S, "count": K}`: when K of side S can't act.

  Each wave arrives once, through the same path as a roster join (initiative rolled, inserted in the order), on its
  cells (a taken one: the nearest free cell), logged as a narrator line and a toast.
- **Rounds:** the fight screen counts rounds (`round_no`, up by one each time the turn order wraps), shown in the
  sub-title with the nearest objective ("Round 3 · survive to round 8").
- **Preset ids:** a preset may carry an `id` so objectives and triggers can name it; the spawned name is recorded.
- **An outcome** stops the fight like today's end (`over`), logged, notified, saved; `K` ("keep going") plays on with
  the objectives and waves done.
- **Resume:** objectives, waves and their state (round, refs, waves arrived, fled names, the outcome) are saved in
  `fight.settings`, so `--resume` needs no scenario file.
- **Checks:** `lint_scenario()` covers objectives and waves (fields, known ids, zones on the map, a wave's cells, a
  message with no digits).
- **Shipped scenarios** get objectives and a wave each.

Not in this change: the AI doesn't plan for objectives (AI-played sides still fight as before); the editor edits
objectives and waves through its JSON tab, with lint and the summary (form fields later).

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `scenarios`: objectives, waves, preset ids, their checks and how the fight screen applies them.

## Impact

- **New engine module `objectives.py`** (no Textual): `ScenarioState`, `check_outcome()`, `due_waves()`.
- **`schema.py`:** `Objective`, `Wave`, `Trigger`; `id` on `ScenarioFighter`.
- **`balance.py`:** `lint_scenario()` extended.
- **`fight.py`:** `round_no`; checks after every played and skipped turn and at each round's start; `bring_wave()`;
  the outcome; `K`; `fight.settings` keys; sub-title.
- **`editor.py`:** the scenario summary lists objectives and waves (no new form fields).
- **Data:** the three shipped scenarios.
- **Tests:** `tests/test_objectives.py` (pure checks, triggers), `tests/test_scenarios.py` (lint), `tests/test_fight.py`
  (an outcome ends the fight, `K`, waves arrive, resume).
- **Depends on:** `add-scenarios` and `scenario-editor` merged first.
