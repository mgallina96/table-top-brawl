## Context

- **The fight's end today** (`fight.py`): `begin_turn()` calls `finish()` when `alive_chars()` (not dead, not fixed)
  has one fighter or fewer, or `nobody_left_to_act()`; a skipped turn checks again. `finish()` sets `over`, logs,
  notifies and disables Act and Dry run; a join (`arrive()`) restarts a finished fight.
- **Joins:** `FightApp.join(path, reset)` loads the sheet, rolls initiative (`roll_initiative()`, `init_keys`), inserts
  it into `order` without changing whose turn it is, then `arrive()` places them (`place_fighter()`, or the placement
  screen). `spawn_creature(cid)` spawns into `creature_dir` and joins.
- **Leaving and fleeing:** `remove_fighter()` takes a fighter out of `chars` and `order`.
- **Scenarios** (`add-scenarios`): `scenario_setup()`, `fight.settings` `scenario`; presets and slots with sides.
- **Turn counting:** `turn_no` counts every turn, skipped ones included; there is no round counter.

## Goals / Non-Goals

**Goals:**
- Scenarios that end on their own terms, for teams too.
- Scenes that change as they go (waves), without the user stepping in.
- Pure, testable logic outside the UI; state that survives a resume.

**Non-Goals:**
- The AI pursuing objectives (escape, reach, take). AI-played fighters fight as before; a follow-up may teach them.
- Form fields in the editor for objectives and waves (the JSON tab and lint cover them).
- Objectives outside scenarios (a fight started from sheets ends as today).

## Decisions

### 1. The records

```json
"objectives": [
  {"type": "escape", "side": "players", "count": 1, "text": "get one of you out to the avenue"},
  {"type": "defeat", "side": "players"},
  {"type": "last_side", "side": "dogs"}
],
"waves": [
  {"when": {"round": 4}, "message": "A fourth dog slips out of the back door.",
   "fighters": [{"creature": "guard_dog", "at": [12, 1], "side": "dogs"}]}
]
```

- **`Objective`:** `type` (`last_side`, `defeat`, `survive`, `escape`, `reach`, `take`, `protect`), `side` (required),
  `text` (optional, how the outcome is said; else a default per type), and per type: `who` (a list of preset ids;
  `defeat`, `protect`), `rounds` (int ≥ 1; `survive`), `count` (int ≥ 1; `escape`), `zone` (`reach`), `object` (a
  common object name; `take`). Fields that don't belong to the type are schema errors.
- **No objectives:** a scenario without `objectives` behaves as `[{"type": "last_side", "side": S} for every side of
  its presets and slots]`.
- **`Wave`:** `when` (exactly one of `round` (≥ 1), `entered` + `side`, `down` + `count`), `message` (narrator text, no
  digits), `fighters` (entries like presets, with `at` and `zone` both optional; `zone` places them on its free cells
  nearest its centre).
- **`id` on a preset** (`ScenarioFighter.id`, snake_case, unique in the scenario): `who` refers to it; the setup
  records `refs` = {id: name}.

### 2. `objectives.py` (engine)

- **`ScenarioState`:** `round`, `refs`, `fled` (names), `started` ({side: names at the start}), `waves_done` (indexes),
  `outcome` (None or `{side, result: "win"|"lose", text}`), `done` (True after `K`); `to_json()` / `from_json()`.
- **`check_outcome(objectives, chars, grid, sides, state, *, ended_turn=None)`** → the first objective met, in list
  order, as an outcome, or None:
  - `able(c)` = in the fight, not dead, `R.can_act()`, not fixed;
  - `last_side`: every `able` fighter is on `side` and at least one is;
  - `defeat`: every one of `who` (default: everyone not allied with `side`, not fixed, who was in the fight at any
    point) is not `able` or has fled;
  - `survive`: `state.round > rounds` and one of `side` is `able`;
  - `escape`: at least `count` (default `len(started[side])`) names of `side` in `state.fled`;
  - `reach`: `ended_turn` (the fighter whose turn just ended) is of `side`, `able`, and on a cell in `zone`;
  - `take`: `ended_turn` is of `side` and holds an object whose name matches `object` (any case);
  - `protect`: one of `who` is not `able` → `result: "lose"` for `side`.
- **`due_waves(waves, chars, sides, state, *, ended_turn=None, round_started=False)`** → indexes of waves to bring in
  now (not in `waves_done`): `round` when `round_started` and `state.round == N`; `entered` when `ended_turn` is of the
  side and in the zone; `down` when at least `count` of the side are not `able`.
- Default texts: "<Side> win: everyone left standing is with them", "... they got away", "... they held out",
  "... the job is done" (reach, take), "<Side> lose: <name> is down".

### 3. The fight screen

- **`round_no`:** starts at 1; `begin_turn()` adds one when `turn` wraps to 0 (after the last fighter in order), then
  calls `due_waves(..., round_started=True)` and `check_outcome()`. Saved in the scenario state.
- **After every played turn** (`after_turn()`, before `begin_turn()`) and every skipped one (in `begin_turn()`'s loop):
  `due_waves(..., ended_turn=actor)` then `check_outcome(..., ended_turn=actor)`.
- **Fleeing** (`remove_fighter()` from a `flee`): the name goes into `state.fled`; a roster leave counts as fleeing too.
- **`bring_wave(i)`:** for each entry, a sheet through `join(path, reset=True)` or a creature through
  `spawn_creature(cid)`, then placed on `at` (taken: the nearest free standable cell, `R.spots()` order), else in
  `zone`, else `entry_cell()` (by an exit), never through the placement screen; sides, auto (default true) and
  lethality set; the `message` logged as a narrator line (`SUMMARY_STYLE`, so `s` copies it) and notified. Marked
  done, saved.
- **An outcome:** `finish_scenario(outcome)`: `over`, the text logged bold and notified ("Players win: they got away
  through the avenue. K keeps going."), Act and Dry run disabled, saved. Today's `finish()` still runs when its own
  conditions hold first (one or nobody left).
- **`K`** (`action_keep_going()`, Fight group, `show=False`, only after an outcome): `state.done = True`, the buttons
  back, the fight goes on with no more objective checks (waves still arrive). Logged.
- **Sub-title:** "Round 3" plus the first objective with a count or a round ("survive to round 8", "1 of 2 out").
- **Settings:** `fight.settings` gains `objectives`, `waves` (copied from the scenario at the start) and
  `scenario_state` (`ScenarioState.to_json()`); older files and fights without a scenario load with none. Saved
  whenever the state changes.

### 4. Lint

`lint_scenario()` adds errors for: an unknown `who` id; `rounds`, `count` < 1; a `zone` or wave cell off the map or
blocking; an unknown object in `take`; a wave creature or sheet that doesn't resolve; a wave `message` with a digit;
duplicate preset ids; a `side` no preset, slot or wave has. Warning: an objective for a side that has no slot and no
preset able to act.

### 5. Shipped scenarios

- **Dogs in the Alley:** players `escape` (one of them out, by the avenue), players `defeat`, dogs `last_side`; a wave
  at round 4: a fourth dog from the back door.
- **Wolves in the Park:** players `survive` 8 rounds, wolves `last_side`; a wave when one of the players enters the
  pond's side of the park (`entered` `[2, 14, 15, 22]`, side `players`): two wolves through the east gate.
- **Death Match:** red and blue `last_side`; a wave at round 5: a ghoul (its own side) through the south gate.

## Risks / Trade-offs

- **AI-played sides ignore objectives:** an AI side asked to escape will just fight. Scenarios are meant for the player
  to drive; a follow-up can steer the AI (it already walks to an exit when it wants to yield).
- **Rounds with joins and leaves:** a round is "the order wrapped", so it stretches when fighters join; good enough
  for `survive`.
- **`last_side` as the default** changes how a scenario ends compared with `add-scenarios` (team wins instead of one
  survivor). Fights without a scenario are unchanged.

## Open Questions

None.
